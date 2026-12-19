<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { ref, computed, watch } from 'vue'
import StrategyChase from '@/components/strategies/StrategyChase.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { useScaledGenericTriggerAutoAlign } from '@/components/plans/slots/scaledGenericTriggerAutoAlign'
import { useCpmTaskDirectionLock } from '@/components/plans/slots/cpmTaskDirectionLock'
import { resolveFirstSubmitBlockReason } from '@/utils/submitValidation'
import {
  confirmPolymarketMarketBuyQuoteBelowMinIfNeeded,
  resolvePredictionMarketStrategyBlockedReason,
} from '@/composables/predictionMarkets/predictionMarketStrategyGuards'
import {
  buildPmIdentifierSubmitFields,
  buildPmActivationPriceTypePayload,
  isPredictionMarketMarketType,
  normalizePmActivationPriceType,
  parsePmCentsNumber,
  resolvePmExecutionTokenIdFromStrategyRef,
  resolvePmFormFromStrategyRef,
  resolvePmProviderAccountMismatchReason,
  resolvePmSelectedOptionFromStrategyRef,
} from '@/components/strategies/predictionMarket/pmShared'

// ===== Module: chaseView =====
// ===== Inputs =====
const props = defineProps({
  mode: { type: String, default: 'STANDALONE' },
  slotConfig: { type: Object, default: () => ({}) },
  planParams: { type: Object, default: null },
  selectedAccount: String,
  availableAccounts: { type: Array, default: () => [] },
  copiedTask: { type: Object, default: null },
  isBaseAmountLocked: Boolean,
  isSubmitting: Boolean,
})

// ===== Outputs =====
const emit = defineEmits(['submitTask'])

const CHASE_EXECUTION_VENUE_STORAGE_KEY = 'chase_mock_execution_venue'
const CHASE_OKX_NATIVE_OBJECT_STORAGE_KEY = 'chase_okx_native_target_object'
const CHASE_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY = 'chase_pm_trigger_price_type'

const chaseReadStoredExecutionVenue = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(CHASE_EXECUTION_VENUE_STORAGE_KEY) : ''
  return String(saved || '').trim().toUpperCase() || 'LOCAL_DISPATCH'
}
const chaseReadStoredOkxNativeObject = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(CHASE_OKX_NATIVE_OBJECT_STORAGE_KEY) : ''
  return String(saved || '').trim().toUpperCase() || 'BBO_PRICE'
}
const chaseReadStoredPmTriggerPriceType = () => {
  const saved =
    typeof localStorage !== 'undefined'
      ? localStorage.getItem(CHASE_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY)
      : ''
  return normalizePmActivationPriceType(saved)
}

const chaseViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'futuresAction', 'positionSide', 'spotSide', 'orderMode', 'orderAmount', 'triggerPrice', 'triggerCondition'],
  strategyKey: 'chase',
  enablePricePolling: true,
  defaultOrderMode: 'BY_QUOTE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: false,
    marketRules: false,
  },
})
useScaledGenericTriggerAutoAlign(props, chaseViewRuntime, { strategyKey: 'chase' })
const cpmDirectionLock = useCpmTaskDirectionLock(props, chaseViewRuntime)

const executionMode = ref('LIMIT_CHASE')
const executionVenue = ref(chaseReadStoredExecutionVenue())
const chaseInterval = ref(1)
const chaseStopType = ref('NONE')
const chaseStopValue = ref('')
const gateNativeStopType = ref('DISTANCE')
const gateNativeStopValue = ref('')
const okxNativeChaseObject = ref(chaseReadStoredOkxNativeObject())
const okxNativeChaseType = ref('DISTANCE')
const okxNativeChaseValue = ref('')
const pmTriggerPriceType = ref(chaseReadStoredPmTriggerPriceType())
const chaseStrategyRef = ref(null)
const chaseViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedTask
    ? props.copiedTask
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)

const chaseViewNormalizeExecutionVenue = (raw) =>
  String(raw || '').trim().toUpperCase() === 'EXCHANGE' ? 'EXCHANGE' : 'LOCAL'
const chaseViewNormalizeOkxNativeObject = (raw) =>
  String(raw || '').trim().toUpperCase() === 'BBO_DISTANCE' ? 'BBO_DISTANCE' : 'BBO_PRICE'
const chaseViewNormalizeOkxNativeType = (raw) =>
  String(raw || '').trim().toUpperCase() === 'RATIO' ? 'RATIO' : 'DISTANCE'
