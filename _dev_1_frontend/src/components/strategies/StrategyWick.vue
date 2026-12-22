<!-- src/components/strategies/StrategyWick.vue -->
<script setup>
import { useMobileLayout } from '@/composables/app/useMobileLayout'
import { readCustomSelectDefault } from '@/utils/customSelectDefault'
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { useHyperliquidTradePairSubmitBlocked } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { useToast } from '@/composables/shared/useToast'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import {
  applyPmIdentifierPreset,
  buildPmIdentifierSubmitFields,
  convertPmCentsTextToPrice,
  formatPmOptionalPriceText,
  getPmActivationPriceTypeLabel,
  getPmCentSymbol,
  isPredictionMarketMarketType,
  normalizePmActivationPriceType,
  normalizePmCentsBlurText,
  normalizePmCentsInputText,
  resolvePmProviderAccountMismatchReason,
  usePredictionMarketIdentifierState,
  usePredictionMarketPositionShares,
} from '@/components/strategies/predictionMarket/pmShared'
import {
  flushAllDeferredStorageWrites,
  scheduleDeferredStorageWrite,
} from '@/utils/deferredStorage'
import { alertSubmitBlockReason } from '@/utils/submitValidation'

const props = defineProps({
  marketType: String,
  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  exchangeId: { type: String, default: '' },
  selectedAccount: { type: String, default: '' },

  // 核心参数
  triggerPrice: [Number, String],
  triggerCondition: String,
  pmTriggerPriceType: { type: String, default: 'LAST' },
  orderMode: String,

  // 状态
  isSubmitting: Boolean,
  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  lockedFields: { type: Array, default: () => [] },
  forcedConfig: { type: Object, default: null }, //
  submitBlockedReason: { type: String, default: '' },
})

const emit = defineEmits([
  'update:marketType',
  'update:symbol',
  'update:quoteCurrency',
  'handleTabComplete',
  'toggleQuote',
  'update:triggerPrice',
  'update:pmTriggerPriceType',
  'toggleTriggerCondition',
  'update:orderMode',
  'submitTask',
  'startPricePoll',
])

const update = (key, val) => emit(`update:${key}`, val)
const { isLocked, lockClass } = useLockControl(props)
const hyperliquidSubmitBlocked = useHyperliquidTradePairSubmitBlocked()
const { addToast } = useToast()
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const normalizedMarketType = computed(() =>
  String(props.marketType || 'FUTURES')
    .trim()
    .toUpperCase(),
)
const isPredictionMarket = computed(() => isPredictionMarketMarketType(props.marketType))
const effectiveHyperliquidSubmitBlocked = computed(
  () => !isPredictionMarket.value && hyperliquidSubmitBlocked.value,
)
const wickNormalizedPmTriggerPriceType = computed(() =>
  normalizePmActivationPriceType(props.pmTriggerPriceType),
)
const wickPmTriggerPriceTypeLabel = computed(() =>
  getPmActivationPriceTypeLabel(wickNormalizedPmTriggerPriceType.value),
)
const wickTogglePmTriggerPriceType = () => {
  if (!isPredictionMarket.value || isLocked('pmTriggerPriceType')) return
  update('pmTriggerPriceType', wickNormalizedPmTriggerPriceType.value === 'MID' ? 'LAST' : 'MID')
}
const isSpotOrPredictionMarket = computed(
  () => normalizedMarketType.value === 'SPOT' || isPredictionMarket.value,
)
const pmForm = ref({
  eventIdentifier: '',
  identifierMode: 'URL',
  outcomeSide: '',
})
const {
  parsedTitle: pmParsedTitle,
  selectedOption: pmSelectedOption,
  pickerResetKey: pmIdentifierPickerResetKey,
  executionTokenId: pmExecutionTokenId,
  outcomeLabels: pmOutcomeLabels,
  handleIdentifierParsed: handlePmIdentifierParsed,
  handleIdentifierSelected: handlePmIdentifierSelected,
  handleIdentifierCleared: handlePmIdentifierCleared,
} = usePredictionMarketIdentifierState()
const pmIdentifierHeadingText = computed(
  () => pmParsedTitle.value || tGlobal('ui.app.text.prediction_markets_identifier_label'),
)
const pmIdentifierPlaceholder = computed(() =>
  tGlobal('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id'),
)
const {
  positionLoading: pmPositionLoading,
  loadPositionShares: loadPmPositionShares,
  resetPositionShares: resetPmPositionShares,
} = usePredictionMarketPositionShares({
  selectedAccountRef: computed(() => props.selectedAccount),
  tokenIdRef: pmExecutionTokenId,
  enabledRef: isPredictionMarket,
  debugLabel: 'PM-WICK',
})
const wickPmProviderAccountMismatchReason = computed(() =>
  isPredictionMarket.value
    ? resolvePmProviderAccountMismatchReason({
        form: pmForm.value,
        selectedOption: pmSelectedOption.value,
        selectedAccount: props.selectedAccount,
      })
    : '',
)
const wickRefreshPmPositionShares = () => {
  void loadPmPositionShares({
    refresh: true,
    scene: POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH,
  })
}

// === 本地状态 ===
const scenario = ref('DIP')
const offsetMode = ref('PCT')
const offsetPct = ref('1.0')
const offsetDistance = ref('100')
const frequency = ref('1.0')
const priceReqBasis = ref('ORDER_PRICE')
const priceReqCondition = ref('>=')
const priceReqValue = ref('')

const wickNormalizePriceReqCondition = (value) => (value === '<=' ? '<=' : '>=')
const wickNormalizePriceReqBasis = (value) =>
  String(value || '').trim().toUpperCase() === 'CHECK_PRICE' ? 'CHECK_PRICE' : 'ORDER_PRICE'
const wickNormalizeOrderMode = (value) => (value === 'BY_BASE' ? 'BY_BASE' : 'BY_QUOTE')
const wickNormalizeOffsetMode = (value) =>
  String(value || '').toUpperCase() === 'DIST' ? 'DIST' : 'PCT'
const wickNormalizePriceReqPresetValue = (value) =>
  isPredictionMarket.value ? formatPmOptionalPriceText(value) : value
const wickPriceReqSubmitValue = computed(() => {
  if (!isPredictionMarket.value) return priceReqValue.value
  const text = String(priceReqValue.value ?? '').trim()
  return text ? convertPmCentsTextToPrice(text) : ''
})
const wickHandlePriceReqValueInput = (event) => {
  if (!isPredictionMarket.value) return
  const nextValue = normalizePmCentsInputText(event?.target?.value)
  priceReqValue.value = nextValue
  if (event?.target) event.target.value = nextValue
}
const wickNormalizePriceReqValueBlur = (event) => {
  if (!isPredictionMarket.value) return
  const nextValue = normalizePmCentsBlurText(event?.target?.value ?? priceReqValue.value)
  priceReqValue.value = nextValue
  if (event?.target) event.target.value = nextValue
}
const wickHandlePmTriggerPriceInput = (event) => {
  if (!isPredictionMarket.value) return
  const nextValue = normalizePmCentsInputText(event?.target?.value)
  update('triggerPrice', nextValue)
  if (event?.target) event.target.value = nextValue
}
const wickNormalizePmTriggerPriceBlur = (event) => {
  if (!isPredictionMarket.value) return
  const nextValue = normalizePmCentsBlurText(event?.target?.value ?? props.triggerPrice)
  update('triggerPrice', nextValue)
  if (event?.target) event.target.value = nextValue
}
const wickToggleOffsetMode = () => {
  offsetMode.value = offsetMode.value === 'PCT' ? 'DIST' : 'PCT'
}
const wickTogglePriceReqCondition = () => {
  priceReqCondition.value = priceReqCondition.value === '>=' ? '<=' : '>='
}
const wickTogglePriceReqBasis = () => {
  priceReqBasis.value = priceReqBasis.value === 'ORDER_PRICE' ? 'CHECK_PRICE' : 'ORDER_PRICE'
}

const wickOffsetInputValue = computed({
  get: () => (offsetMode.value === 'DIST' ? offsetDistance.value : offsetPct.value),
  set: (value) => {
    if (offsetMode.value === 'DIST') offsetDistance.value = value
    else offsetPct.value = value
  },
})
const wickOffsetSuffix = computed(() => (offsetMode.value === 'DIST' ? 'USD' : '%'))
const wickOffsetModeLabel = computed(() =>
  offsetMode.value === 'DIST'
    ? tGlobal('strategy.strategy_wick.text.offset_mode_distance')
    : tGlobal('strategy.strategy_wick.text.offset_mode_ratio'),
)
const wickPriceReqBasisShortLabel = computed(() =>
  priceReqBasis.value === 'CHECK_PRICE'
    ? tGlobal('strategy.strategy_wick.text.price_req_basis_check_short')
    : tGlobal('strategy.strategy_wick.text.price_req_basis_order_short'),
)
const wickPriceReqBasisLabel = computed(() =>
  priceReqBasis.value === 'CHECK_PRICE'
    ? tGlobal('strategy.strategy_wick.text.price_req_basis_check_price')
    : tGlobal('strategy.strategy_wick.text.price_req_basis_order_price'),
)
const wickPriceReqBasisTooltipDesc = computed(() =>
  priceReqBasis.value === 'CHECK_PRICE'
    ? tGlobal('strategy.strategy_wick.tooltip.price_req_basis_check_desc')
    : tGlobal('strategy.strategy_wick.tooltip.price_req_basis_order_desc'),
)

/* 修改开始：拆分频率为分/秒 */
const freqMinutes = ref('')
const freqSeconds = ref('')

const wickUpdateFreqFromParts = () => {
  const m = parseFloat(freqMinutes.value) || 0
  const s = parseFloat(freqSeconds.value) || 0
  frequency.value = (m * 60 + s).toString()
}

// 监听总频率变化，同步回分/秒 (用于加载预设或初始化)
watch(
  frequency,
  (newVal) => {
    const total = parseFloat(newVal)
    if (isNaN(total)) return
    const currentTotal =
      (parseFloat(freqMinutes.value) || 0) * 60 + (parseFloat(freqSeconds.value) || 0)

    // 只有当差异较大时才更新，避免输入时的光标跳动或精度问题
    if (Math.abs(currentTotal - total) > 0.001) {
      freqMinutes.value = Math.floor(total / 60)
      freqSeconds.value = parseFloat((total % 60).toFixed(1))
    }
  },
  { immediate: true },
)
/* 修改结束 */

// RSI 级别选项
const mobileLayout = useMobileLayout()
const rsiTfOptions = [
  { value: 'NONE', label: tGlobal('strategy.strategy_wick.label.no_rsi') },
  { value: '1m', label: '1min' },
  { value: '5m', label: '5min' },
  { value: '15m', label: '15min' },
  { value: '30m', label: '30min' },
  { value: '1h', label: '1h' },
  { value: '4h', label: '4h' },
]

// --- 路径1 (接针离场 -> 反弹空回来) ---
const s1_enable = ref(false)
const s1_rsi_tf = ref('NONE')
const s1_rsi_val = ref('')
const s1_amount = ref('')
const s1_rb_enable = ref(false)
const s1_rb_ratio = ref('0.5')
const s1_rb_amount = ref('')

// --- 路径2 (接针进场 -> 反弹不格局) ---
const s2_enable = ref(false)
const s2_rsi_tf = ref('NONE')
const s2_rsi_val = ref('')
const s2_amount = ref('')
const s2_rb_enable = ref(false)
const s2_rb_ratio = ref('0.5')
const s2_rb_amount = ref('')

