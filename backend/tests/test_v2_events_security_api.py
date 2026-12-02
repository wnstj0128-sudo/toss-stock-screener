import logging

from sqlalchemy import select

from app.infrastructure.database.models import AgentEvent
from shared.events import EventPublisher


def test_event_terminal_payload_redacts_secrets(db_session, caplog) -> None:
    with caplog.at_level(logging.INFO, logger="futureco.agent"):
        event = EventPublisher(db_session).publish("TEST_EVENT", agent="TEST_AGENT",
            payload={"token": "must-not-leak", "nested": {"private_key": "secret"}, "ok": 1})
    assert event.payload_json["token"] == "[REDACTED]"
    assert event.payload_json["nested"]["private_key"] == "[REDACTED]"
    assert "must-not-leak" not in caplog.text


def test_event_list_and_ledger_are_latest_first(client, db_session) -> None:
    first = EventPublisher(db_session).publish("FIRST", agent="TEST")
    second = EventPublisher(db_session).publish("SECOND", agent="TEST")
    db_session.commit()
    events = client.get("/api/v1/lab/events?limit=2").json()
    assert events[0]["id"] >= events[1]["id"]
    after = client.get(f"/api/v1/lab/events?after_id={first.id}").json()
    assert any(item["id"] == second.id for item in after)
    ledger = client.get("/api/v1/lab/ledger?page=1&page_size=5").json()
    assert ledger["latest_first"] is True


def test_sse_route_and_reconnect_cursor_contract(client, db_session) -> None:
    latest = db_session.scalar(select(AgentEvent).order_by(AgentEvent.id.desc()).limit(1))
    EventPublisher(db_session).publish("RECONNECT_EVENT", agent="TEST")
    db_session.commit()
    cursor = latest.id if latest else 0
    replay = client.get(f"/api/v1/lab/events?after_id={cursor}").json()
    assert any(item["event_type"] == "RECONNECT_EVENT" for item in replay)
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/lab/events/stream" in paths
