import { watch, onUnmounted } from 'vue'
import { flushAllDeferredStorageWrites } from '@/utils/deferredStorage'
import { FRONTEND_POLLING_SETTINGS_UPDATED_EVENT } from '@/composables/app/useFrontendPollingSettings'
import { ALERT_COMPOSITE_MODES } from '@/components/strategies/alert/alertOptions'

export function watchAlertLifecycle(dependencies) {
  onUnmounted(() => {
    dependencies.alertSetCompositeHoveredAlert('')
    dependencies.alertStopSymbolStableTimer()
    dependencies.alertStopPoll()
    dependencies.alertStopCompositePolling()
    dependencies.alertStopLoadingAnim()
    flushAllDeferredStorageWrites()
    if (typeof window !== 'undefined') {
      window.removeEventListener(
        FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
        dependencies.handleFrontendPollingSettingsUpdated,
      )
    }
  })

  watch(dependencies.alertMode, (newVal) => {
    const normalizedMode = dependencies.alertNormalizeMode(newVal, 'SINGLE')
    if (normalizedMode !== newVal) {
      dependencies.alertMode.value = normalizedMode
      return
    }
    const shouldApplyModeStorage = !dependencies.alertSkipNextModeStorageApply
    dependencies.alertSkipNextModeStorageApply = false
    dependencies.alertStopLoadingAnim()
    dependencies.alertResetPreviewValue()
    dependencies.alertResetPmPreviewValue()
    dependencies.alertStopSymbolStableTimer()
    if (shouldApplyModeStorage) {
      dependencies.alertApplyMarketTypeRule(normalizedMode)
      dependencies.alertApplyPriceTypeRule(normalizedMode)
      dependencies.alertApplyVolumeUnitRule(normalizedMode)
      dependencies.alertApplyVolumeQuoteCompactUnitRule(normalizedMode)
      dependencies.alertApplyTriggerCountRule(normalizedMode)
      dependencies.alertApplyTimerInitialTriggerRule(normalizedMode)
      dependencies.alertApplyTriggerCooldownRule(normalizedMode)
      dependencies.alertApplyTriggerThresholdRule(normalizedMode)
      dependencies.alertApplyTriggerConditionRule(normalizedMode)
      dependencies.alertApplyDelayRule(normalizedMode)
      dependencies.alertApplyExpiryRule(normalizedMode)
      dependencies.alertApplyNotificationPreferenceRule(normalizedMode)
      dependencies.alertApplyVolatilityWindowRule(normalizedMode)
    }

    if (!ALERT_COMPOSITE_MODES.has(normalizedMode)) {
      dependencies.alertStopCompositePolling()
      dependencies.alertResetCompositeFormulaState()
    } else {
      dependencies.alertResetCompositeFormulaState()
      dependencies.symbol.value = ''
      dependencies.alertResetVolatilityFormulaState()
      dependencies.alertStartCompositePolling()
    }

    if (dependencies.alertIsAverageMode.value) dependencies.alertNormalizeCurrentPriceType()

    if (normalizedMode === 'SCHEDULED_TIME') {
      dependencies.isOnce.value = true
      dependencies.triggerFreq.value = 1
      dependencies.expiry.value = 'FOREVER'
    }

    if (!dependencies.alertCanStartAutoPoll()) {
      dependencies.alertStopPoll()
      return
    }

    if (dependencies.pollTimer) dependencies.alertStartPoll()
  })

  watch([dependencies.selectedExchangeId, dependencies.alertEffectiveMarketType], () => {
    dependencies.alertNormalizeCurrentPriceType()
    dependencies.alertNormalizeCurrentVolumeUnit()
    if (!dependencies.pollTimer || !dependencies.alertCanStartAutoPoll()) return
    dependencies.alertCalculatePreview()
  })

  watch(dependencies.alertPriceType, () => {
    dependencies.alertNormalizeCurrentPriceType()
    if (!dependencies.alertIsPriceTypeRelevant.value) return
    dependencies.alertPersistPriceType(
      dependencies.alertMode.value,
      dependencies.alertPriceType.value,
    )
    dependencies.alertManualRefresh()
  })

  watch(
    () => dependencies.alertIsCompositeMode.value,
    (enabled) => {
      if (enabled) {
        dependencies.alertStartCompositePolling()
      } else {
        dependencies.alertSetCompositeHoveredAlert('')
        dependencies.alertStopCompositePolling()
      }
    },
    { immediate: true },
  )

  watch([dependencies.compositeFormulaInput], () => {
    if (!dependencies.alertIsCompositeMode.value) return
    dependencies.compositeFormulaConfirmed.value = false
  })

  watch(dependencies.triggerValue, (newVal) => {
    dependencies.alertPersistTriggerThreshold(dependencies.alertMode.value, newVal)
  })
}
