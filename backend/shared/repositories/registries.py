from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.infrastructure.database.models import ModelRecord, StrategyRecord
from shared.schemas import StrategyDefinition


class StrategyRegistryService:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        strategy_key: str,
        definition: StrategyDefinition,
        *,
        created_by: str = "USER",
        parent_strategy_version: int | None = None,
        status: str = "DRAFT",
    ) -> StrategyRecord:
        existing = self.db.scalar(
            select(StrategyRecord).where(StrategyRecord.definition_hash == definition.definition_hash)
        )
        if existing:
            return existing
        latest = self.db.scalar(
            select(func.max(StrategyRecord.version)).where(
                StrategyRecord.strategy_key == strategy_key
            )
        )
        record = StrategyRecord(
            strategy_key=strategy_key,
            version=(latest or 0) + 1,
            parent_strategy_version=parent_strategy_version,
            name=definition.name,
            definition_json=definition.model_dump(mode="json"),
            definition_hash=definition.definition_hash,
            created_by=created_by,
            status=status,
        )
        self.db.add(record)
        self.db.flush()
        return record

    def create_from_scanner(
        self,
        *,
        name: str,
        markets: list[str],
        logic: str,
        conditions: list[dict[str, object]],
        groups: list[dict[str, object]],
        created_by: str = "SCANNER",
    ) -> StrategyRecord:
        definition = StrategyDefinition.model_validate(
            {
                "name": name,
                "markets": markets,
                "logic": logic,
                "conditions": conditions,
                "groups": groups,
            }
        )
        key = "scanner-" + definition.definition_hash[:12]
        return self.create(key, definition, created_by=created_by)

    def active(self) -> list[StrategyRecord]:
        return list(
            self.db.scalars(
                select(StrategyRecord).where(StrategyRecord.status == "PAPER_ACTIVE")
            ).all()
        )


class ModelRegistryService:
    def __init__(self, db: Session):
        self.db = db

    def active(self) -> list[ModelRecord]:
        return list(
            self.db.scalars(select(ModelRecord).where(ModelRecord.status == "PAPER_ACTIVE")).all()
        )

    def promote(self, model: ModelRecord) -> None:
        if model.status not in {"WALK_FORWARD_PASSED", "PAPER_CANDIDATE", "PAPER_ACTIVE"}:
            raise ValueError("검증 Gate를 통과하지 않은 모델은 PAPER_ACTIVE로 승격할 수 없습니다")
        for current in self.active():
            if current.model_key == model.model_key and current.id != model.id:
                current.status = "RETIRED"
        model.status = "PAPER_ACTIVE"

