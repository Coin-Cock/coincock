"""Explicit frontend i18n payload helpers."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional


FRONTEND_I18N_PREFIX = "__frontend_i18n__:"
FRONTEND_I18N_TOKEN_RE = re.compile(r"__frontend_i18n__:[0-9a-f]+:")


def frontend_i18n(key: str, params: Optional[Dict[str, Any]] = None) -> str:
    payload: Dict[str, Any] = {"key": str(key or "").strip()}
    if params:
        payload["params"] = params
    raw = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    encoded = raw.hex()
    return f"{FRONTEND_I18N_PREFIX}{encoded}:"


def parse_frontend_i18n(value: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(value, str) or not FRONTEND_I18N_TOKEN_RE.fullmatch(value):
        return None
    encoded = value[len(FRONTEND_I18N_PREFIX):-1]
    if not encoded:
        return None
    try:
        raw = bytes.fromhex(encoded).decode("utf-8")
        payload = json.loads(raw)
    except Exception:
        return None
    return payload if isinstance(payload, dict) else None


def frontend_i18n_key(value: Any) -> str:
    payload = parse_frontend_i18n(value)
    return str((payload or {}).get("key") or "").strip()


def frontend_i18n_keys(value: Any) -> set[str]:
    """Collect explicit message keys, including keys nested in message parameters."""
    if isinstance(value, dict):
        return set().union(*(frontend_i18n_keys(item) for item in value.values()))
    if isinstance(value, (list, tuple)):
        return set().union(*(frontend_i18n_keys(item) for item in value))
    result = set()
    for match in FRONTEND_I18N_TOKEN_RE.finditer(str(value or "")):
        payload = parse_frontend_i18n(match.group())
        if payload:
            result.add(str(payload.get("key") or ""))
            result.update(frontend_i18n_keys(payload.get("params")))
    return result


def frontend_i18n_error_text(value: Any) -> str:
    """Expose machine keys and original parameters for language-independent error checks."""
    if isinstance(value, dict):
        return " ".join(frontend_i18n_error_text(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return " ".join(frontend_i18n_error_text(item) for item in value)

    def expand(match):
        payload = parse_frontend_i18n(match.group())
        if payload is None:
            return ""
        return f"{payload.get('key', '')} {frontend_i18n_error_text(payload.get('params'))}"

    return FRONTEND_I18N_TOKEN_RE.sub(expand, str(value or ""))
