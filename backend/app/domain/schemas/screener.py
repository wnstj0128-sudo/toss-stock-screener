from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class ConditionType(StrEnum):
    MA_CROSS = "ma_cross"
    CLOSE_VS_MA = "close_vs_ma"
    MA_ALIGNMENT = "ma_alignment"
    PRICE = "price"
    CHANGE_PCT = "change_pct"
    RETURN_N_DAYS = "return_n_days"
    VOLUME = "volume"
    TRADING_VALUE = "trading_value"
    VOLUME_RATIO = "volume_ratio"
    VOLUME_SURGE = "volume_surge"
    RSI_RANGE = "rsi_range"
    MARKET_CAP = "market_cap"
    NAME = "name"
    SYMBOL = "symbol"
    EXCHANGE = "exchange"
    SECTOR = "sector"
    THEME = "theme"
    INSTRUMENT_TYPE = "instrument_type"
    PER = "per"
    PBR = "pbr"
    ROE = "roe"
    REVENUE_GROWTH = "revenue_growth"
    OPERATING_MARGIN = "operating_margin"
    DEBT_RATIO = "debt_ratio"
    DIVIDEND_YIELD = "dividend_yield"
    PULLBACK = "pullback"
    BOX_BREAKOUT = "box_breakout"
    PERIOD_BREAKOUT = "period_breakout"
    OVERSOLD_REBOUND = "oversold_rebound"
    MA_ALIGNMENT_START = "ma_alignment_start"
    VOLATILITY_SQUEEZE_BREAKOUT = "volatility_squeeze_breakout"
    LONG_BOTTOM_BREAKOUT = "long_bottom_breakout"
    VOLUME_PULLBACK = "volume_pullback"
    GAP_HOLD = "gap_hold"
    IS_HALTED = "is_halted"


class ComparisonOperator(StrEnum):
    EQ = "=="
    NE = "!="
    GT = ">"
    GTE = ">="
    LT = "<"
    LTE = "<="
    BETWEEN = "between"
    CONTAINS = "contains"


class ConditionDefinition(BaseModel):
    type: ConditionType
    params: dict[str, Any] = Field(default_factory=dict)


class ConditionGroup(BaseModel):
    logic: Literal["AND", "OR"] = "AND"
    conditions: list[ConditionDefinition] = Field(default_factory=list)
    groups: list[ConditionGroup] = Field(default_factory=list)


class SortDefinition(BaseModel):
    field: str = "volume_ratio_20"
    direction: Literal["asc", "desc"] = "desc"


def _default_markets() -> list[Literal["KR", "US"]]:
    return ["KR", "US"]


class ScreenerRequest(BaseModel):
    markets: list[Literal["KR", "US"]] = Field(default_factory=_default_markets)
    logic: Literal["AND", "OR"] = "AND"
    conditions: list[ConditionDefinition] = Field(default_factory=list)
    groups: list[ConditionGroup] = Field(default_factory=list)
    sort: SortDefinition = Field(default_factory=SortDefinition)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=30, ge=1, le=100)

    @field_validator("markets")
    @classmethod
    def markets_must_not_be_empty(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("markets는 하나 이상이어야 합니다")
        return value

    @model_validator(mode="after")
    def conditions_must_not_be_empty(self) -> ScreenerRequest:
        if not self.conditions and not self.groups:
            raise ValueError("검색 조건은 하나 이상이어야 합니다")
        return self


class ScreenerSignal(BaseModel):
    type: str
    label: str
    signal_date: date
    short_window: int | None = None
    long_window: int | None = None
    direction: Literal["up", "down"] | None = None
    previous_short_value: float | None = None
    previous_long_value: float | None = None
    current_short_value: float | None = None
    current_long_value: float | None = None
    distance_pct: float | None = None
    volume_ratio_20: float | None = None
    is_confirmed: bool


class SparkPoint(BaseModel):
    date: date
    close: float


class ScreenerResultItem(BaseModel):
    instrument_id: int
    market: str
    exchange: str
    symbol: str
    name: str
    currency: str
    sector: str | None
    current_price: float
    change_pct: float
    market_cap: float | None
    volume_ratio_20: float | None
    rsi14: float | None
    data_date: date
    is_final: bool
    signals: list[ScreenerSignal] = Field(default_factory=list)
    sparkline: list[SparkPoint] = Field(default_factory=list)


class ScreenerResult(BaseModel):
    items: list[ScreenerResultItem]
    total_unique_instruments: int
    total_signals: int
    page: int
    page_size: int
    has_next: bool
    applied_filters: dict[str, Any]
    generated_at: datetime


class ScreenerPreset(BaseModel):
    key: str
    name: str
    description: str
    category: str
    is_core: bool = False
    supported: bool = True
    unavailable_reason: str | None = None
    condition_lines: list[str] = Field(default_factory=list)
    conditions: ConditionGroup
