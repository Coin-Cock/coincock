"""Bind main_modules runtime dependencies."""

import os
from typing import Any, Awaitable, Callable

from exchanges.core.symbol_input import build_position_cache_bucket_key
from exchanges.utils import get_exchange_adapter
from main_app import state
from main_app.lifecycle import shutdown_monitor_services
from main_modules import (
    module_api_accounts,
    module_order_runtime,
    module_plan,
    module_plan_draft,
    module_position,
    module_position_stats,
    module_prediction_market_runtime,
    module_runtime,
    module_strategy,
    module_subscription_data,
    module_task,
)
from market_feed import feed
from strategies.alert_modules.position_quantity_data import is_position_quantity_alert
from predictionMarkets.feed_manager import prediction_market_feed


PM_RUNTIME_STRATEGY_NAMES = {
    "pm_limit",
    "pm_alert",
    "pm_break_even",
    "pm_chase",
    "pm_trail",
    "pm_btd",
    "pm_twap",
    "pm_twbp",
    "pm_signal",
    "pm_wick",
}
PM_RUNTIME_BASE_STRATEGY_NAMES = {
    "alert",
    "break_even",
    "chase",
    "limit",
    "limit_in_exchange",
    "trail",
    "btd",
    "twap",
    "twbp",
    "signal",
    "wick",
}
PM_RUNTIME_STRATEGY_NAME_MAP = {
    "alert": "pm_alert",
    "break_even": "pm_break_even",
    "chase": "pm_chase",
    "limit": "pm_limit",
    "limit_in_exchange": "pm_limit",
    "trail": "pm_trail",
    "btd": "pm_btd",
    "twap": "pm_twap",
    "twbp": "pm_twbp",
    "signal": "pm_signal",
    "wick": "pm_wick",
}


def _resolve_runtime_strategy_name(task: dict[str, Any]) -> str:
    strategy_name = str(task.get("strategy_name") or "").strip().lower()
    task_params = task.get("params") if isinstance(task.get("params"), dict) else {}
    alert_mode = str(task_params.get("alertMode") or task_params.get("alert_mode") or "").strip().upper()
    if is_position_quantity_alert(strategy_name, task_params):
        return "alert"
    from strategies.alert_modules.webhook import uses_native_event_runtime
    if uses_native_event_runtime(strategy_name, task_params):
        return "alert"
    if strategy_name == "alert" and alert_mode == "SOCIAL_MEDIA":
        return "sm_alert"
    market_type = str(task_params.get("marketType") or task_params.get("market_type") or "").strip().upper()
    if market_type == "PM" and strategy_name in PM_RUNTIME_BASE_STRATEGY_NAMES:
        return PM_RUNTIME_STRATEGY_NAME_MAP.get(strategy_name, strategy_name)
    return strategy_name


async def _notify_feed_intent_changed(task_id: str, source_mode: str, target_mode: str, scope: str):
    task = state.ACTIVE_TASKS.get(str(task_id or "").strip()) or {}
    runtime_strategy_name = _resolve_runtime_strategy_name(task)
    if runtime_strategy_name in PM_RUNTIME_STRATEGY_NAMES:
        try:
            await prediction_market_feed.notify_task_intent_changed(
                task_id,
                source_mode,
                target_mode,
                scope_tag=scope,
            )
            return True, "ok"
        except Exception as exc:
            return False, str(exc)
    return await feed.notify_task_intent_changed(task_id, source_mode, target_mode, scope_tag=scope)


async def _resolve_task_actual_source(task_id: str):
    task = state.ACTIVE_TASKS.get(str(task_id or "").strip()) or {}
    runtime_strategy_name = _resolve_runtime_strategy_name(task)
    if runtime_strategy_name in PM_RUNTIME_STRATEGY_NAMES:
        return await prediction_market_feed.resolve_task_actual_source(task_id)
    return await feed.resolve_task_actual_source(task_id)


def resolve_bucket_activation_checker():
    checker = getattr(module_position, "is_bucket_activation_enabled", None)
    if callable(checker):
        return checker

    def _fallback(exchange: str, account: str, market_type: str) -> bool:
        cache_key = build_position_cache_bucket_key(exchange, account, market_type)
        if not cache_key:
            return True
        bucket_state = state.POSITION_CLIENT_STATES.get(cache_key, {})
        return bool(bucket_state.get("activation_enabled", True))

    return _fallback


