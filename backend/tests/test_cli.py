import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.cli import DEMO_ACCOUNTS, DEMO_FACILITIES, DEMO_REGISTRATIONS, create_super_admin, main, reset_demo, seed_demo
from app.core.db import Base
from app.core.memberships import add_calendar_month, india_month_bounds_utc
from app.core.security import verify_password
from app.models.facility import Facility
from app.models.attendance import Attendance
from app.models.holiday import FacilityHoliday
from app.models.registration import Registration
from app.models.sport import Sport
from app.models.user import User


class OperationsCliTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        self.session_patch = patch("app.cli.SessionLocal", self.session_factory)
        self.session_patch.start()
        self.addCleanup(self.session_patch.stop)
        self.addCleanup(self.engine.dispose)

    def test_create_super_admin_is_normalized_and_idempotent(self):
        password = "StrongAdminPass123"
        self.assertTrue(create_super_admin("  ADMIN@Example.com ", password, "Initial Admin"))
        self.assertFalse(create_super_admin("admin@example.com", "DifferentPass123", "Changed Name"))
        with self.session_factory() as db:
            admins = db.query(User).all()
            self.assertEqual(len(admins), 1)
            self.assertEqual(admins[0].email, "admin@example.com")
            self.assertTrue(verify_password(password, admins[0].hashed_password))

    def test_create_super_admin_refuses_to_promote_existing_user(self):
        with self.session_factory() as db:
            db.add(User(
                email="citizen@example.com",
                hashed_password="existing-hash",
                role="citizen",
                is_active=True,
            ))
            db.commit()
        with self.assertRaisesRegex(ValueError, "non-super-admin"):
            create_super_admin("citizen@example.com", "StrongPass123", "Not Admin")

    def test_demo_seed_is_idempotent_and_reset_preserves_unrelated_accounts(self):
        added, generated = seed_demo("DemoPassword123")
        self.assertEqual(added, len(DEMO_ACCOUNTS))
        self.assertIsNone(generated)
        added, generated = seed_demo("DemoPassword123")
        self.assertEqual(added, 0)
        self.assertIsNone(generated)
        with self.session_factory() as db:
            self.assertEqual(db.query(Facility).count(), len(DEMO_FACILITIES))
            self.assertEqual(db.query(Sport).count(), sum(len(item["sports"]) for item in DEMO_FACILITIES))
            self.assertEqual(db.query(Registration).count(), len(DEMO_REGISTRATIONS))
            self.assertGreater(db.query(Attendance).count(), 0)
            self.assertGreaterEqual(db.query(FacilityHoliday).count(), 3)
            self.assertEqual(
                db.query(User).filter(User.role == "complex_manager").count(),
                2 * len(DEMO_FACILITIES),
            )
            self.assertEqual(
                db.query(User).filter(User.role == "citizen").count(),
                len(DEMO_ACCOUNTS) - 2 * len(DEMO_FACILITIES),
            )
            self.assertGreater(
                db.query(Attendance).filter(Attendance.verification_method == "staff_manual").count(),
                0,
            )
            self.assertTrue(verify_password(
                "DemoPassword123",
                db.query(User).filter(User.email == "demo.citizen.active@example.com").one().hashed_password,
            ))
            for facility in db.query(Facility).all():
                flags = [
                    manager.must_change_password
                    for manager in db.query(User).filter(
                        User.facility_id == facility.id,
                        User.role == "complex_manager",
                    ).all()
                ]
                self.assertIn(False, flags)
                self.assertIn(True, flags)
            db.add(User(
                email="unrelated@example.test",
                hashed_password="unrelated-hash",
                role="citizen",
                is_active=True,
            ))
            db.commit()

        with patch("app.cli.settings.ENVIRONMENT", "development"):
            self.assertEqual(reset_demo(), len(DEMO_ACCOUNTS))
        with self.session_factory() as db:
            self.assertEqual(db.query(User).count(), 1)
            self.assertEqual(db.query(User).one().email, "unrelated@example.test")
            self.assertEqual(db.query(Facility).count(), 0)

    def test_membership_helpers_return_aware_utc_timestamps(self):
        month_start, next_month_start = india_month_bounds_utc(date(2026, 2, 1))
        self.assertIsNotNone(month_start.tzinfo)
        self.assertIsNotNone(next_month_start.tzinfo)
        expires_at = add_calendar_month(month_start)
        self.assertIsNotNone(expires_at.tzinfo)

    def test_database_round_trip_normalizes_timestamps_to_utc(self):
        non_utc = timezone(timedelta(hours=5, minutes=30))
        value = datetime(2026, 1, 1, 5, 30, tzinfo=non_utc)
        with self.session_factory() as db:
            user = User(
                email="utc@example.com",
                hashed_password="hash",
                role="citizen",
                is_active=True,
                created_at=value,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            self.assertEqual(user.created_at, datetime(2026, 1, 1, tzinfo=timezone.utc))
            self.assertEqual(user.created_at.utcoffset(), timedelta(0))

    def test_demo_seed_and_reset_are_blocked_outside_development_by_default(self):
        with patch("app.cli.settings.ENVIRONMENT", "staging"):
            self.assertEqual(main(["seed-demo"]), 2)
            with self.assertRaisesRegex(ValueError, "only permitted in development"):
                reset_demo()


if __name__ == "__main__":
    unittest.main()
