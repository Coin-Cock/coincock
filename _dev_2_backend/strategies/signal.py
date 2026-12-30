from main_app.log_text import log_message
from strategies.alert_modules.trigger_count import new_signal_triggers, start_signal_listening
from exchanges.order_errors import is_insufficient_funds_error, is_post_only_rejection
# strategies/signal.py | V2.3 - Shared exchange precision validation
import asyncio
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
from exchanges.fill_confirmation import FillEvidenceError
from exchanges.core.fill_progress import add_priced_execution, add_priced_fill, complete_fill_average, execution_priced_fill
import traceback
from datetime import datetime
from exchanges.core.symbol_input import build_exchange_symbol_input
from exchanges.utils import get_exchange_adapter, adjust_quantity, dlog, format_log_time_utc
from exchanges.quantity import adjust_coin_quantity, is_valid_coin_quantity
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_child_rollup import summarize_child_steps, upsert_child_step
from methods.method_fill_target import (
    build_fill_completion_log_message,
    build_fill_target,
    build_fill_target_log_message,
    classify_fill_completion,
    extract_fill_qty_unit,
    resolve_fill_target_rule,
)
import strategies.chase as chase_mod
from main_modules.module_limit_chase_settings import get_limit_chase_policy
import order_driver
from decimal import getcontext

getcontext().prec = 50

def signal_log(task_id, msg):
    t = format_log_time_utc(include_milliseconds=False)
    print(f"[{t}] [SIGNAL-{task_id[-6:]}] {msg}")


def signal_ensure_rollup_stats(task):
    stats = task.setdefault('realtime_stats', {})
    stats.setdefault('trigger_count', 0)
    stats.setdefault('actual_order_count', 0)
    stats.setdefault('insufficient_funds_miss_count', 0)
    stats.setdefault('insufficient_funds_child_records', {})
    stats.setdefault('child_step_records', {})
    stats.setdefault('inflight_count', 0)
    stats.setdefault('completed_child_count', 0)
    stats.setdefault('stop_accepting_triggers', False)
    stats.setdefault('stop_accepting_reason', "")
    stats.setdefault('filled_child_count', 0)
    stats.setdefault('filled_qty', 0.0)
    stats.setdefault('signal_filled_value_total', 0.0)
    stats.setdefault('target_qty', 0.0)
    stats.setdefault('signal_target_qty_total', 0.0)
    stats.setdefault('avg_price', 0.0)
    stats.setdefault('filled_price', 0.0)
    return stats


def signal_merge_banner(*parts):
    normalized = []
    seen = set()
    for part in parts:
        text = str(part or "").strip()
        if not text:
            continue
        if text in seen:
            continue
        seen.add(text)
        normalized.append(text)
    return "\n".join(normalized)


def signal_count_to_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def signal_build_execution_summary(stats, fallback_trigger_count=0):
    total_count = signal_count_to_int(stats.get('trigger_count'), fallback_trigger_count)
    actual_count = signal_count_to_int(stats.get('actual_order_count'), 0)
    miss_count = signal_count_to_int(stats.get('insufficient_funds_miss_count'), 0)
    if miss_count > 0:
        return fi18n(
            "ui.backend.text.pm_signal_execution_summary_with_miss",
            {"p0": total_count, "p1": actual_count, "p2": miss_count},
        )
    return fi18n("ui.backend.text.pm_signal_execution_summary", {"p0": total_count, "p1": actual_count})


def signal_merge_progress_with_summary(progress, summary):
    progress_text = str(progress or "").strip()
    summary_text = str(summary or "").strip()
    if not progress_text:
        return summary_text
    if not summary_text or summary_text in progress_text:
        return progress_text
    return fi18n("ui.backend.text.progress_with_summary", {"p0": progress_text, "p1": summary_text})


