from __future__ import annotations

import logging
import re
from typing import Any

SENSITIVE_PATTERN = re.compile(
    r"(?i)(authorization|client[_ -]?secret|access[_ -]?token)(\s*[:=]\s*)([^\s,;]+)"
)


class SecretRedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = SENSITIVE_PATTERN.sub(r"\1\2[REDACTED]", message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.addFilter(SecretRedactionFilter())
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def safe_context(**values: Any) -> dict[str, Any]:
    blocked = {"authorization", "client_secret", "access_token", "token"}
    return {
        key: ("[REDACTED]" if key.lower() in blocked else value) for key, value in values.items()
    }