// === 计算属性 ===
const rsiOperator = computed(() => (scenario.value === 'DIP' ? '≤' : '≥'))

const s1_labels = computed(() => {
  if (isSpotOrPredictionMarket.value && scenario.value === 'PUMP') {
    return {
      wick: tGlobal('strategy.strategy_wick.text.wick_spot_sell'),
      rebound: tGlobal('strategy.strategy_wick.text.rebound_spot_buy_back'),
    }
  }
  if (scenario.value === 'DIP')
    return {
      wick: tGlobal('strategy.strategy_wick.text.wick'),
      rebound: tGlobal('strategy.strategy_wick.text.rebound'),
    }
  return {
    wick: tGlobal('strategy.strategy_wick.text.wick_2'),
    rebound: tGlobal('strategy.strategy_wick.text.rebound_2'),
  }
})

const s2_labels = computed(() => {
  if (isSpotOrPredictionMarket.value && scenario.value === 'DIP') {
    return {
      wick: tGlobal('strategy.strategy_wick.text.wick_spot_buy'),
      rebound: tGlobal('strategy.strategy_wick.text.rebound_spot_sell'),
    }
  }
  if (scenario.value === 'DIP')
    return {
      wick: tGlobal('strategy.strategy_wick.text.wick_3'),
      rebound: tGlobal('strategy.strategy_wick.text.rebound_3'),
    }
  return {
    wick: tGlobal('strategy.strategy_wick.text.wick_4'),
    rebound: tGlobal('strategy.strategy_wick.text.rebound_4'),
  }
})

// 动态占位符
const rsiPlaceholder = computed(() => `RSI ${rsiOperator.value}`)
const baseAmountPlaceholder = computed(() =>
  isPredictionMarket.value && props.orderMode === 'BY_BASE'
    ? tGlobal('ui.app.text.prediction_markets_amount_shares_placeholder')
    : props.orderMode === 'BY_QUOTE'
    ? tGlobal('strategy.strategy_wick.placeholder.amount')
    : tGlobal('strategy.strategy_wick.placeholder.coin_amount'),
)
const amountSuffix = computed(() =>
  isPredictionMarket.value && props.orderMode === 'BY_BASE'
    ? tGlobal('ui.app.text.prediction_markets_shares_unit')
    : props.orderMode === 'BY_QUOTE'
      ? 'U'
      : tGlobal('strategy.strategy_wick.placeholder.currency'),
)
const wickOrderModeBaseLabel = computed(() =>
  isPredictionMarket.value
    ? tGlobal('ui.app.text.prediction_markets_order_mode_by_shares')
    : tGlobal('strategy.strategy_wick.text.by_currency_amount'),
)
const reboundRatioPlaceholder = computed(() =>
  scenario.value === 'DIP'
    ? tGlobal('strategy.strategy_wick.placeholder.rebound_ratio')
    : tGlobal('strategy.strategy_wick.placeholder.retracement_ratio'),
)

// 判断是否选择了无RSI
const isS1RsiNone = computed(() => s1_rsi_tf.value === 'NONE')
const isS2RsiNone = computed(() => s2_rsi_tf.value === 'NONE')

const scaledWickS2QuotaOnly = computed(() => props.presetParams?._scaledWickS2QuotaOnly === true)
const forcedS2MaxAmount = computed(() => {
  const parsed = parseFloat(props.presetParams?._scaledWickS2MaxAmount)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
})
const scaledWickS2AmountPlaceholder = computed(() => {
  const raw = props.presetParams?._scaledWickS2AmountPlaceholder
  const text = String(raw ?? '').trim()
  return text || null
})
const scaledWickS2AmountFillValue = computed(() => {
  const raw = props.presetParams?._scaledWickS2AmountFillValue
  const num = Number(raw)
  if (Number.isFinite(num) && num > 0) {
    return String(raw).trim()
  }
  return ''
})
const isScaledWickS2AmountHighlighted = computed(
  () =>
    scaledWickS2QuotaOnly.value &&
    s2_enable.value &&
    String(s2_amount.value ?? '').trim() !== '',
)
const isScaledWickOffsetHighlighted = computed(
  () => props.presetParams?._scaledWickOffsetHighlight === true,
)
const s1AmountPlaceholder = computed(() => baseAmountPlaceholder.value)
const s2AmountPlaceholder = computed(() =>
  scaledWickS2QuotaOnly.value
    ? scaledWickS2AmountPlaceholder.value || baseAmountPlaceholder.value
    : baseAmountPlaceholder.value,
)
const isS1MarketTypeBlocked = computed(
  () => isSpotOrPredictionMarket.value && scenario.value === 'DIP',
)
const isS2MarketTypeBlocked = computed(
  () => isSpotOrPredictionMarket.value && scenario.value === 'PUMP',
)
const isS1MainBlocked = computed(() => isLocked('s1') || isS1MarketTypeBlocked.value)
const isS2MainBlocked = computed(
  () =>
    isLocked('s2') ||
    !!props.forcedConfig?.lockS2 ||
    isS2MarketTypeBlocked.value,
)
const isS1ReboundBlocked = computed(
  () => !s1_enable.value || isLocked('s1_rb') || isS1MarketTypeBlocked.value,
)
const isS2ReboundBlocked = computed(
  () => !s2_enable.value || isLocked('s2_rb') || isS2MarketTypeBlocked.value,
)
const isS1AmountExceeded = computed(() => false)
const isS2AmountExceeded = computed(() => {
  if (!s2_enable.value || forcedS2MaxAmount.value === null) return false
  const v = parseFloat(s2_amount.value)
  return Number.isFinite(v) && v > forcedS2MaxAmount.value + 0.000001
})

// ===  金额自动计算 Hint 逻辑 ===
const wickGetHint = (baseAmt, ratio, scn) => {
  if (!baseAmt || !ratio) return ''
  if (props.orderMode === 'BY_BASE') return baseAmt // 按币量保持一致

  const amt = parseFloat(baseAmt)
  const r = parseFloat(ratio)
  if (isNaN(amt) || isNaN(r)) return ''

  // 逻辑: DIP(看涨/反弹向上) -> 金额增加; PUMP(看跌/回调向下) -> 金额减少
  const factor = scn === 'DIP' ? 1 + r / 100 : 1 - r / 100
  const res = amt * factor

  // 智能保留小数
  return Math.abs(res - Math.round(res)) < 0.001 ? Math.round(res).toString() : res.toFixed(2)
}

const s1_rb_hint = computed(() => wickGetHint(s1_amount.value, s1_rb_ratio.value, scenario.value))
const s2_rb_hint = computed(() => wickGetHint(s2_amount.value, s2_rb_ratio.value, scenario.value))
const scaledWickS2AutoFillSignature = ref('')

const wickFillHint = (type) => {
  if (type === 's1' && s1_rb_hint.value && !s1_rb_amount.value) {
    s1_rb_amount.value = s1_rb_hint.value
  } else if (type === 's2' && s2_rb_hint.value && !s2_rb_amount.value) {
    s2_rb_amount.value = s2_rb_hint.value
  }
}

const wickFillMainAmountByTab = (target, event) => {
  if (!scaledWickS2QuotaOnly.value) return
  if (target !== 'S2') return
  if (String(s2_amount.value ?? '').trim()) return
  if (!scaledWickS2AmountFillValue.value) return
  event.preventDefault()
  s2_amount.value = scaledWickS2AmountFillValue.value
}

const wickGetPresetSource = (params) => {
  if (!params || typeof params !== 'object') return null
  return {
    ...params,
    ...((params.params && typeof params.params === 'object' ? params.params : {}) || {}),
  }
}

const wickApplyPresetSource = (params) => {
  const source = wickGetPresetSource(params)
  if (!source) return
  applyPmIdentifierPreset({
    presetParams: source,
    formRef: pmForm,
    selectedOptionRef: pmSelectedOption,
    parsedTitleRef: pmParsedTitle,
  })
  const useScaledS2QuotaOnly = source._scaledWickS2QuotaOnly === true
  const scaledS2FillText = String(source._scaledWickS2AmountFillValue ?? '').trim()
  const scaledAutoFillSignature = [
    source.editing_task_id,
    source.task_id,
    source._si,
    source._ti,
  ]
    .map((item) => String(item ?? '').trim())
    .join('|')

  if (source.offsetMode !== undefined && source.offsetMode !== null && source.offsetMode !== '') {
    offsetMode.value = wickNormalizeOffsetMode(source.offsetMode)
  }
  if (source.offsetPct !== undefined && source.offsetPct !== null && source.offsetPct !== '') {
    offsetPct.value = source.offsetPct
  }
  if (
    source.offsetDistance !== undefined &&
    source.offsetDistance !== null &&
    source.offsetDistance !== ''
  ) {
    offsetDistance.value = source.offsetDistance
  }
  if (
    source.priceReqCondition !== undefined &&
    source.priceReqCondition !== null &&
    source.priceReqCondition !== ''
  ) {
    priceReqCondition.value = wickNormalizePriceReqCondition(source.priceReqCondition)
  }
  if (source.priceReqBasis !== undefined && source.priceReqBasis !== null && source.priceReqBasis !== '') {
    priceReqBasis.value = wickNormalizePriceReqBasis(source.priceReqBasis)
  }
  if (source.priceReqValue !== undefined && source.priceReqValue !== null) {
    priceReqValue.value = wickNormalizePriceReqPresetValue(source.priceReqValue)
  }
  if (source.s1_enable !== undefined) {
    s1_enable.value = source.s1_enable === true || String(source.s1_enable).trim() === 'true'
  }
  if (source.s1_rb_enable !== undefined) {
    s1_rb_enable.value =
      source.s1_rb_enable === true || String(source.s1_rb_enable).trim() === 'true'
  }
  if (source.s2_enable !== undefined) {
    s2_enable.value = source.s2_enable === true || String(source.s2_enable).trim() === 'true'
  }
  if (source.s2_rb_enable !== undefined) {
    s2_rb_enable.value =
      source.s2_rb_enable === true || String(source.s2_rb_enable).trim() === 'true'
  }
  if (source.s1_rsi_tf !== undefined && source.s1_rsi_tf !== null && source.s1_rsi_tf !== '') {
    s1_rsi_tf.value = source.s1_rsi_tf
  }
  if (source.s1_rsi_val !== undefined && source.s1_rsi_val !== null && source.s1_rsi_val !== '') {
    s1_rsi_val.value = source.s1_rsi_val
  }
  if (source.s2_rsi_tf !== undefined && source.s2_rsi_tf !== null && source.s2_rsi_tf !== '') {
    s2_rsi_tf.value = source.s2_rsi_tf
  }
  if (source.s2_rsi_val !== undefined && source.s2_rsi_val !== null && source.s2_rsi_val !== '') {
    s2_rsi_val.value = source.s2_rsi_val
  }

  if (source.s1_amount !== undefined && source.s1_amount !== null && source.s1_amount !== '') {
    s1_amount.value = source.s1_amount
  }
  if (source.s2_amount !== undefined && source.s2_amount !== null && source.s2_amount !== '') {
    s2_amount.value = source.s2_amount
  }
  if (!useScaledS2QuotaOnly && source.amount !== undefined && source.amount !== null && source.amount !== '') {
    if (source.s1_enable && !source.s2_enable) s1_amount.value = source.amount
    else if (source.s2_enable && !source.s1_enable) s2_amount.value = source.amount
    else if (!source.s1_amount && !source.s2_amount) s1_amount.value = source.amount
  }
  if (
    useScaledS2QuotaOnly &&
    scaledS2FillText &&
    !String(source.s2_amount ?? '').trim() &&
    !String(s2_amount.value ?? '').trim() &&
    scaledAutoFillSignature !== scaledWickS2AutoFillSignature.value
  ) {
    s2_amount.value = scaledS2FillText
    scaledWickS2AutoFillSignature.value = scaledAutoFillSignature
  }
}

