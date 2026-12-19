"""In-process bridge used by the main backend to receive Telegram events."""

from __future__ import annotations

import asyncio
import inspect
from collections import deque
from typing import Any, Awaitable, Callable, Deque, Dict, List


TelegramMonitorEventHandler = Callable[[Dict[str, Any]], Awaitable[None] | None]

_telegram_monitor_event_handlers: List[TelegramMonitorEventHandler] = []
_telegram_monitor_recent_events: Deque[Dict[str, Any]] = deque(maxlen=500)


def register_telegram_monitor_event_handler(handler: TelegramMonitorEventHandler) -> None:
    if handler not in _telegram_monitor_event_handlers:
        _telegram_monitor_event_handlers.append(handler)


def unregister_telegram_monitor_event_handler(handler: TelegramMonitorEventHandler) -> None:
    if handler in _telegram_monitor_event_handlers:
        _telegram_monitor_event_handlers.remove(handler)


def list_telegram_monitor_recent_events() -> List[Dict[str, Any]]:
    return list(_telegram_monitor_recent_events)


async def dispatch_telegram_monitor_event(telegram_monitor_event: Dict[str, Any]) -> Dict[str, Any]:
    event_payload = dict(telegram_monitor_event or {})
    _telegram_monitor_recent_events.append(event_payload)
    handler_count = 0
    for handler in list(_telegram_monitor_event_handlers):
        handler_count += 1
        try:
            result = handler(event_payload)
            if inspect.isawaitable(result):
                await result
        except Exception as exc:
            print(f"[TELEGRAM-MONITOR] event handler failed: {exc}")
    return {
        "status": "ok",
        "handler_count": handler_count,
    }


def dispatch_telegram_monitor_event_background(telegram_monitor_event: Dict[str, Any]) -> asyncio.Task:
    return asyncio.create_task(dispatch_telegram_monitor_event(telegram_monitor_event))

