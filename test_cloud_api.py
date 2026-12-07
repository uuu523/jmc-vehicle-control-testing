from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from cloud_api import create_app


class FakePublisher:
    def __init__(self, should_fail=False):
        self.should_fail = should_fail
        self.calls = []

    def publish_command(
        self,
        command_id,
        vehicle_id,
        action,
    ):
        if self.should_fail:
            raise ConnectionError(
                "MQTT broker unavailable"
            )

        self.calls.append(
            {
                "command_id": command_id,
                "vehicle_id": vehicle_id,
                "action": action,
            }
        )


def test_unlock_command_is_accepted_asynchronously():
    publisher = FakePublisher()
    app = create_app(publisher)
    client = TestClient(app)

    response = client.post(
        "/vehicles/JMC-001/commands/unlock"
    )

    assert response.status_code == 202

    command = response.json()
    UUID(command["command_id"])

    assert command["vehicle_id"] == "JMC-001"
    assert command["action"] == "unlock"
    assert command["status"] == "pending"
    assert command["door_locked"] is None

    assert publisher.calls == [
        {
            "command_id": command["command_id"],
            "vehicle_id": "JMC-001",
            "action": "unlock",
        }
    ]

    query_response = client.get(
        f"/commands/{command['command_id']}"
    )

    assert query_response.status_code == 200
    assert query_response.json()["status"] == "pending"


def test_unlock_unknown_vehicle_is_rejected():
    publisher = FakePublisher()
    client = TestClient(create_app(publisher))

    response = client.post(
        "/vehicles/UNKNOWN/commands/unlock"
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "vehicle not found"
    }
    assert publisher.calls == []


def test_get_unknown_command_returns_404():
    publisher = FakePublisher()
    client = TestClient(create_app(publisher))

    response = client.get(
        "/commands/unknown-command"
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "command not found"
    }


def test_mqtt_publish_failure_returns_503():
    publisher = FakePublisher(should_fail=True)
    app = create_app(publisher)
    client = TestClient(app)

    response = client.post(
        "/vehicles/JMC-001/commands/unlock"
    )

    assert response.status_code == 503

    detail = response.json()["detail"]
    command_id = detail["command_id"]

    assert detail["message"] == "MQTT publish failed"

    stored_command = app.state.command_store.get(
        command_id
    )

    assert stored_command["status"] == "failed"
    assert (
        stored_command["reason"]
        == "mqtt_publish_failed"
    )


def test_health_endpoint_reports_service_ready():
    client = TestClient(create_app(FakePublisher()))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "connected-vehicle-cloud",
    }


def test_console_page_is_available():
    client = TestClient(create_app(FakePublisher()))

    response = client.get("/console")

    assert response.status_code == 200
    assert "远程车控测试台" in response.text
    assert "X-Request-ID" in response.text


def test_request_id_is_returned_and_written_to_log(caplog):
    client = TestClient(create_app(FakePublisher()))

    with caplog.at_level("INFO", logger="uvicorn.error"):
        response = client.get(
            "/health",
            headers={"X-Request-ID": "api-test-trace-001"},
        )

    assert response.headers["X-Request-ID"] == "api-test-trace-001"
    assert "request_id=api-test-trace-001 event=http_request" in caplog.text
    assert "request_id=api-test-trace-001 event=http_response" in caplog.text


def test_lock_command_is_accepted_asynchronously():
    publisher = FakePublisher()
    client = TestClient(create_app(publisher))

    response = client.post("/vehicles/JMC-001/commands/lock")

    assert response.status_code == 202
    assert response.json()["action"] == "lock"
    assert publisher.calls[0]["action"] == "lock"


def test_same_idempotency_key_replays_original_command():
    publisher = FakePublisher()
    client = TestClient(create_app(publisher))
    headers = {"X-Idempotency-Key": "mobile-unlock-001"}

    first = client.post(
        "/vehicles/JMC-001/commands/unlock", headers=headers
    )
    replay = client.post(
        "/vehicles/JMC-001/commands/unlock", headers=headers
    )

    assert replay.status_code == 202
    assert replay.json()["command_id"] == first.json()["command_id"]
    assert len(publisher.calls) == 1


def test_idempotency_key_conflict_returns_409():
    publisher = FakePublisher()
    client = TestClient(create_app(publisher))
    headers = {"X-Idempotency-Key": "mobile-control-001"}
    client.post("/vehicles/JMC-001/commands/unlock", headers=headers)

    response = client.post(
        "/vehicles/JMC-001/commands/lock", headers=headers
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "idempotency key conflict"}
    assert len(publisher.calls) == 1


@pytest.mark.parametrize("key", ["", "x" * 65])
def test_invalid_idempotency_key_returns_422(key):
    client = TestClient(create_app(FakePublisher()))

    response = client.post(
        "/vehicles/JMC-001/commands/unlock",
        headers={"X-Idempotency-Key": key},
    )

    assert response.status_code == 422


def test_list_vehicle_commands_honors_limit():
    publisher = FakePublisher()
    client = TestClient(create_app(publisher))
    client.post("/vehicles/JMC-001/commands/unlock")
    client.post("/vehicles/JMC-001/commands/lock")

    response = client.get("/vehicles/JMC-001/commands?limit=1")

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert response.json()["items"][0]["vehicle_id"] == "JMC-001"


def test_list_unknown_vehicle_commands_returns_404():
    client = TestClient(create_app(FakePublisher()))

    response = client.get("/vehicles/UNKNOWN/commands")

    assert response.status_code == 404


@pytest.mark.parametrize("limit", [0, 101])
def test_list_vehicle_commands_validates_limit(limit):
    client = TestClient(create_app(FakePublisher()))

    response = client.get(
        f"/vehicles/JMC-001/commands?limit={limit}"
    )

    assert response.status_code == 422
