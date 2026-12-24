import { tGlobal } from '@/i18n'
import {
  fmtPrice,
  getActionLabel,
  genWaitTriggerHtml,
} from '@/components/tasks/taskDisplayFormatters'
import { getProcessStatusLabel } from '@/utils/processStatusLabel'
import {
  buildHighlightedActualTargetQtyLine,
  buildProgressHtml,
  buildFilledProgressTitle,
  getTerminalFillTitle,
  buildProgressAccentValueHtml,
  buildProgressMissingValueHtml,
  formatProgressPrice,
  getTaskQuantityUnit,
  escapeProgressText,
  readPositiveProgressValue,
} from './TaskCard_Detail_ProgressCommon.helpers'
import {
  buildPmWaitTriggerHtml,
  formatPmCentsText,
} from './TaskCard_Detail_PM.helpers'

const getTrailCurrentPrice = (stats = {}) => {
  const current = parseFloat(stats.current ?? stats.current_price ?? stats.currentPrice)
  if (Number.isFinite(current) && current > 0) return current
  const extreme = parseFloat(stats.extreme)
  return Number.isFinite(extreme) && extreme > 0 ? extreme : null
}

const inferTrailIntent = (params = {}) => {
  const rawIntent = String(params.intent || '')
    .trim()
    .toUpperCase()
  if (['DIP', 'PEAK', 'CHASE_UP', 'CHASE_DOWN'].includes(rawIntent)) return rawIntent

  const side = String(params.side || '')
    .trim()
    .toUpperCase()
  const rsiMode = String(params.rsiMode || 'NONE')
    .trim()
    .toUpperCase()
  const activation = parseFloat(params.activationPrice || 0)

  if (rsiMode !== 'NONE') {
    if (side === 'BUY') return rsiMode === '<=' ? 'DIP' : 'CHASE_UP'
    return rsiMode === '>=' ? 'PEAK' : 'CHASE_DOWN'
  }

  if (!Number.isFinite(activation) || activation <= 0) {
    return side === 'BUY' ? 'CHASE_UP' : 'CHASE_DOWN'
  }

  return side === 'BUY' ? 'DIP' : 'PEAK'
}

const isTrailRiseTrigger = (params = {}) => {
  const inferredIntent = inferTrailIntent(params)
  return inferredIntent === 'PEAK' || inferredIntent === 'CHASE_UP'
}

const stripLeadingProgressLabel = (rawText) => {
  const text = String(rawText ?? '').trim()
  if (!text) return ''

  const scheduleLabel = String(tGlobal('ui.task_card.text.schedule') || '').trim()
  if (scheduleLabel && text.startsWith(scheduleLabel)) {
    return text.slice(scheduleLabel.length).trim()
  }

  return text.replace(/^(进度|Progress)\s*[:：]\s*/i, '').trim()
}

const isTrailSpotMarket = (taskOrParams = {}) => {
  const params = taskOrParams.params || taskOrParams
  return String(params.marketType || params.market_type || '')
    .trim()
    .toUpperCase() === 'SPOT'
}

const isPredictionMarketTrailTask = (task = {}) => {
  const params = task.params || {}
  const marketType = String(params.marketType || params.market_type || '')
    .trim()
    .toUpperCase()
  return marketType === 'PM' || marketType === 'PREDICTION_MARKET'
}

const isTrailExchangeNative = (task = {}) =>
  String(task?.params?.executionVenue || task?.params?.execution_venue || task?.executionVenue || '')
    .trim()
    .toUpperCase() === 'EXCHANGE'

const normalizeTrailCallbackMode = (rawMode) =>
  String(rawMode || 'PCT').trim().toUpperCase() === 'DIST' ? 'DIST' : 'PCT'

const readPositiveNumber = (...values) => {
  for (const value of values) {
    const num = Number(value)
    if (Number.isFinite(num) && num > 0) return num
  }
  return 0
}

