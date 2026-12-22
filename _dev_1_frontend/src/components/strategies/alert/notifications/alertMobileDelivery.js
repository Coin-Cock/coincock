import { invoke } from '@tauri-apps/api/core'
import { tGlobal } from '@/i18n'

export async function requestMobileAlertPermission() {
  try {
    if (await invoke('request_alert_notification_permission')) return true
    window.alert(tGlobal('ui.alert_notifications.mobile_notification_blocked'))
  } catch {
    window.alert(tGlobal('ui.alert_notifications.mobile_notification_failed'))
  }
  return false
}

export function showMobileAlertNotification(title, body) {
  return invoke('show_alert_notification', { title, body })
}
