from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.infrastructure.database.models import DailyBar, Instrument
from app.infrastructure.providers.base import MarketDataProvider


class MockMarketDataProvider(MarketDataProvider):
    def __init__(self, db: Session):
        self.db = db

    async def get_instruments(self, market: str | None = None) -> list[dict[str, Any]]:
        statement = select(Instrument)
        if market:
            statement = statement.where(Instrument.market == market)
        return [
            {column.name: getattr(item, column.name) for column in Instrument.__table__.columns}
            for item in self.db.scalars(statement).all()
        ]

    async def get_daily_candles(
        self, market: str, symbol: str, limit: int = 150
    ) -> list[dict[str, Any]]:
        instrument = self.db.scalar(
            select(Instrument).where(Instrument.market == market, Instrument.symbol == symbol)
        )
        if not instrument:
            raise AppError("INSTRUMENT_NOT_FOUND", "종목을 찾을 수 없습니다", 404)
        bars = self.db.scalars(
            select(DailyBar)
            .where(DailyBar.instrument_id == instrument.id)
            .order_by(DailyBar.trading_date.desc())
            .limit(limit)
        ).all()
        return [
            {column.name: getattr(bar, column.name) for column in DailyBar.__table__.columns}
            for bar in reversed(bars)
        ]

    async def get_quote(self, market: str, symbol: str) -> dict[str, Any]:
        candles = await self.get_daily_candles(market, symbol, 2)
        if not candles:
            raise AppError("MARKET_DATA_PROVIDER_ERROR", "시세 데이터가 없습니다", 404)
        latest = candles[-1]
        previous = candles[-2] if len(candles) > 1 else latest
        change_pct = ((latest["close"] / previous["close"]) - 1) * 100 if previous["close"] else 0
        return {"price": latest["close"], "change_pct": change_pct, "volume": latest["volume"]}
