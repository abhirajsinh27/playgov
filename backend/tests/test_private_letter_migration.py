import importlib.util
from pathlib import Path
import uuid

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text

from app.core.config import settings
from app.core.storage import LocalStorage

MIGRATION_FILE = Path(__file__).parents[1] / "alembic" / "versions" / "0012_private_letter_storage.py"
SPEC = importlib.util.spec_from_file_location("private_letter_migration", MIGRATION_FILE)
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


def test_private_letter_migration_moves_legacy_path_and_supports_downgrade(
    tmp_path,
    monkeypatch,
):
    media_root = tmp_path / "media"
    legacy_directory = media_root / "doctor_letters"
    legacy_directory.mkdir(parents=True)
    legacy_file = legacy_directory / "old-letter.pdf"
    legacy_file.write_bytes(b"%PDF-1.4 test document")
    upload_root = tmp_path / "private"
    monkeypatch.setattr(settings, "MEDIA_ROOT", str(media_root))
    monkeypatch.setattr(settings, "UPLOAD_ROOT", str(upload_root))
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "local")
    monkeypatch.setattr("app.core.storage._storage", LocalStorage(upload_root))

    registration_id = str(uuid.uuid4())
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE registrations (id CHAR(32) PRIMARY KEY, doctor_letter_path TEXT)"
        ))
        connection.execute(
            text("INSERT INTO registrations (id, doctor_letter_path) VALUES (:id, :path)"),
            {"id": registration_id, "path": "/media/doctor_letters/old-letter.pdf"},
        )
        with Operations.context(MigrationContext.configure(connection)):
            MIGRATION.upgrade()
            private_path = connection.execute(
                text("SELECT doctor_letter_path FROM registrations WHERE id = :id"),
                {"id": registration_id},
            ).scalar_one()
            assert private_path.startswith("letters/")
            assert (upload_root / Path(private_path)).read_bytes() == b"%PDF-1.4 test document"

            MIGRATION.downgrade()

        restored_path = connection.execute(
            text("SELECT doctor_letter_path FROM registrations WHERE id = :id"),
            {"id": registration_id},
        ).scalar_one()
    engine.dispose()

    assert restored_path == f"/media/doctor_letters/{Path(private_path).name}"
    assert (legacy_directory / Path(private_path).name).read_bytes() == b"%PDF-1.4 test document"
