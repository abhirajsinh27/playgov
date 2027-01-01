"""Add operating_days to sports and create facility_holidays table.

Revision ID: 0016_operating_days_holidays
Revises: 0015_roles_cleanup
Create Date: 2026-12-09
"""

from alembic import op
import sqlalchemy as sa
from app.models.types import GUID, UTCDateTime

revision = "0016_operating_days_holidays"
down_revision = "0015_roles_cleanup"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    sport_columns = {col["name"] for col in inspector.get_columns("sports")}
    if "operating_days" not in sport_columns:
        op.add_column(
            "sports",
            sa.Column(
                "operating_days",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[0, 1, 2, 3, 4, 5]'"),
            ),
        )

    if not inspector.has_table("facility_holidays"):
        op.create_table(
            "facility_holidays",
            sa.Column("id", GUID(), primary_key=True, nullable=False),
            sa.Column("date", sa.Date(), nullable=False, index=True),
            sa.Column("reason", sa.String(), nullable=False),
            sa.Column("facility_id", GUID(), sa.ForeignKey("facilities.id", ondelete="CASCADE"), nullable=True, index=True),
            sa.Column("created_by", GUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", UTCDateTime(), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("facility_holidays")
    op.drop_column("sports", "operating_days")
