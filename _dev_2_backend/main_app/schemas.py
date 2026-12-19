"""FastAPI request models."""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class StandardRestartLogsAckRequest(BaseModel):
    received_seq: int = -1


class PositionStatsAccountScopeRequest(BaseModel):
    enabled: bool


class PositionStatsSectionRequest(BaseModel):
    title: Optional[str] = None


class PositionStatsSectionCollapsedRequest(BaseModel):
    collapsed: bool


class PositionStatsMoveSectionRequest(BaseModel):
    target_section_id: Optional[str] = None
    targetSectionId: Optional[str] = None
    placement: Optional[str] = None


class PositionStatsCustomItemCreateRequest(BaseModel):
    section_id: Optional[str] = None
    sectionId: Optional[str] = None


class PositionStatsCustomItemUpdateRequest(BaseModel):
    assetClass: Optional[str] = None
    asset_class: Optional[str] = None
    marketTag: Optional[str] = None
    market_tag: Optional[str] = None
    direction: Optional[str] = None
    name: Optional[str] = None
    remark: Optional[str] = None
    exposureText: Optional[str] = None
    quantityText: Optional[str] = None
    leverageText: Optional[str] = None
    pnlText: Optional[str] = None
    avgPriceText: Optional[str] = None


class PositionStatsCheckedRequest(BaseModel):
    checked: bool


class PositionStatsMoveItemRequest(BaseModel):
    section_id: Optional[str] = None
    sectionId: Optional[str] = None
    target_item_id: Optional[str] = None
    targetItemId: Optional[str] = None
    placement: Optional[str] = None


class PositionStatsAggregationDegreeRequest(BaseModel):
    aggregation_degree: Optional[str] = None
    aggregationDegree: Optional[str] = None


class PositionStatsStablecoinValueScopeRequest(BaseModel):
    stablecoin_value_scope: Optional[str] = None
    stablecoinValueScope: Optional[str] = None


class PositionStatsIncludeStablecoinValueInChartRequest(BaseModel):
    include_stablecoin_value_in_chart: Optional[bool] = None
    includeStablecoinValueInChart: Optional[bool] = None


class PositionStatsVisualPanelVisibleRequest(BaseModel):
    visual_panel_visible: Optional[bool] = None
    visualPanelVisible: Optional[bool] = None


class PositionStatsEquitySnapshotChartVisibleRequest(BaseModel):
    equity_snapshot_chart_visible: Optional[bool] = None
    equitySnapshotChartVisible: Optional[bool] = None


class PositionStatsVisualScopeRequest(BaseModel):
    visual_scope: Optional[str] = None
    visualScope: Optional[str] = None


class PositionStatsEquitySnapshotResetRequest(BaseModel):
    start_date: Optional[str] = None
    startDate: Optional[str] = None


class PositionStatsHiddenSmallThresholdRequest(BaseModel):
    hidden_small_threshold: Optional[float] = None
    hiddenSmallThreshold: Optional[float] = None


class PositionStatsVisualMetricLayoutItem(BaseModel):
    key: str
    visible: bool = True
    netAssetLabelKey: Optional[str] = None


class PositionStatsVisualMetricsLayoutRequest(BaseModel):
    metrics: Optional[List[PositionStatsVisualMetricLayoutItem]] = None
    visual_metrics_layout: Optional[List[PositionStatsVisualMetricLayoutItem]] = None
    visualMetricsLayout: Optional[List[PositionStatsVisualMetricLayoutItem]] = None


class PositionStatsAssetFilterItem(BaseModel):
    account_id: Optional[str] = None
    accountId: Optional[str] = None
    symbol: Optional[str] = None


class PositionStatsAssetFilterRequest(BaseModel):
    mode: Optional[str] = None
    blacklist: Optional[List[PositionStatsAssetFilterItem]] = None
    whitelist: Optional[List[PositionStatsAssetFilterItem]] = None


class PositionStatsFreshnessRequest(BaseModel):
    freshness: str


