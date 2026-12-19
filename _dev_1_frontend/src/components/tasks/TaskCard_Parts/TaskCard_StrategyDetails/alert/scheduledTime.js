import {
  normalizeText,
  getAlertModeLabel,
  TASK_TERMINAL_STATUSES,
  formatAlertDuration,
} from './shared'
import { tGlobal } from '@/i18n'
import { fmtTime } from '@/components/tasks/TaskCard_Parts/TaskCard_TimeInfo.helpers'
import { getAppTimeZoneOffsetLabel } from '@/utils/appDateTime'

const getAlertScheduledTimeMode = (params) =>
  normalizeText(params?.scheduledTimeMode || params?.scheduled_time_mode || 'ONCE').toUpperCase()

const getAlertScheduledMinuteText = (params) =>
  String(Number.parseInt(params?.scheduledMinute || params?.scheduled_minute || 0, 10)).padStart(
    2,
    '0',
  )

const getAlertScheduledTimeText = (params) => {
  const mode = getAlertScheduledTimeMode(params)
  if (mode === 'DAILY_TIME') {
    const hour = String(
      Number.parseInt(params?.scheduledHour || params?.scheduled_hour || 0, 10),
    ).padStart(2, '0')
    return tGlobal('strategy.strategy_alert.text.scheduled_time_daily_preview', {
      p0: hour,
      p1: getAlertScheduledMinuteText(params),
    })
  }
  if (mode === 'HOURLY_MINUTE') {
    return tGlobal('strategy.strategy_alert.text.scheduled_time_hourly_preview', {
      p0: String(Number.parseInt(params?.scheduledMinute || params?.scheduled_minute || 0, 10)),
    })
  }
  if (mode === 'MONTHLY_DAY_TIME') {
    const day = String(Number.parseInt(params?.scheduledDay || params?.scheduled_day || 0, 10))
    const hour = String(
      Number.parseInt(params?.scheduledHour || params?.scheduled_hour || 0, 10),
    ).padStart(2, '0')
    return tGlobal('strategy.strategy_alert.text.scheduled_time_monthly_preview', {
      p0: day,
      p1: hour,
      p2: getAlertScheduledMinuteText(params),
    })
  }
  if (mode === 'YEARLY_DATE_TIME') {
    const month = String(
      Number.parseInt(params?.scheduledMonth || params?.scheduled_month || 0, 10),
    )
    const day = String(Number.parseInt(params?.scheduledDay || params?.scheduled_day || 0, 10))
    const hour = String(
      Number.parseInt(params?.scheduledHour || params?.scheduled_hour || 0, 10),
    ).padStart(2, '0')
    return tGlobal('strategy.strategy_alert.text.scheduled_time_yearly_preview', {
      p0: month,
      p1: day,
      p2: hour,
      p3: getAlertScheduledMinuteText(params),
    })
  }
  const scheduledTimeIso = normalizeText(params?.scheduledTimeISO || params?.scheduled_time_iso)
  return scheduledTimeIso ? fmtTime(scheduledTimeIso) : ''
}

const getAlertScheduledTimeZoneText = (params) => {
  const mode = getAlertScheduledTimeMode(params)
  if (
    mode === 'DAILY_TIME' ||
    mode === 'HOURLY_MINUTE' ||
    mode === 'MONTHLY_DAY_TIME' ||
    mode === 'YEARLY_DATE_TIME'
  ) {
    return normalizeText(params?.scheduledTimeZone || params?.scheduled_time_zone)
  }
  const scheduledTimeIso = normalizeText(params?.scheduledTimeISO || params?.scheduled_time_iso)
  return scheduledTimeIso ? `[${getAppTimeZoneOffsetLabel(scheduledTimeIso)}]` : ''
}

const scheduled_time_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const scheduledTimeText = getAlertScheduledTimeText(params)
  const timezoneText = getAlertScheduledTimeZoneText(params)
  return scheduledTimeText ? `${timezoneText ? `${timezoneText} ` : ''}${scheduledTimeText}` : '--'
}

const scheduled_time_getAlertMonitorSubtext = (params) => {
  return getAlertScheduledTimeZoneText(params)
}

const scheduled_time_getAlertMonitorMainText = (params) => {
  const mode = 'SCHEDULED_TIME'
  return getAlertModeLabel(mode)
}

const scheduled_time_getAlertCurrentDisplay = (task) => {
  const seconds = Number.parseFloat(task?.realtime_stats?.scheduled_remaining)
  const isTerminal = TASK_TERMINAL_STATUSES.has(String(task?.status || '').toUpperCase())
  return {
    label: tGlobal('ui.task_card.text.current_remaining'),
    value: isTerminal
      ? tGlobal('ui.task_card.text.ended')
      : Number.isFinite(seconds)
        ? formatAlertDuration(seconds * 1000, {
            includeSeconds: true,
          })
        : '--',
    subtext: '',
  }
}

const scheduled_time_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'SCHEDULED_TIME'
  const scheduledTimeText = getAlertScheduledTimeText(params)
  return {
    label: `${tGlobal('strategy.strategy_alert.text.trigger_time')}:`,
    value: scheduledTimeText || '--',
    subtext: getAlertScheduledTimeZoneText(params),
  }
}

const scheduled_time_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: scheduled_time_getAlertMonitorMainText(params),
    subtext: scheduled_time_getAlertMonitorSubtext(params),
  }
}

export const scheduled_timeCard = {
  threshold: scheduled_time_getAlertThresholdText,
  primary: scheduled_time_getAlertPrimaryDisplay,
  current: scheduled_time_getAlertCurrentDisplay,
  monitor: scheduled_time_getAlertMonitorDisplay,
  monitorSubtext: scheduled_time_getAlertMonitorSubtext,
}

export {
  getAlertScheduledTimeMode,
  getAlertScheduledMinuteText,
  getAlertScheduledTimeText,
  getAlertScheduledTimeZoneText,
}
