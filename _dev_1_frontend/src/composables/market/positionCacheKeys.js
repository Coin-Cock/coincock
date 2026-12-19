const HYPERLIQUID_MAINNET_DEX = 'mainnet'
const SUPPORTED_MARKET_TYPES = new Set(['FUTURES', 'SPOT'])

const normalizeExchangeId = (exchangeId) => String(exchangeId || '').trim().toLowerCase()
const normalizeMarketType = (marketType) => {
  const text = String(marketType || '').trim().toUpperCase()
  return SUPPORTED_MARKET_TYPES.has(text) ? text : ''
}

const normalizeBaseSymbol = (symbol) => {
  let text = String(symbol || '').trim().toUpperCase()
  if (!text) return ''
  if (text.includes(':')) {
    const parts = text.split(':')
    text = parts[parts.length - 1] || ''
  }
  if (text.includes('/')) text = text.split('/')[0] || ''
  if (text.includes('_')) text = text.split('_')[0] || ''
  return text.trim().toUpperCase()
}

const normalizeQuoteCurrency = (quoteCurrency) => String(quoteCurrency || '').trim().toUpperCase()

const normalizeDexType = (dexType) => String(dexType || '').trim().toLowerCase()

export const buildPositionCacheKey = (
  exchangeId,
  marketType,
  symbol,
  quoteCurrency,
  hyperliquidDexType = '',
) => {
  const exchange = normalizeExchangeId(exchangeId)
  const market = normalizeMarketType(marketType)
  const base = normalizeBaseSymbol(symbol)
  const quote = normalizeQuoteCurrency(quoteCurrency)
  if (!market || !base) return ''

  const core = market === 'SPOT' ? base : `${base}_${quote}`
  if (market !== 'SPOT' && !quote) return ''
  if (exchange === 'hyperliquid') {
    const dexType = normalizeDexType(hyperliquidDexType)
    if (dexType && dexType !== HYPERLIQUID_MAINNET_DEX) {
      return `${market}|${dexType}:${core}`
    }
  }
  return `${market}|${core}`
}

export const parsePositionCacheKey = (rawKey) => {
  const text = String(rawKey || '').trim()
  if (!text) return null

  const separatorIndex = text.indexOf('|')
  if (separatorIndex <= 0 || separatorIndex >= text.length - 1) return null

  const marketType = normalizeMarketType(text.slice(0, separatorIndex))
  let pairText = text.slice(separatorIndex + 1)
  if (!marketType || !pairText) return null

  let hyperliquidDexType = ''
  const dexSeparatorIndex = pairText.indexOf(':')
  if (dexSeparatorIndex > 0) {
    hyperliquidDexType = normalizeDexType(pairText.slice(0, dexSeparatorIndex))
    pairText = pairText.slice(dexSeparatorIndex + 1)
  }

  if (marketType === 'SPOT') {
    const symbol = normalizeBaseSymbol(pairText)
    if (!symbol) return null
    return {
      marketType,
      symbol,
      quoteCurrency: '',
      hyperliquidDexType,
    }
  }

  const pairParts = pairText.split('_', 2)
  const symbol = normalizeBaseSymbol(pairParts[0] || '')
  const quoteCurrency = normalizeQuoteCurrency(pairParts[1] || '')
  if (!symbol || !quoteCurrency) return null

  return {
    marketType,
    symbol,
    quoteCurrency,
    hyperliquidDexType,
  }
}

export const getPositionCacheEntry = (
  cache,
  exchangeId,
  marketType,
  symbol,
  quoteCurrency,
  hyperliquidDexType = '',
) => {
  const source = cache && typeof cache === 'object' ? cache : {}
  const key = buildPositionCacheKey(exchangeId, marketType, symbol, quoteCurrency, hyperliquidDexType)
  const entry = key ? source[key] : null
  return entry && typeof entry === 'object' ? entry : null
}

export const hasPositionCacheEntry = (
  cache,
  exchangeId,
  marketType,
  symbol,
  quoteCurrency,
  hyperliquidDexType = '',
) => Boolean(getPositionCacheEntry(cache, exchangeId, marketType, symbol, quoteCurrency, hyperliquidDexType))

export const writePositionCacheEntry = (
  cache,
  exchangeId,
  marketType,
  symbol,
  quoteCurrency,
  hyperliquidDexType = '',
  payload = {},
) => {
  const key = buildPositionCacheKey(exchangeId, marketType, symbol, quoteCurrency, hyperliquidDexType)
  if (!key || !cache || typeof cache !== 'object') return ''
  cache[key] = payload
  return key
}

export const removePositionCacheEntry = (
  cache,
  exchangeId,
  marketType,
  symbol,
  quoteCurrency,
  hyperliquidDexType = '',
) => {
  const key = buildPositionCacheKey(exchangeId, marketType, symbol, quoteCurrency, hyperliquidDexType)
  if (!key || !cache || typeof cache !== 'object') return ''
  delete cache[key]
  return key
}
