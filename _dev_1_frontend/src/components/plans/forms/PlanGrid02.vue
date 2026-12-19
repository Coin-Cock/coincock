<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import api from '@/services/api/client'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import { useToast } from '@/composables/shared/useToast'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import {
  FRONTEND_POLLING_KEYS,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import { alertSubmitBlockReason } from '@/utils/submitValidation'
import { isPredictionMarketCapableAccountId } from '@/composables/predictionMarkets/predictionMarketAccount'
import {
  buildPmActivationPriceTypePayload,
  buildPmIdentifierSubmitFields,
  buildPmPriceSuffixParts,
  convertPmCentsTextToPrice,
  formatPmCentsConfirmText,
  formatPmOptionalPriceText,
  getPmActivationPriceTypeLabel,
  getPmCentSymbol,
  normalizePmActivationPriceType,
  normalizePmCentsBlurText,
  normalizePmCentsInputText,
  normalizePmIdentifierSubmitPayload,
  normalizePredictionMarketProviderId,
  resolvePmGuardReasonText,
  resolvePmProviderAccountMismatchReason,
  resolvePmSubmittedTokenId,
} from '@/components/strategies/predictionMarket/pmShared'

const props = defineProps({
  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  selectedAccount: String,
  isSubmitting: Boolean,
  hyperliquidSubmitBlocked: { type: Boolean, default: false },
  hyperliquidDexType: { type: String, default: '' },
  stepSize02: { type: [Number, String], default: 0 },
  minNotional02: { type: [Number, String], default: 0 },
  contractSize02: { type: [Number, String], default: 1 },
  copiedPlan: { type: Object, default: null },
  copiedPlanVersion: { type: Number, default: 0 },
})

const grid02PmBlockedReason02 = computed(() =>
  isPredictionMarketCapableAccountId(props.selectedAccount)
    ? resolvePmProviderAccountMismatchReason({
        form: {
          eventIdentifier: grid02PmIdentifier02.value,
          providerId: grid02PmProviderId02.value,
        },
        selectedOption: grid02PmSelectedOption02.value,
        selectedAccount: props.selectedAccount,
      })
    : resolvePmGuardReasonText(),
)

const emit = defineEmits([
  'update:symbol',
  'handleTabComplete',
  'refreshSymbolData',
  'toggleQuote',
  'execute-plan',
])
const { addToast } = useToast()
const grid02PmIdentifier02 = ref('')
const grid02PmIdentifierPickerResetKey02 = ref(0)
const grid02PmRuntimeLoading02 = ref(false)
const grid02PmParsedTitle02 = ref('')
const grid02PmParsedOptions02 = ref([])
const grid02PmSelectedOption02 = ref(null)
const grid02PmProviderId02 = ref('polymarket')
const grid02PmIdentifierHeadingText02 = computed(() =>
  tGlobal('ui.app.text.prediction_markets_identifier_label'),
)
const grid02PmIdentifierPlaceholder02 = computed(() =>
  tGlobal('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id'),
)

const grid02ResolvePmOutcomeSide02 = (option02) =>
  Number(option02?.outcome_index ?? 0) === 1 ? 'NO' : 'YES'

const grid02SelectedTokenId02 = computed(() =>
  resolvePmSubmittedTokenId({
    providerId: grid02PmProviderId02.value,
    selectedOption: grid02PmSelectedOption02.value,
  }),
)
const grid02HasVerifiedMarket02 = computed(
  () => Boolean(grid02PmSelectedOption02.value) && Boolean(String(grid02SelectedTokenId02.value || '').trim()),
)
const grid02IsHyperliquidProvider02 = computed(
  () => grid02HasVerifiedMarket02.value && grid02PmProviderId02.value === 'hyperliquid',
)
const grid02IsPolymarketProvider02 = computed(
  () => grid02HasVerifiedMarket02.value && grid02PmProviderId02.value === 'polymarket',
)

const grid02SelectedOutcomeSide02 = computed(() => {
  if (!grid02PmSelectedOption02.value) return ''
  return grid02ResolvePmOutcomeSide02(grid02PmSelectedOption02.value)
})

const grid02SelectedOutcomeLabel02 = computed(() =>
  String(
    grid02PmSelectedOption02.value?.outcome_label_display ||
      grid02PmSelectedOption02.value?.outcome_label_raw ||
      grid02SelectedOutcomeSide02.value ||
      '',
  ).trim(),
)

const grid02PmOutcomeLabels02 = computed(() => {
  const fallback02 = { left: 'YES', right: 'NO' }
  const selected02 = grid02PmSelectedOption02.value
  const parsed02 = grid02PmParsedOptions02.value
  if (!selected02 && parsed02.length === 2) {
    const ordered02 = [...parsed02].sort(
      (a02, b02) => Number(a02?.outcome_index || 0) - Number(b02?.outcome_index || 0),
    )
    return {
      left: String(ordered02[0]?.outcome_label_display || 'YES').trim() || 'YES',
      right: String(ordered02[1]?.outcome_label_display || 'NO').trim() || 'NO',
    }
  }
  if (!selected02) return fallback02

  const groupKey02 = String(
    selected02.market_slug || selected02.market_question || selected02.market_label_display || '',
  )
    .trim()
    .toLowerCase()
  const groupItems02 = parsed02.filter(
    (item02) =>
      String(item02?.market_slug || item02?.market_question || item02?.market_label_display || '')
        .trim()
        .toLowerCase() === groupKey02,
  )
  if (groupItems02.length >= 2) {
    const ordered02 = [...groupItems02].sort(
      (a02, b02) => Number(a02?.outcome_index || 0) - Number(b02?.outcome_index || 0),
    )
    return {
      left: String(ordered02[0]?.outcome_label_display || 'YES').trim() || 'YES',
      right: String(ordered02[1]?.outcome_label_display || 'NO').trim() || 'NO',
    }
  }

  const selectedLabel02 =
    String(selected02.outcome_label_display || selected02.outcome_label_raw || 'YES').trim() ||
    'YES'
  return {
    left: Number(selected02?.outcome_index ?? 0) === 0 ? selectedLabel02 : fallback02.left,
    right: Number(selected02?.outcome_index ?? 0) === 1 ? selectedLabel02 : fallback02.right,
  }
})

const grid02SelectedMarketLabel02 = computed(() =>
  String(
    grid02PmSelectedOption02.value?.market_label_display ||
      grid02PmSelectedOption02.value?.market_question ||
      grid02PmParsedTitle02.value ||
      '',
  ).trim(),
)

const grid02SelectedAutoAliasMarketLabel02 = computed(() =>
  String(
    grid02PmSelectedOption02.value?.market_alias_label ||
      grid02PmSelectedOption02.value?.marketAliasLabel ||
      grid02PmSelectedOption02.value?.market_option_label ||
      grid02PmSelectedOption02.value?.marketOptionLabel ||
      grid02PmSelectedOption02.value?.market_group_title ||
      grid02PmSelectedOption02.value?.marketGroupTitle ||
      grid02PmSelectedOption02.value?.market_label_display ||
      grid02PmSelectedOption02.value?.market_question ||
      '',
  ).trim(),
)

const grid02HandlePmIdentifierParsed02 = (payload02 = {}) => {
  grid02PmParsedTitle02.value = String(payload02?.title || '').trim()
  grid02PmParsedOptions02.value = Array.isArray(payload02?.options) ? payload02.options : []
  grid02PmSelectedOption02.value = null
  grid02PmProviderId02.value = normalizePredictionMarketProviderId(payload02?.providerId || payload02?.provider_id)
}

const grid02HandlePmIdentifierSelected02 = (option02 = null) => {
  grid02PmSelectedOption02.value = option02 || null
  grid02PmProviderId02.value = normalizePredictionMarketProviderId(
    option02?.provider_id || option02?.providerId || option02?.exchange || grid02PmProviderId02.value,
  )
}

const grid02HandlePmIdentifierCleared02 = () => {
  grid02PmParsedTitle02.value = ''
  grid02PmParsedOptions02.value = []
  grid02PmSelectedOption02.value = null
  grid02PmProviderId02.value = 'polymarket'
}

const grid02HandlePmParseError02 = (message02) => {
  if (message02) alert(String(message02))
}

const grid02BuildTradePairControlPayload02 = (scene = POSITION_SCENE_KEYS.MANUAL_REFRESH) => ({
  autoComplete: false,
  fetchMarketRules: false,
  marketType: 'PM',
  scene,
})

const PLAN_GRID02_GRID_COUNT_STORAGE_KEY02 = 'plan_grid02_grid_count'
const PLAN_GRID02_PRICE_LOWER_STORAGE_KEY02 = 'plan_grid02_price_lower'
const PLAN_GRID02_PRICE_UPPER_STORAGE_KEY02 = 'plan_grid02_price_upper'
const PLAN_GRID02_GRID_TYPE_STORAGE_KEY02 = 'plan_grid02_grid_type'
const PLAN_GRID02_TAKE_PROFIT_MODE_STORAGE_KEY02 = 'plan_grid02_take_profit_mode'
const PLAN_GRID02_TAKE_PROFIT_EXECUTION_STORAGE_KEY02 = 'plan_grid02_take_profit_execution_default'
const PLAN_GRID02_DISTRIBUTION_STORAGE_KEY02 = 'plan_grid02_distribution'
const PLAN_GRID02_STOP_LOSS_MODE_STORAGE_KEY02 = 'plan_grid02_stop_loss_mode'
const PLAN_GRID02_STOP_LOSS_EXECUTION_STORAGE_KEY02 = 'plan_grid02_stop_loss_execution_default'
const PLAN_GRID02_CREATE_BEHAVIOR_STORAGE_KEY02 = 'plan_grid02_create_behavior'
const PLAN_GRID02_TERMINATE_BEHAVIOR_STORAGE_KEY02 = 'plan_grid02_terminate_behavior'
const PLAN_GRID02_RSI_TIMEFRAME_STORAGE_KEY02 = 'plan_grid02_rsi_timeframe'
const PLAN_GRID02_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY02 = 'plan_grid02_pm_trigger_price_type'
const PLAN_GRID02_POSITIVE_DECIMAL_MIN_ATTR02 = '0.00000001'
const PLAN_GRID02_POSITIVE_DECIMAL_STEP_ATTR02 = '0.00000001'
const PLAN_GRID02_POLY_PM_STEP_SIZE02 = 0.01
const PLAN_GRID02_POLY_PM_MIN_SIZE02 = 5
const PLAN_GRID02_HL_PM_STEP_SIZE02 = 1
const PLAN_GRID02_HL_PM_MIN_NOTIONAL02 = 10
const PLAN_GRID02_PM_CONTRACT_SIZE02 = 1
const PLAN_GRID02_PM_TAKER_MIN_NOTIONAL02 = 1

const grid02TriggerCondition02 = ref('>=')
const grid02TriggerPrice02 = ref('')
const grid02ReadStoredPmTriggerPriceType02 = () => {
  const saved =
    typeof window !== 'undefined'
      ? localStorage.getItem(PLAN_GRID02_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY02)
      : ''
  return normalizePmActivationPriceType(saved)
}
const grid02PmTriggerPriceType02 = ref(grid02ReadStoredPmTriggerPriceType02())
const grid02RsiTriggerEnabled02 = ref(false)
const grid02PriceTriggerEnabled02 = ref(false)
const grid02RsiCondition02 = ref('>=')
const grid02RsiThreshold02 = ref('')
const grid02RsiTimeframe02 = ref(
  localStorage.getItem(PLAN_GRID02_RSI_TIMEFRAME_STORAGE_KEY02) || '15m',
)
const grid02NormalizeGridTypeValue02 = (value02) => {
  const normalized02 = String(value02 || '')
    .trim()
    .toUpperCase()

  if (['LONG', 'NEUTRAL'].includes(normalized02)) return normalized02
  return 'NEUTRAL'
}

const grid02GridType02 = ref(
  grid02NormalizeGridTypeValue02(localStorage.getItem(PLAN_GRID02_GRID_TYPE_STORAGE_KEY02)),
)
const grid02PriceLower02 = ref(localStorage.getItem(PLAN_GRID02_PRICE_LOWER_STORAGE_KEY02) || '')
const grid02PriceUpper02 = ref(localStorage.getItem(PLAN_GRID02_PRICE_UPPER_STORAGE_KEY02) || '')
const grid02TakeProfitMode02 = ref(
  localStorage.getItem(PLAN_GRID02_TAKE_PROFIT_MODE_STORAGE_KEY02) || 'PRICE',
)
const grid02TakeProfitExecution02 = ref('MARKET')
const grid02TakeProfitValue02 = ref('')
const grid02GridCount02 = ref(localStorage.getItem(PLAN_GRID02_GRID_COUNT_STORAGE_KEY02) || '6')
const grid02Distribution02 = ref(
  localStorage.getItem(PLAN_GRID02_DISTRIBUTION_STORAGE_KEY02) || 'ARITH',
)
const grid02StopLossMode02 = ref(
  localStorage.getItem(PLAN_GRID02_STOP_LOSS_MODE_STORAGE_KEY02) || 'PRICE',
)
const grid02StopLossExecution02 = ref('MARKET')
const grid02StopLossValue02 = ref('')
const grid02CreateBehavior02 = ref(
  grid02NormalizeCreateBehaviorValue02(
    localStorage.getItem(PLAN_GRID02_CREATE_BEHAVIOR_STORAGE_KEY02),
  ),
)
const grid02TerminateBehavior02 = ref(
  grid02NormalizeTerminateBehaviorValue02(
    localStorage.getItem(PLAN_GRID02_TERMINATE_BEHAVIOR_STORAGE_KEY02),
  ),
)
const grid02Investment02 = ref('')
const grid02Leverage02 = ref('1')

const grid02FormatCopiedPmPriceText02 = (value02) =>
  formatPmOptionalPriceText(value02) || String(value02 ?? '').trim()

const planGrid02ApplyCopiedPlan = (payload) => {
  if (!payload || payload.type !== 'plan_both_grid02' || !payload.params) return
  const params = payload.params
  grid02TriggerPrice02.value =
    params.triggerPrice === undefined
      ? grid02TriggerPrice02.value
      : grid02FormatCopiedPmPriceText02(params.triggerPrice)
  grid02TriggerCondition02.value =
    String(params.triggerCondition || grid02TriggerCondition02.value).trim() ||
    grid02TriggerCondition02.value
  const presetPmTriggerPriceType02 =
    params.pmTriggerPriceType ??
    params.pm_trigger_price_type ??
    params.triggerPriceType ??
    params.trigger_price_type
  if (presetPmTriggerPriceType02 !== undefined && presetPmTriggerPriceType02 !== null) {
    grid02PmTriggerPriceType02.value = normalizePmActivationPriceType(presetPmTriggerPriceType02)
  }
  grid02PriceTriggerEnabled02.value = params.triggerEnabledPrice === true
  grid02RsiTriggerEnabled02.value = params.triggerEnabledRsi === true
  grid02RsiCondition02.value =
    String(params.rsiMode || grid02RsiCondition02.value).trim() || grid02RsiCondition02.value
  grid02RsiThreshold02.value = params.rsiThreshold ?? grid02RsiThreshold02.value
  grid02RsiTimeframe02.value =
    String(params.rsiTimeframe || grid02RsiTimeframe02.value).trim() || grid02RsiTimeframe02.value
  grid02GridType02.value = grid02NormalizeGridTypeValue02(params.gridType || grid02GridType02.value)
  grid02PriceLower02.value =
    params.priceLower === undefined
      ? grid02PriceLower02.value
      : grid02FormatCopiedPmPriceText02(params.priceLower)
  grid02PriceUpper02.value =
    params.priceUpper === undefined
      ? grid02PriceUpper02.value
      : grid02FormatCopiedPmPriceText02(params.priceUpper)
  grid02TakeProfitMode02.value =
    String(params.takeProfitMode || grid02TakeProfitMode02.value)
      .trim()
      .toUpperCase() || grid02TakeProfitMode02.value
  grid02TakeProfitExecution02.value = 'MARKET'
  grid02TakeProfitValue02.value =
    params.takeProfitValue === undefined
      ? grid02TakeProfitValue02.value
      : params.takeProfitMode === 'PRICE'
        ? grid02FormatCopiedPmPriceText02(params.takeProfitValue)
        : params.takeProfitValue
  grid02GridCount02.value = params.gridCount ?? grid02GridCount02.value
  grid02Distribution02.value =
    String(params.gridDistribution || grid02Distribution02.value)
      .trim()
      .toUpperCase() || grid02Distribution02.value
  grid02StopLossMode02.value =
    String(params.stopLossMode || grid02StopLossMode02.value)
      .trim()
      .toUpperCase() || grid02StopLossMode02.value
  grid02StopLossExecution02.value = 'MARKET'
  grid02StopLossValue02.value =
    params.stopLossValue === undefined
      ? grid02StopLossValue02.value
      : params.stopLossMode === 'PRICE'
        ? grid02FormatCopiedPmPriceText02(params.stopLossValue)
        : params.stopLossValue
  grid02CreateBehavior02.value = grid02NormalizeCreateBehaviorValue02(params.createBehavior)
  grid02TerminateBehavior02.value = grid02NormalizeTerminateBehaviorValue02(
    params.terminateBehavior,
  )
  grid02Investment02.value = params.investmentAmount ?? grid02Investment02.value
  grid02Leverage02.value = '1'
  const copiedTokenId02 = String(
    params.selectedTokenId || params.selected_token_id || params.tokenId || params.token_id || '',
  ).trim()
  if (copiedTokenId02) {
    grid02PmProviderId02.value = normalizePredictionMarketProviderId(
      params.provider_id || params.providerId || params.exchange,
    )
    grid02PmIdentifier02.value = String(
      params.eventIdentifier || params.event_identifier || copiedTokenId02,
    ).trim()
    grid02PmSelectedOption02.value = {
      provider_id: grid02PmProviderId02.value,
      providerId: grid02PmProviderId02.value,
      exchange: grid02PmProviderId02.value,
      token_id: copiedTokenId02,
      raw_asset_id: params.raw_asset_id || params.rawAssetId || '',
      outcome_index:
        String(params.outcomeSide || params.outcome_side || '')
          .trim()
          .toUpperCase() === 'NO'
          ? 1
          : 0,
      outcome_label_display:
        params.outcome_label_display ||
        params.outcomeLabelDisplay ||
        params.outcomeSide ||
        params.outcome_side ||
        '',
      outcome_label_raw:
        params.outcome_label_raw ||
        params.outcomeLabelRaw ||
        params.outcomeSide ||
        params.outcome_side ||
        '',
      market_label_display:
        params.market_label_display ||
        params.marketLabelDisplay ||
        params.instrument_label ||
        params.title ||
        '',
      market_alias_label:
        params.market_alias_label ||
        params.marketAliasLabel ||
        params.market_option_label ||
        params.marketOptionLabel ||
        params.market_group_title ||
        params.marketGroupTitle ||
        params.market_label_display ||
        params.marketLabelDisplay ||
        '',
      marketAliasLabel:
        params.marketAliasLabel ||
        params.market_alias_label ||
        params.marketOptionLabel ||
        params.market_option_label ||
        params.marketGroupTitle ||
        params.market_group_title ||
        params.marketLabelDisplay ||
        params.market_label_display ||
        '',
      market_option_label: params.market_option_label || params.marketOptionLabel || '',
      marketOptionLabel: params.marketOptionLabel || params.market_option_label || '',
      market_group_label: params.market_group_label || params.marketGroupLabel || '',
      marketGroupLabel: params.marketGroupLabel || params.market_group_label || '',
      market_question: params.market_question || params.marketQuestion || '',
      market_slug: params.market_slug || params.marketSlug || '',
    }
  }
}

watch(
  () => [props.copiedPlanVersion, props.copiedPlan],
  ([, payload]) => {
    planGrid02ApplyCopiedPlan(payload)
  },
  { deep: true, immediate: true },
)

watch(
  grid02PmTriggerPriceType02,
  (priceType02) => {
    const normalized02 = normalizePmActivationPriceType(priceType02)
    if (grid02PmTriggerPriceType02.value !== normalized02) {
      grid02PmTriggerPriceType02.value = normalized02
      return
    }
    if (typeof window === 'undefined') return
    localStorage.setItem(PLAN_GRID02_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY02, normalized02)
  },
  { immediate: true },
)

onMounted(() => {
  addToast({
    preference: 'grid02_guidance',
    title: tGlobal('ui.board_plan.tooltip.grid02_usage_notice_title'),
    message: tGlobal('ui.board_plan.tooltip.grid02_usage_notice_message'),
    type: 'warning',
    size: 'normal',
    duration: 5000,
  })
})

watch(grid02GridCount02, (nextVal02) => {
  const normalizedValue02 = String(nextVal02 ?? '')
  if (!normalizedValue02) {
    localStorage.removeItem(PLAN_GRID02_GRID_COUNT_STORAGE_KEY02)
    return
  }
  localStorage.setItem(PLAN_GRID02_GRID_COUNT_STORAGE_KEY02, normalizedValue02)
})

watch(grid02PriceLower02, (nextVal02) => {
  const normalizedValue02 = String(nextVal02 ?? '').trim()
  if (!normalizedValue02) {
    localStorage.removeItem(PLAN_GRID02_PRICE_LOWER_STORAGE_KEY02)
    return
  }
  localStorage.setItem(PLAN_GRID02_PRICE_LOWER_STORAGE_KEY02, normalizedValue02)
})

watch(grid02PriceUpper02, (nextVal02) => {
  const normalizedValue02 = String(nextVal02 ?? '').trim()
  if (!normalizedValue02) {
    localStorage.removeItem(PLAN_GRID02_PRICE_UPPER_STORAGE_KEY02)
    return
  }
  localStorage.setItem(PLAN_GRID02_PRICE_UPPER_STORAGE_KEY02, normalizedValue02)
})

watch(grid02GridType02, (nextVal02) => {
  const normalizedValue02 = grid02NormalizeGridTypeValue02(nextVal02)
  if (grid02GridType02.value !== normalizedValue02) {
    grid02GridType02.value = normalizedValue02
    return
  }
  localStorage.setItem(PLAN_GRID02_GRID_TYPE_STORAGE_KEY02, normalizedValue02)
})

watch(grid02TakeProfitMode02, (nextVal02) => {
  const normalizedValue02 = String(nextVal02 ?? '')
    .trim()
    .toUpperCase()
  if (!normalizedValue02) {
    localStorage.removeItem(PLAN_GRID02_TAKE_PROFIT_MODE_STORAGE_KEY02)
    return
  }
  localStorage.setItem(PLAN_GRID02_TAKE_PROFIT_MODE_STORAGE_KEY02, normalizedValue02)
})

watch(grid02Distribution02, (nextVal02) => {
  const normalizedValue02 = String(nextVal02 ?? '')
    .trim()
    .toUpperCase()
  if (!normalizedValue02) {
    localStorage.removeItem(PLAN_GRID02_DISTRIBUTION_STORAGE_KEY02)
    return
  }
  localStorage.setItem(PLAN_GRID02_DISTRIBUTION_STORAGE_KEY02, normalizedValue02)
})

watch(grid02StopLossMode02, (nextVal02) => {
  const normalizedValue02 = String(nextVal02 ?? '')
    .trim()
    .toUpperCase()
  if (!normalizedValue02) {
    localStorage.removeItem(PLAN_GRID02_STOP_LOSS_MODE_STORAGE_KEY02)
    return
  }
  localStorage.setItem(PLAN_GRID02_STOP_LOSS_MODE_STORAGE_KEY02, normalizedValue02)
})

watch(grid02CreateBehavior02, (nextVal02) => {
  const normalizedValue02 = grid02NormalizeCreateBehaviorValue02(nextVal02)
  localStorage.setItem(PLAN_GRID02_CREATE_BEHAVIOR_STORAGE_KEY02, normalizedValue02)
})

watch(grid02TerminateBehavior02, (nextVal02) => {
  const normalizedValue02 = grid02NormalizeTerminateBehaviorValue02(nextVal02)
  if (!normalizedValue02) {
    localStorage.removeItem(PLAN_GRID02_TERMINATE_BEHAVIOR_STORAGE_KEY02)
    return
  }
  localStorage.setItem(PLAN_GRID02_TERMINATE_BEHAVIOR_STORAGE_KEY02, normalizedValue02)
})

watch(grid02RsiTimeframe02, (nextVal02) => {
  const normalizedValue02 = String(nextVal02 ?? '').trim()
  if (!normalizedValue02) {
    localStorage.removeItem(PLAN_GRID02_RSI_TIMEFRAME_STORAGE_KEY02)
    return
  }
  localStorage.setItem(PLAN_GRID02_RSI_TIMEFRAME_STORAGE_KEY02, normalizedValue02)
})

const grid02AllGridTypeOptions02 = [
  {
    value: 'LONG',
    label: tGlobal('plan.plan_grid02.text.long_grid'),
    labelHtml: `<span class="grid02-long-text02">${tGlobal('plan.plan_grid02.text.long_only')}</span>${tGlobal('plan.plan_grid02.text.grid_suffix')}`,
  },
  { value: 'NEUTRAL', label: tGlobal('plan.plan_grid02.text.neutral_grid') },
]

const grid02GridTypeOptions02 = computed(() => grid02AllGridTypeOptions02)

const grid02DistributionOptions02 = [
  { value: 'ARITH', label: tGlobal('plan.plan_grid02.text.arithmetic_grid') },
  { value: 'GEOM', label: tGlobal('plan.plan_grid02.text.geometric_grid') },
]

const grid02TakeProfitOptions02 = [
  { value: 'NONE', label: tGlobal('plan.plan_grid02.text.create_behavior_none') },
  { value: 'PRICE', label: tGlobal('plan.plan_grid02.text.tp_mode_price') },
  { value: 'PROFIT', label: tGlobal('plan.plan_grid02.text.tp_mode_profit_amount') },
  { value: 'ROI', label: tGlobal('plan.plan_grid02.text.tp_mode_return_rate') },
]

const grid02StopLossOptions02 = [
  { value: 'NONE', label: tGlobal('plan.plan_grid02.text.create_behavior_none') },
  { value: 'PRICE', label: tGlobal('plan.plan_grid02.text.sl_mode_price') },
  { value: 'LOSS', label: tGlobal('plan.plan_grid02.text.sl_mode_loss_amount') },
  { value: 'ROI', label: tGlobal('plan.plan_grid02.text.sl_mode_return_rate') },
]

const grid02ExecutionMethodOptions02 = [
  { value: 'MARKET', label: tGlobal('plan.plan_grid02.text.execution_market') },
]

const grid02RsiTimeframeOptions02 = [
  { value: '1m', label: '1min' },
  { value: '5m', label: '5min' },
  { value: '15m', label: '15min' },
  { value: '1h', label: '1h' },
  { value: '4h', label: '4h' },
  { value: '12h', label: '12h' },
  { value: '1d', label: '1d' },
  { value: '1w', label: '1w' },
]

const grid02CreateBehaviorOptions02 = [
  { value: 'NONE', label: tGlobal('plan.plan_grid02.text.create_behavior_none') },
  { value: 'MARKET', label: tGlobal('plan.plan_grid02.text.create_behavior_market') },
]

const grid02TerminateBehaviorOptions02 = [
  {
    value: 'MARKET_CLOSE_ALL',
    label: tGlobal('plan.plan_grid02.text.terminate_behavior_market_close_all'),
  },
  {
    value: 'KEEP_POSITION',
    label: tGlobal('plan.plan_grid02.text.terminate_behavior_keep_position'),
  },
]

const grid02ParseNumber02 = (value02) => {
  const parsed02 = Number.parseFloat(value02)
  return Number.isFinite(parsed02) ? parsed02 : 0
}

const grid02NormalizePositiveDecimalText02 = (value02) => {
  const raw02 = String(value02 ?? '').trim()
  if (!raw02) return ''

  const parsed02 = Number.parseFloat(raw02)
  if (!Number.isFinite(parsed02) || parsed02 <= 0) return ''

  return raw02
}

const grid02NormalizePositiveIntegerText02 = (value02) => {
  const raw02 = String(value02 ?? '').trim()
  if (!raw02) return ''

  const parsed02 = Number.parseFloat(raw02)
  if (!Number.isFinite(parsed02) || parsed02 <= 0) return ''

  const normalized02 = Math.floor(parsed02)
  return normalized02 > 0 ? String(normalized02) : ''
}

function grid02NormalizeCreateBehaviorValue02(value02) {
  const normalized02 = String(value02 || '')
    .trim()
    .toUpperCase()

  if (normalized02 === 'MARKET' || normalized02 === 'CHASE') return 'MARKET'
  return 'NONE'
}

function grid02NormalizeTerminateBehaviorValue02(value02) {
  const normalized02 = String(value02 || '')
    .trim()
    .toUpperCase()

  if (normalized02 === 'MARKET_CLOSE_ALL' || normalized02 === 'CHASE_CLOSE_ALL') {
    return 'MARKET_CLOSE_ALL'
  }
  return 'KEEP_POSITION'
}

const grid02NormalizeExecutionMethodValue02 = () => {
  return 'MARKET'
}

const grid02NormalizeConditionMode02 = (side02, mode02, value02) => {
  const normalizedMode02 = String(mode02 || '')
    .trim()
    .toUpperCase()
  const normalizedValue02 = String(value02 ?? '').trim()
  const validModes02 =
    side02 === 'TP' ? ['NONE', 'PRICE', 'PROFIT', 'ROI'] : ['NONE', 'PRICE', 'LOSS', 'ROI']

  if (normalizedMode02 === 'NONE') return 'NONE'
  if (!normalizedValue02) return 'NONE'
  if (validModes02.includes(normalizedMode02)) return normalizedMode02
  return 'NONE'
}

const grid02NormalizeConditionValue02 = (side02, mode02, value02) => {
  const normalizedMode02 = grid02NormalizeConditionMode02(side02, mode02, value02)
  return normalizedMode02 === 'NONE' ? '' : String(value02 ?? '').trim()
}

const grid02IsTakeProfitExtrasDisabled02 = computed(
  () =>
    String(grid02TakeProfitMode02.value || '')
      .trim()
      .toUpperCase() === 'NONE',
)

const grid02IsStopLossExtrasDisabled02 = computed(
  () =>
    String(grid02StopLossMode02.value || '')
      .trim()
      .toUpperCase() === 'NONE',
)

const grid02HasTakeProfitValue02 = computed(
  () => String(grid02TakeProfitValue02.value ?? '').trim() !== '',
)

const grid02HasStopLossValue02 = computed(
  () => String(grid02StopLossValue02.value ?? '').trim() !== '',
)

const grid02NormalizeBaseSymbol02 = (value02) =>
  String(value02 || '')
    .trim()
    .toUpperCase()

const grid02ResolveOutcomeToneClass02 = (value02) => {
  const normalized02 = grid02NormalizeBaseSymbol02(value02)
  if (normalized02 === 'YES') return 'grid02-outcome-token-yes02'
  if (normalized02 === 'NO') return 'grid02-outcome-token-no02'
  return ''
}

const grid02GetPrecision02 = (value02) => {
  const raw02 = String(value02 ?? '')
    .trim()
    .toLowerCase()
  if (!raw02) return 0
  if (raw02.includes('e-')) {
    const exponent02 = Number.parseInt(raw02.split('e-')[1], 10)
    return Number.isFinite(exponent02) ? exponent02 : 0
  }
  const decimalPart02 = raw02.split('.')[1] || ''
  return decimalPart02.replace(/0+$/, '').length
}

const grid02FormatNumber02 = (value02, precision02 = 8) => {
  if (!Number.isFinite(value02)) return '--'
  const safePrecision02 = Math.max(0, Math.min(12, Number(precision02) || 0))
  const fixedText02 = Number(value02).toFixed(safePrecision02)
  if (safePrecision02 <= 0) return fixedText02
  return fixedText02.replace(/(\.\d*?[1-9])0+$/, '$1').replace(/\.0+$/, '')
}

const grid02NormalizePriceToSignificantDigits02 = (value02, digits02 = 6) => {
  if (!Number.isFinite(value02) || value02 <= 0) return 0
  const safeDigits02 = Math.max(1, Math.min(12, Math.floor(Number(digits02) || 0)))
  return Number.parseFloat(Number(value02).toPrecision(safeDigits02))
}

const grid02FormatPlainSignificantNumber02 = (value02, digits02 = 6) => {
  if (!Number.isFinite(value02) || value02 <= 0) return '--'
  const safeDigits02 = Math.max(1, Math.min(12, Math.floor(Number(digits02) || 0)))
  const normalizedValue02 = grid02NormalizePriceToSignificantDigits02(value02, safeDigits02)
  if (!Number.isFinite(normalizedValue02) || normalizedValue02 <= 0) return '--'

  const absValue02 = Math.abs(normalizedValue02)
  if (absValue02 <= 0) return '--'

  const integerDigits02 = absValue02 >= 1 ? Math.floor(Math.log10(absValue02)) + 1 : 0
  const decimalPlaces02 =
    integerDigits02 > 0 ? Math.max(0, safeDigits02 - integerDigits02) : safeDigits02
  const fixedText02 = normalizedValue02.toFixed(decimalPlaces02)
  return fixedText02.replace(/(\.\d*?[1-9])0+$/, '$1').replace(/\.0+$/, '')
}

const grid02FormatPriceText02 = (value02, digits02 = 6) => {
  return grid02FormatPlainSignificantNumber02(value02, digits02)
}

const grid02FormatQuoteValue02 = (value02) => {
  if (!Number.isFinite(value02) || value02 <= 0) return '--'
  return grid02FormatNumber02(value02, 2)
}

const grid02TruncateToDecimals02 = (value02, precision02 = 2) => {
  if (!Number.isFinite(value02)) return 0
  const safePrecision02 = Math.max(0, Math.min(8, Number(precision02) || 0))
  const factor02 = 10 ** safePrecision02
  const scaledValue02 = value02 * factor02
  const adjustedScaledValue02 =
    scaledValue02 >= 0 ? scaledValue02 + 1e-8 : scaledValue02 - 1e-8
  return Math.trunc(adjustedScaledValue02) / factor02
}

const grid02FormatTruncatedQuoteValue02 = (value02, precision02 = 2) => {
  if (!Number.isFinite(value02)) return '--'
  const truncatedValue02 = grid02TruncateToDecimals02(value02, precision02)
  return truncatedValue02.toFixed(precision02)
}

const grid02BuildCompactQuoteApproxText02 = (lowValue02, highValue02) => {
  if (!Number.isFinite(lowValue02) || !Number.isFinite(highValue02)) return ''
  const lowText02 = grid02FormatTruncatedQuoteValue02(lowValue02, 2)
  const highText02 = grid02FormatTruncatedQuoteValue02(highValue02, 2)
  if (lowText02 === '--' || highText02 === '--') return ''
  if (lowText02 === highText02) {
    return tGlobal('plan.grid_common.approx_quote_amount', { p0: lowText02 })
  }
  return tGlobal('plan.grid_common.approx_quote_range', { p0: lowText02, p1: highText02 })
}

const grid02CeilToDecimals02 = (value02, precision02 = 2) => {
  if (!Number.isFinite(value02) || value02 <= 0) return 0
  const safePrecision02 = Math.max(0, Math.min(8, Number(precision02) || 0))
  const factor02 = 10 ** safePrecision02
  return Math.ceil((value02 - 1e-10) * factor02) / factor02
}

const grid02FormatQuoteCeilText02 = (value02, precision02 = 2) => {
  if (!Number.isFinite(value02) || value02 <= 0) return ''
  const safePrecision02 = Math.max(0, Math.min(8, Number(precision02) || 0))
  const ceiledValue02 = grid02CeilToDecimals02(value02, safePrecision02)
  return ceiledValue02.toFixed(safePrecision02)
}

const grid02FormatPercent02 = (value02) => {
  if (!Number.isFinite(value02)) return '--'
  return `${grid02TruncateToDecimals02(value02, 2).toFixed(2)}%`
}

const grid02FocusAndSelectInput02 = (event02) => {
  const input02 = event02.currentTarget?.querySelector('input')
  if (!input02) return
  input02.focus()
  setTimeout(() => {
    input02.select()
  }, 0)
}

const grid02ToggleTriggerCondition02 = () => {
  grid02TriggerCondition02.value = grid02TriggerCondition02.value === '>=' ? '<=' : '>='
}

const grid02PmTriggerPriceTypeLabel02 = computed(() =>
  getPmActivationPriceTypeLabel(grid02PmTriggerPriceType02.value),
)

const grid02TogglePmTriggerPriceType02 = () => {
  const normalized02 = normalizePmActivationPriceType(grid02PmTriggerPriceType02.value)
  grid02PmTriggerPriceType02.value = normalized02 === 'MID' ? 'LAST' : 'MID'
}

const grid02HasPriceTrigger02 = computed(
  () => String(grid02TriggerPrice02.value ?? '').trim() !== '',
)

const grid02RsiPlaceholder02 = computed(() => {
  if (grid02RsiTriggerEnabled02.value) {
    return tGlobal('plan.plan_grid02.placeholder.required')
  }
  if (grid02RsiCondition02.value === '>=') {
    return tGlobal('plan.plan_grid02.placeholder.rsi_recommendation_greater_70')
  }
  if (grid02RsiCondition02.value === '<=') {
    return tGlobal('plan.plan_grid02.placeholder.rsi_recommendation_less_30')
  }
  return ''
})

const grid02IsRsiTriggerCheckboxDisabled02 = computed(() => grid02PriceTriggerEnabled02.value)

const grid02IsPriceTriggerCheckboxDisabled02 = computed(() => grid02RsiTriggerEnabled02.value)

const grid02IsRsiModeDisabled02 = computed(
  () => !grid02RsiTriggerEnabled02.value || grid02IsRsiTriggerCheckboxDisabled02.value,
)

const grid02IsRsiThresholdDisabled02 = computed(
  () => !grid02RsiTriggerEnabled02.value || grid02IsRsiTriggerCheckboxDisabled02.value,
)

const grid02IsRsiTimeframeDisabled02 = computed(
  () => !grid02RsiTriggerEnabled02.value || grid02IsRsiTriggerCheckboxDisabled02.value,
)

const grid02ToggleRsiCondition02 = () => {
  if (grid02IsRsiModeDisabled02.value) return
  grid02RsiCondition02.value = grid02RsiCondition02.value === '>=' ? '<=' : '>='
}

const grid02ToggleRsiTriggerEnabled02 = () => {
  if (grid02IsRsiTriggerCheckboxDisabled02.value && !grid02RsiTriggerEnabled02.value) return
  if (grid02RsiTriggerEnabled02.value) {
    grid02RsiThreshold02.value = ''
  }
  grid02RsiTriggerEnabled02.value = !grid02RsiTriggerEnabled02.value
}

const grid02TogglePriceTriggerEnabled02 = () => {
  if (grid02IsPriceTriggerCheckboxDisabled02.value && !grid02PriceTriggerEnabled02.value) return
  if (grid02PriceTriggerEnabled02.value) {
    grid02TriggerPrice02.value = ''
  }
  grid02PriceTriggerEnabled02.value = !grid02PriceTriggerEnabled02.value
}

const grid02HandleSymbolTabComplete02 = () => {
  emit('handleTabComplete', {
    ...grid02BuildTradePairControlPayload02(POSITION_SCENE_KEYS.TAB_COMPLETE),
    autoComplete: true,
  })
}

watch(
  [() => props.hyperliquidSubmitBlocked, () => props.hyperliquidDexType],
  ([blocked, dexType], [prevBlocked, prevDexType]) => {
    const nextDexType = String(dexType || '')
      .trim()
      .toLowerCase()
    if (blocked || !nextDexType) return
    const becameConfirmed = Boolean(prevBlocked) && !blocked
    const changedConfirmedDex =
      !blocked &&
      String(prevDexType || '')
        .trim()
        .toLowerCase() !== nextDexType
    if (!becameConfirmed && !changedConfirmedDex) return
    emit('refreshSymbolData', grid02BuildTradePairControlPayload02(POSITION_SCENE_KEYS.HL_CONFIRM_SUBNET))
  },
)

const grid02SyncInputElementText02 = (event02, nextText02) => {
  const input02 = event02?.target
  if (input02 && input02.value !== nextText02) {
    input02.value = nextText02
  }
}

const grid02NormalizePmCentsInputEvent02 = (event02) => {
  const nextText02 = normalizePmCentsInputText(event02?.target?.value)
  grid02SyncInputElementText02(event02, nextText02)
  return nextText02
}

const grid02NormalizePmCentsBlurEvent02 = (event02, fallbackValue02) => {
  const nextText02 = normalizePmCentsBlurText(event02?.target?.value ?? fallbackValue02)
  grid02SyncInputElementText02(event02, nextText02)
  return nextText02
}

const grid02HandleTriggerPriceInput02 = (event02) => {
  grid02TriggerPrice02.value = grid02NormalizePmCentsInputEvent02(event02)
}

const grid02NormalizeTriggerPriceBlur02 = (event02) => {
  grid02TriggerPrice02.value = grid02NormalizePmCentsBlurEvent02(
    event02,
    grid02TriggerPrice02.value,
  )
}

const grid02HandlePriceLowerInput02 = (event02) => {
  const nextText02 = grid02NormalizePmCentsInputEvent02(event02)
  grid02PriceLower02.value = nextText02
}

const grid02NormalizePriceLowerBlur02 = (event02) => {
  grid02PriceLower02.value = grid02NormalizePmCentsBlurEvent02(event02, grid02PriceLower02.value)
}

const grid02HandlePriceUpperInput02 = (event02) => {
  const nextText02 = grid02NormalizePmCentsInputEvent02(event02)
  grid02PriceUpper02.value = nextText02
}

const grid02NormalizePriceUpperBlur02 = (event02) => {
  grid02PriceUpper02.value = grid02NormalizePmCentsBlurEvent02(event02, grid02PriceUpper02.value)
}

const grid02HandleTakeProfitValueInput02 = (event02) => {
  if (grid02TakeProfitMode02.value === 'PRICE') {
    grid02TakeProfitValue02.value = grid02NormalizePmCentsInputEvent02(event02)
    return
  }
  const nextText02 = grid02NormalizePositiveDecimalText02(event02?.target?.value)
  grid02SyncInputElementText02(event02, nextText02)
  grid02TakeProfitValue02.value = nextText02
}

const grid02NormalizeTakeProfitValueBlur02 = (event02) => {
  if (grid02TakeProfitMode02.value !== 'PRICE') return
  grid02TakeProfitValue02.value = grid02NormalizePmCentsBlurEvent02(
    event02,
    grid02TakeProfitValue02.value,
  )
}

const grid02HandleStopLossValueInput02 = (event02) => {
  if (grid02StopLossMode02.value === 'PRICE') {
    grid02StopLossValue02.value = grid02NormalizePmCentsInputEvent02(event02)
    return
  }
  const nextText02 = grid02NormalizePositiveDecimalText02(event02?.target?.value)
  grid02SyncInputElementText02(event02, nextText02)
  grid02StopLossValue02.value = nextText02
}

const grid02NormalizeStopLossValueBlur02 = (event02) => {
  if (grid02StopLossMode02.value !== 'PRICE') return
  grid02StopLossValue02.value = grid02NormalizePmCentsBlurEvent02(
    event02,
    grid02StopLossValue02.value,
  )
}

const grid02HandleInvestmentInput02 = (event02) => {
  grid02Investment02.value = grid02NormalizePositiveDecimalText02(event02.target.value)
}

const grid02NormalizeRsiThresholdText02 = (value02) => {
  let text02 = String(value02 ?? '').replace(/[^\d.]/g, '')
  if (!text02 || text02 === '.') return ''
  const dotIndex02 = text02.indexOf('.')
  if (dotIndex02 !== -1) {
    text02 = text02.slice(0, dotIndex02 + 1) + text02.slice(dotIndex02 + 1).replace(/\./g, '')
  }
  const numeric02 = Number(text02)
  if (!Number.isFinite(numeric02)) return ''
  const clamped02 = Math.min(100, Math.max(0, numeric02))
  return Number.isInteger(clamped02) ? String(clamped02) : String(clamped02)
}

const grid02HandleRsiThresholdInput02 = (event02) => {
  const normalizedValue02 = grid02NormalizeRsiThresholdText02(event02.target.value)
  if (event02?.target && event02.target.value !== normalizedValue02) {
    event02.target.value = normalizedValue02
  }
  grid02RsiThreshold02.value = normalizedValue02
}

const grid02HandleInvestmentTabFill02 = () => {
  if (!grid02MinimumInvestmentDisplay02.value) return
  grid02Investment02.value = grid02MinimumInvestmentDisplay02.value
}

const grid02HandleGridCountInput02 = (event02) => {
  grid02GridCount02.value = grid02NormalizePositiveIntegerText02(event02.target.value)
}

const grid02QuoteCurrency02 = computed(() => 'USDC')
const grid02BaseSymbol02 = computed(
  () =>
    grid02SelectedOutcomeLabel02.value ||
    grid02SelectedOutcomeSide02.value ||
    tGlobal('ui.backend.text.unit_shares'),
)
const grid02CentsTextToAxisPriceNumber02 = (value02) => {
  const normalized02 = convertPmCentsTextToPrice(value02)
  const parsed02 = Number.parseFloat(normalized02)
  return Number.isFinite(parsed02) ? parsed02 : 0
}
const grid02FormatAxisPriceCentsText02 = (value02, fallback02 = '--') => {
  const text02 = formatPmCentsConfirmText(value02, { fallback: fallback02, allowZero: false })
  const centSymbol02 = getPmCentSymbol()
  if (!centSymbol02 || text02 === fallback02 || !text02.endsWith(centSymbol02)) return text02
  return `${text02.slice(0, -centSymbol02.length)} ${centSymbol02}`
}
const grid02LowerPriceValue02 = computed(() =>
  grid02CentsTextToAxisPriceNumber02(grid02PriceLower02.value),
)
const grid02UpperPriceValue02 = computed(() =>
  grid02CentsTextToAxisPriceNumber02(grid02PriceUpper02.value),
)
const grid02GridCountValue02 = computed(() => {
  const count02 = Math.floor(grid02ParseNumber02(grid02GridCount02.value))
  return count02 > 0 ? count02 : 0
})

const grid02StepSizeValue02 = computed(() => {
  if (!grid02HasVerifiedMarket02.value) return 0
  return grid02IsHyperliquidProvider02.value
    ? PLAN_GRID02_HL_PM_STEP_SIZE02
    : PLAN_GRID02_POLY_PM_STEP_SIZE02
})
const grid02MinSizeValue02 = computed(() => {
  if (!grid02HasVerifiedMarket02.value || grid02IsHyperliquidProvider02.value) return 0
  return PLAN_GRID02_POLY_PM_MIN_SIZE02
})
const grid02ResolvedMinNotionalValue02 = computed(() =>
  grid02IsHyperliquidProvider02.value ? PLAN_GRID02_HL_PM_MIN_NOTIONAL02 : 0,
)
const grid02ResolvedMinSizeValue02 = computed(() => grid02MinSizeValue02.value)
const grid02ContractSizeValue02 = computed(() => PLAN_GRID02_PM_CONTRACT_SIZE02)

const grid02IsRangeReady02 = computed(
  () =>
    grid02LowerPriceValue02.value > 0 &&
    grid02UpperPriceValue02.value > 0 &&
    grid02UpperPriceValue02.value > grid02LowerPriceValue02.value &&
    grid02GridCountValue02.value > 0,
)

const grid02HasRangeError02 = computed(
  () =>
    grid02LowerPriceValue02.value > 0 &&
    grid02UpperPriceValue02.value > 0 &&
    grid02LowerPriceValue02.value >= grid02UpperPriceValue02.value,
)

const grid02IsCreateBehaviorLocked02 = computed(() => grid02GridType02.value === 'NEUTRAL')
const grid02IsTerminateBehaviorLocked02 = computed(() => false)

const grid02CreateBehaviorModel02 = computed({
  get() {
    if (grid02IsCreateBehaviorLocked02.value) return 'NONE'
    return grid02NormalizeCreateBehaviorValue02(grid02CreateBehavior02.value)
  },
  set(nextValue02) {
    if (grid02IsCreateBehaviorLocked02.value) return
    grid02CreateBehavior02.value = grid02NormalizeCreateBehaviorValue02(nextValue02)
  },
})

const grid02ShouldShowLatestPricePreview02 = computed(
  () => grid02IsPolymarketProvider02.value && grid02CreateBehaviorModel02.value === 'MARKET',
)
const grid02SelectedAccountName02 = computed(
  () => String(props.selectedAccount || '').split('/')[1] || '',
)
const grid02LatestPrice02 = ref('')
const grid02LatestPriceParts02 = computed(() => buildPmPriceSuffixParts(grid02LatestPrice02.value))
const grid02LatestPriceSuffixText02 = computed(() =>
  grid02LatestPriceParts02.value.suffix ? ` ${grid02LatestPriceParts02.value.suffix}` : '',
)
let grid02LatestPricePollingTimer02 = null
let grid02LatestPriceRequestSeq02 = 0

const grid02StopLatestPricePolling02 = () => {
  if (grid02LatestPricePollingTimer02) {
    window.clearInterval(grid02LatestPricePollingTimer02)
    grid02LatestPricePollingTimer02 = null
  }
}

const grid02ResetLatestPrice02 = () => {
  grid02LatestPriceRequestSeq02 += 1
  grid02LatestPrice02.value = ''
}

const grid02RefreshLatestPrice02 = async () => {
  const tokenId02 = String(grid02SelectedTokenId02.value || '').trim()
  if (!tokenId02 || !grid02ShouldShowLatestPricePreview02.value) {
    grid02ResetLatestPrice02()
    return
  }

  const requestSeq02 = ++grid02LatestPriceRequestSeq02
  try {
    const res02 = await api.get('/pm/price', {
      params: {
        event_identifier: tokenId02,
        account: grid02SelectedAccountName02.value || undefined,
        provider_id: grid02PmProviderId02.value || undefined,
        outcome_side: undefined,
        price_type: 'MID',
        scene: 'PLAN_GRID02_MID_PRICE_PREVIEW',
        context_label: 'GRID02',
      },
      timeout: 3000,
    })
    if (requestSeq02 !== grid02LatestPriceRequestSeq02) return
    const nextPrice02 = Number(
      res02?.data?.price ?? res02?.data?.reference_price ?? res02?.data?.midpoint ?? 0,
    )
    grid02LatestPrice02.value =
      Number.isFinite(nextPrice02) && nextPrice02 > 0 ? String(nextPrice02) : ''
  } catch {
    if (requestSeq02 === grid02LatestPriceRequestSeq02 && !grid02LatestPrice02.value) {
      grid02LatestPrice02.value = ''
    }
  }
}

const grid02StartLatestPricePolling02 = () => {
  grid02StopLatestPricePolling02()
  if (!grid02ShouldShowLatestPricePreview02.value || !grid02SelectedTokenId02.value) {
    grid02ResetLatestPrice02()
    return
  }

  void grid02RefreshLatestPrice02()
  grid02LatestPricePollingTimer02 = window.setInterval(
    grid02RefreshLatestPrice02,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.LIVE_PRICE),
  )
}

