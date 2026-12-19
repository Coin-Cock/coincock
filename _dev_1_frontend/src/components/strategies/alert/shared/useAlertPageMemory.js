import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { createTradePairConfigBindings } from '@/composables/user/tradePairConfigBindings'
import { computed } from 'vue'
import {
  ALERT_MARKET_TYPE_FUTURES_ONLY_MODES,
  ALERT_MARKET_TYPE_HIDDEN_MODES,
} from '@/components/strategies/alert/alertOptions'

export function useAlertPageMemory(dependencies) {
  const alertRememberedMarketType = computed({
    get: () => dependencies.marketType.value,
    set: (value) => dependencies.alertApplyMarketTypeRule(dependencies.alertMode.value, value),
  })

  usePageConfigMemory(
    'strategy:alert',
    {
      'alert.alertMode': dependencies.alertMode,
      marketType: {
        source: alertRememberedMarketType,
        available: () => !ALERT_MARKET_TYPE_HIDDEN_MODES.has(dependencies.alertMode.value),
        allowed: () =>
          ALERT_MARKET_TYPE_FUTURES_ONLY_MODES.has(dependencies.alertMode.value)
            ? ['FUTURES']
            : dependencies.alertIsAverageMode.value && dependencies.predictionMarketEnabled.value
              ? ['FUTURES', 'SPOT', 'PM']
              : ['FUTURES', 'SPOT'],
      },
      ...createTradePairConfigBindings(dependencies.symbol, dependencies.quoteCurrency, {
        available: () => dependencies.alertIsSinglePairMode.value,
        resolveQuote: (value) =>
          dependencies.resolveAlertAutoSwitchBinanceUsdcQuote({ quoteValue: value }) || value,
      }),
      triggerPriceRef: {
        source: dependencies.alertPriceType,
        allowed: () => dependencies.alertAvailablePriceTypes.value,
        available: () => dependencies.alertIsPriceTypeRelevant.value,
      },
      'alert.pmPriceType': dependencies.pmPriceType,
      'alert.triggerCondition': dependencies.triggerCondition,
      'alert.priceVolatilityUnit': {
        source: dependencies.priceVolatilityUnit,
        allowed: ['PERCENT', 'USD'],
      },
      'alert.queryDelayMs': dependencies.queryDelayMs,
      'alert.fundingFetchDelaySeconds': dependencies.fundingFetchDelaySeconds,
      'alert.rsiFetchDelaySeconds': dependencies.rsiFetchDelaySeconds,
      'alert.volumeFetchDelaySeconds': dependencies.volumeFetchDelaySeconds,
      'alert.compositeCalcDelayMs': dependencies.compositeCalcDelayMs,
      'alert.volumeUnit': dependencies.volumeUnit,
      'alert.volumeQuoteCompactUnit': dependencies.volumeQuoteCompactUnit,
      'alert.expiry': dependencies.expiry,
      'alert.expiryTimeISO': dependencies.expiryTimeISO,
      'alert.enableAudio': dependencies.enableAudio,
      'alert.enableNotify': dependencies.enableNotify,
      'alert.selectedAudio': dependencies.selectedAudio,
      'alert.averageWindowParts': dependencies.averageWindowParts,
      'alert.averageSampleUnit': dependencies.averageSampleUnit,
      'alert.averageSampleValue': dependencies.averageSampleValue,
      'alert.averageEvaluationMode': dependencies.averageEvaluationMode,
      rsiTimeframe: dependencies.rsiTimeframe,
      rsiThreshold: dependencies.rsiThreshold,
      'alert.volumeTimeframe': dependencies.volumeTimeframe,
      'alert.timerHours': dependencies.timerHours,
      'alert.timerMinutes': dependencies.timerMinutes,
      'alert.timerSeconds': dependencies.timerSeconds,
      'alert.timerInitialTrigger': dependencies.timerInitialTrigger,
      'alert.scheduledYear': dependencies.scheduledYear,
      'alert.scheduledMonth': dependencies.scheduledMonth,
      'alert.scheduledDay': dependencies.scheduledDay,
      'alert.scheduledHour': dependencies.scheduledHour,
      'alert.scheduledMinute': dependencies.scheduledMinute,
      'alert.compositeFormulaInput': dependencies.compositeFormulaInput,
      'alert.socialMediaPlatform': dependencies.socialMediaPlatform,
      'alert.timerDelayHour': dependencies.timerDelayHour,
      'alert.timerDelayMinute': dependencies.timerDelayMinute,
      'alert.triggerFreq': dependencies.triggerFreq,
      'alert.triggerValue': dependencies.triggerValue,
      'alert.volatilityDirection': dependencies.volatilityDirection,
      'alert.volatilityFormulaInput': dependencies.volatilityFormulaInput,
      'alert.volatilityMin': dependencies.volatilityMin,
      'alert.volatilitySec': dependencies.volatilitySec,
    },
    { enabled: () => dependencies.props.mode !== 'EMBEDDED' },
  )
  return { alertRememberedMarketType }
}
