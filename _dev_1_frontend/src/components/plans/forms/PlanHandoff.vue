<!-- src/components/plans/PlanHandoff.vue -->
<script setup>
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { provideOkxMarginMode } from '@/composables/market/useOkxMarginMode'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { createTradePairConfigBindings } from '@/composables/user/tradePairConfigBindings'
import { tGlobal } from '@/i18n'
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import NativeLikePicker from '@/components/shared/NativeLikePicker.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import api from '@/services/api/client'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import { useBaseData } from '@/composables/app/useBaseData'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import {
  alignInputToCoinQty,
  hasActiveMarketRules,
  resolveMarketRuleMinNotional,
  resolveMarketRuleExchangeId,
  roundCoinQtyDown,
  roundCoinQtyUp,
  usesStepOnlyMinQtyRule,
} from '@/composables/market/marketRuleConstraints'
import { dispatchPlanCardHighlight } from '@/utils/planCardHighlight'
import {
  formatPlanPrereqLabel,
  isPlanRelaySpecificPrereqConditionAllowed,
  isPlanSelectableAsPrereq,
  resolvePrereqHighlightRelayRoles,
} from '@/components/plans/base/planPrereqUtils'
import {
  alertSubmitBlockReason,
  isTradePairCompleteForConvenientQuoteMode,
  isSubmitPositiveNumber,
  resolveFirstSubmitBlockReason,
} from '@/utils/submitValidation'
import { resolvePredictionMarketPlanBlockedReason } from '@/composables/predictionMarkets/predictionMarketPlanGuards'
import { isPredictionMarketCapableAccountId } from '@/composables/predictionMarkets/predictionMarketAccount'
import {
  applyPmIdentifierPreset,
  buildPmActivationPriceTypePayload,
  buildPmIdentifierSubmitFields,
  convertPmCentsTextToPrice,
  formatPmOptionalPriceText,
  formatPmPriceText,
  getPmActivationPriceTypeLabel,
  getPmCentSymbol,
  normalizePmActivationPriceType,
  normalizePmCentsBlurText,
  normalizePmCentsInputText,
  normalizePmIdentifierSubmitPayload,
  normalizePredictionMarketProviderId,
  resolvePmProviderAccountMismatchReason,
  resolvePmSubmittedTokenId,
  usePredictionMarketIdentifierState,
  usePredictionMarketReferencePrice,
} from '@/components/strategies/predictionMarket/pmShared'

const props = defineProps({
  symbol: String,
  marketType: { type: String, default: 'FUTURES' },
  suggestedSymbol: String,
  quoteCurrency: String,
  selectedAccount: String,
  isSubmitting: Boolean,
  hyperliquidSubmitBlocked: { type: Boolean, default: false },
  hyperliquidDexType: { type: String, default: '' },
  stepSize: { type: [Number, String], default: 0 },
  minNotional: { type: [Number, String], default: 0 },
  minSize: { type: [Number, String], default: 0 },
  contractSize: { type: [Number, String], default: 1 },
  tickSize: { type: [Number, String], default: 0 },
  copiedPlan: { type: Object, default: null },
  copiedPlanVersion: { type: Number, default: 0 },
})

const emit = defineEmits([
  'update:symbol',
  'update:quoteCurrency',
  'update:marketType',
  'handleTabComplete',
  'refreshSymbolData',
  'toggleQuote',
  'execute-plan',
])

const { localPlans } = usePlanStore()
const { fetchGlobalTasks } = useGlobalTasks()
const { convenientQuoteUnitEnabled } = useBaseData()
const { predictionMarketEnabled } = usePredictionMarketPreferences()

const HANDOFF_BRACKET_MARKET_TYPE_OPTIONS = ['FUTURES', 'SPOT', 'PM']
const PLAN_HANDOFF_PM_DEFAULT_PRICE_TICK_SIZE = 0.01
const PLAN_HANDOFF_POLY_PM_STEP_SIZE = 0.01
const PLAN_HANDOFF_POLY_PM_MIN_SIZE = 5
const PLAN_HANDOFF_HL_PM_STEP_SIZE = 1
const PLAN_HANDOFF_HL_PM_MIN_NOTIONAL = 10

const planHandoffNormalizeBracketMarketType = (value) => {
  const normalized = String(value || 'FUTURES')
    .trim()
    .toUpperCase()
  if (normalized === 'PM' && !predictionMarketEnabled.value) return 'FUTURES'
  return HANDOFF_BRACKET_MARKET_TYPE_OPTIONS.includes(normalized) ? normalized : 'FUTURES'
}

const bracketMarketType = computed({
  get: () => planHandoffNormalizeBracketMarketType(props.marketType),
  set: (value) => {
    const normalized = planHandoffNormalizeBracketMarketType(value)
    emit('update:marketType', normalized)
  },
})
const planHandoffIsBracketSpot = computed(
  () => handoffType.value === 'BRACKET' && bracketMarketType.value === 'SPOT',
)
const planHandoffIsBracketPm = computed(
  () => handoffType.value === 'BRACKET' && bracketMarketType.value === 'PM',
)
const planHandoffIsBracketLongOnly = computed(
  () => planHandoffIsBracketSpot.value || planHandoffIsBracketPm.value,
)

watch(
  bracketMarketType,
  (value) => {
    if (String(props.marketType || '').trim().toUpperCase() !== value) {
      emit('update:marketType', value)
    }
  },
  { immediate: true },
)

const planHandoffFormatRuleValue = (value, digits = 8) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0) return '--'
  return Number(numeric.toFixed(digits)).toString()
}

const planHandoffMarketRuleHint = computed(() => {
  if (planHandoffIsBracketPm.value) return ''
  const stepText = planHandoffFormatRuleValue(props.stepSize)
  const minNotionalText = planHandoffFormatRuleValue(props.minNotional, 2)
  const minSizeText = planHandoffFormatRuleValue(props.minSize)
  if (planHandoffIsBracketSpot.value) {
    if (stepText === '--' && minNotionalText === '--' && minSizeText === '--') return ''
    const baseSymbol = String(props.symbol || '').trim().toUpperCase() || '--'
    const exchangeId = resolveMarketRuleExchangeId(props.selectedAccount)
    if (exchangeId === 'okx') {
      return tGlobal('plan.plan_handoff.text.market_rule_hint_spot_okx', {
        p0: stepText,
        p1: baseSymbol,
        p2: minSizeText,
      })
    }
    return tGlobal('plan.plan_handoff.text.market_rule_hint_spot', {
      p0: stepText,
      p1: baseSymbol,
      p2: minNotionalText,
    })
  }
  if (stepText === '--' && minNotionalText === '--') return ''
  const baseSymbol = String(props.symbol || '').trim().toUpperCase() || '--'
  return tGlobal('plan.plan_handoff.text.market_rule_hint_futures', {
    p0: stepText,
    p1: baseSymbol,
    p2: minNotionalText,
  })
})

const PLAN_HANDOFF_ACTION_KEY = 'plan_handoff_action'
const PLAN_HANDOFF_DIRECTION_KEY = 'plan_handoff_direction'
const PLAN_HANDOFF_BRACKET_MARKET_TYPE_KEY = 'plan_handoff_bracket_market_type'
const PLAN_HANDOFF_PM_TRIGGER_PRICE_TYPE_KEY = 'plan_handoff_pm_trigger_price_type'
const PLAN_HANDOFF_TYPE_KEY = 'ho_default_type'
const HANDOFF_ACTION_OPTIONS = ['OPEN', 'CLOSE']
const HANDOFF_DIRECTION_OPTIONS = ['LONG', 'SHORT']
const HANDOFF_TYPE_OPTIONS = ['BRACKET', 'CUSTOM']

const planHandoffGetStoredAction = () => {
  const saved = localStorage.getItem(PLAN_HANDOFF_ACTION_KEY)
  return HANDOFF_ACTION_OPTIONS.includes(saved) ? saved : 'OPEN'
}

const planHandoffGetStoredDirection = () => {
  const saved = localStorage.getItem(PLAN_HANDOFF_DIRECTION_KEY)
  return HANDOFF_DIRECTION_OPTIONS.includes(saved) ? saved : 'LONG'
}

const planHandoffGetStoredBracketMarketType = () => {
  const saved = String(localStorage.getItem(PLAN_HANDOFF_BRACKET_MARKET_TYPE_KEY) || '')
    .trim()
    .toUpperCase()
  return HANDOFF_BRACKET_MARKET_TYPE_OPTIONS.includes(saved) ? saved : ''
}

const planHandoffGetStoredType = () => {
  const saved = String(localStorage.getItem(PLAN_HANDOFF_TYPE_KEY) || '').trim().toUpperCase()
  return HANDOFF_TYPE_OPTIONS.includes(saved) ? saved : 'BRACKET'
}

// --- 状态 ---
const action = ref(planHandoffGetStoredAction())
const direction = ref(planHandoffGetStoredDirection())
const triggerPrice = ref('')
const planHandoffPmTriggerPriceText = ref('')
const triggerCondition = ref('>=')
const handoffType = ref(planHandoffGetStoredType())
const handoffPmForm = ref({
  eventIdentifier: '',
  identifierMode: 'URL',
  outcomeSide: '',
})
const planHandoffReadStoredPmTriggerPriceType = () => {
  const saved =
    typeof window !== 'undefined'
      ? localStorage.getItem(PLAN_HANDOFF_PM_TRIGGER_PRICE_TYPE_KEY)
      : ''
  return normalizePmActivationPriceType(saved)
}
const handoffPmTriggerPriceType = ref(planHandoffReadStoredPmTriggerPriceType())
const {
  parsedTitle: handoffPmParsedTitle,
  selectedOption: handoffPmSelectedOption,
  pickerResetKey: handoffPmIdentifierPickerResetKey,
  executionTokenId: handoffPmExecutionTokenId,
  handleIdentifierParsed: baseHandleHandoffPmIdentifierParsed,
  handleIdentifierSelected: baseHandleHandoffPmIdentifierSelected,
  handleIdentifierCleared: baseHandleHandoffPmIdentifierCleared,
} = usePredictionMarketIdentifierState()
const handoffSelectedAccountName = computed(() => String(props.selectedAccount || '').split('/')[1] || '')
const handoffPmProviderId = computed(() =>
  normalizePredictionMarketProviderId(
    handoffPmSelectedOption.value?.provider_id ||
      handoffPmSelectedOption.value?.providerId ||
      handoffPmSelectedOption.value?.exchange ||
      handoffPmForm.value.providerId ||
      handoffPmForm.value.provider_id ||
      props.selectedAccount?.split?.('/')[0],
  ),
)
const planHandoffIsHyperliquidPm = computed(() => handoffPmProviderId.value === 'hyperliquid')
const handoffPmIdentifierHeadingText = computed(
  () => handoffPmParsedTitle.value || tGlobal('ui.app.text.prediction_markets_identifier_label'),
)
const handoffPmIdentifierPlaceholder = computed(() =>
  tGlobal('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id'),
)
const {
  referencePriceText: handoffPmReferencePriceText,
  priceLoading: handoffPmPriceLoading,
  stopPricePolling: stopHandoffPmPricePolling,
  refreshPrice: refreshHandoffPmPrice,
} = usePredictionMarketReferencePrice({
  selectedAccountRef: computed(() => props.selectedAccount),
  accountNameRef: handoffSelectedAccountName,
  tokenIdRef: handoffPmExecutionTokenId,
  priceType: 'MID',
  scene: 'PLAN_HANDOFF_PM_MID_PRICE',
  contextLabel: tGlobal('ui.app.text.prediction_markets_handoff_context_label'),
})
const planHandoffPmBlockedReason = computed(() => {
  if (planHandoffIsBracketPm.value) {
    if (!isPredictionMarketCapableAccountId(props.selectedAccount)) {
      return tGlobal('ui.app.text.prediction_markets_switch_to_pm_account_first')
    }
    return resolvePmProviderAccountMismatchReason({
      form: handoffPmForm.value,
      selectedOption: handoffPmSelectedOption.value,
      selectedAccount: props.selectedAccount,
    })
  }
  return resolvePredictionMarketPlanBlockedReason({
    selectedAccount: props.selectedAccount,
    planKey: 'HANDOFF',
    handoffType: handoffType.value,
    cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first_plan'),
  })
})
const orderMode = ref('BY_QUOTE')
const tpRatio = ref(5.0)
const slRatio = ref(2.5)
const relayMode = ref('CANCEL_OTHER')
const totalAmount = ref('')
const currentPrice = ref(0)
const handoffPmPriceTickSize = ref(0)
let handoffPmTickRequestSeq = 0
let pricePollingTimer = null
let availableObjectsPollingTimer = null
const hoveredPrereqPlanId = ref('')

