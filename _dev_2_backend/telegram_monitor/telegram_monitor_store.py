"""Persistent storage for the Telegram monitor."""

from __future__ import annotations
from main_modules.monitor_task_group_titles import next_task_group_title, task_group_title_identity
from main_app.atomic_json import write_json_atomically
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_app.monitor_credentials import MonitorCredentialError


from copy import deepcopy
from datetime import datetime, timezone
import json
import re
from main_modules.module_id_pool import IdPool
import threading
from typing import Any, Dict, List, Optional

from telegram_monitor.telegram_monitor_crypto import telegram_monitor_credentials
from telegram_monitor.telegram_monitor_id import (
    generate_telegram_account_id,
    is_telegram_monitor_task_id,
    normalize_telegram_monitor_id,
)
from telegram_monitor.telegram_monitor_paths import (
    TELEGRAM_MONITOR_DATA_PATH,
    list_telegram_monitor_card_avatar_files,
    ensure_telegram_monitor_dirs,
)


TELEGRAM_MONITOR_DATA_VERSION = 4
TELEGRAM_MONITOR_EVENT_LIMIT = 2000
TELEGRAM_MONITOR_SENDER_MATCH_MODES = {"any", "sender", "anonymous", "channel_broadcast"}
TELEGRAM_MONITOR_CARD_TYPES = {"group", "channel", "private_chat"}
TELEGRAM_MONITOR_TARGET_KINDS = {"private_chat", "group", "channel"}
TELEGRAM_MONITOR_KEYWORD_MODES = {"off", "on"}
TELEGRAM_MONITOR_TOPIC_MATCH_MODES = {"all", "selected"}
TELEGRAM_MONITOR_DEFAULT_TASK_GROUP_ID = "telegram_task_group_default"



def telegram_monitor_utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _telegram_monitor_empty_payload() -> Dict[str, Any]:
    return {
        "version": TELEGRAM_MONITOR_DATA_VERSION,
        "telegram_accounts": {},
        "telegram_account_layout_rows": [],
        "telegram_monitor_cards": {
            "groups": {},
            "channels": {},
            "private_chats": {},
        },
        "telegram_monitor_tasks": {},
        "telegram_monitor_global_keywords": _telegram_monitor_empty_global_keywords(),
        "telegram_monitor_task_groups": [_telegram_monitor_default_task_group()],
        "telegram_monitor_default_task_group_id": TELEGRAM_MONITOR_DEFAULT_TASK_GROUP_ID,
        "telegram_monitor_events": [],
        "telegram_monitor_service_state": {
            "runtime_enabled": False,
            "updated_at": telegram_monitor_utc_now_iso(),
        },
        "telegram_monitor_log_settings": {
            "record_enabled": True,
            "transport_enabled": True,
            "updated_at": telegram_monitor_utc_now_iso(),
        },
    }


def _telegram_monitor_empty_global_keywords() -> Dict[str, Any]:
    return {
        "blacklist_text": "",
        "blacklist_keywords": [],
        "whitelist_text": "",
        "whitelist_keywords": [],
        "updated_at": telegram_monitor_utc_now_iso(),
    }


def _telegram_monitor_default_task_group() -> Dict[str, Any]:
    now = telegram_monitor_utc_now_iso()
    return {
        "telegram_task_group_id": TELEGRAM_MONITOR_DEFAULT_TASK_GROUP_ID,
        "telegram_task_group_title": fi18n('ui.backend.text.telegram_monitor_store_telegram_monitor_default_task_group_001'),
        "telegram_task_group_collapsed": False,
        "telegram_task_group_task_ids": [],
        "created_at": now,
        "updated_at": now,
    }


def _telegram_monitor_task_group_title_key(title: Any) -> str:
    return task_group_title_identity(title)


def _telegram_monitor_next_task_group_title(groups: List[Dict[str, Any]]) -> str:
    return next_task_group_title(group.get("telegram_task_group_title") for group in groups)


def _telegram_monitor_unique_task_group_title(
    title: Any,
    groups: List[Dict[str, Any]],
    exclude_group_id: str = "",
) -> str:
    base_title = str(title or "").strip() or _telegram_monitor_next_task_group_title(groups)
    existing_title_keys = {
        _telegram_monitor_task_group_title_key(group.get("telegram_task_group_title"))
        for group in groups
        if str(group.get("telegram_task_group_id") or "").strip() != str(exclude_group_id or "").strip()
    }
    if _telegram_monitor_task_group_title_key(base_title) not in existing_title_keys:
        return base_title
    suffix_index = 1
    while True:
        candidate = f"{base_title}({suffix_index})"
        if _telegram_monitor_task_group_title_key(candidate) not in existing_title_keys:
            return candidate
        suffix_index += 1


def _telegram_monitor_mask_secret(secret_value: str) -> str:
    text = str(secret_value or "")
    if not text:
        return ""
    if len(text) <= 8:
        return "*" * len(text)
    return f"{text[:4]}***{text[-4:]}"


def _telegram_monitor_keyword_expression_terms(raw_value: Any) -> List[str]:
    text = str(raw_value or "").strip()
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


def _telegram_monitor_normalize_keyword_expression(raw_value: Any) -> str:
    return "+".join(term.replace("+", "\\+") for term in _telegram_monitor_keyword_expression_terms(raw_value))


def _telegram_monitor_clean_text_list(raw_values: Any) -> List[str]:
    if not isinstance(raw_values, list):
        return []
    return [
        normalized
        for item in raw_values
        if (normalized := _telegram_monitor_normalize_keyword_expression(item))
    ]


def _telegram_monitor_clean_keyword_text(raw_value: Any) -> str:
    if raw_value is None:
        return ""
    return str(raw_value).replace("\r\n", "\n").replace("\r", "\n")


def _telegram_monitor_normalize_global_keywords(payload: Any, *, updated_at: str = "") -> Dict[str, Any]:
    source = payload if isinstance(payload, dict) else {}
    return {
        "blacklist_text": _telegram_monitor_clean_keyword_text(source.get("blacklist_text")),
        "blacklist_keywords": _telegram_monitor_clean_text_list(source.get("blacklist_keywords")),
        "whitelist_text": _telegram_monitor_clean_keyword_text(source.get("whitelist_text")),
        "whitelist_keywords": _telegram_monitor_clean_text_list(source.get("whitelist_keywords")),
        "updated_at": str(updated_at or source.get("updated_at") or ""),
    }


def _telegram_monitor_clean_int_list(raw_values: Any) -> List[int]:
    if not isinstance(raw_values, list):
        return []
    result: List[int] = []
    for item in raw_values:
        try:
            result.append(int(item))
        except (TypeError, ValueError):
            continue
    return result


def _telegram_monitor_sender_match_mode(payload: Dict[str, Any]) -> str:
    raw_mode = str(payload.get("telegram_sender_match_mode") or "").strip().lower()
    if raw_mode in TELEGRAM_MONITOR_SENDER_MATCH_MODES:
        return raw_mode
    if bool(payload.get("telegram_is_anonymous")):
        return "anonymous"
    if payload.get("telegram_sender_id") not in [None, ""]:
        return "sender"
    return "any"


def _telegram_monitor_card_bucket(card_type: str) -> str:
    normalized_type = str(card_type or "").strip().lower()
    if normalized_type in {"group", "groups"}:
        return "groups"
    if normalized_type in {"channel", "channels"}:
        return "channels"
    if normalized_type in {"private_chat", "private_chats", "private", "user", "users"}:
        return "private_chats"
    raise ValueError("telegram_monitor_card_type_invalid")


def _telegram_monitor_card_type_from_bucket(bucket: str) -> str:
    if bucket == "groups":
        return "group"
    if bucket == "channels":
        return "channel"
    return "private_chat"


