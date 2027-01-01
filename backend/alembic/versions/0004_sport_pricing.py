"""Add sport hourly and per-session pricing

Revision ID: 0004_sport_pricing
Revises: 0003_complex_manager_role
Create Date: 2026-11-24
"""

from alembic import op
import sqlalchemy as sa


revision = "0004_sport_pricing"
down_revision = "0003_complex_manager_role"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("sports")}
    if "price_per_hour" not in columns:
        op.add_column("sports", sa.Column("price_per_hour", sa.Numeric(10, 2), nullable=True))
    if "price_per_session" not in columns:
        op.add_column("sports", sa.Column("price_per_session", sa.Numeric(10, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("sports", "price_per_session")
    op.drop_column("sports", "price_per_hour")