const chaseViewNormalizedExchangeId = computed(() =>
  String(chaseViewRuntime.selectedExchangeId.value || '')
    .trim()
    .toLowerCase(),
)
const chaseViewIsPredictionMarket = computed(() =>
  isPredictionMarketMarketType(chaseViewRuntime.marketType.value),
)

const lockedFields = computed(() => {
  const embeddedLocks = props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : []
  return cpmDirectionLock.withCpmDirectionLockedFields(embeddedLocks)
})

const chaseViewApplyPreset = (params) => {
  chaseViewRuntime.applyCommonPreset(params)
  if (!params || typeof params !== 'object') return

  if (params.chaseInterval !== undefined && params.chaseInterval !== null) {
    chaseInterval.value = params.chaseInterval
  }
  if (params.chaseStopType) chaseStopType.value = params.chaseStopType
  if (params.chaseStopValue !== undefined && params.chaseStopValue !== null) {
    chaseStopValue.value = params.chaseStopValue
  }
  if (params.executionMode) executionMode.value = params.executionMode
  if (params.executionVenue !== undefined && params.executionVenue !== null) {
    executionVenue.value = chaseViewNormalizeExecutionVenue(params.executionVenue)
  }
  if (params.okxNativeChaseObject !== undefined && params.okxNativeChaseObject !== null) {
    okxNativeChaseObject.value = chaseViewNormalizeOkxNativeObject(params.okxNativeChaseObject)
  }
  if (params.okxNativeChaseType !== undefined && params.okxNativeChaseType !== null) {
    okxNativeChaseType.value = chaseViewNormalizeOkxNativeType(params.okxNativeChaseType)
  }
  if (params.okxNativeChaseValue !== undefined && params.okxNativeChaseValue !== null) {
    okxNativeChaseValue.value = params.okxNativeChaseValue
  }
  if (params.gateNativeStopType !== undefined) gateNativeStopType.value = params.gateNativeStopType
  if (params.gateNativeStopValue !== undefined) gateNativeStopValue.value = params.gateNativeStopValue
  if (params.gateNativeChaseObject !== undefined) okxNativeChaseObject.value = params.gateNativeChaseObject
  if (params.gateNativeChaseType !== undefined) okxNativeChaseType.value = params.gateNativeChaseType
  if (params.gateNativeChaseValue !== undefined) okxNativeChaseValue.value = params.gateNativeChaseValue
  if (params.pmTriggerPriceType !== undefined && params.pmTriggerPriceType !== null) {
    pmTriggerPriceType.value = normalizePmActivationPriceType(params.pmTriggerPriceType)
  } else if (params.pm_trigger_price_type !== undefined && params.pm_trigger_price_type !== null) {
    pmTriggerPriceType.value = normalizePmActivationPriceType(params.pm_trigger_price_type)
  } else if (params.triggerPriceType !== undefined && params.triggerPriceType !== null) {
    pmTriggerPriceType.value = normalizePmActivationPriceType(params.triggerPriceType)
  } else if (params.trigger_price_type !== undefined && params.trigger_price_type !== null) {
    pmTriggerPriceType.value = normalizePmActivationPriceType(params.trigger_price_type)
  }
}

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    chaseViewApplyPreset(planParams)
    chaseViewApplyPreset(slotConfig)
  },
  { immediate: true, deep: true },
)

watch(
  () => props.copiedTask,
  (value) => {
    if (props.mode !== 'STANDALONE' || !value) return
    chaseViewApplyPreset(value)
  },
  { immediate: true, deep: true },
)

watch(
  [() => chaseViewRuntime.marketType.value, pmTriggerPriceType],
  ([marketType, priceType]) => {
    const normalizedPriceType = normalizePmActivationPriceType(priceType)
    if (pmTriggerPriceType.value !== normalizedPriceType) {
      pmTriggerPriceType.value = normalizedPriceType
      return
    }
    if (String(marketType || '').trim().toUpperCase() !== 'PM') return
    if (typeof localStorage === 'undefined') return
    localStorage.setItem(CHASE_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY, normalizedPriceType)
  },
)

watch(
  () => [chaseViewRuntime.marketType.value, chaseViewRuntime.futuresSide.value],
  ([marketType, futuresSide]) => {
    if (marketType !== 'SPOT') return

    if (executionVenue.value !== 'LOCAL') {
      executionVenue.value = 'LOCAL'
    }

    if (chaseViewRuntime.futuresAction.value !== 'OPEN') {
      chaseViewRuntime.futuresAction.value = 'OPEN'
    }

    const normalizedSide = futuresSide === 'SELL' ? 'SELL' : 'BUY'
    if (chaseViewRuntime.spotSide.value !== normalizedSide) {
      chaseViewRuntime.spotSide.value = normalizedSide
    }
  },
  { immediate: true },
)

