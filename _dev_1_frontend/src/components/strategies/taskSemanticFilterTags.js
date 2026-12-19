import {
  TRADING_CARD_SEMANTIC_FILTER_TAG as TAG,
  getTradingCardMarketTypeFilterTag,
  normalizeTradingCardSemanticMarketType,
} from '../shared/tradingCardSemanticFilterTags.js'

const TERMINAL_TASK_STATUSES = new Set(['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'])
const ALERT_STRATEGIES = new Set(['alert', 'pm_alert', 'sm_alert'])

const normalizeUpperText = (value) =>
  String(value || '')
    .trim()
    .toUpperCase()
const normalizeLowerText = (value) =>
  String(value || '')
    .trim()
    .toLowerCase()
const isEnabled = (value) => value === true || normalizeLowerText(value) === 'true'
const readPositiveNumber = (value) => {
  const numeric = Number(value)
  return Number.isFinite(numeric) && numeric > 0 ? numeric : 0
}

const getTaskParams = (task) => (task?.params && typeof task.params === 'object' ? task.params : {})

const getTaskMarketType = (task, fallback = '') => {
  const params = getTaskParams(task)
  return normalizeTradingCardSemanticMarketType(
    params.marketType || params.market_type || task?.marketType || task?.market_type || fallback,
  )
}

const addMarketTag = (tags, marketType) => {
  const marketTag = getTradingCardMarketTypeFilterTag(marketType)
  if (marketTag) tags.add(marketTag)
}

const DIRECTION_TAGS = Object.freeze({
  BUY: TAG.BUY,
  SELL: TAG.SELL,
  OPEN_LONG: TAG.OPEN_LONG,
  OPEN_SHORT: TAG.OPEN_SHORT,
  CLOSE_LONG: TAG.CLOSE_LONG,
  CLOSE_SHORT: TAG.CLOSE_SHORT,
})

const addDirectionTag = (tags, direction, { includeNature = true } = {}) => {
  const normalizedDirection = normalizeUpperText(direction)
  const directionTag = DIRECTION_TAGS[normalizedDirection]
  if (!directionTag) return false

  tags.add(directionTag)
  if (!includeNature) return true

  if (['BUY', 'OPEN_LONG', 'OPEN_SHORT'].includes(normalizedDirection)) {
    tags.add(TAG.ENTRY)
  } else {
    tags.add(TAG.EXIT)
  }
  return true
}

const resolveFuturesDirection = ({ action, side, closeSide }) => {
  const normalizedAction = normalizeUpperText(action)
  const normalizedSide = normalizeUpperText(side)
  const normalizedCloseSide = normalizeUpperText(closeSide)

  if (normalizedAction === 'OPEN') {
    if (normalizedSide === 'BUY') return 'OPEN_LONG'
    if (normalizedSide === 'SELL') return 'OPEN_SHORT'
  }
  if (normalizedAction === 'CLOSE') {
    if (normalizedCloseSide === 'LONG') return 'CLOSE_LONG'
    if (normalizedCloseSide === 'SHORT') return 'CLOSE_SHORT'
    if (normalizedSide === 'SELL') return 'CLOSE_LONG'
    if (normalizedSide === 'BUY') return 'CLOSE_SHORT'
  }
  return ''
}

const addSimpleOrderTags = (tags, task, { fixedNature = '' } = {}) => {
  const params = getTaskParams(task)
  const marketType = getTaskMarketType(task)
  const explicitDirection =
    params.actual_filled_direction ||
    params.filled_direction ||
    params.direction ||
    task?.realtime_stats?.actual_filled_direction ||
    task?.realtime_stats?.filled_direction

  let hasDirection = false
  if (marketType === 'FUTURES') {
    hasDirection = addDirectionTag(
      tags,
      explicitDirection ||
        resolveFuturesDirection({
          action: params.action || params.futuresAction,
          side: params.side || params.futuresSide,
          closeSide: params.closeSide || params.close_side,
        }),
      { includeNature: !fixedNature },
    )
  } else if (marketType === 'SPOT' || marketType === 'PM') {
    hasDirection = addDirectionTag(
      tags,
      params.side || params.spotSide || params.futuresSide || explicitDirection,
      { includeNature: !fixedNature },
    )
  }

  if (fixedNature === 'ENTRY') tags.add(TAG.ENTRY)
  if (fixedNature === 'EXIT') tags.add(TAG.EXIT)
  if (!hasDirection && !fixedNature) {
    const action = normalizeUpperText(params.action || params.futuresAction)
    if (action === 'OPEN') tags.add(TAG.ENTRY)
    if (action === 'CLOSE') tags.add(TAG.EXIT)
  }
  addMarketTag(tags, marketType)
}

const addBreakEvenTags = (tags, task) => {
  const params = getTaskParams(task)
  const marketType = getTaskMarketType(task)
  tags.add(TAG.EXIT)

  if (marketType === 'FUTURES') {
    const closeSide = normalizeUpperText(params.closeSide || params.close_side)
    if (closeSide === 'LONG') addDirectionTag(tags, 'CLOSE_LONG', { includeNature: false })
    if (closeSide === 'SHORT') addDirectionTag(tags, 'CLOSE_SHORT', { includeNature: false })
  } else if (marketType === 'SPOT' || marketType === 'PM') {
    addDirectionTag(tags, 'SELL', { includeNature: false })
  }
  addMarketTag(tags, marketType)
}

