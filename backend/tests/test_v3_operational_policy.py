from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.infrastructure.database.models import (
    AppSetting,
    CandidateDecision,
    CandidateFutureOutcome,
    DailyBar,
    DatasetVersion,
    Instrument,
    MarketCandidate,
    PaperOrder,
    PaperPosition,
    PaperTradeOutcome,
    RiskEvaluation,
    SignalRecord,
)
from shared.repositories.paper_ledger import PaperLedger
from shared.repositories.registries import StrategyRegistryService
from shared.risk import PortfolioState, RiskEngine, RiskLimits
from shared.schemas import (
    DataEnvironment,
    MarketQuote,
    OrderSide,
    PaperOrderRequest,
    StrategyDefinition,
    StrategyHorizon,
)
from shared.strategy_engine import StrategyEvaluator
from workers.decision import CandidateOutcomeWorker
from workers.paper import PaperTradingWorker
from workers.review import DailyMarketReviewWorker


def _portfolio() -> PortfolioState:
    return PortfolioState(equity=100_000_000, cash=100_000_000)


def _order(**updates) -> PaperOrderRequest:
    values = {
        "account_id": 1,
        "symbol": "005930",
        "market": "KR",
        "side": OrderSide.BUY,
        "quantity": 1,
        "quote": MarketQuote(
            symbol="005930", market="KR", price=100,
            observed_at=datetime.now(UTC), source="operational_market_cache",
            freshness="fresh", tradable=True, previous_close=99,
            data_environment=DataEnvironment.REAL_MARKET,
        ),
        "idempotency_key": "fixture-order",
        "session": "REGULAR",
        "data_environment": DataEnvironment.REAL_MARKET,
    }
    values.update(updates)
    return PaperOrderRequest(**values)


def test_scalping_policy_is_intraday_and_time_bounded() -> None:
    strategy = StrategyDefinition(name="scalp", strategy_horizon=StrategyHorizon.SCALPING)
    assert strategy.allow_overnight is False
    assert strategy.force_exit_before_session_close is True
    assert strategy.max_holding_minutes == 20
    with pytest.raises(ValidationError):
        StrategyDefinition(
            name="invalid scalp",
            strategy_horizon=StrategyHorizon.SCALPING,
            allow_overnight=True,
        )
    intraday = StrategyDefinition(name="day", strategy_horizon=StrategyHorizon.INTRADAY)
    swing = StrategyDefinition(name="swing", strategy_horizon=StrategyHorizon.SWING)
    assert intraday.allow_overnight is False
    assert intraday.force_exit_before_session_close is True
    assert swing.allow_overnight is True
    assert swing.force_exit_before_session_close is False


def test_mock_stale_and_missing_fx_are_fail_closed() -> None:
    risk = RiskEngine(RiskLimits(max_quote_age_seconds=60))
    mock = _order(data_environment=DataEnvironment.MOCK)
    assert risk.evaluate(mock, _portfolio()).code == "NON_REAL_MARKET"

    stale_quote = _order().quote.model_copy(update={
        "observed_at": datetime.now(UTC) - timedelta(minutes=2),
    })
    assert risk.evaluate(_order(quote=stale_quote), _portfolio()).code == "STALE_QUOTE"

    usd = _order(position_currency="USD", account_base_currency="KRW", fx_rate=None)
    assert risk.evaluate(usd, _portfolio()).code == "FX_NOT_AVAILABLE"


def test_fresh_real_market_order_and_intraday_exit_rules() -> None:
    risk = RiskEngine(RiskLimits(max_quote_age_seconds=60))
    assert risk.evaluate(_order(), _portfolio()).allowed is True

    strategy = StrategyDefinition(
        name="intraday",
        strategy_horizon=StrategyHorizon.INTRADAY,
        max_holding_seconds=30,
        trailing_stop_pct=0.02,
    )
    action, reason = StrategyEvaluator.evaluate_exit(
        entry_price=100, current_price=106, highest_price=110,
        holding_days=0, holding_seconds=10, strategy=strategy,
    )
    assert (action.value, reason) == ("EXIT", "TRAILING_STOP")
    action, reason = StrategyEvaluator.evaluate_exit(
        entry_price=100, current_price=100, highest_price=100,
        holding_days=0, holding_seconds=30, strategy=strategy,
    )
    assert (action.value, reason) == ("EXIT", "TIME_EXIT")


def test_daily_loss_does_not_block_position_exit() -> None:
    limits = RiskLimits(max_daily_orders=0, max_daily_loss_pct=0.01)
    portfolio = _portfolio()
    portfolio.daily_pnl = -10_000_000
    sell = _order(side=OrderSide.SELL)
    assert RiskEngine(limits).evaluate(sell, portfolio).allowed is True


