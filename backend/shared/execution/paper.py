from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from shared.config import load_json_config
from shared.safety import block_live_trading
from shared.schemas import OrderSide, PaperOrderRequest


@dataclass(frozen=True, slots=True)
class CostModel:
    fee_rate: float = 0.00015
    kr_sell_tax_rate: float = 0.0018
    us_sell_tax_rate: float = 0.0
    slippage_rate: float = 0.001

    def tax_rate(self, market: str, side: OrderSide) -> float:
        if side != OrderSide.SELL:
            return 0.0
        return self.kr_sell_tax_rate if market == "KR" else self.us_sell_tax_rate


@dataclass(frozen=True, slots=True)
class PaperFill:
    side: OrderSide
    quantity: float
    market_price: float
    fill_price: float
    gross_amount: float
    fee: float
    tax: float
    slippage: float
    net_cash_change: float
    filled_at: datetime
    execution_mode: str = "PAPER"


class PaperExecutionEngine:
    def __init__(self, costs: CostModel | None = None):
        if costs is None:
            values = load_json_config("costs")
            costs = CostModel(
                fee_rate=float(values["fee_rate_each_side"]),
                kr_sell_tax_rate=float(values["kr_sell_tax_rate"]),
                us_sell_tax_rate=float(values["us_sell_tax_rate"]),
                slippage_rate=float(values["slippage_rate_each_side"]),
            )
        self.costs = costs

    def execute(self, order: PaperOrderRequest, *, at: datetime | None = None) -> PaperFill:
        direction = 1 if order.side == OrderSide.BUY else -1
        fill_price = order.quote.price * (1 + direction * self.costs.slippage_rate)
        gross = fill_price * order.quantity
        fee = gross * self.costs.fee_rate
        tax = gross * self.costs.tax_rate(order.market, order.side)
        slippage = abs(fill_price - order.quote.price) * order.quantity
        cash_change = -(gross + fee + tax) if order.side == OrderSide.BUY else gross - fee - tax
        return PaperFill(
            side=order.side,
            quantity=order.quantity,
            market_price=order.quote.price,
            fill_price=fill_price,
            gross_amount=gross,
            fee=fee,
            tax=tax,
            slippage=slippage,
            net_cash_change=cash_change,
            filled_at=at or datetime.now(UTC),
        )

    def execute_live(self, *_: object, **__: object) -> None:
        block_live_trading("paper engine live execution")
