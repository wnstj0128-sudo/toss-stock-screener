from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.database.models import (
    AgentState,
    CandidateDecision,
    CandidateFutureOutcome,
)
from shared.config import load_json_config
from shared.events import EventPublisher
from shared.operational_compat import operational_market_snapshot


class CandidateOutcomeWorker:
    name = "CANDIDATE_OUTCOME_WORKER"

    def __init__(self, db: Session, runtime_profile: str, operational_api_url: str) -> None:
        self.db = db
        self.runtime_profile = runtime_profile
        self.operational_api_url = operational_api_url
        self.config = load_json_config("decision_quality")
        self.events = EventPublisher(db, runtime_profile)

    def run_cycle(self, now: datetime | None = None) -> dict[str, int | str]:
        current = now or datetime.now(UTC)
        decisions = list(self.db.scalars(select(CandidateDecision).where(
            CandidateDecision.data_environment == "REAL_MARKET",
            CandidateDecision.future_outcome_status == "PENDING",
            CandidateDecision.price_at_decision.is_not(None),
        ).order_by(CandidateDecision.decision_at).limit(200)).all())
        quotes = operational_market_snapshot(
            self.operational_api_url, [item.symbol for item in decisions]
        )
        by_symbol = {item["symbol"]: item for item in quotes.get("items", [])}
        updated = completed = 0
        for decision in decisions:
            quote = by_symbol.get(decision.symbol)
            if not quote or quote.get("price") is None:
                continue
            observed_at = self._time(quote.get("timestamp"), current)
            elapsed = (observed_at - decision.decision_at.replace(tzinfo=UTC)).total_seconds() / 60
            if elapsed < 0:
                continue
            outcome = self.db.scalar(select(CandidateFutureOutcome).where(
                CandidateFutureOutcome.candidate_decision_id == decision.id
            ))
            if outcome is None:
                outcome = CandidateFutureOutcome(
                    candidate_decision_id=decision.id,
                    data_environment=decision.data_environment,
                    mfe=0.0,
                    mae=0.0,
                    samples_json=[],
                )
                self.db.add(outcome)
            samples = list(outcome.samples_json or [])
            timestamp = observed_at.isoformat()
            if not samples or samples[-1].get("timestamp") != timestamp:
                price = float(quote["price"])
                ret = price / float(decision.price_at_decision) - 1
                samples.append({"timestamp": timestamp, "minutes": elapsed, "price": price,
                                "return": ret})
                outcome.samples_json = samples[-240:]
                outcome.mfe = max(outcome.mfe, ret)
                outcome.mae = min(outcome.mae, ret)
                outcome.session_high_return = outcome.mfe
                outcome.session_low_return = outcome.mae
                self._set_horizon(outcome, elapsed, ret)
                updated += 1
            if elapsed >= int(self.config["completion_minutes"]):
                outcome.classification = self._classification(decision, outcome)
                decision.future_outcome_status = "COMPLETED"
                completed += 1
                if outcome.classification in {"FALSE_NEGATIVE", "FALSE_POSITIVE"}:
                    self.events.publish(
                        outcome.classification,
                        agent=self.name,
                        market=decision.market,
                        symbol=decision.symbol,
                        strategy_id=decision.strategy_id,
                        strategy_version=decision.strategy_version,
                        candidate_id=decision.candidate_id,
                        decision_id=f"decision:{decision.id}",
                        strategy_horizon=decision.strategy_horizon,
                        data_environment=decision.data_environment,
                        payload={
                            "decision": decision.decision,
                            "reason": decision.decision_reason,
                            "return_30m": outcome.return_30m,
                            "mfe": outcome.mfe,
                            "mae": outcome.mae,
                        },
                    )
        self._state(current, len(decisions), updated, completed, quotes.get("provider", {}))
        self.db.commit()
        return {"status": "READY", "pending": len(decisions),
                "updated": updated, "completed": completed}

    @staticmethod
    def _set_horizon(outcome: CandidateFutureOutcome, elapsed: float, value: float) -> None:
        for minutes, field in ((5, "return_5m"), (10, "return_10m"),
                               (30, "return_30m"), (60, "return_60m")):
            if elapsed >= minutes and getattr(outcome, field) is None:
                setattr(outcome, field, value)

    def _classification(
        self, decision: CandidateDecision, outcome: CandidateFutureOutcome
    ) -> str:
        ret30 = outcome.return_30m
        if decision.decision == "NO_TRADE" and ret30 is not None and ret30 >= float(
            self.config["false_negative_return_30m"]
        ):
            return "FALSE_NEGATIVE"
        if decision.decision == "BUY" and ret30 is not None and ret30 <= float(
            self.config["false_positive_return_30m"]
        ):
            return "FALSE_POSITIVE"
        return "DECISION_OBSERVED"

    def _state(
        self, current: datetime, pending: int, updated: int, completed: int,
        provider: dict[str, object],
    ) -> None:
        state = self.db.get(AgentState, self.name)
        if state is None:
            state = AgentState(agent_name=self.name, runtime_profile=self.runtime_profile)
            self.db.add(state)
        now = current.astimezone(UTC).replace(tzinfo=None)
        state.status = "READY" if provider.get("status") == "connected" else "DEGRADED"
        state.heartbeat_at = now
        state.last_started_at = now
        state.last_finished_at = now
        state.last_error = None if provider.get("status") == "connected" else str(provider)
        state.details_json = {"pending": pending, "updated": updated,
                              "completed": completed, "provider": provider}

    @staticmethod
    def _time(value: object, fallback: datetime) -> datetime:
        if not value:
            return fallback
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
