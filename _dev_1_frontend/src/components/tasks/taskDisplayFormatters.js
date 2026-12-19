import { tGlobal } from '@/i18n'
import { getLimitInExchangePostOnlyLabel } from '@/components/strategies/composables/limitInExchangeConfig'
import { sanitizeFloatingPointArtifactText } from '@/utils/plainNumberText'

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

export const fmtPrice = (n) => {
  if (n === null || n === undefined) return '--'
  try {
    const num = parseFloat(n)
    if (isNaN(num)) return n
    if (Number.isInteger(num)) return num.toString()
    if (Math.abs(num) < 0.01) return parseFloat(num.toPrecision(6)).toString()
    return parseFloat(num.toPrecision(6)).toString()
  } catch (e) {
    console.error(tGlobal('ui.formatters.error.failed_format_prices'), e)
    return n
  }
}

export const fmtQty = (n) => {
  if (n === null || n === undefined) return '--'
  try {
    const raw = sanitizeFloatingPointArtifactText(n).trim()
    if (!raw) return '--'
    const num = parseFloat(raw)
    if (isNaN(num)) return raw
    let text = raw
    if (/^-?\d+(\.\d+)?$/.test(raw) === false) {
      text = num.toLocaleString('en-US', {
        useGrouping: false,
        maximumFractionDigits: 20,
      })
    }
    if (text.includes('.')) {
      text = text.replace(/0+$/, '').replace(/\.$/, '')
    }
    return text || '0'
  } catch (e) {
    console.error(tGlobal('ui.formatters.error.failed_format_prices'), e)
    return n
  }
}

export const genWaitTriggerHtml = (condition, triggerPrice, currentPrice) => {
  const trigP = fmtPrice(triggerPrice)
  const currentValue = Number(currentPrice)
  const curP = Number.isFinite(currentValue) && currentValue > 0 ? fmtPrice(currentPrice) : '--'
  let cond = condition || ''
  if (cond === '>=') cond = '≥'
  if (cond === '<=') cond = '≤'

  return tGlobal('ui.formatters.text.param0_param1_triggers_current_param2', {
    p0: cond,
    p1: trigP,
    p2: curP,
  })
}

export const formatDuration = (hoursStr) => {
  const hours = parseFloat(hoursStr) || 0
  if (hours === 0) return '0h 0m'
  const totalMin = Math.floor(hours * 60)
  const hh = Math.floor(totalMin / 60)
  const mm = Math.round(totalMin % 60)
  return `${hh}h ${mm}min`
}

export const formatMsToTime = (ms) => {
  if (ms < 0) ms = 0
  const s = Math.floor(ms / 1000)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  return `${h}h ${m}min`
}

export const formatStrategyName = (name) => {
  if (name === 'break_even') return 'BE'
  if (name === 'strangle') return 'STRANGLE'
  if (name === 'cond') return 'COND'
  if (name === 'controlprocess') return 'CTRL'
  if (name === 'twbp') return 'TWAP2'
  if (name === 'plan_both_CPM') return 'CPM'
  if (name === 'plan_both_gc') return 'GC'
  if (name === 'limit_in_exchange') return 'LIMIT'
  if (name === 'ladder') return 'LADDER'
  if (name === 'pm_market') return 'LIMIT'
  return name ? name.toUpperCase() : ''
}

export const fmtVal = (p) => {
  if (!p) return '--'
  if (p.strategy_name === 'break_even') {
    return p.amountType === 'U' ? `${p.amount} U` : `${p.amount} ${p.symbol}`
  }
  if (p.strategy_name === 'strangle') {
    const longAmount = fmtQty(p.strangleLongAmount ?? p.amount)
    const shortAmount = fmtQty(p.strangleShortAmount ?? p.amount)
    let unit = tGlobal('ui.formatters.text.unit')
    if (p.symbol) unit = p.symbol.split('/')[0]
    return p.orderMode === 'BY_QUOTE'
      ? `L ${longAmount} U / S ${shortAmount} U`
      : `L ${longAmount} ${unit} / S ${shortAmount} ${unit}`
  }
  const amt = fmtQty(p.amount)
  let unit = tGlobal('ui.formatters.text.unit')
  if (p.symbol) {
    unit = p.symbol.split('/')[0]
  }
  return p.orderMode === 'BY_QUOTE' ? `${amt} U` : `${amt} ${unit}`
}

