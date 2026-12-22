<script setup>
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { provideOkxMarginMode } from '@/composables/market/useOkxMarginMode'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { createTradePairConfigBindings } from '@/composables/user/tradePairConfigBindings'
import { tGlobal } from '@/i18n'
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import { useToast } from '@/composables/shared/useToast'
import { useBaseData } from '@/composables/app/useBaseData'
import { useMobileLayout } from '@/composables/app/useMobileLayout'
import { readCustomSelectDefault } from '@/utils/customSelectDefault'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import {
  alertSubmitBlockReason,
  isTradePairCompleteForConvenientQuoteMode,
} from '@/utils/submitValidation'
import { resolvePredictionMarketPlanBlockedReason } from '@/composables/predictionMarkets/predictionMarketPlanGuards'

const props = defineProps({
  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  selectedAccount: String,
  isSubmitting: Boolean,
  hyperliquidSubmitBlocked: { type: Boolean, default: false },
  hyperliquidDexType: { type: String, default: '' },
  stepSize01: { type: [Number, String], default: 0 },
  minNotional01: { type: [Number, String], default: 0 },
  contractSize01: { type: [Number, String], default: 1 },
  copiedPlan: { type: Object, default: null },
  copiedPlanVersion: { type: Number, default: 0 },
})

const grid01PmBlockedReason01 = computed(() =>
  resolvePredictionMarketPlanBlockedReason({
    selectedAccount: props.selectedAccount,
    planKey: 'GRID01',
    cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first_plan'),
  }),
)

const emit = defineEmits(['update:symbol', 'update:quoteCurrency', 'handleTabComplete', 'refreshSymbolData', 'toggleQuote', 'execute-plan'])
const { addToast } = useToast()
const { convenientQuoteUnitEnabled } = useBaseData()

const grid01BuildTradePairControlPayload01 = (scene = POSITION_SCENE_KEYS.MANUAL_REFRESH) => ({
  autoComplete: false,
  fetchMarketRules: true,
  marketType: 'FUTURES',
  scene,
})

watch(
  () => props.selectedAccount,
  async (nextAccount01, previousAccount01) => {
    const normalizedNextAccount01 = String(nextAccount01 || '').trim()
    const normalizedPreviousAccount01 = String(previousAccount01 || '').trim()
    if (!normalizedNextAccount01 || !normalizedPreviousAccount01) return
    if (normalizedNextAccount01 === normalizedPreviousAccount01) return
    await nextTick()
    emit('refreshSymbolData', grid01BuildTradePairControlPayload01(POSITION_SCENE_KEYS.ACCOUNT_SWITCH))
  },
)

const PLAN_GRID01_MAKER_FEE_RATE_STORAGE_KEY01 = 'plan_grid01_maker_fee_rate'
const PLAN_GRID01_TAKER_FEE_RATE_STORAGE_KEY01 = 'plan_grid01_taker_fee_rate'
const PLAN_GRID01_GRID_COUNT_STORAGE_KEY01 = 'plan_grid01_grid_count'
const PLAN_GRID01_PRICE_LOWER_STORAGE_KEY01 = 'plan_grid01_price_lower'
const PLAN_GRID01_PRICE_UPPER_STORAGE_KEY01 = 'plan_grid01_price_upper'
const PLAN_GRID01_GRID_TYPE_STORAGE_KEY01 = 'plan_grid01_grid_type'
const PLAN_GRID01_TAKE_PROFIT_MODE_STORAGE_KEY01 = 'plan_grid01_take_profit_mode'
const PLAN_GRID01_TAKE_PROFIT_EXECUTION_STORAGE_KEY01 = 'plan_grid01_take_profit_execution_default'
const PLAN_GRID01_DISTRIBUTION_STORAGE_KEY01 = 'plan_grid01_distribution'
const PLAN_GRID01_STOP_LOSS_MODE_STORAGE_KEY01 = 'plan_grid01_stop_loss_mode'
const PLAN_GRID01_STOP_LOSS_EXECUTION_STORAGE_KEY01 = 'plan_grid01_stop_loss_execution_default'
const PLAN_GRID01_CREATE_BEHAVIOR_STORAGE_KEY01 = 'plan_grid01_create_behavior'
const PLAN_GRID01_TERMINATE_BEHAVIOR_STORAGE_KEY01 = 'plan_grid01_terminate_behavior'
const PLAN_GRID01_RSI_TIMEFRAME_STORAGE_KEY01 = 'plan_grid01_rsi_timeframe'
const PLAN_GRID01_POSITIVE_DECIMAL_MIN_ATTR01 = '0.00000001'
const PLAN_GRID01_POSITIVE_DECIMAL_STEP_ATTR01 = '0.00000001'
const PLAN_GRID01_DEFAULT_MAKER_FEE_RATE01 = '0.02'
const PLAN_GRID01_DEFAULT_TAKER_FEE_RATE01 = '0.05'

const mobileLayout = useMobileLayout()
const grid01ReadExecutionDefault01 = (key, initial) => {
  const saved = mobileLayout?.compact.value ? readCustomSelectDefault(key) : null
  return saved === 'CHASE' || saved === 'MARKET' ? saved : initial
}

const grid01TriggerCondition01 = ref('>=')
const grid01TriggerPrice01 = ref('')
const grid01RsiTriggerEnabled01 = ref(false)
const grid01PriceTriggerEnabled01 = ref(false)
const grid01RsiCondition01 = ref('>=')
const grid01RsiThreshold01 = ref('')
const grid01RsiTimeframe01 = ref(localStorage.getItem(PLAN_GRID01_RSI_TIMEFRAME_STORAGE_KEY01) || '15m')
const grid01GridType01 = ref(localStorage.getItem(PLAN_GRID01_GRID_TYPE_STORAGE_KEY01) || 'NEUTRAL')
const grid01MakerFeeRate01 = ref(localStorage.getItem(PLAN_GRID01_MAKER_FEE_RATE_STORAGE_KEY01) || PLAN_GRID01_DEFAULT_MAKER_FEE_RATE01)
const grid01TakerFeeRate01 = ref(localStorage.getItem(PLAN_GRID01_TAKER_FEE_RATE_STORAGE_KEY01) || PLAN_GRID01_DEFAULT_TAKER_FEE_RATE01)
const grid01PriceLower01 = ref(localStorage.getItem(PLAN_GRID01_PRICE_LOWER_STORAGE_KEY01) || '')
const grid01PriceUpper01 = ref(localStorage.getItem(PLAN_GRID01_PRICE_UPPER_STORAGE_KEY01) || '')
const grid01TakeProfitMode01 = ref(
  localStorage.getItem(PLAN_GRID01_TAKE_PROFIT_MODE_STORAGE_KEY01) || 'PRICE',
)
const grid01TakeProfitExecution01 = ref(grid01ReadExecutionDefault01(PLAN_GRID01_TAKE_PROFIT_EXECUTION_STORAGE_KEY01, 'CHASE'))
const grid01TakeProfitValue01 = ref('')
const grid01GridCount01 = ref(localStorage.getItem(PLAN_GRID01_GRID_COUNT_STORAGE_KEY01) || '6')
const grid01Distribution01 = ref(
  localStorage.getItem(PLAN_GRID01_DISTRIBUTION_STORAGE_KEY01) || 'ARITH',
)
const grid01StopLossMode01 = ref(
  localStorage.getItem(PLAN_GRID01_STOP_LOSS_MODE_STORAGE_KEY01) || 'PRICE',
)
const grid01StopLossExecution01 = ref(grid01ReadExecutionDefault01(PLAN_GRID01_STOP_LOSS_EXECUTION_STORAGE_KEY01, 'MARKET'))
const grid01StopLossValue01 = ref('')
const grid01CreateBehavior01 = ref(localStorage.getItem(PLAN_GRID01_CREATE_BEHAVIOR_STORAGE_KEY01) || 'MARKET')
const grid01TerminateBehavior01 = ref(
  localStorage.getItem(PLAN_GRID01_TERMINATE_BEHAVIOR_STORAGE_KEY01) || 'MARKET_CLOSE_ALL',
)
const grid01Investment01 = ref('')
const grid01Leverage01 = ref('1')

const planGrid01ApplyCopiedPlan = (payload) => {
  if (!payload || payload.type !== 'plan_both_grid01' || !payload.params) return
  const params = payload.params
  grid01TriggerPrice01.value = params.triggerPrice ?? grid01TriggerPrice01.value
  grid01TriggerCondition01.value = String(params.triggerCondition || grid01TriggerCondition01.value).trim() || grid01TriggerCondition01.value
  grid01PriceTriggerEnabled01.value = params.triggerEnabledPrice === true
  grid01RsiTriggerEnabled01.value = params.triggerEnabledRsi === true
  grid01RsiCondition01.value = String(params.rsiMode || grid01RsiCondition01.value).trim() || grid01RsiCondition01.value
  grid01RsiThreshold01.value = params.rsiThreshold ?? grid01RsiThreshold01.value
  grid01RsiTimeframe01.value = String(params.rsiTimeframe || grid01RsiTimeframe01.value).trim() || grid01RsiTimeframe01.value
  grid01GridType01.value = String(params.gridType || grid01GridType01.value).trim().toUpperCase() || grid01GridType01.value
  grid01MakerFeeRate01.value = params.makerFeeRate ?? grid01MakerFeeRate01.value
  grid01TakerFeeRate01.value = params.takerFeeRate ?? grid01TakerFeeRate01.value
  grid01PriceLower01.value = params.priceLower ?? grid01PriceLower01.value
  grid01PriceUpper01.value = params.priceUpper ?? grid01PriceUpper01.value
  grid01TakeProfitMode01.value = String(params.takeProfitMode || grid01TakeProfitMode01.value).trim().toUpperCase() || grid01TakeProfitMode01.value
  grid01TakeProfitExecution01.value = String(params.takeProfitExecution || grid01TakeProfitExecution01.value).trim().toUpperCase() || grid01TakeProfitExecution01.value
  grid01TakeProfitValue01.value = params.takeProfitValue ?? grid01TakeProfitValue01.value
  grid01GridCount01.value = params.gridCount ?? grid01GridCount01.value
  grid01Distribution01.value = String(params.gridDistribution || grid01Distribution01.value).trim().toUpperCase() || grid01Distribution01.value
  grid01StopLossMode01.value = String(params.stopLossMode || grid01StopLossMode01.value).trim().toUpperCase() || grid01StopLossMode01.value
  grid01StopLossExecution01.value = String(params.stopLossExecution || grid01StopLossExecution01.value).trim().toUpperCase() || grid01StopLossExecution01.value
  grid01StopLossValue01.value = params.stopLossValue ?? grid01StopLossValue01.value
  grid01CreateBehavior01.value = String(params.createBehavior || grid01CreateBehavior01.value).trim().toUpperCase() || grid01CreateBehavior01.value
  grid01TerminateBehavior01.value = String(params.terminateBehavior || grid01TerminateBehavior01.value).trim().toUpperCase() || grid01TerminateBehavior01.value
  grid01Investment01.value = params.investmentAmount ?? grid01Investment01.value
  grid01Leverage01.value = params.leverage ?? grid01Leverage01.value
}

watch(
  () => [props.copiedPlanVersion, props.copiedPlan],
  ([, payload]) => {
    planGrid01ApplyCopiedPlan(payload)
  },
  { deep: true, immediate: true },
)

onMounted(() => {
  addToast({
    preference: 'grid01_guidance',
    title: tGlobal('ui.board_plan.tooltip.grid01_usage_notice_title'),
    message: tGlobal('ui.board_plan.tooltip.grid01_usage_notice_message'),
    type: 'warning',
    size: 'normal',
    duration: 5000,
  })
})

watch(grid01MakerFeeRate01, (nextVal01) => {
  localStorage.setItem(PLAN_GRID01_MAKER_FEE_RATE_STORAGE_KEY01, String(nextVal01 ?? ''))
})

watch(grid01TakerFeeRate01, (nextVal01) => {
  localStorage.setItem(PLAN_GRID01_TAKER_FEE_RATE_STORAGE_KEY01, String(nextVal01 ?? ''))
})

watch(grid01GridCount01, (nextVal01) => {
  const normalizedValue01 = String(nextVal01 ?? '')
  if (!normalizedValue01) {
    localStorage.removeItem(PLAN_GRID01_GRID_COUNT_STORAGE_KEY01)
    return
  }
  localStorage.setItem(PLAN_GRID01_GRID_COUNT_STORAGE_KEY01, normalizedValue01)
})

watch(grid01PriceLower01, (nextVal01) => {
  const normalizedValue01 = String(nextVal01 ?? '').trim()
  if (!normalizedValue01) {
    localStorage.removeItem(PLAN_GRID01_PRICE_LOWER_STORAGE_KEY01)
    return
  }
  localStorage.setItem(PLAN_GRID01_PRICE_LOWER_STORAGE_KEY01, normalizedValue01)
})

watch(grid01PriceUpper01, (nextVal01) => {
  const normalizedValue01 = String(nextVal01 ?? '').trim()
  if (!normalizedValue01) {
    localStorage.removeItem(PLAN_GRID01_PRICE_UPPER_STORAGE_KEY01)
    return
  }
  localStorage.setItem(PLAN_GRID01_PRICE_UPPER_STORAGE_KEY01, normalizedValue01)
})

watch(grid01GridType01, (nextVal01) => {
  const normalizedValue01 = String(nextVal01 ?? '').trim().toUpperCase()
  if (!normalizedValue01) {
    localStorage.removeItem(PLAN_GRID01_GRID_TYPE_STORAGE_KEY01)
    return
  }
  localStorage.setItem(PLAN_GRID01_GRID_TYPE_STORAGE_KEY01, normalizedValue01)
})

watch(grid01TakeProfitMode01, (nextVal01) => {
  const normalizedValue01 = String(nextVal01 ?? '').trim().toUpperCase()
  if (!normalizedValue01) {
    localStorage.removeItem(PLAN_GRID01_TAKE_PROFIT_MODE_STORAGE_KEY01)
    return
  }
  localStorage.setItem(PLAN_GRID01_TAKE_PROFIT_MODE_STORAGE_KEY01, normalizedValue01)
})

watch(grid01Distribution01, (nextVal01) => {
  const normalizedValue01 = String(nextVal01 ?? '').trim().toUpperCase()
  if (!normalizedValue01) {
    localStorage.removeItem(PLAN_GRID01_DISTRIBUTION_STORAGE_KEY01)
    return
  }
  localStorage.setItem(PLAN_GRID01_DISTRIBUTION_STORAGE_KEY01, normalizedValue01)
})

watch(grid01StopLossMode01, (nextVal01) => {
  const normalizedValue01 = String(nextVal01 ?? '').trim().toUpperCase()
  if (!normalizedValue01) {
    localStorage.removeItem(PLAN_GRID01_STOP_LOSS_MODE_STORAGE_KEY01)
    return
  }
  localStorage.setItem(PLAN_GRID01_STOP_LOSS_MODE_STORAGE_KEY01, normalizedValue01)
})

watch(grid01CreateBehavior01, (nextVal01) => {
  const normalizedValue01 = grid01NormalizeCreateBehaviorValue01(nextVal01)
  localStorage.setItem(PLAN_GRID01_CREATE_BEHAVIOR_STORAGE_KEY01, normalizedValue01)
})

