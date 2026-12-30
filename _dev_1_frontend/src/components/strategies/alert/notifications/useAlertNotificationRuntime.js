import { onMounted, onBeforeUnmount, watch } from 'vue'
import { tGlobal } from '@/i18n'
import { isMobile } from '@/services/api/clientPlatform'
import { authorizationState, serverAddress } from '@/services/api/connection'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import { useToast } from '@/composables/shared/useToast'
import { systemPowerLocked } from '@/composables/app/systemPowerState'
import { createAlertNotificationQueue } from './alertNotificationQueue'
import { createAlertBrowserDelivery } from './alertBrowserDelivery'
import { refreshApplePush } from './alertApplePush'
import { refreshAndroidAlertMonitor } from './alertAndroidMonitor'
import { createTriggerFeed, triggerQueueId } from './triggerFeed'

// 挂在应用外壳，任务列表、计划视图及页面缓存的生命周期均不影响提醒。
export function useAlertNotificationRuntime() {
  const { addToast, removeToast } = useToast()
  const warnings = new Map()
  const { globalTasks } = useGlobalTasks()
  let timer
  let mounted = false
  let generation = 0
  const active = () => mounted && !systemPowerLocked.value && authorizationState.value === 'authorized'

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
  const localLocks = new Set()
  const queue = createAlertNotificationQueue({
    storage: localStorage,
    lock: async (name, task, wait = false) => {
      if (navigator.locks) {
        return navigator.locks.request(name, { ifAvailable: !wait }, (held) => held ? task() : undefined)
      }
      if (wait) return task()
      if (localLocks.has(name)) return
      localLocks.add(name)
      try { return await task() } finally { localLocks.delete(name) }
    },
    audio: delivery.audio,
    notify: delivery.notify,
  })
  watch(globalTasks, (tasks) => {
    if (!active()) return
    for (const task of Object.values(tasks)) {
      if (task.strategy_name === 'alert' && task.params?.enableAudio === true) {
        void delivery.prepareAudio(task).catch(() => warn('audio_failed'))
      }
    }
  })
  const feed = createTriggerFeed(queue, () => pump(), () => warn('storage_failed'))
  const pump = async () => {
    if (!active()) return
    const current = generation
    const valid = () => active() && generation === current
    try {
      await refreshAndroidAlertMonitor()?.catch(() => {})
      if (!valid()) return
      const pending = await queue.process(triggerQueueId(), valid)
      recovered('storage_failed')
      if (pending && valid() && !timer) {
        timer = setTimeout(() => {
          timer = undefined
          void pump()
        }, 3000)
      }
    } catch {
      warn('storage_failed')
    }
  }
  const stop = () => {
    generation++
    feed.stop()
    clearTimeout(timer)
    timer = undefined
  }
  const wake = () => {
    if (!active()) return
    const current = generation
    feed.start()
    const start = () => {
      if (current !== generation || !active()) return
      void pump()
    }
    const push = refreshApplePush()
    if (push) void push.catch(() => {}).finally(start)
    else start()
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
    if (event.key === triggerQueueId() && event.newValue &&
        JSON.parse(event.newValue).cursor !== JSON.parse(event.oldValue || '{}').cursor) void pump()
  }
  watch([systemPowerLocked, serverAddress, authorizationState], () => {
    stop()
    wake()
  })

  onMounted(() => {
    mounted = true
    window.addEventListener('pointerdown', gesture, true)
    window.addEventListener('keydown', gesture, true)
    window.addEventListener('focus', wake)
    window.addEventListener('online', wake)
    window.addEventListener('pageshow', wake)
    window.addEventListener('storage', storageUpdated)
    document.addEventListener('visibilitychange', visible)
    document.addEventListener('resume', wake)
    wake()
  })

  onBeforeUnmount(() => {
    mounted = false
    stop()
    delivery.close()
    window.removeEventListener('pointerdown', gesture, true)
    window.removeEventListener('keydown', gesture, true)
    window.removeEventListener('focus', wake)
    window.removeEventListener('online', wake)
    window.removeEventListener('pageshow', wake)
    window.removeEventListener('storage', storageUpdated)
    document.removeEventListener('visibilitychange', visible)
    document.removeEventListener('resume', wake)
  })
}