const planHandoffBuildTradePairControlPayload = (scene = POSITION_SCENE_KEYS.MANUAL_REFRESH) => ({
  autoComplete: false,
  fetchMarketRules: handoffType.value === 'BRACKET' && !planHandoffIsBracketPm.value,
  marketType: bracketMarketType.value,
  scene,
})

const planHandoffClearPmPrice = () => {
  stopHandoffPmPricePolling()
  currentPrice.value = 0
  handoffPmPriceTickSize.value = 0
  handoffPmTickRequestSeq += 1
}

const planHandoffResolvePmOptionTokenId = (option) =>
  resolvePmSubmittedTokenId({
    providerId: handoffPmProviderId.value,
    selectedOption: option,
  })

const planHandoffResolvePmOptionOutcomeSide = (option) => {
  const rawOutcome = String(
    option?.outcome_side ||
      option?.outcomeSide ||
      option?.outcome_label_raw ||
      option?.outcomeLabelRaw ||
      '',
  )
    .trim()
    .toUpperCase()
  if (rawOutcome === 'NO' || rawOutcome === 'YES') return rawOutcome
  return Number(option?.outcome_index ?? 0) === 1 ? 'NO' : 'YES'
}

const planHandoffFetchPmPriceTickSize = async ({ tokenId, account = '', outcomeSide = '' } = {}) => {
  const tokenIdText = String(tokenId || '').trim()
  if (!tokenIdText) return 0
  const res = await api.get('/plans/handoff/pm-price-tick-size', {
    params: {
      event_identifier: tokenIdText,
      account: String(account || '').trim() || undefined,
      provider_id: handoffPmProviderId.value || undefined,
      outcome_side: String(outcomeSide || '').trim().toUpperCase() || undefined,
    },
    timeout: 5000,
  })
  const tickSize = Number(res?.data?.tick_size ?? res?.data?.tickSize ?? 0)
  return Number.isFinite(tickSize) && tickSize > 0 ? tickSize : 0
}

const planHandoffRefreshPmPriceTickSize = async ({
  tokenId: tokenIdOverride = '',
  outcomeSide: outcomeSideOverride = '',
} = {}) => {
  const requestSeq = ++handoffPmTickRequestSeq
  if (!planHandoffIsBracketPm.value || !isPredictionMarketCapableAccountId(props.selectedAccount)) {
    handoffPmPriceTickSize.value = 0
    return
  }
  const tokenId = String(tokenIdOverride || handoffPmExecutionTokenId.value || '').trim()
  if (!tokenId) {
    handoffPmPriceTickSize.value = 0
    return
  }
  try {
    const tickSize = await planHandoffFetchPmPriceTickSize({
      tokenId,
      account: handoffSelectedAccountName.value,
      outcomeSide: outcomeSideOverride || handoffPmForm.value.outcomeSide,
    })
    if (requestSeq !== handoffPmTickRequestSeq) return
    handoffPmPriceTickSize.value = tickSize
  } catch (error) {
    if (requestSeq !== handoffPmTickRequestSeq) return
    handoffPmPriceTickSize.value = 0
    console.error('[Handoff PM]', tGlobal('ui.frontend_log.price_tick_refresh_failed'), error)
  }
}

const planHandoffRefreshPmPrice = (tickContext = {}) => {
  if (!isPredictionMarketCapableAccountId(props.selectedAccount)) return
  void refreshHandoffPmPrice()
  void planHandoffRefreshPmPriceTickSize(tickContext)
}

const planHandoffRefreshPmPriceAfterSelection = async (option) => {
  const tokenId = planHandoffResolvePmOptionTokenId(option)
  const outcomeSide = planHandoffResolvePmOptionOutcomeSide(option)
  await nextTick()
  const settledTokenId = String(handoffPmExecutionTokenId.value || '').trim()
  if (!settledTokenId || (tokenId && tokenId !== settledTokenId)) return
  planHandoffRefreshPmPrice({ tokenId: tokenId || settledTokenId, outcomeSide })
}

const planHandoffHandlePmIdentifierParsed = (payload) => {
  baseHandleHandoffPmIdentifierParsed(payload, handoffPmForm)
  planHandoffClearPmPrice()
}

const planHandoffHandlePmIdentifierSelected = (option) => {
  baseHandleHandoffPmIdentifierSelected(option, handoffPmForm)
  void planHandoffRefreshPmPriceAfterSelection(option)
}

const planHandoffHandlePmIdentifierCleared = () => {
  baseHandleHandoffPmIdentifierCleared(handoffPmForm)
  planHandoffClearPmPrice()
}

const planHandoffFormatPmTriggerPriceInputText = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0 || numeric >= 1) return ''
  return formatPmOptionalPriceText(value)
}

const planHandoffSyncPmTriggerPriceInputText = () => {
  if (!planHandoffIsBracketPm.value) return
  const nextText = planHandoffFormatPmTriggerPriceInputText(triggerPrice.value)
  planHandoffPmTriggerPriceText.value = nextText
  if (!nextText) triggerPrice.value = ''
}

const planHandoffSetPmTriggerPriceText = (nextText) => {
  planHandoffPmTriggerPriceText.value = nextText
  triggerPrice.value = convertPmCentsTextToPrice(nextText)
}

const planHandoffHandleTriggerPriceInput = (event) => {
  const rawValue = event?.target?.value ?? ''
  if (!planHandoffIsBracketPm.value) {
    triggerPrice.value = rawValue
    return
  }
  const nextText = normalizePmCentsInputText(rawValue)
  if (event?.target && event.target.value !== nextText) event.target.value = nextText
  planHandoffSetPmTriggerPriceText(nextText)
}

const planHandoffNormalizeTriggerPriceBlur = (event) => {
  if (!planHandoffIsBracketPm.value) return
  const nextText = normalizePmCentsBlurText(
    event?.target?.value ?? planHandoffPmTriggerPriceText.value,
  )
  if (event?.target && event.target.value !== nextText) event.target.value = nextText
  planHandoffSetPmTriggerPriceText(nextText)
}

const planHandoffPmTriggerPriceTypeLabel = computed(() =>
  getPmActivationPriceTypeLabel(handoffPmTriggerPriceType.value),
)

const planHandoffTogglePmTriggerPriceType = () => {
  if (!planHandoffIsBracketPm.value) return
  const normalized = normalizePmActivationPriceType(handoffPmTriggerPriceType.value)
  handoffPmTriggerPriceType.value = normalized === 'MID' ? 'LAST' : 'MID'
}

// ===  状态 ===
const prereqId = ref('NONE')
const prereqCondition = ref('PLAN_COMPLETED')

const planHandoffApplyCopiedPlan = (payload) => {
  if (!payload || payload.type !== 'plan_both_handoff' || !payload.params) return
  const params = payload.params
  action.value = String(params.action || action.value).trim().toUpperCase() || action.value
  direction.value = String(params.direction || direction.value).trim().toUpperCase() || direction.value
  triggerPrice.value = params.triggerPrice ?? triggerPrice.value
  triggerCondition.value = String(params.triggerCondition || triggerCondition.value).trim() || triggerCondition.value
  const presetPmTriggerPriceType =
    params.pmTriggerPriceType ??
    params.pm_trigger_price_type ??
    params.triggerPriceType ??
    params.trigger_price_type
  if (presetPmTriggerPriceType !== undefined && presetPmTriggerPriceType !== null) {
    handoffPmTriggerPriceType.value = normalizePmActivationPriceType(presetPmTriggerPriceType)
  }
  handoffType.value = String(params.handoffType || handoffType.value).trim().toUpperCase() || handoffType.value
  orderMode.value = String(params.orderMode || orderMode.value).trim() || orderMode.value
  tpRatio.value = Number(params.tpRatio ?? tpRatio.value)
  slRatio.value = Number(params.slRatio ?? slRatio.value)
  relayMode.value = String(params.relayMode || relayMode.value).trim().toUpperCase() || relayMode.value
  totalAmount.value = params.totalAmount ?? totalAmount.value
  prereqId.value = String(params.prereq_id || prereqId.value).trim() || prereqId.value
  prereqCondition.value = String(params.prereq_condition || prereqCondition.value).trim() || prereqCondition.value
  if (params.marketType || params.market_type) {
    bracketMarketType.value = String(params.marketType || params.market_type).trim().toUpperCase()
  }
  if (handoffType.value === 'BRACKET' && bracketMarketType.value === 'PM') {
    planHandoffSyncPmTriggerPriceInputText()
  } else {
    planHandoffPmTriggerPriceText.value = ''
  }
  applyPmIdentifierPreset({
    presetParams: params,
    formRef: handoffPmForm,
    selectedOptionRef: handoffPmSelectedOption,
    parsedTitleRef: handoffPmParsedTitle,
  })
}

watch(
  () => [props.copiedPlanVersion, props.copiedPlan],
  ([, payload]) => {
    planHandoffApplyCopiedPlan(payload)
  },
  { deep: true, immediate: true },
)

watch(
  [planHandoffIsBracketPm, handoffPmTriggerPriceType],
  ([isPm, priceType]) => {
    const normalized = normalizePmActivationPriceType(priceType)
    if (handoffPmTriggerPriceType.value !== normalized) {
      handoffPmTriggerPriceType.value = normalized
      return
    }
    if (!isPm || typeof window === 'undefined') return
    localStorage.setItem(PLAN_HANDOFF_PM_TRIGGER_PRICE_TYPE_KEY, normalized)
  },
  { immediate: true },
)

