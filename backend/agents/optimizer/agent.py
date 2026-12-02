from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import product

from shared.backtest import BacktestEngine, BacktestResult
from shared.schemas import MarketBar, StrategyDefinition


@dataclass(frozen=True, slots=True)
class OptimizationCandidate:
    strategy: StrategyDefinition
    parent_hash: str
    parameters: dict[str, float | int]
    result: BacktestResult
    score: float


class OptimizerAgent:
    name = "OPTIMIZER_AGENT"

    def __init__(self, engine: BacktestEngine | None = None):
        self.engine = engine or BacktestEngine()

    def optimize(
        self,
        bars_by_symbol: Mapping[str, Iterable[MarketBar]],
        base: StrategyDefinition,
        *,
        stop_losses: tuple[float, ...] = (0.03, 0.05, 0.08),
        take_profits: tuple[float, ...] = (0.06, 0.10, 0.15),
        holding_periods: tuple[int, ...] = (10, 20),
        position_weights: tuple[float, ...] | None = None,
        ai_thresholds: tuple[float | None, ...] | None = None,
    ) -> tuple[OptimizationCandidate, ...]:
        results: list[OptimizationCandidate] = []
        weights = position_weights or (base.position_weight,)
        thresholds = ai_thresholds or (base.ai_probability_threshold,)
        for stop, take, holding, weight, threshold in product(
            stop_losses, take_profits, holding_periods, weights, thresholds
        ):
            candidate = base.model_copy(
                update={
                    "stop_loss_pct": stop,
                    "take_profit_pct": take,
                    "max_holding_days": holding,
                    "position_weight": weight,
                    "ai_probability_threshold": threshold,
                }
            )
            result = self.engine.run(bars_by_symbol, candidate)
            metrics = result.metrics
            trade_penalty = min(1.0, metrics.trade_count / 20)
            anomaly_penalty = 0.0 if result.anomaly_reasons else 1.0
            score = (
                metrics.total_return * 0.35
                + max(-1.0, metrics.mdd) * 0.25
                + min(metrics.profit_factor, 3.0) / 3 * 0.20
                + metrics.win_rate * 0.20
            ) * trade_penalty * anomaly_penalty
            results.append(
                OptimizationCandidate(
                    candidate,
                    base.definition_hash,
                    {
                        "stop_loss_pct": stop,
                        "take_profit_pct": take,
                        "max_holding_days": holding,
                        "position_weight": weight,
                        "ai_probability_threshold": threshold or 0.0,
                    },
                    result,
                    score,
                )
            )
        return tuple(sorted(results, key=lambda item: item.score, reverse=True))
