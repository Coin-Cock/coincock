"""清仓成交归集、终态判定与逐子订单历史数据。"""

from main_app.frontend_i18n import frontend_i18n, FRONTEND_I18N_TOKEN_RE
from main_modules.module_history_direction_codes import resolve_perp_direction, spot_direction
from exchanges.core.fill_progress import add_priced_execution, complete_fill_average


def failure_message(exc):
    message = str(exc)
    tokens = FRONTEND_I18N_TOKEN_RE.findall(message)
    if tokens:
        return " ".join(tokens)
    return frontend_i18n("strategy.strategy_closeall.child_order_error", {"type": type(exc).__name__})


def record_result(row, result):
    filled, _ = result
    if filled <= 0:
        return
    priced_qty, priced_value = add_priced_execution(row, result)
    row["filled"] += filled
    row["average"] = complete_fill_average(
        row["filled"], row.get("priced_fill_qty", 0.0), row.get("priced_fill_value", 0.0),
    )
    average = complete_fill_average(filled, priced_qty, priced_value)
    # 当前执行器允许返回逐笔成交，也允许只返回本次子单的已确认汇总。
    details = getattr(result, "fills", None)
    row["fills"].extend(details if details else [{
        "qty": filled, "avg_price": average,
        "execution_identity": getattr(result, "execution_identity", ""),
    }])


def finalize(task, cancelled):
    state = task["closeall_state"]
    rows = state["rows"]
    traded = any(row["filled"] > 0 for row in rows)
    if traded and rows and all(row.get("status") == "COMPLETED" for row in rows):
        status = "COMPLETED"
    elif traded:
        status = "PARTIAL"
    elif cancelled:
        status = "CANCELLED"
    else:
        status = "FAILED"
    task["status"] = status
    for row in rows:
        if row.get("status") not in {"COMPLETED", "PARTIAL", "FAILED", "EMPTY"}:
            row["status"] = "CANCELLED" if cancelled else "FAILED"
        if status in {"FAILED", "PARTIAL"} and row.get("status") != "COMPLETED" and not row.get("failure"):
            key = "child_cancelled" if cancelled else "child_empty" if row.get("status") == "EMPTY" else "child_incomplete"
            row["failure"] = frontend_i18n("strategy.strategy_closeall." + key)
    if status == "FAILED" and not state.get("failure"):
        state["failure"] = frontend_i18n("strategy.strategy_closeall.no_matching_positions" if not rows else "strategy.strategy_closeall.no_child_fills")
    return status


def history_stats(task):
    market = task["params"]["marketType"]
    fills = []
    for row in task["closeall_state"]["rows"]:
        side = "BUY" if row["direction"] == "SHORT" else "SELL"
        direction = spot_direction(side) if market == "SPOT" else resolve_perp_direction(action="CLOSE", side=side)
        instrument = f"{row['base']}{'/' if market == 'SPOT' else '-'}{row['quote']}"
        if row.get("dex"):
            instrument = f"{row['dex']}:{instrument}"
        for fill in row.get("fills", []):
            if float(fill["qty"]) > 0:
                fills.append({**fill, "instrument": instrument, "quote_currency": row["quote"], "direction": direction})
    return {"history_process_fills": fills}
