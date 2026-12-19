from main_app.log_text import log_message
from exchanges.core.auth_failure import ExchangeAuthFailure
# plans/plan_both_CFswing02.py | V7.4 - Defined variable references
import asyncio
import traceback
from datetime import datetime, timezone
from decimal import Decimal, getcontext
from exchanges.core.symbol_input import build_exchange_symbol_input
from exchanges.utils import dlog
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
    TRAY_KIND_CF02_BE,
    TRAY_KIND_CF02_ENTRY,
    TRAY_KIND_CF02_SL,
    TRAY_KIND_CF02_EXIT,
    TRAY_KIND_CF02_TP,
)
from plans.cfswing_auto_order_history_cleanup_settings import (
    is_auto_clear_invalid_auto_order_history_enabled as cfswing_auto_clear_history_enabled,
)
from plans.cfswing_cancelled_record_cleanup import cleanup_cfswing_cancelled_slot_child_records

from plans.cfswing_slot_merge import is_slot_merging, abort_pending_merge


def can_auto_dispatch_children(parent_task, slot_index=None):
    return (slot_index is None or not is_slot_merging(parent_task, slot_index)) and manual_can_auto_dispatch_children(parent_task, slot_index)


getcontext().prec = 50


def cfs02_optional_positive_float(raw):
    if raw is None:
        return None
    if isinstance(raw, str) and not raw.strip():
        return None
    try:
        value = float(raw)
    except Exception:
        return None
    if value <= 0:
        return None
    return value


def cfs02_normalize_baseline_mode(raw_mode):
    mode = str(raw_mode or '').strip().upper()
    if mode in {'SL_PLUS_RR', 'TP_PLUS_RR', 'SL_RATIO_PLUS_RR', 'TP_RATIO_PLUS_RR'}:
        return mode
    return 'SL_PLUS_RR'


def cfs02_get_plan_baseline_mode(plan_params):
    if not isinstance(plan_params, dict):
        return 'SL_PLUS_RR'
    return cfs02_normalize_baseline_mode(
        plan_params.get('baselineMode') or plan_params.get('baseline_mode')
    )


CFS02_START_RUNTIME_DEFAULT_FIELDS = (
    ('defaultRrRatio', 'default_rr_ratio'),
    ('defaultBeRiskRatio', 'default_be_risk_ratio'),
    ('defaultSlRatio', 'default_sl_ratio'),
    ('defaultTpRatio', 'default_tp_ratio'),
)


def cfs02_get_runtime_value(runtime_params, *keys):
    if not isinstance(runtime_params, dict):
        return None, False
    for key in keys:
        if key in runtime_params:
            return runtime_params.get(key), True
    return None, False


def build_start_runtime_params(parent_task=None, runtime_params=None):
    start_params = {}

    raw_baseline_mode, has_baseline_mode = cfs02_get_runtime_value(
        runtime_params,
        'baselineMode',
        'baseline_mode',
    )
    if has_baseline_mode:
        baseline_mode = cfs02_normalize_baseline_mode(raw_baseline_mode)
        start_params['baselineMode'] = baseline_mode
        start_params['baseline_mode'] = baseline_mode

    for camel_key, snake_key in CFS02_START_RUNTIME_DEFAULT_FIELDS:
        raw_value, has_value = cfs02_get_runtime_value(runtime_params, camel_key, snake_key)
        if not has_value:
            continue
        value = cfs02_optional_positive_float(raw_value)
        if value is None:
            continue
        start_params[camel_key] = value
        start_params[snake_key] = value

    return start_params


def cfs02_calc_sl_ratio(entry_price, sl_price, is_long_plan):
    entry = safe_float(entry_price, 0.0)
    sl = safe_float(sl_price, 0.0)
    if entry <= 0 or sl <= 0:
        return None
    ratio = (entry - sl) / entry if is_long_plan else (sl - entry) / entry
    if ratio <= 0:
        return None
    return ratio


def cfs02_calc_tp_ratio(entry_price, tp_price, is_long_plan):
    entry = safe_float(entry_price, 0.0)
    tp = safe_float(tp_price, 0.0)
    if entry <= 0 or tp <= 0:
        return None
    ratio = (tp - entry) / entry if is_long_plan else (entry - tp) / entry
    if ratio <= 0:
        return None
    return ratio


def cfs02_calc_tp_price(entry_price, tp_ratio, is_long_plan):
    entry = safe_float(entry_price, 0.0)
    ratio = safe_float(tp_ratio, 0.0)
    if entry <= 0 or ratio <= 0:
        return None
    return entry * (1 + ratio) if is_long_plan else entry * (1 - ratio)


def cfs02_calc_sl_price(entry_price, sl_ratio, is_long_plan):
    entry = safe_float(entry_price, 0.0)
    ratio = safe_float(sl_ratio, 0.0)
    if entry <= 0 or ratio <= 0:
        return None
    sl_price = entry * (1 - ratio) if is_long_plan else entry * (1 + ratio)
    if sl_price <= 0:
        return None
    return sl_price


def cfs02_resolve_slot_targets(entry_price, slot_cfg, is_long_plan, baseline_mode='SL_PLUS_RR'):
    cfg = slot_cfg if isinstance(slot_cfg, dict) else {}
    mode = cfs02_normalize_baseline_mode(baseline_mode)
    rr_ratio = cfs02_optional_positive_float(cfg.get('rr_ratio'))
    be_risk_ratio = cfs02_optional_positive_float(cfg.get('be_risk_ratio'))

    sl_price = None
    sl_ratio = None
    tp_price = None
    tp_ratio = None

    if mode == 'TP_PLUS_RR':
        tp_price = cfs02_optional_positive_float(cfg.get('tp_price'))
        if tp_price is not None:
            tp_ratio = cfs02_calc_tp_ratio(entry_price, tp_price, is_long_plan)
    elif mode == 'TP_RATIO_PLUS_RR':
        tp_ratio = cfs02_optional_positive_float(cfg.get('tp_ratio'))
        if tp_ratio is not None:
            tp_price = cfs02_calc_tp_price(entry_price, tp_ratio, is_long_plan)
    elif mode == 'SL_RATIO_PLUS_RR':
        sl_ratio = cfs02_optional_positive_float(cfg.get('sl_ratio'))
        if sl_ratio is not None:
            sl_price = cfs02_calc_sl_price(entry_price, sl_ratio, is_long_plan)
    else:
        sl_price = cfs02_optional_positive_float(cfg.get('sl_price'))
        if sl_price is not None:
            sl_ratio = cfs02_calc_sl_ratio(entry_price, sl_price, is_long_plan)

    if mode in {'TP_PLUS_RR', 'TP_RATIO_PLUS_RR'}:
        if tp_ratio is not None and rr_ratio is not None:
            sl_ratio_candidate = tp_ratio / rr_ratio if rr_ratio > 0 else None
            if sl_ratio_candidate is not None and sl_ratio_candidate > 0:
                sl_ratio = sl_ratio_candidate
                sl_price = cfs02_calc_sl_price(entry_price, sl_ratio, is_long_plan)
    else:
        if sl_ratio is not None and rr_ratio is not None:
            tp_ratio = sl_ratio * rr_ratio
            tp_price = cfs02_calc_tp_price(entry_price, tp_ratio, is_long_plan)

    be_ratio = (sl_ratio * be_risk_ratio) if sl_ratio is not None and be_risk_ratio is not None else None
    return {
        'baseline_mode': mode,
        'sl_price': sl_price,
        'sl_ratio': sl_ratio,
        'rr_ratio': rr_ratio,
        'tp_ratio': tp_ratio,
        'tp_price': tp_price,
        'be_risk_ratio': be_risk_ratio,
        'be_ratio': be_ratio,
    }


