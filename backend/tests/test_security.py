import logging

from app.core.logging import SecretRedactionFilter


def test_api_secrets_are_redacted_from_logs() -> None:
    record = logging.LogRecord(
        "test",
        logging.INFO,
        __file__,
        1,
        "Authorization=Bearer-secret client_secret=very-secret access_token=token-value",
        (),
        None,
    )
    assert SecretRedactionFilter().filter(record)
    message = record.getMessage()
    assert "very-secret" not in message
    assert "token-value" not in message
    assert "Bearer-secret" not in message
    assert message.count("[REDACTED]") == 3
