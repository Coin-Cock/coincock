"""Settings endpoints."""

import asyncio

from fastapi import APIRouter, HTTPException

from exchanges.utils import LogManager
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_app.schemas import (
    BinanceUsdcPairReplaceRequest,
    BinanceUsdcPairRequest,
    CfswingAutoOrderHistoryCleanupSettingsRequest,
    ColorStyleSettingsRequest,
    DebugSettingsRequest,
    FeeRateSettingsSaveRequest,
    HistoryRecordSettingsRequest,
    HyperliquidHip3SettingsRequest,
    LimitChaseSettingsRequest,
    LogLanguageSettingsRequest,
    OrderRuntimeSettingsRequest,
    PositionRuntimeSettingsRequest,
    SettingsSaveTemplateRequest,
    SubscriptionDataSettingsRequest,
    SystemLogViewerSettingsRequest,
    TradingCardLayoutSettingsRequest,
)
from main_modules import (
    module_binance_usdc_pairs,
    module_color_style_settings,
    module_debug_settings,
    module_fee_rate_settings,
    module_history_records,
    module_hyperliquid_hip3,
    module_limit_chase_settings,
    module_log_language_settings,
    module_order_runtime,
    module_position,
    module_runtime,
    module_settings_save_templates,
    module_subscription_data,
    module_system_log_settings,
    module_trading_card_layout_settings,
)
from plans import cfswing_auto_order_history_cleanup_settings


router = APIRouter()


@router.get("/settings/log-language")
async def get_log_language_settings_api():
    return module_log_language_settings.build_response()


@router.post("/settings/log-language")
async def update_log_language_settings_api(payload: LogLanguageSettingsRequest):
    return await module_log_language_settings.update_settings(payload.language)


@router.get("/settings/debug-mode")
async def get_debug_settings_api():
    return module_debug_settings.build_response()


@router.post("/settings/debug-mode")
async def update_debug_settings_api(payload: DebugSettingsRequest):
    return module_debug_settings.update_settings(payload.enabled)


@router.post("/positions/runtime/settings")
async def update_positions_runtime_settings_api(payload: PositionRuntimeSettingsRequest):
    minutes = payload.refresh_interval_minutes
    if minutes is None:
        minutes = payload.refreshIntervalMinutes
    aggregation_degree = payload.aggregation_degree
    if aggregation_degree is None:
        aggregation_degree = payload.aggregationDegree
    if minutes is None and aggregation_degree is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.position_runtime_settings_missing"))
    if minutes is not None:
        module_position.set_refresh_interval_minutes(minutes)
    if aggregation_degree is not None:
        module_position.set_aggregation_degree(aggregation_degree)
    return module_position.build_runtime_summary()


@router.get("/positions/runtime/settings")
async def get_positions_runtime_settings_api():
    return module_position.build_settings_response()


@router.post("/orders/runtime/settings")
async def update_orders_runtime_settings_api(payload: OrderRuntimeSettingsRequest):
    minutes = payload.refresh_interval_minutes
    if minutes is None:
        minutes = payload.refreshIntervalMinutes
    if minutes is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.order_runtime_settings_missing"))
    module_order_runtime.set_refresh_interval_minutes(minutes)
    return module_order_runtime.build_runtime_summary()


@router.get("/orders/runtime/settings")
async def get_orders_runtime_settings_api():
    return module_order_runtime.build_settings_response()


@router.post("/hyperliquid/hip3-markets/settings")
async def update_hyperliquid_hip3_settings_api(payload: HyperliquidHip3SettingsRequest):
    days = payload.refresh_interval_days
    if days is None:
        days = payload.refreshIntervalDays
    if days is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.refresh_interval_days_missing"))
    try:
        return await module_hyperliquid_hip3.update_settings(days)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/settings/fee-rate-settings")
async def get_fee_rate_settings_api():
    return module_fee_rate_settings.build_response()


@router.get("/settings/subscription-data")
async def get_subscription_data_settings_api():
    return module_subscription_data.build_settings_response()