watch(grid01TerminateBehavior01, (nextVal01) => {
  const normalizedValue01 = String(nextVal01 ?? '').trim().toUpperCase()
  if (!normalizedValue01) {
    localStorage.removeItem(PLAN_GRID01_TERMINATE_BEHAVIOR_STORAGE_KEY01)
    return
  }
  localStorage.setItem(PLAN_GRID01_TERMINATE_BEHAVIOR_STORAGE_KEY01, normalizedValue01)
})

watch(grid01RsiTimeframe01, (nextVal01) => {
  const normalizedValue01 = String(nextVal01 ?? '').trim()
  if (!normalizedValue01) {
    localStorage.removeItem(PLAN_GRID01_RSI_TIMEFRAME_STORAGE_KEY01)
    return
  }
  localStorage.setItem(PLAN_GRID01_RSI_TIMEFRAME_STORAGE_KEY01, normalizedValue01)
})

const grid01AllGridTypeOptions01 = [
  { value: 'NEUTRAL', label: tGlobal('plan.plan_grid01.text.neutral_grid') },
  {
    value: 'LONG',
    label: tGlobal('plan.plan_grid01.text.long_grid'),
    labelHtml: `<span class="grid01-long-text01">${tGlobal('plan.plan_grid01.text.long_only')}</span>${tGlobal('plan.plan_grid01.text.grid_suffix')}`,
  },
  {
    value: 'SHORT',
    label: tGlobal('plan.plan_grid01.text.short_grid'),
    labelHtml: `<span class="grid01-short-text01">${tGlobal('plan.plan_grid01.text.short_only')}</span>${tGlobal('plan.plan_grid01.text.grid_suffix')}`,
  },
]

const grid01SelectedExchangeId01 = computed(() =>
  String(props.selectedAccount || '')
    .trim()
    .split('/')[0]
    ?.trim()
    .toLowerCase(),
)

const grid01IsHyperliquidAccount01 = computed(() => grid01SelectedExchangeId01.value === 'hyperliquid')

const grid01GridTypeOptions01 = computed(() => {
  if (grid01IsHyperliquidAccount01.value) {
    return grid01AllGridTypeOptions01.filter((item01) => item01.value !== 'NEUTRAL')
  }
  return grid01AllGridTypeOptions01
})

watch(
  grid01IsHyperliquidAccount01,
  (isHyperliquid01) => {
    if (isHyperliquid01 && grid01GridType01.value === 'NEUTRAL') {
      grid01GridType01.value = 'LONG'
    }
  },
  { immediate: true },
)

const grid01DistributionOptions01 = [
  { value: 'ARITH', label: tGlobal('plan.plan_grid01.text.arithmetic_grid') },
  { value: 'GEOM', label: tGlobal('plan.plan_grid01.text.geometric_grid') },
]

const grid01TakeProfitOptions01 = [
  { value: 'NONE', label: tGlobal('plan.plan_grid01.text.create_behavior_none') },
  { value: 'PRICE', label: tGlobal('plan.plan_grid01.text.tp_mode_price') },
  { value: 'PROFIT', label: tGlobal('plan.plan_grid01.text.tp_mode_profit_amount') },
  { value: 'ROI', label: tGlobal('plan.plan_grid01.text.tp_mode_return_rate') },
]

const grid01StopLossOptions01 = [
  { value: 'NONE', label: tGlobal('plan.plan_grid01.text.create_behavior_none') },
  { value: 'PRICE', label: tGlobal('plan.plan_grid01.text.sl_mode_price') },
  { value: 'LOSS', label: tGlobal('plan.plan_grid01.text.sl_mode_loss_amount') },
  { value: 'ROI', label: tGlobal('plan.plan_grid01.text.sl_mode_return_rate') },
]

const grid01ExecutionMethodOptions01 = [
  { value: 'CHASE', label: tGlobal('plan.plan_grid01.text.execution_chase_1s') },
  { value: 'MARKET', label: tGlobal('plan.plan_grid01.text.execution_market') },
]

const grid01RsiTimeframeOptions01 = [
  { value: '1m', label: '1min' },
  { value: '5m', label: '5min' },
  { value: '15m', label: '15min' },
  { value: '1h', label: '1h' },
  { value: '4h', label: '4h' },
  { value: '12h', label: '12h' },
  { value: '1d', label: '1d' },
  { value: '1w', label: '1w' },
]

const grid01CreateBehaviorOptions01 = [
  { value: 'NONE', label: tGlobal('plan.plan_grid01.text.create_behavior_none') },
  { value: 'MARKET', label: tGlobal('plan.plan_grid01.text.create_behavior_market') },
  { value: 'CHASE', label: tGlobal('plan.plan_grid01.text.create_behavior_chase') },
]

const grid01TerminateBehaviorOptions01 = [
  {
    value: 'MARKET_CLOSE_ALL',
    label: tGlobal('plan.plan_grid01.text.terminate_behavior_market_close_all'),
  },
  {
    value: 'CHASE_CLOSE_ALL',
    label: tGlobal('plan.plan_grid01.text.terminate_behavior_chase_close_all'),
  },
  { value: 'KEEP_POSITION', label: tGlobal('plan.plan_grid01.text.terminate_behavior_keep_position') },
]

const grid01ParseNumber01 = (value01) => {
  const parsed01 = Number.parseFloat(value01)
  return Number.isFinite(parsed01) ? parsed01 : 0
}

const grid01NormalizePositiveDecimalText01 = (value01) => {
  const raw01 = String(value01 ?? '').trim()
  if (!raw01) return ''

  const parsed01 = Number.parseFloat(raw01)
  if (!Number.isFinite(parsed01) || parsed01 <= 0) return ''

  return raw01
}

const grid01NormalizePositiveIntegerText01 = (value01) => {
  const raw01 = String(value01 ?? '').trim()
  if (!raw01) return ''

  const parsed01 = Number.parseFloat(raw01)
  if (!Number.isFinite(parsed01) || parsed01 <= 0) return ''

  const normalized01 = Math.floor(parsed01)
  return normalized01 > 0 ? String(normalized01) : ''
}

const grid01NormalizeCreateBehaviorValue01 = (value01) => {
  const normalized01 = String(value01 || '')
    .trim()
    .toUpperCase()

  if (['NONE', 'MARKET', 'CHASE'].includes(normalized01)) return normalized01
  return 'MARKET'
}

const grid01NormalizeExecutionMethodValue01 = (value01, fallback01 = 'MARKET') => {
  const normalized01 = String(value01 || '')
    .trim()
    .toUpperCase()

  if (['MARKET', 'CHASE'].includes(normalized01)) return normalized01
  return fallback01
}

const grid01NormalizeConditionMode01 = (side01, mode01, value01) => {
  const normalizedMode01 = String(mode01 || '')
    .trim()
    .toUpperCase()
  const normalizedValue01 = String(value01 ?? '').trim()
  const validModes01 =
    side01 === 'TP' ? ['NONE', 'PRICE', 'PROFIT', 'ROI'] : ['NONE', 'PRICE', 'LOSS', 'ROI']

  if (normalizedMode01 === 'NONE') return 'NONE'
  if (!normalizedValue01) return 'NONE'
  if (validModes01.includes(normalizedMode01)) return normalizedMode01
  return 'NONE'
}

const grid01NormalizeConditionValue01 = (side01, mode01, value01) => {
  const normalizedMode01 = grid01NormalizeConditionMode01(side01, mode01, value01)
  return normalizedMode01 === 'NONE' ? '' : String(value01 ?? '').trim()
}

const grid01IsTakeProfitExtrasDisabled01 = computed(
  () => String(grid01TakeProfitMode01.value || '').trim().toUpperCase() === 'NONE',
)

const grid01IsStopLossExtrasDisabled01 = computed(
  () => String(grid01StopLossMode01.value || '').trim().toUpperCase() === 'NONE',
)

const grid01HasTakeProfitValue01 = computed(
  () => String(grid01TakeProfitValue01.value ?? '').trim() !== '',
)

const grid01HasStopLossValue01 = computed(
  () => String(grid01StopLossValue01.value ?? '').trim() !== '',
)

const grid01NormalizeBaseSymbol01 = (value01) =>
  String(value01 || '')
    .trim()
    .toUpperCase()

const grid01GetPrecision01 = (value01) => {
  const raw01 = String(value01 ?? '').trim().toLowerCase()
  if (!raw01) return 0
  if (raw01.includes('e-')) {
    const exponent01 = Number.parseInt(raw01.split('e-')[1], 10)
    return Number.isFinite(exponent01) ? exponent01 : 0
  }
  const decimalPart01 = raw01.split('.')[1] || ''
  return decimalPart01.replace(/0+$/, '').length
}

const grid01FormatNumber01 = (value01, precision01 = 8) => {
  if (!Number.isFinite(value01)) return '--'
  const safePrecision01 = Math.max(0, Math.min(12, Number(precision01) || 0))
  const fixedText01 = Number(value01).toFixed(safePrecision01)
  if (safePrecision01 <= 0) return fixedText01
  return fixedText01.replace(/(\.\d*?[1-9])0+$/, '$1').replace(/\.0+$/, '')
}

const grid01NormalizePriceToSignificantDigits01 = (value01, digits01 = 6) => {
  if (!Number.isFinite(value01) || value01 <= 0) return 0
  const safeDigits01 = Math.max(1, Math.min(12, Math.floor(Number(digits01) || 0)))
  return Number.parseFloat(Number(value01).toPrecision(safeDigits01))
}

const grid01FormatPlainSignificantNumber01 = (value01, digits01 = 6) => {
  if (!Number.isFinite(value01) || value01 <= 0) return '--'
  const safeDigits01 = Math.max(1, Math.min(12, Math.floor(Number(digits01) || 0)))
  const normalizedValue01 = grid01NormalizePriceToSignificantDigits01(value01, safeDigits01)
  if (!Number.isFinite(normalizedValue01) || normalizedValue01 <= 0) return '--'

  const absValue01 = Math.abs(normalizedValue01)
  if (absValue01 <= 0) return '--'

  const integerDigits01 = absValue01 >= 1 ? Math.floor(Math.log10(absValue01)) + 1 : 0
  const decimalPlaces01 = integerDigits01 > 0 ? Math.max(0, safeDigits01 - integerDigits01) : safeDigits01
  const fixedText01 = normalizedValue01.toFixed(decimalPlaces01)
  return fixedText01.replace(/(\.\d*?[1-9])0+$/, '$1').replace(/\.0+$/, '')
}

const grid01FormatPriceText01 = (value01, digits01 = 6) => {
  return grid01FormatPlainSignificantNumber01(value01, digits01)
}

const grid01FormatQuoteValue01 = (value01) => {
  if (!Number.isFinite(value01) || value01 <= 0) return '--'
  return grid01FormatNumber01(value01, 2)
}

const grid01TruncateToDecimals01 = (value01, precision01 = 2) => {
  if (!Number.isFinite(value01)) return 0
  const safePrecision01 = Math.max(0, Math.min(8, Number(precision01) || 0))
  const factor01 = 10 ** safePrecision01
  return Math.trunc(value01 * factor01) / factor01
}

const grid01FormatTruncatedQuoteValue01 = (value01, precision01 = 2) => {
  if (!Number.isFinite(value01)) return '--'
  const truncatedValue01 = grid01TruncateToDecimals01(value01, precision01)
  return truncatedValue01.toFixed(precision01)
}

const grid01BuildCompactQuoteApproxText01 = (lowValue01, highValue01) => {
  if (!Number.isFinite(lowValue01) || !Number.isFinite(highValue01)) return ''
  const lowText01 = grid01FormatTruncatedQuoteValue01(lowValue01, 2)
  const highText01 = grid01FormatTruncatedQuoteValue01(highValue01, 2)
  if (lowText01 === '--' || highText01 === '--') return ''
  if (lowText01 === highText01) {
    return tGlobal('plan.grid_common.approx_quote_amount', { p0: lowText01 })
  }
  return tGlobal('plan.grid_common.approx_quote_range', { p0: lowText01, p1: highText01 })
}

const grid01CeilToDecimals01 = (value01, precision01 = 2) => {
  if (!Number.isFinite(value01) || value01 <= 0) return 0
  const safePrecision01 = Math.max(0, Math.min(8, Number(precision01) || 0))
  const factor01 = 10 ** safePrecision01
  return Math.ceil((value01 - 1e-10) * factor01) / factor01
}

const grid01FormatQuoteCeilText01 = (value01, precision01 = 2) => {
  if (!Number.isFinite(value01) || value01 <= 0) return ''
  const safePrecision01 = Math.max(0, Math.min(8, Number(precision01) || 0))
  const ceiledValue01 = grid01CeilToDecimals01(value01, safePrecision01)
  return ceiledValue01.toFixed(safePrecision01)
}

const grid01FormatPercent01 = (value01) => {
  if (!Number.isFinite(value01)) return '--'
  return `${grid01TruncateToDecimals01(value01, 2).toFixed(2)}%`
}

const grid01FocusAndSelectInput01 = (event01) => {
  const input01 = event01.currentTarget?.querySelector('input')
  if (!input01) return
  input01.focus()
  setTimeout(() => {
    input01.select()
  }, 0)
}

const grid01ToggleTriggerCondition01 = () => {
  if (!grid01PriceTriggerEnabled01.value) return
  grid01TriggerCondition01.value = grid01TriggerCondition01.value === '>=' ? '<=' : '>='
}

const grid01SanitizeFeeRateInput01 = (rawValue01) => {
  const text01 = String(rawValue01 ?? '').replace(/[^\d.]/g, '')
  if (text01 === '') return ''
  const firstDotIndex01 = text01.indexOf('.')
  if (firstDotIndex01 === -1) return text01
  const integerPart01 = text01.slice(0, firstDotIndex01)
  const decimalPart01 = text01.slice(firstDotIndex01 + 1).replace(/\./g, '')
  return `${integerPart01}.${decimalPart01}`
}

const grid01NormalizeFeeRateText01 = (rawValue01, fallbackValue01) => {
  const sanitized01 = grid01SanitizeFeeRateInput01(rawValue01).trim()
  if (sanitized01 === '' || sanitized01 === '.') return fallbackValue01
  const parsed01 = Number(sanitized01)
  if (!Number.isFinite(parsed01)) return fallbackValue01
  return sanitized01
}

const grid01HandleMakerFeeRateInput01 = (event01) => {
  const sanitized01 = grid01SanitizeFeeRateInput01(event01?.target?.value)
  if (event01?.target && event01.target.value !== sanitized01) {
    event01.target.value = sanitized01
  }
  grid01MakerFeeRate01.value = sanitized01
}

const grid01FinalizeMakerFeeRateInput01 = () => {
  grid01MakerFeeRate01.value = grid01NormalizeFeeRateText01(
    grid01MakerFeeRate01.value,
    PLAN_GRID01_DEFAULT_MAKER_FEE_RATE01,
  )
}

const grid01HandleTakerFeeRateInput01 = (event01) => {
  const sanitized01 = grid01SanitizeFeeRateInput01(event01?.target?.value)
  if (event01?.target && event01.target.value !== sanitized01) {
    event01.target.value = sanitized01
  }
  grid01TakerFeeRate01.value = sanitized01
}

const grid01FinalizeTakerFeeRateInput01 = () => {
  grid01TakerFeeRate01.value = grid01NormalizeFeeRateText01(
    grid01TakerFeeRate01.value,
    PLAN_GRID01_DEFAULT_TAKER_FEE_RATE01,
  )
}

