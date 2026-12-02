from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from app.analysis.indicators import calculate_indicators, volume_ratio
from app.analysis.moving_average import detect_ma_crosses
from app.infrastructure.database.seed import _cross_series, _multi_cross_series


def frame(closes: list[float], spike_volume: bool = False) -> pd.DataFrame:
    volumes = [100.0] * len(closes)
    if spike_volume:
        volumes[-1] = 250.0
    return pd.DataFrame(
        {
            "trading_date": pd.bdate_range(end=date.today(), periods=len(closes)),
            "close": closes,
            "volume": volumes,
        }
    )


def test_ma5_crosses_ma20_upward() -> None:
    signals = detect_ma_crosses(frame(_cross_series(20)), long_windows=(20,))
    assert [signal.long_window for signal in signals] == [20]
    assert signals[0].previous_short_value <= signals[0].previous_long_value
    assert signals[0].current_short_value > signals[0].current_long_value


def test_already_above_is_not_a_new_cross() -> None:
    closes = [float(index) for index in range(1, 151)]
    assert detect_ma_crosses(frame(closes), long_windows=(20,)) == []


def test_ma5_crosses_ma60_upward() -> None:
    signals = detect_ma_crosses(frame(_cross_series(60)), long_windows=(60,))
    assert len(signals) == 1
    assert signals[0].long_window == 60


def test_ma5_crosses_ma120_upward() -> None:
    signals = detect_ma_crosses(frame(_cross_series(120)), long_windows=(120,))
    assert len(signals) == 1
    assert signals[0].long_window == 120


def test_multiple_crosses_are_all_returned() -> None:
    signals = detect_ma_crosses(frame(_multi_cross_series()), long_windows=(20, 60, 120))
    assert {signal.long_window for signal in signals} == {20, 60, 120}


def test_insufficient_data_is_skipped() -> None:
    assert detect_ma_crosses(frame([100.0] * 120), long_windows=(120,)) == []


def test_downward_cross() -> None:
    signals = detect_ma_crosses(
        frame(_cross_series(20, down=True)), long_windows=(20,), direction="down"
    )
    assert len(signals) == 1
    assert signals[0].direction == "down"


def test_volume_ratio_calculation() -> None:
    calculated = calculate_indicators(frame([100.0] * 30, spike_volume=True))
    assert volume_ratio(
        calculated.iloc[-1]["volume"], calculated.iloc[-1]["volume_ma20"]
    ) == pytest.approx(250 / ((19 * 100 + 250) / 20))
