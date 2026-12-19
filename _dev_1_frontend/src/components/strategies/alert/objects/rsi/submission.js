import { tGlobal } from '@/i18n'

export function validateThreshold(dependencies) {
  if (dependencies.triggerValue.value === '' || dependencies.triggerValue.value === null) {
    alert(tGlobal('strategy.strategy_alert.dialog.enter_rsi_threshold'))
    return false
  }
  const rsiVal = parseFloat(dependencies.triggerValue.value)
  if (isNaN(rsiVal) || rsiVal < 0 || rsiVal > 100) {
    alert(tGlobal('strategy.strategy_alert.dialog.rsi_threshold_between_0_100'))
    return false
  }
  return true
}
