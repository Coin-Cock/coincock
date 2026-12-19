import asyncio
import contextlib
import importlib
import json
import time
from typing import Any, Dict, Optional, Set, Tuple

from exchanges.utils import register_dynamic_log_source, unregister_dynamic_log_source
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_app.log_text import log_message
from plans.grid_fill_evidence import grid_fill_pair, grid_quantity_reported


FINAL_ORDER_STATUSES = {"FILLED", "CANCELLED", "FAILED"}
SUPPRESSED_INTERNAL_EXCEPTIONS = (Exception, asyncio.CancelledError)
PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS = 3.0



def _now_ms() -> int:
    return int(time.time() * 1000)


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        text = str(value).strip()
        if text == "":
            return default
        return float(text)
    except Exception:
        return default


def _normalize_execution_identity(raw_value: Any) -> str:
    if isinstance(raw_value, bool):
        return "maker" if raw_value else "taker"
    text = str(raw_value or "").strip().lower().replace("-", "_").replace(" ", "_")
    if not text:
        return ""
    if text in {"maker", "m"}:
        return "maker"
    if text in {"taker", "t"}:
        return "taker"
    if "maker" in text:
        return "maker"
    if "taker" in text or "take" in text:
        return "taker"
    return ""


def _safe_json_loads(raw_message: Any) -> Optional[Dict[str, Any]]:
    if raw_message in [None, "", b""]:
        return None
    if isinstance(raw_message, bytes):
        try:
            raw_message = raw_message.decode("utf-8")
        except Exception:
            return None
    if not isinstance(raw_message, str):
        return None
    text = raw_message.strip()
    if not text or text in {"pong", "ping"}:
        return None
    try:
        data = json.loads(text)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


async def _open_websocket(url: str, headers: Optional[Dict[str, str]] = None):
    websockets_mod = importlib.import_module("websockets")
    connect = getattr(websockets_mod, "connect")
    kwargs = {
        "ping_interval": 20,
        "ping_timeout": 20,
        "close_timeout": 5,
    }
    if headers:
        try:
            return await connect(url, additional_headers=headers, **kwargs)
        except TypeError:
            return await connect(url, extra_headers=headers, **kwargs)
    return await connect(url, **kwargs)


async def _cancel_background_task(task: Optional[asyncio.Task]) -> None:
    if task is None:
        return
    task.cancel()
    with contextlib.suppress(*SUPPRESSED_INTERNAL_EXCEPTIONS):
        await task


async def _await_background_task(task: Optional[asyncio.Task], *, timeout: float = 0.0) -> None:
    if task is None:
        return
    try:
        if timeout > 0 and not task.done():
            await asyncio.wait_for(task, timeout=timeout)
        else:
            await task
    except asyncio.TimeoutError:
        await _cancel_background_task(task)
    except asyncio.CancelledError:
        return
    except Exception:
        return


async def _await_quietly(awaitable: Any, *, timeout: float = 0.0) -> None:
    if awaitable is None:
        return
    try:
        if timeout > 0:
            await asyncio.wait_for(awaitable, timeout=timeout)
        else:
            await awaitable
    except asyncio.TimeoutError:
        return
    except asyncio.CancelledError:
        return
    except Exception:
        return


