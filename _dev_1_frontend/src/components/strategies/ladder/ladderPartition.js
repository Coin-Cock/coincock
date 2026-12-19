import { useScaledAllocation } from '@/composables/plan/useScaledAllocation'
import { resolveScaledSmartRuleProfile } from '@/composables/plan/scaledSmartRuleProfile'

const { resolveSmartSlotCount } = useScaledAllocation()

export const ladderRulesReady = (params, rules) => {
  const profile = resolveScaledSmartRuleProfile({ exchangeId: params.exchange, marketType: params.marketType,
    futuresAction: params.action, segmentParamMode: 'LIMIT_PRICE', predictionMarketProviderId: params.exchange })
  if (params.marketType === 'PM' && params.exchange === 'polymarket') return rules.step_size > 0 && rules.min_size > 0 && rules.tick_size > 0
  if (profile.usesMinSize) return rules.step_size > 0 && rules.min_size > 0
  if (profile.usesMinNotional) return rules.step_size > 0 && rules.min_notional > 0
  return profile.supported && rules.step_size > 0
}

export const resolveLadderPartitionCount = (params, rules) => {
  if (!ladderRulesReady(params, rules) || !(params.amount > 0) || !(params.minPrice > 0) || !(params.maxPrice > params.minPrice)) return 0
  if (params.marketType === 'PM' && params.exchange === 'polymarket') {
    const step = Number(rules.step_size)
    const minimum = Math.ceil(Math.max(step, Number(rules.min_size), Number(rules.min_notional) / params.minPrice) / step - 1e-10) * step
    const cost = params.orderMode === 'BY_BASE' ? minimum : minimum * (params.minPrice + params.maxPrice) / 2
    return Math.min(800, Math.floor(Number(params.amount) / cost + 1e-10))
  }
  return resolveSmartSlotCount({ minPrice: params.minPrice, maxPrice: params.maxPrice,
    totalAmount: params.amount, distMode: 'FIXED', orderMode: params.orderMode,
    smartRules: { exchangeId: params.exchange, marketType: params.marketType, futuresAction: params.action,
      segmentParamMode: 'LIMIT_PRICE', predictionMarketProviderId: params.marketType === 'PM' ? params.exchange : '',
      stepSize: Number(rules.step_size), minNotional: Number(rules.min_notional), minSize: Number(rules.min_size) } })
}
