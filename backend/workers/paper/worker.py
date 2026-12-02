from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.inference import AIInferenceAgent
from agents.market import MarketAgent
from app.domain.schemas.screener import ScreenerRequest
from app.domain.services.screener_service import ScreenerService
from app.infrastructure.database.models import (
    AgentState,
    CandidateDecision,
    DailyBar,
    Instrument,
    MarketCandidate,
    PaperPosition,
    PositionSnapshot,
    SignalRecord,
    StrategyRecord,
)
from shared.events import EventPublisher
from shared.market_hours import (
    allows_regular_orders,
    market_session,
    minutes_until_regular_close,
)
from shared.repositories.paper_ledger import PaperLedger
from shared.repositories.registries import StrategyRegistryService
from shared.schemas import (
    DataEnvironment,
    MarketQuote,
    OrderSide,
    PaperOrderRequest,
    SellReason,
    SignalAction,
    StrategyDefinition,
)
from shared.strategy_engine import StrategyEvaluator


@dataclass(frozen=True, slots=True)
class PaperCycleResult:
    status: str
    strategies_evaluated: int
    candidates: int
    signals: int
    filled_orders: int
    blocked_orders: int
    exits: int
    details: dict[str, object]


@dataclass(frozen=True, slots=True)
class _PaperCandidate:
    instrument_id: int
    market: str
    symbol: str
    current_price: float
    data_date: date
    candidate_id: int
    candidate_rank: int | None
    candidate_type: str
    candidate_score: float | None


