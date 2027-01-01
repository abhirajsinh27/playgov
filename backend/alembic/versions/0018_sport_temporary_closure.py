"""Add temporary closure fields to sports.

Revision ID: 0018_sport_temporary_closure
Revises: 0017_membership_core
Create Date: 2026-12-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0018_sport_temporary_closure"
down_revision = "0017_membership_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("sports")}
    if "is_temporarily_closed" not in cols:
        op.add_column(
            "sports",
            sa.Column("is_temporarily_closed", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    if "closure_reason" not in cols:
        op.add_column("sports", sa.Column("closure_reason", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("sports", "closure_reason")
    op.drop_column("sports", "is_temporarily_closed")
