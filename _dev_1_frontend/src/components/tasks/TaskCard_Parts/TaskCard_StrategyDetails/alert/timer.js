import { formatAlertDuration, getAlertModeLabel, getAlertProgressSubtext } from './shared'
import { tGlobal } from '@/i18n'
import { formatMsToTime } from '@/components/tasks/taskDisplayFormatters'
import { getPmCancelledProgressText } from '../TaskCard_Detail_PM.helpers'

const getAlertDelayHours = (params) => {
  const value = Number.parseFloat(params?.delayHours ?? params?.delay_hours ?? 0)
  return Number.isFinite(value) ? Math.max(0, value) : 0
}

const getAlertTimerDelayRemainingMs = (task, nowTs) => {
  const statsRemaining = Number.parseFloat(task?.realtime_stats?.timer_delay_remaining)
  if (Number.isFinite(statsRemaining) && statsRemaining > 0) {
    return statsRemaining * 1000
  }

  const delayMs = getAlertDelayHours(task?.params) * 3600 * 1000
  if (delayMs <= 0) return 0
  const createTime = new Date(task?.creation_time || '').getTime()
  if (!Number.isFinite(createTime)) return 0
  return createTime + delayMs - nowTs
}

const timer_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const totalSeconds = Number.parseInt(params.timerInterval || 0, 10)
  return totalSeconds > 0
    ? tGlobal('ui.task_card.text.alert_timer_interval', {
        p0: formatAlertDuration(totalSeconds * 1000, { includeSeconds: true }),
      })
    : '--'
}

const timer_getAlertMonitorSubtext = (params) => {
  return ''
}

const timer_getAlertMonitorMainText = (params) => {
  const mode = 'TIMER'
  return getAlertModeLabel(mode)
}

const timer_getAlertCurrentDisplay = (task) => {
  const seconds = Number.parseFloat(task?.realtime_stats?.timer_remaining)
  return {
    label: tGlobal('ui.task_card.text.current_countdown'),
    value: Number.isFinite(seconds)
      ? formatAlertDuration(seconds * 1000, {
          includeSeconds: true,
        })
      : '--',
    subtext: '',
  }
}

const timer_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'TIMER'
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: getAlertModeLabel(mode),
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${timer_getAlertThresholdText(task)}`,
  }
}

const timer_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: timer_getAlertMonitorMainText(params),
    subtext: timer_getAlertMonitorSubtext(params),
  }
}

export const timerCard = {
  progress: (task, nowTs) => {
    const pmCancelledProgress = getPmCancelledProgressText(task)
    if (pmCancelledProgress) return pmCancelledProgress
    if (
      String(task?.status ?? '')
        .trim()
        .toUpperCase() === 'WAITING' &&
      getAlertDelayHours(task?.params) > 0
    ) {
      const remainingMs = getAlertTimerDelayRemainingMs(task, nowTs)
      return remainingMs > 0
        ? tGlobal('ui.formatters.text.param0_left_start', { p0: formatMsToTime(remainingMs) })
        : tGlobal('ui.formatters.text.about_to_start')
    }
    return getAlertProgressSubtext(task)
  },
  threshold: timer_getAlertThresholdText,
  primary: timer_getAlertPrimaryDisplay,
  current: timer_getAlertCurrentDisplay,
  monitor: timer_getAlertMonitorDisplay,
  monitorSubtext: timer_getAlertMonitorSubtext,
}

export { getAlertDelayHours, getAlertTimerDelayRemainingMs }
