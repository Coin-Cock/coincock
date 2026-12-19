import {
  parseMarketRuleNumber,
  resolveMarketRuleExchangeId,
  resolveMarketRuleMinNotional,
} from '@/composables/market/marketRuleConstraints'
import {
  SCALED_SMART_ALGORITHM,
  normalizeScaledFuturesAction,
  normalizeScaledMarketType,
  resolveScaledSmartRuleProfile,
} from '@/composables/plan/scaledSmartRuleProfile'

const EPSILON = 1e-10
const MAX_SMART_SLOT_SCAN = 800

const toFiniteNumber = (value, fallback = 0) => {
  const n = Number(value)
  return Number.isFinite(n) ? n : fallback
}

const toPositiveNumber = (value, fallback = 0) => {
  const n = toFiniteNumber(value, fallback)
  return n > 0 ? n : fallback
}

const clampExponent = (exp) => {
  if (!Number.isFinite(exp)) return 0
  return Math.max(-12, Math.min(12, Math.trunc(exp)))
}

const getLeastNonZeroExponent = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric === 0) return 0

  let scaled = Math.abs(numeric)
  let shift = 0
  while (shift < 12 && Math.abs(Math.round(scaled) - scaled) > 1e-12) {
    scaled *= 10
    shift += 1
  }

  let intScaled = Math.round(scaled)
  if (!Number.isFinite(intScaled) || intScaled === 0) return -shift

  let trailingZeros = 0
  while (intScaled % 10 === 0) {
    intScaled = Math.floor(intScaled / 10)
    trailingZeros += 1
  }

  return trailingZeros - shift
}

const getPrecisionStep = (amount, extraPrecisionDigits = 0) => {
  const safeExtra = Math.max(0, Math.trunc(Number(extraPrecisionDigits) || 0))
  const leastExponent = getLeastNonZeroExponent(amount)
  const stepExponent = clampExponent(leastExponent - safeExtra)
  return 10 ** stepExponent
}

const quantizeDownByStep = (value, step) => {
  if (!Number.isFinite(value) || !Number.isFinite(step) || step <= 0) return value
  const floored = Math.floor((value + Number.EPSILON) / step) * step
  const decimals = step < 1 ? Math.max(0, Math.min(12, Math.round(-Math.log10(step)))) : 0
  return Number.parseFloat(floored.toFixed(decimals))
}

const snapDownToStep = (value, step) => {
  if (!Number.isFinite(value) || !Number.isFinite(step) || step <= 0) return value
  return Math.floor((value + EPSILON) / step) * step
}

const snapUpToStep = (value, step) => {
  if (!Number.isFinite(value) || !Number.isFinite(step) || step <= 0) return value
  return Math.ceil((value - EPSILON) / step) * step
}

const toReadableNumber = (value) => {
  if (!Number.isFinite(value)) return 0
  return Number.parseFloat(Number(value).toPrecision(12))
}

const buildPriceSeries = (minPrice, maxPrice, count) => {
  const min = toFiniteNumber(minPrice, NaN)
  const max = toFiniteNumber(maxPrice, NaN)
  if (!Number.isFinite(min) || !Number.isFinite(max) || count <= 0) return []

  const prices = []
  const step = count > 1 ? (max - min) / (count - 1) : 0
  for (let i = 0; i < count; i += 1) {
    prices.push(Number.parseFloat((min + step * i).toPrecision(10)))
  }
  return prices
}

