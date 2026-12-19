import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

const DISCORD_MONITOR_LOG_WINDOW_ENABLED_STORAGE_KEY = 'trade_discord_monitor_log_window_enabled'

const readBooleanSetting = (storageKey, fallback = true) => {
  try {
    const rawValue = localStorage.getItem(storageKey)
    if (rawValue === null) return fallback
    return rawValue !== 'false'
  } catch {
    return fallback
  }
}

const discordMonitorLogRecordEnabled = ref(true)
const discordMonitorLogTransportEnabled = ref(true)
const discordMonitorLogWindowEnabled = ref(
  readBooleanSetting(DISCORD_MONITOR_LOG_WINDOW_ENABLED_STORAGE_KEY, true),
)
const discordMonitorLogSettingsReady = ref(false)
const discordMonitorLogSettingsLoading = ref(false)
const discordMonitorLogSaveSeq = createMutationSequence()

let loadDiscordMonitorLogSettingsPromise = null

const applyDiscordMonitorLogSettingsPayload = (payload) => {
  discordMonitorLogRecordEnabled.value = payload?.record_enabled !== false
  discordMonitorLogTransportEnabled.value = payload?.transport_enabled !== false
  discordMonitorLogSettingsReady.value = true
  return {
    recordEnabled: discordMonitorLogRecordEnabled.value,
    transportEnabled: discordMonitorLogTransportEnabled.value,
  }
}

export function useDiscordMonitorLogSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const shouldMountDiscordMonitorLogViewer = computed(
    () => discordMonitorLogWindowEnabled.value || discordMonitorLogTransportEnabled.value,
  )

  const loadDiscordMonitorLogSettings = async () => {
    if (loadDiscordMonitorLogSettingsPromise) return loadDiscordMonitorLogSettingsPromise
    discordMonitorLogSettingsLoading.value = true
    loadDiscordMonitorLogSettingsPromise = api
      .get('/discord-monitor/log-settings')
      .then(({ data }) => applyDiscordMonitorLogSettingsPayload(data || {}))
      .finally(() => {
        discordMonitorLogSettingsLoading.value = false
        loadDiscordMonitorLogSettingsPromise = null
      })
    return loadDiscordMonitorLogSettingsPromise
  }

  const ensureDiscordMonitorLogSettingsLoaded = async () => {
    if (discordMonitorLogSettingsReady.value && !isPageRefreshing()) return
    await loadDiscordMonitorLogSettings()
  }

  const updateDiscordMonitorLogBackendSettings = async ({ recordEnabled, transportEnabled }) => {
    const previousRecordEnabled = discordMonitorLogRecordEnabled.value
    const previousTransportEnabled = discordMonitorLogTransportEnabled.value
    const payload = {
      record_enabled: Boolean(recordEnabled),
      transport_enabled: Boolean(transportEnabled),
    }
    const seq = discordMonitorLogSaveSeq.next()
    applyDiscordMonitorLogSettingsPayload(payload)
    try {
      const { data } = await api.post('/discord-monitor/log-settings', payload)
      if (discordMonitorLogSaveSeq.isCurrent(seq))
        applyDiscordMonitorLogSettingsPayload(data || payload)
      return data || payload
    } catch (error) {
      if (discordMonitorLogSaveSeq.isCurrent(seq)) {
        applyDiscordMonitorLogSettingsPayload({
          record_enabled: previousRecordEnabled,
          transport_enabled: previousTransportEnabled,
        })
      }
      throw error
    }
  }

  const setDiscordMonitorLogWindowEnabled = (enabled) => {
    const nextEnabled = Boolean(enabled)
    discordMonitorLogWindowEnabled.value = nextEnabled
    localStorage.setItem(DISCORD_MONITOR_LOG_WINDOW_ENABLED_STORAGE_KEY, String(nextEnabled))
  }

  return {
    discordMonitorLogRecordEnabled,
    discordMonitorLogTransportEnabled,
    discordMonitorLogWindowEnabled,
    discordMonitorLogSettingsReady,
    discordMonitorLogSettingsLoading,
    shouldMountDiscordMonitorLogViewer,
    ensureDiscordMonitorLogSettingsLoaded,
    loadDiscordMonitorLogSettings,
    updateDiscordMonitorLogBackendSettings,
    setDiscordMonitorLogWindowEnabled,
  }
}
