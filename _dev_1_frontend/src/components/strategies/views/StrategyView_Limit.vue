<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { computed, ref, watch } from 'vue'
import StrategyLimit from '@/components/strategies/StrategyLimit.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { useScaledGenericTriggerAutoAlign } from '@/components/plans/slots/scaledGenericTriggerAutoAlign'
import { useCpmTaskDirectionLock } from '@/components/plans/slots/cpmTaskDirectionLock'
import {
  normalizeLimitExecutionMode,
} from '@/components/strategies/composables/limitInExchangeConfig'
import { resolveFirstSubmitBlockReason } from '@/utils/submitValidation'
import {
  confirmPolymarketMarketBuyQuoteBelowMinIfNeeded,
  resolvePredictionMarketStrategyBlockedReason,
} from '@/composables/predictionMarkets/predictionMarketStrategyGuards'
import {
  isPredictionMarketMarketType,
  normalizePmActivationPriceType,
} from '@/components/strategies/predictionMarket/pmShared'

// ===== Module: limitView =====
// ===== Inputs =====
const props = defineProps({
  mode: { type: String, default: 'STANDALONE' },
  slotConfig: { type: Object, default: () => ({}) },
  planParams: { type: Object, default: null },
  selectedAccount: String,
  availableAccounts: { type: Array, default: () => [] },
  copiedTask: { type: Object, default: null },
  isSubmitting: Boolean,
})

// ===== Outputs =====
const emit = defineEmits(['submitTask'])

const limitViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'futuresAction', 'positionSide', 'orderMode', 'orderAmount', 'triggerPrice', 'triggerCondition'],
  strategyKey: 'limit_in_exchange',
  enablePricePolling: true,
  defaultOrderMode: 'BY_QUOTE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: true,
    marketRules: false,
  },
})
useScaledGenericTriggerAutoAlign(props, limitViewRuntime, { strategyKey: 'limit_in_exchange' })
const cpmDirectionLock = useCpmTaskDirectionLock(props, limitViewRuntime)

const limitExecutionMode = ref('LIMIT')
const marketSlippageType = ref('NONE')
const marketSlippageValue = ref('')
const LIMIT_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY = 'limit_pm_trigger_price_type'
const limitViewUseCache = () => typeof window !== 'undefined'
const limitViewReadStoredPmTriggerPriceType = () => {
  const saved = limitViewUseCache() ? localStorage.getItem(LIMIT_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY) : ''
  return normalizePmActivationPriceType(saved)
}
const pmTriggerPriceType = ref(limitViewReadStoredPmTriggerPriceType())
const limitViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedTask
    ? props.copiedTask
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)

const limitViewNormalizeMarketSlippageType = (rawVal) => {
  const normalized = String(rawVal || '')
    .trim()
    .toUpperCase()
  if (normalized === 'DISTANCE' || normalized === 'RATIO') return normalized
  return 'NONE'
}
const limitViewIsPredictionMarket = computed(() =>
  isPredictionMarketMarketType(limitViewRuntime.marketType.value),
)

const limitViewApplyPreset = (params) => {
  limitViewRuntime.applyCommonPreset(params)
  if (!params || typeof params !== 'object') return

  limitExecutionMode.value = normalizeLimitExecutionMode(
    params.limitExecutionMode ?? params.limit_execution_mode ?? limitExecutionMode.value,
  )
  const presetMarketSlippageType =
    params.marketSlippageType ?? params.market_slippage_type
  if (presetMarketSlippageType !== undefined && presetMarketSlippageType !== null) {
    marketSlippageType.value = limitViewNormalizeMarketSlippageType(presetMarketSlippageType)
  }
  const presetMarketSlippageValue =
    params.marketSlippageValue ?? params.market_slippage_value
  if (presetMarketSlippageValue !== undefined && presetMarketSlippageValue !== null) {
    marketSlippageValue.value = presetMarketSlippageValue
  }
  const presetPmTriggerPriceType =
    params.pmTriggerPriceType ??
    params.pm_trigger_price_type ??
    params.triggerPriceType ??
    params.trigger_price_type
  if (presetPmTriggerPriceType !== undefined && presetPmTriggerPriceType !== null) {
    pmTriggerPriceType.value = normalizePmActivationPriceType(presetPmTriggerPriceType)
  }
}

