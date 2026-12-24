"""Private Webhook links and authenticated public delivery."""

import logging
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request, Response
from pydantic import BaseModel

from main_app.log_text import log_message
from main_modules import module_strategy
from strategies.alert_modules.runtime_helpers import alert_log
from strategies.alert_modules.webhook import accept_message, parse_message, webhook_error
from strategies.alert_modules.webhook_credentials import (
    active_credential, rotate_credential, verify_credential, webhook_origin, webhook_url,
)
from strategies.alert_modules.webhook_reservations import reserve_url, release_reservation

router = APIRouter(prefix="/alerts/webhook")
public_app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
MAX_BODY_BYTES = 65536
PORT_CONFLICT_MARKER = Path("/etc/coincock/webhook-port-443-in-use")


class WebhookAccessFilter(logging.Filter):
    def filter(self, record):
        args = record.args
        if isinstance(args, tuple) and len(args) == 5:
            path = str(args[2]).split("?", 1)[0]
            return path != "/webhooks" and not path.startswith("/webhooks/")
        return True


logging.getLogger("uvicorn.access").addFilter(WebhookAccessFilter())


class ReservationRequest(BaseModel):
    key: str
    task_id: str | None = None
    previous_key: str | None = None


def link_port(request):
    if PORT_CONFLICT_MARKER.is_file():
        raise webhook_error("port_443_in_use", 503)
    server = request.scope.get("server")
    if not server or not server[1]:
        raise webhook_error("port_unavailable", 503)
    return server[1]


@router.post("/reserve")
async def reserve(payload: ReservationRequest, request: Request, response: Response):
    port = link_port(request)
    existing = None
    if payload.task_id:
        existing = module_strategy.ACTIVE_TASKS.get(payload.task_id)
        if not existing or not existing.get("_draft_child") or existing.get("status") not in {
            "WAITING_DISPATCH", "WAITING", "PENDING", "PAUSED",
        }:
            raise webhook_error("task_not_editable", 409)
    response.headers["Cache-Control"] = "no-store"
    return reserve_url(payload.key, port, existing, payload.previous_key)


@router.post("/release")
async def release(payload: ReservationRequest):
    release_reservation(payload.key)
    return {"released": True}


@router.get("/{task_id}/link")
async def get_link(task_id: str, request: Request, response: Response):
    port = link_port(request)
    origin = webhook_origin()
    _, token = active_credential(module_strategy.ACTIVE_TASKS.get(task_id))
    response.headers["Cache-Control"] = "no-store"
    return {"url": webhook_url(origin, port, task_id, token)}


@router.post("/{task_id}/rotate")
async def rotate_link(task_id: str, request: Request):
    link_port(request)
    webhook_origin()
    credential_id, _ = active_credential(module_strategy.ACTIVE_TASKS.get(task_id))
    rotate_credential(task_id, credential_id)
    alert_log(task_id, log_message("webhook.link_rotated"))
    return {"rotated": True}


@public_app.post("/{port}/{task_id}/{token}")
async def receive_webhook(port: str, task_id: str, token: str, request: Request):
    if PORT_CONFLICT_MARKER.is_file():
        raise webhook_error("port_443_in_use", 503)
    server = request.scope.get("server")
    if not server or port != str(server[1]):
        raise webhook_error("port_mismatch", 404)
    verify_credential(module_strategy.ACTIVE_TASKS.get(task_id), token)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_BODY_BYTES:
            raise webhook_error("message_too_large", 413)
    verify_credential(module_strategy.ACTIVE_TASKS.get(task_id), token)
    return accept_message(task_id, parse_message(bytes(body)), module_strategy.ACTIVE_TASKS)
