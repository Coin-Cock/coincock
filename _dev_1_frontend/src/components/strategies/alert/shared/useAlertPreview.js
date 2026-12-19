import { tGlobal } from '@/i18n'
import { computed } from 'vue'
import { formatAlertCompactVolumeAuto } from '@/components/strategies/shared/alertVolumeCompact'

export function useAlertPreviewDisplay(dependencies) {
  const previewLabel = computed(() => {
    if (dependencies.alertMode.value === 'FUNDING')
      return tGlobal('strategy.strategy_alert.label.funding_rate')
    if (dependencies.alertMode.value === 'RSI') return 'RSI'
    if (['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(dependencies.alertMode.value))
      return tGlobal('strategy.strategy_alert.label.volume_single_currency')
    if (dependencies.alertMode.value === 'TIMER')
      return tGlobal('strategy.strategy_alert.text.state')
    if (['VOLATILITY_SINGLE', 'VOLATILITY_FORMULA'].includes(dependencies.alertMode.value))
      return tGlobal('strategy.strategy_alert.text.current_price_slash_formula_value')
    return tGlobal('strategy.strategy_alert.text.exchange_rate_price')
  })

  const alertPreviewValue = computed(() => {
    if (dependencies.calculatedPrice.value === null && !dependencies.alertPreviewHasValue.value)
      return dependencies.loadingDots.value
    const rawText = String(dependencies.calculatedPrice.value ?? '--')
    if (
      dependencies.alertIsVolumeQuoteCompactMode(
        dependencies.alertMode.value,
        dependencies.volumeUnit.value,
      )
    ) {
      return formatAlertCompactVolumeAuto(dependencies.calculatedPrice.value, {
        fractionDigits: 3,
        fallback: rawText,
      })
    }
    return dependencies.calculatedPrice.value
  })
  return { previewLabel, alertPreviewValue }
}

export function useAlertPreviewValues(dependencies) {
  const alertStartLoadingAnim = () => {
    if (dependencies.loadingTimer) clearInterval(dependencies.loadingTimer)
    let count = 1
    dependencies.loadingDots.value = '.'
    dependencies.loadingTimer = setInterval(() => {
      count = (count % 3) + 1
      dependencies.loadingDots.value = '.'.repeat(count)
    }, 300)
  }

  const alertStopLoadingAnim = () => {
    if (dependencies.loadingTimer) {
      clearInterval(dependencies.loadingTimer)
      dependencies.loadingTimer = null
    }
  }
  return { alertStartLoadingAnim, alertStopLoadingAnim }
}

export function useAlertPreviewResults(dependencies) {
  const alertResetPreviewValue = () => {
    dependencies.alertPreviewHasValue.value = false
    dependencies.calculatedPrice.value = '--'
  }

  const alertResetPmPreviewValue = () => {
    dependencies.pmPreviewHasValue.value = false
    dependencies.pmCalculatedPrice.value = '--'
  }

  const alertSetPreviewValue = (value) => {
    dependencies.alertPreviewHasValue.value = true
    dependencies.calculatedPrice.value = value
  }

  const alertSetPmPreviewValue = (value) => {
    dependencies.pmPreviewHasValue.value = true
    dependencies.pmCalculatedPrice.value = value
  }
  return {
    alertResetPreviewValue,
    alertResetPmPreviewValue,
    alertSetPreviewValue,
    alertSetPmPreviewValue,
  }
}
