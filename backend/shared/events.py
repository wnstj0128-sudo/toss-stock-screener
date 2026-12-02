from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.infrastructure.database.models import AgentEvent

logger = logging.getLogger("futureco.agent")
SENSITIVE_PARTS = ("authorization", "secret", "token", "password", "account_number", "private_key")


def sanitize_payload(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): "[REDACTED]" if any(part in str(key).lower() for part in SENSITIVE_PARTS)
            else sanitize_payload(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [sanitize_payload(item) for item in value]
    return value


class EventPublisher:
    def __init__(self, db: Session, runtime_profile: str = "STANDALONE_LOCAL") -> None:
        self.db = db
        self.runtime_profile = runtime_profile

    def publish(
        self,
        event_type: str,
        *,
        agent: str,
        payload: dict[str, Any] | None = None,
        market: str | None = None,
        symbol: str | None = None,
        account_type: str | None = None,
        strategy_id: int | None = None,
        strategy_version: int | None = None,
        model_id: int | None = None,
        trade_id: str | None = None,
        signal_id: int | None = None,
        decision_id: str | None = None,
        candidate_id: int | None = None,
        risk_evaluation_id: str | None = None,
        strategy_horizon: str | None = None,
        data_environment: str = "REAL_MARKET",
    ) -> AgentEvent:
        safe = sanitize_payload(payload or {})
        record = AgentEvent(
            event_id=str(uuid4()), event_type=event_type,
            occurred_at=datetime.now(UTC).replace(tzinfo=None),
            runtime_profile=self.runtime_profile, agent=agent, market=market, symbol=symbol,
            account_type=account_type, strategy_id=strategy_id,
            strategy_version=strategy_version, model_id=model_id, trade_id=trade_id,
            signal_id=signal_id, decision_id=decision_id, payload_json=safe,
            candidate_id=candidate_id, risk_evaluation_id=risk_evaluation_id,
            strategy_horizon=strategy_horizon, data_environment=data_environment,
        )
        self.db.add(record)
        self.db.flush()
        logger.info("AGENT_EVENT %s", json.dumps(event_to_dict(record), ensure_ascii=False, default=str))
        return record


def event_to_dict(item: AgentEvent) -> dict[str, Any]:
    return {
        "id": item.id, "event_id": item.event_id, "event_type": item.event_type,
        "occurred_at": item.occurred_at, "runtime_profile": item.runtime_profile,
        "agent": item.agent, "market": item.market, "symbol": item.symbol,
        "account_type": item.account_type, "strategy_id": item.strategy_id,
        "strategy_version": item.strategy_version, "model_id": item.model_id,
        "trade_id": item.trade_id, "signal_id": item.signal_id,
        "decision_id": item.decision_id, "payload": item.payload_json,
        "candidate_id": item.candidate_id,
        "risk_evaluation_id": item.risk_evaluation_id,
        "strategy_horizon": item.strategy_horizon,
        "data_environment": item.data_environment,
    }
