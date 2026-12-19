"""预测市场条件单：后端确定触发方向，再复用预测市场委托的监控与执行。"""

import asyncio
import math

from main_app.frontend_i18n import frontend_i18n as fi18n
from strategies import pm_limit
from strategies.pm_shared import (
    pm_fetch_reference_price,
    pm_get_activation_price_type,
    pm_mark_task_failed,
    pm_prepare_context,
    pm_prepare_market_rules as prepare_market_rules,
    pm_to_float,
)


def prepare_cond_execution(params, provider_id, reference_price):
    trigger_price = pm_to_float(params.get("triggerPrice"), 0.0)
    if not math.isfinite(trigger_price) or not 0 < trigger_price < 1:
        raise ValueError(fi18n("ui.backend.text.trigger_price_invalid"))
    if not math.isfinite(reference_price) or reference_price <= 0:
        raise ValueError(fi18n("ui.backend.text.cond_reference_price_unavailable"))
    order_type = str(params.get("orderType") or "").upper()
    if order_type not in {"MARKET", "LIMIT"}:
        raise ValueError(fi18n("ui.backend.text.pm_limit_price_required"))
    limit_price = pm_to_float(params.get("orderPrice"), 0.0)
    if order_type == "LIMIT" and (not math.isfinite(limit_price) or not 0 < limit_price < 1):
        raise ValueError(fi18n("ui.backend.text.pm_limit_price_required"))
    validity = str(params.get("timeInForce") or "GTC").upper()
    allowed = {"GTC", "IOC", "ALO"} if provider_id == "hyperliquid" else {"GTC", "GTC_PO", "FOK", "FAK"}
    if order_type == "LIMIT" and validity not in allowed:
        raise ValueError(fi18n("ui.backend.text.cond_pm_validity_unsupported"))
    return {
        **params,
        "instant": False,
        "executionVenue": "LOCAL",
        "triggerCondition": "<=" if trigger_price < reference_price else ">=",
        "limitExecutionMode": order_type,
        "limitPrice": limit_price if order_type == "LIMIT" else None,
        "validityType": validity if order_type == "LIMIT" else ("IOC" if provider_id == "hyperliquid" else "FAK"),
        "postOnly": order_type == "LIMIT" and validity in {"GTC_PO", "ALO"},
    }


async def run(task_id, tasks_db, cancel_event, global_cancel_map, adapter_cache, position_cache, **params):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict) or cancel_event.is_set():
        return
    try:
        ctx = await asyncio.to_thread(
            pm_prepare_context, task_id, task, params, context_label="PM_COND",
        )
        price_type = pm_get_activation_price_type(params)
        snapshot = await pm_fetch_reference_price(
            event_identifier=ctx.token_id,
            provider_id=ctx.provider.provider_id,
            account=ctx.account_id or "",
            outcome_side=ctx.outcome_side,
            price_type=price_type,
            scene="PM_COND_TRIGGER_DIRECTION",
            context_label="PM_COND",
        )
        execution_params = prepare_cond_execution(
            params, ctx.provider.provider_id, pm_to_float(snapshot.get("reference_price"), 0.0),
        )
        task.setdefault("params", {}).update(execution_params)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        pm_mark_task_failed(task, exc, log_tag=f"PM-COND-{task_id[-6:]}")
        return
    if cancel_event.is_set():
        return
    await pm_limit.run(
        task_id, tasks_db, cancel_event, global_cancel_map, adapter_cache, position_cache,
        **execution_params,
    )
