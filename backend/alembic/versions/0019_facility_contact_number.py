"""Add facility contact number.

Revision ID: 0019_facility_contact_number
Revises: 0018_manager_password_recorder
"""

from alembic import op
import sqlalchemy as sa

revision = "0019_facility_contact_number"
down_revision = "0018_manager_password_recorder"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("facilities")}
    if "contact_number" not in columns:
        op.add_column("facilities", sa.Column("contact_number", sa.String(), nullable=True))


def downgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("facilities")}
    if "contact_number" in columns:
        op.drop_column("facilities", "contact_number")
