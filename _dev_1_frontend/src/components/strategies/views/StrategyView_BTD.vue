<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { computed, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import StrategyBTD from '../StrategyBTD.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { getBTDActionKey } from '../BTD/BTDTracking'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import { useCpmTaskDirectionLock } from '@/components/plans/slots/cpmTaskDirectionLock'
import {
  formatPmOptionalPriceText,
  formatPmPriceText,
  buildPmActivationPriceTypePayload,
  buildPmIdentifierSubmitFields,
  convertPmCentsTextToPrice,
  parsePmCentsNumber,
  resolvePmExecutionTokenIdFromStrategyRef,
  resolvePmFormFromStrategyRef,
  resolvePmProviderAccountMismatchReason,
  resolvePmSelectedOptionFromStrategyRef,
} from '../predictionMarket/pmShared'
import {
  confirmPolymarketMarketBuyQuoteBelowMinIfNeeded,
  resolvePredictionMarketStrategyBlockedReason,
} from '@/composables/predictionMarkets/predictionMarketStrategyGuards'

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

const runtime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'futuresAction', 'positionSide', 'orderMode', 'orderAmount'],
  strategyKey: 'btd',
  enablePricePolling: true,
  defaultOrderMode: 'BY_QUOTE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: true,
    marketRules: false,
  },
})
const cpmDirectionLock = useCpmTaskDirectionLock(props, runtime)
const btdStrategyRef = ref(null)
const isPm = computed(() => runtime.marketType.value === 'PM')
const pmForm = computed(() => resolvePmFormFromStrategyRef(btdStrategyRef.value))
const pmToken = computed(() => resolvePmExecutionTokenIdFromStrategyRef(btdStrategyRef.value))
const activationPrice = ref('')
const callbackRate = ref(1)
const callbackMode = ref('PCT')
const callbackDistance = ref('')
const executionMethod = ref(localStorage.getItem('btd_default_exec_type') || 'CHASE')
const rsiMode = ref('NONE')
const rsiTimeframe = ref(localStorage.getItem('rsi_default_tf') || '15m')
const rsiThreshold = ref('')
const pmTriggerPriceType = ref('MID')
const presetParams = computed(() =>
  props.mode === 'STANDALONE'
    ? props.copiedTask || {}
    : { ...props.planParams, ...props.slotConfig },
)
const lockedFields = computed(() => [
  ...cpmDirectionLock.withCpmDirectionLockedFields(
    props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : [],
  ),
  'executionVenue',
])
const maxPosition = computed(() =>
  formatPlainNumberText(
    props.mode === 'EMBEDDED' ? props.slotConfig?.quota || 0 : runtime.smartMaxPosition.value,
  ),
)
const submitButtonText = computed(() => {
  if (props.mode === 'EMBEDDED')
    return tGlobal('strategy.strategy_view_trail.button.confirm_configuration')
  if (props.isSubmitting) return tGlobal('strategy.strategy_view_trail.button.submitting')
  return tGlobal(
    'strategy.strategy_btd.text.' +
      getBTDActionKey({
        marketType: runtime.marketType.value,
        side: runtime.futuresSide.value,
        action: runtime.futuresAction.value,
      }),
  )
})
const submitButtonClass = computed(() =>
  props.mode === 'EMBEDDED'
    ? 'btn-purple'
    : runtime.futuresSide.value === 'BUY'
      ? 'btn-green'
      : 'btn-red',
)
const invalidField = (field) =>
  tGlobal('strategy.strategy_btd.text.invalid_configuration', { field })
