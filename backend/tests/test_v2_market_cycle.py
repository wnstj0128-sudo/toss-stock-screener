from datetime import UTC, datetime

from app.core.config import Settings
from workers.morning import MorningPipelineWorker
from workers.review import DailyMarketReviewWorker
from workers.runtime import create_runtime_scheduler


def test_next_day_scan_is_market_specific_and_skips_weekend(db_session) -> None:
    result = MorningPipelineWorker(
        db_session, "STANDALONE_LOCAL", "mock"
    ).run_overnight("KR", datetime(2026, 8, 14, 9, 0, tzinfo=UTC))
    assert result.market == "KR"
    assert result.candidate_for.isoformat() == "2026-08-17"
    assert result.status == "READY"


def test_daily_review_is_idempotent(db_session) -> None:
    worker = DailyMarketReviewWorker(db_session, "STANDALONE_LOCAL")
    first = worker.run("US", "America/New_York", datetime(2030, 1, 3, 22, 0, tzinfo=UTC))
    second = worker.run("US", "America/New_York", datetime(2030, 1, 3, 22, 5, tzinfo=UTC))
    assert first == second
    assert first.status == "COMPLETED"


def test_scheduler_has_equal_kr_and_us_market_cycles() -> None:
    scheduler = create_runtime_scheduler(Settings())
    job_ids = {job.id for job in scheduler.get_jobs()}
    for suffix in ("kr", "us"):
        assert f"daily_review_{suffix}" in job_ids
        assert f"next_day_candidates_{suffix}" in job_ids
        assert f"premarket_filter_{suffix}" in job_ids
        assert f"opening_check_{suffix}" in job_ids


def test_timetable_api_reports_both_markets(client) -> None:
    response = client.get("/api/v1/lab/automation/timetable")
    assert response.status_code == 200
    payload = response.json()
    assert payload["paper_only"] is True
    assert {item["market"] for item in payload["markets"]} == {"KR", "US"}
