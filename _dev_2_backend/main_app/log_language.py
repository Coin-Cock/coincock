"""Persist the selected backend log language."""

import json
from pathlib import Path


DEFAULT_LOG_LANGUAGE = "en"
SETTINGS_PATH = Path(__file__).resolve().parents[1] / "data" / "log_language.json"


def _read_language():
    try:
        payload = SETTINGS_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        return DEFAULT_LOG_LANGUAGE
    language = json.loads(payload)["language"]
    if language not in {"en", "zh"}:
        raise ValueError("invalid_log_language")
    return language


_language = _read_language()


def get_log_language():
    return _language


def set_log_language(language):
    global _language
    _language = language
