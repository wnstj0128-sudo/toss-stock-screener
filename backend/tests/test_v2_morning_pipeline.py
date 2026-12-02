from datetime import UTC, datetime

from agents.morning import MorningTradingAgent
from agents.overnight import OvernightCandidateAgent
from agents.premarket import PremarketAgent
from app.infrastructure.database.models import PremarketObservation


def test_overnight_has_separate_component_scores() -> None:
    candidate = OvernightCandidateAgent().score(
        "KR", "005930", [100 + index * 0.4 for index in range(25)],
        [100_000 + index * 2_000 for index in range(25)],
    )
    assert candidate is not None
    assert candidate.candidate_type in {"REBOUND", "MOMENTUM_CONTINUATION"}
    assert 0 <= candidate.rebound_score <= 1
    assert 0 <= candidate.momentum_score <= 1
    assert 0 <= candidate.liquidity_score <= 1
    assert 0 <= candidate.risk_score <= 1


def test_premarket_unavailable_never_fabricates_data(db_session) -> None:
    before = db_session.query(PremarketObservation).count()
    result = PremarketAgent().evaluate(db_session, market="KR", symbol="005930",
                                       provider_result={"status": "PREMARKET_DATA_UNAVAILABLE"})
    assert result.status == "PREMARKET_DATA_UNAVAILABLE"
    assert result.features == {}
    assert db_session.query(PremarketObservation).count() == before


def test_morning_requires_real_opening_bars_and_does_not_buy_at_open() -> None:
    agent = MorningTradingAgent()
    unavailable = agent.decide(overnight_score=0.9, liquidity_score=0.9,
        premarket_status="PREMARKET_DATA_UNAVAILABLE", premarket_features=None,
        intraday_bars=None)
    assert unavailable.action == "NO_ACTION"
    assert unavailable.status == "DATA_UNAVAILABLE"
    bars = [
        {"at": datetime.now(UTC), "high": 100, "close": 99.5, "volume": 1000},
        {"at": datetime.now(UTC), "high": 101, "close": 101, "volume": 1500},
    ]
    ready = agent.decide(overnight_score=0.9, liquidity_score=0.8,
        premarket_status="PREMARKET_DATA_UNAVAILABLE", premarket_features=None,
        intraday_bars=bars)
    assert ready.action == "BUY"
    assert ready.entry_trigger == "OPENING_RANGE_BREAKOUT"
