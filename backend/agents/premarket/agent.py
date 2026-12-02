from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.infrastructure.database.models import PremarketObservation


@dataclass(frozen=True, slots=True)
class PremarketResult:
    status: str
    trajectory_pct: float | None
    observation_count: int
    features: dict[str, Any]


class PremarketAgent:
    name = "PREMARKET_AGENT"

    def evaluate(self, db: Session, *, market: str, symbol: str,
                 provider_result: dict[str, Any]) -> PremarketResult:
        observations = provider_result.get("observations") or []
        if provider_result.get("status") != "OK" or not observations:
            return PremarketResult("PREMARKET_DATA_UNAVAILABLE", None, 0, {})
        valid = [item for item in observations if item.get("price") is not None and item.get("observed_at")]
        if not valid:
            return PremarketResult("PREMARKET_DATA_UNAVAILABLE", None, 0, {})
        valid.sort(key=lambda item: str(item["observed_at"]))
        for item in valid:
            observed_at = item["observed_at"]
            if isinstance(observed_at, str):
                observed_at = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
            db.add(PremarketObservation(
                market=market, symbol=symbol, observed_at=observed_at.replace(tzinfo=None),
                price=float(item["price"]),
                volume=float(item["volume"]) if item.get("volume") is not None else None,
                source=str(item.get("source", "provider")), payload_json=item,
            ))
        first, last = float(valid[0]["price"]), float(valid[-1]["price"])
        trajectory = last / first - 1 if first else 0.0
        features = {"premarket_open": first, "premarket_last": last,
                    "premarket_trajectory_pct": trajectory,
                    "premarket_observation_count": len(valid)}
        db.flush()
        return PremarketResult("OK", trajectory, len(valid), features)
