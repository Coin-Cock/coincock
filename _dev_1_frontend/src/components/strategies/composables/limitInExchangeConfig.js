const normalizeExchangeId = (exchangeId) => String(exchangeId || '').trim().toLowerCase()
const normalizeMarketType = (marketType) =>
  String(marketType || '')
    .trim()
    .toUpperCase() === 'SPOT'
    ? 'SPOT'
    : 'FUTURES'

const BASE_TIF_OPTIONS = Object.freeze({
  GTC: Object.freeze({ value: 'GTC', label: 'GTC' }),
  IOC: Object.freeze({ value: 'IOC', label: 'IOC' }),
  FOK: Object.freeze({ value: 'FOK', label: 'FOK' }),
  PO: Object.freeze({ value: 'PO', label: 'Post-Only' }),
})

const FUTURES_TIF_BY_EXCHANGE = {
  default: ['PO', 'GTC', 'IOC', 'FOK'],
  hyperliquid: ['PO', 'GTC', 'IOC'],
}

const SPOT_TIF_BY_EXCHANGE = {
  default: ['GTC', 'IOC', 'FOK'],
  binance: ['GTC', 'IOC', 'FOK', 'PO'],
  okx: ['GTC', 'IOC', 'FOK', 'PO'],
  gateio: ['GTC', 'IOC', 'FOK', 'PO'],
  bybit: ['GTC', 'IOC', 'FOK'],
  bitget: ['GTC', 'IOC', 'FOK', 'PO'],
  hyperliquid: ['GTC', 'IOC', 'PO'],
}

export const normalizeLimitExecutionMode = (rawValue) =>
  String(rawValue || '')
    .trim()
    .toUpperCase() === 'MARKET'
    ? 'MARKET'
    : 'LIMIT'

export const getLimitInExchangePostOnlyLabel = (exchangeId) =>
  normalizeExchangeId(exchangeId) === 'hyperliquid' ? 'ALO' : 'Post-Only'

const getLimitInExchangeDefaultTimeInForce = (exchangeId, marketType) => {
  const allowedValues = getLimitInExchangeTimeInForceOptions(exchangeId, marketType).map(
    (option) => option.value,
  )
  if (allowedValues.includes('GTC')) return 'GTC'
  if (allowedValues.includes('IOC')) return 'IOC'
  return allowedValues[0] || 'GTC'
}

export const normalizeLimitTimeInForce = (rawValue) => {
  const tif = String(rawValue || '')
    .trim()
    .toUpperCase()
  if (['PO', 'POST_ONLY', 'POSTONLY', 'GTX', 'ALO', 'POST-ONLY'].includes(tif)) return 'PO'
  if (tif === 'IOC') return 'IOC'
  if (tif === 'FOK') return 'FOK'
  return 'GTC'
}

export const getLimitInExchangeTimeInForceOptions = (exchangeId, marketType) => {
  const exchange = normalizeExchangeId(exchangeId)
  const market = normalizeMarketType(marketType)
  const source =
    market === 'SPOT'
      ? SPOT_TIF_BY_EXCHANGE[exchange] || SPOT_TIF_BY_EXCHANGE.default
      : FUTURES_TIF_BY_EXCHANGE[exchange] || FUTURES_TIF_BY_EXCHANGE.default
  return source.map((key) =>
    key === 'PO'
      ? { ...BASE_TIF_OPTIONS.PO, label: getLimitInExchangePostOnlyLabel(exchangeId) }
      : BASE_TIF_OPTIONS[key],
  )
}

export const sanitizeLimitInExchangeTimeInForce = (rawValue, exchangeId, marketType) => {
  const normalized = normalizeLimitTimeInForce(rawValue)
  const allowedValues = getLimitInExchangeTimeInForceOptions(exchangeId, marketType).map(
    (option) => option.value,
  )
  return allowedValues.includes(normalized)
    ? normalized
    : getLimitInExchangeDefaultTimeInForce(exchangeId, marketType)
}
