from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import Any


class MarketDataProvider(ABC):
    @abstractmethod
    async def get_instruments(self, market: str | None = None) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_daily_candles(
        self, market: str, symbol: str, limit: int = 150
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_quote(self, market: str, symbol: str) -> dict[str, Any]: ...

    async def get_premarket_observations(
        self, market: str, symbol: str, since: datetime
    ) -> dict[str, Any]:
        return {"status": "PREMARKET_DATA_UNAVAILABLE", "observations": []}

    async def get_intraday_bars(
        self, market: str, symbol: str, since: datetime
    ) -> dict[str, Any]:
        return {"status": "DATA_UNAVAILABLE", "bars": []}


class CandlePayload(dict[str, Any]):
    trading_date: date
