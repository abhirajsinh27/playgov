from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Optional, Sequence

import cv2
import numpy as np
from cryptography.fernet import Fernet, InvalidToken
from app.core.config import settings

MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "face"
DETECTOR_MODEL = MODEL_DIR / "face_detection_yunet_2023mar.onnx"
RECOGNIZER_MODEL = MODEL_DIR / "face_recognition_sface_2021dec.onnx"
DETECTOR_SIZE = (320, 320)
FACE_EMBEDDING_SIZE = 128
MATCH_THRESHOLD = 0.363
IDENTITY_MARGIN = 0.05
FACE_TEMPLATE_PREFIX = b"PGF1:"
_MODEL_LOCK = Lock()


class FaceImageError(ValueError):
    pass


class FaceReferenceError(ValueError):
    pass


class FaceModelError(RuntimeError):
    pass


def face_reference_file(filename: str) -> Path:
    if Path(filename).name != filename:
        raise FaceReferenceError("The stored face reference path is invalid.")
    return settings.private_face_path / filename


@lru_cache(maxsize=1)
def _load_models():
    if not DETECTOR_MODEL.is_file() or not RECOGNIZER_MODEL.is_file():
        raise FaceModelError(
            "OpenCV face models are missing. Run "
            "`python scripts/download_face_models.py` from the backend directory."
        )
    detector = cv2.FaceDetectorYN.create(
        str(DETECTOR_MODEL),
        "",
        DETECTOR_SIZE,
        0.8,
        0.3,
        5000
    )
    recognizer = cv2.FaceRecognizerSF.create(
        str(RECOGNIZER_MODEL),
        "",
        cv2.dnn.DNN_BACKEND_OPENCV,
        cv2.dnn.DNN_TARGET_CPU
    )
    return detector, recognizer


def _embedding_from_image(image_data: bytes) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(image_data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise FaceImageError("The uploaded file is not a readable image.")

    height, width = image.shape[:2]
    if width < 80 or height < 80 or width > 4096 or height > 4096:
        raise FaceImageError("Image dimensions are outside the supported range.")

    scale = min(DETECTOR_SIZE[0] / width, DETECTOR_SIZE[1] / height)
    resized_width = max(1, int(round(width * scale)))
    resized_height = max(1, int(round(height * scale)))
    resized = cv2.resize(image, (resized_width, resized_height))
    canvas = np.zeros((DETECTOR_SIZE[1], DETECTOR_SIZE[0], 3), dtype=np.uint8)
    left = (DETECTOR_SIZE[0] - resized_width) // 2
    top = (DETECTOR_SIZE[1] - resized_height) // 2
    canvas[top:top + resized_height, left:left + resized_width] = resized

    detector, recognizer = _load_models()
    with _MODEL_LOCK:
        _, faces = detector.detect(canvas)
        if faces is None or len(faces) != 1:
            raise FaceImageError("Show exactly one clear face to the camera.")

        face = faces[0].copy()
        face[:4] = (face[:4] - np.array([left, top, 0, 0], dtype=np.float32)) / scale
        face[4:14:2] = (face[4:14:2] - left) / scale
        face[5:14:2] = (face[5:14:2] - top) / scale
        aligned_face = recognizer.alignCrop(image, face)
        embedding = recognizer.feature(aligned_face)

    if embedding is None:
        raise FaceImageError("OpenCV could not create a face embedding.")
    feature = np.asarray(embedding, dtype=np.float32).reshape(-1)
    if feature.size != FACE_EMBEDDING_SIZE or not np.isfinite(feature).all():
        raise FaceImageError("OpenCV returned an invalid face embedding.")
    return feature


def encode_face_reference(image_data: bytes) -> bytes:
    return encrypt_face_template(_embedding_from_image(image_data).tobytes())


def _face_fernet() -> Fernet:
    key = settings.FACE_ENCRYPTION_KEY
    if not key:
        raise FaceModelError(
            "Face encryption is not configured. Set FACE_ENCRYPTION_KEY before enrolling or identifying members."
        )
    try:
        return Fernet(key.encode("ascii"))
    except (UnicodeError, ValueError) as error:
        raise FaceModelError(
            "FACE_ENCRYPTION_KEY is invalid. Generate a Fernet key and configure it in the backend environment."
        ) from error


def validate_face_encryption_key() -> None:
    _face_fernet()


def is_encrypted_face_reference(reference_data: bytes) -> bool:
    return reference_data.startswith(FACE_TEMPLATE_PREFIX)


def encrypt_face_template(template_data: bytes) -> bytes:
    _decode_plain_embedding(template_data)
    return FACE_TEMPLATE_PREFIX + _face_fernet().encrypt(template_data)


def _decode_plain_embedding(template_data: bytes) -> np.ndarray:
    if len(template_data) != FACE_EMBEDDING_SIZE * np.dtype(np.float32).itemsize:
        raise FaceReferenceError("The stored face embedding has an invalid format.")
    embedding = np.frombuffer(template_data, dtype=np.float32)
    if not np.isfinite(embedding).all():
        raise FaceReferenceError("The stored face embedding is invalid.")
    return embedding.reshape(1, FACE_EMBEDDING_SIZE)


def _decode_embedding(reference_data: bytes) -> np.ndarray:
    if not is_encrypted_face_reference(reference_data):
        raise FaceReferenceError(
            "The stored face reference is not encrypted. Run the face-reference encryption script or re-enroll."
        )
    try:
        template_data = _face_fernet().decrypt(reference_data[len(FACE_TEMPLATE_PREFIX):])
    except InvalidToken as error:
        raise FaceReferenceError(
            "The face reference could not be decrypted. Confirm the configured key or re-enroll the member."
        ) from error
    return _decode_plain_embedding(template_data)


def _cosine_similarity(first: np.ndarray, second: np.ndarray) -> float:
    _, recognizer = _load_models()
    with _MODEL_LOCK:
        return float(recognizer.match(first, second, 0))


def matches_face(reference_data: bytes, live_image_data: bytes) -> bool:
    reference = _decode_embedding(reference_data)
    live_embedding = _embedding_from_image(live_image_data).reshape(1, FACE_EMBEDDING_SIZE)
    return _cosine_similarity(reference, live_embedding) >= MATCH_THRESHOLD


def identify_face(
    live_image_data: bytes,
    reference_embeddings: Sequence[bytes]
) -> Optional[tuple[int, float]]:
    if not reference_embeddings:
        return None

    live_embedding = _embedding_from_image(live_image_data).reshape(1, FACE_EMBEDDING_SIZE)
    scores = [
        _cosine_similarity(_decode_embedding(reference), live_embedding)
        for reference in reference_embeddings
    ]
    ranked = sorted(enumerate(scores), key=lambda item: item[1], reverse=True)
    best_index, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else float("-inf")
    if best_score < MATCH_THRESHOLD or best_score - second_score < IDENTITY_MARGIN:
        return None
    return best_index, best_score
