from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Engine, inspect, text

from app.infrastructure.database.base import Base

LATEST_SCHEMA_VERSION = "20260819_0003_paper_operations_quality"


ADDITIVE_COLUMNS: dict[str, dict[str, str]] = {
    "strategy_registry": {
        "category": "VARCHAR(40) NOT NULL DEFAULT 'SWING'",
        "horizon": "VARCHAR(40) NOT NULL DEFAULT 'DAILY'",
        "role": "VARCHAR(24) NOT NULL DEFAULT 'RESEARCH'",
        "previous_champion_id": "INTEGER",
        "activated_at": "DATETIME",
        "degraded_at": "DATETIME",
    },
    "model_registry": {"model_scope": "VARCHAR(40) NOT NULL DEFAULT 'SWING'"},
    "paper_accounts": {"account_type": "VARCHAR(24) NOT NULL DEFAULT 'CHAMPION'"},
    "paper_positions": {
        "account_type": "VARCHAR(24) NOT NULL DEFAULT 'CHAMPION'",
        "strategy_version": "INTEGER", "signal_id": "INTEGER", "decision_id": "VARCHAR(64)",
        "trade_id": "VARCHAR(64)", "stop_price": "FLOAT", "target_price": "FLOAT",
        "matched_conditions": "JSON NOT NULL DEFAULT '[]'", "ai_probability": "FLOAT",
        "signal_score": "FLOAT", "risk_result": "JSON NOT NULL DEFAULT '{}'",
        "entry_reason": "VARCHAR(160)", "session": "VARCHAR(32) NOT NULL DEFAULT 'REGULAR'",
        "signal_at": "DATETIME", "premarket_features": "JSON NOT NULL DEFAULT '{}'",
        "opening_features": "JSON NOT NULL DEFAULT '{}'",
        "candidate_id": "INTEGER", "risk_evaluation_id": "VARCHAR(64)",
        "strategy_horizon": "VARCHAR(32) NOT NULL DEFAULT 'SWING'",
        "data_environment": "VARCHAR(24) NOT NULL DEFAULT 'REAL_MARKET'",
        "quote_provider": "VARCHAR(80)", "quote_timestamp": "DATETIME",
        "quote_age_ms": "INTEGER", "position_currency": "VARCHAR(8) NOT NULL DEFAULT 'KRW'",
        "account_base_currency": "VARCHAR(8) NOT NULL DEFAULT 'KRW'",
        "fx_rate_at_entry": "FLOAT",
    },
    "paper_orders": {
        "account_type": "VARCHAR(24) NOT NULL DEFAULT 'CHAMPION'", "signal_id": "INTEGER",
        "decision_id": "VARCHAR(64)", "trade_id": "VARCHAR(64)",
        "strategy_version": "INTEGER", "candidate_id": "INTEGER",
        "risk_evaluation_id": "VARCHAR(64)",
        "strategy_horizon": "VARCHAR(32) NOT NULL DEFAULT 'SWING'",
        "data_environment": "VARCHAR(24) NOT NULL DEFAULT 'REAL_MARKET'",
        "quote_provider": "VARCHAR(80)", "quote_timestamp": "DATETIME",
        "quote_age_ms": "INTEGER", "quote_price": "FLOAT",
        "position_currency": "VARCHAR(8) NOT NULL DEFAULT 'KRW'",
        "account_base_currency": "VARCHAR(8) NOT NULL DEFAULT 'KRW'", "fx_rate": "FLOAT",
        "sell_trigger": "VARCHAR(80)", "trigger_value": "FLOAT", "current_value": "FLOAT",
        "strategy_state": "JSON NOT NULL DEFAULT '{}'",
    },
    "paper_trade_outcomes": {
        "account_type": "VARCHAR(24) NOT NULL DEFAULT 'CHAMPION'",
        "session": "VARCHAR(32) NOT NULL DEFAULT 'REGULAR'", "signal_at": "DATETIME",
        "holding_seconds": "INTEGER NOT NULL DEFAULT 0",
        "premarket_features": "JSON NOT NULL DEFAULT '{}'", "opening_features": "JSON NOT NULL DEFAULT '{}'",
        "matched_conditions": "JSON NOT NULL DEFAULT '[]'", "ai_probability": "FLOAT",
        "signal_score": "FLOAT", "risk_result": "JSON NOT NULL DEFAULT '{}'",
        "entry_reason": "VARCHAR(160)", "trade_id": "VARCHAR(64)", "signal_id": "INTEGER",
        "decision_id": "VARCHAR(64)",
        "candidate_id": "INTEGER", "risk_evaluation_id": "VARCHAR(64)",
        "strategy_horizon": "VARCHAR(32) NOT NULL DEFAULT 'SWING'",
        "data_environment": "VARCHAR(24) NOT NULL DEFAULT 'REAL_MARKET'",
        "position_currency": "VARCHAR(8) NOT NULL DEFAULT 'KRW'",
        "account_base_currency": "VARCHAR(8) NOT NULL DEFAULT 'KRW'",
        "fx_rate_at_entry": "FLOAT", "fx_rate_at_exit": "FLOAT",
        "sell_trigger": "VARCHAR(80)", "trigger_value": "FLOAT", "current_value": "FLOAT",
        "strategy_state": "JSON NOT NULL DEFAULT '{}'", "dataset_version": "VARCHAR(80)",
        "quantity": "FLOAT NOT NULL DEFAULT 0", "net_pnl": "FLOAT NOT NULL DEFAULT 0",
    },
    "strategy_signals": {
        "account_type": "VARCHAR(24) NOT NULL DEFAULT 'CHAMPION'", "signal_score": "FLOAT",
        "matched_conditions": "JSON NOT NULL DEFAULT '[]'", "decision_id": "VARCHAR(64)",
        "trade_id": "VARCHAR(64)", "entry_trigger": "VARCHAR(80)",
        "candidate_id": "INTEGER",
        "strategy_horizon": "VARCHAR(32) NOT NULL DEFAULT 'SWING'",
        "data_environment": "VARCHAR(24) NOT NULL DEFAULT 'REAL_MARKET'",
    },
    "agent_events": {
        "candidate_id": "INTEGER", "risk_evaluation_id": "VARCHAR(64)",
        "strategy_horizon": "VARCHAR(32)",
        "data_environment": "VARCHAR(24) NOT NULL DEFAULT 'REAL_MARKET'",
    },
    "market_candidates": {
        "rank": "INTEGER", "strategy_id": "INTEGER", "strategy_version": "INTEGER",
        "candidate_score": "FLOAT", "market_regime": "VARCHAR(40) NOT NULL DEFAULT 'UNKNOWN'",
        "matched_conditions": "JSON NOT NULL DEFAULT '[]'",
        "data_environment": "VARCHAR(24) NOT NULL DEFAULT 'REAL_MARKET'",
    },
}


