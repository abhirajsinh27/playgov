import unittest
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1.facilities import update_facility
from app.models.facility import Facility
from app.schemas.facility import FacilityUpdate


class FakeQuery:
    def __init__(self, value):
        self.value = value

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self.value


class FakeDatabase:
    def __init__(self, facility):
        self.facility = facility
        self.committed = False

    def query(self, model):
        if model is not Facility:
            raise AssertionError(f"Unexpected query model: {model}")
        return FakeQuery(self.facility)

    def add(self, value):
        return None

    def commit(self):
        self.committed = True

    def refresh(self, facility):
        return None


class FacilityEditPermissionTests(unittest.TestCase):
    def test_manager_can_edit_assigned_facility(self):
        facility_id = uuid4()
        facility = SimpleNamespace(
            id=facility_id,
            name="Old name",
            address="Old address",
            capacity=100,
            description="Old description"
        )
        db = FakeDatabase(facility)
        manager = SimpleNamespace(role="complex_manager", facility_id=facility_id, id=uuid4())

        updated = update_facility(
            facility_id,
            FacilityUpdate(name="  New name  ", address="New address"),
            db,
            manager
        )

        self.assertIs(updated, facility)
        self.assertEqual(facility.name, "New name")
        self.assertEqual(facility.address, "New address")
        self.assertEqual(facility.capacity, 100)
        self.assertTrue(db.committed)

    def test_manager_cannot_edit_another_facility(self):
        manager = SimpleNamespace(role="complex_manager", facility_id=uuid4())

        with self.assertRaises(HTTPException) as raised:
            update_facility(
                uuid4(),
                FacilityUpdate(name="Unauthorized change"),
                FakeDatabase(None),
                manager
            )

        self.assertEqual(raised.exception.status_code, 403)

    def test_admin_cannot_edit_facility(self):
        manager = SimpleNamespace(role="admin", facility_id=uuid4())

        with self.assertRaises(HTTPException) as raised:
            update_facility(
                manager.facility_id,
                FacilityUpdate(name="Unauthorized change"),
                FakeDatabase(None),
                manager
            )

        self.assertEqual(raised.exception.status_code, 403)

    def test_super_admin_can_edit_any_facility(self):
        facility_id = uuid4()
        facility = SimpleNamespace(id=facility_id, name="Old name")
        db = FakeDatabase(facility)
        super_admin = SimpleNamespace(role="super_admin", facility_id=None, id=uuid4())

        updated = update_facility(
            facility_id,
            FacilityUpdate(name="New name"),
            db,
            super_admin
        )

        self.assertEqual(updated.name, "New name")
        self.assertTrue(db.committed)

    def test_update_requires_a_non_empty_name_when_provided(self):
        for value in ("", "   ", None):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    FacilityUpdate(name=value)

    def test_update_requires_at_least_one_field(self):
        with self.assertRaises(ValidationError):
            FacilityUpdate()


if __name__ == "__main__":
    unittest.main()
