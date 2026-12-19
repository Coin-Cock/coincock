import { fmtPrice } from '@/components/tasks/taskDisplayFormatters'

const normalizeUpperText = (value, fallback = '') =>
  String(value ?? fallback)
    .trim()
    .toUpperCase()

const toFiniteNumber = (value) => {
  const num = Number(value)
  return Number.isFinite(num) ? num : NaN
}

const hasPositiveValue = (value) => {
  const num = toFiniteNumber(value)
  return Number.isFinite(num) && num > 0
}

export const isTaskMarketIocMode = (task) => {
  const params = task?.params || {}
  const strategyName = String(task?.strategy_name || '').trim().toLowerCase()
  if (strategyName === 'chase') {
    return normalizeUpperText(params.executionMode) === 'MARKET'
  }
  if (strategyName === 'limit_in_exchange') {
    return normalizeUpperText(params.limitExecutionMode || params.limit_execution_mode) === 'MARKET'
  }
  return false
}

export const getTaskMarketIocSlippageDisplay = (task) => {
  const params = task?.params || {}
  const strategyName = String(task?.strategy_name || '').trim().toLowerCase()

  let rawType = 'NONE'
  let rawValue = ''
  if (strategyName === 'chase') {
    rawType = normalizeUpperText(params.chaseStopType, 'NONE')
    rawValue = params.chaseStopValue
  } else if (strategyName === 'limit_in_exchange') {
    rawType = normalizeUpperText(params.marketSlippageType || params.market_slippage_type, 'NONE')
    rawValue = params.marketSlippageValue ?? params.market_slippage_value
  }

  if (!['DISTANCE', 'RATIO'].includes(rawType) || !hasPositiveValue(rawValue)) {
    return '--'
  }

  const unit = rawType === 'RATIO' ? '%' : 'USD'
  return `${fmtPrice(rawValue)} ${unit}`
}

export const getTaskMarketIocLimitPriceDisplay = (task) => {
  const params = task?.params || {}
  const stats = task?.realtime_stats || {}
  const raw = stats.limit_price ?? params.limitPrice ?? params.price
  if (!hasPositiveValue(raw)) return '--'
  return fmtPrice(raw)
}
