"""add printed_at and cancel_reason to orders

Revision ID: 0005_orders_printed_cancel
Revises: 0004_orders_audit
Create Date: 2026-12-16 18:05:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_orders_printed_cancel"
down_revision: str | None = "0004_orders_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("printed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("orders", sa.Column("cancel_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "cancel_reason")
    op.drop_column("orders", "printed_at")