class PaperTradingWorker:
    """A real repeatable cycle. APScheduler invokes this only on operational profiles."""

    name = "PAPER_TRADING_WORKER"

    def __init__(
        self,
        db: Session,
        runtime_profile: str,
        operational_api_url: str = "",
        pnl_stream_seconds: int = 10,
    ):
        self.db = db
        self.runtime_profile = runtime_profile
        self.ledger = PaperLedger(db, runtime_profile=runtime_profile)
        self.evaluator = StrategyEvaluator()
        self.inference = AIInferenceAgent()
        self.market_agent = MarketAgent()
        self.events = EventPublisher(db, runtime_profile)
        self.operational_api_url = operational_api_url
        self.pnl_stream_seconds = max(3, pnl_stream_seconds)

    def run_cycle(
        self,
        *,
        now: datetime | None = None,
        allow_closed_market: bool = False,
        monitor_positions: bool = True,
    ) -> PaperCycleResult:
        current = now or datetime.now(UTC)
        state = self._set_state("SCANNING", started=current)
        self.ledger.ensure_accounts()
        active = StrategyRegistryService(self.db).active()
        exploration = list(self.db.scalars(select(StrategyRecord).where(
            StrategyRecord.role.in_(["CHALLENGER", "EXPLORATION"]),
            StrategyRecord.status.in_(["PAPER_CANDIDATE", "PAPER_CHALLENGER"]),
        )).all())
        active = [*active, *[item for item in exploration if item.id not in {row.id for row in active}]]
        if not active:
            result = PaperCycleResult("IDLE", 0, 0, 0, 0, 0, 0, {"reason": "NO_ACTIVE_STRATEGY"})
            self._finish(state, result, current)
            self.db.commit()
            return result
        filled = blocked = exits = signals = candidates = 0
        stale_symbols: list[str] = []
        try:
            if monitor_positions:
                exits += self._monitor_positions(active, current, allow_closed_market)
            for record in active:
                account_type = (
                    "EXPLORATION" if record.role in {"CHALLENGER", "EXPLORATION"}
                    else "CHAMPION"
                )
                account = self.ledger.ensure_account(account_type)
                strategy = StrategyDefinition.model_validate(record.definition_json)
                request = ScreenerRequest.model_validate(
                    {
                        "markets": strategy.markets,
                        "logic": strategy.logic,
                        "conditions": strategy.conditions,
                        "groups": strategy.groups,
                        "page": 1,
                        "page_size": 100,
                    }
                )
                if self.operational_api_url:
                    live_quotes = self._quotes([])
                    watched = list(live_quotes)
                    eligible: set[str] = set()
                    for market in strategy.markets:
                        local_date = market_session(market, current).local_time.date()
                        market_candidates = set(self.db.scalars(select(
                            MarketCandidate.symbol
                        ).where(
                            MarketCandidate.market == market,
                            MarketCandidate.candidate_date == local_date,
                        )).all())
                        eligible.update(market_candidates or {
                            symbol for symbol, quote in live_quotes.items()
                            if quote.get("market") == market
                        })
                    instruments = list(self.db.scalars(
                        select(Instrument).where(
                            Instrument.market.in_(strategy.markets),
                            Instrument.symbol.in_(watched),
                            Instrument.symbol.in_(eligible),
                            Instrument.is_active.is_(True),
                        )
                    ).all()) if watched else []
                    result_items: list[object] = []
                    screener = ScreenerService(self.db)
                    for instrument in instruments:
                        local_date = market_session(instrument.market, current).local_time.date()
                        candidate_row = self.db.scalar(select(MarketCandidate).where(
                            MarketCandidate.market == instrument.market,
                            MarketCandidate.symbol == instrument.symbol,
                            MarketCandidate.candidate_date == local_date,
                        ).order_by(MarketCandidate.rank.asc()).limit(1))
                        if candidate_row is None:
                            candidate_row = self._ensure_intraday_candidate(
                                instrument, local_date
                            )
                        snapshot = screener._snapshot(instrument)
                        if snapshot is None:
                            self._record_decision(
                                candidate_row, record, strategy, current,
                                "NO_TRADE", "DATA_UNAVAILABLE",
                                live_quotes.get(instrument.symbol), None,
                            )
                            continue
                        result_items.append(_PaperCandidate(
                            instrument_id=instrument.id,
                            market=instrument.market,
                            symbol=instrument.symbol,
                            current_price=float(live_quotes[instrument.symbol]["price"]),
                            data_date=snapshot["data_date"],
                            candidate_id=candidate_row.id,
                            candidate_rank=candidate_row.rank,
                            candidate_type=candidate_row.candidate_type,
                            candidate_score=candidate_row.candidate_score,
                        ))
                else:
                    result = ScreenerService(self.db).run(request)
                    result_items = list(result.items)
                    live_quotes = self._quotes([item.symbol for item in result_items])
                candidates += len(result_items)
                for item in result_items:
                    candidate_id = getattr(item, "candidate_id", None)
                    candidate = self.db.get(MarketCandidate, candidate_id) if candidate_id else None
                    session = market_session(item.market, current)
                    if not allows_regular_orders(session) and not allow_closed_market:
                        continue
                    if self._source_is_stale(item.data_date, current.date()):
                        stale_symbols.append(item.symbol)
                        if candidate:
                            self._record_decision(
                                candidate, record, strategy, current,
                                "NO_TRADE", "STALE_DAILY_DATA",
                                live_quotes.get(item.symbol), None,
                            )
                        continue
                    live_quote = live_quotes.get(item.symbol)
                    if self.operational_api_url and live_quote is None:
                        stale_symbols.append(item.symbol)
                        if candidate:
                            self._record_decision(
                                candidate, record, strategy, current,
                                "NO_TRADE", "STALE_QUOTE", None, None,
                            )
                        continue
                    execution_price = float(
                        live_quote.get("price", item.current_price)
                        if live_quote else item.current_price
                    )
                    observed_at = self._quote_time(live_quote, current)
                    position = self.db.scalar(
                        select(PaperPosition).where(
                            PaperPosition.account_id == account.id,
                            PaperPosition.market == item.market,
                            PaperPosition.symbol == item.symbol,
                            PaperPosition.status == "OPEN",
                        )
                    )
                    snapshot = ScreenerService(self.db)._snapshot(  # shared point-in-time snapshot
                        self.db.get(Instrument, item.instrument_id)
                    )
                    if snapshot is None:
                        if candidate:
                            self._record_decision(
                                candidate, record, strategy, current,
                                "NO_TRADE", "DATA_UNAVAILABLE", live_quote, None,
                            )
                        continue
                    recent_bars = list(self.db.scalars(select(DailyBar).where(
                        DailyBar.instrument_id == item.instrument_id
                    ).order_by(DailyBar.trading_date.desc()).limit(30)).all())
                    assessment = self.market_agent.analyze(
                        [bar.close for bar in reversed(recent_bars)]
                    )
                    action = self.evaluator.evaluate_entry(
                        snapshot, strategy, has_position=position is not None
                    )
                    if action != SignalAction.BUY:
                        if candidate:
                            reason = "DUPLICATE_POSITION" if position else "SIGNAL_SCORE_TOO_LOW"
                            self._record_decision(
                                candidate, record, strategy, current,
                                "NO_TRADE", reason, live_quote, snapshot,
                                market_regime=assessment.market_regime,
                            )
                        continue
                    inference = self.inference.predict(self.db, snapshot, scope=record.category)
                    if (strategy.ai_probability_threshold is not None and
                            (inference.probability is None or
                              inference.probability < strategy.ai_probability_threshold)):
                        if candidate:
                            self._record_decision(
                                candidate, record, strategy, current,
                                "NO_TRADE", "AI_FILTER_FAILED", live_quote, snapshot,
                                ai_probability=inference.probability,
                                market_regime=assessment.market_regime,
                            )
                        continue
                    signal_key = f"{record.id}:{item.market}:{item.symbol}:{item.data_date}:BUY"
                    if self.db.scalar(select(SignalRecord).where(SignalRecord.dedupe_key == signal_key)):
                        if candidate:
                            self._record_decision(
                                candidate, record, strategy, current,
                                "NO_TRADE", "DUPLICATE_SIGNAL", live_quote, snapshot,
                                ai_probability=inference.probability,
                                market_regime=assessment.market_regime,
                            )
                        continue
                    candidate_decision = (
                        self._record_decision(
                            candidate, record, strategy, current,
                            "BUY_PENDING", "STRATEGY_CONDITIONS_MATCHED",
                            live_quote, snapshot,
                            ai_probability=inference.probability,
                            market_regime=assessment.market_regime,
                        ) if candidate else None
                    )
                    decision_id = (
                        f"decision:{candidate_decision.id}"
                        if candidate_decision else f"decision:{signal_key}"
                    )
                    signal = SignalRecord(
                            strategy_id=record.id,
                            model_id=inference.model_id,
                            market=item.market,
                            symbol=item.symbol,
                            action="BUY",
                            signal_at=current.replace(tzinfo=None),
                            market_regime=assessment.market_regime,
                            feature_snapshot=json.loads(json.dumps(snapshot, default=str)),
                            dedupe_key=signal_key,
                            account_type=account_type,
                            signal_score=inference.probability,
                            matched_conditions=strategy.conditions,
                            decision_id=decision_id,
                            trade_id=f"trade:{signal_key}",
                            entry_trigger="STRATEGY_CONDITIONS_MATCHED",
                            candidate_id=candidate_id,
                            strategy_horizon=strategy.strategy_horizon.value,
                            data_environment=(
                                "REAL_MARKET" if self.operational_api_url else "MOCK"
                            ),
                        )
                    self.db.add(signal)
                    self.db.flush()
                    self.events.publish(
                        "SIGNAL_CREATED", agent="STRATEGY_AGENT", market=item.market,
                        symbol=item.symbol, account_type=account_type,
                        strategy_id=record.id, strategy_version=record.version,
                        model_id=inference.model_id, trade_id=signal.trade_id,
                        signal_id=signal.id, decision_id=signal.decision_id,
                        payload={"action": "BUY", "matched_conditions": strategy.conditions,
                                 "ai_status": inference.status,
                                 "ai_probability": inference.probability},
                        candidate_id=candidate_id,
                        strategy_horizon=strategy.strategy_horizon.value,
                        data_environment=(
                            "REAL_MARKET" if self.operational_api_url else "MOCK"
                        ),
                    )
                    signals += 1
                    portfolio = self.ledger.portfolio(account)
                    position_weight = (
                        min(strategy.position_weight, 0.01)
                        if account_type == "EXPLORATION" else strategy.position_weight
                    )
                    amount = min(
                        portfolio.equity * position_weight,
                        self.ledger.risk.limits.max_order_amount,
                        portfolio.cash,
                    )
                    quantity = math.floor(amount / execution_price)
                    if quantity <= 0:
                        blocked += 1
                        if candidate:
                            self._record_decision(
                                candidate, record, strategy, current,
                                "NO_TRADE", "INSUFFICIENT_CASH", live_quote, snapshot,
                            )
                        continue
                    order = PaperOrderRequest(
                        account_id=account.id,
                        strategy_id=record.id,
                        strategy_version=record.version,
                        model_id=inference.model_id,
                        symbol=item.symbol,
                        market=item.market,
                        side=OrderSide.BUY,
                        quantity=quantity,
                        quote=MarketQuote(
                            symbol=item.symbol,
                            market=item.market,
                            price=execution_price,
                            observed_at=observed_at,
                            source=(live_quote or {}).get("source", "operational_market_cache"),
                            delayed=(live_quote or {}).get("freshness") == "stale",
                            freshness=(live_quote or {}).get("freshness"),
                            tradable=True,
                            previous_close=(live_quote or {}).get("previous_close"),
                            currency=(live_quote or {}).get(
                                "currency", "KRW" if item.market == "KR" else "USD"
                            ),
                            data_environment=(
                                DataEnvironment.REAL_MARKET
                                if self.operational_api_url else DataEnvironment.MOCK
                            ),
                        ),
                        idempotency_key=f"paper:{signal_key}",
                        feature_snapshot=json.loads(json.dumps(snapshot, default=str)),
                        market_regime=assessment.market_regime,
                        account_type=account_type,
                        signal_id=signal.id, decision_id=signal.decision_id,
                        trade_id=signal.trade_id, matched_conditions=strategy.conditions,
                        ai_probability=inference.probability,
                        signal_score=inference.probability,
                        entry_reason="STRATEGY_CONDITIONS_MATCHED",
                        session=session.status,
                        signal_at=current,
                        candidate_id=candidate_id,
                        strategy_horizon=strategy.strategy_horizon,
                        data_environment=(
                            DataEnvironment.REAL_MARKET
                            if self.operational_api_url else DataEnvironment.MOCK
                        ),
                        position_currency=(
                            (live_quote or {}).get("currency")
                            or ("KRW" if item.market == "KR" else "USD")
                        ),
                        account_base_currency=account.currency,
                        strategy_state={
                            "stop_price": execution_price * (1 - strategy.stop_loss_pct),
                            "target_price": execution_price * (1 + strategy.take_profit_pct),
                            "allow_overnight": strategy.allow_overnight,
                            "force_exit_before_session_close": (
                                strategy.force_exit_before_session_close
                            ),
                        },
                    )
                    _, decision, fill = self.ledger.submit(order)
                    if decision.allowed and fill:
                        filled += 1
                    else:
                        blocked += 1
            status = "PAUSED" if stale_symbols and not filled else "PAPER_VALIDATING"
            cycle = PaperCycleResult(
                status,
                len(active),
                candidates,
                signals,
                filled,
                blocked,
                exits,
                {"stale_symbols": stale_symbols[:50]},
            )
            self._finish(state, cycle, current)
            self.db.commit()
            return cycle
        except Exception as exc:
            self.db.rollback()
            state = self._set_state("ERROR", error=str(exc))
            self.db.commit()
            raise

    def monitor_positions_only(
        self, *, now: datetime | None = None, allow_closed_market: bool = False
    ) -> PaperCycleResult:
        current = now or datetime.now(UTC)
        state = self._set_state(
            "POSITION_MONITORING", started=current, agent_name="POSITION_MONITOR_WORKER"
        )
        active = StrategyRegistryService(self.db).active()
        try:
            exits = self._monitor_positions(active, current, allow_closed_market)
            result = PaperCycleResult(
                "POSITION_MONITORING", len(active), 0, 0, 0, 0, exits,
                {"monitor_only": True},
            )
            self._finish(state, result, current)
            self.db.commit()
            return result
        except Exception as exc:
            self.db.rollback()
            state = self._set_state(
                "ERROR", error=str(exc), agent_name="POSITION_MONITOR_WORKER"
            )
            self.db.commit()
            raise

    def _monitor_positions(
        self,
        strategies: list[StrategyRecord],
        current: datetime,
        allow_closed_market: bool,
    ) -> int:
        by_id = {item.id: item for item in strategies}
        exits = 0
        positions = list(
            self.db.scalars(
                select(PaperPosition).where(
                    PaperPosition.status == "OPEN"
                )
            ).all()
        )
        live_quotes = self._quotes([item.symbol for item in positions])
        for position in positions:
            record = by_id.get(position.strategy_id)
            if record is None and position.strategy_id is not None:
                record = self.db.get(StrategyRecord, position.strategy_id)
            if record is None:
                continue
            session = market_session(position.market, current)
            if (not allows_regular_orders(session) and not allow_closed_market):
                continue
            instrument = self.db.scalar(
                select(Instrument).where(
                    Instrument.market == position.market, Instrument.symbol == position.symbol
                )
            )
            if instrument is None:
                continue
            live_quote = live_quotes.get(position.symbol)
            if self.operational_api_url and live_quote is None:
                continue
            latest = self.db.scalar(
                select(DailyBar)
                .where(DailyBar.instrument_id == instrument.id)
                .order_by(DailyBar.trading_date.desc())
                .limit(1)
            )
            if latest is None or self._source_is_stale(latest.trading_date, current.date()):
                continue
            current_price = float(
                live_quote.get("price", latest.close) if live_quote else latest.close
            )
            observed_at = self._quote_time(live_quote, current)
            position.last_price = current_price
            position.highest_price = max(position.highest_price, current_price)
            position.lowest_price = min(position.lowest_price, current_price)
            strategy = StrategyDefinition.model_validate(record.definition_json)
            holding_seconds = max(
                0, int((current.replace(tzinfo=None) - position.entry_at).total_seconds())
            )
            self._save_position_snapshot(
                position, current_price, current, live_quote, holding_seconds
            )
            session_exit = (
                strategy.force_exit_before_session_close
                and not strategy.allow_overnight
                and 0 <= minutes_until_regular_close(session)
                <= strategy.session_exit_buffer_minutes
            )
            if session_exit:
                action, reason = SignalAction.EXIT, "SESSION_END_EXIT"
            else:
                action, reason = self.evaluator.evaluate_exit(
                    entry_price=position.average_price,
                    current_price=current_price,
                    holding_days=max(0, (current.date() - position.entry_at.date()).days),
                    holding_seconds=holding_seconds,
                    highest_price=position.highest_price,
                    strategy=strategy,
                )
            if action != SignalAction.EXIT:
                continue
            request = PaperOrderRequest(
                account_id=position.account_id,
                strategy_id=record.id,
                strategy_version=record.version,
                model_id=position.model_id,
                symbol=position.symbol,
                market=position.market,
                side=OrderSide.SELL,
                quantity=position.quantity,
                quote=MarketQuote(
                    symbol=position.symbol,
                    market=position.market,
                    price=current_price,
                    observed_at=observed_at,
                    source=(live_quote or {}).get("source", "operational_market_cache"),
                    delayed=(live_quote or {}).get("freshness") == "stale",
                    freshness=(live_quote or {}).get("freshness"),
                    tradable=True,
                    previous_close=(live_quote or {}).get("previous_close"),
                    currency=(live_quote or {}).get("currency", position.position_currency),
                    data_environment=DataEnvironment(position.data_environment),
                ),
                idempotency_key=f"paper:{record.id}:{position.id}:{current.date()}:SELL:{reason}",
                reason=reason or "STRATEGY_EXIT",
                account_type=position.account_type,
                signal_id=position.signal_id, decision_id=position.decision_id,
                trade_id=position.trade_id, session=position.session,
                candidate_id=position.candidate_id,
                risk_evaluation_id=position.risk_evaluation_id,
                strategy_horizon=position.strategy_horizon,
                data_environment=position.data_environment,
                position_currency=position.position_currency,
                account_base_currency=position.account_base_currency,
                fx_rate=position.fx_rate_at_entry,
                sell_trigger=SellReason(reason or "STRATEGY_INVALIDATED"),
                trigger_value=(
                    position.highest_price if reason == "TRAILING_STOP"
                    else position.stop_price if reason == "STOP_LOSS"
                    else position.target_price if reason == "TAKE_PROFIT"
                    else strategy.session_exit_buffer_minutes if reason == "SESSION_END_EXIT"
                    else holding_seconds
                ),
                current_value=current_price,
                strategy_state={
                    "highest_price": position.highest_price,
                    "lowest_price": position.lowest_price,
                    "stop_price": position.stop_price,
                    "target_price": position.target_price,
                    "holding_seconds": holding_seconds,
                    "market_regime": position.market_regime,
                },
            )
            _, decision, fill = self.ledger.submit(request)
            if decision.allowed and fill:
                exits += 1
        return exits

    def _save_position_snapshot(
        self,
        position: PaperPosition,
        price: float,
        current: datetime,
        quote: dict[str, object] | None,
        holding_seconds: int,
    ) -> None:
        last = self.db.scalar(select(PositionSnapshot).where(
            PositionSnapshot.trade_id == position.trade_id
        ).order_by(PositionSnapshot.observed_at.desc()).limit(1))
        observed = current.replace(tzinfo=None)
        if last and (observed - last.observed_at).total_seconds() < self.pnl_stream_seconds:
            return
        quote_at = self._quote_time(quote, current)
        self.db.add(PositionSnapshot(
            position_id=position.id,
            trade_id=position.trade_id or f"position:{position.id}",
            market=position.market,
            symbol=position.symbol,
            price=price,
            unrealized_pnl_pct=price / position.average_price - 1,
            mfe=position.highest_price / position.average_price - 1,
            mae=position.lowest_price / position.average_price - 1,
            stop_price=position.stop_price,
            target_price=position.target_price,
            holding_seconds=holding_seconds,
            quote_age_ms=round(max(0.0, (current - quote_at).total_seconds()) * 1000),
            observed_at=observed,
        ))

    def _ensure_intraday_candidate(
        self, instrument: Instrument, candidate_date: date
    ) -> MarketCandidate:
        row = MarketCandidate(
            candidate_date=candidate_date,
            market=instrument.market,
            symbol=instrument.symbol,
            stage="INTRADAY",
            candidate_type="EXPLORATION",
            status="CANDIDATE",
            data_environment="REAL_MARKET" if self.operational_api_url else "MOCK",
            features_json={},
        )
        self.db.add(row)
        self.db.flush()
        return row

    def _record_decision(
        self,
        candidate: MarketCandidate,
        record: StrategyRecord,
        strategy: StrategyDefinition,
        current: datetime,
        decision: str,
        reason: str,
        quote: dict[str, object] | None,
        snapshot: dict[str, object] | None,
        *,
        ai_probability: float | None = None,
        market_regime: str = "UNKNOWN",
    ) -> CandidateDecision:
        key = f"{candidate.id}:{record.id}:{candidate.candidate_date.isoformat()}"
        row = self.db.scalar(select(CandidateDecision).where(
            CandidateDecision.decision_key == key
        ))
        previous_reason = row.decision_reason if row else None
        decision_changed = row is None or previous_reason != reason or row.decision != decision
        if row is None:
            row = CandidateDecision(
                decision_key=key,
                candidate_id=candidate.id,
                market=candidate.market,
                symbol=candidate.symbol,
                candidate_date=candidate.candidate_date,
                candidate_rank=candidate.rank,
                candidate_type=candidate.candidate_type,
                strategy_id=record.id,
                strategy_version=record.version,
                strategy_horizon=strategy.strategy_horizon.value,
                decision=decision,
                decision_reason=reason,
            )
            self.db.add(row)
        elif row.decision == "BUY" and decision != "BUY":
            return row
        observed_at = self._quote_time(quote, current)
        row.decision = decision
        row.decision_reason = reason
        if decision_changed:
            row.decision_at = current.replace(tzinfo=None)
            row.price_at_decision = (
                float(quote["price"]) if quote and quote.get("price") else None
            )
            row.quote_provider = str(quote.get("source")) if quote else None
            row.quote_timestamp = observed_at.replace(tzinfo=None) if quote else None
            row.quote_age_ms = round(
                max(0.0, (current - observed_at).total_seconds()) * 1000
            )
        row.candidate_score = candidate.candidate_score or candidate.final_score
        row.signal_score = ai_probability
        row.ai_probability = ai_probability
        row.market_regime = market_regime
        row.matched_conditions = strategy.conditions
        row.feature_snapshot = json.loads(json.dumps(snapshot or {}, default=str))
        row.data_environment = "REAL_MARKET" if self.operational_api_url else "MOCK"
        candidate.status = {
            "BUY_PENDING": "WAITING_RISK",
            "BUY": "PAPER_POSITION",
            "NO_TRADE": "NO_TRADE",
        }.get(decision, decision)
        self.db.flush()
        if decision == "NO_TRADE" and previous_reason != reason:
            self.events.publish(
                "NO_TRADE",
                agent="DECISION_AGENT",
                market=candidate.market,
                symbol=candidate.symbol,
                strategy_id=record.id,
                strategy_version=record.version,
                candidate_id=candidate.id,
                decision_id=f"decision:{row.id}",
                strategy_horizon=strategy.strategy_horizon.value,
                data_environment=row.data_environment,
                payload={
                    "reason": reason,
                    "candidate_rank": candidate.rank,
                    "candidate_score": row.candidate_score,
                    "price_at_decision": row.price_at_decision,
                },
            )
        return row

    @staticmethod
    def _source_is_stale(data_date: date, today: date) -> bool:
        # Weekend allowance; full holiday calendars belong to the configured provider.
        return data_date < today - timedelta(days=4)

    def _quotes(self, symbols: list[str]) -> dict[str, dict[str, object]]:
        if not self.operational_api_url:
            return {}
        try:
            params = {"symbols": ",".join(sorted(set(symbols)))} if symbols else None
            response = httpx.get(
                f"{self.operational_api_url.rstrip('/')}/api/v1/market/quotes",
                params=params,
                timeout=5,
            )
            response.raise_for_status()
            return {
                str(item["symbol"]).upper(): item
                for item in response.json().get("items", [])
                if item.get("symbol") and item.get("price") is not None
            }
        except (httpx.HTTPError, ValueError, TypeError):
            return {}

    @staticmethod
    def _quote_time(
        quote: dict[str, object] | None, fallback: datetime
    ) -> datetime:
        value = quote.get("timestamp") if quote else None
        if not value:
            return fallback
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return fallback

    def _set_state(
        self,
        status: str,
        *,
        started: datetime | None = None,
        error: str | None = None,
        agent_name: str | None = None,
    ) -> AgentState:
        name = agent_name or self.name
        state = self.db.get(AgentState, name)
        if state is None:
            state = AgentState(agent_name=name, runtime_profile=self.runtime_profile)
            self.db.add(state)
        state.status = status
        state.runtime_profile = self.runtime_profile
        state.heartbeat_at = datetime.now(UTC).replace(tzinfo=None)
        state.last_error = error
        if started:
            state.last_started_at = started.replace(tzinfo=None)
        self.db.flush()
        return state

    def _finish(self, state: AgentState, result: PaperCycleResult, at: datetime) -> None:
        state.status = result.status
        state.last_finished_at = at.replace(tzinfo=None)
        state.heartbeat_at = at.replace(tzinfo=None)
        state.details_json = {
            "strategies_evaluated": result.strategies_evaluated,
            "candidates": result.candidates,
            "signals": result.signals,
            "filled_orders": result.filled_orders,
            "blocked_orders": result.blocked_orders,
            "exits": result.exits,
            **result.details,
        }
