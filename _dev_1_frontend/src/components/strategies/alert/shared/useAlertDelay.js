import { computed } from 'vue'
import { alertDelayDefaultMs } from './alertDurationUnits'
import { ALERT_COMPOSITE_MODES } from '@/components/strategies/alert/alertOptions'

export function useAlertDelayMode(dependencies) {
  const alertDelayQueryModes = new Set([
    'SINGLE',
    'AVERAGE',
    'VOLATILITY_SINGLE',
    'VOLATILITY_FORMULA',
    'PM_PRICE',
    'PM_VOLATILITY',
    dependencies.SOCIAL_MEDIA_ALERT_MODE,
  ])
  const alertDelayCompositeModes = new Set(['COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC'])
  const alertIsPriceTypeRelevant = computed(() =>
    dependencies.alertPriceTypeRelevantModes.has(dependencies.alertMode.value),
  )
  const alertUsesPricePolling = computed(() =>
    alertDelayQueryModes.has(dependencies.alertMode.value),
  )
  const alertHideDelayControl = computed(() =>
    ['TIMER', 'SCHEDULED_TIME'].includes(
      String(dependencies.alertMode.value || '')
        .trim()
        .toUpperCase(),
    ),
  )
  const alertTriggerCooldownLocked = computed(() =>
    ALERT_COMPOSITE_MODES.has(dependencies.alertMode.value),
  )
  const alertDelayMode = computed(() => {
    if (alertDelayQueryModes.has(dependencies.alertMode.value)) return 'QUERY_MS'
    if (dependencies.alertMode.value === 'FUNDING') return 'FUNDING_FETCH_SECONDS'
    if (dependencies.alertMode.value === 'RSI') return 'RSI_FETCH_SECONDS'
    if (['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(dependencies.alertMode.value))
      return 'VOLUME_FETCH_SECONDS'
    if (alertDelayCompositeModes.has(dependencies.alertMode.value)) return 'CALC_MS'
    return 'DISABLED'
  })
  const alertUsesDelaySetting = computed(() => alertDelayMode.value !== 'DISABLED')
  return {
    alertDelayQueryModes,
    alertDelayCompositeModes,
    alertIsPriceTypeRelevant,
    alertUsesPricePolling,
    alertHideDelayControl,
    alertTriggerCooldownLocked,
    alertDelayMode,
    alertUsesDelaySetting,
  }
}

export function useAlertDelayPreferences(dependencies) {
  const alertNormalizeQueryDelayMs = (
    rawValue,
    fallback = dependencies.ALERT_QUERY_DELAY_DEFAULT_MS,
  ) => {
    const parsed = Number.parseInt(rawValue, 10)
    return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback
  }

  const alertNormalizeFetchDelaySeconds = (
    rawValue,
    fallback = dependencies.ALERT_FUNDING_FETCH_DELAY_DEFAULT_SECONDS,
  ) => {
    const parsed = Number.parseFloat(rawValue)
    return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback
  }

  const alertNormalizeCompositeCalcDelayMs = (
    rawValue,
    fallback = dependencies.ALERT_COMPOSITE_CALC_DELAY_DEFAULT_MS,
  ) => {
    const parsed = Number.parseInt(rawValue, 10)
    return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback
  }

  const alertUsesDelayStorage = (mode) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    return (
      dependencies.alertDelayQueryModes.has(normalizedMode) ||
      normalizedMode === 'FUNDING' ||
      normalizedMode === 'RSI' ||
      normalizedMode === 'VOLUME' ||
      normalizedMode === 'VOLUME_VOLATILITY_SINGLE' ||
      dependencies.alertDelayCompositeModes.has(normalizedMode)
    )
  }

  const alertNormalizeDelayValueByMode = (mode, rawValue) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (dependencies.alertDelayQueryModes.has(normalizedMode)) {
      return String(alertNormalizeQueryDelayMs(rawValue, alertDelayDefaultMs(normalizedMode)))
    }
    if (normalizedMode === 'FUNDING') {
      return String(
        alertNormalizeFetchDelaySeconds(
          rawValue,
          dependencies.ALERT_FUNDING_FETCH_DELAY_DEFAULT_SECONDS,
        ),
      )
    }
    if (normalizedMode === 'RSI') {
      return String(
        alertNormalizeFetchDelaySeconds(
          rawValue,
          dependencies.ALERT_RSI_FETCH_DELAY_DEFAULT_SECONDS,
        ),
      )
    }
    if (normalizedMode === 'VOLUME' || normalizedMode === 'VOLUME_VOLATILITY_SINGLE') {
      return String(
        alertNormalizeFetchDelaySeconds(
          rawValue,
          dependencies.ALERT_VOLUME_FETCH_DELAY_DEFAULT_SECONDS,
        ),
      )
    }
    if (dependencies.alertDelayCompositeModes.has(normalizedMode)) {
      return String(alertNormalizeCompositeCalcDelayMs(rawValue))
    }
    return ''
  }

  const alertReadStoredDelayValue = (mode) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (!alertUsesDelayStorage(normalizedMode)) return ''
    return alertNormalizeDelayValueByMode(
      normalizedMode,
      dependencies.alertReadModeScopedStorage('delay', normalizedMode),
    )
  }

  const alertPersistDelayValue = (mode, value) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (!alertUsesDelayStorage(normalizedMode) || normalizedMode === 'AVERAGE') return
    dependencies.alertPersistModeScopedStorage(
      'delay',
      normalizedMode,
      alertNormalizeDelayValueByMode(normalizedMode, value),
    )
  }

  const alertApplyDelayRule = (mode, preferredValue = undefined) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (!alertUsesDelayStorage(normalizedMode)) return
    if (normalizedMode === 'AVERAGE') {
      if (preferredValue !== undefined) dependencies.setAverageSampleDelayMs(preferredValue)
      return
    }
    const nextValue =
      preferredValue !== undefined
        ? alertNormalizeDelayValueByMode(normalizedMode, preferredValue)
        : alertReadStoredDelayValue(normalizedMode)
    if (normalizedMode === 'FUNDING') {
      dependencies.fundingFetchDelaySeconds.value = nextValue
      return
    }
    if (normalizedMode === 'RSI') {
      dependencies.rsiFetchDelaySeconds.value = nextValue
      return
    }
    if (normalizedMode === 'VOLUME' || normalizedMode === 'VOLUME_VOLATILITY_SINGLE') {
      dependencies.volumeFetchDelaySeconds.value = nextValue
      return
    }
    if (dependencies.alertDelayCompositeModes.has(normalizedMode)) {
      dependencies.compositeCalcDelayMs.value = nextValue
      return
    }
    dependencies.queryDelayMs.value = nextValue
  }
  return {
    alertNormalizeQueryDelayMs,
    alertNormalizeFetchDelaySeconds,
    alertNormalizeCompositeCalcDelayMs,
    alertUsesDelayStorage,
    alertNormalizeDelayValueByMode,
    alertReadStoredDelayValue,
    alertPersistDelayValue,
    alertApplyDelayRule,
  }
}

