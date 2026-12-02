from __future__ import annotations

from datetime import date, timedelta

from shared.schemas import BacktestPreset

_DAYS = {
    BacktestPreset.FAST_1M: 31,
    BacktestPreset.SHORT_3M: 93,
    BacktestPreset.MEDIUM_6M: 186,
    BacktestPreset.ROBUST_1Y: 366,
}


def resolve_period(
    preset: BacktestPreset | str = BacktestPreset.FAST_1M,
    *,
    available_start: date,
    available_end: date,
    custom_start: date | None = None,
    custom_end: date | None = None,
) -> tuple[date, date]:
    selected = BacktestPreset(preset)
    if selected == BacktestPreset.ALL:
        return available_start, available_end
    if selected == BacktestPreset.CUSTOM:
        if custom_start is None or custom_end is None or custom_start > custom_end:
            raise ValueError("CUSTOM 기간은 올바른 시작일과 종료일이 필요합니다")
        return max(custom_start, available_start), min(custom_end, available_end)
    return max(available_start, available_end - timedelta(days=_DAYS[selected])), available_end

