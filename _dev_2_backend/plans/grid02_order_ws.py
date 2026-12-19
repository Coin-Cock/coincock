
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
import contextlib
import importlib
import json
from typing import Any, Dict, Optional, Set, Tuple

from exchanges.utils import dlog
from plans.grid_order_stream import (
    FINAL_ORDER_STATUSES,
    GridOrderStream,
    PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS,
    SUPPRESSED_INTERNAL_EXCEPTIONS,
    _await_quietly,
    _cancel_background_task,
    _open_websocket,
    _safe_json_loads,
    _to_float,
)


POLYMARKET_USER_WS_URL = "wss://ws-subscriptions-clob.polymarket.com/ws/user"
POLYMARKET_USER_WS_PING_INTERVAL_SECONDS = 10.0


def _extract_terminal_reason_text(*payloads: Any) -> str:
    candidate_keys = (
        "reason",
        "error",
        "message",
        "status",
    )
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        for key in candidate_keys:
            value = payload.get(key)
            text = str(value or "").strip()
            if text:
                return text
    return ""


def _log_ws(msg: str) -> None:
    try:
        dlog("GRID02-WS", msg)
    except Exception:
        pass


def _grid02_log_tag(task_id: str) -> str:
    return f"GRID02-{str(task_id or '')}"


def _safe_log_task(task_id: str, msg: str) -> None:
    try:
        dlog(_grid02_log_tag(task_id), msg)
    except Exception:
        pass


class _Grid02OrderStreamBase(GridOrderStream):
    log_scope = "grid02_ws"
    run_forever_log_key = "plans_grid02_order_ws.run_forever_01"
    mark_connected_log_key = "plans_grid02_order_ws.mark_connected_01"
    mark_rest_fallback_log_key = "plans_grid02_order_ws.mark_rest_fallback_01"
    log_task = staticmethod(_safe_log_task)
    log_stream = staticmethod(_log_ws)
    log_tag = staticmethod(_grid02_log_tag)

    def _market_order_record(self, ctx, order_meta):
        return {
            "actual_token_id": str(order_meta.get("actual_token_id") or "").strip(),
            "actual_price": _to_float(order_meta.get("actual_price"), 0.0),
            "axis_token_id": str(order_meta.get("axis_token_id") or "").strip(),
            "opposite_token_id": str(getattr(ctx.get("pm_context"), "opposite_token_id", "") or "").strip(),
        }



