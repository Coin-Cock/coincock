import { ref, shallowRef, watch } from 'vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { authorizationClientId } from '@/services/api/authorizationClient'
import { authorizationState, credentialVersion, serverAddress } from '@/services/api/connection'
import { isNative, isAppleMobile, isAppleStandalone } from '@/services/api/clientPlatform'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { readAlertNotificationOverrides } from '@/components/strategies/shared/alertTaskNotificationPrefs'
import { ensureAlertWorker } from './alertWorker'

export const showApplePushSettings = !isWebsiteDemo && !isNative && isAppleMobile
export const isAppleHomeScreen = !isWebsiteDemo && isAppleStandalone
export const applePushEnabled = ref(false)
export const applePushAvailable = shallowRef(null)
export const applePushRefreshing = ref(false)
let refreshInProgress
let changing = false

if (isAppleHomeScreen) {
  watch([serverAddress, authorizationState], () => {
    applePushEnabled.value = false
    applePushAvailable.value = null
  }, { flush: 'sync' })
}

function matchesApplicationKey(subscription, key) {
  const buffer = subscription?.options.applicationServerKey
  if (!buffer) return false
  const bytes = new Uint8Array(buffer)
  return bytes.length === key.length && key.every((byte, index) => bytes[index] === byte)
}

async function subscriptionFingerprint(subscription) {
  const { endpoint, keys } = subscription.toJSON()
  const payload = new TextEncoder().encode(JSON.stringify([endpoint, keys.p256dh, keys.auth]))
  const digest = await crypto.subtle.digest('SHA-256', payload)
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('')
}

function saveSubscription(context, subscription, expectedFingerprint) {
  return api.put(context.endpoint, {
    ...subscription.toJSON(),
    application_server_key: context.publicKey,
    expected_fingerprint: expectedFingerprint,
    title: tGlobal('ui.alert_notifications.web_push_title'),
    body: tGlobal('ui.alert_notifications.web_push_body'),
    task_preferences: readAlertNotificationOverrides(),
  })
}

async function readPushState() {
  const address = serverAddress.value
  const version = credentialVersion
  const current = () => serverAddress.value === address && credentialVersion === version &&
    authorizationState.value === 'authorized'
  const clientId = await authorizationClientId()
  if (!current()) return
  const endpoint = `/alert/web-push/${clientId}`
  const [{ data }, worker] = await Promise.all([api.get(endpoint), ensureAlertWorker()])
  const subscription = await worker.pushManager.getSubscription()
  if (!current()) return
  const keyBase64 = data.public_key.replace(/-/g, '+').replace(/_/g, '/')
  const key = Uint8Array.from(atob(keyBase64), char => char.charCodeAt(0))
  const registered = Boolean(data.fingerprint)
  const canSync = registered && Notification.permission === 'granted' && matchesApplicationKey(subscription, key)
  const context = { worker, endpoint, key, publicKey: data.public_key, registered, repair: registered && !canSync, current }
  applePushAvailable.value = context
  if (!canSync) {
    applePushEnabled.value = false
    return
  }
  const fingerprint = await subscriptionFingerprint(subscription)
  if (!current()) return
  if (fingerprint !== data.fingerprint) {
    applePushEnabled.value = false
    await saveSubscription(context, subscription, data.fingerprint)
  }
  if (current()) applePushEnabled.value = true
}

export function refreshApplePush() {
  if (!isAppleHomeScreen || !window.isSecureContext || !('PushManager' in window) ||
      changing || authorizationState.value !== 'authorized') return
  if (!refreshInProgress) {
    applePushRefreshing.value = true
    refreshInProgress = readPushState().finally(() => {
      refreshInProgress = null
      applePushRefreshing.value = false
    })
  }
  return refreshInProgress
}

export async function toggleApplePush({ disable = false } = {}) {
  const context = applePushAvailable.value
  if (!context?.current() || refreshInProgress || changing) throw new Error('ALERT_WEB_PUSH_UNAVAILABLE')
  const { worker, endpoint, key } = context
  changing = true
  try {
    if (disable || (context.registered && !context.repair)) {
      await api.delete(endpoint)
      if (!context.current()) return
      applePushEnabled.value = false
      applePushAvailable.value = { ...context, registered: false, repair: false }
      const subscription = await worker.pushManager.getSubscription()
      if (context.current()) await subscription?.unsubscribe()
      return
    }
    if (Notification.permission === 'default') await Notification.requestPermission()
    if (Notification.permission !== 'granted' || !context.current()) throw new Error('ALERT_WEB_PUSH_UNAVAILABLE')
    const existing = await worker.pushManager.getSubscription()
    if (!context.current()) return
    const matching = matchesApplicationKey(existing, key)
    if (existing && !matching) await existing.unsubscribe()
    if (!context.current()) return
    const subscription = matching ? existing :
      await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key })
    if (!context.current()) return
    await saveSubscription(context, subscription)
    if (!context.current()) return
    applePushEnabled.value = true
    applePushAvailable.value = { ...context, registered: true, repair: false }
  } finally {
    changing = false
  }
}

export async function updateApplePushTaskPreference(taskId, enabled) {
  if (!applePushEnabled.value) return
  const { endpoint } = applePushAvailable.value
  await api.put(`${endpoint}/tasks/${encodeURIComponent(taskId)}`, { enabled })
}
