import { getDateTimeTimestamp } from '@/utils/appDateTime'

export const isAveragePriceAlert = (task) =>
  ['alert', 'pm_alert'].includes(String(task?.strategy_name || '').toLowerCase()) &&
  ['AVERAGE', 'PM_AVERAGE'].includes(String(task?.params?.alertMode || '').toUpperCase())

export const getAveragePriceAlertEndTimestamp = (task) => {
  if (!isAveragePriceAlert(task) || task.status === 'WAITING') return null
  const deadline = Number(task?.realtime_stats?.average_end_ts)
  if (Number.isFinite(deadline) && deadline > 0) return deadline * 1000
  const started = getDateTimeTimestamp(task.start_time)
  const duration = Number(task.params.averageWindowSeconds)
  return started !== null && duration > 0 ? started + duration * 1000 : null
}
