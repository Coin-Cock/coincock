"""Spot and futures BTD with local reverse tracking and the shared order driver after triggering."""

from main_app.log_text import log_message
import asyncio
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
from exchanges.fill_confirmation import FillEvidenceError
from exchanges.core.fill_progress import publish_cumulative_fill, publish_fill_progress
from functools import partial
import math
from decimal import Decimal

import order_driver
from exchanges.core.symbol_input import build_exchange_symbol_input
from exchanges.utils import dlog, get_exchange_adapter
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_app.frontend_i18n import parse_frontend_i18n
from main_modules.module_limit_chase_settings import get_limit_chase_policy
from market_feed import feed
from methods.method_fill_target import (
    build_fill_completion_log_message,
    build_fill_target,
    build_fill_target_log_message,
    classify_fill_completion,
    extract_fill_qty_unit,
)
from methods.method_rsi import calculate_kline_rsi, merge_rsi_klines
from strategies.btd_tracking import BTDTracking, can_skip_btd_activation, validate_btd_params
from strategies.builtin_activation_control import consume_skip_builtin_activation

can_skip_builtin_activation = can_skip_btd_activation


async def _wait(cancel_event, seconds):
    try:
        await asyncio.wait_for(cancel_event.wait(), timeout=seconds)
    except asyncio.TimeoutError:
        pass


async def _read_rsi(adapter, symbol, params, candles):
    rows = await adapter.get_klines(
        symbol=symbol, interval=params["rsiTimeframe"], limit=200 if not candles else 5,
    )
    retained = merge_rsi_klines(candles.values(), rows)
    candles.clear()
    candles.update((row[0], row) for row in retained)
    return calculate_kline_rsi(retained)


def _cancel_task(task):
    filled = float(task.get("realtime_stats", {}).get("filled_qty", 0))
    task["status"] = "PARTIAL" if filled > 0 else "CANCELLED"
    task["error"] = fi18n("ui.backend.text.manual_stop_partial_filled" if filled > 0 else "ui.backend.text.manual_stop")


async def _execute(task_id, task, params, adapter, client, symbol_input, price, cancel_event):
    stats = task["realtime_stats"]
    info = await get_task_market_info(adapter, symbol_input)
    if cancel_event.is_set():
        _cancel_task(task)
        return
    requested = Decimal(str(params["amount"]))
    if params["orderMode"] == "BY_QUOTE":
        requested /= Decimal(str(price))
    target = build_fill_target(
        adapter, requested, exchange_id=params["exchange"], market_type=params["marketType"],
        action=params.get("action", ""), market_info=info, reference_price=price,
    )
    quantity = float(target["target_coin_qty"])
    if quantity <= 0:
        raise ValueError(fi18n("ui.backend.text.order_amount_below_exchange_min"))
    stats["target_qty"] = quantity
    task["status"] = "SETTLING"
    stats["progress_phase"] = "LOCAL_EXECUTING"
    task["progress"] = fi18n("ui.backend.text.placing_order")
    log_tag = f"BTD-{task_id[-6:]}"
    unit = extract_fill_qty_unit(params["symbol"])
    dlog(log_tag, build_fill_target_log_message(quantity, unit))
    timeout, behavior = get_limit_chase_policy()
    quote_amount = float(params["amount"]) if (
        params["marketType"] == "SPOT" and params["orderMode"] == "BY_QUOTE" and params["side"] == "BUY"
        and params["exchange"] in {"binance", "bybit", "gateio", "bitget"}
    ) else 0.0
    result = await order_driver.execute_order(
        exchange=params["exchange"], client=client, symbol=info["symbol"],
        side=params["side"], action=params.get("action", ""), amount=quantity,
        mode="LIMIT_CHASE" if params["executionMethod"] == "CHASE" else "MARKET",
        market_type=params["marketType"], timeout=timeout, timeout_behavior=behavior,
        step_size=info["step_size"], tick_size=info["tick_size"], task_id=log_tag,
        cancel_event=cancel_event, chase_interval=1.0, quote_amount=quote_amount,
        reference_price=price, feed_task_id=task_id, account_name=params["account"],
        reference_symbol=symbol_input,
        fill_update=partial(publish_fill_progress, stats),
    )
    filled, avg = result
    if result.priced_fill is not None:
        publish_fill_progress(stats, filled, *result.priced_fill)
    else:
        publish_cumulative_fill(stats, filled, avg)
    stats.update({
        "avg_price": stats.get("filled_price", 0.0),
        "filled_at": float(avg), "fill_reconcile_source": "execution_result",
    })
    if filled > 0:
        stats["execution_identity"] = getattr(result, "execution_identity", "") or (
            "maker" if params["executionMethod"] == "CHASE" else "taker"
        )
        stats["fills"] = list(getattr(result, "fills", []))
    state = classify_fill_completion(adapter, filled, quantity, market_info=info)
    dlog(log_tag, build_fill_completion_log_message(filled, quantity, state, unit))
    if state == "FULL":
        task["status"] = "COMPLETED"
        stats["progress_phase"] = "LOCAL_FULL"
        task["progress"] = fi18n("strategy.strategy_btd.text.execution_completed")
    elif state == "PARTIAL":
        task["status"] = "PARTIAL"
        stats["progress_phase"] = "LOCAL_PARTIAL"
        task["error"] = fi18n("ui.backend.text.manual_stop_partial_filled" if cancel_event.is_set() else "ui.backend.text.execution_exception_partial")
    elif cancel_event.is_set():
        _cancel_task(task)
    else:
        task["status"] = "FAILED"
        stats["progress_phase"] = "LOCAL_FAILED"
        task["error"] = fi18n("ui.backend.text.order_failed")