watch(
  [grid02ShouldShowLatestPricePreview02, grid02SelectedTokenId02, () => props.selectedAccount],
  () => {
    grid02ResetLatestPrice02()
    grid02StartLatestPricePolling02()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  grid02StopLatestPricePolling02()
  grid02ResetLatestPrice02()
})

const grid02RefreshPmRuntime02 = () => {
  const currentTokenId02 = grid02SelectedTokenId02.value
  if (currentTokenId02 && grid02ShouldShowLatestPricePreview02.value) {
    grid02ResetLatestPrice02()
    grid02StartLatestPricePolling02()
    return
  }
  grid02PmIdentifierPickerResetKey02.value += 1
  grid02HandlePmIdentifierCleared02()
}

const grid02CreateBehaviorLogicText02 = computed(() => {
  if (grid02GridType02.value === 'LONG')
    return tGlobal('plan.plan_grid02.tooltip.create_behavior_qty_logic_long')
  if (grid02GridType02.value === 'SHORT')
    return tGlobal('plan.plan_grid02.tooltip.create_behavior_qty_logic_short')
  return ''
})

const grid02CreateBehaviorExampleText02 = computed(() => {
  if (grid02GridType02.value === 'LONG')
    return tGlobal('plan.plan_grid02.tooltip.create_behavior_qty_logic_example_long')
  if (grid02GridType02.value === 'SHORT')
    return tGlobal('plan.plan_grid02.tooltip.create_behavior_qty_logic_example_short')
  return ''
})

