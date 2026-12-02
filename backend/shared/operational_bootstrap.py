from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.database.models import StrategyRecord
from shared.operational_compat import list_operational_strategies
from shared.repositories.registries import StrategyRegistryService
from shared.schemas import StrategyDefinition


def ensure_always_on_paper_strategy(
    db: Session, operational_database_path: str
) -> StrategyRecord | None:
    """Activate one audited legacy definition for PAPER only when no champion exists."""
    active = db.scalar(
        select(StrategyRecord)
        .where(StrategyRecord.status == "PAPER_ACTIVE")
        .order_by(StrategyRecord.id.desc())
        .limit(1)
    )
    if active is not None:
        return active
    candidates = list_operational_strategies(operational_database_path)
    if not candidates:
        return None
    source = candidates[0]
    definition = StrategyDefinition.model_validate(source["definition"])
    record = StrategyRegistryService(db).create(
        f"always-on-{source['strategy_key']}",
        definition,
        created_by="OPERATIONAL_PAPER_BOOTSTRAP",
        status="PAPER_ACTIVE",
    )
    record.status = "PAPER_ACTIVE"
    record.role = "CHAMPION"
    record.category = "SWING"
    record.horizon = "DAILY"
    return record
