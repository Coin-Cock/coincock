<!-- src/components/strategies/StrategyBTD.vue -->
<script setup>
import SpotSellAccountHint from '@/components/shared/SpotSellAccountHint.vue'
import GetPositionDataButton, { handlePositionDataAmountTab } from '@/components/strategies/shared/GetPositionDataButton.vue'
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { tGlobal } from '@/i18n'
import { getBTDActionKey, getBTDTrackingPreview } from './BTD/BTDTracking'
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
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

  rsiMode: { type: String, default: 'NONE' },
  rsiTimeframe: { type: String, default: '15m' },
  rsiThreshold: [Number, String],

  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  lockedFields: { type: Array, default: () => [] },
  planType: { type: String, default: '' },
})

const emit = defineEmits([
  'update:marketType',
  'update:futuresAction',
  'update:futuresSide',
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
])

const update = (key, val) => emit(`update:${key}`, val)
const handlePmParseError = (message) => window.alert(String(message || ''))
onUnmounted(() => {
  flushAllDeferredStorageWrites()
})
const btdPresetHasAny = (keys = []) => {
  const source = props.presetParams
  if (!source || typeof source !== 'object') return false
  return keys.some((key) => Object.prototype.hasOwnProperty.call(source, key))
}
const activationInputStyle = computed(() =>
  props.mode === 'EMBEDDED' && props.activationPrice !== '' && props.activationPrice !== null
    ? 'color: var(--accent-gold); font-weight: bold;'
    : '',
)

const { isLocked, lockClass } = useLockControl(props)
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const isPredictionMarket = computed(() => isPredictionMarketMarketType(props.marketType))
const isOrderModeLocked = computed(() => !isPredictionMarket.value && isLocked('orderMode'))
const btdNormalizedPmTriggerPriceType = computed(() =>
  normalizePmActivationPriceType(props.pmTriggerPriceType),
)
const btdPmTriggerPriceTypeLabel = computed(() =>
  getPmActivationPriceTypeLabel(btdNormalizedPmTriggerPriceType.value),
)
const btdTogglePmTriggerPriceType = () => {
  if (!isPredictionMarket.value || isLocked('pmTriggerPriceType')) return
  update('pmTriggerPriceType', btdNormalizedPmTriggerPriceType.value === 'MID' ? 'LAST' : 'MID')
}
const shouldLockOrderModeByMode = computed(
  () => props.mode === 'EMBEDDED' && !isPredictionMarket.value,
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
  positionSharesValue: pmPositionSharesValue,
  positionSharesText: pmPositionSharesText,
  positionLoading: pmPositionLoading,
  loadPositionShares: loadPmPositionShares,
  resetPositionShares: resetPmPositionShares,
} = usePredictionMarketPositionShares({
  selectedAccountRef: computed(() => props.selectedAccount),
  tokenIdRef: pmExecutionTokenId,
  enabledRef: isPredictionMarket,
  debugLabel: 'PM-BTD',
})
const showPmBTDAmountTools = computed(
  () =>
    isPredictionMarket.value &&
    String(props.futuresSide || '')
      .trim()
      .toUpperCase() === 'SELL' &&
    String(props.orderMode || '')
      .trim()
      .toUpperCase() === 'BY_BASE',
)
const btdShowMaxButton = computed(() =>
  isPredictionMarket.value ? showPmBTDAmountTools.value : props.showMaxBtn,
)
const btdFillPmMaxShares = () => {
  if (!showPmBTDAmountTools.value) return
  update('amount', pmPositionSharesText.value)
}
const btdSliderMax = computed(() =>
  isPredictionMarket.value ? pmPositionSharesValue.value : parseFloat(props.maxPosition) || 0,
)
const pmSelectedAccountName = computed(
  () => String(props.selectedAccount || '').split('/')[1] || '',
)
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
  priceTypeRef: btdNormalizedPmTriggerPriceType,
  scene: 'PM_BTD_PRICE_PREVIEW',
  contextLabel: tGlobal('strategy.strategy_btd.text.pm_context'),
})
const refreshPmBTDRuntime = async () => {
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
  [isPredictionMarket, btdNormalizedPmTriggerPriceType],
  ([enabled]) => {
    if (!enabled) return
    void pmRefreshPriceCore()
  },
  { flush: 'post' },
)
const loadPmBTDRuntime = async () => {
  await pmRefreshPriceCore()
}
const btdHandleFuturesActionChange = (action) => {
  syncFuturesActionSideChange({
    nextAction: action,
    currentAction: props.futuresAction,
    currentSide: props.futuresSide,
    isActionLocked: isLocked('futuresAction'),
    isSideLocked: isLocked('futuresSide'),
    update,
  })
}

