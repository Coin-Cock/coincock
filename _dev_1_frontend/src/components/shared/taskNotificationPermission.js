import { tGlobal } from '@/i18n'
import { useToast } from '@/composables/shared/useToast'
import { isMobile } from '@/services/api/clientPlatform'
import { requestMobileAlertPermission } from '@/components/strategies/alert/notifications/alertMobileDelivery'

export function warnTaskNotification(code) {
  useToast().addToast({
    title: tGlobal('ui.alert_notifications.attention'),
    message: tGlobal(`ui.alert_notifications.${code}`),
    type: 'warning',
    duration: 5000,
    force: true,
  })
}

// 设备权限独立于任务开关，本机拒绝授权不应妨碍其他已授权设备接收提醒。
export async function requestTaskNotificationPermission() {
  if (isMobile) return requestMobileAlertPermission()
  try {
    if (typeof Notification !== 'undefined') {
      if (Notification.permission === 'granted') return
      if (Notification.permission === 'default' && await Notification.requestPermission() === 'granted') return
    }
  } catch {
    // 由下方统一提示本机权限不可用。
  }
  warnTaskNotification('notification_blocked')
}
