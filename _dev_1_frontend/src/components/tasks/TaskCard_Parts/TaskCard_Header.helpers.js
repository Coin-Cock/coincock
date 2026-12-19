import { tGlobal } from '@/i18n'
import { getCardProfile } from './TaskCard_StrategyDetails/alert/registry'
import { getAlertCrossingText } from '@/components/strategies/alert/shared/alertConditions'
import { fmtPrice, fmtQty } from '@/components/tasks/taskDisplayFormatters'
import { formatAlertCompactVolumeAuto } from '@/components/strategies/shared/alertVolumeCompact'
import {
  getAppTimeZoneOffsetLabel,
  getDateTimePartsInAppTimeZone,
} from '@/utils/appDateTime'
import { getDisplayRecordId } from '@/utils/recordId'
import {
  formatPolymarketCentsText,
} from '@/components/predictionMarkets/polymarketLinkUtils'
import {
  SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM,
  SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER,
} from '@/constants/socialMediaPlatformDisplayNames'
import { getPmTaskMarketDisplay } from './TaskCard_StrategyDetails/TaskCard_Detail_PM.helpers'

const ALERT_SINGLE_PAIR_DISPLAY_MODES = new Set([
  'SINGLE', 'AVERAGE',
  'PM_PRICE',
  'PM_VOLATILITY',
  'FUNDING',
  'RSI',
  'VOLUME',
  'VOLUME_VOLATILITY_SINGLE',
  'VOLATILITY_SINGLE',
])

const normalizeAlertText = (value) => String(value ?? '').trim()
const getAlertScheduledTimeMode = (params) =>
  normalizeAlertText(params?.scheduledTimeMode || params?.scheduled_time_mode || 'ONCE').toUpperCase()
const getAlertScheduledHeaderText = (params) => {
  const mode = getAlertScheduledTimeMode(params)
  if (mode === 'DAILY_TIME') {
    const hour = String(Number.parseInt(params?.scheduledHour || params?.scheduled_hour || 0, 10)).padStart(2, '0')
    const minute = String(Number.parseInt(params?.scheduledMinute || params?.scheduled_minute || 0, 10)).padStart(2, '0')
    return tGlobal('strategy.strategy_alert.text.scheduled_time_daily_preview', { p0: hour, p1: minute })
  }
  if (mode === 'HOURLY_MINUTE') {
    const minute = String(Number.parseInt(params?.scheduledMinute || params?.scheduled_minute || 0, 10))
    return tGlobal('strategy.strategy_alert.text.scheduled_time_hourly_preview', { p0: minute })
  }
  if (mode === 'MONTHLY_DAY_TIME') {
    const day = String(Number.parseInt(params?.scheduledDay || params?.scheduled_day || 0, 10))
    const hour = String(Number.parseInt(params?.scheduledHour || params?.scheduled_hour || 0, 10)).padStart(2, '0')
    const minute = String(Number.parseInt(params?.scheduledMinute || params?.scheduled_minute || 0, 10)).padStart(2, '0')
    return tGlobal('strategy.strategy_alert.text.scheduled_time_monthly_preview', { p0: day, p1: hour, p2: minute })
  }
  if (mode === 'YEARLY_DATE_TIME') {
    const month = String(Number.parseInt(params?.scheduledMonth || params?.scheduled_month || 0, 10))
    const day = String(Number.parseInt(params?.scheduledDay || params?.scheduled_day || 0, 10))
    const hour = String(Number.parseInt(params?.scheduledHour || params?.scheduled_hour || 0, 10)).padStart(2, '0')
    const minute = String(Number.parseInt(params?.scheduledMinute || params?.scheduled_minute || 0, 10)).padStart(2, '0')
    return tGlobal('strategy.strategy_alert.text.scheduled_time_yearly_preview', { p0: month, p1: day, p2: hour, p3: minute })
  }
  return ''
}
const normalizePmDisplayText = (value, fallback = '--') => {
  const text = String(value ?? '').trim()
  return text || fallback
}

const getAlertSocialMediaPlatformText = (params) => {
  const platform = normalizeAlertText(params?.socialMediaPlatform || params?.social_media_platform)
    .toUpperCase()
  if (platform === 'TELEGRAM') return SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM
  if (platform === 'TWITTER') return SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER
  if (platform === 'DISCORD') return tGlobal('strategy.strategy_alert.text.social_media_platform_discord')
  return platform || '--'
}

