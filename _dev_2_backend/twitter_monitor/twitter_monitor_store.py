"""Persistent storage for the X monitor."""

from __future__ import annotations

from main_modules.social_monitor_keyword_rules import validate_keyword_fields
from main_modules.monitor_task_group_titles import next_task_group_title, task_group_title_identity
from main_app.atomic_json import write_json_atomically
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_app.monitor_credentials import MonitorCredentialError
from strategies.alert_modules.social_monitor_notifications import SocialMonitorNotification


from copy import deepcopy
from datetime import datetime, timezone
import json
import re
from main_modules.module_id_pool import IdPool
import threading
from uuid import uuid4
from typing import Any, Callable, Dict, List, Optional

from twitter_monitor.twitter_monitor_activity_posts import normalize_post_filter
from twitter_monitor.twitter_monitor_crypto import twitter_monitor_credentials
from twitter_monitor.twitter_monitor_id import (
    generate_twitter_account_id,
    is_twitter_monitor_task_id,
    normalize_twitter_monitor_id,
)
from twitter_monitor.twitter_monitor_paths import (
    TWITTER_MONITOR_DATA_PATH,
    TWITTER_MONITOR_GLOBAL_KEYWORDS_PATH,
    ensure_twitter_monitor_dirs,
    list_twitter_monitor_card_avatar_files,
)


TWITTER_MONITOR_DATA_VERSION = 1
TWITTER_MONITOR_EVENT_LIMIT = 2000
TWITTER_MONITOR_CARD_TYPE_USER = "user"
TWITTER_MONITOR_CARD_TYPES = {TWITTER_MONITOR_CARD_TYPE_USER}
TWITTER_MONITOR_CONTENT_MODE_ORDER = ("post", "reply", "quote", "retweet")
TWITTER_MONITOR_CONTENT_MODES = set(TWITTER_MONITOR_CONTENT_MODE_ORDER)
TWITTER_MONITOR_RULE_FIELD_IDS = {
    "keywords",
    "excludes",
    "hashtags",
    "cashtags",
    "mentions",
    "recipients",
    "retweetsOf",
    "retweetTweetIds",
    "replyToTweetIds",
    "conversationIds",
    "urls",
    "languages",
    "contentFeatures",
    "excludedContentFeatures",
}
TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM = "filtered_stream"
TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API = "x_activity_api"
TWITTER_MONITOR_PUSH_ENGINES = {
    TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM,
    TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API,
}
TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT = "amount"
TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT = "count"
TWITTER_MONITOR_TASK_LIMIT_MODES = {
    TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT,
    TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT,
}
TWITTER_MONITOR_FILTERED_STREAM_EVENT_COST = 0.005
TWITTER_MONITOR_ACTIVITY_EVENT_COSTS = {
    "post.create": 0.005,
    "post.delete": 0.0,
    "profile.update.bio": 0.005,
    "profile.update.profile_picture": 0.005,
    "profile.update.banner_picture": 0.005,
    "profile.update.screenname": 0.005,
    "profile.update.handle": 0.005,
    "profile.update.geo": 0.005,
    "profile.update.url": 0.005,
    "profile.update.verified_badge": 0.005,
    "profile.update.affiliate_badge": 0.005,
    "spaces.start": 0.005,
    "spaces.end": 0.005,
}
TWITTER_MONITOR_ACTIVITY_PUBLIC_EVENT_TYPES = {
    "post.create",
    "post.delete",
    "profile.update.bio",
    "profile.update.profile_picture",
    "profile.update.banner_picture",
    "profile.update.screenname",
    "profile.update.handle",
    "profile.update.geo",
    "profile.update.url",
    "profile.update.verified_badge",
    "profile.update.affiliate_badge",
    "spaces.start",
    "spaces.end",
}
TWITTER_MONITOR_ACTIVITY_IMAGE_EVENTS = {"profile.update.profile_picture", "profile.update.banner_picture"}
TWITTER_MONITOR_ACTIVITY_MEDIA_EVENTS = TWITTER_MONITOR_ACTIVITY_IMAGE_EVENTS | {"post.create"}
TWITTER_MONITOR_ACTIVITY_LOCAL_FILTER_EVENT_TYPES = {
    "post.create",
    "post.delete",
    "profile.update.bio",
    "profile.update.screenname",
    "profile.update.handle",
    "profile.update.geo",
    "profile.update.url",
    "profile.update.verified_badge",
    "profile.update.affiliate_badge",
}
TWITTER_MONITOR_DEFAULT_TASK_GROUP_ID = "twitter_task_group_default"



def twitter_monitor_utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _twitter_monitor_default_task_group() -> Dict[str, Any]:
    now = twitter_monitor_utc_now_iso()
    return {
        "twitter_task_group_id": TWITTER_MONITOR_DEFAULT_TASK_GROUP_ID,
        "twitter_task_group_title": "",
        "twitter_task_group_collapsed": False,
        "twitter_task_group_task_ids": [],
        "created_at": now,
        "updated_at": now,
    }


def _twitter_monitor_task_group_title_key(title: Any) -> str:
    return task_group_title_identity(title)


def _twitter_monitor_next_task_group_title(groups: List[Dict[str, Any]]) -> str:
    return next_task_group_title(group.get("twitter_task_group_title") for group in groups)


def _twitter_monitor_unique_task_group_title(
    title: Any,
    groups: List[Dict[str, Any]],
    exclude_group_id: str = "",
) -> str:
    base_title = str(title or "").strip() or _twitter_monitor_next_task_group_title(groups)
    existing_title_keys = {
        _twitter_monitor_task_group_title_key(group.get("twitter_task_group_title"))
        for group in groups
        if str(group.get("twitter_task_group_id") or "").strip() != str(exclude_group_id or "").strip()
    }
    if _twitter_monitor_task_group_title_key(base_title) not in existing_title_keys:
        return base_title
    suffix_index = 1
    while True:
        candidate = f"{base_title}({suffix_index})"
        if _twitter_monitor_task_group_title_key(candidate) not in existing_title_keys:
            return candidate
        suffix_index += 1


def _twitter_monitor_empty_payload() -> Dict[str, Any]:
    now = twitter_monitor_utc_now_iso()
    return {
        "version": TWITTER_MONITOR_DATA_VERSION,
        "twitter_accounts": {},
        "twitter_account_layout_rows": [],
        "twitter_monitor_cards": {},
        "twitter_monitor_tasks": {},
        "twitter_monitor_task_groups": [_twitter_monitor_default_task_group()],
        "twitter_monitor_default_task_group_id": TWITTER_MONITOR_DEFAULT_TASK_GROUP_ID,
        "twitter_monitor_events": [],
        "twitter_monitor_service_state": {
            "runtime_enabled": False,
            "updated_at": now,
        },
        "twitter_monitor_log_settings": {
            "record_enabled": True,
            "transport_enabled": True,
            "updated_at": now,
        },
    }


def _twitter_monitor_mask_secret(secret_value: str) -> str:
    text = str(secret_value or "")
    if not text:
        return ""
    if len(text) <= 10:
        return "*" * len(text)
    return f"{text[:6]}***{text[-4:]}"


