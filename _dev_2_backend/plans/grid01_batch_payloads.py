
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
import time
from typing import Any, Dict, List

from exchanges.native_clients.gateio_client import clean_decimal_str
from exchanges.core.order_margin_mode import require_margin_mode


_BYBIT_BATCH_LIMIT_LOCKS: Dict[str, asyncio.Lock] = {}
_BYBIT_BATCH_NEXT_TS: Dict[str, float] = {}


def build_grid01_batch_place_request(
    exchange: str,
    client: Any,
    symbol: str,
    chunk: List[Dict[str, Any]],
    task_id: str,
) -> Dict[str, Any]:
    normalized_exchange = str(exchange or "").strip().lower()

    if normalized_exchange == "binance":
        native_symbol = client._native_symbol(symbol)
        payload = []
        for item in chunk:
            desired = item["desired"]
            order_payload = {
                "symbol": native_symbol,
                "side": str(desired["side"] or "").strip().upper(),
                "type": "LIMIT",
                "quantity": str(item["qty_coin_aligned"]),
                "price": str(item["price"]),
                "timeInForce": "GTX",
                "positionSide": str(desired.get("position_side") or "LONG").strip().upper(),
            }
            if str(desired["action"] or "").strip().upper() == "CLOSE":
                order_payload["reduceOnly"] = True
            payload.append(order_payload)
        return {
            "api": client._ensure_futures_api(),
            "payload": payload,
        }

    if normalized_exchange == "okx":
        inst_id = client._native_inst_id(symbol)
        payload = []
        for item in chunk:
            desired = item["desired"]
            order_payload = {
                "instId": inst_id,
                "tdMode": require_margin_mode(client.margin_mode),
                "side": str(desired["side"] or "").strip().lower(),
                "posSide": str(desired.get("position_side") or "LONG").strip().lower(),
                "ordType": "post_only",
                "sz": str(item["order_qty"]),
                "px": str(item["price"]),
            }
            if str(desired["action"] or "").strip().upper() == "CLOSE":
                order_payload["reduceOnly"] = "true"
            payload.append(order_payload)
        return {
            "api": client._ensure_trade(),
            "payload": payload,
        }

    if normalized_exchange == "bybit":
        native_symbol = client._native_symbol(symbol)
        position_idx_map = {"LONG": 1, "SHORT": 2}
        payload = []
        for item in chunk:
            desired = item["desired"]
            payload.append(
                {
                    "symbol": native_symbol,
                    "side": str(desired["side"] or "").strip().title(),
                    "orderType": "Limit",
                    "qty": str(item["qty_coin_aligned"]),
                    "price": str(item["price"]),
                    "timeInForce": "PostOnly",
                    "reduceOnly": bool(str(desired["action"] or "").strip().upper() == "CLOSE"),
                    "positionIdx": position_idx_map.get(
                        str(desired.get("position_side") or "").strip().upper(),
                        0,
                    ),
                }
            )
        return {
            "session": client._ensure_session(with_auth=True),
            "payload": payload,
        }

    if normalized_exchange == "gateio":
        gate_api = client._ensure_models()
        native_symbol = client._native_symbol(symbol)
        payload = []
        for item in chunk:
            desired = item["desired"]
            side_lower = str(desired["side"] or "").strip().lower()
            payload.append(
                gate_api.FuturesOrder(
                    contract=native_symbol,
                    size=clean_decimal_str(client._signed_contract_size(side_lower, item["order_qty"])),
                    price=clean_decimal_str(item["price"]),
                    tif="poc",
                    reduce_only=bool(str(desired["action"] or "").strip().upper() == "CLOSE"),
                    pos_margin_mode=client.order_margin_mode(),
                    text=client._normalize_client_text(None),
                )
            )
        return {
            "api": client._ensure_futures_api(),
            "settle": client._settle(),
            "payload": payload,
        }

    if normalized_exchange == "bitget":
        native_symbol = client._native_symbol(symbol)
        order_list = []
        client_oid_map: Dict[str, Dict[str, Any]] = {}
        for item in chunk:
            desired = item["desired"]
            side_lower = str(desired["side"] or "").strip().lower()
            reduce_only = bool(str(desired["action"] or "").strip().upper() == "CLOSE")
            hold_side = str(desired.get("position_side") or "").strip().lower()
            native_side = client._swap_native_side(side_lower, hold_side, reduce_only)
            client_oid = f"GRID01_{task_id}_{item['interval']['index']}_{len(client_oid_map)}"
            client_oid_map[client_oid] = item
            order_list.append(
                {
                    "size": str(item["qty_coin_aligned"]),
                    "price": str(item["price"]),
                    "side": native_side,
                    "tradeSide": client._swap_trade_side(side_lower, hold_side, reduce_only),
                    "orderType": "limit",
                    "force": "post_only",
                    "reduceOnly": "YES" if reduce_only else "NO",
                    "clientOid": client_oid,
                }
            )
        return {
            "api": client._ensure_order_api(),
            "payload": {
                "symbol": native_symbol,
                "productType": client._product_type(),
                "marginMode": "crossed",
                "marginCoin": client._margin_coin(),
                "orderList": order_list,
            },
            "client_oid_map": client_oid_map,
        }

    if normalized_exchange == "hyperliquid":
        market = client.market(symbol)
        coin = client._market_coin(market)
        payload = []
        for item in chunk:
            desired = item["desired"]
            payload.append(
                {
                    "coin": coin,
                    "is_buy": str(desired["side"] or "").strip().lower() == "buy",
                    "sz": item["qty_coin_aligned"],
                    "limit_px": item["price"],
                    "order_type": {"limit": {"tif": "Alo"}},
                    "reduce_only": bool(str(desired["action"] or "").strip().upper() == "CLOSE"),
                }
            )
        return {
            "api": client._ensure_exchange(),
            "payload": payload,
        }

    raise Exception(fi18n('ui.backend.text.grid01_batch_payloads_build_grid01_batch_place_request_002', {'p0': str(exchange or fi18n('ui.backend.text.grid01_batch_payloads_build_grid01_batch_place_request_001'))}))


