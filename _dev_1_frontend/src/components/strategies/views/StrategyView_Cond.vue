<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { computed, ref, watch } from 'vue'
import StrategyCond from '@/components/strategies/StrategyCond.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { useToast } from '@/composables/shared/useToast'
import { useCpmTaskDirectionLock } from '@/components/plans/slots/cpmTaskDirectionLock'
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

const condViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'futuresAction', 'positionSide', 'orderMode', 'orderAmount', 'triggerPrice'],
  strategyKey: 'cond',
  enablePricePolling: true,
  defaultOrderMode: 'BY_QUOTE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: false,
    marketRules: false,
  },
})
const cpmDirectionLock = useCpmTaskDirectionLock(props, condViewRuntime)
const condStrategyRef = ref(null)
const isPredictionMarket = computed(() => condViewRuntime.marketType.value === 'PM')
const condPmForm = computed(() => resolvePmFormFromStrategyRef(condStrategyRef.value))
const condPmTokenId = computed(() => resolvePmExecutionTokenIdFromStrategyRef(condStrategyRef.value))
const condAccountBlockedReason = computed(() => resolvePredictionMarketStrategyBlockedReason({
  selectedAccount: props.selectedAccount,
  strategyKey: 'cond',
  marketType: condViewRuntime.marketType.value,
  cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
}))
const condPmProviderMismatch = computed(() => isPredictionMarket.value
  ? resolvePmProviderAccountMismatchReason({
      form: condPmForm.value,
      selectedOption: resolvePmSelectedOptionFromStrategyRef(condStrategyRef.value),
      selectedAccount: props.selectedAccount,
    })
  : '')

const COND_ORDER_TYPE_STORAGE_KEY = 'cond_order_type_default'
const COND_TRIGGER_PRICE_REF_STORAGE_KEY = 'cond_trigger_price_ref_default'

const condNormalizeOrderType = (raw) => {
  const v = String(raw || '')
    .trim()
    .toUpperCase()
  return v === 'MARKET' ? 'MARKET' : 'LIMIT'
}

const condNormalizeTimeInForce = (raw) => {
  const v = String(raw || '')
    .trim()
    .toUpperCase()
  if (['PO', 'POST_ONLY', 'POSTONLY', 'GTX', 'POST-ONLY'].includes(v)) return 'PO'
  if (v === 'ALO') return 'ALO'
  if (v === 'IOC') return 'IOC'
  if (v === 'FOK') return 'FOK'
  if (v === 'FAK') return 'FAK'
  if (v === 'GTC_PO') return 'GTC_PO'
  return 'GTC'
}

const condToSixSignificantNumber = (raw) => {
  const n = parseFloat(raw)
  if (!Number.isFinite(n) || n <= 0) return null
  return Number(n.toPrecision(6))
}

const condToSixSignificantText = (raw) => {
  const n = condToSixSignificantNumber(raw)
  if (!Number.isFinite(n) || n <= 0) return ''
  return n.toLocaleString('en-US', {
    useGrouping: false,
    maximumSignificantDigits: 6,
  })
}

const condOrderType = ref(condNormalizeOrderType(localStorage.getItem(COND_ORDER_TYPE_STORAGE_KEY)))
const condOrderPrice = ref('')
const condTimeInForce = ref('GTC')
const condViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedTask
    ? props.copiedTask
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)
const condTriggerPriceRef = ref(
  (() => {
    const saved =
      typeof localStorage !== 'undefined'
        ? localStorage.getItem(COND_TRIGGER_PRICE_REF_STORAGE_KEY)
        : ''
    return (
      String(saved || '')
        .trim()
        .toUpperCase() || 'LAST'
    )
  })(),
)

