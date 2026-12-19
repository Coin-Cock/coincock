<script setup>
import { computed, watch } from 'vue'
import StrategyManualExit from '@/components/strategies/StrategyManualExit.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { resolvePredictionMarketStrategyBlockedReason } from '@/composables/predictionMarkets/predictionMarketStrategyGuards'

// ===== Module: manualExitView =====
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

const manualExitPmBlockedReason = computed(() =>
  resolvePredictionMarketStrategyBlockedReason({
    selectedAccount: props.selectedAccount,
    strategyKey: 'manual_exit',
  }),
)

const manualExitViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'positionSide', 'orderMode', 'orderAmount'],
  strategyKey: 'manual_exit',
  enablePricePolling: false,
  forceFutures: true,
  defaultOrderMode: 'BY_BASE',
  tradePairControlBehavior: {
    feedReference: false,
  },
})

const manualExitViewApplyFixedRuntime = () => {
  manualExitViewRuntime.marketType.value = 'FUTURES'
  manualExitViewRuntime.orderMode.value = 'BY_BASE'
  manualExitViewRuntime.futuresAction.value = 'CLOSE'
}

manualExitViewApplyFixedRuntime()

const lockedFields = computed(() => {
  return props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : []
})
const manualExitViewPresetParams = computed(() => ({
  ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
  ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
}))

const planQuota = computed(() => {
  if (manualExitViewRuntime.slotLimitInfo.value && Number.isFinite(parseFloat(manualExitViewRuntime.slotLimitInfo.value.remaining))) {
    return parseFloat(manualExitViewRuntime.slotLimitInfo.value.remaining)
  }
  const quota = parseFloat(props.slotConfig?.quota || 0)
  if (Number.isFinite(quota) && quota > 0) return quota
  return manualExitViewRuntime.remainingQuota.value
})

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    manualExitViewRuntime.applyCommonPreset(planParams)
    manualExitViewRuntime.applyCommonPreset(slotConfig)
    manualExitViewApplyFixedRuntime()
  },
  { immediate: true, deep: true },
)

const manualExitViewHandleSubmit = (childPayload = {}) => {
  if (manualExitPmBlockedReason.value) {
    alert(manualExitPmBlockedReason.value)
    return
  }
  if (!manualExitViewRuntime.ensureTradePairReadyForSubmit()) return
  const payload = {
    ...manualExitViewRuntime.buildBasePayload('manual_exit', {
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
  <StrategyManualExit
    :mode="mode"
    :presetParams="manualExitViewPresetParams"
    :lockedFields="lockedFields"
    v-model:symbol="manualExitViewRuntime.symbol.value"
    v-model:quoteCurrency="manualExitViewRuntime.quoteCurrency.value"
    v-model:amount="manualExitViewRuntime.amount.value"
    v-model:futuresSide="manualExitViewRuntime.futuresSide.value"
    v-model:marketType="manualExitViewRuntime.marketType.value"
    v-model:orderMode="manualExitViewRuntime.orderMode.value"
    :suggestedSymbol="manualExitViewRuntime.suggestedSymbol.value"
    :maxPosition="manualExitViewRuntime.smartMaxPositionDisplay.value"
    :planQuota="planQuota"
    :isFetchingPos="manualExitViewRuntime.isFetchingPos.value"
    :isSubmitting="isSubmitting"
    :submitBlockedReason="manualExitViewRuntime.tradePairSubmitBlockedReason.value"
    @handleTabComplete="manualExitViewRuntime.handleTabComplete"
    @toggleQuote="manualExitViewRuntime.toggleQuote"
    @submitTask="manualExitViewHandleSubmit"
    @refreshPosition="manualExitViewRuntime.refreshPosition"
    @fillMax="manualExitViewRuntime.fillMax"
  />
</template>
