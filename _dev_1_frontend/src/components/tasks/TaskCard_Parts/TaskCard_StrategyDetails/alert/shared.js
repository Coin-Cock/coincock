import { formatAlertVolumeTimeframeText } from './timeframe'
import { fmtQty } from '@/components/tasks/taskDisplayFormatters'
import { getProcessStatusLabel } from '@/utils/processStatusLabel'
import { tGlobal } from '@/i18n'
import { formatAlertTriggerLimit } from '@/components/strategies/alert/shared/alertTriggerCount'
import { getAlertCrossingText } from '@/components/strategies/alert/shared/alertConditions'
import { getPmCancelledProgressText } from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_PM.helpers'
import { getBackendI18nPayloadKey } from '@/i18n/backendI18nPayload'

const TASK_TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL'])

const normalizeText = (value) => String(value ?? '').trim()

const EXPIRY_MS_MAP = {
  '1D': 86400 * 1000,
  '1W': 86400 * 7 * 1000,
  '1M': 86400 * 30 * 1000,
}

const ALERT_MODE_LABEL_KEY_MAP = {
  WEBHOOK: 'strategy.strategy_alert.webhook.name',
  RELATIVE_STRENGTH: 'strategy.strategy_alert.relative_strength.name',
  AVERAGE: 'strategy.strategy_alert.label.average_price_window',
  PM_AVERAGE: 'strategy.strategy_alert.label.average_price_window',
  SINGLE: 'strategy.strategy_alert.label.price_single_currency',
  FUNDING: 'strategy.strategy_alert.label.funding_rate_single_currency',
  RSI: 'strategy.strategy_alert.label.rsi_single_currency',
  VOLUME: 'strategy.strategy_alert.label.volume_single_currency',
  VOLUME_VOLATILITY_SINGLE: 'strategy.strategy_alert.label.dramatic_volume_change_single_coin',
  TIMER: 'strategy.strategy_alert.label.countdown',
  SCHEDULED_TIME: 'strategy.strategy_alert.label.specific_time',
  VOLATILITY_SINGLE: 'strategy.strategy_alert.label.dramatic_price_change_single_coin',
  VOLATILITY_FORMULA: 'strategy.strategy_alert.label.drastic_price_changes_multi_coin_formula',
  PM_PRICE: 'ui.app.text.settings_feed_preferences_pm_alert_price_label',
  PM_VOLATILITY: 'ui.app.text.settings_feed_preferences_pm_alert_volatility_label',
  SOCIAL_MEDIA: 'strategy.strategy_alert.label.social_media_monitor',
  PROCESS_STATE: 'strategy.strategy_alert.process_state.name',
  POSITION_QUANTITY: 'strategy.strategy_alert.position_quantity.name',
  COMPOSITE_ARITHMETIC: 'strategy.strategy_alert.label.composite_formula_arithmetic',
  COMPOSITE_LOGIC: 'strategy.strategy_alert.label.composite_formula_logic',
}

const ALERT_PRICE_TYPE_LABEL_KEY_MAP = {
  BEST_BID: 'ui.app.text.prediction_markets_best_bid_label',
  BEST_ASK: 'ui.app.text.prediction_markets_best_ask_label',
  LAST: 'strategy.strategy_alert.text.price_type_last_short',
  MARK: 'strategy.strategy_alert.text.price_type_mark_short',
  INDEX: 'strategy.strategy_alert.text.price_type_index_short',
  MID: 'strategy.strategy_alert.text.price_type_mid_short',
  ORACLE: 'strategy.strategy_alert.text.price_type_oracle_short',
}

const ALERT_COMPOSITE_MODES = new Set(['COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC'])

const normalizePmDisplayText = (value, fallback = '--') => {
  const text = String(value ?? '').trim()
  return text || fallback
}

const getAlertMode = (params) =>
  String(params?.alertMode || params?.alert_mode || 'SINGLE')
    .trim()
    .toUpperCase()

const getAlertMarketType = (params) =>
  String(params?.marketType || params?.market_type || 'FUTURES')
    .trim()
    .toUpperCase()

const getAlertTriggerCount = (task) => {
  const rawValue = Number(task?.realtime_stats?.trigger_count ?? 0)
  return Number.isFinite(rawValue) && rawValue > 0 ? rawValue : 0
}

const getAlertTriggerLimitText = (params) => {
  const mode = getAlertMode(params)
  if (ALERT_COMPOSITE_MODES.has(mode)) return '1'
  return formatAlertTriggerLimit(params)
}