const grid01RsiPlaceholder01 = computed(() => {
  if (grid01RsiTriggerEnabled01.value) {
    return tGlobal('plan.plan_grid01.placeholder.required')
  }
  if (grid01RsiCondition01.value === '>=') {
    return tGlobal('plan.plan_grid01.placeholder.rsi_recommendation_greater_70')
  }
  if (grid01RsiCondition01.value === '<=') {
    return tGlobal('plan.plan_grid01.placeholder.rsi_recommendation_less_30')
  }
  return ''
})

const grid01IsRsiTriggerCheckboxDisabled01 = computed(() => grid01PriceTriggerEnabled01.value)

const grid01IsPriceTriggerCheckboxDisabled01 = computed(() => grid01RsiTriggerEnabled01.value)

const grid01IsRsiModeDisabled01 = computed(
  () => !grid01RsiTriggerEnabled01.value || grid01IsRsiTriggerCheckboxDisabled01.value,
)

const grid01IsRsiThresholdDisabled01 = computed(
  () => !grid01RsiTriggerEnabled01.value || grid01IsRsiTriggerCheckboxDisabled01.value,
)

const grid01IsRsiTimeframeDisabled01 = computed(
  () => !grid01RsiTriggerEnabled01.value || grid01IsRsiTriggerCheckboxDisabled01.value,
)

const grid01ToggleRsiCondition01 = () => {
  if (grid01IsRsiModeDisabled01.value) return
  grid01RsiCondition01.value = grid01RsiCondition01.value === '>=' ? '<=' : '>='
}

const grid01ToggleRsiTriggerEnabled01 = () => {
  if (grid01IsRsiTriggerCheckboxDisabled01.value && !grid01RsiTriggerEnabled01.value) return
  if (grid01RsiTriggerEnabled01.value) {
    grid01RsiThreshold01.value = ''
  }
  grid01RsiTriggerEnabled01.value = !grid01RsiTriggerEnabled01.value
}

const grid01TogglePriceTriggerEnabled01 = () => {
  if (grid01IsPriceTriggerCheckboxDisabled01.value && !grid01PriceTriggerEnabled01.value) return
  if (grid01PriceTriggerEnabled01.value) {
    grid01TriggerPrice01.value = ''
  }
  grid01PriceTriggerEnabled01.value = !grid01PriceTriggerEnabled01.value
}

const grid01HandleSymbolTabComplete01 = () => {
  emit('handleTabComplete', {
    ...grid01BuildTradePairControlPayload01(POSITION_SCENE_KEYS.TAB_COMPLETE),
    autoComplete: true,
  })
}

watch(
  [() => props.hyperliquidSubmitBlocked, () => props.hyperliquidDexType],
  ([blocked, dexType], [prevBlocked, prevDexType]) => {
    const nextDexType = String(dexType || '').trim().toLowerCase()
    if (blocked || !nextDexType) return
    const becameConfirmed = Boolean(prevBlocked) && !blocked
    const changedConfirmedDex =
      !blocked && String(prevDexType || '').trim().toLowerCase() !== nextDexType
    if (!becameConfirmed && !changedConfirmedDex) return
    emit('refreshSymbolData', grid01BuildTradePairControlPayload01(POSITION_SCENE_KEYS.HL_CONFIRM_SUBNET))
  },
)

const grid01HandlePriceLowerInput01 = (event01) => {
  const nextText01 = grid01NormalizePositiveDecimalText01(event01.target.value)
  grid01PriceLower01.value = nextText01
}

const grid01HandlePriceUpperInput01 = (event01) => {
  const nextText01 = grid01NormalizePositiveDecimalText01(event01.target.value)
  grid01PriceUpper01.value = nextText01
}

const grid01HandleInvestmentInput01 = (event01) => {
  grid01Investment01.value = grid01NormalizePositiveDecimalText01(event01.target.value)
}

const grid01NormalizeRsiThresholdText01 = (value01) => {
  let text01 = String(value01 ?? '').replace(/[^\d.]/g, '')
  if (!text01 || text01 === '.') return ''
  const dotIndex01 = text01.indexOf('.')
  if (dotIndex01 !== -1) {
    text01 =
      text01.slice(0, dotIndex01 + 1) + text01.slice(dotIndex01 + 1).replace(/\./g, '')
  }
  const numeric01 = Number(text01)
  if (!Number.isFinite(numeric01)) return ''
  const clamped01 = Math.min(100, Math.max(0, numeric01))
  return Number.isInteger(clamped01) ? String(clamped01) : String(clamped01)
}

const grid01HandleRsiThresholdInput01 = (event01) => {
  const normalizedValue01 = grid01NormalizeRsiThresholdText01(event01.target.value)
  if (event01?.target && event01.target.value !== normalizedValue01) {
    event01.target.value = normalizedValue01
  }
  grid01RsiThreshold01.value = normalizedValue01
}

const grid01HandleInvestmentTabFill01 = () => {
  if (!grid01MinimumInvestmentDisplay01.value) return
  grid01Investment01.value = grid01MinimumInvestmentDisplay01.value
}

const grid01HandleLeverageInput01 = (event01) => {
  grid01Leverage01.value = grid01NormalizePositiveDecimalText01(event01.target.value)
}

const grid01HandleGridCountInput01 = (event01) => {
  grid01GridCount01.value = grid01NormalizePositiveIntegerText01(event01.target.value)
}

const grid01QuoteCurrency01 = computed(() => String(props.quoteCurrency || '').trim().toUpperCase())
const grid01BaseSymbol01 = computed(() => grid01NormalizeBaseSymbol01(props.symbol))
const grid01TradePairComplete01 = computed(() =>
  isTradePairCompleteForConvenientQuoteMode({
    convenientQuoteUnitEnabled: convenientQuoteUnitEnabled.value,
    symbol: grid01BaseSymbol01.value,
    quoteCurrency: grid01QuoteCurrency01.value,
  }),
)
const grid01LowerPriceValue01 = computed(() => grid01ParseNumber01(grid01PriceLower01.value))
const grid01UpperPriceValue01 = computed(() => grid01ParseNumber01(grid01PriceUpper01.value))
const grid01GridCountValue01 = computed(() => {
  const count01 = Math.floor(grid01ParseNumber01(grid01GridCount01.value))
  return count01 > 0 ? count01 : 0
})

const grid01StepSizeValue01 = computed(() => grid01ParseNumber01(props.stepSize01))
const grid01MinNotionalValue01 = computed(() => grid01ParseNumber01(props.minNotional01))
const grid01ExchangeId01 = computed(() =>
  String(props.selectedAccount || '')
    .split('/')[0]
    .trim()
    .toLowerCase(),
)
const grid01UsesStepOnlyMinQtyRule01 = computed(() =>
  ['okx', 'gateio', 'gate'].includes(grid01ExchangeId01.value),
)
const grid01ResolvedMinNotionalValue01 = computed(() => {
  if (grid01MinNotionalValue01.value > 0) return grid01MinNotionalValue01.value
  if (grid01ExchangeId01.value === 'hyperliquid') return 10
  return 0
})
const grid01ContractSizeValue01 = computed(() => {
  const contractSize01 = grid01ParseNumber01(props.contractSize01)
  return contractSize01 > 0 ? contractSize01 : 1
})

const grid01IsRangeReady01 = computed(
  () =>
    grid01LowerPriceValue01.value > 0 &&
    grid01UpperPriceValue01.value > 0 &&
    grid01UpperPriceValue01.value > grid01LowerPriceValue01.value &&
    grid01GridCountValue01.value > 0,
)

const grid01HasRangeError01 = computed(
  () =>
    grid01LowerPriceValue01.value > 0 &&
    grid01UpperPriceValue01.value > 0 &&
    grid01LowerPriceValue01.value >= grid01UpperPriceValue01.value,
)

const grid01IsCreateBehaviorLocked01 = computed(() => grid01GridType01.value === 'NEUTRAL')

const grid01CreateBehaviorModel01 = computed({
  get() {
    if (grid01IsCreateBehaviorLocked01.value) return 'NONE'
    return grid01NormalizeCreateBehaviorValue01(grid01CreateBehavior01.value)
  },
  set(nextValue01) {
    if (grid01IsCreateBehaviorLocked01.value) return
    grid01CreateBehavior01.value = grid01NormalizeCreateBehaviorValue01(nextValue01)
  },
})

const grid01CreateBehaviorLogicText01 = computed(() => {
  if (grid01GridType01.value === 'LONG') return tGlobal('plan.plan_grid01.tooltip.create_behavior_qty_logic_long')
  if (grid01GridType01.value === 'SHORT') return tGlobal('plan.plan_grid01.tooltip.create_behavior_qty_logic_short')
  return ''
})

const grid01CreateBehaviorExampleText01 = computed(() => {
  if (grid01GridType01.value === 'LONG') return tGlobal('plan.plan_grid01.tooltip.create_behavior_qty_logic_example_long')
  if (grid01GridType01.value === 'SHORT')
    return tGlobal('plan.plan_grid01.tooltip.create_behavior_qty_logic_example_short')
  return ''
})

const grid01LowerPriceMaxAttr01 = computed(() => {
  if (grid01UpperPriceValue01.value <= 0) return undefined

  const maxValue01 = grid01UpperPriceValue01.value - Number.parseFloat(PLAN_GRID01_POSITIVE_DECIMAL_STEP_ATTR01)
  if (maxValue01 <= 0) return undefined

  return maxValue01.toFixed(8)
})

const grid01UpperPriceMinAttr01 = computed(() => {
  if (grid01LowerPriceValue01.value <= 0) return PLAN_GRID01_POSITIVE_DECIMAL_MIN_ATTR01

  const minValue01 = grid01LowerPriceValue01.value + Number.parseFloat(PLAN_GRID01_POSITIVE_DECIMAL_STEP_ATTR01)
  return minValue01.toFixed(8)
})

const grid01LinePrices01 = computed(() => {
  if (!grid01IsRangeReady01.value) return []
  const count01 = grid01GridCountValue01.value
  const lower01 = grid01LowerPriceValue01.value
  const upper01 = grid01UpperPriceValue01.value

  if (grid01Distribution01.value === 'GEOM') {
    const ratio01 = (upper01 / lower01) ** (1 / count01)
    return Array.from({ length: count01 + 1 }, (_, index01) =>
      grid01NormalizePriceToSignificantDigits01(lower01 * ratio01 ** index01),
    )
  }

  const step01 = (upper01 - lower01) / count01
  return Array.from({ length: count01 + 1 }, (_, index01) =>
    grid01NormalizePriceToSignificantDigits01(lower01 + step01 * index01),
  )
})

const grid01InvestmentValue01 = computed(() => grid01ParseNumber01(grid01Investment01.value))
const grid01LeverageValue01 = computed(() => grid01ParseNumber01(grid01Leverage01.value))
const grid01TotalInvestmentValue01 = computed(() => {
  if (grid01InvestmentValue01.value <= 0 || grid01LeverageValue01.value <= 0) return 0
  return grid01InvestmentValue01.value * grid01LeverageValue01.value
})

const grid01QtyIncrement01 = computed(() => grid01StepSizeValue01.value)
const grid01HasMarketRules01 = computed(() => {
  if (grid01StepSizeValue01.value <= 0) return false
  if (grid01UsesStepOnlyMinQtyRule01.value) return true
  return grid01ResolvedMinNotionalValue01.value > 0
})
const grid01QtyPrecision01 = computed(() => grid01GetPrecision01(grid01QtyIncrement01.value))

const grid01RoundCoinQtyDown01 = (rawCoinQty01) => {
  if (!Number.isFinite(rawCoinQty01) || rawCoinQty01 <= 0) return 0
  if (grid01StepSizeValue01.value <= 0) return rawCoinQty01
  return Math.floor((rawCoinQty01 + 1e-10) / grid01StepSizeValue01.value) * grid01StepSizeValue01.value
}

const grid01RoundCoinQtyUp01 = (rawCoinQty01) => {
  if (!Number.isFinite(rawCoinQty01) || rawCoinQty01 <= 0) return 0
  if (grid01StepSizeValue01.value <= 0) return rawCoinQty01
  return Math.ceil(rawCoinQty01 / grid01StepSizeValue01.value - 1e-10) * grid01StepSizeValue01.value
}

const grid01RequiredQtyForPrice01 = (price01) => {
  if (!grid01HasMarketRules01.value) return 0
  if (grid01UsesStepOnlyMinQtyRule01.value) return grid01QtyIncrement01.value
  if (!Number.isFinite(price01) || price01 <= 0) return 0
  const minNotionalQty01 = grid01RoundCoinQtyUp01(grid01ResolvedMinNotionalValue01.value / price01)
  return Math.max(minNotionalQty01, grid01QtyIncrement01.value)
}

const grid01BuildRequirementState01 = (openLinePrices01, emptyIndex01 = -1) => {
  const normalizedOpenLinePrices01 = Array.isArray(openLinePrices01)
    ? openLinePrices01.filter((price01) => Number.isFinite(price01) && price01 > 0)
    : []
  const openLineSum01 = normalizedOpenLinePrices01.reduce((sum01, price01) => sum01 + price01, 0)
  const requiredPerOrderQty01 = normalizedOpenLinePrices01.reduce((maxQty01, price01) => {
    const requiredQty01 = grid01RequiredQtyForPrice01(price01)
    return requiredQty01 > maxQty01 ? requiredQty01 : maxQty01
  }, 0)
  const fullOrderRequirement01 =
    requiredPerOrderQty01 > 0 && openLineSum01 > 0 ? requiredPerOrderQty01 * openLineSum01 : 0

  return {
    emptyIndex01,
    openLinePrices01: normalizedOpenLinePrices01,
    openLineSum01,
    requiredPerOrderQty01,
    fullOrderRequirementRaw01: fullOrderRequirement01,
    fullOrderRequirement01: grid01CeilToDecimals01(fullOrderRequirement01, 2),
  }
}

const grid01RequirementStates01 = computed(() => {
  const linePrices01 = grid01LinePrices01.value
  if (linePrices01.length < 2) return []

  if (grid01GridType01.value === 'LONG') {
    return [grid01BuildRequirementState01(linePrices01.slice(0, -1), linePrices01.length - 1)]
  }

  if (grid01GridType01.value === 'SHORT') {
    return [grid01BuildRequirementState01(linePrices01.slice(1), 0)]
  }

  return linePrices01.map((_, emptyIndex01) =>
    grid01BuildRequirementState01(
      linePrices01.filter((__, index01) => index01 !== emptyIndex01),
      emptyIndex01,
    ),
  )
})

const grid01RequirementBasisState01 = computed(() => {
  const states01 = grid01RequirementStates01.value.filter(
    (state01) => state01.openLinePrices01.length > 0 && state01.openLineSum01 > 0,
  )
  if (states01.length === 0) return grid01BuildRequirementState01([], -1)

  return states01.reduce((bestState01, currentState01) => {
    if (currentState01.fullOrderRequirement01 > bestState01.fullOrderRequirement01 + 1e-10) {
      return currentState01
    }

    if (
      Math.abs(currentState01.fullOrderRequirement01 - bestState01.fullOrderRequirement01) <= 1e-10
    ) {
      if (currentState01.fullOrderRequirementRaw01 > bestState01.fullOrderRequirementRaw01 + 1e-10) {
        return currentState01
      }

      if (currentState01.requiredPerOrderQty01 > bestState01.requiredPerOrderQty01 + 1e-10) {
        return currentState01
      }

      if (
        Math.abs(currentState01.requiredPerOrderQty01 - bestState01.requiredPerOrderQty01) <=
          1e-10 &&
        currentState01.openLineSum01 > bestState01.openLineSum01 + 1e-10
      ) {
        return currentState01
      }
    }

    return bestState01
  })
})

