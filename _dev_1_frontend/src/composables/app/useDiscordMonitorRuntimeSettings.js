import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

export const DISCORD_MONITOR_RUNTIME_UPDATED_EVENT = 'trade:discord-monitor-runtime-updated'

const discordMonitorEnabled = ref(false)
const discordMonitorRunning = ref(false)
const discordMonitorRuntimeReady = ref(false)
const discordMonitorRuntimeLoading = ref(false)
const discordMonitorRuntimeSaveSeq = createMutationSequence()

let loadDiscordMonitorRuntimePromise = null

const dispatchDiscordMonitorRuntimeUpdated = () => {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent(DISCORD_MONITOR_RUNTIME_UPDATED_EVENT, {
      detail: { enabled: discordMonitorEnabled.value, running: discordMonitorRunning.value },
    }),
  )
}

const applyDiscordMonitorRuntimeState = (runtimePayload) => {
  const serviceState = runtimePayload?.service_state || {}
  discordMonitorEnabled.value = Boolean(serviceState?.runtime_enabled)
  discordMonitorRunning.value = Boolean(runtimePayload?.running)
  discordMonitorRuntimeReady.value = true
  dispatchDiscordMonitorRuntimeUpdated()
  return { enabled: discordMonitorEnabled.value, running: discordMonitorRunning.value }
}

export function useDiscordMonitorRuntimeSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const discordMonitorAvailable = computed(() => discordMonitorEnabled.value)

  const loadDiscordMonitorRuntime = async () => {
    if (loadDiscordMonitorRuntimePromise) return loadDiscordMonitorRuntimePromise
    discordMonitorRuntimeLoading.value = true
    loadDiscordMonitorRuntimePromise = api
      .get('/discord-monitor/runtime')
      .then(({ data }) => applyDiscordMonitorRuntimeState(data))
      .finally(() => {
        discordMonitorRuntimeLoading.value = false
        loadDiscordMonitorRuntimePromise = null
      })
    return loadDiscordMonitorRuntimePromise
  }

  const ensureDiscordMonitorRuntimeLoaded = async () => {
    if (discordMonitorRuntimeReady.value && !isPageRefreshing()) return
    await loadDiscordMonitorRuntime()
  }

  const setDiscordMonitorEnabled = async (enabled) => {
    const nextEnabled = Boolean(enabled)
    const previousEnabled = discordMonitorEnabled.value
    const previousRunning = discordMonitorRunning.value
    const seq = discordMonitorRuntimeSaveSeq.next()
    discordMonitorEnabled.value = nextEnabled
    discordMonitorRuntimeLoading.value = true
    dispatchDiscordMonitorRuntimeUpdated()
    try {
      const endpoint = nextEnabled
        ? '/discord-monitor/runtime/start'
        : '/discord-monitor/runtime/stop'
      const { data } = await api.post(endpoint, undefined, { timeout: 0 })
      if (discordMonitorRuntimeSaveSeq.isCurrent(seq)) {
        applyDiscordMonitorRuntimeState(data.runtime)
      }
      return data || {}
    } catch (error) {
      if (discordMonitorRuntimeSaveSeq.isCurrent(seq)) {
        discordMonitorEnabled.value = previousEnabled
        discordMonitorRunning.value = previousRunning
        dispatchDiscordMonitorRuntimeUpdated()
      }
      throw error
    } finally {
      if (discordMonitorRuntimeSaveSeq.isCurrent(seq)) discordMonitorRuntimeLoading.value = false
    }
  }

  return {
    discordMonitorAvailable,
    discordMonitorEnabled,
    discordMonitorRunning,
    discordMonitorRuntimeReady,
    discordMonitorRuntimeLoading,
    ensureDiscordMonitorRuntimeLoaded,
    loadDiscordMonitorRuntime,
    setDiscordMonitorEnabled,
  }
}
