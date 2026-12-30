"""存储任务触发事件，唤醒已授权客户端并安排 Apple 网页推送。"""

import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
from importlib.util import find_spec
from urllib.parse import urlsplit

import requests
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from exchanges.utils import dlog
from main_app.authorization_store import get_authorization_store
from main_app.log_text import log_message
from main_app.two_step_secret_storage import load_key


_TTL = 300
_EVENT_TTL = 7 * 24 * 60 * 60
_MAX_EVENTS = 32768
_MAX_SUBSCRIPTIONS = 128
_MAX_PENDING = 4096
_BATCH_SIZE = 8
_STORAGE_RETRY_SECONDS = 10
_STORAGE_LOG_INTERVAL = 60
_WRAPPING_KEY = Path(__file__).resolve().parents[2] / "data" / "security" / "alert_web_push" / "wrapping.key"
_KEY_CONTEXT = b"coincock:alert-web-push:vapid:v1"
_NONCE_LENGTH = 12
_initialized_db = None
_events_changed = asyncio.Event()
_push_queue_changed = asyncio.Event()
_last_storage_errors = {}


def _log_storage_failure(message_key, exc):
    cause = getattr(exc, "sqlite_errorname", None) or type(exc).__name__
    if isinstance(exc, sqlite3.Error):
        cause = f"{cause}: {exc}"
    now = time.monotonic()
    last = _last_storage_errors.get(message_key)
    if last and last[0] == cause and now - last[1] < _STORAGE_LOG_INTERVAL:
        return
    _last_storage_errors[message_key] = (cause, now)
    dlog("ALERT", log_message(message_key, cause=cause))


