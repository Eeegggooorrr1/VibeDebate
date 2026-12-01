from datetime import date

from sqlalchemy import BigInteger, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from vibedebate.models.base import Base


class GuestDailySpend(Base):
    __tablename__ = "guest_daily_spend"
    __table_args__ = (
        CheckConstraint("committed_usd_nanos >= 0", name="nonnegative_spend"),
    )

    starts_on: Mapped[date] = mapped_column(primary_key=True)
    committed_usd_nanos: Mapped[int] = mapped_column(BigInteger)
    halted: Mapped[bool] = mapped_column()
