import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "85498196514"
down_revision = "85498196513"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "debate_games",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("topic_title", sa.Text(), nullable=False),
        sa.Column("player_position", sa.Text(), nullable=False),
        sa.Column("opponent_position", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.Integer(), nullable=False),
        sa.Column(
            "rematch_of",
            sa.Uuid(),
            sa.ForeignKey("debate_games.id", ondelete="SET NULL"),
        ),
        sa.Column("player_cards", postgresql.JSONB(), nullable=False),
        sa.Column("opponent_cards", postgresql.JSONB(), nullable=False),
        sa.Column("rounds", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("verdict", postgresql.JSONB()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lease_token", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_debate_games_owner_recent",
        "debate_games",
        ["user_id", sa.text("updated_at DESC"), "id"],
    )


def downgrade():
    op.drop_index("ix_debate_games_owner_recent", table_name="debate_games")
    op.drop_table("debate_games")
