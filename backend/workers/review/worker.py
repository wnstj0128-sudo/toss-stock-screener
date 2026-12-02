from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.infrastructure.database.models import (
    AgentState,
    AppSetting,
    CandidateDecision,
    CandidateFutureOutcome,
    DatasetVersion,
    PaperOrder,
    PaperPosition,
    PaperTradeOutcome,
    ResearchQueue,
    ResearchResult,
)
from shared.events import EventPublisher


@dataclass(frozen=True, slots=True)
class DailyReviewResult:
    market: str
    trading_date: str
    status: str
    filled_orders: int
    closed_trades: int
    win_rate: float
    average_return: float
    open_positions: int
    no_trade_count: int = 0
    false_negative_count: int = 0
    false_positive_count: int = 0
    average_mfe: float = 0.0
    average_mae: float = 0.0
    no_trade_reasons: dict[str, int] = field(default_factory=dict)
    sell_reasons: dict[str, int] = field(default_factory=dict)
    candidate_rank_performance: dict[str, float] = field(default_factory=dict)
    research_queued: bool = False
    wins: int = 0
    losses: int = 0
    net_pnl: float = 0.0
    best_trade_return: float | None = None
    worst_trade_return: float | None = None
    strategy_performance: dict[str, float] = field(default_factory=dict)
    market_regime_performance: dict[str, float] = field(default_factory=dict)
    time_of_day_performance: dict[str, float] = field(default_factory=dict)
    decision_dataset_version: str | None = None


