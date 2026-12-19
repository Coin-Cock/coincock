const EPSILON = 1e-10

export const parseMarketRuleNumber = (value, fallback = 0) => {
  const numeric = Number(value)
  return Number.isFinite(numeric) ? numeric : fallback
}

export const resolveMarketRuleExchangeId = (selectedAccount) =>
  String(selectedAccount || '')
    .split('/')[0]
    .trim()
    .toLowerCase()

export const usesStepOnlyMinQtyRule = (exchangeId) =>
  ['okx', 'gateio', 'gate'].includes(String(exchangeId || '').trim().toLowerCase())

export const resolveMarketRuleMinNotional = (exchangeId, minNotional) => {
  const numeric = parseMarketRuleNumber(minNotional, 0)
  if (numeric > 0) return numeric
  return String(exchangeId || '').trim().toLowerCase() === 'hyperliquid' ? 10 : 0
}

export const hasActiveMarketRules = ({ exchangeId, stepSize, minNotional }) => {
  const normalizedStepSize = parseMarketRuleNumber(stepSize, 0)
  if (!(normalizedStepSize > 0)) return false
  if (usesStepOnlyMinQtyRule(exchangeId)) return true
  return resolveMarketRuleMinNotional(exchangeId, minNotional) > 0
}

export const roundCoinQtyDown = (rawCoinQty, stepSize) => {
  const qty = parseMarketRuleNumber(rawCoinQty, 0)
  const step = parseMarketRuleNumber(stepSize, 0)
  if (!(qty > 0)) return 0
  if (!(step > 0)) return qty
  return Math.floor((qty + EPSILON) / step) * step
}

export const roundCoinQtyUp = (rawCoinQty, stepSize) => {
  const qty = parseMarketRuleNumber(rawCoinQty, 0)
  const step = parseMarketRuleNumber(stepSize, 0)
  if (!(qty > 0)) return 0
  if (!(step > 0)) return qty
  return Math.ceil(qty / step - EPSILON) * step
}

export const getRequiredQtyForPrice = ({ exchangeId, stepSize, minNotional, price }) => {
  const normalizedStepSize = parseMarketRuleNumber(stepSize, 0)
  if (!(normalizedStepSize > 0)) return 0
  if (usesStepOnlyMinQtyRule(exchangeId)) return normalizedStepSize

  const normalizedPrice = parseMarketRuleNumber(price, 0)
  const resolvedMinNotional = resolveMarketRuleMinNotional(exchangeId, minNotional)
  if (!(normalizedPrice > 0) || !(resolvedMinNotional > 0)) return 0
  const minNotionalQty = roundCoinQtyUp(resolvedMinNotional / normalizedPrice, normalizedStepSize)
  return Math.max(minNotionalQty, normalizedStepSize)
}

export const alignInputToCoinQty = ({
  exchangeId,
  stepSize,
  minNotional,
  price,
  inputAmount,
  orderMode = 'BY_QUOTE',
}) => {
  const normalizedOrderMode = String(orderMode || '').trim().toUpperCase()
  const normalizedInputAmount = parseMarketRuleNumber(inputAmount, 0)
  const normalizedPrice = parseMarketRuleNumber(price, 0)
  const normalizedStepSize = parseMarketRuleNumber(stepSize, 0)
  const requiredQty = getRequiredQtyForPrice({
    exchangeId,
    stepSize: normalizedStepSize,
    minNotional,
    price: normalizedPrice,
  })

  if (!(normalizedInputAmount > 0)) {
    return { coinQty: 0, requiredQty, minRequiredQuote: requiredQty * normalizedPrice }
  }

  if (normalizedOrderMode === 'BY_BASE') {
    const coinQty = normalizedStepSize > 0
      ? roundCoinQtyDown(normalizedInputAmount, normalizedStepSize)
      : normalizedInputAmount
    if (requiredQty > 0 && coinQty + EPSILON < requiredQty) {
      return { coinQty: 0, requiredQty, minRequiredQuote: requiredQty * normalizedPrice }
    }
    return { coinQty, requiredQty, minRequiredQuote: requiredQty * normalizedPrice }
  }

  if (!(normalizedPrice > 0)) {
    return { coinQty: 0, requiredQty, minRequiredQuote: requiredQty * normalizedPrice }
  }

  const rawCoinQty = normalizedInputAmount / normalizedPrice
  const coinQty = normalizedStepSize > 0
    ? roundCoinQtyDown(rawCoinQty, normalizedStepSize)
    : rawCoinQty
  if (requiredQty > 0 && coinQty + EPSILON < requiredQty) {
    return { coinQty: 0, requiredQty, minRequiredQuote: requiredQty * normalizedPrice }
  }
  return { coinQty, requiredQty, minRequiredQuote: requiredQty * normalizedPrice }
}
