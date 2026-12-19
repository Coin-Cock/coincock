import { tGlobal } from '@/i18n'
import { isPredictionMarketMarketInput } from '@/components/strategies/predictionMarket/pmShared'

export function validateRequired(dependencies) {
  const rawPmLink = String(dependencies.pmEventIdentifier.value || '').trim()
  if (!rawPmLink) {
    alert(tGlobal('ui.app.text.prediction_markets_fill_identifier_first'))
    return false
  }
  if (!isPredictionMarketMarketInput(rawPmLink)) {
    alert(tGlobal('ui.app.text.prediction_markets_invalid_specific_market_link'))
    return false
  }
  if (!dependencies.alertPmExecutionTokenId.value) {
    alert(tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'))
    return false
  }
  return true
}
