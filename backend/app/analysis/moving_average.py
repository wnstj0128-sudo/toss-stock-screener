from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

import pandas as pd

from app.analysis.indicators import calculate_indicators, volume_ratio


@dataclass(frozen=True, slots=True)
class MovingAverageCross:
    short_window: int
    long_window: int
    direction: Literal["up", "down"]
    signal_date: date
    previous_short_value: float
    previous_long_value: float
    current_short_value: float
    current_long_value: float
    distance_pct: float
    volume_ratio_20: float | None
    is_confirmed: bool


def detect_ma_crosses(
    bars: pd.DataFrame,
    short_window: int = 5,
    long_windows: tuple[int, ...] = (20, 60, 120),
    direction: Literal["up", "down"] = "up",
    is_confirmed: bool = True,
) -> list[MovingAverageCross]:
    required = max((short_window, *long_windows)) + 1
    if len(bars) < required:
        return []
    frame = calculate_indicators(bars)
    previous = frame.iloc[-2]
    current = frame.iloc[-1]
    results: list[MovingAverageCross] = []
    for long_window in long_windows:
        short_key = f"ma{short_window}"
        long_key = f"ma{long_window}"
        if pd.isna(previous[short_key]) or pd.isna(previous[long_key]):
            continue
        prev_short = float(previous[short_key])
        prev_long = float(previous[long_key])
        curr_short = float(current[short_key])
        curr_long = float(current[long_key])
        crossed = (
            prev_short <= prev_long and curr_short > curr_long
            if direction == "up"
            else prev_short >= prev_long and curr_short < curr_long
        )
        if not crossed:
            continue
        distance = ((curr_short - curr_long) / curr_long) * 100 if curr_long else 0.0
        results.append(
            MovingAverageCross(
                short_window=short_window,
                long_window=long_window,
                direction=direction,
                signal_date=pd.Timestamp(current["trading_date"]).date(),
                previous_short_value=prev_short,
                previous_long_value=prev_long,
                current_short_value=curr_short,
                current_long_value=curr_long,
                distance_pct=distance,
                volume_ratio_20=volume_ratio(
                    float(current["volume"]), float(current["volume_ma20"])
                ),
                is_confirmed=is_confirmed,
            )
        )
    return results