const grid01RequirementOpenLineSum01 = computed(
  () => grid01RequirementBasisState01.value.openLineSum01,
)
const grid01MinimumPerOrderQtyValue01 = computed(
  () => grid01RequirementBasisState01.value.requiredPerOrderQty01,
)
const grid01FullOrderRequirementValue01 = computed(
  () => grid01RequirementBasisState01.value.fullOrderRequirement01,
)
const grid01MinimumInvestmentValue01 = computed(() => {
  if (grid01FullOrderRequirementValue01.value <= 0 || grid01LeverageValue01.value <= 0) return 0
  return grid01CeilToDecimals01(
    grid01FullOrderRequirementValue01.value / grid01LeverageValue01.value,
    2,
  )
})
const grid01MinimumInvestmentDisplay01 = computed(() =>
  grid01FormatQuoteCeilText01(grid01MinimumInvestmentValue01.value, 2),
)
const grid01MinimumInvestmentCompareValue01 = computed(() =>
  grid01ParseNumber01(grid01MinimumInvestmentDisplay01.value),
)
const grid01SuggestedMarginSourceInvestmentValue01 = computed(() => {
  if (grid01MinimumInvestmentCompareValue01.value > 0) {
    if (grid01InvestmentValue01.value <= 0) return grid01MinimumInvestmentCompareValue01.value
    return Math.max(grid01InvestmentValue01.value, grid01MinimumInvestmentCompareValue01.value)
  }
  return grid01InvestmentValue01.value > 0 ? grid01InvestmentValue01.value : 0
})
const grid01InvestmentPlaceholder01 = computed(() => {
  if (grid01MinimumInvestmentDisplay01.value) {
    return `≥ ${grid01MinimumInvestmentDisplay01.value}`
  }
  return tGlobal('plan.plan_grid01.placeholder.investment_amount')
})
const grid01MinimumInvestmentText01 = computed(() => {
  if (!grid01MinimumInvestmentDisplay01.value) return ''
  return tGlobal('plan.plan_grid01.tooltip.minimum_investment_param0_param1', {
    p0: grid01MinimumInvestmentDisplay01.value,
    p1: grid01QuoteCurrency01.value,
  })
})
const grid01HasInvestmentError01 = computed(() => {
  if (grid01InvestmentValue01.value <= 0 || grid01MinimumInvestmentCompareValue01.value <= 0) {
    return false
  }
  return grid01InvestmentValue01.value + 1e-10 < grid01MinimumInvestmentCompareValue01.value
})

const grid01PerOrderQtyValue01 = computed(() => {
  if (!grid01HasMarketRules01.value) return 0
  if (grid01TotalInvestmentValue01.value <= 0 || grid01RequirementOpenLineSum01.value <= 0) return 0
  const rawCoinQty01 = grid01TotalInvestmentValue01.value / grid01RequirementOpenLineSum01.value
  return grid01RoundCoinQtyDown01(rawCoinQty01)
})

const grid01PerOrderQtyText01 = computed(() => {
  if (grid01PerOrderQtyValue01.value <= 0 || !grid01BaseSymbol01.value) return '--'
  return `${grid01FormatNumber01(grid01PerOrderQtyValue01.value, grid01QtyPrecision01.value)} ${grid01BaseSymbol01.value}`
})

const grid01PerOrderQtyQuoteRangeText01 = computed(() => {
  if (
    grid01PerOrderQtyValue01.value <= 0 ||
    grid01LowerPriceValue01.value <= 0 ||
    grid01UpperPriceValue01.value <= 0 ||
    !grid01QuoteCurrency01.value
  ) {
    return ''
  }

  const lowQuoteValue01 = grid01PerOrderQtyValue01.value * grid01LowerPriceValue01.value
  const highQuoteValue01 = grid01PerOrderQtyValue01.value * grid01UpperPriceValue01.value
  return grid01BuildCompactQuoteApproxText01(lowQuoteValue01, highQuoteValue01)
})

const grid01PerOrderQtyDisplayText01 = computed(() => {
  if (grid01PerOrderQtyText01.value === '--') return '--'
  if (!grid01PerOrderQtyQuoteRangeText01.value) return grid01PerOrderQtyText01.value
  return `${grid01PerOrderQtyQuoteRangeText01.value} ${grid01PerOrderQtyText01.value}`
})

const grid01PerOrderQtyApproxText01 = computed(() => grid01PerOrderQtyQuoteRangeText01.value)

const grid01GridSpacingText01 = computed(() => {
  if (!grid01IsRangeReady01.value || grid01LinePrices01.value.length < 2) return '--'
  const quoteCurrency01 = grid01QuoteCurrency01.value

  if (grid01Distribution01.value === 'GEOM') {
    const spacingList01 = []
    for (let index01 = 1; index01 < grid01LinePrices01.value.length; index01 += 1) {
      const prevPrice01 = grid01LinePrices01.value[index01 - 1]
      const nextPrice01 = grid01LinePrices01.value[index01]
      const spacing01 = nextPrice01 - prevPrice01
      if (Number.isFinite(spacing01) && spacing01 > 0) spacingList01.push(spacing01)
    }

    if (spacingList01.length === 0) return '--'

    const averageSpacing01 =
      spacingList01.reduce((sum01, spacing01) => sum01 + spacing01, 0) / spacingList01.length
    const spacingText01 = grid01FormatPriceText01(averageSpacing01)
    return spacingText01 === '--' ? '--' : `≈ ${spacingText01} ${quoteCurrency01}`
  }

  const spacing01 =
    (grid01UpperPriceValue01.value - grid01LowerPriceValue01.value) / grid01GridCountValue01.value
  const spacingText01 = grid01FormatPriceText01(spacing01)
  return spacingText01 === '--' ? '--' : `${spacingText01} ${quoteCurrency01}`
})

const grid01EffectiveTotalInvestmentValue01 = computed(() => {
  if (!grid01HasMarketRules01.value) return 0
  if (
    grid01SuggestedMarginSourceInvestmentValue01.value <= 0 ||
    grid01LeverageValue01.value <= 0 ||
    grid01RequirementOpenLineSum01.value <= 0
  ) {
    return 0
  }

  const sourceTotalInvestment01 =
    grid01SuggestedMarginSourceInvestmentValue01.value * grid01LeverageValue01.value
  if (sourceTotalInvestment01 <= 0) return 0

  const effectivePerOrderQty01 = grid01RoundCoinQtyDown01(
    sourceTotalInvestment01 / grid01RequirementOpenLineSum01.value,
  )
  if (effectivePerOrderQty01 <= 0) return 0

  return effectivePerOrderQty01 * grid01RequirementOpenLineSum01.value
})

const grid01EffectiveInvestmentValue01 = computed(() => {
  if (grid01EffectiveTotalInvestmentValue01.value <= 0 || grid01LeverageValue01.value <= 0) return 0
  return grid01EffectiveTotalInvestmentValue01.value / grid01LeverageValue01.value
})

const grid01StepMetaText01 = computed(() => {
  if (grid01StepSizeValue01.value <= 0) return '--'
  const stepText01 = grid01FormatNumber01(
    grid01StepSizeValue01.value,
    grid01GetPrecision01(props.stepSize01),
  )
  return grid01BaseSymbol01.value ? `${stepText01} ${grid01BaseSymbol01.value}` : stepText01
})

const grid01MinNotionalMetaText01 = computed(() => {
  if (grid01ResolvedMinNotionalValue01.value <= 0) return '--'
  return `${grid01FormatNumber01(grid01ResolvedMinNotionalValue01.value, 2)} ${grid01QuoteCurrency01.value}`
})

const grid01FeeRateValue01 = computed(() => grid01ParseNumber01(grid01MakerFeeRate01.value))
const grid01TakerFeeRateValue01 = computed(() => grid01ParseNumber01(grid01TakerFeeRate01.value))
const grid01NetProfitList01 = computed(() => {
  const linePrices01 = grid01LinePrices01.value
  if (linePrices01.length < 2) return []

  const feeDeduction01 = grid01FeeRateValue01.value * 2

  return linePrices01
    .slice(0, -1)
    .map((lowerPrice01, index01) => {
      const upperPrice01 = linePrices01[index01 + 1]
      if (lowerPrice01 <= 0 || upperPrice01 <= lowerPrice01) return null
      const grossPct01 = ((upperPrice01 - lowerPrice01) / lowerPrice01) * 100
      return grossPct01 - feeDeduction01
    })
    .filter((value01) => Number.isFinite(value01))
})

const grid01ProfitFloor01 = computed(() => {
  if (grid01NetProfitList01.value.length === 0) return 0
  return Math.min(...grid01NetProfitList01.value)
})

const grid01ProfitCeiling01 = computed(() => {
  if (grid01NetProfitList01.value.length === 0) return 0
  return Math.max(...grid01NetProfitList01.value)
})

const grid01ProfitDisplay01 = computed(() => {
  if (grid01NetProfitList01.value.length === 0) return '--'
  if (grid01Distribution01.value === 'GEOM') {
    return grid01FormatPercent01(grid01NetProfitList01.value[0])
  }
  return `${grid01FormatPercent01(grid01ProfitFloor01.value)}~${grid01FormatPercent01(grid01ProfitCeiling01.value)}`
})

const grid01QuoteProfitList01 = computed(() => {
  if (
    grid01NetProfitList01.value.length === 0 ||
    grid01PerOrderQtyValue01.value <= 0 ||
    !grid01QuoteCurrency01.value ||
    grid01LinePrices01.value.length < 2
  ) {
    return []
  }

  const feeDeductionPct01 = grid01FeeRateValue01.value * 2
  return grid01LinePrices01.value
    .slice(0, -1)
    .map((lowerPrice01, index01) => {
      const upperPrice01 = grid01LinePrices01.value[index01 + 1]
      if (lowerPrice01 <= 0 || upperPrice01 <= lowerPrice01) return null
      const grossQuoteProfit01 = grid01PerOrderQtyValue01.value * (upperPrice01 - lowerPrice01)
      const feeQuote01 = grid01PerOrderQtyValue01.value * lowerPrice01 * (feeDeductionPct01 / 100)
      return grossQuoteProfit01 - feeQuote01
    })
    .filter((value01) => Number.isFinite(value01))
})

const grid01QuoteProfitFloor01 = computed(() => {
  if (grid01QuoteProfitList01.value.length === 0) return 0
  return Math.min(...grid01QuoteProfitList01.value)
})

const grid01QuoteProfitCeiling01 = computed(() => {
  if (grid01QuoteProfitList01.value.length === 0) return 0
  return Math.max(...grid01QuoteProfitList01.value)
})

const grid01ProfitDisplayShouldWarn01 = computed(() => {
  if (grid01QuoteProfitList01.value.length === 0) return false
  return grid01QuoteProfitFloor01.value < 0.01
})

const grid01PerGridProfitQuoteRangeText01 = computed(() => {
  if (grid01QuoteProfitList01.value.length === 0) return ''
  return grid01BuildCompactQuoteApproxText01(
    grid01QuoteProfitFloor01.value,
    grid01QuoteProfitCeiling01.value,
  )
})

const grid01PerGridProfitDisplayText01 = computed(() => {
  if (grid01ProfitDisplay01.value === '--') return '--'
  if (!grid01PerGridProfitQuoteRangeText01.value) return grid01ProfitDisplay01.value
  return `${grid01PerGridProfitQuoteRangeText01.value} ${grid01ProfitDisplay01.value}`
})

const grid01PerGridProfitApproxText01 = computed(() => grid01PerGridProfitQuoteRangeText01.value)

const grid01BuildEstimatedLiqDisplay01 = (price01, operator01) => {
  if (!Number.isFinite(price01)) {
    return {
      operator01: '',
      priceText01: '--',
      text01: '--',
      inRange01: false,
    }
  }

  if (price01 <= 0 && operator01) {
    return {
      operator01,
      priceText01: '0',
      text01: `${operator01} 0`,
      inRange01: false,
    }
  }

  if (price01 <= 0) {
    return {
      operator01: '',
      priceText01: '--',
      text01: '--',
      inRange01: false,
    }
  }

  const normalizedPrice01 = grid01NormalizePriceToSignificantDigits01(price01)
  const priceText01 = grid01FormatPriceText01(normalizedPrice01)
  const inRange01 =
    grid01IsRangeReady01.value &&
    normalizedPrice01 >= grid01LowerPriceValue01.value - 1e-10 &&
    normalizedPrice01 <= grid01UpperPriceValue01.value + 1e-10

  return {
    operator01,
    priceText01,
    text01: `${operator01} ${priceText01}`,
    inRange01,
  }
}

const grid01EstimateLongSideLiqPrice01 = (openLinePrices01) => {
  if (
    grid01InvestmentValue01.value <= 0 ||
    grid01PerOrderQtyValue01.value <= 0 ||
    !Array.isArray(openLinePrices01) ||
    openLinePrices01.length === 0
  ) {
    return 0
  }

  let filledSum01 = 0
  let filledCount01 = 0
  let estimatedPrice01 = 0

  for (let index01 = openLinePrices01.length - 1; index01 >= 0; index01 -= 1) {
    filledSum01 += openLinePrices01[index01]
    filledCount01 += 1
    estimatedPrice01 =
      (filledSum01 - grid01InvestmentValue01.value / grid01PerOrderQtyValue01.value) /
      filledCount01

    if (index01 === 0) break

    const nextOpenPrice01 = openLinePrices01[index01 - 1]
    if (estimatedPrice01 >= nextOpenPrice01 - 1e-10) {
      break
    }
  }

  return estimatedPrice01
}

const grid01EstimateShortSideLiqPrice01 = (openLinePrices01) => {
  if (
    grid01InvestmentValue01.value <= 0 ||
    grid01PerOrderQtyValue01.value <= 0 ||
    !Array.isArray(openLinePrices01) ||
    openLinePrices01.length === 0
  ) {
    return 0
  }

  let filledSum01 = 0
  let filledCount01 = 0
  let estimatedPrice01 = 0

  for (let index01 = 0; index01 < openLinePrices01.length; index01 += 1) {
    filledSum01 += openLinePrices01[index01]
    filledCount01 += 1
    estimatedPrice01 =
      (filledSum01 + grid01InvestmentValue01.value / grid01PerOrderQtyValue01.value) /
      filledCount01

    if (index01 === openLinePrices01.length - 1) break

    const nextOpenPrice01 = openLinePrices01[index01 + 1]
    if (estimatedPrice01 <= nextOpenPrice01 + 1e-10) {
      break
    }
  }

  return estimatedPrice01
}

const grid01EstimatedLiqLongDisplay01 = computed(() => {
  if (!['LONG', 'NEUTRAL'].includes(grid01GridType01.value)) {
    return grid01BuildEstimatedLiqDisplay01(0, '')
  }
  if (grid01LinePrices01.value.length < 2) {
    return grid01BuildEstimatedLiqDisplay01(0, '')
  }

  const openLinePrices01 = grid01LinePrices01.value.slice(0, -1)
  return grid01BuildEstimatedLiqDisplay01(grid01EstimateLongSideLiqPrice01(openLinePrices01), '>')
})

