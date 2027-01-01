from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from app.models.security import AuditLog

_SENSITIVE_KEY_PARTS = ("password", "secret", "token", "signature", "authorization", "cookie")


def _safe_metadata(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): _safe_metadata(item)
            for key, item in value.items()
            if not any(part in str(key).lower() for part in _SENSITIVE_KEY_PARTS)
        }
    if isinstance(value, (list, tuple)):
        return [_safe_metadata(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (uuid.UUID, datetime)):
        return value.isoformat() if isinstance(value, datetime) else str(value)
    return str(value)


def add_audit_log(
    db: Session,
    request: Optional[Request],
    action: str,
    target_type: str,
    target_id: Optional[object] = None,
    actor_id: Optional[uuid.UUID] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> AuditLog:
    ip = request.client.host if request and request.client else None
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        metadata_json=_safe_metadata(metadata or {}),
        ip=ip,
        created_at=datetime.now(timezone.utc),
    )
    db.add(entry)
    return entry
