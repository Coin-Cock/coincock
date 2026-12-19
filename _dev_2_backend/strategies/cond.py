from main_app.log_text import log_message
from exchanges.core.fill_progress import publish_cumulative_fill
from strategies.exchange_conditional_runtime import normalize_exchange_conditional_status, update_exchange_task_status
from exchanges.order_errors import immediate_order_rejection_message, is_post_only_rejection
from exchanges.terminal_order_reason import describe_terminal_order, terminal_order_reason_before_cancel
import asyncio
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
from strategies.order_submission import (
    OrderSubmissionStopped,
    submit_order_unless_stopped,
    submit_prepared_order,
)
import traceback
from decimal import Decimal

from exchanges.core import extract_execution_identity
from exchanges.core.symbol_input import build_exchange_symbol_input
from exchanges.utils import adjust_price, adjust_quantity, dlog, fmt_price, get_exchange_adapter
from exchanges.quantity import adjust_coin_quantity
from exchanges.fill_units import driver_filled_to_coin, payload_filled_driver
from exchanges.fill_confirmation import FillEvidenceError, require_confirmed_fill, merge_fill_evidence
from methods.method_cancel_confirmation import confirm_order_cancel
from market_feed import feed
import order_driver
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_fill_completion import has_reached_fill_target

def cond_to_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def cond_build_symbol(exchange_id, base_symbol, quote_symbol, *, hyperliquid_dex_type=None, market_type=None):
    return build_exchange_symbol_input(
        exchange_id,
        base_symbol,
        quote_symbol,
        hyperliquid_dex_type=hyperliquid_dex_type,
        market_type=market_type,
    )


def cond_normalize_order_type(raw):
    return "MARKET" if str(raw or "").strip().upper() == "MARKET" else "LIMIT"


def cond_normalize_tif(raw):
    tif = str(raw or "GTC").strip().upper()
    if tif in {"PO", "POST_ONLY", "POSTONLY", "GTX", "POST-ONLY"}:
        return "PO"
    return tif if tif in {"GTC", "IOC", "FOK", "ALO"} else "GTC"


def cond_is_post_only_tif(raw):
    return cond_normalize_tif(raw) == "PO"




def cond_normalize_trigger_condition(raw):
    return "<=" if str(raw or "").strip() == "<=" else ">="


def cond_normalize_trigger_price_ref(raw):
    value = str(raw or "").strip().upper()
    return value if value in {"LAST", "MARK", "INDEX"} else "LAST"


def cond_normalize_spot_trigger_price_ref(exchange_id, raw):
    ex = str(exchange_id or "").strip().lower()
    value = cond_normalize_trigger_price_ref(raw)
    if ex == "bitget":
        return value if value in {"LAST", "MARK"} else "LAST"
    return "LAST"


async def cond_fetch_backend_reference_price(adapter, market_type, symbol, trigger_price_ref):
    ref = str(trigger_price_ref or "LAST").strip().upper()
    if ref == "MARK":
        price = cond_to_float(await adapter.get_mark_price(symbol), 0.0)
        if price > 0:
            return price, "MARK"

    if ref == "INDEX":
        # Without a shared index-price endpoint, use the latest backend price.
        # Do not depend on frontend triggerCondition.
        price = cond_to_float(await adapter.get_rest_price(symbol), 0.0)
        if price > 0:
            return price, "INDEX->LAST_FALLBACK"

    price = cond_to_float(await adapter.get_rest_price(symbol), 0.0)
    return price, "LAST"


async def cond_resolve_backend_trigger_condition(adapter, market_type, symbol, trigger_price_ref, trigger_price):
    reference_price, reference_source = await cond_fetch_backend_reference_price(
        adapter,
        market_type,
        symbol,
        trigger_price_ref,
    )
    if reference_price <= 0:
        raise Exception(fi18n("ui.backend.text.cond_reference_price_unavailable"))
    resolved = "<=" if float(trigger_price) < float(reference_price) else ">="
    return resolved, reference_price, reference_source




def cond_filled_to_coin(filled_raw, contract_size):
    return driver_filled_to_coin(filled_raw, contract_size=cond_to_float(contract_size, 1.0))


def cond_payload_filled_coin(payload, contract_size):
    if not isinstance(payload, dict):
        return 0.0
    for key in ("filled_coin", "filled_qty_coin"):
        value = cond_to_float(payload.get(key), 0.0)
        if value > 0:
            return value
    driver_value = payload_filled_driver(payload)
    if driver_value > 0:
        return cond_filled_to_coin(driver_value, contract_size)
    filled_qty_coin = cond_to_float(payload.get("filled_qty"), 0.0)
    if filled_qty_coin > 0:
        return filled_qty_coin
    return cond_filled_to_coin(payload.get("filled", 0.0), contract_size)


def cond_pick_price(status_data, key_a, key_b):
    if not isinstance(status_data, dict):
        return 0.0
    val = status_data.get(key_a, status_data.get(key_b))
    return cond_to_float(val, 0.0)


def cond_pick_child_order_id(status_data):
    if not isinstance(status_data, dict):
        return None

    for key in (
        "child_order_id",
        "active_order_id",
        "triggered_order_id",
        "executed_order_id",
        "order_id",
        "ord_id",
    ):
        value = status_data.get(key)
        if value in [None, ""]:
            continue
        value_str = str(value).strip()
        if value_str:
            return value_str
    return None


def cond_pick_raw_status(status_data):
    if not isinstance(status_data, dict):
        return ""

    for key in ("raw_status", "exchange_status", "raw_exchange_status", "cancel_reason"):
        value = status_data.get(key)
        if value not in [None, ""]:
            return str(value).strip().upper()

    info = status_data.get("info")
    if isinstance(info, dict):
        for key in ("finish_as", "finishAs", "reason", "status", "orderStatus", "state"):
            value = info.get(key)
            if value not in [None, ""]:
                return str(value).strip().upper()
    value = status_data.get("status")
    if value not in [None, ""]:
        return str(value).strip().upper()
    return ""