class PositionStatsCustomBindingRequest(BaseModel):
    accountId: Optional[str] = None
    account_id: Optional[str] = None
    exchange: Optional[str] = None
    account: Optional[str] = None
    assetClass: Optional[str] = None
    asset_class: Optional[str] = None
    marketTag: Optional[str] = None
    market_tag: Optional[str] = None
    marketType: Optional[str] = None
    market_type: Optional[str] = None
    symbol: Optional[str] = None
    tokenId: Optional[str] = None
    token_id: Optional[str] = None
    quoteCurrency: Optional[str] = None
    quote_currency: Optional[str] = None
    priceType: Optional[str] = None
    price_type: Optional[str] = None
    hyperliquidDexType: Optional[str] = None
    hyperliquid_dex_type: Optional[str] = None
    eventIdentifier: Optional[str] = None
    event_identifier: Optional[str] = None
    marketIdentifier: Optional[str] = None
    market_identifier: Optional[str] = None
    outcomeSide: Optional[str] = None
    outcome_side: Optional[str] = None
    outcomeLabelDisplay: Optional[str] = None
    outcome_label_display: Optional[str] = None
    outcomeLabelRaw: Optional[str] = None
    outcome_label_raw: Optional[str] = None
    displaySymbol: Optional[str] = None
    display_symbol: Optional[str] = None
    feedId: Optional[str] = None
    feed_id: Optional[str] = None
    accountName: Optional[str] = None
    account_name: Optional[str] = None
    priceEnv: Optional[str] = None
    price_env: Optional[str] = None
    currentPrice: Optional[float] = None
    current_price: Optional[float] = None
    currentValue: Optional[float] = None
    current_value: Optional[float] = None
    price: Optional[float] = None
    lastPrice: Optional[float] = None
    last_price: Optional[float] = None
    bestBid: Optional[float] = None
    best_bid: Optional[float] = None
    bestAsk: Optional[float] = None
    best_ask: Optional[float] = None
    midpoint: Optional[float] = None
    lastTradePrice: Optional[float] = None
    last_trade_price: Optional[float] = None
    updatedAt: Optional[str] = None
    updated_at: Optional[str] = None


class PositionRuntimeSpotAvgPriceRequest(BaseModel):
    exchange: str
    account: str
    symbol: str
    avg_price: Optional[float] = None
    clear_avg_price: Optional[bool] = None
    clearAvgPrice: Optional[bool] = None


class OrderRuntimeSettingsRequest(BaseModel):
    refresh_interval_minutes: Optional[int] = None
    refreshIntervalMinutes: Optional[int] = None


class DispatchRequest(BaseModel):
    slot_index: int
    strategy_config: Dict[str, Any]
    requested_child_id: Optional[str] = None


class DraftPlanCreateRequest(BaseModel):
    type: str
    params: Dict[str, Any]
    slots: Optional[List[Dict[str, Any]]] = None
    client_create_key: str = Field(alias="clientCreateKey")


class DraftPlanStartRequest(BaseModel):
    exchange: Optional[str] = None
    account: Optional[str] = None
    account_desc: Optional[str] = None
    feed_mode: Optional[str] = None
    feedMode: Optional[str] = None
    market_feed_mode: Optional[str] = None
    marketFeedMode: Optional[str] = None
    hyperliquid_dex_type: Optional[str] = None
    hyperliquidDexType: Optional[str] = None
    baseline_mode: Optional[str] = Field(default=None, alias="baselineMode")
    cf02_default_rr_ratio: Optional[float] = Field(default=None, alias="defaultRrRatio")
    cf02_default_be_risk_ratio: Optional[float] = Field(default=None, alias="defaultBeRiskRatio")
    cf02_default_sl_ratio: Optional[float] = Field(default=None, alias="defaultSlRatio")
    cf02_default_tp_ratio: Optional[float] = Field(default=None, alias="defaultTpRatio")


class PlanTerminalCloseTranscriptionRequest(BaseModel):
    execution_mode: Optional[str] = Field(default=None, alias="executionMode")
    target_plan_type: str = Field(alias="targetPlanType", pattern="^(GC|CPM)$")
    merge_positions: bool = Field(alias="mergePositions")


class ScaledSlotCopyRequest(BaseModel):
    source_slot_index: int = Field(alias="sourceSlotIndex")
    mode: str