const normalizeSmartRules = (rules = {}) => {
  const exchangeId = resolveMarketRuleExchangeId(rules.exchangeId || '')
  const marketType = normalizeScaledMarketType(rules.marketType)
  const futuresAction = normalizeScaledFuturesAction(rules.futuresAction || rules.action)
  const stepSize = parseMarketRuleNumber(rules.stepSize, 0)
  const rawMinNotional = parseMarketRuleNumber(rules.minNotional, 0)
  const minSize = parseMarketRuleNumber(rules.minSize, 0)
  const predictionMarketProviderId = String(
    rules.predictionMarketProviderId || rules.providerId || rules.provider_id || '',
  )
    .trim()
    .toLowerCase()
  const minQtyCandidate = [
    rules.minQty,
    rules.min_quantity,
    rules.minOrderQty,
    rules.min_order_qty,
  ]
    .map((v) => toPositiveNumber(v, 0))
    .find((v) => v > 0)

  const profile = resolveScaledSmartRuleProfile({
    exchangeId,
    marketType,
    futuresAction,
    segmentParamMode: rules.segmentParamMode,
    predictionMarketProviderId,
  })
  const resolvedMinNotional = resolveMarketRuleMinNotional(exchangeId, rawMinNotional)

  return {
    stepSize,
    minNotional: resolvedMinNotional,
    minSize,
    minQty: minQtyCandidate || 0,
    exchangeId,
    marketType,
    futuresAction,
    predictionMarketProviderId,
    algorithm: profile.algorithm,
    isActive:
      profile.algorithm === SCALED_SMART_ALGORITHM.C_MIN_SIZE_PLUS_STEP
        ? stepSize > 0 && minSize > 0
        : profile.algorithm === SCALED_SMART_ALGORITHM.B_STEP_ONLY
          ? stepSize > 0
          : profile.algorithm === SCALED_SMART_ALGORITHM.A_MIN_NOTIONAL_PLUS_STEP
            ? stepSize > 0 && resolvedMinNotional > 0
            : false,
  }
}

const resolveGeneralRequiredQty = (price, rules) => {
  const normalizedPrice = toPositiveNumber(price, 0)
  const resolvedMinNotional = toPositiveNumber(rules.minNotional, 0)
  const stepSize = toPositiveNumber(rules.stepSize, 0)
  if (stepSize <= 0) return 0
  if (!(normalizedPrice > 0) || !(resolvedMinNotional > 0)) return stepSize
  const minNotionalQty = snapUpToStep(resolvedMinNotional / normalizedPrice, stepSize)
  return toReadableNumber(Math.max(minNotionalQty, stepSize))
}

const resolveSlotMinBaseQty = (price, rules) => {
  if (rules.algorithm === SCALED_SMART_ALGORITHM.C_MIN_SIZE_PLUS_STEP) {
    const minSizeFloor = snapUpToStep(
      Math.max(rules.minSize || 0, rules.stepSize || 0),
      rules.stepSize || 0,
    )
    return toReadableNumber(Math.max(0, minSizeFloor))
  }

  if (rules.algorithm === SCALED_SMART_ALGORITHM.B_STEP_ONLY) {
    return toReadableNumber(Math.max(0, rules.stepSize || 0))
  }

  const requiredQty = resolveGeneralRequiredQty(price, rules)
  const floorQty = Math.max(rules.minQty || 0, requiredQty, rules.stepSize || 0)
  return toReadableNumber(Math.max(0, floorQty))
}

const getStepCost = (price, orderMode, stepSize) => {
  const step = toPositiveNumber(stepSize, 0)
  if (step <= 0) return 0
  if (orderMode === 'BY_BASE') return step
  return step * Math.max(0, toFiniteNumber(price, 0))
}

const calcCostByQty = (qty, price, orderMode) => {
  const q = toFiniteNumber(qty, 0)
  const p = toFiniteNumber(price, 0)
  if (orderMode === 'BY_BASE') return q
  return q * p
}

const calcTotalCost = (qtyList, prices, orderMode) => {
  let total = 0
  for (let i = 0; i < qtyList.length; i += 1) {
    total += calcCostByQty(qtyList[i], prices[i], orderMode)
  }
  return total
}

