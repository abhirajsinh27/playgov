import base64
import hashlib
import hmac
import json
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from app.core.config import settings

RAZORPAY_API_URL = "https://api.razorpay.com/v1"


class RazorpayConfigurationError(RuntimeError):
    pass


class RazorpayServiceError(RuntimeError):
    pass


def _credentials() -> tuple[str, str]:
    if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        raise RazorpayConfigurationError(
            "Razorpay is not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET."
        )
    return settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET


def _request(method: str, path: str, payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    key_id, key_secret = _credentials()
    auth_value = base64.b64encode(f"{key_id}:{key_secret}".encode("utf-8")).decode("ascii")
    headers = {
        "Authorization": f"Basic {auth_value}",
        "Accept": "application/json",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")

    request = Request(
        f"{RAZORPAY_API_URL}{path}",
        data=data,
        headers=headers,
        method=method
    )
    try:
        with urlopen(request, timeout=15) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise RazorpayServiceError(
            f"Razorpay rejected the request (HTTP {error.code}). Check the payment configuration."
        ) from error
    except (URLError, TimeoutError) as error:
        raise RazorpayServiceError("Could not connect to Razorpay. Please try again.") from error
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise RazorpayServiceError("Razorpay returned an unreadable response.") from error

    if not isinstance(response_data, dict):
        raise RazorpayServiceError("Razorpay returned an invalid response.")
    return response_data


def create_order(
    amount_paise: int,
    receipt: str,
    notes: dict[str, str]
) -> dict[str, Any]:
    return _request(
        "POST",
        "/orders",
        {
            "amount": amount_paise,
            "currency": "INR",
            "receipt": receipt,
            "notes": notes,
        }
    )


def get_order(order_id: str) -> dict[str, Any]:
    return _request("GET", f"/orders/{quote(order_id, safe='')}")


def get_order_payments(order_id: str) -> dict[str, Any]:
    return _request("GET", f"/orders/{quote(order_id, safe='')}/payments")


def get_payment(payment_id: str) -> dict[str, Any]:
    return _request("GET", f"/payments/{quote(payment_id, safe='')}")


def capture_payment(payment_id: str, amount_paise: int) -> dict[str, Any]:
    return _request(
        "POST",
        f"/payments/{quote(payment_id, safe='')}/capture",
        {"amount": amount_paise, "currency": "INR"}
    )


def verify_checkout_signature(order_id: str, payment_id: str, signature: str) -> bool:
    _, key_secret = _credentials()
    payload = f"{order_id}|{payment_id}".encode("utf-8")
    expected_signature = hmac.new(
        key_secret.encode("utf-8"),
        payload,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected_signature, signature)


def verify_webhook_signature(body: bytes, signature: str) -> bool:
    webhook_secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not webhook_secret:
        raise RazorpayConfigurationError(
            "Razorpay webhooks are not configured. Set RAZORPAY_WEBHOOK_SECRET."
        )
    expected_signature = hmac.new(
        webhook_secret.encode("utf-8"),
        body,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected_signature, signature)