const lockedFields = computed(() => {
  const embeddedLocks = props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : []
  return cpmDirectionLock.withCpmDirectionLockedFields(embeddedLocks)
})

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    limitViewApplyPreset(planParams)
    limitViewApplyPreset(slotConfig)
  },
  { immediate: true, deep: true },
)

watch(
  () => props.copiedTask,
  (value) => {
    if (props.mode !== 'STANDALONE' || !value) return
    limitViewApplyPreset(value)
  },
  { immediate: true, deep: true },
)

watch(
  () => [limitViewRuntime.marketType.value, limitViewRuntime.futuresSide.value],
  ([marketType, futuresSide]) => {
    if (marketType !== 'SPOT') return

    if (limitViewRuntime.futuresAction.value !== 'OPEN') {
      limitViewRuntime.futuresAction.value = 'OPEN'
    }

    const normalizedSide = futuresSide === 'SELL' ? 'SELL' : 'BUY'
    if (limitViewRuntime.spotSide.value !== normalizedSide) {
      limitViewRuntime.spotSide.value = normalizedSide
    }
  },
  { immediate: true },
)

watch(
  [() => limitViewRuntime.marketType.value, pmTriggerPriceType],
  ([marketType, priceType]) => {
    const normalized = normalizePmActivationPriceType(priceType)
    if (pmTriggerPriceType.value !== normalized) {
      pmTriggerPriceType.value = normalized
      return
    }
    if (!isPredictionMarketMarketType(marketType) || !limitViewUseCache()) return
    localStorage.setItem(LIMIT_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY, normalized)
  },
  { immediate: true },
)

const limitViewSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'limit_in_exchange',
        marketType: limitViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
      reason: resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'limit_in_exchange',
        marketType: limitViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
    },
    {
      when: !limitViewIsPredictionMarket.value,
      valid: !limitViewRuntime.tradePairSubmitBlockedReason.value,
      reason: limitViewRuntime.tradePairSubmitBlockedReason.value,
    },
    {
      valid:
        limitViewRuntime.amount.value &&
        parseFloat(limitViewRuntime.amount.value) > 0,
      reason: tGlobal('strategy.strategy_view_limit.dialog.enter_valid_order_quantity'),
    },
  ]),
)

const limitViewHandleSubmit = (extraPayload = {}) => {
  const normalizedSymbol = limitViewRuntime.normalizeBaseSymbol(limitViewRuntime.symbol.value)
  const isPredictionMarket =
    isPredictionMarketMarketType(extraPayload.marketType || extraPayload.market_type) ||
    limitViewIsPredictionMarket.value

  if (!isPredictionMarket && !limitViewRuntime.ensureTradePairReadyForSubmit()) return

  const amountSource = isPredictionMarket ? extraPayload.amount : limitViewRuntime.amount.value
  if (!amountSource || parseFloat(amountSource) <= 0) {
    alert(tGlobal('strategy.strategy_view_limit.dialog.enter_valid_order_quantity'))
    return
  }

  if (isPredictionMarket) {
    if (
      !confirmPolymarketMarketBuyQuoteBelowMinIfNeeded({
        enabled:
          props.mode !== 'EMBEDDED' &&
          normalizeLimitExecutionMode(extraPayload.limitExecutionMode ?? limitExecutionMode.value) ===
            'MARKET',
        selectedAccount: props.selectedAccount,
        marketType: 'PM',
        side: extraPayload.side ?? limitViewRuntime.futuresSide.value,
        orderMode: extraPayload.orderMode ?? limitViewRuntime.orderMode.value,
        singleOrderAmount: amountSource,
      })
    ) {
      return
    }

    const payload = {
      ...extraPayload,
      strategy_name: 'limit_in_exchange',
      marketType: 'PM',
      market_type: 'PM',
      symbol: '',
      action: '',
      orderMode: extraPayload.orderMode ?? limitViewRuntime.orderMode.value,
      order_mode: extraPayload.orderMode ?? limitViewRuntime.orderMode.value,
      _meta: { optimistic: false },
    }
    emit('submitTask', payload)
    return
  }

  const normalizedExecutionMode = normalizeLimitExecutionMode(
    extraPayload.limitExecutionMode ?? limitExecutionMode.value,
  )
  const rawMarketSlippageType = limitViewNormalizeMarketSlippageType(
    extraPayload.marketSlippageType ?? marketSlippageType.value,
  )
  const rawMarketSlippageValueText = String(
    extraPayload.marketSlippageValue ?? marketSlippageValue.value ?? '',
  ).trim()
  const parsedMarketSlippageValue = Number(rawMarketSlippageValueText)
  const hasValidMarketSlippageValue =
    rawMarketSlippageValueText !== '' &&
    Number.isFinite(parsedMarketSlippageValue) &&
    parsedMarketSlippageValue > 0
  const normalizedMarketSlippageType =
    normalizedExecutionMode === 'MARKET' &&
    rawMarketSlippageType !== 'NONE' &&
    hasValidMarketSlippageValue
      ? rawMarketSlippageType
      : 'NONE'
  const normalizedMarketSlippageValue =
    normalizedMarketSlippageType === 'NONE' ? '' : rawMarketSlippageValueText

  const payload = {
    ...limitViewRuntime.buildBasePayload('limit_in_exchange', {
      limitExecutionMode: normalizedExecutionMode,
      timeoutBehavior: 'CANCEL',
      marketSlippageType: normalizedMarketSlippageType,
      marketSlippageValue: normalizedMarketSlippageValue,
    }),
    ...extraPayload,
    limitExecutionMode: normalizedExecutionMode,
    marketSlippageType: normalizedMarketSlippageType,
    marketSlippageValue: normalizedMarketSlippageValue,
    _meta: { optimistic: true },
  }

  if (limitViewRuntime.marketType.value === 'SPOT') {
    payload.side = limitViewRuntime.futuresSide.value === 'SELL' ? 'SELL' : 'BUY'
    payload.action = ''
  }

  emit('submitTask', payload)
}