def database():
    global _initialized_db
    db = get_authorization_store().db
    if db is not _initialized_db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS alert_web_push_key (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                encrypted_pem BLOB NOT NULL
            );
            CREATE TABLE IF NOT EXISTS alert_web_push_devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                grant_id INTEGER NOT NULL REFERENCES authorizations(id) ON DELETE CASCADE,
                client_id TEXT NOT NULL,
                endpoint TEXT NOT NULL UNIQUE,
                public_key TEXT NOT NULL,
                auth_secret TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                UNIQUE (grant_id, client_id)
            );
            CREATE TABLE IF NOT EXISTS alert_web_push_outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id INTEGER NOT NULL REFERENCES alert_web_push_devices(id) ON DELETE CASCADE,
                event TEXT NOT NULL,
                next_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                UNIQUE (device_id, event)
            );
            CREATE TABLE IF NOT EXISTS alert_trigger_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event TEXT NOT NULL UNIQUE,
                platform TEXT NOT NULL,
                task_id TEXT NOT NULL,
                notify INTEGER NOT NULL,
                audio_file TEXT NOT NULL,
                symbol TEXT NOT NULL,
                detail TEXT NOT NULL,
                trigger_count INTEGER,
                created_at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS alert_trigger_events_created ON alert_trigger_events(created_at);
        """)
        _initialized_db = db
    return db


def vapid_public_key(db):
    from py_vapid import Vapid

    if find_spec("pywebpush") is None:
        raise ImportError("pywebpush")
    existing = db.execute("SELECT encrypted_pem FROM alert_web_push_key WHERE id=1").fetchone()
    if existing is None:
        vapid = Vapid()
        vapid.generate_keys()
        nonce = os.urandom(_NONCE_LENGTH)
        wrapped = nonce + load_key(_WRAPPING_KEY, create=True).encrypt(nonce, vapid.private_pem(), _KEY_CONTEXT)
        db.execute("INSERT OR IGNORE INTO alert_web_push_key VALUES (1, ?)", (wrapped,))
        _push_queue_changed.set()
        existing = db.execute("SELECT encrypted_pem FROM alert_web_push_key WHERE id=1").fetchone()
    public_key = Vapid.from_pem(_unwrap_vapid_key(existing[0])).public_key.public_bytes(
        Encoding.X962, PublicFormat.UncompressedPoint,
    )
    return base64.urlsafe_b64encode(public_key).rstrip(b"=").decode("ascii")


def _unwrap_vapid_key(wrapped):
    return load_key(_WRAPPING_KEY).decrypt(wrapped[:_NONCE_LENGTH], wrapped[_NONCE_LENGTH:], _KEY_CONTEXT)


def is_apple_endpoint(endpoint):
    if any(not (32 < ord(char) < 127) for char in endpoint) or "\\" in endpoint:
        return False
    try:
        url = urlsplit(endpoint)
        return (
            url.scheme == "https" and url.netloc == url.hostname
            and url.hostname.endswith(".push.apple.com")
            and len(url.path) > 1 and not url.query and not url.fragment
        )
    except (AttributeError, ValueError):
        return False


def subscription_fingerprint(endpoint, public_key, auth_secret):
    payload = json.dumps([endpoint, public_key, auth_secret], separators=(",", ":")).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def register_device(grant_id, client_id, endpoint, public_key, auth_secret, title, body, *, expected=None):
    db = database()
    store = get_authorization_store()
    with store.transaction():
        store.require_owner(grant_id)
        known = db.execute(
            "SELECT endpoint, public_key, auth_secret FROM alert_web_push_devices WHERE grant_id=? AND client_id=?",
            (grant_id, client_id),
        ).fetchone()
        if expected is not None and (known is None or subscription_fingerprint(*known) != expected):
            return None
        if expected is not None and db.execute(
            "SELECT 1 FROM alert_web_push_devices WHERE endpoint=? AND (grant_id<>? OR client_id<>?)",
            (endpoint, grant_id, client_id),
        ).fetchone():
            return None
        db.execute(
            "DELETE FROM alert_web_push_devices WHERE endpoint=? AND (grant_id<>? OR client_id<>?)",
            (endpoint, grant_id, client_id),
        )
        if not known and db.execute("SELECT COUNT(*) FROM alert_web_push_devices").fetchone()[0] >= _MAX_SUBSCRIPTIONS:
            return False
        db.execute("""
            INSERT INTO alert_web_push_devices (grant_id, client_id, endpoint, public_key, auth_secret, title, body)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (grant_id, client_id) DO UPDATE SET endpoint=excluded.endpoint,
                public_key=excluded.public_key, auth_secret=excluded.auth_secret, title=excluded.title, body=excluded.body
        """, (grant_id, client_id, endpoint, public_key, auth_secret, title, body))
        return True


def record_alert_notification_event(task_id, task, count):
    _record_trigger("alert", task_id, f"{task_id}:{count}", task["params"],
                    count=count, detail=task.get("error") or "")


def record_social_monitor_notification(platform, task_id, event_id, settings):
    _record_trigger(platform, task_id, f"social-{platform}-{event_id}", settings)


def _record_trigger(platform, task_id, event, settings, *, count=None, detail=""):
    global _events_changed
    try:
        db = database()
        now = int(time.time())
        notify = settings.get("enableNotify") is True
        audio = settings.get("audioFile") or "tv_alert_single_tone.mp3"
        with get_authorization_store().transaction():
            inserted = db.execute("""
                INSERT OR IGNORE INTO alert_trigger_events
                    (event, platform, task_id, notify, audio_file, symbol, detail, trigger_count, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (event, platform, task_id, notify, audio if settings.get("enableAudio") is True else "",
                  settings.get("symbol") or "", detail, count, now))
            if not inserted.rowcount:
                return
            db.execute(
                "DELETE FROM alert_trigger_events WHERE id<=? OR created_at<=?",
                (inserted.lastrowid - _MAX_EVENTS, now - _EVENT_TTL),
            )
            if notify:
                db.execute("""
                    INSERT OR IGNORE INTO alert_web_push_outbox (device_id, event, next_at, expires_at)
                    SELECT id, ?, ?, ? FROM alert_web_push_devices
                    ORDER BY id LIMIT MAX(0, ? - (SELECT COUNT(*) FROM alert_web_push_outbox))
                """, (event, now, now + _TTL, _MAX_PENDING))
        _events_changed.set()
        _events_changed = asyncio.Event()
        if notify:
            _push_queue_changed.set()
        _last_storage_errors.pop("alert_web_push.record_failed", None)
    except sqlite3.Error as exc:
        _log_storage_failure("alert_web_push.record_failed", exc)


async def read_trigger_events(after):
    db = database()
    if after is None:
        cursor = db.execute("SELECT COALESCE(MAX(id), 0) FROM alert_trigger_events").fetchone()[0]
        return {"cursor": cursor, "events": []}

    def collect():
        return db.execute("""
            SELECT * FROM alert_trigger_events
            WHERE id>? AND created_at>? ORDER BY id LIMIT 100
        """, (after, int(time.time()) - _EVENT_TTL)).fetchall()

    change = _events_changed
    events = collect()
    if not events:
        try:
            await asyncio.wait_for(change.wait(), timeout=20)
        except asyncio.TimeoutError:
            return {"cursor": after, "events": []}
        events = collect()
    return {"cursor": events[-1]["id"] if events else after, "events": [dict(event) for event in events]}