const getTrailFilledQty = (stats = {}) =>
  readPositiveProgressValue(stats.filled_qty, stats.real_filled)

const getTrailTargetQty = (stats = {}) =>
  readPositiveProgressValue(stats.target_qty, stats.target_shares, stats.bybit_close_full_qty)

const getTrailQuantityUnit = (task) =>
  isPredictionMarketTrailTask(task)
    ? tGlobal('ui.app.text.settings_position_data_pm_quantity_label')
    : getTaskQuantityUnit(task)

const formatTrailProgressPrice = (task, value) =>
  isPredictionMarketTrailTask(task)
    ? formatPmCentsText(value, { allowZero: false })
    : formatProgressPrice(value)

const buildTrailActualTrackingLine = (task, stats = {}) => {
  const side = String(task?.params?.side || task?.side || '')
    .trim()
    .toUpperCase()
  const actualPrice = readPositiveProgressValue(stats.filled_price, stats.avg_price)
  const extremePrice = readPositiveProgressValue(stats.extreme, stats.extreme_price)
  const targetPrice = readPositiveProgressValue(stats.trigger, stats.trigger_price)
  const extremeNumeric = Number(extremePrice)
  const targetNumeric = Number(targetPrice)
  const isRiseToTarget =
    Number.isFinite(extremeNumeric) && Number.isFinite(targetNumeric)
      ? targetNumeric >= extremeNumeric
      : side === 'BUY'
  const actionLabel = isPredictionMarketTrailTask(task)
    ? side === 'SELL'
      ? tGlobal('ui.app.text.prediction_markets_side_sell')
      : tGlobal('ui.app.text.prediction_markets_side_buy')
    : getActionLabel(task?.params || {})
  const key =
    isRiseToTarget
      ? 'ui.task_card.text.progress_line_actual_avg_price_param0_lowest_param1_target_rise_to_param2_action_param3'
      : 'ui.task_card.text.progress_line_actual_avg_price_param0_highest_param1_target_fall_to_param2_action_param3'
  return tGlobal(key, {
    p0: buildProgressAccentValueHtml(formatTrailProgressPrice(task, actualPrice)),
    p1: buildProgressMissingValueHtml(formatTrailProgressPrice(task, extremePrice)),
    p2: buildProgressMissingValueHtml(formatTrailProgressPrice(task, targetPrice)),
    p3: actionLabel,
  })
}

const getTrailStatusWarning = (task) => {
  const stats = task?.realtime_stats || {}
  const issue = stats.trail_status_issue
  if (!issue) return ''
  const key = {
    AUTH: 'progress_trail_query_auth',
    CHILD: 'progress_trail_query_child',
    UNRECOGNIZED: 'progress_trail_query_unknown',
    CANCEL_UNCONFIRMED: 'progress_trail_cancel_unconfirmed',
  }[issue] || 'progress_trail_query_retry'
  const ids = [stats.order_id, stats.trail_child_order_id].filter(Boolean).map(escapeProgressText)
  return tGlobal('ui.task_card.text.' + key, { orders: ids.join(' / ') || '--' })
}

