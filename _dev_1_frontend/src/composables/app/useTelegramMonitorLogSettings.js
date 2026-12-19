import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

const TELEGRAM_MONITOR_LOG_WINDOW_ENABLED_STORAGE_KEY = 'trade_telegram_monitor_log_window_enabled'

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

const telegramMonitorLogRecordEnabled = ref(true)
const telegramMonitorLogTransportEnabled = ref(true)
const telegramMonitorLogWindowEnabled = ref(
  readBooleanSetting(TELEGRAM_MONITOR_LOG_WINDOW_ENABLED_STORAGE_KEY, true),
)
const telegramMonitorLogSettingsReady = ref(false)
const telegramMonitorLogSettingsLoading = ref(false)
const telegramMonitorLogSaveSeq = createMutationSequence()

let loadTelegramMonitorLogSettingsPromise = null

const applyTelegramMonitorLogSettingsPayload = (payload) => {
  const recordEnabled = payload?.record_enabled !== false
  const transportEnabled = payload?.transport_enabled !== false

  telegramMonitorLogRecordEnabled.value = recordEnabled
  telegramMonitorLogTransportEnabled.value = transportEnabled
  telegramMonitorLogSettingsReady.value = true

  return {
    recordEnabled,
    transportEnabled,
  }
}

const requestTelegramMonitorLogSettings = async () => {
  const { data } = await api.get('/telegram-monitor/log-settings')
  return data || {}
}

export function useTelegramMonitorLogSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const shouldMountTelegramMonitorLogViewer = computed(
    () => telegramMonitorLogWindowEnabled.value || telegramMonitorLogTransportEnabled.value,
  )

  const loadTelegramMonitorLogSettings = async () => {
    if (loadTelegramMonitorLogSettingsPromise) return loadTelegramMonitorLogSettingsPromise

    telegramMonitorLogSettingsLoading.value = true
    loadTelegramMonitorLogSettingsPromise = requestTelegramMonitorLogSettings()
      .then((payload) => {
        applyTelegramMonitorLogSettingsPayload(payload)
        return payload
      })
      .finally(() => {
        telegramMonitorLogSettingsLoading.value = false
        loadTelegramMonitorLogSettingsPromise = null
      })

    return loadTelegramMonitorLogSettingsPromise
  }

  const ensureTelegramMonitorLogSettingsLoaded = async () => {
    if (telegramMonitorLogSettingsReady.value && !isPageRefreshing()) return
    await loadTelegramMonitorLogSettings()
  }

  const updateTelegramMonitorLogBackendSettings = async ({ recordEnabled, transportEnabled }) => {
    const previousRecordEnabled = telegramMonitorLogRecordEnabled.value
    const previousTransportEnabled = telegramMonitorLogTransportEnabled.value
    const payload = {
      record_enabled: Boolean(recordEnabled),
      transport_enabled: Boolean(transportEnabled),
    }
    const seq = telegramMonitorLogSaveSeq.next()
    applyTelegramMonitorLogSettingsPayload(payload)

    try {
      const { data } = await api.post('/telegram-monitor/log-settings', payload)
      const nextPayload = data || payload
      if (telegramMonitorLogSaveSeq.isCurrent(seq)) {
        applyTelegramMonitorLogSettingsPayload(nextPayload)
      }
      return nextPayload
    } catch (error) {
      if (telegramMonitorLogSaveSeq.isCurrent(seq)) {
        applyTelegramMonitorLogSettingsPayload({
          record_enabled: previousRecordEnabled,
          transport_enabled: previousTransportEnabled,
        })
      }
      throw error
    }
  }

  const setTelegramMonitorLogWindowEnabled = (enabled) => {
    const nextEnabled = Boolean(enabled)
    telegramMonitorLogWindowEnabled.value = nextEnabled
    persistBooleanSetting(TELEGRAM_MONITOR_LOG_WINDOW_ENABLED_STORAGE_KEY, nextEnabled)
  }

  return {
    telegramMonitorLogRecordEnabled,
    telegramMonitorLogTransportEnabled,
    telegramMonitorLogWindowEnabled,
    telegramMonitorLogSettingsReady,
    telegramMonitorLogSettingsLoading,
    shouldMountTelegramMonitorLogViewer,
    ensureTelegramMonitorLogSettingsLoaded,
    loadTelegramMonitorLogSettings,
    updateTelegramMonitorLogBackendSettings,
    setTelegramMonitorLogWindowEnabled,
  }
}
