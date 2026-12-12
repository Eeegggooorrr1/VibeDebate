from alembic import op
import sqlalchemy as sa

revision = "85498196518"
down_revision = "85498196517"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("payment_transactions", sa.Column("receipt_status", sa.String(20)))
    op.execute("""
        UPDATE payment_transactions AS payment
        SET receipt_status = COALESCE((
            SELECT receipt.status
            FROM payment_receipts AS receipt
            WHERE receipt.payment_id = payment.id
              AND receipt.fiscal_data->>'type' = 'payment'
            ORDER BY CASE receipt.status
                WHEN 'succeeded' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END
            LIMIT 1
        ), 'pending')
        WHERE payment.receipt_expected AND payment.status <> 'canceled'
    """)
    op.execute("""
        UPDATE payment_transactions SET next_attempt_at = now()
        WHERE next_attempt_at IS NULL AND (
            status IN ('created', 'pending') OR
            (status = 'succeeded' AND receipt_status = 'pending')
        )
    """)


def downgrade():
    op.drop_column("payment_transactions", "receipt_status")
