const resolveAlertFetchDelaySeconds = ({
  alertMode,
  finalFundingFetchDelaySeconds,
  finalRsiFetchDelaySeconds,
  finalVolumeFetchDelaySeconds,
}) => {
  if (alertMode === 'FUNDING') return finalFundingFetchDelaySeconds
  if (alertMode === 'RSI') return finalRsiFetchDelaySeconds
  if (['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(alertMode)) {
    return finalVolumeFetchDelaySeconds
  }
  return undefined
}

export const buildAlertSubmitPayload = ({
  finalSymbol,
  finalAlertQuoteCurrency,
  isCompositeMode,
  isPredictionMarketMode,
  isSocialMediaMode,
  alertEffectiveMarketType,
  alertPmSubmitFields,
  socialMediaPlatform,
  telegramMonitorTaskId,
  telegramMonitorTaskLabel,
  twitterMonitorTaskId,
  twitterMonitorTaskLabel,
  discordMonitorTaskId,
  discordMonitorTaskLabel,
  isPriceTypeRelevant,
  alertPriceType,
  finalTriggerCondition,
  finalTriggerPrice,
  alertMode,
  triggerFreq,
  alertDelayMode,
  finalQueryDelayMs,
  finalFundingFetchDelaySeconds,
  finalRsiFetchDelaySeconds,
  finalVolumeFetchDelaySeconds,
  finalCompositeCalcDelayMs,
  finalIsOnce,
  expiry,
  expiryTimeISO,
  enableAudio,
  enableNotify,
  selectedAudio,
  rsiTimeframe,
  volumeTimeframe,
  volumeUnit,
  triggerValue,
  finalTimerInterval,
  timerInitialTrigger,
  finalTimerDelayHours,
  scheduledTimeISO,
  scheduledTimeMode,
  scheduledMonth,
  scheduledDay,
  scheduledHour,
  scheduledMinute,
  scheduledTimeZone,
  volatilityDirection,
  priceVolatilityUnit,
  finalVolatilityTimeWindow,
  compositeFormulaTokensPayload,
  compositeAlertRefsPayload,
  compositeFormulaDisplay,
  alertDexMapPayload,
}) => {
  const fetchDelaySeconds = resolveAlertFetchDelaySeconds({
    alertMode,
    finalFundingFetchDelaySeconds,
    finalRsiFetchDelaySeconds,
    finalVolumeFetchDelaySeconds,
  })

  const normalizedSocialMediaPlatform = String(socialMediaPlatform || '').trim().toUpperCase()
  const isTelegramSocialMediaPlatform = normalizedSocialMediaPlatform === 'TELEGRAM'
  const isTwitterSocialMediaPlatform = normalizedSocialMediaPlatform === 'TWITTER'
  const isDiscordSocialMediaPlatform = normalizedSocialMediaPlatform === 'DISCORD'

  return {
    strategy_name: 'alert',
    symbol: finalSymbol,
    quoteCurrency:
      isCompositeMode || isPredictionMarketMode || isSocialMediaMode
        ? undefined
        : finalAlertQuoteCurrency,
    quote_currency:
      isCompositeMode || isPredictionMarketMode || isSocialMediaMode
        ? undefined
        : finalAlertQuoteCurrency,
    marketType: isSocialMediaMode
      ? undefined
      : isPredictionMarketMode
        ? 'PM'
        : alertEffectiveMarketType || undefined,
    market_type: isSocialMediaMode
      ? undefined
      : isPredictionMarketMode
        ? 'PM'
        : alertEffectiveMarketType || undefined,
    ...(isPredictionMarketMode ? alertPmSubmitFields : {}),
    socialMediaPlatform: isSocialMediaMode ? socialMediaPlatform : undefined,
    social_media_platform: isSocialMediaMode ? socialMediaPlatform : undefined,
    telegramMonitorTaskId: isSocialMediaMode && isTelegramSocialMediaPlatform ? telegramMonitorTaskId : undefined,
    telegram_monitor_task_id: isSocialMediaMode && isTelegramSocialMediaPlatform ? telegramMonitorTaskId : undefined,
    telegramMonitorTaskLabel: isSocialMediaMode && isTelegramSocialMediaPlatform ? telegramMonitorTaskLabel : undefined,
    telegram_monitor_task_label: isSocialMediaMode && isTelegramSocialMediaPlatform ? telegramMonitorTaskLabel : undefined,
    twitterMonitorTaskId: isSocialMediaMode && isTwitterSocialMediaPlatform ? twitterMonitorTaskId : undefined,
    twitter_monitor_task_id: isSocialMediaMode && isTwitterSocialMediaPlatform ? twitterMonitorTaskId : undefined,
    twitterMonitorTaskLabel: isSocialMediaMode && isTwitterSocialMediaPlatform ? twitterMonitorTaskLabel : undefined,
    twitter_monitor_task_label: isSocialMediaMode && isTwitterSocialMediaPlatform ? twitterMonitorTaskLabel : undefined,
    discordMonitorTaskId: isSocialMediaMode && isDiscordSocialMediaPlatform ? discordMonitorTaskId : undefined,
    discord_monitor_task_id: isSocialMediaMode && isDiscordSocialMediaPlatform ? discordMonitorTaskId : undefined,
    discordMonitorTaskLabel: isSocialMediaMode && isDiscordSocialMediaPlatform ? discordMonitorTaskLabel : undefined,
    discord_monitor_task_label: isSocialMediaMode && isDiscordSocialMediaPlatform ? discordMonitorTaskLabel : undefined,
    feedMode: isSocialMediaMode ? 'NONE' : undefined,
    feed_mode: isSocialMediaMode ? 'NONE' : undefined,
    marketFeedMode: isSocialMediaMode ? 'NONE' : undefined,
    market_feed_mode: isSocialMediaMode ? 'NONE' : undefined,
    priceType: isPriceTypeRelevant ? alertPriceType : undefined,
    price_type: isPriceTypeRelevant ? alertPriceType : undefined,
    triggerCondition: finalTriggerCondition,
    triggerPrice: finalTriggerPrice,
    alertMode,
    pmAlertMode: isPredictionMarketMode ? alertMode : undefined,
    pm_alert_mode: isPredictionMarketMode ? alertMode : undefined,
    pmPriceType: isPredictionMarketMode ? alertPriceType : undefined,
    pm_price_type: isPredictionMarketMode ? alertPriceType : undefined,
    triggerFreq,
    queryDelayMs: alertDelayMode === 'QUERY_MS' ? finalQueryDelayMs : undefined,
    query_delay_ms: alertDelayMode === 'QUERY_MS' ? finalQueryDelayMs : undefined,
    fetchDelaySeconds,
    fetch_delay_seconds: fetchDelaySeconds,
    calcDelayMs: alertDelayMode === 'CALC_MS' ? finalCompositeCalcDelayMs : undefined,
    calc_delay_ms: alertDelayMode === 'CALC_MS' ? finalCompositeCalcDelayMs : undefined,
    isOnce: finalIsOnce,
    expiry,
    expiryTimeISO: expiry === 'CUSTOM' ? expiryTimeISO : undefined,
    enableAudio,
    enableNotify,
    audioFile: selectedAudio,
    rsiTimeframe,
    volumeTimeframe,
    volumeUnit,
    volume_unit: volumeUnit,
    rsiThreshold: alertMode === 'RSI' ? triggerValue : 0,
    volumeThreshold: alertMode === 'VOLUME' ? finalTriggerPrice : 0,
    timerInterval: finalTimerInterval,
    timerInitialTrigger: alertMode === 'TIMER' ? timerInitialTrigger : undefined,
    timer_initial_trigger: alertMode === 'TIMER' ? timerInitialTrigger : undefined,
    delayHours: alertMode === 'TIMER' ? finalTimerDelayHours : undefined,
    delay_hours: alertMode === 'TIMER' ? finalTimerDelayHours : undefined,
    scheduledTimeISO,
    scheduledTimeMode,
    scheduledMonth,
    scheduledDay,
    scheduledHour,
    scheduledMinute,
    scheduledTimeZone,
    volatilityDirection,
    ...(priceVolatilityUnit && { priceVolatilityUnit }),
    volatilityTimeWindow: finalVolatilityTimeWindow,
    compositeFormulaTokens: compositeFormulaTokensPayload,
    composite_formula_tokens: compositeFormulaTokensPayload,
    compositeAlertRefs: compositeAlertRefsPayload,
    composite_alert_refs: compositeAlertRefsPayload,
    compositeFormulaDisplay,
    composite_formula_display: compositeFormulaDisplay,
    hyperliquidDexMap: alertDexMapPayload,
    hyperliquid_dex_map: alertDexMapPayload,
  }
}
