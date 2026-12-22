import { invoke } from '@tauri-apps/api/core'
import { shallowRef } from 'vue'
import { tGlobal } from '@/i18n'
import { isAndroidNative } from '@/services/api/clientPlatform'
import { serverAddress } from '@/services/api/connection'
import { readAlertNotificationOverrides } from '@/components/strategies/shared/alertTaskNotificationPrefs'
import { requestMobileAlertPermission } from './alertMobileDelivery'

export const androidAlertMonitor = shallowRef({ running: false, ready: false })
let pendingStatus

export function refreshAndroidAlertMonitor() {
  if (!isAndroidNative) return
  if (!pendingStatus) {
    pendingStatus = invoke('android_alert_monitor_status')
      .then((status) => {
        androidAlertMonitor.value = { running: status.running, ready: status.ready && status.origin === serverAddress.value }
      })
      .finally(() => { pendingStatus = null })
  }
  return pendingStatus
}

export function openAndroidAlertSettings(page) {
  return invoke('android_alert_monitor_open_settings', { page })
}

export async function toggleAndroidAlertMonitor() {
  if (androidAlertMonitor.value.running) {
    await invoke('android_alert_monitor_stop')
    androidAlertMonitor.value = { running: false, ready: false }
    return
  }
  if (!await requestMobileAlertPermission()) {
    await openAndroidAlertSettings('notifications')
    return
  }
  await invoke('android_alert_monitor_start', {
    labels: {
      ongoingTitle: tGlobal('ui.alert_notifications.android_monitor_title'),
      ongoingBody: tGlobal('ui.alert_notifications.android_monitor_running'),
      alertTitle: tGlobal('ui.alert_notifications.web_push_title'),
      alertBody: tGlobal('ui.alert_notifications.web_push_body'),
      alertChannel: tGlobal('ui.alert_notifications.web_push_title'),
      monitorChannel: tGlobal('ui.alert_notifications.android_monitor_title'),
    },
    preferences: readAlertNotificationOverrides(),
  })
  androidAlertMonitor.value = { running: true, ready: false }
  await openAndroidAlertSettings('app')
}

export function updateAndroidAlertMonitorPreferences() {
  if (!isAndroidNative || !androidAlertMonitor.value.running) return
  return invoke('android_alert_monitor_preferences', { preferences: readAlertNotificationOverrides() })
}
