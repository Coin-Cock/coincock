"""In-process bridge used by the main backend to receive Discord events."""

from __future__ import annotations

import asyncio
import inspect
from collections import deque
from typing import Any, Awaitable, Callable, Deque, Dict, List


DiscordMonitorEventHandler = Callable[[Dict[str, Any]], Awaitable[None] | None]

_discord_monitor_event_handlers: List[DiscordMonitorEventHandler] = []
_discord_monitor_recent_events: Deque[Dict[str, Any]] = deque(maxlen=500)


def register_discord_monitor_event_handler(handler: DiscordMonitorEventHandler) -> None:
    if handler not in _discord_monitor_event_handlers:
        _discord_monitor_event_handlers.append(handler)


def unregister_discord_monitor_event_handler(handler: DiscordMonitorEventHandler) -> None:
    if handler in _discord_monitor_event_handlers:
        _discord_monitor_event_handlers.remove(handler)


def list_discord_monitor_recent_events() -> List[Dict[str, Any]]:
    return list(_discord_monitor_recent_events)


async def dispatch_discord_monitor_event(discord_monitor_event: Dict[str, Any]) -> Dict[str, Any]:
    event_payload = dict(discord_monitor_event or {})
    _discord_monitor_recent_events.append(event_payload)
    handler_count = 0
    for handler in list(_discord_monitor_event_handlers):
        handler_count += 1
        try:
            result = handler(event_payload)
            if inspect.isawaitable(result):
                await result
        except Exception as exc:
            print(f"[DISCORD-MONITOR] event handler failed: {exc}")
    return {"status": "ok", "handler_count": handler_count}


def dispatch_discord_monitor_event_background(discord_monitor_event: Dict[str, Any]) -> asyncio.Task:
    return asyncio.create_task(dispatch_discord_monitor_event(discord_monitor_event))