const getTrailExchangeProgressText = (task) => {
  const warning = getTrailStatusWarning(task)
  if (warning) return warning
  const status = String(task?.status || '').trim().toUpperCase()
  const phase = String(task?.realtime_stats?.progress_phase || '')
    .trim()
    .toUpperCase()
  if (phase === 'EXCHANGE_SUBMITTING') return tGlobal('ui.task_card.text.progress_trail_exchange_submitting')
  if (phase === 'EXCHANGE_FILLED') return tGlobal('ui.task_card.text.progress_trail_exchange_filled')
  if (phase === 'EXCHANGE_FILLED_PARTIAL') return tGlobal('ui.task_card.text.progress_trail_exchange_filled')
  if (phase === 'EXCHANGE_CANCELLED_PARTIAL')
    return tGlobal('ui.task_card.text.progress_trail_exchange_cancelled_partial')
  if (phase === 'EXCHANGE_CANCELLED') return tGlobal('ui.task_card.text.progress_trail_exchange_cancelled')
  if (phase === 'EXCHANGE_FAILED_PARTIAL')
    return tGlobal('ui.task_card.text.progress_trail_exchange_failed_partial')
  if (phase === 'EXCHANGE_CANCEL_REQUEST_PARTIAL')
    return tGlobal('ui.task_card.text.progress_trail_exchange_cancel_request_partial')
  if (phase === 'EXCHANGE_CANCEL_REQUESTED')
    return tGlobal('ui.task_card.text.progress_trail_exchange_cancel_requested')
  if (status === 'FAILED') return tGlobal('ui.task_card.text.progress_trail_exchange_failed')
  if (status === 'CANCELLED') return tGlobal('ui.task_card.text.progress_trail_exchange_cancel_requested')
  const pendingProgressKey = task?.realtime_stats?.native_pending_progress_key
  if (status === 'RUNNING' && getTrailFilledQty(task?.realtime_stats || {}) <= 0 && pendingProgressKey) {
    return tGlobal(pendingProgressKey)
  }
  return tGlobal('ui.task_card.text.progress_trail_exchange_pending')
}

const buildTrailTerminalText = (task) => {
  const status = String(task?.status || '').trim().toUpperCase()
  const stats = task?.realtime_stats || {}
  const filledQty = getTrailFilledQty(stats)
  if (!['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'].includes(status)) return ''
  return buildProgressHtml(
    buildFilledProgressTitle(
      getTerminalFillTitle(status),
    readPositiveProgressValue(stats.filled_price, stats.avg_price),
      filledQty,
    ),
    buildTrailActualTrackingLine(task, stats),
    buildHighlightedActualTargetQtyLine(filledQty, getTrailTargetQty(stats), getTrailQuantityUnit(task)),
  )
}

const buildTrailSpotProgressText = (t, { rich = false } = {}) => {
  const stats = t?.realtime_stats
  if (!stats) return ''

  const side = String(t?.params?.side || '')
    .trim()
    .toUpperCase()
  const isBuy = side === 'BUY'
  const isSell = side === 'SELL'
  if (!isBuy && !isSell) return ''

  const extreme = parseFloat(stats.extreme)
  const trigger = parseFloat(stats.trigger ?? stats.filled_price ?? stats.avg_price)
  if (!Number.isFinite(extreme) || extreme <= 0 || !Number.isFinite(trigger) || trigger <= 0) {
    return ''
  }

  const extremeLabel = isBuy
    ? tGlobal('ui.formatters.text.lowest_ever_reached')
    : tGlobal('ui.formatters.text.is_long')
  const dirLabel = isBuy
    ? tGlobal('ui.formatters.text.rise_to')
    : tGlobal('ui.formatters.text.is_buy')
  const actionLabel = isBuy
    ? tGlobal('ui.task_list.text.buy')
    : tGlobal('ui.task_list.text.sell')
  const extText = fmtPrice(extreme)
  const trigText = fmtPrice(trigger)
  const extP = rich ? `<span style="color:var(--accent-gold)">${extText}</span>` : extText
  const trigP = rich ? `<span style="color:var(--accent-gold)">${trigText}</span>` : trigText

  return `${extremeLabel} ${extP} -> ${dirLabel} ${trigP} ${actionLabel}`
}

