from __future__ import annotations

from typing import Any

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.security import MemoryTokenStore, require_toss_credentials
from app.infrastructure.providers.base import MarketDataProvider


class TossMarketDataProvider(MarketDataProvider):
    """Integration boundary only; no undocumented endpoint or field is invented."""

    def __init__(self, settings: Settings, tokens: MemoryTokenStore):
        self.settings = settings
        self.tokens = tokens

    def _not_configured(self) -> None:
        require_toss_credentials(self.settings)
        raise AppError(
            "MARKET_DATA_PROVIDER_ERROR",
            "공식 토스증권 Open API 문서 매핑이 필요합니다",
            501,
        )

    async def get_instruments(self, market: str | None = None) -> list[dict[str, Any]]:
        # TODO: 공식 문서에서 인증/종목목록 엔드포인트와 응답 필드를 확인한 뒤 구현한다.
        self._not_configured()
        return []

    async def get_daily_candles(
        self, market: str, symbol: str, limit: int = 150
    ) -> list[dict[str, Any]]:
        # TODO: 공식 일봉 API의 심볼 형식, 조정주가 정책, pagination을 확인한다.
        self._not_configured()
        return []

    async def get_quote(self, market: str, symbol: str) -> dict[str, Any]:
        # TODO: 공식 현재가 API와 rate limit 문서를 확인한다.
        self._not_configured()
        return {}
