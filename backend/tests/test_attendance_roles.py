import asyncio
import unittest
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException

from app.api.v1.attendance import (
    kiosk_face_check_in,
    router,
)


class AttendanceRoleTests(unittest.TestCase):
    def test_only_complex_managers_can_operate_kiosk(self):
        for role in ("citizen", "super_admin"):
            with self.subTest(role=role):
                manager_user = SimpleNamespace(role=role, facility_id=None, id=uuid4())

                with self.assertRaises(HTTPException) as raised:
                    asyncio.run(kiosk_face_check_in(
                        uuid4(),
                        uuid4(),
                        None,
                        None,
                        manager_user
                    ))

                self.assertEqual(raised.exception.status_code, 403)
                self.assertIn("Only complex managers", raised.exception.detail)

    def test_complex_manager_cannot_scan_for_another_facility(self):
        assigned_facility_id = uuid4()
        manager = SimpleNamespace(
            role="complex_manager",
            facility_id=assigned_facility_id,
            id=uuid4()
        )

        with self.assertRaises(HTTPException) as raised:
            asyncio.run(kiosk_face_check_in(
                uuid4(),
                uuid4(),
                None,
                None,
                manager
            ))

        self.assertEqual(raised.exception.status_code, 403)
        self.assertIn("assigned complex", raised.exception.detail)

    def test_legacy_attendance_routes_are_removed(self):
        routes = {
            (route.path, method)
            for route in router.routes
            for method in getattr(route, "methods", set())
        }

        for path in ("/attendance/in", "/attendance/out", "/attendance/face/in", "/attendance/kiosk/manual-in"):
            self.assertFalse(any(route_path == path for route_path, _ in routes), path)
        self.assertIn(("/attendance/manager/manual-entry", "POST"), routes)


if __name__ == "__main__":
    unittest.main()
