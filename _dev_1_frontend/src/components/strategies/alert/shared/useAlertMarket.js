import { watch, computed } from 'vue'
import {
  getDefaultQuoteCurrencyForExchange,
  normalizeQuoteCurrencyForExchange,
} from '@/composables/market/exchangeQuoteRules'
import {
  ALERT_MARKET_TYPE_FUTURES_ONLY_MODES,
  ALERT_MARKET_TYPE_HIDDEN_MODES,
  ALERT_MARKET_TYPE_SELECTABLE_MODES,
  ALERT_MARKET_TYPE_VALUES,
  ALERT_TRIGGER_COUNT_SINGLE_ONLY_MODES,
} from '@/components/strategies/alert/alertOptions'
import { normalizeAlertMarketType } from '@/components/strategies/alert/alertMarketRules'

export function useAlertMarketState(dependencies) {
  const alertNormalizeMarketType = normalizeAlertMarketType

  const alertShowMarketTypeControl = computed(
    () => !ALERT_MARKET_TYPE_HIDDEN_MODES.has(dependencies.alertMode.value),
  )
  const alertMarketTypeLockedToFutures = computed(() =>
    ALERT_MARKET_TYPE_FUTURES_ONLY_MODES.has(dependencies.alertMode.value),
  )
  const alertTriggerCountLockedToSingle = computed(() => {
    if (dependencies.alertMode.value === 'SCHEDULED_TIME')
      return !dependencies.alertScheduledTimeAllowsRepeated.value
    return ALERT_TRIGGER_COUNT_SINGLE_ONLY_MODES.has(dependencies.alertMode.value)
  })
  const alertEffectiveMarketType = computed(() => {
    if (ALERT_MARKET_TYPE_HIDDEN_MODES.has(dependencies.alertMode.value)) return ''
    if (ALERT_MARKET_TYPE_FUTURES_ONLY_MODES.has(dependencies.alertMode.value)) return 'FUTURES'
    if (dependencies.alertIsAverageMode.value && dependencies.marketType.value === 'PM') return 'PM'
    return alertNormalizeMarketType(
      dependencies.marketType.value,
      dependencies.userPreferredMarketType.value,
    )
  })
  const alertEffectiveIsOnce = computed(() => {
    if (alertTriggerCountLockedToSingle.value) return true
    return dependencies.isOnce.value === true
  })
  return {
    alertNormalizeMarketType,
    alertShowMarketTypeControl,
    alertMarketTypeLockedToFutures,
    alertTriggerCountLockedToSingle,
    alertEffectiveMarketType,
    alertEffectiveIsOnce,
  }
}

export function useAlertMarketPreferences(dependencies) {
  const alertUsesMarketTypeStorage = (mode) =>
    ALERT_MARKET_TYPE_SELECTABLE_MODES.has(dependencies.alertNormalizeMode(mode, 'SINGLE'))

  const alertReadStoredMarketType = (mode) => {
    if (!alertUsesMarketTypeStorage(mode)) return 'FUTURES'
    const saved = dependencies.alertReadModeScopedStorage('market_type', mode).trim().toUpperCase()
    if (mode === 'AVERAGE' && saved === 'PM' && dependencies.predictionMarketEnabled.value)
      return 'PM'
    return ALERT_MARKET_TYPE_VALUES.has(saved) ? saved : 'FUTURES'
  }

  const alertPersistMarketType = (mode, value) => {
    if (!alertUsesMarketTypeStorage(mode)) return
    const normalized =
      mode === 'AVERAGE' && value === 'PM'
        ? 'PM'
        : dependencies.alertNormalizeMarketType(value, 'FUTURES')
    dependencies.alertPersistModeScopedStorage('market_type', mode, normalized)
  }
  return { alertUsesMarketTypeStorage, alertReadStoredMarketType, alertPersistMarketType }
}

