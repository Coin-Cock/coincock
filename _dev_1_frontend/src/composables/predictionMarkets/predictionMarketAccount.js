export const PREDICTION_MARKET_EXCHANGE_ID = 'polymarket'
export const HYPERLIQUID_PREDICTION_MARKET_EXCHANGE_ID = 'hyperliquid'

export const normalizePredictionMarketAccountId = (value) =>
  String(value || '')
    .trim()
    .toLowerCase()

export const isPredictionMarketAccountId = (value) => {
  const accountId = normalizePredictionMarketAccountId(value)
  if (!accountId) return false
  return accountId.split('/')[0] === PREDICTION_MARKET_EXCHANGE_ID
}

export const isPredictionMarketCapableAccountId = (value) => {
  const accountId = normalizePredictionMarketAccountId(value)
  if (!accountId) return false
  const exchangeId = accountId.split('/')[0]
  return [PREDICTION_MARKET_EXCHANGE_ID, HYPERLIQUID_PREDICTION_MARKET_EXCHANGE_ID].includes(exchangeId)
}

export const resolvePredictionMarketProviderIdFromAccount = (value) => {
  const accountId = normalizePredictionMarketAccountId(value)
  const exchangeId = accountId.split('/')[0]
  return isPredictionMarketCapableAccountId(accountId) ? exchangeId : ''
}
