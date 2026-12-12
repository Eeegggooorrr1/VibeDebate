import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "85498196516"
down_revision = "85498196515"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "chat_messages", sa.Column("sources", JSONB(), nullable=False, server_default="[]")
    )
    op.alter_column(
        "llm_usage_events", "estimated_cost",
        existing_type=sa.Numeric(18, 8), type_=sa.Numeric(18, 9),
    )
    op.add_column(
        "subscription_plans",
        sa.Column("weekly_budget_usd_nanos", sa.BigInteger(), nullable=True),
    )
    op.execute("UPDATE subscription_plans SET weekly_budget_usd_nanos = weekly_tokens * 600")
    op.alter_column("subscription_plans", "weekly_budget_usd_nanos", nullable=False)
    op.create_check_constraint(
        op.f("ck_subscription_plans_weekly_budget_positive"),
        "subscription_plans", "weekly_budget_usd_nanos > 0",
    )
    op.add_column(
        "user_usage", sa.Column("cost_usd_nanos", sa.BigInteger(), nullable=False, server_default="0")
    )
    op.create_check_constraint(
        op.f("ck_user_usage_cost_nonnegative"), "user_usage", "cost_usd_nanos >= 0"
    )
    op.execute("""
        UPDATE llm_usage_events SET estimated_cost = (
            GREATEST(input_tokens::bigint - cached_input_tokens, 0)
                * CASE WHEN model = 'deepseek-v4-pro' THEN 1320 ELSE 300 END
            + LEAST(input_tokens::bigint, cached_input_tokens)
                * CASE WHEN model = 'deepseek-v4-pro' THEN 44 ELSE 6 END
            + output_tokens::bigint
                * CASE WHEN model = 'deepseek-v4-pro' THEN 3960 ELSE 1200 END
        ) / 1000000000.0, is_estimated = true
        WHERE provider = 'deepseek' AND usage_reported AND estimated_cost IS NULL
          AND model IN ('deepseek-flash', 'deepseek-v4-flash', 'deepseek-v4-flash-vision-exp',
                        'deepseek-chat', 'deepseek-reasoner', 'deepseek-v4-pro')
        """)
    op.execute("""
        INSERT INTO user_usage (user_id, period, starts_on, tokens, cost_usd_nanos)
        SELECT user_id, period, date_trunc(period, created_at AT TIME ZONE 'UTC')::date,
               sum(input_tokens::bigint + output_tokens), sum(estimated_cost * 1000000000)
        FROM llm_usage_events
        CROSS JOIN (VALUES ('day'), ('week')) AS periods(period)
        WHERE currency = 'USD' AND estimated_cost IS NOT NULL
        GROUP BY 1, 2, 3
        ON CONFLICT (user_id, period, starts_on) DO UPDATE
        SET cost_usd_nanos = EXCLUDED.cost_usd_nanos
        """)
    op.execute("""
        CREATE OR REPLACE FUNCTION accumulate_llm_usage() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO user_usage (user_id, period, starts_on, tokens, cost_usd_nanos)
            SELECT NEW.user_id, period,
                   date_trunc(period, NEW.created_at AT TIME ZONE 'UTC')::date,
                   NEW.input_tokens::bigint + NEW.output_tokens,
                   CASE WHEN NEW.currency = 'USD' THEN COALESCE(NEW.estimated_cost, 0) * 1000000000
                        ELSE 0 END
            FROM (VALUES ('day'), ('week')) AS periods(period)
            ON CONFLICT (user_id, period, starts_on) DO UPDATE
                SET tokens = user_usage.tokens + EXCLUDED.tokens,
                    cost_usd_nanos = user_usage.cost_usd_nanos + EXCLUDED.cost_usd_nanos;
            RETURN NEW;
        END;
        $$
        """)


def downgrade():
    op.execute("""
        CREATE OR REPLACE FUNCTION accumulate_llm_usage() RETURNS trigger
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
    op.drop_column("user_usage", "cost_usd_nanos")
    op.drop_column("subscription_plans", "weekly_budget_usd_nanos")
    op.alter_column(
        "llm_usage_events", "estimated_cost",
        existing_type=sa.Numeric(18, 9), type_=sa.Numeric(18, 8),
    )
    op.drop_column("chat_messages", "sources")
