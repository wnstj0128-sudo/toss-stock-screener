from __future__ import annotations

from typing import Any

from app.analysis.condition_engine.base import (
    ConditionStrategy,
    FieldComparisonStrategy,
    Snapshot,
    compare,
)


class VolumeStrategy(FieldComparisonStrategy):
    def __init__(self) -> None:
        super().__init__("volume")


class TradingValueStrategy(FieldComparisonStrategy):
    def __init__(self) -> None:
        super().__init__("trading_value")


class VolumeRatioStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        window = int(params.get("window", 20))
        return compare(
            snapshot.get(f"volume_ratio_{window}"),
            str(params.get("operator", ">=")),
            params.get("value", 1.5),
        )


class VolumeSurgeStrategy(ConditionStrategy):
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        return (snapshot.get("volume_ratio_20") or 0) >= float(params.get("value", 2.0))
