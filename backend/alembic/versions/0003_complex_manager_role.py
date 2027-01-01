"""Rename the staff admin role to complex_manager

Revision ID: 0003_complex_manager_role
Revises: 0002_user_facility_assignment
Create Date: 2026-11-23
"""

from alembic import op


revision = "0003_complex_manager_role"
down_revision = "0002_user_facility_assignment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE users SET role = 'complex_manager' WHERE role = 'admin'")


def downgrade() -> None:
    op.execute("UPDATE users SET role = 'admin' WHERE role = 'complex_manager'")
