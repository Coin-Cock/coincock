import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

export const TELEGRAM_MONITOR_RUNTIME_UPDATED_EVENT = 'trade:telegram-monitor-runtime-updated'

const telegramMonitorEnabled = ref(false)
const telegramMonitorRunning = ref(false)
const telegramMonitorRuntimeReady = ref(false)
const telegramMonitorRuntimeLoading = ref(false)
const telegramMonitorRuntimeSaveSeq = createMutationSequence()

let loadTelegramMonitorRuntimePromise = null

const dispatchTelegramMonitorRuntimeUpdated = () => {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent(TELEGRAM_MONITOR_RUNTIME_UPDATED_EVENT, {
      detail: {
        enabled: telegramMonitorEnabled.value,
        running: telegramMonitorRunning.value,
      },
    }),
  )
}

const resolveTelegramMonitorRuntimePayload = (runtimePayload) => {
  const serviceState = runtimePayload.service_state
  return {
    enabled: Boolean(serviceState.runtime_enabled),
    running: Boolean(runtimePayload.running),
  }
}

const applyTelegramMonitorRuntimePayload = (payload) => {
  const nextState = resolveTelegramMonitorRuntimePayload(payload)
  telegramMonitorEnabled.value = nextState.enabled
  telegramMonitorRunning.value = nextState.running
  telegramMonitorRuntimeReady.value = true
  dispatchTelegramMonitorRuntimeUpdated()
  return nextState
}

const requestTelegramMonitorRuntime = async () => {
  const { data } = await api.get('/telegram-monitor/runtime')
  return data || {}
}

export function useTelegramMonitorRuntimeSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const telegramMonitorAvailable = computed(() => telegramMonitorEnabled.value)

  const loadTelegramMonitorRuntime = async () => {
    if (loadTelegramMonitorRuntimePromise) return loadTelegramMonitorRuntimePromise

    telegramMonitorRuntimeLoading.value = true
    loadTelegramMonitorRuntimePromise = requestTelegramMonitorRuntime()
      .then((payload) => {
        applyTelegramMonitorRuntimePayload(payload)
        return payload
      })
      .finally(() => {
        telegramMonitorRuntimeLoading.value = false
        loadTelegramMonitorRuntimePromise = null
      })

    return loadTelegramMonitorRuntimePromise
  }

  const ensureTelegramMonitorRuntimeLoaded = async () => {
    if (telegramMonitorRuntimeReady.value && !isPageRefreshing()) return
    await loadTelegramMonitorRuntime()
  }

  const setTelegramMonitorEnabled = async (enabled) => {
    const nextEnabled = Boolean(enabled)
    const previousEnabled = telegramMonitorEnabled.value
    const previousRunning = telegramMonitorRunning.value
    const seq = telegramMonitorRuntimeSaveSeq.next()
    telegramMonitorEnabled.value = nextEnabled
    telegramMonitorRuntimeLoading.value = true
    dispatchTelegramMonitorRuntimeUpdated()

    try {
      const endpoint = nextEnabled
        ? '/telegram-monitor/runtime/start'
        : '/telegram-monitor/runtime/stop'
      const { data } = await api.post(endpoint, undefined, { timeout: 0 })
      if (telegramMonitorRuntimeSaveSeq.isCurrent(seq)) {
        applyTelegramMonitorRuntimePayload(data.runtime)
      }
      return data || {}
    } catch (error) {
      if (telegramMonitorRuntimeSaveSeq.isCurrent(seq)) {
        telegramMonitorEnabled.value = previousEnabled
        telegramMonitorRunning.value = previousRunning
        dispatchTelegramMonitorRuntimeUpdated()
      }
      throw error
    } finally {
      if (telegramMonitorRuntimeSaveSeq.isCurrent(seq)) {
        telegramMonitorRuntimeLoading.value = false
      }
    }
  }

  return {
    telegramMonitorAvailable,
    telegramMonitorEnabled,
    telegramMonitorRunning,
    telegramMonitorRuntimeReady,
    telegramMonitorRuntimeLoading,
    ensureTelegramMonitorRuntimeLoaded,
    loadTelegramMonitorRuntime,
    setTelegramMonitorEnabled,
  }
}
