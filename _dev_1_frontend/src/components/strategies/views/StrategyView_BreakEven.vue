<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { ref, computed, watch } from 'vue'
import StrategyBreakEven from '@/components/strategies/StrategyBreakEven.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { resolvePredictionMarketStrategyBlockedReason } from '@/composables/predictionMarkets/predictionMarketStrategyGuards'

// ===== Module: breakEvenView =====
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

const BREAK_EVEN_CLOSE_SIDE_STORAGE_KEY = 'strategy_be_close_side'
const BREAK_EVEN_EXECUTION_TYPE_STORAGE_KEY = 'be_default_exec_type'
const BREAK_EVEN_PREMIUM_MODE_STORAGE_KEY = 'be_premium_mode_select'

const breakEvenNormalizeCloseSide = (raw) =>
  String(raw || '').trim().toUpperCase() === 'SHORT' ? 'SHORT' : 'LONG'
const breakEvenNormalizePmPriceType = (raw) =>
  String(raw || '').trim().toUpperCase() === 'MID' ? 'MID' : 'LAST'
const breakEvenReadStoredCloseSide = () => {
  const saved =
    typeof localStorage !== 'undefined' ? localStorage.getItem(BREAK_EVEN_CLOSE_SIDE_STORAGE_KEY) : ''
  return breakEvenNormalizeCloseSide(saved)
}

const breakEvenPmBlockedReason = computed(() =>
  resolvePredictionMarketStrategyBlockedReason({
    selectedAccount: props.selectedAccount,
    strategyKey: 'break_even',
    marketType: breakEvenViewRuntime.marketType.value,
    cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
  }),
)

const breakEvenViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'orderAmount'],
  strategyKey: 'break_even',
  enablePricePolling: false,
  defaultOrderMode: 'BY_BASE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: false,
    marketRules: false,
  },
})

const breakEvenViewApplyFixedRuntime = () => {
  // 保本损只存在平仓语义，不应该沿用其他页面残留的开仓状态
  breakEvenViewRuntime.futuresAction.value = 'CLOSE'
}

breakEvenViewApplyFixedRuntime()

const breakEvenReadStoredExecutionType = () => {
  const saved =
    typeof localStorage !== 'undefined' ? localStorage.getItem(BREAK_EVEN_EXECUTION_TYPE_STORAGE_KEY) : ''
  const normalized = String(saved || '').trim().toUpperCase()
  return normalized || 'MARKET_MONITOR'
}
const breakEvenNormalizePremiumMode = (raw) =>
  String(raw || '').trim().toUpperCase() === 'MANUAL' ? 'MANUAL' : 'SMART'
const breakEvenReadStoredPremiumMode = () => {
  const saved =
    typeof localStorage !== 'undefined' ? localStorage.getItem(BREAK_EVEN_PREMIUM_MODE_STORAGE_KEY) : ''
  return breakEvenNormalizePremiumMode(saved)
}

const closeSide = ref(breakEvenReadStoredCloseSide())
const executionType = ref(breakEvenReadStoredExecutionType())
const pmPriceType = ref('LAST')
const triggerType = ref('ROI')
const triggerRoi = ref(2.0)
const premiumType = ref(breakEvenReadStoredPremiumMode())
const premiumRate = ref(0.05)
const amountType = ref('COIN')
const spotCostPrice = ref('')

const lockedFields = computed(() => {
  const embeddedLocks = props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : []
  return [...new Set(embeddedLocks)]
})
const breakEvenViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedTask
    ? props.copiedTask
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)

const breakEvenViewApplyPreset = (params) => {
  breakEvenViewRuntime.applyCommonPreset(params)
  if (!params || typeof params !== 'object') return

  if (params.closeSide) closeSide.value = params.closeSide
  if (params.executionType) executionType.value = params.executionType
  if (params.pmPriceType || params.pm_price_type || params.priceType || params.price_type) {
    pmPriceType.value = breakEvenNormalizePmPriceType(
      params.pmPriceType || params.pm_price_type || params.priceType || params.price_type,
    )
  }
  if (params.triggerType) triggerType.value = params.triggerType
  if (params.triggerRoi !== undefined && params.triggerRoi !== null) triggerRoi.value = params.triggerRoi
  if (params.premiumType) premiumType.value = params.premiumType
  if (params.premiumRate !== undefined && params.premiumRate !== null) premiumRate.value = params.premiumRate
  if (params.amountType) amountType.value = params.amountType
  if (params.spotCostPrice !== undefined && params.spotCostPrice !== null) {
    spotCostPrice.value = params.spotCostPrice
  } else if (params.spot_cost_price !== undefined && params.spot_cost_price !== null) {
    spotCostPrice.value = params.spot_cost_price
  } else if (
    String(params.marketType || params.market_type || '').trim().toUpperCase() === 'SPOT' &&
    params.entryPrice !== undefined &&
    params.entryPrice !== null
  ) {
    spotCostPrice.value = params.entryPrice
  }
}

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    breakEvenViewApplyPreset(planParams)
    breakEvenViewApplyPreset(slotConfig)
    breakEvenViewApplyFixedRuntime()
  },
  { immediate: true, deep: true },
)

