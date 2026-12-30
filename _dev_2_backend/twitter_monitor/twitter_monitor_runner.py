"""XDK filtered-stream runner for one X account."""

from __future__ import annotations
from main_app.log_text import log_message
from main_app.social_monitor_log_text import monitor_log_entry, monitor_log_field
from main_app.frontend_i18n import frontend_i18n as fi18n


import asyncio
import email.utils
import hashlib
import json
import os
import random
import threading
import time
from datetime import datetime, timezone
from functools import partial
from typing import Any, Awaitable, BinaryIO, Callable, Dict, List, Optional

import requests
from xdk import Client
from xdk.stream.models import UpdateRulesRequest
from xdk.streaming import StreamError, StreamErrorType

from twitter_monitor.twitter_monitor_credit_guard import (
    TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL,
    twitter_monitor_error_indicates_credit_insufficient,
)
from twitter_monitor.twitter_monitor_filtered_rule import TwitterFilteredRuleKey, twitter_filtered_rule_key
from twitter_monitor.twitter_monitor_log import twitter_monitor_log
from twitter_monitor.twitter_monitor_id import normalize_twitter_monitor_id
from twitter_monitor.twitter_monitor_paths import (
    TWITTER_MONITOR_HOME_DIR,
    TWITTER_MONITOR_STREAM_COOLDOWN_PATH,
    ensure_twitter_monitor_dirs,
)


TwitterMonitorEventCallback = Callable[[str, Dict[str, Any]], Awaitable[None]]
TwitterMonitorCreditInsufficientCallback = Callable[[str, Any, bool], Awaitable[None]]
TWITTER_MONITOR_RULE_TAG_PREFIX = "trading_bot_twitter_monitor:"
TWITTER_MONITOR_ACTIVITY_TAG_PREFIX = "trading_bot_twitter_activity_monitor:"
TWITTER_MONITOR_LOG_TAG_STREAM = "TWITTER-STREAM"
TWITTER_MONITOR_LOG_TAG_RULE = "TWITTER-RULE"
TWITTER_MONITOR_LOG_TAG_ACTIVITY = "TWITTER-ACTIVITY"
TWITTER_MONITOR_LOG_TAG_ACTIVITY_SUBSCRIPTION = "TWITTER-ACTIVITY-SUB"
TWITTER_MONITOR_STREAM_INITIAL_BACKOFF = 1.0
TWITTER_MONITOR_STREAM_MAX_BACKOFF = 60.0
TWITTER_MONITOR_STREAM_RATE_LIMIT_INITIAL_BACKOFF = 60.0
TWITTER_MONITOR_STREAM_RATE_LIMIT_MAX_BACKOFF = 900.0
TWITTER_MONITOR_STREAM_BACKOFF_MULTIPLIER = 2.0
TWITTER_MONITOR_STREAM_JITTER_RATIO = 0.25
TWITTER_MONITOR_STREAM_CHUNK_SIZE = 1024
TWITTER_MONITOR_STREAM_TIMEOUT = 90.0
TWITTER_MONITOR_REMOTE_REQUEST_TIMEOUT = 15.0
TWITTER_MONITOR_FILTERED_STREAM_ENDPOINT = "filtered_stream"
TWITTER_MONITOR_ACTIVITY_STREAM_ENDPOINT = "x_activity_api"
TWITTER_MONITOR_CONNECTION_CLEANUP_TIMEOUT = 15.0
TWITTER_MONITOR_CONNECTION_CLEANUP_POLL_INTERVAL = 0.5
TWITTER_MONITOR_STREAM_SINGLETON_LOCK_OCCUPIED_DETAIL = "twitter_monitor_stream_singleton_lock_occupied"
TWITTER_MONITOR_ACTIVE_CONNECTION_CLEANUP_FAILED_DETAIL = "twitter_monitor_active_connection_cleanup_failed"
_twitter_monitor_stream_cooldown_lock = threading.Lock()
_twitter_monitor_stream_cooldowns: Dict[str, float] = {}


def _calculate_twitter_monitor_stream_backoff(retry_count: int) -> float:
    backoff = TWITTER_MONITOR_STREAM_INITIAL_BACKOFF * (
        TWITTER_MONITOR_STREAM_BACKOFF_MULTIPLIER ** max(0, retry_count)
    )
    backoff = min(backoff, TWITTER_MONITOR_STREAM_MAX_BACKOFF)
    return backoff + (backoff * random.uniform(0, TWITTER_MONITOR_STREAM_JITTER_RATIO))


def _calculate_twitter_monitor_rate_limit_backoff(retry_count: int, retry_after: float = 0.0) -> float:
    backoff = TWITTER_MONITOR_STREAM_RATE_LIMIT_INITIAL_BACKOFF * (
        TWITTER_MONITOR_STREAM_BACKOFF_MULTIPLIER ** max(0, retry_count)
    )
    backoff = min(backoff, TWITTER_MONITOR_STREAM_RATE_LIMIT_MAX_BACKOFF)
    backoff = backoff + (backoff * random.uniform(0, TWITTER_MONITOR_STREAM_JITTER_RATIO))
    if retry_after > 0:
        return max(0.0, retry_after) + backoff
    return backoff


def _twitter_monitor_stream_cooldown_key(twitter_account_id: str, stream_kind: str) -> str:
    return f"{normalize_twitter_monitor_id(twitter_account_id)}:{str(stream_kind or '').strip()}"


