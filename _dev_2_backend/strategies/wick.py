# strategies/wick.py | V2.0 - Frontend DIP/PUMP parameters
from main_app.log_text import log_message
import asyncio
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
from exchanges.order_errors import is_post_only_rejection
import traceback
from datetime import datetime
from decimal import Decimal, getcontext
from exchanges.core import extract_execution_identity
from exchanges.core.symbol_input import build_exchange_symbol_input, normalize_market_type
from market_feed import feed
from exchanges.utils import get_exchange_adapter, adjust_price, dlog, format_log_time_utc
from exchanges.fill_units import driver_filled_to_coin, payload_filled_driver
from exchanges.fill_confirmation import FillEvidenceError, fill_is_missing, merge_fill_evidence
from methods.method_child_rollup import summarize_child_steps, upsert_child_step
from methods.method_fill_target import build_fill_target
from methods.method_fill_completion import has_reached_fill_target
from methods.method_rsi import calculate_kline_rsi, merge_rsi_klines
from strategies.builtin_activation_control import consume_skip_builtin_activation
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_cancel_confirmation import confirm_order_cancel

getcontext().prec = 50

WICK_TERMINAL = {"closed", "canceled", "cancelled", "expired", "rejected"}


def can_skip_builtin_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    has_price = float(params.get("triggerPrice", 0.0) or params.get("trigger_price", 0.0) or 0.0) > 0
    return (
        (True, fi18n("ui.backend.text.builtin_activation_skip_price_available"))
        if has_price
        else (False, fi18n("ui.backend.text.builtin_activation_none_available"))
    )

def wick_log(task_id, msg):
    t = format_log_time_utc(include_milliseconds=False)
    print(f"[{t}] [WICK-{task_id[-6:]}] {msg}")


def wick_payload_filled_coin(payload, contract_size):
    if not isinstance(payload, dict):
        return 0.0
    for key in ('filled_coin', 'filled_qty_coin'):
        try:
            value = float(payload.get(key) or 0.0)
        except Exception:
            value = 0.0
        if value > 0:
            return value
    driver_value = payload_filled_driver(payload)
    if driver_value > 0:
        return driver_filled_to_coin(driver_value, contract_size=contract_size)
    try:
        filled_qty_coin = float(payload.get('filled_qty') or 0.0)
    except Exception:
        filled_qty_coin = 0.0
    if filled_qty_coin > 0:
        return filled_qty_coin
    try:
        driver_value = float(payload.get('filled') or 0.0)
    except Exception:
        driver_value = 0.0
    return driver_filled_to_coin(driver_value, contract_size=contract_size)


