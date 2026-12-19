"""Asset-overview holdings statistics endpoints."""

from fastapi import APIRouter, HTTPException

from main_app.frontend_i18n import frontend_i18n as fi18n
from main_app.schemas import (
    PositionStatsAccountScopeRequest,
    PositionStatsAggregationDegreeRequest,
    PositionStatsAssetFilterRequest,
    PositionStatsCheckedRequest,
    PositionStatsCustomBindingRequest,
    PositionStatsCustomItemCreateRequest,
    PositionStatsCustomItemUpdateRequest,
    PositionStatsFreshnessRequest,
    PositionStatsHiddenSmallThresholdRequest,
    PositionStatsIncludeStablecoinValueInChartRequest,
    PositionStatsEquitySnapshotChartVisibleRequest,
    PositionStatsEquitySnapshotResetRequest,
    PositionStatsMoveItemRequest,
    PositionStatsMoveSectionRequest,
    PositionStatsSectionCollapsedRequest,
    PositionStatsSectionRequest,
    PositionStatsStablecoinValueScopeRequest,
    PositionStatsVisualPanelVisibleRequest,
    PositionStatsVisualScopeRequest,
    PositionStatsVisualMetricsLayoutRequest,
)
from main_modules import module_position_stats


router = APIRouter()


@router.get("/position-stats/runtime")
async def get_position_stats_runtime_api():
    return module_position_stats.build_runtime_summary()


@router.post("/position-stats/accounts/{account_id:path}")
async def update_position_stats_account_scope_api(account_id: str, payload: PositionStatsAccountScopeRequest):
    try:
        return module_position_stats.update_account_scope(account_id, payload.enabled)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/sections")
async def add_position_stats_section_api():
    return module_position_stats.add_section()


