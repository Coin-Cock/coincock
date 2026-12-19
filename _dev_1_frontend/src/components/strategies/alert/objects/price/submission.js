import { tGlobal } from '@/i18n'

export function validateRequired(dependencies) {
  if (!dependencies.symbol.value) {
    alert(tGlobal('strategy.strategy_alert.dialog.enter_currency_slash_trading_pair'))
    return false
  }
  return true
}