def cond_pick_time_in_force(status_data, fallback):
    if isinstance(status_data, dict):
        for key in ("time_in_force", "timeInForce"):
            value = status_data.get(key)
            if value not in [None, ""]:
                return cond_normalize_tif(value)
        info = status_data.get("info")
        if isinstance(info, dict):
            for key in ("timeInForce", "time_in_force"):
                value = info.get(key)
                if value not in [None, ""]:
                    return cond_normalize_tif(value)
    return cond_normalize_tif(fallback)


def cond_is_tif_auto_cancel(status_data, fallback_tif, status_norm):
    if status_norm != "CANCELLED":
        return False
    if isinstance(status_data, dict):
        triggered = status_data.get("triggered")
        if triggered is False or str(triggered).strip().lower() in {"false", "0", "no"}:
            return False
    tif = cond_pick_time_in_force(status_data, fallback_tif)
    if tif not in {"IOC", "FOK"}:
        return False
    return cond_pick_raw_status(status_data) in {"EXPIRED", "EXPIRED_IN_MATCH", "IOC", "FOK"}


def cond_fmt_plain_num(v) -> str:
    try:
        d = Decimal(str(v))
        s = format(d, "f")
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        return s if s else "0"
    except Exception:
        return str(v)


def cond_build_ioc_partial_error(
    *,
    order_mode,
    requested_amount,
    target_coin,
    filled_coin,
    avg_price,
    base_currency,
    quote_currency,
):
    filled = cond_to_float(filled_coin, 0.0)
    target_base = cond_to_float(target_coin, 0.0)
    requested = cond_to_float(requested_amount, 0.0)
    effective_price = cond_to_float(avg_price, 0.0)

    if str(order_mode or "").strip().upper() == "BY_QUOTE" and requested > 0:
        filled_quote = filled * effective_price if effective_price > 0 else 0.0
        percent = (filled_quote / requested * 100.0) if requested > 0 else 0.0
        return fi18n(
            "ui.backend.text.limit_ioc_partial_quote",
            {
                "p0": cond_fmt_plain_num(filled_quote),
                "p1": cond_fmt_plain_num(requested),
                "p2": quote_currency,
                "p3": f"{percent:.2f}",
                "p4": f"{filled:.6f}",
                "p5": base_currency,
            },
        )

    target_display = target_base if target_base > 0 else requested
    percent = (filled / target_display * 100.0) if target_display > 0 else 0.0
    return fi18n(
        "ui.backend.text.limit_ioc_partial_base",
        {
            "p0": cond_fmt_plain_num(filled),
            "p1": cond_fmt_plain_num(target_display),
            "p2": base_currency,
            "p3": f"{percent:.2f}",
            "p4": f"{filled:.6f}",
        },
    )


def cond_build_tif_auto_cancel_error(
    *,
    tif,
    order_mode,
    requested_amount,
    target_coin,
    filled_coin,
    avg_price,
    base_currency,
    quote_currency,
):
    if filled_coin > 0:
        if tif == "IOC":
            return cond_build_ioc_partial_error(
                order_mode=order_mode,
                requested_amount=requested_amount,
                target_coin=target_coin,
                filled_coin=filled_coin,
                avg_price=avg_price,
                base_currency=base_currency,
                quote_currency=quote_currency,
            )
        if tif == "FOK":
            return fi18n(
                "ui.backend.text.limit_fok_unexpected_partial",
                {"p0": cond_fmt_plain_num(filled_coin), "p1": base_currency},
            )
    if tif == "IOC":
        return fi18n("ui.backend.text.ioc_not_filled_auto_cancelled")
    if tif == "FOK":
        return fi18n("ui.backend.text.fok_not_fully_filled_cancelled")
    if tif == "PO":
        return fi18n("ui.backend.text.cond_post_only_failed")
    return fi18n("ui.backend.text.exchange_conditional_failed")


def cond_build_conditional_cancel_error(*, tif, exchange_order_seen_live, partial=False):
    if cond_is_post_only_tif(tif):
        return fi18n(
            "ui.backend.text.cond_post_only_cancelled_partial"
            if partial
            else "ui.backend.text.cond_post_only_cancelled"
        )
    if partial:
        return (
            fi18n("ui.backend.text.exchange_conditional_external_cancel_partial")
            if exchange_order_seen_live
            else fi18n("ui.backend.text.exchange_conditional_cancelled_partial")
        )
    return (
        fi18n("ui.backend.text.exchange_conditional_external_cancelled")
        if exchange_order_seen_live
        else fi18n("ui.backend.text.exchange_conditional_cancelled")
    )


def cond_build_conditional_failed_error(tif):
    if cond_is_post_only_tif(tif):
        return fi18n("ui.backend.text.cond_post_only_failed")
    return fi18n("ui.backend.text.exchange_conditional_failed")


def cond_normalize_front_error(exchange_id, err, *, market_type=None, time_in_force=None):
    raw = str(err or "").strip()
    immediate_rejection = immediate_order_rejection_message(raw, time_in_force)
    if immediate_rejection:
        return immediate_rejection
    lower = raw.lower()
    ex = str(exchange_id or "").strip().lower()
    market = str(market_type or "").strip().upper()
    is_post_only = cond_is_post_only_tif(time_in_force)
    if is_post_only and is_post_only_rejection(raw, context="cond"):
        return fi18n("ui.backend.text.cond_post_only_would_take_rejected")
    immediate_trigger_patterns = (
        "would trigger immediately",
        "would immediately trigger",
        "order would immediately trigger",
        "stop price would trigger immediately",
        "\"retcode\":110093",
        "\"retcode\":110092",
        "expect falling",
        "expect rising",
    )
    if any(p in lower for p in immediate_trigger_patterns):
        if ex == "binance" and market == "SPOT":
            return fi18n("ui.backend.text.cond_binance_spot_trigger_direction_invalid")
        if ex in {"binance", "bybit"}:
            return fi18n("ui.backend.text.cond_trigger_price_immediate_invalid")
    if ex == "bitget" and (
        "\"code\":\"40808\"" in lower
        or "checkbdscale" in lower
        or "trigger price checkbdscale" in lower
    ):
        return fi18n("ui.backend.text.cond_bitget_trigger_price_precision_invalid")
    if ex in {"gate", "gateio"} and (
        "\"code\":\"1060\"" in lower
        or "auto_trigger_and_order_price_too_deviated" in lower
        or "deviation-rate limit" in lower
    ):
        return fi18n("ui.backend.text.cond_gate_trigger_order_deviation_too_large")
    if ex in {"gate", "gateio"} and (
        "gate_spot_conditional_tif_unsupported" in lower
        or "invalid value for `time_in_force`" in lower
    ):
        return fi18n("ui.backend.text.cond_gate_spot_tif_unsupported")
    if ex in {"gate", "gateio"} and (
        "\"code\":\"1026\"" in lower
        or "\"code\":\"1029\"" in lower
        or "auto_trigger_price_greate_last" in lower
        or "auto_trigger_price_less_last" in lower
        or "trigger.price must > last_price" in lower
        or "trigger.price must < last_price" in lower
    ):
        return fi18n("ui.backend.text.cond_gate_trigger_direction_invalid")
    return raw


def cond_should_print_traceback(exchange_id, err, *, market_type=None, time_in_force=None):
    raw = str(err or "").strip()
    normalized = cond_normalize_front_error(
        exchange_id,
        err,
        market_type=market_type,
        time_in_force=time_in_force,
    )
    return normalized == raw


async def cond_fetch_order_snapshot(adapter, symbol, order_id, contract_size=1.0, *, recheck=True):
    if not adapter:
        return {"status": "UNKNOWN", "raw_status": "", "time_in_force": "", "filled": 0.0, "filled_coin": 0.0, "average": 0.0, "execution_identity": "", "info": {}}

    snapshot = {"status": "UNKNOWN", "raw_status": "", "time_in_force": "", "filled": 0.0, "filled_coin": 0.0, "average": 0.0, "execution_identity": "", "info": {}}
    order = None
    try:
        if hasattr(adapter, "fetch_order"):
            order = await adapter.fetch_order(order_id, symbol)
        elif getattr(adapter, "client", None):
            order = await adapter.client.fetch_order(order_id, symbol)
    except Exception:
        order = None

    if isinstance(order, dict):
        order_info = order.get("info") if isinstance(order.get("info"), dict) else {}
        avg = order.get("average")
        snapshot = {
            "status": order.get("status", "UNKNOWN"),
            "raw_status": (
                order.get("raw_status")
                or order.get("cancel_reason")
                or order_info.get("finish_as")
                or order_info.get("finishAs")
                or order_info.get("status")
                or order_info.get("orderStatus")
                or order_info.get("state")
                or order.get("status", "UNKNOWN")
            ),
            "time_in_force": (
                order.get("time_in_force")
                or order.get("timeInForce")
                or order_info.get("timeInForce")
                or order_info.get("time_in_force")
                or order_info.get("tif")
                or ""
            ),
            "cancel_reason": order.get("cancel_reason"),
            "exchange_status": order.get("exchange_status"),
            "filled": payload_filled_driver(order),
            "filled_coin": cond_payload_filled_coin(order, contract_size),
            "average": cond_to_float(avg, 0.0),
            "execution_identity": extract_execution_identity(order),
            "info": order_info,
        }

    normalized_status = normalize_exchange_conditional_status(snapshot.get("status"), conditional=False)
    need_status_fallback = not isinstance(order, dict) or normalized_status == "UNKNOWN"
    if (snapshot["average"] <= 0 or snapshot["filled"] <= 0) and (
        normalized_status in {"FILLED", "CANCELLED", "FAILED"}
        or snapshot["filled"] > 0
        or snapshot["average"] > 0
    ):
        need_status_fallback = True

    if recheck and need_status_fallback and hasattr(adapter, "get_order_status"):
        try:
            status_data = await adapter.get_order_status(symbol, order_id)
            if isinstance(status_data, dict):
                if normalized_status == "UNKNOWN":
                    snapshot["status"] = status_data.get("status", snapshot["status"])
                    normalized_status = normalize_exchange_conditional_status(snapshot.get("status"), conditional=False)
                snapshot["raw_status"] = (
                    status_data.get("raw_status")
                    or status_data.get("cancel_reason")
                    or snapshot["raw_status"]
                )
                snapshot["time_in_force"] = (
                    status_data.get("time_in_force")
                    or status_data.get("timeInForce")
                    or snapshot["time_in_force"]
                )
                if not snapshot.get("cancel_reason"):
                    snapshot["cancel_reason"] = status_data.get("cancel_reason")
                if not snapshot.get("exchange_status"):
                    snapshot["exchange_status"] = status_data.get("exchange_status")
                if isinstance(status_data.get("info"), dict):
                    snapshot["info"] = {**status_data["info"], **snapshot["info"]}
                status_identity = extract_execution_identity(status_data)
                if status_identity:
                    snapshot["execution_identity"] = status_identity
                status_filled = payload_filled_driver(status_data)
                if status_filled > 0:
                    snapshot["filled"] = status_filled
                status_filled_coin = cond_payload_filled_coin(status_data, contract_size)
                status_avg = cond_pick_price(status_data, "avg_price", "average")
                snapshot["filled_coin"], snapshot["average"] = merge_fill_evidence(
                    snapshot["filled_coin"], snapshot["average"], status_filled_coin, status_avg,
                )
        except Exception:
            pass

    if recheck and (normalized_status == "FILLED" or (normalized_status in {"CANCELLED", "FAILED"} and snapshot["filled_coin"] > 0)):
        require_confirmed_fill(order_id, snapshot["filled_coin"], snapshot["average"])
    return snapshot


