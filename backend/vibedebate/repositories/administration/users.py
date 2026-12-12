from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.core.config.admin import AdminAnalyticsSettings
from vibedebate.models.analysis import LLMUsageEvent as Event
from vibedebate.models.debate import DebateChat
from vibedebate.models.user import AdminAuditLog, User
from vibedebate.repositories.administration.usage import sum_or_zero, utc_day
from vibedebate.schemas.requests.admin import UserListQuery
from vibedebate.schemas.responses.admin import ModerationEvent, UserActivity, UserList


@dataclass
class AdminUserRepository:
    session: AsyncSession
    settings: AdminAnalyticsSettings

    def _statement(self, query: UserListQuery):
        events = select(
            Event.user_id,
            Event.created_at,
            Event.status,
            (Event.input_tokens + Event.output_tokens).label("tokens"),
            case((Event.currency == "USD", Event.estimated_cost), else_=None).label("cost_usd"),
        ).where(Event.created_at >= query.start, Event.created_at < query.stop)
        chats = select(DebateChat.user_id, func.count().label("chats")).where(
            DebateChat.created_at >= query.start, DebateChat.created_at < query.stop
        )
        if query.user_id is not None:
            events = events.where(Event.user_id == query.user_id)
            chats = chats.where(DebateChat.user_id == query.user_id)
        event = events.cte("period_events").c
        chats = chats.group_by(DebateChat.user_id).subquery()
        usage = (
            select(
                event.user_id,
                func.count().label("requests"),
                sum_or_zero(event.tokens).label("tokens"),
                sum_or_zero(event.cost_usd).label("cost_usd"),
                func.count().filter(event.status == "failed").label("failed"),
                func.count().filter(event.status == "blocked").label("blocked"),
                func.max(event.created_at).label("last_request_at"),
            )
            .group_by(event.user_id)
            .subquery()
        )
        hours = (
            select(event.user_id, func.count().label("count")).group_by(
                event.user_id,
                func.date_trunc("hour", func.timezone("UTC", event.created_at)),
            )
        ).subquery()
        peaks = (
            select(hours.c.user_id, func.max(hours.c.count).label("requests"))
            .group_by(hours.c.user_id)
            .subquery()
        )
        days = (
            select(event.user_id, sum_or_zero(event.tokens).label("tokens")).group_by(
                event.user_id, utc_day(event.created_at)
            )
        ).subquery()
        spend = (
            select(days.c.user_id, func.max(days.c.tokens).label("tokens"))
            .group_by(days.c.user_id)
            .subquery()
        )
        settings = self.settings
        signal_conditions = {
            "hourly_burst": peaks.c.requests >= settings.hourly_requests,
            "high_failure_rate": (usage.c.failed >= settings.min_failures)
            & (usage.c.failed >= usage.c.requests * settings.failure_share),
            "repeated_blocks": usage.c.blocked >= settings.blocked_requests,
            "high_daily_tokens": spend.c.tokens >= settings.daily_tokens,
        }
        score = sum(
            case((condition, 1), else_=0) for condition in signal_conditions.values()
        )
        requests = func.coalesce(usage.c.requests, 0)
        tokens = func.coalesce(usage.c.tokens, 0)
        cost = func.coalesce(usage.c.cost_usd, 0)
        chat_count = func.coalesce(chats.c.chats, 0)
        statement = (
            select(
                User.id,
                User.display_name,
                User.status,
                User.created_at,
                usage.c.last_request_at,
                requests.label("requests"),
                tokens.label("tokens"),
                cost.label("cost_usd"),
                chat_count.label("chats"),
                *(condition.label(key) for key, condition in signal_conditions.items())
            )
            .outerjoin(usage, usage.c.user_id == User.id)
            .outerjoin(chats, chats.c.user_id == User.id)
            .outerjoin(peaks, peaks.c.user_id == User.id)
            .outerjoin(spend, spend.c.user_id == User.id)
        )
        if query.user_id is not None:
            statement = statement.where(User.id == query.user_id)
        if query.status:
            statement = statement.where(User.status == query.status)
        if query.suspicious:
            statement = statement.where(score > 0)
        return (
            statement,
            {
                "tokens": tokens,
                "cost": cost,
                "requests": requests,
                "chats": chat_count,
                "suspicion": score,
                "newest": User.created_at,
            },
            tuple(signal_conditions),
        )

    async def directory(self, query: UserListQuery) -> UserList:
        statement, ordering, keys = self._statement(query)
        total = await self.session.scalar(
            select(func.count()).select_from(statement.subquery())
        )
        rows = (
            await self.session.execute(
                statement.order_by(ordering[query.sort].desc(), User.id)
                .limit(query.limit)
                .offset(query.offset)
            )
        ).mappings()
        return UserList(
            total=total or 0,
            items=[
                UserActivity.model_validate(
                    dict(row, signals=[key for key in keys if row[key]])
                )
                for row in rows
            ],
        )

    async def moderation(self, user_id: UUID) -> list[ModerationEvent]:
        rows = await self.session.execute(
            select(AdminAuditLog.action, AdminAuditLog.reason, AdminAuditLog.created_at)
            .where(
                AdminAuditLog.target_type == "user", AdminAuditLog.target_id == user_id
            )
            .order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id)
            .limit(20)
        )
        return [ModerationEvent.model_validate(row) for row in rows.mappings()]
