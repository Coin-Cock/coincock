import { tGlobal } from '@/i18n'

export function validateRequired(dependencies) {
  if (
    !dependencies.socialMediaPlatformOptions.value.some(
      (item) => item.value === dependencies.alertSelectedSocialMediaPlatform.value,
    )
  ) {
    alert(tGlobal('strategy.strategy_alert.dialog.select_social_media_platform'))
    return false
  }
  if (!dependencies.socialMediaMonitorTaskId.value) {
    alert(tGlobal('strategy.strategy_alert.dialog.select_social_media_monitor_task'))
    return false
  }
  return true
}
