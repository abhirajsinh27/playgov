"""Add citizen profile fields, sport capacity, and registration rejection/suspension/receipt fields.

Revision ID: 0017_membership_core
Revises: 0016_operating_days_holidays
Create Date: 2026-12-09
"""

from alembic import op
import sqlalchemy as sa
from app.models.types import UTCDateTime

revision = "0017_membership_core"
down_revision = "0016_operating_days_holidays"
branch_labels = None
depends_on = None


def _add_col_if_missing(inspector, table: str, column: sa.Column) -> None:
    cols = {c["name"] for c in inspector.get_columns(table)}
    if column.name not in cols:
        op.add_column(table, column)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    for col in (
        sa.Column("phone", sa.String(), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("address", sa.String(), nullable=True),
        sa.Column("emergency_contact_name", sa.String(), nullable=True),
        sa.Column("emergency_contact_phone", sa.String(), nullable=True),
    ):
        _add_col_if_missing(inspector, "users", col)

    _add_col_if_missing(inspector, "sports", sa.Column("capacity", sa.Integer(), nullable=True))

    for col in (
        sa.Column("rejection_reason", sa.String(), nullable=True),
        sa.Column("suspended_at", UTCDateTime(), nullable=True),
        sa.Column("suspension_reason", sa.String(), nullable=True),
        sa.Column("receipt_number", sa.String(), nullable=True),
    ):
        _add_col_if_missing(inspector, "registrations", col)

    indexes = {idx["name"] for idx in inspector.get_indexes("registrations")}
    if "ix_registrations_receipt_number" not in indexes:
        op.create_index("ix_registrations_receipt_number", "registrations", ["receipt_number"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_registrations_receipt_number", table_name="registrations")
    op.drop_column("registrations", "receipt_number")
    op.drop_column("registrations", "suspension_reason")
    op.drop_column("registrations", "suspended_at")
    op.drop_column("registrations", "rejection_reason")
    op.drop_column("sports", "capacity")
    op.drop_column("users", "emergency_contact_phone")
    op.drop_column("users", "emergency_contact_name")
    op.drop_column("users", "address")
    op.drop_column("users", "date_of_birth")
    op.drop_column("users", "phone")
