import { tGlobal } from '@/i18n'
import { formatAlertTriggerLimit } from './shared/alertTriggerCount'
import { getAlertCrossingText } from './shared/alertConditions'
import { buildAlertObjectConfirmation } from './alertConfirmationProfiles'
import {
  SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM,
  SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER,
} from '@/constants/socialMediaPlatformDisplayNames'

const ALERT_CONFIRM_MODE_LABEL_KEY_MAP = {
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
  SOCIAL_MEDIA: 'strategy.strategy_alert.label.social_media_monitor',
  COMPOSITE_ARITHMETIC: 'strategy.strategy_alert.label.composite_formula_arithmetic',
  COMPOSITE_LOGIC: 'strategy.strategy_alert.label.composite_formula_logic',
}

const ALERT_CONFIRM_PRICE_TYPE_LABEL_KEY_MAP = {
  LAST: 'strategy.strategy_alert.label.price_type_last',
  MARK: 'strategy.strategy_alert.label.price_type_mark',
  INDEX: 'strategy.strategy_alert.label.price_type_index',
  MID: 'strategy.strategy_alert.label.price_type_mid',
  ORACLE: 'strategy.strategy_alert.label.price_type_oracle',
  BEST_BID: 'ui.app.text.prediction_markets_best_bid_label',
  BEST_ASK: 'ui.app.text.prediction_markets_best_ask_label',
}

const formatAlertConfirmNumber = (rawValue) => {
  if (rawValue === null || rawValue === undefined || rawValue === '') return '--'
  const text = String(rawValue).trim()
  if (!text) return '--'
  const parsed = Number.parseFloat(text)
  if (!Number.isFinite(parsed)) return text
  let normalized = parsed.toLocaleString('en-US', {
    useGrouping: false,
    maximumFractionDigits: 20,
  })
  if (normalized.includes('.')) {
    normalized = normalized.replace(/0+$/, '').replace(/\.$/, '')
  }
  return normalized || '0'
}

const formatAlertConfirmPercent = (rawValue, multiplier = 1) => {
  const parsed = Number.parseFloat(rawValue)
  if (!Number.isFinite(parsed)) return '--'
  return `${formatAlertConfirmNumber(parsed * multiplier)}%`
}

const getAlertConfirmModeLabel = (alertMode) =>
  tGlobal(ALERT_CONFIRM_MODE_LABEL_KEY_MAP[alertMode] || ALERT_CONFIRM_MODE_LABEL_KEY_MAP.SINGLE)

const getAlertConfirmMarketTypeText = (marketType) =>
  String(marketType || '')
    .trim()
    .toUpperCase() === 'SPOT'
    ? tGlobal('strategy.strategy_alert.text.spot_goods')
    : tGlobal('strategy.strategy_alert.text.futures')

const getAlertConfirmPriceTypeText = (priceType) =>
  tGlobal(
    ALERT_CONFIRM_PRICE_TYPE_LABEL_KEY_MAP[
      String(priceType || 'LAST')
        .trim()
        .toUpperCase()
    ] || ALERT_CONFIRM_PRICE_TYPE_LABEL_KEY_MAP.LAST,
  )

const getAlertConfirmVolumeUnitText = (volumeUnit) =>
  tGlobal(
    {
      BASE: 'strategy.strategy_alert.label.volume_unit_coin',
      QUOTE: 'strategy.strategy_alert.label.volume_unit_u',
      CONTRACT: 'strategy.strategy_alert.label.volume_unit_contract',
    }[
      String(volumeUnit || 'BASE')
        .trim()
        .toUpperCase()
    ] || 'strategy.strategy_alert.label.volume_unit_coin',
  )

const getAlertConfirmSocialMediaPlatformText = (payload) => {
  const platform = String(payload?.socialMediaPlatform || payload?.social_media_platform || '')
    .trim()
    .toUpperCase()
  if (platform === 'TELEGRAM') return SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM
  if (platform === 'TWITTER') return SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER
  if (platform === 'DISCORD')
    return tGlobal('strategy.strategy_alert.text.social_media_platform_discord')
  return platform || '--'
}

