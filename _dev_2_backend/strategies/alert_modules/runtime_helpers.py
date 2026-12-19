
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n_error_text
import asyncio

from exchanges.utils import format_log_time_utc

from strategies.alert_modules.constants import (
    ALERT_CLEANUP_TIMEOUT_SECONDS,
    ALERT_COMPOSITE_CALC_DELAY_DEFAULT_MS,
)


def alert_log(task_id, msg):
    t = format_log_time_utc(include_milliseconds=False)
    print(f"[{t}] [ALERT-{task_id[-6:]}] {msg}")


def alert_is_fatal_calc_error(exc) -> bool:
    message = frontend_i18n_error_text(exc).strip()
    if not message:
        return False
    if "400171" in message:
        return True
    normalized = message.lower()
    return "invalid granularity" in normalized or "kline timeframe" in normalized


async def alert_wait_cancelable(cancel_event: asyncio.Event, delay_seconds) -> bool:
    try:
        delay = float(delay_seconds or 0.0)
    except Exception:
        delay = 0.0
    if delay <= 0:
        return cancel_event.is_set()
    try:
        await asyncio.wait_for(cancel_event.wait(), timeout=delay)
        return True
    except asyncio.TimeoutError:
        return False


async def alert_await_cancelable(cancel_event: asyncio.Event, awaitable):
    if cancel_event.is_set():
        return True, None

    op_task = asyncio.create_task(awaitable)
    cancel_wait_task = asyncio.create_task(cancel_event.wait())
    try:
        done, _ = await asyncio.wait(
            {op_task, cancel_wait_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        if cancel_wait_task in done:
            if not op_task.done():
                op_task.cancel()
                try:
                    await op_task
                except asyncio.CancelledError:
                    pass
                except Exception:
                    pass
            return True, None

        try:
            result = await op_task
        except asyncio.CancelledError:
            return True, None
        return False, result
    finally:
        cancel_wait_task.cancel()
        try:
            await cancel_wait_task
        except asyncio.CancelledError:
            pass
        except Exception:
            pass


async def alert_cleanup_with_timeout(
    task_id: str,
    label: str,
    awaitable,
    timeout_seconds: float = ALERT_CLEANUP_TIMEOUT_SECONDS,
):
    try:
        await asyncio.wait_for(awaitable, timeout=timeout_seconds)
    except asyncio.TimeoutError:
        alert_log(task_id, log_message('strategies_alert_modules_runtime_helpers.alert_cleanup_with_timeout_02', f"{label}"))
    except Exception as e:
        alert_log(task_id, log_message('strategies_alert_modules_runtime_helpers.alert_cleanup_with_timeout_01', f"{label}", f"{e}"))


def alert_parse_bool(raw_value, default=False):
    if isinstance(raw_value, bool):
        return raw_value
    if raw_value is None:
        return default
    return str(raw_value).strip().lower() == 'true'


def alert_normalize_query_delay_ms(raw_value, default=1000):
    try:
        parsed = int(float(raw_value))
    except (TypeError, ValueError):
        return int(default)
    return parsed if parsed > 0 else int(default)


def alert_normalize_fetch_delay_seconds(raw_value, default=60.0):
    try:
        parsed = float(raw_value)
    except (TypeError, ValueError):
        return float(default)
    return parsed if parsed > 0 else float(default)


def alert_normalize_calc_delay_ms(raw_value, default=ALERT_COMPOSITE_CALC_DELAY_DEFAULT_MS):
    try:
        parsed = int(float(raw_value))
    except (TypeError, ValueError):
        return int(default)
    return parsed if parsed > 0 else int(default)


def alert_merge_klines(old_list, new_list, max_len=200):
    if not old_list:
        return new_list
    if not new_list:
        return old_list

    k_map = {x[0]: x for x in old_list}
    for item in new_list:
        k_map[item[0]] = item

    merged = sorted(k_map.values(), key=lambda x: x[0])
    return merged[-max_len:] if len(merged) > max_len else merged
