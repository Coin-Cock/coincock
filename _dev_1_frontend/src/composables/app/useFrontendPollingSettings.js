import { computed, ref } from 'vue'

export const FRONTEND_POLLING_SETTINGS_UPDATED_EVENT = 'trade-settings:frontend-polling-updated'
export const FRONTEND_POLLING_SETTINGS_STORAGE_KEY = 'trade_frontend_polling_settings'

export const FRONTEND_POLLING_KEYS = Object.freeze({
  HEALTH_CHECK: 'healthCheck',
  TELEGRAM_HEALTH_CHECK: 'telegramHealthCheck',
  TWITTER_HEALTH_CHECK: 'twitterHealthCheck',
  DISCORD_HEALTH_CHECK: 'discordHealthCheck',
  GLOBAL_TASKS: 'globalTasks',
  TELEGRAM_MONITOR_DATA: 'telegramMonitorData',
  TWITTER_MONITOR_DATA: 'twitterMonitorData',
  DISCORD_MONITOR_DATA: 'discordMonitorData',
  SYSTEM_LOGS: 'systemLogs',
  POSITION_RUNTIME: 'positionRuntime',
  POSITION_STATS: 'positionStats',
  LIVE_PRICE: 'livePrice',
  AVAILABLE_LIST_OBJECTS: 'availableListObjects',
  OFFICIAL_NOTICES: 'officialNotices',
})

export const FRONTEND_POLLING_DEFAULTS = Object.freeze({
  [FRONTEND_POLLING_KEYS.HEALTH_CHECK]: 5000,
  [FRONTEND_POLLING_KEYS.TELEGRAM_HEALTH_CHECK]: 5000,
  [FRONTEND_POLLING_KEYS.TWITTER_HEALTH_CHECK]: 5000,
  [FRONTEND_POLLING_KEYS.DISCORD_HEALTH_CHECK]: 5000,
  [FRONTEND_POLLING_KEYS.GLOBAL_TASKS]: 1000,
  [FRONTEND_POLLING_KEYS.TELEGRAM_MONITOR_DATA]: 2000,
  [FRONTEND_POLLING_KEYS.TWITTER_MONITOR_DATA]: 2000,
  [FRONTEND_POLLING_KEYS.DISCORD_MONITOR_DATA]: 2000,
  [FRONTEND_POLLING_KEYS.SYSTEM_LOGS]: 1000,
  [FRONTEND_POLLING_KEYS.POSITION_RUNTIME]: 5000,
  [FRONTEND_POLLING_KEYS.POSITION_STATS]: 2000,
  [FRONTEND_POLLING_KEYS.LIVE_PRICE]: 2000,
  [FRONTEND_POLLING_KEYS.AVAILABLE_LIST_OBJECTS]: 1000,
  [FRONTEND_POLLING_KEYS.OFFICIAL_NOTICES]: 60,
})

export const FRONTEND_POLLING_ITEMS = Object.freeze([
  {
    key: FRONTEND_POLLING_KEYS.HEALTH_CHECK,
    labelKey: 'ui.app.text.settings_general_polling_health_check_label',
    tooltipKey: 'ui.app.text.settings_general_polling_health_check_tooltip',
  },
  {
    key: FRONTEND_POLLING_KEYS.TWITTER_HEALTH_CHECK,
    labelKey: 'ui.app.text.settings_general_polling_twitter_health_check_label',
    tooltipKey: 'ui.app.text.settings_general_polling_twitter_health_check_tooltip',
    requiresTwitterMonitorEnabled: true,
  },
  {
    key: FRONTEND_POLLING_KEYS.DISCORD_HEALTH_CHECK,
    labelKey: 'ui.app.text.settings_general_polling_discord_health_check_label',
    tooltipKey: 'ui.app.text.settings_general_polling_discord_health_check_tooltip',
    requiresDiscordMonitorEnabled: true,
  },
  {
    key: FRONTEND_POLLING_KEYS.TELEGRAM_HEALTH_CHECK,
    labelKey: 'ui.app.text.settings_general_polling_telegram_health_check_label',
    tooltipKey: 'ui.app.text.settings_general_polling_telegram_health_check_tooltip',
    requiresTelegramMonitorEnabled: true,
  },
  {
    key: FRONTEND_POLLING_KEYS.GLOBAL_TASKS,
    labelKey: 'ui.app.text.settings_general_polling_global_tasks_label',
    tooltipKey: 'ui.app.text.settings_general_polling_global_tasks_tooltip',
  },
  {
    key: FRONTEND_POLLING_KEYS.TWITTER_MONITOR_DATA,
    labelKey: 'ui.app.text.settings_general_polling_twitter_monitor_data_label',
    tooltipKey: 'ui.app.text.settings_general_polling_twitter_monitor_data_tooltip',
    requiresTwitterMonitorEnabled: true,
  },
  {
    key: FRONTEND_POLLING_KEYS.DISCORD_MONITOR_DATA,
    labelKey: 'ui.app.text.settings_general_polling_discord_monitor_data_label',
    tooltipKey: 'ui.app.text.settings_general_polling_discord_monitor_data_tooltip',
    requiresDiscordMonitorEnabled: true,
  },
  {
    key: FRONTEND_POLLING_KEYS.TELEGRAM_MONITOR_DATA,
    labelKey: 'ui.app.text.settings_general_polling_telegram_monitor_data_label',
    tooltipKey: 'ui.app.text.settings_general_polling_telegram_monitor_data_tooltip',
    requiresTelegramMonitorEnabled: true,
  },
  {
    key: FRONTEND_POLLING_KEYS.POSITION_RUNTIME,
    labelKey: 'ui.app.text.settings_general_polling_position_runtime_label',
    tooltipKey: 'ui.app.text.settings_general_polling_position_runtime_tooltip',
  },
  {
    key: FRONTEND_POLLING_KEYS.POSITION_STATS,
    labelKey: 'ui.app.text.settings_general_polling_position_stats_label',
    tooltipKey: 'ui.app.text.settings_general_polling_position_stats_tooltip',
  },
  {
    key: FRONTEND_POLLING_KEYS.LIVE_PRICE,
    labelKey: 'ui.app.text.settings_general_polling_live_price_label',
    tooltipKey: 'ui.app.text.settings_general_polling_live_price_tooltip',
  },
  {
    key: FRONTEND_POLLING_KEYS.AVAILABLE_LIST_OBJECTS,
    labelKey: 'ui.app.text.settings_general_polling_available_list_objects_label',
    tooltipKey: 'ui.app.text.settings_general_polling_available_list_objects_tooltip',
  },
  {
    key: FRONTEND_POLLING_KEYS.SYSTEM_LOGS,
    labelKey: 'ui.app.text.settings_general_polling_system_logs_label',
    tooltipKey: 'ui.app.text.settings_general_polling_system_logs_tooltip',
  },
  {
    key: FRONTEND_POLLING_KEYS.OFFICIAL_NOTICES,
    labelKey: 'ui.notification_center.polling_label',
    tooltipKey: 'ui.notification_center.polling_tooltip',
    unitKey: 'ui.notification_center.polling_unit',
    inlineInfo: true,
  },
])

