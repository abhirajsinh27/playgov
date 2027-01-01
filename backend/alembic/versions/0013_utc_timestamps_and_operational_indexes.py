"""Use timezone-aware UTC timestamps and add operational query indexes.

Revision ID: 0013_utc_timestamps_and_operational_indexes
Revises: 0012_private_letter_storage
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa

revision = "0013_utc_timestamps_indexes"
down_revision = "0012_private_letter_storage"
branch_labels = None
depends_on = None

TIMESTAMP_COLUMNS = {
    "users": ("face_consent_at", "created_at"),
    "facilities": ("created_at",),
    "sports": ("created_at",),
    "registrations": ("paid_at", "membership_expires_at", "created_at"),
    "attendance": ("timestamp",),
    "refresh_tokens": ("expires_at", "family_expires_at", "revoked_at", "created_at"),
    "audit_logs": ("created_at",),
}

INDEXES = (
    ("ix_registrations_user_status", "registrations", ("user_id", "status")),
    (
        "ix_registrations_facility_sport_status",
        "registrations",
        ("facility_id", "sport_id", "status"),
    ),
    (
        "ix_registrations_facility_membership",
        "registrations",
        ("facility_id", "status", "payment_status", "membership_expires_at"),
    ),
    (
        "ix_attendance_user_facility_sport_timestamp",
        "attendance",
        ("user_id", "facility_id", "sport_id", "timestamp"),
    ),
    (
        "ix_attendance_facility_sport_timestamp",
        "attendance",
        ("facility_id", "sport_id", "timestamp"),
    ),
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table, columns in TIMESTAMP_COLUMNS.items():
            for column in columns:
                op.alter_column(
                    table,
                    column,
                    existing_type=sa.DateTime(),
                    type_=sa.DateTime(timezone=True),
                    postgresql_using=f'"{column}" AT TIME ZONE \'UTC\'',
                )

    inspector = sa.inspect(bind)
    for name, table, columns in INDEXES:
        existing = {index["name"] for index in inspector.get_indexes(table)}
        if name not in existing:
            op.create_index(name, table, list(columns), unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    for name, table, _ in reversed(INDEXES):
        inspector = sa.inspect(bind)
        if name in {index["name"] for index in inspector.get_indexes(table)}:
            op.drop_index(name, table_name=table)

    if bind.dialect.name == "postgresql":
        for table, columns in TIMESTAMP_COLUMNS.items():
            for column in columns:
                op.alter_column(
                    table,
                    column,
                    existing_type=sa.DateTime(timezone=True),
                    type_=sa.DateTime(),
                    postgresql_using=f'"{column}" AT TIME ZONE \'UTC\'',
                )
