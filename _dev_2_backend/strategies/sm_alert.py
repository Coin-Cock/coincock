"""Social-media Alert runtime.

Task storage remains strategy_name=alert; this module is only the runtime branch
for alertMode=SOCIAL_MEDIA.
"""

from __future__ import annotations

from main_app.log_text import log_message
import asyncio
from strategies.alert_modules.web_push import record_alert_notification_event
from strategies.alert_modules.trigger_count import alert_terminal_status, alert_trigger_limit, alert_trigger_limit_reached
import time
from typing import Any, Dict, Optional

from main_app.frontend_i18n import frontend_i18n as fi18n
from strategies.alert_modules.lifetime import set_alert_expiry_deadline, alert_time_limit_delay
from strategies.alert_modules.runtime_helpers import (
    alert_log,
    alert_normalize_query_delay_ms,
    alert_parse_bool,
    alert_wait_cancelable,
)
from telegram_monitor.telegram_monitor_id import normalize_telegram_monitor_id
from telegram_monitor.telegram_monitor_store import telegram_monitor_store
from twitter_monitor.twitter_monitor_id import normalize_twitter_monitor_id
from twitter_monitor.twitter_monitor_store import twitter_monitor_store
from discord_monitor.discord_monitor_id import normalize_discord_monitor_id
from discord_monitor.discord_monitor_store import discord_monitor_store


SUPPORTED_SOCIAL_MEDIA_PLATFORMS = {"TELEGRAM", "TWITTER", "DISCORD"}


