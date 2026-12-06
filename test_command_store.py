import pytest

from command_store import CommandStore


def build_success_result(command_id="cmd-001"):
    return {
        "command_id": command_id,
        "vehicle_id": "JMC-001",
        "action": "unlock",
        "status": "success",
        "reason": None,
        "door_locked": False,
        "duplicate": False,
    }


def test_create_command_has_pending_status():
    store = CommandStore()

    command = store.create(
        command_id="cmd-001",
        vehicle_id="JMC-001",
        action="unlock",
    )

    assert command["command_id"] == "cmd-001"
    assert command["status"] == "pending"
    assert command["door_locked"] is None
    assert command["completed_at"] is None


def test_apply_success_result_completes_command():
    store = CommandStore()
    store.create("cmd-001", "JMC-001", "unlock")

    completed = store.apply_result(
        build_success_result()
    )

    assert completed["status"] == "success"
    assert completed["reason"] is None
    assert completed["door_locked"] is False
    assert completed["completed_at"] is not None


def test_duplicate_result_does_not_overwrite_final_status():
    store = CommandStore()
    store.create("cmd-001", "JMC-001", "unlock")

    store.apply_result(build_success_result())

    duplicate_failure = build_success_result()
    duplicate_failure["status"] = "failed"
    duplicate_failure["reason"] = "late_duplicate"

    final_command = store.apply_result(
        duplicate_failure
    )

    assert final_command["status"] == "success"
    assert final_command["reason"] is None


def test_result_with_different_action_is_rejected():
    store = CommandStore()
    store.create("cmd-001", "JMC-001", "unlock")

    invalid_result = build_success_result()
    invalid_result["action"] = "lock"

    with pytest.raises(
        ValueError,
        match="result action mismatch",
    ):
        store.apply_result(invalid_result)


def test_unknown_command_result_is_rejected():
    store = CommandStore()

    with pytest.raises(
        KeyError,
        match="command not found",
    ):
        store.apply_result(
            build_success_result("unknown-command")
        )

def test_get_returns_copy_of_command():
    store = CommandStore()
    store.create("cmd-001", "JMC-001", "unlock")

    command = store.get("cmd-001")
    command["status"] = "changed-outside-store"

    stored_command = store.get("cmd-001")

    assert stored_command["status"] == "pending"


def test_get_unknown_command_is_rejected():
    store = CommandStore()

    with pytest.raises(
        KeyError,
        match="command not found",
    ):
        store.get("unknown-command")


def test_duplicate_command_id_is_rejected():
    store = CommandStore()
    store.create("cmd-001", "JMC-001", "unlock")

    with pytest.raises(
        ValueError,
        match="command already exists",
    ):
        store.create("cmd-001", "JMC-001", "unlock")


def test_result_with_different_vehicle_is_rejected():
    store = CommandStore()
    store.create("cmd-001", "JMC-001", "unlock")

    invalid_result = build_success_result()
    invalid_result["vehicle_id"] = "JMC-999"

    with pytest.raises(
        ValueError,
        match="result vehicle_id mismatch",
    ):
        store.apply_result(invalid_result)


def test_result_with_invalid_status_is_rejected():
    store = CommandStore()
    store.create("cmd-001", "JMC-001", "unlock")

    invalid_result = build_success_result()
    invalid_result["status"] = "processing"

    with pytest.raises(
        ValueError,
        match="invalid result status",
    ):
        store.apply_result(invalid_result)


def test_create_or_get_replays_same_idempotency_key():
    store = CommandStore()
    first, first_created = store.create_or_get(
        "cmd-first", "JMC-001", "unlock", "mobile-request-001"
    )
    replay, replay_created = store.create_or_get(
        "cmd-retry", "JMC-001", "unlock", "mobile-request-001"
    )

    assert first_created is True
    assert replay_created is False
    assert replay["command_id"] == first["command_id"]


def test_create_records_and_rejects_duplicate_idempotency_key():
    store = CommandStore()
    store.create(
        "cmd-first",
        "JMC-001",
        "unlock",
        idempotency_key="create-key-001",
    )

    with pytest.raises(ValueError, match="idempotency key already exists"):
        store.create(
            "cmd-second",
            "JMC-001",
            "unlock",
            idempotency_key="create-key-001",
        )


def test_create_or_get_rejects_duplicate_command_id_without_key():
    store = CommandStore()
    store.create_or_get("cmd-duplicate", "JMC-001", "unlock")

    with pytest.raises(ValueError, match="command already exists"):
        store.create_or_get("cmd-duplicate", "JMC-001", "unlock")


def test_idempotency_key_cannot_be_reused_for_another_action():
    store = CommandStore()
    store.create_or_get(
        "cmd-unlock", "JMC-001", "unlock", "mobile-request-002"
    )

    with pytest.raises(ValueError, match="idempotency key conflict"):
        store.create_or_get(
            "cmd-lock", "JMC-001", "lock", "mobile-request-002"
        )


def test_expire_pending_command():
    store = CommandStore()
    store.create("cmd-timeout", "JMC-001", "unlock")

    expired = store.expire_pending("cmd-timeout")

    assert expired["status"] == "failed"
    assert expired["reason"] == "command_timeout"
    assert expired["completed_at"] is not None


def test_expire_does_not_overwrite_terminal_result():
    store = CommandStore()
    store.create("cmd-success", "JMC-001", "unlock")
    store.apply_result(
        {
            "command_id": "cmd-success",
            "vehicle_id": "JMC-001",
            "action": "unlock",
            "status": "success",
            "reason": None,
            "door_locked": False,
        }
    )

    result = store.expire_pending("cmd-success")

    assert result["status"] == "success"
    assert result["reason"] is None


def test_expire_unknown_command_is_rejected():
    store = CommandStore()

    with pytest.raises(KeyError, match="command not found"):
        store.expire_pending("missing")


def test_list_for_vehicle_is_isolated_and_limited():
    store = CommandStore()
    store.create("cmd-1", "JMC-001", "unlock")
    store.create("cmd-2", "JMC-002", "unlock")
    store.create("cmd-3", "JMC-001", "lock")

    commands = store.list_for_vehicle("JMC-001", limit=1)

    assert len(commands) == 1
    assert commands[0]["vehicle_id"] == "JMC-001"


@pytest.mark.parametrize("limit", [0, 101])
def test_list_for_vehicle_rejects_invalid_limit(limit):
    store = CommandStore()

    with pytest.raises(ValueError, match="limit must be"):
        store.list_for_vehicle("JMC-001", limit=limit)
