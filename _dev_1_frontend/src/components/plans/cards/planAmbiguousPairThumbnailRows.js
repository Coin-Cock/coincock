import { tGlobal } from '@/i18n'
import {
  getPmTaskMarketDisplay,
} from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_PM.helpers'

const PM_MARKET_TYPES = new Set(['PM', 'PREDICTION_MARKET'])
const CRYPTO_MARKET_TYPES = new Set(['FUTURES', 'PERP', 'SPOT'])
const NO_TONE_STRATEGIES = new Set(['alert', 'controlprocess'])

const normalizeText = (value) => String(value ?? '').trim()
const normalizeUpperText = (value) => normalizeText(value).toUpperCase()
const normalizeTaskId = (value) => String(value || '').trim()
const getTaskParams = (task) => (task?.params && typeof task.params === 'object' ? task.params : {})

const getTaskStrategyName = (task) =>
  normalizeText(task?.strategy_name || getTaskParams(task).strategy_name).toLowerCase()

const resolvePmAssetIdentity = (task) => {
  const params = getTaskParams(task)
  const provider = normalizeText(
    params.provider_id ||
      params.providerId ||
      task?.provider_id ||
      task?.providerId ||
      params.exchange ||
      task?.exchange,
  ).toLowerCase()
  const identity = normalizeText(
    params.rawAssetId ||
      params.raw_asset_id ||
      task?.rawAssetId ||
      task?.raw_asset_id ||
      params.selectedTokenId ||
      params.selected_token_id ||
      task?.selectedTokenId ||
      task?.selected_token_id ||
      params.tokenId ||
      params.token_id ||
      task?.tokenId ||
      task?.token_id,
  )
  if (!identity) return ''
  return `${provider || 'pm'}:${identity}`
}

const getTaskMarketType = (task) => {
  const params = getTaskParams(task)
  const explicitMarketType = normalizeUpperText(
    params.marketType || params.market_type || task?.marketType || task?.market_type,
  )
  if (PM_MARKET_TYPES.has(explicitMarketType)) return 'PM'
  if (resolvePmAssetIdentity(task)) return 'PM'
  if (explicitMarketType === 'SPOT') return 'SPOT'
  return explicitMarketType || 'FUTURES'
}

const isCryptoMarketType = (marketType) => CRYPTO_MARKET_TYPES.has(normalizeUpperText(marketType))
const isPredictionMarketType = (marketType) => PM_MARKET_TYPES.has(normalizeUpperText(marketType))

const resolveTaskBaseSymbol = (task) => {
  const params = getTaskParams(task)
  const explicitBase = normalizeUpperText(
    params.base ||
      params.baseAsset ||
      params.base_asset ||
      params.coin ||
      task?.base ||
      task?.baseAsset ||
      task?.base_asset,
  )
  if (explicitBase) return explicitBase

  const rawSymbol = normalizeText(params.symbol || task?.symbol)
  if (!rawSymbol) return ''
  const splitParts = rawSymbol.split(/[/-]/).filter(Boolean)
  if (splitParts.length >= 2) return normalizeUpperText(splitParts[0])

  const quote = normalizeUpperText(
    params.quoteCurrency ||
      params.quote_currency ||
      params.quote ||
      params.quoteAsset ||
      params.quote_asset ||
      task?.quoteCurrency ||
      task?.quote_currency,
  )
  const symbolUpper = rawSymbol.toUpperCase()
  if (quote && symbolUpper.endsWith(quote) && rawSymbol.length > quote.length) {
    return normalizeUpperText(rawSymbol.slice(0, rawSymbol.length - quote.length))
  }
  return normalizeUpperText(rawSymbol)
}

const directionToTone = (direction) => {
  const normalized = normalizeUpperText(direction)
  if (['BUY', 'OPEN_LONG', 'CLOSE_SHORT', 'LONG'].includes(normalized)) return 'long'
  if (['SELL', 'OPEN_SHORT', 'CLOSE_LONG', 'SHORT'].includes(normalized)) return 'short'
  return ''
}

