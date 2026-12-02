from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class SignalAction(StrEnum):
    BUY = "BUY"
    HOLD = "HOLD"
    EXIT = "EXIT"
    NO_ACTION = "NO_ACTION"


class OrderSide(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class StrategyHorizon(StrEnum):
    SCALPING = "SCALPING"
    INTRADAY = "INTRADAY"
    SWING = "SWING"
    OVERNIGHT_REBOUND = "OVERNIGHT_REBOUND"
    MORNING_MOMENTUM = "MORNING_MOMENTUM"


class DataEnvironment(StrEnum):
    REAL_MARKET = "REAL_MARKET"
    MOCK = "MOCK"
    FIXTURE = "FIXTURE"
    BACKTEST = "BACKTEST"


class SellReason(StrEnum):
    TAKE_PROFIT = "TAKE_PROFIT"
    STOP_LOSS = "STOP_LOSS"
    TRAILING_STOP = "TRAILING_STOP"
    TIME_EXIT = "TIME_EXIT"
    SESSION_END_EXIT = "SESSION_END_EXIT"
    VWAP_BREAK = "VWAP_BREAK"
    MOMENTUM_WEAKENED = "MOMENTUM_WEAKENED"
    STRATEGY_INVALIDATED = "STRATEGY_INVALIDATED"
    MARKET_REGIME_CHANGE = "MARKET_REGIME_CHANGE"
    RISK_EXIT = "RISK_EXIT"
    MANUAL_PAPER_SELL = "MANUAL_PAPER_SELL"


class BacktestPreset(StrEnum):
    FAST_1M = "1M"
    SHORT_3M = "3M"
    MEDIUM_6M = "6M"
    ROBUST_1Y = "1Y"
    ALL = "ALL"
    CUSTOM = "CUSTOM"


class MarketBar(BaseModel):
    symbol: str
    market: Literal["KR", "US", "NXT"]
    trading_date: date
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    adjusted_close: float | None = Field(default=None, gt=0)
    volume: float = Field(ge=0)
    is_final: bool = True

    @model_validator(mode="after")
    def valid_ohlc(self) -> MarketBar:
        if self.high < max(self.open, self.close, self.low):
            raise ValueError("high가 OHLC 최댓값보다 작습니다")
        if self.low > min(self.open, self.close, self.high):
            raise ValueError("low가 OHLC 최솟값보다 큽니다")
        return self


class MarketQuote(BaseModel):
    symbol: str
    market: Literal["KR", "US", "NXT"]
    price: float = Field(gt=0)
    observed_at: datetime
    source: str = "market_data"
    delayed: bool = False
    freshness: str | None = None
    tradable: bool = True
    previous_close: float | None = Field(default=None, gt=0)
    currency: str | None = None
    data_environment: DataEnvironment = DataEnvironment.REAL_MARKET

    def age_seconds(self, now: datetime | None = None) -> float:
        current = now or datetime.now(UTC)
        observed = self.observed_at
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=UTC)
        return max(0.0, (current - observed).total_seconds())


class StrategyDefinition(BaseModel):
    name: str
    markets: list[Literal["KR", "US", "NXT"]] = Field(default_factory=lambda: ["KR", "US"])
    logic: Literal["AND", "OR"] = "AND"
    conditions: list[dict[str, Any]] = Field(default_factory=list)
    groups: list[dict[str, Any]] = Field(default_factory=list)
    stop_loss_pct: float = Field(default=0.05, gt=0, le=0.5)
    take_profit_pct: float = Field(default=0.10, gt=0, le=2.0)
    max_holding_days: int = Field(default=20, ge=1, le=500)
    position_weight: float = Field(default=0.05, gt=0, le=1)
    ai_probability_threshold: float | None = Field(default=None, ge=0, le=1)
    ai_model_id: int | None = None
    strategy_horizon: StrategyHorizon = StrategyHorizon.SWING
    allow_overnight: bool | None = None
    max_holding_seconds: int | None = Field(default=None, ge=1, le=604_800)
    max_holding_minutes: int | None = Field(default=None, ge=1, le=10_080)
    force_exit_before_session_close: bool | None = None
    session_exit_buffer_minutes: int = Field(default=5, ge=1, le=60)
    trailing_stop_pct: float | None = Field(default=None, gt=0, le=0.5)

    @model_validator(mode="after")
    def apply_horizon_policy(self) -> StrategyDefinition:
        short = self.strategy_horizon in {
            StrategyHorizon.SCALPING,
            StrategyHorizon.INTRADAY,
            StrategyHorizon.MORNING_MOMENTUM,
        }
        if self.allow_overnight is None:
            self.allow_overnight = not short
        if self.force_exit_before_session_close is None:
            self.force_exit_before_session_close = short and not self.allow_overnight
        if self.strategy_horizon == StrategyHorizon.SCALPING:
            if self.max_holding_seconds is None and self.max_holding_minutes is None:
                self.max_holding_minutes = 20
            if self.allow_overnight:
                raise ValueError("SCALPING은 overnight 보유를 허용하지 않습니다")
        return self

    @property
    def definition_hash(self) -> str:
        body = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(body.encode("utf-8")).hexdigest()


class PaperOrderRequest(BaseModel):
    account_id: int
    strategy_id: int | None = None
    strategy_version: int | None = None
    model_id: int | None = None
    symbol: str
    market: Literal["KR", "US", "NXT"]
    side: OrderSide
    quantity: float = Field(gt=0)
    quote: MarketQuote
    idempotency_key: str = Field(min_length=8, max_length=160)
    reason: str = "strategy_signal"
    market_regime: str = "UNKNOWN"
    feature_snapshot: dict[str, Any] = Field(default_factory=dict)
    account_type: Literal["CHAMPION", "EXPLORATION"] = "CHAMPION"
    signal_id: int | None = None
    decision_id: str | None = None
    trade_id: str | None = None
    matched_conditions: list[dict[str, Any]] = Field(default_factory=list)
    ai_probability: float | None = Field(default=None, ge=0, le=1)
    signal_score: float | None = None
    risk_result: dict[str, Any] = Field(default_factory=dict)
    entry_reason: str | None = None
    session: str = "REGULAR"
    premarket_features: dict[str, Any] = Field(default_factory=dict)
    opening_features: dict[str, Any] = Field(default_factory=dict)
    signal_at: datetime | None = None
    candidate_id: int | None = None
    risk_evaluation_id: str | None = None
    strategy_horizon: StrategyHorizon = StrategyHorizon.SWING
    data_environment: DataEnvironment = DataEnvironment.REAL_MARKET
    position_currency: str = "KRW"
    account_base_currency: str = "KRW"
    fx_rate: float | None = Field(default=None, gt=0)
    sell_trigger: SellReason | None = None
    trigger_value: float | None = None
    current_value: float | None = None
    strategy_state: dict[str, Any] = Field(default_factory=dict)
