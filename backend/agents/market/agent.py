from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import pstdev


@dataclass(frozen=True, slots=True)
class MarketAssessment:
    market_regime: str
    volatility_regime: str
    market_score: float


class MarketAgent:
    name = "MARKET_AGENT"

    def analyze(self, benchmark_closes: Sequence[float]) -> MarketAssessment:
        if len(benchmark_closes) < 20:
            return MarketAssessment("UNKNOWN", "UNKNOWN", 0.0)
        recent = list(benchmark_closes[-20:])
        returns = [recent[index] / recent[index - 1] - 1 for index in range(1, len(recent))]
        trend = recent[-1] / recent[0] - 1
        volatility = pstdev(returns) if len(returns) > 1 else 0.0
        regime = "BULL" if trend > 0.03 else "BEAR" if trend < -0.03 else "SIDEWAYS"
        volatility_regime = "HIGH" if volatility > 0.025 else "LOW" if volatility < 0.01 else "NORMAL"
        score = max(-100.0, min(100.0, trend * 1000 - volatility * 200))
        return MarketAssessment(regime, volatility_regime, round(score, 4))

