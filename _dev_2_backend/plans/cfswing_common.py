"""Shared CFswing child lifecycle and plan primitives."""

from datetime import datetime, timezone

from main_modules.task_stop_reason import StopSource, request_task_stop

ENTRY_TERMINAL_STATUSES = {'COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'}
CHILD_TERMINAL_STATUSES = {'COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'}
AUTO_ACTIVE_STATUSES = {'EX_WAITING', 'RUNNING', 'WAITING', 'PENDING'}
CFSWING_AUTO_CLOSE_PAUSE_CLEANUP_IDS_KEY = 'auto_close_pause_cancelled_task_ids'
MASS_CLOSE_CHASE_TIMEOUT_SECONDS = 600
MASS_CLOSE_CHASE_TIMEOUT_BEHAVIOR = 'TAKER'
MASS_CLOSE_CHASE_INTERVAL_SECONDS = 1.0


def as_bool(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower() in {'1', 'true', 'yes', 'y', 'on'}
    return bool(val)


def normalize_plan_direction(direction):
    d = str(direction or '').upper()
    if d in ('LONG', 'OPEN_LONG'):
        return 'LONG'
    if d in ('SHORT', 'OPEN_SHORT'):
        return 'SHORT'
    return d


def safe_int(val, default=None):
    try:
        return int(val)
    except Exception:
        return default


def apply_forced_mass_close_chase_params(target_params):
    if not isinstance(target_params, dict):
        return
    target_params['executionMode'] = 'LIMIT_CHASE'
    target_params['chaseInterval'] = MASS_CLOSE_CHASE_INTERVAL_SECONDS
    target_params['_force_limit_chase_timeout_seconds'] = MASS_CLOSE_CHASE_TIMEOUT_SECONDS
    target_params['_force_limit_chase_timeout_behavior'] = MASS_CLOSE_CHASE_TIMEOUT_BEHAVIOR


def get_slot_index_from_params(params):
    if not isinstance(params, dict):
        return None
    return safe_int(params.get('_si'), None)


def ensure_plan_state(parent_task):
    if not isinstance(parent_task, dict):
        return {}
    plan_state = parent_task.get('plan_state')
    if not isinstance(plan_state, dict):
        parent_task['plan_state'] = {}
        plan_state = parent_task['plan_state']
    return plan_state


def get_plan_mass_close_context(parent_task):
    plan_state = ensure_plan_state(parent_task)
    ctx = plan_state.get('mass_close_context')
    return ctx if isinstance(ctx, dict) else None


def get_slot_mass_close_context(slot_state):
    if not isinstance(slot_state, dict):
        return None
    ctx = slot_state.get('slot_mass_close_context')
    return ctx if isinstance(ctx, dict) else None


def is_mass_close_child(child_task):
    if not isinstance(child_task, dict):
        return False
    params = child_task.get('params', {}) or {}
    return as_bool(params.get('_is_mass_close') or child_task.get('_is_mass_close'))


def request_cancel_children(
    parent_task_id,
    tasks_db,
    global_cancel_map,
    *,
    include_mass_close=False,
    slot_index=None,
    reason='',
):
    now_iso = datetime.now(timezone.utc).isoformat()
    target_ids = []

    for child_id, child_task in list(tasks_db.items()):
        if child_task.get('parent_id') != parent_task_id:
            continue
        if not include_mass_close and is_mass_close_child(child_task):
            continue
        if slot_index is not None:
            child_slot_index = get_slot_index_from_params(child_task.get('params', {}) or {})
            if child_slot_index != slot_index:
                continue

        status_upper = str(child_task.get('status') or '').upper()
        if status_upper in CHILD_TERMINAL_STATUSES:
            continue

        target_ids.append(child_id)
        cancel_event = global_cancel_map.get(child_id)
        if cancel_event is not None:
            request_task_stop(child_task, cancel_event, StopSource.PLAN_CLOSE_POSITIONS)
        elif child_task.get('_draft_child') is True and not child_task.get('start_time'):
            request_task_stop(child_task, None, StopSource.PLAN_CLOSE_POSITIONS)
            child_task['status'] = 'CANCELLED'
            child_task['end_time'] = now_iso
            if reason and not child_task.get('error'):
                child_task['error'] = reason

    return target_ids


def collect_non_terminal_child_refs(parent_task_id, tasks_db, *, include_mass_close=False, slot_index=None):
    refs = []
    for child_id, child_task in list(tasks_db.items()):
        if child_task.get('parent_id') != parent_task_id:
            continue
        if not include_mass_close and is_mass_close_child(child_task):
            continue
        if slot_index is not None:
            child_slot_index = get_slot_index_from_params(child_task.get('params', {}) or {})
            if child_slot_index != slot_index:
                continue
        status_upper = str(child_task.get('status') or '').upper()
        if status_upper in CHILD_TERMINAL_STATUSES:
            continue
        refs.append(f"{child_id}:{status_upper}")
    return refs


def are_child_ids_terminal(child_ids, tasks_db):
    for child_id in child_ids:
        child_task = tasks_db.get(child_id)
        if not isinstance(child_task, dict):
            continue
        status_upper = str(child_task.get('status') or '').upper()
        if status_upper not in CHILD_TERMINAL_STATUSES:
            return False
    return True


def get_plan_hyperliquid_dex_type(plan_params):
    if not isinstance(plan_params, dict):
        return ''
    if str(plan_params.get('exchange') or '').strip().lower() != 'hyperliquid':
        return ''
    return str(plan_params.get('hyperliquid_dex_type') or plan_params.get('hyperliquidDexType') or '').strip().lower()


def apply_plan_hyperliquid_dex(target_params, plan_params):
    if not isinstance(target_params, dict):
        return
    dex_type = get_plan_hyperliquid_dex_type(plan_params)
    if not dex_type:
        return
    target_params['hyperliquid_dex_type'] = dex_type
    target_params['hyperliquidDexType'] = dex_type


def is_entry_order_like(task_params, plan_direction):
    params = task_params or {}

    if as_bool(params.get('is_entry_order')):
        return True
    if as_bool(params.get('_is_automated')):
        return False

    action = str(params.get('action', '')).upper()
    if action == 'OPEN':
        return True
    if action == 'CLOSE':
        return False

    side = str(params.get('side', '')).upper()
    if not side:
        return False

    normalized_dir = normalize_plan_direction(plan_direction)
    if normalized_dir == 'LONG':
        return side == 'BUY'
    if normalized_dir == 'SHORT':
        return side == 'SELL'
    return False


def is_slot_entry_ended(parent_task_id, slot_index, tasks_db, plan_direction):
    parent = tasks_db.get(parent_task_id, {})
    slot_state = parent.get('plan_state', {}).get('slots_data', {}).get(str(slot_index), {})
    if isinstance(slot_state.get('entry_ended'), bool):
        return slot_state['entry_ended']

    entry_statuses = []
    for child in tasks_db.values():
        if child.get('parent_id') != parent_task_id:
            continue

        c_params = child.get('params', {}) or {}
        child_slot = get_slot_index_from_params(c_params)
        if child_slot is None:
            continue

        try:
            if int(child_slot) != int(slot_index):
                continue
        except Exception:
            continue

        if is_entry_order_like(c_params, plan_direction):
            entry_statuses.append(str(child.get('status', '')).upper())

    if not entry_statuses:
        return False
    return all(s in ENTRY_TERMINAL_STATUSES for s in entry_statuses)


def get_be_premium_ratio(plan_params):
    try:
        premium_rate = float((plan_params or {}).get('bePremiumRate', 0.05))
    except Exception:
        premium_rate = 0.05
    if premium_rate <= 0:
        return 0.0
    return premium_rate / 100.0


def safe_float(val, default=0.0):
    try:
        return float(val)
    except Exception:
        return default


def extract_tp_order_price(task_obj):
    task = task_obj or {}
    params = task.get('params', {}) or {}
    strategy = str(task.get('strategy_name') or params.get('strategy_name') or '').lower()
    if strategy == 'cond':
        return safe_float(params.get('triggerPrice'), 0.0)
    if strategy == 'limit_in_exchange':
        return safe_float(params.get('limitPrice', params.get('price', params.get('triggerPrice'))), 0.0)
    return 0.0


def is_non_terminal_status(status):
    return str(status or '').upper() not in CHILD_TERMINAL_STATUSES


def apply_tp_cond_premium(tp_price, plan_params, is_long_plan):
    try:
        price = float(tp_price)
    except Exception:
        return 0.0
    if price <= 0:
        return 0.0

    premium_ratio = get_be_premium_ratio(plan_params)
    if premium_ratio <= 0:
        return price

    adjusted_price = price * (1 - premium_ratio) if is_long_plan else price * (1 + premium_ratio)
    return adjusted_price if adjusted_price > 0 else 0.0
