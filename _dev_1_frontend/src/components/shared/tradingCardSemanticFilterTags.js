export const TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE = Object.freeze({
  ACTION_NATURE: 'ACTION_NATURE',
  ACTION_DIRECTION: 'ACTION_DIRECTION',
  MARKET_TYPE: 'MARKET_TYPE',
})

export const TRADING_CARD_SEMANTIC_FILTER_TAG = Object.freeze({
  ENTRY: 'ACTION_NATURE:ENTRY',
  EXIT: 'ACTION_NATURE:EXIT',
  BUY: 'ACTION_DIRECTION:BUY',
  SELL: 'ACTION_DIRECTION:SELL',
  OPEN_LONG: 'ACTION_DIRECTION:OPEN_LONG',
  OPEN_SHORT: 'ACTION_DIRECTION:OPEN_SHORT',
  CLOSE_LONG: 'ACTION_DIRECTION:CLOSE_LONG',
  CLOSE_SHORT: 'ACTION_DIRECTION:CLOSE_SHORT',
  FUTURES: 'MARKET_TYPE:FUTURES',
  SPOT: 'MARKET_TYPE:SPOT',
  PREDICTION_MARKET: 'MARKET_TYPE:PREDICTION_MARKET',
})

const TRADING_CARD_SEMANTIC_FILTER_TAG_META = Object.freeze({
  [TRADING_CARD_SEMANTIC_FILTER_TAG.ENTRY]: {
    type: TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE.ACTION_NATURE,
    labelKey: 'ui.app.text.trading_card_filter_tag_action_nature_entry',
  },
  [TRADING_CARD_SEMANTIC_FILTER_TAG.EXIT]: {
    type: TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE.ACTION_NATURE,
    labelKey: 'ui.app.text.trading_card_filter_tag_action_nature_exit',
  },
  [TRADING_CARD_SEMANTIC_FILTER_TAG.BUY]: {
    type: TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE.ACTION_DIRECTION,
    labelKey: 'ui.app.text.trading_card_filter_tag_action_direction_buy',
  },
  [TRADING_CARD_SEMANTIC_FILTER_TAG.SELL]: {
    type: TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE.ACTION_DIRECTION,
    labelKey: 'ui.app.text.trading_card_filter_tag_action_direction_sell',
  },
  [TRADING_CARD_SEMANTIC_FILTER_TAG.OPEN_LONG]: {
    type: TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE.ACTION_DIRECTION,
    labelKey: 'ui.app.text.trading_card_filter_tag_action_direction_open_long',
  },
  [TRADING_CARD_SEMANTIC_FILTER_TAG.OPEN_SHORT]: {
    type: TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE.ACTION_DIRECTION,
    labelKey: 'ui.app.text.trading_card_filter_tag_action_direction_open_short',
  },
  [TRADING_CARD_SEMANTIC_FILTER_TAG.CLOSE_LONG]: {
    type: TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE.ACTION_DIRECTION,
    labelKey: 'ui.app.text.trading_card_filter_tag_action_direction_close_long',
  },
  [TRADING_CARD_SEMANTIC_FILTER_TAG.CLOSE_SHORT]: {
    type: TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE.ACTION_DIRECTION,
    labelKey: 'ui.app.text.trading_card_filter_tag_action_direction_close_short',
  },
  [TRADING_CARD_SEMANTIC_FILTER_TAG.FUTURES]: {
    type: TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE.MARKET_TYPE,
    labelKey: 'ui.app.text.trading_card_filter_tag_market_type_futures',
  },
  [TRADING_CARD_SEMANTIC_FILTER_TAG.SPOT]: {
    type: TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE.MARKET_TYPE,
    labelKey: 'ui.app.text.trading_card_filter_tag_market_type_spot',
  },
  [TRADING_CARD_SEMANTIC_FILTER_TAG.PREDICTION_MARKET]: {
    type: TRADING_CARD_SEMANTIC_FILTER_TAG_TYPE.MARKET_TYPE,
    labelKey: 'ui.app.text.trading_card_filter_tag_market_type_prediction_market',
  },
})

export const getTradingCardSemanticFilterTagMeta = (key) =>
  TRADING_CARD_SEMANTIC_FILTER_TAG_META[String(key || '').trim()] || null

export const normalizeTradingCardSemanticMarketType = (value) => {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
  if (['FUTURES', 'FUTURE', 'SWAP', 'PERP', 'PERPETUAL', 'CONTRACT'].includes(normalized)) {
    return 'FUTURES'
  }
  if (['SPOT', 'CASH'].includes(normalized)) return 'SPOT'
  if (['PM', 'PREDICTION_MARKET'].includes(normalized)) return 'PM'
  return ''
}

export const getTradingCardMarketTypeFilterTag = (marketType) => {
  const normalized = normalizeTradingCardSemanticMarketType(marketType)
  if (normalized === 'FUTURES') return TRADING_CARD_SEMANTIC_FILTER_TAG.FUTURES
  if (normalized === 'SPOT') return TRADING_CARD_SEMANTIC_FILTER_TAG.SPOT
  if (normalized === 'PM') return TRADING_CARD_SEMANTIC_FILTER_TAG.PREDICTION_MARKET
  return ''
}
