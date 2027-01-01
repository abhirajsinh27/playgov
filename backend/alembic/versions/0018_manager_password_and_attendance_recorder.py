"""Add forced manager password changes and attendance recorder attribution.

Revision ID: 0018_manager_password_recorder
Revises: 0017_membership_core
"""

from alembic import op
import sqlalchemy as sa
from app.models.types import GUID

revision = "0018_manager_password_recorder"
down_revision = "0017_membership_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    user_columns = {column["name"] for column in inspector.get_columns("users")}
    if "must_change_password" not in user_columns:
        op.add_column(
            "users",
            sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        if bind.dialect.name != "sqlite":
            op.alter_column("users", "must_change_password", server_default=None)

    attendance_columns = {
        column["name"] for column in inspector.get_columns("attendance")
    }
    if "recorded_by_user_id" not in attendance_columns:
        column = sa.Column(
            "recorded_by_user_id",
            GUID(),
            sa.ForeignKey(
                "users.id",
                ondelete="SET NULL",
                name="fk_attendance_recorded_by_user_id_users",
            ),
            nullable=True,
        )
        if bind.dialect.name == "sqlite":
            with op.batch_alter_table("attendance") as batch_op:
                batch_op.add_column(column)
        else:
            op.add_column("attendance", column)


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("attendance") as batch_op:
            batch_op.drop_column("recorded_by_user_id")
    else:
        op.drop_column("attendance", "recorded_by_user_id")
    op.drop_column("users", "must_change_password")
