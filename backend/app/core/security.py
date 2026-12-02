from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.core.exceptions import AppError


@dataclass(slots=True)
class MemoryTokenStore:
    """Process-local token holder. Tokens are never persisted."""

    _access_token: str | None = None

    def set(self, token: str) -> None:
        self._access_token = token

    def get(self) -> str | None:
        return self._access_token

    def clear(self) -> None:
        self._access_token = None


def require_toss_credentials(settings: Settings) -> None:
    if not settings.toss_credentials_configured:
        raise AppError("ENV_NOT_CONFIGURED", "환경변수가 설정되지 않았습니다", 503)


token_store = MemoryTokenStore()