const prereqConditionOptions = computed(() => {
  if (!isPlanRelaySpecificPrereqConditionAllowed(planHandoffSelectedPrereqPlan.value)) {
    return [{ value: 'PLAN_COMPLETED', label: tGlobal('plan.plan_handoff.label.no_matter_what') }]
  }

  return [
    { value: 'PLAN_COMPLETED', label: tGlobal('plan.plan_handoff.label.no_matter_what') },
    {
      value: 'RELAY_A_COMPLETED',
      label: tGlobal('plan.plan_handoff.label.completed_passed_relay_single_tp_single_only'),
    },
    {
      value: 'RELAY_B_COMPLETED',
      label: tGlobal('plan.plan_handoff.label.completed_passed_relay_single_b_sl_single_only'),
    },
    { value: 'ANY_COMPLETED', label: tGlobal('plan.plan_handoff.label.any_side_completed') },
  ]
})

const handoffTypeOptions = [
  { value: 'BRACKET', label: tGlobal('plan.plan_handoff.label.bracket') },
  { value: 'CUSTOM', label: tGlobal('plan.plan_handoff.label.custom') },
]

// === 别名加载 ===
const planAliasMap = ref({})
const planHandoffLoadAliases = () => {
  try {
    const saved = localStorage.getItem('plan_aliases')
    if (saved) planAliasMap.value = JSON.parse(saved)
  } catch (e) {
    console.error(tGlobal('plan.plan_handoff.error.failed_load_alias'), e)
  }
}

const planHandoffRefreshAvailableObjects = async () => {
  planHandoffLoadAliases()
  try {
    await fetchGlobalTasks()
  } catch (e) {
    console.error('[PlanHandoff]', tGlobal('ui.frontend_log.upstream_plans_refresh_failed'), e)
  }
}

const planHandoffStopAvailableObjectsPolling = () => {
  if (!availableObjectsPollingTimer) return
  clearInterval(availableObjectsPollingTimer)
  availableObjectsPollingTimer = null
}

const planHandoffStartAvailableObjectsPolling = () => {
  planHandoffStopAvailableObjectsPolling()
  void planHandoffRefreshAvailableObjects()
  availableObjectsPollingTimer = setInterval(() => {
    void planHandoffRefreshAvailableObjects()
  }, getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.AVAILABLE_LIST_OBJECTS))
}

const handleAvailableObjectsPollingSettingsUpdated = () => {
  planHandoffStartAvailableObjectsPolling()
}

const planHandoffSelectedPrereqPlan = computed(() =>
  localPlans.value.find((plan) => plan.plan_id === prereqId.value) || null,
)

const planHandoffSelectedPrereqIsGc = computed(
  () => planHandoffSelectedPrereqPlan.value?.type === 'plan_both_gc',
)

const planHandoffResolvePrereqHighlightRelayRoles = () =>
  resolvePrereqHighlightRelayRoles(planHandoffSelectedPrereqPlan.value, prereqCondition.value)

const planHandoffSyncPrereqHoverHighlight = () => {
  if (!hoveredPrereqPlanId.value) {
    dispatchPlanCardHighlight('')
    return
  }
  dispatchPlanCardHighlight(
    hoveredPrereqPlanId.value,
    '',
    planHandoffResolvePrereqHighlightRelayRoles(),
  )
}

const planHandoffClearPrereqHoverHighlight = () => {
  hoveredPrereqPlanId.value = ''
  dispatchPlanCardHighlight('')
}

const planHandoffHandlePrereqOptionHover = (item) => {
  const nextPlanId = String(item?.value || '').trim()
  if (!nextPlanId || nextPlanId === 'NONE') {
    planHandoffClearPrereqHoverHighlight()
    return
  }
  hoveredPrereqPlanId.value = nextPlanId
  planHandoffSyncPrereqHoverHighlight()
}

// === 计算可用前置选项 ===
const availablePrereqOptions = computed(() => {
  const options = [
    { value: 'NONE', label: tGlobal('plan.plan_handoff.label.no_pre_strategy_cards') },
  ]

  // [修复 ①] 过滤掉已结束的计划，只保留 DRAFT(未启动) 或 活跃状态(RUNNING/WAITING/PAUSED/PENDING)
  const activePlans = localPlans.value.filter((p) => isPlanSelectableAsPrereq(p))

  activePlans.forEach((p) => {
    options.push({
      value: p.plan_id,
      label: formatPlanPrereqLabel(p, planAliasMap.value),
    })
  })
  return options
})

// === [修复 ③] 监听选项变化，如果当前选中的ID不存在了，重置为 NONE ===
watch(
  availablePrereqOptions,
  (newOptions) => {
    if (prereqId.value !== 'NONE') {
      const exists = newOptions.some((o) => o.value === prereqId.value)
      if (!exists) {
        console.log(
          tGlobal('plan.plan_handoff.text.preset_policy_expired_automatically_reset_none'),
        )
        prereqId.value = 'NONE'
      }
    }
  },
  { deep: true },
)

// === 计算当前层级 ===
const currentLevel = computed(() => {
  if (prereqId.value === 'NONE') return 1
  const parent = localPlans.value.find((p) => p.plan_id === prereqId.value)
  if (parent && parent.params?.level) {
    return parseInt(parent.params.level) + 1
  }
  return 2
})

// === 锁死逻辑 ===
const isConditionLocked = computed(() => {
  if (prereqId.value === 'NONE') return true
  const parent = planHandoffSelectedPrereqPlan.value
  if (!parent) return false
  if (planHandoffSelectedPrereqIsGc.value) return true
  return !isPlanRelaySpecificPrereqConditionAllowed(parent)
})

const planHandoffPrereqConditionStorageKey = computed(() =>
  isConditionLocked.value ? '' : 'ho_prereq_cond_default',
)

watch(
  [prereqId, isConditionLocked, prereqCondition],
  ([newId, locked, newCond]) => {
    if (newId === 'NONE') {
      if (newCond !== 'PLAN_COMPLETED') prereqCondition.value = 'PLAN_COMPLETED'
    } else {
      if (locked) {
        if (newCond !== 'PLAN_COMPLETED') prereqCondition.value = 'PLAN_COMPLETED'
      } else {
        const validConditions = ['PLAN_COMPLETED', 'RELAY_A_COMPLETED', 'RELAY_B_COMPLETED', 'ANY_COMPLETED']
        if (!validConditions.includes(newCond)) {
          prereqCondition.value = 'PLAN_COMPLETED'
        }
      }
    }
  },
  { immediate: true },
)

watch(prereqCondition, () => {
  if (!hoveredPrereqPlanId.value) return
  planHandoffSyncPrereqHoverHighlight()
})

// --- 价格获取 ---
const planHandoffResolveTradePairControlSymbol = () => {
  const nextSuggested = String(props.suggestedSymbol || '').trim().toUpperCase()
  if (nextSuggested) {
    emit('update:symbol', nextSuggested)
    return nextSuggested
  }
  return String(props.symbol || '').trim().toUpperCase()
}

const planHandoffFetchPrice = async (symbolOverride = '') => {
  if (planHandoffIsBracketPm.value) {
    planHandoffRefreshPmPrice()
    return
  }
  const requestSymbol = String(symbolOverride || props.symbol || '').trim().toUpperCase()
  if (!requestSymbol || !props.selectedAccount) return
  try {
    const [exchange, account] = props.selectedAccount.split('/')
    const res = await api.get('/price', {
      params: {
        exchange,
        account: account || '',
        symbol: requestSymbol,
        quote_currency: props.quoteCurrency,
        market_type: bracketMarketType.value,
        scene: 'PLAN_HANDOFF_CURRENT_PRICE',
        hyperliquid_dex_type: props.hyperliquidDexType || undefined,
      },
      timeout: 1000,
    })
    if (res.data && res.data.price) {
      currentPrice.value = parseFloat(res.data.price)
    }
  } catch (e) {
    // 忽略单次价格获取失败，保留上一次有效值。
  }
}

const planHandoffTradePairComplete = computed(() =>
  planHandoffIsBracketPm.value ||
  isTradePairCompleteForConvenientQuoteMode({
    convenientQuoteUnitEnabled: convenientQuoteUnitEnabled.value,
    symbol: props.symbol,
    quoteCurrency: props.quoteCurrency,
  }),
)

const planHandoffCanPollPrice = () =>
  handoffType.value === 'BRACKET' &&
  (planHandoffIsBracketPm.value ? !!handoffPmExecutionTokenId.value : planHandoffTradePairComplete.value) &&
  !!props.selectedAccount &&
  !(props.hyperliquidSubmitBlocked && !planHandoffIsBracketPm.value)

const planHandoffStopPricePolling = () => {
  if (pricePollingTimer) {
    clearInterval(pricePollingTimer)
    pricePollingTimer = null
  }
}

const planHandoffStartPricePolling = (initialSymbol = '') => {
  planHandoffStopPricePolling()
  if (!planHandoffCanPollPrice()) return
  if (planHandoffIsBracketPm.value) {
    planHandoffRefreshPmPrice()
    return
  }
  planHandoffFetchPrice(initialSymbol)
  pricePollingTimer = setInterval(
    () => planHandoffFetchPrice(),
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.LIVE_PRICE),
  )
}

const handleFrontendPollingSettingsUpdated = () => {
  if (!pricePollingTimer) return
  planHandoffStartPricePolling()
}

const planHandoffHandleRefreshPrice = () => {
  if (planHandoffIsBracketPm.value) {
    planHandoffRefreshPmPrice()
    return
  }
  const nextSymbol = planHandoffResolveTradePairControlSymbol()
  emit('refreshSymbolData', planHandoffBuildTradePairControlPayload(POSITION_SCENE_KEYS.MANUAL_REFRESH))
  planHandoffStartPricePolling(nextSymbol)
}

const planHandoffHandleSymbolTabComplete = () => {
  if (planHandoffIsBracketPm.value) {
    planHandoffRefreshPmPrice()
    return
  }
  const nextSymbol = planHandoffResolveTradePairControlSymbol()
  emit('handleTabComplete', planHandoffBuildTradePairControlPayload(POSITION_SCENE_KEYS.TAB_COMPLETE))
  setTimeout(() => {
    planHandoffStartPricePolling(nextSymbol)
  }, 0)
}

watch(
  () => props.symbol,
  (newSym) => {
    if (planHandoffIsBracketPm.value) return
    if (!newSym) {
      planHandoffStopPricePolling()
      currentPrice.value = 0
      return
    }
    planHandoffStopPricePolling()
  },
)

watch(
  () => props.selectedAccount,
  (newAcc) => {
    if (!newAcc) {
      planHandoffStopPricePolling()
      stopHandoffPmPricePolling()
      currentPrice.value = 0
      return
    }
    if (planHandoffIsBracketPm.value) {
      planHandoffRefreshPmPrice()
      return
    }
    if (pricePollingTimer) {
      planHandoffStartPricePolling()
    }
  },
)

watch(
  () => props.quoteCurrency,
  () => {
    if (planHandoffIsBracketPm.value) return
    if (props.hyperliquidSubmitBlocked) {
      planHandoffStopPricePolling()
      currentPrice.value = 0
      return
    }
    if (pricePollingTimer) {
      planHandoffFetchPrice()
    }
  },
)