const grid02LinePrices02 = computed(() => {
  if (!grid02IsRangeReady02.value) return []
  const count02 = grid02GridCountValue02.value
  const lower02 = grid02LowerPriceValue02.value
  const upper02 = grid02UpperPriceValue02.value

  if (grid02Distribution02.value === 'GEOM') {
    const ratio02 = (upper02 / lower02) ** (1 / count02)
    return Array.from({ length: count02 + 1 }, (_, index02) =>
      grid02NormalizePriceToSignificantDigits02(lower02 * ratio02 ** index02),
    )
  }

  const step02 = (upper02 - lower02) / count02
  return Array.from({ length: count02 + 1 }, (_, index02) =>
    grid02NormalizePriceToSignificantDigits02(lower02 + step02 * index02),
  )
})

const grid02InvestmentValue02 = computed(() => grid02ParseNumber02(grid02Investment02.value))
const grid02TotalInvestmentValue02 = computed(() => {
  if (grid02InvestmentValue02.value <= 0) return 0
  return grid02InvestmentValue02.value
})

const grid02QtyIncrement02 = computed(() => grid02StepSizeValue02.value)
const grid02HasMarketRules02 = computed(() => {
  if (!grid02HasVerifiedMarket02.value) return false
  if (grid02StepSizeValue02.value <= 0) return false
  return grid02ResolvedMinSizeValue02.value > 0 || grid02ResolvedMinNotionalValue02.value > 0
})
const grid02QtyPrecision02 = computed(() => grid02GetPrecision02(grid02QtyIncrement02.value))