@router.patch("/position-stats/sections/{section_id}")
async def update_position_stats_section_api(section_id: str, payload: PositionStatsSectionRequest):
    try:
        return module_position_stats.update_section(section_id, payload.title or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/sections/{section_id}/collapsed")
async def update_position_stats_section_collapsed_api(section_id: str, payload: PositionStatsSectionCollapsedRequest):
    try:
        return module_position_stats.update_section_collapsed(section_id, payload.collapsed)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/sections/{section_id}/move")
async def move_position_stats_section_api(section_id: str, payload: PositionStatsMoveSectionRequest):
    target_section_id = payload.target_section_id if payload.target_section_id is not None else payload.targetSectionId
    try:
        return module_position_stats.move_section(
            section_id,
            target_section_id or "",
            payload.placement or "after",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/sections/{section_id}/checked")
async def update_position_stats_section_checked_api(section_id: str, payload: PositionStatsCheckedRequest):
    try:
        return module_position_stats.update_section_checked(section_id, payload.checked)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/position-stats/sections/{section_id}")
async def delete_position_stats_section_api(section_id: str):
    try:
        return module_position_stats.delete_section(section_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/custom-items")
async def add_position_stats_custom_item_api(payload: PositionStatsCustomItemCreateRequest):
    section_id = payload.section_id if payload.section_id is not None else payload.sectionId
    try:
        return module_position_stats.add_custom_item(section_id or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/position-stats/custom-items/{item_id}")
async def update_position_stats_custom_item_api(item_id: str, payload: PositionStatsCustomItemUpdateRequest):
    try:
        return module_position_stats.update_custom_item(item_id, payload.dict(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/position-stats/custom-items/{item_id}")
async def delete_position_stats_custom_item_api(item_id: str):
    return await module_position_stats.delete_custom_item(item_id)


@router.post("/position-stats/items/{item_id:path}/checked")
async def update_position_stats_item_checked_api(item_id: str, payload: PositionStatsCheckedRequest):
    try:
        return module_position_stats.update_item_checked(item_id, payload.checked)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/items/{item_id:path}/move")
async def move_position_stats_item_api(item_id: str, payload: PositionStatsMoveItemRequest):
    section_id = payload.section_id if payload.section_id is not None else payload.sectionId
    target_item_id = payload.target_item_id if payload.target_item_id is not None else payload.targetItemId
    try:
        return module_position_stats.move_item(
            item_id,
            section_id or "",
            target_item_id or "",
            payload.placement or "after",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/layout/repartition-by-market-tag")
async def repartition_position_stats_layout_by_market_tag_api():
    try:
        return module_position_stats.repartition_by_market_tag()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/layout/sort-by-abs-exposure")
async def sort_position_stats_layout_by_abs_exposure_api():
    try:
        return module_position_stats.sort_by_abs_exposure()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/settings/aggregation-degree")
async def update_position_stats_aggregation_degree_api(payload: PositionStatsAggregationDegreeRequest):
    value = payload.aggregation_degree if payload.aggregation_degree is not None else payload.aggregationDegree
    try:
        return await module_position_stats.update_aggregation_degree(value or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/settings/stablecoin-value-scope")
async def update_position_stats_stablecoin_value_scope_api(payload: PositionStatsStablecoinValueScopeRequest):
    value = (
        payload.stablecoin_value_scope
        if payload.stablecoin_value_scope is not None
        else payload.stablecoinValueScope
    )
    try:
        return module_position_stats.update_stablecoin_value_scope(value or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/settings/include-stablecoin-value-in-chart")
async def update_position_stats_include_stablecoin_value_in_chart_api(
    payload: PositionStatsIncludeStablecoinValueInChartRequest,
):
    value = (
        payload.include_stablecoin_value_in_chart
        if payload.include_stablecoin_value_in_chart is not None
        else payload.includeStablecoinValueInChart
    )
    if value is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.stablecoin_value_chart_scope_invalid"))
    try:
        return module_position_stats.update_include_stablecoin_value_in_chart(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/settings/visual-panel-visible")
async def update_position_stats_visual_panel_visible_api(payload: PositionStatsVisualPanelVisibleRequest):
    value = (
        payload.visual_panel_visible
        if payload.visual_panel_visible is not None
        else payload.visualPanelVisible
    )
    if value is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.position_stats_visual_panel_visibility_invalid"))
    return module_position_stats.update_visual_panel_visible(value)


@router.post("/position-stats/settings/equity-snapshot-chart-visible")
async def update_position_stats_equity_snapshot_chart_visible_api(
    payload: PositionStatsEquitySnapshotChartVisibleRequest,
):
    value = (
        payload.equity_snapshot_chart_visible
        if payload.equity_snapshot_chart_visible is not None
        else payload.equitySnapshotChartVisible
    )
    if value is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.position_stats_equity_snapshot_chart_visibility_invalid"))
    return module_position_stats.update_equity_snapshot_chart_visible(value)


@router.post("/position-stats/settings/visual-scope")
async def update_position_stats_visual_scope_api(payload: PositionStatsVisualScopeRequest):
    value = payload.visual_scope if payload.visual_scope is not None else payload.visualScope
    try:
        return module_position_stats.update_visual_scope(value or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/equity-snapshots/clear")
async def clear_position_stats_equity_snapshots_api():
    return module_position_stats.clear_equity_snapshots()


@router.post("/position-stats/equity-snapshots/reset-from-date")
async def reset_position_stats_equity_snapshots_from_date_api(
    payload: PositionStatsEquitySnapshotResetRequest,
):
    value = payload.start_date if payload.start_date is not None else payload.startDate
    try:
        return module_position_stats.reset_equity_snapshots_from_date(value or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/settings/visual-metrics-layout")
async def update_position_stats_visual_metrics_layout_api(payload: PositionStatsVisualMetricsLayoutRequest):
    metrics = payload.metrics
    if metrics is None:
        metrics = payload.visual_metrics_layout
    if metrics is None:
        metrics = payload.visualMetricsLayout
    if metrics is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.position_stats_visual_metrics_layout_invalid"))
    try:
        return module_position_stats.update_visual_metrics_layout([item.dict() for item in metrics])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/settings/hidden-small-threshold")
async def update_position_stats_hidden_small_threshold_api(payload: PositionStatsHiddenSmallThresholdRequest):
    value = (
        payload.hidden_small_threshold
        if payload.hidden_small_threshold is not None
        else payload.hiddenSmallThreshold
    )
    try:
        return await module_position_stats.update_hidden_small_threshold(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/settings/asset-filter")
async def update_position_stats_asset_filter_api(payload: PositionStatsAssetFilterRequest):
    try:
        return await module_position_stats.update_asset_filter(payload.dict(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/items/{item_id:path}/freshness")
async def update_position_stats_item_freshness_api(item_id: str, payload: PositionStatsFreshnessRequest):
    try:
        return await module_position_stats.update_item_freshness(item_id, payload.freshness)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/custom-items/{item_id}/binding/from-subscription")
async def bind_position_stats_custom_item_from_subscription_api(item_id: str, payload: PositionStatsCustomBindingRequest):
    try:
        return await module_position_stats.bind_custom_item_existing_subscription(item_id, payload.dict(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/custom-items/{item_id}/binding/freshness")
async def update_position_stats_custom_item_binding_freshness_api(item_id: str, payload: PositionStatsFreshnessRequest):
    try:
        return await module_position_stats.update_custom_item_binding_freshness(item_id, payload.freshness)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/position-stats/custom-items/{item_id}/binding")
async def unbind_position_stats_custom_item_api(item_id: str):
    try:
        return await module_position_stats.unbind_custom_item_subscription_reference(item_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/position-stats/items/{item_id:path}/refresh")
async def refresh_position_stats_item_api(item_id: str):
    try:
        return await module_position_stats.refresh_item(item_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
