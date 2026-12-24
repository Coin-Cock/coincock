from main_app.log_text import log_message
from exchanges.core.auth_failure import ExchangeAuthFailure
# plans/plan_both_CFswing01.py | V7.4 - Defined variable references
import asyncio
import traceback
from datetime import datetime, timezone
from decimal import Decimal, getcontext
from exchanges.core.symbol_input import build_exchange_symbol_input
from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.task_stop_reason import StopSource, request_task_stop
from plans.terminal_control import finish_plan, is_plan_stopping
from plans.manual_slot_dispatch import (
    can_auto_dispatch_children as manual_can_auto_dispatch_children,
    should_queue_child,
    dispatch_slot_children,
    dispatch_ready_children,
)
from plans.PlanTray import (
    TRAY_KIND_CF01_BE as TRAY_KIND_CF_BE,
    TRAY_KIND_CF01_ENTRY as TRAY_KIND_CF_ENTRY,
    TRAY_KIND_CF01_EXIT as TRAY_KIND_CF_EXIT,
    TRAY_KIND_CF01_TP as TRAY_KIND_CF_TP,
)
from plans.cfswing_auto_order_history_cleanup_settings import (
    is_auto_clear_invalid_auto_order_history_enabled as cfswing_auto_clear_history_enabled,
)
from plans.cfswing_cancelled_record_cleanup import cleanup_cfswing_cancelled_slot_child_records
from plans.cfswing01_break_even_dispatch import (
    break_even_child_is_busy,
    observe_break_even_child,
    record_break_even_child,
    reset_break_even_retries,
    try_dispatch_break_even,
)

from plans.cfswing_slot_merge import is_slot_merging, abort_pending_merge
from plans.cfswing_pnl_price import CfSwingPnlPrice
from plans.cfswing_common import (
    AUTO_ACTIVE_STATUSES,
    CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY,
    CHILD_TERMINAL_STATUSES,
    ENTRY_TERMINAL_STATUSES,
    apply_forced_mass_close_chase_params,
    apply_plan_hyperliquid_dex,
    apply_tp_cond_premium,
    are_child_ids_terminal,
    as_bool,
    collect_non_terminal_child_refs,
    ensure_plan_state,
    extract_tp_order_price,
    get_plan_mass_close_context,
    get_slot_index_from_params,
    get_slot_mass_close_context,
    is_entry_order_like,
    is_non_terminal_status,
    is_slot_entry_ended,
    normalize_plan_direction,
    request_cancel_children,
    safe_float,
    safe_int,
)
from plans.cfswing_fill_accounting import CfSwingSlotFills, read_child_fill
from plans.cfswing_partial_auto_order import (
    REPLACING_AUTO_ORDER,
    account_for_auto_order_transfers,
    read_cfswing_close_fill,
    remaining_auto_order_quantity,
)
from plans.cfswing_auto_order_replenish import (
    manual_replenish_log,
    pending_replenishments,
    reject_remaining_replenishments,
    resolve_replenishment,
    take_replenishment,
)


def can_auto_dispatch_children(parent_task, slot_index=None):
    return (slot_index is None or not is_slot_merging(parent_task, slot_index)) and manual_can_auto_dispatch_children(parent_task, slot_index)


getcontext().prec = 50


def cfs01_ensure_slot_configs(parent_task, slot_indices):
    plan_state = ensure_plan_state(parent_task)
    slots = plan_state.get('slots')
    if not isinstance(slots, list):
        plan_state['slots'] = []
        slots = plan_state['slots']

    existing_indices = set()
    for slot in slots:
        if not isinstance(slot, dict):
            continue
        slot_index = safe_int(slot.get('index'), None)
        if slot_index is None:
            continue
        existing_indices.add(slot_index)

    appended = False
    for raw_slot_index in sorted(slot_indices):
        slot_index = safe_int(raw_slot_index, None)
        if slot_index is None or slot_index < 0 or slot_index == 99999:
            continue
        if slot_index in existing_indices:
            continue
        slots.append(
            {
                "index": slot_index,
                "price": None,
                "quota": None,
                "status": "WAITING_CONFIG",
                "tasks": [],
            }
        )
        existing_indices.add(slot_index)
        appended = True

    if appended:
        slots.sort(key=lambda item: safe_int(item.get('index'), 10**9))

    return slots


def cfs01_apply_slot_config_source(slot_cfg, source):
    if not isinstance(slot_cfg, dict) or not isinstance(source, dict):
        return
    if 'auto_close_orders_paused' in source:
        slot_cfg['auto_close_orders_paused'] = as_bool(source.get('auto_close_orders_paused'))
    if 'isLocked' in source:
        slot_cfg['isLocked'] = as_bool(source.get('isLocked'))
    if 'title' in source:
        slot_cfg['title'] = source.get('title') or ''


def cfs01_apply_draft_slot_config(parent_task, raw_slots=None):
    if not isinstance(parent_task, dict):
        return
    source_slots = raw_slots if isinstance(raw_slots, list) else []
    slot_indices = []
    for raw_slot in source_slots:
        if not isinstance(raw_slot, dict):
            continue
        slot_index = safe_int(raw_slot.get('index'), None)
        if slot_index is None or slot_index < 0:
            continue
        slot_indices.append(slot_index)
    slots = cfs01_ensure_slot_configs(parent_task, slot_indices)
    slot_map = {}
    for slot_cfg in slots:
        if not isinstance(slot_cfg, dict):
            continue
        slot_index = safe_int(slot_cfg.get('index'), None)
        if slot_index is None or slot_index < 0:
            continue
        slot_map[slot_index] = slot_cfg
        cfs01_apply_slot_config_source(slot_cfg, slot_cfg)
    for raw_slot in source_slots:
        slot_index = safe_int(raw_slot.get('index'), None)
        if slot_index is None or slot_index < 0:
            continue
        cfs01_apply_slot_config_source(slot_map.get(slot_index), raw_slot)


def after_create_draft_plan(parent_task, raw_slots=None):
    cfs01_apply_draft_slot_config(parent_task, raw_slots)


def before_start_draft_plan(parent_task):
    cfs01_apply_draft_slot_config(parent_task)


