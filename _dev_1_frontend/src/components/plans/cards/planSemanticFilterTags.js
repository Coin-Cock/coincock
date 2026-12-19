import {
  TRADING_CARD_SEMANTIC_FILTER_TAG as TAG,
  getTradingCardMarketTypeFilterTag,
  normalizeTradingCardSemanticMarketType,
} from '../../shared/tradingCardSemanticFilterTags.js'

const normalizeUpperText = (value) =>
  String(value || '')
    .trim()
    .toUpperCase()

const addMarketTag = (tags, marketType) => {
  const marketTag = getTradingCardMarketTypeFilterTag(marketType)
  if (marketTag) tags.add(marketTag)
}

const addCfSwingTags = (tags, params) => {
  const isLong = normalizeUpperText(params.direction) === 'OPEN_LONG'
  tags.add(TAG.ENTRY)
  tags.add(TAG.EXIT)
  tags.add(isLong ? TAG.OPEN_LONG : TAG.OPEN_SHORT)
  tags.add(isLong ? TAG.CLOSE_LONG : TAG.CLOSE_SHORT)
  tags.add(TAG.FUTURES)
}

const addCpmTags = (tags, params) => {
  const isOpen = normalizeUpperText(params.cpmMode) === 'OPEN'
  const isLong = normalizeUpperText(params.direction) === 'OPEN_LONG'
  tags.add(isOpen ? TAG.ENTRY : TAG.EXIT)
  if (isOpen) tags.add(isLong ? TAG.OPEN_LONG : TAG.OPEN_SHORT)
  else tags.add(isLong ? TAG.CLOSE_LONG : TAG.CLOSE_SHORT)
  tags.add(TAG.FUTURES)
}

const addScaledTags = (tags, params) => {
  const marketType = normalizeTradingCardSemanticMarketType(params.marketType || params.market_type)
  const segmentMode = normalizeUpperText(params.segmentParamMode)

  if (marketType === 'FUTURES') {
    if (segmentMode === 'WICK_OFFSET') {
      tags.add(TAG.ENTRY)
      tags.add(TAG.EXIT)
      tags.add(TAG.OPEN_LONG)
      tags.add(TAG.OPEN_SHORT)
      tags.add(TAG.CLOSE_LONG)
      tags.add(TAG.CLOSE_SHORT)
    } else if (normalizeUpperText(params.futuresAction || params.action) === 'CLOSE') {
      tags.add(TAG.EXIT)
      tags.add(TAG.CLOSE_LONG)
      tags.add(TAG.CLOSE_SHORT)
    } else {
      tags.add(TAG.ENTRY)
      tags.add(TAG.OPEN_LONG)
      tags.add(TAG.OPEN_SHORT)
    }
  } else if (marketType === 'SPOT' || marketType === 'PM') {
    tags.add(TAG.ENTRY)
    tags.add(TAG.EXIT)
    tags.add(TAG.BUY)
    tags.add(TAG.SELL)
  }
  addMarketTag(tags, marketType)
}

const addGrid01Tags = (tags, params) => {
  const gridType = normalizeUpperText(params.gridType)
  tags.add(TAG.ENTRY)
  tags.add(TAG.EXIT)

  if (gridType !== 'SHORT') {
    tags.add(TAG.OPEN_LONG)
    tags.add(TAG.CLOSE_LONG)
  }
  if (gridType !== 'LONG') {
    tags.add(TAG.OPEN_SHORT)
    tags.add(TAG.CLOSE_SHORT)
  }
  tags.add(TAG.FUTURES)
}

const addGrid02Tags = (tags) => {
  tags.add(TAG.ENTRY)
  tags.add(TAG.EXIT)
  tags.add(TAG.BUY)
  tags.add(TAG.SELL)
  tags.add(TAG.PREDICTION_MARKET)
}

export const getPlanSemanticFilterTags = (plan) => {
  if (!plan || typeof plan !== 'object') return []

  const params = plan.params && typeof plan.params === 'object' ? plan.params : {}
  const tags = new Set()

  if (['plan_both_CFswing01', 'plan_both_CFswing02'].includes(plan.type)) {
    addCfSwingTags(tags, params)
  } else if (plan.type === 'plan_both_CPM') {
    addCpmTags(tags, params)
  } else if (plan.type === 'plan_both_Scaled') {
    addScaledTags(tags, params)
  } else if (plan.type === 'plan_both_grid01') {
    addGrid01Tags(tags, params)
  } else if (plan.type === 'plan_both_grid02') {
    addGrid02Tags(tags)
  }

  return [...tags]
}
