"""Add monthly enrollment periods and membership expiry.

Revision ID: 0009_monthly_memberships
Revises: 0008_razorpay_checkout
Create Date: 2026-11-30
"""

import calendar
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from alembic import op
import sqlalchemy as sa

from app.models.types import GUID


revision = "0009_monthly_memberships"
down_revision = "0008_razorpay_checkout"
branch_labels = None
depends_on = None


def _membership_expiry(paid_at: datetime) -> datetime:
    if paid_at.tzinfo is None:
        paid_at = paid_at.replace(tzinfo=timezone.utc)
    local = paid_at.astimezone(ZoneInfo("Asia/Kolkata"))
    month = local.month % 12 + 1
    year = local.year + (1 if local.month == 12 else 0)
    day = min(local.day, calendar.monthrange(year, month)[1])
    return local.replace(year=year, month=month, day=day).astimezone(
        timezone.utc
    ).replace(tzinfo=None)


def upgrade() -> None:
    bind = op.get_bind()
    columns = {
        column["name"] for column in sa.inspect(bind).get_columns("registrations")
    }

    if "registration_month" not in columns:
        op.add_column(
            "registrations",
            sa.Column("registration_month", sa.Date(), nullable=True)
        )
    if "membership_expires_at" not in columns:
        op.add_column(
            "registrations",
            sa.Column("membership_expires_at", sa.DateTime(), nullable=True)
        )

    registrations = sa.table(
        "registrations",
        sa.column("id", GUID()),
        sa.column("payment_status", sa.String()),
        sa.column("paid_at", sa.DateTime()),
        sa.column("membership_expires_at", sa.DateTime())
    )
    rows = bind.execute(
        sa.select(registrations.c.id, registrations.c.paid_at).where(
            registrations.c.payment_status == "paid",
            registrations.c.paid_at.is_not(None),
            registrations.c.membership_expires_at.is_(None)
        )
    )
    for row in rows:
        bind.execute(
            sa.update(registrations)
            .where(registrations.c.id == row.id)
            .values(membership_expires_at=_membership_expiry(row.paid_at))
        )

    constraints = {
        constraint["name"]
        for constraint in sa.inspect(bind).get_unique_constraints("registrations")
    }
    if "uq_registrations_user_facility_sport_month" not in constraints:
        with op.batch_alter_table("registrations") as batch_op:
            batch_op.create_unique_constraint(
                "uq_registrations_user_facility_sport_month",
                ["user_id", "facility_id", "sport_id", "registration_month"]
            )


def downgrade() -> None:
    with op.batch_alter_table("registrations") as batch_op:
        batch_op.drop_constraint(
            "uq_registrations_user_facility_sport_month",
            type_="unique"
        )
    op.drop_column("registrations", "membership_expires_at")
    op.drop_column("registrations", "registration_month")
