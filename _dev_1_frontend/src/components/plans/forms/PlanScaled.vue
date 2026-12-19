<!-- src/components/plans/PlanScaled.vue -->
<script setup>
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import PriceRangeDirectionGlyph from '@/components/shared/PriceRangeDirectionGlyph.vue'
import { provideOkxMarginMode } from '@/composables/market/useOkxMarginMode'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { createTradePairConfigBindings } from '@/composables/user/tradePairConfigBindings'
import { tGlobal } from '@/i18n'
import { ref, computed, onMounted, watch } from 'vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import { useScaledAllocation } from '@/composables/plan/useScaledAllocation'
import { resolveMarketRuleExchangeId } from '@/composables/market/marketRuleConstraints'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import { useToast } from '@/composables/shared/useToast'
import { useBaseData } from '@/composables/app/useBaseData'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import {
  alertSubmitBlockReason,
  isTradePairCompleteForConvenientQuoteMode,
} from '@/utils/submitValidation'
import {
  isPredictionMarketAccountId,
  isPredictionMarketCapableAccountId,
} from '@/composables/predictionMarkets/predictionMarketAccount'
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
  parsePmCentsNumber,
  resolvePmProviderAccountMismatchReason,
  usePredictionMarketIdentifierState,
  usePredictionMarketPositionShares,
} from '@/components/strategies/predictionMarket/pmShared'
import {
  SCALED_SEGMENT_PARAM_MODE,
  SCALED_SMART_ALGORITHM,
  normalizeScaledFuturesAction,
  normalizeScaledMarketType,
  normalizeScaledSegmentMode,
  resolveScaledSmartRuleProfile,
} from '@/composables/plan/scaledSmartRuleProfile'

const props = defineProps({
  symbol: String,
  marketType: { type: String, default: '' },
  suggestedSymbol: String,
  quoteCurrency: String,
  selectedAccount: String,
  hyperliquidDexType: { type: String, default: '' },
  isSubmitting: Boolean,
  hyperliquidSubmitBlocked: { type: Boolean, default: false },
  stepSize: { type: [Number, String], default: 0 },
  minNotional: { type: [Number, String], default: 0 },
  minSize: { type: [Number, String], default: 0 },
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

const { estimateTotalValue, generateScaledSlots, resolveSmartSlotCount } = useScaledAllocation()
const { addToast } = useToast()
const { convenientQuoteUnitEnabled } = useBaseData()
const { predictionMarketEnabled } = usePredictionMarketPreferences()

const planScaledFormatRuleValue = (value, digits = null) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0) return '--'
  const text =
    Number.isInteger(digits) && digits >= 0
      ? numeric.toFixed(digits)
      : formatPlainNumberText(value)
  return formatPlainNumberText(text)
    .replace(/(\.\d*?[1-9])0+$/, '$1')
    .replace(/\.0+$/, '')
}

const minPrice = ref('')
const maxPrice = ref('')
const triggerPrice = ref('')
const planScaledPmTriggerPriceText = ref('')
const triggerCondition = ref('>=')
const orderMode = ref('BY_QUOTE')
const totalAmount = ref('')
const orderCount = ref(5)
const isSmartPartition = ref(false)
const distMode = ref('FIXED')
const isPriceRangeDescending = ref(false)
const segmentParamMode = ref(
  String(localStorage.getItem('scaled_segment_param_mode') || 'GENERIC_TRIGGER')
    .trim()
    .toUpperCase(),
)

const SCALED_SMART_PARTITION_STORAGE_KEY = 'scaled_is_smart_partition'
const SCALED_MARKET_TYPE_STORAGE_KEY = 'scaled_market_type'
const SCALED_FUTURES_ACTION_STORAGE_KEY = 'scaled_futures_action'
const PLAN_SCALED_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY = 'plan_scaled_pm_trigger_price_type'
const PLAN_SCALED_HL_PM_STEP_SIZE = 1
const PLAN_SCALED_HL_PM_MIN_NOTIONAL = 10

const selectedFuturesAction = ref(
  normalizeScaledFuturesAction(
    typeof window !== 'undefined'
      ? localStorage.getItem(SCALED_FUTURES_ACTION_STORAGE_KEY)
      : 'OPEN',
  ),
)

const SCALED_DIST_MODES = Object.freeze(['FIXED', 'ASC', 'DESC', 'RND'])
const planScaledNormalizeDistMode = (raw) => {
  const v = String(raw || '')
    .trim()
    .toUpperCase()
  return SCALED_DIST_MODES.includes(v) ? v : 'FIXED'
}

const planScaledCanUsePredictionMarketForSegment = (mode) =>
  normalizeScaledSegmentMode(mode) !== SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE

const planScaledNormalizeMarketTypeForSegment = (marketType, mode = segmentParamMode.value) => {
  const normalized = normalizeScaledMarketType(marketType)
  if (
    normalized === 'PM' &&
    (!predictionMarketEnabled.value || !planScaledCanUsePredictionMarketForSegment(mode))
  ) {
    return 'FUTURES'
  }
  return normalized
}

const selectedMarketType = ref(
  planScaledNormalizeMarketTypeForSegment(
    props.marketType || localStorage.getItem(SCALED_MARKET_TYPE_STORAGE_KEY) || 'FUTURES',
  ),
)

const planScaledPmForm = ref({
  eventIdentifier: '',
  identifierMode: 'URL',
  outcomeSide: '',
})
const planScaledReadStoredPmTriggerPriceType = () => {
  const saved =
    typeof window !== 'undefined'
      ? localStorage.getItem(PLAN_SCALED_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY)
      : ''
  return normalizePmActivationPriceType(saved)
}
const planScaledPmTriggerPriceType = ref(planScaledReadStoredPmTriggerPriceType())
const {
  parsedTitle: planScaledPmParsedTitle,
  selectedOption: planScaledPmSelectedOption,
  pickerResetKey: planScaledPmIdentifierPickerResetKey,
  executionTokenId: planScaledPmExecutionTokenId,
  outcomeLabels: planScaledPmOutcomeLabels,
  handleIdentifierParsed: planScaledHandlePmIdentifierParsedBase,
  handleIdentifierSelected: planScaledHandlePmIdentifierSelectedBase,
  handleIdentifierCleared: planScaledHandlePmIdentifierClearedBase,
} = usePredictionMarketIdentifierState()

const planScaledFormatPmTriggerPriceInputText = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0 || numeric >= 1) return ''
  return formatPmOptionalPriceText(value)
}

const planScaledSyncPmTriggerPriceInputText = (isPredictionMarket) => {
  if (!isPredictionMarket) return
  const nextText = planScaledFormatPmTriggerPriceInputText(triggerPrice.value)
  planScaledPmTriggerPriceText.value = nextText
  if (!nextText) triggerPrice.value = ''
}

const planScaledSetPmTriggerPriceText = (nextText) => {
  planScaledPmTriggerPriceText.value = nextText
  triggerPrice.value = convertPmCentsTextToPrice(nextText)
}

const planScaledHandleTriggerPriceInput = (event) => {
  const rawValue = event?.target?.value ?? ''
  if (!planScaledIsPredictionMarket.value) {
    triggerPrice.value = rawValue
    return
  }
  const nextText = normalizePmCentsInputText(rawValue)
  if (event?.target && event.target.value !== nextText) event.target.value = nextText
  planScaledSetPmTriggerPriceText(nextText)
}

const planScaledNormalizeTriggerPriceBlur = (event) => {
  if (!planScaledIsPredictionMarket.value) return
  const nextText = normalizePmCentsBlurText(
    event?.target?.value ?? planScaledPmTriggerPriceText.value,
  )
  if (event?.target && event.target.value !== nextText) event.target.value = nextText
  planScaledSetPmTriggerPriceText(nextText)
}

const planScaledPmTriggerPriceTypeLabel = computed(() =>
  getPmActivationPriceTypeLabel(planScaledPmTriggerPriceType.value),
)

const planScaledTogglePmTriggerPriceType = () => {
  if (!planScaledIsPredictionMarket.value) return
  const normalized = normalizePmActivationPriceType(planScaledPmTriggerPriceType.value)
  planScaledPmTriggerPriceType.value = normalized === 'MID' ? 'LAST' : 'MID'
}

const planScaledApplyCopiedPlan = (payload) => {
  if (!payload || payload.type !== 'plan_both_Scaled' || !payload.params) return
  const params = payload.params
  const nextSegmentParamMode = normalizeScaledSegmentMode(params.segmentParamMode ?? segmentParamMode.value)
  const nextMarketType = planScaledNormalizeMarketTypeForSegment(
    params.marketType || params.market_type || selectedMarketType.value,
    nextSegmentParamMode,
  )
  const nextPmProviderId =
    nextMarketType === 'PM'
      ? normalizePredictionMarketProviderId(
          params.provider_id ||
            params.providerId ||
            params.exchange ||
            String(props.selectedAccount || '').split('/')[0],
        )
      : ''
  const shouldFormatPmPriceRange =
    nextMarketType === 'PM' &&
    nextSegmentParamMode !== SCALED_SEGMENT_PARAM_MODE.BE_ROI &&
    nextSegmentParamMode !== SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET
  minPrice.value =
    params.minPrice === undefined || params.minPrice === null
      ? minPrice.value
      : shouldFormatPmPriceRange
        ? formatPmPriceText(params.minPrice)
        : params.minPrice
  maxPrice.value =
    params.maxPrice === undefined || params.maxPrice === null
      ? maxPrice.value
      : shouldFormatPmPriceRange
        ? formatPmPriceText(params.maxPrice)
        : params.maxPrice
  triggerPrice.value = params.triggerPrice ?? triggerPrice.value
  triggerCondition.value = String(params.triggerCondition || triggerCondition.value).trim() || triggerCondition.value
  const presetPmTriggerPriceType =
    params.pmTriggerPriceType ??
    params.pm_trigger_price_type ??
    params.triggerPriceType ??
    params.trigger_price_type
  if (presetPmTriggerPriceType !== undefined && presetPmTriggerPriceType !== null) {
    planScaledPmTriggerPriceType.value = normalizePmActivationPriceType(presetPmTriggerPriceType)
  }
  orderMode.value = String(params.orderMode || orderMode.value).trim() || orderMode.value
  totalAmount.value = params.totalAmount ?? totalAmount.value
  orderCount.value = Number(params.orderCount ?? orderCount.value)
  isSmartPartition.value =
    nextMarketType === 'PM' && nextPmProviderId !== 'hyperliquid'
      ? false
      : params.isSmartPartition === true
  distMode.value = planScaledNormalizeDistMode(params.distMode ?? distMode.value)
  isPriceRangeDescending.value = String(params.priceOrder || '').trim().toUpperCase() === 'DESC'
  segmentParamMode.value = nextSegmentParamMode
  selectedMarketType.value = nextMarketType
  planScaledSyncPmTriggerPriceInputText(nextMarketType === 'PM')
  applyPmIdentifierPreset({
    presetParams: params,
    formRef: planScaledPmForm,
    selectedOptionRef: planScaledPmSelectedOption,
    parsedTitleRef: planScaledPmParsedTitle,
  })
  if (params.futuresAction || params.action) {
    selectedFuturesAction.value = normalizeScaledFuturesAction(params.futuresAction || params.action)
  }
}

