from __future__ import annotations

from shared.risk import PortfolioState, RiskDecision, RiskEngine
from shared.schemas import PaperOrderRequest


class RiskAgent:
    name = "RISK_AGENT"

    def __init__(self, engine: RiskEngine | None = None):
        self.engine = engine or RiskEngine()

    def approve(
        self,
        order: PaperOrderRequest,
        portfolio: PortfolioState,
        *,
        previous_price: float | None = None,
    ) -> RiskDecision:
        return self.engine.evaluate(order, portfolio, previous_price=previous_price)

