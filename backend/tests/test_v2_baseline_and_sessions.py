from datetime import UTC, datetime

from sqlalchemy import func, select

from app.infrastructure.database.models import AppSetting, DailyBar
from shared.baseline import BASELINE_KEY, ensure_history_baseline
from shared.market_hours import market_session


def test_history_baseline_is_one_calendar_month_and_never_slides(db_session) -> None:
    db_session.query(AppSetting).filter(AppSetting.key == BASELINE_KEY).delete()
    before = db_session.scalar(select(func.count()).select_from(DailyBar))
    first = ensure_history_baseline(db_session, datetime(2026, 3, 31, 9, tzinfo=UTC))
    first_value = dict(first.value_json)
    db_session.flush()
    second = ensure_history_baseline(db_session, datetime(2026, 4, 2, 9, tzinfo=UTC))
    after = db_session.scalar(select(func.count()).select_from(DailyBar))
    assert first_value["history_baseline_at"].startswith("2026-02-28")
    assert second.value_json == first_value
    assert before == after


def test_central_market_session_states() -> None:
    assert market_session("KR", datetime(2026, 8, 12, 8, 30, tzinfo=UTC)).status == "AFTER_MARKET"
    assert market_session("NXT", datetime(2026, 8, 11, 23, 5, tzinfo=UTC)).status == "OPENING"
    assert market_session("US", datetime(2026, 8, 12, 13, 31, tzinfo=UTC)).status == "OPENING"