class UpdatePlanParamsRequest(BaseModel):
    feed_mode: Optional[str] = None
    feedMode: Optional[str] = None
    market_feed_mode: Optional[str] = None
    marketFeedMode: Optional[str] = None
    total_amount: Optional[float] = Field(default=None, alias="totalAmount")
    segment_param_mode: Optional[str] = Field(default=None, alias="segmentParamMode")
    dynamic_profit_enabled: Optional[bool] = None
    dynamic_loss_enabled: Optional[bool] = None
    slots: Optional[List[Dict[str, Any]]] = None
    cpm_trigger_type: Optional[str] = Field(default=None, alias="cpmTriggerType")
    cpm_trigger_value: Optional[float] = Field(default=None, alias="cpmTriggerValue")
    cpm_formula: Optional[str] = Field(default=None, alias="cpmFormula")
    cpm_position_poll_smart: Optional[bool] = Field(default=None, alias="cpmPositionPollSmart")
    cpm_position_poll_seconds: Optional[float] = Field(default=None, alias="cpmPositionPollSeconds")
    formula_confirmed: Optional[bool] = None
    child_updates: Optional[List[Dict[str, Any]]] = None
    child_deletes: Optional[List[Dict[str, Any]]] = None

    # Handoff/GC prerequisites and trigger parameters
    prereq_id: Optional[str] = None
    prereq_condition: Optional[str] = None

    # CF01 plan-wide parameters
    global_stop_loss_ratio: Optional[float] = Field(default=None, alias="globalStopLossRatio")
    profit_loss_ratio: Optional[float] = Field(default=None, alias="profitLossRatio")
    be_trigger_roi: Optional[float] = Field(default=None, alias="beTriggerRoi")
    # CF02 defaults for added positions in strategy details
    cf02_default_rr_ratio: Optional[float] = Field(default=None, alias="defaultRrRatio")
    cf02_default_be_risk_ratio: Optional[float] = Field(default=None, alias="defaultBeRiskRatio")
    cf02_default_sl_ratio: Optional[float] = Field(default=None, alias="defaultSlRatio")
    cf02_default_tp_ratio: Optional[float] = Field(default=None, alias="defaultTpRatio")
    take_profit_mode: Optional[str] = Field(default=None, alias="takeProfitMode")
    take_profit_execution: Optional[str] = Field(default=None, alias="takeProfitExecution")
    take_profit_value: Optional[str] = Field(default=None, alias="takeProfitValue")
    stop_loss_mode: Optional[str] = Field(default=None, alias="stopLossMode")
    stop_loss_execution: Optional[str] = Field(default=None, alias="stopLossExecution")
    stop_loss_value: Optional[str] = Field(default=None, alias="stopLossValue")
    terminate_behavior: Optional[str] = Field(default=None, alias="terminateBehavior")
    plan_alias: Optional[str] = None
    planAlias: Optional[str] = None
    slot_titles: Optional[List[Dict[str, Any]]] = None
    # tray updates (compact transport key from frontend)
    tu: Optional[List[Dict[str, Any]]] = None


class UpdateTaskAliasRequest(BaseModel):
    alias: Optional[str] = None


class PositionRuntimeSettingsRequest(BaseModel):
    refresh_interval_minutes: Optional[int] = None
    refreshIntervalMinutes: Optional[int] = None
    aggregation_degree: Optional[str] = None
    aggregationDegree: Optional[str] = None


class SubscriptionDataSettingsRequest(BaseModel):
    enabled: Optional[bool] = None
    refresh_interval_seconds: Optional[int] = None
    refreshIntervalSeconds: Optional[int] = None
    rest_fast_interval_seconds: Optional[float] = None
    restFastIntervalSeconds: Optional[float] = None
    rest_slow_interval_seconds: Optional[float] = None
    restSlowIntervalSeconds: Optional[float] = None
    temp_subscription_ttl_seconds: Optional[int] = None
    tempSubscriptionTtlSeconds: Optional[int] = None


class HyperliquidHip3SettingsRequest(BaseModel):
    refresh_interval_days: Optional[int] = None
    refreshIntervalDays: Optional[int] = None