const submitBlockedReason = computed(() => {
  const accountReason = resolvePredictionMarketStrategyBlockedReason({
    selectedAccount: props.selectedAccount,
    strategyKey: 'btd',
    marketType: runtime.marketType.value,
    cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
  })
  if (accountReason) return accountReason
  if (!isPm.value && runtime.tradePairSubmitBlockedReason.value)
    return runtime.tradePairSubmitBlockedReason.value
  if (isPm.value) {
    if (!String(pmForm.value.eventIdentifier || '').trim())
      return tGlobal('ui.app.text.prediction_markets_fill_identifier_first')
    if (!pmToken.value)
      return tGlobal('ui.app.text.prediction_markets_choose_specific_market_first')
    const mismatch = resolvePmProviderAccountMismatchReason({
      form: pmForm.value,
      selectedOption: resolvePmSelectedOptionFromStrategyRef(btdStrategyRef.value),
      selectedAccount: props.selectedAccount,
    })
    if (mismatch) return mismatch
  }
  if (!['BUY', 'SELL'].includes(runtime.futuresSide.value))
    return tGlobal('strategy.strategy_trail.button.please_select_direction')
  if (!Number.isFinite(Number(runtime.amount.value)) || Number(runtime.amount.value) <= 0)
    return tGlobal('strategy.strategy_view_trail.dialog.enter_valid_order_quantity')
  const callback = Number(
    callbackMode.value === 'DIST' ? callbackDistance.value : callbackRate.value,
  )
  if (
    !Number.isFinite(callback) ||
    callback <= 0 ||
    (callbackMode.value === 'PCT' && runtime.futuresSide.value === 'BUY' && callback >= 100) ||
    (isPm.value &&
      callbackMode.value === 'DIST' &&
      parsePmCentsNumber(callbackDistance.value) === null)
  )
    return invalidField(callbackMode.value === 'DIST' ? 'callbackDistance' : 'callbackRate')
  if (!isPm.value && rsiMode.value !== 'NONE') {
    const threshold = Number(rsiThreshold.value)
    if (
      rsiThreshold.value === '' ||
      rsiThreshold.value === null ||
      !Number.isFinite(threshold) ||
      threshold < 0 ||
      threshold > 100
    )
      return tGlobal('strategy.strategy_view_trail.text.enter_rsi_threshold')
  } else if (activationPrice.value !== '' && activationPrice.value !== null) {
    const activation = Number(activationPrice.value)
    if (
      !Number.isFinite(activation) ||
      activation < 0 ||
      (isPm.value && activation > 0 && parsePmCentsNumber(activationPrice.value) === null)
    )
      return tGlobal('strategy.strategy_cond.dialog.enter_valid_trigger_price')
  }
  return ''
})

const handleSubmit = () => {
  if (props.isSubmitting) return
  if (submitBlockedReason.value) {
    window.alert(submitBlockedReason.value)
    return
  }
  if (!isPm.value && !runtime.ensureTradePairReadyForSubmit()) return
  const method = executionMethod.value
  const rsi = isPm.value ? 'NONE' : rsiMode.value
  const activation = rsi !== 'NONE' ? 0 : Number(activationPrice.value || 0)
  const payload = runtime.buildBasePayload('btd', {
    activationPrice:
      isPm.value && activation > 0 ? convertPmCentsTextToPrice(activationPrice.value) : activation,
    callbackMode: callbackMode.value,
    callbackRate: Number(callbackRate.value),
    callbackDistance:
      callbackMode.value === 'DIST'
        ? isPm.value
          ? convertPmCentsTextToPrice(callbackDistance.value)
          : Number(callbackDistance.value)
        : 0,
    executionVenue: 'LOCAL',
    executionMethod: method,
    executionMode: method === 'DYNAMIC' ? 'LIMIT' : method === 'CHASE' ? 'LIMIT_CHASE' : 'MARKET',
    timeoutBehavior: 'CANCEL',
    triggerPriceRef: 'LAST',
    rsiMode: rsi,
    rsiTimeframe: rsiTimeframe.value,
    rsiThreshold: rsi === 'NONE' ? 0 : Number(rsiThreshold.value),
    ...(isPm.value
      ? {
          marketType: 'PM',
          market_type: 'PM',
          orderMode: runtime.orderMode.value,
          order_mode: runtime.orderMode.value,
          executionMode: method === 'DYNAMIC' ? 'LIMIT' : 'MARKET',
          execution_mode: method === 'DYNAMIC' ? 'LIMIT' : 'MARKET',
          executionMethod: method,
          execution_method: method,
          executionVenue: 'LOCAL',
          execution_venue: 'LOCAL',
          pmPriceType: pmTriggerPriceType.value,
          priceType: pmTriggerPriceType.value,
          ...buildPmActivationPriceTypePayload(pmTriggerPriceType.value),
          ...buildPmIdentifierSubmitFields({
            form: pmForm.value,
            selectedOption: resolvePmSelectedOptionFromStrategyRef(btdStrategyRef.value),
            tokenId: pmToken.value,
            selectedAccount: props.selectedAccount,
          }),
        }
      : {}),
    _meta: { optimistic: true },
  })
  if (runtime.marketType.value === 'SPOT') {
    payload.side = runtime.futuresSide.value
    payload.action = ''
  }
  if (
    isPm.value &&
    !confirmPolymarketMarketBuyQuoteBelowMinIfNeeded({
      enabled: props.mode !== 'EMBEDDED' && method !== 'DYNAMIC',
      selectedAccount: props.selectedAccount,
      marketType: payload.marketType,
      side: payload.side,
      orderMode: payload.orderMode,
      singleOrderAmount: payload.amount,
    })
  )
    return
  emit('submitTask', payload)
}

