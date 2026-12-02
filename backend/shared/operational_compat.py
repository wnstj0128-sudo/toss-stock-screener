from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

import httpx

from shared.instrument_names import display_name


def list_operational_strategies(database_path: str) -> list[dict[str, Any]]:
    """Read the legacy operational strategy registry without mutating its database."""
    if not _usable(database_path):
        return []
    with _connect(database_path) as connection:
        if not _has_table(connection, "web_strategies"):
            return []
        rows = connection.execute(
            """
            SELECT s.id, s.name, s.template_key, s.status, s.current_version,
                   s.created_at, v.id, v.config_json, v.definition_hash, v.created_by
            FROM web_strategies AS s
            LEFT JOIN web_strategy_versions AS v
              ON v.strategy_id = s.id AND v.version = s.current_version
            ORDER BY s.id DESC
            """
        ).fetchall()
    return [_strategy(row) for row in rows]


def list_operational_backtests(
    database_path: str, *, limit: int = 100
) -> list[dict[str, Any]]:
    """Return compact summaries; large trade/equity payloads never leave SQLite."""
    if not _usable(database_path):
        return []
    with _connect(database_path) as connection:
        if not _has_table(connection, "web_backtest_runs"):
            return []
        rows = connection.execute(
            """
            SELECT id, strategy_id, strategy_version_id, status,
                   json_extract(request_json, '$.start_date'),
                   json_extract(request_json, '$.end_date'),
                   json_extract(request_json, '$.template_key'),
                   json_extract(result_json, '$.strategy_name'),
                   json_extract(result_json, '$.engine_version'),
                   json_extract(result_json, '$.total_return'),
                   json_extract(result_json, '$.annualized_return'),
                   json_extract(result_json, '$.max_drawdown'),
                   json_extract(result_json, '$.win_rate'),
                   json_extract(result_json, '$.profit_factor'),
                   json_extract(result_json, '$.trade_count'),
                   json_extract(result_json, '$.sharpe_ratio'),
                   json_extract(result_json, '$.sortino_ratio'),
                   json_extract(result_json, '$.estimated_total_cost'),
                   created_at, execution_mode, reproducible
            FROM web_backtest_runs
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [_backtest(row) for row in rows]


def latest_operational_market_date(database_path: str) -> date | None:
    if not _usable(database_path):
        return None
    with _connect(database_path) as connection:
        if not _has_table(connection, "daily_bars"):
            return None
        value = connection.execute("SELECT MAX(trading_date) FROM daily_bars").fetchone()[0]
    return date.fromisoformat(value) if value else None


def list_operational_paper_orders(
    database_path: str, *, limit: int = 100
) -> list[dict[str, Any]]:
    """Expose durable V1 PAPER orders in the V2 activity feed."""
    if not _usable(database_path):
        return []
    with _connect(database_path) as connection:
        if not _has_table(connection, "web_paper_orders"):
            return []
        rows = connection.execute(
            """
            SELECT o.id, o.symbol, o.side, o.quantity, o.requested_price,
                   o.fill_price, o.status, o.rejection_reason, o.quote_timestamp,
                   o.created_at,
                   COALESCE((SELECT name FROM instruments i
                             WHERE i.symbol = o.symbol ORDER BY i.id LIMIT 1), o.symbol),
                   COALESCE((SELECT market FROM instruments i
                             WHERE i.symbol = o.symbol ORDER BY i.id LIMIT 1), 'US')
            FROM web_paper_orders o
            ORDER BY o.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [
        {
            "id": f"OP-ORDER-{row[0]}",
            "market": row[11],
            "symbol": row[1],
            "name": display_name(row[11], row[1], row[10]),
            "side": row[2],
            "quantity": row[3],
            "market_price": row[4],
            "fill_price": row[5],
            "fee": None,
            "tax": None,
            "slippage": None,
            "status": row[6],
            "execution_mode": "PAPER",
            "reason": row[7] or "OPERATIONAL_PAPER_ORDER",
            "quote_timestamp": row[8],
            "created_at": row[9],
            "account_type": "MANUAL",
            "trade_id": f"operational-order:{row[0]}",
            "source": "OPERATIONAL_V1",
        }
        for row in rows
    ]


def list_operational_paper_positions(database_path: str) -> list[dict[str, Any]]:
    if not _usable(database_path):
        return []
    with _connect(database_path) as connection:
        if not _has_table(connection, "web_paper_positions"):
            return []
        rows = connection.execute(
            """
            SELECT p.id, p.symbol, p.quantity, p.average_price, p.updated_at,
                   COALESCE((SELECT name FROM instruments i
                             WHERE i.symbol = p.symbol ORDER BY i.id LIMIT 1), p.symbol),
                   COALESCE((SELECT market FROM instruments i
                             WHERE i.symbol = p.symbol ORDER BY i.id LIMIT 1), 'US')
            FROM web_paper_positions p
            WHERE p.quantity > 0
            ORDER BY p.id DESC
            """
        ).fetchall()
    return [
        {
            "id": f"OP-POSITION-{row[0]}",
            "market": row[6],
            "symbol": row[1],
            "name": display_name(row[6], row[1], row[5]),
            "quantity": row[2],
            "average_price": row[3],
            "last_price": row[3],
            "unrealized_pnl": 0.0,
            "entry_at": row[4],
            "strategy_id": None,
            "mode": "PAPER",
            "account_type": "MANUAL",
            "trade_id": f"operational-position:{row[0]}",
            "entry_reason": "OPERATIONAL_PAPER_ORDER",
            "source": "OPERATIONAL_V1",
        }
        for row in rows
    ]


def operational_market_snapshot(
    api_url: str, symbols: list[str] | None = None
) -> dict[str, Any]:
    """Read the established Toss-backed quote cache; never submits an order."""
    if not api_url:
        return {"items": [], "provider": {"status": "not_configured"}}
    params = {"symbols": ",".join(sorted(set(symbols)))} if symbols else None
    try:
        response = httpx.get(
            f"{api_url.rstrip('/')}/api/v1/market/quotes", params=params, timeout=5
        )
        response.raise_for_status()
        body = response.json()
        return body if isinstance(body, dict) else {"items": [], "provider": {}}
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "items": [],
            "provider": {"status": "error", "message": str(exc)[:240]},
        }