const grid01EstimatedLiqShortDisplay01 = computed(() => {
  if (!['SHORT', 'NEUTRAL'].includes(grid01GridType01.value)) {
    return grid01BuildEstimatedLiqDisplay01(0, '')
  }
  if (grid01LinePrices01.value.length < 2) {
    return grid01BuildEstimatedLiqDisplay01(0, '')
  }

  const openLinePrices01 = grid01LinePrices01.value.slice(1)
  return grid01BuildEstimatedLiqDisplay01(
    grid01EstimateShortSideLiqPrice01(openLinePrices01),
    '<',
  )
})

const grid01SuggestedMarginValue01 = computed(() => {
  if (grid01EffectiveInvestmentValue01.value <= 0 || grid01EffectiveTotalInvestmentValue01.value <= 0) {
    return 0
  }
  return grid01EffectiveInvestmentValue01.value + grid01EffectiveTotalInvestmentValue01.value * 0.05
})

const grid01SuggestedMarginDisplay01 = computed(() => {
  if (grid01SuggestedMarginValue01.value <= 0) {
    return {
      hasValue01: false,
      prefix01: '',
      amount01: '--',
      suffix01: '',
      text01: '--',
    }
  }

  const amountText01 = grid01FormatQuoteValue01(grid01SuggestedMarginValue01.value)
  const currencyText01 = grid01QuoteCurrency01.value

  return {
    hasValue01: true,
    prefix01: '≥',
    amount01: amountText01,
    suffix01: currencyText01,
    text01: tGlobal('plan.plan_grid01.text.suggested_at_least_param0_param1', {
      p0: amountText01,
      p1: currencyText01,
    }),
  }
})

const grid01SummaryRows01 = computed(() => {
  const quoteCurrency01 = grid01QuoteCurrency01.value
  const totalInvestmentText01 =
    grid01TotalInvestmentValue01.value > 0
      ? `${grid01FormatQuoteValue01(grid01TotalInvestmentValue01.value)} ${quoteCurrency01}`
      : '--'

  return {
    totalInvestment01: totalInvestmentText01,
    perOrderQty01: grid01PerOrderQtyText01.value,
    perOrderQtyApprox01: grid01PerOrderQtyApproxText01.value,
    gridSpacing01: grid01GridSpacingText01.value,
    perGridProfit01: grid01ProfitDisplay01.value,
    perGridProfitApprox01: grid01PerGridProfitApproxText01.value,
    suggestedMargin01: grid01SuggestedMarginDisplay01.value.text01,
  }
})

const grid01TakeProfitMeta01 = computed(() => {
  if (grid01TakeProfitMode01.value === 'PRICE') {
    if (grid01GridType01.value === 'SHORT') {
      return { prefix01: tGlobal('plan.plan_grid01.text.condition_compare_lte'), suffix01: '', prefixType01: 'compare' }
    }
    if (grid01GridType01.value === 'NEUTRAL') {
      return { prefix01: tGlobal('plan.plan_grid01.text.condition_compare_cross_short'), suffix01: '', prefixType01: 'compare' }
    }
    return { prefix01: tGlobal('plan.plan_grid01.text.condition_compare_gte'), suffix01: '', prefixType01: 'compare' }
  }
  if (grid01TakeProfitMode01.value === 'PROFIT') {
    return { prefix01: '+', suffix01: 'U', prefixType01: 'sign' }
  }
  if (grid01TakeProfitMode01.value === 'ROI') {
    return { prefix01: '+', suffix01: '%', prefixType01: 'sign' }
  }
  return { prefix01: '', suffix01: '', prefixType01: '' }
})

const grid01StopLossMeta01 = computed(() => {
  if (grid01StopLossMode01.value === 'PRICE') {
    if (grid01GridType01.value === 'SHORT') {
      return { prefix01: tGlobal('plan.plan_grid01.text.condition_compare_gte'), suffix01: '', prefixType01: 'compare' }
    }
    if (grid01GridType01.value === 'NEUTRAL') {
      return { prefix01: tGlobal('plan.plan_grid01.text.condition_compare_cross_short'), suffix01: '', prefixType01: 'compare' }
    }
    return { prefix01: tGlobal('plan.plan_grid01.text.condition_compare_lte'), suffix01: '', prefixType01: 'compare' }
  }
  if (grid01StopLossMode01.value === 'LOSS') {
    return { prefix01: '-', suffix01: 'U', prefixType01: 'sign' }
  }
  if (grid01StopLossMode01.value === 'ROI') {
    return { prefix01: '-', suffix01: '%', prefixType01: 'sign' }
  }
  return { prefix01: '', suffix01: '', prefixType01: '' }
})

const grid01TakeProfitAffixWrapperClass01 = computed(() => [
  {
    'grid01-affix-prefix-compact01': Boolean(grid01TakeProfitMeta01.value.prefix01),
    'grid01-affix-suffix-compact01': Boolean(grid01TakeProfitMeta01.value.suffix01),
  },
])

const grid01StopLossAffixWrapperClass01 = computed(() => [
  {
    'grid01-affix-prefix-compact01': Boolean(grid01StopLossMeta01.value.prefix01),
    'grid01-affix-suffix-compact01': Boolean(grid01StopLossMeta01.value.suffix01),
  },
])

const grid01CanGenerate01 = computed(() => {
  if (grid01PmBlockedReason01.value) return false
  if (props.hyperliquidSubmitBlocked) return false
  if (props.isSubmitting) return false
  if (grid01RsiTriggerEnabled01.value && String(grid01RsiThreshold01.value ?? '').trim() === '') return false
  if (grid01PriceTriggerEnabled01.value && String(grid01TriggerPrice01.value ?? '').trim() === '') return false
  if (!grid01TradePairComplete01.value) return false
  if (!grid01IsRangeReady01.value) return false
  if (!grid01HasMarketRules01.value) return false
  if (!grid01IsTakeProfitExtrasDisabled01.value && !grid01HasTakeProfitValue01.value) return false
  if (!grid01IsStopLossExtrasDisabled01.value && !grid01HasStopLossValue01.value) return false
  if (grid01TotalInvestmentValue01.value <= 0) return false
  if (grid01HasInvestmentError01.value) return false
  if (grid01PerOrderQtyValue01.value <= 0) return false
  if (
    grid01MinimumPerOrderQtyValue01.value > 0 &&
    grid01PerOrderQtyValue01.value + 1e-10 < grid01MinimumPerOrderQtyValue01.value
  ) {
    return false
  }
  if (grid01QuoteProfitList01.value.length > 0 && grid01QuoteProfitFloor01.value < 0.01) return false
  return true
})

const grid01GenerateButtonTitle01 = computed(() => {
  if (grid01PmBlockedReason01.value) return grid01PmBlockedReason01.value
  if (props.hyperliquidSubmitBlocked) {
    return tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
  }
  if (grid01RsiTriggerEnabled01.value && String(grid01RsiThreshold01.value ?? '').trim() === '') {
    return tGlobal('plan.plan_grid01.dialog.rsi_threshold_required')
  }
  if (grid01PriceTriggerEnabled01.value && String(grid01TriggerPrice01.value ?? '').trim() === '') {
    return tGlobal('plan.plan_grid01.dialog.price_trigger_required')
  }
  if (!grid01TradePairComplete01.value) return tGlobal('plan.plan_grid01.tooltip.need_symbol')
  if (!grid01IsRangeReady01.value) return tGlobal('plan.plan_grid01.tooltip.need_valid_range')
  if (!grid01HasMarketRules01.value) return tGlobal('plan.plan_grid01.tooltip.fetching_symbol_market_data')
  if (!grid01IsTakeProfitExtrasDisabled01.value && !grid01HasTakeProfitValue01.value) {
    return tGlobal('plan.plan_grid01.dialog.take_profit_value_required')
  }
  if (!grid01IsStopLossExtrasDisabled01.value && !grid01HasStopLossValue01.value) {
    return tGlobal('plan.plan_grid01.dialog.stop_loss_value_required')
  }
  if (grid01HasInvestmentError01.value) {
    return grid01MinimumInvestmentText01.value
  }
  if (grid01TotalInvestmentValue01.value <= 0 || grid01PerOrderQtyValue01.value <= 0) {
    return tGlobal('plan.plan_grid01.tooltip.need_valid_investment')
  }
  if (
    grid01MinimumPerOrderQtyValue01.value > 0 &&
    grid01PerOrderQtyValue01.value + 1e-10 < grid01MinimumPerOrderQtyValue01.value
  ) {
    return grid01MinimumInvestmentText01.value || tGlobal('plan.plan_grid01.tooltip.need_valid_investment')
  }
  if (grid01QuoteProfitList01.value.length > 0 && grid01QuoteProfitFloor01.value < 0.01) {
    return tGlobal('plan.plan_grid01.tooltip.profit_too_low')
  }
  return tGlobal('plan.plan_grid01.tooltip.generate_stage01_placeholder')
})

const grid01GenerateButtonText01 = computed(() => {
  if (props.hyperliquidSubmitBlocked) {
    return tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
  }
  if (!grid01TradePairComplete01.value || !grid01IsRangeReady01.value) {
    return tGlobal('plan.plan_grid01.text.generate_strategy_cards')
  }
  if (!grid01HasMarketRules01.value) {
    return tGlobal('plan.plan_grid01.tooltip.fetching_symbol_market_data')
  }
  return tGlobal('plan.plan_grid01.text.generate_strategy_cards')
})

const grid01GenerateButtonClass01 = computed(() => {
  if (grid01GridType01.value === 'SHORT') return 'btn-red'
  if (grid01GridType01.value === 'NEUTRAL') return 'btn-purple'
  return 'btn-green'
})

const grid01ResolveGridTypeLabel01 = (gridType01) => {
  if (gridType01 === 'LONG') return tGlobal('plan.plan_grid01.text.long_grid')
  if (gridType01 === 'SHORT') return tGlobal('plan.plan_grid01.text.short_grid')
  return tGlobal('plan.plan_grid01.text.neutral_grid')
}

const grid01ResolveDistributionLabel01 = (distribution01) => {
  if (distribution01 === 'GEOM') return tGlobal('plan.plan_grid01.text.geometric_grid')
  return tGlobal('plan.plan_grid01.text.arithmetic_grid')
}

const grid01ResolveCreateBehaviorLabel01 = (behavior01) => {
  if (behavior01 === 'MARKET') return tGlobal('plan.plan_grid01.text.create_behavior_market')
  if (behavior01 === 'CHASE') return tGlobal('plan.plan_grid01.text.create_behavior_chase')
  return tGlobal('plan.plan_grid01.text.create_behavior_none')
}

const grid01ResolveExecutionMethodLabel01 = (execution01) => {
  const normalized01 = grid01NormalizeExecutionMethodValue01(execution01, 'MARKET')
  if (normalized01 === 'CHASE') return tGlobal('plan.plan_grid01.text.execution_chase_1s')
  return tGlobal('plan.plan_grid01.text.execution_market')
}

const grid01ResolveTerminateBehaviorLabel01 = (behavior01) => {
  if (behavior01 === 'KEEP_POSITION') {
    return tGlobal('plan.plan_grid01.text.terminate_behavior_keep_position')
  }
  if (behavior01 === 'CHASE_CLOSE_ALL') {
    return tGlobal('plan.plan_grid01.text.terminate_behavior_chase_close_all')
  }
  return tGlobal('plan.plan_grid01.text.terminate_behavior_market_close_all')
}

const grid01ResolveTriggerSummary01 = () => {
  if (grid01PriceTriggerEnabled01.value && grid01TriggerPrice01.value) {
    return `${grid01TriggerCondition01.value} ${grid01TriggerPrice01.value}`
  }
  if (grid01RsiTriggerEnabled01.value && grid01RsiThreshold01.value) {
    return `RSI(${grid01RsiTimeframe01.value})${grid01RsiCondition01.value}${grid01RsiThreshold01.value}`
  }
  return tGlobal('plan.plan_grid01.text.create_behavior_none')
}

const grid01ResolveConditionSummary01 = (mode01, value01, side01) => {
  const normalizedMode01 = grid01NormalizeConditionMode01(side01, mode01, value01)
  const normalizedValue01 = grid01NormalizeConditionValue01(side01, mode01, value01)
  const normalizedGridType01 = String(grid01GridType01.value || '')
    .trim()
    .toUpperCase()

  if (normalizedMode01 === 'NONE') return tGlobal('plan.plan_grid01.text.create_behavior_none')

  let compareText01 = tGlobal('plan.plan_grid01.text.condition_compare_gte')
  if (normalizedMode01 === 'PRICE' && normalizedGridType01 === 'NEUTRAL') {
    compareText01 = tGlobal('plan.plan_grid01.text.condition_compare_cross')
  } else if (side01 === 'SL') {
    compareText01 = tGlobal('plan.plan_grid01.text.condition_compare_lte')
    if (normalizedMode01 === 'PRICE' && normalizedGridType01 === 'SHORT') {
      compareText01 = tGlobal('plan.plan_grid01.text.condition_compare_gte')
    }
  } else if (normalizedMode01 === 'PRICE' && normalizedGridType01 === 'SHORT') {
    compareText01 = tGlobal('plan.plan_grid01.text.condition_compare_lte')
  }

  if (normalizedMode01 === 'PRICE') {
    return `${tGlobal(
      side01 === 'TP' ? 'plan.plan_grid01.text.tp_mode_price' : 'plan.plan_grid01.text.sl_mode_price',
    )} ${compareText01} ${normalizedValue01}`
  }

  if (normalizedMode01 === 'PROFIT') {
    return `${tGlobal('plan.plan_grid01.text.tp_mode_profit_amount')} ${compareText01} ${normalizedValue01} ${grid01QuoteCurrency01.value}`
  }

  if (normalizedMode01 === 'LOSS') {
    return `${tGlobal('plan.plan_grid01.text.sl_mode_loss_amount')} ${compareText01} -${normalizedValue01} ${grid01QuoteCurrency01.value}`
  }

  return `${tGlobal('plan.plan_grid01.text.tp_mode_return_rate')} ${compareText01} ${side01 === 'TP' ? '' : '-'}${normalizedValue01}%`
}

const grid01BuildConfirmMessage01 = () => {
  return tGlobal('plan.plan_grid01.dialog.confirm_create_plan_param0_param1_param2_param3_param4_param5_param6', {
    p0: `${grid01BaseSymbol01.value}/${grid01QuoteCurrency01.value}`,
    p1: `${grid01ResolveGridTypeLabel01(grid01GridType01.value)} (${grid01ResolveDistributionLabel01(
      grid01Distribution01.value,
    )})`,
    p2: `${grid01PriceLower01.value} ~ ${grid01PriceUpper01.value}`,
    p3: grid01GridCount01.value,
    p4: `${grid01FormatQuoteValue01(grid01InvestmentValue01.value)} ${grid01QuoteCurrency01.value}`,
    p5: `${grid01FormatNumber01(grid01LeverageValue01.value, 2)}×`,
    p6: `${grid01FormatQuoteValue01(grid01TotalInvestmentValue01.value)} ${grid01QuoteCurrency01.value}`,
  })
}