const createSlotsFromQty = (prices, qtyList, orderMode) => {
  const slots = []
  for (let i = 0; i < prices.length; i += 1) {
    const price = toReadableNumber(prices[i])
    const qty = toReadableNumber(qtyList[i])
    const quota = orderMode === 'BY_BASE' ? qty : toReadableNumber(qty * price)
    slots.push({
      index: i + 1,
      price,
      quota,
      isLocked: false,
      tasks: [],
    })
  }
  return slots
}

const logCombination = (n, k) => {
  const nn = Math.floor(n)
  const kk = Math.floor(k)
  if (!Number.isFinite(nn) || !Number.isFinite(kk)) return Number.NEGATIVE_INFINITY
  if (kk < 0 || nn < 0 || kk > nn) return Number.NEGATIVE_INFINITY
  if (kk === 0 || kk === nn) return 0

  const m = Math.min(kk, nn - kk)
  let acc = 0
  for (let i = 1; i <= m; i += 1) {
    acc += Math.log(nn - m + i) - Math.log(i)
  }
  return acc
}

const tryBuildSmartBaseline = ({
  minPrice,
  maxPrice,
  count,
  totalAmount,
  distMode,
  orderMode,
  smartRules,
}) => {
  if (count <= 0) return null
  const prices = buildPriceSeries(minPrice, maxPrice, count)
  if (prices.length !== count) return null

  const stepSize = toPositiveNumber(smartRules.stepSize, 0)
  if (stepSize <= 0) return null

  const minQtyList = prices.map((p) => resolveSlotMinBaseQty(p, smartRules))
  const qty = new Array(count).fill(0)

  if (distMode === 'FIXED') {
    const sharedQty = Math.max(...minQtyList)
    for (let i = 0; i < count; i += 1) qty[i] = sharedQty
  } else if (distMode === 'ASC') {
    qty[0] = minQtyList[0]
    for (let i = 1; i < count; i += 1) {
      const floor = Math.max(minQtyList[i], qty[i - 1] + stepSize)
      qty[i] = toReadableNumber(snapUpToStep(floor, stepSize))
    }
  } else if (distMode === 'DESC') {
    qty[count - 1] = minQtyList[count - 1]
    for (let i = count - 2; i >= 0; i -= 1) {
      const floor = Math.max(minQtyList[i], qty[i + 1] + stepSize)
      qty[i] = toReadableNumber(snapUpToStep(floor, stepSize))
    }
  } else {
    for (let i = 0; i < count; i += 1) qty[i] = minQtyList[i]
  }

  const baselineCost = calcTotalCost(qty, prices, orderMode)
  const total = toPositiveNumber(totalAmount, 0)
  if (baselineCost > total + EPSILON) return null

  return {
    count,
    prices,
    qty,
    stepSize,
    stepCostList: prices.map((p) => getStepCost(p, orderMode, stepSize)),
    remaining: Math.max(0, total - baselineCost),
  }
}

const applyGlobalStepRounds = (state, orderMode) => {
  const roundCost = state.stepCostList.reduce((sum, c) => sum + c, 0)
  if (!(roundCost > 0)) return

  const rounds = Math.floor((state.remaining + EPSILON) / roundCost)
  if (rounds <= 0) return

  const delta = rounds * state.stepSize
  for (let i = 0; i < state.qty.length; i += 1) {
    state.qty[i] = toReadableNumber(state.qty[i] + delta)
  }
  state.remaining = Math.max(0, state.remaining - rounds * roundCost)

  if (orderMode === 'BY_QUOTE') {
    const normalizedUsed = calcTotalCost(state.qty, state.prices, orderMode)
    const target = toPositiveNumber(state.totalAmount, 0)
    state.remaining = Math.max(0, target - normalizedUsed)
  }
}

const canGrowAsc = (qty, idx, stepSize) => {
  if (idx >= qty.length - 1) return true
  return qty[idx] + stepSize < qty[idx + 1] - EPSILON
}

const canGrowDesc = (qty, idx, stepSize) => {
  if (idx === 0) return true
  return qty[idx] + stepSize < qty[idx - 1] - EPSILON
}

