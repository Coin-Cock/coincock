import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

const SETTINGS_ENABLED_DEFAULT = false
const SETTINGS_REFRESH_INTERVAL_SECONDS_DEFAULT = 5
const SETTINGS_REST_FAST_INTERVAL_SECONDS_DEFAULT = 1.0
const SETTINGS_REST_SLOW_INTERVAL_SECONDS_DEFAULT = 60.0
const SETTINGS_TEMP_SUBSCRIPTION_TTL_SECONDS_DEFAULT = 15

const settingsSnapshot = ref({
  enabled: SETTINGS_ENABLED_DEFAULT,
  refresh_interval_seconds: SETTINGS_REFRESH_INTERVAL_SECONDS_DEFAULT,
  rest_fast_interval_seconds: SETTINGS_REST_FAST_INTERVAL_SECONDS_DEFAULT,
  rest_slow_interval_seconds: SETTINGS_REST_SLOW_INTERVAL_SECONDS_DEFAULT,
  temp_subscription_ttl_seconds: SETTINGS_TEMP_SUBSCRIPTION_TTL_SECONDS_DEFAULT,
})
const settingsLoading = ref(false)
const settingsErrorText = ref('')

const runtimeSummary = ref({ items: [] })
const runtimeLoading = ref(false)
const runtimeErrorText = ref('')
const runtimeRevision = ref(0)

let runtimePollTimer = null
let runtimePollRetainCount = 0
let settingsLoaded = false
let runtimePollToken = 0
let activeRuntimeLoadPromise = null
let queuedRuntimeSilentReload = null
let runtimeVisibleLoadCount = 0
let settingsUpdateSeq = createMutationSequence()

const beginRuntimeVisibleLoading = (silent) => {
  if (silent) return
  runtimeVisibleLoadCount += 1
  runtimeLoading.value = true
}

const endRuntimeVisibleLoading = (silent) => {
  if (silent) return
  runtimeVisibleLoadCount = Math.max(0, runtimeVisibleLoadCount - 1)
  runtimeLoading.value = runtimeVisibleLoadCount > 0
}

const normalizeEnabled = (value, fallback = SETTINGS_ENABLED_DEFAULT) => {
  if (typeof value === 'boolean') return value
  if (value === 'true') return true
  if (value === 'false') return false
  return Boolean(fallback)
}

const normalizeRefreshIntervalSeconds = (
  value,
  fallback = SETTINGS_REFRESH_INTERVAL_SECONDS_DEFAULT,
) => {
  const parsed = Number.parseInt(value, 10)
  if (!Number.isFinite(parsed) || parsed <= 0) return fallback
  return parsed
}

const normalizeRestApiIntervalSeconds = (value, fallback) => {
  const parsed = Number.parseFloat(value)
  if (!Number.isFinite(parsed) || parsed < 0.1) return fallback
  return Math.round(parsed * 10) / 10
}

const normalizeTempSubscriptionTtlSeconds = (
  value,
  fallback = SETTINGS_TEMP_SUBSCRIPTION_TTL_SECONDS_DEFAULT,
) => {
  const parsed = Number.parseInt(value, 10)
  if (!Number.isFinite(parsed) || parsed <= 0) return fallback
  return parsed
}

const clearRuntimeSummary = () => {
  runtimeSummary.value = { items: [] }
  runtimeErrorText.value = ''
}

const applySettingsSnapshot = (payload = {}) => {
  settingsSnapshot.value = {
    enabled: normalizeEnabled(payload?.enabled, SETTINGS_ENABLED_DEFAULT),
    refresh_interval_seconds: normalizeRefreshIntervalSeconds(
      payload?.refresh_interval_seconds,
      SETTINGS_REFRESH_INTERVAL_SECONDS_DEFAULT,
    ),
    rest_fast_interval_seconds: normalizeRestApiIntervalSeconds(
      payload?.rest_fast_interval_seconds,
      SETTINGS_REST_FAST_INTERVAL_SECONDS_DEFAULT,
    ),
    rest_slow_interval_seconds: normalizeRestApiIntervalSeconds(
      payload?.rest_slow_interval_seconds,
      SETTINGS_REST_SLOW_INTERVAL_SECONDS_DEFAULT,
    ),
    temp_subscription_ttl_seconds: normalizeTempSubscriptionTtlSeconds(
      payload?.temp_subscription_ttl_seconds,
      SETTINGS_TEMP_SUBSCRIPTION_TTL_SECONDS_DEFAULT,
    ),
  }
  settingsLoaded = true
  if (!settingsSnapshot.value.enabled) clearRuntimeSummary()
}

const stopRuntimePolling = () => {
  runtimePollToken += 1
  if (!runtimePollTimer) return
  clearTimeout(runtimePollTimer)
  runtimePollTimer = null
}

const getRuntimePollIntervalMs = () =>
  normalizeRefreshIntervalSeconds(
    settingsSnapshot.value?.refresh_interval_seconds,
    SETTINGS_REFRESH_INTERVAL_SECONDS_DEFAULT,
  ) * 1000

const loadSettings = async ({ silent = false } = {}) => {
  if (!silent) settingsLoading.value = true
  try {
    const res = await api.get('/settings/subscription-data')
    applySettingsSnapshot(res.data || {})
    settingsErrorText.value = ''
    return settingsSnapshot.value
  } catch (error) {
    settingsErrorText.value = error?.response?.data?.detail || error?.message || ''
    return settingsSnapshot.value
  } finally {
    if (!silent) settingsLoading.value = false
  }
}

const ensureSettingsLoaded = async () => {
  if (settingsLoaded) return settingsSnapshot.value
  return await loadSettings()
}

