"""鉴权失败的分级 IP 封禁及最前置的轻量拦截。"""

from main_app.log_text import log_message
from contextlib import contextmanager
import logging
import sqlite3
import time
from contextvars import ContextVar
from pathlib import Path


_silent_rejection = ContextVar("auth_ip_silent_rejection", default=False)
_store = None
_BODY = b'{"detail":{"code":"TRADE_IP_BLOCKED"}}'
PAIR_PATH = "/authorization/pair"
SESSION_PATH = "/authorization/session"
API_KEY_NAME = "x-trade-token"
_API_KEY_HEADER = API_KEY_NAME.encode("ascii")


class IPBanStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS ip_bans ("
            "ip TEXT PRIMARY KEY, stage INTEGER NOT NULL, "
            "failures INTEGER NOT NULL, until REAL NOT NULL)"
        )
    def is_blocked(self, ip, now=None):
        now = time.time() if now is None else now
        row = self.db.execute("SELECT until FROM ip_bans WHERE ip=?", (ip,)).fetchone()
        return bool(row and (row[0] == -1 or row[0] > now))

    def unblock(self, ip):
        self.db.execute("DELETE FROM ip_bans WHERE ip=?", (ip,))

    def record_failure(self, ip, now=None):
        now = time.time() if now is None else now
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute(
                "SELECT stage, failures, until FROM ip_bans WHERE ip=?", (ip,)
            ).fetchone()
            stage, failures, until = row if row else (0, 0, 0)
            if until == -1 or until > now:
                self.db.execute("COMMIT")
                return None
            failures += 1
            duration = None
            if stage == 2:
                stage, failures, until, duration = 3, 0, -1, log_message('main_app_auth_ip_guard.record_failure_03')
            elif failures >= 3:
                stage += 1
                failures = 0
                until = now + (3600 if stage == 1 else 86400)
                duration = log_message('main_app_auth_ip_guard.record_failure_02') if stage == 1 else log_message('main_app_auth_ip_guard.record_failure_01')
            self.db.execute(
                "INSERT INTO ip_bans VALUES (?, ?, ?, ?) "
                "ON CONFLICT(ip) DO UPDATE SET "
                "stage=excluded.stage, failures=excluded.failures, until=excluded.until",
                (ip, stage, failures, until),
            )
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return duration


def get_ban_store():
    global _store
    if _store is None:
        directory = Path(__file__).resolve().parents[1] / "data" / "security"
        directory.mkdir(parents=True, exist_ok=True)
        _store = IPBanStore(directory / "auth_ip_bans.sqlite3")
    return _store


class _BlockedAccessFilter(logging.Filter):
    def filter(self, record):
        return not _silent_rejection.get()


@contextmanager
def suppress_blocked_access_log():
    marker = _silent_rejection.set(True)
    try:
        yield
    finally:
        _silent_rejection.reset(marker)


class AuthIPGate:
    def __init__(self, app):
        self.app = app
        self.store = get_ban_store()
        logger = logging.getLogger("uvicorn.access")
        if not any(isinstance(item, _BlockedAccessFilter) for item in logger.filters):
            logger.addFilter(_BlockedAccessFilter())

    async def __call__(self, scope, receive, send):
        if scope["type"] not in {"http", "websocket"}:
            return await self.app(scope, receive, send)
        if scope["type"] == "http" and scope.get("path") == PAIR_PATH and scope.get("method") in {"POST", "OPTIONS"}:
            return await self.app(scope, receive, send)
        if scope["type"] == "http" and scope.get("path") == SESSION_PATH and scope.get("method") in {"GET", "POST", "OPTIONS"}:
            return await self.app(scope, receive, send)
        client = scope.get("client")
        if not client:
            return await self.app(scope, receive, send)
        blocked = self.store.is_blocked(client[0])
        scope["coincock.ip_blocked"] = blocked
        if not blocked:
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        has_token = any(key == _API_KEY_HEADER and 0 < len(value) <= 1024
                        for key, value in scope.get("headers", ()))
        if (scope["type"] == "http" and has_token and scope.get("method") != "OPTIONS"
                and path != "/ready" and path != "/webhooks" and not path.startswith("/webhooks/")):
            return await self.app(scope, receive, send)
        with suppress_blocked_access_log():
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
                return
            await send({
                "type": "http.response.start", "status": 403,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(_BODY)).encode("ascii")),
                            (b"connection", b"close")],
            })
            await send({"type": "http.response.body", "body": _BODY})
