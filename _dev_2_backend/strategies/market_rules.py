"""已派发任务提前建立共享规则引用，实际规则由统一存储提供。"""

from contextvars import ContextVar
from exchanges.contract_order_rules import get_contract_order_rules
from market_rules.store import owner_context, store
from market_rules.sources import prediction_rules
from market_rules.diagnostics import task_log_tag_context


_task_rules = ContextVar("task_market_rules", default=None)


def begin_task_market_rules(task_id, source_name):
    from exchanges.utils import build_task_runtime_log_tag
    return (_task_rules.set({"prepared": {}}), owner_context.set(f"TASK:{task_id}"),
            task_log_tag_context.set(build_task_runtime_log_tag(source_name, task_id)))


def end_task_market_rules(token):
    store.release(owner_context.get())
    _task_rules.reset(token[0])
    owner_context.reset(token[1])
    task_log_tag_context.reset(token[2])


async def get_task_market_info(adapter, symbol, *, account_name=None):
    if getattr(adapter, "uses_contract_order_quantity", False) is True:
        return await get_contract_order_rules(adapter, symbol)
    return await adapter.get_market_info(symbol)


async def prepare_exchange_market_rules(task_id, task, params):
    from exchanges.core.symbol_input import build_exchange_symbol_input
    from exchanges.utils import get_exchange_adapter

    market_type = params["marketType"]
    symbol = build_exchange_symbol_input(
        params["exchange"], params["symbol"], params["quote_currency"],
        hyperliquid_dex_type=params.get("hyperliquid_dex_type"), market_type=market_type,
    )
    adapter = await get_exchange_adapter(params["exchange"], params["account"], market_type=market_type)
    adapter._public_market_rules = True
    try:
        task["market_rules"] = await get_task_market_info(adapter, symbol)
    finally:
        await adapter.close_client()


async def prepare_task_market_rules(module, task_id, task, params, cancel_event):
    """由交易分支声明准备方式，父级激活条件不阻挡规则准备。"""
    prepare = getattr(module, "prepare_market_rules", None)
    if prepare is None or cancel_event.is_set():
        return
    scope = _task_rules.get()
    if scope["prepared"].get(module.__name__) == params:
        return
    await prepare(task_id, task, params)
    scope["prepared"][module.__name__] = dict(params)


async def get_task_prediction_market_rules(provider, token_id, account_id):
    return await prediction_rules(provider, token_id, account_id)
