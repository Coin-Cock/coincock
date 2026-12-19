import { tGlobal } from '@/i18n'

export function validateRequired(dependencies) {
  if (!dependencies.compositeFormulaConfirmed.value) {
    alert(tGlobal('strategy.strategy_alert.dialog.click_ok_first_verify_validity_formula'))
    return false
  }
  const compositeFormulaError = dependencies.alertValidateCompositeFormula()
  if (compositeFormulaError) {
    alert(compositeFormulaError)
    return false
  }
  return true
}
