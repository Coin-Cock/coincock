"""Independent Telegram monitor service runtime."""

from __future__ import annotations
from main_modules.monitor_archive_store import MonitorArchive, delete_unused_attachments
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_app.monitor_credentials import MonitorCredentialError


import asyncio
from datetime import datetime, timezone
import json
import mimetypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from typing import Any, Dict, List, Optional

from telethon import TelegramClient, errors, functions, types

from telegram_monitor.telegram_monitor_paths import (
    TELEGRAM_MONITOR_CHAT_RECORD_DIR,
    TELEGRAM_MONITOR_CHAT_RECORD_SETTINGS_PATH,
    TELEGRAM_MONITOR_MEDIA_DIR,
    build_telegram_monitor_card_avatar_path,
    build_telegram_monitor_media_dir,
    build_telegram_monitor_session_path,
    list_telegram_monitor_card_avatar_files,
    list_telegram_monitor_session_files,
)
from telegram_monitor.telegram_monitor_runner import (
    TelegramMonitorAccountRunner,
    build_telegram_monitor_proxy,
)
from telegram_monitor.telegram_monitor_log import (
    TELEGRAM_MONITOR_LOG_MARKER_BOOT_START,
    write_telegram_monitor_log_marker,
    telegram_monitor_log,
    telegram_monitor_log_manager,
)
from telegram_monitor.telegram_monitor_store import (
    telegram_monitor_store,
    telegram_monitor_utc_now_iso,
)
from telegram_monitor.telegram_monitor_bridge import dispatch_telegram_monitor_event
from telegram_monitor.telegram_monitor_id import normalize_telegram_monitor_id


TELEGRAM_MONITOR_SENDER_MATCH_MODES = {"any", "sender", "anonymous", "channel_broadcast"}
TELEGRAM_MONITOR_LOG_TAG_API = "TG-API"
TELEGRAM_MONITOR_LOG_TAG_CARD = "TG-CARD"
TELEGRAM_MONITOR_LOG_TAG_TASK = "TG-TASK"
TELEGRAM_MONITOR_LOG_TAG_TASK_GROUP = "TG-TASK-GROUP"
TELEGRAM_MONITOR_LOG_TAG_CHAT = "TG-CHAT"
TELEGRAM_MONITOR_LOG_TAG_SYS = "TG-SYS"
TELEGRAM_MONITOR_AVATAR_UPLOAD_LIMIT_BYTES = 2 * 1024 * 1024
TELEGRAM_MONITOR_AVATAR_MIME_EXTENSIONS = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}
TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS = 10000
TELEGRAM_MONITOR_IMAGE_MIME_PREFIX = "image/"
TELEGRAM_MONITOR_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp", "bmp", "avif"}


def _telegram_monitor_model_dict(model_value: Any) -> Dict[str, Any]:
    if model_value is None:
        return {}
    if hasattr(model_value, "model_dump"):
        return model_value.model_dump(exclude_unset=True, by_alias=False)
    if hasattr(model_value, "dict"):
        return model_value.dict(exclude_unset=True, by_alias=False)
    return dict(model_value or {})


def _telegram_event_utc_now_compact() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")


def _telegram_monitor_safe_event_text(raw_text: Any) -> str:
    return str(raw_text or "").replace("\r", " ").replace("\n", " ").strip()


def _telegram_monitor_resolve_media_file(raw_path: Any) -> Optional[Path]:
    raw_text = str(raw_path or "").strip()
    if not raw_text:
        return None
    try:
        media_root = TELEGRAM_MONITOR_MEDIA_DIR.resolve()
        media_path = Path(raw_text).expanduser().resolve()
    except Exception:
        return None
    if media_root != media_path and media_root not in media_path.parents:
        return None
    if not media_path.exists() or not media_path.is_file():
        return None
    return media_path


def _telegram_monitor_media_mime_type(media_path: Path) -> str:
    mime_type, _ = mimetypes.guess_type(str(media_path))
    return str(mime_type or "application/octet-stream")


def _telegram_monitor_media_metadata(raw_path: Any) -> Dict[str, Any]:
    media_path = _telegram_monitor_resolve_media_file(raw_path)
    if media_path is None:
        return {
            "telegram_file_available": False,
            "telegram_file_name": "",
            "telegram_file_size": 0,
            "telegram_file_mime_type": "",
            "telegram_file_is_image": False,
        }
    mime_type = _telegram_monitor_media_mime_type(media_path)
    extension = media_path.suffix.lower().lstrip(".")
    return {
        "telegram_file_available": True,
        "telegram_file_name": media_path.name,
        "telegram_file_size": media_path.stat().st_size,
        "telegram_file_mime_type": mime_type,
        "telegram_file_is_image": mime_type.startswith(TELEGRAM_MONITOR_IMAGE_MIME_PREFIX)
        or extension in TELEGRAM_MONITOR_IMAGE_EXTENSIONS,
    }


def _telegram_monitor_record_media_path(record: Dict[str, Any]) -> Optional[Path]:
    if not isinstance(record, dict):
        return None
    return _telegram_monitor_resolve_media_file(record.get("telegram_media_path"))


def _telegram_monitor_file_tree_size(root_path: Path) -> int:
    if not root_path.exists():
        return 0
    total_size = 0
    for path in root_path.rglob("*"):
        try:
            if path.is_file():
                total_size += path.stat().st_size
        except OSError:
            continue
    return total_size


def _telegram_monitor_open_file_folder(file_path: Path) -> None:
    if os.name == "nt":
        subprocess.Popen(["explorer.exe", f"/select,{str(file_path)}"])
        return
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(file_path)])
        return
    opener = "gio" if shutil.which("gio") else "xdg-open"
    command = [opener, "open", str(file_path.parent)] if opener == "gio" else [opener, str(file_path.parent)]
    subprocess.Popen(command)


def _telegram_monitor_display_name(entity: Any, fallback: Any = "") -> str:
    fallback_text = str(fallback or "").strip()
    if isinstance(entity, types.User):
        name_parts = [
            str(getattr(entity, "first_name", "") or "").strip(),
            str(getattr(entity, "last_name", "") or "").strip(),
        ]
        full_name = " ".join(part for part in name_parts if part).strip()
        return (
            full_name
            or str(getattr(entity, "username", "") or "").strip()
            or str(getattr(entity, "phone", "") or "").strip()
            or fallback_text
            or str(getattr(entity, "id", "") or "").strip()
        )
    return (
        str(getattr(entity, "title", "") or "").strip()
        or str(getattr(entity, "username", "") or "").strip()
        or fallback_text
        or str(getattr(entity, "id", "") or "").strip()
    )


def _telegram_monitor_user_snapshot(user: Any, *, fallback_name: Any = "") -> Dict[str, Any]:
    user_id = getattr(user, "id", None)
    return {
        "name": _telegram_monitor_display_name(user, fallback_name),
        "user_id": user_id,
        "telegram_peer_id": user_id,
        "username": str(getattr(user, "username", "") or "").strip(),
        "phone": str(getattr(user, "phone", "") or "").strip(),
        "bot": bool(getattr(user, "bot", False)),
        "deleted": bool(getattr(user, "deleted", False)),
    }


def _telegram_monitor_card_display_name(card: Any, fallback: Any = "") -> str:
    if not isinstance(card, dict):
        return str(fallback or "").strip()
    return (
        str(card.get("telegram_card_nickname") or "").strip()
        or str(card.get("telegram_object_name") or "").strip()
        or str(card.get("telegram_official_id") or "").strip()
        or str(fallback or "").strip()
    )


def _telegram_monitor_chat_record_max_records(raw_value: Any) -> int:
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        value = TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS
    return max(0, value)


def _telegram_monitor_task_display_label(task: Dict[str, Any], task_id: str = "") -> str:
    normalized_task_id = str(task_id or task.get("telegram_monitor_task_id") or "").strip()
    return str(task.get("telegram_task_alias") or normalized_task_id).strip()


def _telegram_monitor_chat_record_object_key(record: Dict[str, Any]) -> str:
    sender_card_id = str(record.get("telegram_sender_card_id") or "").strip()
    target_card_id = str(record.get("telegram_target_card_id") or "").strip()
    sender_match_mode = str(record.get("telegram_sender_match_mode") or "").strip()
    sender_id = str(record.get("telegram_sender_id") or "").strip()
    chat_id = str(record.get("telegram_chat_id") or "").strip()
    if sender_card_id:
        return f"card:{sender_card_id}"
    if sender_match_mode in {"anonymous", "channel_broadcast"} and target_card_id:
        return f"card:{target_card_id}"
    if sender_id:
        return f"sender:{sender_id}"
    if target_card_id:
        return f"card:{target_card_id}"
    if chat_id:
        return f"chat:{chat_id}"
    return ""


def _telegram_monitor_log_text(raw_value: Any, fallback: str = "--") -> str:
    text = str(raw_value if raw_value is not None else "").replace("\r", " ").replace("\n", " ").strip()
    return text or fallback


def _telegram_monitor_log_list(raw_values: Any, fallback: str = "--") -> str:
    if not isinstance(raw_values, list):
        return fallback
    values = [_telegram_monitor_log_text(item, "") for item in raw_values]
    values = [item for item in values if item]
    return log_message("telegram_monitor_telegram_monitor_service.list_separator").join(values) if values else fallback


def _telegram_monitor_trigger_keyword_list(raw_values: Any, fallback: str = "--") -> str:
    if not isinstance(raw_values, list):
        return fallback
    values = [_telegram_monitor_log_text(item, "") for item in raw_values]
    values = [item for item in values if item]
    return " , ".join(values) if values else fallback


def _telegram_monitor_log_bool(raw_value: Any, true_text: str | None = None, false_text: str | None = None) -> str:
    if raw_value:
        return log_message("telegram_monitor_telegram_monitor_service.enabled") if true_text is None else true_text
    return log_message("telegram_monitor_telegram_monitor_service.disabled") if false_text is None else false_text


def _telegram_monitor_log_change(label: str, before: Any, after: Any) -> str:
    return f"{label}: {_telegram_monitor_log_text(before)} -> {_telegram_monitor_log_text(after)}"


def _telegram_monitor_log_join(parts: List[str]) -> str:
    return " | ".join(part for part in parts if str(part or "").strip())


def _telegram_monitor_task_tag(task_id: Any) -> str:
    normalized_id = normalize_telegram_monitor_id(task_id)
    return f"{TELEGRAM_MONITOR_LOG_TAG_TASK}-{normalized_id}" if normalized_id else TELEGRAM_MONITOR_LOG_TAG_TASK


def _telegram_monitor_task_status_text(task: Dict[str, Any]) -> str:
    return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_status_text_001') if bool(task.get("enabled", True)) else fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_status_text_002')


def _telegram_monitor_card_type_text(card_type: Any) -> str:
    normalized_type = str(card_type or "").strip().lower()
    if normalized_type == "group":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_type_text_001')
    if normalized_type == "channel":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_type_text_002')
    return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_type_text_003')


def _telegram_monitor_target_kind_text(kind: Any) -> str:
    normalized_kind = str(kind or "").strip().lower()
    if normalized_kind == "group":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_type_text_001')
    if normalized_kind == "channel":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_type_text_002')
    return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_target_kind_text_001')


def _telegram_monitor_sender_mode_text(mode: Any) -> str:
    normalized_mode = str(mode or "").strip().lower()
    if normalized_mode == "sender":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_sender_mode_text_001')
    if normalized_mode == "anonymous":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_sender_mode_text_002')
    if normalized_mode == "channel_broadcast":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_sender_mode_text_003')
    return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_sender_mode_text_004')


def _telegram_monitor_keyword_text(task: Dict[str, Any]) -> str:
    mode = str(task.get("telegram_keyword_mode") or "off").strip().lower()
    if mode == "on":
        return (
            fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_keyword_text_001', {'p0': str(_telegram_monitor_log_list(task.get('telegram_negative_keywords'))), 'p1': str(_telegram_monitor_log_list(task.get('telegram_keywords')))})
        )
    return fi18n('ui.backend.text.module_subscription_data_update_settings_002')


def _telegram_monitor_account_display_name(account: Any, fallback: Any = "") -> str:
    if not isinstance(account, dict):
        return _telegram_monitor_log_text(fallback)
    account_id = str(account.get("telegram_account_id") or fallback or "").strip()
    label = (
        str(account.get("label") or "").strip()
        or str(account.get("authorized_display_name") or "").strip()
        or str(account.get("authorized_username") or "").strip()
        or str(account.get("phone") or "").strip()
        or account_id
    )
    return f"{label} ({account_id})" if account_id and label != account_id else _telegram_monitor_log_text(label or account_id)


def _telegram_monitor_account_label_by_id(account_id: Any) -> str:
    normalized_id = normalize_telegram_monitor_id(account_id)
    account = telegram_monitor_store.get_telegram_account_public_snapshot(normalized_id) if normalized_id else None
    return _telegram_monitor_account_display_name(account, normalized_id)


def _telegram_monitor_proxy_text(proxy: Any) -> str:
    if not isinstance(proxy, dict) or not bool(proxy.get("enabled")):
        return fi18n('ui.backend.text.module_subscription_data_update_settings_002')
    proxy_type = _telegram_monitor_log_text(proxy.get("type"), "socks5")
    host = _telegram_monitor_log_text(proxy.get("host"))
    port = _telegram_monitor_log_text(proxy.get("port"))
    return f"{proxy_type} {host}:{port}"


def _telegram_monitor_account_summary(account: Dict[str, Any]) -> str:
    parts = [
        fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_summary_001', {'p0': str(_telegram_monitor_account_display_name(account))}),
    ]
    if str(account.get("phone") or "").strip():
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_summary_002', {'p0': str(_telegram_monitor_log_text(account.get('phone')))}))
    if account.get("enabled") is False:
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_summary_003'))
    if bool(account.get("authorized")):
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_summary_004'))
    if isinstance(account.get("proxy"), dict) and bool(account.get("proxy", {}).get("enabled")):
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_summary_005', {'p0': str(_telegram_monitor_proxy_text(account.get('proxy')))}))
    return _telegram_monitor_log_join(parts)


