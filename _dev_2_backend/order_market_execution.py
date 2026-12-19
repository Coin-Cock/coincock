"""Submit market or price-protected orders once and wait for the exchange terminal state."""


from main_app.log_text import log_message
import asyncio

from exchanges.core import build_order_execution_result, extract_execution_identity
from exchanges.quantity import driver_to_coin_quantity
from exchanges.utils import dlog
from exchanges.fill_confirmation import FillEvidenceError, explicit_zero_fill, market_order_status, resolve_terminal_fill, unknown_order
from exchanges.order_outcome import submit_order_once


MARKET_CONFIRMATION_SECONDS = 30.0
MARKET_SETTLEMENT_SECONDS = 5.0
MARKET_QUERY_SECONDS = 5.0
MARKET_SETTLEMENT_REQUEST_SECONDS = 2.0
MARKET_POLL_SECONDS = 0.5


async def execute_market_order(
    *, adapter, symbol, side, action, amount, market_info, quote_amount,
    reference_price, limit_price, time_in_force, cancel_event, task_id,
    extract_fill_snapshot, order_update,
):
    if cancel_event and cancel_event.is_set():
        return build_order_execution_result(0.0, 0.0)

    if limit_price > 0 and time_in_force in {"IOC", "FOK"}:
        order_id = await submit_order_once(
            adapter.place_limit_common,
            symbol, side, amount, limit_price, action=action,
            timeInForce=time_in_force,
        )
    else:
        order_id = await submit_order_once(
            adapter.place_market_common,
            symbol, side, amount, action=action,
            orderMode="BY_QUOTE" if quote_amount > 0 else "BY_BASE",
            quoteAmount=quote_amount, referencePrice=reference_price,
        )

    if order_id is None or not str(order_id).strip():
        raise unknown_order()
    try:
        return await _confirm_market_order(
            adapter, symbol, order_id, market_info, cancel_event, task_id,
            extract_fill_snapshot, order_update,
        )
    except FillEvidenceError:
        raise
    except (Exception, asyncio.CancelledError) as exc:
        raise unknown_order(order_id) from exc


async def _confirm_market_order(
    adapter, symbol, order_id, market_info, cancel_event, task_id,
    extract_fill_snapshot, order_update,
):
    filled = 0.0
    average = 0.0
    identity = ""
    settling = False
    rechecked_unknown = False
    loop = asyncio.get_running_loop()
    deadline = loop.time() + MARKET_CONFIRMATION_SECONDS

    async def request(operation, *args):
        now = loop.time()
        if now >= deadline:
            raise TimeoutError()
        request_seconds = MARKET_SETTLEMENT_REQUEST_SECONDS if settling else MARKET_QUERY_SECONDS
        return await asyncio.wait_for(operation(*args), timeout=min(deadline - now, request_seconds))

    def publish(status):
        if order_update:
            order_update({
                "order_id": str(order_id), "status": status,
                "filled_qty": filled if filled > 0 else None,
                "avg_price": average if average > 0 else None,
                "execution_identity": identity,
            })

    publish("PENDING")
    while True:
        now = loop.time()
        if not settling and (now >= deadline or (cancel_event and cancel_event.is_set())):
            settling = True
            deadline = min(now, deadline) + MARKET_SETTLEMENT_SECONDS
            try:
                await request(adapter.cancel_order, symbol, order_id)
            except Exception as exc:
                dlog(task_id, log_message('order_market_execution.execute_market_order_03', f"{exc}"))

        payloads = []
        try:
            fetch = getattr(adapter, "fetch_order", None) or adapter.client.fetch_order
            payloads.append(await request(fetch, order_id, symbol))
        except Exception as exc:
            dlog(task_id, log_message('order_market_execution.execute_market_order_02', f"{exc}"))

        status = "UNKNOWN"
        zero_confirmed = False
        terminal_filled = 0.0
        for payload in payloads:
            if isinstance(payload, dict):
                status = market_order_status(payload)

        needs_recheck = not payloads or status == "UNKNOWN" or (
            status in {"FILLED", "CANCELLED", "FAILED"}
            and any(value <= 0 for value in extract_fill_snapshot(payloads[0]))
        )
        stop_pending = not settling and cancel_event and cancel_event.is_set()
        if needs_recheck and (not stop_pending or status in {"FILLED", "CANCELLED", "FAILED"}):
            try:
                payloads.append(await request(adapter.get_order_status, symbol, order_id))
            except Exception as exc:
                dlog(task_id, log_message('order_market_execution.execute_market_order_01', f"{exc}"))

        for payload in payloads:
            if not isinstance(payload, dict):
                continue
            current_status = market_order_status(payload)
            if current_status in {"FILLED", "CANCELLED", "FAILED"} or status == "UNKNOWN":
                status = current_status
            if current_status in {"CANCELLED", "FAILED"} and explicit_zero_fill(payload):
                zero_confirmed = True
            raw_filled, current_average = extract_fill_snapshot(payload)
            current_filled = (
                driver_to_coin_quantity(adapter, raw_filled, market_info)
                if market_info else raw_filled
            )
            if current_status in {"FILLED", "CANCELLED", "FAILED"}:
                terminal_filled = max(terminal_filled, current_filled)
            if current_filled > filled:
                average = current_average if current_average > 0 else 0.0
            if current_filled >= filled:
                filled = current_filled
                if current_average > 0:
                    average = current_average
            identity = extract_execution_identity(payload) or identity

        if filled > 0 and not identity:
            identity = "taker"
        if status in {"FILLED", "CANCELLED", "FAILED"}:
            if terminal_filled < filled:
                raise unknown_order(order_id, filled, average, quantity_in_coin=True)
            resolve_terminal_fill(order_id, status, filled, average, zero_confirmed=zero_confirmed, quantity_in_coin=True)
            publish(status)
            return build_order_execution_result(filled, average, execution_identity=identity)
        publish(status)
        now = loop.time()
        if settling:
            if now >= deadline:
                raise unknown_order(order_id, filled, average, quantity_in_coin=True)
        elif now >= deadline or (cancel_event and cancel_event.is_set()):
            continue
        elif status == "UNKNOWN" and rechecked_unknown:
            raise unknown_order(order_id, filled, average, quantity_in_coin=True)
        rechecked_unknown = status == "UNKNOWN"
        await asyncio.sleep(min(MARKET_POLL_SECONDS, deadline - now))
