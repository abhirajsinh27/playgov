import mimetypes
from pathlib import Path, PurePosixPath
from typing import Iterable, Optional
import uuid

from app.core.config import settings
from app.core.storage import get_private_storage

LEGACY_PREFIX = "/media/doctor_letters/"
LETTER_PREFIX = "letters/"


def store_registration_letter(extension: str, contents: bytes, content_type: str) -> str:
    key = f"{LETTER_PREFIX}{uuid.uuid4()}{extension}"
    get_private_storage().put(key, contents, content_type)
    return key


def _legacy_file_path(stored_path: str) -> Path | None:
    if not stored_path.startswith(LEGACY_PREFIX):
        return None
    filename = PurePosixPath(stored_path).name
    if not filename or filename in {".", ".."}:
        return None
    letters_dir = (settings.media_path / "doctor_letters").resolve()
    target = (letters_dir / filename).resolve()
    if target.parent != letters_dir:
        return None
    return target


def read_registration_letter(stored_path: str) -> tuple[bytes, str, str]:
    legacy_path = _legacy_file_path(stored_path)
    if legacy_path is not None:
        contents = legacy_path.read_bytes()
        content_type = mimetypes.guess_type(legacy_path.name)[0] or "application/octet-stream"
        return contents, content_type, legacy_path.suffix.lower()
    if not stored_path.startswith(LETTER_PREFIX):
        raise FileNotFoundError("Certificate storage key is invalid.")
    contents, content_type = get_private_storage().get(stored_path)
    extension = PurePosixPath(stored_path).suffix.lower()
    return contents, content_type, extension


def remove_registration_letter_files(paths: Iterable[Optional[str]]) -> None:
    storage = get_private_storage()
    for stored_path in paths:
        if not stored_path:
            continue
        legacy_path = _legacy_file_path(stored_path)
        if legacy_path is not None:
            if legacy_path.is_file():
                legacy_path.unlink()
            continue
        if stored_path.startswith(LETTER_PREFIX):
            storage.delete(stored_path)
