import { tGlobal } from '@/i18n'

export function validateThreshold(dependencies) {
  if (
    dependencies.triggerValue.value === '' ||
    dependencies.triggerValue.value === null ||
    dependencies.triggerValue.value === undefined
  ) {
    alert(tGlobal('strategy.strategy_alert.dialog.enter_trigger_threshold'))
    return false
  }
  return true
}
