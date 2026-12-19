import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

const TWITTER_MONITOR_LOG_WINDOW_ENABLED_STORAGE_KEY = 'trade_twitter_monitor_log_window_enabled'

const readBooleanSetting = (storageKey, fallback = true) => {
  try {
    const rawValue = localStorage.getItem(storageKey)
    if (rawValue === null) return fallback
    return rawValue !== 'false'
  } catch {
    return fallback
  }
}

const persistBooleanSetting = (storageKey, enabled) => {
  localStorage.setItem(storageKey, String(Boolean(enabled)))
}

const twitterMonitorLogRecordEnabled = ref(true)
const twitterMonitorLogTransportEnabled = ref(true)
const twitterMonitorLogWindowEnabled = ref(readBooleanSetting(TWITTER_MONITOR_LOG_WINDOW_ENABLED_STORAGE_KEY, true))
const twitterMonitorLogSettingsReady = ref(false)
const twitterMonitorLogSettingsLoading = ref(false)
const twitterMonitorLogSaveSeq = createMutationSequence()

let loadTwitterMonitorLogSettingsPromise = null

const applyTwitterMonitorLogSettingsPayload = (payload) => {
  const recordEnabled = payload?.record_enabled !== false
  const transportEnabled = payload?.transport_enabled !== false

  twitterMonitorLogRecordEnabled.value = recordEnabled
  twitterMonitorLogTransportEnabled.value = transportEnabled
  twitterMonitorLogSettingsReady.value = true

  return {
    recordEnabled,
    transportEnabled,
  }
}

const requestTwitterMonitorLogSettings = async () => {
  const { data } = await api.get('/twitter-monitor/log-settings')
  return data || {}
}

export function useTwitterMonitorLogSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const shouldMountTwitterMonitorLogViewer = computed(
    () => twitterMonitorLogWindowEnabled.value || twitterMonitorLogTransportEnabled.value,
  )

  const loadTwitterMonitorLogSettings = async () => {
    if (loadTwitterMonitorLogSettingsPromise) return loadTwitterMonitorLogSettingsPromise

    twitterMonitorLogSettingsLoading.value = true
    loadTwitterMonitorLogSettingsPromise = requestTwitterMonitorLogSettings()
      .then((payload) => {
        applyTwitterMonitorLogSettingsPayload(payload)
        return payload
      })
      .finally(() => {
        twitterMonitorLogSettingsLoading.value = false
        loadTwitterMonitorLogSettingsPromise = null
      })

    return loadTwitterMonitorLogSettingsPromise
  }

  const ensureTwitterMonitorLogSettingsLoaded = async () => {
    if (twitterMonitorLogSettingsReady.value && !isPageRefreshing()) return
    await loadTwitterMonitorLogSettings()
  }

  const updateTwitterMonitorLogBackendSettings = async ({ recordEnabled, transportEnabled }) => {
    const previousRecordEnabled = twitterMonitorLogRecordEnabled.value
    const previousTransportEnabled = twitterMonitorLogTransportEnabled.value
    const payload = {
      record_enabled: Boolean(recordEnabled),
      transport_enabled: Boolean(transportEnabled),
    }
    const seq = twitterMonitorLogSaveSeq.next()
    applyTwitterMonitorLogSettingsPayload(payload)

    try {
      const { data } = await api.post('/twitter-monitor/log-settings', payload)
      const nextPayload = data || payload
      if (twitterMonitorLogSaveSeq.isCurrent(seq)) {
        applyTwitterMonitorLogSettingsPayload(nextPayload)
      }
      return nextPayload
    } catch (error) {
      if (twitterMonitorLogSaveSeq.isCurrent(seq)) {
        applyTwitterMonitorLogSettingsPayload({
          record_enabled: previousRecordEnabled,
          transport_enabled: previousTransportEnabled,
        })
      }
      throw error
    }
  }

  const setTwitterMonitorLogWindowEnabled = (enabled) => {
    const nextEnabled = Boolean(enabled)
    twitterMonitorLogWindowEnabled.value = nextEnabled
    persistBooleanSetting(TWITTER_MONITOR_LOG_WINDOW_ENABLED_STORAGE_KEY, nextEnabled)
  }

  return {
    twitterMonitorLogRecordEnabled,
    twitterMonitorLogTransportEnabled,
    twitterMonitorLogWindowEnabled,
    twitterMonitorLogSettingsReady,
    twitterMonitorLogSettingsLoading,
    shouldMountTwitterMonitorLogViewer,
    ensureTwitterMonitorLogSettingsLoaded,
    loadTwitterMonitorLogSettings,
    updateTwitterMonitorLogBackendSettings,
    setTwitterMonitorLogWindowEnabled,
  }
}

