import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

const LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT = 10
const LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT = 'CANCEL'
const PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT = 0
const PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT = 'CANCEL'

const limitChaseTimeoutMinutes = ref(LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT)
const limitChaseTimeoutBehavior = ref(LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT)
const predictionMarketLimitChaseTimeoutMinutes = ref(
  PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT,
)
const predictionMarketLimitChaseTimeoutBehavior = ref(
  PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT,
)
const limitChaseSettingsReady = ref(false)
const limitChaseSettingsLoading = ref(false)
const limitChaseSaveSeq = createMutationSequence()

let loadLimitChaseSettingsPromise = null

const normalizeTimeoutMinutes = (value, fallback = LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT) => {
  const parsed = Number.parseInt(value, 10)
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : fallback
}

const normalizeTimeoutBehavior = (value, fallback = LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT) => {
  const normalized = String(value || '').trim().toUpperCase()
  return normalized === 'TAKER' || normalized === 'CANCEL' ? normalized : fallback
}

const applyLimitChaseSettingsPayload = (payload = {}) => {
  limitChaseTimeoutMinutes.value = normalizeTimeoutMinutes(payload?.timeout_minutes)
  limitChaseTimeoutBehavior.value = normalizeTimeoutBehavior(payload?.timeout_behavior)
  predictionMarketLimitChaseTimeoutMinutes.value = normalizeTimeoutMinutes(
    payload?.prediction_market_timeout_minutes,
    PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT,
  )
  predictionMarketLimitChaseTimeoutBehavior.value = normalizeTimeoutBehavior(
    payload?.prediction_market_timeout_behavior,
    PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT,
  )
  return {
    timeoutMinutes: limitChaseTimeoutMinutes.value,
    timeoutBehavior: limitChaseTimeoutBehavior.value,
    predictionMarketTimeoutMinutes: predictionMarketLimitChaseTimeoutMinutes.value,
    predictionMarketTimeoutBehavior: predictionMarketLimitChaseTimeoutBehavior.value,
  }
}

export function useLimitChaseSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const loadLimitChaseSettings = async () => {
    if (loadLimitChaseSettingsPromise) return loadLimitChaseSettingsPromise

    limitChaseSettingsLoading.value = true
    loadLimitChaseSettingsPromise = api
      .get('/settings/limit-chase')
      .then(({ data }) => {
        applyLimitChaseSettingsPayload(data || {})
        limitChaseSettingsReady.value = true
        return data || {}
      })
      .finally(() => {
        limitChaseSettingsLoading.value = false
        loadLimitChaseSettingsPromise = null
      })

    return loadLimitChaseSettingsPromise
  }

  const ensureLimitChaseSettingsLoaded = async () => {
    if (limitChaseSettingsReady.value && !isPageRefreshing()) return
    await loadLimitChaseSettings()
  }

  const updateLimitChaseSettings = async ({
    timeoutMinutes,
    timeoutBehavior,
    predictionMarketTimeoutMinutes,
    predictionMarketTimeoutBehavior,
  } = {}) => {
    const payload = {}
    const previousPayload = {
      timeout_minutes: limitChaseTimeoutMinutes.value,
      timeout_behavior: limitChaseTimeoutBehavior.value,
      prediction_market_timeout_minutes: predictionMarketLimitChaseTimeoutMinutes.value,
      prediction_market_timeout_behavior: predictionMarketLimitChaseTimeoutBehavior.value,
    }
    if (timeoutMinutes !== undefined) payload.timeout_minutes = normalizeTimeoutMinutes(timeoutMinutes)
    if (timeoutBehavior !== undefined) payload.timeout_behavior = normalizeTimeoutBehavior(timeoutBehavior)
    if (predictionMarketTimeoutMinutes !== undefined) {
      payload.prediction_market_timeout_minutes = normalizeTimeoutMinutes(
        predictionMarketTimeoutMinutes,
        PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT,
      )
    }
    if (predictionMarketTimeoutBehavior !== undefined) {
      payload.prediction_market_timeout_behavior = normalizeTimeoutBehavior(
        predictionMarketTimeoutBehavior,
        PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT,
      )
    }
    if (!Object.keys(payload).length) {
      return previousPayload
    }

    const seq = limitChaseSaveSeq.next()
    const optimisticPayload = {
      timeout_minutes:
        payload.timeout_minutes !== undefined ? payload.timeout_minutes : previousPayload.timeout_minutes,
      timeout_behavior:
        payload.timeout_behavior !== undefined
          ? payload.timeout_behavior
          : previousPayload.timeout_behavior,
      prediction_market_timeout_minutes:
        payload.prediction_market_timeout_minutes !== undefined
          ? payload.prediction_market_timeout_minutes
          : previousPayload.prediction_market_timeout_minutes,
      prediction_market_timeout_behavior:
        payload.prediction_market_timeout_behavior !== undefined
          ? payload.prediction_market_timeout_behavior
          : previousPayload.prediction_market_timeout_behavior,
    }
    applyLimitChaseSettingsPayload(optimisticPayload)

    try {
      const { data } = await api.post('/settings/limit-chase', payload)
      const nextPayload = data || optimisticPayload
      if (limitChaseSaveSeq.isCurrent(seq)) {
        applyLimitChaseSettingsPayload(nextPayload)
        limitChaseSettingsReady.value = true
      }
      return nextPayload
    } catch (error) {
      if (limitChaseSaveSeq.isCurrent(seq)) {
        applyLimitChaseSettingsPayload(previousPayload)
      }
      throw error
    }
  }

  return {
    limitChaseTimeoutMinutes,
    limitChaseTimeoutBehavior,
    predictionMarketLimitChaseTimeoutMinutes,
    predictionMarketLimitChaseTimeoutBehavior,
    limitChaseSettingsReady,
    limitChaseSettingsLoading,
    loadLimitChaseSettings,
    ensureLimitChaseSettingsLoaded,
    updateLimitChaseSettings,
  }
}
