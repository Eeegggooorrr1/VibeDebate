from uuid import UUID
from sqlalchemy import ForeignKey, CheckConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base, Updated


class ChatContextSummary(Updated, Base):
    __tablename__ = "chat_context_summaries"
    __table_args__ = (
        CheckConstraint("covered_through_sequence_no > 0", name="covered_positive"),
        CheckConstraint("version > 0", name="version_positive"),
    )
    chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("debate_chats.id", ondelete="CASCADE"), primary_key=True
    )
    summary: Mapped[dict] = mapped_column(JSONB)
    covered_through_sequence_no: Mapped[int]
    version: Mapped[int]