const grid02RoundCoinQtyDown02 = (rawCoinQty02) => {
  if (!Number.isFinite(rawCoinQty02) || rawCoinQty02 <= 0) return 0
  if (grid02StepSizeValue02.value <= 0) return rawCoinQty02
  return (
    Math.floor((rawCoinQty02 + 1e-10) / grid02StepSizeValue02.value) * grid02StepSizeValue02.value
  )
}

const grid02RoundCoinQtyUp02 = (rawCoinQty02) => {
  if (!Number.isFinite(rawCoinQty02) || rawCoinQty02 <= 0) return 0
  if (grid02StepSizeValue02.value <= 0) return rawCoinQty02
  return Math.ceil(rawCoinQty02 / grid02StepSizeValue02.value - 1e-10) * grid02StepSizeValue02.value
}

const grid02RequiredQtyForPrice02 = (price02) => {
  if (!grid02HasMarketRules02.value) return 0
  let requiredQty02 = grid02QtyIncrement02.value
  if (grid02ResolvedMinSizeValue02.value > 0) {
    requiredQty02 = Math.max(requiredQty02, grid02RoundCoinQtyUp02(grid02ResolvedMinSizeValue02.value))
  }
  if (grid02ResolvedMinNotionalValue02.value > 0) {
    if (!Number.isFinite(price02) || price02 <= 0) return 0
    requiredQty02 = Math.max(
      requiredQty02,
      grid02RoundCoinQtyUp02(grid02ResolvedMinNotionalValue02.value / price02),
    )
  }
  return requiredQty02
}

const grid02ResolveOpenLineFundPrice02 = (axisPrice02, familySide02) => {
  if (!Number.isFinite(axisPrice02) || axisPrice02 <= 0) return 0
  if (String(familySide02 || '').toUpperCase() !== 'SHORT') return axisPrice02
  return Math.max(0, grid02NormalizePriceToSignificantDigits02(1 - axisPrice02))
}

const grid02BuildLineOrder02 = (axisPrice02, familySide02) => ({
  axisPrice02,
  familySide02,
  fundPrice02: grid02ResolveOpenLineFundPrice02(axisPrice02, familySide02),
})

const grid02BuildNeutralOpenLineOrders02 = (linePrices02, emptyIndex02) => {
  const orders02 = []
  for (let index02 = 0; index02 < linePrices02.length - 1; index02 += 1) {
    if (index02 < emptyIndex02) {
      orders02.push(grid02BuildLineOrder02(linePrices02[index02], 'LONG'))
    } else {
      orders02.push(grid02BuildLineOrder02(linePrices02[index02 + 1], 'SHORT'))
    }
  }
  return orders02
}

const grid02BuildRequirementState02 = (openLineOrders02, emptyIndex02 = -1) => {
  const normalizedOpenLineOrders02 = Array.isArray(openLineOrders02)
    ? openLineOrders02.filter(
        (order02) =>
          Number.isFinite(order02?.axisPrice02) &&
          order02.axisPrice02 > 0 &&
          Number.isFinite(order02?.fundPrice02) &&
          order02.fundPrice02 > 0,
      )
    : []
  const normalizedOpenLinePrices02 = normalizedOpenLineOrders02.map(
    (order02) => order02.axisPrice02,
  )
  const openLineSum02 = normalizedOpenLineOrders02.reduce(
    (sum02, order02) => sum02 + order02.fundPrice02,
    0,
  )
  const requiredPerOrderQty02 = normalizedOpenLineOrders02.reduce((maxQty02, order02) => {
    const requiredQty02 = grid02RequiredQtyForPrice02(order02.fundPrice02)
    return requiredQty02 > maxQty02 ? requiredQty02 : maxQty02
  }, 0)
  const fullOrderRequirement02 =
    requiredPerOrderQty02 > 0 && openLineSum02 > 0 ? requiredPerOrderQty02 * openLineSum02 : 0

  return {
    emptyIndex02,
    openLinePrices02: normalizedOpenLinePrices02,
    openLineSum02,
    requiredPerOrderQty02,
    fullOrderRequirementRaw02: fullOrderRequirement02,
    fullOrderRequirement02: grid02CeilToDecimals02(fullOrderRequirement02, 2),
  }
}

const grid02RequirementStates02 = computed(() => {
  const linePrices02 = grid02LinePrices02.value
  if (linePrices02.length < 2) return []

  if (grid02GridType02.value === 'LONG') {
    const orders02 = linePrices02
      .slice(0, -1)
      .map((price02) => grid02BuildLineOrder02(price02, 'LONG'))
    return [grid02BuildRequirementState02(orders02, linePrices02.length - 1)]
  }

  if (grid02GridType02.value === 'SHORT') {
    const orders02 = linePrices02
      .slice(1)
      .map((price02) => grid02BuildLineOrder02(price02, 'SHORT'))
    return [grid02BuildRequirementState02(orders02, 0)]
  }

  return linePrices02.map((_, emptyIndex02) =>
    grid02BuildRequirementState02(
      grid02BuildNeutralOpenLineOrders02(linePrices02, emptyIndex02),
      emptyIndex02,
    ),
  )
})

const grid02RequirementBasisState02 = computed(() => {
  const states02 = grid02RequirementStates02.value.filter(
    (state02) => state02.openLinePrices02.length > 0 && state02.openLineSum02 > 0,
  )
  if (states02.length === 0) return grid02BuildRequirementState02([], -1)

  return states02.reduce((bestState02, currentState02) => {
    if (currentState02.fullOrderRequirement02 > bestState02.fullOrderRequirement02 + 1e-10) {
      return currentState02
    }

    if (
      Math.abs(currentState02.fullOrderRequirement02 - bestState02.fullOrderRequirement02) <= 1e-10
    ) {
      if (
        currentState02.fullOrderRequirementRaw02 >
        bestState02.fullOrderRequirementRaw02 + 1e-10
      ) {
        return currentState02
      }

      if (currentState02.requiredPerOrderQty02 > bestState02.requiredPerOrderQty02 + 1e-10) {
        return currentState02
      }

      if (
        Math.abs(currentState02.requiredPerOrderQty02 - bestState02.requiredPerOrderQty02) <=
          1e-10 &&
        currentState02.openLineSum02 > bestState02.openLineSum02 + 1e-10
      ) {
        return currentState02
      }
    }

    return bestState02
  })
})

const grid02RequirementOpenLineSum02 = computed(
  () => grid02RequirementBasisState02.value.openLineSum02,
)
const grid02MinimumPerOrderQtyValue02 = computed(
  () => grid02RequirementBasisState02.value.requiredPerOrderQty02,
)
const grid02FullOrderRequirementValue02 = computed(
  () => grid02RequirementBasisState02.value.fullOrderRequirement02,
)
const grid02MinimumInvestmentValue02 = computed(() => {
  if (grid02FullOrderRequirementValue02.value <= 0) return 0
  return grid02CeilToDecimals02(grid02FullOrderRequirementValue02.value, 2)
})
const grid02MinimumInvestmentDisplay02 = computed(() =>
  grid02FormatQuoteCeilText02(grid02MinimumInvestmentValue02.value, 2),
)
const grid02MinimumInvestmentCompareValue02 = computed(() =>
  grid02ParseNumber02(grid02MinimumInvestmentDisplay02.value),
)
const grid02SuggestedMarginSourceInvestmentValue02 = computed(() => {
  if (grid02MinimumInvestmentCompareValue02.value > 0) {
    if (grid02InvestmentValue02.value <= 0) return grid02MinimumInvestmentCompareValue02.value
    return Math.max(grid02InvestmentValue02.value, grid02MinimumInvestmentCompareValue02.value)
  }
  return grid02InvestmentValue02.value > 0 ? grid02InvestmentValue02.value : 0
})
const grid02InvestmentPlaceholder02 = computed(() => {
  if (grid02MinimumInvestmentDisplay02.value) {
    return `≥ ${grid02MinimumInvestmentDisplay02.value}`
  }
  return tGlobal('plan.plan_grid02.placeholder.investment_amount')
})
const grid02MinimumInvestmentText02 = computed(() => {
  if (!grid02MinimumInvestmentDisplay02.value) return ''
  return tGlobal('plan.plan_grid02.tooltip.minimum_investment_param0_param1', {
    p0: grid02MinimumInvestmentDisplay02.value,
    p1: grid02QuoteCurrency02.value,
  })
})
const grid02HasInvestmentError02 = computed(() => {
  if (grid02InvestmentValue02.value <= 0 || grid02MinimumInvestmentCompareValue02.value <= 0) {
    return false
  }
  return grid02InvestmentValue02.value + 1e-10 < grid02MinimumInvestmentCompareValue02.value
})

const grid02PerOrderQtyValue02 = computed(() => {
  if (!grid02HasMarketRules02.value) return 0
  if (grid02TotalInvestmentValue02.value <= 0 || grid02RequirementOpenLineSum02.value <= 0) return 0
  const rawCoinQty02 = grid02TotalInvestmentValue02.value / grid02RequirementOpenLineSum02.value
  return grid02RoundCoinQtyDown02(rawCoinQty02)
})

const grid02OpenLineFundPrices02 = computed(() => {
  const linePrices02 = grid02LinePrices02.value
  if (linePrices02.length < 2) return []

  if (grid02GridType02.value === 'LONG') {
    return linePrices02
      .slice(0, -1)
      .map((price02) => grid02ResolveOpenLineFundPrice02(price02, 'LONG'))
      .filter((price02) => Number.isFinite(price02) && price02 > 0)
  }

  if (grid02GridType02.value === 'SHORT') {
    return linePrices02
      .slice(1)
      .map((price02) => grid02ResolveOpenLineFundPrice02(price02, 'SHORT'))
      .filter((price02) => Number.isFinite(price02) && price02 > 0)
  }

  return []
})

const grid02MinimumLineAllocatedValue02 = computed(() => {
  if (grid02PerOrderQtyValue02.value <= 0 || grid02OpenLineFundPrices02.value.length === 0) {
    return 0
  }
  return grid02PerOrderQtyValue02.value * Math.min(...grid02OpenLineFundPrices02.value)
})

const grid02PerOrderQtyAmountText02 = computed(() => {
  if (grid02PerOrderQtyValue02.value <= 0 || !grid02BaseSymbol02.value) return '--'
  return grid02FormatNumber02(grid02PerOrderQtyValue02.value, grid02QtyPrecision02.value)
})

const grid02ResolveOppositeOutcomeSide02 = (value02) => {
  const normalized02 = grid02NormalizeBaseSymbol02(value02)
  if (normalized02 === 'YES') return 'NO'
  if (normalized02 === 'NO') return 'YES'
  return ''
}

const grid02ResolveOutcomeLabelBySide02 = (side02) => {
  const normalized02 = grid02NormalizeBaseSymbol02(side02)
  if (normalized02 === 'YES') return String(grid02PmOutcomeLabels02.value.left || 'YES').trim()
  if (normalized02 === 'NO') return String(grid02PmOutcomeLabels02.value.right || 'NO').trim()
  return ''
}

const grid02PerOrderQtyUnitParts02 = computed(() => {
  if (grid02PerOrderQtyValue02.value <= 0) return []

  const primaryText02 = String(grid02BaseSymbol02.value || '').trim()
  if (!primaryText02) return []

  const primarySide02 =
    grid02NormalizeBaseSymbol02(grid02SelectedOutcomeSide02.value) ||
    grid02NormalizeBaseSymbol02(primaryText02)
  const parts02 = [
    {
      text02: primaryText02,
      toneClass02: grid02ResolveOutcomeToneClass02(primarySide02 || primaryText02),
    },
  ]

  if (grid02GridType02.value !== 'NEUTRAL') return parts02

  const oppositeSide02 = grid02ResolveOppositeOutcomeSide02(primarySide02)
  const oppositeText02 = grid02ResolveOutcomeLabelBySide02(oppositeSide02)
  if (!oppositeText02) return parts02

  parts02.push({
    text02: oppositeText02,
    toneClass02: grid02ResolveOutcomeToneClass02(oppositeSide02),
  })
  return parts02
})

const grid02PerOrderQtyUnitText02 = computed(() =>
  grid02PerOrderQtyUnitParts02.value.map((part02) => part02.text02).join(' / '),
)

const grid02PerOrderQtyText02 = computed(() => {
  if (grid02PerOrderQtyAmountText02.value === '--' || !grid02PerOrderQtyUnitText02.value) {
    return '--'
  }
  return `${grid02PerOrderQtyAmountText02.value} ${grid02PerOrderQtyUnitText02.value}`
})

const grid02PerOrderQtyQuoteRangeText02 = computed(() => {
  if (
    grid02PerOrderQtyValue02.value <= 0 ||
    grid02LowerPriceValue02.value <= 0 ||
    grid02UpperPriceValue02.value <= 0 ||
    !grid02QuoteCurrency02.value
  ) {
    return ''
  }

  const lowQuoteValue02 = grid02PerOrderQtyValue02.value * grid02LowerPriceValue02.value
  const highQuoteValue02 = grid02PerOrderQtyValue02.value * grid02UpperPriceValue02.value
  return grid02BuildCompactQuoteApproxText02(lowQuoteValue02, highQuoteValue02)
})

const grid02PerOrderQtyDisplayText02 = computed(() => {
  if (grid02PerOrderQtyText02.value === '--') return '--'
  if (!grid02PerOrderQtyQuoteRangeText02.value) return grid02PerOrderQtyText02.value
  return `${grid02PerOrderQtyQuoteRangeText02.value} ${grid02PerOrderQtyText02.value}`
})

const grid02PerOrderQtyApproxText02 = computed(() => grid02PerOrderQtyQuoteRangeText02.value)

const grid02LatestAxisPriceValue02 = computed(() => {
  const parsedPrice02 = Number.parseFloat(String(grid02LatestPrice02.value ?? '').trim())
  if (!Number.isFinite(parsedPrice02) || parsedPrice02 <= 0) return 0
  const normalizedPrice02 = parsedPrice02 > 1 ? parsedPrice02 / 100 : parsedPrice02
  return normalizedPrice02 > 0 && normalizedPrice02 < 1 ? normalizedPrice02 : 0
})

const grid02CreateMarketStartupIntervalCount02 = computed(() => {
  if (grid02CreateBehaviorModel02.value !== 'MARKET') return 0
  if (!['LONG', 'SHORT'].includes(grid02GridType02.value)) return 0
  if (grid02LatestAxisPriceValue02.value <= 0 || grid02LinePrices02.value.length < 2) return 0

  let count02 = 0
  for (let index02 = 0; index02 < grid02LinePrices02.value.length - 1; index02 += 1) {
    const lowerPrice02 = grid02LinePrices02.value[index02]
    const upperPrice02 = grid02LinePrices02.value[index02 + 1]
    if (grid02GridType02.value === 'LONG' && lowerPrice02 > grid02LatestAxisPriceValue02.value + 1e-10) {
      count02 += 1
    }
    if (grid02GridType02.value === 'SHORT' && upperPrice02 < grid02LatestAxisPriceValue02.value - 1e-10) {
      count02 += 1
    }
  }
  return count02
})

const grid02CreateMarketStartupNotionalValue02 = computed(() => {
  if (
    grid02PerOrderQtyValue02.value <= 0 ||
    grid02CreateMarketStartupIntervalCount02.value <= 0 ||
    grid02LatestAxisPriceValue02.value <= 0
  ) {
    return 0
  }

  const takerPrice02 =
    grid02GridType02.value === 'SHORT'
      ? Math.max(0, 1 - grid02LatestAxisPriceValue02.value)
      : grid02LatestAxisPriceValue02.value
  if (takerPrice02 <= 0) return 0
  return (
    grid02PerOrderQtyValue02.value * grid02CreateMarketStartupIntervalCount02.value * takerPrice02
  )
})

const grid02CreateMarketTakerMinNotionalGuardReason02 = computed(() => {
  if (!grid02IsPolymarketProvider02.value) return ''
  if (grid02CreateBehaviorModel02.value !== 'MARKET') return ''
  if (!['LONG', 'SHORT'].includes(grid02GridType02.value)) return ''
  if (!grid02IsRangeReady02.value || !grid02HasMarketRules02.value) return ''
  if (grid02PerOrderQtyValue02.value <= 0 || grid02MinimumLineAllocatedValue02.value <= 0) return ''
  const minNotional02 = PLAN_GRID02_PM_TAKER_MIN_NOTIONAL02
  if (grid02MinimumLineAllocatedValue02.value + 1e-10 >= minNotional02) {
    return ''
  }
  if (grid02LatestAxisPriceValue02.value <= 0) {
    return tGlobal('plan.plan_grid02.tooltip.create_market_latest_price_required_param0', {
      p0: grid02FormatNumber02(minNotional02, 2),
    })
  }
  if (grid02CreateMarketStartupIntervalCount02.value <= 0) return ''
  if (
    grid02CreateMarketStartupNotionalValue02.value + 1e-10 <
    minNotional02
  ) {
    return tGlobal('plan.plan_grid02.tooltip.create_market_taker_min_notional_param0', {
      p0: grid02FormatNumber02(minNotional02, 2),
    })
  }
  return ''
})

