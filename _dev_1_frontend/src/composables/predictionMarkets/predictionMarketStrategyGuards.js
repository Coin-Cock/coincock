import { tGlobal } from '@/i18n'
import { isPositionQuantityAlert } from '@/components/strategies/alert/objects/positionQuantity/positionQuantityDisplay'
import {
  isPredictionMarketAccountId,
  isPredictionMarketCapableAccountId,
} from '@/composables/predictionMarkets/predictionMarketAccount'

export const POLYMARKET_MARKET_BUY_QUOTE_MIN_SINGLE_ORDER_USDC = 1

const parsePositiveFiniteNumber = (rawValue) => {
  const value = Number(rawValue)
  return Number.isFinite(value) && value > 0 ? value : null
}

export const isPredictionMarketOnlyStrategy = () => {
  return false
}

export const isPredictionMarketSwitchableStrategy = (strategyKey) => {
  const normalizedKey = String(strategyKey || '').trim().toLowerCase()
  return [
    'break_even',
    'twap',
    'twbp',
    'trail',
    'btd',
    'signal',
    'chase',
    'wick',
    'limit_in_exchange',
    'cond',
    'ladder',
  ].includes(normalizedKey)
}

export const normalizePredictionMarketType = (marketType) => {
  const normalizedType = String(marketType || '').trim().toUpperCase()
  if (normalizedType === 'PM' || normalizedType === 'PREDICTION_MARKET') return 'PM'
  if (normalizedType === 'SPOT' || normalizedType === 'CASH') return 'SPOT'
  return 'FUTURES'
}

export const shouldConfirmPolymarketMarketBuyQuoteBelowMin = ({
  selectedAccount,
  marketType,
  side,
  orderMode,
  singleOrderAmount,
  minSingleOrderAmount = POLYMARKET_MARKET_BUY_QUOTE_MIN_SINGLE_ORDER_USDC,
} = {}) => {
  const amount = parsePositiveFiniteNumber(singleOrderAmount)
  const minAmount = parsePositiveFiniteNumber(minSingleOrderAmount)
  if (amount === null || minAmount === null) return false
  if (normalizePredictionMarketType(marketType) !== 'PM') return false
  if (!isPredictionMarketAccountId(selectedAccount)) return false
  if (String(side || '').trim().toUpperCase() !== 'BUY') return false
  if (String(orderMode || '').trim().toUpperCase() !== 'BY_QUOTE') return false
  return amount < minAmount
}

export const confirmPolymarketMarketBuyQuoteBelowMinIfNeeded = ({
  enabled = true,
  ...params
} = {}) => {
  if (!enabled) return true
  if (!shouldConfirmPolymarketMarketBuyQuoteBelowMin(params)) return true
  if (typeof globalThis.confirm !== 'function') return true
  return globalThis.confirm(
    tGlobal('ui.app.text.prediction_markets_polymarket_market_min_single_order_confirm'),
  )
}

export const isPredictionMarketOnlyAlertMode = (alertMode) => {
  const normalizedMode = String(alertMode || '').trim().toUpperCase()
  return normalizedMode === 'PM_AVERAGE' || normalizedMode === 'PM_PRICE' || normalizedMode === 'PM_VOLATILITY'
}

export const resolvePredictionMarketStrategyBlockedReason = ({
  selectedAccount,
  strategyKey = '',
  marketType = '',
  alertMode = '',
  pmAccountHint = tGlobal('ui.app.text.prediction_markets_switch_to_pm_account_first'),
  cryptoAccountHint = tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
} = {}) => {
  const isPmAccount = isPredictionMarketAccountId(selectedAccount)
  const isPmCapableAccount = isPredictionMarketCapableAccountId(selectedAccount)
  const normalizedStrategyKey = String(strategyKey || '').trim().toLowerCase()
  const normalizedMarketType = normalizePredictionMarketType(marketType)

  if (normalizedStrategyKey === 'alert') {
    if (isPositionQuantityAlert(normalizedStrategyKey, { alertMode })) {
      return normalizedMarketType === 'PM' ? isPmCapableAccount ? '' : pmAccountHint : isPmAccount ? cryptoAccountHint : ''
    }
    const isPmOnlyAlert = isPredictionMarketOnlyAlertMode(alertMode)
    const normalizedAlertMode = String(alertMode || '').trim().toUpperCase()
    if (
      normalizedAlertMode === 'TIMER' ||
      normalizedAlertMode === 'PROCESS_STATE' ||
      normalizedAlertMode === 'SCHEDULED_TIME' ||
      normalizedAlertMode === 'COMPOSITE_ARITHMETIC' ||
      normalizedAlertMode === 'COMPOSITE_LOGIC'
    ) {
      return ''
    }
    if (isPmOnlyAlert && !isPmCapableAccount) return pmAccountHint
    if (!isPmOnlyAlert && isPmAccount) return cryptoAccountHint
    return ''
  }

  if (isPredictionMarketSwitchableStrategy(normalizedStrategyKey)) {
    if (normalizedMarketType === 'PM') {
      return isPmCapableAccount ? '' : pmAccountHint
    }
    return isPmAccount ? cryptoAccountHint : ''
  }

  if (isPredictionMarketOnlyStrategy(normalizedStrategyKey)) {
    return isPmAccount ? '' : pmAccountHint
  }

  return isPmAccount ? cryptoAccountHint : ''
}