class DailyMarketReviewWorker:
    name = "DAILY_REVIEW_WORKER"

    def __init__(self, db: Session, runtime_profile: str) -> None:
        self.db = db
        self.runtime_profile = runtime_profile
        self.events = EventPublisher(db, runtime_profile)

    def run(self, market: str, timezone: str, now: datetime | None = None) -> DailyReviewResult:
        current = now or datetime.now(UTC)
        zone = ZoneInfo(timezone)
        local_date = current.astimezone(zone).date()
        key = f"daily_review:{market}:{local_date.isoformat()}"
        existing = self.db.get(AppSetting, key)
        if existing:
            defaults = asdict(DailyReviewResult(
                market=market, trading_date=local_date.isoformat(), status="COMPLETED",
                filled_orders=0, closed_trades=0, win_rate=0.0, average_return=0.0,
                open_positions=0,
            ))
            return DailyReviewResult(**{**defaults, **existing.value_json})

        start_local = datetime.combine(local_date, time.min, tzinfo=zone)
        end_local = start_local + timedelta(days=1)
        start_utc = start_local.astimezone(UTC).replace(tzinfo=None)
        end_utc = end_local.astimezone(UTC).replace(tzinfo=None)
        orders = list(self.db.scalars(select(PaperOrder).where(
            PaperOrder.market == market,
            PaperOrder.created_at >= start_utc,
            PaperOrder.created_at < end_utc,
            PaperOrder.status == "FILLED",
            PaperOrder.data_environment == "REAL_MARKET",
        )).all())
        outcomes = list(self.db.scalars(select(PaperTradeOutcome).where(
            PaperTradeOutcome.market == market,
            PaperTradeOutcome.exit_at >= start_utc,
            PaperTradeOutcome.exit_at < end_utc,
            PaperTradeOutcome.data_environment == "REAL_MARKET",
        )).all())
        decisions = list(self.db.scalars(select(CandidateDecision).where(
            CandidateDecision.market == market,
            CandidateDecision.decision_at >= start_utc,
            CandidateDecision.decision_at < end_utc,
            CandidateDecision.data_environment == "REAL_MARKET",
        )).all())
        decision_outcomes = list(self.db.execute(
            select(CandidateDecision, CandidateFutureOutcome)
            .join(
                CandidateFutureOutcome,
                CandidateFutureOutcome.candidate_decision_id == CandidateDecision.id,
            )
            .where(
                CandidateDecision.market == market,
                CandidateDecision.decision_at >= start_utc,
                CandidateDecision.decision_at < end_utc,
                CandidateDecision.data_environment == "REAL_MARKET",
                CandidateFutureOutcome.data_environment == "REAL_MARKET",
            )
        ).all())
        open_positions = self.db.scalar(select(func.count()).select_from(PaperPosition).where(
            PaperPosition.market == market,
            PaperPosition.status == "OPEN",
            PaperPosition.data_environment == "REAL_MARKET",
        )) or 0

        wins = sum(1 for item in outcomes if item.net_return_pct > 0)
        win_rate = wins / len(outcomes) if outcomes else 0.0
        average_return = self._average([item.net_return_pct for item in outcomes])
        no_trade_reasons = Counter(
            item.decision_reason for item in decisions if item.decision == "NO_TRADE"
        )
        sell_reasons = Counter(item.exit_reason for item in outcomes)
        rank_values: dict[str, list[float]] = {}
        for decision, future in decision_outcomes:
            if decision.candidate_rank is None or future.return_30m is None:
                continue
            rank_values.setdefault(str(decision.candidate_rank), []).append(future.return_30m)
        rank_performance = {
            rank: self._average(values) for rank, values in sorted(rank_values.items())
        }
        strategy_values: dict[str, list[float]] = {}
        regime_values: dict[str, list[float]] = {}
        time_values: dict[str, list[float]] = {}
        for item in outcomes:
            strategy_values.setdefault(str(item.strategy_id or "UNASSIGNED"), []).append(
                item.net_return_pct
            )
            regime_values.setdefault(item.market_regime or "UNKNOWN", []).append(
                item.net_return_pct
            )
            time_values.setdefault(self._time_bucket(item.entry_at, zone), []).append(
                item.net_return_pct
            )
        false_negative_count = sum(
            1 for _, item in decision_outcomes if item.classification == "FALSE_NEGATIVE"
        )
        false_positive_count = sum(
            1 for _, item in decision_outcomes if item.classification == "FALSE_POSITIVE"
        )
        dataset_version = self._decision_dataset_version(
            market, local_date, decisions, decision_outcomes, start_local.date(),
        )
        if dataset_version:
            for item in outcomes:
                item.dataset_version = dataset_version
        research_queue = self.db.scalar(select(ResearchQueue).where(
            ResearchQueue.market == market,
            ResearchQueue.research_date == local_date,
            ResearchQueue.research_type == "POST_MARKET_DECISION_REVIEW",
        ))
        queue_payload = {
                "review_key": key,
                "false_negative_count": false_negative_count,
                "false_positive_count": false_positive_count,
                "no_trade_reasons": dict(no_trade_reasons),
                "sell_reasons": dict(sell_reasons),
                "decision_dataset_version": dataset_version,
        }
        if research_queue is None:
            research_queue = ResearchQueue(
                market=market,
                research_date=local_date,
                research_type="POST_MARKET_DECISION_REVIEW",
                status="QUEUED",
                payload_json=queue_payload,
            )
            self.db.add(research_queue)
        else:
            research_queue.payload_json = queue_payload
        result = DailyReviewResult(
            market=market,
            trading_date=local_date.isoformat(),
            status="COMPLETED",
            filled_orders=len(orders),
            closed_trades=len(outcomes),
            win_rate=win_rate,
            average_return=average_return,
            open_positions=int(open_positions),
            no_trade_count=sum(no_trade_reasons.values()),
            false_negative_count=false_negative_count,
            false_positive_count=false_positive_count,
            average_mfe=self._average([item.mfe for item in outcomes]),
            average_mae=self._average([item.mae for item in outcomes]),
            no_trade_reasons=dict(no_trade_reasons),
            sell_reasons=dict(sell_reasons),
            candidate_rank_performance=rank_performance,
            research_queued=True,
            wins=wins,
            losses=len(outcomes) - wins,
            net_pnl=sum(item.net_pnl for item in outcomes),
            best_trade_return=max((item.net_return_pct for item in outcomes), default=None),
            worst_trade_return=min((item.net_return_pct for item in outcomes), default=None),
            strategy_performance={key: self._average(value)
                                  for key, value in strategy_values.items()},
            market_regime_performance={key: self._average(value)
                                       for key, value in regime_values.items()},
            time_of_day_performance={key: self._average(value)
                                     for key, value in time_values.items()},
            decision_dataset_version=dataset_version,
        )
        reason = (
            f"{market} market review: {len(orders)} PAPER fills, {len(outcomes)} closed trades, "
            f"{sum(no_trade_reasons.values())} NO_TRADE decisions, "
            f"{false_negative_count} false negatives and {false_positive_count} false positives."
        )
        result_data = asdict(result)
        self.db.add(ResearchResult(
            result_type="DAILY_MARKET_REVIEW",
            status="COMPLETED",
            score=average_return,
            details_json={**result_data, "reasons": [reason]},
        ))
        self.db.add(AppSetting(
            key=key,
            value_json=result_data,
            updated_at=datetime.now(UTC).replace(tzinfo=None),
        ))
        self.events.publish(
            "DAILY_REVIEW_COMPLETED",
            agent=f"{self.name}_{market}",
            market=market,
            payload={**result_data, "reason": reason},
        )
        self.events.publish(
            "RESEARCH_QUEUED",
            agent=f"{self.name}_{market}",
            market=market,
            payload={"research_date": local_date.isoformat(),
                     "research_type": research_queue.research_type},
        )
        self._save_state(result, current)
        self.db.commit()
        return result

    @staticmethod
    def _average(values: list[float]) -> float:
        return sum(values) / len(values) if values else 0.0

    def _decision_dataset_version(
        self,
        market: str,
        local_date: object,
        decisions: list[CandidateDecision],
        outcomes: list[tuple[CandidateDecision, CandidateFutureOutcome]],
        start_date: object,
    ) -> str | None:
        if not decisions:
            return None
        last_outcome_id = max((future.id for _, future in outcomes), default=0)
        fingerprint = f"{market}:{local_date}:{len(decisions)}:{len(outcomes)}:{last_outcome_id}"
        version = f"decision-{hashlib.sha256(fingerprint.encode()).hexdigest()[:16]}"
        existing = self.db.scalar(select(DatasetVersion).where(
            DatasetVersion.version == version
        ))
        if existing is None:
            self.db.add(DatasetVersion(
                version=version,
                feature_version="decision-quality-v1",
                target_horizon_days=0,
                row_count=len(decisions),
                start_date=start_date,
                end_date=start_date,
                quality_json={
                    "market": market,
                    "data_environment": "REAL_MARKET",
                    "completed_future_outcomes": len(outcomes),
                    "decision_rows": len(decisions),
                    "status": "VALID" if len(outcomes) >= 20 else "SAMPLE_LOW",
                },
            ))
        return version

    @staticmethod
    def _time_bucket(entry_at: datetime, zone: ZoneInfo) -> str:
        local = entry_at.replace(tzinfo=UTC).astimezone(zone).time()
        minutes = local.hour * 60 + local.minute
        if minutes < 9 * 60 + 15:
            return "OPEN~09:15"
        if minutes < 9 * 60 + 30:
            return "09:15~09:30"
        if minutes < 10 * 60:
            return "09:30~10:00"
        if minutes < 11 * 60:
            return "10:00~11:00"
        if minutes < 13 * 60:
            return "11:00~13:00"
        if minutes < 14 * 60:
            return "13:00~14:00"
        return "14:00~CLOSE"

    def _save_state(self, result: DailyReviewResult, current: datetime) -> None:
        state_name = f"{self.name}_{result.market}"
        state = self.db.get(AgentState, state_name)
        if state is None:
            state = AgentState(agent_name=state_name, runtime_profile=self.runtime_profile)
            self.db.add(state)
        now = current.astimezone(UTC).replace(tzinfo=None)
        state.status = result.status
        state.heartbeat_at = now
        state.last_started_at = now
        state.last_finished_at = now
        state.last_error = None
        state.details_json = json.loads(json.dumps(asdict(result)))
