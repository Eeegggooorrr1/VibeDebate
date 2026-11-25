from alembic import op
import sqlalchemy as sa

revision = "85498196510"
down_revision = "85498196509"
branch_labels = None
depends_on = None


def upgrade():
    personas = sa.table(
        "opponent_personas", sa.column("id", sa.Uuid()), sa.column("key", sa.String())
    )
    chats = sa.table("debate_chats", sa.column("opponent_persona_id", sa.Uuid()))
    removed = personas.c.key.in_(("bureaucrat", "crisis_manager", "salesman"))
    removed_ids = sa.select(personas.c.id).where(removed)
    basic_id = sa.select(personas.c.id).where(personas.c.key == "basic")

    op.execute(
        chats.update()
        .where(chats.c.opponent_persona_id.in_(removed_ids))
        .values(opponent_persona_id=basic_id.scalar_subquery())
    )
    op.execute(personas.delete().where(removed))


def downgrade():
    # Rolling back the schema does not recreate removed catalog data.
    pass
