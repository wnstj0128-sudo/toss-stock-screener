from datetime import date
from types import SimpleNamespace
from typing import Any

from app.domain.schemas.screener import ConditionDefinition, ScreenerRequest
from app.domain.services.screener_service import ScreenerService


class _Rows:
    def __init__(self, values: list[object]):
        self.values = values

    def all(self) -> list[object]:
        return self.values


class _FakeSession:
    def scalars(self, statement: object) -> _Rows:
        return _Rows([SimpleNamespace(id=1), SimpleNamespace(id=2), SimpleNamespace(id=3)])


def _snapshot(market: str, exchange: str, symbol: str) -> dict[str, Any]:
    return {
        "id": hash((market, exchange, symbol)) % 1_000_000,
        "market": market,
        "exchange": exchange,
        "symbol": symbol,
        "name": symbol,
        "currency": "KRW" if market == "KR" else "USD",
        "sector": None,
        "current_price": 100.0,
        "change_pct": 1.0,
        "market_cap": None,
        "volume_ratio_20": 1.0,
        "rsi14": 50.0,
        "data_date": date(2026, 7, 29),
        "is_final": True,
        "signals": [],
        "sparkline": [],
    }


def test_composite_key_deduplicates_cards_but_keeps_markets_distinct() -> None:
    service = ScreenerService(_FakeSession())  # type: ignore[arg-type]
    snapshots = iter(
        [
            _snapshot("KR", "KOSPI", "DUP"),
            _snapshot("KR", "KOSPI", "DUP"),
            _snapshot("US", "NASDAQ", "DUP"),
        ]
    )
    service._snapshot = lambda instrument: next(snapshots)  # type: ignore[method-assign]
    result = service.run(
        ScreenerRequest(
            markets=["KR", "US"],
            conditions=[
                ConditionDefinition(type="price", params={"operator": ">", "value": 0})
            ],
        )
    )
    assert result.total_unique_instruments == 2
    assert result.total_signals == 2
    assert {(item.market, item.exchange, item.symbol) for item in result.items} == {
        ("KR", "KOSPI", "DUP"),
        ("US", "NASDAQ", "DUP"),
    }