def signal_request_settling(task_id, tasks_db, *, reason="", progress_hint=""):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return
    if not progress_hint:
        progress_hint = fi18n("ui.backend.text.settling")
    stats = signal_ensure_rollup_stats(task)
    stats['stop_accepting_triggers'] = True
    if reason:
        stats['stop_accepting_reason'] = signal_merge_banner(stats.get('stop_accepting_reason'), reason)
        task['error'] = signal_merge_banner(task.get('error'), stats['stop_accepting_reason'])

    completed_child_count = int(stats.get('completed_child_count', 0) or 0)
    triggered_count = int(stats.get('trigger_count', 0) or 0)
    task['status'] = 'SETTLING'
    if triggered_count > 0:
        task['progress'] = fi18n(
            "ui.backend.text.progress_with_child_count",
            {"p0": progress_hint, "p1": completed_child_count, "p2": triggered_count},
        )
    else:
        task['progress'] = progress_hint


def signal_is_retryable_limit_chase_error(exc, **kwargs):
    execution_mode = str(kwargs.get('executionMode', 'LIMIT_CHASE') or '').strip().upper()
    return execution_mode == 'LIMIT_CHASE' and is_post_only_rejection(exc, context='chase')




def signal_market_quote_amount(exchange_id, market_type, order_mode, side, amount_value):
    exchange = str(exchange_id or '').strip().lower()
    if (
        str(market_type or '').strip().upper() == 'SPOT'
        and str(order_mode or '').strip().upper() == 'BY_QUOTE'
        and str(side or '').strip().upper() == 'BUY'
        and exchange in {'binance', 'bybit', 'gateio', 'bitget'}
    ):
        return float(amount_value or 0.0)
    return 0.0


def signal_finalize_rollup(task_id, tasks_db, *, final_progress, stop_reason=""):
    task = tasks_db[task_id]
    fill_error = task.get('realtime_stats', {}).get('fill_evidence_error')
    if fill_error:
        task['status'], task['error'] = 'FAILED', fill_error
        task['realtime_stats'].update(avg_price=0.0, filled_price=0.0)
        if task['realtime_stats'].get('fill_quantity_missing'):
            task['realtime_stats']['filled_qty'] = None
        return
    stats = signal_ensure_rollup_stats(task)
    rollup_state, banner = summarize_child_steps(stats.get('child_step_records'))
    miss_count = signal_count_to_int(stats.get('insufficient_funds_miss_count'), 0)
    final_banner = signal_merge_banner(stop_reason, banner)
    final_progress = signal_merge_progress_with_summary(
        final_progress,
        signal_build_execution_summary(stats),
    )
    child_records = stats.get('child_step_records') if isinstance(stats.get('child_step_records'), dict) else {}
    has_required_child_records = any(
        bool(step.get('required', True))
        for step in child_records.values()
        if isinstance(step, dict)
    )
    if rollup_state == 'FULL' and miss_count <= 0:
        task['status'] = 'COMPLETED'
        task['progress'] = final_progress
        if final_banner:
            task['error'] = final_banner
        else:
            task.pop('error', None)
    elif rollup_state == 'FULL' or has_required_child_records or miss_count > 0:
        task['status'] = 'PARTIAL'
        task['progress'] = final_progress
        fallback_error = (
            fi18n("ui.backend.text.pm_signal_partial_insufficient_funds")
            if miss_count > 0
            else fi18n("ui.backend.text.pm_signal_partial_child_not_full")
        )
        task['error'] = final_banner or task.get('error') or fallback_error
    else:
        task['status'] = 'FAILED'
        task['progress'] = final_progress
        task['error'] = final_banner or task.get('error') or fi18n("ui.backend.text.child_task_execution_failed")


