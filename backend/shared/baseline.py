from __future__ import annotations

import calendar
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.infrastructure.database.models import AppSetting

BASELINE_KEY = "v2_history_baseline"


def subtract_one_calendar_month(value: datetime) -> datetime:
    month = value.month - 1
    year = value.year
    if month == 0:
        year -= 1
        month = 12
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def ensure_history_baseline(db: Session, reset_at: datetime | None = None) -> AppSetting:
    """Create the V2 history boundary exactly once; later starts never slide it."""
    existing = db.get(AppSetting, BASELINE_KEY)
    if existing is not None:
        return existing
    boundary = reset_at or datetime.now(UTC)
    if boundary.tzinfo is None:
        boundary = boundary.replace(tzinfo=UTC)
    baseline_at = subtract_one_calendar_month(boundary)
    record = AppSetting(
        key=BASELINE_KEY,
        value_json={
            "reset_at": boundary.isoformat(),
            "history_baseline_at": baseline_at.isoformat(),
            "policy": "ONE_CALENDAR_MONTH_FIXED",
        },
    )
    db.add(record)
    db.flush()
    return record