export const getTrailActivationText = (t) => {
  const p = t.params

  let intent = inferTrailIntent(p)

  const s = t.realtime_stats || {}
  const isPmTrail = isPredictionMarketTrailTask(t)
  const act = parseFloat(p.activationPrice || 0)
  const hasActivation = Number.isFinite(act) && act > 0
  const isPriceMode = !p.rsiMode || p.rsiMode === 'NONE'
  const executionVenue = String(p.executionVenue || '').trim().toUpperCase()
  const exchangeIdText = String(p.exchange || p.exchangeId || p.exchange_id || t.exchange || '')
    .trim()
    .toLowerCase()
  const exchangeHint = `${exchangeIdText}|${p.account_desc || ''}|${t.account || ''}`.toLowerCase()
  const marketType = String(p.marketType || p.market_type || '').trim().toUpperCase()
  const isBybitExchangeTrail =
    executionVenue === 'EXCHANGE' && (exchangeIdText === 'bybit' || exchangeHint.includes('bybit'))
  const isOkxExchangeTrail =
    executionVenue === 'EXCHANGE' && (exchangeIdText === 'okx' || exchangeHint.includes('okx'))
  const isGateExchangeTrail =
    executionVenue === 'EXCHANGE' &&
    (['gateio', 'gate'].includes(exchangeIdText) ||
      exchangeHint.includes('gateio') ||
      exchangeHint.includes('gate'))
  const isBitgetExchangeTrail =
    executionVenue === 'EXCHANGE' && (exchangeIdText === 'bitget' || exchangeHint.includes('bitget'))
  const isBinanceExchangeTrail =
    executionVenue === 'EXCHANGE' &&
    (['binance', 'bn'].includes(exchangeIdText) ||
      exchangeHint.includes('binance') ||
      exchangeHint.includes('币安'))
  const isRelaxedDirectionExchange =
    executionVenue === 'EXCHANGE' &&
    (isOkxExchangeTrail || isBitgetExchangeTrail || isGateExchangeTrail ||
      ['hyperliquid', 'hl'].includes(exchangeIdText) || exchangeHint.includes('hyperliquid'))
  const suppressImmediateByVenue = isRelaxedDirectionExchange && hasActivation

  let cbLabel = tGlobal('ui.formatters.label.cb_label')
  if (intent === 'CHASE_UP') cbLabel = tGlobal('ui.formatters.label.cb_label_2')
  else if (intent === 'CHASE_DOWN') cbLabel = tGlobal('ui.formatters.label.cb_label_3')
  else if (intent === 'DIP') cbLabel = tGlobal('ui.formatters.label.cb_label_4')
  else if (intent === 'PEAK') cbLabel = tGlobal('ui.formatters.text.cb_label')

  const callbackMode = normalizeTrailCallbackMode(p.callbackMode)
  const trailRateDigits = isBybitExchangeTrail || (isBinanceExchangeTrail && marketType === 'SPOT') ? 1 : 2
  const trailRateStep = trailRateDigits === 1 ? 0.1 : 0.01
  const normalizeTrailRate = (rate) => {
    const r = Number(rate)
    if (!Number.isFinite(r) || r <= 0) return 0
    const normalized = Math.max(trailRateStep, Math.round(r / trailRateStep) * trailRateStep)
    return parseFloat(normalized.toFixed(trailRateDigits))
  }

  const emphasizeNum = (text) =>
    `<span style="color:var(--accent-gold);font-weight:600">${text}</span>`

  const formatCallbackValue = (mode, value, { fixedRate = false } = {}) => {
    const normalizedMode = normalizeTrailCallbackMode(mode)
    const numericValue = Number(value)
    if (normalizedMode === 'DIST') {
      return {
        text: isPmTrail
          ? formatPmCentsText(Number.isFinite(numericValue) ? numericValue : 0, {
              allowZero: false,
            })
          : fmtPrice(Number.isFinite(numericValue) ? numericValue : 0),
        unit: isPmTrail ? '' : ' USD',
      }
    }
    return {
      text:
        fixedRate && Number.isFinite(numericValue)
          ? numericValue.toFixed(trailRateDigits)
          : fmtPrice(Number.isFinite(numericValue) ? numericValue : 0),
      unit: '%',
    }
  }

  const originalCallbackValue = readPositiveNumber(
    callbackMode === 'DIST' ? p.callbackDistance : p.callbackRate,
  )
  const originalCallback = formatCallbackValue(callbackMode, originalCallbackValue)

  const buildExchangeActualCallbackSubtext = () => {
    if (executionVenue !== 'EXCHANGE') return ''

    const rawActualMode =
      s.exchange_callback_mode ??
      s.exchangeCallbackMode ??
      p.exchange_callback_mode ??
      p.exchangeCallbackMode
    let actualMode = rawActualMode ? normalizeTrailCallbackMode(rawActualMode) : ''
    let actualValue =
      actualMode === 'DIST'
        ? readPositiveNumber(
            s.exchange_callback_distance,
            s.exchangeCallbackDistance,
            p.exchange_callback_distance,
            p.exchangeCallbackDistance,
          )
        : actualMode === 'PCT'
          ? readPositiveNumber(
              s.exchange_callback_rate_pct,
              s.exchangeCallbackRatePct,
              p.exchange_callback_rate_pct,
              p.exchangeCallbackRatePct,
            )
          : 0

    if (!actualMode && callbackMode === 'DIST' && (isBinanceExchangeTrail || isBitgetExchangeTrail)) {
      actualMode = 'PCT'
      actualValue = readPositiveNumber(
        s.exchange_callback_rate_pct,
        s.exchangeCallbackRatePct,
        p.exchange_callback_rate_pct,
        p.exchangeCallbackRatePct,
      )
      if (actualValue <= 0 && originalCallbackValue > 0 && act > 0) {
        actualValue = normalizeTrailRate((originalCallbackValue / act) * 100)
      }
    } else if (!actualMode && callbackMode === 'PCT' && isBybitExchangeTrail) {
      actualMode = 'DIST'
      actualValue = readPositiveNumber(
        s.exchange_callback_distance,
        s.exchangeCallbackDistance,
        p.exchange_callback_distance,
        p.exchangeCallbackDistance,
      )
      if (actualValue <= 0 && originalCallbackValue > 0 && act > 0) {
        actualValue = act * (normalizeTrailRate(originalCallbackValue) / 100)
      }
    }

    if (!actualMode || actualMode === callbackMode || actualValue <= 0) return ''
    const actualCallback = formatCallbackValue(actualMode, actualValue, { fixedRate: true })
    const actualText = `${actualCallback.text}${actualCallback.unit}`
    const label = tGlobal('ui.task_card.text.exchange_actual_callback_param0', { p0: actualText })
    return `<span class="task-subtext" style="display:inline-block;margin-left:6px;vertical-align:middle">${label}</span>`
  }

  const cbText = `(${cbLabel}${emphasizeNum(originalCallback.text)}${originalCallback.unit})${buildExchangeActualCallbackSubtext()}`

  const isChase = intent.startsWith('CHASE')
  const shouldUseImmediateText =
    isPriceMode &&
    (executionVenue === 'EXCHANGE' ? isChase && !suppressImmediateByVenue : !hasActivation)
  if (shouldUseImmediateText) {
    return tGlobal('ui.formatters.text.activate_param0_immediately_placing_order', { p0: cbText })
  }

  const parts = []
  if (!isPriceMode) {
    const tf = (p.rsiTimeframe || '1m').replace('m', 'min')
    const symbol = p.rsiMode === '>=' ? '≥' : '≤'
    parts.push(
      tGlobal('ui.formatters.text.param0_level_rsi_param1_param2', {
        p0: tf,
        p1: symbol,
        p2: p.rsiThreshold,
      }),
    )
  } else if (parseFloat(p.activationPrice) > 0) {
    parts.push(
      tGlobal('ui.formatters.text.price_param0_param1', {
        p0: tGlobal('ui.formatters.text.reaches'),
        p1: emphasizeNum(formatTrailProgressPrice(t, p.activationPrice)),
      }),
    )
  }

  return parts.join(tGlobal('ui.formatters.text.or')) + ' ' + cbText
}

