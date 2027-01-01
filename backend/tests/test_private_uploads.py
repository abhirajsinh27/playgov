from io import BytesIO
from datetime import datetime, timedelta, timezone
import uuid

from fastapi import HTTPException, Response
from PIL import Image
from pypdf.actions import JavaScript
from pypdf import PdfWriter
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.api.v1.registrations import get_legacy_doctor_letter, get_registration_letter
from app.api.v1.auth import delete_my_account, export_my_data
from app.core.config import settings
from app.core.db import Base
from app.core.storage import LocalStorage
from app.core.upload_validation import sanitize_doctor_letter
from app.core.face_recognition import face_reference_file
from app.core.retention import purge_expired_letters
from app.models.attendance import Attendance
from app.models.facility import Facility
from app.models.registration import Registration
from app.models.sport import Sport
from app.models.user import User


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def _image_bytes(image_format, **save_options):
    buffer = BytesIO()
    Image.new("RGB", (20, 20), color="white").save(
        buffer,
        format=image_format,
        **save_options,
    )
    return buffer.getvalue()


def _pdf_bytes(with_javascript=False):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    if with_javascript:
        writer.add_open_action(JavaScript("app.alert('unsupported');"))
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_image_upload_uses_magic_bytes_and_removes_exif():
    exif = Image.Exif()
    exif[271] = "private camera metadata"
    original = _image_bytes("JPEG", exif=exif)

    extension, sanitized, content_type = sanitize_doctor_letter("letter.jpg", original)
    result = Image.open(BytesIO(sanitized))

    assert extension == ".jpg"
    assert content_type == "image/jpeg"
    assert result.getexif() == {}


def test_upload_rejects_mismatched_magic_bytes():
    with pytest.raises(ValueError, match="extension does not match"):
        sanitize_doctor_letter("letter.jpg", _image_bytes("PNG"))

    with pytest.raises(ValueError, match="valid PDF"):
        sanitize_doctor_letter("letter.pdf", b"not a pdf")


def test_pdf_upload_rejects_encrypted_and_javascript_documents():
    with pytest.raises(ValueError, match="JavaScript"):
        sanitize_doctor_letter("letter.pdf", _pdf_bytes(with_javascript=True))


def test_local_storage_blocks_path_traversal(tmp_path):
    storage = LocalStorage(tmp_path)

    with pytest.raises(ValueError, match="Invalid private storage key"):
        storage.put("../outside.pdf", b"not public", "application/pdf")


def test_private_letter_endpoint_enforces_scope_and_private_headers(db, tmp_path, monkeypatch):
    facility = Facility(name="Sports Complex")
    other_facility = Facility(name="Other Complex")
    sport = Sport(facility=facility, name="Badminton")
    owner = User(email="owner@example.com", hashed_password="hash", role="citizen")
    manager = User(
        email="manager@example.com",
        hashed_password="hash",
        role="complex_manager",
        facility=facility,
    )
    unrelated_manager = User(
        email="other@example.com",
        hashed_password="hash",
        role="complex_manager",
        facility=other_facility,
    )
    super_admin = User(email="superadmin@example.com", hashed_password="hash", role="super_admin")
    registration = Registration(
        user=owner,
        facility=facility,
        sport=sport,
        doctor_letter_path=f"letters/{uuid.uuid4()}.pdf",
    )
    db.add_all([facility, other_facility, sport, owner, manager, unrelated_manager, super_admin, registration])
    db.commit()
    storage = LocalStorage(tmp_path)
    storage.put(registration.doctor_letter_path, _pdf_bytes(), "application/pdf")
    monkeypatch.setattr("app.core.storage._storage", storage)

    response = get_registration_letter(registration.id, db, manager)

    assert response.headers["content-disposition"] == 'inline; filename="letter.pdf"'
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert get_registration_letter(registration.id, db, super_admin).status_code == 200
    assert get_legacy_doctor_letter(registration.id, "pdf", db, manager).status_code == 200
    with pytest.raises(HTTPException) as wrong_extension:
        get_legacy_doctor_letter(registration.id, "jpg", db, manager)
    assert wrong_extension.value.status_code == 404
    with pytest.raises(HTTPException) as raised:
        get_registration_letter(registration.id, db, unrelated_manager)
    assert raised.value.status_code == 403


