import { tGlobal } from '@/i18n'
import { ref, watch } from 'vue'

export function useVolatilityAlertWindow(dependencies) {
  const alertUsesVolatilityWindowStorage = (mode) =>
    dependencies.ALERT_VOLATILITY_WINDOW_STORAGE_MODES.has(
      dependencies.alertNormalizeMode(mode, 'SINGLE'),
    )

  const alertGetVolatilityWindowUnitMeta = (
    mode,
    timeframe = dependencies.volumeTimeframe.value,
  ) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    const normalizedTimeframe = String(timeframe || '15m')
      .trim()
      .toLowerCase()

    if (
      normalizedMode === 'VOLUME_VOLATILITY_SINGLE' &&
      (normalizedTimeframe.endsWith('h') || normalizedTimeframe === '1d')
    ) {
      return {
        primaryUnitText: tGlobal('strategy.strategy_alert.text.hour_2'),
        secondaryUnitText: tGlobal('strategy.strategy_alert.text.point'),
        primarySeconds: 3600,
        secondarySeconds: 60,
      }
    }

    return {
      primaryUnitText: tGlobal('strategy.strategy_alert.text.point'),
      secondaryUnitText: tGlobal('strategy.strategy_alert.text.second'),
      primarySeconds: 60,
      secondarySeconds: 1,
    }
  }

  const alertReadStoredVolatilityWindowSeconds = (mode, fallback = 60) => {
    if (!alertUsesVolatilityWindowStorage(mode)) return fallback
    const saved = dependencies.alertReadModeScopedStorage('volatility_window_seconds', mode).trim()
    if (saved === '') return fallback
    const parsed = Number.parseInt(saved, 10)
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : fallback
  }

  const alertPersistVolatilityWindowSeconds = (mode, totalSeconds) => {
    if (!alertUsesVolatilityWindowStorage(mode)) return
    if (!Number.isFinite(totalSeconds) || totalSeconds < 0) return
    dependencies.alertPersistModeScopedStorage(
      'volatility_window_seconds',
      mode,
      String(Math.floor(totalSeconds)),
    )
  }

  const alertSetVolatilityWindowDisplay = (
    totalSeconds,
    { mode = dependencies.alertMode.value, timeframe = dependencies.volumeTimeframe.value } = {},
  ) => {
    const safeTotalSeconds = Number.isFinite(Number(totalSeconds))
      ? Math.max(0, Math.floor(Number(totalSeconds)))
      : 0
    const unitMeta = alertGetVolatilityWindowUnitMeta(mode, timeframe)
    const primaryValue = Math.floor(safeTotalSeconds / unitMeta.primarySeconds)
    const secondaryValue = Math.floor(
      (safeTotalSeconds % unitMeta.primarySeconds) / unitMeta.secondarySeconds,
    )
    dependencies.volatilityMin.value = primaryValue > 0 ? String(primaryValue) : ''
    dependencies.volatilitySec.value =
      secondaryValue > 0 ? String(secondaryValue) : primaryValue > 0 ? '0' : ''
  }

  const alertGetCurrentVolatilityWindowSeconds = (
    mode = dependencies.alertMode.value,
    timeframe = dependencies.volumeTimeframe.value,
  ) => {
    const unitMeta = alertGetVolatilityWindowUnitMeta(mode, timeframe)
    const primaryValue = Number.parseInt(dependencies.volatilityMin.value || 0, 10)
    const secondaryValue = Number.parseInt(dependencies.volatilitySec.value || 0, 10)
    return (
      (Number.isFinite(primaryValue) ? primaryValue : 0) * unitMeta.primarySeconds +
      (Number.isFinite(secondaryValue) ? secondaryValue : 0) * unitMeta.secondarySeconds
    )
  }

  const alertApplyVolatilityWindowRule = (mode) => {
    if (!alertUsesVolatilityWindowStorage(mode)) return
    alertSetVolatilityWindowDisplay(alertReadStoredVolatilityWindowSeconds(mode, 60), { mode })
  }
  return {
    alertUsesVolatilityWindowStorage,
    alertGetVolatilityWindowUnitMeta,
    alertReadStoredVolatilityWindowSeconds,
    alertPersistVolatilityWindowSeconds,
    alertSetVolatilityWindowDisplay,
    alertGetCurrentVolatilityWindowSeconds,
    alertApplyVolatilityWindowRule,
  }
}

export function useVolatilityAlertState() {
  const alertReadStoredVolatilityDirection = () => {
    const saved =
      typeof localStorage !== 'undefined' ? localStorage.getItem('alert_volatility_direction') : ''
    const normalized = String(saved || '')
      .trim()
      .toUpperCase()
    return ['UP', 'DOWN', 'ANY'].includes(normalized) ? normalized : 'DOWN'
  }
  const volatilityDirection = ref(alertReadStoredVolatilityDirection()) // UP, DOWN, ANY
  const priceVolatilityUnit = ref('PERCENT')
  const volatilityMin = ref('')
  const volatilitySec = ref('60')

  const volDirectionOptions = [
    { value: 'UP', label: tGlobal('strategy.strategy_alert.label.only_rise') },
    { value: 'DOWN', label: tGlobal('strategy.strategy_alert.label.only_fell') },
    { value: 'ANY', label: tGlobal('strategy.strategy_alert.label.any_direction') },
  ]
  return {
    alertReadStoredVolatilityDirection,
    volatilityDirection,
    priceVolatilityUnit,
    volatilityMin,
    volatilitySec,
    volDirectionOptions,
  }
}

export function watchVolatilityWindow(dependencies) {
  watch([dependencies.volatilityMin, dependencies.volatilitySec], () => {
    if (!dependencies.alertUsesVolatilityWindowStorage(dependencies.alertMode.value)) return
    dependencies.alertPersistVolatilityWindowSeconds(
      dependencies.alertMode.value,
      dependencies.alertGetCurrentVolatilityWindowSeconds(
        dependencies.alertMode.value,
        dependencies.volumeTimeframe.value,
      ),
    )
  })
}
