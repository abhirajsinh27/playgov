"""Track Razorpay webhook events and order expiry.

Revision ID: 0021_payment_event_idempotency
Revises: 0020_merge_0018_heads
"""

from alembic import op
import sqlalchemy as sa

from app.models.types import GUID

revision = "0021_payment_event_idempotency"
down_revision = "0020_merge_0018_heads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "registrations",
        sa.Column("razorpay_order_created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "payment_events",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("provider_event_id", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("registration_id", GUID(), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["registration_id"], ["registrations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_event_id", name="uq_payment_events_provider_event_id"),
    )
    op.create_index(
        "ix_payment_events_registration_id",
        "payment_events",
        ["registration_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_payment_events_registration_id", table_name="payment_events")
    op.drop_table("payment_events")
    op.drop_column("registrations", "razorpay_order_created_at")