def cfs02_calc_tp_signature(tp_strategy, tp_price):
    return f"{str(tp_strategy or '').lower()}|{safe_float(tp_price, 0.0):.12f}"


def cfs02_calc_sl_signature(sl_price):
    return f"cond|{safe_float(sl_price, 0.0):.12f}"


def cfs02_calc_be_signature(be_ratio):
    return f"be|{safe_float(be_ratio, 0.0):.12f}"

def cfs02_resolve_slot_tp_price(parent_task, slot_index, entry_price, is_long_plan):
    if not isinstance(parent_task, dict):
        return 0.0
    normalized_slot_index = safe_int(slot_index, None)
    if normalized_slot_index is None or normalized_slot_index == 99999:
        return 0.0

    slots = parent_task.get('plan_state', {}).get('slots', [])
    if not isinstance(slots, list):
        return 0.0

    slot_cfg = None
    for item in slots:
        if not isinstance(item, dict):
            continue
        if safe_int(item.get('index'), None) == normalized_slot_index:
            slot_cfg = item
            break
    if not isinstance(slot_cfg, dict):
        return 0.0

    baseline_mode = cfs02_get_plan_baseline_mode(parent_task.get('params', {}))
    targets = cfs02_resolve_slot_targets(
        entry_price=entry_price,
        slot_cfg=slot_cfg,
        is_long_plan=is_long_plan,
        baseline_mode=baseline_mode,
    )
    tp_price = targets.get('tp_price')
    if tp_price is None:
        return 0.0
    return safe_float(tp_price, 0.0)


def cfs02_resolve_tp_order_price(tp_price, plan_params, is_long_plan, tp_strategy='limit_in_exchange'):
    normalized_tp_price = safe_float(tp_price, 0.0)
    if normalized_tp_price <= 0:
        return 0.0
    if str(tp_strategy or '').lower() == 'cond':
        return apply_tp_cond_premium(normalized_tp_price, plan_params, is_long_plan)
    return normalized_tp_price


def cfs02_optional_float_equal(a, b, eps=1e-10):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    try:
        return abs(float(a) - float(b)) <= eps
    except Exception:
        return str(a) == str(b)


def cfs02_fmt_optional(value):
    if value is None:
        return '--'
    try:
        return f"{float(value):.12g}"
    except Exception:
        return str(value)


def cfs02_ensure_slot_config(parent_task, slot_index):
    if not isinstance(parent_task, dict):
        return
    idx = safe_int(slot_index, None)
    if idx is None or idx < 0 or idx == 99999:
        return

    plan_state = parent_task.get('plan_state')
    if not isinstance(plan_state, dict):
        parent_task['plan_state'] = {}
        plan_state = parent_task['plan_state']
    slots = plan_state.get('slots')
    if not isinstance(slots, list):
        plan_state['slots'] = []
        slots = plan_state['slots']

    for slot in slots:
        if not isinstance(slot, dict):
            continue
        if safe_int(slot.get('index'), None) == idx:
            return

    slots.append(
        {
            "index": idx,
            "price": None,
            "quota": None,
            "status": "WAITING_CONFIG",
            "tasks": [],
        }
    )
    slots.sort(key=lambda x: safe_int(x.get('index'), 10**9))


CFS02_SLOT_TARGET_KEYS = ('sl_price', 'tp_price', 'sl_ratio', 'tp_ratio')
CFS02_SLOT_EXTRA_NUMERIC_KEYS = ('rr_ratio', 'be_risk_ratio', 'be_ratio')


def cfs02_get_slot_primary_param_key(baseline_mode_raw):
    mode = cfs02_normalize_baseline_mode(baseline_mode_raw)
    if mode == 'TP_PLUS_RR':
        return 'tp_price'
    if mode == 'TP_RATIO_PLUS_RR':
        return 'tp_ratio'
    if mode == 'SL_RATIO_PLUS_RR':
        return 'sl_ratio'
    return 'sl_price'


def cfs02_get_slot_config(parent_task, slot_index):
    cfs02_ensure_slot_config(parent_task, slot_index)
    plan_state = ensure_plan_state(parent_task)
    slots = plan_state.get('slots', [])
    if not isinstance(slots, list):
        return None
    normalized_index = safe_int(slot_index, None)
    for slot_cfg in slots:
        if not isinstance(slot_cfg, dict):
            continue
        if safe_int(slot_cfg.get('index'), None) == normalized_index:
            return slot_cfg
    return None


def cfs02_apply_slot_config_source(slot_cfg, source, *, baseline_mode, force_param_locked=False):
    if not isinstance(slot_cfg, dict) or not isinstance(source, dict):
        return
    primary_key = cfs02_get_slot_primary_param_key(baseline_mode)
    primary_value = source.get(primary_key)

    if force_param_locked:
        for field_key in CFS02_SLOT_TARGET_KEYS:
            slot_cfg[field_key] = None
        slot_cfg[primary_key] = cfs02_optional_positive_float(primary_value)
        slot_cfg['param_locked'] = True
    else:
        for field_key in CFS02_SLOT_TARGET_KEYS:
            if field_key in source:
                slot_cfg[field_key] = cfs02_optional_positive_float(source.get(field_key))
        if 'param_locked' in source:
            slot_cfg['param_locked'] = as_bool(source.get('param_locked'))

    for field_key in CFS02_SLOT_EXTRA_NUMERIC_KEYS:
        if field_key in source:
            slot_cfg[field_key] = cfs02_optional_positive_float(source.get(field_key))
    if 'auto_close_orders_paused' in source:
        slot_cfg['auto_close_orders_paused'] = as_bool(source.get('auto_close_orders_paused'))
    if 'isLocked' in source:
        slot_cfg['isLocked'] = as_bool(source.get('isLocked'))
    if 'title' in source:
        slot_cfg['title'] = source.get('title') or ''


def cfs02_apply_draft_slot_config(parent_task, raw_slots=None, *, force_param_locked=False):
    if not isinstance(parent_task, dict):
        return
    baseline_mode = cfs02_get_plan_baseline_mode(parent_task.get('params', {}))
    source_slots = raw_slots if isinstance(raw_slots, list) else []
    for raw_slot in source_slots:
        if not isinstance(raw_slot, dict):
            continue
        slot_index = safe_int(raw_slot.get('index'), None)
        if slot_index is None or slot_index < 0:
            continue
        slot_cfg = cfs02_get_slot_config(parent_task, slot_index)
        cfs02_apply_slot_config_source(
            slot_cfg,
            raw_slot,
            baseline_mode=baseline_mode,
            force_param_locked=False,
        )

    plan_state = ensure_plan_state(parent_task)
    slots = plan_state.get('slots', [])
    if not isinstance(slots, list):
        return
    for slot_cfg in slots:
        if not isinstance(slot_cfg, dict):
            continue
        cfs02_apply_slot_config_source(
            slot_cfg,
            slot_cfg,
            baseline_mode=baseline_mode,
            force_param_locked=force_param_locked,
        )


def after_create_draft_plan(parent_task, raw_slots=None):
    cfs02_apply_draft_slot_config(parent_task, raw_slots)


def before_start_draft_plan(parent_task):
    cfs02_apply_draft_slot_config(parent_task, force_param_locked=True)


def cfs02_begin_plan_mass_close(parent_task, slots_data, slot_indices, mode_upper):
    plan_state = ensure_plan_state(parent_task)
    for raw_slot_index in sorted(slot_indices):
        cfs02_ensure_slot_config(parent_task, raw_slot_index)

    slots = plan_state.get('slots', [])
    if isinstance(slots, list):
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