watch(
  [() => props.hyperliquidSubmitBlocked, () => props.hyperliquidDexType],
  ([blocked, dexType], [prevBlocked, prevDexType]) => {
    const nextDexType = String(dexType || '').trim().toLowerCase()
    if (blocked && !planHandoffIsBracketPm.value) {
      planHandoffStopPricePolling()
      stopHandoffPmPricePolling()
      currentPrice.value = 0
      return
    }
    if (planHandoffIsBracketPm.value) return
    const becameConfirmed = Boolean(prevBlocked) && !blocked && !!nextDexType
    const changedConfirmedDex =
      !blocked &&
      !!nextDexType &&
      String(prevDexType || '').trim().toLowerCase() !== nextDexType
    if (planHandoffCanPollPrice() && (becameConfirmed || changedConfirmedDex)) {
      const nextSymbol = planHandoffResolveTradePairControlSymbol()
      emit('refreshSymbolData', planHandoffBuildTradePairControlPayload(POSITION_SCENE_KEYS.HL_CONFIRM_SUBNET))
      planHandoffStartPricePolling(nextSymbol)
    }
  },
)

watch(handoffType, (newType) => {
  if (newType === 'BRACKET') {
    action.value = 'OPEN'
  }
  if (newType !== 'BRACKET') {
    planHandoffStopPricePolling()
    stopHandoffPmPricePolling()
    planHandoffPmTriggerPriceText.value = ''
    return
  }
  relayMode.value = 'CANCEL_OTHER'
  if (planHandoffIsBracketPm.value) {
    planHandoffSyncPmTriggerPriceInputText()
  }
  if (pricePollingTimer) {
    planHandoffStartPricePolling()
  }
})

watch(
  () => bracketMarketType.value,
  () => {
    if (handoffType.value !== 'BRACKET') return
    localStorage.setItem(PLAN_HANDOFF_BRACKET_MARKET_TYPE_KEY, bracketMarketType.value)
    action.value = 'OPEN'
    if (planHandoffIsBracketLongOnly.value) {
      direction.value = 'LONG'
    }
    if (planHandoffIsBracketPm.value) {
      planHandoffSyncPmTriggerPriceInputText()
      planHandoffStopPricePolling()
      planHandoffRefreshPmPrice()
      return
    }
    planHandoffPmTriggerPriceText.value = ''
    stopHandoffPmPricePolling()
    const nextSymbol = planHandoffResolveTradePairControlSymbol()
    emit(
      'refreshSymbolData',
      planHandoffBuildTradePairControlPayload(POSITION_SCENE_KEYS.MARKET_TYPE_SWITCH),
    )
    if (pricePollingTimer || nextSymbol) {
      planHandoffStartPricePolling(nextSymbol)
    }
  },
)

watch(
  () => planHandoffIsBracketLongOnly.value,
  (isLongOnly) => {
    if (!isLongOnly) return
    action.value = 'OPEN'
    if (direction.value !== 'LONG') {
      direction.value = 'LONG'
    }
  },
  { immediate: true },
)

watch(
  handoffPmReferencePriceText,
  (value) => {
    if (!planHandoffIsBracketPm.value) return
    const numeric = Number(value)
    currentPrice.value = Number.isFinite(numeric) && numeric > 0 ? numeric : 0
  },
  { immediate: true },
)

watch(
  handoffPmExecutionTokenId,
  (tokenId) => {
    if (!planHandoffIsBracketPm.value) return
    if (!tokenId) {
      planHandoffClearPmPrice()
      return
    }
    planHandoffRefreshPmPrice()
  },
)

// --- actual invested calculation ---

const planHandoffResolvePmPriceTickSize = () => {
  const tickSize = Number(handoffPmPriceTickSize.value)
  return Number.isFinite(tickSize) && tickSize > 0
    ? tickSize
    : PLAN_HANDOFF_PM_DEFAULT_PRICE_TICK_SIZE
}

const planHandoffResolvePmStepSize = () =>
  planHandoffIsHyperliquidPm.value ? PLAN_HANDOFF_HL_PM_STEP_SIZE : PLAN_HANDOFF_POLY_PM_STEP_SIZE

const planHandoffResolvePmRequiredQty = (price) => {
  const stepSize = planHandoffResolvePmStepSize()
  if (!(stepSize > 0)) return 0
  let requiredQty = stepSize
  if (planHandoffIsHyperliquidPm.value) {
    if (price > 0) {
      requiredQty = Math.max(
        requiredQty,
        roundCoinQtyUp(PLAN_HANDOFF_HL_PM_MIN_NOTIONAL / price, stepSize),
      )
    }
  } else {
    requiredQty = Math.max(requiredQty, roundCoinQtyUp(PLAN_HANDOFF_POLY_PM_MIN_SIZE, stepSize))
  }
  return requiredQty
}

const planHandoffClampPmPreviewPrice = (price, tickSize) => {
  if (!(tickSize > 0)) return 0
  const maxPrice = 1 - tickSize
  return Math.max(tickSize, Math.min(maxPrice, price))
}

const planHandoffAlignPmPreviewPriceTowardBase = (price) => {
  const tickSize = planHandoffResolvePmPriceTickSize()
  const basePrice = Number(baseEntryPrice.value)
  if (!(tickSize > 0) || !Number.isFinite(basePrice) || basePrice <= 0) return 0
  const rawPrice = planHandoffClampPmPreviewPrice(price, tickSize)
  const referencePrice = planHandoffClampPmPreviewPrice(basePrice, tickSize)
  if (!(rawPrice > 0) || !(referencePrice > 0)) return 0
  const tickSteps = rawPrice / tickSize
  let alignedPrice = 0
  if (rawPrice >= referencePrice) {
    alignedPrice = Math.floor(tickSteps + 1e-10) * tickSize
    if (alignedPrice <= referencePrice) {
      alignedPrice = Math.ceil(tickSteps - 1e-10) * tickSize
    }
  } else {
    alignedPrice = Math.ceil(tickSteps - 1e-10) * tickSize
    if (alignedPrice >= referencePrice) {
      alignedPrice = Math.floor(tickSteps + 1e-10) * tickSize
    }
  }
  return planHandoffClampPmPreviewPrice(alignedPrice, tickSize)
}

const planHandoffResolvePreviewPrice = (price) => {
  const numeric = Number(price)
  if (!Number.isFinite(numeric) || numeric <= 0) return 0
  if (planHandoffIsBracketPm.value) {
    return planHandoffAlignPmPreviewPriceTowardBase(numeric)
  }
  if (!planHandoffIsBracketSpot.value) return numeric
  const tickSize = Number(props.tickSize) || 0
  if (!(tickSize > 0)) return numeric
  return Math.floor((numeric + Number.EPSILON) / tickSize) * tickSize
}

const planHandoffFormatPreviewPrice = (price) => {
  const numeric = Number(price)
  if (!Number.isFinite(numeric) || numeric <= 0) return '----'
  if (planHandoffIsBracketPm.value) {
    const centsText = formatPmPriceText(numeric)
    return centsText ? `${centsText} ${getPmCentSymbol()}` : '----'
  }
  const tickSize = Number(props.tickSize) || 0
  if (planHandoffIsBracketSpot.value && tickSize > 0) {
    const tickText = String(tickSize)
    if (tickText.includes('.')) {
      const decimals = tickText.split('.')[1].replace(/0+$/, '').length
      return numeric.toFixed(Math.max(0, decimals))
    }
  }
  return numeric < 1 ? numeric.toPrecision(6) : numeric.toFixed(2)
}

const planHandoffResolveSizingPrice = () => {
  if (planHandoffIsBracketPm.value) {
    const t = parseFloat(triggerPrice.value)
    return t > 0 ? t : currentPrice.value
  }
  if (planHandoffIsBracketSpot.value) {
    const t = parseFloat(triggerPrice.value)
    return t > 0 ? t : currentPrice.value
  }
  return currentPrice.value || 0
}

const planHandoffResolveSpotRequiredQty = (price) => {
  const stepSize = Number(props.stepSize) || 0
  if (!(stepSize > 0)) return 0

  const exchangeId = resolveMarketRuleExchangeId(props.selectedAccount)
  const minSize = Number(props.minSize) || 0
  const minSizeQty = minSize > 0 ? roundCoinQtyUp(Math.max(minSize, stepSize), stepSize) : stepSize
  let requiredQty = Math.max(stepSize, minSizeQty)

  if (!usesStepOnlyMinQtyRule(exchangeId)) {
    const minNotional = resolveMarketRuleMinNotional(exchangeId, props.minNotional)
    if (price > 0 && minNotional > 0) {
      requiredQty = Math.max(requiredQty, roundCoinQtyUp(minNotional / price, stepSize))
    }
  }

  return requiredQty
}

const planHandoffResolveBracketExposure = () => {
  const inputAmt = parseFloat(totalAmount.value) || 0
  const price = planHandoffResolveSizingPrice()
  const stepSize = parseFloat(props.stepSize) || 0
  const exchangeId = resolveMarketRuleExchangeId(props.selectedAccount)

  if (inputAmt <= 0 || price <= 0) {
    return { coinQty: 0, quoteValue: 0, requiredQty: 0 }
  }

  if (planHandoffIsBracketPm.value) {
    const stepSize = planHandoffResolvePmStepSize()
    const requiredQty = planHandoffResolvePmRequiredQty(price)
    const rawQty = orderMode.value === 'BY_BASE' ? inputAmt : inputAmt / price
    const coinQty = stepSize > 0 ? roundCoinQtyDown(rawQty, stepSize) : rawQty
    if (requiredQty > 0 && coinQty + Number.EPSILON < requiredQty) {
      return { coinQty: 0, quoteValue: 0, requiredQty }
    }
    return {
      coinQty,
      quoteValue: coinQty > 0 ? coinQty * price : 0,
      requiredQty,
    }
  }

  if (planHandoffIsBracketSpot.value) {
    const requiredQty = planHandoffResolveSpotRequiredQty(price)
    const rawQty = orderMode.value === 'BY_BASE' ? inputAmt : inputAmt / price
    const coinQty = stepSize > 0 ? roundCoinQtyDown(rawQty, stepSize) : rawQty
    if (requiredQty > 0 && coinQty + Number.EPSILON < requiredQty) {
      return { coinQty: 0, quoteValue: 0, requiredQty }
    }
    return {
      coinQty,
      quoteValue: coinQty > 0 ? coinQty * price : 0,
      requiredQty,
    }
  }

  const { coinQty, requiredQty } = alignInputToCoinQty({
    exchangeId,
    stepSize,
    minNotional: props.minNotional,
    price,
    inputAmount: inputAmt,
    orderMode: orderMode.value,
  })
  return {
    coinQty,
    quoteValue: coinQty > 0 ? coinQty * price : 0,
    requiredQty,
  }
}

const planHandoffGetActualInvestedValue = () => planHandoffResolveBracketExposure().quoteValue

const baseEntryPrice = computed(() => {
  if (planHandoffIsBracketPm.value) return currentPrice.value
  const t = parseFloat(triggerPrice.value)
  if (t > 0) return t
  return currentPrice.value
})

const estTpPrice = computed(() => {
  const entry = baseEntryPrice.value
  const ratio = parseFloat(tpRatio.value) / 100
  if (entry <= 0 || isNaN(ratio)) return '----'
  const rawPrice = direction.value === 'LONG' ? entry * (1 + ratio) : entry * (1 - ratio)
  return planHandoffFormatPreviewPrice(planHandoffResolvePreviewPrice(rawPrice))
})

