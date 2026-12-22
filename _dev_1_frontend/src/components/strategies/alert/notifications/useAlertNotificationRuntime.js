import { onMounted, onBeforeUnmount, watch } from 'vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { isMobile } from '@/services/api/clientPlatform'
import { useToast } from '@/composables/shared/useToast'
import { requestGlobalTasksFullSnapshot, useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import { systemPowerLocked } from '@/composables/app/systemPowerState'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import {
  ALERT_TASK_NOTIFICATION_PREFS_UPDATED_EVENT,
  resolveAlertTaskNotificationPrefs,
} from '@/components/strategies/shared/alertTaskNotificationPrefs'
import { alertTriggerCount, createAlertNotificationQueue } from './alertNotificationQueue'
import { createAlertBrowserDelivery } from './alertBrowserDelivery'
import { refreshApplePush } from './alertApplePush'
import { refreshAndroidAlertMonitor, updateAndroidAlertMonitorPreferences } from './alertAndroidMonitor'

// 挂在应用外壳，任务列表、计划视图及页面缓存的生命周期均不影响提醒。
export function useAlertNotificationRuntime() {
  const { globalTasks, fetchGlobalTasks } = useGlobalTasks()
  const { addToast, removeToast } = useToast()
  const warnings = new Map()
  const runningTasks = new Set()
  const pendingIds = new Set()
  const observedCounts = new Map()
  let timer = null
  let mounted = false
  let polling = false
  let lastPollAt = 0
  let lastWakeAt = 0

  const warn = (code) => {
    if (!mounted || warnings.has(code)) return
    const message = isMobile && code.startsWith('notification_') ? `mobile_${code}` : code
    const toastId = addToast({
      preference: `alert_${code}`,
      title: tGlobal('ui.alert_notifications.attention'),
      message: tGlobal(`ui.alert_notifications.${message}`),
      type: 'warning',
      duration: 0,
    })
    if (toastId !== undefined) warnings.set(code, toastId)
  }
  const recovered = (code) => {
    if (warnings.has(code)) removeToast(warnings.get(code))
    warnings.delete(code)
  }
  const delivery = createAlertBrowserDelivery({ warn, recovered, retry: () => pump() })
  const queue = createAlertNotificationQueue({
    storage: localStorage,
    lock: (name, task) => isMobile
      ? task()
      : navigator.locks.request(name, { ifAvailable: true }, (held) => held ? task() : undefined),
    prefs: resolveAlertTaskNotificationPrefs,
    audio: delivery.audio,
    notify: delivery.notify,
    ack: (id) => api.post(`/tasks/${id}/ack_alert`),
  })

  const pump = () => {
    if (!mounted || systemPowerLocked.value) return
    const ids = new Set(pendingIds)
    for (const task of Object.values(globalTasks.value)) {
      if (task.strategy_name === 'alert' && observedCounts.get(task.task_id) !== alertTriggerCount(task)) {
        ids.add(task.task_id)
      }
    }
    for (const id of ids) {
      if (runningTasks.has(id)) continue
      runningTasks.add(id)
      void queue.processTask(id, () => globalTasks.value[id])
        .then((result) => {
          if (!result) return
          observedCounts.set(id, result.count)
          if (result.pending) pendingIds.add(id)
          else pendingIds.delete(id)
          recovered('storage_failed')
        })
        .catch(() => warn('storage_failed'))
        .finally(() => runningTasks.delete(id))
    }
  }

  const poll = async () => {
    if (!mounted || systemPowerLocked.value || polling) return
    polling = true
    clearTimeout(timer)
    try {
      await refreshAndroidAlertMonitor()?.catch(() => {})
      // 页面长时间未执行时主动完整查询，覆盖暂停期间已进入终态的任务。
      if (Date.now() - lastPollAt > 30000) requestGlobalTasksFullSnapshot()
      lastPollAt = Date.now()
      await fetchGlobalTasks()
      pump()
    } finally {
      polling = false
      if (mounted && !systemPowerLocked.value) {
        timer = setTimeout(poll, getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.GLOBAL_TASKS))
      }
    }
  }

  const wake = () => {
    pump()
    if (Date.now() - lastWakeAt < 1000 || systemPowerLocked.value) return
    lastWakeAt = Date.now()
    void refreshApplePush()?.catch(() => {})
    requestGlobalTasksFullSnapshot()
    void poll()
  }
  const gesture = (event) => {
    if (!event.isTrusted || systemPowerLocked.value) return
    delivery.unlockAudio()
    pump()
  }
  const visible = () => {
    if (document.visibilityState === 'visible') wake()
  }
  const storageUpdated = (event) => {
    if (event.key?.startsWith('alert_browser_delivery:')) {
      pendingIds.add(event.key.slice('alert_browser_delivery:'.length))
      pump()
    } else if (event.key === 'alert_task_notification_overrides') pump()
  }
  const settingsUpdated = (event) => {
    const keys = event.detail?.changedKeys || []
    if (!keys.length || keys.includes(FRONTEND_POLLING_KEYS.GLOBAL_TASKS)) void poll()
  }
  const notificationPrefsUpdated = () => {
    void updateAndroidAlertMonitorPreferences()?.catch(() => {})
    pump()
  }

  watch(globalTasks, (tasks) => {
    if (!mounted || systemPowerLocked.value) return
    for (const task of Object.values(tasks)) {
      if (task.strategy_name !== 'alert' || !resolveAlertTaskNotificationPrefs(task).enableAudio) continue
      void delivery.prepareAudio(task).catch(() => warn('audio_failed'))
    }
    pump()
  })
  watch(systemPowerLocked, (locked) => {
    clearTimeout(timer)
    if (!locked) wake()
  })

  onMounted(() => {
    mounted = true
    try {
      queue.taskIds().forEach((id) => pendingIds.add(id))
    } catch {
      warn('storage_failed')
    }
    window.addEventListener('pointerdown', gesture, true)
    window.addEventListener('keydown', gesture, true)
    window.addEventListener('focus', wake)
    window.addEventListener('online', wake)
    window.addEventListener('pageshow', wake)
    window.addEventListener('storage', storageUpdated)
    window.addEventListener(ALERT_TASK_NOTIFICATION_PREFS_UPDATED_EVENT, notificationPrefsUpdated)
    window.addEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, settingsUpdated)
    document.addEventListener('visibilitychange', visible)
    document.addEventListener('resume', wake)
    const pushState = refreshApplePush()
    if (pushState) void pushState.catch(() => {}).finally(wake)
    else wake()
  })

  onBeforeUnmount(() => {
    mounted = false
    clearTimeout(timer)
    delivery.close()
    window.removeEventListener('pointerdown', gesture, true)
    window.removeEventListener('keydown', gesture, true)
    window.removeEventListener('focus', wake)
    window.removeEventListener('online', wake)
    window.removeEventListener('pageshow', wake)
    window.removeEventListener('storage', storageUpdated)
    window.removeEventListener(ALERT_TASK_NOTIFICATION_PREFS_UPDATED_EVENT, notificationPrefsUpdated)
    window.removeEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, settingsUpdated)
    document.removeEventListener('visibilitychange', visible)
    document.removeEventListener('resume', wake)
  })
}
