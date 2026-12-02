from __future__ import annotations

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.core.config import Settings
from app.infrastructure.database.session import SessionLocal
from shared.config import load_json_config
from shared.runtime import capabilities_for
from workers.collector import MarketCollectorWorker
from workers.decision import CandidateOutcomeWorker
from workers.morning import MorningPipelineWorker
from workers.paper import PaperTradingWorker
from workers.research.cache import IncrementalResearchCacheWorker
from workers.research.worker import ResearchWorker
from workers.review import DailyMarketReviewWorker
from workers.watchdog import RuntimeWatchdogWorker


def _paper_job(settings: Settings) -> None:
    with SessionLocal() as db:
        PaperTradingWorker(
            db, settings.runtime_profile.value, settings.operational_api_url,
            settings.pnl_stream_seconds,
        ).run_cycle(monitor_positions=False)


def _position_job(settings: Settings) -> None:
    with SessionLocal() as db:
        PaperTradingWorker(
            db, settings.runtime_profile.value, settings.operational_api_url,
            settings.pnl_stream_seconds,
        ).monitor_positions_only()


def _candidate_outcome_job(settings: Settings) -> None:
    with SessionLocal() as db:
        CandidateOutcomeWorker(
            db, settings.runtime_profile.value, settings.operational_api_url
        ).run_cycle()


def _watchdog_job(settings: Settings) -> None:
    with SessionLocal() as db:
        RuntimeWatchdogWorker(db, settings.runtime_profile.value).run_cycle()


def _collector_job(settings: Settings) -> None:
    with SessionLocal() as db:
        MarketCollectorWorker(
            db,
            settings.runtime_profile.value,
            settings.market_data_provider,
            settings.operational_api_url,
        ).run_cycle()


def _research_job(settings: Settings) -> None:
    with SessionLocal() as db:
        ResearchWorker(db, settings.runtime_profile.value).run_batch()


def _sync_job(settings: Settings) -> None:
    with SessionLocal() as db:
        IncrementalResearchCacheWorker(
            db,
            settings.runtime_profile.value,
            settings.cloud_api_url,
            settings.cloud_sync_token,
            settings.cloud_sync_timeout_seconds,
        ).run_cycle()


def _overnight_job(settings: Settings, market: str) -> None:
    with SessionLocal() as db:
        MorningPipelineWorker(db, settings.runtime_profile.value,
                              settings.market_data_provider,
                              settings.operational_api_url).run_overnight(market)


def _premarket_job(settings: Settings, market: str) -> None:
    with SessionLocal() as db:
        MorningPipelineWorker(db, settings.runtime_profile.value,
                              settings.market_data_provider,
                              settings.operational_api_url).run_premarket(market)


def _opening_job(settings: Settings, market: str) -> None:
    with SessionLocal() as db:
        MorningPipelineWorker(db, settings.runtime_profile.value,
                              settings.market_data_provider,
                              settings.operational_api_url).run_opening(market)


def _review_job(settings: Settings, market: str, timezone: str) -> None:
    with SessionLocal() as db:
        DailyMarketReviewWorker(db, settings.runtime_profile.value).run(market, timezone)


def _clock(value: str) -> dict[str, int]:
    hour, minute = value.split(":", 1)
    return {"hour": int(hour), "minute": int(minute)}


def create_runtime_scheduler(settings: Settings) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="Asia/Seoul")
    capabilities = capabilities_for(settings.runtime_profile)
    market_cycles = load_json_config("morning_pipeline")["market_cycles"]
    if capabilities.has("MARKET_COLLECTOR"):
        scheduler.add_job(
            _collector_job,
            "interval",
            seconds=max(60, settings.paper_worker_interval_seconds),
            args=[settings],
            id="market_collector",
            max_instances=1,
            coalesce=True,
        )
    if capabilities.has("PAPER_EXECUTION") and settings.enable_paper_worker:
        scheduler.add_job(
            _paper_job,
            "interval",
            seconds=max(30, min(60, settings.scanner_interval_seconds)),
            args=[settings],
            id="paper_trading",
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            _position_job,
            "interval",
            seconds=max(3, min(5, settings.position_monitor_interval_seconds)),
            args=[settings],
            id="position_monitor",
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            _candidate_outcome_job,
            "interval",
            seconds=max(5, min(15, settings.candidate_outcome_interval_seconds)),
            args=[settings],
            id="candidate_outcomes",
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            _watchdog_job,
            "interval",
            seconds=max(15, settings.watchdog_interval_seconds),
            args=[settings],
            id="runtime_watchdog",
            max_instances=1,
            coalesce=True,
        )
        for market, cycle in market_cycles.items():
            common = {
                "day_of_week": "mon-fri",
                "timezone": cycle["timezone"],
                "max_instances": 1,
                "coalesce": True,
                "misfire_grace_time": 3600,
            }
            scheduler.add_job(
                _review_job,
                "cron",
                **common,
                **_clock(cycle["review"]),
                args=[settings, market, cycle["timezone"]],
                id=f"daily_review_{market.lower()}",
            )
            scheduler.add_job(
                _overnight_job,
                "cron",
                **common,
                **_clock(cycle["candidate_scan"]),
                args=[settings, market],
                id=f"next_day_candidates_{market.lower()}",
            )
            scheduler.add_job(
                _premarket_job,
                "cron",
                **common,
                **_clock(cycle["premarket"]),
                args=[settings, market],
                id=f"premarket_filter_{market.lower()}",
            )
            scheduler.add_job(
                _opening_job,
                "cron",
                **common,
                **_clock(cycle["opening_check"]),
                args=[settings, market],
                id=f"opening_check_{market.lower()}",
            )
    if capabilities.has("RESEARCH_SUPERVISOR") and settings.enable_research_worker:
        scheduler.add_job(
            _research_job,
            "cron",
            hour=settings.research_schedule_hour,
            minute=10,
            args=[settings],
            id="batch_research",
            max_instances=1,
            coalesce=True,
        )
    if capabilities.has("CLOUD_SYNC"):
        scheduler.add_job(
            _sync_job,
            "interval",
            minutes=15,
            args=[settings],
            id="cloud_incremental_sync",
            max_instances=1,
            coalesce=True,
        )
    return scheduler