const wickFillMainAmountFromQuota = (target) => {
  if (!scaledWickS2QuotaOnly.value) return
  if (target !== 'S2') return
  if (!scaledWickS2AmountFillValue.value) return
  s2_amount.value = scaledWickS2AmountFillValue.value
}

// === 联动逻辑 ===
//  强制配置监听
// (Redundant watcher removed)

watch(s1_enable, (val) => {
  //  强制锁定检查
  if (props.forcedConfig?.lockS1) {
    if (val !== props.forcedConfig.forceS1Enable) {
      s1_enable.value = props.forcedConfig.forceS1Enable
      return
    }
  }

  if (!val) s1_rb_enable.value = false
})
watch(s2_enable, (val) => {
  //  强制锁定检查
  if (props.forcedConfig?.lockS2) {
    if (val !== props.forcedConfig.forceS2Enable) {
      s2_enable.value = props.forcedConfig.forceS2Enable
      return
    }
  }
  if (val) wickFillMainAmountFromQuota('S2')

  if (!val) s2_rb_enable.value = false
  if (val) {
    addToast({
      preference: 'wick_risk',
      title: tGlobal('strategy.strategy_wick.tooltip.needle_entry_risk_warning'),
      message: tGlobal('strategy.strategy_wick.tooltip.message'),
      type: 'warning',
      duration: 1000,
    })
  }
})
//  S1 Sub 锁定
watch(s1_rb_enable, (val) => {
  if ((isLocked('s1_rb') || isS1MarketTypeBlocked.value) && val === true) {
    s1_rb_enable.value = false
  }
})

//  S2 Sub 锁定
watch(s2_rb_enable, (val) => {
  if ((isLocked('s2_rb') || isS2MarketTypeBlocked.value) && val === true) {
    s2_rb_enable.value = false
  }
})

//  场景与最大金额监听
// [Fix] 场景与最大金额监听 - 仅当数值变动时更新，避免覆盖用户输入
watch(
  () => props.forcedConfig,
  (newCfg, oldCfg) => {
    if (!newCfg) return

    // 强制设置布尔值 (Lock logic implies force usually)
    if (newCfg.forceS1Enable !== undefined) s1_enable.value = newCfg.forceS1Enable
    if (newCfg.forceS2Enable !== undefined) s2_enable.value = newCfg.forceS2Enable
    if (newCfg.forceS1SubEnable !== undefined) s1_rb_enable.value = newCfg.forceS1SubEnable
    if (newCfg.forceS2SubEnable !== undefined) s2_rb_enable.value = newCfg.forceS2SubEnable
    if (newCfg.forceScenario !== undefined) scenario.value = newCfg.forceScenario

    // [Fix] 智能注入金额：仅当 forceAmount 真的发生变化(或首次加载)时才写入
    // 这防止了仅仅因为 parent 重渲染(例如价格跳动)导致这里不断重置用户输入的值
    const newAmt = newCfg.forceAmount
    const oldAmt = oldCfg?.forceAmount

    if (newAmt !== undefined && newAmt !== null) {
      // 首次加载(oldAmt undefined) 或 数值确实变了
      if (oldAmt === undefined || Math.abs(parseFloat(newAmt) - parseFloat(oldAmt)) > 1e-6) {
        if (newCfg.forceS1Enable) s1_amount.value = newAmt
        if (newCfg.forceS2Enable) s2_amount.value = newAmt
      }
    }
    // MaxAmount constraint can be handled in template dynamically
  },
  { immediate: true, deep: true },
)

watch(scenario, (val) => {
  if (props.forcedConfig?.forceScenario && val !== props.forcedConfig.forceScenario) {
    scenario.value = props.forcedConfig.forceScenario
    return
  }
  const expectedPriceReqCondition = val === 'DIP' ? '<=' : '>='
  if (priceReqCondition.value !== expectedPriceReqCondition) {
    priceReqCondition.value = expectedPriceReqCondition
  }
})

watch(
  () => [predictionMarketEnabled.value, props.marketType],
  ([enabled, marketType]) => {
    if (enabled) return
    if (String(marketType || '').trim().toUpperCase() !== 'PM') return
    update('marketType', 'FUTURES')
  },
  { immediate: true },
)

watch(
  () => [isSpotOrPredictionMarket.value, scenario.value],
  ([limitedMarket, currentScenario]) => {
    if (!limitedMarket) return
    if (currentScenario === 'DIP') {
      s1_enable.value = false
      s1_rb_enable.value = false
      return
    }
    s2_enable.value = false
    s2_rb_enable.value = false
  },
  { immediate: true },
)

watch(
  isPredictionMarket,
  (enabled) => {
    if (!enabled) {
      resetPmPositionShares()
      return
    }
    s1_rsi_tf.value = 'NONE'
    s2_rsi_tf.value = 'NONE'
    s1_rsi_val.value = ''
    s2_rsi_val.value = ''
    void loadPmPositionShares()
  },
  { immediate: true },
)

watch(pmExecutionTokenId, () => {
  if (!isPredictionMarket.value) return
  void loadPmPositionShares()
})

watch(s1_rsi_tf, (value) => {
  if (!isPredictionMarket.value || value === 'NONE') return
  s1_rsi_tf.value = 'NONE'
})

watch(s2_rsi_tf, (value) => {
  if (!isPredictionMarket.value || value === 'NONE') return
  s2_rsi_tf.value = 'NONE'
})

watch(s1_rb_enable, (val) => {
  if (val && !s1_rb_amount.value && s1_amount.value) s1_rb_amount.value = s1_amount.value
})
watch(s2_rb_enable, (val) => {
  if (val && !s2_rb_amount.value && s2_amount.value) s2_rb_amount.value = s2_amount.value
})

//  监听预设参数并注入金额
watch(
  () => props.presetParams,
  (params) => {
    wickApplyPresetSource(params)
  },
  { immediate: true, deep: true },
)

const isFrequencyInvalid = computed(() => {
  const f = parseFloat(frequency.value)
  return isNaN(f) || f < 1
})

const wickSubmitBlockedReason = computed(
  () =>
    props.submitBlockedReason ||
    (effectiveHyperliquidSubmitBlocked.value
      ? tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
      : isFrequencyInvalid.value
        ? tGlobal('strategy.strategy_wick.text.total_duration_1s')
        : ''),
)

const wickGuardedSubmitDisabled = computed(
  () =>
    props.isSubmitting ||
    effectiveHyperliquidSubmitBlocked.value ||
    isFrequencyInvalid.value ||
    Boolean(props.submitBlockedReason),
)

const wickIsValidPositiveAmount = (value) => {
  if (value === null || value === undefined) return false
  const text = String(value).trim()
  if (!text) return false
  const n = Number(text)
  return Number.isFinite(n) && n > 0
}

const wickMissingAmountStepText = (stepNameKey, phaseNameKey, actionLabel) =>
  tGlobal('strategy.strategy_wick.text.missing_amount_step_param0_param1_param2', {
    p0: tGlobal(stepNameKey),
    p1: tGlobal(phaseNameKey),
    p2: actionLabel,
  })

const wickNormalizeRsiThresholdInput = (rawValue) => {
  let text = String(rawValue ?? '').replace(/[^\d.]/g, '')
  if (!text || text === '.') return ''
  const dotIndex = text.indexOf('.')
  if (dotIndex !== -1) {
    text = text.slice(0, dotIndex + 1) + text.slice(dotIndex + 1).replace(/\./g, '')
  }
  const numeric = Number(text)
  if (!Number.isFinite(numeric)) return ''
  const clamped = Math.min(100, Math.max(0, numeric))
  return Number.isInteger(clamped) ? String(clamped) : String(clamped)
}

const wickHandleS1RsiThresholdInput = (event) => {
  const normalized = wickNormalizeRsiThresholdInput(event?.target?.value)
  if (event?.target && event.target.value !== normalized) {
    event.target.value = normalized
  }
  s1_rsi_val.value = normalized
}

const wickHandleS2RsiThresholdInput = (event) => {
  const normalized = wickNormalizeRsiThresholdInput(event?.target?.value)
  if (event?.target && event.target.value !== normalized) {
    event.target.value = normalized
  }
  s2_rsi_val.value = normalized
}

// === 持久化 ===
onMounted(() => {
  const wickRestoreValue = (key, refVal) => {
    const saved = localStorage.getItem(`wick_${key}`)
    if (saved !== null && saved !== undefined && saved !== 'null') refVal.value = saved
  }
  const wickRestoreBoolean = (key, refVal) => {
    const saved = localStorage.getItem(`wick_${key}`)
    if (saved !== null) refVal.value = saved === 'true'
  }

  wickRestoreValue('scenario', scenario)
  wickRestoreValue('offset_mode', offsetMode)
  offsetMode.value = wickNormalizeOffsetMode(offsetMode.value)
  wickRestoreValue('offset_pct', offsetPct)
  wickRestoreValue('offset_dist', offsetDistance)
  wickRestoreValue('freq', frequency)
  wickRestoreValue('price_req_cond', priceReqCondition)
  wickRestoreValue('price_req_basis', priceReqBasis)
  wickRestoreValue('price_req_val', priceReqValue)
  priceReqCondition.value = wickNormalizePriceReqCondition(priceReqCondition.value)
  priceReqBasis.value = wickNormalizePriceReqBasis(priceReqBasis.value)

  wickRestoreBoolean('s1_en', s1_enable)
  wickRestoreValue('s1_rsi_tf', s1_rsi_tf)
  wickRestoreValue('s1_rsi_val', s1_rsi_val)
  // wickRestoreValue('s1_amount', s1_amount) // Removed caching
  wickRestoreBoolean('s1_rb_en', s1_rb_enable)
  wickRestoreValue('s1_rb_ratio', s1_rb_ratio)
  // wickRestoreValue('s1_rb_amount', s1_rb_amount) // Removed caching

  wickRestoreBoolean('s2_en', s2_enable)
  wickRestoreValue('s2_rsi_tf', s2_rsi_tf)
  wickRestoreValue('s2_rsi_val', s2_rsi_val)
  // wickRestoreValue('s2_amount', s2_amount) // Removed caching
  wickRestoreBoolean('s2_rb_en', s2_rb_enable)
  wickRestoreValue('s2_rb_ratio', s2_rb_ratio)
  // wickRestoreValue('s2_rb_amount', s2_rb_amount) // Removed caching

  if (mobileLayout?.compact.value) {
    const timeframe = readCustomSelectDefault('wick_rsi_tf')
    if (rsiTfOptions.some(option => option.value === timeframe)) {
      s1_rsi_tf.value = timeframe
      s2_rsi_tf.value = timeframe
    }
  }

  const savedOrderMode = localStorage.getItem('wick_order_mode')
  if (savedOrderMode !== null && !isLocked('orderMode')) {
    const normalizedOrderMode = wickNormalizeOrderMode(savedOrderMode)
    if (normalizedOrderMode !== props.orderMode) {
      update('orderMode', normalizedOrderMode)
    }
  }

  //  恢复缓存后，再次检查并强制应用 forcedConfig (避免缓存覆盖传入的强制金额)
  if (props.forcedConfig) {
    const cfg = props.forcedConfig
    if (cfg.forceS1Enable !== undefined) s1_enable.value = cfg.forceS1Enable
    if (cfg.forceS2Enable !== undefined) s2_enable.value = cfg.forceS2Enable
    if (cfg.forceS1SubEnable !== undefined) s1_rb_enable.value = cfg.forceS1SubEnable
    if (cfg.forceS2SubEnable !== undefined) s2_rb_enable.value = cfg.forceS2SubEnable
    if (cfg.forceScenario !== undefined) scenario.value = cfg.forceScenario
    if (cfg.forceAmount !== undefined && cfg.forceAmount !== null) {
      if (cfg.forceS1Enable) s1_amount.value = cfg.forceAmount
      if (cfg.forceS2Enable) s2_amount.value = cfg.forceAmount
    }
  }

  // Embedded 场景需要以传入参数为准，避免本地缓存覆盖 Slot 绑定值（如 Scaled 的接针偏移比例）。
  wickApplyPresetSource(props.presetParams)

  if (isPredictionMarket.value) {
    s1_rsi_tf.value = 'NONE'
    s2_rsi_tf.value = 'NONE'
    s1_rsi_val.value = ''
    s2_rsi_val.value = ''
  }

  if (s2_enable.value) wickFillMainAmountFromQuota('S2')
})

