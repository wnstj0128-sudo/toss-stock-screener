from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from shared.schemas import MarketBar


def _mean(values: Sequence[float], window: int) -> float | None:
    if len(values) < window:
        return None
    return float(np.mean(values[-window:]))


def _rsi(values: Sequence[float], window: int = 14) -> float | None:
    if len(values) <= window:
        return None
    changes = np.diff(np.asarray(values[-(window + 1) :], dtype=float))
    gains = changes[changes > 0].sum() / window
    losses = -changes[changes < 0].sum() / window
    if losses == 0:
        return 100.0
    return float(100 - (100 / (1 + gains / losses)))


class FeatureEngine:
    """Point-in-time feature builder used by scanner, paper and backtest paths."""

    feature_version = "futureco-features-v1"

    def build_snapshot(self, bars: Sequence[MarketBar]) -> dict[str, Any] | None:
        if len(bars) < 2:
            return None
        ordered = sorted(bars, key=lambda item: item.trading_date)
        current, previous = ordered[-1], ordered[-2]
        closes = [item.adjusted_close or item.close for item in ordered]
        volumes = [item.volume for item in ordered]
        ma: dict[int, float | None] = {window: _mean(closes, window) for window in (5, 20, 60, 120)}
        previous_ma: dict[int, float | None] = {
            window: _mean(closes[:-1], window) for window in (5, 20, 60, 120)
        }
        volume_ma5 = _mean(volumes, 5)
        volume_ma20 = _mean(volumes, 20)
        signals: list[dict[str, Any]] = []
        for long_window in (20, 60, 120):
            prev_short, prev_long = previous_ma[5], previous_ma[long_window]
            curr_short, curr_long = ma[5], ma[long_window]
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
                        "type": "ma_cross",
                        "label": f"5→{long_window} {'상향' if direction == 'up' else '하향'} 돌파",
                        "signal_date": current.trading_date,
                        "short_window": 5,
                        "long_window": long_window,
                        "direction": direction,
                        "previous_short_value": prev_short,
                        "previous_long_value": prev_long,
                        "current_short_value": curr_short,
                        "current_long_value": curr_long,
                        "distance_pct": ((curr_short - curr_long) / curr_long) * 100,
                        "volume_ratio_20": current.volume / volume_ma20 if volume_ma20 else None,
                        "is_confirmed": current.is_final,
                    }
                )
        return {
            "symbol": current.symbol,
            "market": current.market,
            "current_price": current.close,
            "change_pct": ((current.close / previous.close) - 1) * 100,
            "volume": current.volume,
            "trading_value": current.volume * current.close,
            "volume_ratio_5": current.volume / volume_ma5 if volume_ma5 else None,
            "volume_ratio_20": current.volume / volume_ma20 if volume_ma20 else None,
            "rsi14": _rsi(closes),
            "ma5": ma[5],
            "ma20": ma[20],
            "ma60": ma[60],
            "ma120": ma[120],
            "data_date": current.trading_date,
            "is_final": current.is_final,
            "signals": signals,
            "bar_history": [item.model_dump(mode="python") for item in ordered],
            "indicator_history": [],
        }

