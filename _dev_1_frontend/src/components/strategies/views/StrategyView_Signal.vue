<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { ref, computed, watch } from 'vue'
import StrategySignal from '@/components/strategies/StrategySignal.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { resolveFirstSubmitBlockReason } from '@/utils/submitValidation'
import {
  confirmPolymarketMarketBuyQuoteBelowMinIfNeeded,
  resolvePredictionMarketStrategyBlockedReason,
} from '@/composables/predictionMarkets/predictionMarketStrategyGuards'
import {
  buildPmIdentifierSubmitFields,
  isPredictionMarketMarketType,
  resolvePmExecutionTokenIdFromStrategyRef,
  resolvePmFormFromStrategyRef,
  resolvePmProviderAccountMismatchReason,
  resolvePmSelectedOptionFromStrategyRef,
} from '@/components/strategies/predictionMarket/pmShared'

// ===== Module: signalView =====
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

const SIGNAL_DEFAULT_EXEC_TYPE_STORAGE_KEY = 'signal_default_exec_type'
const signalViewReadStoredExecutionType = () => {
  const saved =
    typeof localStorage !== 'undefined'
      ? localStorage.getItem(SIGNAL_DEFAULT_EXEC_TYPE_STORAGE_KEY)
      : ''
  return String(saved || '').trim().toUpperCase() === 'MARKET' ? 'MARKET' : 'CHASE'
}

const signalViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'futuresAction', 'positionSide', 'spotSide', 'orderMode', 'orderAmount'],
  strategyKey: 'signal',
  enablePricePolling: false,
  defaultOrderMode: 'BY_QUOTE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: false,
    marketRules: false,
  },
})

const signalStrategyRef = ref(null)
const chaseTimeoutBehavior = ref(signalViewReadStoredExecutionType())
const chaseInterval = ref(1)
const signalViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedTask
    ? props.copiedTask
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)
const isPredictionMarket = computed(() =>
  isPredictionMarketMarketType(signalViewRuntime.marketType.value),
)
const signalViewPmForm = computed(() => resolvePmFormFromStrategyRef(signalStrategyRef.value))
const signalViewPmExecutionTokenId = computed(() =>
  resolvePmExecutionTokenIdFromStrategyRef(signalStrategyRef.value),
)
const signalViewPmProviderAccountMismatchReason = computed(() =>
  isPredictionMarket.value
    ? resolvePmProviderAccountMismatchReason({
        form: signalViewPmForm.value,
        selectedOption: resolvePmSelectedOptionFromStrategyRef(signalStrategyRef.value),
        selectedAccount: props.selectedAccount,
      })
    : '',
)

const lockedFields = computed(() => {
  const embeddedLocks = props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : []
  return [...new Set(embeddedLocks)]
})

const signalViewApplyPreset = (params) => {
  signalViewRuntime.applyCommonPreset(params)
  if (!params || typeof params !== 'object') return

  if (signalStrategyRef.value?.targetTaskId) {
    signalStrategyRef.value.targetTaskId = ''
  }
  if (params.chaseTimeoutBehavior) chaseTimeoutBehavior.value = params.chaseTimeoutBehavior
  if (params.chaseInterval !== undefined && params.chaseInterval !== null) {
    chaseInterval.value = params.chaseInterval
  }
}

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    signalViewApplyPreset(planParams)
    signalViewApplyPreset(slotConfig)
  },
  { immediate: true, deep: true },
)

watch(
  () => props.copiedTask,
  (value) => {
    if (props.mode !== 'STANDALONE' || !value) return
    signalViewApplyPreset(value)
  },
  { immediate: true, deep: true },
)

const signalViewSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'signal',
        marketType: signalViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
      reason: resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'signal',
        marketType: signalViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
    },
    {
      when: !isPredictionMarket.value,
      valid: !signalViewRuntime.tradePairSubmitBlockedReason.value,
      reason: signalViewRuntime.tradePairSubmitBlockedReason.value,
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(String(signalViewPmForm.value.eventIdentifier || '').trim()),
      reason: tGlobal('ui.app.text.prediction_markets_fill_identifier_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(signalViewPmExecutionTokenId.value),
      reason: tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: !signalViewPmProviderAccountMismatchReason.value,
      reason: signalViewPmProviderAccountMismatchReason.value,
    },
    {
      valid:
        signalViewRuntime.amount.value &&
        parseFloat(signalViewRuntime.amount.value) > 0,
      reason: tGlobal('strategy.strategy_view_chase.dialog.enter_valid_order_quantity'),
    },
  ]),
)