const grid02GridSpacingText02 = computed(() => {
  if (!grid02IsRangeReady02.value || grid02LinePrices02.value.length < 2) return '--'

  if (grid02Distribution02.value === 'GEOM') {
    const spacingList02 = []
    for (let index02 = 1; index02 < grid02LinePrices02.value.length; index02 += 1) {
      const prevPrice02 = grid02LinePrices02.value[index02 - 1]
      const nextPrice02 = grid02LinePrices02.value[index02]
      const spacing02 = nextPrice02 - prevPrice02
      if (Number.isFinite(spacing02) && spacing02 > 0) spacingList02.push(spacing02)
    }

    if (spacingList02.length === 0) return '--'

    const averageSpacing02 =
      spacingList02.reduce((sum02, spacing02) => sum02 + spacing02, 0) / spacingList02.length
    const spacingText02 = grid02FormatAxisPriceCentsText02(averageSpacing02)
    return spacingText02 === '--' ? '--' : `≈ ${spacingText02}`
  }

  const spacing02 =
    (grid02UpperPriceValue02.value - grid02LowerPriceValue02.value) / grid02GridCountValue02.value
  return grid02FormatAxisPriceCentsText02(spacing02)
})

const grid02EffectiveTotalInvestmentValue02 = computed(() => {
  if (!grid02HasMarketRules02.value) return 0
  if (
    grid02SuggestedMarginSourceInvestmentValue02.value <= 0 ||
    grid02RequirementOpenLineSum02.value <= 0
  ) {
    return 0
  }

  const sourceTotalInvestment02 = grid02SuggestedMarginSourceInvestmentValue02.value
  if (sourceTotalInvestment02 <= 0) return 0

  const effectivePerOrderQty02 = grid02RoundCoinQtyDown02(
    sourceTotalInvestment02 / grid02RequirementOpenLineSum02.value,
  )
  if (effectivePerOrderQty02 <= 0) return 0

  return effectivePerOrderQty02 * grid02RequirementOpenLineSum02.value
})

const grid02EffectiveInvestmentValue02 = computed(() => {
  if (grid02EffectiveTotalInvestmentValue02.value <= 0) return 0
  return grid02EffectiveTotalInvestmentValue02.value
})

const grid02StepMetaText02 = computed(() => {
  if (grid02StepSizeValue02.value <= 0) return '--'
  const stepText02 = grid02FormatNumber02(
    grid02StepSizeValue02.value,
    grid02GetPrecision02(grid02StepSizeValue02.value),
  )
  return `${stepText02} ${tGlobal('plan.plan_grid02.text.share_unit')}`
})

const grid02MinSizeMetaText02 = computed(() => {
  if (grid02ResolvedMinSizeValue02.value <= 0) return '--'
  return `${grid02FormatNumber02(grid02ResolvedMinSizeValue02.value, grid02QtyPrecision02.value)} ${tGlobal('plan.plan_grid02.text.share_unit')}`
})

const grid02MinNotionalMetaText02 = computed(() => {
  if (grid02ResolvedMinNotionalValue02.value <= 0) return '--'
  return `${grid02FormatNumber02(grid02ResolvedMinNotionalValue02.value, 2)} ${grid02QuoteCurrency02.value}`
})

const grid02MarketRuleMetaItems02 = computed(() => {
  if (!grid02HasVerifiedMarket02.value) return []
  const items02 = [
    {
      key02: 'step',
      label02: tGlobal('plan.plan_grid02.text.step_size_label'),
      value02: grid02StepMetaText02.value,
    },
  ]
  if (grid02IsHyperliquidProvider02.value) {
    items02.push({
      key02: 'minNotional',
      label02: tGlobal('plan.plan_grid02.text.min_notional_label'),
      value02: grid02MinNotionalMetaText02.value,
    })
  } else {
    items02.push({
      key02: 'minSize',
      label02: tGlobal('plan.plan_grid02.text.min_size_label'),
      value02: grid02MinSizeMetaText02.value,
    })
  }
  return items02.filter((item02) => item02.value02 && item02.value02 !== '--')
})

const grid02NetProfitList02 = computed(() => {
  const linePrices02 = grid02LinePrices02.value
  if (linePrices02.length < 2) return []

  return linePrices02
    .slice(0, -1)
    .map((lowerPrice02, index02) => {
      const upperPrice02 = linePrices02[index02 + 1]
      if (lowerPrice02 <= 0 || upperPrice02 <= lowerPrice02) return null
      return ((upperPrice02 - lowerPrice02) / lowerPrice02) * 100
    })
    .filter((value02) => Number.isFinite(value02))
})

const grid02ProfitFloor02 = computed(() => {
  if (grid02NetProfitList02.value.length === 0) return 0
  return Math.min(...grid02NetProfitList02.value)
})

const grid02ProfitCeiling02 = computed(() => {
  if (grid02NetProfitList02.value.length === 0) return 0
  return Math.max(...grid02NetProfitList02.value)
})

const grid02ProfitDisplay02 = computed(() => {
  if (grid02NetProfitList02.value.length === 0) return '--'
  if (grid02Distribution02.value === 'GEOM') {
    return grid02FormatPercent02(grid02NetProfitList02.value[0])
  }
  return `${grid02FormatPercent02(grid02ProfitFloor02.value)}~${grid02FormatPercent02(grid02ProfitCeiling02.value)}`
})

const grid02QuoteProfitList02 = computed(() => {
  if (
    grid02NetProfitList02.value.length === 0 ||
    grid02PerOrderQtyValue02.value <= 0 ||
    !grid02QuoteCurrency02.value ||
    grid02LinePrices02.value.length < 2
  ) {
    return []
  }

  return grid02LinePrices02.value
    .slice(0, -1)
    .map((lowerPrice02, index02) => {
      const upperPrice02 = grid02LinePrices02.value[index02 + 1]
      if (lowerPrice02 <= 0 || upperPrice02 <= lowerPrice02) return null
      return grid02PerOrderQtyValue02.value * (upperPrice02 - lowerPrice02)
    })
    .filter((value02) => Number.isFinite(value02))
})

const grid02QuoteProfitFloor02 = computed(() => {
  if (grid02QuoteProfitList02.value.length === 0) return 0
  return Math.min(...grid02QuoteProfitList02.value)
})

const grid02QuoteProfitCeiling02 = computed(() => {
  if (grid02QuoteProfitList02.value.length === 0) return 0
  return Math.max(...grid02QuoteProfitList02.value)
})

const grid02ProfitDisplayShouldWarn02 = computed(() => {
  if (grid02QuoteProfitList02.value.length === 0) return false
  return grid02QuoteProfitFloor02.value < 0.01
})

const grid02PerGridProfitQuoteRangeText02 = computed(() => {
  if (grid02QuoteProfitList02.value.length === 0) return ''
  return grid02BuildCompactQuoteApproxText02(
    grid02QuoteProfitFloor02.value,
    grid02QuoteProfitCeiling02.value,
  )
})

const grid02PerGridProfitDisplayText02 = computed(() => {
  if (grid02ProfitDisplay02.value === '--') return '--'
  if (!grid02PerGridProfitQuoteRangeText02.value) return grid02ProfitDisplay02.value
  return `${grid02PerGridProfitQuoteRangeText02.value} ${grid02ProfitDisplay02.value}`
})

const grid02PerGridProfitApproxText02 = computed(() => grid02PerGridProfitQuoteRangeText02.value)

const grid02BuildEstimatedLiqDisplay02 = (price02, operator02) => {
  if (!Number.isFinite(price02)) {
    return {
      operator02: '',
      priceText02: '--',
      text02: '--',
      inRange02: false,
    }
  }

  if (price02 <= 0 && operator02) {
    return {
      operator02,
      priceText02: '0',
      text02: `${operator02} 0`,
      inRange02: false,
    }
  }

  if (price02 <= 0) {
    return {
      operator02: '',
      priceText02: '--',
      text02: '--',
      inRange02: false,
    }
  }

  const normalizedPrice02 = grid02NormalizePriceToSignificantDigits02(price02)
  const priceText02 = grid02FormatPriceText02(normalizedPrice02)
  const inRange02 =
    grid02IsRangeReady02.value &&
    normalizedPrice02 >= grid02LowerPriceValue02.value - 1e-10 &&
    normalizedPrice02 <= grid02UpperPriceValue02.value + 1e-10

  return {
    operator02,
    priceText02,
    text02: `${operator02} ${priceText02}`,
    inRange02,
  }
}

const grid02EstimateLongSideLiqPrice02 = (openLinePrices02) => {
  if (
    grid02InvestmentValue02.value <= 0 ||
    grid02PerOrderQtyValue02.value <= 0 ||
    !Array.isArray(openLinePrices02) ||
    openLinePrices02.length === 0
  ) {
    return 0
  }

  let filledSum02 = 0
  let filledCount02 = 0
  let estimatedPrice02 = 0

  for (let index02 = openLinePrices02.length - 1; index02 >= 0; index02 -= 1) {
    filledSum02 += openLinePrices02[index02]
    filledCount02 += 1
    estimatedPrice02 =
      (filledSum02 - grid02InvestmentValue02.value / grid02PerOrderQtyValue02.value) / filledCount02

    if (index02 === 0) break

    const nextOpenPrice02 = openLinePrices02[index02 - 1]
    if (estimatedPrice02 >= nextOpenPrice02 - 1e-10) {
      break
    }
  }

  return estimatedPrice02
}

const grid02EstimateShortSideLiqPrice02 = (openLinePrices02) => {
  if (
    grid02InvestmentValue02.value <= 0 ||
    grid02PerOrderQtyValue02.value <= 0 ||
    !Array.isArray(openLinePrices02) ||
    openLinePrices02.length === 0
  ) {
    return 0
  }

  let filledSum02 = 0
  let filledCount02 = 0
  let estimatedPrice02 = 0

  for (let index02 = 0; index02 < openLinePrices02.length; index02 += 1) {
    filledSum02 += openLinePrices02[index02]
    filledCount02 += 1
    estimatedPrice02 =
      (filledSum02 + grid02InvestmentValue02.value / grid02PerOrderQtyValue02.value) / filledCount02

    if (index02 === openLinePrices02.length - 1) break

    const nextOpenPrice02 = openLinePrices02[index02 + 1]
    if (estimatedPrice02 <= nextOpenPrice02 + 1e-10) {
      break
    }
  }

  return estimatedPrice02
}

const grid02EstimatedLiqLongDisplay02 = computed(() => {
  if (!['LONG', 'NEUTRAL'].includes(grid02GridType02.value)) {
    return grid02BuildEstimatedLiqDisplay02(0, '')
  }
  if (grid02LinePrices02.value.length < 2) {
    return grid02BuildEstimatedLiqDisplay02(0, '')
  }

  const openLinePrices02 = grid02LinePrices02.value.slice(0, -1)
  return grid02BuildEstimatedLiqDisplay02(grid02EstimateLongSideLiqPrice02(openLinePrices02), '>')
})

const grid02EstimatedLiqShortDisplay02 = computed(() => {
  if (!['SHORT', 'NEUTRAL'].includes(grid02GridType02.value)) {
    return grid02BuildEstimatedLiqDisplay02(0, '')
  }
  if (grid02LinePrices02.value.length < 2) {
    return grid02BuildEstimatedLiqDisplay02(0, '')
  }

  const openLinePrices02 = grid02LinePrices02.value.slice(1)
  return grid02BuildEstimatedLiqDisplay02(grid02EstimateShortSideLiqPrice02(openLinePrices02), '<')
})

const grid02SuggestedMarginValue02 = computed(() => {
  if (
    grid02EffectiveInvestmentValue02.value <= 0 ||
    grid02EffectiveTotalInvestmentValue02.value <= 0
  ) {
    return 0
  }
  return grid02EffectiveInvestmentValue02.value + grid02EffectiveTotalInvestmentValue02.value * 0.05
})

const grid02SuggestedMarginDisplay02 = computed(() => {
  if (grid02SuggestedMarginValue02.value <= 0) {
    return {
      hasValue02: false,
      prefix02: '',
      amount02: '--',
      suffix02: '',
      text02: '--',
    }
  }

  const amountText02 = grid02FormatQuoteValue02(grid02SuggestedMarginValue02.value)
  const currencyText02 = grid02QuoteCurrency02.value

  return {
    hasValue02: true,
    prefix02: '≥',
    amount02: amountText02,
    suffix02: currencyText02,
    text02: tGlobal('plan.plan_grid02.text.suggested_at_least_param0_param1', {
      p0: amountText02,
      p1: currencyText02,
    }),
  }
})

const grid02SummaryRows02 = computed(() => {
  const quoteCurrency02 = grid02QuoteCurrency02.value
  const totalInvestmentText02 =
    grid02TotalInvestmentValue02.value > 0
      ? `${grid02FormatQuoteValue02(grid02TotalInvestmentValue02.value)} ${quoteCurrency02}`
      : '--'

  return {
    totalInvestment02: totalInvestmentText02,
    perOrderQty02: grid02PerOrderQtyText02.value,
    perOrderQtyAmount02: grid02PerOrderQtyAmountText02.value,
    perOrderQtyUnitParts02: grid02PerOrderQtyUnitParts02.value,
    perOrderQtyApprox02: grid02PerOrderQtyApproxText02.value,
    gridSpacing02: grid02GridSpacingText02.value,
    perGridProfit02: grid02ProfitDisplay02.value,
    perGridProfitApprox02: grid02PerGridProfitApproxText02.value,
    suggestedMargin02: grid02SuggestedMarginDisplay02.value.text02,
  }
})

const grid02TakeProfitMeta02 = computed(() => {
  if (grid02TakeProfitMode02.value === 'PRICE') {
    if (grid02GridType02.value === 'SHORT') {
      return {
        prefix02: tGlobal('plan.plan_grid02.text.condition_compare_lte'),
        suffix02: '',
        prefixType02: 'compare',
      }
    }
    if (grid02GridType02.value === 'NEUTRAL') {
      return {
        prefix02: tGlobal('plan.plan_grid02.text.condition_compare_cross_short'),
        suffix02: '',
        prefixType02: 'compare',
      }
    }
    return {
      prefix02: tGlobal('plan.plan_grid02.text.condition_compare_gte'),
      suffix02: '',
      prefixType02: 'compare',
    }
  }
  if (grid02TakeProfitMode02.value === 'PROFIT') {
    return { prefix02: '+', suffix02: 'U', prefixType02: 'sign' }
  }
  if (grid02TakeProfitMode02.value === 'ROI') {
    return { prefix02: '+', suffix02: '%', prefixType02: 'sign' }
  }
  return { prefix02: '', suffix02: '', prefixType02: '' }
})

const grid02StopLossMeta02 = computed(() => {
  if (grid02StopLossMode02.value === 'PRICE') {
    if (grid02GridType02.value === 'SHORT') {
      return {
        prefix02: tGlobal('plan.plan_grid02.text.condition_compare_gte'),
        suffix02: '',
        prefixType02: 'compare',
      }
    }
    if (grid02GridType02.value === 'NEUTRAL') {
      return {
        prefix02: tGlobal('plan.plan_grid02.text.condition_compare_cross_short'),
        suffix02: '',
        prefixType02: 'compare',
      }
    }
    return {
      prefix02: tGlobal('plan.plan_grid02.text.condition_compare_lte'),
      suffix02: '',
      prefixType02: 'compare',
    }
  }
  if (grid02StopLossMode02.value === 'LOSS') {
    return { prefix02: '-', suffix02: 'U', prefixType02: 'sign' }
  }
  if (grid02StopLossMode02.value === 'ROI') {
    return { prefix02: '-', suffix02: '%', prefixType02: 'sign' }
  }
  return { prefix02: '', suffix02: '', prefixType02: '' }
})

const grid02TakeProfitAffixWrapperClass02 = computed(() => [
  {
    'grid02-affix-prefix-compact02': Boolean(grid02TakeProfitMeta02.value.prefix02),
    'grid02-affix-suffix-compact02': Boolean(grid02TakeProfitMeta02.value.suffix02),
  },
])

const grid02StopLossAffixWrapperClass02 = computed(() => [
  {
    'grid02-affix-prefix-compact02': Boolean(grid02StopLossMeta02.value.prefix02),
    'grid02-affix-suffix-compact02': Boolean(grid02StopLossMeta02.value.suffix02),
  },
])

const grid02CanGenerate02 = computed(() => {
  if (grid02PmBlockedReason02.value) return false
  if (props.isSubmitting) return false
  if (grid02RsiTriggerEnabled02.value && String(grid02RsiThreshold02.value ?? '').trim() === '')
    return false
  if (!String(grid02PmIdentifier02.value || '').trim() || !grid02SelectedTokenId02.value)
    return false
  if (!grid02IsRangeReady02.value) return false
  if (!grid02HasMarketRules02.value) return false
  if (!grid02IsTakeProfitExtrasDisabled02.value && !grid02HasTakeProfitValue02.value) return false
  if (!grid02IsStopLossExtrasDisabled02.value && !grid02HasStopLossValue02.value) return false
  if (grid02TotalInvestmentValue02.value <= 0) return false
  if (grid02HasInvestmentError02.value) return false
  if (grid02PerOrderQtyValue02.value <= 0) return false
  if (
    grid02MinimumPerOrderQtyValue02.value > 0 &&
    grid02PerOrderQtyValue02.value + 1e-10 < grid02MinimumPerOrderQtyValue02.value
  ) {
    return false
  }
  if (grid02CreateMarketTakerMinNotionalGuardReason02.value) return false
  if (grid02QuoteProfitList02.value.length > 0 && grid02QuoteProfitFloor02.value < 0.01)
    return false
  return true
})

