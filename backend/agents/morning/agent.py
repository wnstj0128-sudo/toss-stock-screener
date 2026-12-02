from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class MorningDecision:
    status: str
    action: str
    entry_trigger: str | None
    score: float | None
    reason: str
    opening_features: dict[str, Any]


class MorningTradingAgent:
    name = "MORNING_TRADING_AGENT"

    def decide(self, *, overnight_score: float, liquidity_score: float,
               premarket_status: str, premarket_features: dict[str, Any] | None,
               intraday_bars: list[dict[str, Any]] | None,
               minimum_score: float = 0.62) -> MorningDecision:
        # No unconditional market-open entry. A real, completed opening range is mandatory.
        if not intraday_bars or len(intraday_bars) < 2:
            return MorningDecision("DATA_UNAVAILABLE", "NO_ACTION", None, None,
                                   "OPENING_RANGE_DATA_UNAVAILABLE", {})
        prices = [float(item["close"]) for item in intraday_bars]
        highs = [float(item["high"]) for item in intraday_bars[:-1]]
        volumes = [float(item.get("volume", 0)) for item in intraday_bars]
        opening_high = max(highs)
        breakout = prices[-1] > opening_high
        volume_confirmed = volumes[-1] >= (sum(volumes[:-1]) / max(1, len(volumes) - 1))
        premarket_bonus = 0.0
        if premarket_status == "OK":
            premarket_bonus = max(-0.1, min(0.1, float(
                (premarket_features or {}).get("premarket_trajectory_pct", 0.0) * 2
            )))
        score = 0.65 * overnight_score + 0.2 * liquidity_score + premarket_bonus
        features = {"opening_range_high": opening_high, "last_price": prices[-1],
                    "breakout": breakout, "volume_confirmed": volume_confirmed}
        if breakout and volume_confirmed and score >= minimum_score:
            return MorningDecision("SIGNAL_READY", "BUY", "OPENING_RANGE_BREAKOUT",
                                   score, "OPENING_TRIGGER_CONFIRMED", features)
        return MorningDecision("NO_SIGNAL", "NO_ACTION", None, score,
                               "OPENING_TRIGGER_NOT_CONFIRMED", features)
