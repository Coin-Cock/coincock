<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { ref, computed, watch } from 'vue'
import StrategyTrail from '@/components/strategies/StrategyTrail.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { useToast } from '@/composables/shared/useToast'
import { useCpmTaskDirectionLock } from '@/components/plans/slots/cpmTaskDirectionLock'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import { resolveFirstSubmitBlockReason } from '@/utils/submitValidation'
import {
  confirmPolymarketMarketBuyQuoteBelowMinIfNeeded,
  resolvePredictionMarketStrategyBlockedReason,
} from '@/composables/predictionMarkets/predictionMarketStrategyGuards'
import {
  buildPmActivationPriceTypePayload,
  buildPmIdentifierSubmitFields,
  convertPmCentsTextToPrice,
  formatPmOptionalPriceText,
  formatPmPriceText,
  getPmCentSymbol,
  isPredictionMarketMarketType,
  normalizePmActivationPriceType,
  parsePmCentsNumber,
  resolvePmExecutionTokenIdFromStrategyRef,
  resolvePmFormFromStrategyRef,
  resolvePmProviderAccountMismatchReason,
  resolvePmSelectedOptionFromStrategyRef,
} from '@/components/strategies/predictionMarket/pmShared'

const props = defineProps({
  mode: { type: String, default: 'STANDALONE' },
  slotConfig: { type: Object, default: () => ({}) },
  planParams: { type: Object, default: null },
  selectedAccount: String,
  availableAccounts: { type: Array, default: () => [] },
  copiedTask: { type: Object, default: null },
  isSubmitting: Boolean,
})

const emit = defineEmits(['submitTask'])
const { addToast } = useToast()
const trailReferencePriceType = ref('LAST')

const trailViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'futuresAction', 'positionSide', 'orderMode', 'orderAmount'],
  strategyKey: 'trail',
  enablePricePolling: true,
  referencePriceType: trailReferencePriceType,
  defaultOrderMode: 'BY_QUOTE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: true,
    marketRules: false,
  },
})
const cpmDirectionLock = useCpmTaskDirectionLock(props, trailViewRuntime)

const TRAIL_EXECUTION_VENUE_STORAGE_KEY = 'trail_execution_venue'
const TRAIL_EXECUTION_METHOD_STORAGE_KEY = 'trail_default_exec_type'
const TRAIL_TRIGGER_PRICE_REF_STORAGE_KEY = 'trail_trigger_price_ref'
const TRAIL_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY = 'trail_pm_activation_price_type'
const TRAIL_RSI_TIMEFRAME_STORAGE_KEY = 'rsi_default_tf'

const trailReadStoredExecutionVenue = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(TRAIL_EXECUTION_VENUE_STORAGE_KEY) : ''
  return String(saved || '').trim().toUpperCase() === 'EXCHANGE' ? 'EXCHANGE' : 'LOCAL'
}
const trailReadStoredExecutionMethod = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(TRAIL_EXECUTION_METHOD_STORAGE_KEY) : ''
  return String(saved || '').trim().toUpperCase() === 'MARKET' ? 'MARKET' : 'CHASE'
}
const trailReadStoredTriggerPriceRef = () => {
  const saved =
    typeof localStorage !== 'undefined' ? localStorage.getItem(TRAIL_TRIGGER_PRICE_REF_STORAGE_KEY) : ''
  const normalized = String(saved || '').trim().toUpperCase()
  return ['LAST', 'MARK', 'INDEX'].includes(normalized) ? normalized : 'LAST'
}
const trailReadStoredPmTriggerPriceType = () => {
  const saved =
    typeof localStorage !== 'undefined'
      ? localStorage.getItem(TRAIL_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY)
      : ''
  const text = String(saved || '').trim()
  return text ? normalizePmActivationPriceType(text) : 'MID'
}
const trailReadStoredRsiTimeframe = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(TRAIL_RSI_TIMEFRAME_STORAGE_KEY) : ''
  return String(saved || '').trim() || '15m'
}

const activationPrice = ref('')
const callbackRate = ref(1)
const callbackMode = ref('PCT')
const callbackDistance = ref('')
const executionMethod = ref(trailReadStoredExecutionMethod())
const executionVenue = ref(trailReadStoredExecutionVenue())
const triggerPriceRef = ref(trailReadStoredTriggerPriceRef())
const pmTriggerPriceType = ref(trailReadStoredPmTriggerPriceType())
const rsiMode = ref('NONE')
const rsiTimeframe = ref(trailReadStoredRsiTimeframe())
const rsiThreshold = ref('')
const strategyType = ref('')
const trailStrategyRef = ref(null)
const trailViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedTask
    ? props.copiedTask
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)
const trailViewPmForm = computed(() => resolvePmFormFromStrategyRef(trailStrategyRef.value))
const trailViewPmExecutionTokenId = computed(() =>
  resolvePmExecutionTokenIdFromStrategyRef(trailStrategyRef.value),
)
const trailViewPmProviderAccountMismatchReason = computed(() =>
  isPredictionMarket.value
    ? resolvePmProviderAccountMismatchReason({
        form: trailViewPmForm.value,
        selectedOption: resolvePmSelectedOptionFromStrategyRef(trailStrategyRef.value),
        selectedAccount: props.selectedAccount,
      })
    : '',
)