export const getActionLabel = (p) => {
  if (!p) return '--'
  if (p.strategy_name === 'break_even') {
    if (String(p.marketType || p.market_type || '').trim().toUpperCase() === 'SPOT') {
      return tGlobal('ui.task_list.text.sell')
    }
    if (p.closeSide === 'LONG') return tGlobal('ui.formatters.text.close_position_close_long_position')
    if (p.closeSide === 'SHORT') return tGlobal('ui.formatters.text.close_position_close_short_position')
  }
  if (p.strategy_name === 'strangle') {
    return tGlobal('ui.formatters.text.two_way_breakthrough')
  }
  if (p.strategy_name === 'flip') {
    const fAction = (p.flipAction || p.flip_action || 'OPEN').toUpperCase()
    if (fAction === 'CLOSE') {
      return p.side === 'BUY'
        ? tGlobal('ui.formatters.text.stop_loss_close_long')
        : tGlobal('ui.formatters.text.stop_loss_close')
    }
    return p.side === 'BUY'
      ? tGlobal('ui.formatters.text.open_position_open_long_position')
      : tGlobal('ui.formatters.text.open_position_open_short_position')
  }
  if (p.strategy_name === 'chase' && p.action === 'CLOSE' && p.side === 'BUY') {
    return tGlobal('ui.formatters.text.close_position_close_short_position')
  }
  if (p.strategy_name === 'chase' && p.action === 'CLOSE' && p.side === 'SELL') {
    return tGlobal('ui.formatters.text.close_position_close_long_position')
  }
  if (p.marketType === 'SPOT') {
    return p.side === 'BUY' ? tGlobal('ui.task_list.text.buy') : tGlobal('ui.task_list.text.sell')
  }
  if (p.action === 'OPEN') {
    return p.side === 'BUY'
      ? tGlobal('ui.formatters.text.open_position_open_long_position')
      : tGlobal('ui.formatters.text.open_position_open_short_position')
  }
  return p.side === 'SELL'
    ? tGlobal('ui.formatters.text.close_position_close_long_position')
    : tGlobal('ui.formatters.text.close_position_close_short_position')
}

export const getTaskIntentLabel = (task) => {
  const params = task?.params || {}
  const strategyName = String(task?.strategy_name || params.strategy_name || '').trim()
  const marketType = String(params.marketType || params.market_type || '').trim().toUpperCase()

  if (
    strategyName === 'pm_market' ||
    (strategyName === 'limit_in_exchange' &&
      (marketType === 'PM' || marketType === 'PREDICTION_MARKET'))
  ) {
    const side = String(params.side || '').trim()
    const outcome = String(
      task?.outcome_label_display || params.outcomeSide || params.outcome_side || '',
    ).trim()
    const sideLabel =
      side === 'BUY'
        ? tGlobal('ui.app.text.prediction_markets_side_buy')
        : side === 'SELL'
          ? tGlobal('ui.app.text.prediction_markets_side_sell')
          : side
    return [sideLabel, outcome].filter(Boolean).join('-') || '--'
  }

  return getActionLabel({
    ...params,
    strategy_name: strategyName,
  })
}

export const getModeLabel = (p) => {
  if (!p) return ''
  if (p.strategy_name === 'manual_entry' || p.strategy_name === 'manual_exit') {
    const mt = String(p.maker_taker || p.makerTaker || 'MAKER').toUpperCase()
    return mt === 'TAKER' ? 'Taker' : 'Maker'
  }
  if (p.strategy_name === 'break_even') {
    const map = {
      MARKET_EXCHANGE: tGlobal('strategy.strategy_break_even.label.exchange_direct_market_price_loss'),
      MARKET_EXCHANGE_MARK: tGlobal('strategy.strategy_break_even.label.exchange_direct_market_price_loss_mark'),
      LIMIT_EXCHANGE_PO: tGlobal('strategy.strategy_break_even.label.exchange_limit_loss_po'),
      MARKET_MONITOR: tGlobal('ui.formatters.text.market_monitor'),
      CHASE_MONITOR: tGlobal('ui.formatters.text.chase_monitor'),
      MARKET_NORMAL: tGlobal('ui.formatters.text.market_normal'),
      CHASE_NORMAL: tGlobal('ui.formatters.text.chase_normal'),
    }
    return map[p.executionType] || p.executionType || tGlobal('ui.formatters.text.unknown')
  }
  if (p.strategy_name === 'strangle') {
    const executionType = String(p.strangleExecutionType || '').trim().toUpperCase()
    if (executionType === 'EXCHANGE') return tGlobal('ui.formatters.text.exchange_conditional_order')
    if (executionType === 'LOCAL_MARKET') return tGlobal('ui.formatters.text.local_monitoring_market_price')
    return tGlobal('ui.formatters.text.local_monitoring_order_chasing')
  }
  if (p.strategy_name === 'trail') {
    const executionVenue = String(p.executionVenue || '').toUpperCase()
    if (executionVenue === 'EXCHANGE') return tGlobal('ui.formatters.text.exchange_native_market_price')
  }
  if (p.strategy_name === 'signal') {
    const val = p.orderMode === 'BY_QUOTE' ? `${p.amount} U` : `${p.amount} ${p.symbol}`
    const method =
      p.executionMode === 'MARKET'
        ? tGlobal('ui.formatters.text.market_price')
        : tGlobal('ui.formatters.text.follow_up_order_1s')
    return `${val} ${method}`
  }
  if (p.strategy_name === 'limit_in_exchange') {
    const isPostOnly = p.postOnly === true || String(p.postOnly).toLowerCase() === 'true'
    return isPostOnly
      ? getLimitInExchangePostOnlyLabel(getLimitInExchangeTaskExchangeId(p))
      : tGlobal('ui.formatters.text.ordinary_limit_order')
  }
  if (p.strategy_name === 'chase' && p.executionMode === 'MARKET') {
    return tGlobal('ui.formatters.text.market_price')
  }
  if (p.executionMode === 'MARKET') return tGlobal('ui.formatters.text.market_price')
  return tGlobal('ui.formatters.text.follow_up_order_1s')
}

export const formatPnlDisplay = (pnl) => {
  if (pnl === null || pnl === undefined || isNaN(pnl)) return '0.00'
  const num = Number(pnl)
  const fixed = num.toFixed(2)
  if (num > 0) return `+${fixed}`
  return fixed
}
