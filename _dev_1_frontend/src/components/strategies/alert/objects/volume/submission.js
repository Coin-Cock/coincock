import { tGlobal } from '@/i18n'

export function validateThreshold(dependencies) {
  if (dependencies.triggerValue.value === '' || dependencies.triggerValue.value === null) {
    alert(tGlobal('strategy.strategy_alert.dialog.enter_trigger_threshold'))
    return false
  }
  const volumeVal = parseFloat(dependencies.triggerValue.value)
  if (isNaN(volumeVal) || volumeVal < 0) {
    alert(tGlobal('strategy.strategy_alert.dialog.enter_trigger_threshold'))
    return false
  }
  return true
}