const getAlertSocialMediaTaskText = (params) =>
  normalizeAlertText(params?.telegramMonitorTaskLabel || params?.telegram_monitor_task_label) ||
  normalizeAlertText(params?.twitterMonitorTaskLabel || params?.twitter_monitor_task_label) ||
  normalizeAlertText(params?.discordMonitorTaskLabel || params?.discord_monitor_task_label) ||
  normalizeAlertText(params?.monitorTaskLabel || params?.monitor_task_label) ||
  normalizeAlertText(params?.telegramMonitorTaskId || params?.telegram_monitor_task_id) ||
  normalizeAlertText(params?.twitterMonitorTaskId || params?.twitter_monitor_task_id) ||
  normalizeAlertText(params?.discordMonitorTaskId || params?.discord_monitor_task_id) ||
  normalizeAlertText(params?.monitorTaskId || params?.monitor_task_id) ||
  '--'

const getAlertSocialMediaMonitorTriggerCount = (task) => {
  const rawValue =
    task?.realtime_stats?.telegram_trigger_count ??
    task?.realtime_stats?.twitter_trigger_count ??
    task?.realtime_stats?.discord_trigger_count ??
    task?.realtime_stats?.current ??
    task?.realtime_stats?.telegram_last_seen_trigger_count ??
    task?.realtime_stats?.twitter_last_seen_trigger_count ??
    task?.realtime_stats?.discord_last_seen_trigger_count ??
    0
  const numericValue = Number(rawValue)
  return Number.isFinite(numericValue) && numericValue > 0 ? Math.floor(numericValue) : 0
}

const createAlertSegment = (text, className = '') => ({
  text: String(text ?? ''),
  className: String(className || '').trim(),
})

const concatAlertSegments = (...groups) =>
  groups
    .flat()
    .filter((segment) => segment && String(segment.text ?? '') !== '')

const alertSegmentsToText = (segments) =>
  concatAlertSegments(segments)
    .map((segment) => segment.text)
    .join('')

const getAlertMarketType = (params) =>
  String(params?.marketType || params?.market_type || 'FUTURES')
    .trim()
    .toUpperCase()

const getAlertMarketTypeText = (marketType) =>
  marketType === 'SPOT' ? tGlobal('ui.task_card.text.spot') : tGlobal('ui.task_card.text.futures')

const getAlertPriceTypeText = (params) => {
  const priceType = String(params?.priceType || params?.price_type || 'LAST')
    .trim()
    .toUpperCase()
  const keyMap = {
    LAST: 'strategy.strategy_alert.label.price_type_last',
    MARK: 'strategy.strategy_alert.label.price_type_mark',
    INDEX: 'strategy.strategy_alert.label.price_type_index',
    MID: 'strategy.strategy_alert.label.price_type_mid',
    ORACLE: 'strategy.strategy_alert.label.price_type_oracle',
  }
  return tGlobal(keyMap[priceType] || keyMap.LAST)
}

const getPmAlertPriceTypeText = (params) => {
  const priceType = String(
    params?.pmPriceType || params?.pm_price_type || params?.priceType || params?.price_type || 'LAST',
  )
    .trim()
    .toUpperCase()
  if (priceType === 'MID') return tGlobal('strategy.strategy_alert.text.price_type_mid_short')
  if (priceType === 'BEST_BID') return tGlobal('ui.app.text.prediction_markets_best_bid_label')
  if (priceType === 'BEST_ASK') return tGlobal('ui.app.text.prediction_markets_best_ask_label')
  return tGlobal('strategy.strategy_alert.text.price_type_last_short')
}

const getAlertPairParts = (params) => {
  const rawSymbol = normalizeAlertText(params?.symbol)
  let quote = normalizeAlertText(params?.quote_currency || params?.quoteCurrency).toUpperCase()
  if (!rawSymbol) return { rawSymbol: '', base: '', quote }

  const splitParts = rawSymbol.split('/').filter(Boolean)
  let base = ''
  if (splitParts.length >= 2) {
    base = normalizeAlertText(splitParts[0]).toUpperCase()
    if (!quote) quote = normalizeAlertText(splitParts[1]).toUpperCase()
  } else if (quote) {
    const symbolUpper = rawSymbol.toUpperCase()
    if (symbolUpper.endsWith(quote) && rawSymbol.length > quote.length) {
      base = normalizeAlertText(rawSymbol.slice(0, rawSymbol.length - quote.length)).toUpperCase()
    }
  }

  return { rawSymbol, base, quote }
}

