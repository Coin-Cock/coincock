import { tGlobal } from '@/i18n'
import { fmtPrice, genWaitTriggerHtml } from '@/components/tasks/taskDisplayFormatters'
import { getLimitInExchangePostOnlyLabel } from '@/components/strategies/composables/limitInExchangeConfig'
import {
  buildHighlightedActualTargetPriceLine,
  buildHighlightedActualOrderPriceLine,
  buildHighlightedActualTargetQtyLine,
  buildProgressHtml,
  buildFilledProgressTitle,
  getTerminalFillTitle,
  getTaskQuantityUnit,
  readPositiveProgressValue,
} from './TaskCard_Detail_ProgressCommon.helpers'

const getLimitInExchangeTaskExchangeId = (task) =>
  String(
    task?.params?.exchange ||
      task?.params?.exchangeId ||
      task?.params?.exchange_id ||
      task?.exchange ||
      task?.account ||
      '',
  )
    .trim()
    .toLowerCase()

const hasLimitInExchangeMarketSlippage = (task) => {
  const p = task?.params || {}
  const executionMode = getLimitInExchangeExecutionMode(task)
  if (executionMode !== 'MARKET') return false

  const slippageType = String(
    p.marketSlippageType || p.market_slippage_type || 'NONE',
  )
    .trim()
    .toUpperCase()
  if (!['DISTANCE', 'RATIO'].includes(slippageType)) return false

  const slippageValue = parseFloat(p.marketSlippageValue ?? p.market_slippage_value ?? '')
  return Number.isFinite(slippageValue) && slippageValue > 0
}

const getLimitInExchangeExecutionMode = (task) =>
  String(task?.params?.limitExecutionMode || task?.params?.limit_execution_mode || '')
    .trim()
    .toUpperCase()

const getLimitInExchangeTimeInForce = (task) =>
  String(
    task?.realtime_stats?.time_in_force ||
      task?.params?.timeInForce ||
      task?.params?.time_in_force ||
      '',
  )
    .trim()
    .toUpperCase()

const isLimitInExchangePostOnlyTask = (task) => {
  const p = task?.params || {}
  const tif = getLimitInExchangeTimeInForce(task)
  const isPostOnly = p.postOnly === true || String(p.postOnly).toLowerCase() === 'true'
  return isPostOnly || tif === 'PO' || tif === 'GTX'
}

export const getLimitInExchangeOrderType = (t) => {
  const executionMode = getLimitInExchangeExecutionMode(t)
  if (executionMode === 'MARKET') {
    return tGlobal('ui.formatters.text.market_price')
  }
  const tif = getLimitInExchangeTimeInForce(t)
  if (isLimitInExchangePostOnlyTask(t)) {
    return getLimitInExchangePostOnlyLabel(getLimitInExchangeTaskExchangeId(t))
  }
  const limitTif = tif === 'IOC' || tif === 'FOK' ? tif : 'GTC'
  return tGlobal('ui.task_card.text.limit_order_with_tif', { p0: limitTif })
}

export const getLimitInExchangePrice = (t) => {
  const p = t?.params || {}
  const executionMode = getLimitInExchangeExecutionMode(t)
  if (executionMode === 'MARKET' && !hasLimitInExchangeMarketSlippage(t)) return '--'
  const s = t?.realtime_stats || {}
  const raw = s.limit_price ?? p.limitPrice ?? p.price
  const price = parseFloat(raw)
  if (!Number.isFinite(price) || price <= 0) return '--'
  return fmtPrice(price)
}

export const getLimitInExchangeProgress = (t) => {
  const status = String(t?.status || '').toUpperCase()
  const s = t?.realtime_stats || {}
  const executionMode = getLimitInExchangeExecutionMode(t)
  const tif = getLimitInExchangeTimeInForce(t)

  if (['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'].includes(status)) {
    const filledPrice = readPositiveProgressValue(s.filled_price, s.avg_price)
    const orderPrice = readPositiveProgressValue(s.order_start_price, s.price_target, s.limit_price)
    const targetPrice = readPositiveProgressValue(s.price_target, s.limit_price)
    const filledQty = readPositiveProgressValue(s.filled_qty, s.real_filled)
    const targetQty = readPositiveProgressValue(s.target_qty)
    return buildProgressHtml(
      buildFilledProgressTitle(
        getTerminalFillTitle(status),
        filledPrice,
        filledQty,
      ),
      executionMode === 'MARKET'
        ? buildHighlightedActualOrderPriceLine(filledPrice, orderPrice)
        : buildHighlightedActualTargetPriceLine(filledPrice, targetPrice),
      buildHighlightedActualTargetQtyLine(filledQty, targetQty, getTaskQuantityUnit(t)),
    )
  }

  if (status === 'RUNNING') {
    if (executionMode === 'MARKET') {
      if (!hasLimitInExchangeMarketSlippage(t)) {
        return tGlobal('ui.task_card.text.progress_limit_market_running')
      }
      return tif === 'FOK'
        ? tGlobal('ui.task_card.text.progress_limit_fok_submitting')
        : tGlobal('ui.task_card.text.progress_limit_ioc_submitting')
    }
    if (tif === 'IOC') return tGlobal('ui.task_card.text.progress_limit_ioc_submitting')
    if (tif === 'FOK') return tGlobal('ui.task_card.text.progress_limit_fok_submitting')
    return tGlobal('ui.formatters.status.pending_orders_exchange')
  }

  if (status === 'WAITING') {
    const p = t?.params || {}
    const cond = p.triggerCondition || '>='
    const triggerPrice = parseFloat(s.trigger_price || p.triggerPrice || 0)
    if (triggerPrice > 0) {
      return genWaitTriggerHtml(cond, triggerPrice, s.current_price)
    }
    return tGlobal('ui.formatters.text.waiting_pending_order')
  }

  if (status === 'FAILED') {
    return isLimitInExchangePostOnlyTask(t)
      ? tGlobal('ui.task_card.text.progress_limit_post_only_failed')
      : executionMode === 'MARKET'
        ? tGlobal('ui.task_card.text.progress_limit_market_failed')
        : tGlobal('ui.task_card.text.progress_limit_pending_failed')
  }

  if (status === 'CANCELLED') {
    return tGlobal('ui.task_card.text.progress_cancelled')
  }

  return '--'
}
