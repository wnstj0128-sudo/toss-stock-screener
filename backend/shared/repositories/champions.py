from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.database.models import PaperTradeOutcome, StrategyPromotion, StrategyRecord
from shared.config import load_json_config


@dataclass(frozen=True, slots=True)
class PromotionDecision:
    allowed: bool
    code: str
    sample_count: int
    expectancy: float
    profit_factor: float


class ChampionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.config = load_json_config("promotion")

    def performance(self, strategy_id: int) -> PromotionDecision:
        outcomes = list(self.db.scalars(select(PaperTradeOutcome).where(
            PaperTradeOutcome.strategy_id == strategy_id,
            PaperTradeOutcome.data_environment == "REAL_MARKET",
        )).all())
        returns = [item.net_return_pct for item in outcomes]
        wins = sum(value for value in returns if value > 0)
        losses = abs(sum(value for value in returns if value < 0))
        expectancy = sum(returns) / len(returns) if returns else 0.0
        factor = wins / losses if losses else (999.0 if wins else 0.0)
        allowed = (
            len(returns) >= int(self.config["minimum_paper_sample"])
            and expectancy > 0
            and factor >= float(self.config["minimum_profit_factor"])
        )
        return PromotionDecision(allowed, "GATES_PASSED" if allowed else "GATES_NOT_PASSED",
                                 len(returns), expectancy, factor)

    def promote(self, challenger: StrategyRecord) -> PromotionDecision:
        decision = self.performance(challenger.id)
        if not decision.allowed or challenger.role not in {"CHALLENGER", "EXPLORATION"}:
            return decision
        champion = self.db.scalar(select(StrategyRecord).where(
            StrategyRecord.strategy_key == challenger.strategy_key,
            StrategyRecord.role == "CHAMPION", StrategyRecord.status == "PAPER_ACTIVE",
        ))
        latest_promotion = self.db.scalar(select(StrategyPromotion).where(
            StrategyPromotion.strategy_key == challenger.strategy_key
        ).order_by(StrategyPromotion.created_at.desc()).limit(1))
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(
            hours=float(self.config["promotion_cooldown_hours"])
        )
        if latest_promotion and latest_promotion.created_at >= cutoff:
            return PromotionDecision(
                False, "PROMOTION_COOLDOWN", decision.sample_count,
                decision.expectancy, decision.profit_factor,
            )
        if champion:
            champion_decision = self.performance(champion.id)
            margin = float(self.config["minimum_improvement_margin"])
            if decision.expectancy <= champion_decision.expectancy + margin:
                return PromotionDecision(
                    False, "IMPROVEMENT_MARGIN_NOT_MET", decision.sample_count,
                    decision.expectancy, decision.profit_factor,
                )
        if champion:
            champion.status = "RETIRED"
            champion.role = "PREVIOUS_CHAMPION"
        challenger.previous_champion_id = champion.id if champion else None
        challenger.role = "CHAMPION"
        challenger.status = "PAPER_ACTIVE"
        challenger.activated_at = datetime.now(UTC).replace(tzinfo=None)
        self.db.add(StrategyPromotion(
            strategy_key=challenger.strategy_key,
            previous_strategy_id=champion.id if champion else None,
            new_strategy_id=challenger.id, action="PROMOTE", reason=decision.code,
            metrics_json={"sample_count": decision.sample_count,
                          "expectancy": decision.expectancy,
                          "profit_factor": decision.profit_factor},
        ))
        self.db.flush()
        return decision

    def degrade_and_rollback(self, champion: StrategyRecord) -> PromotionDecision:
        decision = self.performance(champion.id)
        if decision.sample_count < 20 or (decision.expectancy >= 0 and decision.profit_factor >= 1.0):
            return decision
        previous = self.db.get(StrategyRecord, champion.previous_champion_id) \
            if champion.previous_champion_id else None
        champion.status = "DEGRADED"
        champion.role = "DEGRADED"
        champion.degraded_at = datetime.now(UTC).replace(tzinfo=None)
        if previous:
            previous.status = "PAPER_ACTIVE"
            previous.role = "CHAMPION"
            previous.activated_at = datetime.now(UTC).replace(tzinfo=None)
        self.db.add(StrategyPromotion(
            strategy_key=champion.strategy_key, previous_strategy_id=champion.id,
            new_strategy_id=previous.id if previous else None, action="ROLLBACK",
            reason="CHAMPION_DEGRADATION_GATE",
            metrics_json={"sample_count": decision.sample_count,
                          "expectancy": decision.expectancy,
                          "profit_factor": decision.profit_factor},
        ))
        self.db.flush()
        return decision