watch(
  () => [runtime.marketType.value, runtime.futuresSide.value],
  ([marketType, side]) => {
    if (marketType !== 'SPOT') return
    runtime.futuresAction.value = 'OPEN'
    runtime.spotSide.value = side
  },
  { immediate: true },
)
watch(
  presetParams,
  (params) => {
    if (!params || !Object.keys(params).length) return
    runtime.applyCommonPreset(params)
    const pm = params.marketType === 'PM'
    if (params.activationPrice !== undefined) {
      activationPrice.value = pm
        ? formatPmOptionalPriceText(params.activationPrice)
        : params.activationPrice
    }
    if (params.callbackRate !== undefined) callbackRate.value = params.callbackRate
    if (params.callbackMode !== undefined) callbackMode.value = params.callbackMode
    if (params.callbackDistance !== undefined) {
      callbackDistance.value = pm
        ? formatPmPriceText(params.callbackDistance)
        : params.callbackDistance
    }
    if (params.executionMethod !== undefined) executionMethod.value = params.executionMethod
    if (params.rsiMode !== undefined) rsiMode.value = params.rsiMode
    if (params.rsiTimeframe !== undefined) rsiTimeframe.value = params.rsiTimeframe
    if (params.rsiThreshold !== undefined) rsiThreshold.value = params.rsiThreshold
    if (params.pmTriggerPriceType !== undefined)
      pmTriggerPriceType.value = params.pmTriggerPriceType
  },
  { immediate: true, deep: true },
)

usePageConfigMemory('strategy:btd', {
  'activationPrice': activationPrice,
  'callbackRate': callbackRate,
  'callbackMode': callbackMode,
  'callbackDistance': callbackDistance,
  executionMethod: { source: executionMethod, allowed: ['CHASE', 'MARKET'] },
  'rsiMode': rsiMode,
  'rsiTimeframe': { source: rsiTimeframe, defaultValue: '15m' },
  'rsiThreshold': rsiThreshold,
  'pmTriggerPriceType': pmTriggerPriceType,
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategyBTD
    ref="btdStrategyRef"
    :mode="mode"
    :presetParams="presetParams"
    :lockedFields="lockedFields"
    :planType="planParams?.type"
    v-model:marketType="runtime.marketType.value"
    v-model:futuresAction="runtime.futuresAction.value"
    v-model:futuresSide="runtime.futuresSide.value"
    v-model:orderMode="runtime.orderMode.value"
    v-model:symbol="runtime.symbol.value"
    v-model:activationPrice="activationPrice"
    v-model:callbackRate="callbackRate"
    v-model:callbackMode="callbackMode"
    v-model:callbackDistance="callbackDistance"
    v-model:executionMethod="executionMethod"
    v-model:pmTriggerPriceType="pmTriggerPriceType"
    v-model:amount="runtime.amount.value"
    v-model:rsiMode="rsiMode"
    v-model:rsiTimeframe="rsiTimeframe"
    v-model:rsiThreshold="rsiThreshold"
    executionVenue="LOCAL"
    triggerPriceRef="LAST"
    :quoteCurrency="runtime.quoteCurrency.value"
    :suggestedSymbol="runtime.suggestedSymbol.value"
    :selectedAccount="selectedAccount"
    :currentPriceRef="runtime.currentPriceRef.value"
    :isFetchingPos="runtime.isFetchingPos.value"
    :maxPosition="maxPosition"
    :amountPlaceholder="mode === 'EMBEDDED' ? slotConfig?._embeddedAmountPlaceholder : null"
    :priceTrend="runtime.priceTrend.value"
    :showMaxBtn="runtime.showMaxBtn.value"
    :submitButtonText="submitButtonText"
    :submitButtonClass="submitButtonClass"
    :isSubmitDisabled="isSubmitting || Boolean(submitBlockedReason)"
    :submitBlockedReason="submitBlockedReason"
    :exchangeId="runtime.selectedExchangeId.value"
    @toggleQuote="runtime.toggleQuote"
    @handleTabComplete="runtime.handleTabComplete"
    @handleAmountTab="runtime.handleAmountTab"
    @fillMax="runtime.fillMax"
    @submitTask="handleSubmit"
    @startPricePoll="runtime.refreshPosition"
  />
</template>
