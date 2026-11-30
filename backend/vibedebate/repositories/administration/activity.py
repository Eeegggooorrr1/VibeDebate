from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.models.analysis import AnalysisIssue, MessageAnalysis
from vibedebate.models.debate import ChatMessage, Debate, DebateChat
from vibedebate.models.user import User
from vibedebate.repositories.administration.usage import utc_day
from vibedebate.schemas.requests.admin import DateRange
from vibedebate.schemas.responses.admin import (
    ActivityDay,
    ActivityTotals,
    DashboardReport,
    IssueCount,
)


@dataclass
class AdminActivityRepository:
    session: AsyncSession

    async def report(
        self, period: DateRange, user_id: UUID | None = None
    ) -> DashboardReport:
        dates = (
            period.date_from + timedelta(days=offset)
            for offset in range((period.date_to - period.date_from).days + 1)
        )
        days = {date: ActivityDay(day=date) for date in dates}
        totals = ActivityTotals()

        async def count_by_day(timestamp, request, owner, measures):
            day = utc_day(timestamp)
            statement = request.add_columns(
                day.label("day"), *(expr.label(key) for key, expr in measures.items())
            )
            statement = statement.where(
                timestamp >= period.start, timestamp < period.stop
            )
            if user_id is not None:
                statement = statement.where(owner == user_id)
            for row in (await self.session.execute(statement.group_by(day))).mappings():
                for key in measures:
                    setattr(days[row["day"]], key, row[key])
                    setattr(totals, key, getattr(totals, key) + row[key])

        await count_by_day(
            User.created_at,
            select().select_from(User),
            User.id,
            {"registrations": func.count()},
        )
        await count_by_day(
            Debate.created_at,
            select().select_from(Debate),
            Debate.user_id,
            {"debates": func.count()},
        )
        await count_by_day(
            DebateChat.created_at,
            select().select_from(DebateChat),
            DebateChat.user_id,
            {"chats": func.count()},
        )
        await count_by_day(
            DebateChat.mastered_at,
            select().select_from(DebateChat),
            DebateChat.user_id,
            {"mastered_chats": func.count()},
        )
        messages = (
            select()
            .select_from(ChatMessage)
            .join(DebateChat, ChatMessage.chat_id == DebateChat.id)
            .where(
                ChatMessage.role == "user", ChatMessage.generation_status == "completed"
            )
        )
        await count_by_day(
            ChatMessage.created_at,
            messages,
            DebateChat.user_id,
            {
                "messages": func.count(),
                "active_users": func.count(distinct(DebateChat.user_id)),
            },
        )
        people = messages.add_columns(func.count(distinct(DebateChat.user_id))).where(
            ChatMessage.created_at >= period.start, ChatMessage.created_at < period.stop
        )
        if user_id is not None:
            people = people.where(DebateChat.user_id == user_id)
        totals.active_users = await self.session.scalar(people) or 0

        reviews = (
            select()
            .select_from(MessageAnalysis)
            .join(ChatMessage, MessageAnalysis.message_id == ChatMessage.id)
            .join(DebateChat, ChatMessage.chat_id == DebateChat.id)
        )
        await count_by_day(
            MessageAnalysis.completed_at,
            reviews,
            DebateChat.user_id,
            {
                "analyses": func.count().filter(
                    MessageAnalysis.analysis_status == "completed"
                ),
                "analysis_failures": func.count().filter(
                    MessageAnalysis.analysis_status == "failed"
                ),
            },
        )
        issues = (
            select(AnalysisIssue.issue_type.label("key"), func.count().label("count"))
            .select_from(AnalysisIssue)
            .join(MessageAnalysis, AnalysisIssue.analysis_id == MessageAnalysis.id)
            .join(ChatMessage, MessageAnalysis.message_id == ChatMessage.id)
            .join(DebateChat, ChatMessage.chat_id == DebateChat.id)
            .where(
                MessageAnalysis.analysis_status == "completed",
                MessageAnalysis.completed_at >= period.start,
                MessageAnalysis.completed_at < period.stop,
            )
            .group_by(AnalysisIssue.issue_type)
            .order_by(func.count().desc(), AnalysisIssue.issue_type)
            .limit(12)
        )
        if user_id is not None:
            issues = issues.where(DebateChat.user_id == user_id)
        rows = (await self.session.execute(issues)).mappings()
        return DashboardReport(
            totals=totals,
            days=list(days.values()),
            issues=[IssueCount.model_validate(row) for row in rows],
        )