class _PolymarketOrderStream(_Grid02OrderStreamBase):
    stream_name = "polymarket"

    def __init__(self, key: Tuple[str, str], ctx: Dict[str, Any]):
        super().__init__(key, ctx)
        self._adapter = ctx.get("adapter")
        self._ws = None
        self._ping_task: Optional[asyncio.Task] = None
        self._send_lock = asyncio.Lock()
        self._condition_ids: Set[str] = set()
        self._subscribed_condition_ids: Set[str] = set()
        self._subscription_all_markets = False
        self._order_condition_ids: Dict[str, str] = {}
        self._fill_stats: Dict[str, Dict[str, float]] = {}
        self._fill_seen: Dict[str, Set[str]] = {}

    async def _after_watch(self, task_id: str, ctx: Dict[str, Any], order_meta: Dict[str, Any]) -> None:
        order_id = str(order_meta.get("order_id") or "").strip()
        condition_id = self._resolve_condition_id(ctx, order_meta)
        if not order_id or not condition_id:
            return
        async with self._state_lock:
            self._order_condition_ids[order_id] = condition_id
            self._condition_ids.add(condition_id)
        if self._ws is not None and self._is_live and not self._subscription_all_markets:
            await self._subscribe_condition_ids([condition_id])

    def _after_forget_order(self, order_id: str) -> None:
        self._order_condition_ids.pop(order_id, None)
        self._fill_stats.pop(order_id, None)
        self._fill_seen.pop(order_id, None)

    async def _request_stop(self) -> None:
        ping_task = self._ping_task
        self._ping_task = None
        if ping_task:
            await _cancel_background_task(ping_task)
        ws = self._ws
        self._ws = None
        self._subscribed_condition_ids = set()
        self._subscription_all_markets = False
        if ws is not None:
            await _await_quietly(ws.close(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    async def _run_once(self) -> None:
        auth = self._resolve_user_ws_auth()
        self._ws = await _open_websocket(POLYMARKET_USER_WS_URL)
        try:
            await self._send_initial_subscription(auth)
            self._ping_task = asyncio.create_task(
                self._ping_loop(),
                name=f"grid02_polymarket_ping_{self.account}",
            )
            self._mark_connected()
            while not self._stop_event.is_set():
                raw_message = await self._ws.recv()
                message = _safe_json_loads(raw_message)
                if not isinstance(message, dict):
                    continue
                error = message.get("error") or message.get("message")
                if str(message.get("type") or "").strip().lower() == "error" and error:
                    raise Exception(str(error))
                event_type = str(message.get("event_type") or "").strip().lower()
                if event_type == "order":
                    self._handle_order_event(message)
                elif event_type == "trade":
                    self._handle_trade_event(message)
        finally:
            await _await_quietly(self._request_stop(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    async def _send_initial_subscription(self, auth: Dict[str, str]) -> None:
        condition_ids = await self._current_condition_ids()
        payload: Dict[str, Any] = {
            "auth": auth,
            "type": "user",
        }
        if condition_ids:
            payload["markets"] = condition_ids
            self._subscribed_condition_ids = set(condition_ids)
            self._subscription_all_markets = False
        else:
            self._subscribed_condition_ids = set()
            self._subscription_all_markets = True
        async with self._send_lock:
            await self._ws.send(json.dumps(payload))

    async def _subscribe_condition_ids(self, condition_ids: list[str]) -> None:
        pending = [
            str(item or "").strip()
            for item in condition_ids
            if str(item or "").strip() and str(item or "").strip() not in self._subscribed_condition_ids
        ]
        if not pending or self._ws is None:
            return
        payload = {
            "operation": "subscribe",
            "markets": sorted(set(pending)),
        }
        async with self._send_lock:
            if self._ws is None:
                return
            await self._ws.send(json.dumps(payload))
        self._subscribed_condition_ids |= set(pending)

    async def _current_condition_ids(self) -> list[str]:
        async with self._state_lock:
            return sorted(item for item in self._condition_ids if item)

    async def _ping_loop(self) -> None:
        while not self._stop_event.is_set():
            await asyncio.sleep(POLYMARKET_USER_WS_PING_INTERVAL_SECONDS)
            if self._stop_event.is_set() or self._ws is None:
                return
            async with self._send_lock:
                if self._ws is not None:
                    await self._ws.send("PING")

    def _resolve_condition_id(self, ctx: Dict[str, Any], order_meta: Dict[str, Any]) -> str:
        pm_context = ctx.get("pm_context")
        return str(
            order_meta.get("condition_id")
            or getattr(pm_context, "condition_id", "")
            or ""
        ).strip()

    def _resolve_user_ws_auth(self) -> Dict[str, str]:
        adapter = self._adapter
        provider = getattr(adapter, "provider", None)
        account_id = str(getattr(adapter, "account_id", "") or self.account or "").strip()
        account = None
        if provider is not None and hasattr(provider, "_resolve_submit_account"):
            account = provider._resolve_submit_account(account_id or None)
        else:
            config_mod = importlib.import_module("predictionMarkets.providers.polymarket.config")
            accounts = config_mod.load_polymarket_accounts()
            account = accounts.get(account_id or "")
            if account is None and not account_id and len(accounts) == 1:
                account = next(iter(accounts.values()))
        if not isinstance(account, dict):
            raise Exception(fi18n('ui.backend.text.grid02_order_ws_resolve_user_ws_auth_001'))

        api_key = str(account.get("api_key") or "").strip()
        api_secret = str(account.get("api_secret") or "").strip()
        api_passphrase = str(account.get("api_passphrase") or "").strip()
        if not api_key or not api_secret or not api_passphrase:
            raise Exception(fi18n('ui.backend.text.grid02_order_ws_resolve_user_ws_auth_002'))
        return {
            "apiKey": api_key,
            "secret": api_secret,
            "passphrase": api_passphrase,
        }

    def _handle_order_event(self, payload: Dict[str, Any]) -> None:
        order_id = str(payload.get("id") or "").strip()
        if not order_id or order_id not in self._orders:
            return
        original_qty = _to_float(payload.get("original_size"), _to_float(self._orders[order_id].get("qty_coin"), 0.0))
        filled_qty = _to_float(payload.get("size_matched"), 0.0)
        status = self._normalize_polymarket_order_status(payload, filled_qty, original_qty)
        self._update_snapshot(
            order_id,
            status=status,
            avg_price=0.0,
            filled_order_qty=payload.get("size_matched"),
            execution_identity="maker",
            raw_status=payload.get("status") or payload.get("type"),
            terminal_reason=_extract_terminal_reason_text(payload),
        )

    def _handle_trade_event(self, payload: Dict[str, Any]) -> None:
        trade_status = str(payload.get("status") or "").strip().upper()
        if trade_status not in {"MATCHED", "MINED", "CONFIRMED"}:
            return
        trade_id = str(payload.get("id") or "").strip()
        maker_orders = payload.get("maker_orders") or []
        if isinstance(maker_orders, list):
            for maker_order in maker_orders:
                if not isinstance(maker_order, dict):
                    continue
                self._record_trade_fill(
                    order_id=str(maker_order.get("order_id") or "").strip(),
                    fill_key=f"{trade_id}:maker",
                    filled_qty=maker_order.get("matched_amount"),
                    actual_price=maker_order.get("price"),
                    execution_identity="maker",
                    raw_status=trade_status,
                    payload=payload,
                )

        self._record_trade_fill(
            order_id=str(payload.get("taker_order_id") or "").strip(),
            fill_key=f"{trade_id}:taker",
            filled_qty=payload.get("size"),
            actual_price=payload.get("price"),
            execution_identity="taker",
            raw_status=trade_status,
            payload=payload,
        )

    def _record_trade_fill(
        self,
        *,
        order_id: str,
        fill_key: str,
        filled_qty: Any,
        actual_price: Any,
        execution_identity: str,
        raw_status: str,
        payload: Dict[str, Any],
    ) -> None:
        if not order_id or order_id not in self._orders:
            return
        seen = self._fill_seen.setdefault(order_id, set())
        seen_key = fill_key if fill_key.strip(":") else f"{order_id}:{payload.get('timestamp')}:{actual_price}:{filled_qty}"
        if seen_key in seen:
            return
        qty = _to_float(filled_qty, 0.0)
        axis_price = self._axis_price_from_actual(order_id, actual_price)
        if not 0 < qty < float("inf") or not 0 < axis_price < 1:
            return
        seen.add(seen_key)
        stats = self._fill_stats.setdefault(order_id, {"qty": 0.0, "notional": 0.0})
        stats["qty"] += qty
        stats["notional"] += qty * axis_price
        avg_price = stats["notional"] / stats["qty"] if stats["qty"] > 0 else 0.0
        original_qty = _to_float(self._orders.get(order_id, {}).get("qty_coin"), 0.0)
        status = "FILLED" if original_qty > 0 and stats["qty"] + 1e-9 >= original_qty else "PENDING"
        snapshot = self._snapshots.get(order_id) or {}
        if snapshot.get("status") in FINAL_ORDER_STATUSES:
            confirmed_qty = _to_float(snapshot.get("filled_coin"), 0.0)
            if (snapshot.get("quantity_reported") is not False and confirmed_qty > 0
                    and abs(stats["qty"] - confirmed_qty) <= 1e-9 * confirmed_qty):
                status = snapshot["status"]
            elif status != "FILLED" or confirmed_qty > 0 or snapshot.get("status") != "FILLED":
                return
        self._update_snapshot(
            order_id,
            status=status,
            avg_price=avg_price,
            filled_order_qty=stats["qty"],
            execution_identity=execution_identity,
            raw_status=raw_status,
            terminal_reason=_extract_terminal_reason_text(payload),
        )

    def _normalize_polymarket_order_status(
        self,
        payload: Dict[str, Any],
        filled_qty: float,
        original_qty: float,
    ) -> str:
        event_type = str(payload.get("type") or "").strip().upper()
        raw_status = str(payload.get("status") or "").strip().upper()
        if original_qty > 0 and filled_qty + 1e-9 >= original_qty:
            return "FILLED"
        if event_type == "CANCELLATION" or raw_status in {"CANCELED", "CANCELLED", "EXPIRED", "CANCELED_MARKET_RESOLVED"}:
            return "CANCELLED"
        if raw_status in {"REJECTED", "INVALID", "FAILED"}:
            return "FAILED"
        if raw_status in {"FILLED", "COMPLETED", "EXECUTED", "CLOSED"}:
            return "FILLED"
        if event_type in {"PLACEMENT", "UPDATE"} or raw_status in {"", "OPEN", "NEW", "LIVE", "PENDING", "MATCHED"}:
            return "PENDING"
        return "UNKNOWN"

    def _axis_price_from_actual(self, order_id: str, actual_price: Any) -> float:
        record = self._orders.get(order_id) or {}
        price = _to_float(actual_price, 0.0)
        if not 0 < price < 1:
            return 0.0
        actual_token_id = str(record.get("actual_token_id") or "").strip()
        opposite_token_id = str(record.get("opposite_token_id") or "").strip()
        if actual_token_id and opposite_token_id and actual_token_id == opposite_token_id:
            price = 1.0 - price
        return price


class Grid02OrderWsHub:
    def __init__(self):
        self._lock = asyncio.Lock()
        self._streams: Dict[Tuple[str, str], _Grid02OrderStreamBase] = {}

    def _build_key(self, ctx: Dict[str, Any]) -> Tuple[str, str]:
        return (
            str(ctx.get("exchange") or "").strip().lower(),
            str(ctx.get("account") or "").strip(),
        )

    def _build_stream(self, key: Tuple[str, str], ctx: Dict[str, Any]) -> _Grid02OrderStreamBase:
        exchange = key[0]
        if exchange == "polymarket":
            return _PolymarketOrderStream(key, ctx)
        raise Exception(fi18n('ui.backend.text.grid02_order_ws_build_stream_001', {'p0': str(exchange)}))

    async def watch_order(self, task_id: str, ctx: Dict[str, Any], order_meta: Dict[str, Any]) -> None:
        try:
            key = self._build_key(ctx)
            stream = await self._get_or_create_stream(key, ctx)
            with contextlib.suppress(*SUPPRESSED_INTERNAL_EXCEPTIONS):
                await stream.watch_order(task_id, ctx, order_meta)
        except Exception as exc:
            _safe_log_task(task_id, fi18n('ui.backend.text.grid01_order_ws_watch_order_001', {'p0': str(ctx.get('exchange')), 'p1': str(ctx.get('account') or '-'), 'p2': str(exc)}))

    async def drop_order(self, task_id: str, ctx: Dict[str, Any], order_meta: Dict[str, Any]) -> None:
        try:
            key = self._build_key(ctx)
        except Exception:
            return
        async with self._lock:
            stream = self._streams.get(key)
        if stream is None:
            return
        with contextlib.suppress(*SUPPRESSED_INTERNAL_EXCEPTIONS):
            await stream.drop_order(task_id, order_meta)

    async def get_snapshot(self, task_id: str, ctx: Dict[str, Any], order_meta: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        try:
            key = self._build_key(ctx)
        except Exception:
            return None
        async with self._lock:
            stream = self._streams.get(key)
        if stream is None:
            return None
        try:
            return stream.get_snapshot(order_meta)
        except Exception as exc:
            _safe_log_task(task_id, fi18n('ui.backend.text.grid01_order_ws_get_snapshot_001', {'p0': str(ctx.get('exchange')), 'p1': str(ctx.get('account') or '-'), 'p2': str(exc)}))
            return None

    async def release_task(self, task_id: str) -> None:
        async with self._lock:
            items = list(self._streams.items())
        to_remove = []
        for key, stream in items:
            try:
                should_remove = await stream.release_task(task_id)
            except (Exception, asyncio.CancelledError):
                with contextlib.suppress(*SUPPRESSED_INTERNAL_EXCEPTIONS):
                    await stream.stop()
                should_remove = True
            if should_remove:
                to_remove.append(key)
        if not to_remove:
            return
        async with self._lock:
            for key in to_remove:
                self._streams.pop(key, None)

    async def _get_or_create_stream(
        self,
        key: Tuple[str, str],
        ctx: Dict[str, Any],
    ) -> _Grid02OrderStreamBase:
        async with self._lock:
            stream = self._streams.get(key)
            if stream is None:
                stream = self._build_stream(key, ctx)
                self._streams[key] = stream
        return stream


grid02_order_ws_hub = Grid02OrderWsHub()