watch(
  () => [props.copiedPlanVersion, props.copiedPlan],
  ([, payload]) => {
    planScaledApplyCopiedPlan(payload)
  },
  { deep: true, immediate: true },
)

const planScaledCanUsePredictionMarket = computed(() =>
  planScaledCanUsePredictionMarketForSegment(segmentParamMode.value),
)
const planScaledCanShowPredictionMarketOption = computed(
  () => predictionMarketEnabled.value && planScaledCanUsePredictionMarket.value,
)
const effectiveMarketType = computed(() =>
  planScaledNormalizeMarketTypeForSegment(selectedMarketType.value),
)
const planScaledIsPredictionMarket = computed(() => effectiveMarketType.value === 'PM')
const planScaledEffectiveQuoteCurrency = computed(() =>
  planScaledIsPredictionMarket.value ? 'USDC' : props.quoteCurrency,
)

watch(
  [planScaledIsPredictionMarket, planScaledPmTriggerPriceType],
  ([isPm, priceType]) => {
    const normalized = normalizePmActivationPriceType(priceType)
    if (planScaledPmTriggerPriceType.value !== normalized) {
      planScaledPmTriggerPriceType.value = normalized
      return
    }
    if (!isPm || typeof window === 'undefined') return
    localStorage.setItem(PLAN_SCALED_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY, normalized)
  },
  { immediate: true },
)

const planScaledPmIdentifierHeadingText = computed(
  () => planScaledPmParsedTitle.value || tGlobal('ui.app.text.prediction_markets_identifier_label'),
)
const planScaledPmIdentifierPlaceholder = computed(() =>
  tGlobal('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id'),
)
const planScaledPmSelectedOutcomeSide = computed(() => {
  const selected = planScaledPmSelectedOption.value
  if (selected) return Number(selected?.outcome_index ?? 0) === 1 ? 'NO' : 'YES'
  const formSide = String(planScaledPmForm.value.outcomeSide || '').trim().toUpperCase()
  return formSide === 'NO' ? 'NO' : formSide === 'YES' ? 'YES' : ''
})
const planScaledPmSelectedOutcomeLabel = computed(() =>
  String(
    planScaledPmSelectedOption.value?.outcome_label_display ||
      planScaledPmSelectedOption.value?.outcome_label_raw ||
      planScaledPmSelectedOutcomeSide.value ||
      '',
  ).trim(),
)
const planScaledPmSelectedMarketLabel = computed(() =>
  String(
    planScaledPmSelectedOption.value?.market_label_display ||
      planScaledPmSelectedOption.value?.market_question ||
      '',
  ).trim(),
)
const planScaledPmProviderId = computed(() =>
  normalizePredictionMarketProviderId(
    planScaledPmSelectedOption.value?.provider_id ||
      planScaledPmSelectedOption.value?.providerId ||
      planScaledPmSelectedOption.value?.exchange ||
      planScaledPmForm.value.providerId ||
      planScaledPmForm.value.provider_id ||
      String(props.selectedAccount || '').split('/')[0],
  ),
)
const planScaledIsHyperliquidPm = computed(
  () => planScaledIsPredictionMarket.value && planScaledPmProviderId.value === 'hyperliquid',
)
const planScaledPmAutoAliasMarketLabel = computed(() =>
  String(
    planScaledPmSelectedOption.value?.market_alias_label ||
      planScaledPmSelectedOption.value?.marketAliasLabel ||
      planScaledPmSelectedOption.value?.market_option_label ||
      planScaledPmSelectedOption.value?.marketOptionLabel ||
      planScaledPmSelectedOption.value?.market_group_title ||
      planScaledPmSelectedOption.value?.marketGroupTitle ||
      planScaledPmSelectedMarketLabel.value ||
      '',
  ).trim(),
)
const {
  positionLoading: planScaledPmPositionLoading,
  loadPositionShares: planScaledLoadPmPositionShares,
} = usePredictionMarketPositionShares({
  selectedAccountRef: computed(() => props.selectedAccount),
  tokenIdRef: planScaledPmExecutionTokenId,
  enabledRef: planScaledIsPredictionMarket,
  debugLabel: 'PM-SCALED',
})

const planScaledRefreshPmPositionShares = () => {
  void planScaledLoadPmPositionShares({ refresh: true })
}

const planScaledHandlePmIdentifierParsed = (payload) => {
  planScaledHandlePmIdentifierParsedBase(payload, planScaledPmForm)
}

const planScaledHandlePmIdentifierSelected = (option) => {
  planScaledHandlePmIdentifierSelectedBase(option, planScaledPmForm)
}

const planScaledHandlePmIdentifierCleared = () => {
  planScaledHandlePmIdentifierClearedBase(planScaledPmForm)
}

const planScaledPmBlockedReason = computed(() => {
  const isPmAccount = isPredictionMarketAccountId(props.selectedAccount)
  const isPmCapableAccount = isPredictionMarketCapableAccountId(props.selectedAccount)
  if (effectiveMarketType.value === 'PM') {
    if (!isPmCapableAccount) return tGlobal('ui.app.text.prediction_markets_switch_to_pm_account_first')
    return resolvePmProviderAccountMismatchReason({
      form: planScaledPmForm.value,
      selectedOption: planScaledPmSelectedOption.value,
      selectedAccount: props.selectedAccount,
    })
  }
  return isPmAccount ? tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first') : ''
})

const planScaledExchangeId = computed(() => resolveMarketRuleExchangeId(props.selectedAccount))

const planScaledSmartRuleProfile = computed(() =>
  resolveScaledSmartRuleProfile({
    exchangeId: planScaledExchangeId.value,
    marketType: effectiveMarketType.value,
    futuresAction: selectedFuturesAction.value,
    segmentParamMode: segmentParamMode.value,
    predictionMarketProviderId: planScaledIsPredictionMarket.value ? planScaledPmProviderId.value : '',
  }),
)

const planScaledShowFuturesActionControl = computed(
  () => planScaledSmartRuleProfile.value.showFuturesActionControl,
)

const planScaledFuturesActionLocked = computed(
  () => planScaledSmartRuleProfile.value.lockFuturesAction,
)

const planScaledEffectiveStepSize = computed(() =>
  planScaledIsHyperliquidPm.value ? PLAN_SCALED_HL_PM_STEP_SIZE : parseFloat(props.stepSize) || 0,
)
const planScaledEffectiveMinNotional = computed(() =>
  planScaledIsHyperliquidPm.value
    ? PLAN_SCALED_HL_PM_MIN_NOTIONAL
    : parseFloat(props.minNotional) || 0,
)
const planScaledEffectiveMinSize = computed(() => parseFloat(props.minSize) || 0)

const planScaledMarketRuleHint = computed(() => {
  const profile = planScaledSmartRuleProfile.value
  if (!profile.supported) return ''

  const stepText = planScaledFormatRuleValue(planScaledEffectiveStepSize.value)
  const baseSymbol = String(props.symbol || '').trim().toUpperCase() || '--'
  if (profile.algorithm === SCALED_SMART_ALGORITHM.C_MIN_SIZE_PLUS_STEP) {
    const minSizeText = planScaledFormatRuleValue(planScaledEffectiveMinSize.value)
    if (stepText === '--' && minSizeText === '--') return ''
    if (minSizeText === '--') return `Step: ${stepText} ${baseSymbol}`
    if (stepText === '--') return `MinSize: ${minSizeText} ${baseSymbol}`
    return `MinSize: ${minSizeText} ${baseSymbol}   Step: ${stepText} ${baseSymbol}`
  }

  const minNotionalText = planScaledFormatRuleValue(planScaledEffectiveMinNotional.value, 2)
  if (profile.algorithm === SCALED_SMART_ALGORITHM.B_STEP_ONLY) {
    return stepText === '--' ? '' : `Step: ${stepText} ${baseSymbol}`
  }
  if (stepText === '--' && minNotionalText === '--') return ''
  if (minNotionalText === '--') return `Step: ${stepText} ${baseSymbol}`
  if (stepText === '--') return `MinNotional: ${minNotionalText} U`
  return `MinNotional: ${minNotionalText} U   Step: ${stepText} ${baseSymbol}`
})

const planScaledBuildTradePairControlPayload = (scene = POSITION_SCENE_KEYS.MANUAL_REFRESH) => ({
  autoComplete: false,
  fetchMarketRules: effectiveMarketType.value !== 'PM',
  marketType: effectiveMarketType.value,
  scene,
})

const planScaledHandleSymbolTabComplete = () => {
  emit('handleTabComplete', {
    ...planScaledBuildTradePairControlPayload(POSITION_SCENE_KEYS.TAB_COMPLETE),
    autoComplete: true,
  })
}

const segmentParamOptions = [
  { value: SCALED_SEGMENT_PARAM_MODE.GENERIC_TRIGGER, label: tGlobal('plan.plan_scaled.label.universal_price_trigger') },
  { value: SCALED_SEGMENT_PARAM_MODE.LIMIT_PRICE, label: tGlobal('plan.plan_scaled.label.exclusive_ordinary_limit_price') },
  { value: SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE, label: tGlobal('plan.plan_scaled.label.exclusive_cond_order_limit_price') },
  { value: SCALED_SEGMENT_PARAM_MODE.BE_ROI, label: tGlobal('plan.plan_scaled.label.exclusive_capital_loss') },
  { value: SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET, label: tGlobal('plan.plan_scaled.label.dedicated_needle_pick_up_list') },
]

const isSmartPartitionAllowed = computed(
  () => planScaledSmartRuleProfile.value.supported,
)

