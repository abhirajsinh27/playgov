"""Add facility assignment for staff users

Revision ID: 0002_user_facility_assignment
Revises: 0001_initial_tables
Create Date: 2026-11-23
"""

from alembic import op
import sqlalchemy as sa
from app.models.types import GUID


revision = "0002_user_facility_assignment"
down_revision = "0001_initial_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("users")}
    foreign_keys = {fk["name"] for fk in inspector.get_foreign_keys("users")}
    if bind.dialect.name == "sqlite":
        if "facility_id" not in columns or "fk_users_facility_id" not in foreign_keys:
            with op.batch_alter_table("users") as batch_op:
                if "facility_id" not in columns:
                    batch_op.add_column(sa.Column("facility_id", GUID(), nullable=True))
                if "fk_users_facility_id" not in foreign_keys:
                    batch_op.create_foreign_key(
                        "fk_users_facility_id",
                        "facilities",
                        ["facility_id"],
                        ["id"],
                        ondelete="SET NULL",
                    )
    else:
        if "facility_id" not in columns:
            op.add_column("users", sa.Column("facility_id", GUID(), nullable=True))
        if "fk_users_facility_id" not in foreign_keys:
            op.create_foreign_key(
                "fk_users_facility_id",
                "users",
                "facilities",
                ["facility_id"],
                ["id"],
                ondelete="SET NULL",
            )

def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("users")}
    foreign_keys = {fk["name"] for fk in inspector.get_foreign_keys("users")}
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("users") as batch_op:
            if "fk_users_facility_id" in foreign_keys:
                batch_op.drop_constraint("fk_users_facility_id", type_="foreignkey")
            if "facility_id" in columns:
                batch_op.drop_column("facility_id")
    else:
        if "fk_users_facility_id" in foreign_keys:
            op.drop_constraint("fk_users_facility_id", "users", type_="foreignkey")
        if "facility_id" in columns:
            op.drop_column("users", "facility_id")