export const getTrailWaitingText = (t) => {
  const warning = getTrailStatusWarning(t)
  if (warning) return warning
  if (t?.status === 'EX_WAITING') return tGlobal('ui.formatters.text.ex_waiting')
  const executionVenue = String(t?.params?.executionVenue || '').toUpperCase()
  if (executionVenue === 'EXCHANGE') {
    return getTrailExchangeProgressText(t)
  }

  const s = t.realtime_stats
  if (!s) return t.progress || tGlobal('ui.formatters.progress.waiting_for_activation')

  const p = t.params
  const activationPrice = parseFloat(p.activationPrice) || 0
  const rsiMode = p.rsiMode && p.rsiMode !== 'NONE'

  if (activationPrice > 0 && !rsiMode) {
    const current = getTrailCurrentPrice(s)
    const cond = isTrailRiseTrigger(p) ? '≥' : '≤'
    return isPredictionMarketTrailTask(t)
      ? buildPmWaitTriggerHtml(cond, activationPrice, current)
      : genWaitTriggerHtml(cond, activationPrice, current)
  }

  if (rsiMode && s.rsi !== undefined) {
    const tf = (p.rsiTimeframe || '1m').replace('m', 'min')
    const rsiLabel = `RSI(${tf})`
    const op = p.rsiMode === '>=' ? '≥' : '≤'
    const thresh = p.rsiThreshold || 0
    const cur = parseFloat(s.rsi).toFixed(2)

    return tGlobal('ui.formatters.text.param0_param1_param2_triggers_current_param3_param4', {
      p0: rsiLabel,
      p1: op,
      p2: thresh,
      p4: cur,
    })
  }
}