usePageConfigMemory('strategy:limit_in_exchange', {
  marketOrderEnabled: {
    source: computed({
      get: () => limitExecutionMode.value === 'MARKET',
      set: (value) => { limitExecutionMode.value = value ? 'MARKET' : 'LIMIT' },
    }),
    allowed: [true, false],
  },
  'limit_in_exchange.marketSlippageType': marketSlippageType,
  'limit_in_exchange.marketSlippageValue': marketSlippageValue,
  'pmTriggerPriceType': pmTriggerPriceType,
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategyLimit
    :mode="mode"
    :presetParams="limitViewPresetParams"
    :lockedFields="lockedFields"
    :planType="planParams?.type"
    :exchangeId="limitViewRuntime.selectedExchangeId.value"
    :selectedAccount="selectedAccount"
    v-model:marketType="limitViewRuntime.marketType.value"
    v-model:futuresAction="limitViewRuntime.futuresAction.value"
    v-model:futuresSide="limitViewRuntime.futuresSide.value"
    v-model:symbol="limitViewRuntime.symbol.value"
    v-model:quoteCurrency="limitViewRuntime.quoteCurrency.value"
    v-model:orderMode="limitViewRuntime.orderMode.value"
    v-model:amount="limitViewRuntime.amount.value"
    v-model:triggerPrice="limitViewRuntime.triggerPrice.value"
    v-model:pmTriggerPriceType="pmTriggerPriceType"
    :currentPriceRef="limitViewRuntime.currentPriceRef.value"
    :triggerCondition="limitViewRuntime.triggerCondition.value"
    :suggestedSymbol="limitViewRuntime.suggestedSymbol.value"
    :showMaxBtn="limitViewRuntime.showMaxBtn.value"
    :maxPosition="limitViewRuntime.smartMaxPositionDisplay.value"
    :amountPlaceholder="mode === 'EMBEDDED' ? (slotConfig?._embeddedAmountPlaceholder ?? null) : null"
    :isFetchingPos="limitViewRuntime.isFetchingPos.value"
    :isSubmitting="isSubmitting"
    :submitBlockedReason="limitViewSubmitBlockedReason"
    v-model:limitExecutionMode="limitExecutionMode"
    v-model:marketSlippageType="marketSlippageType"
    v-model:marketSlippageValue="marketSlippageValue"
    @toggleTriggerCondition="limitViewRuntime.toggleTriggerCondition"
    @handleTabComplete="limitViewRuntime.handleTabComplete"
    @toggleQuote="limitViewRuntime.toggleQuote"
    @handleAmountTab="limitViewRuntime.handleAmountTab"
    @fillMax="limitViewRuntime.fillMax"
    @submitTask="limitViewHandleSubmit"
    @refreshPosition="limitViewRuntime.refreshPosition"
  />
</template>