def test_intraday_session_end_creates_paper_sell(db_session, monkeypatch) -> None:
    suffix = uuid4().hex[:8].upper()
    symbol = f"V3{suffix}"
    strategy = StrategyDefinition(
        name=f"v3 session exit {suffix}",
        markets=["KR"],
        strategy_horizon=StrategyHorizon.INTRADAY,
        session_exit_buffer_minutes=5,
    )
    record = StrategyRegistryService(db_session).create(
        f"v3-session-exit-{suffix}", strategy, status="PAPER_ACTIVE"
    )
    record.role = "CHAMPION"
    instrument = Instrument(
        market="KR", exchange="KRX", symbol=symbol, name="V3 세션종료",
        currency="KRW", is_active=True,
    )
    db_session.add(instrument)
    db_session.flush()
    session_time = datetime(2031, 1, 2, 6, 27, tzinfo=UTC)
    db_session.add(DailyBar(
        instrument_id=instrument.id, trading_date=session_time.date(),
        open=100, high=101, low=99, close=100, adjusted_close=100,
        volume=100_000, trading_value=10_000_000, is_final=True,
    ))
    ledger = PaperLedger(db_session)
    account = ledger.ensure_account("CHAMPION")
    ledger.submit(_order(
        account_id=account.id, symbol=symbol, strategy_id=record.id,
        strategy_version=record.version, idempotency_key=f"v3-session-buy-{suffix}",
        strategy_horizon=StrategyHorizon.INTRADAY,
        quote=MarketQuote(
            symbol=symbol, market="KR", price=100,
            observed_at=datetime.now(UTC), source="operational_market_cache",
            freshness="fresh", previous_close=100,
        ),
    ))
    quote = {
        symbol: {"symbol": symbol, "market": "KR", "price": 101,
                   "timestamp": session_time.isoformat(), "source": "operational_market_cache",
                   "freshness": "fresh", "currency": "KRW", "previous_close": 100},
    }
    worker = PaperTradingWorker(
        db_session, "STANDALONE_LOCAL", "http://operational.invalid"
    )
    monkeypatch.setattr(worker, "_quotes", lambda symbols: quote)
    result = worker.monitor_positions_only(now=session_time)
    outcome = db_session.scalar(select(PaperTradeOutcome).where(
        PaperTradeOutcome.symbol == symbol
    ).order_by(PaperTradeOutcome.id.desc()).limit(1))
    assert result.exits == 1
    assert outcome is not None
    assert outcome.exit_reason == "SESSION_END_EXIT"
    assert outcome.strategy_horizon == "INTRADAY"


def test_no_trade_future_rise_becomes_false_negative_dataset(
    db_session, monkeypatch
) -> None:
    target_date = date(2040, 1, 2)
    while (
        target_date.weekday() >= 5
        or db_session.get(AppSetting, f"daily_review:KR:{target_date.isoformat()}")
    ):
        target_date += timedelta(days=1)
    symbol = f"FN{uuid4().hex[:8].upper()}"
    observed = datetime.combine(target_date, datetime.min.time(), tzinfo=UTC).replace(
        hour=6, minute=10
    )
    candidate = MarketCandidate(
        candidate_date=target_date, market="KR", symbol=symbol,
        stage="INTRADAY", candidate_type="EXPLORATION", rank=1,
        final_score=0.8, candidate_score=0.8, data_environment="REAL_MARKET",
    )
    db_session.add(candidate)
    db_session.flush()
    decision = CandidateDecision(
        decision_key=f"false-negative-{uuid4()}", candidate_id=candidate.id,
        market="KR", symbol=symbol, candidate_date=target_date,
        candidate_rank=1, candidate_type="EXPLORATION", strategy_horizon="INTRADAY",
        decision="NO_TRADE", decision_reason="VOLUME_FAILED",
        decision_at=(observed - timedelta(minutes=61)).replace(tzinfo=None),
        price_at_decision=100, quote_provider="operational_market_cache",
        quote_timestamp=(observed - timedelta(minutes=61)).replace(tzinfo=None),
        quote_age_ms=0, data_environment="REAL_MARKET",
    )
    db_session.add(decision)
    db_session.flush()

    def snapshot(url, symbols):
        return {
            "provider": {"status": "connected", "provider": "TEST_REAL"},
            "items": [{"symbol": symbol, "market": "KR", "price": 105,
                       "timestamp": observed.isoformat(), "freshness": "fresh"}],
        }

    monkeypatch.setattr("workers.decision.worker.operational_market_snapshot", snapshot)
    result = CandidateOutcomeWorker(
        db_session, "STANDALONE_LOCAL", "http://operational.invalid"
    ).run_cycle(now=observed)
    future = db_session.scalar(select(CandidateFutureOutcome).where(
        CandidateFutureOutcome.candidate_decision_id == decision.id
    ))
    assert result["completed"] >= 1
    assert future is not None and future.classification == "FALSE_NEGATIVE"
    assert future.return_30m == pytest.approx(0.05)

    review = DailyMarketReviewWorker(db_session, "STANDALONE_LOCAL").run(
        "KR", "Asia/Seoul", observed + timedelta(hours=1)
    )
    assert review.false_negative_count >= 1
    assert review.decision_dataset_version is not None
    dataset = db_session.scalar(select(DatasetVersion).where(
        DatasetVersion.version == review.decision_dataset_version
    ))
    assert dataset is not None
    assert dataset.feature_version == "decision-quality-v1"


