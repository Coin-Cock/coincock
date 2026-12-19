import { fmtPrice, fmtVal, getActionLabel, genWaitTriggerHtml } from '@/components/tasks/taskDisplayFormatters'
import { tGlobal } from '@/i18n'
import {
  buildHighlightedActualTargetPriceLine,
  buildHighlightedActualTargetQtyLine,
  buildProgressHtml,
  buildFilledProgressTitle,
  getTerminalFillTitle,
  getTaskQuantityUnit,
  readPositiveProgressValue,
} from './TaskCard_Detail_ProgressCommon.helpers'
import {
  isPredictionMarketTask,
  formatPmAmountByOrderMode,
  formatPmCentsText,
  getPmTaskIntentText,
  buildPmWaitTriggerHtml,
  buildPmHighlightedActualTargetPriceLine,
  buildPmHighlightedActualTargetQtyLine,
} from './TaskCard_Detail_PM.helpers'

export const getCondValueText = (task) =>
  isPredictionMarketTask(task) ? formatPmAmountByOrderMode(task) : fmtVal(task.params)

export const getCondIntentText = (task) =>
  isPredictionMarketTask(task) ? getPmTaskIntentText(task) : getActionLabel(task.params)

export const getCondThumbnailIntent = (task) =>
  task?.strategy_name === 'cond' ? getCondIntentText(task) : undefined

const formatCondPrice = (task, price) => isPredictionMarketTask(task)
  ? formatPmCentsText(price, { allowZero: false })
  : fmtPrice(price)

const COND_POST_ONLY_TIFS = new Set(['PO', 'POST_ONLY', 'POSTONLY', 'GTX', 'POST-ONLY'])

const normalizeCondTimeInForce = (raw) => {
  const tif = String(raw || '')
    .trim()
    .toUpperCase()
  if (COND_POST_ONLY_TIFS.has(tif)) return 'PO'
  if (['GTC', 'IOC', 'FOK', 'ALO', 'GTC_PO', 'FAK'].includes(tif)) return tif
  return 'GTC'
}

const getCondTaskTimeInForce = (t) => {
  const p = t?.params || {}
  const s = t?.realtime_stats || {}
  return normalizeCondTimeInForce(
    p.timeInForce ?? p.time_in_force ?? s.exchange_order_tif ?? s.time_in_force ?? s.timeInForce,
  )
}

const isCondPostOnlyTask = (t) => {
  const tif = getCondTaskTimeInForce(t)
  return tif === 'PO' || (isPredictionMarketTask(t) && ['GTC_PO', 'ALO'].includes(tif))
}

export const getCondOrderTypeText = (t) => {
  const p = t?.params || {}
  const s = t?.realtime_stats || {}
  const triggerRefRaw = String(
    (isPredictionMarketTask(t) ? p.pmTriggerPriceType : s.trigger_price_ref) ?? p.triggerPriceRef ?? p.trigger_price_ref ?? 'LAST',
  )
    .trim()
    .toUpperCase()
  const triggerRefKeys = {
    LAST: 'ui.task_card.text.cond_trigger_ref_last',
    MARK: 'ui.task_card.text.cond_trigger_ref_mark',
    INDEX: 'ui.task_card.text.cond_trigger_ref_index',
    MID: 'ui.task_card.text.cond_trigger_ref_mid',
  }
  const triggerRefPrefix = tGlobal(triggerRefKeys[triggerRefRaw] || triggerRefKeys.LAST)
  const orderType = String(p.orderType || p.order_type || 'LIMIT')
    .trim()
    .toUpperCase()
  if (orderType === 'MARKET') return tGlobal('ui.task_card.text.cond_order_type_market', { p0: triggerRefPrefix })

  const normalizedTif = getCondTaskTimeInForce(t)
  const tifLabel =
    normalizedTif === 'GTC_PO'
      ? tGlobal('ui.app.text.prediction_markets_validity_gtc_po')
      : normalizedTif === 'PO'
      ? tGlobal('ui.task_card.text.cond_time_in_force_post_only')
      : normalizedTif
  return tGlobal('ui.task_card.text.cond_order_type_limit', { p0: triggerRefPrefix, p1: tifLabel })
}

