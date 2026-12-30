<!-- src/components/strategies/StrategyBreakEven.vue -->
<script setup>
import SpotSellAccountHint from '@/components/shared/SpotSellAccountHint.vue'
import GetPositionDataButton, { handlePositionDataAmountTab } from '@/components/strategies/shared/GetPositionDataButton.vue'
import InstantOrderAction from '@/components/shared/InstantOrderAction.vue'
import { useInstantOrder } from '@/components/strategies/composables/useInstantOrder'
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { tGlobal } from '@/i18n'
import { ref, watch, computed, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { useHyperliquidTradePairSubmitBlocked } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { useFeeRateSettingsState } from '@/composables/settings/useFeeRateSettings'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import {
  alertSubmitBlockReason,
  isSubmitFiniteNumber,
  isSubmitPositiveNumber,
  resolveFirstSubmitBlockReason,
} from '@/utils/submitValidation'
import {
  flushAllDeferredStorageWrites,
  scheduleDeferredStorageWrite,
} from '@/utils/deferredStorage'
import {
  buildPmIdentifierSubmitFields,
  buildPmPriceSuffixParts,
  findPmPositionRow,
  getPmCentSymbol,
  applyPmIdentifierPreset,
  formatPmPriceText,
  loadPmRuntimeSummary,
  refreshPmTokenPositionShares,
  normalizePmCentsBlurText,
  normalizePmCentsInputText,
  normalizePmSharesText,
  parsePmCentsNumber,
  resolvePmProviderAccountMismatchReason,
  isPredictionMarketMarketType,
  usePredictionMarketIdentifierState,
  usePredictionMarketReferencePrice,
} from '@/components/strategies/predictionMarket/pmShared'

const props = defineProps({
  symbol: { type: String, default: '' },
  suggestedSymbol: { type: String, default: '' },
  quoteCurrency: { type: String, default: '' },
  selectedAccount: { type: String, default: '' },
  marketType: { type: String, default: 'FUTURES' },

  // 持仓数据
  positionLongEntry: { type: [Number, String], default: 0 },
  positionShortEntry: { type: [Number, String], default: 0 },
  positionEntryPrice: { type: [Number, String], default: 0 },
  positionLongAmt: { type: [Number, String], default: 0 },
  positionShortAmt: { type: [Number, String], default: 0 },
  maxPosition: { type: [Number, String], default: 0 },
  amountPlaceholder: { type: [Number, String], default: null },

  isSubmitting: Boolean,
  isFetchingPos: Boolean,

  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  lockedFields: { type: Array, default: () => [] },
  overrideEntryPrice: { type: [Number, String], default: 0 },

  //  核心业务字段 (父组件控制)
  closeSide: { type: String, default: 'LONG' },
  executionType: { type: String, default: 'MARKET_MONITOR' },
  pmPriceType: { type: String, default: 'LAST' },
  triggerType: { type: String, default: 'ROI' },
  triggerRoi: { type: [Number, String], default: 2.0 },
  premiumType: { type: String, default: 'SMART' },
  premiumRate: { type: [Number, String], default: 0.05 },
  amountType: { type: String, default: 'COIN' },
  amount: { type: [Number, String], default: '' },
  spotCostPrice: { type: [Number, String], default: '' },
  submitBlockedReason: { type: String, default: '' },
})

const emit = defineEmits([
  'update:symbol',
  'update:quoteCurrency',
  'update:marketType',
  'update:closeSide',
  'update:executionType',
  'update:pmPriceType',
  'update:triggerType',
  'update:triggerRoi',
  'update:premiumType',
  'update:premiumRate',
  'update:amountType',
  'update:amount',
  'update:spotCostPrice',
  'handleTabComplete',
  'toggleQuote',
  'submitTask',
  'refreshPosition',
])
const { t: tBreakEven } = useI18n({ useScope: 'global' })
const breakEvenPresetHasAny = (keys = []) => {
  const source = props.presetParams
  if (!source || typeof source !== 'object') return false
  const nested = source.params && typeof source.params === 'object' ? source.params : null
  return keys.some(
    (key) =>
      Object.prototype.hasOwnProperty.call(source, key) ||
      (nested && Object.prototype.hasOwnProperty.call(nested, key)),
  )
}

const { isLocked, lockClass } = useLockControl(props)
const hyperliquidSubmitBlocked = useHyperliquidTradePairSubmitBlocked()
const { feeRateSnapshot, resolveFeeRatePercent } = useFeeRateSettingsState()
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const selectedExchangeId = computed(() => {
  const raw = String(props.selectedAccount || '')
  return raw.split('/')[0]?.trim().toLowerCase() || ''
})
const pmSelectedAccountName = computed(() => String(props.selectedAccount || '').split('/')[1] || '')
const normalizeBreakEvenPmPriceType = (rawType) =>
  String(rawType || '').trim().toUpperCase() === 'MID' ? 'MID' : 'LAST'
const normalizedPmBreakEvenPriceType = computed(() => normalizeBreakEvenPmPriceType(props.pmPriceType))
const pmForm = ref({
  identifierMode: 'URL',
  eventIdentifier: '',
  outcomeSide: '',
  triggerPrice: '',
})
const pmPositionRow = ref(null)
const pmPositionLoading = ref(false)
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
const {
  referencePriceText: pmReferencePriceText,
  priceLoading: pmPriceLoading,
  stopPricePolling: pmStopPricePolling,
  refreshPrice: pmRefreshPriceCore,
} = usePredictionMarketReferencePrice({
  selectedAccountRef: computed(() => props.selectedAccount),
  accountNameRef: pmSelectedAccountName,
  tokenIdRef: pmExecutionTokenId,
  priceTypeRef: normalizedPmBreakEvenPriceType,
  scene: 'PM_BREAK_EVEN_PRICE_PREVIEW',
  contextLabel: tGlobal('ui.app.text.prediction_markets_break_even_context_label'),
})
const breakEvenPmProviderAccountMismatchReason = computed(() =>
  isPredictionMarket.value
    ? resolvePmProviderAccountMismatchReason({
        form: pmForm.value,
        selectedOption: pmSelectedOption.value,
        selectedAccount: props.selectedAccount,
      })
    : '',
)

// 辅助函数：简化 emit
const update = (key, val) => emit(`update:${key}`, val)

const executionOptions = [
  { value: 'LIMIT_EXCHANGE_PO', label: tGlobal('strategy.strategy_break_even.label.exchange_limit_loss_po') },
  { value: 'MARKET_MONITOR', label: tGlobal('strategy.strategy_break_even.label.local_monitoring_tracking_market_price_stop_loss') },
  { value: 'CHASE_MONITOR', label: tGlobal('strategy.strategy_break_even.label.local_monitoring_tracking_orders_stopping_losses') },
  { value: 'MARKET_EXCHANGE_MARK', label: tGlobal('strategy.strategy_break_even.label.exchange_direct_market_price_loss_mark') },
  { value: 'MARKET_EXCHANGE', label: tGlobal('strategy.strategy_break_even.label.exchange_direct_market_price_loss') },
  { value: 'MARKET_NORMAL', label: tGlobal('strategy.strategy_break_even.label.local_monitoring_ordinary_market_price_stop_loss') },
  { value: 'CHASE_NORMAL', label: tGlobal('strategy.strategy_break_even.label.local_monitoring_ordinary_order_chasing_stop_loss') },
]

const BREAK_EVEN_EXECUTION_TYPE_MARKET_MONITOR = 'MARKET_MONITOR'
const BREAK_EVEN_EXECUTION_TYPE_CHASE_MONITOR = 'CHASE_MONITOR'
const BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE = 'MARKET_EXCHANGE'
const BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE_MARK = 'MARKET_EXCHANGE_MARK'
const BREAK_EVEN_EXECUTION_TYPE_MARKET_NORMAL = 'MARKET_NORMAL'
const BREAK_EVEN_EXECUTION_TYPE_LIMIT_EXCHANGE_PO = 'LIMIT_EXCHANGE_PO'
const BREAK_EVEN_EXECUTION_TYPE_CHASE_NORMAL = 'CHASE_NORMAL'
const BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_NORMAL_LAST = 'PM_MARKET_NORMAL_LAST'
const BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_NORMAL_MID = 'PM_MARKET_NORMAL_MID'
const BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_MONITOR_LAST = 'PM_MARKET_MONITOR_LAST'
const BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_MONITOR_MID = 'PM_MARKET_MONITOR_MID'
const BREAK_EVEN_PM_EXECUTION_STORAGE_KEY = 'be_pm_exec_price_basis'

const BREAK_EVEN_TRIGGER_TYPE_ROI = 'ROI'
const BREAK_EVEN_TRIGGER_TYPE_IMMEDIATE = 'IMMEDIATE'
const BREAK_EVEN_TRIGGER_TYPE_RECOVERY_CLOSE = 'RECOVERY_CLOSE'

const BREAK_EVEN_TRIGGER_TYPE_OPTIONS = [
  {
    value: BREAK_EVEN_TRIGGER_TYPE_ROI,
    label: tGlobal('strategy.strategy_break_even.text.price_better_cost'),
  },
  {
    value: BREAK_EVEN_TRIGGER_TYPE_IMMEDIATE,
    label: tGlobal('strategy.strategy_break_even.text.place_order_immediately'),
  },
  {
    value: BREAK_EVEN_TRIGGER_TYPE_RECOVERY_CLOSE,
    label: tGlobal('strategy.strategy_break_even.text.recovery_close'),
  },
]

const BREAK_EVEN_RECOVERY_CLOSE_HIDDEN_EXECUTION_TYPES = new Set([
  BREAK_EVEN_EXECUTION_TYPE_MARKET_MONITOR,
  BREAK_EVEN_EXECUTION_TYPE_CHASE_MONITOR,
])

const normalizeBreakEvenExecutionType = (rawType) => {
  const normalized = String(rawType || '').trim().toUpperCase()
  if (normalized === BREAK_EVEN_EXECUTION_TYPE_LIMIT_EXCHANGE_PO) return BREAK_EVEN_EXECUTION_TYPE_LIMIT_EXCHANGE_PO
  if (normalized === BREAK_EVEN_EXECUTION_TYPE_CHASE_MONITOR) return BREAK_EVEN_EXECUTION_TYPE_CHASE_MONITOR
  if (normalized === BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE) return BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE
  if (normalized === BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE_MARK) return BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE_MARK
  if (normalized === BREAK_EVEN_EXECUTION_TYPE_MARKET_NORMAL) return BREAK_EVEN_EXECUTION_TYPE_MARKET_NORMAL
  if (normalized === BREAK_EVEN_EXECUTION_TYPE_CHASE_NORMAL) return BREAK_EVEN_EXECUTION_TYPE_CHASE_NORMAL
  return BREAK_EVEN_EXECUTION_TYPE_MARKET_MONITOR
}

const pmExecutionSelectionConfig = {
  LIMIT_EXCHANGE_PO: {
    executionType: BREAK_EVEN_EXECUTION_TYPE_LIMIT_EXCHANGE_PO,
    priceType: 'LAST',
    executionLabelKey: 'strategy.strategy_break_even.label.exchange_limit_loss_po',
  },
  [BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_NORMAL_LAST]: {
    executionType: BREAK_EVEN_EXECUTION_TYPE_MARKET_NORMAL,
    priceType: 'LAST',
    executionLabelKey: 'strategy.strategy_break_even.label.local_monitoring_ordinary_market_price_stop_loss',
    priceLabelKey: 'ui.app.text.prediction_markets_last_trade_label',
  },
  [BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_NORMAL_MID]: {
    executionType: BREAK_EVEN_EXECUTION_TYPE_MARKET_NORMAL,
    priceType: 'MID',
    executionLabelKey: 'strategy.strategy_break_even.label.local_monitoring_ordinary_market_price_stop_loss',
    priceLabelKey: 'ui.app.text.prediction_markets_midpoint_label',
  },
  [BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_MONITOR_LAST]: {
    executionType: BREAK_EVEN_EXECUTION_TYPE_MARKET_MONITOR,
    priceType: 'LAST',
    executionLabelKey: 'strategy.strategy_break_even.label.local_monitoring_tracking_market_price_stop_loss',
    priceLabelKey: 'ui.app.text.prediction_markets_last_trade_label',
  },
  [BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_MONITOR_MID]: {
    executionType: BREAK_EVEN_EXECUTION_TYPE_MARKET_MONITOR,
    priceType: 'MID',
    executionLabelKey: 'strategy.strategy_break_even.label.local_monitoring_tracking_market_price_stop_loss',
    priceLabelKey: 'ui.app.text.prediction_markets_midpoint_label',
  },
}

const pmExecutionSelectionOrder = [
  BREAK_EVEN_EXECUTION_TYPE_LIMIT_EXCHANGE_PO,
  BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_NORMAL_LAST,
  BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_NORMAL_MID,
  BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_MONITOR_LAST,
  BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_MONITOR_MID,
]
const pmExecutionSelectionInitialized = ref(false)

const readStoredPmExecutionSelection = () => {
  if (typeof localStorage === 'undefined') return ''
  const saved = String(localStorage.getItem(BREAK_EVEN_PM_EXECUTION_STORAGE_KEY) || '').trim()
  return pmExecutionSelectionConfig[saved] ? saved : ''
}

const hasPmExecutionTypePreset = () => {
  const presetParams = props.presetParams
  if (!presetParams || typeof presetParams !== 'object') return false
  return Boolean(presetParams.executionType || presetParams.execution_type)
}

const hasPmPriceTypePreset = () => {
  const presetParams = props.presetParams
  if (!presetParams || typeof presetParams !== 'object') return false
  return Boolean(
    presetParams.pmPriceType ||
      presetParams.pm_price_type ||
      presetParams.priceType ||
      presetParams.price_type,
  )
}

const resolvePmExecutionSelection = (executionType, priceType) => {
  const normalizedExecutionType = normalizeBreakEvenExecutionType(executionType)
  const normalizedPriceType = normalizeBreakEvenPmPriceType(priceType)
  return (
    pmExecutionSelectionOrder.find((key) => {
      const config = pmExecutionSelectionConfig[key]
      return config.executionType === normalizedExecutionType && (!config.priceLabelKey || config.priceType === normalizedPriceType)
    }) || BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_NORMAL_LAST
  )
}

const isBreakEvenPredictionMarketType = () => isPredictionMarketMarketType(props.marketType)

const isBreakEvenExecutionTypeAllowed = (rawExecutionType) => {
  const executionType = normalizeBreakEvenExecutionType(rawExecutionType)
  const currentTriggerType = String(props.triggerType || '').trim().toUpperCase()
  const isPredictionMarketType = isBreakEvenPredictionMarketType()
  if (executionType === BREAK_EVEN_EXECUTION_TYPE_LIMIT_EXCHANGE_PO) {
    return currentTriggerType === BREAK_EVEN_TRIGGER_TYPE_RECOVERY_CLOSE
  }
  if (executionType === BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE_MARK && String(props.marketType || '').trim().toUpperCase() !== 'FUTURES') {
    return false
  }
  if (selectedExchangeId.value === 'hyperliquid' && executionType === BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE) {
    return false
  }
  if (
    isPredictionMarketType &&
    ![BREAK_EVEN_EXECUTION_TYPE_MARKET_MONITOR, BREAK_EVEN_EXECUTION_TYPE_MARKET_NORMAL].includes(executionType)
  ) {
    return false
  }
  if (
    currentTriggerType === BREAK_EVEN_TRIGGER_TYPE_RECOVERY_CLOSE &&
    BREAK_EVEN_RECOVERY_CLOSE_HIDDEN_EXECUTION_TYPES.has(executionType)
  ) {
    return false
  }
  return true
}

const resolveBreakEvenExecutionFallback = (rawExecutionType) => {
  const currentExecutionType = normalizeBreakEvenExecutionType(rawExecutionType)
  const candidates = []

  if (currentExecutionType === BREAK_EVEN_EXECUTION_TYPE_MARKET_MONITOR) {
    candidates.push(BREAK_EVEN_EXECUTION_TYPE_MARKET_NORMAL)
  }
  if (currentExecutionType === BREAK_EVEN_EXECUTION_TYPE_CHASE_MONITOR) {
    candidates.push(BREAK_EVEN_EXECUTION_TYPE_CHASE_NORMAL)
  }
  if (currentExecutionType === BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE_MARK) {
    candidates.push(BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE)
  }
  if (currentExecutionType === BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE) {
    candidates.push(BREAK_EVEN_EXECUTION_TYPE_MARKET_NORMAL)
  }

  candidates.push(
    BREAK_EVEN_EXECUTION_TYPE_MARKET_NORMAL,
    BREAK_EVEN_EXECUTION_TYPE_CHASE_NORMAL,
    BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE,
    BREAK_EVEN_EXECUTION_TYPE_MARKET_MONITOR,
    BREAK_EVEN_EXECUTION_TYPE_CHASE_MONITOR,
  )

  return candidates.find((candidate) => isBreakEvenExecutionTypeAllowed(candidate)) || currentExecutionType
}

const filteredExecutionOptions = computed(() =>
  executionOptions.filter((option) => isBreakEvenExecutionTypeAllowed(option.value)),
)

const resolveBreakEvenPmExecutionLabel = (config) => {
  const executionLabel = tBreakEven(config.executionLabelKey)
  if (!config.priceLabelKey) return executionLabel
  const priceLabel = tBreakEven(config.priceLabelKey)
  const templateKey = 'strategy.strategy_break_even.label.execution_price_basis_param0_param1'
  const label = tBreakEven(templateKey, {
    p0: executionLabel,
    p1: priceLabel,
  })
  return label === templateKey ? `${executionLabel} (${priceLabel})` : label
}

const filteredPmExecutionOptions = computed(() =>
  pmExecutionSelectionOrder
    .map((value) => {
      const config = pmExecutionSelectionConfig[value]
      return {
        value,
        label: resolveBreakEvenPmExecutionLabel(config),
        executionType: config.executionType,
      }
    })
    .filter((option) => isBreakEvenExecutionTypeAllowed(option.executionType)),
)
const pmExecutionSelection = computed(() =>
  resolvePmExecutionSelection(props.executionType, normalizedPmBreakEvenPriceType.value),
)
const updateBreakEvenPmExecutionSelection = (selection) => {
  const config =
    pmExecutionSelectionConfig[selection] ||
    pmExecutionSelectionConfig[BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_NORMAL_LAST]
  update('executionType', config.executionType)
  update('pmPriceType', config.priceType)
}

const BREAK_EVEN_PREMIUM_MODE_SMART = 'SMART'
const BREAK_EVEN_PREMIUM_MODE_MANUAL = 'MANUAL'
const BREAK_EVEN_PREMIUM_MODE_STORAGE_KEY = 'be_premium_mode_select'
const BREAK_EVEN_MANUAL_RATE_STORAGE_KEY = 'be_manual_premium_rate'

const BREAK_EVEN_PREMIUM_OPTIONS = [
  { value: BREAK_EVEN_PREMIUM_MODE_SMART, label: tGlobal('ui.app.text.settings_fee_rate_mode_smart') },
  { value: BREAK_EVEN_PREMIUM_MODE_MANUAL, label: tGlobal('ui.app.text.settings_fee_rate_mode_manual') },
]

const normalizeBreakEvenPremiumMode = (rawMode) =>
  String(rawMode || '').trim().toUpperCase() === BREAK_EVEN_PREMIUM_MODE_MANUAL
    ? BREAK_EVEN_PREMIUM_MODE_MANUAL
    : BREAK_EVEN_PREMIUM_MODE_SMART

const normalizeBreakEvenTriggerType = (rawType) => {
  const normalized = String(rawType || '').trim().toUpperCase()
  if (normalized === BREAK_EVEN_TRIGGER_TYPE_IMMEDIATE) return BREAK_EVEN_TRIGGER_TYPE_IMMEDIATE
  if (normalized === BREAK_EVEN_TRIGGER_TYPE_RECOVERY_CLOSE) return BREAK_EVEN_TRIGGER_TYPE_RECOVERY_CLOSE
  return BREAK_EVEN_TRIGGER_TYPE_ROI
}

const normalizeBreakEvenPmAmountType = (rawType) =>
  String(rawType || '').trim().toUpperCase() === 'U' ? 'U' : 'COIN'

const resolveBreakEvenPmOrderMode = (amountType) =>
  normalizeBreakEvenPmAmountType(amountType) === 'U' ? 'BY_QUOTE' : 'BY_BASE'

const readStoredBreakEvenManualRate = () => {
  const saved = localStorage.getItem(BREAK_EVEN_MANUAL_RATE_STORAGE_KEY)
  const parsed = Number(saved)
  return Number.isFinite(parsed) ? parsed : null
}

const breakEvenUpdateSymbol = (val) => emit('update:symbol', val)
const breakEvenHandleTab = () => emit('handleTabComplete')
const breakEvenToggleQuote = () => emit('toggleQuote')

const breakEvenPremiumFeeSideKey = computed(() =>
  ['CHASE_MONITOR', 'CHASE_NORMAL', 'LIMIT_EXCHANGE_PO'].includes(String(props.executionType || '').trim().toUpperCase())
    ? 'maker'
    : 'taker',
)

const resolvedSmartPremiumRate = computed(() =>
  resolveFeeRatePercent({
    selectedAccount: props.selectedAccount,
    quoteCurrency: props.quoteCurrency,
    marketType: props.marketType,
    sideKey: breakEvenPremiumFeeSideKey.value,
    fallback: props.premiumRate || 0.05,
  }),
)

const isSmartPremiumMode = computed(
  () => normalizeBreakEvenPremiumMode(props.premiumType) === BREAK_EVEN_PREMIUM_MODE_SMART,
)
const effectiveBreakEvenPremiumRate = computed(() =>
  isSmartPremiumMode.value ? resolvedSmartPremiumRate.value : props.premiumRate,
)

const breakEvenSetPremiumMode = (mode) => {
  if (isLocked('premiumType')) return
  const normalizedMode = normalizeBreakEvenPremiumMode(mode)
  update('premiumType', normalizedMode)
  if (normalizedMode === BREAK_EVEN_PREMIUM_MODE_SMART) {
    update('premiumRate', resolvedSmartPremiumRate.value)
    return
  }
  const storedRate = readStoredBreakEvenManualRate()
  if (storedRate !== null) {
    update('premiumRate', storedRate)
  }
}

const breakEvenChangeTriggerRoi = (delta) => {
  if (isLocked('triggerRoi')) return
  let v = parseFloat(props.triggerRoi) || 0
  v += delta
  update('triggerRoi', parseFloat(v.toFixed(2)))
}

// 滑块逻辑
const breakEvenSliderValue = ref(0)
const breakEvenIsSliderDragging = ref(false)
const BE_NODES = [0, 25, 33, 50, 66, 75, 100]

const activePositionMax = computed(() => {
  if (props.marketType === 'SPOT') return parseFloat(props.positionLongAmt) || 0
  if (props.closeSide === 'LONG') return parseFloat(props.positionLongAmt) || 0
  if (props.closeSide === 'SHORT') return parseFloat(props.positionShortAmt) || 0
  return 0
})

const activePositionMaxDisplay = computed(() => {
  if (props.marketType === 'SPOT') return String(props.positionLongAmt || '')
  if (props.closeSide === 'LONG') return String(props.positionLongAmt || '')
  if (props.closeSide === 'SHORT') return String(props.positionShortAmt || '')
  return ''
})

const breakEvenPreferredAmountPlaceholder = computed(() => {
  if (props.amountPlaceholder !== null && props.amountPlaceholder !== undefined) {
    const text = String(props.amountPlaceholder).trim()
    if (text) return text
  }

  if (props.isFetchingPos && (!activePositionMax.value || activePositionMax.value == 0)) {
    return '...'
  }

  return props.amountType === 'COIN' ? activePositionMaxDisplay.value : '0.00'
})

const breakEvenPreferredFillAmount = computed(() => {
  const placeholderNum = Number(props.amountPlaceholder)
  if (Number.isFinite(placeholderNum) && placeholderNum > 0) {
    return String(props.amountPlaceholder).trim()
  }

  if (activePositionMax.value > 0) {
    return String(activePositionMax.value)
  }

  return ''
})

const breakEvenHandleSliderChange = (pct) => {
  if (isLocked('amount')) return
  breakEvenIsSliderDragging.value = true
  if (!activePositionMax.value || parseFloat(activePositionMax.value) <= 0) return

  const total = parseFloat(activePositionMax.value)
  const target = total * (pct / 100)
  let valStr = target.toFixed(6).replace(/\.?0+$/, '')
  update('amount', valStr)

  setTimeout(() => {
    breakEvenIsSliderDragging.value = false
  }, 100)
}

watch(
  () => props.amount,
  (newVal) => {
    if (breakEvenIsSliderDragging.value) return
    if (!activePositionMax.value || parseFloat(activePositionMax.value) <= 0) {
      breakEvenSliderValue.value = 0
      return
    }
    const amt = parseFloat(newVal) || 0
    const max = parseFloat(activePositionMax.value)
    let pct = (amt / max) * 100
    pct = Math.max(0, Math.min(100, pct))

    if (Math.abs(pct - breakEvenSliderValue.value) > 0.01) {
      breakEvenSliderValue.value = pct
    }
  },
)

watch(
  [
    () => props.premiumType,
    () => props.selectedAccount,
    () => props.quoteCurrency,
    () => props.marketType,
    () => props.executionType,
    () => feeRateSnapshot.value?.rows,
  ],
  ([premiumType]) => {
    const normalizedMode = normalizeBreakEvenPremiumMode(premiumType)
    if (premiumType !== normalizedMode) {
      update('premiumType', normalizedMode)
      return
    }
    if (normalizedMode !== BREAK_EVEN_PREMIUM_MODE_SMART) return
    if (String(props.premiumRate) !== String(resolvedSmartPremiumRate.value)) {
      update('premiumRate', resolvedSmartPremiumRate.value)
    }
  },
  { immediate: true },
)

watch(
  () => [selectedExchangeId.value, props.executionType],
  ([exchangeId, executionType]) => {
    if (exchangeId !== 'hyperliquid') return
    if (normalizeBreakEvenExecutionType(executionType) !== BREAK_EVEN_EXECUTION_TYPE_MARKET_EXCHANGE) return
    update('executionType', BREAK_EVEN_EXECUTION_TYPE_MARKET_NORMAL)
  },
  { immediate: true },
)

watch(
  () => [props.executionType, props.triggerType, props.marketType, selectedExchangeId.value],
  ([executionType]) => {
    if (isBreakEvenExecutionTypeAllowed(executionType)) return
    const fallbackExecutionType = resolveBreakEvenExecutionFallback(executionType)
    if (fallbackExecutionType === normalizeBreakEvenExecutionType(executionType)) return
    update('executionType', fallbackExecutionType)
  },
  { immediate: true },
)

const breakEvenLoadingDots = ref('.')
let loadingTimer = null
watch(
  () => props.isFetchingPos,
  (newVal) => {
    if (newVal) {
      if (loadingTimer) clearInterval(loadingTimer)
      let count = 1
      breakEvenLoadingDots.value = '.'
      loadingTimer = setInterval(() => {
        count = (count % 3) + 1
        breakEvenLoadingDots.value = '.'.repeat(count)
      }, 300)
    } else {
      if (loadingTimer) {
        clearInterval(loadingTimer)
        loadingTimer = null
      }
    }
  },
)

onMounted(() => {
  if (loadingTimer) clearInterval(loadingTimer)

  //  恢复用户配置 (触发条件、ROI)
  if (!breakEvenPresetHasAny(['triggerType', 'trigger_type'])) {
    const savedTrigger = localStorage.getItem('be_trigger_type')
    const normalizedSavedTrigger = normalizeBreakEvenTriggerType(savedTrigger)
    if (savedTrigger && normalizedSavedTrigger !== props.triggerType) {
      update('triggerType', normalizedSavedTrigger)
    }
  }

  if (!breakEvenPresetHasAny(['triggerRoi', 'trigger_roi'])) {
    const savedRoi = localStorage.getItem('be_trigger_roi')
    if (savedRoi) update('triggerRoi', parseFloat(savedRoi))
  }

  const savedManualRate = readStoredBreakEvenManualRate()
  if (
    !breakEvenPresetHasAny(['premiumRate', 'premium_rate']) &&
    normalizeBreakEvenPremiumMode(props.premiumType) === BREAK_EVEN_PREMIUM_MODE_MANUAL &&
    savedManualRate !== null
  ) {
    update('premiumRate', savedManualRate)
  }
})

//  监听并通过 localStorage持久化核心参数
watch(
  [
    () => props.triggerType,
    () => props.triggerRoi,
    () => props.premiumType,
    () => props.premiumRate,
  ],
  ([nType, nRoi, nPType, nPRate]) => {
    if (nType) scheduleDeferredStorageWrite('be_trigger_type', nType)
    if (nRoi !== undefined) scheduleDeferredStorageWrite('be_trigger_roi', nRoi)
    if (
      normalizeBreakEvenPremiumMode(nPType) === BREAK_EVEN_PREMIUM_MODE_MANUAL &&
      nPRate !== undefined &&
      nPRate !== ''
    ) {
      const val = parseFloat(nPRate)
      if (Number.isFinite(val)) {
        scheduleDeferredStorageWrite(BREAK_EVEN_MANUAL_RATE_STORAGE_KEY, val)
      }
    }
  },
)

onUnmounted(() => {
  flushAllDeferredStorageWrites()
  if (loadingTimer) clearInterval(loadingTimer)
})

watch(
  () => props.marketType,
  (nextMarketType) => {
    if (String(nextMarketType || '').trim().toUpperCase() !== 'SPOT') return
    if (props.closeSide === 'LONG') return
    update('closeSide', 'LONG')
  },
  { immediate: true },
)

watch(
  () => [predictionMarketEnabled.value, props.marketType],
  ([enabled, marketType]) => {
    if (enabled) return
    if (String(marketType || '').trim().toUpperCase() !== 'PM') return
    update('marketType', 'FUTURES')
  },
  { immediate: true },
)

const isSpotMarket = computed(() => String(props.marketType || '').trim().toUpperCase() === 'SPOT')
const pmIdentifierHeadingText = computed(
  () => pmParsedTitle.value || tGlobal('ui.app.text.prediction_markets_identifier_label'),
)
const pmIdentifierPlaceholder = computed(() =>
  tGlobal('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id'),
)

watch(
  () => props.presetParams,
  (newVal) => {
    applyPmIdentifierPreset({
      presetParams: newVal,
      formRef: pmForm,
      selectedOptionRef: pmSelectedOption,
      parsedTitleRef: pmParsedTitle,
    })
    if (newVal?.triggerPrice !== undefined && newVal?.triggerPrice !== null) {
      pmForm.value.triggerPrice = formatPmPriceText(newVal.triggerPrice)
    }
  },
  { immediate: true, deep: true },
)
const pmTriggerActivationPriceDisplay = computed(() => {
  const triggerPriceNumber = parsePmCentsNumber(pmForm.value.triggerPrice, {
    allowZero: true,
    allowHundred: true,
  })
  if (triggerPriceNumber !== null) {
    return buildPmPriceSuffixParts(triggerPriceNumber / 100)
  }
  return buildPmPriceSuffixParts(pmReferencePriceText.value)
})
const pmBreakEvenBottomPriceDisplay = computed(() => {
  const avgPrice = Number(pmPositionRow.value?.avgPrice)
  if (!Number.isFinite(avgPrice) || avgPrice < 0) return { amount: '--', suffix: '' }
  const premiumRate = Number(effectiveBreakEvenPremiumRate.value)
  const normalizedPremiumRate = Number.isFinite(premiumRate) && premiumRate > 0 ? premiumRate : 0
  return buildPmPriceSuffixParts(avgPrice * (1 + normalizedPremiumRate / 100))
})
const pmAmountPlaceholder = computed(() =>
  pmPositionRow.value?.shares > 0 ? normalizePmSharesText(pmPositionRow.value.shares) : '0.1',
)
const pmPositionSharesValue = computed(() => {
  const shares = Number(pmPositionRow.value?.shares)
  return Number.isFinite(shares) && shares > 0 ? shares : 0
})
const showPmBreakEvenAmountTools = computed(
  () =>
    isPredictionMarket.value &&
    String(props.closeSide || '').trim().toUpperCase() === 'LONG' &&
    String(props.amountType || '').trim().toUpperCase() === 'COIN',
)
const breakEvenFillPmMaxShares = () => {
  if (!showPmBreakEvenAmountTools.value) return
  update('amount', normalizePmSharesText(pmPositionSharesValue.value))
}
const breakEvenAmountPlaceholder = computed(() => {
  if (!isPredictionMarket.value) return breakEvenPreferredAmountPlaceholder.value
  if (showPmBreakEvenAmountTools.value) {
    if (pmPositionLoading.value && pmExecutionTokenId.value) return '...'
    if (pmExecutionTokenId.value) return normalizePmSharesText(pmPositionSharesValue.value)
  }
  return props.amountType === 'COIN'
    ? tGlobal('ui.app.text.prediction_markets_amount_shares_placeholder')
    : tGlobal('ui.app.text.prediction_markets_amount_placeholder')
})
const breakEvenAmountLabel = computed(() => {
  if (isPredictionMarket.value) {
    return props.amountType === 'COIN'
      ? tGlobal('ui.app.text.prediction_markets_amount_shares_label')
      : tGlobal('ui.app.text.prediction_markets_amount_label')
  }
  return props.amountType === 'COIN'
    ? tGlobal('strategy.strategy_break_even.text.order_base_amount')
    : tGlobal('strategy.strategy_break_even.text.order_amount_u')
})

const normalizedSpotCostPrice = computed(() => {
  const parsed = parseFloat(props.spotCostPrice)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 0
})

const normalizedTriggerType = computed(() => normalizeBreakEvenTriggerType(props.triggerType))

const isImmediateTriggerType = computed(
  () => normalizedTriggerType.value === BREAK_EVEN_TRIGGER_TYPE_IMMEDIATE,
)

const isRecoveryCloseTriggerType = computed(
  () => normalizedTriggerType.value === BREAK_EVEN_TRIGGER_TYPE_RECOVERY_CLOSE,
)

const isTriggerRoiDisabled = computed(
  () => isImmediateTriggerType.value || isRecoveryCloseTriggerType.value,
)

const currentTriggerTypeLabel = computed(
  () =>
    BREAK_EVEN_TRIGGER_TYPE_OPTIONS.find((option) => option.value === normalizedTriggerType.value)?.label ||
    BREAK_EVEN_TRIGGER_TYPE_OPTIONS[0].label,
)

const breakEvenCycleTriggerType = () => {
  if (isLocked('triggerType')) return

  const currentIndex = BREAK_EVEN_TRIGGER_TYPE_OPTIONS.findIndex(
    (option) => option.value === normalizedTriggerType.value,
  )
  const nextIndex =
    currentIndex >= 0
      ? (currentIndex + 1) % BREAK_EVEN_TRIGGER_TYPE_OPTIONS.length
      : 0

  update('triggerType', BREAK_EVEN_TRIGGER_TYPE_OPTIONS[nextIndex].value)
}

const breakEvenSubmitDisabled = computed(() => {
  if (props.isSubmitting || effectiveHyperliquidSubmitBlocked.value) return true
  if (isSpotMarket.value && normalizedSpotCostPrice.value <= 0) return true
  return false
})

const normalizeSpotCostPriceInput = (raw) => {
  const text = String(raw ?? '')
  if (!text) return ''

  const cleaned = text.replace(/[^\d.]/g, '')
  const segments = cleaned.split('.')
  if (segments.length <= 1) return cleaned
  return `${segments.shift()}.${segments.join('')}`
}

const breakEvenHandleSpotCostPriceInput = (event) => {
  update('spotCostPrice', normalizeSpotCostPriceInput(event?.target?.value))
}

const breakEvenHandleSpotCostPriceBlur = () => {
  if (normalizedSpotCostPrice.value > 0) {
    update('spotCostPrice', String(normalizedSpotCostPrice.value))
    return
  }
  update('spotCostPrice', '')
}

const activeEntryPrice = computed(() => {
  if (isSpotMarket.value) {
    if (normalizedSpotCostPrice.value > 0) return normalizedSpotCostPrice.value
    if (props.overrideEntryPrice && parseFloat(props.overrideEntryPrice) > 0) {
      return parseFloat(props.overrideEntryPrice)
    }
    return 0
  }
  if (props.overrideEntryPrice && parseFloat(props.overrideEntryPrice) > 0) {
    return parseFloat(props.overrideEntryPrice)
  }
  if (props.closeSide === 'LONG') return parseFloat(props.positionLongEntry) || 0
  if (props.closeSide === 'SHORT') return parseFloat(props.positionShortEntry) || 0
  return 0
})

const calculatedTriggerPrice = computed(() => {
  if (!props.symbol) return '--'
  if (props.isFetchingPos) return breakEvenLoadingDots.value
  if (isSpotMarket.value && normalizedSpotCostPrice.value <= 0) return '--'
  const entry = activeEntryPrice.value
  if (entry <= 0) return tGlobal('strategy.strategy_break_even.text.positions_closed_direction_not_detected')
  try {
    if (isImmediateTriggerType.value) return '--'
    if (isRecoveryCloseTriggerType.value) {
      const rate = parseFloat(effectiveBreakEvenPremiumRate.value) / 100
      let price = 0,
        sign = ''
      if (props.closeSide === 'LONG') {
        price = entry * (1 + rate)
        sign = '≥ '
      } else {
        price = entry * (1 - rate)
        sign = '≤ '
      }
      return sign + (price < 1 ? price.toPrecision(6) : price.toFixed(2))
    }
    const roi = parseFloat(props.triggerRoi) / 100
    let price = 0,
      sign = ''
    if (props.closeSide === 'LONG') {
      price = entry * (1 + roi)
      sign = '≥ '
    } else {
      price = entry * (1 - roi)
      sign = '≤ '
    }
    return sign + (price < 1 ? price.toPrecision(6) : price.toFixed(2))
  } catch (e) {
    return '--'
  }
})

const calculatedStopPrice = computed(() => {
  if (!props.symbol) return '--'
  if (props.isFetchingPos) return breakEvenLoadingDots.value
  if (isSpotMarket.value && normalizedSpotCostPrice.value <= 0) return '--'
  const entry = activeEntryPrice.value
  if (entry <= 0) return tGlobal('strategy.strategy_break_even.text.positions_closed_direction_not_detected')
  try {
    const rate = parseFloat(effectiveBreakEvenPremiumRate.value) / 100
    let price = 0,
      sign = ''
    if (props.closeSide === 'LONG') {
      price = entry * (1 + rate)
      sign = '≤ '
    } else {
      price = entry * (1 - rate)
      sign = '≥ '
    }
    return sign + (price < 1 ? price.toPrecision(6) : price.toFixed(2))
  } catch (e) {
    return '--'
  }
})

const breakEvenFillMax = () => {
  if (isLocked('amount')) return
  if (breakEvenPreferredFillAmount.value) {
    update('amount', breakEvenPreferredFillAmount.value)
  }
}

const loadPmPositionRow = async ({ refresh = false } = {}) => {
  const tokenId = String(pmExecutionTokenId.value || '').trim()
  if (!tokenId || !props.selectedAccount) {
    pmPositionRow.value = null
    return
  }
  pmPositionLoading.value = true
  try {
    let refreshedRow = null
    if (refresh) {
      const refreshPayload = await refreshPmTokenPositionShares({
        selectedAccount: props.selectedAccount,
        tokenId,
        scene: POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH,
      })
      const rawRow = refreshPayload?.row || null
      if (rawRow) {
        refreshedRow = {
          tokenId,
          marketTitle: String(rawRow?.market_title || rawRow?.display_symbol || '').trim(),
          outcome: String(rawRow?.outcome || '').trim().toUpperCase(),
          shares: Number(
            rawRow?.position_size ?? rawRow?.long ?? rawRow?.size ?? rawRow?.shares ?? 0,
          ),
          avgPrice: Number(rawRow?.avg_price ?? rawRow?.long_entry ?? 0),
          currentPrice: Number(
            rawRow?.current_price ?? rawRow?.last_trade_price ?? rawRow?.midpoint ?? 0,
          ),
          value: Number(rawRow?.current_value ?? rawRow?.value ?? 0),
          raw: rawRow,
        }
      }
    }
    const runtimePayload = await loadPmRuntimeSummary()
    pmPositionRow.value = findPmPositionRow({
      runtimePayload,
      selectedAccount: props.selectedAccount,
      tokenId,
    }) || refreshedRow
  } catch (error) {
    pmPositionRow.value = null
    console.error('[PM-BE]', tGlobal('ui.frontend_log.prediction_market_position_load_failed'), error)
  } finally {
    pmPositionLoading.value = false
  }
}

const syncPmLockedValues = () => {
  if (!isPredictionMarketMarketType(props.marketType)) return
  if (props.closeSide !== 'LONG') update('closeSide', 'LONG')
  const normalizedExecutionType = String(props.executionType || '').trim().toUpperCase()
  const rawPriceType = String(props.pmPriceType || '').trim().toUpperCase()
  const normalizedPriceType = normalizeBreakEvenPmPriceType(props.pmPriceType)
  if (!pmExecutionSelectionInitialized.value) {
    pmExecutionSelectionInitialized.value = true
    const defaultSelection =
      readStoredPmExecutionSelection() || BREAK_EVEN_PM_EXECUTION_SELECTION_MARKET_NORMAL_LAST
    const defaultConfig = pmExecutionSelectionConfig[defaultSelection]
    if (!hasPmExecutionTypePreset() && normalizedExecutionType !== defaultConfig.executionType) {
      update('executionType', defaultConfig.executionType)
    }
    if (!hasPmPriceTypePreset() && normalizedPriceType !== defaultConfig.priceType) {
      update('pmPriceType', defaultConfig.priceType)
    }
  }
  if (!['MARKET_MONITOR', 'MARKET_NORMAL', 'LIMIT_EXCHANGE_PO'].includes(normalizedExecutionType)) {
    update('executionType', 'MARKET_NORMAL')
  }
  if (!['LAST', 'MID'].includes(rawPriceType)) {
    update('pmPriceType', 'LAST')
  }
}

const refreshPmBreakEvenRuntime = async () => {
  await pmRefreshPriceCore([loadPmPositionRow({ refresh: true })])
}

const loadPmBreakEvenRuntime = async () => {
  await pmRefreshPriceCore([loadPmPositionRow()])
}

const handlePmTriggerInput = (event) => {
  const nextValue = normalizePmCentsInputText(event?.target?.value, { allowHundred: true })
  pmForm.value.triggerPrice = nextValue
  if (event?.target && event.target.value !== nextValue) {
    event.target.value = nextValue
  }
}

const handlePmTriggerBlur = (event) => {
  const nextValue = normalizePmCentsBlurText(event?.target?.value ?? pmForm.value.triggerPrice, {
    allowZero: true,
    allowHundred: true,
  })
  pmForm.value.triggerPrice = nextValue
  if (event?.target && event.target.value !== nextValue) {
    event.target.value = nextValue
  }
}

const handlePmBreakEvenSubmit = () => {
  if (alertSubmitBlockReason(breakEvenSubmitBlockedReason.value)) return
  const tokenId = String(pmExecutionTokenId.value || '').trim()
  if (!tokenId) {
    alert(tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'))
    return
  }
  if (!props.amount || Number(props.amount) <= 0) {
    alert(tGlobal('strategy.strategy_view_trail.dialog.enter_valid_order_quantity'))
    return
  }

  const triggerPriceNumber = parsePmCentsNumber(pmForm.value.triggerPrice, {
    allowZero: true,
    allowHundred: true,
  })
  const triggerPrice = triggerPriceNumber === null ? 0 : Number((triggerPriceNumber / 100).toFixed(8))
  const amountType = normalizeBreakEvenPmAmountType(props.amountType)
  const orderMode = resolveBreakEvenPmOrderMode(amountType)
  const premiumMode = normalizeBreakEvenPremiumMode(props.premiumType)
  const premiumRate = Number(effectiveBreakEvenPremiumRate.value)
  const executionType = normalizeBreakEvenExecutionType(props.executionType)
  const pmPriceType = normalizedPmBreakEvenPriceType.value

  emit('submitTask', {
    instant: takeSubmitInstant(),
    marketType: 'PM',
    market_type: 'PM',
    ...buildPmIdentifierSubmitFields({
      form: pmForm.value,
      selectedOption: pmSelectedOption.value,
      tokenId,
      selectedAccount: props.selectedAccount,
    }),
    triggerPrice: triggerPrice,
    trigger_price: triggerPrice,
    side: 'SELL',
    action: '',
    closeSide: 'LONG',
    close_side: 'LONG',
    executionType,
    execution_type: executionType,
    pmPriceType,
    pm_price_type: pmPriceType,
    priceType: pmPriceType,
    price_type: pmPriceType,
    orderMode,
    order_mode: orderMode,
    triggerType: normalizedTriggerType.value,
    trigger_type: normalizedTriggerType.value,
    triggerRoi: props.triggerRoi,
    trigger_roi: props.triggerRoi,
    amountType,
    amount_type: amountType,
    premiumType: premiumMode,
    premium_type: premiumMode,
    premiumRate,
    premium_rate: premiumRate,
    amount: props.amount,
  })
}

watch(
  () => [props.marketType, pmExecutionTokenId.value, props.selectedAccount],
  ([marketType]) => {
    if (!isPredictionMarketMarketType(marketType)) {
      pmExecutionSelectionInitialized.value = false
      pmStopPricePolling()
      pmPositionRow.value = null
      return
    }
    syncPmLockedValues()
    void loadPmBreakEvenRuntime()
  },
  { immediate: true },
)

const displayRoi = computed({
  get: () => (isTriggerRoiDisabled.value ? '--' : props.triggerRoi),
  set: (val) => {
    if (normalizedTriggerType.value !== BREAK_EVEN_TRIGGER_TYPE_ROI || isLocked('triggerRoi')) return

    const text = String(val ?? '').trim()
    if (!text) {
      update('triggerRoi', '')
      return
    }

    const parsed = Number(text)
    if (!Number.isFinite(parsed)) {
      update('triggerRoi', '')
      return
    }

    update('triggerRoi', parsed)
  },
})

const breakEvenSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      when: !isPredictionMarket.value && Boolean(props.submitBlockedReason),
      valid: false,
      reason: props.submitBlockedReason,
    },
    {
      when: !isPredictionMarket.value,
      valid: Boolean(String(props.symbol ?? '').trim()),
      reason: tGlobal('strategy.strategy_wick.dialog.enter_trading_pair'),
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(String(pmForm.value.eventIdentifier || '').trim()),
      reason: tGlobal('ui.app.text.prediction_markets_fill_identifier_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(String(pmExecutionTokenId.value || '').trim()),
      reason: tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: !breakEvenPmProviderAccountMismatchReason.value,
      reason: breakEvenPmProviderAccountMismatchReason.value,
    },
    {
      when: !isPredictionMarket.value && isSpotMarket.value,
      valid: normalizedSpotCostPrice.value > 0,
      reason: tGlobal('strategy.strategy_break_even.dialog.enter_valid_spot_cost_price'),
    },
    {
      when: !isPredictionMarket.value && normalizedTriggerType.value === BREAK_EVEN_TRIGGER_TYPE_ROI,
      valid: isSubmitFiniteNumber(props.triggerRoi),
      reason: tGlobal('strategy.strategy_break_even.dialog.trigger_roi_required'),
    },
    {
      when: normalizeBreakEvenPremiumMode(props.premiumType) === BREAK_EVEN_PREMIUM_MODE_MANUAL,
      valid: isSubmitFiniteNumber(props.premiumRate),
      reason: tGlobal('strategy.strategy_break_even.dialog.manual_premium_rate_required'),
    },
    {
      valid: isSubmitPositiveNumber(props.amount),
      reason: tGlobal('strategy.strategy_break_even.dialog.enter_valid_order_amount_slash_quantity_greater_0'),
    },
  ]),
)

