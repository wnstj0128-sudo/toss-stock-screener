from fastapi.testclient import TestClient


def test_health_and_seed_counts(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["instruments"] == {"KR": 20, "US": 20}


def test_ma_cross_endpoint_returns_named_stocks_and_multiple_signals(client: TestClient) -> None:
    response = client.get(
        "/api/v1/screener/ma-cross",
        params={"long_windows": "20,60,120", "direction": "up", "page_size": 100},
    )
    assert response.status_code == 200
    items = response.json()["items"]
    assert items
    assert all(item["name"] and item["symbol"] for item in items)
    assert any(len(item["signals"]) >= 2 for item in items)
    data = response.json()
    assert data["total_unique_instruments"] == len(
        {(item["market"], item["exchange"], item["symbol"]) for item in items}
    )
    assert data["total_signals"] == sum(len(item["signals"]) for item in items)


def test_multiple_conditions_use_and_logic(client: TestClient) -> None:
    payload = {
        "markets": ["KR"],
        "logic": "AND",
        "conditions": [
            {"type": "market_cap", "params": {"operator": ">=", "value": 1_500_000_000_000}},
            {"type": "price", "params": {"operator": ">", "value": 0}},
        ],
        "sort": {"field": "market_cap", "direction": "asc"},
        "page": 1,
        "page_size": 30,
    }
    response = client.post("/api/v1/screener/run", json=payload)
    assert response.status_code == 200
    items = response.json()["items"]
    assert items
    assert all(item["market"] == "KR" and item["market_cap"] >= 1_500_000_000_000 for item in items)


def test_pagination(client: TestClient) -> None:
    payload = {
        "markets": ["KR", "US"],
        "conditions": [{"type": "price", "params": {"operator": ">", "value": 0}}],
        "page": 2,
        "page_size": 7,
        "sort": {"field": "name", "direction": "asc"},
    }
    response = client.post("/api/v1/screener/run", json=payload)
    data = response.json()
    assert data["total_unique_instruments"] == 40
    assert data["total_signals"] == 40
    assert data["page"] == 2
    assert len(data["items"]) == 7
    assert data["has_next"] is True

    first_page = client.post("/api/v1/screener/run", json={**payload, "page": 1}).json()
    assert first_page["total_unique_instruments"] == data["total_unique_instruments"]


def test_empty_conditions_do_not_return_the_full_universe(client: TestClient) -> None:
    response = client.post(
        "/api/v1/screener/run",
        json={"markets": ["KR", "US"], "conditions": [], "page": 1, "page_size": 30},
    )
    assert response.status_code == 422


def test_filter_count_is_post_filter_and_empty_result_is_zero(client: TestClient) -> None:
    response = client.post(
        "/api/v1/screener/run",
        json={
            "markets": ["KR", "US"],
            "conditions": [
                {"type": "symbol", "params": {"operator": "==", "value": "DOES_NOT_EXIST"}}
            ],
            "page": 1,
            "page_size": 30,
        },
    )
    assert response.status_code == 200
    assert response.json()["total_unique_instruments"] == 0
    assert response.json()["total_signals"] == 0
    assert response.json()["items"] == []


def test_presets_are_valid_common_engine_conditions(client: TestClient) -> None:
    response = client.get("/api/v1/screener/presets")
    assert response.status_code == 200
    presets = response.json()
    assert len([item for item in presets if item["is_core"]]) == 6
    assert {item["key"] for item in presets} >= {
        "trend_breakout",
        "pullback",
        "box_breakout",
        "volume_surge",
        "new_high_breakout",
        "oversold_rebound",
        "golden_cross",
        "alignment_start",
        "volatility_squeeze_breakout",
        "previous_high_rebreak",
        "relative_strength_top",
        "long_bottom_breakout",
        "volume_pullback",
        "gap_hold",
    }
    assert all(item["conditions"]["logic"] in {"AND", "OR"} for item in presets)
    assert all(item["conditions"]["conditions"] for item in presets if item["supported"])
    for preset in (item for item in presets if item["supported"]):
        group = preset["conditions"]
        run = client.post(
            "/api/v1/screener/run",
            json={
                "markets": ["KR", "US"],
                "logic": group["logic"],
                "conditions": group["conditions"],
                "groups": group["groups"],
                "page": 1,
                "page_size": 100,
            },
        )
        assert run.status_code == 200, preset["key"]


def test_candle_contract_and_quote_conversion(client: TestClient) -> None:
    one_day = client.get(
        "/api/v1/stocks/KR/900000/candles",
        params={"interval": "1d", "range": "1d"},
    )
    assert one_day.status_code == 200
    assert len(one_day.json()["candles"]) == 1

    candles = client.get(
        "/api/v1/stocks/KR/900000/candles",
        params={"interval": "1d", "range": "1m"},
    )
    assert candles.status_code == 200
    data = candles.json()
    timestamps = [item["date"] for item in data["candles"]]
    assert timestamps == sorted(set(timestamps))
    assert data["interval"] == "1d"
    assert data["range"] == "1m"

    quote = client.get("/api/v1/stocks/KR/900000/quote")
    assert quote.status_code == 200
    quote_data = quote.json()
    assert quote_data["last_price"] == data["candles"][-1]["close"]
    assert quote_data["market_status"] in {"OPEN", "CLOSED"}
    assert quote_data["current_candle"]["date"] == data["candles"][-1]["date"]
