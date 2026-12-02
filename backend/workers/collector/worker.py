from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.infrastructure.database.models import AgentState
from shared.operational_compat import operational_market_snapshot


class MarketCollectorWorker:
    """Collector boundary. Mock is static; Toss adapter remains read-only and contract-gated."""

    name = "MARKET_COLLECTOR"

    def __init__(
        self,
        db: Session,
        runtime_profile: str,
        provider: str,
        operational_api_url: str = "",
    ):
        self.db = db
        self.runtime_profile = runtime_profile
        self.provider = provider
        self.operational_api_url = operational_api_url

    def run_cycle(self) -> dict[str, object]:
        state = self.db.get(AgentState, self.name)
        if state is None:
            state = AgentState(agent_name=self.name, runtime_profile=self.runtime_profile)
            self.db.add(state)
        now = datetime.now(UTC).replace(tzinfo=None)
        state.last_started_at = now
        state.heartbeat_at = now
        if self.operational_api_url:
            payload = operational_market_snapshot(self.operational_api_url)
            provider = payload.get("provider", {})
            if provider.get("status") == "connected":
                state.status = "CONNECTED"
                state.last_error = None
                state.details_json = {
                    "provider": provider.get("provider", "toss_open_api"),
                    "source": "operational_realtime_feed",
                    "cached_symbols": provider.get("cached_symbols", 0),
                    "last_success_at": provider.get("last_success_at"),
                    "upstream_transport": provider.get("upstream_transport"),
                }
            else:
                state.status = "ERROR"
                state.last_error = str(provider.get("message") or "Operational feed unavailable")
                state.details_json = {"provider": provider}
        elif self.provider == "mock":
            state.status = "IDLE"
            state.details_json = {
                "provider": "mock",
                "message": "정적 연구용 seed; 실제 시장 데이터로 표시하지 않음",
            }
        else:
            state.status = "ERROR"
            state.last_error = "Toss 공식 endpoint/schema adapter가 아직 매핑되지 않았습니다"
            state.details_json = {"provider": "toss", "read_only": True}
        state.last_finished_at = now
        self.db.commit()
        return {"status": state.status, **state.details_json}
