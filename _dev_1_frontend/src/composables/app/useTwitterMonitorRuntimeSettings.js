import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

export const TWITTER_MONITOR_RUNTIME_UPDATED_EVENT = 'trade:twitter-monitor-runtime-updated'

const twitterMonitorEnabled = ref(false)
const twitterMonitorRunning = ref(false)
const twitterMonitorRuntimeReady = ref(false)
const twitterMonitorRuntimeLoading = ref(false)
const twitterMonitorRemoteStopPending = ref(false)
const twitterMonitorRuntimeSaveSeq = createMutationSequence()

let loadTwitterMonitorRuntimePromise = null

const dispatchTwitterMonitorRuntimeUpdated = () => {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent(TWITTER_MONITOR_RUNTIME_UPDATED_EVENT, {
      detail: {
        enabled: twitterMonitorEnabled.value,
        running: twitterMonitorRunning.value,
      },
    }),
  )
}

const resolveTwitterMonitorRuntimePayload = (runtimePayload) => {
  const serviceState = runtimePayload.service_state
  return {
    enabled: Boolean(serviceState.runtime_enabled),
    running: Boolean(runtimePayload.running),
  }
}

const applyTwitterMonitorRuntimePayload = (payload) => {
  const nextState = resolveTwitterMonitorRuntimePayload(payload)
  twitterMonitorEnabled.value = nextState.enabled
  twitterMonitorRunning.value = nextState.running
  twitterMonitorRemoteStopPending.value = Boolean(payload.twitter_remote_stop_pending)
  twitterMonitorRuntimeReady.value = true
  dispatchTwitterMonitorRuntimeUpdated()
  return nextState
}

const requestTwitterMonitorRuntime = async () => {
  const { data } = await api.get('/twitter-monitor/runtime')
  return data || {}
}

export function useTwitterMonitorRuntimeSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const twitterMonitorAvailable = computed(() => twitterMonitorEnabled.value)

  const loadTwitterMonitorRuntime = async () => {
    if (loadTwitterMonitorRuntimePromise) return loadTwitterMonitorRuntimePromise

    twitterMonitorRuntimeLoading.value = true
    loadTwitterMonitorRuntimePromise = requestTwitterMonitorRuntime()
      .then((payload) => {
        applyTwitterMonitorRuntimePayload(payload)
        return payload
      })
      .finally(() => {
        twitterMonitorRuntimeLoading.value = false
        loadTwitterMonitorRuntimePromise = null
      })

    return loadTwitterMonitorRuntimePromise
  }

  const ensureTwitterMonitorRuntimeLoaded = async () => {
    if (twitterMonitorRuntimeReady.value && !isPageRefreshing()) return
    await loadTwitterMonitorRuntime()
  }

  const setTwitterMonitorEnabled = async (enabled) => {
    const nextEnabled = Boolean(enabled)
    const previousEnabled = twitterMonitorEnabled.value
    const previousRunning = twitterMonitorRunning.value
    const seq = twitterMonitorRuntimeSaveSeq.next()
    twitterMonitorEnabled.value = nextEnabled
    twitterMonitorRuntimeLoading.value = true
    dispatchTwitterMonitorRuntimeUpdated()

    try {
      const endpoint = nextEnabled ? '/twitter-monitor/runtime/start' : '/twitter-monitor/runtime/stop'
      const { data } = await api.post(endpoint, undefined, { timeout: 0 })
      if (twitterMonitorRuntimeSaveSeq.isCurrent(seq)) {
        applyTwitterMonitorRuntimePayload(data.runtime)
      }
      return data || {}
    } catch (error) {
      if (twitterMonitorRuntimeSaveSeq.isCurrent(seq)) {
        twitterMonitorEnabled.value = previousEnabled
        twitterMonitorRunning.value = previousRunning
        dispatchTwitterMonitorRuntimeUpdated()
      }
      throw error
    } finally {
      if (twitterMonitorRuntimeSaveSeq.isCurrent(seq)) {
        twitterMonitorRuntimeLoading.value = false
      }
    }
  }

  return {
    twitterMonitorAvailable,
    twitterMonitorEnabled,
    twitterMonitorRunning,
    twitterMonitorRuntimeReady,
    twitterMonitorRuntimeLoading,
    twitterMonitorRemoteStopPending,
    ensureTwitterMonitorRuntimeLoaded,
    loadTwitterMonitorRuntime,
    setTwitterMonitorEnabled,
  }
}