const estSlPrice = computed(() => {
  const entry = baseEntryPrice.value
  const ratio = parseFloat(slRatio.value) / 100
  if (entry <= 0 || isNaN(ratio)) return '----'
  const rawPrice = direction.value === 'LONG' ? entry * (1 - ratio) : entry * (1 + ratio)
  return planHandoffFormatPreviewPrice(planHandoffResolvePreviewPrice(rawPrice))
})

const rrRatioValue = computed(() => {
  const tp = parseFloat(tpRatio.value)
  const sl = parseFloat(slRatio.value)

  if (isNaN(tp) || isNaN(sl) || sl === 0) return '-- : 1'

  // 简单的数学计算：TP比例 / SL比例
  const rr = tp / sl
  return `${rr.toFixed(2)} : 1`
})

// 辅助：判断是否已获取精确数据 (严格模式)
const isPrecisionReady = computed(() => {
  const exchangeId = resolveMarketRuleExchangeId(props.selectedAccount)
  if (planHandoffIsBracketPm.value) {
    return (
      planHandoffResolveSizingPrice() > 0 &&
      planHandoffResolvePmPriceTickSize() > 0 &&
      planHandoffResolvePmStepSize() > 0
    )
  }
  if (planHandoffIsBracketSpot.value) {
    const price = planHandoffResolveSizingPrice()
    return (
      price > 0 &&
      (Number(props.stepSize) > 0) &&
      (
        Number(props.minSize) > 0 ||
        usesStepOnlyMinQtyRule(exchangeId) ||
        resolveMarketRuleMinNotional(exchangeId, props.minNotional) > 0
      )
    )
  }
  return (
    currentPrice.value > 0 &&
    hasActiveMarketRules({
      exchangeId,
      stepSize: props.stepSize,
      minNotional: props.minNotional,
    })
  )
})
//  预盈利信息：严格控制“约”字和动画的显示条件
const estimatedTpInfo = computed(() => {
  const inputAmt = parseFloat(totalAmount.value) || 0
  const ratio = parseFloat(tpRatio.value) / 100
  const quotePrice = planHandoffIsBracketSpot.value || planHandoffIsBracketPm.value
    ? planHandoffResolveSizingPrice()
    : currentPrice.value

  // 基础估算 (用于显示“约”数值)
  let rawVal = 0
  if (orderMode.value === 'BY_QUOTE') {
    rawVal = inputAmt
  } else {
    if (quotePrice > 0) rawVal = inputAmt * quotePrice
  }

  let profitText = '--'
  if (rawVal > 0) {
    if (isPrecisionReady.value) {
      if (planHandoffIsBracketSpot.value) {
        const exposure = planHandoffResolveBracketExposure()
        const entry = baseEntryPrice.value
        const tp = planHandoffResolvePreviewPrice(
          direction.value === 'LONG' ? entry * (1 + ratio) : entry * (1 - ratio),
        )
        const spotProfit =
          exposure.coinQty > 0 && entry > 0
            ? Math.max(0, exposure.coinQty * Math.abs(tp - entry))
            : 0
        profitText = `${spotProfit.toFixed(2)} U`
      } else {
        //  数据就绪，计算真实磨损后的价值
        const actualVal = planHandoffGetActualInvestedValue()
        profitText = `${(actualVal * ratio).toFixed(2)} U`
      }
    } else {
      profitText = tGlobal('plan.plan_handoff.text.profit_text', {
        p0: (rawVal * ratio).toFixed(2),
        p1: '',
      }).trim()
    }
  }

  return tGlobal('plan.plan_handoff.text.pre_profit_price_param0_pre_profit_param1', {
    p0: estTpPrice.value,
    p1: profitText,
  })
})

//  预亏损信息：同上
const estimatedSlInfo = computed(() => {
  const inputAmt = parseFloat(totalAmount.value) || 0
  const ratio = parseFloat(slRatio.value) / 100
  const quotePrice = planHandoffIsBracketSpot.value || planHandoffIsBracketPm.value
    ? planHandoffResolveSizingPrice()
    : currentPrice.value

  let rawVal = 0
  if (orderMode.value === 'BY_QUOTE') {
    rawVal = inputAmt
  } else {
    if (quotePrice > 0) rawVal = inputAmt * quotePrice
  }

  let lossText = '--'
  if (rawVal > 0) {
    if (isPrecisionReady.value) {
      if (planHandoffIsBracketSpot.value) {
        const exposure = planHandoffResolveBracketExposure()
        const entry = baseEntryPrice.value
        const sl = planHandoffResolvePreviewPrice(
          direction.value === 'LONG' ? entry * (1 - ratio) : entry * (1 + ratio),
        )
        const spotLoss =
          exposure.coinQty > 0 && entry > 0
            ? Math.max(0, exposure.coinQty * Math.abs(entry - sl))
            : 0
        lossText = `${spotLoss.toFixed(2)} U`
      } else {
        const actualVal = planHandoffGetActualInvestedValue()
        lossText = `${(actualVal * ratio).toFixed(2)} U`
      }
    } else {
      lossText = tGlobal('plan.plan_handoff.text.profit_text', {
        p0: (rawVal * ratio).toFixed(2),
        p1: '',
      }).trim()
    }
  }

  return tGlobal('plan.plan_handoff.text.pre_stop_loss_price_param0_pre_loss_param1', {
    p0: estSlPrice.value,
    p1: lossText,
  })
})

const planHandoffChangeRatio = (type, delta) => {
  if (type === 'tp') {
    let v = parseFloat(tpRatio.value) || 0
    v += delta
    if (v < 0) v = 0
    tpRatio.value = parseFloat(v.toFixed(2))
  } else {
    let v = parseFloat(slRatio.value) || 0
    v += delta
    if (v < 0) v = 0
    slRatio.value = parseFloat(v.toFixed(2))
  }
}

const planHandoffToggleTrigger = () => {
  triggerCondition.value = triggerCondition.value === '>=' ? '<=' : '>='
}

const planHandoffBuildPmMarketPayload = () => {
  const submitIdentifier = normalizePmIdentifierSubmitPayload(handoffPmForm.value.eventIdentifier)
  const normalizedEventIdentifier = submitIdentifier.normalizedInput
  const selected = handoffPmSelectedOption.value || {}
  const selectedTokenId = String(handoffPmExecutionTokenId.value || '').trim()
  const pmSubmitFields = buildPmIdentifierSubmitFields({
    form: handoffPmForm.value,
    selectedOption: selected,
    tokenId: selectedTokenId,
    selectedAccount: props.selectedAccount,
  })
  const outcomeSide = String(handoffPmForm.value.outcomeSide || '').trim().toUpperCase()
  const eventTitle = String(
    handoffPmParsedTitle.value ||
      selected.event_title ||
      selected.eventTitle ||
      selected.title ||
      selected.market_label_display ||
      '',
  ).trim()
  const marketLabel = String(
    selected.market_label_display ||
      selected.marketLabelDisplay ||
      selected.market_question ||
      selected.marketQuestion ||
      eventTitle ||
      '',
  ).trim()
  const autoAliasMarketLabel = String(
    selected.market_alias_label ||
      selected.marketAliasLabel ||
      selected.market_option_label ||
      selected.marketOptionLabel ||
      selected.market_group_title ||
      selected.marketGroupTitle ||
      selected.market_label_display ||
      selected.marketLabelDisplay ||
      selected.market_question ||
      selected.marketQuestion ||
      '',
  ).trim()

  return {
    exchange: handoffPmProviderId.value,
    providerId: handoffPmProviderId.value,
    provider_id: handoffPmProviderId.value,
    eventIdentifier: normalizedEventIdentifier,
    event_identifier: normalizedEventIdentifier,
    originalEventIdentifier: String(handoffPmForm.value.eventIdentifier || '').trim(),
    original_event_identifier: String(handoffPmForm.value.eventIdentifier || '').trim(),
    identifierMode: submitIdentifier.identifierMode || handoffPmForm.value.identifierMode || 'URL',
    identifier_mode: submitIdentifier.identifierMode || handoffPmForm.value.identifierMode || 'URL',
    selectedTokenId,
    selected_token_id: selectedTokenId,
    token_id: selectedTokenId,
    rawAssetId: selected.raw_asset_id || selected.rawAssetId || undefined,
    raw_asset_id: selected.raw_asset_id || selected.rawAssetId || undefined,
    outcomeSide,
    outcome_side: outcomeSide,
    event_title: eventTitle,
    eventTitle,
    title: eventTitle,
    market_label_display: marketLabel,
    marketLabelDisplay: marketLabel,
    market_alias_label: autoAliasMarketLabel,
    marketAliasLabel: autoAliasMarketLabel,
    market_option_label: String(selected.market_option_label || selected.marketOptionLabel || '').trim(),
    marketOptionLabel: String(selected.marketOptionLabel || selected.market_option_label || '').trim(),
    market_group_label: String(selected.market_group_label || selected.marketGroupLabel || '').trim(),
    marketGroupLabel: String(selected.marketGroupLabel || selected.market_group_label || '').trim(),
    market_question: String(selected.market_question || selected.marketQuestion || marketLabel).trim(),
    market_slug: String(selected.market_slug || selected.marketSlug || '').trim(),
    outcome_label_display: String(
      selected.outcome_label_display ||
        selected.outcomeLabelDisplay ||
        selected.outcome_label_raw ||
        selected.outcomeLabelRaw ||
        outcomeSide,
    ).trim(),
    outcome_label_raw: String(selected.outcome_label_raw || selected.outcomeLabelRaw || outcomeSide).trim(),
    ...buildPmActivationPriceTypePayload(handoffPmTriggerPriceType.value),
    ...pmSubmitFields,
  }
}

const planHandoffSubmitBlockedReason = computed(() => {
  if (planHandoffPmBlockedReason.value) return planHandoffPmBlockedReason.value
  if (handoffType.value !== 'BRACKET') return ''

  return resolveFirstSubmitBlockReason([
    {
      valid: planHandoffIsBracketPm.value
        ? Boolean(String(handoffPmForm.value.eventIdentifier || '').trim())
        : planHandoffTradePairComplete.value,
      reason: planHandoffIsBracketPm.value
        ? tGlobal('ui.app.text.prediction_markets_fill_identifier_first')
        : tGlobal('plan.plan_handoff.dialog.select_slash_enter_trading_pair'),
    },
    {
      when: planHandoffIsBracketPm.value,
      valid: Boolean(String(handoffPmExecutionTokenId.value || '').trim()),
      reason: tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'),
    },
    {
      valid: isSubmitPositiveNumber(tpRatio.value),
      reason: tGlobal('plan.plan_handoff.dialog.take_profit_ratio_required'),
    },
    {
      valid: isSubmitPositiveNumber(slRatio.value),
      reason: tGlobal('plan.plan_handoff.dialog.stop_loss_ratio_required'),
    },
    {
      valid: isSubmitPositiveNumber(totalAmount.value),
      reason: tGlobal('plan.plan_handoff.dialog.enter_valid_investment_amount_slash_quantity'),
    },
  ])
})

const planHandoffSubmitDisabled = computed(
  () =>
    Boolean(planHandoffSubmitBlockedReason.value) ||
    props.isSubmitting ||
    (handoffType.value === 'BRACKET' && !planHandoffIsBracketPm.value && props.hyperliquidSubmitBlocked),
)

