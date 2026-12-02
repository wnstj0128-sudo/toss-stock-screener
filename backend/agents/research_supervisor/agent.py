from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from statistics import pstdev

from shared.backtest import BacktestResult
from shared.config import load_json_config


@dataclass(frozen=True, slots=True)
class PromotionDecision:
    status: str
    score: float
    passed: bool
    reasons: tuple[str, ...]
    components: dict[str, float]


class ResearchSupervisor:
    name = "RESEARCH_SUPERVISOR"

    def __init__(
        self,
        weights: Mapping[str, float] | None = None,
        *,
        min_trades: int = 10,
        max_mdd: float = 0.25,
        min_profit_factor: float = 1.05,
    ) -> None:
        config = load_json_config("research")
        self.weights = dict(weights or config["score_weights"])
        self.min_trades = min_trades if min_trades != 10 else int(config["min_trades"])
        self.max_mdd = max_mdd if max_mdd != 0.25 else float(config["max_mdd"])
        self.min_profit_factor = (
            min_profit_factor
            if min_profit_factor != 1.05
            else float(config["min_profit_factor"])
        )

    def decide(
        self,
        period_results: Mapping[str, BacktestResult],
        *,
        walk_forward_score: float,
        cost_stress_returns: Mapping[float, float],
        paper_score: float = 0.0,
    ) -> PromotionDecision:
        reasons: list[str] = []
        if not period_results:
            reasons.append("NO_BACKTEST")
        if any(result.anomaly_reasons for result in period_results.values()):
            reasons.append("BACKTEST_REQUIRES_AUDIT")
        robust = period_results.get("1Y") or period_results.get("6M") or next(
            iter(period_results.values()), None
        )
        if robust:
            if robust.metrics.trade_count < self.min_trades:
                reasons.append("INSUFFICIENT_TRADES")
            if robust.metrics.mdd < -self.max_mdd:
                reasons.append("MDD_GATE_FAILED")
            if robust.metrics.profit_factor < self.min_profit_factor:
                reasons.append("PROFIT_FACTOR_GATE_FAILED")
        if walk_forward_score <= 0:
            reasons.append("WALK_FORWARD_FAILED")
        if cost_stress_returns and min(cost_stress_returns.values()) <= 0:
            reasons.append("COST_STRESS_FAILED")
        components = {
            key: max(-1.0, min(1.0, result.metrics.total_return))
            for key, result in period_results.items()
        }
        components["WALK"] = walk_forward_score
        components["PAPER"] = paper_score
        weighted = sum(components.get(key, 0.0) * weight for key, weight in self.weights.items())
        returns = [result.metrics.total_return for result in period_results.values()]
        stability_penalty = min(0.5, pstdev(returns)) if len(returns) > 1 else 0.25
        trades = robust.metrics.trade_count if robust else 0
        trade_factor = min(1.0, trades / max(self.min_trades, 1))
        score = (weighted - stability_penalty) * trade_factor
        passed = not reasons and score > 0
        return PromotionDecision(
            "PAPER_CANDIDATE" if passed else "REJECTED",
            score,
            passed,
            tuple(reasons),
            components,
        )
