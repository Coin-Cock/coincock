import { tGlobal } from '@/i18n'

export const closeAllText = (key, params) => tGlobal(`strategy.strategy_closeall.${key}`, params)
export const CLOSE_ALL_BASES = ['unconditional', 'quote', 'value', 'profit', 'loss', 'exclude']
export const closeAllQuotes = (exchange, market) => {
  if (exchange === 'hyperliquid') return ['USDC']
  if (market === 'FUTURES' && ['okx', 'gateio'].includes(exchange)) return ['USDT']
  return ['USDT', 'USDC']
}
export const closeAllExcludedPairs = (config, exchange, market) => {
  const units =
    market === 'SPOT'
      ? [exchange === 'hyperliquid' ? 'USDC' : 'USDT']
      : config.bases.includes('quote')
        ? [config.quote]
        : closeAllQuotes(exchange, market)
  const separator = market === 'SPOT' ? '/' : '-'
  return config.excluded.flatMap((base) => units.map((unit) => `${base}${separator}${unit}`))
}
export const closeAllDefaultConfig = () => ({
  bases: ['unconditional'],
  quote: 'USDT',
  direction: 'LONG',
  execution: '',
  confirm: true,
  value: { condition: '>=', threshold: '', unit: 'USDT' },
  profit: { condition: '>=', threshold: '', unit: 'USDT', priceType: 'MARK' },
  loss: { condition: '>=', threshold: '', unit: 'USDT', priceType: 'MARK' },
  excluded: [],
})
export const closeAllDirectionText = (direction) =>
  closeAllText({ LONG: 'close_long', SHORT: 'close_short', SELL: 'sell' }[direction])
export const applyCloseAllQuoteUnit = (config, unit) => {
  config.quote = unit
  for (const key of ['value', 'profit', 'loss']) config[key].unit = unit
}
export const readCloseAllConfig = (value) => (typeof value === 'string' ? JSON.parse(value) : value)
export const closeAllRuleText = (rule) =>
  `${closeAllText(rule.condition === '>=' ? 'gte' : 'lte')} ${rule.threshold} ${rule.unit}`
export const buildCloseAllConfirmation = (payload) => {
  const config = readCloseAllConfig(payload.closeAllConfig)
  return closeAllText('submit_confirmation', {
    market: closeAllText(payload.marketType === 'SPOT' ? 'spot' : 'futures'),
    direction: closeAllDirectionText(config.direction),
    bases: config.bases.map((key) => closeAllText(key)).join(', '),
  })
}
