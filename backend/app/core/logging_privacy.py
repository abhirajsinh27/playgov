import logging
import re
from typing import Any

_SECRET_FIELD = re.compile(
    r"(?i)\b(authorization|proxy-authorization|cookie|set-cookie|password|signature|secret|"
    r"api[_ -]?key|token|face[_ -]?(?:data|template|reference)|full[_ -]?name|name|email|"
    r"phone|mobile|address|ip)\b\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^\r\n,]+)"
)
_BEARER_VALUE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")
_EMAIL_ADDRESS = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SENSITIVE_NAMES = {
    "authorization",
    "proxyauthorization",
    "cookie",
    "setcookie",
    "password",
    "signature",
    "secret",
    "apikey",
    "token",
    "facedata",
    "facetemplate",
    "facereference",
    "fullname",
    "name",
    "email",
    "phone",
    "mobile",
    "address",
    "ip",
}
_SENSITIVE_PARTS = (
    "authorization",
    "cookie",
    "password",
    "signature",
    "secret",
    "apikey",
    "token",
    "face",
)


def _is_sensitive_name(value: object) -> bool:
    normalized = str(value).lower().replace("-", "").replace("_", "")
    return normalized in _SENSITIVE_NAMES or any(part in normalized for part in _SENSITIVE_PARTS)


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if _is_sensitive_name(key)
            else _redact(item)
            for key, item in value.items()
        }
    if isinstance(value, tuple):
        return tuple(_redact(item) for item in value)
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, str):
        value = _SECRET_FIELD.sub(lambda match: f"{match.group(1)}=[REDACTED]", value)
        value = _BEARER_VALUE.sub("Bearer [REDACTED]", value)
        return _EMAIL_ADDRESS.sub("[REDACTED]", value)
    return value


class PrivacyLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _redact(record.msg)
        record.args = _redact(record.args)
        for key, value in tuple(record.__dict__.items()):
            if _is_sensitive_name(key):
                record.__dict__[key] = "[REDACTED]"
            elif isinstance(value, (str, dict, list, tuple)):
                record.__dict__[key] = _redact(value)
        return True


def install_privacy_log_filter() -> None:
    privacy_filter = PrivacyLogFilter()
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(level=logging.INFO)
    for logger_name in ("", "uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(logger_name)
        if not any(isinstance(item, PrivacyLogFilter) for item in logger.filters):
            logger.addFilter(privacy_filter)
        for handler in logger.handlers:
            if not any(isinstance(item, PrivacyLogFilter) for item in handler.filters):
                handler.addFilter(privacy_filter)