def build_grid01_batch_cancel_request(
    exchange: str,
    client: Any,
    symbol: str,
    chunk: List[Dict[str, Any]],
) -> Dict[str, Any]:
    normalized_exchange = str(exchange or "").strip().lower()

    if normalized_exchange == "binance":
        return {
            "api": client._ensure_futures_api(),
            "payload": {
                "symbol": client._native_symbol(symbol),
                "orderIdList": [int(item["order"]["order_id"]) for item in chunk],
            },
        }

    if normalized_exchange == "okx":
        inst_id = client._native_inst_id(symbol)
        return {
            "api": client._ensure_trade(),
            "payload": [{"instId": inst_id, "ordId": str(item["order"]["order_id"])} for item in chunk],
        }

    if normalized_exchange == "bybit":
        return {
            "session": client._ensure_session(with_auth=True),
            "payload": [
                {
                    "symbol": client._native_symbol(symbol),
                    "orderId": str(item["order"]["order_id"]),
                }
                for item in chunk
            ],
        }

    if normalized_exchange == "gateio":
        return {
            "api": client._ensure_futures_api(),
            "settle": client._settle(),
            "payload": [str(item["order"]["order_id"]) for item in chunk],
        }

    if normalized_exchange == "bitget":
        return {
            "api": client._ensure_order_api(),
            "payload": {
                "symbol": client._native_symbol(symbol),
                "productType": client._product_type(),
                "marginCoin": client._margin_coin(),
                "orderIdList": [{"orderId": str(item["order"]["order_id"])} for item in chunk],
            },
        }

    raise Exception(fi18n('ui.backend.text.grid01_batch_payloads_build_grid01_batch_cancel_request_001', {'p0': str(exchange or fi18n('ui.backend.text.grid01_batch_payloads_build_grid01_batch_place_request_001'))}))