export const getTrailStaticText = (t) => {
  if (!t) return '--'

  const warning = getTrailStatusWarning(t)
  if (warning) return warning
  const terminalText = buildTrailTerminalText(t)
  if (terminalText) return terminalText
  if (isTrailExchangeNative(t)) return getTrailExchangeProgressText(t)
  if (isTrailSpotMarket(t)) {
    const spotText = buildTrailSpotProgressText(t, { rich: false })
    if (spotText) return spotText
  }
  const raw = t.progress || getProcessStatusLabel(t.status) || '--'
  const cleaned = stripLeadingProgressLabel(raw)
  return cleaned || '--'
}

export const getTrailRunningText = (t) => {
  const executionVenue = String(t?.params?.executionVenue || '').toUpperCase()
  if (executionVenue === 'EXCHANGE') {
    return getTrailExchangeProgressText(t)
  }

  if (isTrailSpotMarket(t)) {
    const spotText = buildTrailSpotProgressText(t, { rich: true })
    if (spotText) return spotText
  }

  const stats = t.realtime_stats
  if (!stats) return t.progress
  const side = t.params?.side
  const action = t.params?.action
  const extreme = stats.extreme
  const trigger = stats.trigger
  const isBuy = side === 'BUY'

  const extremeLabel = isBuy
    ? tGlobal('ui.formatters.text.lowest_ever_reached')
    : tGlobal('ui.formatters.text.is_long')
  const dirLabel = isBuy
    ? tGlobal('ui.formatters.text.rise_to')
    : tGlobal('ui.formatters.text.is_buy')
  let actionLabel = ''
  if (action === 'OPEN')
    actionLabel = isBuy
      ? tGlobal('ui.formatters.text.is_buy_2')
      : tGlobal('ui.formatters.text.open_short')
  else
    actionLabel = isBuy
      ? tGlobal('ui.formatters.text.empty_2')
      : tGlobal('ui.formatters.text.is_long_3')

  const extP = `<span style="color:var(--accent-gold)">${formatTrailProgressPrice(t, extreme)}</span>`
  const trigP = `<span style="color:var(--accent-gold)">${formatTrailProgressPrice(t, trigger)}</span>`

  return `${extremeLabel} ${extP} -> ${dirLabel} ${trigP} ${actionLabel}`
}