const getAlertKlineTimeframe = (params, mode) => {
  if (mode === 'RSI') return normalizeText(params?.rsiTimeframe)
  if (mode === 'VOLUME' || mode === 'VOLUME_VOLATILITY_SINGLE')
    return normalizeText(params?.volumeTimeframe)
  return ''
}

const getAlertKlineModeText = (params, mode) => {
  const timeframe = getAlertKlineTimeframe(params, mode)
  const modeLabel = getAlertModeLabel(mode)
  const formattedTimeframe =
    mode === 'VOLUME' || mode === 'VOLUME_VOLATILITY_SINGLE'
      ? formatAlertVolumeTimeframeText(timeframe)
      : timeframe
  return formattedTimeframe ? `${modeLabel} ${formattedTimeframe}` : modeLabel
}

const formatAlertFullPrecisionPercent = (value, multiplier = 1) => {
  const numericValue = Number.parseFloat(value)
  if (!Number.isFinite(numericValue)) return '--'
  return `${fmtQty(numericValue * multiplier)}%`
}

const formatAlertRsi = (value) => {
  const numericValue = Number.parseFloat(value)
  if (!Number.isFinite(numericValue)) return '--'
  return Number.parseFloat(numericValue.toFixed(2)).toString()
}

const formatAlertDuration = (ms, { includeSeconds = false } = {}) => {
  const numericValue = Number(ms)
  if (!Number.isFinite(numericValue)) return '--'

  const remainingMs = Math.max(0, numericValue)
  const totalSeconds = Math.floor(remainingMs / 1000)
  const days = Math.floor(totalSeconds / 86400)
  const hours = Math.floor((totalSeconds % 86400) / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = totalSeconds % 60
  const parts = []

  if (days > 0) parts.push(tGlobal('strategy.strategy_alert.text.param0_day', { p0: days }))
  if (hours > 0 || days > 0) {
    parts.push(tGlobal('strategy.strategy_alert.text.when_param0', { p0: hours }))
  }
  if (minutes > 0 || hours > 0 || days > 0 || !includeSeconds) {
    parts.push(tGlobal('strategy.strategy_alert.text.param0_points', { p0: minutes }))
  }
  if (includeSeconds && days <= 0 && hours <= 0) {
    if (minutes <= 0 && seconds > 0) {
      parts.push(tGlobal('strategy.strategy_alert.text.second'))
      parts[parts.length - 1] = `${seconds}${parts[parts.length - 1]}`
    } else if (seconds > 0) {
      parts.push(`${seconds}${tGlobal('strategy.strategy_alert.text.second')}`)
    }
  }

  return parts.join('') || `0${tGlobal('strategy.strategy_alert.text.point')}`
}

const getAlertPairDisplay = (params) => {
  const rawSymbol = normalizeText(params?.symbol)
  let quote = normalizeText(params?.quote_currency || params?.quoteCurrency).toUpperCase()
  if (!rawSymbol) return '--'

  const splitParts = rawSymbol.split('/').filter(Boolean)
  let base = rawSymbol
  if (splitParts.length >= 2) {
    base = normalizeText(splitParts[0]).toUpperCase()
    if (!quote) quote = normalizeText(splitParts[1]).toUpperCase()
  } else if (quote) {
    const upperSymbol = rawSymbol.toUpperCase()
    if (upperSymbol.endsWith(quote) && rawSymbol.length > quote.length) {
      base = rawSymbol.slice(0, rawSymbol.length - quote.length).toUpperCase()
    }
  }

  if (!quote) return base || '--'
  const separator = getAlertMarketType(params) === 'SPOT' ? '/' : '-'
  return `${base || '--'}${separator}${quote}`
}

const getAlertModeLabel = (mode) =>
  tGlobal(ALERT_MODE_LABEL_KEY_MAP[mode] || ALERT_MODE_LABEL_KEY_MAP.SINGLE)

const getAlertPriceTypeText = (params) => {
  const mode = getAlertMode(params)
  if (mode === 'PM_PRICE' || mode === 'PM_AVERAGE' || mode === 'PM_VOLATILITY') {
    const pmPriceType = String(
      params?.pmPriceType ||
        params?.pm_price_type ||
        params?.priceType ||
        params?.price_type ||
        'LAST',
    )
      .trim()
      .toUpperCase()
    if (pmPriceType === 'MID') return tGlobal('strategy.strategy_alert.text.price_type_mid_short')
    if (pmPriceType === 'BEST_BID') return tGlobal('ui.app.text.prediction_markets_best_bid_label')
    if (pmPriceType === 'BEST_ASK') return tGlobal('ui.app.text.prediction_markets_best_ask_label')
    return tGlobal('strategy.strategy_alert.text.price_type_last_short')
  }
  const priceType = String(params?.priceType || params?.price_type || 'LAST')
    .trim()
    .toUpperCase()
  return tGlobal(ALERT_PRICE_TYPE_LABEL_KEY_MAP[priceType] || ALERT_PRICE_TYPE_LABEL_KEY_MAP.LAST)
}

const getAlertConditionText = (condition) => {
  if (condition === '>=') return '≥'
  if (condition === '<=') return '≤'
  return getAlertCrossingText(condition) || String(condition || '--')
}

const getAlertLifetimeValue = (task, nowTs) => {
  const params = task?.params || {}
  if (TASK_TERMINAL_STATUSES.has(String(task?.status || '').toUpperCase())) {
    return tGlobal('ui.task_card.text.ended')
  }

  const expiryKey = normalizeText(params.expiry).toUpperCase()
  if (!expiryKey || expiryKey === 'FOREVER') {
    return tGlobal('strategy.strategy_alert.label.indefinitely')
  }

  const totalMs = EXPIRY_MS_MAP[expiryKey]
  if (expiryKey === 'CUSTOM') {
    const remainingMs = Date.parse(params.expiryTimeISO) - nowTs
    if (!Number.isFinite(remainingMs)) return '--'
    return remainingMs <= 0 ? tGlobal('ui.formatters.text.coming_end') : formatAlertDuration(remainingMs)
  }
  if (!totalMs) return '--'

  const baseTime = new Date(task?.start_time || task?.creation_time || '').getTime()
  if (!Number.isFinite(baseTime)) return '--'

  const remainingMs = baseTime + totalMs - nowTs
  if (remainingMs <= 0) return tGlobal('ui.formatters.text.coming_end')
  return formatAlertDuration(remainingMs)
}

const getAlertCurrentVolatilitySubtext = (task) => {
  const mode = getAlertMode(task?.params)
  if (
    ![
      'VOLATILITY_SINGLE',
      'VOLUME_VOLATILITY_SINGLE',
      'VOLATILITY_FORMULA',
      'PM_VOLATILITY',
    ].includes(mode)
  )
    return ''
  const volatility = getAlertCurrentVolatilityText(task, '')
  return volatility ? `${tGlobal('ui.task_card.text.current_volatility')} ${volatility}` : ''
}

const getAlertCurrentVolatilityText = (task, fallback = '--') => {
  const volatility = Number.parseFloat(task?.realtime_stats?.max_volatility)
  if (!Number.isFinite(volatility)) return fallback
  const isDrop = task?.realtime_stats?.is_drop === true
  const sign = volatility > 0 ? (isDrop ? '-' : '+') : ''
  const suffix = task?.params?.priceVolatilityUnit === 'USD' ? ' USD' : '%'
  return `${sign}${fmtQty(volatility)}${suffix}`
}

const getAlertProgressSubtext = (task) => {
  const pmCancelledProgress = getPmCancelledProgressText(task)
  if (pmCancelledProgress) return pmCancelledProgress

  const progressText = normalizeText(task?.progress)
  const statusText = getProcessStatusLabel(task?.status) || normalizeText(task?.status)
  const progressKey = getBackendI18nPayloadKey(task, 'progress')
  if (
    progressText &&
    progressKey !== 'ui.backend.text.monitoring' &&
    progressText !== tGlobal('ui.backend.text.monitoring')
  ) {
    return progressText
  }
  if (TASK_TERMINAL_STATUSES.has(String(task?.status || '').toUpperCase())) return statusText
  return ''
}

export {
  TASK_TERMINAL_STATUSES,
  normalizeText,
  EXPIRY_MS_MAP,
  ALERT_MODE_LABEL_KEY_MAP,
  ALERT_PRICE_TYPE_LABEL_KEY_MAP,
  ALERT_COMPOSITE_MODES,
  normalizePmDisplayText,
  getAlertMode,
  getAlertMarketType,
  getAlertTriggerCount,
  getAlertTriggerLimitText,
  getAlertKlineTimeframe,
  getAlertKlineModeText,
  formatAlertFullPrecisionPercent,
  formatAlertRsi,
  formatAlertDuration,
  getAlertPairDisplay,
  getAlertModeLabel,
  getAlertPriceTypeText,
  getAlertConditionText,
  getAlertLifetimeValue,
  getAlertCurrentVolatilitySubtext,
  getAlertCurrentVolatilityText,
  getAlertProgressSubtext,
}