const grid02GenerateButtonTitle02 = computed(() => {
  if (grid02PmBlockedReason02.value) return grid02PmBlockedReason02.value
  if (grid02RsiTriggerEnabled02.value && String(grid02RsiThreshold02.value ?? '').trim() === '') {
    return tGlobal('plan.plan_grid02.dialog.rsi_threshold_required')
  }
  if (!String(grid02PmIdentifier02.value || '').trim() || !grid02SelectedTokenId02.value) {
    return tGlobal('ui.app.text.prediction_markets_choose_specific_market_first')
  }
  if (!grid02IsRangeReady02.value) return tGlobal('plan.plan_grid02.tooltip.need_valid_range')
  if (!grid02HasMarketRules02.value)
    return tGlobal('plan.plan_grid02.tooltip.fetching_symbol_market_data')
  if (!grid02IsTakeProfitExtrasDisabled02.value && !grid02HasTakeProfitValue02.value) {
    return tGlobal('plan.plan_grid02.dialog.take_profit_value_required')
  }
  if (!grid02IsStopLossExtrasDisabled02.value && !grid02HasStopLossValue02.value) {
    return tGlobal('plan.plan_grid02.dialog.stop_loss_value_required')
  }
  if (grid02HasInvestmentError02.value) {
    return grid02MinimumInvestmentText02.value
  }
  if (grid02TotalInvestmentValue02.value <= 0 || grid02PerOrderQtyValue02.value <= 0) {
    return tGlobal('plan.plan_grid02.tooltip.need_valid_investment')
  }
  if (
    grid02MinimumPerOrderQtyValue02.value > 0 &&
    grid02PerOrderQtyValue02.value + 1e-10 < grid02MinimumPerOrderQtyValue02.value
  ) {
    return (
      grid02MinimumInvestmentText02.value ||
      tGlobal('plan.plan_grid02.tooltip.need_valid_investment')
    )
  }
  if (grid02CreateMarketTakerMinNotionalGuardReason02.value) {
    return grid02CreateMarketTakerMinNotionalGuardReason02.value
  }
  if (grid02QuoteProfitList02.value.length > 0 && grid02QuoteProfitFloor02.value < 0.01) {
    return tGlobal('plan.plan_grid02.tooltip.profit_too_low')
  }
  return tGlobal('plan.plan_grid02.tooltip.generate_stage02_placeholder')
})

const grid02GenerateButtonText02 = computed(() => {
  if (!grid02SelectedTokenId02.value || !grid02IsRangeReady02.value) {
    return tGlobal('plan.plan_grid02.text.generate_strategy_cards')
  }
  if (!grid02HasMarketRules02.value) {
    return tGlobal('plan.plan_grid02.tooltip.fetching_symbol_market_data')
  }
  return tGlobal('plan.plan_grid02.text.generate_strategy_cards')
})

const grid02GenerateButtonClass02 = computed(() => {
  if (grid02GridType02.value === 'SHORT') return 'btn-red'
  if (grid02GridType02.value === 'NEUTRAL') return 'btn-purple'
  return 'btn-green'
})

const grid02ResolveGridTypeLabel02 = (gridType02) => {
  if (gridType02 === 'LONG') return tGlobal('plan.plan_grid02.text.long_grid')
  if (gridType02 === 'SHORT') return tGlobal('plan.plan_grid02.text.short_grid')
  return tGlobal('plan.plan_grid02.text.neutral_grid')
}

const grid02ResolveDistributionLabel02 = (distribution02) => {
  if (distribution02 === 'GEOM') return tGlobal('plan.plan_grid02.text.geometric_grid')
  return tGlobal('plan.plan_grid02.text.arithmetic_grid')
}

const grid02ResolveCreateBehaviorLabel02 = (behavior02) => {
  if (behavior02 === 'MARKET') return tGlobal('plan.plan_grid02.text.create_behavior_market')
  return tGlobal('plan.plan_grid02.text.create_behavior_none')
}

const grid02ResolveExecutionMethodLabel02 = () => {
  return tGlobal('plan.plan_grid02.text.execution_market')
}

const grid02ResolveTerminateBehaviorLabel02 = (behavior02) => {
  if (behavior02 === 'MARKET_CLOSE_ALL') {
    return tGlobal('plan.plan_grid02.text.terminate_behavior_market_close_all')
  }
  return tGlobal('plan.plan_grid02.text.terminate_behavior_keep_position')
}

const grid02ResolveTriggerSummary02 = () => {
  const triggerPriceText02 = String(grid02TriggerPrice02.value ?? '').trim()
  if (triggerPriceText02) {
    return `${grid02TriggerCondition02.value} ${triggerPriceText02}${getPmCentSymbol()}`
  }
  if (grid02RsiTriggerEnabled02.value && grid02RsiThreshold02.value) {
    return `RSI(${grid02RsiTimeframe02.value})${grid02RsiCondition02.value}${grid02RsiThreshold02.value}`
  }
  return tGlobal('plan.plan_grid02.text.create_behavior_none')
}

const grid02ResolveConditionSummary02 = (mode02, value02, side02) => {
  const normalizedMode02 = grid02NormalizeConditionMode02(side02, mode02, value02)
  const normalizedValue02 = grid02NormalizeConditionValue02(side02, mode02, value02)
  const normalizedGridType02 = String(grid02GridType02.value || '')
    .trim()
    .toUpperCase()

  if (normalizedMode02 === 'NONE') return tGlobal('plan.plan_grid02.text.create_behavior_none')

  let compareText02 = tGlobal('plan.plan_grid02.text.condition_compare_gte')
  if (normalizedMode02 === 'PRICE' && normalizedGridType02 === 'NEUTRAL') {
    compareText02 = tGlobal('plan.plan_grid02.text.condition_compare_cross')
  } else if (side02 === 'SL') {
    compareText02 = tGlobal('plan.plan_grid02.text.condition_compare_lte')
    if (normalizedMode02 === 'PRICE' && normalizedGridType02 === 'SHORT') {
      compareText02 = tGlobal('plan.plan_grid02.text.condition_compare_gte')
    }
  } else if (normalizedMode02 === 'PRICE' && normalizedGridType02 === 'SHORT') {
    compareText02 = tGlobal('plan.plan_grid02.text.condition_compare_lte')
  }

  if (normalizedMode02 === 'PRICE') {
    return `${tGlobal(
      side02 === 'TP'
        ? 'plan.plan_grid02.text.tp_mode_price'
        : 'plan.plan_grid02.text.sl_mode_price',
    )} ${compareText02} ${normalizedValue02}${getPmCentSymbol()}`
  }

  if (normalizedMode02 === 'PROFIT') {
    return `${tGlobal('plan.plan_grid02.text.tp_mode_profit_amount')} ${compareText02} ${normalizedValue02} ${grid02QuoteCurrency02.value}`
  }

  if (normalizedMode02 === 'LOSS') {
    return `${tGlobal('plan.plan_grid02.text.sl_mode_loss_amount')} ${compareText02} -${normalizedValue02} ${grid02QuoteCurrency02.value}`
  }

  return `${tGlobal('plan.plan_grid02.text.tp_mode_return_rate')} ${compareText02} ${side02 === 'TP' ? '' : '-'}${normalizedValue02}%`
}

const grid02BuildConfirmMessage02 = () => {
  return tGlobal(
    'plan.plan_grid02.dialog.confirm_create_plan_pm_param0_param1_param2_param3_param4_param5',
    {
      p0: grid02SelectedMarketLabel02.value
        ? `${grid02SelectedMarketLabel02.value} / ${grid02SelectedOutcomeLabel02.value || grid02SelectedOutcomeSide02.value}`
        : `${grid02SelectedOutcomeLabel02.value || grid02SelectedOutcomeSide02.value || grid02SelectedTokenId02.value}`,
      p1: `${grid02ResolveGridTypeLabel02(grid02GridType02.value)} (${grid02ResolveDistributionLabel02(
        grid02Distribution02.value,
      )})`,
      p2: `${grid02PriceLower02.value}${getPmCentSymbol()} ~ ${grid02PriceUpper02.value}${getPmCentSymbol()}`,
      p3: grid02GridCount02.value,
      p4: `${grid02FormatQuoteValue02(grid02InvestmentValue02.value)} ${grid02QuoteCurrency02.value}`,
      p5: `${grid02FormatQuoteValue02(grid02TotalInvestmentValue02.value)} ${grid02QuoteCurrency02.value}`,
    },
  )
}

const grid02BuildExecuteParams02 = () => {
  const submitIdentifier02 = normalizePmIdentifierSubmitPayload(grid02PmIdentifier02.value)
  const normalizedEventIdentifier02 = submitIdentifier02.normalizedInput
  const providerId02 = normalizePredictionMarketProviderId(
    grid02PmSelectedOption02.value?.provider_id ||
      grid02PmSelectedOption02.value?.providerId ||
      grid02PmSelectedOption02.value?.exchange ||
      grid02PmProviderId02.value,
  )
  const pmSubmitFields02 = buildPmIdentifierSubmitFields({
    form: {
      eventIdentifier: grid02PmIdentifier02.value,
      identifierMode: submitIdentifier02.identifierMode,
      providerId: providerId02,
      provider_id: providerId02,
    },
    selectedOption: grid02PmSelectedOption02.value,
    tokenId: grid02SelectedTokenId02.value,
    selectedAccount: props.selectedAccount,
  })
  const hasPriceTrigger02 = grid02HasPriceTrigger02.value
  const takeProfitModeFinal02 = grid02NormalizeConditionMode02(
    'TP',
    grid02TakeProfitMode02.value,
    grid02TakeProfitValue02.value,
  )
  const takeProfitValueFinal02 = grid02NormalizeConditionValue02(
    'TP',
    grid02TakeProfitMode02.value,
    grid02TakeProfitValue02.value,
  )
  const stopLossModeFinal02 = grid02NormalizeConditionMode02(
    'SL',
    grid02StopLossMode02.value,
    grid02StopLossValue02.value,
  )
  const stopLossValueFinal02 = grid02NormalizeConditionValue02(
    'SL',
    grid02StopLossMode02.value,
    grid02StopLossValue02.value,
  )
  const triggerPriceForPayload02 = hasPriceTrigger02
    ? grid02CentsTextToAxisPriceNumber02(grid02TriggerPrice02.value)
    : ''
  const takeProfitValueForPayload02 =
    takeProfitModeFinal02 === 'PRICE'
      ? grid02CentsTextToAxisPriceNumber02(takeProfitValueFinal02)
      : takeProfitValueFinal02
  const stopLossValueForPayload02 =
    stopLossModeFinal02 === 'PRICE'
      ? grid02CentsTextToAxisPriceNumber02(stopLossValueFinal02)
      : stopLossValueFinal02

  return {
    symbol: grid02SelectedTokenId02.value,
    quoteCurrency: grid02QuoteCurrency02.value,
    exchange: providerId02,
    marketType: 'PM',
    market_type: 'PM',
    providerId: providerId02,
    provider_id: providerId02,
    selectedTokenId: grid02SelectedTokenId02.value,
    selected_token_id: grid02SelectedTokenId02.value,
    tokenId: grid02SelectedTokenId02.value,
    token_id: grid02SelectedTokenId02.value,
    rawAssetId: grid02PmSelectedOption02.value?.raw_asset_id || undefined,
    raw_asset_id: grid02PmSelectedOption02.value?.raw_asset_id || undefined,
    identifierMode: submitIdentifier02.identifierMode || 'URL',
    identifier_mode: submitIdentifier02.identifierMode || 'URL',
    outcomeSide: grid02SelectedOutcomeSide02.value,
    outcome_side: grid02SelectedOutcomeSide02.value,
    outcome_label_display: grid02SelectedOutcomeLabel02.value,
    outcome_label_raw: grid02SelectedOutcomeSide02.value,
    outcome_labels: {
      yes: grid02PmOutcomeLabels02.value.left,
      no: grid02PmOutcomeLabels02.value.right,
    },
    event_title: grid02PmParsedTitle02.value,
    market_label_display: grid02SelectedMarketLabel02.value,
    market_option_label: String(grid02PmSelectedOption02.value?.market_option_label || '').trim(),
    marketOptionLabel: String(grid02PmSelectedOption02.value?.marketOptionLabel || grid02PmSelectedOption02.value?.market_option_label || '').trim(),
    market_group_label: String(grid02PmSelectedOption02.value?.market_group_label || '').trim(),
    marketGroupLabel: String(grid02PmSelectedOption02.value?.marketGroupLabel || grid02PmSelectedOption02.value?.market_group_label || '').trim(),
    market_alias_label: grid02SelectedAutoAliasMarketLabel02.value,
    marketAliasLabel: grid02SelectedAutoAliasMarketLabel02.value,
    market_question: String(grid02PmSelectedOption02.value?.market_question || '').trim(),
    market_slug: String(grid02PmSelectedOption02.value?.market_slug || '').trim(),
    eventIdentifier: normalizedEventIdentifier02,
    event_identifier: normalizedEventIdentifier02,
    originalEventIdentifier: String(grid02PmIdentifier02.value || '').trim(),
    original_event_identifier: String(grid02PmIdentifier02.value || '').trim(),
    ...pmSubmitFields02,
    orderMode: 'BY_QUOTE',
    totalAmount: grid02TotalInvestmentValue02.value,
    totalInvestment: grid02TotalInvestmentValue02.value,
    investmentAmount: grid02InvestmentValue02.value,
    gridType: grid02GridType02.value,
    gridDistribution: grid02Distribution02.value,
    priceLower: grid02LowerPriceValue02.value,
    priceUpper: grid02UpperPriceValue02.value,
    priceRangeText: `${grid02PriceLower02.value}${getPmCentSymbol()}~${grid02PriceUpper02.value}${getPmCentSymbol()}`,
    gridCount: grid02GridCountValue02.value,
    triggerEnabledPrice: hasPriceTrigger02,
    triggerEnabledRsi: grid02RsiTriggerEnabled02.value,
    triggerSummary: grid02ResolveTriggerSummary02(),
    triggerPrice: triggerPriceForPayload02,
    triggerCondition: hasPriceTrigger02 ? grid02TriggerCondition02.value : '',
    ...buildPmActivationPriceTypePayload(grid02PmTriggerPriceType02.value),
    rsiMode: grid02RsiTriggerEnabled02.value ? grid02RsiCondition02.value : 'NONE',
    rsiThreshold: grid02RsiTriggerEnabled02.value ? grid02RsiThreshold02.value : '',
    rsiTimeframe: grid02RsiTriggerEnabled02.value ? grid02RsiTimeframe02.value : '',
    takeProfitMode: takeProfitModeFinal02,
    takeProfitExecution: grid02NormalizeExecutionMethodValue02(grid02TakeProfitExecution02.value),
    takeProfitExecutionText: grid02ResolveExecutionMethodLabel02(grid02TakeProfitExecution02.value),
    takeProfitValue: takeProfitValueForPayload02,
    takeProfitSummary: grid02ResolveConditionSummary02(
      takeProfitModeFinal02,
      takeProfitValueFinal02,
      'TP',
    ),
    stopLossMode: stopLossModeFinal02,
    stopLossExecution: grid02NormalizeExecutionMethodValue02(grid02StopLossExecution02.value),
    stopLossExecutionText: grid02ResolveExecutionMethodLabel02(grid02StopLossExecution02.value),
    stopLossValue: stopLossValueForPayload02,
    stopLossSummary: grid02ResolveConditionSummary02(
      stopLossModeFinal02,
      stopLossValueFinal02,
      'SL',
    ),
    createBehavior: grid02CreateBehaviorModel02.value,
    createBehaviorText: grid02ResolveCreateBehaviorLabel02(grid02CreateBehaviorModel02.value),
    terminateBehavior: grid02NormalizeTerminateBehaviorValue02(grid02TerminateBehavior02.value),
    terminateBehaviorText: grid02ResolveTerminateBehaviorLabel02(
      grid02NormalizeTerminateBehaviorValue02(grid02TerminateBehavior02.value),
    ),
    stepSize: grid02StepSizeValue02.value,
    minNotional: grid02ResolvedMinNotionalValue02.value,
    minSize: grid02ResolvedMinSizeValue02.value,
    contractSize: grid02ContractSizeValue02.value,
    perOrderQty: grid02PerOrderQtyValue02.value,
    perOrderQtyText: grid02PerOrderQtyText02.value,
    perGridProfitText: grid02ProfitDisplay02.value,
    profitFloor: grid02ProfitFloor02.value,
    profitCeiling: grid02ProfitCeiling02.value,
    fullOrderRequirement: grid02FullOrderRequirementValue02.value,
    minimumInvestment: grid02MinimumInvestmentCompareValue02.value,
    suggestedInitialMargin: 0,
    suggestedInitialMarginText: '',
    totalInvestmentText: grid02SummaryRows02.value.totalInvestment02,
    estimatedLiqLongText: '',
    estimatedLiqLongPrice: '',
    estimatedLiqLongInRange: false,
    estimatedLiqShortText: '',
    estimatedLiqShortPrice: '',
    estimatedLiqShortInRange: false,
    linePrices: [...grid02LinePrices02.value],
    stepMetaText: grid02StepMetaText02.value,
    minSizeMetaText: grid02MinSizeMetaText02.value,
    minNotionalMetaText: grid02MinNotionalMetaText02.value,
  }
}

const grid02HandleGenerate02 = () => {
  if (!grid02CanGenerate02.value) {
    alertSubmitBlockReason(grid02GenerateButtonTitle02.value)
    return
  }

  emit('execute-plan', {
    type: 'plan_both_grid02',
    params: grid02BuildExecuteParams02(),
    slots: [],
    confirmMessage: grid02BuildConfirmMessage02(),
  })
}

