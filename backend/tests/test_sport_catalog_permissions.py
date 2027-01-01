import unittest
from datetime import time
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1.facilities import add_sport_to_facility, update_sport, update_sport_schedule
from app.models.facility import Facility
from app.models.sport import Sport
from app.schemas.sport import SportCreate, SportScheduleUpdate, SportUpdate


class FakeQuery:
    def __init__(self, value):
        self.value = value

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self.value


class FakeDatabase:
    def __init__(self, facility=None, sport=None):
        self.facility = facility
        self.sport = sport
        self.added = []
        self.committed = False

    def query(self, model):
        if model is Facility:
            return FakeQuery(self.facility)
        if model is Sport:
            return FakeQuery(self.sport)
        raise AssertionError(f"Unexpected query model: {model}")

    def add(self, value):
        self.added.append(value)

    def flush(self):
        return None

    def commit(self):
        self.committed = True

    def refresh(self, value):
        return None


class SportCatalogPermissionTests(unittest.TestCase):
    def test_manager_can_add_sport_to_assigned_complex(self):
        facility_id = uuid4()
        db = FakeDatabase(facility=SimpleNamespace(id=facility_id))
        manager = SimpleNamespace(role="complex_manager", facility_id=facility_id, id=uuid4())

        created = add_sport_to_facility(
            facility_id,
            SportCreate(
                name="Badminton",
                monthly_price=250,
                start_time=time(8, 0),
                end_time=time(10, 0)
            ),
            db,
            manager
        )

        self.assertIs(created, db.added[0])
        self.assertEqual(created.facility_id, facility_id)
        self.assertTrue(db.committed)

    def test_manager_cannot_add_sport_to_another_complex(self):
        manager = SimpleNamespace(role="complex_manager", facility_id=uuid4())

        with self.assertRaises(HTTPException) as raised:
            add_sport_to_facility(
                uuid4(),
                SportCreate(
                    name="Badminton",
                    monthly_price=250,
                    start_time=time(8, 0),
                    end_time=time(10, 0)
                ),
                FakeDatabase(),
                manager
            )

        self.assertEqual(raised.exception.status_code, 403)

    def test_manager_can_edit_sport_details_in_assigned_complex(self):
        facility_id = uuid4()
        sport = SimpleNamespace(
            id=uuid4(),
            facility_id=facility_id,
            name="Badminton",
            description="Old description",
            monthly_price=200,
            start_time=time(8, 0),
            end_time=time(10, 0)
        )
        db = FakeDatabase(sport=sport)
        manager = SimpleNamespace(role="complex_manager", facility_id=facility_id, id=uuid4())

        updated = update_sport(
            facility_id,
            sport.id,
            SportUpdate(name="  Tennis  ", monthly_price=150),
            db,
            manager
        )

        self.assertIs(updated, sport)
        self.assertEqual(sport.name, "Tennis")
        self.assertEqual(sport.monthly_price, 150)
        self.assertEqual(sport.description, "Old description")
        self.assertTrue(db.committed)

    def test_sport_price_must_be_positive(self):
        for price in (None, 0, -1):
            with self.subTest(price=price):
                with self.assertRaises(ValidationError):
                    SportCreate(
                        name="Badminton",
                        monthly_price=price,
                        start_time=time(8, 0),
                        end_time=time(10, 0)
                    )

    def test_manager_cannot_change_schedule_for_another_complex(self):
        sport = SimpleNamespace(
            id=uuid4(),
            facility_id=uuid4(),
            start_time=time(8, 0),
            end_time=time(10, 0)
        )
        manager = SimpleNamespace(role="complex_manager", facility_id=uuid4())

        with self.assertRaises(HTTPException) as raised:
            update_sport_schedule(
                sport.id,
                SportScheduleUpdate(start_time=time(9, 0), end_time=time(11, 0)),
                FakeDatabase(sport=sport),
                manager
            )

        self.assertEqual(raised.exception.status_code, 403)

    def test_manager_can_set_schedule_for_assigned_sport(self):
        facility_id = uuid4()
        sport = SimpleNamespace(
            id=uuid4(),
            facility_id=facility_id,
            start_time=time(8, 0),
            end_time=time(10, 0)
        )
        db = FakeDatabase(sport=sport)
        manager = SimpleNamespace(role="complex_manager", facility_id=facility_id, id=uuid4())

        updated = update_sport_schedule(
            sport.id,
            SportScheduleUpdate(start_time=time(9, 0), end_time=time(11, 0)),
            db,
            manager
        )

        self.assertIs(updated, sport)
        self.assertEqual(sport.start_time, time(9, 0))
        self.assertEqual(sport.end_time, time(11, 0))
        self.assertTrue(db.committed)

    def test_admin_cannot_manage_sport_catalog(self):
        facility_id = uuid4()
        admin = SimpleNamespace(role="admin", facility_id=facility_id)

        with self.assertRaises(HTTPException) as raised:
            add_sport_to_facility(
                facility_id,
                SportCreate(
                    name="Badminton",
                    monthly_price=250,
                    start_time=time(8, 0),
                    end_time=time(10, 0)
                ),
                FakeDatabase(facility=SimpleNamespace(id=facility_id)),
                admin
            )

        self.assertEqual(raised.exception.status_code, 403)

    def test_sport_update_requires_non_empty_name_and_some_fields(self):
        for value in ("", "   ", None):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    SportUpdate(name=value)
        with self.assertRaises(ValidationError):
            SportUpdate()


if __name__ == "__main__":
    unittest.main()
