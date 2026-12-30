"""任务提醒设置、已授权客户端的触发事件流与 Apple 推送订阅。"""

import base64
import sqlite3
from typing import Literal
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, StrictBool

from main_app.authorization_store import AuthorizationError, get_authorization_store
from strategies.alert_modules.web_push import (
    database, is_apple_endpoint, read_trigger_events, register_device, subscription_fingerprint,
    vapid_public_key,
)


router = APIRouter()
_KEY_PATTERN = r"^[A-Za-z0-9_-]+$"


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


class AlertSwitch(BaseModel):
    key: Literal["enableAudio", "enableNotify"]
    enabled: StrictBool


@router.put("/tasks/{task_id}/alert-notification")
async def update_alert_notification(task_id: str, payload: AlertSwitch):
    from main_modules import module_task
    from strategies.alert_modules.social_monitor_notifications import notification_changes

    task = module_task.ACTIVE_TASKS.get(task_id)
    if not task or task.get("strategy_name") != "alert":
        raise HTTPException(404, detail={"code": "ALERT_TASK_NOT_FOUND"})
    params = task["params"]
    key, enabled = payload.key, payload.enabled
    changes = notification_changes(params, {key: enabled})
    if changes:
        channel = "audio" if key == "enableAudio" else "notify"
        updated = {
            **task,
            "params": {**params, key: enabled},
            "notifications": {**task.get("notifications", {}), channel: enabled},
        }
        # 快照写入成功后才发布本次修改，运行中的策略继续使用原任务引用。
        module_task.module_history_records.persist_snapshot(
            {**module_task.ACTIVE_TASKS, task_id: updated}, force=True,
        )
        params[key] = enabled
        task["notifications"] = updated["notifications"]
        if not module_task._is_task_terminal(task):
            module_task._print_scoped_task_log(task_id, task, changes[0])
    return {"task_id": task_id, "key": key, "enabled": enabled}


@router.get("/alert/trigger-events")
async def trigger_events(request: Request, response: Response, after: int | None = Query(default=None, ge=0)):
    response.headers["Cache-Control"] = "no-store"
    try:
        store = get_authorization_store()
        store.require_owner(request.state.authorization_id)
        page = await read_trigger_events(after)
        store.require_owner(request.state.authorization_id)
        return page
    except AuthorizationError as exc:
        raise HTTPException(exc.status, detail={"code": exc.code}) from None
    except sqlite3.Error:
        raise HTTPException(503, detail={"code": "ALERT_TRIGGER_EVENTS_UNAVAILABLE"}) from None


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
            payload.keys.p256dh, payload.keys.auth, payload.title, payload.body,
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