const applyDirectionalResidual = (state, distMode) => {
  if (state.remaining <= 0) return

  let changed = true
  let guard = 0
  while (changed && guard < 2000) {
    changed = false
    guard += 1

    if (distMode === 'ASC') {
      for (let i = state.qty.length - 1; i >= 0; i -= 1) {
        const stepCost = state.stepCostList[i]
        if (!(stepCost > 0) || stepCost > state.remaining + EPSILON) continue
        if (!canGrowAsc(state.qty, i, state.stepSize)) continue
        state.qty[i] = toReadableNumber(state.qty[i] + state.stepSize)
        state.remaining = Math.max(0, state.remaining - stepCost)
        changed = true
      }
    } else {
      for (let i = 0; i < state.qty.length; i += 1) {
        const stepCost = state.stepCostList[i]
        if (!(stepCost > 0) || stepCost > state.remaining + EPSILON) continue
        if (!canGrowDesc(state.qty, i, state.stepSize)) continue
        state.qty[i] = toReadableNumber(state.qty[i] + state.stepSize)
        state.remaining = Math.max(0, state.remaining - stepCost)
        changed = true
      }
    }
  }
}

const applyRandomResidual = (state) => {
  if (state.remaining <= 0) return
  let guard = 0
  while (guard < 200000) {
    const candidates = []
    for (let i = 0; i < state.stepCostList.length; i += 1) {
      if (state.stepCostList[i] > 0 && state.stepCostList[i] <= state.remaining + EPSILON) {
        candidates.push(i)
      }
    }
    if (candidates.length === 0) break
    const chosen = candidates[Math.floor(Math.random() * candidates.length)]
    state.qty[chosen] = toReadableNumber(state.qty[chosen] + state.stepSize)
    state.remaining = Math.max(0, state.remaining - state.stepCostList[chosen])
    guard += 1
  }
}

const calcRandomVarietyScore = (baseline) => {
  const avgStepCost =
    baseline.stepCostList.reduce((sum, c) => sum + c, 0) / Math.max(1, baseline.stepCostList.length)
  if (!(avgStepCost > 0)) return Number.NEGATIVE_INFINITY
  const extraSteps = Math.max(0, Math.floor((baseline.remaining + EPSILON) / avgStepCost))
  return logCombination(extraSteps + baseline.count - 1, baseline.count - 1)
}

const resolveSmartSearchUpperBound = ({
  minPrice,
  maxPrice,
  totalAmount,
  orderMode,
  smartRules,
  fallbackCount,
}) => {
  const total = toPositiveNumber(totalAmount, 0)
  const minP = Math.max(EPSILON, Math.min(toFiniteNumber(minPrice, 0), toFiniteNumber(maxPrice, 0)))
  const maxP = Math.max(EPSILON, Math.max(toFiniteNumber(minPrice, 0), toFiniteNumber(maxPrice, 0)))

  let perSlotFloor = 0
  if (orderMode === 'BY_BASE') {
    if (smartRules.algorithm === SCALED_SMART_ALGORITHM.C_MIN_SIZE_PLUS_STEP) {
      perSlotFloor = Math.max(smartRules.stepSize || 0, smartRules.minSize || 0)
    } else if (smartRules.algorithm === SCALED_SMART_ALGORITHM.B_STEP_ONLY) {
      perSlotFloor = smartRules.stepSize || 0
    } else {
      const byNotional = smartRules.minNotional > 0 ? smartRules.minNotional / maxP : 0
      perSlotFloor = Math.max(smartRules.stepSize || 0, smartRules.minQty || 0, byNotional)
    }
  } else {
    const byMinQty = Math.max(smartRules.minQty || 0, smartRules.minSize || 0) * minP
    const byStep = (smartRules.stepSize || 0) * minP
    perSlotFloor = smartRules.algorithm === SCALED_SMART_ALGORITHM.C_MIN_SIZE_PLUS_STEP
      ? Math.max(byMinQty, byStep)
      : smartRules.algorithm === SCALED_SMART_ALGORITHM.B_STEP_ONLY
        ? byStep
        : Math.max(smartRules.minNotional || 0, byMinQty, byStep)
  }

  const roughMax = perSlotFloor > EPSILON ? Math.floor(total / perSlotFloor) : 0
  const seed = Math.max(roughMax, Math.floor(toPositiveNumber(fallbackCount, 0)))
  const upper = Math.max(1, Math.min(MAX_SMART_SLOT_SCAN, seed + 3))
  return upper
}

