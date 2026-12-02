from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agents.morning import MorningTradingAgent
from agents.overnight import OvernightCandidateAgent
from app.infrastructure.database.models import AgentState, MarketCandidate
from shared.config import load_json_config
from shared.events import EventPublisher
from shared.market_hours import market_session
from shared.operational_compat import operational_market_snapshot


@dataclass(frozen=True, slots=True)
class MorningPipelineResult:
    stage: str
    status: str
    candidates: int
    signals: int
    market: str
    candidate_for: date | None = None


class MorningPipelineWorker:
    name = "MORNING_PIPELINE_WORKER"

    def __init__(
        self,
        db: Session,
        runtime_profile: str,
        provider_name: str,
        operational_api_url: str = "",
    ) -> None:
        self.db = db
        self.runtime_profile = runtime_profile
        self.provider_name = (
            "operational_market_cache" if operational_api_url else provider_name
        )
        self.operational_api_url = operational_api_url
        self.config = load_json_config("morning_pipeline")
        self.events = EventPublisher(db, runtime_profile)

    def run_overnight(
        self, market: str, now: datetime | None = None
    ) -> MorningPipelineResult:
        current = now or datetime.now(UTC)
        local_date = market_session(market, current).local_time.date()
        candidate_for = _next_weekday(local_date)
        realtime_symbols = self._realtime_symbols(market)
        rows = OvernightCandidateAgent().run(
            self.db,
            candidate_date=candidate_for,
            data_through=local_date,
            market=market,
            top_n=int(self.config["overnight_top_n"]),
            symbols=realtime_symbols,
        )
        self.events.publish(
            "NEXT_DAY_CANDIDATES_READY",
            agent="OVERNIGHT_CANDIDATE_AGENT",
            market=market,
            payload={
                "candidate_count": len(rows),
                "top_n": self.config["overnight_top_n"],
                "candidate_for": candidate_for.isoformat(),
            },
        )
        result = MorningPipelineResult(
            "NEXT_DAY_SCAN", "READY", len(rows), 0, market, candidate_for
        )
        self._save_state(result)
        self.db.commit()
        return result

    def _realtime_symbols(self, market: str) -> list[str] | None:
        if not self.operational_api_url:
            return None
        snapshot = operational_market_snapshot(self.operational_api_url)
        return sorted({
            str(item["symbol"])
            for item in snapshot.get("items", [])
            if item.get("market") == market and item.get("symbol")
        })

    def run_premarket(self, market: str) -> MorningPipelineResult:
        rows = list(self.db.scalars(select(MarketCandidate).where(
            MarketCandidate.stage == "OVERNIGHT", MarketCandidate.market == market
        ).order_by(MarketCandidate.candidate_date.desc(), MarketCandidate.final_score.desc())
            .limit(int(self.config["premarket_top_n"]))).all())
        supported = bool(self.config["provider_capabilities"].get(
            self.provider_name, {}).get("premarket", False))
        status = "AWAITING_PROVIDER_FETCH" if supported else "PREMARKET_DATA_UNAVAILABLE"
        for item in rows:
            item.status = status
            self.events.publish(status, agent="PREMARKET_AGENT", market=item.market,
                symbol=item.symbol, payload={"provider": self.provider_name,
                                             "fabricated": False})
        result = MorningPipelineResult("PREMARKET", status, len(rows), 0, market)
        self._save_state(result)
        self.db.commit()
        return result

    def run_opening(self, market: str) -> MorningPipelineResult:
        # The configured providers currently expose no documented intraday interface.
        supported = bool(self.config["provider_capabilities"].get(
            self.provider_name, {}).get("intraday", False))
        status = "AWAITING_PROVIDER_FETCH" if supported else "DATA_UNAVAILABLE"
        candidates = self.db.scalar(select(func.count()).select_from(MarketCandidate).where(
            MarketCandidate.stage == "OVERNIGHT", MarketCandidate.market == market)) or 0
        self.events.publish(status, agent=MorningTradingAgent.name,
            market=market,
            payload={"provider": self.provider_name, "required": "completed_opening_range",
                     "automatic_open_buy": False, "fabricated": False})
        result = MorningPipelineResult("OPENING", status, candidates, 0, market)
        self._save_state(result)
        self.db.commit()
        return result

    def _save_state(self, result: MorningPipelineResult) -> None:
        state_name = f"{self.name}_{result.market}"
        state = self.db.get(AgentState, state_name)
        if state is None:
            state = AgentState(agent_name=state_name, runtime_profile=self.runtime_profile)
            self.db.add(state)
        now = datetime.now(UTC).replace(tzinfo=None)
        state.status = result.status
        state.heartbeat_at = now
        state.last_finished_at = now
        state.details_json = {"stage": result.stage, "candidates": result.candidates,
                              "signals": result.signals, "provider": self.provider_name,
                              "market": result.market,
                              "candidate_for": result.candidate_for.isoformat()
                              if result.candidate_for else None}


def _next_weekday(value: date) -> date:
    candidate = value + timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate
