from main_app.log_text import log_message
from exchanges.core.fill_progress import publish_cumulative_fill
from exchanges.order_errors import immediate_order_rejection_message, is_insufficient_funds_error, is_post_only_rejection
from exchanges.terminal_order_reason import describe_terminal_order, terminal_order_reason_before_cancel
import asyncio
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
from strategies.order_submission import OrderSubmissionStopped, submit_order_unless_stopped
import traceback
import re
from decimal import Decimal

from exchanges.core.symbol_input import (
    build_exchange_symbol_input,
    get_supported_market_type_text,
    normalize_market_type,
)
from exchanges.core import extract_execution_identity
from exchanges.utils import adjust_price, adjust_quantity, dlog, fmt_price, get_exchange_adapter
from exchanges.quantity import adjust_coin_quantity
from exchanges.fill_units import driver_filled_to_coin, payload_filled_driver
from exchanges.fill_confirmation import FillEvidenceError, require_confirmed_fill, merge_fill_evidence
from methods.method_cancel_confirmation import confirm_order_cancel
from market_feed import feed
from order_driver import execute_order as driver_execute_order
from strategies.builtin_activation_control import consume_skip_builtin_activation
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_fill_completion import has_reached_fill_target

def can_skip_builtin_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    has_price = float(params.get("triggerPrice", 0.0) or 0.0) > 0
    return (
        (True, fi18n("ui.backend.text.builtin_activation_skip_price_available"))
        if has_price
        else (False, fi18n("ui.backend.text.builtin_activation_none_available"))
    )


def limit_as_bool(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def limit_build_symbol(exchange_id, base, quote, *, hyperliquid_dex_type=None, market_type=None):
    return build_exchange_symbol_input(
        exchange_id,
        base,
        quote,
        hyperliquid_dex_type=hyperliquid_dex_type,
        market_type=market_type,
    )


def limit_trigger_hit(current_price, cond, trigger_price):
    if current_price <= 0:
        return False
    if cond == "<=":
        return current_price <= trigger_price
    return current_price >= trigger_price


def limit_normalize_order_status(raw):
    s = str(raw or "").strip().upper()
    if s in {"FILLED", "CLOSED", "EXECUTED"}:
        return "FILLED"
    if s in {
        "CANCELLED",
        "CANCELED",
        "FAILED",
        "REJECTED",
        "EXPIRED",
        "DEACTIVATED",
        "IOC",
        "FOK",
        "STP",
    }:
        return "CANCELLED"
    if s in {"OPEN", "NEW", "PENDING", "PARTIAL", "PARTIALLY_FILLED", "UNTRIGGERED", "WORKING", "TRIGGERED"}:
        return "OPEN"
    return "UNKNOWN"


def limit_to_float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def limit_fmt_plain_num(v) -> str:
    try:
        d = Decimal(str(v))
        s = format(d, "f")
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        return s if s else "0"
    except Exception:
        return str(v)


def limit_build_market_partial_error(filled_coin, target_coin, *, market_style=None):
    return fi18n(
        "ui.backend.text.limit_market_partial_filled",
        {
            "p0": limit_fmt_plain_num(filled_coin),
            "p1": limit_fmt_plain_num(target_coin),
            "p2": market_style or fi18n("ui.backend.text.market_order_style"),
        },
    )


def limit_build_market_unfilled_error(target_coin, *, cancelled=False):
    if cancelled:
        return fi18n("ui.backend.text.limit_market_unfilled_cancelled", {"p0": limit_fmt_plain_num(target_coin)})
    return fi18n("ui.backend.text.limit_market_unfilled", {"p0": limit_fmt_plain_num(target_coin)})


def limit_build_ioc_partial_error(
    *,
    order_mode,
    requested_amount,
    target_coin,
    filled_coin,
    avg_price,
    base_currency,
    quote_currency,
    price_hint=0.0,
):
    filled = limit_to_float(filled_coin, 0.0)
    target_base = limit_to_float(target_coin, 0.0)
    requested = limit_to_float(requested_amount, 0.0)
    effective_price = limit_to_float(avg_price, 0.0)

    if str(order_mode or "").strip().upper() == "BY_QUOTE" and requested > 0:
        filled_quote = filled * effective_price if effective_price > 0 else 0.0
        percent = (filled_quote / requested * 100.0) if requested > 0 else 0.0
        return fi18n(
            "ui.backend.text.limit_ioc_partial_quote",
            {
                "p0": limit_fmt_plain_num(filled_quote),
                "p1": limit_fmt_plain_num(requested),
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
            "p0": limit_fmt_plain_num(filled),
            "p1": limit_fmt_plain_num(target_display),
            "p2": base_currency,
            "p3": f"{percent:.2f}",
            "p4": f"{filled:.6f}",
        },
    )


def limit_filled_to_coin(filled_raw, contract_size):
    return driver_filled_to_coin(filled_raw, contract_size=limit_to_float(contract_size, 1.0))


def limit_snapshot_filled_coin(snapshot, contract_size):
    if isinstance(snapshot, dict):
        for key in ("filled_coin", "filled_qty_coin"):
            value = limit_to_float(snapshot.get(key), 0.0)
            if value > 0:
                return value
    return limit_filled_to_coin((snapshot or {}).get("filled") if isinstance(snapshot, dict) else 0.0, contract_size)


def limit_payload_filled_coin(payload, contract_size):
    if not isinstance(payload, dict):
        return 0.0
    for key in ("filled_coin", "filled_qty_coin"):
        value = limit_to_float(payload.get(key), 0.0)
        if value > 0:
            return value
    driver_value = payload_filled_driver(payload)
    if driver_value > 0:
        return limit_filled_to_coin(driver_value, contract_size)
    filled_qty_coin = limit_to_float(payload.get("filled_qty"), 0.0)
    if filled_qty_coin > 0:
        return filled_qty_coin
    return limit_filled_to_coin(payload.get("filled", 0.0), contract_size)


async def limit_fetch_order_snapshot(adapter, symbol, order_id, contract_size=1.0, *, known_quantity=0.0, known_average=0.0):
    snapshot = {
        "status": "UNKNOWN",
        "cancel_reason": "",
        "exchange_status": "",
        "raw_status": "",
        "time_in_force": "",
        "filled": 0.0,
        "filled_coin": 0.0,
        "average": 0.0,
        "execution_identity": "",
        "info": {},
    }

    order_data = None
    try:
        if hasattr(adapter, "fetch_order"):
            order_data = await adapter.fetch_order(order_id, symbol)
        elif getattr(adapter, "client", None):
            order_data = await adapter.client.fetch_order(order_id, symbol)
    except Exception:
        order_data = None

    if isinstance(order_data, dict):
        order_info = order_data.get("info") if isinstance(order_data.get("info"), dict) else {}
        snapshot["status"] = order_data.get("status", snapshot["status"])
        snapshot["cancel_reason"] = order_data.get("cancel_reason")
        snapshot["exchange_status"] = order_data.get("exchange_status")
        snapshot["raw_status"] = (
            order_data.get("raw_status")
            or order_data.get("cancel_reason")
            or order_info.get("finish_as")
            or order_info.get("finishAs")
            or order_info.get("status")
            or snapshot["status"]
        )
        snapshot["time_in_force"] = (
            order_data.get("time_in_force")
            or order_info.get("timeInForce")
            or order_info.get("time_in_force")
            or snapshot["time_in_force"]
        )
        filled_driver = payload_filled_driver(order_data)
        if filled_driver > 0:
            snapshot["filled"] = filled_driver
        snapshot["filled_coin"] = limit_payload_filled_coin(order_data, contract_size)
        avg = order_data.get("average")
        snapshot["average"] = limit_to_float(avg, snapshot["average"])
        snapshot["info"] = order_info
        snapshot["execution_identity"] = extract_execution_identity(order_data)

    normalized_status = limit_normalize_order_status(snapshot.get("status"))
    need_status_fallback = not isinstance(order_data, dict) or normalized_status == "UNKNOWN"
    has_fill_evidence = normalized_status in {"FILLED", "CANCELLED", "FAILED"} or snapshot["filled"] > 0 or snapshot["average"] > 0
    if (snapshot["average"] <= 0 or snapshot["filled"] <= 0) and has_fill_evidence:
        need_status_fallback = True
    if snapshot["filled"] > 0 and not snapshot.get("execution_identity") and hasattr(adapter, "get_order_status"):
        need_status_fallback = True

    if need_status_fallback:
        try:
            status_data = await adapter.get_order_status(symbol, order_id)
            if isinstance(status_data, dict):
                if normalized_status == "UNKNOWN":
                    snapshot["status"] = status_data.get("status", snapshot["status"])
                    normalized_status = limit_normalize_order_status(snapshot.get("status"))
                snapshot["raw_status"] = (
                    status_data.get("raw_status")
                    or status_data.get("rawStatus")
                    or status_data.get("cancel_reason")
                    or snapshot["raw_status"]
                )
                snapshot["time_in_force"] = (
                    status_data.get("time_in_force")
                    or status_data.get("timeInForce")
                    or snapshot["time_in_force"]
                )
                if not snapshot["cancel_reason"]:
                    snapshot["cancel_reason"] = status_data.get("cancel_reason")
                if not snapshot["exchange_status"]:
                    snapshot["exchange_status"] = status_data.get("exchange_status")
                if isinstance(status_data.get("info"), dict):
                    snapshot["info"] = {**status_data["info"], **snapshot["info"]}
                status_identity = extract_execution_identity(status_data)
                if status_identity:
                    snapshot["execution_identity"] = status_identity
                status_filled = payload_filled_driver(status_data)
                if status_filled > 0:
                    snapshot["filled"] = status_filled
                status_filled_coin = limit_payload_filled_coin(status_data, contract_size)
                status_avg = limit_to_float(
                    status_data.get("avg_price") or status_data.get("average"), 0.0,
                )
                snapshot["filled_coin"], snapshot["average"] = merge_fill_evidence(
                    snapshot["filled_coin"], snapshot["average"], status_filled_coin, status_avg,
                )
        except Exception:
            pass

    snapshot["filled_coin"], snapshot["average"] = merge_fill_evidence(
        known_quantity, known_average, snapshot["filled_coin"], snapshot["average"],
    )
    if normalized_status == "FILLED" or (normalized_status in {"CANCELLED", "FAILED"} and snapshot["filled_coin"] > 0):
        require_confirmed_fill(order_id, snapshot["filled_coin"], snapshot["average"])
    return snapshot


def limit_pick_raw_status(snapshot):
    if not isinstance(snapshot, dict):
        return ""
    for key in ("raw_status", "exchange_status", "raw_exchange_status", "cancel_reason"):
        value = snapshot.get(key)
        if value not in [None, ""]:
            return str(value).strip().upper()
    info = snapshot.get("info")
    if isinstance(info, dict):
        for key in ("finish_as", "finishAs", "reason", "status", "orderStatus", "state"):
            value = info.get(key)
            if value not in [None, ""]:
                return str(value).strip().upper()
    value = snapshot.get("status")
    if value not in [None, ""]:
        return str(value).strip().upper()
    return ""


def limit_pick_time_in_force(snapshot, fallback):
    if isinstance(snapshot, dict):
        for key in ("time_in_force", "timeInForce"):
            value = snapshot.get(key)
            if value not in [None, ""]:
                return limit_normalize_time_in_force(value)
        info = snapshot.get("info")
        if isinstance(info, dict):
            for key in ("timeInForce", "time_in_force"):
                value = info.get(key)
                if value not in [None, ""]:
                    return limit_normalize_time_in_force(value)
    return limit_normalize_time_in_force(fallback)


def limit_hardcoded_execution_identity(limit_execution_mode, time_in_force="", post_only=False):
    mode = str(limit_execution_mode or "").strip().upper()
    tif = limit_normalize_time_in_force(time_in_force)
    if mode == "MARKET":
        return "taker"
    if post_only or tif == "PO":
        return "maker"
    return ""


def limit_is_tif_auto_cancel(snapshot, fallback_tif, order_status):
    if order_status != "CANCELLED":
        return False
    tif = limit_pick_time_in_force(snapshot, fallback_tif)
    if tif not in {"IOC", "FOK"}:
        return False
    return limit_pick_raw_status(snapshot) in {"EXPIRED", "EXPIRED_IN_MATCH", "IOC", "FOK"}


def limit_build_cancel_reason(post_only, time_in_force, seen_live_on_exchange, tif_auto_cancel=False):
    tif = str(time_in_force or "").strip().upper()
    if tif_auto_cancel:
        if tif == "IOC":
            return fi18n("ui.backend.text.ioc_not_filled_auto_cancelled")
        if tif == "FOK":
            return fi18n("ui.backend.text.fok_not_fully_filled_cancelled")
    if seen_live_on_exchange:
        if post_only:
            return fi18n("ui.backend.text.post_only_order_external_cancelled")
        return fi18n("ui.backend.text.exchange_order_external_cancelled")
    return fi18n("ui.backend.text.terminal_cancel_source_unknown_order")




def limit_normalize_time_in_force(raw):
    v = str(raw or "").strip().upper()
    if v in {"POST_ONLY", "POSTONLY", "GTX"}:
        return "PO"
    if v in {"IOC", "FOK", "PO"}:
        return v
    return "GTC"


def limit_normalize_execution_mode(raw):
    return "MARKET" if str(raw or "").strip().upper() == "MARKET" else "LIMIT"


def limit_normalize_market_slippage_type(raw):
    v = str(raw or "").strip().upper()
    if v in {"DISTANCE", "RATIO"}:
        return v
    return "NONE"


async def limit_build_market_slippage_limit_price(
    adapter,
    symbol,
    side,
    fallback_price,
    slippage_type,
    slippage_value,
    task_id,
):
    ref_price = limit_to_float(fallback_price, 0.0)
    ref_source = "latest"
    client = getattr(adapter, "client", None)

    try:
        if client and hasattr(client, "fetch_order_book"):
            order_book = await client.fetch_order_book(symbol, limit=5)
            bids = order_book.get("bids") or []
            asks = order_book.get("asks") or []
            best_bid = limit_to_float(bids[0][0] if bids else 0.0, 0.0)
            best_ask = limit_to_float(asks[0][0] if asks else 0.0, 0.0)
            if side == "BUY" and best_ask > 0:
                ref_price = best_ask
                ref_source = "ask1"
            elif side == "SELL" and best_bid > 0:
                ref_price = best_bid
                ref_source = "bid1"
    except Exception:
        pass

    dlog(
        task_id,
        log_message(
            'strategies_limit_in_exchange.limit_build_market_slippage_limit_price_02',
            f"{fmt_price(ref_price)}",
            f"{ref_source}",
            f"{side}",
        ),
    )

    if slippage_type == "DISTANCE":
        limit_price = ref_price + slippage_value if side == "BUY" else ref_price - slippage_value
    else:
        ratio = slippage_value / 100.0
        limit_price = ref_price * (1.0 + ratio) if side == "BUY" else ref_price * (1.0 - ratio)

    if limit_price <= 0:
        raise ValueError(fi18n("ui.backend.text.slippage_ioc_price_invalid"))

    dlog(
        task_id,
        log_message(
            'strategies_limit_in_exchange.limit_build_market_slippage_limit_price_01',
            f"{fmt_price(limit_price)}",
            f"{slippage_type}",
            f"{slippage_value}",
        ),
    )
    return limit_price


async def limit_get_reference_price(adapter, exchange_id, symbol_input, real_symbol, market_type, task_id):
    current_price = await feed.get_price(
        exchange_id,
        symbol_input,
        task_id=task_id,
        market_type=market_type,
    )
    current_price = limit_to_float(current_price, 0.0)
    if current_price > 0:
        return current_price
    try:
        current_price = limit_to_float(await adapter.get_mark_price(real_symbol), 0.0)
    except Exception:
        current_price = 0.0
    if current_price > 0:
        return current_price
    try:
        current_price = limit_to_float(await adapter.get_rest_price(real_symbol, market_type=market_type), 0.0)
    except Exception:
        current_price = 0.0
    return current_price


def limit_to_cn_error(err_msg, post_only=False, time_in_force=""):
    msg = str(err_msg or "")
    lower = msg.lower()
    tif = str(time_in_force or "").strip().upper()
    immediate_rejection = immediate_order_rejection_message(msg, tif)
    if immediate_rejection:
        return immediate_rejection

    if (
        '"label":"invalid_key"' in lower
        or "invalid key provided" in lower
        or "reason: unauthorized" in lower
        or " 401 " in f" {lower} "
    ):
        return fi18n("ui.backend.text.gate_api_auth_failed")

    if post_only and is_post_only_rejection(msg, context="limit"):
        return fi18n("ui.backend.text.post_only_would_take_rejected")

    # Insufficient-funds cases take precedence over generic handling.
    if "code=-2019" in lower or "margin is insufficient" in lower:
        return fi18n("ui.backend.text.order_failed_insufficient_margin")
    if "insufficient margin" in lower:
        return fi18n("ui.backend.text.order_failed_insufficient_margin")
    if is_insufficient_funds_error(msg, context="limit"):
        return fi18n("ui.backend.text.order_failed_insufficient_balance")

    # Exchange price limits
    if "code=-4016" in lower or "can't be higher than" in lower:
        m = re.search(r"higher than\s*([0-9.]+)", msg, flags=re.IGNORECASE)
        if m:
            return fi18n("ui.backend.text.limit_price_too_high_exchange_max", {"p0": m.group(1)})
        return fi18n("ui.backend.text.limit_price_too_high_exchange_max_unknown")
    if "code=-4017" in lower or "can't be lower than" in lower:
        m = re.search(r"lower than\s*([0-9.]+)", msg, flags=re.IGNORECASE)
        if m:
            return fi18n("ui.backend.text.limit_price_too_low_exchange_min", {"p0": m.group(1)})
        return fi18n("ui.backend.text.limit_price_too_low_exchange_min_unknown")

    # Quantity limits
    if "code=-4005" in lower or "quantity greater than max quantity" in lower:
        return fi18n("ui.backend.text.order_quantity_exceeds_exchange_max")

    # Maximum leveraged position limits
    if (
        "code=-2027" in lower
        or "maximum allowable position" in lower
        or ("allowable position" in lower and "leverage" in lower)
    ):
        return fi18n("ui.backend.text.order_failed_leverage_position_limit")

    if is_post_only_rejection(msg, context="limit_unconditional"):
        return fi18n("ui.backend.text.post_only_would_take_rejected")

    if post_only and is_post_only_rejection(msg, context="limit"):
        return fi18n("ui.backend.text.post_only_rejected_maker")

    # Pass through unknown exchange errors rather than masking them with broad messages.
    return msg or fi18n("ui.backend.text.limit_order_failed_unknown")


def limit_should_print_traceback(err_msg, *, post_only=False, time_in_force=""):
    raw = str(err_msg or "")
    normalized = limit_to_cn_error(raw, post_only=post_only, time_in_force=time_in_force)
    if normalized and normalized != raw:
        return False
    if post_only and is_post_only_rejection(raw, context="limit"):
        return False
    return True


async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    adapter = None
    order_id = None
    fill_evidence_failed = False
    contract_size = 1.0
    seen_live_on_exchange = False
    real_symbol = ""

    exchange_id = str(kwargs.get("exchange") or "").strip().lower()
    account = kwargs.get("account")
    market_type = normalize_market_type(kwargs.get("marketType") or kwargs.get("market_type"))
    base_currency = str(kwargs.get("symbol") or "").strip().upper()
    quote_currency = str(kwargs.get("quote_currency") or kwargs.get("quoteCurrency") or "").strip().upper()
    symbol_input = limit_build_symbol(
        exchange_id,
        base_currency,
        quote_currency,
        hyperliquid_dex_type=kwargs.get("hyperliquid_dex_type") or kwargs.get("hyperliquidDexType"),
        market_type=market_type,
    )

    side = str(kwargs.get("side") or "BUY").strip().upper()
    action = str(kwargs.get("action") or "OPEN").strip().upper()
    order_mode = str(kwargs.get("orderMode") or "BY_QUOTE").strip().upper()

    amount = limit_to_float(kwargs.get("amount"), 0.0)
    trigger_price = limit_to_float(kwargs.get("triggerPrice"), 0.0)
    trigger_condition = str(kwargs.get("triggerCondition") or ">=").strip()
    limit_execution_mode = limit_normalize_execution_mode(
        kwargs.get("limitExecutionMode") or kwargs.get("limit_execution_mode")
    )
    limit_price = limit_to_float(kwargs.get("limitPrice", kwargs.get("price")), 0.0)
    market_slippage_type = limit_normalize_market_slippage_type(
        kwargs.get("marketSlippageType", kwargs.get("market_slippage_type"))
    )
    market_slippage_value = limit_to_float(
        kwargs.get("marketSlippageValue", kwargs.get("market_slippage_value")),
        0.0,
    )
    if market_slippage_value <= 0:
        market_slippage_type = "NONE"
        market_slippage_value = 0.0
    use_market_slippage = (
        limit_execution_mode == "MARKET"
        and market_slippage_type != "NONE"
        and market_slippage_value > 0
    )
    post_only = limit_as_bool(kwargs.get("postOnly"))
    time_in_force = limit_normalize_time_in_force(kwargs.get("timeInForce", kwargs.get("time_in_force")))
    if post_only:
        time_in_force = "PO"
    if time_in_force == "PO":
        post_only = True

    log_id = f"LIMIT-{task_id}"

    tasks_db[task_id]["realtime_stats"] = {
        "order_id": None,
        "trigger_price": trigger_price,
        "current_price": 0.0,
        "order_start_price": 0.0,
        "limit_price": limit_price,
        "price_target": limit_price,
        "filled_qty": 0.0,
        "filled_price": 0.0,
        "target_qty": 0.0,
        "post_only": post_only,
        "time_in_force": "IOC" if use_market_slippage else time_in_force,
        "limit_execution_mode": limit_execution_mode,
    }

    if limit_execution_mode == "LIMIT" and limit_price <= 0:
        tasks_db[task_id]["status"] = "FAILED"
        tasks_db[task_id]["error"] = fi18n("ui.backend.text.limit_price_invalid")
        return
    if amount <= 0:
        tasks_db[task_id]["status"] = "FAILED"
        tasks_db[task_id]["error"] = fi18n("ui.backend.text.order_qty_invalid")
        return
    if not market_type:
        tasks_db[task_id]["status"] = "FAILED"
        tasks_db[task_id]["error"] = fi18n(
            "ui.backend.text.market_type_invalid_supported",
            {"p0": get_supported_market_type_text()},
        )
        return

    await feed.subscribe(exchange_id, symbol_input, task_id=task_id, account_name=account,
                         intent=kwargs.get("feedMode"), market_type=market_type)

    try:
        tasks_db[task_id]["status"] = "WAITING" if trigger_price > 0 else "RUNNING"

        adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
        await adapter.init_client()
        await adapter.client.load_markets()

        market_info = await get_task_market_info(adapter, symbol_input)
        real_symbol = market_info["symbol"]
        step_size = market_info["step_size"]
        tick_size = market_info["tick_size"]
        contract_size = limit_to_float(market_info.get("contract_size"), 1.0)

        if trigger_price > 0:
            while not cancel_event.is_set():
                if consume_skip_builtin_activation(tasks_db[task_id]):
                    tasks_db[task_id]["status"] = "RUNNING"
                    break
                current_price = await feed.get_price(
                    exchange_id,
                    symbol_input,
                    task_id=task_id,
                    account_name=account,
                    market_type=market_type,
                )
                tasks_db[task_id]["realtime_stats"]["current_price"] = current_price
                if limit_trigger_hit(limit_to_float(current_price), trigger_condition, trigger_price):
                    break
                await asyncio.sleep(0.5)

            if cancel_event.is_set():
                tasks_db[task_id]["status"] = "CANCELLED"
                tasks_db[task_id]["error"] = fi18n("ui.backend.text.task_cancelled")
                return

        reference_price = 0.0
        if limit_execution_mode == "MARKET" or order_mode == "BY_QUOTE":
            reference_price = await limit_get_reference_price(
                adapter,
                exchange_id,
                symbol_input,
                real_symbol,
                market_type,
                task_id,
            )
            if reference_price > 0:
                tasks_db[task_id]["realtime_stats"]["current_price"] = reference_price
                if float(tasks_db[task_id]["realtime_stats"].get("order_start_price") or 0.0) <= 0:
                    tasks_db[task_id]["realtime_stats"]["order_start_price"] = reference_price

        qty_basis_price = limit_price if limit_execution_mode == "LIMIT" else reference_price
        native_quote_market_buy = (
            limit_execution_mode == "MARKET"
            and not use_market_slippage
            and market_type == "SPOT"
            and side == "BUY"
            and order_mode == "BY_QUOTE"
            and exchange_id in {"binance", "okx", "bybit", "gateio", "bitget"}
        )
        if use_market_slippage:
            if reference_price <= 0:
                raise ValueError(fi18n("ui.backend.text.market_order_reference_price_invalid"))
            limit_price = await limit_build_market_slippage_limit_price(
                adapter,
                real_symbol,
                side,
                reference_price,
                market_slippage_type,
                market_slippage_value,
                log_id,
            )
            post_only = False
            time_in_force = "IOC"
            tasks_db[task_id]["realtime_stats"]["limit_price"] = limit_price
            tasks_db[task_id]["realtime_stats"]["time_in_force"] = time_in_force
            tasks_db[task_id]["realtime_stats"]["post_only"] = False
            if order_mode == "BY_QUOTE":
                quote_qty_basis_price = max(
                    limit_to_float(reference_price, 0.0),
                    limit_to_float(limit_price, 0.0),
                )
                if quote_qty_basis_price > 0:
                    qty_basis_price = quote_qty_basis_price
                    tasks_db[task_id]["realtime_stats"]["quote_qty_basis_price"] = quote_qty_basis_price
                    dlog(
                        log_id,
                        log_message('strategies_limit_in_exchange.run_13', f"{fmt_price(quote_qty_basis_price)}"),
                    )
        if order_mode == "BY_QUOTE":
            if qty_basis_price <= 0:
                if native_quote_market_buy:
                    qty_coin = 0.0
                else:
                    raise ValueError(
                        fi18n("ui.backend.text.market_order_reference_price_invalid")
                        if limit_execution_mode == "MARKET"
                        else fi18n("ui.backend.text.limit_price_invalid")
                    )
            else:
                qty_coin = amount / qty_basis_price
        else:
            qty_coin = amount
        if qty_coin <= 0:
            if not native_quote_market_buy:
                raise ValueError(fi18n("ui.backend.text.order_qty_invalid"))

        qty_order = limit_to_float(adjust_coin_quantity(adapter, qty_coin, market_info), 0.0)
        allow_quote_market_buy_without_base_qty = native_quote_market_buy
        tasks_db[task_id]["realtime_stats"]["target_qty"] = qty_order

        if qty_order <= 0 and not allow_quote_market_buy_without_base_qty:
            raise ValueError(fi18n("ui.backend.text.quantity_below_min_precision", {"p0": step_size}))

        if use_market_slippage:
            dlog(
                log_id,
                log_message(
                    'strategies_limit_in_exchange.run_12',
                    f"{qty_order if qty_order > 0 else qty_coin}",
                    f"{qty_coin}",
                    f"{limit_fmt_plain_num(step_size)}",
                ),
            )

        if limit_execution_mode == "MARKET":
            tasks_db[task_id]["status"] = "RUNNING"
            market_status = ""

            def market_order_update(snapshot):
                nonlocal order_id, market_status
                order_id = snapshot["order_id"]
                market_status = snapshot["status"]
                tasks_db[task_id]["realtime_stats"].update({
                    "order_id": order_id,
                    "filled_qty": snapshot["filled_qty"],
                    "filled_price": snapshot["avg_price"],
                    "execution_identity": snapshot["execution_identity"],
                })

            market_limit_price = float(adjust_price(limit_price, tick_size)) if use_market_slippage else 0.0
            if use_market_slippage and market_limit_price <= 0:
                raise ValueError(fi18n("ui.backend.text.slippage_ioc_price_invalid"))
            execution_result = await driver_execute_order(
                exchange_id, adapter.client, real_symbol, side, action, qty_order,
                mode="MARKET", market_type=market_type,
                step_size=step_size, tick_size=tick_size,
                task_id=log_id, cancel_event=cancel_event,
                limit_price=market_limit_price,
                time_in_force="IOC" if use_market_slippage else "",
                quote_amount=amount if order_mode == "BY_QUOTE" and not use_market_slippage else 0.0,
                reference_price=reference_price,
                order_update=market_order_update,
            )
            filled_coin, avg_price = execution_result
            tasks_db[task_id]["realtime_stats"].update({
                "filled_qty": filled_coin, "filled_price": avg_price,
                "execution_identity": getattr(execution_result, "execution_identity", "") or "taker",
            })
            if filled_coin > 0:
                full = has_reached_fill_target(filled_coin, qty_order)
                tasks_db[task_id]["status"] = "COMPLETED" if full else "PARTIAL"
                if use_market_slippage and full:
                    tasks_db[task_id]["error"] = fi18n("ui.backend.text.limit_ioc_fully_filled")
                elif use_market_slippage:
                    tasks_db[task_id]["error"] = limit_build_ioc_partial_error(
                        order_mode=order_mode, requested_amount=amount,
                        target_coin=qty_order, filled_coin=filled_coin, avg_price=avg_price,
                        base_currency=base_currency, quote_currency=quote_currency,
                        price_hint=market_limit_price,
                    )
                elif not full:
                    tasks_db[task_id]["error"] = limit_build_market_partial_error(filled_coin, qty_order)
            else:
                tasks_db[task_id]["status"] = "CANCELLED" if cancel_event.is_set() else "FAILED"
                tasks_db[task_id]["error"] = (
                    fi18n("ui.backend.text.task_cancelled") if cancel_event.is_set()
                    else fi18n("ui.backend.text.ioc_not_filled_auto_cancelled")
                    if use_market_slippage and market_status == "CANCELLED"
                    else limit_build_market_unfilled_error(
                        qty_order if qty_order > 0 else qty_coin,
                        cancelled=market_status == "CANCELLED",
                    )
                )
            return

        price_driver = limit_to_float(adjust_price(limit_price, tick_size), 0.0)
        if price_driver <= 0:
            raise ValueError(fi18n("ui.backend.text.price_below_min_precision", {"p0": tick_size}))

        tasks_db[task_id]["status"] = "RUNNING"

        place_kwargs = {"timeInForce": time_in_force}
        if post_only:
            place_kwargs["postOnly"] = True

        order_id = await submit_order_unless_stopped(
            cancel_event,
            adapter.place_limit_common,
            real_symbol,
            side,
            qty_order,
            price_driver,
            action=action,
            **place_kwargs,
        )
        tasks_db[task_id]["realtime_stats"]["order_id"] = order_id
        dlog(
            log_id,
            log_message(
                'strategies_limit_in_exchange.run_11',
                f"{real_symbol}",
                f"{side}",
                f"{qty_order}",
                f"{price_driver}",
                f"{time_in_force}",
                f"{order_id}",
            ),
        )

        while not cancel_event.is_set():
            current_price = await feed.get_price(
                exchange_id,
                symbol_input,
                task_id=task_id,
                account_name=account,
                market_type=market_type,
            )
            tasks_db[task_id]["realtime_stats"]["current_price"] = current_price

            snap = await limit_fetch_order_snapshot(adapter, real_symbol, order_id, contract_size)
            order_status = limit_normalize_order_status(snap.get("status"))
            snapshot_tif = limit_pick_time_in_force(snap, time_in_force)
            raw_exchange_status = limit_pick_raw_status(snap)
            tif_auto_cancel = limit_is_tif_auto_cancel(snap, time_in_force, order_status)
            filled_coin = limit_snapshot_filled_coin(snap, contract_size)
            avg_price = limit_to_float(snap.get("average"), 0.0)
            execution_identity = (
                limit_hardcoded_execution_identity(limit_execution_mode, time_in_force, post_only)
                or str(snap.get("execution_identity") or "").strip()
            )

            if filled_coin > 0:
                publish_cumulative_fill(tasks_db[task_id]["realtime_stats"], filled_coin, avg_price)
                if execution_identity:
                    tasks_db[task_id]["realtime_stats"]["execution_identity"] = execution_identity
            if raw_exchange_status:
                tasks_db[task_id]["realtime_stats"]["exchange_order_raw_status"] = raw_exchange_status
            if snapshot_tif:
                tasks_db[task_id]["realtime_stats"]["exchange_order_tif"] = snapshot_tif

            if order_status == "FILLED":
                full = has_reached_fill_target(filled_coin, qty_order)
                tasks_db[task_id]["status"] = "COMPLETED" if full else "PARTIAL"
                if not full:
                    tasks_db[task_id]["error"] = fi18n("ui.backend.text.order_not_fully_filled")
                    break
                if time_in_force == "IOC":
                    tasks_db[task_id]["error"] = fi18n("ui.backend.text.limit_ioc_fully_filled")
                    dlog(log_id, log_message('strategies_limit_in_exchange.run_10', f"{filled_coin:.6f}", f"{base_currency}"))
                elif time_in_force == "FOK":
                    tasks_db[task_id]["error"] = fi18n("ui.backend.text.limit_fok_fully_filled")
                    dlog(log_id, log_message('strategies_limit_in_exchange.run_09', f"{filled_coin:.6f}", f"{base_currency}"))
                break

            if order_status == "CANCELLED":
                if has_reached_fill_target(filled_coin, qty_order):
                    tasks_db[task_id]["status"] = "COMPLETED"
                    break
                reason = describe_terminal_order(
                    exchange_id, snap, partial=filled_coin > 0,
                )
                established_partial = filled_coin > 0 and (
                    (time_in_force == "IOC" and reason == fi18n("ui.backend.text.terminal_ioc_remainder"))
                    or (time_in_force == "FOK" and reason == fi18n("ui.backend.text.fok_not_fully_filled_cancelled"))
                )
                if reason and not established_partial:
                    tasks_db[task_id]["exchange_terminal_reason"] = reason
                if filled_coin > 0:
                    if time_in_force == "IOC":
                        tasks_db[task_id]["status"] = "PARTIAL"
                        tasks_db[task_id]["error"] = limit_build_ioc_partial_error(
                            order_mode=order_mode,
                            requested_amount=amount,
                            target_coin=qty_order,
                            filled_coin=filled_coin,
                            avg_price=avg_price,
                            base_currency=base_currency,
                            quote_currency=quote_currency,
                            price_hint=price_driver,
                        )
                        dlog(
                            log_id,
                            log_message('strategies_limit_in_exchange.run_08', f"{filled_coin:.6f}", f"{base_currency}"),
                        )
                    elif time_in_force == "FOK":
                        # FOK should fill completely or cancel; report partial fills as an abnormal partial execution.
                        tasks_db[task_id]["status"] = "PARTIAL"
                        tasks_db[task_id]["error"] = fi18n(
                            "ui.backend.text.limit_fok_unexpected_partial",
                            {"p0": limit_fmt_plain_num(filled_coin), "p1": base_currency},
                        )
                        dlog(
                            log_id,
                            log_message('strategies_limit_in_exchange.run_07', f"{filled_coin:.6f}", f"{base_currency}"),
                        )
                    else:
                        tasks_db[task_id]["status"] = "PARTIAL"
                        if not tasks_db[task_id].get("error"):
                            tasks_db[task_id]["error"] = fi18n("ui.backend.text.order_not_fully_filled")
                else:
                    tasks_db[task_id]["status"] = "FAILED"
                    cancel_reason = reason or limit_build_cancel_reason(
                        post_only=post_only,
                        time_in_force=snapshot_tif,
                        seen_live_on_exchange=seen_live_on_exchange,
                        tif_auto_cancel=tif_auto_cancel,
                    )
                    tasks_db[task_id]["error"] = cancel_reason
                    if tif_auto_cancel and snapshot_tif == "IOC":
                        dlog(log_id, log_message('strategies_limit_in_exchange.run_05'))
                    elif tif_auto_cancel and snapshot_tif == "FOK":
                        dlog(log_id, log_message('strategies_limit_in_exchange.run_04'))
                    elif seen_live_on_exchange:
                        dlog(log_id, log_message('strategies_limit_in_exchange.run_06', f"{cancel_reason}"))
                    elif time_in_force == "IOC":
                        dlog(log_id, log_message('strategies_limit_in_exchange.run_05'))
                    elif time_in_force == "FOK":
                        dlog(log_id, log_message('strategies_limit_in_exchange.run_04'))
                    elif post_only:
                        dlog(log_id, log_message('strategies_limit_in_exchange.run_03'))
                    else:
                        dlog(log_id, log_message('strategies_limit_in_exchange.run_02', f"{cancel_reason}"))
                break

            tasks_db[task_id]["status"] = "RUNNING"
            if order_status == "OPEN":
                seen_live_on_exchange = True
            await asyncio.sleep(1.0)

    except OrderSubmissionStopped:
        tasks_db[task_id]["status"] = "CANCELLED"
        tasks_db[task_id]["error"] = fi18n("ui.backend.text.task_cancelled")
    except FillEvidenceError as e:
        fill_evidence_failed = True
        e.fail_task(tasks_db[task_id])
    except Exception as e:
        if post_only and is_post_only_rejection(e, context="limit"):
            tasks_db[task_id]["status"] = "FAILED"
            tasks_db[task_id]["error"] = limit_to_cn_error(e, post_only=True, time_in_force=time_in_force)
            dlog(log_id, log_message('strategies_limit_in_exchange.run_01'))
        else:
            if limit_should_print_traceback(e, post_only=post_only, time_in_force=time_in_force):
                traceback.print_exc()
            tasks_db[task_id]["status"] = "FAILED"
            tasks_db[task_id]["error"] = limit_to_cn_error(
                e,
                post_only=post_only,
                time_in_force=time_in_force,
            )
    finally:
        if cancel_event.is_set() and order_id and adapter and limit_execution_mode != "MARKET" and not fill_evidence_failed:
            try:
                async def fetch_final_order():
                    stats = tasks_db[task_id]["realtime_stats"]
                    row = await limit_fetch_order_snapshot(adapter, real_symbol, order_id, contract_size,
                        known_quantity=stats.get("filled_qty"), known_average=stats.get("filled_price"))
                    publish_cumulative_fill(stats, row["filled_coin"], row["average"])
                    return row

                snap = await confirm_order_cancel(
                    fetch_final_order,
                    lambda: adapter.cancel_order(real_symbol, order_id),
                    lambda row: limit_normalize_order_status(row.get("status")) in {"FILLED", "CANCELLED", "FAILED"},
                )
                if snap is None:
                    raise RuntimeError(fi18n("ui.backend.text.order_cancel_unconfirmed", {"order": str(order_id)}))
                filled_coin = limit_snapshot_filled_coin(snap, contract_size)
                if limit_normalize_order_status(snap.get("status")) == "CANCELLED":
                    reason = terminal_order_reason_before_cancel(exchange_id, snap, partial=filled_coin > 0)
                    if reason:
                        tasks_db[task_id]["exchange_terminal_reason"] = reason
                if filled_coin > 0:
                    execution_identity = (
                        limit_hardcoded_execution_identity(limit_execution_mode, time_in_force, post_only)
                        or str(snap.get("execution_identity") or "").strip()
                    )
                    if execution_identity:
                        tasks_db[task_id]["realtime_stats"]["execution_identity"] = execution_identity
                    publish_cumulative_fill(tasks_db[task_id]["realtime_stats"], filled_coin, snap.get("average"))
                    if tasks_db[task_id].get("status") != "FAILED":
                        terminal = limit_normalize_order_status(snap.get("status")) in {"FILLED", "CANCELLED", "FAILED"}
                        tasks_db[task_id]["status"] = "COMPLETED" if terminal and has_reached_fill_target(filled_coin, qty_order) else "PARTIAL"
                    if tasks_db[task_id].get("status") == "COMPLETED":
                        tasks_db[task_id].pop("error", None)
                    elif not tasks_db[task_id].get("error"):
                        tasks_db[task_id]["error"] = fi18n("ui.backend.text.manual_cancel_order_partial")
                elif tasks_db[task_id].get("status") not in {"COMPLETED", "FAILED", "PARTIAL"}:
                    tasks_db[task_id]["status"] = "CANCELLED"
                    tasks_db[task_id]["error"] = tasks_db[task_id].get("error") or fi18n("ui.backend.text.manual_cancel")
            except FillEvidenceError as e:
                e.fail_task(tasks_db[task_id])
            except Exception as e:
                tasks_db[task_id]["status"] = "FAILED"
                tasks_db[task_id]["error"] = str(e)

        if cancel_event.is_set() and not order_id and tasks_db[task_id].get("status") == "WAITING":
            tasks_db[task_id]["status"] = "CANCELLED"
            tasks_db[task_id]["error"] = fi18n("ui.backend.text.manual_cancel")

        await feed.unsubscribe(exchange_id, symbol_input, task_id=task_id, account_name=account, market_type=market_type)
        if adapter:
            await adapter.close_client()
