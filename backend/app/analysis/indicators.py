from __future__ import annotations

import numpy as np
import pandas as pd

MA_WINDOWS = (5, 20, 60, 120)


def calculate_indicators(bars: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with deterministic, formula-based technical indicators."""
    frame = bars.sort_values("trading_date").copy()
    close = frame["close"].astype(float)
    volume = frame["volume"].astype(float)
    for window in MA_WINDOWS:
        frame[f"ma{window}"] = close.rolling(window, min_periods=window).mean()
    frame["volume_ma5"] = volume.rolling(5, min_periods=5).mean()
    frame["volume_ma20"] = volume.rolling(20, min_periods=20).mean()

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rs = gain / loss.replace(0, np.nan)
    frame["rsi14"] = (100 - (100 / (1 + rs))).fillna(100.0).clip(0, 100)

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    frame["macd"] = ema12 - ema26
    frame["macd_signal"] = frame["macd"].ewm(span=9, adjust=False).mean()
    middle = close.rolling(20, min_periods=20).mean()
    std = close.rolling(20, min_periods=20).std(ddof=0)
    frame["bollinger_upper"] = middle + (std * 2)
    frame["bollinger_lower"] = middle - (std * 2)
    return frame


def volume_ratio(current_volume: float, average_volume: float | None) -> float | None:
    if average_volume is None or average_volume <= 0 or np.isnan(average_volume):
        return None
    return float(current_volume / average_volume)
