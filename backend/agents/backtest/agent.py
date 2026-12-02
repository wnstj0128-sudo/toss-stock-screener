from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date

from shared.backtest import BacktestEngine, BacktestResult, resolve_period
from shared.schemas import BacktestPreset, MarketBar, StrategyDefinition


class BacktestAgent:
    name = "BACKTEST_AGENT"

    def __init__(self, engine: BacktestEngine | None = None):
        self.engine = engine or BacktestEngine()

    def run(
        self,
        bars_by_symbol: Mapping[str, Iterable[MarketBar]],
        strategy: StrategyDefinition,
        preset: BacktestPreset | str = BacktestPreset.FAST_1M,
        *,
        custom_start: date | None = None,
        custom_end: date | None = None,
    ) -> BacktestResult:
        materialized = {key: list(value) for key, value in bars_by_symbol.items()}
        all_bars = [bar for values in materialized.values() for bar in values]
        if not all_bars:
            return self.engine.run({}, strategy)
        start, end = resolve_period(
            preset,
            available_start=min(item.trading_date for item in all_bars),
            available_end=max(item.trading_date for item in all_bars),
            custom_start=custom_start,
            custom_end=custom_end,
        )
        sliced = {
            symbol: [bar for bar in bars if start <= bar.trading_date <= end]
            for symbol, bars in materialized.items()
        }
        return self.engine.run(sliced, strategy)