const distTooltipKeys = computed(() => {
  if (!isSmartPartition.value) {
    return {
      fixedTitle: 'plan.plan_scaled.text.funds_evenly_distributed',
      fixedDesc: 'plan.plan_scaled.text.positions_allocated_same_amount_funds',
      fixedExampleHead: 'plan.plan_scaled.text.example_total_planned_cost_10000u_divided_5_warehouses',
      fixedExampleRows: [
        'plan.plan_scaled.text.price_1500_allocation_quota_2000_00_u',
        'plan.plan_scaled.text.price_1625_allocation_quota_2000_00_u',
        'plan.plan_scaled.text.price_1750_allocation_quota_2000_00_u',
        'plan.plan_scaled.text.price_1875_allocation_quota_2000_00_u',
        'plan.plan_scaled.text.price_2000_allocation_quota_2000_00_u',
      ],
      ascTitle: 'plan.plan_scaled.text.funds_ascending_order_price',
      ascDesc: 'plan.plan_scaled.text.higher_price_funds_allocated_increasing_weight',
      ascExampleRows: [
        'plan.plan_scaled.text.price_1500_allocation_quota_666_67_u',
        'plan.plan_scaled.text.price_1625_allocation_quota_1333_33_u',
        'plan.plan_scaled.text.price_1750_allocation_quota_2000_00_u',
        'plan.plan_scaled.text.price_1875_allocation_quota_2666_67_u',
        'plan.plan_scaled.text.price_2000_allocation_quota_3333_33_u',
      ],
      descTitle: 'plan.plan_scaled.text.funds_descending_order_price',
      descDesc: 'plan.plan_scaled.text.lower_price_funds_allocated_decreasing_weight',
      descExampleRows: [
        'plan.plan_scaled.text.price_1500_allocation_quota_3333_33_u',
        'plan.plan_scaled.text.price_1625_allocation_quota_2666_67_u',
        'plan.plan_scaled.text.price_1750_allocation_quota_2000_00_u',
        'plan.plan_scaled.text.price_1875_allocation_quota_1333_33_u',
        'plan.plan_scaled.text.price_2000_allocation_quota_666_67_u',
      ],
      rndTitle: 'plan.plan_scaled.text.funds_fluctuate_randomly',
      rndDesc:
        'plan.plan_scaled.text.allocation_amount_position_fluctuates_randomly_5_based_average_value_simulating_uncertainty_manual_order_placement',
      rndExampleHead: 'plan.plan_scaled.text.example_total_planned_cost_10000u_divided_5_warehouses',
      rndExampleRows: [
        'plan.plan_scaled.text.average_2000u',
        'plan.plan_scaled.text.actual_allocation_randomly_generated_between_1900u_2100u',
      ],
    }
  }

  return {
    fixedTitle: 'plan.plan_scaled.text.quantity_evenly_distributed',
    fixedDesc: 'plan.plan_scaled.text.positions_allocated_same_quantity',
    fixedExampleHead: 'plan.plan_scaled.text.smart_quantity_example_header',
    fixedExampleRows: [
      'plan.plan_scaled.text.smart_quantity_fixed_row_1',
      'plan.plan_scaled.text.smart_quantity_fixed_row_2',
      'plan.plan_scaled.text.smart_quantity_fixed_row_3',
    ],
    ascTitle: 'plan.plan_scaled.text.quantity_ascending_order_price',
    ascDesc: 'plan.plan_scaled.text.higher_price_quantity_allocated_more',
    ascExampleRows: [
      'plan.plan_scaled.text.smart_quantity_asc_row_1',
      'plan.plan_scaled.text.smart_quantity_asc_row_2',
      'plan.plan_scaled.text.smart_quantity_asc_row_3',
    ],
    descTitle: 'plan.plan_scaled.text.quantity_descending_order_price',
    descDesc: 'plan.plan_scaled.text.lower_price_quantity_allocated_more',
    descExampleRows: [
      'plan.plan_scaled.text.smart_quantity_desc_row_1',
      'plan.plan_scaled.text.smart_quantity_desc_row_2',
      'plan.plan_scaled.text.smart_quantity_desc_row_3',
    ],
    rndTitle: 'plan.plan_scaled.text.quantity_random_reshuffle',
    rndDesc: 'plan.plan_scaled.text.quantity_random_reshuffle_desc',
    rndExampleHead: 'plan.plan_scaled.text.smart_quantity_example_header',
    rndExampleRows: [
      'plan.plan_scaled.text.smart_quantity_random_row_1',
      'plan.plan_scaled.text.smart_quantity_random_row_2',
      'plan.plan_scaled.text.smart_quantity_random_row_3',
    ],
  }
})

const planScaledCreateRangeCacheEntry = () => ({ minPrice: '', maxPrice: '' })

const segmentRangeCache = ref({
  [SCALED_SEGMENT_PARAM_MODE.GENERIC_TRIGGER]: planScaledCreateRangeCacheEntry(),
  [SCALED_SEGMENT_PARAM_MODE.LIMIT_PRICE]: planScaledCreateRangeCacheEntry(),
  [SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE]: planScaledCreateRangeCacheEntry(),
  [SCALED_SEGMENT_PARAM_MODE.BE_ROI]: planScaledCreateRangeCacheEntry(),
  [SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET]: planScaledCreateRangeCacheEntry(),
})

const isSwitchingSegmentRange = ref(false)

const planScaledSaveRangeForMode = (mode) => {
  const normalized = normalizeScaledSegmentMode(mode)
  segmentRangeCache.value[normalized] = {
    minPrice: minPrice.value ?? '',
    maxPrice: maxPrice.value ?? '',
  }
}

const planScaledRestoreRangeForMode = (mode) => {
  const normalized = normalizeScaledSegmentMode(mode)
  const cached = segmentRangeCache.value[normalized] || planScaledCreateRangeCacheEntry()
  isSwitchingSegmentRange.value = true
  minPrice.value = cached.minPrice ?? ''
  maxPrice.value = cached.maxPrice ?? ''
  isSwitchingSegmentRange.value = false
}

const isPercentRangeMode = computed(
  () =>
    segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.BE_ROI ||
    segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET,
)
const planScaledUsePmCentPriceInputs = computed(
  () => planScaledIsPredictionMarket.value && !isPercentRangeMode.value,
)

const planScaledParseRangeNumber = (value) => {
  if (!planScaledUsePmCentPriceInputs.value) {
    const parsed = Number.parseFloat(value)
    return Number.isFinite(parsed) ? parsed : null
  }
  return parsePmCentsNumber(value)
}

const planScaledNormalizeRangePayloadValue = (value) => {
  if (!planScaledUsePmCentPriceInputs.value) return value
  return convertPmCentsTextToPrice(value)
}

const planScaledSyncPmRangePriceInput = (side, event, nextValue) => {
  const input = event?.target
  if (input && input.value !== nextValue) {
    input.value = nextValue
  }
  if (side === 'left') leftPriceProxy.value = nextValue
  else rightPriceProxy.value = nextValue
}

const planScaledHandleRangeInput = (side, event) => {
  const rawValue = event?.target?.value ?? ''
  if (planScaledUsePmCentPriceInputs.value) {
    planScaledSyncPmRangePriceInput(side, event, normalizePmCentsInputText(rawValue))
    return
  }
  if (side === 'left') leftPriceProxy.value = rawValue
  else rightPriceProxy.value = rawValue
}

const planScaledHandleRangeBlur = (side, event) => {
  if (!planScaledUsePmCentPriceInputs.value) return
  const currentValue = side === 'left' ? leftPriceProxy.value : rightPriceProxy.value
  planScaledSyncPmRangePriceInput(
    side,
    event,
    normalizePmCentsBlurText(event?.target?.value ?? currentValue),
  )
}

const rangeSectionLabel = computed(() => {
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.LIMIT_PRICE) return tGlobal('plan.plan_scaled.text.exchange_limit_price_pending_order_range')
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE) return tGlobal('plan.plan_scaled.text.cond_order_limit_price_range')
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.BE_ROI) return tGlobal('plan.plan_scaled.text.capital_guaranteed_activation_ratio_range')
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET) return tGlobal('plan.plan_scaled.text.pin_offset_ratio_interval')
  return tGlobal('plan.plan_scaled.text.price_range')
})

const rangeLowerLabel = computed(() => {
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.LIMIT_PRICE) return tGlobal('plan.plan_scaled.text.minimum_pending_order_price')
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE) return tGlobal('plan.plan_scaled.text.minimum_cond_order_limit_price')
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.BE_ROI) return tGlobal('plan.plan_scaled.text.minimum_capital_preservation_ratio')
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET) return tGlobal('plan.plan_scaled.text.minimum_pin_ratio')
  return tGlobal('plan.plan_scaled.text.lowest_price')
})

const rangeUpperLabel = computed(() => {
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.LIMIT_PRICE) return tGlobal('plan.plan_scaled.text.maximum_pending_order_price')
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE) return tGlobal('plan.plan_scaled.text.maximum_cond_order_limit_price')
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.BE_ROI) return tGlobal('plan.plan_scaled.text.maximum_capital_preservation_ratio')
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET) return tGlobal('plan.plan_scaled.text.maximum_pin_ratio')
  return tGlobal('plan.plan_scaled.text.highest_price')
})

const leftPriceProxy = computed({
  get: () => (isPriceRangeDescending.value ? maxPrice.value : minPrice.value),
  set: (val) => {
    if (isPriceRangeDescending.value) maxPrice.value = val
    else minPrice.value = val
  },
})

const rightPriceProxy = computed({
  get: () => (isPriceRangeDescending.value ? minPrice.value : maxPrice.value),
  set: (val) => {
    if (isPriceRangeDescending.value) minPrice.value = val
    else maxPrice.value = val
  },
})

const leftPricePlaceholder = computed(() =>
  isPriceRangeDescending.value ? rangeUpperLabel.value : rangeLowerLabel.value,
)
const rightPricePlaceholder = computed(() =>
  isPriceRangeDescending.value ? rangeLowerLabel.value : rangeUpperLabel.value,
)
const rangeIconFrameStroke = 'rgba(150, 162, 182, 0.52)'
const rangeIconArrowIdleStroke = 'rgba(150, 162, 182, 0.62)'
const rangeIconArrowActiveStroke = 'var(--text-primary)'
const leftArrowStroke = computed(() =>
  isPriceRangeDescending.value ? rangeIconArrowIdleStroke : rangeIconArrowActiveStroke,
)
const rightArrowStroke = computed(() =>
  isPriceRangeDescending.value ? rangeIconArrowActiveStroke : rangeIconArrowIdleStroke,
)
const rangeOrderTooltipDesc = computed(() =>
  isPriceRangeDescending.value
    ? tGlobal('plan.plan_scaled.tooltip.currently_high_left_low_right_card_slot_parameter_values_high_low_click_switch_touch')
    : tGlobal('plan.plan_scaled.tooltip.currently_left_low_right_high_card_slot_parameter_value_low_high_click_switch_bottom'),
)

const isPriceRangeError = computed(() => {
  if (minPrice.value && maxPrice.value) {
    const min = planScaledParseRangeNumber(minPrice.value)
    const max = planScaledParseRangeNumber(maxPrice.value)
    if (min === null || max === null) return false
    return min >= max
  }
  return false
})

const estimatedValueText = computed(() => {
  if (orderMode.value === 'BY_BASE' && minPrice.value && maxPrice.value && totalAmount.value) {
    const min = planScaledNormalizeRangePayloadValue(minPrice.value)
    const max = planScaledNormalizeRangePayloadValue(maxPrice.value)
    const val = estimateTotalValue(min, max, totalAmount.value)
    if (val > 0) return `≈ ${val.toFixed(1)} ${planScaledEffectiveQuoteCurrency.value}`
  }
  return ' '
})

const planScaledNormalizedSymbol = computed(() =>
  String(props.symbol || '')
    .trim()
    .toUpperCase(),
)
const planScaledTradePairComplete = computed(() =>
  planScaledIsPredictionMarket.value ||
  isTradePairCompleteForConvenientQuoteMode({
    convenientQuoteUnitEnabled: convenientQuoteUnitEnabled.value,
    symbol: planScaledNormalizedSymbol.value,
    quoteCurrency: props.quoteCurrency,
  }),
)
const planScaledHasRequiredMarket = computed(() =>
  planScaledIsPredictionMarket.value
    ? Boolean(String(planScaledPmExecutionTokenId.value || '').trim())
    : planScaledTradePairComplete.value,
)

