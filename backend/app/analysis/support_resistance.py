from __future__ import annotations

import pandas as pd


def rolling_high_low(close: pd.Series, window: int) -> tuple[pd.Series, pd.Series]:
    return close.rolling(window).max(), close.rolling(window).min()