async def cond_cancel_and_reconcile(adapter, symbol, order_ids, contract_size=1.0, *, known_quantity=0.0, known_average=0.0):
    query_id = order_ids[0]

    async def fetch():
        nonlocal known_quantity, known_average
        row = await adapter.get_conditional_order_status(symbol, query_id)
        quantity, average = merge_fill_evidence(known_quantity, known_average,
            cond_payload_filled_coin(row, contract_size), cond_pick_price(row, "avg_price", "average"))
        status = normalize_exchange_conditional_status(row.get("status"))
        if status in {"FILLED", "CANCELLED", "FAILED"} and (status == "FILLED" or quantity > 0):
            if quantity <= 0 or average <= 0:
                checked = await cond_fetch_order_snapshot(adapter, symbol, query_id, contract_size, recheck=False)
                quantity, average = merge_fill_evidence(
                    quantity, average, cond_payload_filled_coin(checked, contract_size), checked.get("average"),
                )
            require_confirmed_fill(query_id, quantity, average)
        known_quantity, known_average = quantity, average
        return {**row, "filled_coin": quantity, "avg_price": average}

    async def cancel():
        for cancel_id in order_ids:
            try:
                method = getattr(adapter, "cancel_conditional_order", None) or adapter.cancel_order
                await method(symbol, cancel_id)
            except Exception:
                pass

    row = await confirm_order_cancel(fetch, cancel, lambda data:
        data.get("fill_quantity_confirmed") is not False and
        normalize_exchange_conditional_status(data.get("status")) in {"FILLED", "CANCELLED", "FAILED"})
    if row is None:
        raise RuntimeError(fi18n("ui.backend.text.order_cancel_unconfirmed", {"order": str(query_id)}))
    return row


