"""X monitor service runtime."""

from __future__ import annotations
from main_modules.monitor_archive_store import delete_unused_attachments
from main_modules.social_monitor_keyword_rules import match_keyword_lists, positive_keyword_terms
from twitter_monitor.twitter_monitor_chat_archive import TwitterMonitorChatArchive
from main_app.log_text import log_message
from main_app.social_monitor_log_text import monitor_log_entry, monitor_log_field, monitor_log_switch
from main_app.frontend_i18n import frontend_i18n as fi18n


import asyncio
from copy import deepcopy
from datetime import datetime, timezone
from functools import partial
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlparse

import aiohttp
from PIL import Image

from twitter_monitor.twitter_monitor_credit_guard import (
    TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL,
    twitter_monitor_extract_error_response,
    twitter_monitor_response_indicates_credit_insufficient,
)
from twitter_monitor.twitter_monitor_activity_posts import (
    activity_post_filter_mismatch,
    activity_post_text,
    activity_reposted_post,
    normalize_post_filter,
)
from twitter_monitor.twitter_monitor_bridge import dispatch_twitter_monitor_event
from twitter_monitor.twitter_monitor_filtered_rule import TwitterFilteredRuleKey, twitter_filtered_rule_key
from strategies.alert_modules.social_monitor_notifications import notification_changes, notify_social_monitor_trigger
from twitter_monitor.twitter_monitor_id import normalize_twitter_monitor_id
from twitter_monitor.twitter_monitor_log import (
    TWITTER_MONITOR_LOG_MARKER_BOOT_START,
    twitter_monitor_log,
    twitter_monitor_log_manager,
    write_twitter_monitor_log_marker,
)
from twitter_monitor.twitter_monitor_paths import (
    TWITTER_MONITOR_CHAT_RECORD_DIR,
    TWITTER_MONITOR_CHAT_RECORD_SETTINGS_PATH,
    TWITTER_MONITOR_MEDIA_DIR,
    TWITTER_MONITOR_TASK_FORM_LAYOUT_PATH,
    build_twitter_monitor_card_avatar_path,
    build_twitter_monitor_media_dir,
    ensure_twitter_monitor_dirs,
    list_twitter_monitor_card_avatar_files,
)
from twitter_monitor.twitter_monitor_runner import (
    TwitterActivityAccountRunner,
    TwitterMonitorAccountRunner,
    twitter_activity_subscription_key,
    twitter_remote_scope_id,
)
from twitter_monitor.twitter_monitor_store import (
    TWITTER_MONITOR_ACTIVITY_IMAGE_EVENTS,
    TWITTER_MONITOR_ACTIVITY_LOCAL_FILTER_EVENT_TYPES,
    TWITTER_MONITOR_ACTIVITY_PUBLIC_EVENT_TYPES,
    TWITTER_MONITOR_CONTENT_MODE_ORDER,
    TWITTER_MONITOR_CONTENT_MODES,
    TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM,
    TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API,
    twitter_monitor_store,
    twitter_monitor_utc_now_iso,
)


TWITTER_MONITOR_LOG_TAG_API = "TWITTER-API"
TWITTER_MONITOR_LOG_TAG_ACCOUNT = "TWITTER-ACCOUNT"
TWITTER_MONITOR_LOG_TAG_CARD = "TWITTER-CARD"
TWITTER_MONITOR_LOG_TAG_TASK = "TWITTER-TASK"
TWITTER_MONITOR_LOG_TAG_TASK_GROUP = "TWITTER-TASK-GROUP"
TWITTER_MONITOR_LOG_TAG_CHAT = "TWITTER-CHAT"
TWITTER_MONITOR_LOG_TAG_SYS = "TWITTER-SYS"
TWITTER_MONITOR_REMOTE_CLEANUP_RETRY_SECONDS = 3.0
TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS = 10000
TWITTER_MONITOR_USER_FIELDS = "id,name,username,created_at,description,profile_image_url,url,verified,verified_type,public_metrics"
TWITTER_MONITOR_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{1,15}$")
TWITTER_MONITOR_RULE_LANGUAGE_PATTERN = re.compile(r"^[a-z]{2,3}(?:-[a-z]{2})?$")
TWITTER_MONITOR_RULE_POST_ID_PATTERN = re.compile(r"^\d{1,25}$")
TWITTER_MONITOR_RULE_CASHTAG_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{0,31}$")
TWITTER_MONITOR_RULE_LANGUAGE_CODES = {
    "am", "ar", "hy", "eu", "bn", "bg", "ca", "hr", "cs", "da", "nl", "en", "et",
    "fi", "fr", "ka", "de", "el", "gu", "iw", "hi", "hu", "in", "it", "ja", "kn",
    "ko", "lv", "lt", "ml", "mr", "no", "fa", "pl", "pt", "ro", "ru", "sr",
    "zh-cn", "sk", "sl", "es", "sv", "ta", "te", "th", "zh-tw", "tr", "uk", "ur",
    "vi",
}
TWITTER_MONITOR_CONTENT_FEATURES = {"hashtags", "cashtags", "links", "mentions", "media", "images", "video_link", "geo"}
TWITTER_MONITOR_EXCLUDED_CONTENT_FEATURE_FIELD_REQUIREMENTS = {
    "hashtags": ("hashtags",),
    "cashtags": ("cashtags",),
    "mentions": ("mentions",),
    "links": ("urls",),
}
TWITTER_MONITOR_FILTERED_RULE_MAX_LENGTH = 1024
TWITTER_MONITOR_AVATAR_DOWNLOAD_LIMIT_BYTES = 5 * 1024 * 1024
TWITTER_MONITOR_MEDIA_DOWNLOAD_LIMIT_BYTES = 25 * 1024 * 1024
TWITTER_MONITOR_AVATAR_MIME_EXTENSIONS = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}
TWITTER_MONITOR_AVATAR_EXTENSION_MIME = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "gif": "image/gif",
}
TWITTER_MONITOR_MEDIA_MIME_EXTENSIONS = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
    "video/mp4": "mp4",
}
TWITTER_MONITOR_TASK_FORM_RULE_FIELD_ORDER = (
    "keywords",
    "excludes",
    "hashtags",
    "cashtags",
    "mentions",
    "recipients",
    "retweetsOf",
    "languages",
    "urls",
    "conversationIds",
    "replyToTweetIds",
    "retweetTweetIds",
    "contentFeatures",
    "excludedContentFeatures",
)
TWITTER_MONITOR_TASK_FORM_DEFAULT_PINNED_RULE_FIELD_IDS = ("keywords", "excludes")
TWITTER_MONITOR_TASK_FORM_RULE_FIELD_LABEL_KEYS = {
    "keywords": "ui.app.text.twitter_monitor_rule_keywords",
    "excludes": "ui.app.text.twitter_monitor_rule_excludes",
    "hashtags": "ui.app.text.twitter_monitor_rule_hashtags",
    "cashtags": "ui.app.text.twitter_monitor_rule_cashtags",
    "mentions": "ui.app.text.twitter_monitor_rule_mentions",
    "recipients": "ui.app.text.twitter_monitor_rule_recipients",
    "retweetsOf": "ui.app.text.twitter_monitor_rule_retweets_of",
    "languages": "ui.app.text.twitter_monitor_rule_languages",
    "urls": "ui.app.text.twitter_monitor_rule_urls",
    "conversationIds": "ui.app.text.twitter_monitor_rule_conversation_ids",
    "replyToTweetIds": "ui.app.text.twitter_monitor_rule_reply_to_tweet_ids",
    "retweetTweetIds": "ui.app.text.twitter_monitor_rule_retweet_tweet_ids",
    "contentFeatures": "ui.app.text.twitter_monitor_content_features_label",
    "excludedContentFeatures": "ui.app.text.twitter_monitor_excluded_content_features_label",
}


def _twitter_monitor_model_dict(model_value: Any) -> Dict[str, Any]:
    if model_value is None:
        return {}
    if hasattr(model_value, "model_dump"):
        return model_value.model_dump(exclude_unset=True, by_alias=False)
    if hasattr(model_value, "dict"):
        return model_value.dict(exclude_unset=True, by_alias=False)
    return dict(model_value or {})


def _twitter_monitor_clean_task_form_rule_field_ids(raw_values: Any) -> List[str]:
    result: List[str] = []
    if not isinstance(raw_values, list):
        return result
    for item in raw_values:
        field_id = str(item or "").strip()
        if field_id in TWITTER_MONITOR_TASK_FORM_RULE_FIELD_ORDER and field_id not in result:
            result.append(field_id)
    return result


def _twitter_monitor_task_form_rule_field_label(field_id: str) -> str:
    label_key = TWITTER_MONITOR_TASK_FORM_RULE_FIELD_LABEL_KEYS.get(field_id)
    return f"__i18n:{label_key}__" if label_key else field_id


def _twitter_event_utc_now_compact() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")


