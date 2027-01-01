import logging

from app.core.logging_privacy import PrivacyLogFilter


def test_log_filter_redacts_authentication_values_and_pii():
    record = logging.LogRecord(
        name="playgov",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Authorization: Bearer abc.def; password=hunter2, email=citizen@example.com",
        args=(),
        exc_info=None,
    )
    record.cookie = "refresh=opaque"
    record.payment_secret = "provider-secret"

    assert PrivacyLogFilter().filter(record)
    message = record.getMessage()
    assert "abc.def" not in message
    assert "hunter2" not in message
    assert "citizen@example.com" not in message
    assert record.cookie == "[REDACTED]"
    assert record.payment_secret == "[REDACTED]"
