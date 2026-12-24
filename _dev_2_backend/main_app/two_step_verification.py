"""Server-wide TOTP enrollment and per-device verification windows."""

import base64
import hmac
import re
import secrets
import time
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, urlencode

from cryptography.exceptions import InvalidTag
from fastapi import HTTPException, Request

from main_app.authorization_store import AuthorizationError, digest, get_authorization_store
from main_app.two_step_reset import clear_two_step
from main_app.two_step_secret_storage import decrypt_seed, encrypt_seed, load_key


STEP_SECONDS = 30
SETUP_SECONDS = 600
VERIFICATION_SECONDS = 180
ATTEMPT_LIMIT = 5
ISSUER = "CoinCock"
KEY_PATH = Path(__file__).resolve().parents[1] / "data" / "security" / "two_step_keys" / "wrapping.key"
VERIFICATION_HEADER = "x-two-step-window"


def fail(code, status=403):
    raise HTTPException(status_code=status, detail={"code": code})


def totp(secret, step):
    mac = hmac.digest(secret, step.to_bytes(8, "big"), "sha1")
    offset = mac[-1] & 15
    value = int.from_bytes(mac[offset:offset + 4], "big") & 0x7fffffff
    return f"{value % 1_000_000:06d}"


def matching_step(secret, code, now, last_step=-1):
    if not re.fullmatch(r"[0-9]{6}", code):
        return None
    current_step = now // STEP_SECONDS
    for step in (current_step, current_step - 1, current_step + 1):
        if step >= 0 and step > last_step and hmac.compare_digest(totp(secret, step), code):
            return step
    return None


