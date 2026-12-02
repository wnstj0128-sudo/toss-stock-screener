from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.base import Base


def utc_now() -> datetime:
    """Return naive UTC for SQLite while avoiding deprecated utcnow()."""
    return datetime.now(UTC).replace(tzinfo=None)


class Instrument(Base):
    __tablename__ = "instruments"
    __table_args__ = (UniqueConstraint("market", "symbol"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    market: Mapped[str] = mapped_column(String(8), index=True)
    exchange: Mapped[str] = mapped_column(String(20), index=True)
    symbol: Mapped[str] = mapped_column(String(20), index=True)
    name: Mapped[str] = mapped_column(String(100), index=True)
    currency: Mapped[str] = mapped_column(String(8))
    instrument_type: Mapped[str] = mapped_column(String(20), default="STOCK")
    sector: Mapped[str | None] = mapped_column(String(80))
    industry: Mapped[str | None] = mapped_column(String(80))
    theme: Mapped[str | None] = mapped_column(String(80))
    market_cap: Mapped[float | None] = mapped_column(Float)
    per: Mapped[float | None] = mapped_column(Float)
    pbr: Mapped[float | None] = mapped_column(Float)
    roe: Mapped[float | None] = mapped_column(Float)
    revenue_growth: Mapped[float | None] = mapped_column(Float)
    operating_margin: Mapped[float | None] = mapped_column(Float)
    debt_ratio: Mapped[float | None] = mapped_column(Float)
    dividend_yield: Mapped[float | None] = mapped_column(Float)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_preferred: Mapped[bool] = mapped_column(Boolean, default=False)
    is_spac: Mapped[bool] = mapped_column(Boolean, default=False)
    is_halted: Mapped[bool] = mapped_column(Boolean, default=False)
    bars: Mapped[list[DailyBar]] = relationship(
        back_populates="instrument", cascade="all, delete-orphan"
    )


class DailyBar(Base):
    __tablename__ = "daily_bars"
    __table_args__ = (UniqueConstraint("instrument_id", "trading_date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    trading_date: Mapped[date] = mapped_column(Date, index=True)
    open: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    adjusted_close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float] = mapped_column(Float)
    trading_value: Mapped[float] = mapped_column(Float)
    is_final: Mapped[bool] = mapped_column(Boolean, default=True)
    instrument: Mapped[Instrument] = relationship(back_populates="bars")


class TechnicalIndicator(Base):
    __tablename__ = "technical_indicators"
    __table_args__ = (UniqueConstraint("instrument_id", "trading_date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    trading_date: Mapped[date] = mapped_column(Date, index=True)
    ma5: Mapped[float | None] = mapped_column(Float)
    ma20: Mapped[float | None] = mapped_column(Float)
    ma60: Mapped[float | None] = mapped_column(Float)
    ma120: Mapped[float | None] = mapped_column(Float)
    volume_ma5: Mapped[float | None] = mapped_column(Float)
    volume_ma20: Mapped[float | None] = mapped_column(Float)
    rsi14: Mapped[float | None] = mapped_column(Float)
    macd: Mapped[float | None] = mapped_column(Float)
    macd_signal: Mapped[float | None] = mapped_column(Float)
    bollinger_upper: Mapped[float | None] = mapped_column(Float)
    bollinger_lower: Mapped[float | None] = mapped_column(Float)


class TechnicalSignal(Base):
    __tablename__ = "technical_signals"
    id: Mapped[int] = mapped_column(primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    signal_date: Mapped[date] = mapped_column(Date, index=True)
    signal_type: Mapped[str] = mapped_column(String(40))
    short_window: Mapped[int | None] = mapped_column(Integer)
    long_window: Mapped[int | None] = mapped_column(Integer)
    direction: Mapped[str | None] = mapped_column(String(8))
    distance_pct: Mapped[float | None] = mapped_column(Float)
    volume_ratio: Mapped[float | None] = mapped_column(Float)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=True)


class SavedScreener(Base):
    __tablename__ = "saved_screeners"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    market: Mapped[str] = mapped_column(String(16), default="ALL")
    condition_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    sort_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    is_template: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime)
    result_count: Mapped[int] = mapped_column(Integer, default=0)


class ScreenerRun(Base):
    __tablename__ = "screener_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    saved_screener_id: Mapped[int | None] = mapped_column(ForeignKey("saved_screeners.id"))
    request_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    executed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    result_count: Mapped[int] = mapped_column(Integer, default=0)


class ScreenerRunItem(Base):
    __tablename__ = "screener_run_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("screener_runs.id"), index=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))
    rank: Mapped[int] = mapped_column(Integer)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON)


class Watchlist(Base):
    __tablename__ = "watchlists"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (UniqueConstraint("watchlist_id", "instrument_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    watchlist_id: Mapped[int] = mapped_column(ForeignKey("watchlists.id"))
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class StrategyRecord(Base):
    __tablename__ = "strategy_registry"
    __table_args__ = (
        UniqueConstraint("strategy_key", "version", name="uq_strategy_key_version"),
        UniqueConstraint("definition_hash", name="uq_strategy_definition_hash"),
        Index("idx_strategy_registry_status", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    strategy_key: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer)
    parent_strategy_version: Mapped[int | None] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(160))
    definition_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    definition_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    created_by: Mapped[str] = mapped_column(String(80), default="USER")
    backtest_score: Mapped[float | None] = mapped_column(Float)
    walk_forward_score: Mapped[float | None] = mapped_column(Float)
    paper_score: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT")
    category: Mapped[str] = mapped_column(String(40), default="SWING")
    horizon: Mapped[str] = mapped_column(String(40), default="DAILY")
    role: Mapped[str] = mapped_column(String(24), default="RESEARCH")
    previous_champion_id: Mapped[int | None] = mapped_column(Integer)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime)
    degraded_at: Mapped[datetime | None] = mapped_column(DateTime)


class ModelRecord(Base):
    __tablename__ = "model_registry"
    __table_args__ = (
        UniqueConstraint("model_key", "version", name="uq_model_key_version"),
        Index("idx_model_registry_status", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    model_key: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    dataset_version: Mapped[str] = mapped_column(String(80))
    feature_version: Mapped[str] = mapped_column(String(80))
    target_horizon_days: Mapped[int] = mapped_column(Integer, default=5)
    training_start: Mapped[date | None] = mapped_column(Date)
    training_end: Mapped[date | None] = mapped_column(Date)
    validation_start: Mapped[date | None] = mapped_column(Date)
    validation_end: Mapped[date | None] = mapped_column(Date)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    baseline_accuracy: Mapped[float | None] = mapped_column(Float)
    backtest_score: Mapped[float | None] = mapped_column(Float)
    walk_forward_score: Mapped[float | None] = mapped_column(Float)
    paper_score: Mapped[float | None] = mapped_column(Float)
    artifact_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="TRAINING")
    model_scope: Mapped[str] = mapped_column(String(40), default="SWING")


class PaperAccount(Base):
    __tablename__ = "paper_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), default="FutureCo Paper")
    initial_cash: Mapped[float] = mapped_column(Float, default=100_000_000.0)
    cash: Mapped[float] = mapped_column(Float, default=100_000_000.0)
    realized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), default="KRW")
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    account_type: Mapped[str] = mapped_column(String(24), default="CHAMPION")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class PaperPosition(Base):
    __tablename__ = "paper_positions"
    __table_args__ = (
        UniqueConstraint("account_id", "market", "symbol", name="uq_paper_position_symbol"),
        Index("idx_paper_positions_status", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("paper_accounts.id"))
    strategy_id: Mapped[int | None] = mapped_column(ForeignKey("strategy_registry.id"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("model_registry.id"))
    market: Mapped[str] = mapped_column(String(8))
    symbol: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[float] = mapped_column(Float)
    average_price: Mapped[float] = mapped_column(Float)
    last_price: Mapped[float] = mapped_column(Float)
    highest_price: Mapped[float] = mapped_column(Float)
    lowest_price: Mapped[float] = mapped_column(Float)
    entry_fee: Mapped[float] = mapped_column(Float, default=0.0)
    entry_slippage: Mapped[float] = mapped_column(Float, default=0.0)
    entry_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)
    status: Mapped[str] = mapped_column(String(16), default="OPEN")
    market_regime: Mapped[str] = mapped_column(String(40), default="UNKNOWN")
    feature_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    account_type: Mapped[str] = mapped_column(String(24), default="CHAMPION")
    strategy_version: Mapped[int | None] = mapped_column(Integer)
    signal_id: Mapped[int | None] = mapped_column(Integer)
    decision_id: Mapped[str | None] = mapped_column(String(64))
    trade_id: Mapped[str | None] = mapped_column(String(64))
    stop_price: Mapped[float | None] = mapped_column(Float)
    target_price: Mapped[float | None] = mapped_column(Float)
    matched_conditions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    ai_probability: Mapped[float | None] = mapped_column(Float)
    signal_score: Mapped[float | None] = mapped_column(Float)
    risk_result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    entry_reason: Mapped[str | None] = mapped_column(String(160))
    session: Mapped[str] = mapped_column(String(32), default="REGULAR")
    signal_at: Mapped[datetime | None] = mapped_column(DateTime)
    premarket_features: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    opening_features: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    candidate_id: Mapped[int | None] = mapped_column(Integer)
    risk_evaluation_id: Mapped[str | None] = mapped_column(String(64))
    strategy_horizon: Mapped[str] = mapped_column(String(32), default="SWING")
    data_environment: Mapped[str] = mapped_column(String(24), default="REAL_MARKET")
    quote_provider: Mapped[str | None] = mapped_column(String(80))
    quote_timestamp: Mapped[datetime | None] = mapped_column(DateTime)
    quote_age_ms: Mapped[int | None] = mapped_column(Integer)
    position_currency: Mapped[str] = mapped_column(String(8), default="KRW")
    account_base_currency: Mapped[str] = mapped_column(String(8), default="KRW")
    fx_rate_at_entry: Mapped[float | None] = mapped_column(Float)


class PaperOrder(Base):
    __tablename__ = "paper_orders"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_paper_order_idempotency"),
        Index("idx_paper_orders_created", "created_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("paper_accounts.id"))
    strategy_id: Mapped[int | None] = mapped_column(ForeignKey("strategy_registry.id"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("model_registry.id"))
    market: Mapped[str] = mapped_column(String(8))
    symbol: Mapped[str] = mapped_column(String(20))
    side: Mapped[str] = mapped_column(String(8))
    quantity: Mapped[float] = mapped_column(Float)
    market_price: Mapped[float] = mapped_column(Float)
    fill_price: Mapped[float] = mapped_column(Float)
    gross_amount: Mapped[float] = mapped_column(Float)
    fee: Mapped[float] = mapped_column(Float, default=0.0)
    tax: Mapped[float] = mapped_column(Float, default=0.0)
    slippage: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="FILLED")
    execution_mode: Mapped[str] = mapped_column(String(16), default="PAPER")
    reason: Mapped[str] = mapped_column(String(80))
    idempotency_key: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    account_type: Mapped[str] = mapped_column(String(24), default="CHAMPION")
    signal_id: Mapped[int | None] = mapped_column(Integer)
    decision_id: Mapped[str | None] = mapped_column(String(64))
    trade_id: Mapped[str | None] = mapped_column(String(64))
    strategy_version: Mapped[int | None] = mapped_column(Integer)
    candidate_id: Mapped[int | None] = mapped_column(Integer)
    risk_evaluation_id: Mapped[str | None] = mapped_column(String(64))
    strategy_horizon: Mapped[str] = mapped_column(String(32), default="SWING")
    data_environment: Mapped[str] = mapped_column(String(24), default="REAL_MARKET")
    quote_provider: Mapped[str | None] = mapped_column(String(80))
    quote_timestamp: Mapped[datetime | None] = mapped_column(DateTime)
    quote_age_ms: Mapped[int | None] = mapped_column(Integer)
    quote_price: Mapped[float | None] = mapped_column(Float)
    position_currency: Mapped[str] = mapped_column(String(8), default="KRW")
    account_base_currency: Mapped[str] = mapped_column(String(8), default="KRW")
    fx_rate: Mapped[float | None] = mapped_column(Float)
    sell_trigger: Mapped[str | None] = mapped_column(String(80))
    trigger_value: Mapped[float | None] = mapped_column(Float)
    current_value: Mapped[float | None] = mapped_column(Float)
    strategy_state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class PaperTradeOutcome(Base):
    __tablename__ = "paper_trade_outcomes"
    __table_args__ = (
        Index("idx_paper_outcomes_strategy", "strategy_id", "exit_at"),
        Index("idx_paper_outcomes_latest", "exit_at", "id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("paper_accounts.id"))
    position_id: Mapped[int | None] = mapped_column(Integer)
    strategy_id: Mapped[int | None] = mapped_column(ForeignKey("strategy_registry.id"))
    strategy_version: Mapped[int | None] = mapped_column(Integer)
    model_id: Mapped[int | None] = mapped_column(ForeignKey("model_registry.id"))
    market: Mapped[str] = mapped_column(String(8))
    symbol: Mapped[str] = mapped_column(String(20))
    entry_price: Mapped[float] = mapped_column(Float)
    exit_price: Mapped[float] = mapped_column(Float)
    quantity: Mapped[float] = mapped_column(Float, default=0.0)
    entry_at: Mapped[datetime] = mapped_column(DateTime)
    exit_at: Mapped[datetime] = mapped_column(DateTime)
    gross_return_pct: Mapped[float] = mapped_column(Float)
    net_return_pct: Mapped[float] = mapped_column(Float)
    mfe: Mapped[float] = mapped_column(Float, default=0.0)
    mae: Mapped[float] = mapped_column(Float, default=0.0)
    holding_minutes: Mapped[int] = mapped_column(Integer)
    holding_days: Mapped[int] = mapped_column(Integer)
    fees: Mapped[float] = mapped_column(Float, default=0.0)
    tax: Mapped[float] = mapped_column(Float, default=0.0)
    slippage: Mapped[float] = mapped_column(Float, default=0.0)
    exit_reason: Mapped[str] = mapped_column(String(80))
    market_regime: Mapped[str] = mapped_column(String(40), default="UNKNOWN")
    feature_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    account_type: Mapped[str] = mapped_column(String(24), default="CHAMPION")
    session: Mapped[str] = mapped_column(String(32), default="REGULAR")
    signal_at: Mapped[datetime | None] = mapped_column(DateTime)
    holding_seconds: Mapped[int] = mapped_column(Integer, default=0)
    premarket_features: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    opening_features: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    matched_conditions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    ai_probability: Mapped[float | None] = mapped_column(Float)
    signal_score: Mapped[float | None] = mapped_column(Float)
    risk_result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    entry_reason: Mapped[str | None] = mapped_column(String(160))
    trade_id: Mapped[str | None] = mapped_column(String(64))
    signal_id: Mapped[int | None] = mapped_column(Integer)
    decision_id: Mapped[str | None] = mapped_column(String(64))
    candidate_id: Mapped[int | None] = mapped_column(Integer)
    risk_evaluation_id: Mapped[str | None] = mapped_column(String(64))
    strategy_horizon: Mapped[str] = mapped_column(String(32), default="SWING")
    data_environment: Mapped[str] = mapped_column(String(24), default="REAL_MARKET")
    position_currency: Mapped[str] = mapped_column(String(8), default="KRW")
    account_base_currency: Mapped[str] = mapped_column(String(8), default="KRW")
    fx_rate_at_entry: Mapped[float | None] = mapped_column(Float)
    fx_rate_at_exit: Mapped[float | None] = mapped_column(Float)
    sell_trigger: Mapped[str | None] = mapped_column(String(80))
    trigger_value: Mapped[float | None] = mapped_column(Float)
    current_value: Mapped[float | None] = mapped_column(Float)
    strategy_state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    dataset_version: Mapped[str | None] = mapped_column(String(80))
    net_pnl: Mapped[float] = mapped_column(Float, default=0.0)


class SignalRecord(Base):
    __tablename__ = "strategy_signals"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_strategy_signal_dedupe"),
        Index("idx_strategy_signals_time", "signal_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    strategy_id: Mapped[int | None] = mapped_column(ForeignKey("strategy_registry.id"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("model_registry.id"))
    market: Mapped[str] = mapped_column(String(8))
    symbol: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(16))
    signal_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    ai_probability: Mapped[float | None] = mapped_column(Float)
    market_regime: Mapped[str] = mapped_column(String(40), default="UNKNOWN")
    feature_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(160))
    account_type: Mapped[str] = mapped_column(String(24), default="CHAMPION")
    signal_score: Mapped[float | None] = mapped_column(Float)
    matched_conditions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    decision_id: Mapped[str | None] = mapped_column(String(64))
    trade_id: Mapped[str | None] = mapped_column(String(64))
    entry_trigger: Mapped[str | None] = mapped_column(String(80))
    candidate_id: Mapped[int | None] = mapped_column(Integer)
    strategy_horizon: Mapped[str] = mapped_column(String(32), default="SWING")
    data_environment: Mapped[str] = mapped_column(String(24), default="REAL_MARKET")


class AgentEvent(Base):
    __tablename__ = "agent_events"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_agent_event_id"),
        Index("idx_agent_events_latest", "occurred_at", "id"),
        Index("idx_agent_events_trade", "trade_id", "occurred_at"),
        Index("idx_agent_events_type", "event_type", "occurred_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(64))
    event_type: Mapped[str] = mapped_column(String(48))
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    runtime_profile: Mapped[str] = mapped_column(String(32))
    agent: Mapped[str] = mapped_column(String(80))
    market: Mapped[str | None] = mapped_column(String(8))
    symbol: Mapped[str | None] = mapped_column(String(20))
    account_type: Mapped[str | None] = mapped_column(String(24))
    strategy_id: Mapped[int | None] = mapped_column(Integer)
    strategy_version: Mapped[int | None] = mapped_column(Integer)
    model_id: Mapped[int | None] = mapped_column(Integer)
    trade_id: Mapped[str | None] = mapped_column(String(64))
    signal_id: Mapped[int | None] = mapped_column(Integer)
    decision_id: Mapped[str | None] = mapped_column(String(64))
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    candidate_id: Mapped[int | None] = mapped_column(Integer)
    risk_evaluation_id: Mapped[str | None] = mapped_column(String(64))
    strategy_horizon: Mapped[str | None] = mapped_column(String(32))
    data_environment: Mapped[str] = mapped_column(String(24), default="REAL_MARKET")


class MarketCandidate(Base):
    __tablename__ = "market_candidates"
    __table_args__ = (
        UniqueConstraint(
            "candidate_date", "market", "symbol", "stage", "candidate_type",
            name="uq_market_candidate_stage",
        ),
        Index("idx_market_candidates_rank", "candidate_date", "stage", "final_score"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_date: Mapped[date] = mapped_column(Date)
    market: Mapped[str] = mapped_column(String(8))
    symbol: Mapped[str] = mapped_column(String(20))
    stage: Mapped[str] = mapped_column(String(32), default="OVERNIGHT")
    candidate_type: Mapped[str] = mapped_column(String(32))
    rebound_score: Mapped[float] = mapped_column(Float, default=0.0)
    momentum_score: Mapped[float] = mapped_column(Float, default=0.0)
    liquidity_score: Mapped[float] = mapped_column(Float, default=0.0)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    final_score: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(32), default="CANDIDATE")
    features_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    rank: Mapped[int | None] = mapped_column(Integer)
    strategy_id: Mapped[int | None] = mapped_column(Integer)
    strategy_version: Mapped[int | None] = mapped_column(Integer)
    candidate_score: Mapped[float | None] = mapped_column(Float)
    market_regime: Mapped[str] = mapped_column(String(40), default="UNKNOWN")
    matched_conditions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    data_environment: Mapped[str] = mapped_column(String(24), default="REAL_MARKET")


class CandidateDecision(Base):
    __tablename__ = "candidate_decisions"
    __table_args__ = (
        UniqueConstraint("decision_key", name="uq_candidate_decision_key"),
        Index("idx_candidate_decisions_market_time", "market", "decision_at"),
        Index("idx_candidate_decisions_candidate", "candidate_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    decision_key: Mapped[str] = mapped_column(String(180))
    candidate_id: Mapped[int] = mapped_column(Integer)
    market: Mapped[str] = mapped_column(String(8))
    symbol: Mapped[str] = mapped_column(String(20))
    candidate_date: Mapped[date] = mapped_column(Date)
    candidate_rank: Mapped[int | None] = mapped_column(Integer)
    candidate_type: Mapped[str] = mapped_column(String(32))
    strategy_id: Mapped[int | None] = mapped_column(Integer)
    strategy_version: Mapped[int | None] = mapped_column(Integer)
    strategy_horizon: Mapped[str] = mapped_column(String(32), default="SWING")
    decision: Mapped[str] = mapped_column(String(24), default="NO_TRADE")
    decision_reason: Mapped[str] = mapped_column(String(80))
    decision_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    price_at_decision: Mapped[float | None] = mapped_column(Float)
    quote_provider: Mapped[str | None] = mapped_column(String(80))
    quote_timestamp: Mapped[datetime | None] = mapped_column(DateTime)
    quote_age_ms: Mapped[int | None] = mapped_column(Integer)
    candidate_score: Mapped[float | None] = mapped_column(Float)
    signal_score: Mapped[float | None] = mapped_column(Float)
    ai_probability: Mapped[float | None] = mapped_column(Float)
    risk_status: Mapped[str | None] = mapped_column(String(40))
    market_regime: Mapped[str] = mapped_column(String(40), default="UNKNOWN")
    matched_conditions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    feature_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    data_environment: Mapped[str] = mapped_column(String(24), default="REAL_MARKET")
    future_outcome_status: Mapped[str] = mapped_column(String(32), default="PENDING")
    trade_id: Mapped[str | None] = mapped_column(String(64))
    signal_id: Mapped[int | None] = mapped_column(Integer)
    risk_evaluation_id: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class CandidateFutureOutcome(Base):
    __tablename__ = "candidate_future_outcomes"
    __table_args__ = (
        UniqueConstraint("candidate_decision_id", name="uq_candidate_future_decision"),
        Index("idx_candidate_future_classification", "classification", "updated_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_decision_id: Mapped[int] = mapped_column(Integer)
    return_5m: Mapped[float | None] = mapped_column(Float)
    return_10m: Mapped[float | None] = mapped_column(Float)
    return_30m: Mapped[float | None] = mapped_column(Float)
    return_60m: Mapped[float | None] = mapped_column(Float)
    session_high_return: Mapped[float | None] = mapped_column(Float)
    session_low_return: Mapped[float | None] = mapped_column(Float)
    mfe: Mapped[float] = mapped_column(Float, default=0.0)
    mae: Mapped[float] = mapped_column(Float, default=0.0)
    classification: Mapped[str | None] = mapped_column(String(40))
    samples_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    data_environment: Mapped[str] = mapped_column(String(24), default="REAL_MARKET")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class RiskEvaluation(Base):
    __tablename__ = "risk_evaluations"
    __table_args__ = (Index("idx_risk_evaluations_trade", "trade_id", "evaluated_at"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[int | None] = mapped_column(Integer)
    decision_id: Mapped[str | None] = mapped_column(String(64))
    trade_id: Mapped[str | None] = mapped_column(String(64))
    market: Mapped[str] = mapped_column(String(8))
    symbol: Mapped[str] = mapped_column(String(20))
    allowed: Mapped[bool] = mapped_column(Boolean)
    code: Mapped[str] = mapped_column(String(80))
    result_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    data_environment: Mapped[str] = mapped_column(String(24), default="REAL_MARKET")
    evaluated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class PositionSnapshot(Base):
    __tablename__ = "position_snapshots"
    __table_args__ = (Index("idx_position_snapshots_trade", "trade_id", "observed_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    position_id: Mapped[int] = mapped_column(Integer)
    trade_id: Mapped[str] = mapped_column(String(64))
    market: Mapped[str] = mapped_column(String(8))
    symbol: Mapped[str] = mapped_column(String(20))
    price: Mapped[float] = mapped_column(Float)
    unrealized_pnl_pct: Mapped[float] = mapped_column(Float)
    mfe: Mapped[float] = mapped_column(Float)
    mae: Mapped[float] = mapped_column(Float)
    stop_price: Mapped[float | None] = mapped_column(Float)
    target_price: Mapped[float | None] = mapped_column(Float)
    holding_seconds: Mapped[int] = mapped_column(Integer)
    quote_age_ms: Mapped[int | None] = mapped_column(Integer)
    observed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class ResearchQueue(Base):
    __tablename__ = "research_queue"
    __table_args__ = (
        UniqueConstraint("market", "research_date", "research_type", name="uq_research_queue"),
        Index("idx_research_queue_status", "status", "created_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    market: Mapped[str] = mapped_column(String(8))
    research_date: Mapped[date] = mapped_column(Date)
    research_type: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(32), default="QUEUED")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class PremarketObservation(Base):
    __tablename__ = "premarket_observations"
    __table_args__ = (
        Index("idx_premarket_observations_time", "market", "symbol", "observed_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    market: Mapped[str] = mapped_column(String(8))
    symbol: Mapped[str] = mapped_column(String(20))
    observed_at: Mapped[datetime] = mapped_column(DateTime)
    price: Mapped[float] = mapped_column(Float)
    volume: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(80))
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class StrategyPromotion(Base):
    __tablename__ = "strategy_promotions"
    __table_args__ = (Index("idx_strategy_promotions_time", "created_at", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    strategy_key: Mapped[str] = mapped_column(String(80))
    previous_strategy_id: Mapped[int | None] = mapped_column(Integer)
    new_strategy_id: Mapped[int | None] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(String(160))
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class BacktestRun(Base):
    __tablename__ = "backtest_runs"
    __table_args__ = (Index("idx_backtest_runs_strategy", "strategy_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    strategy_id: Mapped[int | None] = mapped_column(ForeignKey("strategy_registry.id"))
    preset: Mapped[str] = mapped_column(String(16), default="1M")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    engine_version: Mapped[str] = mapped_column(String(64))
    assumptions_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(40))
    anomaly_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class BacktestTrade(Base):
    __tablename__ = "backtest_trades"
    __table_args__ = (Index("idx_backtest_trades_run", "backtest_run_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    backtest_run_id: Mapped[int] = mapped_column(ForeignKey("backtest_runs.id"))
    trade_json: Mapped[dict[str, Any]] = mapped_column(JSON)


class DailyNav(Base):
    __tablename__ = "daily_nav"
    __table_args__ = (UniqueConstraint("backtest_run_id", "nav_date", name="uq_daily_nav_run_date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    backtest_run_id: Mapped[int] = mapped_column(ForeignKey("backtest_runs.id"))
    nav_date: Mapped[date] = mapped_column(Date)
    cash: Mapped[float] = mapped_column(Float)
    market_value: Mapped[float] = mapped_column(Float)
    nav: Mapped[float] = mapped_column(Float)
    exposure: Mapped[float] = mapped_column(Float)


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(80), unique=True)
    feature_version: Mapped[str] = mapped_column(String(80))
    target_horizon_days: Mapped[int] = mapped_column(Integer, default=5)
    row_count: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    quality_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class ResearchResult(Base):
    __tablename__ = "research_results"
    __table_args__ = (Index("idx_research_results_status", "status", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    strategy_id: Mapped[int | None] = mapped_column(ForeignKey("strategy_registry.id"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("model_registry.id"))
    result_type: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40))
    score: Mapped[float | None] = mapped_column(Float)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class AgentState(Base):
    __tablename__ = "agent_states"
    agent_name: Mapped[str] = mapped_column(String(80), primary_key=True)
    runtime_profile: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="IDLE")
    last_started_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_error: Mapped[str | None] = mapped_column(Text)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class JobRun(Base):
    __tablename__ = "job_runs"
    __table_args__ = (Index("idx_job_runs_status", "status", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_type: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(32), default="QUEUED")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    result_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime)
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(Text)


class SyncCursor(Base):
    __tablename__ = "sync_cursors"
    stream_name: Mapped[str] = mapped_column(String(80), primary_key=True)
    cursor_value: Mapped[str] = mapped_column(String(160), default="0")
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime)
    pending_payloads: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    last_error: Mapped[str | None] = mapped_column(Text)


class ResearchCacheRecord(Base):
    __tablename__ = "research_cache_records"
    __table_args__ = (
        UniqueConstraint("stream_name", "remote_id", name="uq_research_cache_stream_remote"),
        Index("idx_research_cache_stream_updated", "stream_name", "updated_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    stream_name: Mapped[str] = mapped_column(String(80))
    remote_id: Mapped[str] = mapped_column(String(160))
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("idx_audit_logs_time", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column(String(80))
    severity: Mapped[str] = mapped_column(String(16), default="INFO")
    actor: Mapped[str] = mapped_column(String(80), default="SYSTEM")
    message: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