def _telegram_monitor_safe_card_id_part(raw_value: Any) -> str:
    text = str(raw_value or "").strip().lower()
    safe = "".join(ch if ch.isalnum() else "_" for ch in text)
    return safe.strip("_") or "unknown"


def _telegram_monitor_card_id(card_type: str, official_id: Any) -> str:
    return f"telegram_card_{card_type}_{_telegram_monitor_safe_card_id_part(official_id)}"


def _telegram_monitor_card_avatar_available(card: Dict[str, Any]) -> bool:
    avatar_mime = str(card.get("telegram_avatar_mime") or "").strip()
    avatar_extension = str(card.get("telegram_avatar_extension") or "").strip()
    if not avatar_mime or not avatar_extension or not str(card.get("telegram_avatar_updated_at") or "").strip():
        return False
    avatar_files = list_telegram_monitor_card_avatar_files(card.get("telegram_card_id"))
    avatar_file = next((path for path in avatar_files if path.suffix.lower().lstrip(".") == avatar_extension), None)
    return bool(avatar_file is not None and avatar_file.exists())


def _telegram_monitor_int_or_none(raw_value: Any) -> Optional[int]:
    if raw_value in [None, ""]:
        return None
    try:
        return int(raw_value)
    except (TypeError, ValueError):
        return None


def _telegram_monitor_normalize_task_group_id(raw_value: Any) -> str:
    text = str(raw_value or "").strip()
    safe = "".join(ch for ch in text if ch.isalnum() or ch in {"_", "-"})
    return safe



def _telegram_monitor_target_kind(payload: Dict[str, Any]) -> str:
    raw_kind = str(payload.get("telegram_target_kind") or "").strip().lower()
    return raw_kind if raw_kind in TELEGRAM_MONITOR_TARGET_KINDS else "private_chat"


def _telegram_monitor_keyword_mode(payload: Dict[str, Any]) -> str:
    raw_mode = str(payload.get("telegram_keyword_mode") or "").strip().lower()
    if raw_mode in TELEGRAM_MONITOR_KEYWORD_MODES:
        return raw_mode
    return "off"


def _telegram_monitor_topic_match_mode(payload: Dict[str, Any]) -> str:
    raw_mode = str(payload.get("telegram_topic_match_mode") or "").strip().lower()
    if raw_mode in TELEGRAM_MONITOR_TOPIC_MATCH_MODES:
        return raw_mode
    return "selected" if _telegram_monitor_clean_int_list(payload.get("telegram_topic_ids")) else "all"


def _telegram_monitor_clean_topic_rows(raw_values: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw_values, list):
        return []
    rows: List[Dict[str, Any]] = []
    used_ids = set()
    for raw_topic in raw_values:
        if not isinstance(raw_topic, dict):
            continue
        topic_id = _telegram_monitor_int_or_none(raw_topic.get("topic_id") or raw_topic.get("topicId"))
        if topic_id is None or topic_id in used_ids:
            continue
        used_ids.add(topic_id)
        rows.append({
            "topic_id": topic_id,
            "name": str(raw_topic.get("name") or raw_topic.get("title") or topic_id).strip(),
        })
    return rows


