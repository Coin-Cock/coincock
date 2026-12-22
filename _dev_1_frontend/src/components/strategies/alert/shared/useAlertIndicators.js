import { tGlobal } from '@/i18n'
import { ref, watch, computed } from 'vue'
import { useMobileLayout } from '@/composables/app/useMobileLayout'
import { readCustomSelectDefault } from '@/utils/customSelectDefault'
import {
  BITGET_FUTURES_ALERT_VOLUME_TIMEFRAME_VALUES,
  BITGET_SPOT_ALERT_VOLUME_TIMEFRAME_VALUES,
} from '@/components/strategies/alert/alertOptions'

export function useAlertIndicatorTimeframe(dependencies) {
  const rsiTimeframe = ref('15m')
  const rsiThreshold = ref('')
  const volumeTimeframe = ref('15m')
  const mobileLayout = useMobileLayout()

  const alertGetVolumeDelayUnitMeta = (timeframe) => {
    const normalized = String(timeframe || '15m')
      .trim()
      .toLowerCase()
    if (normalized === '1m') {
      return { unitText: tGlobal('strategy.strategy_alert.text.second'), secondsPerUnit: 1 }
    }
    if (normalized.endsWith('m')) {
      return { unitText: tGlobal('strategy.strategy_alert.text.point'), secondsPerUnit: 60 }
    }
    if (normalized === '1h') {
      return { unitText: tGlobal('strategy.strategy_alert.text.point'), secondsPerUnit: 60 }
    }
    if (normalized.endsWith('h') || normalized === '1d') {
      return { unitText: 'h', secondsPerUnit: 3600 }
    }
    return { unitText: tGlobal('strategy.strategy_alert.text.second'), secondsPerUnit: 1 }
  }

  const alertVolumeDelayUnitMeta = computed(() =>
    alertGetVolumeDelayUnitMeta(volumeTimeframe.value),
  )
  const alertVolatilityWindowUnitMeta = computed(() =>
    dependencies.alertGetVolatilityWindowUnitMeta(
      dependencies.alertMode.value,
      volumeTimeframe.value,
    ),
  )

  const alertIndicatorTimeframeLabel = computed(() =>
    ['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(dependencies.alertMode.value)
      ? tGlobal('strategy.strategy_alert.text.kline_level')
      : tGlobal('strategy.strategy_alert.text.rsi_level'),
  )

  const alertIndicatorTimeframeOptions = computed(() =>
    ['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(dependencies.alertMode.value)
      ? dependencies.selectedExchangeId.value === 'bitget'
        ? dependencies.volumeTimeframeOptions.filter((option) =>
            ((dependencies.alertEffectiveMarketType.value ||
              dependencies.marketType.value ||
              'FUTURES') === 'SPOT'
              ? BITGET_SPOT_ALERT_VOLUME_TIMEFRAME_VALUES
              : BITGET_FUTURES_ALERT_VOLUME_TIMEFRAME_VALUES
            ).has(option.value),
          )
        : dependencies.volumeTimeframeOptions
      : dependencies.timeframeOptions,
  )

  const alertIndicatorTimeframeStorageKey = computed(() =>
    dependencies.alertMode.value === 'VOLUME'
      ? 'alert_volume_tf'
      : dependencies.alertMode.value === 'VOLUME_VOLATILITY_SINGLE'
        ? 'alert_volume_volatility_tf'
        : 'alert_rsi_tf',
  )

  const alertIndicatorTimeframeLockKey = computed(() =>
    ['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(dependencies.alertMode.value)
      ? 'volumeTimeframe'
      : 'rsiTimeframe',
  )

  const alertIndicatorTimeframeValue = computed({
    get() {
      return ['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(dependencies.alertMode.value)
        ? volumeTimeframe.value
        : rsiTimeframe.value
    },
    set(value) {
      if (['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(dependencies.alertMode.value)) {
        volumeTimeframe.value = value
        return
      }
      rsiTimeframe.value = value
    },
  })

  watch(dependencies.alertMode, (mode) => {
    if (!mobileLayout?.compact.value || !dependencies.canApplyIndicatorDefault() ||
      !['RSI', 'VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(mode)) return
    const saved = readCustomSelectDefault(alertIndicatorTimeframeStorageKey.value)
    if (alertIndicatorTimeframeOptions.value.some(option => option.value === saved)) {
      alertIndicatorTimeframeValue.value = saved
    }
  }, { immediate: true })

  watch(volumeTimeframe, (newVal, oldVal) => {
    if (dependencies.alertMode.value !== 'VOLUME_VOLATILITY_SINGLE' || !oldVal || newVal === oldVal)
      return
    const currentWindowSeconds = dependencies.alertGetCurrentVolatilityWindowSeconds(
      dependencies.alertMode.value,
      oldVal,
    )
    dependencies.alertSetVolatilityWindowDisplay(currentWindowSeconds, {
      mode: dependencies.alertMode.value,
      timeframe: newVal,
    })
  })

  watch(
    alertIndicatorTimeframeOptions,
    (options) => {
      const availableValues = options.map((item) => item.value)
      if (availableValues.length <= 0) return
      const currentValue = alertIndicatorTimeframeValue.value
      if (availableValues.includes(currentValue)) return
      alertIndicatorTimeframeValue.value = availableValues.includes('15m')
        ? '15m'
        : availableValues[0]
    },
    { immediate: true },
  )

  watch([rsiTimeframe, volumeTimeframe], () => {
    if (!dependencies.alertCanStartAutoPoll()) return
    dependencies.alertManualRefresh()
  })
  return {
    rsiTimeframe,
    rsiThreshold,
    volumeTimeframe,
    alertGetVolumeDelayUnitMeta,
    alertVolumeDelayUnitMeta,
    alertVolatilityWindowUnitMeta,
    alertIndicatorTimeframeLabel,
    alertIndicatorTimeframeOptions,
    alertIndicatorTimeframeStorageKey,
    alertIndicatorTimeframeLockKey,
    alertIndicatorTimeframeValue,
  }
}