def signal_record_child_result(task_id, tasks_db, count_idx, *, state, actual_qty, target_qty, unit, avg_price=0.0, required=True, actual_order=True, execution=None):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return
    stats = signal_ensure_rollup_stats(task)
    stats.setdefault('priced_fill_qty', 0.0)
    stats.setdefault('priced_fill_value', 0.0)
    if execution is None:
        add_priced_fill(stats, actual_qty, avg_price)
    else:
        add_priced_execution(stats, execution)
    upsert_child_step(
        stats['child_step_records'],
        f"child_{count_idx}",
        label=fi18n("ui.backend.text.child_order_number", {"p0": count_idx}),
        actual_qty=actual_qty,
        target_qty=target_qty,
        unit=unit,
        state=state,
        required=required,
    )
    if actual_order:
        stats['actual_order_count'] = signal_count_to_int(stats.get('actual_order_count'), 0) + 1
    actual_qty_float = float(actual_qty or 0.0)
    target_qty_float = float(target_qty or 0.0)
    if execution is not None:
        priced_qty, priced_value = execution_priced_fill(execution)
        avg_price = complete_fill_average(actual_qty_float, priced_qty, priced_value)
    if actual_qty_float > 0:
        stats['filled_child_count'] = signal_count_to_int(stats.get('filled_child_count'), 0) + 1
        stats['filled_qty'] = float(stats.get('filled_qty') or 0.0) + actual_qty_float
        stats['signal_filled_value_total'] = stats['priced_fill_value']
        weighted_avg_price = complete_fill_average(
            stats['filled_qty'], stats['priced_fill_qty'], stats['priced_fill_value'],
        )
        stats['avg_price'] = weighted_avg_price
        stats['filled_price'] = weighted_avg_price
    if actual_order and target_qty_float > 0:
        stats['signal_target_qty_total'] = float(stats.get('signal_target_qty_total') or 0.0) + target_qty_float
        stats['target_qty'] = float(stats.get('signal_target_qty_total') or 0.0)
    stats['last_filled_qty'] = actual_qty
    stats['last_filled_price'] = avg_price
    stats['completed_child_count'] = int(stats.get('completed_child_count', 0) or 0) + 1
    stats['inflight_count'] = max(int(stats.get('inflight_count', 0) or 0) - 1, 0)


def signal_record_insufficient_funds_miss(task_id, tasks_db, count_idx, error_text, **kwargs):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return
    stats = signal_ensure_rollup_stats(task)
    miss_records = stats.setdefault('insufficient_funds_child_records', {})
    if not isinstance(miss_records, dict):
        miss_records = {}
        stats['insufficient_funds_child_records'] = miss_records
    miss_records[f"child_{count_idx}"] = {
        "label": fi18n("ui.backend.text.child_order_number", {"p0": count_idx}),
        "error": str(error_text or fi18n("ui.backend.text.insufficient_funds")).strip(),
    }
    stats['insufficient_funds_miss_count'] = len(miss_records)
    stats['last_insufficient_funds_error'] = str(error_text or "").strip()
    stats['resume_after_insufficient_funds'] = True
    signal_record_child_result(
        task_id,
        tasks_db,
        count_idx,
        state='INSUFFICIENT_FUNDS',
        actual_qty=0.0,
        target_qty=0.0,
        unit=str(kwargs.get('symbol') or '').strip().upper(),
        avg_price=0.0,
        required=False,
        actual_order=False,
    )