export function useAlertMarketRules(dependencies) {
  const alertApplyMarketTypeRule = (mode, preferredValue = undefined) => {
    if (ALERT_MARKET_TYPE_HIDDEN_MODES.has(mode)) {
      dependencies.marketType.value = ''
      return
    }

    if (ALERT_MARKET_TYPE_FUTURES_ONLY_MODES.has(mode)) {
      dependencies.marketType.value = 'FUTURES'
      return
    }

    const requestedMarketType =
      preferredValue !== undefined ? preferredValue : dependencies.alertReadStoredMarketType(mode)
    const nextMarketType =
      mode === 'AVERAGE' &&
      requestedMarketType === 'PM' &&
      dependencies.predictionMarketEnabled.value
        ? 'PM'
        : dependencies.alertNormalizeMarketType(requestedMarketType, 'FUTURES')
    dependencies.userPreferredMarketType.value = nextMarketType
    dependencies.marketType.value = nextMarketType
  }

  const alertNormalizeIsOnce = (value, fallback = false) => {
    if (value === undefined) return fallback
    return value === true || String(value) === 'true'
  }

  const alertApplyTriggerCountRule = (mode, preferredValue = undefined) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (
      normalizedMode === 'SCHEDULED_TIME' ||
      ALERT_TRIGGER_COUNT_SINGLE_ONLY_MODES.has(normalizedMode)
    ) {
      dependencies.isOnce.value = true
      return
    }

    if (preferredValue !== undefined) {
      dependencies.isOnce.value = alertNormalizeIsOnce(
        preferredValue,
        dependencies.isOnce.value === true,
      )
      return
    }

    dependencies.isOnce.value = dependencies.alertReadStoredTriggerCount(normalizedMode)
  }
  return { alertApplyMarketTypeRule, alertNormalizeIsOnce, alertApplyTriggerCountRule }
}

export function watchAlertMarketSelection(dependencies) {
  watch(
    [
      dependencies.selectedExchangeId,
      dependencies.quoteCurrency,
      dependencies.selectedAccountIsDemo,
      dependencies.convenientQuoteUnitEnabled,
      dependencies.marketType,
    ],
    ([exchangeId, currentQuote, accountIsDemo]) => {
      if (!dependencies.convenientQuoteUnitEnabled.value) return
      const normalizedQuote = normalizeQuoteCurrencyForExchange(
        exchangeId,
        currentQuote,
        accountIsDemo,
        dependencies.marketType.value,
      )
      if (
        normalizedQuote !==
        String(currentQuote || '')
          .trim()
          .toUpperCase()
      ) {
        dependencies.quoteCurrency.value = normalizedQuote
      }
    },
    { immediate: true },
  )

  watch(dependencies.marketType, (newVal) => {
    if (!ALERT_MARKET_TYPE_SELECTABLE_MODES.has(dependencies.alertMode.value)) return
    const normalized =
      dependencies.alertIsAverageMode.value && newVal === 'PM'
        ? 'PM'
        : dependencies.alertNormalizeMarketType(newVal, dependencies.userPreferredMarketType.value)
    dependencies.userPreferredMarketType.value = normalized
    dependencies.alertPersistMarketType(dependencies.alertMode.value, normalized)
    if (['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(dependencies.alertMode.value)) {
      dependencies.alertApplyVolumeUnitRule(dependencies.alertMode.value)
    }
    if (dependencies.alertIsAverageMode.value) dependencies.alertNormalizeCurrentPriceType()

    if (dependencies.alertCanStartAutoPoll()) {
      dependencies.alertManualRefresh()
    }
  })

  // 监听账户切换，自动调整计价单位
  watch(
    () => dependencies.props.selectedAccount,
    (newVal) => {
      if (!newVal) return
      const exchange = newVal.split('/')[0]
      if (dependencies.convenientQuoteUnitEnabled.value) {
        dependencies.quoteCurrency.value = getDefaultQuoteCurrencyForExchange(
          exchange,
          dependencies.selectedAccountIsDemo.value,
        )
      }
    },
    { immediate: true },
  )

  //  币安 USDC 自动跳转逻辑
  watch(
    [
      () => dependencies.props.selectedAccount,
      dependencies.symbol,
      dependencies.autoSwitchBinanceUsdc,
      dependencies.convenientQuoteUnitEnabled,
      dependencies.binanceUsdcPairs,
      dependencies.alertEffectiveMarketType,
    ],
    ([, newSym, , , , currentMarketType]) => {
      dependencies.applyAlertAutoSwitchBinanceUsdcQuote({
        symbolValue: String(newSym || '').toUpperCase(),
        marketTypeValue: currentMarketType,
      })
    },
    { immediate: true },
  )
}
