import { tGlobal } from '@/i18n'
import { ALERT_SCHEDULED_TIME_MODES } from '@/components/strategies/alert/alertOptions'

export function validateRequired(dependencies) {
  if (
    !dependencies.alertScheduledTimeComplete.value ||
    !dependencies.alertScheduledTimeValid.value
  ) {
    alert(tGlobal('strategy.strategy_alert.dialog.enter_full_or_allowed_partial_time'))
    return false
  }
  if (dependencies.alertScheduledTimeInputMode.value === ALERT_SCHEDULED_TIME_MODES.ONCE) {
    const scheduledDate = dependencies.alertGetScheduledDate()
    if (!scheduledDate) {
      alert(tGlobal('strategy.strategy_alert.dialog.enter_full_or_allowed_partial_time'))
      return false
    }
    const now = new Date()
    if (scheduledDate <= now) {
      alert(tGlobal('strategy.strategy_alert.dialog.set_time_future'))
      return false
    }
  }
  return true
}
