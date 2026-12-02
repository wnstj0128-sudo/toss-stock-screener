from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from shared.config import load_json_config
from shared.schemas import OrderSide, PaperOrderRequest


@dataclass(frozen=True, slots=True)
class RiskLimits:
    max_position_weight: float = 0.05
    max_invested_weight: float = 0.30
    max_positions: int = 5
    max_daily_orders: int = 10
    max_daily_loss_pct: float = 0.01
    max_order_amount: float = 5_000_000.0
    max_quote_age_seconds: int = 60
    max_abnormal_move_pct: float = 0.20


@dataclass(slots=True)
class PortfolioState:
    equity: float
    cash: float
    invested_amount: float = 0.0
    open_symbols: set[str] = field(default_factory=set)
    pending_idempotency_keys: set[str] = field(default_factory=set)
    daily_orders: int = 0
    daily_pnl: float = 0.0
    emergency_stop: bool = False


@dataclass(frozen=True, slots=True)
class RiskDecision:
    allowed: bool
    code: str
    reason: str


class RiskEngine:
    """Fail-closed checks shared by automatic and manual PAPER orders."""

    def __init__(self, limits: RiskLimits | None = None):
        if limits is None:
            values = load_json_config("risk")
            allowed = {field for field in RiskLimits.__dataclass_fields__}
            limits = RiskLimits(**{key: value for key, value in values.items() if key in allowed})
        self.limits = limits

    def evaluate(
        self,
        order: PaperOrderRequest,
        portfolio: PortfolioState,
        *,
        previous_price: float | None = None,
        now: datetime | None = None,
    ) -> RiskDecision:
        try:
            return self._evaluate(order, portfolio, previous_price=previous_price, now=now)
        except Exception:
            return RiskDecision(False, "RISK_ENGINE_ERROR", "Risk 검사 오류: 신규 주문 차단")

    def _evaluate(
        self,
        order: PaperOrderRequest,
        portfolio: PortfolioState,
        *,
        previous_price: float | None,
        now: datetime | None,
    ) -> RiskDecision:
        if order.quote.symbol != order.symbol or order.quote.market != order.market:
            return RiskDecision(False, "QUOTE_IDENTITY_MISMATCH", "주문 종목과 시세 종목 불일치")
        if order.data_environment.value != "REAL_MARKET":
            return RiskDecision(False, "NON_REAL_MARKET", "실시장 데이터가 아닌 주문 차단")
        if "mock" in order.quote.source.lower():
            return RiskDecision(False, "MOCK_DATA_BLOCKED", "Mock 시세 주문 차단")
        if not order.quote.tradable:
            return RiskDecision(False, "SYMBOL_NOT_TRADABLE", "거래 가능 종목이 아님")
        if order.side == OrderSide.BUY and order.session not in {"OPENING", "REGULAR"}:
            return RiskDecision(False, "MARKET_NOT_OPEN", "정규장 외 신규 진입 차단")
        if (
            order.side == OrderSide.BUY
            and order.position_currency != order.account_base_currency
            and order.fx_rate is None
        ):
            return RiskDecision(False, "FX_NOT_AVAILABLE", "실제 FX 환율 부재로 신규 진입 차단")
        if order.side == OrderSide.BUY and portfolio.emergency_stop:
            return RiskDecision(False, "EMERGENCY_STOP", "비상 정지 상태")
        if (
            order.quote.delayed
            or order.quote.freshness == "stale"
            or order.quote.age_seconds(now or datetime.now(UTC))
            > self.limits.max_quote_age_seconds
        ):
            return RiskDecision(False, "STALE_QUOTE", "오래되거나 지연된 시세")
        if order.idempotency_key in portfolio.pending_idempotency_keys:
            return RiskDecision(False, "DUPLICATE_ORDER", "중복 주문 키")
        if order.side == OrderSide.BUY and order.symbol in portfolio.open_symbols:
            return RiskDecision(False, "DUPLICATE_ENTRY", "이미 보유 중인 종목")
        amount = order.quantity * order.quote.price
        if order.side == OrderSide.BUY:
            if amount > min(
                self.limits.max_order_amount,
                portfolio.equity * self.limits.max_position_weight,
            ):
                return RiskDecision(False, "POSITION_LIMIT", "종목당 포지션 한도 초과")
            if amount > portfolio.cash:
                return RiskDecision(False, "INSUFFICIENT_CASH", "가용 현금 부족")
            if len(portfolio.open_symbols) >= self.limits.max_positions:
                return RiskDecision(False, "POSITION_COUNT_LIMIT", "최대 보유 종목 수 초과")
            if (
                portfolio.invested_amount + amount
                > portfolio.equity * self.limits.max_invested_weight
            ):
                return RiskDecision(False, "EXPOSURE_LIMIT", "총 투자 비중 한도 초과")
        if order.side == OrderSide.BUY:
            if portfolio.daily_orders >= self.limits.max_daily_orders:
                return RiskDecision(False, "DAILY_ORDER_LIMIT", "일일 주문 수 한도 초과")
            if portfolio.daily_pnl <= -(portfolio.equity * self.limits.max_daily_loss_pct):
                return RiskDecision(False, "DAILY_LOSS_LIMIT", "일일 손실 한도 도달")
        if previous_price and abs(order.quote.price / previous_price - 1) > self.limits.max_abnormal_move_pct:
            return RiskDecision(False, "ABNORMAL_PRICE", "비정상 가격 변동")
        return RiskDecision(True, "ALLOWED", "PAPER 주문 허용")