@router.post("/settings/subscription-data")
async def update_subscription_data_settings_api(payload: SubscriptionDataSettingsRequest):
    seconds = payload.refresh_interval_seconds
    if seconds is None:
        seconds = payload.refreshIntervalSeconds
    rest_fast_seconds = payload.rest_fast_interval_seconds
    if rest_fast_seconds is None:
        rest_fast_seconds = payload.restFastIntervalSeconds
    rest_slow_seconds = payload.rest_slow_interval_seconds
    if rest_slow_seconds is None:
        rest_slow_seconds = payload.restSlowIntervalSeconds
    temp_ttl_seconds = payload.temp_subscription_ttl_seconds
    if temp_ttl_seconds is None:
        temp_ttl_seconds = payload.tempSubscriptionTtlSeconds

    if (
        payload.enabled is None
        and seconds is None
        and rest_fast_seconds is None
        and rest_slow_seconds is None
        and temp_ttl_seconds is None
    ):
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.update_fields_missing"))

    try:
        return module_subscription_data.update_settings(
            enabled=payload.enabled,
            refresh_interval_seconds=seconds,
            rest_fast_interval_seconds=rest_fast_seconds,
            rest_slow_interval_seconds=rest_slow_seconds,
            temp_subscription_ttl_seconds=temp_ttl_seconds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/settings/fee-rate-settings")
async def save_fee_rate_settings_api(payload: FeeRateSettingsSaveRequest):
    if payload.rows is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.rows_missing"))
    try:
        return module_fee_rate_settings.save_settings(payload.rows)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/settings/fee-rate-settings/reset")
async def reset_fee_rate_settings_api():
    try:
        return module_fee_rate_settings.reset_settings()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/settings/binance-usdc-pairs")
async def get_binance_usdc_pairs_api():
    return module_binance_usdc_pairs.build_response()


@router.get("/settings/system-log-viewer")
async def get_system_log_viewer_settings_api():
    return module_system_log_settings.build_response(LogManager.instance())


@router.post("/settings/system-log-viewer")
async def update_system_log_viewer_settings_api(payload: SystemLogViewerSettingsRequest):
    return module_system_log_settings.update_settings(
        record_enabled=payload.record_enabled,
        transport_enabled=payload.transport_enabled,
        log_manager=LogManager.instance(),
    )


@router.get("/settings/color-style")
async def get_color_style_settings_api():
    return module_color_style_settings.build_response()


@router.post("/settings/color-style")
async def update_color_style_settings_api(payload: ColorStyleSettingsRequest):
    direction_mode = payload.direction_mode
    if direction_mode is None:
        direction_mode = payload.directionMode

    palette_mode = payload.palette_mode
    if palette_mode is None:
        palette_mode = payload.paletteMode

    if direction_mode is None and palette_mode is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.update_fields_missing"))

    try:
        return module_color_style_settings.update_settings(
            direction_mode=direction_mode,
            palette_mode=palette_mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/settings/history-records")
async def get_history_record_settings_api():
    return module_history_records.build_response()


@router.post("/settings/history-records")
async def update_history_record_settings_api(payload: HistoryRecordSettingsRequest):
    task_cleanup_days = payload.task_cleanup_days
    if task_cleanup_days is None:
        task_cleanup_days = payload.taskCleanupDays

    plan_cleanup_days = payload.plan_cleanup_days
    if plan_cleanup_days is None:
        plan_cleanup_days = payload.planCleanupDays

    restart_retention = payload.restart_retention
    if restart_retention is None:
        restart_retention = payload.restartRetention

    try:
        response = module_history_records.update_settings(
            task_cleanup_days=task_cleanup_days,
            plan_cleanup_days=plan_cleanup_days,
            restart_retention=restart_retention,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    runtime_adjustment = await asyncio.to_thread(module_runtime.apply_history_retention_settings)
    response["removed_count"] = runtime_adjustment.get("removed_count", 0)
    return response


@router.get("/settings/cfswing-auto-order-history-cleanup")
async def get_cfswing_auto_order_history_cleanup_settings_api():
    return cfswing_auto_order_history_cleanup_settings.build_response()


@router.post("/settings/cfswing-auto-order-history-cleanup")
async def update_cfswing_auto_order_history_cleanup_settings_api(
    payload: CfswingAutoOrderHistoryCleanupSettingsRequest,
):
    if payload.auto_clear_invalid_auto_order_history is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.update_fields_missing"))
    return cfswing_auto_order_history_cleanup_settings.update_settings(
        auto_clear_invalid_auto_order_history=payload.auto_clear_invalid_auto_order_history,
    )


@router.get("/settings/limit-chase")
async def get_limit_chase_settings_api():
    return module_limit_chase_settings.build_response()


@router.get("/settings/trading-card-layout")
async def get_trading_card_layout_settings_api():
    return module_trading_card_layout_settings.build_response()


@router.post("/settings/limit-chase")
async def update_limit_chase_settings_api(payload: LimitChaseSettingsRequest):
    timeout_minutes = payload.timeout_minutes
    if timeout_minutes is None:
        timeout_minutes = payload.timeoutMinutes
    timeout_behavior = payload.timeout_behavior
    if timeout_behavior is None:
        timeout_behavior = payload.timeoutBehavior
    prediction_market_timeout_minutes = payload.prediction_market_timeout_minutes
    if prediction_market_timeout_minutes is None:
        prediction_market_timeout_minutes = payload.predictionMarketTimeoutMinutes
    prediction_market_timeout_behavior = payload.prediction_market_timeout_behavior
    if prediction_market_timeout_behavior is None:
        prediction_market_timeout_behavior = payload.predictionMarketTimeoutBehavior
    if (
        timeout_minutes is None
        and timeout_behavior is None
        and prediction_market_timeout_minutes is None
        and prediction_market_timeout_behavior is None
    ):
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.update_fields_missing"))
    try:
        return module_limit_chase_settings.update_settings(
            timeout_minutes=timeout_minutes,
            timeout_behavior=timeout_behavior,
            prediction_market_timeout_minutes=prediction_market_timeout_minutes,
            prediction_market_timeout_behavior=prediction_market_timeout_behavior,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/settings/binance-usdc-pairs")
async def add_binance_usdc_pair_api(payload: BinanceUsdcPairRequest):
    try:
        return module_binance_usdc_pairs.add_pair(payload.symbol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/settings/binance-usdc-pairs")
async def replace_binance_usdc_pairs_api(payload: BinanceUsdcPairReplaceRequest):
    try:
        return module_binance_usdc_pairs.replace_pairs(payload.symbols)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/settings/binance-usdc-pairs/{symbol}")
async def remove_binance_usdc_pair_api(symbol: str):
    try:
        return module_binance_usdc_pairs.remove_pair(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/settings/trading-card-layout")
async def update_trading_card_layout_settings_api(payload: TradingCardLayoutSettingsRequest):
    task_view_mode = payload.task_view_mode
    if task_view_mode is None:
        task_view_mode = payload.taskViewMode
    task_tile_columns = payload.task_tile_columns
    if task_tile_columns is None:
        task_tile_columns = payload.taskTileColumns
    plan_view_mode = payload.plan_view_mode
    if plan_view_mode is None:
        plan_view_mode = payload.planViewMode
    plan_tile_columns = payload.plan_tile_columns
    if plan_tile_columns is None:
        plan_tile_columns = payload.planTileColumns

    if (
        task_view_mode is None
        and task_tile_columns is None
        and plan_view_mode is None
        and plan_tile_columns is None
    ):
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.update_fields_missing"))
    try:
        return module_trading_card_layout_settings.update_settings(
            task_view_mode=task_view_mode,
            task_tile_columns=task_tile_columns,
            plan_view_mode=plan_view_mode,
            plan_tile_columns=plan_tile_columns,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/settings/binance-usdc-pairs/reset")
async def reset_binance_usdc_pairs_api():
    try:
        return await module_binance_usdc_pairs.reset_pairs_from_binance()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=fi18n("ui.backend.text.binance_usdc_pairs_reset_failed_detail", {"p0": str(exc)}),
        ) from exc


@router.get("/settings/save-templates")
async def list_settings_save_templates_api():
    return module_settings_save_templates.list_templates()


@router.get("/settings/save-templates/{template_id}")
async def get_settings_save_template_api(template_id: str):
    try:
        return module_settings_save_templates.get_template(template_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/settings/save-templates")
async def save_settings_save_template_api(payload: SettingsSaveTemplateRequest):
    try:
        return module_settings_save_templates.save_template(
            payload.alias,
            payload.snapshot,
            overwrite=bool(payload.overwrite),
        )
    except ValueError as exc:
        detail = str(exc)
        status_code = 409 if detail == fi18n("ui.backend.text.settings_template_alias_exists") else 400
        raise HTTPException(status_code=status_code, detail=detail) from exc


@router.delete("/settings/save-templates/{template_id}")
async def delete_settings_save_template_api(template_id: str):
    try:
        return module_settings_save_templates.delete_template(template_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