class TelegramMonitorStore:
    def __init__(self) -> None:
        self.telegram_store_lock = threading.RLock()
        ensure_telegram_monitor_dirs()
        self.telegram_payload = self._load_telegram_payload()
        self.id_pools = {
            "task": IdPool("telegram_task", suffix="m", occupied=self.telegram_payload["telegram_monitor_tasks"]),
            "group": IdPool("telegram_group", length=8, prefix="telegram_task_group_", alphabet="0123456789abcdef", occupied=(group["telegram_task_group_id"] for group in self.telegram_payload["telegram_monitor_task_groups"])),
        }

    def _load_telegram_payload(self) -> Dict[str, Any]:
        try:
            raw_payload = json.loads(TELEGRAM_MONITOR_DATA_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            if getattr(self, "telegram_payload", {}).get("telegram_accounts"):
                raise MonitorCredentialError("monitor_credentials_storage_changed") from None
            return _telegram_monitor_empty_payload()
        if not isinstance(raw_payload, dict) or raw_payload.get("version") != TELEGRAM_MONITOR_DATA_VERSION:
            raise RuntimeError("telegram_monitor_data_version_invalid")
        return raw_payload

    def _write_telegram_payload_locked(self) -> None:
        ensure_telegram_monitor_dirs()
        write_json_atomically(TELEGRAM_MONITOR_DATA_PATH, self.telegram_payload)

    def reload_telegram_payload(self) -> Dict[str, Any]:
        with self.telegram_store_lock:
            self.telegram_payload = self._load_telegram_payload()
            self.id_pools["task"].seed(self.telegram_payload["telegram_monitor_tasks"], refill=False)
            self.id_pools["group"].seed((group["telegram_task_group_id"] for group in self.telegram_payload["telegram_monitor_task_groups"]), refill=False)
            return deepcopy(self.telegram_payload)

    def load_telegram_runtime_accounts(self) -> list[tuple[dict, str]]:
        return telegram_monitor_credentials.read_accounts(self.reload_telegram_payload())

    def list_telegram_accounts(self) -> List[Dict[str, Any]]:
        with self.telegram_store_lock:
            return [
                self._telegram_account_public_snapshot(account)
                for account in self.telegram_payload["telegram_accounts"].values()
            ]

    def list_telegram_account_layout_rows(self) -> List[Dict[str, Any]]:
        with self.telegram_store_lock:
            return deepcopy(self.telegram_payload["telegram_account_layout_rows"])

    def get_telegram_account(self, telegram_account_id: str) -> Optional[Dict[str, Any]]:
        normalized_id = normalize_telegram_monitor_id(telegram_account_id)
        with self.telegram_store_lock:
            account = self.telegram_payload["telegram_accounts"].get(normalized_id)
            return deepcopy(account) if isinstance(account, dict) else None

    def get_telegram_account_public_snapshot(self, telegram_account_id: str) -> Optional[Dict[str, Any]]:
        normalized_id = normalize_telegram_monitor_id(telegram_account_id)
        with self.telegram_store_lock:
            account = self.telegram_payload["telegram_accounts"].get(normalized_id)
            return self._telegram_account_public_snapshot(account) if isinstance(account, dict) else None

    def get_telegram_account_api_hash(self, telegram_account: Dict[str, Any]) -> str:
        return telegram_monitor_credentials.decrypt(telegram_account.get("encrypted_api_hash"))

    def _telegram_account_public_snapshot(self, telegram_account: Dict[str, Any]) -> Dict[str, Any]:
        account = deepcopy(telegram_account)
        api_hash = telegram_monitor_credentials.decrypt(account.get("encrypted_api_hash"))
        account.pop("encrypted_api_hash", None)
        account["api_hash_masked"] = _telegram_monitor_mask_secret(api_hash)
        return account

    def _replace_telegram_account_id_locked(self, state: dict, previous_account_id: str, next_account_id: str) -> None:
        if previous_account_id == next_account_id:
            return
        for row in state["telegram_account_layout_rows"]:
            row["items"] = [
                next_account_id if normalize_telegram_monitor_id(item) == previous_account_id else item
                for item in row.get("items") or []
            ]
        for bucket in state["telegram_monitor_cards"].values():
            for card in bucket.values():
                if normalize_telegram_monitor_id(card.get("telegram_account_id")) == previous_account_id:
                    card["telegram_account_id"] = next_account_id
        for task in state["telegram_monitor_tasks"].values():
            if normalize_telegram_monitor_id(task.get("telegram_account_id")) == previous_account_id:
                task["telegram_account_id"] = next_account_id

    def create_telegram_account(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.telegram_store_lock:
            telegram_account_id = generate_telegram_account_id(self.telegram_payload["telegram_accounts"].keys())
            now = telegram_monitor_utc_now_iso()
            telegram_account = {
                "telegram_account_id": telegram_account_id,
                "api_id": int(payload.get("api_id") or 0),
                "encrypted_api_hash": telegram_monitor_credentials.encrypt(
                    payload.get("api_hash"), self.telegram_payload, self._load_telegram_payload,
                ),
                "phone": str(payload.get("phone") or "").strip(),
                "label": str(payload.get("label") or "").strip(),
                "enabled": bool(payload.get("enabled", True)),
                "proxy": self._normalize_telegram_proxy(payload.get("proxy")),
                "authorized": False,
                "authorized_user_id": None,
                "authorized_username": "",
                "authorized_display_name": "",
                "created_at": now,
                "updated_at": now,
            }
            snapshot = self._telegram_account_public_snapshot(telegram_account)
            telegram_monitor_credentials.save_account(TELEGRAM_MONITOR_DATA_PATH, self.telegram_payload, telegram_account_id, telegram_account)
            return snapshot

    def delete_telegram_account(self, telegram_account_id: str) -> Dict[str, Any]:
        normalized_id = normalize_telegram_monitor_id(telegram_account_id)
        with self.telegram_store_lock:
            accounts = dict(self.telegram_payload["telegram_accounts"])
            removed = accounts.pop(normalized_id, None)
            if not isinstance(removed, dict):
                raise KeyError("telegram_account_not_found")
            snapshot = self._telegram_account_public_snapshot(removed)
            rows = [
                {
                    **row,
                    "items": [
                        item for item in row.get("items", [])
                        if normalize_telegram_monitor_id(item) != normalized_id
                    ],
                }
                for row in self.telegram_payload["telegram_account_layout_rows"]
                if isinstance(row, dict)
            ]
            telegram_monitor_credentials.save_state(TELEGRAM_MONITOR_DATA_PATH, self.telegram_payload, {
                "telegram_accounts": accounts, "telegram_account_layout_rows": rows,
            })
            return snapshot

    def save_telegram_account_layout_rows(self, rows: Any) -> List[Dict[str, Any]]:
        with self.telegram_store_lock:
            valid_account_ids = set(self.telegram_payload["telegram_accounts"].keys())
            normalized_rows: List[Dict[str, Any]] = []
            if isinstance(rows, list):
                for index, row in enumerate(rows):
                    if not isinstance(row, dict):
                        continue
                    row_id = str(row.get("id") or f"telegram-account-row-{index + 1}").strip()
                    items: List[str] = []
                    if isinstance(row.get("items"), list):
                        for item in row["items"]:
                            account_id = normalize_telegram_monitor_id(item)
                            if account_id and account_id in valid_account_ids and account_id not in items:
                                items.append(account_id)
                    normalized_rows.append({
                        "id": row_id or f"telegram-account-row-{index + 1}",
                        "items": items,
                        "align": "left",
                    })
            self.telegram_payload["telegram_account_layout_rows"] = normalized_rows
            self._write_telegram_payload_locked()
            return deepcopy(normalized_rows)

    def list_telegram_monitor_cards(self) -> Dict[str, List[Dict[str, Any]]]:
        with self.telegram_store_lock:
            cards_payload = self.telegram_payload["telegram_monitor_cards"]
            private_cards = [self._telegram_monitor_card_public_snapshot(card) for card in cards_payload["private_chats"].values()]
            return {
                "groups": [
                    self._telegram_monitor_card_public_snapshot(card)
                    for card in cards_payload["groups"].values()
                ],
                "channels": [
                    self._telegram_monitor_card_public_snapshot(card)
                    for card in cards_payload["channels"].values()
                ],
                "private_chats": private_cards,
                "bots": [],
            }

    def get_telegram_monitor_card(self, telegram_card_id: str) -> Optional[Dict[str, Any]]:
        normalized_card_id = str(telegram_card_id or "").strip()
        if not normalized_card_id:
            return None
        with self.telegram_store_lock:
            card = self._get_telegram_monitor_card_locked(normalized_card_id)
            return self._telegram_monitor_card_public_snapshot(card) if isinstance(card, dict) else None

    def _telegram_monitor_card_public_snapshot(self, card: Dict[str, Any]) -> Dict[str, Any]:
        snapshot = deepcopy(card)
        snapshot["telegram_avatar_available"] = _telegram_monitor_card_avatar_available(snapshot)
        return snapshot

    def _get_telegram_monitor_card_locked(self, telegram_card_id: str) -> Optional[Dict[str, Any]]:
        cards_payload = self.telegram_payload["telegram_monitor_cards"]
        for bucket in ("groups", "channels", "private_chats"):
            card = cards_payload[bucket].get(telegram_card_id)
            if isinstance(card, dict):
                return deepcopy(card)
        return None

    def upsert_telegram_monitor_card(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        requested_card_type = str(payload.get("card_type") or "").strip().lower()
        bucket = _telegram_monitor_card_bucket(requested_card_type)
        card_type = _telegram_monitor_card_type_from_bucket(bucket)
        source = payload.get("source") if isinstance(payload.get("source"), dict) else {}
        now = telegram_monitor_utc_now_iso()

        if card_type == "group":
            official_field = "chat_id"
            official_id = source.get("chat_id") or source.get("telegram_peer_id") or source.get("peer_id")
        elif card_type == "channel":
            official_field = "channel_id"
            official_id = source.get("channel_id") or source.get("id")
        else:
            official_field = "user_id"
            official_id = source.get("user_id") or source.get("id")

        official_id_text = str(official_id or "").strip()
        if not official_id_text:
            raise ValueError("telegram_monitor_card_official_id_required")

        peer_id = _telegram_monitor_int_or_none(
            source.get("telegram_peer_id") or source.get("peer_id") or source.get("chat_id") or official_id
        )
        original_name = str(source.get("name") or source.get("title") or official_id_text).strip()
        telegram_card_id = _telegram_monitor_card_id(card_type, official_id_text)

        with self.telegram_store_lock:
            cards_payload = self.telegram_payload["telegram_monitor_cards"]
            existing_card = cards_payload[bucket].get(telegram_card_id)
            created_at = (
                existing_card.get("created_at")
                if isinstance(existing_card, dict)
                else now
            )
            nickname = str(payload.get("nickname") or "").strip()
            if not nickname and isinstance(existing_card, dict):
                nickname = str(existing_card.get("telegram_card_nickname") or "").strip()
            if not nickname:
                nickname = original_name or official_id_text
            existing_avatar_mime = str(existing_card.get("telegram_avatar_mime") or "").strip() if isinstance(existing_card, dict) else ""
            existing_avatar_extension = str(existing_card.get("telegram_avatar_extension") or "").strip() if isinstance(existing_card, dict) else ""
            existing_avatar_updated_at = str(existing_card.get("telegram_avatar_updated_at") or "").strip() if isinstance(existing_card, dict) else ""

            card = {
                "telegram_card_id": telegram_card_id,
                "telegram_card_type": card_type,
                "telegram_account_id": normalize_telegram_monitor_id(payload.get("telegram_account_id")),
                "telegram_card_nickname": nickname,
                "telegram_object_name": original_name,
                "telegram_peer_id": peer_id,
                "telegram_official_id": official_id_text,
                "telegram_official_id_field": official_field,
                "telegram_chat_id": _telegram_monitor_int_or_none(source.get("chat_id")),
                "telegram_channel_id": _telegram_monitor_int_or_none(source.get("channel_id")),
                "telegram_user_id": _telegram_monitor_int_or_none(source.get("user_id")),
                "telegram_is_bot": bool(source.get("bot")),
                "telegram_avatar_mime": existing_avatar_mime,
                "telegram_avatar_extension": existing_avatar_extension,
                "telegram_avatar_updated_at": existing_avatar_updated_at,
                "telegram_topics": _telegram_monitor_clean_topic_rows(payload.get("topics")),
                "created_at": created_at,
                "updated_at": now,
            }
            cards_payload[bucket][telegram_card_id] = card
            self._write_telegram_payload_locked()
            return self._telegram_monitor_card_public_snapshot(card)

    def update_telegram_monitor_card(self, telegram_card_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        normalized_card_id = str(telegram_card_id or "").strip()
        nickname = str(payload.get("nickname") or "").strip()
        if not normalized_card_id:
            raise KeyError("telegram_monitor_card_not_found")
        with self.telegram_store_lock:
            cards_payload = self.telegram_payload["telegram_monitor_cards"]
            for bucket in ("groups", "channels", "private_chats"):
                card = cards_payload[bucket].get(normalized_card_id)
                if not isinstance(card, dict):
                    continue
                if nickname:
                    card["telegram_card_nickname"] = nickname
                card["updated_at"] = telegram_monitor_utc_now_iso()
                self._write_telegram_payload_locked()
                return self._telegram_monitor_card_public_snapshot(card)
        raise KeyError("telegram_monitor_card_not_found")

    def delete_telegram_monitor_card(self, telegram_card_id: str) -> Dict[str, Any]:
        normalized_card_id = str(telegram_card_id or "").strip()
        if not normalized_card_id:
            raise KeyError("telegram_monitor_card_not_found")
        with self.telegram_store_lock:
            for telegram_task in self.telegram_payload["telegram_monitor_tasks"].values():
                if not isinstance(telegram_task, dict):
                    continue
                if (
                    str(telegram_task.get("telegram_target_card_id") or "").strip() == normalized_card_id
                    or str(telegram_task.get("telegram_sender_card_id") or "").strip() == normalized_card_id
                ):
                    raise ValueError("telegram_monitor_card_in_use")
            cards_payload = self.telegram_payload["telegram_monitor_cards"]
            for bucket in ("groups", "channels", "private_chats"):
                removed = cards_payload[bucket].pop(normalized_card_id, None)
                if isinstance(removed, dict):
                    self._delete_telegram_monitor_card_avatar_files(normalized_card_id)
                    self._write_telegram_payload_locked()
                    return self._telegram_monitor_card_public_snapshot(removed)
        raise KeyError("telegram_monitor_card_not_found")

    def update_telegram_monitor_card_avatar(
        self,
        telegram_card_id: str,
        *,
        avatar_mime: str,
        avatar_extension: str,
    ) -> Dict[str, Any]:
        normalized_card_id = str(telegram_card_id or "").strip()
        if not normalized_card_id:
            raise KeyError("telegram_monitor_card_not_found")
        with self.telegram_store_lock:
            cards_payload = self.telegram_payload["telegram_monitor_cards"]
            for bucket in ("groups", "channels", "private_chats"):
                card = cards_payload[bucket].get(normalized_card_id)
                if not isinstance(card, dict):
                    continue
                card["telegram_avatar_mime"] = str(avatar_mime or "").strip()
                card["telegram_avatar_extension"] = str(avatar_extension or "").strip().lower().lstrip(".")
                card["telegram_avatar_updated_at"] = telegram_monitor_utc_now_iso()
                card["updated_at"] = telegram_monitor_utc_now_iso()
                self._write_telegram_payload_locked()
                return self._telegram_monitor_card_public_snapshot(card)
        raise KeyError("telegram_monitor_card_not_found")

    def clear_telegram_monitor_card_avatar(self, telegram_card_id: str) -> Dict[str, Any]:
        normalized_card_id = str(telegram_card_id or "").strip()
        if not normalized_card_id:
            raise KeyError("telegram_monitor_card_not_found")
        with self.telegram_store_lock:
            cards_payload = self.telegram_payload["telegram_monitor_cards"]
            for bucket in ("groups", "channels", "private_chats"):
                card = cards_payload[bucket].get(normalized_card_id)
                if not isinstance(card, dict):
                    continue
                self._delete_telegram_monitor_card_avatar_files(normalized_card_id)
                card["telegram_avatar_mime"] = ""
                card["telegram_avatar_extension"] = ""
                card["telegram_avatar_updated_at"] = ""
                card["updated_at"] = telegram_monitor_utc_now_iso()
                self._write_telegram_payload_locked()
                return self._telegram_monitor_card_public_snapshot(card)
        raise KeyError("telegram_monitor_card_not_found")

    def _delete_telegram_monitor_card_avatar_files(self, telegram_card_id: str) -> None:
        for avatar_file in list_telegram_monitor_card_avatar_files(telegram_card_id):
            try:
                avatar_file.unlink()
            except FileNotFoundError:
                pass

    def update_telegram_account(self, telegram_account_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        normalized_id = normalize_telegram_monitor_id(telegram_account_id)
        with self.telegram_store_lock:
            telegram_account = self.telegram_payload["telegram_accounts"].get(normalized_id)
            if not isinstance(telegram_account, dict):
                raise KeyError("telegram_account_not_found")
            telegram_account = dict(telegram_account)
            if payload.get("api_id") is not None:
                telegram_account["api_id"] = int(payload.get("api_id") or 0)
            if payload.get("api_hash") is not None:
                telegram_account["encrypted_api_hash"] = telegram_monitor_credentials.encrypt(
                    payload["api_hash"], self.telegram_payload, self._load_telegram_payload,
                )
                telegram_account["authorized"] = False
            for key in ("phone", "label"):
                if payload.get(key) is not None:
                    telegram_account[key] = str(payload.get(key) or "").strip()
            if payload.get("enabled") is not None:
                telegram_account["enabled"] = bool(payload.get("enabled"))
            if payload.get("proxy") is not None:
                telegram_account["proxy"] = self._normalize_telegram_proxy(payload.get("proxy"))
            telegram_account["updated_at"] = telegram_monitor_utc_now_iso()
            snapshot = self._telegram_account_public_snapshot(telegram_account)
            telegram_monitor_credentials.save_account(TELEGRAM_MONITOR_DATA_PATH, self.telegram_payload, normalized_id, telegram_account)
            return snapshot

    def mark_telegram_account_authorized(
        self,
        telegram_account_id: str,
        *,
        telegram_user_id: Any = None,
        telegram_username: Any = "",
        telegram_display_name: Any = "",
    ) -> Dict[str, Any]:
        normalized_id = normalize_telegram_monitor_id(telegram_account_id)
        authorized_account_id = normalize_telegram_monitor_id(telegram_user_id)
        if not authorized_account_id:
            raise ValueError("telegram_user_id_required")
        with self.telegram_store_lock:
            next_state = deepcopy(self.telegram_payload)
            accounts = next_state["telegram_accounts"]
            telegram_account = accounts.get(normalized_id)
            if not isinstance(telegram_account, dict):
                raise KeyError("telegram_account_not_found")
            if authorized_account_id != normalized_id:
                existing_account = accounts.get(authorized_account_id)
                if isinstance(existing_account, dict):
                    raise ValueError("telegram_account_user_id_already_exists")
                accounts.pop(normalized_id)
                telegram_account["telegram_account_id"] = authorized_account_id
                accounts[authorized_account_id] = telegram_account
                self._replace_telegram_account_id_locked(next_state, normalized_id, authorized_account_id)
            telegram_account["authorized"] = True
            telegram_account["authorized_user_id"] = telegram_user_id
            telegram_account["authorized_username"] = str(telegram_username or "").strip()
            telegram_account["authorized_display_name"] = str(telegram_display_name or "").strip()
            telegram_account["updated_at"] = telegram_monitor_utc_now_iso()
            snapshot = self._telegram_account_public_snapshot(telegram_account)
            telegram_monitor_credentials.save_state(TELEGRAM_MONITOR_DATA_PATH, self.telegram_payload, next_state)
            return snapshot

    def mark_telegram_account_logged_out(self, telegram_account_id: str) -> Dict[str, Any]:
        normalized_id = normalize_telegram_monitor_id(telegram_account_id)
        with self.telegram_store_lock:
            telegram_account = self.telegram_payload["telegram_accounts"].get(normalized_id)
            if not isinstance(telegram_account, dict):
                raise KeyError("telegram_account_not_found")
            telegram_account = dict(telegram_account)
            telegram_account["authorized"] = False
            telegram_account["authorized_user_id"] = None
            telegram_account["authorized_username"] = ""
            telegram_account["authorized_display_name"] = ""
            telegram_account["updated_at"] = telegram_monitor_utc_now_iso()
            snapshot = self._telegram_account_public_snapshot(telegram_account)
            telegram_monitor_credentials.save_account(
                TELEGRAM_MONITOR_DATA_PATH, self.telegram_payload, normalized_id, telegram_account,
            )
            return snapshot

    def _normalize_telegram_proxy(self, proxy_payload: Any) -> Dict[str, Any]:
        if not isinstance(proxy_payload, dict):
            return {"enabled": False, "type": "socks5", "host": "", "port": 0}
        try:
            proxy_port = int(proxy_payload.get("port") or 0)
        except (TypeError, ValueError):
            proxy_port = 0
        return {
            "enabled": bool(proxy_payload.get("enabled")),
            "type": str(proxy_payload.get("type") or "socks5").strip().lower(),
            "host": str(proxy_payload.get("host") or "").strip(),
            "port": max(0, proxy_port),
        }

    def get_telegram_monitor_global_keywords(self) -> Dict[str, Any]:
        with self.telegram_store_lock:
            return _telegram_monitor_normalize_global_keywords(
                self.telegram_payload.get("telegram_monitor_global_keywords")
            )

    def update_telegram_monitor_global_keywords(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.telegram_store_lock:
            global_keywords = _telegram_monitor_normalize_global_keywords(
                payload,
                updated_at=telegram_monitor_utc_now_iso(),
            )
            self.telegram_payload["telegram_monitor_global_keywords"] = global_keywords
            self._write_telegram_payload_locked()
            return deepcopy(global_keywords)

    def list_telegram_monitor_tasks(self) -> List[Dict[str, Any]]:
        with self.telegram_store_lock:
            self._ensure_telegram_task_groups_locked()
            return [
                deepcopy(task)
                for task in self.telegram_payload["telegram_monitor_tasks"].values()
            ]

    def get_telegram_monitor_task(self, telegram_monitor_task_id: str) -> Optional[Dict[str, Any]]:
        normalized_id = normalize_telegram_monitor_id(telegram_monitor_task_id)
        with self.telegram_store_lock:
            task = self.telegram_payload["telegram_monitor_tasks"].get(normalized_id)
            return deepcopy(task) if isinstance(task, dict) else None

    def create_telegram_monitor_task(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.telegram_store_lock:
            self._ensure_telegram_task_groups_locked()
            telegram_monitor_task_id = self.id_pools["task"].take()
            now = telegram_monitor_utc_now_iso()
            telegram_task = self._normalize_telegram_monitor_task_payload(payload)
            telegram_task_group_id = self._append_telegram_task_to_group_locked(
                telegram_monitor_task_id,
                telegram_task.get("telegram_task_group_id") or self.telegram_payload["telegram_monitor_default_task_group_id"],
                insert_at_start=True,
            )
            telegram_task["telegram_task_group_id"] = telegram_task_group_id
            telegram_task.update(
                {
                    "telegram_monitor_task_id": telegram_monitor_task_id,
                    "created_at": now,
                    "updated_at": now,
                    "last_triggered_at": "",
                    "telegram_trigger_count": 0,
                }
            )
            self.telegram_payload["telegram_monitor_tasks"][telegram_monitor_task_id] = telegram_task
            self._write_telegram_payload_locked()
            return deepcopy(telegram_task)

    def update_telegram_monitor_task(self, telegram_monitor_task_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        normalized_id = normalize_telegram_monitor_id(telegram_monitor_task_id)
        if not is_telegram_monitor_task_id(normalized_id):
            raise ValueError("telegram_monitor_task_id_invalid")
        with self.telegram_store_lock:
            self._ensure_telegram_task_groups_locked()
            telegram_task = self.telegram_payload["telegram_monitor_tasks"].get(normalized_id)
            if not isinstance(telegram_task, dict):
                raise KeyError("telegram_monitor_task_not_found")
            update_payload = {key: value for key, value in payload.items() if value is not None}
            normalized_update = self._normalize_telegram_monitor_task_payload({**telegram_task, **update_payload})
            normalized_group_id = self._append_telegram_task_to_group_locked(
                normalized_id,
                normalized_update.get("telegram_task_group_id") or telegram_task.get("telegram_task_group_id"),
            )
            normalized_update["telegram_task_group_id"] = normalized_group_id
            normalized_update["telegram_monitor_task_id"] = normalized_id
            normalized_update["created_at"] = telegram_task.get("created_at") or telegram_monitor_utc_now_iso()
            normalized_update["updated_at"] = telegram_monitor_utc_now_iso()
            normalized_update["last_triggered_at"] = telegram_task.get("last_triggered_at") or ""
            normalized_update["telegram_trigger_count"] = int(telegram_task.get("telegram_trigger_count") or 0)
            self.telegram_payload["telegram_monitor_tasks"][normalized_id] = normalized_update
            self._write_telegram_payload_locked()
            return deepcopy(normalized_update)

    def delete_telegram_monitor_task(self, telegram_monitor_task_id: str) -> Dict[str, Any]:
        normalized_id = normalize_telegram_monitor_id(telegram_monitor_task_id)
        with self.telegram_store_lock:
            self._ensure_telegram_task_groups_locked()
            removed = self.telegram_payload["telegram_monitor_tasks"].pop(normalized_id, None)
            if not isinstance(removed, dict):
                raise KeyError("telegram_monitor_task_not_found")
            self._remove_telegram_task_from_groups_locked(normalized_id)
            self._write_telegram_payload_locked()
            return deepcopy(removed)

    def _normalize_telegram_monitor_task_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        try:
            telegram_cool_down = float(payload.get("telegram_trigger_cool_down_seconds") or 0)
        except (TypeError, ValueError):
            telegram_cool_down = 0.0
        telegram_account_id = normalize_telegram_monitor_id(payload.get("telegram_account_id"))

        telegram_task_group_id = _telegram_monitor_normalize_task_group_id(payload.get("telegram_task_group_id"))
        if self._get_telegram_task_group_index_locked(telegram_task_group_id) < 0:
            telegram_task_group_id = str(self.telegram_payload.get("telegram_monitor_default_task_group_id") or "")

        telegram_target_kind = _telegram_monitor_target_kind(payload)
        telegram_target_card_id = str(payload.get("telegram_target_card_id") or "").strip()
        telegram_target_card = self._get_telegram_monitor_card_locked(telegram_target_card_id)
        if isinstance(telegram_target_card, dict):
            target_card_type = str(telegram_target_card.get("telegram_card_type") or "").strip().lower()
            telegram_target_kind = target_card_type if target_card_type in {"group", "channel"} else "private_chat"
            telegram_target_chat_id = (
                telegram_target_card.get("telegram_peer_id")
                or telegram_target_card.get("telegram_chat_id")
                or telegram_target_card.get("telegram_user_id")
                or telegram_target_card.get("telegram_official_id")
            )
        else:
            telegram_target_chat_id = payload.get("telegram_chat_id")
        telegram_chat_id = int(telegram_target_chat_id or 0)

        telegram_sender_card_id = str(payload.get("telegram_sender_card_id") or "").strip()
        telegram_sender_card = self._get_telegram_monitor_card_locked(telegram_sender_card_id)
        telegram_sender_match_mode = _telegram_monitor_sender_match_mode(payload)
        if telegram_sender_card_id and isinstance(telegram_sender_card, dict):
            telegram_sender_match_mode = "sender"
            telegram_sender_id = (
                telegram_sender_card.get("telegram_user_id")
                or telegram_sender_card.get("telegram_peer_id")
                or telegram_sender_card.get("telegram_official_id")
            )
        else:
            telegram_sender_id = payload.get("telegram_sender_id")

        telegram_keyword_mode = _telegram_monitor_keyword_mode(payload)
        telegram_keywords = _telegram_monitor_clean_text_list(payload.get("telegram_keywords"))
        telegram_negative_keywords = _telegram_monitor_clean_text_list(payload.get("telegram_negative_keywords"))
        telegram_keyword_blacklist_text = _telegram_monitor_clean_keyword_text(
            payload.get("telegram_keyword_blacklist_text")
        )
        telegram_keyword_whitelist_text = _telegram_monitor_clean_keyword_text(
            payload.get("telegram_keyword_whitelist_text")
        )
        telegram_enable_keyword = telegram_keyword_mode == "on"
        telegram_keyword_text = ""

        telegram_topic_match_mode = _telegram_monitor_topic_match_mode(payload)
        telegram_topic_ids = _telegram_monitor_clean_int_list(payload.get("telegram_topic_ids"))
        if telegram_target_kind != "group" or telegram_topic_match_mode == "all":
            telegram_topic_ids = []
            telegram_topic_match_mode = "all"

        telegram_enable_message_record = bool(payload.get("telegram_enable_message_record"))
        telegram_message_record_ever_enabled = bool(
            payload.get("telegram_message_record_ever_enabled") or telegram_enable_message_record
        )
        return {
            "description": str(payload.get("description") or "").strip(),
            "enabled": bool(payload.get("enabled", True)),
            "telegram_task_alias": str(payload.get("telegram_task_alias") or "").strip(),
            "telegram_task_group_id": telegram_task_group_id,
            "telegram_account_id": telegram_account_id,
            "telegram_target_kind": telegram_target_kind,
            "telegram_target_card_id": telegram_target_card_id,
            "telegram_sender_card_id": telegram_sender_card_id,
            "telegram_chat_id": telegram_chat_id,
            "telegram_sender_id": (
                int(telegram_sender_id)
                if telegram_sender_id not in [None, ""]
                else None
            ),
            "telegram_sender_match_mode": telegram_sender_match_mode,
            "telegram_topic_match_mode": telegram_topic_match_mode,
            "telegram_topic_ids": telegram_topic_ids,
            "telegram_is_anonymous": telegram_sender_match_mode in {"anonymous", "channel_broadcast"},
            "telegram_enable_media": bool(payload.get("telegram_enable_media", True)),
            "telegram_enable_message_record": telegram_enable_message_record,
            "telegram_message_record_ever_enabled": telegram_message_record_ever_enabled,
            "telegram_keyword_mode": telegram_keyword_mode,
            "telegram_enable_keyword": telegram_enable_keyword,
            "telegram_keyword_text": telegram_keyword_text,
            "telegram_keyword_blacklist_text": telegram_keyword_blacklist_text,
            "telegram_keyword_whitelist_text": telegram_keyword_whitelist_text,
            "telegram_keywords": telegram_keywords,
            "telegram_negative_keywords": telegram_negative_keywords,
            "telegram_use_global_keywords": bool(payload.get("telegram_use_global_keywords", True)),
            "telegram_trigger_cool_down_seconds": max(0.0, telegram_cool_down),
        }

    def add_telegram_monitor_event(self, telegram_event: Dict[str, Any]) -> Dict[str, Any]:
        with self.telegram_store_lock:
            events = self.telegram_payload["telegram_monitor_events"]
            if not isinstance(events, list):
                events = []
                self.telegram_payload["telegram_monitor_events"] = events
            events.append(deepcopy(telegram_event))
            if len(events) > TELEGRAM_MONITOR_EVENT_LIMIT:
                del events[0: len(events) - TELEGRAM_MONITOR_EVENT_LIMIT]
            telegram_task_id = str(telegram_event.get("telegram_monitor_task_id") or "").strip()
            telegram_task = self.telegram_payload["telegram_monitor_tasks"].get(telegram_task_id)
            if isinstance(telegram_task, dict):
                telegram_task["last_triggered_at"] = str(telegram_event.get("received_at") or "")
                telegram_task["telegram_trigger_count"] = int(telegram_task.get("telegram_trigger_count") or 0) + 1
                telegram_task["updated_at"] = telegram_monitor_utc_now_iso()
            self._write_telegram_payload_locked()
            return deepcopy(telegram_event)

    def list_telegram_monitor_events(
        self,
        *,
        telegram_monitor_task_id: str = "",
        limit: int = 200,
    ) -> List[Dict[str, Any]]:
        normalized_task_id = normalize_telegram_monitor_id(telegram_monitor_task_id)
        with self.telegram_store_lock:
            events = self.telegram_payload.get("telegram_monitor_events")
            if not isinstance(events, list):
                return []
            filtered_events = [
                deepcopy(item)
                for item in events
                if not normalized_task_id
                or normalize_telegram_monitor_id(item.get("telegram_monitor_task_id")) == normalized_task_id
            ]
            return filtered_events[-max(1, min(int(limit or 200), TELEGRAM_MONITOR_EVENT_LIMIT)):]

    def set_telegram_runtime_enabled(self, enabled: bool) -> Dict[str, Any]:
        with self.telegram_store_lock:
            service_state = dict(self.telegram_payload["telegram_monitor_service_state"])
            service_state["runtime_enabled"] = bool(enabled)
            service_state["updated_at"] = telegram_monitor_utc_now_iso()
            telegram_monitor_credentials.save_state(TELEGRAM_MONITOR_DATA_PATH, self.telegram_payload, {"telegram_monitor_service_state": service_state})
            return deepcopy(service_state)

    def get_telegram_service_state(self) -> Dict[str, Any]:
        with self.telegram_store_lock:
            return deepcopy(self.telegram_payload["telegram_monitor_service_state"])

    def get_telegram_log_settings(self) -> Dict[str, Any]:
        with self.telegram_store_lock:
            return deepcopy(self.telegram_payload["telegram_monitor_log_settings"])

    def update_telegram_log_settings(
        self,
        *,
        record_enabled: Optional[bool] = None,
        transport_enabled: Optional[bool] = None,
    ) -> Dict[str, Any]:
        with self.telegram_store_lock:
            settings = self.telegram_payload["telegram_monitor_log_settings"]
            next_record_enabled = (
                bool(settings.get("record_enabled", True))
                if record_enabled is None
                else bool(record_enabled)
            )
            next_transport_enabled = (
                bool(settings.get("transport_enabled", True))
                if transport_enabled is None
                else bool(transport_enabled)
            )
            if not next_record_enabled:
                next_transport_enabled = False
            if next_transport_enabled:
                next_record_enabled = True
            settings["record_enabled"] = next_record_enabled
            settings["transport_enabled"] = next_transport_enabled
            settings["updated_at"] = telegram_monitor_utc_now_iso()
            self._write_telegram_payload_locked()
            return deepcopy(settings)

    def _get_telegram_task_group_index_locked(self, telegram_task_group_id: str) -> int:
        normalized_group_id = _telegram_monitor_normalize_task_group_id(telegram_task_group_id)
        task_groups = self.telegram_payload["telegram_monitor_task_groups"]
        for index, group in enumerate(task_groups):
            if isinstance(group, dict) and group.get("telegram_task_group_id") == normalized_group_id:
                return index
        return -1

    def _ensure_telegram_task_groups_locked(self) -> None:
        task_groups = self.telegram_payload.get("telegram_monitor_task_groups")
        if not isinstance(task_groups, list) or not task_groups:
            self.telegram_payload["telegram_monitor_task_groups"] = [_telegram_monitor_default_task_group()]
            self.telegram_payload["telegram_monitor_default_task_group_id"] = TELEGRAM_MONITOR_DEFAULT_TASK_GROUP_ID
            return
        valid_task_ids = set(self.telegram_payload["telegram_monitor_tasks"].keys())
        seen_group_ids: set[str] = set()
        normalized_groups: List[Dict[str, Any]] = []
        for group in task_groups:
            if not isinstance(group, dict):
                continue
            group_id = _telegram_monitor_normalize_task_group_id(group.get("telegram_task_group_id"))
            if not group_id or group_id in seen_group_ids:
                continue
            seen_group_ids.add(group_id)
            normalized_task_ids: List[str] = []
            for raw_task_id in group.get("telegram_task_group_task_ids") or []:
                task_id = normalize_telegram_monitor_id(raw_task_id)
                if task_id in valid_task_ids and task_id not in normalized_task_ids:
                    normalized_task_ids.append(task_id)
            normalized_groups.append({
                "telegram_task_group_id": group_id,
                "telegram_task_group_title": str(group.get("telegram_task_group_title") or "").strip(),
                "telegram_task_group_collapsed": bool(group.get("telegram_task_group_collapsed")),
                "telegram_task_group_task_ids": normalized_task_ids,
                "created_at": str(group.get("created_at") or telegram_monitor_utc_now_iso()),
                "updated_at": str(group.get("updated_at") or telegram_monitor_utc_now_iso()),
            })
        if not normalized_groups:
            normalized_groups = [_telegram_monitor_default_task_group()]
        assigned_task_ids = {
            task_id
            for group in normalized_groups
            for task_id in group.get("telegram_task_group_task_ids") or []
        }
        for task_id, task in self.telegram_payload["telegram_monitor_tasks"].items():
            if task_id not in assigned_task_ids:
                group_id = str(task.get("telegram_task_group_id") or "").strip()
                group_index = next(
                    (
                        index for index, group in enumerate(normalized_groups)
                        if group.get("telegram_task_group_id") == group_id
                    ),
                    0,
                )
                normalized_groups[group_index]["telegram_task_group_task_ids"].append(task_id)
        default_group_id = _telegram_monitor_normalize_task_group_id(
            self.telegram_payload.get("telegram_monitor_default_task_group_id")
        )
        if not any(group.get("telegram_task_group_id") == default_group_id for group in normalized_groups):
            default_group_id = str(normalized_groups[0].get("telegram_task_group_id") or TELEGRAM_MONITOR_DEFAULT_TASK_GROUP_ID)
        self.telegram_payload["telegram_monitor_task_groups"] = normalized_groups
        self.telegram_payload["telegram_monitor_default_task_group_id"] = default_group_id

    def _remove_telegram_task_from_groups_locked(self, telegram_monitor_task_id: str) -> None:
        task_id = normalize_telegram_monitor_id(telegram_monitor_task_id)
        for group in self.telegram_payload["telegram_monitor_task_groups"]:
            if not isinstance(group, dict):
                continue
            group["telegram_task_group_task_ids"] = [
                item for item in group.get("telegram_task_group_task_ids") or []
                if normalize_telegram_monitor_id(item) != task_id
            ]

    def _append_telegram_task_to_group_locked(
        self,
        telegram_monitor_task_id: str,
        telegram_task_group_id: str,
        *,
        insert_at_start: bool = False,
    ) -> str:
        self._ensure_telegram_task_groups_locked()
        task_id = normalize_telegram_monitor_id(telegram_monitor_task_id)
        group_id = _telegram_monitor_normalize_task_group_id(telegram_task_group_id)
        if self._get_telegram_task_group_index_locked(group_id) < 0:
            group_id = str(self.telegram_payload.get("telegram_monitor_default_task_group_id") or "")
        if self._get_telegram_task_group_index_locked(group_id) < 0:
            group_id = TELEGRAM_MONITOR_DEFAULT_TASK_GROUP_ID
        previous_group_id = ""
        previous_task_index = -1
        for group in self.telegram_payload["telegram_monitor_task_groups"]:
            if not isinstance(group, dict):
                continue
            task_ids = [
                normalize_telegram_monitor_id(item)
                for item in group.get("telegram_task_group_task_ids") or []
            ]
            if task_id in task_ids:
                previous_group_id = str(group.get("telegram_task_group_id") or "")
                previous_task_index = task_ids.index(task_id)
                break
        self._remove_telegram_task_from_groups_locked(task_id)
        group_index = self._get_telegram_task_group_index_locked(group_id)
        task_ids = self.telegram_payload["telegram_monitor_task_groups"][group_index]["telegram_task_group_task_ids"]
        if insert_at_start:
            task_ids.insert(0, task_id)
        elif previous_group_id == group_id and previous_task_index >= 0:
            task_ids.insert(min(previous_task_index, len(task_ids)), task_id)
        else:
            task_ids.append(task_id)
        self.telegram_payload["telegram_monitor_task_groups"][group_index]["updated_at"] = telegram_monitor_utc_now_iso()
        return group_id

    def list_telegram_monitor_task_groups(self) -> List[Dict[str, Any]]:
        with self.telegram_store_lock:
            self._ensure_telegram_task_groups_locked()
            return deepcopy(self.telegram_payload["telegram_monitor_task_groups"])

    def get_telegram_monitor_default_task_group_id(self) -> str:
        with self.telegram_store_lock:
            self._ensure_telegram_task_groups_locked()
            return str(self.telegram_payload.get("telegram_monitor_default_task_group_id") or "")

    def create_telegram_monitor_task_group(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.telegram_store_lock:
            self._ensure_telegram_task_groups_locked()
            group_id = self.id_pools["group"].take()
            title = str(payload.get("telegram_task_group_title") or payload.get("title") or "").strip()
            if not title:
                title = _telegram_monitor_next_task_group_title(self.telegram_payload["telegram_monitor_task_groups"])
            title = _telegram_monitor_unique_task_group_title(
                title,
                self.telegram_payload["telegram_monitor_task_groups"],
            )
            now = telegram_monitor_utc_now_iso()
            group = {
                "telegram_task_group_id": group_id,
                "telegram_task_group_title": title,
                "telegram_task_group_collapsed": bool(payload.get("telegram_task_group_collapsed", False)),
                "telegram_task_group_task_ids": [],
                "created_at": now,
                "updated_at": now,
            }
            self.telegram_payload["telegram_monitor_task_groups"].append(group)
            self.telegram_payload["telegram_monitor_default_task_group_id"] = group_id
            self._write_telegram_payload_locked()
            return deepcopy(group)

    def update_telegram_monitor_task_group(self, telegram_task_group_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        normalized_group_id = _telegram_monitor_normalize_task_group_id(telegram_task_group_id)
        with self.telegram_store_lock:
            self._ensure_telegram_task_groups_locked()
            group_index = self._get_telegram_task_group_index_locked(normalized_group_id)
            if group_index < 0:
                raise KeyError("telegram_monitor_task_group_not_found")
            group = self.telegram_payload["telegram_monitor_task_groups"][group_index]
            if payload.get("telegram_task_group_title") is not None or payload.get("title") is not None:
                title = str(payload.get("telegram_task_group_title") or payload.get("title") or "").strip()
                if title:
                    group["telegram_task_group_title"] = _telegram_monitor_unique_task_group_title(
                        title,
                        self.telegram_payload["telegram_monitor_task_groups"],
                        normalized_group_id,
                    )
            if payload.get("telegram_task_group_collapsed") is not None or payload.get("collapsed") is not None:
                group["telegram_task_group_collapsed"] = bool(
                    payload.get("telegram_task_group_collapsed")
                    if payload.get("telegram_task_group_collapsed") is not None
                    else payload.get("collapsed")
                )
            if payload.get("default") is not None or payload.get("is_default") is not None:
                is_default = bool(payload.get("default") if payload.get("default") is not None else payload.get("is_default"))
                if is_default:
                    self.telegram_payload["telegram_monitor_default_task_group_id"] = normalized_group_id
            group["updated_at"] = telegram_monitor_utc_now_iso()
            self._write_telegram_payload_locked()
            return deepcopy(group)

    def delete_telegram_monitor_task_group(self, telegram_task_group_id: str) -> Dict[str, Any]:
        normalized_group_id = _telegram_monitor_normalize_task_group_id(telegram_task_group_id)
        with self.telegram_store_lock:
            self._ensure_telegram_task_groups_locked()
            group_index = self._get_telegram_task_group_index_locked(normalized_group_id)
            if group_index < 0:
                raise KeyError("telegram_monitor_task_group_not_found")
            default_group_id = str(self.telegram_payload.get("telegram_monitor_default_task_group_id") or "")
            if normalized_group_id == default_group_id:
                raise ValueError("telegram_monitor_default_task_group_delete_forbidden")
            default_group_index = self._get_telegram_task_group_index_locked(default_group_id)
            if default_group_index < 0:
                raise ValueError("telegram_monitor_default_task_group_not_found")
            group = self.telegram_payload["telegram_monitor_task_groups"][group_index]
            task_ids_to_move = [
                normalize_telegram_monitor_id(item)
                for item in group.get("telegram_task_group_task_ids") or []
                if normalize_telegram_monitor_id(item)
            ]
            removed = self.telegram_payload["telegram_monitor_task_groups"].pop(group_index)
            default_group_index = self._get_telegram_task_group_index_locked(default_group_id)
            default_group = self.telegram_payload["telegram_monitor_task_groups"][default_group_index]
            default_task_ids = [
                normalize_telegram_monitor_id(item)
                for item in default_group.get("telegram_task_group_task_ids") or []
                if normalize_telegram_monitor_id(item)
            ]
            default_task_id_set = set(default_task_ids)
            now = telegram_monitor_utc_now_iso()
            for task_id in task_ids_to_move:
                if task_id not in default_task_id_set:
                    default_task_ids.append(task_id)
                    default_task_id_set.add(task_id)
                task = self.telegram_payload["telegram_monitor_tasks"].get(task_id)
                if isinstance(task, dict):
                    task["telegram_task_group_id"] = default_group_id
                    task["updated_at"] = now
            default_group["telegram_task_group_task_ids"] = default_task_ids
            default_group["updated_at"] = now
            self._write_telegram_payload_locked()
            return deepcopy(removed)

    def save_telegram_monitor_task_group_layout(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.telegram_store_lock:
            self._ensure_telegram_task_groups_locked()
            existing_groups = {
                str(group.get("telegram_task_group_id") or ""): deepcopy(group)
                for group in self.telegram_payload["telegram_monitor_task_groups"]
                if isinstance(group, dict)
            }
            valid_task_ids = set(self.telegram_payload["telegram_monitor_tasks"].keys())
            used_task_ids: set[str] = set()
            normalized_groups: List[Dict[str, Any]] = []
            raw_groups = payload.get("task_groups") or payload.get("taskGroups")
            if not isinstance(raw_groups, list):
                raw_groups = []
            for raw_group in raw_groups:
                if not isinstance(raw_group, dict):
                    continue
                group_id = _telegram_monitor_normalize_task_group_id(
                    raw_group.get("telegram_task_group_id") or raw_group.get("id")
                )
                existing_group = existing_groups.get(group_id)
                if not group_id or not isinstance(existing_group, dict):
                    continue
                task_ids: List[str] = []
                for raw_task_id in (
                    raw_group.get("telegram_task_group_task_ids")
                    or raw_group.get("taskIds")
                    or []
                ):
                    task_id = normalize_telegram_monitor_id(raw_task_id)
                    if task_id in valid_task_ids and task_id not in used_task_ids:
                        used_task_ids.add(task_id)
                        task_ids.append(task_id)
                title = str(
                    raw_group.get("telegram_task_group_title")
                    or raw_group.get("title")
                    or existing_group.get("telegram_task_group_title")
                    or ""
                ).strip()
                if title or group_id != TELEGRAM_MONITOR_DEFAULT_TASK_GROUP_ID:
                    title = _telegram_monitor_unique_task_group_title(title, normalized_groups)
                normalized_groups.append({
                    **existing_group,
                    "telegram_task_group_title": title,
                    "telegram_task_group_collapsed": bool(
                        raw_group.get("telegram_task_group_collapsed")
                        if raw_group.get("telegram_task_group_collapsed") is not None
                        else raw_group.get("collapsed", existing_group.get("telegram_task_group_collapsed"))
                    ),
                    "telegram_task_group_task_ids": task_ids,
                    "updated_at": telegram_monitor_utc_now_iso(),
                })
            for group_id, existing_group in existing_groups.items():
                if not any(group.get("telegram_task_group_id") == group_id for group in normalized_groups):
                    normalized_groups.append(existing_group)
            if not normalized_groups:
                normalized_groups = [_telegram_monitor_default_task_group()]
            for task_id in valid_task_ids - used_task_ids:
                target_group_id = str(self.telegram_payload["telegram_monitor_tasks"][task_id].get("telegram_task_group_id") or "")
                group_index = next(
                    (
                        index for index, group in enumerate(normalized_groups)
                        if group.get("telegram_task_group_id") == target_group_id
                    ),
                    0,
                )
                normalized_groups[group_index]["telegram_task_group_task_ids"].append(task_id)
            default_group_id = _telegram_monitor_normalize_task_group_id(
                payload.get("default_task_group_id") or payload.get("defaultTaskGroupId")
            )
            if not any(group.get("telegram_task_group_id") == default_group_id for group in normalized_groups):
                default_group_id = str(self.telegram_payload.get("telegram_monitor_default_task_group_id") or "")
            if not any(group.get("telegram_task_group_id") == default_group_id for group in normalized_groups):
                default_group_id = str(normalized_groups[0].get("telegram_task_group_id") or "")
            self.telegram_payload["telegram_monitor_task_groups"] = normalized_groups
            self.telegram_payload["telegram_monitor_default_task_group_id"] = default_group_id
            for group in normalized_groups:
                for task_id in group.get("telegram_task_group_task_ids") or []:
                    task = self.telegram_payload["telegram_monitor_tasks"].get(task_id)
                    if isinstance(task, dict):
                        task["telegram_task_group_id"] = group.get("telegram_task_group_id")
                        task["updated_at"] = telegram_monitor_utc_now_iso()
            self._write_telegram_payload_locked()
            return {
                "task_groups": deepcopy(self.telegram_payload["telegram_monitor_task_groups"]),
                "default_task_group_id": default_group_id,
            }


telegram_monitor_store = TelegramMonitorStore()