def _twitter_monitor_clean_text(raw_value: Any) -> str:
    return str(raw_value or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def _twitter_monitor_clean_amount(raw_value: Any) -> Optional[float]:
    if raw_value is None or raw_value == "":
        return None
    try:
        amount = float(raw_value)
    except (TypeError, ValueError):
        return None
    if amount <= 0:
        return None
    return round(amount, 6)


def _twitter_monitor_clean_task_limit_mode(raw_value: Any) -> str:
    mode = str(raw_value or "").strip().lower()
    return mode if mode in TWITTER_MONITOR_TASK_LIMIT_MODES else TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT


def _twitter_monitor_clean_positive_count(raw_value: Any) -> Optional[int]:
    if raw_value is None or raw_value == "":
        return None
    try:
        count = int(float(raw_value))
    except (TypeError, ValueError):
        return None
    if count <= 0:
        return None
    return count


def _twitter_monitor_task_push_count(task: Dict[str, Any]) -> int:
    count = _twitter_monitor_clean_positive_count(
        task.get("twitter_task_push_count", task.get("twitterTaskPushCount"))
    )
    return count or 0


def _twitter_monitor_task_limit_cleared(task: Dict[str, Any], limit_mode: str) -> bool:
    mode = _twitter_monitor_clean_task_limit_mode(limit_mode)
    if mode == TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT:
        push_limit_count = _twitter_monitor_clean_positive_count(task.get("twitter_task_push_limit_count"))
        return push_limit_count is not None and push_limit_count > _twitter_monitor_task_push_count(task)
    budget_amount = _twitter_monitor_clean_amount(task.get("twitter_task_budget_amount"))
    consumed_amount = _twitter_monitor_clean_amount(task.get("twitter_task_consumed_amount")) or 0.0
    return budget_amount is not None and budget_amount > consumed_amount


def _twitter_monitor_task_limit_pause_mode(task: Dict[str, Any]) -> str:
    limit_mode = _twitter_monitor_clean_task_limit_mode(task.get("twitter_task_limit_mode"))
    if limit_mode == TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT:
        push_limit_count = _twitter_monitor_clean_positive_count(task.get("twitter_task_push_limit_count"))
        if push_limit_count is not None and _twitter_monitor_task_push_count(task) >= push_limit_count:
            return TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
    else:
        budget_amount = _twitter_monitor_clean_amount(task.get("twitter_task_budget_amount"))
        consumed_amount = _twitter_monitor_clean_amount(task.get("twitter_task_consumed_amount")) or 0.0
        if budget_amount is not None and consumed_amount >= budget_amount:
            return TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT
    locked_mode = _twitter_monitor_clean_task_limit_mode(task.get("twitter_task_limit_pause_mode"))
    if bool(task.get("twitter_task_limit_paused")) and not _twitter_monitor_task_limit_cleared(task, locked_mode):
        return locked_mode
    return ""


def _twitter_monitor_apply_task_limit_pause(task: Dict[str, Any]) -> str:
    pause_mode = _twitter_monitor_task_limit_pause_mode(task)
    if pause_mode:
        task["enabled"] = False
        task["twitter_task_limit_paused"] = True
        task["twitter_task_limit_pause_mode"] = pause_mode
    else:
        task["twitter_task_limit_paused"] = False
        task["twitter_task_limit_pause_mode"] = ""
    return pause_mode


def _twitter_monitor_apply_task_limit_pause_snapshot(
    task: Dict[str, Any],
    event_snapshot: Dict[str, Any],
) -> str:
    pause_mode = _twitter_monitor_apply_task_limit_pause(task)
    if not pause_mode:
        return ""
    event_snapshot["twitter_task_limit_paused"] = True
    event_snapshot["twitter_task_limit_pause_mode"] = pause_mode
    if pause_mode == TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT:
        event_snapshot["twitter_task_budget_paused"] = True
    if pause_mode == TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT:
        event_snapshot["twitter_task_count_paused"] = True
    return pause_mode


def _twitter_monitor_clean_rule_field_ids(raw_value: Any) -> List[str]:
    if not isinstance(raw_value, list):
        return []
    field_ids: List[str] = []
    for item in raw_value:
        field_id = str(item or "").strip()
        if field_id in TWITTER_MONITOR_RULE_FIELD_IDS and field_id not in field_ids:
            field_ids.append(field_id)
    return field_ids


def _twitter_monitor_event_cost(twitter_event: Dict[str, Any], twitter_task: Dict[str, Any]) -> float:
    push_engine = str(
        twitter_event.get("twitter_push_engine")
        or twitter_task.get("twitter_push_engine")
        or ""
    ).strip().lower()
    if push_engine == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
        event_type = str(twitter_event.get("twitter_activity_event_type") or "").strip()
        return round(float(TWITTER_MONITOR_ACTIVITY_EVENT_COSTS.get(event_type, 0.0)), 6)
    if push_engine == TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM:
        return TWITTER_MONITOR_FILTERED_STREAM_EVENT_COST
    return 0.0


def _twitter_monitor_clean_username(raw_value: Any) -> str:
    return str(raw_value or "").strip().lstrip("@").strip()


def _twitter_monitor_user_profile_url(username: str) -> str:
    normalized_username = _twitter_monitor_clean_username(username)
    return f"https://x.com/{normalized_username}" if normalized_username else ""


def _twitter_monitor_clean_user_profile_payload(raw_profile: Dict[str, Any]) -> Dict[str, Any]:
    profile = raw_profile if isinstance(raw_profile, dict) else {}
    twitter_user_id = _twitter_monitor_clean_text(profile.get("twitter_user_id"))
    twitter_username = _twitter_monitor_clean_username(profile.get("twitter_username"))
    if not twitter_user_id:
        raise ValueError("twitter_monitor_user_id_required")
    if not twitter_username:
        raise ValueError("twitter_monitor_username_required")
    public_metrics = profile.get("twitter_public_metrics")
    return {
        "twitter_user_id": twitter_user_id,
        "twitter_user_created_at": _twitter_monitor_clean_text(profile.get("twitter_user_created_at")),
        "twitter_username": twitter_username,
        "twitter_display_name": _twitter_monitor_clean_text(profile.get("twitter_display_name")),
        "twitter_profile_image_url": _twitter_monitor_clean_text(profile.get("twitter_profile_image_url")),
        "twitter_profile_url": _twitter_monitor_clean_text(profile.get("twitter_profile_url")) or _twitter_monitor_user_profile_url(twitter_username),
        "twitter_description": _twitter_monitor_clean_text(profile.get("twitter_description")),
        "twitter_website_url": _twitter_monitor_clean_text(profile.get("twitter_website_url")),
        "twitter_verified": bool(profile.get("twitter_verified")),
        "twitter_verified_type": _twitter_monitor_clean_text(profile.get("twitter_verified_type")),
        "twitter_public_metrics": deepcopy(public_metrics) if isinstance(public_metrics, dict) else {},
        "twitter_lookup_updated_at": _twitter_monitor_clean_text(profile.get("twitter_lookup_updated_at")) or twitter_monitor_utc_now_iso(),
        "source": deepcopy(profile.get("source") if isinstance(profile.get("source"), dict) else {}),
    }


def _twitter_monitor_card_avatar_available(card: Dict[str, Any]) -> bool:
    avatar_mime = str(card.get("twitter_avatar_mime") or "").strip()
    avatar_extension = str(card.get("twitter_avatar_extension") or "").strip()
    if not avatar_mime or not avatar_extension or not str(card.get("twitter_avatar_updated_at") or "").strip():
        return False
    avatar_file = next(
        (
            path for path in list_twitter_monitor_card_avatar_files(card.get("twitter_card_id"))
            if path.suffix.lower().lstrip(".") == avatar_extension
        ),
        None,
    )
    return bool(avatar_file is not None and avatar_file.exists())


def _twitter_monitor_card_public_snapshot(card: Dict[str, Any]) -> Dict[str, Any]:
    snapshot = deepcopy(card)
    snapshot.pop("twitter_account_id", None)
    snapshot["twitter_avatar_available"] = _twitter_monitor_card_avatar_available(snapshot)
    return snapshot


def _twitter_monitor_clean_id_list(raw_values: Any) -> List[str]:
    if not isinstance(raw_values, list):
        return []
    result: List[str] = []
    for item in raw_values:
        normalized = normalize_twitter_monitor_id(item)
        if normalized and normalized not in result:
            result.append(normalized)
    return result


def _twitter_monitor_clean_text_list(raw_values: Any) -> List[str]:
    if isinstance(raw_values, list):
        source_values = raw_values
    else:
        source_values = str(raw_values or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    result: List[str] = []
    for item in source_values:
        for part in str(item or "").split(","):
            text = part.strip()
            if text and text not in result:
                result.append(text)
    return result


def _twitter_monitor_clean_content_modes(raw_values: Any) -> List[str]:
    requested_modes = set()
    if isinstance(raw_values, list):
        requested_modes = {str(item or "").strip().lower() for item in raw_values}
    content_modes = [mode for mode in TWITTER_MONITOR_CONTENT_MODE_ORDER if mode in requested_modes]
    return [] if len(content_modes) == len(TWITTER_MONITOR_CONTENT_MODE_ORDER) else content_modes


def _twitter_monitor_normalize_push_engine(raw_value: Any) -> str:
    engine = str(raw_value or TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM).strip().lower()
    return engine if engine in TWITTER_MONITOR_PUSH_ENGINES else TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM


def _twitter_monitor_clean_activity_event_types(raw_values: Any) -> List[str]:
    result: List[str] = []
    for item in _twitter_monitor_clean_text_list(raw_values):
        event_type = item.strip().lower()
        if event_type in TWITTER_MONITOR_ACTIVITY_PUBLIC_EVENT_TYPES and event_type not in result:
            result.append(event_type)
    return result


def _twitter_monitor_keyword_mode(raw_value: Any) -> str:
    return "on" if str(raw_value or "").strip().lower() == "on" else "off"


def _twitter_monitor_clean_keyword_fields(raw_values: Any) -> List[str]:
    if not isinstance(raw_values, list):
        return []
    return list(dict.fromkeys(text for item in raw_values if (text := str(item or "").strip())))


def _twitter_monitor_clean_activity_local_filters(raw_value: Any) -> Dict[str, Any]:
    source = raw_value if isinstance(raw_value, dict) else {}
    mode = _twitter_monitor_keyword_mode(source.get("mode") or source.get("keywordMode"))
    blacklist_text = _twitter_monitor_clean_text(source.get("blacklist_text") or source.get("blacklistText"))
    whitelist_text = _twitter_monitor_clean_text(source.get("whitelist_text") or source.get("whitelistText"))
    blacklist_keywords = _twitter_monitor_clean_keyword_fields(
        source.get("negative_keywords") or source.get("negativeKeywords")
    )
    whitelist_keywords = _twitter_monitor_clean_keyword_fields(source.get("keywords"))
    if mode != "on":
        blacklist_text = ""
        whitelist_text = ""
        blacklist_keywords = []
        whitelist_keywords = []
    return {
        "mode": mode,
        "blacklist_text": blacklist_text,
        "whitelist_text": whitelist_text,
        "keywords": whitelist_keywords,
        "negative_keywords": blacklist_keywords,
        "use_global_keywords": bool(source.get("use_global_keywords", source.get("useGlobalKeywords", True))),
    }


def _twitter_monitor_disabled_activity_local_filters() -> Dict[str, Any]:
    return {
        "mode": "off",
        "blacklist_text": "",
        "whitelist_text": "",
        "keywords": [],
        "negative_keywords": [],
        "use_global_keywords": True,
    }


def _twitter_monitor_empty_global_keywords() -> Dict[str, Any]:
    return {
        "blacklist_text": "",
        "blacklist_keywords": [],
        "whitelist_text": "",
        "whitelist_keywords": [],
        "updated_at": "",
    }


def _twitter_monitor_normalize_global_keywords(
    raw_value: Any,
    *,
    updated_at: str = "",
) -> Dict[str, Any]:
    source = raw_value if isinstance(raw_value, dict) else {}
    return {
        "blacklist_text": _twitter_monitor_clean_text(source.get("blacklist_text") or source.get("blacklistText")),
        "blacklist_keywords": _twitter_monitor_clean_keyword_fields(
            source.get("blacklist_keywords") or source.get("blacklistKeywords")
        ),
        "whitelist_text": _twitter_monitor_clean_text(source.get("whitelist_text") or source.get("whitelistText")),
        "whitelist_keywords": _twitter_monitor_clean_keyword_fields(
            source.get("whitelist_keywords") or source.get("whitelistKeywords")
        ),
        "updated_at": updated_at or _twitter_monitor_clean_text(source.get("updated_at") or source.get("updatedAt")),
    }


def _twitter_monitor_normalize_task_group_id(raw_value: Any) -> str:
    text = str(raw_value or "").strip()
    return "".join(ch for ch in text if ch.isalnum() or ch in {"_", "-"})



class TwitterMonitorStore:
    def __init__(self) -> None:
        self.twitter_store_lock = threading.RLock()
        ensure_twitter_monitor_dirs()
        self.twitter_payload = self._load_twitter_payload()
        self.id_pools = {
            "task": IdPool("twitter_task", suffix="x", occupied=self.twitter_payload["twitter_monitor_tasks"]),
            "card": IdPool("twitter_card", length=10, prefix="twittercard_", occupied=self.twitter_payload["twitter_monitor_cards"]),
            "group": IdPool("twitter_group", length=8, prefix="twitter_task_group_", alphabet="0123456789abcdef", occupied=(group["twitter_task_group_id"] for group in self.twitter_payload["twitter_monitor_task_groups"])),
        }

    def _load_twitter_payload(self) -> Dict[str, Any]:
        try:
            raw_payload = json.loads(TWITTER_MONITOR_DATA_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            if getattr(self, "twitter_payload", {}).get("twitter_accounts"):
                raise MonitorCredentialError("monitor_credentials_storage_changed") from None
            return _twitter_monitor_empty_payload()
        if not isinstance(raw_payload, dict) or raw_payload.get("version") != TWITTER_MONITOR_DATA_VERSION:
            raise RuntimeError("twitter_monitor_data_version_invalid")
        return raw_payload

    def _write_twitter_payload_locked(self) -> None:
        ensure_twitter_monitor_dirs()
        write_json_atomically(TWITTER_MONITOR_DATA_PATH, self.twitter_payload)

    def reload_twitter_payload(self) -> Dict[str, Any]:
        with self.twitter_store_lock:
            self.twitter_payload = self._load_twitter_payload()
            self.id_pools["task"].seed(self.twitter_payload["twitter_monitor_tasks"], refill=False)
            self.id_pools["card"].seed(self.twitter_payload["twitter_monitor_cards"], refill=False)
            self.id_pools["group"].seed((group["twitter_task_group_id"] for group in self.twitter_payload["twitter_monitor_task_groups"]), refill=False)
            return deepcopy(self.twitter_payload)

    def _twitter_account_public_snapshot(self, twitter_account: Dict[str, Any]) -> Dict[str, Any]:
        account = deepcopy(twitter_account)
        bearer_token = twitter_monitor_credentials.decrypt(account.get("encrypted_bearer_token"))
        account.pop("encrypted_bearer_token", None)
        account["bearer_token_masked"] = _twitter_monitor_mask_secret(bearer_token)
        account["authorized"] = bool(bearer_token)
        return account

    def get_twitter_account_bearer_token(self, twitter_account: Dict[str, Any]) -> str:
        return twitter_monitor_credentials.decrypt(twitter_account.get("encrypted_bearer_token"))

    def load_twitter_runtime_accounts(self) -> list[tuple[dict, str]]:
        return twitter_monitor_credentials.read_accounts(self.reload_twitter_payload())

    def list_twitter_accounts(self) -> List[Dict[str, Any]]:
        with self.twitter_store_lock:
            return [self._twitter_account_public_snapshot(account) for account in self.twitter_payload["twitter_accounts"].values()]

    def list_twitter_account_layout_rows(self) -> List[Dict[str, Any]]:
        with self.twitter_store_lock:
            return deepcopy(self.twitter_payload["twitter_account_layout_rows"])

    def get_twitter_account(self, twitter_account_id: str) -> Optional[Dict[str, Any]]:
        normalized_id = normalize_twitter_monitor_id(twitter_account_id)
        with self.twitter_store_lock:
            account = self.twitter_payload["twitter_accounts"].get(normalized_id)
            return deepcopy(account) if isinstance(account, dict) else None

    def get_twitter_account_public_snapshot(self, twitter_account_id: str) -> Optional[Dict[str, Any]]:
        account = self.get_twitter_account(twitter_account_id)
        return self._twitter_account_public_snapshot(account) if isinstance(account, dict) else None

    def create_twitter_account(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        label = str(payload.get("label") or "").strip()
        if not label:
            raise ValueError("twitter_account_label_required")
        bearer_token = str(payload.get("bearer_token") or payload.get("bearerToken") or "").strip()
        if not bearer_token:
            raise ValueError("twitter_account_bearer_token_required")
        with self.twitter_store_lock:
            twitter_account_id = generate_twitter_account_id(self.twitter_payload["twitter_accounts"].keys())
            now = twitter_monitor_utc_now_iso()
            account = {
                "twitter_account_id": twitter_account_id,
                "label": label,
                "enabled": bool(payload.get("enabled", True)),
                "encrypted_bearer_token": twitter_monitor_credentials.encrypt(
                    bearer_token, self.twitter_payload, self._load_twitter_payload,
                ),
                "created_at": now,
                "updated_at": now,
            }
            snapshot = self._twitter_account_public_snapshot(account)
            twitter_monitor_credentials.save_account(TWITTER_MONITOR_DATA_PATH, self.twitter_payload, twitter_account_id, account)
            return snapshot

    def update_twitter_account(
        self, twitter_account_id: str, payload: Dict[str, Any], *, stop_scopes: Optional[Dict[str, set[str]]] = None,
    ) -> Dict[str, Any]:
        normalized_id = normalize_twitter_monitor_id(twitter_account_id)
        with self.twitter_store_lock:
            account = self.twitter_payload["twitter_accounts"].get(normalized_id)
            if not isinstance(account, dict):
                raise KeyError("twitter_account_not_found")
            account = dict(account)
            if payload.get("label") is not None:
                label = str(payload.get("label") or "").strip()
                if not label:
                    raise ValueError("twitter_account_label_required")
                account["label"] = label
            if payload.get("enabled") is not None:
                account["enabled"] = bool(payload.get("enabled"))
            bearer_token = payload.get("bearer_token")
            if bearer_token is None:
                bearer_token = payload.get("bearerToken")
            if bearer_token is not None:
                token_text = str(bearer_token or "").strip()
                if not token_text:
                    raise ValueError("twitter_account_bearer_token_required")
                account["encrypted_bearer_token"] = twitter_monitor_credentials.encrypt(
                    token_text, self.twitter_payload, self._load_twitter_payload,
                )
            account["updated_at"] = twitter_monitor_utc_now_iso()
            snapshot = self._twitter_account_public_snapshot(account)
            changes = {"twitter_accounts": {**self.twitter_payload["twitter_accounts"], normalized_id: account}}
            if stop_scopes:
                # Persist the disabled account and both engines' outstanding work together.
                state = deepcopy(self.twitter_payload["twitter_monitor_service_state"])
                pending = state.setdefault("remote_cleanup", {})
                for engine_key, scopes in stop_scopes.items():
                    pending.setdefault(engine_key, {}).update(dict.fromkeys(scopes, uuid4().hex))
                changes["twitter_monitor_service_state"] = state
            twitter_monitor_credentials.save_state(TWITTER_MONITOR_DATA_PATH, self.twitter_payload, changes)
            return snapshot

    def delete_twitter_account(self, twitter_account_id: str) -> Dict[str, Any]:
        normalized_id = normalize_twitter_monitor_id(twitter_account_id)
        with self.twitter_store_lock:
            accounts = dict(self.twitter_payload["twitter_accounts"])
            removed = accounts.pop(normalized_id, None)
            if not isinstance(removed, dict):
                raise KeyError("twitter_account_not_found")
            snapshot = self._twitter_account_public_snapshot(removed)
            rows = [
                {
                    **row,
                    "items": [
                        item for item in row.get("items", [])
                        if normalize_twitter_monitor_id(item) != normalized_id
                    ],
                }
                for row in self.twitter_payload["twitter_account_layout_rows"]
                if isinstance(row, dict)
            ]
            twitter_monitor_credentials.save_state(TWITTER_MONITOR_DATA_PATH, self.twitter_payload, {
                "twitter_accounts": accounts, "twitter_account_layout_rows": rows,
            })
            return snapshot

    def save_twitter_account_layout_rows(self, rows: Any) -> List[Dict[str, Any]]:
        with self.twitter_store_lock:
            valid_account_ids = set(self.twitter_payload["twitter_accounts"].keys())
            normalized_rows: List[Dict[str, Any]] = []
            if isinstance(rows, list):
                for index, row in enumerate(rows):
                    if not isinstance(row, dict):
                        continue
                    items: List[str] = []
                    for item in row.get("items") or []:
                        account_id = normalize_twitter_monitor_id(item)
                        if account_id and account_id in valid_account_ids and account_id not in items:
                            items.append(account_id)
                    normalized_rows.append({
                        "id": str(row.get("id") or f"twitter-account-row-{index + 1}").strip(),
                        "items": items,
                        "align": "left",
                    })
            self.twitter_payload["twitter_account_layout_rows"] = normalized_rows
            self._write_twitter_payload_locked()
            return deepcopy(normalized_rows)

    def get_twitter_monitor_global_keywords(self) -> Dict[str, Any]:
        with self.twitter_store_lock:
            if not TWITTER_MONITOR_GLOBAL_KEYWORDS_PATH.exists():
                return _twitter_monitor_empty_global_keywords()
            payload = json.loads(TWITTER_MONITOR_GLOBAL_KEYWORDS_PATH.read_text(encoding="utf-8"))
            return _twitter_monitor_normalize_global_keywords(payload)

    def update_twitter_monitor_global_keywords(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.twitter_store_lock:
            next_keywords = _twitter_monitor_normalize_global_keywords(
                payload,
                updated_at=twitter_monitor_utc_now_iso(),
            )
            validate_keyword_fields(next_keywords["blacklist_keywords"], next_keywords["whitelist_keywords"])
            ensure_twitter_monitor_dirs()
            TWITTER_MONITOR_GLOBAL_KEYWORDS_PATH.write_text(
                json.dumps(next_keywords, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return deepcopy(next_keywords)

    def list_twitter_monitor_cards(self) -> List[Dict[str, Any]]:
        with self.twitter_store_lock:
            return [_twitter_monitor_card_public_snapshot(card) for card in self.twitter_payload["twitter_monitor_cards"].values()]

    def get_twitter_monitor_card(self, twitter_card_id: str) -> Optional[Dict[str, Any]]:
        normalized_id = normalize_twitter_monitor_id(twitter_card_id)
        with self.twitter_store_lock:
            card = self.twitter_payload["twitter_monitor_cards"].get(normalized_id)
            return _twitter_monitor_card_public_snapshot(card) if isinstance(card, dict) else None

    def upsert_twitter_monitor_card(self, payload: Dict[str, Any]) -> tuple[Dict[str, Any], bool]:
        user_profile = _twitter_monitor_clean_user_profile_payload(payload)
        with self.twitter_store_lock:
            for card in self.twitter_payload["twitter_monitor_cards"].values():
                if card["twitter_user_id"] == user_profile["twitter_user_id"]:
                    return self.refresh_twitter_monitor_card(card["twitter_card_id"], user_profile), True
            twitter_card_id = self.id_pools["card"].take()
            now = twitter_monitor_utc_now_iso()
            twitter_username = user_profile["twitter_username"]
            card = {
                "twitter_card_id": twitter_card_id,
                "twitter_card_type": TWITTER_MONITOR_CARD_TYPE_USER,
                "twitter_card_name": user_profile["twitter_display_name"] or twitter_username,
                "twitter_rule_fragment": f"from:{twitter_username}",
                **user_profile,
                "twitter_avatar_mime": "",
                "twitter_avatar_extension": "",
                "twitter_avatar_updated_at": "",
                "created_at": now,
                "updated_at": now,
            }
            self.twitter_payload["twitter_monitor_cards"][twitter_card_id] = card
            self._write_twitter_payload_locked()
            return _twitter_monitor_card_public_snapshot(card), False

    def update_twitter_monitor_card(self, twitter_card_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        normalized_id = normalize_twitter_monitor_id(twitter_card_id)
        with self.twitter_store_lock:
            card = self.twitter_payload["twitter_monitor_cards"].get(normalized_id)
            if not isinstance(card, dict):
                raise KeyError("twitter_monitor_card_not_found")
            if payload.get("name") is not None:
                card["twitter_card_name"] = _twitter_monitor_clean_text(payload.get("name")) or card.get("twitter_card_name") or ""
            card["updated_at"] = twitter_monitor_utc_now_iso()
            self._write_twitter_payload_locked()
            return _twitter_monitor_card_public_snapshot(card)

    def refresh_twitter_monitor_card(self, twitter_card_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        normalized_id = normalize_twitter_monitor_id(twitter_card_id)
        user_profile = _twitter_monitor_clean_user_profile_payload(payload)
        with self.twitter_store_lock:
            card = self.twitter_payload["twitter_monitor_cards"].get(normalized_id)
            if not isinstance(card, dict):
                raise KeyError("twitter_monitor_card_not_found")
            if _twitter_monitor_clean_text(card.get("twitter_user_id")) != user_profile["twitter_user_id"]:
                raise ValueError("twitter_monitor_user_id_mismatch")
            twitter_username = user_profile["twitter_username"]
            card.update({
                "twitter_card_type": TWITTER_MONITOR_CARD_TYPE_USER,
                "twitter_card_name": user_profile["twitter_display_name"] or twitter_username,
                "twitter_rule_fragment": f"from:{twitter_username}",
                **user_profile,
                "updated_at": twitter_monitor_utc_now_iso(),
            })
            self._write_twitter_payload_locked()
            return _twitter_monitor_card_public_snapshot(card)

    def delete_twitter_monitor_card(self, twitter_card_id: str, *, delete_history: bool = False) -> Dict[str, Any]:
        from twitter_monitor.twitter_past_store import twitter_past_store

        normalized_id = normalize_twitter_monitor_id(twitter_card_id)
        with self.twitter_store_lock:
            for task in self.twitter_payload["twitter_monitor_tasks"].values():
                if normalized_id in _twitter_monitor_clean_id_list(task.get("twitter_activity_card_ids")):
                    raise ValueError("twitter_monitor_card_in_use")
            cards = self.twitter_payload["twitter_monitor_cards"]
            removed = cards.get(normalized_id)
            if not isinstance(removed, dict):
                raise KeyError("twitter_monitor_card_not_found")
            target_id = twitter_past_store.archive_id(removed["twitter_user_id"], create=False)
            if twitter_past_store.has_posts(target_id) and not delete_history:
                raise ValueError("twitter_past_delete_confirmation_required")
            if delete_history:
                twitter_past_store.delete_posts(target_id)
            cards.pop(normalized_id)
            self._delete_twitter_monitor_card_avatar_files(normalized_id)
            self._write_twitter_payload_locked()
            return _twitter_monitor_card_public_snapshot(removed)

    def update_twitter_monitor_card_avatar(
        self,
        twitter_card_id: str,
        *,
        avatar_mime: str,
        avatar_extension: str,
    ) -> Dict[str, Any]:
        normalized_id = normalize_twitter_monitor_id(twitter_card_id)
        if not normalized_id:
            raise KeyError("twitter_monitor_card_not_found")
        with self.twitter_store_lock:
            card = self.twitter_payload["twitter_monitor_cards"].get(normalized_id)
            if not isinstance(card, dict):
                raise KeyError("twitter_monitor_card_not_found")
            card["twitter_avatar_mime"] = str(avatar_mime or "").strip()
            card["twitter_avatar_extension"] = str(avatar_extension or "").strip().lower().lstrip(".")
            card["twitter_avatar_updated_at"] = twitter_monitor_utc_now_iso()
            card["updated_at"] = twitter_monitor_utc_now_iso()
            self._write_twitter_payload_locked()
            return _twitter_monitor_card_public_snapshot(card)

    def clear_twitter_monitor_card_avatar(self, twitter_card_id: str) -> Dict[str, Any]:
        normalized_id = normalize_twitter_monitor_id(twitter_card_id)
        if not normalized_id:
            raise KeyError("twitter_monitor_card_not_found")
        with self.twitter_store_lock:
            card = self.twitter_payload["twitter_monitor_cards"].get(normalized_id)
            if not isinstance(card, dict):
                raise KeyError("twitter_monitor_card_not_found")
            self._delete_twitter_monitor_card_avatar_files(normalized_id)
            card["twitter_avatar_mime"] = ""
            card["twitter_avatar_extension"] = ""
            card["twitter_avatar_updated_at"] = ""
            card["updated_at"] = twitter_monitor_utc_now_iso()
            self._write_twitter_payload_locked()
            return _twitter_monitor_card_public_snapshot(card)

    def _delete_twitter_monitor_card_avatar_files(self, twitter_card_id: str) -> None:
        for avatar_file in list_twitter_monitor_card_avatar_files(twitter_card_id):
            try:
                avatar_file.unlink()
            except FileNotFoundError:
                pass

    def _normalize_twitter_monitor_task_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        account_id = normalize_twitter_monitor_id(payload.get("twitter_account_id") or payload.get("twitterAccountId"))
        if not account_id or account_id not in self.twitter_payload["twitter_accounts"]:
            raise ValueError("twitter_monitor_task_account_required")
        push_engine = _twitter_monitor_normalize_push_engine(
            payload.get("twitter_push_engine") or payload.get("twitterPushEngine")
        )
        raw_content_modes = payload.get("twitter_content_modes")
        if raw_content_modes is None:
            raw_content_modes = payload.get("twitterContentModes")
        content_modes = _twitter_monitor_clean_content_modes(raw_content_modes)
        activity_card_ids = [
            card_id
            for card_id in _twitter_monitor_clean_id_list(
                payload.get("twitter_activity_card_ids") or payload.get("twitterActivityCardIds")
            )
            if card_id in self.twitter_payload["twitter_monitor_cards"]
        ]
        expected_activity_user_ids: List[str] = []
        for card_id in activity_card_ids:
            card = self.twitter_payload["twitter_monitor_cards"].get(card_id)
            user_id = _twitter_monitor_clean_text((card or {}).get("twitter_user_id"))
            if user_id and user_id not in expected_activity_user_ids:
                expected_activity_user_ids.append(user_id)
        activity_user_ids = _twitter_monitor_clean_id_list(
            payload.get("twitter_activity_user_ids") or payload.get("twitterActivityUserIds")
        )
        if activity_user_ids != expected_activity_user_ids:
            raise ValueError("twitter_monitor_activity_user_id_required")
        visual_rules = payload.get("twitter_visual_rules")
        if visual_rules is None:
            visual_rules = payload.get("twitterVisualRules")
        if not isinstance(visual_rules, (dict, list)):
            visual_rules = {}
        activity_local_filters = payload.get("twitter_activity_local_filters")
        if activity_local_filters is None:
            activity_local_filters = payload.get("twitterActivityLocalFilters")
        activity_event_types = _twitter_monitor_clean_activity_event_types(
            payload.get("twitter_activity_event_types") or payload.get("twitterActivityEventTypes")
        )
        if push_engine == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
            if len(activity_event_types) != 1:
                raise ValueError("twitter_monitor_activity_event_type_required")
            if len(activity_card_ids) != 1:
                raise ValueError("twitter_monitor_activity_card_required")
            if len(activity_user_ids) != 1:
                raise ValueError("twitter_monitor_activity_user_id_required")
        is_activity = push_engine == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API
        activity_event_type = activity_event_types[0] if is_activity else ""
        media_download_enabled = (
            not is_activity or activity_event_type in TWITTER_MONITOR_ACTIVITY_MEDIA_EVENTS
        ) and bool(payload.get(
            "twitter_enable_media",
            payload.get("twitterEnableMedia", activity_event_type in TWITTER_MONITOR_ACTIVITY_IMAGE_EVENTS),
        ))
        normalized_activity_local_filters = _twitter_monitor_clean_activity_local_filters(activity_local_filters)
        if (
            push_engine != TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API
            or not activity_event_types
            or activity_event_types[0] not in TWITTER_MONITOR_ACTIVITY_LOCAL_FILTER_EVENT_TYPES
        ):
            normalized_activity_local_filters = _twitter_monitor_disabled_activity_local_filters()
        if normalized_activity_local_filters["mode"] == "on":
            validate_keyword_fields(
                normalized_activity_local_filters["negative_keywords"],
                normalized_activity_local_filters["keywords"],
            )
        if is_activity and activity_event_type == "post.delete":
            if normalized_activity_local_filters["mode"] == "off":
                post_id = activity_local_filters.get("deleted_post_id", "") if isinstance(activity_local_filters, dict) else ""
                if not isinstance(post_id, str) or (post_id and not re.fullmatch(r"[1-9][0-9]{0,18}", post_id)):
                    raise ValueError("twitter_monitor_activity_deleted_post_id_invalid")
                if post_id:
                    normalized_activity_local_filters["deleted_post_id"] = post_id
            budget_amount = 0.0
        else:
            budget_amount = _twitter_monitor_clean_amount(
                payload.get("twitter_task_budget_amount", payload.get("twitterTaskBudgetAmount"))
            )
        consumed_amount = _twitter_monitor_clean_amount(
            payload.get("twitter_task_consumed_amount", payload.get("twitterTaskConsumedAmount"))
        ) or 0.0
        limit_mode = _twitter_monitor_clean_task_limit_mode(
            payload.get("twitter_task_limit_mode", payload.get("twitterTaskLimitMode"))
        )
        push_limit_count = _twitter_monitor_clean_positive_count(
            payload.get("twitter_task_push_limit_count", payload.get("twitterTaskPushLimitCount"))
        )
        push_count = _twitter_monitor_clean_positive_count(
            payload.get("twitter_task_push_count", payload.get("twitterTaskPushCount"))
        )
        enabled = bool(payload.get("enabled", True))
        normalized_task = {
            "description": _twitter_monitor_clean_text(payload.get("description")),
            "enabled": enabled,
            "twitter_push_engine": push_engine,
            "twitter_task_alias": _twitter_monitor_clean_text(payload.get("twitter_task_alias") or payload.get("twitterTaskAlias")),
            "twitter_account_id": account_id,
            "twitter_task_group_id": _twitter_monitor_normalize_task_group_id(
                payload.get("twitter_task_group_id") or payload.get("twitterTaskGroupId")
            ),
            "twitter_content_modes": content_modes,
            "twitter_visual_rules": deepcopy(visual_rules),
            "twitter_rule_preview": _twitter_monitor_clean_text(payload.get("twitter_rule_preview") or payload.get("twitterRulePreview")),
            "twitter_activity_event_types": activity_event_types,
            "twitter_activity_card_ids": activity_card_ids,
            "twitter_activity_user_ids": activity_user_ids,
            "twitter_activity_local_filters": normalized_activity_local_filters,
            "twitter_activity_post_filter": normalize_post_filter(payload.get("twitter_activity_post_filter"))
            if push_engine == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API and activity_event_types == ["post.create"]
            else {},
            "twitter_activity_rule_preview": _twitter_monitor_clean_text(
                payload.get("twitter_activity_rule_preview") or payload.get("twitterActivityRulePreview")
            ),
            "notification": SocialMonitorNotification.model_validate(payload.get("notification", {})).model_dump(),
            "twitter_enable_message_record": True,
            "twitter_enable_media": media_download_enabled,
            "twitter_task_limit_mode": limit_mode,
            "twitter_task_budget_amount": budget_amount,
            "twitter_task_consumed_amount": round(consumed_amount, 6),
            "twitter_task_push_limit_count": push_limit_count,
            "twitter_task_push_count": push_count or 0,
            "twitter_task_limit_paused": bool(
                payload.get("twitter_task_limit_paused", payload.get("twitterTaskLimitPaused", False))
            ),
            "twitter_task_limit_pause_mode": _twitter_monitor_clean_task_limit_mode(
                payload.get("twitter_task_limit_pause_mode", payload.get("twitterTaskLimitPauseMode"))
            )
            if bool(payload.get("twitter_task_limit_paused", payload.get("twitterTaskLimitPaused", False)))
            else "",
            "twitter_rule_field_ids": _twitter_monitor_clean_rule_field_ids(
                payload.get("twitter_rule_field_ids") or payload.get("twitterRuleFieldIds")
            ),
        }
        _twitter_monitor_apply_task_limit_pause(normalized_task)
        return normalized_task

    def list_twitter_monitor_tasks(self) -> List[Dict[str, Any]]:
        with self.twitter_store_lock:
            self._ensure_twitter_task_groups_locked()
            return [deepcopy(task) for task in self.twitter_payload["twitter_monitor_tasks"].values()]

    def get_twitter_monitor_task(self, twitter_monitor_task_id: str) -> Optional[Dict[str, Any]]:
        normalized_id = normalize_twitter_monitor_id(twitter_monitor_task_id)
        with self.twitter_store_lock:
            task = self.twitter_payload["twitter_monitor_tasks"].get(normalized_id)
            return deepcopy(task) if isinstance(task, dict) else None

    def create_twitter_monitor_task(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.twitter_store_lock:
            self._ensure_twitter_task_groups_locked()
            task_id = self.id_pools["task"].take()
            now = twitter_monitor_utc_now_iso()
            task = self._normalize_twitter_monitor_task_payload(payload)
            group_id = self._append_twitter_task_to_group_locked(
                task_id,
                task.get("twitter_task_group_id") or self.twitter_payload["twitter_monitor_default_task_group_id"],
                insert_at_start=True,
            )
            task.update({
                "twitter_monitor_task_id": task_id,
                "twitter_task_group_id": group_id,
                "created_at": now,
                "updated_at": now,
                "last_triggered_at": "",
                "twitter_trigger_count": 0,
                "twitter_activity_event_push_count": 0,
            })
            self.twitter_payload["twitter_monitor_tasks"][task_id] = task
            self._write_twitter_payload_locked()
            return deepcopy(task)

    def update_twitter_monitor_task(self, twitter_monitor_task_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        normalized_id = normalize_twitter_monitor_id(twitter_monitor_task_id)
        if not is_twitter_monitor_task_id(normalized_id):
            raise ValueError("twitter_monitor_task_id_invalid")
        with self.twitter_store_lock:
            self._ensure_twitter_task_groups_locked()
            task = self.twitter_payload["twitter_monitor_tasks"].get(normalized_id)
            if not isinstance(task, dict):
                raise KeyError("twitter_monitor_task_not_found")
            update_payload = {key: value for key, value in payload.items() if value is not None}
            if "notification" in update_payload:
                update_payload["notification"] = {**task["notification"], **update_payload["notification"]}
            normalized_update = self._normalize_twitter_monitor_task_payload({**task, **update_payload})
            current_limit_mode = _twitter_monitor_clean_task_limit_mode(task.get("twitter_task_limit_mode"))
            next_limit_mode = _twitter_monitor_clean_task_limit_mode(normalized_update.get("twitter_task_limit_mode"))
            updated_limit_mode = next_limit_mode != current_limit_mode
            current_budget_amount = _twitter_monitor_clean_amount(task.get("twitter_task_budget_amount"))
            next_budget_amount = _twitter_monitor_clean_amount(normalized_update.get("twitter_task_budget_amount"))
            updated_budget = next_budget_amount != current_budget_amount
            current_push_limit_count = _twitter_monitor_clean_positive_count(task.get("twitter_task_push_limit_count"))
            next_push_limit_count = _twitter_monitor_clean_positive_count(normalized_update.get("twitter_task_push_limit_count"))
            updated_count = next_push_limit_count != current_push_limit_count
            requested_enable = "enabled" in update_payload and bool(update_payload.get("enabled"))
            pause_mode = _twitter_monitor_task_limit_pause_mode(normalized_update)
            if pause_mode == TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT and (updated_budget or updated_limit_mode):
                raise ValueError("twitter_monitor_task_budget_must_exceed_consumed_amount")
            if pause_mode == TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT and (updated_count or updated_limit_mode):
                raise ValueError("twitter_monitor_task_count_must_exceed_push_count")
            if requested_enable and pause_mode:
                raise ValueError("twitter_monitor_task_limit_must_exceed_current_usage")
            group_id = self._append_twitter_task_to_group_locked(
                normalized_id,
                normalized_update.get("twitter_task_group_id") or task.get("twitter_task_group_id"),
            )
            normalized_update.update({
                "twitter_monitor_task_id": normalized_id,
                "twitter_task_group_id": group_id,
                "created_at": task.get("created_at") or twitter_monitor_utc_now_iso(),
                "updated_at": twitter_monitor_utc_now_iso(),
                "last_triggered_at": task.get("last_triggered_at") or "",
                "twitter_trigger_count": int(task.get("twitter_trigger_count") or 0),
                "twitter_activity_event_push_count": int(task.get("twitter_activity_event_push_count") or 0),
            })
            self.twitter_payload["twitter_monitor_tasks"][normalized_id] = normalized_update
            self._write_twitter_payload_locked()
            return deepcopy(normalized_update)

    def pause_twitter_account_tasks(self, account_id: str) -> Dict[str, Any]:
        with self.twitter_store_lock:
            self._ensure_twitter_task_groups_locked()
            now = twitter_monitor_utc_now_iso()
            paused_task_ids: List[str] = []
            changed = False
            for task_id, task in self.twitter_payload["twitter_monitor_tasks"].items():
                normalized_task_id = normalize_twitter_monitor_id(task_id)
                if not normalized_task_id or not isinstance(task, dict) or not task.get("enabled"):
                    continue
                if task["twitter_account_id"] != account_id:
                    continue
                paused_task_ids.append(normalized_task_id)
                task["enabled"] = False
                task["updated_at"] = now
                changed = True
            if changed:
                self._write_twitter_payload_locked()
            return {
                "paused_task_ids": paused_task_ids,
                "paused_count": len(paused_task_ids),
                "updated_at": now,
            }

    def delete_twitter_monitor_task(self, twitter_monitor_task_id: str) -> Dict[str, Any]:
        normalized_id = normalize_twitter_monitor_id(twitter_monitor_task_id)
        with self.twitter_store_lock:
            self._ensure_twitter_task_groups_locked()
            removed = self.twitter_payload["twitter_monitor_tasks"].pop(normalized_id, None)
            if not isinstance(removed, dict):
                raise KeyError("twitter_monitor_task_not_found")
            self._remove_twitter_task_from_groups_locked(normalized_id)
            self._write_twitter_payload_locked()
            return deepcopy(removed)

    def add_twitter_monitor_activity_push(
        self, twitter_event: Dict[str, Any], *, on_limit_pause: Optional[Callable[[], None]] = None
    ) -> Dict[str, Any]:
        with self.twitter_store_lock:
            task_id = normalize_twitter_monitor_id(twitter_event.get("twitter_monitor_task_id"))
            task = self.twitter_payload["twitter_monitor_tasks"].get(task_id)
            event_snapshot = deepcopy(twitter_event)
            if not isinstance(task, dict):
                return event_snapshot
            if str(task.get("twitter_push_engine") or "").strip().lower() != TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
                return event_snapshot
            event_snapshot["twitter_push_engine"] = TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API
            event_cost = _twitter_monitor_event_cost(event_snapshot, task)
            consumed_amount = round(float(task.get("twitter_task_consumed_amount") or 0.0) + event_cost, 6)
            budget_amount = _twitter_monitor_clean_amount(task.get("twitter_task_budget_amount"))
            activity_push_count = int(task.get("twitter_activity_event_push_count") or 0) + 1
            task_push_count = _twitter_monitor_task_push_count(task) + 1
            task["twitter_activity_event_push_count"] = activity_push_count
            task["twitter_task_push_count"] = task_push_count
            task["twitter_task_consumed_amount"] = consumed_amount
            task["updated_at"] = twitter_monitor_utc_now_iso()
            event_snapshot["twitter_task_event_cost"] = event_cost
            event_snapshot["twitter_task_consumed_amount"] = consumed_amount
            event_snapshot["twitter_task_budget_amount"] = budget_amount
            event_snapshot["twitter_task_limit_mode"] = _twitter_monitor_clean_task_limit_mode(
                task.get("twitter_task_limit_mode")
            )
            event_snapshot["twitter_task_push_limit_count"] = _twitter_monitor_clean_positive_count(
                task.get("twitter_task_push_limit_count")
            )
            event_snapshot["twitter_task_push_count"] = task_push_count
            event_snapshot["twitter_activity_event_push_count"] = activity_push_count
            event_snapshot["twitter_activity_push_recorded"] = True
            if _twitter_monitor_apply_task_limit_pause_snapshot(task, event_snapshot) and on_limit_pause:
                on_limit_pause()
            self._write_twitter_payload_locked()
            return deepcopy(event_snapshot)

    def add_twitter_monitor_event(
        self, twitter_event: Dict[str, Any], *, on_limit_pause: Optional[Callable[[], None]] = None
    ) -> Dict[str, Any]:
        with self.twitter_store_lock:
            events = self.twitter_payload["twitter_monitor_events"]
            if not isinstance(events, list):
                events = []
                self.twitter_payload["twitter_monitor_events"] = events
            task_id = normalize_twitter_monitor_id(twitter_event.get("twitter_monitor_task_id"))
            task = self.twitter_payload["twitter_monitor_tasks"].get(task_id)
            event_snapshot = deepcopy(twitter_event)
            if isinstance(task, dict):
                budget_amount = _twitter_monitor_clean_amount(task.get("twitter_task_budget_amount"))
                push_recorded = bool(event_snapshot.get("twitter_activity_push_recorded"))
                if push_recorded:
                    event_cost = float(event_snapshot.get("twitter_task_event_cost") or 0.0)
                    consumed_amount = round(float(task.get("twitter_task_consumed_amount") or 0.0), 6)
                    push_count = _twitter_monitor_task_push_count(task)
                else:
                    event_cost = _twitter_monitor_event_cost(event_snapshot, task)
                    consumed_amount = round(float(task.get("twitter_task_consumed_amount") or 0.0) + event_cost, 6)
                    push_count = _twitter_monitor_task_push_count(task) + 1
                    task["twitter_task_push_count"] = push_count
                    if str(task.get("twitter_push_engine") or "").strip().lower() == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
                        task["twitter_activity_event_push_count"] = int(task.get("twitter_activity_event_push_count") or 0) + 1
                task["last_triggered_at"] = str(twitter_event.get("received_at") or "")
                task["twitter_trigger_count"] = int(task.get("twitter_trigger_count") or 0) + 1
                task["twitter_task_consumed_amount"] = consumed_amount
                event_snapshot["twitter_task_event_cost"] = event_cost
                event_snapshot["twitter_task_consumed_amount"] = consumed_amount
                event_snapshot["twitter_task_budget_amount"] = budget_amount
                event_snapshot["twitter_task_limit_mode"] = _twitter_monitor_clean_task_limit_mode(
                    task.get("twitter_task_limit_mode")
                )
                event_snapshot["twitter_task_push_limit_count"] = _twitter_monitor_clean_positive_count(
                    task.get("twitter_task_push_limit_count")
                )
                event_snapshot["twitter_task_push_count"] = push_count
                event_snapshot["twitter_activity_event_push_count"] = int(task.get("twitter_activity_event_push_count") or 0)
                limit_paused = _twitter_monitor_apply_task_limit_pause_snapshot(task, event_snapshot)
                task["updated_at"] = twitter_monitor_utc_now_iso()
            events.append(deepcopy(event_snapshot))
            if len(events) > TWITTER_MONITOR_EVENT_LIMIT:
                del events[0: len(events) - TWITTER_MONITOR_EVENT_LIMIT]
            if isinstance(task, dict) and limit_paused and not push_recorded and on_limit_pause:
                on_limit_pause()
            self._write_twitter_payload_locked()
            return deepcopy(event_snapshot)

    def list_twitter_monitor_events(self, *, twitter_monitor_task_id: str = "", limit: int = 200) -> List[Dict[str, Any]]:
        normalized_task_id = normalize_twitter_monitor_id(twitter_monitor_task_id)
        with self.twitter_store_lock:
            events = self.twitter_payload.get("twitter_monitor_events")
            if not isinstance(events, list):
                return []
            filtered_events = [
                deepcopy(item)
                for item in events
                if not normalized_task_id or normalize_twitter_monitor_id(item.get("twitter_monitor_task_id")) == normalized_task_id
            ]
            return filtered_events[-max(1, min(int(limit or 200), TWITTER_MONITOR_EVENT_LIMIT)):]

    def set_twitter_runtime_enabled(self, enabled: bool) -> Dict[str, Any]:
        with self.twitter_store_lock:
            service_state = dict(self.twitter_payload["twitter_monitor_service_state"])
            service_state["runtime_enabled"] = bool(enabled)
            service_state["updated_at"] = twitter_monitor_utc_now_iso()
            twitter_monitor_credentials.save_state(TWITTER_MONITOR_DATA_PATH, self.twitter_payload, {"twitter_monitor_service_state": service_state})
            return deepcopy(service_state)

    def get_twitter_service_state(self) -> Dict[str, Any]:
        with self.twitter_store_lock:
            return deepcopy(self.twitter_payload["twitter_monitor_service_state"])

    def get_twitter_remote_cleanup(self) -> Dict[str, Dict[str, str]]:
        with self.twitter_store_lock:
            return deepcopy(self.twitter_payload["twitter_monitor_service_state"].get("remote_cleanup", {}))

    def queue_twitter_remote_cleanup(self, engine_key: str, scopes: set[str]) -> None:
        if not scopes:
            return
        with self.twitter_store_lock:
            pending = self.twitter_payload["twitter_monitor_service_state"].setdefault("remote_cleanup", {})
            pending.setdefault(engine_key, {}).update(dict.fromkeys(scopes, uuid4().hex))
            self._write_twitter_payload_locked()

    def confirm_twitter_remote_cleanup(self, engine_key: str, confirmed: Dict[str, str]) -> set[str]:
        with self.twitter_store_lock:
            pending = self.twitter_payload["twitter_monitor_service_state"].get("remote_cleanup", {})
            engine_pending = pending.get(engine_key, {})
            remaining = {scope: revision for scope, revision in engine_pending.items() if confirmed.get(scope) != revision}
            if remaining == engine_pending:
                return set()
            if remaining:
                pending[engine_key] = remaining
            else:
                pending.pop(engine_key)
            self._write_twitter_payload_locked()
            return set(engine_pending) - set(remaining)

    def get_twitter_log_settings(self) -> Dict[str, Any]:
        with self.twitter_store_lock:
            return deepcopy(self.twitter_payload["twitter_monitor_log_settings"])

    def update_twitter_log_settings(
        self,
        *,
        record_enabled: Optional[bool] = None,
        transport_enabled: Optional[bool] = None,
    ) -> Dict[str, Any]:
        with self.twitter_store_lock:
            settings = self.twitter_payload["twitter_monitor_log_settings"]
            next_record_enabled = bool(settings.get("record_enabled", True)) if record_enabled is None else bool(record_enabled)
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
            settings["updated_at"] = twitter_monitor_utc_now_iso()
            self._write_twitter_payload_locked()
            return deepcopy(settings)

    def _get_twitter_task_group_index_locked(self, twitter_task_group_id: str) -> int:
        normalized_group_id = _twitter_monitor_normalize_task_group_id(twitter_task_group_id)
        for index, group in enumerate(self.twitter_payload["twitter_monitor_task_groups"]):
            if isinstance(group, dict) and group.get("twitter_task_group_id") == normalized_group_id:
                return index
        return -1

    def _ensure_twitter_task_groups_locked(self) -> None:
        task_groups = self.twitter_payload.get("twitter_monitor_task_groups")
        if not isinstance(task_groups, list) or not task_groups:
            self.twitter_payload["twitter_monitor_task_groups"] = [_twitter_monitor_default_task_group()]
            self.twitter_payload["twitter_monitor_default_task_group_id"] = TWITTER_MONITOR_DEFAULT_TASK_GROUP_ID
            return
        valid_task_ids = set(self.twitter_payload["twitter_monitor_tasks"].keys())
        seen_group_ids: set[str] = set()
        normalized_groups: List[Dict[str, Any]] = []
        for group in task_groups:
            if not isinstance(group, dict):
                continue
            group_id = _twitter_monitor_normalize_task_group_id(group.get("twitter_task_group_id"))
            if not group_id or group_id in seen_group_ids:
                continue
            seen_group_ids.add(group_id)
            task_ids: List[str] = []
            for raw_task_id in group.get("twitter_task_group_task_ids") or []:
                task_id = normalize_twitter_monitor_id(raw_task_id)
                if task_id in valid_task_ids and task_id not in task_ids:
                    task_ids.append(task_id)
            normalized_groups.append({
                "twitter_task_group_id": group_id,
                "twitter_task_group_title": str(group.get("twitter_task_group_title") or "").strip(),
                "twitter_task_group_collapsed": bool(group.get("twitter_task_group_collapsed")),
                "twitter_task_group_task_ids": task_ids,
                "created_at": str(group.get("created_at") or twitter_monitor_utc_now_iso()),
                "updated_at": str(group.get("updated_at") or twitter_monitor_utc_now_iso()),
            })
        if not normalized_groups:
            normalized_groups = [_twitter_monitor_default_task_group()]
        assigned_task_ids = {task_id for group in normalized_groups for task_id in group.get("twitter_task_group_task_ids") or []}
        for task_id, task in self.twitter_payload["twitter_monitor_tasks"].items():
            if task_id not in assigned_task_ids:
                group_id = str(task.get("twitter_task_group_id") or "").strip()
                group_index = next(
                    (index for index, group in enumerate(normalized_groups) if group.get("twitter_task_group_id") == group_id),
                    0,
                )
                normalized_groups[group_index]["twitter_task_group_task_ids"].append(task_id)
        default_group_id = _twitter_monitor_normalize_task_group_id(self.twitter_payload.get("twitter_monitor_default_task_group_id"))
        if not any(group.get("twitter_task_group_id") == default_group_id for group in normalized_groups):
            default_group_id = str(normalized_groups[0].get("twitter_task_group_id") or TWITTER_MONITOR_DEFAULT_TASK_GROUP_ID)
        self.twitter_payload["twitter_monitor_task_groups"] = normalized_groups
        self.twitter_payload["twitter_monitor_default_task_group_id"] = default_group_id

    def _remove_twitter_task_from_groups_locked(self, twitter_monitor_task_id: str) -> None:
        task_id = normalize_twitter_monitor_id(twitter_monitor_task_id)
        for group in self.twitter_payload["twitter_monitor_task_groups"]:
            if not isinstance(group, dict):
                continue
            group["twitter_task_group_task_ids"] = [
                item for item in group.get("twitter_task_group_task_ids") or []
                if normalize_twitter_monitor_id(item) != task_id
            ]

    def _append_twitter_task_to_group_locked(
        self,
        twitter_monitor_task_id: str,
        twitter_task_group_id: str,
        *,
        insert_at_start: bool = False,
    ) -> str:
        self._ensure_twitter_task_groups_locked()
        task_id = normalize_twitter_monitor_id(twitter_monitor_task_id)
        group_id = _twitter_monitor_normalize_task_group_id(twitter_task_group_id)
        if self._get_twitter_task_group_index_locked(group_id) < 0:
            group_id = str(self.twitter_payload.get("twitter_monitor_default_task_group_id") or "")
        if self._get_twitter_task_group_index_locked(group_id) < 0:
            group_id = TWITTER_MONITOR_DEFAULT_TASK_GROUP_ID
        self._remove_twitter_task_from_groups_locked(task_id)
        group_index = self._get_twitter_task_group_index_locked(group_id)
        task_ids = self.twitter_payload["twitter_monitor_task_groups"][group_index]["twitter_task_group_task_ids"]
        if insert_at_start:
            task_ids.insert(0, task_id)
        else:
            task_ids.append(task_id)
        self.twitter_payload["twitter_monitor_task_groups"][group_index]["updated_at"] = twitter_monitor_utc_now_iso()
        return group_id

    def list_twitter_monitor_task_groups(self) -> List[Dict[str, Any]]:
        with self.twitter_store_lock:
            self._ensure_twitter_task_groups_locked()
            return deepcopy(self.twitter_payload["twitter_monitor_task_groups"])

    def get_twitter_monitor_default_task_group_id(self) -> str:
        with self.twitter_store_lock:
            self._ensure_twitter_task_groups_locked()
            return str(self.twitter_payload.get("twitter_monitor_default_task_group_id") or "")

    def create_twitter_monitor_task_group(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.twitter_store_lock:
            self._ensure_twitter_task_groups_locked()
            group_id = self.id_pools["group"].take()
            title = str(payload.get("twitter_task_group_title") or payload.get("title") or "").strip()
            if not title:
                title = _twitter_monitor_next_task_group_title(self.twitter_payload["twitter_monitor_task_groups"])
            title = _twitter_monitor_unique_task_group_title(
                title,
                self.twitter_payload["twitter_monitor_task_groups"],
            )
            now = twitter_monitor_utc_now_iso()
            group = {
                "twitter_task_group_id": group_id,
                "twitter_task_group_title": title,
                "twitter_task_group_collapsed": bool(payload.get("twitter_task_group_collapsed", False)),
                "twitter_task_group_task_ids": [],
                "created_at": now,
                "updated_at": now,
            }
            self.twitter_payload["twitter_monitor_task_groups"].append(group)
            self.twitter_payload["twitter_monitor_default_task_group_id"] = group_id
            self._write_twitter_payload_locked()
            return deepcopy(group)

    def update_twitter_monitor_task_group(self, twitter_task_group_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        normalized_group_id = _twitter_monitor_normalize_task_group_id(twitter_task_group_id)
        with self.twitter_store_lock:
            self._ensure_twitter_task_groups_locked()
            group_index = self._get_twitter_task_group_index_locked(normalized_group_id)
            if group_index < 0:
                raise KeyError("twitter_monitor_task_group_not_found")
            group = self.twitter_payload["twitter_monitor_task_groups"][group_index]
            title = payload.get("twitter_task_group_title")
            if title is None:
                title = payload.get("title")
            if title is not None and str(title).strip():
                group["twitter_task_group_title"] = _twitter_monitor_unique_task_group_title(
                    title,
                    self.twitter_payload["twitter_monitor_task_groups"],
                    normalized_group_id,
                )
            collapsed = payload.get("twitter_task_group_collapsed")
            if collapsed is None:
                collapsed = payload.get("collapsed")
            if collapsed is not None:
                group["twitter_task_group_collapsed"] = bool(collapsed)
            if payload.get("default") is not None or payload.get("is_default") is not None:
                is_default = bool(payload.get("default") if payload.get("default") is not None else payload.get("is_default"))
                if is_default:
                    self.twitter_payload["twitter_monitor_default_task_group_id"] = normalized_group_id
            group["updated_at"] = twitter_monitor_utc_now_iso()
            self._write_twitter_payload_locked()
            return deepcopy(group)

    def delete_twitter_monitor_task_group(self, twitter_task_group_id: str) -> Dict[str, Any]:
        normalized_group_id = _twitter_monitor_normalize_task_group_id(twitter_task_group_id)
        with self.twitter_store_lock:
            self._ensure_twitter_task_groups_locked()
            group_index = self._get_twitter_task_group_index_locked(normalized_group_id)
            if group_index < 0:
                raise KeyError("twitter_monitor_task_group_not_found")
            default_group_id = str(self.twitter_payload.get("twitter_monitor_default_task_group_id") or "")
            if normalized_group_id == default_group_id:
                raise ValueError("twitter_monitor_default_task_group_delete_forbidden")
            default_group_index = self._get_twitter_task_group_index_locked(default_group_id)
            if default_group_index < 0:
                raise ValueError("twitter_monitor_default_task_group_not_found")
            removed = self.twitter_payload["twitter_monitor_task_groups"].pop(group_index)
            default_group_index = self._get_twitter_task_group_index_locked(default_group_id)
            default_group = self.twitter_payload["twitter_monitor_task_groups"][default_group_index]
            default_task_ids = [
                normalize_twitter_monitor_id(item)
                for item in default_group.get("twitter_task_group_task_ids") or []
                if normalize_twitter_monitor_id(item)
            ]
            default_task_id_set = set(default_task_ids)
            now = twitter_monitor_utc_now_iso()
            for raw_task_id in removed.get("twitter_task_group_task_ids") or []:
                task_id = normalize_twitter_monitor_id(raw_task_id)
                if task_id and task_id not in default_task_id_set:
                    default_task_ids.append(task_id)
                    default_task_id_set.add(task_id)
                task = self.twitter_payload["twitter_monitor_tasks"].get(task_id)
                if isinstance(task, dict):
                    task["twitter_task_group_id"] = default_group_id
                    task["updated_at"] = now
            default_group["twitter_task_group_task_ids"] = default_task_ids
            default_group["updated_at"] = now
            self._write_twitter_payload_locked()
            return deepcopy(removed)

    def save_twitter_monitor_task_group_layout(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.twitter_store_lock:
            self._ensure_twitter_task_groups_locked()
            existing_groups = {
                str(group.get("twitter_task_group_id") or ""): deepcopy(group)
                for group in self.twitter_payload["twitter_monitor_task_groups"]
                if isinstance(group, dict)
            }
            valid_task_ids = set(self.twitter_payload["twitter_monitor_tasks"].keys())
            used_task_ids: set[str] = set()
            normalized_groups: List[Dict[str, Any]] = []
            raw_groups = payload.get("task_groups") or payload.get("taskGroups")
            if not isinstance(raw_groups, list):
                raw_groups = []
            for raw_group in raw_groups:
                if not isinstance(raw_group, dict):
                    continue
                group_id = _twitter_monitor_normalize_task_group_id(raw_group.get("twitter_task_group_id") or raw_group.get("id"))
                existing_group = existing_groups.get(group_id)
                if not group_id or not isinstance(existing_group, dict):
                    continue
                task_ids: List[str] = []
                for raw_task_id in raw_group.get("twitter_task_group_task_ids") or raw_group.get("taskIds") or []:
                    task_id = normalize_twitter_monitor_id(raw_task_id)
                    if task_id in valid_task_ids and task_id not in used_task_ids:
                        used_task_ids.add(task_id)
                        task_ids.append(task_id)
                title = str(
                    raw_group.get("twitter_task_group_title")
                    or raw_group.get("title")
                    or existing_group.get("twitter_task_group_title")
                    or ""
                ).strip()
                if title or group_id != TWITTER_MONITOR_DEFAULT_TASK_GROUP_ID:
                    title = _twitter_monitor_unique_task_group_title(title, normalized_groups)
                normalized_groups.append({
                    **existing_group,
                    "twitter_task_group_title": title,
                    "twitter_task_group_collapsed": bool(
                        raw_group.get("twitter_task_group_collapsed")
                        if raw_group.get("twitter_task_group_collapsed") is not None
                        else raw_group.get("collapsed", existing_group.get("twitter_task_group_collapsed"))
                    ),
                    "twitter_task_group_task_ids": task_ids,
                    "updated_at": twitter_monitor_utc_now_iso(),
                })
            for group_id, existing_group in existing_groups.items():
                if not any(group.get("twitter_task_group_id") == group_id for group in normalized_groups):
                    normalized_groups.append(existing_group)
            if not normalized_groups:
                normalized_groups = [_twitter_monitor_default_task_group()]
            for task_id in valid_task_ids - used_task_ids:
                target_group_id = str(self.twitter_payload["twitter_monitor_tasks"][task_id].get("twitter_task_group_id") or "")
                group_index = next(
                    (index for index, group in enumerate(normalized_groups) if group.get("twitter_task_group_id") == target_group_id),
                    0,
                )
                normalized_groups[group_index]["twitter_task_group_task_ids"].append(task_id)
            default_group_id = _twitter_monitor_normalize_task_group_id(
                payload.get("default_task_group_id") or payload.get("defaultTaskGroupId")
            )
            if not any(group.get("twitter_task_group_id") == default_group_id for group in normalized_groups):
                default_group_id = str(self.twitter_payload.get("twitter_monitor_default_task_group_id") or "")
            if not any(group.get("twitter_task_group_id") == default_group_id for group in normalized_groups):
                default_group_id = str(normalized_groups[0].get("twitter_task_group_id") or "")
            self.twitter_payload["twitter_monitor_task_groups"] = normalized_groups
            self.twitter_payload["twitter_monitor_default_task_group_id"] = default_group_id
            for group in normalized_groups:
                for task_id in group.get("twitter_task_group_task_ids") or []:
                    task = self.twitter_payload["twitter_monitor_tasks"].get(task_id)
                    if isinstance(task, dict):
                        task["twitter_task_group_id"] = group.get("twitter_task_group_id")
                        task["updated_at"] = twitter_monitor_utc_now_iso()
            self._write_twitter_payload_locked()
            return {
                "task_groups": deepcopy(self.twitter_payload["twitter_monitor_task_groups"]),
                "default_task_group_id": default_group_id,
            }


twitter_monitor_store = TwitterMonitorStore()