const chaseViewPmForm = computed(() => resolvePmFormFromStrategyRef(chaseStrategyRef.value))
const chaseViewPmExecutionTokenId = computed(() =>
  resolvePmExecutionTokenIdFromStrategyRef(chaseStrategyRef.value),
)
const chaseViewPmProviderAccountMismatchReason = computed(() =>
  chaseViewIsPredictionMarket.value
    ? resolvePmProviderAccountMismatchReason({
        form: chaseViewPmForm.value,
        selectedOption: resolvePmSelectedOptionFromStrategyRef(chaseStrategyRef.value),
        selectedAccount: props.selectedAccount,
      })
    : '',
)

const chaseViewSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'chase',
        marketType: chaseViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
      reason: resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'chase',
        marketType: chaseViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
    },
    {
      when: !chaseViewIsPredictionMarket.value,
      valid: !chaseViewRuntime.tradePairSubmitBlockedReason.value,
      reason: chaseViewRuntime.tradePairSubmitBlockedReason.value,
    },
    {
      when: chaseViewIsPredictionMarket.value,
      valid: Boolean(String(chaseViewPmForm.value.eventIdentifier || '').trim()),
      reason: tGlobal('ui.app.text.prediction_markets_fill_identifier_first'),
    },
    {
      when: chaseViewIsPredictionMarket.value,
      valid: Boolean(chaseViewPmExecutionTokenId.value),
      reason: tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'),
    },
    {
      when: chaseViewIsPredictionMarket.value,
      valid: !chaseViewPmProviderAccountMismatchReason.value,
      reason: chaseViewPmProviderAccountMismatchReason.value,
    },
    {
      valid:
        chaseViewRuntime.amount.value &&
        parseFloat(chaseViewRuntime.amount.value) > 0,
      reason: tGlobal('strategy.strategy_view_chase.dialog.enter_valid_order_quantity'),
    },
  ]),
)

