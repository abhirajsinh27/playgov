import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from cryptography.fernet import Fernet

from app.core import face_recognition
from scripts import encrypt_face_references


class EncryptFaceReferencesTests(unittest.TestCase):
    def test_migration_encrypts_plaintext_templates_and_is_repeatable(self):
        key = Fernet.generate_key().decode("ascii")
        template = np.arange(
            face_recognition.FACE_EMBEDDING_SIZE,
            dtype=np.float32
        ).tobytes()

        with tempfile.TemporaryDirectory() as directory:
            reference_path = Path(directory) / "member.bin"
            legacy_image_path = Path(directory) / "legacy.png"
            reference_path.write_bytes(template)
            legacy_image_path.write_bytes(b"not-a-template")

            with patch.object(
                encrypt_face_references,
                "settings",
                SimpleNamespace(private_face_path=Path(directory))
            ), patch.object(
                face_recognition.settings,
                "FACE_ENCRYPTION_KEY",
                key
            ):
                encrypt_face_references.main()
                encrypted = reference_path.read_bytes()
                encrypt_face_references.main()
                unchanged_legacy_image = legacy_image_path.read_bytes()

        self.assertTrue(face_recognition.is_encrypted_face_reference(encrypted))
        with patch.object(face_recognition.settings, "FACE_ENCRYPTION_KEY", key):
            decoded = face_recognition._decode_embedding(encrypted)
        np.testing.assert_array_equal(
            decoded,
            np.arange(face_recognition.FACE_EMBEDDING_SIZE, dtype=np.float32).reshape(1, -1)
        )
        self.assertEqual(unchanged_legacy_image, b"not-a-template")


if __name__ == "__main__":
    unittest.main()
