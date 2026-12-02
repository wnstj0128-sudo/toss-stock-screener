from __future__ import annotations

from app.domain.schemas.screener import ConditionDefinition, ConditionGroup, ScreenerPreset


def _condition(type_: str, **params: object) -> ConditionDefinition:
    return ConditionDefinition(type=type_, params=params)


def _preset(
    key: str,
    name: str,
    description: str,
    category: str,
    condition_lines: list[str],
    *conditions: ConditionDefinition,
    is_core: bool = False,
    supported: bool = True,
    unavailable_reason: str | None = None,
) -> ScreenerPreset:
    return ScreenerPreset(
        key=key,
        name=name,
        description=description,
        category=category,
        is_core=is_core,
        supported=supported,
        unavailable_reason=unavailable_reason,
        condition_lines=condition_lines,
        conditions=ConditionGroup(logic="AND", conditions=list(conditions)),
    )


SCREENER_PRESETS: tuple[ScreenerPreset, ...] = (
    _preset(
        "trend_breakout",
        "추세 돌파",
        "5일선이 주요 이동평균선을 상향 돌파한 종목",
        "trend",
        ["MA5가 MA20·MA60·MA120 중 하나 이상 상향 돌파", "완성된 일봉 기준"],
        _condition(
            "ma_cross",
            short_window=5,
            long_windows=[20, 60, 120],
            direction="up",
            confirmed_only=True,
        ),
        is_core=True,
    ),
    _preset(
        "pullback",
        "눌림목",
        "상승 추세에서 거래량이 줄며 지지선 부근까지 조정된 종목",
        "rebound",
        ["MA20 또는 MA60 상승", "최근 고점 대비 3~15% 조정", "이동평균선 3% 이내 · 거래량 감소"],
        _condition("pullback"),
        is_core=True,
    ),
    _preset(
        "box_breakout",
        "박스권 돌파",
        "좁은 가격 범위를 거래량과 함께 위로 벗어난 종목",
        "breakout",
        ["최근 20일 변동폭 18% 이내", "종가가 박스 상단 돌파", "거래량 ≥ 20일 평균 1.5배"],
        _condition("box_breakout", period=20, max_width_pct=18, min_volume_ratio=1.5),
        is_core=True,
    ),
    _preset(
        "volume_surge",
        "거래량 급증",
        "평소보다 거래가 크게 늘고 거래대금이 충분한 종목",
        "volume",
        ["거래량 ≥ 20일 평균 2배", "거래대금 ≥ 10억원", "거래정지 종목 제외"],
        _condition("volume_ratio", window=20, operator=">=", value=2.0),
        _condition("trading_value", operator=">=", value=1_000_000_000, emit_signal=False),
        _condition("is_halted", operator="==", value=False, emit_signal=False),
        is_core=True,
    ),
    _preset(
        "new_high_breakout",
        "신고가 돌파",
        "최근 20일 또는 60일 고점을 종가로 돌파한 종목",
        "breakout",
        ["20일 또는 60일 최고가 상향 돌파", "종가 확정", "거래정지 종목 제외"],
        _condition("period_breakout", periods=[20, 60], confirmed_only=True),
        _condition("is_halted", operator="==", value=False, emit_signal=False),
        is_core=True,
    ),
    _preset(
        "oversold_rebound",
        "과매도 반등",
        "RSI 과매도 구간을 벗어나며 가격이 반등한 종목",
        "rebound",
        ["최근 5일 내 RSI14 ≤ 30", "RSI14가 30 재돌파", "종가가 전일보다 상승"],
        _condition("oversold_rebound", lookback=5, threshold=30),
        is_core=True,
    ),
    _preset(
        "golden_cross",
        "골든크로스",
        "단기 이동평균선이 중장기 이동평균선을 상향 돌파한 종목",
        "trend",
        ["기본값 MA5 → MA20", "완성된 일봉 기준"],
        _condition("ma_cross", short_window=5, long_window=20, direction="up", confirmed_only=True),
    ),
    _preset(
        "alignment_start",
        "정배열 시작",
        "최근 5거래일 안에 MA5 > MA20 > MA60 배열이 새로 완성된 종목",
        "trend",
        ["현재 MA5 > MA20 > MA60", "최근 5일 안에 처음 완성"],
        _condition("ma_alignment_start", lookback=5),
    ),
    _preset(
        "volatility_squeeze_breakout",
        "변동성 수축 후 돌파",
        "볼린저밴드가 좁아진 뒤 상단을 거래량과 함께 돌파한 종목",
        "breakout",
        ["밴드 폭이 최근 중앙값의 80% 이하", "상단 밴드 돌파", "거래량 ≥ 평균 1.3배"],
        _condition("volatility_squeeze_breakout", width_factor=0.8, min_volume_ratio=1.3),
    ),
    _preset(
        "previous_high_rebreak",
        "전고점 재돌파",
        "최근 60일 고점을 다시 종가로 넘어선 종목",
        "breakout",
        ["최근 60일 고점 돌파", "완성된 일봉 기준"],
        _condition("period_breakout", period=60, confirmed_only=True),
    ),
    _preset(
        "relative_strength_top",
        "상대강도 상위",
        "시장 또는 업종보다 강한 종목",
        "strength",
        ["20일 종목 수익률 − 동일 기간 벤치마크 수익률"],
        supported=False,
        unavailable_reason="현재 데이터 공급자에 시장·업종 벤치마크 시계열이 없습니다.",
    ),
    _preset(
        "long_bottom_breakout",
        "장기 바닥 탈출",
        "장기 저점권에서 120일 이동평균선을 회복한 종목",
        "rebound",
        ["최근 120일 저점권", "MA120 상향 회복"],
        _condition("long_bottom_breakout"),
    ),
    _preset(
        "volume_pullback",
        "거래량 감소 눌림",
        "상승 추세의 조정 구간에서 거래량이 뚜렷하게 줄어든 종목",
        "volume",
        ["MA20 또는 MA60 상승", "지지선 4% 이내", "거래량 ≤ 20일 평균 0.7배"],
        _condition("volume_pullback"),
    ),
    _preset(
        "gap_hold",
        "갭 상승 유지",
        "갭 상승 뒤 시가 부근을 지키는 종목",
        "breakout",
        ["전일 종가 대비 2% 이상 갭 상승", "종가가 시가의 99% 이상 유지"],
        _condition("gap_hold", min_gap_pct=2, min_hold_ratio=0.99),
    ),
)


def list_presets() -> list[ScreenerPreset]:
    return [preset.model_copy(deep=True) for preset in SCREENER_PRESETS]
