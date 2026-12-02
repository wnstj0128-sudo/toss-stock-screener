from __future__ import annotations

from shared.execution import PaperExecutionEngine, PaperFill
from shared.risk import RiskDecision
from shared.schemas import PaperOrderRequest


class PaperExecutionAgent:
    name = "PAPER_EXECUTION_AGENT"

    def __init__(self, engine: PaperExecutionEngine | None = None):
        self.engine = engine or PaperExecutionEngine()

    def execute(self, order: PaperOrderRequest, decision: RiskDecision) -> PaperFill:
        if not decision.allowed:
            raise PermissionError(f"{decision.code}: {decision.reason}")
        return self.engine.execute(order)

