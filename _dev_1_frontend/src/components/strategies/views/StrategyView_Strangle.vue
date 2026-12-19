<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { ref, computed, watch } from 'vue'
import StrategyStrangle from '@/components/strategies/StrategyStrangle.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { useScaledGenericTriggerAutoAlign } from '@/components/plans/slots/scaledGenericTriggerAutoAlign'
import { TRAY_KIND } from '@/composables/plan/usePlanStore'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import { resolvePredictionMarketStrategyBlockedReason } from '@/composables/predictionMarkets/predictionMarketStrategyGuards'

// ===== Module: strangleView =====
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

const STRANGLE_EXECUTION_TYPE_STORAGE_KEY = 'strangle_default_exec_type'

const stranglePmBlockedReason = computed(() =>
  resolvePredictionMarketStrategyBlockedReason({
    selectedAccount: props.selectedAccount,
    strategyKey: 'strangle',
    cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
  }),
)

const strangleViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['orderMode', 'triggerPrice', 'triggerCondition'],
  strategyKey: 'strangle',
  enablePricePolling: true,
  forceFutures: true,
  defaultOrderMode: 'BY_QUOTE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: true,
    marketRules: false,
  },
})
useScaledGenericTriggerAutoAlign(props, strangleViewRuntime, { strategyKey: 'strangle' })

// 突破单不提供开/平仓切换，固定为开仓语义
strangleViewRuntime.futuresAction.value = 'OPEN'

const strangleReadStoredExecutionType = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(STRANGLE_EXECUTION_TYPE_STORAGE_KEY) : ''
  const normalized = String(saved || '').trim().toUpperCase()
  return ['EXCHANGE', 'LOCAL', 'LOCAL_MARKET'].includes(normalized) ? normalized : 'EXCHANGE'
}

const strangleExecutionType = ref(strangleReadStoredExecutionType())
const strangleTriggerPriceRef = ref('MARK')
const strangleLongDistance = ref(1.5)
const strangleShortDistance = ref(1.5)
const strangleLongAmount = ref('')
const strangleShortAmount = ref('')
const strangleOCO = ref(true)
const strangleViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedTask
    ? props.copiedTask
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)

const isHyperliquid = computed(
  () => String(strangleViewRuntime.selectedExchangeId.value || '').toLowerCase() === 'hyperliquid',
)

const isEmbeddedHandoffBracketHead = computed(() => {
  if (props.mode !== 'EMBEDDED') return false
  const handoffType = String(props.planParams?.handoffType || '')
    .trim()
    .toUpperCase()
  if (handoffType !== 'BRACKET') return false
  const trayKind = String(props.slotConfig?._tk ?? props.slotConfig?._trayMeta?._tk ?? '')
    .trim()
    .toLowerCase()
  return trayKind === TRAY_KIND.HANDOFF_BRACKET_HEAD
})

const lockedFields = computed(() => {
  const embeddedLocks = props.mode === 'EMBEDDED' ? [...(props.slotConfig?._readOnlyFields || [])] : []
  const uniqueLocks = [...new Set(embeddedLocks)]
  if (isEmbeddedHandoffBracketHead.value) {
    return uniqueLocks.filter((field) => field !== 'amount')
  }
  return uniqueLocks
})

const strangleEmbeddedQuota = computed(() => {
  if (props.mode !== 'EMBEDDED') return null
  const raw =
    props.slotConfig?._limitInfo?.remaining ??
    props.slotConfig?._embeddedAmountFillValue ??
    props.slotConfig?._embeddedAmountPlaceholder
  const parsed = Number(raw)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
})

const strangleEmbeddedQuotaText = computed(() => {
  if (strangleEmbeddedQuota.value === null) return ''
  return formatPlainNumberText(strangleEmbeddedQuota.value)
})