const addStrangleTags = (tags, task) => {
  const stats = task?.realtime_stats || {}
  const isTerminal = TERMINAL_TASK_STATUSES.has(normalizeUpperText(task?.status))
  tags.add(TAG.ENTRY)

  if (!isTerminal) {
    addDirectionTag(tags, 'OPEN_LONG', { includeNature: false })
    addDirectionTag(tags, 'OPEN_SHORT', { includeNature: false })
  } else {
    if (readPositiveNumber(stats.long_filled_qty) > 0) {
      addDirectionTag(tags, 'OPEN_LONG', { includeNature: false })
    }
    if (readPositiveNumber(stats.short_filled_qty) > 0) {
      addDirectionTag(tags, 'OPEN_SHORT', { includeNature: false })
    }
  }
  addMarketTag(tags, 'FUTURES')
}

const addWickStep = (tags, marketType, scenario, path, phase) => {
  if (marketType === 'SPOT' || marketType === 'PM') {
    if (path === 'S1') addDirectionTag(tags, phase === 1 ? 'SELL' : 'BUY')
    if (path === 'S2') addDirectionTag(tags, phase === 1 ? 'BUY' : 'SELL')
    return
  }

  if (path === 'S1') {
    if (scenario === 'DIP') addDirectionTag(tags, phase === 1 ? 'CLOSE_SHORT' : 'OPEN_SHORT')
    else addDirectionTag(tags, phase === 1 ? 'CLOSE_LONG' : 'OPEN_LONG')
    return
  }

  if (scenario === 'DIP') addDirectionTag(tags, phase === 1 ? 'OPEN_LONG' : 'CLOSE_LONG')
  else addDirectionTag(tags, phase === 1 ? 'OPEN_SHORT' : 'CLOSE_SHORT')
}

const addWickTags = (tags, task) => {
  const params = getTaskParams(task)
  const marketType = getTaskMarketType(task)
  const scenario = normalizeUpperText(params.scenario) === 'PUMP' ? 'PUMP' : 'DIP'

  if (isEnabled(params.s1_enable)) {
    addWickStep(tags, marketType, scenario, 'S1', 1)
    if (isEnabled(params.s1_rb_enable)) addWickStep(tags, marketType, scenario, 'S1', 2)
  }
  if (isEnabled(params.s2_enable)) {
    addWickStep(tags, marketType, scenario, 'S2', 1)
    if (isEnabled(params.s2_rb_enable)) addWickStep(tags, marketType, scenario, 'S2', 2)
  }
  addMarketTag(tags, marketType)
}

const addFlipTags = (tags, task) => {
  const params = getTaskParams(task)
  const stats = task?.realtime_stats || {}
  const initAction = normalizeUpperText(
    stats.cfg_init_action || params.flipAction || params.flip_action || 'OPEN',
  )
  const isForwardLong = normalizeUpperText(stats.cfg_init_side || params.side || 'BUY') === 'BUY'
  const forwardOpen = isForwardLong ? 'OPEN_LONG' : 'OPEN_SHORT'
  const forwardClose = isForwardLong ? 'CLOSE_LONG' : 'CLOSE_SHORT'
  const reverseOpen = isForwardLong ? 'OPEN_SHORT' : 'OPEN_LONG'
  const reverseClose = isForwardLong ? 'CLOSE_SHORT' : 'CLOSE_LONG'

  tags.add(TAG.ENTRY)
  tags.add(TAG.EXIT)
  if (initAction === 'OPEN') addDirectionTag(tags, forwardOpen, { includeNature: false })
  addDirectionTag(tags, forwardClose, { includeNature: false })
  addDirectionTag(tags, reverseOpen, { includeNature: false })

  const hasReverseExit =
    readPositiveNumber(stats.cfg_reverse_take_profit_price || params.reverseTakeProfitPrice) > 0 ||
    normalizeUpperText(stats.cfg_reverse_be_method || params.reverseBeMethod || 'NONE') !==
      'NONE' ||
    normalizeUpperText(stats.cfg_reverse_stop_method || params.reverseStopMethod || 'NONE') !==
      'NONE'
  if (hasReverseExit) addDirectionTag(tags, reverseClose, { includeNature: false })
  addMarketTag(tags, 'FUTURES')
}

export const getTaskSemanticFilterTags = (task) => {
  if (!task || typeof task !== 'object') return []

  const strategyName = normalizeLowerText(task.strategy_name || task?.params?.strategy_name)
  const tags = new Set()

  if (ALERT_STRATEGIES.has(strategyName)) {
    addMarketTag(tags, getTaskMarketType(task))
    return [...tags]
  }
  if (['controlprocess', 'ctrl'].includes(strategyName)) return []
  if (strategyName === 'strangle') addStrangleTags(tags, task)
  else if (['wick', 'pm_wick'].includes(strategyName)) addWickTags(tags, task)
  else if (strategyName === 'flip') addFlipTags(tags, task)
  else if (['break_even', 'pm_break_even'].includes(strategyName)) addBreakEvenTags(tags, task)
  else if (strategyName === 'manual_entry') addSimpleOrderTags(tags, task, { fixedNature: 'ENTRY' })
  else if (strategyName === 'manual_exit') addSimpleOrderTags(tags, task, { fixedNature: 'EXIT' })
  else addSimpleOrderTags(tags, task)

  return [...tags]
}
