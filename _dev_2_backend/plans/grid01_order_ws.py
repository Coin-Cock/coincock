
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
import base64
import contextlib
import hashlib
import hmac
import importlib
import json
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Set, Tuple

from exchanges.quantity import driver_to_coin_quantity
from exchanges.utils import dlog
from plans.grid_order_stream import (
    FINAL_ORDER_STATUSES,
    GridOrderStream,
    PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS,
    SUPPRESSED_INTERNAL_EXCEPTIONS,
    _await_quietly,
    _cancel_background_task,
    _normalize_execution_identity,
    _now_ms,
    _open_websocket,
    _safe_json_loads,
    _to_float,
)


PRIVATE_WS_HANDSHAKE_TIMEOUT_SECONDS = 10.0


def _normalize_status_text(
    raw_status: Any,
    *,
    pending: Set[str],
    filled: Set[str],
    cancelled: Set[str],
    failed: Set[str],
) -> str:
    text = str(raw_status or "").strip().lower().replace("-", "_").replace(" ", "_")
    if text in pending:
        return "PENDING"
    if text in filled:
        return "FILLED"
    if text in cancelled:
        return "CANCELLED"
    if text in failed:
        return "FAILED"
    return "UNKNOWN"


def _extract_execution_identity(*payloads: Any) -> str:
    candidate_keys = (
        "execution_identity",
        "takerOrMaker",
        "taker_or_maker",
        "liquidity",
        "liquidityRole",
        "liquidity_role",
        "tradeRole",
        "trade_role",
        "role",
        "execType",
        "exec_type",
        "isMaker",
        "is_maker",
        "m",
    )
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        for key in candidate_keys:
            if key not in payload:
                continue
            execution_identity = _normalize_execution_identity(payload.get(key))
            if execution_identity:
                return execution_identity
    return ""


def _extract_terminal_reason_text(*payloads: Any) -> str:
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        cancel_reason_desc = str(
            payload.get("cancelReasonDesc")
            or payload.get("cancel_reason_desc")
            or payload.get("cancelSourceReason")
            or payload.get("cancel_source_reason")
            or ""
        ).strip()
        if cancel_reason_desc:
            return cancel_reason_desc

        cancel_source = str(payload.get("cancelSource") or payload.get("cancel_source") or "").strip()
        if cancel_source == "31":
            return "31:post_only_will_take_liquidity"
        if cancel_source:
            return f"cancel:{cancel_source}"

    candidate_keys = (
        "finish_as",
        "finishAs",
        "cancelReason",
        "cancelReasonDesc",
        "cancel_reason_desc",
        "cancelSource",
        "cancel_source",
        "cancel_reason",
        "rejectReason",
        "reject_reason",
        "reason",
        "reasonMsg",
        "reason_msg",
        "error",
        "errorMsg",
        "error_msg",
        "message",
        "msg",
        "statusMessage",
        "status_message",
        "cancelType",
        "cancel_type",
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
        dlog("GRID01-WS", msg)
    except Exception:
        pass


def _grid01_log_tag(task_id: str) -> str:
    return f"GRID01-{str(task_id or '')}"


def _safe_log_task(task_id: str, msg: str) -> None:
    try:
        dlog(_grid01_log_tag(task_id), msg)
    except Exception:
        pass


class _Grid01OrderStreamBase(GridOrderStream):
    log_scope = "grid01_ws"
    run_forever_log_key = "plans_grid01_order_ws.run_forever_01"
    mark_connected_log_key = "plans_grid01_order_ws.mark_connected_01"
    mark_rest_fallback_log_key = "plans_grid01_order_ws.mark_rest_fallback_01"
    log_task = staticmethod(_safe_log_task)
    log_stream = staticmethod(_log_ws)
    log_tag = staticmethod(_grid01_log_tag)

    def __init__(self, key: Tuple[str, str, bool], ctx: Dict[str, Any]):
        super().__init__(key, ctx)
        adapter = ctx["adapter"]
        self.api_key = str(getattr(adapter, "api_key", "") or "").strip()
        self.secret_key = str(getattr(adapter, "secret_key", "") or "").strip()
        self.password = str(getattr(adapter, "password", "") or "").strip()
        self.is_demo = bool(getattr(adapter, "is_demo", False))
        self.is_testnet = bool(getattr(adapter, "is_testnet", False))

    def _market_order_record(self, ctx, order_meta):
        return {"adapter": ctx.get("adapter"), "market_info": ctx.get("market_info")}

    def _reported_quantity(self, record, filled_order_qty):
        return driver_to_coin_quantity(
            record.get("adapter"), filled_order_qty, market_info=record.get("market_info"),
        )

    async def _monitor_sdk_connection(self, is_connected) -> None:
        while not self._stop_event.is_set():
            if not is_connected():
                raise ConnectionError(log_message("plans_grid01_order_ws.sdk_connection_closed"))
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=1.0)
            except TimeoutError:
                continue