const sanitizeFrontendPollingInput = (rawValue) => String(rawValue ?? '').replace(/[^\d]/g, '')

export const normalizeFrontendPollingOverrides = (rawValue) => {
  const source = rawValue && typeof rawValue === 'object' ? rawValue : {}
  const nextOverrides = {}

  Object.keys(FRONTEND_POLLING_DEFAULTS).forEach((key) => {
    const sanitized = sanitizeFrontendPollingInput(source[key] ?? '')
    if (!sanitized) return
    const parsed = Number.parseInt(sanitized, 10)
    if (!Number.isFinite(parsed) || parsed <= 0) return
    nextOverrides[key] = String(parsed)
  })

  return nextOverrides
}

const readFrontendPollingOverrides = () => {
  if (typeof localStorage === 'undefined') return {}

  try {
    const rawValue = localStorage.getItem(FRONTEND_POLLING_SETTINGS_STORAGE_KEY)
    if (!rawValue) return {}
    return normalizeFrontendPollingOverrides(JSON.parse(rawValue))
  } catch {
    return {}
  }
}

const persistFrontendPollingOverrides = (overrides) => {
  localStorage.setItem(
    FRONTEND_POLLING_SETTINGS_STORAGE_KEY,
    JSON.stringify(normalizeFrontendPollingOverrides(overrides)),
  )
}

const emitFrontendPollingSettingsUpdated = (changedKeys = []) => {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, {
      detail: {
        changedKeys: Array.isArray(changedKeys) ? changedKeys : [],
      },
    }),
  )
}

const frontendPollingOverrides = ref(readFrontendPollingOverrides())

export const getFrontendPollingIntervalMs = (key) => {
  const parsed = Number.parseInt(frontendPollingOverrides.value?.[key] || '', 10)
  const interval = Number.isFinite(parsed) && parsed > 0 ? parsed : FRONTEND_POLLING_DEFAULTS[key] || 1000
  return key === FRONTEND_POLLING_KEYS.OFFICIAL_NOTICES ? interval * 60_000 : interval
}

export function useFrontendPollingSettings() {
  const frontendPollingItems = computed(() =>
    FRONTEND_POLLING_ITEMS.map((item) => ({
      ...item,
      value: frontendPollingOverrides.value[item.key] || '',
      defaultValue: FRONTEND_POLLING_DEFAULTS[item.key] || 1000,
    })),
  )

  const replaceFrontendPollingOverrides = (values) => {
    const nextOverrides = normalizeFrontendPollingOverrides(values)
    const changedKeys = Object.keys(FRONTEND_POLLING_DEFAULTS)
      .filter((key) => frontendPollingOverrides.value[key] !== nextOverrides[key])
    if (changedKeys.length === 0) return
    frontendPollingOverrides.value = nextOverrides
    persistFrontendPollingOverrides(nextOverrides)
    emitFrontendPollingSettingsUpdated(changedKeys)
  }

  const setFrontendPollingOverride = (key, rawValue) => {
    if (!Object.hasOwn(FRONTEND_POLLING_DEFAULTS, key)) return
    replaceFrontendPollingOverrides({ ...frontendPollingOverrides.value, [key]: rawValue })
  }

  return {
    frontendPollingOverrides,
    frontendPollingItems,
    setFrontendPollingOverride,
    replaceFrontendPollingOverrides,
  }
}