const grid01BuildExecuteParams01 = () => {
  const longLiqDisplay01 = grid01EstimatedLiqLongDisplay01.value
  const shortLiqDisplay01 = grid01EstimatedLiqShortDisplay01.value
  const takeProfitModeFinal01 = grid01NormalizeConditionMode01(
    'TP',
    grid01TakeProfitMode01.value,
    grid01TakeProfitValue01.value,
  )
  const takeProfitValueFinal01 = grid01NormalizeConditionValue01(
    'TP',
    grid01TakeProfitMode01.value,
    grid01TakeProfitValue01.value,
  )
  const stopLossModeFinal01 = grid01NormalizeConditionMode01(
    'SL',
    grid01StopLossMode01.value,
    grid01StopLossValue01.value,
  )
  const stopLossValueFinal01 = grid01NormalizeConditionValue01(
    'SL',
    grid01StopLossMode01.value,
    grid01StopLossValue01.value,
  )

  return {
    symbol: `${grid01BaseSymbol01.value}/${grid01QuoteCurrency01.value}`,
    quoteCurrency: grid01QuoteCurrency01.value,
    orderMode: 'BY_QUOTE',
    totalAmount: grid01TotalInvestmentValue01.value,
    totalInvestment: grid01TotalInvestmentValue01.value,
    investmentAmount: grid01InvestmentValue01.value,
    leverage: grid01LeverageValue01.value,
    gridType: grid01GridType01.value,
    gridDistribution: grid01Distribution01.value,
    priceLower: grid01LowerPriceValue01.value,
    priceUpper: grid01UpperPriceValue01.value,
    priceRangeText: `${grid01PriceLower01.value}~${grid01PriceUpper01.value}`,
    gridCount: grid01GridCountValue01.value,
    makerFeeRate: grid01FeeRateValue01.value,
    makerFeeRateText: `${grid01FormatNumber01(grid01FeeRateValue01.value, 4)}%`,
    takerFeeRate: grid01TakerFeeRateValue01.value,
    takerFeeRateText: `${grid01FormatNumber01(grid01TakerFeeRateValue01.value, 4)}%`,
    triggerEnabledPrice: grid01PriceTriggerEnabled01.value,
    triggerEnabledRsi: grid01RsiTriggerEnabled01.value,
    triggerSummary: grid01ResolveTriggerSummary01(),
    triggerPrice: grid01PriceTriggerEnabled01.value ? grid01TriggerPrice01.value : '',
    triggerCondition: grid01PriceTriggerEnabled01.value ? grid01TriggerCondition01.value : '',
    rsiMode: grid01RsiTriggerEnabled01.value ? grid01RsiCondition01.value : 'NONE',
    rsiThreshold: grid01RsiTriggerEnabled01.value ? grid01RsiThreshold01.value : '',
    rsiTimeframe: grid01RsiTriggerEnabled01.value ? grid01RsiTimeframe01.value : '',
    takeProfitMode: takeProfitModeFinal01,
    takeProfitExecution: grid01NormalizeExecutionMethodValue01(grid01TakeProfitExecution01.value, 'CHASE'),
    takeProfitExecutionText: grid01ResolveExecutionMethodLabel01(grid01TakeProfitExecution01.value),
    takeProfitValue: takeProfitValueFinal01,
    takeProfitSummary: grid01ResolveConditionSummary01(
      takeProfitModeFinal01,
      takeProfitValueFinal01,
      'TP',
    ),
    stopLossMode: stopLossModeFinal01,
    stopLossExecution: grid01NormalizeExecutionMethodValue01(grid01StopLossExecution01.value, 'MARKET'),
    stopLossExecutionText: grid01ResolveExecutionMethodLabel01(grid01StopLossExecution01.value),
    stopLossValue: stopLossValueFinal01,
    stopLossSummary: grid01ResolveConditionSummary01(
      stopLossModeFinal01,
      stopLossValueFinal01,
      'SL',
    ),
    createBehavior: grid01CreateBehaviorModel01.value,
    createBehaviorText: grid01ResolveCreateBehaviorLabel01(grid01CreateBehaviorModel01.value),
    terminateBehavior: grid01TerminateBehavior01.value,
    terminateBehaviorText: grid01ResolveTerminateBehaviorLabel01(grid01TerminateBehavior01.value),
    stepSize: grid01StepSizeValue01.value,
    minNotional: grid01ResolvedMinNotionalValue01.value,
    contractSize: grid01ContractSizeValue01.value,
    perOrderQty: grid01PerOrderQtyValue01.value,
    perOrderQtyText: grid01PerOrderQtyText01.value,
    perGridProfitText: grid01ProfitDisplay01.value,
    profitFloor: grid01ProfitFloor01.value,
    profitCeiling: grid01ProfitCeiling01.value,
    fullOrderRequirement: grid01FullOrderRequirementValue01.value,
    minimumInvestment: grid01MinimumInvestmentCompareValue01.value,
    suggestedInitialMargin: grid01SuggestedMarginValue01.value,
    suggestedInitialMarginText: grid01SummaryRows01.value.suggestedMargin01,
    totalInvestmentText: grid01SummaryRows01.value.totalInvestment01,
    estimatedLiqLongText: longLiqDisplay01.text01,
    estimatedLiqLongPrice: longLiqDisplay01.priceText01,
    estimatedLiqLongInRange: longLiqDisplay01.inRange01,
    estimatedLiqShortText: shortLiqDisplay01.text01,
    estimatedLiqShortPrice: shortLiqDisplay01.priceText01,
    estimatedLiqShortInRange: shortLiqDisplay01.inRange01,
    linePrices: [...grid01LinePrices01.value],
    stepMetaText: grid01StepMetaText01.value,
    minNotionalMetaText: grid01MinNotionalMetaText01.value,
  }
}

const grid01HandleGenerate01 = () => {
  if (!grid01CanGenerate01.value) {
    alertSubmitBlockReason(grid01GenerateButtonTitle01.value)
    return
  }

  emit('execute-plan', {
    type: 'plan_both_grid01',
    params: { ...grid01BuildExecuteParams01(), ...okxMargin.payload() },
    openingSides: [grid01GridType01.value],
    slots: [],
    confirmMessage: grid01BuildConfirmMessage01(),
  })
}

usePageConfigMemory('plan:GRID01', {
  'triggerCondition': grid01TriggerCondition01,
  'grid.triggerPrice': grid01TriggerPrice01,
  'grid.rsiTriggerEnabled': grid01RsiTriggerEnabled01,
  'grid.priceTriggerEnabled': grid01PriceTriggerEnabled01,
  'grid.rsiCondition': grid01RsiCondition01,
  'rsiThreshold': grid01RsiThreshold01,
  'rsiTimeframe': { source: grid01RsiTimeframe01, allowed: grid01RsiTimeframeOptions01.map((option) => option.value) },
  'grid.gridType': { source: grid01GridType01, allowed: grid01GridTypeOptions01.value.map((option) => option.value) },
  'grid.makerFeeRate': grid01MakerFeeRate01,
  'grid.takerFeeRate': grid01TakerFeeRate01,
  'grid.priceLower': grid01PriceLower01,
  'grid.priceUpper': grid01PriceUpper01,
  'grid.takeProfitMode': { source: grid01TakeProfitMode01, allowed: grid01TakeProfitOptions01.map((option) => option.value) },
  'grid.takeProfitExecution': { source: grid01TakeProfitExecution01, allowed: grid01ExecutionMethodOptions01.map((option) => option.value) },
  'grid.takeProfitValue': grid01TakeProfitValue01,
  'grid.gridCount': grid01GridCount01,
  'grid.distribution': { source: grid01Distribution01, allowed: grid01DistributionOptions01.map((option) => option.value) },
  'grid.stopLossMode': { source: grid01StopLossMode01, allowed: grid01StopLossOptions01.map((option) => option.value) },
  'grid.stopLossExecution': { source: grid01StopLossExecution01, allowed: grid01ExecutionMethodOptions01.map((option) => option.value) },
  'grid.stopLossValue': grid01StopLossValue01,
  'grid.createBehavior': { source: grid01CreateBehavior01, allowed: grid01CreateBehaviorOptions01.map((option) => option.value) },
  'grid.terminateBehavior': { source: grid01TerminateBehavior01, allowed: grid01TerminateBehaviorOptions01.map((option) => option.value) },
  'grid.investment': grid01Investment01,
  'grid.leverage': grid01Leverage01,
  ...createTradePairConfigBindings(
    computed({ get: () => props.symbol ?? '', set: (value) => emit('update:symbol', value) }),
    computed({ get: () => props.quoteCurrency ?? '', set: (value) => emit('update:quoteCurrency', value) }),
  ),
}, { enabled: () => !props.copiedPlan })
const okxMargin = provideOkxMarginMode(props)
</script>