const wickPersistStorage = (key, value) => {
  scheduleDeferredStorageWrite(key, value)
}

watch(scenario, (v) => wickPersistStorage('wick_scenario', v))
watch(offsetMode, (v) => wickPersistStorage('wick_offset_mode', wickNormalizeOffsetMode(v)))
watch(offsetPct, (v) => {
  wickPersistStorage('wick_offset_pct', v)
})
watch(offsetDistance, (v) => wickPersistStorage('wick_offset_dist', v))
watch(frequency, (v) => wickPersistStorage('wick_freq', v))
watch(priceReqCondition, (v) => {
  const normalized = wickNormalizePriceReqCondition(v)
  if (v !== normalized) {
    priceReqCondition.value = normalized
    return
  }
  wickPersistStorage('wick_price_req_cond', normalized)
})
watch(priceReqValue, (v) => wickPersistStorage('wick_price_req_val', v))
watch(priceReqBasis, (v) => wickPersistStorage('wick_price_req_basis', wickNormalizePriceReqBasis(v)))
watch(
  () => props.orderMode,
  (v) => {
    if (v === undefined || v === null || v === '') return
    const normalized = wickNormalizeOrderMode(v)
    wickPersistStorage('wick_order_mode', normalized)
    if (v !== normalized && !isLocked('orderMode')) {
      update('orderMode', normalized)
    }
  },
)

watch(s1_enable, (v) => wickPersistStorage('wick_s1_en', v))
watch(s1_rsi_tf, (v) => wickPersistStorage('wick_s1_rsi_tf', v))
watch(s1_rsi_val, (v) => {
  const normalized = wickNormalizeRsiThresholdInput(v)
  if (String(v ?? '') !== normalized) {
    s1_rsi_val.value = normalized
    return
  }
  wickPersistStorage('wick_s1_rsi_val', normalized)
})
// watch(s1_amount, (v) => localStorage.setItem('wick_s1_amount', v))
watch(s1_rb_enable, (v) => wickPersistStorage('wick_s1_rb_en', v))
watch(s1_rb_ratio, (v) => wickPersistStorage('wick_s1_rb_ratio', v))
// watch(s1_rb_amount, (v) => localStorage.setItem('wick_s1_rb_amount', v))

watch(s2_enable, (v) => wickPersistStorage('wick_s2_en', v))
watch(s2_rsi_tf, (v) => wickPersistStorage('wick_s2_rsi_tf', v))
watch(s2_rsi_val, (v) => {
  const normalized = wickNormalizeRsiThresholdInput(v)
  if (String(v ?? '') !== normalized) {
    s2_rsi_val.value = normalized
    return
  }
  wickPersistStorage('wick_s2_rsi_val', normalized)
})
// watch(s2_amount, (v) => localStorage.setItem('wick_s2_amount', v))
watch(s2_rb_enable, (v) => wickPersistStorage('wick_s2_rb_en', v))
watch(s2_rb_ratio, (v) => wickPersistStorage('wick_s2_rb_ratio', v))
// watch(s2_rb_amount, (v) => localStorage.setItem('wick_s2_rb_amount', v))

onUnmounted(() => {
  flushAllDeferredStorageWrites()
})

//  动态说明文本生成逻辑 (HTML版)
const dynamicDescription = computed(() => {
  const freq = frequency.value || '1.0'
  const offsetText = String(
    offsetMode.value === 'DIST' ? offsetDistance.value : offsetPct.value,
  ).trim()
  const offsetDisplay = offsetText || (offsetMode.value === 'DIST' ? '100' : '1.0')
  const dirText =
    scenario.value === 'DIP'
      ? tGlobal('strategy.strategy_wick.text.below')
      : tGlobal('strategy.strategy_wick.text.above')
  const unit =
    isPredictionMarket.value && props.orderMode === 'BY_BASE'
      ? tGlobal('ui.app.text.prediction_markets_shares_unit')
      : props.orderMode === 'BY_QUOTE'
      ? 'U'
      : props.symbol
        ? props.symbol.split('/')[0]
        : tGlobal('strategy.strategy_wick.text.currency')

  // 颜色定义
  const green = 'var(--accent-green)'
  const red = 'var(--accent-red)'

  // 辅助函数：生成单条路径的描述 HTML
  const wickBuildPathDescription = (
    isEnabled,
    rsiTf,
    rsiVal,
    amount,
    isRbEnabled,
    rbRatio,
    rbAmount,
    labelWick,
    labelRb,
    isRbReentry,
  ) => {
    if (!isEnabled) return ''

    const colorWick = scenario.value === 'DIP' ? green : red
    const colorRb = scenario.value === 'DIP' ? red : green
    const lowKeyColor = 'var(--text-tertiary)' // 低调色

    //  趋势描述 (接针是逆势，反弹离场担心的是原趋势延续)
    // DIP(接多): 担心下跌延续; PUMP(接空): 担心上涨延续
    const trendText =
      scenario.value === 'DIP'
        ? tGlobal('strategy.strategy_wick.text.fall')
        : tGlobal('strategy.strategy_wick.text.rise')
    const hasPriceReq =
      priceReqValue.value !== '' &&
      priceReqValue.value !== null &&
      priceReqValue.value !== undefined
    const hasRsi = rsiTf !== 'NONE'
    let desc = tGlobal('strategy.strategy_wick.text.desc', {
      p0: freq,
      p1: hasPriceReq || hasRsi ? tGlobal('strategy.strategy_wick.text.has_rsi') : '',
    })

    if (hasPriceReq || hasRsi) {
      const conds = []
      if (hasPriceReq) {
        const priceReqDisplay = isPredictionMarket.value
          ? `${priceReqValue.value}${getPmCentSymbol()}`
          : priceReqValue.value
        const priceReqBasisLabel =
          priceReqBasis.value === 'CHECK_PRICE'
            ? tGlobal('strategy.strategy_wick.text.price_req_basis_check_price')
            : tGlobal('strategy.strategy_wick.text.price_req_basis_order_price')
        conds.push(
          `${tGlobal('strategy.strategy_wick.text.price_change_param0', {
            p0: priceReqCondition.value === '>=' ? '≥' : '≤',
            p1: priceReqDisplay,
          })}${tGlobal('strategy.strategy_wick.text.price_req_judge_by_param0', { p0: priceReqBasisLabel })}`,
        )
      }
      if (hasRsi) {
        // 将 value (如 '1m') 转换为 label (如 '1min')
        const rsiLabel = rsiTfOptions.find((opt) => opt.value === rsiTf)?.label || rsiTf
        conds.push(`RSI(${rsiLabel})${rsiOperator.value}<b>${rsiVal || '?'}</b>`)
      }
      desc += tGlobal('strategy.strategy_wick.label.param0_satisfied', {
        p0: conds.join(tGlobal('strategy.strategy_wick.label.and')),
      })
    }

    if (offsetMode.value === 'DIST') {
      desc += tGlobal(
        'strategy.strategy_wick.label.re_place_param3_order_latest_price_param0_param1_distance',
        { p0: dirText, p1: `${offsetDisplay}USD`, p2: colorWick, p3: labelWick },
      )
    } else {
      desc += tGlobal(
        'strategy.strategy_wick.label.re_place_param3_order_latest_price_param0_param1',
        { p0: dirText, p1: offsetDisplay, p2: colorWick, p3: labelWick },
      )
    }

    desc += tGlobal('strategy.strategy_wick.text.total_param0_param1', {
      p0: amount || '?',
      p1: unit,
    })
    desc += tGlobal(
      'strategy.strategy_wick.text.param1_second_pending_order_exchange_completed_needle_connection_successful_otherwise_enters_periodic_detection_cycle',
      { p0: lowKeyColor, p1: freq, p2: lowKeyColor },
    )
    // 反弹部分
    if (isRbEnabled) {
      const rbDir =
        scenario.value === 'DIP'
          ? tGlobal('strategy.strategy_wick.text.above')
          : tGlobal('strategy.strategy_wick.text.below')
      desc += tGlobal(
        'strategy.strategy_wick.text.param1_traded_order_param5_placed_price_3_average_transaction_price_param2',
        { p0: colorWick, p1: labelWick, p2: rbDir, p3: rbRatio || '?', p4: colorRb, p5: labelRb },
      )

      if (isRbReentry) {
        // 反弹空回来 (接回)
        desc += tGlobal(
          'strategy.strategy_wick.text.order_facilitate_return_param2_orders_total_param0_param1_advantageous_price',
          {
            p0: rbAmount || '?',
            p1: unit,
            p2:
              scenario.value === 'DIP'
                ? tGlobal('strategy.strategy_wick.text.maximum_available')
                : tGlobal('strategy.strategy_wick.text.many'),
          },
        )
      } else {
        //  动态趋势描述
        desc += tGlobal(
          'strategy.strategy_wick.text.there_opportunity_harvest_negative_emotional_premium_but_also_bears_risk_continued_loss_param0',
          { p0: trendText },
        )
      }
    }

    return desc
  }

  // 生成 S1 (接针离场 -> 反弹空回来)
  const descS1 = wickBuildPathDescription(
    s1_enable.value,
    s1_rsi_tf.value,
    s1_rsi_val.value,
    s1_amount.value,
    s1_rb_enable.value,
    s1_rb_ratio.value,
    s1_rb_amount.value,
    s1_labels.value.wick,
    s1_labels.value.rebound,
    true, // isRbReentry
  )

  // 生成 S2 (接针进场 -> 反弹不格局)
  const descS2 = wickBuildPathDescription(
    s2_enable.value,
    s2_rsi_tf.value,
    s2_rsi_val.value,
    s2_amount.value,
    s2_rb_enable.value,
    s2_rb_ratio.value,
    s2_rb_amount.value,
    s2_labels.value.wick,
    s2_labels.value.rebound,
    false, // isRbReentry
  )

  // 分隔线 SVG (简单的一条线，带点淡出效果)
  const dividerSvg = `<div style="text-align:center; margin: 10px 0; opacity: 0.5;">
    <svg width="100%" height="6" viewBox="0 0 300 6" preserveAspectRatio="none">
       <path d="M0,3 L300,3" stroke="currentColor" stroke-width="1" stroke-dasharray="4 4" />
    </svg>
  </div>`

  // 组合
  if (descS1 && descS2) {
    return descS1 + dividerSvg + descS2
  }
  return descS1 + descS2
})

