"""Before standard restart, wait for frontend acknowledgement of the final step logs."""

from __future__ import annotations


from main_app.log_text import log_message
import asyncio
import os
from typing import Callable, Optional

from exchanges.utils import LogManager, dlog


_is_transport_enabled_getter: Callable[[], bool] = lambda: False
_frontend_log_ack_event: Optional[asyncio.Event] = None
_required_seq = -1
_preview_shutdown_logs_emitted = False
_suppress_shutdown_event_logs = False
FRONTEND_LOG_ACK_TIMEOUT_SECONDS = 15.0


def configure(*, is_transport_enabled_getter: Callable[[], bool]) -> None:
    global _is_transport_enabled_getter
    _is_transport_enabled_getter = is_transport_enabled_getter


def should_wait_for_frontend_log_ack() -> bool:
    try:
        return bool(_is_transport_enabled_getter())
    except Exception:
        return False


def reset_all_state() -> None:
    global _frontend_log_ack_event, _required_seq
    global _preview_shutdown_logs_emitted, _suppress_shutdown_event_logs

    _frontend_log_ack_event = None
    _required_seq = -1
    _preview_shutdown_logs_emitted = False
    _suppress_shutdown_event_logs = False


def _clear_wait_state_only() -> None:
    global _frontend_log_ack_event, _required_seq, _preview_shutdown_logs_emitted
    _frontend_log_ack_event = None
    _required_seq = -1
    _preview_shutdown_logs_emitted = False


def is_waiting() -> bool:
    return (
        isinstance(_frontend_log_ack_event, asyncio.Event)
        and not _frontend_log_ack_event.is_set()
        and int(_required_seq) >= 0
    )


async def wait_before_disconnect() -> None:
    global _frontend_log_ack_event, _required_seq
    global _preview_shutdown_logs_emitted, _suppress_shutdown_event_logs

    if not should_wait_for_frontend_log_ack():
        return

    if not _preview_shutdown_logs_emitted:
        print(log_message('main_modules_module_restart_log_ack.wait_before_disconnect_04', f"{os.getpid()}"))
        print(log_message('main_modules_module_restart_log_ack.wait_before_disconnect_03'))
        _preview_shutdown_logs_emitted = True
        _suppress_shutdown_event_logs = True

    dlog("SYS", log_message('main_modules_module_restart_log_ack.wait_before_disconnect_02'))
    _required_seq = int(LogManager.instance().get_logs(-1).get("max_seq", -1) or -1)
    _frontend_log_ack_event = asyncio.Event()

    try:
        try:
            await asyncio.wait_for(
                _frontend_log_ack_event.wait(),
                timeout=FRONTEND_LOG_ACK_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            dlog(
                "SYS",
                log_message('main_modules_module_restart_log_ack.wait_before_disconnect_01', f"{FRONTEND_LOG_ACK_TIMEOUT_SECONDS:.0f}"),
            )
    finally:
        _clear_wait_state_only()


def ack(received_seq: int) -> dict:
    if not should_wait_for_frontend_log_ack():
        return {
            "waiting": False,
            "accepted": False,
            "required_seq": -1,
        }

    if not is_waiting():
        return {
            "waiting": False,
            "accepted": False,
            "required_seq": int(_required_seq),
        }

    normalized_received_seq = int(received_seq or -1)
    normalized_required_seq = int(_required_seq)

    if normalized_received_seq >= normalized_required_seq:
        if _frontend_log_ack_event and not _frontend_log_ack_event.is_set():
            _frontend_log_ack_event.set()
        return {
            "waiting": False,
            "accepted": True,
            "required_seq": normalized_required_seq,
        }

    return {
        "waiting": True,
        "accepted": False,
        "required_seq": normalized_required_seq,
    }


def should_suppress_shutdown_event_logs() -> bool:
    return bool(_suppress_shutdown_event_logs)


def mark_shutdown_event_completed() -> None:
    global _suppress_shutdown_event_logs
    _suppress_shutdown_event_logs = False