const planHandoffHandleExecute = () => {
  if (alertSubmitBlockReason(planHandoffSubmitBlockedReason.value)) return

  const isBracket = handoffType.value === 'BRACKET'
  const effectiveDirection = planHandoffIsBracketLongOnly.value ? 'LONG' : direction.value
  const effectiveAction = isBracket ? 'OPEN' : action.value
  const pmMarketPayload = isBracket && planHandoffIsBracketPm.value ? planHandoffBuildPmMarketPayload() : {}

  if (isBracket) {
    if (!totalAmount.value || parseFloat(totalAmount.value) <= 0) {
      return alert(tGlobal('plan.plan_handoff.dialog.enter_valid_investment_amount_slash_quantity'))
    }
    if (!planHandoffIsBracketPm.value && !planHandoffTradePairComplete.value) {
      return alert(tGlobal('plan.plan_handoff.dialog.select_slash_enter_trading_pair'))
    }
  }

  // 获取前置卡别名（用于后端日志显示）
  const pAlias = planHandoffSelectedPrereqPlan.value
    ? formatPlanPrereqLabel(planHandoffSelectedPrereqPlan.value, planAliasMap.value)
    : prereqId.value

  const params = {
    type: 'plan_both_handoff',
    handoffType: handoffType.value,
    relayMode: isBracket ? 'CANCEL_OTHER' : relayMode.value,
    symbol: isBracket && !planHandoffIsBracketPm.value ? `${props.symbol}/${props.quoteCurrency}` : '',
    action: effectiveAction,
    direction: effectiveDirection,
    marketType: isBracket ? bracketMarketType.value : '',
    triggerPrice: triggerPrice.value,
    triggerCondition: triggerCondition.value,
    orderMode: orderMode.value,
    totalAmount: totalAmount.value || 0,
    tpRatio: tpRatio.value,
    slRatio: slRatio.value,
    prereq_id: prereqId.value,
    prereq_condition: prereqCondition.value,
    prereq_alias: pAlias,
    level: currentLevel.value,
    ...pmMarketPayload,
  }
  const slots = [
    { index: 0, status: 'WAITING_CONFIG', tasks: [], role: 'HEAD', isLocked: false },
    { index: 1, status: 'WAITING_CONFIG', tasks: [], role: 'RELAY_1', isLocked: false },
    { index: 2, status: 'WAITING_CONFIG', tasks: [], role: 'RELAY_2', isLocked: false },
  ]
  const dirStr =
    planHandoffIsBracketLongOnly.value
      ? tGlobal('plan.plan_handoff.text.buy')
      : params.action === 'OPEN'
        ? params.direction === 'LONG'
          ? tGlobal('plan.plan_handoff.status.open_long')
          : tGlobal('plan.plan_handoff.text.open_short')
        : params.direction === 'LONG'
          ? tGlobal('plan.plan_handoff.text.empty')
          : tGlobal('plan.plan_handoff.text.pinduo')
  const modeStr =
    params.handoffType === 'BRACKET'
      ? tGlobal('plan.plan_handoff.text.bracket_list')
      : tGlobal('plan.plan_handoff.text.customize')
  const confirmSymbolText = planHandoffIsBracketPm.value
    ? params.market_label_display || params.event_title || params.selectedTokenId
    : params.symbol
  const confirmMessage =
    tGlobal('plan.plan_handoff.text.confirm_message') +
    tGlobal('plan.plan_handoff.text.plan_order_handoff') +
    tGlobal('plan.plan_handoff.text.currency_param0', {
      p0: confirmSymbolText || tGlobal('plan.plan_handoff.text.not_specified'),
    }) +
    tGlobal('plan.plan_handoff.text.operation_param0', { p0: dirStr }) +
    tGlobal('plan.plan_handoff.text.total_amount_param0', { p0: params.totalAmount }) +
    tGlobal('plan.plan_handoff.text.mode_param0', { p0: modeStr }) +
    tGlobal('plan.plan_handoff.text.sure_want_create_plan')

  emit('execute-plan', {
    type: params.type,
    params: { ...params, ...okxMargin.payload() },
    slots,
    confirmMessage,
  })
}

const sliderVal = ref(0)
const planHandoffHandleSliderChange = (pct) => {}

onMounted(() => {
  const storedBracketMarketType = planHandoffGetStoredBracketMarketType()
  if (storedBracketMarketType && storedBracketMarketType !== bracketMarketType.value) {
    bracketMarketType.value = storedBracketMarketType
  }
  planHandoffStartAvailableObjectsPolling()
  if (planHandoffIsBracketPm.value) {
    planHandoffRefreshPmPrice()
  }
  if (typeof window !== 'undefined') {
    window.addEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleFrontendPollingSettingsUpdated,
    )
    window.addEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleAvailableObjectsPollingSettingsUpdated,
    )
  }

  //  恢复持久化
  const savedTp = localStorage.getItem('relay_tp')
  if (savedTp) tpRatio.value = parseFloat(savedTp)

  const savedSl = localStorage.getItem('relay_sl')
  if (savedSl) slRatio.value = parseFloat(savedSl)
})

//  监听
watch(tpRatio, (val) => {
  if (val) localStorage.setItem('relay_tp', val)
})
watch(slRatio, (val) => {
  if (val) localStorage.setItem('relay_sl', val)
})

watch(action, (val) => {
  if (!HANDOFF_ACTION_OPTIONS.includes(val)) return
  localStorage.setItem(PLAN_HANDOFF_ACTION_KEY, val)
})

watch(direction, (val) => {
  if (!HANDOFF_DIRECTION_OPTIONS.includes(val)) return
  localStorage.setItem(PLAN_HANDOFF_DIRECTION_KEY, val)
})

onUnmounted(() => {
  planHandoffClearPrereqHoverHighlight()
  if (typeof window !== 'undefined') {
    window.removeEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleFrontendPollingSettingsUpdated,
    )
    window.removeEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleAvailableObjectsPollingSettingsUpdated,
    )
  }
  planHandoffStopAvailableObjectsPolling()
  planHandoffStopPricePolling()
  stopHandoffPmPricePolling()
})

const computedButtonClass = computed(() => {
  if (handoffType.value === 'CUSTOM') {
    return 'btn-purple'
  } else {
    // BRACKET mode
    return direction.value === 'SHORT' ? 'btn-red' : ''
  }
})

usePageConfigMemory('plan:HANDOFF', {
  'HANDOFF.handoffType': handoffType,
  marketType: {
    source: bracketMarketType,
    allowed: HANDOFF_BRACKET_MARKET_TYPE_OPTIONS,
    available: () => handoffType.value === 'BRACKET',
  },
  futuresAction: {
    source: action,
    allowed: ['OPEN'],
    defaultValue: 'OPEN',
    available: () => handoffType.value === 'BRACKET',
  },
  positionSide: {
    source: direction,
    allowed: () => planHandoffIsBracketLongOnly.value ? ['LONG'] : HANDOFF_DIRECTION_OPTIONS,
    defaultValue: 'LONG',
    available: () => handoffType.value === 'BRACKET',
  },
  'triggerPrice': triggerPrice,
  'triggerCondition': { source: triggerCondition, allowed: ['>=', '<='] },
  'orderMode': { source: orderMode, allowed: ['BY_QUOTE', 'BY_BASE'], defaultValue: 'BY_QUOTE' },
  'orderAmount': totalAmount,
  'HANDOFF.tpRatio': tpRatio,
  'HANDOFF.slRatio': slRatio,
  'HANDOFF.relayMode': relayMode,
  'prereqId': prereqId,
  'prereqCondition': prereqCondition,
  'pmTriggerPriceType': handoffPmTriggerPriceType,
  ...createTradePairConfigBindings(
    computed({ get: () => props.symbol ?? '', set: (value) => emit('update:symbol', value) }),
    computed({ get: () => props.quoteCurrency ?? '', set: (value) => emit('update:quoteCurrency', value) }),
    { available: () => handoffType.value === 'BRACKET' && bracketMarketType.value !== 'PM' },
  ),
}, { enabled: () => !props.copiedPlan })
const okxMargin = provideOkxMarginMode(props, { marketType: () => bracketMarketType.value, enabled: () => handoffType.value === 'BRACKET' })
</script>

