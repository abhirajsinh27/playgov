import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.db import SessionLocal, engine
from app.core.logging_privacy import install_privacy_log_filter
from app.core.rate_limit import rate_limit_storage_status
from app.core.face_recognition import DETECTOR_MODEL, RECOGNIZER_MODEL
from app.models.user import User
import app.models  # Ensure every model is registered before startup checks.
from app.api.v1.auth import router as auth_router
from app.api.v1.facilities import router as facilities_router
from app.api.v1.registrations import router as registrations_router
from app.api.v1.attendance import router as attendance_router
from app.api.v1.admin import router as admin_router

logger = logging.getLogger("playgov.startup")


def _expected_migration_head() -> str:
    backend_dir = Path(__file__).resolve().parents[1]
    config = Config(str(backend_dir / "alembic.ini"))
    config.set_main_option("script_location", str(backend_dir / "alembic"))
    heads = ScriptDirectory.from_config(config).get_heads()
    if len(heads) != 1:
        raise RuntimeError("The Alembic migration graph must have exactly one head.")
    return heads[0]


@asynccontextmanager
async def lifespan(app: FastAPI):
    install_privacy_log_filter()
    if settings.STORAGE_BACKEND == "local":
        settings.upload_path.mkdir(parents=True, exist_ok=True)

    inspector = inspect(engine)
    if not inspector.has_table("alembic_version"):
        raise RuntimeError("Database migrations are required before startup. Run `alembic upgrade head`.")
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
    expected_revision = _expected_migration_head()
    if revision != expected_revision:
        raise RuntimeError(
            "Database schema is not at the latest migration. Run `alembic upgrade head` before startup."
        )

    with SessionLocal() as db:
        has_super_admin = db.query(User.id).filter(
            User.role == "super_admin",
            User.is_active.is_(True),
        ).first()
    if not has_super_admin:
        logger.warning(
            "No active super-admin exists. Create one with `python -m app.cli create-super-admin`."
        )
    yield


def create_app(runtime_settings=settings) -> FastAPI:
    docs_enabled = runtime_settings.ENVIRONMENT != "production" or runtime_settings.ENABLE_DOCS
    app = FastAPI(
        title="PlayGov API",
        description="Automated registration & attendance workflow for Ahmedabad Municipal Sports Complexes (PlayGov)",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    origins = runtime_settings.CORS_ORIGINS
    if isinstance(origins, str):
        origins = [origin.strip() for origin in origins.split(",") if origin.strip()]

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=runtime_settings.ALLOWED_HOSTS or ["*"],
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    )

    @app.middleware("http")
    async def request_security_middleware(request: Request, call_next):
        request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(self)"
        if runtime_settings.ENVIRONMENT == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        logger.info(
            "request_complete",
            extra={"request_id": request_id, "status_code": response.status_code},
        )
        return response

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, error: Exception):
        request_id = getattr(request.state, "request_id", uuid.uuid4().hex)
        logger.error(
            "unhandled_server_error",
            extra={"request_id": request_id, "error_type": type(error).__name__},
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "request_id": request_id},
            headers={"X-Request-ID": request_id},
        )

    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(facilities_router, prefix="/api/v1")
    app.include_router(registrations_router, prefix="/api/v1")
    app.include_router(attendance_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1")

    @app.get("/")
    def root():
        return {
            "message": "Welcome to PlayGov API - Ahmedabad Municipal Sports Complexes",
            "docs_url": "/docs" if docs_enabled else None,
            "api_v1": "/api/v1",
        }

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        database_ready = True
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError:
            database_ready = False

        face_models = {
            "detector": DETECTOR_MODEL.is_file(),
            "recognizer": RECOGNIZER_MODEL.is_file(),
        }
        rate_limit_storage = rate_limit_storage_status()
        is_ready = database_ready and all(face_models.values()) and rate_limit_storage != "unavailable"
        return JSONResponse(
            status_code=200 if is_ready else 503,
            content={
                "status": "ready" if is_ready else "not_ready",
                "database": "ok" if database_ready else "unavailable",
                "face_models": face_models,
                "rate_limit_storage": rate_limit_storage,
            },
        )

    return app


app = create_app()
