"""Form parameter parsing extracted from main.py."""

from typing import Any, Dict, Optional

from fastapi import Form, HTTPException

from main_app.frontend_i18n import frontend_i18n as fi18n


def form_as_dict(
    strategy_name: str = Form(...),
    closeAllConfig: Optional[str] = Form(None),
    instant: bool = Form(False),
    feed_mode: Optional[str] = Form(None, alias="feedMode"),
    market_feed_mode: Optional[str] = Form(None, alias="marketFeedMode"),
    feed_mode_snake: Optional[str] = Form(None, alias="feed_mode"),
    market_feed_mode_snake: Optional[str] = Form(None, alias="market_feed_mode"),
    exchange: str = Form("binance"),
    account: str = Form(""),
    symbol: str = Form(""),
    amount: str = Form("0"),
    order_mode: str = Form("BY_QUOTE", alias="orderMode"),
    margin_mode: Optional[str] = Form(None),
    side: str = Form(""),
    trigger_price: str = Form("0", alias="triggerPrice"),
    trigger_condition: str = Form("", alias="triggerCondition"),
    trigger_price_ref: Optional[str] = Form(None, alias="triggerPriceRef"),
    strangle_trigger_price_ref: Optional[str] = Form(None, alias="strangleTriggerPriceRef"),
    prereq_id: Optional[str] = Form(None),
    prereq_condition: Optional[str] = Form("PLAN_COMPLETED"),
    prereq_alias: Optional[str] = Form(None),
    level: Optional[int] = Form(1),
    open_execution_method: str = Form("CHASE", alias="openExecutionMethod"),
    forward_take_profit_price: Optional[str] = Form("", alias="forwardTakeProfitPrice"),
    forward_be_method: str = Form("NONE", alias="forwardBeMethod"),
    stop_loss_price: str = Form("0", alias="stopLossPrice"),
    stop_loss_execution_method: str = Form("MARKET", alias="stopLossExecutionMethod"),
    reverse_ratio: str = Form("100", alias="reverseRatio"),
    reverse_execution_method: str = Form("CHASE", alias="reverseExecutionMethod"),
    flip_mode: Optional[str] = Form("SIMULTANEOUS", alias="flipMode"),
    flip_action_main: str = Form("OPEN", alias="flipAction"),
    flip_action: Optional[str] = Form(None),
    be_method: str = Form("NONE", alias="beMethod"),
    forward_be_roi: Optional[str] = Form("", alias="forwardBeRoi"),
    reverse_be_method: str = Form("NONE", alias="reverseBeMethod"),
    reverse_be_roi: Optional[str] = Form("", alias="reverseBeRoi"),
    reverse_take_profit_price: Optional[str] = Form("", alias="reverseTakeProfitPrice"),
    reverse_stop_method: str = Form("NONE", alias="reverseStopMethod"),
    reverse_stop_price: Optional[str] = Form("", alias="reverseStopPrice"),
    reverse_trail_ratio: Optional[str] = Form("", alias="reverseTrailRatio"),
    close_side: str = Form("LONG", alias="closeSide"),
    execution_type: str = Form("MARKET_EXCHANGE", alias="executionType"),
    trigger_type: str = Form("ROI", alias="triggerType"),
    trigger_roi: str = Form("1.0", alias="triggerRoi"),
    premium_type: str = Form("DEFAULT_USDT", alias="premiumType"),
    premium_rate: str = Form("0.05", alias="premiumRate"),
    amount_type: str = Form("COIN", alias="amountType"),
    break_even_entry_price: str = Form("0", alias="entryPrice"),
    entry_price: Optional[str] = Form(None),
    exit_price: Optional[str] = Form(None),
    maker_taker: Optional[str] = Form(None),
    strangle_execution_type: str = Form("EXCHANGE", alias="strangleExecutionType"),
    strangle_distance: str = Form("1.5", alias="strangleDistance"),
    strangle_long_distance: str = Form("", alias="strangleLongDistance"),
    strangle_short_distance: str = Form("", alias="strangleShortDistance"),
    strangle_long_amount: str = Form("", alias="strangleLongAmount"),
    strangle_short_amount: str = Form("", alias="strangleShortAmount"),
    strangle_oco: str = Form("true", alias="strangleOCO"),
    target_task_id: Optional[str] = Form("", alias="targetTaskId"),
    trigger_limit_mode: Optional[str] = Form("ONCE", alias="triggerLimitMode"),
    max_trigger_count: Optional[str] = Form("1", alias="maxTriggerCount"),
    initial_pause: Optional[bool] = Form(False, alias="initialPause"),
    requested_task_id: Optional[str] = Form(None, alias="requested_task_id"),
    requested_task_id_camel: Optional[str] = Form(None, alias="requestedTaskId"),
    event_identifier: Optional[str] = Form(None, alias="eventIdentifier"),
    event_identifier_snake: Optional[str] = Form(None, alias="event_identifier"),
    original_event_identifier: Optional[str] = Form(None, alias="originalEventIdentifier"),
    original_event_identifier_snake: Optional[str] = Form(None, alias="original_event_identifier"),
    selected_token_id: Optional[str] = Form(None, alias="selectedTokenId"),
    selected_token_id_snake: Optional[str] = Form(None, alias="selected_token_id"),
    provider_id: Optional[str] = Form(None, alias="providerId"),
    provider_id_snake: Optional[str] = Form(None, alias="provider_id"),
    raw_asset_id: Optional[str] = Form(None, alias="rawAssetId"),
    raw_asset_id_snake: Optional[str] = Form(None, alias="raw_asset_id"),
    identifier_mode: Optional[str] = Form(None, alias="identifierMode"),
    identifier_mode_snake: Optional[str] = Form(None, alias="identifier_mode"),
    market_label_display: Optional[str] = Form(None, alias="marketLabelDisplay"),
    market_label_display_snake: Optional[str] = Form(None, alias="market_label_display"),
    market_group_label: Optional[str] = Form(None, alias="marketGroupLabel"),
    market_group_label_snake: Optional[str] = Form(None, alias="market_group_label"),
    market_option_label: Optional[str] = Form(None, alias="marketOptionLabel"),
    market_option_label_snake: Optional[str] = Form(None, alias="market_option_label"),
    market_alias_label: Optional[str] = Form(None, alias="marketAliasLabel"),
    market_alias_label_snake: Optional[str] = Form(None, alias="market_alias_label"),
    outcome_side: Optional[str] = Form(None, alias="outcomeSide"),
    outcome_side_snake: Optional[str] = Form(None, alias="outcome_side"),
    validity_type: Optional[str] = Form(None, alias="validityType"),
    validity_type_snake: Optional[str] = Form(None, alias="validity_type"),
    expire_at: Optional[str] = Form(None, alias="expireAt"),
    expire_at_snake: Optional[str] = Form(None, alias="expire_at"),
    rsi_mode: Optional[str] = Form("NONE", alias="rsiMode"),
    rsi_timeframe: Optional[str] = Form("1m", alias="rsiTimeframe"),
    rsi_threshold: Optional[str] = Form("0", alias="rsiThreshold"),
    volume_timeframe: Optional[str] = Form("15m", alias="volumeTimeframe"),
    volume_threshold: Optional[str] = Form("0", alias="volumeThreshold"),
    volume_unit: Optional[str] = Form("BASE", alias="volumeUnit"),
    account_desc: Optional[str] = Form(None),
    quote_currency: Optional[str] = Form(None),
    hyperliquid_dex_type: Optional[str] = Form(None, alias="hyperliquidDexType"),
    hyperliquid_dex_type_snake: Optional[str] = Form(None, alias="hyperliquid_dex_type"),
    hyperliquid_dex_map: Optional[str] = Form(None, alias="hyperliquidDexMap"),
    hyperliquid_dex_map_snake: Optional[str] = Form(None, alias="hyperliquid_dex_map"),
    duration: Optional[str] = Form("0"),
    order_count: Optional[str] = Form("0", alias="orderCount"),
    market_type: Optional[str] = Form(None, alias="marketType"),
    action: Optional[str] = Form(""),
    execution_mode: Optional[str] = Form('MARKET', alias="executionMode"),
    limit_execution_mode: Optional[str] = Form(None, alias="limitExecutionMode"),
    timeout: Optional[str] = Form('600'),
    timeout_behavior: Optional[str] = Form('CANCEL', alias="timeoutBehavior"),
    chase_interval: Optional[str] = Form('1', alias="chaseInterval"),
    chase_stop_type: Optional[str] = Form('NONE', alias="chaseStopType"),
    chase_stop_value: Optional[str] = Form('0', alias="chaseStopValue"),
    oktwitter_native_chase_object: Optional[str] = Form(None, alias="okxNativeChaseObject"),
    oktwitter_native_chase_type: Optional[str] = Form(None, alias="okxNativeChaseType"),
    oktwitter_native_chase_value: Optional[str] = Form(None, alias="okxNativeChaseValue"),
    gate_native_stop_type: Optional[str] = Form(None, alias="gateNativeStopType"),
    gate_native_stop_value: Optional[str] = Form(None, alias="gateNativeStopValue"),
    gate_native_chase_object: Optional[str] = Form(None, alias="gateNativeChaseObject"),
    gate_native_chase_type: Optional[str] = Form(None, alias="gateNativeChaseType"),
    gate_native_chase_value: Optional[str] = Form(None, alias="gateNativeChaseValue"),
    chase_bbo_object: Optional[str] = Form(None, alias="chaseBboObject"),
    chase_bbo_type: Optional[str] = Form(None, alias="chaseBboType"),
    chase_bbo_value: Optional[str] = Form(None, alias="chaseBboValue"),
    delay_hours: Optional[str] = Form('0', alias="delayHours"),
    is_smart_split: Optional[str] = Form('false', alias="isSmartSplit"),
    randomization: Optional[str] = Form('20', alias="randomization"),
    insufficient_funds_behavior: Optional[str] = Form(None, alias="insufficientFundsBehavior"),
    insufficient_funds_behavior_snake: Optional[str] = Form(None, alias="insufficient_funds_behavior"),
    twap_tail_mode: Optional[str] = Form('FILL_REMAINING', alias="twapTailMode"),
    twbp_tail_mode: Optional[str] = Form('FILL_REMAINING', alias="twbpTailMode"),
    twbp_price_range_lower: Optional[str] = Form(None, alias="priceRangeLower"),
    twbp_price_range_upper: Optional[str] = Form(None, alias="priceRangeUpper"),
    activation_price: Optional[str] = Form('0', alias="activationPrice"),
    callback_rate: Optional[str] = Form('1.0', alias="callbackRate"),
    callback_mode: Optional[str] = Form('PCT', alias="callbackMode"),
    callback_distance: Optional[str] = Form('0', alias="callbackDistance"),
    execution_method: Optional[str] = Form('CHASE', alias="executionMethod"),
    execution_venue: Optional[str] = Form('LOCAL', alias="executionVenue"),
    average_sample_unit: Optional[str] = Form(None, alias="averageSampleUnit"),
    alert_delay_unit: Optional[str] = Form(None, alias="alertDelayUnit"),
    trigger_cooldown_unit: Optional[str] = Form(None, alias="triggerCooldownUnit"),
    average_evaluation_mode: Optional[str] = Form(None, alias="averageEvaluationMode"),
    average_window_seconds: Optional[str] = Form(None, alias="averageWindowSeconds"),
    alert_mode: Optional[str] = Form("SINGLE", alias="alertMode"),
    task_alias: Optional[str] = Form(None, alias="taskAlias"),
    webhook_reservation_key: Optional[str] = Form(None, alias="webhookReservationKey"),
    webhook_url: Optional[str] = Form(None, alias="webhookUrl"),
    position_side: Optional[str] = Form(None, alias="positionSide"),
    spot_quantity_scope: Optional[str] = Form(None, alias="spotQuantityScope"),
    process_target_id: Optional[str] = Form(None, alias="processTargetId"),
    process_target_label: Optional[str] = Form(None, alias="processTargetLabel"),
    process_before_states: Optional[str] = Form(None, alias="processBeforeStates"),
    process_after_states: Optional[str] = Form(None, alias="processAfterStates"),
    process_compare_seconds: Optional[str] = Form(None, alias="processCompareSeconds"),
    formula_a: Optional[str] = Form(None, alias="formulaA"),
    formula_b: Optional[str] = Form(None, alias="formulaB"),
    comparison_mode: Optional[str] = Form(None, alias="comparisonMode"),
    required_count: Optional[str] = Form(None, alias="requiredCount"),
    strength_direction: Optional[str] = Form(None, alias="strengthDirection"),
    strength_threshold: Optional[str] = Form(None, alias="strengthThreshold"),
    strength_delay_unit: Optional[str] = Form(None, alias="strengthDelayUnit"),
    social_media_platform: Optional[str] = Form(None, alias="socialMediaPlatform"),
    social_media_platform_snake: Optional[str] = Form(None, alias="social_media_platform"),
    telegram_monitor_task_id: Optional[str] = Form(None, alias="telegramMonitorTaskId"),
    telegram_monitor_task_id_snake: Optional[str] = Form(None, alias="telegram_monitor_task_id"),
    telegram_monitor_task_label: Optional[str] = Form(None, alias="telegramMonitorTaskLabel"),
    telegram_monitor_task_label_snake: Optional[str] = Form(None, alias="telegram_monitor_task_label"),
    twitter_monitor_task_id: Optional[str] = Form(None, alias="twitterMonitorTaskId"),
    twitter_monitor_task_id_snake: Optional[str] = Form(None, alias="twitter_monitor_task_id"),
    twitter_monitor_task_label: Optional[str] = Form(None, alias="twitterMonitorTaskLabel"),
    twitter_monitor_task_label_snake: Optional[str] = Form(None, alias="twitter_monitor_task_label"),
    discord_monitor_task_id: Optional[str] = Form(None, alias="discordMonitorTaskId"),
    discord_monitor_task_id_snake: Optional[str] = Form(None, alias="discord_monitor_task_id"),
    discord_monitor_task_label: Optional[str] = Form(None, alias="discordMonitorTaskLabel"),
    discord_monitor_task_label_snake: Optional[str] = Form(None, alias="discord_monitor_task_label"),
    price_type: Optional[str] = Form(None, alias="priceType"),
    pm_trigger_price_type: Optional[str] = Form(None, alias="pmTriggerPriceType"),
    pm_trigger_price_type_snake: Optional[str] = Form(None, alias="pm_trigger_price_type"),
    trigger_price_type: Optional[str] = Form(None, alias="triggerPriceType"),
    trigger_price_type_snake: Optional[str] = Form(None, alias="trigger_price_type"),
    limit_price: Optional[str] = Form("0", alias="limitPrice"),
    market_slippage_type: Optional[str] = Form("NONE", alias="marketSlippageType"),
    market_slippage_value: Optional[str] = Form("0", alias="marketSlippageValue"),
    order_type: Optional[str] = Form("LIMIT", alias="orderType"),
    order_price: Optional[str] = Form("0", alias="orderPrice"),
    post_only: Optional[str] = Form("false", alias="postOnly"),
    time_in_force: Optional[str] = Form("GTC", alias="timeInForce"),
    trigger_freq: Optional[str] = Form("60", alias="triggerFreq"),
    query_delay_ms: Optional[str] = Form(None, alias="queryDelayMs"),
    fetch_delay_seconds: Optional[str] = Form(None, alias="fetchDelaySeconds"),
    calc_delay_ms: Optional[str] = Form(None, alias="calcDelayMs"),
    is_once: Optional[str] = Form("false", alias="isOnce"),
    alert_trigger_limit: Optional[str] = Form(None, alias="alertTriggerLimit"),
    alert_trigger_count_mode: Optional[str] = Form(None, alias="alertTriggerCountMode"),
    expiry: Optional[str] = Form("FOREVER"),
    expiryTimeISO: Optional[str] = Form(""),
    enable_audio: Optional[str] = Form("true", alias="enableAudio"),
    enable_notify: Optional[str] = Form("true", alias="enableNotify"),
    audio_file: Optional[str] = Form("tv_alert_single_tone.mp3", alias="audioFile"),
    volatility_direction: Optional[str] = Form("DOWN", alias="volatilityDirection"),
    volatility_time_window: Optional[str] = Form("60", alias="volatilityTimeWindow"),
    price_volatility_unit: Optional[str] = Form(None, alias="priceVolatilityUnit"),
    min_price: str = Form("0", alias="minPrice"),
    is_smart_partition: bool = Form(True, alias="isSmartPartition"),
    max_price: str = Form("0", alias="maxPrice"),
    dist_mode: str = Form("FIXED", alias="distMode"),
    total_amount: str = Form("0", alias="totalAmount"),
    segment_param_mode: Optional[str] = Form("GENERIC_TRIGGER", alias="segmentParamMode"),
    direction: Optional[str] = Form("OPEN_SHORT"),
    global_stop_loss_ratio: Optional[str] = Form(None, alias="globalStopLossRatio"),
    profit_loss_ratio: Optional[str] = Form(None, alias="profitLossRatio"),
    take_profit_ratio: Optional[str] = Form(None, alias="takeProfitRatio"),
    be_trigger_roi: Optional[str] = Form(None, alias="beTriggerRoi"),
    dynamic_profit_enabled: Optional[bool] = Form(None, alias="dynamic_profit_enabled"),
    dynamic_loss_enabled: Optional[bool] = Form(None, alias="dynamic_loss_enabled"),
    be_execution_method: Optional[str] = Form("MARKET_MONITOR", alias="beExecutionMethod"),
    be_premium_type: Optional[str] = Form("BINANCE_USDC", alias="bePremiumType"),
    be_premium_rate: Optional[str] = Form("0.0275", alias="bePremiumRate"),
    baseline_mode: Optional[str] = Form("SL_PLUS_RR", alias="baselineMode"),
    default_rr_ratio: Optional[str] = Form(None, alias="defaultRrRatio"),
    default_be_risk_ratio: Optional[str] = Form(None, alias="defaultBeRiskRatio"),
    default_sl_ratio: Optional[str] = Form(None, alias="defaultSlRatio"),
    default_tp_ratio: Optional[str] = Form(None, alias="defaultTpRatio"),
    handoff_type: Optional[str] = Form("CUSTOM", alias="handoffType"),
    relay_mode: Optional[str] = Form("CANCEL_OTHER", alias="relayMode"),
    tp_ratio: Optional[str] = Form("5.0", alias="tpRatio"),
    sl_ratio: Optional[str] = Form("2.5", alias="slRatio"),
    timer_interval: Optional[str] = Form("0", alias="timerInterval"),
    timer_initial_trigger: Optional[str] = Form("false", alias="timerInitialTrigger"),
    timer_initial_trigger_snake: Optional[str] = Form(None, alias="timer_initial_trigger"),
    scheduled_time_iso: Optional[str] = Form("", alias="scheduledTimeISO"),
    scheduled_time_mode: Optional[str] = Form("ONCE", alias="scheduledTimeMode"),
    scheduled_month: Optional[str] = Form("", alias="scheduledMonth"),
    scheduled_day: Optional[str] = Form("", alias="scheduledDay"),
    scheduled_hour: Optional[str] = Form("", alias="scheduledHour"),
    scheduled_minute: Optional[str] = Form("", alias="scheduledMinute"),
    scheduled_time_zone: Optional[str] = Form("", alias="scheduledTimeZone"),
    composite_formula_tokens: Optional[str] = Form(None, alias="compositeFormulaTokens"),
    composite_formula_display: Optional[str] = Form(None, alias="compositeFormulaDisplay"),
    composite_alert_refs: Optional[str] = Form(None, alias="compositeAlertRefs"),
    cpm_trigger_type: Optional[str] = Form(None, alias="cpmTriggerType"),
    cpm_trigger_value: Optional[str] = Form(None, alias="cpmTriggerValue"),
    cpm_formula: Optional[str] = Form(None, alias="cpmFormula"),
    cpm_position_poll_smart: Optional[str] = Form(None, alias="cpmPositionPollSmart"),
    cpm_position_poll_seconds: Optional[str] = Form(None, alias="cpmPositionPollSeconds"),
    cpm_mode: Optional[str] = Form("CLOSE", alias="cpmMode"),
    default_execution_mode: Optional[str] = Form(None, alias="defaultExecutionMode"),
    formula_confirmed: Optional[str] = Form(None),
    scenario: Optional[str] = Form("DIP"),
    intent: Optional[str] = Form(None),
    offset_pct: Optional[str] = Form("1.0", alias="offsetPct"),
    offset_mode: Optional[str] = Form(None, alias="offsetMode"),
    offset_distance: Optional[str] = Form(None, alias="offsetDistance"),
    frequency: Optional[str] = Form("3.0"),
    price_req_basis: Optional[str] = Form("ORDER_PRICE", alias="priceReqBasis"),
    price_req_condition: Optional[str] = Form(">=", alias="priceReqCondition"),
    price_req_value: Optional[str] = Form("", alias="priceReqValue"),
    s1_enable: Optional[str] = Form("false"),
    s1_rsi_tf: Optional[str] = Form("15m"),
    s1_rsi_val: Optional[str] = Form("0"),
    s1_amount: Optional[str] = Form("0"),
    s1_rb_enable: Optional[str] = Form("false"),
    s1_rb_ratio: Optional[str] = Form("0"),
    s1_rb_amount: Optional[str] = Form("0"),
    s2_enable: Optional[str] = Form("false"),
    s2_rsi_tf: Optional[str] = Form("15m"),
    s2_rsi_val: Optional[str] = Form("0"),
    s2_amount: Optional[str] = Form("0"),
    s2_rb_enable: Optional[str] = Form("false"),
    s2_rb_ratio: Optional[str] = Form("0"),
    s2_rb_amount: Optional[str] = Form("0"),
    grid_type: Optional[str] = Form(None, alias="gridType"),
    grid_distribution: Optional[str] = Form(None, alias="gridDistribution"),
    price_lower: Optional[str] = Form(None, alias="priceLower"),
    price_upper: Optional[str] = Form(None, alias="priceUpper"),
    grid_count: Optional[str] = Form(None, alias="gridCount"),
    maker_fee_rate: Optional[str] = Form(None, alias="makerFeeRate"),
    take_profit_mode: Optional[str] = Form(None, alias="takeProfitMode"),
    take_profit_execution: Optional[str] = Form(None, alias="takeProfitExecution"),
    take_profit_value: Optional[str] = Form(None, alias="takeProfitValue"),
    stop_loss_mode: Optional[str] = Form(None, alias="stopLossMode"),
    stop_loss_execution: Optional[str] = Form(None, alias="stopLossExecution"),
    stop_loss_value: Optional[str] = Form(None, alias="stopLossValue"),
    create_behavior: Optional[str] = Form(None, alias="createBehavior"),
    terminate_behavior: Optional[str] = Form(None, alias="terminateBehavior"),
    investment_amount: Optional[str] = Form(None, alias="investmentAmount"),
    leverage: Optional[str] = Form(None, alias="leverage"),
    total_investment: Optional[str] = Form(None, alias="totalInvestment"),
    per_order_qty: Optional[str] = Form(None, alias="perOrderQty"),
) -> Dict[str, Any]:
    params = {k: v for k, v in locals().items() if v is not None}
    if not params.get("feed_mode") and params.get("feed_mode_snake"):
        params["feed_mode"] = params.get("feed_mode_snake")
    if not params.get("market_feed_mode") and params.get("market_feed_mode_snake"):
        params["market_feed_mode"] = params.get("market_feed_mode_snake")
    if not params.get("hyperliquid_dex_type") and params.get("hyperliquid_dex_type_snake"):
        params["hyperliquid_dex_type"] = params.get("hyperliquid_dex_type_snake")
    if not params.get("hyperliquid_dex_map") and params.get("hyperliquid_dex_map_snake"):
        params["hyperliquid_dex_map"] = params.get("hyperliquid_dex_map_snake")
    if not params.get("requested_task_id") and params.get("requested_task_id_camel"):
        params["requested_task_id"] = params.get("requested_task_id_camel")
    if not params.get("event_identifier") and params.get("event_identifier_snake"):
        params["event_identifier"] = params.get("event_identifier_snake")
    if not params.get("eventIdentifier") and params.get("event_identifier"):
        params["eventIdentifier"] = params.get("event_identifier")
    if not params.get("original_event_identifier") and params.get("original_event_identifier_snake"):
        params["original_event_identifier"] = params.get("original_event_identifier_snake")
    if not params.get("originalEventIdentifier") and params.get("original_event_identifier"):
        params["originalEventIdentifier"] = params.get("original_event_identifier")
    if not params.get("selected_token_id") and params.get("selected_token_id_snake"):
        params["selected_token_id"] = params.get("selected_token_id_snake")
    if not params.get("selectedTokenId") and params.get("selected_token_id"):
        params["selectedTokenId"] = params.get("selected_token_id")
    if not params.get("provider_id") and params.get("provider_id_snake"):
        params["provider_id"] = params.get("provider_id_snake")
    if not params.get("providerId") and params.get("provider_id"):
        params["providerId"] = params.get("provider_id")
    if not params.get("raw_asset_id") and params.get("raw_asset_id_snake"):
        params["raw_asset_id"] = params.get("raw_asset_id_snake")
    if not params.get("rawAssetId") and params.get("raw_asset_id"):
        params["rawAssetId"] = params.get("raw_asset_id")
    if not params.get("identifier_mode") and params.get("identifier_mode_snake"):
        params["identifier_mode"] = params.get("identifier_mode_snake")
    if not params.get("identifierMode") and params.get("identifier_mode"):
        params["identifierMode"] = params.get("identifier_mode")
    for snake_key, camel_key in (
        ("market_label_display", "marketLabelDisplay"),
        ("market_group_label", "marketGroupLabel"),
        ("market_option_label", "marketOptionLabel"),
        ("market_alias_label", "marketAliasLabel"),
    ):
        snake_shadow_key = f"{snake_key}_snake"
        if not params.get(snake_key) and params.get(snake_shadow_key):
            params[snake_key] = params.get(snake_shadow_key)
        if not params.get(camel_key) and params.get(snake_key):
            params[camel_key] = params.get(snake_key)
    if not params.get("outcome_side") and params.get("outcome_side_snake"):
        params["outcome_side"] = params.get("outcome_side_snake")
    if not params.get("outcomeSide") and params.get("outcome_side"):
        params["outcomeSide"] = params.get("outcome_side")
    if not params.get("validity_type") and params.get("validity_type_snake"):
        params["validity_type"] = params.get("validity_type_snake")
    if not params.get("validityType") and params.get("validity_type"):
        params["validityType"] = params.get("validity_type")
    if not params.get("expire_at") and params.get("expire_at_snake"):
        params["expire_at"] = params.get("expire_at_snake")
    if not params.get("expireAt") and params.get("expire_at"):
        params["expireAt"] = params.get("expire_at")
    if params.get("insufficient_funds_behavior_snake"):
        params["insufficient_funds_behavior"] = params.get("insufficient_funds_behavior_snake")
    if not params.get("insufficientFundsBehavior") and params.get("insufficient_funds_behavior"):
        params["insufficientFundsBehavior"] = params.get("insufficient_funds_behavior")
    if not params.get("pm_trigger_price_type") and params.get("pm_trigger_price_type_snake"):
        params["pm_trigger_price_type"] = params.get("pm_trigger_price_type_snake")
    if not params.get("pmTriggerPriceType") and params.get("pm_trigger_price_type"):
        params["pmTriggerPriceType"] = params.get("pm_trigger_price_type")
    if not params.get("trigger_price_type") and params.get("trigger_price_type_snake"):
        params["trigger_price_type"] = params.get("trigger_price_type_snake")
    if not params.get("triggerPriceType") and params.get("trigger_price_type"):
        params["triggerPriceType"] = params.get("trigger_price_type")
    for snake_key, camel_key in (
        ("social_media_platform", "socialMediaPlatform"),
        ("telegram_monitor_task_id", "telegramMonitorTaskId"),
        ("telegram_monitor_task_label", "telegramMonitorTaskLabel"),
        ("twitter_monitor_task_id", "twitterMonitorTaskId"),
        ("twitter_monitor_task_label", "twitterMonitorTaskLabel"),
        ("discord_monitor_task_id", "discordMonitorTaskId"),
        ("discord_monitor_task_label", "discordMonitorTaskLabel"),
    ):
        snake_shadow_key = f"{snake_key}_snake"
        if not params.get(snake_key) and params.get(snake_shadow_key):
            params[snake_key] = params.get(snake_shadow_key)
        if not params.get(camel_key) and params.get(snake_key):
            params[camel_key] = params.get(snake_key)
    if params.get("timer_initial_trigger_snake") is not None:
        params["timer_initial_trigger"] = params.get("timer_initial_trigger_snake")
    params.pop("feed_mode_snake", None)
    params.pop("market_feed_mode_snake", None)
    params.pop("hyperliquid_dex_type_snake", None)
    params.pop("hyperliquid_dex_map_snake", None)
    params.pop("requested_task_id_camel", None)
    params.pop("event_identifier_snake", None)
    params.pop("original_event_identifier_snake", None)
    params.pop("selected_token_id_snake", None)
    params.pop("provider_id_snake", None)
    params.pop("raw_asset_id_snake", None)
    params.pop("identifier_mode_snake", None)
    params.pop("market_label_display_snake", None)
    params.pop("market_group_label_snake", None)
    params.pop("market_option_label_snake", None)
    params.pop("market_alias_label_snake", None)
    params.pop("outcome_side_snake", None)
    params.pop("validity_type_snake", None)
    params.pop("expire_at_snake", None)
    params.pop("insufficient_funds_behavior_snake", None)
    params.pop("pm_trigger_price_type_snake", None)
    params.pop("trigger_price_type_snake", None)
    params.pop("social_media_platform_snake", None)
    params.pop("telegram_monitor_task_id_snake", None)
    params.pop("telegram_monitor_task_label_snake", None)
    params.pop("twitter_monitor_task_id_snake", None)
    params.pop("twitter_monitor_task_label_snake", None)
    params.pop("discord_monitor_task_id_snake", None)
    params.pop("discord_monitor_task_label_snake", None)
    params.pop("timer_initial_trigger_snake", None)

    strategy = str(params.get("strategy_name") or "")
    if strategy == "plan_both_CFswing01":
        params.setdefault("global_stop_loss_ratio", "2.0")
        params.setdefault("profit_loss_ratio", "2.0")
        params.setdefault("take_profit_ratio", "4.0")
        params.setdefault("be_trigger_roi", "2.0")
        params["be_execution_method"] = "MARKET_MONITOR"
    elif strategy in {"plan_both_grid01", "plan_both_grid02"}:
        grid_type = str(params.get("grid_type") or params.get("gridType") or "NEUTRAL").strip().upper()
        if grid_type not in {"LONG", "SHORT", "NEUTRAL"}:
            grid_type = "NEUTRAL"
        params["grid_type"] = grid_type
        if strategy == "plan_both_grid02":
            provider_id = str(
                params.get("provider_id")
                or params.get("providerId")
                or params.get("exchange")
                or "polymarket"
            ).strip().lower()
            if provider_id not in {"polymarket", "hyperliquid"}:
                provider_id = "polymarket"
            params["provider_id"] = provider_id
            params["providerId"] = provider_id
            params["exchange"] = provider_id
            params["market_type"] = "PM"
            params["marketType"] = "PM"
            create_behavior = str(
                params.get("create_behavior") or params.get("createBehavior") or "NONE"
            ).strip().upper()
            if create_behavior not in {"NONE", "MARKET"}:
                create_behavior = "NONE"
            params["create_behavior"] = "NONE" if grid_type == "NEUTRAL" else create_behavior
            params["createBehavior"] = params["create_behavior"]
            terminate_behavior = str(
                params.get("terminate_behavior") or params.get("terminateBehavior") or "KEEP_POSITION"
            ).strip().upper()
            if terminate_behavior not in {"KEEP_POSITION", "MARKET_CLOSE_ALL"}:
                terminate_behavior = "KEEP_POSITION"
            params["terminate_behavior"] = terminate_behavior
            params["terminateBehavior"] = terminate_behavior
            params["take_profit_execution"] = "MARKET"
            params["takeProfitExecution"] = "MARKET"
            params["stop_loss_execution"] = "MARKET"
            params["stopLossExecution"] = "MARKET"
            params["rsi_mode"] = "NONE"
            params["rsiMode"] = "NONE"
        elif grid_type == "NEUTRAL":
            params["create_behavior"] = "NONE"
    elif strategy == "plan_both_CFswing02":
        baseline_mode = str(
            params.get("baseline_mode")
            or params.get("baselineMode")
            or "SL_PLUS_RR"
        ).strip().upper()
        if baseline_mode not in {"SL_PLUS_RR", "TP_PLUS_RR", "SL_RATIO_PLUS_RR", "TP_RATIO_PLUS_RR"}:
            baseline_mode = "SL_PLUS_RR"
        params["baseline_mode"] = baseline_mode

        rejected = [
            key for key in (
                "global_stop_loss_ratio",
                "profit_loss_ratio",
                "take_profit_ratio",
                "be_trigger_roi",
            ) if key in params
        ]
        if rejected:
            raise HTTPException(
                status_code=400,
                detail=fi18n("ui.backend.text.cf02_unsupported_fields", {"p0": ", ".join(rejected)}),
            )

    # Expose the camelCase parameter keys used by the frontend and strategies.
    camel_case_key_map = {
        "activation_price": "activationPrice",
        "alert_mode": "alertMode",
        "task_alias": "taskAlias",
        "webhook_reservation_key": "webhookReservationKey",
        "webhook_url": "webhookUrl",
        "position_side": "positionSide",
        "spot_quantity_scope": "spotQuantityScope",
        "quote_currency": "quoteCurrency",
        "process_target_id": "processTargetId",
        "process_target_label": "processTargetLabel",
        "process_before_states": "processBeforeStates",
        "process_after_states": "processAfterStates",
        "process_compare_seconds": "processCompareSeconds",
        "formula_a": "formulaA",
        "formula_b": "formulaB",
        "comparison_mode": "comparisonMode",
        "required_count": "requiredCount",
        "strength_direction": "strengthDirection",
        "strength_threshold": "strengthThreshold",
        "strength_delay_unit": "strengthDelayUnit",
        "amount_type": "amountType",
        "audio_file": "audioFile",
        "be_execution_method": "beExecutionMethod",
        "be_method": "beMethod",
        "be_premium_rate": "bePremiumRate",
        "be_premium_type": "bePremiumType",
        "baseline_mode": "baselineMode",
        "be_trigger_roi": "beTriggerRoi",
        "callback_rate": "callbackRate",
        "callback_mode": "callbackMode",
        "callback_distance": "callbackDistance",
        "chase_interval": "chaseInterval",
        "chase_stop_type": "chaseStopType",
        "chase_stop_value": "chaseStopValue",
        "close_side": "closeSide",
        "cpm_formula": "cpmFormula",
        "cpm_mode": "cpmMode",
        "cpm_position_poll_seconds": "cpmPositionPollSeconds",
        "cpm_position_poll_smart": "cpmPositionPollSmart",
        "cpm_trigger_type": "cpmTriggerType",
        "cpm_trigger_value": "cpmTriggerValue",
        "composite_formula_tokens": "compositeFormulaTokens",
        "composite_formula_display": "compositeFormulaDisplay",
        "composite_alert_refs": "compositeAlertRefs",
        "default_execution_mode": "defaultExecutionMode",
        "delay_hours": "delayHours",
        "dist_mode": "distMode",
        "default_rr_ratio": "defaultRrRatio",
        "default_be_risk_ratio": "defaultBeRiskRatio",
        "default_sl_ratio": "defaultSlRatio",
        "default_tp_ratio": "defaultTpRatio",
        "enable_audio": "enableAudio",
        "enable_notify": "enableNotify",
        "break_even_entry_price": "entryPrice",
        "execution_method": "executionMethod",
        "execution_venue": "executionVenue",
        "execution_mode": "executionMode",
        "execution_type": "executionType",
        "feed_mode": "feedMode",
        "flip_action_main": "flipAction",
        "flip_mode": "flipMode",
        "forward_take_profit_price": "forwardTakeProfitPrice",
        "forward_be_method": "forwardBeMethod",
        "forward_be_roi": "forwardBeRoi",
        "global_stop_loss_ratio": "globalStopLossRatio",
        "grid_type": "gridType",
        "grid_distribution": "gridDistribution",
        "hyperliquid_dex_type": "hyperliquidDexType",
        "hyperliquid_dex_map": "hyperliquidDexMap",
        "identifier_mode": "identifierMode",
        "market_alias_label": "marketAliasLabel",
        "market_group_label": "marketGroupLabel",
        "market_label_display": "marketLabelDisplay",
        "market_option_label": "marketOptionLabel",
        "price_lower": "priceLower",
        "price_upper": "priceUpper",
        "grid_count": "gridCount",
        "maker_fee_rate": "makerFeeRate",
        "take_profit_mode": "takeProfitMode",
        "take_profit_value": "takeProfitValue",
        "stop_loss_mode": "stopLossMode",
        "stop_loss_value": "stopLossValue",
        "create_behavior": "createBehavior",
        "terminate_behavior": "terminateBehavior",
        "investment_amount": "investmentAmount",
        "leverage": "leverage",
        "total_investment": "totalInvestment",
        "per_order_qty": "perOrderQty",
        "handoff_type": "handoffType",
        "insufficient_funds_behavior": "insufficientFundsBehavior",
        "initial_pause": "initialPause",
        "is_once": "isOnce",
        "alert_trigger_limit": "alertTriggerLimit",
        "alert_trigger_count_mode": "alertTriggerCountMode",
        "is_smart_split": "isSmartSplit",
        "limit_execution_mode": "limitExecutionMode",
        "limit_price": "limitPrice",
        "market_slippage_type": "marketSlippageType",
        "market_slippage_value": "marketSlippageValue",
        "market_type": "marketType",
        "max_price": "maxPrice",
        "max_trigger_count": "maxTriggerCount",
        "market_feed_mode": "marketFeedMode",
        "min_price": "minPrice",
        "offset_pct": "offsetPct",
        "offset_mode": "offsetMode",
        "offset_distance": "offsetDistance",
        "oktwitter_native_chase_object": "okxNativeChaseObject",
        "oktwitter_native_chase_type": "okxNativeChaseType",
        "oktwitter_native_chase_value": "okxNativeChaseValue",
        "gate_native_stop_type": "gateNativeStopType",
        "gate_native_stop_value": "gateNativeStopValue",
        "gate_native_chase_object": "gateNativeChaseObject",
        "gate_native_chase_type": "gateNativeChaseType",
        "gate_native_chase_value": "gateNativeChaseValue",
        "chase_bbo_object": "chaseBboObject",
        "chase_bbo_type": "chaseBboType",
        "chase_bbo_value": "chaseBboValue",
        "open_execution_method": "openExecutionMethod",
        "order_price": "orderPrice",
        "order_type": "orderType",
        "order_count": "orderCount",
        "is_smart_partition": "isSmartPartition",
        "order_mode": "orderMode",
        "post_only": "postOnly",
        "price_type": "priceType",
        "pm_trigger_price_type": "pmTriggerPriceType",
        "trigger_price_type": "triggerPriceType",
        "provider_id": "providerId",
        "raw_asset_id": "rawAssetId",
        "twbp_price_range_lower": "priceRangeLower",
        "twbp_price_range_upper": "priceRangeUpper",
        "premium_rate": "premiumRate",
        "price_req_basis": "priceReqBasis",
        "price_req_condition": "priceReqCondition",
        "price_req_value": "priceReqValue",
        "premium_type": "premiumType",
        "profit_loss_ratio": "profitLossRatio",
        "relay_mode": "relayMode",
        "reverse_be_method": "reverseBeMethod",
        "reverse_be_roi": "reverseBeRoi",
        "reverse_execution_method": "reverseExecutionMethod",
        "reverse_ratio": "reverseRatio",
        "reverse_take_profit_price": "reverseTakeProfitPrice",
        "reverse_stop_method": "reverseStopMethod",
        "reverse_stop_price": "reverseStopPrice",
        "reverse_trail_ratio": "reverseTrailRatio",
        "rsi_mode": "rsiMode",
        "rsi_threshold": "rsiThreshold",
        "rsi_timeframe": "rsiTimeframe",
        "volume_threshold": "volumeThreshold",
        "volume_timeframe": "volumeTimeframe",
        "volume_unit": "volumeUnit",
        "scheduled_time_iso": "scheduledTimeISO",
        "scheduled_time_mode": "scheduledTimeMode",
        "scheduled_month": "scheduledMonth",
        "scheduled_day": "scheduledDay",
        "scheduled_hour": "scheduledHour",
        "scheduled_minute": "scheduledMinute",
        "scheduled_time_zone": "scheduledTimeZone",
        "segment_param_mode": "segmentParamMode",
        "sl_ratio": "slRatio",
        "social_media_platform": "socialMediaPlatform",
        "stop_loss_execution": "stopLossExecution",
        "stop_loss_execution_method": "stopLossExecutionMethod",
        "stop_loss_price": "stopLossPrice",
        "strangle_distance": "strangleDistance",
        "strangle_execution_type": "strangleExecutionType",
        "strangle_long_amount": "strangleLongAmount",
        "strangle_long_distance": "strangleLongDistance",
        "strangle_oco": "strangleOCO",
        "strangle_short_amount": "strangleShortAmount",
        "strangle_short_distance": "strangleShortDistance",
        "take_profit_execution": "takeProfitExecution",
        "take_profit_ratio": "takeProfitRatio",
        "target_task_id": "targetTaskId",
        "telegram_monitor_task_id": "telegramMonitorTaskId",
        "telegram_monitor_task_label": "telegramMonitorTaskLabel",
        "twitter_monitor_task_id": "twitterMonitorTaskId",
        "twitter_monitor_task_label": "twitterMonitorTaskLabel",
        "discord_monitor_task_id": "discordMonitorTaskId",
        "discord_monitor_task_label": "discordMonitorTaskLabel",
        "time_in_force": "timeInForce",
        "timeout_behavior": "timeoutBehavior",
        "timer_interval": "timerInterval",
        "timer_initial_trigger": "timerInitialTrigger",
        "total_amount": "totalAmount",
        "tp_ratio": "tpRatio",
        "twap_tail_mode": "twapTailMode",
        "twbp_tail_mode": "twbpTailMode",
        "trigger_condition": "triggerCondition",
        "trigger_price_ref": "triggerPriceRef",
        "strangle_trigger_price_ref": "strangleTriggerPriceRef",
        "trigger_freq": "triggerFreq",
        "query_delay_ms": "queryDelayMs",
        "fetch_delay_seconds": "fetchDelaySeconds",
        "calc_delay_ms": "calcDelayMs",
        "trigger_limit_mode": "triggerLimitMode",
        "trigger_price": "triggerPrice",
        "trigger_roi": "triggerRoi",
        "trigger_type": "triggerType",
        "volatility_direction": "volatilityDirection",
        "average_sample_unit": "averageSampleUnit",
        "alert_delay_unit": "alertDelayUnit",
        "trigger_cooldown_unit": "triggerCooldownUnit",
        "average_evaluation_mode": "averageEvaluationMode",
        "average_window_seconds": "averageWindowSeconds",
        "volatility_time_window": "volatilityTimeWindow",
        "price_volatility_unit": "priceVolatilityUnit",
    }
    for canonical_key, camel_case_key in camel_case_key_map.items():
        if canonical_key in params:
            params[camel_case_key] = params[canonical_key]
    params.pop("break_even_entry_price", None)

    # When flipAction and flip_action coexist, prefer explicit flip_action.
    if params.get("flip_action") is None and "flip_action_main" in params:
        params["flip_action"] = params["flip_action_main"]
    params.pop("flip_action_main", None)

    return params


