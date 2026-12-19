import { isAveragePriceAlert, getAveragePriceAlertEndTimestamp } from './alertAveragePrice'

export const isAlertTask = (task) =>
  ['alert', 'pm_alert'].includes(String(task?.strategy_name || '').toLowerCase())

export const isAlertExpiredAtStart = (task) =>
  isAlertTask(task) && task.status === 'FAILED' && task.alert_start_expired === true

export const getAlertCountdownTooltipKey = (task) =>
  isAlertTask(task) ? 'ui.task_card.tooltip.alert_remaining_validity' : ''

export const getAlertTaskEndTimestamp = (task) => {
  if (!isAlertTask(task)) return null
  if (isAveragePriceAlert(task)) return getAveragePriceAlertEndTimestamp(task)
  const deadline = Number(task.alert_expiry_end_ts)
  return Number.isFinite(deadline) && deadline > 0 ? deadline * 1000 : null
}