const getAlertConfirmSocialMediaTaskText = (payload) =>
  String(payload?.monitorTaskLabel || payload?.monitor_task_label || '').trim() ||
  String(payload?.telegramMonitorTaskLabel || payload?.telegram_monitor_task_label || '').trim() ||
  String(payload?.twitterMonitorTaskLabel || payload?.twitter_monitor_task_label || '').trim() ||
  String(payload?.discordMonitorTaskLabel || payload?.discord_monitor_task_label || '').trim() ||
  String(payload?.monitorTaskId || payload?.monitor_task_id || '').trim() ||
  String(payload?.telegramMonitorTaskId || payload?.telegram_monitor_task_id || '').trim() ||
  String(payload?.twitterMonitorTaskId || payload?.twitter_monitor_task_id || '').trim() ||
  String(payload?.discordMonitorTaskId || payload?.discord_monitor_task_id || '').trim() ||
  '--'

const getAlertConfirmThresholdText = (payload, alertMode) => {
  const condition = String(payload?.triggerCondition || '')
    .trim()
    .toUpperCase()
  const conditionText =
    getAlertCrossingText(condition) ||
    (condition === '>='
        ? tGlobal('ui.task_order_confirmation.greater_or_equal')
        : condition === '<='
          ? tGlobal('ui.task_order_confirmation.less_or_equal')
          : condition || '--')

  if (alertMode === 'FUNDING') {
    return `${conditionText} ${formatAlertConfirmPercent(payload?.triggerPrice, 100)}`
  }
  if (alertMode === 'RSI') {
    return `${conditionText} ${formatAlertConfirmNumber(payload?.triggerPrice)}`
  }
  if (alertMode === 'VOLUME') {
    return `${conditionText} ${formatAlertConfirmNumber(payload?.triggerPrice)} ${getAlertConfirmVolumeUnitText(payload?.volumeUnit || payload?.volume_unit)}`
  }
  if (alertMode === 'VOLATILITY_SINGLE' && payload.priceVolatilityUnit === 'USD') {
    return `${formatAlertConfirmNumber(payload.triggerPrice)} USD`
  }
  if (
    alertMode === 'VOLATILITY_SINGLE' ||
    alertMode === 'VOLUME_VOLATILITY_SINGLE' ||
    alertMode === 'VOLATILITY_FORMULA'
  ) {
    return formatAlertConfirmPercent(payload?.triggerPrice, 100)
  }
  if (alertMode === 'COMPOSITE_ARITHMETIC') {
    return `${conditionText} ${formatAlertConfirmNumber(payload?.triggerPrice)}`
  }
  if (alertMode === 'COMPOSITE_LOGIC') {
    return tGlobal('ui.task_order_confirmation.logic_result')
  }
  if (alertMode === 'TIMER' || alertMode === 'SCHEDULED_TIME') {
    return tGlobal('strategy.strategy_alert.text.no_setup_required')
  }
  if (alertMode === 'SOCIAL_MEDIA') {
    return tGlobal('strategy.strategy_alert.text.no_setup_required')
  }
  return `${conditionText} ${formatAlertConfirmNumber(payload?.triggerPrice)}`
}

const getAlertConfirmCooldownText = (payload) =>
  `${formatAlertConfirmNumber(payload?.triggerFreq)}${tGlobal('strategy.strategy_alert.text.second')}`

const getAlertConfirmTriggerLimitText = (payload, alertMode) => {
  const scheduledTimeMode = String(
    payload?.scheduledTimeMode || payload?.scheduled_time_mode || 'ONCE',
  )
    .trim()
    .toUpperCase()
  if (
    (alertMode === 'SCHEDULED_TIME' && scheduledTimeMode === 'ONCE') ||
    alertMode === 'COMPOSITE_ARITHMETIC' ||
    alertMode === 'COMPOSITE_LOGIC'
  ) {
    return '1'
  }
  return formatAlertTriggerLimit(payload)
}

const getAlertConfirmBoolean = (value) =>
  value === true ||
  ['true', '1', 'yes', 'on'].includes(
    String(value || '')
      .trim()
      .toLowerCase(),
  )

