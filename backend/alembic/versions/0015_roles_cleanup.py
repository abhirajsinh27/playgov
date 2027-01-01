"""Migrate legacy admin users to complex_manager.

Revision ID: 0015_roles_cleanup
Revises: 0014_token_version_repair
Create Date: 2026-12-09
"""

from alembic import op

revision = "0015_roles_cleanup"
down_revision = "0014_token_version_repair"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE users SET role = 'complex_manager' WHERE role = 'admin'")


def downgrade() -> None:
    # Legacy 'admin' role was retired in favor of 'complex_manager'.
    pass
