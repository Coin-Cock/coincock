import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useToast } from '@/composables/shared/useToast'
import { tGlobal } from '@/i18n'
import { reportAuthorizationPresence } from '@/services/api/authorization'
import { authorizationState, credentialVersion } from '@/services/api/connection'
import { authorizationClientJump } from './authorizationClientJump'

const HEARTBEAT_MS = 15000
const NOTICE_MS = 5000
const USER_CENTER = 'user-center'

export function useAuthorizationPresence(activeNavId, selectNav) {
  const { addToast, removeToast, toasts } = useToast()
  const shared = ref(false)
  let toastId
  let heartbeat
  let notices
  let pending = false
  let active = false
  let cursor = null
  const connectionToasts = new Set()

  function clearNotice() {
    if (toastId !== undefined) removeToast(toastId)
    toastId = undefined
  }

  function showNotice() {
    clearNotice()
    toastId = addToast({
      preference: 'shared_authorization',
      title: tGlobal('ui.authorization.shared_title'),
      message: tGlobal('ui.authorization.shared_message'),
      type: 'warning',
      size: 'normal',
      duration: NOTICE_MS,
      onClick: () => selectNav(USER_CENTER),
    })
  }

  async function report() {
    if (pending || authorizationState.value !== 'authorized') return
    pending = true
    const version = credentialVersion
    try {
      const result = await reportAuthorizationPresence(cursor)
      if (!active || version !== credentialVersion || authorizationState.value !== 'authorized') return
      cursor = result.cursor
      shared.value = result.shared
      for (const id of connectionToasts) {
        if (!toasts.value.some(toast => toast.id === id)) connectionToasts.delete(id)
      }
      for (const connection of result.connections) {
        connectionToasts.add(addToast({
          title: tGlobal('ui.authorization.new_client_title'),
          message: tGlobal('ui.authorization.new_client_message', {
            device: connection.device,
            sequence: String(connection.grant_id).padStart(2, '0'),
          }),
          type: 'info',
          size: 'normal',
          duration: 0,
          force: true,
          plainText: true,
          onClick: () => {
            if (!selectNav(USER_CENTER)) return false
            authorizationClientJump.value = connection
          },
        }))
      }
    } catch {
      // Temporarily losing the connection does not resolve a reported security warning.
    } finally {
      pending = false
    }
  }

  function reportWhenVisible() {
    if (!document.hidden) void report()
  }

  function clearConnectionNotices() {
    connectionToasts.forEach(removeToast)
    connectionToasts.clear()
    cursor = null
    authorizationClientJump.value = null
  }

  watch(authorizationState, (state) => {
    if (state === 'authorized') {
      void report()
    } else {
      shared.value = false
      clearConnectionNotices()
    }
  })

  watch([shared, activeNavId], ([isShared, page]) => {
    clearInterval(notices)
    clearNotice()
    if (page !== USER_CENTER) authorizationClientJump.value = null
    if (!isShared || page === USER_CENTER) return
    showNotice()
    notices = setInterval(showNotice, NOTICE_MS)
  }, { flush: 'sync' })

  onMounted(() => {
    active = true
    void report()
    heartbeat = setInterval(report, HEARTBEAT_MS)
    document.addEventListener('visibilitychange', reportWhenVisible)
  })
  onUnmounted(() => {
    active = false
    clearInterval(heartbeat)
    clearInterval(notices)
    clearNotice()
    clearConnectionNotices()
    document.removeEventListener('visibilitychange', reportWhenVisible)
  })
}
