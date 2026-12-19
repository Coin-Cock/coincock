"""分段委托撤销全部剩余挂单，并从交易所确认每个子单的最终成交。"""

from main_app.log_text import log_message
import asyncio
from exchanges.utils import get_exchange_adapter, dlog
from exchanges.fill_confirmation import positive_fill_value, require_confirmed_fill
from methods.method_cancel_confirmation import confirm_order_cancel
from plans.grid01_batch_payloads import build_grid01_batch_cancel_request, execute_grid01_batch_cancel
from strategies.limit_in_exchange import limit_fetch_order_snapshot, limit_normalize_order_status


def cancel_hyperliquid_prediction_batch(provider, ids, account, token):
    _, _, sdk, wallet, exchange, environment = provider._build_exchange_context(account)
    asset = provider._exchange_asset_id_from_cancel_token(token)
    if asset is None:
        asset = provider.resolve_raw_asset_order_params(token, account, environment)["exchange_asset_id"]
    return provider._post_signed_action(action={"type": "cancel", "cancels": [{"a": asset, "o": int(order_id)} for order_id in ids]},
                                        sdk=sdk, wallet=wallet, exchange=exchange, environment=environment)


async def settle(task_id, params, rules, entries, rows):
    active = {
        str(row["order_id"]): row for row in rows
        if row.get("order_id") and positive_fill_value(row["filled_qty"]) < row["quantity"]
    }
    result, errors = {}, []
    if not active:
        return result, errors
    adapter = None
    log_tag = f"LADDER-{task_id}"
    try:
        if params["marketType"] == "PM":
            provider = entries[0]["args"][0].__self__
            request = entries[0]["args"][1]
            account = request.account_id
            token = request.instrument.token_id or request.instrument.raw_identifier
            try:
                if provider.provider_id == "hyperliquid":
                    await asyncio.to_thread(cancel_hyperliquid_prediction_batch, provider, list(active), account, token)
                else:
                    await asyncio.to_thread(provider.cancel_orders, list(active), account, log_tag)
            except Exception as exc:
                dlog(log_tag, log_message('strategies_ladder_settlement.settle_01', f"{exc}"))
            async def fetch(order_id):
                return await asyncio.to_thread(provider.get_order_details, order_id, account, log_tag)
            async def cancel(order_id):
                extra = {"token_id": token} if provider.provider_id == "hyperliquid" else {}
                return await asyncio.to_thread(provider.cancel_order, order_id, account, log_tag, **extra)
            terminal = lambda row: str(row.get("status") or "").upper() in {"FILLED", "MATCHED", "CLOSED", "COMPLETED", "EXECUTED", "CANCELLED", "CANCELED", "EXPIRED", "REJECTED", "INVALID", "FAILED"}
        else:
            adapter = await get_exchange_adapter(params["exchange"], params["account"], market_type=params["marketType"])
            await adapter.init_client()
            await adapter.client.load_markets()
            symbol = rules["symbol"]
            exchange = "gateio" if params["exchange"] == "gate" else params["exchange"]
            try:
                ids = list(active)
                for offset in range(0, len(ids), 5):
                    chunk = [{"order": {"order_id": order_id}} for order_id in ids[offset:offset + 5]]
                    client = adapter.client
                    if params["marketType"] == "SPOT":
                        from strategies.ladder_spot_batch import cancel_spot_batch
                        await cancel_spot_batch(exchange, client, symbol, ids[offset:offset + 5])
                        continue
                    if exchange == "hyperliquid":
                        request = {"api": client._ensure_exchange(), "payload": [{"coin": client._market_coin(client.market(symbol)), "oid": int(item["order"]["order_id"])} for item in chunk]}
                    else:
                        request = build_grid01_batch_cancel_request(exchange, client, symbol, chunk)
                    await execute_grid01_batch_cancel(exchange, client, request)
            except Exception as exc:
                dlog(log_tag, log_message('strategies_ladder_settlement.settle_01', f"{exc}"))
            async def fetch(order_id):
                known = active[order_id]
                return await limit_fetch_order_snapshot(adapter, symbol, order_id, rules.get("contract_size", 1),
                                                        known_quantity=known["filled_qty"], known_average=known["filled_price"])
            async def cancel(order_id):
                return await adapter.cancel_order(symbol, order_id)
            terminal = lambda row: limit_normalize_order_status(row.get("status")) in {"FILLED", "CANCELLED"}
        for order_id in active:
            try:
                snapshot = await confirm_order_cancel(lambda: fetch(order_id), lambda: cancel(order_id), terminal)
                if snapshot is None:
                    raise RuntimeError(f"unconfirmed_cancel:{order_id}")
                if params["marketType"] == "PM":
                    from strategies.pm_shared import pm_extract_order_detail_fill_qty, pm_extract_order_detail_avg_price
                    from strategies.pm_fill_accounting import require_pm_fill
                    quantity, average = await require_pm_fill(order_id, pm_extract_order_detail_fill_qty(snapshot),
                        pm_extract_order_detail_avg_price(snapshot), lambda: fetch(order_id),
                        lambda row: (pm_extract_order_detail_fill_qty(row), pm_extract_order_detail_avg_price(row)),
                        expects_fill=positive_fill_value(active[order_id]["filled_qty"]) > 0 or str(snapshot.get("status") or "").upper() in {"FILLED", "MATCHED", "CLOSED", "COMPLETED", "EXECUTED"})
                    result[order_id] = {"filled_qty": float(quantity), "filled_price": float(average)}
                else:
                    quantity, average = snapshot["filled_coin"], snapshot["average"]
                    if quantity > 0 or limit_normalize_order_status(snapshot.get("status")) == "FILLED":
                        require_confirmed_fill(order_id, quantity, average)
                    result[order_id] = {"filled_qty": quantity, "filled_price": average}
            except Exception as exc:
                errors.append(str(exc))
    finally:
        if adapter:
            await adapter.close_client()
    return result, errors
