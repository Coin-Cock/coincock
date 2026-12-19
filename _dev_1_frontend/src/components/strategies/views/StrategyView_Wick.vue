<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { computed, ref, watch } from 'vue'
import StrategyWick from '@/components/strategies/StrategyWick.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { useScaledGenericTriggerAutoAlign } from '@/components/plans/slots/scaledGenericTriggerAutoAlign'
import { useCpmTaskDirectionLock } from '@/components/plans/slots/cpmTaskDirectionLock'
import { resolvePredictionMarketStrategyBlockedReason } from '@/composables/predictionMarkets/predictionMarketStrategyGuards'
import {
  buildPmActivationPriceTypePayload,
  formatPmOptionalPriceText,
  normalizePmActivationPriceType,
  parsePmCentsNumber,
} from '@/components/strategies/predictionMarket/pmShared'

// ===== Module: wickView =====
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

const wickViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'orderMode', 'triggerPrice', 'triggerCondition'],
  strategyKey: 'wick',
  enablePricePolling: false,
  defaultOrderMode: 'BY_BASE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: false,
    marketRules: false,
  },
})
useScaledGenericTriggerAutoAlign(props, wickViewRuntime, { strategyKey: 'wick' })
const cpmDirectionLock = useCpmTaskDirectionLock(props, wickViewRuntime, {
  spotLockFields: ['scenario'],
  predictionMarketLockFields: ['scenario'],
})

const wickViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedTask
    ? props.copiedTask
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)
const WICK_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY = 'wick_pm_trigger_price_type'
const wickViewUseCache = () => typeof window !== 'undefined'
const wickViewReadStoredPmTriggerPriceType = () => {
  const saved = wickViewUseCache() ? localStorage.getItem(WICK_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY) : ''
  return normalizePmActivationPriceType(saved)
}
const pmTriggerPriceType = ref(wickViewReadStoredPmTriggerPriceType())

const wickPmBlockedReason = computed(() =>
  resolvePredictionMarketStrategyBlockedReason({
    selectedAccount: props.selectedAccount,
    strategyKey: 'wick',
    marketType: wickViewRuntime.marketType.value,
    pmAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_pm_account_first'),
    cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
  }),
)

const wickConstraints = computed(() => {
  const constraints = props.slotConfig?._wickConstraints
  return constraints && typeof constraints === 'object' ? constraints : null
})

const wickEffectiveConstraints = computed(() => {
  const base = wickConstraints.value ? { ...wickConstraints.value } : null
  if (!cpmDirectionLock.cpmLockEnabled.value) return base
  const marketType = String(wickViewRuntime.marketType.value || '')
    .trim()
    .toUpperCase()
  if (marketType !== 'SPOT' && marketType !== 'PM') return base
  return {
    ...(base || {}),
    forceScenario: cpmDirectionLock.cpmWickScenario.value,
    lockScenario: true,
  }
})

const lockedFields = computed(() => {
  const embeddedLocks = props.mode === 'EMBEDDED' ? [...(props.slotConfig?._readOnlyFields || [])] : []
  const locks = cpmDirectionLock.withCpmDirectionLockedFields(embeddedLocks)
  const constraints = wickEffectiveConstraints.value
  if (!constraints) return locks

  if (constraints.lockS1) embeddedLocks.push('s1')
  if (constraints.lockS2) embeddedLocks.push('s2')
  if (constraints.lockS1Sub) embeddedLocks.push('s1_rb')
  if (constraints.lockS2Sub) embeddedLocks.push('s2_rb')
  if (constraints.lockScenario) embeddedLocks.push('scenario')
  if (constraints.lockAmount) {
    if (constraints.forceS1Enable) embeddedLocks.push('s1_amount')
    if (constraints.forceS2Enable) embeddedLocks.push('s2_amount')
  }

  return [...new Set([...locks, ...embeddedLocks])]
})

const wickViewGetPresetSource = (params) => {
  if (!params || typeof params !== 'object') return null
  return {
    ...params,
    ...((params.params && typeof params.params === 'object' ? params.params : {}) || {}),
  }
}

const wickViewApplyCommonPreset = (params) => {
  wickViewRuntime.applyCommonPreset(params)
  const source = wickViewGetPresetSource(params)
  if (!source) return
  const presetMarketType = String(
    source.marketType || source.market_type || wickViewRuntime.marketType.value || '',
  )
    .trim()
    .toUpperCase()
  if (presetMarketType !== 'PM') return
  if (source.triggerPrice !== undefined && source.triggerPrice !== null) {
    wickViewRuntime.triggerPrice.value = formatPmOptionalPriceText(source.triggerPrice)
  }
  const presetPmTriggerPriceType =
    source.pmTriggerPriceType ??
    source.pm_trigger_price_type ??
    source.triggerPriceType ??
    source.trigger_price_type
  if (presetPmTriggerPriceType !== undefined && presetPmTriggerPriceType !== null) {
    pmTriggerPriceType.value = normalizePmActivationPriceType(presetPmTriggerPriceType)
  }
}

