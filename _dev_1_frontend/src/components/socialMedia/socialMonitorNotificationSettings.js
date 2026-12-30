import { DEFAULT_ALERT_AUDIO_FILE } from '@/constants/app/alertAudioFiles'
import { isMobile } from '@/services/api/clientPlatform'
import { requestMobileAlertPermission } from '@/components/strategies/alert/notifications/alertMobileDelivery'
import { readCustomSelectDefault } from '@/utils/customSelectDefault'

export const socialMonitorAudioDefaultKey = (scope) => `social_monitor_${scope}_audio_default`
const preferencesKey = (scope) => `social_monitor_${scope}_notification`

export function readSocialMonitorNotification(scope) {
  const defaults = { enableAudio: false, enableNotify: true, audioFile: DEFAULT_ALERT_AUDIO_FILE }
  if (!scope) return defaults
  let saved, starred
  try {
    saved = JSON.parse(localStorage.getItem(preferencesKey(scope)) ?? '{}')
    starred = readCustomSelectDefault(socialMonitorAudioDefaultKey(scope))
  } catch {
    return defaults
  }
  return {
    enableAudio: saved?.enableAudio ?? defaults.enableAudio,
    enableNotify: saved?.enableNotify ?? defaults.enableNotify,
    audioFile: starred || saved?.audioFile || defaults.audioFile,
  }
}

export function saveSocialMonitorNotification(scope, settings) {
  try {
    localStorage.setItem(preferencesKey(scope), JSON.stringify(settings))
  } catch {
    // 当前表单的选择仍可随任务保存。
  }
}

export async function requestSocialMonitorNotificationPermission(settings) {
  if (!settings.enableNotify) return
  if (isMobile) return requestMobileAlertPermission()
  if (typeof Notification !== 'undefined') {
    return Notification.permission === 'default' ? Notification.requestPermission() : Notification.permission
  }
}
