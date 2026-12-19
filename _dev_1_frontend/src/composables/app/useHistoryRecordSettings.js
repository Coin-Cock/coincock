import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

export const HISTORY_RECORD_RETENTION_TASK = 'TASK'
export const HISTORY_RECORD_RETENTION_PLAN = 'PLAN'
export const HISTORY_RECORD_RETENTION_ORDER = [
  HISTORY_RECORD_RETENTION_TASK,
  HISTORY_RECORD_RETENTION_PLAN,
]

const historyRecordTaskCleanupDays = ref(15)
const historyRecordPlanCleanupDays = ref(15)
const historyRecordRestartRetention = ref([...HISTORY_RECORD_RETENTION_ORDER])
const historyRecordSettingsReady = ref(false)
const historyRecordSettingsLoading = ref(false)
const historyRecordSaveSeq = createMutationSequence()

let loadHistoryRecordSettingsPromise = null

const normalizeCleanupDays = (rawValue, fallback = 15) => {
  const parsed = Number.parseInt(rawValue, 10)
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : fallback
}

const normalizeRestartRetention = (rawValue) => {
  const source = Array.isArray(rawValue) ? rawValue : []
  return HISTORY_RECORD_RETENTION_ORDER.filter((option) =>
    source.map((item) => String(item || '').trim().toUpperCase()).includes(option),
  )
}

const applyHistoryRecordSettingsPayload = (payload) => {
  historyRecordTaskCleanupDays.value = normalizeCleanupDays(payload?.task_cleanup_days, 15)
  historyRecordPlanCleanupDays.value = normalizeCleanupDays(payload?.plan_cleanup_days, 15)
  historyRecordRestartRetention.value = normalizeRestartRetention(payload?.restart_retention)

  return {
    taskCleanupDays: historyRecordTaskCleanupDays.value,
    planCleanupDays: historyRecordPlanCleanupDays.value,
    restartRetention: [...historyRecordRestartRetention.value],
  }
}

const requestHistoryRecordSettings = async () => {
  const { data } = await api.get('/settings/history-records')
  return data || {}
}

export function useHistoryRecordSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const retainTaskHistory = computed(() =>
    historyRecordRestartRetention.value.includes(HISTORY_RECORD_RETENTION_TASK),
  )
  const retainPlanHistory = computed(() =>
    historyRecordRestartRetention.value.includes(HISTORY_RECORD_RETENTION_PLAN),
  )

  const loadHistoryRecordSettings = async () => {
    if (loadHistoryRecordSettingsPromise) return loadHistoryRecordSettingsPromise

    historyRecordSettingsLoading.value = true
    loadHistoryRecordSettingsPromise = requestHistoryRecordSettings()
      .then((payload) => {
        applyHistoryRecordSettingsPayload(payload)
        historyRecordSettingsReady.value = true
        return payload
      })
      .catch((error) => {
        historyRecordSettingsReady.value = true
        throw error
      })
      .finally(() => {
        historyRecordSettingsLoading.value = false
        loadHistoryRecordSettingsPromise = null
      })

    return loadHistoryRecordSettingsPromise
  }

  const ensureHistoryRecordSettingsLoaded = async () => {
    if (historyRecordSettingsReady.value && !isPageRefreshing()) return
    await loadHistoryRecordSettings()
  }

  const updateHistoryRecordSettings = async ({
    taskCleanupDays,
    planCleanupDays,
    restartRetention,
  } = {}) => {
    const payload = {}
    const previousPayload = {
      task_cleanup_days: historyRecordTaskCleanupDays.value,
      plan_cleanup_days: historyRecordPlanCleanupDays.value,
      restart_retention: [...historyRecordRestartRetention.value],
    }
    if (taskCleanupDays !== undefined) {
      payload.task_cleanup_days = normalizeCleanupDays(
        taskCleanupDays,
        historyRecordTaskCleanupDays.value,
      )
    }
    if (planCleanupDays !== undefined) {
      payload.plan_cleanup_days = normalizeCleanupDays(
        planCleanupDays,
        historyRecordPlanCleanupDays.value,
      )
    }
    if (restartRetention !== undefined) {
      payload.restart_retention = normalizeRestartRetention(restartRetention)
    }

    if (!Object.keys(payload).length) {
      return previousPayload
    }

    const seq = historyRecordSaveSeq.next()
    const optimisticPayload = {
      task_cleanup_days:
        payload.task_cleanup_days !== undefined
          ? payload.task_cleanup_days
          : previousPayload.task_cleanup_days,
      plan_cleanup_days:
        payload.plan_cleanup_days !== undefined
          ? payload.plan_cleanup_days
          : previousPayload.plan_cleanup_days,
      restart_retention:
        payload.restart_retention !== undefined
          ? [...payload.restart_retention]
          : [...previousPayload.restart_retention],
    }
    applyHistoryRecordSettingsPayload(optimisticPayload)

    try {
      const { data } = await api.post('/settings/history-records', payload)
      const nextPayload = data || optimisticPayload
      if (historyRecordSaveSeq.isCurrent(seq)) {
        applyHistoryRecordSettingsPayload(nextPayload)
        historyRecordSettingsReady.value = true
      }
      return nextPayload
    } catch (error) {
      if (historyRecordSaveSeq.isCurrent(seq)) {
        applyHistoryRecordSettingsPayload(previousPayload)
      }
      throw error
    }
  }

  return {
    historyRecordTaskCleanupDays,
    historyRecordPlanCleanupDays,
    historyRecordRestartRetention,
    historyRecordSettingsReady,
    historyRecordSettingsLoading,
    retainTaskHistory,
    retainPlanHistory,
    ensureHistoryRecordSettingsLoaded,
    loadHistoryRecordSettings,
    updateHistoryRecordSettings,
  }
}
