from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.api.routes.lab import require_lab_write_access
from app.core.config import Settings
from shared.runtime import RuntimeProfile, capabilities_for
from shared.safety import LIVE_BROKER, LiveTradingBlocked, live_trading_enabled


@pytest.mark.parametrize("profile", list(RuntimeProfile))
def test_live_trading_is_impossible_for_every_profile(profile: RuntimeProfile) -> None:
    settings = Settings(runtime_profile=profile)
    assert settings.live_trading_enabled is False
    assert capabilities_for(profile).as_dict()["LIVE_TRADING"] is False
    assert live_trading_enabled() is False


def test_live_environment_value_cannot_enable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LIVE_TRADING", "true")
    monkeypatch.setenv("ENABLE_ORDER_API", "true")
    settings = Settings()
    assert settings.enable_order_api is False
    assert settings.live_trading_enabled is False


def test_live_broker_adapter_is_a_permanent_tombstone() -> None:
    assert LIVE_BROKER.enabled is False
    with pytest.raises(LiveTradingBlocked):
        LIVE_BROKER.submit_order(symbol="005930", side="BUY", quantity=1)


def test_live_order_api_returns_403_and_records_audit(client) -> None:
    response = client.post(
        "/api/v1/lab/live/orders",
        json={"symbol": "005930", "side": "BUY", "quantity": 1, "mode": "LIVE"},
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "LIVE_TRADING_PERMANENTLY_BLOCKED"
    audit = client.get("/api/v1/lab/audit").json()
    assert any(item["event_type"] == "LIVE_TRADING_BLOCKED" for item in audit)


def test_hybrid_cloud_mutations_require_separate_admin_token() -> None:
    settings = Settings(
        runtime_profile=RuntimeProfile.HYBRID_CLOUD,
        lab_admin_token="test-admin-token",
    )
    with pytest.raises(HTTPException) as exc_info:
        require_lab_write_access(None, settings)
    assert exc_info.value.status_code == 401
    assert require_lab_write_access("Bearer test-admin-token", settings) is None


@pytest.mark.parametrize(
    "profile", [RuntimeProfile.HYBRID_RESEARCH, RuntimeProfile.STANDALONE_LOCAL]
)
def test_localhost_profiles_do_not_require_cloud_admin_token(profile: RuntimeProfile) -> None:
    assert require_lab_write_access(None, Settings(runtime_profile=profile)) is None