def _read_twitter_monitor_stream_cooldown_epochs() -> Dict[str, float]:
    try:
        if not TWITTER_MONITOR_STREAM_COOLDOWN_PATH.exists():
            return {}
        payload = json.loads(TWITTER_MONITOR_STREAM_COOLDOWN_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(payload, dict):
        return {}
    result: Dict[str, float] = {}
    for key, value in payload.items():
        try:
            epoch_value = float(value)
        except (TypeError, ValueError):
            continue
        if epoch_value > time.time():
            result[str(key)] = epoch_value
    return result


def _write_twitter_monitor_stream_cooldown_epochs(payload: Dict[str, float]) -> None:
    ensure_twitter_monitor_dirs()
    active_payload = {
        str(key): float(value)
        for key, value in payload.items()
        if float(value or 0.0) > time.time()
    }
    TWITTER_MONITOR_STREAM_COOLDOWN_PATH.write_text(
        json.dumps(active_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _get_twitter_monitor_stream_cooldown_delay(twitter_account_id: str, stream_kind: str) -> float:
    key = _twitter_monitor_stream_cooldown_key(twitter_account_id, stream_kind)
    with _twitter_monitor_stream_cooldown_lock:
        not_before = float(_twitter_monitor_stream_cooldowns.get(key) or 0.0)
        delay = not_before - time.monotonic()
        if delay <= 0:
            _twitter_monitor_stream_cooldowns.pop(key, None)
            persisted_epochs = _read_twitter_monitor_stream_cooldown_epochs()
            persisted_not_before = float(persisted_epochs.get(key) or 0.0)
            persisted_delay = persisted_not_before - time.time()
            if persisted_delay <= 0:
                if key in persisted_epochs:
                    persisted_epochs.pop(key, None)
                    _write_twitter_monitor_stream_cooldown_epochs(persisted_epochs)
                return 0.0
            _twitter_monitor_stream_cooldowns[key] = time.monotonic() + persisted_delay
            return persisted_delay
        return delay


def _record_twitter_monitor_stream_cooldown(twitter_account_id: str, stream_kind: str, delay: float) -> None:
    key = _twitter_monitor_stream_cooldown_key(twitter_account_id, stream_kind)
    with _twitter_monitor_stream_cooldown_lock:
        not_before_epoch = time.time() + max(0.0, delay)
        _twitter_monitor_stream_cooldowns[key] = max(
            float(_twitter_monitor_stream_cooldowns.get(key) or 0.0),
            time.monotonic() + max(0.0, delay),
        )
        persisted_epochs = _read_twitter_monitor_stream_cooldown_epochs()
        persisted_epochs[key] = max(float(persisted_epochs.get(key) or 0.0), not_before_epoch)
        _write_twitter_monitor_stream_cooldown_epochs(persisted_epochs)


def _clear_twitter_monitor_stream_cooldown(twitter_account_id: str, stream_kind: str) -> None:
    key = _twitter_monitor_stream_cooldown_key(twitter_account_id, stream_kind)
    with _twitter_monitor_stream_cooldown_lock:
        _twitter_monitor_stream_cooldowns.pop(key, None)
        persisted_epochs = _read_twitter_monitor_stream_cooldown_epochs()
        if key in persisted_epochs:
            persisted_epochs.pop(key, None)
            _write_twitter_monitor_stream_cooldown_epochs(persisted_epochs)


def _twitter_monitor_stream_singleton_lock_path(bearer_token: str, stream_kind: str):
    token_digest = hashlib.sha256(str(bearer_token or "").encode("utf-8")).hexdigest()[:32]
    safe_stream_kind = "".join(
        char for char in str(stream_kind or "").strip().lower()
        if char.isalnum() or char in {"_", "-"}
    )
    lock_dir = TWITTER_MONITOR_HOME_DIR / "runtime_locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    return lock_dir / f"{safe_stream_kind}-{token_digest}.lock"


def _acquire_twitter_monitor_stream_singleton_lock(bearer_token: str, stream_kind: str) -> BinaryIO:
    ensure_twitter_monitor_dirs()
    lock_handle = _twitter_monitor_stream_singleton_lock_path(bearer_token, stream_kind).open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            lock_handle.seek(0, os.SEEK_END)
            if lock_handle.tell() == 0:
                lock_handle.write(b"0")
                lock_handle.flush()
            lock_handle.seek(0)
            msvcrt.locking(lock_handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        lock_handle.close()
        raise RuntimeError(TWITTER_MONITOR_STREAM_SINGLETON_LOCK_OCCUPIED_DETAIL) from exc
    return lock_handle


def _release_twitter_monitor_stream_singleton_lock(lock_handle: Optional[BinaryIO]) -> None:
    if lock_handle is None or lock_handle.closed:
        return
    try:
        if os.name == "nt":
            import msvcrt

            lock_handle.seek(0)
            msvcrt.locking(lock_handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
    finally:
        lock_handle.close()


def _twitter_monitor_retry_after_seconds(response: requests.Response) -> float:
    retry_after = str(response.headers.get("retry-after") or response.headers.get("Retry-After") or "").strip()
    if retry_after:
        try:
            return max(0.0, float(retry_after))
        except ValueError:
            try:
                retry_dt = email.utils.parsedate_to_datetime(retry_after)
            except (TypeError, ValueError):
                retry_dt = None
            if retry_dt is not None:
                if retry_dt.tzinfo is None:
                    retry_dt = retry_dt.replace(tzinfo=timezone.utc)
                return max(0.0, (retry_dt - datetime.now(timezone.utc)).total_seconds())
    reset_value = str(response.headers.get("x-rate-limit-reset") or "").strip()
    if reset_value:
        try:
            return max(0.0, float(reset_value) - time.time())
        except ValueError:
            return 0.0
    return 0.0


def _twitter_monitor_stream_error_type(exc: Any) -> Optional[StreamErrorType]:
    return getattr(exc, "error_type", None)


def _twitter_monitor_stream_error_is_rate_limited(exc: Any) -> bool:
    return _twitter_monitor_stream_error_type(exc) == StreamErrorType.RATE_LIMITED or getattr(exc, "status_code", None) == 429


def _calculate_twitter_monitor_stream_retry_delay(retry_count: int, exc: Optional[Any] = None) -> float:
    if exc is not None and _twitter_monitor_stream_error_is_rate_limited(exc):
        return _calculate_twitter_monitor_rate_limit_backoff(
            retry_count,
            float(getattr(exc, "retry_after_seconds", 0.0) or 0.0),
        )
    return _calculate_twitter_monitor_stream_backoff(retry_count)


def _twitter_monitor_stream_retry_wait_detail(exc: Optional[Any], delay: float) -> str:
    if exc is None or not _twitter_monitor_stream_error_is_rate_limited(exc):
        return ""
    retry_after = float(getattr(exc, "retry_after_seconds", 0.0) or 0.0)
    extra_delay = max(0.0, delay - retry_after)
    if retry_after > 0:
        return fi18n('ui.backend.text.twitter_monitor_runner_twitter_monitor_stream_retry_wait_detail_001', {'p0': format(retry_after, f'.1f'), 'p1': format(extra_delay, f'.1f')})
    return fi18n('ui.backend.text.twitter_monitor_runner_twitter_monitor_stream_retry_wait_detail_002')


def _twitter_monitor_response_text(response: requests.Response) -> str:
    try:
        return str(response.text or "")
    except Exception:
        return ""


def _build_twitter_monitor_stream_error(
    exc: Exception,
    response: Optional[requests.Response] = None,
) -> StreamError:
    status_code = getattr(response, "status_code", None)
    response_body = _twitter_monitor_response_text(response) if response is not None else ""
    if status_code == 429:
        stream_error = StreamError(
            "Rate limited (429): Too many requests",
            StreamErrorType.RATE_LIMITED,
            exc,
            status_code,
            response_body,
        )
        if response is not None:
            setattr(stream_error, "retry_after_seconds", _twitter_monitor_retry_after_seconds(response))
        return stream_error
    if status_code in (401, 403):
        return StreamError(
            f"Authentication error ({status_code}): Access denied",
            StreamErrorType.AUTHENTICATION_ERROR,
            exc,
            status_code,
            response_body,
        )
    if isinstance(status_code, int) and 400 <= status_code < 500:
        return StreamError(
            f"Client error ({status_code}): Bad request",
            StreamErrorType.CLIENT_ERROR,
            exc,
            status_code,
            response_body,
        )
    if isinstance(status_code, int) and status_code >= 500:
        return StreamError(
            f"Server error ({status_code}): Server unavailable",
            StreamErrorType.SERVER_ERROR,
            exc,
            status_code,
            response_body,
        )
    if isinstance(exc, (requests.exceptions.ConnectionError, ConnectionResetError, BrokenPipeError)):
        return StreamError(f"Connection error: {exc}", StreamErrorType.CONNECTION_ERROR, exc)
    if isinstance(exc, (requests.exceptions.Timeout, requests.exceptions.ReadTimeout)):
        return StreamError(f"Timeout: {exc}", StreamErrorType.TIMEOUT, exc)
    if isinstance(exc, requests.exceptions.ChunkedEncodingError):
        return StreamError("Stream was interrupted", StreamErrorType.STREAM_INTERRUPTED, exc)
    return StreamError(f"Unexpected error: {exc}", StreamErrorType.FATAL_ERROR, exc)


def _iter_twitter_monitor_stream_json(
    *,
    session: requests.Session,
    url: str,
    params: Dict[str, Any],
    headers: Dict[str, str],
    stop_event: threading.Event,
    on_connect: Callable[[], None],
    on_disconnect: Callable[[Optional[Exception]], None],
    set_active_response: Callable[[Optional[requests.Response]], None],
):
    response: Optional[requests.Response] = None
    try:
        response = session.get(
            url,
            params=params,
            headers=headers,
            stream=True,
            timeout=TWITTER_MONITOR_STREAM_TIMEOUT,
        )
        set_active_response(response)
        if stop_event.is_set():
            return
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise _build_twitter_monitor_stream_error(exc, response) from exc
        on_connect()
        for line in response.iter_lines(
            chunk_size=TWITTER_MONITOR_STREAM_CHUNK_SIZE,
            decode_unicode=True,
        ):
            if stop_event.is_set():
                break
            if not line or str(line).strip() in {"", "{}"}:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                yield payload
        if not stop_event.is_set():
            on_disconnect(None)
    except StreamError:
        raise
    except Exception as exc:
        raise _build_twitter_monitor_stream_error(exc) from exc
    finally:
        set_active_response(None)
        if response is not None:
            try:
                response.close()
            except Exception:
                pass


def build_twitter_monitor_rule_tag(twitter_monitor_task_id: Any) -> str:
    task_id = normalize_twitter_monitor_id(twitter_monitor_task_id)
    return f"{TWITTER_MONITOR_RULE_TAG_PREFIX}{task_id}" if task_id else TWITTER_MONITOR_RULE_TAG_PREFIX.rstrip(":")


def parse_twitter_monitor_rule_task_id(tag: Any) -> str:
    tag_text = str(tag or "").strip()
    if not tag_text.startswith(TWITTER_MONITOR_RULE_TAG_PREFIX):
        return ""
    return normalize_twitter_monitor_id(tag_text[len(TWITTER_MONITOR_RULE_TAG_PREFIX):])


def build_twitter_activity_subscription_tag(
    twitter_monitor_task_id: Any,
    event_type: Any,
    subscription_filter: Dict[str, Any],
) -> str:
    task_id = normalize_twitter_monitor_id(twitter_monitor_task_id)
    filter_digest = hashlib.sha1(
        json.dumps(subscription_filter or {}, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    event_digest = hashlib.sha1(str(event_type or "").encode("utf-8")).hexdigest()[:8]
    return f"{TWITTER_MONITOR_ACTIVITY_TAG_PREFIX}{task_id}:{event_digest}:{filter_digest}" if task_id else TWITTER_MONITOR_ACTIVITY_TAG_PREFIX.rstrip(":")


def parse_twitter_activity_subscription_task_id(tag: Any) -> str:
    tag_text = str(tag or "").strip()
    if not tag_text.startswith(TWITTER_MONITOR_ACTIVITY_TAG_PREFIX):
        return ""
    suffix = tag_text[len(TWITTER_MONITOR_ACTIVITY_TAG_PREFIX):]
    return normalize_twitter_monitor_id(suffix.split(":", 1)[0])


def twitter_activity_subscription_key(item: Dict[str, Any]) -> tuple[str, str]:
    return item["event_type"], item["filter"]["user_id"]


def twitter_remote_scope_id(key: tuple) -> str:
    return hashlib.sha256(json.dumps(key, ensure_ascii=False).encode("utf-8")).hexdigest()


def _twitter_model_to_dict(value: Any) -> Dict[str, Any]:
    if value is None:
        return {}
    if hasattr(value, "model_dump"):
        return value.model_dump(exclude_none=True)
    if isinstance(value, dict):
        return dict(value)
    return dict(getattr(value, "__dict__", {}) or {})


def _build_twitter_runner_client(bearer_token: str) -> Client:
    client = Client(bearer_token=bearer_token)
    client.session.request = partial(client.session.request, timeout=TWITTER_MONITOR_REMOTE_REQUEST_TIMEOUT)
    return client


def _check_twitter_remote_change(response: Dict[str, Any], confirmed: bool = True) -> None:
    if response.get("errors") or not confirmed:
        error = RuntimeError("twitter_monitor_remote_change_unconfirmed")
        error.response_body = json.dumps(response, ensure_ascii=False, default=str)
        raise error


def _log_twitter_remote_sync_failure(tag: str, account_id: str, exc: Exception) -> None:
    reason = str(getattr(exc, "response_body", "") or exc)
    twitter_monitor_log(
        tag,
        monitor_log_entry(
            log_message("social_monitor.x_cleanup_failed"),
            monitor_log_field("account", account_id),
            monitor_log_field("reason", reason),
            prefix="FS" if tag == TWITTER_MONITOR_LOG_TAG_RULE else "XAA",
        ),
    )


def _log_twitter_remote_changes(tag: str, account_id: str, action: str, rows: List[str]) -> None:
    if not rows:
        return
    details = rows[:10]
    if len(rows) > len(details):
        details.append(log_message("social_monitor.more", len(rows) - len(details)))
    twitter_monitor_log(
        tag,
        monitor_log_entry(
            log_message(f"social_monitor.{action}"),
            monitor_log_field("account", account_id),
            monitor_log_field("count", len(rows)),
            *details,
            prefix="FS" if tag == TWITTER_MONITOR_LOG_TAG_RULE else "XAA",
        ),
    )


def _twitter_remote_rule_log_row(rule_id: str, expression: Any) -> str:
    scope = twitter_remote_scope_id(twitter_filtered_rule_key(str(expression or "").strip()))
    return " | ".join((
        monitor_log_field("remote_id", rule_id),
        monitor_log_field("remote_scope", scope[:12]),
        monitor_log_field("rule", expression),
    ))


def _twitter_remote_activity_log_row(subscription_id: str, key: tuple[str, str]) -> str:
    return " | ".join((
        monitor_log_field("remote_id", subscription_id),
        monitor_log_field("remote_scope", twitter_remote_scope_id(key)[:12]),
        monitor_log_field("event_type", key[0]),
        monitor_log_field("user_id", key[1]),
    ))


def _list_twitter_monitor_active_filtered_stream_connections(client: Client) -> List[Dict[str, Any]]:
    active_connections: List[Dict[str, Any]] = []
    for page in client.connections.get_connection_history(
        status="active",
        endpoints=[TWITTER_MONITOR_FILTERED_STREAM_ENDPOINT],
    ):
        page_payload = _twitter_model_to_dict(page)
        for item in page_payload.get("data") or []:
            item_payload = _twitter_model_to_dict(item)
            connection_id = str(item_payload.get("id") or item_payload.get("uuid") or "").strip()
            if not connection_id:
                continue
            active_connections.append({
                "id": connection_id,
                "connected_at": str(item_payload.get("connected_at") or "").strip(),
            })
    return active_connections


def _terminate_twitter_monitor_active_filtered_stream_connections(
    client: Client,
    twitter_account_id: str,
) -> Dict[str, Any]:
    active_connections = _list_twitter_monitor_active_filtered_stream_connections(client)
    if not active_connections:
        return {"found_count": 0, "terminated_count": 0}

    connection_ids = [str(item["id"]) for item in active_connections]
    connection_details = ",".join(
        f"{item['id']}@{item.get('connected_at') or '--'}"
        for item in active_connections
    )
    twitter_monitor_log(
        TWITTER_MONITOR_LOG_TAG_STREAM,
        log_message(
            'twitter_monitor_twitter_monitor_runner.terminate_twitter_monitor_active_filtered_stream_connections_02',
            f"{twitter_account_id}",
            f"{len(connection_ids)}",
            f"{connection_details}",
        ),
    )

    client.session.headers["Authorization"] = f"Bearer {client.bearer_token}"
    response = client.session.delete(
        client.base_url + "/2/connections",
        json={"uuids": connection_ids},
        timeout=TWITTER_MONITOR_CONNECTION_CLEANUP_TIMEOUT,
    )
    try:
        response.raise_for_status()
        response_payload = response.json() if response.content else {}
    finally:
        response.close()

    result_payload = response_payload.get("data") if isinstance(response_payload, dict) else {}
    failed_kills = int((result_payload or {}).get("failed_kills") or 0)
    successful_kills = int((result_payload or {}).get("successful_kills") or 0)
    if failed_kills > 0 or successful_kills != len(connection_ids):
        raise RuntimeError(TWITTER_MONITOR_ACTIVE_CONNECTION_CLEANUP_FAILED_DETAIL)

    deadline = time.monotonic() + TWITTER_MONITOR_CONNECTION_CLEANUP_TIMEOUT
    remaining_connections = active_connections
    while remaining_connections and time.monotonic() < deadline:
        time.sleep(TWITTER_MONITOR_CONNECTION_CLEANUP_POLL_INTERVAL)
        remaining_connections = _list_twitter_monitor_active_filtered_stream_connections(client)
    if remaining_connections:
        raise RuntimeError(TWITTER_MONITOR_ACTIVE_CONNECTION_CLEANUP_FAILED_DETAIL)

    _clear_twitter_monitor_stream_cooldown(twitter_account_id, TWITTER_MONITOR_FILTERED_STREAM_ENDPOINT)
    twitter_monitor_log(
        TWITTER_MONITOR_LOG_TAG_STREAM,
        log_message(
            'twitter_monitor_twitter_monitor_runner.terminate_twitter_monitor_active_filtered_stream_connections_01',
            f"{twitter_account_id}",
            f"{successful_kills}",
        ),
    )
    return {
        "found_count": len(connection_ids),
        "terminated_count": successful_kills,
    }


def _format_twitter_stream_error(exc: Any) -> str:
    status_code = getattr(exc, "status_code", None)
    response_body = str(getattr(exc, "response_body", "") or "").strip()
    if status_code == 409:
        detail_parts = [fi18n('ui.backend.text.twitter_monitor_runner_format_twitter_stream_error_001')]
        if response_body:
            detail_parts.append(response_body[:500])
        detail_parts.append(fi18n('ui.backend.text.twitter_monitor_runner_format_twitter_stream_error_002'))
        return " | ".join(detail_parts)
    return str(exc)


class TwitterMonitorAccountRunner:
    def __init__(
        self,
        *,
        twitter_account: Dict[str, Any],
        bearer_token: str,
        rules: List[Dict[str, str]],
        twitter_event_callback: TwitterMonitorEventCallback,
        twitter_credit_insufficient_callback: Optional[TwitterMonitorCreditInsufficientCallback] = None,
    ) -> None:
        self.twitter_account = dict(twitter_account or {})
        self.bearer_token = str(bearer_token or "")
        self.rules = list(rules or [])
        self.twitter_event_callback = twitter_event_callback
        self.twitter_credit_insufficient_callback = twitter_credit_insufficient_callback
        self.twitter_account_id = normalize_twitter_monitor_id(self.twitter_account.get("twitter_account_id"))
        self.twitter_client: Optional[Client] = None
        self.twitter_stream_thread: Optional[threading.Thread] = None
        self.twitter_active_response: Optional[requests.Response] = None
        self.twitter_stop_event = threading.Event()
        self.twitter_event_tasks: set[asyncio.Task] = set()
        self.twitter_delivery_lock = asyncio.Lock()
        self.twitter_loop: Optional[asyncio.AbstractEventLoop] = None
        self.twitter_stream_singleton_lock_handle: Optional[BinaryIO] = None
        self.twitter_stream_singleton_lock_guard = threading.Lock()
        self.twitter_status = "stopped"
        self.twitter_error = ""
        self.twitter_stream_connected = False
        self.twitter_sync_failed = False
        self.twitter_synced_rules: Dict[str, TwitterFilteredRuleKey] = {}
        self.twitter_unremoved_scopes: Optional[set[str]] = None

    def has_twitter_remote_coverage(self, rule_value: str) -> bool:
        return bool(rule_value) and twitter_filtered_rule_key(rule_value) in self.twitter_synced_rules.values()

    def match_twitter_rule(self, rule_id: str) -> Optional[TwitterFilteredRuleKey]:
        return self.twitter_synced_rules.get(rule_id)

    def build_twitter_status_snapshot(self) -> Dict[str, Any]:
        return {
            "twitter_account_id": self.twitter_account_id,
            "push_engine": "filtered_stream",
            "status": self.twitter_status,
            "error": self.twitter_error,
            "connected": (
                self.twitter_status == "running"
                and self.twitter_stream_connected
                and bool(self.twitter_stream_thread and self.twitter_stream_thread.is_alive())
            ),
            "rule_count": len(self.rules),
        }

    def _acquire_twitter_stream_singleton_lock(self) -> None:
        with self.twitter_stream_singleton_lock_guard:
            if self.twitter_stream_singleton_lock_handle is not None:
                return
            self.twitter_stream_singleton_lock_handle = _acquire_twitter_monitor_stream_singleton_lock(
                self.bearer_token,
                TWITTER_MONITOR_FILTERED_STREAM_ENDPOINT,
            )

    def _release_twitter_stream_singleton_lock(self) -> None:
        with self.twitter_stream_singleton_lock_guard:
            lock_handle = self.twitter_stream_singleton_lock_handle
            self.twitter_stream_singleton_lock_handle = None
        _release_twitter_monitor_stream_singleton_lock(lock_handle)

    def _list_remote_rules(self, client: Optional[Client] = None) -> List[Dict[str, Any]]:
        target_client = client or self.twitter_client
        if not target_client:
            return []
        remote_rules: List[Dict[str, Any]] = []
        for page in target_client.stream.get_rules():
            page_payload = _twitter_model_to_dict(page)
            _check_twitter_remote_change(page_payload)
            for rule in page_payload.get("data") or []:
                if isinstance(rule, dict):
                    remote_rules.append(dict(rule))
        return remote_rules

    def _sync_remote_rules(
        self, client: Optional[Client] = None, *, cleanup_scopes: Optional[set[str]] = None
    ) -> None:
        target_client = client or self.twitter_client
        if not target_client:
            return
        desired = {twitter_filtered_rule_key(rule["value"]): rule for rule in self.rules}
        retained = {}
        retained_keys = set()
        self.twitter_unremoved_scopes = None
        removals = {}
        removal_rows = {}
        for rule in self._list_remote_rules(target_client):
            rule_id = str(rule.get("id") or "").strip()
            task_id = parse_twitter_monitor_rule_task_id(rule.get("tag"))
            if not rule_id or not task_id:
                continue
            key = twitter_filtered_rule_key(str(rule.get("value") or "").strip())
            if key in desired and key not in retained_keys:
                retained[rule_id] = key
                retained_keys.add(key)
            elif cleanup_scopes is None or twitter_remote_scope_id(key) in cleanup_scopes:
                removals[rule_id] = twitter_remote_scope_id(key)
                removal_rows[rule_id] = _twitter_remote_rule_log_row(rule_id, rule.get("value"))
        self.twitter_synced_rules = retained
        self.twitter_unremoved_scopes = set(removals.values())
        if removals:
            result = _twitter_model_to_dict(
                target_client.stream.update_rules(UpdateRulesRequest(delete={"ids": list(removals)}))
            )
            summary = (result.get("meta") or {}).get("summary") or {}
            still_present = set()
            if not result.get("errors") and summary.get("deleted") == len(removals):
                self.twitter_unremoved_scopes = set()
            else:
                still_present = {str(rule.get("id") or "") for rule in self._list_remote_rules(target_client)}
                self.twitter_unremoved_scopes = {scope for rule_id, scope in removals.items() if rule_id in still_present}
            _log_twitter_remote_changes(
                TWITTER_MONITOR_LOG_TAG_RULE, self.twitter_account_id, "x_rule_removed",
                [row for rule_id, row in removal_rows.items() if rule_id not in still_present],
            )
            if self.twitter_unremoved_scopes:
                _check_twitter_remote_change(result, False)
        missing = (desired.keys() - retained_keys) if cleanup_scopes is None else set()
        if missing:
            result = _twitter_model_to_dict(
                target_client.stream.update_rules(UpdateRulesRequest(
                    add=[
                        {
                            "value": desired[key]["value"],
                            "tag": build_twitter_monitor_rule_tag(desired[key]["task_id"]),
                        }
                        for key in sorted(missing)
                    ]
                ))
            )
            confirmed_rules = [
                rule for rule in result.get("data") or []
                if rule.get("id") and parse_twitter_monitor_rule_task_id(rule.get("tag"))
            ]
            confirmed = {
                str(rule["id"]): twitter_filtered_rule_key(str(rule.get("value") or "").strip())
                for rule in confirmed_rules
            }
            self.twitter_synced_rules = retained | {
                rule_id: key for rule_id, key in confirmed.items() if key in missing
            }
            _log_twitter_remote_changes(
                TWITTER_MONITOR_LOG_TAG_RULE, self.twitter_account_id, "x_rule_registered",
                [_twitter_remote_rule_log_row(str(rule["id"]), rule.get("value"))
                 for rule in confirmed_rules if confirmed[str(rule["id"])] in missing],
            )
            _check_twitter_remote_change(result, missing <= set(confirmed.values()))
        self.twitter_sync_failed = False

    def _sync_remote_rules_with_temporary_client(self, *, cleanup_scopes: Optional[set[str]] = None) -> None:
        client = _build_twitter_runner_client(self.bearer_token)
        try:
            self._sync_remote_rules(client, cleanup_scopes=cleanup_scopes)
        finally:
            try:
                client.session.close()
            except Exception:
                pass

    async def update_twitter_rules(
        self, rules: List[Dict[str, str]], *, reconcile: bool = False, cleanup_scopes: Optional[set[str]] = None
    ) -> Dict[str, Any]:
        next_rules = list(rules or [])
        is_stream_alive = self.twitter_status == "running" and bool(self.twitter_stream_thread and self.twitter_stream_thread.is_alive())
        remote_rules_unchanged = (
            {twitter_filtered_rule_key(rule["value"]) for rule in self.rules}
            == {twitter_filtered_rule_key(rule["value"]) for rule in next_rules}
        )
        self.rules = next_rules
        if not reconcile and remote_rules_unchanged and (
            (is_stream_alive and all(self.has_twitter_remote_coverage(rule["value"]) for rule in next_rules))
            or (not next_rules and self.twitter_status == "idle")
        ):
            return self.build_twitter_status_snapshot()
        if not self.bearer_token:
            self.twitter_status = "failed"
            self.twitter_error = "twitter_account_bearer_token_required"
            return self.build_twitter_status_snapshot()
        if is_stream_alive or cleanup_scopes is not None or not self.rules:
            try:
                await asyncio.to_thread(self._sync_remote_rules_with_temporary_client, cleanup_scopes=cleanup_scopes)
            except Exception as exc:
                if not self.twitter_sync_failed or self.twitter_error != str(exc):
                    _log_twitter_remote_sync_failure(TWITTER_MONITOR_LOG_TAG_RULE, self.twitter_account_id, exc)
                self.twitter_sync_failed = True
                if twitter_monitor_error_indicates_credit_insufficient(exc):
                    self.twitter_error = TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL
                    await self._notify_twitter_credit_insufficient("filtered_stream_sync", exc, False)
                else:
                    self.twitter_error = str(exc)
            else:
                self.twitter_error = ""
            if not self.rules:
                if self.twitter_client:
                    await self.stop_twitter_runner(cancel_events=False)
                self.twitter_status = "idle"
            return self.build_twitter_status_snapshot()
        if self.twitter_client:
            await self.stop_twitter_runner()
        return await self.start_twitter_runner()

    async def start_twitter_runner(self) -> Dict[str, Any]:
        if self.twitter_status == "running" and self.twitter_stream_thread and self.twitter_stream_thread.is_alive():
            return self.build_twitter_status_snapshot()
        if not self.bearer_token:
            self.twitter_status = "failed"
            self.twitter_error = "twitter_account_bearer_token_required"
            return self.build_twitter_status_snapshot()

        self.twitter_status = "starting"
        self.twitter_error = ""
        self.twitter_stream_connected = False
        self.twitter_synced_rules = {}
        self.twitter_stop_event.clear()
        self.twitter_loop = asyncio.get_running_loop()
        if self.rules:
            try:
                self._acquire_twitter_stream_singleton_lock()
            except RuntimeError:
                self.twitter_status = "failed"
                self.twitter_error = TWITTER_MONITOR_STREAM_SINGLETON_LOCK_OCCUPIED_DETAIL
                twitter_monitor_log(
                    TWITTER_MONITOR_LOG_TAG_STREAM,
                    log_message('twitter_monitor_twitter_monitor_runner.start_twitter_runner_06', f"{self.twitter_account_id}"),
                )
                return self.build_twitter_status_snapshot()
        self.twitter_client = _build_twitter_runner_client(self.bearer_token)
        try:
            if self.rules:
                try:
                    await asyncio.to_thread(
                        _terminate_twitter_monitor_active_filtered_stream_connections,
                        self.twitter_client,
                        self.twitter_account_id,
                    )
                except Exception as exc:
                    twitter_monitor_log(
                        TWITTER_MONITOR_LOG_TAG_STREAM,
                        log_message(
                            'twitter_monitor_twitter_monitor_runner.start_twitter_runner_05',
                            f"{self.twitter_account_id}",
                            f"{type(exc).__name__}",
                        ),
                    )
                    raise RuntimeError(TWITTER_MONITOR_ACTIVE_CONNECTION_CLEANUP_FAILED_DETAIL) from exc
            await asyncio.to_thread(self._sync_remote_rules)
        except Exception as exc:
            self.twitter_sync_failed = True
            _log_twitter_remote_sync_failure(TWITTER_MONITOR_LOG_TAG_RULE, self.twitter_account_id, exc)
            if twitter_monitor_error_indicates_credit_insufficient(exc):
                self.twitter_error = TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL
                await self._notify_twitter_credit_insufficient("filtered_stream_sync", exc, False)
            else:
                self.twitter_error = str(exc)
                if self.twitter_error == TWITTER_MONITOR_ACTIVE_CONNECTION_CLEANUP_FAILED_DETAIL:
                    twitter_monitor_log(
                        TWITTER_MONITOR_LOG_TAG_STREAM,
                        log_message('twitter_monitor_twitter_monitor_runner.start_twitter_runner_04', f"{self.twitter_account_id}"),
                    )
            if (
                not self.twitter_synced_rules
                or self.twitter_error in (TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL, TWITTER_MONITOR_ACTIVE_CONNECTION_CLEANUP_FAILED_DETAIL)
            ):
                self.twitter_status = "failed"
                try:
                    self.twitter_client.session.close()
                except Exception:
                    pass
                self.twitter_client = None
                self._release_twitter_stream_singleton_lock()
                return self.build_twitter_status_snapshot()

        if not self.rules:
            self.twitter_status = "idle"
            self.twitter_error = ""
            twitter_monitor_log(
                TWITTER_MONITOR_LOG_TAG_STREAM,
                log_message('twitter_monitor_twitter_monitor_runner.start_twitter_runner_03', f"{self.twitter_account_id}"),
            )
            try:
                self.twitter_client.session.close()
            except Exception:
                pass
            self.twitter_client = None
            self._release_twitter_stream_singleton_lock()
            return self.build_twitter_status_snapshot()

        self.twitter_stream_thread = threading.Thread(
            target=self._run_twitter_stream_loop,
            name=f"twitter-monitor-{self.twitter_account_id}",
            daemon=True,
        )
        self.twitter_status = "running"
        self.twitter_stream_thread.start()
        return self.build_twitter_status_snapshot()

    async def _notify_twitter_credit_insufficient(self, source: str, exc: Any, reload_runtime: bool) -> None:
        if self.twitter_credit_insufficient_callback:
            await self.twitter_credit_insufficient_callback(source, exc, reload_runtime)

    def _schedule_twitter_credit_insufficient(self, source: str, exc: Any) -> None:
        if not self.twitter_loop or not self.twitter_credit_insufficient_callback:
            return
        self.twitter_stop_event.set()
        asyncio.run_coroutine_threadsafe(
            self.twitter_credit_insufficient_callback(source, exc, True),
            self.twitter_loop,
        )

    def _set_twitter_active_response(self, response: Optional[requests.Response]) -> None:
        self.twitter_active_response = response

    def _handle_twitter_stream_error(self, exc: StreamError) -> None:
        twitter_monitor_log(
            TWITTER_MONITOR_LOG_TAG_STREAM,
            log_message(
                'twitter_monitor_twitter_monitor_runner.handle_twitter_stream_error_01',
                f"{self.twitter_account_id}",
                f"{_format_twitter_stream_error(exc)}",
            ),
        )
        if twitter_monitor_error_indicates_credit_insufficient(exc):
            self.twitter_status = "failed"
            self.twitter_error = TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL
            self._schedule_twitter_credit_insufficient("filtered_stream_stream", exc)

    def _run_twitter_stream_loop(self) -> None:
        if not self.twitter_client or not self.twitter_loop:
            return
        retry_count = 0
        url = self.twitter_client.base_url + "/2/tweets/search/stream"
        if self.twitter_client.bearer_token:
            self.twitter_client.session.headers["Authorization"] = f"Bearer {self.twitter_client.bearer_token}"
        elif self.twitter_client.access_token:
            self.twitter_client.session.headers["Authorization"] = f"Bearer {self.twitter_client.access_token}"
        params = {
            "tweet.fields": ",".join([
                "id",
                "text",
                "author_id",
                "created_at",
                "conversation_id",
                "in_reply_to_user_id",
                "referenced_tweets",
                "entities",
                "attachments",
                "lang",
            ]),
            "expansions": "author_id,attachments.media_keys",
            "user.fields": "id,name,username",
            "media.fields": "media_key,type,url,preview_image_url,variants",
        }
        headers = {"Accept": "application/json"}

        def handle_connect() -> None:
            nonlocal retry_count
            retry_count = 0
            self.twitter_stream_connected = True
            twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_STREAM, log_message(
                'twitter_monitor_twitter_monitor_runner.handle_connect_02',
                f"{self.twitter_account_id}",
            ))

        def handle_disconnect(exc: Optional[Exception]) -> None:
            self.twitter_stream_connected = False
            twitter_monitor_log(
                TWITTER_MONITOR_LOG_TAG_STREAM,
                log_message('twitter_monitor_twitter_monitor_runner.handle_disconnect_02', f"{self.twitter_account_id}", f"{exc or '--'}"),
            )

        try:
            while not self.twitter_stop_event.is_set():
                cooldown_delay = _get_twitter_monitor_stream_cooldown_delay(self.twitter_account_id, "filtered_stream")
                if cooldown_delay > 0:
                    twitter_monitor_log(
                        TWITTER_MONITOR_LOG_TAG_STREAM,
                        log_message(
                            'twitter_monitor_twitter_monitor_runner.run_twitter_stream_loop_03',
                            f"{self.twitter_account_id}",
                            f"{cooldown_delay:.1f}",
                        ),
                    )
                    if self.twitter_stop_event.wait(cooldown_delay):
                        break
                try:
                    for payload_dict in _iter_twitter_monitor_stream_json(
                        session=self.twitter_client.session,
                        url=url,
                        params=params,
                        headers=headers,
                        stop_event=self.twitter_stop_event,
                        on_connect=handle_connect,
                        on_disconnect=handle_disconnect,
                        set_active_response=self._set_twitter_active_response,
                    ):
                        if self.twitter_stop_event.is_set():
                            break
                        asyncio.run_coroutine_threadsafe(
                            _deliver_twitter_stream_event(
                                self.twitter_event_callback,
                                self.twitter_account_id,
                                payload_dict,
                                self.twitter_stop_event,
                                self.twitter_event_tasks,
                            ),
                            self.twitter_loop,
                        )
                except StreamError as exc:
                    if self.twitter_stop_event.is_set():
                        break
                    self._handle_twitter_stream_error(exc)
                    handle_disconnect(getattr(exc, "original_exception", None) or exc)
                    if self.twitter_stop_event.is_set():
                        break
                    if not getattr(exc, "is_retryable", False):
                        self.twitter_status = "failed"
                        self.twitter_error = _format_twitter_stream_error(exc)
                        break
                    delay = _calculate_twitter_monitor_stream_retry_delay(retry_count, exc)
                    if _twitter_monitor_stream_error_is_rate_limited(exc):
                        _record_twitter_monitor_stream_cooldown(self.twitter_account_id, "filtered_stream", delay)
                    retry_count += 1
                    twitter_monitor_log(
                        TWITTER_MONITOR_LOG_TAG_STREAM,
                        log_message(
                            'twitter_monitor_twitter_monitor_runner.run_twitter_stream_loop_02',
                            f"{self.twitter_account_id}",
                            f"{retry_count}",
                            f"{delay:.1f}",
                            f"{_twitter_monitor_stream_retry_wait_detail(exc, delay)}",
                        ),
                    )
                    if self.twitter_stop_event.wait(delay):
                        break
                    continue
                except Exception as exc:
                    if self.twitter_stop_event.is_set():
                        break
                    self.twitter_status = "failed"
                    self.twitter_error = str(exc)
                    break
                if self.twitter_stop_event.is_set():
                    break
                delay = _calculate_twitter_monitor_stream_retry_delay(retry_count)
                retry_count += 1
                twitter_monitor_log(
                    TWITTER_MONITOR_LOG_TAG_STREAM,
                    log_message(
                        'twitter_monitor_twitter_monitor_runner.run_twitter_stream_loop_01',
                        f"{self.twitter_account_id}",
                        f"{retry_count}",
                        f"{delay:.1f}",
                    ),
                )
                if self.twitter_stop_event.wait(delay):
                    break
        except StreamError as exc:
            if not self.twitter_stop_event.is_set():
                self.twitter_status = "failed"
                if twitter_monitor_error_indicates_credit_insufficient(exc):
                    self.twitter_error = TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL
                    self._schedule_twitter_credit_insufficient("filtered_stream_stream", exc)
                else:
                    self.twitter_error = _format_twitter_stream_error(exc)
        except Exception as exc:
            if not self.twitter_stop_event.is_set():
                self.twitter_status = "failed"
                self.twitter_error = str(exc)
        finally:
            self.twitter_stream_connected = False
            self._release_twitter_stream_singleton_lock()
            if self.twitter_status == "running":
                self.twitter_status = "stopped"

    async def stop_twitter_runner(
        self, *, keep_event_task: Optional[asyncio.Task] = None, cancel_events: bool = True
    ) -> Dict[str, Any]:
        had_connection = self.twitter_stream_thread is not None
        self.twitter_status = "stopping"
        self.twitter_stream_connected = False
        self.twitter_stop_event.set()
        if cancel_events:
            await _cancel_twitter_event_tasks(self.twitter_event_tasks, keep_event_task)
        await _wait_for_twitter_stream_shutdown(self.twitter_stream_thread, self.twitter_active_response)
        if self.twitter_client:
            try:
                self.twitter_client.session.close()
            except Exception as exc:
                self.twitter_error = str(exc)
        self._release_twitter_stream_singleton_lock()
        self.twitter_stream_thread = None
        self.twitter_client = None
        if self.twitter_status != "failed":
            self.twitter_status = "stopped"
        if had_connection:
            twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_STREAM, monitor_log_entry(
                log_message("social_monitor.connection_stopped"), monitor_log_field("account", self.twitter_account_id), prefix="FS",
            ))
        return self.build_twitter_status_snapshot()


class TwitterActivityAccountRunner:
    def __init__(
        self,
        *,
        twitter_account: Dict[str, Any],
        bearer_token: str,
        subscriptions: List[Dict[str, Any]],
        twitter_event_callback: TwitterMonitorEventCallback,
        twitter_credit_insufficient_callback: Optional[TwitterMonitorCreditInsufficientCallback] = None,
    ) -> None:
        self.twitter_account = dict(twitter_account or {})
        self.bearer_token = str(bearer_token or "")
        self.subscriptions = list(subscriptions or [])
        self.twitter_event_callback = twitter_event_callback
        self.twitter_credit_insufficient_callback = twitter_credit_insufficient_callback
        self.twitter_account_id = normalize_twitter_monitor_id(self.twitter_account.get("twitter_account_id"))
        self.twitter_client: Optional[Client] = None
        self.twitter_activity_thread: Optional[threading.Thread] = None
        self.twitter_active_response: Optional[requests.Response] = None
        self.twitter_stop_event = threading.Event()
        self.twitter_event_tasks: set[asyncio.Task] = set()
        self.twitter_delivery_lock = asyncio.Lock()
        self.twitter_loop: Optional[asyncio.AbstractEventLoop] = None
        self.twitter_stream_singleton_lock_handle: Optional[BinaryIO] = None
        self.twitter_stream_singleton_lock_guard = threading.Lock()
        self.twitter_status = "stopped"
        self.twitter_error = ""
        self.twitter_activity_connected = False
        self.twitter_sync_failed = False
        self.twitter_synced_subscriptions: Dict[str, tuple[str, str]] = {}
        self.twitter_unremoved_scopes: Optional[set[str]] = None

    def has_twitter_remote_coverage(self, keys: set[tuple[str, str]]) -> bool:
        return bool(keys) and keys <= set(self.twitter_synced_subscriptions.values())

    def match_twitter_subscription(self, tag: str) -> Optional[tuple[str, str]]:
        return self.twitter_synced_subscriptions.get(tag)

    def build_twitter_status_snapshot(self) -> Dict[str, Any]:
        return {
            "twitter_account_id": self.twitter_account_id,
            "push_engine": "x_activity_api",
            "status": self.twitter_status,
            "error": self.twitter_error,
            "connected": (
                self.twitter_status == "running"
                and self.twitter_activity_connected
                and bool(self.twitter_activity_thread and self.twitter_activity_thread.is_alive())
            ),
            "subscription_count": len(self.subscriptions),
        }

    def _acquire_twitter_stream_singleton_lock(self) -> None:
        with self.twitter_stream_singleton_lock_guard:
            if self.twitter_stream_singleton_lock_handle is not None:
                return
            self.twitter_stream_singleton_lock_handle = _acquire_twitter_monitor_stream_singleton_lock(
                self.bearer_token,
                TWITTER_MONITOR_ACTIVITY_STREAM_ENDPOINT,
            )

    def _release_twitter_stream_singleton_lock(self) -> None:
        with self.twitter_stream_singleton_lock_guard:
            lock_handle = self.twitter_stream_singleton_lock_handle
            self.twitter_stream_singleton_lock_handle = None
        _release_twitter_monitor_stream_singleton_lock(lock_handle)

    def _list_remote_subscriptions(self, client: Optional[Client] = None) -> List[Dict[str, Any]]:
        target_client = client or self.twitter_client
        if not target_client:
            return []
        remote_subscriptions: List[Dict[str, Any]] = []
        for page in target_client.activity.get_subscriptions():
            page_payload = _twitter_model_to_dict(page)
            _check_twitter_remote_change(page_payload)
            for item in page_payload.get("data") or []:
                if not isinstance(item, dict):
                    continue
                subscription = item.get("subscription") if isinstance(item.get("subscription"), dict) else item
                remote_subscriptions.append(dict(subscription))
        return remote_subscriptions

    def _sync_remote_subscriptions(
        self, client: Optional[Client] = None, *, cleanup_scopes: Optional[set[str]] = None
    ) -> None:
        target_client = client or self.twitter_client
        if not target_client:
            return
        desired = {twitter_activity_subscription_key(item): item for item in self.subscriptions}
        retained = {}
        retained_keys = set()
        self.twitter_unremoved_scopes = None
        removals = {}
        for subscription in self._list_remote_subscriptions(target_client):
            subscription_id = str(subscription.get("subscription_id") or subscription.get("id") or "").strip()
            tag = str(subscription.get("tag") or "").strip()
            if not subscription_id or not parse_twitter_activity_subscription_task_id(tag):
                continue
            remote_filter = subscription.get("filter") or {}
            key = (str(subscription.get("event_type") or ""), str(remote_filter.get("user_id") or ""))
            if (
                key in desired and key not in retained_keys
                and not subscription.get("webhook_id")
                and all(not value for name, value in remote_filter.items() if name != "user_id")
            ):
                retained[tag] = key
                retained_keys.add(key)
            elif cleanup_scopes is None or twitter_remote_scope_id(key) in cleanup_scopes:
                removals[subscription_id] = key
        self.twitter_synced_subscriptions = retained
        remaining = dict(removals)
        self.twitter_unremoved_scopes = {twitter_remote_scope_id(key) for key in remaining.values()}
        failure = None
        for subscription_id in removals:
            try:
                result = _twitter_model_to_dict(target_client.activity.delete_subscription(subscription_id))
                _check_twitter_remote_change(result, (result.get("data") or {}).get("deleted") is True)
            except Exception as exc:
                failure = failure or exc
                if getattr(getattr(exc, "response", None), "status_code", None) == 429:
                    break
            else:
                remaining.pop(subscription_id)
                self.twitter_unremoved_scopes = {twitter_remote_scope_id(key) for key in remaining.values()}
        if failure:
            try:
                present = {
                    str(item.get("subscription_id") or item.get("id") or "")
                    for item in self._list_remote_subscriptions(target_client)
                }
                remaining = {remote_id: key for remote_id, key in remaining.items() if remote_id in present}
                self.twitter_unremoved_scopes = {twitter_remote_scope_id(key) for key in remaining.values()}
            finally:
                _log_twitter_remote_changes(
                    TWITTER_MONITOR_LOG_TAG_ACTIVITY_SUBSCRIPTION, self.twitter_account_id, "x_subscription_removed",
                    [_twitter_remote_activity_log_row(remote_id, key)
                     for remote_id, key in removals.items() if remote_id not in remaining],
                )
            if self.twitter_unremoved_scopes:
                raise failure
        elif removals:
            _log_twitter_remote_changes(
                TWITTER_MONITOR_LOG_TAG_ACTIVITY_SUBSCRIPTION, self.twitter_account_id, "x_subscription_removed",
                [_twitter_remote_activity_log_row(remote_id, key) for remote_id, key in removals.items()],
            )
        missing = sorted(desired.keys() - retained_keys) if cleanup_scopes is None else []
        registered_rows = []
        try:
            for key in missing:
                subscription = desired[key]
                tag = build_twitter_activity_subscription_tag(
                    subscription["task_id"], subscription["event_type"], subscription["filter"]
                )
                result = _twitter_model_to_dict(
                    target_client.activity.create_subscription({
                        "event_type": subscription["event_type"],
                        "filter": subscription["filter"],
                        "tag": tag,
                    })
                )
                created = (result.get("data") or {}).get("subscription") or {}
                _check_twitter_remote_change(result, bool(created.get("subscription_id")) and created.get("tag") == tag)
                self.twitter_synced_subscriptions = {**self.twitter_synced_subscriptions, tag: key}
                registered_rows.append(_twitter_remote_activity_log_row(created["subscription_id"], key))
        finally:
            _log_twitter_remote_changes(
                TWITTER_MONITOR_LOG_TAG_ACTIVITY_SUBSCRIPTION, self.twitter_account_id, "x_subscription_registered", registered_rows,
            )
        self.twitter_sync_failed = False

    def _sync_remote_subscriptions_with_temporary_client(self, *, cleanup_scopes: Optional[set[str]] = None) -> None:
        client = _build_twitter_runner_client(self.bearer_token)
        try:
            self._sync_remote_subscriptions(client, cleanup_scopes=cleanup_scopes)
        finally:
            try:
                client.session.close()
            except Exception:
                pass

    async def update_twitter_subscriptions(
        self, subscriptions: List[Dict[str, Any]], *, reconcile: bool = False, cleanup_scopes: Optional[set[str]] = None
    ) -> Dict[str, Any]:
        next_subscriptions = list(subscriptions or [])
        is_activity_alive = self.twitter_status == "running" and bool(self.twitter_activity_thread and self.twitter_activity_thread.is_alive())
        remote_subscriptions_unchanged = (
            {twitter_activity_subscription_key(item) for item in self.subscriptions}
            == {twitter_activity_subscription_key(item) for item in next_subscriptions}
        )
        self.subscriptions = next_subscriptions
        if not reconcile and remote_subscriptions_unchanged and (
            (is_activity_alive and self.has_twitter_remote_coverage(
                {twitter_activity_subscription_key(item) for item in next_subscriptions}
            ))
            or (not next_subscriptions and self.twitter_status == "idle")
        ):
            return self.build_twitter_status_snapshot()
        if not self.bearer_token:
            self.twitter_status = "failed"
            self.twitter_error = "twitter_account_bearer_token_required"
            return self.build_twitter_status_snapshot()
        if is_activity_alive or cleanup_scopes is not None or not self.subscriptions:
            try:
                await asyncio.to_thread(self._sync_remote_subscriptions_with_temporary_client, cleanup_scopes=cleanup_scopes)
            except Exception as exc:
                if not self.twitter_sync_failed or self.twitter_error != str(exc):
                    _log_twitter_remote_sync_failure(TWITTER_MONITOR_LOG_TAG_ACTIVITY_SUBSCRIPTION, self.twitter_account_id, exc)
                self.twitter_sync_failed = True
                if twitter_monitor_error_indicates_credit_insufficient(exc):
                    self.twitter_error = TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL
                    await self._notify_twitter_credit_insufficient("x_activity_sync", exc, False)
                else:
                    self.twitter_error = str(exc)
            else:
                self.twitter_error = ""
            if not self.subscriptions:
                if self.twitter_client:
                    await self.stop_twitter_runner(cancel_events=False)
                self.twitter_status = "idle"
            return self.build_twitter_status_snapshot()
        if self.twitter_client:
            await self.stop_twitter_runner()
        return await self.start_twitter_runner()

    async def start_twitter_runner(self) -> Dict[str, Any]:
        if self.twitter_status == "running" and self.twitter_activity_thread and self.twitter_activity_thread.is_alive():
            return self.build_twitter_status_snapshot()
        if not self.bearer_token:
            self.twitter_status = "failed"
            self.twitter_error = "twitter_account_bearer_token_required"
            return self.build_twitter_status_snapshot()

        self.twitter_status = "starting"
        self.twitter_error = ""
        self.twitter_activity_connected = False
        self.twitter_synced_subscriptions = {}
        self.twitter_stop_event.clear()
        self.twitter_loop = asyncio.get_running_loop()
        if self.subscriptions:
            try:
                self._acquire_twitter_stream_singleton_lock()
            except RuntimeError:
                self.twitter_status = "failed"
                self.twitter_error = TWITTER_MONITOR_STREAM_SINGLETON_LOCK_OCCUPIED_DETAIL
                twitter_monitor_log(
                    TWITTER_MONITOR_LOG_TAG_ACTIVITY,
                    log_message('twitter_monitor_twitter_monitor_runner.start_twitter_runner_02', f"{self.twitter_account_id}"),
                )
                return self.build_twitter_status_snapshot()
        self.twitter_client = _build_twitter_runner_client(self.bearer_token)
        try:
            await asyncio.to_thread(self._sync_remote_subscriptions)
        except Exception as exc:
            self.twitter_sync_failed = True
            _log_twitter_remote_sync_failure(TWITTER_MONITOR_LOG_TAG_ACTIVITY_SUBSCRIPTION, self.twitter_account_id, exc)
            if twitter_monitor_error_indicates_credit_insufficient(exc):
                self.twitter_error = TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL
                await self._notify_twitter_credit_insufficient("x_activity_sync", exc, False)
            else:
                self.twitter_error = str(exc)
            if not self.twitter_synced_subscriptions or self.twitter_error == TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL:
                self.twitter_status = "failed"
                try:
                    self.twitter_client.session.close()
                except Exception:
                    pass
                self.twitter_client = None
                self._release_twitter_stream_singleton_lock()
                return self.build_twitter_status_snapshot()

        if not self.subscriptions:
            self.twitter_status = "idle"
            self.twitter_error = ""
            twitter_monitor_log(
                TWITTER_MONITOR_LOG_TAG_ACTIVITY,
                log_message('twitter_monitor_twitter_monitor_runner.start_twitter_runner_01', f"{self.twitter_account_id}"),
            )
            try:
                self.twitter_client.session.close()
            except Exception:
                pass
            self.twitter_client = None
            self._release_twitter_stream_singleton_lock()
            return self.build_twitter_status_snapshot()

        self.twitter_activity_thread = threading.Thread(
            target=self._run_twitter_activity_loop,
            name=f"twitter-activity-monitor-{self.twitter_account_id}",
            daemon=True,
        )
        self.twitter_status = "running"
        self.twitter_activity_thread.start()
        return self.build_twitter_status_snapshot()

    async def _notify_twitter_credit_insufficient(self, source: str, exc: Any, reload_runtime: bool) -> None:
        if self.twitter_credit_insufficient_callback:
            await self.twitter_credit_insufficient_callback(source, exc, reload_runtime)

    def _schedule_twitter_credit_insufficient(self, source: str, exc: Any) -> None:
        if not self.twitter_loop or not self.twitter_credit_insufficient_callback:
            return
        self.twitter_stop_event.set()
        asyncio.run_coroutine_threadsafe(
            self.twitter_credit_insufficient_callback(source, exc, True),
            self.twitter_loop,
        )

    def _set_twitter_active_response(self, response: Optional[requests.Response]) -> None:
        self.twitter_active_response = response

    def _handle_twitter_activity_error(self, exc: StreamError) -> None:
        twitter_monitor_log(
            TWITTER_MONITOR_LOG_TAG_ACTIVITY,
            log_message(
                'twitter_monitor_twitter_monitor_runner.handle_twitter_activity_error_01',
                f"{self.twitter_account_id}",
                f"{_format_twitter_stream_error(exc)}",
            ),
        )
        if twitter_monitor_error_indicates_credit_insufficient(exc):
            self.twitter_status = "failed"
            self.twitter_error = TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL
            self._schedule_twitter_credit_insufficient("x_activity_stream", exc)

    def _run_twitter_activity_loop(self) -> None:
        if not self.twitter_client or not self.twitter_loop:
            return
        retry_count = 0
        url = self.twitter_client.base_url + "/2/activity/stream"
        if self.twitter_client.bearer_token:
            self.twitter_client.session.headers["Authorization"] = f"Bearer {self.twitter_client.bearer_token}"
        elif self.twitter_client.access_token:
            self.twitter_client.session.headers["Authorization"] = f"Bearer {self.twitter_client.access_token}"
        params: Dict[str, Any] = {}
        headers = {"Accept": "application/json"}

        def handle_connect() -> None:
            nonlocal retry_count
            retry_count = 0
            self.twitter_activity_connected = True
            twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_ACTIVITY, log_message(
                'twitter_monitor_twitter_monitor_runner.handle_connect_01',
                f"{self.twitter_account_id}",
            ))

        def handle_disconnect(exc: Optional[Exception]) -> None:
            self.twitter_activity_connected = False
            twitter_monitor_log(
                TWITTER_MONITOR_LOG_TAG_ACTIVITY,
                log_message('twitter_monitor_twitter_monitor_runner.handle_disconnect_01', f"{self.twitter_account_id}", f"{exc or '--'}"),
            )

        try:
            while not self.twitter_stop_event.is_set():
                cooldown_delay = _get_twitter_monitor_stream_cooldown_delay(self.twitter_account_id, "x_activity_api")
                if cooldown_delay > 0:
                    twitter_monitor_log(
                        TWITTER_MONITOR_LOG_TAG_ACTIVITY,
                        log_message(
                            'twitter_monitor_twitter_monitor_runner.run_twitter_activity_loop_03',
                            f"{self.twitter_account_id}",
                            f"{cooldown_delay:.1f}",
                        ),
                    )
                    if self.twitter_stop_event.wait(cooldown_delay):
                        break
                try:
                    for payload_dict in _iter_twitter_monitor_stream_json(
                        session=self.twitter_client.session,
                        url=url,
                        params=params,
                        headers=headers,
                        stop_event=self.twitter_stop_event,
                        on_connect=handle_connect,
                        on_disconnect=handle_disconnect,
                        set_active_response=self._set_twitter_active_response,
                    ):
                        if self.twitter_stop_event.is_set():
                            break
                        asyncio.run_coroutine_threadsafe(
                            _deliver_twitter_stream_event(
                                self.twitter_event_callback,
                                self.twitter_account_id,
                                payload_dict,
                                self.twitter_stop_event,
                                self.twitter_event_tasks,
                            ),
                            self.twitter_loop,
                        )
                except StreamError as exc:
                    if self.twitter_stop_event.is_set():
                        break
                    self._handle_twitter_activity_error(exc)
                    handle_disconnect(getattr(exc, "original_exception", None) or exc)
                    if self.twitter_stop_event.is_set():
                        break
                    if not getattr(exc, "is_retryable", False):
                        self.twitter_status = "failed"
                        self.twitter_error = _format_twitter_stream_error(exc)
                        break
                    delay = _calculate_twitter_monitor_stream_retry_delay(retry_count, exc)
                    if _twitter_monitor_stream_error_is_rate_limited(exc):
                        _record_twitter_monitor_stream_cooldown(self.twitter_account_id, "x_activity_api", delay)
                    retry_count += 1
                    twitter_monitor_log(
                        TWITTER_MONITOR_LOG_TAG_ACTIVITY,
                        log_message(
                            'twitter_monitor_twitter_monitor_runner.run_twitter_activity_loop_02',
                            f"{self.twitter_account_id}",
                            f"{retry_count}",
                            f"{delay:.1f}",
                            f"{_twitter_monitor_stream_retry_wait_detail(exc, delay)}",
                        ),
                    )
                    if self.twitter_stop_event.wait(delay):
                        break
                    continue
                except Exception as exc:
                    if self.twitter_stop_event.is_set():
                        break
                    self.twitter_status = "failed"
                    self.twitter_error = str(exc)
                    break
                if self.twitter_stop_event.is_set():
                    break
                delay = _calculate_twitter_monitor_stream_retry_delay(retry_count)
                retry_count += 1
                twitter_monitor_log(
                    TWITTER_MONITOR_LOG_TAG_ACTIVITY,
                    log_message(
                        'twitter_monitor_twitter_monitor_runner.run_twitter_activity_loop_01',
                        f"{self.twitter_account_id}",
                        f"{retry_count}",
                        f"{delay:.1f}",
                    ),
                )
                if self.twitter_stop_event.wait(delay):
                    break
        except StreamError as exc:
            if not self.twitter_stop_event.is_set():
                self.twitter_status = "failed"
                if twitter_monitor_error_indicates_credit_insufficient(exc):
                    self.twitter_error = TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL
                    self._schedule_twitter_credit_insufficient("x_activity_stream", exc)
                else:
                    self.twitter_error = _format_twitter_stream_error(exc)
        except Exception as exc:
            if not self.twitter_stop_event.is_set():
                self.twitter_status = "failed"
                self.twitter_error = str(exc)
        finally:
            self.twitter_activity_connected = False
            self._release_twitter_stream_singleton_lock()
            if self.twitter_status == "running":
                self.twitter_status = "stopped"

    async def stop_twitter_runner(
        self, *, keep_event_task: Optional[asyncio.Task] = None, cancel_events: bool = True
    ) -> Dict[str, Any]:
        had_connection = self.twitter_activity_thread is not None
        self.twitter_status = "stopping"
        self.twitter_activity_connected = False
        self.twitter_stop_event.set()
        if cancel_events:
            await _cancel_twitter_event_tasks(self.twitter_event_tasks, keep_event_task)
        await _wait_for_twitter_stream_shutdown(self.twitter_activity_thread, self.twitter_active_response)
        if self.twitter_client:
            try:
                self.twitter_client.session.close()
            except Exception as exc:
                self.twitter_error = str(exc)
        self._release_twitter_stream_singleton_lock()
        self.twitter_activity_thread = None
        self.twitter_client = None
        if self.twitter_status != "failed":
            self.twitter_status = "stopped"
        if had_connection:
            twitter_monitor_log(TWITTER_MONITOR_LOG_TAG_ACTIVITY, monitor_log_entry(
                log_message("social_monitor.connection_stopped"), monitor_log_field("account", self.twitter_account_id), prefix="XAA",
            ))
        return self.build_twitter_status_snapshot()


async def _deliver_twitter_stream_event(
    callback: TwitterMonitorEventCallback,
    account_id: str,
    payload: Dict[str, Any],
    stop_event: threading.Event,
    event_tasks: set[asyncio.Task],
) -> None:
    if stop_event.is_set():
        return
    task = asyncio.current_task()
    event_tasks.add(task)
    try:
        await callback(account_id, payload)
    finally:
        event_tasks.discard(task)


async def _cancel_twitter_event_tasks(
    event_tasks: set[asyncio.Task],
    keep_event_task: Optional[asyncio.Task],
) -> None:
    pending = event_tasks - {asyncio.current_task(), keep_event_task}
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)


async def _wait_for_twitter_stream_shutdown(
    thread: Optional[threading.Thread],
    response: Optional[requests.Response],
) -> None:
    if response is not None:
        try:
            # Wake the stream reader so it can close its own response.
            response.raw.shutdown()
        except (OSError, RuntimeError, ValueError):
            # The response can release its socket as the reader exits.
            pass
    if thread is not None and thread.is_alive():
        await asyncio.to_thread(thread.join)


