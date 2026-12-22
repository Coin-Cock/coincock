const ALERT_TASK_NOTIFICATION_PREFS_STORAGE_KEY = 'alert_task_notification_overrides'
export const ALERT_TASK_NOTIFICATION_PREFS_UPDATED_EVENT =
  'alert-task-notification-prefs-updated'

const ALERT_TASK_NOTIFICATION_DEFAULTS = Object.freeze({
  enableAudio: true,
  enableNotify: false,
})

const ALERT_TASK_NOTIFICATION_KEYS = Object.freeze(['enableAudio', 'enableNotify'])

const normalizeTaskId = (value) => String(value ?? '').trim()

const parseBool = (value, fallback = false) => {
  if (typeof value === 'boolean') return value
  if (value === undefined || value === null || value === '') return fallback
  return String(value).trim().toLowerCase() === 'true'
}

const canUseStorage = () => typeof localStorage !== 'undefined'

const normalizeOverrideEntry = (value) => {
  const rawEntry = value && typeof value === 'object' ? value : {}
  const normalized = {}

  ALERT_TASK_NOTIFICATION_KEYS.forEach((key) => {
    if (!Object.prototype.hasOwnProperty.call(rawEntry, key)) return
    normalized[key] = parseBool(rawEntry[key], ALERT_TASK_NOTIFICATION_DEFAULTS[key])
  })

  return normalized
}

const readAlertTaskNotificationOverrideMap = () => {
  if (!canUseStorage()) return {}

  try {
    const rawValue = localStorage.getItem(ALERT_TASK_NOTIFICATION_PREFS_STORAGE_KEY)
    if (!rawValue) return {}

    const parsed = JSON.parse(rawValue)
    if (!parsed || typeof parsed !== 'object') return {}

    return Object.fromEntries(
      Object.entries(parsed).reduce((entries, [taskId, value]) => {
        const normalizedTaskId = normalizeTaskId(taskId)
        if (!normalizedTaskId) return entries

        const normalizedEntry = normalizeOverrideEntry(value)
        if (Object.keys(normalizedEntry).length <= 0) return entries

        entries.push([normalizedTaskId, normalizedEntry])
        return entries
      }, []),
    )
  } catch {
    return {}
  }
}

const dispatchAlertTaskNotificationPrefsUpdated = (taskId) => {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent(ALERT_TASK_NOTIFICATION_PREFS_UPDATED_EVENT, {
      detail: { taskId: normalizeTaskId(taskId) },
    }),
  )
}

const persistAlertTaskNotificationOverrideMap = (nextMap, taskId = '') => {
  if (!canUseStorage()) return

  const sanitizedMap = Object.fromEntries(
    Object.entries(nextMap || {}).reduce((entries, [currentTaskId, value]) => {
      const normalizedTaskId = normalizeTaskId(currentTaskId)
      if (!normalizedTaskId) return entries

      const normalizedEntry = normalizeOverrideEntry(value)
      if (Object.keys(normalizedEntry).length <= 0) return entries

      entries.push([normalizedTaskId, normalizedEntry])
      return entries
    }, []),
  )

  try {
    if (Object.keys(sanitizedMap).length <= 0) {
      localStorage.removeItem(ALERT_TASK_NOTIFICATION_PREFS_STORAGE_KEY)
    } else {
      localStorage.setItem(
        ALERT_TASK_NOTIFICATION_PREFS_STORAGE_KEY,
        JSON.stringify(sanitizedMap),
      )
    }
  } catch {
    return
  }

  dispatchAlertTaskNotificationPrefsUpdated(taskId)
}

const resolveAlertTaskBaseNotificationValue = (task, key) => {
  const params = task?.params || {}
  const notifications = task?.notifications || {}
  const fallback = ALERT_TASK_NOTIFICATION_DEFAULTS[key]

  if (Object.prototype.hasOwnProperty.call(params, key)) {
    return parseBool(params[key], fallback)
  }

  const notificationKey = key === 'enableAudio' ? 'audio' : 'notify'
  if (Object.prototype.hasOwnProperty.call(notifications, notificationKey)) {
    return parseBool(notifications[notificationKey], fallback)
  }

  return fallback
}

export const resolveAlertTaskNotificationPrefs = (task) => {
  const taskId = normalizeTaskId(task?.task_id)
  const overrideMap = readAlertTaskNotificationOverrideMap()
  const overrideEntry = taskId ? normalizeOverrideEntry(overrideMap[taskId]) : {}

  return {
    enableAudio: Object.prototype.hasOwnProperty.call(overrideEntry, 'enableAudio')
      ? overrideEntry.enableAudio
      : resolveAlertTaskBaseNotificationValue(task, 'enableAudio'),
    enableNotify: Object.prototype.hasOwnProperty.call(overrideEntry, 'enableNotify')
      ? overrideEntry.enableNotify
      : resolveAlertTaskBaseNotificationValue(task, 'enableNotify'),
  }
}

export function readAlertNotificationOverrides() {
  return Object.fromEntries(Object.entries(readAlertTaskNotificationOverrideMap())
    .filter(([, prefs]) => Object.prototype.hasOwnProperty.call(prefs, 'enableNotify'))
    .map(([taskId, prefs]) => [taskId, prefs.enableNotify]))
}

export const setAlertTaskNotificationOverride = (taskId, key, value) => {
  const normalizedTaskId = normalizeTaskId(taskId)
  if (!normalizedTaskId || !ALERT_TASK_NOTIFICATION_KEYS.includes(key)) return

  const nextMap = readAlertTaskNotificationOverrideMap()
  nextMap[normalizedTaskId] = {
    ...nextMap[normalizedTaskId],
    [key]: parseBool(value, ALERT_TASK_NOTIFICATION_DEFAULTS[key]),
  }
  persistAlertTaskNotificationOverrideMap(nextMap, normalizedTaskId)
}
