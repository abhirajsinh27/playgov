import unittest
from unittest.mock import patch

import numpy as np
from cryptography.fernet import Fernet

from app.core import face_recognition


class FaceRecognitionTests(unittest.TestCase):
    def test_embedding_template_is_encrypted_and_decoded(self):
        embedding = np.arange(
            face_recognition.FACE_EMBEDDING_SIZE,
            dtype=np.float32
        ).tobytes()
        key = Fernet.generate_key().decode("ascii")

        with patch.object(face_recognition.settings, "FACE_ENCRYPTION_KEY", key):
            encrypted = face_recognition.encrypt_face_template(embedding)
            decoded = face_recognition._decode_embedding(encrypted)

        self.assertTrue(face_recognition.is_encrypted_face_reference(encrypted))
        self.assertNotEqual(encrypted, embedding)
        self.assertEqual(decoded.shape, (1, face_recognition.FACE_EMBEDDING_SIZE))
        with self.assertRaises(face_recognition.FaceReferenceError):
            face_recognition._decode_embedding(b"old-template")

    def test_plaintext_template_is_rejected(self):
        plaintext = np.zeros(
            face_recognition.FACE_EMBEDDING_SIZE,
            dtype=np.float32
        ).tobytes()

        with self.assertRaises(face_recognition.FaceReferenceError):
            face_recognition._decode_embedding(plaintext)

    def test_missing_encryption_key_fails_closed(self):
        plaintext = np.zeros(
            face_recognition.FACE_EMBEDDING_SIZE,
            dtype=np.float32
        ).tobytes()

        with patch.object(face_recognition.settings, "FACE_ENCRYPTION_KEY", None):
            with self.assertRaises(face_recognition.FaceModelError):
                face_recognition.encrypt_face_template(plaintext)

    def test_template_cannot_be_decrypted_with_a_different_key(self):
        embedding = np.ones(
            face_recognition.FACE_EMBEDDING_SIZE,
            dtype=np.float32
        ).tobytes()
        first_key = Fernet.generate_key().decode("ascii")
        second_key = Fernet.generate_key().decode("ascii")
        with patch.object(face_recognition.settings, "FACE_ENCRYPTION_KEY", first_key):
            encrypted = face_recognition.encrypt_face_template(embedding)

        with patch.object(face_recognition.settings, "FACE_ENCRYPTION_KEY", second_key):
            with self.assertRaises(face_recognition.FaceReferenceError):
                face_recognition._decode_embedding(encrypted)

    def test_identification_rejects_ambiguous_top_matches(self):
        references = [b"first", b"second"]
        live_embedding = np.zeros(
            (1, face_recognition.FACE_EMBEDDING_SIZE),
            dtype=np.float32
        )
        with patch.object(face_recognition, "_embedding_from_image", return_value=live_embedding), \
                patch.object(face_recognition, "_decode_embedding", side_effect=references), \
                patch.object(face_recognition, "_cosine_similarity", side_effect=[0.81, 0.79]):
            result = face_recognition.identify_face(b"frame", references)

        self.assertIsNone(result)

    def test_identification_returns_unambiguous_match_index(self):
        references = [b"first", b"second"]
        live_embedding = np.zeros(
            (1, face_recognition.FACE_EMBEDDING_SIZE),
            dtype=np.float32
        )
        with patch.object(face_recognition, "_embedding_from_image", return_value=live_embedding), \
                patch.object(face_recognition, "_decode_embedding", side_effect=references), \
                patch.object(face_recognition, "_cosine_similarity", side_effect=[0.81, 0.70]):
            result = face_recognition.identify_face(b"frame", references)

        self.assertEqual(result, (0, 0.81))

    def test_identification_rejects_scores_below_match_threshold(self):
        references = [b"first"]
        live_embedding = np.zeros(
            (1, face_recognition.FACE_EMBEDDING_SIZE),
            dtype=np.float32
        )
        with patch.object(face_recognition, "_embedding_from_image", return_value=live_embedding), \
                patch.object(face_recognition, "_decode_embedding", return_value=references[0]), \
                patch.object(face_recognition, "_cosine_similarity", return_value=0.36):
            result = face_recognition.identify_face(b"frame", references)

        self.assertIsNone(result)

    def test_identification_without_candidates_skips_image_processing(self):
        with patch.object(face_recognition, "_embedding_from_image") as embed:
            result = face_recognition.identify_face(b"frame", [])

        self.assertIsNone(result)
        embed.assert_not_called()


if __name__ == "__main__":
    unittest.main()