async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    target_task_id = kwargs.get('targetTaskId')
    trigger_limit_mode = str(kwargs.get('triggerLimitMode', 'ONCE') or 'ONCE').strip().upper()
    max_trigger_count = int(kwargs.get('maxTriggerCount', 1))
    
    signal_log(task_id, log_message('strategies_signal.run_05', f"{target_task_id}"))
    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.initializing_validation")
    signal_ensure_rollup_stats(tasks_db[task_id])

    # Validate minimum order notional and quantity before starting.
    try:
        # 1. Extract base parameters.
        exchange_id = kwargs.get('exchange')
        account = kwargs.get('account')
        symbol_raw = kwargs.get('symbol', '').strip().upper()
        quote_raw = str(kwargs.get('quote_currency') or kwargs.get('quoteCurrency') or '').strip().upper()
        
        full_sym = build_exchange_symbol_input(
            exchange_id,
            symbol_raw,
            quote_raw,
            hyperliquid_dex_type=kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType'),
            market_type=kwargs.get('marketType') or kwargs.get('market_type'),
        )
        
        amount_val = float(kwargs.get('amount', 0))
        order_mode = kwargs.get('orderMode', 'BY_BASE')
        market_type = str(kwargs.get('marketType') or kwargs.get('market_type') or '').strip().upper()
        fill_target_rule = resolve_fill_target_rule(exchange_id, market_type, kwargs.get('action'))

        # 2. Initialize the adapter and fetch market rules.
        adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
        await adapter.init_client()
        
        try:
            mi = await get_task_market_info(adapter, full_sym)
            min_notional = float(mi.get('min_notional', 0))
            step_size = mi.get('step_size', '0')
            
            # 3. Fetch an estimated price without creating a SIGNAL market subscription.
            try:
                price = await adapter.get_mark_price(mi['symbol'])
            except Exception:
                price = 0.0
            if price <= 0:
                try:
                    price = await adapter.get_rest_price(mi['symbol'], market_type=market_type)
                except Exception:
                    price = 0.0
            
            if price > 0:
                est_value = 0.0
                est_qty = 0.0
                
                if order_mode == 'BY_QUOTE':
                    est_value = amount_val
                    est_qty = amount_val / price
                else:
                    est_value = amount_val * price
                    est_qty = amount_val
                
                # 4.1 Validate minimum notional.
                if fill_target_rule['need_min_notional'] and min_notional > 0 and est_value < min_notional:
                    err_msg = fi18n(
                        "ui.backend.text.config_value_below_exchange_min",
                        {"p0": f"{est_value:.2f}", "p1": min_notional},
                    )
                    signal_log(task_id, log_message('strategies_signal.run_04', f"{err_msg}"))
                    tasks_db[task_id]['status'] = 'FAILED'
                    tasks_db[task_id]['error'] = err_msg
                    return 

                # 4.2 Validate quantity step size.
                if not is_valid_coin_quantity(adapter, est_qty, mi):
                    err_msg = fi18n(
                        "ui.backend.text.order_qty_below_step_precision",
                        {"p0": f"{est_qty:.6f}", "p1": step_size},
                    )
                    signal_log(task_id, log_message('strategies_signal.run_04', f"{err_msg}"))
                    tasks_db[task_id]['status'] = 'FAILED'
                    tasks_db[task_id]['error'] = err_msg
                    return

        finally:
            await adapter.close_client()
            
    except Exception as e:
        signal_log(task_id, log_message('strategies_signal.run_03', f"{e}"))

    # Begin monitoring after validation succeeds.
    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.pm_signal_listening")
    
    start_signal_listening(tasks_db[task_id], tasks_db.get(target_task_id, {}))

    triggered_count = 0
    listening_closed = False
    final_progress = ""
    child_jobs = set()
    run_error = None

    try:
        while not cancel_event.is_set():
            stats = signal_ensure_rollup_stats(tasks_db[task_id])
            stop_accepting_reason = str(stats.get('stop_accepting_reason') or '').strip()

            if stats.get('stop_accepting_triggers') and not listening_closed:
                listening_closed = True
                if not final_progress:
                    final_progress = fi18n("ui.backend.text.signal_ended_early_triggered_count", {"p0": triggered_count})

            if listening_closed:
                if stats.pop('resume_after_insufficient_funds', False):
                    if trigger_limit_mode in {'ONCE', 'NUM'}:
                        continue
                    listening_closed = False
                    start_signal_listening(tasks_db[task_id], tasks_db.get(target_task_id, {}))
                    final_progress = ""
                    stats['stop_accepting_triggers'] = False
                    stats['stop_accepting_reason'] = ""
                    if not cancel_event.is_set():
                        tasks_db[task_id]['status'] = 'RUNNING'
                        miss_count = int(stats.get('insufficient_funds_miss_count', 0) or 0)
                        tasks_db[task_id]['progress'] = (
                            fi18n("ui.backend.text.pm_signal_insufficient_funds_continue", {"p0": miss_count})
                            if miss_count > 0
                            else fi18n("ui.backend.text.triggered_count_continue_listening", {"p0": triggered_count})
                        )
                    continue
                completed_child_count = int(stats.get('completed_child_count', 0) or 0)
                inflight_count = int(stats.get('inflight_count', 0) or 0)
                if completed_child_count >= triggered_count and inflight_count <= 0:
                    signal_finalize_rollup(
                        task_id,
                        tasks_db,
                        final_progress=final_progress or fi18n("ui.backend.text.triggered_count", {"p0": triggered_count}),
                        stop_reason=stop_accepting_reason,
                    )
                    break
                tasks_db[task_id]['status'] = 'SETTLING'
                tasks_db[task_id]['progress'] = (
                    fi18n(
                        "ui.backend.text.settling_waiting_child_tasks",
                        {"p0": completed_child_count, "p1": triggered_count},
                    )
                )
                if stop_accepting_reason:
                    tasks_db[task_id]['error'] = signal_merge_banner(tasks_db[task_id].get('error'), stop_accepting_reason)
                await asyncio.sleep(0.3)
                continue

            stats.pop('resume_after_insufficient_funds', None)

            if tasks_db[task_id]['status'] == 'PAUSED':
                tasks_db[task_id]['progress'] = fi18n("ui.backend.text.paused")
                await asyncio.sleep(1)
                continue

            if target_task_id not in tasks_db:
                if triggered_count > 0:
                    listening_closed = True
                    final_progress = fi18n(
                        "ui.backend.text.pm_signal_target_missing_waiting_children",
                        {"p0": triggered_count},
                    )
                    tasks_db[task_id]['status'] = 'SETTLING'
                    await asyncio.sleep(0.1)
                    continue
                tasks_db[task_id]['status'] = 'FAILED'
                tasks_db[task_id]['error'] = fi18n("ui.backend.text.signal_target_alert_missing")
                break
            
            target_task = tasks_db[target_task_id]
            
            if target_task['status'] in ['CANCELLED', 'FAILED']:
                # If the linked source disappears before any trigger, mark the task CANCELLED.
                if triggered_count > 0:
                    listening_closed = True
                    final_progress = fi18n(
                        "ui.backend.text.pm_signal_source_stopped_waiting_children",
                        {"p0": target_task['status']},
                    )
                    tasks_db[task_id]['status'] = 'SETTLING'
                    await asyncio.sleep(0.1)
                    continue
                else:
                    tasks_db[task_id]['status'] = 'CANCELLED'
                    tasks_db[task_id]['error'] = fi18n("ui.backend.text.pm_signal_source_stopped", {"p0": target_task['status']})
                break

            if target_task['status'] not in ['RUNNING', 'COMPLETED', 'PARTIAL', 'PAUSED']:
                tasks_db[task_id]['progress'] = fi18n(
                    "ui.backend.text.signal_waiting_target_recover",
                    {"p0": target_task['status']},
                )
                await asyncio.sleep(1)
                continue

            for source_count in new_signal_triggers(tasks_db[task_id], target_task):
                signal_log(task_id, log_message('strategies_signal.run_02', str(source_count)))
                fire_idx = triggered_count + 1
                dlog(f"SIGNAL-{task_id[-6:]}_{fire_idx}", log_message('strategies_signal.run_01'))
                tasks_db[task_id]['status'] = 'RUNNING'
                stats = signal_ensure_rollup_stats(tasks_db[task_id])
                stats['trigger_count'] = fire_idx
                stats['inflight_count'] = int(stats.get('inflight_count', 0) or 0) + 1
                tasks_db[task_id]['progress'] = fi18n("ui.backend.text.pm_signal_trigger_ordering", {"p0": fire_idx})
                
                child_job = asyncio.create_task(
                    signal_safe_execute_one_shot(task_id, tasks_db, cancel_event, fire_idx, **kwargs),
                )
                child_jobs.add(child_job)
                child_job.add_done_callback(child_jobs.discard)

                if trigger_limit_mode == 'ONCE':
                    listening_closed = True
                    final_progress = fi18n("ui.backend.text.single_task_completed")
                elif trigger_limit_mode == 'NUM':
                    if fire_idx >= max_trigger_count:
                        listening_closed = True
                        final_progress = fi18n("ui.backend.text.trigger_count_reached", {"p0": fire_idx, "p1": max_trigger_count})
                triggered_count = fire_idx
                if listening_closed:
                    tasks_db[task_id]['status'] = 'SETTLING'
                    break
                tasks_db[task_id]['progress'] = fi18n("ui.backend.text.triggered_count_continue_listening", {"p0": fire_idx})

            if not listening_closed and target_task['status'] in {'COMPLETED', 'PARTIAL'}:
                if not triggered_count:
                    tasks_db[task_id].update(status='COMPLETED', progress=fi18n("ui.backend.text.pm_signal_source_completed_no_trigger"))
                    return
                listening_closed = True
                tasks_db[task_id]['status'] = 'SETTLING'
                final_progress = fi18n("ui.backend.text.triggered_count", {"p0": triggered_count})

            await asyncio.sleep(0.5)

    except Exception as e:
        run_error = e
        traceback.print_exc()
    finally:
        if child_jobs:
            cancel_event.set()
            settlement = asyncio.gather(*child_jobs, return_exceptions=True)
            cancellation = None
            while not settlement.done():
                try:
                    await asyncio.shield(settlement)
                except asyncio.CancelledError as exc:
                    cancellation = exc
            if cancellation is not None:
                raise cancellation
        if run_error is not None:
            tasks_db[task_id]['status'] = 'FAILED'
            tasks_db[task_id]['error'] = str(run_error)

