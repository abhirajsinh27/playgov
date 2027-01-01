"""Add daily attendance windows to sports.

Revision ID: 0006_sport_schedule
Revises: 0005_registration_payments
Create Date: 2026-11-29
"""

from alembic import op
import sqlalchemy as sa


revision = "0006_sport_schedule"
down_revision = "0005_registration_payments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("sports")}
    if "start_time" not in columns:
        op.add_column("sports", sa.Column("start_time", sa.Time(), nullable=True))
    if "end_time" not in columns:
        op.add_column("sports", sa.Column("end_time", sa.Time(), nullable=True))


def downgrade() -> None:
    op.drop_column("sports", "end_time")
    op.drop_column("sports", "start_time")
