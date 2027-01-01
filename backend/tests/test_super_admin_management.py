import asyncio
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from pypdf import PdfWriter
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.v1.facilities import delete_facility, delete_sport
from app.api.v1.registrations import create_admin_registration, delete_registration
from app.core.config import settings
from app.core.db import Base
from app.core.registration_files import read_registration_letter
from app.models.attendance import Attendance
from app.models.facility import Facility
from app.models.registration import Registration
from app.models.sport import Sport
from app.models.user import User


class SuperAdminManagementTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        Base.metadata.create_all(self.engine)
        self.database = sessionmaker(bind=self.engine)()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.media_dir = Path(self.temp_dir.name) / "media"
        self.upload_dir = Path(self.temp_dir.name) / "private_uploads"
        self.settings_patch = patch.object(settings, "MEDIA_ROOT", str(self.media_dir))
        self.settings_patch.start()
        self.upload_settings_patch = patch.object(settings, "UPLOAD_ROOT", str(self.upload_dir))
        self.upload_settings_patch.start()
        self.storage_settings_patch = patch.object(settings, "STORAGE_BACKEND", "local")
        self.storage_settings_patch.start()

    def tearDown(self):
        self.storage_settings_patch.stop()
        self.upload_settings_patch.stop()
        self.settings_patch.stop()
        self.database.close()
        self.engine.dispose()
        self.temp_dir.cleanup()

    @staticmethod
    def _valid_pdf():
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        output = BytesIO()
        writer.write(output)
        return output.getvalue()

    def _create_complex(self):
        facility = Facility(name="Test Complex")
        sport = Sport(name="Badminton", facility=facility)
        self.database.add(facility)
        self.database.commit()
        return facility, sport

    def _create_user(self, email, role, facility=None):
        user = User(
            email=email,
            hashed_password="hash",
            role=role,
            facility=facility,
            is_active=True
        )
        self.database.add(user)
        self.database.commit()
        return user

    def _create_registration(self, user, facility, sport, filename="letter.pdf"):
        letters_dir = self.media_dir / "doctor_letters"
        letters_dir.mkdir(parents=True, exist_ok=True)
        (letters_dir / filename).write_bytes(b"certificate")
        registration = Registration(
            user=user,
            facility=facility,
            sport=sport,
            doctor_letter_path=f"/media/doctor_letters/{filename}",
            status="pending",
            payment_status="unpaid"
        )
        self.database.add(registration)
        self.database.commit()
        return registration

    def test_facility_delete_removes_dependents_and_unassigns_managers(self):
        facility, sport = self._create_complex()
        admin = self._create_user("super@example.test", "super_admin")
        citizen = self._create_user("citizen@example.test", "citizen")
        manager = self._create_user("manager@example.test", "complex_manager", facility)
        self._create_registration(citizen, facility, sport)
        self.database.add(Attendance(
            user_id=citizen.id,
            facility_id=facility.id,
            sport_id=sport.id,
            type="in"
        ))
        self.database.commit()

        delete_facility(facility.id, self.database, admin)

        self.assertEqual(self.database.query(Facility).count(), 0)
        self.assertEqual(self.database.query(Sport).count(), 0)
        self.assertEqual(self.database.query(Registration).count(), 0)
        self.assertEqual(self.database.query(Attendance).count(), 0)
        self.assertIsNone(self.database.query(User).filter(User.id == manager.id).one().facility_id)
        self.assertFalse((self.media_dir / "doctor_letters" / "letter.pdf").exists())

    def test_sport_delete_removes_its_registrations_attendance_and_letter(self):
        facility, sport = self._create_complex()
        admin = self._create_user("super@example.test", "super_admin")
        citizen = self._create_user("citizen@example.test", "citizen")
        self._create_registration(citizen, facility, sport)
        self.database.add(Attendance(
            user_id=citizen.id,
            facility_id=facility.id,
            sport_id=sport.id,
            type="in"
        ))
        self.database.commit()

        delete_sport(facility.id, sport.id, self.database, admin)

        self.assertEqual(self.database.query(Sport).count(), 0)
        self.assertEqual(self.database.query(Registration).count(), 0)
        self.assertEqual(self.database.query(Attendance).count(), 0)
        self.assertFalse((self.media_dir / "doctor_letters" / "letter.pdf").exists())

    def test_admin_created_registration_stays_pending_and_unpaid(self):
        facility, sport = self._create_complex()
        citizen = self._create_user("citizen@example.test", "citizen")
        admin = self._create_user("super@example.test", "super_admin")
        upload = UploadFile(filename="clearance.pdf", file=BytesIO(self._valid_pdf()))

        registration = asyncio.run(create_admin_registration(
            citizen.id,
            facility.id,
            sport.id,
            upload,
            self.database,
            admin
        ))

        self.assertEqual(registration.status, "pending")
        self.assertEqual(registration.payment_status, "unpaid")
        self.assertEqual(registration.amount_paid, None)
        self.assertEqual(registration.membership_expires_at, None)
        contents, content_type, extension = read_registration_letter(registration.doctor_letter_path)
        self.assertTrue(contents.startswith(b"%PDF-"))
        self.assertEqual(content_type, "application/pdf")
        self.assertEqual(extension, ".pdf")
        self.assertIsNotNone(registration.registration_month)

    def test_non_super_admin_cannot_create_manual_registration(self):
        citizen = self._create_user("citizen@example.test", "citizen")
        with self.assertRaises(HTTPException) as raised:
            asyncio.run(create_admin_registration(
                uuid4(),
                uuid4(),
                uuid4(),
                UploadFile(filename="clearance.pdf", file=BytesIO(self._valid_pdf())),
                self.database,
                citizen
            ))
        self.assertEqual(raised.exception.status_code, 403)

    def test_registration_delete_removes_uploaded_letter(self):
        facility, sport = self._create_complex()
        admin = self._create_user("super@example.test", "super_admin")
        citizen = self._create_user("citizen@example.test", "citizen")
        registration = self._create_registration(citizen, facility, sport)

        delete_registration(registration.id, self.database, admin)

        self.assertEqual(self.database.query(Registration).count(), 0)
        self.assertFalse((self.media_dir / "doctor_letters" / "letter.pdf").exists())


if __name__ == "__main__":
    unittest.main()
