from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.infrastructure.database.models import (
    DailyBar,
    Instrument,
    TechnicalIndicator,
    TechnicalSignal,
)
from app.infrastructure.database.session import get_db

router = APIRouter(tags=["stocks"])
KST = ZoneInfo("Asia/Seoul")
RANGE_LIMITS = {"1d": 1, "5d": 5, "1m": 22, "3m": 66, "6m": 132, "1y": 260}


def _instrument(db: Session, market: str, symbol: str) -> Instrument:
    item = db.scalar(
        select(Instrument).where(Instrument.market == market.upper(), Instrument.symbol == symbol)
    )
    if not item:
        raise AppError("INSTRUMENT_NOT_FOUND", "종목을 찾을 수 없습니다", 404)
    return item


@router.get("/stocks/{market}/{symbol}")
def stock_detail(market: str, symbol: str, db: Session = Depends(get_db)) -> dict[str, object]:
    item = _instrument(db, market, symbol)
    latest_bar = db.scalar(
        select(DailyBar)
        .where(DailyBar.instrument_id == item.id)
        .order_by(DailyBar.trading_date.desc())
    )
    latest_indicator = db.scalar(
        select(TechnicalIndicator)
        .where(TechnicalIndicator.instrument_id == item.id)
        .order_by(TechnicalIndicator.trading_date.desc())
    )
    return {
        "instrument": {
            column.name: getattr(item, column.name) for column in Instrument.__table__.columns
        },
        "quote": None
        if latest_bar is None
        else {
            "price": latest_bar.close,
            "volume": latest_bar.volume,
            "trading_date": latest_bar.trading_date,
            "is_final": latest_bar.is_final,
        },
        "indicators": None
        if latest_indicator is None
        else {
            column.name: getattr(latest_indicator, column.name)
            for column in TechnicalIndicator.__table__.columns
        },
    }


@router.get("/stocks/{market}/{symbol}/candles")
def stock_candles(
    market: str,
    symbol: str,
    interval: str = Query("1d", pattern="^(1d)$"),
    range_key: str = Query("6m", alias="range", pattern="^(1d|5d|1m|3m|6m|1y)$"),
    before: date | None = None,
    limit: int | None = Query(None, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    item = _instrument(db, market, symbol)
    requested_limit = limit or RANGE_LIMITS[range_key]
    bar_query = select(DailyBar).where(DailyBar.instrument_id == item.id)
    if before is not None:
        bar_query = bar_query.where(DailyBar.trading_date < before)
    raw_bars = list(
        db.scalars(
            bar_query.order_by(DailyBar.trading_date.desc()).limit(requested_limit + 1)
        ).all()
    )
    has_older = len(raw_bars) > requested_limit
    bars = list(reversed(raw_bars[:requested_limit]))
    deduplicated = {bar.trading_date: bar for bar in bars}
    bars = [deduplicated[key] for key in sorted(deduplicated)]
    indicators = {
        row.trading_date: row
        for row in db.scalars(
            select(TechnicalIndicator).where(
                TechnicalIndicator.instrument_id == item.id,
                TechnicalIndicator.trading_date.in_([bar.trading_date for bar in bars]),
            )
        ).all()
    }
    signals = db.scalars(
        select(TechnicalSignal).where(
            TechnicalSignal.instrument_id == item.id,
            TechnicalSignal.signal_date.in_([bar.trading_date for bar in bars]),
        )
    ).all()
    return {
        "symbol": item.symbol,
        "market": item.market,
        "exchange": item.exchange,
        "interval": interval,
        "range": range_key,
        "candles": [
            {
                "date": bar.trading_date,
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
                "volume": bar.volume,
                "is_final": bar.is_final,
                "ma5": getattr(indicators.get(bar.trading_date), "ma5", None),
                "ma20": getattr(indicators.get(bar.trading_date), "ma20", None),
                "ma60": getattr(indicators.get(bar.trading_date), "ma60", None),
                "ma120": getattr(indicators.get(bar.trading_date), "ma120", None),
            }
            for bar in bars
        ],
        "signals": [
            {
                "date": signal.signal_date,
                "type": signal.signal_type,
                "label": (
                    f"{signal.short_window}→{signal.long_window}"
                    if signal.short_window and signal.long_window
                    else signal.signal_type
                ),
                "direction": signal.direction,
                "distance_pct": signal.distance_pct,
                "volume_ratio": signal.volume_ratio,
                "is_confirmed": signal.is_confirmed,
            }
            for signal in signals
        ],
        "next_before": bars[0].trading_date if has_older and bars else None,
        "is_market_open": bool(bars and not bars[-1].is_final),
        "generated_at": datetime.now(KST),
    }


def _quote_payload(db: Session, item: Instrument) -> dict[str, object]:
    bars = db.scalars(
        select(DailyBar)
        .where(DailyBar.instrument_id == item.id)
        .order_by(DailyBar.trading_date.desc())
        .limit(2)
    ).all()
    if not bars:
        raise AppError("QUOTE_NOT_FOUND", "시세 데이터가 없습니다", 404)
    latest = bars[0]
    previous_close = bars[1].close if len(bars) > 1 else latest.close
    change = latest.close - previous_close
    change_pct = change / previous_close * 100 if previous_close else 0
    close_time = time(15, 30) if item.market == "KR" else time(16, 0)
    timestamp = datetime.combine(latest.trading_date, close_time, tzinfo=KST)
    provider = get_settings().market_data_provider
    return {
        "symbol": item.symbol,
        "market": item.market,
        "exchange": item.exchange,
        "last_price": latest.close,
        "previous_close": previous_close,
        "change": change,
        "change_pct": change_pct,
        "timestamp": timestamp,
        "market_status": "CLOSED" if latest.is_final else "OPEN",
        "data_status": "DEVELOPMENT" if provider == "mock" else "DELAYED",
        "current_candle": {
            "date": latest.trading_date,
            "open": latest.open,
            "high": latest.high,
            "low": latest.low,
            "close": latest.close,
            "volume": latest.volume,
            "is_final": latest.is_final,
        },
    }


@router.get("/stocks/{market}/{symbol}/quote")
def stock_quote(market: str, symbol: str, db: Session = Depends(get_db)) -> dict[str, object]:
    return _quote_payload(db, _instrument(db, market, symbol))


@router.get("/stocks/{market}/{symbol}/signals")
def stock_signals(market: str, symbol: str, db: Session = Depends(get_db)) -> dict[str, object]:
    item = _instrument(db, market, symbol)
    rows = db.scalars(
        select(TechnicalSignal)
        .where(TechnicalSignal.instrument_id == item.id)
        .order_by(TechnicalSignal.signal_date.desc())
        .limit(200)
    ).all()
    return {
        "market": item.market,
        "symbol": item.symbol,
        "items": [
            {
                "date": row.signal_date,
                "type": row.signal_type,
                "label": (
                    f"{row.short_window}→{row.long_window}"
                    if row.short_window and row.long_window
                    else row.signal_type
                ),
                "direction": row.direction,
                "distance_pct": row.distance_pct,
                "volume_ratio": row.volume_ratio,
                "is_confirmed": row.is_confirmed,
            }
            for row in rows
        ],
        "generated_at": datetime.now(KST),
    }
