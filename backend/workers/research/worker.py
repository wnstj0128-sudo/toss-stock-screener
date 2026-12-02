from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agents.dataset import DatasetAgent
from agents.optimizer import OptimizerAgent
from agents.research_supervisor.loop import AutomatedResearchLoop
from agents.training import TrainingAgent
from app.infrastructure.database.models import (
    AgentState,
    BacktestRun,
    DailyBar,
    DatasetVersion,
    Instrument,
    JobRun,
    ModelRecord,
    ResearchQueue,
    ResearchResult,
    StrategyRecord,
    SyncCursor,
)
from shared.config import load_json_config
from shared.repositories.champions import ChampionService
from shared.repositories.registries import StrategyRegistryService
from shared.schemas import MarketBar, StrategyDefinition


class ResearchWorker:
    name = "RESEARCH_WORKER"

    def __init__(self, db: Session, runtime_profile: str):
        self.db = db
        self.runtime_profile = runtime_profile

    def run_batch(self, strategy_id: int | None = None) -> JobRun:
        research_config = load_json_config("research")
        config_hash = hashlib.sha256(
            json.dumps(research_config, sort_keys=True).encode()
        ).hexdigest()
        job = JobRun(job_type="AUTOMATED_RESEARCH", status="RUNNING", started_at=self._now())
        self.db.add(job)
        queued = list(self.db.scalars(select(ResearchQueue).where(
            ResearchQueue.status.in_(["QUEUED", "RETRY"]),
            ResearchQueue.attempts < 3,
        ).order_by(ResearchQueue.created_at).limit(20)).all())
        for item in queued:
            item.status = "RUNNING"
            item.attempts += 1
        self._state("RESEARCHING")
        self.db.commit()
        try:
            strategy_record = self._strategy(strategy_id)
            if strategy_record is None:
                raise ValueError("연구할 Strategy Version이 없습니다")
            strategy = StrategyDefinition.model_validate(strategy_record.definition_json)
            bars = self._bars(strategy.markets)
            job.progress = 0.10
            target_horizon = int(research_config["target_horizon_days"])
            dataset = DatasetAgent(target_horizon_days=target_horizon).build(bars)
            stored_dataset = self.db.scalar(
                select(DatasetVersion).where(DatasetVersion.version == dataset.version)
            )
            if stored_dataset is None:
                self.db.add(
                    DatasetVersion(
                        version=dataset.version,
                        feature_version=dataset.feature_version,
                        target_horizon_days=dataset.target_horizon_days,
                        row_count=len(dataset.targets),
                        start_date=min(dataset.dates) if dataset.dates else None,
                        end_date=max(dataset.dates) if dataset.dates else None,
                        quality_json=dataset.quality,
                    )
                )
            job.progress = 0.25
            candidate_model = TrainingAgent().train(dataset)
            model_version = (
                self.db.scalar(
                    select(func.max(ModelRecord.version)).where(
                        ModelRecord.model_key == "direction-logistic"
                    )
                )
                or 0
            ) + 1
            model_record = ModelRecord(
                model_key="direction-logistic",
                version=model_version,
                dataset_version=dataset.version,
                feature_version=dataset.feature_version,
                target_horizon_days=dataset.target_horizon_days,
                training_start=min(dataset.dates[: int(len(dataset.dates) * 0.8)])
                if dataset.dates
                else None,
                training_end=dataset.dates[max(0, int(len(dataset.dates) * 0.8) - 1)]
                if dataset.dates
                else None,
                validation_start=dataset.dates[int(len(dataset.dates) * 0.8)]
                if len(dataset.dates) > 1
                else None,
                validation_end=max(dataset.dates) if dataset.dates else None,
                metrics_json=candidate_model.metrics,
                baseline_accuracy=candidate_model.baseline_accuracy,
                artifact_json={
                    "algorithm": "numpy_logistic_regression",
                    "weights": candidate_model.weights,
                    "intercept": candidate_model.intercept,
                    "feature_names": candidate_model.feature_names,
                    "feature_importance": candidate_model.feature_importance,
                    "means": [0.0 for _ in candidate_model.feature_names],
                    "scales": [1.0 for _ in candidate_model.feature_names],
                },
                status=candidate_model.status,
                model_scope=strategy.strategy_horizon.value,
            )
            self.db.add(model_record)
            job.progress = 0.40
            loop = AutomatedResearchLoop().run(bars, strategy)
            for preset, result in loop.period_results.items():
                self.db.add(
                    BacktestRun(
                        strategy_id=strategy_record.id,
                        preset=preset,
                        start_date=result.daily_nav[0].date if result.daily_nav else datetime.now(UTC).date(),
                        end_date=result.daily_nav[-1].date if result.daily_nav else datetime.now(UTC).date(),
                        engine_version="futureco-event-backtest-v1",
                        assumptions_json=result.assumptions,
                        metrics_json=asdict(result.metrics),
                        status=result.status,
                        anomaly_reasons=list(result.anomaly_reasons),
                    )
                )
            job.progress = 0.75
            optimized = OptimizerAgent().optimize(bars, strategy)
            promoted_strategy_id = None
            if optimized and loop.decision.passed:
                top = optimized[0]
                new_record = StrategyRegistryService(self.db).create(
                    strategy_record.strategy_key,
                    top.strategy,
                    created_by="OPTIMIZER_AGENT",
                    parent_strategy_version=strategy_record.version,
                    status="PAPER_CANDIDATE",
                )
                new_record.role = "CHALLENGER"
                new_record.backtest_score = top.score
                new_record.walk_forward_score = loop.walk_forward.score
                promoted_strategy_id = new_record.id
            self.db.add(
                ResearchResult(
                    strategy_id=promoted_strategy_id or strategy_record.id,
                    model_id=model_record.id,
                    result_type="AUTOMATED_RESEARCH_LOOP",
                    status=loop.decision.status,
                    score=loop.decision.score,
                    details_json={
                        "reasons": loop.decision.reasons,
                        "components": loop.decision.components,
                        "cost_stress_returns": loop.cost_stress_returns,
                        "walk_forward_score": loop.walk_forward.score,
                        "early_stopped_at": loop.early_stopped_at,
                    },
                )
            )
            champion_service = ChampionService(self.db)
            for active_champion in self.db.scalars(select(StrategyRecord).where(
                StrategyRecord.status == "PAPER_ACTIVE",
                StrategyRecord.role == "CHAMPION",
            )).all():
                champion_service.degrade_and_rollback(active_champion)
            for challenger in self.db.scalars(select(StrategyRecord).where(
                StrategyRecord.role.in_(["CHALLENGER", "EXPLORATION"]),
                StrategyRecord.status.in_(["PAPER_CANDIDATE", "PAPER_CHALLENGER"]),
            )).all():
                champion_service.promote(challenger)
            if self.runtime_profile == "HYBRID_RESEARCH":
                cursor = self.db.get(SyncCursor, "research-results")
                if cursor is None:
                    cursor = SyncCursor(
                        stream_name="research-results", cursor_value="0", pending_payloads=[]
                    )
                    self.db.add(cursor)
                cursor.pending_payloads = [
                    *cursor.pending_payloads,
                    {
                        "strategy_id": promoted_strategy_id or strategy_record.id,
                        "model_id": model_record.id,
                        "status": loop.decision.status,
                        "score": loop.decision.score,
                        "details": {
                            "reasons": loop.decision.reasons,
                            "walk_forward_score": loop.walk_forward.score,
                        },
                    },
                ]
            job.progress = 1.0
            job.status = "SUCCEEDED"
            job.finished_at = self._now()
            job.result_json = {
                "research_run_id": f"research:{job.id}",
                "dataset_version": dataset.version,
                "feature_version": dataset.feature_version,
                "strategy_id": strategy_record.id,
                "strategy_version": strategy_record.version,
                "model_id": model_record.id,
                "model_version": model_record.version,
                "model_status": model_record.status,
                "decision": loop.decision.status,
                "candidate_strategy_id": promoted_strategy_id,
                "config_hash": config_hash,
                "code_version": os.getenv("FUTURECO_CODE_VERSION", "UNVERSIONED"),
                "random_seed": 0,
                "dataset_quality": dataset.quality,
            }
            for item in queued:
                item.status = "COMPLETED"
            self._state("IDLE")
            self.db.commit()
            return job
        except Exception as exc:
            self.db.rollback()
            failed = self.db.get(JobRun, job.id)
            if failed is None:
                failed = JobRun(id=job.id, job_type="AUTOMATED_RESEARCH")
                self.db.add(failed)
            failed.status = "FAILED"
            failed.finished_at = self._now()
            failed.error_code = "RESEARCH_FAILED"
            failed.error_message = str(exc)[:1000]
            for item in self.db.scalars(select(ResearchQueue).where(
                ResearchQueue.status == "RUNNING"
            )).all():
                item.status = "RETRY" if item.attempts < 3 else "FAILED"
            self._state("ERROR", str(exc))
            self.db.commit()
            return failed

    def _bars(self, markets: list[str]) -> dict[str, list[MarketBar]]:
        rows = self.db.execute(
            select(Instrument, DailyBar)
            .join(DailyBar, DailyBar.instrument_id == Instrument.id)
            .where(Instrument.market.in_(markets), Instrument.is_active.is_(True))
            .order_by(Instrument.symbol, DailyBar.trading_date)
        ).all()
        result: dict[str, list[MarketBar]] = {}
        for instrument, bar in rows:
            key = f"{instrument.market}:{instrument.symbol}"
            result.setdefault(key, []).append(
                MarketBar(
                    symbol=instrument.symbol,
                    market=instrument.market,
                    trading_date=bar.trading_date,
                    open=bar.open,
                    high=bar.high,
                    low=bar.low,
                    close=bar.close,
                    adjusted_close=bar.adjusted_close,
                    volume=bar.volume,
                    is_final=bar.is_final,
                )
            )
        return result

    def _strategy(self, strategy_id: int | None) -> StrategyRecord | None:
        if strategy_id:
            return self.db.get(StrategyRecord, strategy_id)
        return self.db.scalar(
            select(StrategyRecord)
            .where(StrategyRecord.status.in_(["DRAFT", "PAPER_CANDIDATE", "PAPER_ACTIVE"]))
            .order_by(StrategyRecord.created_at.desc())
            .limit(1)
        )

    def _state(self, status: str, error: str | None = None) -> None:
        state = self.db.get(AgentState, self.name)
        if state is None:
            state = AgentState(agent_name=self.name, runtime_profile=self.runtime_profile)
            self.db.add(state)
        state.status = status
        state.last_error = error
        state.heartbeat_at = self._now()
        if status == "RESEARCHING":
            state.last_started_at = self._now()
        if status in {"IDLE", "ERROR"}:
            state.last_finished_at = self._now()

    @staticmethod
    def _now() -> datetime:
        return datetime.now(UTC).replace(tzinfo=None)
