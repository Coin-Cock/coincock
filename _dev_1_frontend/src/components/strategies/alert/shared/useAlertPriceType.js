import { tGlobal } from '@/i18n'
import { computed } from 'vue'
import { ALERT_PRICE_TYPE_OPTIONS_MAP } from '@/components/strategies/alert/alertOptions'

export function useAlertPriceTypeAvailability(dependencies) {
  const alertNormalizePriceType = (rawValue, fallback = 'LAST') => {
    const normalized = String(rawValue || '')
      .trim()
      .toUpperCase()
    return ['LAST', 'MARK', 'INDEX', 'MID', 'ORACLE', 'BEST_BID', 'BEST_ASK'].includes(normalized)
      ? normalized
      : fallback
  }

  const alertGetAvailablePriceTypes = (exchangeId, currentMarketType) => {
    if (dependencies.alertIsPredictionMarketMode.value) {
      return ['LAST', 'MID', 'BEST_BID', 'BEST_ASK']
    }
    const key = `${String(exchangeId || '')
      .trim()
      .toLowerCase()}|${String(currentMarketType || '')
      .trim()
      .toUpperCase()}`
    const types = ALERT_PRICE_TYPE_OPTIONS_MAP[key]
    return Array.isArray(types) && types.length ? [...types] : ['LAST']
  }

  const alertPriceTypeRelevantModes = new Set([
    'SINGLE',
    'RELATIVE_STRENGTH',
    'AVERAGE',
    'VOLATILITY_SINGLE',
    'VOLATILITY_FORMULA',
    'PM_PRICE',
    'PM_VOLATILITY',
  ])
  return { alertNormalizePriceType, alertGetAvailablePriceTypes, alertPriceTypeRelevantModes }
}

export function useAlertPriceTypeChoices(dependencies) {
  const alertAvailablePriceTypes = computed(() =>
    dependencies.alertGetAvailablePriceTypes(
      dependencies.selectedExchangeId.value,
      dependencies.alertEffectiveMarketType.value || dependencies.marketType.value,
    ),
  )
  return { alertAvailablePriceTypes }
}

export function useAlertPriceTypePreferences(dependencies) {
  const alertUsesPriceTypeStorage = (mode) =>
    dependencies.alertPriceTypeRelevantModes.has(dependencies.alertNormalizeMode(mode, 'SINGLE'))

  const alertReadStoredPriceType = (mode) => {
    if (!alertUsesPriceTypeStorage(mode)) return 'LAST'
    return dependencies.alertNormalizePriceType(
      dependencies.alertReadModeScopedStorage('price_type', mode),
      'LAST',
    )
  }

  const alertPersistPriceType = (mode, value) => {
    if (!alertUsesPriceTypeStorage(mode)) return
    dependencies.alertPersistModeScopedStorage(
      'price_type',
      mode,
      dependencies.alertNormalizePriceType(value, 'LAST'),
    )
  }
  return { alertUsesPriceTypeStorage, alertReadStoredPriceType, alertPersistPriceType }
}

export function useAlertPriceTypeControl(dependencies) {
  const alertNormalizeCurrentPriceType = () => {
    const available = dependencies.alertAvailablePriceTypes.value
    const fallback = available[0] || 'LAST'
    const normalized = dependencies.alertNormalizePriceType(
      dependencies.alertPriceType.value,
      fallback,
    )
    dependencies.alertPriceType.value = available.includes(normalized) ? normalized : fallback
  }

  const alertApplyPriceTypeRule = (mode, preferredValue = undefined) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (!dependencies.alertUsesPriceTypeStorage(normalizedMode)) {
      dependencies.alertPriceType.value = 'LAST'
      return
    }
    const nextValue =
      preferredValue !== undefined
        ? dependencies.alertNormalizePriceType(preferredValue, 'LAST')
        : dependencies.alertReadStoredPriceType(normalizedMode)
    dependencies.alertPriceType.value = nextValue
    alertNormalizeCurrentPriceType()
  }

  const ALERT_PM_PRICE_TYPE_LABEL_KEY_MAP = Object.freeze({
    LAST: 'strategy.strategy_alert.text.price_type_last_short',
    MID: 'strategy.strategy_alert.text.price_type_mid_short',
    BEST_BID: 'ui.app.text.prediction_markets_best_bid_label',
    BEST_ASK: 'ui.app.text.prediction_markets_best_ask_label',
  })

  const alertPriceTypeLabel = computed(() => {
    if (dependencies.alertIsPredictionMarketMode.value) {
      return tGlobal(
        ALERT_PM_PRICE_TYPE_LABEL_KEY_MAP[dependencies.alertPriceType.value] ||
          ALERT_PM_PRICE_TYPE_LABEL_KEY_MAP.LAST,
      )
    }
    const keyMap = {
      LAST: 'strategy.strategy_alert.text.price_type_last_short',
      MARK: 'strategy.strategy_alert.text.price_type_mark_short',
      INDEX: 'strategy.strategy_alert.text.price_type_index_short',
      MID: 'strategy.strategy_alert.text.price_type_mid_short',
      ORACLE: 'strategy.strategy_alert.text.price_type_oracle_short',
      BEST_BID: 'ui.app.text.prediction_markets_best_bid_label',
      BEST_ASK: 'ui.app.text.prediction_markets_best_ask_label',
    }
    return tGlobal(keyMap[dependencies.alertPriceType.value] || keyMap.LAST)
  })

  const alertCanTogglePriceType = computed(
    () =>
      dependencies.alertIsPriceTypeRelevant.value &&
      dependencies.alertAvailablePriceTypes.value.length > 1,
  )

  const alertCyclePriceType = () => {
    if (!alertCanTogglePriceType.value) return
    const available = dependencies.alertAvailablePriceTypes.value
    const currentIndex = available.indexOf(dependencies.alertPriceType.value)
    const nextIndex = currentIndex >= 0 ? (currentIndex + 1) % available.length : 0
    dependencies.alertPriceType.value = available[nextIndex] || available[0] || 'LAST'
  }
  return {
    alertNormalizeCurrentPriceType,
    alertApplyPriceTypeRule,
    ALERT_PM_PRICE_TYPE_LABEL_KEY_MAP,
    alertPriceTypeLabel,
    alertCanTogglePriceType,
    alertCyclePriceType,
  }
}
