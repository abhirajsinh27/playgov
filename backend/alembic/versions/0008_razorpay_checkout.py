"""Add Razorpay order tracking to registrations.

Revision ID: 0008_razorpay_checkout
Revises: 0007_face_attendance
Create Date: 2026-11-29
"""

from alembic import op
import sqlalchemy as sa


revision = "0008_razorpay_checkout"
down_revision = "0007_face_attendance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("registrations")}
    indexes = {index["name"] for index in inspector.get_indexes("registrations")}

    if "razorpay_order_id" not in columns:
        op.add_column(
            "registrations",
            sa.Column("razorpay_order_id", sa.String(), nullable=True)
        )
    if "payment_amount" not in columns:
        op.add_column(
            "registrations",
            sa.Column("payment_amount", sa.Numeric(10, 2), nullable=True)
        )
    if "ix_registrations_razorpay_order_id" not in indexes:
        op.create_index(
            "ix_registrations_razorpay_order_id",
            "registrations",
            ["razorpay_order_id"],
            unique=True
        )


def downgrade() -> None:
    op.drop_index("ix_registrations_razorpay_order_id", table_name="registrations")
    op.drop_column("registrations", "payment_amount")
    op.drop_column("registrations", "razorpay_order_id")
