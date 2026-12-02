from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.infrastructure.database.models import Instrument, TechnicalSignal
from app.infrastructure.database.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, object]:
    settings = get_settings()
    count_rows = db.execute(
        select(Instrument.market, func.count()).group_by(Instrument.market)
    ).all()
    counts: dict[str, int] = {market: count for market, count in count_rows}
    cross_count = (
        db.scalar(
            select(func.count())
            .select_from(TechnicalSignal)
            .where(TechnicalSignal.signal_type == "ma_cross", TechnicalSignal.direction == "up")
        )
        or 0
    )
    return {
        "status": "ok",
        "app_env": settings.app_env,
        "provider": (
            "operational_market_bridge"
            if settings.operational_api_url
            else settings.market_data_provider
        ),
        "instruments": {"KR": counts.get("KR", 0), "US": counts.get("US", 0)},
        "ma_cross_count": cross_count,
        "order_api_enabled": False,
    }
