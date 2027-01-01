import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


MIGRATION_FILE = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "0010_monthly_sport_pricing.py"
)
SPEC = importlib.util.spec_from_file_location("monthly_sport_pricing_migration", MIGRATION_FILE)
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


class MonthlySportPricingMigrationTests(unittest.TestCase):
    def test_upgrade_backfills_the_effective_monthly_charge_then_drops_old_prices(self):
        engine = create_engine("sqlite://")
        with engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE sports ("
                "id INTEGER PRIMARY KEY, "
                "price_per_hour NUMERIC(10, 2), "
                "price_per_session NUMERIC(10, 2))"
            ))
            connection.execute(text(
                "INSERT INTO sports (id, price_per_hour, price_per_session) VALUES "
                "(1, 100, 125.50), "
                "(2, 80, NULL), "
                "(3, 70, 0), "
                "(4, NULL, NULL)"
            ))
            operations = Operations(MigrationContext.configure(connection))
            with patch.object(MIGRATION, "op", operations):
                MIGRATION.upgrade()

            columns = {column["name"] for column in inspect(connection).get_columns("sports")}
            self.assertEqual(columns, {"id", "monthly_price"})
            prices = connection.execute(
                text("SELECT id, monthly_price FROM sports ORDER BY id")
            ).all()

        self.assertEqual(
            [(row.id, float(row.monthly_price) if row.monthly_price is not None else None) for row in prices],
            [(1, 125.5), (2, 80.0), (3, 70.0), (4, None)]
        )
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
