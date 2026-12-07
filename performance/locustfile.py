from uuid import uuid4

from locust import HttpUser, between, task


class VehicleCloudUser(HttpUser):
    """Lightweight API baseline, not a production capacity claim."""

    wait_time = between(0.1, 0.4)

    @task(5)
    def health_check(self):
        with self.client.get(
            "/health",
            name="GET /health",
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"unexpected HTTP {response.status_code}")
            elif response.json().get("status") != "ok":
                response.failure("health payload did not report ok")

    @task(3)
    def list_vehicle_commands(self):
        with self.client.get(
            "/vehicles/JMC-001/commands?limit=5",
            name="GET /vehicles/:id/commands",
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"unexpected HTTP {response.status_code}")
            elif "items" not in response.json():
                response.failure("history response has no items")

    @task(1)
    def submit_unlock_command(self):
        unique_id = uuid4()
        with self.client.post(
            "/vehicles/JMC-001/commands/unlock",
            headers={
                "X-Request-ID": f"perf-{unique_id}",
                "X-Idempotency-Key": f"perf-{unique_id}",
            },
            name="POST /vehicles/:id/commands/unlock",
            catch_response=True,
        ) as response:
            if response.status_code != 202:
                response.failure(f"unexpected HTTP {response.status_code}")
                return
            payload = response.json()
            if payload.get("status") != "pending":
                response.failure("command was not accepted as pending")
            elif not payload.get("command_id"):
                response.failure("command_id is missing")