class FeeRateSettingsSaveRequest(BaseModel):
    rows: Optional[List[Dict[str, Any]]] = None


class BinanceUsdcPairRequest(BaseModel):
    symbol: str


class BinanceUsdcPairReplaceRequest(BaseModel):
    symbols: Optional[List[str]] = None


class SystemLogViewerSettingsRequest(BaseModel):
    record_enabled: Optional[bool] = None
    transport_enabled: Optional[bool] = None


class ColorStyleSettingsRequest(BaseModel):
    direction_mode: Optional[str] = None
    directionMode: Optional[str] = None
    palette_mode: Optional[str] = None
    paletteMode: Optional[str] = None


class HistoryRecordSettingsRequest(BaseModel):
    task_cleanup_days: Optional[int] = None
    taskCleanupDays: Optional[int] = None
    plan_cleanup_days: Optional[int] = None
    planCleanupDays: Optional[int] = None
    restart_retention: Optional[List[str]] = None
    restartRetention: Optional[List[str]] = None


class CfswingAutoOrderHistoryCleanupSettingsRequest(BaseModel):
    auto_clear_invalid_auto_order_history: Optional[bool] = None


class LimitChaseSettingsRequest(BaseModel):
    timeout_minutes: Optional[int] = None
    timeoutMinutes: Optional[int] = None
    timeout_behavior: Optional[str] = None
    timeoutBehavior: Optional[str] = None
    prediction_market_timeout_minutes: Optional[int] = None
    predictionMarketTimeoutMinutes: Optional[int] = None
    prediction_market_timeout_behavior: Optional[str] = None
    predictionMarketTimeoutBehavior: Optional[str] = None


class TradingCardLayoutSettingsRequest(BaseModel):
    task_view_mode: Optional[Any] = None
    taskViewMode: Optional[Any] = None
    task_tile_columns: Optional[Any] = None
    taskTileColumns: Optional[Any] = None
    plan_view_mode: Optional[Any] = None
    planViewMode: Optional[Any] = None
    plan_tile_columns: Optional[Any] = None
    planTileColumns: Optional[Any] = None


class SettingsSaveTemplateRequest(BaseModel):
    alias: str
    snapshot: Dict[str, Any]
    overwrite: Optional[bool] = False


class TaskFeedModeRequest(BaseModel):
    mode: Optional[str] = None
    feed_mode: Optional[str] = None
    feedMode: Optional[str] = None
    market_feed_mode: Optional[str] = None
    marketFeedMode: Optional[str] = None


class LogLanguageSettingsRequest(BaseModel):
    language: Literal["en", "zh"]


class DebugSettingsRequest(BaseModel):
    enabled: bool


class TaskAliasUpdateRequest(BaseModel):
    alias: Optional[str] = None


class HistoryRecordBatchDeleteRequest(BaseModel):
    status: str
    tag: str


class MassCloseRequest(BaseModel):
    mode: str = "CHASE"
    slot_index: Optional[int] = None


class HistoryProcessColumnsRequest(BaseModel):
    columns: Optional[List[str]] = None
    column_order: Optional[List[str]] = None
    columnOrder: Optional[List[str]] = None


class HistoryProcessSortRequest(BaseModel):
    key: Optional[str] = None
    sort_key: Optional[str] = None
    sortKey: Optional[str] = None
    direction: Optional[str] = None
    page: Optional[int] = 1
    page_size: Optional[int] = None
    pageSize: Optional[int] = None


class HistoryProcessSettingsRequest(BaseModel):
    record_demo_trades: Optional[bool] = None
    recordDemoTrades: Optional[bool] = None
    delete_demo_records: Optional[bool] = False
    deleteDemoRecords: Optional[bool] = False


class BayesModelRequest(BaseModel):
    nickname: Optional[str] = None
    note: Optional[str] = None
    sample_ranges: Optional[List[Dict[str, Any]]] = None
    prior_sample_size: Optional[Any] = None
    prior_win_rate: Optional[Any] = None
    active: Optional[bool] = None


class BayesModelLayoutRequest(BaseModel):
    model_order: Optional[List[str]] = None
