"""Small encryption helpers for Telegram monitor secrets."""

from __future__ import annotations

import base64
import os
from typing import Any, Dict

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from telegram_monitor.telegram_monitor_paths import (
    TELEGRAM_MONITOR_STORAGE_KEY_PATH,
    ensure_telegram_monitor_dirs,
)


def _telegram_monitor_b64_encode(raw_value: bytes) -> str:
    return base64.urlsafe_b64encode(raw_value).decode("ascii").rstrip("=")


def _telegram_monitor_b64_decode(text_value: str) -> bytes:
    normalized_text = str(text_value or "").strip()
    if not normalized_text:
        return b""
    return base64.urlsafe_b64decode((normalized_text + "=" * (-len(normalized_text) % 4)).encode("ascii"))


def load_telegram_monitor_storage_key() -> bytes:
    ensure_telegram_monitor_dirs()
    if TELEGRAM_MONITOR_STORAGE_KEY_PATH.exists():
        key_text = TELEGRAM_MONITOR_STORAGE_KEY_PATH.read_text(encoding="utf-8").strip()
        key_value = _telegram_monitor_b64_decode(key_text)
        if len(key_value) == 32:
            return key_value
    key_value = AESGCM.generate_key(bit_length=256)
    TELEGRAM_MONITOR_STORAGE_KEY_PATH.write_text(_telegram_monitor_b64_encode(key_value), encoding="utf-8")
    return key_value


def encrypt_telegram_monitor_secret(secret_value: Any) -> Dict[str, str]:
    key_value = load_telegram_monitor_storage_key()
    nonce_value = os.urandom(12)
    raw_value = str(secret_value or "").encode("utf-8")
    encrypted_value = AESGCM(key_value).encrypt(nonce_value, raw_value, None)
    return {
        "nonce": _telegram_monitor_b64_encode(nonce_value),
        "ciphertext": _telegram_monitor_b64_encode(encrypted_value),
    }


def decrypt_telegram_monitor_secret(encrypted_payload: Any) -> str:
    if not isinstance(encrypted_payload, dict):
        return ""
    nonce_value = _telegram_monitor_b64_decode(str(encrypted_payload.get("nonce") or ""))
    encrypted_value = _telegram_monitor_b64_decode(str(encrypted_payload.get("ciphertext") or ""))
    if not nonce_value or not encrypted_value:
        return ""
    key_value = load_telegram_monitor_storage_key()
    return AESGCM(key_value).decrypt(nonce_value, encrypted_value, None).decode("utf-8")

