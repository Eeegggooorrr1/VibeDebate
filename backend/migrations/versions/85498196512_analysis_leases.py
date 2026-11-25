from alembic import op
import sqlalchemy as sa

revision = "85498196512"
down_revision = "85498196511"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("message_analyses", sa.Column("claim_token", sa.Uuid()))
    op.add_column(
        "message_analyses", sa.Column("lease_until", sa.DateTime(timezone=True))
    )
    op.create_index(
        "ix_message_analyses_recoverable",
        "message_analyses",
        ["created_at", "id"],
        postgresql_where=sa.text("analysis_status IN ('pending','running')"),
    )


def downgrade():
    op.drop_index("ix_message_analyses_recoverable", table_name="message_analyses")
    op.drop_column("message_analyses", "lease_until")
    op.drop_column("message_analyses", "claim_token")
