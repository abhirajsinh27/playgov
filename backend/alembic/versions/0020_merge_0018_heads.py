"""Merge the parallel 0018 migration branches.

Revision ID: 0020_merge_0018_heads
Revises: 0018_sport_temporary_closure, 0019_facility_contact_number
"""

revision = "0020_merge_0018_heads"
down_revision = ("0018_sport_temporary_closure", "0019_facility_contact_number")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