usePageConfigMemory('plan:GRID02', {
  'triggerCondition': grid02TriggerCondition02,
  'pm.grid.triggerPrice': grid02TriggerPrice02,
  'pmTriggerPriceType': grid02PmTriggerPriceType02,
  'grid.rsiTriggerEnabled': grid02RsiTriggerEnabled02,
  'grid.priceTriggerEnabled': grid02PriceTriggerEnabled02,
  'grid.rsiCondition': grid02RsiCondition02,
  'rsiThreshold': grid02RsiThreshold02,
  'rsiTimeframe': { source: grid02RsiTimeframe02, allowed: grid02RsiTimeframeOptions02.map((option) => option.value) },
  'grid.gridType': { source: grid02GridType02, allowed: grid02GridTypeOptions02.value.map((option) => option.value) },
  'pm.grid.priceLower': grid02PriceLower02,
  'pm.grid.priceUpper': grid02PriceUpper02,
  'grid.takeProfitMode': { source: grid02TakeProfitMode02, allowed: grid02TakeProfitOptions02.map((option) => option.value) },
  'grid.takeProfitExecution': { source: grid02TakeProfitExecution02, allowed: grid02ExecutionMethodOptions02.map((option) => option.value) },
  'pm.grid.takeProfitValue': grid02TakeProfitValue02,
  'grid.gridCount': grid02GridCount02,
  'grid.distribution': { source: grid02Distribution02, allowed: grid02DistributionOptions02.map((option) => option.value) },
  'grid.stopLossMode': { source: grid02StopLossMode02, allowed: grid02StopLossOptions02.map((option) => option.value) },
  'grid.stopLossExecution': { source: grid02StopLossExecution02, allowed: grid02ExecutionMethodOptions02.map((option) => option.value) },
  'pm.grid.stopLossValue': grid02StopLossValue02,
  'grid.createBehavior': { source: grid02CreateBehavior02, allowed: grid02CreateBehaviorOptions02.map((option) => option.value) },
  'grid.terminateBehavior': { source: grid02TerminateBehavior02, allowed: grid02TerminateBehaviorOptions02.map((option) => option.value) },
  'grid.investment': grid02Investment02,
  'grid.leverage': grid02Leverage02,
}, { enabled: () => !props.copiedPlan })
</script>

<template>
  <div class="plan-grid02-form02">
    <div class="abs-help-container">
      <InfoIcon
        :title="$t('plan.plan_grid02.tooltip.form_overview_title')"
        align="right"
        width="400px"
      >
        <div class="tt-item">
          <b>{{ $t('plan.plan_grid02.tooltip.form_overview_line_1_tag') }}</b
          >{{ $t('plan.plan_grid02.tooltip.form_overview_line_1_desc') }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('plan.plan_grid02.tooltip.form_overview_line_2_tag') }}</b
          >{{ $t('plan.plan_grid02.tooltip.form_overview_line_2_desc') }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('plan.plan_grid02.tooltip.form_overview_line_3_tag') }}</b
          >{{ $t('plan.plan_grid02.tooltip.form_overview_line_3_desc') }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('plan.plan_grid02.tooltip.form_overview_line_4_tag') }}</b
          >{{ $t('plan.plan_grid02.tooltip.form_overview_line_4_desc') }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-note" style="white-space: pre-line">
          {{ $t('plan.plan_grid02.tooltip.form_overview_note') }}
        </div>
      </InfoIcon>
    </div>

    <div class="strat-form-row">
      <div class="col-left">
        <div class="split-row grid02-row1-left-split02">
          <div class="split-item">
            <label>{{ $t('plan.plan_grid02.text.grid_type') }}</label>
            <div class="grid02-grid-type-select02">
              <CustomSelect
                v-model="grid02GridType02"
                :options="grid02GridTypeOptions02"
                :storageKey="PLAN_GRID02_GRID_TYPE_STORAGE_KEY02"
              />
            </div>
          </div>
          <div class="split-item">
            <label>{{ $t('ui.app.text.prediction_markets_outcome_label') }}</label>
            <div class="segmented-control grid02-pm-outcome-control02 disabled-mode">
              <input
                autocomplete="off"
                type="radio"
                id="grid02_pm_outcome_yes02"
                value="YES"
                :checked="grid02SelectedOutcomeSide02 === 'YES'"
                disabled
              />
              <label for="grid02_pm_outcome_yes02">{{ grid02PmOutcomeLabels02.left }}</label>
              <input
                autocomplete="off"
                type="radio"
                id="grid02_pm_outcome_no02"
                value="NO"
                :checked="grid02SelectedOutcomeSide02 === 'NO'"
                disabled
              />
              <label for="grid02_pm_outcome_no02">{{ grid02PmOutcomeLabels02.right }}</label>
            </div>
          </div>
        </div>
      </div>

      <div class="col-right">
        <label>{{ $t('plan.plan_grid02.text.price_trigger_optional') }}</label>
        <div class="grid02-trigger-group02">
          <button class="condition-btn" @click="grid02ToggleTriggerCondition02">
            {{ grid02TriggerCondition02 === '>=' ? '≥' : '≤' }}
          </button>
          <div class="input-wrapper compact-wrapper grid02-pm-price-input02">
            <input
              autocomplete="off"
              type="text"
              inputmode="decimal"
              :value="grid02TriggerPrice02"
              @input="grid02HandleTriggerPriceInput02"
              @blur="grid02NormalizeTriggerPriceBlur02"
              class="no-border real-input padding-left"
              :placeholder="$t('plan.plan_grid02.placeholder.default_is_immediate')"
            />
            <span class="suffix grid02-pm-price-suffix02">{{ getPmCentSymbol() }}</span>
          </div>
          <button
            type="button"
            class="toggle-button pm-trigger-price-type-btn"
            :aria-label="$t('strategy.strategy_alert.text.price_type')"
            @click="grid02TogglePmTriggerPriceType02"
          >
            {{ grid02PmTriggerPriceTypeLabel02 }}
          </button>
        </div>
      </div>
    </div>

    <div class="grid02-row34-wrap02">
      <div class="strat-form-row">
        <div class="col-left">
          <PredictionMarketIdentifierPicker
            :key="grid02PmIdentifierPickerResetKey02"
            v-model="grid02PmIdentifier02"
            :heading-text="grid02PmIdentifierHeadingText02"
            :placeholder="grid02PmIdentifierPlaceholder02"
            :selected-account="selectedAccount"
            @parsed="grid02HandlePmIdentifierParsed02"
            @selected="grid02HandlePmIdentifierSelected02"
            @cleared="grid02HandlePmIdentifierCleared02"
            @parse-error="grid02HandlePmParseError02"
          >
            <template #label-actions>
              <RefreshBtn
                inline
                :loading="grid02PmRuntimeLoading02"
                @click="grid02RefreshPmRuntime02"
                :title="$t('plan.plan_grid02.tooltip.refresh_symbol_market_data')"
              />
              <InfoIcon width="264px" align="right">
                <div class="tt-desc" style="white-space: pre-line">
                  {{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}
                </div>
              </InfoIcon>
            </template>
          </PredictionMarketIdentifierPicker>
        </div>

        <div class="col-right">
          <div class="split-row grid02-row34-right-split02">
            <div class="split-item">
              <label>{{ $t('plan.plan_grid02.text.take_profit_condition') }}</label>
              <CustomSelect
                v-model="grid02TakeProfitMode02"
                :options="grid02TakeProfitOptions02"
                :storageKey="PLAN_GRID02_TAKE_PROFIT_MODE_STORAGE_KEY02"
                class="grid02-condition-select02"
              />
            </div>
            <div class="split-item">
              <div class="grid02-label-spacer02" aria-hidden="true"></div>
              <CustomSelect
                :class="{ 'disabled-mode': grid02IsTakeProfitExtrasDisabled02 }"
                v-model="grid02TakeProfitExecution02"
                :options="grid02ExecutionMethodOptions02"
                :storageKey="PLAN_GRID02_TAKE_PROFIT_EXECUTION_STORAGE_KEY02"
                :disabled="grid02IsTakeProfitExtrasDisabled02"
                class="grid02-execution-select02"
              />
            </div>
            <div class="split-item grid02-value-input-item02">
              <div
                :class="[
                  'input-wrapper grid02-affix-wrapper02',
                  grid02TakeProfitAffixWrapperClass02,
                  {
                    'disabled-mode': grid02IsTakeProfitExtrasDisabled02,
                    'grid02-pm-price-input02': grid02TakeProfitMode02 === 'PRICE',
                  },
                ]"
                @click="!grid02IsTakeProfitExtrasDisabled02 && grid02FocusAndSelectInput02($event)"
              >
                <span
                  v-if="grid02TakeProfitMeta02.prefix02"
                  :class="[
                    'grid02-affix02',
                    grid02TakeProfitMeta02.prefixType02 === 'sign'
                      ? 'grid02-affix-sign02'
                      : 'grid02-affix-compare02',
                  ]"
                >
                  {{ grid02TakeProfitMeta02.prefix02 }}
                </span>
                <input
                  autocomplete="off"
                  v-number-input
                  :type="grid02TakeProfitMode02 === 'PRICE' ? 'text' : 'number'"
                  :inputmode="grid02TakeProfitMode02 === 'PRICE' ? 'decimal' : undefined"
                  :min="grid02TakeProfitMode02 === 'PRICE' ? undefined : '0'"
                  :step="grid02TakeProfitMode02 === 'PRICE' ? undefined : '0.00000001'"
                  :value="grid02TakeProfitValue02"
                  @input="grid02HandleTakeProfitValueInput02"
                  @blur="grid02NormalizeTakeProfitValueBlur02"
                  class="no-border grid02-value-input02"
                  :disabled="grid02IsTakeProfitExtrasDisabled02"
                />
                <span
                  v-if="grid02TakeProfitMode02 === 'PRICE'"
                  class="suffix grid02-pm-price-suffix02"
                >
                  {{ getPmCentSymbol() }}
                </span>
                <span
                  v-if="grid02TakeProfitMeta02.suffix02"
                  class="grid02-affix02 grid02-affix-suffix02"
                  data-order-entry-unit
                >
                  {{ grid02TakeProfitMeta02.suffix02 }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="strat-form-row">
        <div class="col-left">
          <label>{{ $t('plan.plan_grid02.text.price_range') }}</label>
          <div class="grid02-range-group-wrap02 grid02-range-compact02">
            <div class="range-group">
              <div
                class="input-wrapper range-input grid02-pm-price-input02"
                :class="{ 'input-error': grid02HasRangeError02 }"
              >
                <input
                  autocomplete="off"
                  type="text"
                  inputmode="decimal"
                  :value="grid02PriceLower02"
                  @input="grid02HandlePriceLowerInput02"
                  @blur="grid02NormalizePriceLowerBlur02"
                  :placeholder="$t('plan.plan_grid02.placeholder.lower_price')"
                  class="no-border real-input padding-left"
                />
                <span class="suffix grid02-pm-price-suffix02">{{ getPmCentSymbol() }}</span>
              </div>
              <span class="range-separator">~</span>
              <div
                class="input-wrapper range-input grid02-pm-price-input02"
                :class="{ 'input-error': grid02HasRangeError02 }"
              >
                <input
                  autocomplete="off"
                  type="text"
                  inputmode="decimal"
                  :value="grid02PriceUpper02"
                  @input="grid02HandlePriceUpperInput02"
                  @blur="grid02NormalizePriceUpperBlur02"
                  :placeholder="$t('plan.plan_grid02.placeholder.upper_price')"
                  class="no-border real-input padding-left"
                />
                <span class="suffix grid02-pm-price-suffix02">{{ getPmCentSymbol() }}</span>
              </div>
            </div>
            <div v-if="grid02HasRangeError02" class="error-bubble grid02-range-error-bubble02">
              {{ $t('plan.plan_grid02.text.lowest_price_highest_price') }}
            </div>
          </div>
        </div>

        <div class="col-right">
          <div class="split-row grid02-row34-right-split02">
            <div class="split-item">
              <label>{{ $t('plan.plan_grid02.text.stop_loss_condition') }}</label>
              <CustomSelect
                v-model="grid02StopLossMode02"
                :options="grid02StopLossOptions02"
                :storageKey="PLAN_GRID02_STOP_LOSS_MODE_STORAGE_KEY02"
                class="grid02-condition-select02"
              />
            </div>
            <div class="split-item">
              <div class="grid02-label-spacer02" aria-hidden="true"></div>
              <CustomSelect
                :class="{ 'disabled-mode': grid02IsStopLossExtrasDisabled02 }"
                v-model="grid02StopLossExecution02"
                :options="grid02ExecutionMethodOptions02"
                :storageKey="PLAN_GRID02_STOP_LOSS_EXECUTION_STORAGE_KEY02"
                :disabled="grid02IsStopLossExtrasDisabled02"
                class="grid02-execution-select02"
              />
            </div>
            <div class="split-item grid02-value-input-item02">
              <div
                :class="[
                  'input-wrapper grid02-affix-wrapper02',
                  grid02StopLossAffixWrapperClass02,
                  {
                    'disabled-mode': grid02IsStopLossExtrasDisabled02,
                    'grid02-pm-price-input02': grid02StopLossMode02 === 'PRICE',
                  },
                ]"
                @click="!grid02IsStopLossExtrasDisabled02 && grid02FocusAndSelectInput02($event)"
              >
                <span
                  v-if="grid02StopLossMeta02.prefix02"
                  :class="[
                    'grid02-affix02',
                    grid02StopLossMeta02.prefixType02 === 'sign'
                      ? 'grid02-affix-sign02'
                      : 'grid02-affix-compare02',
                  ]"
                >
                  {{ grid02StopLossMeta02.prefix02 }}
                </span>
                <input
                  autocomplete="off"
                  v-number-input
                  :type="grid02StopLossMode02 === 'PRICE' ? 'text' : 'number'"
                  :inputmode="grid02StopLossMode02 === 'PRICE' ? 'decimal' : undefined"
                  :min="grid02StopLossMode02 === 'PRICE' ? undefined : '0'"
                  :step="grid02StopLossMode02 === 'PRICE' ? undefined : '0.00000001'"
                  :value="grid02StopLossValue02"
                  @input="grid02HandleStopLossValueInput02"
                  @blur="grid02NormalizeStopLossValueBlur02"
                  class="no-border grid02-value-input02"
                  :disabled="grid02IsStopLossExtrasDisabled02"
                />
                <span
                  v-if="grid02StopLossMode02 === 'PRICE'"
                  class="suffix grid02-pm-price-suffix02"
                >
                  {{ getPmCentSymbol() }}
                </span>
                <span
                  v-if="grid02StopLossMeta02.suffix02"
                  class="grid02-affix02 grid02-affix-suffix02"
                  data-order-entry-unit
                >
                  {{ grid02StopLossMeta02.suffix02 }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="dashed-outline grid02-row34-right-outline02"></div>
    </div>

    <div class="strat-form-row grid02-summary-row02" style="margin-bottom: 0">
      <div class="col-left">
        <div class="grid02-summary-left-stack02">
          <div class="split-row grid02-row4-left-split02">
            <div class="split-item">
              <label>{{ $t('plan.plan_grid02.text.grid_count') }}</label>
              <div class="input-wrapper">
                <input
                  autocomplete="off"
                  v-number-input
                  type="number"
                  min="1"
                  step="1"
                  :value="grid02GridCount02"
                  @input="grid02HandleGridCountInput02"
                  :placeholder="$t('plan.plan_grid02.placeholder.grid_count')"
                  class="no-border"
                />
              </div>
            </div>
            <div class="split-item">
              <label>{{ $t('plan.plan_grid02.text.grid_distribution') }}</label>
              <CustomSelect
                v-model="grid02Distribution02"
                :options="grid02DistributionOptions02"
                :storageKey="PLAN_GRID02_DISTRIBUTION_STORAGE_KEY02"
              />
            </div>
          </div>

          <div class="trail-desc-container grid02-summary-box02">
            <div class="grid02-summary-list02">
              <div class="grid02-summary-item02">
                <span class="grid02-summary-label02">
                  {{ $t('plan.plan_grid02.text.total_investment') }}
                </span>
                <span class="grid02-summary-value02">{{
                  grid02SummaryRows02.totalInvestment02
                }}</span>
              </div>

              <div class="grid02-summary-item02">
                <span class="grid02-summary-label02">
                  {{ $t('plan.plan_grid02.text.grid_spacing') }}
                </span>
                <span class="grid02-summary-value02">{{ grid02SummaryRows02.gridSpacing02 }}</span>
              </div>

              <div class="grid02-summary-item02">
                <span class="grid02-summary-label02">
                  {{ $t('plan.plan_grid02.text.per_order_quantity') }}
                </span>
                <span class="grid02-summary-value02">
                  <span
                    v-if="grid02SummaryRows02.perOrderQtyApprox02"
                    class="grid02-summary-approx02"
                  >
                    {{ grid02SummaryRows02.perOrderQtyApprox02 }}
                  </span>
                  <span v-if="grid02SummaryRows02.perOrderQtyAmount02 !== '--'">
                    <span>{{ grid02SummaryRows02.perOrderQtyAmount02 }}</span>
                    <span
                      v-if="grid02SummaryRows02.perOrderQtyUnitParts02.length"
                      class="grid02-summary-unit-group02"
                    >
                      <template
                        v-for="(unitPart02, unitIndex02) in grid02SummaryRows02.perOrderQtyUnitParts02"
                        :key="`${unitPart02.text02}-${unitIndex02}`"
                      >
                        <span v-if="unitIndex02 > 0" class="grid02-summary-unit-separator02">
                          /
                        </span>
                        <span class="grid02-summary-unit02" :class="unitPart02.toneClass02">
                          {{ unitPart02.text02 }}
                        </span>
                      </template>
                    </span>
                  </span>
                  <span v-else>{{ grid02SummaryRows02.perOrderQty02 }}</span>
                </span>
              </div>

              <div class="grid02-summary-item02">
                <span class="grid02-summary-label02 grid02-summary-label-with-icon02">
                  <span>{{ $t('plan.plan_grid02.text.per_grid_profit') }}</span>
                  <FloatingTooltip
                    trigger-tag="span"
                    trigger-class="grid02-inline-info02"
                    placement="top"
                    align="end"
                    tooltip-class="grid02-form-floating-tooltip"
                    width="180px"
                  >
                    <svg
                      xmlns="http://www.w3.org/2000/svg"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="2"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      class="grid02-inline-info-icon02"
                      :class="{
                        'grid02-inline-info-icon-danger02': grid02ProfitDisplayShouldWarn02,
                      }"
                    >
                      <circle cx="12" cy="12" r="10"></circle>
                      <line x1="12" y1="16" x2="12" y2="12"></line>
                      <line x1="12" y1="8" x2="12.01" y2="8"></line>
                    </svg>
                    <template #content>
                      <div class="tt-desc">
                        {{ $t('plan.plan_grid02.tooltip.profit_too_low') }}
                      </div>
                    </template>
                  </FloatingTooltip>
                </span>
                <span
                  class="grid02-summary-value02"
                  :class="{
                    'grid02-summary-value-danger02': grid02ProfitDisplayShouldWarn02,
                  }"
                >
                  <span
                    v-if="grid02SummaryRows02.perGridProfitApprox02"
                    class="grid02-summary-approx02"
                  >
                    {{ grid02SummaryRows02.perGridProfitApprox02 }}
                  </span>
                  <span>{{ grid02SummaryRows02.perGridProfit02 }}</span>
                </span>
              </div>

              <div v-if="grid02MarketRuleMetaItems02.length" class="grid02-summary-meta02">
                <span v-for="item02 in grid02MarketRuleMetaItems02" :key="item02.key02">
                  {{ item02.label02 }}: {{ item02.value02 }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="col-right grid02-action-col02">
        <div class="split-row">
          <div class="split-item">
            <div class="grid02-field-label-row02">
              <label>{{ $t('plan.plan_grid02.text.create_behavior') }}</label>
              <FloatingTooltip
                trigger-tag="span"
                trigger-class="grid02-inline-info02"
                placement="top"
                align="end"
                tooltip-class="grid02-form-floating-tooltip"
                width="360px"
              >
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  class="grid02-inline-info-icon02"
                >
                  <circle cx="12" cy="12" r="10"></circle>
                  <line x1="12" y1="16" x2="12" y2="12"></line>
                  <line x1="12" y1="8" x2="12.01" y2="8"></line>
                </svg>
                <template #content>
                  <div class="tt-title">
                    {{ $t('plan.plan_grid02.tooltip.create_behavior_qty_logic_title') }}
                  </div>
                  <div v-if="grid02CreateBehaviorLogicText02" class="tt-desc">
                    {{ grid02CreateBehaviorLogicText02 }}
                  </div>
                  <div v-if="grid02CreateBehaviorExampleText02" class="tt-desc">
                    {{ grid02CreateBehaviorExampleText02 }}
                  </div>
                </template>
              </FloatingTooltip>
            </div>
            <CustomSelect
              v-model="grid02CreateBehaviorModel02"
              :options="grid02CreateBehaviorOptions02"
              :storageKey="PLAN_GRID02_CREATE_BEHAVIOR_STORAGE_KEY02"
              :disabled="grid02IsCreateBehaviorLocked02"
            />
          </div>
          <div class="split-item">
            <div class="grid02-field-label-row02">
              <label>{{ $t('plan.plan_grid02.text.terminate_behavior') }}</label>
              <FloatingTooltip
                trigger-tag="span"
                trigger-class="grid02-inline-info02"
                placement="top"
                align="end"
                tooltip-class="grid02-form-floating-tooltip"
                width="260px"
              >
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  class="grid02-inline-info-icon02"
                >
                  <circle cx="12" cy="12" r="10"></circle>
                  <line x1="12" y1="16" x2="12" y2="12"></line>
                  <line x1="12" y1="8" x2="12.01" y2="8"></line>
                </svg>
                <template #content>
                  <div class="tt-desc">
                    {{ $t('plan.plan_grid02.tooltip.terminate_behavior_forced_close_all') }}
                  </div>
                </template>
              </FloatingTooltip>
            </div>
            <CustomSelect
              v-model="grid02TerminateBehavior02"
              :options="grid02TerminateBehaviorOptions02"
              :storageKey="PLAN_GRID02_TERMINATE_BEHAVIOR_STORAGE_KEY02"
              :disabled="grid02IsTerminateBehaviorLocked02"
            />
          </div>
        </div>

        <div class="grid02-bottom-actions02">
          <div
            class="grid02-investment-row02"
            :class="{
              'grid02-investment-row-with-latest-price02': grid02ShouldShowLatestPricePreview02,
            }"
          >
            <div
              v-if="grid02ShouldShowLatestPricePreview02"
              class="grid02-investment-cell02 grid02-latest-price-cell02"
            >
              <label>{{ $t('plan.plan_grid02.text.latest_price') }}</label>
              <div class="input-wrapper read-only-wrapper grid02-latest-price-wrapper02">
                <span class="price-value grid02-latest-price-value02">
                  {{ grid02LatestPriceParts02.amount
                  }}<span
                    v-if="grid02LatestPriceSuffixText02"
                    class="grid02-latest-price-suffix02"
                    >{{ grid02LatestPriceSuffixText02 }}</span
                  >
                </span>
              </div>
            </div>
            <div class="grid02-investment-cell02 grid02-investment-main02">
              <label>{{ $t('plan.plan_grid02.text.total_investment_amount') }}</label>
              <div
                class="input-wrapper grid02-investment-input-wrap02"
                @click="grid02FocusAndSelectInput02"
              >
                <input
                  autocomplete="off"
                  v-number-input
                  type="number"
                  :min="PLAN_GRID02_POSITIVE_DECIMAL_MIN_ATTR02"
                  :step="PLAN_GRID02_POSITIVE_DECIMAL_STEP_ATTR02"
                  :value="grid02Investment02"
                  @input="grid02HandleInvestmentInput02"
                  @keydown.tab.prevent="grid02HandleInvestmentTabFill02"
                  :placeholder="grid02InvestmentPlaceholder02"
                  class="no-border"
                />
                <span class="suffix grid02-investment-quote-suffix02">USDC</span>
                <div
                  v-if="grid02HasInvestmentError02"
                  class="error-bubble error-bubble-under-input grid02-investment-error-bubble02"
                >
                  {{ grid02MinimumInvestmentText02 }}
                </div>
              </div>
            </div>
          </div>

          <GuardedActionButton
            :button-class="[
              'action-btn',
              'execute-btn-strip',
              'grid02-generate-btn02',
              grid02GenerateButtonClass02,
            ]"
            :disabled="!grid02CanGenerate02"
            :disabled-reason="grid02GenerateButtonTitle02"
            :title="grid02GenerateButtonTitle02"
            @click="grid02HandleGenerate02"
          >
            {{ grid02GenerateButtonText02 }}
          </GuardedActionButton>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/plan.css"></style>
