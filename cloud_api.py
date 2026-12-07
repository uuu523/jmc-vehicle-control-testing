import logging
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Header, Query, Request
from fastapi import HTTPException
from fastapi import status as http_status
from fastapi.responses import FileResponse

from command_store import CommandStore


KNOWN_VEHICLES = {"JMC-001"}
logger = logging.getLogger("uvicorn.error")
CONSOLE_PATH = Path(__file__).parent / "web" / "console.html"


def create_app(publisher, store=None, lifespan=None):
    command_store = (
        store
        if store is not None
        else CommandStore()
    )

    app = FastAPI(
        title="Connected Vehicle Cloud API",
        version="2.0.0",
        lifespan=lifespan,
    )
    app.state.command_store = command_store

    @app.middleware("http")
    async def trace_request(request: Request, call_next):
        request_id = (
            request.headers.get("X-Request-ID")
            or str(uuid4())
        )
        request.state.request_id = request_id
        started_at = perf_counter()
        logger.info(
            "request_id=%s event=http_request method=%s path=%s",
            request_id,
            request.method,
            request.url.path,
        )
        response = await call_next(request)
        duration_ms = (perf_counter() - started_at) * 1000
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request_id=%s event=http_response method=%s path=%s "
            "status=%s duration_ms=%.2f",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "service": "connected-vehicle-cloud",
        }

    @app.get("/console", include_in_schema=False)
    def vehicle_console():
        return FileResponse(CONSOLE_PATH)

    def create_vehicle_command(
        vehicle_id,
        action,
        idempotency_key,
    ):
        if vehicle_id not in KNOWN_VEHICLES:
            raise HTTPException(
                status_code=404,
                detail="vehicle not found",
            )

        if (
            idempotency_key is not None
            and (
                not idempotency_key.strip()
                or len(idempotency_key) > 64
            )
        ):
            raise HTTPException(
                status_code=422,
                detail="invalid idempotency key",
            )

        command_id = str(uuid4())

        try:
            command, created = command_store.create_or_get(
                command_id=command_id,
                vehicle_id=vehicle_id,
                action=action,
                idempotency_key=idempotency_key,
            )
        except ValueError as error:
            raise HTTPException(
                status_code=409,
                detail="idempotency key conflict",
            ) from error

        if not created:
            return command

        try:
            publisher.publish_command(
                command_id=command_id,
                vehicle_id=vehicle_id,
                action=action,
            )
        except Exception as error:
            command_store.apply_result(
                {
                    "command_id": command_id,
                    "vehicle_id": vehicle_id,
                    "action": action,
                    "status": "failed",
                    "reason": "mqtt_publish_failed",
                    "door_locked": None,
                }
            )

            raise HTTPException(
                status_code=503,
                detail={
                    "message": "MQTT publish failed",
                    "command_id": command_id,
                },
            ) from error

        return command

    @app.post(
        "/vehicles/{vehicle_id}/commands/unlock",
        status_code=http_status.HTTP_202_ACCEPTED,
    )
    def create_unlock_command(
        vehicle_id,
        idempotency_key: str | None = Header(
            default=None,
            alias="X-Idempotency-Key",
        ),
    ):
        return create_vehicle_command(
            vehicle_id,
            "unlock",
            idempotency_key,
        )

    @app.post(
        "/vehicles/{vehicle_id}/commands/lock",
        status_code=http_status.HTTP_202_ACCEPTED,
    )
    def create_lock_command(
        vehicle_id,
        idempotency_key: str | None = Header(
            default=None,
            alias="X-Idempotency-Key",
        ),
    ):
        return create_vehicle_command(
            vehicle_id,
            "lock",
            idempotency_key,
        )

    @app.get("/vehicles/{vehicle_id}/commands")
    def list_vehicle_commands(
        vehicle_id,
        limit: int = Query(default=20, ge=1, le=100),
    ):
        if vehicle_id not in KNOWN_VEHICLES:
            raise HTTPException(
                status_code=404,
                detail="vehicle not found",
            )
        return {
            "items": command_store.list_for_vehicle(
                vehicle_id,
                limit,
            )
        }

    @app.get("/commands/{command_id}")
    def get_command(command_id):
        try:
            return command_store.get(command_id)
        except KeyError as error:
            raise HTTPException(
                status_code=404,
                detail="command not found",
            ) from error

    return app
