"""Index active lists and bounded analysis recovery scans."""

from alembic import op
import sqlalchemy as sa

revision = "85498196508"
down_revision = "85498196507"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_debates_active_user_created",
        "debates",
        ["user_id", sa.text("created_at DESC"), "id"],
        postgresql_where=sa.text("status <> 'archived'"),
    )
    op.create_index(
        "ix_debate_chats_active_debate_created",
        "debate_chats",
        ["debate_id", "created_at", "id"],
        postgresql_where=sa.text("status <> 'archived'"),
    )
    op.create_index(
        "ix_message_analyses_running_started_at",
        "message_analyses",
        ["started_at"],
        postgresql_where=sa.text("analysis_status = 'running'"),
    )


def downgrade():
    op.drop_index(
        "ix_message_analyses_running_started_at", table_name="message_analyses"
    )
    op.drop_index("ix_debate_chats_active_debate_created", table_name="debate_chats")
    op.drop_index("ix_debates_active_user_created", table_name="debates")
