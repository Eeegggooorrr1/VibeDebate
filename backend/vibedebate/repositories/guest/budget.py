from dataclasses import dataclass
from datetime import date

from sqlalchemy import Date, cast, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.sql import ColumnElement

from vibedebate.models.guest import GuestDailySpend
from vibedebate.services.guest.exceptions import GuestProtectionUnavailableError


@dataclass(frozen=True)
class PostgresGuestBudgetRepository:
    sessions: async_sessionmaker[AsyncSession]

    @staticmethod
    def _utc_day() -> ColumnElement[date]:
        return cast(func.timezone("UTC", func.statement_timestamp()), Date)

    async def is_exhausted(self, maximum: int) -> bool:
        if maximum == 0:
            return True

        statement = select(
            or_(GuestDailySpend.halted, GuestDailySpend.committed_usd_nanos >= maximum)
        ).where(GuestDailySpend.starts_on == self._utc_day())
        try:
            async with self.sessions() as session:
                return bool(await session.scalar(statement))
        except (SQLAlchemyError, OSError) as error:
            raise GuestProtectionUnavailableError() from error

    async def reserve(self, amount: int, maximum: int) -> date | None:
        if amount > maximum:
            return None

        total = GuestDailySpend.committed_usd_nanos + amount
        statement = (
            insert(GuestDailySpend)
            .values(starts_on=self._utc_day(), committed_usd_nanos=amount, halted=False)
            .on_conflict_do_update(
                index_elements=[GuestDailySpend.starts_on],
                set_={"committed_usd_nanos": total},
                where=(total <= maximum) & ~GuestDailySpend.halted,
            )
            .returning(GuestDailySpend.starts_on)
        )
        try:
            async with self.sessions.begin() as session:
                return await session.scalar(statement)
        except (SQLAlchemyError, OSError) as error:
            raise GuestProtectionUnavailableError() from error

    async def settle(self, day: date, reserved: int, actual: int) -> None:
        statement = (
            update(GuestDailySpend)
            .where(GuestDailySpend.starts_on == day)
            .values(
                committed_usd_nanos=GuestDailySpend.committed_usd_nanos - reserved + actual,
                halted=or_(GuestDailySpend.halted, actual > reserved),
            )
        )
        try:
            async with self.sessions.begin() as session:
                await session.execute(statement)
        except (SQLAlchemyError, OSError) as error:
            raise GuestProtectionUnavailableError() from error