class _PushSession(requests.Session):
    def post(self, url, data=None, json=None, **kwargs):
        return super().post(url, data=data, json=json, allow_redirects=False, **kwargs)


def _send(row, pem):
    try:
        from py_vapid import Vapid
        from pywebpush import WebPushException, webpush
    except ImportError:
        return 503

    if not is_apple_endpoint(row["endpoint"]):
        return 410
    try:
        with _PushSession() as session:
            response = webpush(
                {"endpoint": row["endpoint"], "keys": {"p256dh": row["public_key"], "auth": row["auth_secret"]}},
                data=json.dumps({"event": row["event"], "title": row["title"], "body": row["body"],
                                 "sound": bool(row["audio_file"])}),
                vapid_private_key=Vapid.from_pem(pem),
                vapid_claims={"sub": "https://coincock.app"},
                ttl=max(0, row["expires_at"] - int(time.time())), timeout=8, requests_session=session,
            )
            return response.status_code
    except WebPushException as exc:
        return exc.response.status_code if exc.response is not None else 400
    except requests.RequestException:
        return 503
    except ValueError:
        return 400


async def alert_web_push_loop():
    while True:
        _push_queue_changed.clear()
        try:
            db = database()
            now = int(time.time())
            db.execute("DELETE FROM alert_web_push_outbox WHERE expires_at<=?", (now,))
            next_at, expires_at = db.execute(
                "SELECT MIN(next_at), MIN(expires_at) FROM alert_web_push_outbox"
            ).fetchone()
            wake_at = min(next_at, expires_at) if next_at is not None else None
            if next_at is not None and next_at <= now:
                key = db.execute("SELECT encrypted_pem FROM alert_web_push_key WHERE id=1").fetchone()
                wake_at = expires_at
            else:
                key = None
            if key is not None:
                rows = db.execute("""
                    SELECT outbox.*, trigger.audio_file, device.endpoint, device.public_key, device.auth_secret, device.title, device.body
                    FROM alert_web_push_outbox AS outbox
                    JOIN alert_web_push_devices AS device ON device.id=outbox.device_id
                    LEFT JOIN alert_trigger_events AS trigger ON trigger.event=outbox.event
                    WHERE outbox.next_at<=? ORDER BY outbox.id LIMIT ?
                """, (now, _BATCH_SIZE)).fetchall()
                pem = _unwrap_vapid_key(key[0])
                statuses = await asyncio.gather(*(asyncio.to_thread(_send, row, pem) for row in rows))
                for row, status in zip(rows, statuses):
                    current = db.execute(
                        "SELECT endpoint, public_key, auth_secret FROM alert_web_push_devices WHERE id=?",
                        (row["device_id"],),
                    ).fetchone()
                    if current is None or tuple(current) != (row["endpoint"], row["public_key"], row["auth_secret"]):
                        continue
                    if status in (404, 410):
                        db.execute(
                            "DELETE FROM alert_web_push_devices WHERE id=? AND endpoint=?",
                            (row["device_id"], row["endpoint"]),
                        )
                    if status in (408, 429) or status >= 500:
                        db.execute("UPDATE alert_web_push_outbox SET next_at=? WHERE id=?", (now + 20, row["id"]))
                    else:
                        db.execute("DELETE FROM alert_web_push_outbox WHERE id=?", (row["id"],))
                        if status < 200 or (status >= 300 and status not in (404, 410)):
                            dlog("ALERT", log_message("alert_web_push.provider_rejected", status=status))
                wake_at = now
        except sqlite3.Error as exc:
            _log_storage_failure("alert_web_push.queue_failed", exc)
        except (OSError, ValueError, InvalidTag) as exc:
            _log_storage_failure("alert_web_push.key_failed", exc)
        else:
            _last_storage_errors.pop("alert_web_push.queue_failed", None)
            _last_storage_errors.pop("alert_web_push.key_failed", None)
            if wake_at is None:
                await _push_queue_changed.wait()
            else:
                delay = wake_at - time.time()
                if delay > 0:
                    try:
                        await asyncio.wait_for(_push_queue_changed.wait(), timeout=delay)
                    except asyncio.TimeoutError:
                        pass
                else:
                    await asyncio.sleep(0)
            continue
        await asyncio.sleep(_STORAGE_RETRY_SECONDS)