def _twitter_monitor_clean_text(raw_value: Any) -> str:
    return str(raw_value or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def _twitter_monitor_clean_username(raw_value: Any) -> str:
    return str(raw_value or "").strip().lstrip("@").strip()


def _twitter_monitor_normalize_username(raw_value: Any) -> str:
    username = _twitter_monitor_clean_username(raw_value)
    if not username:
        raise ValueError("twitter_monitor_username_required")
    if not TWITTER_MONITOR_USERNAME_PATTERN.fullmatch(username):
        raise ValueError("twitter_monitor_username_invalid")
    return username


def _twitter_monitor_profile_url(username: Any) -> str:
    normalized_username = _twitter_monitor_clean_username(username)
    return f"https://x.com/{normalized_username}" if normalized_username else ""


def _twitter_monitor_profile_image_url(raw_value: Any) -> str:
    image_url = _twitter_monitor_clean_text(raw_value)
    if not image_url:
        return ""
    return re.sub(
        r"_normal(\.(?:jpg|jpeg|png|gif|webp))($|\?)",
        r"_400x400\1\2",
        image_url,
        flags=re.IGNORECASE,
    )


def _twitter_monitor_avatar_extension_from_url(image_url: str) -> str:
    suffix = Path(urlparse(str(image_url or "")).path).suffix.lower().lstrip(".")
    return suffix if suffix in TWITTER_MONITOR_AVATAR_EXTENSION_MIME else ""


def _twitter_monitor_avatar_mime_and_extension(content_type: Any, image_url: str) -> tuple[str, str]:
    avatar_mime = str(content_type or "").split(";", 1)[0].strip().lower()
    avatar_extension = TWITTER_MONITOR_AVATAR_MIME_EXTENSIONS.get(avatar_mime, "")
    if avatar_extension:
        return avatar_mime if avatar_mime != "image/jpg" else "image/jpeg", avatar_extension
    avatar_extension = _twitter_monitor_avatar_extension_from_url(image_url)
    if avatar_extension:
        return TWITTER_MONITOR_AVATAR_EXTENSION_MIME[avatar_extension], avatar_extension
    raise ValueError("twitter_monitor_avatar_mime_invalid")


def _twitter_monitor_rest_error_detail(status_code: int, response_text: str) -> str:
    if twitter_monitor_response_indicates_credit_insufficient(status_code, response_text):
        return TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL
    if status_code == 404:
        return "twitter_monitor_user_not_found"
    if status_code in {401, 403}:
        return "twitter_monitor_user_lookup_unauthorized"
    if status_code == 429:
        return "twitter_monitor_user_lookup_rate_limited"
    return "twitter_monitor_user_lookup_failed"


def _twitter_monitor_safe_event_text(raw_text: Any) -> str:
    return str(raw_text or "").replace("\r", " ").replace("\n", " ").strip()


def _twitter_monitor_log_text(raw_value: Any, fallback: str = "--") -> str:
    text = str(raw_value if raw_value is not None else "").replace("\r", " ").replace("\n", " ").strip()
    return text or fallback


def _twitter_monitor_log_join(parts: List[str]) -> str:
    lines = [part for part in parts if str(part or "").strip()]
    return monitor_log_entry(*lines) if lines else ""


def _twitter_monitor_enabled_label(enabled: Any) -> str:
    return fi18n('ui.backend.text.twitter_monitor_service_twitter_monitor_enabled_label_001') if bool(enabled) else fi18n('ui.backend.text.twitter_monitor_service_twitter_monitor_enabled_label_002')


def _twitter_monitor_task_limit_paused(twitter_event: Dict[str, Any]) -> bool:
    return bool(
        twitter_event.get("twitter_task_limit_paused")
        or twitter_event.get("twitter_task_budget_paused")
        or twitter_event.get("twitter_task_count_paused")
    )


def _twitter_monitor_task_usage(twitter_event: Dict[str, Any]) -> str:
    pause_mode = str(twitter_event.get("twitter_task_limit_pause_mode") or "").strip().lower()
    if pause_mode == "count" or twitter_event.get("twitter_task_count_paused"):
        push_count = int(float(twitter_event.get("twitter_task_push_count") or 0))
        return monitor_log_field("deliveries", push_count)
    return monitor_log_field("usage", f"${float(twitter_event.get('twitter_task_consumed_amount') or 0):.3f}")


def _twitter_monitor_account_label(account: Dict[str, Any]) -> str:
    return _twitter_monitor_log_text(
        account.get("label")
        or account.get("twitter_account_id")
    )


def _twitter_monitor_account_update_summary(
    before_account: Optional[Dict[str, Any]],
    after_account: Dict[str, Any],
    payload: Dict[str, Any],
) -> str:
    parts: List[str] = []
    before_account = before_account or {}
    if before_account.get("label") != after_account.get("label"):
        parts.append(
            fi18n('ui.backend.text.module_api_accounts_update_managed_account_001', {'p0': str(_twitter_monitor_log_text(before_account.get('label'))), 'p1': str(_twitter_monitor_log_text(after_account.get('label')))})
        )
    if bool(before_account.get("enabled", True)) != bool(after_account.get("enabled", True)):
        parts.append(
            fi18n('ui.backend.text.twitter_monitor_service_twitter_monitor_account_update_summary_001', {'p0': str(_twitter_monitor_enabled_label(before_account.get('enabled', True))), 'p1': str(_twitter_monitor_enabled_label(after_account.get('enabled', True)))})
        )
    if payload.get("bearer_token") is not None or payload.get("bearerToken") is not None:
        parts.append(fi18n('ui.backend.text.twitter_monitor_service_twitter_monitor_account_update_summary_002'))
    return _twitter_monitor_log_join(parts) or fi18n('ui.backend.text.twitter_monitor_service_twitter_monitor_account_update_summary_003')


def _twitter_monitor_task_tag(task_id: Any) -> str:
    normalized_id = normalize_twitter_monitor_id(task_id)
    return f"{TWITTER_MONITOR_LOG_TAG_TASK}-{normalized_id}" if normalized_id else TWITTER_MONITOR_LOG_TAG_TASK


def _twitter_task_log(task: Dict[str, Any], title: str, *sections: str) -> None:
    prefix = "XAA" if task.get("twitter_push_engine") == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API else "FS"
    twitter_monitor_log(
        _twitter_monitor_task_tag(task.get("twitter_monitor_task_id")),
        monitor_log_entry(title, *sections, prefix=prefix),
    )


def _twitter_remote_cleanup_log(engine_key: str, action: str, scopes: set[str], *details: str) -> None:
    if not scopes:
        return
    account, engine = engine_key.rsplit(":", 1)
    activity = engine == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API
    references = ", ".join(scope[:12] for scope in sorted(scopes)[:10])
    twitter_monitor_log(
        "TWITTER-ACTIVITY-SUB" if activity else "TWITTER-RULE",
        monitor_log_entry(
            log_message(f"social_monitor.{action}"),
            monitor_log_field("account", account),
            monitor_log_field("count", len(scopes)),
            monitor_log_field("remote_scope", references),
            *details,
            prefix="XAA" if activity else "FS",
        ),
    )


def _twitter_monitor_split_values(raw_value: Any) -> List[str]:
    if isinstance(raw_value, list):
        source_values = raw_value
    else:
        source_values = str(raw_value or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    result: List[str] = []
    for item in source_values:
        for part in str(item or "").split(","):
            text = part.strip()
            if text and text not in result:
                result.append(text)
    return result


def _twitter_monitor_parse_plus_expression_terms(expression: Any) -> List[str]:
    terms: List[str] = []
    current: List[str] = []
    text = str(expression or "")
    index = 0
    while index < len(text):
        char = text[index]
        next_char = text[index + 1] if index + 1 < len(text) else ""
        if char == "\\" and next_char == "+":
            current.append("+")
            index += 2
            continue
        if char == "+":
            term = "".join(current).strip()
            if term:
                terms.append(term)
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    tail = "".join(current).strip()
    if tail:
        terms.append(tail)
    return terms


def _twitter_monitor_normalize_plus_expression(expression: Any) -> str:
    return "+".join(
        term.replace("+", "\\+")
        for term in _twitter_monitor_parse_plus_expression_terms(expression)
    )


def _twitter_monitor_parse_operator_expressions(raw_value: Any) -> List[str]:
    result: List[str] = []

    def append_expression(value: Any) -> None:
        expression = _twitter_monitor_normalize_plus_expression(value)
        if expression and expression not in result:
            result.append(expression)

    if isinstance(raw_value, list):
        for item in raw_value:
            if isinstance(item, list):
                for nested_item in item:
                    append_expression(nested_item)
            else:
                append_expression(item)
        return result

    rows = str(raw_value or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for row in rows:
        current: List[str] = []
        index = 0
        while index < len(row):
            char = row[index]
            next_char = row[index + 1] if index + 1 < len(row) else ""
            if char == "\\" and next_char in {",", fi18n('ui.backend.text.okx_client_translate_okx_error_msg_005')}:
                current.append(next_char)
                index += 2
                continue
            if char in {",", fi18n('ui.backend.text.okx_client_translate_okx_error_msg_005')}:
                append_expression("".join(current))
                current = []
                index += 1
                continue
            current.append(char)
            index += 1
        append_expression("".join(current))
    return result


def _twitter_monitor_rule_username(raw_value: Any) -> str:
    username = _twitter_monitor_clean_username(raw_value)
    if not username:
        return ""
    if not TWITTER_MONITOR_USERNAME_PATTERN.fullmatch(username):
        raise ValueError("twitter_monitor_rule_username_invalid")
    return username


def _twitter_monitor_is_tag_token(raw_value: Any) -> bool:
    text = str(raw_value or "").strip()
    return bool(text) and all(ch.isalnum() or ch == "_" for ch in text)


def _twitter_monitor_hashtag_token(raw_value: Any) -> str:
    text = _twitter_monitor_strip_prefixed_token(raw_value, "#")
    if not text:
        return ""
    if not _twitter_monitor_is_tag_token(text):
        raise ValueError("twitter_monitor_rule_hashtag_invalid")
    return text


def _twitter_monitor_cashtag_token(raw_value: Any) -> str:
    text = _twitter_monitor_strip_prefixed_token(raw_value, "$").upper()
    if not text:
        return ""
    if not TWITTER_MONITOR_RULE_CASHTAG_PATTERN.fullmatch(text):
        raise ValueError("twitter_monitor_rule_cashtag_invalid")
    return text


def _twitter_monitor_language_rule_item(raw_value: Any) -> str:
    language = str(raw_value or "").strip().lower()
    if not language:
        return ""
    if not TWITTER_MONITOR_RULE_LANGUAGE_PATTERN.fullmatch(language) or language not in TWITTER_MONITOR_RULE_LANGUAGE_CODES:
        raise ValueError("twitter_monitor_rule_language_invalid")
    return f"lang:{language}"


def _twitter_monitor_mention_rule_items(raw_value: Any) -> List[str]:
    mention_items: List[str] = []
    for expression in _twitter_monitor_parse_operator_expressions(raw_value):
        terms = [
            f"@{username}"
            for username in (_twitter_monitor_rule_username(term) for term in _twitter_monitor_parse_plus_expression_terms(expression))
            if username
        ]
        if terms:
            mention_items.append(" ".join(terms))
    return mention_items


def _twitter_monitor_username_rule_items(raw_value: Any, operator: str) -> List[str]:
    rule_items: List[str] = []
    for expression in _twitter_monitor_parse_operator_expressions(raw_value):
        terms = [
            f"{operator}:{username}"
            for username in (_twitter_monitor_rule_username(term) for term in _twitter_monitor_parse_plus_expression_terms(expression))
            if username
        ]
        if terms:
            rule_items.append(" ".join(terms))
    return rule_items


def _twitter_monitor_text_rule_items(raw_value: Any) -> List[str]:
    rule_items: List[str] = []
    for expression in _twitter_monitor_parse_operator_expressions(raw_value):
        terms = [
            _twitter_monitor_term(term)
            for term in _twitter_monitor_parse_plus_expression_terms(expression)
            if _twitter_monitor_term(term)
        ]
        if terms:
            rule_items.append(" ".join(terms))
    return rule_items


def _twitter_monitor_url_rule_items(raw_value: Any) -> List[str]:
    rule_items: List[str] = []
    for expression in _twitter_monitor_parse_operator_expressions(raw_value):
        terms = []
        for term in _twitter_monitor_parse_plus_expression_terms(expression):
            url_term = _twitter_monitor_url_term(term)
            if url_term:
                terms.append(f"url:{url_term}")
        if terms:
            rule_items.append(" ".join(terms))
    return rule_items


def _twitter_monitor_prefixed_rule_items(raw_value: Any, prefix: str) -> List[str]:
    rule_items: List[str] = []
    for expression in _twitter_monitor_parse_operator_expressions(raw_value):
        terms = []
        for term in _twitter_monitor_parse_plus_expression_terms(expression):
            text = _twitter_monitor_cashtag_token(term) if prefix == "$" else _twitter_monitor_hashtag_token(term)
            if text:
                terms.append(f"{prefix}{text}")
        if terms:
            rule_items.append(" ".join(terms))
    return rule_items


def _twitter_monitor_exclude_rule_items(raw_value: Any) -> List[str]:
    rule_items: List[str] = []
    for expression in _twitter_monitor_parse_operator_expressions(raw_value):
        terms = [
            _twitter_monitor_term(term)
            for term in _twitter_monitor_parse_plus_expression_terms(expression)
            if _twitter_monitor_term(term)
        ]
        if terms:
            rule_items.append(_twitter_monitor_or_group([f"-{term}" for term in terms]))
    return rule_items


def _twitter_monitor_quote_phrase(raw_value: Any) -> str:
    text = str(raw_value or "").strip()
    if not text:
        return ""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _twitter_monitor_text_term_needs_quote(text: str) -> bool:
    if any(ch.isspace() for ch in text):
        return True
    if text.upper() == "OR":
        return True
    if text.startswith(("-", "#", "$", "@")):
        return True
    return any(char in text for char in (":", "(", ")", '"'))


def _twitter_monitor_term(raw_value: Any) -> str:
    text = str(raw_value or "").strip()
    if not text:
        return ""
    if _twitter_monitor_text_term_needs_quote(text):
        return _twitter_monitor_quote_phrase(text)
    return text


def _twitter_monitor_url_term(raw_value: Any) -> str:
    text = str(raw_value or "").strip()
    if not text:
        return ""
    if (
        re.search(r"^(?:[a-z][a-z0-9+.-]*://|www\.)", text, flags=re.IGNORECASE)
        or re.search(r"[/?#=&:()]", text)
    ):
        return _twitter_monitor_quote_phrase(text)
    return _twitter_monitor_term(text)


def _twitter_monitor_post_id(raw_value: Any) -> str:
    text = str(raw_value or "").strip()
    match = re.search(r"/(?:status|statuses)/(\d+)", text, flags=re.IGNORECASE)
    return match.group(1) if match else text


def _twitter_monitor_rule_post_id(raw_value: Any) -> str:
    post_id = _twitter_monitor_post_id(raw_value)
    if not post_id:
        return ""
    if not TWITTER_MONITOR_RULE_POST_ID_PATTERN.fullmatch(post_id):
        raise ValueError("twitter_monitor_rule_post_id_invalid")
    return post_id


def _twitter_monitor_post_id_rule_items(raw_value: Any, operator: str) -> List[str]:
    rule_items: List[str] = []
    for expression in _twitter_monitor_parse_operator_expressions(raw_value):
        terms = [
            f"{operator}:{post_id}"
            for post_id in (_twitter_monitor_rule_post_id(term) for term in _twitter_monitor_parse_plus_expression_terms(expression))
            if post_id
        ]
        if terms:
            rule_items.append(" ".join(terms))
    return rule_items


def _twitter_monitor_content_feature_values(raw_value: Any) -> List[str]:
    if not isinstance(raw_value, list):
        return []
    result: List[str] = []
    for feature in raw_value:
        feature_text = str(feature or "").strip()
        if feature_text in TWITTER_MONITOR_CONTENT_FEATURES and feature_text not in result:
            result.append(feature_text)
    return result


def _twitter_monitor_or_group(items: List[str]) -> str:
    filtered = [str(item or "").strip() for item in items if str(item or "").strip()]
    if not filtered:
        return ""
    if len(filtered) == 1:
        return filtered[0]
    return f"({' OR '.join(filtered)})"


def _twitter_monitor_clean_content_modes(raw_values: Any) -> List[str]:
    requested_modes = set()
    if isinstance(raw_values, list):
        requested_modes = {str(item or "").strip().lower() for item in raw_values}
    content_modes = [mode for mode in TWITTER_MONITOR_CONTENT_MODE_ORDER if mode in requested_modes]
    return [] if len(content_modes) == len(TWITTER_MONITOR_CONTENT_MODE_ORDER) else content_modes


def _twitter_monitor_content_mode_rule(content_modes: Any) -> str:
    selected_modes = _twitter_monitor_clean_content_modes(content_modes)
    if not selected_modes or len(selected_modes) == len(TWITTER_MONITOR_CONTENT_MODES):
        return ""
    if "post" in selected_modes:
        return " ".join(
            f"-is:{mode}"
            for mode in ("reply", "retweet", "quote")
            if mode not in selected_modes
        )
    return _twitter_monitor_or_group([f"is:{mode}" for mode in selected_modes])


def _twitter_monitor_content_types(post_data: Dict[str, Any]) -> List[str]:
    referenced = post_data.get("referenced_tweets")
    referenced_types = {
        str(item.get("type") or "").strip().lower()
        for item in referenced
        if isinstance(item, dict)
    } if isinstance(referenced, list) else set()
    content_types = []
    if post_data.get("in_reply_to_user_id") or post_data.get("in_reply_to_tweet_id") or "replied_to" in referenced_types:
        content_types.append("reply")
    if "quoted" in referenced_types:
        content_types.append("quote")
    if "retweeted" in referenced_types:
        content_types.append("retweet")
    return content_types or ["post"]


def _twitter_monitor_content_type(post_data: Dict[str, Any]) -> str:
    return _twitter_monitor_content_types(post_data)[0]


def _twitter_monitor_extract_activity_author(activity_data: Dict[str, Any], author_id: str) -> Dict[str, Any]:
    includes = activity_data.get("includes") or {}
    for item in includes.get("users") or []:
        user = item.get("data", item) if isinstance(item, dict) else None
        if isinstance(user, dict) and str(user.get("id")) == author_id:
            return user
    return {}


def _twitter_monitor_history_ranges(text, task, event):
    """保存正文中的命中区间，按 Unicode 码点计数，不参与任务触发判断。"""
    ranges = []
    if task.get("twitter_push_engine") == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
        for expression in event.get("twitter_matched_keywords", []):
            for term in positive_keyword_terms(expression):
                ranges.extend(m.span() for m in re.finditer(re.escape(term), text, re.I))
    else:
        rules = task.get("twitter_visual_rules") or {}
        features = set(rules.get("contentFeatures") or [])
        for field, prefix in (("keywords", ""), ("hashtags", "#"), ("cashtags", "$"),
                              ("mentions", "@"), ("recipients", "@"), ("retweetsOf", "@"), ("urls", "")):
            for expression in _twitter_monitor_parse_operator_expressions(rules.get(field)):
                group = []
                for term in _twitter_monitor_parse_plus_expression_terms(expression):
                    if prefix:
                        term = prefix + term.lstrip(prefix)
                    if field == "urls":
                        matches = [m.span() for url in event.get("twitter_history_urls", [])
                                   if term.lower() in url[1].lower() and url[0]
                                   for m in re.finditer(re.escape(url[0]), text)]
                        matches = matches or [m.span() for m in re.finditer(re.escape(term), text, re.I)]
                    else:
                        pattern = re.escape(term)
                        if prefix or re.match(r"[a-zA-Z0-9_]", term):
                            pattern = r"(?<![a-zA-Z0-9_])" + pattern
                        if prefix == "#" or re.search(r"[a-zA-Z0-9_]$", term):
                            pattern += r"(?!\w)" if prefix == "#" else r"(?![a-zA-Z0-9_])"
                        matches = [m.span() for m in re.finditer(pattern, text, re.I)]
                    if not matches:
                        break
                    group.extend(matches)
                else:
                    ranges.extend(group)
        for feature, pattern in (("hashtags", r"#\w+"), ("cashtags", r"\$[A-Za-z]\w*"),
                                 ("mentions", r"@[A-Za-z0-9_]+"), ("links", r"https?://\S+")):
            if feature in features:
                ranges.extend(m.span() for m in re.finditer(pattern, text, re.I))
    merged = []
    for start, end in sorted(set(ranges)):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([start, end])
    return merged


def _twitter_monitor_activity_keyword_match_result(
    *,
    match_text: Any,
    local_filters: Any,
    global_keywords: Any,
) -> Dict[str, Any]:
    if not isinstance(local_filters, dict) or str(local_filters.get("mode") or "off").strip().lower() != "on":
        return {"enabled": False, "matched": True, "keywords": [], "negative_keywords": []}
    keywords = list(local_filters.get("keywords") or [])
    negative_keywords = list(local_filters.get("negative_keywords") or [])
    if bool(local_filters.get("use_global_keywords", True)) and isinstance(global_keywords, dict):
        keywords.extend(global_keywords.get("whitelist_keywords") or [])
        negative_keywords.extend(global_keywords.get("blacklist_keywords") or [])
    matched, whitelist_matches, negative_matches = match_keyword_lists(match_text, keywords, negative_keywords)
    return {"enabled": True, "matched": matched, "keywords": whitelist_matches, "negative_keywords": negative_matches}


def _twitter_monitor_activity_keyword_mismatch_log_detail(keyword_result: Dict[str, Any]) -> str:
    negative_keywords = keyword_result.get("negative_keywords") or []
    if negative_keywords:
        separator = log_message("twitter_monitor_twitter_monitor_service.list_separator")
        return (
            log_message(
                'twitter_monitor_twitter_monitor_service.twitter_monitor_activity_keyword_mismatch_log_detail_02',
                _twitter_monitor_log_text(separator.join(str(item) for item in negative_keywords if str(item or "").strip())),
            )
        )
    return log_message('twitter_monitor_twitter_monitor_service.twitter_monitor_activity_keyword_mismatch_log_detail_01')


def _twitter_monitor_event_author_log_detail(twitter_event: Dict[str, Any]) -> str:
    author_name = _twitter_monitor_log_text(twitter_event.get("twitter_post_author_name"), "")
    author_username = _twitter_monitor_log_text(twitter_event.get("twitter_post_author_username"), "")
    author_id = _twitter_monitor_log_text(twitter_event.get("twitter_post_author_id"), "")
    author_parts = []
    if author_name:
        author_parts.append(author_name)
    if author_username:
        author_parts.append(f"@{author_username}")
    if author_id:
        author_parts.append(author_id)
    return log_message(
        'twitter_monitor_twitter_monitor_service.twitter_monitor_event_author_log_detail_01',
        f"{' / '.join(author_parts)}",
    ) if author_parts else ""


def _twitter_monitor_event_log_parts(twitter_event: Dict[str, Any]) -> List[str]:
    push_engine = str(twitter_event.get("twitter_push_engine") or "").strip().lower()
    is_activity = push_engine == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API
    event_type = _twitter_monitor_log_text(twitter_event.get("twitter_activity_event_type"), "")
    content_type = _twitter_monitor_log_text(twitter_event.get("twitter_content_type"), "")
    content_text = _twitter_monitor_log_text(
        twitter_event.get("twitter_activity_keyword_match_text") if is_activity else "",
        "",
    ) or _twitter_monitor_log_text(twitter_event.get("twitter_post_text"), "")
    parts: List[str] = []
    if is_activity:
        if event_type:
            parts.append(log_message('twitter_monitor_twitter_monitor_service.twitter_monitor_event_log_parts_05', f"{event_type}"))
        event_uuid = _twitter_monitor_log_text(twitter_event.get("twitter_activity_event_uuid"), "")
        if event_uuid:
            parts.append(log_message('twitter_monitor_twitter_monitor_service.twitter_monitor_event_log_parts_04', f"{event_uuid}"))
    elif content_type:
        parts.append(log_message('twitter_monitor_twitter_monitor_service.twitter_monitor_event_log_parts_03', f"{content_type}"))
    author_detail = _twitter_monitor_event_author_log_detail(twitter_event)
    if author_detail:
        parts.append(author_detail)
    post_id = _twitter_monitor_log_text(twitter_event.get("twitter_post_id"), "")
    if post_id:
        parts.append(monitor_log_field("post_id", post_id))
    post_url = _twitter_monitor_log_text(twitter_event.get("twitter_post_url"), "")
    if post_url:
        parts.append(log_message('twitter_monitor_twitter_monitor_service.twitter_monitor_event_log_parts_01', f"{post_url}"))
    if content_text:
        parts.append(monitor_log_field("content", content_text))
    matched = twitter_event.get("twitter_matched_keywords") or []
    if matched:
        parts.append(monitor_log_field("keywords", ", ".join(matched)))
    return parts


def _twitter_monitor_activity_keyword_match_text(event_type: str, activity_payload: Dict[str, Any]) -> str:
    if event_type == "post.delete" or event_type not in TWITTER_MONITOR_ACTIVITY_LOCAL_FILTER_EVENT_TYPES:
        return ""
    value = activity_payload.get("after")
    return _twitter_monitor_clean_text(value) if isinstance(value, str) else ""


def _twitter_monitor_extract_author(payload: Dict[str, Any], author_id: str) -> Dict[str, Any]:
    includes = payload.get("includes") if isinstance(payload.get("includes"), dict) else {}
    for user in includes.get("users") or []:
        if not isinstance(user, dict):
            continue
        if str(user.get("id") or "").strip() == author_id:
            return dict(user)
    return {}


def _twitter_monitor_activity_media(event_type, activity_data, payload):
    if event_type == "post.create":
        original = activity_reposted_post(activity_data, payload)
        if original is not None:
            return _twitter_monitor_extract_media_items(activity_data, payload, original)
        return _twitter_monitor_extract_media_items(activity_data, payload)
    if event_type not in TWITTER_MONITOR_ACTIVITY_IMAGE_EVENTS:
        return []
    url = str(payload.get("after") or "").strip()
    if not url.startswith("https://pbs.twimg.com/"):
        return []
    if event_type == "profile.update.profile_picture":
        url = re.sub(r"_(?:normal|bigger|mini|400x400)(?=\.\w+(?:\?|$))", "", url)
    return [{"media_key": event_type.split(".")[-1], "media_type": "photo", "media_url": url}]


def _twitter_monitor_extract_media_items(payload: Dict[str, Any], *posts: Dict[str, Any]) -> List[Dict[str, Any]]:
    includes = payload.get("includes") if isinstance(payload.get("includes"), dict) else {}
    media_by_key = {
        str(media.get("media_key") or "").strip(): media
        for media in includes.get("media") or []
        if isinstance(media, dict) and str(media.get("media_key") or "").strip()
    }
    media_keys = dict.fromkeys(
        key
        for post in posts
        if isinstance(attachments := post.get("attachments"), dict)
        for media_key in attachments.get("media_keys") or []
        if (key := str(media_key or "").strip())
    )
    media_items: List[Dict[str, Any]] = []
    for media_key in media_keys:
        media = media_by_key.get(media_key)
        if not isinstance(media, dict):
            continue
        media_url = str(media.get("url") or "").strip()
        if media.get("type") in {"video", "animated_gif", "audio"}:
            variants = [v for v in media.get("variants") or []
                        if v.get("content_type") in {"video/mp4", "audio/mpeg", "audio/mp4"} and v.get("url")]
            if variants:
                media_url = max(variants, key=lambda v: v.get("bit_rate") or 0)["url"]
        if not media_url:
            continue
        media_items.append({
            "media_key": media_key,
            "media_type": str(media.get("type") or "").strip(),
            "media_url": media_url,
            "preview_url": str(media.get("preview_image_url") or ""),
        })
    return media_items


def _twitter_monitor_chat_record_max_records(raw_value: Any) -> int:
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        value = TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS
    return max(0, value)


def _twitter_monitor_file_tree_size(root_path: Path) -> int:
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


def _twitter_monitor_resolve_media_file(raw_value: Any) -> Optional[Path]:
    path_text = str(raw_value or "").strip()
    if not path_text:
        return None
    try:
        media_root = TWITTER_MONITOR_MEDIA_DIR.resolve()
        media_path = Path(path_text).resolve()
    except Exception:
        return None
    if media_root != media_path and media_root not in media_path.parents:
        return None
    return media_path


def _twitter_monitor_record_media_paths(record: Dict[str, Any]) -> List[Path]:
    if not isinstance(record, dict):
        return []
    media_items = record.get("twitter_media_items")
    if not isinstance(media_items, list):
        return []
    media_paths: List[Path] = []
    for item in media_items:
        if not isinstance(item, dict):
            continue
        for field in ("twitter_media_path", "twitter_preview_path"):
            media_path = _twitter_monitor_resolve_media_file(item.get(field))
            if media_path is not None:
                media_paths.append(media_path)
    return media_paths


class TwitterMonitorService:
    def __init__(self) -> None:
        self.twitter_runtime_lock = asyncio.Lock()
        self.twitter_credit_pause_lock = asyncio.Lock()
        self.twitter_account_runners: Dict[str, Any] = {}
        self.twitter_runtime_running = False
        self.twitter_remote_cleanup_task: Optional[asyncio.Task] = None
        self.twitter_chat_record_lock = threading.RLock()
        self.twitter_media_downloads = asyncio.Semaphore(4)
        self._chat_archive = TwitterMonitorChatArchive(TWITTER_MONITOR_CHAT_RECORD_DIR / "twitter_messages.sqlite3", "twitter")
        twitter_log_settings = twitter_monitor_store.get_twitter_log_settings()
        twitter_monitor_log_manager.apply_twitter_log_settings(
            record_enabled=twitter_log_settings.get("record_enabled"),
            transport_enabled=twitter_log_settings.get("transport_enabled"),
        )

    async def build_twitter_runtime_summary(self) -> Dict[str, Any]:
        service_state = twitter_monitor_store.get_twitter_service_state()
        remote_stop_pending = bool(service_state.pop("remote_cleanup", {}))
        return {
            "status": "running" if self.twitter_runtime_running else "stopped",
            "running": self.twitter_runtime_running,
            "accounts": [
                runner.build_twitter_status_snapshot()
                for runner in self.twitter_account_runners.values()
            ],
            "service_state": service_state,
            "twitter_remote_stop_pending": remote_stop_pending,
        }

    async def start_twitter_runtime(self, *, restore_enabled: bool = False) -> Dict[str, Any]:
        async with self.twitter_runtime_lock:
            if restore_enabled and not twitter_monitor_store.get_twitter_service_state()["runtime_enabled"]:
                return {"status": "ok", "runtime": await self.build_twitter_runtime_summary()}
            if self.twitter_runtime_running:
                return {
                    "status": "ok",
                    "runtime": await self.build_twitter_runtime_summary(),
                    "accounts": [
                        runner.build_twitter_status_snapshot()
                        for runner in self.twitter_account_runners.values()
                    ],
                    "already_running": True,
                }
            credentials = twitter_monitor_store.load_twitter_runtime_accounts()
            twitter_monitor_store.set_twitter_runtime_enabled(True)
            write_twitter_monitor_log_marker(TWITTER_MONITOR_LOG_MARKER_BOOT_START)
            self.twitter_runtime_running = True
            start_results = await self._start_enabled_twitter_runners_locked(credentials)
            twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_SYS, log_message('twitter_monitor_twitter_monitor_service.start_twitter_runtime_01'))
            return {
                "status": "ok",
                "runtime": await self.build_twitter_runtime_summary(),
                "accounts": start_results,
            }

    async def stop_twitter_runtime(self, *, persist_disabled: bool = True) -> Dict[str, Any]:
        async with self.twitter_runtime_lock:
            self.twitter_runtime_running = False
            if not persist_disabled and self.twitter_remote_cleanup_task:
                self.twitter_remote_cleanup_task.cancel()
                self.twitter_remote_cleanup_task = None
            try:
                if persist_disabled:
                    twitter_monitor_store.set_twitter_runtime_enabled(False)
                    for task in twitter_monitor_store.list_twitter_monitor_tasks():
                        if task.get("enabled"):
                            engine_key, scopes = self._twitter_task_scope(task)
                            if engine_key in self.twitter_account_runners:
                                self._enqueue_twitter_remote_cleanup(engine_key, scopes)
                    self.resume_twitter_remote_cleanup()
            finally:
                stop_results = await self._disconnect_all_twitter_runners()
            if persist_disabled:
                twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_SYS, log_message('twitter_monitor_twitter_monitor_service.stop_twitter_runtime_01'))
            return {
                "status": "ok",
                "accounts": stop_results,
                "runtime": await self.build_twitter_runtime_summary(),
            }

    async def reload_twitter_runtime(self, *, only_if_running: bool = False) -> Dict[str, Any]:
        async with self.twitter_runtime_lock:
            if only_if_running and not self.twitter_runtime_running:
                return {"status": "ok", "runtime": await self.build_twitter_runtime_summary()}
            should_restart = self.twitter_runtime_running or bool(
                twitter_monitor_store.get_twitter_service_state().get("runtime_enabled")
            )
            credentials = twitter_monitor_store.load_twitter_runtime_accounts() if should_restart else []
            stop_results = await self._disconnect_all_twitter_runners()
            self.twitter_runtime_running = False
            start_results = []
            if should_restart:
                self.twitter_runtime_running = True
                twitter_monitor_store.set_twitter_runtime_enabled(True)
                start_results = await self._start_enabled_twitter_runners_locked(credentials)
                twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_SYS, monitor_log_entry(
                    log_message("social_monitor.runtime_reloaded"),
                    monitor_log_field("transports", len(start_results)),
                ))
            return {
                "status": "ok",
                "stopped_accounts": stop_results,
                "accounts": start_results,
                "runtime": await self.build_twitter_runtime_summary(),
            }

    async def sync_twitter_runtime_tasks_if_running(self, *tasks: Dict[str, Any]) -> None:
        async with self.twitter_runtime_lock:
            if self.twitter_runtime_running:
                engine_keys = {
                    (normalize_twitter_monitor_id(task["twitter_account_id"]), task["twitter_push_engine"])
                    for task in tasks
                    if task
                }
                await self._sync_enabled_twitter_runners_locked(engine_keys)

    def _twitter_task_scope(self, task: Dict[str, Any]) -> tuple[str, set[str]]:
        account = normalize_twitter_monitor_id(task.get("twitter_account_id"))
        engine = task.get("twitter_push_engine")
        if engine == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
            items = self._build_twitter_account_activity_subscriptions(account, [task], include_paused=True)
            scopes = {twitter_remote_scope_id(twitter_activity_subscription_key(item)) for item in items}
        else:
            value = self.build_twitter_monitor_filtered_rule(task)
            scopes = {twitter_remote_scope_id(twitter_filtered_rule_key(value))} if value else set()
        return f"{account}:{engine}", scopes

    def _queue_twitter_task_remote_cleanup(
        self, previous_tasks: List[Dict[str, Any]], *, pending_task_id: str = ""
    ) -> None:
        removed_by_engine: Dict[str, set[str]] = {}
        for task in previous_tasks:
            if task.get("enabled"):
                account = twitter_monitor_store.get_twitter_account(task.get("twitter_account_id"))
                if not account or not account["enabled"]:
                    continue
                engine_key, scopes = self._twitter_task_scope(task)
                removed_by_engine.setdefault(engine_key, set()).update(scopes)
        if not removed_by_engine:
            return
        for task in twitter_monitor_store.list_twitter_monitor_tasks():
            key = f"{task.get('twitter_account_id')}:{task.get('twitter_push_engine')}"
            if (
                self.twitter_runtime_running and task.get("enabled")
                and task.get("twitter_monitor_task_id") != pending_task_id and key in removed_by_engine
            ):
                removed_by_engine[key].difference_update(self._twitter_task_scope(task)[1])
        for engine_key, scopes in removed_by_engine.items():
            self._enqueue_twitter_remote_cleanup(engine_key, scopes)
        if any(removed_by_engine.values()):
            self.resume_twitter_remote_cleanup()

    def _enqueue_twitter_remote_cleanup(self, engine_key: str, scopes: set[str]) -> None:
        if not scopes:
            return
        previous_scopes = twitter_monitor_store.get_twitter_remote_cleanup().get(engine_key, {})
        twitter_monitor_store.queue_twitter_remote_cleanup(engine_key, scopes)
        _twitter_remote_cleanup_log(
            engine_key, "x_cleanup_queued", scopes.difference(previous_scopes),
            monitor_log_field("retry_interval", int(TWITTER_MONITOR_REMOTE_CLEANUP_RETRY_SECONDS)),
        )

    def resume_twitter_remote_cleanup(self) -> None:
        if self.twitter_remote_cleanup_task is None and twitter_monitor_store.get_twitter_remote_cleanup():
            self.twitter_remote_cleanup_task = asyncio.create_task(self._run_twitter_remote_cleanup())

    async def _run_twitter_remote_cleanup(self) -> None:
        last_error_type = None
        try:
            while pending := twitter_monitor_store.get_twitter_remote_cleanup():
                try:
                    async with self.twitter_runtime_lock:
                        engines = {tuple(key.rsplit(":", 1)) for key in pending}
                        await self._sync_enabled_twitter_runners_locked(engines, cleanup_only=True)
                except Exception as exc:
                    error_type = type(exc).__name__
                    if last_error_type != error_type:
                        twitter_monitor_log(
                            TWITTER_MONITOR_LOG_TAG_SYS,
                            log_message("twitter_monitor_twitter_monitor_service.remote_cleanup_retry_failed", error_type),
                        )
                    last_error_type = error_type
                else:
                    last_error_type = None
                if twitter_monitor_store.get_twitter_remote_cleanup():
                    await asyncio.sleep(TWITTER_MONITOR_REMOTE_CLEANUP_RETRY_SECONDS)
        finally:
            if self.twitter_remote_cleanup_task is asyncio.current_task():
                self.twitter_remote_cleanup_task = None

    async def _pause_twitter_account_tasks_for_credit_insufficient(
        self,
        account_id: str,
        source: str,
        exc: Any,
        reload_runtime: bool,
    ) -> None:
        async with self.twitter_credit_pause_lock:
            status_code, response_body = twitter_monitor_extract_error_response(exc)
            previous_tasks = [
                task for task in twitter_monitor_store.list_twitter_monitor_tasks()
                if task["twitter_account_id"] == account_id
            ]
            pause_result = twitter_monitor_store.pause_twitter_account_tasks(account_id)
            self._queue_twitter_task_remote_cleanup(previous_tasks)
            paused_ids = set(pause_result.get("paused_task_ids") or [])
            for task in previous_tasks:
                if task.get("twitter_monitor_task_id") in paused_ids:
                    _twitter_task_log(
                        task, log_message("social_monitor.task_paused"),
                        log_message("social_monitor.x_credit_pause_reason"),
                    )
            twitter_monitor_log(
                TWITTER_MONITOR_LOG_TAG_SYS,
                _twitter_monitor_log_join([
                    log_message('twitter_monitor_twitter_monitor_service.pause_twitter_account_tasks_for_credit_insufficient_04'),
                    log_message(
                        'twitter_monitor_twitter_monitor_service.pause_twitter_account_tasks_for_credit_insufficient_03',
                        f"{_twitter_monitor_log_text(source)}",
                    ),
                    monitor_log_field("account", account_id),
                    f"HTTP={_twitter_monitor_log_text(status_code)}",
                    log_message(
                        'twitter_monitor_twitter_monitor_service.pause_twitter_account_tasks_for_credit_insufficient_02',
                        f"{int(pause_result.get('paused_count') or 0)}",
                    ),
                    log_message(
                        'twitter_monitor_twitter_monitor_service.pause_twitter_account_tasks_for_credit_insufficient_01',
                        f"{_twitter_monitor_log_text(response_body[:500])}",
                    ),
                ]),
            )
        if reload_runtime:
            async with self.twitter_runtime_lock:
                await self._disconnect_twitter_account_runners(account_id)

    async def _disconnect_twitter_account_runners(self, account_id: str) -> None:
        event_task = asyncio.current_task()
        for engine in (TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM, TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API):
            runner = self.twitter_account_runners.pop(f"{account_id}:{engine}", None)
            if runner:
                await runner.stop_twitter_runner(keep_event_task=event_task)

    async def _reload_twitter_account_if_running(self, account_id: str) -> None:
        async with self.twitter_runtime_lock:
            if not self.twitter_runtime_running:
                return
            await self._disconnect_twitter_account_runners(account_id)
            account = twitter_monitor_store.get_twitter_account(account_id)
            if account and account["enabled"]:
                token = twitter_monitor_store.get_twitter_account_bearer_token(account)
                await self._start_enabled_twitter_runners_locked([(account, token)])

    async def _disconnect_all_twitter_runners(self) -> List[Dict[str, Any]]:
        event_task = asyncio.current_task()
        stop_results = await asyncio.gather(
            *(
                runner.stop_twitter_runner(keep_event_task=event_task)
                for runner in self.twitter_account_runners.values()
            )
        )
        self.twitter_account_runners.clear()
        return stop_results

    async def _start_enabled_twitter_runners_locked(self, accounts: list[tuple[dict, str]]) -> List[Dict[str, Any]]:
        tasks = twitter_monitor_store.list_twitter_monitor_tasks()
        start_results: List[Dict[str, Any]] = []
        for full_account, bearer_token in accounts:
            if not full_account.get("enabled") or not bearer_token:
                continue
            twitter_account_id = normalize_twitter_monitor_id(full_account.get("twitter_account_id"))
            account_rules = self._build_twitter_account_stream_rules(twitter_account_id, tasks)
            activity_subscriptions = self._build_twitter_account_activity_subscriptions(twitter_account_id, tasks)
            stream_runner = TwitterMonitorAccountRunner(
                twitter_account=full_account,
                bearer_token=bearer_token,
                rules=account_rules,
                twitter_event_callback=self.process_twitter_stream_payload,
                twitter_credit_insufficient_callback=partial(
                    self._pause_twitter_account_tasks_for_credit_insufficient, twitter_account_id,
                ),
            )
            stream_runner_key = f"{twitter_account_id}:filtered_stream"
            self.twitter_account_runners[stream_runner_key] = stream_runner
            stream_start_result = await stream_runner.start_twitter_runner()
            self._track_twitter_start_cleanup(stream_runner_key, stream_runner, tasks)
            start_results.append(stream_start_result)
            if stream_start_result.get("error") == TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL:
                await self._disconnect_twitter_account_runners(twitter_account_id)
                continue
            if activity_subscriptions or self._has_twitter_activity_task_for_account(twitter_account_id, tasks):
                activity_runner = TwitterActivityAccountRunner(
                    twitter_account=full_account,
                    bearer_token=bearer_token,
                    subscriptions=activity_subscriptions,
                    twitter_event_callback=self.process_twitter_activity_payload,
                    twitter_credit_insufficient_callback=partial(
                        self._pause_twitter_account_tasks_for_credit_insufficient, twitter_account_id,
                    ),
                )
                activity_runner_key = f"{twitter_account_id}:x_activity_api"
                self.twitter_account_runners[activity_runner_key] = activity_runner
                activity_start_result = await activity_runner.start_twitter_runner()
                self._track_twitter_start_cleanup(activity_runner_key, activity_runner, tasks)
                start_results.append(activity_start_result)
                if activity_start_result.get("error") == TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL:
                    await self._disconnect_twitter_account_runners(twitter_account_id)
        return start_results

    def _track_twitter_start_cleanup(self, engine_key: str, runner: Any, tasks: List[Dict[str, Any]]) -> None:
        scopes = runner.twitter_unremoved_scopes
        if scopes is None:
            scopes = set()
            for task in tasks:
                if not task.get("enabled") and f"{task.get('twitter_account_id')}:{task.get('twitter_push_engine')}" == engine_key:
                    scopes.update(self._twitter_task_scope(task)[1])
        if scopes:
            self._enqueue_twitter_remote_cleanup(engine_key, scopes)
            self.resume_twitter_remote_cleanup()

    async def _sync_enabled_twitter_runners_locked(
        self, engine_keys: set[tuple[str, str]], *, cleanup_only: bool = False
    ) -> None:
        twitter_monitor_store.reload_twitter_payload()
        for twitter_account_id, engine in sorted(engine_keys):
            runner_key = f"{twitter_account_id}:{engine}"
            pending = twitter_monitor_store.get_twitter_remote_cleanup().get(runner_key, {})
            if cleanup_only and not pending:
                continue
            full_account = twitter_monitor_store.get_twitter_account(twitter_account_id)
            if not full_account or (not pending and not full_account.get("enabled")):
                continue
            bearer_token = twitter_monitor_store.get_twitter_account_bearer_token(full_account)
            if not bearer_token:
                continue
            stream_enabled = self.twitter_runtime_running and bool(full_account.get("enabled"))
            desired_tasks = (
                twitter_monitor_store.list_twitter_monitor_tasks()
                if stream_enabled
                else []
            )
            runner = self.twitter_account_runners.get(runner_key)
            if runner and runner.bearer_token != bearer_token:
                await runner.stop_twitter_runner()
                runner = None
            if pending and runner:
                runner.twitter_unremoved_scopes = None
            if engine == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
                subscriptions = self._build_twitter_account_activity_subscriptions(twitter_account_id, desired_tasks)
                if not runner:
                    runner = TwitterActivityAccountRunner(
                        twitter_account=full_account,
                        bearer_token=bearer_token,
                        subscriptions=[],
                        twitter_event_callback=self.process_twitter_activity_payload,
                        twitter_credit_insufficient_callback=partial(
                            self._pause_twitter_account_tasks_for_credit_insufficient, twitter_account_id,
                        ),
                    )
                    if stream_enabled:
                        self.twitter_account_runners[runner_key] = runner
                result = await runner.update_twitter_subscriptions(
                    subscriptions,
                    reconcile=bool(pending) or runner.twitter_sync_failed,
                    cleanup_scopes=set(pending) if cleanup_only or not stream_enabled else None,
                )
            else:
                rules = self._build_twitter_account_stream_rules(twitter_account_id, desired_tasks)
                if not runner:
                    runner = TwitterMonitorAccountRunner(
                        twitter_account=full_account,
                        bearer_token=bearer_token,
                        rules=[],
                        twitter_event_callback=self.process_twitter_stream_payload,
                        twitter_credit_insufficient_callback=partial(
                            self._pause_twitter_account_tasks_for_credit_insufficient, twitter_account_id,
                        ),
                    )
                    if stream_enabled:
                        self.twitter_account_runners[runner_key] = runner
                result = await runner.update_twitter_rules(
                    rules,
                    reconcile=bool(pending) or runner.twitter_sync_failed,
                    cleanup_scopes=set(pending) if cleanup_only or not stream_enabled else None,
                )
            if pending and runner.twitter_unremoved_scopes is not None:
                confirmed = {scope: revision for scope, revision in pending.items() if scope not in runner.twitter_unremoved_scopes}
                resolved = twitter_monitor_store.confirm_twitter_remote_cleanup(runner_key, confirmed)
                if resolved:
                    active_scopes = set()
                    for task in desired_tasks:
                        if task.get("enabled") and task.get("twitter_account_id") == twitter_account_id and task.get("twitter_push_engine") == engine:
                            active_scopes.update(self._twitter_task_scope(task)[1])
                    retained_keys = (
                        runner.twitter_synced_subscriptions.values() if engine == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API
                        else runner.twitter_synced_rules.values()
                    )
                    retained_scopes = {twitter_remote_scope_id(key) for key in retained_keys}
                    _twitter_remote_cleanup_log(runner_key, "x_cleanup_confirmed", resolved - active_scopes)
                    _twitter_remote_cleanup_log(runner_key, "x_cleanup_retained", resolved & active_scopes & retained_scopes)
            if result.get("error") == TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL:
                await self._disconnect_twitter_account_runners(twitter_account_id)

    def _build_twitter_account_stream_rules(
        self,
        twitter_account_id: str,
        tasks: List[Dict[str, Any]],
    ) -> List[Dict[str, str]]:
        rules: List[Dict[str, str]] = []
        for task in tasks:
            if not task.get("enabled"):
                continue
            if str(task.get("twitter_push_engine") or "").strip().lower() != TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM:
                continue
            if normalize_twitter_monitor_id(task.get("twitter_account_id")) != twitter_account_id:
                continue
            rule_value = self.build_twitter_monitor_filtered_rule(task)
            task_id = normalize_twitter_monitor_id(task.get("twitter_monitor_task_id"))
            if rule_value and task_id:
                rules.append({"task_id": task_id, "value": rule_value})
        return rules

    def _has_twitter_activity_task_for_account(self, twitter_account_id: str, tasks: List[Dict[str, Any]]) -> bool:
        return any(
            str(task.get("twitter_push_engine") or "").strip().lower() == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API
            and normalize_twitter_monitor_id(task.get("twitter_account_id")) == twitter_account_id
            for task in tasks
        )

    def _build_twitter_account_activity_subscriptions(
        self,
        twitter_account_id: str,
        tasks: List[Dict[str, Any]],
        *,
        include_paused: bool = False,
    ) -> List[Dict[str, Any]]:
        subscriptions: List[Dict[str, Any]] = []
        for task in tasks:
            if not include_paused and not task.get("enabled"):
                continue
            if str(task.get("twitter_push_engine") or "").strip().lower() != TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
                continue
            if normalize_twitter_monitor_id(task.get("twitter_account_id")) != twitter_account_id:
                continue
            task_id = normalize_twitter_monitor_id(task.get("twitter_monitor_task_id"))
            if not task_id:
                continue
            event_types = _twitter_monitor_split_values(task.get("twitter_activity_event_types"))
            user_ids = _twitter_monitor_split_values(task.get("twitter_activity_user_ids"))
            for event_type in event_types:
                if event_type not in TWITTER_MONITOR_ACTIVITY_PUBLIC_EVENT_TYPES:
                    continue
                for user_id in user_ids:
                    subscriptions.append({
                        "task_id": task_id,
                        "event_type": event_type,
                        "filter": {"user_id": user_id},
                    })
        return subscriptions

    def build_twitter_accounts_snapshot(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "accounts": twitter_monitor_store.list_twitter_accounts(),
            "layout_rows": twitter_monitor_store.list_twitter_account_layout_rows(),
        }

    def _build_twitter_task_runtime_snapshot(self, task: Dict[str, Any]) -> Dict[str, Any]:
        twitter_account_id = normalize_twitter_monitor_id(task.get("twitter_account_id"))
        push_engine = str(task.get("twitter_push_engine") or TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM).strip().lower()
        if push_engine not in {TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM, TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API}:
            push_engine = TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM
        runner = self.twitter_account_runners.get(f"{twitter_account_id}:{push_engine}")
        runner_snapshot = runner.build_twitter_status_snapshot() if runner is not None else {}
        runner_status = str(runner_snapshot.get("status") or "stopped")
        runner_connected = bool(runner_snapshot.get("connected"))
        covered = False
        if isinstance(runner, TwitterMonitorAccountRunner):
            covered = runner.has_twitter_remote_coverage(self.build_twitter_monitor_filtered_rule(task))
        elif isinstance(runner, TwitterActivityAccountRunner):
            subscriptions = self._build_twitter_account_activity_subscriptions(twitter_account_id, [task], include_paused=True)
            covered = runner.has_twitter_remote_coverage({twitter_activity_subscription_key(item) for item in subscriptions})
        if runner and runner.twitter_sync_failed and not covered:
            runner_status = "failed"
        runtime_ready = bool(
            task.get("enabled")
            and self.twitter_runtime_running
            and runner_status == "running"
            and runner_connected
            and covered
        )
        remote_stop_pending = self._twitter_task_remote_stop_pending(task)
        return {
            "twitter_task_runtime_ready": runtime_ready and not remote_stop_pending,
            "twitter_task_runtime_status": runner_status,
            "twitter_task_runtime_connected": runner_connected,
            "twitter_task_runtime_push_engine": push_engine,
            "twitter_task_remote_stop_pending": not task.get("enabled") and remote_stop_pending,
        }

    def _twitter_task_remote_stop_pending(self, task: Dict[str, Any]) -> bool:
        engine_key, scopes = self._twitter_task_scope(task)
        return not scopes.isdisjoint(twitter_monitor_store.get_twitter_remote_cleanup().get(engine_key, {}))

    def _twitter_monitor_task_public_snapshot(self, task: Dict[str, Any]) -> Dict[str, Any]:
        snapshot = dict(task)
        snapshot.update(self._build_twitter_task_runtime_snapshot(task))
        return snapshot

    async def create_twitter_account(self, payload: Any) -> Dict[str, Any]:
        account = twitter_monitor_store.create_twitter_account(_twitter_monitor_model_dict(payload))
        twitter_monitor_log(
            TWITTER_MONITOR_LOG_TAG_ACCOUNT,
            _twitter_monitor_log_join([
                log_message('twitter_monitor_twitter_monitor_service.create_twitter_account_02'),
                log_message(
                    'twitter_monitor_twitter_monitor_service.delete_twitter_account_02',
                    f"{_twitter_monitor_log_text(account.get('twitter_account_id'))}",
                ),
                log_message(
                    'twitter_monitor_twitter_monitor_service.delete_twitter_account_01',
                    f"{_twitter_monitor_account_label(account)}",
                ),
                log_message(
                    'twitter_monitor_twitter_monitor_service.create_twitter_account_01',
                    f"{_twitter_monitor_enabled_label(account.get('enabled', True))}",
                ),
            ]),
        )
        await self._reload_twitter_account_if_running(account["twitter_account_id"])
        return {"status": "ok", "account": account}

    async def _disable_twitter_account_locked(self, account_id, changes):
        by_engine = {}
        for task in twitter_monitor_store.list_twitter_monitor_tasks():
            if task["twitter_account_id"] == account_id and task.get("enabled"):
                key, scopes = self._twitter_task_scope(task)
                if scopes:
                    by_engine.setdefault(key, set()).update(scopes)
        for engine in (TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM, TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API):
            key = f"{account_id}:{engine}"
            runner = self.twitter_account_runners.get(key)
            if runner:
                synced = (runner.twitter_synced_rules if engine == TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM
                          else runner.twitter_synced_subscriptions)
                if synced:
                    by_engine.setdefault(key, set()).update(map(twitter_remote_scope_id, synced.values()))
        account = twitter_monitor_store.update_twitter_account(
            account_id, {**changes, "enabled": False}, stop_scopes=by_engine,
        )
        self.resume_twitter_remote_cleanup()
        for key, scopes in by_engine.items():
            _twitter_remote_cleanup_log(key, "x_cleanup_queued", scopes,
                                        monitor_log_field("retry_interval", int(TWITTER_MONITOR_REMOTE_CLEANUP_RETRY_SECONDS)))
        await self._disconnect_twitter_account_runners(account_id)
        return account

    async def _release_twitter_credentials_locked(self, account_id, before):
        if not before:
            raise KeyError("twitter_account_not_found")
        self._ensure_twitter_remote_cleanup_credentials_retained(account_id)
        if before["enabled"]:
            await self._disable_twitter_account_locked(account_id, {})
            engines = {(account_id, key.rsplit(":", 1)[1]) for key in twitter_monitor_store.get_twitter_remote_cleanup()
                       if key.rsplit(":", 1)[0] == account_id}
            if engines:
                await self._sync_enabled_twitter_runners_locked(engines, cleanup_only=True)
        self._ensure_twitter_remote_cleanup_credentials_retained(account_id)

    async def update_twitter_account(self, twitter_account_id: str, payload: Any) -> Dict[str, Any]:
        twitter_account_id = normalize_twitter_monitor_id(twitter_account_id)
        payload_dict = _twitter_monitor_model_dict(payload)
        token = payload_dict.get("bearer_token", payload_dict.get("bearerToken"))
        if token is not None and not token.strip():
            raise ValueError("twitter_account_bearer_token_required")
        if payload_dict.get("label") is not None and not payload_dict["label"].strip():
            raise ValueError("twitter_account_label_required")
        async with self.twitter_runtime_lock:
            before_account = twitter_monitor_store.get_twitter_account_public_snapshot(twitter_account_id)
            if not before_account:
                raise KeyError("twitter_account_not_found")
            if token is not None:
                await self._release_twitter_credentials_locked(twitter_account_id, before_account)
                if payload_dict.get("enabled") is None:
                    payload_dict["enabled"] = before_account["enabled"]
            if token is None and before_account["enabled"] and payload_dict.get("enabled") is False:
                account = await self._disable_twitter_account_locked(twitter_account_id, payload_dict)
            else:
                account = twitter_monitor_store.update_twitter_account(twitter_account_id, payload_dict)
            if self.twitter_runtime_running and account["enabled"] and (token is not None or not before_account["enabled"]):
                full = twitter_monitor_store.get_twitter_account(twitter_account_id)
                await self._start_enabled_twitter_runners_locked([(full, twitter_monitor_store.get_twitter_account_bearer_token(full))])
        twitter_monitor_log(
            TWITTER_MONITOR_LOG_TAG_ACCOUNT,
            _twitter_monitor_log_join([
                log_message('twitter_monitor_twitter_monitor_service.update_twitter_account_01'),
                log_message(
                    'twitter_monitor_twitter_monitor_service.delete_twitter_account_02',
                    f"{_twitter_monitor_log_text(account.get('twitter_account_id'))}",
                ),
                _twitter_monitor_account_update_summary(before_account, account, payload_dict),
            ]),
        )
        return {"status": "ok", "account": account}

    async def delete_twitter_account(self, twitter_account_id: str) -> Dict[str, Any]:
        twitter_account_id = normalize_twitter_monitor_id(twitter_account_id)
        async with self.twitter_runtime_lock:
            before = twitter_monitor_store.get_twitter_account_public_snapshot(twitter_account_id)
            await self._release_twitter_credentials_locked(twitter_account_id, before)
            twitter_monitor_store.pause_twitter_account_tasks(twitter_account_id)
            account = twitter_monitor_store.delete_twitter_account(twitter_account_id)
        twitter_monitor_log(
            TWITTER_MONITOR_LOG_TAG_ACCOUNT,
            _twitter_monitor_log_join([
                log_message('twitter_monitor_twitter_monitor_service.delete_twitter_account_03'),
                log_message(
                    'twitter_monitor_twitter_monitor_service.delete_twitter_account_02',
                    f"{_twitter_monitor_log_text(account.get('twitter_account_id'))}",
                ),
                log_message(
                    'twitter_monitor_twitter_monitor_service.delete_twitter_account_01',
                    f"{_twitter_monitor_account_label(account)}",
                ),
            ]),
        )
        return {
            "status": "ok",
            "account": account,
            "layout_rows": twitter_monitor_store.list_twitter_account_layout_rows(),
        }

    def _ensure_twitter_remote_cleanup_credentials_retained(self, account: str) -> None:
        account = normalize_twitter_monitor_id(account)
        if any(key.rsplit(":", 1)[0] == account for key in twitter_monitor_store.get_twitter_remote_cleanup()):
            raise ValueError("twitter_monitor_remote_stop_account_locked")

    def save_twitter_account_layout(self, payload: Any) -> Dict[str, Any]:
        rows = _twitter_monitor_model_dict(payload).get("rows") or []
        layout = twitter_monitor_store.save_twitter_account_layout_rows(rows)
        twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_ACCOUNT, log_message("social_monitor.account_layout_updated"))
        return {"status": "ok", "layout_rows": layout}

    def list_twitter_monitor_cards(self) -> Dict[str, Any]:
        return {"status": "ok", "cards": twitter_monitor_store.list_twitter_monitor_cards()}

    async def _save_twitter_monitor_card_avatar_from_url(
        self,
        *,
        twitter_card_id: str,
        image_url: str,
    ) -> Dict[str, Any]:
        normalized_card_id = normalize_twitter_monitor_id(twitter_card_id)
        normalized_image_url = _twitter_monitor_profile_image_url(image_url)
        if not normalized_card_id:
            raise KeyError("twitter_monitor_card_not_found")
        if not normalized_image_url:
            return twitter_monitor_store.clear_twitter_monitor_card_avatar(normalized_card_id)
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    normalized_image_url,
                    headers={"User-Agent": "TradingBotTwitterMonitor/1.0"},
                    timeout=aiohttp.ClientTimeout(total=12),
                ) as response:
                    if response.status >= 400:
                        raise ValueError(f"twitter_monitor_avatar_download_failed_{response.status}")
                    avatar_mime, avatar_extension = _twitter_monitor_avatar_mime_and_extension(
                        response.headers.get("content-type"),
                        normalized_image_url,
                    )
                    avatar_bytes = await response.read()
            if not avatar_bytes or len(avatar_bytes) > TWITTER_MONITOR_AVATAR_DOWNLOAD_LIMIT_BYTES:
                raise ValueError("twitter_monitor_avatar_size_invalid")
            for avatar_file in list_twitter_monitor_card_avatar_files(normalized_card_id):
                try:
                    avatar_file.unlink()
                except FileNotFoundError:
                    pass
            avatar_path = build_twitter_monitor_card_avatar_path(normalized_card_id, avatar_extension)
            avatar_path.write_bytes(avatar_bytes)
            return twitter_monitor_store.update_twitter_monitor_card_avatar(
                normalized_card_id,
                avatar_mime=avatar_mime,
                avatar_extension=avatar_extension,
            )
        except Exception as exc:
            card = twitter_monitor_store.clear_twitter_monitor_card_avatar(normalized_card_id)
            twitter_monitor_log(
                TWITTER_MONITOR_LOG_TAG_CARD,
                _twitter_monitor_log_join([
                    log_message(
                        'twitter_monitor_twitter_monitor_service.save_twitter_monitor_card_avatar_from_url_01',
                        f"{_twitter_monitor_log_text(normalized_card_id)}",
                    ),
                    log_message(
                        'twitter_monitor_twitter_monitor_service.delete_all_twitter_monitor_media_files_locked_01',
                        f"{_twitter_monitor_log_text(exc)}",
                    ),
                ]),
            )
            return card

    def get_twitter_monitor_card_avatar_file(self, twitter_card_id: str) -> Dict[str, Any]:
        card = twitter_monitor_store.get_twitter_monitor_card(twitter_card_id)
        if not isinstance(card, dict):
            raise KeyError("twitter_monitor_card_not_found")
        avatar_mime = str(card.get("twitter_avatar_mime") or "").strip()
        avatar_extension = str(card.get("twitter_avatar_extension") or "").strip().lower().lstrip(".")
        if (
            not avatar_mime
            or not avatar_extension
            or not str(card.get("twitter_avatar_updated_at") or "").strip()
            or not bool(card.get("twitter_avatar_available"))
        ):
            raise KeyError("twitter_monitor_card_avatar_not_found")
        avatar_file = next(
            (
                path for path in list_twitter_monitor_card_avatar_files(twitter_card_id)
                if path.suffix.lower().lstrip(".") == avatar_extension
            ),
            None,
        )
        if avatar_file is None or not avatar_file.exists() or not avatar_file.is_file():
            raise KeyError("twitter_monitor_card_avatar_not_found")
        return {
            "path": avatar_file,
            "media_type": avatar_mime,
        }

    async def _lookup_twitter_user_profile(
        self,
        *,
        twitter_account_id: str,
        lookup_kind: str,
        lookup_value: str,
    ) -> Dict[str, Any]:
        full_account = twitter_monitor_store.get_twitter_account(twitter_account_id)
        if not isinstance(full_account, dict):
            raise KeyError("twitter_account_not_found")
        bearer_token = twitter_monitor_store.get_twitter_account_bearer_token(full_account)
        if not bearer_token:
            raise ValueError("twitter_account_bearer_token_required")

        lookup_text = str(lookup_value or "").strip()
        if not lookup_text:
            raise ValueError("twitter_monitor_user_id_required" if lookup_kind == "id" else "twitter_monitor_username_required")
        if lookup_kind == "username":
            path_value = quote(_twitter_monitor_normalize_username(lookup_text), safe="")
            url = f"https://api.x.com/2/users/by/username/{path_value}"
        else:
            path_value = quote(lookup_text, safe="")
            url = f"https://api.x.com/2/users/{path_value}"

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    url,
                    params={"user.fields": TWITTER_MONITOR_USER_FIELDS},
                    headers={"Authorization": f"Bearer {bearer_token}"},
                    timeout=aiohttp.ClientTimeout(total=12),
                ) as response:
                    response_text = await response.text()
                    if response.status >= 400:
                        error_detail = _twitter_monitor_rest_error_detail(response.status, response_text)
                        twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_API, monitor_log_entry(
                            log_message("social_monitor.capture_unavailable"),
                            monitor_log_field("account", twitter_account_id),
                            monitor_log_field("target", lookup_text),
                            monitor_log_field("http_status", response.status),
                        ))
                        if error_detail == TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL:
                            credit_exc = RuntimeError(f"HTTP {response.status}: {response_text}")
                            setattr(credit_exc, "status_code", response.status)
                            setattr(credit_exc, "response_body", response_text)
                            await self._pause_twitter_account_tasks_for_credit_insufficient(
                                twitter_account_id, "user_lookup",
                                credit_exc,
                                True,
                            )
                        raise ValueError(error_detail)
                    try:
                        payload = json.loads(response_text) if response_text else {}
                    except Exception as exc:
                        raise ValueError("twitter_monitor_user_lookup_failed") from exc
        except ValueError:
            raise
        except Exception as exc:
            twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_API, monitor_log_entry(
                log_message("social_monitor.capture_unavailable"),
                monitor_log_field("account", twitter_account_id),
                monitor_log_field("target", lookup_text),
                monitor_log_field("error_type", type(exc).__name__),
            ))
            raise ValueError("twitter_monitor_user_lookup_failed") from exc

        user_data = payload.get("data") if isinstance(payload, dict) else {}
        if not isinstance(user_data, dict) or not str(user_data.get("id") or "").strip():
            raise ValueError("twitter_monitor_user_not_found")
        username = _twitter_monitor_clean_username(user_data.get("username"))
        return {
            "twitter_user_id": str(user_data.get("id") or "").strip(),
            "twitter_user_created_at": _twitter_monitor_clean_text(user_data.get("created_at")),
            "twitter_username": username,
            "twitter_display_name": _twitter_monitor_clean_text(user_data.get("name")),
            "twitter_profile_image_url": _twitter_monitor_profile_image_url(user_data.get("profile_image_url")),
            "twitter_profile_url": _twitter_monitor_profile_url(username),
            "twitter_description": _twitter_monitor_clean_text(user_data.get("description")),
            "twitter_website_url": _twitter_monitor_clean_text(user_data.get("url")),
            "twitter_verified": bool(user_data.get("verified")),
            "twitter_verified_type": _twitter_monitor_clean_text(user_data.get("verified_type")),
            "twitter_public_metrics": deepcopy(user_data.get("public_metrics") if isinstance(user_data.get("public_metrics"), dict) else {}),
            "twitter_lookup_updated_at": twitter_monitor_utc_now_iso(),
            "source": {"rest_user": deepcopy(user_data)},
        }

    async def generate_twitter_monitor_card(self, payload: Any) -> Dict[str, Any]:
        request_payload = _twitter_monitor_model_dict(payload)
        twitter_account_id = normalize_twitter_monitor_id(request_payload.get("twitter_account_id") or request_payload.get("twitterAccountId"))
        username = _twitter_monitor_normalize_username(request_payload.get("username"))
        twitter_monitor_log(
            TWITTER_MONITOR_LOG_TAG_CARD,
            log_message(
                'twitter_monitor_twitter_monitor_service.generate_twitter_monitor_card_02',
                f"{_twitter_monitor_log_text(username)}",
            ),
        )
        user_profile = await self._lookup_twitter_user_profile(
            twitter_account_id=twitter_account_id,
            lookup_kind="username",
            lookup_value=username,
        )
        card, updated_existing = twitter_monitor_store.upsert_twitter_monitor_card(user_profile)
        card = await self._save_twitter_monitor_card_avatar_from_url(
            twitter_card_id=card.get("twitter_card_id"),
            image_url=user_profile.get("twitter_profile_image_url"),
        )
        twitter_monitor_log(
            TWITTER_MONITOR_LOG_TAG_CARD,
            log_message(
                'twitter_monitor_twitter_monitor_service.generate_twitter_monitor_card_01',
                f"{_twitter_monitor_log_text(card.get('twitter_card_name'))}",
                f"{_twitter_monitor_log_text(card.get('twitter_username'))}",
                f"{_twitter_monitor_log_text(card.get('twitter_user_id'))}",
            ),
        )
        return {"status": "ok", "card": card, "updated_existing": updated_existing}

    async def update_twitter_monitor_card(self, twitter_card_id: str, payload: Any) -> Dict[str, Any]:
        card = twitter_monitor_store.update_twitter_monitor_card(twitter_card_id, _twitter_monitor_model_dict(payload))
        twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_CARD, log_message(
            'twitter_monitor_twitter_monitor_service.update_twitter_monitor_card_01',
            f"{_twitter_monitor_log_text(card.get('twitter_card_name'))}",
        ))
        return {"status": "ok", "card": card}

    async def refresh_twitter_monitor_card(self, twitter_card_id: str, twitter_account_id: str) -> Dict[str, Any]:
        card_before = twitter_monitor_store.get_twitter_monitor_card(twitter_card_id)
        if not isinstance(card_before, dict):
            raise KeyError("twitter_monitor_card_not_found")
        twitter_user_id = _twitter_monitor_clean_text(card_before.get("twitter_user_id"))
        user_profile = await self._lookup_twitter_user_profile(
            twitter_account_id=twitter_account_id,
            lookup_kind="id",
            lookup_value=twitter_user_id,
        )
        card = twitter_monitor_store.refresh_twitter_monitor_card(twitter_card_id, user_profile)
        card = await self._save_twitter_monitor_card_avatar_from_url(
            twitter_card_id=card.get("twitter_card_id"),
            image_url=user_profile.get("twitter_profile_image_url"),
        )
        twitter_monitor_log(
            TWITTER_MONITOR_LOG_TAG_CARD,
            log_message(
                'twitter_monitor_twitter_monitor_service.refresh_twitter_monitor_card_01',
                f"{_twitter_monitor_log_text(card.get('twitter_card_name'))}",
                f"{_twitter_monitor_log_text(card.get('twitter_username'))}",
                f"{_twitter_monitor_log_text(card.get('twitter_user_id'))}",
            ),
        )
        return {"status": "ok", "card": card}

    async def delete_twitter_monitor_card(self, twitter_card_id: str, *, delete_history: bool = False) -> Dict[str, Any]:
        from twitter_monitor.twitter_past_search import ensure_twitter_past_author_idle

        current = twitter_monitor_store.get_twitter_monitor_card(twitter_card_id)
        if current:
            ensure_twitter_past_author_idle(current["twitter_user_id"])
        card = twitter_monitor_store.delete_twitter_monitor_card(twitter_card_id, delete_history=delete_history)
        twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_CARD, log_message(
            'twitter_monitor_twitter_monitor_service.delete_twitter_monitor_card_01',
            f"{_twitter_monitor_log_text(card.get('twitter_card_name'))}",
        ))
        return {"status": "ok", "card": card}

    def build_twitter_log_settings(self) -> Dict[str, Any]:
        twitter_log_settings = twitter_monitor_store.get_twitter_log_settings()
        return {
            "record_enabled": bool(twitter_log_settings.get("record_enabled")),
            "transport_enabled": bool(twitter_log_settings.get("transport_enabled")),
            "max_seq": twitter_monitor_log_manager.build_twitter_log_settings_response().get("max_seq", 0),
        }

    def update_twitter_log_settings(self, payload: Any) -> Dict[str, Any]:
        request_payload = _twitter_monitor_model_dict(payload)
        before = twitter_monitor_store.get_twitter_log_settings()
        twitter_log_settings = twitter_monitor_store.update_twitter_log_settings(
            record_enabled=request_payload.get("record_enabled"),
            transport_enabled=request_payload.get("transport_enabled"),
        )
        response = twitter_monitor_log_manager.apply_twitter_log_settings(
            record_enabled=twitter_log_settings.get("record_enabled"),
            transport_enabled=twitter_log_settings.get("transport_enabled"),
        )
        if any(before.get(key) != twitter_log_settings.get(key) for key in ("record_enabled", "transport_enabled")):
            twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_SYS, monitor_log_entry(
                log_message("social_monitor.settings_updated"),
                monitor_log_switch("record_logs", twitter_log_settings.get("record_enabled")),
                monitor_log_switch("show_logs", twitter_log_settings.get("transport_enabled")),
            ))
        return response

    def get_twitter_logs(self, after_seq: int = -1) -> Dict[str, Any]:
        return twitter_monitor_log_manager.get_twitter_logs(after_seq)

    def clear_twitter_logs(self) -> Dict[str, Any]:
        return twitter_monitor_log_manager.clear_twitter_logs()

    def build_twitter_monitor_tasks_snapshot(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "twitter_remote_stop_pending": bool(twitter_monitor_store.get_twitter_remote_cleanup()),
            "tasks": [
                self._twitter_monitor_task_public_snapshot(task)
                for task in twitter_monitor_store.list_twitter_monitor_tasks()
            ],
            "task_groups": twitter_monitor_store.list_twitter_monitor_task_groups(),
            "default_task_group_id": twitter_monitor_store.get_twitter_monitor_default_task_group_id(),
            "global_keywords": twitter_monitor_store.get_twitter_monitor_global_keywords(),
        }

    def get_twitter_monitor_global_keywords(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "global_keywords": twitter_monitor_store.get_twitter_monitor_global_keywords(),
        }

    def update_twitter_monitor_global_keywords(self, payload: Any) -> Dict[str, Any]:
        global_keywords = twitter_monitor_store.update_twitter_monitor_global_keywords(
            _twitter_monitor_model_dict(payload)
        )
        twitter_monitor_log(
            TWITTER_MONITOR_LOG_TAG_SYS,
            monitor_log_entry(
                log_message("social_monitor.global_keywords_updated"),
                monitor_log_field("blacklist_count", len(global_keywords.get("blacklist_keywords") or [])),
                monitor_log_field("whitelist_count", len(global_keywords.get("whitelist_keywords") or [])),
            ),
        )
        return {"status": "ok", "global_keywords": global_keywords}

    async def create_twitter_monitor_task(self, payload: Any) -> Dict[str, Any]:
        task = twitter_monitor_store.create_twitter_monitor_task(_twitter_monitor_model_dict(payload))
        try:
            self._ensure_twitter_task_has_rule(task)
        except Exception:
            twitter_monitor_store.delete_twitter_monitor_task(task.get("twitter_monitor_task_id"))
            raise
        self._log_twitter_task_change("task_created", task)
        if task.get("enabled") and not self._build_twitter_task_runtime_snapshot(task)["twitter_task_runtime_ready"]:
            await self.sync_twitter_runtime_tasks_if_running(task)
        task = twitter_monitor_store.get_twitter_monitor_task(task["twitter_monitor_task_id"]) or task
        return {"status": "ok", "task": self._twitter_monitor_task_public_snapshot(task)}

    async def update_twitter_monitor_task(self, twitter_monitor_task_id: str, payload: Any) -> Dict[str, Any]:
        before_task = twitter_monitor_store.get_twitter_monitor_task(twitter_monitor_task_id) or {}
        changes = _twitter_monitor_model_dict(payload)
        if changes.keys() == {"notification"}:
            task = twitter_monitor_store.update_twitter_monitor_task(twitter_monitor_task_id, changes)
            details = notification_changes(before_task["notification"], task["notification"])
            if details:
                _twitter_task_log(task, log_message("social_monitor.task_updated"), *details)
            return {"status": "ok", "task": self._twitter_monitor_task_public_snapshot(task)}
        manually_pausing = changes.keys() == {"enabled"} and changes["enabled"] is False
        if manually_pausing:
            self._queue_twitter_task_remote_cleanup([before_task], pending_task_id=before_task.get("twitter_monitor_task_id", ""))
        task = twitter_monitor_store.update_twitter_monitor_task(twitter_monitor_task_id, changes)
        try:
            self._ensure_twitter_task_has_rule(task)
        except Exception:
            if before_task:
                twitter_monitor_store.update_twitter_monitor_task(twitter_monitor_task_id, before_task)
            raise
        action = "task_updated"
        if before_task.get("enabled") != task.get("enabled"):
            action = "task_resumed" if task.get("enabled") else "task_paused"
        self._log_twitter_task_change(action, task, *notification_changes(before_task["notification"], task["notification"]))
        if not manually_pausing:
            self._queue_twitter_task_remote_cleanup([before_task])
        if task.get("enabled") and not self._build_twitter_task_runtime_snapshot(task)["twitter_task_runtime_ready"]:
            await self.sync_twitter_runtime_tasks_if_running(before_task, task)
        task = twitter_monitor_store.get_twitter_monitor_task(twitter_monitor_task_id) or task
        return {"status": "ok", "task": self._twitter_monitor_task_public_snapshot(task)}

    async def delete_twitter_monitor_task(self, twitter_monitor_task_id: str) -> Dict[str, Any]:
        before_task = twitter_monitor_store.get_twitter_monitor_task(twitter_monitor_task_id)
        if before_task:
            self._queue_twitter_task_remote_cleanup([before_task], pending_task_id=before_task["twitter_monitor_task_id"])
        task = twitter_monitor_store.delete_twitter_monitor_task(twitter_monitor_task_id)
        self._log_twitter_task_change("task_deleted", task)
        return {
            "status": "ok",
            "task": self._twitter_monitor_task_public_snapshot({**task, "enabled": False}),
        }

    def create_twitter_monitor_task_group(self, payload: Any) -> Dict[str, Any]:
        group = twitter_monitor_store.create_twitter_monitor_task_group(_twitter_monitor_model_dict(payload))
        twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_TASK_GROUP, log_message(
            'twitter_monitor_twitter_monitor_service.create_twitter_monitor_task_group_01',
            f"{_twitter_monitor_log_text(group.get('twitter_task_group_title'))}",
        ))
        return self._build_twitter_task_group_response(group)

    def update_twitter_monitor_task_group(self, twitter_task_group_id: str, payload: Any) -> Dict[str, Any]:
        group = twitter_monitor_store.update_twitter_monitor_task_group(twitter_task_group_id, _twitter_monitor_model_dict(payload))
        twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_TASK_GROUP, log_message(
            'twitter_monitor_twitter_monitor_service.update_twitter_monitor_task_group_01',
            f"{_twitter_monitor_log_text(group.get('twitter_task_group_title'))}",
        ))
        return self._build_twitter_task_group_response(group)

    def delete_twitter_monitor_task_group(self, twitter_task_group_id: str) -> Dict[str, Any]:
        group = twitter_monitor_store.delete_twitter_monitor_task_group(twitter_task_group_id)
        twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_TASK_GROUP, log_message(
            'twitter_monitor_twitter_monitor_service.delete_twitter_monitor_task_group_01',
            f"{_twitter_monitor_log_text(group.get('twitter_task_group_title'))}",
        ))
        return self._build_twitter_task_group_response(group)

    def save_twitter_monitor_task_group_layout(self, payload: Any) -> Dict[str, Any]:
        result = twitter_monitor_store.save_twitter_monitor_task_group_layout(_twitter_monitor_model_dict(payload))
        twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_TASK_GROUP, log_message('twitter_monitor_twitter_monitor_service.save_twitter_monitor_task_group_layout_01'))
        return {"status": "ok", **result}

    def _read_twitter_monitor_task_form_layout(self) -> Dict[str, Any]:
        if TWITTER_MONITOR_TASK_FORM_LAYOUT_PATH.exists():
            layout = json.loads(TWITTER_MONITOR_TASK_FORM_LAYOUT_PATH.read_text(encoding="utf-8"))
            if isinstance(layout, dict):
                return {
                    "pinnedRuleFieldIds": _twitter_monitor_clean_task_form_rule_field_ids(
                        layout.get("pinnedRuleFieldIds")
                    ),
                    "updatedAt": str(layout.get("updatedAt") or ""),
                }
        return {
            "pinnedRuleFieldIds": list(TWITTER_MONITOR_TASK_FORM_DEFAULT_PINNED_RULE_FIELD_IDS),
            "updatedAt": "",
        }

    def get_twitter_monitor_task_form_layout(self) -> Dict[str, Any]:
        return {"status": "ok", "layout": self._read_twitter_monitor_task_form_layout()}

    def update_twitter_monitor_task_form_layout(self, payload: Any) -> Dict[str, Any]:
        payload_dict = _twitter_monitor_model_dict(payload)
        before_layout = self._read_twitter_monitor_task_form_layout()
        before_pinned = _twitter_monitor_clean_task_form_rule_field_ids(before_layout.get("pinnedRuleFieldIds"))
        next_pinned = _twitter_monitor_clean_task_form_rule_field_ids(
            payload_dict.get("pinned_rule_field_ids", payload_dict.get("pinnedRuleFieldIds"))
        )
        layout = {
            "pinnedRuleFieldIds": next_pinned,
            "updatedAt": twitter_monitor_utc_now_iso(),
        }
        ensure_twitter_monitor_dirs()
        TWITTER_MONITOR_TASK_FORM_LAYOUT_PATH.write_text(
            json.dumps(layout, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        before_set = set(before_pinned)
        next_set = set(next_pinned)
        for field_id in TWITTER_MONITOR_TASK_FORM_RULE_FIELD_ORDER:
            field_label = _twitter_monitor_task_form_rule_field_label(field_id)
            if field_id not in before_set and field_id in next_set:
                twitter_monitor_log(
                    TWITTER_MONITOR_LOG_TAG_SYS,
                    log_message('twitter_monitor_twitter_monitor_service.update_twitter_monitor_task_form_layout_02', f"{field_label}"),
                )
            elif field_id in before_set and field_id not in next_set:
                twitter_monitor_log(
                    TWITTER_MONITOR_LOG_TAG_SYS,
                    log_message('twitter_monitor_twitter_monitor_service.update_twitter_monitor_task_form_layout_01', f"{field_label}"),
                )
        return {"status": "ok", "layout": layout}

    def _build_twitter_task_group_response(self, group: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "status": "ok",
            "task_group": group,
            "task_groups": twitter_monitor_store.list_twitter_monitor_task_groups(),
            "default_task_group_id": twitter_monitor_store.get_twitter_monitor_default_task_group_id(),
        }

    def list_twitter_monitor_events(self, twitter_monitor_task_id: str = "", limit: int = 200) -> List[Dict[str, Any]]:
        return twitter_monitor_store.list_twitter_monitor_events(
            twitter_monitor_task_id=twitter_monitor_task_id,
            limit=limit,
        )

    def _twitter_monitor_filtered_rule_field_has_value(self, visual_rules: Dict[str, Any], field_id: str) -> bool:
        if field_id in {"languages", "contentFeatures", "excludedContentFeatures"}:
            return bool(visual_rules.get(field_id))
        return bool(_twitter_monitor_parse_operator_expressions(visual_rules.get(field_id)))

    def _twitter_monitor_has_standalone_filtered_rule(self, visual_rules: Dict[str, Any]) -> bool:
        standalone_field_ids = (
            "publishers",
            "recipients",
            "retweetsOf",
            "urls",
            "mentions",
            "keywords",
            "hashtags",
            "cashtags",
            "conversationIds",
            "replyToTweetIds",
            "retweetTweetIds",
        )
        return any(
            self._twitter_monitor_filtered_rule_field_has_value(visual_rules, field_id)
            for field_id in standalone_field_ids
        )

    def _validate_twitter_monitor_filtered_content_mode_intersections(
        self,
        visual_rules: Dict[str, Any],
        content_modes: Any,
    ) -> None:
        selected_modes = _twitter_monitor_clean_content_modes(content_modes) or list(TWITTER_MONITOR_CONTENT_MODE_ORDER)
        mode_requirements = (
            ("recipients", {"reply"}),
            ("replyToTweetIds", {"reply"}),
            ("retweetsOf", {"retweet"}),
            ("retweetTweetIds", {"retweet"}),
        )
        for field_id, required_modes in mode_requirements:
            if self._twitter_monitor_filtered_rule_field_has_value(visual_rules, field_id) and not required_modes.intersection(selected_modes):
                raise ValueError("twitter_monitor_content_mode_no_intersection")

    def _validate_twitter_monitor_filtered_content_feature_intersections(
        self,
        visual_rules: Dict[str, Any],
    ) -> None:
        content_features = set(_twitter_monitor_content_feature_values(visual_rules.get("contentFeatures")))
        excluded_content_features = set(_twitter_monitor_content_feature_values(visual_rules.get("excludedContentFeatures")))
        if content_features.intersection(excluded_content_features):
            raise ValueError("twitter_monitor_content_feature_conflict")
        for excluded_feature in excluded_content_features:
            for field_id in TWITTER_MONITOR_EXCLUDED_CONTENT_FEATURE_FIELD_REQUIREMENTS.get(excluded_feature, ()):
                if self._twitter_monitor_filtered_rule_field_has_value(visual_rules, field_id):
                    raise ValueError("twitter_monitor_content_feature_no_intersection")

    def _ensure_twitter_task_has_rule(self, task: Dict[str, Any]) -> None:
        push_engine = str(task.get("twitter_push_engine") or "").strip().lower()
        if push_engine == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
            event_types = _twitter_monitor_split_values(task.get("twitter_activity_event_types"))
            card_ids = _twitter_monitor_split_values(task.get("twitter_activity_card_ids"))
            user_ids = _twitter_monitor_split_values(task.get("twitter_activity_user_ids"))
            if not event_types:
                raise ValueError("twitter_monitor_activity_event_type_required")
            if not card_ids:
                raise ValueError("twitter_monitor_activity_card_required")
            if not user_ids:
                raise ValueError("twitter_monitor_activity_user_id_required")
            return
        visual_rules = task.get("twitter_visual_rules") if isinstance(task.get("twitter_visual_rules"), dict) else {}
        publishers = [
            username
            for username in (_twitter_monitor_rule_username(item) for item in _twitter_monitor_split_values(visual_rules.get("publishers")))
            if username
        ]
        if not publishers:
            raise ValueError("twitter_monitor_task_publisher_required")
        if not self._twitter_monitor_has_standalone_filtered_rule(visual_rules):
            raise ValueError("twitter_monitor_task_standalone_rule_required")
        self._validate_twitter_monitor_filtered_content_feature_intersections(visual_rules)
        self._validate_twitter_monitor_filtered_content_mode_intersections(
            visual_rules,
            task.get("twitter_content_modes"),
        )
        rule = self.build_twitter_monitor_filtered_rule(task)
        if not rule:
            raise ValueError("twitter_monitor_task_rule_required")
        if len(rule) > TWITTER_MONITOR_FILTERED_RULE_MAX_LENGTH:
            raise ValueError("twitter_monitor_task_rule_too_long")

    def _log_twitter_task_change(self, action: str, task: Dict[str, Any], *changes: str) -> None:
        sections = [
            *changes,
            monitor_log_field("task", _twitter_monitor_task_label(task)),
            monitor_log_field("account", task.get("twitter_account_id")),
        ]
        if action != "task_deleted":
            sections.append(monitor_log_switch("status", task.get("enabled")))
            if task.get("twitter_task_limit_mode") == "count":
                count = task.get("twitter_task_push_limit_count")
                sections.append(monitor_log_field("delivery_limit", count or log_message("social_monitor.unlimited")))
            else:
                budget = task.get("twitter_task_budget_amount")
                sections.append(monitor_log_field(
                    "budget", f"${budget:.3f}" if budget is not None else log_message("social_monitor.unlimited"),
                ))
        if task.get("twitter_push_engine") == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
            sections.extend((
                monitor_log_field("event_type", ", ".join(task.get("twitter_activity_event_types") or [])),
                monitor_log_field("user_id", ", ".join(task.get("twitter_activity_user_ids") or [])),
            ))
        else:
            sections.append(monitor_log_field("rule", self.build_twitter_monitor_filtered_rule(task)))
        _twitter_task_log(task, log_message(f"social_monitor.{action}"), *sections)

    def build_twitter_monitor_filtered_rule(self, task: Dict[str, Any]) -> str:
        rule = self._build_twitter_visual_rule(task.get("twitter_visual_rules"))
        content_mode_rule = _twitter_monitor_content_mode_rule(task.get("twitter_content_modes"))
        if content_mode_rule:
            rule = " ".join([item for item in [rule, content_mode_rule] if item]).strip()
        return _twitter_monitor_compact_rule_spaces(rule)

    def _build_twitter_visual_rule(self, visual_rules: Any) -> str:
        if not isinstance(visual_rules, dict):
            return ""
        positive_groups = [
            _twitter_monitor_or_group([f"from:{username}" for username in (_twitter_monitor_rule_username(item) for item in _twitter_monitor_split_values(visual_rules.get("publishers"))) if username]),
            _twitter_monitor_or_group(_twitter_monitor_username_rule_items(visual_rules.get("recipients"), "to")),
            _twitter_monitor_or_group(_twitter_monitor_username_rule_items(visual_rules.get("retweetsOf"), "retweets_of")),
            _twitter_monitor_or_group(_twitter_monitor_url_rule_items(visual_rules.get("urls"))),
            _twitter_monitor_or_group(_twitter_monitor_mention_rule_items(visual_rules.get("mentions"))),
            _twitter_monitor_or_group(_twitter_monitor_text_rule_items(visual_rules.get("keywords"))),
            _twitter_monitor_or_group(_twitter_monitor_prefixed_rule_items(visual_rules.get("hashtags"), "#")),
            _twitter_monitor_or_group(_twitter_monitor_prefixed_rule_items(visual_rules.get("cashtags"), "$")),
            _twitter_monitor_or_group([item for item in (_twitter_monitor_language_rule_item(item) for item in _twitter_monitor_split_values(visual_rules.get("languages"))) if item]),
            _twitter_monitor_or_group(_twitter_monitor_post_id_rule_items(visual_rules.get("conversationIds"), "conversation_id")),
            _twitter_monitor_or_group(_twitter_monitor_post_id_rule_items(visual_rules.get("replyToTweetIds"), "in_reply_to_tweet_id")),
            _twitter_monitor_or_group(_twitter_monitor_post_id_rule_items(visual_rules.get("retweetTweetIds"), "retweets_of_tweet_id")),
        ]
        content_features = _twitter_monitor_content_feature_values(visual_rules.get("contentFeatures"))
        positive_groups.extend(f"has:{feature}" for feature in content_features)
        excluded_content_features = [
            feature
            for feature in _twitter_monitor_content_feature_values(visual_rules.get("excludedContentFeatures"))
            if feature not in content_features
        ]
        positive_groups.extend(f"-has:{feature}" for feature in excluded_content_features)
        exclude_terms = [
            *_twitter_monitor_exclude_rule_items(visual_rules.get("excludes")),
        ]
        return _twitter_monitor_compact_rule_spaces(" ".join([*filter(None, positive_groups), *exclude_terms]))

    async def process_twitter_stream_payload(self, twitter_account_id: str, payload: Dict[str, Any]) -> None:
        await self._deliver_twitter_payload(twitter_account_id, payload, TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM)

    async def process_twitter_activity_payload(self, twitter_account_id: str, payload: Dict[str, Any]) -> None:
        await self._deliver_twitter_payload(twitter_account_id, payload, TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API)

    async def _deliver_twitter_payload(self, account_id, payload, engine):
        runner_key = f"{account_id}:{engine}"
        runner = self.twitter_account_runners.get(runner_key)
        if not runner:
            return
        # 同一连接按到达顺序处理推送。先分发所有命中，再保存正文，最后在锁外下载附件。
        media = []
        async with runner.twitter_delivery_lock:
            if self.twitter_account_runners.get(runner_key) is not runner:
                return
            batch = []
            if engine == TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
                await self._collect_twitter_activity_events(account_id, payload, runner, batch)
            else:
                self._collect_twitter_stream_events(account_id, payload, runner, batch)
            for task, event, triggered, _, _ in batch:
                if triggered:
                    await dispatch_twitter_monitor_event(event)
            for task, event, triggered, keywords, mismatch in batch:
                try:
                    await self._append_twitter_monitor_chat_record(
                        twitter_task=task, twitter_event=event, triggered=triggered,
                        keyword_filter_enabled=keywords, post_filter_mismatch=mismatch,
                    )
                    if task.get("twitter_enable_media") and event.get("twitter_media_items"):
                        media.append((task, event))
                except Exception as exc:
                    _twitter_task_log(task, log_message("social_monitor.record_failed"), monitor_log_field("error_type", type(exc).__name__))
        if media:
            await asyncio.gather(*(self._attach_twitter_media(task, event) for task, event in media))

    def _collect_twitter_stream_events(self, twitter_account_id, payload, runner, batch):
        post_data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        if not isinstance(runner, TwitterMonitorAccountRunner) or not isinstance(post_data, dict):
            return
        matching_rules = payload.get("matching_rules") or payload.get("matchingRules") or []
        if not isinstance(matching_rules, list):
            return
        rules_by_key = {}
        for rule in matching_rules:
            if not isinstance(rule, dict):
                continue
            rule_key = runner.match_twitter_rule(str(rule.get("id") or ""))
            if rule_key is not None:
                rules_by_key[rule_key] = rule
        if not rules_by_key:
            return
        rules = self._build_twitter_account_stream_rules(
            twitter_account_id, twitter_monitor_store.list_twitter_monitor_tasks()
        )
        for rule in rules:
            rule_key = twitter_filtered_rule_key(rule["value"])
            matched_rule = rules_by_key.get(rule_key)
            if not matched_rule:
                continue
            task_id = rule["task_id"]
            task = twitter_monitor_store.get_twitter_monitor_task(task_id)
            twitter_event = self._match_twitter_task_payload(
                twitter_account_id=twitter_account_id,
                twitter_task=task or {},
                payload=payload,
                post_data=post_data,
                matched_rule=matched_rule,
                rule_key=rule_key,
            )
            if not twitter_event:
                continue
            _twitter_task_log(
                task, log_message("social_monitor.task_triggered"),
                monitor_log_field("account", twitter_account_id),
                monitor_log_field("remote_id", twitter_event.get("twitter_matching_rule_id")),
                *_twitter_monitor_event_log_parts(twitter_event),
            )
            twitter_event = twitter_monitor_store.add_twitter_monitor_event(
                twitter_event, on_limit_pause=lambda: self._queue_twitter_task_remote_cleanup([task])
            )
            notify_social_monitor_trigger("twitter", task, twitter_event["twitter_event_id"])
            twitter_event["twitter_history_urls"] = [
                (str(item.get("url") or ""), str(item.get("expanded_url") or ""))
                for item in (post_data.get("entities") or {}).get("urls") or []
                if isinstance(item, dict)
            ]
            if _twitter_monitor_task_limit_paused(twitter_event):
                _twitter_task_log(task, log_message("social_monitor.task_limit_reached"), _twitter_monitor_task_usage(twitter_event))
            batch.append((task, twitter_event, True, False, ""))

    async def _collect_twitter_activity_events(self, twitter_account_id, payload, runner, batch):
        activity_data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        if not isinstance(runner, TwitterActivityAccountRunner) or not isinstance(activity_data, dict):
            return
        tag = str(activity_data.get("tag") or payload.get("tag") or "").strip()
        key = runner.match_twitter_subscription(tag)
        if not key:
            return
        subscriptions = self._build_twitter_account_activity_subscriptions(
            twitter_account_id, twitter_monitor_store.list_twitter_monitor_tasks()
        )
        for item in subscriptions:
            if twitter_activity_subscription_key(item) == key:
                result = await self._process_twitter_activity_task_payload(
                    twitter_account_id, item["task_id"], key[1], activity_data
                )
                if result:
                    batch.append(result)

    async def _process_twitter_activity_task_payload(
        self, twitter_account_id: str, task_id: str, user_id: str, activity_data: Dict[str, Any]
    ) -> Optional[tuple[dict, dict, bool, bool, str]]:
        task = twitter_monitor_store.get_twitter_monitor_task(task_id)
        twitter_event = self._match_twitter_activity_payload(
            twitter_account_id=twitter_account_id,
            twitter_task=task or {},
            user_id=user_id,
            activity_data=activity_data,
        )
        if not twitter_event:
            return
        twitter_event = twitter_monitor_store.add_twitter_monitor_activity_push(
            twitter_event, on_limit_pause=lambda: self._queue_twitter_task_remote_cleanup([task])
        )
        if _twitter_monitor_task_limit_paused(twitter_event):
            _twitter_task_log(task, log_message("social_monitor.task_limit_reached"), _twitter_monitor_task_usage(twitter_event))
        event_type = twitter_event.get("twitter_activity_event_type")
        post_filter_mismatch = ""
        if event_type == "post.delete":
            post_filter_mismatch = await asyncio.to_thread(
                self._apply_twitter_deleted_post_filter, twitter_event, task, user_id,
            )
        elif event_type == "post.create":
            post_data = twitter_event["twitter_activity_payload"]
            post_filter_mismatch = activity_post_filter_mismatch(
                activity_data, post_data, _twitter_monitor_content_types(post_data),
                normalize_post_filter(task.get("twitter_activity_post_filter")),
            )
        triggered = not post_filter_mismatch
        keyword_filter_enabled = False
        if event_type in TWITTER_MONITOR_ACTIVITY_LOCAL_FILTER_EVENT_TYPES:
            keyword_result = _twitter_monitor_activity_keyword_match_result(
                match_text=twitter_event.get("twitter_activity_keyword_match_text"),
                local_filters=(task or {}).get("twitter_activity_local_filters"),
                global_keywords=twitter_monitor_store.get_twitter_monitor_global_keywords(),
            )
            keyword_filter_enabled = keyword_result["enabled"]
            triggered = triggered and keyword_result["matched"]
            if triggered:
                twitter_event["twitter_matched_keywords"] = keyword_result["keywords"]
                twitter_event["twitter_matched_negative_keywords"] = keyword_result["negative_keywords"]
            elif not post_filter_mismatch:
                _twitter_task_log(
                    task, log_message("social_monitor.task_delivery_filtered"),
                    monitor_log_field("reason", _twitter_monitor_activity_keyword_mismatch_log_detail(keyword_result)),
                    *_twitter_monitor_event_log_parts(twitter_event),
                )
        if post_filter_mismatch:
            _twitter_task_log(
                task, log_message("social_monitor.task_delivery_filtered"),
                log_message(f"twitter_monitor_twitter_monitor_service.activity_post_filter_{post_filter_mismatch}"),
                *_twitter_monitor_event_log_parts(twitter_event),
            )
        if triggered:
            _twitter_task_log(
                task, log_message("social_monitor.task_triggered"),
                monitor_log_field("account", twitter_account_id),
                *_twitter_monitor_event_log_parts(twitter_event),
            )
            twitter_event = twitter_monitor_store.add_twitter_monitor_event(
                twitter_event, on_limit_pause=lambda: self._queue_twitter_task_remote_cleanup([task])
            )
            notify_social_monitor_trigger("twitter", task, twitter_event["twitter_event_id"])
            if _twitter_monitor_task_limit_paused(twitter_event) and not twitter_event.get("twitter_activity_push_recorded"):
                _twitter_task_log(task, log_message("social_monitor.task_limit_reached"), _twitter_monitor_task_usage(twitter_event))
        return task, twitter_event, triggered, keyword_filter_enabled, post_filter_mismatch

    def _apply_twitter_deleted_post_filter(self, event, task, user_id):
        from twitter_monitor.twitter_past_store import twitter_past_store

        post_id = event["twitter_post_id"]
        if not post_id:
            return "deleted_text_unavailable"
        text = ""
        for lookup, args in (
            (self._chat_archive.published_post_text, (post_id,)),
            (twitter_past_store.post_text, (user_id, post_id)),
        ):
            try:
                text = lookup(*args)
            except (OSError, sqlite3.Error) as exc:
                _twitter_task_log(task, log_message("social_monitor.record_failed"),
                                  monitor_log_field("error_type", type(exc).__name__))
                continue
            if text.strip():
                break
        if not text.strip():
            return "deleted_text_unavailable"
        event["twitter_post_text"] = text
        event["twitter_activity_keyword_match_text"] = text
        filters = task["twitter_activity_local_filters"]
        filter_id = filters.get("deleted_post_id")
        if filters["mode"] == "off" and filter_id and filter_id != post_id:
            return "deleted_post_id"
        return ""

    def _match_twitter_task_payload(
        self,
        *,
        twitter_account_id: str,
        twitter_task: Dict[str, Any],
        payload: Dict[str, Any],
        post_data: Dict[str, Any],
        matched_rule: Dict[str, Any],
        rule_key: TwitterFilteredRuleKey,
    ) -> Optional[Dict[str, Any]]:
        if not twitter_task.get("enabled"):
            return None
        if str(twitter_task.get("twitter_push_engine") or "").strip().lower() != TWITTER_MONITOR_PUSH_ENGINE_FILTERED_STREAM:
            return None
        task_id = normalize_twitter_monitor_id(twitter_task.get("twitter_monitor_task_id"))
        if not task_id:
            return None
        if normalize_twitter_monitor_id(twitter_task.get("twitter_account_id")) != normalize_twitter_monitor_id(twitter_account_id):
            return None
        rule_value = self.build_twitter_monitor_filtered_rule(twitter_task)
        if twitter_filtered_rule_key(rule_value) != rule_key:
            return None
        content_types = _twitter_monitor_content_types(post_data)
        content_type = content_types[0]
        content_modes = _twitter_monitor_clean_content_modes(twitter_task.get("twitter_content_modes"))
        if content_modes and not set(content_modes).intersection(content_types):
            return None
        author_id = str(post_data.get("author_id") or "").strip()
        author = _twitter_monitor_extract_author(payload, author_id)
        post_id = str(post_data.get("id") or "").strip()
        author_username = str(author.get("username") or "").strip()
        received_at = twitter_monitor_utc_now_iso()
        return {
            "twitter_event_id": f"{task_id}_{_twitter_event_utc_now_compact()}",
            "twitter_monitor_task_id": task_id,
            "twitter_account_id": normalize_twitter_monitor_id(twitter_account_id),
            "twitter_post_id": post_id,
            "twitter_post_text": _twitter_monitor_clean_text(post_data.get("text")),
            "twitter_post_author_id": author_id,
            "twitter_post_author_username": author_username,
            "twitter_post_author_name": str(author.get("name") or "").strip(),
            "twitter_post_created_at": str(post_data.get("created_at") or ""),
            "twitter_post_conversation_id": str(post_data.get("conversation_id") or ""),
            "twitter_post_lang": str(post_data.get("lang") or ""),
            "twitter_content_type": content_type,
            "twitter_matching_rule_id": str(matched_rule.get("id") or ""),
            "twitter_matching_rule_tag": str(matched_rule.get("tag") or ""),
            "twitter_rule_preview": rule_value,
            "twitter_post_url": _twitter_monitor_post_url(post_id=post_id, username=author_username),
            "twitter_media_items": _twitter_monitor_extract_media_items(payload, post_data),
            "received_at": received_at,
        }

    def _match_twitter_activity_payload(
        self,
        *,
        twitter_account_id: str,
        twitter_task: Dict[str, Any],
        user_id: str,
        activity_data: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        if not twitter_task.get("enabled"):
            return None
        if str(twitter_task.get("twitter_push_engine") or "").strip().lower() != TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API:
            return None
        task_id = normalize_twitter_monitor_id(twitter_task.get("twitter_monitor_task_id"))
        if not task_id:
            return None
        if normalize_twitter_monitor_id(twitter_task.get("twitter_account_id")) != normalize_twitter_monitor_id(twitter_account_id):
            return None

        event_type = str(activity_data.get("event_type") or "").strip()
        if event_type not in _twitter_monitor_split_values(twitter_task.get("twitter_activity_event_types")):
            return None
        if user_id not in _twitter_monitor_split_values(twitter_task.get("twitter_activity_user_ids")):
            return None
        activity_payload = activity_data.get("payload")
        if not isinstance(activity_payload, dict):
            return None
        keyword_match_text = (
            _twitter_monitor_clean_text(activity_post_text(activity_data, activity_payload))
            if event_type == "post.create"
            else _twitter_monitor_activity_keyword_match_text(event_type, activity_payload)
        )
        post_data = activity_payload if event_type in {"post.create", "post.delete"} else {}
        activity_filter = activity_data.get("filter") if isinstance(activity_data.get("filter"), dict) else {}
        author_id = str(post_data.get("author_id") or activity_filter.get("user_id") or "").strip()
        author = _twitter_monitor_extract_activity_author(activity_data, author_id)
        if event_type in {"spaces.start", "spaces.end"}:
            user = activity_payload.get("user") or {}
            author = user.get("data") or {}
        post_id = str(post_data.get("id") or "").strip()
        author_username = str(author.get("username") or "").strip()
        content_type = _twitter_monitor_content_type(post_data) if post_data else event_type
        received_at = twitter_monitor_utc_now_iso()
        return {
            "twitter_event_id": f"{task_id}_{_twitter_event_utc_now_compact()}",
            "twitter_monitor_task_id": task_id,
            "twitter_account_id": normalize_twitter_monitor_id(twitter_account_id),
            "twitter_push_engine": TWITTER_MONITOR_PUSH_ENGINE_X_ACTIVITY_API,
            "twitter_activity_event_type": event_type,
            "twitter_activity_event_uuid": str(activity_data.get("event_uuid") or ""),
            "twitter_activity_filter": deepcopy(activity_filter),
            "twitter_activity_payload": deepcopy(activity_payload),
            "twitter_broadcast_id": str(activity_payload.get("broadcast_id") or "") if event_type in {"spaces.start", "spaces.end"} else "",
            "twitter_profile_cleared": (
                event_type in TWITTER_MONITOR_ACTIVITY_LOCAL_FILTER_EVENT_TYPES
                and event_type.startswith("profile.update.")
                and "after" in activity_payload and not keyword_match_text
            ),
            "twitter_activity_keyword_match_text": keyword_match_text,
            "twitter_post_id": post_id,
            "twitter_post_text": keyword_match_text,
            "twitter_post_author_id": author_id,
            "twitter_post_author_username": author_username,
            "twitter_post_author_name": str(author.get("name") or "").strip(),
            "twitter_post_created_at": str(post_data.get("created_at") or ""),
            "twitter_post_conversation_id": str(post_data.get("conversation_id") or ""),
            "twitter_post_lang": str(post_data.get("lang") or ""),
            "twitter_content_type": content_type,
            "twitter_matching_rule_id": "",
            "twitter_matching_rule_tag": str(activity_data.get("tag") or ""),
            "twitter_rule_preview": str(twitter_task.get("twitter_activity_rule_preview") or ""),
            "twitter_post_url": _twitter_monitor_post_url(post_id=post_id, username=author_username) if event_type == "post.create" else "",
            "twitter_media_items": _twitter_monitor_activity_media(event_type, activity_data, activity_payload),
            "received_at": received_at,
        }

    async def _download_twitter_monitor_media_items(
        self,
        *,
        twitter_task: Dict[str, Any],
        twitter_event: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        if not bool(twitter_task.get("twitter_enable_media")):
            return []
        media_items = twitter_event.get("twitter_media_items")
        if not isinstance(media_items, list) or not media_items:
            return []
        task_id = normalize_twitter_monitor_id(twitter_task.get("twitter_monitor_task_id"))
        if not task_id:
            return []
        downloaded_items: List[Dict[str, Any]] = []
        downloads = []
        for item in media_items:
            if not isinstance(item, dict):
                continue
            downloads.append((item, False))
            if item.get("media_type") in {"video", "animated_gif"} and item.get("preview_url"):
                downloads.append(({**item, "media_url": item["preview_url"]}, True))
        async with aiohttp.ClientSession() as session:
            for index, (media_item, is_preview) in enumerate(downloads):
                if is_preview and (not downloaded_items or
                                   downloaded_items[-1]["twitter_media_key"] != media_item.get("media_key")):
                    continue
                media_url = str(media_item.get("media_url") or "").strip()
                if not media_url.startswith(("https://pbs.twimg.com/", "https://video.twimg.com/")):
                    continue
                media_path = None
                try:
                    async with session.get(media_url, timeout=20, allow_redirects=False) as response:
                        if response.status != 200:
                            continue
                        content_type = str(response.headers.get("content-type") or "").split(";")[0].strip().lower()
                        if content_type not in TWITTER_MONITOR_MEDIA_MIME_EXTENSIONS:
                            continue
                        extension = TWITTER_MONITOR_MEDIA_MIME_EXTENSIONS[content_type]
                        media_key = str(media_item.get("media_key") or f"media_{index + 1}").strip()
                        safe_key = re.sub(r"[^A-Za-z0-9_-]+", "_", media_key).strip("_") or f"media_{index + 1}"
                        if is_preview:
                            safe_key += "_preview"
                        media_dir = build_twitter_monitor_media_dir(task_id)
                        media_path = media_dir / f"{twitter_event.get('twitter_event_id')}_{safe_key}.{extension}"
                        size = 0
                        with media_path.open("wb") as media_file:
                            async for chunk in response.content.iter_chunked(64 * 1024):
                                if not chunk:
                                    continue
                                size += len(chunk)
                                if size > TWITTER_MONITOR_MEDIA_DOWNLOAD_LIMIT_BYTES:
                                    raise ValueError("twitter_monitor_media_download_too_large")
                                media_file.write(chunk)
                        if not size:
                            media_path.unlink(missing_ok=True)
                            continue
                        if is_preview:
                            downloaded_items[-1]["twitter_preview_path"] = str(media_path)
                            continue
                        downloaded_items.append({
                            "twitter_media_key": media_key,
                            "twitter_media_type": str(media_item.get("media_type") or "").strip(),
                            "twitter_media_url": media_url,
                            "twitter_media_path": str(media_path),
                            "twitter_media_file_name": media_path.name,
                            "twitter_media_file_size": size,
                            "twitter_media_mime_type": content_type,
                        })
                except (Exception, asyncio.CancelledError) as exc:
                    if media_path is not None:
                        media_path.unlink(missing_ok=True)
                    if isinstance(exc, asyncio.CancelledError):
                        delete_unused_attachments(
                            _twitter_monitor_record_media_paths({"twitter_media_items": downloaded_items}),
                            TWITTER_MONITOR_MEDIA_DIR,
                        )
                        raise
                    _twitter_task_log(twitter_task, log_message("social_monitor.media_failed"), monitor_log_field("error_type", type(exc).__name__))
        return downloaded_items

    async def _attach_twitter_media(self, task, event):
        try:
            async with self.twitter_media_downloads:
                items = await self._download_twitter_monitor_media_items(twitter_task=task, twitter_event=event)
            unavailable = not items and event.get("twitter_activity_event_type") in TWITTER_MONITOR_ACTIVITY_IMAGE_EVENTS
            if items or unavailable:
                await asyncio.to_thread(self._save_twitter_media, event["twitter_event_id"], items, unavailable)
        except Exception as exc:
            _twitter_task_log(task, log_message("social_monitor.media_failed"), monitor_log_field("error_type", type(exc).__name__))

    def _save_twitter_media(self, record_id, items, unavailable):
        paths = _twitter_monitor_record_media_paths({"twitter_media_items": items})
        with self.twitter_chat_record_lock:
            saved = False
            try:
                saved = self._chat_archive.attach_media(record_id, items, paths, unavailable)
            finally:
                if not saved:
                    delete_unused_attachments(paths, TWITTER_MONITOR_MEDIA_DIR)

    async def _append_twitter_monitor_chat_record(
        self,
        *,
        twitter_task: Dict[str, Any],
        twitter_event: Dict[str, Any],
        triggered: bool,
        keyword_filter_enabled: bool = False,
        post_filter_mismatch: str = "",
    ) -> None:
        event_type = twitter_event.get("twitter_activity_event_type")
        task_id = normalize_twitter_monitor_id(twitter_task.get("twitter_monitor_task_id"))
        if not task_id:
            return
        text = str(twitter_event.get("twitter_post_text") or "")
        author_id = twitter_event.get("twitter_post_author_id")
        if event_type:
            author_id = author_id or next(iter(twitter_task.get("twitter_activity_user_ids") or []), "")
        username = str(twitter_event.get("twitter_post_author_username") or "")
        rules = twitter_task.get("twitter_visual_rules")
        publishers = rules.get("publishers") if isinstance(rules, dict) else []
        record = {
            "twitter_record_id": str(twitter_event.get("twitter_event_id") or ""),
            "twitter_monitor_task_id": task_id,
            "twitter_task_alias": str(twitter_task.get("twitter_task_alias") or "").strip(),
            "twitter_task_display_label": _twitter_monitor_task_label(twitter_task),
            "twitter_push_engine": str(twitter_event.get("twitter_push_engine") or twitter_task.get("twitter_push_engine") or ""),
            "twitter_activity_event_type": str(twitter_event.get("twitter_activity_event_type") or ""),
            "twitter_activity_event_uuid": str(twitter_event.get("twitter_activity_event_uuid") or ""),
            "twitter_broadcast_id": str(twitter_event.get("twitter_broadcast_id") or ""),
            "twitter_profile_cleared": bool(twitter_event.get("twitter_profile_cleared")),
            "twitter_post_id": str(twitter_event.get("twitter_post_id") or ""),
            "twitter_post_text": text,
            "twitter_triggered": triggered,
            "twitter_activity_keyword_filter_enabled": keyword_filter_enabled,
            "twitter_activity_post_filter_mismatch": post_filter_mismatch,
            "twitter_highlight_ranges": _twitter_monitor_history_ranges(text, twitter_task, twitter_event),
            "twitter_publisher_matched": not event_type and any(
                username.lower() == publisher.lstrip("@").lower()
                for publisher in _twitter_monitor_split_values(publishers)
            ),
            "twitter_post_author_id": str(author_id or ""),
            "twitter_post_author_username": username,
            "twitter_post_author_name": str(twitter_event.get("twitter_post_author_name") or ""),
            "twitter_post_created_at": str(twitter_event.get("twitter_post_created_at") or ""),
            "twitter_post_conversation_id": str(twitter_event.get("twitter_post_conversation_id") or ""),
            "twitter_content_type": str(twitter_event.get("twitter_content_type") or ""),
            "twitter_matching_rule_tag": str(twitter_event.get("twitter_matching_rule_tag") or ""),
            "twitter_rule_preview": str(twitter_event.get("twitter_rule_preview") or ""),
            "twitter_post_url": str(twitter_event.get("twitter_post_url") or ""),
            "twitter_media_items": [],
            "twitter_image_unavailable": (
                event_type in TWITTER_MONITOR_ACTIVITY_IMAGE_EVENTS
                and bool(twitter_task.get("twitter_enable_media"))
                and not twitter_event.get("twitter_media_items")
            ),
            "received_at": str(twitter_event.get("received_at") or twitter_monitor_utc_now_iso()),
            "created_at": twitter_monitor_utc_now_iso(),
        }
        await asyncio.to_thread(self._append_chat_record, record)

    def _append_chat_record(self, record: Dict[str, Any]) -> None:
        with self.twitter_chat_record_lock:
            limit = self._read_twitter_monitor_chat_record_settings_locked()["max_records"]
            result = self._chat_archive.append(record, [], limit)
            self._finish_chat_record_prune(*result)

    def list_twitter_monitor_chat_records(
        self, page: int, page_size: int, locate_id: str = "",
    ) -> Dict[str, Any]:
        task_map = {
            normalize_twitter_monitor_id(task.get("twitter_monitor_task_id")): task
            for task in twitter_monitor_store.list_twitter_monitor_tasks()
        }
        records: List[Dict[str, Any]] = []
        with self.twitter_chat_record_lock:
            page_records, pagination = self._chat_archive.page("", page, page_size, locate_id=locate_id)
            for record in page_records:
                record.pop("twitter_account_id", None)
                task_id = normalize_twitter_monitor_id(record.get("twitter_monitor_task_id"))
                task = task_map.get(task_id)
                task_exists = isinstance(task, dict)
                records.append({
                    **record,
                    "twitter_media_items": [
                        {
                            "twitter_media_file_name": item["twitter_media_file_name"],
                            "twitter_has_preview": bool(item.get("twitter_preview_path"))
                            or item["twitter_media_mime_type"] in TWITTER_MONITOR_AVATAR_MIME_EXTENSIONS,
                        }
                        for item in record["twitter_media_items"]
                    ],
                    "twitter_task_exists": task_exists,
                    "twitter_task_display_label": _twitter_monitor_task_label(task or record),
                })
        return {
            "status": "ok",
            "records": records,
            "pagination": pagination,
            "storage_usage": self._twitter_monitor_chat_record_storage_usage_locked(),
        }

    def get_twitter_monitor_chat_record_settings(self) -> Dict[str, Any]:
        with self.twitter_chat_record_lock:
            return {"status": "ok", "settings": self._read_twitter_monitor_chat_record_settings_locked()}

    def update_twitter_monitor_chat_record_settings(self, payload: Any) -> Dict[str, Any]:
        payload_dict = _twitter_monitor_model_dict(payload)
        with self.twitter_chat_record_lock:
            settings = {
                "max_records": _twitter_monitor_chat_record_max_records(payload_dict.get("max_records")),
                "updated_at": twitter_monitor_utc_now_iso(),
            }
            TWITTER_MONITOR_CHAT_RECORD_SETTINGS_PATH.write_text(
                json.dumps(settings, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            deleted_count = self._prune_twitter_monitor_chat_records_locked(settings["max_records"])
            twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_CHAT, log_message(
                'twitter_monitor_twitter_monitor_service.update_twitter_monitor_chat_record_settings_01',
                f"{settings['max_records']}",
                f"{deleted_count}",
            ))
            return {"status": "ok", "settings": settings, "deleted_count": deleted_count}

    def clear_twitter_monitor_chat_records(self) -> Dict[str, Any]:
        with self.twitter_chat_record_lock:
            deleted_count, paths = self._chat_archive.delete()
            media_delete_result = delete_unused_attachments(paths, TWITTER_MONITOR_MEDIA_DIR)
            twitter_monitor_log(
                TWITTER_MONITOR_LOG_TAG_CHAT,
                _twitter_monitor_log_join([
                    log_message('twitter_monitor_twitter_monitor_service.clear_twitter_monitor_chat_records_01'),
                    log_message(
                        'twitter_monitor_twitter_monitor_service.prune_twitter_monitor_chat_records_locked_02',
                        f"{deleted_count}",
                    ),
                    log_message(
                        'twitter_monitor_twitter_monitor_service.delete_all_twitter_monitor_media_files_locked_02',
                        f"{media_delete_result.get('deleted_media_count')}",
                    ),
                    log_message(
                        'twitter_monitor_twitter_monitor_service.prune_twitter_monitor_chat_records_locked_01',
                        f"{media_delete_result.get('deleted_media_bytes')}",
                    ),
                ]),
            )
            return {"status": "ok", "deleted_count": deleted_count, **media_delete_result}

    def delete_twitter_monitor_chat_record(self, twitter_record_id: str) -> Dict[str, Any]:
        normalized_record_id = str(twitter_record_id or "").strip()
        if not normalized_record_id:
            return {"status": "ok", "deleted_count": 0}
        with self.twitter_chat_record_lock:
            count, paths = self._chat_archive.delete(record_id=normalized_record_id)
            rewrite_result = {"deleted_count": count, **delete_unused_attachments(paths, TWITTER_MONITOR_MEDIA_DIR)}
            twitter_monitor_log(
                TWITTER_MONITOR_LOG_TAG_CHAT,
                _twitter_monitor_log_join([
                    log_message('twitter_monitor_twitter_monitor_service.delete_twitter_monitor_chat_record_02'),
                    log_message(
                        'twitter_monitor_twitter_monitor_service.prune_twitter_monitor_chat_records_locked_02',
                        f"{_twitter_monitor_log_text(normalized_record_id)}",
                    ),
                    log_message(
                        'twitter_monitor_twitter_monitor_service.delete_twitter_monitor_chat_record_01',
                        f"{rewrite_result.get('deleted_count')}",
                    ),
                    log_message(
                        'twitter_monitor_twitter_monitor_service.delete_all_twitter_monitor_media_files_locked_02',
                        f"{rewrite_result.get('deleted_media_count')}",
                    ),
                    log_message(
                        'twitter_monitor_twitter_monitor_service.prune_twitter_monitor_chat_records_locked_01',
                        f"{rewrite_result.get('deleted_media_bytes')}",
                    ),
                ]),
            )
            return {"status": "ok", **rewrite_result}

    def _read_twitter_monitor_chat_record_settings_locked(self) -> Dict[str, Any]:
        if TWITTER_MONITOR_CHAT_RECORD_SETTINGS_PATH.exists():
            settings = json.loads(TWITTER_MONITOR_CHAT_RECORD_SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(settings, dict):
                return {
                    "max_records": _twitter_monitor_chat_record_max_records(settings.get("max_records")),
                    "updated_at": str(settings.get("updated_at") or ""),
                }
        return {
            "max_records": TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS,
            "updated_at": "",
        }

    def _prune_twitter_monitor_chat_records_locked(self, max_records: int) -> int:
        return self._finish_chat_record_prune(*self._chat_archive.prune(max_records))

    def _finish_chat_record_prune(self, overflow_count: int, paths: List[str]) -> int:
        if not overflow_count:
            return 0
        media_delete_result = delete_unused_attachments(paths, TWITTER_MONITOR_MEDIA_DIR)
        twitter_monitor_log(
            TWITTER_MONITOR_LOG_TAG_CHAT,
            _twitter_monitor_log_join([
                log_message('twitter_monitor_twitter_monitor_service.prune_twitter_monitor_chat_records_locked_03'),
                log_message('twitter_monitor_twitter_monitor_service.prune_twitter_monitor_chat_records_locked_02', f"{overflow_count}"),
                log_message(
                    'twitter_monitor_twitter_monitor_service.delete_all_twitter_monitor_media_files_locked_02',
                    f"{media_delete_result.get('deleted_media_count')}",
                ),
                log_message(
                    'twitter_monitor_twitter_monitor_service.prune_twitter_monitor_chat_records_locked_01',
                    f"{media_delete_result.get('deleted_media_bytes')}",
                ),
            ]),
        )
        return overflow_count

    def get_twitter_monitor_record_media(self, record_id: str, index: int, preview: bool):
        with self.twitter_chat_record_lock:
            record = self._chat_archive.find(record_id)
            items = record["twitter_media_items"] if record else []
            if not 0 <= index < len(items):
                raise KeyError(record_id)
            item = items[index]
            path = _twitter_monitor_resolve_media_file(
                item["twitter_preview_path"] if preview and item.get("twitter_preview_path") else item["twitter_media_path"]
            )
            if not path or not path.is_file():
                raise KeyError(record_id)
            mime = item["twitter_media_mime_type"]
            if not preview:
                return path, mime
            if not item.get("twitter_preview_path") and mime not in TWITTER_MONITOR_AVATAR_MIME_EXTENSIONS:
                raise KeyError(record_id)
            source = path.open("rb")
        with source, Image.open(source) as image:
            if image.width * image.height > 32_000_000:
                raise ValueError("twitter_monitor_media_download_too_large")
            image.thumbnail((840, 400))
            buffer = BytesIO()
            image.convert("RGBA").save(buffer, "WEBP", quality=85)
            return buffer.getvalue(), "image/webp"

    def _twitter_monitor_chat_record_storage_usage_locked(self) -> Dict[str, int]:
        record_bytes = self._chat_archive.size()
        media_bytes = _twitter_monitor_file_tree_size(TWITTER_MONITOR_MEDIA_DIR)
        return {
            "record_bytes": record_bytes,
            "media_bytes": media_bytes,
            "total_bytes": record_bytes + media_bytes,
        }


def _twitter_monitor_strip_prefixed_token(raw_value: Any, prefix: str) -> str:
    return str(raw_value or "").strip().lstrip(prefix).strip()


def _twitter_monitor_compact_rule_spaces(rule: Any) -> str:
    return " ".join(str(rule or "").split())


def _twitter_monitor_task_label(task: Dict[str, Any]) -> str:
    return _twitter_monitor_log_text(
        task.get("twitter_task_alias")
        or task.get("twitter_task_display_label")
        or task.get("twitter_monitor_task_id")
        or task.get("twitter_record_id")
    )


def _twitter_monitor_post_url(*, post_id: str, username: str = "") -> str:
    if not post_id:
        return ""
    if username:
        return f"https://x.com/{username}/status/{post_id}"
    return f"https://x.com/i/web/status/{post_id}"


twitter_monitor_service = TwitterMonitorService()

