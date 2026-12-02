from __future__ import annotations

from datetime import date, timedelta

import pytest

from shared.backtest import BacktestAnomalyDetector, BacktestEngine
from shared.execution import CostModel, PaperExecutionEngine
from shared.risk import RiskLimits
from shared.schemas import MarketBar, MarketQuote, OrderSide, PaperOrderRequest, StrategyDefinition


def _strategy(**updates) -> StrategyDefinition:
    base = StrategyDefinition(
        name="always-on test",
        markets=["KR"],
        conditions=[{"type": "price", "params": {"operator": ">", "value": 0}}],
        stop_loss_pct=0.10,
        take_profit_pct=0.20,
        max_holding_days=1,
        position_weight=0.05,
    )
    return base.model_copy(update=updates)


def _bars(prices: list[tuple[float, float, float, float]], symbol: str = "AAA") -> list[MarketBar]:
    start = date(2025, 1, 2)
    return [
        MarketBar(
            symbol=symbol,
            market="KR",
            trading_date=start + timedelta(days=index),
            open=values[0],
            high=values[1],
            low=values[2],
            close=values[3],
            adjusted_close=values[3],
            volume=100_000,
        )
        for index, values in enumerate(prices)
    ]


def test_signal_is_filled_at_next_bar_open_without_lookahead() -> None:
    bars = _bars([(10, 11, 9, 10), (11, 12, 10, 11), (20, 21, 19, 20), (21, 22, 20, 21)])
    result = BacktestEngine(costs=CostModel(slippage_rate=0)).run({"AAA": bars}, _strategy())
    assert result.trades
    trade = result.trades[0]
    assert trade.signal_date == bars[1].trading_date
    assert trade.entry_date == bars[2].trading_date
    assert trade.entry_price == 20


def test_gap_stop_uses_open_and_same_bar_stop_take_uses_worst_case() -> None:
    gap = _bars([(100, 101, 99, 100), (100, 101, 99, 100), (100, 105, 95, 100), (80, 85, 75, 82)])
    gap_result = BacktestEngine(costs=CostModel(slippage_rate=0)).run(
        {"AAA": gap}, _strategy(max_holding_days=20)
    )
    assert gap_result.trades[0].exit_reason == "STOP_GAP"
    assert gap_result.trades[0].exit_price == 80

    both = _bars([(100, 101, 99, 100), (100, 101, 99, 100), (100, 125, 85, 105)])
    both_result = BacktestEngine(costs=CostModel(slippage_rate=0)).run(
        {"AAA": both}, _strategy(max_holding_days=20)
    )
    assert both_result.trades[0].exit_reason == "STOP_AND_TAKE_WORST_CASE"
    assert both_result.trades[0].exit_price == pytest.approx(90)


def test_fee_tax_slippage_and_paper_label() -> None:
    engine = PaperExecutionEngine(CostModel(fee_rate=0.001, kr_sell_tax_rate=0.002, slippage_rate=0.01))
    quote = MarketQuote(symbol="AAA", market="KR", price=100, observed_at="2025-01-01T00:00:00Z")
    buy = engine.execute(
        PaperOrderRequest(
            account_id=1,
            symbol="AAA",
            market="KR",
            side=OrderSide.BUY,
            quantity=10,
            quote=quote,
            idempotency_key="test-buy-0001",
        )
    )
    sell = engine.execute(
        PaperOrderRequest(
            account_id=1,
            symbol="AAA",
            market="KR",
            side=OrderSide.SELL,
            quantity=10,
            quote=quote,
            idempotency_key="test-sell-0001",
        )
    )
    assert buy.fill_price == pytest.approx(101)
    assert buy.tax == 0
    assert sell.fill_price == pytest.approx(99)
    assert sell.tax == pytest.approx(1.98)
    assert buy.execution_mode == sell.execution_mode == "PAPER"


def test_position_capacity_duplicate_and_cash_are_not_reused() -> None:
    series = _bars([(100, 101, 99, 100), (100, 101, 99, 100), (100, 101, 99, 100), (100, 101, 99, 100)])
    universe = {f"S{i}": [bar.model_copy(update={"symbol": f"S{i}"}) for bar in series] for i in range(8)}
    engine = BacktestEngine(
        risk_limits=RiskLimits(max_positions=2, max_invested_weight=0.10, max_quote_age_seconds=86_400),
        costs=CostModel(slippage_rate=0),
    )
    result = engine.run(universe, _strategy(max_holding_days=20))
    assert max(point.exposure for point in result.daily_nav) <= 0.10 + 1e-8
    assert result.skipped["risk"] >= 1
    assert len({trade.symbol for trade in result.trades}) == len(result.trades)


def test_daily_mark_to_market_nav_and_anomaly_detector() -> None:
    bars = _bars([(100, 101, 99, 100), (100, 101, 99, 100), (100, 110, 99, 108), (108, 110, 105, 106)])
    result = BacktestEngine(costs=CostModel(slippage_rate=0)).run({"AAA": bars}, _strategy())
    assert len(result.daily_nav) == len(bars)
    assert result.metrics.mdd <= 0
    reasons = BacktestAnomalyDetector().detect(
        result.metrics.__class__(**{**result.metrics.__dict__}) if hasattr(result.metrics, "__dict__") else result.metrics,
        result.trades,
        result.daily_nav,
        max_exposure=0.30,
    )
    assert isinstance(reasons, tuple)

