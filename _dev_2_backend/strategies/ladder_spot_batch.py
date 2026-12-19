"""现货分段委托的批量请求；没有批量能力时由子单逐笔执行。"""

from uuid import uuid4
from exchanges.native_clients.gateio_client import clean_decimal_str
from exchanges.order_outcome import submit_order_once


async def place_spot_batch(exchange, client, symbol, entries, post_only):
    native = client._native_inst_id(symbol) if exchange == "okx" else client._native_symbol(symbol)
    orders = [{"quantity": clean_decimal_str(entry["args"][2]), "price": clean_decimal_str(entry["args"][3]),
               "side": str(entry["args"][1]).lower()} for entry in entries]
    if exchange == "okx":
        payload = [{"instId": native, "tdMode": "cash", "side": row["side"], "ordType": "post_only" if post_only else "limit",
                    "sz": row["quantity"], "px": row["price"]} for row in orders]
        return await submit_order_once(client._call, client._ensure_trade().place_multiple_orders, payload)
    if exchange == "bybit":
        payload = [{"symbol": native, "side": row["side"].title(), "orderType": "Limit", "qty": row["quantity"],
                    "price": row["price"], "timeInForce": "PostOnly" if post_only else "GTC"} for row in orders]
        return await submit_order_once(client._call, client._ensure_session(with_auth=True).place_batch_order,
                                       category="spot", request=payload)
    if exchange == "bitget":
        payload = [{"size": row["quantity"], "price": row["price"], "side": row["side"], "orderType": "limit",
                    "force": "post_only" if post_only else "gtc", "clientOid": uuid4().hex} for row in orders]
        response = await submit_order_once(client._call, client._ensure_order_api().batchOrders,
                                           {"symbol": native, "orderList": payload})
        data = response.get("data") or {}
        keyed = {row["clientOid"]: row for row in data.get("successList", [])}
        failed = {row["clientOid"]: row for row in data.get("failureList", [])}
        return {"data": [keyed.get(row["clientOid"]) or failed.get(row["clientOid"], {}) for row in payload]}
    if exchange == "gateio":
        model = client._ensure_models()
        payload = [model.Order(currency_pair=native, type="limit", account="spot", side=row["side"], amount=row["quantity"],
                               price=row["price"], time_in_force="poc" if post_only else "gtc", text=f"t-ladder-{uuid4().hex[:16]}") for row in orders]
        return await submit_order_once(client._call, client._ensure_spot_api().create_batch_orders, payload)
    if exchange == "hyperliquid":
        coin = client._market_coin(client.market(symbol))
        payload = [{"coin": coin, "is_buy": row["side"] == "buy", "sz": float(row["quantity"]), "limit_px": float(row["price"]),
                    "order_type": {"limit": {"tif": "Alo" if post_only else "Gtc"}}, "reduce_only": False} for row in orders]
        return await submit_order_once(client._call, client._ensure_exchange().bulk_orders, payload)
    raise NotImplementedError("spot_batch_unavailable")


async def cancel_spot_batch(exchange, client, symbol, order_ids):
    if exchange == "okx":
        return await client._call(client._ensure_trade().cancel_multiple_orders,
                                  [{"instId": client._native_inst_id(symbol), "ordId": order_id} for order_id in order_ids])
    if exchange == "bybit":
        return await client._call(client._ensure_session(with_auth=True).cancel_batch_order, category="spot",
                                  request=[{"symbol": client._native_symbol(symbol), "orderId": order_id} for order_id in order_ids])
    if exchange == "bitget":
        return await client._call(client._ensure_order_api().batchCancelOrder,
                                  {"symbol": client._native_symbol(symbol), "orderList": [{"orderId": order_id} for order_id in order_ids]})
    if exchange == "gateio":
        model = client._ensure_models()
        payload = [model.CancelBatchOrder(currency_pair=client._native_symbol(symbol), id=order_id) for order_id in order_ids]
        return await client._call(client._ensure_spot_api().cancel_batch_orders, payload)
    if exchange == "hyperliquid":
        coin = client._market_coin(client.market(symbol))
        return await client._call_with_rate_limit_retry(client._ensure_exchange().bulk_cancel,
            [{"coin": coin, "oid": int(order_id)} for order_id in order_ids], label="ladderBulkCancel")
    raise NotImplementedError("spot_batch_cancel_unavailable")