const chaseViewHandleSubmit = (extraPayload = {}) => {
  const isPredictionMarket = chaseViewIsPredictionMarket.value
  if (!isPredictionMarket && !chaseViewRuntime.ensureTradePairReadyForSubmit()) return

  if (!chaseViewRuntime.amount.value || parseFloat(chaseViewRuntime.amount.value) <= 0) {
    alert(tGlobal('strategy.strategy_view_chase.dialog.enter_valid_order_quantity'))
    return
  }

  const rawStopType = String(chaseStopType.value || 'NONE').trim().toUpperCase()
  const rawStopValueText = String(chaseStopValue.value ?? '').trim()
  const parsedStopValue = Number(rawStopValueText)
  const hasValidStopValue = isPredictionMarket
    ? rawStopValueText !== ''
    : rawStopValueText !== '' && Number.isFinite(parsedStopValue) && parsedStopValue > 0
  const normalizedStopType = rawStopType !== 'NONE' && hasValidStopValue ? rawStopType : 'NONE'
  const normalizedStopValue =
    normalizedStopType === 'NONE'
      ? ''
      : isPredictionMarket && normalizedStopType === 'DISTANCE'
        ? String(Number((parsedStopValue / 100).toFixed(8)))
        : rawStopValueText
  const normalizedExecutionMode =
    String(executionMode.value || '').trim().toUpperCase() === 'MARKET'
      ? 'MARKET'
      : 'LIMIT_CHASE'
  const normalizedExecutionVenue =
    chaseViewRuntime.marketType.value === 'SPOT' || isPredictionMarket
      ? 'LOCAL'
      : chaseViewNormalizeExecutionVenue(executionVenue.value)
  const normalizedChaseIntervalValue =
    isPredictionMarket && normalizedExecutionMode !== 'MARKET'
      ? Math.max(Number(chaseInterval.value) || 1, 0.000001)
      : chaseInterval.value
  const payloadOverrides = {
    instant: extraPayload.instant === true,
    executionMode: isPredictionMarket && normalizedExecutionMode !== 'MARKET' ? 'LIMIT_CHASE' : normalizedExecutionMode,
    chaseStopType: normalizedStopType,
    chaseStopValue: normalizedStopValue,
    _meta: { optimistic: true },
  }
  if (normalizedExecutionMode !== 'MARKET') {
    payloadOverrides.executionVenue = normalizedExecutionVenue
    payloadOverrides.chaseInterval = normalizedChaseIntervalValue
  }

  const payload = chaseViewRuntime.buildBasePayload('chase', payloadOverrides)
  const isGateNative = !isPredictionMarket && chaseViewRuntime.marketType.value === 'FUTURES' &&
    ['gateio', 'gate'].includes(chaseViewNormalizedExchangeId.value) &&
    normalizedExecutionMode === 'LIMIT_CHASE' && normalizedExecutionVenue === 'EXCHANGE'
  if (isGateNative) {
    payload.chaseStopType = 'NONE'
    payload.chaseStopValue = ''
    payload.gateNativeStopType = gateNativeStopType.value
    payload.gateNativeStopValue = gateNativeStopType.value === 'NONE' ? '' : gateNativeStopValue.value
    payload.gateNativeChaseObject = chaseViewNormalizeOkxNativeObject(okxNativeChaseObject.value)
    payload.gateNativeChaseType = chaseViewNormalizeOkxNativeType(okxNativeChaseType.value)
    payload.gateNativeChaseValue = payload.gateNativeChaseObject === 'BBO_DISTANCE'
      ? okxNativeChaseValue.value : ''
  }
  if (isPredictionMarket) {
    const pmForm = chaseViewPmForm.value
    const pmTokenId = chaseViewPmExecutionTokenId.value
    if (!pmTokenId) {
      alert(tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'))
      return
    }
    if (chaseViewPmProviderAccountMismatchReason.value) {
      alert(chaseViewPmProviderAccountMismatchReason.value)
      return
    }
    const pmTriggerPriceText = String(pmForm.triggerPrice ?? '').trim()
    const pmTriggerPriceNumber = pmTriggerPriceText ? parsePmCentsNumber(pmTriggerPriceText) : null
    if (pmTriggerPriceText && pmTriggerPriceNumber === null) {
      alert(tGlobal('strategy.strategy_cond.dialog.enter_valid_trigger_price'))
      return
    }
    const pmTriggerPrice =
      pmTriggerPriceNumber === null ? 0 : Number((pmTriggerPriceNumber / 100).toFixed(8))
    const normalizedPmTriggerPriceType = normalizePmActivationPriceType(pmTriggerPriceType.value)
    payload.marketType = 'PM'
    payload.market_type = 'PM'
    payload.symbol = ''
    payload.side = chaseViewRuntime.futuresSide.value === 'SELL' ? 'SELL' : 'BUY'
    payload.action = ''
    payload.executionMode = normalizedExecutionMode
    payload.execution_mode = normalizedExecutionMode
    payload.executionVenue = 'LOCAL'
    payload.execution_venue = 'LOCAL'
    payload.orderMode = chaseViewRuntime.orderMode.value
    payload.order_mode = chaseViewRuntime.orderMode.value
    payload.triggerPrice = pmTriggerPrice
    payload.trigger_price = pmTriggerPrice
    Object.assign(payload, buildPmActivationPriceTypePayload(normalizedPmTriggerPriceType))
    Object.assign(
      payload,
      buildPmIdentifierSubmitFields({
        form: pmForm,
        selectedOption: resolvePmSelectedOptionFromStrategyRef(chaseStrategyRef.value),
        tokenId: pmTokenId,
        selectedAccount: props.selectedAccount,
      }),
    )
    payload.chaseBboObject = chaseViewNormalizeOkxNativeObject(okxNativeChaseObject.value)
    payload.chase_bbo_object = payload.chaseBboObject
    payload.chaseBboType = chaseViewNormalizeOkxNativeType(okxNativeChaseType.value)
    payload.chase_bbo_type = payload.chaseBboType
    const rawBboValueText = String(okxNativeChaseValue.value ?? '').trim()
    payload.chaseBboValue =
      payload.chaseBboObject === 'BBO_DISTANCE'
        ? payload.chaseBboType === 'DISTANCE'
          ? String(Number(((Number(rawBboValueText) || 0) / 100).toFixed(8)))
          : rawBboValueText
        : ''
    payload.chase_bbo_value = payload.chaseBboValue
    if (
      !confirmPolymarketMarketBuyQuoteBelowMinIfNeeded({
        enabled: props.mode !== 'EMBEDDED' && normalizedExecutionMode === 'MARKET',
        selectedAccount: props.selectedAccount,
        marketType: payload.marketType,
        side: payload.side,
        orderMode: payload.orderMode,
        singleOrderAmount: payload.amount,
      })
    ) {
      return
    }
  }
  if (chaseViewRuntime.marketType.value === 'SPOT') {
    payload.side = chaseViewRuntime.futuresSide.value === 'SELL' ? 'SELL' : 'BUY'
    payload.action = ''
  }
  if (
    !isPredictionMarket &&
    normalizedExecutionMode !== 'MARKET' &&
    chaseViewNormalizedExchangeId.value === 'okx' &&
    normalizedExecutionVenue === 'EXCHANGE'
  ) {
    const normalizedObject = chaseViewNormalizeOkxNativeObject(okxNativeChaseObject.value)
    payload.okxNativeChaseObject = normalizedObject
    if (normalizedObject === 'BBO_DISTANCE') {
      const normalizedType = chaseViewNormalizeOkxNativeType(okxNativeChaseType.value)
      payload.okxNativeChaseType = normalizedType
      const rawNativeVal = Number(okxNativeChaseValue.value)
      if (Number.isFinite(rawNativeVal) && rawNativeVal > 0) {
        payload.okxNativeChaseValue =
          normalizedType === 'RATIO' ? rawNativeVal * 0.01 : rawNativeVal
      }
    }
  }
  emit('submitTask', payload)
}

usePageConfigMemory('strategy:chase', {
  marketOrderEnabled: {
    source: computed({
      get: () => executionMode.value === 'MARKET',
      set: (value) => { executionMode.value = value ? 'MARKET' : 'LIMIT_CHASE' },
    }),
    allowed: [true, false],
  },
  'chase.executionVenue': executionVenue,
  'chaseInterval': chaseInterval,
  'chase.chaseStopType': chaseStopType,
  'chase.chaseStopValue': chaseStopValue,
  'chase.gateNativeStopType': gateNativeStopType,
  'chase.gateNativeStopValue': gateNativeStopValue,
  'chase.okxNativeChaseObject': okxNativeChaseObject,
  'chase.okxNativeChaseType': okxNativeChaseType,
  'chase.okxNativeChaseValue': okxNativeChaseValue,
  'pmTriggerPriceType': pmTriggerPriceType,
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategyChase
    ref="chaseStrategyRef"
    :mode="mode"
    :presetParams="chaseViewPresetParams"
    :lockedFields="lockedFields"
    v-model:marketType="chaseViewRuntime.marketType.value"
    v-model:spotSide="chaseViewRuntime.spotSide.value"
    v-model:futuresAction="chaseViewRuntime.futuresAction.value"
    v-model:futuresSide="chaseViewRuntime.futuresSide.value"
    v-model:symbol="chaseViewRuntime.symbol.value"
    v-model:quoteCurrency="chaseViewRuntime.quoteCurrency.value"
    v-model:orderMode="chaseViewRuntime.orderMode.value"
    v-model:chaseStopType="chaseStopType"
    v-model:chaseStopValue="chaseStopValue"
    v-model:gateNativeStopType="gateNativeStopType"
    v-model:gateNativeStopValue="gateNativeStopValue"
    v-model:amount="chaseViewRuntime.amount.value"
    v-model:chaseInterval="chaseInterval"
    v-model:triggerPrice="chaseViewRuntime.triggerPrice.value"
    v-model:pmTriggerPriceType="pmTriggerPriceType"
    v-model:executionMode="executionMode"
    v-model:executionVenue="executionVenue"
    v-model:okxNativeChaseObject="okxNativeChaseObject"
    v-model:okxNativeChaseType="okxNativeChaseType"
    v-model:okxNativeChaseValue="okxNativeChaseValue"
    :triggerCondition="chaseViewRuntime.triggerCondition.value"
    :exchangeId="chaseViewRuntime.selectedExchangeId.value"
    :selectedAccount="selectedAccount"
    @toggleTriggerCondition="chaseViewRuntime.toggleTriggerCondition"
    :suggestedSymbol="chaseViewRuntime.suggestedSymbol.value"
    :showMaxBtn="chaseViewRuntime.showMaxBtn.value"
    :maxPosition="chaseViewRuntime.smartMaxPositionDisplay.value"
    :amountPlaceholder="mode === 'EMBEDDED' ? (slotConfig?._embeddedAmountPlaceholder ?? null) : null"
    :isFetchingPos="chaseViewRuntime.isFetchingPos.value"
    :isSubmitting="isSubmitting"
    :submit-blocked-reason="chaseViewSubmitBlockedReason"
    @handleTabComplete="chaseViewRuntime.handleTabComplete"
    @toggleQuote="chaseViewRuntime.toggleQuote"
    @handleAmountTab="chaseViewRuntime.handleAmountTab"
    @fillMax="chaseViewRuntime.fillMax"
    @submitTask="chaseViewHandleSubmit"
    @refreshPosition="chaseViewRuntime.refreshPosition"
  />
</template>
