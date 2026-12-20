import { onBeforeUnmount, onMounted, watch } from 'vue'
import {
  FRONTEND_POLLING_KEYS, getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import { useToast } from '@/composables/shared/useToast'
import { tGlobal } from '@/i18n'
import { noticePopupPriorities } from './noticePopupPreferences'
import { fetchOfficialNoticeIndex } from './officialNotifications'

const seenStorageKey = 'trade_official_notice_seen_ids'
const maxTimerDelay = 2_147_483_647
const toastTypes = { normal: 'info', important: 'warning', urgent: 'error' }

function readSeenIds() {
  try {
    const ids = JSON.parse(localStorage.getItem(seenStorageKey))
    return Array.isArray(ids) && ids.every((id) => typeof id === 'string') ? ids : null
  } catch {
    return null
  }
}

function storeSeenIds(ids) {
  try {
    localStorage.setItem(seenStorageKey, JSON.stringify([...ids]))
  } catch {
    // 存储不可用时只在当前会话去重。
  }
}

export function useOfficialNoticePolling(openNotice) {
  const { addToast, removeToast, toasts } = useToast()
  const toastIds = new Set()
  let seenIds = null

  onBeforeUnmount(() => {
    for (const id of toastIds) removeToast(id)
  })

  onMounted(() => {
    watch([
      () => getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.OFFICIAL_NOTICES),
      noticePopupPriorities,
    ], ([interval, priorities], _, onCleanup) => {
      if (!priorities.length) return

      let stopped = false
      let timer
      let request
      onCleanup(() => {
        stopped = true
        clearTimeout(timer)
        request?.abort()
      })

      function schedule(deadline) {
        const delay = Math.min(maxTimerDelay, Math.max(0, deadline - Date.now()))
        timer = setTimeout(() => {
          if (Date.now() < deadline) schedule(deadline)
          else void poll()
        }, delay)
      }

      async function poll() {
        request = new AbortController()
        const controller = request
        const timeout = setTimeout(() => controller.abort(), 5000)
        try {
          const { notices } = await fetchOfficialNoticeIndex(controller.signal)
          if (controller.signal.aborted || stopped) return

          const storedIds = readSeenIds()
          const hasBaseline = seenIds !== null || storedIds !== null
          seenIds = new Set([...(seenIds ?? []), ...(storedIds ?? [])])
          const added = notices.filter(({ id }) => !seenIds.has(id))
          for (const { id } of added) seenIds.add(id)
          if (!hasBaseline || added.length) storeSeenIds(seenIds)
          if (!hasBaseline || !added.length) return

          const activeToastIds = new Set(toasts.value.map(({ id }) => id))
          for (const id of toastIds) {
            if (!activeToastIds.has(id)) toastIds.delete(id)
          }
          for (const { id, priority } of added) {
            if (!priorities.includes(priority)) continue
            const toastId = addToast({
              title: tGlobal(`ui.notification_center.popup_${priority}`),
              message: tGlobal('ui.notification_center.popup_open'),
              type: toastTypes[priority],
              size: 'normal',
              duration: 0,
              plainText: true,
              force: true,
              onClick: () => openNotice(id),
            })
            toastIds.add(toastId)
          }
        } catch {
          // 索引读取失败时保留已发现的通知，等下一轮再检查。
        } finally {
          clearTimeout(timeout)
          request = null
          if (!stopped) schedule(Date.now() + interval)
        }
      }

      void poll()
    }, { immediate: true })
  })
}
