import {
  alertValidateObjectRequired,
  alertValidateObjectThreshold,
} from './alertSubmissionProfiles'
import { tGlobal } from '@/i18n'
import { getAppTimeZone } from '@/utils/appDateTime'
import { alertSubmitBlockReason } from '@/utils/submitValidation'
import { buildPmIdentifierSubmitFields } from '@/components/strategies/predictionMarket/pmShared'
import {
  ALERT_COMPOSITE_MODES,
  ALERT_PM_PRICE_SCALE,
  ALERT_SCHEDULED_TIME_MODES,
  ALERT_VOLATILITY_MODES,
} from '@/components/strategies/alert/alertOptions'
import { buildAlertSubmitPayload } from '@/components/strategies/alert/alertSubmitPayload'

export function useAlertSubmit(dependencies) {
  const alertHandleSubmit = async () => {
    if (dependencies.alertSubmitBlockedReason.value) {
      alertSubmitBlockReason(dependencies.alertSubmitBlockedReason.value)
      return
    }

    // 1. 必填校验
    if (!dependencies.alertIsAverageMode.value && dependencies.alertMode.value !== 'SCHEDULED_TIME' && dependencies.expiry.value === 'CUSTOM') {
      const deadline = Date.parse(dependencies.expiryTimeISO.value)
      if (!Number.isFinite(deadline) || deadline <= Date.now()) {
        return alert(tGlobal('strategy.strategy_alert.label.custom_expiry_invalid'))
      }
    }
    if (!alertValidateObjectRequired(dependencies)) return

    //  RSI 阈值校验 (现在使用 triggerValue)
    if (!alertValidateObjectThreshold(dependencies)) return
    if (
      !['RSI', 'VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(dependencies.alertMode.value) &&
      dependencies.alertMode.value !== 'FUNDING' &&
      dependencies.alertMode.value !== 'TIMER' &&
      dependencies.alertMode.value !== 'SCHEDULED_TIME' &&
      dependencies.alertMode.value !== dependencies.SOCIAL_MEDIA_ALERT_MODE &&
      dependencies.alertMode.value !== 'COMPOSITE_LOGIC'
    ) {
      if (
        dependencies.triggerValue.value === '' ||
        dependencies.triggerValue.value === null ||
        dependencies.triggerValue.value === undefined
      ) {
        return alert(tGlobal('strategy.strategy_alert.dialog.enter_trigger_threshold'))
      }
    }

    // 2. 参数组装
    let finalSymbol = ''
    if (dependencies.alertIsPredictionMarketMode.value) {
      finalSymbol = dependencies.alertPmExecutionTokenId.value
    } else if (dependencies.alertIsSocialMediaMode.value) {
      finalSymbol = `${dependencies.alertSelectedSocialMediaPlatform.value}:${dependencies.socialMediaMonitorTaskId.value}`
    } else if (
      [
        'SINGLE',
        'AVERAGE',
        'FUNDING',
        'RSI',
        'VOLUME',
        'VOLUME_VOLATILITY_SINGLE',
        'VOLATILITY_SINGLE',
      ].includes(dependencies.alertMode.value)
    )
      finalSymbol = `${dependencies.symbol.value}/${dependencies.quoteCurrency.value}`
    else if (dependencies.alertMode.value === 'TIMER') finalSymbol = 'TIMER'
    else if (dependencies.alertMode.value === 'SCHEDULED_TIME') finalSymbol = 'SCHEDULED_TIME'
    else if (ALERT_COMPOSITE_MODES.has(dependencies.alertMode.value))
      finalSymbol = dependencies.alertBuildCompositeDisplayFormula()
    else if (dependencies.alertMode.value === 'VOLATILITY_FORMULA')
      finalSymbol = dependencies.volatilityFormulaInput.value

    let finalTimerInterval = 0
    if (dependencies.alertMode.value === 'TIMER') {
      const h = parseInt(dependencies.timerHours.value || 0)
      const m = parseInt(dependencies.timerMinutes.value || 0)
      const s = parseInt(dependencies.timerSeconds.value || 0)
      finalTimerInterval = h * 3600 + m * 60 + s
    }
    const finalTimerDelayHours =
      dependencies.alertMode.value === 'TIMER'
        ? Math.max(
            0,
            (parseFloat(dependencies.timerDelayHour.value) || 0) +
              (parseFloat(dependencies.timerDelayMinute.value) || 0) / 60,
          )
        : 0

    //  具体时间模式：按通用设置时区组装一次性或循环触发参数
    let scheduledTimeISO = ''
    let scheduledTimeMode = ''
    let scheduledMonth = ''
    let scheduledDay = ''
    let scheduledHour = ''
    let scheduledMinute = ''
    let scheduledTimeZone = ''
    if (dependencies.alertMode.value === 'SCHEDULED_TIME') {
      scheduledTimeMode = dependencies.alertScheduledTimeInputMode.value
      scheduledTimeZone = getAppTimeZone()
      if (scheduledTimeMode === ALERT_SCHEDULED_TIME_MODES.ONCE) {
        const scheduledDate = dependencies.alertGetScheduledDate()
        scheduledTimeISO = scheduledDate ? scheduledDate.toISOString() : ''
      }
      if (scheduledTimeMode === ALERT_SCHEDULED_TIME_MODES.DAILY_TIME) {
        scheduledHour = dependencies.alertGetScheduledHourText()
        scheduledMinute = dependencies.alertGetScheduledMinuteText()
      }
      if (scheduledTimeMode === ALERT_SCHEDULED_TIME_MODES.HOURLY_MINUTE) {
        scheduledMinute = dependencies.alertGetScheduledMinuteText()
      }
      if (scheduledTimeMode === ALERT_SCHEDULED_TIME_MODES.MONTHLY_DAY_TIME) {
        scheduledDay = dependencies.alertGetScheduledDayCompactText()
        scheduledHour = dependencies.alertGetScheduledHourText()
        scheduledMinute = dependencies.alertGetScheduledMinuteText()
      }
      if (scheduledTimeMode === ALERT_SCHEDULED_TIME_MODES.YEARLY_DATE_TIME) {
        scheduledMonth = dependencies.alertGetScheduledMonthCompactText()
        scheduledDay = dependencies.alertGetScheduledDayCompactText()
        scheduledHour = dependencies.alertGetScheduledHourText()
        scheduledMinute = dependencies.alertGetScheduledMinuteText()
      }
    }

    // 波动模式：时间窗口
    let finalVolatilityTimeWindow = 0
    if (ALERT_VOLATILITY_MODES.has(dependencies.alertMode.value)) {
      finalVolatilityTimeWindow = dependencies.alertGetCurrentVolatilityWindowSeconds(
        dependencies.alertMode.value,
        dependencies.volumeTimeframe.value,
      )
      if (finalVolatilityTimeWindow <= 0)
        return alert(tGlobal('strategy.strategy_alert.dialog.enter_fluctuation_detection_time'))
    }

    let finalTriggerPrice = dependencies.alertNormalizeTriggerThresholdForStorage(
      dependencies.triggerValue.value,
      {
        mode: dependencies.alertMode.value,
      },
    )
    if (dependencies.alertIsPredictionMarketPriceMode.value && finalTriggerPrice) {
      const normalizedPmPrice = Number(finalTriggerPrice)
      if (Number.isFinite(normalizedPmPrice)) {
        if (normalizedPmPrice >= 1) {
          finalTriggerPrice = String(99 / ALERT_PM_PRICE_SCALE)
        } else if (normalizedPmPrice === 0) {
          finalTriggerPrice = String(1 / ALERT_PM_PRICE_SCALE)
        }
      }
    }
    if (dependencies.alertMode.value === 'COMPOSITE_LOGIC') {
      finalTriggerPrice = '1'
    } else if (dependencies.alertIsSocialMediaMode.value) {
      finalTriggerPrice = '0'
    }
    const priceVolatilityUnit = dependencies.alertMode.value === 'VOLATILITY_SINGLE'
      ? dependencies.priceVolatilityUnit.value
      : undefined
    if (finalTriggerPrice && (
      dependencies.alertMode.value === 'FUNDING' ||
      (ALERT_VOLATILITY_MODES.has(dependencies.alertMode.value) && priceVolatilityUnit !== 'USD')
    )) {
      finalTriggerPrice = (parseFloat(finalTriggerPrice) / 100).toString()
    }

    const alertDexMapPayload =
      dependencies.selectedExchangeId.value === 'hyperliquid' &&
      dependencies.alertIsSinglePairMode.value
        ? JSON.stringify(dependencies.alertHyperliquidDexMap.value)
        : undefined
    const compositeFormulaTokensPayload = dependencies.alertIsCompositeMode.value
      ? JSON.stringify(dependencies.alertCompositeTokenPayload())
      : undefined
    const compositeAlertRefsPayload = dependencies.alertIsCompositeMode.value
      ? JSON.stringify(dependencies.alertCompositeUniqueRefsPayload())
      : undefined
    const compositeFormulaDisplay = dependencies.alertIsCompositeMode.value
      ? dependencies.alertBuildCompositeDisplayFormula()
      : undefined
    const finalTriggerCondition =
      dependencies.alertMode.value === 'COMPOSITE_LOGIC'
        ? '>='
        : dependencies.triggerCondition.value
    const finalIsOnce = dependencies.alertEffectiveIsOnce.value
    const finalQueryDelayMs = dependencies.alertIsAverageMode.value
      ? dependencies.averageSampleDelayMs.value
      : dependencies.alertNormalizeQueryDelayMs(dependencies.queryDelayMs.value)
    const finalFundingFetchDelaySeconds = dependencies.alertNormalizeFetchDelaySeconds(
      dependencies.fundingFetchDelaySeconds.value,
      dependencies.ALERT_FUNDING_FETCH_DELAY_DEFAULT_SECONDS,
    )
    const finalRsiFetchDelaySeconds = dependencies.alertNormalizeFetchDelaySeconds(
      dependencies.rsiFetchDelaySeconds.value,
      dependencies.ALERT_RSI_FETCH_DELAY_DEFAULT_SECONDS,
    )
    const finalVolumeFetchDelaySeconds = dependencies.alertNormalizeFetchDelaySeconds(
      dependencies.volumeFetchDelaySeconds.value,
      dependencies.ALERT_VOLUME_FETCH_DELAY_DEFAULT_SECONDS,
    )
    const finalCompositeCalcDelayMs = dependencies.alertNormalizeCompositeCalcDelayMs(
      dependencies.compositeCalcDelayMs.value,
    )
    const finalAlertQuoteCurrency =
      dependencies.alertMode.value === 'VOLATILITY_FORMULA'
        ? dependencies.alertVolatilityFormulaQuoteCurrency.value
        : dependencies.quoteCurrency.value
    const alertPmSubmitFields = dependencies.alertIsPredictionMarketMode.value
      ? buildPmIdentifierSubmitFields({
          form: {
            eventIdentifier: dependencies.pmEventIdentifier.value,
            identifierMode: dependencies.pmIdentifierMode.value,
            outcomeSide: dependencies.pmOutcomeSide.value,
          },
          selectedOption: dependencies.alertPmSelectedOption.value,
          tokenId: dependencies.alertPmExecutionTokenId.value,
          selectedAccount: dependencies.props.selectedAccount,
        })
      : {}

    const payload = buildAlertSubmitPayload({
      finalSymbol,
      finalAlertQuoteCurrency,
      isCompositeMode: dependencies.alertIsCompositeMode.value,
      isPredictionMarketMode: dependencies.alertIsPredictionMarketMode.value,
      isSocialMediaMode: dependencies.alertIsSocialMediaMode.value,
      alertEffectiveMarketType: dependencies.alertEffectiveMarketType.value,
      alertPmSubmitFields,
      socialMediaPlatform: dependencies.alertSelectedSocialMediaPlatform.value,
      telegramMonitorTaskId: dependencies.telegramMonitorTaskId.value,
      telegramMonitorTaskLabel: dependencies.selectedTelegramMonitorTaskLabel.value,
      twitterMonitorTaskId: dependencies.twitterMonitorTaskId.value,
      twitterMonitorTaskLabel: dependencies.selectedTwitterMonitorTaskLabel.value,
      discordMonitorTaskId: dependencies.discordMonitorTaskId.value,
      discordMonitorTaskLabel: dependencies.selectedDiscordMonitorTaskLabel.value,
      isPriceTypeRelevant: dependencies.alertIsPriceTypeRelevant.value,
      alertPriceType: dependencies.alertPriceType.value,
      finalTriggerCondition,
      finalTriggerPrice,
      alertMode: dependencies.alertMode.value,
      triggerFreq: dependencies.triggerFreq.value,
      alertDelayMode: dependencies.alertDelayMode.value,
      finalQueryDelayMs,
      finalFundingFetchDelaySeconds,
      finalRsiFetchDelaySeconds,
      finalVolumeFetchDelaySeconds,
      finalCompositeCalcDelayMs,
      finalIsOnce,
      expiry: dependencies.expiry.value,
      expiryTimeISO: dependencies.expiryTimeISO.value,
      enableAudio: dependencies.enableAudio.value,
      enableNotify: dependencies.enableNotify.value,
      selectedAudio: dependencies.selectedAudio.value,
      rsiTimeframe: dependencies.rsiTimeframe.value,
      volumeTimeframe: dependencies.volumeTimeframe.value,
      volumeUnit: dependencies.volumeUnit.value,
      triggerValue: dependencies.triggerValue.value,
      finalTimerInterval,
      timerInitialTrigger: dependencies.timerInitialTrigger.value,
      finalTimerDelayHours,
      scheduledTimeISO,
      scheduledTimeMode,
      scheduledMonth,
      scheduledDay,
      scheduledHour,
      scheduledMinute,
      scheduledTimeZone,
      volatilityDirection: dependencies.volatilityDirection.value,
      priceVolatilityUnit,
      finalVolatilityTimeWindow,
      compositeFormulaTokensPayload,
      compositeAlertRefsPayload,
      compositeFormulaDisplay,
      alertDexMapPayload,
    })
    payload.convenient_quote_unit_enabled = dependencies.convenientQuoteUnitEnabled.value
    payload.convenientQuoteUnitEnabled = dependencies.convenientQuoteUnitEnabled.value
    if (dependencies.alertIsAverageMode.value) {
      payload.averageWindowSeconds = dependencies.averageWindowSeconds.value
      payload.averageEvaluationMode = dependencies.averageEvaluationMode.value
      payload.expiry = 'WINDOW'
      delete payload.expiryTimeISO
      payload.averageSampleUnit = dependencies.averageSampleUnit.value
      if (dependencies.alertIsPredictionMarketMode.value) {
        payload.alertMode = 'PM_AVERAGE'
        payload.pmAlertMode = 'PM_AVERAGE'
        payload.pm_alert_mode = 'PM_AVERAGE'
      }
    }
    dependencies.emit('submitTask', payload)

    // 3. 重置
    dependencies.symbol.value = ''
    dependencies.pmEventIdentifier.value = ''
    dependencies.telegramMonitorTaskId.value = ''
    dependencies.twitterMonitorTaskId.value = ''
    dependencies.discordMonitorTaskId.value = ''
    dependencies.alertResetVolatilityFormulaState()
    dependencies.alertResetCompositeFormulaState()
    dependencies.triggerValue.value = ''
    dependencies.alertResetPreviewValue()
    dependencies.alertResetPmPreviewValue()
    dependencies.alertStopPoll()
  }
  return { alertHandleSubmit }
}
