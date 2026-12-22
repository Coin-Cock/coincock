"""为加到 Apple 主屏幕的网页提供 Alert 推送订阅管理。"""

import base64
import sqlite3
from typing import Annotated
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, StrictBool, StringConstraints

from main_app.authorization_store import AuthorizationError, get_authorization_store
from strategies.alert_modules.web_push import (
    database, is_apple_endpoint, read_mobile_events, register_device, subscription_fingerprint,
    update_task_preference, vapid_public_key,
)


router = APIRouter()
_KEY_PATTERN = r"^[A-Za-z0-9_-]+$"
TaskId = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,128}$")]


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=87, max_length=87, pattern=_KEY_PATTERN)
    auth: str = Field(min_length=22, max_length=22, pattern=_KEY_PATTERN)


class DeviceSubscription(BaseModel):
    endpoint: str = Field(min_length=24, max_length=4096)
    keys: PushKeys
    application_server_key: str = Field(min_length=87, max_length=87, pattern=_KEY_PATTERN)
    expected_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=180)
    task_preferences: dict[TaskId, StrictBool] = Field(default_factory=dict, max_length=4096)


class TaskPreference(BaseModel):
    enabled: StrictBool


@router.get("/alert/mobile-events")
async def mobile_alert_events(request: Request, response: Response, after: int | None = Query(default=None, ge=0)):
    response.headers["Cache-Control"] = "no-store"
    try:
        events = await read_mobile_events(after)
        get_authorization_store().require_owner(request.state.authorization_id)
        return events
    except AuthorizationError as exc:
        raise HTTPException(exc.status, detail={"code": exc.code}) from None
    except sqlite3.Error:
        raise HTTPException(503, detail={"code": "ALERT_MOBILE_EVENTS_UNAVAILABLE"}) from None


@router.get("/alert/web-push/{client_id}")
async def web_push_status(client_id: UUID, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        db = database()
        registered = db.execute(
            "SELECT endpoint, public_key, auth_secret FROM alert_web_push_devices WHERE grant_id=? AND client_id=?",
            (request.state.authorization_id, str(client_id)),
        ).fetchone()
        return {
            "public_key": vapid_public_key(db),
            "fingerprint": subscription_fingerprint(*registered) if registered else None,
        }
    except (ImportError, sqlite3.Error, OSError, ValueError, InvalidTag):
        raise HTTPException(503, detail={"code": "ALERT_WEB_PUSH_UNAVAILABLE"}) from None


@router.put("/alert/web-push/{client_id}", status_code=204)
async def subscribe_web_push(client_id: UUID, payload: DeviceSubscription, request: Request):
    try:
        if not is_apple_endpoint(payload.endpoint):
            raise ValueError
        point = base64.urlsafe_b64decode(payload.keys.p256dh + "=")
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
        if len(base64.urlsafe_b64decode(payload.keys.auth + "==")) != 16:
            raise ValueError
    except ValueError:
        raise HTTPException(400, detail={"code": "ALERT_WEB_PUSH_SUBSCRIPTION_INVALID"}) from None
    try:
        if vapid_public_key(database()) != payload.application_server_key:
            raise HTTPException(409, detail={"code": "ALERT_WEB_PUSH_SUBSCRIPTION_CHANGED"})
        registered = register_device(
            request.state.authorization_id, str(client_id), payload.endpoint,
            payload.keys.p256dh, payload.keys.auth, payload.title, payload.body, payload.task_preferences,
            expected=payload.expected_fingerprint,
        )
    except AuthorizationError as exc:
        raise HTTPException(exc.status, detail={"code": exc.code}) from None
    except (ImportError, sqlite3.Error, OSError, ValueError, InvalidTag):
        raise HTTPException(503, detail={"code": "ALERT_WEB_PUSH_UNAVAILABLE"}) from None
    if registered is None:
        raise HTTPException(409, detail={"code": "ALERT_WEB_PUSH_SUBSCRIPTION_CHANGED"})
    if not registered:
        raise HTTPException(409, detail={"code": "ALERT_WEB_PUSH_DEVICE_LIMIT"})
    return Response(status_code=204)


@router.put("/alert/web-push/{client_id}/tasks/{task_id}", status_code=204)
async def set_web_push_task_preference(client_id: UUID, task_id: TaskId, payload: TaskPreference, request: Request):
    try:
        found = update_task_preference(request.state.authorization_id, str(client_id), task_id, payload.enabled)
    except sqlite3.Error:
        raise HTTPException(503, detail={"code": "ALERT_WEB_PUSH_UNAVAILABLE"}) from None
    if not found:
        raise HTTPException(409, detail={"code": "ALERT_WEB_PUSH_DEVICE_MISSING"})
    return Response(status_code=204)


@router.delete("/alert/web-push/{client_id}", status_code=204)
async def unsubscribe_web_push(client_id: UUID, request: Request):
    try:
        database().execute(
            "DELETE FROM alert_web_push_devices WHERE grant_id=? AND client_id=?",
            (request.state.authorization_id, str(client_id)),
        )
    except sqlite3.Error:
        raise HTTPException(503, detail={"code": "ALERT_WEB_PUSH_UNAVAILABLE"}) from None
    return Response(status_code=204)
