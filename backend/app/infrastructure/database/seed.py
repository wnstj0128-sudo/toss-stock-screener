from __future__ import annotations

import math
from datetime import date
from typing import Any

import pandas as pd
from sqlalchemy import delete

from app.analysis.indicators import calculate_indicators
from app.analysis.moving_average import detect_ma_crosses
from app.infrastructure.database.base import Base
from app.infrastructure.database.models import (
    AppSetting,
    DailyBar,
    Instrument,
    SavedScreener,
    ScreenerRun,
    ScreenerRunItem,
    TechnicalIndicator,
    TechnicalSignal,
    Watchlist,
    WatchlistItem,
)
from app.infrastructure.database.session import SessionLocal, engine

BAR_COUNT = 150
KR_NAMES = [
    "한빛전자",
    "새봄반도체",
    "가온모빌리티",
    "푸른바이오",
    "다온금융",
    "미래로봇",
    "누리소재",
    "마루에너지",
    "온솔게임즈",
    "보람헬스",
    "해오름건설",
    "한결화학",
    "라온통신",
    "모아유통",
    "이룸엔터",
    "참좋은식품",
    "우리항공",
    "한울조선",
    "늘봄리츠",
    "코리아지수ETF",
]
US_NAMES = [
    "Aurora Systems",
    "Bluepeak Labs",
    "Cedar Robotics",
    "Delta Cloud",
    "Evergreen Health",
    "Frontier Energy",
    "Granite Semicon",
    "Harbor Finance",
    "Ion Mobility",
    "Juniper Media",
    "Keystone Retail",
    "Lumen Software",
    "Mesa Aerospace",
    "Northstar Foods",
    "Orbit Networks",
    "Pioneer Materials",
    "Quantum Devices",
    "Riverbank Bio",
    "Summit Security",
    "Vector Index ETF",
]


def _cross_series(long_window: int, down: bool = False) -> list[float]:
    values = [100.0] * BAR_COUNT
    if long_window == 20:
        values[:130] = [80.0] * 130
        values[130:145] = [110.0] * 15
        values[145:149] = [100.0] * 4
        values[149] = 160.0
    elif long_window == 60:
        values[:90] = [70.0] * 90
        values[90:130] = [110.0] * 40
        values[130:149] = [80.0] * 19
        values[149] = 210.0
    else:
        values[:30] = [70.0] * 30
        values[30:130] = [110.0] * 100
        values[130:149] = [80.0] * 19
        values[149] = 230.0
    if down:
        ceiling = max(values) + min(values)
        return [ceiling - value for value in values]
    return values


def _multi_cross_series() -> list[float]:
    values = [100.0] * BAR_COUNT
    values[145:149] = [90.0] * 4
    values[149] = 170.0
    return values


def _ordinary_series(index: int) -> list[float]:
    base = 40.0 + index * 3
    slope = ((index % 3) - 1) * 0.12
    return [
        round(base + slope * day + math.sin((day + index) / 8) * 1.7, 4) for day in range(BAR_COUNT)
    ]


def _series_for(index: int) -> list[float]:
    special = {
        0: _cross_series(20),
        1: _cross_series(60),
        2: _cross_series(120),
        3: _multi_cross_series(),
        4: _cross_series(20, down=True),
    }
    return special.get(index % 20, _ordinary_series(index))


def _none_if_nan(value: Any) -> float | None:
    return None if pd.isna(value) else float(value)


def _request(long_windows: list[int], volume: bool = False) -> dict[str, Any]:
    conditions: list[dict[str, Any]] = [
        {
            "type": "ma_cross",
            "params": {
                "short_window": 5,
                "long_windows": long_windows,
                "direction": "up",
                "confirmed_only": True,
            },
        }
    ]
    if volume:
        conditions.append(
            {"type": "volume_ratio", "params": {"window": 20, "operator": ">=", "value": 1.5}}
        )
    return {
        "markets": ["KR", "US"],
        "logic": "AND",
        "conditions": conditions,
        "groups": [],
        "sort": {"field": "volume_ratio_20", "direction": "desc"},
        "page": 1,
        "page_size": 30,
    }


def _templates() -> list[SavedScreener]:
    definitions = [
        ("5일선이 20일선 상향 돌파", [20], False),
        ("5일선이 60일선 상향 돌파", [60], False),
        ("5일선이 120일선 상향 돌파", [120], False),
        ("5일선이 20·60·120일선 중 하나 이상 상향 돌파", [20, 60, 120], False),
        ("거래량을 동반한 5·20일선 상향 돌파", [20], True),
        ("이동평균 정배열", [], False),
        ("20일 신고가와 거래량 증가", [], True),
    ]
    result: list[SavedScreener] = []
    for name, windows, volume in definitions:
        request = _request(windows or [20], volume)
        if name == "이동평균 정배열":
            request["conditions"] = [{"type": "ma_alignment", "params": {"direction": "bullish"}}]
        if name == "20일 신고가와 거래량 증가":
            # 신고가 전략은 로드맵 항목이며 MVP 템플릿은 거래량 조건과 설명으로 명시한다.
            request["conditions"] = [
                {"type": "volume_ratio", "params": {"window": 20, "operator": ">=", "value": 1.2}}
            ]
        result.append(
            SavedScreener(
                name=name,
                description="기본 제공 템플릿",
                market="ALL",
                condition_json=request,
                sort_json=request["sort"],
                is_template=True,
                is_favorite=False,
            )
        )
    return result


