"""Private Webhook credentials and links for active alert tasks."""

import hmac
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from main_app.state import get_system_shutdown_flag
from strategies.alert_modules.constants import ALERT_TERMINAL_STATUSES
from strategies.alert_modules.webhook import is_webhook_alert, webhook_error
from strategies.alert_modules.webhook_constants import WEBHOOK_TOKEN_PATTERN, parse_webhook_origin

CREDENTIAL_REF = "webhookCredentialId"
_STORE_PATH = Path(__file__).resolve().parents[2] / "data" / "security" / "webhook_credentials.sqlite3"


def webhook_origin():
    try:
        return parse_webhook_origin(os.environ.get("COINCOCK_WEBHOOK_ORIGIN", ""))[1]
    except ValueError as exc:
        raise webhook_error("origin_unavailable", 503) from exc


def webhook_url(origin, port, task_id, token):
    return f"{origin}/webhooks/{port}/{task_id}/{token}"


def new_token():
    return secrets.token_urlsafe(16)


@lru_cache(maxsize=1)
def _initialize_store(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS credentials ("
            "task_id TEXT PRIMARY KEY, credential_id TEXT NOT NULL, token TEXT NOT NULL)"
        )


def save_credential(task_id, credential_id, token):
    _initialize_store(_STORE_PATH)
    with closing(sqlite3.connect(_STORE_PATH)) as db, db:
        db.execute(
            "INSERT INTO credentials VALUES (?, ?, ?) ON CONFLICT(task_id) DO UPDATE "
            "SET credential_id=excluded.credential_id, token=excluded.token",
            (task_id, credential_id, token),
        )


def rotate_credential(task_id, credential_id):
    with closing(sqlite3.connect(_STORE_PATH)) as db, db:
        updated = db.execute(
            "UPDATE credentials SET token=? WHERE task_id=? AND credential_id=?",
            (new_token(), task_id, credential_id),
        )
        if not updated.rowcount:
            raise webhook_error("task_not_found", 404)


def revoke_credential(task_id, credential_id):
    if not credential_id or not _STORE_PATH.exists():
        return
    with closing(sqlite3.connect(_STORE_PATH)) as db, db:
        db.execute("DELETE FROM credentials WHERE task_id=? AND credential_id=?", (task_id, credential_id))


def revoke_all_credentials():
    if not _STORE_PATH.exists():
        return
    _initialize_store(_STORE_PATH)
    with closing(sqlite3.connect(_STORE_PATH)) as db, db:
        db.execute("DELETE FROM credentials")


def active_credential(task):
    if get_system_shutdown_flag() or not task or task.get("status") in ALERT_TERMINAL_STATUSES | {"EXPIRED"}:
        raise webhook_error("task_not_found", 404)
    deadline = task.get("alert_expiry_end_ts")
    if deadline is not None and time.time() >= deadline:
        raise webhook_error("task_not_found", 404)
    params = task.get("params") or {}
    credential_id = params.get(CREDENTIAL_REF)
    if not credential_id or not is_webhook_alert(task.get("strategy_name"), params):
        raise webhook_error("task_not_found", 404)
    _initialize_store(_STORE_PATH)
    with closing(sqlite3.connect(_STORE_PATH)) as db:
        row = db.execute(
            "SELECT token FROM credentials WHERE task_id=? AND credential_id=?",
            (task["task_id"], credential_id),
        ).fetchone()
    if row is None:
        raise webhook_error("task_not_found", 404)
    return credential_id, row[0]


def verify_credential(task, token):
    if not re.fullmatch(WEBHOOK_TOKEN_PATTERN, token):
        raise webhook_error("task_not_found", 404)
    _, expected = active_credential(task)
    if not hmac.compare_digest(expected, token):
        raise webhook_error("task_not_found", 404)