const normalizeCallbackMode = (raw) => (String(raw || '').trim().toUpperCase() === 'DIST' ? 'DIST' : 'PCT')
const normalizeExecutionVenue = (raw) =>
  String(raw || '').trim().toUpperCase() === 'EXCHANGE' ? 'EXCHANGE' : 'LOCAL'
const normalizeTrailExchangeId = (raw) => String(raw || '').trim().toLowerCase()

const getTrailTriggerPriceRefOptions = (exchangeIdRaw, marketTypeRaw, executionVenueRaw) => {
  const exchangeId = normalizeTrailExchangeId(exchangeIdRaw)
  const marketType = String(marketTypeRaw || '')
    .trim()
    .toUpperCase()
  const executionVenue = normalizeExecutionVenue(executionVenueRaw)

  if (executionVenue !== 'EXCHANGE') return ['LAST']
  if (marketType === 'FUTURES' && ['hyperliquid', 'hl'].includes(exchangeId)) return ['MARK']
  if (exchangeId === 'bybit') return ['LAST']
  if (exchangeId === 'okx') return ['LAST']
  if (marketType === 'FUTURES' && ['gateio', 'gate'].includes(exchangeId)) {
    return ['LAST', 'MARK', 'INDEX']
  }
  if (marketType === 'FUTURES' && ['binance', 'bn', 'bitget'].includes(exchangeId)) {
    return ['LAST', 'MARK']
  }
  if (marketType === 'SPOT' && ['binance', 'bn'].includes(exchangeId)) {
    return ['LAST']
  }
  return ['LAST']
}

const normalizeTriggerPriceRef = (raw, allowedValues = ['LAST']) => {
  const normalized = String(raw || '')
    .trim()
    .toUpperCase()
  return allowedValues.includes(normalized) ? normalized : allowedValues[0]
}

const isExchangeVenue = computed(() => normalizeExecutionVenue(executionVenue.value) === 'EXCHANGE')
const normalizedSelectedExchangeId = computed(() =>
  normalizeTrailExchangeId(trailViewRuntime.selectedExchangeId.value),
)
const isSpotMarket = computed(
  () => String(trailViewRuntime.marketType.value || '').trim().toUpperCase() === 'SPOT',
)
const isPredictionMarket = computed(() => isPredictionMarketMarketType(trailViewRuntime.marketType.value))
const isExecutionVenueForcedLocal = computed(() => {
  if (isPredictionMarket.value) return true
  const exchangeId = normalizedSelectedExchangeId.value
  if (isSpotMarket.value) {
    return ['hyperliquid', 'hl', 'bybit', 'bitget', 'gateio', 'gate'].includes(exchangeId)
  }
  return false
})
const isRelaxedDirectionExchangeVenue = computed(() => {
  if (!isExchangeVenue.value) return false
  const exchangeId = normalizedSelectedExchangeId.value
  return ['okx', 'bitget', 'gateio', 'gate', 'hyperliquid', 'hl'].includes(exchangeId)
})
const isHyperliquidExchangeVenue = computed(
  () => isExchangeVenue.value && ['hyperliquid', 'hl'].includes(normalizedSelectedExchangeId.value) && !isSpotMarket.value,
)
watch(isHyperliquidExchangeVenue, (enabled) => {
  trailReferencePriceType.value = enabled ? 'MARK' : 'LAST'
  trailViewRuntime.currentPriceRef.value = 0
  void trailViewRuntime.pollPrice()
}, { immediate: true })
const isOkxExchangeVenue = computed(() => {
  if (!isExchangeVenue.value) return false
  return normalizedSelectedExchangeId.value === 'okx'
})
const isGateExchangeVenue = computed(() => {
  if (!isExchangeVenue.value) return false
  const ex = normalizedSelectedExchangeId.value
  return ex === 'gateio' || ex === 'gate'
})
const isBinanceExchangeVenue = computed(() => {
  if (!isExchangeVenue.value) return false
  const ex = normalizedSelectedExchangeId.value
  return ex === 'binance' || ex === 'bn'
})
const isExchangeActivationOptionalVenue = computed(
  () =>
    isOkxExchangeVenue.value ||
    isBinanceExchangeVenue.value ||
    isBybitExchangeVenue.value ||
    isGateExchangeVenue.value ||
    isHyperliquidExchangeVenue.value,
)
const isActivationOptional = computed(
  () => !isExchangeVenue.value || isExchangeActivationOptionalVenue.value,
)
const isBybitExchangeVenue = computed(() => {
  if (!isExchangeVenue.value) return false
  return normalizedSelectedExchangeId.value === 'bybit'
})
const trailTriggerPriceRefOptions = computed(() =>
  getTrailTriggerPriceRefOptions(
    trailViewRuntime.selectedExchangeId.value,
    trailViewRuntime.marketType.value,
    executionVenue.value,
  ),
)
const normalizedTriggerPriceRef = computed(() =>
  normalizeTriggerPriceRef(triggerPriceRef.value, trailTriggerPriceRefOptions.value),
)

