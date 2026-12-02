from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class HorizonScore:
    category: str
    score: float
    components: dict[str, float]


def score_by_category(category: str, metrics: dict[str, Any]) -> HorizonScore:
    category = category.upper()
    if category == "SCALPING":
        components = {
            "expectancy": float(metrics.get("expectancy", 0.0)),
            "fill_quality": float(metrics.get("fill_quality", 0.0)),
            "cost_resilience": float(metrics.get("cost_resilience", 0.0)),
            "max_intraday_drawdown": -abs(float(metrics.get("max_intraday_drawdown", 0.0))),
        }
        score = (components["expectancy"] * 0.4 + components["fill_quality"] * 0.2
                 + components["cost_resilience"] * 0.3
                 + components["max_intraday_drawdown"] * 0.1)
    elif category == "INTRADAY":
        components = {
            "expectancy": float(metrics.get("expectancy", 0.0)),
            "profit_factor": min(float(metrics.get("profit_factor", 0.0)), 3.0) / 3,
            "mdd": -abs(float(metrics.get("mdd", 0.0))),
            "session_stability": float(metrics.get("session_stability", 0.0)),
        }
        score = (components["expectancy"] * 0.35 + components["profit_factor"] * 0.25
                 + components["mdd"] * 0.2 + components["session_stability"] * 0.2)
    else:
        components = {
            "total_return": float(metrics.get("total_return", 0.0)),
            "profit_factor": min(float(metrics.get("profit_factor", 0.0)), 3.0) / 3,
            "mdd": -abs(float(metrics.get("mdd", 0.0))),
            "walk_forward": float(metrics.get("walk_forward", 0.0)),
        }
        score = (components["total_return"] * 0.3 + components["profit_factor"] * 0.25
                 + components["mdd"] * 0.2 + components["walk_forward"] * 0.25)
    return HorizonScore(category, score, components)