def cfs02_begin_slot_mass_close(parent_task, slots_data, slot_index, mode_upper):
    plan_state = ensure_plan_state(parent_task)
    cfs02_ensure_slot_config(parent_task, slot_index)

    slot_cfg = None
    slots = plan_state.get('slots', [])
    if isinstance(slots, list):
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


def cfs02_dispatch_plan_mass_close_orders(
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
            "_tk": TRAY_KIND_CF02_EXIT,
            "_ti": cfs02_get_next_exit_tray_index(slot_index, child_tasks, plan_direction),
        }
        apply_plan_hyperliquid_dex(close_params, current_params)

        if mode_upper == 'MARKET':
            close_params['executionMode'] = 'MARKET'
        else:
            apply_forced_mass_close_chase_params(close_params)

        if launcher:
            asyncio.create_task(launcher("chase", close_params, task_id))
            dispatched_count += 1
            dlog(f"CFSWING02-{task_id}", log_message(
                'plans_plan_both_cfswing02.cfs02_dispatch_plan_mass_close_orders_01',
                f"{slot_index}",
                f"{qty}",
            ))

    return dispatched_count


def cfs02_dispatch_slot_mass_close_order(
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
        dlog(f"CFSWING02-{task_id}", log_message('plans_plan_both_cfswing02.cfs02_dispatch_slot_mass_close_order_02', f"{slot_index}"))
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
        "_tk": TRAY_KIND_CF02_EXIT,
        "_ti": cfs02_get_next_exit_tray_index(slot_index, child_tasks, plan_direction),
    }
    apply_plan_hyperliquid_dex(close_params, current_params)

    if mode_upper == 'MARKET':
        close_params['executionMode'] = 'MARKET'
    else:
        apply_forced_mass_close_chase_params(close_params)

    if launcher:
        asyncio.create_task(launcher("chase", close_params, task_id))
        dlog(f"CFSWING02-{task_id}", log_message(
            'plans_plan_both_cfswing02.cfs02_dispatch_slot_mass_close_order_01',
            f"{slot_index}",
            f"{target_qty}",
        ))
        return 1

    return 0


def cfs02_resolve_child_tray_kind(child, task_params, plan_direction):
    params = task_params or {}
    tray_kind = str(params.get('_tk', child.get('_tk', '')) or '')
    if tray_kind:
        return tray_kind
    explicit_slot = str(params.get('_cf_special_slot') or '').lower()
    if explicit_slot in {'sl', 'stop_loss'}:
        return TRAY_KIND_CF02_SL
    if explicit_slot in {'tp', 'take_profit'}:
        return TRAY_KIND_CF02_TP
    if explicit_slot in {'be', 'break_even'}:
        return TRAY_KIND_CF02_BE

    strategy_name = str(child.get('strategy_name') or params.get('strategy_name') or '').lower()
    is_auto = as_bool(params.get('_is_automated'))
    action = str(params.get('action', '')).upper()

    if strategy_name == 'break_even' and is_auto:
        return TRAY_KIND_CF02_BE
    if strategy_name == 'cond' and is_auto and str(params.get('triggerPriceRef') or '').upper() == 'MARK':
        return TRAY_KIND_CF02_SL
    if is_auto and action == 'CLOSE' and strategy_name in {'limit_in_exchange', 'cond'}:
        return TRAY_KIND_CF02_TP
    if is_entry_order_like(params, plan_direction):
        return TRAY_KIND_CF02_ENTRY
    return TRAY_KIND_CF02_EXIT


def cfs02_get_next_exit_tray_index(slot_index, child_tasks, plan_direction):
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
        tray_kind = cfs02_resolve_child_tray_kind(child, params, plan_direction)
        if tray_kind != TRAY_KIND_CF02_EXIT:
            continue
        idx = safe_int(params.get('_ti'), None)
        if idx is None:
            continue
        if idx > max_idx:
            max_idx = idx
    return max_idx + 1


def cfs02_build_auto_tp_params(
    *,
    plan_params,
    is_long_plan,
    slot_index,
    amount,
    entry_price,
    tp_price,
    is_auto_dynamic,
    tp_strategy='limit_in_exchange',
):
    trigger_condition = '>=' if is_long_plan else '<='
    normalized_tp_price = cfs02_resolve_tp_order_price(
        tp_price,
        plan_params,
        is_long_plan,
        tp_strategy,
    )
    base_params = {
        "exchange": plan_params.get('exchange'),
        "account": plan_params.get('account'),
        "symbol": str(plan_params.get('symbol', '')).split('/')[0],
        "quote_currency": str(plan_params.get('symbol', '')).split('/')[1] if '/' in str(plan_params.get('symbol', '')) else str(plan_params.get('quote_currency') or plan_params.get('quoteCurrency') or '').strip().upper(),
        "amount": amount,
        "orderMode": "BY_BASE",
        "_is_automated": True,
        "_si": slot_index,
        "_ti": 2,
        "_tk": TRAY_KIND_CF02_TP,
        "_cf_special_slot": "tp",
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
                "triggerPrice": normalized_tp_price,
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
                "limitPrice": normalized_tp_price if normalized_tp_price > 0 else 0,
                "limitExecutionMode": "LIMIT",
                "timeInForce": "GTC",
                "triggerPrice": 0,
                "triggerCondition": trigger_condition,
            }
        )

    apply_plan_hyperliquid_dex(base_params, plan_params)
    return base_params


def cfs02_build_auto_sl_params(
    *,
    plan_params,
    is_long_plan,
    slot_index,
    amount,
    entry_price,
    sl_price,
    is_auto_dynamic,
):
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
        "_tk": TRAY_KIND_CF02_SL,
        "_cf_special_slot": "sl",
        "entryPrice": entry_price,
        "strategy_name": "cond",
        "action": "CLOSE",
        "side": 'SELL' if is_long_plan else 'BUY',
        "triggerPriceRef": "MARK",
        "triggerPrice": safe_float(sl_price, 0.0),
        "triggerCondition": '<=' if is_long_plan else '>=',
        "orderType": "MARKET",
        "orderPrice": 0,
        "timeInForce": "GTC",
    }
    if is_auto_dynamic:
        base_params['_is_auto_dynamic'] = True
    apply_plan_hyperliquid_dex(base_params, plan_params)
    return base_params


def cfs02_build_auto_be_params(
    *,
    plan_params,
    is_long_plan,
    slot_index,
    amount,
    entry_price,
    be_ratio,
    is_auto_dynamic,
):
    base_params = {
        "exchange": plan_params.get('exchange'),
        "account": plan_params.get('account'),
        "symbol": str(plan_params.get('symbol', '')).split('/')[0],
        "quote_currency": str(plan_params.get('symbol', '')).split('/')[1] if '/' in str(plan_params.get('symbol', '')) else str(plan_params.get('quote_currency') or plan_params.get('quoteCurrency') or '').strip().upper(),
        "amount": amount,
        "orderMode": "BY_BASE",
        "entryPrice": entry_price,
        "_is_automated": True,
        "_si": slot_index,
        "_ti": 3,
        "_tk": TRAY_KIND_CF02_BE,
        "_cf_special_slot": "be",
        "strategy_name": "break_even",
        "executionType": "MARKET_MONITOR",
        "triggerType": "ROI",
        "amountType": "COIN",
        "closeSide": 'LONG' if is_long_plan else 'SHORT',
        "triggerRoi": safe_float(be_ratio, 0.0) * 100.0,
        "premiumRate": plan_params.get('bePremiumRate'),
        "premiumType": plan_params.get('bePremiumType'),
    }
    if is_auto_dynamic:
        base_params['_is_auto_dynamic'] = True
    apply_plan_hyperliquid_dex(base_params, plan_params)
    return base_params

