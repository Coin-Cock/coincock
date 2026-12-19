<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { ref, computed, watch } from 'vue'
import StrategyFlip from '@/components/strategies/StrategyFlip.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { useFlipMarketData } from '../flip/useFlipMarketData'
import { useScaledGenericTriggerAutoAlign } from '@/components/plans/slots/scaledGenericTriggerAutoAlign'
import { resolvePredictionMarketStrategyBlockedReason } from '@/composables/predictionMarkets/predictionMarketStrategyGuards'

// ===== Module: flipView =====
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

const FLIP_OPEN_EXECUTION_METHOD_STORAGE_KEY = 'flip_open_execution_method'
const FLIP_STOP_LOSS_EXECUTION_METHOD_STORAGE_KEY = 'flip_stop_loss_execution_method'
const FLIP_FORWARD_BE_METHOD_STORAGE_KEY = 'flip_forward_be_method'
const FLIP_REVERSE_EXECUTION_METHOD_STORAGE_KEY = 'flip_reverse_execution_method'
const FLIP_REVERSE_BE_METHOD_STORAGE_KEY = 'flip_reverse_be_method'
const FLIP_REVERSE_STOP_METHOD_STORAGE_KEY = 'flip_reverse_stop_method'
const FLIP_MODE_STORAGE_KEY = 'flip_mode'

const flipReadStoredMethod = (key, fallback) => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(key) : ''
  const normalized = String(saved || '').trim().toUpperCase()
  return normalized || fallback
}
const flipPersistStoredMethod = (key, value) => {
  if (typeof localStorage === 'undefined') return
  const normalized = String(value || '').trim().toUpperCase()
  if (!normalized) return
  localStorage.setItem(key, normalized)
}

const flipPmBlockedReason = computed(() =>
  resolvePredictionMarketStrategyBlockedReason({
    selectedAccount: props.selectedAccount,
    strategyKey: 'flip',
  directionSideRepresentsPosition: true,
    cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
  }),
)

const flipViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['futuresAction', 'positionSide', 'orderMode', 'orderAmount', 'triggerPrice', 'triggerCondition'],
  strategyKey: 'flip',
  enablePricePolling: true,
  priceRequestTimeoutMs: 10000,
  forceFutures: true,
  defaultOrderMode: 'BY_QUOTE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: true,
    marketRules: true,
  },
})
const flipMarketData = useFlipMarketData(props, flipViewRuntime)
useScaledGenericTriggerAutoAlign(props, flipViewRuntime, { strategyKey: 'flip' })

const openExecutionMethod = ref(flipReadStoredMethod(FLIP_OPEN_EXECUTION_METHOD_STORAGE_KEY, 'CHASE'))
const forwardTakeProfitPrice = ref('')
const forwardBeMethod = ref(flipReadStoredMethod(FLIP_FORWARD_BE_METHOD_STORAGE_KEY, 'NONE'))
const forwardBeRoi = ref(2.0)
const stopLossPrice = ref('')
const stopLossExecutionMethod = ref(
  flipReadStoredMethod(FLIP_STOP_LOSS_EXECUTION_METHOD_STORAGE_KEY, 'MARKET'),
)
const flipMode = ref(flipReadStoredMethod(FLIP_MODE_STORAGE_KEY, 'SIMULTANEOUS'))
const reverseExecutionMethod = ref(
  flipReadStoredMethod(FLIP_REVERSE_EXECUTION_METHOD_STORAGE_KEY, 'CHASE'),
)
const reverseRatio = ref(100)
const reverseBeMethod = ref(flipReadStoredMethod(FLIP_REVERSE_BE_METHOD_STORAGE_KEY, 'NONE'))
const reverseBeRoi = ref(2.0)
const reverseTakeProfitPrice = ref('')
const reverseStopMethod = ref(flipReadStoredMethod(FLIP_REVERSE_STOP_METHOD_STORAGE_KEY, 'NONE'))
const reverseStopPrice = ref('')
const flipViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedTask
    ? props.copiedTask
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)

const lockedFields = computed(() => {
  if (props.mode !== 'EMBEDDED') return []
  const embeddedLocks = [...(props.slotConfig?._readOnlyFields || [])]
  if (props.slotConfig?._scaledFlipFuturesActionEditable === true) {
    return embeddedLocks.filter((field) => field !== 'futuresAction')
  }
  return embeddedLocks
})

