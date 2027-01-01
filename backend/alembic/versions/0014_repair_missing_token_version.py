"""Repair databases stamped at head without the user token-version column.

Revision ID: 0014_token_version_repair
Revises: 0013_utc_timestamps_indexes
Create Date: 2026-12-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0014_token_version_repair"
down_revision = "0013_utc_timestamps_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    if "token_version" not in columns:
        op.add_column(
            "users",
            sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
        )


def downgrade() -> None:
    # Keep the repaired column: it is required by the auth model even if this
    # compatibility revision is rolled back.
    pass
