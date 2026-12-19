"""Filesystem paths for the Discord monitor service."""

from __future__ import annotations

from pathlib import Path


DISCORD_MONITOR_HOME_DIR = Path.home() / ".trading_bot" / "discord_monitor"
DISCORD_MONITOR_MEDIA_DIR = DISCORD_MONITOR_HOME_DIR / "media"
DISCORD_MONITOR_CARD_AVATAR_DIR = DISCORD_MONITOR_HOME_DIR / "card_avatars"
DISCORD_MONITOR_CHAT_RECORD_DIR = DISCORD_MONITOR_HOME_DIR / "chat_records"
DISCORD_MONITOR_DATA_PATH = DISCORD_MONITOR_HOME_DIR / "discord_monitor_data.json"
DISCORD_MONITOR_STORAGE_KEY_PATH = DISCORD_MONITOR_HOME_DIR / "discord_monitor_storage.key"
DISCORD_MONITOR_LOG_PATH = DISCORD_MONITOR_HOME_DIR / "discord_monitor_logs.jsonl"
DISCORD_MONITOR_CHAT_RECORD_SETTINGS_PATH = DISCORD_MONITOR_HOME_DIR / "chat_record_settings.json"


def ensure_discord_monitor_dirs() -> None:
    DISCORD_MONITOR_HOME_DIR.mkdir(parents=True, exist_ok=True)
    DISCORD_MONITOR_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    DISCORD_MONITOR_CARD_AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    DISCORD_MONITOR_CHAT_RECORD_DIR.mkdir(parents=True, exist_ok=True)


def _discord_monitor_safe_path_id(raw_value: object) -> str:
    return "".join(
        character
        for character in str(raw_value or "").strip().lower()
        if character.isalnum() or character in {"_", "-"}
    )


def build_discord_monitor_media_dir(discord_monitor_task_id: str) -> Path:
    ensure_discord_monitor_dirs()
    safe_id = _discord_monitor_safe_path_id(discord_monitor_task_id)
    media_dir = DISCORD_MONITOR_MEDIA_DIR / (safe_id or "discord_task")
    media_dir.mkdir(parents=True, exist_ok=True)
    return media_dir


def build_discord_monitor_card_avatar_path(discord_card_id: str, extension: str = "jpg") -> Path:
    ensure_discord_monitor_dirs()
    safe_id = _discord_monitor_safe_path_id(discord_card_id)
    safe_extension = "".join(
        character
        for character in str(extension or "jpg").strip().lower().lstrip(".")
        if character.isalnum()
    )
    return DISCORD_MONITOR_CARD_AVATAR_DIR / f"{safe_id or 'discord_card'}.{safe_extension or 'jpg'}"


def list_discord_monitor_card_avatar_files(discord_card_id: str) -> list[Path]:
    ensure_discord_monitor_dirs()
    safe_id = _discord_monitor_safe_path_id(discord_card_id)
    if not safe_id:
        return []
    return [
        path
        for path in DISCORD_MONITOR_CARD_AVATAR_DIR.glob(f"{safe_id}.*")
        if path.is_file()
    ]