<template>
  <div class="plan-grid01-form01">
    <div class="abs-help-container">
      <InfoIcon :title="$t('plan.plan_grid01.tooltip.form_overview_title')" align="right" width="400px">
        <div class="tt-item">
          <b>{{ $t('plan.plan_grid01.tooltip.form_overview_line_1_tag') }}</b
          >{{ $t('plan.plan_grid01.tooltip.form_overview_line_1_desc') }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('plan.plan_grid01.tooltip.form_overview_line_2_tag') }}</b
          >{{ $t('plan.plan_grid01.tooltip.form_overview_line_2_desc') }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('plan.plan_grid01.tooltip.form_overview_line_3_tag') }}</b
          >{{ $t('plan.plan_grid01.tooltip.form_overview_line_3_desc') }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('plan.plan_grid01.tooltip.form_overview_line_4_tag') }}</b
          >{{ $t('plan.plan_grid01.tooltip.form_overview_line_4_desc') }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-note" style="white-space: pre-line;">
          {{ $t('plan.plan_grid01.tooltip.form_overview_note') }}
        </div>
      </InfoIcon>
    </div>

    <div class="strat-form-row relative-row grid01-trigger-row01">
      <div class="col-left">
        <div class="grid01-label-row-check01">
          <div
            class="grid01-custom-check-box01"
            :class="{
              checked: grid01RsiTriggerEnabled01,
              'disabled-mode': grid01IsRsiTriggerCheckboxDisabled01,
            }"
            @click="grid01ToggleRsiTriggerEnabled01"
          ></div>
          <span
            class="grid01-check-label01"
            :class="{ 'disabled-mode': grid01IsRsiTriggerCheckboxDisabled01 }"
            @click="grid01ToggleRsiTriggerEnabled01"
            >{{ $t('plan.plan_grid01.text.rsi_trigger_optional') }}</span
          >
        </div>
        <div class="grid01-rsi-controls-row01">
          <div class="grid01-rsi-group-left01">
            <div class="grid01-rsi-mode-wrap01">
              <button
                class="condition-btn grid01-rsi-btn01"
                :class="{ 'disabled-mode': grid01IsRsiModeDisabled01 }"
                :disabled="grid01IsRsiModeDisabled01"
                @click="grid01ToggleRsiCondition01"
              >
                {{ grid01RsiCondition01 === '>=' ? '≥' : '≤' }}
              </button>
            </div>
            <div
              class="input-wrapper compact-wrapper grid01-rsi-input01"
              :class="{ 'disabled-mode': grid01IsRsiThresholdDisabled01 }"
            >
              <input
                autocomplete="off"
                v-number-input
                type="number"
                min="0"
                max="100"
                step="0.1"
                :value="grid01RsiThreshold01"
                @input="grid01HandleRsiThresholdInput01"
                :placeholder="grid01RsiPlaceholder01"
                class="no-border center-text"
                :disabled="grid01IsRsiThresholdDisabled01"
              />
            </div>
          </div>
          <div class="grid01-rsi-group-right01">
            <CustomSelect
              :class="{ 'disabled-mode': grid01IsRsiTimeframeDisabled01 }"
              v-model="grid01RsiTimeframe01"
              :options="grid01RsiTimeframeOptions01"
              :storageKey="PLAN_GRID01_RSI_TIMEFRAME_STORAGE_KEY01"
              :disabled="grid01IsRsiTimeframeDisabled01"
            />
          </div>
        </div>
      </div>

      <div class="col-right">
        <div class="grid01-label-row-check01">
          <div
            class="grid01-custom-check-box01"
            :class="{
              checked: grid01PriceTriggerEnabled01,
              'disabled-mode': grid01IsPriceTriggerCheckboxDisabled01,
            }"
            @click="grid01TogglePriceTriggerEnabled01"
          ></div>
          <span
            class="grid01-check-label01"
            :class="{ 'disabled-mode': grid01IsPriceTriggerCheckboxDisabled01 }"
            @click="grid01TogglePriceTriggerEnabled01"
            >{{ $t('plan.plan_grid01.text.price_trigger_optional') }}</span
          >
        </div>
        <div class="grid01-trigger-group01">
          <button
            class="condition-btn"
            :class="{ 'disabled-mode': !grid01PriceTriggerEnabled01 }"
            :disabled="!grid01PriceTriggerEnabled01"
            @click="grid01ToggleTriggerCondition01"
          >
            {{ grid01TriggerCondition01 === '>=' ? '≥' : '≤' }}
          </button>
          <div class="input-wrapper" :class="{ 'disabled-mode': !grid01PriceTriggerEnabled01 }">
            <input
              autocomplete="off"
              v-number-input
              type="number"
              min="0"
              step="0.00000001"
              v-model="grid01TriggerPrice01"
              class="no-border"
              :disabled="!grid01PriceTriggerEnabled01"
              :placeholder="grid01PriceTriggerEnabled01 ? $t('plan.plan_grid01.placeholder.required') : ''"
            />
          </div>
        </div>
      </div>
      <div class="dashed-outline"></div>
    </div>

    <div class="strat-form-row">
      <div class="col-left">
        <div class="split-row grid01-row2-left-split01">
          <div class="split-item">
            <div class="label-row">
              <label>{{ $t('plan.plan_grid01.text.trading_pair') }}</label>
              <RefreshBtn
                @click="emit('refreshSymbolData', grid01BuildTradePairControlPayload01(POSITION_SCENE_KEYS.MANUAL_REFRESH))"
                :title="$t('plan.plan_grid01.tooltip.refresh_symbol_market_data')"
              />
            </div>
            <TradePairSymbolInput
              class="grid01-small-smart-input01"
              :symbol="symbol"
              :suggested-symbol="suggestedSymbol"
              :quote-currency="quoteCurrency"
              :show-quote-toggle-suffix="false"
              @update:symbol="emit('update:symbol', $event)"
              @update:quoteCurrency="emit('update:quoteCurrency', $event)"
              @tab-complete="grid01HandleSymbolTabComplete01"
              @enter="grid01HandleSymbolTabComplete01"
              @toggle-quote="emit('toggleQuote')"
            />
          </div>
          <div class="split-item">
            <label>{{ $t('plan.plan_grid01.text.grid_type') }}</label>
            <div class="grid01-grid-type-select01">
              <CustomSelect
                v-model="grid01GridType01"
                :options="grid01GridTypeOptions01"
                :storageKey="PLAN_GRID01_GRID_TYPE_STORAGE_KEY01"
              />
            </div>
          </div>
        </div>
      </div>

      <div class="col-right">
        <div class="split-row grid01-row2-right-split01">
          <div class="split-item">
            <label>{{ $t('plan.plan_grid01.text.maker_fee_rate') }}</label>
            <div class="input-wrapper grid01-suffix-input01 grid01-suffix-input-compact01">
              <input
                autocomplete="off"
                v-number-input
                type="number"
                min="0"
                step="0.0001"
                :value="grid01MakerFeeRate01"
                @input="grid01HandleMakerFeeRateInput01"
                @blur="grid01FinalizeMakerFeeRateInput01"
                :placeholder="$t('plan.plan_grid01.placeholder.maker_fee_rate')"
                class="no-border"
              />
              <span class="suffix grid01-suffix-compact01">%</span>
            </div>
          </div>
          <div class="split-item">
            <label>{{ $t('plan.plan_grid01.text.taker_fee_rate') }}</label>
            <div class="input-wrapper grid01-suffix-input01 grid01-suffix-input-compact01">
              <input
                autocomplete="off"
                v-number-input
                type="number"
                min="0"
                step="0.0001"
                :value="grid01TakerFeeRate01"
                @input="grid01HandleTakerFeeRateInput01"
                @blur="grid01FinalizeTakerFeeRateInput01"
                :placeholder="$t('plan.plan_grid01.placeholder.taker_fee_rate')"
                class="no-border"
              />
              <span class="suffix grid01-suffix-compact01">%</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="grid01-row34-wrap01">
      <div class="strat-form-row">
        <div class="col-left">
          <label>{{ $t('plan.plan_grid01.text.price_range') }}</label>
          <div class="grid01-range-group-wrap01">
            <div class="range-group">
              <div class="input-wrapper range-input" :class="{ 'input-error': grid01HasRangeError01 }">
                <input
                  autocomplete="off"
                  v-number-input
                  type="number"
                  :min="PLAN_GRID01_POSITIVE_DECIMAL_MIN_ATTR01"
                  :max="grid01LowerPriceMaxAttr01"
                  :step="PLAN_GRID01_POSITIVE_DECIMAL_STEP_ATTR01"
                  :value="grid01PriceLower01"
                  @input="grid01HandlePriceLowerInput01"
                  :placeholder="$t('plan.plan_grid01.placeholder.lower_price')"
                  class="no-border"
                />
              </div>
              <span class="range-separator">~</span>
              <div class="input-wrapper range-input" :class="{ 'input-error': grid01HasRangeError01 }">
                <input
                  autocomplete="off"
                  v-number-input
                  type="number"
                  :min="grid01UpperPriceMinAttr01"
                  :step="PLAN_GRID01_POSITIVE_DECIMAL_STEP_ATTR01"
                  :value="grid01PriceUpper01"
                  @input="grid01HandlePriceUpperInput01"
                  :placeholder="$t('plan.plan_grid01.placeholder.upper_price')"
                  class="no-border"
                />
              </div>
            </div>
            <div v-if="grid01HasRangeError01" class="error-bubble grid01-range-error-bubble01">
              {{ $t('plan.plan_grid01.text.lowest_price_highest_price') }}
            </div>
          </div>
        </div>

        <div class="col-right">
          <div class="split-row grid01-row34-right-split01">
            <div class="split-item">
              <label>{{ $t('plan.plan_grid01.text.take_profit_condition') }}</label>
              <CustomSelect
                v-model="grid01TakeProfitMode01"
                :options="grid01TakeProfitOptions01"
                :storageKey="PLAN_GRID01_TAKE_PROFIT_MODE_STORAGE_KEY01"
                class="grid01-condition-select01"
              />
            </div>
          <div class="split-item">
            <div class="grid01-label-spacer01" aria-hidden="true"></div>
            <CustomSelect
              :class="{ 'disabled-mode': grid01IsTakeProfitExtrasDisabled01 }"
              v-model="grid01TakeProfitExecution01"
              :options="grid01ExecutionMethodOptions01"
              :storageKey="PLAN_GRID01_TAKE_PROFIT_EXECUTION_STORAGE_KEY01"
              :disabled="grid01IsTakeProfitExtrasDisabled01"
              class="grid01-execution-select01"
            />
          </div>
          <div class="split-item grid01-value-input-item01">
            <div
              :class="[
                'input-wrapper grid01-affix-wrapper01',
                grid01TakeProfitAffixWrapperClass01,
                { 'disabled-mode': grid01IsTakeProfitExtrasDisabled01 },
              ]"
              @click="!grid01IsTakeProfitExtrasDisabled01 && grid01FocusAndSelectInput01($event)"
            >
                <span
                  v-if="grid01TakeProfitMeta01.prefix01"
                  :class="[
                    'grid01-affix01',
                    grid01TakeProfitMeta01.prefixType01 === 'sign' ? 'grid01-affix-sign01' : 'grid01-affix-compare01',
                  ]"
                >
                  {{ grid01TakeProfitMeta01.prefix01 }}
                </span>
                <input
                  autocomplete="off"
                  v-number-input
                  type="number"
                min="0"
                step="0.00000001"
                v-model="grid01TakeProfitValue01"
                class="no-border grid01-value-input01"
                :disabled="grid01IsTakeProfitExtrasDisabled01"
              />
                <span
                  v-if="grid01TakeProfitMeta01.suffix01"
                  class="grid01-affix01 grid01-affix-suffix01"
                  data-order-entry-unit
                >
                  {{ grid01TakeProfitMeta01.suffix01 }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="strat-form-row">
        <div class="col-left">
          <div class="split-row grid01-row4-left-split01">
            <div class="split-item">
              <label>{{ $t('plan.plan_grid01.text.grid_count') }}</label>
              <div class="input-wrapper">
                <input
                  autocomplete="off"
                  v-number-input
                  type="number"
                  min="1"
                  step="1"
                  :value="grid01GridCount01"
                  @input="grid01HandleGridCountInput01"
                  :placeholder="$t('plan.plan_grid01.placeholder.grid_count')"
                  class="no-border"
                />
              </div>
            </div>
            <div class="split-item">
              <label>{{ $t('plan.plan_grid01.text.grid_distribution') }}</label>
              <CustomSelect
                v-model="grid01Distribution01"
                :options="grid01DistributionOptions01"
                :storageKey="PLAN_GRID01_DISTRIBUTION_STORAGE_KEY01"
              />
            </div>
          </div>
        </div>

        <div class="col-right">
          <div class="split-row grid01-row34-right-split01">
            <div class="split-item">
              <label>{{ $t('plan.plan_grid01.text.stop_loss_condition') }}</label>
              <CustomSelect
                v-model="grid01StopLossMode01"
                :options="grid01StopLossOptions01"
                :storageKey="PLAN_GRID01_STOP_LOSS_MODE_STORAGE_KEY01"
                class="grid01-condition-select01"
              />
            </div>
          <div class="split-item">
            <div class="grid01-label-spacer01" aria-hidden="true"></div>
            <CustomSelect
              :class="{ 'disabled-mode': grid01IsStopLossExtrasDisabled01 }"
              v-model="grid01StopLossExecution01"
              :options="grid01ExecutionMethodOptions01"
              :storageKey="PLAN_GRID01_STOP_LOSS_EXECUTION_STORAGE_KEY01"
              :disabled="grid01IsStopLossExtrasDisabled01"
              class="grid01-execution-select01"
            />
          </div>
          <div class="split-item grid01-value-input-item01">
            <div
              :class="[
                'input-wrapper grid01-affix-wrapper01',
                grid01StopLossAffixWrapperClass01,
                { 'disabled-mode': grid01IsStopLossExtrasDisabled01 },
              ]"
              @click="!grid01IsStopLossExtrasDisabled01 && grid01FocusAndSelectInput01($event)"
            >
                <span
                  v-if="grid01StopLossMeta01.prefix01"
                  :class="[
                    'grid01-affix01',
                    grid01StopLossMeta01.prefixType01 === 'sign' ? 'grid01-affix-sign01' : 'grid01-affix-compare01',
                  ]"
                >
                  {{ grid01StopLossMeta01.prefix01 }}
                </span>
                <input
                  autocomplete="off"
                  v-number-input
                  type="number"
                min="0"
                step="0.00000001"
                v-model="grid01StopLossValue01"
                class="no-border grid01-value-input01"
                :disabled="grid01IsStopLossExtrasDisabled01"
              />
                <span
                  v-if="grid01StopLossMeta01.suffix01"
                  class="grid01-affix01 grid01-affix-suffix01"
                  data-order-entry-unit
                >
                  {{ grid01StopLossMeta01.suffix01 }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="dashed-outline grid01-row34-right-outline01"></div>
    </div>

    <div class="strat-form-row grid01-summary-row01" style="margin-bottom: 0">
      <div class="col-left">
        <div class="trail-desc-container grid01-summary-box01">
          <div class="grid01-summary-list01">
            <div class="grid01-summary-item01">
              <span class="grid01-summary-label01">
                {{ $t('plan.plan_grid01.text.total_investment') }}
              </span>
              <span class="grid01-summary-value01">{{ grid01SummaryRows01.totalInvestment01 }}</span>
            </div>

            <div class="grid01-summary-item01">
              <span class="grid01-summary-label01">
                {{ $t('plan.plan_grid01.text.grid_spacing') }}
              </span>
              <span class="grid01-summary-value01">{{ grid01SummaryRows01.gridSpacing01 }}</span>
            </div>

            <div class="grid01-summary-item01">
              <span class="grid01-summary-label01">
                {{ $t('plan.plan_grid01.text.per_order_quantity') }}
              </span>
              <span class="grid01-summary-value01">
                <span
                  v-if="grid01SummaryRows01.perOrderQtyApprox01"
                  class="grid01-summary-approx01"
                >
                  {{ grid01SummaryRows01.perOrderQtyApprox01 }}
                </span>
                <span>{{ grid01SummaryRows01.perOrderQty01 }}</span>
              </span>
            </div>

            <div class="grid01-summary-item01">
              <span class="grid01-summary-label01 grid01-summary-label-with-icon01">
                <span>{{ $t('plan.plan_grid01.text.per_grid_profit_after_fee') }}</span>
                <FloatingTooltip
                  trigger-tag="span"
                  trigger-class="grid01-inline-info01"
                  placement="top"
                  align="end"
                  tooltip-class="grid01-form-floating-tooltip"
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
                    class="grid01-inline-info-icon01"
                    :class="{
                      'grid01-inline-info-icon-danger01': grid01ProfitDisplayShouldWarn01,
                    }"
                  >
                    <circle cx="12" cy="12" r="10"></circle>
                    <line x1="12" y1="16" x2="12" y2="12"></line>
                    <line x1="12" y1="8" x2="12.01" y2="8"></line>
                  </svg>
                  <template #content>
                    <div class="tt-desc">
                      {{ $t('plan.plan_grid01.tooltip.per_grid_profit_after_fee') }}
                    </div>
                  </template>
                </FloatingTooltip>
              </span>
              <span
                class="grid01-summary-value01"
                :class="{
                  'grid01-summary-value-danger01': grid01ProfitDisplayShouldWarn01,
                }"
              >
                <span
                  v-if="grid01SummaryRows01.perGridProfitApprox01"
                  class="grid01-summary-approx01"
                >
                  {{ grid01SummaryRows01.perGridProfitApprox01 }}
                </span>
                <span>{{ grid01SummaryRows01.perGridProfit01 }}</span>
              </span>
            </div>

            <div class="grid01-summary-item01">
              <span class="grid01-summary-label01">
                {{ $t('plan.plan_grid01.text.estimated_liq_long') }}
              </span>
              <span class="grid01-summary-value01 grid01-summary-composite-value01">
                <template v-if="grid01EstimatedLiqLongDisplay01.operator01">
                  <span>{{ grid01EstimatedLiqLongDisplay01.operator01 }}</span>
                  <span
                    :class="{
                      'grid01-summary-value-danger01': grid01EstimatedLiqLongDisplay01.inRange01,
                    }"
                  >
                    {{ grid01EstimatedLiqLongDisplay01.priceText01 }}
                  </span>
                </template>
                <template v-else>
                  {{ grid01EstimatedLiqLongDisplay01.text01 }}
                </template>
              </span>
            </div>

            <div class="grid01-summary-item01">
              <span class="grid01-summary-label01">
                {{ $t('plan.plan_grid01.text.estimated_liq_short') }}
              </span>
              <span class="grid01-summary-value01 grid01-summary-composite-value01">
                <template v-if="grid01EstimatedLiqShortDisplay01.operator01">
                  <span>{{ grid01EstimatedLiqShortDisplay01.operator01 }}</span>
                  <span
                    :class="{
                      'grid01-summary-value-danger01': grid01EstimatedLiqShortDisplay01.inRange01,
                    }"
                  >
                    {{ grid01EstimatedLiqShortDisplay01.priceText01 }}
                  </span>
                </template>
                <template v-else>
                  {{ grid01EstimatedLiqShortDisplay01.text01 }}
                </template>
              </span>
            </div>

            <div class="grid01-summary-item01">
              <span class="grid01-summary-label01 grid01-summary-label-with-icon01">
                <span>{{ $t('plan.plan_grid01.text.suggested_initial_margin') }}</span>
                <FloatingTooltip
                  trigger-tag="span"
                  trigger-class="grid01-inline-info01"
                  placement="top"
                  align="end"
                  tooltip-class="grid01-form-floating-tooltip"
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
                    class="grid01-inline-info-icon01"
                  >
                    <circle cx="12" cy="12" r="10"></circle>
                    <line x1="12" y1="16" x2="12" y2="12"></line>
                    <line x1="12" y1="8" x2="12.01" y2="8"></line>
                  </svg>
                  <template #content>
                    <div class="tt-title">
                      {{ $t('plan.plan_grid01.text.suggested_initial_margin') }}
                    </div>
                    <div class="tt-desc grid01-tooltip-preline01">
                      {{ $t('plan.plan_grid01.tooltip.suggested_initial_margin') }}
                    </div>
                    <div class="tt-note grid01-tooltip-preline01">
                      {{ $t('plan.plan_grid01.tooltip.suggested_initial_margin_note') }}
                    </div>
                  </template>
                </FloatingTooltip>
              </span>
              <span class="grid01-summary-value01 grid01-summary-composite-value01">
                <template v-if="grid01SuggestedMarginDisplay01.hasValue01">
                  <span>{{ grid01SuggestedMarginDisplay01.prefix01 }}</span>
                  <span class="grid01-summary-value-accent01">
                    {{ grid01SuggestedMarginDisplay01.amount01 }}
                  </span>
                  <span>{{ grid01SuggestedMarginDisplay01.suffix01 }}</span>
                </template>
                <template v-else>
                  {{ grid01SuggestedMarginDisplay01.amount01 }}
                </template>
              </span>
            </div>

            <div class="grid01-summary-meta01">
              <span>{{ $t('plan.plan_grid01.text.step_size_label') }}: {{ grid01StepMetaText01 }}</span>
              <span>{{ $t('plan.plan_grid01.text.min_notional_label') }}: {{ grid01MinNotionalMetaText01 }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="col-right grid01-action-col01">
        <div class="split-row">
          <div class="split-item">
            <div class="grid01-field-label-row01">
              <label>{{ $t('plan.plan_grid01.text.create_behavior') }}</label>
              <FloatingTooltip
                trigger-tag="span"
                trigger-class="grid01-inline-info01"
                placement="top"
                align="end"
                tooltip-class="grid01-form-floating-tooltip"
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
                  class="grid01-inline-info-icon01"
                >
                  <circle cx="12" cy="12" r="10"></circle>
                  <line x1="12" y1="16" x2="12" y2="12"></line>
                  <line x1="12" y1="8" x2="12.01" y2="8"></line>
                </svg>
                <template #content>
                  <div class="tt-title">
                    {{ $t('plan.plan_grid01.tooltip.create_behavior_qty_logic_title') }}
                  </div>
                  <div v-if="grid01CreateBehaviorLogicText01" class="tt-desc">
                    {{ grid01CreateBehaviorLogicText01 }}
                  </div>
                  <div v-if="grid01CreateBehaviorExampleText01" class="tt-desc">
                    {{ grid01CreateBehaviorExampleText01 }}
                  </div>
                </template>
              </FloatingTooltip>
            </div>
            <CustomSelect
              v-model="grid01CreateBehaviorModel01"
              :options="grid01CreateBehaviorOptions01"
              :storageKey="PLAN_GRID01_CREATE_BEHAVIOR_STORAGE_KEY01"
              :disabled="grid01IsCreateBehaviorLocked01"
            />
          </div>
          <div class="split-item">
            <div class="grid01-field-label-row01">
              <label>{{ $t('plan.plan_grid01.text.terminate_behavior') }}</label>
              <FloatingTooltip
                trigger-tag="span"
                trigger-class="grid01-inline-info01"
                placement="top"
                align="end"
                tooltip-class="grid01-form-floating-tooltip"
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
                  class="grid01-inline-info-icon01"
                >
                  <circle cx="12" cy="12" r="10"></circle>
                  <line x1="12" y1="16" x2="12" y2="12"></line>
                  <line x1="12" y1="8" x2="12.01" y2="8"></line>
                </svg>
                <template #content>
                  <div class="tt-desc">
                    {{ $t('plan.plan_grid01.tooltip.terminate_behavior_forced_close_all') }}
                  </div>
                </template>
              </FloatingTooltip>
            </div>
            <CustomSelect
              v-model="grid01TerminateBehavior01"
              :options="grid01TerminateBehaviorOptions01"
              :storageKey="PLAN_GRID01_TERMINATE_BEHAVIOR_STORAGE_KEY01"
            />
          </div>
        </div>

        <div class="grid01-bottom-actions01">
          <div class="grid01-investment-row01">
            <div class="grid01-investment-cell01 grid01-investment-main01">
              <label>{{ $t('plan.plan_grid01.text.investment_amount') }}</label>
              <div class="input-wrapper grid01-investment-input-wrap01" @click="grid01FocusAndSelectInput01">
                <OkxMarginModeButton />
                <input
                  autocomplete="off"
                  v-number-input
                  type="number"
                  :min="PLAN_GRID01_POSITIVE_DECIMAL_MIN_ATTR01"
                  :step="PLAN_GRID01_POSITIVE_DECIMAL_STEP_ATTR01"
                  :value="grid01Investment01"
                  @input="grid01HandleInvestmentInput01"
                  @keydown.tab.prevent="grid01HandleInvestmentTabFill01"
                  :placeholder="grid01InvestmentPlaceholder01"
                  class="no-border"
                />
                <span class="suffix grid01-investment-quote-suffix01">{{ grid01QuoteCurrency01 }}</span>
                <div
                  v-if="grid01HasInvestmentError01"
                  class="error-bubble error-bubble-under-input grid01-investment-error-bubble01"
                >
                  {{ grid01MinimumInvestmentText01 }}
                </div>
              </div>
            </div>

            <div class="grid01-investment-cell01 grid01-leverage-cell01">
              <label>{{ $t('plan.plan_grid01.text.leverage') }}</label>
              <div class="input-wrapper grid01-suffix-input01" @click="grid01FocusAndSelectInput01">
                <input
                  autocomplete="off"
                  v-number-input
                  type="number"
                  :min="PLAN_GRID01_POSITIVE_DECIMAL_MIN_ATTR01"
                  step="0.1"
                  :value="grid01Leverage01"
                  @input="grid01HandleLeverageInput01"
                  :placeholder="$t('plan.plan_grid01.placeholder.leverage')"
                  class="no-border grid01-right-input01"
                />
                <span class="suffix grid01-leverage-suffix01">×</span>
              </div>
            </div>
          </div>

          <GuardedActionButton
            :button-class="[
              'action-btn',
              'execute-btn-strip',
              'grid01-generate-btn01',
              grid01GenerateButtonClass01,
            ]"
            :disabled="!grid01CanGenerate01"
            :disabled-reason="grid01GenerateButtonTitle01"
            :title="grid01GenerateButtonTitle01"
            @click="grid01HandleGenerate01"
          >
            {{ grid01GenerateButtonText01 }}
          </GuardedActionButton>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/plan.css"></style>
