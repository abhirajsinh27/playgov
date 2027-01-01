import unittest
import asyncio
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException
from starlette.requests import Request

from app.core.memberships import add_calendar_month
from app.api.v1.registrations import (
    create_registration_payment_order,
    get_payment_mode,
    razorpay_payment_webhook,
    simulate_registration_payment,
    verify_registration_payment,
)
from app.core.razorpay import RazorpayConfigurationError
from app.core.razorpay import (
    create_order as razorpay_create_order,
    get_order_payments as razorpay_get_order_payments,
)
from app.models.registration import Registration
from app.models.security import PaymentEvent
from app.schemas.registration import RazorpayPaymentVerification


class FakeQuery:
    def __init__(self, value):
        self.value = value

    def options(self, *args, **kwargs):
        return self

    def filter(self, *args, **kwargs):
        return self

    def with_for_update(self, *args, **kwargs):
        return self

    def populate_existing(self):
        return self

    def first(self):
        if isinstance(self.value, list):
            return self.value[0] if self.value else None
        return self.value


class FakeDatabase:
    def __init__(self, registration):
        self.registration = registration
        self.events = []
        self.committed = False

    def query(self, model):
        if model is Registration:
            return FakeQuery(self.registration)
        if model is PaymentEvent:
            return FakeQuery(self.events)
        raise AssertionError(f"Unexpected query model: {model}")

    def add(self, value):
        if isinstance(value, PaymentEvent):
            self.events.append(value)

    def commit(self):
        self.committed = True

    def refresh(self, registration):
        return None

    def flush(self):
        return None


def make_webhook_request(payload):
    body = json.dumps(payload).encode("utf-8")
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
        "headers": []
    }
    body_sent = False

    async def receive():
        nonlocal body_sent
        if body_sent:
            return {"type": "http.disconnect"}
        body_sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    return Request(scope, receive)


def make_registration():
    return SimpleNamespace(
        id=uuid4(),
        user_id=uuid4(),
        facility_id=uuid4(),
        user=SimpleNamespace(),
        facility=SimpleNamespace(name="Test Complex"),
        sport=SimpleNamespace(
            name="Badminton",
            monthly_price=Decimal("125.50")
        ),
        status="approved",
        payment_status="unpaid",
        payment_amount=None,
        razorpay_order_id=None,
        amount_paid=None,
        paid_at=None,
        payment_reference=None,
        receipt_number=None,
        razorpay_order_created_at=None,
    )


