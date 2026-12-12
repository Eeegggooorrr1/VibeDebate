from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.models.analysis import LLMUsageEvent as Event
from vibedebate.schemas.requests.admin import EventQuery, UsageQuery
from vibedebate.schemas.responses.admin import (
    CostTotal,
    EventList,
    UsageDay,
    UsageEvent,
    UsageGroup,
    UsageReport,
    UsageTotals,
)


def usage_dimensions():
    return {
        "operation": Event.operation_type,
        "model": Event.model,
        "provider": Event.provider,
        "status": Event.status,
    }


def sum_or_zero(column):
    return func.coalesce(func.sum(column), 0)


def total_usd():
    return func.coalesce(func.sum(Event.estimated_cost).filter(Event.currency == "USD"), 0)


def utc_day(column):
    return cast(func.timezone("UTC", column), Date)


def usage_columns():
    return (
        func.count().label("requests"),
        *(
            func.count().filter(Event.status == status).label(status)
            for status in ("completed", "failed", "blocked", "cancelled")
        ),
        sum_or_zero(Event.input_tokens).label("input_tokens"),
        sum_or_zero(Event.output_tokens).label("output_tokens"),
        sum_or_zero(Event.cached_input_tokens).label("cached_input_tokens"),
        sum_or_zero(Event.reasoning_tokens).label("reasoning_tokens"),
        func.count().filter(Event.usage_reported.is_(True)).label("usage_reported"),
        total_usd().label("cost_usd"),
        func.percentile_cont(0.95)
        .within_group(Event.latency_ms)
        .label("p95_latency_ms"),
    )


@dataclass
class AdminUsageRepository:
    session: AsyncSession

    @staticmethod
    def _bounds(query, user_id):
        bounds = [Event.created_at >= query.start, Event.created_at < query.stop]
        if user_id is not None:
            bounds.append(Event.user_id == user_id)
        return bounds

    @staticmethod
    def _filters(query):
        return [
            column == getattr(query, key)
            for key, column in usage_dimensions().items()
            if getattr(query, key) is not None
        ]

    async def report(
        self, query: UsageQuery, user_id: UUID | None = None
    ) -> UsageReport:
        bounds = self._bounds(query, user_id)
        where = bounds + self._filters(query)
        columns = usage_columns()
        base = select(*columns).select_from(Event).where(*where)
        totals = (await self.session.execute(base)).mappings().one()
        day = utc_day(Event.created_at)
        rows = (
            await self.session.execute(base.add_columns(day.label("day")).group_by(day))
        ).mappings()
        by_day = {row["day"]: UsageDay.model_validate(row) for row in rows}
        days = []
        for offset in range((query.date_to - query.date_from).days + 1):
            date = query.date_from + timedelta(days=offset)
            days.append(by_day.get(date) or UsageDay(day=date))

        group = usage_dimensions()[query.group_by]
        order = {
            "requests": columns[0],
            "failed": columns[2],
            "latency": columns[-1],
            "tokens": sum_or_zero(Event.input_tokens + Event.output_tokens),
            "cost": total_usd(),
        }
        groups = (
            await self.session.execute(
                base.add_columns(group.label("key"))
                .group_by(group)
                .order_by(order[query.sort].desc().nulls_last(), group)
            )
        ).mappings()
        costs = (
            await self.session.execute(
                select(
                    Event.currency,
                    Event.is_estimated.label("estimated"),
                    func.sum(Event.estimated_cost).label("amount"),
                    func.count().label("requests"),
                )
                .where(*where, Event.estimated_cost.is_not(None))
                .group_by(Event.currency, Event.is_estimated)
            )
        ).mappings()
        options = {key: set() for key in usage_dimensions()}
        dimensions = usage_dimensions()
        combinations = await self.session.execute(
            select(*(col.label(key) for key, col in dimensions.items()))
            .where(*bounds)
            .distinct()
        )
        for row in combinations.mappings():
            for key, value in row.items():
                options[key].add(value)
        return UsageReport(
            totals=UsageTotals.model_validate(totals),
            days=days,
            groups=[UsageGroup.model_validate(row) for row in groups],
            costs=[CostTotal.model_validate(row) for row in costs],
            options={key: sorted(values) for key, values in options.items()},
        )

    async def events(self, query: EventQuery) -> EventList:
        conditions = self._bounds(query, query.user_id) + self._filters(query)
        conditions.append(Event.status.in_(("failed", "blocked", "cancelled")))
        total = await self.session.scalar(
            select(func.count()).select_from(Event).where(*conditions)
        )
        rows = await self.session.scalars(
            select(Event)
            .where(*conditions)
            .order_by(Event.created_at.desc(), Event.id)
            .limit(query.limit)
            .offset(query.offset)
        )
        return EventList(
            total=total or 0,
            items=[
                UsageEvent.model_validate(row, from_attributes=True) for row in rows
            ],
        )