const findBestSmartBaseline = ({
  minPrice,
  maxPrice,
  totalAmount,
  distMode,
  orderMode,
  smartRules,
  fallbackCount,
}) => {
  const normalizedMode = String(distMode || 'FIXED')
    .trim()
    .toUpperCase()

  const upperBound = resolveSmartSearchUpperBound({
    minPrice,
    maxPrice,
    totalAmount,
    orderMode,
    smartRules,
    fallbackCount,
  })

  let best = null
  let bestScore = Number.NEGATIVE_INFINITY

  for (let count = 1; count <= upperBound; count += 1) {
    const baseline = tryBuildSmartBaseline({
      minPrice,
      maxPrice,
      count,
      totalAmount,
      distMode: normalizedMode,
      orderMode,
      smartRules,
    })
    if (!baseline) continue

    if (normalizedMode === 'RND') {
      const score = calcRandomVarietyScore(baseline)
      if (score > bestScore + EPSILON || (Math.abs(score - bestScore) <= EPSILON && (!best || count > best.count))) {
        best = baseline
        bestScore = score
      }
      continue
    }

    if (!best || count > best.count) best = baseline
  }

  return best
}

const generateSmartSlots = ({
  minPrice,
  maxPrice,
  totalAmount,
  distMode,
  orderMode,
  smartRules,
  fallbackCount,
}) => {
  const normalizedMode = String(distMode || 'FIXED')
    .trim()
    .toUpperCase()

  const best = findBestSmartBaseline({
    minPrice,
    maxPrice,
    totalAmount,
    distMode: normalizedMode,
    orderMode,
    smartRules,
    fallbackCount,
  })

  if (!best) return []

  const state = {
    ...best,
    qty: [...best.qty],
    totalAmount: toPositiveNumber(totalAmount, 0),
  }

  if (normalizedMode === 'RND') {
    applyRandomResidual(state)
  } else if (normalizedMode === 'FIXED') {
    applyGlobalStepRounds(state, orderMode)
  } else {
    applyGlobalStepRounds(state, orderMode)
    applyDirectionalResidual(state, normalizedMode)
  }

  return createSlotsFromQty(state.prices, state.qty, orderMode)
}