async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    adapter = None
    client = None
    order_id = None
    fill_evidence_failed = False
    active_order_id = None
    contract_size = 1.0
    prev_status_norm = "INIT"
    handoff_log_sent = False
    exchange_order_seen_live = False

    exchange_id = str(kwargs.get("exchange") or "").strip().lower()
    account = kwargs.get("account")
    market_type = str(kwargs.get("marketType") or kwargs.get("market_type") or "FUTURES").strip().upper()
    if market_type not in {"FUTURES", "SPOT"}:
        market_type = "FUTURES"
    base_symbol = str(kwargs.get("symbol") or "").strip().upper()
    quote_symbol = str(kwargs.get("quote_currency") or kwargs.get("quoteCurrency") or "").strip().upper()
    symbol_input = cond_build_symbol(
        exchange_id,
        base_symbol,
        quote_symbol,
        hyperliquid_dex_type=kwargs.get("hyperliquid_dex_type") or kwargs.get("hyperliquidDexType"),
        market_type=market_type,
    )
    real_symbol = symbol_input

    side = str(kwargs.get("side") or "BUY").strip().upper()
    action = str(kwargs.get("action") or "OPEN").strip().upper()
    order_mode = str(kwargs.get("orderMode") or "BY_QUOTE").strip().upper()
    amount = cond_to_float(kwargs.get("amount"), 0.0)

    trigger_price = cond_to_float(kwargs.get("triggerPrice"), 0.0)
    input_trigger_condition = cond_normalize_trigger_condition(kwargs.get("triggerCondition"))
    trigger_condition = input_trigger_condition
    trigger_price_ref = (
        cond_normalize_spot_trigger_price_ref(exchange_id, kwargs.get("triggerPriceRef"))
        if market_type == "SPOT"
        else cond_normalize_trigger_price_ref(kwargs.get("triggerPriceRef"))
    )

    order_type = cond_normalize_order_type(kwargs.get("orderType"))
    native_quote_market_buy = (
        market_type == "SPOT" and exchange_id in {"okx", "bybit", "bitget"}
        and order_type == "MARKET" and order_mode == "BY_QUOTE" and side == "BUY"
    )
    order_price = cond_to_float(kwargs.get("orderPrice"), 0.0)
    time_in_force = cond_normalize_tif(kwargs.get("timeInForce"))
    if time_in_force == "PO" and not (
        market_type == "FUTURES"
        and order_type == "LIMIT"
        and exchange_id in {"binance", "bybit"}
    ):
        time_in_force = "GTC"
    reduce_only = market_type == "FUTURES" and action == "CLOSE"

    log_id = f"COND-{task_id}"
    tasks_db[task_id]["realtime_stats"] = {
        "order_id": None,
        "active_order_id": None,
        "child_order_id": None,
        "current_price": 0.0,
        "trigger_price": trigger_price,
        "trigger_condition": trigger_condition,
        "trigger_price_ref": trigger_price_ref,
        "order_type": order_type,
        "order_price": order_price,
        "price_target": trigger_price if order_type == "MARKET" else order_price,
        "time_in_force": time_in_force,
        "filled_qty": 0.0,
        "filled_price": 0.0,
        "target_qty": 0.0,
        "exchange_order_status": "INIT",
        "local_trigger_mode": "",
        "local_trigger_triggered": False,
    }

    if amount <= 0:
        tasks_db[task_id]["status"] = "FAILED"
        tasks_db[task_id]["error"] = fi18n("ui.backend.text.order_qty_invalid")
        return
    if trigger_price <= 0:
        tasks_db[task_id]["status"] = "FAILED"
        tasks_db[task_id]["error"] = fi18n("ui.backend.text.trigger_price_invalid")
        return
    if order_type == "LIMIT" and order_price <= 0:
        tasks_db[task_id]["status"] = "FAILED"
        tasks_db[task_id]["error"] = fi18n("ui.backend.text.limit_price_invalid")
        return

    needs_feed_subscription = market_type == "SPOT" and exchange_id == "hyperliquid"
    if needs_feed_subscription:
        await feed.subscribe(
            exchange_id,
            symbol_input,
            task_id=task_id,
            market_type=market_type,
            account_name=account,
            price_type="LAST",
        )

    try:
        tasks_db[task_id]["status"] = "WAITING" if needs_feed_subscription else "PENDING"

        adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
        client = await adapter.init_client()
        if market_type == "SPOT" and exchange_id == "hyperliquid":
            pass
        elif not hasattr(adapter, "place_conditional_order"):
            raise Exception(
                fi18n("ui.backend.text.adapter_conditional_order_not_implemented", {"p0": exchange_id.upper()})
            )
        if market_type == "SPOT" and exchange_id == "hyperliquid":
            pass
        elif not hasattr(adapter, "get_conditional_order_status"):
            raise Exception(
                fi18n("ui.backend.text.adapter_conditional_status_not_implemented", {"p0": exchange_id.upper()})
            )

        market_info = await get_task_market_info(adapter, symbol_input)
        real_symbol = market_info["symbol"]
        step_size = market_info["step_size"]
        tick_size = market_info["tick_size"]
        contract_size = cond_to_float(market_info.get("contract_size"), 1.0)

        trigger_condition, reference_price, reference_source = await cond_resolve_backend_trigger_condition(
            adapter,
            market_type,
            real_symbol,
            trigger_price_ref,
            trigger_price,
        )
        tasks_db[task_id]["realtime_stats"]["trigger_condition"] = trigger_condition

        # Convert BY_QUOTE amounts to base quantities using the limit price, or the trigger price for market orders.
        quote_to_coin_price = order_price if order_type == "LIMIT" else trigger_price
        if quote_to_coin_price <= 0 and needs_feed_subscription:
            quote_to_coin_price = cond_to_float(
                await feed.get_price(
                    exchange_id,
                    symbol_input,
                    task_id=task_id,
                    market_type=market_type,
                    account_name=account,
                    price_type="LAST",
                ),
                0.0,
            )
        if quote_to_coin_price <= 0:
            quote_to_coin_price = cond_to_float(await adapter.get_rest_price(symbol_input), 0.0)
        if quote_to_coin_price <= 0:
            raise Exception(fi18n("ui.backend.text.valid_price_unavailable"))

        qty_coin = amount if order_mode == "BY_BASE" else (amount / quote_to_coin_price)
        if qty_coin <= 0:
            raise Exception(fi18n("ui.backend.text.order_qty_invalid"))

        qty_order = cond_to_float(adjust_coin_quantity(adapter, qty_coin, market_info), 0.0)
        if qty_order <= 0:
            raise Exception(fi18n("ui.backend.text.quantity_below_min_precision", {"p0": step_size}))
        tasks_db[task_id]["realtime_stats"]["target_qty"] = qty_order

        order_price_driver = 0.0
        if order_type == "LIMIT":
            order_price_driver = cond_to_float(adjust_price(order_price, tick_size), 0.0)
            if order_price_driver <= 0:
                raise Exception(fi18n("ui.backend.text.limit_price_below_tick_precision", {"p0": tick_size}))

        if market_type == "SPOT" and exchange_id == "hyperliquid":
            tasks_db[task_id]["realtime_stats"]["local_trigger_mode"] = "HL_SPOT_COND"
            while not cancel_event.is_set():
                current_price = cond_to_float(
                    await feed.get_price(
                        exchange_id,
                        symbol_input,
                        task_id=task_id,
                        market_type=market_type,
                        account_name=account,
                        price_type="LAST",
                    ),
                    0.0,
                )
                if current_price > 0:
                    tasks_db[task_id]["realtime_stats"]["current_price"] = current_price
                tasks_db[task_id]["status"] = "WAITING"
                if current_price > 0:
                    hit = current_price >= trigger_price if trigger_condition == ">=" else current_price <= trigger_price
                    if hit:
                        break
                await asyncio.sleep(0.4)

            if cancel_event.is_set():
                return

            tasks_db[task_id]["realtime_stats"]["local_trigger_triggered"] = True
            tasks_db[task_id]["status"] = "SETTLING"

            if order_type == "MARKET":
                execution_result = await order_driver.execute_order(
                    exchange=adapter.exchange_id,
                    client=client,
                    symbol=real_symbol,
                    side=side,
                    action=action,
                    amount=qty_order,
                    mode="MARKET",
                    market_type=market_type,
                    step_size=step_size,
                    tick_size=tick_size,
                    task_id=log_id,
                    cancel_event=cancel_event,
                )
                filled_raw, avg_price = execution_result
                filled_coin = cond_to_float(filled_raw, 0.0)
                tasks_db[task_id]["realtime_stats"]["filled_qty"] = filled_coin
                tasks_db[task_id]["realtime_stats"]["filled_price"] = cond_to_float(avg_price, 0.0)
                execution_identity = str(getattr(execution_result, "execution_identity", "") or "").strip()
                if filled_coin > 0 and execution_identity:
                    tasks_db[task_id]["realtime_stats"]["execution_identity"] = execution_identity
                if has_reached_fill_target(filled_coin, qty_order):
                    tasks_db[task_id]["status"] = "COMPLETED"
                elif filled_coin > 0:
                    tasks_db[task_id]["status"] = "PARTIAL"
                    tasks_db[task_id]["error"] = fi18n("ui.backend.text.cond_local_spot_market_not_fully_filled")
                else:
                    tasks_db[task_id]["status"] = "FAILED"
                    tasks_db[task_id]["error"] = fi18n("ui.backend.text.cond_local_spot_market_not_filled")
                return

            limit_kwargs = {}
            if time_in_force == "ALO":
                limit_kwargs["postOnly"] = True
            elif time_in_force in {"GTC", "IOC"}:
                limit_kwargs["timeInForce"] = time_in_force
            order_id = await submit_prepared_order(adapter.place_limit_common, 
                real_symbol,
                side,
                qty_order,
                order_price_driver,
                action=action,
                **limit_kwargs,
            )
            order_id = str(order_id)
            active_order_id = order_id
            tasks_db[task_id]["realtime_stats"]["order_id"] = order_id
            tasks_db[task_id]["realtime_stats"]["active_order_id"] = active_order_id
            dlog(
                log_id,
                log_message(
                    'strategies_cond.run_08',
                    f"{real_symbol}",
                    f"{side}",
                    f"{qty_order}",
                    f"{order_type}",
                    f"{time_in_force}",
                    f"{order_id}",
                ),
            )

            while not cancel_event.is_set():
                current_price = cond_to_float(
                    await feed.get_price(
                        exchange_id,
                        symbol_input,
                        task_id=task_id,
                        market_type=market_type,
                        account_name=account,
                        price_type="LAST",
                    ),
                    0.0,
                )
                if current_price > 0:
                    tasks_db[task_id]["realtime_stats"]["current_price"] = current_price

                snap = await cond_fetch_order_snapshot(adapter, real_symbol, active_order_id, contract_size)
                status_norm = normalize_exchange_conditional_status(snap.get("status"), conditional=False)
                snap["triggered"] = True
                status_tif = cond_pick_time_in_force(snap, time_in_force)
                raw_exchange_status = cond_pick_raw_status(snap)
                tif_auto_cancel = order_type == "LIMIT" and cond_is_tif_auto_cancel(snap, time_in_force, status_norm)
                filled_coin = cond_payload_filled_coin(snap, contract_size)
                avg_price = cond_to_float(snap.get("average"), 0.0)
                execution_identity = str(snap.get("execution_identity") or "").strip()
                if filled_coin > 0:
                    publish_cumulative_fill(tasks_db[task_id]["realtime_stats"], filled_coin, avg_price)
                    if execution_identity:
                        tasks_db[task_id]["realtime_stats"]["execution_identity"] = execution_identity
                tasks_db[task_id]["realtime_stats"]["exchange_order_status"] = status_norm
                if raw_exchange_status:
                    tasks_db[task_id]["realtime_stats"]["exchange_order_raw_status"] = raw_exchange_status
                if status_tif:
                    tasks_db[task_id]["realtime_stats"]["exchange_order_tif"] = status_tif

                if status_norm == "FILLED":
                    full = has_reached_fill_target(filled_coin, qty_order)
                    tasks_db[task_id]["status"] = "COMPLETED" if full else "PARTIAL"
                    if not full:
                        tasks_db[task_id]["error"] = fi18n("ui.backend.text.order_not_fully_filled")
                    return
                if status_norm in {"CANCELLED", "FAILED"}:
                    if has_reached_fill_target(filled_coin, qty_order):
                        tasks_db[task_id]["status"] = "COMPLETED"
                        return
                    reason = describe_terminal_order(exchange_id, snap, partial=filled_coin > 0)
                    if reason and not (
                        tif_auto_cancel and filled_coin > 0
                        and reason == fi18n("ui.backend.text.terminal_ioc_remainder")
                    ):
                        tasks_db[task_id]["exchange_terminal_reason"] = reason
                    if filled_coin > 0:
                        tasks_db[task_id]["status"] = "PARTIAL"
                        if tif_auto_cancel:
                            tasks_db[task_id]["error"] = cond_build_tif_auto_cancel_error(
                                tif=status_tif,
                                order_mode=order_mode,
                                requested_amount=amount,
                                target_coin=qty_order,
                                filled_coin=filled_coin,
                                avg_price=avg_price,
                                base_currency=base_symbol,
                                quote_currency=quote_symbol,
                            )
                    else:
                        tasks_db[task_id]["status"] = "FAILED"
                        tasks_db[task_id]["error"] = (
                            cond_build_tif_auto_cancel_error(
                                tif=status_tif,
                                order_mode=order_mode,
                                requested_amount=amount,
                                target_coin=qty_order,
                                filled_coin=filled_coin,
                                avg_price=avg_price,
                                base_currency=base_symbol,
                                quote_currency=quote_symbol,
                            )
                            if tif_auto_cancel
                            else fi18n("ui.backend.text.cond_local_spot_limit_failed")
                        )
                    return

                tasks_db[task_id]["status"] = "RUNNING"
                await asyncio.sleep(0.8)
            return

        tasks_db[task_id]["status"] = "PENDING"

        conditional_extra_kwargs = {}
        if native_quote_market_buy:
            conditional_extra_kwargs["quote_amount"] = amount

        order_id = await submit_order_unless_stopped(
            cancel_event,
            adapter.place_conditional_order,
            symbol=real_symbol,
            side=side,
            qty=qty_order,
            trigger_price=trigger_price,
            trigger_condition=trigger_condition,
            order_type=order_type,
            order_price=order_price_driver if order_type == "LIMIT" else None,
            time_in_force=time_in_force if order_type == "LIMIT" else "GTC",
            reduce_only=reduce_only,
            trigger_price_ref=trigger_price_ref,
            action=action,
            **conditional_extra_kwargs,
        )
        order_id = str(order_id)
        active_order_id = order_id
        tasks_db[task_id]["realtime_stats"]["order_id"] = order_id
        tasks_db[task_id]["realtime_stats"]["active_order_id"] = active_order_id
        tasks_db[task_id]["status"] = "EX_WAITING"

        dlog(
            log_id,
            log_message(
                'strategies_cond.run_07',
                f"{real_symbol}",
                f"{side}",
                f"{qty_order}",
                f"{trigger_condition}",
                f"{fmt_price(trigger_price)}",
                f"{order_type}",
                f"{order_id}",
            ),
        )

        while not cancel_event.is_set():
            use_parent_for_status_query = market_type == "SPOT" and exchange_id == "bitget"
            query_order_id = str(order_id if use_parent_for_status_query else (active_order_id or order_id or ""))
            status_data = await adapter.get_conditional_order_status(real_symbol, query_order_id)
            child_order_id = cond_pick_child_order_id(status_data)
            if child_order_id and child_order_id not in {str(order_id), str(active_order_id)}:
                active_order_id = str(child_order_id)
                tasks_db[task_id]["realtime_stats"]["child_order_id"] = active_order_id
                tasks_db[task_id]["realtime_stats"]["active_order_id"] = active_order_id
                if not handoff_log_sent and order_id:
                    dlog(
                        log_id,
                        log_message('strategies_cond.run_06', f"{order_id}", f"{active_order_id}"),
                    )
                    handoff_log_sent = True
                try:
                    if use_parent_for_status_query:
                        pass
                    else:
                        status_data = await adapter.get_conditional_order_status(real_symbol, active_order_id)
                except Exception:
                    pass

            status_norm = normalize_exchange_conditional_status(
                status_data.get("status") if isinstance(status_data, dict) else "",
                conditional=not (active_order_id and str(active_order_id) != str(order_id)),
            )
            if status_norm in {"WAITING", "UNKNOWN"} and isinstance(status_data, dict) and (
                status_data.get("triggered") is True
                or (child_order_id and str(child_order_id) != str(order_id))
                or cond_payload_filled_coin(status_data, contract_size) > 0
            ):
                status_norm = "RUNNING"
            status_tif = cond_pick_time_in_force(status_data, time_in_force)
            raw_exchange_status = cond_pick_raw_status(status_data)
            tif_auto_cancel = (
                order_type == "LIMIT"
                and cond_is_tif_auto_cancel(status_data, time_in_force, status_norm)
            )

            if (
                not handoff_log_sent
                and order_id
                and status_norm == "RUNNING"
                and prev_status_norm in {"WAITING", "INIT"}
            ):
                child_for_log = (
                    cond_pick_child_order_id(status_data)
                    or tasks_db[task_id]["realtime_stats"].get("child_order_id")
                    or (
                        str(active_order_id)
                        if active_order_id and str(active_order_id) != str(order_id)
                        else "UNKNOWN"
                    )
                )
                dlog(
                    log_id,
                    log_message('strategies_cond.run_06', f"{order_id}", f"{child_for_log}"),
                )
                handoff_log_sent = True

            avg_price = cond_pick_price(status_data, "avg_price", "average")
            execution_identity = str(status_data.get("execution_identity") or "").strip()
            filled_coin = cond_payload_filled_coin(status_data, contract_size)
            if filled_coin > 0:
                publish_cumulative_fill(tasks_db[task_id]["realtime_stats"], filled_coin, avg_price)
                if execution_identity:
                    tasks_db[task_id]["realtime_stats"]["execution_identity"] = execution_identity

            tasks_db[task_id]["realtime_stats"]["exchange_order_status"] = status_norm
            if raw_exchange_status:
                tasks_db[task_id]["realtime_stats"]["exchange_order_raw_status"] = raw_exchange_status
            if status_tif:
                tasks_db[task_id]["realtime_stats"]["exchange_order_tif"] = status_tif

            if status_norm == "WAITING":
                exchange_order_seen_live = True
                update_exchange_task_status(tasks_db[task_id], status_norm)
            elif status_norm == "RUNNING":
                exchange_order_seen_live = True
                update_exchange_task_status(tasks_db[task_id], status_norm)
            elif status_norm == "FILLED":
                if filled_coin <= 0 or avg_price <= 0:
                    snap_target_id = active_order_id or order_id
                    snap = await cond_fetch_order_snapshot(adapter, real_symbol, snap_target_id, contract_size, recheck=False)
                    snap_filled_coin = cond_payload_filled_coin(snap, contract_size)
                    snap_avg = cond_to_float(snap.get("average"), 0.0)
                    snap_identity = str(snap.get("execution_identity") or "").strip()
                    filled_coin, avg_price = merge_fill_evidence(filled_coin, avg_price, snap_filled_coin, snap_avg)
                    if snap_filled_coin > 0:
                        if snap_identity:
                            tasks_db[task_id]["realtime_stats"]["execution_identity"] = snap_identity
                    publish_cumulative_fill(tasks_db[task_id]["realtime_stats"], filled_coin, avg_price)
                require_confirmed_fill(active_order_id or order_id, filled_coin, avg_price)
                full = has_reached_fill_target(filled_coin, qty_order)
                tasks_db[task_id]["status"] = "COMPLETED" if full else "PARTIAL"
                if not full:
                    tasks_db[task_id]["error"] = fi18n("ui.backend.text.order_not_fully_filled")
                break
            elif status_norm in {"CANCELLED", "FAILED"}:
                reason_snapshot = None
                if filled_coin <= 0 or avg_price <= 0:
                    snap_target_id = active_order_id or order_id
                    snap = await cond_fetch_order_snapshot(adapter, real_symbol, snap_target_id, contract_size, recheck=False)
                    snap_filled_coin = cond_payload_filled_coin(snap, contract_size)
                    snap_identity = str(snap.get("execution_identity") or "").strip()
                    if snap_filled_coin > 0:
                        if snap_identity:
                            tasks_db[task_id]["realtime_stats"]["execution_identity"] = snap_identity
                    snap_avg = cond_to_float(snap.get("average"), 0.0)
                    filled_coin, avg_price = merge_fill_evidence(
                        cond_payload_filled_coin(status_data, contract_size), avg_price, snap_filled_coin, snap_avg,
                    )
                    publish_cumulative_fill(tasks_db[task_id]["realtime_stats"], filled_coin, avg_price)
                    reason_snapshot = snap

                reason = describe_terminal_order(exchange_id, status_data, partial=filled_coin > 0)
                if not reason and reason_snapshot is not None:
                    reason = describe_terminal_order(exchange_id, reason_snapshot, partial=filled_coin > 0)
                if reason and not (
                    tif_auto_cancel and filled_coin > 0
                    and reason == fi18n("ui.backend.text.terminal_ioc_remainder")
                ):
                    tasks_db[task_id]["exchange_terminal_reason"] = reason
                if filled_coin > 0:
                    require_confirmed_fill(active_order_id or order_id, filled_coin, avg_price)
                    if has_reached_fill_target(filled_coin, qty_order):
                        tasks_db[task_id]["status"] = "COMPLETED"
                        break
                    tasks_db[task_id]["status"] = "PARTIAL"
                    if tif_auto_cancel:
                        tasks_db[task_id]["error"] = (
                            tasks_db[task_id].get("error")
                            or cond_build_tif_auto_cancel_error(
                                tif=status_tif,
                                order_mode=order_mode,
                                requested_amount=amount,
                                target_coin=qty_order,
                                filled_coin=filled_coin,
                                avg_price=avg_price,
                                base_currency=base_symbol,
                                quote_currency=quote_symbol,
                            )
                        )
                        if status_tif == "IOC":
                            dlog(
                                log_id,
                                log_message('strategies_cond.run_05', f"{filled_coin:.6f}", f"{base_symbol}"),
                            )
                        elif status_tif == "FOK":
                            dlog(
                                log_id,
                                log_message('strategies_cond.run_04', f"{filled_coin:.6f}", f"{base_symbol}"),
                            )
                    elif status_norm == "CANCELLED":
                        tasks_db[task_id]["error"] = (
                            tasks_db[task_id].get("error")
                            or cond_build_conditional_cancel_error(
                                tif=status_tif,
                                exchange_order_seen_live=exchange_order_seen_live,
                                partial=True,
                            )
                        )
                    else:
                        tasks_db[task_id]["error"] = tasks_db[task_id].get("error") or fi18n("ui.backend.text.conditional_order_not_fully_filled")
                else:
                    tasks_db[task_id]["status"] = "FAILED"
                    if tif_auto_cancel:
                        tasks_db[task_id]["error"] = (
                            tasks_db[task_id].get("error")
                            or cond_build_tif_auto_cancel_error(
                                tif=status_tif,
                                order_mode=order_mode,
                                requested_amount=amount,
                                target_coin=qty_order,
                                filled_coin=filled_coin,
                                avg_price=avg_price,
                                base_currency=base_symbol,
                                quote_currency=quote_symbol,
                            )
                        )
                        if status_tif == "IOC":
                            dlog(log_id, log_message('strategies_cond.run_03'))
                        elif status_tif == "FOK":
                            dlog(log_id, log_message('strategies_cond.run_02'))
                    elif status_norm == "CANCELLED":
                        tasks_db[task_id]["error"] = (
                            tasks_db[task_id].get("error")
                            or cond_build_conditional_cancel_error(
                                tif=status_tif,
                                exchange_order_seen_live=exchange_order_seen_live,
                            )
                        )
                    else:
                        tasks_db[task_id]["error"] = (
                            tasks_db[task_id].get("error")
                            or cond_build_conditional_failed_error(status_tif)
                        )
                break
            else:
                # Preserve the confirmed exchange phase while query status is unknown.
                update_exchange_task_status(tasks_db[task_id], status_norm)

            prev_status_norm = status_norm
            await asyncio.sleep(0.8)

    except OrderSubmissionStopped:
        tasks_db[task_id]["status"] = "CANCELLED"
        tasks_db[task_id]["error"] = fi18n("ui.backend.text.task_cancelled")
    except FillEvidenceError as e:
        fill_evidence_failed = True
        e.fail_task(tasks_db[task_id])
    except Exception as e:
        normalized_error = cond_normalize_front_error(
            exchange_id,
            e,
            market_type=market_type,
            time_in_force=time_in_force,
        )
        if cond_should_print_traceback(
            exchange_id,
            e,
            market_type=market_type,
            time_in_force=time_in_force,
        ):
            traceback.print_exc()
        else:
            dlog(log_id, log_message('strategies_cond.run_01', f"{normalized_error}"))
        tasks_db[task_id]["status"] = "FAILED"
        tasks_db[task_id]["error"] = normalized_error
    finally:
        if cancel_event.is_set() and order_id and adapter and not fill_evidence_failed:
            cancel_ids = []
            if active_order_id:
                cancel_ids.append(str(active_order_id))
            if order_id and str(order_id) not in cancel_ids:
                cancel_ids.append(str(order_id))

            try:
                stats = tasks_db[task_id]["realtime_stats"]
                status_data = await cond_cancel_and_reconcile(adapter, real_symbol, cancel_ids, contract_size,
                    known_quantity=stats.get("filled_qty"), known_average=stats.get("filled_price"))
                filled_coin = cond_payload_filled_coin(status_data, contract_size)
                avg_price = cond_pick_price(status_data, "avg_price", "average")
                execution_identity = str(status_data.get("execution_identity") or "").strip()
                publish_cumulative_fill(stats, filled_coin, avg_price)
                if normalize_exchange_conditional_status(status_data.get("status")) in {"CANCELLED", "FAILED"}:
                    reason = terminal_order_reason_before_cancel(exchange_id, status_data, partial=filled_coin > 0)
                    if reason:
                        tasks_db[task_id]["exchange_terminal_reason"] = reason
                if filled_coin > 0:
                    if execution_identity:
                        tasks_db[task_id]["realtime_stats"]["execution_identity"] = execution_identity
                    if tasks_db[task_id].get("status") not in {"COMPLETED", "FAILED"}:
                        terminal = normalize_exchange_conditional_status(status_data.get("status")) in {"FILLED", "CANCELLED", "FAILED"}
                        avg_price = cond_pick_price(status_data, "avg_price", "average")
                        full = terminal and avg_price > 0 and has_reached_fill_target(filled_coin, qty_order)
                        tasks_db[task_id]["status"] = "COMPLETED" if full else "PARTIAL"
                        if full:
                            tasks_db[task_id].pop("error", None)
                        elif not tasks_db[task_id].get("error"):
                            tasks_db[task_id]["error"] = fi18n("ui.backend.text.manual_cancel_order_partial")
                elif tasks_db[task_id].get("status") not in {"COMPLETED", "FAILED", "PARTIAL"}:
                    tasks_db[task_id]["status"] = "CANCELLED"
                    if not tasks_db[task_id].get("error"):
                        tasks_db[task_id]["error"] = fi18n("ui.backend.text.manual_cancel")
            except FillEvidenceError as e:
                e.fail_task(tasks_db[task_id])
            except Exception as e:
                tasks_db[task_id]["status"] = "FAILED"
                tasks_db[task_id]["error"] = str(e)

        if cancel_event.is_set() and not order_id and tasks_db[task_id].get("status") == "WAITING":
            tasks_db[task_id]["status"] = "CANCELLED"
            tasks_db[task_id]["error"] = tasks_db[task_id].get("error") or fi18n("ui.backend.text.manual_cancel")

        if needs_feed_subscription:
            await feed.unsubscribe(
                exchange_id,
                symbol_input,
                task_id=task_id,
                market_type=market_type,
                account_name=account,
                price_type="LAST",
            )
        if adapter:
            await adapter.close_client()
