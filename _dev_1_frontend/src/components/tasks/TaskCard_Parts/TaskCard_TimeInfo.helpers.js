import { isAlertTask, isAlertExpiredAtStart, getAlertTaskEndTimestamp, getAlertCountdownTooltipKey } from '@/components/strategies/alert/alertLifetime'
import { formatDateTimeInAppTimeZone, getDateTimeTimestamp } from '@/utils/appDateTime'

const TWAP_STRATEGIES = new Set(['twap', 'pm_twap'])
const TWBP_STRATEGIES = new Set(['twbp', 'pm_twbp'])

const normalizeStrategyName = (task) => String(task?.strategy_name || '').trim().toLowerCase()

export const isTwapStrategy = (task) => TWAP_STRATEGIES.has(normalizeStrategyName(task))

export const isTwbpStrategy = (task) => TWBP_STRATEGIES.has(normalizeStrategyName(task))

export const fmtTime = (tStr) => {
  return formatDateTimeInAppTimeZone(tStr, {
    fallback: '--',
    replaceDateSlashes: true,
  })
}

const TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL'])

const formatCountdown = (ms) => {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000))
  const hours = Math.floor(totalSeconds / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = totalSeconds % 60
  return [hours, minutes, seconds].map((value) => String(value).padStart(2, '0')).join(':')
}

const getCreationTimestamp = (task) => getDateTimeTimestamp(task?.creation_time)

const getStartTimestamp = (task) => getDateTimeTimestamp(task?.start_time)

const getActiveTaskEndTime = (task) => {
  const durationHours = Number.parseFloat(task?.params?.duration)
  if (!(durationHours > 0)) return null

  const durationMs = durationHours * 3600 * 1000
  if (task.status === 'WAITING' && Number.parseFloat(task.params.delayHours) > 0) {
    const createdAt = getCreationTimestamp(task)
    if (createdAt === null) return null
    const delayMs = Number.parseFloat(task.params.delayHours) * 3600 * 1000
    return createdAt + delayMs + durationMs
  }

  const startedAt = getStartTimestamp(task)
  if (startedAt !== null) return startedAt + durationMs
  if (task.status === 'WAITING') return null

  const createdAt = getCreationTimestamp(task)
  return createdAt === null ? null : createdAt + durationMs
}

export const getEndTimeInfo = (task, nowTs) => {
  if (!task?.params) return { dateTime: '--', countdown: '' }

  if (TERMINAL_STATUSES.has(task.status)) {
    return { dateTime: task.end_time ? fmtTime(task.end_time) : '--', countdown: '', isError: isAlertExpiredAtStart(task) }
  }

  if (!isTwapStrategy(task) && !isTwbpStrategy(task) && !isAlertTask(task)) {
    return { dateTime: '--', countdown: '' }
  }

  const endTime = isAlertTask(task) ? getAlertTaskEndTimestamp(task) : getActiveTaskEndTime(task)
  if (!endTime) return { dateTime: '--', countdown: '' }

  return {
    dateTime: fmtTime(new Date(endTime)),
    countdown: formatCountdown(endTime - nowTs),
    countdownTooltipKey: getAlertCountdownTooltipKey(task),
  }
}
