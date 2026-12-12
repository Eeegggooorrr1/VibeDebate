from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "85498196517"
down_revision = "85498196516"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "user_subscriptions",
        sa.Column("source", sa.String(16), nullable=False, server_default="demo"),
    )
    op.create_table(
        "payment_transactions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("shop_id", sa.String(32), nullable=False),
        sa.Column("provider_id", sa.Uuid(), unique=True),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("duration_months", sa.Integer(), nullable=False),
        sa.Column("return_url", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("confirmation_url", sa.Text()),
        sa.Column("settled_at", sa.DateTime(timezone=True)),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("receipt_expected", sa.Boolean(), nullable=False),
        sa.Column("receipt_data", JSONB()),
        sa.CheckConstraint(
            "status IN ('created', 'pending', 'succeeded', 'canceled')",
            name=op.f("ck_payment_transactions_status"),
        ),
        sa.CheckConstraint(
            "amount > 0 AND duration_months > 0",
            name=op.f("ck_payment_transactions_positive_order"),
        ),
    )
    op.create_index(
        "uq_payment_transactions_open_user",
        "payment_transactions",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('created', 'pending')"),
    )
    op.create_index(
        "ix_payment_transactions_next_attempt_at",
        "payment_transactions",
        ["next_attempt_at"],
    )
    op.create_table(
        "payment_receipts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "payment_id",
            sa.Uuid(),
            sa.ForeignKey("payment_transactions.id"),
            nullable=False,
        ),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("registered_at", sa.DateTime(timezone=True)),
        sa.Column("fiscal_data", JSONB(), nullable=False),
    )
    op.create_index(
        "ix_payment_receipts_payment_id", "payment_receipts", ["payment_id"]
    )


def downgrade():
    op.drop_table("payment_receipts")
    op.drop_table("payment_transactions")
    op.drop_column("user_subscriptions", "source")
