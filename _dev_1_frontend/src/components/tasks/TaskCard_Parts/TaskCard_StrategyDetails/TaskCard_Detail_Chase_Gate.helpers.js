import { tGlobal } from '@/i18n'
import { fmtPrice } from '@/components/tasks/taskDisplayFormatters'

export const isGateNativeChaseTask = (task) => {
  const params = task?.params || {}
  if (task?.strategy_name !== 'chase' || params.executionVenue !== 'EXCHANGE' ||
    params.executionMode === 'MARKET' || params.marketType !== 'FUTURES') return false
  const exchange = String(params.exchange || params.exchange_id || params.account_desc || '').toLowerCase()
  return exchange.includes('gate')
}

export const getGateChaseStopLabel = (task) => tGlobal(task.params.gateNativeStopType === 'PRICE'
  ? 'strategy.strategy_chase.text.gate_task_price_boundary_label'
  : 'strategy.strategy_chase.text.gate_task_distance_label')

export const getGateChaseStopValue = (task) => {
  if (task.params.gateNativeStopType === 'NONE') return tGlobal('strategy.strategy_chase.text.none')
  const value = Number(task.params.gateNativeStopValue)
  if (!Number.isFinite(value) || value <= 0) return tGlobal('strategy.strategy_chase.text.none')
  return task.params.gateNativeStopType === 'PRICE' ? fmtPrice(value)
    : tGlobal('strategy.strategy_chase.text.gate_distance_value', { p0: fmtPrice(value) })
}

export const getGateChaseTargetText = (task) => {
  const params = task.params
  if (params.gateNativeChaseObject !== 'BBO_DISTANCE') return tGlobal('ui.task_card.text.exchange_native_bbo_price')
  return tGlobal(params.gateNativeChaseType === 'RATIO'
    ? 'ui.task_card.text.exchange_native_bbo_distance_ratio'
    : 'ui.task_card.text.exchange_native_bbo_distance_usd', { p0: fmtPrice(params.gateNativeChaseValue) })
}
