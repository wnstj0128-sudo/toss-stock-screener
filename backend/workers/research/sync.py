from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.infrastructure.database.models import SyncCursor


@dataclass(frozen=True, slots=True)
class SyncResult:
    stream: str
    received: int
    sent: int
    cursor: str
    queued: int
    status: str


class CloudSyncClient:
    """Authenticated incremental HTTPS sync with durable retry queue."""

    allowed_download_streams = {
        "market-data",
        "features",
        "paper-outcomes",
        "decision-quality",
        "research-queue",
        "strategies",
        "models",
    }
    allowed_upload_streams = {
        "research-results",
        "candidate-strategies",
        "candidate-models",
        "backtests",
        "walk-forward",
    }

    def __init__(
        self,
        db: Session,
        base_url: str,
        token: str,
        *,
        timeout_seconds: int = 15,
    ) -> None:
        if base_url and not base_url.lower().startswith("https://"):
            raise ValueError("Cloud Sync는 HTTPS URL만 허용합니다")
        self.db = db
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout_seconds = timeout_seconds

    def download(self, stream: str) -> tuple[list[dict[str, Any]], SyncResult]:
        if stream not in self.allowed_download_streams:
            raise ValueError("허용되지 않은 download stream")
        cursor = self._cursor(stream)
        response = self._request("GET", f"/api/v1/sync/{stream}", params={"after": cursor.cursor_value})
        payload = response.json()
        items = list(payload.get("items", []))
        cursor.cursor_value = str(payload.get("next_cursor", cursor.cursor_value))
        cursor.last_success_at = datetime.now(UTC).replace(tzinfo=None)
        cursor.last_error = None
        self.db.commit()
        return items, SyncResult(stream, len(items), 0, cursor.cursor_value, len(cursor.pending_payloads), "OK")

    def upload(self, stream: str, items: list[dict[str, Any]]) -> SyncResult:
        if stream not in self.allowed_upload_streams:
            raise ValueError("허용되지 않은 upload stream")
        cursor = self._cursor(stream)
        queue = [*cursor.pending_payloads, *items]
        try:
            response = self._request(
                "POST", f"/api/v1/sync/{stream}", json={"cursor": cursor.cursor_value, "items": queue}
            )
            payload = response.json()
            cursor.cursor_value = str(payload.get("next_cursor", cursor.cursor_value))
            cursor.pending_payloads = []
            cursor.last_success_at = datetime.now(UTC).replace(tzinfo=None)
            cursor.last_error = None
            self.db.commit()
            return SyncResult(stream, 0, len(queue), cursor.cursor_value, 0, "OK")
        except (httpx.HTTPError, ValueError) as exc:
            cursor.pending_payloads = queue
            cursor.last_error = str(exc)[:500]
            self.db.commit()
            return SyncResult(stream, 0, 0, cursor.cursor_value, len(queue), "QUEUED_RETRY")

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        if not self.base_url or not self.token:
            raise ValueError("Cloud URL 또는 인증 토큰이 설정되지 않았습니다")
        headers = {"Authorization": f"Bearer {self.token}", "User-Agent": "FutureCoResearch/1"}
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = httpx.request(
                    method,
                    self.base_url + path,
                    headers=headers,
                    timeout=self.timeout_seconds,
                    **kwargs,
                )
                response.raise_for_status()
                return response
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt == 2:
                    raise
        raise RuntimeError("unreachable") from last_error

    def _cursor(self, stream: str) -> SyncCursor:
        cursor = self.db.get(SyncCursor, stream)
        if cursor is None:
            cursor = SyncCursor(stream_name=stream, cursor_value="0", pending_payloads=[])
            self.db.add(cursor)
            self.db.flush()
        return cursor
