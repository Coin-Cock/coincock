import { tGlobal } from '@/i18n'
import { getAlertCrossingText } from '@/components/strategies/alert/shared/alertConditions'
import {
  buildHighlightedActualAvgPriceLine,
  buildHighlightedActualTargetTotalQtyLine,
  buildProgressHtml,
  getTaskQuantityUnit,
  readPositiveProgressValue,
} from './TaskCard_Detail_ProgressCommon.helpers'
import {
  buildPmHighlightedActualAvgPriceLine,
} from './TaskCard_Detail_PM.helpers'

const normalizeSignalText = (value, fallback = '') => {
  const text = String(value ?? '').trim()
  return text || fallback
}

const stripPmOutcomeSuffix = (value) =>
  normalizeSignalText(value)
    .replace(/\s+\[[^[\]]+]\s*$/, '')
    .trim()

const toSignalCount = (value) => {
  const numericValue = Number(value)
  return Number.isFinite(numericValue) ? Math.max(0, Math.trunc(numericValue)) : 0
}

const isSignalTerminalStatus = (status) =>
  ['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'].includes(String(status || '').trim().toUpperCase())

const isPredictionMarketSignalTask = (task = {}) => {
  const params = task.params || {}
  const marketType = String(params.marketType || params.market_type || '')
    .trim()
    .toUpperCase()
  return marketType === 'PM' || marketType === 'PREDICTION_MARKET'
}

const getSignalTargetSymbolText = (target, params) =>
  normalizeSignalText(
    params?.symbol ||
      stripPmOutcomeSuffix(target?.title) ||
      stripPmOutcomeSuffix(target?.instrument_label) ||
      target?.market_label_display ||
      target?.subtitle,
    '--',
  )

const getSignalTargetTriggerCondition = (params) => {
  const rawCondition = normalizeSignalText(
    params?.triggerCondition || params?.trigger_condition,
    '>=',
  )
  return getAlertCrossingText(rawCondition) || (rawCondition === '>=' ? '≥' : '≤')
}

const getSignalTargetTriggerValue = (target, params) =>
  normalizeSignalText(
    params?.triggerPrice ??
      params?.trigger_price ??
      params?.triggerValue ??
      params?.trigger_value ??
      target?.triggerPrice ??
      target?.trigger_price,
    '--',
  )

export const getSignalValueText = (p) => {
  if (!p) return '--'
  const amount = p.amount ?? '--'
  return p.orderMode === 'BY_QUOTE' ? `${amount} U` : `${amount} ${p.symbol}`
}

export const getSignalMethodText = (p) => {
  if (!p) return ''
  return p.executionMode === 'MARKET'
    ? tGlobal('ui.formatters.text.market_price')
    : tGlobal('ui.formatters.text.follow_up_order_1s')
}

export const getSignalConditionText = (t, allTasks) => {
  const targetId = t.params.targetTaskId
  const target = allTasks[targetId]
  if (!target) return tGlobal('ui.formatters.text.target_expired_id_param0', { p0: String(targetId || '').trim() })
  const p = target.params || {}
  const symbol = getSignalTargetSymbolText(target, p)
  const cond = getSignalTargetTriggerCondition(p)
  const triggerValue = getSignalTargetTriggerValue(target, p)
  return `${symbol} ${cond} ${triggerValue}`
}

export const getSignalSourceIdText = (t) => normalizeSignalText(t?.params?.targetTaskId, '--')

export const getSignalSourceTitleText = (t, allTasks) =>
  `${getSignalSourceIdText(t)} ${getSignalConditionText(t, allTasks)}`.trim()

export const getSignalRightText = (t) => {

  const stats = t.realtime_stats || {}
  const totalTriggerCount = toSignalCount(stats.trigger_count)
  const filledChildCount = toSignalCount(stats.filled_child_count ?? stats.actual_order_count)
  const skippedCount = toSignalCount(stats.insufficient_funds_miss_count)
  const countLine = tGlobal('ui.task_card.text.signal_order_progress', {
    p0: filledChildCount,
    p1: skippedCount,
    p2: totalTriggerCount,
  })

  const filledQty = readPositiveProgressValue(stats.filled_qty)
  if (!isSignalTerminalStatus(t?.status)) return countLine

  const actualAvgPrice = readPositiveProgressValue(stats.filled_price, stats.avg_price)
  const targetQty = readPositiveProgressValue(stats.target_qty, stats.signal_target_qty_total)
  const unit = isPredictionMarketSignalTask(t)
    ? tGlobal('ui.app.text.settings_position_data_pm_quantity_label')
    : getTaskQuantityUnit(t)

  return buildProgressHtml(
    countLine,
    isPredictionMarketSignalTask(t)
      ? buildPmHighlightedActualAvgPriceLine(actualAvgPrice)
      : buildHighlightedActualAvgPriceLine(actualAvgPrice),
    buildHighlightedActualTargetTotalQtyLine(filledQty, targetQty, unit),
  )
}
