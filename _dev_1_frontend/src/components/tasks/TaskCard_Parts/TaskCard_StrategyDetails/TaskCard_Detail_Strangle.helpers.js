import { tGlobal } from '@/i18n'
import { fmtPrice, genWaitTriggerHtml } from '@/components/tasks/taskDisplayFormatters'
import {
  buildHighlightedActualTargetPriceLine,
  buildHighlightedActualTargetQtyLine,
  buildProgressHtml,
  buildFilledProgressTitle,
  getTerminalFillTitle,
  getTaskQuantityUnit,
  readPositiveProgressValue,
} from './TaskCard_Detail_ProgressCommon.helpers'

export const getStrangleExecutionTypeText = (params) => {
  const executionType = String(params?.strangleExecutionType || '').trim().toUpperCase()
  if (executionType === 'EXCHANGE') return tGlobal('ui.task_card.text.exchange_conditional_order')
  if (executionType === 'LOCAL_MARKET') return tGlobal('ui.task_card.text.local_monitoring_market_price')
  return tGlobal('ui.task_card.text.local_monitoring_order_chasing')
}

export const getStrangleOCOText = (t) => {
  if (!t || !t.params) return '--'
  return t.params.strangleOCO
    ? tGlobal('ui.formatters.progress.strangle_oco')
    : tGlobal('ui.formatters.progress.keep_another_order')
}

export const getStrangleStateText = (t, side) => {
  if (!t.realtime_stats) return '--'
  const s = t.realtime_stats
  const isLong = side === 'LONG'
  const unit = getTaskQuantityUnit(t)
  const recovery = s.oco_recovery
  if (recovery?.side === side) {
    const value = (raw) => fmtPrice(readPositiveProgressValue(raw)) || '--'
    const text = 'strategy.strategy_strangle.oco'
    if (recovery.status !== 'COMPLETED') return tGlobal(`${text}.settling`)
    return buildProgressHtml(
      tGlobal(`${text}.completed`),
      tGlobal(`${text}.averages`, { open: value(recovery.open_avg), close: value(recovery.close_avg) }),
      tGlobal(`${text}.quantities`, {
        open: `${value(recovery.open_qty)} ${unit}`,
        close: `${value(recovery.close_qty)} ${unit}`,
      }),
    )
  }

  if (t.status === 'WAITING') {
    const trigCond = t.params.triggerCondition || '>='
    const trigPrice = t.params.triggerPrice
    return genWaitTriggerHtml(trigCond, trigPrice, s.current_price)
  }

  const rawPlanPrice = isLong ? s.long_price : s.short_price
  const planPrice = readPositiveProgressValue(rawPlanPrice)
  const status = isLong ? s.long_status : s.short_status
  const filledPrice = readPositiveProgressValue(
    isLong ? s.long_filled_price : s.short_filled_price,
  )
  const filledQty = readPositiveProgressValue(isLong ? s.long_filled_qty : s.short_filled_qty)
  const targetQty = readPositiveProgressValue(isLong ? s.long_target_qty : s.short_target_qty)
  const current = fmtPrice(readPositiveProgressValue(s.current_price))
  const executionType = String(t.params?.strangleExecutionType || '').trim().toUpperCase()

  const terminal = ['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'].includes(t.status)
  if (status === 'PENDING' && !terminal) {
    const op = isLong ? '≥' : '≤'
      return tGlobal('ui.formatters.status.param0_param1_transaction_current_param2', {
        p0: op,
        p1: rawPlanPrice ?? '--',
        p2: current,
      })
  } else if (status === 'FILLED' || status === 'PARTIAL' || terminal) {
    const title = !['FILLED', 'PARTIAL'].includes(status) ? getTerminalFillTitle(t.status) : isLong
      ? status === 'FILLED'
        ? tGlobal('ui.task_card.text.progress_title_long_opened')
        : tGlobal('ui.task_card.text.progress_title_long_partially_opened')
      : status === 'FILLED'
        ? tGlobal('ui.task_card.text.progress_title_short_opened')
        : tGlobal('ui.task_card.text.progress_title_short_partially_opened')
    return buildProgressHtml(
      buildFilledProgressTitle(title, filledPrice, filledQty),
      buildHighlightedActualTargetPriceLine(filledPrice, planPrice),
      buildHighlightedActualTargetQtyLine(filledQty, targetQty, unit),
    )
  } else if (status === 'CANCELLED') {
    return isLong
      ? tGlobal('ui.task_card.text.progress_title_long_cancelled')
      : tGlobal('ui.task_card.text.progress_title_short_cancelled')
  } else if (status === 'RUNNING') {
    return isLong
      ? tGlobal('ui.task_card.text.progress_title_long_running')
      : tGlobal('ui.task_card.text.progress_title_short_running')
  } else if (status === 'FAILED') {
    return isLong
      ? tGlobal('ui.task_card.text.progress_title_long_failed')
      : tGlobal('ui.task_card.text.progress_title_short_failed')
  }

  return '--'
}