<style scoped>
:global(body .floating-tooltip.grid01-form-floating-tooltip) {
  padding: 12px;
  overflow-wrap: anywhere;
  word-break: break-word;
}


.plan-grid01-form01 {
  width: 100%;
  position: relative;
  display: flex;
  flex-direction: column;
}

.grid01-trigger-row01 {
  --grid01-trigger-row-padding: 6px;
  --grid01-trigger-row-margin-left: -6px;
  --grid01-trigger-row-width: calc(100% + 12px);
  --grid01-trigger-dashed-top: -2px;
  --grid01-trigger-dashed-right: -2px;
  --grid01-trigger-dashed-bottom: -2px;
  --grid01-trigger-dashed-left: -2px;

  padding: var(--grid01-trigger-row-padding);
  margin-left: var(--grid01-trigger-row-margin-left);
  width: var(--grid01-trigger-row-width);
  z-index: 1;
}

.grid01-trigger-row01 .dashed-outline {
  top: var(--grid01-trigger-dashed-top);
  right: var(--grid01-trigger-dashed-right);
  bottom: var(--grid01-trigger-dashed-bottom);
  left: var(--grid01-trigger-dashed-left);
  z-index: 0;
}

.grid01-trigger-group01 {
  display: flex;
  gap: 8px;
  width: 100%;
}

.grid01-rsi-controls-row01 {
  display: flex;
  gap: 8px;
  width: 100%;
  align-items: center;
}

.grid01-rsi-group-left01 {
  flex: 1;
  display: flex;
  min-width: 0;
  gap: 5px;
}

.grid01-rsi-mode-wrap01 {
  position: relative;
  width: 40px;
  min-width: 40px;
  flex-shrink: 0;
}

.grid01-rsi-btn01 {
  width: 100%;
  height: 40px;
  font-size: 18px;
  font-family: sans-serif;
  padding-bottom: 4px;
}

.grid01-rsi-input01 {
  flex: 1;
  width: 100%;
  border-radius: 4px;
}

.grid01-rsi-group-right01 {
  flex: 1;
  min-width: 0;
}

.grid01-rsi-group-right01 :deep(.custom-select-trigger) {
  height: 40px;
}

.grid01-row34-wrap01 {
  margin-bottom: 20px;
  --grid01-row-gap01: 20px;
  --grid01-row34-outline-top: -8px;
  --grid01-row34-outline-right: -8px;
  --grid01-row34-outline-bottom: -8px;
  --grid01-row34-outline-left: calc(50% + (var(--grid01-row-gap01) / 2) - 8px);
  position: relative;
  z-index: auto;
  width: 100%;
}

.grid01-row34-wrap01 .strat-form-row {
  position: relative;
  margin-bottom: 20px;
}

.grid01-row34-wrap01 .strat-form-row + .strat-form-row {
  margin-bottom: 0;
}

.grid01-row34-right-outline01 {
  top: var(--grid01-row34-outline-top);
  right: var(--grid01-row34-outline-right);
  bottom: var(--grid01-row34-outline-bottom);
  left: var(--grid01-row34-outline-left);
  z-index: 0;
}

.grid01-small-smart-input01 {
  padding-right: 8px;
}

.grid01-small-smart-input01 .ghost-input {
  width: calc(100% - 60px);
}

.grid01-small-smart-input01 .quote-toggle {
  padding-left: 4px;
  font-size: 12px;
}

.grid01-small-smart-input01 .grid01-symbol-separator01 {
  margin: 0 -20px;
}

.grid01-row2-right-split01 .split-item {
  flex: 1;
}

.grid01-row2-left-split01 .split-item:first-child {
  flex: 3;
}

.grid01-row2-left-split01 .split-item:last-child {
  flex: 2;
}

.grid01-row4-left-split01 .split-item:first-child {
  flex: 3;
}

.grid01-row4-left-split01 .split-item:last-child {
  flex: 2;
  position: relative;
}

.grid01-row4-left-split01 .split-item:last-child :deep(.custom-dropdown-container.is-open) {
  z-index: 40;
}

.grid01-row34-right-split01 .split-item:nth-child(1) {
  flex: 11;
}

.grid01-row34-right-split01 .split-item:nth-child(2),
.grid01-row34-right-split01 .split-item:nth-child(3) {
  flex: 10;
}

.grid01-condition-select01 :deep(.custom-select-trigger) {
  padding-left: 6px;
  padding-right: 3px;
}

.grid01-condition-select01 :deep(.custom-select-trigger .arrow) {
  margin-right: 0;
}

.grid01-execution-select01 :deep(.custom-select-trigger) {
  padding-left: 6px;
  padding-right: 3px;
}

.grid01-execution-select01 :deep(.custom-select-trigger .arrow) {
  margin-right: 0;
}

.grid01-label-spacer01 {
  height: 22px;
}

.grid01-range-group-wrap01 {
  position: relative;
}

.grid01-range-error-bubble01 {
  position: absolute;
  right: 2px;
  bottom: calc(100% + 6px);
  z-index: 60;
}

.grid01-label-row-check01 {
  display: flex;
  align-items: center;
  margin-bottom: 4px;
  height: 18px;
}

.grid01-custom-check-box01 {
  width: 14px;
  height: 14px;
  border: 1px solid var(--text-tertiary);
  border-radius: 2px;
  margin-left: 1px;
  margin-right: 5px;
  margin-bottom: -2px;
  background-color: transparent;
  position: relative;
  cursor: pointer;
  transition: all 0.2s;
  flex-shrink: 0;
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.1),
    0 0 6px 1px rgba(255, 255, 255, 0.15);
}

.grid01-custom-check-box01:hover {
  border-color: var(--text-primary);
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.2),
    0 0 8px 2px rgba(255, 255, 255, 0.25);
}

.grid01-custom-check-box01.checked {
  background-color: var(--accent-gold);
  border-color: var(--accent-gold);
  box-shadow: none;
}

.grid01-custom-check-box01.checked::after {
  content: '';
  position: absolute;
  left: 4px;
  top: 1px;
  width: 4px;
  height: 8px;
  border: solid #1e2329;
  border-width: 0 2px 2px 0;
  transform: rotate(45deg);
}

.grid01-custom-check-box01.disabled-mode {
  opacity: 0.4;
  cursor: not-allowed;
  box-shadow: none !important;
  border-color: var(--border-color);
}

.grid01-custom-check-box01.disabled-mode:hover {
  border-color: var(--border-color);
}

.grid01-check-label01 {
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 0 !important;
  cursor: pointer;
  user-select: none;
  transition: color 0.2s;
}

.grid01-check-label01:hover {
  color: var(--text-primary);
}

.grid01-check-label01.disabled-mode {
  opacity: 0.5;
  cursor: not-allowed;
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

.grid01-suffix-input01 {
  padding-right: 10px;
}

.grid01-suffix-input-compact01 {
  padding-right: 6px;
}

.grid01-suffix-compact01 {
  margin-left: 2px;
}

.grid01-leverage-suffix01 {
  margin-left: 2px;
}

.grid01-affix-wrapper01 {
  gap: 4px;
}

.grid01-affix-prefix-compact01 {
  padding-left: 6px;
}

.grid01-affix-suffix-compact01 {
  padding-right: 6px;
}

.grid01-affix-prefix-compact01.grid01-affix-suffix-compact01 {
  gap: 2px;
}

.grid01-value-input-item01 {
  padding-top: 22px;
}

.grid01-affix01 {
  color: var(--text-secondary);
  font-size: 12px;
  flex-shrink: 0;
}

.grid01-affix-sign01 {
  font-size: 18px;
  transform: translateY(-2px);
  margin-right: 1px;
}

.grid01-affix-compare01 {
  font-size: 12px;
  color: var(--text-tertiary);
  margin-right: 2px;
}

.grid01-affix-suffix01 {
  margin-left: 2px;
}

.grid01-affix-suffix-compact01 .grid01-affix-suffix01 {
  margin-left: 1px;
}

.grid01-summary-row01 {
  align-items: stretch;
  overflow: visible;
}

.grid01-summary-box01 {
  min-height: 168px;
  padding: 8px 12px 7px;
  position: relative;
  overflow: visible;
  z-index: 16;
}

.grid01-summary-list01 {
  display: flex;
  flex-direction: column;
  gap: 6px;
  height: 100%;
  overflow: visible;
}

.grid01-summary-item01 {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  font-size: 11px;
  overflow: visible;
}

.grid01-summary-label01 {
  color: var(--text-secondary);
  white-space: nowrap;
}

.grid01-summary-value01 {
  color: var(--text-primary);
  text-align: right;
  margin-left: auto;
}

.grid01-summary-approx01 {
  color: var(--text-tertiary);
  margin-right: 4px;
}

.grid01-summary-value-accent01 {
  color: var(--accent-gold);
}

.grid01-summary-composite-value01 {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 4px;
}

.grid01-summary-value-danger01 {
  color: var(--accent-red);
}

.grid01-field-label-row01 {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  height: 18px;
  line-height: 18px;
  margin-bottom: 4px;
}

.grid01-field-label-row01 label {
  margin-bottom: 0;
}
.grid01-investment-cell01 > label {
  height: 18px;
  line-height: 18px;
  margin-bottom: 4px;
}

.grid01-summary-label-with-icon01 {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  overflow: visible;
  position: relative;
  z-index: 20;
}

.grid01-inline-info01 {
  position: relative;
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  cursor: help;
  overflow: visible;
}

.grid01-inline-info-icon01 {
  width: 14px;
  height: 14px;
  color: var(--text-tertiary);
  transition: color 0.2s;
}

.grid01-inline-info01:hover .grid01-inline-info-icon01 {
  color: var(--accent-gold);
}

.grid01-inline-info-icon01.grid01-inline-info-icon-danger01,
.grid01-inline-info01:hover .grid01-inline-info-icon01.grid01-inline-info-icon-danger01 {
  color: var(--accent-red);
}

.grid01-tooltip-preline01 {
  white-space: pre-line;
}

.grid01-summary-meta01 {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: auto;
  padding-top: 4px;
  color: var(--text-tertiary);
  font-size: 11px;
}

.grid01-action-col01 {
  gap: 20px;
}

.grid01-bottom-actions01 {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.grid01-investment-row01 {
  display: flex;
  gap: 8px;
  width: 100%;
}

.grid01-investment-cell01 {
  min-width: 0;
}

.grid01-investment-main01 {
  flex: 3;
}

.grid01-investment-input-wrap01 {
  position: relative;
}

.grid01-investment-quote-suffix01 {
  margin-left: 4px;
}

.grid01-investment-error-bubble01 {
  max-width: 240px;
  text-align: left;
}

.grid01-leverage-cell01 {
  flex: 1;
}

.grid01-generate-btn01 {
  height: 40px !important;
}

.grid01-right-input01 {
  text-align: right;
  position: relative;
  top: -1px;
}

.grid01-value-input01 {
  position: relative;
  top: -1px;
}

.grid01-grid-type-select01 :deep(.grid01-long-text01) {
  color: var(--accent-green);
  font-weight: 600;
}

.grid01-grid-type-select01 :deep(.grid01-short-text01) {
  color: var(--accent-red);
  font-weight: 600;
}
</style>