class TwoStepVerification:
    def __init__(self, authorization, key_path):
        self.authorization = authorization
        self.db = authorization.db
        self.key_path = key_path
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS two_step_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                encrypted_seed BLOB NOT NULL,
                last_step INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS two_step_setups (
                grant_id INTEGER PRIMARY KEY REFERENCES authorizations(id) ON DELETE CASCADE,
                setup_id TEXT NOT NULL,
                encrypted_seed BLOB NOT NULL,
                expires_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS two_step_attempts (
                scope INTEGER PRIMARY KEY,
                attempts INTEGER NOT NULL,
                expires_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS two_step_client_windows (
                token_hash TEXT PRIMARY KEY,
                grant_id INTEGER NOT NULL REFERENCES authorizations(id) ON DELETE CASCADE,
                setting_id INTEGER NOT NULL DEFAULT 1 REFERENCES two_step_settings(id) ON DELETE CASCADE,
                verified_at REAL NOT NULL
            );
        """)

    def enabled(self):
        return self.db.execute("SELECT 1 FROM two_step_settings WHERE id=1").fetchone() is not None

    def status(self, grant_id, token=None):
        token_hash = digest(token) if token and re.fullmatch(r"[A-Za-z0-9_-]{43}", token) else None
        row = self.db.execute("""
            SELECT v.verified_at
            FROM two_step_settings s
            LEFT JOIN two_step_client_windows v ON v.token_hash=? AND v.grant_id=?
            WHERE s.id=1
        """, (token_hash, grant_id)).fetchone()
        verified_at = row["verified_at"] if row is not None else None
        return {
            "enabled": row is not None,
            "requires_verification": row is not None and (
                verified_at is None or not 0 <= time.time() - verified_at < VERIFICATION_SECONDS
            ),
        }

    def record_verification(self, grant_id, now):
        token = secrets.token_urlsafe(32)
        self.db.execute("DELETE FROM two_step_client_windows WHERE verified_at<=?", (now - VERIFICATION_SECONDS,))
        self.db.execute("""
            INSERT INTO two_step_client_windows(token_hash, grant_id, verified_at) VALUES (?, ?, ?)
        """, (digest(token), grant_id, now))
        return token

    def require_grant(self, grant_id):
        try:
            self.authorization.require_owner(grant_id)
        except AuthorizationError as error:
            fail(error.code, error.status)

    def read_seed(self, encrypted):
        try:
            return decrypt_seed(load_key(self.key_path), encrypted)
        except (OSError, ValueError, InvalidTag):
            fail("TWO_STEP_STORAGE_UNAVAILABLE", 503)

    def start_setup(self, grant_id, nickname):
        now = int(time.time())
        setup_id = secrets.token_urlsafe(24)
        secret = secrets.token_bytes(20)
        with self.authorization.transaction():
            self.require_grant(grant_id)
            if self.enabled():
                fail("TWO_STEP_ALREADY_ENABLED", 409)
            self.db.execute("DELETE FROM two_step_setups WHERE expires_at<=?", (now,))
            try:
                pending = self.db.execute("SELECT 1 FROM two_step_setups LIMIT 1").fetchone()
                encrypted = encrypt_seed(load_key(self.key_path, create=pending is None), secret)
            except (OSError, ValueError):
                fail("TWO_STEP_STORAGE_UNAVAILABLE", 503)
            self.db.execute("""
                INSERT INTO two_step_setups VALUES (?, ?, ?, ?)
                ON CONFLICT(grant_id) DO UPDATE SET
                    setup_id=excluded.setup_id, encrypted_seed=excluded.encrypted_seed, expires_at=excluded.expires_at
            """, (grant_id, setup_id, encrypted, now + SETUP_SECONDS))
        label = f"{ISSUER}:{quote(nickname.replace(':', '：'), safe='')}"
        query = urlencode({"secret": base64.b32encode(secret).decode("ascii"), "issuer": ISSUER})
        return {"setup_id": setup_id, "uri": f"otpauth://totp/{label}?{query}"}

    def allow_attempt(self, scope, now):
        with self.authorization.transaction():
            self.db.execute("DELETE FROM two_step_attempts WHERE expires_at<=?", (now,))
            row = self.db.execute("""
                INSERT INTO two_step_attempts VALUES (?, 1, ?)
                ON CONFLICT(scope) DO UPDATE SET attempts=attempts+1
                    WHERE attempts<?
                RETURNING attempts
            """, (scope, now + STEP_SECONDS, ATTEMPT_LIMIT)).fetchone()
        if row is None:
            fail("TWO_STEP_RATE_LIMITED", 429)

    def confirm_setup(self, grant_id, setup_id, code):
        self.allow_attempt(grant_id, int(time.time()))
        with self.authorization.transaction():
            self.require_grant(grant_id)
            now = time.time()
            if self.enabled():
                fail("TWO_STEP_ALREADY_ENABLED", 409)
            setup = self.db.execute("""
                SELECT encrypted_seed FROM two_step_setups WHERE grant_id=? AND setup_id=? AND expires_at>?
            """, (grant_id, setup_id, now)).fetchone()
            if setup is None:
                fail("TWO_STEP_SETUP_EXPIRED", 409)
            step = matching_step(self.read_seed(setup["encrypted_seed"]), code, int(now))
            if step is None:
                fail("TWO_STEP_INVALID")
            self.db.execute("INSERT INTO two_step_settings VALUES (1, ?, ?)", (setup["encrypted_seed"], step))
            self.db.execute("DELETE FROM two_step_setups")
            return self.record_verification(grant_id, now)

    def verify(self, grant_id, code):
        self.allow_attempt(0, int(time.time()))
        with self.authorization.transaction():
            self.require_grant(grant_id)
            now = time.time()
            step = self.verify_enabled_code(code, int(now))
            self.db.execute("UPDATE two_step_settings SET last_step=? WHERE id=1", (step,))
            return self.record_verification(grant_id, now)

    def verify_enabled_code(self, code, now):
        settings = self.db.execute("SELECT encrypted_seed, last_step FROM two_step_settings WHERE id=1").fetchone()
        if settings is None:
            fail("TWO_STEP_NOT_ENABLED", 409)
        step = matching_step(self.read_seed(settings["encrypted_seed"]), code, now, settings["last_step"])
        if step is None:
            fail("TWO_STEP_INVALID")
        return step

    def disable(self, grant_id, token):
        with self.authorization.transaction():
            self.require_grant(grant_id)
            self.require_recent_verification(grant_id, token)
            clear_two_step(self.db)

    def require_recent_verification(self, grant_id, token):
        if self.status(grant_id, token)["requires_verification"]:
            fail("TWO_STEP_REQUIRED")


@lru_cache(maxsize=1)
def get_two_step_verification():
    return TwoStepVerification(get_authorization_store(), KEY_PATH)


def require_two_step(request: Request):
    get_two_step_verification().require_recent_verification(
        request.state.authorization_id, request.headers.get(VERIFICATION_HEADER),
    )
