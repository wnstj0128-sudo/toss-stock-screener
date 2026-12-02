from __future__ import annotations

from app.analysis.condition_engine import build_registry
from app.domain.schemas.screener import ConditionDefinition, ConditionGroup
from shared.schemas import SignalAction, StrategyDefinition


class StrategyEvaluator:
    evaluator_version = "common-strategy-v4.0"

    def __init__(self) -> None:
        self.registry = build_registry()

    def matches(self, snapshot: dict[str, object], strategy: StrategyDefinition) -> bool:
        root = ConditionGroup(
            logic=strategy.logic,
            conditions=[ConditionDefinition.model_validate(item) for item in strategy.conditions],
            groups=[ConditionGroup.model_validate(item) for item in strategy.groups],
        )
        return self.registry.evaluate_group(snapshot, root)

    def evaluate_entry(
        self,
        snapshot: dict[str, object],
        strategy: StrategyDefinition,
        *,
        ai_probability: float | None = None,
        model_status: str | None = None,
        has_position: bool = False,
    ) -> SignalAction:
        if has_position or not bool(snapshot.get("is_final", False)):
            return SignalAction.NO_ACTION
        if not self.matches(snapshot, strategy):
            return SignalAction.NO_ACTION
        if strategy.ai_probability_threshold is not None:
            if model_status != "PAPER_ACTIVE":
                return SignalAction.NO_ACTION
            if ai_probability is None or ai_probability < strategy.ai_probability_threshold:
                return SignalAction.NO_ACTION
        return SignalAction.BUY

    @staticmethod
    def evaluate_exit(
        *,
        entry_price: float,
        current_price: float,
        holding_days: int,
        holding_seconds: int = 0,
        highest_price: float | None = None,
        strategy: StrategyDefinition,
    ) -> tuple[SignalAction, str | None]:
        change = current_price / entry_price - 1
        if change <= -strategy.stop_loss_pct:
            return SignalAction.EXIT, "STOP_LOSS"
        if change >= strategy.take_profit_pct:
            return SignalAction.EXIT, "TAKE_PROFIT"
        if (
            strategy.trailing_stop_pct is not None
            and highest_price is not None
            and highest_price > entry_price
            and current_price <= highest_price * (1 - strategy.trailing_stop_pct)
        ):
            return SignalAction.EXIT, "TRAILING_STOP"
        if strategy.max_holding_seconds and holding_seconds >= strategy.max_holding_seconds:
            return SignalAction.EXIT, "TIME_EXIT"
        if (
            strategy.max_holding_minutes
            and holding_seconds >= strategy.max_holding_minutes * 60
        ):
            return SignalAction.EXIT, "TIME_EXIT"
        if holding_days >= strategy.max_holding_days:
            return SignalAction.EXIT, "TIME_EXIT"
        return SignalAction.HOLD, None