async def signal_safe_execute_one_shot(task_id, tasks_db, cancel_event, count_idx, **kwargs):
    while True:
        if cancel_event and cancel_event.is_set():
            log_id = f"SIGNAL-{task_id[-6:]}_{count_idx}"
            dlog(log_id, log_message('strategies_signal.signal_safe_execute_one_shot_04', f"{count_idx}"))
            signal_record_child_result(
                task_id,
                tasks_db,
                count_idx,
                state='NONE',
                actual_qty=0.0,
                target_qty=0.0,
                unit=str(kwargs.get('symbol') or '').strip().upper(),
                avg_price=0.0,
                actual_order=False,
            )
            return
        try:
            await signal_execute_one_shot(task_id, tasks_db, cancel_event, count_idx, **kwargs)
            return
        except FillEvidenceError as e:
            task = tasks_db[task_id]
            stats = signal_ensure_rollup_stats(task)
            signal_record_child_result(task_id, tasks_db, count_idx, state='NONE',
                actual_qty=e.quantity, target_qty=0.0, unit=str(kwargs.get('symbol') or ''), avg_price=e.average)
            stats['fill_evidence_error'] = str(e)
            stats['fill_quantity_missing'] = bool(stats.get('fill_quantity_missing')) or e.quantity <= 0
            signal_request_settling(task_id, tasks_db, reason=str(e))
            return
        except Exception as e:
            log_id = f"SIGNAL-{task_id[-6:]}_{count_idx}"
            if signal_is_retryable_limit_chase_error(e, **kwargs):
                if cancel_event and cancel_event.is_set():
                    signal_record_child_result(
                        task_id,
                        tasks_db,
                        count_idx,
                        state='NONE',
                        actual_qty=0.0,
                        target_qty=0.0,
                        unit=str(kwargs.get('symbol') or '').strip().upper(),
                        avg_price=0.0,
                        actual_order=False,
                    )
                    return
                dlog(log_id, log_message('strategies_signal.signal_safe_execute_one_shot_03', f"{count_idx}", f"{e}"))
                await asyncio.sleep(0.1)
                continue

            if is_insufficient_funds_error(e, context="signal"):
                error_text = str(e or fi18n("ui.backend.text.insufficient_funds")).strip()
                dlog(log_id, log_message('strategies_signal.signal_safe_execute_one_shot_02', f"{count_idx}", f"{error_text}"))
                signal_record_insufficient_funds_miss(
                    task_id,
                    tasks_db,
                    count_idx,
                    error_text,
                    **kwargs,
                )
                return

            dlog(log_id, log_message('strategies_signal.signal_safe_execute_one_shot_01', f"{e}"))
            signal_record_child_result(
                task_id,
                tasks_db,
                count_idx,
                state='NONE',
                actual_qty=0.0,
                target_qty=0.0,
                unit=str(kwargs.get('symbol') or '').strip().upper(),
                avg_price=0.0,
                actual_order=False,
            )
            signal_request_settling(
                task_id,
                tasks_db,
                reason=fi18n(
                    "ui.backend.text.signal_child_order_exception_end",
                    {"p0": count_idx, "p1": str(e)},
                ),
            )
            return