def _normalize_upper_text(value: Any) -> str:
    return str(value or "").strip().upper()


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _parse_non_negative_float(value: Any, fallback: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return fallback
    return parsed if parsed >= 0 else fallback


def _telegram_trigger_count(task: Optional[Dict[str, Any]]) -> int:
    return _monitor_trigger_count(task, "telegram_trigger_count")


def _twitter_trigger_count(task: Optional[Dict[str, Any]]) -> int:
    return _monitor_trigger_count(task, "twitter_trigger_count")


def _discord_trigger_count(task: Optional[Dict[str, Any]]) -> int:
    return _monitor_trigger_count(task, "discord_trigger_count")


def _monitor_trigger_count(task: Optional[Dict[str, Any]], key: str) -> int:
    if not isinstance(task, dict):
        return 0
    try:
        value = int(float(task.get(key) or 0))
    except (TypeError, ValueError):
        value = 0
    return max(0, value)


async def _reload_telegram_task(task_id: str) -> Optional[Dict[str, Any]]:
    def _load() -> Optional[Dict[str, Any]]:
        telegram_monitor_store.reload_telegram_payload()
        return telegram_monitor_store.get_telegram_monitor_task(task_id)

    return await asyncio.to_thread(_load)


async def _reload_twitter_task(task_id: str) -> Optional[Dict[str, Any]]:
    def _load() -> Optional[Dict[str, Any]]:
        twitter_monitor_store.reload_twitter_payload()
        return twitter_monitor_store.get_twitter_monitor_task(task_id)

    return await asyncio.to_thread(_load)


async def _reload_discord_task(task_id: str) -> Optional[Dict[str, Any]]:
    def _load() -> Optional[Dict[str, Any]]:
        discord_monitor_store.reload_discord_payload()
        return discord_monitor_store.get_discord_monitor_task(task_id)

    return await asyncio.to_thread(_load)


def _write_stats(
    task: Dict[str, Any],
    *,
    platform: str,
    alert_trigger_count: int,
    monitor_trigger_count: int,
    last_seen_trigger_count: int,
    trigger_delta: int = 0,
    query_delay_ms: int,
    last_trigger_ts: float = 0.0,
) -> None:
    task["realtime_stats"] = {
        "current": monitor_trigger_count,
        "trigger_count": alert_trigger_count,
        "social_media_platform": platform,
        "monitor_trigger_count": monitor_trigger_count,
        "monitor_last_seen_trigger_count": last_seen_trigger_count,
        "monitor_trigger_delta": max(0, int(trigger_delta or 0)),
        "query_delay_ms": query_delay_ms,
        "sample_ts": time.time(),
    }
    if platform == "TELEGRAM":
        task["realtime_stats"]["telegram_trigger_count"] = monitor_trigger_count
        task["realtime_stats"]["telegram_last_seen_trigger_count"] = last_seen_trigger_count
        task["realtime_stats"]["telegram_trigger_delta"] = max(0, int(trigger_delta or 0))
    elif platform == "TWITTER":
        task["realtime_stats"]["twitter_trigger_count"] = monitor_trigger_count
        task["realtime_stats"]["twitter_last_seen_trigger_count"] = last_seen_trigger_count
        task["realtime_stats"]["twitter_trigger_delta"] = max(0, int(trigger_delta or 0))
    elif platform == "DISCORD":
        task["realtime_stats"]["discord_trigger_count"] = monitor_trigger_count
        task["realtime_stats"]["discord_last_seen_trigger_count"] = last_seen_trigger_count
        task["realtime_stats"]["discord_trigger_delta"] = max(0, int(trigger_delta or 0))
    if last_trigger_ts > 0:
        task["realtime_stats"]["last_trigger_ts"] = last_trigger_ts


async def run(
    task_id: str,
    tasks_db: Dict[str, Dict[str, Any]],
    cancel_event: asyncio.Event,
    global_cancel_map: Dict[str, asyncio.Event] | None = None,
    adapter_cache: Dict[str, Any] | None = None,
    position_cache: Dict[str, Any] | None = None,
    **params,
):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return

    platform = _normalize_upper_text(
        params.get("socialMediaPlatform") or params.get("social_media_platform"),
    )
    if not platform:
        task["status"] = "FAILED"
        task["progress"] = fi18n("ui.backend.text.startup_validation_failed")
        task["error"] = fi18n("ui.backend.text.social_media_alert_platform_required")
        return
    if platform not in SUPPORTED_SOCIAL_MEDIA_PLATFORMS:
        task["status"] = "FAILED"
        task["progress"] = fi18n("ui.backend.text.startup_validation_failed")
        task["error"] = fi18n("ui.backend.text.social_media_alert_platform_unsupported")
        return

    if platform == "TELEGRAM":
        monitor_task_id = normalize_telegram_monitor_id(
            params.get("telegramMonitorTaskId") or params.get("telegram_monitor_task_id"),
        )
        monitor_task_label = _normalize_text(
            params.get("telegramMonitorTaskLabel") or params.get("telegram_monitor_task_label"),
        )
        reload_monitor_task = _reload_telegram_task
        trigger_count_getter = _telegram_trigger_count
        task_alias_key = "telegram_task_alias"
        task_required_key = "ui.backend.text.social_media_alert_telegram_task_required"
        task_not_found_key = "ui.backend.text.social_media_alert_telegram_task_not_found"
    elif platform == "TWITTER":
        monitor_task_id = normalize_twitter_monitor_id(
            params.get("twitterMonitorTaskId") or params.get("twitter_monitor_task_id"),
        )
        monitor_task_label = _normalize_text(
            params.get("twitterMonitorTaskLabel") or params.get("twitter_monitor_task_label"),
        )
        reload_monitor_task = _reload_twitter_task
        trigger_count_getter = _twitter_trigger_count
        task_alias_key = "twitter_task_alias"
        task_required_key = "ui.backend.text.social_media_alert_twitter_task_required"
        task_not_found_key = "ui.backend.text.social_media_alert_twitter_task_not_found"
    else:
        monitor_task_id = normalize_discord_monitor_id(
            params.get("discordMonitorTaskId") or params.get("discord_monitor_task_id"),
        )
        monitor_task_label = _normalize_text(
            params.get("discordMonitorTaskLabel") or params.get("discord_monitor_task_label"),
        )
        reload_monitor_task = _reload_discord_task
        trigger_count_getter = _discord_trigger_count
        task_alias_key = "discord_task_alias"
        task_required_key = "ui.backend.text.social_media_alert_discord_task_required"
        task_not_found_key = "ui.backend.text.social_media_alert_discord_task_not_found"

    if not monitor_task_id:
        task["status"] = "FAILED"
        task["progress"] = fi18n("ui.backend.text.startup_validation_failed")
        task["error"] = fi18n(task_required_key)
        return

    query_delay_ms = alert_normalize_query_delay_ms(
        params.get("queryDelayMs") or params.get("query_delay_ms") or 1000,
    )
    query_delay_seconds = max(query_delay_ms / 1000.0, 0.001)
    trigger_freq = _parse_non_negative_float(
        params.get("triggerFreq") or params.get("trigger_freq") or 15,
        15.0,
    )
    is_once = alert_parse_bool(params.get("isOnce"), False)
    is_once = alert_parse_bool(params.get("is_once"), is_once)
    trigger_limit = alert_trigger_limit(params, force_once=is_once)
    task["_alert_trigger_limit"] = trigger_limit
    expiry_key = _normalize_upper_text(params.get("expiry") or "FOREVER")

    monitor_task = await reload_monitor_task(monitor_task_id)
    if not monitor_task:
        task["status"] = "FAILED"
        task["progress"] = fi18n("ui.backend.text.startup_validation_failed")
        task["error"] = fi18n(task_not_found_key)
        return

    if not monitor_task_label:
        monitor_task_label = _normalize_text(
            monitor_task.get(task_alias_key) or monitor_task_id,
        )

    task["alertMode"] = "SOCIAL_MEDIA"
    task["alert_mode"] = "SOCIAL_MEDIA"
    task["socialMediaPlatform"] = platform
    task["social_media_platform"] = platform
    task["monitorTaskId"] = monitor_task_id
    task["monitor_task_id"] = monitor_task_id
    task["monitorTaskLabel"] = monitor_task_label
    task["monitor_task_label"] = monitor_task_label
    if platform == "TELEGRAM":
        task["telegramMonitorTaskId"] = monitor_task_id
        task["telegram_monitor_task_id"] = monitor_task_id
        task["telegramMonitorTaskLabel"] = monitor_task_label
        task["telegram_monitor_task_label"] = monitor_task_label
        task.pop("twitterMonitorTaskId", None)
        task.pop("twitter_monitor_task_id", None)
        task.pop("twitterMonitorTaskLabel", None)
        task.pop("twitter_monitor_task_label", None)
        task.pop("discordMonitorTaskId", None)
        task.pop("discord_monitor_task_id", None)
        task.pop("discordMonitorTaskLabel", None)
        task.pop("discord_monitor_task_label", None)
    elif platform == "TWITTER":
        task["twitterMonitorTaskId"] = monitor_task_id
        task["twitter_monitor_task_id"] = monitor_task_id
        task["twitterMonitorTaskLabel"] = monitor_task_label
        task["twitter_monitor_task_label"] = monitor_task_label
        task.pop("telegramMonitorTaskId", None)
        task.pop("telegram_monitor_task_id", None)
        task.pop("telegramMonitorTaskLabel", None)
        task.pop("telegram_monitor_task_label", None)
        task.pop("discordMonitorTaskId", None)
        task.pop("discord_monitor_task_id", None)
        task.pop("discordMonitorTaskLabel", None)
        task.pop("discord_monitor_task_label", None)
    else:
        task["discordMonitorTaskId"] = monitor_task_id
        task["discord_monitor_task_id"] = monitor_task_id
        task["discordMonitorTaskLabel"] = monitor_task_label
        task["discord_monitor_task_label"] = monitor_task_label
        task.pop("telegramMonitorTaskId", None)
        task.pop("telegram_monitor_task_id", None)
        task.pop("telegramMonitorTaskLabel", None)
        task.pop("telegram_monitor_task_label", None)
        task.pop("twitterMonitorTaskId", None)
        task.pop("twitter_monitor_task_id", None)
        task.pop("twitterMonitorTaskLabel", None)
        task.pop("twitter_monitor_task_label", None)
    task["feedMode"] = "NONE"
    task["feed_mode"] = "NONE"
    task["marketFeedMode"] = "NONE"
    task["market_feed_mode"] = "NONE"
    task["fs"] = "-"
    task["progress"] = fi18n("ui.backend.text.monitoring")
    task["error"] = ""

    alert_trigger_count = 0
    last_trigger_ts = 0.0
    last_seen_count = trigger_count_getter(monitor_task)
    _write_stats(
        task,
        platform=platform,
        alert_trigger_count=alert_trigger_count,
        monitor_trigger_count=last_seen_count,
        last_seen_trigger_count=last_seen_count,
        query_delay_ms=query_delay_ms,
    )
    alert_log(task_id, log_message('strategies_sm_alert.run_02', f"{platform}", f"{monitor_task_id}", f"{last_seen_count}"))

    start_ts = time.time()
    expiry_end_ts = set_alert_expiry_deadline(task, expiry_key, start_ts)
    pause_start_ts: Optional[float] = None

    while not cancel_event.is_set():
        live_task = tasks_db.get(task_id)
        if not isinstance(live_task, dict):
            return
        task = live_task

        if expiry_end_ts is not None and time.time() > expiry_end_ts:
            task["status"] = alert_terminal_status(trigger_limit, alert_trigger_count)
            task["error"] = fi18n("ui.backend.text.alert_expired")
            return

        if _normalize_upper_text(task.get("status")) == "PAUSED":
            if pause_start_ts is None:
                pause_start_ts = time.time()
            task["progress"] = fi18n("ui.backend.text.paused")
            if await alert_wait_cancelable(cancel_event, alert_time_limit_delay(0.5, time.time(), expiry_end_ts)):
                return
            continue

        if pause_start_ts is not None:
            pause_duration = time.time() - pause_start_ts
            if pause_duration > 0 and last_trigger_ts > 0:
                last_trigger_ts += pause_duration
            pause_start_ts = None
            task["progress"] = fi18n("ui.backend.text.monitoring")

        monitor_task = await reload_monitor_task(monitor_task_id)
        if not monitor_task:
            task["status"] = alert_terminal_status(trigger_limit, alert_trigger_count)
            task["progress"] = fi18n(task_not_found_key)
            task["error"] = fi18n(task_not_found_key)
            return

        current_count = trigger_count_getter(monitor_task)
        delta = max(0, current_count - last_seen_count)
        now_ts = time.time()
        can_trigger = delta > 0 and (last_trigger_ts <= 0 or now_ts - last_trigger_ts >= trigger_freq)

        if can_trigger:
            alert_trigger_count += 1
            last_trigger_ts = now_ts
            trigger_time_text = time.strftime("%H:%M:%S", time.gmtime(last_trigger_ts))
            task["progress"] = fi18n("ui.backend.text.triggered_count", {"p0": alert_trigger_count})
            display_task_label = _normalize_text(monitor_task_label)
            display_task_id = _normalize_text(monitor_task_id)
            if display_task_label and display_task_label != display_task_id:
                task["error"] = fi18n(
                    "ui.backend.text.social_media_alert_monitor_triggered",
                    {
                        "p0": trigger_time_text,
                        "p1": platform,
                        "p2": display_task_label,
                        "p3": display_task_id,
                        "p4": current_count,
                    },
                )
            else:
                task["error"] = fi18n(
                    "ui.backend.text.social_media_alert_monitor_triggered_id_only",
                    {
                        "p0": trigger_time_text,
                        "p1": platform,
                        "p2": display_task_id,
                        "p3": current_count,
                    },
                )
            alert_log(
                task_id,
                log_message(
                    'strategies_sm_alert.run_01',
                    f"{alert_trigger_count}",
                    f"{platform}",
                    f"{monitor_task_id}",
                    f"{last_seen_count}",
                    f"{current_count}",
                ),
            )
            record_alert_notification_event(task_id, task, alert_trigger_count)
            last_seen_count = current_count
            _write_stats(
                task,
                platform=platform,
                alert_trigger_count=alert_trigger_count,
                monitor_trigger_count=current_count,
                last_seen_trigger_count=last_seen_count,
                trigger_delta=delta,
                query_delay_ms=query_delay_ms,
                last_trigger_ts=last_trigger_ts,
            )
            if alert_trigger_limit_reached(trigger_limit, alert_trigger_count):
                task["status"] = "COMPLETED"
                return
        else:
            if delta > 0:
                last_seen_count = current_count
            _write_stats(
                task,
                platform=platform,
                alert_trigger_count=alert_trigger_count,
                monitor_trigger_count=current_count,
                last_seen_trigger_count=last_seen_count,
                trigger_delta=delta,
                query_delay_ms=query_delay_ms,
                last_trigger_ts=last_trigger_ts,
            )
            task["progress"] = fi18n("ui.backend.text.monitoring")

        if await alert_wait_cancelable(cancel_event, alert_time_limit_delay(query_delay_seconds, time.time(), expiry_end_ts)):
            return

