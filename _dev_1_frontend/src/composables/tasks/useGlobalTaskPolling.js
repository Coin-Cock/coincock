import { computed, onBeforeUnmount, onMounted, watch } from 'vue'
import { systemPowerLocked } from '@/composables/app/systemPowerState'
import { authorizationState } from '@/services/api/connection'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import { requestGlobalTasksFullSnapshot, useGlobalTasks } from './useGlobalTasks'

const FULL_SNAPSHOT_AFTER_MS = 30_000
const WAKE_INTERVAL_MS = 1_000

export function useGlobalTaskPolling() {
  const { fetchGlobalTasks } = useGlobalTasks()
  const canPoll = computed(() => authorizationState.value === 'authorized' && !systemPowerLocked.value)
  let mounted = false
  let polling = false
  let fullSnapshotPending = true
  let lastSuccessAt = 0
  let lastWakeAt = 0
  let timer

  async function poll() {
    if (!mounted || !canPoll.value || polling) return
    clearTimeout(timer)
    polling = true
    if (fullSnapshotPending || Date.now() - lastSuccessAt >= FULL_SNAPSHOT_AFTER_MS) {
      fullSnapshotPending = false
      requestGlobalTasksFullSnapshot()
    }
    try {
      if (await fetchGlobalTasks()) lastSuccessAt = Date.now()
    } finally {
      polling = false
      if (mounted && canPoll.value) {
        const delay = fullSnapshotPending
          ? 0
          : getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.GLOBAL_TASKS)
        timer = setTimeout(poll, delay)
      }
    }
  }

  function resume() {
    fullSnapshotPending = true
    void poll()
  }

  function wake() {
    const now = Date.now()
    if (!canPoll.value || now - lastWakeAt < WAKE_INTERVAL_MS) return
    lastWakeAt = now
    resume()
  }

  function visible() {
    if (document.visibilityState === 'visible') wake()
  }

  function settingsUpdated(event) {
    const keys = event.detail?.changedKeys || []
    if (!keys.length || keys.includes(FRONTEND_POLLING_KEYS.GLOBAL_TASKS)) void poll()
  }

  watch(canPoll, (available) => {
    clearTimeout(timer)
    if (available) resume()
  })

  onMounted(() => {
    mounted = true
    window.addEventListener('focus', wake)
    window.addEventListener('online', resume)
    window.addEventListener('pageshow', wake)
    window.addEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, settingsUpdated)
    document.addEventListener('visibilitychange', visible)
    document.addEventListener('resume', wake)
    wake()
  })

  onBeforeUnmount(() => {
    mounted = false
    clearTimeout(timer)
    window.removeEventListener('focus', wake)
    window.removeEventListener('online', resume)
    window.removeEventListener('pageshow', wake)
    window.removeEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, settingsUpdated)
    document.removeEventListener('visibilitychange', visible)
    document.removeEventListener('resume', wake)
  })
}
