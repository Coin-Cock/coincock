import { tGlobal } from '@/i18n'
import { isPredictionMarketAccountId } from '@/composables/predictionMarkets/predictionMarketAccount'

export const isPredictionMarketPlanAllowed = (planKey, handoffType = '') => {
  const normalizedPlanKey = String(planKey || '').trim().toUpperCase()
  if (normalizedPlanKey === 'GRID02') return true
  if (normalizedPlanKey === 'GC') return true
  if (normalizedPlanKey === 'HANDOFF') {
    return String(handoffType || '').trim().toUpperCase() === 'CUSTOM'
  }
  return false
}

export const resolvePredictionMarketPlanBlockedReason = ({
  selectedAccount,
  planKey,
  handoffType = '',
  cryptoAccountHint = tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first_plan'),
} = {}) => {
  const isPmAccount = isPredictionMarketAccountId(selectedAccount)
  if (!isPmAccount) return ''
  return isPredictionMarketPlanAllowed(planKey, handoffType) ? '' : cryptoAccountHint
}