const condExchangeId = computed(() =>
  String(condViewRuntime.selectedExchangeId.value || '')
    .trim()
    .toLowerCase(),
)
const condIsSpotMarket = computed(
  () =>
    String(condViewRuntime.marketType.value || '')
      .trim()
      .toUpperCase() === 'SPOT',
)
const condIsFuturesMarket = computed(
  () =>
    String(condViewRuntime.marketType.value || '')
      .trim()
      .toUpperCase() === 'FUTURES',
)
const condIsGateFamily = computed(
  () => condExchangeId.value === 'gate' || condExchangeId.value === 'gateio',
)
const condIsHyperliquid = computed(() => condExchangeId.value === 'hyperliquid')
const condIsBitget = computed(() => condExchangeId.value === 'bitget')
const condIsBinance = computed(
  () => condExchangeId.value === 'binance' || condExchangeId.value === 'bn',
)
const condIsBybit = computed(() => condExchangeId.value === 'bybit')
const condForceGtc = computed(() => {
  if (condIsSpotMarket.value) return condIsBitget.value
  return condIsBitget.value || condIsGateFamily.value || condIsHyperliquid.value
})
const condSupportsFuturesPostOnly = computed(
  () =>
    condIsFuturesMarket.value &&
    condNormalizeOrderType(condOrderType.value) !== 'MARKET' &&
    (condIsBinance.value || condIsBybit.value),
)

const condIsEmbeddedCpmTask = computed(() => {
  if (props.mode !== 'EMBEDDED') return false
  const slotKind = String(props.slotConfig?._tk ?? props.slotConfig?._trayMeta?._tk ?? '')
    .trim()
    .toLowerCase()
  if (slotKind === 'cp') return true
  const planType = String(props.planParams?.type ?? props.planParams?.plan_type ?? '')
    .trim()
    .toLowerCase()
  return planType === 'plan_both_cpm'
})

const condTriggerAllowedValues = computed(() => {
  if (isPredictionMarket.value) return ['LAST', 'MID']
  if (condIsSpotMarket.value) {
    if (condIsBitget.value) return ['LAST', 'MARK']
    return ['LAST']
  }
  if (condIsHyperliquid.value) return ['LAST']
  if (['okx', 'bybit', 'gate', 'gateio'].includes(condExchangeId.value))
    return ['LAST', 'MARK', 'INDEX']
  return ['LAST', 'MARK']
})

const condNormalizeTriggerRefByExchange = (raw) => {
  const v = String(raw || '')
    .trim()
    .toUpperCase()
  return condTriggerAllowedValues.value.includes(v) ? v : condTriggerAllowedValues.value[0]
}

const condAllowedTimeInForceValues = computed(() => {
  if (isPredictionMarket.value) return condIsHyperliquid.value ? ['GTC', 'IOC', 'ALO'] : ['GTC', 'GTC_PO', 'FOK', 'FAK']
  if (condIsSpotMarket.value) {
    if (condIsBitget.value) return ['GTC']
    if (condIsGateFamily.value) return ['GTC', 'IOC']
    if (condIsHyperliquid.value) return ['GTC', 'IOC', 'ALO']
    return ['GTC', 'IOC', 'FOK']
  }
  if (condForceGtc.value) return ['GTC']
  const values = ['GTC', 'IOC', 'FOK']
  if (condSupportsFuturesPostOnly.value) values.push('PO')
  return values
})

const condNormalizeTimeInForceByExchange = (raw) => {
  const normalized = condNormalizeTimeInForce(raw)
  return condAllowedTimeInForceValues.value.includes(normalized)
    ? normalized
    : condAllowedTimeInForceValues.value[0]
}