const generateClassicSlots = ({
  minPrice,
  maxPrice,
  count,
  totalAmount,
  distMode,
  options = {},
}) => {
  const slots = []
  if (count <= 0) return slots

  const min = toFiniteNumber(minPrice, NaN)
  const max = toFiniteNumber(maxPrice, NaN)
  const total = toFiniteNumber(totalAmount, NaN)
  if (!Number.isFinite(min) || !Number.isFinite(max) || !Number.isFinite(total)) return []

  const priceStep = count > 1 ? (max - min) / (count - 1) : 0
  const mode = String(distMode || 'FIXED')
    .trim()
    .toUpperCase()

  const weights = []
  if (mode === 'FIXED') {
    for (let i = 0; i < count; i += 1) weights.push(1)
  } else if (mode === 'ASC') {
    for (let i = 0; i < count; i += 1) weights.push(i + 1)
  } else if (mode === 'DESC') {
    for (let i = 0; i < count; i += 1) weights.push(count - i)
  } else if (mode === 'RND') {
    for (let i = 0; i < count; i += 1) weights.push(0.95 + Math.random() * 0.1)
  } else {
    for (let i = 0; i < count; i += 1) weights.push(1)
  }

  const totalWeight = weights.reduce((a, b) => a + b, 0)
  const baseAmountPerWeight = total / totalWeight
  const enablePrecisionModes = new Set(['RND', 'ASC', 'DESC'])
  const shouldQuantize = enablePrecisionModes.has(mode) && Number.isFinite(options?.extraPrecisionDigits)
  const quotaStep = shouldQuantize ? getPrecisionStep(totalAmount, options.extraPrecisionDigits) : null

  for (let i = 0; i < count; i += 1) {
    let p = min + priceStep * i
    p = Number.parseFloat(p.toPrecision(10))

    let amt = weights[i] * baseAmountPerWeight
    amt = Number.parseFloat(amt.toPrecision(10))
    if (quotaStep !== null) amt = quantizeDownByStep(amt, quotaStep)

    slots.push({
      index: i + 1,
      price: p,
      quota: amt,
      isLocked: false,
      tasks: [],
    })
  }

  return slots
}

export function useScaledAllocation() {
  const resolveSmartSlotCount = ({
    minPrice,
    maxPrice,
    totalAmount,
    distMode,
    orderMode = 'BY_QUOTE',
    smartRules = {},
    fallbackCount = 0,
  } = {}) => {
    const normalizedMode = String(distMode || 'FIXED')
      .trim()
      .toUpperCase()
    const normalizedOrderMode = String(orderMode || 'BY_QUOTE')
      .trim()
      .toUpperCase()
    const normalizedRules = normalizeSmartRules(smartRules)

    if (!normalizedRules.isActive) return 0

    const best = findBestSmartBaseline({
      minPrice,
      maxPrice,
      totalAmount: toPositiveNumber(totalAmount, 0),
      distMode: normalizedMode,
      orderMode: normalizedOrderMode,
      smartRules: normalizedRules,
      fallbackCount: Math.max(1, Math.floor(toFiniteNumber(fallbackCount, 0))),
    })
    return best?.count || 0
  }

  const generateScaledSlots = ({
    minPrice,
    maxPrice,
    count,
    totalAmount,
    distMode,
    orderMode = 'BY_QUOTE',
    isSmartPartition = false,
    smartRules = {},
    options = {},
  } = {}) => {
    const normalizedCount = Math.max(1, Math.floor(toFiniteNumber(count, 0)))
    const normalizedMode = String(distMode || 'FIXED')
      .trim()
      .toUpperCase()
    const normalizedOrderMode = String(orderMode || 'BY_QUOTE')
      .trim()
      .toUpperCase()
    const normalizedRules = normalizeSmartRules(smartRules)

    if (!isSmartPartition) {
      return generateClassicSlots({
        minPrice,
        maxPrice,
        count: normalizedCount,
        totalAmount,
        distMode: normalizedMode,
        options,
      })
    }

    if (!normalizedRules.isActive) return []

    return generateSmartSlots({
      minPrice,
      maxPrice,
      totalAmount: toPositiveNumber(totalAmount, 0),
      distMode: normalizedMode,
      orderMode: normalizedOrderMode,
      smartRules: normalizedRules,
      fallbackCount: normalizedCount,
    })
  }

  const estimateTotalValue = (min, max, amount) => {
    const mn = toFiniteNumber(min, NaN)
    const mx = toFiniteNumber(max, NaN)
    const amt = toFiniteNumber(amount, NaN)
    if (!Number.isFinite(mn) || !Number.isFinite(mx) || !Number.isFinite(amt)) return 0
    return ((mn + mx) / 2) * amt
  }

  return {
    estimateTotalValue,
    generateScaledSlots,
    resolveSmartSlotCount,
    // 仅保留在本文件内部使用，但导出便于调用侧调试/兜底检查
    snapDownToStep,
  }
}