<template>
  <div class="plan-wrapper" :class="{ 'prediction-market-strategy': planHandoffIsBracketPm }">
    <!-- [修复 ⑤] 详实且具体的说明文档 -->
    <div class="abs-help-container">
      <InfoIcon :title="$t('plan.plan_handoff.tooltip.order_handoff')" align="right" width="420px">
        <div class="tt-desc">
          <b>{{ $t('plan.plan_handoff.text.core_philosophy') }}</b
          >{{
            $t(
              'plan.plan_handoff.text.automated_trading_system_based_father_child_tasks_chain_dependencies_supports_relay_single_card_first',
            )
          }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_handoff.text.chain_reaction') }}</b>
          <br />{{ $t('plan.plan_handoff.text.specify')
          }}<b>{{ $t('plan.plan_handoff.text.already_exists') }}</b
          >{{
            $t(
              'plan.plan_handoff.text.handoff_strategy_precondition_policy_activated_only_preset_policy_meets_certain_conditions',
            )
          }}
          <br />• <b>{{ $t('plan.plan_handoff.text.cross_exchange_support') }}</b
          >{{ $t('plan.plan_handoff.text.pre_post_handoff_used')
          }}<b>{{ $t('plan.plan_handoff.text.different_exchange_accounts') }}</b
          >{{
            $t(
              'plan.plan_handoff.text.dependency_determination_only_looks_status_front_card_not_restricted_exchange_type',
            )
          }}
          <br />• <b>{{ $t('plan.plan_handoff.text.trigger_conditions') }}</b> <br />&nbsp;&nbsp;1.
          <b>{{ $t('plan.plan_handoff.label.no_matter_what') }}</b
          >{{
            $t(
              'plan.plan_handoff.text.regardless_whether_one_two_relay_orders_cancels_other_order_retains_other_order_transaction_completed',
            )
          }}
          <br />&nbsp;&nbsp;2.
          <b>{{ $t('plan.plan_handoff.label.completed_passed_relay_single_tp_single_only') }}</b
          >{{
            $t(
              'plan.plan_handoff.text.card_only_triggered_prepositioned_card_completed_via_relay_take_profit_tp_front_end_card',
            )
          }}
          <br />&nbsp;&nbsp;3.
          <b>{{ $t('plan.plan_handoff.label.completed_passed_relay_single_b_sl_single_only') }}</b
          >{{
            $t(
              'plan.plan_handoff.text.card_only_triggered_previous_card_completed_via_relay_b_stop_loss_sl',
            )
          }}
          <br />&nbsp;&nbsp;4. <b>{{ $t('plan.plan_handoff.label.any_side_completed') }}</b
          >{{
            $t('plan.plan_handoff.text.card_triggered_once_front_card_any_relay_side_completed')
          }}
          <br />• <b>{{ $t('plan.plan_handoff.text.cascade_risk_control') }}</b
          >{{
            $t(
              'plan.plan_handoff.text.front_card_stopped_manually_fails_unexpectedly_rear_cards_l2_l3_depend',
            )
          }}<b>{{ $t('plan.plan_handoff.text.cascade_failure') }}</b
          >{{ $t('plan.plan_handoff.text.prevent_logic_breaks') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_handoff.text.unified_trigger_threshold') }}</b>
          <br />{{ $t('plan.plan_handoff.text.whether_handoff_card') }}
          <b>{{ $t('plan.plan_handoff.text.first_order_relay_order') }}</b
          >{{ $t('plan.plan_handoff.text.between_different_handoffs') }}
          <b>{{ $t('plan.plan_handoff.text.front_card_rear_card') }}</b
          >{{ $t('plan.plan_handoff.text.status_previous_link') }}
          <b>{{ $t('plan.plan_handoff.text.completed') }}</b>
          {{ $t('plan.plan_handoff.text.only_next_ring_triggered') }} <br /><b>{{
            $t('plan.plan_handoff.text.partial_completion_partial_not_considered_triggerable_state')
          }}</b
          >{{ $t('plan.plan_handoff.text.processed_incomplete_link_interrupted') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_handoff.text.two_modes') }}</b>
          <br /><b>{{ $t('plan.plan_handoff.text.bracket') }}</b
          >{{
            $t(
              'plan.plan_handoff.text.fully_automatic_position_opening_stop_profit_stop_loss_first_order_completed_system_automatically_calculates',
            )
          }}
          <br /><b>{{ $t('plan.plan_handoff.text.custom') }}</b
          >{{ $t('plan.plan_handoff.text.high_degree_freedom_first_order_running_click_empty_slot')
          }}<b>{{ $t('plan.plan_handoff.text.preconfigured') }}</b
          >{{
            $t(
              'plan.plan_handoff.text.relay_order_moment_first_order_completed_system_automatically_launches_pre_stored_relay_task',
            )
          }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_handoff.text.relay_logic') }}</b>
          <br />• <b>{{ $t('plan.plan_handoff.text.cancel_another_order_oco') }}</b
          >{{
            $t(
              'plan.plan_handoff.text.choose_one_two_stop_loss_transaction_cancels_stop_loss_stop_loss_transaction_cancels_stop',
            )
          }}
          <br />• <b>{{ $t('plan.plan_handoff.text.reserve_another_order_parallel') }}</b
          >{{
            $t(
              'plan.plan_handoff.text.two_parallel_lines_interfering_other_orders_completed_note_occupation_funds',
            )
          }}
        </div>
      </InfoIcon>
    </div>

    <!-- Row 1: 链式依赖配置 -->
    <div class="strat-form-row relative-row handoff-prereq-row">
      <div class="col-left">
        <label>{{
          $t('plan.plan_handoff.text.pre_strategy_card_dependency_triggers_strategy')
        }}</label>
        <div class="custom-select-wrapper">
          <NativeLikePicker
            v-model="prereqId"
            :options="availablePrereqOptions"
            :placeholder="$t('plan.plan_handoff.label.no_pre_strategy_cards')"
            :highlight-on-hover="false"
            @before-open="planHandoffRefreshAvailableObjects"
            @hover-item="planHandoffHandlePrereqOptionHover"
            @hover-clear="planHandoffClearPrereqHoverHighlight"
          />
        </div>
      </div>
      <div class="col-right">
        <label>{{
          $t('plan.plan_handoff.text.trigger_conditions_pre_strategy_card_status')
        }}</label>
        <div class="custom-select-wrapper">
          <CustomSelect
            v-model="prereqCondition"
            :options="prereqConditionOptions"
            :storage-key="planHandoffPrereqConditionStorageKey"
            :disabled="isConditionLocked"
          />
        </div>
      </div>
      <div class="dashed-outline"></div>
    </div>

    <!-- Row 2: 类型 -->
    <div class="strat-form-row">
      <div class="col-left">
        <label>{{ $t('plan.plan_handoff.text.relay_order_type') }}</label>
        <div class="custom-select-wrapper">
          <CustomSelect
            v-model="handoffType"
            :options="handoffTypeOptions"
            :storage-key="PLAN_HANDOFF_TYPE_KEY"
          />
        </div>
      </div>
      <div class="col-right">
        <template v-if="handoffType === 'CUSTOM'">
          <label>{{ $t('plan.plan_handoff.text.relay_order_mode_one_orders_completed') }}</label>
          <div class="segmented-control">
            <input
              autocomplete="off"
              type="radio"
              id="rm_cancel"
              value="CANCEL_OTHER"
              v-model="relayMode"
            />
            <label for="rm_cancel">{{ $t('plan.plan_handoff.text.cancel_another_order') }}</label>
            <input
              autocomplete="off"
              type="radio"
              id="rm_keep"
              value="KEEP_OTHER"
              v-model="relayMode"
            />
            <label for="rm_keep">{{ $t('plan.plan_handoff.text.keep_another_order') }}</label>
          </div>
        </template>
        <template v-else>
          <label>{{ $t('plan.plan_handoff.text.price_trigger_optional') }}</label>
          <div class="split-row">
            <button class="condition-btn" @click="planHandoffToggleTrigger">
              {{ triggerCondition === '>=' ? '≥' : '≤' }}
            </button>
            <div
              class="input-wrapper compact-wrapper"
              :class="{ 'smart-input-wrapper pm-trigger-input-wrapper': planHandoffIsBracketPm }"
              style="flex: 1"
            >
              <input
                autocomplete="off"
                v-number-input
                :min="planHandoffIsBracketPm ? undefined : 0"
                :type="planHandoffIsBracketPm ? 'text' : 'number'"
                :inputmode="planHandoffIsBracketPm ? 'decimal' : undefined"
                :value="planHandoffIsBracketPm ? planHandoffPmTriggerPriceText : triggerPrice"
                @input="planHandoffHandleTriggerPriceInput"
                @blur="planHandoffNormalizeTriggerPriceBlur"
                :placeholder="$t('plan.plan_handoff.placeholder.default_is_immediate')"
                class="no-border"
                :class="{ 'real-input': planHandoffIsBracketPm }"
              />
              <span v-if="planHandoffIsBracketPm" class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
            </div>
            <button
              v-if="planHandoffIsBracketPm"
              type="button"
              class="toggle-button pm-trigger-price-type-btn"
              :aria-label="$t('strategy.strategy_alert.text.price_type')"
              @click="planHandoffTogglePmTriggerPriceType"
            >
              {{ planHandoffPmTriggerPriceTypeLabel }}
            </button>
          </div>
        </template>
      </div>
    </div>

    <!-- Custom Mode -->
    <template v-if="handoffType === 'CUSTOM'">
      <div class="strat-form-row handoff-custom-submit-row">
        <div class="col-right">
          <GuardedActionButton
            :button-class="['action-btn', 'normal-btn', computedButtonClass]"
            :disabled="planHandoffSubmitDisabled"
            :disabled-reason="planHandoffSubmitBlockedReason"
            @click="planHandoffHandleExecute"
          >
            {{
              isSubmitting
                ? $t('plan.plan_handoff.text.is_submitting')
                : $t('plan.plan_handoff.text.generate_strategy_cards')
            }}
          </GuardedActionButton>
        </div>
      </div>
    </template>

    <!-- Bracket Mode -->
    <template v-else>
      <div class="strat-form-row handoff-bracket-row handoff-locked-relay-row">
        <div class="col-left">
          <label>{{ $t('plan.plan_handoff.text.relay_order_mode_one_orders_completed') }}</label>
          <div class="segmented-control disabled-mode locked-text">
            <input
              autocomplete="off"
              type="radio"
              id="ho_rm_cancel_locked"
              value="CANCEL_OTHER"
              :checked="relayMode === 'CANCEL_OTHER'"
              disabled
            />
            <label for="ho_rm_cancel_locked">{{
              $t('plan.plan_handoff.text.cancel_another_order')
            }}</label>
            <input
              autocomplete="off"
              type="radio"
              id="ho_rm_keep_locked"
              value="KEEP_OTHER"
              :checked="relayMode === 'KEEP_OTHER'"
              disabled
            />
            <label for="ho_rm_keep_locked">{{
              $t('plan.plan_handoff.text.keep_another_order')
            }}</label>
          </div>
        </div>
        <div class="col-right">
          <div class="split-row">
            <div class="split-item">
              <label>{{ $t('plan.plan_handoff.text.market_type') }}</label>
              <div class="segmented-control direction-control market-type-control">
                <input
                  autocomplete="off"
                  type="radio"
                  id="ho_mt_futures"
                  value="FUTURES"
                  v-model="bracketMarketType"
                />
                <label for="ho_mt_futures">{{ $t('plan.plan_handoff.text.futures_goods') }}</label>
                <input
                  autocomplete="off"
                  type="radio"
                  id="ho_mt_spot"
                  value="SPOT"
                  v-model="bracketMarketType"
                />
                <label for="ho_mt_spot">{{ $t('plan.plan_handoff.text.spot_goods') }}</label>
                <input
                  v-if="predictionMarketEnabled"
                  autocomplete="off"
                  type="radio"
                  id="ho_mt_pm"
                  value="PM"
                  v-model="bracketMarketType"
                />
                <label v-if="predictionMarketEnabled" for="ho_mt_pm">{{ $t('ui.app.text.settings_preferences_prediction_market_title') }}</label>
              </div>
            </div>
            <div class="split-item">
              <label>{{
                planHandoffIsBracketPm
                  ? $t('ui.app.text.prediction_markets_direction_label')
                  : planHandoffIsBracketSpot
                  ? $t('plan.plan_handoff.text.spot_direction')
                  : $t('plan.plan_handoff.text.direction')
              }}</label>
              <div
                class="segmented-control direction-control"
                :class="{ 'disabled-mode locked-text': planHandoffIsBracketLongOnly }"
              >
                <template v-if="planHandoffIsBracketLongOnly">
                  <input
                    autocomplete="off"
                    type="radio"
                    id="dir_spot_buy"
                    value="LONG"
                    :checked="true"
                    disabled
                  />
                  <label for="dir_spot_buy">{{ $t('plan.plan_handoff.text.buy') }}</label>
                </template>
                <template v-else>
                  <input autocomplete="off" type="radio" id="dir_long" value="LONG" v-model="direction" />
                  <label for="dir_long">{{ $t('plan.plan_handoff.text.open_long') }}</label>
                  <input
                    autocomplete="off"
                    type="radio"
                    id="dir_short"
                    value="SHORT"
                    v-model="direction"
                  />
                  <label for="dir_short">{{ $t('plan.plan_handoff.text.open_short') }}</label>
                </template>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="strat-form-row handoff-bracket-row">
        <div class="col-left">
          <PredictionMarketIdentifierPicker
            v-if="planHandoffIsBracketPm"
            :key="handoffPmIdentifierPickerResetKey"
            v-model="handoffPmForm.eventIdentifier"
            :heading-text="handoffPmIdentifierHeadingText"
            :placeholder="handoffPmIdentifierPlaceholder"
            :confirmed-option="handoffPmSelectedOption"
            :selected-account="selectedAccount"
            @parsed="planHandoffHandlePmIdentifierParsed"
            @selected="planHandoffHandlePmIdentifierSelected"
            @cleared="planHandoffHandlePmIdentifierCleared"
            @parse-error="(message) => alert(String(message || ''))"
          >
            <template #label-actions>
              <RefreshBtn
                inline
                :loading="handoffPmPriceLoading"
                @click="planHandoffRefreshPmPrice"
                :title="$t('strategy.strategy_limit.tooltip.refresh_position_price')"
              />
              <InfoIcon width="264px" align="right">
                <div class="tt-desc" style="white-space: pre-line;">
                  {{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}
                </div>
              </InfoIcon>
            </template>
          </PredictionMarketIdentifierPicker>
          <template v-else>
            <div class="label-row">
              <label>{{ $t('plan.plan_handoff.text.trading_pair') }}</label>
              <span v-if="planHandoffMarketRuleHint" class="input-hint-text market-rule-inline-hint">{{ planHandoffMarketRuleHint }}</span>
              <RefreshBtn
                @click="planHandoffHandleRefreshPrice"
                :title="$t('plan.plan_grid01.tooltip.refresh_symbol_market_data')"
              />
            </div>
            <TradePairSymbolInput
              :symbol="symbol"
              :suggested-symbol="suggestedSymbol"
              :quote-currency="quoteCurrency"
              :separator="bracketMarketType === 'SPOT' ? '/' : '-'"
              @update:symbol="emit('update:symbol', $event)"
              @update:quoteCurrency="emit('update:quoteCurrency', $event)"
              @tab-complete="planHandoffHandleSymbolTabComplete"
              @enter="planHandoffHandleSymbolTabComplete"
              @toggle-quote="emit('toggleQuote')"
            />
          </template>
        </div>

        <div class="col-right">
          <div class="order-mode-label-row">
            <label>{{ $t('plan.plan_handoff.text.order_mode') }}</label>
            <BaseAmountTemporaryUnlockButton
              :show="!planHandoffIsBracketPm && orderMode === 'BY_BASE' && action === 'OPEN'"
            />
          </div>
          <div class="segmented-control">
            <input
              autocomplete="off"
              type="radio"
              id="ho_m_quote"
              value="BY_QUOTE"
              v-model="orderMode"
            /><label for="ho_m_quote">{{ $t('plan.plan_handoff.text.by_amount_u') }}</label>
            <input
              autocomplete="off"
              type="radio"
              id="ho_m_base"
              value="BY_BASE"
              v-model="orderMode"
            /><label for="ho_m_base">{{
              planHandoffIsBracketPm
                ? $t('ui.app.text.prediction_markets_order_mode_by_shares')
                : $t('plan.plan_handoff.text.by_currency_amount')
            }}</label>
          </div>
        </div>
      </div>

      <div class="strat-form-row handoff-bracket-row">
        <div class="col-left">
          <div class="split-row">
            <div class="split-item">
              <label>{{ $t('plan.plan_handoff.text.take_profit_ratio') }}</label>
              <div class="input-wrapper callback-wrapper">
                <input
                  autocomplete="off"
                  v-number-input
                  min="0"
                  type="number"
                  step="0.01"
                  v-model="tpRatio"
                  class="no-border padding-left"
                />
                <span class="suffix-percent">%</span>
                <div class="joined-btns-col">
                  <button class="jb-btn-v plus" @click="planHandoffChangeRatio('tp', 0.01)">
                    +
                  </button>
                  <button class="jb-btn-v minus" @click="planHandoffChangeRatio('tp', -0.01)">
                    -
                  </button>
                </div>
              </div>
            </div>
            <div class="split-item">
              <label>{{ $t('plan.plan_handoff.text.stop_loss_ratio') }}</label>
              <div class="input-wrapper callback-wrapper">
                <input
                  autocomplete="off"
                  v-number-input
                  min="0"
                  type="number"
                  step="0.01"
                  v-model="slRatio"
                  class="no-border padding-left"
                />
                <span class="suffix-percent">%</span>
                <div class="joined-btns-col">
                  <button class="jb-btn-v plus" @click="planHandoffChangeRatio('sl', 0.01)">
                    +
                  </button>
                  <button class="jb-btn-v minus" @click="planHandoffChangeRatio('sl', -0.01)">
                    -
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
        <div class="col-right">
          <div class="header-row">
            <div v-if="action === 'CLOSE'" class="slider-fill-container">
              <AmountSlider v-model="sliderVal" @change="planHandoffHandleSliderChange" />
            </div>
            <label v-else>{{
              orderMode === 'BY_QUOTE'
                ? $t('plan.plan_handoff.text.first_order_amount_u')
                : planHandoffIsBracketPm
                  ? $t('ui.app.text.prediction_markets_amount_shares_label')
                  : $t('plan.plan_handoff.text.first_order_quantity')
            }}</label>
          </div>
          <div class="input-wrapper">
            <OkxMarginModeButton />
            <input
              autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="totalAmount"
              placeholder="0.00"
              class="no-border"
            />
          </div>
        </div>
      </div>

      <div class="strat-form-row handoff-bracket-row align-top" style="margin-bottom: 0">
        <div class="col-left">
          <div class="handoff-stats-bar">
            <div class="pnl-text green text-left pre-wrap">{{ estimatedTpInfo }}</div>
            <div class="rr-box">
              <div class="rr-label">{{ $t('plan.plan_handoff.text.profit_loss_ratio') }}</div>
              <div class="rr-val">{{ rrRatioValue }}</div>
            </div>
            <div class="pnl-text red text-right pre-wrap">{{ estimatedSlInfo }}</div>
          </div>
        </div>
        <div class="col-right">
          <GuardedActionButton
            :button-class="['action-btn', 'execute-btn-strip', computedButtonClass]"
            :disabled="planHandoffSubmitDisabled"
            :disabled-reason="planHandoffSubmitBlockedReason"
            @click="planHandoffHandleExecute"
          >
            {{
              handoffType === 'BRACKET' && !planHandoffIsBracketPm && hyperliquidSubmitBlocked
                ? $t('ui.app.text.hyperliquid_trade_pair_confirm_first')
                : isSubmitting
                  ? $t('plan.plan_handoff.text.is_submitting')
                  : $t('plan.plan_handoff.text.generate_strategy_cards')
            }}
          </GuardedActionButton>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped src="@/assets/styles/plan.css"></style>
<style scoped>
@import '@/components/strategies/predictionMarket/pm-strategy.css';
.align-top {
  align-items: flex-start !important;
}
.segmented-control label {
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  text-align: center;
  margin: 0;
  height: 100%;
  width: 100%;
}

.plan-wrapper {
  display: flex;
  flex-direction: column;
  position: relative;
}
.abs-help-container {
  z-index: 60;
}
.handoff-prereq-row {
  /* 你可以只改这组变量，单独调 Handoff 第一行虚线框边距 */
  --ho-row-padding: 6px;
  --ho-row-margin-left: -6px;
  --ho-row-width: calc(100% + 12px);
  --ho-dashed-top: -2px;
  --ho-dashed-right: -2px;
  --ho-dashed-bottom: -2px;
  --ho-dashed-left: -2px;

  padding: var(--ho-row-padding);
  margin-left: var(--ho-row-margin-left);
  margin-bottom: 9.5px;
  width: var(--ho-row-width);
  z-index: 1;
}
.handoff-prereq-row .dashed-outline {
  top: var(--ho-dashed-top);
  right: var(--ho-dashed-right);
  bottom: var(--ho-dashed-bottom);
  left: var(--ho-dashed-left);
  z-index: 0;
}
.handoff-bracket-row {
  margin-bottom: 20px;
}
.handoff-bracket-row.align-top {
  margin-top: -6px;
}
.handoff-locked-relay-row {
  margin-top: 0;
}
.handoff-custom-submit-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  margin-bottom: 0;
}
.handoff-custom-submit-row > .col-right {
  grid-column: 2;
}
.label-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 6px;
  position: relative;
  height: 18px;
}
.label-row label {
  margin-bottom: 0;
}
.market-rule-inline-hint {
  margin-left: 8px;
  margin-right: 20px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.header-row {
  height: 18px;
  margin-bottom: 4px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
}
.header-row label {
  margin-bottom: 0;
}
.slider-fill-container {
  flex: 1;
  height: 100%;
  display: flex;
  align-items: center;
}
.handoff-stats-bar {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-top: 0;
  width: 100%;
  padding-top: 4px;
}
.pnl-text {
  font-size: 10px;
  white-space: pre-wrap;
  font-weight: 500;
  line-height: 1.3;
  flex: 1;
}
.pnl-text.green {
  color: var(--accent-green);
}
.pnl-text.red {
  color: var(--accent-red);
}
.text-left {
  text-align: left;
  margin-left: 2px;
}
.text-right {
  text-align: right;
  margin-right: 2px;
}
.rr-box {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  padding: 2px 5px;
  background-color: var(--bg-input);
  margin: 0 4px;
  flex-shrink: 0;
}
.rr-label {
  font-size: 9px;
  color: var(--text-tertiary);
  margin-bottom: 0.5px;
  line-height: 1.2;
}
.rr-val {
  font-size: 10px;
  font-weight: normal;
  color: var(--text-secondary);
  line-height: 1.2;
  font-family: monospace;
}
.execute-btn-strip {
  height: 39px !important;
  margin-top: 0;
}
.direction-control input[value='LONG']:checked + label {
  background-color: var(--accent-green) !important;
  color: white !important;
  box-shadow: none;
}
.direction-control input[value='SHORT']:checked + label {
  background-color: var(--accent-red) !important;
  color: white !important;
  box-shadow: none;
}
.market-type-control label {
  font-size: 11px;
}
.callback-wrapper {
  padding-right: 0;
}
.padding-left {
  padding-left: 12px;
}
.pm-trigger-input-wrapper .real-input {
  padding-right: 22px;
}
.pm-price-suffix-inline {
  position: absolute;
  top: 50%;
  right: 8px;
  width: auto;
  padding-left: 2px;
  margin: 0;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  line-height: 1;
  color: var(--text-secondary);
  background: transparent;
  transform: translateY(-50%);
  pointer-events: none;
  z-index: 3;
}

.joined-btns-col {
  display: flex;
  flex-direction: column;
  height: 100%;
  width: 20px;
  border-left: 1px solid var(--border-color);
}
.jb-btn-v {
  flex: 1;
  width: 100%;
  border: none;
  background: transparent;
  color: var(--text-primary);
  font-weight: bold;
  cursor: pointer;
  font-size: 10px;
  transition: background 0.2s;
}
.jb-btn-v:hover {
  background-color: var(--bg-segment-active);
  color: var(--accent-gold);
}
.jb-btn-v.plus {
  border-bottom: 1px solid var(--border-color);
}
.custom-select-wrapper {
  height: 40px;
  width: 100%;
}
.split-row {
  display: flex;
  gap: 8px;
  width: 100%;
  align-items: flex-end;
}
.special-row-gap {
  gap: 26px;
}
.separator {
  margin: 0 8px;
  font-weight: bold;
  color: var(--text-secondary);
  flex-shrink: 0;
  z-index: 2;
}
.flex-7 {
  flex: 7;
  min-width: 0;
}
.flex-13 {
  flex: 13;
  min-width: 0;
}
.form-sub-col {
  display: flex;
  flex-direction: column;
}
.normal-btn {
  height: 40px;
  margin-top: 0;
}
.tight-label-row {
  margin-bottom: 4px !important;
}
</style>
