from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from shared.schemas import StrategyDefinition
from shared.strategy_engine import StrategyEvaluator


@dataclass(frozen=True, slots=True)
class ScanCandidate:
    symbol: str
    market: str
    matched_conditions: tuple[str, ...]
    scanner_score: float
    snapshot: dict[str, object]


class ScannerAgent:
    name = "SCANNER_AGENT"

    def __init__(self, evaluator: StrategyEvaluator | None = None):
        self.evaluator = evaluator or StrategyEvaluator()

    def scan(
        self, snapshots: Iterable[dict[str, object]], strategy: StrategyDefinition
    ) -> list[ScanCandidate]:
        candidates: list[ScanCandidate] = []
        for snapshot in snapshots:
            if not self.evaluator.matches(snapshot, strategy):
                continue
            conditions = tuple(str(item.get("type", "unknown")) for item in strategy.conditions)
            completeness = sum(value is not None for value in snapshot.values()) / max(len(snapshot), 1)
            candidates.append(
                ScanCandidate(
                    symbol=str(snapshot["symbol"]),
                    market=str(snapshot["market"]),
                    matched_conditions=conditions,
                    scanner_score=round(completeness * 100, 4),
                    snapshot=snapshot,
                )
            )
        return candidates

