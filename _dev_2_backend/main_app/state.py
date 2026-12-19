"""Shared backend runtime state."""

import asyncio
import uuid
from typing import Any, Dict, Optional


ACTIVE_TASKS: Dict[str, Dict[str, Any]] = {}
CANCELLATION_EVENTS: Dict[str, asyncio.Event] = {}
POSITION_CACHE: Dict[str, Dict[str, Any]] = {}
CACHED_ADAPTERS: Dict[str, Any] = {}
POSITION_CLIENT_STATES: Dict[str, Dict[str, Any]] = {}
ORDER_CACHE: Dict[str, Dict[str, Any]] = {}
ORDER_CACHED_ADAPTERS: Dict[str, Any] = {}
ORDER_CLIENT_STATES: Dict[str, Dict[str, Any]] = {}
STARTUP_BACKGROUND_TASKS = set()

SYSTEM_SHUTDOWN_FLAG = False
STANDARD_RESTART_TASK: Optional[asyncio.Task] = None
BOOT_SESSION_ID = str(uuid.uuid4())[:8]

STANDARD_RESTART_POLL_INTERVAL_SECONDS = 0.5
STANDARD_RESTART_CANCEL_RETRY_SECONDS = 5.0
TRADING_TERMINAL_STATUSES = frozenset({"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"})


def get_system_shutdown_flag() -> bool:
    return SYSTEM_SHUTDOWN_FLAG


def set_system_shutdown_flag(value: bool):
    global SYSTEM_SHUTDOWN_FLAG
    SYSTEM_SHUTDOWN_FLAG = bool(value)


def get_standard_restart_task() -> Optional[asyncio.Task]:
    return STANDARD_RESTART_TASK


def set_standard_restart_task(task: Optional[asyncio.Task]):
    global STANDARD_RESTART_TASK
    STANDARD_RESTART_TASK = task