const signalViewHandleSubmit = () => {
  if (!isPredictionMarket.value && !signalViewRuntime.ensureTradePairReadyForSubmit()) return

  if (!signalViewRuntime.amount.value || parseFloat(signalViewRuntime.amount.value) <= 0) {
    alert(tGlobal('strategy.strategy_view_limit.dialog.enter_valid_order_quantity'))
    return
  }

  const signalRef = signalStrategyRef.value
  const pmForm = signalViewPmForm.value
  const pmTokenId = signalViewPmExecutionTokenId.value
  if (isPredictionMarket.value && !String(pmForm.eventIdentifier || '').trim()) {
    alert(tGlobal('ui.app.text.prediction_markets_fill_identifier_first'))
    return
  }
  if (isPredictionMarket.value && !pmTokenId) {
    alert(tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'))
    return
  }
  if (isPredictionMarket.value && signalViewPmProviderAccountMismatchReason.value) {
    alert(signalViewPmProviderAccountMismatchReason.value)
    return
  }
  const payload = signalViewRuntime.buildBasePayload('signal', {
    executionMode: isPredictionMarket.value || chaseTimeoutBehavior.value === 'MARKET' ? 'MARKET' : 'LIMIT_CHASE',
    execution_mode: isPredictionMarket.value || chaseTimeoutBehavior.value === 'MARKET' ? 'MARKET' : 'LIMIT_CHASE',
    timeoutBehavior: 'CANCEL',
    chaseInterval: chaseInterval.value,
    targetTaskId: signalRef?.targetTaskId,
    triggerLimitMode: signalRef?.triggerLimitMode,
    maxTriggerCount: signalRef?.maxTriggerCount,
    initialPause: signalRef?.initialPause,
    ...(isPredictionMarket.value
      ? {
          marketType: 'PM',
          market_type: 'PM',
          orderMode: signalViewRuntime.orderMode.value,
          order_mode: signalViewRuntime.orderMode.value,
          ...buildPmIdentifierSubmitFields({
            form: pmForm,
            selectedOption: resolvePmSelectedOptionFromStrategyRef(signalStrategyRef.value),
            tokenId: pmTokenId,
            selectedAccount: props.selectedAccount,
          }),
        }
      : {}),
    _meta: { optimistic: true },
  })

  if (
    isPredictionMarket.value &&
    !confirmPolymarketMarketBuyQuoteBelowMinIfNeeded({
      enabled: props.mode !== 'EMBEDDED',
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

const onSubmitSuccess = () => {
  if (signalStrategyRef.value?.resetToDefault) {
    signalStrategyRef.value.resetToDefault()
  }
}

defineExpose({ onSubmitSuccess })

usePageConfigMemory('strategy:signal', {
  'signal.chaseTimeoutBehavior': chaseTimeoutBehavior,
  'chaseInterval': chaseInterval,
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategySignal
    ref="signalStrategyRef"
    :mode="mode"
    :presetParams="signalViewPresetParams"
    :lockedFields="lockedFields"
    v-model:marketType="signalViewRuntime.marketType.value"
    v-model:futuresAction="signalViewRuntime.futuresAction.value"
    v-model:futuresSide="signalViewRuntime.futuresSide.value"
    v-model:spotSide="signalViewRuntime.spotSide.value"
    v-model:symbol="signalViewRuntime.symbol.value"
    v-model:quoteCurrency="signalViewRuntime.quoteCurrency.value"
    v-model:orderMode="signalViewRuntime.orderMode.value"
    v-model:amount="signalViewRuntime.amount.value"
    v-model:chaseTimeoutBehavior="chaseTimeoutBehavior"
    v-model:chaseInterval="chaseInterval"
    :suggestedSymbol="signalViewRuntime.suggestedSymbol.value"
    :isSubmitting="isSubmitting"
    :maxPosition="signalViewRuntime.smartMaxPositionDisplay.value"
    :isFetchingPos="signalViewRuntime.isFetchingPos.value"
    :selectedAccount="selectedAccount"
    :submitBlockedReason="signalViewSubmitBlockedReason"
    :showMaxBtn="signalViewRuntime.showMaxBtn.value"
    @handleTabComplete="signalViewRuntime.handleTabComplete"
    @toggleQuote="signalViewRuntime.toggleQuote"
    @submitTask="signalViewHandleSubmit"
    @refreshPosition="signalViewRuntime.refreshPosition"
    @fillMax="signalViewRuntime.fillMax"
  />
</template>
