def test_market_discovery_ranks_real_latest_trading_value(client):
    response = client.get("/api/v1/instruments/discovery?market=KR&limit=6")
    assert response.status_code == 200
    payload = response.json()
    items = payload["attention_items"]
    assert len(items) == 6
    values = [item["trading_value"] for item in items]
    assert values == sorted(values, reverse=True)
    assert payload["attention_basis"] == "LATEST_TRADING_VALUE"
    assert "사용자 조회 수 아님" in payload["methodology"]
    assert all(item["market"] == "KR" for item in items)


def test_market_discovery_aggregates_actual_instrument_themes(client):
    instruments = client.get(
        "/api/v1/instruments?market=KR&page=1&page_size=100"
    ).json()["items"]
    expected_themes = {item["theme"] for item in instruments if item["theme"]}

    payload = client.get("/api/v1/instruments/discovery?market=KR").json()

    assert payload["themes"]
    assert {item["name"] for item in payload["themes"]}.issubset(expected_themes)
    assert all(item["instrument_count"] > 0 for item in payload["themes"])


def test_instrument_search_total_matches_filtered_rows(client):
    all_items = client.get(
        "/api/v1/instruments?market=KR&page=1&page_size=100"
    ).json()["items"]
    fragment = all_items[0]["name"][:2]
    expected = [item for item in all_items if fragment in item["name"]]

    payload = client.get(
        "/api/v1/instruments",
        params={"market": "KR", "query": fragment, "page_size": 5},
    ).json()

    assert payload["total"] == len(expected)
    assert len(payload["items"]) <= 5
    assert payload["has_next"] is (len(expected) > 5)
