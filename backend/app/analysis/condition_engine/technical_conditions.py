from __future__ import annotations

from typing import Any

from app.analysis.condition_engine.base import ConditionStrategy, Snapshot


class RsiRangeStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        value = snapshot.get("rsi14")
        return value is not None and float(params.get("min", 0)) <= value <= float(
            params.get("max", 100)
        )
