import { watch } from 'vue'
import { scheduleDeferredStorageRemoval } from '@/utils/deferredStorage'
import {
  FRONTEND_POLLING_KEYS,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import {
  ALERT_COMPOSITE_MODES,
  PM_ALERT_MODE_VALUES,
} from '@/components/strategies/alert/alertOptions'
import {
  ALERT_PM_IDENTIFIER_MODE_STORAGE_KEY,
  ALERT_PM_OUTCOME_SIDE_STORAGE_KEY,
} from '@/components/strategies/alert/alertStorage'

export function useAlertPollingEligibility(dependencies) {
  const alertCollectSymbolsForMode = (mode = dependencies.alertMode.value) => {
    const symbols = new Set()
    if (
      [
        'SINGLE',
        'AVERAGE',
        'VOLATILITY_SINGLE',
        'VOLUME_VOLATILITY_SINGLE',
        'FUNDING',
        'RSI',
        'VOLUME',
      ].includes(mode)
    ) {
      const sym = String(dependencies.symbol.value || '')
        .trim()
        .toUpperCase()
      if (sym) symbols.add(sym)
      return symbols
    }
    if (mode === 'VOLATILITY_FORMULA') {
      return dependencies.alertExtractVolatilityFormulaSymbols(
        dependencies.volatilityFormulaInput.value,
      )
    }
    return symbols
  }

  const alertCanStartAutoPoll = () => {
    const mode = dependencies.alertMode.value
    if (!dependencies.props.selectedAccount) return false
    if (!dependencies.alertTradePairCompleteForSubmit.value) return false
    if (dependencies.alertSubmitBlocked.value) return false
    if (['TIMER', 'SCHEDULED_TIME'].includes(mode)) return false
    if (ALERT_COMPOSITE_MODES.has(mode)) return false
    if (dependencies.alertIsPredictionMarketMode.value) {
      return Boolean(dependencies.alertPmExecutionTokenId.value)
    }

    const symbols = alertCollectSymbolsForMode(mode)
    return symbols.size > 0
  }
  return { alertCollectSymbolsForMode, alertCanStartAutoPoll }
}

export function useAlertPolling(dependencies) {
  const alertStartPoll = () => {
    alertStopPoll()
    if (!dependencies.alertCanStartAutoPoll()) return
    dependencies.alertCalculatePreview()
    dependencies.pollTimer = setInterval(
      dependencies.alertCalculatePreview,
      getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.LIVE_PRICE),
    )
  }

  const alertStopPoll = () => {
    if (dependencies.pollTimer) {
      clearInterval(dependencies.pollTimer)
      dependencies.pollTimer = null
    }
  }

  const alertStopSymbolStableTimer = () => {
    if (dependencies.symbolStableTimer) {
      clearTimeout(dependencies.symbolStableTimer)
      dependencies.symbolStableTimer = null
    }
  }

  const handleFrontendPollingSettingsUpdated = () => {
    if (dependencies.pollTimer) alertStartPoll()
    if (dependencies.compositePollTimer) dependencies.alertStartCompositePolling()
  }

  const alertScheduleStableTrigger = () => {
    alertStopSymbolStableTimer()
    alertStopPoll()
    if (!dependencies.alertCanStartAutoPoll()) return
    dependencies.symbolStableTimer = setTimeout(() => {
      dependencies.symbolStableTimer = null
      alertStartPoll()
    }, dependencies.ALERT_SYMBOL_STABLE_MS)
  }

  const alertManualRefresh = () => {
    alertStopSymbolStableTimer()
    alertStartPoll()
  }
  return {
    alertStartPoll,
    alertStopPoll,
    alertStopSymbolStableTimer,
    handleFrontendPollingSettingsUpdated,
    alertScheduleStableTrigger,
    alertManualRefresh,
  }
}

export function watchAlertPreviewInputs(dependencies) {
  watch([dependencies.symbol, dependencies.volatilityFormulaInput], () => {
    dependencies.alertStopLoadingAnim()
    dependencies.alertResetPreviewValue()
    if (dependencies.skipNextStableTrigger) {
      dependencies.skipNextStableTrigger = false
      return
    }
    dependencies.alertScheduleStableTrigger()
  })

  watch(
    [dependencies.pmEventIdentifier, dependencies.pmOutcomeSide, dependencies.pmIdentifierMode],
    () => {
      if (!dependencies.alertIsPredictionMarketMode.value) return
      dependencies.alertStopLoadingAnim()
      dependencies.alertResetPreviewValue()
      dependencies.alertResetPmPreviewValue()
      if (dependencies.skipNextStableTrigger) {
        dependencies.skipNextStableTrigger = false
        return
      }
      dependencies.alertScheduleStableTrigger()
    },
  )

  watch(dependencies.pmOutcomeSide, (value) => {
    if (!dependencies.alertIsPredictionMarketMode.value) return
    if (dependencies.alertPmIsTokenIdMode.value) return
    const normalized = dependencies.alertNormalizePmOutcomeSide(value)
    dependencies.alertLastPmUrlOutcomeSide.value = normalized
    dependencies.alertScheduleStorageWrite(ALERT_PM_OUTCOME_SIDE_STORAGE_KEY, normalized)
  })

  watch(
    dependencies.pmIdentifierMode,
    (value) => {
      const normalizedMode = dependencies.alertNormalizePmIdentifierMode(value)
      dependencies.pmIdentifierMode.value = normalizedMode
      if (typeof localStorage !== 'undefined') {
        localStorage.setItem(ALERT_PM_IDENTIFIER_MODE_STORAGE_KEY, normalizedMode)
      }
      if (normalizedMode === 'TOKEN_ID') {
        dependencies.pmOutcomeSide.value = ''
      }
    },
    { immediate: true },
  )

  watch([dependencies.quoteCurrency, () => dependencies.props.selectedAccount], () => {
    if (!dependencies.props.selectedAccount) {
      dependencies.alertStopSymbolStableTimer()
      dependencies.alertStopPoll()
      dependencies.alertResetPreviewValue()
      dependencies.alertResetPmPreviewValue()
      return
    }
    if (dependencies.alertSubmitBlocked.value) {
      dependencies.alertStopSymbolStableTimer()
      dependencies.alertStopPoll()
      dependencies.alertResetPreviewValue()
      dependencies.alertResetPmPreviewValue()
      return
    }
    if (dependencies.pollTimer) dependencies.alertCalculatePreview()
  })

  watch(
    () => dependencies.alertSubmitBlocked.value,
    (blocked) => {
      if (blocked) {
        dependencies.alertStopLoadingAnim()
        dependencies.alertStopSymbolStableTimer()
        dependencies.alertStopPoll()
        dependencies.alertResetPreviewValue()
        dependencies.alertResetPmPreviewValue()
        return
      }
      if (!dependencies.props.selectedAccount) return
      if (!dependencies.alertCanStartAutoPoll()) return
      dependencies.alertManualRefresh()
    },
  )

  watch(
    dependencies.predictionMarketEnabled,
    (enabled) => {
      if (enabled) return
      scheduleDeferredStorageRemoval('alert_mode_default')
      if (typeof localStorage !== 'undefined') {
        localStorage.removeItem('alert_mode_default')
      }
      if (!PM_ALERT_MODE_VALUES.has(dependencies.alertMode.value)) return
      dependencies.alertMode.value = 'SINGLE'
    },
    { immediate: true },
  )

  watch(dependencies.volatilityFormulaConfirmed, () => {
    if (!['VOLATILITY_FORMULA'].includes(dependencies.alertMode.value)) return
    if (dependencies.pollTimer) dependencies.alertCalculatePreview()
  })
}
