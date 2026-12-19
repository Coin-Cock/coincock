"""Short-lived task-ID reservations for Webhook Alert forms."""

import asyncio
import ipaddress
import time
import uuid

import aiohttp

from main_app.log_text import log_message
from main_modules.module_record_id import (
    consume_requested_record_id, reserve_draft_record_id, return_reserved_record_id,
)
from strategies.alert_modules.runtime_helpers import alert_log
from strategies.alert_modules.webhook import (
    is_webhook_alert, public_ip_url, validate_webhook_params, webhook_error,
)

_RESERVATIONS = {}
_PUBLIC_IP = None
_PUBLIC_IP_TS = 0
_IP_LOCK = asyncio.Lock()
LEASE_SECONDS = 300


async def discover_public_ip():
    global _PUBLIC_IP, _PUBLIC_IP_TS
    async with _IP_LOCK:
        if _PUBLIC_IP is not None and time.monotonic() - _PUBLIC_IP_TS < 300:
            return _PUBLIC_IP
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5), trust_env=False) as session:
                async with session.get("https://api64.ipify.org") as response:
                    response.raise_for_status()
                    address = str(ipaddress.ip_address((await response.text()).strip()))
            public_ip_url(address, 1, "probe")
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
            raise webhook_error("public_ip_unavailable", 503) from exc
        _PUBLIC_IP, _PUBLIC_IP_TS = address, time.monotonic()
        return address


def release_reservation(key):
    item = _RESERVATIONS.pop(key, None)
    if item is None:
        return
    item["timer"].cancel()
    if item["local_key"] is not None:
        return_reserved_record_id(item["local_key"])
    alert_log(item["task_id"], log_message("webhook.reservation_released"))


async def reserve_url(key, port, existing_task=None, previous_key=None):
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
        if existing_task is None:
            task_id, _ = reserve_draft_record_id(local_key, suffix="t")
        else:
            task_id = existing_task["task_id"]
        expires = time.time() + LEASE_SECONDS
        timer = asyncio.get_running_loop().call_later(LEASE_SECONDS, release_reservation, key)
        item = {
            "task_id": task_id, "local_key": local_key, "expires": expires, "timer": timer,
        }
        _RESERVATIONS[key] = item
        alert_log(task_id, log_message("webhook.reservation_acquired", LEASE_SECONDS // 60))
    finally:
        if previous_key is not None:
            release_reservation(previous_key)
    try:
        address = await discover_public_ip()
        if _RESERVATIONS.get(key) is not item or time.time() >= expires:
            raise webhook_error("reservation_expired", 409)
        return {"task_id": task_id, "url": public_ip_url(address, port, task_id),
                "expires_at": expires, "lease_seconds": LEASE_SECONDS}
    except BaseException:
        if _RESERVATIONS.get(key) is item:
            release_reservation(key)
        raise


def validate_reservation(params, requested_id):
    key = params.get("webhookReservationKey")
    item = _RESERVATIONS.get(key)
    if not item or item["task_id"] != requested_id or time.time() >= item["expires"]:
        raise webhook_error("reservation_expired", 409)


def consume_reservation(params):
    item = _RESERVATIONS.pop(params.pop("webhookReservationKey"))
    item["timer"].cancel()


def prepare_submission(strategy_name, params, requested_id):
    if is_webhook_alert(strategy_name, params):
        validate_webhook_params(params)
        validate_reservation(params, requested_id)


def finish_submission(strategy_name, params):
    if is_webhook_alert(strategy_name, params):
        consume_reservation(params)


def prepare_plan_submission(strategy_name, params, existing_id):
    if not is_webhook_alert(strategy_name, params):
        return existing_id
    validate_webhook_params(params)
    if not params.get("webhookReservationKey"):
        if existing_id:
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
