
import asyncio
from typing import Dict, Any
from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n


def _manual_entry_direction(side: Any, market_type: Any) -> str:
    normalized_side = str(side or "").strip().upper()
    normalized_market_type = str(market_type or "FUTURES").strip().upper()
    if normalized_market_type == "SPOT":
        return "BUY" if normalized_side != "SELL" else "SELL"
    if normalized_side == "SELL":
        return "OPEN_SHORT"
    return "OPEN_LONG"


async def run(task_id: str, tasks_db: Dict[str, Any], cancel_event: asyncio.Event, **kwargs):
    """
    Manual Entry Strategy: Just record the position parameters.
    Compatible with main.py run_strategy_wrapper interface.
    """
    try:
        log_id = f"MANUAL-{task_id}"
        # dlog(log_id, f"Started with params: {kwargs}")

        # 1. Extract params
        entry_price = float(kwargs.get('entry_price', 0))
        amount = float(kwargs.get('amount', 0))
        maker_taker = kwargs.get('maker_taker', 'MAKER')
        fee_currency = str(kwargs.get("quote_currency") or kwargs.get("quoteCurrency") or "").strip().upper()
        market_type = kwargs.get("marketType") or kwargs.get("market_type") or "FUTURES"
        side = kwargs.get("side") or kwargs.get("futuresSide") or "BUY"
        actual_direction = _manual_entry_direction(side, market_type)
        
        # 2. Update stats
        if 'realtime_stats' not in tasks_db[task_id]:
             tasks_db[task_id]['realtime_stats'] = {}

        tasks_db[task_id]['realtime_stats'].update({
            'filled_qty': amount,
            'real_filled': amount,
            'last_filled_qty': amount,
            'filled_price': entry_price,
            'avg_price': entry_price,
            'avg_fill_price': entry_price,
            'filled_avg_price': entry_price,
            'last_filled_price': entry_price,
            'filled_direction': actual_direction,
            'actual_filled_direction': actual_direction,
            'fee_currency': fee_currency,
            'fee': 0.0,
            'maker_taker': maker_taker
        })

        params = tasks_db[task_id].setdefault('params', {})
        params.setdefault('action', 'OPEN')
        params.setdefault('futuresAction', 'OPEN')
        params.setdefault('side', side)
        params.setdefault('futuresSide', side)
        params.setdefault('marketType', market_type)
        params.setdefault('market_type', market_type)

        # 3. Complete immediatey
        tasks_db[task_id]['status'] = 'COMPLETED'
        tasks_db[task_id]['progress'] = fi18n(
            "ui.backend.text.manual_entry_recorded",
            {"p0": amount, "p1": entry_price},
        )
        # dlog(log_id, f"Completed. Recorded: Qty={amount}, Price={entry_price}")

    except Exception as e:
        tasks_db[task_id]['status'] = 'FAILED'
        tasks_db[task_id]['error'] = str(e)
        dlog(f"MANUAL-{task_id}", f"Error: {e}", 'ERROR')
