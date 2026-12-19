import { normalizeText, getAlertModeLabel } from './shared'
import {
  SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM,
  SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER,
} from '@/constants/socialMediaPlatformDisplayNames'
import { tGlobal } from '@/i18n'

const getAlertSocialMediaPlatformText = (params) => {
  const platform = normalizeText(
    params?.socialMediaPlatform || params?.social_media_platform,
  ).toUpperCase()
  if (platform === 'TELEGRAM') return SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM
  if (platform === 'TWITTER') return SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER
  if (platform === 'DISCORD')
    return tGlobal('strategy.strategy_alert.text.social_media_platform_discord')
  return platform || '--'
}

const getAlertSocialMediaPlatformShortPrefix = (params) => {
  const platform = normalizeText(
    params?.socialMediaPlatform || params?.social_media_platform,
  ).toUpperCase()
  if (platform === 'TELEGRAM') return 'TG'
  if (platform === 'TWITTER') return 'TW'
  if (platform === 'DISCORD') return 'DC'
  return 'SM'
}

const getAlertSocialMediaTaskText = (params) =>
  normalizeText(params?.telegramMonitorTaskLabel || params?.telegram_monitor_task_label) ||
  normalizeText(params?.twitterMonitorTaskLabel || params?.twitter_monitor_task_label) ||
  normalizeText(params?.discordMonitorTaskLabel || params?.discord_monitor_task_label) ||
  normalizeText(params?.monitorTaskLabel || params?.monitor_task_label) ||
  normalizeText(params?.telegramMonitorTaskId || params?.telegram_monitor_task_id) ||
  normalizeText(params?.twitterMonitorTaskId || params?.twitter_monitor_task_id) ||
  normalizeText(params?.discordMonitorTaskId || params?.discord_monitor_task_id) ||
  normalizeText(params?.monitorTaskId || params?.monitor_task_id) ||
  '--'

const getAlertSocialMediaTaskIdText = (params) =>
  normalizeText(params?.telegramMonitorTaskId || params?.telegram_monitor_task_id) ||
  normalizeText(params?.twitterMonitorTaskId || params?.twitter_monitor_task_id) ||
  normalizeText(params?.discordMonitorTaskId || params?.discord_monitor_task_id) ||
  normalizeText(params?.monitorTaskId || params?.monitor_task_id)

const getAlertSocialMediaTaskDisplay = (params) => {
  const label = getAlertSocialMediaTaskText(params)
  const taskId = getAlertSocialMediaTaskIdText(params)
  if (label && label !== taskId) {
    return {
      value: label,
      subtext: taskId
        ? tGlobal('ui.task_card.text.social_media_monitor_task_id_param0', { p0: taskId })
        : '',
    }
  }
  return {
    value: taskId
      ? tGlobal('ui.task_card.text.social_media_monitor_task_id_param0', { p0: taskId })
      : '--',
    subtext: '',
  }
}

const getAlertSocialMediaMonitorTriggeredSubtext = (params, triggerCount) => {
  const label = getAlertSocialMediaTaskText(params)
  const taskId = getAlertSocialMediaTaskIdText(params)
  if (label && label !== taskId) {
    return tGlobal(
      'ui.task_card.text.social_media_monitor_named_task_triggered_count_param0_param1_param2',
      {
        p0: label,
        p1: taskId || '--',
        p2: triggerCount,
      },
    )
  }
  return tGlobal('ui.task_card.text.social_media_monitor_task_triggered_count_param0_param1', {
    p0: taskId || label || '--',
    p1: triggerCount,
  })
}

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

const social_media_getAlertThresholdText = (task) => {
  return tGlobal('strategy.strategy_alert.text.no_setup_required')
}

const social_media_getAlertMonitorSubtext = (params) => {
  return ''
}

const social_media_getAlertMonitorMainText = (params) => {
  const mode = 'SOCIAL_MEDIA'
  return getAlertModeLabel(mode)
}

const social_media_getAlertCurrentDisplay = (task) => {
  const params = task?.params || {}
  const monitorTaskDisplay = getAlertSocialMediaTaskDisplay(params)
  return {
    label: `${tGlobal('strategy.strategy_alert.text.social_media_monitor_task')}:`,
    value: monitorTaskDisplay.value,
    subtext: monitorTaskDisplay.subtext,
  }
}

const social_media_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'SOCIAL_MEDIA'
  return {
    label: `${tGlobal('strategy.strategy_alert.text.social_media_platform')}:`,
    value: getAlertSocialMediaPlatformText(params),
    subtext: '',
  }
}

const social_media_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: social_media_getAlertMonitorMainText(params),
    subtext: social_media_getAlertMonitorSubtext(params),
  }
}

export const social_mediaCard = {
  progress: (task) =>
    getAlertSocialMediaMonitorTriggeredSubtext(
      task.params || {},
      getAlertSocialMediaMonitorTriggerCount(task),
    ),
  threshold: social_media_getAlertThresholdText,
  primary: social_media_getAlertPrimaryDisplay,
  current: social_media_getAlertCurrentDisplay,
  monitor: social_media_getAlertMonitorDisplay,
  monitorSubtext: social_media_getAlertMonitorSubtext,
}

export {
  getAlertSocialMediaPlatformText,
  getAlertSocialMediaPlatformShortPrefix,
  getAlertSocialMediaTaskText,
  getAlertSocialMediaTaskIdText,
  getAlertSocialMediaTaskDisplay,
  getAlertSocialMediaMonitorTriggeredSubtext,
  getAlertSocialMediaMonitorTriggerCount,
}