def run_migrations(engine: Engine) -> None:
    """Idempotent additive migration for existing SQLite/PostgreSQL installations."""
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        inspector = inspect(connection)
        for table_name, columns in ADDITIVE_COLUMNS.items():
            existing_columns = {item["name"] for item in inspector.get_columns(table_name)}
            for column_name, ddl in columns.items():
                if column_name not in existing_columns:
                    connection.execute(text(f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" {ddl}'))
        connection.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version VARCHAR(80) PRIMARY KEY,
                    applied_at DATETIME NOT NULL
                )
                """
            )
        )
        existing = connection.execute(
            text("SELECT version FROM schema_migrations WHERE version = :version"),
            {"version": LATEST_SCHEMA_VERSION},
        ).scalar_one_or_none()
        if existing is None:
            connection.execute(
                text("INSERT INTO schema_migrations(version, applied_at) VALUES (:version, :at)"),
                {"version": LATEST_SCHEMA_VERSION, "at": datetime.now(UTC).replace(tzinfo=None)},
            )
        if engine.dialect.name == "sqlite":
            connection.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_paper_orders_lineage "
                "ON paper_orders(candidate_id, trade_id, risk_evaluation_id)"
            ))
            connection.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_paper_positions_lineage "
                "ON paper_positions(candidate_id, trade_id, status)"
            ))
            connection.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_outcomes_lineage "
                "ON paper_trade_outcomes(candidate_id, trade_id, exit_at)"
            ))
            connection.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_paper_orders_status_created "
                "ON paper_orders(status, created_at)"
            ))
            connection.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_positions_market_status "
                "ON paper_positions(market, status)"
            ))
            connection.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_outcomes_environment_market_exit "
                "ON paper_trade_outcomes(data_environment, market, exit_at)"
            ))
            connection.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_signals_trade_candidate "
                "ON strategy_signals(trade_id, candidate_id)"
            ))
            connection.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_candidates_market_status "
                "ON market_candidates(market, status, candidate_date)"
            ))
            connection.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_candidate_decisions_quality "
                "ON candidate_decisions(data_environment, future_outcome_status, decision_at)"
            ))
            connection.execute(text("PRAGMA optimize"))