const flipViewApplyPreset = (params) => {
  flipViewRuntime.applyCommonPreset(params)
  if (!params || typeof params !== 'object') return

  if (params.openExecutionMethod) openExecutionMethod.value = params.openExecutionMethod
  if (params.forwardTakeProfitPrice !== undefined && params.forwardTakeProfitPrice !== null) {
    forwardTakeProfitPrice.value = params.forwardTakeProfitPrice
  }
  if (params.forwardBeMethod) forwardBeMethod.value = params.forwardBeMethod
  if (params.forwardBeRoi !== undefined && params.forwardBeRoi !== null) {
    forwardBeRoi.value = params.forwardBeRoi
  }
  if (params.stopLossPrice !== undefined && params.stopLossPrice !== null) stopLossPrice.value = params.stopLossPrice
  if (params.stopLossExecutionMethod) stopLossExecutionMethod.value = params.stopLossExecutionMethod
  if (params.flipMode) flipMode.value = params.flipMode
  if (params.reverseExecutionMethod) reverseExecutionMethod.value = params.reverseExecutionMethod
  if (params.reverseRatio !== undefined && params.reverseRatio !== null) reverseRatio.value = params.reverseRatio
  if (params.reverseBeMethod) reverseBeMethod.value = params.reverseBeMethod
  if (params.reverseBeRoi !== undefined && params.reverseBeRoi !== null) {
    reverseBeRoi.value = params.reverseBeRoi
  }
  if (params.reverseTakeProfitPrice !== undefined && params.reverseTakeProfitPrice !== null) {
    reverseTakeProfitPrice.value = params.reverseTakeProfitPrice
  }
  if (params.reverseStopMethod) reverseStopMethod.value = params.reverseStopMethod
  if (params.reverseStopPrice !== undefined && params.reverseStopPrice !== null) {
    reverseStopPrice.value = params.reverseStopPrice
  }
}

watch(openExecutionMethod, (value) => flipPersistStoredMethod(FLIP_OPEN_EXECUTION_METHOD_STORAGE_KEY, value))
watch(forwardBeMethod, (value) => flipPersistStoredMethod(FLIP_FORWARD_BE_METHOD_STORAGE_KEY, value))
watch(
  stopLossExecutionMethod,
  (value) => flipPersistStoredMethod(FLIP_STOP_LOSS_EXECUTION_METHOD_STORAGE_KEY, value),
)
watch(flipMode, (value) => flipPersistStoredMethod(FLIP_MODE_STORAGE_KEY, value))
watch(
  reverseExecutionMethod,
  (value) => flipPersistStoredMethod(FLIP_REVERSE_EXECUTION_METHOD_STORAGE_KEY, value),
)
watch(reverseBeMethod, (value) => flipPersistStoredMethod(FLIP_REVERSE_BE_METHOD_STORAGE_KEY, value))
watch(
  reverseStopMethod,
  (value) => flipPersistStoredMethod(FLIP_REVERSE_STOP_METHOD_STORAGE_KEY, value),
)

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    flipViewApplyPreset(planParams)
    flipViewApplyPreset(slotConfig)
  },
  { immediate: true, deep: true },
)

watch(
  () => props.copiedTask,
  (value) => {
    if (props.mode !== 'STANDALONE' || !value) return
    flipViewApplyPreset(value)
  },
  { immediate: true, deep: true },
)

const flipViewHandleSubmit = (extraPayload = {}) => {
  if (flipPmBlockedReason.value) {
    alert(flipPmBlockedReason.value)
    return
  }
  if (flipViewRuntime.selectedExchangeId.value === 'hyperliquid' && flipMode.value === 'SIMULTANEOUS') {
    alert(tGlobal('ui.backend.text.flip_requires_sequential_one_way'))
    return
  }
  const isOpenMode = String(flipViewRuntime.futuresAction.value || 'OPEN').trim().toUpperCase() !== 'CLOSE'
  if (!flipViewRuntime.ensureTradePairReadyForSubmit()) return

  if (!flipViewRuntime.amount.value || parseFloat(flipViewRuntime.amount.value) <= 0) {
    alert(tGlobal('strategy.strategy_view_flip.dialog.enter_valid_order_quantity'))
    return
  }

  const payload = flipViewRuntime.buildBasePayload('flip', {
    marketType: 'FUTURES',
    triggerPrice: isOpenMode ? flipViewRuntime.triggerPrice.value || 0 : 0,
    triggerCondition: isOpenMode ? flipViewRuntime.triggerCondition.value : '>=',
    flipAction: extraPayload.flipAction || flipViewRuntime.futuresAction.value,
    openExecutionMethod: openExecutionMethod.value,
    forwardTakeProfitPrice: isOpenMode ? forwardTakeProfitPrice.value : '',
    forwardBeMethod: isOpenMode ? forwardBeMethod.value : 'NONE',
    forwardBeRoi: isOpenMode ? forwardBeRoi.value : '',
    stopLossPrice: stopLossPrice.value,
    stopLossExecutionMethod: stopLossExecutionMethod.value,
    flipMode: flipMode.value,
    reverseExecutionMethod: reverseExecutionMethod.value,
    reverseRatio: reverseRatio.value,
    reverseBeMethod: reverseBeMethod.value,
    reverseBeRoi: reverseBeRoi.value,
    reverseTakeProfitPrice: reverseTakeProfitPrice.value,
    reverseStopMethod: reverseStopMethod.value,
    reverseStopPrice: reverseStopPrice.value,
    executionMode: 'MARKET',
    timeoutBehavior: 'CANCEL',
    _meta: { optimistic: true },
  })

  emit('submitTask', payload)
}

