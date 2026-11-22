from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "85498196509"
down_revision = "85498196508"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "chat_context_summaries",
        sa.Column("chat_id", sa.Uuid(), nullable=False),
        sa.Column("summary", postgresql.JSONB(), nullable=False),
        sa.Column("covered_through_sequence_no", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("chat_id"),
        sa.ForeignKeyConstraint(["chat_id"], ["debate_chats.id"], ondelete="CASCADE"),
        sa.CheckConstraint("covered_through_sequence_no > 0", name="covered_positive"),
        sa.CheckConstraint("version > 0", name="version_positive"),
    )


def downgrade():
    op.drop_table("chat_context_summaries")
