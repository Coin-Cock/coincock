const QUOTE_LOCKED_USDT_EXCHANGES = new Set(['okx', 'bitget', 'gateio'])
const HYPERLIQUID_MAINNET_QUOTE_SEQUENCE = ['USDC', 'USDH', 'USDT', 'USDE']
const HYPERLIQUID_TESTNET_QUOTE_SEQUENCE = ['USDC', 'USDH', 'TGUSD', 'USDEEE']

const normalizeExchangeId = (exchangeId) => String(exchangeId || '').trim().toLowerCase()
const normalizeQuoteCurrency = (quoteCurrency) => String(quoteCurrency || '').trim().toUpperCase()
const normalizeMarketType = (marketType) => {
  const text = String(marketType || '').trim().toUpperCase()
  if (text === 'SPOT' || text === 'CASH') return 'SPOT'
  if (['FUTURES', 'FUTURE', 'SWAP', 'PERP', 'PERPETUAL', 'CONTRACT'].includes(text)) {
    return 'FUTURES'
  }
  return ''
}
const isTruthyDemoFlag = (selectedAccountIsDemo) => {
  if (typeof selectedAccountIsDemo === 'string') {
    const text = selectedAccountIsDemo.trim().toLowerCase()
    return ['1', 'true', 'yes', 'on', 'demo', 'testnet'].includes(text)
  }
  return Boolean(selectedAccountIsDemo)
}
const getHyperliquidQuoteSequence = (selectedAccountIsDemo = false) =>
  isTruthyDemoFlag(selectedAccountIsDemo)
    ? HYPERLIQUID_TESTNET_QUOTE_SEQUENCE
    : HYPERLIQUID_MAINNET_QUOTE_SEQUENCE

export const isQuoteLockedToUsdtExchange = (exchangeId, marketType = 'FUTURES') =>
  QUOTE_LOCKED_USDT_EXCHANGES.has(normalizeExchangeId(exchangeId)) ||
  (normalizeExchangeId(exchangeId) === 'bybit' && normalizeMarketType(marketType) !== 'FUTURES')

export const isFuturesMarketType = (marketType) => normalizeMarketType(marketType) === 'FUTURES'

export const getDefaultQuoteCurrencyForExchange = (exchangeId, selectedAccountIsDemo = false) =>
  normalizeExchangeId(exchangeId) === 'hyperliquid'
    ? getHyperliquidQuoteSequence(selectedAccountIsDemo)[0]
    : 'USDT'

export const getNextQuoteCurrencyForExchange = (
  exchangeId,
  currentQuoteCurrency,
  selectedAccountIsDemo = false,
  marketType = 'FUTURES',
) => {
  const exchange = normalizeExchangeId(exchangeId)
  const current = normalizeQuoteCurrency(currentQuoteCurrency)

  if (isQuoteLockedToUsdtExchange(exchange, marketType)) {
    return 'USDT'
  }

  if (exchange === 'hyperliquid') {
    const quoteSequence = getHyperliquidQuoteSequence(selectedAccountIsDemo)
    const currentIndex = quoteSequence.indexOf(current)
    if (currentIndex < 0) return quoteSequence[0]
    return quoteSequence[(currentIndex + 1) % quoteSequence.length]
  }

  return current === 'USDT' ? 'USDC' : 'USDT'
}

export const normalizeQuoteCurrencyForExchange = (
  exchangeId,
  currentQuoteCurrency,
  selectedAccountIsDemo = false,
  marketType = 'FUTURES',
) => {
  const exchange = normalizeExchangeId(exchangeId)
  const current = normalizeQuoteCurrency(currentQuoteCurrency)

  if (isQuoteLockedToUsdtExchange(exchange, marketType)) {
    return 'USDT'
  }

  if (exchange === 'hyperliquid') {
    const quoteSequence = getHyperliquidQuoteSequence(selectedAccountIsDemo)
    return quoteSequence.includes(current) ? current : quoteSequence[0]
  }

  return current || 'USDT'
}