const getAlertConfirmScheduledTimeText = (payload) => {
  const scheduledTimeMode = String(
    payload?.scheduledTimeMode || payload?.scheduled_time_mode || 'ONCE',
  )
    .trim()
    .toUpperCase()
  if (scheduledTimeMode === 'DAILY_TIME') {
    const hour = String(
      Number.parseInt(payload?.scheduledHour || payload?.scheduled_hour || 0, 10),
    ).padStart(2, '0')
    const minute = String(
      Number.parseInt(payload?.scheduledMinute || payload?.scheduled_minute || 0, 10),
    ).padStart(2, '0')
    return tGlobal('strategy.strategy_alert.text.scheduled_time_daily_preview', {
      p0: hour,
      p1: minute,
    })
  }
  if (scheduledTimeMode === 'HOURLY_MINUTE') {
    const minute = String(
      Number.parseInt(payload?.scheduledMinute || payload?.scheduled_minute || 0, 10),
    )
    return tGlobal('strategy.strategy_alert.text.scheduled_time_hourly_preview', { p0: minute })
  }
  if (scheduledTimeMode === 'MONTHLY_DAY_TIME') {
    const day = String(Number.parseInt(payload?.scheduledDay || payload?.scheduled_day || 0, 10))
    const hour = String(
      Number.parseInt(payload?.scheduledHour || payload?.scheduled_hour || 0, 10),
    ).padStart(2, '0')
    const minute = String(
      Number.parseInt(payload?.scheduledMinute || payload?.scheduled_minute || 0, 10),
    ).padStart(2, '0')
    return tGlobal('strategy.strategy_alert.text.scheduled_time_monthly_preview', {
      p0: day,
      p1: hour,
      p2: minute,
    })
  }
  if (scheduledTimeMode === 'YEARLY_DATE_TIME') {
    const month = String(
      Number.parseInt(payload?.scheduledMonth || payload?.scheduled_month || 0, 10),
    )
    const day = String(Number.parseInt(payload?.scheduledDay || payload?.scheduled_day || 0, 10))
    const hour = String(
      Number.parseInt(payload?.scheduledHour || payload?.scheduled_hour || 0, 10),
    ).padStart(2, '0')
    const minute = String(
      Number.parseInt(payload?.scheduledMinute || payload?.scheduled_minute || 0, 10),
    ).padStart(2, '0')
    return tGlobal('strategy.strategy_alert.text.scheduled_time_yearly_preview', {
      p0: month,
      p1: day,
      p2: hour,
      p3: minute,
    })
  }
  return String(payload?.scheduledTimeISO || payload?.scheduled_time_iso || '').trim() || '--'
}

const getAlertConfirmVolatilityDirectionText = (rawDirection) => {
  const direction = String(rawDirection || 'ANY')
    .trim()
    .toUpperCase()
  if (direction === 'UP') return tGlobal('strategy.strategy_alert.label.only_rise')
  if (direction === 'DOWN') return tGlobal('strategy.strategy_alert.label.only_fell')
  return tGlobal('strategy.strategy_alert.label.any_direction')
}

