from datetime import datetime, timezone
from threading import Lock


TERMINAL_STATUSES = {"success", "failed"}


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class CommandStore:
    def __init__(self):
        self._commands = {}
        self._idempotency_keys = {}
        self._lock = Lock()

    def _new_command(self, command_id, vehicle_id, action):
        return {
            "command_id": command_id,
            "vehicle_id": vehicle_id,
            "action": action,
            "status": "pending",
            "reason": None,
            "door_locked": None,
            "created_at": utc_now(),
            "completed_at": None,
        }

    def create(
        self,
        command_id,
        vehicle_id,
        action,
        idempotency_key=None,
    ):
        with self._lock:
            if command_id in self._commands:
                raise ValueError(
                    f"command already exists: {command_id}"
                )

            if (
                idempotency_key is not None
                and idempotency_key in self._idempotency_keys
            ):
                raise ValueError(
                    "idempotency key already exists: "
                    f"{idempotency_key}"
                )

            command = self._new_command(
                command_id,
                vehicle_id,
                action,
            )

            self._commands[command_id] = command
            if idempotency_key is not None:
                self._idempotency_keys[idempotency_key] = command_id
            return command.copy()

    def create_or_get(
        self,
        command_id,
        vehicle_id,
        action,
        idempotency_key=None,
    ):
        """Create a command or replay the original idempotent response."""
        with self._lock:
            if idempotency_key is not None:
                existing_id = self._idempotency_keys.get(
                    idempotency_key
                )
                if existing_id is not None:
                    existing = self._commands[existing_id]
                    if (
                        existing["vehicle_id"] != vehicle_id
                        or existing["action"] != action
                    ):
                        raise ValueError(
                            "idempotency key conflict"
                        )
                    return existing.copy(), False

            if command_id in self._commands:
                raise ValueError(
                    f"command already exists: {command_id}"
                )

            command = self._new_command(
                command_id,
                vehicle_id,
                action,
            )
            self._commands[command_id] = command
            if idempotency_key is not None:
                self._idempotency_keys[idempotency_key] = command_id
            return command.copy(), True

    def get(self, command_id):
        with self._lock:
            if command_id not in self._commands:
                raise KeyError(
                    f"command not found: {command_id}"
                )

            return self._commands[command_id].copy()

    def apply_result(self, result):
        command_id = result.get("command_id")

        with self._lock:
            if command_id not in self._commands:
                raise KeyError(
                    f"command not found: {command_id}"
                )

            command = self._commands[command_id]

            if result.get("vehicle_id") != command["vehicle_id"]:
                raise ValueError("result vehicle_id mismatch")

            if result.get("action") != command["action"]:
                raise ValueError("result action mismatch")

            result_status = result.get("status")
            if result_status not in TERMINAL_STATUSES:
                raise ValueError(
                    f"invalid result status: {result_status}"
                )

            # 指令已经结束时，不允许后续重复消息改写最终结果
            if command["status"] in TERMINAL_STATUSES:
                return command.copy()

            command["status"] = result_status
            command["reason"] = result.get("reason")
            command["door_locked"] = result.get("door_locked")
            command["completed_at"] = utc_now()

            return command.copy()

    def expire_pending(
        self,
        command_id,
        reason="command_timeout",
    ):
        """Move a still-pending command to a terminal failed state."""
        with self._lock:
            if command_id not in self._commands:
                raise KeyError(
                    f"command not found: {command_id}"
                )

            command = self._commands[command_id]
            if command["status"] in TERMINAL_STATUSES:
                return command.copy()

            command["status"] = "failed"
            command["reason"] = reason
            command["completed_at"] = utc_now()
            return command.copy()

    def list_for_vehicle(self, vehicle_id, limit=20):
        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100")

        with self._lock:
            commands = [
                command.copy()
                for command in self._commands.values()
                if command["vehicle_id"] == vehicle_id
            ]

        commands.sort(
            key=lambda command: command["created_at"],
            reverse=True,
        )
        return commands[:limit]