const isPredictionMarket = computed(() => isPredictionMarketMarketType(props.marketType))
const effectiveHyperliquidSubmitBlocked = computed(
  () => !isPredictionMarket.value && hyperliquidSubmitBlocked.value,
)
const isBreakEvenAmountTypeLocked = computed(() => !isPredictionMarket.value && isLocked('amountType'))
const showBreakEvenAmountSlider = computed(() => {
  if (isPredictionMarket.value) return showPmBreakEvenAmountTools.value
  return props.amountType === 'COIN'
})

const breakEvenGuardedSubmitDisabled = computed(
  () => Boolean(breakEvenSubmitBlockedReason.value) || breakEvenSubmitDisabled.value,
)

const breakEvenHandleSubmit = () => {
  if (alertSubmitBlockReason(breakEvenSubmitBlockedReason.value)) return

  const symbolText = String(props.symbol ?? '').trim()
  if (!symbolText) {
    return alert(tGlobal('strategy.strategy_wick.dialog.enter_trading_pair'))
  }

  if (isSpotMarket.value && activeEntryPrice.value <= 0) {
    return alert(tGlobal('strategy.strategy_break_even.dialog.enter_valid_spot_cost_price'))
  }

  if (!props.amount || parseFloat(props.amount) <= 0) {
    return alert(tGlobal('strategy.strategy_break_even.dialog.enter_valid_order_amount_slash_quantity_greater_0'))
  }
  const payload = {
    strategy_name: 'break_even',
    symbol: props.symbol,
    quote_currency: props.quoteCurrency,
    marketType: props.marketType,
    closeSide: props.closeSide,
    executionType: props.executionType,
    triggerType: normalizedTriggerType.value,
    triggerRoi: isTriggerRoiDisabled.value ? 0 : props.triggerRoi,
    premiumType: props.premiumType,
    premiumRate: effectiveBreakEvenPremiumRate.value,
    amountType: props.amountType,
    amount: props.amount,
    entryPrice: activeEntryPrice.value || 0,
    spotCostPrice: isSpotMarket.value ? activeEntryPrice.value || 0 : 0,
    spot_cost_price: isSpotMarket.value ? activeEntryPrice.value || 0 : 0,
    ...(isSpotMarket.value ? { side: 'SELL' } : {}),
  }
  emit('submitTask', { ...payload, instant: takeSubmitInstant() })
}
const instantScenarioAvailable = computed(() => ['IMMEDIATE', 'RECOVERY_CLOSE'].includes(props.triggerType) && (props.marketType === 'PM' ? props.triggerType === 'RECOVERY_CLOSE' && props.executionType === 'LIMIT_EXCHANGE_PO' : ['MARKET_EXCHANGE', 'MARKET_EXCHANGE_MARK', 'LIMIT_EXCHANGE_PO'].includes(props.executionType)))
const { enabled: instantEnabled, available: instantAvailable, takeSubmitInstant } = useInstantOrder(props, 'break_even', instantScenarioAvailable, isLocked)
</script>