async def signal_execute_one_shot(task_id, tasks_db, cancel_event, count_idx, **kwargs):
    exchange_id = kwargs.get('exchange')
    symbol = kwargs.get('symbol', '').strip().upper()
    quote_currency = str(kwargs.get('quote_currency') or kwargs.get('quoteCurrency') or '').strip().upper()
    full_symbol_input = build_exchange_symbol_input(
        exchange_id,
        symbol,
        quote_currency,
        hyperliquid_dex_type=kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType'),
        market_type=kwargs.get('marketType') or kwargs.get('market_type'),
    )
    
    account = kwargs.get('account')
    amount_param = float(kwargs.get('amount', 0))
    order_mode = kwargs.get('orderMode', 'BY_BASE')
    execution_mode = kwargs.get('executionMode', 'LIMIT_CHASE')
    execution_identity = 'taker' if str(execution_mode or '').strip().upper() == 'MARKET' else 'maker'
    timeout, timeout_behavior = get_limit_chase_policy()
    chase_interval = 1.0
    market_type = str(kwargs.get('marketType') or kwargs.get('market_type') or '').strip().upper()
    side = kwargs.get('side')
    action = kwargs.get('action')
    qty_unit = extract_fill_qty_unit(symbol)

    adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
    client = await adapter.init_client()

    try:
        info = await get_task_market_info(adapter, full_symbol_input)
        full_symbol = info['symbol']
        step_size = info['step_size']
        tick_size = info['tick_size']

        price = 0.0

        fill_rule = resolve_fill_target_rule(exchange_id, market_type, action)
        needs_price = order_mode == 'BY_QUOTE' or (
            fill_rule['need_min_notional'] and float(info.get('min_notional') or 0) > 0
        )
        if needs_price:
            try:
                price = await adapter.get_mark_price(full_symbol)
            except Exception:
                price = 0.0
            if price <= 0:
                try:
                    price = await adapter.get_rest_price(full_symbol, market_type=market_type)
                except Exception:
                    price = 0.0
            if price <= 0:
                raise Exception(fi18n("ui.backend.text.valid_price_unavailable"))
        qty_to_order = amount_param / price if order_mode == 'BY_QUOTE' else amount_param

        target_build = build_fill_target(
            adapter,
            qty_to_order,
            exchange_id=exchange_id,
            market_type=market_type,
            action=action,
            market_info=info,
            reference_price=price,
        )
        qty_to_order = float(target_build.get('target_coin_qty') or 0.0)
        log_tag = f"SIGNAL-{task_id[-6:]}_{count_idx}"
        dlog(log_tag, build_fill_target_log_message(qty_to_order, qty_unit))
        if qty_to_order <= 0:
            if not target_build.get('min_notional_ok', True):
                raise Exception(fi18n("ui.backend.text.calculated_qty_below_min_notional"))
            raise Exception(fi18n("ui.backend.text.calculated_qty_below_step_precision", {"p0": step_size}))
        
        execution = await order_driver.execute_order(
            exchange=exchange_id, client=client, symbol=full_symbol, side=side, action=action,
            amount=qty_to_order, mode=execution_mode, market_type=market_type,
            timeout=timeout, timeout_behavior=timeout_behavior,
            step_size=step_size, tick_size=tick_size, task_id=f"SIGNAL-{task_id[-6:]}_{count_idx}",
            cancel_event=cancel_event, chase_interval=chase_interval,
            quote_amount=signal_market_quote_amount(exchange_id, market_type, order_mode, side, amount_param),
            reference_price=price, reference_symbol=full_symbol_input,
            account_name=account, feed_intent=kwargs.get("feedMode"),
        )
        filled, avg = execution

        fill_state = classify_fill_completion(
            adapter,
            filled,
            qty_to_order,
            market_info=info,
        )
        dlog(log_tag, build_fill_completion_log_message(filled, qty_to_order, fill_state, qty_unit))
        signal_record_child_result(
            task_id,
            tasks_db,
            count_idx,
            state=fill_state,
            actual_qty=filled,
            target_qty=qty_to_order,
            unit=symbol,
            avg_price=avg if avg > 0 else 0.0,
            execution=execution,
        )
        stats = signal_ensure_rollup_stats(tasks_db[task_id])
        stats['last_completion_state'] = fill_state
        stats['last_target_qty'] = qty_to_order
        if filled > 0:
            stats['execution_identity'] = execution_identity

    finally:
        if adapter: await adapter.close_client()
