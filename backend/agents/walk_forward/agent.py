from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from statistics import mean

from shared.backtest import BacktestEngine, BacktestResult
from shared.schemas import MarketBar, StrategyDefinition


@dataclass(frozen=True, slots=True)
class WalkForwardWindow:
    train_start: date
    train_end: date
    test_start: date
    test_end: date
    result: BacktestResult


@dataclass(frozen=True, slots=True)
class WalkForwardResult:
    windows: tuple[WalkForwardWindow, ...]
    score: float
    status: str


class WalkForwardAgent:
    name = "WALK_FORWARD_AGENT"

    def __init__(self, engine: BacktestEngine | None = None):
        self.engine = engine or BacktestEngine()

    def run(
        self,
        bars_by_symbol: Mapping[str, Iterable[MarketBar]],
        strategy: StrategyDefinition,
        *,
        train_bars: int = 120,
        test_bars: int = 30,
        step_bars: int = 30,
    ) -> WalkForwardResult:
        materialized = {key: list(value) for key, value in bars_by_symbol.items()}
        dates = sorted({bar.trading_date for bars in materialized.values() for bar in bars})
        windows: list[WalkForwardWindow] = []
        cursor = train_bars
        while cursor + test_bars <= len(dates):
            train_dates = dates[cursor - train_bars : cursor]
            test_dates = dates[cursor : cursor + test_bars]
            if train_dates[-1] >= test_dates[0]:
                raise AssertionError("Walk-Forward train에 future data가 포함되었습니다")
            test_set = set(test_dates)
            # Warm-up train bars are supplied only for point-in-time indicators;
            # NAV and trades are filtered to the OOS test slice below.
            warm_start = max(0, cursor - 120)
            allowed = set(dates[warm_start : cursor + test_bars])
            run = self.engine.run(
                {
                    symbol: [bar for bar in bars if bar.trading_date in allowed]
                    for symbol, bars in materialized.items()
                },
                strategy,
            )
            oos_trades = tuple(item for item in run.trades if item.entry_date in test_set)
            oos_nav = tuple(item for item in run.daily_nav if item.date in test_set)
            if oos_nav:
                total_return = oos_nav[-1].nav / oos_nav[0].nav - 1
            else:
                total_return = 0.0
            adjusted = BacktestResult(
                metrics=replace(
                    run.metrics, total_return=total_return, trade_count=len(oos_trades)
                ),
                trades=oos_trades,
                daily_nav=oos_nav,
                status=run.status,
                anomaly_reasons=run.anomaly_reasons,
                assumptions={**run.assumptions, "oos_only": True},
                skipped=run.skipped,
            )
            windows.append(
                WalkForwardWindow(
                    train_dates[0], train_dates[-1], test_dates[0], test_dates[-1], adjusted
                )
            )
            cursor += step_bars
        returns = [window.result.metrics.total_return for window in windows]
        score = mean(returns) if returns else -1.0
        status = "WALK_FORWARD_PASSED" if windows and score > 0 else "REJECTED"
        return WalkForwardResult(tuple(windows), score, status)