const btdTriggerPriceRefLabel = computed(() =>
  tGlobal('strategy.strategy_trail.text.trigger_price_ref_last'),
)
const btdTriggerPriceRefTooltipText = computed(() =>
  isPredictionMarket.value
    ? tGlobal('strategy.strategy_btd.text.pm_price_reference', {
        priceType: btdPmTriggerPriceTypeLabel.value,
      })
    : tGlobal('strategy.strategy_btd.text.latest_price_reference'),
)
const isRsiLocked = computed(
  () =>
    isLocked('rsiMode') ||
    (props.mode === 'EMBEDDED' &&
      props.planType === 'plan_both_Scaled' &&
      props.presetParams?._scaledEmbeddedLockContext === 'GENERIC_TRIGGER'),
)
const isRsiThresholdDisabled = computed(() => props.rsiMode === 'NONE' || isLocked('rsiThreshold'))
const isRsiTimeframeDisabled = computed(() => props.rsiMode === 'NONE' || isLocked('rsiTimeframe'))
const isExecutionMethodLockedByVenue = computed(() => isLocked('executionMethod'))
const rsiLockTooltipText = computed(() =>
  tGlobal('strategy.strategy_trail.text.rsi_trigger_cannot_used_strategy_configuration_mode'),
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
const btdSliderValue = ref(0)
const btdIsSliderDragging = ref(false)
const btdHandleSliderChange = (pct) => {
  if (isLocked('amount')) return
  if (!btdSliderMax.value || parseFloat(btdSliderMax.value) <= 0) return
  btdIsSliderDragging.value = true
  const total = parseFloat(btdSliderMax.value)
  const target = total * (pct / 100)
  let valStr = target.toFixed(6).replace(/\.?0+$/, '')
  update('amount', valStr)
  setTimeout(() => {
    btdIsSliderDragging.value = false
  }, 100)
}
watch(
  () => props.amount,
  (newVal) => {
    if (btdIsSliderDragging.value) return
    if (!btdSliderMax.value || parseFloat(btdSliderMax.value) <= 0) {
      btdSliderValue.value = 0
      return
    }
    const amt = parseFloat(newVal) || 0
    const max = parseFloat(btdSliderMax.value)
    let pct = (amt / max) * 100
    pct = Math.max(0, Math.min(100, pct))
    btdSliderValue.value = pct
  },
)
watch(
  () => btdSliderMax.value,
  () => {
    if (!props.amount) btdSliderValue.value = 0
  },
)

watch(
  () => [predictionMarketEnabled.value, props.marketType],
  ([enabled, marketType]) => {
    if (enabled) return
    if (
      String(marketType || '')
        .trim()
        .toUpperCase() !== 'PM'
    )
      return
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
    if (!['MARKET', 'DYNAMIC'].includes(props.executionMethod)) update('executionMethod', 'MARKET')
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
    void loadPmBTDRuntime()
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

const btdExecutionOptions = [
  { value: 'DYNAMIC', label: tGlobal('strategy.strategy_btd.text.dynamic_order') },
  { value: 'CHASE', label: tGlobal('strategy.strategy_trail.label.chase_order_1s') },
  { value: 'MARKET', label: tGlobal('strategy.strategy_trail.label.market_price') },
]
const btdExecutionVenueOptions = [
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
  if (!btdPresetHasAny(['rsiTimeframe'])) {
    const savedTf = localStorage.getItem('rsi_default_tf')
    if (savedTf) update('rsiTimeframe', savedTf)
    else update('rsiTimeframe', '15m')
  }

  // 恢复回调模式与不同模式的缓存输入值
  if (!btdPresetHasAny(['callbackMode'])) {
    const savedMode = String(localStorage.getItem('btd_callback_mode') || '').toUpperCase()
    if (savedMode === 'DIST' || savedMode === 'PCT') update('callbackMode', savedMode)
  }

  if (!btdPresetHasAny(['callbackRate'])) {
    const savedCallbackPct = localStorage.getItem('btd_callback_rate_pct')
    if (savedCallbackPct !== null && savedCallbackPct !== '')
      update('callbackRate', savedCallbackPct)
  }

  if (!btdPresetHasAny(['callbackDistance'])) {
    const savedCallbackDist = localStorage.getItem('btd_callback_distance')
    if (savedCallbackDist !== null && savedCallbackDist !== '')
      update('callbackDistance', savedCallbackDist)
  }
})

//  持久化逻辑
watch(
  () => props.callbackMode,
  (val) => {
    const mode = String(val || '').toUpperCase()
    if (mode === 'DIST' || mode === 'PCT') scheduleDeferredStorageWrite('btd_callback_mode', mode)
  },
)

watch(
  () => props.callbackRate,
  (val) => {
    if (val !== null && val !== undefined && String(val) !== '') {
      scheduleDeferredStorageWrite('btd_callback_rate_pct', val)
    }
  },
)

watch(
  () => props.callbackDistance,
  (val) => {
    if (val !== null && val !== undefined && String(val) !== '') {
      scheduleDeferredStorageWrite('btd_callback_distance', val)
    }
  },
)

watch(
  () => props.rsiThreshold,
  (val) => {
    const normalized = btdNormalizeRsiThresholdInput(val)
    if (String(val ?? '') !== normalized) {
      update('rsiThreshold', normalized)
      return
    }
    if (!val) return
    if (props.rsiMode === '>=') scheduleDeferredStorageWrite('btd_rsi_upper', val)
    if (props.rsiMode === '<=') scheduleDeferredStorageWrite('btd_rsi_lower', val)
  },
)

watch(
  () => props.rsiMode,
  (newMode) => {
    if (newMode === '>=') {
      const saved = localStorage.getItem('btd_rsi_upper')
      if (saved) update('rsiThreshold', saved)
    } else if (newMode === '<=') {
      const saved = localStorage.getItem('btd_rsi_lower')
      if (saved) update('rsiThreshold', saved)
    }
  },
)

const btdToggleRsiMode = () => {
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

const btdNormalizeRsiThresholdInput = (rawValue) => {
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

const btdHandleRsiThresholdInput = (event) => {
  const normalized = btdNormalizeRsiThresholdInput(event?.target?.value)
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
const btdCurrentPriceForLogic = computed(() => {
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
const btdActivationSuffix = computed(() => (isPredictionMarket.value ? getPmCentSymbol() : ''))
const callbackInputConfig = computed(() => ({
  step: normalizedCallbackMode.value === 'DIST' ? '0.1' : '0.01',
  min: undefined,
  max: undefined,
}))
const callbackInputStep = computed(() => callbackInputConfig.value.step)
const callbackInputMin = computed(() => callbackInputConfig.value.min)
const callbackInputMax = computed(() => callbackInputConfig.value.max)
const callbackInputValue = computed(() =>
  normalizedCallbackMode.value === 'DIST' ? props.callbackDistance : props.callbackRate,
)
const isPmCallbackDistanceInput = computed(
  () => isPredictionMarket.value && normalizedCallbackMode.value === 'DIST',
)
const btdAmountPlaceholder = computed(() => {
  if (isPredictionMarket.value) {
    if (showPmBTDAmountTools.value) {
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
const activationPlaceholder = computed(() =>
  props.rsiMode === 'NONE'
    ? tGlobal('strategy.strategy_trail.placeholder.empty_means_immediate_activation')
    : tGlobal('strategy.strategy_trail.placeholder.triggered_rsi_param0_param1', {
        p0: props.rsiMode,
        p1: props.rsiThreshold ?? '',
      }),
)

const btdTrackingPreview = computed(() =>
  getBTDTrackingPreview({
    side: props.futuresSide,
    currentPrice: btdCurrentPriceForLogic.value,
    activationPrice: props.activationPrice,
    callbackMode: normalizedCallbackMode.value,
    callbackRate: props.callbackRate,
    callbackDistance: props.callbackDistance,
    rsiMode: props.rsiMode,
  }),
)
const estimatedTriggerPrice = computed(() => {
  const price = btdTrackingPreview.value?.triggerPrice
  if (price === null || price === undefined || (isPredictionMarket.value && price >= 100))
    return '--'
  if (isPredictionMarket.value) return formatBTDDisplayNumber(price) + getPmCentSymbol()
  return price < 1 ? price.toPrecision(5) : price.toFixed(2)
})
const pmEstimatedTriggerPrice = computed(() => {
  const text = String(estimatedTriggerPrice.value || '').trim()
  if (text === '--') return { amount: '--', suffix: '' }
  if (text.endsWith(getPmCentSymbol())) {
    return { amount: text.slice(0, -1) || '--', suffix: getPmCentSymbol() }
  }
  return { amount: '--', suffix: '' }
})

const formatBTDDisplayNumber = (rawValue) => {
  const num = Number(rawValue)
  if (!Number.isFinite(num)) return '--'
  const rounded = Math.round(num * 1e8) / 1e8
  let str = String(rounded)
  if (str.includes('e') || str.includes('E')) {
    str = rounded.toFixed(8)
  }
  return str.replace(/(\.\d*?[1-9])0+$/u, '$1').replace(/\.0+$/u, '')
}

const escapeBTDHtmlText = (rawValue) =>
  String(rawValue ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')

const wrapGoldTextHtml = (text) => {
  if (text === '--') return '--'
  return `<b style="color: var(--accent-gold); font-weight: 700;">${escapeBTDHtmlText(text)}</b>`
}

const wrapBTDActionHtml = (text, colorVar) => {
  const colorStyle = colorVar ? `color: ${colorVar}; ` : ''
  return `<span style="${colorStyle}font-weight: bold">${escapeBTDHtmlText(text)}</span>`
}

const btdActionText = computed(() =>
  tGlobal(
    'strategy.strategy_btd.text.' +
      getBTDActionKey({
        marketType: props.marketType,
        side: props.futuresSide,
        action: props.futuresAction,
      }),
  ),
)
const btdDescription = computed(() => {
  if (!props.futuresSide) return null
  const preview = btdTrackingPreview.value
  const highest = preview.tracksHighest
  const extreme = tGlobal(
    highest
      ? 'strategy.strategy_trail.text.highest_price'
      : 'strategy.strategy_trail.text.is_buy_3',
  )
  const movement = tGlobal(
    highest ? 'strategy.strategy_trail.text.retracement' : 'strategy.strategy_trail.text.is_buy_4',
  )
  const callback =
    normalizedCallbackMode.value === 'DIST' ? props.callbackDistance : props.callbackRate
  const unit =
    normalizedCallbackMode.value === 'DIST'
      ? isPredictionMarket.value
        ? getPmCentSymbol()
        : ' USD'
      : '%'
  const action = wrapBTDActionHtml(
    btdActionText.value,
    props.futuresSide === 'BUY' ? 'var(--accent-green)' : 'var(--accent-red)',
  )
  const quantityUnit = isPredictionMarket.value
    ? props.orderMode === 'BY_QUOTE'
      ? 'U'
      : tGlobal('ui.app.text.settings_position_data_pm_quantity_label')
    : props.orderMode === 'BY_QUOTE'
      ? 'U'
      : props.symbol
  const values = {
    callback: Number(callback) > 0
      ? wrapGoldTextHtml(formatBTDDisplayNumber(callback)) + unit
      : '--',
    method: tGlobal(
      props.executionMethod === 'DYNAMIC'
        ? 'strategy.strategy_btd.text.dynamic_order'
        : props.executionMethod === 'CHASE'
        ? 'strategy.strategy_trail.text.chase_limit_order'
        : 'strategy.strategy_trail.text.market_order',
    ),
    amount: escapeBTDHtmlText(props.amount || 0),
    unit: escapeBTDHtmlText(quantityUnit),
  }
  let main
  if (props.rsiMode !== 'NONE') {
    main = tGlobal('strategy.strategy_trail.text.main_3', {
      p0: escapeBTDHtmlText(
        isPredictionMarket.value ? pmIdentifierHeadingText.value : props.symbol,
      ),
      p1: escapeBTDHtmlText(props.rsiTimeframe),
      p2: props.rsiMode === '>=' ? '≥' : '≤',
      p3: wrapGoldTextHtml(props.rsiThreshold === '' ? '--' : props.rsiThreshold ?? '--'),
      p4: extreme,
      p5: tGlobal(
        highest
          ? 'strategy.strategy_trail.text.condition_desc_4'
          : 'strategy.strategy_trail.text.condition_desc_3',
        { p0: values.callback },
      ),
      p6: values.method,
      p7: action,
      p8: values.amount,
      p9: values.unit,
    })
  } else if (preview.waitsForActivation !== false) {
    main = tGlobal('strategy.strategy_trail.text.main', {
      p0: escapeBTDHtmlText(
        isPredictionMarket.value ? pmIdentifierHeadingText.value : props.symbol,
      ),
      p1: tGlobal(
        highest ? 'strategy.strategy_trail.text.rise' : 'strategy.strategy_trail.text.is_buy_6',
      ),
      p2: `${highest ? '>' : '<'} ${wrapGoldTextHtml(formatBTDDisplayNumber(props.activationPrice))}${isPredictionMarket.value ? getPmCentSymbol() : ''}`,
      p3: extreme,
      p4: tGlobal(
        highest
          ? 'strategy.strategy_trail.text.relative_highest_fall'
          : 'strategy.strategy_trail.text.relative_lowest_rise',
      ),
      p5: values.callback,
      p6: values.method,
      p7: action,
      p8: values.amount,
      p9: values.unit,
    })
  } else {
    main = tGlobal('strategy.strategy_trail.text.main_2_without_prefix', {
      p0: extreme,
      p1: extreme,
      p2: movement,
      p3: values.callback,
      p4: values.method,
      p5: action,
      p6: values.amount,
      p7: values.unit,
    })
  }
  if (props.executionMethod === 'DYNAMIC') {
    const activation = props.rsiMode !== 'NONE'
      ? tGlobal('strategy.strategy_btd.text.card_rsi_activation', {
          timeframe: escapeBTDHtmlText(props.rsiTimeframe),
          condition: props.rsiMode === '>=' ? '≥' : '≤',
          threshold: wrapGoldTextHtml(props.rsiThreshold === '' ? '--' : props.rsiThreshold),
        })
      : preview.waitsForActivation !== false
        ? tGlobal('strategy.strategy_btd.text.dynamic_price_activation', {
            condition: highest ? '&gt;' : '&lt;',
            price: wrapGoldTextHtml(formatBTDDisplayNumber(props.activationPrice)) + (isPredictionMarket.value ? getPmCentSymbol() : ''),
          })
        : tGlobal('strategy.strategy_btd.text.dynamic_immediate_activation')
    main = tGlobal('strategy.strategy_btd.text.dynamic_description', {
      activation, extreme, movement, callback: values.callback,
      action, amount: values.amount, unit: values.unit,
    })
  }
  const sub =
    props.rsiMode !== 'NONE'
      ? tGlobal('strategy.strategy_trail.text.sub')
      : estimatedTriggerPrice.value === '--'
        ? ''
        : tGlobal('strategy.strategy_trail.text.est', {
            p0: tGlobal(
              highest
                ? 'strategy.strategy_trail.text.highest_rise'
                : 'strategy.strategy_trail.text.is_buy_8',
            ),
            p1: tGlobal(
              props.marketType !== 'FUTURES'
                ? highest
                  ? 'ui.app.text.prediction_markets_side_buy'
                  : 'ui.app.text.prediction_markets_side_sell'
                : 'strategy.strategy_trail.text.' +
                    (props.futuresAction === 'OPEN'
                      ? highest
                        ? 'is_buy'
                        : 'open_short'
                      : highest
                        ? 'is_buy_2'
                        : 'pinduo'),
            ),
            p2: estimatedTriggerPrice.value,
          })
  return { main, sub }
})

const callbackLabel = computed(() =>
  tGlobal(
    props.futuresSide === 'BUY'
      ? 'strategy.strategy_trail.text.retracement_range'
      : 'strategy.strategy_trail.text.rebound_range',
  ),
)

const btdToggleCallbackMode = () => {
  if (isLocked('callbackRate')) return
  const nextMode = normalizedCallbackMode.value === 'DIST' ? 'PCT' : 'DIST'
  update('callbackMode', nextMode)
}

const btdUpdateCallbackValue = (event) => {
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

const btdUpdateActivationPrice = (event) => {
  const inputEl = event?.target
  const rawValue = String(inputEl?.value ?? '')
  const nextValue = isPredictionMarket.value ? normalizePmCentsInputText(rawValue) : rawValue
  if (inputEl && inputEl.value !== nextValue) inputEl.value = nextValue
  update('activationPrice', nextValue)
}

const btdNormalizeActivationPriceBlur = (event) => {
  if (!isPredictionMarket.value) return
  const nextValue = normalizePmCentsBlurText(event?.target?.value ?? props.activationPrice)
  if (event?.target && event.target.value !== nextValue) event.target.value = nextValue
  update('activationPrice', nextValue)
}

const btdNormalizeCallbackValueBlur = (event) => {
  if (!isPmCallbackDistanceInput.value) return
  const nextValue = normalizePmCentsDistanceBlurText(event?.target?.value ?? props.callbackDistance)
  if (event?.target && event.target.value !== nextValue) event.target.value = nextValue
  update('callbackDistance', nextValue)
}

const showBTDAmountSlider = computed(() => {
  if (isPredictionMarket.value) return showPmBTDAmountTools.value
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
</script>

<template>
  <div class="trail-layout-container prediction-market-strategy">
    <div class="abs-help-container">
      <InfoIcon :title="$t('strategy.strategy_btd.text.help_title')" align="right" width="340px">
        <div class="tt-desc">
          <b>{{ $t('strategy.strategy_trail.text.core_logic') }}</b
          >{{ $t('strategy.strategy_btd.text.help_core') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_trail.text.activation_conditions_choose_one_two')
          }}</b>
          <b>{{ $t('strategy.strategy_trail.text.price_activation_default') }}</b>
          <br />{{ $t('strategy.strategy_btd.text.help_price_buy') }}
          <br />{{ $t('strategy.strategy_btd.text.help_price_sell') }}
          <br />{{ $t('strategy.strategy_btd.text.help_price_immediate') }}
          <br /><br />
          <b>{{ $t('strategy.strategy_trail.text.rsi_activation_optional') }}</b>
          <br />{{ $t('strategy.strategy_btd.text.help_rsi_condition') }}
          <br />{{ $t('strategy.strategy_trail.text.price_activation_automatically_disabled_rsi_enabled') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_trail.text.tracking_mechanism')
          }}</b>
          {{ $t('strategy.strategy_trail.text.activation_system_continues_record_price_extremes') }}
          <br /><b>{{ $t('strategy.strategy_btd.text.help_buy_scenario') }}</b
          >{{ $t('strategy.strategy_btd.text.help_track_highest') }}
          <br /><b>{{ $t('strategy.strategy_btd.text.help_sell_scenario') }}</b
          >{{ $t('strategy.strategy_btd.text.help_track_lowest') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_btd.text.help_trading_purpose')
          }}</b>
          <span style="white-space: pre-line">{{ $t('strategy.strategy_btd.text.help_purpose_core') }}</span>
          <br /><b>{{ $t('strategy.strategy_btd.text.help_purpose_open_long_label') }}</b
          >{{ $t('strategy.strategy_btd.text.help_purpose_open_long') }}
          <br /><b>{{ $t('strategy.strategy_btd.text.help_purpose_open_short_label') }}</b
          >{{ $t('strategy.strategy_btd.text.help_purpose_open_short') }}
          <br /><b>{{ $t('strategy.strategy_btd.text.help_purpose_close_short_label') }}</b
          >{{ $t('strategy.strategy_btd.text.help_purpose_close_short') }}
          <br /><b>{{ $t('strategy.strategy_btd.text.help_purpose_close_long_label') }}</b
          >{{ $t('strategy.strategy_btd.text.help_purpose_close_long') }}
          <br /><br />
          {{ $t('strategy.strategy_btd.text.help_purpose_activation') }}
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
                id="btd_btdPmBuy"
                value="BUY"
                :checked="futuresSide === 'BUY'"
                @change="update('futuresSide', 'BUY')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="btd_btdPmBuy" class="BUY">{{ $t('ui.app.text.prediction_markets_side_buy') }}</label>
              <input autocomplete="off"
                type="radio"
                id="btd_btdPmSell"
                value="SELL"
                :checked="futuresSide === 'SELL'"
                @change="update('futuresSide', 'SELL')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="btd_btdPmSell" class="SELL">{{ $t('ui.app.text.prediction_markets_side_sell') }}</label>
            </div>
            <div class="segmented-control flex-1 pm-outcome-control disabled-mode">
              <input autocomplete="off" type="radio" id="btd_btdPmOutcomeYes" value="YES" :checked="pmForm.outcomeSide === 'YES'" disabled />
              <label for="btd_btdPmOutcomeYes">{{ pmOutcomeLabels.left }}</label>
              <input autocomplete="off" type="radio" id="btd_btdPmOutcomeNo" value="NO" :checked="pmForm.outcomeSide === 'NO'" disabled />
              <label for="btd_btdPmOutcomeNo">{{ pmOutcomeLabels.right }}</label>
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
              id="btd_btdSpotBuy"
              value="BUY"
              :checked="futuresSide === 'BUY'"
              @change="update('futuresSide', 'BUY')"
              :disabled="isLocked('futuresSide')"
            />
            <label for="btd_btdSpotBuy" class="BUY">{{
              $t('strategy.strategy_limit.text.buy')
            }}</label>
            <input autocomplete="off"
              type="radio"
              id="btd_btdSpotSell"
              value="SELL"
              :checked="futuresSide === 'SELL'"
              @change="update('futuresSide', 'SELL')"
              :disabled="isLocked('futuresSide')"
            />
            <label for="btd_btdSpotSell" class="SELL">{{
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
                id="btd_fOpenT"
                value="OPEN"
                :checked="futuresAction === 'OPEN'"
                @change="btdHandleFuturesActionChange('OPEN')"
                :disabled="isLocked('futuresAction')"
              /><label for="btd_fOpenT">{{ $t('strategy.strategy_trail.text.open_a_position') }}</label>
              <input autocomplete="off"
                type="radio"
                id="btd_fCloseT"
                value="CLOSE"
                :checked="futuresAction === 'CLOSE'"
                @change="btdHandleFuturesActionChange('CLOSE')"
                :disabled="isLocked('futuresAction')"
              /><label for="btd_fCloseT">{{ $t('strategy.strategy_trail.text.close_position') }}</label>
            </div>
            <div class="segmented-control flex-1" :class="lockClass('futuresSide')">
              <input autocomplete="off"
                type="radio"
                id="btd_sideBuyT"
                value="BUY"
                :checked="futuresSide === 'BUY'"
                @change="update('futuresSide', 'BUY')"
                :disabled="isLocked('futuresSide')"
              /><label for="btd_sideBuyT" :class="futuresSide">
                <span class="order-entry-side-text is-stacked">{{
                  futuresAction === 'OPEN'
                    ? $t('strategy.strategy_trail.text.is_buy')
                    : $t('strategy.strategy_trail.text.is_buy_2')
                }}</span>
              </label>
              <input autocomplete="off"
                type="radio"
                id="btd_sideSellT"
                value="SELL"
                :checked="futuresSide === 'SELL'"
                @change="update('futuresSide', 'SELL')"
                :disabled="isLocked('futuresSide')"
              /><label for="btd_sideSellT" :class="futuresSide">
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
            id="btd_futuresT"
            value="FUTURES"
            :checked="marketType === 'FUTURES'"
            @change="update('marketType', 'FUTURES')"
            :disabled="isLocked('marketType')"
          /><label for="btd_futuresT">{{ $t('strategy.strategy_trail.text.futures') }}</label>
          <input autocomplete="off"
            type="radio"
            id="btd_spotT"
            value="SPOT"
            :checked="marketType === 'SPOT'"
            @change="update('marketType', 'SPOT')"
            :disabled="isLocked('marketType')"
          /><label for="btd_spotT">{{ $t('strategy.strategy_trail.text.spot_goods') }}</label>
          <template v-if="predictionMarketEnabled">
            <input autocomplete="off"
              type="radio"
              id="btd_btdPm"
              value="PM"
              :checked="marketType === 'PM'"
              @change="update('marketType', 'PM')"
              :disabled="isLocked('marketType')"
            /><label for="btd_btdPm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
          </template>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_trail.text.execution_venue') }}</label>
        <div class="custom-select-wrapper disabled-mode">
          <CustomSelect
            modelValue="LOCAL"
            :options="btdExecutionVenueOptions"
            :disabled="true"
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
                width="260px"
                :disabled="!isRsiLocked"
                tooltip-class="dense-floating-tooltip"
              >
                <button
                  class="condition-btn rsi-btn"
                  @click="btdToggleRsiMode"
                  :disabled="isPredictionMarket || isLocked('rsiMode') || isRsiLocked"
                  :class="[lockClass('rsiMode'), { 'disabled-mode': isPredictionMarket }]"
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
                @input="btdHandleRsiThresholdInput"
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
            @parse-error="handlePmParseError"
          >
            <template #label-actions>
              <RefreshBtn
                inline
                :loading="pmPriceLoading || pmPositionLoading"
                @click="refreshPmBTDRuntime"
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
              @input="btdUpdateActivationPrice"
              @blur="btdNormalizeActivationPriceBlur"
              :placeholder="isPredictionMarket ? $t('strategy.strategy_trail.placeholder.empty_means_immediate_activation') : activationPlaceholder"
              class="no-border"
              :disabled="isActivationDisabled || isLocked('activationPrice')"
              :style="activationInputStyle"
            /><span v-if="isPredictionMarket" class="suffix pm-price-suffix-inline">{{ btdActivationSuffix }}</span>
          </div>
          <div class="trail-trigger-ref-tooltip-wrap trail-trigger-ref-col">
            <FloatingTooltip
              placement="left"
              align="center"
              width="280px"
              :disabled="!isPredictionMarket"
              tooltip-class="dense-floating-tooltip"
            >
              <button
                class="trail-trigger-price-ref-btn"
                :class="[
                  isPredictionMarket ? lockClass('pmTriggerPriceType') : lockClass('triggerPriceRef'),
                  { 'disabled-mode': !isPredictionMarket },
                ]"
                :disabled="!isPredictionMarket || isLocked('pmTriggerPriceType')"
                @click="btdTogglePmTriggerPriceType"
              >
                {{ isPredictionMarket ? btdPmTriggerPriceTypeLabel : btdTriggerPriceRefLabel }}
              </button>
              <template #content>
                <div class="tt-desc">{{ btdTriggerPriceRefTooltipText }}</div>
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
            @click="btdToggleCallbackMode"
          >
            {{ callbackModeLabel }}
          </button>
          <div class="input-wrapper callback-wrapper flex-1" :class="lockClass('callbackRate')">
            <input autocomplete="off"
              v-number-input
              :type="isPmCallbackDistanceInput ? 'text' : 'number'"
              :inputmode="isPmCallbackDistanceInput ? 'decimal' : undefined"
              :value="callbackInputValue"
              @input="btdUpdateCallbackValue($event)"
              @blur="btdNormalizeCallbackValueBlur"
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
              ? btdPmTriggerPriceTypeLabel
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
        <div class="label-row">
          <label>{{ $t('strategy.strategy_trail.text.execution_method') }}</label>
          <InfoIcon title="" align="right" width="280px">
            <div class="tooltip-item">
              <div class="tt-title">{{ $t('strategy.strategy_btd.text.dynamic_order') }}</div>
              <div class="tt-desc" style="white-space: pre-line">{{ $t('strategy.strategy_btd.text.dynamic_order_help') }}</div>
            </div>
            <div class="tooltip-divider"></div>
            <div class="tooltip-item">
              <div class="tt-title">{{ $t('strategy.strategy_trail.label.chase_order_1s') }}</div>
              <div class="tt-desc" style="white-space: pre-line">{{ $t('strategy.strategy_btd.text.chase_order_help') }}</div>
            </div>
          </InfoIcon>
        </div>
        <div
          class="custom-select-wrapper"
          :class="lockClass('executionMethod')"
        >
          <CustomSelect
            :modelValue="executionMethod"
            @update:modelValue="(val) => update('executionMethod', val)"
            :options="isPredictionMarket ? btdExecutionOptions.filter((option) => option.value !== 'CHASE') : btdExecutionOptions"
            storage-key="btd_default_exec_type"
            :disabled="isExecutionMethodLockedByVenue"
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
            id="btd_om_quoteT"
            value="BY_QUOTE"
            :checked="orderMode === 'BY_QUOTE'"
            @change="update('orderMode', 'BY_QUOTE')"
            :disabled="shouldLockOrderModeByMode || isOrderModeLocked"
          /><label for="btd_om_quoteT">{{ $t('strategy.strategy_trail.text.by_amount_u') }}</label>
          <input autocomplete="off"
            type="radio"
            id="btd_om_baseT"
            value="BY_BASE"
            :checked="orderMode === 'BY_BASE'"
            @change="update('orderMode', 'BY_BASE')"
            :disabled="shouldLockOrderModeByMode || isOrderModeLocked"
          /><label for="btd_om_baseT">{{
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
            <div class="desc-content" v-if="btdDescription" v-html="btdDescription.main"></div>
            <div class="desc-sub" v-if="btdDescription && btdDescription.sub">
              {{ btdDescription.sub }}
            </div>
            <div class="desc-placeholder" v-if="!btdDescription">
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
            v-if="showBTDAmountSlider"
            class="order-entry-label-slot"
          >
            <div style="flex: 1; height: 100%">
              <AmountSlider
                v-if="!isLocked('amount')"
                v-model="btdSliderValue"
                @change="btdHandleSliderChange"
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

          <div class="input-wrapper" :class="[{ 'suffix-input': btdShowMaxButton }, lockClass('amount')]">
            <OkxMarginModeButton />
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="amount"
              @input="update('amount', $event.target.value)"
              @keydown.tab="handlePositionDataAmountTab($event, () => emit('handleAmountTab'))"
              :placeholder="btdAmountPlaceholder"
              class="no-border"
              :disabled="isLocked('amount')"
              :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
            />
            <span
              v-if="btdShowMaxButton && !isLocked('amount')"
              class="max-btn"
              @click="isPredictionMarket ? btdFillPmMaxShares() : emit('fillMax', maxPosition)"
              >MAX</span
            >
            <GetPositionDataButton
              v-if="mode !== 'EMBEDDED' && !isPredictionMarket && showBTDAmountSlider && !isLocked('amount')"
              :account-id="selectedAccount"
              :market-type="marketType"
            />
          </div>
        </div>

        <!--  增加外层容器和错误气泡 -->
        <div class="submit-btn-wrapper">
          <!-- Removed isDirectionInvalid popover -->

          <GuardedActionButton
            :button-class="['action-btn', submitButtonClass]"
            :disabled="isSubmitDisabled || Boolean(submitBlockedReason)"
            :disabled-reason="submitBlockedReason || submitButtonText"
            @click="emit('submitTask')"
          >
            {{ submitButtonText }}
          </GuardedActionButton>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/predictionMarket/pm-strategy.css"></style>
<style scoped>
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
.trail-trigger-price-ref-btn {
  width: 100%;
  height: 40px;
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  color: var(--text-primary);
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  font-weight: 400;
  white-space: nowrap;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
  padding: 0 6px;
}
.trail-trigger-price-ref-btn:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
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