async def run(task_id, tasks_db, cancel_event, **kwargs):
    task = tasks_db[task_id]
    adapter = None
    dynamic_order = None
    subscribed = False
    symbol_input = ""
    log_tag = f"BTD-{task_id[-6:]}"
    params = dict(kwargs)
    task["realtime_stats"] = stats = {
        "current": 0.0, "current_price": 0.0, "rsi": None, "progress_phase": "INIT",
        "filled_qty": 0.0, "filled_price": 0.0, "avg_price": 0.0, "target_qty": 0.0,
        "extreme": 0.0, "extreme_price": 0.0, "trigger": 0.0, "trigger_price": 0.0,
    }
    try:
        validate_btd_params(params)
        if cancel_event.is_set():
            _cancel_task(task)
            return
        tracker = BTDTracking(params)
        symbol_input = build_exchange_symbol_input(
            params["exchange"], params["symbol"], params["quote_currency"],
            hyperliquid_dex_type=params.get("hyperliquid_dex_type"), market_type=params["marketType"],
        )
        adapter = await get_exchange_adapter(params["exchange"], params["account"], market_type=params["marketType"])
        client = await adapter.init_client()
        # A subscription can partially succeed before failing; release it by task identity during cleanup.
        subscribed = True
        await feed.subscribe(
            params["exchange"], symbol_input, task_id=task_id, market_type=params["marketType"],
            account_name=params["account"], price_type="LAST",
        )
        candles = {}
        task["status"] = "WAITING"
        while not cancel_event.is_set():
            if dynamic_order is not None and await dynamic_order.poll():
                return
            raw_price = await feed.get_price(
                params["exchange"], symbol_input, task_id=task_id, price_type="LAST",
            )
            price = float(raw_price or 0)
            if not math.isfinite(price) or price <= 0:
                stats["progress_phase"] = "LOCAL_WAITING_MARKET"
                task["progress"] = fi18n("ui.backend.text.waiting_market_data")
                await _wait(cancel_event, 0.5)
                continue
            stats.update({"current": price, "current_price": price})
            skip = not tracker.activated and consume_skip_builtin_activation(task)
            rsi = None
            if not tracker.activated and tracker.rsi_mode != "NONE" and not skip:
                try:
                    rsi = await _read_rsi(adapter, symbol_input, params, candles)
                    stats["rsi"] = rsi
                except Exception as exc:
                    dlog(log_tag, log_message('strategies_btd.run_06', f"{exc}"))
            if cancel_event.is_set():
                break
            fire = tracker.observe(price, rsi=rsi, skip=skip)
            stats.update({
                "initial_price": float(tracker.initial), "activation_wait_direction": (
                    "UP" if tracker.highest else "DOWN"
                ) if tracker.waits_for_price else "NOW",
                "extreme": float(tracker.extreme), "extreme_price": float(tracker.extreme),
                "trigger": float(tracker.trigger), "trigger_price": float(tracker.trigger),
                "progress_phase": "LOCAL_TRACKING" if tracker.activated else "LOCAL_WAITING",
            })
            task["status"] = "RUNNING" if tracker.activated else "WAITING"
            task["progress"] = fi18n("strategy.strategy_btd.text.tracking_progress", {
                "current": price, "extreme": float(tracker.extreme), "trigger": float(tracker.trigger),
            }) if tracker.activated else fi18n("ui.backend.text.waiting_activation")
            if tracker.activated and params["executionMethod"] == "DYNAMIC":
                if dynamic_order is None:
                    from strategies.btd_dynamic import BTDDynamicOrder
                    info = await get_task_market_info(adapter, symbol_input)
                    dynamic_order = BTDDynamicOrder(task_id, task, params, adapter, info, cancel_event)
                await dynamic_order.maintain(tracker.trigger)
                stats["progress_phase"] = "LOCAL_DYNAMIC"
                if dynamic_order.done:
                    return
            elif fire:
                dlog(log_tag, log_message(
                    'strategies_btd.run_05',
                    f"{params['side']}",
                    f"{tracker.extreme}",
                    f"{tracker.trigger}",
                    f"{price}",
                ))
                await _execute(task_id, task, params, adapter, client, symbol_input, price, cancel_event)
                return
            await _wait(cancel_event, 0.5)
        _cancel_task(task)
    except asyncio.CancelledError:
        _cancel_task(task)
    except FillEvidenceError as exc:
        if dynamic_order is not None:
            dynamic_order.fail_task(exc)
        else:
            exc.fail_task(task)
    except Exception as exc:
        dlog(log_tag, log_message('strategies_btd.run_04', f"{exc}"))
        task["status"] = "PARTIAL" if stats["filled_qty"] > 0 else "FAILED"
        task["error"] = str(exc) if parse_frontend_i18n(str(exc)) else fi18n(
            "ui.backend.text.strategy_execution_crashed", {"p0": str(exc)},
        )
    finally:
        if dynamic_order is not None:
            try:
                await dynamic_order.close()
            except FillEvidenceError as exc:
                dynamic_order.fail_task(exc)
            except Exception as exc:
                if not stats.get("fill_evidence_error"):
                    task["status"] = "PARTIAL" if stats["filled_qty"] > 0 else "FAILED"
                    task["error"] = str(exc)
                dlog(log_tag, log_message('strategies_btd.run_03', f"{exc}"))
        try:
            if subscribed:
                await feed.unsubscribe(
                    params["exchange"], symbol_input, task_id=task_id, market_type=params["marketType"],
                    account_name=params["account"], price_type="LAST",
                )
        except Exception as exc:
            dlog(log_tag, log_message('strategies_btd.run_02', f"{exc}"))
        finally:
            if adapter is not None:
                try:
                    await adapter.close_client()
                except Exception as exc:
                    dlog(log_tag, log_message('strategies_btd.run_01', f"{exc}"))
