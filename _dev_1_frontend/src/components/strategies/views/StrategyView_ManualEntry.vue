<script setup>
import { computed, watch } from 'vue'
import StrategyManualEntry from '@/components/strategies/StrategyManualEntry.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import { resolvePredictionMarketStrategyBlockedReason } from '@/composables/predictionMarkets/predictionMarketStrategyGuards'

// ===== Module: manualEntryView =====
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

const manualEntryPmBlockedReason = computed(() =>
  resolvePredictionMarketStrategyBlockedReason({
    selectedAccount: props.selectedAccount,
    strategyKey: 'manual_entry',
  }),
)

const manualEntryViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'positionSide', 'orderMode', 'orderAmount'],
  strategyKey: 'manual_entry',
  enablePricePolling: true,
  forceFutures: true,
  defaultOrderMode: 'BY_BASE',
})

const manualEntryViewApplyFixedRuntime = () => {
  manualEntryViewRuntime.marketType.value = 'FUTURES'
  manualEntryViewRuntime.orderMode.value = 'BY_BASE'
  manualEntryViewRuntime.futuresAction.value = 'OPEN'
}

manualEntryViewApplyFixedRuntime()

const lockedFields = computed(() => {
  return props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : []
})
const manualEntryViewPresetParams = computed(() => ({
  ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
  ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
  currentPrice: manualEntryViewRuntime.currentPriceRef.value,
}))

const planQuota = computed(() => {
  if (manualEntryViewRuntime.slotLimitInfo.value && Number.isFinite(parseFloat(manualEntryViewRuntime.slotLimitInfo.value.remaining))) {
    return parseFloat(manualEntryViewRuntime.slotLimitInfo.value.remaining)
  }
  const quota = parseFloat(props.slotConfig?.quota || 0)
  if (Number.isFinite(quota) && quota > 0) return quota
  return manualEntryViewRuntime.remainingQuota.value
})

const maxPosition = computed(() => {
  return manualEntryViewRuntime.futuresSide.value === 'BUY'
    ? manualEntryViewRuntime.positionLongAmt.value
    : manualEntryViewRuntime.positionShortAmt.value
})
const maxPositionDisplay = computed(() => formatPlainNumberText(maxPosition.value))

const manualEntryExchangeAvgPrice = computed(() => {
  const side = String(manualEntryViewRuntime.futuresSide.value || '').toUpperCase()
  if (side === 'BUY') return manualEntryViewRuntime.positionLongEntry.value
  if (side === 'SELL') return manualEntryViewRuntime.positionShortEntry.value
  return 0
})

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    manualEntryViewRuntime.applyCommonPreset(planParams)
    manualEntryViewRuntime.applyCommonPreset(slotConfig)
    manualEntryViewApplyFixedRuntime()
  },
  { immediate: true, deep: true },
)

const manualEntryViewHandleSubmit = (childPayload = {}) => {
  if (manualEntryPmBlockedReason.value) {
    alert(manualEntryPmBlockedReason.value)
    return
  }
  if (!manualEntryViewRuntime.ensureTradePairReadyForSubmit()) return
  const payload = {
    ...manualEntryViewRuntime.buildBasePayload('manual_entry', {
      marketType: 'FUTURES',
      orderMode: 'BY_BASE',
      executionMode: 'MARKET',
      timeoutBehavior: 'CANCEL',
    }),
    ...childPayload,
    _meta: { optimistic: false },
  }

  emit('submitTask', payload)
}
</script>

<template>
  <StrategyManualEntry
    :mode="mode"
    :presetParams="manualEntryViewPresetParams"
    :lockedFields="lockedFields"
    v-model:symbol="manualEntryViewRuntime.symbol.value"
    v-model:quoteCurrency="manualEntryViewRuntime.quoteCurrency.value"
    v-model:amount="manualEntryViewRuntime.amount.value"
    v-model:futuresSide="manualEntryViewRuntime.futuresSide.value"
    v-model:marketType="manualEntryViewRuntime.marketType.value"
    v-model:orderMode="manualEntryViewRuntime.orderMode.value"
    :suggestedSymbol="manualEntryViewRuntime.suggestedSymbol.value"
    :maxPosition="maxPositionDisplay"
    :exchangeAvgPrice="manualEntryExchangeAvgPrice"
    :planQuota="planQuota"
    :isFetchingPos="manualEntryViewRuntime.isFetchingPos.value"
    :isSubmitting="isSubmitting"
    :submitBlockedReason="manualEntryViewRuntime.tradePairSubmitBlockedReason.value"
    @handleTabComplete="manualEntryViewRuntime.handleTabComplete"
    @toggleQuote="manualEntryViewRuntime.toggleQuote"
    @submitTask="manualEntryViewHandleSubmit"
    @refreshPosition="manualEntryViewRuntime.refreshPosition"
    @fillMax="manualEntryViewRuntime.fillMax"
  />
</template>
