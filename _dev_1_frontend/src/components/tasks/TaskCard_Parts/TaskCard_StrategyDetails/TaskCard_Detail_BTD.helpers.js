import { tGlobal } from '@/i18n'
import {
  fmtPrice,
  getActionLabel,
  genWaitTriggerHtml,
} from '@/components/tasks/taskDisplayFormatters'
import { getProcessStatusLabel } from '@/utils/processStatusLabel'
import { getBTDActionKey } from '@/components/strategies/BTD/BTDTracking'
import {
  buildHighlightedActualTargetQtyLine,
  buildProgressAccentValueHtml,
  buildProgressMissingValueHtml,
  buildProgressHtml,
  buildFilledProgressTitle,
  getTerminalFillTitle,
  getTaskQuantityUnit,
} from './TaskCard_Detail_ProgressCommon.helpers'
import {
  buildPmWaitTriggerHtml,
  formatPmCentsText,
  isPredictionMarketTask,
} from './TaskCard_Detail_PM.helpers'

const text = (key, values) => tGlobal('strategy.strategy_btd.text.' + key, values)
const escapeHtml = (value) =>
  String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
const gold = (value) => buildProgressAccentValueHtml(escapeHtml(value))
const formatPrice = (task, value) => {
  const number = Number(value)
  if (!Number.isFinite(number) || number <= 0) return '--'
  return isPredictionMarketTask(task) ? formatPmCentsText(number, { allowZero: false }) : fmtPrice(number)
}
const getTrackingLabels = (task) => {
  const highest = task.params.side === 'BUY'
  return {
    extreme: tGlobal(
      highest ? 'ui.formatters.text.is_long' : 'ui.formatters.text.lowest_ever_reached',
    ),
    movement: tGlobal(
      highest ? 'ui.formatters.text.is_buy' : 'ui.formatters.text.rise_to',
    ),
  }
}

const getProgressAction = (task, terminal = false) => {
  const isBuy = task.params.side === 'BUY'
  if (isPredictionMarketTask(task)) {
    return tGlobal(isBuy
      ? 'ui.app.text.prediction_markets_side_buy'
      : 'ui.app.text.prediction_markets_side_sell')
  }
  if (task.params.marketType === 'SPOT') {
    return tGlobal(isBuy ? 'ui.task_list.text.buy' : 'ui.task_list.text.sell')
  }
  if (terminal) return getActionLabel(task.params)
  return tGlobal(task.params.action === 'OPEN'
    ? isBuy ? 'ui.formatters.text.is_buy_2' : 'ui.formatters.text.open_short'
    : isBuy ? 'ui.formatters.text.empty_2' : 'ui.formatters.text.is_long_3')
}

const buildTrackingLine = (task, rich = true) => {
  const stats = task.realtime_stats || {}
  const labels = getTrackingLabels(task)
  const price = (value) => rich
    ? `<span style="color:var(--accent-gold)">${formatPrice(task, value)}</span>`
    : formatPrice(task, value)
  return `${labels.extreme} ${price(stats.extreme)} -> ${labels.movement} ${price(stats.trigger)} ${escapeHtml(getProgressAction(task))}`
}

export const getBTDIntentText = (task) =>
  text(
    getBTDActionKey({
      marketType: task.params.marketType,
      side: task.params.side,
      action: task.params.action,
    }),
  )

export const getBTDModeLabel = (task) =>
  tGlobal(
    task.params.executionMethod === 'DYNAMIC'
      ? 'strategy.strategy_btd.text.dynamic_mode_label'
      : task.params.executionMethod === 'CHASE'
      ? 'ui.formatters.text.local_monitoring_order_chasing'
      : 'ui.formatters.text.local_monitoring_market_price',
  )

