import unittest
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException

from app.api.v1.attendance import _create_checkin_record
from app.api.v1.registrations import list_manager_members
from app.core.db import Base
from app.core.memberships import add_calendar_month, india_month, india_month_bounds_utc
from app.models.facility import Facility
from app.models.registration import Registration
from app.models.sport import Sport
from app.models.user import User
from app.schemas.attendance import AttendanceCreate


class MonthlyMembershipTests(unittest.TestCase):
    def test_calendar_month_expiry_clamps_end_of_month_in_india_time(self):
        paid_at = datetime(2026, 1, 31, 12, 0, tzinfo=timezone.utc)

        expires_at = add_calendar_month(paid_at)

        self.assertEqual(expires_at, datetime(2026, 2, 28, 12, 0, tzinfo=timezone.utc))

    def test_registration_month_uses_india_calendar_month(self):
        value = datetime(2026, 11, 30, 20, 0, tzinfo=timezone.utc)

        self.assertEqual(india_month(value), date(2026, 12, 1))

    def test_india_month_bounds_are_utc_aware(self):
        start, end = india_month_bounds_utc(date(2026, 12, 1))

        self.assertEqual(start, datetime(2026, 11, 30, 18, 30, tzinfo=timezone.utc))
        self.assertEqual(end, datetime(2026, 12, 31, 18, 30, tzinfo=timezone.utc))

    def test_database_allows_only_one_registration_per_sport_and_month(self):
        engine = create_engine("sqlite://")
        Registration.__table__.create(engine)
        user_id, facility_id, sport_id = uuid4(), uuid4(), uuid4()
        monthly_registration = {
            "id": uuid4(),
            "user_id": user_id,
            "facility_id": facility_id,
            "sport_id": sport_id,
            "registration_month": date(2026, 11, 1),
            "status": "pending",
            "payment_status": "unpaid",
            "created_at": datetime(2026, 11, 1)
        }

        with engine.connect() as connection:
            connection.execute(Registration.__table__.insert(), monthly_registration)
            connection.commit()
            with self.assertRaises(IntegrityError):
                connection.execute(
                    Registration.__table__.insert(),
                    {**monthly_registration, "id": uuid4()}
                )
            connection.rollback()
            connection.execute(
                Registration.__table__.insert(),
                {
                    **monthly_registration,
                    "id": uuid4(),
                    "registration_month": date(2026, 12, 1)
                }
            )
            connection.commit()

    def test_expired_members_are_hidden_and_cannot_check_in(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        database = sessionmaker(bind=engine)()
        facility = Facility(name="Test Complex")
        sport = Sport(name="Badminton", facility=facility)
        member = User(
            email="expired@example.com",
            hashed_password="hash",
            full_name="Expired Member",
            role="citizen"
        )
        active_member = User(
            email="active@example.com",
            hashed_password="hash",
            full_name="Active Member",
            role="citizen"
        )
        expired_registration = Registration(
            user=member,
            facility=facility,
            sport=sport,
            status="approved",
            payment_status="paid",
            registration_month=date(2026, 10, 1),
            membership_expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)
        )
        active_registration = Registration(
            user=active_member,
            facility=facility,
            sport=sport,
            status="approved",
            payment_status="paid",
            registration_month=date(2026, 11, 1),
            membership_expires_at=datetime.now(timezone.utc) + timedelta(days=1)
        )
        manager = User(
            email="manager@example.com",
            hashed_password="hash",
            role="complex_manager",
            facility=facility
        )
        database.add_all([expired_registration, active_registration, manager])
        database.commit()

        members = list_manager_members(
            search=None,
            sport_id=None,
            status_filter="active",
            offset=0,
            limit=25,
            db=database,
            manager=manager,
        )

        self.assertEqual([membership["id"] for membership in members["items"]], [str(active_registration.id)])
        with self.assertRaises(HTTPException) as raised:
            _create_checkin_record(
                AttendanceCreate(facility_id=facility.id, sport_id=sport.id),
                database,
                member,
                "staff_manual"
            )
        self.assertEqual(raised.exception.status_code, 403)
        database.close()
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
