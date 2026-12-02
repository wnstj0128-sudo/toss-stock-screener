from __future__ import annotations

import asyncio
import hmac
import json
from dataclasses import asdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agents.backtest import BacktestAgent
from app.core.config import Settings, get_settings
from app.domain.schemas.screener import ScreenerRequest
from app.infrastructure.database.models import (
    AgentEvent,
    AgentState,
    AppSetting,
    AuditLog,
    BacktestRun,
    CandidateDecision,
    CandidateFutureOutcome,
    DailyBar,
    DatasetVersion,
    Instrument,
    JobRun,
    MarketCandidate,
    ModelRecord,
    PaperAccount,
    PaperOrder,
    PaperPosition,
    PaperTradeOutcome,
    PositionSnapshot,
    ResearchQueue,
    ResearchResult,
    RiskEvaluation,
    SignalRecord,
    StrategyRecord,
)
from app.infrastructure.database.session import SessionLocal, get_db
from shared.baseline import BASELINE_KEY
from shared.config import load_json_config
from shared.events import event_to_dict
from shared.instrument_names import display_name
from shared.market_hours import market_session
from shared.operational_compat import (
    latest_operational_market_date,
    list_operational_backtests,
    list_operational_paper_orders,
    list_operational_paper_positions,
    list_operational_strategies,
    operational_market_snapshot,
)
from shared.repositories.audit import write_audit
from shared.repositories.paper_ledger import PaperLedger
from shared.repositories.registries import StrategyRegistryService
from shared.runtime import RuntimeProfile, capabilities_for
from shared.safety import LIVE_TRADING_BLOCK_CODE, live_trading_enabled
from shared.schemas import (
    BacktestPreset,
    MarketBar,
    MarketQuote,
    OrderSide,
    PaperOrderRequest,
    StrategyDefinition,
)
from workers.paper import PaperTradingWorker
from workers.research.worker import ResearchWorker

router = APIRouter(prefix="/lab", tags=["autonomous-quant-lab"])
ACTIVE_SSE_CLIENTS = 0


def require_lab_write_access(
    authorization: str | None = Header(None),
    settings: Settings = Depends(get_settings),
) -> None:
    """Local writes stay simple; Cloud mutations require a separate admin token."""
    if settings.runtime_profile != RuntimeProfile.HYBRID_CLOUD:
        return
    supplied = authorization.removeprefix("Bearer ") if authorization else ""
    if not settings.lab_admin_token or not hmac.compare_digest(
        supplied, settings.lab_admin_token
    ):
        raise HTTPException(401, "Cloud 변경 API 인증에 실패했습니다")


class StrategyCreateRequest(BaseModel):
    strategy_key: str = Field(min_length=2, max_length=80)
    definition: StrategyDefinition
    category: Literal["SWING", "INTRADAY", "SCALPING"] = "SWING"
    horizon: Literal["DAILY", "INTRADAY", "SCALPING"] = "DAILY"


class ScannerStrategyRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    screener: ScreenerRequest


class ManualPaperOrderRequest(BaseModel):
    account_id: int = 1
    market: Literal["KR", "US"]
    symbol: str = Field(min_length=1, max_length=20)
    side: OrderSide
    quantity: float = Field(gt=0)
    reason: str = "MANUAL_PAPER_ORDER"
    account_type: Literal["CHAMPION", "EXPLORATION"] = "CHAMPION"


class BacktestRequest(BaseModel):
    strategy_id: int
    preset: BacktestPreset = BacktestPreset.FAST_1M
    custom_start: date | None = None
    custom_end: date | None = None


class SyncPayload(BaseModel):
    cursor: str = "0"
    items: list[dict[str, Any]] = Field(default_factory=list, max_length=1000)