def seed_database() -> dict[str, int]:
    Base.metadata.create_all(engine)
    business_dates = [item.date() for item in pd.bdate_range(end=date.today(), periods=BAR_COUNT)]
    with SessionLocal() as db:
        for model in (
            ScreenerRunItem,
            ScreenerRun,
            WatchlistItem,
            Watchlist,
            TechnicalSignal,
            TechnicalIndicator,
            DailyBar,
            SavedScreener,
            AppSetting,
            Instrument,
        ):
            db.execute(delete(model))
        db.commit()

        instruments: list[Instrument] = []
        for market, names in (("KR", KR_NAMES), ("US", US_NAMES)):
            for index, name in enumerate(names):
                is_us = market == "US"
                instrument = Instrument(
                    market=market,
                    exchange=("NASDAQ" if index % 2 == 0 else "NYSE")
                    if is_us
                    else ("KOSPI" if index % 2 == 0 else "KOSDAQ"),
                    symbol=f"US{index + 1:03d}" if is_us else f"{900000 + index:06d}",
                    name=name,
                    currency="USD" if is_us else "KRW",
                    instrument_type="ETF" if index == 19 else "STOCK",
                    sector=("Technology", "Healthcare", "Finance", "Industrial")[index % 4],
                    industry=("Software", "Biotech", "Banking", "Manufacturing")[index % 4],
                    theme=("AI", "Robotics", "Value", "Green Energy")[index % 4],
                    market_cap=float((index + 1) * (8_000_000_000 if is_us else 150_000_000_000)),
                    per=8.0 + index * 1.2,
                    pbr=0.7 + index * 0.15,
                    roe=4.0 + index * 0.8,
                    revenue_growth=-5.0 + index * 1.4,
                    operating_margin=3.0 + index * 0.7,
                    debt_ratio=30.0 + index * 4,
                    dividend_yield=(index % 6) * 0.7,
                    is_active=True,
                )
                db.add(instrument)
                instruments.append(instrument)
        db.flush()

        for global_index, instrument in enumerate(instruments):
            closes = _series_for(global_index % 20)
            volumes = [
                1_000_000.0 + (day % 11) * 20_000 + global_index * 5_000 for day in range(BAR_COUNT)
            ]
            if global_index % 7 == 0 or global_index % 20 in {0, 1, 2, 3}:
                volumes[-1] = volumes[-20:-1][0] * 2.8
            rows: list[dict[str, Any]] = []
            for day, (trading_date, close, volume) in enumerate(
                zip(business_dates, closes, volumes, strict=True)
            ):
                open_price = close * (0.997 if day % 2 else 1.003)
                row = {
                    "trading_date": trading_date,
                    "open": open_price,
                    "high": max(open_price, close) * 1.012,
                    "low": min(open_price, close) * 0.988,
                    "close": close,
                    "adjusted_close": close,
                    "volume": volume,
                    "trading_value": close * volume,
                }
                rows.append(row)
                db.add(DailyBar(instrument_id=instrument.id, is_final=True, **row))
            calculated = calculate_indicators(pd.DataFrame(rows))
            for _, indicator in calculated.iterrows():
                db.add(
                    TechnicalIndicator(
                        instrument_id=instrument.id,
                        trading_date=indicator["trading_date"],
                        ma5=_none_if_nan(indicator["ma5"]),
                        ma20=_none_if_nan(indicator["ma20"]),
                        ma60=_none_if_nan(indicator["ma60"]),
                        ma120=_none_if_nan(indicator["ma120"]),
                        volume_ma5=_none_if_nan(indicator["volume_ma5"]),
                        volume_ma20=_none_if_nan(indicator["volume_ma20"]),
                        rsi14=_none_if_nan(indicator["rsi14"]),
                        macd=_none_if_nan(indicator["macd"]),
                        macd_signal=_none_if_nan(indicator["macd_signal"]),
                        bollinger_upper=_none_if_nan(indicator["bollinger_upper"]),
                        bollinger_lower=_none_if_nan(indicator["bollinger_lower"]),
                    )
                )
            for direction in ("up", "down"):
                for signal in detect_ma_crosses(pd.DataFrame(rows), direction=direction):
                    db.add(
                        TechnicalSignal(
                            instrument_id=instrument.id,
                            signal_date=signal.signal_date,
                            signal_type="ma_cross",
                            short_window=signal.short_window,
                            long_window=signal.long_window,
                            direction=signal.direction,
                            distance_pct=signal.distance_pct,
                            volume_ratio=signal.volume_ratio_20,
                            is_confirmed=signal.is_confirmed,
                        )
                    )
        db.add_all(_templates())
        db.add(Watchlist(name="기본 관심종목"))
        db.add(AppSetting(key="seed_version", value_json={"version": 1, "provider": "mock"}))
        db.commit()
        return {
            "instruments": len(instruments),
            "daily_bars": len(instruments) * BAR_COUNT,
            "templates": 7,
        }


def main() -> None:
    counts = seed_database()
    print(f"Mock seed 완료: 종목 {counts['instruments']}개, 일봉 {counts['daily_bars']}개")


if __name__ == "__main__":
    main()
