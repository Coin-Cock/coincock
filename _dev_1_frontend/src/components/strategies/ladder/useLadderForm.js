import { computed, onBeforeUnmount, ref, watch } from 'vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { ladderRulesReady, resolveLadderPartitionCount } from './ladderPartition'

export const ladderText = (key, values) => tGlobal(`strategy.ladder.${key}`, values)

export function useLadderForm(props, getPredictionFields) {
  const minPrice = ref('')
  const maxPrice = ref('')
  const isSmartPartition = ref(true)
  const orderCount = ref(5)
  const postOnly = ref(false)
  const pmRules = ref(null)
  let revision = 0
  const isPm = computed(() => props.marketType === 'PM')
  const price = (value) => Number(value) / (isPm.value ? 100 : 1)
  const estimated = computed(() => {
    const result = Math.sqrt(price(minPrice.value) * price(maxPrice.value))
    return Number.isFinite(result) && result > 0
      ? Number((result * (isPm.value ? 100 : 1)).toPrecision(8)).toString()
      : '--'
  })
  const payload = computed(() => {
    const [exchange, account] = String(props.selectedAccount || '').split('/')
    return {
      ...getPredictionFields(), exchange, account, symbol: props.symbol,
      quote_currency: props.quoteCurrency, marketType: props.marketType,
      hyperliquid_dex_type: props.hyperliquidDexType,
      action: props.futuresAction, side: props.futuresSide, orderMode: props.orderMode,
      amount: props.amount, minPrice: price(minPrice.value), maxPrice: price(maxPrice.value),
      orderCount: Number(orderCount.value), isSmartPartition: isSmartPartition.value, postOnly: postOnly.value,
    }
  })
  const rules = computed(() => isPm.value ? pmRules.value : {
    step_size: props.stepSize, min_notional: props.minNotional, min_size: props.minSize, tick_size: props.tickSize,
  })
  const ready = computed(() => Boolean(rules.value) && ladderRulesReady(payload.value, rules.value))
  const hasInputs = computed(() => Number(props.amount) > 0 && price(minPrice.value) > 0 && price(maxPrice.value) > price(minPrice.value))
  const maximumCount = computed(() => ready.value && hasInputs.value ? resolveLadderPartitionCount(payload.value, rules.value) : 0)
  const tooSmall = computed(() => ready.value && hasInputs.value && (maximumCount.value < 2 || (!isSmartPartition.value && Number(orderCount.value) > maximumCount.value)))
  const reason = computed(() => {
    if (!(price(minPrice.value) > 0) || !Number.isFinite(price(maxPrice.value)) || price(maxPrice.value) <= price(minPrice.value) || (isPm.value && price(maxPrice.value) >= 1)) return ladderText('invalid_range')
    if (!isSmartPartition.value && (!Number.isInteger(Number(orderCount.value)) || Number(orderCount.value) < 2)) return ladderText('invalid_count')
    if (!ready.value) return ladderText('rules_unavailable')
    if (tooSmall.value) return ladderText(props.orderMode === 'BY_QUOTE' ? 'amount_too_small' : 'quantity_too_small')
    return ''
  })
  const countText = computed(() => {
    if (!ready.value) return tGlobal('plan.plan_scaled.placeholder.auto_waiting_market_rules')
    if (!hasInputs.value) return tGlobal('plan.plan_scaled.placeholder.auto_max_value')
    if (maximumCount.value > 0) return tGlobal('plan.plan_scaled.placeholder.auto_max_value_param0_slots', { p0: maximumCount.value })
    return tGlobal('plan.plan_scaled.placeholder.auto_cannot_allocate')
  })
  const ruleHint = computed(() => {
    if (!rules.value) return ''
    const step = Number(rules.value.step_size || 0)
    const minimum = Number(rules.value.min_notional || 0)
    const minSize = Number(rules.value.min_size || 0)
    const unit = isPm.value ? ladderText('shares') : String(props.symbol || '').toUpperCase()
    const stepOnly = props.marketType === 'FUTURES' && (props.futuresAction === 'CLOSE' || ['okx', 'gate', 'gateio'].includes(props.exchangeId))
    if (stepOnly) return ladderText('rules_step', { step, unit })
    if (props.marketType === 'SPOT' && props.exchangeId === 'okx') return ladderText('rules_size', { step, minSize, unit })
    return ladderText('rules_notional', { step, minimum, unit })
  })
  watch(() => props.presetParams, (source) => {
    const params = source?.params || source
    if (!params) return
    const presetIsPm = params.marketType === 'PM'
    if (params.minPrice !== undefined) minPrice.value = Number(params.minPrice) * (presetIsPm ? 100 : 1)
    if (params.maxPrice !== undefined) maxPrice.value = Number(params.maxPrice) * (presetIsPm ? 100 : 1)
    if (params.isSmartPartition !== undefined) isSmartPartition.value = params.isSmartPartition === true
    if (params.orderCount !== undefined) orderCount.value = Number(params.orderCount)
    if (params.postOnly !== undefined) postOnly.value = params.postOnly === true
  }, { immediate: true, deep: true })
  watch(() => [isPm.value, payload.value.exchange, payload.value.account, payload.value.selectedTokenId, payload.value.eventIdentifier, payload.value.outcomeSide], async () => {
    const currentRevision = ++revision
    pmRules.value = null
    if (!isPm.value || !(payload.value.selectedTokenId || payload.value.eventIdentifier)) return
    try {
      const { data } = await api.post('/ladder/market-rules', payload.value)
      if (currentRevision === revision) pmRules.value = data.rules
    } catch {
      if (currentRevision === revision) pmRules.value = null
    }
  }, { immediate: true })
  onBeforeUnmount(() => { revision += 1 })
  usePageConfigMemory('strategy:ladder', { minPrice, maxPrice, isSmartPartition, orderCount, postOnly }, {
    enabled: () => props.mode !== 'EMBEDDED' && !Object.keys(props.presetParams || {}).length,
  })
  return {
    minPrice, maxPrice, isSmartPartition, orderCount, postOnly, estimated, reason, tooSmall, countText, ruleHint,
    buildPayload: () => ({
      ...payload.value,
      strategy_name: 'ladder',
      orderCount: isSmartPartition.value ? maximumCount.value : Number(orderCount.value),
      limitExecutionMode: 'LIMIT',
      post_only: postOnly.value,
      timeInForce: postOnly.value ? 'PO' : 'GTC',
      validityType: 'GTC',
      instant: false,
      distMode: 'FIXED',
      feedMode: 'PRECISION',
    }),
  }
}
