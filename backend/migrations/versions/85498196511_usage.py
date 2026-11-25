from alembic import op
import sqlalchemy as sa

revision = "85498196511"
down_revision = "85498196510"
branch_labels = None
depends_on = None


def upgrade():
    plans = op.create_table(
        "subscription_plans",
        sa.Column("key", sa.String(32), primary_key=True),
        sa.Column("weekly_tokens", sa.BigInteger(), nullable=False),
        sa.Column("duration_months", sa.Integer()),
        sa.CheckConstraint("weekly_tokens > 0", name="weekly_tokens_positive"),
        sa.CheckConstraint("duration_months > 0", name="duration_positive"),
    )
    op.bulk_insert(
        plans,
        [
            {"key": "free", "weekly_tokens": 150_000, "duration_months": None},
            {"key": "pro", "weekly_tokens": 1_500_000, "duration_months": 1},
        ],
    )
    op.create_table(
        "user_subscriptions",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("plan_key", sa.String(32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["plan_key"], ["subscription_plans.key"]),
    )
    op.create_table(
        "user_usage",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("period", sa.String(8), primary_key=True),
        sa.Column("starts_on", sa.Date(), primary_key=True),
        sa.Column("tokens", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("period IN ('day', 'week')", name="period"),
        sa.CheckConstraint("tokens >= 0", name="nonnegative"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.execute("LOCK TABLE llm_usage_events IN SHARE ROW EXCLUSIVE MODE")
    op.execute("""
        INSERT INTO user_usage (user_id, period, starts_on, tokens)
        SELECT user_id, period, date_trunc(period, created_at AT TIME ZONE 'UTC')::date,
               sum(input_tokens::bigint + output_tokens)
        FROM llm_usage_events
        CROSS JOIN (VALUES ('day'), ('week')) AS periods(period)
        GROUP BY 1, 2, 3
        HAVING sum(input_tokens::bigint + output_tokens) > 0
        """)
    op.execute("""
        CREATE FUNCTION accumulate_llm_usage() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO user_usage (user_id, period, starts_on, tokens)
            SELECT NEW.user_id, period,
                   date_trunc(period, NEW.created_at AT TIME ZONE 'UTC')::date,
                   NEW.input_tokens::bigint + NEW.output_tokens
            FROM (VALUES ('day'), ('week')) AS periods(period)
            ON CONFLICT (user_id, period, starts_on) DO UPDATE
                SET tokens = user_usage.tokens + EXCLUDED.tokens;
            RETURN NEW;
        END;
        $$
        """)
    op.execute("""
        CREATE TRIGGER accumulate_llm_usage_after_insert
        AFTER INSERT ON llm_usage_events FOR EACH ROW
        WHEN (NEW.input_tokens > 0 OR NEW.output_tokens > 0)
        EXECUTE FUNCTION accumulate_llm_usage()
        """)


def downgrade():
    op.execute("DROP TRIGGER accumulate_llm_usage_after_insert ON llm_usage_events")
    op.execute("DROP FUNCTION accumulate_llm_usage()")
    op.drop_table("user_usage")
    op.drop_table("user_subscriptions")
    op.drop_table("subscription_plans")