const getAlertExplicitVolumeUnitText = (params) => {
  const volumeUnit = String(params?.volumeUnit || params?.volume_unit || 'BASE')
    .trim()
    .toUpperCase()
  const { base, quote } = getAlertPairParts(params)
  if (volumeUnit === 'BASE') return base || tGlobal('strategy.strategy_alert.label.volume_unit_coin')
  if (volumeUnit === 'QUOTE') return quote || tGlobal('strategy.strategy_alert.label.volume_unit_u')
  return 'cont.'
}

const isAlertQuoteVolumeUnit = (params) =>
  String(params?.volumeUnit || params?.volume_unit || 'BASE')
    .trim()
    .toUpperCase() === 'QUOTE'

const formatAlertHeaderVolumeValue = (params, value, fallback = '...') => {
  const numericValue = Number.parseFloat(value)
  if (!Number.isFinite(numericValue)) return fallback
  if (isAlertQuoteVolumeUnit(params)) {
    return formatAlertCompactVolumeAuto(numericValue, {
      fractionDigits: 3,
      fallback,
    })
  }
  return fmtQty(numericValue)
}

const getAlertKlineTimeframe = (params, mode) => {
  if (mode === 'RSI') return normalizeAlertText(params?.rsiTimeframe)
  if (mode === 'VOLUME' || mode === 'VOLUME_VOLATILITY_SINGLE')
    return normalizeAlertText(params?.volumeTimeframe)
  return ''
}

const getAlertIndicatorTagText = (params, mode) => {
  if (mode === 'RSI') {
    const timeframe = getAlertKlineTimeframe(params, mode)
    return timeframe ? ` [RSI ${timeframe}]` : ' [RSI]'
  }
  if (mode === 'VOLUME') {
    const timeframe = getAlertKlineTimeframe(params, mode)
    const timeframeText = String(timeframe || '').trim().toLowerCase().endsWith('m')
      ? `${String(timeframe || '').trim().slice(0, -1)}min`
      : String(timeframe || '').trim()
    const unitText = getAlertExplicitVolumeUnitText(params)
    return ` [VOL] [${timeframeText || '--'} ${unitText}]`
  }
  if (mode === 'VOLUME_VOLATILITY_SINGLE') {
    const timeframe = getAlertKlineTimeframe(params, mode)
    const timeframeText = String(timeframe || '').trim().toLowerCase().endsWith('m')
      ? `${String(timeframe || '').trim().slice(0, -1)}min`
      : String(timeframe || '').trim()
    const unitText = getAlertExplicitVolumeUnitText(params)
    return ` [${timeframeText || '--'} ${unitText}]`
  }
  return ''
}

const buildAlertPriceTypeSegments = (params) => {
  const mode = String(params?.alertMode || '').trim().toUpperCase()
  if (!['SINGLE', 'AVERAGE', 'VOLATILITY_SINGLE', 'VOLATILITY_FORMULA', 'MULTI_PRICE_FORMULA_VOLATILITY'].includes(mode)) {
    return []
  }
  return [createAlertSegment(` [${getAlertPriceTypeText(params)}]`)]
}

const buildAlertMarketTypedSymbolSegments = (
  params,
  { includeMarketTag = false } = {},
) => {
  const mode = String(params?.alertMode || '').trim().toUpperCase()
  if (!ALERT_SINGLE_PAIR_DISPLAY_MODES.has(mode)) return null

  const { rawSymbol, base, quote } = getAlertPairParts(params)
  if (!rawSymbol) return null

  if (!base || !quote) return null

  const marketType = getAlertMarketType(params)
  const separator = marketType === 'SPOT' ? '/' : '-'
  const marketTypeText = getAlertMarketTypeText(marketType)

  return concatAlertSegments(
    [createAlertSegment(base, marketType === 'SPOT' ? 'spot-symbol-hit' : '')],
    [createAlertSegment(`${separator}${quote}`)],
    includeMarketTag ? [createAlertSegment(`(${marketTypeText})`, 'alert-market-type-text')] : [],
  )
}