def _strategy(row: sqlite3.Row) -> dict[str, Any]:
    config = _json(row[7])
    stop_loss = float(config.get("stop_loss_pct", 5.0))
    take_profit = float(config.get("take_profit_pct", 10.0))
    definition = {
        "name": row[1],
        "markets": ["KR", "US"],
        "logic": "AND",
        "conditions": config.get("entry_conditions", []),
        "groups": [],
        "stop_loss_pct": stop_loss / 100 if stop_loss > 1 else stop_loss,
        "take_profit_pct": take_profit / 100 if take_profit > 2 else take_profit,
        "max_holding_days": int(config.get("max_holding_days", 20)),
        "position_weight": float(config.get("position_weight", 0.05)),
    }
    return {
        "id": -int(row[0]),
        "legacy_strategy_id": int(row[0]),
        "legacy_strategy_version_id": int(row[6]) if row[6] is not None else None,
        "strategy_key": f"operational-{row[2]}-{row[0]}",
        "version": int(row[4]),
        "parent_strategy_version": None,
        "name": row[1],
        "definition": definition,
        "definition_hash": row[8],
        "backtest_score": None,
        "walk_forward_score": None,
        "paper_score": None,
        "status": row[3],
        "created_at": row[5],
        "created_by": row[9] or "OPERATIONAL_IMPORT",
        "category": "SWING",
        "horizon": "DAILY",
        "role": "OPERATIONAL",
        "source": "OPERATIONAL_V1",
    }


def _backtest(row: sqlite3.Row) -> dict[str, Any]:
    metrics = {
        "total_return": _number(row[9]),
        "cagr": _number(row[10]),
        "mdd": _number(row[11]),
        "win_rate": _number(row[12]),
        "profit_factor": _number(row[13]),
        "trade_count": int(row[14] or 0),
        "sharpe": _number(row[15]),
        "sortino": _number(row[16]),
        "total_cost": _number(row[17]),
    }
    start, end = row[4], row[5]
    preset = f"{start}~{end}" if start or end else "ALL"
    return {
        "id": f"OP-{row[0]}",
        "operational_id": int(row[0]),
        "strategy_id": -int(row[1]) if row[1] is not None else None,
        "strategy_version_id": row[2],
        "strategy_name": row[7] or row[6] or "전략",
        "preset": preset,
        "status": row[3],
        "metrics": metrics,
        "anomaly_reasons": [],
        "created_at": row[18],
        "engine_version": row[8],
        "execution_mode": row[19],
        "reproducible": bool(row[20]),
        "source": "OPERATIONAL_V1",
    }


def _connect(database_path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(f"file:{Path(database_path).resolve().as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def _usable(database_path: str) -> bool:
    return bool(database_path) and Path(database_path).is_file()


def _has_table(connection: sqlite3.Connection, table: str) -> bool:
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ).fetchone() is not None


def _json(value: object) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not value:
        return {}
    parsed = json.loads(str(value))
    return parsed if isinstance(parsed, dict) else {}


def _number(value: object) -> float | None:
    return float(value) if value is not None else None
