import asyncio
from typing import Any, Dict

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n


def _manual_exit_direction(side: Any, market_type: Any) -> str:
    normalized_side = str(side or "").strip().upper()
    normalized_market_type = str(market_type or "FUTURES").strip().upper()
    if normalized_market_type == "SPOT":
        return "SELL" if normalized_side != "BUY" else "BUY"
    if normalized_side == "BUY":
        return "CLOSE_SHORT"
    return "CLOSE_LONG"


async def run(task_id: str, tasks_db: Dict[str, Any], cancel_event: asyncio.Event, **kwargs):
    """
    Manual Exit Strategy: records a manual close fill immediately.
    Compatible with main.py run_strategy_wrapper interface.
    """
    try:
        log_id = f"MANUAL_EXIT-{task_id}"
        task = tasks_db[task_id]

        exit_price_raw = kwargs.get("exit_price", kwargs.get("entry_price", 0))
        exit_price = float(exit_price_raw or 0)
        amount = float(kwargs.get("amount", 0) or 0)
        maker_taker = kwargs.get("maker_taker", "MAKER")
        fee_currency = str(kwargs.get("quote_currency") or kwargs.get("quoteCurrency") or "").strip().upper()
        market_type = kwargs.get("marketType") or kwargs.get("market_type") or "FUTURES"
        side = kwargs.get("side") or kwargs.get("futuresSide") or "SELL"
        actual_direction = _manual_exit_direction(side, market_type)

        if "realtime_stats" not in task:
            task["realtime_stats"] = {}

        task["realtime_stats"].update(
            {
                "filled_qty": amount,
                "real_filled": amount,
                "last_filled_qty": amount,
                "filled_price": exit_price,
                "avg_price": exit_price,
                "avg_fill_price": exit_price,
                "filled_avg_price": exit_price,
                "last_filled_price": exit_price,
                "filled_direction": actual_direction,
                "actual_filled_direction": actual_direction,
                "fee_currency": fee_currency,
                "fee": 0.0,
                "maker_taker": maker_taker,
            }
        )

        params = task.setdefault("params", {})
        params.setdefault("action", "CLOSE")
        params.setdefault("futuresAction", "CLOSE")
        if not params.get("side"):
            if side:
                params["side"] = side
        params.setdefault("futuresSide", side)
        params.setdefault("marketType", market_type)
        params.setdefault("market_type", market_type)

        task["status"] = "COMPLETED"
        task["progress"] = fi18n(
            "ui.backend.text.manual_exit_recorded",
            {"p0": amount, "p1": exit_price},
        )

    except Exception as e:
        tasks_db[task_id]["status"] = "FAILED"
        tasks_db[task_id]["error"] = str(e)
        dlog(log_id if "log_id" in locals() else f"MANUAL_EXIT-{task_id}", f"Error: {e}", "ERROR")
