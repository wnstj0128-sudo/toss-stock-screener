from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.domain.schemas.saved_screener import (
    SavedScreenerCreate,
    SavedScreenerRead,
    SavedScreenerUpdate,
)
from app.domain.schemas.screener import ScreenerRequest, ScreenerResult
from app.domain.services import ScreenerService
from app.infrastructure.database.models import (
    SavedScreener,
    ScreenerRun,
    ScreenerRunItem,
    utc_now,
)
from app.infrastructure.database.session import get_db

router = APIRouter(prefix="/saved-screeners", tags=["saved-screeners"])


def _get(db: Session, item_id: int) -> SavedScreener:
    item = db.get(SavedScreener, item_id)
    if not item:
        raise AppError("INSTRUMENT_NOT_FOUND", "저장된 조건검색을 찾을 수 없습니다", 404)
    return item


@router.get("", response_model=list[SavedScreenerRead])
def list_saved(db: Session = Depends(get_db)) -> list[SavedScreener]:
    return list(
        db.scalars(
            select(SavedScreener).order_by(
                SavedScreener.is_favorite.desc(), SavedScreener.updated_at.desc()
            )
        ).all()
    )


@router.post("", response_model=SavedScreenerRead, status_code=status.HTTP_201_CREATED)
def create_saved(payload: SavedScreenerCreate, db: Session = Depends(get_db)) -> SavedScreener:
    item = SavedScreener(**payload.model_dump(), is_template=False)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/{item_id}", response_model=SavedScreenerRead)
def get_saved(item_id: int, db: Session = Depends(get_db)) -> SavedScreener:
    return _get(db, item_id)


@router.put("/{item_id}", response_model=SavedScreenerRead)
def update_saved(
    item_id: int, payload: SavedScreenerUpdate, db: Session = Depends(get_db)
) -> SavedScreener:
    item = _get(db, item_id)
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    item.updated_at = utc_now()
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved(item_id: int, db: Session = Depends(get_db)) -> Response:
    item = _get(db, item_id)
    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{item_id}/clone", response_model=SavedScreenerRead, status_code=status.HTTP_201_CREATED
)
def clone_saved(item_id: int, db: Session = Depends(get_db)) -> SavedScreener:
    source = _get(db, item_id)
    clone = SavedScreener(
        name=f"{source.name} 복사본",
        description=source.description,
        market=source.market,
        condition_json=source.condition_json,
        sort_json=source.sort_json,
        is_favorite=False,
        is_template=False,
    )
    db.add(clone)
    db.commit()
    db.refresh(clone)
    return clone


@router.post("/{item_id}/run", response_model=ScreenerResult)
def run_saved(item_id: int, db: Session = Depends(get_db)) -> ScreenerResult:
    item = _get(db, item_id)
    request = ScreenerRequest.model_validate(item.condition_json)
    result = ScreenerService(db).run(request)
    run = ScreenerRun(
        saved_screener_id=item.id,
        request_json=request.model_dump(mode="json"),
        result_count=result.total_unique_instruments,
    )
    db.add(run)
    db.flush()
    for rank, result_item in enumerate(result.items, 1):
        db.add(
            ScreenerRunItem(
                run_id=run.id,
                instrument_id=result_item.instrument_id,
                rank=rank,
                snapshot_json=result_item.model_dump(mode="json"),
            )
        )
    item.last_run_at = utc_now()
    item.result_count = result.total_unique_instruments
    db.commit()
    return result


@router.get("/{item_id}/runs/latest")
def latest_run(item_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    _get(db, item_id)
    run = db.scalar(
        select(ScreenerRun)
        .where(ScreenerRun.saved_screener_id == item_id)
        .order_by(ScreenerRun.executed_at.desc())
    )
    if run is None:
        return {"run": None, "items": []}
    items = db.scalars(
        select(ScreenerRunItem)
        .where(ScreenerRunItem.run_id == run.id)
        .order_by(ScreenerRunItem.rank)
    ).all()
    return {
        "run": {
            "id": run.id,
            "executed_at": run.executed_at,
            "result_count": run.result_count,
        },
        "items": [item.snapshot_json for item in items],
    }
