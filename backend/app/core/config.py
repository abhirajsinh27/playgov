import secrets
import sys
from pathlib import Path
from typing import List, Optional, Union

from cryptography.fernet import Fernet
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"
    DATABASE_URL: str = "sqlite:///./sportdb.sqlite3"
    JWT_SECRET: Optional[str] = None
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_ISSUER: str = "playgov-api"
    JWT_AUDIENCE: str = "playgov-web"
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    COOKIE_DOMAIN: Optional[str] = None
    RATE_LIMIT_REDIS_URL: Optional[str] = None
    MEDIA_ROOT: str = "media"
    UPLOAD_ROOT: str = "private_uploads"
    STORAGE_BACKEND: str = "local"
    S3_BUCKET: Optional[str] = None
    S3_REGION: str = "us-east-1"
    S3_ENDPOINT_URL: Optional[str] = None
    S3_PREFIX: str = ""
    S3_ACCESS_KEY_ID: Optional[str] = None
    S3_SECRET_ACCESS_KEY: Optional[str] = None
    PRIVATE_FACE_ROOT: str = "private_face_references"
    FACE_ENCRYPTION_KEY: Optional[str] = None
    RAZORPAY_KEY_ID: Optional[str] = None
    RAZORPAY_KEY_SECRET: Optional[str] = None
    RAZORPAY_WEBHOOK_SECRET: Optional[str] = None
    DEMO_PAYMENTS_ENABLED: bool = False
    ALLOW_LIVE_PAYMENTS: bool = False
    CORS_ORIGINS: Union[str, List[str]] = "http://localhost:5173,http://127.0.0.1:5173"
    ALLOWED_HOSTS: Union[str, List[str]] = []
    ENABLE_DOCS: bool = False

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value):
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("ALLOWED_HOSTS", mode="before")
    @classmethod
    def parse_allowed_hosts(cls, value):
        if isinstance(value, str):
            return [host.strip() for host in value.split(",") if host.strip()]
        return value

    @field_validator("ENVIRONMENT")
    @classmethod
    def validate_environment(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"development", "staging", "production"}:
            raise ValueError("ENVIRONMENT must be development, staging, or production.")
        return normalized

    @field_validator("COOKIE_SAMESITE")
    @classmethod
    def validate_cookie_samesite(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"lax", "strict", "none"}:
            raise ValueError("COOKIE_SAMESITE must be lax, strict, or none.")
        return normalized

    @model_validator(mode="after")
    def validate_runtime_settings(self):
        if self.DEMO_PAYMENTS_ENABLED and self.ENVIRONMENT != "development":
            raise ValueError("DEMO_PAYMENTS_ENABLED may only be true when ENVIRONMENT is development.")
        if not self.JWT_SECRET or self.JWT_SECRET == "super-secret-jwt-key":
            if self.ENVIRONMENT != "development":
                raise ValueError("JWT_SECRET must be explicitly configured outside development.")
            self.JWT_SECRET = secrets.token_urlsafe(48)
            print(
                "WARNING: JWT_SECRET was generated for this development process; "
                "tokens will not survive a restart.",
                file=sys.stderr,
            )
        if self.ENVIRONMENT != "development" and len(self.JWT_SECRET) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters outside development.")
        if self.RAZORPAY_KEY_ID and self.PAYMENT_MODE is None:
            raise ValueError("RAZORPAY_KEY_ID must start with rzp_test_ or rzp_live_.")
        if self.PAYMENT_MODE == "live" and not (
            self.ENVIRONMENT == "production" and self.ALLOW_LIVE_PAYMENTS
        ):
            raise ValueError(
                "Live Razorpay keys require ENVIRONMENT=production and ALLOW_LIVE_PAYMENTS=true."
            )
        if self.ENVIRONMENT == "production":
            if not self.ALLOWED_HOSTS or "*" in self.ALLOWED_HOSTS:
                raise ValueError("ALLOWED_HOSTS must list trusted hostnames in production.")
            if not self.RATE_LIMIT_REDIS_URL or not self.RATE_LIMIT_REDIS_URL.strip():
                raise ValueError("RATE_LIMIT_REDIS_URL is required in production.")
            if self.DATABASE_URL.lower().startswith("sqlite"):
                raise ValueError("Production requires a PostgreSQL DATABASE_URL; SQLite is not supported.")
            origins = self.CORS_ORIGINS if isinstance(self.CORS_ORIGINS, list) else []
            if any("*" in origin for origin in origins) or any(
                origin.lower().startswith("http://") for origin in origins
            ):
                raise ValueError("Production CORS_ORIGINS must not contain '*' or insecure HTTP origins.")
            if not self.COOKIE_SECURE:
                raise ValueError("COOKIE_SECURE must be true in production.")
            if not self.FACE_ENCRYPTION_KEY:
                raise ValueError("FACE_ENCRYPTION_KEY is required in production.")
            try:
                Fernet(self.FACE_ENCRYPTION_KEY.encode("ascii"))
            except (UnicodeError, ValueError) as error:
                raise ValueError("FACE_ENCRYPTION_KEY must be a valid Fernet key in production.") from error
        if self.COOKIE_SAMESITE == "none" and not self.COOKIE_SECURE:
            raise ValueError("COOKIE_SECURE must be true when COOKIE_SAMESITE is 'none'.")
        if self.STORAGE_BACKEND not in {"local", "s3"}:
            raise ValueError("STORAGE_BACKEND must be 'local' or 's3'.")
        if self.STORAGE_BACKEND == "s3" and not self.S3_BUCKET:
            raise ValueError("S3_BUCKET is required when STORAGE_BACKEND is 's3'.")
        if self.ACCESS_TOKEN_EXPIRE_MINUTES <= 0 or self.REFRESH_TOKEN_EXPIRE_DAYS <= 0:
            raise ValueError("Access and refresh token lifetimes must be positive.")
        return self

    @property
    def PAYMENT_MODE(self) -> Optional[str]:
        if not self.RAZORPAY_KEY_ID:
            return None
        if self.RAZORPAY_KEY_ID.startswith("rzp_test_"):
            return "test"
        if self.RAZORPAY_KEY_ID.startswith("rzp_live_"):
            return "live"
        return None

    @property
    def media_path(self) -> Path:
        path = Path(self.MEDIA_ROOT)
        if not path.is_absolute():
            return BASE_DIR / path
        return path

    @property
    def upload_path(self) -> Path:
        path = Path(self.UPLOAD_ROOT)
        if not path.is_absolute():
            path = BASE_DIR / path
        private_path = path.resolve()
        media_path = self.media_path.resolve()
        face_path = self.private_face_path.resolve()
        if (
            private_path == media_path
            or media_path in private_path.parents
            or private_path == face_path
            or face_path in private_path.parents
        ):
            raise ValueError("UPLOAD_ROOT must be outside MEDIA_ROOT and PRIVATE_FACE_ROOT.")
        return private_path

    @property
    def private_face_path(self) -> Path:
        path = Path(self.PRIVATE_FACE_ROOT)
        if not path.is_absolute():
            path = BASE_DIR / path
        private_path = path.resolve()
        media_path = self.media_path.resolve()
        if private_path == media_path or media_path in private_path.parents:
            raise ValueError("PRIVATE_FACE_ROOT must be outside the publicly served MEDIA_ROOT.")
        return private_path

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