const resolveTaskTone = (task) => {
  const params = getTaskParams(task)
  const stats = task?.realtime_stats || {}
  const strategyName = getTaskStrategyName(task)

  if (strategyName === 'break_even') {
    const closeSide = normalizeUpperText(params.closeSide || params.close_side)
    if (closeSide === 'LONG') return 'short'
    if (closeSide === 'SHORT') return 'long'
  }

  if (strategyName === 'wick') {
    const scenario = normalizeUpperText(params.scenario)
    if (scenario === 'DIP' || scenario === 'DOWN') return 'long'
    if (scenario === 'PUMP' || scenario === 'UP') return 'short'
  }

  const directTone = directionToTone(
    stats.actual_filled_direction ||
      stats.filled_direction ||
      params.actual_filled_direction ||
      params.filled_direction ||
      params.direction,
  )
  if (directTone) return directTone

  const side = normalizeUpperText(params.side || params.futuresSide || task?.side)
  const action = normalizeUpperText(params.action || params.futuresAction || task?.action)
  if (action === 'CLOSE') {
    if (side === 'SELL') return 'short'
    if (side === 'BUY') return 'long'
  }
  if (side === 'BUY') return 'long'
  if (side === 'SELL') return 'short'

  const closeSide = normalizeUpperText(params.closeSide || params.close_side)
  if (closeSide === 'LONG') return 'short'
  if (closeSide === 'SHORT') return 'long'
  return ''
}

const collectPlanThumbnailTasks = (plan, globalTasks = {}) => {
  const planId = normalizeText(plan?.plan_id)
  const taskMap = new Map()

  ;(Array.isArray(plan?.slots) ? plan.slots : []).forEach((slot, slotIndex) => {
    ;(Array.isArray(slot?.tasks) ? slot.tasks : []).forEach((task, taskIndex) => {
      if (!task || task.isPlaceholder) return
      const taskId = normalizeTaskId(task.task_id || task.id)
      taskMap.set(taskId || `local:${slotIndex}:${taskIndex}`, task)
    })
  })

  Object.values(globalTasks || {}).forEach((task) => {
    if (!task || task.isPlaceholder) return
    if (normalizeText(task.parent_id) !== planId) return
    const taskId = normalizeTaskId(task.task_id || task.id)
    taskMap.set(taskId || `remote:${taskMap.size}`, task)
  })

  return [...taskMap.values()]
}

const buildCryptoBaseSegments = (tasks) => {
  const seen = new Set()
  const segments = []
  const summaryTasks = tasks.filter((task) => !NO_TONE_STRATEGIES.has(getTaskStrategyName(task)))
  if (summaryTasks.length === 0) return null

  for (const task of summaryTasks) {
    const base = resolveTaskBaseSymbol(task)
    const tone = resolveTaskTone(task)
    if (!base || !tone) return null

    const key = `${tone}:${base}`
    if (seen.has(key)) continue
    seen.add(key)
    if (segments.length > 0) segments.push({ text: ' ' })
    segments.push({
      text: base,
      className: tone === 'long' ? 'is-long-base' : 'is-short-base',
    })
  }

  if (segments.length === 0) return null
  return {
    value: segments.map((segment) => segment.text).join(''),
    subtext: '',
    segments,
  }
}

const buildPredictionMarketValue = (tasks) => {
  const identities = tasks.map((task) => resolvePmAssetIdentity(task))
  const uniqueIdentities = new Set(identities.filter(Boolean))
  if (identities.every(Boolean) && uniqueIdentities.size === 1) {
    return {
      value: normalizeText(getPmTaskMarketDisplay(tasks[0]), '--'),
      subtext: '',
    }
  }
  return {
    value: tGlobal('ui.app.text.sidebar_prediction_markets'),
    subtext: '',
  }
}

const buildSecondRowValue = (tasks) => {
  if (tasks.length === 0) return { value: '--', subtext: '' }

  const marketTypes = tasks.map((task) => getTaskMarketType(task))
  if (marketTypes.every(isCryptoMarketType)) {
    const cryptoValue = buildCryptoBaseSegments(tasks)
    if (cryptoValue) return cryptoValue
  }
  if (marketTypes.every(isPredictionMarketType)) {
    return buildPredictionMarketValue(tasks)
  }
  return {
    value: tGlobal('plan.base_plan_card.text.thumbnail_mixed'),
    subtext: '',
  }
}

export const buildAmbiguousPairPlanThumbnailRows = (
  plan,
  { thumbnailRows = [], globalTasks = {}, planAlias = '' } = {},
) => {
  const rows = Array.isArray(thumbnailRows) ? thumbnailRows : []
  if (normalizeText(planAlias)) return rows

  const secondRowValue = buildSecondRowValue(collectPlanThumbnailTasks(plan, globalTasks))
  return [
    ...(rows[0] ? [rows[0]] : []),
    {
      ...(rows[1] || {}),
      value: secondRowValue.value,
      subtext: secondRowValue.subtext,
      segments: secondRowValue.segments,
    },
    ...rows.slice(2),
  ]
}