@router.get("/runtime")
def runtime(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    return {
        "profile": settings.runtime_profile.value,
        "capabilities": capabilities_for(settings.runtime_profile).as_dict(),
        "live_trading_enabled": False,
        "live_modes_available": [],
        "order_api_enabled": False,
        "paper_only": True,
    }


@router.get("/automation/timetable")
def automation_timetable(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> dict[str, Any]:
    cycles = load_json_config("morning_pipeline")["market_cycles"]
    now = datetime.now(UTC)
    kst = ZoneInfo("Asia/Seoul")
    reviews = list(db.scalars(select(ResearchResult).where(
        ResearchResult.result_type == "DAILY_MARKET_REVIEW"
    ).order_by(ResearchResult.created_at.desc()).limit(20)).all())
    markets = []
    for market, cycle in cycles.items():
        zone = ZoneInfo(cycle["timezone"])
        local_now = now.astimezone(zone)

        def kst_time(
            clock: str,
            local_date: date = local_now.date(),
            source_zone: ZoneInfo = zone,
        ) -> str:
            local = datetime.combine(
                local_date, time.fromisoformat(clock), tzinfo=source_zone
            )
            return local.astimezone(kst).strftime("%m-%d %H:%M KST")

        last_review = next(
            (
                item
                for item in reviews
                if (item.details_json or {}).get("market") == market
            ),
            None,
        )
        next_candidate_date = db.scalar(select(func.max(MarketCandidate.candidate_date)).where(
            MarketCandidate.market == market
        ))
        markets.append({
            "market": market,
            "label": "한국장" if market == "KR" else "미국장",
            "timezone": cycle["timezone"],
            "session": market_session(market, now).status,
            "paper_window": f'{cycle["paper_start"]}~{cycle["paper_end"]}',
            "paper_window_kst": (
                f'{kst_time(cycle["paper_start"])} ~ '
                f'{kst_time(cycle["paper_end"])}'
            ),
            "review_at": cycle["review"],
            "review_at_kst": kst_time(cycle["review"]),
            "candidate_scan_at": cycle["candidate_scan"],
            "candidate_scan_at_kst": kst_time(cycle["candidate_scan"]),
            "next_candidate_date": next_candidate_date,
            "last_review_at": last_review.created_at if last_review else None,
            "last_review": last_review.details_json if last_review else None,
        })
    start = db.get(AppSetting, "paper_trading_start")
    return {
        "paper_only": True,
        "paper_cycle_seconds": max(30, min(60, settings.scanner_interval_seconds)),
        "position_monitor_seconds": max(3, min(5, settings.position_monitor_interval_seconds)),
        "started_at": (start.value_json or {}).get("started_at") if start else None,
        "markets": markets,
    }


@router.get("/status")
def system_status(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> dict[str, Any]:
    account, exploration = PaperLedger(db).ensure_accounts()
    db.commit()
    positions = db.scalar(
        select(func.count()).select_from(PaperPosition).where(PaperPosition.status == "OPEN")
    )
    active_strategies = db.scalar(
        select(func.count()).select_from(StrategyRecord).where(
            StrategyRecord.status == "PAPER_ACTIVE"
        )
    )
    states = list(db.scalars(select(AgentState).order_by(AgentState.agent_name)).all())
    latest_signal = db.scalar(select(func.max(SignalRecord.signal_at)))
    latest_order = db.scalar(select(func.max(PaperOrder.created_at)))
    latest_outcome = db.scalar(select(func.max(PaperTradeOutcome.exit_at)))
    latest_backtest = db.scalar(select(func.max(BacktestRun.created_at)))
    latest_job = db.scalar(select(JobRun).order_by(JobRun.created_at.desc()).limit(1))
    model = db.scalar(
        select(ModelRecord).where(ModelRecord.status == "PAPER_ACTIVE").order_by(ModelRecord.id.desc())
    )
    strategy = db.scalar(
        select(StrategyRecord)
        .where(StrategyRecord.status == "PAPER_ACTIVE")
        .order_by(StrategyRecord.id.desc())
    )
    return {
        "runtime_profile": settings.runtime_profile.value,
        "paper_mode": "PAPER",
        "live_trading_enabled": False,
        "worker_truth_source": "agent_states",
        "agents": [
            {
                "name": item.agent_name,
                "status": item.status,
                "last_started_at": item.last_started_at,
                "last_finished_at": item.last_finished_at,
                "heartbeat_at": item.heartbeat_at,
                "last_error": item.last_error,
                "details": item.details_json,
            }
            for item in states
        ],
        "paper_account": {
            "id": account.id,
            "cash": account.cash,
            "initial_cash": account.initial_cash,
            "realized_pnl": account.realized_pnl,
        },
        "exploration_account": {
            "id": exploration.id, "cash": exploration.cash,
            "initial_cash": exploration.initial_cash,
            "realized_pnl": exploration.realized_pnl,
        },
        "history_baseline": (db.get(AppSetting, BASELINE_KEY).value_json
                             if db.get(AppSetting, BASELINE_KEY) else None),
        "active_paper_strategy_count": active_strategies or 0,
        "open_position_count": positions or 0,
        "last_signal_at": latest_signal,
        "last_paper_trade_at": latest_order,
        "last_outcome_at": latest_outcome,
        "last_backtest_at": latest_backtest,
        "last_job": _job_dict(latest_job) if latest_job else None,
        "current_model": _model_dict(model) if model else None,
        "current_strategy": _strategy_dict(strategy) if strategy else None,
    }


@router.post("/live/orders", status_code=status.HTTP_403_FORBIDDEN)
def permanently_block_live_order(
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    write_audit(
        db,
        "LIVE_TRADING_BLOCKED",
        "실거래 주문 요청을 Backend에서 영구 차단했습니다",
        severity="CRITICAL",
        actor="API",
        metadata={
            "profile": settings.runtime_profile.value,
            "requested_fields": sorted(payload.keys()),
            "live_trading_enabled": live_trading_enabled(),
        },
    )
    db.commit()
    raise HTTPException(
        status_code=403,
        detail={
            "code": LIVE_TRADING_BLOCK_CODE,
            "message": "실거래는 모든 Runtime에서 영구 차단되어 있습니다",
        },
    )


@router.get("/strategies")
def strategies(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> list[dict[str, Any]]:
    v2_items = [
        _strategy_dict(item)
        for item in db.scalars(select(StrategyRecord).order_by(StrategyRecord.id.desc())).all()
    ]
    operational_items = list_operational_strategies(settings.operational_database_path)
    return v2_items + operational_items


@router.post("/strategies", status_code=status.HTTP_201_CREATED)
def create_strategy(
    payload: StrategyCreateRequest,
    db: Session = Depends(get_db),
    _: None = Depends(require_lab_write_access),
) -> dict[str, Any]:
    record = StrategyRegistryService(db).create(payload.strategy_key, payload.definition)
    record.category = payload.category
    record.horizon = payload.horizon
    write_audit(db, "STRATEGY_VERSION_CREATED", f"{record.strategy_key} v{record.version}")
    db.commit()
    db.refresh(record)
    return _strategy_dict(record)


@router.post("/strategies/from-scanner", status_code=status.HTTP_201_CREATED)
def strategy_from_scanner(
    payload: ScannerStrategyRequest,
    db: Session = Depends(get_db),
    _: None = Depends(require_lab_write_access),
) -> dict[str, Any]:
    screener = payload.screener
    record = StrategyRegistryService(db).create_from_scanner(
        name=payload.name,
        markets=list(screener.markets),
        logic=screener.logic,
        conditions=[item.model_dump(mode="json") for item in screener.conditions],
        groups=[item.model_dump(mode="json") for item in screener.groups],
    )
    write_audit(db, "SCANNER_SAVED_AS_STRATEGY", f"{record.strategy_key} v{record.version}")
    db.commit()
    db.refresh(record)
    return _strategy_dict(record)


@router.post("/strategies/{strategy_id}/activate")
def activate_strategy(
    strategy_id: int,
    db: Session = Depends(get_db),
    _: None = Depends(require_lab_write_access),
) -> dict[str, Any]:
    record = db.get(StrategyRecord, strategy_id)
    if record is None:
        raise HTTPException(404, "전략을 찾을 수 없습니다")
    if record.status not in {"PAPER_CANDIDATE", "PAPER_ACTIVE"}:
        raise HTTPException(409, "Backtest/Walk-Forward Gate를 통과한 PAPER_CANDIDATE만 활성화됩니다")
    for item in db.scalars(
        select(StrategyRecord).where(
            StrategyRecord.strategy_key == record.strategy_key,
            StrategyRecord.status == "PAPER_ACTIVE",
            StrategyRecord.id != record.id,
        )
    ).all():
        item.status = "RETIRED"
    record.status = "PAPER_ACTIVE"
    record.role = "CHAMPION"
    record.activated_at = datetime.now(UTC).replace(tzinfo=None)
    write_audit(db, "STRATEGY_PAPER_ACTIVATED", f"{record.strategy_key} v{record.version}")
    db.commit()
    return _strategy_dict(record)


@router.get("/paper/account")
def paper_account(account_type: Literal["CHAMPION", "EXPLORATION"] = "CHAMPION",
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    account = PaperLedger(db).ensure_account(account_type)
    db.commit()
    return {
        "id": account.id,
        "name": account.name,
        "initial_cash": account.initial_cash,
        "cash": account.cash,
        "realized_pnl": account.realized_pnl,
        "currency": account.currency,
        "mode": "PAPER",
        "account_type": account.account_type,
    }


@router.get("/paper/positions")
def paper_positions(account_type: Literal["ALL", "CHAMPION", "EXPLORATION"] = "ALL",
                    db: Session = Depends(get_db),
                    settings: Settings = Depends(get_settings)) -> list[dict[str, Any]]:
    return _paper_positions(db, settings, account_type)


def _paper_positions(
    db: Session, settings: Settings, account_type: str = "ALL"
) -> list[dict[str, Any]]:
    query = select(PaperPosition).where(PaperPosition.status == "OPEN")
    if account_type != "ALL":
        query = query.where(PaperPosition.account_type == account_type)
    items = db.scalars(query.order_by(PaperPosition.id.desc())).all()
    names = _instrument_names(db, [(item.market, item.symbol) for item in items])
    v2_items = [
        {
            "id": item.id,
            "market": item.market,
            "symbol": item.symbol,
            "name": names[(item.market, item.symbol)],
            "quantity": item.quantity,
            "average_price": item.average_price,
            "last_price": item.last_price,
            "unrealized_pnl": (item.last_price - item.average_price) * item.quantity,
            "entry_at": item.entry_at,
            "strategy_id": item.strategy_id,
            "mode": "PAPER",
            "account_type": item.account_type,
            "trade_id": item.trade_id,
            "entry_reason": item.entry_reason,
            "candidate_id": item.candidate_id,
            "risk_evaluation_id": item.risk_evaluation_id,
            "strategy_horizon": item.strategy_horizon,
            "data_environment": item.data_environment,
            "highest_price": item.highest_price,
            "lowest_price": item.lowest_price,
            "stop_price": item.stop_price,
            "target_price": item.target_price,
            "mfe": item.highest_price / item.average_price - 1,
            "mae": item.lowest_price / item.average_price - 1,
            "holding_seconds": max(0, int((datetime.now(UTC).replace(tzinfo=None) - item.entry_at).total_seconds())),
            "quote_provider": item.quote_provider,
            "quote_timestamp": item.quote_timestamp,
            "quote_age_ms": item.quote_age_ms,
            "position_currency": item.position_currency,
            "account_base_currency": item.account_base_currency,
        }
        for item in items
    ]
    operational_items = list_operational_paper_positions(
        settings.operational_database_path
    )
    quote_payload = operational_market_snapshot(
        settings.operational_api_url,
        [item["symbol"] for item in operational_items],
    )
    quotes = {item["symbol"]: item for item in quote_payload.get("items", [])}
    for item in operational_items:
        quote = quotes.get(item["symbol"])
        if quote:
            item["last_price"] = float(quote["price"])
            item["unrealized_pnl"] = (
                item["last_price"] - item["average_price"]
            ) * item["quantity"]
            item["quote_timestamp"] = quote.get("timestamp")
            item["quote_freshness"] = quote.get("freshness")
    if account_type != "ALL":
        operational_items = [
            item for item in operational_items if item["account_type"] == account_type
        ]
    return v2_items + operational_items


@router.get("/paper/orders")
def paper_orders(
    limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    items = db.scalars(select(PaperOrder).order_by(PaperOrder.id.desc()).limit(limit)).all()
    names = _instrument_names(db, [(item.market, item.symbol) for item in items])
    v2_items = [
        _order_dict(item)
        | {"name": names[(item.market, item.symbol)], "source": "FUTURECO_V2"}
        for item in items
    ]
    operational_items = list_operational_paper_orders(
        settings.operational_database_path, limit=limit
    )
    return sorted(
        v2_items + operational_items,
        key=lambda item: str(item.get("created_at") or ""),
        reverse=True,
    )[:limit]


@router.get("/paper/outcomes")
def paper_outcomes(
    limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    items = db.scalars(
        select(PaperTradeOutcome).order_by(PaperTradeOutcome.id.desc()).limit(limit)
    ).all()
    names = _instrument_names(db, [(item.market, item.symbol) for item in items])
    return [
        {
            "id": item.id,
            "market": item.market,
            "symbol": item.symbol,
            "name": names[(item.market, item.symbol)],
            "net_return_pct": item.net_return_pct,
            "mfe": item.mfe,
            "mae": item.mae,
            "holding_days": item.holding_days,
            "exit_reason": item.exit_reason,
            "strategy_id": item.strategy_id,
            "strategy_version": item.strategy_version,
            "model_id": item.model_id,
            "exit_at": item.exit_at,
            "mode": "PAPER",
        }
        for item in items
    ]


@router.get("/ledger")
def ledger(
    page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=200),
    source: Literal["ALL", "MANUAL", "CHAMPION", "EXPLORATION"] = "ALL",
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = select(PaperTradeOutcome)
    count_query = select(func.count()).select_from(PaperTradeOutcome)
    if source in {"CHAMPION", "EXPLORATION"}:
        query = query.where(PaperTradeOutcome.account_type == source)
        count_query = count_query.where(PaperTradeOutcome.account_type == source)
    elif source == "MANUAL":
        query = query.where(PaperTradeOutcome.entry_reason.like("MANUAL%"))
        count_query = count_query.where(PaperTradeOutcome.entry_reason.like("MANUAL%"))
    total = db.scalar(count_query) or 0
    rows = db.scalars(query.order_by(
        PaperTradeOutcome.exit_at.desc(), PaperTradeOutcome.id.desc()
    ).offset((page - 1) * page_size).limit(page_size)).all()
    names = _instrument_names(db, [(item.market, item.symbol) for item in rows])
    return {"items": [
                _outcome_dict(item, name=names[(item.market, item.symbol)])
                for item in rows
            ], "page": page,
            "page_size": page_size, "total": total, "latest_first": True}


@router.get("/ledger/{outcome_id}")
def ledger_detail(outcome_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    item = db.get(PaperTradeOutcome, outcome_id)
    if item is None:
        raise HTTPException(404, "Outcome을 찾을 수 없습니다")
    names = _instrument_names(db, [(item.market, item.symbol)])
    return _outcome_dict(
        item, detailed=True, name=names[(item.market, item.symbol)]
    ) | {"timeline": _trade_timeline(db, item.trade_id)}


@router.get("/events")
def events(after_id: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
           db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    if after_id:
        query = select(AgentEvent).where(AgentEvent.id > after_id).order_by(AgentEvent.id)
    else:
        query = select(AgentEvent).order_by(AgentEvent.id.desc())
    return _event_dicts(db, list(db.scalars(query.limit(limit)).all()))


@router.get("/events/stream")
async def event_stream(request: Request, after_id: int = Query(0, ge=0)) -> StreamingResponse:
    header_id = request.headers.get("last-event-id")
    cursor = max(after_id, int(header_id)) if header_id and header_id.isdigit() else after_id

    async def generate():
        global ACTIVE_SSE_CLIENTS
        nonlocal cursor
        ACTIVE_SSE_CLIENTS += 1
        try:
            heartbeat = 0
            while not await request.is_disconnected():
                with SessionLocal() as stream_db:
                    rows = list(stream_db.scalars(select(AgentEvent).where(
                        AgentEvent.id > cursor
                    ).order_by(AgentEvent.id).limit(100)).all())
                    event_rows = _event_dicts(stream_db, rows)
                    for item, event_row in zip(rows, event_rows, strict=True):
                        cursor = item.id
                        body = json.dumps(event_row, ensure_ascii=False, default=str)
                        yield f"id: {item.id}\nevent: {item.event_type}\ndata: {body}\n\n"
                heartbeat += 1
                if not rows and heartbeat % 15 == 0:
                    yield ": heartbeat\n\n"
                await asyncio.sleep(1)
        finally:
            ACTIVE_SSE_CLIENTS = max(0, ACTIVE_SSE_CLIENTS - 1)

    return StreamingResponse(generate(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/live-agent/overview")
def live_agent_overview(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> dict[str, Any]:
    ledger_service = PaperLedger(db)
    accounts = ledger_service.ensure_accounts()
    db.commit()
    candidates = []
    for market in ("KR", "US"):
        candidate_date = db.scalar(select(func.max(MarketCandidate.candidate_date)).where(
            MarketCandidate.market == market
        ))
        if candidate_date:
            candidates.extend(db.scalars(select(MarketCandidate).where(
                MarketCandidate.market == market,
                MarketCandidate.candidate_date == candidate_date,
            ).order_by(MarketCandidate.final_score.desc()).limit(10)).all())
    names = _instrument_names(db, [(item.market, item.symbol) for item in candidates])
    market_data = operational_market_snapshot(settings.operational_api_url)
    return {
        "paper_only": True,
        "accounts": [{"id": item.id, "account_type": item.account_type,
                      "cash": item.cash, "realized_pnl": item.realized_pnl} for item in accounts],
        "sessions": {market: market_session(market).status for market in ("KR", "NXT", "US")},
        "candidates": [{"market": item.market, "symbol": item.symbol,
                        "name": names[(item.market, item.symbol)],
                        "type": item.candidate_type, "score": item.final_score,
                        "candidate_score": item.candidate_score,
                        "rank": item.rank, "status": item.status,
                        "strategy_id": item.strategy_id,
                        "strategy_version": item.strategy_version,
                        "market_regime": item.market_regime,
                        "matched_conditions": item.matched_conditions,
                        "data_environment": item.data_environment} for item in candidates],
        "positions": _paper_positions(db, settings, "ALL"),
        "market_data": market_data.get("provider", {}),
        "live_quotes": market_data.get("items", []),
        "decision_summary": _decision_summary(db),
    }


@router.get("/operations/console")
def operations_console(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> dict[str, Any]:
    now = datetime.now(UTC)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0).replace(tzinfo=None)
    states = list(db.scalars(select(AgentState).order_by(AgentState.agent_name)).all())
    positions = list(db.scalars(select(PaperPosition).where(
        PaperPosition.status == "OPEN"
    )).all())
    quote_payload = operational_market_snapshot(
        settings.operational_api_url, [item.symbol for item in positions]
    )
    quote_by_symbol = {item["symbol"]: item for item in quote_payload.get("items", [])}
    unrealized = 0.0
    exposure = 0.0
    for position in positions:
        quote = quote_by_symbol.get(position.symbol)
        price = float(quote.get("price", position.last_price)) if quote else position.last_price
        exposure += price * position.quantity
        unrealized += (price - position.average_price) * position.quantity
    accounts = list(db.scalars(select(PaperAccount).order_by(PaperAccount.id)).all())
    orders_today = db.scalar(select(func.count()).select_from(PaperOrder).where(
        PaperOrder.created_at >= today
    )) or 0
    outcomes_today = db.scalar(select(func.count()).select_from(PaperTradeOutcome).where(
        PaperTradeOutcome.exit_at >= today
    )) or 0
    return {
        "mode": "PAPER_ONLY",
        "runtime_profile": settings.runtime_profile.value,
        "server_time": now,
        "sessions": {market: market_session(market, now).status for market in ("KR", "NXT", "US")},
        "intervals_seconds": {
            "candidate_scan": max(30, min(60, settings.scanner_interval_seconds)),
            "position_monitor": max(3, min(5, settings.position_monitor_interval_seconds)),
            "candidate_outcome": max(5, min(15, settings.candidate_outcome_interval_seconds)),
            "pnl_stream": settings.pnl_stream_seconds,
        },
        "workers": [{"name": item.agent_name, "status": item.status,
                     "heartbeat_at": item.heartbeat_at, "last_error": item.last_error,
                     "details": item.details_json} for item in states],
        "market_data": quote_payload.get("provider", {}),
        "quote_latency_ms": _quote_latency_ms(quote_payload.get("items", []), now),
        "sse_clients": ACTIVE_SSE_CLIENTS,
        "accounts": [{"account_type": item.account_type, "cash": item.cash,
                      "realized_pnl": item.realized_pnl,
                      "daily_realized_pnl": float(db.scalar(select(func.sum(
                          PaperTradeOutcome.net_pnl
                      )).where(PaperTradeOutcome.account_id == item.id,
                              PaperTradeOutcome.exit_at >= today)) or 0.0),
                      "currency": item.currency}
                     for item in accounts],
        "open_positions": len(positions),
        "exposure": exposure,
        "unrealized_pnl": unrealized,
        "orders_today": int(orders_today),
        "closed_trades_today": int(outcomes_today),
        "decisions": _decision_summary(db),
        "first_end_to_end": _first_end_to_end(db),
        "dependency_status": {
            "market_calendar": {
                "status": "PARTIAL",
                "reason": "DST_AWARE_WEEKDAY_CALENDAR_ONLY; holiday and early-close feed unavailable",
            },
            "corporate_actions": {
                "status": "BLOCKED_BY_EXTERNAL_DEPENDENCY",
                "reason": "split/dividend/merger/delisting point-in-time feed unavailable",
            },
            "fx": {
                "status": "BLOCKED_BY_EXTERNAL_DEPENDENCY",
                "reason": "No verified FX provider; cross-currency new entries fail closed",
            },
            "bid_ask": {
                "status": "BLOCKED_BY_EXTERNAL_DEPENDENCY",
                "reason": "Current operational quote feed has no verified bid/ask depth",
            },
        },
    }


@router.get("/decisions")
def decisions(
    limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    rows = list(db.scalars(select(CandidateDecision).order_by(
        CandidateDecision.decision_at.desc(), CandidateDecision.id.desc()
    ).limit(limit)).all())
    names = _instrument_names(db, [(item.market, item.symbol) for item in rows])
    outcome_by_decision = {
        item.candidate_decision_id: item for item in db.scalars(
            select(CandidateFutureOutcome).where(
                CandidateFutureOutcome.candidate_decision_id.in_([row.id for row in rows])
            )
        ).all()
    } if rows else {}
    return [_decision_dict(item, names[(item.market, item.symbol)],
                           outcome_by_decision.get(item.id)) for item in rows]


@router.get("/decision-quality")
def decision_quality(db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = list(db.execute(select(CandidateDecision, CandidateFutureOutcome).join(
        CandidateFutureOutcome,
        CandidateFutureOutcome.candidate_decision_id == CandidateDecision.id,
    ).where(
        CandidateDecision.data_environment == "REAL_MARKET",
        CandidateFutureOutcome.data_environment == "REAL_MARKET",
    )).all())
    classifications: dict[str, int] = {}
    reasons: dict[str, dict[str, float]] = {}
    for decision, outcome in rows:
        key = outcome.classification or "PENDING"
        classifications[key] = classifications.get(key, 0) + 1
        bucket = reasons.setdefault(decision.decision_reason, {"count": 0, "return_30m_sum": 0.0})
        bucket["count"] += 1
        bucket["return_30m_sum"] += outcome.return_30m or 0.0
    return {
        "sample_count": len(rows),
        "classifications": classifications,
        "reason_performance": [{"reason": reason, "count": int(value["count"]),
                                "average_return_30m": value["return_30m_sum"] / value["count"]}
                               for reason, value in sorted(reasons.items())],
        "data_environment": "REAL_MARKET",
        "quality_status": "VALID" if len(rows) >= 20 else "SAMPLE_LOW",
    }


@router.get("/trades/{trade_id}")
def trade_detail(trade_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    timeline = _trade_timeline(db, trade_id)
    if not timeline:
        raise HTTPException(404, "거래 계보를 찾을 수 없습니다")
    return {"trade_id": trade_id, "timeline": timeline,
            "lineage": _lineage_status(db, trade_id)}


@router.get("/research/pipeline")
def research_pipeline(db: Session = Depends(get_db)) -> dict[str, Any]:
    return {
        "queue": _status_counts(db, ResearchQueue, ResearchQueue.status),
        "datasets": int(db.scalar(select(func.count()).select_from(DatasetVersion)) or 0),
        "jobs": _status_counts(db, JobRun, JobRun.status),
        "models": _status_counts(db, ModelRecord, ModelRecord.status),
        "backtests": _status_counts(db, BacktestRun, BacktestRun.status),
        "reviews": int(db.scalar(select(func.count()).select_from(ResearchResult).where(
            ResearchResult.result_type == "DAILY_MARKET_REVIEW"
        )) or 0),
    }


@router.post("/paper/orders")
def manual_paper_order(
    payload: ManualPaperOrderRequest,
    db: Session = Depends(get_db),
    _: None = Depends(require_lab_write_access),
) -> dict[str, Any]:
    instrument = db.scalar(
        select(Instrument).where(
            Instrument.market == payload.market, Instrument.symbol == payload.symbol
        )
    )
    if instrument is None:
        raise HTTPException(404, "종목을 찾을 수 없습니다")
    bar = db.scalar(
        select(DailyBar)
        .where(DailyBar.instrument_id == instrument.id)
        .order_by(DailyBar.trading_date.desc())
        .limit(1)
    )
    if bar is None:
        raise HTTPException(409, "시세가 없습니다")
    if bar.trading_date < datetime.now(UTC).date() - timedelta(days=4):
        raise HTTPException(409, "오래된 시세이므로 신규 PAPER 주문을 차단했습니다")
    now = datetime.now(UTC)
    ledger_service = PaperLedger(db)
    requested_account = db.get(PaperAccount, payload.account_id)
    account = requested_account or ledger_service.ensure_account(payload.account_type)
    request = PaperOrderRequest(
        account_id=account.id,
        market=payload.market,
        symbol=payload.symbol,
        side=payload.side,
        quantity=payload.quantity,
        quote=MarketQuote(
            market=payload.market,
            symbol=payload.symbol,
            price=bar.close,
            observed_at=now,
            source="operational_market_cache",
        ),
        idempotency_key=f"manual:{payload.account_id}:{payload.market}:{payload.symbol}:{payload.side}:{now.isoformat()}",
        reason=payload.reason,
        account_type=account.account_type,
        entry_reason=payload.reason if payload.side == OrderSide.BUY else None,
        trade_id=None,
        session=market_session(payload.market, now).status,
    )
    order, decision, fill = ledger_service.submit(request)
    db.commit()
    return {"order": _order_dict(order), "risk": asdict(decision), "filled": fill is not None}


@router.post("/paper/worker/run")
def run_paper_worker(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(require_lab_write_access),
) -> dict[str, Any]:
    if not capabilities_for(settings.runtime_profile).has("PAPER_EXECUTION"):
        raise HTTPException(409, "현재 Runtime Profile에는 PAPER_EXECUTION이 없습니다")
    return asdict(
        PaperTradingWorker(
            db, settings.runtime_profile.value, settings.operational_api_url
        ).run_cycle()
    )


@router.post("/backtests")
def run_backtest(
    payload: BacktestRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if payload.strategy_id < 0:
        return _run_operational_backtest(payload, settings)
    if not capabilities_for(settings.runtime_profile).has("BACKTEST_AGENT"):
        raise HTTPException(409, "이 Runtime에서는 무거운 Backtest가 비활성화되어 있습니다")
    record = db.get(StrategyRecord, payload.strategy_id)
    if record is None:
        raise HTTPException(404, "전략을 찾을 수 없습니다")
    bars = _load_bars(db, StrategyDefinition.model_validate(record.definition_json).markets)
    result = BacktestAgent().run(
        bars,
        StrategyDefinition.model_validate(record.definition_json),
        payload.preset,
        custom_start=payload.custom_start,
        custom_end=payload.custom_end,
    )
    run = BacktestRun(
        strategy_id=record.id,
        preset=payload.preset.value,
        start_date=result.daily_nav[0].date if result.daily_nav else date.today(),
        end_date=result.daily_nav[-1].date if result.daily_nav else date.today(),
        engine_version="futureco-event-backtest-v1",
        assumptions_json=result.assumptions,
        metrics_json=asdict(result.metrics),
        status=result.status,
        anomaly_reasons=list(result.anomaly_reasons),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return {
        "id": run.id,
        "preset": run.preset,
        "status": result.status,
        "metrics": asdict(result.metrics),
        "anomaly_reasons": result.anomaly_reasons,
        "assumptions": result.assumptions,
        "skipped": result.skipped,
        "trade_count": len(result.trades),
        "daily_nav_points": len(result.daily_nav),
    }


@router.get("/backtests")
def backtests(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> list[dict[str, Any]]:
    items = db.scalars(select(BacktestRun).order_by(BacktestRun.id.desc()).limit(100)).all()
    v2_items = [
        {
            "id": item.id,
            "strategy_id": item.strategy_id,
            "preset": item.preset,
            "status": item.status,
            "metrics": item.metrics_json,
            "anomaly_reasons": item.anomaly_reasons,
            "created_at": item.created_at,
            "source": "FUTURECO_V2",
        }
        for item in items
    ]
    operational_items = list_operational_backtests(settings.operational_database_path, limit=100)
    return sorted(
        v2_items + operational_items,
        key=lambda item: str(item.get("created_at") or ""),
        reverse=True,
    )[:100]


@router.post("/research/run")
def run_research(
    strategy_id: int | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(require_lab_write_access),
) -> dict[str, Any]:
    if not capabilities_for(settings.runtime_profile).has("RESEARCH_SUPERVISOR"):
        raise HTTPException(409, "현재 Runtime은 연구 작업을 실행하지 않습니다")
    return _job_dict(ResearchWorker(db, settings.runtime_profile.value).run_batch(strategy_id))


@router.get("/research/results")
def research_results(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    items = db.scalars(select(ResearchResult).order_by(ResearchResult.id.desc()).limit(100)).all()
    return [
        {
            "id": item.id,
            "strategy_id": item.strategy_id,
            "model_id": item.model_id,
            "type": item.result_type,
            "status": item.status,
            "score": item.score,
            "details": item.details_json,
            "created_at": item.created_at,
        }
        for item in items
    ]


@router.get("/research/learned-patterns")
def learned_patterns(db: Session = Depends(get_db)) -> dict[str, Any]:
    outcomes = list(db.scalars(select(PaperTradeOutcome).order_by(
        PaperTradeOutcome.exit_at.desc()).limit(1000)).all())
    groups: dict[str, list[PaperTradeOutcome]] = {}
    for item in outcomes:
        key = f"{item.account_type} · {item.market_regime} · {item.session}"
        groups.setdefault(key, []).append(item)
    cards = []
    for key, rows in groups.items():
        values = [row.net_return_pct for row in rows]
        wins = [value for value in values if value > 0]
        losses = [value for value in values if value < 0]
        cards.append({
            "pattern": key, "sample_count": len(rows),
            "win_rate": len(wins) / len(rows),
            "expectancy": sum(values) / len(rows),
            "profit_factor": sum(wins) / abs(sum(losses)) if losses else (999.0 if wins else 0.0),
            "evidence": "paper_trade_outcomes",
        })
    cards.sort(key=lambda item: (item["sample_count"], item["expectancy"]), reverse=True)
    return {"items": cards, "minimum_sample_for_decision": 20,
            "note": "실제 Outcome 통계만 표시하며 표본 부족 시 승격 근거로 사용하지 않습니다"}


@router.get("/models")
def models(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [
        _model_dict(item)
        for item in db.scalars(select(ModelRecord).order_by(ModelRecord.id.desc()).limit(100)).all()
    ]


@router.get("/audit")
def audit_logs(
    limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    items = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all()
    return [
        {
            "id": item.id,
            "event_type": item.event_type,
            "severity": item.severity,
            "actor": item.actor,
            "message": item.message,
            "metadata": item.metadata_json,
            "created_at": item.created_at,
        }
        for item in items
    ]


@router.get("/sync/{stream}")
def sync_download(
    stream: str,
    after: int = Query(0, ge=0),
    authorization: str | None = Header(None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    _authorize_sync(authorization, settings)
    items: list[dict[str, Any]]
    if stream == "paper-outcomes":
        rows = db.scalars(
            select(PaperTradeOutcome).where(PaperTradeOutcome.id > after).limit(1000)
        ).all()
        items = [{column.name: getattr(row, column.name) for column in row.__table__.columns} for row in rows]
    elif stream == "decision-quality":
        rows = db.execute(
            select(CandidateDecision, CandidateFutureOutcome)
            .outerjoin(
                CandidateFutureOutcome,
                CandidateFutureOutcome.candidate_decision_id == CandidateDecision.id,
            )
            .where(CandidateDecision.id > after)
            .order_by(CandidateDecision.id)
            .limit(1000)
        ).all()
        items = [
            {
                "id": decision.id,
                "candidate_id": decision.candidate_id,
                "market": decision.market,
                "symbol": decision.symbol,
                "candidate_date": decision.candidate_date,
                "candidate_rank": decision.candidate_rank,
                "candidate_type": decision.candidate_type,
                "strategy_id": decision.strategy_id,
                "strategy_version": decision.strategy_version,
                "strategy_horizon": decision.strategy_horizon,
                "decision": decision.decision,
                "decision_reason": decision.decision_reason,
                "decision_at": decision.decision_at,
                "price_at_decision": decision.price_at_decision,
                "market_regime": decision.market_regime,
                "matched_conditions": decision.matched_conditions,
                "feature_snapshot": decision.feature_snapshot,
                "data_environment": decision.data_environment,
                "future_outcome": (
                    {column.name: getattr(future, column.name)
                     for column in future.__table__.columns}
                    if future else None
                ),
            }
            for decision, future in rows
        ]
    elif stream == "research-queue":
        rows = db.scalars(select(ResearchQueue).where(
            ResearchQueue.id > after
        ).order_by(ResearchQueue.id).limit(1000)).all()
        items = [
            {column.name: getattr(row, column.name) for column in row.__table__.columns}
            for row in rows
        ]
    elif stream == "strategies":
        rows = db.scalars(select(StrategyRecord).where(StrategyRecord.id > after).limit(1000)).all()
        items = [_strategy_dict(row) for row in rows]
    elif stream == "models":
        rows = db.scalars(select(ModelRecord).where(ModelRecord.id > after).limit(1000)).all()
        items = [_model_dict(row) for row in rows]
    elif stream == "market-data":
        rows = db.execute(
            select(DailyBar, Instrument)
            .join(Instrument, Instrument.id == DailyBar.instrument_id)
            .where(DailyBar.id > after)
            .limit(1000)
        ).all()
        items = [
            {
                "id": bar.id,
                "market": instrument.market,
                "symbol": instrument.symbol,
                "trading_date": bar.trading_date,
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
                "adjusted_close": bar.adjusted_close,
                "volume": bar.volume,
                "is_final": bar.is_final,
            }
            for bar, instrument in rows
        ]
    elif stream == "features":
        items = []
    else:
        raise HTTPException(404, "지원하지 않는 sync stream")
    next_cursor = max([int(item.get("id", after)) for item in items], default=after)
    return {"items": items, "next_cursor": str(next_cursor)}


@router.post("/sync/{stream}")
def sync_upload(
    stream: str,
    payload: SyncPayload,
    authorization: str | None = Header(None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    _authorize_sync(authorization, settings)
    allowed = {"research-results", "candidate-strategies", "candidate-models", "backtests", "walk-forward"}
    if stream not in allowed:
        raise HTTPException(404, "지원하지 않는 sync stream")
    for item in payload.items:
        db.add(
            ResearchResult(
                result_type=f"SYNC_{stream.upper().replace('-', '_')}",
                status=str(item.get("status", "RECEIVED"))[:40],
                score=float(item["score"]) if item.get("score") is not None else None,
                details_json=item,
            )
        )
    write_audit(db, "RESEARCH_SYNC_RECEIVED", f"{stream}: {len(payload.items)} items")
    db.commit()
    return {"accepted": len(payload.items), "next_cursor": str(int(payload.cursor or "0") + len(payload.items))}


def _authorize_sync(authorization: str | None, settings: Settings) -> None:
    expected = settings.cloud_sync_token
    supplied = authorization.removeprefix("Bearer ") if authorization else ""
    if not expected or not hmac.compare_digest(supplied, expected):
        raise HTTPException(401, "Cloud Sync 인증에 실패했습니다")


def _load_bars(db: Session, markets: list[str]) -> dict[str, list[MarketBar]]:
    rows = db.execute(
        select(Instrument, DailyBar)
        .join(DailyBar, DailyBar.instrument_id == Instrument.id)
        .where(Instrument.market.in_(markets), Instrument.is_active.is_(True))
        .order_by(Instrument.symbol, DailyBar.trading_date)
    ).all()
    result: dict[str, list[MarketBar]] = {}
    for instrument, bar in rows:
        key = f"{instrument.market}:{instrument.symbol}"
        result.setdefault(key, []).append(
            MarketBar(
                symbol=instrument.symbol,
                market=instrument.market,
                trading_date=bar.trading_date,
                open=bar.open,
                high=bar.high,
                low=bar.low,
                close=bar.close,
                adjusted_close=bar.adjusted_close,
                volume=bar.volume,
                is_final=bar.is_final,
            )
        )
    return result


def _run_operational_backtest(
    payload: BacktestRequest, settings: Settings
) -> dict[str, Any]:
    if not settings.operational_api_url:
        raise HTTPException(409, "운영 백테스트 엔진 연결이 설정되지 않았습니다")
    latest = latest_operational_market_date(settings.operational_database_path) or date.today()
    durations = {
        # The operational engine requires at least 30 completed sessions.
        # Forty-five calendar days supplies roughly one trading month.
        BacktestPreset.FAST_1M: 45,
        BacktestPreset.SHORT_3M: 93,
        BacktestPreset.MEDIUM_6M: 186,
        BacktestPreset.ROBUST_1Y: 366,
    }
    if payload.preset == BacktestPreset.CUSTOM:
        start, end = payload.custom_start, payload.custom_end
    elif payload.preset in durations:
        start, end = latest - timedelta(days=durations[payload.preset]), latest
    else:
        start, end = None, None
    request_body = {
        "strategy_id": abs(payload.strategy_id),
        "start_date": start.isoformat() if start else None,
        "end_date": end.isoformat() if end else None,
    }
    try:
        response = httpx.post(
            f"{settings.operational_api_url.rstrip('/')}/api/v1/backtests",
            json=request_body,
            timeout=120,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"운영 백테스트 엔진 호출 실패: {exc}") from exc
    body = response.json()
    result = body.get("result", {})
    return {
        "id": f"OP-{body.get('id')}",
        "preset": payload.preset.value,
        "status": body.get("status", "COMPLETED"),
        "metrics": {
            "total_return": result.get("total_return"),
            "cagr": result.get("annualized_return"),
            "mdd": result.get("max_drawdown"),
            "win_rate": result.get("win_rate"),
            "profit_factor": result.get("profit_factor"),
            "trade_count": result.get("trade_count", 0),
        },
        "anomaly_reasons": result.get("anomaly_reasons", []),
        "assumptions": {
            "engine_version": result.get("engine_version"),
            "signal": "DAILY_CLOSE_FINAL",
            "entry": "NEXT_OPEN",
        },
        "trade_count": result.get("trade_count", 0),
        "source": "OPERATIONAL_V1",
    }


def _strategy_dict(item: StrategyRecord) -> dict[str, Any]:
    return {
        "id": item.id,
        "strategy_key": item.strategy_key,
        "version": item.version,
        "parent_strategy_version": item.parent_strategy_version,
        "name": item.name,
        "definition": item.definition_json,
        "definition_hash": item.definition_hash,
        "backtest_score": item.backtest_score,
        "walk_forward_score": item.walk_forward_score,
        "paper_score": item.paper_score,
        "status": item.status,
        "created_at": item.created_at,
        "created_by": item.created_by,
        "category": item.category,
        "horizon": item.horizon,
        "role": item.role,
        "previous_champion_id": item.previous_champion_id,
        "activated_at": item.activated_at,
        "degraded_at": item.degraded_at,
        "source": "FUTURECO_V2",
    }


def _model_dict(item: ModelRecord) -> dict[str, Any]:
    return {
        "id": item.id,
        "model_key": item.model_key,
        "version": item.version,
        "dataset_version": item.dataset_version,
        "feature_version": item.feature_version,
        "target_horizon_days": item.target_horizon_days,
        "metrics": item.metrics_json,
        "baseline_accuracy": item.baseline_accuracy,
        "backtest_score": item.backtest_score,
        "walk_forward_score": item.walk_forward_score,
        "paper_score": item.paper_score,
        "status": item.status,
        "created_at": item.created_at,
        "model_scope": item.model_scope,
    }


def _order_dict(item: PaperOrder) -> dict[str, Any]:
    return {
        "id": item.id,
        "market": item.market,
        "symbol": item.symbol,
        "side": item.side,
        "quantity": item.quantity,
        "market_price": item.market_price,
        "fill_price": item.fill_price,
        "fee": item.fee,
        "tax": item.tax,
        "slippage": item.slippage,
        "status": item.status,
        "execution_mode": item.execution_mode,
        "reason": item.reason,
        "created_at": item.created_at,
        "account_type": item.account_type,
        "trade_id": item.trade_id,
        "signal_id": item.signal_id,
        "decision_id": item.decision_id,
        "candidate_id": item.candidate_id,
        "risk_evaluation_id": item.risk_evaluation_id,
        "strategy_id": item.strategy_id,
        "strategy_version": item.strategy_version,
        "model_id": item.model_id,
        "strategy_horizon": item.strategy_horizon,
        "data_environment": item.data_environment,
        "quote_provider": item.quote_provider,
        "quote_timestamp": item.quote_timestamp,
        "quote_age_ms": item.quote_age_ms,
        "quote_price": item.quote_price,
        "position_currency": item.position_currency,
        "account_base_currency": item.account_base_currency,
        "fx_rate": item.fx_rate,
        "sell_trigger": item.sell_trigger,
        "trigger_value": item.trigger_value,
        "current_value": item.current_value,
        "strategy_state": item.strategy_state,
    }


def _outcome_dict(
    item: PaperTradeOutcome, *, detailed: bool = False, name: str | None = None
) -> dict[str, Any]:
    data = {
        "id": item.id, "market": item.market, "symbol": item.symbol,
        "name": name or item.symbol,
        "account_type": item.account_type, "entry_price": item.entry_price,
        "exit_price": item.exit_price, "quantity": item.quantity,
        "net_pnl": item.net_pnl, "entry_at": item.entry_at, "exit_at": item.exit_at,
        "gross_return_pct": item.gross_return_pct, "net_return_pct": item.net_return_pct,
        "holding_seconds": item.holding_seconds, "holding_minutes": item.holding_minutes,
        "holding_days": item.holding_days, "exit_reason": item.exit_reason,
        "entry_reason": item.entry_reason, "strategy_id": item.strategy_id,
        "strategy_version": item.strategy_version, "model_id": item.model_id,
        "trade_id": item.trade_id, "signal_id": item.signal_id,
        "decision_id": item.decision_id, "session": item.session, "mode": "PAPER",
        "candidate_id": item.candidate_id,
        "risk_evaluation_id": item.risk_evaluation_id,
        "strategy_horizon": item.strategy_horizon,
        "data_environment": item.data_environment,
        "position_currency": item.position_currency,
        "account_base_currency": item.account_base_currency,
        "fx_rate_at_entry": item.fx_rate_at_entry,
        "fx_rate_at_exit": item.fx_rate_at_exit,
        "sell_trigger": item.sell_trigger,
        "trigger_value": item.trigger_value,
        "current_value": item.current_value,
        "strategy_state": item.strategy_state,
    }
    if detailed:
        data.update({"mfe": item.mfe, "mae": item.mae, "fees": item.fees,
                     "tax": item.tax, "slippage": item.slippage,
                     "market_regime": item.market_regime,
                     "feature_snapshot": item.feature_snapshot,
                     "premarket_features": item.premarket_features,
                     "opening_features": item.opening_features,
                     "matched_conditions": item.matched_conditions,
                     "ai_probability": item.ai_probability,
                     "signal_score": item.signal_score, "risk_result": item.risk_result})
    return data


def _decision_dict(
    item: CandidateDecision,
    name: str,
    outcome: CandidateFutureOutcome | None,
) -> dict[str, Any]:
    return {
        "id": item.id, "candidate_id": item.candidate_id,
        "market": item.market, "symbol": item.symbol, "name": name,
        "candidate_date": item.candidate_date, "candidate_rank": item.candidate_rank,
        "candidate_type": item.candidate_type, "candidate_score": item.candidate_score,
        "strategy_id": item.strategy_id, "strategy_version": item.strategy_version,
        "strategy_horizon": item.strategy_horizon,
        "decision": item.decision, "reason": item.decision_reason,
        "decision_at": item.decision_at, "price": item.price_at_decision,
        "quote_provider": item.quote_provider, "quote_timestamp": item.quote_timestamp,
        "quote_age_ms": item.quote_age_ms, "signal_score": item.signal_score,
        "ai_probability": item.ai_probability, "risk_status": item.risk_status,
        "market_regime": item.market_regime, "matched_conditions": item.matched_conditions,
        "data_environment": item.data_environment, "trade_id": item.trade_id,
        "signal_id": item.signal_id, "risk_evaluation_id": item.risk_evaluation_id,
        "future_outcome_status": item.future_outcome_status,
        "future_outcome": ({
            "return_5m": outcome.return_5m, "return_10m": outcome.return_10m,
            "return_30m": outcome.return_30m, "return_60m": outcome.return_60m,
            "mfe": outcome.mfe, "mae": outcome.mae,
            "classification": outcome.classification,
        } if outcome else None),
    }


def _decision_summary(db: Session) -> dict[str, Any]:
    today = datetime.now(UTC).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
    rows = db.execute(select(
        CandidateDecision.decision, CandidateDecision.decision_reason, func.count()
    ).where(
        CandidateDecision.decision_at >= today,
        CandidateDecision.data_environment == "REAL_MARKET",
    ).group_by(CandidateDecision.decision, CandidateDecision.decision_reason)).all()
    by_decision: dict[str, int] = {}
    by_reason: dict[str, int] = {}
    for decision, reason, count in rows:
        by_decision[decision] = by_decision.get(decision, 0) + int(count)
        by_reason[reason] = by_reason.get(reason, 0) + int(count)
    return {"by_decision": by_decision, "by_reason": by_reason,
            "total": sum(by_decision.values()), "data_environment": "REAL_MARKET"}


def _trade_timeline(db: Session, trade_id: str | None) -> list[dict[str, Any]]:
    if not trade_id:
        return []
    timeline: list[dict[str, Any]] = []
    signals = list(db.scalars(select(SignalRecord).where(
        SignalRecord.trade_id == trade_id
    )).all())
    orders = list(db.scalars(select(PaperOrder).where(
        PaperOrder.trade_id == trade_id
    )).all())
    outcomes = list(db.scalars(select(PaperTradeOutcome).where(
        PaperTradeOutcome.trade_id == trade_id
    )).all())
    candidate_ids = {item.candidate_id for item in signals + orders + outcomes if item.candidate_id}
    candidates = list(db.scalars(select(MarketCandidate).where(
        MarketCandidate.id.in_(candidate_ids)
    )).all()) if candidate_ids else []
    decisions = list(db.scalars(select(CandidateDecision).where(
        CandidateDecision.trade_id == trade_id
    )).all())
    risks = list(db.scalars(select(RiskEvaluation).where(
        RiskEvaluation.trade_id == trade_id
    )).all())
    snapshots = list(db.scalars(select(PositionSnapshot).where(
        PositionSnapshot.trade_id == trade_id
    )).all())
    events = list(db.scalars(select(AgentEvent).where(
        AgentEvent.trade_id == trade_id
    )).all())
    for item in candidates:
        timeline.append({"at": item.created_at, "type": "CANDIDATE",
                         "id": item.id, "status": item.status,
                         "details": {"rank": item.rank, "type": item.candidate_type,
                                     "score": item.candidate_score,
                                     "matched_conditions": item.matched_conditions}})
    for item in decisions:
        timeline.append({"at": item.decision_at, "type": "DECISION", "id": item.id,
                         "status": item.decision,
                         "details": {"reason": item.decision_reason,
                                     "risk_status": item.risk_status}})
    for item in signals:
        timeline.append({"at": item.signal_at, "type": "SIGNAL", "id": item.id,
                         "status": item.action,
                         "details": {"score": item.signal_score,
                                     "matched_conditions": item.matched_conditions}})
    for item in risks:
        timeline.append({"at": item.evaluated_at, "type": "RISK", "id": item.id,
                         "status": "APPROVED" if item.allowed else "BLOCKED",
                         "details": item.result_json})
    for item in orders:
        timeline.append({"at": item.created_at, "type": f"ORDER_{item.side}", "id": item.id,
                         "status": item.status,
                         "details": {"fill_price": item.fill_price, "quantity": item.quantity,
                                     "reason": item.reason, "sell_trigger": item.sell_trigger,
                                     "quote_provider": item.quote_provider,
                                     "quote_age_ms": item.quote_age_ms}})
    for item in snapshots:
        timeline.append({"at": item.observed_at, "type": "POSITION_SNAPSHOT", "id": item.id,
                         "status": "OPEN",
                         "details": {"price": item.price, "pnl_pct": item.unrealized_pnl_pct,
                                     "mfe": item.mfe, "mae": item.mae,
                                     "holding_seconds": item.holding_seconds}})
    for item in outcomes:
        timeline.append({"at": item.exit_at, "type": "OUTCOME", "id": item.id,
                         "status": "CLOSED", "details": _outcome_dict(item, detailed=True)})
    for item in events:
        timeline.append({"at": item.occurred_at, "type": f"EVENT_{item.event_type}",
                         "id": item.id, "status": item.event_type,
                         "details": item.payload_json})
    return sorted(timeline, key=lambda item: (item["at"] or datetime.min, str(item["type"])))


def _lineage_status(db: Session, trade_id: str) -> dict[str, Any]:
    outcome = db.scalar(select(PaperTradeOutcome).where(
        PaperTradeOutcome.trade_id == trade_id
    ).order_by(PaperTradeOutcome.id.desc()).limit(1))
    order = db.scalar(select(PaperOrder).where(
        PaperOrder.trade_id == trade_id
    ).order_by(PaperOrder.id).limit(1))
    signal = db.scalar(select(SignalRecord).where(
        SignalRecord.trade_id == trade_id
    ).order_by(SignalRecord.id).limit(1))
    source = outcome or order
    identifiers = {
        "trade_id": trade_id,
        "candidate_id": getattr(source, "candidate_id", None),
        "decision_id": getattr(source, "decision_id", None),
        "signal_id": getattr(source, "signal_id", None) or (signal.id if signal else None),
        "risk_evaluation_id": getattr(source, "risk_evaluation_id", None),
        "strategy_id": getattr(source, "strategy_id", None),
        "strategy_version": getattr(source, "strategy_version", None),
        "model_id": getattr(source, "model_id", None),
        "dataset_version": getattr(outcome, "dataset_version", None),
    }
    required_identifiers = (
        "trade_id", "candidate_id", "decision_id", "signal_id",
        "risk_evaluation_id", "strategy_id", "strategy_version", "dataset_version",
    )
    missing = [key for key in required_identifiers if identifiers.get(key) is None]
    position = db.scalar(select(PaperPosition).where(PaperPosition.trade_id == trade_id).limit(1))
    buy_order = db.scalar(select(PaperOrder).where(
        PaperOrder.trade_id == trade_id, PaperOrder.side == "BUY", PaperOrder.status == "FILLED"
    ).limit(1))
    sell_order = db.scalar(select(PaperOrder).where(
        PaperOrder.trade_id == trade_id, PaperOrder.side == "SELL", PaperOrder.status == "FILLED"
    ).limit(1))
    structures = {"buy_order": bool(buy_order), "position": bool(position),
                  "sell_order": bool(sell_order), "outcome": bool(outcome)}
    missing.extend(key for key, present in structures.items() if not present)
    return {"status": "COMPLETE" if not missing else "PARTIAL",
            "identifiers": identifiers, "missing": missing,
            "structures": structures,
            "data_environment": getattr(source, "data_environment", None)}


def _first_end_to_end(db: Session) -> dict[str, Any]:
    outcome = db.scalar(select(PaperTradeOutcome).where(
        PaperTradeOutcome.data_environment == "REAL_MARKET"
    ).order_by(PaperTradeOutcome.exit_at).limit(1))
    if outcome is None:
        return {"status": "AWAITING_FIRST_COMPLETED_TRADE",
                "reason": "NO_COMPLETED_REAL_MARKET_PAPER_TRADE"}
    lineage = _lineage_status(db, outcome.trade_id or "")
    return {"status": "VALIDATED" if lineage["status"] == "COMPLETE" else "PARTIAL",
            "outcome_id": outcome.id, "trade_id": outcome.trade_id, "lineage": lineage}


def _quote_latency_ms(items: list[dict[str, Any]], now: datetime) -> dict[str, Any]:
    ages: list[int] = []
    for item in items:
        raw = item.get("timestamp")
        if not raw:
            continue
        observed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=UTC)
        ages.append(max(0, int((now - observed).total_seconds() * 1000)))
    return {"sample_count": len(ages), "min": min(ages) if ages else None,
            "average": sum(ages) / len(ages) if ages else None,
            "max": max(ages) if ages else None}


def _status_counts(db: Session, model: Any, column: Any) -> dict[str, int]:
    return {str(status): int(count) for status, count in db.execute(
        select(column, func.count()).select_from(model).group_by(column)
    ).all()}


def _instrument_names(
    db: Session, pairs: list[tuple[str | None, str | None]]
) -> dict[tuple[str | None, str | None], str]:
    """Resolve the persisted display name for every market/symbol pair."""
    normalized = list(dict.fromkeys(pairs))
    symbols = sorted({symbol for _, symbol in normalized if symbol})
    if not symbols:
        return {pair: pair[1] or "종목명 미확인" for pair in normalized}
    rows = db.execute(
        select(Instrument.market, Instrument.symbol, Instrument.name).where(
            Instrument.symbol.in_(symbols)
        )
    ).all()
    exact = {
        (market, symbol): display_name(market, symbol, name)
        for market, symbol, name in rows
    }
    by_symbol: dict[str, str] = {}
    for _, symbol, name in rows:
        by_symbol.setdefault(symbol, display_name(None, symbol, name))
    return {
        pair: exact.get(pair) or by_symbol.get(pair[1] or "") or pair[1]
        or "종목명 미확인"
        for pair in normalized
    }


def _event_dicts(db: Session, items: list[AgentEvent]) -> list[dict[str, Any]]:
    names = _instrument_names(db, [(item.market, item.symbol) for item in items])
    return [
        event_to_dict(item) | {"name": names[(item.market, item.symbol)]}
        for item in items
    ]


def _job_dict(item: JobRun) -> dict[str, Any]:
    return {
        "id": item.id,
        "job_type": item.job_type,
        "status": item.status,
        "progress": item.progress,
        "result": item.result_json,
        "created_at": item.created_at,
        "started_at": item.started_at,
        "finished_at": item.finished_at,
        "error_code": item.error_code,
        "error_message": item.error_message,
    }
