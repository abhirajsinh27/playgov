"""Move doctor letters out of the media tree into private storage.

Revision ID: 0012_private_letter_storage
Revises: 0011_auth_sessions_and_audit
Create Date: 2026-12-09
"""

import mimetypes
from pathlib import Path, PurePosixPath
import uuid

from alembic import op
import sqlalchemy as sa

from app.core.config import settings
from app.core.storage import get_private_storage

revision = "0012_private_letter_storage"
down_revision = "0011_auth_sessions_and_audit"
branch_labels = None
depends_on = None

LEGACY_PREFIX = "/media/doctor_letters/"
PRIVATE_PREFIX = "letters/"


def _legacy_source(stored_path: str) -> Path:
    if not stored_path.startswith(LEGACY_PREFIX):
        raise RuntimeError(f"Unexpected legacy medical-letter path: {stored_path!r}")
    filename = PurePosixPath(stored_path).name
    if not filename or filename in {".", ".."}:
        raise RuntimeError("A legacy medical-letter path has no safe filename.")
    folder = (settings.media_path / "doctor_letters").resolve()
    source = (folder / filename).resolve()
    if source.parent != folder:
        raise RuntimeError("A legacy medical-letter path escapes its storage directory.")
    if not source.is_file():
        raise RuntimeError(
            f"Medical letter {filename!r} is missing; restore it before applying this migration."
        )
    return source


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT id, doctor_letter_path FROM registrations "
            "WHERE doctor_letter_path LIKE :prefix"
        ),
        {"prefix": f"{LEGACY_PREFIX}%"},
    ).all()
    sources = [(row.id, row.doctor_letter_path, _legacy_source(row.doctor_letter_path)) for row in rows]
    storage = get_private_storage()
    for registration_id, old_path, source in sources:
        extension = source.suffix.lower()
        if extension not in {".jpg", ".jpeg", ".png", ".pdf"}:
            raise RuntimeError(f"Unsupported medical-letter extension in {old_path!r}.")
        key = f"{PRIVATE_PREFIX}{uuid.uuid4()}{extension}"
        content_type = mimetypes.guess_type(source.name)[0] or "application/octet-stream"
        storage.put(key, source.read_bytes(), content_type)
        bind.execute(
            sa.text(
                "UPDATE registrations SET doctor_letter_path = :path WHERE id = :registration_id"
            ),
            {"path": key, "registration_id": registration_id},
        )


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT id, doctor_letter_path FROM registrations "
            "WHERE doctor_letter_path LIKE :prefix"
        ),
        {"prefix": f"{PRIVATE_PREFIX}%"},
    ).all()
    storage = get_private_storage()
    legacy_root = settings.media_path / "doctor_letters"
    legacy_root.mkdir(parents=True, exist_ok=True)
    for registration_id, key in rows:
        contents, _ = storage.get(key)
        filename = PurePosixPath(key).name
        destination = (legacy_root / filename).resolve()
        if destination.parent != legacy_root.resolve():
            raise RuntimeError("A private medical-letter key is not a safe filename.")
        destination.write_bytes(contents)
        bind.execute(
            sa.text(
                "UPDATE registrations SET doctor_letter_path = :path WHERE id = :registration_id"
            ),
            {"path": f"{LEGACY_PREFIX}{filename}", "registration_id": registration_id},
        )
