import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "85498196513"
down_revision = "85498196512"
branch_labels = None
depends_on = None


def questionnaire_columns():
    return (
        sa.Column("level", sa.String(16), nullable=True),
        sa.Column("goals", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column(
            "preferences", postgresql.JSONB(), nullable=False, server_default="{}"
        ),
        sa.Column("preferred_difficulty", sa.Integer(), nullable=True),
        sa.Column(
            "onboarding_completed", sa.Boolean(), nullable=False, server_default="false"
        ),
    )


def upgrade():
    op.execute("LOCK TABLE users, user_interests IN ACCESS EXCLUSIVE MODE")
    op.create_table(
        "user_questionnaires",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        *questionnaire_columns(),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "level IS NULL OR level IN ('beginner','intermediate','advanced')",
            name="level",
        ),
        sa.CheckConstraint(
            "preferred_difficulty IS NULL OR preferred_difficulty BETWEEN 1 AND 3",
            name="difficulty",
        ),
    )
    op.execute("""
        INSERT INTO user_questionnaires
            (user_id, level, goals, preferences, preferred_difficulty, onboarding_completed)
        SELECT id, level, goals, preferences, preferred_difficulty, onboarding_completed
        FROM users
        WHERE onboarding_completed OR level IS NOT NULL OR preferred_difficulty IS NOT NULL
            OR goals <> '[]'::jsonb OR preferences <> '{}'::jsonb
            OR EXISTS (SELECT 1 FROM user_interests WHERE user_id = users.id)
        """)
    op.drop_constraint(
        op.f("fk_user_interests_user_id_users"), "user_interests", type_="foreignkey"
    )
    op.create_foreign_key(
        op.f("fk_user_interests_user_id_user_questionnaires"),
        "user_interests",
        "user_questionnaires",
        ["user_id"],
        ["user_id"],
        ondelete="CASCADE",
    )
    for column in questionnaire_columns():
        op.drop_column("users", column.name)


def downgrade():
    op.execute(
        "LOCK TABLE users, user_questionnaires, user_interests IN ACCESS EXCLUSIVE MODE"
    )
    for column in questionnaire_columns():
        op.add_column("users", column)
    op.execute("""
        UPDATE users
        SET level = q.level, goals = q.goals, preferences = q.preferences,
            preferred_difficulty = q.preferred_difficulty,
            onboarding_completed = q.onboarding_completed
        FROM user_questionnaires AS q
        WHERE users.id = q.user_id
        """)
    op.create_check_constraint(
        "level",
        "users",
        "level IS NULL OR level IN ('beginner','intermediate','advanced')",
    )
    op.create_check_constraint(
        "difficulty",
        "users",
        "preferred_difficulty IS NULL OR preferred_difficulty BETWEEN 1 AND 3",
    )
    op.drop_constraint(
        op.f("fk_user_interests_user_id_user_questionnaires"),
        "user_interests",
        type_="foreignkey",
    )
    op.create_foreign_key(
        op.f("fk_user_interests_user_id_users"),
        "user_interests",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_table("user_questionnaires")
