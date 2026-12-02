from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Outcome:
    entry_price: float
    exit_price: float
    entry_at: datetime
    exit_at: datetime
    gross_return_pct: float
    net_return_pct: float
    mfe: float
    mae: float
    holding_minutes: int
    holding_days: int
    fees: float
    tax: float
    slippage: float
    exit_reason: str
    strategy_id: int | None
    strategy_version: int | None
    model_id: int | None
    market_regime: str
    feature_snapshot: dict[str, object]


class OutcomeAgent:
    name = "OUTCOME_AGENT"

    def calculate(
        self,
        *,
        entry_price: float,
        exit_price: float,
        quantity: float,
        entry_at: datetime,
        exit_at: datetime,
        fees: float,
        tax: float,
        slippage: float,
        mfe: float,
        mae: float,
        exit_reason: str,
        strategy_id: int | None = None,
        strategy_version: int | None = None,
        model_id: int | None = None,
        market_regime: str = "UNKNOWN",
        feature_snapshot: dict[str, object] | None = None,
    ) -> Outcome:
        gross_pnl = (exit_price - entry_price) * quantity
        invested = entry_price * quantity
        net_pnl = gross_pnl - fees - tax - slippage
        minutes = max(0, int((exit_at - entry_at).total_seconds() // 60))
        return Outcome(
            entry_price=entry_price,
            exit_price=exit_price,
            entry_at=entry_at,
            exit_at=exit_at,
            gross_return_pct=gross_pnl / invested if invested else 0.0,
            net_return_pct=net_pnl / invested if invested else 0.0,
            mfe=mfe,
            mae=mae,
            holding_minutes=minutes,
            holding_days=max(0, (exit_at.date() - entry_at.date()).days),
            fees=fees,
            tax=tax,
            slippage=slippage,
            exit_reason=exit_reason,
            strategy_id=strategy_id,
            strategy_version=strategy_version,
            model_id=model_id,
            market_regime=market_regime,
            feature_snapshot=feature_snapshot or {},
        )
