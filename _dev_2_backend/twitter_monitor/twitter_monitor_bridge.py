"""In-process bridge used by the main backend to receive X monitor events."""

from __future__ import annotations

import asyncio
import inspect
from collections import deque
from typing import Any, Awaitable, Callable, Deque, Dict, List


TwitterMonitorEventHandler = Callable[[Dict[str, Any]], Awaitable[None] | None]

_twitter_monitor_event_handlers: List[TwitterMonitorEventHandler] = []
_twitter_monitor_recent_events: Deque[Dict[str, Any]] = deque(maxlen=500)


def register_twitter_monitor_event_handler(handler: TwitterMonitorEventHandler) -> None:
    if handler not in _twitter_monitor_event_handlers:
        _twitter_monitor_event_handlers.append(handler)


def unregister_twitter_monitor_event_handler(handler: TwitterMonitorEventHandler) -> None:
    if handler in _twitter_monitor_event_handlers:
        _twitter_monitor_event_handlers.remove(handler)


def list_twitter_monitor_recent_events() -> List[Dict[str, Any]]:
    return list(_twitter_monitor_recent_events)


async def dispatch_twitter_monitor_event(twitter_monitor_event: Dict[str, Any]) -> Dict[str, Any]:
    event_payload = dict(twitter_monitor_event or {})
    _twitter_monitor_recent_events.append(event_payload)
    handler_count = 0
    for handler in list(_twitter_monitor_event_handlers):
        handler_count += 1
        try:
            result = handler(event_payload)
            if inspect.isawaitable(result):
                await result
        except Exception as exc:
            print(f"[TWITTER-MONITOR] event handler failed: {exc}")
    return {
        "status": "ok",
        "handler_count": handler_count,
    }


def dispatch_twitter_monitor_event_background(twitter_monitor_event: Dict[str, Any]) -> asyncio.Task:
    return asyncio.create_task(dispatch_twitter_monitor_event(twitter_monitor_event))

