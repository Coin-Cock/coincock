"""Persistent device grants and single-use pairing codes."""

import asyncio
import hashlib
import secrets
import sqlite3
import time
from collections import Counter
from contextlib import contextmanager

from exchanges.utils import dlog
from main_app.auth_ip_guard import get_ban_store
from main_app.authorization_presence import AuthorizationPresence
from main_app.log_text import log_message

PAIR_SECONDS = 600
RATE_WINDOW = 300
RATE_ATTEMPTS = 5


class AuthorizationError(Exception):
    def __init__(self, code, status=400):
        self.code = code
        self.status = status


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class AuthorizationStore:
    def __init__(self, db):
        self.db = db
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS authorizations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token_hash TEXT NOT NULL UNIQUE,
                device TEXT NOT NULL,
                alias TEXT NOT NULL UNIQUE COLLATE NOCASE,
                authorized_at INTEGER NOT NULL,
                last_used_at INTEGER,
                ip TEXT
            );
            CREATE TABLE IF NOT EXISTS revoked_authorizations (
                token_hash TEXT PRIMARY KEY
            ) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS authorization_replacements (
                token_hash TEXT PRIMARY KEY,
                previous_id INTEGER NOT NULL REFERENCES authorizations(id) ON DELETE CASCADE,
                device TEXT NOT NULL,
                client_id TEXT NOT NULL
            ) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS authorization_replacements_previous
                ON authorization_replacements(previous_id);
            CREATE TABLE IF NOT EXISTS pairing_codes (
                code_hash TEXT PRIMARY KEY,
                owner_id INTEGER NOT NULL REFERENCES authorizations(id) ON DELETE CASCADE,
                expires_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS pairing_limits (
                ip TEXT PRIMARY KEY, attempts INTEGER NOT NULL, expires_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS operator_pairing_codes (
                code_hash TEXT PRIMARY KEY,
                expires_at INTEGER NOT NULL
            );
        """)
        self.presence = AuthorizationPresence(db)

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def authenticate(self, token, ip):
        if not token or len(token) > 1024:
            return None
        row = self.db.execute(
            "SELECT id, ip, last_used_at FROM authorizations WHERE token_hash=?", (digest(token),),
        ).fetchone()
        if row is None:
            return None
        now = int(time.time())
        if ip != row["ip"] or now - (row["last_used_at"] or 0) >= 60:
            self.db.execute(
                "UPDATE authorizations SET ip=?, last_used_at=? WHERE id=?", (ip, now, row["id"]),
            )
        return row["id"]

    def is_revoked(self, token):
        return bool(token and len(token) <= 1024 and self.db.execute(
            "SELECT 1 FROM revoked_authorizations WHERE token_hash=?", (digest(token),),
        ).fetchone())

    def is_replacement_pending(self, token):
        return bool(token and len(token) <= 1024 and self.db.execute(
            "SELECT 1 FROM authorization_replacements WHERE token_hash=?", (digest(token),),
        ).fetchone())

    def list(self):
        return [dict(row) for row in self.db.execute("""
            SELECT id, device, alias, authorized_at, last_used_at, ip
            FROM authorizations ORDER BY id
        """)]

    def report_presence(self, grant_id, client_id, device, ip, after):
        with self.transaction():
            self.require_owner(grant_id)
            return self.presence.report(grant_id, client_id, device, ip, int(time.time()), after)

    def list_with_presence(self, target_grant=None, target_client=None):
        active = self.presence.active_clients(int(time.time()))
        result = []
        for grant in self.list():
            clients = active.get(grant["id"], [])
            shared = len(clients) > 1
            if grant["id"] == target_grant and target_client and all(c["client_id"] != target_client for c in clients):
                target = self.presence.client(target_grant, target_client)
                if target is not None:
                    clients.append({**target, "highlight_only": True})
            result.append({**grant, "shared": shared, "clients": clients or [{
                "client_id": None,
                **{key: grant[key] for key in ("device", "alias", "last_used_at", "ip")},
            }]})
        return result

    def issue(self, owner_id):
        alphabet = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
        raw = "".join(secrets.choice(alphabet) for _ in range(20))
        with self.transaction():
            now = int(time.time())
            if owner_id is None:
                self.db.execute("INSERT INTO operator_pairing_codes VALUES (?, ?)", (digest(raw), now + PAIR_SECONDS))
            else:
                self.require_owner(owner_id)
                self.db.execute("INSERT INTO pairing_codes VALUES (?, ?, ?)", (digest(raw), owner_id, now + PAIR_SECONDS))
        dlog("AUTH", log_message("authorization.code_issued", owner_id if owner_id is not None else "CLI", PAIR_SECONDS))
        return {"code": "-".join(raw[i:i+5] for i in range(0, len(raw), 5)), "expires_at": now + PAIR_SECONDS}

    def _remove_expired_codes(self, now, owner_id=None):
        if owner_id is None:
            return self.db.execute(
                "DELETE FROM pairing_codes WHERE expires_at<=? RETURNING owner_id", (now,),
            ).fetchall()
        return self.db.execute(
            "DELETE FROM pairing_codes WHERE expires_at<=? AND owner_id=? RETURNING owner_id", (now, owner_id),
        ).fetchall()

    @staticmethod
    def _log_expired_codes(rows):
        for owner_id, count in Counter(row["owner_id"] for row in rows).items():
            dlog("AUTH", log_message("authorization.code_expired", owner_id, count))

    def expire_codes(self):
        now = int(time.time())
        self._log_expired_codes(self._remove_expired_codes(now))
        count = self.db.execute("DELETE FROM operator_pairing_codes WHERE expires_at<=?", (now,)).rowcount
        if count:
            dlog("AUTH", log_message("authorization.code_expired", "CLI", count))

    def allow_pair_attempt(self, ip):
        now = int(time.time())
        with self.transaction():
            self.db.execute("DELETE FROM pairing_limits WHERE expires_at<=?", (now,))
            row = self.db.execute("SELECT attempts FROM pairing_limits WHERE ip=?", (ip,)).fetchone()
            if row and row[0] >= RATE_ATTEMPTS:
                raise AuthorizationError("PAIR_RATE_LIMITED", 429)
            self.db.execute("""
                INSERT INTO pairing_limits VALUES (?, 1, ?)
                ON CONFLICT(ip) DO UPDATE SET attempts=attempts+1
            """, (ip, now + RATE_WINDOW))

    def redeem(self, code, device, ip, client_id, previous_token=None):
        code_hash = digest("".join(code.upper().split()).replace("-", ""))
        token = secrets.token_urlsafe(32)
        token_hash = digest(token)
        with self.transaction():
            now = int(time.time())
            used = self.db.execute(
                "DELETE FROM pairing_codes WHERE code_hash=? AND expires_at>? RETURNING owner_id", (code_hash, now),
            ).fetchone()
            operator_code = used is None and self.db.execute(
                "DELETE FROM operator_pairing_codes WHERE code_hash=? AND expires_at>?", (code_hash, now),
            ).rowcount
            if used is None and not operator_code:
                raise AuthorizationError("PAIR_CODE_INVALID", 403)
            previous = None
            if previous_token and len(previous_token) <= 1024:
                previous_hash = digest(previous_token)
                previous = self.db.execute(
                    "SELECT id FROM authorizations WHERE token_hash=? UNION ALL "
                    "SELECT previous_id FROM authorization_replacements WHERE token_hash=? AND client_id=?",
                    (previous_hash, previous_hash, client_id),
                ).fetchone()
            grant_id = None
            if previous is None:
                grant_id = self._insert(token_hash, device, ip, now)
            else:
                self.db.execute("""
                    INSERT INTO authorization_replacements (token_hash, previous_id, device, client_id)
                    VALUES (?, ?, ?, ?)
                """, (token_hash, previous["id"], device, client_id))
            was_blocked = self.db.execute(
                "SELECT 1 FROM ip_bans WHERE ip=? AND (until=-1 OR until>?)", (ip, now),
            ).fetchone()
            self.db.execute("DELETE FROM ip_bans WHERE ip=?", (ip,))
        issuer_id = used["owner_id"] if used is not None else "CLI"
        if grant_id is not None:
            dlog("AUTH", log_message("authorization.code_redeemed", issuer_id, grant_id, ip))
            dlog("AUTH", log_message("authorization.token_issued", grant_id))
        else:
            dlog("AUTH", log_message("authorization.replacement_pending", issuer_id, previous["id"], ip))
        if was_blocked:
            dlog("AUTH", log_message("authorization.ip_unblocked", ip, previous["id"] if previous is not None else grant_id))
        return token, previous is not None

    def confirm_replacement(self, token, ip):
        if not token or len(token) > 1024:
            return None
        with self.transaction():
            token_hash = digest(token)
            pending = self.db.execute(
                "DELETE FROM authorization_replacements WHERE token_hash=? "
                "RETURNING previous_id, device, client_id", (token_hash,),
            ).fetchone()
            if pending is None:
                return self.authenticate(token, ip)
            now = int(time.time())
            grant_id = self._insert(token_hash, pending["device"], ip, now)
            if self.presence.knows_client(pending["client_id"]):
                self.presence.observe(grant_id, pending["client_id"], pending["device"], ip, now)
            expired, invalidated = self._delete_grant(pending["previous_id"], now)
        dlog("AUTH", log_message("authorization.token_issued", grant_id))
        self._log_expired_codes(expired)
        dlog("AUTH", log_message("authorization.token_revoked", grant_id, pending["previous_id"], invalidated))
        return grant_id

    def _insert(self, token_hash, device, ip, now):
        short = device[:32]
        alias = short
        suffix = 2
        while self.db.execute("SELECT 1 FROM authorizations WHERE alias=?", (alias,)).fetchone():
            alias = f"{short} {suffix}"
            suffix += 1
        return self.db.execute("""
            INSERT INTO authorizations(token_hash, device, alias, authorized_at, last_used_at, ip)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (token_hash, device, alias, now, now if ip else None, ip)).lastrowid

    def bootstrap_existing_grant(self, token_hash, device):
        """One-time operator provisioning, outside the request path."""
        with self.transaction():
            if self.db.execute("SELECT 1 FROM authorizations LIMIT 1").fetchone():
                raise AuthorizationError("AUTH_ALREADY_CONFIGURED", 409)
            grant_id = self._insert(token_hash, device, None, int(time.time()))
        dlog("AUTH", log_message("authorization.grant_bootstrapped", grant_id))

    def require_owner(self, owner_id):
        if not self.db.execute("SELECT 1 FROM authorizations WHERE id=?", (owner_id,)).fetchone():
            raise AuthorizationError("TRADE_AUTH_REVOKED", 403)

    def rename(self, owner_id, grant_id, alias, client_id=None):
        with self.transaction():
            self.require_owner(owner_id)
            client = self.presence.rename(grant_id, client_id, alias) if client_id else None
            if client_id and client is None:
                raise AuthorizationError("AUTH_CLIENT_MISSING", 404)
            if client is None or client["is_primary"]:
                try:
                    updated = self.db.execute("UPDATE authorizations SET alias=? WHERE id=?", (alias, grant_id))
                except sqlite3.IntegrityError as exc:
                    raise AuthorizationError("AUTH_ALIAS_DUPLICATE", 409) from exc
                if not updated.rowcount:
                    raise AuthorizationError("AUTH_GRANT_MISSING", 404)
        dlog("AUTH", log_message("authorization.alias_renamed", owner_id, grant_id))

    def revoke(self, owner_id, grant_id, allow_last, require_shared=False):
        with self.transaction():
            self.require_owner(owner_id)
            if not self.db.execute("SELECT 1 FROM authorizations WHERE id=?", (grant_id,)).fetchone():
                raise AuthorizationError("AUTH_GRANT_MISSING", 404)
            now = int(time.time())
            if require_shared and not self.presence.is_shared(grant_id, now):
                raise AuthorizationError("AUTH_SHARED_ENDED", 409)
            if grant_id == owner_id and not allow_last and self.db.execute(
                "SELECT COUNT(*) FROM authorizations"
            ).fetchone()[0] == 1:
                raise AuthorizationError("AUTH_LAST_CONFIRM_REQUIRED", 409)
            expired, invalidated = self._delete_grant(grant_id, now)
        self._log_expired_codes(expired)
        dlog("AUTH", log_message("authorization.token_revoked", owner_id, grant_id, invalidated))

    def _delete_grant(self, grant_id, now):
        expired = self._remove_expired_codes(now, grant_id)
        invalidated = self.db.execute(
            "SELECT COUNT(*) FROM pairing_codes WHERE owner_id=?", (grant_id,),
        ).fetchone()[0]
        self.db.execute(
            "INSERT INTO revoked_authorizations SELECT token_hash FROM authorizations WHERE id=?", (grant_id,),
        )
        self.db.execute(
            "INSERT INTO revoked_authorizations "
            "SELECT token_hash FROM authorization_replacements WHERE previous_id=?", (grant_id,),
        )
        self.db.execute("DELETE FROM authorizations WHERE id=?", (grant_id,))
        return expired, invalidated


_store = None


def get_authorization_store():
    global _store
    if _store is None:
        _store = AuthorizationStore(get_ban_store().db)
    return _store


async def expire_auth_codes_loop():
    while True:
        try:
            get_authorization_store().expire_codes()
        except sqlite3.Error as exc:
            dlog("AUTH", log_message("authorization.expiry_failed", type(exc).__name__))
        await asyncio.sleep(5)