watch(
  () => [trailViewRuntime.marketType.value, trailViewRuntime.futuresSide.value],
  ([marketType, futuresSide]) => {
    if (marketType !== 'SPOT') return

    if (trailViewRuntime.futuresAction.value !== 'OPEN') {
      trailViewRuntime.futuresAction.value = 'OPEN'
    }

    const normalizedSide = futuresSide === 'SELL' ? 'SELL' : 'BUY'
    if (trailViewRuntime.spotSide.value !== normalizedSide) {
      trailViewRuntime.spotSide.value = normalizedSide
    }
  },
  { immediate: true },
)

watch(
  executionVenue,
  (val) => {
    const normalized = isPredictionMarket.value ? 'LOCAL' : normalizeExecutionVenue(val)
    const nextVenue =
      isExecutionVenueForcedLocal.value && normalized === 'EXCHANGE' ? 'LOCAL' : normalized
    if (nextVenue !== val) {
      executionVenue.value = nextVenue
    }
  },
  { immediate: true },
)

watch(
  isExecutionVenueForcedLocal,
  (forced) => {
    if (!forced) return
    if (executionVenue.value !== 'LOCAL') {
      executionVenue.value = 'LOCAL'
    }
  },
  { immediate: true },
)

watch(
  [trailTriggerPriceRefOptions, triggerPriceRef],
  ([allowedValues, val]) => {
    const normalized = normalizeTriggerPriceRef(val, allowedValues)
    if (normalized !== val) {
      triggerPriceRef.value = normalized
    }
  },
  { immediate: true },
)

watch(
  () => [isBybitExchangeVenue.value, trailViewRuntime.futuresAction.value],
  ([enabled, action]) => {
    if (!enabled) return
    if (String(action || '').toUpperCase() !== 'CLOSE') {
      trailViewRuntime.futuresAction.value = 'CLOSE'
    }
  },
  { immediate: true },
)

watch(
  () => [isBybitExchangeVenue.value, trailViewRuntime.orderMode.value],
  ([enabled, orderMode]) => {
    if (!enabled) return
    if (String(orderMode || '').toUpperCase() !== 'BY_BASE') {
      trailViewRuntime.orderMode.value = 'BY_BASE'
    }
  },
  { immediate: true },
)

watch(
  () => isBybitExchangeVenue.value,
  (enabled, prevEnabled) => {
    if (!enabled || prevEnabled) return
    if (trailViewRuntime.amount.value !== '' && trailViewRuntime.amount.value !== null) {
      trailViewRuntime.amount.value = ''
    }
    addToast({
      preference: 'bybit_trailing',
      title: tGlobal('strategy.strategy_view_trail.text.bybit_exchange_single_trailing_title'),
      message: tGlobal('strategy.strategy_view_trail.text.bybit_exchange_single_trailing_message'),
      type: 'warning',
      size: 'normal',
    })
  },
)

watch(
  [isExchangeVenue, rsiMode, rsiThreshold, executionMethod],
  ([enabled]) => {
    if (!enabled) return
    if (rsiMode.value !== 'NONE') rsiMode.value = 'NONE'
    if (rsiThreshold.value !== '' && rsiThreshold.value !== null) rsiThreshold.value = ''
    if (executionMethod.value !== 'MARKET') executionMethod.value = 'MARKET'
  },
  { immediate: true },
)

watch(
  isPredictionMarket,
  (enabled) => {
    if (!enabled) return
    if (executionVenue.value !== 'LOCAL') executionVenue.value = 'LOCAL'
    if (executionMethod.value !== 'MARKET') executionMethod.value = 'MARKET'
    if (triggerPriceRef.value !== 'LAST') triggerPriceRef.value = 'LAST'
    if (rsiMode.value !== 'NONE') rsiMode.value = 'NONE'
    if (rsiThreshold.value !== '' && rsiThreshold.value !== null) rsiThreshold.value = ''
  },
  { immediate: true },
)

watch(
  [isPredictionMarket, pmTriggerPriceType],
  ([enabled, priceType]) => {
    const normalized = normalizePmActivationPriceType(priceType)
    if (pmTriggerPriceType.value !== normalized) {
      pmTriggerPriceType.value = normalized
      return
    }
    if (!enabled || typeof localStorage === 'undefined') return
    localStorage.setItem(TRAIL_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY, normalized)
  },
  { immediate: true },
)

const lockedFields = computed(() => {
  const embeddedLocks = props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : []
  const locks = cpmDirectionLock.withCpmDirectionLockedFields(embeddedLocks)
  if (isExecutionVenueForcedLocal.value) {
    locks.push('executionVenue')
  }
  if (isBybitExchangeVenue.value) {
    locks.push('futuresAction')
    locks.push('orderMode')
  }
  return [...new Set(locks)]
})

const trailMaxPosition = computed(() => {
  if (props.mode === 'EMBEDDED') {
    const quota = parseFloat(props.slotConfig?.quota || 0)
    return Number.isFinite(quota) ? quota : 0
  }
  return trailViewRuntime.smartMaxPosition.value
})
const trailMaxPositionDisplay = computed(() => formatPlainNumberText(trailMaxPosition.value))

