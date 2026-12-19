import {
  buildHighlightedActualTargetPriceLine,
  buildHighlightedActualTargetQtyLine,
  buildProgressHtml,
  buildFilledProgressTitle,
  getTerminalFillTitle,
  buildHighlightedTrackingActualTargetPriceLine,
  getTaskQuantityUnit,
  readPositiveProgressValue,
} from './TaskCard_Detail_ProgressCommon.helpers'
import { tGlobal } from '@/i18n'
import { fmtPrice, genWaitTriggerHtml } from '@/components/tasks/taskDisplayFormatters'
import {
  buildPmHighlightedActualTargetPriceLine,
  buildPmHighlightedActualTargetQtyLine,
  buildPmHighlightedTrackingActualTargetPriceLine,
  buildPmWaitTriggerHtml,
  formatPmCentsText,
  isPredictionMarketTask,
} from './TaskCard_Detail_PM.helpers'

const formatBreakEvenRuntimePrice = (isPmTask, value) =>
  isPmTask ? formatPmCentsText(value, { allowZero: false }) : fmtPrice(value)

export const getBreakEvenProgress = (t) => {
  const s = t?.realtime_stats
  const status = String(t?.status || '').toUpperCase()
  if (status === 'EX_WAITING') return tGlobal('ui.formatters.text.ex_waiting')
  const triggerType = String(t?.params?.triggerType || '').trim().toUpperCase()
  const closeSide = String(t?.params?.closeSide || '').trim().toUpperCase()
  const unit = getTaskQuantityUnit(t)
  const isPmTask = isPredictionMarketTask(t)
  if (!s) return t?.progress || '--'

  const targetPrice = readPositiveProgressValue(
    s.price_target,
    s.dynamic_stop,
    s.target_stop_price,
  )

  if (['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'].includes(status)) {
    const title =
      ['FAILED', 'CANCELLED'].includes(status) ? getTerminalFillTitle(status) : status === 'COMPLETED'
        ? triggerType === 'RECOVERY_CLOSE'
          ? tGlobal('ui.task_card.text.progress_title_full_recovery_close')
          : tGlobal('ui.task_card.text.progress_title_full_stop_loss')
        : triggerType === 'RECOVERY_CLOSE'
          ? tGlobal('ui.task_card.text.progress_title_partial_recovery_close')
          : tGlobal('ui.task_card.text.progress_title_partial_stop_loss')
    const actualPrice = readPositiveProgressValue(s.filled_price, s.avg_price)
    const extremePrice = readPositiveProgressValue(s.extreme_price, s.extreme)
    const filledQty = readPositiveProgressValue(s.filled_qty, s.real_filled)
    const targetQty = readPositiveProgressValue(s.target_qty)
    const priceLine =
      s.state === 'TRACKING_PROFIT'
        ? isPmTask
          ? buildPmHighlightedTrackingActualTargetPriceLine({
              actualPrice,
              extremePrice,
              targetPrice,
              closeSide,
              trend: closeSide === 'LONG' ? 'FALL_TO_TARGET' : 'RISE_TO_TARGET',
            })
          : buildHighlightedTrackingActualTargetPriceLine({
              actualPrice,
              extremePrice,
              targetPrice,
              closeSide,
              trend: closeSide === 'LONG' ? 'FALL_TO_TARGET' : 'RISE_TO_TARGET',
            })
        : isPmTask
          ? buildPmHighlightedActualTargetPriceLine(
              actualPrice,
              targetPrice,
              'ui.task_card.text.progress_line_actual_avg_price_param0_target_param1',
            )
          : buildHighlightedActualTargetPriceLine(actualPrice, targetPrice)
    const qtyLine = isPmTask
      ? buildPmHighlightedActualTargetQtyLine(filledQty, targetQty)
      : buildHighlightedActualTargetQtyLine(filledQty, targetQty, unit)
    return buildProgressHtml(buildFilledProgressTitle(title, actualPrice, filledQty), priceLine, qtyLine)
  }

  if (status === 'FAILED') {
    return triggerType === 'RECOVERY_CLOSE'
      ? tGlobal('ui.task_card.text.progress_be_failed_recovery')
      : tGlobal('ui.task_card.text.progress_be_failed_stop')
  }

  const current = formatBreakEvenRuntimePrice(isPmTask, s.current_price)
  const stopPrice = formatBreakEvenRuntimePrice(isPmTask, targetPrice)

  if (s.state === 'WAITING_TRIGGER') {
    const sign = closeSide === 'LONG' ? '≥' : '≤'
    return isPmTask
      ? buildPmWaitTriggerHtml(sign, s.trigger_price, s.current_price)
      : genWaitTriggerHtml(sign, s.trigger_price, s.current_price)
  }

  if (s.state === 'TRACKING_PROFIT') {
    const extreme = formatBreakEvenRuntimePrice(isPmTask, s.extreme_price)
    const dynStop = formatBreakEvenRuntimePrice(isPmTask, s.dynamic_stop)
    const isLong = closeSide === 'LONG'
    const extremeLabel = isLong
      ? tGlobal('ui.formatters.text.is_long')
      : tGlobal('ui.formatters.text.lowest_ever_reached')
    const actionLabel = isLong
      ? tGlobal('ui.formatters.text.is_long_2')
      : tGlobal('ui.formatters.text.rise_back')
    const closeLabel = isLong
      ? tGlobal('ui.formatters.text.is_long_3')
      : tGlobal('ui.formatters.text.empty_2')

    return `<span style="color: var(--text-secondary)">${extremeLabel}</span> ${extreme} -> <span style="color: var(--text-secondary)">${actionLabel}</span> ${dynStop} <span style="color: var(--accent-gold)">${closeLabel}</span>`
  }

  if (s.state === 'MONITORING_FIXED' || s.state === 'MONITORING_STOP') {
    return tGlobal('ui.formatters.text.monitoring_current_param0_stop_loss_price_param1', {
      p0: current,
      p1: stopPrice,
    })
  }

  if (s.state === 'MONITORING_RECOVERY_CLOSE') {
    const sign = closeSide === 'LONG' ? '≥ ' : '≤ '
    return tGlobal('ui.formatters.text.param0_param1_recovery_current_param2', {
      p0: sign,
      p1: stopPrice,
      p2: current,
    })
  }

  if (s.state === 'ORDER_PLACED') {
    return tGlobal('ui.formatters.text.exchange_placed_order_price_param0', {
      p0: stopPrice,
    })
  }

  if (status === 'WAITING') return tGlobal('ui.formatters.progress.waiting_for_activation')

  return t?.progress || '--'
}
