import sqlalchemy as sa
from alembic import op

revision = "85498196515"
down_revision = "85498196514"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "guest_daily_spend",
        sa.Column("starts_on", sa.Date(), primary_key=True),
        sa.Column("committed_usd_nanos", sa.BigInteger(), nullable=False),
        sa.Column("halted", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "committed_usd_nanos >= 0",
            name=op.f("ck_guest_daily_spend_nonnegative_spend"),
        ),
    )


def downgrade():
    op.drop_table("guest_daily_spend")
