const TRADING_CARD_COMPACT_TYPE_LABEL_MAP = Object.freeze({
  HANDOFF: 'HOF',
  CHASE: 'CHS',
  CLOSEALL: 'CLA',
  LIMIT: 'LMT',
  MARKET: 'MKT',
  TWAP2: 'TWBP',
  SIGNAL: 'SIGN',
  TRAIL: 'TRL',
  STRANGLE: 'STGL',
  ALERT: 'ALT',
  SCALED: 'SCL',
  GRID01: 'GD1',
  GRID02: 'GD2',
})

export const getCompactTradingCardTypeLabel = (value) => {
  const text = String(value || '').trim()
  if (!text) return ''
  return TRADING_CARD_COMPACT_TYPE_LABEL_MAP[text.toUpperCase()] || text
}