<template>
  <div class="strategy-wrapper prediction-market-strategy">
    <!-- 新增：右上角说明图标 -->
    <div class="abs-help-container">
      <InfoIcon :title="$t('strategy.strategy_break_even.tooltip.breakeven_be_description')" align="right" width="340px">
        <div class="tt-desc">
          <b>{{ $t('strategy.strategy_break_even.text.core_goals') }}</b>{{ $t('strategy.strategy_break_even.text.protect_principal_fee_costs_tracking_floating_profits_achieve_guaranteed_capital_profit_retracement_protection') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_break_even.text.trigger_conditions_activate') }}</b>
          <br />• <b>{{ $t('strategy.strategy_break_even.text.price_better_cost_2') }}</b>{{ $t('strategy.strategy_break_even.text.wait_floating_profit_reach_set_ratio_activating_tracking_such_2_prevent_premature_stop_loss') }}<b
            >{{ $t('strategy.strategy_break_even.text.smart_correction') }}</b
          >{{ $t('strategy.strategy_break_even.text.floating_profit_exceeds_set_value_startup_automatically_switch_immediate_order_placement_logic') }} <br />•
          <b>{{ $t('strategy.strategy_break_even.text.place_order_immediately_2') }}</b>{{ $t('strategy.strategy_break_even.text.activate_immediately_based_current_market_price_convert_existing_profit_margin_safety_cushion') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_break_even.text.hard_stop') }}</b>
          <br />{{ $t('strategy.strategy_break_even.text.based_on') }}<b>{{ $t('strategy.strategy_break_even.text.opening_cost_premium_rate') }}</b>{{ $t('strategy.strategy_break_even.text.calculated_fixed_stop_loss_line_unbeatable_breakeven_price') }} <br />{{ $t('strategy.strategy_break_even.text.close_long_cost_price_1_premium_bottom_line_price_close_position_price_bottom_line') }} <br />{{ $t('strategy.strategy_break_even.text.close_cost_price_1_premium_bottom_line_price_close_position_price_bottom_line') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_break_even.text.execution_method') }}</b>
          <br />• <b>{{ $t('strategy.strategy_break_even.text.exchange_pending_orders') }}</b>{{ $t('strategy.strategy_break_even.text.place_market_price_conditional_orders_directly_exchange_local_monitoring') }} <br />•
          <b>{{ $t('strategy.strategy_break_even.text.local_monitoring_tracking') }}</b>{{ $t('strategy.strategy_break_even.text.price_hits_new_high_slash_low_stop_loss_line_dynamically_moved_up_slash_down') }} <br />•
          <b>{{ $t('strategy.strategy_break_even.text.local_monitoring_normal') }}</b>{{ $t('strategy.strategy_break_even.text.fixed_stop_loss_price_no_tracking_floating_profits_suitable_simple_stop_loss_requirements') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_break_even.text.intelligent_callback_rate_calculation') }}</b>
          <br />{{ $t('strategy.strategy_break_even.text.implied_callback_rate_activation_price_bottom_line_price_activation_price') }} <br />{{ $t('strategy.strategy_break_even.text.callback_space_0_01_force_use_fixed_floor_price_prevent_sensitivity') }}
        </div>
      </InfoIcon>
    </div>
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <template v-if="isPredictionMarket">
          <div class="split-labels-row be-spot-split-labels">
            <label>{{ $t('ui.app.text.prediction_markets_direction_label') }}</label>
            <label>{{ $t('ui.app.text.prediction_markets_outcome_label') }}</label>
          </div>
          <div class="split-inputs-row be-spot-split-row">
            <div class="segmented-control flex-1 be-spot-direction" :class="lockClass('closeSide')">
              <input autocomplete="off"
                type="radio"
                id="bePmSell"
                value="LONG"
                :checked="true"
                disabled
              /><label for="bePmSell" class="SELL">{{ $t('strategy.strategy_break_even.text.sell') }}</label>
            </div>
            <div class="segmented-control pm-outcome-control flex-1 disabled-mode">
              <input autocomplete="off" type="radio" id="bePmOutcomeYes" value="YES" :checked="pmForm.outcomeSide === 'YES'" disabled />
              <label for="bePmOutcomeYes">{{ pmOutcomeLabels.left }}</label>
              <input autocomplete="off" type="radio" id="bePmOutcomeNo" value="NO" :checked="pmForm.outcomeSide === 'NO'" disabled />
              <label for="bePmOutcomeNo">{{ pmOutcomeLabels.right }}</label>
            </div>
          </div>
        </template>
        <template v-else-if="isSpotMarket">
          <div class="split-labels-row be-spot-split-labels">
            <label>{{ $t('strategy.strategy_break_even.text.spot_direction') }}</label>
            <label>{{ $t('strategy.strategy_break_even.text.spot_cost_price') }}</label>
          </div>
          <div class="split-inputs-row be-spot-split-row">
            <div class="segmented-control flex-1 be-spot-direction" :class="lockClass('closeSide')">
              <input autocomplete="off"
                type="radio"
                id="beSpotSell"
                value="LONG"
                :checked="true"
                disabled
              /><label for="beSpotSell" class="SELL">{{ $t('strategy.strategy_break_even.text.sell') }}</label>
            </div>
            <div class="input-wrapper flex-1" :class="lockClass('spotCostPrice')">
              <input autocomplete="off"
                type="text"
                class="no-border"
                inputmode="decimal"
                :value="spotCostPrice"
                :placeholder="$t('strategy.strategy_break_even.placeholder.enter_price')"
                @input="breakEvenHandleSpotCostPriceInput"
                @blur="breakEvenHandleSpotCostPriceBlur"
                :disabled="isLocked('spotCostPrice')"
              />
            </div>
          </div>
        </template>
        <template v-else>
          <label>{{ $t('strategy.strategy_break_even.text.direction_closing_object') }}</label>
          <div class="segmented-control" :class="lockClass('closeSide')">
            <input autocomplete="off"
              type="radio"
              id="beShort"
              value="SHORT"
              :checked="closeSide === 'SHORT'"
              @change="update('closeSide', 'SHORT')"
              :disabled="isLocked('closeSide')"
            /><label for="beShort" class="BUY">
              <span class="order-entry-side-text is-stacked">{{ $t('strategy.strategy_break_even.text.empty') }}</span>
            </label>
            <input autocomplete="off"
              type="radio"
              id="beLong"
              value="LONG"
              :checked="closeSide === 'LONG'"
              @change="update('closeSide', 'LONG')"
              :disabled="isLocked('closeSide')"
            /><label for="beLong" class="SELL">
              <span class="order-entry-side-text is-stacked">{{ $t('strategy.strategy_break_even.text.pinduo') }}</span>
            </label>
          </div>
        </template>
      </div>
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_trail.text.market_type') }}</label>
        <div class="segmented-control market-type-control" :class="lockClass('marketType')">
          <input autocomplete="off"
            type="radio"
            id="be_market_futures"
            value="FUTURES"
            :checked="marketType === 'FUTURES'"
            @change="update('marketType', 'FUTURES')"
            :disabled="isLocked('marketType')"
          /><label for="be_market_futures">{{ $t('strategy.strategy_trail.text.futures') }}</label>
          <input autocomplete="off"
            type="radio"
            id="be_market_spot"
            value="SPOT"
            :checked="marketType === 'SPOT'"
            @change="update('marketType', 'SPOT')"
            :disabled="isLocked('marketType')"
          /><label for="be_market_spot">{{ $t('strategy.strategy_trail.text.spot_goods') }}</label>
          <template v-if="predictionMarketEnabled">
            <input autocomplete="off"
              type="radio"
              id="be_market_pm"
              value="PM"
              :checked="marketType === 'PM'"
              @change="update('marketType', 'PM')"
              :disabled="isLocked('marketType')"
            /><label for="be_market_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
          </template>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div v-if="isPredictionMarket" class="order-entry-picker-wrapper">
          <PredictionMarketIdentifierPicker class="order-entry-aligned-picker"
            :key="pmIdentifierPickerResetKey"
            v-model="pmForm.eventIdentifier"
            :heading-text="pmIdentifierHeadingText"
            :placeholder="pmIdentifierPlaceholder"
            :selected-account="selectedAccount"
            @parsed="handlePmIdentifierParsed($event, pmForm)"
            @selected="handlePmIdentifierSelected($event, pmForm)"
            @cleared="handlePmIdentifierCleared(pmForm)"
            @parse-error="(message) => alert(String(message || ''))"
          >
            <template #label-actions>
              <RefreshBtn
                inline
                :loading="pmPriceLoading || pmPositionLoading"
                @click="refreshPmBreakEvenRuntime"
                :title="$t('strategy.strategy_limit.tooltip.refresh_position_price')"
              />
              <InfoIcon width="264px" align="right">
                <div class="tt-desc" style="white-space: pre-line;">
                  {{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}
                </div>
              </InfoIcon>
            </template>
          </PredictionMarketIdentifierPicker>
        </div>
        <div v-else class="label-row">
          <label>{{ $t('strategy.strategy_break_even.text.trading_pair') }}</label>
          <RefreshBtn @click="emit('refreshPosition')" :title="$t('strategy.strategy_break_even.tooltip.refresh_position_average_price')" />
        </div>
        <TradePairSymbolInput
          v-if="!isPredictionMarket"
          :class="lockClass('symbol')"
          :symbol="symbol"
          :suggested-symbol="suggestedSymbol"
          :quote-currency="quoteCurrency"
          :separator="isSpotMarket ? '/' : '-'"
          :disabled="isLocked('symbol')"
          @update:symbol="breakEvenUpdateSymbol"
          @update:quoteCurrency="update('quoteCurrency', $event)"
          @tab-complete="breakEvenHandleTab"
          @toggle-quote="breakEvenToggleQuote"
        />
      </div>

      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_break_even.text.execution_venue') }}</label>
        <CustomSelect
          :modelValue="isPredictionMarket ? pmExecutionSelection : executionType"
          @update:modelValue="
            (val) =>
              isPredictionMarket
                ? updateBreakEvenPmExecutionSelection(val)
                : update('executionType', val)
          "
          :options="isPredictionMarket ? filteredPmExecutionOptions : filteredExecutionOptions"
          :storage-key="isPredictionMarket ? BREAK_EVEN_PM_EXECUTION_STORAGE_KEY : 'be_default_exec_type'"
        />
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="label-row">
          <label>{{ $t('strategy.strategy_break_even.text.trigger_condition') }}</label>

          <InfoIcon title="" align="right" width="240px">
            <div class="tooltip-item">
              <div class="tt-title">{{ $t('strategy.strategy_break_even.text.price_better_cost') }}</div>
              <div class="tt-desc">
                {{ $t('strategy.strategy_break_even.text.applicable_newly_opened_positions_strategy_waiting_state_not_activate_tracking_until_floating_profit_reaches') }}<br />{{ $t('strategy.strategy_break_even.text.however_order_avoid_taking_profit_mistake_advance_condition_applied_greater_real_floating_profit_ratio') }}
              </div>
            </div>
            <div class="tooltip-divider"></div>
            <div class="tooltip-item">
              <div class="tt-title">{{ $t('strategy.strategy_break_even.text.place_order_immediately') }}</div>
              <div class="tt-desc">
                {{ $t('strategy.strategy_break_even.text.applicable_existing_floating_profit_activate_immediately_based_current_market_price_convert_existing_floating_profit') }}
              </div>
            </div>
            <div class="tooltip-divider"></div>
            <div class="tooltip-item">
              <div class="tt-title">{{ $t('strategy.strategy_break_even.text.recovery_close') }}</div>
              <div class="tt-desc">
                {{ $t('strategy.strategy_break_even.text.applicable_floating_loss_wait_price_return_breakeven_line_then_close_position') }}
              </div>
            </div>
          </InfoIcon>
        </div>
        <div class="split-inputs-row">
          <button
            type="button"
            class="toggle-button flex-2"
            @click="breakEvenCycleTriggerType"
            :disabled="isLocked('triggerType')"
            :class="lockClass('triggerType')"
          >
            {{ currentTriggerTypeLabel }}
          </button>
          <div
            class="input-wrapper flex-3 callback-wrapper"
            :class="[{ disabled: isTriggerRoiDisabled }, lockClass('triggerRoi')]"
          >
            <input autocomplete="off"
              type="text"
              v-model="displayRoi"
              class="no-border padding-left"
              :disabled="isTriggerRoiDisabled || isLocked('triggerRoi')"
            /><span class="suffix-percent">%</span>
            <div class="joined-btns-col">
              <button
                class="jb-btn-v plus"
                @click="breakEvenChangeTriggerRoi(0.01)"
                :disabled="isTriggerRoiDisabled || isLocked('triggerRoi')"
              >
                +
              </button>
              <button
                class="jb-btn-v minus"
                @click="breakEvenChangeTriggerRoi(-0.01)"
                :disabled="isTriggerRoiDisabled || isLocked('triggerRoi')"
              >
                -
              </button>
            </div>
          </div>
        </div>
      </div>
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_break_even.text.order_mode') }}</label>
        <div class="segmented-control" :class="{ 'disabled-mode': isBreakEvenAmountTypeLocked }">
          <input autocomplete="off"
            type="radio"
            id="be_order_mode_u"
            value="U"
            :checked="amountType === 'U'"
            @change="update('amountType', 'U')"
            :disabled="isBreakEvenAmountTypeLocked"
          /><label for="be_order_mode_u">{{ $t('strategy.strategy_break_even.text.by_amount_u') }}</label>
          <input autocomplete="off"
            type="radio"
            id="be_order_mode_coin"
            value="COIN"
            :checked="amountType === 'COIN'"
            @change="update('amountType', 'COIN')"
            :disabled="isBreakEvenAmountTypeLocked"
          /><label for="be_order_mode_coin">{{
            isPredictionMarket
              ? $t('ui.app.text.prediction_markets_order_mode_by_shares')
              : $t('strategy.strategy_break_even.text.by_currency_amount')
          }}</label>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_break_even.text.premium_requirement') }}</label>
        <div class="split-inputs-row">
          <div class="custom-select-wrapper flex-7" :class="lockClass('premiumType')">
            <CustomSelect
              :modelValue="normalizeBreakEvenPremiumMode(premiumType)"
              @update:modelValue="breakEvenSetPremiumMode"
              :options="BREAK_EVEN_PREMIUM_OPTIONS"
              :storageKey="BREAK_EVEN_PREMIUM_MODE_STORAGE_KEY"
              :disabled="isLocked('premiumType')"
            />
          </div>
          <div
            class="input-wrapper suffix-input flex-13"
            :class="[{ disabled: isSmartPremiumMode }, lockClass('premiumRate')]"
          >
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="premiumRate"
              @input="update('premiumRate', $event.target.value)"
              class="no-border"
              :disabled="isSmartPremiumMode || isLocked('premiumRate')"
            /><span class="suffix">%</span>
          </div>
        </div>
      </div>
      <div class="form-item-group">
        <div class="label-row">
          <label>{{ breakEvenAmountLabel }}</label>
          <SpotSellAccountHint :exchange-id="selectedAccount" :market-type="marketType" side="SELL" :order-mode="orderMode" />
        </div>
        <div class="input-wrapper suffix-input" :class="lockClass('amount')">
          <OkxMarginModeButton />
          <input autocomplete="off"
            v-number-input
            min="0"
            type="number"
            :value="amount"
            @input="update('amount', $event.target.value)"
            class="no-border"
            :placeholder="breakEvenAmountPlaceholder"
            @keydown.tab="handlePositionDataAmountTab($event, breakEvenFillMax)"
            :disabled="isLocked('amount')"
            :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
          /><span
            v-if="(isPredictionMarket ? showPmBreakEvenAmountTools : true) && !isLocked('amount')"
            class="max-btn"
            @click="isPredictionMarket ? breakEvenFillPmMaxShares() : breakEvenFillMax()"
            >MAX</span
          >
          <GetPositionDataButton
            v-if="mode !== 'EMBEDDED' && !isPredictionMarket && amountType === 'COIN' && !isLocked('amount')"
            :account-id="selectedAccount"
            :market-type="marketType"
          />
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="split-labels-row">
          <label>{{ $t('strategy.strategy_break_even.text.trigger_activation_price') }}</label>
          <label>{{ $t('strategy.strategy_break_even.text.breakeven_bottom_line_price') }}</label>
        </div>
        <div class="split-inputs-row">
          <div class="input-wrapper read-only-wrapper flex-1">
            <template v-if="isPredictionMarket">
              <span class="price-value small-text pm-readonly-inline">
                <span class="pm-readonly-inline__amount">{{ pmTriggerActivationPriceDisplay.amount }}</span>
                <span
                  v-if="pmTriggerActivationPriceDisplay.amount !== '--'"
                  class="pm-readonly-inline__suffix break-even-pm-readonly-suffix"
                  >{{ getPmCentSymbol() }}</span
                >
              </span>
            </template>
            <span v-else class="price-value small-text">{{ calculatedTriggerPrice }}</span>
          </div>
          <div class="input-wrapper read-only-wrapper flex-1">
            <template v-if="isPredictionMarket">
              <span class="price-value small-text pm-readonly-inline">
                <span class="pm-readonly-inline__amount">{{ pmBreakEvenBottomPriceDisplay.amount }}</span>
                <span
                  v-if="pmBreakEvenBottomPriceDisplay.amount !== '--'"
                  class="pm-readonly-inline__suffix break-even-pm-readonly-suffix"
                  >{{ getPmCentSymbol() }}</span
                >
              </span>
            </template>
            <span
              v-else
              class="price-value small-text"
              :class="closeSide === 'LONG' ? 'text-down' : 'text-up'"
              >{{ calculatedStopPrice }}</span
            >
          </div>
        </div>
      </div>
      <div class="form-item-group">
        <div v-if="showBreakEvenAmountSlider" class="binance-slider-wrapper">
          <AmountSlider
            v-if="!isLocked('amount')"
            v-model="breakEvenSliderValue"
            @change="breakEvenHandleSliderChange"
            :snap-nodes="BE_NODES"
          />
        </div>

        <InstantOrderAction
          class="order-entry-row-control"
          :available="instantAvailable"
          v-model="instantEnabled"
          :locked="isLocked('instant')"
          :lock-class="lockClass('instant')"
          :disabled="isSubmitting"
        >
          <GuardedActionButton
            :button-class="['action-btn', { 'btn-purple': mode === 'EMBEDDED' }]"
            :disabled="breakEvenGuardedSubmitDisabled"
            :disabled-reason="breakEvenSubmitBlockedReason"
            @click="isPredictionMarket ? handlePmBreakEvenSubmit() : breakEvenHandleSubmit()"
          >
            {{
              effectiveHyperliquidSubmitBlocked
                ? $t('ui.app.text.hyperliquid_trade_pair_confirm_first')
                : mode === 'EMBEDDED'
                  ? $t('strategy.strategy_break_even.text.confirm_configuration')
                  : isSubmitting
                    ? $t('strategy.strategy_break_even.text.is_submitting')
                    : $t('strategy.strategy_break_even.text.place_an_order')
            }}
          </GuardedActionButton>
        </InstantOrderAction>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/predictionMarket/pm-strategy.css"></style>
<style scoped src="@/assets/styles/main.css"></style>
<style scoped>

/* 绝对定位容器：固定在右上角 */

.binance-slider-wrapper {
  margin-bottom: 6px;
  height: 20px;
  width: 100%;
}
.strategy-wrapper {
  display: flex;
  flex-direction: column;
  gap: 0;
  position: relative;
}
.form-row {
  display: flex;
  gap: 20px;
  align-items: flex-end;
  margin-bottom: 16px;
}
.form-item-group {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.form-item-group label {
  margin-bottom: 6px;
  font-size: 12px;
  color: var(--text-secondary);
}
.empty-placeholder {
  visibility: hidden;
}
.split-labels-row {
  display: flex;
  gap: 8px;
  margin-bottom: 6px;
}
.split-labels-row label {
  flex: 1;
  margin-bottom: 0;
}
.be-spot-split-labels label {
  flex: 1 1 0;
  min-width: 0;
  text-align: left;
}
.be-spot-split-labels label:last-child {
  padding-left: 0px;
  margin-left: 0;
}
.be-spot-split-labels,
.split-inputs-row.be-spot-split-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 8px;
}
.split-inputs-row {
  display: flex;
  gap: 8px;
  width: 100%;
  align-items: center;
}
.be-spot-split-row > * {
  flex: 1 1 0;
  min-width: 0;
}
.be-spot-split-row > .segmented-control {
  width: 100%;
  min-width: 0;
}
.be-spot-split-row > .input-wrapper {
  width: 100%;
  min-width: 0;
}
.flex-1 {
  flex: 1;
}
.flex-2 {
  flex: 2;
}
.flex-3 {
  flex: 3;
}
.flex-7 {
  flex: 7;
  min-width: 0;
}
.flex-13 {
  flex: 13;
  min-width: 0;
}
.segmented-control label.SELL {
  background-color: transparent;
}
.segmented-control label.BUY {
  background-color: transparent;
}
.segmented-control input:checked + label.SELL {
  background-color: var(--accent-red) !important;
  color: white !important;
  box-shadow: none;
}
.segmented-control input:checked + label.BUY {
  background-color: var(--accent-green) !important;
  color: white !important;
  box-shadow: none;
}
.toggle-button {
  height: 40px;
  width: 100%;
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  color: var(--text-primary);
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  font-weight: 500;
  padding: 0 4px;
  transition: all 0.2s;
  text-align: center;
  font-family: inherit;
}
.toggle-button:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}
.small-font {
  font-size: 12px;
}
.small-text {
  font-size: 14px;
}
.break-even-pm-readonly-suffix {
  top: 2px;
}
.text-up {
  color: var(--accent-green);
}
.text-down {
  color: var(--accent-red);
}
.action-btn {
  width: 100%;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  background-color: var(--accent-green);
  color: white;
  border: none;
  border-radius: 4px;
  height: 40px;
  transition: background-color 0.2s;
}
.action-btn:hover {
  filter: brightness(1.1);
}
.action-btn:disabled {
  background-color: var(--bg-segment) !important;
  color: var(--text-secondary) !important;
  cursor: not-allowed;
}

.input-wrapper.disabled {
  background-color: var(--bg-segment);
  cursor: not-allowed !important;
}
.input-wrapper.disabled > * {
  pointer-events: none;
}
.input-wrapper.disabled,
.input-wrapper.disabled *,
.input-wrapper.disabled input,
.input-wrapper.disabled .suffix,
.input-wrapper.disabled .suffix-percent,
.input-wrapper.disabled .joined-btns-col,
.input-wrapper.disabled .jb-btn-v {
  cursor: not-allowed !important;
}
.input-wrapper.disabled input {
  color: var(--text-tertiary);
}
.label-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 3px;
  position: relative;
  height: 17px;
}
.callback-wrapper {
  padding-right: 0;
}
.padding-left {
  padding-left: 12px;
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
  transition: background 0.2s;
  font-size: 10px;
}
.jb-btn-v:hover {
  background-color: var(--bg-segment-active);
  color: var(--accent-gold);
}
.jb-btn-v.plus {
  border-bottom: 1px solid var(--border-color);
}
.jb-btn-v:disabled {
  color: var(--text-tertiary);
  cursor: not-allowed;
}
.tooltip-item {
  margin-bottom: 8px;
}
.tooltip-item:last-child {
  margin-bottom: 0;
}
.tt-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--tooltip-text-primary);
  margin-bottom: 4px;
}
.tt-desc {
  font-size: 11px;
  color: var(--tooltip-text-secondary);
  line-height: 1.4;
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