async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    if tasks_db[task_id].get('status') in CHILD_TERMINAL_STATUSES:
        return
    if cancel_event.is_set():
        await finish_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}), 'CANCELLED')
        return
    dlog(f"CFSWING02-{task_id}", log_message('plans_plan_both_cfswing02.run_23'))
    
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
        tasks_db[task_id]['error'] = 'Invalid CFSWING02 symbol: please set trading pair like BTC/USDT'
        tasks_db[task_id]['progress'] = 'Invalid symbol'
        dlog(f"CFSWING02-{task_id}", log_message('plans_plan_both_cfswing02.run_22', f"{raw_symbol}"))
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
    plan_feed_owner = f"plan_both_CFswing02.py::run | task_id={task_id}"
    plan_account_name = str(_init_params.get('account') or '').strip()

    # Subscribe explicitly so the plan receives prices even with no running child tasks.
    pnl_price = CfSwingPnlPrice(
        task_id, tasks_db[task_id], exchange_id, symbol_full,
        plan_feed_owner, plan_account_name,
    )

    direction = _init_params.get('direction', 'OPEN_SHORT')
    is_long_plan = (direction == 'OPEN_LONG')
    
    # Resolve the launcher.
    launcher = kwargs.get('launcher')

    async def cfs02_try_dispatch_auto(slot_index, strategy_params, reason_tag, *, replenish_strategy=None):
        if not launcher:
            return None
        try:
            result = await dispatch_child_task(
                task_id,
                tasks_db,
                slot_index,
                strategy_params,
                launcher,
                replenish_strategy=replenish_strategy,
            )
            if isinstance(result, dict) and result.get('status') == 'success' and result.get('child_id'):
                return result['child_id']
            dlog(
                f"CFSWING02-{task_id}",
                log_message('plans_plan_both_cfswing02.cfs02_try_dispatch_auto_02', f"{slot_index}", f"{reason_tag}", f"{result}"),
            )
            return None
        except Exception as dispatch_e:
            dlog(
                f"CFSWING02-{task_id}",
                log_message('plans_plan_both_cfswing02.cfs02_try_dispatch_auto_01', f"{slot_index}", f"{reason_tag}", f"{dispatch_e}"),
            )
            return None
    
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
                baseline_mode = cfs02_get_plan_baseline_mode(current_params)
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
                        plan_mass_close_context = cfs02_begin_plan_mass_close(
                            tasks_db[task_id],
                            slots_data,
                            all_involved_slots,
                            mode_upper,
                        )
                        tasks_db[task_id]['status'] = 'SETTLING'
                        tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cfswing01_run_004', {'p0': str(mode_upper)})
                        if tasks_db[task_id].get('error'):
                            tasks_db[task_id]['error'] = None
                        dlog(f"CFSWING02-{task_id}", log_message('plans_plan_both_cfswing02.run_21', f"{mode_upper}"))
                    else:
                        dlog(
                            f"CFSWING02-{task_id}",
                            log_message('plans_plan_both_cfswing02.run_20', f"{mode_upper}"),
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
                                f"CFSWING02-{task_id}",
                                log_message('plans_plan_both_cfswing02.run_19', f"{slot_mass_close_index}", f"{mode_upper}"),
                            )
                            continue
                        cfs02_begin_slot_mass_close(
                            tasks_db[task_id],
                            slots_data,
                            slot_mass_close_index,
                            mode_upper,
                        )
                        dlog(
                            f"CFSWING02-{task_id}",
                            log_message('plans_plan_both_cfswing02.run_18', f"{slot_mass_close_index}", f"{mode_upper}"),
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
                            "pending_cancel_dynamic_orders": {}, # Track automatic orders awaiting cancellation acknowledgement.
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
                            f"CFSWING02-{task_id}",
                            (
                                log_message('plans_plan_both_cfswing02.run_17', f"{s_idx}")
                                if auto_close_orders_paused
                                else log_message('plans_plan_both_cfswing02.run_16', f"{s_idx}")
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
                    if not isinstance(slot_state.get('pending_cancel_dynamic_orders'), dict):
                        slot_state['pending_cancel_dynamic_orders'] = {}
                    if not isinstance(
                        slot_state.get(CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY),
                        list,
                    ):
                        slot_state[CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY] = []
                    tasks = slots_map.get(s_idx, [])
                    
                    # A. Calculate state.
                    
                    # Identify key task IDs.
                    current_dynamic_ids = {
                        "sl": None,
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
                        c_tk = cfs02_resolve_child_tray_kind(child, c_params, plan_direction)
                        occupied_tray_kinds.add(c_tk)

                        c_ref = str(c_params.get('triggerPriceRef') or '').upper()
                        c_explicit = str(c_params.get('_cf_special_slot') or '').lower()

                        # Any nonterminal task outside Entry/SL/TP/BE switches TP to COND mode.
                        if c_status != 'WAITING_DISPATCH' and is_non_terminal_status(c_status) and c_tk not in {
                            TRAY_KIND_CF02_ENTRY,
                            TRAY_KIND_CF02_SL,
                            TRAY_KIND_CF02_TP,
                            TRAY_KIND_CF02_BE,
                        }:
                            has_external_non_terminal_task = True
                        
                        # Track active SL/TP/BE task IDs.
                        if is_auto and (
                            c_status in AUTO_ACTIVE_STATUSES
                            or (c_status in {'PARTIAL', 'CANCELLED'} and not child.get('end_time'))
                        ):
                            is_sl_task = (
                                c_tk == TRAY_KIND_CF02_SL
                                or c_explicit in {'sl', 'stop_loss'}
                                or (c_strat == 'cond' and c_ref == 'MARK')
                            )
                            is_tp_task = (
                                not is_sl_task
                                and (
                                    c_tk == TRAY_KIND_CF02_TP
                                    or (c_action == 'CLOSE' and c_strat in ['limit_in_exchange', 'cond'])
                                )
                            )
                            if is_sl_task:
                                current_dynamic_ids['sl'] = c_id
                            elif is_tp_task:
                                current_dynamic_ids['tp'] = c_id
                                if c_strat == 'limit_in_exchange':
                                    current_dynamic_ids['limit_in_exchange'] = c_id
                                elif c_strat == 'cond':
                                    current_dynamic_ids['cond'] = c_id
                            elif c_tk == TRAY_KIND_CF02_BE or c_strat == 'break_even':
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
                    pending_cancel_map = slot_state.get('pending_cancel_dynamic_orders', {}) or {}
                    for strat_key, pending_id_raw in list(pending_cancel_map.items()):
                        pending_id = str(pending_id_raw or '').strip()
                        if not pending_id:
                            pending_cancel_map.pop(strat_key, None)
                            continue
                        current_active_id = str(current_dynamic_ids.get(strat_key) or '').strip()
                        if current_active_id != pending_id:
                            pending_cancel_map.pop(strat_key, None)
                            continue
                        pending_task = tasks_db.get(pending_id)
                        pending_status = str(pending_task.get('status', '')).upper() if pending_task else ''
                        if pending_status and pending_status not in AUTO_ACTIVE_STATUSES:
                            pending_cancel_map.pop(strat_key, None)
                    slot_state['pending_cancel_dynamic_orders'] = pending_cancel_map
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
                                    f"CFSWING02-{task_id}",
                                    log_message('plans_plan_both_cfswing02.run_14', f"{s_idx}", f"{deleted_cancelled_records}"),
                                )
                        except Exception as cleanup_e:
                            cleanup_error = str(cleanup_e)
                            if slot_state.get('cancelled_record_cleanup_error') != cleanup_error:
                                slot_state['cancelled_record_cleanup_error'] = cleanup_error
                                dlog(
                                    f"CFSWING02-{task_id}",
                                    log_message('plans_plan_both_cfswing02.run_13', f"{s_idx}", f"{cleanup_error}"),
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
                        slot_cfg = slot_config_map.get(s_idx, {})
                        avg_entry_price = safe_float(slot_state.get('avg_price') or entry_avg_price, 0.0)
                        slot_targets = cfs02_resolve_slot_targets(
                            entry_price=avg_entry_price,
                            slot_cfg=slot_cfg,
                            is_long_plan=is_long_plan,
                            baseline_mode=baseline_mode,
                        )
                        current_baseline_mode = slot_targets.get('baseline_mode', baseline_mode)
                        sl_price = slot_targets.get('sl_price')
                        sl_ratio = slot_targets.get('sl_ratio')
                        rr_ratio = slot_targets.get('rr_ratio')
                        tp_ratio = slot_targets.get('tp_ratio')
                        desired_tp_price = slot_targets.get('tp_price')
                        desired_tp_order_price = (
                            cfs02_resolve_tp_order_price(
                                desired_tp_price,
                                current_params,
                                is_long_plan,
                                desired_tp_strategy,
                            )
                            if desired_tp_price is not None
                            else None
                        )
                        be_risk_ratio = slot_targets.get('be_risk_ratio')
                        be_ratio = slot_targets.get('be_ratio')
                        is_tp_based_baseline = current_baseline_mode in {'TP_PLUS_RR', 'TP_RATIO_PLUS_RR'}
                        desired_enable_sl = bool(
                            not auto_close_orders_paused
                            and net_qty > 0
                            and sl_price is not None
                            and sl_ratio is not None
                        )
                        if is_tp_based_baseline:
                            desired_enable_tp = bool(
                                not auto_close_orders_paused
                                and net_qty > 0
                                and desired_tp_price is not None
                                and tp_ratio is not None
                            )
                        else:
                            desired_enable_tp = bool(
                                not auto_close_orders_paused
                                and net_qty > 0
                                and sl_price is not None
                                and sl_ratio is not None
                                and rr_ratio is not None
                                and desired_tp_price is not None
                            )
                        desired_enable_be = bool(
                            not auto_close_orders_paused
                            and net_qty > 0
                            and sl_price is not None
                            and sl_ratio is not None
                            and be_risk_ratio is not None
                            and be_ratio is not None
                        )
                        desired_tp_signature = cfs02_calc_tp_signature(
                            desired_tp_strategy,
                            desired_tp_order_price if desired_tp_order_price is not None else 0.0,
                        )
                        desired_sl_signature = cfs02_calc_sl_signature(sl_price if sl_price is not None else 0.0)
                        desired_be_signature = cfs02_calc_be_signature(be_ratio if be_ratio is not None else 0.0)

                        prev_sl_price = cfs02_optional_positive_float(slot_state.get('sl_price'))
                        prev_tp_price = cfs02_optional_positive_float(slot_state.get('tp_price'))
                        prev_sl_ratio = cfs02_optional_positive_float(slot_state.get('sl_ratio'))
                        prev_tp_ratio = cfs02_optional_positive_float(slot_state.get('tp_ratio'))
                        prev_rr_ratio = cfs02_optional_positive_float(slot_state.get('rr_ratio'))
                        prev_be_risk_ratio = cfs02_optional_positive_float(slot_state.get('be_risk_ratio'))
                        if current_baseline_mode == 'TP_PLUS_RR':
                            primary_param_key = 'tp_price'
                            prev_primary_param = prev_tp_price
                            next_primary_param = desired_tp_price
                        elif current_baseline_mode == 'SL_RATIO_PLUS_RR':
                            primary_param_key = 'sl_ratio'
                            prev_primary_param = prev_sl_ratio
                            next_primary_param = sl_ratio
                        elif current_baseline_mode == 'TP_RATIO_PLUS_RR':
                            primary_param_key = 'tp_ratio'
                            prev_primary_param = prev_tp_ratio
                            next_primary_param = tp_ratio
                        else:
                            primary_param_key = 'sl_price'
                            prev_primary_param = prev_sl_price
                            next_primary_param = sl_price
                        primary_param_changed = not cfs02_optional_float_equal(prev_primary_param, next_primary_param)
                        rr_ratio_changed = not cfs02_optional_float_equal(prev_rr_ratio, rr_ratio)
                        be_risk_ratio_changed = not cfs02_optional_float_equal(prev_be_risk_ratio, be_risk_ratio)
                        if primary_param_changed or rr_ratio_changed or be_risk_ratio_changed:
                            changed_param_parts = []
                            if primary_param_changed:
                                changed_param_parts.append(
                                    f"{primary_param_key} {cfs02_fmt_optional(prev_primary_param)} -> {cfs02_fmt_optional(next_primary_param)}"
                                )
                            if rr_ratio_changed:
                                changed_param_parts.append(
                                    f"rr_ratio {cfs02_fmt_optional(prev_rr_ratio)} -> {cfs02_fmt_optional(rr_ratio)}"
                                )
                            if be_risk_ratio_changed:
                                changed_param_parts.append(
                                    f"be_risk_ratio {cfs02_fmt_optional(prev_be_risk_ratio)} -> {cfs02_fmt_optional(be_risk_ratio)}"
                                )

                            affected_strategies = set()
                            if primary_param_changed:
                                affected_strategies.update({'sl', 'tp', 'break_even'})
                            if rr_ratio_changed:
                                if is_tp_based_baseline:
                                    affected_strategies.update({'sl', 'break_even'})
                                else:
                                    affected_strategies.add('tp')
                            if be_risk_ratio_changed:
                                affected_strategies.add('break_even')

                            strategy_action_parts = []
                            active_dynamic_orders = slot_state.get('active_dynamic_orders', {}) or {}
                            strategy_matrix = [
                                ('sl', 'SL', desired_enable_sl),
                                ('tp', 'TP', desired_enable_tp),
                                ('break_even', 'BE', desired_enable_be),
                            ]
                            for strat_key, strat_label, desired_enable in strategy_matrix:
                                if strat_key not in affected_strategies:
                                    continue
                                active_id = active_dynamic_orders.get(strat_key)
                                active_task = tasks_db.get(active_id) if active_id else None
                                active_status = str(active_task.get('status', '')).upper() if active_task else ''
                                has_active_auto = bool(active_id and active_status in AUTO_ACTIVE_STATUSES)
                                if desired_enable:
                                    action_text = fi18n('ui.backend.text.plan_both_cfswing02_run_005') if has_active_auto else fi18n('ui.backend.text.plan_both_cfswing02_run_006')
                                else:
                                    action_text = fi18n('ui.backend.text.plan_both_cfswing02_run_007') if has_active_auto else fi18n('ui.backend.text.plan_both_cfswing02_run_008')
                                strategy_action_parts.append(f"{strat_label}:{action_text}")

                            dlog(
                                f"CFSWING02-{task_id}",
                                log_message('plans_plan_both_cfswing02.run_12', f"{s_idx}", f"{'; '.join(strategy_action_parts)}"),
                            )

                        slot_state['sl_price'] = sl_price
                        slot_state['sl_ratio'] = sl_ratio
                        slot_state['rr_ratio'] = rr_ratio
                        slot_state['tp_ratio'] = tp_ratio
                        slot_state['tp_price'] = desired_tp_price
                        slot_state['be_risk_ratio'] = be_risk_ratio
                        slot_state['be_ratio'] = be_ratio
                        slot_state['baseline_mode'] = current_baseline_mode
                        # An expected-mode change enters pending confirmation; subsequent replacements use that state.
                        if previous_expected_tp_mode != desired_tp_strategy:
                            slot_state['tp_switch_pending'] = True
                        if 'strategy_states' not in slot_state:
                            slot_state['strategy_states'] = {}
                        for strat_type in ['sl', 'tp', 'break_even']:
                            if strat_type not in slot_state['strategy_states']:
                                slot_state['strategy_states'][strat_type] = {
                                    'last_spawn_qty': 0.0,
                                    'last_signature': '',
                                }
                            elif 'last_signature' not in slot_state['strategy_states'][strat_type]:
                                slot_state['strategy_states'][strat_type]['last_signature'] = ''

                        # Clear the last dispatch signature when parameters or positions disable a strategy.
                        # This allows replacement when the same parameter values are enabled again.
                        strategy_enable_matrix = {
                            'sl': desired_enable_sl,
                            'tp': desired_enable_tp,
                            'break_even': desired_enable_be,
                        }
                        for strat_type, is_enabled in strategy_enable_matrix.items():
                            if is_enabled:
                                continue
                            st_state = slot_state['strategy_states'][strat_type]
                            prev_sig = str(st_state.get('last_signature', ''))
                            prev_qty = safe_float(st_state.get('last_spawn_qty', 0.0), 0.0)
                            if prev_sig or abs(prev_qty) > 1e-10:
                                dlog(
                                    f"CFSWING02-{task_id}",
                                    log_message(
                                        'plans_plan_both_cfswing02.run_11',
                                        f"{s_idx}",
                                        f"{strat_type.upper()}",
                                        f"{prev_qty}",
                                        f"{prev_sig or '--'}",
                                    ),
                                )
                            st_state['last_signature'] = ''
                            st_state['last_spawn_qty'] = 0.0
                            if strat_type == 'tp':
                                slot_state['tp_switch_pending'] = False

                        # 1. Initial child creation after entry completion
                        if not slot_state['auto_derived'] and net_qty > 0:
                            dlog(f"CFSWING02-{task_id}", log_message('plans_plan_both_cfswing02.run_10', f"{s_idx}", f"{net_qty}"))
                            if launcher and desired_enable_sl:
                                sl_p = cfs02_build_auto_sl_params(
                                    plan_params=current_params,
                                    is_long_plan=is_long_plan,
                                    slot_index=s_idx,
                                    amount=net_qty,
                                    entry_price=avg_entry_price,
                                    sl_price=sl_price,
                                    is_auto_dynamic=False,
                                )
                                sl_ok = await cfs02_try_dispatch_auto(s_idx, sl_p, 'initial_sl')
                                if sl_ok:
                                    dispatched_this_cycle.add('sl')
                                    slot_state['strategy_states']['sl']['last_spawn_qty'] = float(net_qty)
                                    slot_state['strategy_states']['sl']['last_signature'] = desired_sl_signature

                            if launcher and desired_enable_tp:
                                tp_p = cfs02_build_auto_tp_params(
                                    plan_params=current_params,
                                    is_long_plan=is_long_plan,
                                    slot_index=s_idx,
                                    amount=net_qty,
                                    entry_price=avg_entry_price,
                                    tp_price=desired_tp_price,
                                    is_auto_dynamic=False,
                                    tp_strategy=desired_tp_strategy,
                                )
                                tp_ok = await cfs02_try_dispatch_auto(s_idx, tp_p, 'initial_tp')
                                if tp_ok:
                                    dispatched_this_cycle.add('tp')
                                    slot_state['strategy_states']['tp']['last_spawn_qty'] = float(net_qty)
                                    slot_state['strategy_states']['tp']['last_signature'] = desired_tp_signature

                            if launcher and desired_enable_be:
                                be_p = cfs02_build_auto_be_params(
                                    plan_params=current_params,
                                    is_long_plan=is_long_plan,
                                    slot_index=s_idx,
                                    amount=net_qty,
                                    entry_price=avg_entry_price,
                                    be_ratio=be_ratio,
                                    is_auto_dynamic=False,
                                )
                                be_ok = await cfs02_try_dispatch_auto(s_idx, be_p, 'initial_be')
                                if be_ok:
                                    dispatched_this_cycle.add('break_even')
                                    slot_state['strategy_states']['break_even']['last_spawn_qty'] = float(net_qty)
                                    slot_state['strategy_states']['break_even']['last_signature'] = desired_be_signature

                            slot_state['auto_derived'] = True
                            # Initial TP creation also waits for confirmation and retries startup failures.
                            slot_state['tp_switch_pending'] = True

                        tp_state = slot_state['strategy_states']['tp']
                        last_tp_signature = str(tp_state.get('last_signature', ''))
                        if (
                            slot_state.get('auto_derived')
                            and net_qty > 0
                            and last_tp_signature
                            and last_tp_signature != desired_tp_signature
                        ):
                            slot_state['tp_switch_pending'] = True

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
                            and desired_tp_order_price is not None
                            and abs(active_tp_price - desired_tp_order_price) <= 1e-8
                        ):
                            slot_state['tp_switch_pending'] = False
                            tp_state['last_signature'] = desired_tp_signature
                            if previous_tp_mode != desired_tp_strategy:
                                mode_label_map = {
                                    'limit_in_exchange': 'LIMIT',
                                    'cond': 'COND',
                                }
                                prev_label = mode_label_map.get(previous_tp_mode)
                                next_label = mode_label_map.get(desired_tp_strategy)
                                if prev_label and next_label:
                                    dlog(
                                        f"CFSWING02-{task_id}",
                                        log_message('plans_plan_both_cfswing02.run_09', f"{s_idx}", f"{prev_label}", f"{next_label}"),
                                    )
                            slot_state['tp_confirmed_mode'] = desired_tp_strategy
                        
                        # 2. Rebalance dynamically.
                        # Phase A: collect tasks requiring cancellation.
                        tasks_to_cancel = []
                        pending_cancel_map = slot_state.get('pending_cancel_dynamic_orders', {}) or {}
                        for strat_type in ['sl', 'tp', 'break_even']:
                            active_id = slot_state['active_dynamic_orders'].get(strat_type)
                            if active_id:
                                if str(pending_cancel_map.get(strat_type) or '').strip() == str(active_id).strip():
                                    continue
                                active_task = tasks_db.get(active_id)
                                if active_task:
                                    try:
                                        active_status = str(active_task.get('status', '')).upper()
                                        if active_status not in AUTO_ACTIVE_STATUSES:
                                            continue

                                        if strat_type == 'sl':
                                            if not desired_enable_sl:
                                                tasks_to_cancel.append((strat_type, active_id, 'disabled'))
                                                continue
                                            active_sl_price = safe_float(active_task.get('params', {}).get('triggerPrice'), 0.0)
                                            if cfs02_calc_sl_signature(active_sl_price) != desired_sl_signature:
                                                tasks_to_cancel.append((strat_type, active_id, 'price_update'))
                                                continue

                                        if strat_type == 'tp':
                                            if not desired_enable_tp:
                                                tasks_to_cancel.append((strat_type, active_id, 'disabled'))
                                                continue
                                            active_strategy = str(active_task.get('strategy_name', '')).lower()
                                            if active_strategy != desired_tp_strategy:
                                                tasks_to_cancel.append((strat_type, active_id, 'strategy_switch'))
                                                slot_state['tp_switch_pending'] = True
                                                continue
                                            active_tp_price = extract_tp_order_price(active_task)
                                            if desired_tp_order_price is None or abs(active_tp_price - desired_tp_order_price) > 1e-8:
                                                tasks_to_cancel.append((strat_type, active_id, 'price_update'))
                                                slot_state['tp_switch_pending'] = True
                                                continue

                                        if strat_type == 'break_even':
                                            if not desired_enable_be:
                                                tasks_to_cancel.append((strat_type, active_id, 'disabled'))
                                                continue
                                            active_trigger_roi = safe_float(active_task.get('params', {}).get('triggerRoi'), 0.0) / 100.0
                                            if cfs02_calc_be_signature(active_trigger_roi) != desired_be_signature:
                                                tasks_to_cancel.append((strat_type, active_id, 'trigger_update'))
                                                continue

                                        order_amt = remaining_auto_order_quantity(active_task)
                                        
                                        if abs(order_amt - net_qty) > 1e-6:
                                            tasks_to_cancel.append((strat_type, active_id, order_amt))
                                    except:
                                        pass
                        
                        # Phase B: send all cancellation signals together.
                        if tasks_to_cancel:
                            dlog(f"CFSWING02-{task_id}", log_message(
                                'plans_plan_both_cfswing02.run_08',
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
                                pending_cancel_map[strat_type] = cancel_id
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
                            slot_state['pending_cancel_dynamic_orders'] = pending_cancel_map
                            slot_state[CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY] = pause_cleanup_ids

                        # Phase C: determine replacement requirements.
                        # In COND mode, replace external tasks before TP so TP adapts last.
                        respawn_order = (
                            ['sl', 'break_even', 'tp']
                            if desired_tp_strategy == 'cond'
                            else ['sl', 'tp', 'break_even']
                        )
                        for strat_type in respawn_order:
                            # Do not replace automatic orders already created during this iteration.
                            if strat_type in dispatched_this_cycle:
                                continue
                            if strat_type == 'sl' and not desired_enable_sl:
                                continue
                            if strat_type == 'tp' and not desired_enable_tp:
                                continue
                            if strat_type == 'break_even' and not desired_enable_be:
                                continue
                            active_id = slot_state['active_dynamic_orders'].get(strat_type)
                                
                            should_respawn = False
                            manual_replenishment = None
                            
                            st_state = slot_state['strategy_states'][strat_type]
                            last_qty = float(st_state.get('last_spawn_qty', 0.0))
                            
                            if active_id:
                                active_task = tasks_db.get(active_id)
                                if active_task:
                                    try:
                                        if strat_type == 'sl':
                                            order_amt = float(active_task.get('params', {}).get('amount', 0))
                                            active_sl_price = safe_float(active_task.get('params', {}).get('triggerPrice'), 0.0)
                                            if (
                                                abs(order_amt - net_qty) <= 1e-6
                                                and cfs02_calc_sl_signature(active_sl_price) == desired_sl_signature
                                            ):
                                                st_state['last_spawn_qty'] = float(net_qty)
                                                st_state['last_signature'] = desired_sl_signature
                                        elif strat_type == 'tp':
                                            active_strategy = str(active_task.get('strategy_name', '')).lower()
                                            if active_strategy == desired_tp_strategy:
                                                order_amt = float(active_task.get('params', {}).get('amount', 0))
                                                active_tp_price = extract_tp_order_price(active_task)
                                                if (
                                                    abs(order_amt - net_qty) <= 1e-6
                                                    and desired_tp_order_price is not None
                                                    and abs(active_tp_price - desired_tp_order_price) <= 1e-8
                                                ):
                                                    st_state['last_spawn_qty'] = float(net_qty)
                                                    st_state['last_signature'] = desired_tp_signature
                                                    if slot_state.get('tp_switch_pending'):
                                                        slot_state['tp_switch_pending'] = False
                                                        slot_state['tp_confirmed_mode'] = desired_tp_strategy
                                        elif strat_type == 'break_even':
                                            order_amt = float(active_task.get('params', {}).get('amount', 0))
                                            if abs(order_amt - net_qty) <= 1e-6:
                                                st_state['last_spawn_qty'] = float(net_qty)
                                                active_trigger_roi = safe_float(active_task.get('params', {}).get('triggerRoi'), 0.0) / 100.0
                                                st_state['last_signature'] = cfs02_calc_be_signature(active_trigger_roi)
                                    except:
                                        pass
                            else:
                                if net_qty > 0 and slot_state['auto_derived']:
                                    manual_replenishment = take_replenishment(
                                        manual_replenishments, tasks_db[task_id], s_idx, strat_type,
                                        occupied_tray_kinds,
                                    )
                                    if strat_type == 'sl':
                                        last_signature = str(st_state.get('last_signature', ''))
                                        if abs(net_qty - last_qty) > 1e-6 or last_signature != desired_sl_signature:
                                            should_respawn = True
                                    if strat_type == 'tp':
                                        last_signature = str(st_state.get('last_signature', ''))
                                        if slot_state.get('tp_switch_pending'):
                                            should_respawn = True
                                        elif abs(net_qty - last_qty) > 1e-6:
                                            should_respawn = True
                                        elif last_signature != desired_tp_signature:
                                            slot_state['tp_switch_pending'] = True
                                            should_respawn = True
                                    elif strat_type == 'break_even':
                                        last_signature = str(st_state.get('last_signature', ''))
                                        if abs(net_qty - last_qty) > 1e-6 or last_signature != desired_be_signature:
                                            should_respawn = True
                                    elif abs(net_qty - last_qty) > 1e-6:
                                        should_respawn = True
                                        
                            if should_respawn or manual_replenishment is not None:
                                if manual_replenishment is None:
                                    dlog(f"CFSWING02-{task_id}", log_message(
                                        'plans_plan_both_cfswing02.run_07',
                                        f"{s_idx}",
                                        f"{strat_type}",
                                        f"{net_qty}",
                                    ))
                                new_params = {}
                                if strat_type == 'sl':
                                    new_params = cfs02_build_auto_sl_params(
                                        plan_params=current_params,
                                        is_long_plan=is_long_plan,
                                        slot_index=s_idx,
                                        amount=net_qty,
                                        entry_price=avg_entry_price,
                                        sl_price=sl_price,
                                        is_auto_dynamic=True,
                                    )
                                elif strat_type == 'tp':
                                    new_params = cfs02_build_auto_tp_params(
                                        plan_params=current_params,
                                        is_long_plan=is_long_plan,
                                        slot_index=s_idx,
                                        amount=net_qty,
                                        entry_price=avg_entry_price,
                                        tp_price=desired_tp_price,
                                        is_auto_dynamic=True,
                                        tp_strategy=desired_tp_strategy,
                                    )
                                    if should_respawn:
                                        slot_state['tp_switch_pending'] = True
                                elif strat_type == 'break_even':
                                    new_params = cfs02_build_auto_be_params(
                                        plan_params=current_params,
                                        is_long_plan=is_long_plan,
                                        slot_index=s_idx,
                                        amount=net_qty,
                                        entry_price=avg_entry_price,
                                        be_ratio=be_ratio,
                                        is_auto_dynamic=True,
                                    )
                                
                                new_params['amount'] = net_qty
                                child_id = await cfs02_try_dispatch_auto(
                                    s_idx, new_params, f"respawn_{strat_type}",
                                    replenish_strategy=strat_type if manual_replenishment is not None else None,
                                )
                                resolve_replenishment(manual_replenishment, child_id)
                                if child_id:
                                    st_state['last_spawn_qty'] = float(net_qty)
                                    if strat_type == 'sl':
                                        st_state['last_signature'] = desired_sl_signature
                                    if strat_type == 'tp':
                                        st_state['last_signature'] = desired_tp_signature
                                    if strat_type == 'break_even':
                                        st_state['last_signature'] = desired_be_signature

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
                                    f"CFSWING02-{task_id}",
                                    log_message(
                                        'plans_plan_both_cfswing02.run_06',
                                        f"{slot_index}",
                                        f"{len(slot_mass_close_context['cancel_target_ids'])}",
                                    ),
                                )

                            if are_child_ids_terminal(
                                slot_mass_close_context.get('cancel_target_ids', []),
                                tasks_db,
                            ):
                                dispatched_count = cfs02_dispatch_slot_mass_close_order(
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
                            dispatched_count = cfs02_dispatch_slot_mass_close_order(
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
                                    f"CFSWING02-{task_id}",
                                    log_message('plans_plan_both_cfswing02.run_05', f"{slot_index}"),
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
                                f"CFSWING02-{task_id}",
                                log_message('plans_plan_both_cfswing02.run_04', f"{len(plan_mass_close_context['cancel_target_ids'])}"),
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
                            dispatched_count = cfs02_dispatch_plan_mass_close_orders(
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
                        dispatched_count = cfs02_dispatch_plan_mass_close_orders(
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
                                f"CFSWING02-{task_id}",
                                log_message('plans_plan_both_cfswing02.run_03'),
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

                tasks_db[task_id]['realtime_stats'] = {
                    "pnlPriceType": pnl_price_type,
                    "realtimePrice": float(current_price),
                    "investedAmount": float(global_invested_cost),
                    "totalPlanAmount": float(total_plan_amount),
                    "investedQty": float(global_net_qty),
                    "realizedPnl": float(global_realized_pnl),
                    "unrealizedPnl": float(unrealized_pnl),
                    "progressStatus": prog_status,
                    "avgEntryPrice": float(global_avg_price),
                    "closeAvgPrice": float(global_close_avg_price),
                    "closeFilledQty": float(global_close_filled_qty),
                    "remainingQty": float(global_net_qty),
                    "orderMode": order_mode,  # Expose the display unit for frontend rendering.
                }
                
                if (active_children_count > 0 or global_net_qty > 0) and not plan_mass_close_active:
                    tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cfswing01_run_048', {'p0': format(float(global_net_qty), f'.4f'), 'p1': format(float(unrealized_pnl), f'.2f')})
            
            except Exception as inner_e:
                reject_remaining_replenishments(manual_replenishments)
                dlog(f"CFSWING02-{task_id}", f"⚠️ Plan Loop Error: {inner_e}")
                traceback.print_exc()
                await asyncio.sleep(2)

    except (Exception, ExchangeAuthFailure) as e:
        dlog(f"CFSWING02-{task_id}", f"🔥 Plan Fatal Crash: {e}")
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
            dlog(f"CFSWING02-{task_id}", log_message('plans_plan_both_cfswing02.run_02', f"{unsub_e}"))
        dlog(f"CFSWING02-{task_id}", log_message('plans_plan_both_cfswing02.run_01'))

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

    cfs02_ensure_slot_config(parent, normalized_slot_index)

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
            dlog(f"CFSWING02-{parent_task_id}", msg)
            return {"status": "error", "msg": msg}
    
    if child_params.get('strategy_name') == 'limit_in_exchange' and as_bool(child_params.get('_is_automated')):
        limit_price_raw = child_params.get('limitPrice', child_params.get('price', 0))
        try:
            limit_price = float(limit_price_raw)
        except Exception:
            limit_price = 0.0

        if limit_price <= 0:
            entry_p = float(child_params.get('entryPrice', 0))
            if entry_p > 0:
                tp_price = cfs02_resolve_slot_tp_price(parent, normalized_slot_index, entry_p, is_long)
                if tp_price > 0:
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
        is_sl_auto = (
            str(child_params.get('_cf_special_slot') or '').lower() in {'sl', 'stop_loss'}
            or str(child_params.get('_tk') or '') == TRAY_KIND_CF02_SL
            or str(child_params.get('triggerPriceRef') or '').upper() == 'MARK'
        )
        trigger_price = safe_float(child_params.get('triggerPrice'), 0.0)
        if trigger_price <= 0 and not is_sl_auto:
            entry_p = safe_float(child_params.get('entryPrice'), 0.0)
            if entry_p > 0:
                tp_price = cfs02_resolve_slot_tp_price(parent, normalized_slot_index, entry_p, is_long)
                trigger_price = cfs02_resolve_tp_order_price(
                    tp_price,
                    plan_params,
                    is_long,
                    'cond',
                )
        child_params['triggerPrice'] = trigger_price
        child_params['triggerPriceRef'] = str(child_params.get('triggerPriceRef') or ('MARK' if is_sl_auto else 'LAST')).upper()
        if child_params['triggerPriceRef'] not in ['LAST', 'MARK']:
            child_params['triggerPriceRef'] = 'MARK' if is_sl_auto else 'LAST'
        child_params['triggerCondition'] = str(
            child_params.get('triggerCondition')
            or ('<=' if (is_long and is_sl_auto) else '>=' if is_sl_auto else '>=' if is_long else '<=')
        )
        child_params['action'] = 'CLOSE'
        child_params['side'] = 'SELL' if is_long else 'BUY'
        child_params['orderMode'] = 'BY_BASE'
        child_params['orderType'] = str(child_params.get('orderType') or 'MARKET').upper()
        if child_params['orderType'] not in ['MARKET', 'LIMIT']:
            child_params['orderType'] = 'MARKET'
        child_params['timeInForce'] = str(child_params.get('timeInForce') or 'GTC').upper()
        if child_params['orderType'] == 'LIMIT' and not is_sl_auto:
            child_params['orderPrice'] = safe_float(child_params.get('orderPrice'), 0.0)
            if child_params['orderPrice'] <= 0:
                child_params['orderPrice'] = trigger_price
        else:
            child_params['orderPrice'] = 0
            child_params['orderType'] = 'MARKET'
        if is_sl_auto:
            child_params['_tk'] = TRAY_KIND_CF02_SL
            child_params['_cf_special_slot'] = 'sl'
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
        if safe_float(child_params.get('triggerRoi'), 0.0) <= 0:
            msg = fi18n('ui.backend.text.plan_both_cfswing02_dispatch_child_task_001', {'p0': str(normalized_slot_index)})
            dlog(f"CFSWING02-{parent_task_id}", msg)
            return {"status": "error", "msg": msg}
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
        explicit_slot = str(child_params.get('_cf_special_slot') or '').lower()
        is_auto_sl = (
            strategy_lower == 'cond'
            and is_auto
            and (
                explicit_slot in {'sl', 'stop_loss'}
                or str(child_params.get('triggerPriceRef') or '').upper() == 'MARK'
            )
        )

        if is_auto_sl:
            child_params['_tk'] = TRAY_KIND_CF02_SL
        elif strategy_lower == 'break_even':
            child_params['_tk'] = TRAY_KIND_CF02_BE
        elif strategy_lower in ['limit_in_exchange', 'cond'] and is_auto and action == 'CLOSE':
            child_params['_tk'] = TRAY_KIND_CF02_TP
        elif is_entry_like:
            child_params['_tk'] = TRAY_KIND_CF02_ENTRY
        else:
            child_params['_tk'] = TRAY_KIND_CF02_EXIT

    if child_params.get('_ti') is None:
        tk = str(child_params.get('_tk') or '')
        if tk == TRAY_KIND_CF02_ENTRY:
            child_params['_ti'] = 0
        elif tk == TRAY_KIND_CF02_SL:
            child_params['_ti'] = 1
        elif tk == TRAY_KIND_CF02_TP:
            child_params['_ti'] = 2
        elif tk == TRAY_KIND_CF02_BE:
            child_params['_ti'] = 3
        elif normalized_slot_index == 99999:
            child_params['_ti'] = 99999
        else:
            child_params['_ti'] = 101
        
    child_id = await launcher_callback(strategy_name, child_params, parent_task_id)
    message = (
        manual_replenish_log(replenish_strategy, normalized_slot_index, child_id)
        if replenish_strategy is not None
        else log_message('plans_plan_both_cfswing02.dispatch_child_task_01', normalized_slot_index, child_id)
    )
    dlog(f"CFSWING02-{parent_task_id}", message)
    return {"status": "success", "child_id": child_id}