const estimatedTriggerPrice = computed(() => {
  const ap = parseFloat(activationPrice.value)
  const pmReferencePrice = Number(trailStrategyRef.value?.pmReferencePriceText?.value)
  const cp =
    isPredictionMarket.value && Number.isFinite(pmReferencePrice) && pmReferencePrice > 0
      ? pmReferencePrice * 100
      : parseFloat(trailViewRuntime.currentPriceRef.value)
  const activationBase =
    Number.isFinite(ap) && ap > 0
      ? ap
      : isActivationOptional.value && Number.isFinite(cp) && cp > 0
        ? cp
        : NaN
  if (!activationBase || !Number.isFinite(activationBase)) return '--'

  const direction = trailViewRuntime.futuresSide.value
  if (!direction) return '--'

  const mode = callbackMode.value === 'DIST' ? 'DIST' : 'PCT'
  let price = NaN
  if (mode === 'DIST') {
    const dist = parseFloat(callbackDistance.value)
    if (!Number.isFinite(dist) || dist <= 0) return '--'
    price = direction === 'BUY' ? activationBase + dist : activationBase - dist
  } else {
    const rate = parseFloat(callbackRate.value)
    if (!Number.isFinite(rate) || rate <= 0) return '--'
    price =
      direction === 'BUY'
        ? activationBase * (1 + rate / 100)
        : activationBase * (1 - rate / 100)
  }
  if (!Number.isFinite(price) || price <= 0) return '--'
  if (isPredictionMarket.value) {
    const rounded = Math.round(price * 1e8) / 1e8
    return `${String(rounded).replace(/(\.\d*?[1-9])0+$/u, '$1').replace(/\.0+$/u, '')}${getPmCentSymbol()}`
  }
  return price < 1 ? price.toPrecision(5) : price.toFixed(2)
})

const directionConstraintReason = computed(() => {
  if (!isExchangeVenue.value || props.mode === 'EMBEDDED') return ''
  if (isSpotMarket.value) return ''
  if (isBybitExchangeVenue.value) return ''
  if (isRelaxedDirectionExchangeVenue.value) return ''

  const cp = parseFloat(trailViewRuntime.currentPriceRef.value)
  const ap = parseFloat(activationPrice.value)
  const side = String(trailViewRuntime.futuresSide.value || '').toUpperCase()
  const action = String(trailViewRuntime.futuresAction.value || 'OPEN').toUpperCase()

  if (!Number.isFinite(cp) || cp <= 0) return ''
  if (!Number.isFinite(ap) || ap <= 0) return ''
  if (!side) return ''

  if (Math.abs(ap - cp) < 1e-12) {
    return tGlobal('strategy.strategy_view_trail.text.exchange_activation_equals_realtime')
  }

  const requireBuySide = ap < cp
  if (requireBuySide && side !== 'BUY') {
    return action === 'OPEN'
      ? tGlobal('strategy.strategy_view_trail.text.exchange_open_requires_long')
      : tGlobal('strategy.strategy_view_trail.text.exchange_close_requires_flat_short')
  }

  if (!requireBuySide && side !== 'SELL') {
    return action === 'OPEN'
      ? tGlobal('strategy.strategy_view_trail.text.exchange_open_requires_short')
      : tGlobal('strategy.strategy_view_trail.text.exchange_close_requires_flat_long')
  }

  return ''
})

const exchangeVenueUnsupportedReason = computed(() => {
  if (!isExchangeVenue.value) return ''
  const exchangeId = normalizedSelectedExchangeId.value

  if (isSpotMarket.value && ['hyperliquid', 'hl'].includes(exchangeId)) {
    return tGlobal('strategy.strategy_view_trail.text.hl_exchange_trailing_not_supported')
  }

  if (exchangeId === 'bybit') {
    const action = String(trailViewRuntime.futuresAction.value || 'OPEN')
      .trim()
      .toUpperCase()
    if (action === 'OPEN') {
      return tGlobal('strategy.strategy_view_trail.text.bybit_exchange_trailing_only_close')
    }
  }
  return ''
})

const getTrailExchangePrecisionConfig = (exchangeIdRaw, marketTypeRaw) => {
  const exchangeId = String(exchangeIdRaw || '')
    .trim()
    .toLowerCase()
  const marketType = String(marketTypeRaw || '')
    .trim()
    .toUpperCase()
  if (exchangeId === 'okx') {
    return {
      decimals: 2,
      min: 0.1,
      max: 100,
      step: 0.01,
      textKey: 'strategy.strategy_view_trail.text.okx_exchange_trailing_precision_two_decimals',
    }
  }
  if (exchangeId === 'gateio' || exchangeId === 'gate') {
    return {
      decimals: 2,
      min: 0.1,
      max: 10,
      step: 0.01,
      textKey: 'strategy.strategy_view_trail.text.gate_exchange_trailing_precision_one_decimal',
    }
  }
  if (exchangeId === 'bybit') {
    return {
      decimals: 1,
      min: 0.1,
      max: 100,
      step: 0.1,
      textKey: 'strategy.strategy_view_trail.text.bybit_exchange_trailing_precision_one_decimal',
    }
  }
  if (exchangeId === 'bitget') {
    return {
      decimals: 2,
      min: 0.01,
      max: 10,
      step: 0.01,
      textKey: 'strategy.strategy_view_trail.text.bitget_exchange_trailing_precision_two_decimals',
    }
  }
  if (marketType === 'SPOT' && (exchangeId === 'binance' || exchangeId === 'bn')) {
    return {
      decimals: 1,
      min: 0.1,
      max: 20,
      step: 0.1,
      textKey: 'strategy.strategy_view_trail.text.bn_spot_exchange_trailing_precision_one_decimal',
    }
  }
  return {
    decimals: 2,
    min: 0.1,
    max: 10,
    step: 0.01,
    textKey: 'strategy.strategy_view_trail.text.bn_exchange_trailing_precision_two_decimals',
  }
}