usePageConfigMemory('strategy:flip', {
  'flip.openExecutionMethod': openExecutionMethod,
  'flip.forwardTakeProfitPrice': forwardTakeProfitPrice,
  'flip.forwardBeMethod': forwardBeMethod,
  'flip.forwardBeRoi': forwardBeRoi,
  'flip.stopLossPrice': stopLossPrice,
  'flip.stopLossExecutionMethod': stopLossExecutionMethod,
  'flip.flipMode': flipMode,
  'flip.reverseExecutionMethod': reverseExecutionMethod,
  'flip.reverseRatio': reverseRatio,
  'flip.reverseBeMethod': reverseBeMethod,
  'flip.reverseBeRoi': reverseBeRoi,
  'flip.reverseTakeProfitPrice': reverseTakeProfitPrice,
  'flip.reverseStopMethod': reverseStopMethod,
  'flip.reverseStopPrice': reverseStopPrice,
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategyFlip
    :mode="mode"
    :presetParams="flipViewPresetParams"
    :lockedFields="lockedFields"
    v-model:futuresAction="flipViewRuntime.futuresAction.value"
    v-model:futuresSide="flipViewRuntime.futuresSide.value"
    v-model:triggerPrice="flipViewRuntime.triggerPrice.value"
    :triggerCondition="flipViewRuntime.triggerCondition.value"
    @toggleTriggerCondition="flipViewRuntime.toggleTriggerCondition"
    v-model:symbol="flipViewRuntime.symbol.value"
    :suggestedSymbol="flipViewRuntime.suggestedSymbol.value"
    @handleTabComplete="flipMarketData.handleTabComplete"
    v-model:quoteCurrency="flipViewRuntime.quoteCurrency.value"
    @toggleQuote="flipViewRuntime.toggleQuote"
    v-model:orderMode="flipViewRuntime.orderMode.value"
    v-model:openExecutionMethod="openExecutionMethod"
    v-model:forwardTakeProfitPrice="forwardTakeProfitPrice"
    v-model:forwardBeMethod="forwardBeMethod"
    v-model:forwardBeRoi="forwardBeRoi"
    v-model:amount="flipViewRuntime.amount.value"
    v-model:stopLossPrice="stopLossPrice"
    v-model:stopLossExecutionMethod="stopLossExecutionMethod"
    v-model:flipMode="flipMode"
    v-model:reverseExecutionMethod="reverseExecutionMethod"
    v-model:reverseRatio="reverseRatio"
    v-model:reverseBeMethod="reverseBeMethod"
    v-model:reverseBeRoi="reverseBeRoi"
    v-model:reverseTakeProfitPrice="reverseTakeProfitPrice"
    v-model:reverseStopMethod="reverseStopMethod"
    v-model:reverseStopPrice="reverseStopPrice"
    :isSubmitting="isSubmitting"
    @submitTask="flipViewHandleSubmit"
    :maxPosition="flipViewRuntime.smartMaxPositionDisplay.value"
    :amountPlaceholder="mode === 'EMBEDDED' ? (slotConfig?._embeddedAmountPlaceholder ?? null) : null"
    :isFetchingPos="flipViewRuntime.isFetchingPos.value"
    :submitBlockedReason="flipViewRuntime.tradePairSubmitBlockedReason.value"
    :selectedAccount="selectedAccount"
    :showMaxBtn="flipViewRuntime.showMaxBtn.value"
    :currentPriceRef="flipViewRuntime.currentPriceRef.value"
    :stepSize="flipViewRuntime.currentStepSize.value"
    :minNotional="flipViewRuntime.currentMinNotional.value"
    @handleAmountTab="flipViewRuntime.handleAmountTab"
    @fillMax="flipViewRuntime.fillMax"
    @refreshPosition="flipMarketData.refreshPosition"
  />
</template>