watch(
  () => props.copiedTask,
  (value) => {
    if (props.mode !== 'STANDALONE' || !value) return
    breakEvenViewApplyPreset(value)
    breakEvenViewApplyFixedRuntime()
  },
  { immediate: true, deep: true },
)

watch(closeSide, (value) => {
  if (typeof localStorage === 'undefined') return
  localStorage.setItem(BREAK_EVEN_CLOSE_SIDE_STORAGE_KEY, breakEvenNormalizeCloseSide(value))
})

const breakEvenViewHandleSubmit = (childPayload = {}) => {
  if (breakEvenPmBlockedReason.value) {
    alert(breakEvenPmBlockedReason.value)
    return
  }
  if (!breakEvenViewRuntime.ensureTradePairReadyForSubmit()) return
  const isSpotMarket =
    String(breakEvenViewRuntime.marketType.value || '')
      .trim()
      .toUpperCase() === 'SPOT'
  const payload = {
    ...breakEvenViewRuntime.buildBasePayload('break_even', {
      orderMode: breakEvenViewRuntime.orderMode.value || 'BY_BASE',
      action: 'CLOSE',
      ...(isSpotMarket ? { side: 'SELL' } : {}),
    }),
    ...childPayload,
    _meta: { optimistic: true },
  }

  emit('submitTask', payload)
}

usePageConfigMemory('strategy:break_even', {
  positionSide: { source: closeSide, allowed: ['LONG', 'SHORT'], defaultValue: 'LONG' },
  'break_even.executionType': executionType,
  'break_even.pmPriceType': pmPriceType,
  'break_even.triggerType': triggerType,
  'beTriggerRoi': triggerRoi,
  'bePremiumType': premiumType,
  'bePremiumRate': premiumRate,
  'break_even.amountType': amountType,
  'break_even.spotCostPrice': spotCostPrice,
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategyBreakEven
    :mode="mode"
    :presetParams="breakEvenViewPresetParams"
    :lockedFields="lockedFields"
    :overrideEntryPrice="slotConfig?.entryPrice"
    :symbol="breakEvenViewRuntime.symbol.value"
    @update:symbol="breakEvenViewRuntime.symbol.value = $event"
    :suggestedSymbol="breakEvenViewRuntime.suggestedSymbol.value"
    @handleTabComplete="breakEvenViewRuntime.handleTabComplete"
    :quoteCurrency="breakEvenViewRuntime.quoteCurrency.value"
    :submitBlockedReason="breakEvenViewRuntime.tradePairSubmitBlockedReason.value"
    @toggleQuote="breakEvenViewRuntime.toggleQuote"
    :selectedAccount="selectedAccount"
    v-model:marketType="breakEvenViewRuntime.marketType.value"
    :positionEntryPrice="breakEvenViewRuntime.positionEntryPrice.value"
    :positionLongEntry="breakEvenViewRuntime.positionLongEntry.value"
    :positionShortEntry="breakEvenViewRuntime.positionShortEntry.value"
    :positionLongAmt="breakEvenViewRuntime.positionLongAmtDisplay.value"
    :positionShortAmt="breakEvenViewRuntime.positionShortAmtDisplay.value"
    :maxPosition="breakEvenViewRuntime.maxPositionDisplay.value"
    :amountPlaceholder="mode === 'EMBEDDED' ? (slotConfig?._embeddedAmountPlaceholder ?? null) : null"
    :isSubmitting="isSubmitting"
    :isFetchingPos="breakEvenViewRuntime.isFetchingPos.value"
    @submitTask="breakEvenViewHandleSubmit"
    @refreshPosition="breakEvenViewRuntime.refreshPosition"
    v-model:closeSide="closeSide"
    v-model:executionType="executionType"
    v-model:pmPriceType="pmPriceType"
    v-model:triggerType="triggerType"
    v-model:triggerRoi="triggerRoi"
    v-model:premiumType="premiumType"
    v-model:premiumRate="premiumRate"
    v-model:amountType="amountType"
    v-model:spotCostPrice="spotCostPrice"
    v-model:amount="breakEvenViewRuntime.amount.value"
  />
</template>