const buildAlertSymbolSegments = (task, { includeMarketTag = false } = {}) => {
  const params = task?.params || {}
  const mode = String(params?.alertMode || '').trim().toUpperCase()
  if (mode === 'SOCIAL_MEDIA') {
    return [
      createAlertSegment(`[SM] ${getAlertSocialMediaPlatformText(params)} `),
      createAlertSegment(getAlertSocialMediaTaskText(params)),
    ]
  }
  if (mode === 'PM_AVERAGE' || mode === 'PM_PRICE' || mode === 'PM_VOLATILITY') {
    const eventIdentifier = getPmTaskMarketDisplay(task)
    const outcome =
      normalizePmDisplayText(task?.outcome_label_display) ||
      normalizePmDisplayText(task?.outcome_label_raw) ||
      normalizeAlertText(params?.outcomeSide || params?.outcome_side || '').toUpperCase() ||
      '--'
    const suffix =
      mode === 'PM_AVERAGE'
        ? ` [${tGlobal('strategy.strategy_alert.text.average_header_tag')}] [${outcome}]`
        : ` [${getPmAlertPriceTypeText(params)}] [${outcome}]`
    return [createAlertSegment(`${eventIdentifier}${suffix}`)]
  }
  const rawSymbol = normalizeAlertText(params?.symbol) || '??'
  const marketTypeText = getAlertMarketTypeText(getAlertMarketType(params))

  if (mode === 'AVERAGE') {
    return concatAlertSegments(
      buildAlertMarketTypedSymbolSegments(params, { includeMarketTag }) || [createAlertSegment(rawSymbol)],
      [createAlertSegment(` [${tGlobal('strategy.strategy_alert.text.average_header_tag')}]`)],
    )
  }

  if (
    mode === 'VOLATILITY_FORMULA' ||
    mode === 'MULTI_PRICE_FORMULA_VOLATILITY' ||
    mode === 'COMPOSITE_ARITHMETIC' ||
    mode === 'COMPOSITE_LOGIC'
  ) {
    const compositeDisplay = normalizeAlertText(
      params?.compositeFormulaDisplay || params?.composite_formula_display || params?.symbol,
    )
    return [
      createAlertSegment(
        mode === 'COMPOSITE_ARITHMETIC' || mode === 'COMPOSITE_LOGIC'
          ? compositeDisplay || rawSymbol
          : rawSymbol.replace(/\[|\]/g, ''),
      ),
      ...(mode === 'COMPOSITE_ARITHMETIC' || mode === 'COMPOSITE_LOGIC'
        ? []
        : buildAlertPriceTypeSegments(params)),
      ...(
        mode === 'COMPOSITE_ARITHMETIC' || mode === 'COMPOSITE_LOGIC'
          ? []
          : includeMarketTag
            ? [createAlertSegment(`(${marketTypeText})`, 'alert-market-type-text')]
            : []
      ),
    ]
  }

  const marketTypedPairSegments = buildAlertMarketTypedSymbolSegments(params, { includeMarketTag })
  if (marketTypedPairSegments) {
    if (mode === 'FUNDING') {
      return concatAlertSegments(marketTypedPairSegments, [createAlertSegment(' [FR]')])
    }
    if (mode === 'RSI' || mode === 'VOLUME' || mode === 'VOLUME_VOLATILITY_SINGLE') {
      return concatAlertSegments(
        marketTypedPairSegments,
        [createAlertSegment(getAlertIndicatorTagText(params, mode))],
      )
    }
    return concatAlertSegments(marketTypedPairSegments, buildAlertPriceTypeSegments(params))
  }

  let symbolText = rawSymbol
  if (mode === 'FUNDING') {
    symbolText += ' [FR]'
  } else if (mode === 'RSI' || mode === 'VOLUME' || mode === 'VOLUME_VOLATILITY_SINGLE') {
    symbolText += getAlertIndicatorTagText(params, mode)
  }

  return [
    createAlertSegment(symbolText),
    ...buildAlertPriceTypeSegments(params),
    ...(includeMarketTag ? [createAlertSegment(`(${marketTypeText})`, 'alert-market-type-text')] : []),
  ]
}

const buildAlertTooltipPrefixSegments = (task) => {
  const params = task?.params || {}
  const tokens = []

  const displayTaskId = getDisplayRecordId(task?.task_id)
  if (displayTaskId) {
    tokens.push(`[ID:${displayTaskId}]`)
  }

  const accName = params.account_desc || params.account
  if (accName) {
    tokens.push(`[${accName}]`)
  }

  const alertMode = String(params.alertMode || params.alert_mode || 'SINGLE')
    .trim()
    .toUpperCase()
  const timeframe = getAlertKlineTimeframe(params, alertMode)
  if (timeframe) {
    tokens.push(`[${timeframe}]`)
  }

  if (tokens.length === 0) return []
  return [createAlertSegment(`${tokens.join(' ')} `)]
}

