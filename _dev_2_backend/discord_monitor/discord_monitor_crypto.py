"""Encryption helpers for Discord Bot tokens."""

from __future__ import annotations

import base64
import os
from typing import Any, Dict

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from discord_monitor.discord_monitor_paths import (
    DISCORD_MONITOR_STORAGE_KEY_PATH,
    ensure_discord_monitor_dirs,
)


def _discord_monitor_b64_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii")


def _discord_monitor_b64_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(str(value or "").encode("ascii"))


def load_discord_monitor_storage_key() -> bytes:
    ensure_discord_monitor_dirs()
    if DISCORD_MONITOR_STORAGE_KEY_PATH.exists():
        raw_key = DISCORD_MONITOR_STORAGE_KEY_PATH.read_text(encoding="utf-8").strip()
        key = _discord_monitor_b64_decode(raw_key)
        if len(key) == 32:
            return key
    key = os.urandom(32)
    DISCORD_MONITOR_STORAGE_KEY_PATH.write_text(
        _discord_monitor_b64_encode(key),
        encoding="utf-8",
    )
    return key


def encrypt_discord_monitor_secret(secret_value: Any) -> Dict[str, str]:
    plaintext = str(secret_value or "").encode("utf-8")
    nonce = os.urandom(12)
    encrypted = AESGCM(load_discord_monitor_storage_key()).encrypt(nonce, plaintext, None)
    return {
        "nonce": _discord_monitor_b64_encode(nonce),
        "ciphertext": _discord_monitor_b64_encode(encrypted),
    }


def decrypt_discord_monitor_secret(encrypted_payload: Any) -> str:
    if not isinstance(encrypted_payload, dict):
        return ""
    try:
        nonce = _discord_monitor_b64_decode(str(encrypted_payload.get("nonce") or ""))
        ciphertext = _discord_monitor_b64_decode(str(encrypted_payload.get("ciphertext") or ""))
        return AESGCM(load_discord_monitor_storage_key()).decrypt(nonce, ciphertext, None).decode("utf-8")
    except Exception:
        return ""
