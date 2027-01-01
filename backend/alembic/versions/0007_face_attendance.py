"""Add opt-in face reference and attendance verification method.

Revision ID: 0007_face_attendance
Revises: 0006_sport_schedule
Create Date: 2026-11-29
"""

from alembic import op
import sqlalchemy as sa


revision = "0007_face_attendance"
down_revision = "0006_sport_schedule"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    user_columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    attendance_columns = {
        column["name"] for column in sa.inspect(bind).get_columns("attendance")
    }

    if "face_reference_path" not in user_columns:
        op.add_column("users", sa.Column("face_reference_path", sa.String(), nullable=True))
    if "face_consent_at" not in user_columns:
        op.add_column("users", sa.Column("face_consent_at", sa.DateTime(), nullable=True))
    if "verification_method" not in attendance_columns:
        op.add_column(
            "attendance",
            sa.Column("verification_method", sa.String(), server_default="manual", nullable=False)
        )


def downgrade() -> None:
    op.drop_column("attendance", "verification_method")
    op.drop_column("users", "face_consent_at")
    op.drop_column("users", "face_reference_path")