watch(
  [() => wickViewRuntime.marketType.value, pmTriggerPriceType],
  ([marketType, priceType]) => {
    const normalized = normalizePmActivationPriceType(priceType)
    if (pmTriggerPriceType.value !== normalized) {
      pmTriggerPriceType.value = normalized
      return
    }
    if (String(marketType || '').trim().toUpperCase() !== 'PM' || !wickViewUseCache()) return
    localStorage.setItem(WICK_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY, normalized)
  },
  { immediate: true },
)

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    wickViewApplyCommonPreset(planParams)
    wickViewApplyCommonPreset(slotConfig)
  },
  { immediate: true, deep: true },
)

watch(
  () => props.copiedTask,
  (value) => {
    if (props.mode !== 'STANDALONE' || !value) return
    wickViewApplyCommonPreset(value)
  },
  { immediate: true, deep: true },
)

const wickViewHandleSubmit = (childPayload = {}) => {
  const normalizedMarketType = String(wickViewRuntime.marketType.value || '')
    .trim()
    .toUpperCase()
  const isWickBaseAmountOpenPath =
    normalizedMarketType !== 'PM' &&
    wickViewRuntime.orderMode.value === 'BY_BASE' &&
    (childPayload.s2_enable === true ||
      (normalizedMarketType === 'FUTURES' && childPayload.s1_rb_enable === true))
  if (props.mode === 'STANDALONE' && props.isBaseAmountLocked && isWickBaseAmountOpenPath) {
    alert(
      tGlobal(
        'strategy.strategy_view_chase.dialog.currently_function_opening_position_based_coin_quantity_locked_place_order_based_quoted_quantity_instead',
      ),
    )
    return
  }
  if (wickPmBlockedReason.value) {
    alert(wickPmBlockedReason.value)
    return
  }
  if (!wickViewRuntime.ensureTradePairReadyForSubmit()) return
  const pmTriggerPriceText = String(wickViewRuntime.triggerPrice.value ?? '').trim()
  const pmTriggerPriceNumber =
    normalizedMarketType === 'PM' && pmTriggerPriceText ? parsePmCentsNumber(pmTriggerPriceText) : null
  if (normalizedMarketType === 'PM' && pmTriggerPriceText && pmTriggerPriceNumber === null) {
    alert(tGlobal('strategy.strategy_cond.dialog.enter_valid_trigger_price'))
    return
  }
  const pmTriggerPrice =
    pmTriggerPriceNumber === null ? 0 : Number((pmTriggerPriceNumber / 100).toFixed(8))
  const pmTriggerPricePayload =
    normalizedMarketType === 'PM'
      ? {
          triggerPrice: pmTriggerPrice,
          trigger_price: pmTriggerPrice,
          ...buildPmActivationPriceTypePayload(pmTriggerPriceType.value),
        }
      : {}
  const openingSides = []
  if (childPayload.s2_enable) openingSides.push(childPayload.scenario === 'DIP' ? 'LONG' : 'SHORT')
  if (childPayload.s1_enable && childPayload.s1_rb_enable) {
    openingSides.push(childPayload.scenario === 'DIP' ? 'SHORT' : 'LONG')
  }
  const payload = {
    ...wickViewRuntime.buildBasePayload('wick', {
      orderMode: wickViewRuntime.orderMode.value || 'BY_BASE',
    }),
    ...childPayload,
    ...pmTriggerPricePayload,
    _meta: { optimistic: true, openingSides },
  }
  if (normalizedMarketType === 'SPOT' || normalizedMarketType === 'PM') {
    payload.side = childPayload.scenario === 'PUMP' ? 'SELL' : 'BUY'
    payload.action = ''
  }
  if (normalizedMarketType === 'PM') {
    payload.marketType = 'PM'
    payload.market_type = 'PM'
    payload.symbol = ''
  }

  emit('submitTask', payload)
}

usePageConfigMemory('strategy:wick', {
  'pmTriggerPriceType': pmTriggerPriceType,
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategyWick
    :mode="mode"
    :presetParams="wickViewPresetParams"
    :lockedFields="lockedFields"
    :forcedConfig="wickEffectiveConstraints"
    v-model:marketType="wickViewRuntime.marketType.value"
    v-model:symbol="wickViewRuntime.symbol.value"
    :suggestedSymbol="wickViewRuntime.suggestedSymbol.value"
    @handleTabComplete="wickViewRuntime.handleTabComplete"
    v-model:quoteCurrency="wickViewRuntime.quoteCurrency.value"
    @toggleQuote="wickViewRuntime.toggleQuote"
    v-model:triggerPrice="wickViewRuntime.triggerPrice.value"
    v-model:pmTriggerPriceType="pmTriggerPriceType"
    :triggerCondition="wickViewRuntime.triggerCondition.value"
    @toggleTriggerCondition="wickViewRuntime.toggleTriggerCondition"
    v-model:orderMode="wickViewRuntime.orderMode.value"
    :exchangeId="wickViewRuntime.selectedExchangeId.value"
    :selectedAccount="selectedAccount"
    :isSubmitting="isSubmitting"
    :submitBlockedReason="wickViewRuntime.tradePairSubmitBlockedReason.value"
    @submitTask="wickViewHandleSubmit"
    @startPricePoll="wickViewRuntime.refreshPosition"
  />
</template>