async def _throttle_bybit_batch_request(client: Any, request: Dict[str, Any], *, safety_rate: float = 8.0) -> None:
    payload = request.get("payload")
    order_count = len(payload) if isinstance(payload, list) else 1
    if order_count <= 0:
        return

    key = f"{id(client)}:bybit_batch"
    lock = _BYBIT_BATCH_LIMIT_LOCKS.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _BYBIT_BATCH_LIMIT_LOCKS[key] = lock

    async with lock:
        now = time.monotonic()
        next_ts = _BYBIT_BATCH_NEXT_TS.get(key, 0.0)
        if next_ts > now:
            await asyncio.sleep(next_ts - now)
            now = time.monotonic()

        spacing = max(order_count / max(safety_rate, 1.0), 0.2)
        _BYBIT_BATCH_NEXT_TS[key] = now + spacing


async def execute_grid01_batch_place(
    exchange: str,
    client: Any,
    request: Dict[str, Any],
) -> Any:
    from exchanges.order_outcome import submit_order_once

    normalized_exchange = str(exchange or "").strip().lower()

    if normalized_exchange == "binance":
        return await submit_order_once(client._call_api, request["api"].place_multiple_orders, request["payload"])

    if normalized_exchange == "okx":
        return await submit_order_once(client._call, request["api"].place_multiple_orders, request["payload"])

    if normalized_exchange == "bybit":
        await _throttle_bybit_batch_request(client, request)
        return await submit_order_once(client.place_batch_orders, request["payload"])

    if normalized_exchange == "gateio":
        selected = client.order_margin_mode()
        for order in request["payload"]:
            if order.pos_margin_mode != selected:
                raise ValueError(fi18n("ui.app.text.gate_margin_mode_mismatch"))
        return await submit_order_once(
            client._call,
            request["api"].create_batch_futures_order,
            request["settle"],
            request["payload"],
        )

    if normalized_exchange == "bitget":
        return await submit_order_once(client._call, request["api"].batchPlaceOrder, request["payload"])

    if normalized_exchange == "hyperliquid":
        return await submit_order_once(
            client._call,
            request["api"].bulk_orders,
            request["payload"],
        )

    raise Exception(fi18n('ui.backend.text.grid01_batch_payloads_execute_grid01_batch_place_001', {'p0': str(exchange or fi18n('ui.backend.text.grid01_batch_payloads_build_grid01_batch_place_request_001'))}))


async def execute_grid01_batch_cancel(
    exchange: str,
    client: Any,
    request: Dict[str, Any],
) -> Any:
    normalized_exchange = str(exchange or "").strip().lower()

    if normalized_exchange == "binance":
        return await client._call_api(
            request["api"].cancel_multiple_orders,
            request["payload"]["symbol"],
            request["payload"]["orderIdList"],
        )

    if normalized_exchange == "okx":
        return await client._call(request["api"].cancel_multiple_orders, request["payload"])

    if normalized_exchange == "bybit":
        await _throttle_bybit_batch_request(client, request)
        return await client._call(
            request["session"].cancel_batch_order,
            category=client._category(),
            request=request["payload"],
        )

    if normalized_exchange == "gateio":
        return await client._call(
            request["api"].cancel_batch_future_orders,
            request["settle"],
            request["payload"],
        )

    if normalized_exchange == "bitget":
        return await client._call(request["api"].batchCancelOrders, request["payload"])

    if normalized_exchange == "hyperliquid":
        return await client._call_with_rate_limit_retry(
            request["api"].bulk_cancel,
            request["payload"],
            label="grid01BulkCancel",
        )

    raise Exception(fi18n('ui.backend.text.grid01_batch_payloads_execute_grid01_batch_cancel_001', {'p0': str(exchange or fi18n('ui.backend.text.grid01_batch_payloads_build_grid01_batch_place_request_001'))}))