def cfs01_begin_plan_mass_close(parent_task, slots_data, slot_indices, mode_upper):
    plan_state = ensure_plan_state(parent_task)
    slots = cfs01_ensure_slot_configs(parent_task, slot_indices)

    for slot_cfg in slots:
        if not isinstance(slot_cfg, dict):
            continue
        slot_cfg['auto_close_orders_paused'] = True

    if isinstance(slots_data, dict):
        for raw_slot_index in slot_indices:
            slot_key = str(raw_slot_index)
            slot_state = slots_data.get(slot_key)
            if not isinstance(slot_state, dict):
                continue
            slot_state['auto_close_orders_paused'] = True
            slot_state['manual_close_mode'] = mode_upper

    ctx = {
        "active": True,
        "mode": mode_upper,
        "phase": "PREPARED",
        "cancel_target_ids": [],
        "final_cancel_target_ids": [],
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    plan_state['mass_close_context'] = ctx
    return ctx


def cfs01_begin_slot_mass_close(parent_task, slots_data, slot_index, mode_upper):
    plan_state = ensure_plan_state(parent_task)
    slots = cfs01_ensure_slot_configs(parent_task, [slot_index])

    slot_cfg = None
    for item in slots:
        if safe_int(item.get('index'), None) == slot_index:
            slot_cfg = item
            break
    if isinstance(slot_cfg, dict):
        slot_cfg['auto_close_orders_paused'] = True

    slot_state = None
    if isinstance(slots_data, dict):
        slot_key = str(slot_index)
        slot_state = slots_data.get(slot_key)
        if not isinstance(slot_state, dict):
            slot_state = {"index": slot_index}
            slots_data[slot_key] = slot_state
        slot_state['auto_close_orders_paused'] = True
        slot_state['manual_close_mode'] = mode_upper

    ctx = {
        "active": True,
        "mode": mode_upper,
        "slot_index": slot_index,
        "phase": "PREPARED",
        "cancel_target_ids": [],
        "final_cancel_target_ids": [],
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    if isinstance(slot_state, dict):
        slot_state['slot_mass_close_context'] = ctx
    return ctx


def cfs01_dispatch_plan_mass_close_orders(
    task_id,
    child_tasks,
    slots_data,
    current_params,
    plan_direction,
    is_long_plan,
    base,
    quote,
    mode_upper,
    launcher,
):
    slot_net_qtys = {
        int(s_data['index']): float(s_data.get('net_qty', 0) or 0)
        for s_data in slots_data.values()
        if isinstance(s_data, dict) and safe_int(s_data.get('index'), None) is not None
    }

    dispatched_count = 0
    for slot_index in sorted(slot_net_qtys.keys()):
        qty = slot_net_qtys.get(slot_index, 0.0)
        if qty <= 0:
            continue

        close_params = {
            "strategy_name": "chase",
            "action": "CLOSE",
            "amount": qty,
            "exchange": current_params.get('exchange'),
            "account": current_params.get('account'),
            "account_desc": current_params.get('account_desc'),
            "symbol": base,
            "quote_currency": quote,
            "marketType": "FUTURES",
            "side": 'SELL' if is_long_plan else 'BUY',
            "orderMode": "BY_BASE",
            "_is_mass_close": True,
            "_si": slot_index,
            "_tk": TRAY_KIND_CF_EXIT,
            "_ti": cfs01_get_next_exit_tray_index(slot_index, child_tasks, plan_direction),
        }
        apply_plan_hyperliquid_dex(close_params, current_params)
        if mode_upper == 'MARKET':
            close_params['executionMode'] = 'MARKET'
        else:
            apply_forced_mass_close_chase_params(close_params)

        if launcher:
            asyncio.create_task(launcher("chase", close_params, task_id))
            dispatched_count += 1
            dlog(f"CFSWING01-{task_id}", log_message(
                'plans_plan_both_cfswing01.cfs01_dispatch_plan_mass_close_orders_01',
                f"{slot_index}",
                f"{qty}",
            ))

    return dispatched_count


def cfs01_dispatch_slot_mass_close_order(
    task_id,
    child_tasks,
    slot_index,
    slot_state,
    current_params,
    plan_direction,
    is_long_plan,
    base,
    quote,
    mode_upper,
    launcher,
):
    if not isinstance(slot_state, dict):
        return 0

    target_qty = float(slot_state.get('net_qty', 0) or 0)
    if target_qty <= 0:
        dlog(f"CFSWING01-{task_id}", log_message('plans_plan_both_cfswing01.cfs01_dispatch_slot_mass_close_order_02', f"{slot_index}"))
        return 0

    close_params = {
        "strategy_name": "chase",
        "action": "CLOSE",
        "amount": target_qty,
        "exchange": current_params.get('exchange'),
        "account": current_params.get('account'),
        "account_desc": current_params.get('account_desc'),
        "symbol": base,
        "quote_currency": quote,
        "marketType": "FUTURES",
        "side": 'SELL' if is_long_plan else 'BUY',
        "orderMode": "BY_BASE",
        "_is_mass_close": True,
        "_si": slot_index,
        "_tk": TRAY_KIND_CF_EXIT,
        "_ti": cfs01_get_next_exit_tray_index(slot_index, child_tasks, plan_direction),
    }
    apply_plan_hyperliquid_dex(close_params, current_params)

    if mode_upper == 'MARKET':
        close_params['executionMode'] = 'MARKET'
    else:
        apply_forced_mass_close_chase_params(close_params)

    if launcher:
        asyncio.create_task(launcher("chase", close_params, task_id))
        dlog(f"CFSWING01-{task_id}", log_message(
            'plans_plan_both_cfswing01.cfs01_dispatch_slot_mass_close_order_01',
            f"{slot_index}",
            f"{target_qty}",
        ))
        return 1

    return 0


def cfs01_get_take_profit_ratio_pct(plan_params):
    params = plan_params or {}
    try:
        sl_ratio = float(params.get('globalStopLossRatio', 2.0))
    except Exception:
        sl_ratio = 2.0

    try:
        profit_loss_ratio = params.get('profitLossRatio')
        if profit_loss_ratio is not None:
            rr = float(profit_loss_ratio)
            return sl_ratio * rr
    except Exception:
        pass

    try:
        return float(params.get('takeProfitRatio', 4.0))
    except Exception:
        return 4.0

def cfs01_resolve_tp_trigger_price(entry_price, plan_params, is_long_plan):
    try:
        entry = float(entry_price)
    except Exception:
        return 0.0
    if entry <= 0:
        return 0.0

    tp_ratio = cfs01_get_take_profit_ratio_pct(plan_params) / 100.0
    if tp_ratio <= 0:
        return 0.0
    return entry * (1 + tp_ratio) if is_long_plan else entry * (1 - tp_ratio)


def cfs01_resolve_tp_order_price(entry_price, plan_params, is_long_plan, tp_strategy='limit_in_exchange'):
    tp_price = cfs01_resolve_tp_trigger_price(entry_price, plan_params, is_long_plan)
    if str(tp_strategy or '').lower() == 'cond':
        return apply_tp_cond_premium(tp_price, plan_params, is_long_plan)
    return tp_price


def cfs01_format_tp_signature(tp_strategy, tp_trigger_price):
    strategy = str(tp_strategy or '').lower()
    price = safe_float(tp_trigger_price, 0.0)
    return f"{strategy}|{price:.12f}"


def cfs01_format_be_signature(trigger_roi):
    roi = safe_float(trigger_roi, 0.0)
    return f"{roi:.12f}"


def cfs01_extract_be_signature(task_obj):
    task = task_obj or {}
    params = task.get('params', {}) or {}
    return cfs01_format_be_signature(params.get('triggerRoi'))


def cfs01_resolve_child_tray_kind(child, task_params, plan_direction):
    params = task_params or {}
    tray_kind = str(params.get('_tk', child.get('_tk', '')) or '')
    if tray_kind:
        return tray_kind

    strategy_name = str(child.get('strategy_name') or params.get('strategy_name') or '').lower()
    is_auto = as_bool(params.get('_is_automated'))
    action = str(params.get('action', '')).upper()

    if strategy_name == 'break_even' and is_auto:
        return TRAY_KIND_CF_BE
    if is_auto and action == 'CLOSE' and strategy_name in {'limit_in_exchange', 'cond'}:
        return TRAY_KIND_CF_TP
    if is_entry_order_like(params, plan_direction):
        return TRAY_KIND_CF_ENTRY
    return TRAY_KIND_CF_EXIT


def cfs01_get_next_exit_tray_index(slot_index, child_tasks, plan_direction):
    """Append manual and closing tasks within a slot in order, below existing tasks."""
    target_slot = safe_int(slot_index, None)
    if target_slot is None:
        return 101
    max_idx = 100
    for child in child_tasks or []:
        if not isinstance(child, dict):
            continue
        params = child.get('params', {}) or {}
        child_slot = get_slot_index_from_params(params)
        if child_slot is None:
            continue
        try:
            if int(child_slot) != int(target_slot):
                continue
        except Exception:
            continue
        tray_kind = cfs01_resolve_child_tray_kind(child, params, plan_direction)
        if tray_kind != TRAY_KIND_CF_EXIT:
            continue
        idx = safe_int(params.get('_ti'), None)
        if idx is None:
            continue
        if idx > max_idx:
            max_idx = idx
    return max_idx + 1


def cfs01_build_auto_tp_params(*, plan_params, is_long_plan, slot_index, amount, entry_price, is_auto_dynamic, tp_strategy='limit_in_exchange'):
    trigger_condition = '>=' if is_long_plan else '<='
    tp_order_price = cfs01_resolve_tp_order_price(entry_price, plan_params, is_long_plan, tp_strategy)
    base_params = {
        "exchange": plan_params.get('exchange'),
        "account": plan_params.get('account'),
        "symbol": str(plan_params.get('symbol', '')).split('/')[0],
        "quote_currency": str(plan_params.get('symbol', '')).split('/')[1] if '/' in str(plan_params.get('symbol', '')) else str(plan_params.get('quote_currency') or plan_params.get('quoteCurrency') or '').strip().upper(),
        "amount": amount,
        "orderMode": "BY_BASE",
        "_is_automated": True,
        "_si": slot_index,
        "_ti": 1,
        "_tk": TRAY_KIND_CF_TP,
        "entryPrice": entry_price,
    }
    if is_auto_dynamic:
        base_params['_is_auto_dynamic'] = True

    if str(tp_strategy or '').lower() == 'cond':
        base_params.update(
            {
                "strategy_name": "cond",
                "action": "CLOSE",
                "side": 'SELL' if is_long_plan else 'BUY',
                "triggerPriceRef": "LAST",
                "triggerPrice": tp_order_price,
                "triggerCondition": trigger_condition,
                "orderType": "MARKET",
                "orderPrice": 0,
                "timeInForce": "GTC",
            }
        )
    else:
        base_params.update(
            {
                "strategy_name": "limit_in_exchange",
                "action": "CLOSE",
                "limitPrice": tp_order_price if tp_order_price > 0 else 0,
                "limitExecutionMode": "LIMIT",
                "timeInForce": "GTC",
                "triggerPrice": 0,
                "triggerCondition": trigger_condition,
            }
        )

    apply_plan_hyperliquid_dex(base_params, plan_params)
    return base_params

async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    if tasks_db[task_id].get('status') in CHILD_TERMINAL_STATUSES:
        return
    if cancel_event.is_set():
        await finish_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}), 'CANCELLED')
        return
    dlog(f"CFSWING01-{task_id}", log_message('plans_plan_both_cfswing01.run_27'))
    
    # Read static configuration to initialize variables.
    _init_params = tasks_db[task_id]['params']
    if 'dynamic_profit_enabled' not in _init_params:
        _init_params['dynamic_profit_enabled'] = False
    if 'dynamic_loss_enabled' not in _init_params:
        _init_params['dynamic_loss_enabled'] = True

   # Adapt symbol formatting to the exchange; Binance omits underscores.
    raw_symbol = str(_init_params.get('symbol', '') or '').strip().upper()
    exchange_id = _init_params.get('exchange', 'binance')
    
    # Split base and quote currencies, for example BTC/USDT into BTC and USDT.
    if '/' in raw_symbol:
        base_raw, quote_raw = raw_symbol.split('/', 1)
        base = str(base_raw or '').strip()
        quote = str(quote_raw or '').strip()
    else:
        base = raw_symbol
        quote = str(_init_params.get('quote_currency') or _init_params.get('quoteCurrency') or '').strip().upper()

    if not base or not quote:
        await finish_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}), 'FAILED')
        tasks_db[task_id]['error'] = 'Invalid CFSWING01 symbol: please set trading pair like BTC/USDT'
        tasks_db[task_id]['progress'] = 'Invalid symbol'
        dlog(f"CFSWING01-{task_id}", log_message('plans_plan_both_cfswing01.run_26', f"{raw_symbol}"))
        return

    # Keep normalized symbol in runtime params for downstream reads
    _init_params['symbol'] = f"{base}/{quote}"
    _init_params['quote_currency'] = quote
    _init_params['quoteCurrency'] = quote

    # Build the market subscription symbol.
    symbol_full = build_exchange_symbol_input(
        exchange_id,
        base,
        quote,
        hyperliquid_dex_type=_init_params.get('hyperliquid_dex_type') or _init_params.get('hyperliquidDexType'),
    )
    plan_feed_owner = f"plan_both_CFswing01.py::run | task_id={task_id}"
    plan_account_name = str(_init_params.get('account') or '').strip()

    # Subscribe explicitly so the plan receives prices even with no running child tasks.
    pnl_price = CfSwingPnlPrice(
        task_id, tasks_db[task_id], exchange_id, symbol_full,
        plan_feed_owner, plan_account_name,
    )

    direction = _init_params.get('direction', 'OPEN_SHORT')
    is_long_plan = (direction == 'OPEN_LONG')
    # Read global_sl_ratio dynamically within the loop.
    
    # Resolve the launcher.
    launcher = kwargs.get('launcher')
    
    if not cancel_event.is_set() and tasks_db[task_id].get('status') != 'SETTLING':
        tasks_db[task_id]['status'] = 'RUNNING'
        tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cfswing01_run_003')

    try:
        await pnl_price.start()
        while not cancel_event.is_set():
            await asyncio.sleep(1)
            if cancel_event.is_set():
                break

            try:
                manual_replenishments = pending_replenishments(task_id)
                # 0. Read dynamic parameters.
                from plans.cfswing_slot_merge import process_pending_merge
                process_pending_merge(task_id, tasks_db, kwargs.get('global_cancel_map', {}), globals())
                await dispatch_ready_children(task_id)
                # Read the current params reference from tasks_db on every iteration.
                current_params = tasks_db[task_id]['params']
                
                raw_total = current_params.get('totalAmount', 0)
                total_plan_amount = Decimal(str(raw_total)) if float(raw_total) > 0 else Decimal("1")
                
                # Read quantity mode: BY_QUOTE for amounts, BY_BASE for base quantities.
                order_mode = current_params.get('orderMode', 'BY_QUOTE')
                
                include_profit = current_params['dynamic_profit_enabled']
                include_loss = current_params['dynamic_loss_enabled']
                
                # Read the current stop-loss ratio.
                global_sl_ratio = float(current_params.get('globalStopLossRatio', 2.0)) / 100.0

                # 1. Collect and group data.
                slots_map = {} 
                child_tasks = []
                active_children_count = 0
                for tid, t in tasks_db.items():
                    if t.get('parent_id') == task_id:
                        child_tasks.append(t)
                        if t.get('status') in ['EX_WAITING', 'RUNNING', 'WAITING', 'PENDING', 'SETTLING']:
                            active_children_count += 1
                        s_idx = get_slot_index_from_params(t.get('params', {}))
                        if s_idx is not None:
                            s_idx = int(s_idx)
                            if s_idx not in slots_map: slots_map[s_idx] = []
                            slots_map[s_idx].append(t)

                # 2. Track and reconcile individual slots.
                global_holding_cost = Decimal("0")
                global_invested_cost = Decimal("0")
                global_net_qty = Decimal("0")
                global_priced_net_qty = Decimal("0")
                global_priced_close_qty = Decimal("0")
                global_realized_pnl = Decimal("0")
                global_close_filled_qty = Decimal("0")
                global_close_filled_value = Decimal("0")
                
                debug_total_open = Decimal("0") # Initialize here
                
                # Initialize or reset slot_states when persistent plan_state is unavailable.
                # Store state in tasks_db[task_id]['plan_state'] so it survives loop iterations.
                if 'plan_state' not in tasks_db[task_id]:
                    tasks_db[task_id]['plan_state'] = {}
                if 'slots_data' not in tasks_db[task_id]['plan_state']:
                    tasks_db[task_id]['plan_state']['slots_data'] = {}
                
                slots_data = tasks_db[task_id]['plan_state']['slots_data']
                
                # Enumerate configured slots or derive them from child_tasks.
                # Build slots from the actual child_tasks.
                all_involved_slots = set(slots_map.keys())
                for slot_item in tasks_db[task_id].get('plan_state', {}).get('slots', []):
                    slot_index_val = safe_int(slot_item.get('index', -1), None)
                    if slot_index_val is None or slot_index_val < 0:
                        continue
                    all_involved_slots.add(slot_index_val)
                
                current_params = tasks_db[task_id].get('params', {})
                plan_direction = normalize_plan_direction(current_params.get('direction', 'LONG'))
                raw_command = tasks_db[task_id].pop('command', None)
                raw_command_queue = tasks_db[task_id].pop('command_queue', [])
                command_batch = []
                if isinstance(raw_command, dict) and raw_command:
                    command_batch.append(raw_command)
                if isinstance(raw_command_queue, list) and raw_command_queue:
                    command_batch.extend(
                        cmd_item for cmd_item in raw_command_queue if isinstance(cmd_item, dict) and cmd_item
                    )

                mass_close_commands = [
                    cmd_item
                    for cmd_item in command_batch
                    if str(cmd_item.get('type') or '').strip().upper() == 'MASS_CLOSE'
                ]
                slot_mass_close_commands_map = {}
                for cmd_item in command_batch:
                    if str(cmd_item.get('type') or '').strip().upper() != 'SLOT_MASS_CLOSE':
                        continue
                    slot_index_value = safe_int(cmd_item.get('slot_index'), None)
                    if slot_index_value is None:
                        continue
                    current_ts = float(cmd_item.get('ts') or 0)
                    previous_cmd = slot_mass_close_commands_map.get(slot_index_value)
                    previous_ts = float(previous_cmd.get('ts') or 0) if previous_cmd else float('-inf')
                    if previous_cmd is None or current_ts >= previous_ts:
                        slot_mass_close_commands_map[slot_index_value] = cmd_item

                mass_close_requested = len(mass_close_commands) > 0
                slot_mass_close_commands = list(slot_mass_close_commands_map.values())
                plan_mass_close_context = get_plan_mass_close_context(tasks_db[task_id])

                if mass_close_requested:
                    latest_mass_close_command = max(
                        mass_close_commands,
                        key=lambda cmd_item: float(cmd_item.get('ts') or 0),
                    )
                    mode_upper = str(latest_mass_close_command.get('mode') or 'CHASE').strip().upper()
                    if mode_upper not in {'CHASE', 'MARKET'}:
                        mode_upper = 'CHASE'

                    is_mass_close_running = bool(
                        isinstance(plan_mass_close_context, dict)
                        and as_bool(plan_mass_close_context.get('active'))
                    )
                    if not is_mass_close_running:
                        plan_mass_close_context = cfs01_begin_plan_mass_close(
                            tasks_db[task_id],
                            slots_data,
                            all_involved_slots,
                            mode_upper,
                        )
                        tasks_db[task_id]['status'] = 'SETTLING'
                        tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cfswing01_run_004', {'p0': str(mode_upper)})
                        if tasks_db[task_id].get('error'):
                            tasks_db[task_id]['error'] = None
                        dlog(f"CFSWING01-{task_id}", log_message('plans_plan_both_cfswing01.run_25', f"{mode_upper}"))
                    else:
                        dlog(
                            f"CFSWING01-{task_id}",
                            log_message('plans_plan_both_cfswing01.run_24', f"{mode_upper}"),
                        )

                plan_mass_close_active = bool(
                    isinstance(plan_mass_close_context, dict)
                    and as_bool(plan_mass_close_context.get('active'))
                )
                slot_config_map = {}
                for slot_item in tasks_db[task_id].get('plan_state', {}).get('slots', []):
                    try:
                        slot_index_val = int(slot_item.get('index', -1))
                    except Exception:
                        continue
                    if slot_index_val < 0:
                        continue
                    slot_config_map[slot_index_val] = slot_item

                if slot_mass_close_commands and not plan_mass_close_active:
                    for slot_command in slot_mass_close_commands:
                        slot_mass_close_index = safe_int(slot_command.get('slot_index'), None)
                        if slot_mass_close_index is None:
                            continue
                        all_involved_slots.add(slot_mass_close_index)
                        mode_upper = str(slot_command.get('mode') or 'CHASE').strip().upper()
                        if mode_upper not in {'CHASE', 'MARKET'}:
                            mode_upper = 'CHASE'
                        existing_slot_state = slots_data.get(str(slot_mass_close_index), {})
                        existing_slot_ctx = get_slot_mass_close_context(existing_slot_state)
                        if isinstance(existing_slot_ctx, dict) and as_bool(existing_slot_ctx.get('active')):
                            dlog(
                                f"CFSWING01-{task_id}",
                                log_message('plans_plan_both_cfswing01.run_23', f"{slot_mass_close_index}", f"{mode_upper}"),
                            )
                            continue
                        cfs01_begin_slot_mass_close(
                            tasks_db[task_id],
                            slots_data,
                            slot_mass_close_index,
                            mode_upper,
                        )
                        dlog(
                            f"CFSWING01-{task_id}",
                            log_message('plans_plan_both_cfswing01.run_22', f"{slot_mass_close_index}", f"{mode_upper}"),
                        )

                for s_idx in all_involved_slots:
                    s_idx_str = str(s_idx)
                    if s_idx_str not in slots_data:
                        slots_data[s_idx_str] = {
                            "index": s_idx,
                            "net_qty": 0.0,
                            "entry_filled": 0.0,    # Total entry fills, including partial and complete fills
                            "manual_closed": 0.0,   # Total manual closing fills
                            "entry_status": 'MISSING', # Latest entry status
                            "entry_ended": False,      # Whether entry has reached a terminal state
                            "auto_derived": False,  # Whether initial TP/BE children have been triggered
                            "tp_expected_mode": "limit_in_exchange",  # Expected TP mode, using limit_in_exchange or cond as the single source of truth
                            "tp_mode": "limit_in_exchange",  # Current TP mode: limit_in_exchange or cond
                            "tp_confirmed_mode": "limit_in_exchange",  # Last confirmed TP mode
                            "tp_switch_pending": False,  # Retry TP mode switches and replacements until confirmed.
                            "active_dynamic_orders": {}, # Track current TP/BE task IDs.
                            "auto_close_orders_paused": False,
                            CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY: [],
                            "manual_close_mode": "",
                        }
                    
                    slot_state = slots_data[s_idx_str]
                    slot_cfg = slot_config_map.get(s_idx, {})
                    auto_close_orders_paused = as_bool(
                        slot_cfg.get('auto_close_orders_paused')
                    )
                    previous_auto_close_orders_paused = as_bool(
                        slot_state.get('auto_close_orders_paused')
                    )
                    slot_state['auto_close_orders_paused'] = auto_close_orders_paused
                    auto_close_pause_just_enabled = bool(
                        auto_close_orders_paused and not previous_auto_close_orders_paused
                    )
                    if previous_auto_close_orders_paused != auto_close_orders_paused:
                        dlog(
                            f"CFSWING01-{task_id}",
                            (
                                log_message('plans_plan_both_cfswing01.run_21', f"{s_idx}")
                                if auto_close_orders_paused
                                else log_message('plans_plan_both_cfswing01.run_20', f"{s_idx}")
                            ),
                        )
                    if 'tp_mode' not in slot_state:
                        slot_state['tp_mode'] = 'limit_in_exchange'
                    if 'tp_expected_mode' not in slot_state:
                        slot_state['tp_expected_mode'] = str(
                            slot_state.get('tp_mode') or 'limit_in_exchange'
                        ).lower()
                    if slot_state['tp_expected_mode'] not in {'limit_in_exchange', 'cond'}:
                        slot_state['tp_expected_mode'] = 'limit_in_exchange'
                    if 'tp_confirmed_mode' not in slot_state:
                        slot_state['tp_confirmed_mode'] = str(slot_state.get('tp_mode') or 'limit_in_exchange')
                    if 'tp_switch_pending' not in slot_state:
                        slot_state['tp_switch_pending'] = False
                    if not isinstance(
                        slot_state.get(CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY),
                        list,
                    ):
                        slot_state[CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY] = []
                    tasks = slots_map.get(s_idx, [])
                    
                    # A. Calculate state.
                    
                    # Identify key task IDs.
                    current_dynamic_ids = {
                        "tp": None,
                        "limit_in_exchange": None,
                        "cond": None,
                        "break_even": None,
                    }

                    # Calculate position quantity and cost.
                    fills = CfSwingSlotFills(
                        Decimal(str(slot_state.get('merge_realized_pnl', 0))), is_long_plan,
                    )
                    
                    # Recalculate by iterating tasks.
                    sorted_tasks = sorted(tasks, key=lambda x: x.get('creation_time') or '0')
                    
                    has_completed_entry = False
                    entry_avg_price = 0.0
                    entry_statuses = []
                    has_external_non_terminal_task = False
                    occupied_tray_kinds = set()
                    
                    for child in sorted_tasks:
                        c_params = child.get('params', {})
                        is_auto = as_bool(c_params.get('_is_automated'))
                        c_strat = str(child.get('strategy_name') or '').lower()
                        c_id = child.get('task_id')
                        c_status = str(child.get('status', '')).upper()
                        c_action = str(c_params.get('action', '')).upper()
                        c_tk = cfs01_resolve_child_tray_kind(child, c_params, plan_direction)
                        occupied_tray_kinds.add(c_tk)

                        # Any nonterminal task outside Entry/TP/BE switches TP to COND mode.
                        if c_status != 'WAITING_DISPATCH' and is_non_terminal_status(c_status) and c_tk not in {TRAY_KIND_CF_ENTRY, TRAY_KIND_CF_TP, TRAY_KIND_CF_BE}:
                            has_external_non_terminal_task = True
                        
                        # Track active TP/BE task IDs.
                        if is_auto and (
                            c_status in AUTO_ACTIVE_STATUSES
                            or (c_status in {'PARTIAL', 'CANCELLED'} and not child.get('end_time'))
                            or (c_strat == 'break_even' and c_status in {'SETTLING', 'FAILED'} and break_even_child_is_busy(child))
                        ):
                            is_tp_task = (
                                c_tk == TRAY_KIND_CF_TP
                                or (c_action == 'CLOSE' and c_strat in ['limit_in_exchange', 'cond'])
                            )
                            if is_tp_task:
                                current_dynamic_ids['tp'] = c_id
                                if c_strat == 'limit_in_exchange':
                                    current_dynamic_ids['limit_in_exchange'] = c_id
                                elif c_strat == 'cond':
                                    current_dynamic_ids['cond'] = c_id
                            elif c_strat == 'break_even':
                                current_dynamic_ids['break_even'] = c_id
                            
                        if c_strat == 'wick':
                            wick_s1_enabled = as_bool(c_params.get('s1_enable'))
                            wick_s2_enabled = as_bool(c_params.get('s2_enable'))
                            # CF Entry uses WICK S2; CF manual close uses WICK S1.
                            if wick_s2_enabled:
                                entry_statuses.append(c_status)
                                entry_fill = read_child_fill(child, wick_step='s2')
                                fills.add_entry(entry_fill)
                                if c_status in {'COMPLETED', 'PARTIAL', 'CANCELLED'} and entry_fill[1]:
                                    has_completed_entry = True
                                    entry_avg_price = float(entry_fill[2] / entry_fill[1])
                            if wick_s1_enabled:
                                fills.add_close(read_child_fill(child, wick_step='s1'))
                            continue

                        if is_entry_order_like(c_params, plan_direction):
                            entry_statuses.append(c_status)
                            entry_fill = read_child_fill(child)
                            fills.add_entry(entry_fill)
                            if c_status in {'COMPLETED', 'PARTIAL', 'CANCELLED'} and entry_fill[1]:
                                has_completed_entry = True
                                entry_avg_price = float(entry_fill[2] / entry_fill[1])

                        else:
                            fills.add_close(read_cfswing_close_fill(child, plan_direction, tray_kind=c_tk))

                    # Update slot state.
                    if entry_statuses:
                        slot_state['entry_status'] = entry_statuses[-1]
                        slot_state['entry_ended'] = all(
                            s in ENTRY_TERMINAL_STATUSES for s in entry_statuses
                        )
                    else:
                        slot_state['entry_status'] = slot_state.get('entry_status', 'MISSING')
                        slot_state['entry_ended'] = bool(slot_state.get('entry_ended', False))

                    remaining_qty = max(Decimal("0"), fills.entry_qty - fills.close_qty)
                    net_qty = float(remaining_qty)
                    slot_state['net_qty'] = net_qty
                    slot_state['pnl_net_qty'] = float(fills.priced_net_qty)
                    slot_state['entry_filled'] = float(fills.entry_qty)
                    slot_state['avg_price'] = float(fills.entry_avg)
                    slot_state['close_filled'] = float(fills.close_qty)
                    slot_state['close_avg_price'] = float(fills.close_avg)
                    account_for_auto_order_transfers(slot_state)
                    slot_state['active_dynamic_orders'] = current_dynamic_ids
                    slot_state['realized_pnl'] = float(fills.realized_pnl) # [Fix] Store Slot Realized PnL
                    slot_mass_close_context = get_slot_mass_close_context(slot_state)
                    slot_mass_close_active = bool(
                        isinstance(slot_mass_close_context, dict)
                        and as_bool(slot_mass_close_context.get('active'))
                    )
                    slot_manual_close_mode = str(slot_state.get('manual_close_mode') or '').strip().upper()
                    if (
                        slot_manual_close_mode in {'CHASE', 'MARKET'}
                        and not slot_mass_close_active
                        and slot_state['entry_ended']
                        and net_qty <= 1e-8
                    ):
                        slot_state['manual_close_mode'] = ''
                        slot_manual_close_mode = ''
                    slot_manual_close_requested = (
                        slot_manual_close_mode in {'CHASE', 'MARKET'} or slot_mass_close_active
                    )
                    
                    # Accumulate global totals.
                    global_net_qty += remaining_qty
                    global_priced_net_qty += fills.priced_net_qty
                    global_holding_cost += fills.priced_net_qty * fills.entry_avg
                    global_invested_cost += min(remaining_qty, fills.priced_net_qty) * fills.entry_avg
                    global_realized_pnl += fills.realized_pnl
                    merged_closed_qty = Decimal(str(slot_state.get('merge_closed_qty', 0)))
                    global_close_filled_qty += fills.close_qty + merged_closed_qty
                    global_priced_close_qty += fills.priced_close_qty + merged_closed_qty
                    global_close_filled_value += fills.close_value + Decimal(str(slot_state.get('merge_closed_value', 0)))
                    
                    # Accumulate opening quantity for diagnostics and status.
                    debug_total_open += fills.entry_qty

                    if is_slot_merging(tasks_db[task_id], s_idx):
                        continue
                    tracked_be = slot_state.get('strategy_states', {}).get('break_even')
                    if tracked_be:
                        observe_break_even_child(tracked_be, tasks_db.get(tracked_be.get('child_id')))
                    pending_pause_cleanup_ids = [
                        str(item or '').strip()
                        for item in slot_state.get(CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY, [])
                        if str(item or '').strip()
                    ]
                    if pending_pause_cleanup_ids:
                        try:
                            deleted_cancelled_records = cleanup_cfswing_cancelled_slot_child_records(
                                plan_id=task_id,
                                tasks_db=tasks_db,
                                slot_index=s_idx,
                                cancellation_events=kwargs.get('global_cancel_map'),
                                cleanup_task_ids=pending_pause_cleanup_ids,
                            )
                            slot_state[CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY] = [
                                child_id
                                for child_id in pending_pause_cleanup_ids
                                if child_id in tasks_db
                            ]
                            if deleted_cancelled_records:
                                slot_state.pop('cancelled_record_cleanup_error', None)
                                dlog(
                                    f"CFSWING01-{task_id}",
                                    log_message('plans_plan_both_cfswing01.run_18', f"{s_idx}", f"{deleted_cancelled_records}"),
                                )
                        except Exception as cleanup_e:
                            cleanup_error = str(cleanup_e)
                            if slot_state.get('cancelled_record_cleanup_error') != cleanup_error:
                                slot_state['cancelled_record_cleanup_error'] = cleanup_error
                                dlog(
                                    f"CFSWING01-{task_id}",
                                    log_message('plans_plan_both_cfswing01.run_17', f"{s_idx}", f"{cleanup_error}"),
                                )

                    # B. Reconcile automatic orders.
                    # Adjust dynamically only with a position and a finished or inactive partial entry.
                    # Consider whether every nonzero position should have an order.
                    # TP/BE wait for final entry completion to avoid constantly changing targets.
                    # Requirement: create TP/BE immediately after entry finishes.
                    
                    if (
                        has_completed_entry and not fills.has_unpriced_entry
                        and not plan_mass_close_active and not slot_manual_close_requested
                    ):
                        # Track automatic children dispatched this iteration to prevent duplicate initial and replacement submissions.
                        dispatched_this_cycle = set()
                        previous_tp_mode = str(
                            slot_state.get('tp_confirmed_mode', slot_state.get('tp_mode', 'limit_in_exchange'))
                            or 'limit_in_exchange'
                        ).lower()
                        previous_expected_tp_mode = str(
                            slot_state.get('tp_expected_mode', slot_state.get('tp_mode', 'limit_in_exchange'))
                            or 'limit_in_exchange'
                        ).lower()
                        expected_tp_mode = (
                            'cond'
                            if has_external_non_terminal_task
                            else 'limit_in_exchange'
                        )
                        slot_state['tp_expected_mode'] = expected_tp_mode
                        slot_state['tp_mode'] = expected_tp_mode
                        desired_tp_strategy = str(
                            slot_state.get('tp_expected_mode') or 'limit_in_exchange'
                        ).lower()
                        if desired_tp_strategy not in {'limit_in_exchange', 'cond'}:
                            desired_tp_strategy = 'limit_in_exchange'
                            slot_state['tp_expected_mode'] = desired_tp_strategy
                            slot_state['tp_mode'] = desired_tp_strategy
                        # An expected-mode change enters pending confirmation; subsequent replacements use that state.
                        if previous_expected_tp_mode != desired_tp_strategy:
                            slot_state['tp_switch_pending'] = True
                        desired_tp_order_price = cfs01_resolve_tp_order_price(
                            entry_avg_price,
                            current_params,
                            is_long_plan,
                            desired_tp_strategy,
                        )
                        desired_tp_signature = cfs01_format_tp_signature(
                            desired_tp_strategy,
                            desired_tp_order_price,
                        )
                        desired_be_signature = cfs01_format_be_signature(
                            current_params.get('beTriggerRoi')
                        )
                        if 'strategy_states' not in slot_state:
                            slot_state['strategy_states'] = {}
                        if 'tp' not in slot_state['strategy_states']:
                            slot_state['strategy_states']['tp'] = {
                                'last_spawn_qty': 0.0,
                                'last_tp_signature': '',
                            }
                        elif 'last_tp_signature' not in slot_state['strategy_states']['tp']:
                            slot_state['strategy_states']['tp']['last_tp_signature'] = ''
                        if 'break_even' not in slot_state['strategy_states']:
                            slot_state['strategy_states']['break_even'] = {
                                'last_spawn_qty': 0.0,
                                'last_be_signature': '',
                            }
                        elif 'last_be_signature' not in slot_state['strategy_states']['break_even']:
                            slot_state['strategy_states']['break_even']['last_be_signature'] = ''
                        desired_enable_tp = bool(net_qty > 0 and not auto_close_orders_paused)
                        desired_enable_be = bool(net_qty > 0 and not auto_close_orders_paused)
                        strategy_enable_matrix = {
                            'tp': desired_enable_tp,
                            'break_even': desired_enable_be,
                        }
                        for strat_type, is_enabled in strategy_enable_matrix.items():
                            if is_enabled:
                                continue
                            st_state = slot_state['strategy_states'][strat_type]
                            prev_qty = float(st_state.get('last_spawn_qty', 0.0))
                            prev_signature = ''
                            if strat_type == 'tp':
                                prev_signature = str(st_state.get('last_tp_signature', ''))
                                st_state['last_tp_signature'] = ''
                                slot_state['tp_switch_pending'] = False
                            elif strat_type == 'break_even':
                                prev_signature = str(st_state.get('last_be_signature', ''))
                                st_state['last_be_signature'] = ''
                                reset_break_even_retries(st_state)
                            if abs(prev_qty) > 1e-10 or prev_signature:
                                dlog(
                                    f"CFSWING01-{task_id}",
                                    log_message(
                                        'plans_plan_both_cfswing01.run_16',
                                        f"{s_idx}",
                                        f"{strat_type.upper()}",
                                        f"{prev_qty}",
                                        f"{prev_signature or '--'}",
                                    ),
                                )
                            st_state['last_spawn_qty'] = 0.0

                        # 1. Initial child creation after entry completion
                        initial_auto_derivation = not slot_state['auto_derived'] and net_qty > 0
                        if initial_auto_derivation:
                            initial_tp_label = 'COND' if desired_tp_strategy == 'cond' else 'LIMIT'
                            if auto_close_orders_paused:
                                dlog(
                                    f"CFSWING01-{task_id}",
                                    log_message('plans_plan_both_cfswing01.run_15', f"{s_idx}", f"{net_qty}"),
                                )
                            else:
                                dlog(
                                    f"CFSWING01-{task_id}",
                                    log_message('plans_plan_both_cfswing01.run_14', f"{s_idx}", f"{initial_tp_label}", f"{net_qty}"),
                                )

                            if launcher and desired_enable_tp:
                                tp_p = cfs01_build_auto_tp_params(
                                    plan_params=current_params,
                                    is_long_plan=is_long_plan,
                                    slot_index=s_idx,
                                    amount=net_qty,
                                    entry_price=entry_avg_price,
                                    is_auto_dynamic=False,
                                    tp_strategy=desired_tp_strategy,
                                )
                                asyncio.create_task(dispatch_child_task(task_id, tasks_db, s_idx, tp_p, launcher))
                                dispatched_this_cycle.add('tp')

                            slot_state['auto_derived'] = True
                            if desired_enable_tp:
                                slot_state['strategy_states']['tp']['last_spawn_qty'] = float(net_qty)
                                slot_state['strategy_states']['tp']['last_tp_signature'] = cfs01_format_tp_signature(
                                    desired_tp_strategy,
                                    desired_tp_order_price,
                                )
                            # Initial TP creation also waits for confirmation and retries startup failures.
                            slot_state['tp_switch_pending'] = desired_enable_tp

                        tp_state = slot_state['strategy_states']['tp']
                        last_tp_signature = str(tp_state.get('last_tp_signature', ''))
                        if (
                            slot_state.get('auto_derived')
                            and net_qty > 0
                            and last_tp_signature
                            and last_tp_signature != desired_tp_signature
                        ):
                            slot_state['tp_switch_pending'] = True
                        be_state = slot_state['strategy_states']['break_even']
                        last_be_signature = str(be_state.get('last_be_signature', ''))

                        active_tp_id = slot_state['active_dynamic_orders'].get('tp')
                        active_tp_task = tasks_db.get(active_tp_id) if active_tp_id else None
                        active_tp_strategy = str(active_tp_task.get('strategy_name', '')).lower() if active_tp_task else ''
                        active_tp_status = str(active_tp_task.get('status', '')).upper() if active_tp_task else ''
                        active_tp_price = extract_tp_order_price(active_tp_task) if active_tp_task else 0.0
                        if (
                            slot_state.get('tp_switch_pending')
                            and active_tp_task
                            and active_tp_status in AUTO_ACTIVE_STATUSES
                            and active_tp_strategy == desired_tp_strategy
                            and abs(active_tp_price - desired_tp_order_price) <= 1e-8
                        ):
                            slot_state['tp_switch_pending'] = False
                            tp_state['last_tp_signature'] = desired_tp_signature
                            if previous_tp_mode != desired_tp_strategy:
                                mode_label_map = {
                                    'limit_in_exchange': 'LIMIT',
                                    'cond': 'COND',
                                }
                                prev_label = mode_label_map.get(previous_tp_mode)
                                next_label = mode_label_map.get(desired_tp_strategy)
                                if prev_label and next_label:
                                    dlog(
                                        f"CFSWING01-{task_id}",
                                        log_message('plans_plan_both_cfswing01.run_13', f"{s_idx}", f"{prev_label}", f"{next_label}"),
                                    )
                            slot_state['tp_confirmed_mode'] = desired_tp_strategy
                        
                        # 2. Rebalance dynamically.
                        # Phase A: collect tasks requiring cancellation.
                        tasks_to_cancel = []
                        for strat_type in ['tp', 'break_even']:
                            active_id = slot_state['active_dynamic_orders'].get(strat_type)
                            if active_id:
                                active_task = tasks_db.get(active_id)
                                if active_task:
                                    try:
                                        active_status = str(active_task.get('status', '')).upper()
                                        if active_status not in AUTO_ACTIVE_STATUSES:
                                            continue

                                        if strat_type == 'tp':
                                            if not desired_enable_tp:
                                                tasks_to_cancel.append((strat_type, active_id, 'disabled'))
                                                slot_state['tp_switch_pending'] = False
                                                continue
                                            active_strategy = str(active_task.get('strategy_name', '')).lower()
                                            if active_strategy != desired_tp_strategy:
                                                tasks_to_cancel.append((strat_type, active_id, 'strategy_switch'))
                                                slot_state['tp_switch_pending'] = True
                                                continue
                                            active_tp_price = extract_tp_order_price(active_task)
                                            if abs(active_tp_price - desired_tp_order_price) > 1e-8:
                                                tasks_to_cancel.append((strat_type, active_id, 'price_update'))
                                                slot_state['tp_switch_pending'] = True
                                                continue

                                        if strat_type == 'break_even':
                                            if not desired_enable_be:
                                                tasks_to_cancel.append((strat_type, active_id, 'disabled'))
                                                be_state['last_be_signature'] = ''
                                                continue
                                            active_be_signature = cfs01_extract_be_signature(active_task)
                                            if active_be_signature != desired_be_signature:
                                                tasks_to_cancel.append((strat_type, active_id, 'config_update'))
                                                be_state['last_be_signature'] = ''
                                                continue

                                        order_amt = remaining_auto_order_quantity(active_task)
                                        
                                        if abs(order_amt - net_qty) > 1e-6:
                                            tasks_to_cancel.append((strat_type, active_id, order_amt))
                                    except:
                                        pass
                        
                        # Phase B: send all cancellation signals together.
                        cancelled_dynamic_ids = {str(cancel_id) for _, cancel_id, _ in tasks_to_cancel}
                        if tasks_to_cancel:
                            dlog(f"CFSWING01-{task_id}", log_message(
                                'plans_plan_both_cfswing01.run_12',
                                f"{s_idx}",
                                f"{len(tasks_to_cancel)}",
                                f"{net_qty}",
                            ))
                            auto_clear_pause_cleanup_enabled = cfswing_auto_clear_history_enabled()
                            should_track_pause_cleanup = bool(
                                auto_close_pause_just_enabled
                                and net_qty > 1e-8
                                and auto_clear_pause_cleanup_enabled
                            )
                            pause_cleanup_ids = slot_state.get(
                                CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY,
                                [],
                            )
                            if not isinstance(pause_cleanup_ids, list):
                                pause_cleanup_ids = []
                            tracked_pause_cleanup_ids = {
                                str(item or '').strip()
                                for item in pause_cleanup_ids
                                if str(item or '').strip()
                            }
                            for strat_type, cancel_id, cancel_reason in tasks_to_cancel:
                                child_cancel_event = kwargs.get('global_cancel_map', {}).get(cancel_id)
                                if child_cancel_event and not child_cancel_event.is_set():
                                    tasks_db[cancel_id][REPLACING_AUTO_ORDER] = True
                                    request_task_stop(
                                        tasks_db[cancel_id], child_cancel_event,
                                        StopSource.PLAN_DISABLED if cancel_reason == 'disabled' else StopSource.PLAN_REPLACE,
                                    )
                                cancel_id_text = str(cancel_id or '').strip()
                                if (
                                    should_track_pause_cleanup
                                    and cancel_reason == 'disabled'
                                    and cancel_id_text
                                    and cancel_id_text not in tracked_pause_cleanup_ids
                                ):
                                    pause_cleanup_ids.append(cancel_id_text)
                                    tracked_pause_cleanup_ids.add(cancel_id_text)
                            slot_state[CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY] = pause_cleanup_ids

                        # Phase C: determine replacement requirements.
                        # In COND mode, replace external tasks before TP so TP adapts last.
                        respawn_order = (
                            ['break_even', 'tp']
                            if desired_tp_strategy == 'cond'
                            else ['tp', 'break_even']
                        )
                        for strat_type in respawn_order:
                            # Do not replace automatic orders already created during this iteration.
                            if strat_type in dispatched_this_cycle:
                                continue
                            if not strategy_enable_matrix.get(strat_type, False):
                                continue
                            active_id = slot_state['active_dynamic_orders'].get(strat_type)
                            if active_id and str(active_id) in cancelled_dynamic_ids:
                                continue
                                
                            should_respawn = False
                            manual_replenishment = None
                            
                            st_state = slot_state['strategy_states'][strat_type]
                            last_qty = float(st_state.get('last_spawn_qty', 0.0))
                            
                            if active_id:
                                active_task = tasks_db.get(active_id)
                                if active_task:
                                    try:
                                        if strat_type == 'tp':
                                            active_strategy = str(active_task.get('strategy_name', '')).lower()
                                            if active_strategy == desired_tp_strategy:
                                                order_amt = float(active_task.get('params', {}).get('amount', 0))
                                                active_tp_price = extract_tp_order_price(active_task)
                                                if (
                                                    abs(order_amt - net_qty) <= 1e-6
                                        and abs(active_tp_price - desired_tp_order_price) <= 1e-8
                                                ):
                                                    st_state['last_spawn_qty'] = float(net_qty)
                                                    st_state['last_tp_signature'] = desired_tp_signature
                                                    if slot_state.get('tp_switch_pending'):
                                                        slot_state['tp_switch_pending'] = False
                                        else:
                                            order_amt = float(active_task.get('params', {}).get('amount', 0))
                                            if abs(order_amt - net_qty) <= 1e-6:
                                                # Mark matching quantities as processed.
                                                if st_state.get('child_id') != active_id:
                                                    record_break_even_child(st_state, active_id, net_qty, desired_be_signature)
                                                else:
                                                    st_state['last_spawn_qty'] = float(net_qty)
                                                    st_state['last_be_signature'] = desired_be_signature
                                    except:
                                        pass
                            else:
                                # No active order
                                # Replace only when the quantity changes.
                                # Matching quantities indicate a manual cancellation; respect it.
                                if net_qty > 0 and slot_state['auto_derived']:
                                    manual_replenishment = take_replenishment(
                                        manual_replenishments, tasks_db[task_id], s_idx, strat_type,
                                        occupied_tray_kinds,
                                    )
                                    if strat_type == 'tp':
                                        last_signature = str(st_state.get('last_tp_signature', ''))
                                        if slot_state.get('tp_switch_pending'):
                                            should_respawn = True
                                        elif abs(net_qty - last_qty) > 1e-6:
                                            should_respawn = True
                                        elif last_signature != desired_tp_signature:
                                            slot_state['tp_switch_pending'] = True
                                            should_respawn = True
                                    elif (
                                        st_state.get('protection_issue') != 'UNKNOWN'
                                        and not break_even_child_is_busy(tasks_db.get(st_state.get('child_id')))
                                    ):
                                        should_respawn = (
                                            abs(net_qty - last_qty) > 1e-6
                                            or last_be_signature != desired_be_signature
                                        )
                                        
                            if should_respawn or manual_replenishment is not None:
                                if manual_replenishment is None:
                                    dlog(f"CFSWING01-{task_id}", log_message(
                                        'plans_plan_both_cfswing01.run_11',
                                        f"{s_idx}",
                                        f"{strat_type}",
                                        f"{net_qty}",
                                    ))
                                new_params = {}
                                if strat_type == 'tp':
                                    new_params = cfs01_build_auto_tp_params(
                                        plan_params=current_params,
                                        is_long_plan=is_long_plan,
                                        slot_index=s_idx,
                                        amount=net_qty,
                                        entry_price=entry_avg_price,
                                        is_auto_dynamic=True,
                                        tp_strategy=desired_tp_strategy,
                                    )
                                    if should_respawn:
                                        slot_state['tp_switch_pending'] = True
                                elif strat_type == 'break_even':
                                    new_params = {
                                        "exchange": current_params.get('exchange'),
                                        "account": current_params.get('account'),
                                        "symbol": base,
                                        "quote_currency": quote,
                                        "amount": net_qty,
                                        "orderMode": "BY_BASE",
                                        "entryPrice": entry_avg_price,
                                        "_is_automated": True,
                                        "_si": s_idx,
                                        "_is_auto_dynamic": not initial_auto_derivation,
                                    }
                                    new_params.update({"strategy_name": "break_even", "executionType": "MARKET_MONITOR", "triggerType": "ROI", "amountType": "COIN"})
                                    apply_plan_hyperliquid_dex(new_params, current_params)
                                
                                # Override quantity for TP/BE only.
                                new_params['amount'] = net_qty
                                if manual_replenishment is not None:
                                    child_id = None
                                    try:
                                        if launcher:
                                            result = await dispatch_child_task(
                                                task_id, tasks_db, s_idx, new_params, launcher,
                                                replenish_strategy=strat_type,
                                            )
                                            if result.get('status') == 'success':
                                                child_id = result.get('child_id')
                                    finally:
                                        resolve_replenishment(manual_replenishment, child_id)
                                    if not child_id:
                                        continue
                                    if strat_type == 'break_even':
                                        record_break_even_child(st_state, child_id, net_qty, desired_be_signature)
                                        continue
                                elif strat_type == 'break_even':
                                    parent = tasks_db[task_id]
                                    if not launcher or parent.get('status') != 'RUNNING' or is_plan_stopping(parent, cancel_event):
                                        continue
                                    dispatched_this_cycle.add('break_even')
                                    existing_task_ids = set()

                                    async def dispatch_be():
                                        existing_task_ids.update(tasks_db)
                                        return await dispatch_child_task(task_id, tasks_db, s_idx, new_params, launcher)

                                    def find_created_be():
                                        return next((
                                            child_id for child_id in tasks_db.keys() - existing_task_ids
                                            if tasks_db[child_id].get('parent_id') == task_id
                                            and tasks_db[child_id].get('strategy_name') == 'break_even'
                                            and get_slot_index_from_params(tasks_db[child_id].get('params', {})) == s_idx
                                            and as_bool(tasks_db[child_id].get('params', {}).get('_is_automated'))
                                        ), None)

                                    dispatch_error = await try_dispatch_break_even(
                                        st_state, net_qty, desired_be_signature, dispatch_be, find_created_be,
                                    )
                                    if dispatch_error is not None:
                                        dlog(f"CFSWING01-{task_id}", log_message(
                                            'plans_plan_both_cfswing01.be_dispatch_failed', s_idx, dispatch_error,
                                        ))
                                    continue
                                elif launcher:
                                    asyncio.create_task(dispatch_child_task(task_id, tasks_db, s_idx, new_params, launcher))
                                if launcher:
                                    # Update last_spawn_qty immediately to prevent duplicate dispatches.
                                    st_state['last_spawn_qty'] = float(net_qty)
                                    if strat_type == 'tp':
                                        st_state['last_tp_signature'] = desired_tp_signature

                    # Update Latch State - REMOVED (Handled per strategy above)
                    # if not slot_state.get('initial_spawn_done') and slot_state['auto_derived']:
                    #      slot_state['initial_spawn_done'] = True

                reject_remaining_replenishments(manual_replenishments)

                # Slot-level manual closing state machine
                if not plan_mass_close_active:
                    global_cancel_map = kwargs.get('global_cancel_map', {})
                    for slot_index in sorted(all_involved_slots):
                        target_slot_state = slots_data.get(str(slot_index))
                        slot_mass_close_context = get_slot_mass_close_context(target_slot_state)
                        slot_mass_close_active = bool(
                            isinstance(slot_mass_close_context, dict)
                            and as_bool(slot_mass_close_context.get('active'))
                        )
                        if not slot_mass_close_active:
                            continue
                        if not isinstance(target_slot_state, dict):
                            continue

                        mode_upper = str(slot_mass_close_context.get('mode') or 'CHASE').strip().upper()
                        if mode_upper not in {'CHASE', 'MARKET'}:
                            mode_upper = 'CHASE'
                        phase_upper = str(slot_mass_close_context.get('phase') or 'PREPARED').strip().upper()

                        if phase_upper in {'PREPARED', 'WAIT_CHILD_CANCEL_BEFORE_DISPATCH'} and mode_upper == 'CHASE':
                            if phase_upper == 'PREPARED':
                                slot_mass_close_context['cancel_target_ids'] = request_cancel_children(
                                    task_id,
                                    tasks_db,
                                    global_cancel_map,
                                    include_mass_close=False,
                                    slot_index=slot_index,
                                    reason=fi18n('ui.backend.text.plan_both_cfswing01_run_020', {'p0': str(slot_index)}),
                                )
                                slot_mass_close_context['phase'] = 'WAIT_CHILD_CANCEL_BEFORE_DISPATCH'
                                dlog(
                                    f"CFSWING01-{task_id}",
                                    log_message(
                                        'plans_plan_both_cfswing01.run_10',
                                        f"{slot_index}",
                                        f"{len(slot_mass_close_context['cancel_target_ids'])}",
                                    ),
                                )

                            if are_child_ids_terminal(
                                slot_mass_close_context.get('cancel_target_ids', []),
                                tasks_db,
                            ):
                                dispatched_count = cfs01_dispatch_slot_mass_close_order(
                                    task_id,
                                    child_tasks,
                                    slot_index,
                                    target_slot_state,
                                    current_params,
                                    plan_direction,
                                    is_long_plan,
                                    base,
                                    quote,
                                    mode_upper,
                                    launcher,
                                )
                                slot_mass_close_context['phase'] = 'SETTLING'
                                slot_mass_close_context['dispatched_count'] = dispatched_count
                            else:
                                continue

                        elif phase_upper == 'PREPARED' and mode_upper == 'MARKET':
                            slot_mass_close_context['cancel_target_ids'] = request_cancel_children(
                                task_id,
                                tasks_db,
                                global_cancel_map,
                                include_mass_close=False,
                                slot_index=slot_index,
                                reason=fi18n('ui.backend.text.plan_both_cfswing01_run_022', {'p0': str(slot_index)}),
                            )
                            dispatched_count = cfs01_dispatch_slot_mass_close_order(
                                task_id,
                                child_tasks,
                                slot_index,
                                target_slot_state,
                                current_params,
                                plan_direction,
                                is_long_plan,
                                base,
                                quote,
                                mode_upper,
                                launcher,
                            )
                            slot_mass_close_context['phase'] = 'SETTLING'
                            slot_mass_close_context['dispatched_count'] = dispatched_count

                        current_phase_upper = str(slot_mass_close_context.get('phase') or '').strip().upper()
                        current_net_qty = float(target_slot_state.get('net_qty', 0) or 0)
                        entry_ended = as_bool(target_slot_state.get('entry_ended'))
                        if (
                            current_phase_upper in {'SETTLING', 'FINAL_CANCEL'}
                            and entry_ended
                            and current_net_qty <= 1e-8
                        ):
                            slot_mass_close_context['final_cancel_target_ids'] = request_cancel_children(
                                task_id,
                                tasks_db,
                                global_cancel_map,
                                include_mass_close=True,
                                slot_index=slot_index,
                                reason=fi18n('ui.backend.text.plan_both_cfswing01_run_023', {'p0': str(slot_index)}),
                            )
                            if are_child_ids_terminal(
                                slot_mass_close_context.get('final_cancel_target_ids', []),
                                tasks_db,
                            ):
                                dlog(
                                    f"CFSWING01-{task_id}",
                                    log_message('plans_plan_both_cfswing01.run_09', f"{slot_index}"),
                                )
                                target_slot_state['manual_close_mode'] = ''
                                slot_mass_close_context['phase'] = 'DONE'
                                slot_mass_close_context['active'] = False
                            else:
                                slot_mass_close_context['phase'] = 'FINAL_CANCEL'

                # Plan-wide close-all state machine
                if plan_mass_close_active and isinstance(plan_mass_close_context, dict):
                    global_cancel_map = kwargs.get('global_cancel_map', {})
                    mode_upper = str(plan_mass_close_context.get('mode') or 'CHASE').strip().upper()
                    if mode_upper not in {'CHASE', 'MARKET'}:
                        mode_upper = 'CHASE'

                    phase_upper = str(plan_mass_close_context.get('phase') or 'PREPARED').strip().upper()

                    if phase_upper in {'PREPARED', 'WAIT_CHILD_CANCEL_BEFORE_DISPATCH'} and mode_upper == 'CHASE':
                        if phase_upper == 'PREPARED':
                            plan_mass_close_context['cancel_target_ids'] = request_cancel_children(
                                task_id,
                                tasks_db,
                                global_cancel_map,
                                include_mass_close=False,
                                reason=fi18n('ui.backend.text.plan_both_cfswing01_run_025'),
                            )
                            plan_mass_close_context['phase'] = 'WAIT_CHILD_CANCEL_BEFORE_DISPATCH'
                            dlog(
                                f"CFSWING01-{task_id}",
                                log_message('plans_plan_both_cfswing01.run_08', f"{len(plan_mass_close_context['cancel_target_ids'])}"),
                            )

                        remaining_refs = collect_non_terminal_child_refs(
                            task_id,
                            tasks_db,
                            include_mass_close=False,
                        )
                        if are_child_ids_terminal(
                            plan_mass_close_context.get('cancel_target_ids', []),
                            tasks_db,
                        ):
                            dispatched_count = cfs01_dispatch_plan_mass_close_orders(
                                task_id,
                                child_tasks,
                                slots_data,
                                current_params,
                                plan_direction,
                                is_long_plan,
                                base,
                                quote,
                                mode_upper,
                                launcher,
                            )
                            plan_mass_close_context['phase'] = 'SETTLING'
                            plan_mass_close_context['dispatched_count'] = dispatched_count
                            tasks_db[task_id]['status'] = 'SETTLING'
                            tasks_db[task_id]['progress'] = (
                                fi18n('ui.backend.text.plan_both_cfswing01_run_027', {'p0': str(dispatched_count)})
                                if dispatched_count > 0
                                else fi18n('ui.backend.text.plan_both_cfswing01_run_028')
                            )
                        else:
                            tasks_db[task_id]['status'] = 'SETTLING'
                            tasks_db[task_id]['progress'] = (
                                fi18n('ui.backend.text.plan_both_cfswing01_run_029', {'p0': str(len(remaining_refs))})
                            )

                    elif phase_upper == 'PREPARED' and mode_upper == 'MARKET':
                        plan_mass_close_context['cancel_target_ids'] = request_cancel_children(
                            task_id,
                            tasks_db,
                            global_cancel_map,
                            include_mass_close=False,
                            reason=fi18n('ui.backend.text.plan_both_cfswing01_run_030'),
                        )
                        dispatched_count = cfs01_dispatch_plan_mass_close_orders(
                            task_id,
                            child_tasks,
                            slots_data,
                            current_params,
                            plan_direction,
                            is_long_plan,
                            base,
                            quote,
                            mode_upper,
                            launcher,
                        )
                        plan_mass_close_context['phase'] = 'SETTLING'
                        plan_mass_close_context['dispatched_count'] = dispatched_count
                        tasks_db[task_id]['status'] = 'SETTLING'
                        tasks_db[task_id]['progress'] = (
                            fi18n('ui.backend.text.plan_both_cfswing01_run_031', {'p0': str(dispatched_count)})
                            if dispatched_count > 0
                            else fi18n('ui.backend.text.plan_both_cfswing01_run_032')
                        )

                    current_phase_upper = str(plan_mass_close_context.get('phase') or '').strip().upper()
                    if current_phase_upper in {'SETTLING', 'FINAL_CANCEL'} and global_net_qty <= Decimal("1e-6"):
                        plan_mass_close_context['final_cancel_target_ids'] = request_cancel_children(
                            task_id,
                            tasks_db,
                            global_cancel_map,
                            include_mass_close=True,
                            reason=fi18n('ui.backend.text.plan_both_cfswing01_run_033'),
                        )
                        remaining_refs = collect_non_terminal_child_refs(
                            task_id,
                            tasks_db,
                            include_mass_close=True,
                        )
                        if are_child_ids_terminal(
                            plan_mass_close_context.get('final_cancel_target_ids', []),
                            tasks_db,
                        ):
                            dlog(
                                f"CFSWING01-{task_id}",
                                log_message('plans_plan_both_cfswing01.run_07'),
                            )
                            tasks_db[task_id]['status'] = 'COMPLETED'
                            tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cfswing01_run_035')
                            if tasks_db[task_id].get('error'):
                                tasks_db[task_id]['error'] = None
                            plan_mass_close_context['phase'] = 'DONE'
                            plan_mass_close_context['active'] = False
                            cancel_event.set()
                        else:
                            plan_mass_close_context['phase'] = 'FINAL_CANCEL'
                            tasks_db[task_id]['status'] = 'SETTLING'
                            tasks_db[task_id]['progress'] = (
                                fi18n('ui.backend.text.plan_both_cfswing01_run_036', {'p0': str(len(remaining_refs))})
                            )



                # 3. Calculate global metrics.
                global_avg_price = Decimal("0")
                if global_priced_net_qty > 0:
                    global_avg_price = global_holding_cost / global_priced_net_qty
                global_close_avg_price = Decimal("0")
                if global_priced_close_qty > 0:
                    global_close_avg_price = global_close_filled_value / global_priced_close_qty

                current_price, pnl_price_type = await pnl_price.read_price()
                unrealized_pnl = Decimal("0")
                
                if current_price > 0 and global_priced_net_qty > 0:
                    curr_p_dec = Decimal(str(current_price))
                    if is_long_plan:
                        unrealized_pnl = (curr_p_dec - global_avg_price) * global_priced_net_qty
                    else:
                        unrealized_pnl = (global_avg_price - curr_p_dec) * global_priced_net_qty

                # 4. Apply granular global risk limits.
                # Convert base quantities to quote values for stop-loss thresholds.
                if order_mode == 'BY_BASE':
                    # Use average entry price to convert the planned base quantity to quote value.
                    plan_value_in_usdt = total_plan_amount * global_avg_price if global_avg_price > 0 else Decimal("0")
                    initial_stop_loss = plan_value_in_usdt * Decimal(str(global_sl_ratio))
                else:
                    # Amount mode uses the planned quote amount directly.
                    initial_stop_loss = total_plan_amount * Decimal(str(global_sl_ratio))
                
                risk_adjustment = Decimal("0")
                if global_realized_pnl > 0:
                    if include_profit: risk_adjustment = global_realized_pnl
                elif global_realized_pnl < 0:
                    if include_loss: risk_adjustment = global_realized_pnl

                effective_stop_loss = initial_stop_loss + risk_adjustment
                
                if unrealized_pnl < -effective_stop_loss:
                    msg = (fi18n('ui.backend.text.plan_both_cfswing01_run_037', {'p0': format(unrealized_pnl, f'.2f'), 'p1': format(effective_stop_loss, f'.2f'), 'p2': format(initial_stop_loss, f'.2f'), 'p3': format(risk_adjustment, f'.2f')}))
                    dlog(f"CFSWING01-{task_id}", msg)
                    
                    # 1. Enter SETTLING first.
                    tasks_db[task_id]['status'] = 'SETTLING'
                    tasks_db[task_id]['error'] = fi18n('ui.backend.text.plan_both_cfswing01_run_038')
                    
                    # Emergency closing retries: up to ten attempts, six seconds apart.
                    is_cleared = False
                    
                    if global_net_qty > 0 and launcher:
                        raw_sym = current_params.get('symbol', '')
                        base_symbol = raw_sym.split('/')[0] if '/' in raw_sym else raw_sym.split('_')[0]

                        sl_params = {
                            'exchange': current_params.get('exchange'),
                            'account': current_params.get('account'),
                            'account_desc': current_params.get('account_desc'),
                            'symbol': base_symbol,
                            'quote_currency': current_params.get('quote_currency') or current_params.get('quoteCurrency') or '',
                            'marketType': 'FUTURES',
                            'strategy_name': 'chase',
                            'action': 'CLOSE',
                            'side': 'SELL' if is_long_plan else 'BUY',
                            'amount': float(global_net_qty),
                            'executionMode': 'MARKET',
                            'orderMode': 'BY_BASE',
                            'is_entry_order': False,
                            'chaseInterval': 1.0,
                            '_si': 99999,
                            'entryPrice': float(global_avg_price)
                        }
                        apply_plan_hyperliquid_dex(sl_params, current_params)
                        
                        # Define the remaining quantity outside the loop.
                        remaining_qty_to_close = float(global_net_qty)

                        # Retry loop
                        for attempt in range(1, 11):
                            # Exit when no quantity remains to close.
                            if remaining_qty_to_close <= 0:
                                is_cleared = True
                                break
                            
                            # Close only the remaining quantity each time.
                            sl_params['amount'] = remaining_qty_to_close
                            
                            try:
                                dlog(f"CFSWING01-{task_id}", log_message(
                                    'plans_plan_both_cfswing01.run_06',
                                    f"{attempt}",
                                    f"{remaining_qty_to_close:.6f}",
                                ))
                                sl_child_id = await launcher('chase', sl_params, task_id)
                                
                                success_this_round = False
                                filled_this_round = 0.0

                                for _ in range(20):
                                    await asyncio.sleep(1)
                                    child_task = tasks_db.get(sl_child_id, {})
                                    c_stat = child_task.get('status')

                                    # Read current confirmed fills.
                                    if child_task.get('realtime_stats'):
                                        stats = child_task['realtime_stats']
                                        filled_this_round = float(stats.get('filled_qty') or 0)
                                    
                                    if c_stat == 'COMPLETED':
                                        success_this_round = True
                                        break
                                    if c_stat in ['FAILED', 'CANCELLED']:
                                        break
                                
                                # Subtract fills from the remaining quantity.
                                if filled_this_round > 0:
                                    remaining_qty_to_close -= filled_this_round
                                    if remaining_qty_to_close < 0: remaining_qty_to_close = 0

                                # Success requires COMPLETED and zero remaining quantity.
                                if success_this_round and remaining_qty_to_close <= 0:
                                    dlog(f"CFSWING01-{task_id}", log_message('plans_plan_both_cfswing01.run_05'))
                                    is_cleared = True
                                    break
                                else:
                                    dlog(f"CFSWING01-{task_id}", log_message(
                                        'plans_plan_both_cfswing01.run_04',
                                        f"{filled_this_round}",
                                        f"{remaining_qty_to_close}",
                                    ))
                                    await asyncio.sleep(6)
                                    
                            except Exception as sl_e:
                                dlog(f"CFSWING01-{task_id}", log_message('plans_plan_both_cfswing01.run_03', f"{sl_e}"))
                                await asyncio.sleep(6)
                    else:
                        is_cleared = True

                    # 2. Choose the final state from the closing outcome.
                    await finish_plan(
                        task_id, tasks_db, global_cancel_map,
                        'COMPLETED' if is_cleared else 'FAILED',
                    )
                    if is_cleared:
                        tasks_db[task_id]['error'] = fi18n('ui.backend.text.plan_both_cfswing01_run_043')
                    else:
                        tasks_db[task_id]['error'] = fi18n('ui.backend.text.plan_both_cfswing01_run_044')

                    cancel_event.set()
                    break

                # 5. Publish status.
                progress_pct = 0
                if total_plan_amount > 0:
                    # Select progress calculation by quantity mode.
                    if order_mode == 'BY_BASE':
                        # Base mode divides opened base quantity by planned base quantity.
                        progress_pct = (float(global_net_qty) / float(total_plan_amount)) * 100
                    else:
                        # Quote mode divides opened quote cost by planned quote cost.
                        progress_pct = (float(global_invested_cost) / float(total_plan_amount)) * 100
                
                if progress_pct >= 98:
                    prog_status = fi18n('ui.backend.text.plan_both_cfswing01_run_045', {'p0': format(progress_pct, f'.0f')})
                else:
                    prog_status = fi18n('ui.backend.text.plan_both_cfswing01_run_046', {'p0': format(progress_pct, f'.0f')})
                
                if active_children_count == 0 and global_net_qty == 0 and debug_total_open > 0:
                    prog_status = fi18n('ui.backend.text.plan_both_cfswing01_run_047')
                if plan_mass_close_active:
                    prog_status = str(tasks_db[task_id].get('progress') or prog_status)

                stop_price = 0.0
                if global_priced_net_qty > 0:
                    loss_limit = float(effective_stop_loss)
                    rem_float = float(global_priced_net_qty)
                    avg_float = float(global_avg_price)
                    if is_long_plan:
                        stop_price = avg_float - (loss_limit / rem_float)
                    else:
                        stop_price = avg_float + (loss_limit / rem_float)

                tasks_db[task_id]['realtime_stats'] = {
                    "pnlPriceType": pnl_price_type,
                    "realtimePrice": float(current_price),
                    "stopLossTriggerPrice": float(stop_price),
                    "investedAmount": float(global_invested_cost),
                    "totalPlanAmount": float(total_plan_amount),
                    "investedQty": float(global_net_qty),
                    "realizedPnl": float(global_realized_pnl),
                    "unrealizedPnl": float(unrealized_pnl),
                    "progressStatus": prog_status,
                    "beProtectionIssues": [
                        {"slotIndex": index, "reason": issue}
                        for index in sorted(all_involved_slots)
                        if (slot := slots_data[str(index)]).get('net_qty', 0) > 0
                        and (issue := slot.get('strategy_states', {}).get('break_even', {}).get('protection_issue'))
                        and (issue == 'UNKNOWN' or not slot.get('auto_close_orders_paused'))
                    ],
                    "avgEntryPrice": float(global_avg_price),
                    "closeAvgPrice": float(global_close_avg_price),
                    "closeFilledQty": float(global_close_filled_qty),
                    "remainingQty": float(global_net_qty),
                    "orderMode": order_mode,  # Expose the display unit for frontend rendering.
                    "debug_profit_switch": include_profit,
                    "debug_loss_switch": include_loss
                }
                
                if (active_children_count > 0 or global_net_qty > 0) and not plan_mass_close_active:
                    tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cfswing01_run_048', {'p0': format(float(global_net_qty), f'.4f'), 'p1': format(float(unrealized_pnl), f'.2f')})
            
            except Exception as inner_e:
                reject_remaining_replenishments(manual_replenishments)
                dlog(f"CFSWING01-{task_id}", f"⚠️ Plan Loop Error: {inner_e}")
                traceback.print_exc()
                await asyncio.sleep(2)

    except (Exception, ExchangeAuthFailure) as e:
        dlog(f"CFSWING01-{task_id}", f"🔥 Plan Fatal Crash: {e}")
        await finish_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}), 'FAILED')
        tasks_db[task_id]['error'] = str(e)
    finally:
        reject_remaining_replenishments(pending_replenishments(task_id))
        abort_pending_merge(task_id, tasks_db)
        if tasks_db[task_id]['status'] not in CHILD_TERMINAL_STATUSES:
            await finish_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}), 'CANCELLED')
        try:
            await pnl_price.close()
        except Exception as unsub_e:
            dlog(f"CFSWING01-{task_id}", log_message('plans_plan_both_cfswing01.run_02', f"{unsub_e}"))
        dlog(f"CFSWING01-{task_id}", log_message('plans_plan_both_cfswing01.run_01'))

