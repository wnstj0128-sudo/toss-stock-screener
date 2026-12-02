from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

from shared.runtime import RuntimeProfile, parse_runtime_profile

BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(BACKEND_DIR.parent / ".env", override=False)


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    app_env: str = os.getenv("APP_ENV", "local")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/stock_screener.db")
    api_host: str = os.getenv("API_HOST", "127.0.0.1")
    api_port: int = int(os.getenv("API_PORT", "8000"))
    runtime_profile: RuntimeProfile = parse_runtime_profile(
        os.getenv("RUNTIME_PROFILE", RuntimeProfile.STANDALONE_LOCAL.value)
    )
    # Kept for backward-compatible diagnostics only. It can never enable live orders.
    enable_order_api: bool = False
    enable_paper_worker: bool = _bool("ENABLE_PAPER_WORKER", True)
    enable_research_worker: bool = _bool("ENABLE_RESEARCH_WORKER", True)
    paper_worker_interval_seconds: int = int(os.getenv("PAPER_WORKER_INTERVAL_SECONDS", "60"))
    # Candidate evaluation is intentionally slower than position/PnL monitoring.
    scanner_interval_seconds: int = int(os.getenv("SCANNER_INTERVAL_SECONDS", "60"))
    position_monitor_interval_seconds: int = int(
        os.getenv("POSITION_MONITOR_INTERVAL_SECONDS", "3")
    )
    candidate_outcome_interval_seconds: int = int(
        os.getenv("CANDIDATE_OUTCOME_INTERVAL_SECONDS", "10")
    )
    pnl_stream_seconds: int = int(os.getenv("PNL_STREAM_SECONDS", "10"))
    watchdog_interval_seconds: int = int(os.getenv("WATCHDOG_INTERVAL_SECONDS", "30"))
    research_schedule_hour: int = int(os.getenv("RESEARCH_SCHEDULE_HOUR", "18"))
    max_quote_age_seconds: int = int(os.getenv("MAX_QUOTE_AGE_SECONDS", "60"))
    cloud_api_url: str = os.getenv("CLOUD_API_URL", "")
    cloud_sync_token: str = os.getenv("CLOUD_SYNC_TOKEN", "")
    lab_admin_token: str = os.getenv("LAB_ADMIN_TOKEN", "")
    operational_api_url: str = os.getenv("OPERATIONAL_API_URL", "")
    operational_database_path: str = os.getenv("OPERATIONAL_DATABASE_PATH", "")
    cloud_sync_timeout_seconds: int = int(os.getenv("CLOUD_SYNC_TIMEOUT_SECONDS", "15"))
    auto_start_workers: bool = _bool("AUTO_START_WORKERS", False)
    market_data_provider: str = os.getenv("MARKET_DATA_PROVIDER", "mock").lower()
    toss_api_base_url: str = os.getenv("TOSS_API_BASE_URL", "")
    toss_client_id: str = os.getenv("TOSSINVEST_CLIENT_ID", "")
    toss_client_secret: str = os.getenv("TOSSINVEST_CLIENT_SECRET", "")
    reset_at: str = os.getenv("RESET_AT", "")

    @property
    def parsed_reset_at(self) -> datetime | None:
        return datetime.fromisoformat(self.reset_at.replace("Z", "+00:00")) if self.reset_at else None

    @property
    def toss_credentials_configured(self) -> bool:
        return bool(self.toss_client_id and self.toss_client_secret)

    @property
    def live_trading_enabled(self) -> bool:
        return False


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.market_data_provider not in {"mock", "toss"}:
        raise ValueError("MARKET_DATA_PROVIDER는 mock 또는 toss여야 합니다")
    return settings
