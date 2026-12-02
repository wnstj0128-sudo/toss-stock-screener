from __future__ import annotations

from dataclasses import asdict, replace
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from agents.outcome import OutcomeAgent
from app.infrastructure.database.models import (
    AppSetting,
    CandidateDecision,
    MarketCandidate,
    PaperAccount,
    PaperOrder,
    PaperPosition,
    PaperTradeOutcome,
    RiskEvaluation,
)
from shared.config import load_json_config
from shared.events import EventPublisher
from shared.execution import PaperExecutionEngine, PaperFill
from shared.repositories.audit import write_audit
from shared.risk import PortfolioState, RiskDecision, RiskEngine
from shared.schemas import OrderSide, PaperOrderRequest


class PaperLedger:
    def __init__(
        self, db: Session, *, risk: RiskEngine | None = None,
        execution: PaperExecutionEngine | None = None,
        runtime_profile: str = "STANDALONE_LOCAL",
    ) -> None:
        self.db = db
        self.risk = risk or RiskEngine()
        self.execution = execution or PaperExecutionEngine()
        self.outcomes = OutcomeAgent()
        self.events = EventPublisher(db, runtime_profile)

    def ensure_account(self, account_type: str = "CHAMPION") -> PaperAccount:
        account = self.db.scalar(
            select(PaperAccount).where(PaperAccount.account_type == account_type).order_by(PaperAccount.id)
        )
        if account is None:
            exploration = account_type == "EXPLORATION"
            cash = 10_000_000.0 if exploration else 100_000_000.0
            account = PaperAccount(
                name="Exploration PAPER" if exploration else "Champion PAPER",
                account_type=account_type, initial_cash=cash, cash=cash,
            )
            self.db.add(account)
            self.db.flush()
        return account

    def ensure_accounts(self) -> tuple[PaperAccount, PaperAccount]:
        return self.ensure_account("CHAMPION"), self.ensure_account("EXPLORATION")

    def portfolio(self, account: PaperAccount) -> PortfolioState:
        positions = list(self.db.scalars(select(PaperPosition).where(
            PaperPosition.account_id == account.id, PaperPosition.status == "OPEN"
        )).all())
        invested = sum(item.quantity * item.last_price for item in positions)
        today = datetime.now(UTC).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
        daily_orders = self.db.scalar(select(func.count()).select_from(PaperOrder).where(
            PaperOrder.account_id == account.id, PaperOrder.created_at >= today
        )) or 0
        realized_today = self.db.scalar(select(func.sum(PaperTradeOutcome.net_pnl)).where(
            PaperTradeOutcome.account_id == account.id, PaperTradeOutcome.exit_at >= today
        )) or 0.0
        emergency = self.db.get(AppSetting, "paper_emergency_stop")
        return PortfolioState(
            equity=account.cash + invested, cash=account.cash, invested_amount=invested,
            open_symbols={item.symbol for item in positions}, daily_orders=daily_orders,
            daily_pnl=realized_today,
            emergency_stop=bool(emergency and emergency.value_json.get("enabled")),
        )

    def submit(self, request: PaperOrderRequest) -> tuple[PaperOrder, RiskDecision, PaperFill | None]:
        account = self.db.get(PaperAccount, request.account_id)
        if account is None or account.status != "ACTIVE":
            return self._rejected_stub(request, "ACCOUNT_NOT_ACTIVE")
        request.account_type = account.account_type
        existing = self.db.scalar(select(PaperOrder).where(
            PaperOrder.idempotency_key == request.idempotency_key
        ))
        if existing:
            return existing, RiskDecision(False, "DUPLICATE_ORDER", "중복 PAPER 주문"), None

        position = None
        if request.side == OrderSide.SELL:
            position = self.db.scalar(select(PaperPosition).where(
                PaperPosition.account_id == account.id, PaperPosition.market == request.market,
                PaperPosition.symbol == request.symbol, PaperPosition.status == "OPEN",
            ))
            if position is None or request.quantity > position.quantity + 1e-9:
                raise ValueError("보유 수량을 초과한 PAPER 매도입니다")
            request.trade_id = request.trade_id or position.trade_id
            request.signal_id = request.signal_id or position.signal_id
            request.decision_id = request.decision_id or position.decision_id
            request.strategy_version = request.strategy_version or position.strategy_version
        else:
            request.trade_id = request.trade_id or str(uuid4())
            request.decision_id = request.decision_id or str(uuid4())

        risk_engine = self.risk
        if account.account_type == "EXPLORATION":
            values = load_json_config("exploration")
            risk_engine = RiskEngine(replace(
                self.risk.limits,
                max_position_weight=float(values["max_position_weight"]),
                max_invested_weight=float(values["max_invested_weight"]),
                max_positions=int(values["max_positions"]),
                max_daily_orders=int(values["max_daily_orders"]),
                max_daily_loss_pct=float(values["max_daily_loss_pct"]),
                max_order_amount=float(values["max_order_amount"]),
            ))
        decision = risk_engine.evaluate(
            request, self.portfolio(account), previous_price=request.quote.previous_close
        )
        request.risk_result = asdict(decision)
        request.risk_evaluation_id = (
            str(uuid4()) if request.side == OrderSide.SELL
            else request.risk_evaluation_id or str(uuid4())
        )
        self.db.add(RiskEvaluation(
            id=request.risk_evaluation_id,
            candidate_id=request.candidate_id,
            decision_id=request.decision_id,
            trade_id=request.trade_id,
            market=request.market,
            symbol=request.symbol,
            allowed=decision.allowed,
            code=decision.code,
            result_json=asdict(decision),
            data_environment=request.data_environment.value,
        ))
        candidate_decision = None
        if request.candidate_id and request.side == OrderSide.BUY:
            candidate_decision = self.db.scalar(select(CandidateDecision).where(
                CandidateDecision.candidate_id == request.candidate_id,
                CandidateDecision.strategy_id == request.strategy_id,
            ).order_by(CandidateDecision.id.desc()).limit(1))
            if candidate_decision:
                candidate_decision.risk_status = decision.code
                candidate_decision.risk_evaluation_id = request.risk_evaluation_id
                candidate_decision.trade_id = request.trade_id
                candidate_decision.signal_id = request.signal_id
                candidate_decision.decision = "BUY" if decision.allowed else "NO_TRADE"
                candidate_decision.decision_reason = (
                    "ALL_GATES_PASSED" if decision.allowed else decision.code
                )
            candidate = self.db.get(MarketCandidate, request.candidate_id)
            if candidate:
                candidate.status = "PAPER_POSITION" if decision.allowed else "RISK_REJECTED"
        self.events.publish(
            "RISK_APPROVED" if decision.allowed else "RISK_BLOCKED", agent="RISK_AGENT",
            market=request.market, symbol=request.symbol, account_type=account.account_type,
            strategy_id=request.strategy_id, strategy_version=request.strategy_version,
            model_id=request.model_id, trade_id=request.trade_id, signal_id=request.signal_id,
            decision_id=request.decision_id, payload=asdict(decision),
            candidate_id=request.candidate_id,
            risk_evaluation_id=request.risk_evaluation_id,
            strategy_horizon=request.strategy_horizon.value,
            data_environment=request.data_environment.value,
        )
        if not decision.allowed:
            order = self._persist_order(request, None, "REJECTED", decision.code)
            write_audit(self.db, "PAPER_ORDER_BLOCKED", decision.reason, severity="WARNING",
                        metadata={"code": decision.code, "symbol": request.symbol})
            return order, decision, None

        fill = self.execution.execute(request)
        order = self._persist_order(request, fill, "FILLED", request.reason)
        account.cash += fill.net_cash_change
        if request.side == OrderSide.BUY:
            self._open_position(account, request, fill)
            self.events.publish(
                "PAPER_BUY", agent="PAPER_EXECUTION_AGENT", market=request.market,
                symbol=request.symbol, account_type=account.account_type,
                strategy_id=request.strategy_id, strategy_version=request.strategy_version,
                model_id=request.model_id, trade_id=request.trade_id, signal_id=request.signal_id,
                decision_id=request.decision_id,
                payload={"fill_price": fill.fill_price, "quantity": fill.quantity,
                         "reason": request.entry_reason or request.reason, "mode": "PAPER"},
                candidate_id=request.candidate_id,
                risk_evaluation_id=request.risk_evaluation_id,
                strategy_horizon=request.strategy_horizon.value,
                data_environment=request.data_environment.value,
            )
            self.events.publish(
                "POSITION_OPENED", agent="POSITION_AGENT", market=request.market,
                symbol=request.symbol, account_type=account.account_type, trade_id=request.trade_id,
                signal_id=request.signal_id, decision_id=request.decision_id,
                payload={"status": "OPEN", "average_price": fill.fill_price,
                         "quantity": fill.quantity},
                candidate_id=request.candidate_id,
                risk_evaluation_id=request.risk_evaluation_id,
                strategy_horizon=request.strategy_horizon.value,
                data_environment=request.data_environment.value,
            )
        else:
            assert position is not None
            self.events.publish(
                "PAPER_SELL", agent="PAPER_EXECUTION_AGENT", market=request.market,
                symbol=request.symbol, account_type=account.account_type,
                strategy_id=position.strategy_id, strategy_version=position.strategy_version,
                model_id=position.model_id, trade_id=position.trade_id, signal_id=position.signal_id,
                decision_id=position.decision_id,
                payload={"sell_price": fill.fill_price, "quantity": fill.quantity,
                         "exit_reason": request.reason, "sell_trigger": request.sell_trigger,
                         "trigger_value": request.trigger_value,
                         "current_value": request.current_value,
                         "strategy_state": request.strategy_state, "mode": "PAPER"},
                candidate_id=position.candidate_id,
                risk_evaluation_id=request.risk_evaluation_id,
                strategy_horizon=position.strategy_horizon,
                data_environment=position.data_environment,
            )
            self._close_position(position, request, fill)
        try:
            self.db.flush()
        except IntegrityError:
            self.db.rollback()
            raise ValueError("중복 주문 또는 포지션 무결성 위반") from None
        return order, decision, fill

    def _open_position(self, account: PaperAccount, request: PaperOrderRequest, fill: PaperFill) -> None:
        values = dict(
            account_id=account.id, strategy_id=request.strategy_id, model_id=request.model_id,
            market=request.market, symbol=request.symbol, quantity=request.quantity,
            average_price=fill.fill_price, last_price=fill.fill_price,
            highest_price=fill.fill_price, lowest_price=fill.fill_price,
            entry_fee=fill.fee, entry_slippage=fill.slippage,
            entry_at=fill.filled_at.replace(tzinfo=None), status="OPEN",
            market_regime=request.market_regime, feature_snapshot=request.feature_snapshot,
            account_type=account.account_type, strategy_version=request.strategy_version,
            signal_id=request.signal_id, decision_id=request.decision_id, trade_id=request.trade_id,
            matched_conditions=request.matched_conditions, ai_probability=request.ai_probability,
            signal_score=request.signal_score, risk_result=request.risk_result,
            entry_reason=request.entry_reason or request.reason, session=request.session,
            signal_at=request.signal_at, premarket_features=request.premarket_features,
            opening_features=request.opening_features,
            candidate_id=request.candidate_id,
            risk_evaluation_id=request.risk_evaluation_id,
            strategy_horizon=request.strategy_horizon.value,
            data_environment=request.data_environment.value,
            quote_provider=request.quote.source,
            quote_timestamp=request.quote.observed_at.replace(tzinfo=None),
            quote_age_ms=round(request.quote.age_seconds() * 1000),
            position_currency=request.position_currency,
            account_base_currency=request.account_base_currency,
            fx_rate_at_entry=request.fx_rate,
            stop_price=request.strategy_state.get("stop_price"),
            target_price=request.strategy_state.get("target_price"),
        )
        old = self.db.scalar(select(PaperPosition).where(
            PaperPosition.account_id == account.id, PaperPosition.market == request.market,
            PaperPosition.symbol == request.symbol,
        ))
        if old is None:
            self.db.add(PaperPosition(**values))
        else:
            for key, value in values.items():
                setattr(old, key, value)

    def _close_position(self, position: PaperPosition, request: PaperOrderRequest, fill: PaperFill) -> None:
        now = fill.filled_at.replace(tzinfo=None)
        calculated = self.outcomes.calculate(
            entry_price=position.average_price, exit_price=fill.fill_price,
            quantity=request.quantity, entry_at=position.entry_at, exit_at=now,
            fees=position.entry_fee + fill.fee, tax=fill.tax,
            slippage=position.entry_slippage + fill.slippage,
            mfe=position.highest_price / position.average_price - 1,
            mae=position.lowest_price / position.average_price - 1,
            exit_reason=request.reason, strategy_id=position.strategy_id,
            strategy_version=position.strategy_version, model_id=position.model_id,
            market_regime=position.market_regime, feature_snapshot=position.feature_snapshot,
        )
        holding_seconds = max(0, int((now - position.entry_at).total_seconds()))
        outcome = PaperTradeOutcome(
            account_id=position.account_id, position_id=position.id,
            strategy_id=calculated.strategy_id, strategy_version=calculated.strategy_version,
            model_id=calculated.model_id, market=position.market, symbol=position.symbol,
            entry_price=calculated.entry_price, exit_price=calculated.exit_price,
            quantity=request.quantity,
            entry_at=calculated.entry_at, exit_at=calculated.exit_at,
            gross_return_pct=calculated.gross_return_pct,
            net_return_pct=calculated.net_return_pct, mfe=calculated.mfe, mae=calculated.mae,
            holding_minutes=calculated.holding_minutes, holding_days=calculated.holding_days,
            holding_seconds=holding_seconds, fees=calculated.fees, tax=calculated.tax,
            slippage=calculated.slippage, exit_reason=calculated.exit_reason,
            market_regime=calculated.market_regime, feature_snapshot=calculated.feature_snapshot,
            account_type=position.account_type, session=position.session,
            signal_at=position.signal_at, premarket_features=position.premarket_features,
            opening_features=position.opening_features,
            matched_conditions=position.matched_conditions, ai_probability=position.ai_probability,
            signal_score=position.signal_score, risk_result=position.risk_result,
            entry_reason=position.entry_reason, trade_id=position.trade_id,
            signal_id=position.signal_id, decision_id=position.decision_id,
            candidate_id=position.candidate_id,
            risk_evaluation_id=position.risk_evaluation_id,
            strategy_horizon=position.strategy_horizon,
            data_environment=position.data_environment,
            position_currency=position.position_currency,
            account_base_currency=position.account_base_currency,
            fx_rate_at_entry=position.fx_rate_at_entry,
            fx_rate_at_exit=request.fx_rate,
            sell_trigger=(request.sell_trigger.value if request.sell_trigger else request.reason),
            trigger_value=request.trigger_value,
            current_value=request.current_value,
            strategy_state=request.strategy_state,
            net_pnl=calculated.net_return_pct * position.average_price * request.quantity,
        )
        self.db.add(outcome)
        self.db.flush()
        if position.candidate_id:
            candidate = self.db.get(MarketCandidate, position.candidate_id)
            if candidate:
                candidate.status = "OUTCOME"
        account = self.db.get(PaperAccount, position.account_id)
        pnl = calculated.net_return_pct * position.average_price * request.quantity
        if account is not None:
            account.realized_pnl += pnl
        fully_closed = request.quantity >= position.quantity - 1e-9
        if fully_closed:
            position.status = "CLOSED"
        else:
            position.quantity -= request.quantity
        self.events.publish(
            "POSITION_CLOSED" if fully_closed else "POSITION_REDUCED", agent="POSITION_AGENT",
            market=position.market, symbol=position.symbol, account_type=position.account_type,
            strategy_id=position.strategy_id, strategy_version=position.strategy_version,
            model_id=position.model_id, trade_id=position.trade_id, signal_id=position.signal_id,
            decision_id=position.decision_id,
            payload={"status": position.status, "sell_price": fill.fill_price,
                     "return_pct": calculated.net_return_pct, "pnl": pnl,
                     "exit_reason": request.reason, "sell_trigger": request.sell_trigger,
                     "trigger_value": request.trigger_value,
                     "current_value": request.current_value,
                     "holding_seconds": holding_seconds},
            candidate_id=position.candidate_id,
            risk_evaluation_id=request.risk_evaluation_id,
            strategy_horizon=position.strategy_horizon,
            data_environment=position.data_environment,
        )
        self.events.publish(
            "OUTCOME_SAVED", agent="OUTCOME_AGENT", market=position.market,
            symbol=position.symbol, account_type=position.account_type,
            strategy_id=position.strategy_id, strategy_version=position.strategy_version,
            model_id=position.model_id, trade_id=position.trade_id, signal_id=position.signal_id,
            decision_id=position.decision_id,
            payload={"outcome_id": outcome.id, "sell_price": fill.fill_price,
                     "return_pct": calculated.net_return_pct, "pnl": pnl,
                     "exit_reason": request.reason, "holding_seconds": holding_seconds},
            candidate_id=position.candidate_id,
            risk_evaluation_id=request.risk_evaluation_id,
            strategy_horizon=position.strategy_horizon,
            data_environment=position.data_environment,
        )
        self._audit_completed_trade(outcome, position)

    def _audit_completed_trade(
        self, outcome: PaperTradeOutcome, position: PaperPosition
    ) -> None:
        required = {
            "candidate_id": outcome.candidate_id,
            "signal_id": outcome.signal_id,
            "decision_id": outcome.decision_id,
            "risk_evaluation_id": outcome.risk_evaluation_id,
            "trade_id": outcome.trade_id,
            "strategy_id": outcome.strategy_id,
            "strategy_version": outcome.strategy_version,
            "position_id": position.id,
            "outcome_id": outcome.id,
        }
        missing = [key for key, value in required.items() if value is None]
        if missing:
            write_audit(
                self.db,
                "TRADE_LINEAGE_WARNING",
                f"PAPER trade lineage is partial: {', '.join(missing)}",
                severity="WARNING",
                metadata={"trade_id": outcome.trade_id, "missing": missing},
            )
        first_key = "first_real_market_paper_e2e_audit"
        if outcome.data_environment == "REAL_MARKET" and self.db.get(AppSetting, first_key) is None:
            status = "AWAITING_DATASET" if not missing else "PARTIAL"
            self.db.add(AppSetting(
                key=first_key,
                value_json={"status": status, "trade_id": outcome.trade_id,
                            "outcome_id": outcome.id, "missing": missing},
                updated_at=datetime.now(UTC).replace(tzinfo=None),
            ))
            write_audit(
                self.db,
                "FIRST_REAL_MARKET_PAPER_E2E",
                f"First completed REAL_MARKET PAPER trade: {status}",
                severity="INFO" if not missing else "WARNING",
                metadata={"trade_id": outcome.trade_id, "outcome_id": outcome.id,
                          "missing": missing, "dataset_status": "AWAITING_REVIEW"},
            )
    def _persist_order(self, request: PaperOrderRequest, fill: PaperFill | None,
                       status: str, reason: str) -> PaperOrder:
        order = PaperOrder(
            account_id=request.account_id, strategy_id=request.strategy_id,
            model_id=request.model_id, market=request.market, symbol=request.symbol,
            side=request.side.value, quantity=request.quantity,
            market_price=request.quote.price, fill_price=fill.fill_price if fill else request.quote.price,
            gross_amount=fill.gross_amount if fill else request.quote.price * request.quantity,
            fee=fill.fee if fill else 0.0, tax=fill.tax if fill else 0.0,
            slippage=fill.slippage if fill else 0.0, status=status,
            execution_mode="PAPER", reason=reason, idempotency_key=request.idempotency_key,
            created_at=(fill.filled_at if fill else datetime.now(UTC)).replace(tzinfo=None),
            account_type=request.account_type, signal_id=request.signal_id,
            decision_id=request.decision_id, trade_id=request.trade_id,
            strategy_version=request.strategy_version,
            candidate_id=request.candidate_id,
            risk_evaluation_id=request.risk_evaluation_id,
            strategy_horizon=request.strategy_horizon.value,
            data_environment=request.data_environment.value,
            quote_provider=request.quote.source,
            quote_timestamp=request.quote.observed_at.replace(tzinfo=None),
            quote_age_ms=round(request.quote.age_seconds() * 1000),
            quote_price=request.quote.price,
            position_currency=request.position_currency,
            account_base_currency=request.account_base_currency,
            fx_rate=request.fx_rate,
            sell_trigger=request.sell_trigger.value if request.sell_trigger else None,
            trigger_value=request.trigger_value,
            current_value=request.current_value,
            strategy_state=request.strategy_state,
        )
        self.db.add(order)
        self.db.flush()
        return order

    def _rejected_stub(self, request: PaperOrderRequest, code: str) -> tuple[PaperOrder, RiskDecision, None]:
        decision = RiskDecision(False, code, "PAPER 계좌가 활성 상태가 아닙니다")
        order = self._persist_order(request, None, "REJECTED", code)
        return order, decision, None
