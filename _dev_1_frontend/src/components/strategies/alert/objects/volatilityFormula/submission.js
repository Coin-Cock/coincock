import { tGlobal } from '@/i18n'

export function validateRequired(dependencies) {
  if (!dependencies.volatilityFormulaInput.value) {
    alert(tGlobal('strategy.strategy_alert.dialog.enter_formula'))
    return false
  }
  if (!dependencies.volatilityFormulaConfirmed.value) {
    alert(tGlobal('strategy.strategy_alert.dialog.click_ok_first_verify_validity_formula'))
    return false
  }
  return true
}
