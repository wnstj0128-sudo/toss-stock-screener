from __future__ import annotations

from statistics import median
from typing import Any

from app.analysis.condition_engine.base import ConditionStrategy, Snapshot


def _bars(snapshot: Snapshot) -> list[dict[str, Any]]:
    return list(snapshot.get("bar_history", []))


def _indicators(snapshot: Snapshot) -> list[dict[str, Any]]:
    return list(snapshot.get("indicator_history", []))


class PullbackStrategy(ConditionStrategy):
    """Rising medium trend + controlled retracement near MA20/MA60."""

    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        bars = _bars(snapshot)
        history = _indicators(snapshot)
        if len(bars) < 21 or len(history) < 6:
            return False
        close = float(snapshot["current_price"])
        previous = history[-6]
        current = history[-1]
        windows = [int(value) for value in params.get("windows", [20, 60])]
        distance_pct = float(params.get("distance_pct", 3.0))
        trend = any(
            current.get(f"ma{window}") is not None
            and previous.get(f"ma{window}") is not None
            and current[f"ma{window}"] > previous[f"ma{window}"]
            for window in windows
        )
        near_support = any(
            current.get(f"ma{window}")
            and abs(close / current[f"ma{window}"] - 1) * 100 <= distance_pct
            for window in windows
        )
        recent_high = max(float(bar["high"]) for bar in bars[-21:-1])
        retracement = (recent_high - close) / recent_high * 100 if recent_high else 0
        min_drop = float(params.get("min_retracement_pct", 3.0))
        max_drop = float(params.get("max_retracement_pct", 15.0))
        volume_contracts = (snapshot.get("volume_ratio_20") or 99) <= float(
            params.get("max_volume_ratio", 0.9)
        )
        ma60 = current.get("ma60")
        support_intact = ma60 is None or close >= ma60 * float(params.get("support_floor", 0.97))
        return (
            trend
            and near_support
            and min_drop <= retracement <= max_drop
            and volume_contracts
            and support_intact
        )


class BoxBreakoutStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        bars = _bars(snapshot)
        period = int(params.get("period", 20))
        if len(bars) < period + 1:
            return False
        box = bars[-(period + 1) : -1]
        top = max(float(bar["high"]) for bar in box)
        bottom = min(float(bar["low"]) for bar in box)
        width_pct = (top - bottom) / bottom * 100 if bottom else 999
        current = bars[-1]
        confirmed = not bool(params.get("confirmed_only", True)) or bool(current["is_final"])
        return (
            width_pct <= float(params.get("max_width_pct", 18.0))
            and float(current["close"]) > top
            and (snapshot.get("volume_ratio_20") or 0) >= float(params.get("min_volume_ratio", 1.5))
            and confirmed
        )


class PeriodBreakoutStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        bars = _bars(snapshot)
        periods = params.get("periods", [int(params.get("period", 20))])
        confirmed_only = bool(params.get("confirmed_only", True))
        for raw_period in periods:
            period = int(raw_period)
            if len(bars) < period + 1:
                continue
            previous_high = max(float(bar["high"]) for bar in bars[-(period + 1) : -1])
            current = bars[-1]
            if float(current["close"]) > previous_high and (
                not confirmed_only or bool(current["is_final"])
            ):
                return True
        return False


class OversoldReboundStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        bars = _bars(snapshot)
        history = _indicators(snapshot)
        lookback = int(params.get("lookback", 5))
        threshold = float(params.get("threshold", 30))
        if len(bars) < 2 or len(history) < 2:
            return False
        recent = [row.get("rsi14") for row in history[-(lookback + 1) : -1]]
        previous_rsi = history[-2].get("rsi14")
        current_rsi = history[-1].get("rsi14")
        return bool(
            any(value is not None and value <= threshold for value in recent)
            and previous_rsi is not None
            and previous_rsi <= threshold
            and current_rsi is not None
            and current_rsi > threshold
            and bars[-1]["close"] > bars[-2]["close"]
            and not snapshot.get("is_halted", False)
        )


class MovingAverageAlignmentStartStrategy(ConditionStrategy):
    @staticmethod
    def _aligned(row: dict[str, Any]) -> bool:
        ma5 = row.get("ma5")
        ma20 = row.get("ma20")
        ma60 = row.get("ma60")
        if ma5 is None or ma20 is None or ma60 is None:
            return False
        return bool(float(ma5) > float(ma20) > float(ma60))

    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        history = _indicators(snapshot)
        lookback = int(params.get("lookback", 5))
        if len(history) < lookback + 1 or not self._aligned(history[-1]):
            return False
        return any(not self._aligned(row) for row in history[-(lookback + 1) : -1])


class VolatilitySqueezeBreakoutStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        history = _indicators(snapshot)
        if len(history) < 21:
            return False
        widths: list[float] = []
        for row in history[-21:-1]:
            middle = row.get("ma20")
            upper = row.get("bollinger_upper")
            lower = row.get("bollinger_lower")
            if middle and upper is not None and lower is not None:
                widths.append((upper - lower) / middle)
        current = history[-1]
        upper = current.get("bollinger_upper")
        if not widths or upper is None:
            return False
        squeeze_threshold = median(widths) * float(params.get("width_factor", 0.8))
        previous = history[-2]
        previous_middle = previous.get("ma20")
        previous_upper = previous.get("bollinger_upper")
        previous_lower = previous.get("bollinger_lower")
        previous_width = (
            (previous_upper - previous_lower) / previous_middle
            if previous_middle and previous_upper is not None and previous_lower is not None
            else 999
        )
        return bool(
            previous_width <= squeeze_threshold
            and snapshot.get("current_price", 0) > upper
            and (snapshot.get("volume_ratio_20") or 0) >= float(params.get("min_volume_ratio", 1.3))
        )


class LongBottomBreakoutStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        bars = _bars(snapshot)
        history = _indicators(snapshot)
        if len(bars) < 120 or len(history) < 2:
            return False
        previous_ma = history[-2].get("ma120")
        current_ma = history[-1].get("ma120")
        if previous_ma is None or current_ma is None:
            return False
        was_near_bottom = bars[-2]["close"] <= min(bar["low"] for bar in bars[-120:]) * 1.2
        return bool(
            was_near_bottom and bars[-2]["close"] <= previous_ma and bars[-1]["close"] > current_ma
        )


class VolumePullbackStrategy(PullbackStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        merged = {
            "distance_pct": 4.0,
            "min_retracement_pct": 2.0,
            "max_retracement_pct": 12.0,
            "max_volume_ratio": 0.7,
            **params,
        }
        return super().evaluate(snapshot, merged)


class GapHoldStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        bars = _bars(snapshot)
        if len(bars) < 2 or not bars[-2]["close"]:
            return False
        current = bars[-1]
        gap_pct = (current["open"] / bars[-2]["close"] - 1) * 100
        return bool(
            gap_pct >= float(params.get("min_gap_pct", 2.0))
            and current["close"] >= current["open"] * float(params.get("min_hold_ratio", 0.99))
        )