const strangleViewApplyPreset = (params) => {
  strangleViewRuntime.applyCommonPreset(params)
  if (!params || typeof params !== 'object') return

  if (params.strangleExecutionType) strangleExecutionType.value = params.strangleExecutionType
  const savedTriggerPriceRef = String(
    params.strangleTriggerPriceRef || params.triggerPriceRef || '',
  ).toUpperCase()
  if (
    !isHyperliquid.value &&
    (savedTriggerPriceRef === 'MARK' || savedTriggerPriceRef === 'LAST')
  ) {
    strangleTriggerPriceRef.value = savedTriggerPriceRef
  }
  if (params.strangleLongDistance !== undefined && params.strangleLongDistance !== null) {
    strangleLongDistance.value = params.strangleLongDistance
  }
  if (params.strangleShortDistance !== undefined && params.strangleShortDistance !== null) {
    strangleShortDistance.value = params.strangleShortDistance
  }
  const handoffHeadAmount =
    isEmbeddedHandoffBracketHead.value && params.totalAmount !== undefined && params.totalAmount !== null
      ? params.totalAmount
      : params.amount

  if (params.strangleLongAmount !== undefined && params.strangleLongAmount !== null && params.strangleLongAmount !== '') {
    strangleLongAmount.value = params.strangleLongAmount
  } else if (handoffHeadAmount !== undefined && handoffHeadAmount !== null && handoffHeadAmount !== '') {
    strangleLongAmount.value = handoffHeadAmount
  }
  if (params.strangleShortAmount !== undefined && params.strangleShortAmount !== null && params.strangleShortAmount !== '') {
    strangleShortAmount.value = params.strangleShortAmount
  } else if (handoffHeadAmount !== undefined && handoffHeadAmount !== null && handoffHeadAmount !== '') {
    strangleShortAmount.value = handoffHeadAmount
  }
  if (params.strangleOCO !== undefined) strangleOCO.value = !!params.strangleOCO
}

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    strangleViewApplyPreset(planParams)
    strangleViewApplyPreset(slotConfig)
  },
  { immediate: true, deep: true },
)

watch(
  () => props.copiedTask,
  (value) => {
    if (props.mode !== 'STANDALONE' || !value) return
    strangleViewApplyPreset(value)
  },
  { immediate: true, deep: true },
)

watch(strangleViewRuntime.futuresAction, (value) => {
  if (value !== 'OPEN') {
    strangleViewRuntime.futuresAction.value = 'OPEN'
  }
})

watch(
  [isHyperliquid, strangleTriggerPriceRef],
  ([isHl, currentRef]) => {
    if (isHl && currentRef !== 'MARK') {
      strangleTriggerPriceRef.value = 'MARK'
    }
  },
  { immediate: true },
)