def bind_main_module_runtime(
    *,
    update_account_cache_cb: Callable[..., Awaitable[Any]],
):
    api_keys = module_api_accounts.managed_api_keys_reference()
    module_position.set_runtime(
        position_cache=state.POSITION_CACHE,
        cached_adapters=state.CACHED_ADAPTERS,
        position_client_states=state.POSITION_CLIENT_STATES,
        api_keys=api_keys,
        get_exchange_adapter_cb=get_exchange_adapter,
        get_system_shutdown_flag_cb=state.get_system_shutdown_flag,
    )
    module_position_stats.set_runtime(
        api_keys=api_keys,
        position_cache=state.POSITION_CACHE,
        feed_obj=feed,
        pm_feed_obj=prediction_market_feed,
        get_exchange_adapter_cb=get_exchange_adapter,
        is_bucket_activation_enabled_cb=resolve_bucket_activation_checker(),
        get_system_shutdown_flag_cb=state.get_system_shutdown_flag,
        build_pm_runtime_summary_cb=module_prediction_market_runtime.build_runtime_summary,
        build_order_runtime_summary_cb=module_order_runtime.build_runtime_summary,
    )
    module_order_runtime.set_runtime(
        order_cache=state.ORDER_CACHE,
        cached_adapters=state.ORDER_CACHED_ADAPTERS,
        order_client_states=state.ORDER_CLIENT_STATES,
        api_keys=api_keys,
        get_exchange_adapter_cb=get_exchange_adapter,
        get_system_shutdown_flag_cb=state.get_system_shutdown_flag,
    )
    module_prediction_market_runtime.set_runtime(
        get_system_shutdown_flag_cb=state.get_system_shutdown_flag,
    )
    module_runtime.set_runtime(
        active_tasks=state.ACTIVE_TASKS,
        cancellation_events=state.CANCELLATION_EVENTS,
        position_cache=state.POSITION_CACHE,
        cached_adapters=state.CACHED_ADAPTERS,
        api_keys=api_keys,
        get_exchange_adapter_cb=get_exchange_adapter,
        feed_obj=feed,
        get_system_shutdown_flag_cb=state.get_system_shutdown_flag,
        set_system_shutdown_flag_cb=state.set_system_shutdown_flag,
        watch_root_dir=os.path.dirname(os.path.dirname(__file__)),
        shutdown_monitor_services_cb=shutdown_monitor_services,
    )
    module_plan.set_runtime(
        active_tasks=state.ACTIVE_TASKS,
        cancellation_events=state.CANCELLATION_EVENTS,
        run_strategy_wrapper_cb=module_strategy.run_strategy_wrapper,
        notify_feed_intent_changed_cb=_notify_feed_intent_changed,
    )
    module_plan_draft.set_runtime(
        active_tasks=state.ACTIVE_TASKS,
        cancellation_events=state.CANCELLATION_EVENTS,
        run_strategy_wrapper_cb=module_strategy.run_strategy_wrapper,
    )
    module_strategy.set_runtime(
        active_tasks=state.ACTIVE_TASKS,
        cancellation_events=state.CANCELLATION_EVENTS,
        position_cache=state.POSITION_CACHE,
        cached_adapters=state.CACHED_ADAPTERS,
        system_shutdown_flag_getter=state.get_system_shutdown_flag,
        sync_child_task_tray_cb=module_plan._sync_child_task_tray,
        update_account_cache_cb=update_account_cache_cb,
    )
    module_task.set_runtime(
        active_tasks=state.ACTIVE_TASKS,
        cancellation_events=state.CANCELLATION_EVENTS,
        deleted_record_tombstones=module_runtime.DELETED_RECORD_TOMBSTONES,
        export_all_plan_trays_cb=module_plan._export_all_plan_trays,
        notify_feed_intent_changed_cb=_notify_feed_intent_changed,
        resolve_feed_actual_source_cb=_resolve_task_actual_source,
    )
    module_subscription_data.set_runtime(
        active_tasks=state.ACTIVE_TASKS,
    )
    feed.set_task_feed_profile_resolver(module_task.build_task_feed_profile)