def test_data_export_contains_only_profile_and_application_data(db):
    owner = User(email="owner@example.com", hashed_password="must-not-export", role="citizen")
    facility = Facility(name="Sports Complex")
    sport = Sport(facility=facility, name="Badminton")
    registration = Registration(
        user=owner,
        facility=facility,
        sport=sport,
        doctor_letter_path="letters/private.pdf",
    )
    db.add_all([owner, facility, sport, registration])
    db.commit()

    response = export_my_data(db, owner)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert b"private.pdf" not in response.body
    assert b"/api/v1/registrations/" in response.body
    assert b"must-not-export" not in response.body


def test_self_delete_removes_registration_file_face_reference_and_account(
    db,
    tmp_path,
    monkeypatch,
):
    owner = User(
        email="owner@example.com",
        hashed_password="hashed",
        role="citizen",
        face_reference_path="face.bin",
    )
    facility = Facility(name="Sports Complex")
    sport = Sport(facility=facility, name="Badminton")
    registration = Registration(
        user=owner,
        facility=facility,
        sport=sport,
        doctor_letter_path="letters/private.pdf",
    )
    attendance = Attendance(user=owner, facility=facility, sport=sport, type="in")
    db.add_all([owner, facility, sport, registration, attendance])
    db.commit()
    storage = LocalStorage(tmp_path / "uploads")
    storage.put(registration.doctor_letter_path, _pdf_bytes(), "application/pdf")
    monkeypatch.setattr("app.core.storage._storage", storage)
    monkeypatch.setattr(settings, "PRIVATE_FACE_ROOT", str(tmp_path / "faces"))
    face_path = face_reference_file(owner.face_reference_path)
    face_path.parent.mkdir(parents=True, exist_ok=True)
    face_path.write_bytes(b"encrypted-test-data")

    response = delete_my_account(None, Response(), db, owner)

    assert response.status_code == 204
    assert db.query(User).filter(User.id == owner.id).first() is None
    assert db.query(Registration).filter(Registration.user_id == owner.id).first() is None
    assert db.query(Attendance).filter(Attendance.user_id == owner.id).first() is None
    assert not face_path.exists()
    with pytest.raises(FileNotFoundError):
        storage.get("letters/private.pdf")


def test_retention_purges_old_rejected_and_expired_letters(db, tmp_path, monkeypatch):
    facility = Facility(name="Sports Complex")
    sport = Sport(facility=facility, name="Badminton")
    owner = User(email="owner@example.com", hashed_password="hashed", role="citizen")
    cutoff_date = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=181)
    rejected = Registration(
        user=owner,
        facility=facility,
        sport=sport,
        status="rejected",
        doctor_letter_path="letters/rejected.pdf",
        created_at=cutoff_date,
    )
    expired = Registration(
        user=owner,
        facility=facility,
        sport=sport,
        status="approved",
        payment_status="paid",
        membership_expires_at=cutoff_date,
        doctor_letter_path="letters/expired.pdf",
        created_at=cutoff_date,
    )
    pending = Registration(
        user=owner,
        facility=facility,
        sport=sport,
        status="pending",
        doctor_letter_path="letters/pending.pdf",
        created_at=cutoff_date,
    )
    db.add_all([owner, facility, sport, rejected, expired, pending])
    db.commit()
    storage = LocalStorage(tmp_path / "uploads")
    for key in ("letters/rejected.pdf", "letters/expired.pdf", "letters/pending.pdf"):
        storage.put(key, _pdf_bytes(), "application/pdf")
    monkeypatch.setattr("app.core.storage._storage", storage)

    deleted = purge_expired_letters(db)

    assert deleted == 2
    assert rejected.doctor_letter_path is None
    assert expired.doctor_letter_path is None
    assert pending.doctor_letter_path == "letters/pending.pdf"
    with pytest.raises(FileNotFoundError):
        storage.get("letters/rejected.pdf")
    storage.get("letters/pending.pdf")
