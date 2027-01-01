"""Replace hourly and session prices with a monthly membership price.

Revision ID: 0010_monthly_sport_pricing
Revises: 0009_monthly_memberships
Create Date: 2026-11-30
"""

from alembic import op
import sqlalchemy as sa


revision = "0010_monthly_sport_pricing"
down_revision = "0009_monthly_memberships"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("sports")}

    if "monthly_price" not in columns:
        op.add_column(
            "sports",
            sa.Column("monthly_price", sa.Numeric(10, 2), nullable=True)
        )
        columns.add("monthly_price")

    legacy_columns = [
        name for name in ("price_per_session", "price_per_hour") if name in columns
    ]
    if legacy_columns:
        sports = sa.table(
            "sports",
            sa.column("monthly_price", sa.Numeric(10, 2)),
            *(sa.column(name, sa.Numeric(10, 2)) for name in legacy_columns)
        )
        legacy_prices = [getattr(sports.c, name) for name in legacy_columns]
        if {"price_per_session", "price_per_hour"}.issubset(legacy_columns):
            fallback_price = sa.case(
                (
                    sports.c.price_per_session != 0,
                    sports.c.price_per_session
                ),
                else_=sports.c.price_per_hour
            )
        elif len(legacy_prices) > 1:
            fallback_price = sa.func.coalesce(*legacy_prices)
        else:
            fallback_price = legacy_prices[0]
        bind.execute(
            sa.update(sports)
            .where(sports.c.monthly_price.is_(None))
            .values(monthly_price=fallback_price)
        )
        with op.batch_alter_table("sports") as batch_op:
            for name in legacy_columns:
                batch_op.drop_column(name)


def downgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("sports")}
    if "monthly_price" not in columns:
        return

    with op.batch_alter_table("sports") as batch_op:
        if "price_per_hour" not in columns:
            batch_op.add_column(sa.Column("price_per_hour", sa.Numeric(10, 2), nullable=True))
        if "price_per_session" not in columns:
            batch_op.add_column(sa.Column("price_per_session", sa.Numeric(10, 2), nullable=True))

    sports = sa.table(
        "sports",
        sa.column("monthly_price", sa.Numeric(10, 2)),
        sa.column("price_per_hour", sa.Numeric(10, 2)),
        sa.column("price_per_session", sa.Numeric(10, 2))
    )
    bind.execute(
        sa.update(sports).values(
            price_per_hour=sports.c.monthly_price,
            price_per_session=sports.c.monthly_price
        )
    )
    with op.batch_alter_table("sports") as batch_op:
        batch_op.drop_column("monthly_price")