// === 提交 ===
const wickHandleSubmit = () => {
  if (alertSubmitBlockReason(props.submitBlockedReason)) return

  const symbolText = String(props.symbol ?? '').trim()
  if (!isPredictionMarket.value && !symbolText)
    return alert(tGlobal('strategy.strategy_wick.dialog.enter_trading_pair'))
  if (isPredictionMarket.value && !String(pmForm.value.eventIdentifier || '').trim()) {
    return alert(tGlobal('ui.app.text.prediction_markets_fill_identifier_first'))
  }
  if (isPredictionMarket.value && !pmExecutionTokenId.value) {
    return alert(tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'))
  }
  if (isPredictionMarket.value && wickPmProviderAccountMismatchReason.value) {
    return alert(wickPmProviderAccountMismatchReason.value)
  }

  const offsetText = String(
    offsetMode.value === 'DIST' ? (offsetDistance.value ?? '') : (offsetPct.value ?? ''),
  ).trim()
  const offsetNum = Number(offsetText)
  if (!offsetText || !Number.isFinite(offsetNum) || offsetNum <= 0) {
    return alert(
      tGlobal(
        offsetMode.value === 'DIST'
          ? 'strategy.strategy_wick.dialog.enter_valid_pin_offset_distance'
          : 'strategy.strategy_wick.dialog.enter_valid_pin_offset_ratio',
      ),
    )
  }

  if (!s1_enable.value && !s2_enable.value)
    return alert(tGlobal('strategy.strategy_wick.dialog.check_one_stitching_step'))

  const missingAmountSteps = []
  if (s1_enable.value && !wickIsValidPositiveAmount(s1_amount.value)) {
    missingAmountSteps.push(
      wickMissingAmountStepText(
        'strategy.strategy_wick.text.s1_short',
        'strategy.strategy_wick.text.step_1_short',
        s1_labels.value.wick,
      ),
    )
  }
  if (s1_rb_enable.value && !wickIsValidPositiveAmount(s1_rb_amount.value)) {
    missingAmountSteps.push(
      wickMissingAmountStepText(
        'strategy.strategy_wick.text.s1_short',
        'strategy.strategy_wick.text.step_2_short',
        s1_labels.value.rebound,
      ),
    )
  }
  if (s2_enable.value && !wickIsValidPositiveAmount(s2_amount.value)) {
    missingAmountSteps.push(
      wickMissingAmountStepText(
        'strategy.strategy_wick.text.s2_short',
        'strategy.strategy_wick.text.step_1_short',
        s2_labels.value.wick,
      ),
    )
  }
  if (s2_rb_enable.value && !wickIsValidPositiveAmount(s2_rb_amount.value)) {
    missingAmountSteps.push(
      wickMissingAmountStepText(
        'strategy.strategy_wick.text.s2_short',
        'strategy.strategy_wick.text.step_2_short',
        s2_labels.value.rebound,
      ),
    )
  }
  if (missingAmountSteps.length > 0) {
    return alert(
      tGlobal('strategy.strategy_wick.dialog.fill_amount_checked_steps_param0', {
        p0: missingAmountSteps.join(tGlobal('strategy.strategy_wick.text.list_separator')),
      }),
    )
  }

  if (
    isPredictionMarket.value &&
    String(priceReqValue.value ?? '').trim() &&
    !String(wickPriceReqSubmitValue.value ?? '').trim()
  ) {
    return alert(tGlobal('strategy.strategy_wick.dialog.enter_valid_price_requirement'))
  }

  //  额度检查
  if (forcedS2MaxAmount.value !== null) {
    const max = forcedS2MaxAmount.value
    const s2 = parseFloat(s2_amount.value) || 0

    if (s2_enable.value && s2 > max)
      return alert(
        tGlobal(
          'strategy.strategy_wick.dialog.amount_step_s2_exceeds_limit_maximum_allowed_param0_current_input_param1',
          { p0: max, p1: s2 },
        ),
      )
  }

  const wickMainAmount =
    (s1_enable.value ? parseFloat(s1_amount.value) || 0 : 0) +
    (s2_enable.value ? parseFloat(s2_amount.value) || 0 : 0)

  const payload = {
    strategy_name: 'wick',
    scenario: scenario.value,
    offsetMode: offsetMode.value,
    offsetPct: offsetPct.value,
    offsetDistance: offsetDistance.value,
    frequency: frequency.value,
    priceReqBasis: wickNormalizePriceReqBasis(priceReqBasis.value),
    priceReqCondition: wickNormalizePriceReqCondition(priceReqCondition.value),
    priceReqValue: wickPriceReqSubmitValue.value,
    amount: parseFloat(wickMainAmount.toFixed(6)),

    s1_enable: s1_enable.value,
    s1_rsi_tf: isPredictionMarket.value ? 'NONE' : s1_rsi_tf.value,
    s1_rsi_val: isS1RsiNone.value ? 0 : s1_rsi_val.value,
    s1_amount: s1_amount.value,
    s1_rb_enable: s1_rb_enable.value,
    s1_rb_ratio: s1_rb_ratio.value,
    s1_rb_amount: s1_rb_amount.value,

    s2_enable: s2_enable.value,
    s2_rsi_tf: isPredictionMarket.value ? 'NONE' : s2_rsi_tf.value,
    s2_rsi_val: isS2RsiNone.value ? 0 : s2_rsi_val.value,
    s2_amount: s2_amount.value,
    s2_rb_enable: s2_rb_enable.value,
    s2_rb_ratio: s2_rb_ratio.value,
    s2_rb_amount: s2_rb_amount.value,
  }
  if (isPredictionMarket.value) {
    payload.marketType = 'PM'
    payload.market_type = 'PM'
    Object.assign(
      payload,
      buildPmIdentifierSubmitFields({
        form: pmForm.value,
        selectedOption: pmSelectedOption.value,
        tokenId: pmExecutionTokenId.value,
        selectedAccount: props.selectedAccount,
      }),
    )
    payload.symbol = ''
  }
  emit('submitTask', payload)
}

defineExpose({
  pmForm,
  pmExecutionTokenId,
  pmSelectedOption,
})

usePageConfigMemory('strategy:wick', {
  'wick.scenario': scenario,
  'wick.offsetMode': offsetMode,
  'wick.offsetPct': offsetPct,
  'wick.offsetDistance': offsetDistance,
  'wick.frequency': frequency,
  'wick.priceReqBasis': priceReqBasis,
  'wick.priceReqCondition': priceReqCondition,
  'wick.priceReqValue': priceReqValue,
  'wick.s1_enable': s1_enable,
  'wick.s1_rsi_tf': s1_rsi_tf,
  'wick.s1_rsi_val': s1_rsi_val,
  'wick.s1_amount': s1_amount,
  'wick.s1_rb_enable': s1_rb_enable,
  'wick.s1_rb_ratio': s1_rb_ratio,
  'wick.s1_rb_amount': s1_rb_amount,
  'wick.s2_enable': s2_enable,
  'wick.s2_rsi_tf': s2_rsi_tf,
  'wick.s2_rsi_val': s2_rsi_val,
  'wick.s2_amount': s2_amount,
  'wick.s2_rb_enable': s2_rb_enable,
  'wick.s2_rb_ratio': s2_rb_ratio,
  'wick.s2_rb_amount': s2_rb_amount,
}, { enabled: () => props.mode !== 'EMBEDDED' })
</script>

<template>
  <div class="strategy-wrapper" :class="{ 'prediction-market-strategy': isPredictionMarket }">
    <div class="abs-help-container">
      <InfoIcon
        :title="$t('strategy.strategy_wick.tooltip.pin_pickup_list_wick_instructions')"
        align="right"
        width="400px"
      >
        <div class="tt-desc">
          {{ $t('strategy.strategy_wick.text.wick_equivalent_chase_distance_mode_intro') }}<br />
          <br />
          <b>{{ $t('strategy.strategy_wick.text.order_type_rule') }}</b
          ><br />
          • {{ $t('strategy.strategy_wick.text.order_type_first_step_post_only') }}<br />
          • {{ $t('strategy.strategy_wick.text.order_type_second_step_plain_gtc') }}<br />
          <br />
          <b>{{ $t('strategy.strategy_wick.text.scenario_assumptions') }}</b
          ><br />
          {{ $t('strategy.strategy_wick.text.current_price') }} <b>88000</b>
          {{ $t('strategy.strategy_wick.text.or_mode') }}
          <b>{{ $t('strategy.strategy_wick.text.dip_drop_pin') }}</b
          ><br />
          {{ $t('strategy.strategy_wick.text.offset') }} <b>1%</b>
          {{ $t('strategy.strategy_wick.text.or_frequency') }} <b>5s</b>
          {{ $t('strategy.strategy_wick.text.or_minimal_change') }} <b>≥ 87500</b><br />
          {{ $t('strategy.strategy_wick.text.price_req_basis_overview') }}<br />
          • <b>{{ $t('strategy.strategy_wick.text.price_req_basis_order_price') }}</b
          >{{ $t('strategy.strategy_wick.text.price_req_basis_order_price_desc') }}<br />
          • <b>{{ $t('strategy.strategy_wick.text.price_req_basis_check_price') }}</b
          >{{ $t('strategy.strategy_wick.text.price_req_basis_check_price_desc') }}<br />
          • <b>{{ $t('strategy.strategy_wick.text.s1_pin_flat') }}</b
          >{{ $t('strategy.strategy_wick.text.enabled_requires_rsi_30') }}<br />
          • <b>{{ $t('strategy.strategy_wick.text.s2_pin_open_long') }}</b
          >{{ $t('strategy.strategy_wick.text.enable') }}
          <b>{{ $t('strategy.strategy_wick.text.none') }}</b>
          {{ $t('strategy.strategy_wick.text.rsi_limits') }}
        </div>
        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_wick.text.process_initial_pending_order_t_0s') }}</b
          ><br />
          {{ $t('strategy.strategy_wick.text.current_rsi_40') }}<br />
          • <b>{{ $t('strategy.strategy_wick.text.s1_detection') }}</b> RSI(40) > 30，<span
            style="color: var(--accent-red)"
            >{{ $t('strategy.strategy_wick.text.dissatisfied') }}</span
          >{{ $t('strategy.strategy_wick.text.no_pending_orders') }}<br />
          • <b>{{ $t('strategy.strategy_wick.text.s2_detection') }}</b>
          {{ $t('strategy.strategy_wick.text.no_threshold_calculate_target_price_88000_1_87120')
          }}<br />
          👉 <b>{{ $t('strategy.strategy_wick.text.result') }}</b>
          {{ $t('strategy.strategy_wick.text.there_only_one_s2_buy_order_listed_87120') }}
        </div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_wick.text.process_b_threshold_filtering_t_5s') }}</b
          ><br />
          {{ $t('strategy.strategy_wick.text.price_edged_up_88088_0_1_change') }}<br />
          • <b>{{ $t('strategy.strategy_wick.text.mechanism') }}</b>
          {{ $t('strategy.strategy_wick.text.change_0_1_minimum_change_setting_0_2') }}<br />
          👉 <b>{{ $t('strategy.strategy_wick.text.result') }}</b>
          {{ $t('strategy.strategy_wick.text.judged_as_noise')
          }}<b>{{ $t('strategy.strategy_wick.text.jump_over') }}</b
          >{{
            $t(
              'strategy.strategy_wick.text.change_order_time_s2_pending_order_remains_unchanged_87120',
            )
          }}
        </div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_wick.text.process_c_floating_order_modification_t_10s') }}</b
          ><br />
          {{ $t('strategy.strategy_wick.text.price_rises_to') }} <b>88880</b>
          {{ $t('strategy.strategy_wick.text.change_greater_0_2_rsi_falls') }} <b>25</b>。<br />
          • <b>{{ $t('strategy.strategy_wick.text.s1_detection') }}</b> RSI(25) ≤ 30，<span
            style="color: var(--accent-green)"
            >{{ $t('strategy.strategy_wick.text.satisfy') }}</span
          >{{ $t('strategy.strategy_wick.text.trigger_pending_order') }}<br />
          {{ $t('strategy.strategy_wick.text.target_price_88880_0_99') }} <b>87991.2</b>。<br />
          • <b>{{ $t('strategy.strategy_wick.text.s2_detection') }}</b>
          {{ $t('strategy.strategy_wick.text.trigger_follow') }}<br />
          {{ $t('strategy.strategy_wick.text.target_price_88880_0_99') }} <b>87991.2</b>。<br />
          👉 <b>{{ $t('strategy.strategy_wick.text.result') }}</b>
          {{
            $t(
              'strategy.strategy_wick.text.cancel_old_order_place_s1_buy_short_order_s2_buy_long_order_87991_2',
            )
          }}
        </div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_wick.text.process_d_transaction_rebound_t_12s') }}</b
          ><br />
          {{ $t('strategy.strategy_wick.text.price_pin_plummeted_86_000_orders_filled') }}<br />
          • <b>{{ $t('strategy.strategy_wick.text.s1_long_slash_short') }}</b>
          {{
            $t(
              'strategy.strategy_wick.text.position_closed_place_position_immediately_above_such_89000',
            )
          }}<b>{{ $t('strategy.strategy_wick.text.sell_open_short_order') }}</b
          >{{ $t('strategy.strategy_wick.text.attempt')
          }}<b>{{ $t('strategy.strategy_wick.text.take_back') }}</b
          >{{ $t('strategy.strategy_wick.text.empty_order') }}<br />
          • <b>{{ $t('strategy.strategy_wick.text.s2_open_long_slash_short') }}</b>
          {{
            $t(
              'strategy.strategy_wick.text.long_order_completed_place_order_immediately_above_such_89000',
            )
          }}<b>{{ $t('strategy.strategy_wick.text.sell_long_order') }}</b
          >{{ $t('strategy.strategy_wick.text.attempt')
          }}<b>{{ $t('strategy.strategy_wick.text.take_profit') }}</b
          >{{ $t('strategy.strategy_wick.text.long_order') }}<br />
        </div>
        <div class="tt-note">
          {{
            $t(
              'strategy.strategy_wick.text.note_rebound_retracement_step_not_checked_task_end_pin_order_process_d_completed',
            )
          }}
        </div>
      </InfoIcon>
    </div>

    <!-- Row 1 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <PredictionMarketIdentifierPicker class="order-entry-aligned-picker"
          v-if="isPredictionMarket"
          :key="pmIdentifierPickerResetKey"
          v-model="pmForm.eventIdentifier"
          :heading-text="pmIdentifierHeadingText"
          :placeholder="pmIdentifierPlaceholder"
          :confirmed-option="pmSelectedOption"
          :selected-account="selectedAccount"
          :disabled="isLocked('eventIdentifier')"
          @parsed="handlePmIdentifierParsed($event, pmForm)"
          @selected="handlePmIdentifierSelected($event, pmForm)"
          @cleared="handlePmIdentifierCleared(pmForm)"
          @parse-error="(message) => alert(String(message || ''))"
        >
          <template #label-actions>
            <RefreshBtn
              inline
              :loading="pmPositionLoading"
              @click="wickRefreshPmPositionShares"
              :title="$t('strategy.strategy_limit.tooltip.refresh_position_price')"
            />
            <InfoIcon width="264px" align="right">
              <div class="tt-desc" style="white-space: pre-line;">
                {{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}
              </div>
            </InfoIcon>
          </template>
        </PredictionMarketIdentifierPicker>
        <div v-else class="label-row">
          <label>{{ $t('strategy.strategy_wick.text.trading_pair') }}</label>
          <RefreshBtn
            @click="emit('startPricePoll')"
            :title="$t('strategy.strategy_wick.tooltip.click_refresh_prices')"
          />
        </div>
        <TradePairSymbolInput
          v-if="!isPredictionMarket"
          :class="lockClass('symbol')"
          :symbol="symbol"
          :suggested-symbol="suggestedSymbol"
          :quote-currency="quoteCurrency"
          :exchange-id="exchangeId"
          :separator="normalizedMarketType === 'SPOT' ? '/' : '-'"
          :disabled="isLocked('symbol')"
          @update:symbol="update('symbol', $event)"
          @update:quoteCurrency="update('quoteCurrency', $event)"
          @tab-complete="emit('handleTabComplete')"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_wick.text.price_trigger_optional') }}</label>
        <div class="trigger-inputs">
          <button
            class="condition-btn"
            @click="emit('toggleTriggerCondition')"
            :disabled="isLocked('triggerCondition')"
            :class="lockClass('triggerCondition')"
          >
            {{ triggerCondition === '>=' ? '≥' : '≤' }}
          </button>
          <div
            class="input-wrapper compact-wrapper"
            :class="[lockClass('triggerPrice'), { 'pm-cents-input-wrapper': isPredictionMarket }]"
          >
            <input autocomplete="off"
              v-number-input
              :min="isPredictionMarket ? undefined : 0"
              :type="isPredictionMarket ? 'text' : 'number'"
              :inputmode="isPredictionMarket ? 'decimal' : undefined"
              :value="triggerPrice"
              @input="
                isPredictionMarket
                  ? wickHandlePmTriggerPriceInput($event)
                  : update('triggerPrice', $event.target.value)
              "
              @blur="wickNormalizePmTriggerPriceBlur"
              :placeholder="$t('strategy.strategy_wick.placeholder.default_is_immediate')"
              class="no-border"
              :disabled="isLocked('triggerPrice')"
              :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
            />
            <span v-if="isPredictionMarket" class="suffix pm-cents-suffix-inline">
              {{ getPmCentSymbol() }}
            </span>
          </div>
          <button
            v-if="isPredictionMarket"
            type="button"
            class="toggle-button pm-trigger-price-type-btn"
            :class="lockClass('pmTriggerPriceType')"
            :disabled="isLocked('pmTriggerPriceType')"
            :aria-label="$t('strategy.strategy_alert.text.price_type')"
            @click="wickTogglePmTriggerPriceType"
          >
            {{ wickPmTriggerPriceTypeLabel }}
          </button>
        </div>
      </div>
    </div>

    <!-- Row 2 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <template v-if="isPredictionMarket">
          <div class="split-labels-row wick-pm-split-labels">
            <label class="flex-1">{{ $t('strategy.strategy_wick.text.scene') }}</label>
            <label class="flex-1">{{ $t('ui.app.text.prediction_markets_outcome_label') }}</label>
          </div>
          <div class="split-inputs-row wick-pm-split-row">
            <div class="segmented-control scenario-control flex-1" :class="lockClass('scenario')">
              <input autocomplete="off"
                type="radio"
                id="w_dip"
                value="DIP"
                v-model="scenario"
                :disabled="isLocked('scenario')"
              />
              <label for="w_dip">{{ $t('strategy.strategy_wick.text.drop_pick_pin') }}</label>
              <input autocomplete="off"
                type="radio"
                id="w_pump"
                value="PUMP"
                v-model="scenario"
                :disabled="isLocked('scenario')"
              />
              <label for="w_pump">{{ $t('strategy.strategy_wick.text.rising_pin') }}</label>
            </div>
            <div class="segmented-control pm-outcome-control flex-1 disabled-mode">
              <input autocomplete="off" type="radio" id="wick_pm_outcome_yes" value="YES" :checked="pmForm.outcomeSide === 'YES'" disabled />
              <label for="wick_pm_outcome_yes">{{ pmOutcomeLabels.left }}</label>
              <input autocomplete="off" type="radio" id="wick_pm_outcome_no" value="NO" :checked="pmForm.outcomeSide === 'NO'" disabled />
              <label for="wick_pm_outcome_no">{{ pmOutcomeLabels.right }}</label>
            </div>
          </div>
        </template>
        <template v-else>
          <label>{{ $t('strategy.strategy_wick.text.scene') }}</label>
          <div class="segmented-control scenario-control" :class="lockClass('scenario')">
            <input autocomplete="off"
              type="radio"
              id="w_dip"
              value="DIP"
              v-model="scenario"
              :disabled="isLocked('scenario')"
            />
            <label for="w_dip">{{ $t('strategy.strategy_wick.text.drop_pick_pin') }}</label>
            <input autocomplete="off"
              type="radio"
              id="w_pump"
              value="PUMP"
              v-model="scenario"
              :disabled="isLocked('scenario')"
            />
            <label for="w_pump">{{ $t('strategy.strategy_wick.text.rising_pin') }}</label>
          </div>
        </template>
      </div>
      <div class="form-item-group">
        <div class="order-mode-label-row wick-order-mode-label-row">
          <label>{{ $t('strategy.strategy_wick.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton :show="!isPredictionMarket && orderMode === 'BY_BASE'" />
        </div>
        <div class="segmented-control" :class="lockClass('orderMode')">
          <input autocomplete="off"
            type="radio"
            id="w_quote"
            value="BY_QUOTE"
            :checked="orderMode === 'BY_QUOTE'"
            @change="update('orderMode', 'BY_QUOTE')"
            :disabled="isLocked('orderMode')"
          />
          <label for="w_quote">{{ $t('strategy.strategy_wick.text.by_amount_u') }}</label>
          <input autocomplete="off"
            type="radio"
            id="w_base"
            value="BY_BASE"
            :checked="orderMode === 'BY_BASE'"
            @change="update('orderMode', 'BY_BASE')"
            :disabled="isLocked('orderMode')"
          />
          <label for="w_base">{{ wickOrderModeBaseLabel }}</label>
        </div>
      </div>
    </div>

    <!-- Row 3 -->
    <div class="form-row order-entry-aligned-row relative-row">
      <div class="form-item-group">
        <div class="label-row-check">
          <div
            class="custom-check-box"
            :class="{ checked: s1_enable, 'disabled-mode': isS1MainBlocked }"
            @click="!isS1MainBlocked && (s1_enable = !s1_enable)"
          ></div>
          <span
            class="check-label"
            :class="{ 'disabled-mode': isS1MainBlocked }"
            @click="!isS1MainBlocked && (s1_enable = !s1_enable)"
            >{{ s1_labels.wick }}</span
          >
        </div>
        <div class="split-inputs-row">
          <div
            class="custom-select-wrapper flex-2"
            :class="{ 'disabled-mode': !s1_enable || isPredictionMarket }"
          >
            <CustomSelect
              v-model="s1_rsi_tf"
              :options="rsiTfOptions"
              storage-key="wick_rsi_tf"
              :disabled="!s1_enable || isPredictionMarket"
            />
          </div>

          <div
            v-if="!isS1RsiNone"
            class="input-wrapper prefix-input flex-1"
            :class="{ 'disabled-mode': !s1_enable || isPredictionMarket }"
          >
            <span class="prefix">RSI{{ rsiOperator }}</span>
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="s1_rsi_val"
              @input="wickHandleS1RsiThresholdInput"
              class="no-border"
              :placeholder="$t('strategy.strategy_wick.placeholder.threshold')"
              :disabled="!s1_enable || isPredictionMarket"
            />
          </div>
          <div
            class="input-wrapper suffix-input"
            :class="[
              isS1RsiNone ? 'flex-3' : 'flex-2',
              {
                'disabled-mode': !s1_enable || isLocked('s1_amount'),
                'input-error': isS1AmountExceeded,
              },
            ]"
          >
            <OkxMarginModeButton />
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="s1_amount"
              class="no-border"
              :placeholder="s1AmountPlaceholder"
              :disabled="!s1_enable || isLocked('s1_amount')"
              :style="
                isLocked('s1_amount') ||
                forcedConfig?.highlightAmount
                  ? 'color: var(--accent-gold); font-weight: bold; opacity: 1; -webkit-text-fill-color: var(--accent-gold);'
                  : ''
              "
            />
            <span class="suffix">{{ amountSuffix }}</span>
          </div>
        </div>
      </div>

      <div class="form-item-group">
        <div class="label-row-check">
          <div
            class="custom-check-box"
            :class="{
              checked: s1_rb_enable,
              'disabled-mode': isS1ReboundBlocked,
            }"
            @click="!isS1ReboundBlocked && (s1_rb_enable = !s1_rb_enable)"
          ></div>
          <span
            class="check-label"
            @click="!isS1ReboundBlocked && (s1_rb_enable = !s1_rb_enable)"
            :class="{ 'disabled-mode': isS1ReboundBlocked }"
            >{{ s1_labels.rebound }}</span
          >
        </div>
        <div class="split-inputs-row">
          <div
            class="input-wrapper suffix-input flex-3"
            :class="{ 'disabled-mode': !s1_rb_enable }"
          >
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="s1_rb_ratio"
              class="no-border"
              :placeholder="reboundRatioPlaceholder"
              :disabled="!s1_rb_enable"
            />
            <span class="suffix">%</span>
          </div>
          <div
            class="input-wrapper suffix-input flex-5"
            :class="{ 'disabled-mode': !s1_rb_enable }"
          >
            <OkxMarginModeButton />
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="s1_rb_amount"
              class="no-border"
              :placeholder="s1_rb_amount ? '' : s1_rb_hint || baseAmountPlaceholder"
              :disabled="!s1_rb_enable"
              @keydown.tab.exact="wickFillHint('s1')"
            />
            <span class="suffix">{{ amountSuffix }}</span>
          </div>
        </div>
      </div>

      <!--  装饰元素 -->
      <div class="dashed-outline"></div>
      <div class="center-arrow">→</div>
    </div>

    <!-- Row 4 -->
    <div class="form-row order-entry-aligned-row relative-row">
      <div class="form-item-group">
        <div class="label-row-check">
          <div
            class="custom-check-box"
            :class="{
              checked: s2_enable,
              'disabled-mode': isS2MainBlocked,
            }"
            @click="!isS2MainBlocked && (s2_enable = !s2_enable)"
          ></div>
          <span
            class="check-label"
            :class="{ 'disabled-mode': isS2MainBlocked }"
            @click="!isS2MainBlocked && (s2_enable = !s2_enable)"
            >{{ s2_labels.wick }}</span
          >
        </div>
        <div class="split-inputs-row">
          <div
            class="custom-select-wrapper flex-2"
            :class="{ 'disabled-mode': !s2_enable || isPredictionMarket }"
          >
            <CustomSelect
              v-model="s2_rsi_tf"
              :options="rsiTfOptions"
              storage-key="wick_rsi_tf"
              :disabled="!s2_enable || isPredictionMarket"
            />
          </div>

          <div
            v-if="!isS2RsiNone"
            class="input-wrapper prefix-input flex-1"
            :class="{ 'disabled-mode': !s2_enable || isPredictionMarket }"
          >
            <span class="prefix">RSI{{ rsiOperator }}</span>
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="s2_rsi_val"
              @input="wickHandleS2RsiThresholdInput"
              class="no-border"
              :placeholder="$t('strategy.strategy_wick.placeholder.threshold')"
              :disabled="!s2_enable || isPredictionMarket"
            />
          </div>
          <div
            class="input-wrapper suffix-input"
            :class="[
              isS2RsiNone ? 'flex-3' : 'flex-2',
              {
                'disabled-mode': !s2_enable || isLocked('s2_amount'),
                'input-error': isS2AmountExceeded,
              },
            ]"
          >
            <OkxMarginModeButton />
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="s2_amount"
              class="no-border"
              :placeholder="s2AmountPlaceholder"
              :disabled="!s2_enable || isLocked('s2_amount')"
              :max="forcedS2MaxAmount ?? undefined"
              :title="
                forcedS2MaxAmount !== null
                  ? $t('strategy.strategy_wick.text.maximum_available_param0', {
                      p0: forcedS2MaxAmount,
                    })
                  : ''
              "
              @keydown.tab.exact="wickFillMainAmountByTab('S2', $event)"
              :style="
                isLocked('s2_amount') ||
                isScaledWickS2AmountHighlighted
                  ? 'color: var(--accent-gold); font-weight: bold; opacity: 1; -webkit-text-fill-color: var(--accent-gold);'
                  : ''
              "
            />
            <span class="suffix">{{ amountSuffix }}</span>
          </div>
        </div>
      </div>

      <div class="form-item-group">
        <div class="label-row-check">
          <div
            class="custom-check-box"
            :class="{
              checked: s2_rb_enable,
              'disabled-mode': isS2ReboundBlocked,
            }"
            @click="!isS2ReboundBlocked && (s2_rb_enable = !s2_rb_enable)"
          ></div>
          <span
            class="check-label"
            @click="!isS2ReboundBlocked && (s2_rb_enable = !s2_rb_enable)"
            :class="{ 'disabled-mode': isS2ReboundBlocked }"
            >{{ s2_labels.rebound }}</span
          >
        </div>
        <div class="split-inputs-row">
          <div
            class="input-wrapper suffix-input flex-3"
            :class="{ 'disabled-mode': !s2_rb_enable }"
          >
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="s2_rb_ratio"
              class="no-border"
              :placeholder="reboundRatioPlaceholder"
              :disabled="!s2_rb_enable"
            />
            <span class="suffix">%</span>
          </div>
          <div
            class="input-wrapper suffix-input flex-5"
            :class="{ 'disabled-mode': !s2_rb_enable }"
          >
            <OkxMarginModeButton />
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="s2_rb_amount"
              class="no-border"
              :placeholder="s2_rb_amount ? '' : s2_rb_hint || baseAmountPlaceholder"
              :disabled="!s2_rb_enable"
              @keydown.tab.exact="wickFillHint('s2')"
            />
            <span class="suffix">{{ amountSuffix }}</span>
          </div>
        </div>
      </div>

      <!--  装饰元素 -->
      <div class="dashed-outline"></div>
      <div class="center-arrow">→</div>
    </div>

    <!-- Row 5-7: 合并布局 -->
    <div class="merged-layout-container">
      <div class="left-stack">
        <!-- 修改开始：游动频率拆分为分/秒 -->
        <div class="form-item-group full-width-item">
          <label>{{
            $t('strategy.strategy_wick.text.variation_ratio_requirements_optional')
          }}</label>
          <div class="split-inputs-row price-requirement-row">
            <div class="wick-price-basis-wrap flex-1">
              <FloatingTooltip
                placement="bottom"
                align="start"
                tooltip-class="dense-floating-tooltip wick-price-basis-floating-tooltip"
              >
                <button
                  class="condition-btn wick-price-basis-btn"
                  @click="wickTogglePriceReqBasis"
                  :disabled="isLocked('priceReqCondition')"
                  :class="lockClass('priceReqCondition')"
                >
                  {{ wickPriceReqBasisShortLabel }}
                </button>
                <template #content>
                  <div class="tt-desc">
                    {{ wickPriceReqBasisTooltipDesc }}
                  </div>
                </template>
              </FloatingTooltip>
            </div>
            <div class="trigger-inputs price-requirement-check-wrap flex-3">
              <button
                class="condition-btn"
                @click="wickTogglePriceReqCondition"
                :disabled="isLocked('priceReqCondition')"
                :class="lockClass('priceReqCondition')"
              >
                {{ priceReqCondition === '>=' ? '≥' : '≤' }}
              </button>
              <div
                class="input-wrapper compact-wrapper"
                :class="[
                  lockClass('priceReqValue'),
                  { 'pm-cents-input-wrapper': isPredictionMarket },
                ]"
              >
                <input autocomplete="off"
                  v-number-input
                  :min="isPredictionMarket ? undefined : 0"
                  :type="isPredictionMarket ? 'text' : 'number'"
                  :inputmode="isPredictionMarket ? 'decimal' : undefined"
                  :value="priceReqValue"
                  @input="
                    isPredictionMarket
                      ? wickHandlePriceReqValueInput($event)
                      : (priceReqValue = $event.target.value)
                  "
                  @blur="wickNormalizePriceReqValueBlur"
                  class="no-border real-input"
                  :placeholder="$t('strategy.strategy_wick.placeholder.leave_blank_no_requirement')"
                  :disabled="isLocked('priceReqValue')"
                />
                <span v-if="isPredictionMarket" class="suffix pm-cents-suffix-inline">
                  {{ getPmCentSymbol() }}
                </span>
              </div>
            </div>
          </div>
        </div>
        <!-- 修改结束 -->

        <!-- 原 Row 5 (现在移到中间) -->
        <div class="form-item-group full-width-item wick-stack-item-spaced">
          <label>{{ $t('strategy.strategy_wick.text.pin_offset_distance') }}</label>
          <div class="split-inputs-row wick-offset-row">
            <button
              class="condition-btn wick-offset-mode-btn flex-1"
              @click="wickToggleOffsetMode"
              :disabled="isLocked('offsetPct')"
              :class="lockClass('offsetPct')"
            >
              {{ wickOffsetModeLabel }}
            </button>
            <div class="input-wrapper suffix-input flex-1 wick-offset-input" :class="lockClass('offsetPct')">
              <input autocomplete="off"
                v-number-input
                min="0"
                type="number"
                v-model="wickOffsetInputValue"
                class="no-border"
                step="0.1"
                :disabled="isLocked('offsetPct')"
                :style="
                  mode === 'EMBEDDED' && isScaledWickOffsetHighlighted
                    ? 'color: var(--accent-gold); font-weight: bold;'
                    : ''
                "
              />
              <span class="suffix">{{ wickOffsetSuffix }}</span>
            </div>
          </div>
        </div>

        <!-- Row 7 (保持在最下面) -->
        <div class="form-item-group full-width-item wick-stack-item-spaced">
          <label>{{ $t('strategy.strategy_wick.text.swimming_frequency') }}</label>
          <div class="split-inputs-row wick-frequency-row">
            <!-- 分钟 -->
            <div
              class="input-wrapper suffix-input flex-1"
              :class="[lockClass('frequency'), { 'input-error': isFrequencyInvalid }]"
            >
              <input autocomplete="off"
                v-number-input
                type="number"
                v-model="freqMinutes"
                @input="wickUpdateFreqFromParts"
                class="no-border"
                placeholder="0"
                min="0"
                :disabled="isLocked('frequency')"
              />
              <span class="suffix">{{ $t('strategy.strategy_wick.text.point') }}</span>
            </div>
            <!-- 秒 -->
            <div
              class="input-wrapper suffix-input flex-1"
              :class="[lockClass('frequency'), { 'input-error': isFrequencyInvalid }]"
            >
              <input autocomplete="off"
                v-number-input
                type="number"
                v-model="freqSeconds"
                @input="wickUpdateFreqFromParts"
                class="no-border"
                step="0.1"
                min="0"
                placeholder="0"
                :disabled="isLocked('frequency')"
              />
              <span class="suffix">{{ $t('strategy.strategy_wick.text.second') }}</span>
            </div>
          </div>
          <div v-if="isFrequencyInvalid" class="error-tooltip">
            {{ $t('strategy.strategy_wick.text.total_duration_1s') }}
          </div>
        </div>

        <div class="form-item-group full-width-item wick-stack-item-spaced">
          <label>{{ $t('strategy.strategy_chase.text.market_type') }}</label>
          <div class="segmented-control market-type-control" :class="lockClass('marketType')">
            <input autocomplete="off"
              type="radio"
              id="wick_mt_futures"
              value="FUTURES"
              :checked="normalizedMarketType === 'FUTURES'"
              @change="update('marketType', 'FUTURES')"
              :disabled="isLocked('marketType')"
            />
            <label for="wick_mt_futures">{{ $t('strategy.strategy_chase.text.futures') }}</label>
            <input autocomplete="off"
              type="radio"
              id="wick_mt_spot"
              value="SPOT"
              :checked="normalizedMarketType === 'SPOT'"
              @change="update('marketType', 'SPOT')"
              :disabled="isLocked('marketType')"
            />
            <label for="wick_mt_spot">{{ $t('strategy.strategy_chase.text.spot_goods') }}</label>
            <template v-if="predictionMarketEnabled">
              <input autocomplete="off"
                type="radio"
                id="wick_mt_pm"
                value="PM"
                :checked="isPredictionMarket"
                @change="update('marketType', 'PM')"
                :disabled="isLocked('marketType')"
              />
              <label for="wick_mt_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
            </template>
          </div>
        </div>
      </div>

      <div class="right-stack">
        <div class="desc-box-combined simple-scrollbar" tabindex="0">
          <div
            class="desc-content"
            v-html="
              dynamicDescription ||
              $t('strategy.strategy_wick.text.check_steps_left_see_policy_logic')
            "
          ></div>
        </div>
        <GuardedActionButton
          :button-class="['action-btn', 'btn-purple']"
          :disabled="wickGuardedSubmitDisabled"
          :disabled-reason="wickSubmitBlockedReason"
          @click="wickHandleSubmit"
        >
          {{
            effectiveHyperliquidSubmitBlocked
              ? $t('ui.app.text.hyperliquid_trade_pair_confirm_first')
              : mode === 'EMBEDDED'
              ? $t('strategy.strategy_wick.text.confirm_configuration')
              : isSubmitting
                ? '...'
                : $t('strategy.strategy_wick.text.start_pin_connection')
          }}
        </GuardedActionButton>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/predictionMarket/pm-strategy.css"></style>
