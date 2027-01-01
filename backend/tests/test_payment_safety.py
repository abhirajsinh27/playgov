import asyncio
import json
from datetime import time
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

import app.models
from app.api.v1.registrations import razorpay_payment_webhook, verify_registration_payment
from app.core.config import Settings
from app.core.db import Base
from app.models.facility import Facility
from app.models.registration import Registration
from app.models.security import AuditLog, PaymentEvent
from app.models.sport import Sport
from app.models.user import User
from app.schemas.registration import RazorpayPaymentVerification


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def create_registration(db):
    user = User(email=f"{uuid4()}@example.com", hashed_password="hash", role="citizen")
    facility = Facility(name="Test Complex", address="Test")
    db.add_all([user, facility])
    db.flush()
    sport = Sport(
        facility_id=facility.id,
        name="Badminton",
        monthly_price=Decimal("125.50"),
        start_time=time(6, 0),
        end_time=time(8, 0),
    )
    db.add(sport)
    db.flush()
    registration = Registration(
        user_id=user.id,
        facility_id=facility.id,
        sport_id=sport.id,
        status="approved",
        payment_status="unpaid",
        payment_amount=Decimal("125.50"),
        razorpay_order_id=f"order_{uuid4().hex}",
    )
    db.add(registration)
    db.commit()
    return user, registration


def webhook_request(payload):
    body = json.dumps(payload).encode("utf-8")
    sent = False

    async def receive():
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/api/v1/registrations/payment/webhook",
        "raw_path": b"/api/v1/registrations/payment/webhook",
        "query_string": b"",
        "root_path": "",
        "headers": [],
        "client": ("127.0.0.1", 5000),
        "server": ("testserver", 443),
    }
    return Request(scope, receive)


def payment_event(event_type, registration, **values):
    return {
        "event": event_type,
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_test_once",
                    "order_id": registration.razorpay_order_id,
                    "amount": 12550,
                    "currency": "INR",
                    "status": "captured",
                    **values,
                }
            }
        },
    }


def call_webhook(db, event_id, payload):
    with patch("app.api.v1.registrations.verify_webhook_signature", return_value=True):
        return asyncio.run(
            razorpay_payment_webhook(
                webhook_request(payload),
                "valid-signature",
                event_id,
                db,
            )
        )


def test_demo_payments_are_rejected_outside_development():
    with pytest.raises(ValidationError, match="DEMO_PAYMENTS_ENABLED may only be true"):
        Settings(
            _env_file=None,
            ENVIRONMENT="staging",
            JWT_SECRET="j" * 48,
            DEMO_PAYMENTS_ENABLED=True,
        )


def test_live_razorpay_key_is_rejected_outside_production():
    with pytest.raises(ValidationError, match="Live Razorpay keys require"):
        Settings(
            _env_file=None,
            ENVIRONMENT="staging",
            JWT_SECRET="j" * 48,
            RAZORPAY_KEY_ID="rzp_live_example",
            ALLOW_LIVE_PAYMENTS=True,
        )


def test_live_razorpay_key_requires_explicit_production_opt_in():
    with pytest.raises(ValidationError, match="Live Razorpay keys require"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            JWT_SECRET="j" * 48,
            RAZORPAY_KEY_ID="rzp_live_example",
            ALLOW_LIVE_PAYMENTS=False,
        )


def test_unrecognized_razorpay_key_prefix_is_rejected():
    with pytest.raises(ValidationError, match="RAZORPAY_KEY_ID must start with"):
        Settings(
            _env_file=None,
            ENVIRONMENT="development",
            JWT_SECRET="j" * 48,
            RAZORPAY_KEY_ID="example_key",
        )


def test_payment_mode_comes_from_razorpay_key_prefix():
    test_settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        JWT_SECRET="j" * 48,
        RAZORPAY_KEY_ID="rzp_test_example",
    )
    assert test_settings.PAYMENT_MODE == "test"

    live_settings = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DATABASE_URL="postgresql://localhost/playgov",
        JWT_SECRET="j" * 48,
        COOKIE_SECURE=True,
        CORS_ORIGINS=["https://playgov.example"],
        ALLOWED_HOSTS=["playgov.example"],
        RATE_LIMIT_REDIS_URL="redis://localhost:6379/0",
        FACE_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"),
        RAZORPAY_KEY_ID="rzp_live_example",
        ALLOW_LIVE_PAYMENTS=True,
    )
    assert live_settings.PAYMENT_MODE == "live"


def test_duplicate_webhook_event_is_ignored_once(db):
    _, registration = create_registration(db)
    event = payment_event("payment.captured", registration)

    first = call_webhook(db, "evt_same_id", event)
    second = call_webhook(db, "evt_same_id", event)

    assert first == {"status": "captured"}
    assert second == {"status": "already processed", "result": "captured"}
    assert registration.payment_status == "paid"
    assert db.query(PaymentEvent).count() == 1
    assert db.query(AuditLog).filter(AuditLog.action == "payment_recorded").count() == 1


def test_verify_and_webhook_overlap_records_payment_once(db):
    user, registration = create_registration(db)
    payment = {
        "id": "pay_test_once",
        "order_id": registration.razorpay_order_id,
        "amount": 12550,
        "currency": "INR",
        "status": "captured",
    }
    verification = RazorpayPaymentVerification(
        razorpay_order_id=registration.razorpay_order_id,
        razorpay_payment_id=payment["id"],
        razorpay_signature="valid",
    )

    with patch("app.api.v1.registrations.check_user_rate_limit"), \
            patch("app.api.v1.registrations.verify_checkout_signature", return_value=True), \
            patch("app.api.v1.registrations.get_payment", return_value=payment):
        verify_registration_payment(registration.id, verification, db, user)

    webhook_result = call_webhook(
        db,
        "evt_verify_race",
        payment_event("payment.captured", registration),
    )

    assert webhook_result == {"status": "already_paid"}
    assert registration.payment_status == "paid"
    assert registration.payment_reference == payment["id"]
    assert db.query(func.count(AuditLog.id)).filter(AuditLog.action == "payment_recorded").scalar() == 1
    assert db.query(PaymentEvent).count() == 1


def test_payment_failed_event_is_recorded_without_marking_membership_paid(db):
    _, registration = create_registration(db)
    event = payment_event("payment.failed", registration, status="failed")

    result = call_webhook(db, "evt_payment_failed", event)

    assert result == {"status": "failed"}
    assert registration.payment_status == "unpaid"
    assert db.query(PaymentEvent).one().result == "failed"


def test_order_paid_event_fetches_and_records_captured_payment(db):
    _, registration = create_registration(db)
    event = {
        "event": "order.paid",
        "payload": {
            "order": {
                "entity": {
                    "id": registration.razorpay_order_id,
                    "status": "paid",
                }
            }
        },
    }
    captured = {
        "id": "pay_order_paid",
        "order_id": registration.razorpay_order_id,
        "amount": 12550,
        "currency": "INR",
        "status": "captured",
    }

    with patch("app.api.v1.registrations.get_order_payments", return_value={"items": [captured]}):
        result = call_webhook(db, "evt_order_paid", event)

    assert result == {"status": "captured"}
    assert registration.payment_status == "paid"
    assert registration.payment_reference == "pay_order_paid"
    assert db.query(PaymentEvent).one().event_type == "order.paid"