const condViewApplyPreset = (params) => {
  condViewRuntime.applyCommonPreset(params)
  if (!params || typeof params !== 'object') return
  const isPmPreset = String(params.marketType || params.market_type || '').toUpperCase() === 'PM'
  if (isPmPreset && params.triggerPrice != null) {
    condViewRuntime.triggerPrice.value = formatPmOptionalPriceText(params.triggerPrice)
  }

  const triggerRef = condNormalizeTriggerRefByExchange(
    (isPmPreset ? params.pmTriggerPriceType : params.triggerPriceRef) ?? condTriggerPriceRef.value,
  )
  condTriggerPriceRef.value = triggerRef

  const orderType = condNormalizeOrderType(
    params.orderType ?? params.order_type ?? condOrderType.value,
  )
  condOrderType.value = orderType

  const tif = condNormalizeTimeInForceByExchange(
    params.timeInForce ?? params.time_in_force ?? condTimeInForce.value,
  )
  condTimeInForce.value = tif

  const rawOrderPrice = params.orderPrice ?? params.order_price ?? params.limitPrice
  if (rawOrderPrice !== undefined && rawOrderPrice !== null && rawOrderPrice !== '') {
    condOrderPrice.value = isPmPreset ? formatPmOptionalPriceText(rawOrderPrice) : condToSixSignificantText(rawOrderPrice)
  }
}

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    condViewApplyPreset(planParams)
    condViewApplyPreset(slotConfig)
  },
  { immediate: true, deep: true },
)

watch(
  () => props.copiedTask,
  (value) => {
    if (props.mode !== 'STANDALONE' || !value) return
    condViewApplyPreset(value)
  },
  { immediate: true, deep: true },
)

watch(
  condOrderType,
  (next) => {
    const normalized = condNormalizeOrderType(next)
    if (normalized !== next) {
      condOrderType.value = normalized
      return
    }
    localStorage.setItem(COND_ORDER_TYPE_STORAGE_KEY, normalized)
  },
  { immediate: true },
)

watch(
  [condTriggerAllowedValues, condTriggerPriceRef],
  ([allowedValues, triggerRef]) => {
    if (!Array.isArray(allowedValues) || allowedValues.length === 0) return
    if (!allowedValues.includes(triggerRef)) {
      condTriggerPriceRef.value = 'LAST'
    }
  },
  { immediate: true },
)

watch(
  [condAllowedTimeInForceValues, condOrderType, condTimeInForce],
  ([, orderType, tif]) => {
    if (orderType === 'MARKET') return
    const normalized = condNormalizeTimeInForceByExchange(tif)
    if (normalized !== tif) condTimeInForce.value = normalized
  },
  { immediate: true },
)

watch(
  () => [condViewRuntime.marketType.value, condViewRuntime.futuresSide.value],
  ([marketType, futuresSide]) => {
    if (marketType !== 'SPOT') return

    if (condViewRuntime.futuresAction.value !== 'OPEN') {
      condViewRuntime.futuresAction.value = 'OPEN'
    }

    const normalizedSide = futuresSide === 'SELL' ? 'SELL' : 'BUY'
    if (condViewRuntime.spotSide.value !== normalizedSide) {
      condViewRuntime.spotSide.value = normalizedSide
    }
  },
  { immediate: true },
)

watch(
  () => [condIsHyperliquid.value, condIsSpotMarket.value],
  ([isHl, isSpot], previous = []) => {
    const [prevHl, prevSpot] = previous
    if (!(isHl && isSpot)) return
    if (prevHl && prevSpot) return
    addToast({
      preference: 'hyperliquid_spot_trigger',
      title: tGlobal('strategy.strategy_cond.text.hl_spot_local_trigger_title'),
      message: tGlobal('strategy.strategy_cond.text.hl_spot_local_trigger_message'),
      type: 'warning',
      size: 'normal',
      duration: 1800,
    })
  },
  { immediate: true },
)

const lockedFields = computed(() => {
  const embeddedLocks = props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : []
  const merged = cpmDirectionLock.withCpmDirectionLockedFields(embeddedLocks)
  if (!condIsEmbeddedCpmTask.value) return merged
  // CPM 子任务中的 COND 允许自定义触发价格与触发价类型（最新/标记/指数）
  return merged.filter((field) => field !== 'triggerPrice' && field !== 'triggerPriceRef')
})

const condViewSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !condAccountBlockedReason.value,
      reason: condAccountBlockedReason.value,
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(condPmForm.value.eventIdentifier),
      reason: tGlobal('ui.app.text.prediction_markets_fill_identifier_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(condPmTokenId.value),
      reason: tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: !condPmProviderMismatch.value,
      reason: condPmProviderMismatch.value,
    },
    {
      when: !isPredictionMarket.value,
      valid: !condViewRuntime.tradePairSubmitBlockedReason.value,
      reason: condViewRuntime.tradePairSubmitBlockedReason.value,
    },
    {
      valid: condViewRuntime.amount.value && parseFloat(condViewRuntime.amount.value) > 0,
      reason: tGlobal('strategy.strategy_view_limit.dialog.enter_valid_order_quantity'),
    },
    {
      valid:
        isPredictionMarket.value
        ? parsePmCentsNumber(condViewRuntime.triggerPrice.value) !== null
        :
        Number.isFinite(condToSixSignificantNumber(condViewRuntime.triggerPrice.value)) &&
        condToSixSignificantNumber(condViewRuntime.triggerPrice.value) > 0,
      reason: tGlobal('strategy.strategy_cond.dialog.enter_valid_trigger_price'),
    },
    {
      when: condNormalizeOrderType(condOrderType.value) !== 'MARKET',
      valid:
        isPredictionMarket.value
        ? parsePmCentsNumber(condOrderPrice.value) !== null
        :
        Number.isFinite(condToSixSignificantNumber(condOrderPrice.value)) &&
        condToSixSignificantNumber(condOrderPrice.value) > 0,
      reason: tGlobal('strategy.strategy_cond.dialog.enter_valid_order_price'),
    },
  ]),
)

const condViewHandleSubmit = (extraPayload = {}) => {
  if (condViewSubmitBlockedReason.value) {
    alert(condViewSubmitBlockedReason.value)
    return
  }
  if (!isPredictionMarket.value && !condViewRuntime.ensureTradePairReadyForSubmit()) return

  if (!condViewRuntime.amount.value || parseFloat(condViewRuntime.amount.value) <= 0) {
    alert(tGlobal('strategy.strategy_view_limit.dialog.enter_valid_order_quantity'))
    return
  }

  const rawTrigger = extraPayload.triggerPrice ?? condViewRuntime.triggerPrice.value
  const triggerPrice = isPredictionMarket.value
    ? Number(convertPmCentsTextToPrice(rawTrigger))
    : condToSixSignificantNumber(rawTrigger)
  if (!Number.isFinite(triggerPrice) || triggerPrice <= 0) {
    alert(tGlobal('strategy.strategy_cond.dialog.enter_valid_trigger_price'))
    return
  }

  const normalizedOrderType = condNormalizeOrderType(extraPayload.orderType ?? condOrderType.value)
  const normalizedTriggerRef = condNormalizeTriggerRefByExchange(
    extraPayload.triggerPriceRef ?? condTriggerPriceRef.value,
  )

  const isMarketOrder = normalizedOrderType === 'MARKET'
  let normalizedOrderPrice = null
  if (!isMarketOrder) {
    const rawOrderPrice = extraPayload.orderPrice ?? condOrderPrice.value
    normalizedOrderPrice = isPredictionMarket.value
      ? Number(convertPmCentsTextToPrice(rawOrderPrice))
      : condToSixSignificantNumber(rawOrderPrice)
    if (!Number.isFinite(normalizedOrderPrice) || normalizedOrderPrice <= 0) {
      alert(tGlobal('strategy.strategy_cond.dialog.enter_valid_order_price'))
      return
    }
  }

  const normalizedTif = isMarketOrder
    ? null
    : condNormalizeTimeInForceByExchange(extraPayload.timeInForce ?? condTimeInForce.value)

  const payload = {
    ...condViewRuntime.buildBasePayload('cond', {
      instant: extraPayload.instant === true,
      triggerPrice,
      triggerPriceRef: normalizedTriggerRef,
      orderType: normalizedOrderType,
      orderPrice: normalizedOrderPrice,
      timeInForce: normalizedTif,
      executionVenue: isPredictionMarket.value || (condIsHyperliquid.value && condIsSpotMarket.value) ? 'LOCAL' : 'EXCHANGE',
      ...(isPredictionMarket.value ? {
        marketType: 'PM',
        market_type: 'PM',
        side: condViewRuntime.futuresSide.value,
        action: '',
        limitExecutionMode: normalizedOrderType,
        limitPrice: normalizedOrderPrice,
        validityType: ['GTC_PO', 'ALO'].includes(normalizedTif) ? 'GTC' : normalizedTif,
        postOnly: !isMarketOrder && ['GTC_PO', 'ALO'].includes(normalizedTif),
        ...buildPmActivationPriceTypePayload(normalizedTriggerRef),
        ...buildPmIdentifierSubmitFields({
          form: condPmForm.value,
          selectedOption: resolvePmSelectedOptionFromStrategyRef(condStrategyRef.value),
          tokenId: condPmTokenId.value,
          selectedAccount: props.selectedAccount,
        }),
      } : {}),
    }),
    _meta: { optimistic: true },
  }

  if (isPredictionMarket.value && !confirmPolymarketMarketBuyQuoteBelowMinIfNeeded({
    selectedAccount: props.selectedAccount,
    marketType: 'PM',
    side: payload.side,
    orderMode: payload.orderMode,
    singleOrderAmount: payload.amount,
    enabled: normalizedOrderType === 'MARKET',
  })) return
  emit('submitTask', payload)
}