export const buildAlertConfirmMessage = (payload) => {
  const objectConfirmation = buildAlertObjectConfirmation(payload)
  if (objectConfirmation) return objectConfirmation
  const alertMode = String(payload?.alertMode || payload?.alert_mode || 'SINGLE')
    .trim()
    .toUpperCase()
  const symbolText = String(payload?.symbol || '').trim() || '--'
  const marketTypeText = getAlertConfirmMarketTypeText(payload?.marketType || payload?.market_type)
  const cooldownText = getAlertConfirmCooldownText(payload)
  const triggerLimitText = getAlertConfirmTriggerLimitText(payload, alertMode)
  const lines = [
    tGlobal('ui.task_order_confirmation.intro'),
    '',
    tGlobal('ui.task_order_confirmation.task', { task: 'ALERT' }),
    tGlobal('ui.task_order_confirmation.monitoring_object', {
      p0: tGlobal('strategy.strategy_alert.text.monitoring_object'),
      p1: getAlertConfirmModeLabel(alertMode),
    }),
  ]

  if (
    [
      'SINGLE',
      'AVERAGE',
      'FUNDING',
      'RSI',
      'VOLUME',
      'VOLUME_VOLATILITY_SINGLE',
      'VOLATILITY_SINGLE',
    ].includes(alertMode)
  ) {
    lines.push(
      tGlobal('ui.task_order_confirmation.alert_symbol', {
        p0: tGlobal('strategy.strategy_alert.text.trading_pair'),
        p1: symbolText,
      }),
    )
  }

  if (
    [
      'SINGLE',
      'AVERAGE',
      'RSI',
      'VOLUME',
      'VOLUME_VOLATILITY_SINGLE',
      'VOLATILITY_SINGLE',
      'VOLATILITY_FORMULA',
    ].includes(alertMode)
  ) {
    lines.push(
      tGlobal('ui.task_order_confirmation.market_type', {
        p0: tGlobal('strategy.strategy_alert.text.market_data_2'),
        p1: marketTypeText,
      }),
    )
  }

  if (['SINGLE', 'AVERAGE', 'VOLATILITY_SINGLE', 'VOLATILITY_FORMULA'].includes(alertMode)) {
    lines.push(
      tGlobal('ui.task_order_confirmation.price_type', {
        p0: tGlobal('strategy.strategy_alert.text.price_type'),
        p1: getAlertConfirmPriceTypeText(payload?.priceType || payload?.price_type),
      }),
    )
  }

  if (['AVERAGE', 'PM_AVERAGE'].includes(alertMode)) {
    lines.push(
      `${tGlobal('strategy.strategy_alert.text.average_window')}: ${payload.averageWindowSeconds}${tGlobal('strategy.strategy_alert.text.second')}`,
    )
    lines.push(
      `${tGlobal('strategy.strategy_alert.text.average_evaluation_mode')}: ${tGlobal(payload.averageEvaluationMode === 'AT_END' ? 'strategy.strategy_alert.text.average_at_end' : 'strategy.strategy_alert.text.average_each_sample')}`,
    )
    lines.push(
      `${tGlobal('strategy.strategy_alert.text.average_sample_delay')}: ${payload.queryDelayMs}${tGlobal('strategy.strategy_alert.text.millisecond')}`,
    )
  }
  if (alertMode === 'RSI') {
    lines.push(
      tGlobal('ui.task_order_confirmation.timeframe', {
        p0: tGlobal('strategy.strategy_alert.text.rsi_level'),
        p1: payload?.rsiTimeframe || '--',
      }),
    )
  }
  if (alertMode === 'VOLUME') {
    lines.push(
      tGlobal('ui.task_order_confirmation.timeframe', {
        p0: tGlobal('strategy.strategy_alert.text.kline_level'),
        p1: payload?.volumeTimeframe || '--',
      }),
    )
    lines.push(
      tGlobal('ui.task_order_confirmation.measure_unit', {
        p0: tGlobal('strategy.strategy_alert.text.volume_unit'),
        p1: getAlertConfirmVolumeUnitText(payload?.volumeUnit || payload?.volume_unit),
      }),
    )
  }
  if (alertMode === 'VOLUME_VOLATILITY_SINGLE') {
    lines.push(
      tGlobal('ui.task_order_confirmation.timeframe', {
        p0: tGlobal('strategy.strategy_alert.text.kline_level'),
        p1: payload?.volumeTimeframe || '--',
      }),
    )
    lines.push(
      tGlobal('ui.task_order_confirmation.measure_unit', {
        p0: tGlobal('strategy.strategy_alert.text.volume_unit'),
        p1: getAlertConfirmVolumeUnitText(payload?.volumeUnit || payload?.volume_unit),
      }),
    )
    lines.push(
      tGlobal('ui.task_order_confirmation.volatility_direction', {
        p0: tGlobal('strategy.strategy_alert.text.fluctuation_direction'),
        p1: getAlertConfirmVolatilityDirectionText(payload?.volatilityDirection),
      }),
    )
    lines.push(
      tGlobal('ui.task_order_confirmation.window', {
        p0: tGlobal('strategy.strategy_alert.text.time_window'),
        p1: formatAlertConfirmNumber(payload?.volatilityTimeWindow),
        p2: tGlobal('strategy.strategy_alert.text.second'),
      }),
    )
  }

  if (alertMode === 'TIMER') {
    lines.push(
      tGlobal('ui.task_order_confirmation.timing', {
        p0: tGlobal('strategy.strategy_alert.text.trigger_every_time'),
        p1: formatAlertConfirmNumber(payload?.timerInterval),
        p2: tGlobal('strategy.strategy_alert.text.second'),
      }),
    )
    lines.push(
      tGlobal('ui.task_order_confirmation.initial_trigger', {
        p0: tGlobal('strategy.strategy_alert.text.initial_trigger_once_label'),
        p1: tGlobal(
          getAlertConfirmBoolean(payload?.timerInitialTrigger ?? payload?.timer_initial_trigger)
            ? 'strategy.strategy_alert.text.initial_trigger_once'
            : 'strategy.strategy_alert.text.initial_trigger_wait',
        ),
      }),
    )
  } else if (alertMode === 'SCHEDULED_TIME') {
    lines.push(
      tGlobal('ui.task_order_confirmation.timeframe', {
        p0: tGlobal('strategy.strategy_alert.text.trigger_time'),
        p1: getAlertConfirmScheduledTimeText(payload),
      }),
    )
  } else if (alertMode === 'VOLATILITY_FORMULA') {
    lines.push(
      tGlobal('ui.task_order_confirmation.formula', {
        p0: tGlobal('strategy.strategy_alert.text.formula'),
        p1: symbolText,
      }),
    )
    lines.push(
      tGlobal('ui.task_order_confirmation.unit', {
        p0: tGlobal('strategy.strategy_alert.text.unit_param0', {
          p0: payload?.quote_currency || payload?.quoteCurrency || '--',
        }),
      }),
    )
    lines.push(
      tGlobal('ui.task_order_confirmation.volatility_direction', {
        p0: tGlobal('strategy.strategy_alert.text.fluctuation_direction'),
        p1: getAlertConfirmVolatilityDirectionText(payload?.volatilityDirection),
      }),
    )
    lines.push(
      tGlobal('ui.task_order_confirmation.window', {
        p0: tGlobal('strategy.strategy_alert.text.time_window'),
        p1: formatAlertConfirmNumber(payload?.volatilityTimeWindow),
        p2: tGlobal('strategy.strategy_alert.text.second'),
      }),
    )
  } else if (alertMode === 'VOLATILITY_SINGLE') {
    lines.push(
      tGlobal('ui.task_order_confirmation.volatility_direction', {
        p0: tGlobal('strategy.strategy_alert.text.fluctuation_direction'),
        p1: getAlertConfirmVolatilityDirectionText(payload?.volatilityDirection),
      }),
    )
    lines.push(
      tGlobal('ui.task_order_confirmation.window', {
        p0: tGlobal('strategy.strategy_alert.text.time_window'),
        p1: formatAlertConfirmNumber(payload?.volatilityTimeWindow),
        p2: tGlobal('strategy.strategy_alert.text.second'),
      }),
    )
  } else if (alertMode === 'COMPOSITE_ARITHMETIC' || alertMode === 'COMPOSITE_LOGIC') {
    lines.push(
      tGlobal('ui.task_order_confirmation.formula', {
        p0: tGlobal('strategy.strategy_alert.text.formula'),
        p1:
          String(
            payload?.compositeFormulaDisplay ||
              payload?.composite_formula_display ||
              payload?.symbol ||
              '--',
          ).trim() || '--',
      }),
    )
  } else if (alertMode === 'SOCIAL_MEDIA') {
    lines.push(
      tGlobal('ui.task_order_confirmation.social_platform', {
        p0: tGlobal('strategy.strategy_alert.text.social_media_platform'),
        p1: getAlertConfirmSocialMediaPlatformText(payload),
      }),
    )
    lines.push(
      tGlobal('ui.task_order_confirmation.monitor_task', {
        p0: tGlobal('strategy.strategy_alert.text.social_media_monitor_task'),
        p1: getAlertConfirmSocialMediaTaskText(payload),
      }),
    )
  }

  if (
    !['TIMER', 'SCHEDULED_TIME'].includes(alertMode) &&
    getAlertConfirmThresholdText(payload, alertMode) !==
      tGlobal('strategy.strategy_alert.text.no_setup_required')
  ) {
    lines.push(
      tGlobal('ui.task_order_confirmation.threshold', {
        p0: tGlobal('ui.task_card.text.trigger_threshold'),
        p1: getAlertConfirmThresholdText(payload, alertMode),
      }),
    )
  }

  if (alertMode === 'FUNDING') {
    lines.push(
      tGlobal('ui.task_order_confirmation.timing', {
        p0: tGlobal('strategy.strategy_alert.text.fetch_delay'),
        p1: formatAlertConfirmNumber(payload?.fetchDelaySeconds || payload?.fetch_delay_seconds),
        p2: tGlobal('strategy.strategy_alert.text.second'),
      }),
    )
  } else if (alertMode === 'RSI') {
    lines.push(
      tGlobal('ui.task_order_confirmation.timing', {
        p0: tGlobal('strategy.strategy_alert.text.fetch_delay'),
        p1: formatAlertConfirmNumber(payload?.fetchDelaySeconds || payload?.fetch_delay_seconds),
        p2: tGlobal('strategy.strategy_alert.text.second'),
      }),
    )
  } else if (alertMode === 'VOLUME') {
    lines.push(
      tGlobal('ui.task_order_confirmation.timing', {
        p0: tGlobal('strategy.strategy_alert.text.fetch_delay'),
        p1: formatAlertConfirmNumber(payload?.fetchDelaySeconds || payload?.fetch_delay_seconds),
        p2: tGlobal('strategy.strategy_alert.text.second'),
      }),
    )
  } else if (alertMode === 'VOLUME_VOLATILITY_SINGLE') {
    lines.push(
      tGlobal('ui.task_order_confirmation.timing', {
        p0: tGlobal('strategy.strategy_alert.text.query_delay'),
        p1: formatAlertConfirmNumber(payload?.fetchDelaySeconds || payload?.fetch_delay_seconds),
        p2: tGlobal('strategy.strategy_alert.text.second'),
      }),
    )
  } else if (alertMode === 'COMPOSITE_ARITHMETIC' || alertMode === 'COMPOSITE_LOGIC') {
    lines.push(
      tGlobal('ui.task_order_confirmation.timing', {
        p0: tGlobal('strategy.strategy_alert.text.calc_delay'),
        p1: formatAlertConfirmNumber(payload?.calcDelayMs || payload?.calc_delay_ms),
        p2: tGlobal('strategy.strategy_alert.text.millisecond'),
      }),
    )
  } else if (
    ['SINGLE', 'VOLATILITY_SINGLE', 'VOLATILITY_FORMULA', 'SOCIAL_MEDIA'].includes(alertMode)
  ) {
    lines.push(
      tGlobal('ui.task_order_confirmation.timing', {
        p0: tGlobal('strategy.strategy_alert.text.query_delay'),
        p1: formatAlertConfirmNumber(payload?.queryDelayMs || payload?.query_delay_ms),
        p2: tGlobal('strategy.strategy_alert.text.millisecond'),
      }),
    )
  }

  if (alertMode !== 'SCHEDULED_TIME') {
    lines.push(
      tGlobal('ui.task_order_confirmation.cooldown', {
        p0: tGlobal('strategy.strategy_alert.text.trigger_cooldown_2'),
        p1: cooldownText,
      }),
    )
  }
  lines.push(
    tGlobal('ui.task_order_confirmation.trigger_count', {
      p0: tGlobal('strategy.strategy_alert.text.number_of_triggers'),
      p1: triggerLimitText,
    }),
  )
  lines.push('')
  lines.push(tGlobal('ui.task_order_confirmation.confirm'))

  return lines.join('\n')
}
