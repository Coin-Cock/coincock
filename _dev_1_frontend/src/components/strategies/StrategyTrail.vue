<!-- src/components/strategies/StrategyTrail.vue -->
<!-- src/components/strategies/StrategyTrail.vue -->
<script setup>
import SpotSellAccountHint from '@/components/shared/SpotSellAccountHint.vue'
import GetPositionDataButton, { handlePositionDataAmountTab } from '@/components/strategies/shared/GetPositionDataButton.vue'
import InstantOrderAction from '@/components/shared/InstantOrderAction.vue'
import { useInstantOrder } from '@/components/strategies/composables/useInstantOrder'
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { tGlobal } from '@/i18n'
import { getHyperliquidNativeTrailPreview } from './trail/hyperliquidNativeTrailPresentation'
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import {
  applyPmIdentifierPreset,
  buildPmPriceSuffixParts,
  formatPmOptionalPriceText,
  getPmActivationPriceTypeLabel,
  getPmCentSymbol,
  isPredictionMarketMarketType,
  normalizePmActivationPriceType,
  normalizePmCentsBlurText,
  normalizePmCentsDistanceBlurText,
  normalizePmCentsDistanceInputText,
  normalizePmCentsInputText,
  usePredictionMarketPositionShares,
  usePredictionMarketIdentifierState,
  usePredictionMarketReferencePrice,
} from '@/components/strategies/predictionMarket/pmShared'
import { syncFuturesActionSideChange } from '@/components/strategies/composables/useFuturesActionSideSync'
import {
  flushAllDeferredStorageWrites,
  scheduleDeferredStorageWrite,
} from '@/utils/deferredStorage'

const props = defineProps({
  marketType: String,
  futuresAction: String,
  futuresSide: String, //  父组件传入的计划方向
  orderMode: String,
  symbol: String,
  quoteCurrency: String,
  suggestedSymbol: String,
  selectedAccount: { type: String, default: '' },
  currentPriceRef: [Number, String],
  activationPrice: [Number, String],
  callbackRate: [Number, String],
  callbackMode: { type: String, default: 'PCT' },
  callbackDistance: [Number, String],
  executionMethod: String,
  executionVenue: { type: String, default: 'LOCAL' },
  exchangeId: { type: String, default: '' },
  triggerPriceRef: { type: String, default: 'LAST' },
  pmTriggerPriceType: { type: String, default: 'MID' },
  amount: [Number, String],
  isFetchingPos: Boolean,
  maxPosition: [Number, String],
  amountPlaceholder: { type: [Number, String], default: null },
  priceTrend: String,

  showMaxBtn: Boolean,
  submitButtonText: String,
  submitButtonClass: String,
  isSubmitDisabled: Boolean,
  submitBlockedReason: { type: String, default: '' },
  estimatedTriggerPrice: [Number, String],

  rsiMode: { type: String, default: 'NONE' },
  rsiTimeframe: { type: String, default: '15m' },
  rsiThreshold: [Number, String],

  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  lockedFields: { type: Array, default: () => [] },
  planType: { type: String, default: '' }, //  接收计划类型
  strategyType: { type: String, default: '' }, // 用于父组件接收意图
})

const emit = defineEmits([
  'update:marketType',
  'update:futuresAction',
  'update:orderMode',
  'update:symbol',
  'update:quoteCurrency',
  'update:activationPrice',
  'update:callbackRate',
  'update:callbackMode',
  'update:callbackDistance',
  'update:executionMethod',
  'update:executionVenue',
  'update:triggerPriceRef',
  'update:pmTriggerPriceType',
  'update:amount',
  'update:rsiMode',
  'update:rsiTimeframe',
  'update:rsiThreshold',
  'toggleQuote',
  'handleTabComplete',
  'handleAmountTab',
  'fillMax',
  'submitTask',
  'startPricePoll',
  'update:strategyType', //
])

const update = (key, val) => emit(`update:${key}`, val)
const trailPresetHasAny = (keys = []) => {
  const source = props.presetParams
  if (!source || typeof source !== 'object') return false
  const nested = source.params && typeof source.params === 'object' ? source.params : null
  return keys.some(
    (key) =>
      Object.prototype.hasOwnProperty.call(source, key) ||
      (nested && Object.prototype.hasOwnProperty.call(nested, key)),
  )
}
const TRAIL_TRIGGER_PRICE_REF_STORAGE_KEY = 'trail_trigger_price_ref'
const activationInputStyle = computed(() =>
  props.mode === 'EMBEDDED' && props.activationPrice !== '' && props.activationPrice !== null
    ? 'color: var(--accent-gold); font-weight: bold;'
    : '',
)

const { isLocked, lockClass } = useLockControl(props)
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const isPredictionMarket = computed(() => isPredictionMarketMarketType(props.marketType))
const isOrderModeLocked = computed(() => !isPredictionMarket.value && isLocked('orderMode'))
const trailNormalizedPmTriggerPriceType = computed(() =>
  normalizePmActivationPriceType(props.pmTriggerPriceType),
)
const trailPmTriggerPriceTypeLabel = computed(() =>
  getPmActivationPriceTypeLabel(trailNormalizedPmTriggerPriceType.value),
)
const trailTogglePmTriggerPriceType = () => {
  if (!isPredictionMarket.value || isLocked('pmTriggerPriceType')) return
  update('pmTriggerPriceType', trailNormalizedPmTriggerPriceType.value === 'MID' ? 'LAST' : 'MID')
}
const shouldLockOrderModeByMode = computed(() => props.mode === 'EMBEDDED' && !isPredictionMarket.value)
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
  positionSharesValue: pmPositionSharesValue,
  positionSharesText: pmPositionSharesText,
  positionLoading: pmPositionLoading,
  loadPositionShares: loadPmPositionShares,
  resetPositionShares: resetPmPositionShares,
} = usePredictionMarketPositionShares({
  selectedAccountRef: computed(() => props.selectedAccount),
  tokenIdRef: pmExecutionTokenId,
  enabledRef: isPredictionMarket,
  debugLabel: 'PM-TRAIL',
})
const showPmTrailAmountTools = computed(
  () =>
    isPredictionMarket.value &&
    String(props.futuresSide || '').trim().toUpperCase() === 'SELL' &&
    String(props.orderMode || '').trim().toUpperCase() === 'BY_BASE',
)
const trailShowMaxButton = computed(() =>
  isPredictionMarket.value ? showPmTrailAmountTools.value : props.showMaxBtn,
)
const trailFillPmMaxShares = () => {
  if (!showPmTrailAmountTools.value) return
  update('amount', pmPositionSharesText.value)
}
const trailSliderMax = computed(() =>
  isPredictionMarket.value ? pmPositionSharesValue.value : parseFloat(props.maxPosition) || 0,
)
const pmSelectedAccountName = computed(() => String(props.selectedAccount || '').split('/')[1] || '')
const {
  referencePriceText: pmReferencePriceText,
  priceLoading: pmPriceLoading,
  stopPricePolling: pmStopPricePolling,
  refreshPrice: pmRefreshPriceCore,
} = usePredictionMarketReferencePrice({
  selectedAccountRef: computed(() => props.selectedAccount),
  accountNameRef: pmSelectedAccountName,
  tokenIdRef: pmExecutionTokenId,
  priceType: 'MID',
  priceTypeRef: trailNormalizedPmTriggerPriceType,
  scene: 'PM_TRAIL_PRICE_PREVIEW',
  contextLabel: tGlobal('ui.app.text.prediction_markets_trail_context_label'),
})
const refreshPmTrailRuntime = async () => {
  if (!isPredictionMarket.value) {
    emit('startPricePoll')
    return
  }
  await pmRefreshPriceCore([
    loadPmPositionShares({
      refresh: true,
      scene: POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH,
    }),
  ])
}
watch(
  [isPredictionMarket, trailNormalizedPmTriggerPriceType],
  ([enabled]) => {
    if (!enabled) return
    void pmRefreshPriceCore()
  },
  { flush: 'post' },
)
const loadPmTrailRuntime = async () => {
  await pmRefreshPriceCore()
}
const trailHandleFuturesActionChange = (action) => {
  syncFuturesActionSideChange({
    nextAction: action,
    currentAction: props.futuresAction,
    currentSide: props.futuresSide,
    isActionLocked: isLocked('futuresAction'),
    isSideLocked: isLocked('futuresSide'),
    update,
  })
}

const normalizedExecutionVenue = computed(() =>
  String(props.executionVenue || '')
    .trim()
    .toUpperCase() === 'EXCHANGE'
    ? 'EXCHANGE'
    : 'LOCAL',
)
const isExchangeVenue = computed(() => normalizedExecutionVenue.value === 'EXCHANGE')
const normalizedExchangeId = computed(() =>
  String(props.exchangeId || '')
    .trim()
    .toLowerCase(),
)
const isRelaxedDirectionExchangeVenue = computed(
  () =>
    isExchangeVenue.value &&
    ['okx', 'bitget', 'gateio', 'gate', 'hyperliquid', 'hl'].includes(normalizedExchangeId.value),
)
const isHyperliquidExchangeVenue = computed(
  () => isExchangeVenue.value && ['hyperliquid', 'hl'].includes(normalizedExchangeId.value) && !isSpotMarket.value,
)
const isHyperliquidNativeTrailPresentation = computed(
  () => isHyperliquidExchangeVenue.value && String(props.marketType || '').toUpperCase() === 'FUTURES',
)
const isOkxExchangeVenue = computed(() => isExchangeVenue.value && normalizedExchangeId.value === 'okx')
const isGateExchangeVenue = computed(
  () => isExchangeVenue.value && ['gateio', 'gate'].includes(normalizedExchangeId.value),
)
const isSpotMarket = computed(
  () => String(props.marketType || '').trim().toUpperCase() === 'SPOT',
)
const isBinanceExchangeVenue = computed(
  () =>
    isExchangeVenue.value &&
    ['binance', 'bn'].includes(normalizedExchangeId.value),
)
const isExchangeActivationOptionalVenue = computed(
  () =>
    isOkxExchangeVenue.value ||
    isBinanceExchangeVenue.value ||
    isBybitExchangeVenue.value ||
    isGateExchangeVenue.value ||
    isHyperliquidExchangeVenue.value,
)
const isActivationOptional = computed(
  () => !isExchangeVenue.value || isExchangeActivationOptionalVenue.value,
)
const isBybitExchangeVenue = computed(() => isExchangeVenue.value && normalizedExchangeId.value === 'bybit')
const trailTriggerPriceRefOptions = computed(() => {
  if (!isExchangeVenue.value) return ['LAST']
  if (isHyperliquidExchangeVenue.value) return ['MARK']
  if (isBybitExchangeVenue.value) return ['LAST']
  if (isOkxExchangeVenue.value) return ['LAST']
  if (!isSpotMarket.value && isGateExchangeVenue.value) {
    return ['LAST', 'MARK', 'INDEX']
  }
  if (!isSpotMarket.value && isBinanceExchangeVenue.value) {
    return ['LAST', 'MARK']
  }
  if (!isSpotMarket.value && normalizedExchangeId.value === 'bitget') {
    return ['LAST', 'MARK']
  }
  if (isSpotMarket.value && isBinanceExchangeVenue.value) {
    return ['LAST']
  }
  return ['LAST']
})
const isTriggerPriceRefSingleOption = computed(
  () => trailTriggerPriceRefOptions.value.length <= 1,
)
const isTriggerPriceRefForcedLatestByVenue = computed(
  () => isExchangeVenue.value && isTriggerPriceRefSingleOption.value,
)
const isTriggerPriceRefLocked = computed(
  () =>
    !isExchangeVenue.value ||
    isLocked('triggerPriceRef') ||
    isTriggerPriceRefForcedLatestByVenue.value ||
    isTriggerPriceRefSingleOption.value,
)
const normalizeTrailTriggerPriceRef = (raw, allowedValues = trailTriggerPriceRefOptions.value) => {
  const normalized = String(raw || '')
    .trim()
    .toUpperCase()
  return allowedValues.includes(normalized) ? normalized : allowedValues[0]
}
const normalizedTriggerPriceRef = computed(() =>
  normalizeTrailTriggerPriceRef(props.triggerPriceRef),
)
const trailTriggerPriceRefLabel = computed(() =>
  normalizedTriggerPriceRef.value === 'MARK'
    ? tGlobal('strategy.strategy_trail.text.trigger_price_ref_mark')
    : normalizedTriggerPriceRef.value === 'INDEX'
      ? tGlobal('strategy.strategy_trail.text.trigger_price_ref_index')
      : tGlobal('strategy.strategy_trail.text.trigger_price_ref_last'),
)
const trailTriggerPriceRefTooltipText = computed(() =>
  normalizedTriggerPriceRef.value === 'MARK'
    ? tGlobal('strategy.strategy_trail.tooltip.exchange_conditional_trigger_price_is_mark_price')
    : normalizedTriggerPriceRef.value === 'INDEX'
      ? tGlobal('strategy.strategy_trail.tooltip.exchange_conditional_trigger_price_is_index_price')
      : tGlobal('strategy.strategy_trail.tooltip.exchange_conditional_trigger_price_is_last_price'),
)