export const getCondSummaryText = (t) => {
  const p = t?.params || {}
  const s = t?.realtime_stats || {}
  const taskStatus = String(t?.status || '').toUpperCase()
  const exchangeOrderStatus = String(
    s.exchange_order_status ?? s.exchangeOrderStatus ?? '',
  ).toUpperCase()
  const triggerRaw = s.trigger_price ?? p.triggerPrice
  const triggerText = formatCondPrice(t, triggerRaw)
  const gold = (text) =>
    text === '--' ? text : `<span style="color:var(--accent-gold);font-weight:600">${text}</span>`
  const waitingStates = new Set(['WAITING', 'PENDING', 'UNTRIGGERED', 'NOT_TRIGGER'])
  const triggeredStates = new Set([
    'RUNNING',
    'TRIGGERED',
    'PARTIAL',
    'PARTIALLY_FILLED',
    'FILLED',
    'COMPLETED',
  ])
  const isTriggered = (() => {
    if (exchangeOrderStatus) {
      if (waitingStates.has(exchangeOrderStatus)) return false
      if (triggeredStates.has(exchangeOrderStatus)) return true
    }
    return !['WAITING', 'EX_WAITING'].includes(taskStatus)
  })()

  const orderType = String(p.orderType || p.order_type || 'LIMIT')
    .trim()
    .toUpperCase()
  if (orderType === 'MARKET') {
    return tGlobal('ui.task_card.text.cond_summary_market', { p0: gold(triggerText) })
  }

  const limitRaw = s.order_price ?? p.orderPrice ?? p.limitPrice ?? p.price
  const limitText = formatCondPrice(t, limitRaw)
  const triggerDisplay = isTriggered ? triggerText : gold(triggerText)
  const limitDisplay = isTriggered ? gold(limitText) : limitText
  const orderText = isCondPostOnlyTask(t)
    ? tGlobal('ui.task_card.text.cond_post_only_limit_order')
    : tGlobal('ui.task_card.text.cond_limit_order')
  return tGlobal('ui.task_card.text.cond_summary_limit', { p0: triggerDisplay, p1: orderText, p2: limitDisplay })
}

export const getCondProgressText = (t) => {
  const status = String(t?.status || '').toUpperCase()
  const s = t?.realtime_stats || {}
  const isPm = isPredictionMarketTask(t)
  const p = t?.params || {}
  const isLocalTriggerMode = isPm || s.local_trigger_mode === 'HL_SPOT_COND'
  if (['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'].includes(status)) {
    const filledPrice = readPositiveProgressValue(s.filled_price, s.avg_price)
    const targetPrice = readPositiveProgressValue(
      s.price_target,
      isPm ? (p.orderType === 'MARKET' ? p.triggerPrice : p.orderPrice) : null,
    )
    const filledQty = readPositiveProgressValue(s.filled_qty, s.real_filled)
    const targetQty = readPositiveProgressValue(s.target_qty)
    const title = getTerminalFillTitle(status)
    return buildProgressHtml(
      buildFilledProgressTitle(title, filledPrice, filledQty),
      isPm
        ? buildPmHighlightedActualTargetPriceLine(filledPrice, targetPrice, 'ui.task_card.text.progress_line_actual_avg_price_param0_target_param1')
        : buildHighlightedActualTargetPriceLine(filledPrice, targetPrice),
      isPm
        ? buildPmHighlightedActualTargetQtyLine(filledQty, targetQty)
        : buildHighlightedActualTargetQtyLine(filledQty, targetQty, getTaskQuantityUnit(t)),
    )
  }
  if (status === 'WAITING') {
    if (isLocalTriggerMode) {
      const condition = String((isPm ? p.triggerCondition : s.trigger_condition) || '>=').trim() === '<=' ? '<=' : '>='
      return isPm
        ? buildPmWaitTriggerHtml(condition, p.triggerPrice, s.current)
        : genWaitTriggerHtml(condition, s.trigger_price, s.current_price)
    }
    return tGlobal('ui.formatters.progress.waiting_for_activation')
  }
  if (status === 'EX_WAITING') return tGlobal('ui.formatters.text.ex_waiting')
  if (status === 'RUNNING') {
    return isLocalTriggerMode
      ? tGlobal('ui.task_card.text.progress_cond_local_exchange_open')
      : tGlobal('ui.task_card.text.progress_cond_pending_triggered')
  }
  if (status === 'SETTLING') return tGlobal('ui.task_card.text.progress_cond_local_submitting')
  if (status === 'FAILED') {
    return isCondPostOnlyTask(t)
      ? tGlobal('ui.task_card.text.progress_cond_post_only_failed')
      : tGlobal('ui.task_card.text.progress_failed')
  }
  if (status === 'CANCELLED') return tGlobal('ui.task_card.text.progress_cancelled')
  return '--'
}