def _telegram_monitor_account_changes(before: Dict[str, Any], after: Dict[str, Any]) -> List[str]:
    changes: List[str] = []
    fields = [
        ("label", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_changes_001'), lambda item: _telegram_monitor_log_text(item.get("label"))),
        ("phone", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_changes_002'), lambda item: _telegram_monitor_log_text(item.get("phone"))),
        ("api_id", "api_id", lambda item: _telegram_monitor_log_text(item.get("api_id"))),
        ("api_hash_masked", "api_hash", lambda item: _telegram_monitor_log_text(item.get("api_hash_masked"))),
        ("enabled", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_changes_003'), lambda item: _telegram_monitor_log_bool(item.get("enabled"))),
        ("authorized", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_changes_004'), lambda item: _telegram_monitor_log_bool(item.get("authorized"), fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_changes_005'), fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_changes_006'))),
        ("proxy", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_changes_007'), lambda item: _telegram_monitor_proxy_text(item.get("proxy"))),
    ]
    for key, label, formatter in fields:
        if before.get(key) != after.get(key):
            changes.append(_telegram_monitor_log_change(label, formatter(before), formatter(after)))
    return changes


def _telegram_monitor_card_kind_and_name(card: Any, fallback: Any = "") -> str:
    if not isinstance(card, dict):
        return _telegram_monitor_log_text(fallback)
    kind = _telegram_monitor_card_type_text(card.get("telegram_card_type"))
    name = _telegram_monitor_card_display_name(card, fallback)
    card_id = str(card.get("telegram_card_id") or "").strip()
    return f"{kind} {name} ({card_id})" if card_id else f"{kind} {name}"


def _telegram_monitor_card_by_id(card_id: Any) -> Optional[Dict[str, Any]]:
    normalized_id = str(card_id or "").strip()
    if not normalized_id:
        return None
    return telegram_monitor_store.get_telegram_monitor_card(normalized_id)


def _telegram_monitor_card_label_by_id(card_id: Any) -> str:
    normalized_id = str(card_id or "").strip()
    card = _telegram_monitor_card_by_id(normalized_id)
    return _telegram_monitor_card_kind_and_name(card, normalized_id)


def _telegram_monitor_card_summary(card: Dict[str, Any]) -> str:
    parts = [
        fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_summary_001', {'p0': str(_telegram_monitor_card_kind_and_name(card))}),
        fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_summary_001', {'p0': str(_telegram_monitor_account_label_by_id(card.get('telegram_account_id')))}),
    ]
    if bool(card.get("telegram_is_bot")):
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_summary_002'))
    topic_count = len(card.get("telegram_topics") or [])
    if topic_count > 0:
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_summary_003', {'p0': str(topic_count)}))
    return _telegram_monitor_log_join(parts)


def _telegram_monitor_card_changes(before: Dict[str, Any], after: Dict[str, Any]) -> List[str]:
    changes: List[str] = []
    fields = [
        ("telegram_card_nickname", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_account_changes_001'), lambda item: _telegram_monitor_log_text(item.get("telegram_card_nickname"))),
        ("telegram_object_name", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_changes_001'), lambda item: _telegram_monitor_log_text(item.get("telegram_object_name"))),
        ("telegram_account_id", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_changes_002'), lambda item: _telegram_monitor_account_label_by_id(item.get("telegram_account_id"))),
        ("telegram_is_bot", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_changes_003'), lambda item: _telegram_monitor_log_bool(item.get("telegram_is_bot"), fi18n('ui.backend.text.cfswing_auto_order_history_cleanup_settings_update_settings_001'), fi18n('ui.backend.text.cfswing_auto_order_history_cleanup_settings_update_settings_002'))),
        ("telegram_topics", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_changes_004'), lambda item: str(len(item.get("telegram_topics") or []))),
        ("telegram_avatar_available", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_changes_005'), lambda item: _telegram_monitor_log_bool(item.get("telegram_avatar_available"), fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_changes_006'), fi18n('ui.backend.text.module_api_accounts_layout_rows_log_text_003'))),
    ]
    for key, label, formatter in fields:
        if before.get(key) != after.get(key):
            changes.append(_telegram_monitor_log_change(label, formatter(before), formatter(after)))
    return changes


def _telegram_monitor_group_title(group: Any, fallback: Any = "") -> str:
    if not isinstance(group, dict):
        return _telegram_monitor_log_text(fallback)
    return _telegram_monitor_log_text(
        group.get("telegram_task_group_title") or group.get("title"),
        str(group.get("telegram_task_group_id") or fallback or "--"),
    )


def _telegram_monitor_group_label_by_id(group_id: Any) -> str:
    normalized_id = str(group_id or "").strip()
    for group in telegram_monitor_store.list_telegram_monitor_task_groups():
        if str(group.get("telegram_task_group_id") or "").strip() == normalized_id:
            return _telegram_monitor_group_title(group, normalized_id)
    return _telegram_monitor_log_text(normalized_id)


def _telegram_monitor_task_monitor_object_text(task: Dict[str, Any]) -> str:
    mode = str(task.get("telegram_sender_match_mode") or "").strip().lower()
    if mode == "sender" and task.get("telegram_sender_card_id"):
        return _telegram_monitor_card_label_by_id(task.get("telegram_sender_card_id"))
    if mode == "anonymous":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_sender_mode_text_002')
    if mode == "channel_broadcast":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_sender_mode_text_003')
    return _telegram_monitor_card_label_by_id(task.get("telegram_target_card_id"))


def _telegram_monitor_task_target_text(task: Dict[str, Any]) -> str:
    kind_text = _telegram_monitor_target_kind_text(task.get("telegram_target_kind"))
    target_text = _telegram_monitor_card_label_by_id(task.get("telegram_target_card_id"))
    return f"{kind_text} / {target_text}"


def _telegram_monitor_topic_name_map(task: Dict[str, Any]) -> Dict[int, str]:
    card = _telegram_monitor_card_by_id(task.get("telegram_target_card_id"))
    topics = card.get("telegram_topics") if isinstance(card, dict) else []
    result: Dict[int, str] = {}
    for topic in topics or []:
        if not isinstance(topic, dict):
            continue
        try:
            topic_id = int(topic.get("topic_id"))
        except (TypeError, ValueError):
            continue
        result[topic_id] = _telegram_monitor_log_text(topic.get("name"), str(topic_id))
    return result


def _telegram_monitor_int_or_none(value: Any) -> Optional[int]:
    if value in [None, ""]:
        return None
    try:
        normalized_value = int(value)
    except (TypeError, ValueError):
        return None
    return normalized_value if normalized_value > 0 else None


def _telegram_monitor_task_has_initial_topic(task: Dict[str, Any]) -> bool:
    return 1 in _telegram_monitor_topic_name_map(task)


def _telegram_monitor_message_topic_id(task: Dict[str, Any], message: Any, is_private: bool) -> Optional[int]:
    if is_private or message is None:
        return None
    reply_to = getattr(message, "reply_to", None)
    reply_to_top_id = _telegram_monitor_int_or_none(getattr(reply_to, "reply_to_top_id", None)) if reply_to else None
    if reply_to_top_id is not None:
        return reply_to_top_id
    reply_to_msg_id = _telegram_monitor_int_or_none(getattr(reply_to, "reply_to_msg_id", None)) if reply_to else None
    if reply_to_msg_id is not None:
        return reply_to_msg_id
    if _telegram_monitor_task_has_initial_topic(task):
        return 1
    return None


def _telegram_monitor_task_topics_text(task: Dict[str, Any]) -> str:
    if str(task.get("telegram_target_kind") or "").strip().lower() != "group":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_topics_text_001')
    if str(task.get("telegram_topic_match_mode") or "all").strip().lower() == "all":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_topics_text_002')
    topic_names = _telegram_monitor_topic_name_map(task)
    values = []
    for topic_id in task.get("telegram_topic_ids") or []:
        try:
            normalized_id = int(topic_id)
        except (TypeError, ValueError):
            continue
        topic_name = topic_names.get(normalized_id) or str(normalized_id)
        values.append(f"{topic_name}({normalized_id})")
    return fi18n('ui.backend.text.plan_both_cpm_before_update_plan_params_005').join(values) if values else fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_topics_text_003')


def _telegram_monitor_task_sender_text(task: Dict[str, Any]) -> str:
    mode = str(task.get("telegram_sender_match_mode") or "any").strip().lower()
    if mode == "sender":
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_sender_text_001', {'p0': str(_telegram_monitor_card_label_by_id(task.get('telegram_sender_card_id')))})
    return _telegram_monitor_sender_mode_text(mode)


def _telegram_monitor_task_summary(task: Dict[str, Any]) -> str:
    monitor_object_text = _telegram_monitor_task_monitor_object_text(task)
    target_text = _telegram_monitor_task_target_text(task)
    parts = [
        fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_summary_001', {'p0': str(monitor_object_text)}),
        fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_summary_002', {'p0': str(_telegram_monitor_target_kind_text(task.get('telegram_target_kind')))}),
    ]
    if target_text != monitor_object_text and not target_text.endswith(f"/ {monitor_object_text}"):
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_summary_003', {'p0': str(target_text)}))
    if str(task.get("telegram_target_kind") or "").strip().lower() == "group":
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_summary_004', {'p0': str(_telegram_monitor_task_topics_text(task))}))
    if bool(task.get("telegram_enable_message_record")):
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_summary_005'))
    if not bool(task.get("telegram_enable_media")):
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_summary_006'))
    keyword_text = _telegram_monitor_keyword_text(task)
    if keyword_text != fi18n('ui.backend.text.module_subscription_data_update_settings_002'):
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_summary_007', {'p0': str(keyword_text)}))
    try:
        cooldown_seconds = float(task.get("telegram_trigger_cool_down_seconds") or 0)
    except (TypeError, ValueError):
        cooldown_seconds = 0
    if cooldown_seconds > 0:
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_summary_008', {'p0': str(_telegram_monitor_log_text(task.get('telegram_trigger_cool_down_seconds')))}))
    return _telegram_monitor_log_join(parts)


def _telegram_monitor_task_changes(before: Dict[str, Any], after: Dict[str, Any]) -> List[str]:
    changes: List[str] = []
    fields = [
        ("description", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_001'), lambda item: _telegram_monitor_log_text(item.get("description"))),
        ("telegram_task_alias", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_002'), lambda item: _telegram_monitor_log_text(item.get("telegram_task_alias"))),
        ("enabled", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_003'), _telegram_monitor_task_status_text),
        ("telegram_task_group_id", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_004'), lambda item: _telegram_monitor_group_label_by_id(item.get("telegram_task_group_id"))),
        ("telegram_account_id", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_card_changes_002'), lambda item: _telegram_monitor_account_label_by_id(item.get("telegram_account_id"))),
        ("telegram_target_kind", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_005'), lambda item: _telegram_monitor_target_kind_text(item.get("telegram_target_kind"))),
        ("telegram_target_card_id", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_006'), _telegram_monitor_task_target_text),
        ("telegram_sender_match_mode", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_007'), lambda item: _telegram_monitor_sender_mode_text(item.get("telegram_sender_match_mode"))),
        ("telegram_sender_card_id", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_008'), lambda item: _telegram_monitor_card_label_by_id(item.get("telegram_sender_card_id"))),
        ("telegram_topic_match_mode", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_009'), _telegram_monitor_task_topics_text),
        ("telegram_topic_ids", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_010'), _telegram_monitor_task_topics_text),
        ("telegram_enable_message_record", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_011'), lambda item: _telegram_monitor_log_bool(item.get("telegram_enable_message_record"))),
        ("telegram_enable_media", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_012'), lambda item: _telegram_monitor_log_bool(item.get("telegram_enable_media"))),
        ("telegram_keyword_mode", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_013'), _telegram_monitor_keyword_text),
        ("telegram_keywords", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_014'), lambda item: _telegram_monitor_log_list(item.get("telegram_keywords"))),
        ("telegram_negative_keywords", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_015'), lambda item: _telegram_monitor_log_list(item.get("telegram_negative_keywords"))),
        ("telegram_trigger_cool_down_seconds", fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_016'), lambda item: fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_changes_017', {'p0': str(_telegram_monitor_log_text(item.get('telegram_trigger_cool_down_seconds')))})),
    ]
    for key, label, formatter in fields:
        if before.get(key) != after.get(key):
            changes.append(_telegram_monitor_log_change(label, formatter(before), formatter(after)))
    return changes


def _telegram_monitor_group_summary(group: Dict[str, Any]) -> str:
    parts = [
        fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_group_summary_001', {'p0': str(_telegram_monitor_group_title(group))}),
    ]
    task_count = len(group.get("telegram_task_group_task_ids") or [])
    if task_count > 0:
        parts.append(fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_group_summary_002', {'p0': str(task_count)}))
    return _telegram_monitor_log_join(parts)


def _telegram_monitor_group_order_text(groups: List[Dict[str, Any]]) -> str:
    return " / ".join(_telegram_monitor_group_title(group) for group in groups) or "--"


def _telegram_monitor_group_position_map(groups: List[Dict[str, Any]]) -> Dict[str, int]:
    return {
        str(group.get("telegram_task_group_id") or "").strip(): index + 1
        for index, group in enumerate(groups)
        if str(group.get("telegram_task_group_id") or "").strip()
    }


def _telegram_monitor_task_position_map(groups: List[Dict[str, Any]]) -> Dict[str, str]:
    positions: Dict[str, str] = {}
    for group in groups:
        group_title = _telegram_monitor_group_title(group)
        for index, task_id in enumerate(group.get("telegram_task_group_task_ids") or []):
            normalized_task_id = normalize_telegram_monitor_id(task_id)
            if normalized_task_id:
                positions[normalized_task_id] = f"{group_title} #{index + 1}"
    return positions


def _telegram_monitor_layout_logs(before_groups: List[Dict[str, Any]], after_groups: List[Dict[str, Any]]) -> List[str]:
    logs: List[str] = []
    before_ids = [str(group.get("telegram_task_group_id") or "").strip() for group in before_groups]
    after_ids = [str(group.get("telegram_task_group_id") or "").strip() for group in after_groups]
    if before_ids != after_ids:
        before_positions = _telegram_monitor_group_position_map(before_groups)
        after_positions = _telegram_monitor_group_position_map(after_groups)
        moved_parts = []
        for group_id in after_ids:
            if before_positions.get(group_id) != after_positions.get(group_id):
                moved_parts.append(
                    f"{_telegram_monitor_group_label_by_id(group_id)}: #{before_positions.get(group_id, '?')} -> #{after_positions.get(group_id, '?')}"
                )
        logs.append(
            _telegram_monitor_log_join([
                log_message('telegram_monitor_telegram_monitor_service.telegram_monitor_layout_logs_01'),
                '；'.join(moved_parts) if moved_parts else "",
            ])
        )

    before_task_positions = _telegram_monitor_task_position_map(before_groups)
    after_task_positions = _telegram_monitor_task_position_map(after_groups)
    for task_id in sorted(set(before_task_positions) | set(after_task_positions)):
        if before_task_positions.get(task_id) != after_task_positions.get(task_id):
            logs.append(
                log_message(
                    'telegram_monitor_telegram_monitor_service.telegram_monitor_layout_logs_02',
                    f"{task_id}",
                    f"{_telegram_monitor_log_text(before_task_positions.get(task_id))}",
                    f"{_telegram_monitor_log_text(after_task_positions.get(task_id))}",
                )
            )
    return logs


def _telegram_monitor_avatar_upload_file(avatar_bytes: bytes, content_type: Any) -> tuple[bytes, str, str]:
    avatar_mime = str(content_type or "").split(";", 1)[0].strip().lower()
    avatar_extension = TELEGRAM_MONITOR_AVATAR_MIME_EXTENSIONS.get(avatar_mime)
    if not avatar_extension:
        raise ValueError("telegram_monitor_avatar_mime_invalid")
    if not avatar_bytes or len(avatar_bytes) > TELEGRAM_MONITOR_AVATAR_UPLOAD_LIMIT_BYTES:
        raise ValueError("telegram_monitor_avatar_size_invalid")
    return avatar_bytes, avatar_mime, avatar_extension


def _telegram_monitor_dialog_snapshot(dialog: Any, card_type: str) -> Dict[str, Any]:
    entity = getattr(dialog, "entity", None)
    name = _telegram_monitor_display_name(entity, getattr(dialog, "name", ""))
    peer_id = getattr(dialog, "id", None)
    snapshot: Dict[str, Any] = {
        "name": name,
        "telegram_peer_id": peer_id,
        "card_type": card_type,
    }
    if card_type == "group":
        snapshot["chat_id"] = peer_id
        channel_id = getattr(entity, "id", None) if isinstance(entity, types.Channel) else None
        if channel_id is not None:
            snapshot["channel_id"] = channel_id
    elif card_type == "channel":
        snapshot["channel_id"] = getattr(entity, "id", None)
    else:
        snapshot.update(_telegram_monitor_user_snapshot(entity, fallback_name=name))
        snapshot["card_type"] = card_type
    return snapshot


def _telegram_monitor_match_keywords(
    *,
    telegram_text: str,
    telegram_keywords: List[str],
    telegram_negative_keywords: List[str],
    telegram_enable_keyword: bool,
) -> Dict[str, Any]:
    text_lower = str(telegram_text or "").lower()
    if not telegram_enable_keyword:
        return {
            "matched": True,
            "negative_keyword": "",
            "negative_keywords": [],
            "keyword": "",
            "keywords": [],
        }

    negative_matches = [
        keyword_text
        for keyword_text in telegram_negative_keywords
        if _telegram_monitor_keyword_expression_matches(telegram_text=text_lower, expression=keyword_text)
    ]
    if negative_matches:
        return {
            "matched": False,
            "negative_keyword": negative_matches[0],
            "negative_keywords": negative_matches,
            "keyword": "",
            "keywords": [],
        }

    whitelist_expressions = [
        str(telegram_keyword or "").strip()
        for telegram_keyword in telegram_keywords
        if str(telegram_keyword or "").strip()
    ]
    if not whitelist_expressions:
        return {
            "matched": True,
            "negative_keyword": "",
            "negative_keywords": [],
            "keyword": "",
            "keywords": [],
        }

    matched_keywords = [
        keyword_text
        for keyword_text in whitelist_expressions
        if _telegram_monitor_keyword_expression_matches(telegram_text=text_lower, expression=keyword_text)
    ]
    if matched_keywords:
        return {
            "matched": True,
            "negative_keyword": "",
            "negative_keywords": [],
            "keyword": matched_keywords[0],
            "keywords": matched_keywords,
        }
    return {
        "matched": False,
        "negative_keyword": "",
        "negative_keywords": [],
        "keyword": "",
        "keywords": [],
    }


def _telegram_monitor_keyword_expression_terms(expression: Any) -> List[str]:
    text = str(expression or "").strip()
    terms: List[str] = []
    current = ""
    index = 0
    while index < len(text):
        char = text[index]
        next_char = text[index + 1] if index + 1 < len(text) else ""
        if char == "\\" and next_char == "+":
            current += "+"
            index += 2
            continue
        if char == "+":
            term = current.strip()
            if term:
                terms.append(term)
            current = ""
            index += 1
            continue
        current += char
        index += 1
    tail = current.strip()
    if tail:
        terms.append(tail)
    return terms


def _telegram_monitor_keyword_expression_matches(*, telegram_text: str, expression: Any) -> bool:
    terms = _telegram_monitor_keyword_expression_terms(expression)
    if not terms:
        return False
    return all(term.lower() in telegram_text for term in terms)


def _telegram_monitor_trigger_keyword_summary(
    telegram_task: Dict[str, Any],
    telegram_event: Dict[str, Any],
) -> str:
    mode = str(telegram_task.get("telegram_keyword_mode") or "off").strip().lower()
    if mode == "on":
        matched_whitelist = telegram_event.get("telegram_matched_keywords")
        if matched_whitelist:
            return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_trigger_keyword_summary_001', {'p0': str(_telegram_monitor_trigger_keyword_list(matched_whitelist))})
        return fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_trigger_keyword_summary_002')
    return ""


def _telegram_monitor_trigger_log_message(
    telegram_task: Dict[str, Any],
    telegram_event: Dict[str, Any],
) -> str:
    media_metadata = _telegram_monitor_media_metadata(telegram_event.get("telegram_media_path"))
    if media_metadata.get("telegram_file_available"):
        file_label = log_message('telegram_monitor_telegram_monitor_service.telegram_monitor_trigger_log_message_04') if media_metadata.get("telegram_file_is_image") else log_message('telegram_monitor_telegram_monitor_service.telegram_monitor_trigger_log_message_03')
        trigger_text = (
            log_message(
                'telegram_monitor_telegram_monitor_service.telegram_monitor_trigger_log_message_02',
                f"{file_label}",
                f"{_telegram_monitor_log_text(media_metadata.get('telegram_file_name'))}",
            )
        )
    else:
        trigger_text = log_message(
            'telegram_monitor_telegram_monitor_service.telegram_monitor_trigger_log_message_01',
            f"{_telegram_monitor_log_text(telegram_event.get('telegram_text'))}",
        )
    parts = [
        trigger_text,
    ]
    keyword_summary = _telegram_monitor_trigger_keyword_summary(telegram_task, telegram_event)
    if keyword_summary:
        parts.append(keyword_summary)
    return _telegram_monitor_log_join(parts)


class TelegramMonitorService:
    def __init__(self) -> None:
        self.telegram_runners: Dict[str, TelegramMonitorAccountRunner] = {}
        self.telegram_auth_clients: Dict[str, Dict[str, Any]] = {}
        self.telegram_runtime_running = False
        self.telegram_last_trigger_monotonic: Dict[str, float] = {}
        self.telegram_service_lock = asyncio.Lock()
        self.telegram_capture_locks: Dict[str, asyncio.Lock] = {}
        self.telegram_chat_record_lock = threading.RLock()
        self._chat_archive = MonitorArchive(TELEGRAM_MONITOR_CHAT_RECORD_DIR / "telegram_messages.sqlite3", "telegram")
        telegram_log_settings = telegram_monitor_store.get_telegram_log_settings()
        telegram_monitor_log_manager.apply_telegram_log_settings(
            record_enabled=telegram_log_settings.get("record_enabled"),
            transport_enabled=telegram_log_settings.get("transport_enabled"),
        )

    async def build_telegram_runtime_summary(self) -> Dict[str, Any]:
        return {
            "status": "running" if self.telegram_runtime_running else "stopped",
            "running": self.telegram_runtime_running,
            "accounts": [
                runner.build_telegram_status_snapshot()
                for runner in self.telegram_runners.values()
            ],
            "service_state": telegram_monitor_store.get_telegram_service_state(),
        }

    async def start_telegram_runtime(self, *, restore_enabled: bool = False) -> Dict[str, Any]:
        async with self.telegram_service_lock:
            if restore_enabled and (
                self.telegram_runtime_running or not telegram_monitor_store.get_telegram_service_state()["runtime_enabled"]
            ):
                return {"status": "ok", "runtime": await self.build_telegram_runtime_summary()}
            credentials = telegram_monitor_store.load_telegram_runtime_accounts()
            telegram_monitor_store.set_telegram_runtime_enabled(True)
            if not self.telegram_runtime_running:
                write_telegram_monitor_log_marker(TELEGRAM_MONITOR_LOG_MARKER_BOOT_START)
            self.telegram_runtime_running = True
            start_results = await self._start_enabled_telegram_runners_locked(credentials)
            telegram_monitor_log(TELEGRAM_MONITOR_LOG_TAG_SYS, log_message('telegram_monitor_telegram_monitor_service.start_telegram_runtime_01'))
            return {
                "status": "ok",
                "runtime": await self.build_telegram_runtime_summary(),
                "accounts": start_results,
            }

    async def stop_telegram_runtime(self, *, persist_disabled: bool = True) -> Dict[str, Any]:
        async with self.telegram_service_lock:
            self.telegram_runtime_running = False
            try:
                if persist_disabled:
                    telegram_monitor_store.set_telegram_runtime_enabled(False)
            finally:
                auth_clients = [state["client"] for state in self.telegram_auth_clients.values()]
                self.telegram_auth_clients.clear()
                stop_results = await self._disconnect_all_telegram_runners()
                self.telegram_last_trigger_monotonic.clear()
                results = await asyncio.gather(*(client.disconnect() for client in auth_clients), return_exceptions=True)
                for result in results:
                    if isinstance(result, BaseException):
                        raise result
            if persist_disabled:
                telegram_monitor_log(TELEGRAM_MONITOR_LOG_TAG_SYS, log_message('telegram_monitor_telegram_monitor_service.stop_telegram_runtime_01'))
            return {
                "status": "ok",
                "accounts": stop_results,
                "runtime": await self.build_telegram_runtime_summary(),
            }

    async def _start_enabled_telegram_runners_locked(self, accounts: list[tuple[dict, str]]) -> List[Dict[str, Any]]:
        start_results = []
        for account, api_hash in accounts:
            if not account.get("enabled") or not account.get("authorized"):
                continue
            telegram_account_id = str(account.get("telegram_account_id") or "").strip()
            runner = self.telegram_runners.get(telegram_account_id)
            if runner is None:
                runner = TelegramMonitorAccountRunner(
                    telegram_account=account,
                    telegram_api_hash=api_hash,
                    telegram_event_callback=self.process_telegram_event,
                )
                self.telegram_runners[telegram_account_id] = runner
            start_results.append(await runner.start_telegram_runner())
        return start_results

    async def _disconnect_all_telegram_runners(self) -> List[Dict[str, Any]]:
        stop_results = []
        for runner in list(self.telegram_runners.values()):
            stop_results.append(await runner.stop_telegram_runner())
        self.telegram_runners.clear()
        return stop_results

    async def reload_telegram_runtime(self) -> Dict[str, Any]:
        async with self.telegram_service_lock:
            should_restart = self.telegram_runtime_running or bool(
                telegram_monitor_store.get_telegram_service_state().get("runtime_enabled")
            )
            credentials = telegram_monitor_store.load_telegram_runtime_accounts() if should_restart else []
            stop_results = await self._disconnect_all_telegram_runners()
            self.telegram_runtime_running = False
            start_results = []
            if should_restart:
                self.telegram_runtime_running = True
                telegram_monitor_store.set_telegram_runtime_enabled(True)
                start_results = await self._start_enabled_telegram_runners_locked(credentials)
            return {
                "status": "ok",
                "stopped_accounts": stop_results,
                "accounts": start_results,
                "runtime": await self.build_telegram_runtime_summary(),
            }

    def build_telegram_accounts_snapshot(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "accounts": telegram_monitor_store.list_telegram_accounts(),
            "layout_rows": telegram_monitor_store.list_telegram_account_layout_rows(),
        }

    def _build_telegram_task_runtime_snapshot(self, task: Dict[str, Any]) -> Dict[str, Any]:
        telegram_account_id = str(task.get("telegram_account_id") or "").strip()
        runner = self.telegram_runners.get(telegram_account_id)
        runner_snapshot = runner.build_telegram_status_snapshot() if runner is not None else {}
        runner_status = str(runner_snapshot.get("status") or "stopped")
        runner_connected = bool(runner_snapshot.get("connected"))
        runtime_ready = bool(
            task.get("enabled")
            and self.telegram_runtime_running
            and runner_status == "running"
            and runner_connected
        )
        return {
            "telegram_task_runtime_ready": runtime_ready,
            "telegram_task_runtime_status": runner_status,
            "telegram_task_runtime_connected": runner_connected,
        }

    def _telegram_monitor_task_public_snapshot(self, task: Dict[str, Any]) -> Dict[str, Any]:
        snapshot = dict(task)
        snapshot.update(self._build_telegram_task_runtime_snapshot(task))
        return snapshot

    async def create_telegram_account(self, payload: Any) -> Dict[str, Any]:
        telegram_account = telegram_monitor_store.create_telegram_account(_telegram_monitor_model_dict(payload))
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_API,
            log_message(
                'telegram_monitor_telegram_monitor_service.create_telegram_account_01',
                f"{_telegram_monitor_account_summary(telegram_account)}",
            ),
        )
        if self.telegram_runtime_running:
            await self.reload_telegram_runtime()
        return {"status": "ok", "account": telegram_account}

    async def update_telegram_account(self, telegram_account_id: str, payload: Any) -> Dict[str, Any]:
        before_account = telegram_monitor_store.get_telegram_account_public_snapshot(telegram_account_id) or {}
        telegram_account = telegram_monitor_store.update_telegram_account(
            telegram_account_id,
            _telegram_monitor_model_dict(payload),
        )
        changes = _telegram_monitor_account_changes(before_account, telegram_account)
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_API,
            _telegram_monitor_log_join([
                log_message(
                    'telegram_monitor_telegram_monitor_service.update_telegram_account_01',
                    f"{_telegram_monitor_account_display_name(telegram_account, telegram_account_id)}",
                ),
                '；'.join(changes) if changes else log_message('telegram_monitor_telegram_monitor_service.update_telegram_monitor_task_01'),
            ]),
        )
        if self.telegram_runtime_running:
            await self.reload_telegram_runtime()
        return {"status": "ok", "account": telegram_account}

    async def delete_telegram_account(self, telegram_account_id: str) -> Dict[str, Any]:
        normalized_id = str(telegram_account_id or "").strip()
        account = telegram_monitor_store.delete_telegram_account(normalized_id)
        runner = self.telegram_runners.pop(normalized_id, None)
        if runner is not None:
            await runner.stop_telegram_runner()
        auth_state = self.telegram_auth_clients.pop(normalized_id, None)
        auth_client = auth_state.get("client") if isinstance(auth_state, dict) else None
        if auth_client is not None:
            try:
                await auth_client.disconnect()
            except Exception:
                pass
        for session_file in list_telegram_monitor_session_files(normalized_id):
            try:
                if session_file.exists() and session_file.is_file():
                    session_file.unlink()
            except Exception as exc:
                telegram_monitor_log(
                    TELEGRAM_MONITOR_LOG_TAG_API,
                    _telegram_monitor_log_join([
                        log_message('telegram_monitor_telegram_monitor_service.delete_telegram_account_02'),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.delete_telegram_monitor_chat_records_by_object_01',
                            f"{_telegram_monitor_account_display_name(account, normalized_id)}",
                        ),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_02',
                            f"{session_file.name}",
                        ),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.process_telegram_event_01',
                            f"{_telegram_monitor_log_text(exc)}",
                        ),
                    ]),
                )
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_API,
            log_message(
                'telegram_monitor_telegram_monitor_service.delete_telegram_account_01',
                f"{_telegram_monitor_account_summary(account)}",
            ),
        )
        if self.telegram_runtime_running:
            await self.reload_telegram_runtime()
        return {
            "status": "ok",
            "account": account,
            "layout_rows": telegram_monitor_store.list_telegram_account_layout_rows(),
        }

    def save_telegram_account_layout(self, payload: Any) -> Dict[str, Any]:
        request_payload = _telegram_monitor_model_dict(payload)
        before_rows = telegram_monitor_store.list_telegram_account_layout_rows()
        rows = telegram_monitor_store.save_telegram_account_layout_rows(request_payload.get("rows"))
        before_text = _telegram_monitor_log_list([
            f"{row.get('id')}: {_telegram_monitor_log_list([_telegram_monitor_account_label_by_id(item) for item in row.get('items') or []])}"
            for row in before_rows
            if isinstance(row, dict)
        ])
        after_text = _telegram_monitor_log_list([
            f"{row.get('id')}: {_telegram_monitor_log_list([_telegram_monitor_account_label_by_id(item) for item in row.get('items') or []])}"
            for row in rows
            if isinstance(row, dict)
        ])
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_API,
            log_message('telegram_monitor_telegram_monitor_service.save_telegram_account_layout_01', f"{before_text}", f"{after_text}"),
        )
        return {
            "status": "ok",
            "layout_rows": rows,
        }

    def _get_telegram_capture_lock(self, telegram_account_id: str) -> asyncio.Lock:
        normalized_id = str(telegram_account_id or "").strip()
        telegram_lock = self.telegram_capture_locks.get(normalized_id)
        if telegram_lock is None:
            telegram_lock = asyncio.Lock()
            self.telegram_capture_locks[normalized_id] = telegram_lock
        return telegram_lock

    async def _run_with_telegram_capture_client(self, telegram_account_id: str, callback: Any) -> Any:
        normalized_id = str(telegram_account_id or "").strip()
        if not normalized_id:
            raise KeyError("telegram_account_not_found")
        runner = self.telegram_runners.get(normalized_id)
        runner_client = runner.telegram_client if runner is not None else None
        telegram_lock = self._get_telegram_capture_lock(normalized_id)
        if runner_client is not None and runner_client.is_connected():
            async with telegram_lock:
                return await callback(runner_client)

        telegram_client = await self._build_telegram_auth_client(normalized_id)
        try:
            if not await telegram_client.is_user_authorized():
                raise ValueError("telegram_account_unauthorized")
            async with telegram_lock:
                return await callback(telegram_client)
        finally:
            try:
                await telegram_client.disconnect()
            except Exception:
                pass

    async def list_telegram_capture_dialogs(self, telegram_account_id: str) -> Dict[str, Any]:
        async def collect_dialogs(telegram_client: TelegramClient) -> Dict[str, Any]:
            groups: List[Dict[str, Any]] = []
            channels: List[Dict[str, Any]] = []
            private_chats: List[Dict[str, Any]] = []
            async for dialog in telegram_client.iter_dialogs(ignore_migrated=True):
                entity = getattr(dialog, "entity", None)
                if isinstance(entity, types.User):
                    private_chats.append(_telegram_monitor_dialog_snapshot(dialog, "private_chat"))
                    continue
                if isinstance(entity, types.Chat):
                    groups.append(_telegram_monitor_dialog_snapshot(dialog, "group"))
                    continue
                if isinstance(entity, types.Channel):
                    if bool(getattr(entity, "megagroup", False)) or bool(getattr(entity, "gigagroup", False)):
                        groups.append(_telegram_monitor_dialog_snapshot(dialog, "group"))
                    elif bool(getattr(entity, "broadcast", False)):
                        channels.append(_telegram_monitor_dialog_snapshot(dialog, "channel"))
            sort_key = lambda item: str(item.get("name") or "").lower()
            return {
                "status": "ok",
                "telegram_account_id": telegram_account_id,
                "groups": sorted(groups, key=sort_key),
                "channels": sorted(channels, key=sort_key),
                "private_chats": sorted(private_chats, key=sort_key),
                "bots": [],
            }

        return await self._run_with_telegram_capture_client(telegram_account_id, collect_dialogs)

    async def list_telegram_capture_participants(self, telegram_account_id: str, peer_id: Any) -> Dict[str, Any]:
        normalized_peer_id = int(peer_id or 0)
        if not normalized_peer_id:
            raise ValueError("telegram_peer_id_required")

        async def collect_participants(telegram_client: TelegramClient) -> Dict[str, Any]:
            entity = await telegram_client.get_entity(normalized_peer_id)
            participants: List[Dict[str, Any]] = []
            try:
                async for user in telegram_client.iter_participants(entity):
                    participants.append(_telegram_monitor_user_snapshot(user))
            except Exception as exc:
                telegram_monitor_log(
                    TELEGRAM_MONITOR_LOG_TAG_CARD,
                    _telegram_monitor_log_join([
                        log_message('telegram_monitor_telegram_monitor_service.collect_participants_01'),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.delete_telegram_monitor_chat_records_by_object_01',
                            f"{_telegram_monitor_account_label_by_id(telegram_account_id)}",
                        ),
                        f"Peer={normalized_peer_id}",
                        log_message(
                            'telegram_monitor_telegram_monitor_service.process_telegram_event_01',
                            f"{_telegram_monitor_log_text(exc)}",
                        ),
                    ]),
                )
                return {
                    "status": "ok",
                    "telegram_account_id": telegram_account_id,
                    "telegram_peer_id": normalized_peer_id,
                    "items": [],
                    "unavailable": True,
                    "reason": "telegram_participants_unavailable",
                }
            participants.sort(key=lambda item: str(item.get("name") or "").lower())
            return {
                "status": "ok",
                "telegram_account_id": telegram_account_id,
                "telegram_peer_id": normalized_peer_id,
                "items": participants,
                "unavailable": False,
                "reason": "",
            }

        return await self._run_with_telegram_capture_client(telegram_account_id, collect_participants)

    async def list_telegram_capture_topics(self, telegram_account_id: str, peer_id: Any) -> Dict[str, Any]:
        normalized_peer_id = int(peer_id or 0)
        if not normalized_peer_id:
            raise ValueError("telegram_peer_id_required")

        async def collect_topics(telegram_client: TelegramClient) -> Dict[str, Any]:
            request_class = getattr(functions.messages, "GetForumTopicsRequest", None)
            if request_class is None:
                return {
                    "status": "ok",
                    "telegram_account_id": telegram_account_id,
                    "telegram_peer_id": normalized_peer_id,
                    "items": [],
                    "unavailable": True,
                    "reason": "telegram_forum_topics_api_unavailable",
                }
            input_peer = await telegram_client.get_input_entity(normalized_peer_id)
            try:
                result = await telegram_client(
                    request_class(
                        peer=input_peer,
                        q="",
                        offset_date=0,
                        offset_id=0,
                        offset_topic=0,
                        limit=100,
                    )
                )
            except Exception as exc:
                telegram_monitor_log(
                    TELEGRAM_MONITOR_LOG_TAG_CARD,
                    _telegram_monitor_log_join([
                        log_message('telegram_monitor_telegram_monitor_service.collect_topics_01'),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.delete_telegram_monitor_chat_records_by_object_01',
                            f"{_telegram_monitor_account_label_by_id(telegram_account_id)}",
                        ),
                        f"Peer={normalized_peer_id}",
                        log_message(
                            'telegram_monitor_telegram_monitor_service.process_telegram_event_01',
                            f"{_telegram_monitor_log_text(exc)}",
                        ),
                    ]),
                )
                return {
                    "status": "ok",
                    "telegram_account_id": telegram_account_id,
                    "telegram_peer_id": normalized_peer_id,
                    "items": [],
                    "unavailable": True,
                    "reason": "telegram_forum_topics_unavailable",
                }
            topics = []
            for topic in getattr(result, "topics", []) or []:
                topic_id = getattr(topic, "id", None)
                if topic_id is None:
                    continue
                topics.append({
                    "topic_id": topic_id,
                    "name": str(getattr(topic, "title", "") or topic_id),
                })
            topics.sort(key=lambda item: str(item.get("name") or "").lower())
            return {
                "status": "ok",
                "telegram_account_id": telegram_account_id,
                "telegram_peer_id": normalized_peer_id,
                "items": topics,
                "unavailable": False,
                "reason": "",
            }

        return await self._run_with_telegram_capture_client(telegram_account_id, collect_topics)

    def list_telegram_monitor_cards(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "cards": telegram_monitor_store.list_telegram_monitor_cards(),
        }

    async def create_telegram_monitor_card(self, payload: Any) -> Dict[str, Any]:
        request_payload = _telegram_monitor_model_dict(payload)
        card_type = str(request_payload.get("card_type") or "").strip().lower()
        source = request_payload.get("source") if isinstance(request_payload.get("source"), dict) else {}
        topics: List[Dict[str, Any]] = []
        topics_status = ""
        if card_type in {"group", "groups"}:
            peer_id = source.get("telegram_peer_id") or source.get("peer_id") or source.get("chat_id")
            try:
                topics_result = await self.list_telegram_capture_topics(
                    str(request_payload.get("telegram_account_id") or ""),
                    peer_id,
                )
                topics = topics_result.get("items") if isinstance(topics_result.get("items"), list) else []
                topics_status = "unavailable" if topics_result.get("unavailable") else "ok"
            except Exception as exc:
                topics = []
                topics_status = "unavailable"
                telegram_monitor_log(
                    TELEGRAM_MONITOR_LOG_TAG_CARD,
                    _telegram_monitor_log_join([
                        log_message('telegram_monitor_telegram_monitor_service.create_telegram_monitor_card_05'),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.delete_telegram_monitor_chat_records_by_object_01',
                            f"{_telegram_monitor_account_label_by_id(request_payload.get('telegram_account_id'))}",
                        ),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.create_telegram_monitor_card_04',
                            f"{_telegram_monitor_log_text(source.get('name') or source.get('title') or peer_id)}",
                        ),
                        f"Peer={_telegram_monitor_log_text(peer_id)}",
                        log_message(
                            'telegram_monitor_telegram_monitor_service.process_telegram_event_01',
                            f"{_telegram_monitor_log_text(exc)}",
                        ),
                    ]),
                )
        card = telegram_monitor_store.upsert_telegram_monitor_card({
            **request_payload,
            "topics": topics,
        })
        try:
            avatar_result = await self.download_telegram_monitor_card_avatar(card.get("telegram_card_id"))
            card = avatar_result.get("card") if isinstance(avatar_result.get("card"), dict) else card
        except Exception as exc:
            telegram_monitor_log(
                TELEGRAM_MONITOR_LOG_TAG_CARD,
                _telegram_monitor_log_join([
                    log_message('telegram_monitor_telegram_monitor_service.create_telegram_monitor_card_03'),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.create_telegram_monitor_card_02',
                        f"{_telegram_monitor_card_kind_and_name(card, card.get('telegram_card_id'))}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.process_telegram_event_01',
                        f"{_telegram_monitor_log_text(exc)}",
                    ),
                ]),
            )
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_CARD,
            log_message(
                'telegram_monitor_telegram_monitor_service.create_telegram_monitor_card_01',
                f"{_telegram_monitor_card_summary(card)}",
            ),
        )
        return {"status": "ok", "card": card, "topics_status": topics_status}

    def update_telegram_monitor_card(self, telegram_card_id: str, payload: Any) -> Dict[str, Any]:
        before_card = telegram_monitor_store.get_telegram_monitor_card(telegram_card_id) or {}
        card = telegram_monitor_store.update_telegram_monitor_card(
            telegram_card_id,
            _telegram_monitor_model_dict(payload),
        )
        changes = _telegram_monitor_card_changes(before_card, card)
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_CARD,
            _telegram_monitor_log_join([
                log_message(
                    'telegram_monitor_telegram_monitor_service.update_telegram_monitor_card_01',
                    f"{_telegram_monitor_card_kind_and_name(card, telegram_card_id)}",
                ),
                '；'.join(changes) if changes else log_message('telegram_monitor_telegram_monitor_service.update_telegram_monitor_task_01'),
            ]),
        )
        return {"status": "ok", "card": card}

    def delete_telegram_monitor_card(self, telegram_card_id: str) -> Dict[str, Any]:
        before_card = telegram_monitor_store.get_telegram_monitor_card(telegram_card_id) or {}
        try:
            card = telegram_monitor_store.delete_telegram_monitor_card(telegram_card_id)
        except ValueError as exc:
            if str(exc) == "telegram_monitor_card_in_use":
                telegram_monitor_log(
                    TELEGRAM_MONITOR_LOG_TAG_CARD,
                    _telegram_monitor_log_join([
                        log_message(
                            'telegram_monitor_telegram_monitor_service.delete_telegram_monitor_card_03',
                            f"{_telegram_monitor_card_kind_and_name(before_card, telegram_card_id)}",
                        ),
                        log_message('telegram_monitor_telegram_monitor_service.delete_telegram_monitor_card_02'),
                    ]),
                )
            raise
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_CARD,
            log_message(
                'telegram_monitor_telegram_monitor_service.delete_telegram_monitor_card_01',
                f"{_telegram_monitor_card_summary(card)}",
            ),
        )
        return {"status": "ok", "card": card}

    async def download_telegram_monitor_card_avatar(self, telegram_card_id: str) -> Dict[str, Any]:
        card = telegram_monitor_store.get_telegram_monitor_card(telegram_card_id)
        if not isinstance(card, dict):
            raise KeyError("telegram_monitor_card_not_found")
        telegram_account_id = str(card.get("telegram_account_id") or "").strip()
        peer_id = (
            card.get("telegram_peer_id")
            or card.get("telegram_chat_id")
            or card.get("telegram_channel_id")
            or card.get("telegram_user_id")
            or card.get("telegram_official_id")
        )
        if peer_id in [None, ""]:
            raise ValueError("telegram_monitor_card_peer_id_required")

        async def download_avatar(telegram_client: TelegramClient) -> Dict[str, Any]:
            entity = await telegram_client.get_entity(int(peer_id))
            for avatar_file in list_telegram_monitor_card_avatar_files(telegram_card_id):
                try:
                    avatar_file.unlink()
                except FileNotFoundError:
                    pass
            avatar_path = build_telegram_monitor_card_avatar_path(telegram_card_id, "jpg")
            downloaded_path = await telegram_client.download_profile_photo(
                entity,
                file=str(avatar_path),
                download_big=True,
            )
            if not downloaded_path:
                return {
                    "card": telegram_monitor_store.clear_telegram_monitor_card_avatar(telegram_card_id),
                    "avatar_status": "empty",
                }
            extension = os.path.splitext(str(downloaded_path))[1].lstrip(".").lower() or "jpg"
            avatar_mime = "image/png" if extension == "png" else "image/jpeg"
            return {
                "card": telegram_monitor_store.update_telegram_monitor_card_avatar(
                    telegram_card_id,
                    avatar_mime=avatar_mime,
                    avatar_extension=extension,
                ),
                "avatar_status": "ok",
            }

        result = await self._run_with_telegram_capture_client(telegram_account_id, download_avatar)
        result_card = result.get("card") if isinstance(result.get("card"), dict) else card
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_CARD,
            _telegram_monitor_log_join([
                log_message(
                    'telegram_monitor_telegram_monitor_service.download_telegram_monitor_card_avatar_02',
                    f"{_telegram_monitor_card_kind_and_name(result_card, telegram_card_id)}",
                ),
                log_message(
                    'telegram_monitor_telegram_monitor_service.download_telegram_monitor_card_avatar_01',
                    f"{_telegram_monitor_log_text(result.get('avatar_status'))}",
                ),
            ]),
        )
        return {"status": "ok", **result}

    def upload_telegram_monitor_card_avatar(
        self,
        telegram_card_id: str,
        avatar_bytes: bytes,
        content_type: Any,
    ) -> Dict[str, Any]:
        avatar_bytes, avatar_mime, avatar_extension = _telegram_monitor_avatar_upload_file(
            avatar_bytes,
            content_type,
        )
        telegram_monitor_store.clear_telegram_monitor_card_avatar(telegram_card_id)
        avatar_path = build_telegram_monitor_card_avatar_path(telegram_card_id, avatar_extension)
        avatar_path.write_bytes(avatar_bytes)
        card = telegram_monitor_store.update_telegram_monitor_card_avatar(
            telegram_card_id,
            avatar_mime=avatar_mime,
            avatar_extension=avatar_extension,
        )
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_CARD,
            _telegram_monitor_log_join([
                log_message(
                    'telegram_monitor_telegram_monitor_service.upload_telegram_monitor_card_avatar_03',
                    f"{_telegram_monitor_card_kind_and_name(card, telegram_card_id)}",
                ),
                log_message('telegram_monitor_telegram_monitor_service.upload_telegram_monitor_card_avatar_02', f"{avatar_mime}"),
                log_message('telegram_monitor_telegram_monitor_service.upload_telegram_monitor_card_avatar_01', f"{len(avatar_bytes)}"),
            ]),
        )
        return {"status": "ok", "card": card}

    def delete_telegram_monitor_card_avatar(self, telegram_card_id: str) -> Dict[str, Any]:
        card = telegram_monitor_store.clear_telegram_monitor_card_avatar(telegram_card_id)
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_CARD,
            log_message(
                'telegram_monitor_telegram_monitor_service.delete_telegram_monitor_card_avatar_01',
                f"{_telegram_monitor_card_kind_and_name(card, telegram_card_id)}",
            ),
        )
        return {"status": "ok", "card": card}

    def get_telegram_monitor_card_avatar_file(self, telegram_card_id: str) -> Dict[str, Any]:
        card = telegram_monitor_store.get_telegram_monitor_card(telegram_card_id)
        if not isinstance(card, dict):
            raise KeyError("telegram_monitor_card_not_found")
        avatar_mime = str(card.get("telegram_avatar_mime") or "").strip()
        avatar_extension = str(card.get("telegram_avatar_extension") or "").strip().lower().lstrip(".")
        if (
            not avatar_mime
            or not avatar_extension
            or not str(card.get("telegram_avatar_updated_at") or "").strip()
            or not bool(card.get("telegram_avatar_available"))
        ):
            raise KeyError("telegram_monitor_card_avatar_not_found")
        avatar_file = next(
            (
                path for path in list_telegram_monitor_card_avatar_files(telegram_card_id)
                if path.suffix.lower().lstrip(".") == avatar_extension
            ),
            None,
        )
        if avatar_file is None or not avatar_file.exists() or not avatar_file.is_file():
            raise KeyError("telegram_monitor_card_avatar_not_found")
        return {
            "path": avatar_file,
            "media_type": avatar_mime,
        }

    async def _build_telegram_auth_client(self, telegram_account_id: str) -> TelegramClient:
        telegram_account = telegram_monitor_store.get_telegram_account(telegram_account_id)
        if not isinstance(telegram_account, dict):
            raise KeyError("telegram_account_not_found")
        telegram_api_hash = telegram_monitor_store.get_telegram_account_api_hash(telegram_account)
        telegram_client = TelegramClient(
            build_telegram_monitor_session_path(telegram_account_id),
            int(telegram_account.get("api_id") or 0),
            telegram_api_hash,
            proxy=build_telegram_monitor_proxy(telegram_account.get("proxy")),
        )
        await telegram_client.connect()
        return telegram_client

    def _link_telegram_account_session_files(self, previous_account_id: str, next_account_id: str) -> list[tuple[Path, Path]]:
        previous_id = normalize_telegram_monitor_id(previous_account_id)
        next_id = normalize_telegram_monitor_id(next_account_id)
        if not previous_id or previous_id == next_id:
            return []
        if telegram_monitor_store.get_telegram_account(next_id) is not None:
            raise ValueError("telegram_account_user_id_already_exists")
        previous_files = list_telegram_monitor_session_files(previous_id)
        next_files = list_telegram_monitor_session_files(next_id)
        linked = []
        try:
            for previous_file, next_file in zip(previous_files, next_files):
                if next_file.exists() and (not previous_file.exists() or not next_file.samefile(previous_file)):
                    raise ValueError("telegram_account_session_target_exists")
                if previous_file.exists():
                    try:
                        os.link(previous_file, next_file)
                    except FileExistsError:
                        if not next_file.samefile(previous_file):
                            raise ValueError("telegram_account_session_target_exists") from None
                    linked.append((previous_file, next_file))
            if linked and sys.platform.startswith("linux"):
                descriptor = os.open(next_files[0].parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
        except (ValueError, OSError) as exc:
            self._unlink_telegram_account_session_aliases(linked, remove_original=False)
            if isinstance(exc, OSError):
                raise MonitorCredentialError("monitor_credentials_storage_unavailable") from None
            raise
        return linked

    def _unlink_telegram_account_session_aliases(self, linked: list[tuple[Path, Path]], *, remove_original: bool) -> None:
        for previous_file, next_file in linked:
            try:
                if previous_file.samefile(next_file):
                    (previous_file if remove_original else next_file).unlink()
            except OSError:
                continue

    def _mark_telegram_account_authorized_from_user(self, telegram_account_id: str, telegram_user: Any) -> Dict[str, Any]:
        telegram_user_id = getattr(telegram_user, "id", None)
        telegram_account_id_from_user = normalize_telegram_monitor_id(telegram_user_id)
        if not telegram_account_id_from_user:
            raise ValueError("telegram_user_id_required")
        if telegram_monitor_store.get_telegram_account_public_snapshot(telegram_account_id) is None:
            raise KeyError("telegram_account_not_found")
        linked = self._link_telegram_account_session_files(telegram_account_id, telegram_account_id_from_user)
        try:
            account = telegram_monitor_store.mark_telegram_account_authorized(
                telegram_account_id,
                telegram_user_id=telegram_user_id,
                telegram_username=getattr(telegram_user, "username", "") or "",
                telegram_display_name=_telegram_monitor_display_name(telegram_user),
            )
        except Exception:
            if telegram_monitor_store.get_telegram_account(telegram_account_id) is not None:
                self._unlink_telegram_account_session_aliases(linked, remove_original=False)
            raise
        self._unlink_telegram_account_session_aliases(linked, remove_original=True)
        return account

    async def start_telegram_auth(self, telegram_account_id: str, payload: Any) -> Dict[str, Any]:
        request_payload = _telegram_monitor_model_dict(payload)
        telegram_account = telegram_monitor_store.get_telegram_account(telegram_account_id)
        if not isinstance(telegram_account, dict):
            raise KeyError("telegram_account_not_found")
        phone = str(request_payload.get("phone") or telegram_account.get("phone") or "").strip()
        if not phone:
            raise ValueError("telegram_phone_required")
        existing_auth = self.telegram_auth_clients.pop(telegram_account_id, None)
        if existing_auth and existing_auth.get("client"):
            try:
                await existing_auth["client"].disconnect()
            except Exception:
                pass
        telegram_client = await self._build_telegram_auth_client(telegram_account_id)
        if await telegram_client.is_user_authorized():
            me = await telegram_client.get_me()
            await telegram_client.disconnect()
            telegram_account = self._mark_telegram_account_authorized_from_user(telegram_account_id, me)
            if self.telegram_runtime_running:
                await self.reload_telegram_runtime()
            return {"status": "authorized", "account": telegram_account}
        sent_code = await telegram_client.send_code_request(
            phone,
            force_sms=bool(request_payload.get("force_sms")),
        )
        self.telegram_auth_clients[telegram_account_id] = {
            "client": telegram_client,
            "phone": phone,
            "phone_code_hash": getattr(sent_code, "phone_code_hash", ""),
        }
        telegram_monitor_store.update_telegram_account(telegram_account_id, {"phone": phone})
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_API,
            _telegram_monitor_log_join([
                log_message(
                    'telegram_monitor_telegram_monitor_service.start_telegram_auth_03',
                    f"{_telegram_monitor_account_display_name(telegram_account, telegram_account_id)}",
                ),
                log_message('telegram_monitor_telegram_monitor_service.start_telegram_auth_02', f"{_telegram_monitor_log_text(phone)}"),
                log_message(
                    'telegram_monitor_telegram_monitor_service.start_telegram_auth_01',
                    f"{_telegram_monitor_log_bool(request_payload.get('force_sms'), log_message('telegram_monitor_telegram_monitor_service.start_telegram_auth_05'), log_message('telegram_monitor_telegram_monitor_service.start_telegram_auth_04'))}",
                ),
            ]),
        )
        return {
            "status": "code_sent",
            "telegram_account_id": telegram_account_id,
        }

    async def submit_telegram_auth_code(self, telegram_account_id: str, payload: Any) -> Dict[str, Any]:
        request_payload = _telegram_monitor_model_dict(payload)
        auth_state = self.telegram_auth_clients.get(telegram_account_id)
        if not isinstance(auth_state, dict):
            raise KeyError("telegram_auth_session_not_found")
        telegram_client = auth_state.get("client")
        if telegram_client is None:
            raise KeyError("telegram_auth_session_not_found")
        try:
            me = await telegram_client.sign_in(
                auth_state.get("phone"),
                code=str(request_payload.get("code") or "").strip(),
                phone_code_hash=auth_state.get("phone_code_hash") or None,
            )
        except errors.SessionPasswordNeededError:
            return {
                "status": "password_required",
                "telegram_account_id": telegram_account_id,
            }
        self.telegram_auth_clients.pop(telegram_account_id, None)
        await telegram_client.disconnect()
        telegram_account = self._mark_telegram_account_authorized_from_user(telegram_account_id, me)
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_API,
            log_message(
                'telegram_monitor_telegram_monitor_service.submit_telegram_auth_code_01',
                f"{_telegram_monitor_account_summary(telegram_account)}",
            ),
        )
        if self.telegram_runtime_running:
            await self.reload_telegram_runtime()
        return {
            "status": "authorized",
            "account": telegram_account,
        }

    async def submit_telegram_auth_password(self, telegram_account_id: str, payload: Any) -> Dict[str, Any]:
        request_payload = _telegram_monitor_model_dict(payload)
        auth_state = self.telegram_auth_clients.get(telegram_account_id)
        if not isinstance(auth_state, dict):
            raise KeyError("telegram_auth_session_not_found")
        telegram_client = auth_state.get("client")
        if telegram_client is None:
            raise KeyError("telegram_auth_session_not_found")
        me = await telegram_client.sign_in(password=str(request_payload.get("password") or ""))
        self.telegram_auth_clients.pop(telegram_account_id, None)
        await telegram_client.disconnect()
        telegram_account = self._mark_telegram_account_authorized_from_user(telegram_account_id, me)
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_API,
            log_message(
                'telegram_monitor_telegram_monitor_service.submit_telegram_auth_password_01',
                f"{_telegram_monitor_account_summary(telegram_account)}",
            ),
        )
        if self.telegram_runtime_running:
            await self.reload_telegram_runtime()
        return {
            "status": "authorized",
            "account": telegram_account,
        }

    async def logout_telegram_account(self, telegram_account_id: str) -> Dict[str, Any]:
        runner = self.telegram_runners.pop(str(telegram_account_id or "").strip(), None)
        if runner is not None:
            await runner.stop_telegram_runner()
        telegram_client = await self._build_telegram_auth_client(telegram_account_id)
        try:
            if await telegram_client.is_user_authorized():
                await telegram_client.log_out()
        finally:
            try:
                await telegram_client.disconnect()
            except Exception:
                pass
        before_account = telegram_monitor_store.get_telegram_account_public_snapshot(telegram_account_id) or {}
        account = telegram_monitor_store.mark_telegram_account_logged_out(telegram_account_id)
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_API,
            _telegram_monitor_log_join([
                log_message(
                    'telegram_monitor_telegram_monitor_service.logout_telegram_account_04',
                    f"{_telegram_monitor_account_display_name(account, telegram_account_id)}",
                ),
                _telegram_monitor_log_change(
                    log_message('telegram_monitor_telegram_monitor_service.logout_telegram_account_03'),
                    _telegram_monitor_log_bool(before_account.get("authorized"), log_message('telegram_monitor_telegram_monitor_service.logout_telegram_account_02'), log_message('telegram_monitor_telegram_monitor_service.logout_telegram_account_01')),
                    _telegram_monitor_log_bool(account.get("authorized"), log_message('telegram_monitor_telegram_monitor_service.logout_telegram_account_02'), log_message('telegram_monitor_telegram_monitor_service.logout_telegram_account_01')),
                ),
            ]),
        )
        return {"status": "ok", "account": account}

    def build_telegram_log_settings(self) -> Dict[str, Any]:
        telegram_log_settings = telegram_monitor_store.get_telegram_log_settings()
        return {
            "record_enabled": bool(telegram_log_settings.get("record_enabled")),
            "transport_enabled": bool(telegram_log_settings.get("transport_enabled")),
            "max_seq": telegram_monitor_log_manager.build_telegram_log_settings_response().get("max_seq", 0),
        }

    def update_telegram_log_settings(self, payload: Any) -> Dict[str, Any]:
        request_payload = _telegram_monitor_model_dict(payload)
        before_settings = telegram_monitor_store.get_telegram_log_settings()
        telegram_log_settings = telegram_monitor_store.update_telegram_log_settings(
            record_enabled=request_payload.get("record_enabled"),
            transport_enabled=request_payload.get("transport_enabled"),
        )
        response = telegram_monitor_log_manager.apply_telegram_log_settings(
            record_enabled=telegram_log_settings.get("record_enabled"),
            transport_enabled=telegram_log_settings.get("transport_enabled"),
        )
        changes = []
        if before_settings.get("record_enabled") != telegram_log_settings.get("record_enabled"):
            changes.append(
                _telegram_monitor_log_change(
                    fi18n('ui.backend.text.telegram_monitor_service_update_telegram_log_settings_001'),
                    _telegram_monitor_log_bool(before_settings.get("record_enabled")),
                    _telegram_monitor_log_bool(telegram_log_settings.get("record_enabled")),
                )
            )
        if before_settings.get("transport_enabled") != telegram_log_settings.get("transport_enabled"):
            changes.append(
                _telegram_monitor_log_change(
                    fi18n('ui.backend.text.telegram_monitor_service_update_telegram_log_settings_002'),
                    _telegram_monitor_log_bool(before_settings.get("transport_enabled")),
                    _telegram_monitor_log_bool(telegram_log_settings.get("transport_enabled")),
                )
            )
        if changes:
            telegram_monitor_log(
                TELEGRAM_MONITOR_LOG_TAG_SYS,
                _telegram_monitor_log_join([log_message('telegram_monitor_telegram_monitor_service.update_telegram_log_settings_01'), '；'.join(changes)]),
            )
        return response

    def get_telegram_logs(self, after_seq: int = -1) -> Dict[str, Any]:
        return telegram_monitor_log_manager.get_telegram_logs(after_seq)

    def clear_telegram_logs(self) -> Dict[str, Any]:
        return telegram_monitor_log_manager.clear_telegram_logs()

    def build_telegram_monitor_tasks_snapshot(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "tasks": [
                self._telegram_monitor_task_public_snapshot(task)
                for task in telegram_monitor_store.list_telegram_monitor_tasks()
            ],
            "global_keywords": telegram_monitor_store.get_telegram_monitor_global_keywords(),
            "task_groups": telegram_monitor_store.list_telegram_monitor_task_groups(),
            "default_task_group_id": telegram_monitor_store.get_telegram_monitor_default_task_group_id(),
        }

    def get_telegram_monitor_global_keywords(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "global_keywords": telegram_monitor_store.get_telegram_monitor_global_keywords(),
        }

    def update_telegram_monitor_global_keywords(self, payload: Any) -> Dict[str, Any]:
        global_keywords = telegram_monitor_store.update_telegram_monitor_global_keywords(
            _telegram_monitor_model_dict(payload)
        )
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_TASK,
            _telegram_monitor_log_join([
                log_message('telegram_monitor_telegram_monitor_service.update_telegram_monitor_global_keywords_03'),
                log_message(
                    'telegram_monitor_telegram_monitor_service.update_telegram_monitor_global_keywords_02',
                    f"{_telegram_monitor_log_list(global_keywords.get('blacklist_keywords'))}",
                ),
                log_message(
                    'telegram_monitor_telegram_monitor_service.update_telegram_monitor_global_keywords_01',
                    f"{_telegram_monitor_log_list(global_keywords.get('whitelist_keywords'))}",
                ),
            ]),
        )
        return {"status": "ok", "global_keywords": global_keywords}

    async def create_telegram_monitor_task(self, payload: Any) -> Dict[str, Any]:
        task = telegram_monitor_store.create_telegram_monitor_task(_telegram_monitor_model_dict(payload))
        telegram_monitor_log(
            _telegram_monitor_task_tag(task.get("telegram_monitor_task_id")),
            log_message(
                'telegram_monitor_telegram_monitor_service.create_telegram_monitor_task_01',
                f"{_telegram_monitor_task_summary(task)}",
            ),
        )
        if self.telegram_runtime_running:
            await self.reload_telegram_runtime()
        return {"status": "ok", "task": self._telegram_monitor_task_public_snapshot(task)}

    async def update_telegram_monitor_task(self, telegram_monitor_task_id: str, payload: Any) -> Dict[str, Any]:
        before_task = telegram_monitor_store.get_telegram_monitor_task(telegram_monitor_task_id) or {}
        task = telegram_monitor_store.update_telegram_monitor_task(
            telegram_monitor_task_id,
            _telegram_monitor_model_dict(payload),
        )
        changes = _telegram_monitor_task_changes(before_task, task)
        action = fi18n('ui.backend.text.telegram_monitor_service_update_telegram_monitor_task_001')
        if before_task.get("enabled") != task.get("enabled"):
            action = fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_status_text_001') if bool(task.get("enabled")) else fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_task_status_text_002')
        telegram_monitor_log(
            _telegram_monitor_task_tag(task.get("telegram_monitor_task_id") or telegram_monitor_task_id),
            _telegram_monitor_log_join([
                log_message('telegram_monitor_telegram_monitor_service.update_telegram_monitor_task_02', f"{action}"),
                '；'.join(changes) if changes else log_message('telegram_monitor_telegram_monitor_service.update_telegram_monitor_task_01'),
            ]),
        )
        if self.telegram_runtime_running:
            await self.reload_telegram_runtime()
        return {"status": "ok", "task": self._telegram_monitor_task_public_snapshot(task)}

    async def delete_telegram_monitor_task(self, telegram_monitor_task_id: str) -> Dict[str, Any]:
        task = telegram_monitor_store.delete_telegram_monitor_task(telegram_monitor_task_id)
        telegram_monitor_log(
            _telegram_monitor_task_tag(task.get("telegram_monitor_task_id") or telegram_monitor_task_id),
            log_message(
                'telegram_monitor_telegram_monitor_service.delete_telegram_monitor_task_01',
                f"{_telegram_monitor_task_summary(task)}",
            ),
        )
        if self.telegram_runtime_running:
            await self.reload_telegram_runtime()
        return {"status": "ok", "task": self._telegram_monitor_task_public_snapshot(task)}

    def create_telegram_monitor_task_group(self, payload: Any) -> Dict[str, Any]:
        group = telegram_monitor_store.create_telegram_monitor_task_group(_telegram_monitor_model_dict(payload))
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_TASK_GROUP,
            log_message(
                'telegram_monitor_telegram_monitor_service.create_telegram_monitor_task_group_01',
                f"{_telegram_monitor_group_summary(group)}",
            ),
        )
        return {
            "status": "ok",
            "task_group": group,
            "task_groups": telegram_monitor_store.list_telegram_monitor_task_groups(),
            "default_task_group_id": telegram_monitor_store.get_telegram_monitor_default_task_group_id(),
        }

    def update_telegram_monitor_task_group(self, telegram_task_group_id: str, payload: Any) -> Dict[str, Any]:
        before_groups = telegram_monitor_store.list_telegram_monitor_task_groups()
        before_group = next(
            (
                group for group in before_groups
                if str(group.get("telegram_task_group_id") or "").strip() == str(telegram_task_group_id or "").strip()
            ),
            {},
        )
        before_default_group_id = telegram_monitor_store.get_telegram_monitor_default_task_group_id()
        group = telegram_monitor_store.update_telegram_monitor_task_group(
            telegram_task_group_id,
            _telegram_monitor_model_dict(payload),
        )
        after_default_group_id = telegram_monitor_store.get_telegram_monitor_default_task_group_id()
        changes = []
        if before_group.get("telegram_task_group_title") != group.get("telegram_task_group_title"):
            changes.append(
                _telegram_monitor_log_change(
                    fi18n('ui.backend.text.telegram_monitor_service_update_telegram_monitor_task_group_001'),
                    _telegram_monitor_group_title(before_group, telegram_task_group_id),
                    _telegram_monitor_group_title(group, telegram_task_group_id),
                )
            )
        if before_group.get("telegram_task_group_collapsed") != group.get("telegram_task_group_collapsed"):
            changes.append(
                _telegram_monitor_log_change(
                    fi18n('ui.backend.text.telegram_monitor_service_update_telegram_monitor_task_group_002'),
                    _telegram_monitor_log_bool(before_group.get("telegram_task_group_collapsed"), fi18n('ui.backend.text.module_position_stats_update_section_collapsed_001'), fi18n('ui.backend.text.module_position_stats_update_section_collapsed_002')),
                    _telegram_monitor_log_bool(group.get("telegram_task_group_collapsed"), fi18n('ui.backend.text.module_position_stats_update_section_collapsed_001'), fi18n('ui.backend.text.module_position_stats_update_section_collapsed_002')),
                )
            )
        if before_default_group_id != after_default_group_id:
            changes.append(
                _telegram_monitor_log_change(
                    fi18n('ui.backend.text.telegram_monitor_service_update_telegram_monitor_task_group_003'),
                    _telegram_monitor_group_label_by_id(before_default_group_id),
                    _telegram_monitor_group_label_by_id(after_default_group_id),
                )
            )
        if (
            before_group.get("telegram_task_group_collapsed") != group.get("telegram_task_group_collapsed")
            and before_group.get("telegram_task_group_title") == group.get("telegram_task_group_title")
            and before_default_group_id == after_default_group_id
        ):
            group_log_message = (
                fi18n('ui.backend.text.telegram_monitor_service_update_telegram_monitor_task_group_004', {'p0': str(_telegram_monitor_group_title(group, telegram_task_group_id)), 'p1': str(_telegram_monitor_log_bool(before_group.get('telegram_task_group_collapsed'), fi18n('ui.backend.text.module_position_stats_update_section_collapsed_001'), fi18n('ui.backend.text.module_position_stats_update_section_collapsed_002'))), 'p2': str(_telegram_monitor_log_bool(group.get('telegram_task_group_collapsed'), fi18n('ui.backend.text.module_position_stats_update_section_collapsed_001'), fi18n('ui.backend.text.module_position_stats_update_section_collapsed_002')))})
            )
        elif before_group.get("telegram_task_group_title") != group.get("telegram_task_group_title") and len(changes) == 1:
            group_log_message = (
                fi18n('ui.backend.text.telegram_monitor_service_update_telegram_monitor_task_group_005', {'p0': str(_telegram_monitor_log_text(before_group.get('telegram_task_group_title'))), 'p1': str(_telegram_monitor_log_text(group.get('telegram_task_group_title')))})
            )
        elif before_default_group_id != after_default_group_id and len(changes) == 1:
            group_log_message = (
                fi18n('ui.backend.text.telegram_monitor_service_update_telegram_monitor_task_group_006', {'p0': str(_telegram_monitor_group_label_by_id(before_default_group_id)), 'p1': str(_telegram_monitor_group_label_by_id(after_default_group_id))})
            )
        else:
            group_log_message = _telegram_monitor_log_join([
                fi18n('ui.backend.text.telegram_monitor_service_update_telegram_monitor_task_group_007', {'p0': str(_telegram_monitor_group_title(group, telegram_task_group_id))}),
                fi18n('ui.backend.text.module_plan_summarize_tray_update_actions_001').join(changes) if changes else fi18n('ui.backend.text.telegram_monitor_service_update_telegram_account_002'),
            ])
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_TASK_GROUP,
            group_log_message,
        )
        return {
            "status": "ok",
            "task_group": group,
            "task_groups": telegram_monitor_store.list_telegram_monitor_task_groups(),
            "default_task_group_id": telegram_monitor_store.get_telegram_monitor_default_task_group_id(),
        }

    def delete_telegram_monitor_task_group(self, telegram_task_group_id: str) -> Dict[str, Any]:
        before_default_group_id = telegram_monitor_store.get_telegram_monitor_default_task_group_id()
        group = telegram_monitor_store.delete_telegram_monitor_task_group(telegram_task_group_id)
        moved_task_ids = [
            normalize_telegram_monitor_id(item)
            for item in group.get("telegram_task_group_task_ids") or []
            if normalize_telegram_monitor_id(item)
        ]
        delete_group_parts = [fi18n('ui.backend.text.telegram_monitor_service_delete_telegram_monitor_task_group_001', {'p0': str(_telegram_monitor_group_title(group, telegram_task_group_id))})]
        if moved_task_ids:
            delete_group_parts.append(fi18n('ui.backend.text.telegram_monitor_service_delete_telegram_monitor_task_group_002', {'p0': str(len(moved_task_ids)), 'p1': str(_telegram_monitor_group_label_by_id(before_default_group_id))}))
            delete_group_parts.append(fi18n('ui.backend.text.telegram_monitor_service_delete_telegram_monitor_task_group_003', {'p0': str(_telegram_monitor_log_list(moved_task_ids))}))
        telegram_monitor_log(TELEGRAM_MONITOR_LOG_TAG_TASK_GROUP, _telegram_monitor_log_join(delete_group_parts))
        return {
            "status": "ok",
            "task_group": group,
            "task_groups": telegram_monitor_store.list_telegram_monitor_task_groups(),
            "default_task_group_id": telegram_monitor_store.get_telegram_monitor_default_task_group_id(),
        }

    def save_telegram_monitor_task_group_layout(self, payload: Any) -> Dict[str, Any]:
        before_groups = telegram_monitor_store.list_telegram_monitor_task_groups()
        result = telegram_monitor_store.save_telegram_monitor_task_group_layout(_telegram_monitor_model_dict(payload))
        after_groups = result.get("task_groups") if isinstance(result.get("task_groups"), list) else []
        layout_logs = _telegram_monitor_layout_logs(before_groups, after_groups)
        if layout_logs:
            for log_message in layout_logs:
                telegram_monitor_log(TELEGRAM_MONITOR_LOG_TAG_TASK_GROUP, log_message)
        return {"status": "ok", **result}

    def list_telegram_monitor_events(self, telegram_monitor_task_id: str = "", limit: int = 200) -> List[Dict[str, Any]]:
        return telegram_monitor_store.list_telegram_monitor_events(
            telegram_monitor_task_id=telegram_monitor_task_id,
            limit=limit,
        )

    async def _append_telegram_monitor_chat_record(
        self,
        *,
        telegram_task: Dict[str, Any],
        telegram_event: Dict[str, Any],
    ) -> None:
        has_downloaded_file = bool(
            telegram_task.get("telegram_enable_media")
            and str(telegram_event.get("telegram_media_path") or "").strip()
        )
        if not bool(telegram_task.get("telegram_enable_message_record")) and not has_downloaded_file:
            return
        task_id = str(telegram_task.get("telegram_monitor_task_id") or "").strip()
        if not task_id:
            return
        target_card = telegram_monitor_store.get_telegram_monitor_card(telegram_task.get("telegram_target_card_id"))
        sender_card = telegram_monitor_store.get_telegram_monitor_card(telegram_task.get("telegram_sender_card_id"))
        sender_match_mode = str(telegram_task.get("telegram_sender_match_mode") or "any").strip()
        task_display_label = _telegram_monitor_task_display_label(telegram_task, task_id)
        record = {
            "telegram_record_id": str(telegram_event.get("telegram_event_id") or ""),
            "telegram_monitor_task_id": task_id,
            "telegram_task_alias": str(telegram_task.get("telegram_task_alias") or "").strip(),
            "telegram_task_display_label": task_display_label,
            "telegram_account_id": str(telegram_event.get("telegram_account_id") or ""),
            "telegram_target_kind": str(telegram_task.get("telegram_target_kind") or ""),
            "telegram_target_card_id": str(telegram_task.get("telegram_target_card_id") or ""),
            "telegram_target_display_name": _telegram_monitor_card_display_name(
                target_card,
                telegram_event.get("telegram_chat_id"),
            ),
            "telegram_sender_card_id": str(telegram_task.get("telegram_sender_card_id") or ""),
            "telegram_sender_display_name": _telegram_monitor_card_display_name(
                sender_card,
                telegram_event.get("telegram_sender_id"),
            ),
            "telegram_sender_match_mode": sender_match_mode,
            "telegram_chat_id": telegram_event.get("telegram_chat_id"),
            "telegram_sender_id": telegram_event.get("telegram_sender_id"),
            "telegram_topic_id": telegram_event.get("telegram_topic_id"),
            "telegram_message_id": telegram_event.get("telegram_message_id"),
            "telegram_text": str(telegram_event.get("telegram_text") or ""),
            "telegram_media_kind": str(telegram_event.get("telegram_media_kind") or ""),
            "telegram_media_path": str(telegram_event.get("telegram_media_path") or ""),
            "telegram_keyword": str(telegram_event.get("telegram_keyword") or ""),
            "received_at": str(telegram_event.get("received_at") or telegram_monitor_utc_now_iso()),
            "created_at": telegram_monitor_utc_now_iso(),
        }
        record["telegram_record_object_key"] = _telegram_monitor_chat_record_object_key(record)
        await asyncio.to_thread(self._append_chat_record, record)

    def _append_chat_record(self, record: Dict[str, Any]) -> None:
        with self.telegram_chat_record_lock:
            path = _telegram_monitor_record_media_path(record)
            limit = self._read_telegram_monitor_chat_record_settings_locked()["max_records"]
            self._finish_chat_record_prune(*self._chat_archive.append(record, [path] if path else [], limit))

    def list_telegram_monitor_chat_records(self, telegram_account_id: str = "", limit: int = 500) -> Dict[str, Any]:
        normalized_account_id = str(telegram_account_id or "").strip()
        normalized_limit = max(1, min(int(limit or 500), 2000))
        tasks = telegram_monitor_store.list_telegram_monitor_tasks()
        task_map = {
            str(task.get("telegram_monitor_task_id") or "").strip(): task
            for task in tasks
            if str(task.get("telegram_monitor_task_id") or "").strip()
        }

        records: List[Dict[str, Any]] = []
        with self.telegram_chat_record_lock:
            for record in self._chat_archive.recent(normalized_account_id, normalized_limit):
                task_id = str(record.get("telegram_monitor_task_id") or "").strip()
                task = task_map.get(task_id)
                task_exists = isinstance(task, dict)
                task_display_label = (
                    _telegram_monitor_task_display_label(task, task_id)
                    if task_exists
                    else str(record.get("telegram_task_display_label") or record.get("telegram_task_alias") or task_id).strip()
                )
                media_metadata = _telegram_monitor_media_metadata(record.get("telegram_media_path"))
                enriched_record = {
                    **record,
                    "telegram_task_exists": task_exists,
                    "telegram_task_display_label": task_display_label or task_id,
                    "telegram_record_object_key": _telegram_monitor_chat_record_object_key(record),
                    **media_metadata,
                }
                records.append(enriched_record)
        return {
            "status": "ok",
            "records": records,
            "limit": normalized_limit,
            "storage_usage": self._telegram_monitor_chat_record_storage_usage_locked(),
        }

    def get_telegram_monitor_chat_record_settings(self) -> Dict[str, Any]:
        with self.telegram_chat_record_lock:
            settings = self._read_telegram_monitor_chat_record_settings_locked()
            return {"status": "ok", "settings": settings}

    def update_telegram_monitor_chat_record_settings(self, payload: Any) -> Dict[str, Any]:
        payload_dict = _telegram_monitor_model_dict(payload)
        with self.telegram_chat_record_lock:
            previous_settings = self._read_telegram_monitor_chat_record_settings_locked()
            previous_max_records = int(previous_settings.get("max_records") or 0)
            settings = {
                "max_records": _telegram_monitor_chat_record_max_records(payload_dict.get("max_records")),
                "updated_at": telegram_monitor_utc_now_iso(),
            }
            TELEGRAM_MONITOR_CHAT_RECORD_SETTINGS_PATH.write_text(
                json.dumps(settings, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            deleted_count = self._prune_telegram_monitor_chat_records_locked(settings["max_records"])
            telegram_monitor_log(
                TELEGRAM_MONITOR_LOG_TAG_CHAT,
                _telegram_monitor_log_join([
                    log_message('telegram_monitor_telegram_monitor_service.update_telegram_monitor_chat_record_settings_03'),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.update_telegram_monitor_chat_record_settings_02',
                        f"{previous_max_records}",
                        f"{settings['max_records']}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.update_telegram_monitor_chat_record_settings_01',
                        f"{deleted_count}",
                    ),
                ]),
            )
            return {"status": "ok", "settings": settings, "deleted_count": deleted_count}

    def clear_telegram_monitor_chat_records(self) -> Dict[str, Any]:
        with self.telegram_chat_record_lock:
            deleted_count, _ = self._chat_archive.delete()
            media_delete_result = self._delete_all_telegram_monitor_media_files_locked()
            telegram_monitor_log(
                TELEGRAM_MONITOR_LOG_TAG_CHAT,
                _telegram_monitor_log_join([
                    log_message('telegram_monitor_telegram_monitor_service.clear_telegram_monitor_chat_records_01'),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_03',
                        f"{deleted_count}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_02',
                        f"{media_delete_result.get('deleted_media_count')}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_01',
                        f"{media_delete_result.get('deleted_media_bytes')}",
                    ),
                ]),
            )
            return {
                "status": "ok",
                "deleted_count": deleted_count,
                **media_delete_result,
            }

    def delete_telegram_monitor_chat_record(self, telegram_record_id: str) -> Dict[str, Any]:
        normalized_record_id = str(telegram_record_id or "").strip()
        if not normalized_record_id:
            return {"status": "ok", "deleted_count": 0}
        with self.telegram_chat_record_lock:
            rewrite_result = self._delete_chat_records_locked(record_id=normalized_record_id)
            telegram_monitor_log(
                TELEGRAM_MONITOR_LOG_TAG_CHAT,
                _telegram_monitor_log_join([
                    log_message('telegram_monitor_telegram_monitor_service.delete_telegram_monitor_chat_record_01'),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_03',
                        f"{_telegram_monitor_log_text(normalized_record_id)}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.delete_all_telegram_monitor_media_files_locked_01',
                        f"{rewrite_result.get('deleted_count')}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_02',
                        f"{rewrite_result.get('deleted_media_count')}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_01',
                        f"{rewrite_result.get('deleted_media_bytes')}",
                    ),
                ]),
            )
            return {"status": "ok", **rewrite_result}

    def delete_telegram_monitor_chat_records_by_object(self, payload: Any) -> Dict[str, Any]:
        payload_dict = _telegram_monitor_model_dict(payload)
        object_key = str(payload_dict.get("object_key") or "").strip()
        telegram_account_id = str(payload_dict.get("telegram_account_id") or "").strip()
        if not object_key:
            return {"status": "ok", "deleted_count": 0}
        with self.telegram_chat_record_lock:
            rewrite_result = self._delete_chat_records_locked(object_key=object_key, account_id=telegram_account_id or None)
            telegram_monitor_log(
                TELEGRAM_MONITOR_LOG_TAG_CHAT,
                _telegram_monitor_log_join([
                    log_message('telegram_monitor_telegram_monitor_service.delete_telegram_monitor_chat_records_by_object_03'),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.delete_telegram_monitor_chat_records_by_object_02',
                        f"{_telegram_monitor_log_text(object_key)}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.delete_telegram_monitor_chat_records_by_object_01',
                        f"{_telegram_monitor_log_text(telegram_account_id, log_message('telegram_monitor_telegram_monitor_service.delete_telegram_monitor_chat_records_by_object_04'))}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.delete_all_telegram_monitor_media_files_locked_01',
                        f"{rewrite_result.get('deleted_count')}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_02',
                        f"{rewrite_result.get('deleted_media_count')}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_01',
                        f"{rewrite_result.get('deleted_media_bytes')}",
                    ),
                ]),
            )
            return {"status": "ok", **rewrite_result}

    def get_telegram_monitor_chat_record_file(self, telegram_record_id: str, purpose: str = "") -> Dict[str, Any]:
        normalized_record_id = str(telegram_record_id or "").strip()
        if not normalized_record_id:
            raise KeyError("telegram_chat_record_not_found")
        with self.telegram_chat_record_lock:
            record = self._chat_archive.find(normalized_record_id)
        if not record:
            raise KeyError("telegram_chat_record_not_found")
        media_path = _telegram_monitor_resolve_media_file(record.get("telegram_media_path"))
        if media_path is None:
            raise KeyError("telegram_chat_record_file_not_found")
        if str(purpose or "").strip().lower() == "download":
            media_metadata = _telegram_monitor_media_metadata(media_path)
            file_label = fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_trigger_log_message_001') if media_metadata.get("telegram_file_is_image") else fi18n('ui.backend.text.telegram_monitor_service_telegram_monitor_trigger_log_message_002')
            telegram_monitor_log(
                TELEGRAM_MONITOR_LOG_TAG_CHAT,
                _telegram_monitor_log_join([
                    log_message('telegram_monitor_telegram_monitor_service.get_telegram_monitor_chat_record_file_01', f"{file_label}"),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_02',
                        f"{_telegram_monitor_log_text(media_path.name)}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_03',
                        f"{_telegram_monitor_log_text(normalized_record_id)}",
                    ),
                ]),
            )
        return {
            "path": media_path,
            "filename": media_path.name,
            "media_type": _telegram_monitor_media_mime_type(media_path),
        }

    def open_telegram_monitor_chat_record_file_folder(self, telegram_record_id: str) -> Dict[str, Any]:
        file_info = self.get_telegram_monitor_chat_record_file(telegram_record_id)
        media_path = Path(file_info["path"])
        try:
            _telegram_monitor_open_file_folder(media_path)
        except Exception as exc:
            telegram_monitor_log(
                TELEGRAM_MONITOR_LOG_TAG_CHAT,
                _telegram_monitor_log_join([
                    log_message('telegram_monitor_telegram_monitor_service.open_telegram_monitor_chat_record_file_folder_01'),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_02',
                        f"{_telegram_monitor_log_text(media_path.name)}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.process_telegram_event_01',
                        f"{_telegram_monitor_log_text(exc)}",
                    ),
                ]),
            )
            raise
        return {
            "status": "ok",
            "filename": str(file_info.get("filename") or media_path.name),
        }

    def _read_telegram_monitor_chat_record_settings_locked(self) -> Dict[str, Any]:
        if TELEGRAM_MONITOR_CHAT_RECORD_SETTINGS_PATH.exists():
            settings = json.loads(TELEGRAM_MONITOR_CHAT_RECORD_SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(settings, dict):
                return {
                    "max_records": _telegram_monitor_chat_record_max_records(settings.get("max_records")),
                    "updated_at": str(settings.get("updated_at") or ""),
                }
        return {
            "max_records": TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS,
            "updated_at": "",
        }

    def _telegram_monitor_chat_record_storage_usage_locked(self) -> Dict[str, int]:
        record_bytes = self._chat_archive.size()
        media_bytes = _telegram_monitor_file_tree_size(TELEGRAM_MONITOR_MEDIA_DIR)
        return {
            "record_bytes": record_bytes,
            "media_bytes": media_bytes,
            "total_bytes": record_bytes + media_bytes,
        }

    def _delete_all_telegram_monitor_media_files_locked(self) -> Dict[str, int]:
        deleted_count = 0
        deleted_bytes = 0
        TELEGRAM_MONITOR_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        for path in sorted(TELEGRAM_MONITOR_MEDIA_DIR.rglob("*"), key=lambda item: len(item.parts), reverse=True):
            try:
                if path.is_file():
                    file_size = path.stat().st_size
                    path.unlink()
                    deleted_count += 1
                    deleted_bytes += file_size
                elif path.is_dir() and path != TELEGRAM_MONITOR_MEDIA_DIR:
                    path.rmdir()
            except OSError as exc:
                telegram_monitor_log(
                    TELEGRAM_MONITOR_LOG_TAG_CHAT,
                    _telegram_monitor_log_join([
                        log_message('telegram_monitor_telegram_monitor_service.delete_all_telegram_monitor_media_files_locked_04'),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.delete_all_telegram_monitor_media_files_locked_03',
                            f"{_telegram_monitor_log_text(path)}",
                        ),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.process_telegram_event_01',
                            f"{_telegram_monitor_log_text(exc)}",
                        ),
                    ]),
                )
        if deleted_count > 0:
            telegram_monitor_log(
                TELEGRAM_MONITOR_LOG_TAG_CHAT,
                _telegram_monitor_log_join([
                    log_message('telegram_monitor_telegram_monitor_service.delete_all_telegram_monitor_media_files_locked_02'),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.delete_all_telegram_monitor_media_files_locked_01',
                        f"{deleted_count}",
                    ),
                    log_message(
                        'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_01',
                        f"{deleted_bytes}",
                    ),
                ]),
            )
        return {"deleted_media_count": deleted_count, "deleted_media_bytes": deleted_bytes}

    def _delete_chat_records_locked(self, **filters) -> Dict[str, int]:
        count, paths = self._chat_archive.delete(**filters)
        return {"deleted_count": count, **delete_unused_attachments(paths, TELEGRAM_MONITOR_MEDIA_DIR)}

    def _prune_telegram_monitor_chat_records_locked(self, max_records: int) -> int:
        return self._finish_chat_record_prune(*self._chat_archive.prune(max_records))

    def _finish_chat_record_prune(self, overflow_count: int, paths: List[str]) -> int:
        if not overflow_count:
            return 0
        media_delete_result = delete_unused_attachments(paths, TELEGRAM_MONITOR_MEDIA_DIR)
        telegram_monitor_log(
            TELEGRAM_MONITOR_LOG_TAG_CHAT,
            _telegram_monitor_log_join([
                log_message('telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_04'),
                log_message(
                    'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_03',
                    f"{overflow_count}",
                ),
                log_message(
                    'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_02',
                    f"{media_delete_result.get('deleted_media_count')}",
                ),
                log_message(
                    'telegram_monitor_telegram_monitor_service.prune_telegram_monitor_chat_records_locked_01',
                    f"{media_delete_result.get('deleted_media_bytes')}",
                ),
            ]),
        )
        return overflow_count

    async def process_telegram_event(self, telegram_account_id: str, event: Any) -> None:
        telegram_tasks = telegram_monitor_store.list_telegram_monitor_tasks()
        telegram_global_keywords = telegram_monitor_store.get_telegram_monitor_global_keywords()
        for telegram_task in telegram_tasks:
            telegram_event = await self._match_telegram_task_event(
                telegram_account_id=telegram_account_id,
                telegram_task=telegram_task,
                telegram_global_keywords=telegram_global_keywords,
                event=event,
            )
            if not telegram_event:
                continue
            telegram_monitor_log(
                _telegram_monitor_task_tag(telegram_event.get("telegram_monitor_task_id")),
                _telegram_monitor_trigger_log_message(telegram_task, telegram_event),
            )
            telegram_monitor_store.add_telegram_monitor_event(telegram_event)
            try:
                await self._append_telegram_monitor_chat_record(
                    telegram_task=telegram_task,
                    telegram_event=telegram_event,
                )
            except Exception as exc:
                telegram_monitor_log(
                    _telegram_monitor_task_tag(telegram_task.get("telegram_monitor_task_id")),
                    _telegram_monitor_log_join([
                        log_message('telegram_monitor_telegram_monitor_service.process_telegram_event_04'),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.process_telegram_event_03',
                            f"{_telegram_monitor_log_text(telegram_task.get('telegram_monitor_task_id'))}",
                        ),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.process_telegram_event_02',
                            f"{_telegram_monitor_log_text(telegram_event.get('telegram_message_id'))}",
                        ),
                        log_message(
                            'telegram_monitor_telegram_monitor_service.process_telegram_event_01',
                            f"{_telegram_monitor_log_text(exc)}",
                        ),
                    ]),
                )
            await dispatch_telegram_monitor_event(telegram_event)

    async def _match_telegram_task_event(
        self,
        *,
        telegram_account_id: str,
        telegram_task: Dict[str, Any],
        telegram_global_keywords: Dict[str, Any],
        event: Any,
    ) -> Optional[Dict[str, Any]]:
        if not telegram_task.get("enabled"):
            return None
        task_account_id = normalize_telegram_monitor_id(telegram_task.get("telegram_account_id"))
        event_account_id = normalize_telegram_monitor_id(telegram_account_id)
        if not task_account_id or task_account_id != event_account_id:
            return None

        chat_id = getattr(event, "chat_id", None)
        sender_id = getattr(event, "sender_id", None)
        is_private = bool(getattr(event, "is_private", False))
        if int(telegram_task.get("telegram_chat_id") or 0) != int(chat_id or 0):
            return None

        message = getattr(event, "message", None)
        from_id = getattr(message, "from_id", None)
        peer_id = getattr(message, "peer_id", None)
        is_anonymous_message = (not is_private) and (
            isinstance(from_id, types.PeerChannel)
            or (from_id is None and sender_id is None and isinstance(peer_id, types.PeerChannel))
        )
        is_channel_broadcast = bool(getattr(message, "post", False)) or (
            bool(getattr(event, "is_channel", False))
            and not bool(getattr(event, "is_group", False))
            and is_anonymous_message
        )
        topic_id = _telegram_monitor_message_topic_id(telegram_task, message, is_private)

        sender_match_mode = str(telegram_task.get("telegram_sender_match_mode") or "any").strip().lower()
        if sender_match_mode not in TELEGRAM_MONITOR_SENDER_MATCH_MODES:
            return None
        if sender_match_mode == "anonymous":
            if not is_anonymous_message:
                return None
        elif sender_match_mode == "channel_broadcast":
            if not is_channel_broadcast:
                return None
        elif sender_match_mode == "sender":
            target_sender_id = telegram_task.get("telegram_sender_id")
            if target_sender_id is None or int(target_sender_id) != int(sender_id or 0):
                return None

        topic_ids = telegram_task.get("telegram_topic_ids") or []
        topic_match_mode = str(telegram_task.get("telegram_topic_match_mode") or "selected").strip().lower()
        target_kind = str(telegram_task.get("telegram_target_kind") or "").strip().lower()
        if not is_private and target_kind == "group" and topic_match_mode != "all":
            if topic_ids:
                if topic_id is None or int(topic_id) not in [int(item) for item in topic_ids]:
                    return None
            elif topic_id is not None:
                return None

        raw_text = _telegram_monitor_safe_event_text(getattr(event, "text", "") or getattr(message, "message", ""))
        keyword_mode = str(telegram_task.get("telegram_keyword_mode") or "off").strip().lower()
        telegram_keywords: List[str] = []
        telegram_negative_keywords: List[str] = []
        if keyword_mode == "on":
            telegram_keywords = list(telegram_task.get("telegram_keywords") or [])
            telegram_negative_keywords = list(telegram_task.get("telegram_negative_keywords") or [])
        if bool(telegram_task.get("telegram_use_global_keywords", True)):
            if keyword_mode == "on":
                telegram_keywords.extend(telegram_global_keywords.get("whitelist_keywords") or [])
                telegram_negative_keywords.extend(telegram_global_keywords.get("blacklist_keywords") or [])
        keyword_result = _telegram_monitor_match_keywords(
            telegram_text=raw_text,
            telegram_keywords=telegram_keywords,
            telegram_negative_keywords=telegram_negative_keywords,
            telegram_enable_keyword=keyword_mode == "on",
        )
        if not keyword_result.get("matched"):
            return None

        task_id = str(telegram_task.get("telegram_monitor_task_id") or "").strip()
        cooldown_seconds = float(telegram_task.get("telegram_trigger_cool_down_seconds") or 0.0)
        if cooldown_seconds > 0:
            loop_time = asyncio.get_running_loop().time()
            last_time = self.telegram_last_trigger_monotonic.get(task_id)
            if last_time is not None and loop_time - last_time < cooldown_seconds:
                return None
            self.telegram_last_trigger_monotonic[task_id] = loop_time

        media_path = ""
        media_kind = ""
        if getattr(event, "media", None):
            media_kind = type(getattr(event, "media")).__name__
            if bool(telegram_task.get("telegram_enable_media")):
                media_dir = build_telegram_monitor_media_dir(task_id)
                try:
                    downloaded_path = await event.download_media(file=str(media_dir))
                    media_path = str(downloaded_path or "")
                except Exception as exc:
                    media_path = ""
                    media_kind = f"{media_kind}:download_failed:{exc}"

        message_id = getattr(event, "id", None) or getattr(message, "id", None)
        received_at = telegram_monitor_utc_now_iso()
        return {
            "telegram_monitor_task_id": task_id,
            "telegram_account_id": telegram_account_id,
            "telegram_chat_id": chat_id,
            "telegram_sender_id": sender_id,
            "telegram_topic_id": topic_id,
            "telegram_message_id": message_id,
            "telegram_text": raw_text,
            "telegram_media_kind": media_kind,
            "telegram_media_path": media_path,
            "telegram_keyword": keyword_result.get("keyword") or "",
            "telegram_matched_keywords": keyword_result.get("keywords") or [],
            "telegram_is_private": is_private,
            "telegram_is_anonymous": is_anonymous_message,
            "telegram_is_channel_broadcast": is_channel_broadcast,
            "telegram_sender_match_mode": sender_match_mode,
            "received_at": received_at,
            "telegram_event_id": f"{task_id}_{_telegram_event_utc_now_compact()}",
        }


telegram_monitor_service = TelegramMonitorService()
