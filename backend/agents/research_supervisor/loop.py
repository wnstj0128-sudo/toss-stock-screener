from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from agents.backtest import BacktestAgent
from agents.research_supervisor.agent import PromotionDecision, ResearchSupervisor
from agents.walk_forward import WalkForwardAgent, WalkForwardResult
from shared.backtest import BacktestEngine, BacktestResult
from shared.execution import CostModel
from shared.schemas import BacktestPreset, MarketBar, StrategyDefinition


@dataclass(frozen=True, slots=True)
class ResearchLoopResult:
    period_results: dict[str, BacktestResult]
    walk_forward: WalkForwardResult
    cost_stress_returns: dict[float, float]
    decision: PromotionDecision
    early_stopped_at: str | None


class AutomatedResearchLoop:
    """Batch-only research loop; it is never triggered by an individual trade."""

    def __init__(self, supervisor: ResearchSupervisor | None = None):
        self.supervisor = supervisor or ResearchSupervisor()

    def run(
        self,
        bars_by_symbol: Mapping[str, Iterable[MarketBar]],
        strategy: StrategyDefinition,
        *,
        paper_score: float = 0.0,
    ) -> ResearchLoopResult:
        materialized = {key: list(value) for key, value in bars_by_symbol.items()}
        period_results: dict[str, BacktestResult] = {}
        early_stopped_at: str | None = None
        for preset in (
            BacktestPreset.FAST_1M,
            BacktestPreset.SHORT_3M,
            BacktestPreset.MEDIUM_6M,
            BacktestPreset.ROBUST_1Y,
        ):
            result = BacktestAgent().run(materialized, strategy, preset)
            period_results[preset.value] = result
            if result.anomaly_reasons:
                early_stopped_at = preset.value
                break
            if result.metrics.trade_count >= 5 and result.metrics.profit_factor < 0.5:
                early_stopped_at = preset.value
                break
        walk = WalkForwardAgent().run(materialized, strategy)
        cost_stress: dict[float, float] = {}
        for slippage in (0.001, 0.002, 0.003):
            stressed = BacktestEngine(costs=CostModel(slippage_rate=slippage)).run(
                materialized, strategy
            )
            cost_stress[slippage] = stressed.metrics.total_return
        decision = self.supervisor.decide(
            period_results,
            walk_forward_score=walk.score,
            cost_stress_returns=cost_stress,
            paper_score=paper_score,
        )
        return ResearchLoopResult(period_results, walk, cost_stress, decision, early_stopped_at)
