import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

const SYSTEM_LOG_RECORD_ENABLED_STORAGE_KEY = 'trade_system_log_record_enabled'
const SYSTEM_LOG_TRANSPORT_ENABLED_STORAGE_KEY = 'trade_system_log_transport_enabled'
const SYSTEM_LOG_WINDOW_ENABLED_STORAGE_KEY = 'trade_system_log_window_enabled'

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

const systemLogRecordEnabled = ref(readBooleanSetting(SYSTEM_LOG_RECORD_ENABLED_STORAGE_KEY, true))
const systemLogTransportEnabled = ref(readBooleanSetting(SYSTEM_LOG_TRANSPORT_ENABLED_STORAGE_KEY, true))
const systemLogWindowEnabled = ref(readBooleanSetting(SYSTEM_LOG_WINDOW_ENABLED_STORAGE_KEY, true))
const systemLogSettingsReady = ref(false)
const systemLogSettingsLoading = ref(false)
const systemLogSaveSeq = createMutationSequence()

let loadSystemLogSettingsPromise = null

const applySystemLogSettingsPayload = (payload) => {
  const recordEnabled = payload?.record_enabled !== false
  const transportEnabled = payload?.transport_enabled !== false

  systemLogRecordEnabled.value = recordEnabled
  systemLogTransportEnabled.value = transportEnabled
  persistBooleanSetting(SYSTEM_LOG_RECORD_ENABLED_STORAGE_KEY, recordEnabled)
  persistBooleanSetting(SYSTEM_LOG_TRANSPORT_ENABLED_STORAGE_KEY, transportEnabled)

  return {
    recordEnabled,
    transportEnabled,
  }
}

const requestSystemLogSettings = async () => {
  const { data } = await api.get('/settings/system-log-viewer')
  return data || {}
}

export function useSystemLogSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const shouldMountLogViewer = computed(
    () => systemLogWindowEnabled.value || systemLogTransportEnabled.value,
  )

  const loadSystemLogSettings = async () => {
    if (loadSystemLogSettingsPromise) return loadSystemLogSettingsPromise

    systemLogSettingsLoading.value = true
    loadSystemLogSettingsPromise = requestSystemLogSettings()
      .then((payload) => {
        applySystemLogSettingsPayload(payload)
        systemLogSettingsReady.value = true
        return payload
      })
      .catch((error) => {
        systemLogSettingsReady.value = true
        throw error
      })
      .finally(() => {
        systemLogSettingsLoading.value = false
        loadSystemLogSettingsPromise = null
      })

    return loadSystemLogSettingsPromise
  }

  const ensureSystemLogSettingsLoaded = async () => {
    if (systemLogSettingsReady.value && !isPageRefreshing()) return
    await loadSystemLogSettings()
  }

  const updateSystemLogBackendSettings = async ({ recordEnabled, transportEnabled }) => {
    const previousRecordEnabled = systemLogRecordEnabled.value
    const previousTransportEnabled = systemLogTransportEnabled.value
    const payload = {
      record_enabled: Boolean(recordEnabled),
      transport_enabled: Boolean(transportEnabled),
    }
    const seq = systemLogSaveSeq.next()
    applySystemLogSettingsPayload(payload)

    try {
      const { data } = await api.post('/settings/system-log-viewer', payload)
      const nextPayload = data || payload
      if (systemLogSaveSeq.isCurrent(seq)) {
        applySystemLogSettingsPayload(nextPayload)
        systemLogSettingsReady.value = true
      }
      return nextPayload
    } catch (error) {
      if (systemLogSaveSeq.isCurrent(seq)) {
        applySystemLogSettingsPayload({
          record_enabled: previousRecordEnabled,
          transport_enabled: previousTransportEnabled,
        })
      }
      throw error
    }
  }

  const setSystemLogWindowEnabled = (enabled) => {
    const nextEnabled = Boolean(enabled)
    systemLogWindowEnabled.value = nextEnabled
    persistBooleanSetting(SYSTEM_LOG_WINDOW_ENABLED_STORAGE_KEY, nextEnabled)
  }

  return {
    systemLogRecordEnabled,
    systemLogTransportEnabled,
    systemLogWindowEnabled,
    systemLogSettingsReady,
    systemLogSettingsLoading,
    shouldMountLogViewer,
    ensureSystemLogSettingsLoaded,
    loadSystemLogSettings,
    updateSystemLogBackendSettings,
    setSystemLogWindowEnabled,
  }
}