const loadRuntimeSummary = async ({ silent = false } = {}) => {
  await ensureSettingsLoaded()
  if (!settingsSnapshot.value.enabled) {
    clearRuntimeSummary()
    return runtimeSummary.value
  }

  beginRuntimeVisibleLoading(silent)

  if (activeRuntimeLoadPromise) {
    if (queuedRuntimeSilentReload === null || queuedRuntimeSilentReload === true) {
      queuedRuntimeSilentReload = silent
    } else if (!silent) {
      queuedRuntimeSilentReload = false
    }
    return activeRuntimeLoadPromise.finally(() => {
      endRuntimeVisibleLoading(silent)
    })
  }

  activeRuntimeLoadPromise = (async () => {
    try {
      const res = await api.get('/subscriptions/runtime')
      runtimeSummary.value = res.data || { items: [] }
      runtimeErrorText.value = ''
      runtimeRevision.value += 1
      return runtimeSummary.value
    } catch (error) {
      runtimeErrorText.value = error?.response?.data?.detail || error?.message || ''
      return runtimeSummary.value
    } finally {
      activeRuntimeLoadPromise = null
      endRuntimeVisibleLoading(silent)
      if (queuedRuntimeSilentReload !== null) {
        const nextSilent = queuedRuntimeSilentReload
        queuedRuntimeSilentReload = null
        void loadRuntimeSummary({ silent: nextSilent })
      }
    }
  })()

  return activeRuntimeLoadPromise
}

const scheduleRuntimePolling = (token) => {
  if (!runtimePollRetainCount || runtimePollToken !== token) return
  if (runtimePollTimer) {
    clearTimeout(runtimePollTimer)
    runtimePollTimer = null
  }
  runtimePollTimer = setTimeout(async () => {
    await loadRuntimeSummary({ silent: true })
    scheduleRuntimePolling(token)
  }, getRuntimePollIntervalMs())
}

const startRuntimePolling = async () => {
  stopRuntimePolling()
  if (!settingsSnapshot.value.enabled) {
    clearRuntimeSummary()
    return
  }
  const token = runtimePollToken
  await loadRuntimeSummary()
  scheduleRuntimePolling(token)
}

const retainRuntimePolling = async ({ reload = false } = {}) => {
  runtimePollRetainCount += 1
  if (reload) await loadSettings()
  else await ensureSettingsLoaded()

  if (runtimePollRetainCount === 1) {
    if (settingsSnapshot.value.enabled) {
      await startRuntimePolling()
    } else {
      clearRuntimeSummary()
    }
    return
  }

  if (settingsSnapshot.value.enabled && (!runtimeRevision.value || reload)) {
    await loadRuntimeSummary({ silent: true })
  }
}

const releaseRuntimePolling = () => {
  runtimePollRetainCount = Math.max(0, runtimePollRetainCount - 1)
  if (!runtimePollRetainCount) stopRuntimePolling()
}

const updateSettings = async ({
  enabled,
  refreshIntervalSeconds,
  restFastIntervalSeconds,
  restSlowIntervalSeconds,
  tempSubscriptionTtlSeconds,
} = {}) => {
  const payload = {}
  const previousSnapshot = { ...settingsSnapshot.value }
  if (typeof enabled === 'boolean') payload.enabled = enabled
  if (refreshIntervalSeconds !== undefined) {
    payload.refresh_interval_seconds = normalizeRefreshIntervalSeconds(refreshIntervalSeconds, 0)
  }
  if (restFastIntervalSeconds !== undefined) {
    payload.rest_fast_interval_seconds = normalizeRestApiIntervalSeconds(restFastIntervalSeconds, 0)
  }
  if (restSlowIntervalSeconds !== undefined) {
    payload.rest_slow_interval_seconds = normalizeRestApiIntervalSeconds(restSlowIntervalSeconds, 0)
  }
  if (tempSubscriptionTtlSeconds !== undefined) {
    payload.temp_subscription_ttl_seconds = normalizeTempSubscriptionTtlSeconds(
      tempSubscriptionTtlSeconds,
      0,
    )
  }
  if (!Object.keys(payload).length) return settingsSnapshot.value

  const seq = settingsUpdateSeq.next()
  const optimisticSnapshot = {
    ...previousSnapshot,
    ...payload,
  }
  applySettingsSnapshot(optimisticSnapshot)
  settingsErrorText.value = ''

  try {
    const res = await api.post('/settings/subscription-data', payload)
    const nextSnapshot = res.data || payload
    if (settingsUpdateSeq.isCurrent(seq)) {
      applySettingsSnapshot(nextSnapshot)
      settingsErrorText.value = ''
      if (runtimePollRetainCount) {
        if (settingsSnapshot.value.enabled) {
          await startRuntimePolling()
        } else {
          stopRuntimePolling()
          clearRuntimeSummary()
        }
      }
    }
    return settingsSnapshot.value
  } catch (error) {
    if (settingsUpdateSeq.isCurrent(seq)) {
      applySettingsSnapshot(previousSnapshot)
      settingsErrorText.value = error?.response?.data?.detail || error?.message || ''
      if (runtimePollRetainCount) {
        if (settingsSnapshot.value.enabled) {
          await startRuntimePolling()
        } else {
          stopRuntimePolling()
          clearRuntimeSummary()
        }
      }
    }
    throw error
  }
}

export function useSubscriptionDataRuntimeStore() {
  const isPageRefreshing = usePageRefreshStatus()
  return {
    settingsSnapshot,
    settingsLoading,
    settingsErrorText,
    runtimeSummary,
    runtimeLoading,
    runtimeErrorText,
    runtimeRevision,
    loadSettings,
    ensureSettingsLoaded,
    loadRuntimeSummary,
    retainRuntimePolling: () => retainRuntimePolling({ reload: isPageRefreshing() }),
    releaseRuntimePolling,
    updateSettings,
  }
}