<style scoped>
:global(body .floating-tooltip.wick-price-basis-floating-tooltip) {
  min-width: min(240px, calc(100vw - 16px));
  max-width: min(300px, calc(100vw - 16px));
}

.strategy-wrapper {
  display: flex;
  flex-direction: column;
  position: relative;
}
.form-row {
  display: flex;
  gap: 20px;
  align-items: flex-end;
  margin-bottom: 10px;
}
.form-item-group {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  position: relative;
}
.form-item-group label {
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 6px;
  white-space: nowrap;
}
.wick-order-mode-label-row {
  height: 17px;
  margin-bottom: 6px;
}
.wick-order-mode-label-row > label {
  line-height: 17px;
  margin-bottom: 0;
}
/* 输入框通用 */
.input-wrapper {
  height: 40px;
  box-sizing: border-box;
}

.label-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
  position: relative;
  height: 17px;
}
.trigger-inputs {
  display: flex;
  gap: 8px;
  width: 100%;
}

.compact-wrapper {
  height: 40px;
  flex: 1;
  min-width: 0;
}
.smart-input-wrapper {
  position: relative;
}
.split-labels-row {
  display: flex;
  gap: 8px;
  width: 100%;
  margin-bottom: 4px;
  align-items: center;
  height: 17px;
}
.split-labels-row label {
  margin-bottom: 0;
  line-height: 17px;
}
.wick-pm-split-labels {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  column-gap: 8px;
}
.split-inputs-row.wick-pm-split-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  column-gap: 8px;
}
.wick-pm-split-labels > label,
.wick-pm-split-row > .segmented-control {
  min-width: 0;
}
.wick-pm-split-row > .segmented-control {
  width: 100%;
}
.pm-outcome-control label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding-left: 6px;
  padding-right: 6px;
}
.pm-outcome-control input[value='YES']:checked + label {
  background-color: var(--accent-blue-base) !important;
  color: #fff !important;
  box-shadow: none;
}
.pm-outcome-control input[value='NO']:checked + label {
  background-color: var(--accent-orange-base) !important;
  color: #fff !important;
  box-shadow: none;
}
.scenario-control {
  min-width: 0;
}
.scenario-control > label {
  min-width: 0;
  white-space: normal;
  overflow-wrap: anywhere;
  text-align: center;
  line-height: 1.2;
}
.scenario-control input[value='DIP']:checked + label {
  background-color: var(--accent-green) !important;
  color: white !important;
  box-shadow: none;
}
.scenario-control input[value='PUMP']:checked + label {
  background-color: var(--accent-red) !important;
  color: white !important;
  box-shadow: none;
}

