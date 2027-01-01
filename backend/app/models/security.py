import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, ForeignKey, Index, JSON, String, UniqueConstraint

from app.core.db import Base
from app.models.types import GUID, UTCDateTime


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    family_id = Column(GUID(), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(UTCDateTime(), nullable=False)
    family_expires_at = Column(UTCDateTime(), nullable=False)
    revoked_at = Column(UTCDateTime(), nullable=True)
    replaced_by = Column(GUID(), nullable=True)
    created_at = Column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)
    user_agent = Column(String(512), nullable=True)
    ip = Column(String(64), nullable=True)

    __table_args__ = (
        Index("ix_refresh_tokens_user_active", "user_id", "revoked_at"),
        Index("ix_refresh_tokens_family_revoked", "family_id", "revoked_at"),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    actor_id = Column(GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(80), nullable=False, index=True)
    target_type = Column(String(80), nullable=False)
    target_id = Column(String(64), nullable=True)
    metadata_json = Column("metadata", JSON, nullable=False, default=dict)
    ip = Column(String(64), nullable=True)
    created_at = Column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)

    __table_args__ = (Index("ix_audit_logs_actor_created", "actor_id", "created_at"),)


class PaymentEvent(Base):
    __tablename__ = "payment_events"
    __table_args__ = (
        UniqueConstraint("provider_event_id", name="uq_payment_events_provider_event_id"),
    )

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    provider_event_id = Column(String(128), nullable=False)
    event_type = Column(String(80), nullable=False)
    registration_id = Column(
        GUID(),
        ForeignKey("registrations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    processed_at = Column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)
    result = Column(String(40), nullable=False)