const getDecimalPlaces = (rawValue) => {
  const raw = String(rawValue ?? '').trim()
  if (!raw || raw.includes('e') || raw.includes('E')) return 0
  const dotIdx = raw.indexOf('.')
  if (dotIdx < 0) return 0
  return raw.length - dotIdx - 1
}

const isAlignedToStep = (value, step, decimals) => {
  const scale = Math.pow(10, Math.max(0, Number(decimals) || 0))
  const scaledValue = Math.round(value * scale)
  const scaledStep = Math.round(step * scale)
  if (!Number.isFinite(scaledValue) || !Number.isFinite(scaledStep) || scaledStep <= 0) return false
  if (Math.abs(value * scale - scaledValue) > 1e-8) return false
  return scaledValue % scaledStep === 0
}

const callbackPrecisionReason = computed(() => {
  if (!isExchangeVenue.value) return ''
  if (isHyperliquidExchangeVenue.value) return ''
  if (normalizeCallbackMode(callbackMode.value) !== 'PCT') return ''

  const raw = callbackRate.value
  if (raw === '' || raw === null || raw === undefined) return ''
  const rate = parseFloat(raw)
  if (!Number.isFinite(rate) || rate <= 0) return ''

  const config = getTrailExchangePrecisionConfig(
    trailViewRuntime.selectedExchangeId.value,
    trailViewRuntime.marketType.value,
  )
  if (getDecimalPlaces(raw) > config.decimals) return tGlobal(config.textKey)
  if (rate < config.min || rate > config.max) return tGlobal(config.textKey)
  if (!isAlignedToStep(rate, config.step, config.decimals)) return tGlobal(config.textKey)
  return ''
})

const submitButtonText = computed(() => {
  if (trailViewRuntime.hyperliquidTradePair.submitBlocked.value) {
    return tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
  }
  if (exchangeVenueUnsupportedReason.value) return exchangeVenueUnsupportedReason.value
  if (callbackPrecisionReason.value) return callbackPrecisionReason.value
  if (props.mode === 'EMBEDDED') return tGlobal('strategy.strategy_view_trail.button.confirm_configuration')
  if (props.isSubmitting) return tGlobal('strategy.strategy_view_trail.button.submitting')

  if (directionConstraintReason.value) {
    return directionConstraintReason.value
  }

  if (isExchangeVenue.value) {
    if (!isExchangeActivationOptionalVenue.value && !activationPrice.value) {
      return tGlobal('strategy.strategy_view_trail.text.enter_activation_price')
    }
  } else if (rsiMode.value !== 'NONE') {
    if (!rsiThreshold.value) return tGlobal('strategy.strategy_view_trail.text.enter_rsi_threshold')
  } else if (!activationPrice.value && !isActivationOptional.value) {
    return tGlobal('strategy.strategy_view_trail.text.enter_activation_price')
  }

  const side = trailViewRuntime.futuresSide.value
  const action = trailViewRuntime.futuresAction.value
  if (isPredictionMarket.value) {
    return side === 'BUY'
      ? tGlobal('strategy.strategy_view_trail.text.follow_up_buy')
      : tGlobal('strategy.strategy_view_trail.text.follow_up_sell')
  }
  if (isSpotMarket.value) {
    return side === 'BUY'
      ? tGlobal('strategy.strategy_view_trail.text.follow_up_buy')
      : tGlobal('strategy.strategy_view_trail.text.follow_up_sell')
  }
  if (action === 'OPEN') {
    return side === 'BUY'
      ? tGlobal('strategy.strategy_view_trail.text.follow_up_open_long')
      : tGlobal('strategy.strategy_view_trail.text.follow_up_open_short')
  }
  return side === 'BUY'
    ? tGlobal('strategy.strategy_view_trail.text.tracking_flat')
    : tGlobal('strategy.strategy_view_trail.text.follow_pinduo')
})

const submitButtonClass = computed(() => {
  if (exchangeVenueUnsupportedReason.value) return 'btn-gray'
  if (callbackPrecisionReason.value) return 'btn-gray'
  if (props.mode === 'EMBEDDED') return 'btn-purple'
  if (!trailViewRuntime.futuresSide.value) return 'btn-gray'
  if (directionConstraintReason.value) return 'btn-gray'
  if (!isPredictionMarket.value && !activationPrice.value && !isActivationOptional.value) return 'btn-gray'
  return trailViewRuntime.futuresSide.value === 'BUY' ? 'btn-green' : 'btn-red'
})

