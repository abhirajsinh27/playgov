import mimetypes
from pathlib import Path, PurePosixPath
from typing import Protocol

import boto3
from botocore.exceptions import ClientError

from app.core.config import settings


class PrivateStorage(Protocol):
    def put(self, key: str, contents: bytes, content_type: str) -> None: ...

    def get(self, key: str) -> tuple[bytes, str]: ...

    def delete(self, key: str) -> None: ...


def _safe_key(key: str) -> PurePosixPath:
    path = PurePosixPath(key)
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("Invalid private storage key.")
    if "\\" in key or ":" in key:
        raise ValueError("Invalid private storage key.")
    return path


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        relative = _safe_key(key)
        destination = self.root.joinpath(*relative.parts).resolve()
        if self.root not in destination.parents:
            raise ValueError("Private storage key escapes UPLOAD_ROOT.")
        return destination

    def put(self, key: str, contents: bytes, content_type: str) -> None:
        destination = self._path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.uploading")
        temporary.write_bytes(contents)
        temporary.replace(destination)

    def get(self, key: str) -> tuple[bytes, str]:
        path = self._path(key)
        contents = path.read_bytes()
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return contents, content_type

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.is_file():
            path.unlink()


class S3Storage:
    def __init__(self):
        self.bucket = settings.S3_BUCKET
        self.prefix = settings.S3_PREFIX.strip("/")
        self.client = boto3.client(
            "s3",
            region_name=settings.S3_REGION,
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY_ID,
            aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        )

    def _key(self, key: str) -> str:
        safe_key = str(_safe_key(key))
        return f"{self.prefix}/{safe_key}" if self.prefix else safe_key

    def put(self, key: str, contents: bytes, content_type: str) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=self._key(key),
            Body=contents,
            ContentType=content_type,
            CacheControl="private, no-store",
        )

    def get(self, key: str) -> tuple[bytes, str]:
        try:
            result = self.client.get_object(Bucket=self.bucket, Key=self._key(key))
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code")
            if code in {"NoSuchKey", "404", "NotFound"}:
                raise FileNotFoundError(key) from error
            raise
        return result["Body"].read(), result.get("ContentType", "application/octet-stream")

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._key(key))


_storage: PrivateStorage | None = None


def get_private_storage() -> PrivateStorage:
    global _storage
    if _storage is None:
        if settings.STORAGE_BACKEND == "s3":
            _storage = S3Storage()
        else:
            _storage = LocalStorage(settings.upload_path)
    return _storage
