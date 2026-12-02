from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.routes import instruments, saved_screeners, screener, stocks
from app.infrastructure.database.session import get_db

router = APIRouter(prefix="/mobile", tags=["mobile-compatibility"])
router.include_router(screener.router)
router.include_router(saved_screeners.router)
router.include_router(stocks.router)


@router.get("/market/discovery")
def mobile_market_discovery(
    market: str = Query("KR", pattern="^(KR|US)$"),
    limit: int = Query(6, ge=1, le=20),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return instruments.market_discovery(market=market, limit=limit, db=db)