def test_candidate_to_outcome_lineage_has_no_orphans(db_session) -> None:
    suffix = uuid4().hex[:8].upper()
    symbol = f"LN{suffix}"
    strategy = StrategyDefinition(name=f"lineage {suffix}", markets=["KR"])
    record = StrategyRegistryService(db_session).create(
        f"lineage-{suffix}", strategy, status="PAPER_ACTIVE"
    )
    record.role = "CHAMPION"
    candidate = MarketCandidate(
        candidate_date=datetime.now(UTC).date(), market="KR", symbol=symbol,
        stage="INTRADAY", candidate_type="EXPLORATION", rank=1,
        final_score=1, candidate_score=1, strategy_id=record.id,
        strategy_version=record.version, data_environment="REAL_MARKET",
    )
    db_session.add(candidate)
    db_session.flush()
    trade_id = f"trade-lineage-{suffix}"
    decision_text_id = f"decision-lineage-{suffix}"
    decision = CandidateDecision(
        decision_key=f"candidate-lineage-{suffix}", candidate_id=candidate.id,
        market="KR", symbol=symbol, candidate_date=candidate.candidate_date,
        candidate_rank=1, candidate_type="EXPLORATION",
        strategy_id=record.id, strategy_version=record.version,
        strategy_horizon="SWING", decision="BUY_PENDING",
        decision_reason="STRATEGY_CONDITIONS_MATCHED",
        decision_at=datetime.now(UTC).replace(tzinfo=None), price_at_decision=100,
        data_environment="REAL_MARKET",
    )
    db_session.add(decision)
    signal = SignalRecord(
        strategy_id=record.id, market="KR", symbol=symbol, action="BUY",
        dedupe_key=f"lineage-signal-{suffix}", decision_id=decision_text_id,
        trade_id=trade_id, candidate_id=candidate.id,
        strategy_horizon="SWING", data_environment="REAL_MARKET",
    )
    db_session.add(signal)
    db_session.flush()
    decision.signal_id = signal.id
    decision.trade_id = trade_id
    ledger = PaperLedger(db_session)
    account = ledger.ensure_account("CHAMPION")
    quote = MarketQuote(
        symbol=symbol, market="KR", price=100, observed_at=datetime.now(UTC),
        source="operational_market_cache", freshness="fresh", previous_close=100,
    )
    buy_request = _order(
        account_id=account.id, symbol=symbol, quote=quote,
        strategy_id=record.id, strategy_version=record.version,
        candidate_id=candidate.id, signal_id=signal.id,
        decision_id=decision_text_id, trade_id=trade_id,
        idempotency_key=f"lineage-buy-{suffix}",
    )
    buy_order, buy_risk, _ = ledger.submit(buy_request)
    assert buy_risk.allowed
    sell_request = _order(
        account_id=account.id, symbol=symbol,
        quote=quote.model_copy(update={"price": 102, "observed_at": datetime.now(UTC)}),
        side=OrderSide.SELL, strategy_id=record.id, strategy_version=record.version,
        candidate_id=candidate.id, signal_id=signal.id,
        decision_id=decision_text_id, trade_id=trade_id,
        idempotency_key=f"lineage-sell-{suffix}", reason="TAKE_PROFIT",
    )
    sell_order, sell_risk, _ = ledger.submit(sell_request)
    assert sell_risk.allowed
    outcome = db_session.scalar(select(PaperTradeOutcome).where(
        PaperTradeOutcome.trade_id == trade_id
    ))
    position = db_session.scalar(select(PaperPosition).where(
        PaperPosition.trade_id == trade_id
    ))
    risk = db_session.get(RiskEvaluation, buy_order.risk_evaluation_id)
    orders = list(db_session.scalars(select(PaperOrder).where(
        PaperOrder.trade_id == trade_id
    )).all())
    dataset_version = f"decision-lineage-{suffix}"
    db_session.add(DatasetVersion(
        version=dataset_version, feature_version="decision-quality-v1",
        target_horizon_days=0, row_count=1,
    ))
    outcome.dataset_version = dataset_version
    db_session.flush()
    assert decision.candidate_id == candidate.id
    assert signal.candidate_id == candidate.id
    assert risk is not None and risk.allowed
    assert {item.side for item in orders} == {"BUY", "SELL"}
    assert sell_order.trade_id == trade_id
    assert position is not None and position.status == "CLOSED"
    assert outcome is not None and outcome.dataset_version == dataset_version
    assert outcome.risk_evaluation_id == buy_order.risk_evaluation_id
