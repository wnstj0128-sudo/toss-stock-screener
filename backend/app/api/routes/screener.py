from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.domain.schemas.screener import (
    ConditionDefinition,
    ScreenerPreset,
    ScreenerRequest,
    ScreenerResult,
    SortDefinition,
)
from app.domain.screener_presets import list_presets
from app.domain.services import ScreenerService
from app.infrastructure.database.session import get_db

router = APIRouter(prefix="/screener", tags=["screener"])


@router.get("/presets", response_model=list[ScreenerPreset])
def presets() -> list[ScreenerPreset]:
    return list_presets()


@router.get("/ma-cross", response_model=ScreenerResult)
def ma_cross(
    market: str | None = None,
    short_window: int = Query(5, ge=2, le=60),
    long_windows: str = "20,60,120",
    direction: str = Query("up", pattern="^(up|down)$"),
    confirmed_only: bool = True,
    min_volume_ratio: float | None = Query(None, ge=0),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    sort: str = "volume_ratio_20",
    db: Session = Depends(get_db),
) -> ScreenerResult:
    windows = [int(value.strip()) for value in long_windows.split(",") if value.strip()]
    conditions = [
        ConditionDefinition(
            type="ma_cross",
            params={
                "short_window": short_window,
                "long_windows": windows,
                "direction": direction,
                "confirmed_only": confirmed_only,
            },
        )
    ]
    if min_volume_ratio is not None:
        conditions.append(
            ConditionDefinition(
                type="volume_ratio",
                params={"window": 20, "operator": ">=", "value": min_volume_ratio},
            )
        )
    request = ScreenerRequest(
        markets=[market.upper()] if market else ["KR", "US"],
        conditions=conditions,
        sort=SortDefinition(field=sort, direction="desc"),
        page=page,
        page_size=page_size,
    )
    return ScreenerService(db).run(request)


@router.post("/run", response_model=ScreenerResult)
def run_screener(request: ScreenerRequest, db: Session = Depends(get_db)) -> ScreenerResult:
    return ScreenerService(db).run(request)
