from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.condition_engine import build_registry
from app.domain.schemas.screener import (
    ConditionDefinition,
    ConditionGroup,
    ScreenerRequest,
    ScreenerResult,
    ScreenerResultItem,
    ScreenerSignal,
    SparkPoint,
)
from app.infrastructure.database.models import DailyBar, Instrument, TechnicalIndicator


class ScreenerService:
    def __init__(self, db: Session):
        self.db = db
        self.registry = build_registry()

    def run(self, request: ScreenerRequest) -> ScreenerResult:
        instruments = self.db.scalars(
            select(Instrument).where(
                Instrument.market.in_(request.markets), Instrument.is_active.is_(True)
            )
        ).all()
        snapshots = [self._snapshot(item) for item in instruments]
        root = ConditionGroup(
            logic=request.logic, conditions=request.conditions, groups=request.groups
        )
        unique: dict[tuple[str, str, str], dict[str, Any]] = {}
        for snapshot in snapshots:
            if snapshot is None or not self.registry.evaluate_group(snapshot, root):
                continue
            snapshot["matched_signals"] = self._matched_signals(snapshot, root)
            key = (snapshot["market"], snapshot["exchange"], snapshot["symbol"])
            existing = unique.get(key)
            if existing is None:
                unique[key] = snapshot
            else:
                known = {self._signal_key(signal) for signal in existing["matched_signals"]}
                existing["matched_signals"].extend(
                    signal
                    for signal in snapshot["matched_signals"]
                    if self._signal_key(signal) not in known
                )
        matched = list(unique.values())
        reverse = request.sort.direction == "desc"
        field = request.sort.field
        matched.sort(
            key=lambda item: (
                item.get(field) is not None,
                item.get(field) if item.get(field) is not None else 0,
            ),
            reverse=reverse,
        )
        total_unique_instruments = len(matched)
        total_signals = sum(len(item["matched_signals"]) for item in matched)
        start = (request.page - 1) * request.page_size
        page_items = matched[start : start + request.page_size]
        return ScreenerResult(
            items=[self._to_result(item) for item in page_items],
            total_unique_instruments=total_unique_instruments,
            total_signals=total_signals,
            page=request.page,
            page_size=request.page_size,
            has_next=start + request.page_size < total_unique_instruments,
            applied_filters={
                "markets": request.markets,
                "logic": request.logic,
                "conditions": [item.model_dump(mode="json") for item in request.conditions],
                "groups": [item.model_dump(mode="json") for item in request.groups],
            },
            generated_at=datetime.now(ZoneInfo("Asia/Seoul")),
        )

    def _snapshot(self, instrument: Instrument) -> dict[str, Any] | None:
        bars = list(
            reversed(
                self.db.scalars(
                    select(DailyBar)
                    .where(DailyBar.instrument_id == instrument.id)
                    .order_by(DailyBar.trading_date.desc())
                    .limit(260)
                ).all()
            )
        )
        indicators = list(
            reversed(
                self.db.scalars(
                    select(TechnicalIndicator)
                    .where(TechnicalIndicator.instrument_id == instrument.id)
                    .order_by(TechnicalIndicator.trading_date.desc())
                    .limit(260)
                ).all()
            )
        )
        if len(bars) < 2 or len(indicators) < 2:
            return None
        previous_bar, current_bar = bars[-2], bars[-1]
        previous, current = indicators[-2], indicators[-1]
        volume_ratio_20 = current_bar.volume / current.volume_ma20 if current.volume_ma20 else None
        signals: list[dict[str, Any]] = []
        for short_window in (5,):
            for long_window in (20, 60, 120):
                prev_short = getattr(previous, f"ma{short_window}")
                prev_long = getattr(previous, f"ma{long_window}")
                curr_short = getattr(current, f"ma{short_window}")
                curr_long = getattr(current, f"ma{long_window}")
                if None in (prev_short, prev_long, curr_short, curr_long):
                    continue
                direction = None
                if prev_short <= prev_long and curr_short > curr_long:
                    direction = "up"
                elif prev_short >= prev_long and curr_short < curr_long:
                    direction = "down"
                if direction:
                    signals.append(
                        {
                            "short_window": short_window,
                            "long_window": long_window,
                            "direction": direction,
                            "signal_date": current.trading_date,
                            "previous_short_value": prev_short,
                            "previous_long_value": prev_long,
                            "current_short_value": curr_short,
                            "current_long_value": curr_long,
                            "distance_pct": ((curr_short - curr_long) / curr_long) * 100,
                            "volume_ratio_20": volume_ratio_20,
                            "is_confirmed": current_bar.is_final,
                            "type": "ma_cross",
                            "label": f"{short_window}→{long_window} {'상향' if direction == 'up' else '하향'} 돌파",
                        }
                    )
        change_pct = (
            ((current_bar.close / previous_bar.close) - 1) * 100 if previous_bar.close else 0
        )
        snapshot: dict[str, Any] = {
            column.name: getattr(instrument, column.name) for column in Instrument.__table__.columns
        }
        snapshot.update(
            {
                "current_price": current_bar.close,
                "change_pct": change_pct,
                "volume": current_bar.volume,
                "trading_value": current_bar.trading_value,
                "volume_ratio_20": volume_ratio_20,
                "volume_ratio_5": current_bar.volume / current.volume_ma5
                if current.volume_ma5
                else None,
                "rsi14": current.rsi14,
                "ma5": current.ma5,
                "ma20": current.ma20,
                "ma60": current.ma60,
                "ma120": current.ma120,
                "signals": signals,
                "data_date": current_bar.trading_date,
                "is_final": current_bar.is_final,
                "bar_history": [
                    {
                        "date": bar.trading_date,
                        "open": bar.open,
                        "high": bar.high,
                        "low": bar.low,
                        "close": bar.close,
                        "volume": bar.volume,
                        "is_final": bar.is_final,
                    }
                    for bar in bars
                ],
                "indicator_history": [
                    {
                        "date": row.trading_date,
                        "ma5": row.ma5,
                        "ma20": row.ma20,
                        "ma60": row.ma60,
                        "ma120": row.ma120,
                        "rsi14": row.rsi14,
                        "bollinger_upper": row.bollinger_upper,
                        "bollinger_lower": row.bollinger_lower,
                    }
                    for row in indicators
                ],
                "sparkline": [{"date": bar.trading_date, "close": bar.close} for bar in bars[-30:]],
            }
        )
        return snapshot

    def _matched_signals(
        self, snapshot: dict[str, Any], group: ConditionGroup
    ) -> list[dict[str, Any]]:
        signals: list[dict[str, Any]] = []
        for definition in group.conditions:
            if not self.registry.evaluate(snapshot, definition):
                continue
            signals.extend(self._signals_for_condition(snapshot, definition))
        for child in group.groups:
            if self.registry.evaluate_group(snapshot, child):
                signals.extend(self._matched_signals(snapshot, child))
        unique: dict[tuple[object, ...], dict[str, Any]] = {}
        for signal in signals:
            unique[self._signal_key(signal)] = signal
        return list(unique.values())

    @staticmethod
    def _signal_key(signal: dict[str, Any]) -> tuple[object, ...]:
        return (
            signal.get("type"),
            signal.get("short_window"),
            signal.get("long_window"),
            signal.get("direction"),
            signal.get("signal_date"),
            signal.get("label"),
        )

    @staticmethod
    def _signals_for_condition(
        snapshot: dict[str, Any], definition: ConditionDefinition
    ) -> list[dict[str, Any]]:
        if definition.params.get("emit_signal") is False:
            return []
        if definition.type.value == "ma_cross":
            params = definition.params
            raw_long = params.get("long_windows", params.get("long_window", 20))
            long_windows = set(raw_long if isinstance(raw_long, list) else [raw_long])
            return [
                signal
                for signal in snapshot["signals"]
                if signal["short_window"] == int(params.get("short_window", 5))
                and signal["long_window"] in {int(value) for value in long_windows}
                and signal["direction"] == params.get("direction", "up")
                and (not params.get("confirmed_only", True) or signal["is_confirmed"])
            ]
        labels = {
            "pullback": "상승 추세의 눌림목 조건 충족",
            "box_breakout": "박스 상단을 거래량과 함께 돌파",
            "period_breakout": "최근 고점을 종가로 돌파",
            "oversold_rebound": "RSI 과매도 구간에서 반등",
            "ma_alignment_start": "최근 5일 안에 정배열 시작",
            "volatility_squeeze_breakout": "변동성 수축 뒤 상단 돌파",
            "long_bottom_breakout": "장기 바닥권에서 120일선 회복",
            "volume_pullback": "거래량이 줄어든 눌림목",
            "gap_hold": "갭 상승 후 시가 위 흐름 유지",
            "volume_ratio": "거래량 평균 대비 기준 충족",
            "volume_surge": "거래량 급증 기준 충족",
            "trading_value": "최소 거래대금 기준 충족",
            "is_halted": "거래정지 제외 기준 충족",
        }
        return [
            {
                "type": definition.type.value,
                "label": labels.get(definition.type.value, f"{definition.type.value} 조건 충족"),
                "signal_date": snapshot["data_date"],
                "volume_ratio_20": snapshot.get("volume_ratio_20"),
                "is_confirmed": snapshot["is_final"],
            }
        ]

    @staticmethod
    def _to_result(snapshot: dict[str, Any]) -> ScreenerResultItem:
        return ScreenerResultItem(
            instrument_id=snapshot["id"],
            market=snapshot["market"],
            exchange=snapshot["exchange"],
            symbol=snapshot["symbol"],
            name=snapshot["name"],
            currency=snapshot["currency"],
            sector=snapshot["sector"],
            current_price=snapshot["current_price"],
            change_pct=snapshot["change_pct"],
            market_cap=snapshot["market_cap"],
            volume_ratio_20=snapshot["volume_ratio_20"],
            rsi14=snapshot["rsi14"],
            data_date=snapshot["data_date"],
            is_final=snapshot["is_final"],
            signals=[ScreenerSignal.model_validate(item) for item in snapshot["matched_signals"]],
            sparkline=[SparkPoint.model_validate(item) for item in snapshot["sparkline"]],
        )
