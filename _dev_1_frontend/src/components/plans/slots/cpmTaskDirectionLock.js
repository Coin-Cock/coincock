import { computed, watch } from 'vue'

const CPM_TASK_LOCK_CONTEXT = 'TASK_SLOT'

const normalizeUpper = (value) =>
  String(value || '')
    .trim()
    .toUpperCase()

const normalizeMarketType = (value) => {
  const normalized = normalizeUpper(value)
  if (normalized === 'PM' || normalized === 'PREDICTION_MARKET') return 'PM'
  if (normalized === 'SPOT' || normalized === 'CASH') return 'SPOT'
  return 'FUTURES'
}

const normalizeCpmMode = (value) => {
  const normalized = normalizeUpper(value)
  return normalized === 'OPEN' || normalized === 'CLOSE' ? normalized : ''
}

const normalizeSide = (value) => {
  const normalized = normalizeUpper(value)
  return normalized === 'BUY' || normalized === 'SELL' ? normalized : ''
}

const setRefValue = (targetRef, value) => {
  if (!targetRef || !('value' in targetRef)) return
  if (targetRef.value !== value) targetRef.value = value
}

export const isCpmTaskDirectionLockSlot = (slotConfig) =>
  String(slotConfig?._cpmEmbeddedLockContext || '') === CPM_TASK_LOCK_CONTEXT &&
  Boolean(normalizeCpmMode(slotConfig?._cpmMode))

export const useCpmTaskDirectionLock = (
  props,
  runtime,
  {
    spotLockFields = ['futuresSide'],
    predictionMarketLockFields = ['futuresSide'],
  } = {},
) => {
  const cpmLockEnabled = computed(
    () => props.mode === 'EMBEDDED' && isCpmTaskDirectionLockSlot(props.slotConfig),
  )
  const cpmMode = computed(() => normalizeCpmMode(props.slotConfig?._cpmMode))
  const marketType = computed(() => normalizeMarketType(runtime.marketType?.value))
  const cpmFuturesAction = computed(() => (cpmMode.value === 'OPEN' ? 'OPEN' : 'CLOSE'))
  const cpmFuturesSide = computed(() => normalizeSide(props.slotConfig?._cpmFuturesSide))
  const cpmSpotPmSide = computed(() => normalizeSide(props.slotConfig?._cpmSpotPmSide))
  const cpmWickScenario = computed(() => (cpmSpotPmSide.value === 'SELL' ? 'PUMP' : 'DIP'))

  const cpmDirectionLockFields = computed(() => {
    if (!cpmLockEnabled.value) return []
    if (marketType.value === 'PM') return predictionMarketLockFields
    if (marketType.value === 'SPOT') return spotLockFields
    return []
  })

  const withCpmDirectionLockedFields = (fields = []) => [
    ...new Set([...(Array.isArray(fields) ? fields : []), ...cpmDirectionLockFields.value]),
  ]

  const applyCpmDirection = () => {
    if (!cpmLockEnabled.value) return

    if (marketType.value === 'FUTURES') {
      setRefValue(runtime.futuresAction, cpmFuturesAction.value)
      if (cpmFuturesSide.value) setRefValue(runtime.futuresSide, cpmFuturesSide.value)
      return
    }

    if (marketType.value !== 'SPOT' && marketType.value !== 'PM') return
    if (!cpmSpotPmSide.value) return

    setRefValue(runtime.futuresSide, cpmSpotPmSide.value)
    setRefValue(runtime.spotSide, cpmSpotPmSide.value)
  }

  watch(
    [cpmLockEnabled, marketType, cpmFuturesAction, cpmFuturesSide, cpmSpotPmSide],
    applyCpmDirection,
    { immediate: true },
  )

  return {
    cpmLockEnabled,
    cpmSpotPmSide,
    cpmWickScenario,
    withCpmDirectionLockedFields,
  }
}
