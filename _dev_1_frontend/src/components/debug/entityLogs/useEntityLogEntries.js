import { computed, ref, watch } from 'vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { FRONTEND_POLLING_KEYS, getFrontendPollingIntervalMs } from '@/composables/app/useFrontendPollingSettings'
import {
  isMonitorLogKind,
  loadCachedTradeLogs,
  logTimestamp,
  matchesRecordLog,
  mergeEntityLogs,
  tradeLogSnapshot,
} from './entityLogData'

export const useEntityLogEntries = (entry, isVisible) => {
  const { globalTasks } = useGlobalTasks()
  const { localPlans } = usePlanStore()
  const childIds = ref(new Set())
  const entries = ref([])
  const downloading = ref(false)
  const showChildren = ref(true)
  const monitorLog = isMonitorLogKind(entry.kind)
  const endpoint = `/system/entity-logs/${entry.kind}/${encodeURIComponent(entry.id)}`
  let serverCutoff = null

  watch(() => {
    if (entry.kind !== 'plan') return []
    const tasks = Object.values(globalTasks.value)
    const ids = new Set([entry.id])
    let previousSize = 0
    while (ids.size !== previousSize) {
      previousSize = ids.size
      tasks.forEach((task) => {
        if (ids.has(task.parent_id)) ids.add(task.task_id)
      })
    }
    ids.delete(entry.id)
    const plan = localPlans.value.find((item) => item.plan_id === entry.id)
    for (const slot of plan?.slots || []) {
      for (const task of slot.tasks || []) {
        if (task.task_id && !task.isPlaceholder) ids.add(task.task_id)
      }
    }
    return [...ids]
  }, (ids) => { childIds.value = new Set([...childIds.value, ...ids]) }, { immediate: true })

  const isChild = (log) => [...childIds.value].some((id) => matchesRecordLog(log, id))
  const isIncluded = (log) => matchesRecordLog(log, entry.id) || isChild(log)

  watch([tradeLogSnapshot, childIds], ([logs]) => {
    if (monitorLog || !logs) return
    const incoming = logs.filter((log) => isIncluded(log) &&
      (serverCutoff === null || logTimestamp(log) >= serverCutoff))
    entries.value = mergeEntityLogs(entries.value, incoming)
  }, { immediate: true })
  if (monitorLog) {
    watch(isVisible, (visible, _, onCleanup) => {
      if (!visible) return
      const controller = new AbortController()
      let timer
      const poll = async () => {
        try {
          const { data } = await api.get(endpoint, {
            params: { recent: true },
            signal: controller.signal,
          })
          if (controller.signal.aborted) return
          const incoming = data.items.filter((log) => serverCutoff === null || logTimestamp(log) >= serverCutoff)
          entries.value = mergeEntityLogs(entries.value, incoming)
        } catch {
          // 下一轮继续接收，保留已显示的日志。
        } finally {
          if (!controller.signal.aborted) {
            timer = setTimeout(poll, getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.SYSTEM_LOGS))
          }
        }
      }
      onCleanup(() => {
        controller.abort()
        clearTimeout(timer)
      })
      void poll()
    }, { immediate: true })
  } else {
    loadCachedTradeLogs()
  }

  const download = async () => {
    if (downloading.value) return
    downloading.value = true
    try {
      const { data } = await api.get(endpoint)
      childIds.value = new Set([...childIds.value, ...data.child_ids])
      serverCutoff = Date.parse(data.snapshot_time)
      const live = entries.value.filter((log) => logTimestamp(log) >= serverCutoff)
      entries.value = mergeEntityLogs(data.items, live)
    } catch {
      window.alert(tGlobal('ui.entity_log_window.text.download_failed'))
    } finally {
      downloading.value = false
    }
  }

  return {
    downloading, showChildren, download, isChild,
    visibleEntries: computed(() => entries.value.filter((log) => showChildren.value || !isChild(log))),
  }
}
