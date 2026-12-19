"""Filesystem paths for the X monitor."""

from __future__ import annotations

from pathlib import Path


TWITTER_MONITOR_HOME_DIR = Path.home() / ".trading_bot" / "twitter_monitor"
TWITTER_MONITOR_CARD_AVATAR_DIR = TWITTER_MONITOR_HOME_DIR / "card_avatars"
TWITTER_MONITOR_CHAT_RECORD_DIR = TWITTER_MONITOR_HOME_DIR / "chat_records"
TWITTER_MONITOR_MEDIA_DIR = TWITTER_MONITOR_HOME_DIR / "media"
TWITTER_MONITOR_DATA_PATH = TWITTER_MONITOR_HOME_DIR / "twitter_monitor_data.json"
TWITTER_MONITOR_STORAGE_KEY_PATH = TWITTER_MONITOR_HOME_DIR / "twitter_monitor_storage.key"
TWITTER_MONITOR_LOG_PATH = TWITTER_MONITOR_HOME_DIR / "twitter_monitor_logs.jsonl"
TWITTER_MONITOR_CHAT_RECORD_SETTINGS_PATH = TWITTER_MONITOR_HOME_DIR / "chat_record_settings.json"
TWITTER_MONITOR_TASK_FORM_LAYOUT_PATH = TWITTER_MONITOR_HOME_DIR / "task_form_layout.json"
TWITTER_MONITOR_GLOBAL_KEYWORDS_PATH = TWITTER_MONITOR_HOME_DIR / "global_keywords.json"
TWITTER_MONITOR_STREAM_COOLDOWN_PATH = TWITTER_MONITOR_HOME_DIR / "stream_cooldowns.json"


def ensure_twitter_monitor_dirs() -> None:
    TWITTER_MONITOR_HOME_DIR.mkdir(parents=True, exist_ok=True)
    TWITTER_MONITOR_CARD_AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    TWITTER_MONITOR_CHAT_RECORD_DIR.mkdir(parents=True, exist_ok=True)
    TWITTER_MONITOR_MEDIA_DIR.mkdir(parents=True, exist_ok=True)


def _twitter_monitor_safe_path_id(raw_value: object) -> str:
    return "".join(
        ch for ch in str(raw_value or "").strip().lower()
        if ch.isalnum() or ch in {"_", "-"}
    )


def build_twitter_monitor_media_dir(twitter_monitor_task_id: str) -> Path:
    ensure_twitter_monitor_dirs()
    safe_id = _twitter_monitor_safe_path_id(twitter_monitor_task_id)
    media_dir = TWITTER_MONITOR_MEDIA_DIR / (safe_id or "twitter_task")
    media_dir.mkdir(parents=True, exist_ok=True)
    return media_dir


def build_twitter_monitor_card_avatar_path(twitter_card_id: str, extension: str = "jpg") -> Path:
    ensure_twitter_monitor_dirs()
    safe_id = _twitter_monitor_safe_path_id(twitter_card_id)
    safe_ext = "".join(ch for ch in str(extension or "jpg").strip().lower().lstrip(".") if ch.isalnum())
    return TWITTER_MONITOR_CARD_AVATAR_DIR / f"{safe_id or 'twitter_card'}.{safe_ext or 'jpg'}"


def list_twitter_monitor_card_avatar_files(twitter_card_id: str) -> list[Path]:
    ensure_twitter_monitor_dirs()
    safe_id = _twitter_monitor_safe_path_id(twitter_card_id)
    if not safe_id:
        return []
    return [path for path in TWITTER_MONITOR_CARD_AVATAR_DIR.glob(f"{safe_id}.*") if path.is_file()]
