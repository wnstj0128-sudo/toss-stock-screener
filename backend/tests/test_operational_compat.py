from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from shared.operational_compat import (
    latest_operational_market_date,
    list_operational_backtests,
    list_operational_paper_orders,
    list_operational_paper_positions,
    list_operational_strategies,
)


def test_operational_records_are_mapped_without_copying_large_results(tmp_path: Path) -> None:
    database = tmp_path / "operational.db"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE web_strategies (
              id INTEGER PRIMARY KEY, name TEXT, template_key TEXT, status TEXT,
              current_version INTEGER, created_at TEXT, updated_at TEXT
            );
            CREATE TABLE web_strategy_versions (
              id INTEGER PRIMARY KEY, strategy_id INTEGER, version INTEGER,
              config_json TEXT, created_at TEXT, definition_hash TEXT,
              created_by TEXT, change_note TEXT
            );
            CREATE TABLE web_backtest_runs (
              id INTEGER PRIMARY KEY, strategy_id INTEGER, status TEXT,
              request_json TEXT, result_json TEXT, created_at TEXT,
              strategy_version_id INTEGER, execution_mode TEXT, reproducible INTEGER
            );
            CREATE TABLE daily_bars (id INTEGER PRIMARY KEY, trading_date TEXT);
            CREATE TABLE instruments (
              id INTEGER PRIMARY KEY, market TEXT, symbol TEXT, name TEXT
            );
            CREATE TABLE web_paper_orders (
              id INTEGER PRIMARY KEY, client_order_id TEXT, account_id INTEGER,
              symbol TEXT, side TEXT, quantity REAL, requested_price REAL,
              fill_price REAL, status TEXT, rejection_reason TEXT,
              quote_timestamp TEXT, created_at TEXT, strategy_id INTEGER,
              strategy_version_id INTEGER, strategy_definition_hash TEXT,
              signal_id TEXT, evaluation_json TEXT, risk_decision_id TEXT
            );
            CREATE TABLE web_paper_positions (
              id INTEGER PRIMARY KEY, account_id INTEGER, symbol TEXT,
              quantity REAL, average_price REAL, updated_at TEXT
            );
            """
        )
        config = {
            "entry_conditions": [{"type": "ma_cross", "params": {"direction": "up"}}],
            "stop_loss_pct": 5,
            "take_profit_pct": 10,
            "max_holding_days": 20,
            "position_weight": 0.05,
        }
        connection.execute(
            "INSERT INTO web_strategies VALUES (1, '이동평균', 'ma_cross', 'DISABLED', 1, '2026-01-01', '2026-01-01')"
        )
        connection.execute(
            "INSERT INTO web_strategy_versions VALUES (1, 1, 1, ?, '2026-01-01', 'abc', 'system', '초기')",
            (json.dumps(config),),
        )
        result = {
            "strategy_name": "추세 추종",
            "total_return": 0.12,
            "annualized_return": 0.18,
            "max_drawdown": -0.07,
            "trade_count": 42,
            "equity_curve": [{"date": "2026-01-01"}] * 100,
            "trades": [{"symbol": "AAA"}] * 100,
        }
        connection.execute(
            "INSERT INTO web_backtest_runs VALUES (33, NULL, 'COMPLETED', ?, ?, '2026-08-12', NULL, 'VERSIONED_TEMPLATE', 1)",
            (json.dumps({"template_key": "trend_following"}), json.dumps(result)),
        )
        connection.execute("INSERT INTO daily_bars VALUES (1, '2026-08-12')")
        connection.execute(
            "INSERT INTO instruments VALUES (1, 'US', 'AAPL', '애플')"
        )
        connection.execute(
            "INSERT INTO web_paper_orders VALUES (1, 'client-1', 1, 'AAPL', 'BUY', 1, NULL, 333.47, 'FILLED', NULL, '2026-08-12T09:00:00Z', '2026-08-12T09:00:01', NULL, NULL, NULL, NULL, NULL, NULL)"
        )
        connection.execute(
            "INSERT INTO web_paper_positions VALUES (1, 1, 'AAPL', 1, 333.47, '2026-08-12T09:00:01')"
        )

    strategies = list_operational_strategies(str(database))
    backtests = list_operational_backtests(str(database))

    assert strategies[0]["id"] == -1
    assert strategies[0]["definition"]["stop_loss_pct"] == 0.05
    assert backtests[0]["id"] == "OP-33"
    assert backtests[0]["metrics"]["mdd"] == -0.07
    assert "equity_curve" not in backtests[0]
    assert "trades" not in backtests[0]
    assert latest_operational_market_date(str(database)).isoformat() == "2026-08-12"
    order = list_operational_paper_orders(str(database))[0]
    position = list_operational_paper_positions(str(database))[0]
    assert order["id"] == "OP-ORDER-1"
    assert order["name"] == "애플"
    assert position["symbol"] == "AAPL"
    assert position["name"] == "애플"
