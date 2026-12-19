import { fmtQty, genWaitTriggerHtml } from '@/components/tasks/taskDisplayFormatters'
import { tGlobal } from '@/i18n'
import {
  buildHighlightedActualOrderPriceLine,
  buildHighlightedActualTargetQtyLine,
  buildProgressHtml,
  buildFilledProgressTitle,
  escapeProgressText,
  getTerminalFillTitle,
  getTaskQuantityUnit,
  readPositiveProgressValue,
} from './TaskCard_Detail_ProgressCommon.helpers'
import {
  buildPmHighlightedActualOrderPriceLine,
  buildPmHighlightedActualTargetQtyLine,
  buildPmWaitTriggerHtml,
  formatPmCentsText,
  isPredictionMarketTask,
} from './TaskCard_Detail_PM.helpers'

export const getChaseProgress = (t) => {
  const status = String(t?.status || '').toUpperCase()
  const s = t?.realtime_stats || {}
  const isPmTask = isPredictionMarketTask(t)

  if (['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'].includes(status)) {
    const filledQty = readPositiveProgressValue(s.filled_qty, s.real_filled)
    const filledPrice = readPositiveProgressValue(s.filled_price, s.avg_price)
    const targetQty = readPositiveProgressValue(s.target_qty)
    const orderPrice = readPositiveProgressValue(
      s.order_start_price,
      s.effective_price,
      s.market_price_protection,
      s.limit_price,
    )
    return buildProgressHtml(
      buildFilledProgressTitle(
        getTerminalFillTitle(status),
        filledPrice,
        filledQty,
      ),
      isPmTask
        ? buildPmHighlightedActualOrderPriceLine(
            filledPrice,
            orderPrice,
          )
        : buildHighlightedActualOrderPriceLine(filledPrice, orderPrice),
      isPmTask
        ? buildPmHighlightedActualTargetQtyLine(filledQty, targetQty)
        : buildHighlightedActualTargetQtyLine(filledQty, targetQty, getTaskQuantityUnit(t)),
    )
  }
  if (status === 'WAITING') {
    const p = t.params || {}
    const triggerPrice = parseFloat(p.triggerPrice) || 0
    if (triggerPrice > 0) {
      const cond = p.triggerCondition || '>='
      return isPmTask
        ? buildPmWaitTriggerHtml(cond, triggerPrice, s.current_price)
        : genWaitTriggerHtml(cond, triggerPrice, s.current_price)
    }
    return tGlobal('ui.task_card.text.progress_chase_waiting_market')
  }
  if (status === 'RUNNING' || status === 'SETTLING') {
    const phase = String(s.progress_phase || '').trim().toUpperCase()
    if (isPmTask) {
      if (phase === 'SKIP_ACTIVATION') return tGlobal('ui.task_card.text.progress_chase_skip_builtin_activation')
      if (phase === 'FAILED_CLOSE') return tGlobal('ui.task_card.text.progress_chase_failed_close')
      const executionMode = String(
        t?.executionMode ||
          t?.execution_mode ||
          t?.params?.executionMode ||
          t?.params?.execution_mode ||
          '',
      )
        .trim()
        .toUpperCase()
      if (executionMode === 'MARKET') {
        return tGlobal('ui.task_card.text.progress_chase_pm_market_running')
      }
      const activePrice =
        s.limit_price ?? s.order_start_price ?? s.effective_price ?? s.market_price_protection
      if (Number.isFinite(Number(activePrice)) && Number(activePrice) > 0) {
        return tGlobal('ui.task_card.text.progress_chase_pm_limit_running_param0', {
          p0: formatPmCentsText(activePrice, { allowZero: false }),
        })
      }
      return tGlobal('ui.task_card.text.progress_chase_running')
    }
    const targetQty = Number(s.target_qty)
    const isMarketMode = String(t?.params?.executionMode || '').toUpperCase() === 'MARKET'
    if (!isMarketMode && Number.isFinite(targetQty) && targetQty > 0 && phase !== 'FAILED_CLOSE') {
      const filledQty = Math.max(Number(s.filled_qty) || 0, 0)
      return tGlobal('ui.task_card.text.progress_chase_filled_target_param0_param1_param2_param3', {
        p0: fmtQty(filledQty),
        p1: fmtQty(targetQty),
        p2: escapeProgressText(getTaskQuantityUnit(t)),
        p3: Number(((filledQty / targetQty) * 100).toFixed(2)),
      })
    }
    if (phase === 'SPOT_CHASING') {
      return tGlobal('ui.task_card.text.progress_chase_spot_running_at_price_param0', {
        p0: s.limit_price ?? '--',
      })
    }
    if (phase === 'MARKET_RUNNING') return tGlobal('ui.task_card.text.progress_chase_market_running')
    if (phase === 'SKIP_ACTIVATION') return tGlobal('ui.task_card.text.progress_chase_skip_builtin_activation')
    if (phase === 'NATIVE_OPEN') return tGlobal('ui.task_card.text.progress_chase_native_open')
    if (phase === 'NATIVE_STATUS')
      return tGlobal('ui.task_card.text.progress_chase_native_status_param0', {
        p0: s.native_order_status || '--',
      })
    if (phase === 'FAILED_CLOSE') return tGlobal('ui.task_card.text.progress_chase_failed_close')
    return tGlobal('ui.task_card.text.progress_chase_running')
  }
  if (status === 'FAILED') {
    return String(s.progress_phase || '').trim().toUpperCase() === 'FAILED_CLOSE'
      ? tGlobal('ui.task_card.text.progress_chase_failed_close')
      : tGlobal('ui.task_card.text.progress_chase_failed')
  }
  if (status === 'CANCELLED') return tGlobal('ui.task_card.text.progress_cancelled')
  return '--'
}
