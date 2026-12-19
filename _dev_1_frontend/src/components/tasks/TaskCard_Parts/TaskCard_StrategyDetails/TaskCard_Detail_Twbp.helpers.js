import { tGlobal } from '@/i18n'
import {
  fmtPrice,
  fmtQty,
  formatMsToTime,
  genWaitTriggerHtml,
} from '@/components/tasks/taskDisplayFormatters'
import {
  buildHighlightedActualAvgPriceLine,
  buildHighlightedActualTargetTotalQtyLine,
  buildProgressHtml,
  getTaskQuantityUnit,
  readPositiveProgressValue,
} from './TaskCard_Detail_ProgressCommon.helpers'
import {
  buildPmHighlightedActualAvgPriceLine,
  buildPmWaitTriggerHtml,
} from './TaskCard_Detail_PM.helpers'

export const getTwbpWaitingProgress = (t, nowTs) => {
  const p = t.params || {}
  const s = t.realtime_stats || {}

  if (parseFloat(p.triggerPrice) > 0) {
    const cond = p.triggerCondition || '>='
    const createTime = new Date(t.creation_time).getTime()
    const delayMs = (parseFloat(p.delayHours) || 0) * 3600 * 1000
    const remaining = createTime + delayMs - nowTs

    if (!isNaN(createTime) && delayMs > 0 && remaining > 0) {
      return tGlobal('ui.formatters.text.param0_left_start', { p0: formatMsToTime(remaining) })
    }

    return isPredictionMarketTwbpTask(t)
      ? buildPmWaitTriggerHtml(cond, p.triggerPrice, s.current_price)
      : genWaitTriggerHtml(cond, p.triggerPrice, s.current_price)
  }

  if (!t.creation_time) return tGlobal('ui.formatters.text.about_to_start')
  const createTime = new Date(t.creation_time).getTime()
  if (isNaN(createTime)) return tGlobal('ui.formatters.text.about_to_start')
  const delayMs = (parseFloat(p.delayHours) || 0) * 3600 * 1000
  const remaining = createTime + delayMs - nowTs
  if (remaining <= 0) return tGlobal('ui.formatters.text.about_to_start')
  return tGlobal('ui.formatters.text.param0_left_start', { p0: formatMsToTime(remaining) })
}

export const getTwbpLabel = (t) =>
  t.status === 'WAITING'
    ? tGlobal('ui.formatters.status.duration')
    : t.params?.isSmartSplit
      ? tGlobal('ui.formatters.status.is_smart_split')
      : tGlobal('ui.formatters.status.plan')

export const getTwbpSmartAmountText = (t) => {
  if (t.realtime_stats) {
    if (['SETTLING', 'COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL'].includes(t.status)) {
      const targetAmount = parseFloat(t.params?.amount)
      const realFilled = parseFloat(t.realtime_stats.real_filled)
      const actual = Number.isFinite(realFilled) ? realFilled : null
      const remaining = actual !== null && Number.isFinite(targetAmount) ? targetAmount - actual : null
      return `${tGlobal('ui.formatters.status.realized_short')} ${fmtQty(actual)} | ${tGlobal('ui.formatters.status.remaining_short')} ${fmtQty(remaining)}`
    }
    return tGlobal('ui.formatters.status.sent_param0_slash_remaining_param1', {
      p0: fmtQty(t.realtime_stats.theo_filled),
      p1: fmtQty(t.realtime_stats.theo_remain),
    })
  }
  return tGlobal('ui.formatters.text.calculating')
}

export const getTwbpSmartProgressText = (t) => {
  if (t.realtime_stats) {
    return tGlobal('ui.formatters.text.realized_param0_slash_total_param1', {
      p0: fmtQty(t.realtime_stats.real_filled),
      p1: fmtQty(t.params?.amount),
    })
  }
  return t.progress
}

const isTwbpTerminalStatus = (status) =>
  ['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'].includes(String(status || '').trim().toUpperCase())

const isPredictionMarketTwbpTask = (task = {}) => {
  const params = task.params || {}
  const marketType = String(params.marketType || params.market_type || '')
    .trim()
    .toUpperCase()
  return marketType === 'PM' || marketType === 'PREDICTION_MARKET'
}

const toCount = (value) => {
  const numericValue = Number(value)
  return Number.isFinite(numericValue) ? Math.max(0, Math.trunc(numericValue)) : 0
}

const getTwbpUnit = (task) =>
  isPredictionMarketTwbpTask(task)
    ? tGlobal('ui.app.text.settings_position_data_pm_quantity_label')
    : getTaskQuantityUnit(task)

export const getTwbpProgressText = (t) => {

  const stats = t?.realtime_stats || {}
  const status = String(t?.status || '').trim().toUpperCase()
  const evaluated = toCount(stats.twbp_decision_evaluated ?? stats.decision_evaluated ?? stats.placed)
  const theoreticalTotal = toCount(stats.twbp_theoretical_total)
  const total =
    theoreticalTotal > 0
      ? theoreticalTotal
      : stats.progress_total ?? stats.order_count ?? t?.params?.orderCount ?? '?'
  const skipped = toCount(
    stats.total_skipped ??
      toCount(stats.skipped) + toCount(stats.insufficient_funds_miss_count),
  )
  const success = toCount(stats.success)
  const countLine = tGlobal('ui.task_card.text.progress_twap_order_progress', {
    p0: evaluated,
    p1: total,
    p2: skipped,
    p3: success,
  })

  const filledQty = readPositiveProgressValue(stats.filled_qty)
  if (isTwbpTerminalStatus(t?.status)) {
    const actualAvgPrice = readPositiveProgressValue(stats.filled_price, stats.avg_price)
    const targetQty = readPositiveProgressValue(stats.target_qty)
    return buildProgressHtml(
      countLine,
      isPredictionMarketTwbpTask(t)
        ? buildPmHighlightedActualAvgPriceLine(actualAvgPrice)
        : buildHighlightedActualAvgPriceLine(actualAvgPrice),
      buildHighlightedActualTargetTotalQtyLine(filledQty, targetQty, getTwbpUnit(t)),
    )
  }

  const phase = String(stats.progress_phase || '').trim().toUpperCase()
  const isActiveStatus = ['WAITING', 'RUNNING', 'SETTLING'].includes(status)
  if (isActiveStatus && phase === 'FORCE_FILL_REMAINING') {
    return tGlobal('ui.task_card.text.settling_force_fill_remaining')
  }
  if (isActiveStatus && phase === 'SKIP_BUILTIN_ACTIVATION' && evaluated <= 0) {
    return tGlobal('ui.task_card.text.progress_twap_skip_builtin_activation')
  }
  if (isActiveStatus && phase === 'WAITING_TAIL_WINDOW') {
    return tGlobal('ui.task_card.text.progress_twbp_waiting_tail_window')
  }
  if (status === 'SETTLING' && phase === 'SETTLING') {
    return tGlobal('ui.formatters.text.settling')
  }

  return countLine
}
