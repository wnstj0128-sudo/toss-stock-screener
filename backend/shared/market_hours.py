from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, time
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "market_sessions.json"


@dataclass(frozen=True, slots=True)
class MarketSession:
    market: str
    status: str
    local_time: datetime
    is_trading_day: bool


def _clock(value: str) -> time:
    return time.fromisoformat(value)


@lru_cache
def market_session_config() -> dict[str, dict[str, str]]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def market_session(market: str, now: datetime | None = None) -> MarketSession:
    config = market_session_config().get(market)
    if config is None:
        raise ValueError(f"UNSUPPORTED_MARKET:{market}")
    zone = ZoneInfo(config["timezone"])
    if now is None:
        local = datetime.now(zone)
    elif now.tzinfo is None:
        local = now.replace(tzinfo=zone)
    else:
        local = now.astimezone(zone)
    trading_day = local.weekday() < 5
    current = local.time().replace(tzinfo=None)
    if not trading_day or current < _clock(config["premarket_start"]) or current >= _clock(config["after_market_end"]):
        status = "CLOSED"
    elif current < _clock(config["opening_start"]):
        status = "PREMARKET"
    elif current < _clock(config["opening_end"]):
        status = "OPENING"
    elif current < _clock(config["regular_end"]):
        status = "REGULAR"
    else:
        status = "AFTER_MARKET"
    return MarketSession(market, status, local, trading_day)


def allows_regular_orders(session: MarketSession) -> bool:
    return session.status in {"OPENING", "REGULAR"}


def minutes_until_regular_close(session: MarketSession) -> float:
    config = market_session_config()[session.market]
    close = datetime.combine(
        session.local_time.date(), _clock(config["regular_end"]), tzinfo=session.local_time.tzinfo
    )
    return (close - session.local_time).total_seconds() / 60