async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    # Set PENDING immediately, overriding an initial RUNNING state.
    # The main loop sets RUNNING only after receiving a valid price.
    tasks_db[task_id]['status'] = 'PENDING'
    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.waiting_market_data")
    
    # ===========================
    # 1. Extract parameters matching the Vue payload.
    # ===========================
    exchange_id = kwargs.get('exchange')
    account = kwargs.get('account')
    market_type = normalize_market_type(kwargs.get('marketType') or kwargs.get('market_type')) or "FUTURES"
    symbol_raw = kwargs.get('symbol', '').strip().upper()
    quote_currency = str(kwargs.get('quote_currency') or kwargs.get('quoteCurrency') or '').strip().upper()
    
    full_symbol = build_exchange_symbol_input(
        exchange_id,
        symbol_raw,
        quote_currency,
        hyperliquid_dex_type=kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType'),
        market_type=market_type,
    )

    # Core configuration
    scenario = kwargs.get('scenario', 'DIP') # DIP: downward wick; PUMP: upward wick
    order_mode = kwargs.get('orderMode', 'BY_QUOTE')
    
    # Convert numeric values.
    offset_mode = str(kwargs.get('offsetMode', 'PCT') or 'PCT').strip().upper()
    if offset_mode not in {'PCT', 'DIST'}:
        offset_mode = 'PCT'
    try:
        offset_rate = float(kwargs.get('offsetPct', 1.0)) / 100.0
    except Exception:
        offset_rate = 0.0
    try:
        offset_distance = float(kwargs.get('offsetDistance', 0) or 0)
    except Exception:
        offset_distance = 0.0
    if offset_mode == 'PCT' and offset_rate <= 0:
        err_msg = fi18n("ui.backend.text.wick_offset_pct_must_be_positive")
        dlog(f"WICK-{task_id[-6:]}", log_message('strategies_wick.run_07'))
        tasks_db[task_id]['status'] = 'FAILED'
        tasks_db[task_id]['error'] = err_msg
        return
    if offset_mode == 'DIST' and offset_distance <= 0:
        err_msg = fi18n("ui.backend.text.wick_offset_distance_must_be_positive")
        dlog(f"WICK-{task_id[-6:]}", log_message('strategies_wick.run_06'))
        tasks_db[task_id]['status'] = 'FAILED'
        tasks_db[task_id]['error'] = err_msg
        return
    swim_interval = max(1.0, float(kwargs.get('frequency', 3.0)))
    price_req_condition = str(kwargs.get('priceReqCondition', '>=') or '>=').strip()
    if price_req_condition not in ['>=', '<=']:
        price_req_condition = '>='
    price_req_basis = str(kwargs.get('priceReqBasis', 'ORDER_PRICE') or 'ORDER_PRICE').strip().upper()
    if price_req_basis not in ['ORDER_PRICE', 'CHECK_PRICE']:
        price_req_basis = 'ORDER_PRICE'
    price_req_basis_label = fi18n('ui.backend.text.wick_run_003') if price_req_basis == 'ORDER_PRICE' else fi18n('ui.backend.text.wick_run_004')
    price_req_value = kwargs.get('priceReqValue', None)
    if price_req_value in ['', None]:
        price_req_value = None
    else:
        try:
            price_req_value = float(price_req_value)
        except (TypeError, ValueError):
            price_req_value = None
    
    # Triggers
    trigger_price_init = float(kwargs.get('triggerPrice', 0))
    trigger_cond_init = kwargs.get('triggerCondition', '>=').strip()

    # Parsing helpers
    def wick_parse_step(prefix):
        return {
            'enable': str(kwargs.get(f'{prefix}_enable', 'false')).lower() == 'true',
            'rsi_tf': kwargs.get(f'{prefix}_rsi_tf', '15m'),
            'rsi_val': float(kwargs.get(f'{prefix}_rsi_val', 0) or 0),
            'amount': float(kwargs.get(f'{prefix}_amount', 0) or 0),
            'rb_enable': str(kwargs.get(f'{prefix}_rb_enable', 'false')).lower() == 'true',
            'rb_ratio': float(kwargs.get(f'{prefix}_rb_ratio', 0.5) or 0) / 100.0,
            'rb_amount': float(kwargs.get(f'{prefix}_rb_amount', 0) or 0),
        }

    # Path configuration
    # S1: wick exit followed by rebound re-entry
    # S2: wick entry followed by rebound exit
    path_config = {
        'S1': wick_parse_step('s1'),
        'S2': wick_parse_step('s2')
    }
    if market_type == "SPOT":
        if scenario == "DIP":
            path_config['S1']['enable'] = False
            path_config['S1']['rb_enable'] = False
        else:
            path_config['S2']['enable'] = False
            path_config['S2']['rb_enable'] = False

    # Every enabled step must have a valid positive amount.
    invalid_steps = []
    if path_config['S1']['enable'] and path_config['S1']['amount'] <= 0:
        invalid_steps.append(fi18n('ui.backend.text.wick_run_005'))
    if path_config['S1']['enable'] and path_config['S1']['rb_enable'] and path_config['S1']['rb_amount'] <= 0:
        invalid_steps.append(fi18n('ui.backend.text.wick_run_006'))
    if path_config['S2']['enable'] and path_config['S2']['amount'] <= 0:
        invalid_steps.append(fi18n('ui.backend.text.wick_run_007'))
    if path_config['S2']['enable'] and path_config['S2']['rb_enable'] and path_config['S2']['rb_amount'] <= 0:
        invalid_steps.append(fi18n('ui.backend.text.wick_run_008'))
    if invalid_steps:
        err_msg = fi18n("ui.backend.text.wick_enabled_steps_missing_amount", {"p0": ", ".join(invalid_steps)})
        dlog(f"WICK-{task_id[-6:]}", log_message('strategies_wick.run_05', f"{', '.join(invalid_steps)}"))
        tasks_db[task_id]['status'] = 'FAILED'
        tasks_db[task_id]['error'] = err_msg
        return
    
    price_req_desc = "none"
    if price_req_value is not None:
        price_req_desc = f"{price_req_condition} {price_req_value}"
    dlog(
        f"WICK-{task_id[-6:]}",
        f"Config: PriceReq={price_req_desc} Basis={price_req_basis_label} S1={path_config['S1']['enable']} S2={path_config['S2']['enable']}",
    )

    def wick_calc_phase1_target(curr_p):
        if offset_mode == 'DIST':
            return curr_p - offset_distance if scenario == 'DIP' else curr_p + offset_distance
        return curr_p * (1 - offset_rate) if scenario == 'DIP' else curr_p * (1 + offset_rate)

    # ===========================
    # 2. Initialize the execution environment.
    # ===========================
    await feed.subscribe(exchange_id, full_symbol, market_type=market_type)
    
    tasks_db[task_id]['realtime_stats'] = {
        'current_price': 0,
        'rsi_s1': None,
        'rsi_s2': None,
        'msg_s1': '',
        'msg_s2': '',
        's1_phase': 1,
        's2_phase': 1,
        'phase1_all_done': False,
        'next_swim_ts': 0,
        'last_swim_ts': 0,
        'filled_qty': 0.0,
        'filled_price': 0.0,
        's1_filled_qty': 0.0,
        's1_filled_price': 0.0,
        's2_filled_qty': 0.0,
        's2_filled_price': 0.0,
        's1_rb_filled_qty': 0.0,
        's1_rb_filled_price': 0.0,
        's2_rb_filled_qty': 0.0,
        's2_rb_filled_price': 0.0,
        'close_filled_qty': 0.0,
        'close_avg_price': 0.0,
        's1_progress_steps': [],
        's2_progress_steps': [],
        'child_step_records': {},
    }

    adapter = None
    heartbeat_task = None
    client = None
    klines_cache = {} 
    ctx = {}

    try:
        adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
        client = await adapter.init_client()
        
        mi = await get_task_market_info(adapter, full_symbol)
        real_symbol = mi['symbol']
        step_size = mi['step_size']
        tick_size = mi['tick_size']
        contract_size = Decimal(str(mi.get('contract_size', 1.0)))

        # Phase 1: initial price trigger
        if trigger_price_init > 0:
            tasks_db[task_id]['status'] = 'WAITING'
            dlog(f"WICK-{task_id[-6:]}", log_message('strategies_wick.run_04', f"{trigger_cond_init}", f"{trigger_price_init}"))
            
            while not cancel_event.is_set():
                if consume_skip_builtin_activation(tasks_db[task_id]):
                    tasks_db[task_id]['status'] = 'PENDING'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.skip_builtin_activation_started")
                    break
                curr_p = await feed.get_price(exchange_id, full_symbol, task_id=task_id, market_type=market_type)
                tasks_db[task_id]['realtime_stats']['current_price'] = curr_p
                
                if curr_p > 0:
                    hit = False
                    if trigger_cond_init == '>=': hit = curr_p >= trigger_price_init
                    else: hit = curr_p <= trigger_price_init
                    
                    tasks_db[task_id]['progress'] = fi18n(
                        "ui.backend.text.waiting_price_condition_without_state",
                        {"p0": curr_p, "p1": trigger_cond_init, "p2": trigger_price_init},
                    ) # Shared location for waiting-trigger progress styling
                    # The progress field previously included the current price and trigger condition.

                    
                    if hit:
                        dlog(f"WICK-{task_id[-6:]}", log_message('strategies_wick.run_03', f"{curr_p}"))
                        break
                await asyncio.sleep(1)
        
        if cancel_event.is_set(): return

        tasks_db[task_id]['status'] = 'PENDING'
        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.waiting_market_data")
        
        # Initial log
        # asyncio.get_event_loop().call_later(1.0, lambda: log_status("Start"))

        # ===========================
        # 3. Define execution logic.
        # ===========================


        # State-machine container
        ctx = {
            'S1': {
                'phase': 1,
                'oid': None,
                'last_p': 0.0,
                'last_qty': 0.0,
                'p1_target_qty': 0.0,
                'rb_target_qty': 0.0,
                'p1_order_price': 0.0,
                'rb_order_price': 0.0,
                'order_price_by_id': {},
                'filled_qty': 0.0,
                'avg_price': 0.0,
                'rb_filled_qty': 0.0,
                'rb_avg_price': 0.0,
            },
            'S2': {
                'phase': 1,
                'oid': None,
                'last_p': 0.0,
                'last_qty': 0.0,
                'p1_target_qty': 0.0,
                'rb_target_qty': 0.0,
                'p1_order_price': 0.0,
                'rb_order_price': 0.0,
                'order_price_by_id': {},
                'filled_qty': 0.0,
                'avg_price': 0.0,
                'rb_filled_qty': 0.0,
                'rb_avg_price': 0.0,
            },
        }

        def wick_is_phase1_done(key):
            if not path_config[key]['enable']:
                return True
            return ctx[key]['phase'] >= 2

        def wick_is_phase1_all_done():
            return wick_is_phase1_done('S1') and wick_is_phase1_done('S2')

        def wick_classify_child_step(filled_qty, target_qty):
            if not filled_qty or filled_qty <= 0:
                return 'NONE'
            return 'FULL' if has_reached_fill_target(filled_qty, target_qty) else 'PARTIAL'

        def wick_order_id_key(order_id):
            return str(order_id or '').strip()

        def wick_remember_order_price(state, order_id, price):
            order_key = wick_order_id_key(order_id)
            if not order_key:
                return 0.0
            try:
                price_value = float(price or 0.0)
            except Exception:
                return 0.0
            if price_value <= 0:
                return 0.0
            order_prices = state.setdefault('order_price_by_id', {})
            if isinstance(order_prices, dict):
                order_prices[order_key] = price_value
            return price_value

        def wick_forget_order_price(state, order_id):
            order_key = wick_order_id_key(order_id)
            order_prices = state.get('order_price_by_id')
            if order_key and isinstance(order_prices, dict):
                order_prices.pop(order_key, None)

        def wick_replace_order_price(state, old_order_id, new_order_id, price):
            old_key = wick_order_id_key(old_order_id)
            new_key = wick_order_id_key(new_order_id)
            order_prices = state.setdefault('order_price_by_id', {})
            if old_key and old_key != new_key and isinstance(order_prices, dict):
                order_prices.pop(old_key, None)
            return wick_remember_order_price(state, new_order_id, price)

        def wick_get_order_price(state, order_id):
            order_key = wick_order_id_key(order_id)
            order_prices = state.get('order_price_by_id')
            if not order_key or not isinstance(order_prices, dict):
                return 0.0
            try:
                price_value = float(order_prices.get(order_key) or 0.0)
            except Exception:
                return 0.0
            return price_value if price_value > 0 else 0.0

        def wick_step_label(key, phase_idx):
            if market_type == "SPOT":
                if scenario == 'DIP':
                    return (
                        fi18n("ui.backend.text.wick_step_spot_buy")
                        if phase_idx == 1
                        else fi18n("ui.backend.text.wick_step_rebound_spot_sell")
                    )
                return (
                    fi18n("ui.backend.text.wick_step_spot_sell")
                    if phase_idx == 1
                    else fi18n("ui.backend.text.wick_step_rebound_spot_buy_back")
                )
            if key == 'S1':
                if scenario == 'DIP':
                    return (
                        fi18n("ui.backend.text.wick_step_exit_close_short")
                        if phase_idx == 1
                        else fi18n("ui.backend.text.wick_step_rebound_reopen_short")
                    )
                return (
                    fi18n("ui.backend.text.wick_step_exit_close_long")
                    if phase_idx == 1
                    else fi18n("ui.backend.text.wick_step_rebound_reopen_long")
                )
            if scenario == 'DIP':
                return (
                    fi18n("ui.backend.text.wick_step_entry_open_long")
                    if phase_idx == 1
                    else fi18n("ui.backend.text.wick_step_rebound_exit_long")
                )
            return (
                fi18n("ui.backend.text.wick_step_entry_open_short")
                if phase_idx == 1
                else fi18n("ui.backend.text.wick_step_rebound_exit_short")
            )

        def wick_step_path(key):
            return 'EXIT' if key == 'S1' else 'ENTRY'

        def wick_step_operation(key, phase_idx):
            if key == 'S1':
                return 'CLOSE' if phase_idx == 1 else 'OPEN'
            return 'OPEN' if phase_idx == 1 else 'CLOSE'

        def wick_record_child_step(
            key,
            phase_idx,
            actual_qty,
            target_qty,
            state,
            avg_price=0.0,
            order_price=0.0,
            execution_identity="",
        ):
            record_key = f"{key}_P{phase_idx}"
            upsert_child_step(
                tasks_db[task_id]['realtime_stats']['child_step_records'],
                record_key,
                label=wick_step_label(key, phase_idx),
                actual_qty=actual_qty,
                target_qty=target_qty,
                unit=symbol_raw,
                state=state,
            )
            record = tasks_db[task_id]['realtime_stats']['child_step_records'].get(record_key)
            if isinstance(record, dict):
                record['avg_price'] = float(avg_price or 0.0)
                record['order_price'] = float(order_price or 0.0)
                record['path'] = wick_step_path(key)
                record['phase_idx'] = int(phase_idx)
                record['operation'] = wick_step_operation(key, phase_idx)
                record['execution_identity'] = execution_identity or ""

        def wick_get_record_state(record_key):
            records = tasks_db[task_id]['realtime_stats'].get('child_step_records')
            record = records.get(record_key) if isinstance(records, dict) else None
            if not isinstance(record, dict):
                return ''
            return str(record.get('state') or '').strip().upper()

        def wick_build_progress_steps(key):
            cfg = path_config[key]
            if not cfg['enable']:
                return []

            state = ctx[key]

            def build_step(phase_idx, actual_key, target_key, price_key, order_price_key):
                actual_qty = float(state.get(actual_key, 0.0) or 0.0)
                target_qty = float(state.get(target_key, 0.0) or 0.0)
                record_key = f"{key}_P{phase_idx}"
                record_state = wick_get_record_state(record_key)
                records = tasks_db[task_id]['realtime_stats'].get('child_step_records')
                record = records.get(record_key) if isinstance(records, dict) else None
                record_order_price = (
                    float(record.get('order_price', 0.0) or 0.0)
                    if isinstance(record, dict)
                    else 0.0
                )
                state_order_price = float(state.get(order_price_key, 0.0) or 0.0)
                if not record_state and actual_qty > 0 and target_qty > 0 and state.get('phase', 1) > phase_idx:
                    record_state = wick_classify_child_step(actual_qty, target_qty)
                return {
                    'key': record_key,
                    'path': wick_step_path(key),
                    'phase_idx': phase_idx,
                    'operation': wick_step_operation(key, phase_idx),
                    'state': record_state,
                    'actual_qty': actual_qty,
                    'target_qty': target_qty,
                    'avg_price': float(state.get(price_key, 0.0) or 0.0),
                    'order_price': record_order_price or (state_order_price if actual_qty > 0 else 0.0),
                }

            steps = [build_step(1, 'filled_qty', 'p1_target_qty', 'avg_price', 'p1_order_price')]
            if cfg['rb_enable']:
                steps.append(build_step(2, 'rb_filled_qty', 'rb_target_qty', 'rb_avg_price', 'rb_order_price'))
            return steps

        # Independent heartbeat task
        async def wick_heartbeat_loop():
            while not cancel_event.is_set():
                try:
                    now = datetime.now()
                    now_ts = now.timestamp()
                    t_str = now.strftime('%H:%M:%S')
                    
                    # Synchronize the next repricing time precisely.
                    next_swim = tasks_db[task_id]['realtime_stats'].get('next_swim_ts', 0)
                    if next_swim and float(next_swim) > now_ts:
                        remain_s = max(0, int(next_swim - now_ts))
                        # Remove emoji, use simple text
                        message = fi18n('ui.backend.text.wick_wick_heartbeat_loop_001', {'p0': str(remain_s)})
                        print(f"[{t_str}] [WICK-{task_id[-6:]}] [HEARTBEAT] {message}")
                except: pass
                await asyncio.sleep(15)

        # Start heartbeat.
        heartbeat_task = asyncio.create_task(wick_heartbeat_loop())

        def wick_log_status(reason="", extra_msgs=None):
            try:
                # Header Info
                t_id = task_id[-6:]
                if offset_mode == 'DIST':
                    offset_str = f"{offset_distance:.4f}".rstrip('0').rstrip('.') + "USD"
                else:
                    offset_str = f"{offset_rate*100:.2f}".rstrip('0').rstrip('.') + "%"
                freq_str = f"{swim_interval}s"
                price_req_str = log_message('strategies_wick.wick_get_step_lines_09')
                if price_req_value is not None:
                    price_req_str = f"{price_req_condition}{price_req_value}"

                # Determine Unit
                unit_str = quote_currency if order_mode == 'BY_QUOTE' else symbol_raw

                lines = []
                lines.append(f"\n=======================================================")
                lines.append('[WICK-DETAIL] ' + log_message('strategies_wick.wick_log_status_03').format(t_id, reason))
                lines.append(log_message('strategies_wick.wick_log_status_02', f"{exchange_id}", f"{full_symbol}", f"{freq_str}"))
                lines.append(log_message(
                    'strategies_wick.wick_log_status_01',
                    f"{offset_str}",
                    f"{price_req_str}",
                    f"{price_req_basis_label}",
                ))
                
                def wick_get_step_lines(key, is_last_step=False):
                    cfg = path_config[key]
                    state = ctx[key]
                    # Use a consistent prefix for aligned step descriptions.
                    prefix = "  +--"
                    
                    # Resolve the step name.
                    p1_name, p2_name = "", ""
                    if key == 'S1': # Close -> Open
                        if scenario == 'DIP': p1_name, p2_name = log_message('strategies_wick.wick_get_step_lines_18'), log_message('strategies_wick.wick_get_step_lines_17')
                        else: p1_name, p2_name = log_message('strategies_wick.wick_get_step_lines_16'), log_message('strategies_wick.wick_get_step_lines_15')
                    else: # S2: Open -> Close
                        if scenario == 'DIP': p1_name, p2_name = log_message('strategies_wick.wick_get_step_lines_14'), log_message('strategies_wick.wick_get_step_lines_13')
                        else: p1_name, p2_name = log_message('strategies_wick.wick_get_step_lines_12'), log_message('strategies_wick.wick_get_step_lines_11')

                    if not cfg['enable']:
                        return [log_message('strategies_wick.wick_get_step_lines_10', f"{prefix}", f"{key}")]

                    step_lines = []
                    step_lines.append(f"{prefix} [Step {key}] {p1_name} -> {p2_name}")
                    
                    sub_prefix = "      " 
                    
                    # Phase 1 Info
                    p1_st = "RUNNING"
                    if state['phase'] > 1: p1_st = "DONE"
                    
                    rsi_str = log_message('strategies_wick.wick_get_step_lines_09')
                    if cfg['rsi_tf'] != 'NONE':
                        op = '≤' if scenario == 'DIP' else '≥'
                        rsi_str = f"{cfg['rsi_tf']} RSI {op} {cfg['rsi_val']}"
                        
                    step_lines.append(f"{sub_prefix}+-- Phase 1: {p1_name} [{p1_st}]")
                    step_lines.append(log_message('strategies_wick.wick_get_step_lines_08', f"{sub_prefix}", f"{rsi_str}"))
                    if price_req_value is not None:
                        price_op = '≥' if price_req_condition == '>=' else '≤'
                        step_lines.append(
                            log_message(
                                'strategies_wick.wick_get_step_lines_07',
                                f"{sub_prefix}",
                                f"{price_req_basis_label}",
                                f"{price_op}",
                                f"{price_req_value}",
                            )
                        )
                    step_lines.append(log_message(
                        'strategies_wick.wick_get_step_lines_06',
                        f"{sub_prefix}",
                        f"{cfg['amount']}",
                        f"{unit_str}",
                    ))
                    
                    # Phase 2 Info
                    if not cfg['rb_enable']:
                        step_lines.append(log_message('strategies_wick.wick_get_step_lines_05', f"{sub_prefix}"))
                    else:
                        p2_st = "WAITING"
                        if state['phase'] == 2: p2_st = "RUNNING"
                        elif state['phase'] == 3: p2_st = "DONE"
                        
                        op_name = log_message('strategies_wick.wick_get_step_lines_04') if scenario == 'DIP' else log_message('strategies_wick.wick_get_step_lines_03')
                        if scenario == 'PUMP' and key == 'S1': op_name = log_message('strategies_wick.wick_get_step_lines_03')

                        step_lines.append(f"{sub_prefix}+-- Phase 2: {p2_name} [{p2_st}]")
                        step_lines.append(log_message(
                            'strategies_wick.wick_get_step_lines_02',
                            f"{sub_prefix}",
                            f"{op_name}",
                            f"{cfg['rb_ratio']*100:.2f}",
                        ))
                        step_lines.append(log_message(
                            'strategies_wick.wick_get_step_lines_01',
                            f"{sub_prefix}",
                            f"{cfg['rb_amount']}",
                            f"{unit_str}",
                        ))
                        
                    return step_lines

                # Use +-- consistently for aligned output.
                lines.extend(wick_get_step_lines("S1", is_last_step=False))
                lines.extend(wick_get_step_lines("S2", is_last_step=True))
                
                if extra_msgs:
                    lines.append("")
                    for m in extra_msgs:
                        lines.append(m) # Append without a prefix because process_path already contains the tree structure.
                    lines.append("")
                
                lines.append("=======================================================")
                dlog(f"WICK-{t_id}", "\n".join(lines))
            except Exception as e:
                dlog(f"WICK-{t_id}", f"[Log Error] {e}")

        # ... (rest of main loop logic) ...
        # Need to insert next_swim_ts update in the main loop logic


        async def wick_update_rsi(tf):
            if not tf or tf == 'NONE': return None
            try:
                limit = 200 if tf not in klines_cache else 5
                # [FIX]: Use full_symbol (internal format) for OKX get_klines
                new_k = await adapter.get_klines(full_symbol, tf, limit)
                if not new_k: return None
                
                klines_cache[tf] = merge_rsi_klines(klines_cache.get(tf), new_k)
                return calculate_kline_rsi(klines_cache[tf])
            except Exception as e:
                dlog(f"WICK-{task_id[-6:]}", f"❌ [RSI Error] {tf}: {e}")
                return None

        async def wick_get_driver_qty(amount, price, action):
            if amount <= 0 or price <= 0:
                return 0.0
            requested_coin_qty = amount / price if order_mode == 'BY_QUOTE' else amount
            target_build = build_fill_target(
                adapter,
                requested_coin_qty,
                exchange_id=exchange_id,
                market_type=market_type,
                action=action,
                market_info=mi,
                reference_price=price,
            )
            return float(target_build.get('target_coin_qty') or 0.0)

        def wick_is_same_value(a, b, eps=1e-12):
            return abs(float(a or 0.0) - float(b or 0.0)) <= eps

        def wick_is_noop_edit_error(exc):
            text = str(exc or "").strip().lower()
            if not text:
                return False
            markers = (
                "no need to modify",
                "not modified",
                "no modification",
                "same as original",
                "unchanged",
                "errcode: 34040",
                "code=34040",
                "code=-5027",
            )
            return any(marker in text for marker in markers)

        # Order submission with retries and Post-Only handling
        async def wick_place_limit_order(price, qty, side, action, is_post_only=False):
            retry = 0
            while retry < 5:
                if cancel_event.is_set(): return None
                try:
                    kwargs = {"timeInForce": "GTC"}
                    if is_post_only:
                        kwargs["postOnly"] = True
                    
                    # Submit through the shared adapter interface.
                    # The adapter handles posSide, reduceOnly and tdMode.
                    new_oid = await adapter.place_limit_common(
                        real_symbol, 
                        side, 
                        qty, 
                        price, 
                        action=action, 
                        **kwargs
                    )
                    return new_oid
                except Exception as e:
                    # Retry immediately after a Post-Only taker rejection.
                    if is_post_only_rejection(e, context="wick"):
                        pass 
                    else:
                        dlog(f"WICK-{task_id[-6:]}", log_message('strategies_wick.wick_place_limit_order_01', f"{e}"))
                        await asyncio.sleep(0.5)
                    
                    retry += 1
                    if retry % 3 == 0: await asyncio.sleep(1)
            return None

        def wick_publish_phase1_fill(key, quantity, average):
            if quantity <= 0:
                return
            stats = tasks_db[task_id]['realtime_stats']
            prefix = key.lower()
            reported_key = f'{prefix}_reported_fill_qty'
            priced_qty_key = f'{prefix}_priced_fill_qty'
            priced_value_key = f'{prefix}_priced_fill_value'
            stats[reported_key] = max(quantity, stats.get(reported_key, 0.0))
            stats.setdefault(priced_qty_key, 0.0)
            if average > 0 and quantity >= stats.get(priced_qty_key, 0.0):
                stats.update({priced_qty_key: quantity, priced_value_key: quantity * average})

        async def wick_fetch_order_snapshot(order_id):
            snapshot = {'status': 'unknown', 'filled': 0.0, 'filled_coin': 0.0, 'average': 0.0, 'execution_identity': ''}
            res = None
            try:
                if hasattr(adapter, 'fetch_order'):
                    res = await adapter.fetch_order(order_id, real_symbol)
                else:
                    res = await adapter.client.fetch_order(order_id, real_symbol)
            except Exception:
                res = None

            if isinstance(res, dict):
                snapshot['status'] = str(res.get('status') or snapshot['status']).lower()
                snapshot['filled'] = payload_filled_driver(res)
                snapshot['filled_coin'] = wick_payload_filled_coin(res, contract_size)
                snapshot['average'] = float(res.get('average') or 0.0)
                snapshot['execution_identity'] = extract_execution_identity(res)

            raw_status = str(snapshot.get('status') or '').strip().lower()
            need_status_fallback = raw_status in {'', 'unknown'}
            if (snapshot['average'] <= 0 or snapshot['filled'] <= 0) and (
                raw_status in {'closed', 'filled', 'completed', 'executed', 'canceled', 'cancelled', 'expired'}
                or snapshot['filled'] > 0
                or snapshot['average'] > 0
            ):
                need_status_fallback = True

            if need_status_fallback and hasattr(adapter, 'get_order_status'):
                try:
                    status_data = await adapter.get_order_status(real_symbol, order_id)
                except Exception:
                    status_data = None
                if isinstance(status_data, dict):
                    status = str(status_data.get('status') or '').strip().upper()
                    if status in {'FILLED', 'CLOSED', 'EXECUTED', 'COMPLETED'}:
                        snapshot['status'] = 'closed'
                    elif status in {'CANCELLED', 'CANCELED', 'EXPIRED'}:
                        snapshot['status'] = 'canceled'
                    elif status in {'FAILED', 'REJECTED'}:
                        snapshot['status'] = 'rejected'
                    elif status:
                        snapshot['status'] = status.lower()

                    status_filled = payload_filled_driver(status_data)
                    if status_filled > 0 and status_filled > snapshot['filled']:
                        snapshot['filled'] = status_filled
                    status_filled_coin = wick_payload_filled_coin(status_data, contract_size)
                    status_avg = float(status_data.get('avg_price') or status_data.get('average') or 0.0)
                    snapshot['filled_coin'], snapshot['average'] = merge_fill_evidence(
                        snapshot['filled_coin'], snapshot['average'], status_filled_coin, status_avg,
                    )
                    snapshot['execution_identity'] = (
                        extract_execution_identity(status_data)
                        or snapshot.get('execution_identity')
                        or ''
                    )

            terminal = str(snapshot['status']).lower()
            quantity = snapshot['filled_coin']
            for key, state in ctx.items():
                if state['phase'] == 1 and str(state.get('oid')) == str(order_id):
                    wick_publish_phase1_fill(key, quantity, snapshot['average'])
            if (terminal in {'closed', 'filled', 'completed', 'executed'} or (terminal in WICK_TERMINAL and quantity > 0)) and fill_is_missing(quantity, snapshot['average']):
                for key, state in ctx.items():
                    if str(state.get('oid')) != str(order_id):
                        continue
                    phase = state['phase']
                    prefix = 'rb_' if phase == 2 else ''
                    state[f'{prefix}filled_qty'] = quantity
                    state[f'{prefix}avg_price'] = snapshot['average']
                    wick_record_child_step(key, phase, quantity,
                        state.get('rb_target_qty' if phase == 2 else 'p1_target_qty', 0), 'NONE',
                        avg_price=snapshot['average'], order_price=wick_get_order_price(state, order_id))
                    state['oid'] = None
                raise FillEvidenceError(order_id, quantity, snapshot['average'])
            return snapshot

        async def wick_cancel_confirmed(key):
            state = ctx[key]
            order_id = state['oid']
            snapshot = await confirm_order_cancel(
                lambda: wick_fetch_order_snapshot(order_id),
                lambda: adapter.cancel_order(real_symbol, order_id),
                lambda row: str(row.get('status', '')).lower() in WICK_TERMINAL,
            )
            if snapshot is None:
                dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_cancel_confirmed_01', f"{order_id}"))
                return False
            # Account with the confirmed snapshot to prevent cancel/fill races from resubmitting the original quantity.
            await wick_probe_order_transition(key, 0, snapshot=snapshot)
            if state['oid'] == order_id and wick_payload_filled_coin(snapshot, contract_size) == 0:
                wick_forget_order_price(state, order_id)
                state['oid'] = None
                state['last_qty'] = 0.0
            return state['oid'] is None

        # Process one execution path.
        async def wick_process_path(key, curr_p, rsi_val):
            cfg = path_config[key]
            state = ctx[key]
            
            # Phase 1: inspect order status before falling through to the next phase.
            if state['phase'] == 1 and state['oid']:
                try:
                    res = await wick_fetch_order_snapshot(state['oid'])
                    st = str(res.get('status', '')).lower()
                    if st not in WICK_TERMINAL | {'open', 'new', 'partially_filled'}:
                        return
                    filled = wick_payload_filled_coin(res, contract_size)
                    
                    # Debug order status.
                    dlog(f"WICK-{task_id[-6:]}_{key}", log_message(
                        'strategies_wick.wick_process_path_17',
                        f"{state['oid']}",
                        f"{st}",
                        f"{filled}",
                    ))
                    
                    if filled > 0 and st in WICK_TERMINAL:
                        order_id = state['oid']
                        target_qty = float(state.get('last_qty', 0.0) or state.get('p1_target_qty', 0.0) or 0.0)
                        order_price = wick_get_order_price(state, order_id)
                        state['filled_qty'] = filled
                        state['p1_target_qty'] = target_qty
                        state['p1_order_price'] = order_price
                        state['avg_price'] = float(res.get('average') or 0.0)
                        wick_record_child_step(
                            key,
                            1,
                            state['filled_qty'],
                            target_qty,
                            wick_classify_child_step(state['filled_qty'], target_qty),
                            avg_price=state['avg_price'],
                            order_price=order_price,
                            execution_identity=res.get('execution_identity'),
                        )
                        state['oid'] = None
                        state['last_qty'] = 0.0
                        state['phase'] = 2
                        dlog(f"WICK-{task_id[-6:]}_{key}", log_message(
                            'strategies_wick.wick_process_path_16',
                            f"{state['filled_qty']}",
                            f"{state['avg_price']}",
                        ))
                        wick_log_status(f"Phase1 Done")
                        # Continue directly into the next phase.
                    
                    elif st in WICK_TERMINAL and filled == 0:
                        dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_process_path_15'))
                        wick_forget_order_price(state, state['oid'])
                        state['oid'] = None
                        state['last_qty'] = 0.0
                except FillEvidenceError:
                    raise
                except Exception as e:
                    dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_process_path_14', f"{e}"))
                    return

            # Phase 1: place or amend wick orders only while this phase remains active.
            if state['phase'] == 1:
                # 2. RSI filter
                rsi_ok = True
                if cfg['rsi_tf'] != 'NONE' and cfg['rsi_val'] > 0:
                    if rsi_val is None: rsi_ok = False # Data not ready
                    else:
                        if scenario == 'DIP': # Falling price: oversold long entry, RSI <= threshold
                            rsi_ok = (rsi_val <= cfg['rsi_val'])
                        else: # Rising price: overbought short entry, RSI >= threshold
                            rsi_ok = (rsi_val >= cfg['rsi_val'])

                # 3. Calculate this round's target order price for the order-price filter.
                target_p = 0.0
                side = ''
                if scenario == 'DIP':
                    target_p = wick_calc_phase1_target(curr_p)
                    side = 'BUY'
                else:
                    target_p = wick_calc_phase1_target(curr_p)
                    side = 'SELL'
                target_p = adjust_price(target_p, tick_size)

                # 4. Price requirement filter
                price_req_ok = True
                price_req_basis_price = curr_p if price_req_basis == 'CHECK_PRICE' else target_p
                if price_req_value is not None:
                    if price_req_condition == '>=':
                        price_req_ok = price_req_basis_price >= price_req_value
                    else:
                        price_req_ok = price_req_basis_price <= price_req_value

                # 5. If any filter fails, cancel existing orders and skip placement or amendment.
                if not (rsi_ok and price_req_ok):
                    reasons = []
                    if not rsi_ok:
                        rsi_op = '<=' if scenario == 'DIP' else '>='
                        current_rsi = 'N/A' if rsi_val is None else f"{rsi_val}"
                        reasons.append(fi18n('ui.backend.text.wick_wick_process_path_005', {'p0': str(current_rsi), 'p1': str(rsi_op), 'p2': str(cfg['rsi_val'])}))
                    if not price_req_ok:
                        basis_price_text = f"{price_req_basis_price:.10f}".rstrip('0').rstrip('.')
                        reasons.append(
                            fi18n('ui.backend.text.wick_wick_process_path_006', {'p0': str(price_req_basis_label), 'p1': str(basis_price_text), 'p2': str(price_req_condition), 'p3': str(price_req_value)})
                        )
                    msg = fi18n('ui.backend.text.wick_wick_process_path_007', {'p0': str(key), 'p1': str(fi18n('ui.backend.text.module_plan_summarize_tray_update_actions_001').join(reasons))})
                    if state['oid']:
                        if await wick_cancel_confirmed(key):
                            msg += fi18n('ui.backend.text.wick_wick_process_path_008')
                    return msg

                filter_msg = fi18n('ui.backend.text.wick_wick_process_path_009', {'p0': str(key), 'p1': str(price_req_basis_label)})
                
                # S1: close a wick position; S2: open a wick position.
                action = 'CLOSE' if key == 'S1' else 'OPEN'
                
                # 6. Place or amend the order.
                if state['oid']:
                    # Use native amendment instead of cancel-and-replace.
                    qty = await wick_get_driver_qty(cfg['amount'], target_p, action)
                    if qty > 0:
                        if (
                            state['last_p'] > 0
                            and state['last_qty'] > 0
                            and wick_is_same_value(state['last_p'], target_p)
                            and wick_is_same_value(state['last_qty'], qty)
                        ):
                            dlog(f"WICK-{task_id[-6:]}_{key}", log_message(
                                'strategies_wick.wick_process_path_13',
                                f"{qty}",
                                f"{target_p}",
                            ))
                            return filter_msg
                        if not hasattr(adapter, 'edit_order'):
                            dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_process_path_12'))
                            if not await wick_cancel_confirmed(key) or state['phase'] != 1:
                                return filter_msg
                        try:
                            if state['oid']:
                                old_order_id = state['oid']
                                new_id, _ = await adapter.edit_order(
                                    real_symbol,
                                    old_order_id,
                                    side,
                                    qty,
                                    target_p
                                )
                                state['oid'] = new_id  # Update the order ID; some exchanges replace it on amendment.
                                wick_replace_order_price(state, old_order_id, new_id, target_p)
                                state['last_p'] = target_p
                                state['last_qty'] = qty
                                state['p1_target_qty'] = qty
                                dlog(f"WICK-{task_id[-6:]}_{key}", log_message(
                                    'strategies_wick.wick_process_path_11',
                                    f"{qty}",
                                    f"{target_p}",
                                ))
                                return filter_msg
                        except Exception as e:
                            if state['oid']:
                                if wick_is_noop_edit_error(e):
                                    state['last_p'] = target_p
                                    state['last_qty'] = qty
                                    state['p1_target_qty'] = qty
                                    dlog(f"WICK-{task_id[-6:]}_{key}", log_message(
                                        'strategies_wick.wick_process_path_10',
                                        f"{qty}",
                                        f"{target_p}",
                                    ))
                                    return filter_msg
                                dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_process_path_09', f"{e}"))
                                if not await wick_cancel_confirmed(key) or state['phase'] != 1:
                                    return filter_msg
                
                # Debug order placement.
                dlog(f"WICK-{task_id[-6:]}_{key}", log_message(
                    'strategies_wick.wick_process_path_08',
                    f"{state['oid']}",
                    f"{(log_message('strategies_wick.wick_process_path_19') if state['oid'] else log_message('strategies_wick.wick_process_path_18'))}",
                ))
                
                qty = await wick_get_driver_qty(cfg['amount'], target_p, action)
                dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_process_path_07', f"{qty}"))
                
                if qty > 0:
                    new_id = await wick_place_limit_order(target_p, qty, side, action, is_post_only=True)
                    dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_process_path_06', f"{new_id}"))
                    if new_id:
                        state['oid'] = new_id
                        state['last_p'] = target_p
                        state['last_qty'] = qty
                        state['p1_target_qty'] = qty
                        wick_remember_order_price(state, new_id, target_p)
                        dlog(f"WICK-{task_id[-6:]}_{key}", log_message(
                            'strategies_wick.wick_process_path_05',
                            f"{qty}",
                            f"{target_p}",
                            f"{new_id}",
                        ))
                    else:
                        dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_process_path_04'))
                else:
                    dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_process_path_03'))
                
                return filter_msg

            # Phase 2: rebound or retracement order
            if state['phase'] == 2:
                # Finish this path if its rebound step is disabled.
                if not cfg['rb_enable']:
                    state['phase'] = 3 # Done
                    return
                
                # An existing rebound order is active.
                if state['oid']:
                    try:
                        res = await wick_fetch_order_snapshot(state['oid'])
                        rb_status = str(res.get('status', '')).lower()
                        rb_filled = wick_payload_filled_coin(res, contract_size)
                        if rb_filled > 0 and rb_status in ['closed', 'canceled']:
                            order_price = wick_get_order_price(state, state['oid'])
                            state['rb_filled_qty'] = rb_filled if rb_filled > 0 else state.get('rb_filled_qty', 0.0)
                            state['rb_avg_price'] = float(res.get('average') or 0.0)
                            state['rb_order_price'] = order_price
                            wick_record_child_step(
                                key,
                                2,
                                state['rb_filled_qty'],
                                float(state.get('rb_target_qty', 0.0) or 0.0),
                                wick_classify_child_step(state['rb_filled_qty'], float(state.get('rb_target_qty', 0.0) or 0.0)),
                                avg_price=state['rb_avg_price'],
                                order_price=order_price,
                                execution_identity=res.get('execution_identity'),
                            )
                            state['phase'] = 3
                            state['oid'] = None
                            dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_process_path_02'))
                            wick_log_status("All Done") # Completion log
                    except FillEvidenceError:
                        raise
                    except Exception:
                        pass
                    return

                # Calculate rebound order price.
                base_p = state['avg_price']
                rebound = cfg['rb_ratio']
                target_p = 0.0
                side = ''
                action = ''
                
                # DIP long fill: sell on rebound.
                # PUMP short fill: buy on retracement.
                if scenario == 'DIP':
                    # Place a sell order above the market.
                    target_p = base_p * (1 + rebound)
                    side = 'SELL'
                else:
                    # Place a buy order below the market.
                    target_p = base_p * (1 - rebound)
                    side = 'BUY'
                
                target_p = adjust_price(target_p, tick_size)
                
                # S1 (Wick Exit) -> S1 Rebound (Re-Open)
                # S2 (Wick Entry) -> S2 Rebound (Exit)
                action = 'OPEN' if key == 'S1' else 'CLOSE'
                
                # Submit the user-configured rebound quantity (rb_amount).
                # Do not force the Phase 1 filled quantity.
                qty_driver = await wick_get_driver_qty(cfg['rb_amount'], target_p, action)
                    
                if qty_driver <= 0:
                    wick_record_child_step(key, 2, 0.0, 0.0, 'NONE')
                    state['phase'] = 3
                    return

                dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_process_path_01', f"{qty_driver}", f"{target_p}"))
                
                new_id = await wick_place_limit_order(target_p, qty_driver, side, action, is_post_only=False)
                if new_id:
                    state['oid'] = new_id
                    state['rb_target_qty'] = qty_driver
                    wick_remember_order_price(state, new_id, target_p)
                    wick_log_status("Rebound Order") # Log rebound placement.
                else:
                    # The outer loop handles placement retries.
                    pass

        # Poll status independently of the repricing interval to advance phases immediately after fills.
        async def wick_probe_order_transition(key, curr_p, *, snapshot=None):
            state = ctx[key]
            moved = False

            # Detect Phase 1 fills.
            if state['phase'] == 1 and state['oid']:
                try:
                    res = snapshot if snapshot is not None else await wick_fetch_order_snapshot(state['oid'])
                    st = str(res.get('status', '')).lower()
                    filled = wick_payload_filled_coin(res, contract_size)
                    if snapshot is not None:
                        wick_publish_phase1_fill(key, filled, float(res.get('average') or 0.0))

                    if filled > 0 and st in WICK_TERMINAL:
                        order_id = state['oid']
                        target_qty = float(state.get('last_qty', 0.0) or state.get('p1_target_qty', 0.0) or 0.0)
                        order_price = wick_get_order_price(state, order_id)
                        state['filled_qty'] = filled
                        state['p1_target_qty'] = target_qty
                        state['p1_order_price'] = order_price
                        state['avg_price'] = float(res.get('average') or 0.0)
                        wick_record_child_step(
                            key,
                            1,
                            state['filled_qty'],
                            target_qty,
                            wick_classify_child_step(state['filled_qty'], target_qty),
                            avg_price=state['avg_price'],
                            order_price=order_price,
                            execution_identity=res.get('execution_identity'),
                        )
                        state['oid'] = None
                        state['phase'] = 2
                        moved = True
                        dlog(
                            f"WICK-{task_id[-6:]}_{key}",
                            log_message(
                                'strategies_wick.wick_probe_order_transition_02',
                                f"{state['filled_qty']}",
                                f"{state['avg_price']}",
                            ),
                        )
                    elif st in WICK_TERMINAL and filled == 0:
                        wick_forget_order_price(state, state['oid'])
                        state['oid'] = None
                except FillEvidenceError:
                    raise
                except Exception:
                    # Polling errors must not interrupt the main loop.
                    pass

            # Detect Phase 2 completion independently of the repricing interval.
            if state['phase'] == 2 and state['oid']:
                try:
                    res = snapshot if snapshot is not None else await wick_fetch_order_snapshot(state['oid'])
                    st = str(res.get('status', '')).lower()
                    rb_filled = wick_payload_filled_coin(res, contract_size)
                    if rb_filled > 0 and st in WICK_TERMINAL:
                        order_price = wick_get_order_price(state, state['oid'])
                        state['rb_filled_qty'] = rb_filled if rb_filled > 0 else state.get('rb_filled_qty', 0.0)
                        state['rb_avg_price'] = float(res.get('average') or 0.0)
                        state['rb_order_price'] = order_price
                        wick_record_child_step(
                            key,
                            2,
                            state['rb_filled_qty'],
                            float(state.get('rb_target_qty', 0.0) or 0.0),
                            wick_classify_child_step(state['rb_filled_qty'], float(state.get('rb_target_qty', 0.0) or 0.0)),
                            avg_price=state['rb_avg_price'],
                            order_price=order_price,
                            execution_identity=res.get('execution_identity'),
                        )
                        state['phase'] = 3
                        state['oid'] = None
                        moved = True
                        dlog(f"WICK-{task_id[-6:]}_{key}", log_message('strategies_wick.wick_probe_order_transition_01'))
                        wick_log_status("All Done")
                except FillEvidenceError:
                    raise
                except Exception:
                    pass

            return moved

        # ===========================
        # 4. Main loop
        # ===========================
        
        # Track RSI refresh with a separate timestamp.

        next_swim_ts = 0  # Run the first refresh immediately.

        last_rsi_update_ts = 0 # Last RSI refresh time
        last_interval_snapshot = None
        
        while not cancel_event.is_set():
            # 1. Fetch the live price every second.
            curr_p = await feed.get_price(exchange_id, full_symbol, task_id=task_id, market_type=market_type)
            tasks_db[task_id]['realtime_stats']['current_price'] = curr_p
            now = datetime.now().timestamp()
            
            # Control PENDING/RUNNING transitions.
            if curr_p > 0:
                if tasks_db[task_id]['status'] == 'PENDING':
                    tasks_db[task_id]['status'] = 'RUNNING'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.wick_running")
            else:
                # Force PENDING while prices are invalid.
                if tasks_db[task_id]['status'] == 'RUNNING':
                    tasks_db[task_id]['status'] = 'PENDING'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.waiting_market_data")
            
            # Update UI state synchronously after order amendments to prevent stale progress.
            def wick_sync_ui_stats():
                def wick_get_ui_target(key):
                    st = ctx[key]
                    if st['phase'] == 1:
                        if st['oid'] and st['last_p'] > 0: return st['last_p']
                        return wick_calc_phase1_target(curr_p)
                    if st['phase'] == 2:
                        base = st['avg_price']
                        rb = path_config[key]['rb_ratio']
                        return base * (1 + rb) if scenario == 'DIP' else base * (1 - rb)
                    return 0.0

                s1_filled_qty = float(ctx['S1'].get('filled_qty', 0.0) or 0.0)
                s1_filled_price = float(ctx['S1'].get('avg_price', 0.0) or 0.0)
                s2_filled_qty = float(ctx['S2'].get('filled_qty', 0.0) or 0.0)
                s2_filled_price = float(ctx['S2'].get('avg_price', 0.0) or 0.0)
                s1_rb_filled_qty = float(ctx['S1'].get('rb_filled_qty', 0.0) or 0.0)
                s1_rb_filled_price = float(ctx['S1'].get('rb_avg_price', 0.0) or 0.0)
                s2_rb_filled_qty = float(ctx['S2'].get('rb_filled_qty', 0.0) or 0.0)
                s2_rb_filled_price = float(ctx['S2'].get('rb_avg_price', 0.0) or 0.0)

                # Wick path semantics
                # S1: Phase1=CLOSE, Phase2=OPEN
                # S2: Phase1=OPEN,  Phase2=CLOSE
                close_filled_qty = s1_filled_qty + s2_rb_filled_qty
                close_filled_value = (s1_filled_qty * s1_filled_price) + (s2_rb_filled_qty * s2_rb_filled_price)
                close_avg_price = (close_filled_value / close_filled_qty) if close_filled_qty > 0 else 0.0

                # Expose summary fields for shared progress, plan statistics and recovery.
                if close_filled_qty > 0:
                    summary_filled_qty = close_filled_qty
                    summary_filled_price = close_avg_price
                elif s2_filled_qty > 0:
                    summary_filled_qty = s2_filled_qty
                    summary_filled_price = s2_filled_price
                else:
                    summary_filled_qty = s1_filled_qty
                    summary_filled_price = s1_filled_price

                tasks_db[task_id]['realtime_stats'].update({
                    's1_target': wick_get_ui_target('S1'),
                    's2_target': wick_get_ui_target('S2'),
                    's1_has_order': bool(ctx['S1']['oid']),
                    's2_has_order': bool(ctx['S2']['oid']),
                    's1_phase': ctx['S1']['phase'],
                    's2_phase': ctx['S2']['phase'],
                    'phase1_all_done': wick_is_phase1_all_done(),
                    'filled_qty': summary_filled_qty,
                    'filled_price': summary_filled_price,
                    's1_filled_qty': s1_filled_qty,
                    's1_filled_price': s1_filled_price,
                    's2_filled_qty': s2_filled_qty,
                    's2_filled_price': s2_filled_price,
                    's1_rb_filled_qty': s1_rb_filled_qty,
                    's1_rb_filled_price': s1_rb_filled_price,
                    's2_rb_filled_qty': s2_rb_filled_qty,
                    's2_rb_filled_price': s2_rb_filled_price,
                    'close_filled_qty': close_filled_qty,
                    'close_avg_price': close_avg_price,
                    's1_progress_steps': wick_build_progress_steps('S1'),
                    's2_progress_steps': wick_build_progress_steps('S2'),
                })

                def wick_get_msg(key):
                    if not path_config[key]['enable']: return "DISABLED"
                    p = ctx[key]['phase']
                    if p == 1: return "SWIMMING"
                    if p == 2: return "REBOUND_ORDER"
                    return "DONE" if p == 3 else ""

                tasks_db[task_id]['realtime_stats']['msg_s1'] = wick_get_msg('S1')
                tasks_db[task_id]['realtime_stats']['msg_s2'] = wick_get_msg('S2')

            # Synchronize state after price changes.
            wick_sync_ui_stats()
            
            if curr_p <= 0:
                await asyncio.sleep(1); continue

            # A. Maintain RSI independently of the repricing interval.
            # Refresh candles and RSI every three seconds regardless of the repricing interval.
            if now - last_rsi_update_ts > 3.0:
                last_rsi_update_ts = now
                
                # Refresh S1 RSI only in Phase 1.
                if path_config['S1']['enable'] and ctx['S1']['phase'] == 1:
                    if path_config['S1']['rsi_tf'] != 'NONE':
                        try:
                            val = await wick_update_rsi(path_config['S1']['rsi_tf'])
                            tasks_db[task_id]['realtime_stats']['rsi_s1'] = val
                        except: pass
                
                # Refresh S2 RSI only in Phase 1.
                if path_config['S2']['enable'] and ctx['S2']['phase'] == 1:
                    if path_config['S2']['rsi_tf'] != 'NONE':
                        try:
                            val = await wick_update_rsi(path_config['S2']['rsi_tf'])
                            tasks_db[task_id]['realtime_stats']['rsi_s2'] = val
                        except: pass

            # B. Poll order status independently of the repricing interval.
            force_run_now = False
            if path_config['S1']['enable'] and ctx['S1']['phase'] < 3:
                moved = await wick_probe_order_transition('S1', curr_p)
                force_run_now = force_run_now or moved
            if path_config['S2']['enable'] and ctx['S2']['phase'] < 3:
                moved = await wick_probe_order_transition('S2', curr_p)
                force_run_now = force_run_now or moved
            if force_run_now:
                # Process phase transitions immediately without waiting for another repricing window.
                next_swim_ts = 0

            phase1_all_done = wick_is_phase1_all_done()
            if phase1_all_done:
                # Stop the countdown when every enabled first step is complete.
                next_swim_ts = 0
                tasks_db[task_id]['realtime_stats']['next_swim_ts'] = 0

            # 2. Check the repricing window.
            if (not phase1_all_done) and now < next_swim_ts:
                await asyncio.sleep(1)
                continue
            
            # 3. Execute order placement and cancellation.
            # Read cached RSI here instead of awaiting update_rsi.
            
            # Process S1.
            msg_s1 = None
            if path_config['S1']['enable'] and ctx['S1']['phase'] < 3:
                # Read the latest RSI cache.
                current_rsi_s1 = tasks_db[task_id]['realtime_stats'].get('rsi_s1')
                msg_s1 = await wick_process_path('S1', curr_p, current_rsi_s1)
                
            # Process S2.
            msg_s2 = None
            if path_config['S2']['enable'] and ctx['S2']['phase'] < 3:
                # Read the latest RSI cache.
                current_rsi_s2 = tasks_db[task_id]['realtime_stats'].get('rsi_s2')
                msg_s2 = await wick_process_path('S2', curr_p, current_rsi_s2)

            # Synchronize UI and last_swim_ts immediately after repricing.
            current_ts = datetime.now().timestamp()
            if not phase1_all_done:
                tasks_db[task_id]['realtime_stats']['last_swim_ts'] = current_ts
            else:
                tasks_db[task_id]['realtime_stats']['last_swim_ts'] = 0
            wick_sync_ui_stats()
            
            # After first steps finish, log only state changes to avoid large repeated output.
            interval_snapshot = (
                ctx['S1']['phase'],
                bool(ctx['S1']['oid']),
                ctx['S2']['phase'],
                bool(ctx['S2']['oid']),
                str(msg_s1 or ''),
                str(msg_s2 or ''),
            )
            should_log_interval = (not phase1_all_done) or (interval_snapshot != last_interval_snapshot)
            if should_log_interval:
                extras = []
                if msg_s1: extras.append(msg_s1)
                if msg_s2: extras.append(msg_s2)
                wick_log_status("Interval Update", extra_msgs=extras)
                last_interval_snapshot = interval_snapshot
            
            # Check task completion.
            s1_done = not path_config['S1']['enable'] or ctx['S1']['phase'] == 3
            s2_done = not path_config['S2']['enable'] or ctx['S2']['phase'] == 3
            
            if s1_done and s2_done:
                rollup_state, banner = summarize_child_steps(tasks_db[task_id]['realtime_stats'].get('child_step_records'))
                if rollup_state == 'FULL':
                    tasks_db[task_id]['status'] = 'COMPLETED'
                else:
                    tasks_db[task_id]['status'] = 'PARTIAL'
                    tasks_db[task_id]['error'] = banner or tasks_db[task_id].get('error') or fi18n("ui.backend.text.partial_completed")
                break
            
            # Only the first phase needs the next-repricing countdown.
            if not phase1_all_done:
                next_swim_ts = current_ts + swim_interval
                tasks_db[task_id]['realtime_stats']['next_swim_ts'] = next_swim_ts
            else:
                next_swim_ts = 0
                tasks_db[task_id]['realtime_stats']['next_swim_ts'] = 0

            # Let the next loop check the schedule instead of sleeping for a full interval.
            await asyncio.sleep(0.5)

    except FillEvidenceError as e:
        e.fail_task(tasks_db[task_id])
    except Exception as e:
        traceback.print_exc()
        tasks_db[task_id]['status'] = 'FAILED'
        tasks_db[task_id]['error'] = str(e)
        
    finally:
        if heartbeat_task is not None:
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass
        dlog(f"WICK-{task_id[-6:]}", log_message('strategies_wick.run_02'))
        
        # Cancel only when adapter and real_symbol exist.
        if adapter and ctx:
            for key, state in ctx.items():
                if state.get('oid'):
                    active_order_id = state['oid']
                    try:
                        confirmed = await wick_cancel_confirmed(key)
                    except FillEvidenceError as e:
                        e.fail_task(tasks_db[task_id])
                        continue
                    if confirmed:
                        dlog(f"WICK-{task_id[-6:]}", log_message('strategies_wick.run_01', f"{key}", f"{active_order_id}"))
                    else:
                        tasks_db[task_id]['status'] = 'FAILED'
                        tasks_db[task_id]['error'] = fi18n("ui.backend.text.order_cancel_unconfirmed", {"order": str(active_order_id)})
                        tasks_db[task_id]['realtime_stats'][f'{key.lower()}_active_order_id'] = active_order_id
        
        await feed.unsubscribe(exchange_id, full_symbol)
        if adapter: await adapter.close_client()
        
