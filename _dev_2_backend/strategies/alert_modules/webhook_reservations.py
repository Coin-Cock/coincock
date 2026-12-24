"""Short-lived task-ID reservations for Webhook Alert forms."""

import asyncio
import sqlite3
import time
import uuid

from main_app.log_text import log_message
from main_app.state import ACTIVE_TASKS, get_system_shutdown_flag
from main_modules.module_record_id import (
    consume_requested_record_id, reserve_draft_record_id, return_reserved_record_id,
)
from strategies.alert_modules.runtime_helpers import alert_log
from strategies.alert_modules.webhook import (
    is_webhook_alert, validate_webhook_params, webhook_error,
)
from strategies.alert_modules.webhook_credentials import (
    CREDENTIAL_REF, active_credential, new_token, revoke_all_credentials, save_credential, webhook_origin, webhook_url,
)

_RESERVATIONS = {}
LEASE_SECONDS = 300


def release_reservation(key):
    item = _RESERVATIONS.pop(key, None)
    if item is None:
        return
    item["timer"].cancel()
    if item["local_key"] is not None:
        return_reserved_record_id(item["local_key"])
    alert_log(item["task_id"], log_message("webhook.reservation_released"))


def clear_webhook_links():
    for key in list(_RESERVATIONS):
        release_reservation(key)
    revoke_all_credentials()


def clear_webhook_links_on_shutdown():
    try:
        clear_webhook_links()
    except (OSError, sqlite3.Error) as exc:
        print(log_message("webhook.shutdown_cleanup_failed", type(exc).__name__))


def reserve_url(key, port, existing_task=None, previous_key=None):
    if get_system_shutdown_flag():
        raise webhook_error("reservation_expired", 409)
    try:
        key = str(uuid.UUID(key))
        if previous_key is not None:
            previous_key = str(uuid.UUID(previous_key))
    except (ValueError, TypeError, AttributeError) as exc:
        raise webhook_error("invalid_reservation") from exc
    if previous_key == key:
        raise webhook_error("invalid_reservation")
    release_reservation(key)
    local_key = f"webhook:{key}" if existing_task is None else None
    try:
        origin = webhook_origin()
        if existing_task is None:
            task_id, _ = reserve_draft_record_id(local_key, suffix="t")
        else:
            task_id = existing_task["task_id"]
        reuse_credential = existing_task is not None and is_webhook_alert(
            existing_task.get("strategy_name"), existing_task.get("params") or {},
        )
        if reuse_credential:
            credential_id, token = active_credential(existing_task)
        else:
            credential_id, token = uuid.uuid4().hex, new_token()
        expires = time.time() + LEASE_SECONDS
        timer = asyncio.get_running_loop().call_later(LEASE_SECONDS, release_reservation, key)
        item = {
            "task_id": task_id, "local_key": local_key, "expires": expires, "timer": timer,
            "credential_id": credential_id, "token": token,
            "reuse_credential": reuse_credential,
        }
        _RESERVATIONS[key] = item
        alert_log(task_id, log_message("webhook.reservation_acquired", LEASE_SECONDS // 60))
        return {"task_id": task_id, "url": webhook_url(origin, port, task_id, token),
                "expires_at": expires, "lease_seconds": LEASE_SECONDS}
    finally:
        if previous_key is not None:
            release_reservation(previous_key)


def validate_reservation(params, requested_id):
    key = params.get("webhookReservationKey")
    item = _RESERVATIONS.get(key)
    if get_system_shutdown_flag() or not item or item["task_id"] != requested_id or time.time() >= item["expires"]:
        raise webhook_error("reservation_expired", 409)


def consume_reservation(params):
    key = params["webhookReservationKey"]
    item = _RESERVATIONS.get(key)
    if get_system_shutdown_flag() or item is None or time.time() >= item["expires"]:
        raise webhook_error("reservation_expired", 409)
    current_task = ACTIVE_TASKS.get(item["task_id"])
    current_ref = (current_task.get("params") or {}).get(CREDENTIAL_REF) if current_task else None
    if item["reuse_credential"]:
        if current_ref != item["credential_id"]:
            raise webhook_error("reservation_expired", 409)
        active_credential(current_task)
    else:
        if current_ref:
            raise webhook_error("reservation_expired", 409)
        save_credential(item["task_id"], item["credential_id"], item["token"])
    params[CREDENTIAL_REF] = item["credential_id"]
    params.pop("webhookReservationKey")
    _RESERVATIONS.pop(key)
    item["timer"].cancel()


def prepare_submission(strategy_name, params, requested_id):
    if is_webhook_alert(strategy_name, params):
        params.pop(CREDENTIAL_REF, None)
        params.pop("webhookUrl", None)
        validate_webhook_params(params)
        validate_reservation(params, requested_id)


def finish_submission(strategy_name, params):
    if is_webhook_alert(strategy_name, params):
        consume_reservation(params)


def prepare_plan_submission(strategy_name, params, existing_id):
    params.pop(CREDENTIAL_REF, None)
    params.pop("webhookUrl", None)
    if not is_webhook_alert(strategy_name, params):
        return existing_id
    validate_webhook_params(params)
    if not params.get("webhookReservationKey"):
        if existing_id:
            params[CREDENTIAL_REF], _ = active_credential(ACTIVE_TASKS.get(existing_id))
            return existing_id
        raise webhook_error("reservation_expired", 409)
    requested_id = params.get("requested_task_id")
    validate_reservation(params, requested_id)
    if existing_id and requested_id != existing_id:
        raise webhook_error("task_mismatch", 409)
    return requested_id


def finish_plan_submission(strategy_name, params):
    if is_webhook_alert(strategy_name, params):
        validate_webhook_params(params)
        if params.get("webhookReservationKey"):
            consume_reservation(params)
            params.pop("requested_task_id", None)


def resolve_draft_record_id(strategy_name, params, existing_id, occupied_ids):
    requested_id = prepare_plan_submission(strategy_name, params, existing_id)
    if is_webhook_alert(strategy_name, params) and not existing_id:
        requested_id = consume_requested_record_id(requested_id, suffix="t", occupied_ids=occupied_ids)
    finish_plan_submission(strategy_name, params)
    return requested_id