<style scoped>
@import '@/components/strategies/predictionMarket/pm-strategy.css';

:global(body .floating-tooltip.grid02-form-floating-tooltip) {
  padding: 12px;
  overflow-wrap: anywhere;
  word-break: break-word;
}


.plan-grid02-form02 {
  width: 100%;
  position: relative;
  display: flex;
  flex-direction: column;
}

.grid02-trigger-group02 {
  display: flex;
  gap: 8px;
  width: 100%;
}

.grid02-row34-wrap02 {
  margin-bottom: 20px;
  --grid02-row-gap02: 20px;
  --grid02-row34-outline-top: -8px;
  --grid02-row34-outline-right: -8px;
  --grid02-row34-outline-bottom: -8px;
  --grid02-row34-outline-left: calc(50% + (var(--grid02-row-gap02) / 2) - 8px);
  position: relative;
  z-index: auto;
  width: 100%;
}

.grid02-row34-wrap02 .strat-form-row {
  position: relative;
  margin-bottom: 20px;
}

.grid02-row34-wrap02 .strat-form-row + .strat-form-row {
  margin-bottom: 0;
}

.grid02-row34-right-outline02 {
  top: var(--grid02-row34-outline-top);
  right: var(--grid02-row34-outline-right);
  bottom: var(--grid02-row34-outline-bottom);
  left: var(--grid02-row34-outline-left);
  z-index: 0;
}

.grid02-small-smart-input02 {
  padding-right: 8px;
}

.grid02-small-smart-input02 .ghost-input {
  width: calc(100% - 60px);
}

.grid02-small-smart-input02 .quote-toggle {
  padding-left: 4px;
  font-size: 12px;
}

.grid02-small-smart-input02 .grid02-symbol-separator02 {
  margin: 0 -20px;
}

.grid02-row2-right-split02 .split-item {
  flex: 1;
}

.grid02-row2-left-split02 .split-item:first-child {
  flex: 3;
}

.grid02-row2-left-split02 .split-item:last-child {
  flex: 2;
}

.grid02-row1-left-split02 .split-item {
  flex: 1 1 0;
  min-width: 0;
}

.grid02-pm-outcome-control02 {
  width: 100%;
}

.grid02-pm-outcome-control02 label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding-left: 6px;
  padding-right: 6px;
}

.grid02-pm-outcome-control02 input[value='YES']:checked + label {
  background-color: var(--accent-blue-base) !important;
  color: #fff !important;
  box-shadow: none;
}

.grid02-pm-outcome-control02 input[value='NO']:checked + label {
  background-color: var(--accent-orange-base) !important;
  color: #fff !important;
  box-shadow: none;
}

.grid02-row4-left-split02 .split-item:first-child {
  flex: 3;
}

.grid02-row4-left-split02 .split-item:last-child {
  flex: 2;
  position: relative;
}

.grid02-row4-left-split02 .split-item:last-child :deep(.custom-dropdown-container.is-open) {
  z-index: 40;
}

.grid02-row34-right-split02 .split-item:nth-child(1) {
  flex: 11;
}

.grid02-row34-right-split02 .split-item:nth-child(2),
.grid02-row34-right-split02 .split-item:nth-child(3) {
  flex: 10;
}

.grid02-condition-select02 :deep(.custom-select-trigger) {
  padding-left: 6px;
  padding-right: 3px;
}

.grid02-condition-select02 :deep(.custom-select-trigger .arrow) {
  margin-right: 0;
}

.grid02-execution-select02 :deep(.custom-select-trigger) {
  padding-left: 6px;
  padding-right: 3px;
}

.grid02-execution-select02 :deep(.custom-select-trigger .arrow) {
  margin-right: 0;
}

.grid02-label-spacer02 {
  height: 22px;
}

.grid02-range-group-wrap02 {
  position: relative;
}

.grid02-range-compact02 .range-group {
  width: 100%;
}

.grid02-range-compact02 .range-separator {
  flex-basis: 4px;
  font-size: 12px;
}

.grid02-range-compact02 .grid02-pm-price-input02 {
  padding-left: 8px;
}

.grid02-range-compact02 .grid02-pm-price-input02 .no-border {
  padding-left: 0;
}

.grid02-range-error-bubble02 {
  position: absolute;
  right: 2px;
  bottom: calc(100% + 6px);
  z-index: 60;
}

.input-wrapper.disabled-mode,
.condition-btn.disabled-mode,
:deep(.custom-dropdown-container.disabled-mode .custom-select-trigger) {
  background-color: var(--bg-segment) !important;
  border-color: var(--border-color) !important;
}

.condition-btn.disabled-mode {
  color: var(--text-tertiary) !important;
  cursor: not-allowed !important;
}

.input-wrapper.disabled-mode input {
  cursor: not-allowed !important;
}

.grid02-pm-price-input02 {
  position: relative;
  min-height: 40px;
}

.grid02-pm-price-input02 .no-border {
  padding-right: 8px;
}

.grid02-pm-price-suffix02 {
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

.grid02-suffix-input02 {
  padding-right: 10px;
}

.grid02-suffix-input-compact02 {
  padding-right: 6px;
}

.grid02-suffix-compact02 {
  margin-left: 2px;
}

.grid02-leverage-suffix02 {
  margin-left: 2px;
}

.grid02-affix-wrapper02 {
  gap: 4px;
}

.grid02-affix-prefix-compact02 {
  padding-left: 6px;
}

.grid02-affix-suffix-compact02 {
  padding-right: 6px;
}

.grid02-affix-prefix-compact02.grid02-affix-suffix-compact02 {
  gap: 2px;
}

.grid02-value-input-item02 {
  padding-top: 22px;
}

.grid02-affix02 {
  color: var(--text-secondary);
  font-size: 12px;
  flex-shrink: 0;
}

.grid02-affix-sign02 {
  font-size: 18px;
  transform: translateY(-2px);
  margin-right: 1px;
}

.grid02-affix-compare02 {
  font-size: 12px;
  color: var(--text-tertiary);
  margin-right: 2px;
}

.grid02-affix-suffix02 {
  margin-left: 2px;
}

.grid02-affix-suffix-compact02 .grid02-affix-suffix02 {
  margin-left: 1px;
}

.grid02-summary-row02 {
  align-items: stretch;
  overflow: visible;
}

.grid02-summary-left-stack02 {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 100%;
  min-width: 0;
  flex: 1;
}

.grid02-summary-box02 {
  min-height: 112px;
  padding: 8px 12px 7px;
  position: relative;
  overflow: visible;
  z-index: 16;
  flex: 1;
}

.grid02-summary-list02 {
  display: flex;
  flex-direction: column;
  gap: 6px;
  height: 100%;
  overflow: visible;
}

.grid02-summary-item02 {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  font-size: 11px;
  overflow: visible;
}

.grid02-summary-label02 {
  color: var(--text-secondary);
  white-space: nowrap;
}

.grid02-summary-value02 {
  color: var(--text-primary);
  text-align: right;
  margin-left: auto;
}

.grid02-summary-approx02 {
  color: var(--text-tertiary);
  margin-right: 4px;
}

.grid02-summary-unit02 {
  margin-left: 3px;
}

.grid02-summary-unit-group02 {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-left: 3px;
}

.grid02-summary-unit-group02 .grid02-summary-unit02 {
  margin-left: 0;
}

.grid02-summary-unit-separator02 {
  color: var(--text-tertiary);
}

.grid02-outcome-token-yes02 {
  color: var(--accent-blue-base);
}

.grid02-outcome-token-no02 {
  color: var(--accent-orange-base);
}

.grid02-summary-value-accent02 {
  color: var(--accent-gold);
}

.grid02-summary-composite-value02 {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 4px;
}

.grid02-summary-value-danger02 {
  color: var(--accent-red);
}

.grid02-field-label-row02 {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  height: 18px;
  line-height: 18px;
  margin-bottom: 4px;
}

.grid02-field-label-row02 label {
  margin-bottom: 0;
}
.grid02-investment-cell02 > label {
  height: 18px;
  line-height: 18px;
  margin-bottom: 4px;
}

.grid02-summary-label-with-icon02 {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  overflow: visible;
  position: relative;
  z-index: 20;
}

.grid02-inline-info02 {
  position: relative;
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  cursor: help;
  overflow: visible;
}

.grid02-inline-info-icon02 {
  width: 14px;
  height: 14px;
  color: var(--text-tertiary);
  transition: color 0.2s;
}

.grid02-inline-info02:hover .grid02-inline-info-icon02 {
  color: var(--accent-gold);
}

.grid02-inline-info-icon02.grid02-inline-info-icon-danger02,
.grid02-inline-info02:hover .grid02-inline-info-icon02.grid02-inline-info-icon-danger02 {
  color: var(--accent-red);
}

.grid02-tooltip-preline02 {
  white-space: pre-line;
}

.grid02-summary-meta02 {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: auto;
  padding-top: 4px;
  color: var(--text-tertiary);
  font-size: 11px;
}

.grid02-action-col02 {
  gap: 16px;
}

.grid02-bottom-actions02 {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: auto;
}

.grid02-investment-row02 {
  display: flex;
  gap: 8px;
  width: 100%;
}

.grid02-investment-cell02 {
  min-width: 0;
}

.grid02-investment-main02 {
  flex: 1 1 0;
}

.grid02-investment-row-with-latest-price02 .grid02-latest-price-cell02 {
  flex: 2 1 0;
}

.grid02-investment-row-with-latest-price02 .grid02-investment-main02 {
  flex: 3 1 0;
}

.grid02-latest-price-wrapper02 {
  justify-content: center;
  min-width: 0;
}

.grid02-latest-price-value02 {
  display: inline-flex;
  align-items: center;
  gap: 0;
  line-height: 1;
  white-space: nowrap;
}

.grid02-latest-price-suffix02 {
  display: inline-flex;
  align-items: center;
  align-self: center;
  line-height: 1;
  white-space: pre;
  color: #fff;
  position: relative;
  top: -1px;
}

[data-theme='light'] .grid02-latest-price-suffix02 {
  color: #000;
}

.grid02-investment-input-wrap02 {
  position: relative;
}

.grid02-investment-quote-suffix02 {
  margin-left: 4px;
}

.grid02-investment-error-bubble02 {
  max-width: 240px;
  text-align: left;
}

.grid02-generate-btn02 {
  height: 40px !important;
}

.grid02-right-input02 {
  text-align: right;
  position: relative;
  top: -1px;
}

.grid02-value-input02 {
  position: relative;
  top: -1px;
}

.grid02-grid-type-select02 :deep(.grid02-long-text02) {
  color: var(--accent-green);
  font-weight: 600;
}

.grid02-grid-type-select02 :deep(.grid02-short-text02) {
  color: var(--accent-red);
  font-weight: 600;
}
</style>