/* === Split Inputs (Row 3/4) === */
.split-inputs-row {
  display: flex;
  gap: 5px;
  width: 100%;
}
.split-inputs-row.wick-offset-row {
  gap: 8px;
}
.split-inputs-row.wick-frequency-row {
  gap: 8px;
}
.price-requirement-row {
  gap: 8px;
}
.price-requirement-check-wrap {
  min-width: 0;
}
.wick-price-basis-wrap {
  position: relative;
  min-width: 0;
}
.wick-price-basis-wrap :deep(.floating-tooltip-trigger) {
  display: flex;
  width: 100%;
  height: 100%;
}
.wick-price-basis-btn {
  width: 100%;
  min-width: 0;
  padding: 0 8px;
  white-space: nowrap;
  font-size: 12px;
  font-weight: 400;
  padding-bottom: 0;
}
.flex-1 {
  flex: 1;
  min-width: 0;
}
.flex-2 {
  flex: 2;
  min-width: 0;
}
.flex-3 {
  flex: 3;
  min-width: 0;
}
.flex-4 {
  flex: 4;
  min-width: 0;
}
.flex-5 {
  flex: 5;
  min-width: 0;
}

.input-wrapper input {
  font-size: 12px;
  padding: 0 8px;
}
/*  前缀输入框样式 */
.prefix-input {
  padding-left: 8px;
}
.prefix-input .prefix {
  color: var(--text-secondary);
  font-size: 10px;
  font-weight: normal;
  margin-right: 5px;
  margin-left: -3px;
  flex-shrink: 0;
  white-space: nowrap;
  user-select: none;
}
.prefix-input input {
  padding-left: 0;
  text-align: left;
}
/*  居中对齐 */
.center-text {
  text-align: center;
}

