"""Add registration payment status and amount

Revision ID: 0005_registration_payments
Revises: 0004_sport_pricing
Create Date: 2026-11-24
"""

from alembic import op
import sqlalchemy as sa


revision = "0005_registration_payments"
down_revision = "0004_sport_pricing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("registrations")}
    if "payment_status" not in columns:
        op.add_column(
            "registrations",
            sa.Column("payment_status", sa.String(), server_default="unpaid", nullable=False)
        )
    if "amount_paid" not in columns:
        op.add_column("registrations", sa.Column("amount_paid", sa.Numeric(10, 2), nullable=True))
    if "paid_at" not in columns:
        op.add_column("registrations", sa.Column("paid_at", sa.DateTime(), nullable=True))
    if "payment_reference" not in columns:
        op.add_column("registrations", sa.Column("payment_reference", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("registrations", "payment_reference")
    op.drop_column("registrations", "paid_at")
    op.drop_column("registrations", "amount_paid")
    op.drop_column("registrations", "payment_status")