export function useAlertDelayControl(dependencies) {
  const alertDelayLabelKey = computed(() => {
    if (dependencies.alertIsAverageMode.value)
      return 'strategy.strategy_alert.text.average_sample_delay'
    if (dependencies.alertDelayMode.value === 'CALC_MS')
      return 'strategy.strategy_alert.text.calc_delay'
    if (
      dependencies.alertDelayMode.value === 'FUNDING_FETCH_SECONDS' ||
      dependencies.alertDelayMode.value === 'RSI_FETCH_SECONDS' ||
      dependencies.alertDelayMode.value === 'VOLUME_FETCH_SECONDS'
    ) {
      return 'strategy.strategy_alert.text.fetch_delay'
    }
    return 'strategy.strategy_alert.text.query_delay'
  })

  const alertDelayTooltipKey = computed(() => {
    if (dependencies.alertIsAverageMode.value)
      return 'strategy.strategy_alert.tooltip.average_sample_delay'
    if (dependencies.alertIsSocialMediaMode.value) {
      return 'strategy.strategy_alert.tooltip.query_delay_social_media_monitor_tooltip'
    }
    if (dependencies.alertDelayMode.value === 'CALC_MS') {
      return 'strategy.strategy_alert.tooltip.calc_delay_composite_tooltip'
    }
    if (dependencies.alertDelayMode.value === 'FUNDING_FETCH_SECONDS') {
      return 'strategy.strategy_alert.tooltip.fetch_delay_funding_tooltip'
    }
    if (dependencies.alertDelayMode.value === 'RSI_FETCH_SECONDS') {
      return 'strategy.strategy_alert.tooltip.fetch_delay_rsi_tooltip'
    }
    if (dependencies.alertDelayMode.value === 'VOLUME_FETCH_SECONDS') {
      return dependencies.alertMode.value === 'VOLUME_VOLATILITY_SINGLE'
        ? 'strategy.strategy_alert.tooltip.query_delay_volume_volatility_tooltip'
        : 'strategy.strategy_alert.tooltip.fetch_delay_volume_tooltip'
    }
    return 'strategy.strategy_alert.tooltip.query_delay_tooltip'
  })

  const alertDelayUnitKey = computed(() =>
    dependencies.alertDelayMode.value === 'FUNDING_FETCH_SECONDS' ||
    dependencies.alertDelayMode.value === 'RSI_FETCH_SECONDS'
      ? 'strategy.strategy_alert.text.second'
      : dependencies.alertDelayMode.value === 'VOLUME_FETCH_SECONDS'
        ? ''
        : 'strategy.strategy_alert.text.millisecond',
  )

  const alertDelayInput = computed({
    get() {
      if (dependencies.alertIsAverageMode.value) return dependencies.averageSampleValue.value
      if (dependencies.alertDelayMode.value === 'FUNDING_FETCH_SECONDS')
        return dependencies.fundingFetchDelaySeconds.value
      if (dependencies.alertDelayMode.value === 'RSI_FETCH_SECONDS')
        return dependencies.rsiFetchDelaySeconds.value
      if (dependencies.alertDelayMode.value === 'VOLUME_FETCH_SECONDS') {
        const secondsValue = dependencies.alertNormalizeFetchDelaySeconds(
          dependencies.volumeFetchDelaySeconds.value,
          dependencies.ALERT_VOLUME_FETCH_DELAY_DEFAULT_SECONDS,
        )
        const displayValue =
          secondsValue / dependencies.alertVolumeDelayUnitMeta.value.secondsPerUnit
        return Number.parseFloat(displayValue.toFixed(6)).toString()
      }
      if (dependencies.alertDelayMode.value === 'CALC_MS')
        return dependencies.compositeCalcDelayMs.value
      return dependencies.queryDelayMs.value
    },
    set(value) {
      const text = String(value ?? '')
      if (dependencies.alertIsAverageMode.value) {
        dependencies.averageSampleValue.value = text
        return
      }
      if (dependencies.alertDelayMode.value === 'FUNDING_FETCH_SECONDS') {
        dependencies.fundingFetchDelaySeconds.value = text
        return
      }
      if (dependencies.alertDelayMode.value === 'RSI_FETCH_SECONDS') {
        dependencies.rsiFetchDelaySeconds.value = text
        return
      }
      if (dependencies.alertDelayMode.value === 'VOLUME_FETCH_SECONDS') {
        const parsed = Number.parseFloat(text)
        if (Number.isFinite(parsed) && parsed > 0) {
          dependencies.volumeFetchDelaySeconds.value = String(
            parsed * dependencies.alertVolumeDelayUnitMeta.value.secondsPerUnit,
          )
        } else {
          dependencies.volumeFetchDelaySeconds.value = text
        }
        return
      }
      if (dependencies.alertDelayMode.value === 'CALC_MS') {
        dependencies.compositeCalcDelayMs.value = text
        return
      }
      dependencies.queryDelayMs.value = text
    },
  })

  const alertNormalizeDelayInput = () => {
    if (dependencies.alertIsAverageMode.value) return
    if (dependencies.alertDelayMode.value === 'FUNDING_FETCH_SECONDS') {
      dependencies.fundingFetchDelaySeconds.value = String(
        dependencies.alertNormalizeFetchDelaySeconds(
          dependencies.fundingFetchDelaySeconds.value,
          dependencies.ALERT_FUNDING_FETCH_DELAY_DEFAULT_SECONDS,
        ),
      )
      return
    }
    if (dependencies.alertDelayMode.value === 'RSI_FETCH_SECONDS') {
      dependencies.rsiFetchDelaySeconds.value = String(
        dependencies.alertNormalizeFetchDelaySeconds(
          dependencies.rsiFetchDelaySeconds.value,
          dependencies.ALERT_RSI_FETCH_DELAY_DEFAULT_SECONDS,
        ),
      )
      return
    }
    if (dependencies.alertDelayMode.value === 'VOLUME_FETCH_SECONDS') {
      dependencies.volumeFetchDelaySeconds.value = String(
        dependencies.alertNormalizeFetchDelaySeconds(
          dependencies.volumeFetchDelaySeconds.value,
          dependencies.ALERT_VOLUME_FETCH_DELAY_DEFAULT_SECONDS,
        ),
      )
      return
    }
    if (dependencies.alertDelayMode.value === 'CALC_MS') {
      dependencies.compositeCalcDelayMs.value = String(
        dependencies.alertNormalizeCompositeCalcDelayMs(dependencies.compositeCalcDelayMs.value),
      )
      return
    }
    dependencies.queryDelayMs.value = String(
      dependencies.alertNormalizeQueryDelayMs(
        dependencies.queryDelayMs.value, alertDelayDefaultMs(dependencies.alertMode.value),
      ),
    )
  }
  return {
    alertDelayLabelKey,
    alertDelayTooltipKey,
    alertDelayUnitKey,
    alertDelayInput,
    alertNormalizeDelayInput,
  }
}