class GridOrderStream:
    stream_name = "base"
    reconnect_delay_seconds = 2.0
    seed_snapshot_max_age_ms = 2500

    def __init__(self, key: tuple, ctx: Dict[str, Any]):
        self.key = key
        self.exchange = str(ctx.get("exchange") or "").strip().lower()
        self.account = str(ctx.get("account") or "").strip()
        self._loop = asyncio.get_running_loop()
        self._state_lock = asyncio.Lock()
        self._runner_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()
        self._ready_event = asyncio.Event()
        self._is_live = False
        self._last_error = ""
        self._orders: Dict[str, Dict[str, Any]] = {}
        self._task_orders: Dict[str, Set[str]] = {}
        self._snapshots: Dict[str, Dict[str, Any]] = {}
        self._connection_generation = None
        self._rest_fallback_task_ids: Set[str] = set()
        self._dynamic_log_scope_key = f"{self.log_scope}:{self.exchange}:{self.account}:{id(self)}"

    def _log(self, msg: str, *, task_id: Optional[str] = None) -> None:
        task_key = str(task_id or "").strip()
        if task_key:
            self.log_task(task_key, msg)
            return
        task_ids = [str(item or "").strip() for item in self._task_orders.keys() if str(item or "").strip()]
        if not task_ids:
            self.log_stream(msg)
            return
        for current_task_id in task_ids:
            self.log_task(current_task_id, msg)

    async def ensure_started(self) -> None:
        async with self._state_lock:
            if self._runner_task and self._runner_task.done():
                self._runner_task = None
                self._is_live = False
            if self._runner_task is None:
                self._register_dynamic_log_source()
                self._stop_event = asyncio.Event()
                self._ready_event = asyncio.Event()
                self._runner_task = asyncio.create_task(self._run_forever(), name=f"{self.log_scope}_{self.exchange}_{self.account}")
        try:
            await asyncio.wait_for(self._ready_event.wait(), timeout=2.5)
        except asyncio.TimeoutError:
            pass

    async def watch_order(self, task_id: str, ctx: Dict[str, Any], order_meta: Dict[str, Any]) -> None:
        order_id = str(order_meta.get("order_id") or "").strip()
        if not order_id:
            return
        async with self._state_lock:
            task_key = str(task_id or "")
            self._task_orders.setdefault(task_key, set()).add(order_id)
            self._orders[order_id] = {
                "task_id": task_key,
                "symbol": ctx.get("full_symbol"),
                "price": _to_float(order_meta.get("price"), 0.0),
                "qty_coin": _to_float(order_meta.get("qty_coin"), 0.0),
                "order_qty": _to_float(order_meta.get("order_qty"), 0.0),
                **self._market_order_record(ctx, order_meta),
            }
            self._snapshots[order_id] = {
                "status": "PENDING",
                "avg_price": 0.0,
                "filled_coin": 0.0,
                "source": "SEED",
                "updated_at": _now_ms(),
                "connection_generation": self._connection_generation,
            }
            if self._is_live:
                order_meta["ws_reconciled_generation"] = self._connection_generation
        try:
            await self._after_watch(task_id, ctx, order_meta)
        except Exception as exc:
            self._last_error = str(exc)
        try:
            await self.ensure_started()
        except Exception as exc:
            self._last_error = str(exc)

    async def drop_order(self, task_id: str, order_meta: Dict[str, Any]) -> None:
        order_id = str(order_meta.get("order_id") or "").strip()
        if not order_id:
            return
        task_key = str(task_id or "")
        async with self._state_lock:
            task_orders = self._task_orders.get(task_key)
            if isinstance(task_orders, set):
                task_orders.discard(order_id)
                if not task_orders:
                    self._task_orders.pop(task_key, None)
                    self._rest_fallback_task_ids.discard(task_key)
            if not any(order_id in item for item in self._task_orders.values()):
                self._orders.pop(order_id, None)
                self._snapshots.pop(order_id, None)
                self._after_forget_order(order_id)

    async def release_task(self, task_id: str) -> bool:
        task_key = str(task_id or "")
        async with self._state_lock:
            order_ids = list(self._task_orders.pop(task_key, set()))
            self._rest_fallback_task_ids.discard(task_key)
            for order_id in order_ids:
                if any(order_id in item for item in self._task_orders.values()):
                    continue
                self._orders.pop(order_id, None)
                self._snapshots.pop(order_id, None)
                self._after_forget_order(order_id)
            should_stop = not self._task_orders
        if should_stop:
            await self.stop()
        return should_stop

    def get_snapshot(self, order_meta: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        order_id = str(order_meta.get("order_id") or "").strip()
        if not order_id:
            return None
        record = self._orders.get(order_id)
        snapshot = self._snapshots.get(order_id)
        if not isinstance(snapshot, dict):
            return None
        generation = self._connection_generation
        if self._is_live and generation != order_meta.get("ws_reconciled_generation"):
            current = snapshot if snapshot.get("connection_generation") == generation else {}
            return {**current, "rest_sync_generation": generation}
        if not self._is_live and generation is not None:
            if isinstance(record, dict):
                self._mark_rest_fallback(record.get("task_id"))
            return None
        if snapshot.get("connection_generation") != generation:
            return order_meta.get("reconciled_snapshot")
        result = dict(snapshot)
        if result.get("status") in FINAL_ORDER_STATUSES:
            return result
        if result.get("source") == "SEED":
            age_ms = _now_ms() - int(result.get("updated_at") or 0)
            if age_ms > self.seed_snapshot_max_age_ms:
                if not self._is_live and isinstance(record, dict):
                    self._mark_rest_fallback(record.get("task_id"))
                return None
        elif not self._is_live:
            if isinstance(record, dict):
                self._mark_rest_fallback(record.get("task_id"))
            return None
        return result

    async def stop(self) -> None:
        self._stop_event.set()
        await _await_quietly(self._request_stop(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)
        await _await_background_task(self._runner_task, timeout=5.0)
        self._runner_task = None
        self._is_live = False
        self._unregister_dynamic_log_source()

    async def _run_forever(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self._run_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._last_error = str(exc)
                self._is_live = False
                self._ready_event.set()
                if not self._stop_event.is_set():
                    self._log(log_message(self.run_forever_log_key, f"{self.exchange}", f"{self.account or '-'}", f"{exc}"))
                    await asyncio.sleep(self.reconnect_delay_seconds)
            else:
                break
        self._is_live = False
        if self._stop_event.is_set():
            self._unregister_dynamic_log_source()

    def _mark_connected(self) -> None:
        self._connection_generation = time.monotonic_ns()
        self._is_live = True
        self._ready_event.set()
        if not self._rest_fallback_task_ids:
            return
        recovered_task_ids = tuple(self._rest_fallback_task_ids)
        self._rest_fallback_task_ids.clear()
        for task_id in recovered_task_ids:
            self._log(
                log_message(self.mark_connected_log_key, f"{self.exchange}", f"{self.account or '-'}"),
                task_id=task_id,
            )

    def _mark_rest_fallback(self, task_id: Any) -> None:
        task_key = str(task_id or "").strip()
        if not task_key or task_key in self._rest_fallback_task_ids:
            return
        self._rest_fallback_task_ids.add(task_key)
        detail = str(self._last_error or "").strip()
        suffix = fi18n('ui.backend.text.grid01_order_ws_mark_rest_fallback_001', {'p0': str(detail)}) if detail else ""
        self._log(
            log_message(self.mark_rest_fallback_log_key, f"{self.exchange}", f"{self.account or '-'}", f"{suffix}"),
            task_id=task_key,
        )

    def _update_snapshot(
        self,
        order_id: str,
        *,
        status: str,
        avg_price: Any,
        filled_order_qty: Any,
        execution_identity: str = "",
        source: str = "WS",
        raw_status: Any = None,
        terminal_reason: str = "",
    ) -> None:
        order_id = str(order_id or "").strip()
        if not order_id:
            return
        record = self._orders.get(order_id)
        if not isinstance(record, dict):
            return
        prev = self._snapshots.get(order_id) or {}
        reported_coin = self._reported_quantity(record, filled_order_qty)
        if prev.get("status") in FINAL_ORDER_STATUSES and status not in FINAL_ORDER_STATUSES:
            return
        filled_coin, avg_price_value = grid_fill_pair(prev, status, reported_coin, avg_price)

        self._snapshots[order_id] = {
            "status": status,
            "avg_price": avg_price_value,
            "filled_coin": filled_coin,
            "quantity_reported": (
                grid_quantity_reported(filled_order_qty) and filled_coin == _to_float(reported_coin)
            ),
            "execution_identity": _normalize_execution_identity(execution_identity),
            "source": source,
            "raw_status": str(raw_status if raw_status is not None else status or "").strip(),
            "terminal_reason": str(terminal_reason or "").strip(),
            "updated_at": _now_ms(),
            "connection_generation": self._connection_generation,
        }

    def _market_order_record(self, ctx, order_meta):
        raise NotImplementedError

    def _reported_quantity(self, record, filled_order_qty):
        return filled_order_qty

    async def _after_watch(self, task_id: str, ctx: Dict[str, Any], order_meta: Dict[str, Any]) -> None:
        return None

    def _after_forget_order(self, order_id: str) -> None:
        return None

    async def _request_stop(self) -> None:
        return None

    async def _run_once(self) -> None:
        raise NotImplementedError

    def _library_logger_names(self) -> Tuple[str, ...]:
        return ("websockets.client",)

    def _resolve_dynamic_log_tags(self):
        task_ids = [str(item or "").strip() for item in self._task_orders.keys() if str(item or "").strip()]
        return [self.log_tag(task_id) for task_id in task_ids if task_id]

    def _register_dynamic_log_source(self) -> None:
        logger_names = self._library_logger_names()
        if not logger_names:
            return
        register_dynamic_log_source(
            self._dynamic_log_scope_key,
            logger_names,
            self._resolve_dynamic_log_tags,
        )

    def _unregister_dynamic_log_source(self) -> None:
        unregister_dynamic_log_source(self._dynamic_log_scope_key)
