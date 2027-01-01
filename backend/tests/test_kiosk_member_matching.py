import asyncio
import tempfile
import unittest
from datetime import datetime, time, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from app.api.v1 import attendance
from app.core.face_recognition import FACE_TEMPLATE_PREFIX
from app.models.registration import Registration
from app.models.sport import Sport


class FakeQuery:
    def __init__(self, value):
        self.value = value

    def join(self, *args, **kwargs):
        return self

    def options(self, *args, **kwargs):
        return self

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self.value

    def all(self):
        return self.value


class FakeDatabase:
    def __init__(self, sport, registrations):
        self.sport = sport
        self.registrations = registrations

    def query(self, model):
        if model is Sport:
            return FakeQuery(self.sport)
        if model is Registration:
            return FakeQuery(self.registrations)
        raise AssertionError(f"Unexpected query model: {model}")


class KioskMemberMatchingTests(unittest.TestCase):
    def test_matched_enrollment_owner_is_the_member_checked_in(self):
        facility_id = uuid4()
        sport_id = uuid4()
        first_member = SimpleNamespace(
            id=uuid4(),
            full_name="First Member",
            face_reference_path="first.bin",
            face_consent_at=object()
        )
        matched_member = SimpleNamespace(
            id=uuid4(),
            full_name="Matched Member",
            face_reference_path="matched.bin",
            face_consent_at=object()
        )
        sport = SimpleNamespace(
            id=sport_id,
            facility_id=facility_id,
            start_time=time(0, 0),
            end_time=time(23, 59, 59)
        )
        db = FakeDatabase(
            sport,
            [
                SimpleNamespace(user=first_member),
                SimpleNamespace(user=matched_member)
            ]
        )
        manager = SimpleNamespace(role="complex_manager", facility_id=facility_id, id=uuid4())
        record = SimpleNamespace(
            id=uuid4(),
            facility=SimpleNamespace(name="Assigned Complex"),
            sport=SimpleNamespace(name="Badminton"),
            timestamp=datetime.now(timezone.utc),
            verification_method="face_kiosk"
        )

        with tempfile.TemporaryDirectory() as directory:
            first_reference = Path(directory) / "first.bin"
            matched_reference = Path(directory) / "matched.bin"
            first_reference.write_bytes(FACE_TEMPLATE_PREFIX + b"encrypted-first")
            matched_reference.write_bytes(FACE_TEMPLATE_PREFIX + b"encrypted-matched")

            async def read_frame(_limit):
                return b"live-camera-frame"

            face_photo = SimpleNamespace(read=read_frame, close=lambda: asyncio.sleep(0))
            with patch.object(
                attendance,
                "face_reference_file",
                side_effect=lambda filename: Path(directory) / filename
            ), patch.object(attendance, "identify_face", return_value=(1, 0.91)) as identify, \
                    patch.object(attendance, "_create_checkin_record", return_value=record) as create_record:
                result = asyncio.run(attendance.kiosk_face_check_in(
                    facility_id,
                    sport_id,
                    face_photo,
                    db,
                    manager
                ))

        self.assertEqual(
            identify.call_args.args[1],
            [
                FACE_TEMPLATE_PREFIX + b"encrypted-first",
                FACE_TEMPLATE_PREFIX + b"encrypted-matched"
            ]
        )
        self.assertIs(create_record.call_args.args[2], matched_member)
        self.assertEqual(create_record.call_args.args[3], "face_kiosk")
        self.assertEqual(result["user_id"], matched_member.id)
        self.assertEqual(result["full_name"], matched_member.full_name)


if __name__ == "__main__":
    unittest.main()
