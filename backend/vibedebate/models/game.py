from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from vibedebate.models.base import Base, Entity, Updated


class DebateGame(Entity, Updated, Base):
    __tablename__ = "debate_games"
    __table_args__ = (
        Index("ix_debate_games_owner_recent", "user_id", text("updated_at DESC"), "id"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    topic_title: Mapped[str] = mapped_column(Text)
    player_position: Mapped[str] = mapped_column(Text)
    opponent_position: Mapped[str] = mapped_column(Text)
    difficulty: Mapped[int]
    rematch_of: Mapped[UUID | None] = mapped_column(
        ForeignKey("debate_games.id", ondelete="SET NULL")
    )
    player_cards: Mapped[list] = mapped_column(JSONB)
    opponent_cards: Mapped[list] = mapped_column(JSONB)
    rounds: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    verdict: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    version: Mapped[int] = mapped_column(default=0, server_default="0")
    lease_token: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