class _BinanceOrderStream(_Grid01OrderStreamBase):
    stream_name = "binance"

    def __init__(self, key: Tuple[str, str, bool], ctx: Dict[str, Any]):
        super().__init__(key, ctx)
        self._listen_key = ""
        self._ws = None
        self._keepalive_task: Optional[asyncio.Task] = None

    async def _request_stop(self) -> None:
        listen_key = self._listen_key
        self._listen_key = ""
        keepalive = self._keepalive_task
        self._keepalive_task = None
        if keepalive:
            await _cancel_background_task(keepalive)
        ws = self._ws
        self._ws = None
        if ws is not None:
            await _await_quietly(ws.close(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)
        if listen_key:
            with contextlib.suppress(*SUPPRESSED_INTERNAL_EXCEPTIONS):
                await self._binance_listen_key_request("DELETE", listen_key)

    async def _run_once(self) -> None:
        self._listen_key = await self._binance_listen_key_request("POST")
        ws_url = f"{self._binance_stream_base_url()}/ws/{self._listen_key}"
        self._ws = await _open_websocket(ws_url)
        self._keepalive_task = asyncio.create_task(self._keepalive_listen_key(), name=f"grid01_bn_keepalive_{self.account}")
        try:
            self._mark_connected()
            while not self._stop_event.is_set():
                raw_message = await self._ws.recv()
                message = _safe_json_loads(raw_message)
                if not isinstance(message, dict):
                    continue
                if str(message.get("e") or "").strip().upper() == "ORDER_TRADE_UPDATE":
                    payload = message.get("o") or {}
                    self._update_snapshot(
                        str(payload.get("i") or ""),
                        status=_normalize_status_text(
                            payload.get("X"),
                            pending={"new", "partially_filled"},
                            filled={"filled"},
                            cancelled={"canceled", "expired", "expired_in_match"},
                            failed={"rejected"},
                        ),
                        avg_price=payload.get("ap"),
                        filled_order_qty=payload.get("z"),
                        execution_identity=_extract_execution_identity(payload),
                        raw_status=payload.get("X"),
                        terminal_reason=(
                            f"expiry:{payload['er']}" if payload.get("er") and str(payload["er"]) != "0"
                            else _extract_terminal_reason_text(payload)
                        ),
                    )
                elif str(message.get("e") or "").strip().lower() == "listenkeyexpired":
                    raise Exception(fi18n('ui.backend.text.grid01_order_ws_run_once_001'))
        finally:
            await _await_quietly(self._request_stop(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    async def _keepalive_listen_key(self) -> None:
        while not self._stop_event.is_set():
            await asyncio.sleep(50 * 60)
            if self._stop_event.is_set() or not self._listen_key:
                return
            await self._binance_listen_key_request("PUT", self._listen_key)

    def _binance_stream_base_url(self) -> str:
        constants_mod = importlib.import_module("binance_common.constants")
        if self.is_testnet:
            return constants_mod.DERIVATIVES_TRADING_USDS_FUTURES_WS_STREAMS_TESTNET_URL.rstrip("/")
        return constants_mod.DERIVATIVES_TRADING_USDS_FUTURES_WS_STREAMS_PROD_URL.rstrip("/")

    def _binance_rest_base_url(self) -> str:
        constants_mod = importlib.import_module("binance_common.constants")
        if self.is_testnet:
            return constants_mod.DERIVATIVES_TRADING_USDS_FUTURES_REST_API_TESTNET_URL.rstrip("/")
        return constants_mod.DERIVATIVES_TRADING_USDS_FUTURES_REST_API_PROD_URL.rstrip("/")

    async def _binance_listen_key_request(self, method: str, listen_key: str = ""):
        url = f"{self._binance_rest_base_url()}/fapi/v1/listenKey"
        headers = {"X-MBX-APIKEY": self.api_key}
        body = {}
        if listen_key:
            body["listenKey"] = listen_key

        def _do_request():
            data_bytes = urllib.parse.urlencode(body).encode("utf-8") if body else None
            request = urllib.request.Request(url, data=data_bytes, method=method.upper())
            for header_key, header_value in headers.items():
                request.add_header(header_key, header_value)
            request.add_header("Content-Type", "application/x-www-form-urlencoded")
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.loads(response.read().decode("utf-8"))

        result = await asyncio.to_thread(_do_request)
        if method.upper() == "POST":
            listen_key_text = str((result or {}).get("listenKey") or "").strip()
            if not listen_key_text:
                raise Exception(fi18n('ui.backend.text.grid01_order_ws_binance_listen_key_request_001'))
            return listen_key_text
        return result


class _BybitOrderStream(_Grid01OrderStreamBase):
    stream_name = "bybit"

    def __init__(self, key: Tuple[str, str, bool], ctx: Dict[str, Any]):
        super().__init__(key, ctx)
        self._client = None

    def _library_logger_names(self) -> Tuple[str, ...]:
        return ("pybit._websocket_stream", "websocket")

    async def _request_stop(self) -> None:
        client = self._client
        self._client = None
        if client is not None:
            await _await_quietly(asyncio.to_thread(client.exit), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    async def _run_once(self) -> None:
        self._client = await asyncio.to_thread(self._build_client)
        try:
            self._mark_connected()
            await self._monitor_sdk_connection(self._client.is_connected)
        finally:
            await _await_quietly(self._request_stop(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    def _build_client(self):
        module = importlib.import_module("pybit.unified_trading")
        client = module.WebSocket(
            channel_type="private",
            testnet=False,
            demo=self.is_demo,
            api_key=self.api_key,
            api_secret=self.secret_key,
            restart_on_error=False,
        )
        client.order_stream(self._on_thread_message)
        return client

    def _on_thread_message(self, message: Any) -> None:
        if self._loop.is_closed():
            return
        self._loop.call_soon_threadsafe(self._handle_message, message)

    def _handle_message(self, message: Any) -> None:
        if not isinstance(message, dict):
            return
        rows = message.get("data")
        if isinstance(rows, dict):
            rows = [rows]
        if not isinstance(rows, list):
            return
        for row in rows:
            if not isinstance(row, dict):
                continue
            self._update_snapshot(
                str(row.get("orderId") or row.get("id") or ""),
                status=_normalize_status_text(
                    row.get("orderStatus") or row.get("status"),
                    pending={"new", "created", "partiallyfilled", "partially_filled"},
                    filled={"filled"},
                    cancelled={"cancelled", "canceled", "deactivated", "partiallyfilledcanceled"},
                    failed={"rejected"},
                ),
                avg_price=row.get("avgPrice"),
                filled_order_qty=row.get("cumExecQty", row.get("cumFilledQty")),
                execution_identity=_extract_execution_identity(row),
                raw_status=row.get("orderStatus") or row.get("status"),
                terminal_reason=_extract_terminal_reason_text(row),
            )


class _OKXOrderStream(_Grid01OrderStreamBase):
    stream_name = "okx"

    def __init__(self, key: Tuple[str, str, bool], ctx: Dict[str, Any]):
        super().__init__(key, ctx)
        self._ws = None

    async def _request_stop(self) -> None:
        ws = self._ws
        self._ws = None
        if ws is not None:
            await _await_quietly(ws.close(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    async def _run_once(self) -> None:
        self._ws = await _open_websocket(self._okx_ws_url())
        try:
            login_payload = self._build_okx_login_payload()
            await self._ws.send(login_payload)
            await asyncio.wait_for(self._wait_okx_event("login"), timeout=PRIVATE_WS_HANDSHAKE_TIMEOUT_SECONDS)
            await self._ws.send(json.dumps({"op": "subscribe", "args": [{"channel": "orders", "instType": "ANY"}]}))
            await asyncio.wait_for(self._wait_okx_event("subscribe"), timeout=PRIVATE_WS_HANDSHAKE_TIMEOUT_SECONDS)
            self._mark_connected()
            while not self._stop_event.is_set():
                raw_message = await self._ws.recv()
                message = _safe_json_loads(raw_message)
                if not isinstance(message, dict):
                    continue
                rows = message.get("data")
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    self._update_snapshot(
                        str(row.get("ordId") or row.get("algoId") or ""),
                        status=_normalize_status_text(
                            row.get("state") or row.get("status"),
                            pending={"live", "open", "partially_filled"},
                            filled={"filled"},
                            cancelled={"canceled", "cancelled", "mmp_canceled"},
                            failed={"rejected", "order_failed"},
                        ),
                        avg_price=row.get("avgPx"),
                        filled_order_qty=row.get("accFillSz"),
                        execution_identity=_extract_execution_identity(row),
                        raw_status=row.get("state") or row.get("status"),
                        terminal_reason=_extract_terminal_reason_text(row),
                    )
        finally:
            await _await_quietly(self._request_stop(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    async def _wait_okx_event(self, event_name: str) -> None:
        while not self._stop_event.is_set():
            raw_message = await self._ws.recv()
            message = _safe_json_loads(raw_message)
            if not isinstance(message, dict):
                continue
            current_event = str(message.get("event") or "").strip().lower()
            if current_event == "error":
                raise Exception(message.get("msg") or message)
            if current_event == str(event_name or "").strip().lower():
                code = str(message.get("code") or "0").strip()
                if code not in {"", "0"}:
                    raise Exception(message.get("msg") or message)
                return
            rows = message.get("data")
            if isinstance(rows, list):
                for row in rows:
                    if isinstance(row, dict):
                        self._update_snapshot(
                            str(row.get("ordId") or row.get("algoId") or ""),
                            status=_normalize_status_text(
                                row.get("state") or row.get("status"),
                                pending={"live", "open", "partially_filled"},
                                filled={"filled"},
                                cancelled={"canceled", "cancelled", "mmp_canceled"},
                                failed={"rejected", "order_failed"},
                            ),
                            avg_price=row.get("avgPx"),
                            filled_order_qty=row.get("accFillSz"),
                            execution_identity=_extract_execution_identity(row),
                            raw_status=row.get("state") or row.get("status"),
                            terminal_reason=_extract_terminal_reason_text(row),
                        )

    def _okx_ws_url(self) -> str:
        if self.is_demo:
            return "wss://wspap.okx.com/ws/v5/private?brokerId=9999"
        return "wss://ws.okx.com/ws/v5/private"

    def _build_okx_login_payload(self) -> str:
        ws_utils = importlib.import_module("okx.websocket.WsUtils")
        return ws_utils.initLoginParams(
            useServerTime=False,
            apiKey=self.api_key,
            passphrase=self.password,
            secretKey=self.secret_key,
        )


class _GateOrderStream(_Grid01OrderStreamBase):
    stream_name = "gateio"

    def __init__(self, key: Tuple[str, str, bool], ctx: Dict[str, Any]):
        super().__init__(key, ctx)
        self._user_id = ""
        self._user_ready_event = asyncio.Event()
        self._ws = None
        self._ping_task: Optional[asyncio.Task] = None

    async def _after_watch(self, task_id: str, ctx: Dict[str, Any], order_meta: Dict[str, Any]) -> None:
        if self._user_id:
            return
        order = None
        adapter = ctx.get("adapter")
        symbol = ctx.get("full_symbol")
        order_id = order_meta.get("order_id")
        if adapter is None or not symbol or not order_id:
            return
        try:
            if hasattr(adapter, "fetch_order"):
                order = await adapter.fetch_order(order_id, symbol)
            elif getattr(adapter, "client", None) is not None:
                order = await adapter.client.fetch_order(order_id, symbol)
        except Exception:
            order = None
        info = (order or {}).get("info") or {}
        user_id = str(info.get("user") or "").strip()
        if user_id:
            self._user_id = user_id
            self._user_ready_event.set()

    async def _request_stop(self) -> None:
        ping_task = self._ping_task
        self._ping_task = None
        if ping_task:
            await _cancel_background_task(ping_task)
        ws = self._ws
        self._ws = None
        if ws is not None:
            await _await_quietly(ws.close(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    async def _run_once(self) -> None:
        if not self._user_id:
            self._ready_event.set()
            await self._user_ready_event.wait()
        headers = {"X-Gate-Size-Decimal": "1"}
        self._ws = await _open_websocket(self._gate_ws_url(), headers=headers)
        try:
            await self._gate_subscribe("futures.orders", [self._user_id, "!all"])
            self._ping_task = asyncio.create_task(self._gate_ping_loop(), name=f"grid01_gate_ping_{self.account}")
            self._mark_connected()
            while not self._stop_event.is_set():
                raw_message = await self._ws.recv()
                message = _safe_json_loads(raw_message)
                if not isinstance(message, dict):
                    continue
                error = message.get("error")
                if isinstance(error, dict) and error:
                    raise Exception(error.get("message") or error)
                if str(message.get("channel") or "").strip() != "futures.orders":
                    continue
                payload = message.get("result")
                if payload is None:
                    payload = message.get("data")
                if isinstance(payload, dict):
                    payload = [payload]
                if not isinstance(payload, list):
                    continue
                for row in payload:
                    if not isinstance(row, dict):
                        continue
                    filled_qty = None
                    if row.get("size") not in (None, "") and row.get("left") not in (None, ""):
                        filled_qty = max(
                            abs(_to_float(row["size"], float("nan"))) - abs(_to_float(row["left"], float("nan"))), 0.0,
                        )
                    raw_status = str(row.get("status") or "").strip().lower()
                    finish_as = str(row.get("finish_as") or "").strip().lower()
                    status = "UNKNOWN"
                    if raw_status == "open":
                        status = "PENDING"
                    elif raw_status == "finished":
                        if finish_as == "filled":
                            status = "FILLED"
                        elif finish_as in {"cancelled", "canceled", "ioc", "expired", "stp"}:
                            status = "CANCELLED"
                        elif finish_as in {"failed", "rejected"}:
                            status = "FAILED"
                    self._update_snapshot(
                        str(row.get("id") or ""),
                        status=status,
                        avg_price=row.get("fill_price"),
                        filled_order_qty=filled_qty,
                        execution_identity=_extract_execution_identity(row),
                        raw_status=row.get("status"),
                        terminal_reason=_extract_terminal_reason_text(row) or finish_as,
                    )
        finally:
            await _await_quietly(self._request_stop(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    async def _gate_ping_loop(self) -> None:
        while not self._stop_event.is_set():
            await asyncio.sleep(10)
            if self._stop_event.is_set() or self._ws is None:
                return
            with contextlib.suppress(*SUPPRESSED_INTERNAL_EXCEPTIONS):
                await self._ws.send(json.dumps({"time": int(time.time()), "channel": "futures.ping"}))

    async def _gate_subscribe(self, channel: str, payload: Any) -> None:
        current_time = int(time.time())
        message = f"channel={channel}&event=subscribe&time={current_time}"
        signature = hmac.new(
            self.secret_key.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha512,
        ).hexdigest()
        body = {
            "time": current_time,
            "channel": channel,
            "event": "subscribe",
            "payload": payload,
            "auth": {
                "method": "api_key",
                "KEY": self.api_key,
                "SIGN": signature,
            },
        }
        await self._ws.send(json.dumps(body))

    def _gate_ws_url(self) -> str:
        if self.is_demo:
            return "wss://ws-testnet.gate.com/v4/ws/futures/usdt"
        return "wss://fx-ws.gateio.ws/v4/ws/usdt"


class _BitgetOrderStream(_Grid01OrderStreamBase):
    stream_name = "bitget"

    def __init__(self, key: Tuple[str, str, bool], ctx: Dict[str, Any]):
        super().__init__(key, ctx)
        self._ws = None
        self._ping_task: Optional[asyncio.Task] = None

    async def _request_stop(self) -> None:
        ping_task = self._ping_task
        self._ping_task = None
        if ping_task:
            await _cancel_background_task(ping_task)
        ws = self._ws
        self._ws = None
        if ws is not None:
            await _await_quietly(ws.close(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    def get_snapshot(self, order_meta: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        snapshot = super().get_snapshot(order_meta)
        if snapshot is not None:
            return snapshot

        order_id = str((order_meta or {}).get("order_id") or "").strip()
        if not order_id:
            return None

        seed_snapshot = self._snapshots.get(order_id)
        if not isinstance(seed_snapshot, dict):
            return None
        if str(seed_snapshot.get("source") or "").strip().upper() != "SEED":
            return None
        if str(seed_snapshot.get("status") or "").strip().upper() in FINAL_ORDER_STATUSES:
            return dict(seed_snapshot)
        if not self._is_live:
            return None
        if seed_snapshot.get("connection_generation") != self._connection_generation:
            return None

        # Bitget private WS does not reliably replay orders opened before subscription.
        # GRID01 places its initial batch before registering listeners, leaving only SEED snapshots for these orders.
        # Expiring SEED after 2.5 seconds would force individual REST detail requests during polling and settlement.
        # This delays batch cancellation after a manual stop.
        fallback_snapshot = dict(seed_snapshot)
        fallback_snapshot["source"] = "WS-SEED"
        fallback_snapshot["raw_status"] = str(
            fallback_snapshot.get("raw_status") or fallback_snapshot.get("status") or "live"
        ).strip()
        fallback_snapshot["updated_at"] = _now_ms()
        return fallback_snapshot

    async def _run_once(self) -> None:
        ws_url = "wss://wspap.bitget.com/v2/ws/private" if self.is_demo else "wss://ws.bitget.com/v2/ws/private"
        headers = {"paptrading": "1"} if self.is_demo else None
        self._ws = await _open_websocket(ws_url, headers=headers)
        try:
            await self._ws.send(json.dumps(self._bitget_login_payload()))
            await asyncio.wait_for(self._wait_bitget_login(), timeout=PRIVATE_WS_HANDSHAKE_TIMEOUT_SECONDS)
            await self._ws.send(
                json.dumps(
                    {
                        "op": "subscribe",
                        "args": [
                            {
                                "instType": "USDT-FUTURES",
                                "channel": "orders",
                                "instId": "default",
                            }
                        ],
                    }
                )
            )
            self._ping_task = asyncio.create_task(self._bitget_ping_loop(), name=f"grid01_bitget_ping_{self.account}")
            self._mark_connected()
            while not self._stop_event.is_set():
                raw_message = await self._ws.recv()
                if raw_message == "pong":
                    continue
                message = _safe_json_loads(raw_message)
                if not isinstance(message, dict):
                    continue
                if str(message.get("event") or "").strip().lower() == "error":
                    raise Exception(message.get("msg") or message)
                arg = message.get("arg") or {}
                if str(arg.get("channel") or "").strip() != "orders":
                    continue
                rows = message.get("data")
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    self._update_snapshot(
                        str(row.get("orderId") or row.get("clientOid") or ""),
                        status=_normalize_status_text(
                            row.get("status"),
                            pending={"live", "partially_filled"},
                            filled={"filled"},
                            cancelled={"canceled", "cancelled"},
                            failed={"rejected", "failed"},
                        ),
                        avg_price=row.get("priceAvg"),
                        filled_order_qty=row.get("accBaseVolume", row.get("baseVolume")),
                        execution_identity=_extract_execution_identity(row),
                        raw_status=row.get("status"),
                        terminal_reason=_extract_terminal_reason_text(row),
                    )
        finally:
            await _await_quietly(self._request_stop(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    async def _wait_bitget_login(self) -> None:
        while not self._stop_event.is_set():
            raw_message = await self._ws.recv()
            if raw_message == "pong":
                continue
            message = _safe_json_loads(raw_message)
            if not isinstance(message, dict):
                continue
            event = str(message.get("event") or "").strip().lower()
            if event == "login":
                code = str(message.get("code") or "").strip()
                if code not in {"", "0"}:
                    raise Exception(message.get("msg") or message)
                return
            if event == "error":
                raise Exception(message.get("msg") or message)

    async def _bitget_ping_loop(self) -> None:
        while not self._stop_event.is_set():
            await asyncio.sleep(25)
            if self._stop_event.is_set() or self._ws is None:
                return
            with contextlib.suppress(*SUPPRESSED_INTERNAL_EXCEPTIONS):
                await self._ws.send("ping")

    def _bitget_login_payload(self) -> Dict[str, Any]:
        timestamp = str(int(time.time()))
        message = f"{timestamp}GET/user/verify"
        sign = base64.b64encode(
            hmac.new(
                self.secret_key.encode("utf-8"),
                message.encode("utf-8"),
                hashlib.sha256,
            ).digest()
        ).decode("utf-8")
        return {
            "op": "login",
            "args": [
                {
                    "apiKey": self.api_key,
                    "passphrase": self.password,
                    "timestamp": timestamp,
                    "sign": sign,
                }
            ],
        }


class _HyperliquidOrderStream(_Grid01OrderStreamBase):
    stream_name = "hyperliquid"

    def __init__(self, key: Tuple[str, str, bool], ctx: Dict[str, Any]):
        super().__init__(key, ctx)
        self._info = None
        self._subscription_ids: Dict[str, int] = {}
        self._fill_stats: Dict[str, Dict[str, float]] = {}
        self._fill_seen: Dict[str, Set[str]] = {}

    async def _request_stop(self) -> None:
        info = self._info
        self._info = None
        if info is not None:
            await _await_quietly(asyncio.to_thread(info.disconnect_websocket), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    def _after_forget_order(self, order_id: str) -> None:
        self._fill_stats.pop(order_id, None)
        self._fill_seen.pop(order_id, None)

    async def _run_once(self) -> None:
        info_mod = importlib.import_module("hyperliquid.info")
        constants_mod = importlib.import_module("hyperliquid.utils.constants")
        hip3_registry_mod = importlib.import_module("exchanges.futures.hyperliquid.hip3_registry")
        base_url = constants_mod.TESTNET_API_URL if self.is_demo else constants_mod.MAINNET_API_URL
        network_key = "testnet" if self.is_demo else "mainnet"
        perp_dexes = hip3_registry_mod.hyperliquid_hip3_registry.get_network_dexes(network_key)
        self._info = info_mod.Info(
            base_url,
            False,
            meta={"universe": []},
            spot_meta={"universe": [], "tokens": []},
            perp_dexs=perp_dexes,
        )
        user_address = self._resolve_hyperliquid_user_address()
        self._subscription_ids["orderUpdates"] = self._info.subscribe(
            {"type": "orderUpdates", "user": user_address},
            self._on_order_updates,
        )
        self._subscription_ids["userFills"] = self._info.subscribe(
            {"type": "userFills", "user": user_address},
            self._on_user_fills,
        )
        try:
            self._mark_connected()
            await self._monitor_sdk_connection(self._info.ws_manager.is_alive)
        finally:
            await _await_quietly(self._request_stop(), timeout=PRIVATE_WS_CLEANUP_TIMEOUT_SECONDS)

    def _resolve_hyperliquid_user_address(self) -> str:
        wallet_address = str(self.api_key or "").strip()
        if wallet_address:
            return wallet_address
        if not self.secret_key:
            raise Exception(fi18n('ui.backend.text.grid01_order_ws_resolve_hyperliquid_user_address_001'))
        eth_account_mod = importlib.import_module("eth_account")
        private_key = self.secret_key
        if str(private_key).lower().startswith("0x"):
            private_key = str(private_key)[2:]
        return eth_account_mod.Account.from_key(private_key).address

    def _on_order_updates(self, message: Any) -> None:
        if self._loop.is_closed():
            return
        self._loop.call_soon_threadsafe(self._handle_order_updates, message)

    def _on_user_fills(self, message: Any) -> None:
        if self._loop.is_closed():
            return
        self._loop.call_soon_threadsafe(self._handle_user_fills, message)

    def _handle_order_updates(self, message: Any) -> None:
        if not isinstance(message, dict):
            return
        rows = message.get("data")
        if isinstance(rows, dict):
            rows = rows.get("orderUpdates") or rows.get("orders") or [rows]
        if not isinstance(rows, list):
            return
        for row in rows:
            if not isinstance(row, dict):
                continue
            entry = row.get("order") or row.get("resting") or row.get("filled") or row
            if not isinstance(entry, dict):
                continue
            order_id = str(entry.get("oid") or "")
            if not order_id:
                continue
            raw_status = row.get("status") or row.get("ccxtStatus")
            avg_price = entry.get("avgPx")
            filled_qty = None
            if "totalSz" in entry:
                filled_qty = entry.get("totalSz")
            elif entry.get("origSz") not in (None, "") and entry.get("sz") not in (None, ""):
                filled_qty = max(_to_float(entry.get("origSz"), float("nan")) - _to_float(entry.get("sz"), float("nan")), 0.0)

            if isinstance(raw_status, dict):
                raw_status_keys = {str(key or "").strip().lower() for key in raw_status.keys()}
                if "filled" in raw_status_keys:
                    filled_payload = raw_status.get("filled") or {}
                    raw_status = "filled"
                    if isinstance(filled_payload, dict):
                        payload_qty = _to_float(filled_payload.get("totalSz"), 0.0)
                        if payload_qty > 0:
                            avg_price = filled_payload.get("avgPx") or (
                                avg_price if payload_qty == _to_float(filled_qty, 0.0) else None
                            )
                            filled_qty = payload_qty
                elif raw_status_keys & {"canceled", "cancelled", "margincanceled"}:
                    raw_status = "canceled"
                elif "rejected" in raw_status_keys:
                    raw_status = "rejected"
                else:
                    raw_status = "open"
            elif raw_status is None and "resting" in row:
                raw_status = "open"
            elif raw_status is None and "filled" in row:
                raw_status = "filled"

            self._update_snapshot(
                order_id,
                status=_normalize_status_text(
                    raw_status,
                    pending={"open", "triggered", "resting"},
                    filled={"filled"},
                    cancelled={"canceled", "cancelled", "margincanceled", "ioccancelrejected"},
                    failed={"rejected"},
                ),
                avg_price=avg_price,
                filled_order_qty=filled_qty,
                execution_identity=_extract_execution_identity(row, entry),
                raw_status=raw_status,
                terminal_reason=_extract_terminal_reason_text(row, entry),
            )

    def _handle_user_fills(self, message: Any) -> None:
        if not isinstance(message, dict):
            return
        payload = message.get("data") or {}
        fills = payload.get("fills")
        if not isinstance(fills, list):
            return
        for fill in fills:
            if not isinstance(fill, dict):
                continue
            order_id = str(fill.get("oid") or "")
            if not order_id or order_id not in self._orders:
                continue
            fill_key = str(fill.get("hash") or fill.get("tid") or f"{order_id}:{fill.get('time')}:{fill.get('px')}:{fill.get('sz')}")
            seen = self._fill_seen.setdefault(order_id, set())
            if fill_key in seen:
                continue
            qty = _to_float(fill.get("sz"), 0.0)
            price = _to_float(fill.get("px"), 0.0)
            if not 0 < qty < float("inf") or not 0 < price < float("inf"):
                continue
            seen.add(fill_key)
            stats = self._fill_stats.setdefault(order_id, {"qty": 0.0, "notional": 0.0})
            stats["qty"] += qty
            stats["notional"] += qty * price
            avg_price = stats["notional"] / stats["qty"] if stats["qty"] > 0 else 0.0
            snapshot = self._snapshots.get(order_id) or {}
            current_status = str(snapshot.get("status") or "PENDING").upper()
            if current_status in FINAL_ORDER_STATUSES:
                confirmed_qty = _to_float(snapshot.get("filled_coin"), 0.0)
                if (snapshot.get("quantity_reported") is False or confirmed_qty <= 0
                        or abs(stats["qty"] - confirmed_qty) > 1e-9 * confirmed_qty):
                    continue
            if current_status not in FINAL_ORDER_STATUSES:
                current_status = "PENDING"
            self._update_snapshot(
                order_id,
                status=current_status,
                avg_price=avg_price,
                filled_order_qty=stats["qty"],
                execution_identity=_extract_execution_identity(fill),
                raw_status=current_status,
                terminal_reason=_extract_terminal_reason_text(fill),
            )


class Grid01OrderWsHub:
    def __init__(self):
        self._lock = asyncio.Lock()
        self._streams: Dict[Tuple[str, str, bool], _Grid01OrderStreamBase] = {}

    def _build_key(self, ctx: Dict[str, Any]) -> Tuple[str, str, bool]:
        adapter = ctx["adapter"]
        return (
            str(ctx.get("exchange") or "").strip().lower(),
            str(ctx.get("account") or "").strip(),
            bool(getattr(adapter, "is_demo", False)),
        )

    def _build_stream(self, key: Tuple[str, str, bool], ctx: Dict[str, Any]) -> _Grid01OrderStreamBase:
        exchange = key[0]
        if exchange == "binance":
            return _BinanceOrderStream(key, ctx)
        if exchange == "bybit":
            return _BybitOrderStream(key, ctx)
        if exchange == "okx":
            return _OKXOrderStream(key, ctx)
        if exchange == "gateio":
            return _GateOrderStream(key, ctx)
        if exchange == "bitget":
            return _BitgetOrderStream(key, ctx)
        if exchange == "hyperliquid":
            return _HyperliquidOrderStream(key, ctx)
        raise Exception(fi18n('ui.backend.text.grid01_order_ws_build_stream_001', {'p0': str(exchange)}))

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
        key: Tuple[str, str, bool],
        ctx: Dict[str, Any],
    ) -> _Grid01OrderStreamBase:
        async with self._lock:
            stream = self._streams.get(key)
            if stream is None:
                stream = self._build_stream(key, ctx)
                self._streams[key] = stream
        return stream


grid01_order_ws_hub = Grid01OrderWsHub()