const strangleViewHandleSubmit = () => {
  if (stranglePmBlockedReason.value) {
    alert(stranglePmBlockedReason.value)
    return
  }
  if (!strangleViewRuntime.ensureTradePairReadyForSubmit()) return

  const longAmt = parseFloat(strangleLongAmount.value)
  const shortAmt = parseFloat(strangleShortAmount.value)
  if (!Number.isFinite(longAmt) || longAmt <= 0 || !Number.isFinite(shortAmt) || shortAmt <= 0) {
    alert(tGlobal('strategy.strategy_view_strangle.dialog.enter_valid_long_short_order_quantity'))
    return
  }

  if (strangleEmbeddedQuota.value !== null) {
    const remainingQuota = strangleEmbeddedQuota.value
    const epsilon = 1e-8
    if (strangleOCO.value) {
      if (longAmt > remainingQuota + epsilon) {
        alert(
          tGlobal('strategy.strategy_view_strangle.dialog.cancel_another_order_long_amount_exceeds_remaining_quota_param0_param1', {
            p0: formatPlainNumberText(longAmt),
            p1: strangleEmbeddedQuotaText.value,
          }),
        )
        return
      }
      if (shortAmt > remainingQuota + epsilon) {
        alert(
          tGlobal('strategy.strategy_view_strangle.dialog.cancel_another_order_short_amount_exceeds_remaining_quota_param0_param1', {
            p0: formatPlainNumberText(shortAmt),
            p1: strangleEmbeddedQuotaText.value,
          }),
        )
        return
      }
    } else {
      const totalAmt = longAmt + shortAmt
      if (totalAmt > remainingQuota + epsilon) {
        alert(
          tGlobal('strategy.strategy_view_strangle.dialog.keep_another_order_total_amount_exceeds_remaining_quota_param0_param1', {
            p0: formatPlainNumberText(totalAmt),
            p1: strangleEmbeddedQuotaText.value,
          }),
        )
        return
      }
    }
  }

  if (
    strangleLongDistance.value === '' ||
    strangleLongDistance.value === undefined ||
    strangleShortDistance.value === '' ||
    strangleShortDistance.value === undefined
  ) {
    alert(tGlobal('strategy.strategy_view_strangle.dialog.fill_ratio_triggering_long_orders_ratio_triggering_short_orders'))
    return
  }

  const payloadOverrides = {
    amount: longAmt,
    executionMode: 'MARKET',
    timeoutBehavior: 'CANCEL',
    strangleExecutionType: strangleExecutionType.value,
    strangleLongDistance: strangleLongDistance.value,
    strangleShortDistance: strangleShortDistance.value,
    strangleLongAmount: longAmt,
    strangleShortAmount: shortAmt,
    strangleOCO: strangleOCO.value,
    _meta: { optimistic: true, openingSides: ['LONG', 'SHORT'] },
  }

  if (strangleExecutionType.value === 'EXCHANGE') {
    const triggerPriceRefPayload = isHyperliquid.value ? 'MARK' : strangleTriggerPriceRef.value
    payloadOverrides.strangleTriggerPriceRef = triggerPriceRefPayload
    payloadOverrides.triggerPriceRef = triggerPriceRefPayload
  }

  const payload = strangleViewRuntime.buildBasePayload('strangle', payloadOverrides)

  emit('submitTask', payload)
}

usePageConfigMemory('strategy:strangle', {
  'strangle.strangleExecutionType': strangleExecutionType,
  triggerPriceRef: { source: strangleTriggerPriceRef, allowed: () => isHyperliquid.value ? ['MARK'] : ['LAST', 'MARK'] },
  'strangle.strangleLongDistance': strangleLongDistance,
  'strangle.strangleShortDistance': strangleShortDistance,
  'strangle.strangleLongAmount': strangleLongAmount,
  'strangle.strangleShortAmount': strangleShortAmount,
  'strangle.strangleOCO': strangleOCO,
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategyStrangle
    :mode="mode"
    :presetParams="strangleViewPresetParams"
    :lockedFields="lockedFields"
    v-model:symbol="strangleViewRuntime.symbol.value"
    :suggestedSymbol="strangleViewRuntime.suggestedSymbol.value"
    v-model:quoteCurrency="strangleViewRuntime.quoteCurrency.value"
    :exchangeId="strangleViewRuntime.selectedExchangeId.value"
    v-model:triggerPrice="strangleViewRuntime.triggerPrice.value"
    :currentPriceRef="strangleViewRuntime.currentPriceRef.value"
    :amountPlaceholder="mode === 'EMBEDDED' ? (slotConfig?._embeddedAmountPlaceholder ?? null) : null"
    v-model:strangleExecutionType="strangleExecutionType"
    v-model:strangleTriggerPriceRef="strangleTriggerPriceRef"
    v-model:orderMode="strangleViewRuntime.orderMode.value"
    v-model:strangleLongDistance="strangleLongDistance"
    v-model:strangleShortDistance="strangleShortDistance"
    v-model:strangleLongAmount="strangleLongAmount"
    v-model:strangleShortAmount="strangleShortAmount"
    v-model:strangleOCO="strangleOCO"
    :isSubmitting="isSubmitting"
    :submitBlockedReason="strangleViewRuntime.tradePairSubmitBlockedReason.value"
    :triggerCondition="strangleViewRuntime.triggerCondition.value"
    @toggleTriggerCondition="strangleViewRuntime.toggleTriggerCondition"
    @toggleQuote="strangleViewRuntime.toggleQuote"
    @handleTabComplete="strangleViewRuntime.handleTabComplete"
    @startPricePoll="strangleViewRuntime.refreshPosition"
    @submitTask="strangleViewHandleSubmit"
  />
</template>
