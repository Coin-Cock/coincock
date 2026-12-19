const normalizeUpperText = (value) => String(value || '').trim().toUpperCase()

const getTaskStrategyName = (task) => String(task?.strategy_name || '').trim().toLowerCase()
const getTaskParam = (task, ...keys) => {
  const params = task?.params || {}
  for (const key of keys) {
    const value = params[key] ?? task?.[key]
    if (value !== undefined && value !== null && value !== '') return value
  }
  return ''
}

export const getTaskDisplayStrategyName = (task) => {
  const strategyName = getTaskStrategyName(task)
  if (!strategyName) return ''

  if (
    ['chase', 'pm_chase'].includes(strategyName) &&
    normalizeUpperText(getTaskParam(task, 'executionMode', 'execution_mode')) === 'MARKET'
  ) {
    return 'market'
  }

  if (
    ['limit', 'limit_in_exchange'].includes(strategyName) &&
    normalizeUpperText(getTaskParam(task, 'limitExecutionMode', 'limit_execution_mode')) === 'MARKET'
  ) {
    return 'market'
  }

  return strategyName
}