/*  禁用样式 - 精准背景覆盖 */
.disabled-mode {
  opacity: 0.5;
}
.disabled-mode .input-wrapper,
.disabled-mode .custom-select-trigger {
  background-color: var(--bg-segment) !important; /* 统一使用标准的禁用灰色 */
  border-color: var(--border-color) !important;
}

/* === 底部合并布局容器 === */
.merged-layout-container {
  --wick-submit-button-y-offset: 0px;
  display: flex;
  gap: 20px;
  align-items: stretch;
  margin-bottom: 10px;
}
.left-stack {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.right-stack {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  align-self: stretch;
}

/* 强制让左侧输入框占满 */
.full-width-item {
  width: 100%;
  margin-bottom: 0;
}
.wick-stack-item-spaced {
  margin-top: 20px;
}

/* 连体说明框 */
.desc-box-combined {
  background: var(--bg-segment);
  border: 1px solid var(--border-color);
  border-radius: 4px;
  padding: 14px 12px;
  margin-bottom: 0;
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  margin-top: 0;
  min-height: 0;
  height: auto;
  flex: 1 1 auto;
  overflow: hidden;
  /*  支持滚动 */
  overflow-y: auto;
}
/* 文本样式优化 */
.desc-content {
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.6;
  text-align: left;
  /*  数码字体 */
  font-family: 'JetBrains Mono', Consolas, monospace;
}

/* 按钮 */
.action-btn {
  width: 100%;
  height: 40px;
  background-color: var(--accent-green);
  color: white;
  border: none;
  border-radius: 4px;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.2s;
  margin-top: 19px;
  transform: translateY(var(--wick-submit-button-y-offset));
}
.action-btn:hover {
  filter: brightness(1.1);
}
.action-btn:disabled {
  background-color: var(--bg-segment);
  color: var(--text-secondary);
  cursor: not-allowed;
}

.wick-offset-mode-btn {
  flex: 1 1 0;
  width: auto !important;
  min-width: 0;
  font-size: 12px;
  font-weight: 400;
  padding-bottom: 0;
}
.wick-offset-mode-btn:hover {
  color: var(--accent-gold);
}
.wick-offset-input {
  flex: 1 1 0;
  width: auto !important;
  min-width: 0;
}

.input-error {
  border-color: var(--accent-red);
}
.error-tooltip {
  color: var(--accent-red);
  font-size: 10px;
  margin-top: 4px;
  position: absolute;
  bottom: -16px;
}

/* 覆盖 CustomSelect 高度 */
:deep(.custom-select-wrapper) {
  height: 40px;
}
:deep(.custom-select-trigger) {
  padding: 0 4px;
  font-size: 11px;
  background-color: var(--bg-card);

  justify-content: flex-start !important;
  padding-left: 14px !important;
}

/*  修复 CustomSelect 小星星无法显示的问题 */
:deep(.set-default-btn) {
  right: 2px !important; /* 强制靠右 */
  position: relative !important;
  z-index: 10;
}
:deep(.custom-select-trigger .arrow) {
  margin-left: auto !important; /* Flex布局下自动推到最右 */
  margin-right: 6px !important; /* 距离右边界保留一点空隙 */
}
@media (max-width: 520px) {
  :deep(.custom-select-trigger) {
    padding-left: 2px !important;
    padding-right: 1px !important;
  }
  :deep(.trigger-text) {
    flex: 1;
    min-width: 0;
  }
  :deep(.custom-select-trigger .arrow) {
    width: 8px;
    height: 8px;
    margin-right: 0 !important;
  }
}
/*  中间箭头 */
.center-arrow {
  position: absolute;
  grid-row: 2;
  top: 20px;
  left: 270px;
  transform: translate(-50%, -50%);
  color: var(--text-tertiary);
  font-family: monospace; /* 或使用 SVG */
  font-size: 16px;
  font-weight: bold;
  opacity: 1;
  z-index: 1; /* 在虚线框之上 */
  padding: 0 4px;
}

/* === 禁用状态增强 (与全局 disabled-mode 规则配合) === */
/* 仅保留必要的 scoped 规则，确保 cursor 生效 */
.custom-check-box.disabled-mode,
.check-label.disabled-mode,
.disabled-mode input,
input:disabled {
  cursor: not-allowed !important;
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
<style scoped src="@/assets/styles/order-entry-checkbox.css"></style>
