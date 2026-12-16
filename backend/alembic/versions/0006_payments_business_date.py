"""payments business_date and order_snapshot

Revision ID: 0006_payments_business_date
Revises: 0005_orders_printed_cancel
Create Date: 2026-12-16 18:32:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_payments_business_date"
down_revision: str | None = "0005_orders_printed_cancel"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("business_date", sa.Date(), nullable=True))
    op.add_column(
        "orders",
        sa.Column("order_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_index(op.f("ix_orders_business_date"), "orders", ["business_date"], unique=False)

    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("paid_by", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("received_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("change_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("ticket_object_key", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"]),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"]),
        sa.ForeignKeyConstraint(["paid_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("branch_id", "idempotency_key", name="uq_payment_idempotency"),
    )
    op.create_index(op.f("ix_payments_branch_id"), "payments", ["branch_id"], unique=False)
    op.create_index(op.f("ix_payments_business_date"), "payments", ["business_date"], unique=False)
    op.create_index(op.f("ix_payments_order_id"), "payments", ["order_id"], unique=False)

    op.execute("GRANT SELECT, INSERT, UPDATE ON payments TO pos_app;")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO pos_app;")

    op.execute("ALTER TABLE payments ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE payments FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY payments_tenant_isolation ON payments
            USING (
                current_setting('app.current_role', true) = 'owner'
                OR branch_id = NULLIF(current_setting('app.current_branch_id', true), '')::integer
            )
            WITH CHECK (
                current_setting('app.current_role', true) = 'owner'
                OR branch_id = NULLIF(current_setting('app.current_branch_id', true), '')::integer
            );
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS payments_tenant_isolation ON payments;")
    op.execute("ALTER TABLE payments DISABLE ROW LEVEL SECURITY;")
    op.drop_index(op.f("ix_payments_order_id"), table_name="payments")
    op.drop_index(op.f("ix_payments_business_date"), table_name="payments")
    op.drop_index(op.f("ix_payments_branch_id"), table_name="payments")
    op.drop_table("payments")

    op.drop_index(op.f("ix_orders_business_date"), table_name="orders")
    op.drop_column("orders", "order_snapshot")
    op.drop_column("orders", "business_date")
