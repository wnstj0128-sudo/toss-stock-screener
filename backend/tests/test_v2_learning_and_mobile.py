from datetime import UTC, datetime, timedelta

from agents.inference import AIInferenceAgent
from app.infrastructure.database.models import ModelRecord, PaperTradeOutcome, StrategyRecord
from shared.repositories.champions import ChampionService


def test_active_model_artifact_is_used_for_runtime_inference(db_session) -> None:
    model = ModelRecord(
        model_key="v2-inference-test", version=1, dataset_version="test",
        feature_version="features-v2", target_horizon_days=5,
        artifact_json={"feature_names": ["momentum"], "weights": [2.0],
                       "intercept": 0.0, "means": [0.0], "scales": [1.0]},
        metrics_json={}, status="PAPER_ACTIVE", model_scope="SWING",
    )
    db_session.add(model)
    db_session.flush()
    result = AIInferenceAgent().predict(db_session, {"momentum": 1.0})
    assert result.status == "OK"
    assert result.model_id == model.id
    assert result.probability is not None and result.probability > 0.8


def test_challenger_promotes_only_after_real_outcome_gate(db_session) -> None:
    definition = {"name": "v2 champion", "markets": ["KR"], "logic": "AND",
                  "conditions": [], "groups": [], "stop_loss_pct": .05,
                  "take_profit_pct": .1, "max_holding_days": 20,
                  "position_weight": .05, "ai_probability_threshold": None,
                  "ai_model_id": None}
    challenger = StrategyRecord(strategy_key="v2-promotion", version=1, name="candidate",
        definition_json=definition, definition_hash="a" * 63 + "1", status="PAPER_CANDIDATE",
        role="CHALLENGER")
    db_session.add(challenger)
    db_session.flush()
    denied = ChampionService(db_session).promote(challenger)
    assert denied.allowed is False
    now = datetime.now(UTC).replace(tzinfo=None)
    for index in range(20):
        db_session.add(PaperTradeOutcome(
            account_id=1, strategy_id=challenger.id, market="KR", symbol=f"T{index}",
            entry_price=100, exit_price=102, entry_at=now - timedelta(days=2), exit_at=now,
            gross_return_pct=.02, net_return_pct=.015, holding_minutes=2880,
            holding_days=2, exit_reason="TEST", strategy_version=1,
        ))
    db_session.flush()
    allowed = ChampionService(db_session).promote(challenger)
    assert allowed.allowed is True
    assert challenger.role == "CHAMPION"
    assert challenger.status == "PAPER_ACTIVE"


def test_mobile_compatibility_routes_are_live(client) -> None:
    assert client.get("/api/v1/mobile/screener/presets").status_code == 200
    assert client.get("/api/v1/mobile/market/discovery?market=KR").status_code == 200
    response = client.get("/api/v1/mobile/stocks/KR/005930/quote")
    assert response.status_code in {200, 404}


def test_learned_patterns_come_from_persisted_outcomes(client) -> None:
    response = client.get("/api/v1/lab/research/learned-patterns")
    assert response.status_code == 200
    assert response.json()["minimum_sample_for_decision"] == 20
