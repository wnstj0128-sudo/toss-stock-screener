from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.infrastructure.database.models import DailyBar, Instrument
from app.infrastructure.database.session import get_db

router = APIRouter(tags=["instruments"])
KST = ZoneInfo("Asia/Seoul")


@router.get("/instruments")
def list_instruments(
    market: str | None = None,
    exchange: str | None = None,
    query: str | None = None,
    instrument_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    filters = []
    if market:
        filters.append(Instrument.market == market.upper())
    if exchange:
        filters.append(Instrument.exchange == exchange.upper())
    if instrument_type:
        filters.append(Instrument.instrument_type == instrument_type.upper())
    if query:
        filters.append(or_(Instrument.name.contains(query), Instrument.symbol.contains(query)))
    statement = select(Instrument).where(*filters)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(Instrument.market, Instrument.symbol)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [
            {column.name: getattr(row, column.name) for column in Instrument.__table__.columns}
            for row in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "has_next": page * page_size < total,
    }


@router.get("/instruments/discovery")
def market_discovery(
    market: str = Query("KR", pattern="^(KR|US)$"),
    limit: int = Query(6, ge=1, le=20),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Return objective market-attention data without inventing user popularity.

    The service does not collect user view/search telemetry. Attention ranking is
    therefore based on the latest actual trading value available in the local
    market database, and the methodology is included in the response.
    """
    instruments = list(
        db.scalars(
            select(Instrument).where(
                Instrument.market == market,
                Instrument.is_active.is_(True),
            )
        ).all()
    )
    snapshots: list[dict[str, object]] = []
    for instrument in instruments:
        bars = list(
            db.scalars(
                select(DailyBar)
                .where(DailyBar.instrument_id == instrument.id)
                .order_by(DailyBar.trading_date.desc())
                .limit(2)
            ).all()
        )
        if not bars:
            continue
        latest = bars[0]
        previous_close = bars[1].close if len(bars) > 1 else latest.close
        change_pct = (
            (latest.close - previous_close) / previous_close * 100
            if previous_close
            else 0.0
        )
        snapshots.append(
            {
                "market": instrument.market,
                "exchange": instrument.exchange,
                "symbol": instrument.symbol,
                "name": instrument.name,
                "currency": instrument.currency,
                "sector": instrument.sector,
                "theme": instrument.theme,
                "last_price": latest.close,
                "change_pct": change_pct,
                "volume": latest.volume,
                "trading_value": latest.trading_value,
                "data_date": latest.trading_date,
                "is_final": latest.is_final,
            }
        )

    ranked = sorted(
        snapshots,
        key=lambda item: float(item["trading_value"]),
        reverse=True,
    )
    theme_groups: dict[str, list[dict[str, object]]] = {}
    for item in snapshots:
        theme = item.get("theme")
        if isinstance(theme, str) and theme.strip():
            theme_groups.setdefault(theme.strip(), []).append(item)
    themes = []
    for name, items in theme_groups.items():
        themes.append(
            {
                "name": name,
                "instrument_count": len(items),
                "total_trading_value": sum(
                    float(item["trading_value"]) for item in items
                ),
                "average_change_pct": sum(
                    float(item["change_pct"]) for item in items
                )
                / len(items),
            }
        )
    themes.sort(key=lambda item: item["total_trading_value"], reverse=True)
    provider = get_settings().market_data_provider
    return {
        "market": market,
        "themes": themes[:4],
        "attention_items": ranked[:limit],
        "attention_basis": "LATEST_TRADING_VALUE",
        "methodology": "최근 거래일 거래대금 기준 · 사용자 조회 수 아님",
        "data_status": "DEVELOPMENT" if provider == "mock" else "DELAYED",
        "generated_at": datetime.now(KST),
    }
