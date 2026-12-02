from __future__ import annotations

from datetime import UTC, datetime, timedelta

from agents.market import MarketAgent
from agents.outcome import OutcomeAgent
from agents.paper_execution import PaperExecutionAgent
from agents.risk import RiskAgent
from agents.scanner import ScannerAgent
from agents.strategy import StrategyAgent
from shared.features import FeatureEngine
from shared.risk import PortfolioState
from shared.schemas import (
    MarketBar,
    MarketQuote,
    OrderSide,
    PaperOrderRequest,
    SignalAction,
    StrategyDefinition,
)


def test_market_scanner_strategy_risk_paper_outcome_pipeline() -> None:
    now = datetime.now(UTC)
    bars = [
        MarketBar(
            symbol="AAA",
            market="KR",
            trading_date=(now - timedelta(days=30 - index)).date(),
            open=100 + index,
            high=102 + index,
            low=99 + index,
            close=101 + index,
            adjusted_close=101 + index,
            volume=100_000 + index * 100,
        )
        for index in range(30)
    ]
    snapshot = FeatureEngine().build_snapshot(bars)
    assert snapshot
    strategy = StrategyDefinition(
        name="pipeline",
        markets=["KR"],
        conditions=[{"type": "price", "params": {"operator": ">", "value": 0}}],
    )
    market = MarketAgent().analyze([bar.close for bar in bars])
    candidates = ScannerAgent().scan([snapshot], strategy)
    signal = StrategyAgent().decide(candidates[0], strategy, market_regime=market.market_regime)
    assert signal.action == SignalAction.BUY
    order = PaperOrderRequest(
        account_id=1,
        symbol="AAA",
        market="KR",
        side=OrderSide.BUY,
        quantity=1,
        quote=MarketQuote(symbol="AAA", market="KR", price=130, observed_at=now),
        idempotency_key="pipeline-buy-0001",
        market_regime=market.market_regime,
    )
    decision = RiskAgent().approve(order, PortfolioState(equity=1_000_000, cash=1_000_000))
    fill = PaperExecutionAgent().execute(order, decision)
    outcome = OutcomeAgent().calculate(
        entry_price=fill.fill_price,
        exit_price=140,
        quantity=1,
        entry_at=now,
        exit_at=now + timedelta(days=2),
        fees=fill.fee,
        tax=0,
        slippage=fill.slippage,
        mfe=0.1,
        mae=-0.02,
        exit_reason="TAKE_PROFIT",
    )
    assert fill.execution_mode == "PAPER"
    assert outcome.holding_days == 2
    assert outcome.net_return_pct > 0


def test_risk_error_fails_closed() -> None:
    class BrokenQuote:
        delayed = False

        def age_seconds(self, now):
            raise RuntimeError("quote failure")

    request = object.__new__(PaperOrderRequest)
    object.__setattr__(request, "quote", BrokenQuote())
    decision = RiskAgent().engine.evaluate(request, PortfolioState(equity=100, cash=100))
    assert decision.allowed is False
    assert decision.code == "RISK_ENGINE_ERROR"