export const getBTDActivationText = (task) => {
  const params = task.params
  const rsi = params.rsiMode && params.rsiMode !== 'NONE'
  const distance = params.callbackMode === 'DIST'
  const callback = distance
    ? isPredictionMarketTask(task)
      ? formatPmCentsText(params.callbackDistance, { allowZero: false })
      : fmtPrice(params.callbackDistance)
    : fmtPrice(params.callbackRate)
  const unit = distance ? isPredictionMarketTask(task) ? '' : ' USD' : '%'
  const emphasize = (value) => `<span style="color:var(--accent-gold);font-weight:600">${escapeHtml(value)}</span>`
  const label = tGlobal(task.params.side === 'BUY'
    ? 'ui.formatters.text.cb_label'
    : 'ui.formatters.label.cb_label_4')
  const cbText = `(${label}${emphasize(callback)}${unit})`
  if (rsi) {
    return tGlobal('ui.formatters.text.param0_level_rsi_param1_param2', {
      p0: escapeHtml((params.rsiTimeframe || '1m').replace('m', 'min')),
      p1: params.rsiMode === '>=' ? '≥' : '≤',
      p2: params.rsiThreshold,
    }) + ' ' + cbText
  }
  if (Number(params.activationPrice) > 0) {
    return tGlobal('ui.formatters.text.price_param0_param1', {
      p0: tGlobal('ui.formatters.text.reaches'),
      p1: emphasize(formatPrice(task, params.activationPrice)),
    }) + ' ' + cbText
  }
  return tGlobal('ui.formatters.text.activate_param0_immediately_placing_order', { p0: cbText })
}

export const getBTDWaitingText = (task) => {
  const params = task.params
  const stats = task.realtime_stats || {}
  if (params.rsiMode && params.rsiMode !== 'NONE' && stats.rsi != null) {
    return tGlobal('ui.formatters.text.param0_param1_param2_triggers_current_param3_param4', {
      p0: `RSI(${escapeHtml((params.rsiTimeframe || '1m').replace('m', 'min'))})`,
      p1: params.rsiMode === '>=' ? '≥' : '≤',
      p2: params.rsiThreshold,
      p4: Number(stats.rsi).toFixed(2),
    })
  }
  if ((!params.rsiMode || params.rsiMode === 'NONE') && Number(params.activationPrice) > 0) {
    const render = isPredictionMarketTask(task) ? buildPmWaitTriggerHtml : genWaitTriggerHtml
    return render(params.side === 'BUY' ? '>' : '<', params.activationPrice, stats.current)
  }
  return tGlobal('ui.formatters.progress.waiting_for_activation')
}

export const getBTDRunningText = (task) => {
  const stats = task.realtime_stats || {}
  if (task.params.executionMethod === 'DYNAMIC') {
    return text(stats.active_order_id ? 'card_dynamic_open' : 'card_dynamic_waiting', {
      tracking: buildTrackingLine(task),
      orderPrice: `<span style="color:var(--accent-gold)">${formatPrice(task, stats.limit_price)}</span>`,
    })
  }
  return buildTrackingLine(task)
}

export const getBTDStaticText = (task) => {
  const stats = task.realtime_stats || {}
  if (['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'].includes(task.status)) {
    const unit = isPredictionMarketTask(task)
      ? tGlobal('ui.app.text.settings_position_data_pm_quantity_label')
      : getTaskQuantityUnit(task)
    return buildProgressHtml(
      buildFilledProgressTitle(
        getTerminalFillTitle(task.status),
        stats.avg_price,
        stats.filled_qty,
      ),
      tGlobal(task.params.side === 'BUY'
        ? 'ui.task_card.text.progress_line_actual_avg_price_param0_highest_param1_target_fall_to_param2_action_param3'
        : 'ui.task_card.text.progress_line_actual_avg_price_param0_lowest_param1_target_rise_to_param2_action_param3', {
        p0: gold(formatPrice(task, stats.avg_price)),
        p1: buildProgressMissingValueHtml(formatPrice(task, stats.extreme)),
        p2: buildProgressMissingValueHtml(formatPrice(task, stats.trigger)),
        p3: escapeHtml(getProgressAction(task, true)),
      }),
      buildHighlightedActualTargetQtyLine(stats.filled_qty, stats.target_qty, escapeHtml(unit)),
    )
  }
  if (task.params.marketType === 'SPOT' && Number(stats.extreme) > 0 && Number(stats.trigger) > 0) {
    return buildTrackingLine(task, false)
  }
  const raw = String(task.progress || getProcessStatusLabel(task.status) || '--').trim()
  const label = String(tGlobal('ui.task_card.text.schedule')).trim()
  return escapeHtml(label && raw.startsWith(label) ? raw.slice(label.length).trim() : raw)
}
