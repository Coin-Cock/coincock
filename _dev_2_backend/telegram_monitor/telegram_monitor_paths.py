"""Filesystem paths for the Telegram monitor service."""

from __future__ import annotations

from pathlib import Path


TELEGRAM_MONITOR_HOME_DIR = Path.home() / ".trading_bot" / "telegram_monitor"
TELEGRAM_MONITOR_SESSION_DIR = TELEGRAM_MONITOR_HOME_DIR / "sessions"
TELEGRAM_MONITOR_MEDIA_DIR = TELEGRAM_MONITOR_HOME_DIR / "media"
TELEGRAM_MONITOR_CARD_AVATAR_DIR = TELEGRAM_MONITOR_HOME_DIR / "card_avatars"
TELEGRAM_MONITOR_CHAT_RECORD_DIR = TELEGRAM_MONITOR_HOME_DIR / "chat_records"
TELEGRAM_MONITOR_DATA_PATH = TELEGRAM_MONITOR_HOME_DIR / "telegram_monitor_data.json"
TELEGRAM_MONITOR_STORAGE_KEY_PATH = TELEGRAM_MONITOR_HOME_DIR / "telegram_monitor_storage.key"
TELEGRAM_MONITOR_LOG_PATH = TELEGRAM_MONITOR_HOME_DIR / "telegram_monitor_logs.jsonl"
TELEGRAM_MONITOR_CHAT_RECORD_SETTINGS_PATH = TELEGRAM_MONITOR_HOME_DIR / "chat_record_settings.json"


def ensure_telegram_monitor_dirs() -> None:
    TELEGRAM_MONITOR_HOME_DIR.mkdir(parents=True, exist_ok=True)
    TELEGRAM_MONITOR_SESSION_DIR.mkdir(parents=True, exist_ok=True)
    TELEGRAM_MONITOR_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    TELEGRAM_MONITOR_CARD_AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    TELEGRAM_MONITOR_CHAT_RECORD_DIR.mkdir(parents=True, exist_ok=True)


def _telegram_monitor_safe_path_id(raw_value: str) -> str:
    return "".join(
        ch for ch in str(raw_value or "").strip().lower()
        if ch.isalnum() or ch in {"_", "-"}
    )


def build_telegram_monitor_session_path(telegram_account_id: str) -> str:
    ensure_telegram_monitor_dirs()
    safe_id = _telegram_monitor_safe_path_id(telegram_account_id)
    return str(TELEGRAM_MONITOR_SESSION_DIR / f"{safe_id or 'telegram_account'}.session")


def list_telegram_monitor_session_files(telegram_account_id: str) -> list[Path]:
    session_path = Path(build_telegram_monitor_session_path(telegram_account_id)).resolve()
    session_dir = TELEGRAM_MONITOR_SESSION_DIR.resolve()
    if session_dir not in session_path.parents:
        raise RuntimeError("telegram_session_path_invalid")
    return [
        session_path,
        Path(f"{session_path}-journal"),
        Path(f"{session_path}-wal"),
        Path(f"{session_path}-shm"),
    ]


def build_telegram_monitor_media_dir(telegram_monitor_task_id: str) -> Path:
    ensure_telegram_monitor_dirs()
    safe_id = _telegram_monitor_safe_path_id(telegram_monitor_task_id)
    telegram_media_dir = TELEGRAM_MONITOR_MEDIA_DIR / (safe_id or "telegram_task")
    telegram_media_dir.mkdir(parents=True, exist_ok=True)
    return telegram_media_dir


def build_telegram_monitor_card_avatar_path(telegram_card_id: str, extension: str = "jpg") -> Path:
    ensure_telegram_monitor_dirs()
    safe_id = _telegram_monitor_safe_path_id(telegram_card_id)
    safe_ext = "".join(ch for ch in str(extension or "jpg").strip().lower().lstrip(".") if ch.isalnum())
    return TELEGRAM_MONITOR_CARD_AVATAR_DIR / f"{safe_id or 'telegram_card'}.{safe_ext or 'jpg'}"


def list_telegram_monitor_card_avatar_files(telegram_card_id: str) -> list[Path]:
    ensure_telegram_monitor_dirs()
    safe_id = _telegram_monitor_safe_path_id(telegram_card_id)
    if not safe_id:
        return []
    return [path for path in TELEGRAM_MONITOR_CARD_AVATAR_DIR.glob(f"{safe_id}.*") if path.is_file()]
