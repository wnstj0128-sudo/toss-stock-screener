from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.database.models import AgentState, ResearchCacheRecord
from workers.research.sync import CloudSyncClient


class IncrementalResearchCacheWorker:
    name = "CLOUD_SYNC_WORKER"

    def __init__(
        self,
        db: Session,
        runtime_profile: str,
        base_url: str,
        token: str,
        timeout_seconds: int = 15,
    ) -> None:
        self.db = db
        self.runtime_profile = runtime_profile
        self.client = CloudSyncClient(
            db, base_url, token, timeout_seconds=timeout_seconds
        )

    def run_cycle(self) -> dict[str, object]:
        state = self._state("SCANNING")
        received = sent = queued = 0
        try:
            for stream in sorted(self.client.allowed_download_streams):
                items, result = self.client.download(stream)
                received += result.received
                for item in items:
                    remote_id = str(item.get("id") or item.get("definition_hash") or hash(str(item)))
                    cached = self.db.scalar(
                        select(ResearchCacheRecord).where(
                            ResearchCacheRecord.stream_name == stream,
                            ResearchCacheRecord.remote_id == remote_id,
                        )
                    )
                    if cached is None:
                        cached = ResearchCacheRecord(stream_name=stream, remote_id=remote_id)
                        self.db.add(cached)
                    cached.payload_json = item
            for stream in sorted(self.client.allowed_upload_streams):
                result = self.client.upload(stream, [])
                sent += result.sent
                queued += result.queued
            state.status = "IDLE"
            state.details_json = {
                "received": received,
                "sent": sent,
                "queued": queued,
                "cache": "SQLite incremental research cache",
            }
            state.last_error = None
        except Exception as exc:
            # Local research stays usable with its last durable cache.
            state.status = "PAUSED"
            state.last_error = str(exc)[:500]
            state.details_json = {"received": received, "sent": sent, "queued": queued}
        state.last_finished_at = datetime.now(UTC).replace(tzinfo=None)
        state.heartbeat_at = state.last_finished_at
        self.db.commit()
        return {"status": state.status, **state.details_json}

    def _state(self, status: str) -> AgentState:
        state = self.db.get(AgentState, self.name)
        if state is None:
            state = AgentState(agent_name=self.name, runtime_profile=self.runtime_profile)
            self.db.add(state)
        state.runtime_profile = self.runtime_profile
        state.status = status
        state.last_started_at = datetime.now(UTC).replace(tzinfo=None)
        state.heartbeat_at = state.last_started_at
        return state