usePageConfigMemory('strategy:cond', {
  'cond.condOrderType': condOrderType,
  'cond.condOrderPrice': condOrderPrice,
  'cond.condTimeInForce': condTimeInForce,
  triggerPriceRef: { source: condTriggerPriceRef, allowed: () => condTriggerAllowedValues.value },
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategyCond
    ref="condStrategyRef"
    :selectedAccount="selectedAccount"
    :mode="mode"
    :presetParams="condViewPresetParams"
    :lockedFields="lockedFields"
    :exchangeId="condViewRuntime.selectedExchangeId.value"
    v-model:marketType="condViewRuntime.marketType.value"
    v-model:futuresAction="condViewRuntime.futuresAction.value"
    v-model:futuresSide="condViewRuntime.futuresSide.value"
    v-model:symbol="condViewRuntime.symbol.value"
    :suggestedSymbol="condViewRuntime.suggestedSymbol.value"
    v-model:quoteCurrency="condViewRuntime.quoteCurrency.value"
    v-model:orderMode="condViewRuntime.orderMode.value"
    v-model:amount="condViewRuntime.amount.value"
    :showMaxBtn="condViewRuntime.showMaxBtn.value"
    :maxPosition="condViewRuntime.smartMaxPositionDisplay.value"
    :amountPlaceholder="
      mode === 'EMBEDDED' ? (slotConfig?._embeddedAmountPlaceholder ?? null) : null
    "
    :isFetchingPos="condViewRuntime.isFetchingPos.value"
    v-model:triggerPrice="condViewRuntime.triggerPrice.value"
    v-model:triggerPriceRef="condTriggerPriceRef"
    v-model:orderType="condOrderType"
    v-model:orderPrice="condOrderPrice"
    v-model:timeInForce="condTimeInForce"
    :isSubmitting="isSubmitting"
    :submitBlockedReason="condViewSubmitBlockedReason"
    @handleTabComplete="condViewRuntime.handleTabComplete"
    @toggleQuote="condViewRuntime.toggleQuote"
    @handleAmountTab="condViewRuntime.handleAmountTab"
    @fillMax="condViewRuntime.fillMax"
    @submitTask="condViewHandleSubmit"
    @refreshPosition="condViewRuntime.refreshPosition"
  />
</template>
