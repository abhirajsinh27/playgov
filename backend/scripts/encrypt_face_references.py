from __future__ import annotations

from uuid import uuid4

from app.core.config import settings
from app.core.face_recognition import (
    encrypt_face_template,
    is_encrypted_face_reference,
    validate_face_encryption_key,
)


def main() -> None:
    validate_face_encryption_key()
    reference_dir = settings.private_face_path
    if not reference_dir.is_dir():
        print("No private face-reference directory found.")
        return

    encrypted_count = 0
    for reference_path in sorted(reference_dir.glob("*.bin")):
        reference_data = reference_path.read_bytes()
        if is_encrypted_face_reference(reference_data):
            continue

        encrypted_data = encrypt_face_template(reference_data)
        temporary_path = reference_path.with_name(
            f".{reference_path.name}.{uuid4().hex}.tmp"
        )
        try:
            temporary_path.write_bytes(encrypted_data)
            temporary_path.replace(reference_path)
        finally:
            temporary_path.unlink(missing_ok=True)
        encrypted_count += 1

    print(f"Encrypted {encrypted_count} face reference(s).")


if __name__ == "__main__":
    main()
