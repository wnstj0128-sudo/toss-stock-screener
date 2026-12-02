from __future__ import annotations

from dataclasses import dataclass

from agents.scanner.agent import ScanCandidate
from shared.schemas import SignalAction, StrategyDefinition
from shared.strategy_engine import StrategyEvaluator


@dataclass(frozen=True, slots=True)
class StrategySignal:
    symbol: str
    market: str
    action: SignalAction
    strategy_hash: str
    ai_probability: float | None
    market_regime: str
    feature_snapshot: dict[str, object]


class StrategyAgent:
    name = "STRATEGY_AGENT"

    def __init__(self, evaluator: StrategyEvaluator | None = None):
        self.evaluator = evaluator or StrategyEvaluator()

    def decide(
        self,
        candidate: ScanCandidate,
        strategy: StrategyDefinition,
        *,
        ai_probability: float | None = None,
        model_status: str | None = None,
        market_regime: str = "UNKNOWN",
        has_position: bool = False,
    ) -> StrategySignal:
        action = self.evaluator.evaluate_entry(
            candidate.snapshot,
            strategy,
            ai_probability=ai_probability,
            model_status=model_status,
            has_position=has_position,
        )
        return StrategySignal(
            symbol=candidate.symbol,
            market=candidate.market,
            action=action,
            strategy_hash=strategy.definition_hash,
            ai_probability=ai_probability,
            market_regime=market_regime,
            feature_snapshot=candidate.snapshot,
        )

