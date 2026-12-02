from fastapi.testclient import TestClient


def payload(name: str = "테스트 조건") -> dict[str, object]:
    return {
        "name": name,
        "description": "CRUD 테스트",
        "market": "KR",
        "condition_json": {
            "markets": ["KR"],
            "logic": "AND",
            "conditions": [{"type": "price", "params": {"operator": ">", "value": 0}}],
            "sort": {"field": "name", "direction": "asc"},
            "page": 1,
            "page_size": 10,
        },
        "sort_json": {"field": "name", "direction": "asc"},
        "is_favorite": True,
    }


def test_saved_screener_crud_clone_and_run(client: TestClient) -> None:
    created = client.post("/api/v1/saved-screeners", json=payload())
    assert created.status_code == 201
    item_id = created.json()["id"]

    read = client.get(f"/api/v1/saved-screeners/{item_id}")
    assert read.json()["name"] == "테스트 조건"

    updated_payload = payload("수정된 조건")
    updated = client.put(f"/api/v1/saved-screeners/{item_id}", json=updated_payload)
    assert updated.json()["name"] == "수정된 조건"

    cloned = client.post(f"/api/v1/saved-screeners/{item_id}/clone")
    assert cloned.status_code == 201
    clone_id = cloned.json()["id"]
    assert "복사본" in cloned.json()["name"]

    run = client.post(f"/api/v1/saved-screeners/{item_id}/run")
    assert run.status_code == 200
    assert run.json()["total_unique_instruments"] == 20

    assert client.delete(f"/api/v1/saved-screeners/{clone_id}").status_code == 204
    assert client.delete(f"/api/v1/saved-screeners/{item_id}").status_code == 204