# Dispatch interface
async def dispatch_child_task(
    parent_task_id, tasks_db, slot_index, strategy_config, launcher_callback, *, replenish_strategy=None,
):
    parent = tasks_db.get(parent_task_id)
    if parent and is_slot_merging(parent, int(slot_index)):
        return {"status": "error", "code": "merge_in_progress"}
    if not parent: return {"status": "error", "msg": "Parent task missing"}
    if is_plan_stopping(parent):
        return {"status": "error", "msg": fi18n('ui.backend.text.plan_stopping_dispatch_rejected')}

    try:
        normalized_slot_index = int(slot_index)
    except Exception:
        normalized_slot_index = slot_index

    plan_params = parent['params']
    plan_direction = normalize_plan_direction(plan_params.get('direction', 'LONG'))
    is_long = (plan_direction == 'LONG')

    child_params = strategy_config.copy()
    strategy_name = child_params.get('strategy_name')
    if not strategy_name:
        return {"status": "error", "msg": "No strategy_name provided"}

    if normalized_slot_index != 99999 and not is_entry_order_like(child_params, plan_direction):
        if not is_slot_entry_ended(parent_task_id, normalized_slot_index, tasks_db, plan_direction):
            msg = fi18n('ui.backend.text.plan_both_cfswing01_dispatch_child_task_001', {'p0': str(normalized_slot_index)})
            dlog(f"CFSWING01-{parent_task_id}", msg)
            return {"status": "error", "msg": msg}
    
    if child_params.get('strategy_name') == 'limit_in_exchange' and as_bool(child_params.get('_is_automated')):
        limit_price_raw = child_params.get('limitPrice', child_params.get('price', 0))
        try:
            limit_price = float(limit_price_raw)
        except Exception:
            limit_price = 0.0

        if limit_price <= 0:
            tp_ratio = cfs01_get_take_profit_ratio_pct(plan_params) / 100.0
            entry_p = float(child_params.get('entryPrice', 0))
            if entry_p > 0:
                tp_price = entry_p * (1 + tp_ratio) if is_long else entry_p * (1 - tp_ratio)
                child_params['limitPrice'] = tp_price

        child_params['triggerPrice'] = 0
        child_params['triggerCondition'] = '>=' if is_long else '<='
        child_params['limitExecutionMode'] = 'LIMIT'
        child_params['timeInForce'] = 'GTC'
        child_params['orderMode'] = 'BY_BASE'
        child_params['side'] = 'SELL' if is_long else 'BUY'
        child_params['action'] = 'CLOSE'
        child_params['_readOnlyFields'] = [
            'symbol',
            'action',
            'side',
            'amount',
            'orderMode',
            'triggerPrice',
            'triggerCondition',
            'limitExecutionMode',
            'timeInForce',
        ]

    if child_params.get('strategy_name') == 'cond' and as_bool(child_params.get('_is_automated')):
        trigger_price = safe_float(child_params.get('triggerPrice'), 0.0)
        if trigger_price <= 0:
            entry_p = safe_float(child_params.get('entryPrice'), 0.0)
            if entry_p > 0:
                trigger_price = cfs01_resolve_tp_order_price(
                    entry_p,
                    plan_params,
                    is_long,
                    'cond',
                )
        child_params['triggerPrice'] = trigger_price
        child_params['triggerPriceRef'] = str(child_params.get('triggerPriceRef') or 'LAST').upper()
        if child_params['triggerPriceRef'] not in ['LAST', 'MARK']:
            child_params['triggerPriceRef'] = 'LAST'
        child_params['triggerCondition'] = str(child_params.get('triggerCondition') or ('>=' if is_long else '<='))
        child_params['action'] = 'CLOSE'
        child_params['side'] = 'SELL' if is_long else 'BUY'
        child_params['orderMode'] = 'BY_BASE'
        child_params['orderType'] = str(child_params.get('orderType') or 'MARKET').upper()
        if child_params['orderType'] not in ['MARKET', 'LIMIT']:
            child_params['orderType'] = 'MARKET'
        child_params['timeInForce'] = str(child_params.get('timeInForce') or 'GTC').upper()
        if child_params['orderType'] == 'LIMIT':
            child_params['orderPrice'] = safe_float(child_params.get('orderPrice'), 0.0)
            if child_params['orderPrice'] <= 0:
                child_params['orderPrice'] = trigger_price
        else:
            child_params['orderPrice'] = 0
        child_params['_readOnlyFields'] = [
            'symbol',
            'action',
            'side',
            'amount',
            'orderMode',
            'triggerPriceRef',
            'triggerPrice',
            'triggerCondition',
            'orderType',
            'orderPrice',
            'timeInForce',
        ]

    if child_params.get('strategy_name') == 'break_even' and as_bool(child_params.get('_is_automated')):
        child_params['action'] = 'CLOSE'
        child_params['closeSide'] = 'LONG' if is_long else 'SHORT'
        if not child_params.get('triggerRoi'): child_params['triggerRoi'] = plan_params.get('beTriggerRoi')
        if not child_params.get('premiumRate'): child_params['premiumRate'] = plan_params.get('bePremiumRate')
        if not child_params.get('premiumType'): child_params['premiumType'] = plan_params.get('bePremiumType')
        child_params['_readOnlyFields'] = ['symbol', 'closeSide', 'amount', 'amountType', 'triggerType', 'triggerRoi']

    child_params['exchange'] = plan_params.get('exchange')
    child_params['account'] = plan_params.get('account')
    child_params['account_desc'] = plan_params.get('account_desc')
    
    sym_parts = plan_params.get('symbol', '/').split('/')
    if len(sym_parts) >= 2:
        child_params['symbol'] = sym_parts[0]
        child_params['quote_currency'] = sym_parts[1]
    
    child_params['marketType'] = 'FUTURES'
    child_params['_si'] = normalized_slot_index
    apply_plan_hyperliquid_dex(child_params, plan_params)

    # Unified tray metadata: _si/_ti/_tk
    if not child_params.get('_tk'):
        strategy_lower = str(child_params.get('strategy_name') or strategy_name or '').lower()
        is_auto = as_bool(child_params.get('_is_automated'))
        action = str(child_params.get('action', '')).upper()
        is_entry_like = is_entry_order_like(child_params, plan_direction)

        if strategy_lower == 'break_even':
            child_params['_tk'] = TRAY_KIND_CF_BE
        elif strategy_lower in ['limit_in_exchange', 'cond'] and is_auto and action == 'CLOSE':
            child_params['_tk'] = TRAY_KIND_CF_TP
        elif is_entry_like:
            child_params['_tk'] = TRAY_KIND_CF_ENTRY
        else:
            child_params['_tk'] = TRAY_KIND_CF_EXIT

    if child_params.get('_ti') is None:
        tk = str(child_params.get('_tk') or '')
        if tk == TRAY_KIND_CF_ENTRY:
            child_params['_ti'] = 0
        elif tk == TRAY_KIND_CF_TP:
            child_params['_ti'] = 1
        elif tk == TRAY_KIND_CF_BE:
            child_params['_ti'] = 2
        elif normalized_slot_index == 99999:
            child_params['_ti'] = 99999
        else:
            child_params['_ti'] = 101
        
    child_id = await launcher_callback(strategy_name, child_params, parent_task_id)
    message = (
        manual_replenish_log(replenish_strategy, normalized_slot_index, child_id)
        if replenish_strategy is not None
        else log_message('plans_plan_both_cfswing01.dispatch_child_task_01', normalized_slot_index, child_id)
    )
    dlog(f"CFSWING01-{parent_task_id}", message)
    return {"status": "success", "child_id": child_id}