export const getAlertParts = (t) => {
  const p = t.params
  const tooltipPrefixSegments = buildAlertTooltipPrefixSegments(t)
  const buildReturnPayload = ({
    mainSegments,
    tooltipMainSegments = mainSegments,
    stats = '',
  }) => {
    const normalizedMainSegments = concatAlertSegments(mainSegments)
    const normalizedTooltipMainSegments = concatAlertSegments(tooltipMainSegments)
    const tooltipSegments = concatAlertSegments(
      tooltipPrefixSegments,
      normalizedTooltipMainSegments,
      stats ? [createAlertSegment(` ${stats}`)] : [],
    )

    return {
      main: alertSegmentsToText(normalizedMainSegments),
      stats,
      full: alertSegmentsToText(tooltipSegments),
      mainSegments: normalizedMainSegments,
      tooltipSegments,
    }
  }

  const customHeader = getCardProfile(t)?.header?.(t)
  if (customHeader) {
    return buildReturnPayload(customHeader)
  }

  if (p.alertMode === 'SOCIAL_MEDIA') {
    const monitorTriggerCount = getAlertSocialMediaMonitorTriggerCount(t)
    const alertTriggerCount = Number(t?.realtime_stats?.trigger_count ?? 0)
    const triggeredText =
      Number.isFinite(alertTriggerCount) && alertTriggerCount > 0
        ? tGlobal('ui.formatters.text.parameter_triggered_0_times', { p0: Math.floor(alertTriggerCount) })
        : ''
    const stats = [
      tGlobal('ui.task_card.text.social_media_monitor_trigger_count_param0', {
        p0: monitorTriggerCount,
      }),
      triggeredText,
    ]
      .filter(Boolean)
      .join(' / ')
    return buildReturnPayload({
      mainSegments: buildAlertSymbolSegments(t, { includeMarketTag: false }),
      stats,
    })
  }

  if (p.alertMode === 'TIMER') {
    const totalSec = parseInt(p.timerInterval || 0)
    const h = Math.floor(totalSec / 3600)
    const m = Math.floor((totalSec % 3600) / 60)
    const s = totalSec % 60
    const timeStr = tGlobal('ui.formatters.text.time_str', { p0: h, p1: m, p2: s })

    const main = tGlobal('ui.formatters.text.main', { p0: timeStr })

    let stats = ''
    let triggerCount = 0
    if (t.realtime_stats) {
      if (t.realtime_stats.trigger_count) triggerCount = t.realtime_stats.trigger_count

      const rem = t.realtime_stats.timer_remaining
      if (rem !== undefined) {
        const rh = Math.floor(rem / 3600)
        const rm = Math.floor((rem % 3600) / 60)
        const rs = Math.floor(rem % 60)
        stats = tGlobal('ui.formatters.text.stats', { p0: rh, p1: rm, p2: rs })
      } else {
        stats = tGlobal('ui.formatters.text.stats_2')
      }
    }

    if (triggerCount > 0) {
      stats += tGlobal('ui.formatters.text.parameter_triggered_0_times', { p0: triggerCount })
    }

    return buildReturnPayload({
      mainSegments: [createAlertSegment(main)],
      stats,
    })
  }

  if (p.alertMode === 'SCHEDULED_TIME') {
    const scheduledTimeMode = getAlertScheduledTimeMode(p)
    const recurringText = getAlertScheduledHeaderText(p)
    const isoStr = p.scheduledTimeISO || ''
    let targetDateStr = recurringText || '--'
    let remainingStr = '--'

    if (scheduledTimeMode === 'ONCE' && isoStr) {
      try {
        const targetDate = new Date(isoStr)
        const dateParts = getDateTimePartsInAppTimeZone(targetDate)
        if (!dateParts) throw new Error('invalid scheduled time parts')
        const year = dateParts.year
        const month = String(dateParts.month).padStart(2, '0')
        const day = String(dateParts.day).padStart(2, '0')
        const hour = String(dateParts.hour).padStart(2, '0')
        const minute = String(dateParts.minute).padStart(2, '0')
        targetDateStr = tGlobal('ui.formatters.text.target_date_str', {
          p0: year,
          p1: month,
          p2: day,
          p3: hour,
          p4: minute,
        })

        const now = new Date()
        const diffMs = targetDate - now

        if (diffMs <= 0) {
          remainingStr = tGlobal('ui.formatters.text.remaining_str')
        } else {
          const diffSeconds = Math.floor(diffMs / 1000)
          const days = Math.floor(diffSeconds / 86400)
          const hours = Math.floor((diffSeconds % 86400) / 3600)
          const minutes = Math.floor((diffSeconds % 3600) / 60)

          remainingStr = tGlobal('ui.formatters.text.remaining_str_2')
          if (days > 0) remainingStr += tGlobal('ui.formatters.text.param0_day', { p0: days })
          if (hours > 0 || days > 0) {
            remainingStr += tGlobal('ui.formatters.text.when_param0', { p0: hours })
          }
          remainingStr += tGlobal('ui.formatters.text.param0_points', { p0: minutes })
        }
      } catch {
        targetDateStr = tGlobal('ui.formatters.text.target_date_str_2')
        remainingStr = '--'
      }
    }

    let triggerCount = 0
    if (t.realtime_stats && t.realtime_stats.trigger_count) {
      triggerCount = t.realtime_stats.trigger_count
    }

    const timezoneText =
      scheduledTimeMode === 'ONCE'
        ? getAppTimeZoneOffsetLabel(isoStr)
        : normalizeAlertText(p.scheduledTimeZone || p.scheduled_time_zone)
    const main = `${timezoneText ? `[${timezoneText}] ` : ''}${targetDateStr}`
    let stats = remainingStr
    if (triggerCount > 0) {
      stats += tGlobal('ui.formatters.text.parameter_triggered_0_times', { p0: triggerCount })
    }

    return buildReturnPayload({
      mainSegments: [createAlertSegment(main)],
      stats,
    })
  }

  if (
    p.alertMode === 'PRICE_VOLATILITY' ||
    p.alertMode === 'VOLUME_VOLATILITY_SINGLE' ||
    p.alertMode === 'VOLATILITY_SINGLE' ||
    p.alertMode === 'VOLATILITY_FORMULA' ||
    p.alertMode === 'PM_VOLATILITY' ||
    p.alertMode === 'MULTI_PRICE_FORMULA_VOLATILITY'
  ) {
    let prefix = '[σ]'
    if (p.alertMode === 'VOLUME_VOLATILITY_SINGLE') {
      prefix = '[Vσ]'
    }
    if (p.alertMode === 'PM_VOLATILITY') {
      prefix = '[PMσ]'
    }
    if (p.alertMode === 'VOLATILITY_FORMULA' || p.alertMode === 'MULTI_PRICE_FORMULA_VOLATILITY') {
      prefix = tGlobal('ui.formatters.text.formula')
    }

    let volPct = '...'
    let isDrop = true
    let triggerCount = 0
    let windowSec = p.volatilityTimeWindow || 60

    if (t.realtime_stats) {
      if (
        t.realtime_stats.max_volatility !== undefined &&
        t.realtime_stats.max_volatility !== null
      ) {
        volPct = fmtQty(t.realtime_stats.max_volatility)
      }
      if (t.realtime_stats.is_drop !== undefined) {
        isDrop = t.realtime_stats.is_drop
      }
      if (t.realtime_stats.volatility_window) {
        windowSec = t.realtime_stats.volatility_window
      }
      if (t.realtime_stats.trigger_count) {
        triggerCount = t.realtime_stats.trigger_count
      }
    }

    const isUsd = p.alertMode === 'VOLATILITY_SINGLE' && p.priceVolatilityUnit === 'USD'
    const suffix = isUsd ? ' USD' : '%'
    const threshold = fmtQty(isUsd ? p.triggerPrice : (parseFloat(p.triggerPrice) || 0) * 100)

    const userDir = p.volatilityDirection || 'ANY'
    let dirSymbol = '±'
    if (userDir === 'UP') dirSymbol = '+'
    else if (userDir === 'DOWN') dirSymbol = '-'

    const currentSign = isDrop ? '-' : '+'
    const currentDisplay = volPct === '...' ? '...' : `${currentSign}${volPct}${suffix}`

    const timeWindowSegment = createAlertSegment(
      ` [${tGlobal('ui.task_card.text.alert_volatility_window_header', {
        p0: windowSec,
        p1: `${dirSymbol}${threshold}${suffix}`,
      })}]`,
    )
    const mainSegments = concatAlertSegments(
      [createAlertSegment(`${prefix} `)],
      buildAlertSymbolSegments(t, { includeMarketTag: false }),
      [timeWindowSegment],
    )
    const tooltipMainSegments = concatAlertSegments(
      [createAlertSegment(`${prefix} `)],
      buildAlertSymbolSegments(t, { includeMarketTag: true }),
      [timeWindowSegment],
    )
    const triggeredText =
      triggerCount > 0
        ? tGlobal('ui.formatters.text.parameter_triggered_0_times', { p0: triggerCount })
        : ''
    const stats = tGlobal('ui.formatters.text.stats_3', {
      p0: currentDisplay,
      p1: triggeredText,
    })

    return buildReturnPayload({
      mainSegments,
      tooltipMainSegments,
      stats,
    })
  }

  const cond =
    p.alertMode === 'COMPOSITE_LOGIC'
      ? '='
      : getAlertCrossingText(p.triggerCondition) || (p.triggerCondition === '>=' ? '≥' : '≤')
  let valStr = parseFloat(p.triggerPrice).toString()

  if (p.alertMode === 'FUNDING') {
    const rawVal = parseFloat(p.triggerPrice)
    if (!isNaN(rawVal)) {
      valStr = parseFloat((rawVal * 100).toFixed(6)) + '%'
    }
  } else if ((p.alertMode === 'PM_PRICE' || p.alertMode === 'PM_AVERAGE')) {
    valStr = formatPolymarketCentsText(p.triggerPrice)
  } else if (p.alertMode === 'VOLUME') {
    valStr = formatAlertHeaderVolumeValue(p, p.triggerPrice, valStr)
  } else if (p.alertMode === 'COMPOSITE_ARITHMETIC') {
    valStr = fmtQty(p.triggerPrice)
  } else if (p.alertMode === 'COMPOSITE_LOGIC') {
    valStr = '1'
  }

  let currentStr = '...'
  let triggerCount = 0
  if (t.realtime_stats) {
    if (t.realtime_stats.current !== undefined && t.realtime_stats.current !== null) {
      const curVal = parseFloat(t.realtime_stats.current)
      if (p.alertMode === 'FUNDING') {
        currentStr = parseFloat((curVal * 100).toFixed(6)) + '%'
      } else if ((p.alertMode === 'PM_PRICE' || p.alertMode === 'PM_AVERAGE') || p.alertMode === 'PM_VOLATILITY') {
        currentStr = formatPolymarketCentsText(curVal)
      } else if (p.alertMode === 'VOLUME') {
        currentStr = formatAlertHeaderVolumeValue(p, curVal, currentStr)
      } else if (
        p.alertMode === 'COMPOSITE_ARITHMETIC' ||
        p.alertMode === 'COMPOSITE_LOGIC'
      ) {
        currentStr = fmtQty(curVal)
      } else {
        currentStr = fmtPrice(curVal)
      }
    }
    if (t.realtime_stats.trigger_count) triggerCount = t.realtime_stats.trigger_count
  }

  let statsPrefix = ''
  if (t.status === 'COMPLETED' && t.error && t.error.includes(tGlobal('ui.formatters.status.expired'))) {
    statsPrefix = tGlobal('ui.formatters.status.stats_prefix')
  }

  let stats = tGlobal('ui.formatters.status.stats', { p0: statsPrefix, p1: currentStr })
  if (p.alertMode === 'AVERAGE' || p.alertMode === 'PM_AVERAGE') {
    stats = tGlobal('strategy.strategy_alert.text.average_header_stats', {
      current: currentStr,
      triggers: triggerCount,
      samples: t.realtime_stats?.average_sample_count || 0,
    })
  } else if (triggerCount > 0) {
    stats += tGlobal('ui.formatters.error.parameter_triggered_0_times', { p0: triggerCount })
  }

  return buildReturnPayload({
    mainSegments: concatAlertSegments(
      buildAlertSymbolSegments(t, { includeMarketTag: false }),
      [createAlertSegment(` ${cond} ${valStr}`)],
    ),
    tooltipMainSegments: concatAlertSegments(
      buildAlertSymbolSegments(t, { includeMarketTag: true }),
      [createAlertSegment(` ${cond} ${valStr}`)],
    ),
    stats,
  })
}

export const getAlertText = (t) => getAlertParts(t).full
