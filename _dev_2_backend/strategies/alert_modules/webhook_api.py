"""Authenticated reservations and IP-restricted public Webhook delivery."""

from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from pydantic import BaseModel

from main_modules import module_strategy
from strategies.alert_modules.webhook import (
    TRADINGVIEW_IPS, accept_message, parse_message, webhook_error,
)
from strategies.alert_modules.webhook_reservations import reserve_url, release_reservation

router = APIRouter(prefix="/alerts/webhook")
public_app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
MAX_BODY_BYTES = 65536
PORT_CONFLICT_MARKER = Path("/etc/coincock/webhook-port-443-in-use")


class ReservationRequest(BaseModel):
    key: str
    task_id: str | None = None
    previous_key: str | None = None


@router.post("/reserve")
async def reserve(payload: ReservationRequest, request: Request):
    if PORT_CONFLICT_MARKER.is_file():
        raise webhook_error("port_443_in_use", 503)
    server = request.scope.get("server")
    if not server or not server[1]:
        raise webhook_error("port_unavailable", 503)
    existing = None
    if payload.task_id:
        existing = module_strategy.ACTIVE_TASKS.get(payload.task_id)
        if not existing or not existing.get("_draft_child") or existing.get("status") not in {
            "WAITING_DISPATCH", "WAITING", "PENDING", "PAUSED",
        }:
            raise webhook_error("task_not_editable", 409)
    return await reserve_url(payload.key, server[1], existing, payload.previous_key)


@router.post("/release")
async def release(payload: ReservationRequest):
    release_reservation(payload.key)
    return {"released": True}


@public_app.post("/{port}/{task_id}")
async def receive_webhook(port: int, task_id: str, request: Request):
    # Uvicorn only accepts proxy headers from its trusted local Caddy peer.
    if not request.client or request.client.host not in TRADINGVIEW_IPS:
        raise webhook_error("source_forbidden", 403)
    if PORT_CONFLICT_MARKER.is_file():
        raise webhook_error("port_443_in_use", 503)
    server = request.scope.get("server")
    if not server or port != server[1]:
        raise webhook_error("port_mismatch", 404)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_BODY_BYTES:
            raise webhook_error("message_too_large", 413)
    return accept_message(task_id, parse_message(bytes(body)), module_strategy.ACTIVE_TASKS)