const planScaledHasMarketRules = computed(() => {
  const profile = planScaledSmartRuleProfile.value
  if (!profile.supported) return false
  if (profile.algorithm === SCALED_SMART_ALGORITHM.B_STEP_ONLY) {
    return planScaledEffectiveStepSize.value > 0
  }
  if (profile.algorithm === SCALED_SMART_ALGORITHM.C_MIN_SIZE_PLUS_STEP) {
    return planScaledEffectiveStepSize.value > 0 && planScaledEffectiveMinSize.value > 0
  }
  return planScaledEffectiveStepSize.value > 0 && planScaledEffectiveMinNotional.value > 0
})

const planScaledTotalAmountValue = computed(() => {
  const numeric = Number.parseFloat(totalAmount.value)
  return Number.isFinite(numeric) ? numeric : 0
})

const planScaledHasValidRange = computed(() => {
  if (isPriceRangeError.value) return false
  const min = planScaledParseRangeNumber(minPrice.value)
  const max = planScaledParseRangeNumber(maxPrice.value)
  return min !== null && max !== null && min > 0 && max > 0 && min < max
})

const planScaledHasPreviewInputs = computed(() => {
  if (!planScaledHasRequiredMarket.value) return false
  if (!(planScaledTotalAmountValue.value > 0)) return false
  return planScaledHasValidRange.value
})

const planScaledShowBaseAmountUnlock = computed(() => {
  if (orderMode.value !== 'BY_BASE') return false
  if (effectiveMarketType.value !== 'FUTURES') return false
  if (segmentParamMode.value === SCALED_SEGMENT_PARAM_MODE.BE_ROI) return false
  if (
    planScaledShowFuturesActionControl.value &&
    normalizeScaledFuturesAction(selectedFuturesAction.value) === 'CLOSE'
  ) {
    return false
  }
  return true
})

const planScaledSmartRules = computed(() => ({
  exchangeId: planScaledExchangeId.value,
  marketType: effectiveMarketType.value,
  futuresAction: selectedFuturesAction.value,
  action: selectedFuturesAction.value,
  segmentParamMode: segmentParamMode.value,
  predictionMarketProviderId: planScaledIsPredictionMarket.value ? planScaledPmProviderId.value : '',
  stepSize: planScaledEffectiveStepSize.value,
  minNotional: planScaledEffectiveMinNotional.value,
  minSize: planScaledEffectiveMinSize.value,
  minQty: 0,
}))

const planScaledSmartPreviewCount = ref(0)

const planScaledRefreshSmartPreview = () => {
  if (!isSmartPartition.value || !isSmartPartitionAllowed.value) {
    planScaledSmartPreviewCount.value = 0
    return
  }
  if (!planScaledHasMarketRules.value || !planScaledHasPreviewInputs.value) {
    planScaledSmartPreviewCount.value = 0
    return
  }

  planScaledSmartPreviewCount.value = resolveSmartSlotCount({
    minPrice: minPrice.value,
    maxPrice: maxPrice.value,
    totalAmount: totalAmount.value,
    distMode: distMode.value,
    orderMode: orderMode.value,
    smartRules: planScaledSmartRules.value,
    fallbackCount: Math.max(1, Number(orderCount.value) || 0),
  })
}

const planScaledSmartCountDisplayText = computed(() => {
  if (!isSmartPartition.value) return ''
  if (!planScaledHasMarketRules.value) {
    return tGlobal('plan.plan_scaled.placeholder.auto_waiting_market_rules')
  }
  if (!planScaledHasPreviewInputs.value) {
    return tGlobal('plan.plan_scaled.placeholder.auto_max_value')
  }
  if (planScaledSmartPreviewCount.value > 0) {
    return tGlobal('plan.plan_scaled.placeholder.auto_max_value_param0_slots', {
      p0: planScaledSmartPreviewCount.value,
    })
  }
  return tGlobal('plan.plan_scaled.placeholder.auto_cannot_allocate')
})

const planScaledCanGenerate = computed(() => {
  if (planScaledPmBlockedReason.value) return false
  if (!planScaledIsPredictionMarket.value && props.hyperliquidSubmitBlocked) return false
  if (props.isSubmitting) return false
  if (!planScaledHasRequiredMarket.value) return false
  if (!planScaledHasPreviewInputs.value) return false
  if (isSmartPartition.value) {
    if (!planScaledHasMarketRules.value) return false
    return planScaledSmartPreviewCount.value > 0
  }
  return Number(orderCount.value) > 0
})

const planScaledGenerateButtonTitle = computed(() => {
  if (planScaledPmBlockedReason.value) return planScaledPmBlockedReason.value
  if (!planScaledIsPredictionMarket.value && props.hyperliquidSubmitBlocked) {
    return tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
  }
  if (!planScaledHasRequiredMarket.value) {
    return planScaledIsPredictionMarket.value
      ? tGlobal('ui.app.text.prediction_markets_choose_specific_market_first')
      : tGlobal('plan.plan_grid01.tooltip.need_symbol')
  }
  if (!planScaledHasPreviewInputs.value) {
    if (isPriceRangeError.value) return tGlobal('plan.plan_scaled.dialog.error_lowest_price_highest_price')
    if (!(planScaledTotalAmountValue.value > 0)) {
      return tGlobal('plan.plan_scaled.dialog.enter_investment_amount_slash_quantity')
    }
    return tGlobal('plan.plan_grid01.tooltip.need_valid_range')
  }
  if (isSmartPartition.value && !planScaledHasMarketRules.value) {
    return tGlobal('plan.plan_grid01.tooltip.fetching_symbol_market_data')
  }
  if (!isSmartPartition.value && Number(orderCount.value) <= 0) {
    return tGlobal('plan.plan_scaled.dialog.enter_valid_position_quantity')
  }
  if (isSmartPartition.value && planScaledSmartPreviewCount.value <= 0) {
    return tGlobal('plan.plan_scaled.dialog.smart_partition_cannot_allocate_under_exchange_rules')
  }
  return tGlobal('plan.plan_scaled.text.generate_strategy_cards')
})

const planScaledGenerateButtonText = computed(() => {
  if (!planScaledIsPredictionMarket.value && props.hyperliquidSubmitBlocked) {
    return tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
  }
  if (props.isSubmitting) {
    return tGlobal('plan.plan_scaled.text.is_submitting')
  }
  if (
    isSmartPartition.value &&
    planScaledHasRequiredMarket.value &&
    planScaledHasValidRange.value &&
    !planScaledHasMarketRules.value
  ) {
    return tGlobal('plan.plan_grid01.tooltip.fetching_symbol_market_data')
  }
  return tGlobal('plan.plan_scaled.text.generate_strategy_cards')
})

const planScaledHandleMarketTypeChange = (marketType) => {
  selectedMarketType.value = planScaledNormalizeMarketTypeForSegment(marketType)
}

watch(
  selectedFuturesAction,
  (newVal) => {
    const normalized = normalizeScaledFuturesAction(newVal)
    if (newVal !== normalized) {
      selectedFuturesAction.value = normalized
      return
    }
    if (typeof window === 'undefined') return
    localStorage.setItem(SCALED_FUTURES_ACTION_STORAGE_KEY, normalized)
  },
  { immediate: true },
)

watch(
  planScaledSmartRuleProfile,
  (profile) => {
    if (
      profile?.lockFuturesAction &&
      profile?.forcedFuturesAction &&
      selectedFuturesAction.value !== profile.forcedFuturesAction
    ) {
      selectedFuturesAction.value = profile.forcedFuturesAction
    }
  },
  { immediate: true },
)

const planScaledToggleSmartPartition = () => {
  if (!isSmartPartitionAllowed.value) return
  isSmartPartition.value = !isSmartPartition.value
}