const isSubmitDisabled = computed(() => {
  if (trailViewRuntime.hyperliquidTradePair.submitBlocked.value) return true
  if (props.isSubmitting) return true
  if (exchangeVenueUnsupportedReason.value) return true
  if (callbackPrecisionReason.value) return true
  if (!trailViewRuntime.futuresSide.value) return true
  if (directionConstraintReason.value) return true
  if (isPredictionMarket.value) return false
  if (isExchangeVenue.value && !isExchangeActivationOptionalVenue.value) return !activationPrice.value
  if (rsiMode.value !== 'NONE') return rsiThreshold.value === '' || rsiThreshold.value === null
  if (!activationPrice.value && !isActivationOptional.value) return true
  return false
})

const submitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'trail',
        marketType: trailViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
      reason: resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'trail',
        marketType: trailViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
    },
    {
      when: !isPredictionMarket.value,
      valid: !exchangeVenueUnsupportedReason.value,
      reason: exchangeVenueUnsupportedReason.value,
    },
    {
      when: !isPredictionMarket.value,
      valid: !callbackPrecisionReason.value,
      reason: callbackPrecisionReason.value,
    },
    {
      when: !isPredictionMarket.value,
      valid: !trailViewRuntime.tradePairSubmitBlockedReason.value,
      reason: trailViewRuntime.tradePairSubmitBlockedReason.value,
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(String(trailViewPmForm.value.eventIdentifier || '').trim()),
      reason: tGlobal('ui.app.text.prediction_markets_fill_identifier_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(trailViewPmExecutionTokenId.value),
      reason: tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: !trailViewPmProviderAccountMismatchReason.value,
      reason: trailViewPmProviderAccountMismatchReason.value,
    },
    {
      valid: Boolean(trailViewRuntime.futuresSide.value),
      reason: tGlobal('strategy.strategy_trail.button.please_select_direction'),
    },
    {
      when: !isPredictionMarket.value,
      valid: !directionConstraintReason.value,
      reason: directionConstraintReason.value,
    },
    {
      when: isExchangeVenue.value && !isExchangeActivationOptionalVenue.value,
      valid: Boolean(activationPrice.value),
      reason: tGlobal('strategy.strategy_view_trail.text.enter_activation_price'),
    },
    {
      when: !isExchangeVenue.value && rsiMode.value !== 'NONE',
      valid: Boolean(rsiThreshold.value),
      reason: tGlobal('strategy.strategy_view_trail.text.enter_rsi_threshold'),
    },
    {
      when: !isExchangeVenue.value && rsiMode.value === 'NONE' && !isActivationOptional.value,
      valid: Boolean(activationPrice.value),
      reason: tGlobal('strategy.strategy_view_trail.text.enter_activation_price'),
    },
  ]),
)

const trailViewApplyPreset = (params) => {
  trailViewRuntime.applyCommonPreset(params)
  if (!params || typeof params !== 'object') return
  const isPmPreset = isPredictionMarketMarketType(params.marketType || params.market_type)

  if (params.activationPrice !== undefined && params.activationPrice !== null) {
    activationPrice.value = isPmPreset ? formatPmOptionalPriceText(params.activationPrice) : params.activationPrice
  }
  if (params.callbackRate !== undefined && params.callbackRate !== null) {
    callbackRate.value = params.callbackRate
  }
  if (params.callbackMode !== undefined && params.callbackMode !== null) {
    callbackMode.value = normalizeCallbackMode(params.callbackMode)
  }
  if (params.callbackDistance !== undefined && params.callbackDistance !== null) {
    callbackDistance.value = isPmPreset ? formatPmPriceText(params.callbackDistance) : params.callbackDistance
  }
  if (params.executionMethod) executionMethod.value = params.executionMethod
  if (params.executionVenue !== undefined && params.executionVenue !== null) {
    executionVenue.value = normalizeExecutionVenue(params.executionVenue)
  }
  if (params.triggerPriceRef !== undefined && params.triggerPriceRef !== null) {
    triggerPriceRef.value = normalizeTriggerPriceRef(
      params.triggerPriceRef,
      trailTriggerPriceRefOptions.value,
    )
  }
  const presetPmTriggerPriceType =
    params.pmTriggerPriceType ??
    params.pm_trigger_price_type ??
    params.triggerPriceType ??
    params.trigger_price_type ??
    params.pmPriceType ??
    params.pm_price_type ??
    params.priceType ??
    params.price_type
  if (isPmPreset && presetPmTriggerPriceType !== undefined && presetPmTriggerPriceType !== null) {
    pmTriggerPriceType.value = normalizePmActivationPriceType(presetPmTriggerPriceType)
  }
  if (params.rsiMode) rsiMode.value = params.rsiMode
  if (params.rsiTimeframe) rsiTimeframe.value = params.rsiTimeframe
  if (params.rsiThreshold !== undefined && params.rsiThreshold !== null) {
    rsiThreshold.value = params.rsiThreshold
  }
  if (params.intent) strategyType.value = params.intent
}

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    trailViewApplyPreset(planParams)
    trailViewApplyPreset(slotConfig)
  },
  { immediate: true, deep: true },
)

watch(
  () => props.copiedTask,
  (value) => {
    if (props.mode !== 'STANDALONE' || !value) return
    trailViewApplyPreset(value)
  },
  { immediate: true, deep: true },
)

