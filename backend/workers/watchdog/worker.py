from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.database.models import AgentState
from shared.events import EventPublisher


class RuntimeWatchdogWorker:
    """Observe worker heartbeats without attempting unsafe automatic trading recovery."""

    name = "WATCHDOG_WORKER"
    thresholds = {
        "PAPER_TRADING_WORKER": 150,
        "POSITION_MONITOR_WORKER": 15,
        "CANDIDATE_OUTCOME_WORKER": 45,
        "MARKET_COLLECTOR_WORKER": 180,
    }

    def __init__(self, db: Session, runtime_profile: str) -> None:
        self.db = db
        self.runtime_profile = runtime_profile
        self.events = EventPublisher(db, runtime_profile)

    def run_cycle(self, now: datetime | None = None) -> dict[str, object]:
        current = now or datetime.now(UTC)
        current_naive = current.astimezone(UTC).replace(tzinfo=None)
        states = list(self.db.scalars(select(AgentState)).all())
        stale: list[dict[str, object]] = []
        for state in states:
            threshold = self._threshold(state.agent_name)
            if threshold is None or state.heartbeat_at is None:
                continue
            age = max(0, int((current_naive - state.heartbeat_at).total_seconds()))
            if age > threshold:
                stale.append({"agent": state.agent_name, "age_seconds": age,
                              "threshold_seconds": threshold})
        watchdog = self.db.get(AgentState, self.name)
        if watchdog is None:
            watchdog = AgentState(agent_name=self.name, runtime_profile=self.runtime_profile)
            self.db.add(watchdog)
        previous = watchdog.status
        watchdog.status = "DEGRADED" if stale else "READY"
        watchdog.heartbeat_at = current_naive
        watchdog.last_started_at = current_naive
        watchdog.last_finished_at = current_naive
        watchdog.last_error = "STALE_WORKER_HEARTBEAT" if stale else None
        watchdog.details_json = {"stale_workers": stale, "checked_workers": len(states)}
        if previous != watchdog.status:
            self.events.publish(
                "WORKER_HEALTH_CHANGED",
                agent=self.name,
                payload={"status": watchdog.status, "stale_workers": stale},
            )
        self.db.commit()
        return {"status": watchdog.status, "stale_workers": stale}

    def _threshold(self, name: str) -> int | None:
        if name.startswith("DAILY_REVIEW_WORKER"):
            return None
        if name.startswith("MORNING_"):
            return None
        return self.thresholds.get(name)