const isRsiLocked = computed(() => {
  if (isExchangeVenue.value) return true
  if (props.mode !== 'EMBEDDED') return false
  if (props.planType === 'plan_both_CFswing01') return false
  if (props.planType === 'plan_both_CFswing02') return false
  return props.planType === 'plan_both_Scaled' && props.presetParams?._scaledEmbeddedLockContext === 'GENERIC_TRIGGER'
})
const isRsiThresholdDisabled = computed(
  () => props.rsiMode === 'NONE' || isLocked('rsiThreshold') || isExchangeVenue.value,
)
const isRsiTimeframeDisabled = computed(
  () => props.rsiMode === 'NONE' || isLocked('rsiTimeframe') || isExchangeVenue.value,
)
const isExecutionMethodLockedByVenue = computed(
  () => isLocked('executionMethod') || isExchangeVenue.value,
)
const rsiLockTooltipText = computed(() =>
  isExchangeVenue.value
    ? tGlobal('strategy.strategy_trail.text.rsi_trigger_cannot_used_exchange_venue')
    : tGlobal('strategy.strategy_trail.text.rsi_trigger_cannot_used_strategy_configuration_mode'),
)

// [Deleted] isDirectionInvalid - Manual direction control is now allowed

watch(
  () => [isExchangeVenue.value, props.executionMethod],
  ([exchangeVenueEnabled, executionMethod]) => {
    if (!exchangeVenueEnabled) return
    if (String(executionMethod || '').trim().toUpperCase() !== 'MARKET') {
      update('executionMethod', 'MARKET')
    }
  },
  { immediate: true },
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
    if (props.mode === 'EMBEDDED' && newVal) {
      //  优先映射 triggerPrice 到 activationPrice
      if (newVal.triggerPrice) {
        update(
          'activationPrice',
          isPredictionMarket.value ? formatPmOptionalPriceText(newVal.triggerPrice) : newVal.triggerPrice,
        )
      } else if (newVal.price) {
        update(
          'activationPrice',
          isPredictionMarket.value ? formatPmOptionalPriceText(newVal.price) : newVal.price,
        )
      }
    }
  },
  { immediate: true, deep: true, flush: 'post' },
)