const trailViewHandleSubmit = (extraPayload = {}) => {
  const isPmSubmit = isPredictionMarket.value
  if (!isPmSubmit && exchangeVenueUnsupportedReason.value) {
    alert(exchangeVenueUnsupportedReason.value)
    return
  }
  if (!isPmSubmit && !trailViewRuntime.ensureTradePairReadyForSubmit()) return
  if (!isBybitExchangeVenue.value && (!trailViewRuntime.amount.value || parseFloat(trailViewRuntime.amount.value) <= 0)) {
    alert(tGlobal('strategy.strategy_view_trail.dialog.enter_valid_order_quantity'))
    return
  }

  if (!isPmSubmit && directionConstraintReason.value && props.mode !== 'EMBEDDED') {
    alert(directionConstraintReason.value)
    return
  }
  if (!isPmSubmit && callbackPrecisionReason.value) {
    alert(callbackPrecisionReason.value)
    return
  }

  const mode = normalizeCallbackMode(callbackMode.value)
  if (mode === 'DIST') {
    const dist = parseFloat(callbackDistance.value)
    if (!Number.isFinite(dist) || dist <= 0) {
      alert(tGlobal('strategy.strategy_wick.dialog.enter_valid_pin_offset_distance'))
      return
    }
  } else {
    const rate = parseFloat(callbackRate.value)
    if (!Number.isFinite(rate) || rate <= 0) {
      alert(tGlobal('strategy.strategy_wick.dialog.enter_valid_pin_offset_ratio'))
      return
    }
  }

  const pmForm = trailViewPmForm.value
  const pmTokenId = trailViewPmExecutionTokenId.value
  if (isPmSubmit && !pmTokenId) {
    alert(tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'))
    return
  }
  if (isPmSubmit && trailViewPmProviderAccountMismatchReason.value) {
    alert(trailViewPmProviderAccountMismatchReason.value)
    return
  }

  const normalizedVenue = isPmSubmit ? 'LOCAL' : normalizeExecutionVenue(executionVenue.value)
  const finalExecutionMethod = isPmSubmit || normalizedVenue === 'EXCHANGE' ? 'MARKET' : executionMethod.value
  const finalRsiMode = isPmSubmit || normalizedVenue === 'EXCHANGE' ? 'NONE' : rsiMode.value
  const finalRsiThreshold = isPmSubmit || normalizedVenue === 'EXCHANGE' ? '' : rsiThreshold.value
  const finalRsiTimeframe = isPmSubmit || normalizedVenue === 'EXCHANGE' ? '1m' : rsiTimeframe.value
  const finalTriggerPriceRef =
    isPmSubmit
      ? 'LAST'
      : normalizedVenue === 'EXCHANGE'
      ? normalizedTriggerPriceRef.value
      : ''
  const finalActivationPrice =
    !activationPrice.value && (isPmSubmit || isActivationOptional.value)
      ? 0
      : activationPrice.value
  const pmActivationPriceNumber =
    isPmSubmit && finalActivationPrice
      ? parsePmCentsNumber(finalActivationPrice)
      : null
  if (isPmSubmit && finalActivationPrice && pmActivationPriceNumber === null) {
    alert(tGlobal('strategy.strategy_cond.dialog.enter_valid_trigger_price'))
    return
  }
  const pmCallbackDistanceNumber =
    isPmSubmit && mode === 'DIST'
      ? parsePmCentsNumber(callbackDistance.value, { allowHundred: true })
      : null
  if (isPmSubmit && mode === 'DIST' && pmCallbackDistanceNumber === null) {
    alert(tGlobal('strategy.strategy_wick.dialog.enter_valid_pin_offset_distance'))
    return
  }
  const submitActivationPrice =
    isPmSubmit && finalActivationPrice
      ? convertPmCentsTextToPrice(finalActivationPrice)
      : finalActivationPrice
  const submitCallbackDistance =
    isPmSubmit && mode === 'DIST'
      ? Number((pmCallbackDistanceNumber / 100).toFixed(8))
      : callbackDistance.value
  const pmActivationPriceType = normalizePmActivationPriceType(pmTriggerPriceType.value)

  const payload = trailViewRuntime.buildBasePayload('trail', {
    instant: extraPayload.instant === true,
    amount: normalizedVenue === 'EXCHANGE' && isBybitExchangeVenue.value ? 0.0000001 : trailViewRuntime.amount.value,
    orderMode: normalizedVenue === 'EXCHANGE' && isBybitExchangeVenue.value ? 'BY_BASE' : trailViewRuntime.orderMode.value,
    executionMode: finalExecutionMethod === 'CHASE' ? 'LIMIT_CHASE' : 'MARKET',
    timeoutBehavior: 'CANCEL',
    activationPrice: submitActivationPrice,
    callbackRate: callbackRate.value,
    callbackMode: mode,
    callbackDistance: submitCallbackDistance,
    executionMethod: finalExecutionMethod,
    executionVenue: normalizedVenue,
    triggerPriceRef: finalTriggerPriceRef,
    rsiMode: finalRsiMode,
    rsiTimeframe: finalRsiTimeframe,
    rsiThreshold: finalRsiThreshold,
    intent: strategyType.value,
    ...(isPmSubmit
      ? {
          marketType: 'PM',
          market_type: 'PM',
          orderMode: trailViewRuntime.orderMode.value,
          order_mode: trailViewRuntime.orderMode.value,
          executionMode: 'MARKET',
          execution_mode: 'MARKET',
          executionMethod: 'MARKET',
          execution_method: 'MARKET',
          executionVenue: 'LOCAL',
          execution_venue: 'LOCAL',
          pmPriceType: pmActivationPriceType,
          pm_price_type: pmActivationPriceType,
          priceType: pmActivationPriceType,
          price_type: pmActivationPriceType,
          ...buildPmActivationPriceTypePayload(pmActivationPriceType),
          triggerPriceRef: 'LAST',
          trigger_price_ref: 'LAST',
          ...buildPmIdentifierSubmitFields({
            form: pmForm,
            selectedOption: resolvePmSelectedOptionFromStrategyRef(trailStrategyRef.value),
            tokenId: pmTokenId,
            selectedAccount: props.selectedAccount,
          }),
        }
      : {}),
    _meta: { optimistic: true },
  })
  if (trailViewRuntime.marketType.value === 'SPOT') {
    payload.side = trailViewRuntime.futuresSide.value === 'SELL' ? 'SELL' : 'BUY'
    payload.action = ''
  }

  if (
    isPmSubmit &&
    !confirmPolymarketMarketBuyQuoteBelowMinIfNeeded({
      enabled: props.mode !== 'EMBEDDED' && finalExecutionMethod === 'MARKET',
      selectedAccount: props.selectedAccount,
      marketType: payload.marketType,
      side: payload.side,
      orderMode: payload.orderMode,
      singleOrderAmount: payload.amount,
    })
  ) {
    return
  }

  emit('submitTask', payload)
}

usePageConfigMemory('strategy:trail', {
  'activationPrice': activationPrice,
  'callbackRate': callbackRate,
  'callbackMode': callbackMode,
  'callbackDistance': callbackDistance,
  executionMethod: { source: executionMethod, allowed: ['CHASE', 'MARKET'] },
  'trail.executionVenue': executionVenue,
  triggerPriceRef: { source: triggerPriceRef, allowed: ['LAST', 'MARK', 'INDEX'] },
  'pmTriggerPriceType': pmTriggerPriceType,
  'rsiMode': rsiMode,
  'rsiTimeframe': { source: rsiTimeframe, defaultValue: '15m' },
  'rsiThreshold': rsiThreshold,
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategyTrail
    ref="trailStrategyRef"
    :mode="mode"
    :presetParams="trailViewPresetParams"
    :lockedFields="lockedFields"
    :planType="planParams?.type"
    v-model:marketType="trailViewRuntime.marketType.value"
    v-model:futuresAction="trailViewRuntime.futuresAction.value"
    v-model:futuresSide="trailViewRuntime.futuresSide.value"
    v-model:orderMode="trailViewRuntime.orderMode.value"
    v-model:symbol="trailViewRuntime.symbol.value"
    v-model:activationPrice="activationPrice"
    v-model:callbackRate="callbackRate"
    v-model:callbackMode="callbackMode"
    v-model:callbackDistance="callbackDistance"
    v-model:executionMethod="executionMethod"
    v-model:executionVenue="executionVenue"
    v-model:triggerPriceRef="triggerPriceRef"
    v-model:pmTriggerPriceType="pmTriggerPriceType"
    v-model:amount="trailViewRuntime.amount.value"
    v-model:rsiMode="rsiMode"
    v-model:rsiTimeframe="rsiTimeframe"
    v-model:rsiThreshold="rsiThreshold"
    v-model:strategyType="strategyType"
    :quoteCurrency="trailViewRuntime.quoteCurrency.value"
    :suggestedSymbol="trailViewRuntime.suggestedSymbol.value"
    :selectedAccount="selectedAccount"
    :currentPriceRef="trailViewRuntime.currentPriceRef.value"
    :isFetchingPos="trailViewRuntime.isFetchingPos.value"
    :maxPosition="trailMaxPositionDisplay"
    :amountPlaceholder="mode === 'EMBEDDED' ? (slotConfig?._embeddedAmountPlaceholder ?? null) : null"
    :priceTrend="trailViewRuntime.priceTrend.value"
    :showMaxBtn="trailViewRuntime.showMaxBtn.value"
    :submitButtonText="submitButtonText"
    :submitButtonClass="submitButtonClass"
    :isSubmitDisabled="isSubmitDisabled"
    :submitBlockedReason="submitBlockedReason"
    :estimatedTriggerPrice="estimatedTriggerPrice"
    :exchangeId="trailViewRuntime.selectedExchangeId.value"
    @toggleQuote="trailViewRuntime.toggleQuote"
    @handleTabComplete="trailViewRuntime.handleTabComplete"
    @handleAmountTab="trailViewRuntime.handleAmountTab"
    @fillMax="trailViewRuntime.fillMax"
    @submitTask="trailViewHandleSubmit"
    @startPricePoll="trailViewRuntime.refreshPosition"
  />
</template>