const planScaledHandleExecute = async () => {
  if (!planScaledCanGenerate.value) {
    alertSubmitBlockReason(planScaledGenerateButtonTitle.value)
    return
  }

  const normalizedSymbol = planScaledNormalizedSymbol.value
  const pmTokenId = String(planScaledPmExecutionTokenId.value || '').trim()

  //  空值校验
  if (planScaledIsPredictionMarket.value && !pmTokenId) {
    return alert(tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'))
  }
  if (!planScaledIsPredictionMarket.value && !planScaledTradePairComplete.value) {
    return alert(tGlobal('plan.plan_handoff.dialog.select_slash_enter_trading_pair'))
  }
  if (!minPrice.value || !maxPrice.value) {
    return alert(tGlobal('plan.plan_scaled.dialog.enter_complete_price_range_lowest_highest_price'))
  }
  if (!isSmartPartition.value && (!orderCount.value || Number(orderCount.value) <= 0)) {
    return alert(tGlobal('plan.plan_scaled.dialog.enter_valid_position_quantity'))
  }

  // 原有的逻辑校验
  if (isPriceRangeError.value) return alert(tGlobal('plan.plan_scaled.dialog.error_lowest_price_highest_price'))
  if (!(planScaledTotalAmountValue.value > 0)) {
    return alert(tGlobal('plan.plan_scaled.dialog.enter_investment_amount_slash_quantity'))
  }

  if (isSmartPartition.value && !planScaledHasMarketRules.value) {
    return alert(tGlobal('plan.plan_scaled.dialog.smart_partition_rule_not_ready'))
  }

  const planScaledPayloadMinPrice = planScaledNormalizeRangePayloadValue(minPrice.value)
  const planScaledPayloadMaxPrice = planScaledNormalizeRangePayloadValue(maxPrice.value)
  const planScaledPmSubmitIdentifier = normalizePmIdentifierSubmitPayload(planScaledPmForm.value.eventIdentifier)
  const planScaledDisplaySymbol = planScaledIsPredictionMarket.value
    ? pmTokenId
    : `${normalizedSymbol}/${props.quoteCurrency}`
  const planScaledConfirmSymbol = planScaledIsPredictionMarket.value
    ? planScaledPmSelectedMarketLabel.value || pmTokenId
    : planScaledDisplaySymbol
  const planData = {
    type: 'plan_both_Scaled',
    symbol: planScaledDisplaySymbol,
    quoteCurrency: planScaledEffectiveQuoteCurrency.value,
    quote_currency: planScaledEffectiveQuoteCurrency.value,
    marketType: effectiveMarketType.value,
    market_type: effectiveMarketType.value,
    minPrice: planScaledPayloadMinPrice,
    maxPrice: planScaledPayloadMaxPrice,
    priceOrder: isPriceRangeDescending.value ? 'DESC' : 'ASC',
    triggerPrice: triggerPrice.value,
    triggerCondition: triggerCondition.value,
    orderMode: orderMode.value,
    totalAmount: totalAmount.value,
    orderCount: isSmartPartition.value
      ? Math.max(0, planScaledSmartPreviewCount.value)
      : Math.max(1, Math.floor(Number(orderCount.value) || 0)),
    isSmartPartition: isSmartPartition.value,
    distMode: distMode.value,
    segmentParamMode: segmentParamMode.value,
  }
  if (planScaledIsPredictionMarket.value) {
    const planScaledPmSubmitFields = buildPmIdentifierSubmitFields({
      form: planScaledPmForm.value,
      selectedOption: planScaledPmSelectedOption.value,
      tokenId: pmTokenId,
      selectedAccount: props.selectedAccount,
    })
    const eventIdentifier = String(planScaledPmForm.value.eventIdentifier || '').trim()
    planData.exchange = planScaledPmProviderId.value
    planData.providerId = planScaledPmProviderId.value
    planData.provider_id = planScaledPmProviderId.value
    planData.symbol = pmTokenId
    planData.selectedTokenId = pmTokenId
    planData.selected_token_id = pmTokenId
    planData.tokenId = pmTokenId
    planData.token_id = pmTokenId
    planData.rawAssetId = planScaledPmSelectedOption.value?.raw_asset_id || undefined
    planData.raw_asset_id = planScaledPmSelectedOption.value?.raw_asset_id || undefined
    planData.eventIdentifier = planScaledPmSubmitIdentifier.normalizedInput
    planData.event_identifier = planScaledPmSubmitIdentifier.normalizedInput
    planData.originalEventIdentifier = eventIdentifier
    planData.original_event_identifier = eventIdentifier
    planData.identifierMode = planScaledPmSubmitIdentifier.identifierMode || planScaledPmForm.value.identifierMode
    planData.identifier_mode = planScaledPmSubmitIdentifier.identifierMode || planScaledPmForm.value.identifierMode
    planData.outcomeSide = planScaledPmSelectedOutcomeSide.value
    planData.outcome_side = planScaledPmSelectedOutcomeSide.value
    planData.outcome_label_display = planScaledPmSelectedOutcomeLabel.value
    planData.outcome_label_raw = planScaledPmSelectedOutcomeSide.value
    planData.outcome_labels = {
      yes: planScaledPmOutcomeLabels.value.left,
      no: planScaledPmOutcomeLabels.value.right,
    }
    planData.event_title = planScaledPmParsedTitle.value
    planData.market_label_display = planScaledPmSelectedMarketLabel.value
    planData.market_option_label = String(planScaledPmSelectedOption.value?.market_option_label || '').trim()
    planData.marketOptionLabel = String(planScaledPmSelectedOption.value?.marketOptionLabel || planScaledPmSelectedOption.value?.market_option_label || '').trim()
    planData.market_group_label = String(planScaledPmSelectedOption.value?.market_group_label || '').trim()
    planData.marketGroupLabel = String(planScaledPmSelectedOption.value?.marketGroupLabel || planScaledPmSelectedOption.value?.market_group_label || '').trim()
    planData.market_alias_label = planScaledPmAutoAliasMarketLabel.value
    planData.marketAliasLabel = planScaledPmAutoAliasMarketLabel.value
    planData.market_question = String(planScaledPmSelectedOption.value?.market_question || '').trim()
    planData.market_slug = String(planScaledPmSelectedOption.value?.market_slug || '').trim()
    Object.assign(
      planData,
      buildPmActivationPriceTypePayload(planScaledPmTriggerPriceType.value),
    )
    Object.assign(planData, planScaledPmSubmitFields)
    planData.symbol = planScaledPmSubmitFields.selectedTokenId || pmTokenId
  }
  if (planScaledShowFuturesActionControl.value) {
    planData.futuresAction = selectedFuturesAction.value
    planData.action = selectedFuturesAction.value
  }

  if (!planData.isSmartPartition && planData.orderCount <= 0) {
    return alert(tGlobal('plan.plan_scaled.dialog.enter_valid_position_quantity'))
  }

  const smartRules = planScaledSmartRules.value
  if (planData.isSmartPartition && planData.orderCount <= 0) {
    return alert(tGlobal('plan.plan_scaled.dialog.smart_partition_cannot_allocate_under_exchange_rules'))
  }

  const scaledSlotGenOptions = ['RND', 'ASC', 'DESC'].includes(planData.distMode)
    ? { extraPrecisionDigits: 2 }
    : undefined
  let slots = generateScaledSlots({
    minPrice: planData.minPrice,
    maxPrice: planData.maxPrice,
    count: planData.isSmartPartition ? Math.max(1, planData.orderCount) : planData.orderCount,
    totalAmount: planData.totalAmount,
    distMode: planData.distMode,
    orderMode: planData.orderMode,
    isSmartPartition: planData.isSmartPartition,
    smartRules,
    options: scaledSlotGenOptions,
  })

  if (!Array.isArray(slots) || slots.length === 0) {
    if (planData.isSmartPartition) {
      return alert(tGlobal('plan.plan_scaled.dialog.smart_partition_cannot_allocate_under_exchange_rules'))
    }
    return alert(tGlobal('plan.plan_scaled.dialog.enter_valid_position_quantity'))
  }

  planData.orderCount = slots.length

  const planScaledFormatAutoSlotParam = (value, mode) => {
    const n = Number(value)
    if (!Number.isFinite(n)) return value
    const normalizedMode = String(mode || '')
      .trim()
      .toUpperCase()
    if (
      normalizedMode === SCALED_SEGMENT_PARAM_MODE.BE_ROI ||
      normalizedMode === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET
    ) {
      return Number.parseFloat(n.toFixed(2))
    }
    return Number.parseFloat(n.toPrecision(6))
  }

  const planScaledFormatAutoSlotQuota = (value, mode) => {
    if (String(mode || '').trim().toUpperCase() !== 'BY_QUOTE') return value
    const n = Number(value)
    if (!Number.isFinite(n)) return value
    const roundedUp = Math.ceil((n - 1e-12) * 100) / 100
    return Number.parseFloat(roundedUp.toFixed(2))
  }

  slots = slots.map((slot) => ({
    ...slot,
    price: planScaledFormatAutoSlotParam(slot.price, planData.segmentParamMode),
    quota: planScaledFormatAutoSlotQuota(slot.quota, planData.orderMode),
  }))

  if (isPriceRangeDescending.value) {
    slots = [...slots].reverse().map((slot, idx) => ({ ...slot, index: idx + 1 }))
  }
  const confirmMessage =
    tGlobal('plan.plan_scaled.text.confirm_message') +
    tGlobal('plan.plan_scaled.text.plan_scaled_order_scaled') +
    tGlobal('plan.plan_scaled.text.currency_param0', { p0: planScaledConfirmSymbol || tGlobal('plan.plan_scaled.text.not_specified') }) +
    tGlobal('plan.plan_scaled.text.total_amount_param0', { p0: planData.totalAmount }) +
    tGlobal('plan.plan_scaled.text.number_pens_param0_pens', { p0: planData.orderCount }) +
    tGlobal('plan.plan_scaled.text.sure_want_create_plan')
  emit('execute-plan', {
    type: planData.type,
    params: { ...planData, ...okxMargin.payload() },
    slots,
    confirmMessage,
  })

  addToast({
    preference: 'scaled_generated',
    title: tGlobal('plan.plan_scaled.tooltip.plan_generated'),
    message:
      tGlobal('plan.plan_scaled.tooltip.message'),
    type: 'success',
    duration: 1000,
  })
}

const planScaledToggleTrigger = () => {
  triggerCondition.value = triggerCondition.value === '>=' ? '<=' : '>='
}

const planScaledToggleRangeOrder = () => {
  // 仅在“最低价 >= 最高价”时交换底层值，点击后输入框视觉不跳位且能立即恢复合法区间。
  if (isPriceRangeError.value) {
    const prevMin = minPrice.value
    minPrice.value = maxPrice.value
    maxPrice.value = prevMin
  }
  isPriceRangeDescending.value = !isPriceRangeDescending.value
}

//  持久化
onMounted(() => {
  const savedCount = localStorage.getItem('scaled_order_count')
  if (savedCount) orderCount.value = parseInt(savedCount)
  const savedRangeOrder = localStorage.getItem('scaled_range_order')
  if (savedRangeOrder) isPriceRangeDescending.value = savedRangeOrder === 'DESC'
  const savedDistMode = localStorage.getItem('scaled_dist_mode')
  if (savedDistMode) distMode.value = planScaledNormalizeDistMode(savedDistMode)
  const savedSmartPartition = localStorage.getItem(SCALED_SMART_PARTITION_STORAGE_KEY)
  if (savedSmartPartition === 'true') {
    isSmartPartition.value = true
  } else if (savedSmartPartition === 'false') {
    isSmartPartition.value = false
  }
  if (!isSmartPartitionAllowed.value) isSmartPartition.value = false
})

watch(orderCount, (val) => {
  if (val) localStorage.setItem('scaled_order_count', val)
})

watch(isPriceRangeDescending, (val) => {
  localStorage.setItem('scaled_range_order', val ? 'DESC' : 'ASC')
})

watch(distMode, (val) => {
  const normalized = planScaledNormalizeDistMode(val)
  if (normalized !== val) {
    distMode.value = normalized
    return
  }
  localStorage.setItem('scaled_dist_mode', normalized)
})

watch(isSmartPartition, (val) => {
  localStorage.setItem(SCALED_SMART_PARTITION_STORAGE_KEY, val ? 'true' : 'false')
})

watch(selectedMarketType, (val) => {
  const normalized = planScaledNormalizeMarketTypeForSegment(val)
  if (normalized !== val) {
    selectedMarketType.value = normalized
    return
  }
  localStorage.setItem(SCALED_MARKET_TYPE_STORAGE_KEY, normalized)
})

watch(
  () => props.marketType,
  (val) => {
    const raw = String(val || '').trim()
    if (!raw) return
    const normalized = planScaledNormalizeMarketTypeForSegment(raw)
    if (normalized !== selectedMarketType.value) {
      selectedMarketType.value = normalized
    }
  },
  { immediate: true },
)

watch(
  effectiveMarketType,
  (val) => {
    emit('update:marketType', normalizeScaledMarketType(val))
  },
  { immediate: true },
)

watch(
  effectiveMarketType,
  (nextValue, prevValue) => {
    if (!prevValue || nextValue === prevValue) return
    if (nextValue === 'PM') {
      planScaledSyncPmTriggerPriceInputText(true)
    } else {
      planScaledPmTriggerPriceText.value = ''
    }
    emit('refreshSymbolData', planScaledBuildTradePairControlPayload(POSITION_SCENE_KEYS.MARKET_TYPE_SWITCH))
  },
)

watch(
  [() => props.hyperliquidSubmitBlocked, () => props.hyperliquidDexType],
  ([blocked, dexType], [prevBlocked, prevDexType]) => {
    const nextDexType = String(dexType || '').trim().toLowerCase()
    if (blocked || !nextDexType) return
    const becameConfirmed = Boolean(prevBlocked) && !blocked
    const changedConfirmedDex =
      !blocked && String(prevDexType || '').trim().toLowerCase() !== nextDexType
    if (!becameConfirmed && !changedConfirmedDex) return
    emit('refreshSymbolData', planScaledBuildTradePairControlPayload(POSITION_SCENE_KEYS.HL_CONFIRM_SUBNET))
  },
)

watch(isSmartPartitionAllowed, (allowed) => {
  if (!allowed && isSmartPartition.value) {
    isSmartPartition.value = false
  }
})

watch(
  [
    isSmartPartition,
    isSmartPartitionAllowed,
    planScaledSmartRules,
    () => props.symbol,
    minPrice,
    maxPrice,
    totalAmount,
    distMode,
    orderMode,
    orderCount,
  ],
  () => {
    planScaledRefreshSmartPreview()
  },
  { immediate: true },
)

watch([minPrice, maxPrice], () => {
  if (isSwitchingSegmentRange.value) return
  planScaledSaveRangeForMode(segmentParamMode.value)
})

watch(segmentParamMode, (val, oldVal) => {
  const normalized = normalizeScaledSegmentMode(val)
  if (normalized !== val) {
    segmentParamMode.value = normalized
    return
  }

  const prev = normalizeScaledSegmentMode(oldVal)
  if (prev === normalized) return

  planScaledSaveRangeForMode(prev)
  planScaledRestoreRangeForMode(normalized)

  const normalizedMarketType = planScaledNormalizeMarketTypeForSegment(
    selectedMarketType.value,
    normalized,
  )
  if (normalizedMarketType !== selectedMarketType.value) {
    selectedMarketType.value = normalizedMarketType
  }

  if (!isSmartPartitionAllowed.value) {
    isSmartPartition.value = false
  }
})

usePageConfigMemory('plan:SCALED', {
  'SCALED.segmentParamMode': segmentParamMode,
  'marketType': { source: selectedMarketType, allowed: ['FUTURES', 'SPOT', 'PM'] },
  'futuresAction': { source: selectedFuturesAction, allowed: ['OPEN', 'CLOSE'] },
  'SCALED.minPrice': minPrice,
  'SCALED.maxPrice': maxPrice,
  'triggerPrice': triggerPrice,
  'triggerCondition': { source: triggerCondition, allowed: ['>=', '<='] },
  'orderMode': { source: orderMode, allowed: ['BY_QUOTE', 'BY_BASE'], defaultValue: 'BY_QUOTE' },
  'orderAmount': totalAmount,
  'orderCount': orderCount,
  'SCALED.isSmartPartition': isSmartPartition,
  'SCALED.distMode': distMode,
  'SCALED.isPriceRangeDescending': isPriceRangeDescending,
  'pmTriggerPriceType': planScaledPmTriggerPriceType,
  ...createTradePairConfigBindings(
    computed({ get: () => props.symbol ?? '', set: (value) => emit('update:symbol', value) }),
    computed({ get: () => props.quoteCurrency ?? '', set: (value) => emit('update:quoteCurrency', value) }),
    { available: () => selectedMarketType.value !== 'PM' },
  ),
}, { enabled: () => !props.copiedPlan })
const okxMargin = provideOkxMarginMode(props, { marketType: () => effectiveMarketType.value })
</script>

<template>
  <div class="plan-wrapper" :class="{ 'prediction-market-strategy': planScaledIsPredictionMarket }">
    <!-- 新增：右上角说明图标 -->
    <div class="abs-help-container">
      <InfoIcon :title="$t('plan.plan_scaled.tooltip.scaled_orders')" align="right" width="400px">
        <div class="tt-desc">
          <b>{{ $t('plan.plan_scaled.text.core_logic') }}</b
          >{{ $t('plan.plan_scaled.text.multiple_sub_task_cards_automatically_generated_specified_price_range_task_independently_configured_executed_achieve') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_scaled.text.price_range_allocation') }}</b>
          <br />{{ $t('plan.plan_scaled.text.prices_evenly_distributed_range_example_5_orders_range_50000_55000') }} <br />{{ $t('plan.plan_scaled.text.order_1_50000_order_2_51250_order_3_52500_order_4_53750_order_5') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_scaled.text.fund_allocation_model') }}</b>
          <br />• <b>{{ $t('plan.plan_scaled.text.fixed') }}</b>{{ $t('plan.plan_scaled.text.order_amount_equal') }} {{ $t('plan.plan_scaled.text.smart_partition_brief_fixed') }}<br />• <b>{{ $t('plan.plan_scaled.text.increment') }}</b>{{ $t('plan.plan_scaled.text.higher_price_greater_amount') }} {{ $t('plan.plan_scaled.text.smart_partition_brief_asc') }}<br />•
          <b>{{ $t('plan.plan_scaled.text.decreasing') }}</b>{{ $t('plan.plan_scaled.text.lower_price_greater_amount') }} {{ $t('plan.plan_scaled.text.smart_partition_brief_desc') }}<br />• <b>{{ $t('plan.plan_scaled.text.random') }}</b>{{ $t('plan.plan_scaled.text.amount_randomly_allocated_amount_allocated_per_position_fluctuates_5') }} {{ $t('plan.plan_scaled.text.smart_partition_brief_random') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_scaled.text.segment_parameter_type') }}</b>
          <br />• <b>{{ $t('plan.plan_scaled.text.universal_price_trigger') }}</b>{{ $t('plan.plan_scaled.text.range_price_mapped_subtask_price_trigger_optional') }} <br />•
          <b>{{ $t('plan.plan_scaled.text.exclusive_ordinary_limit_price') }}</b>{{ $t('plan.plan_scaled.text.only_normal_price_limit_selected_subtask_range_price_mapped_exchange_pending_order_price') }} <br />•
          <b>{{ $t('plan.plan_scaled.text.exclusive_cond_order_limit_price') }}</b>{{ $t('plan.plan_scaled.text.only_cond_selected_subtask_range_price_mapped_cond_limit_price') }} <br />•
          <b>{{ $t('plan.plan_scaled.text.exclusive_capital_loss') }}</b>{{ $t('plan.plan_scaled.text.only_breakeven_optional_subtask_range_price_mapped_price_better_cost') }} <br />•
          <b>{{ $t('plan.plan_scaled.text.dedicated_pick_up_order') }}</b>{{ $t('plan.plan_scaled.text.only_pin_receiving_order_optional_subtask_range_price_mapped_pin_receiving_offset_ratio') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_scaled.text.quick_operation_skills_one_click_copy') }}</b>
          <br />{{ $t('plan.plan_scaled.text.pending_allocation_stage_configuring_certain_position_example_position_1_clicking_lock') }}<b>{{ $t('plan.plan_scaled.text.double_click') }}</b>{{ $t('plan.plan_scaled.text.copy_button_upper_right_corner_card') }} <br />1. <b>{{ $t('plan.plan_scaled.text.full_clone') }}</b>{{ $t('plan.plan_scaled.text.subtasks_position_1_such_twap_chase_copied_subsequent_unlocked_positions') }} <br />2.
          <b>{{ $t('plan.plan_scaled.text.fund_adaptive') }}</b>{{ $t('plan.plan_scaled.text.amount_subtask_based_total_quota_target_slot') }}<b>{{ $t('plan.plan_scaled.text.proportional_scaling') }}</b>。 <br /><i
            >{{ $t('plan.plan_scaled.text.example') }}</i
          >
          {{ $t('plan.plan_scaled.text.position_1_quota_1000u_including_600u_task_1a_accounting_60_300u_task_1b_accounting') }}
          <br />{{ $t('plan.plan_scaled.text.copied_warehouse_2_quota_200u_amounts_two_new_tasks_generated_automatically_adjusted_120u_still') }}
        </div>

        <div class="tt-item" style="margin-top: 8px">
          <b>{{ $t('plan.plan_scaled.text.extremely_flexible') }}</b>
          <br />{{ $t('plan.plan_scaled.text.not_use_replication_also_configure_completely_different_strategy_types_parameters_slot_implement_complex_segmented') }}
        </div>
      </InfoIcon>
    </div>

    <div class="strat-form-row">
      <div class="col-left">
        <label>{{ $t('plan.plan_scaled.text.piece_parameter_type') }}</label>
        <div class="custom-select-wrapper">
          <CustomSelect
            v-model="segmentParamMode"
            :options="segmentParamOptions"
            storageKey="scaled_segment_param_mode"
          />
        </div>
      </div>
      <div class="col-right">
        <template v-if="planScaledShowFuturesActionControl">
          <div class="split-row scaled-top-right-split">
            <div class="split-item scaled-top-right-split-item">
              <label>{{ $t('plan.plan_scaled.text.market_type') }}</label>
              <div class="segmented-control market-type-control" style="width: 100%">
                <input
                  autocomplete="off"
                  type="radio"
                  id="scaled_mt_futures"
                  value="FUTURES"
                  :checked="effectiveMarketType === 'FUTURES'"
                  @change="planScaledHandleMarketTypeChange('FUTURES')"
                />
                <label for="scaled_mt_futures">{{ $t('plan.plan_scaled.text.futures_goods') }}</label>
                <input
                  autocomplete="off"
                  type="radio"
                  id="scaled_mt_spot"
                  value="SPOT"
                  :checked="effectiveMarketType === 'SPOT'"
                  @change="planScaledHandleMarketTypeChange('SPOT')"
                />
                <label for="scaled_mt_spot">{{ $t('plan.plan_scaled.text.spot_goods') }}</label>
                <input
                  v-if="planScaledCanShowPredictionMarketOption"
                  autocomplete="off"
                  type="radio"
                  id="scaled_mt_pm"
                  value="PM"
                  :checked="effectiveMarketType === 'PM'"
                  @change="planScaledHandleMarketTypeChange('PM')"
                />
                <label v-if="planScaledCanShowPredictionMarketOption" for="scaled_mt_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
              </div>
            </div>
            <div class="split-item scaled-top-right-split-item">
              <label>{{ $t('plan.plan_scaled.text.position') }}</label>
              <div class="segmented-control" style="width: 100%">
                <input
                  autocomplete="off"
                  type="radio"
                  id="scaled_action_open"
                  value="OPEN"
                  :checked="selectedFuturesAction === 'OPEN'"
                  @change="selectedFuturesAction = 'OPEN'"
                  :disabled="planScaledFuturesActionLocked"
                />
                <label for="scaled_action_open">{{ $t('plan.plan_scaled.text.open_a_position') }}</label>
                <input
                  autocomplete="off"
                  type="radio"
                  id="scaled_action_close"
                  value="CLOSE"
                  :checked="selectedFuturesAction === 'CLOSE'"
                  @change="selectedFuturesAction = 'CLOSE'"
                  :disabled="planScaledFuturesActionLocked"
                />
                <label for="scaled_action_close">{{ $t('plan.plan_scaled.text.close_position') }}</label>
              </div>
            </div>
          </div>
        </template>
        <template v-else>
          <label>{{ $t('plan.plan_scaled.text.market_type') }}</label>
          <div class="segmented-control market-type-control" style="width: 100%">
            <input
              autocomplete="off"
              type="radio"
              id="scaled_mt_futures"
              value="FUTURES"
              :checked="effectiveMarketType === 'FUTURES'"
              @change="planScaledHandleMarketTypeChange('FUTURES')"
            />
            <label for="scaled_mt_futures">{{ $t('plan.plan_scaled.text.futures_goods') }}</label>
            <input
              autocomplete="off"
              type="radio"
              id="scaled_mt_spot"
              value="SPOT"
              :checked="effectiveMarketType === 'SPOT'"
              @change="planScaledHandleMarketTypeChange('SPOT')"
            />
            <label for="scaled_mt_spot">{{ $t('plan.plan_scaled.text.spot_goods') }}</label>
            <input
              v-if="planScaledCanShowPredictionMarketOption"
              autocomplete="off"
              type="radio"
              id="scaled_mt_pm"
              value="PM"
              :checked="effectiveMarketType === 'PM'"
              @change="planScaledHandleMarketTypeChange('PM')"
            />
            <label v-if="planScaledCanShowPredictionMarketOption" for="scaled_mt_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
          </div>
        </template>
      </div>
    </div>

    <div class="strat-form-row range-order-row">
      <div class="col-left">
        <PredictionMarketIdentifierPicker
          v-if="planScaledIsPredictionMarket"
          :key="planScaledPmIdentifierPickerResetKey"
          v-model="planScaledPmForm.eventIdentifier"
          :heading-text="planScaledPmIdentifierHeadingText"
          :placeholder="planScaledPmIdentifierPlaceholder"
          :confirmed-option="planScaledPmSelectedOption"
          :selected-account="selectedAccount"
          @parsed="planScaledHandlePmIdentifierParsed"
          @selected="planScaledHandlePmIdentifierSelected"
          @cleared="planScaledHandlePmIdentifierCleared"
          @parse-error="(message) => alert(String(message || ''))"
        >
          <template #label-actions>
            <RefreshBtn
              inline
              :loading="planScaledPmPositionLoading"
              @click="planScaledRefreshPmPositionShares"
              :title="$t('strategy.strategy_limit.tooltip.refresh_position_price')"
            />
            <InfoIcon width="264px" align="right">
              <div class="tt-desc" style="white-space: pre-line">
                {{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}
              </div>
            </InfoIcon>
          </template>
        </PredictionMarketIdentifierPicker>
        <template v-else>
          <div class="label-row">
            <label>{{ $t('plan.plan_scaled.text.trading_pair') }}</label>
            <span v-if="planScaledMarketRuleHint" class="input-hint-text market-rule-inline-hint">{{ planScaledMarketRuleHint }}</span>
            <RefreshBtn
              @click="emit('refreshSymbolData', planScaledBuildTradePairControlPayload(POSITION_SCENE_KEYS.MANUAL_REFRESH))"
              :title="$t('plan.plan_grid01.tooltip.refresh_symbol_market_data')"
            />
          </div>
          <TradePairSymbolInput
            :symbol="symbol"
            :suggested-symbol="suggestedSymbol"
            :quote-currency="quoteCurrency"
            :separator="effectiveMarketType === 'SPOT' ? '/' : '-'"
            @update:symbol="emit('update:symbol', $event)"
            @update:quoteCurrency="emit('update:quoteCurrency', $event)"
            @tab-complete="planScaledHandleSymbolTabComplete"
            @toggle-quote="emit('toggleQuote')"
          />
        </template>
      </div>
      <div class="col-right">
        <label>{{ $t('plan.plan_scaled.text.price_trigger_optional') }}</label>
        <div class="split-row">
          <button class="condition-btn" @click="planScaledToggleTrigger">
            {{ triggerCondition === '>=' ? '≥' : '≤' }}
          </button>
          <div
            class="input-wrapper compact-wrapper"
            :class="{ 'smart-input-wrapper pm-trigger-input-wrapper': planScaledIsPredictionMarket }"
            style="flex: 1"
          >
            <input autocomplete="off"
              v-number-input
              :min="planScaledIsPredictionMarket ? undefined : 0"
              :type="planScaledIsPredictionMarket ? 'text' : 'number'"
              :inputmode="planScaledIsPredictionMarket ? 'decimal' : undefined"
              :value="planScaledIsPredictionMarket ? planScaledPmTriggerPriceText : triggerPrice"
              @input="planScaledHandleTriggerPriceInput"
              @blur="planScaledNormalizeTriggerPriceBlur"
              :placeholder="$t('plan.plan_scaled.placeholder.default_is_immediate')"
              class="no-border"
              :class="{ 'real-input': planScaledIsPredictionMarket }"
            />
            <span v-if="planScaledIsPredictionMarket" class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
          </div>
          <button
            v-if="planScaledIsPredictionMarket"
            type="button"
            class="toggle-button pm-trigger-price-type-btn"
            :aria-label="$t('strategy.strategy_alert.text.price_type')"
            @click="planScaledTogglePmTriggerPriceType"
          >
            {{ planScaledPmTriggerPriceTypeLabel }}
          </button>
        </div>
      </div>
    </div>

    <div class="strat-form-row">
      <div class="col-left">
        <div class="range-header">
          <label>{{ rangeSectionLabel }}</label>
          <div class="range-header-right">
            <FloatingTooltip
              trigger-tag="div"
              trigger-class="range-order-switch"
              placement="top"
              align="center"
              tooltip-class="scaled-distribution-floating-tooltip"
              width="220px"
              @click="planScaledToggleRangeOrder"
            >
              <svg
                xmlns="http://www.w3.org/2000/svg"
                width="16"
                height="16"
                viewBox="0 0 24 24"
                fill="none"
                stroke-width="1.55"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <rect
                  x="2.8"
                  y="4.3"
                  width="18.4"
                  height="15.4"
                  rx="4.1"
                  :stroke="rangeIconFrameStroke"
                />
                <line x1="12" y1="7.2" x2="12" y2="16.8" :stroke="rangeIconFrameStroke" />
                <polyline points="9.4 9.8 6.8 12 9.4 14.2" :stroke="leftArrowStroke" />
                <polyline points="14.6 9.8 17.2 12 14.6 14.2" :stroke="rightArrowStroke" />
              </svg>
              <template #content>
                <div class="tt-title">
                  <template v-if="isPriceRangeDescending">
                    {{ $t('plan.plan_scaled.text.bottom_up_mode_suitable') }}<span class="tt-fit-green">{{ $t('plan.plan_scaled.text.empty') }}</span>/<span class="tt-fit-green"
                      >{{ $t('plan.plan_scaled.text.open_long') }}</span
                    >
                  </template>
                  <template v-else>
                    {{ $t('plan.plan_scaled.text.touch_top_mode_suitable') }}<span class="tt-fit-red">{{ $t('plan.plan_scaled.text.pinduo') }}</span>/<span class="tt-fit-red"
                      >{{ $t('plan.plan_scaled.text.open_short') }}</span
                    >
                  </template>
                </div>
                <div class="tt-desc">{{ rangeOrderTooltipDesc }}</div>
              </template>
            </FloatingTooltip>
          </div>
        </div>
        <div class="range-group-wrap">
          <div class="range-group">
            <div
              class="input-wrapper range-input"
              :class="{
                'input-error': isPriceRangeError,
                'suffix-input range-input-with-suffix': isPercentRangeMode,
                'smart-input-wrapper pm-trigger-input-wrapper': planScaledUsePmCentPriceInputs,
              }"
            >
              <input autocomplete="off"
                v-number-input
                :min="planScaledUsePmCentPriceInputs ? undefined : 0"
                :type="planScaledUsePmCentPriceInputs ? 'text' : 'number'"
                :inputmode="planScaledUsePmCentPriceInputs ? 'decimal' : undefined"
                :value="leftPriceProxy"
                @input="planScaledHandleRangeInput('left', $event)"
                @blur="planScaledHandleRangeBlur('left', $event)"
                :placeholder="leftPricePlaceholder"
                class="no-border"
                :class="{ 'real-input': planScaledUsePmCentPriceInputs }"
              />
              <span v-if="isPercentRangeMode" class="suffix">%</span>
              <span v-else-if="planScaledUsePmCentPriceInputs" class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
            </div>
            <PriceRangeDirectionGlyph :descending="isPriceRangeDescending" />
            <div
              class="input-wrapper range-input"
              :class="{
                'input-error': isPriceRangeError,
                'suffix-input range-input-with-suffix': isPercentRangeMode,
                'smart-input-wrapper pm-trigger-input-wrapper': planScaledUsePmCentPriceInputs,
              }"
            >
              <input autocomplete="off"
                v-number-input
                :min="planScaledUsePmCentPriceInputs ? undefined : 0"
                :type="planScaledUsePmCentPriceInputs ? 'text' : 'number'"
                :inputmode="planScaledUsePmCentPriceInputs ? 'decimal' : undefined"
                :value="rightPriceProxy"
                @input="planScaledHandleRangeInput('right', $event)"
                @blur="planScaledHandleRangeBlur('right', $event)"
                :placeholder="rightPricePlaceholder"
                class="no-border"
                :class="{ 'real-input': planScaledUsePmCentPriceInputs }"
              />
              <span v-if="isPercentRangeMode" class="suffix">%</span>
              <span v-else-if="planScaledUsePmCentPriceInputs" class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
            </div>
          </div>
          <div v-if="isPriceRangeError" class="error-bubble error-bubble-under-input">
            {{ $t('plan.plan_scaled.text.lowest_price_highest_price') }}
          </div>
        </div>
      </div>
      <div class="col-right">
        <div class="order-mode-label-row">
          <label>{{ $t('plan.plan_scaled.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton :show="planScaledShowBaseAmountUnlock" />
        </div>
        <div class="segmented-control" style="width: 100%">
          <input autocomplete="off" type="radio" id="pm_quote" value="BY_QUOTE" v-model="orderMode" /><label
            for="pm_quote"
            >{{ $t('plan.plan_scaled.text.by_amount_u') }}</label
          >
          <input autocomplete="off" type="radio" id="pm_base" value="BY_BASE" v-model="orderMode" /><label
            for="pm_base"
            >{{
              planScaledIsPredictionMarket
                ? $t('ui.app.text.prediction_markets_order_mode_by_shares')
                : $t('plan.plan_scaled.text.by_currency_amount')
            }}</label
          >
        </div>
      </div>
    </div>

    <div class="strat-form-row">
      <div class="col-left">
        <label>{{ $t('plan.plan_scaled.text.number_of_positions') }}</label>
        <div class="split-inputs-row">
          <button
            class="smart-btn smart-btn-unified smart-split-mode-btn scaled-smart-btn"
            :class="{ active: isSmartPartition }"
            :disabled="!isSmartPartitionAllowed"
            @click="planScaledToggleSmartPartition"
          >
            {{
              isSmartPartition
                ? $t('plan.plan_scaled.text.smart_partition')
                : $t('plan.plan_scaled.text.manual_partition')
            }}
          </button>
          <div class="input-wrapper scaled-count-input" :class="{ disabled: isSmartPartition }">
            <input
              v-if="isSmartPartition"
              autocomplete="off"
              type="text"
              class="no-border scaled-count-display-input"
              :value="planScaledSmartCountDisplayText"
              disabled
            />
            <input
              v-else
              autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="orderCount"
              class="no-border"
            />
          </div>
        </div>
      </div>
      <div class="col-right">
        <div>
          <div style="display: flex; justify-content: space-between; align-items: baseline">
            <label>{{
              $t('plan.plan_scaled.text.plan') +
              (orderMode === 'BY_QUOTE'
                ? $t('plan.plan_scaled.text.total_cost')
                : planScaledIsPredictionMarket
                  ? $t('ui.app.text.prediction_markets_total_amount_shares_label')
                  : $t('plan.plan_scaled.text.total_quantity'))
            }}</label>
            <span class="est-value-hint">{{ estimatedValueText }}</span>
          </div>
          <div class="input-wrapper">
            <OkxMarginModeButton />
            <input autocomplete="off" v-number-input min="0" type="number" v-model="totalAmount" placeholder="0.00" class="no-border" />
          </div>
        </div>
      </div>
    </div>

    <div class="strat-form-row scaled-actions-row" style="margin-bottom: 0">
      <div class="col-left">
        <div class="dist-radio-group">
          <FloatingTooltip
            trigger-tag="div"
            :trigger-class="['dist-option', { active: distMode === 'FIXED' }]"
            placement="top"
            align="center"
            tooltip-class="scaled-distribution-floating-tooltip"
            width="220px"
            @click="distMode = 'FIXED'"
          >
            <div class="radio-circle"></div>
            <span class="dist-text">{{ $t('plan.plan_scaled.text.fixed_2') }}</span>
            <template #content>
              <div class="tt-title">{{ $t(distTooltipKeys.fixedTitle) }}</div>
              <div class="tt-desc">{{ $t(distTooltipKeys.fixedDesc) }}</div>
              <div class="tt-divider-small"></div>
              <div class="tt-desc">
                {{ $t(distTooltipKeys.fixedExampleHead) }}<br />
                <template v-for="(rowKey, rowIdx) in distTooltipKeys.fixedExampleRows" :key="`fixed-tip-${rowIdx}`">
                  {{ $t(rowKey) }}<br />
                </template>
              </div>
            </template>
          </FloatingTooltip>
          <FloatingTooltip
            trigger-tag="div"
            :trigger-class="['dist-option', { active: distMode === 'ASC' }]"
            placement="top"
            align="center"
            tooltip-class="scaled-distribution-floating-tooltip"
            width="220px"
            @click="distMode = 'ASC'"
          >
            <div class="radio-circle"></div>
            <svg
              class="dist-icon"
              viewBox="0 0 14 14"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
            >
              <rect x="1" y="9" width="3" height="4" fill="currentColor" />
              <rect x="5.5" y="5" width="3" height="8" fill="currentColor" />
              <rect x="10" y="1" width="3" height="12" fill="currentColor" />
            </svg>
            <template #content>
              <div class="tt-title">{{ $t(distTooltipKeys.ascTitle) }}</div>
              <div class="tt-desc">{{ $t(distTooltipKeys.ascDesc) }}</div>
              <div class="tt-divider-small"></div>
              <div class="tt-desc">
                {{ $t(distTooltipKeys.fixedExampleHead) }}<br />
                <template v-for="(rowKey, rowIdx) in distTooltipKeys.ascExampleRows" :key="`asc-tip-${rowIdx}`">
                  {{ $t(rowKey) }}<br />
                </template>
              </div>
            </template>
          </FloatingTooltip>
          <FloatingTooltip
            trigger-tag="div"
            :trigger-class="['dist-option', { active: distMode === 'DESC' }]"
            placement="top"
            align="center"
            tooltip-class="scaled-distribution-floating-tooltip"
            width="220px"
            @click="distMode = 'DESC'"
          >
            <div class="radio-circle"></div>
            <svg
              class="dist-icon"
              viewBox="0 0 14 14"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
            >
              <rect x="1" y="1" width="3" height="12" fill="currentColor" />
              <rect x="5.5" y="5" width="3" height="8" fill="currentColor" />
              <rect x="10" y="9" width="3" height="4" fill="currentColor" />
            </svg>
            <template #content>
              <div class="tt-title">{{ $t(distTooltipKeys.descTitle) }}</div>
              <div class="tt-desc">{{ $t(distTooltipKeys.descDesc) }}</div>
              <div class="tt-divider-small"></div>
              <div class="tt-desc">
                {{ $t(distTooltipKeys.fixedExampleHead) }}<br />
                <template v-for="(rowKey, rowIdx) in distTooltipKeys.descExampleRows" :key="`desc-tip-${rowIdx}`">
                  {{ $t(rowKey) }}<br />
                </template>
              </div>
            </template>
          </FloatingTooltip>
          <FloatingTooltip
            trigger-tag="div"
            :trigger-class="['dist-option', { active: distMode === 'RND' }]"
            placement="top"
            align="center"
            tooltip-class="scaled-distribution-floating-tooltip"
            width="220px"
            @click="distMode = 'RND'"
          >
            <div class="radio-circle"></div>
            <span class="dist-text">{{ $t('plan.plan_scaled.text.random_2') }}</span>
            <template #content>
              <div class="tt-title">{{ $t(distTooltipKeys.rndTitle) }}</div>
              <div class="tt-desc">{{ $t(distTooltipKeys.rndDesc) }}</div>
              <div class="tt-divider-small"></div>
              <div class="tt-desc">
                {{ $t(distTooltipKeys.rndExampleHead) }}<br />
                <template v-for="(rowKey, rowIdx) in distTooltipKeys.rndExampleRows" :key="`rnd-tip-${rowIdx}`">
                  {{ $t(rowKey) }}<br />
                </template>
              </div>
            </template>
          </FloatingTooltip>
        </div>
      </div>
      <div class="col-right">
        <GuardedActionButton
          :button-class="['action-btn', 'execute-btn-strip', 'btn-purple', 'scaled-execute-btn']"
          :disabled="!planScaledCanGenerate"
          :disabled-reason="planScaledGenerateButtonTitle"
          :title="planScaledGenerateButtonTitle"
          @click="planScaledHandleExecute"
        >
          {{ planScaledGenerateButtonText }}
        </GuardedActionButton>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/plan.css"></style>
<style scoped src="@/assets/styles/range-price-suffix.css"></style>
<style scoped>
@import '@/components/strategies/predictionMarket/pm-strategy.css';

:global(body .floating-tooltip.scaled-distribution-floating-tooltip) {
  padding: 10px;
  color: var(--tooltip-text-primary);
  font-size: 12px;
}

:global(body .floating-tooltip.scaled-distribution-floating-tooltip .tt-desc) {
  font-size: 11px;
}


.market-rule-inline-hint {
  margin-left: 8px;
  margin-right: 20px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.plan-wrapper {
  display: flex;
  flex-direction: column;
  padding-bottom: 0;
  margin-bottom: 0;
  border-bottom: none;
  position: relative; /* 新增：确保绝对定位子元素相对于此容器 */
}
.relative-container {
  position: relative;
}
.range-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  position: relative;
  min-height: 22px;
  margin-bottom: 6px;
}
.range-header label {
  margin-bottom: 0;
}
.range-header-right {
  display: flex;
  align-items: center;
  gap: 8px;
  position: relative;
  z-index: 18;
}
.range-order-switch {
  width: 24px;
  height: 20px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: rgba(150, 162, 182, 0.72);
  transition: all 0.18s ease;
  cursor: pointer;
  position: relative;
  z-index: 20;
}
.range-order-switch:hover {
  color: rgba(182, 194, 214, 0.92);
}
.range-order-switch:active {
  transform: translateY(1px);
}
.range-group-wrap {
  position: relative;
  overflow: visible;
}
.range-input-with-suffix {
  padding-right: 10px;
}
.range-input-with-suffix input {
  padding-right: 18px;
}
.pm-trigger-input-wrapper .real-input {
  padding-right: 8px;
}
.scaled-actions-row {
  align-items: flex-end;
  margin-top: -12px;
}
.scaled-actions-row :deep(.scaled-execute-btn) {
  height: 28px !important;
  min-height: 28px;
  margin-top: 0 !important;
  padding: 0 12px;
  border-radius: 4px;
  font-size: 12px;
  line-height: 28px;
}
.scaled-top-right-split {
  gap: 8px;
}
.scaled-top-right-split-item {
  flex: 1;
  min-width: 0;
}
.scaled-smart-btn {
  flex: 1;
  min-width: 0;
}
.scaled-smart-btn.active {
  border-color: var(--text-primary);
  color: var(--text-primary);
  background-color: var(--bg-input);
  font-weight: 600;
}
.scaled-smart-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.scaled-count-input {
  flex: 2;
  min-width: 0;
}
.scaled-count-input :deep(input::placeholder) {
  color: var(--text-tertiary);
}
.error-bubble {
  position: relative;
  background-color: var(--accent-red);
  color: white;
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 3px;
  font-weight: 600;
  animation: popIn 0.2s cubic-bezier(0.175, 0.885, 0.32, 1.275);
}
.error-bubble::after {
  content: '';
  position: absolute;
  top: 100%;
  right: 10px;
  border-width: 4px;
  border-style: solid;
  border-color: var(--accent-red) transparent transparent transparent;
}
.error-bubble-under-input {
  position: absolute;
  top: calc(100% + 4px);
  right: 2px;
  z-index: 60;
  pointer-events: none;
}
.error-bubble-under-input::after {
  top: auto;
  bottom: 100%;
  right: 12px;
  border-color: transparent transparent var(--accent-red) transparent;
}
@keyframes popIn {
  from {
    opacity: 0;
    transform: scale(0.8);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}
.dist-radio-group {
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
  height: 28px;
}
.dist-option {
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: var(--text-tertiary);
  transition: all 0.2s;
  position: relative;
  user-select: none;
  height: 100%;
}
.dist-option:hover {
  color: var(--text-primary);
}
.dist-option.active {
  color: var(--text-primary);
  font-weight: 500;
}
.radio-circle {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 1px solid var(--text-tertiary);
  margin-right: 6px;
  position: relative;
  flex-shrink: 0;
  transition: all 0.2s;
  box-sizing: border-box;
  background-color: transparent;
}
.dist-option.active .radio-circle {
  border-color: #ffffff;
  background-color: #ffffff;
}
.dist-option.active .radio-circle::after {
  content: '';
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background-color: #1e2329;
}
.dist-text {
  font-size: 12px;
  white-space: nowrap;
}
.dist-icon {
  width: 12px;
  height: 12px;
  opacity: 0.8;
}
.dist-option.active .dist-icon {
  opacity: 1;
  color: var(--text-primary);
}
.range-order-row {
  position: relative;
  z-index: 16;
}

/* 内部文本样式复用 */
.tt-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--tooltip-text-primary);
  margin-bottom: 6px;
}
.tt-desc {
  font-size: 11px;
  color: var(--tooltip-text-secondary);
}
.tt-fit-green {
  color: #3ecf8e;
  font-weight: 600;
}
.tt-fit-red {
  color: #ff6f7d;
  font-weight: 600;
}
.tt-divider-small {
  height: 1px;
  background-color: var(--tooltip-border);
  opacity: 0.5;
  margin: 8px 0;
}
</style>
