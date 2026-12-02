from __future__ import annotations

from typing import Any

from app.analysis.condition_engine.base import ConditionStrategy, Snapshot


class MovingAverageCrossStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        short_window = int(params.get("short_window", 5))
        raw_long = params.get("long_windows", params.get("long_window", 20))
        long_windows = (
            {int(value) for value in raw_long} if isinstance(raw_long, list) else {int(raw_long)}
        )
        direction = str(params.get("direction", "up"))
        confirmed_only = bool(params.get("confirmed_only", True))
        return any(
            signal["short_window"] == short_window
            and signal["long_window"] in long_windows
            and signal["direction"] == direction
            and (not confirmed_only or signal["is_confirmed"])
            for signal in snapshot.get("signals", [])
        )


class CloseVsMovingAverageStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        window = int(params.get("window", 20))
        side = str(params.get("side", "above"))
        ma_value = snapshot.get(f"ma{window}")
        close = snapshot.get("current_price")
        if ma_value is None or close is None:
            return False
        return bool(close > ma_value if side == "above" else close < ma_value)


class MovingAverageAlignmentStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        raw_values = [snapshot.get(f"ma{window}") for window in (5, 20, 60, 120)]
        if any(value is None for value in raw_values):
            return False
        values = [float(value) for value in raw_values if value is not None]
        return values == sorted(values, reverse=params.get("direction", "bullish") == "bullish")
