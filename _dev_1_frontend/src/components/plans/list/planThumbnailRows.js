import { tGlobal } from '@/i18n'

const PLAN_THUMBNAIL_TERMINAL_STATUSES = new Set([
  'COMPLETED',
  'PARTIAL',
  'FAILED',
  'CANCELLED',
])

const normalizeText = (value) => String(value ?? '').trim()
const normalizeTaskId = (value) => String(value || '').trim()

const getMarketType = (params) =>
  String(params?.marketType || params?.market_type || 'FUTURES')
    .trim()
    .toUpperCase()

const getMarketTypeText = (marketType) => {
  if (marketType === 'SPOT') return tGlobal('ui.task_card.text.spot')
  if (marketType === 'FUTURES' || marketType === 'PERP') return tGlobal('ui.task_card.text.futures')
  if (marketType === 'PM' || marketType === 'PREDICTION_MARKET') {
    return tGlobal('ui.app.text.sidebar_prediction_markets')
  }
  return marketType
}

const buildTradingPairThumbnailValue = (params, isFiveTileColumns) => {
  const marketType = getMarketType(params)
  if (marketType === 'PM' || marketType === 'PREDICTION_MARKET') {
    return { value: '--', subtext: '' }
  }

  const rawSymbol = normalizeText(params?.symbol)
  let quote = normalizeText(
    params?.quoteCurrency || params?.quote_currency || params?.quote,
  ).toUpperCase()
  if (!rawSymbol) return { value: '--', subtext: '' }

  const splitParts = rawSymbol.split(/[/-]/).filter(Boolean)
  let base = rawSymbol
  if (splitParts.length >= 2) {
    base = splitParts[0]
    if (!quote) quote = String(splitParts[1] || '').toUpperCase()
  } else if (quote) {
    const symbolUpper = rawSymbol.toUpperCase()
    if (symbolUpper.endsWith(quote) && rawSymbol.length > quote.length) {
      base = rawSymbol.slice(0, rawSymbol.length - quote.length)
    }
  }

  const separator = marketType === 'SPOT' ? '/' : '-'
  const value = quote ? `${base}${separator}${quote}` : base
  return {
    value: value || '--',
    subtext: isFiveTileColumns ? '' : getMarketTypeText(marketType),
  }
}

const resolvePlanThumbnailAlias = (plan, options) => {
  if (Object.prototype.hasOwnProperty.call(options, 'planAlias')) {
    return normalizeText(options.planAlias)
  }
  return normalizeText(
    plan?.params?.planAlias ||
      plan?.planAlias ||
      plan?.params?.plan_alias ||
      plan?.plan_alias,
  )
}

const collectPlanThumbnailTasks = (plan, globalTasks = {}) => {
  const planId = String(plan?.plan_id || '').trim()
  const taskMap = new Map()

  ;(Array.isArray(plan?.slots) ? plan.slots : []).forEach((slot, slotIndex) => {
    ;(Array.isArray(slot?.tasks) ? slot.tasks : []).forEach((task, taskIndex) => {
      if (!task || task.isPlaceholder) return
      const taskId = normalizeTaskId(task.task_id || task.id)
      const key = taskId || `local:${slotIndex}:${taskIndex}`
      taskMap.set(key, task)
    })
  })

  Object.values(globalTasks || {}).forEach((task) => {
    if (!task || task.isPlaceholder) return
    if (String(task.parent_id || '').trim() !== planId) return
    const taskId = normalizeTaskId(task.task_id || task.id)
    taskMap.set(taskId || `remote:${taskMap.size}`, task)
  })

  return [...taskMap.values()]
}

export const buildPlanThumbnailRows = (plan, options = {}) => {
  const { globalTasks = {}, isFiveTileColumns = false } = options
  const tasks = collectPlanThumbnailTasks(plan, globalTasks)
  const activeCount = tasks.filter(
    (task) => !PLAN_THUMBNAIL_TERMINAL_STATUSES.has(String(task.status || '').toUpperCase()),
  ).length
  const resolvedPlanAlias = resolvePlanThumbnailAlias(plan, options)
  const tradingPair = buildTradingPairThumbnailValue(plan?.params || {}, isFiveTileColumns)
  const secondRowValue = resolvedPlanAlias
    ? { value: resolvedPlanAlias, subtext: '' }
    : tradingPair
  const totalCount = tasks.length
  const taskCountSegments = isFiveTileColumns
    ? [
        { text: String(activeCount), className: 'is-active-count' },
        { text: ` / ${totalCount}` },
      ]
    : [
        { text: `${tGlobal('plan.base_plan_card.text.thumbnail_task_count_active')} ` },
        { text: String(activeCount), className: 'is-active-count' },
        { text: ` / ${tGlobal('plan.base_plan_card.text.thumbnail_task_count_all')} ${totalCount}` },
      ]

  return [
    {
      labelKey: 'plan.base_plan_card.text.thumbnail_account',
      iconName: 'account',
      value: plan?.params?.account_desc || plan?.params?.account || '--',
    },
    {
      labelKey: 'plan.base_plan_card.text.thumbnail_trading_pair',
      iconName: 'tradingPair',
      value: secondRowValue.value,
      subtext: secondRowValue.subtext,
    },
    {
      labelKey: 'plan.base_plan_card.text.thumbnail_task_count',
      iconName: 'task',
      value: `${activeCount} / ${totalCount}`,
      segments: taskCountSegments,
    },
  ]
}