// ... (滑块逻辑保持不变)
const trailSliderValue = ref(0)
const trailIsSliderDragging = ref(false)
const trailHandleSliderChange = (pct) => {
  if (isLocked('amount')) return
  trailIsSliderDragging.value = true
  if (!trailSliderMax.value || parseFloat(trailSliderMax.value) <= 0) return
  const total = parseFloat(trailSliderMax.value)
  const target = total * (pct / 100)
  let valStr = target.toFixed(6).replace(/\.?0+$/, '')
  update('amount', valStr)
  setTimeout(() => {
    trailIsSliderDragging.value = false
  }, 100)
}
watch(
  () => props.amount,
  (newVal) => {
    if (trailIsSliderDragging.value) return
    if (!trailSliderMax.value || parseFloat(trailSliderMax.value) <= 0) {
      trailSliderValue.value = 0
      return
    }
    const amt = parseFloat(newVal) || 0
    const max = parseFloat(trailSliderMax.value)
    let pct = (amt / max) * 100
    pct = Math.max(0, Math.min(100, pct))
    trailSliderValue.value = pct
  },
)
watch(
  () => trailSliderMax.value,
  () => {
    if (!props.amount) trailSliderValue.value = 0
  },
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

watch(
  isPredictionMarket,
  (enabled) => {
    if (!enabled) {
      pmStopPricePolling()
      return
    }
    if (props.executionVenue !== 'LOCAL') update('executionVenue', 'LOCAL')
    if (props.executionMethod !== 'MARKET') update('executionMethod', 'MARKET')
    if (props.triggerPriceRef !== 'LAST') update('triggerPriceRef', 'LAST')
    if (props.rsiMode !== 'NONE') update('rsiMode', 'NONE')
    if (props.rsiThreshold !== '') update('rsiThreshold', '')
  },
  { immediate: true },
)

watch(
  () => [props.marketType, pmExecutionTokenId.value, props.selectedAccount],
  ([marketType]) => {
    if (!isPredictionMarketMarketType(marketType)) {
      pmStopPricePolling()
      resetPmPositionShares()
      return
    }
    void loadPmPositionShares()
    void loadPmTrailRuntime()
  },
  { immediate: true },
)
// ...

const timeframeOptions = [
  { value: '1m', label: '1min' },
  { value: '5m', label: '5min' },
  { value: '15m', label: '15min' },
  { value: '1h', label: '1h' },
  { value: '4h', label: '4h' },
  { value: '12h', label: '12h' },
  { value: '1d', label: '1d' },
  { value: '1w', label: '1w' },
]

const trailExecutionOptions = [
  { value: 'CHASE', label: tGlobal('strategy.strategy_trail.label.chase_order_1s') },
  { value: 'MARKET', label: tGlobal('strategy.strategy_trail.label.market_price') },
]
const trailExecutionVenueOptions = [
  {
    value: 'EXCHANGE',
    label: tGlobal('strategy.strategy_trail.label.execution_venue_exchange_trailing_market'),
  },
  {
    value: 'LOCAL',
    label: tGlobal('strategy.strategy_trail.label.execution_venue_local_trailing'),
  },
]

onMounted(() => {
  if (!props.presetParams?.strategy_name) {
    update('rsiMode', 'NONE')
    update('rsiThreshold', '')
  }
  if (!trailPresetHasAny(['rsiTimeframe', 'rsi_timeframe'])) {
    const savedTf = localStorage.getItem('rsi_default_tf')
    if (savedTf) update('rsiTimeframe', savedTf)
    else update('rsiTimeframe', '15m')
  }

  // 恢复回调模式与不同模式的缓存输入值
  if (!trailPresetHasAny(['callbackMode', 'callback_mode'])) {
    const savedMode = String(localStorage.getItem('trail_callback_mode') || '').toUpperCase()
    if (savedMode === 'DIST' || savedMode === 'PCT') update('callbackMode', savedMode)
  }

  if (!trailPresetHasAny(['callbackRate', 'callback_rate'])) {
    const savedCallbackPct = localStorage.getItem('trail_callback_rate_pct')
    if (savedCallbackPct !== null && savedCallbackPct !== '') update('callbackRate', savedCallbackPct)
  }

  if (!trailPresetHasAny(['callbackDistance', 'callback_distance'])) {
    const savedCallbackDist = localStorage.getItem('trail_callback_distance')
    if (savedCallbackDist !== null && savedCallbackDist !== '')
      update('callbackDistance', savedCallbackDist)
  }

  if (!trailPresetHasAny(['triggerPriceRef', 'trigger_price_ref'])) {
    const savedTriggerPriceRef = localStorage.getItem(TRAIL_TRIGGER_PRICE_REF_STORAGE_KEY)
    if (savedTriggerPriceRef === 'MARK' || savedTriggerPriceRef === 'LAST' || savedTriggerPriceRef === 'INDEX') {
      update('triggerPriceRef', normalizeTrailTriggerPriceRef(savedTriggerPriceRef))
    }
  }

  // 如果当前已经是 RSI 模式 (或者想要恢复 RSI 模式，这里先只处理数值)
  // 复杂的 RSI 模式恢复交给 watcher 处理
})

//  持久化逻辑
watch(
  () => props.callbackMode,
  (val) => {
    const mode = String(val || '').toUpperCase()
    if (mode === 'DIST' || mode === 'PCT') scheduleDeferredStorageWrite('trail_callback_mode', mode)
  },
)

watch(
  () => props.callbackRate,
  (val) => {
    if (val !== null && val !== undefined && String(val) !== '') {
      scheduleDeferredStorageWrite('trail_callback_rate_pct', val)
    }
  },
)

watch(
  () => props.callbackDistance,
  (val) => {
    if (val !== null && val !== undefined && String(val) !== '') {
      scheduleDeferredStorageWrite('trail_callback_distance', val)
    }
  },
)

watch(
  () => props.triggerPriceRef,
  (val) => {
    const normalized = normalizeTrailTriggerPriceRef(val)
    if (normalized === 'MARK' || normalized === 'LAST' || normalized === 'INDEX') {
      scheduleDeferredStorageWrite(TRAIL_TRIGGER_PRICE_REF_STORAGE_KEY, normalized)
    }
  },
)

watch(
  () => [trailTriggerPriceRefOptions.value, props.triggerPriceRef],
  ([allowedValues, triggerRef]) => {
    const normalized = normalizeTrailTriggerPriceRef(triggerRef, allowedValues)
    if (normalized !== String(triggerRef || '').trim().toUpperCase()) {
      update('triggerPriceRef', normalized)
    }
  },
  { immediate: true },
)

watch(
  () => props.rsiThreshold,
  (val) => {
    const normalized = trailNormalizeRsiThresholdInput(val)
    if (String(val ?? '') !== normalized) {
      update('rsiThreshold', normalized)
      return
    }
    if (!val) return
    if (props.rsiMode === '>=') scheduleDeferredStorageWrite('trail_rsi_upper', val)
    if (props.rsiMode === '<=') scheduleDeferredStorageWrite('trail_rsi_lower', val)
  },
)

watch(
  () => props.rsiMode,
  (newMode) => {
    if (newMode === '>=') {
      const saved = localStorage.getItem('trail_rsi_upper')
      if (saved) update('rsiThreshold', saved)
    } else if (newMode === '<=') {
      const saved = localStorage.getItem('trail_rsi_lower')
      if (saved) update('rsiThreshold', saved)
    }
  },
)

const trailToggleRsiMode = () => {
  if (isRsiLocked.value) return

  //  移除对 futuresAction/Side 的判断，直接允许所有模式循环切换
  // 否则会导致方向死锁（例如当前是BUY就无法切到 >=，导致无法变成SELL）
  const allowedModes = ['NONE', '>=', '<=']
  const idx = allowedModes.indexOf(props.rsiMode)
  const next = idx === -1 ? 'NONE' : allowedModes[(idx + 1) % allowedModes.length]
  update('rsiMode', next)
  if (next === 'NONE') update('rsiThreshold', '')
  else update('activationPrice', '')
}

const trailNormalizeRsiThresholdInput = (rawValue) => {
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

const trailHandleRsiThresholdInput = (event) => {
  const normalized = trailNormalizeRsiThresholdInput(event?.target?.value)
  if (event?.target && event.target.value !== normalized) {
    event.target.value = normalized
  }
  update('rsiThreshold', normalized)
}

const rsiPlaceholder = computed(() => {
  if (props.rsiMode === '>=')
    return tGlobal('strategy.strategy_trail.placeholder.recommendation_greater_70')
  if (props.rsiMode === '<=')
    return tGlobal('strategy.strategy_trail.placeholder.recommend_less_30')
  return ''
})
const formattedCurrentPrice = computed(() => {
  const p = parseFloat(props.currentPriceRef)
  if (!p || isNaN(p)) return '--'
  return parseFloat(p.toPrecision(6))
})
const pmFormattedCurrentPrice = computed(() => buildPmPriceSuffixParts(pmReferencePriceText.value))
const trailCurrentPriceForLogic = computed(() => {
  if (!isPredictionMarket.value) return parseFloat(props.currentPriceRef)
  const price = Number(pmReferencePriceText.value)
  return Number.isFinite(price) && price > 0 ? price * 100 : NaN
})
const normalizedCallbackMode = computed(() =>
  String(props.callbackMode || '')
    .trim()
    .toUpperCase() === 'DIST'
    ? 'DIST'
    : 'PCT',
)
const callbackModeLabel = computed(() =>
  normalizedCallbackMode.value === 'DIST'
    ? tGlobal('strategy.strategy_wick.text.offset_mode_distance')
    : tGlobal('strategy.strategy_wick.text.offset_mode_ratio'),
)
const callbackSuffix = computed(() => (normalizedCallbackMode.value === 'DIST' ? 'USD' : '%'))
const pmCallbackSuffix = computed(() =>
  normalizedCallbackMode.value === 'DIST' ? getPmCentSymbol() : '%',
)
const trailActivationSuffix = computed(() => (isPredictionMarket.value ? getPmCentSymbol() : ''))
const callbackInputConfig = computed(() => {
  if (isHyperliquidExchangeVenue.value) {
    return { step: 'any', min: undefined, max: undefined }
  }
  if (normalizedCallbackMode.value === 'DIST') {
    return { step: '0.1', min: undefined, max: undefined }
  }
  if (!isExchangeVenue.value) {
    return { step: '0.01', min: undefined, max: undefined }
  }
  if (isSpotMarket.value && isBinanceExchangeVenue.value) {
    return { step: '0.1', min: '0.1', max: '20' }
  }
  if (isOkxExchangeVenue.value) {
    return { step: '0.01', min: '0.1', max: '100' }
  }
  if (isGateExchangeVenue.value) {
    return { step: '0.01', min: '0.1', max: '10' }
  }
  if (isBybitExchangeVenue.value) {
    return { step: '0.1', min: '0.1', max: '100' }
  }
  if (normalizedExchangeId.value === 'bitget') {
    return { step: '0.01', min: '0.01', max: '10' }
  }
  if (isBinanceExchangeVenue.value) {
    return { step: '0.01', min: '0.1', max: '10' }
  }
  return { step: '0.01', min: undefined, max: undefined }
})
const callbackInputStep = computed(() => callbackInputConfig.value.step)
const callbackInputMin = computed(() => callbackInputConfig.value.min)
const callbackInputMax = computed(() => callbackInputConfig.value.max)
const callbackInputValue = computed(() =>
  normalizedCallbackMode.value === 'DIST' ? props.callbackDistance : props.callbackRate,
)
const isPmCallbackDistanceInput = computed(
  () => isPredictionMarket.value && normalizedCallbackMode.value === 'DIST',
)
const trailAmountPlaceholder = computed(() => {
  if (isBybitExchangeVenue.value) {
    return tGlobal('strategy.strategy_trail.placeholder.bybit_close_all_only')
  }
  if (isPredictionMarket.value) {
    if (showPmTrailAmountTools.value) {
      if (pmPositionLoading.value && pmExecutionTokenId.value) return '...'
      if (pmExecutionTokenId.value) return pmPositionSharesText.value
    }
    return props.orderMode === 'BY_BASE'
      ? tGlobal('ui.app.text.prediction_markets_amount_shares_placeholder')
      : tGlobal('ui.app.text.prediction_markets_amount_placeholder')
  }
  if (props.amountPlaceholder !== null && props.amountPlaceholder !== undefined) {
    return props.amountPlaceholder
  }
  if (props.isFetchingPos && (!props.maxPosition || props.maxPosition == 0)) {
    return '...'
  }
  if (props.showMaxBtn) {
    return props.maxPosition
  }
  return '0.00'
})
const isActivationDisabled = computed(() => props.rsiMode !== 'NONE')
const activationPlaceholder = computed(() => {
  if (props.rsiMode === 'NONE' && !isExchangeVenue.value) {
    return tGlobal('strategy.strategy_trail.placeholder.empty_means_immediate_activation')
  }
  if (props.rsiMode === 'NONE' && isBinanceExchangeVenue.value) {
    if (isSpotMarket.value) {
      return tGlobal('strategy.strategy_trail.placeholder.empty_means_immediate_activation')
    }
    return tGlobal('strategy.strategy_trail.placeholder.empty_means_submit_trigger_ref_price_param0', {
      p0: trailTriggerPriceRefLabel.value,
    })
  }
  if (props.rsiMode === 'NONE' && isExchangeActivationOptionalVenue.value) {
    return tGlobal('strategy.strategy_trail.placeholder.empty_means_immediate_activation')
  }
  if (props.rsiMode === 'NONE') return tGlobal('strategy.strategy_trail.placeholder.required')
  return tGlobal('strategy.strategy_trail.placeholder.triggered_rsi_param0_param1', {
    p0: props.rsiMode,
    p1: props.rsiThreshold || '',
  })
})

const hyperliquidNativeTrailPreview = computed(() => getHyperliquidNativeTrailPreview({
  side: props.futuresSide,
  activationPrice: props.activationPrice,
  currentPrice: trailCurrentPriceForLogic.value,
  callbackMode: normalizedCallbackMode.value,
  callbackRate: props.callbackRate,
  callbackDistance: props.callbackDistance,
}))

const estimatedTriggerPrice = computed(() => {
  const ap = parseFloat(props.activationPrice)
  const cp = trailCurrentPriceForLogic.value

  // RSI模式下无法预估
  if (props.rsiMode !== 'NONE') return '--'

  if (isHyperliquidNativeTrailPresentation.value) {
    const price = hyperliquidNativeTrailPreview.value.triggerPrice
    return Number.isFinite(price) ? (price < 1 ? price.toPrecision(5) : price.toFixed(2)) : '--'
  }

  const activationBase =
    Number.isFinite(ap) && ap > 0
      ? ap
      : isActivationOptional.value && Number.isFinite(cp) && cp > 0
        ? cp
        : NaN
  if (!activationBase || isNaN(activationBase)) return '--'
  const dir = props.futuresSide
  if (!dir) return '--'

  let basePrice = activationBase
  //  如果满足立即激活条件，应以当前价格为基准计算预估触发价
  const suppressImmediateByVenue =
    isRelaxedDirectionExchangeVenue.value && Number.isFinite(ap) && ap > 0
  if (cp > 0 && !suppressImmediateByVenue) {
    if (dir === 'BUY' && activationBase >= cp) basePrice = cp
    else if (dir === 'SELL' && activationBase <= cp) basePrice = cp
  }

  let price = NaN
  if (normalizedCallbackMode.value === 'DIST') {
    const distance = parseFloat(props.callbackDistance)
    if (!Number.isFinite(distance) || distance <= 0) return '--'
    price = dir === 'BUY' ? basePrice + distance : basePrice - distance
  } else {
    const rate = parseFloat(props.callbackRate)
    if (!Number.isFinite(rate) || rate <= 0) return '--'
    price = dir === 'BUY' ? basePrice * (1 + rate / 100) : basePrice * (1 - rate / 100)
  }
  if (!Number.isFinite(price) || price <= 0) return '--'
  if (isPredictionMarket.value) {
    const rounded = Math.round(price * 1e8) / 1e8
    return `${String(rounded).replace(/(\.\d*?[1-9])0+$/u, '$1').replace(/\.0+$/u, '')}${getPmCentSymbol()}`
  }
  return price < 1 ? price.toPrecision(5) : price.toFixed(2)
})
const pmEstimatedTriggerPrice = computed(() => {
  const text = String(estimatedTriggerPrice.value || '').trim()
  if (text === '--') return { amount: '--', suffix: '' }
  if (text.endsWith(getPmCentSymbol())) {
    return { amount: text.slice(0, -1) || '--', suffix: getPmCentSymbol() }
  }
  return buildPmPriceSuffixParts(props.estimatedTriggerPrice)
})

//  策略意图判断逻辑 (DIP/PEAK/CHASE_UP/CHASE_DOWN)
const trailStrategyType = computed(() => {
  const dir = props.futuresSide
  if (!dir) return ''
  const isBuy = dir === 'BUY'
  const current = trailCurrentPriceForLogic.value
  const activation = parseFloat(props.activationPrice)

  if (props.rsiMode !== 'NONE') {
    if (isBuy) return props.rsiMode === '<=' ? 'DIP' : 'CHASE_UP'
    else return props.rsiMode === '>=' ? 'PEAK' : 'CHASE_DOWN'
  }

  // Price Mode
  if (isActivationOptional.value && (!Number.isFinite(activation) || activation <= 0)) {
    return isBuy ? 'CHASE_UP' : 'CHASE_DOWN'
  }
  if (!current || !activation) return ''
  if (isBuy) {
    return activation < current ? 'DIP' : 'CHASE_UP'
  } else {
    return activation > current ? 'PEAK' : 'CHASE_DOWN'
  }
})

// 同步意图给父组件
watch(
  trailStrategyType,
  (val) => {
    emit('update:strategyType', val)
  },
  { immediate: true },
)

const formatTrailDisplayNumber = (rawValue) => {
  const num = Number(rawValue)
  if (!Number.isFinite(num)) return '--'
  const rounded = Math.round(num * 1e8) / 1e8
  let str = String(rounded)
  if (str.includes('e') || str.includes('E')) {
    str = rounded.toFixed(8)
  }
  return str.replace(/(\.\d*?[1-9])0+$/u, '$1').replace(/\.0+$/u, '')
}

const escapeTrailHtmlText = (rawValue) =>
  String(rawValue ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')

const wrapGoldTextHtml = (text) => {
  if (text === '--') return '--'
  return `<b style="color: var(--accent-gold); font-weight: 700;">${escapeTrailHtmlText(text)}</b>`
}

const wrapTrailActionHtml = (text, colorVar) => {
  const colorStyle = colorVar ? `color: ${colorVar}; ` : ''
  return `${tGlobal('strategy.strategy_trail.text.right_side')}<span style="${colorStyle}font-weight: bold">${escapeTrailHtmlText(text)}</span>`
}

const trailDescription = computed(() => {
  const callbackRaw =
    normalizedCallbackMode.value === 'DIST'
      ? parseFloat(props.callbackDistance)
      : parseFloat(props.callbackRate)
  const cb = Number.isFinite(callbackRaw) && callbackRaw > 0 ? callbackRaw : '--'
  const cbNumText = cb === '--' ? '--' : formatTrailDisplayNumber(cb)
  const cbNumHtml = wrapGoldTextHtml(cbNumText)
  const cbDisplay =
    cbNumText === '--'
      ? '--'
      : normalizedCallbackMode.value === 'DIST'
        ? `${cbNumHtml} USD`
        : `${cbNumHtml}%`
  const pmCbDisplay =
    cbNumText === '--'
      ? '--'
      : normalizedCallbackMode.value === 'DIST'
        ? `${cbNumHtml}${getPmCentSymbol()}`
        : `${cbNumHtml}%`
  const amt = props.amount || 0
  const unit = props.orderMode === 'BY_QUOTE' ? 'U' : props.symbol
  const dir = props.futuresSide
  if (!dir) return null

  const isBuy = dir === 'BUY'
  const effectiveCbDisplay = isPredictionMarket.value ? pmCbDisplay : cbDisplay
  const effectiveUnit = isPredictionMarket.value ? 'shares' : unit
  const targetText = isPredictionMarket.value
    ? pmIdentifierHeadingText.value || tGlobal('strategy.strategy_trail.text.target')
    : props.symbol || tGlobal('strategy.strategy_trail.text.target')
  const strategyType = trailStrategyType.value // 使用通过计算属性得出的类型
  const current = trailCurrentPriceForLogic.value
  const activation = parseFloat(props.activationPrice)
  const hasActivation = Number.isFinite(activation) && activation > 0
  const isBinanceSpotNativeDescription =
    isExchangeVenue.value && isBinanceExchangeVenue.value && isSpotMarket.value
  const suppressImmediateByVenue =
    (isRelaxedDirectionExchangeVenue.value ||
      (isBinanceSpotNativeDescription && activation !== current)) &&
    hasActivation
  const isImmediateByVenue = isExchangeVenue.value
    ? ((isBuy && strategyType === 'CHASE_UP') || (!isBuy && strategyType === 'CHASE_DOWN')) &&
      !suppressImmediateByVenue
    : !hasActivation
  const isImmediate =
    props.rsiMode === 'NONE' && isImmediateByVenue

  const act = props.futuresAction

  // 2. 构建动作文本 (带颜色)
  // 基础动作: 开多/开空/平空/平多
  const baseAction =
    isPredictionMarket.value
      ? isBuy
        ? tGlobal('ui.app.text.prediction_markets_side_buy')
        : tGlobal('ui.app.text.prediction_markets_side_sell')
      : act === 'OPEN'
        ? isBuy
          ? tGlobal('strategy.strategy_trail.text.is_buy')
          : tGlobal('strategy.strategy_trail.text.open_short')
        : isBuy
          ? tGlobal('strategy.strategy_trail.text.is_buy_2')
          : tGlobal('strategy.strategy_trail.text.pinduo')

  // 组合词
  let prefix = ''
  let colorVar = ''

  if (strategyType === 'DIP') {
    prefix = tGlobal('strategy.strategy_trail.text.buy_the_dip')
    colorVar = 'var(--accent-green)'
  } else if (strategyType === 'CHASE_UP') {
    prefix = tGlobal('strategy.strategy_trail.text.chasing_the_rise')
    colorVar = 'var(--accent-green)'
  } else if (strategyType === 'PEAK') {
    prefix = tGlobal('strategy.strategy_trail.text.touch_the_top')
    colorVar = 'var(--accent-red)'
  } else if (strategyType === 'CHASE_DOWN') {
    prefix = tGlobal('strategy.strategy_trail.text.kill_or_fall')
    colorVar = 'var(--accent-red)'
  }

  const actionWord = `${prefix}${baseAction}`
  const actionHtml = wrapTrailActionHtml(actionWord, colorVar)
  const methodStr =
    props.executionMethod === 'CHASE'
      ? tGlobal('strategy.strategy_trail.text.chase_limit_order')
      : tGlobal('strategy.strategy_trail.text.market_order')
  let estPrice = estimatedTriggerPrice.value
  if (isBinanceSpotNativeDescription && hasActivation && props.rsiMode === 'NONE') {
    const price =
      normalizedCallbackMode.value === 'DIST'
        ? activation + (isBuy ? callbackRaw : -callbackRaw)
        : activation * (1 + (isBuy ? callbackRaw : -callbackRaw) / 100)
    estPrice =
      Number.isFinite(callbackRaw) && callbackRaw > 0 && Number.isFinite(price) && price > 0
        ? (price < 1 ? price.toPrecision(5) : price.toFixed(2))
        : '--'
  }

  if (isHyperliquidNativeTrailPresentation.value && props.rsiMode === 'NONE') {
    const preview = hyperliquidNativeTrailPreview.value
    const activationKey = !preview.hasActivation
      ? 'hl_native_activation_empty'
      : preview.immediate
        ? 'hl_native_activation_met'
        : preview.isBuy ? 'hl_native_buy_activation' : 'hl_native_sell_activation'
    const activationDescription = tGlobal(`strategy.strategy_trail.text.${activationKey}`, {
      p0: escapeTrailHtmlText(targetText),
      p1: wrapGoldTextHtml(formatTrailDisplayNumber(activation)),
    })
    const trackingDescription = tGlobal(
      preview.isBuy ? 'strategy.strategy_trail.text.hl_native_buy_tracking' : 'strategy.strategy_trail.text.hl_native_sell_tracking',
      { p0: effectiveCbDisplay, p1: actionHtml, p2: amt, p3: effectiveUnit },
    )
    const trackType = tGlobal(preview.isBuy ? 'strategy.strategy_trail.text.is_buy_3' : 'strategy.strategy_trail.text.highest_price')
    return {
      main: `${activationDescription}${trackingDescription}`,
      sub: estPrice !== '--' ? tGlobal(
        preview.immediate ? 'strategy.strategy_trail.text.hl_native_est_current' : 'strategy.strategy_trail.text.hl_native_est_activation',
        { p0: estPrice, p1: trackType },
      ) : null,
    }
  }

  // 3. 构建详细文本
  // 场景 ① ②: 价格常规
  if (props.rsiMode === 'NONE' && !isImmediate) {
    let isRiseTrigger = !isBuy
    if (
      Number.isFinite(current) &&
      current > 0 &&
      Number.isFinite(activation) &&
      activation > 0
    ) {
      isRiseTrigger = activation >= current
    }
    const activationText = hasActivation ? formatTrailDisplayNumber(activation) : '--'
    const triggerCondValue = hasActivation ? wrapGoldTextHtml(activationText) : '--'
    const triggerCond = isRiseTrigger ? `≥${triggerCondValue}` : `≤${triggerCondValue}`
    const triggerMoveWord = isRiseTrigger
      ? tGlobal('strategy.strategy_trail.text.rise')
      : tGlobal('strategy.strategy_trail.text.is_buy_6')
    const trackType = isBuy
      ? tGlobal('strategy.strategy_trail.text.is_buy_3')
      : tGlobal('strategy.strategy_trail.text.highest_price')
    const callbackMoveDesc =
      strategyType === 'CHASE_UP'
        ? tGlobal('strategy.strategy_trail.text.relative_lowest_rise')
        : strategyType === 'CHASE_DOWN'
          ? tGlobal('strategy.strategy_trail.text.relative_highest_fall')
          : isBuy
            ? tGlobal('strategy.strategy_trail.text.after_bottom_rebound')
            : tGlobal('strategy.strategy_trail.text.after_top_retracement')
    const est = estPrice && estPrice !== '--' ? estPrice : null
    const estAnchorLabel =
      strategyType === 'CHASE_UP'
        ? tGlobal('strategy.strategy_trail.text.is_buy_9')
        : strategyType === 'CHASE_DOWN'
          ? tGlobal('strategy.strategy_trail.text.highest_in_decline')
          : isBuy
            ? tGlobal('strategy.strategy_trail.text.is_buy_8')
            : tGlobal('strategy.strategy_trail.text.highest_rise')

    const isChaseTextPattern = strategyType === 'CHASE_UP' || strategyType === 'CHASE_DOWN'
    return {
      main: isChaseTextPattern
        ? tGlobal('strategy.strategy_trail.text.main_chase', {
            p0: targetText,
            p1: triggerMoveWord,
            p2: triggerCond,
            p3: trackType,
            p4: callbackMoveDesc,
            p5: effectiveCbDisplay,
            p6: methodStr,
            p7: actionHtml,
            p8: amt,
            p9: effectiveUnit,
          })
        : tGlobal('strategy.strategy_trail.text.main', {
            p0: targetText,
            p1: triggerMoveWord,
            p2: triggerCond,
            p3: trackType,
            p4: callbackMoveDesc,
            p5: effectiveCbDisplay,
            p6: methodStr,
            p7: actionHtml,
            p8: amt,
            p9: effectiveUnit,
          }),
      sub: est
        ? tGlobal('strategy.strategy_trail.text.est', {
            p0: estAnchorLabel,
            p1: baseAction,
            p2: est,
          })
        : null,
    }
  }

  // 场景 ③ ④: 价格立即激活
  if (props.rsiMode === 'NONE' && isImmediate) {
    const trackType = isBuy
      ? tGlobal('strategy.strategy_trail.text.is_buy_3')
      : tGlobal('strategy.strategy_trail.text.highest_price')
    // Case 3 (追涨): 记录最低价格 -> 上涨4% (相比最低)
    // Case 4 (杀跌): 记录最高价格 -> 下跌4% (相比最高)
    const directionStr = isBuy
      ? tGlobal('strategy.strategy_trail.text.is_buy_5')
      : tGlobal('strategy.strategy_trail.text.fall')
    const est = estPrice && estPrice !== '--' ? estPrice : null
    const isBnExchangeAutoActivation =
      isExchangeVenue.value &&
      isBinanceExchangeVenue.value &&
      !isBinanceSpotNativeDescription &&
      !hasActivation
    const isOkxEmptyActivationImmediate =
      isExchangeVenue.value && isOkxExchangeVenue.value && !hasActivation
    const isBybitEmptyActivationImmediate =
      isExchangeVenue.value && isBybitExchangeVenue.value && !hasActivation
    const isLocalEmptyActivationImmediate =
      !isExchangeVenue.value && !hasActivation
    const isBybitCloseReverseImmediate =
      isExchangeVenue.value &&
      isBybitExchangeVenue.value &&
      act === 'CLOSE' &&
      hasActivation &&
      Number.isFinite(current) &&
      current > 0 &&
      ((isBuy && activation > current) || (!isBuy && activation < current))
    const shouldRemoveImmediatePrefix =
      isBinanceSpotNativeDescription ||
      isLocalEmptyActivationImmediate ||
      isOkxEmptyActivationImmediate ||
      isBybitEmptyActivationImmediate ||
      isBybitCloseReverseImmediate
    const immediateAmountDisplay =
      isExchangeVenue.value && isBybitExchangeVenue.value && !hasActivation
        ? tGlobal('strategy.strategy_trail.text.all')
        : amt

    return {
      main: isBnExchangeAutoActivation
        ? tGlobal('strategy.strategy_trail.text.main_exchange_auto_activation', {
            p0: wrapGoldTextHtml(trailTriggerPriceRefLabel.value),
            p1: trackType,
            p2: trackType,
            p3: directionStr,
            p4: effectiveCbDisplay,
            p5: methodStr,
            p6: actionHtml,
            p7: amt,
            p8: effectiveUnit,
          })
        : shouldRemoveImmediatePrefix
          ? tGlobal('strategy.strategy_trail.text.main_2_without_prefix', {
              p0: trackType,
              p1: trackType,
              p2: directionStr,
              p3: effectiveCbDisplay,
              p4: methodStr,
              p5: actionHtml,
              p6: immediateAmountDisplay,
              p7: effectiveUnit,
            })
          : tGlobal('strategy.strategy_trail.text.main_2', {
              p0: wrapGoldTextHtml(tGlobal('strategy.strategy_trail.text.activation_condition_met')),
              p1: trackType,
              p2: trackType,
              p3: directionStr,
              p4: effectiveCbDisplay,
              p5: methodStr,
              p6: actionHtml,
              p7: immediateAmountDisplay,
              p8: effectiveUnit,
            }),
      sub: est
        ? tGlobal('strategy.strategy_trail.text.est', {
            p0: isBuy
              ? tGlobal('strategy.strategy_trail.text.is_buy_9')
              : tGlobal('strategy.strategy_trail.text.highest_in_decline'),
            p1: baseAction,
            p2: est,
          })
        : null,
    }
  }

  // 场景 ⑤ ~ ⑧: RSI
  if (props.rsiMode !== 'NONE') {
    const tf = props.rsiTimeframe
    const sign = props.rsiMode === '>=' ? '≥' : '≤'
    const val = props.rsiThreshold
    const trackType = isBuy
      ? tGlobal('strategy.strategy_trail.text.is_buy_3')
      : tGlobal('strategy.strategy_trail.text.highest_price')

    // 动作描述
    // Case 5, 6 (Dip/Peak): 见底反弹 / 见顶回撤
    // Case 7, 8 (Chase): 记录最低上涨 / 记录最高下跌
    let conditionDesc = ''
    if (strategyType === 'DIP')
      conditionDesc = tGlobal('strategy.strategy_trail.text.condition_desc', { p0: effectiveCbDisplay })
    else if (strategyType === 'PEAK')
      conditionDesc = tGlobal('strategy.strategy_trail.text.condition_desc_2', { p0: effectiveCbDisplay })
    else if (strategyType === 'CHASE_UP')
      conditionDesc = tGlobal('strategy.strategy_trail.text.condition_desc_3', { p0: effectiveCbDisplay })
    else if (strategyType === 'CHASE_DOWN')
      conditionDesc = tGlobal('strategy.strategy_trail.text.condition_desc_4', { p0: effectiveCbDisplay })

    return {
      main: tGlobal('strategy.strategy_trail.text.main_3', {
        p0: targetText,
        p1: tf,
        p2: sign,
        p3: val,
        p4: trackType,
        p5: conditionDesc,
        p6: methodStr,
        p7: actionHtml,
        p8: amt,
        p9: effectiveUnit,
      }),
      sub: tGlobal('strategy.strategy_trail.text.sub'),
    }
  }

  return null
})

const callbackLabel = computed(() => {
  if (!props.futuresSide) return tGlobal('strategy.strategy_trail.text.callback_range')
  const type = trailStrategyType.value

  if (type === 'CHASE_UP') return tGlobal('strategy.strategy_trail.text.continue_to_increase')
  if (type === 'CHASE_DOWN') return tGlobal('strategy.strategy_trail.text.continue_to_fall')

  return props.futuresSide === 'BUY'
    ? tGlobal('strategy.strategy_trail.text.rebound_range')
    : tGlobal('strategy.strategy_trail.text.retracement_range')
})

const trailToggleCallbackMode = () => {
  if (isLocked('callbackRate')) return
  const nextMode = normalizedCallbackMode.value === 'DIST' ? 'PCT' : 'DIST'
  update('callbackMode', nextMode)
}

const trailHandleExecutionVenueChange = (value) => {
  update('executionVenue', String(value || '').toUpperCase() === 'EXCHANGE' ? 'EXCHANGE' : 'LOCAL')
}

const trailToggleTriggerPriceRef = (event) => {
  if (isTriggerPriceRefLocked.value) return
  const allowedValues = trailTriggerPriceRefOptions.value
  if (!Array.isArray(allowedValues) || allowedValues.length <= 1) return
  const currentIndex = allowedValues.indexOf(normalizedTriggerPriceRef.value)
  const next = allowedValues[(currentIndex + 1 + allowedValues.length) % allowedValues.length]
  update('triggerPriceRef', next)
  scheduleDeferredStorageWrite(TRAIL_TRIGGER_PRICE_REF_STORAGE_KEY, next)
  const btn = event?.currentTarget
  if (btn && typeof btn.blur === 'function') {
    btn.blur()
  }
}

onUnmounted(() => {
  flushAllDeferredStorageWrites()
})

const trailUpdateCallbackValue = (event) => {
  const inputEl = event?.target
  const rawValue = String(inputEl?.value ?? '')

  if (normalizedCallbackMode.value === 'DIST') {
    const nextValue = isPmCallbackDistanceInput.value
      ? normalizePmCentsDistanceInputText(rawValue)
      : rawValue
    if (inputEl && inputEl.value !== nextValue) inputEl.value = nextValue
    update('callbackDistance', nextValue)
    return
  }
  update('callbackRate', rawValue)
}

const trailUpdateActivationPrice = (event) => {
  const inputEl = event?.target
  const rawValue = String(inputEl?.value ?? '')
  const nextValue = isPredictionMarket.value ? normalizePmCentsInputText(rawValue) : rawValue
  if (inputEl && inputEl.value !== nextValue) inputEl.value = nextValue
  update('activationPrice', nextValue)
}

const trailNormalizeActivationPriceBlur = (event) => {
  if (!isPredictionMarket.value) return
  const nextValue = normalizePmCentsBlurText(event?.target?.value ?? props.activationPrice)
  if (event?.target && event.target.value !== nextValue) event.target.value = nextValue
  update('activationPrice', nextValue)
}

const trailNormalizeCallbackValueBlur = (event) => {
  if (!isPmCallbackDistanceInput.value) return
  const nextValue = normalizePmCentsDistanceBlurText(
    event?.target?.value ?? props.callbackDistance,
  )
  if (event?.target && event.target.value !== nextValue) event.target.value = nextValue
  update('callbackDistance', nextValue)
}

//  按钮文字逻辑
const trailSubmitButtonText = computed(() => {
  if (props.mode === 'EMBEDDED')
    return tGlobal('strategy.strategy_trail.button.confirm_configuration')

  // [Refactor] Simplified validation
  if (!props.futuresSide) return tGlobal('strategy.strategy_trail.button.please_select_direction')

  if (props.rsiMode !== 'NONE') {
    if (!props.rsiThreshold) return tGlobal('strategy.strategy_trail.text.enter_rsi_threshold')
  } else {
    if (!props.activationPrice && !isActivationOptional.value)
      return tGlobal('strategy.strategy_trail.text.enter_activation_price')
  }
  const dir = props.futuresSide
  if (!dir) return tGlobal('strategy.strategy_trail.text.calculating')

  if (isPredictionMarket.value) {
    return dir === 'BUY'
      ? tGlobal('strategy.strategy_trail.text.follow_up_buy')
      : tGlobal('strategy.strategy_trail.text.follow_up_sell')
  }

  const act = props.futuresAction
  if (String(props.marketType || '').trim().toUpperCase() === 'SPOT') {
    return dir === 'BUY'
      ? tGlobal('strategy.strategy_trail.text.follow_up_buy')
      : tGlobal('strategy.strategy_trail.text.follow_up_sell')
  }
  if (act === 'OPEN')
    return dir === 'BUY'
      ? tGlobal('strategy.strategy_trail.text.follow_up_open_long')
      : tGlobal('strategy.strategy_trail.text.follow_up_open_short')
  return dir === 'BUY'
    ? tGlobal('strategy.strategy_trail.text.tracking_flat')
    : tGlobal('strategy.strategy_trail.text.follow_pinduo')
})

//  按钮样式逻辑
const trailSubmitButtonClass = computed(() => {
  // [Modified] Removed embedded purple check
  if (!props.futuresSide) return 'btn-gray'
  if (props.rsiMode !== 'NONE') return props.futuresSide === 'BUY' ? 'btn-green' : 'btn-red'
  if (!isPredictionMarket.value && !props.activationPrice && !isActivationOptional.value) return 'btn-gray'
  return props.futuresSide === 'BUY' ? 'btn-green' : 'btn-red'
})

//  禁用逻辑
const trailIsSubmitDisabled = computed(() => {
  if (props.isSubmitting) return true

  if (!props.futuresSide) return true
  if (props.rsiMode !== 'NONE') return props.rsiThreshold === '' || props.rsiThreshold === null
  if (isPredictionMarket.value) return false
  if (!props.activationPrice && !isActivationOptional.value) return true

  return false
})

const trailButtonClass = computed(() => {
  return props.futuresSide === 'SELL' ? 'btn-red' : ''
})

const showTrailAmountSlider = computed(() => {
  if (isPredictionMarket.value) return showPmTrailAmountTools.value
  if (props.orderMode !== 'BY_BASE') return false
  if (props.marketType === 'FUTURES') return props.futuresAction === 'CLOSE'
  if (props.marketType === 'SPOT') return props.futuresSide === 'SELL'
  return false
})

defineExpose({
  pmForm,
  pmExecutionTokenId,
  pmSelectedOption,
  pmReferencePriceText,
})
const instantScenarioAvailable = computed(() => props.executionVenue === 'EXCHANGE' && (props.marketType === 'FUTURES' || (props.marketType === 'SPOT' && ['binance', 'bn', 'okx'].includes(props.exchangeId))) && props.rsiMode === 'NONE')
const { enabled: instantEnabled, available: instantAvailable, takeSubmitInstant } = useInstantOrder(props, 'trail', instantScenarioAvailable, isLocked)
</script>

<template>
  <div class="trail-layout-container prediction-market-strategy">
    <!-- 新增：右上角说明图标 -->
    <div class="abs-help-container">
      <InfoIcon
        :title="$t('strategy.strategy_trail.tooltip.track_delegation_trail_description')"
        align="right"
        width="340px"
      >
        <div class="tt-desc">
          <b>{{ $t('strategy.strategy_trail.text.core_logic') }}</b
          >{{
            $t(
              'strategy.strategy_trail.text.waiting_price_reach_activation_condition_continue_track_extreme_price_highest_slash_lowest_point_automatically',
            )
          }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_trail.text.activation_conditions_choose_one_two')
          }}</b>
          <b>{{ $t('strategy.strategy_trail.text.price_activation_default') }}</b>
          <br />{{
            $t(
              'strategy.strategy_trail.text.entering_activation_price_system_automatically_determines_direction_activation_price_current_price_open_short',
            )
          }}
          <br />{{
            $t(
              'strategy.strategy_trail.text.wait_price_reach_activation_price_starting_track_extreme_value',
            )
          }}
          <br /><br />
          <b>{{ $t('strategy.strategy_trail.text.rsi_activation_optional') }}</b>
          <br />{{
            $t(
              'strategy.strategy_trail.text.set_rsi_threshold_30_oversold_open_long_70_overbought_open_short',
            )
          }}
          <br />{{
            $t(
              'strategy.strategy_trail.text.wait_rsi_indicator_meet_conditions_starting_track_extreme_values',
            )
          }}
          <br />{{
            $t('strategy.strategy_trail.text.price_activation_automatically_disabled_rsi_enabled')
          }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_trail.text.tracking_mechanism')
          }}</b>
          {{ $t('strategy.strategy_trail.text.activation_system_continues_record_price_extremes') }}
          <br />• <b>{{ $t('strategy.strategy_trail.text.open_multiple_scenarios') }}</b
          >{{
            $t(
              'strategy.strategy_trail.text.track_lowest_price_execute_transaction_price_rebounds_lowest_price_1_callback',
            )
          }}
          <br />• <b>{{ $t('strategy.strategy_trail.text.open_short_scenario') }}</b
          >{{
            $t(
              'strategy.strategy_trail.text.track_highest_price_execute_transaction_price_falls_back_highest_price_1_callback',
            )
          }}
          <br /><br />
          <b>{{ $t('strategy.strategy_trail.text.dynamic_monitoring_frequency') }}</b>
          <br />{{
            $t(
              'strategy.strategy_trail.text.price_close_extreme_value_1_distance_0_2_seconds_extremely_fast_monitoring',
            )
          }}
          <br />{{
            $t(
              'strategy.strategy_trail.text.price_far_extreme_value_greater_1_distance_1_second_standby_monitoring',
            )
          }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_trail.text.exchange_execution_boundaries')
          }}</b>
          • {{ $t('strategy.strategy_trail.text.exchange_execution_boundaries_line_1') }}
          <br />• {{ $t('strategy.strategy_trail.text.exchange_execution_boundaries_line_2') }}
          <br />• {{ $t('strategy.strategy_trail.text.exchange_execution_boundaries_line_3') }}
        </div>
      </InfoIcon>
    </div>
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <template v-if="isPredictionMarket">
          <div class="split-labels-row">
            <label class="flex-1">{{ $t('ui.app.text.prediction_markets_direction_label') }}</label>
            <label class="flex-1">{{ $t('ui.app.text.prediction_markets_outcome_label') }}</label>
          </div>
          <div class="split-inputs-row">
            <div class="segmented-control flex-1 pm-direction-control" :class="lockClass('futuresSide')">
              <input autocomplete="off"
                type="radio"
                id="trailPmBuy"
                value="BUY"
                :checked="futuresSide === 'BUY'"
                @change="update('futuresSide', 'BUY')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="trailPmBuy" class="BUY">{{ $t('ui.app.text.prediction_markets_side_buy') }}</label>
              <input autocomplete="off"
                type="radio"
                id="trailPmSell"
                value="SELL"
                :checked="futuresSide === 'SELL'"
                @change="update('futuresSide', 'SELL')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="trailPmSell" class="SELL">{{ $t('ui.app.text.prediction_markets_side_sell') }}</label>
            </div>
            <div class="segmented-control flex-1 pm-outcome-control disabled-mode">
              <input autocomplete="off" type="radio" id="trailPmOutcomeYes" value="YES" :checked="pmForm.outcomeSide === 'YES'" disabled />
              <label for="trailPmOutcomeYes">{{ pmOutcomeLabels.left }}</label>
              <input autocomplete="off" type="radio" id="trailPmOutcomeNo" value="NO" :checked="pmForm.outcomeSide === 'NO'" disabled />
              <label for="trailPmOutcomeNo">{{ pmOutcomeLabels.right }}</label>
            </div>
          </div>
        </template>
        <template v-else-if="marketType === 'SPOT'">
          <div class="label-row">
            <label>{{ $t('strategy.strategy_limit.text.spot_direction') }}</label>
          </div>
          <div class="segmented-control" :class="lockClass('futuresSide')">
            <input autocomplete="off"
              type="radio"
              id="trailSpotBuy"
              value="BUY"
              :checked="futuresSide === 'BUY'"
              @change="update('futuresSide', 'BUY')"
              :disabled="isLocked('futuresSide')"
            />
            <label for="trailSpotBuy" class="BUY">{{
              $t('strategy.strategy_limit.text.buy')
            }}</label>
            <input autocomplete="off"
              type="radio"
              id="trailSpotSell"
              value="SELL"
              :checked="futuresSide === 'SELL'"
              @change="update('futuresSide', 'SELL')"
              :disabled="isLocked('futuresSide')"
            />
            <label for="trailSpotSell" class="SELL">{{
              $t('strategy.strategy_limit.text.sell')
            }}</label>
          </div>
        </template>
        <template v-else-if="marketType === 'FUTURES'">
          <div class="split-labels-row">
            <label class="flex-1">{{ $t('strategy.strategy_trail.text.position') }}</label>
            <label class="flex-1">{{ $t('strategy.strategy_trail.text.direction') }}</label>
          </div>
          <div class="split-inputs-row">
            <div class="segmented-control flex-1" :class="lockClass('futuresAction')">
              <input autocomplete="off"
                type="radio"
                id="fOpenT"
                value="OPEN"
                :checked="futuresAction === 'OPEN'"
                @change="trailHandleFuturesActionChange('OPEN')"
                :disabled="isLocked('futuresAction')"
              /><label for="fOpenT">{{ $t('strategy.strategy_trail.text.open_a_position') }}</label>
              <input autocomplete="off"
                type="radio"
                id="fCloseT"
                value="CLOSE"
                :checked="futuresAction === 'CLOSE'"
                @change="trailHandleFuturesActionChange('CLOSE')"
                :disabled="isLocked('futuresAction')"
              /><label for="fCloseT">{{ $t('strategy.strategy_trail.text.close_position') }}</label>
            </div>
            <div class="segmented-control flex-1" :class="lockClass('futuresSide')">
              <input autocomplete="off"
                type="radio"
                id="sideBuyT"
                value="BUY"
                :checked="futuresSide === 'BUY'"
                @change="update('futuresSide', 'BUY')"
                :disabled="isLocked('futuresSide')"
              /><label for="sideBuyT" :class="futuresSide">
                <span class="order-entry-side-text is-stacked">{{
                  futuresAction === 'OPEN'
                    ? $t('strategy.strategy_trail.text.is_buy')
                    : $t('strategy.strategy_trail.text.is_buy_2')
                }}</span>
              </label>
              <input autocomplete="off"
                type="radio"
                id="sideSellT"
                value="SELL"
                :checked="futuresSide === 'SELL'"
                @change="update('futuresSide', 'SELL')"
                :disabled="isLocked('futuresSide')"
              /><label for="sideSellT" :class="futuresSide">
                <span class="order-entry-side-text is-stacked">{{
                  futuresAction === 'OPEN'
                    ? $t('strategy.strategy_trail.text.open_short')
                    : $t('strategy.strategy_trail.text.pinduo')
                }}</span>
              </label>
            </div>
          </div>
        </template>
        <div v-else class="empty-placeholder"></div>
      </div>

      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_trail.text.market_type') }}</label>
        <div class="segmented-control market-type-control" :class="lockClass('marketType')">
          <input autocomplete="off"
            type="radio"
            id="futuresT"
            value="FUTURES"
            :checked="marketType === 'FUTURES'"
            @change="update('marketType', 'FUTURES')"
            :disabled="isLocked('marketType')"
          /><label for="futuresT">{{ $t('strategy.strategy_trail.text.futures') }}</label>
          <input autocomplete="off"
            type="radio"
            id="spotT"
            value="SPOT"
            :checked="marketType === 'SPOT'"
            @change="update('marketType', 'SPOT')"
            :disabled="isLocked('marketType')"
          /><label for="spotT">{{ $t('strategy.strategy_trail.text.spot_goods') }}</label>
          <template v-if="predictionMarketEnabled">
            <input autocomplete="off"
              type="radio"
              id="trailPm"
              value="PM"
              :checked="marketType === 'PM'"
              @change="update('marketType', 'PM')"
              :disabled="isLocked('marketType')"
            /><label for="trailPm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
          </template>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_trail.text.execution_venue') }}</label>
        <div class="custom-select-wrapper" :class="[lockClass('executionVenue'), { 'disabled-mode': isPredictionMarket }]">
          <CustomSelect
            :modelValue="isPredictionMarket ? 'LOCAL' : normalizedExecutionVenue"
            @update:modelValue="trailHandleExecutionVenueChange"
            :options="isPredictionMarket ? [{ value: 'LOCAL', label: $t('strategy.strategy_trail.label.execution_venue_local_trailing') }] : trailExecutionVenueOptions"
            storage-key="trail_execution_venue"
            :disabled="isPredictionMarket || isLocked('executionVenue')"
          />
        </div>
      </div>
      <div class="form-item-group">
        <div class="split-labels-row rsi-label-row">
          <label>{{ $t('strategy.strategy_trail.text.rsi_trigger_optional') }}</label
          ><label>{{ $t('strategy.strategy_trail.text.rsi_level') }}</label>
        </div>
        <div class="rsi-controls-row">
          <div class="rsi-group-left">
            <div class="rsi-mode-wrap" :class="{ 'rsi-locked': isRsiLocked }">
              <FloatingTooltip
                placement="top"
                align="center"
                :disabled="!(isRsiLocked && !isExchangeVenue)"
                tooltip-class="trail-rsi-lock-floating-tooltip"
              >
                <button
                  class="condition-btn rsi-btn"
                  @click="trailToggleRsiMode"
                  :disabled="isPredictionMarket || isLocked('rsiMode') || isRsiLocked"
                  :class="[lockClass('rsiMode'), { 'disabled-mode': isExchangeVenue || isPredictionMarket }]"
                >
                  {{
                    isPredictionMarket
                      ? $t('strategy.strategy_trail.text.none')
                      : rsiMode === 'NONE'
                      ? $t('strategy.strategy_trail.text.none')
                      : rsiMode === '>='
                        ? '≥'
                        : '≤'
                  }}
                </button>
                <template #content>
                  <span class="tt-desc">{{ rsiLockTooltipText }}</span>
                </template>
              </FloatingTooltip>
            </div>
            <div
              class="input-wrapper compact-wrapper rsi-input"
              :class="[lockClass('rsiThreshold'), { 'disabled-mode': props.rsiMode === 'NONE' }]"
            >
              <input autocomplete="off"
                v-number-input
                min="0"
                type="number"
                :value="isPredictionMarket ? '' : rsiThreshold"
                @input="trailHandleRsiThresholdInput"
                :disabled="isPredictionMarket || isRsiThresholdDisabled"
                :placeholder="isPredictionMarket ? '' : rsiPlaceholder"
                class="no-border center-text"
              />
            </div>
          </div>
          <div
            class="rsi-group-right"
            :class="[lockClass('rsiTimeframe'), { 'disabled-mode': props.rsiMode === 'NONE' }]"
          >
            <CustomSelect
              :modelValue="isPredictionMarket ? '15m' : rsiTimeframe"
              @update:modelValue="(val) => update('rsiTimeframe', val)"
              :options="timeframeOptions"
              storage-key="rsi_default_tf"
              :disabled="isPredictionMarket || isRsiTimeframeDisabled"
            />
          </div>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div v-if="!isPredictionMarket" class="label-row">
          <label>{{ $t('strategy.strategy_trail.text.trading_pair') }}</label>
          <RefreshBtn
            @click="emit('startPricePoll')"
            :title="$t('strategy.strategy_trail.tooltip.click_get_real_time_prices')"
          />
        </div>
        <div v-else class="order-entry-picker-wrapper">
          <PredictionMarketIdentifierPicker class="order-entry-aligned-picker"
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
                :loading="pmPriceLoading || pmPositionLoading"
                @click="refreshPmTrailRuntime"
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
        <TradePairSymbolInput
          v-if="!isPredictionMarket"
          :class="lockClass('symbol')"
          :symbol="symbol"
          :suggested-symbol="suggestedSymbol"
          :quote-currency="quoteCurrency"
          :exchange-id="exchangeId"
          :separator="marketType === 'SPOT' ? '/' : '-'"
          :disabled="isLocked('symbol')"
          @update:symbol="update('symbol', $event)"
          @update:quoteCurrency="update('quoteCurrency', $event)"
          @tab-complete="emit('handleTabComplete')"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_trail.text.activation_price') }}</label>
        <div class="split-inputs-row trail-activation-row">
          <div
            class="input-wrapper trail-activation-main"
            :class="[
              { disabled: isActivationDisabled },
              lockClass('activationPrice'),
              { 'trail-activation-input': true, 'suffix-input': isPredictionMarket },
            ]"
          >
            <input autocomplete="off"
              v-number-input
              :min="isPredictionMarket ? undefined : 0"
              :type="isPredictionMarket ? 'text' : 'number'"
              :inputmode="isPredictionMarket ? 'decimal' : undefined"
              :value="activationPrice"
              @input="trailUpdateActivationPrice"
              @blur="trailNormalizeActivationPriceBlur"
              :placeholder="isPredictionMarket ? $t('strategy.strategy_trail.placeholder.empty_means_immediate_activation') : activationPlaceholder"
              class="no-border"
              :disabled="isActivationDisabled || isLocked('activationPrice')"
              :style="activationInputStyle"
            /><span v-if="isPredictionMarket" class="suffix pm-price-suffix-inline">{{ trailActivationSuffix }}</span>
          </div>
          <div class="trail-trigger-ref-tooltip-wrap trail-trigger-ref-col">
            <FloatingTooltip
              placement="left"
              align="center"
              :disabled="!isExchangeVenue"
              tooltip-class="dense-floating-tooltip trail-trigger-reference-floating-tooltip"
            >
              <button
                class="trail-trigger-price-ref-btn"
                :class="[
                  isPredictionMarket ? lockClass('pmTriggerPriceType') : lockClass('triggerPriceRef'),
                  { 'disabled-mode': !isPredictionMarket && isTriggerPriceRefSingleOption },
                ]"
                :disabled="isPredictionMarket ? isLocked('pmTriggerPriceType') : isTriggerPriceRefLocked"
                @click="isPredictionMarket ? trailTogglePmTriggerPriceType() : trailToggleTriggerPriceRef()"
              >
                {{ isPredictionMarket ? trailPmTriggerPriceTypeLabel : trailTriggerPriceRefLabel }}
              </button>
              <template #content>
                <div class="tt-desc">{{ trailTriggerPriceRefTooltipText }}</div>
              </template>
            </FloatingTooltip>
          </div>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ callbackLabel }}</label>
        <div class="split-inputs-row trail-callback-row">
          <button
            type="button"
            class="condition-btn callback-mode-btn flex-1"
            :class="lockClass('callbackRate')"
            :disabled="isLocked('callbackRate')"
            @click="trailToggleCallbackMode"
          >
            {{ callbackModeLabel }}
          </button>
          <div class="input-wrapper callback-wrapper flex-1" :class="lockClass('callbackRate')">
            <input autocomplete="off"
              v-number-input
              :type="isPmCallbackDistanceInput ? 'text' : 'number'"
              :inputmode="isPmCallbackDistanceInput ? 'decimal' : undefined"
              :value="callbackInputValue"
              @input="trailUpdateCallbackValue($event)"
              @blur="trailNormalizeCallbackValueBlur"
              class="no-border text-left padding-left"
              :step="callbackInputStep"
              :min="isPmCallbackDistanceInput ? undefined : (callbackInputMin ?? 0)"
              :max="isPmCallbackDistanceInput ? undefined : callbackInputMax"
              :disabled="isLocked('callbackRate')"
            /><span class="suffix-percent">{{ isPredictionMarket ? pmCallbackSuffix : callbackSuffix }}</span>
          </div>
        </div>
      </div>
      <div class="form-item-group">
        <div class="callback-labels-row">
          <label class="flex-1">{{
            isPredictionMarket
              ? trailPmTriggerPriceTypeLabel
              : $t('strategy.strategy_trail.text.real_time_price')
          }}</label>
          <label class="flex-1">{{ $t('strategy.strategy_trail.text.estimated_trigger') }}</label>
        </div>
        <div class="split-inputs-row trail-price-row">
          <div class="input-wrapper read-only-wrapper flex-1">
            <span
              class="price-value"
              :class="priceTrend === 'up' ? 'text-up' : priceTrend === 'down' ? 'text-down' : ''"
              >
                <template v-if="isPredictionMarket">
                  {{ pmFormattedCurrentPrice.amount }}<span v-if="pmFormattedCurrentPrice.suffix" class="pm-price-suffix-inline trail-pm-readonly-suffix">{{ pmFormattedCurrentPrice.suffix }}</span>
                </template>
                <template v-else>{{ formattedCurrentPrice }}</template>
              </span
            >
          </div>
          <div class="trail-center-arrow">→</div>
          <div class="input-wrapper read-only-wrapper flex-1 est-price-box">
            <span class="est-price-label">≈</span
            ><span class="est-price-value">
              <template v-if="isPredictionMarket">
                {{ pmEstimatedTriggerPrice.amount }}<span v-if="pmEstimatedTriggerPrice.suffix" class="pm-price-suffix-inline trail-pm-readonly-suffix">{{ pmEstimatedTriggerPrice.suffix }}</span>
              </template>
              <template v-else>{{ estimatedTriggerPrice }}</template>
            </span>
          </div>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_trail.text.execution_method') }}</label>
        <div
          class="custom-select-wrapper"
          :class="[lockClass('executionMethod'), { 'disabled-mode': isExchangeVenue || isPredictionMarket }]"
        >
          <CustomSelect
            :modelValue="isPredictionMarket ? 'MARKET' : executionMethod"
            @update:modelValue="(val) => !isPredictionMarket && update('executionMethod', val)"
            :options="isPredictionMarket ? [{ value: 'MARKET', label: $t('strategy.strategy_trail.label.market_price') }] : trailExecutionOptions"
            storage-key="trail_default_exec_type"
            :disabled="isPredictionMarket || isExecutionMethodLockedByVenue"
          />
        </div>
      </div>
      <div class="form-item-group">
        <div class="order-mode-label-row">
          <label>{{ $t('strategy.strategy_trail.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton :show="!isPredictionMarket && orderMode === 'BY_BASE' && (marketType === 'FUTURES' ? futuresAction !== 'CLOSE' : futuresSide === 'BUY')" />
        </div>
        <div
          class="segmented-control"
          :class="[{ 'disabled-mode': shouldLockOrderModeByMode || isOrderModeLocked }]"
        >
          <input autocomplete="off"
            type="radio"
            id="om_quoteT"
            value="BY_QUOTE"
            :checked="orderMode === 'BY_QUOTE'"
            @change="update('orderMode', 'BY_QUOTE')"
            :disabled="shouldLockOrderModeByMode || isOrderModeLocked"
          /><label for="om_quoteT">{{ $t('strategy.strategy_trail.text.by_amount_u') }}</label>
          <input autocomplete="off"
            type="radio"
            id="om_baseT"
            value="BY_BASE"
            :checked="orderMode === 'BY_BASE'"
            @change="update('orderMode', 'BY_BASE')"
            :disabled="shouldLockOrderModeByMode || isOrderModeLocked"
          /><label for="om_baseT">{{
            isPredictionMarket
              ? $t('ui.app.text.prediction_markets_order_mode_by_shares')
              : $t('strategy.strategy_trail.text.by_currency_amount')
          }}</label>
        </div>
      </div>
    </div>

    <div class="form-row trail-final-row">
      <div class="form-item-group">
        <div class="trail-desc-container">
          <div>
            <div class="desc-content" v-if="trailDescription" v-html="trailDescription.main"></div>
            <div class="desc-sub" v-if="trailDescription && trailDescription.sub">
              {{ trailDescription.sub }}
            </div>
            <div class="desc-placeholder" v-if="!trailDescription">
              {{
                $t(
                  'strategy.strategy_trail.text.enter_activation_price_generate_configuration_instructions',
                )
              }}
            </div>
          </div>
        </div>
      </div>
      <div class="form-item-group flex-col-between">
        <div>
          <div
            v-if="showTrailAmountSlider"
            class="order-entry-label-slot"
          >
            <div style="flex: 1; height: 100%">
              <AmountSlider
                v-if="!isLocked('amount') && !isBybitExchangeVenue"
                v-model="trailSliderValue"
                @change="trailHandleSliderChange"
              />
            </div>
            <SpotSellAccountHint :exchange-id="selectedAccount" :market-type="marketType" :side="futuresSide" :order-mode="orderMode" />
          </div>
          <label v-else class="order-entry-amount-label">{{
            isPredictionMarket
              ? orderMode === 'BY_QUOTE'
                ? $t('ui.app.text.prediction_markets_amount_label')
                : $t('ui.app.text.prediction_markets_amount_shares_label')
              : orderMode === 'BY_QUOTE'
              ? $t('strategy.strategy_trail.text.order_amount_u')
              : $t('strategy.strategy_trail.text.order_quantity')
          }}</label>

          <div class="input-wrapper" :class="[{ 'suffix-input': trailShowMaxButton }, lockClass('amount')]">
            <OkxMarginModeButton />
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="amount"
              @input="update('amount', $event.target.value)"
              @keydown.tab="handlePositionDataAmountTab($event, () => emit('handleAmountTab'))"
              :placeholder="trailAmountPlaceholder"
              class="no-border"
              :disabled="isLocked('amount') || isBybitExchangeVenue"
              :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
            />
            <span
              v-if="trailShowMaxButton && !isLocked('amount') && !isBybitExchangeVenue"
              class="max-btn"
              @click="isPredictionMarket ? trailFillPmMaxShares() : emit('fillMax', maxPosition)"
              >MAX</span
            >
            <GetPositionDataButton
              v-if="mode !== 'EMBEDDED' && !isPredictionMarket && showTrailAmountSlider && !isLocked('amount')"
              :account-id="selectedAccount"
              :market-type="marketType"
            />
          </div>
        </div>

        <!--  增加外层容器和错误气泡 -->
        <div class="submit-btn-wrapper">
          <!-- Removed isDirectionInvalid popover -->

          <InstantOrderAction
            :available="instantAvailable"
            v-model="instantEnabled"
            :locked="isLocked('instant')"
            :lock-class="lockClass('instant')"
            :disabled="isSubmitDisabled"
          >
            <GuardedActionButton
              :button-class="['action-btn', submitButtonClass || trailSubmitButtonClass]"
              :disabled="isSubmitDisabled || trailIsSubmitDisabled || Boolean(submitBlockedReason)"
              :disabled-reason="submitBlockedReason || submitButtonText"
              @click="emit('submitTask', { instant: takeSubmitInstant() })"
            >
              {{ submitButtonText }}
            </GuardedActionButton>
          </InstantOrderAction>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/predictionMarket/pm-strategy.css"></style>
<style scoped>
:global(body .floating-tooltip.trail-trigger-reference-floating-tooltip) {
  min-width: min(220px, calc(100vw - 16px));
  max-width: min(280px, calc(100vw - 16px));
}

:global(body .floating-tooltip.trail-rsi-lock-floating-tooltip) {
  padding: 4px 8px;
  background-color: var(--accent-red);
  border-color: var(--accent-red);
  color: #fff;
  font-size: 11px;
  white-space: nowrap;
}

:global(body .floating-tooltip.trail-rsi-lock-floating-tooltip .tt-desc) {
  color: inherit;
  font-size: inherit;
}

/* 保持原有样式，仅增加通用锁定样式 */
.custom-select-wrapper {
  position: relative;
  height: 40px;
  width: 100%;
}
.custom-select {
  appearance: none;
  -webkit-appearance: none;
  -moz-appearance: none;
  width: 100%;
  height: 100%;
  padding: 0 30px 0 12px;
  background-color: var(--bg-input);
  border: 1px solid var(--border-color);
  border-radius: 4px;
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 500;
  font-family: inherit;
  cursor: pointer;
  outline: none;
  background-image: url('data:image/svg+xml;charset=US-ASCII,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%22292.4%22%20height%3D%22292.4%22%3E%3Cpath%20fill%3D%22%23707a8a%22%20d%3D%22M287%2069.4a17.6%2017.6%200%200%200-13-5.4H18.4c-5%200-9.3%201.8-12.9%205.4A17.6%2017.6%200%200%200%200%2082.2c0%205%201.8%209.3%205.4%2012.9l128%20127.9c3.6%203.6%207.8%205.4%2012.8%205.4s9.2-1.8%2012.8-5.4L287%2095c3.5-3.5%205.4-7.8%205.4-12.8%200-5-1.9-9.2-5.5-12.8z%22%2F%3E%3C%2Fsvg%3E');
  background-repeat: no-repeat;
  background-position: right 10px top 50%;
  background-size: 10px auto;
}
.callback-labels-row {
  display: flex;
  gap: 8px;
  margin-bottom: 2px;
}
.callback-labels-row label {
  flex: 1;
  margin-bottom: 0;
  font-size: 12px;
  color: var(--text-secondary);
}
.callback-labels-row label:last-child {
  padding-left: 8px;
}
.trail-price-row {
  align-items: center;
}
.trail-center-arrow {
  width: 16px;
  flex: 0 0 16px;
  text-align: center;
  color: var(--text-tertiary);
  font-family: monospace;
  font-size: 16px;
  font-weight: bold;
  line-height: 1;
  user-select: none;
}
.rsi-label-row {
  display: flex;
  gap: 8px;
  width: 100%;
  margin-bottom: 2px;
}
.rsi-label-row label {
  flex: 1;
  margin-bottom: 0;
  line-height: 1;
  text-align: left;
  padding-left: 0;
  white-space: nowrap;
}
.rsi-controls-row {
  display: flex;
  gap: 8px;
  width: 100%;
  align-items: center;
}
.rsi-group-left {
  flex: 1;
  display: flex;
  min-width: 0;
  gap: 5px;
}
.rsi-mode-wrap {
  position: relative;
  width: 40px;
  min-width: 40px;
  flex-shrink: 0;
  display: flex;
}
.rsi-mode-wrap :deep(.floating-tooltip-trigger) {
  display: flex;
  width: 100%;
  height: 100%;
}
.rsi-btn {
  width: 100%;
  min-width: 0;
  border-radius: 4px;
  padding: 0;
  font-size: 18px;
  font-family: sans-serif;
  padding-bottom: 4px;
}
.rsi-input {
  flex: 1;
  width: 100%;
  border-radius: 4px;
}
.rsi-group-right {
  flex: 1;
  min-width: 0;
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
  margin-bottom: 2px;
}
.split-inputs-row {
  display: flex;
  gap: 8px;
  width: 100%;
}
.split-inputs-row.trail-callback-row {
  gap: 8px;
}
.split-inputs-row.trail-activation-row {
  gap: 8px;
}
.trail-activation-main {
  flex: 1 1 0;
  min-width: 0;
}
.split-inputs-row.trail-price-row {
  gap: 4px;
}
.trail-activation-input {
  flex: 4 1 0;
  min-width: 0;
}
.trail-activation-input .pm-price-suffix-inline {
  margin-right: 8px;
}
.trail-trigger-ref-col {
  flex: 1 1 0;
  min-width: 56px;
}
.trail-trigger-ref-tooltip-wrap {
  position: relative;
  display: flex;
  align-items: stretch;
  width: 100%;
}
.trail-trigger-ref-tooltip-wrap :deep(.floating-tooltip-trigger) {
  display: flex;
  width: 100%;
  height: 100%;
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
.label-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 3px;
  position: relative;
  height: 17px;
}
.trail-final-row {
  align-items: stretch !important;
}
.trail-desc-container {
  padding: 12px;
  border-radius: 4px;
  background: var(--bg-segment);
  border: 1px solid var(--border-color);
  flex: 1 1 auto;
  height: auto;
  overflow-wrap: anywhere;
  font-size: 12px;
  color: var(--text-primary);
}
.desc-sub {
  margin-top: 4px;
  color: var(--text-tertiary);
  font-size: 11px;
}
.flex-col-between {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 12px;
  flex: 1;
}
.mt-auto {
  margin-top: auto;
}
.action-btn {
  width: 100%;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  color: white;
  border: none;
  border-radius: 4px;
  height: 40px;
  margin-top: 0;
  transition: background-color 0.2s;
}
.action-btn:hover {
  filter: brightness(1.1);
}
.input-wrapper.disabled {
  background-color: var(--bg-segment);
}
.input-wrapper.disabled input {
  color: var(--text-tertiary);
}
.read-only-wrapper {
  background-color: transparent;
  border: 1px solid var(--border-color);
  border-style: dashed;
  cursor: default;
}
.price-value {
  font-size: 16px;
  font-weight: bold;
  color: var(--accent-gold);
  text-shadow: 0 0 10px rgba(252, 213, 53, 0.3);
  transition: color 0.3s ease;
}
.price-value.text-up {
  color: var(--accent-green) !important;
  text-shadow: 0 0 10px rgba(46, 189, 133, 0.3);
}
.price-value.text-down {
  color: var(--accent-red) !important;
  text-shadow: 0 0 10px rgba(246, 70, 93, 0.3);
}
.est-price-box {
  position: relative;
  justify-content: center;
  color: var(--text-secondary);
  font-size: 13px;
}
.est-price-label {
  position: absolute;
  left: 10px;
  margin-right: 0;
  color: var(--text-tertiary);
}
.est-price-value {
  position: relative;
  color: var(--text-primary);
  font-weight: 600;
}
.price-value .pm-price-suffix-inline,
.est-price-value .pm-price-suffix-inline {
  position: relative;
  display: inline-flex;
  align-items: center;
  vertical-align: middle;
  width: auto;
  margin-left: 4px;
  color: var(--text-primary);
  background: transparent;
  transform: none;
  line-height: 1;
}
.price-value .trail-pm-readonly-suffix,
.est-price-value .trail-pm-readonly-suffix {
  top: -3px;
}
.pm-direction-control input[value='BUY']:checked + label {
  background-color: var(--accent-green) !important;
  color: #fff !important;
  box-shadow: none;
}
.pm-direction-control input[value='SELL']:checked + label {
  background-color: var(--accent-red) !important;
  color: #fff !important;
  box-shadow: none;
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
.callback-wrapper {
  padding-right: 0;
}
.callback-mode-btn {
  min-width: 0;
  flex: 1 1 0;
  padding-bottom: 0;
  font-size: 12px;
}
.callback-wrapper.flex-1 {
  flex: 1 1 0;
  width: auto !important;
  min-width: 0;
}
.padding-left {
  padding-left: 12px;
}
.center-text {
  text-align: center;
}
.condition-btn {
  height: 40px;
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  color: var(--text-primary);
  border-radius: 4px;
  cursor: pointer;
  font-weight: normal;
  font-size: 14px;
  transition: all 0.2s;
  padding: 0;
  display: flex;
  justify-content: center;
  align-items: center;
  padding-bottom: 2px;
}
.condition-btn:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}
.condition-btn.callback-mode-btn {
  font-size: 12px;
}
.compact-wrapper {
  height: 40px;
}

.max-btn {
  font-size: 11px;
  color: var(--accent-gold);
  cursor: pointer;
  font-weight: bold;
  margin-left: 8px;
  user-select: none;
}
.max-btn:hover {
  filter: brightness(1.2);
}

/* 绝对定位容器：固定在右上角 */

.trail-layout-container {
  position: relative;
}

/* 【新增】RSI 锁定容器样式 */
.rsi-mode-wrap.rsi-locked {
  position: relative;
  cursor: not-allowed;
}
.rsi-mode-wrap.rsi-locked .condition-btn {
  pointer-events: none;
}

/*  按钮容器 */
.submit-btn-wrapper {
  position: relative;
  width: 100%;
  margin-top: auto;
}
.submit-btn-wrapper :deep(.guarded-action-button > .action-btn) {
  display: block;
  margin-bottom: 0;
}

/*  红色错误气泡 */
.error-popover {
  position: absolute;
  bottom: 115%; /* 在按钮上方 */
  left: 0;
  right: 0;
  background-color: rgba(246, 70, 93, 0.95); /* 红色半透明背景 */
  color: white;
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.4;
  z-index: 100;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
  animation: pop-up 0.2s cubic-bezier(0.175, 0.885, 0.32, 1.275);
  pointer-events: none; /* 允许穿透点击（虽然按钮禁用了） */
}

.popover-content {
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 600;
}

.popover-arrow {
  position: absolute;
  top: 100%;
  left: 50%;
  transform: translateX(-50%);
  border-width: 6px;
  border-style: solid;
  border-color: rgba(246, 70, 93, 0.95) transparent transparent transparent;
}

@keyframes pop-up {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.segmented-control input:checked + label.BUY {
  background-color: var(--accent-green) !important;
  color: white !important;
  box-shadow: none;
}
.segmented-control input:checked + label.SELL {
  background-color: var(--accent-red) !important;
  color: white !important;
  box-shadow: none;
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