class RazorpayPaymentTests(unittest.TestCase):
    def test_payment_mode_reports_demo_setting(self):
        citizen = SimpleNamespace(id=uuid4())

        with patch("app.api.v1.registrations.settings.DEMO_PAYMENTS_ENABLED", True):
            result = get_payment_mode(citizen)

        self.assertEqual(result, {"mode": "demo"})

    def test_payment_mode_reports_test_key_prefix(self):
        citizen = SimpleNamespace(id=uuid4())

        with patch("app.api.v1.registrations.settings.DEMO_PAYMENTS_ENABLED", False), \
                patch("app.api.v1.registrations.settings.RAZORPAY_KEY_ID", "rzp_test_id"):
            result = get_payment_mode(citizen)

        self.assertEqual(result, {"mode": "test"})

    def test_payment_mode_reports_live_key_prefix(self):
        citizen = SimpleNamespace(id=uuid4())

        with patch("app.api.v1.registrations.settings.DEMO_PAYMENTS_ENABLED", False), \
                patch("app.api.v1.registrations.settings.RAZORPAY_KEY_ID", "rzp_live_id"):
            result = get_payment_mode(citizen)

        self.assertEqual(result, {"mode": "live"})

    def test_demo_payment_marks_approved_registration_paid_without_razorpay(self):
        registration = make_registration()
        db = FakeDatabase(registration)
        citizen = SimpleNamespace(id=registration.user_id)

        with patch("app.api.v1.registrations.settings.DEMO_PAYMENTS_ENABLED", True):
            result = simulate_registration_payment(registration.id, db, citizen)

        self.assertIs(result, registration)
        self.assertEqual(registration.payment_status, "paid")
        self.assertEqual(registration.payment_amount, Decimal("125.50"))
        self.assertEqual(registration.amount_paid, Decimal("125.50"))
        self.assertTrue(registration.payment_reference.startswith("demo-"))
        self.assertIsNotNone(registration.paid_at)
        self.assertEqual(registration.membership_expires_at, add_calendar_month(registration.paid_at))
        self.assertTrue(db.committed)

    def test_demo_payment_is_disabled_by_default(self):
        registration = make_registration()
        db = FakeDatabase(registration)
        citizen = SimpleNamespace(id=registration.user_id)

        with patch("app.api.v1.registrations.settings.DEMO_PAYMENTS_ENABLED", False):
            with self.assertRaises(HTTPException) as raised:
                simulate_registration_payment(registration.id, db, citizen)

        self.assertEqual(raised.exception.status_code, 403)
        self.assertEqual(registration.payment_status, "unpaid")
        self.assertFalse(db.committed)

    def test_create_order_uses_supported_order_fields(self):
        response = {"id": "order_test123"}

        with patch("app.core.razorpay._request", return_value=response) as request:
            result = razorpay_create_order(12550, "registration-ref", {"user_id": "user-ref"})

        self.assertIs(result, response)
        request.assert_called_once_with(
            "POST",
            "/orders",
            {
                "amount": 12550,
                "currency": "INR",
                "receipt": "registration-ref",
                "notes": {"user_id": "user-ref"},
            }
        )

    def test_order_payments_are_fetched_from_the_provider_endpoint(self):
        response = {"items": []}

        with patch("app.core.razorpay._request", return_value=response) as request:
            result = razorpay_get_order_payments("order_test123")

        self.assertIs(result, response)
        request.assert_called_once_with("GET", "/orders/order_test123/payments")

    def test_create_order_uses_server_price_and_keeps_registration_unpaid(self):
        registration = make_registration()
        db = FakeDatabase(registration)
        citizen = SimpleNamespace(id=registration.user_id)
        provider_order = {
            "id": "order_test123",
            "receipt": str(registration.id),
            "amount": 12550,
            "currency": "INR",
            "status": "created"
        }

        with patch("app.api.v1.registrations.settings.RAZORPAY_KEY_ID", "rzp_test_id"), \
                patch("app.api.v1.registrations.create_order", return_value=provider_order) as create_order:
            result = create_registration_payment_order(registration.id, db, citizen)

        self.assertEqual(create_order.call_args.args[0], 12550)
        self.assertEqual(result["amount"], 12550)
        self.assertEqual(result["order_id"], "order_test123")
        self.assertEqual(registration.razorpay_order_id, "order_test123")
        self.assertEqual(registration.payment_amount, Decimal("125.50"))
        self.assertEqual(registration.payment_status, "unpaid")
        self.assertTrue(db.committed)

    def test_missing_razorpay_credentials_fail_without_marking_paid(self):
        registration = make_registration()
        db = FakeDatabase(registration)
        citizen = SimpleNamespace(id=registration.user_id)

        with patch(
            "app.api.v1.registrations.create_order",
            side_effect=RazorpayConfigurationError("Razorpay is not configured.")
        ):
            with self.assertRaises(HTTPException) as raised:
                create_registration_payment_order(registration.id, db, citizen)

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(registration.payment_status, "unpaid")
        self.assertFalse(db.committed)

    def test_create_order_rejects_mismatched_provider_amount(self):
        registration = make_registration()
        db = FakeDatabase(registration)
        citizen = SimpleNamespace(id=registration.user_id)
        provider_order = {
            "id": "order_test123",
            "receipt": str(registration.id),
            "amount": 12549,
            "currency": "INR",
            "status": "created"
        }

        with patch("app.api.v1.registrations.settings.RAZORPAY_KEY_ID", "rzp_test_id"), \
                patch("app.api.v1.registrations.create_order", return_value=provider_order):
            with self.assertRaises(HTTPException) as raised:
                create_registration_payment_order(registration.id, db, citizen)

        self.assertEqual(raised.exception.status_code, 502)
        self.assertIsNone(registration.razorpay_order_id)
        self.assertFalse(db.committed)

    def test_expired_order_is_replaced_with_a_fresh_order(self):
        registration = make_registration()
        registration.razorpay_order_id = "order_old"
        registration.razorpay_order_created_at = datetime.now(timezone.utc) - timedelta(minutes=31)
        registration.payment_amount = Decimal("125.50")
        db = FakeDatabase(registration)
        citizen = SimpleNamespace(id=registration.user_id)
        new_order = {
            "id": "order_new",
            "receipt": str(registration.id),
            "amount": 12550,
            "currency": "INR",
            "status": "created",
        }

        with patch("app.api.v1.registrations.settings.RAZORPAY_KEY_ID", "rzp_test_id"), \
                patch("app.api.v1.registrations.create_order", return_value=new_order) as create_order, \
                patch("app.api.v1.registrations.get_order", return_value={"status": "created"}) as get_order:
            result = create_registration_payment_order(registration.id, db, citizen)

        get_order.assert_called_once_with("order_old")
        create_order.assert_called_once()
        self.assertEqual(registration.razorpay_order_id, "order_new")
        self.assertIsNotNone(registration.razorpay_order_created_at)
        self.assertEqual(result["order_id"], "order_new")

    def test_invalid_checkout_signature_does_not_query_payment(self):
        registration = make_registration()
        registration.razorpay_order_id = "order_test123"
        registration.payment_amount = Decimal("125.50")
        db = FakeDatabase(registration)
        citizen = SimpleNamespace(id=registration.user_id)
        verification = RazorpayPaymentVerification(
            razorpay_order_id="order_test123",
            razorpay_payment_id="pay_test123",
            razorpay_signature="invalid"
        )

        with patch("app.api.v1.registrations.verify_checkout_signature", return_value=False), \
                patch("app.api.v1.registrations.get_payment") as get_payment:
            with self.assertRaises(HTTPException) as raised:
                verify_registration_payment(registration.id, verification, db, citizen)

        self.assertEqual(raised.exception.status_code, 400)
        get_payment.assert_not_called()
        self.assertEqual(registration.payment_status, "unpaid")

    def test_captured_payment_is_recorded_only_after_provider_confirmation(self):
        registration = make_registration()
        registration.razorpay_order_id = "order_test123"
        registration.payment_amount = Decimal("125.50")
        db = FakeDatabase(registration)
        citizen = SimpleNamespace(id=registration.user_id)
        verification = RazorpayPaymentVerification(
            razorpay_order_id="order_test123",
            razorpay_payment_id="pay_test123",
            razorpay_signature="valid"
        )
        payment = {
            "id": "pay_test123",
            "order_id": "order_test123",
            "amount": 12550,
            "currency": "INR",
            "status": "captured"
        }

        with patch("app.api.v1.registrations.verify_checkout_signature", return_value=True), \
                patch("app.api.v1.registrations.get_payment", return_value=payment):
            result = verify_registration_payment(registration.id, verification, db, citizen)

        self.assertIs(result, registration)
        self.assertEqual(registration.payment_status, "paid")
        self.assertEqual(registration.payment_reference, "pay_test123")
        self.assertEqual(registration.amount_paid, Decimal("125.5"))
        self.assertIsNotNone(registration.paid_at)
        self.assertEqual(registration.membership_expires_at, add_calendar_month(registration.paid_at))
        self.assertTrue(db.committed)

    def test_authorized_payment_is_captured_before_recording_paid(self):
        registration = make_registration()
        registration.razorpay_order_id = "order_test123"
        registration.razorpay_order_created_at = datetime.now(timezone.utc)
        registration.payment_amount = Decimal("125.50")
        db = FakeDatabase(registration)
        citizen = SimpleNamespace(id=registration.user_id)
        verification = RazorpayPaymentVerification(
            razorpay_order_id="order_test123",
            razorpay_payment_id="pay_test123",
            razorpay_signature="valid"
        )
        authorized_payment = {
            "id": "pay_test123",
            "order_id": "order_test123",
            "amount": 12550,
            "currency": "INR",
            "status": "authorized"
        }
        captured_payment = {**authorized_payment, "status": "captured"}

        with patch("app.api.v1.registrations.verify_checkout_signature", return_value=True), \
                patch("app.api.v1.registrations.get_payment", return_value=authorized_payment), \
                patch("app.api.v1.registrations.capture_payment", return_value=captured_payment) as capture:
            verify_registration_payment(registration.id, verification, db, citizen)

        capture.assert_called_once_with("pay_test123", 12550)
        self.assertEqual(registration.payment_status, "paid")

    def test_expired_authorized_order_is_not_captured(self):
        registration = make_registration()
        registration.razorpay_order_id = "order_test123"
        registration.razorpay_order_created_at = datetime.now(timezone.utc) - timedelta(minutes=31)
        registration.payment_amount = Decimal("125.50")
        db = FakeDatabase(registration)
        citizen = SimpleNamespace(id=registration.user_id)
        verification = RazorpayPaymentVerification(
            razorpay_order_id="order_test123",
            razorpay_payment_id="pay_test123",
            razorpay_signature="valid"
        )
        authorized_payment = {
            "id": "pay_test123",
            "order_id": "order_test123",
            "amount": 12550,
            "currency": "INR",
            "status": "authorized"
        }

        with patch("app.api.v1.registrations.verify_checkout_signature", return_value=True), \
                patch("app.api.v1.registrations.get_payment", return_value=authorized_payment), \
                patch("app.api.v1.registrations.capture_payment") as capture:
            with self.assertRaises(HTTPException) as raised:
                verify_registration_payment(registration.id, verification, db, citizen)

        self.assertEqual(raised.exception.status_code, 409)
        capture.assert_not_called()
        self.assertEqual(registration.payment_status, "unpaid")

    def test_captured_payment_webhook_marks_registration_paid(self):
        registration = make_registration()
        registration.razorpay_order_id = "order_test123"
        registration.payment_amount = Decimal("125.50")
        db = FakeDatabase(registration)
        request = make_webhook_request({
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_test123",
                        "order_id": "order_test123",
                        "amount": 12550,
                        "currency": "INR",
                        "status": "captured"
                    }
                }
            }
        })

        with patch("app.api.v1.registrations.verify_webhook_signature", return_value=True):
            result = asyncio.run(
                razorpay_payment_webhook(request, "valid", "evt_payment_captured", db)
            )

        self.assertEqual(result, {"status": "captured"})
        self.assertEqual(registration.payment_status, "paid")
        self.assertEqual(registration.payment_reference, "pay_test123")
        self.assertEqual(len(db.events), 1)

        duplicate = make_webhook_request({
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_test123",
                        "order_id": "order_test123",
                        "amount": 12550,
                        "currency": "INR",
                        "status": "captured"
                    }
                }
            }
        })
        with patch("app.api.v1.registrations.verify_webhook_signature", return_value=True):
            repeated_result = asyncio.run(
                razorpay_payment_webhook(duplicate, "valid", "evt_payment_captured", db)
            )

        self.assertEqual(repeated_result["status"], "already processed")
        self.assertEqual(len(db.events), 1)

    def test_malformed_captured_webhook_payload_is_rejected(self):
        request = make_webhook_request({"event": "payment.captured", "payload": None})

        with patch("app.api.v1.registrations.verify_webhook_signature", return_value=True):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(
                    razorpay_payment_webhook(
                        request,
                        "valid",
                        "evt_malformed",
                        FakeDatabase(None),
                    )
                )

        self.assertEqual(raised.exception.status_code, 400)
        self.assertIn("details are missing", raised.exception.detail)


if __name__ == "__main__":
    unittest.main()
