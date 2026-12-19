import { roundCoinQtyDown } from '../../../composables/market/marketRuleConstraints.js'

export const resolveFlipEstimatePrice = ({ currentPrice, triggerPrice, triggerCondition }) => {
  const current = Number(currentPrice)
  const trigger = Number(triggerPrice)
  const hasCurrent = Number.isFinite(current) && current > 0
  if (!(Number.isFinite(trigger) && trigger > 0)) return hasCurrent ? current : 0
  if (hasCurrent && (
    (triggerCondition === '<=' && current <= trigger) ||
    (triggerCondition === '>=' && current >= trigger)
  )) return current
  return trigger
}

// 与合约任务一致：接管持仓只校验数量步长，开仓按交易所校验最小金额。
export const calculateFlipStopLoss = ({
  exchangeId, futuresAction, orderMode, amount, price, stopLossPrice, stepSize, minNotional,
}) => {
  const values = [amount, price, stopLossPrice, stepSize].map(Number)
  if (!values.every((value) => Number.isFinite(value) && value > 0)) return null
  const [inputAmount, referencePrice, stopPrice, step] = values
  const quantity = roundCoinQtyDown(
    orderMode === 'BY_BASE' ? inputAmount : inputAmount / referencePrice,
    step,
  )
  if (!(quantity > 0)) return null
  const needsMinNotional = futuresAction !== 'CLOSE' &&
    ['binance', 'bn', 'bybit', 'bitget', 'hyperliquid', 'hl'].includes(exchangeId)
  if (needsMinNotional) {
    const minimum = Number(minNotional)
    if (!Number.isFinite(minimum) || minimum <= 0 || quantity * referencePrice + 1e-10 < minimum) return null
  }
  return Math.abs(referencePrice - stopPrice) * quantity
}
