import { tGlobal } from '@/i18n'

export function validateRequired(dependencies) {
  const h = parseInt(dependencies.timerHours.value || 0)
  const m = parseInt(dependencies.timerMinutes.value || 0)
  const s = parseInt(dependencies.timerSeconds.value || 0)
  if (h + m + s <= 0) {
    alert(tGlobal('strategy.strategy_alert.dialog.enter_one_time_unit'))
    return false
  }
  return true
}
