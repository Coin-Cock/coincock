<!-- src/components/strategies/StrategyLimit.vue -->
<script setup>
import SpotSellAccountHint from '@/components/shared/SpotSellAccountHint.vue'
import GetPositionDataButton, { handlePositionDataAmountTab } from '@/components/strategies/shared/GetPositionDataButton.vue'
import InstantOrderAction from '@/components/shared/InstantOrderAction.vue'
import { useInstantOrder } from '@/components/strategies/composables/useInstantOrder'
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { tGlobal } from '@/i18n'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import { resolvePredictionMarketProviderIdFromAccount } from '@/composables/predictionMarkets/predictionMarketAccount'
import { useHyperliquidTradePairSubmitBlocked } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { syncFuturesActionSideChange } from '@/components/strategies/composables/useFuturesActionSideSync'
import { resolveFirstSubmitBlockReason } from '@/utils/submitValidation'
import {
  flushAllDeferredStorageWrites,
  scheduleDeferredStorageWrite,
} from '@/utils/deferredStorage'
import {
  getLimitInExchangeTimeInForceOptions,
  normalizeLimitExecutionMode,
  sanitizeLimitInExchangeTimeInForce,
} from '@/components/strategies/composables/limitInExchangeConfig'
import {
  applyPmIdentifierPreset,
  buildPmActivationPriceTypePayload,
  buildPmIdentifierSubmitFields,
  convertPmCentsTextToPrice,
  formatPmOptionalPriceText,
  getPmActivationPriceTypeLabel,
  formatPmPriceText,
  getPmCentSymbol,
  isPredictionMarketMarketType,
  normalizePmActivationPriceType,
  normalizePredictionMarketMarketInput,
  normalizePmCentsBlurText,
  normalizePmCentsDistanceBlurText,
  normalizePmCentsDistanceInputText,
  normalizePmCentsInputText,
  parsePmCentsNumber,
  resolvePmProviderAccountMismatchReason,
  usePredictionMarketIdentifierState,
  usePredictionMarketPositionShares,
  usePredictionMarketReferencePrice,
} from '@/components/strategies/predictionMarket/pmShared'
import {
  convertAppTimeZoneLocalToUtcDate,
  getDateTimePartsInAppTimeZone,
} from '@/utils/appDateTime'
import {
  buildDateTimeInputHandler,
  formatDateTimeInputPart,
  handleDateTimeInputPartArrowNavigation,
  handleDateTimeInputPartBackspaceNavigation,
  isMeaningfulDateTimeInputParts,
  parseDateTimeInputParts,
  preventNonDigitDateTimePartInput,
} from '@/utils/dateTimePartsInput'

const props = defineProps({
  marketType: String,
  futuresAction: String,
  futuresSide: String,
  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  orderMode: String,
  amount: [Number, String],
  showMaxBtn: Boolean,
  maxPosition: [Number, String],
  amountPlaceholder: { type: [Number, String], default: null },
  isFetchingPos: Boolean,
  isSubmitting: Boolean,
  submitBlockedReason: { type: String, default: '' },
  triggerPrice: [Number, String],
  triggerCondition: String,
  pmTriggerPriceType: { type: String, default: 'LAST' },
  currentPriceRef: [Number, String],
  exchangeId: { type: String, default: '' },
  selectedAccount: { type: String, default: '' },
  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  lockedFields: { type: Array, default: () => [] },
  planType: { type: String, default: '' },
  limitExecutionMode: { type: String, default: 'LIMIT' },
  marketSlippageType: { type: String, default: 'NONE' },
  marketSlippageValue: [Number, String],
})

const emit = defineEmits([
  'update:marketType',
  'update:futuresAction',
  'update:futuresSide',
  'update:symbol',
  'update:quoteCurrency',
  'update:orderMode',
  'update:amount',
  'update:triggerPrice',
  'update:pmTriggerPriceType',
  'update:limitExecutionMode',
  'toggleTriggerCondition',
  'handleTabComplete',
  'toggleQuote',
  'handleAmountTab',
  'fillMax',
  'submitTask',
  'refreshPosition',
  'update:marketSlippageType',
  'update:marketSlippageValue',
])

const update = (key, val) => emit(`update:${key}`, val)
const limitPresetHasAny = (keys = []) => {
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
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const isPredictionMarket = computed(() => isPredictionMarketMarketType(props.marketType))
const effectiveHyperliquidSubmitBlocked = computed(
  () => !isPredictionMarket.value && hyperliquidSubmitBlocked.value,
)
const limitSelectedAccountName = computed(() => String(props.selectedAccount || '').split('/')[1] || '')

const LIMIT_PM_VALIDITY_STORAGE_KEY = 'pm_limit_validity_default'
const LIMIT_PM_SIDE_STORAGE_KEY = 'pm_limit_side_default'
const LIMIT_PM_OUTCOME_STORAGE_KEY = 'pm_limit_outcome_side_default'
const LIMIT_PM_IDENTIFIER_MODE_STORAGE_KEY = 'pm_limit_identifier_mode_default'
const LIMIT_PM_MARKET_SLIPPAGE_TYPE_STORAGE_KEY = 'pm_limit_market_slippage_type_default'
const LIMIT_PM_MARKET_SLIPPAGE_DISTANCE_STORAGE_KEY = 'pm_limit_market_slippage_distance'
const LIMIT_PM_MARKET_SLIPPAGE_RATIO_STORAGE_KEY = 'pm_limit_market_slippage_ratio'
const PM_AMOUNT_SLIDER_NODES = [0, 25, 33, 50, 66, 75, 100]
const LIMIT_PM_POST_ONLY_VALIDITY_TYPES = new Set(['GTC_PO', 'GTD_PO'])
const limitNormalizedPmTriggerPriceType = computed(() =>
  normalizePmActivationPriceType(props.pmTriggerPriceType),
)
const limitPmTriggerPriceTypeLabel = computed(() =>
  getPmActivationPriceTypeLabel(limitNormalizedPmTriggerPriceType.value),
)
const limitTogglePmTriggerPriceType = () => {
  if (!isPredictionMarket.value || isLocked('pmTriggerPriceType')) return
  update('pmTriggerPriceType', limitNormalizedPmTriggerPriceType.value === 'MID' ? 'LAST' : 'MID')
}

const limitPmNormalizeValidityType = (raw, postOnly = false) => {
  const normalized = String(raw || '').trim().toUpperCase()
  if (['ALO', 'PO', 'POST_ONLY', 'POSTONLY', 'GTX'].includes(normalized)) return 'GTC_PO'
  if (LIMIT_PM_POST_ONLY_VALIDITY_TYPES.has(normalized)) return normalized
  if (['GTC', 'GTD', 'FOK', 'FAK', 'IOC'].includes(normalized)) {
    return postOnly && ['GTC', 'GTD'].includes(normalized) ? `${normalized}_PO` : normalized
  }
  return 'GTC'
}

const limitPmGetValidityBaseType = (raw) =>
  String(limitPmNormalizeValidityType(raw) || 'GTC').replace(/_PO$/, '')

const limitPmIsPostOnlyValidityType = (raw) =>
  LIMIT_PM_POST_ONLY_VALIDITY_TYPES.has(limitPmNormalizeValidityType(raw))

const limitPmIsPostOnlyFlag = (source) =>
  source?.postOnly === true ||
  source?.post_only === true ||
  String(source?.postOnly).toLowerCase() === 'true' ||
  String(source?.post_only).toLowerCase() === 'true'

const limitPmReadStoredValidityType = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(LIMIT_PM_VALIDITY_STORAGE_KEY) : ''
  return limitPmNormalizeValidityType(saved)
}

const limitNormalizeMarketSlippageType = (rawVal) => {
  const normalized = String(rawVal || '')
    .trim()
    .toUpperCase()
  if (normalized === 'DISTANCE' || normalized === 'RATIO') return normalized
  return 'NONE'
}

const limitReadStoredPmText = (storageKey) =>
  typeof localStorage !== 'undefined' ? String(localStorage.getItem(storageKey) || '') : ''

const limitPmNormalizeSide = (raw) =>
  String(raw || '').trim().toUpperCase() === 'SELL' ? 'SELL' : 'BUY'
const limitPmNormalizeOutcomeSide = (raw) =>
  String(raw || '').trim().toUpperCase() === 'NO' ? 'NO' : 'YES'
const limitPmResolveOrderModeBySide = (side) =>
  limitPmNormalizeSide(side) === 'SELL' ? 'BY_BASE' : 'BY_QUOTE'
const limitPmReadStoredSide = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(LIMIT_PM_SIDE_STORAGE_KEY) : ''
  return limitPmNormalizeSide(saved)
}
const limitPmReadStoredOutcomeSide = () => {
  const saved =
    typeof localStorage !== 'undefined' ? localStorage.getItem(LIMIT_PM_OUTCOME_STORAGE_KEY) : ''
  return limitPmNormalizeOutcomeSide(saved)
}
const limitPmNormalizeIdentifierMode = (raw) =>
  String(raw || '').trim().toUpperCase() === 'TOKEN_ID' ? 'TOKEN_ID' : 'URL'
const limitPmReadStoredIdentifierMode = () => {
  const saved =
    typeof localStorage !== 'undefined'
      ? localStorage.getItem(LIMIT_PM_IDENTIFIER_MODE_STORAGE_KEY)
      : ''
  return limitPmNormalizeIdentifierMode(saved)
}

const handleFuturesActionChange = (action) => {
  syncFuturesActionSideChange({
    nextAction: action,
    currentAction: props.futuresAction,
    currentSide: props.futuresSide,
    isActionLocked: isLocked('futuresAction'),
    isSideLocked: isLocked('futuresSide'),
    update,
  })
}

const limitPrice = ref('')
const limitReadStoredTimeInForce = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem('limit_in_ex_tif_default') : ''
  return sanitizeLimitInExchangeTimeInForce(saved, props.exchangeId, props.marketType)
}
const timeInForce = ref(limitReadStoredTimeInForce())
const limitTimeInForceBeforeMarket = ref(limitReadStoredTimeInForce())
const limitPriceNormalizeLock = ref(false)
const limitSliderValue = ref(0)
const limitIsSliderDragging = ref(false)
const limitCachedMarketSlippageDistance = ref('')
const limitCachedMarketSlippageRatio = ref('')
const CHASE_NODES = [0, 25, 33, 50, 66, 75, 100]
const LIMIT_MARKET_SLIPPAGE_TYPE_STORAGE_KEY = 'limit_market_slippage_type_default'
const LIMIT_MARKET_SLIPPAGE_DISTANCE_STORAGE_KEY = 'limit_market_slippage_distance'
const LIMIT_MARKET_SLIPPAGE_RATIO_STORAGE_KEY = 'limit_market_slippage_ratio'
const limitInitialPmSide = limitPmReadStoredSide()
const limitPmForm = ref({
  eventIdentifier: '',
  identifierMode: limitPmReadStoredIdentifierMode(),
  outcomeSide: limitPmReadStoredOutcomeSide(),
  triggerPrice: '',
  limitPrice: '',
  validityType: limitPmReadStoredValidityType(),
})
const limitPmLastValidityType = ref(limitPmForm.value.validityType)
const limitPmAmountSliderValue = ref(0)
const limitPmAmountSliderDragging = ref(false)
const limitPmCachedMarketSlippageDistance = ref(
  limitReadStoredPmText(LIMIT_PM_MARKET_SLIPPAGE_DISTANCE_STORAGE_KEY),
)
const limitPmCachedMarketSlippageRatio = ref(
  limitReadStoredPmText(LIMIT_PM_MARKET_SLIPPAGE_RATIO_STORAGE_KEY),
)
const scheduledYear = ref('')
const scheduledMonth = ref('')
const scheduledDay = ref('')
const scheduledHour = ref('')
const scheduledMinute = ref('')
const scheduledTimeRefreshTrigger = ref(0)
let scheduledTimeRefreshTimer = null

const {
  parsedTitle: limitPmParsedTitle,
  parsedOptions: limitPmParsedOptions,
  selectedOption: limitPmSelectedOption,
  pickerResetKey: limitPmIdentifierPickerResetKey,
  executionTokenId: limitPmExecutionTokenId,
  outcomeLabels: limitPmOutcomeLabels,
  resetResolvedSelectionState: resetLimitPmResolvedSelectionState,
  handleIdentifierParsed: baseHandleLimitPmIdentifierParsed,
  handleIdentifierSelected: baseHandleLimitPmIdentifierSelected,
  handleIdentifierCleared: baseHandleLimitPmIdentifierCleared,
} = usePredictionMarketIdentifierState()
const {
  referencePriceText: limitPmReferencePriceText,
  priceLoading: limitPmPriceLoading,
  stopPricePolling: stopLimitPmPricePolling,
  refreshPrice: refreshLimitPmPrice,
} = usePredictionMarketReferencePrice({
  selectedAccountRef: computed(() => props.selectedAccount),
  accountNameRef: limitSelectedAccountName,
  tokenIdRef: limitPmExecutionTokenId,
  priceType: 'MID',
  scene: 'PM_LIMIT_PRICE_PREVIEW',
  contextLabel: tGlobal('strategy.strategy_limit.button.execute_pm_limit_order'),
})
const {
  positionSharesValue: limitPmPositionSharesValue,
  positionSharesText: limitPmPositionSharesText,
  positionLoading: limitPmPositionLoading,
  loadPositionShares: loadLimitPmPositionShares,
  resetPositionShares: resetLimitPmPositionShares,
} = usePredictionMarketPositionShares({
  selectedAccountRef: computed(() => props.selectedAccount),
  tokenIdRef: limitPmExecutionTokenId,
  enabledRef: isPredictionMarket,
  debugLabel: 'PM-LIMIT-IN-LIMIT',
})

const limitPmIdentifierHeadingText = computed(
  () => limitPmParsedTitle.value || tGlobal('ui.app.text.prediction_markets_identifier_label'),
)
const limitPmIdentifierPlaceholder = computed(() =>
  tGlobal('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id'),
)
const limitPmProviderAccountMismatchReason = computed(() =>
  isPredictionMarket.value
    ? resolvePmProviderAccountMismatchReason({
        form: limitPmForm.value,
        selectedOption: limitPmSelectedOption.value,
        selectedAccount: props.selectedAccount,
      })
    : '',
)
const limitPmSelectedProviderId = computed(() =>
  resolvePredictionMarketProviderIdFromAccount(props.selectedAccount),
)
const isLimitPmMarketOrder = computed(
  () => isPredictionMarket.value && normalizeLimitExecutionMode(props.limitExecutionMode) === 'MARKET',
)
const limitValidityOptions = computed(() => {
  if (limitPmSelectedProviderId.value === 'polymarket') {
    return [
      { value: 'GTC', label: tGlobal('ui.app.text.prediction_markets_validity_gtc') },
      { value: 'GTC_PO', label: tGlobal('ui.app.text.prediction_markets_validity_gtc_po') },
      { value: 'GTD', label: tGlobal('ui.app.text.prediction_markets_validity_gtd') },
      { value: 'GTD_PO', label: tGlobal('ui.app.text.prediction_markets_validity_gtd_po') },
      { value: 'FOK', label: tGlobal('ui.app.text.prediction_markets_validity_fok') },
      { value: 'FAK', label: tGlobal('ui.app.text.prediction_markets_validity_fak') },
    ]
  }
  if (limitPmSelectedProviderId.value === 'hyperliquid') {
    return [
      { value: 'GTC', label: tGlobal('ui.app.text.prediction_markets_validity_gtc') },
      { value: 'IOC', label: tGlobal('ui.app.text.prediction_markets_validity_ioc') },
      { value: 'GTC_PO', label: tGlobal('ui.app.text.prediction_markets_validity_alo') },
    ]
  }
  return [{ value: 'GTC', label: tGlobal('ui.app.text.prediction_markets_validity_gtc') }]
})
const limitPmSanitizeValidityTypeForAccount = (raw) => {
  const normalized = limitPmNormalizeValidityType(raw)
  const allowedValues = limitValidityOptions.value.map((option) => option.value)
  return allowedValues.includes(normalized) ? normalized : allowedValues[0] || 'GTC'
}
const limitPmMarketValidityOption = computed(() => {
  if (limitPmSelectedProviderId.value === 'polymarket') return 'FAK'
  if (limitPmSelectedProviderId.value === 'hyperliquid') return 'IOC'
  return 'GTC'
})
const limitPmEffectiveValidityOption = computed(() =>
  isLimitPmMarketOrder.value
    ? limitPmMarketValidityOption.value
    : limitPmSanitizeValidityTypeForAccount(limitPmForm.value.validityType),
)
const limitPmEffectiveValidityType = computed(() =>
  limitPmGetValidityBaseType(limitPmEffectiveValidityOption.value),
)
const limitPmEffectivePostOnly = computed(
  () => !isLimitPmMarketOrder.value && limitPmIsPostOnlyValidityType(limitPmEffectiveValidityOption.value),
)
const limitPmLivePriceText = computed(() => formatPmPriceText(limitPmReferencePriceText.value))
const limitPmGhostPriceText = computed(() => {
  if (isLimitPmMarketOrder.value) return ''
  if (String(limitPmForm.value.limitPrice || '').trim()) return ''
  return limitPmLivePriceText.value
})
const limitPmPricePlaceholder = computed(() =>
  limitPmLivePriceText.value ? '' : tGlobal('strategy.strategy_limit.text.please_enter_price'),
)
const limitPmShowAmountMaxTools = computed(
  () => isPredictionMarket.value && props.futuresSide === 'SELL' && props.orderMode === 'BY_BASE',
)
const limitPmAmountInputStep = computed(() => (props.orderMode === 'BY_BASE' ? 'any' : '0.01'))
const limitPmOrderAmountLabel = computed(() =>
  props.orderMode === 'BY_QUOTE'
    ? tGlobal('ui.app.text.prediction_markets_amount_label')
    : tGlobal('ui.app.text.prediction_markets_amount_shares_label'),
)
const limitPmOrderAmountPlaceholder = computed(() => {
  if (limitPmShowAmountMaxTools.value) {
    if (limitPmPositionLoading.value && limitPmExecutionTokenId.value) return '...'
    if (limitPmExecutionTokenId.value) return limitPmPositionSharesText.value
  }
  return props.orderMode === 'BY_QUOTE'
    ? tGlobal('ui.app.text.prediction_markets_amount_placeholder')
    : tGlobal('ui.app.text.prediction_markets_amount_shares_placeholder')
})
const limitPmMarketSlippageUnitText = computed(() =>
  props.marketSlippageType === 'DISTANCE' ? getPmCentSymbol() : '%',
)
const limitShouldShowPmExtraLeftRow = computed(
  () => isPredictionMarket.value && (limitPmEffectiveValidityType.value === 'GTD' || isLimitPmMarketOrder.value),
)

const isLimitMarketOrder = computed(
  () => !isPredictionMarket.value && normalizeLimitExecutionMode(props.limitExecutionMode) === 'MARKET',
)

const limitToSixSignificantNumber = (raw) => {
  const n = parseFloat(raw)
  if (!Number.isFinite(n) || n <= 0) return null
  return Number(n.toPrecision(6))
}

const limitToSixSignificantText = (raw) => {
  const n = limitToSixSignificantNumber(raw)
  if (!Number.isFinite(n) || n <= 0) return ''
  return n.toLocaleString('en-US', {
    useGrouping: false,
    maximumSignificantDigits: 6,
  })
}

const limitParsePositiveNumber = (rawValue) => {
  const text = String(rawValue || '').trim()
  if (!text) return null
  const parsed = Number(text)
  if (!Number.isFinite(parsed) || parsed <= 0) return null
  return parsed
}

const limitParsePmSlippageValue = () => {
  const text = String(props.marketSlippageValue ?? '').trim()
  if (!text) return null
  const parsed = Number(text)
  if (!Number.isFinite(parsed) || parsed <= 0) return null
  if (
    isPredictionMarket.value &&
    limitNormalizeMarketSlippageType(props.marketSlippageType) === 'DISTANCE' &&
    parsed >= 100
  ) {
    return null
  }
  return parsed
}

const limitIsPmMarketSlippageDistance = computed(
  () =>
    isPredictionMarket.value &&
    limitNormalizeMarketSlippageType(props.marketSlippageType) === 'DISTANCE',
)

const limitHandleMarketSlippageInput = (event) => {
  const rawValue = event?.target?.value
  const nextValue = limitIsPmMarketSlippageDistance.value
    ? normalizePmCentsDistanceInputText(rawValue)
    : rawValue
  if (event?.target && event.target.value !== nextValue) event.target.value = nextValue
  update('marketSlippageValue', nextValue)
}

const limitNormalizeMarketSlippageBlur = (event) => {
  if (!limitIsPmMarketSlippageDistance.value) return
  const nextValue = normalizePmCentsDistanceBlurText(
    event?.target?.value ?? props.marketSlippageValue,
  )
  if (event?.target && event.target.value !== nextValue) event.target.value = nextValue
  update('marketSlippageValue', nextValue)
}

const limitGetScheduledNowParts = () => {
  const nowParts = getDateTimePartsInAppTimeZone(new Date())
  if (!nowParts) {
    return {
      year: '',
      month: '',
      day: '',
      hour: '',
      minute: '',
    }
  }

  return {
    year: String(nowParts.year),
    month: String(nowParts.month).padStart(2, '0'),
    day: String(nowParts.day).padStart(2, '0'),
    hour: String(nowParts.hour).padStart(2, '0'),
    minute: String(nowParts.minute).padStart(2, '0'),
  }
}

const limitScheduledNowPlaceholders = computed(() => {
  void scheduledTimeRefreshTrigger.value
  return limitGetScheduledNowParts()
})

const limitGetScheduledDateTimeParts = () => ({
  year: scheduledYear.value,
  month: scheduledMonth.value,
  day: scheduledDay.value,
  hour: scheduledHour.value,
  minute: scheduledMinute.value,
})

const limitIsScheduledDateTimeValid = computed(() => {
  if (limitPmEffectiveValidityType.value !== 'GTD') return true
  void scheduledTimeRefreshTrigger.value
  return isMeaningfulDateTimeInputParts(limitGetScheduledDateTimeParts(), {
    nowParts: limitGetScheduledNowParts(),
  })
})

const limitHandleScheduledPartInput = {
  year: buildDateTimeInputHandler(
    'year',
    scheduledYear,
    limitGetScheduledNowParts,
    limitGetScheduledDateTimeParts,
  ),
  month: buildDateTimeInputHandler(
    'month',
    scheduledMonth,
    limitGetScheduledNowParts,
    limitGetScheduledDateTimeParts,
  ),
  day: buildDateTimeInputHandler(
    'day',
    scheduledDay,
    limitGetScheduledNowParts,
    limitGetScheduledDateTimeParts,
  ),
  hour: buildDateTimeInputHandler(
    'hour',
    scheduledHour,
    limitGetScheduledNowParts,
    limitGetScheduledDateTimeParts,
  ),
  minute: buildDateTimeInputHandler(
    'minute',
    scheduledMinute,
    limitGetScheduledNowParts,
    limitGetScheduledDateTimeParts,
  ),
}

const limitFocusScheduledInputAtEnd = (event) => {
  const input = event.currentTarget.querySelector('input')
  if (!input) return
  input.focus()
  setTimeout(() => {
    input.select()
  }, 0)
}

const limitFillScheduledByTab = (fieldKey) => {
  if (limitPmEffectiveValidityType.value !== 'GTD') return
  const order = ['year', 'month', 'day', 'hour', 'minute']
  const fieldIndex = order.indexOf(fieldKey)
  if (fieldIndex < 0) return

  const nowParts = limitGetScheduledNowParts()
  const fieldMap = {
    year: { model: scheduledYear },
    month: { model: scheduledMonth },
    day: { model: scheduledDay },
    hour: { model: scheduledHour },
    minute: { model: scheduledMinute },
  }

  for (let i = 0; i <= fieldIndex; i++) {
    const key = order[i]
    const target = fieldMap[key]
    if (!target) continue
    const normalized = formatDateTimeInputPart(key, nowParts[key])
    target.model.value = normalized
  }
}

const limitBuildExpireAtIso = () => {
  if (limitPmEffectiveValidityType.value !== 'GTD') return ''

  const scheduledParts = limitGetScheduledDateTimeParts()
  const parsedParts = parseDateTimeInputParts(scheduledParts, {
    nowParts: limitGetScheduledNowParts(),
  })
  if (!parsedParts) return ''
  if (!isMeaningfulDateTimeInputParts(scheduledParts, { nowParts: limitGetScheduledNowParts() })) {
    return ''
  }

  const scheduledDate = convertAppTimeZoneLocalToUtcDate({
    ...parsedParts,
    second: 0,
  })
  return scheduledDate ? scheduledDate.toISOString() : ''
}

const limitApplyExpireAtParts = (rawValue) => {
  const text = String(rawValue || '').trim()
  if (!text) {
    scheduledYear.value = ''
    scheduledMonth.value = ''
    scheduledDay.value = ''
    scheduledHour.value = ''
    scheduledMinute.value = ''
    return
  }

  const parsed = new Date(text)
  if (Number.isNaN(parsed.getTime())) {
    scheduledYear.value = ''
    scheduledMonth.value = ''
    scheduledDay.value = ''
    scheduledHour.value = ''
    scheduledMinute.value = ''
    return
  }

  const parts = getDateTimePartsInAppTimeZone(parsed)
  if (!parts) return

  scheduledYear.value = String(parts.year)
  scheduledMonth.value = String(parts.month).padStart(2, '0')
  scheduledDay.value = String(parts.day).padStart(2, '0')
  scheduledHour.value = String(parts.hour).padStart(2, '0')
  scheduledMinute.value = String(parts.minute).padStart(2, '0')
}

const limitIsTransientPriceInput = (raw) => {
  const s = String(raw ?? '')
  if (!s) return false
  return s === '.' || /^\d+\.$/.test(s) || /^\d+\.\d*0$/.test(s)
}

const limitApplyPmPreset = (raw) => {
  if (!raw || typeof raw !== 'object') return
  const source =
    raw.params && typeof raw.params === 'object'
      ? { ...raw, ...raw.params }
      : raw
  const copiedTokenId = String(
    source.selectedTokenId || source.selected_token_id || source.token_id || '',
  ).trim()
  const nextEventIdentifier = String(
    copiedTokenId ||
      source.eventIdentifier ||
      source.event_identifier ||
      source.originalEventIdentifier ||
      source.original_event_identifier ||
      '',
  ).trim()
  const nextSide = limitPmNormalizeSide(source.side || props.futuresSide || limitInitialPmSide)
  const nextValidity = limitPmNormalizeValidityType(
    source.validityType || source.validity_type || limitPmForm.value.validityType,
    limitPmIsPostOnlyFlag(source),
  )
  const nextExecutionMode = normalizeLimitExecutionMode(
    source.limitExecutionMode || source.limit_execution_mode || props.limitExecutionMode,
  )

  if (nextSide !== props.futuresSide) update('futuresSide', nextSide)
  const presetOrderMode = source.orderMode ?? source.order_mode
  if (presetOrderMode !== undefined && presetOrderMode !== null && String(presetOrderMode).trim()) {
    update(
      'orderMode',
      String(presetOrderMode).trim().toUpperCase() === 'BY_BASE' ? 'BY_BASE' : 'BY_QUOTE',
    )
  } else {
    update('orderMode', limitPmResolveOrderModeBySide(nextSide))
  }
  if (source.amount !== undefined && source.amount !== null) {
    update('amount', String(source.amount || ''))
  }
  if (nextExecutionMode !== props.limitExecutionMode) {
    update('limitExecutionMode', nextExecutionMode)
  }

  limitPmForm.value.eventIdentifier = nextEventIdentifier
  limitPmForm.value.identifierMode = limitPmNormalizeIdentifierMode(
    copiedTokenId ? 'TOKEN_ID' : source.identifierMode || source.identifier_mode,
  )
  limitPmForm.value.outcomeSide = limitPmNormalizeOutcomeSide(
    source.outcomeSide || source.outcome_side || limitPmForm.value.outcomeSide,
  )
  limitPmForm.value.triggerPrice = formatPmOptionalPriceText(source.triggerPrice ?? source.trigger_price ?? '')
  limitPmForm.value.limitPrice = formatPmPriceText(source.limitPrice ?? source.limit_price ?? '')
  limitPmForm.value.validityType = nextExecutionMode === 'MARKET' ? 'FAK' : nextValidity
  limitPmLastValidityType.value = nextValidity

  const presetMarketSlippageType = source.marketSlippageType ?? source.market_slippage_type
  if (presetMarketSlippageType !== undefined && presetMarketSlippageType !== null) {
    update('marketSlippageType', limitNormalizeMarketSlippageType(presetMarketSlippageType))
  }
  const presetMarketSlippageValue = source.marketSlippageValue ?? source.market_slippage_value
  if (presetMarketSlippageValue !== undefined && presetMarketSlippageValue !== null) {
    update('marketSlippageValue', presetMarketSlippageValue)
  }

  resetLimitPmResolvedSelectionState()
  applyPmIdentifierPreset({
    presetParams: source,
    formRef: limitPmForm,
    selectedOptionRef: limitPmSelectedOption,
    parsedTitleRef: limitPmParsedTitle,
    parsedOptionsRef: limitPmParsedOptions,
  })
  limitApplyExpireAtParts(source.expireAt || source.expire_at || '')
}

const limitHandlePmSideChange = (side) => {
  if (isLocked('futuresSide')) return
  const normalized = limitPmNormalizeSide(side)
  update('futuresSide', normalized)
  if (props.mode !== 'EMBEDDED') {
    update('orderMode', limitPmResolveOrderModeBySide(normalized))
  }
}

const limitHandlePmIdentifierParsed = (payload) => {
  baseHandleLimitPmIdentifierParsed(payload, limitPmForm)
  stopLimitPmPricePolling()
  limitPmReferencePriceText.value = ''
}

const limitHandlePmIdentifierSelected = (option) => {
  baseHandleLimitPmIdentifierSelected(option, limitPmForm)
  stopLimitPmPricePolling()
  limitPmReferencePriceText.value = ''
  void refreshLimitPmPrice([loadLimitPmPositionShares()])
}

const limitHandlePmIdentifierCleared = () => {
  baseHandleLimitPmIdentifierCleared(limitPmForm)
  stopLimitPmPricePolling()
  limitPmReferencePriceText.value = ''
  resetLimitPmPositionShares()
}

const limitRefreshPmRuntime = () => {
  void refreshLimitPmPrice([
    loadLimitPmPositionShares({
      refresh: true,
      scene: POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH,
    }),
  ])
}

watch(
  () => props.presetParams,
  (next) => {
    if (!next || typeof next !== 'object') return
    const source = {
      ...next,
      ...(next.params && typeof next.params === 'object' ? next.params : {}),
    }
    if (
      isPredictionMarketMarketType(source.marketType || source.market_type || props.marketType)
    ) {
      limitApplyPmPreset(source)
      return
    }
    if (source.limitPrice !== undefined && source.limitPrice !== null && source.limitPrice !== '') {
      limitPrice.value = limitToSixSignificantText(source.limitPrice)
    }
    if (
      source.limitExecutionMode !== undefined ||
      source.limit_execution_mode !== undefined
    ) {
      const normalizedMode = normalizeLimitExecutionMode(
        source.limitExecutionMode ?? source.limit_execution_mode,
      )
      if (normalizedMode !== props.limitExecutionMode) {
        update('limitExecutionMode', normalizedMode)
      }
    }
    const rawTif =
      source.timeInForce ?? source.time_in_force ?? (source.postOnly ? 'PO' : timeInForce.value)
    timeInForce.value = sanitizeLimitInExchangeTimeInForce(
      rawTif,
      props.exchangeId,
      props.marketType,
    )
  },
  { immediate: true, deep: true },
)

watch(
  () => props.limitExecutionMode,
  (next) => {
    const normalized = normalizeLimitExecutionMode(next)
    if (normalized !== next) {
      update('limitExecutionMode', normalized)
    }
  },
  { immediate: true },
)

watch(
  [() => props.exchangeId, () => props.marketType, timeInForce, () => props.limitExecutionMode],
  ([exchangeId, marketType, tif, executionMode]) => {
    if (normalizeLimitExecutionMode(executionMode) === 'MARKET') return
    const normalized = sanitizeLimitInExchangeTimeInForce(tif, exchangeId, marketType)
    if (normalized !== tif) {
      timeInForce.value = normalized
    }
  },
  { immediate: true },
)

watch(
  isLimitMarketOrder,
  (isMarket, wasMarket) => {
    if (isMarket) {
      const normalizedCurrentTif = sanitizeLimitInExchangeTimeInForce(
        timeInForce.value,
        props.exchangeId,
        props.marketType,
      )
      limitTimeInForceBeforeMarket.value = normalizedCurrentTif
      if (timeInForce.value !== 'IOC') {
        timeInForce.value = 'IOC'
      }
      return
    }

    if (wasMarket) {
      const restoreTif = sanitizeLimitInExchangeTimeInForce(
        limitTimeInForceBeforeMarket.value,
        props.exchangeId,
        props.marketType,
      )
      if (timeInForce.value !== restoreTif) {
        timeInForce.value = restoreTif
      }
    }
  },
  { immediate: true },
)

const limitHandleEnterKey = () => {
  emit('refreshPosition')
}

const submitBtnText = computed(() => {
  if (effectiveHyperliquidSubmitBlocked.value) {
    return tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
  }
  if (props.mode === 'EMBEDDED') return tGlobal('strategy.strategy_limit.button.confirm_configuration')
  if (props.isSubmitting) return tGlobal('strategy.strategy_limit.button.submitting')
  if (isPredictionMarket.value) {
    return isLimitPmMarketOrder.value
      ? tGlobal('strategy.strategy_limit.button.execute_pm_market_order')
      : tGlobal('strategy.strategy_limit.button.execute_pm_limit_order')
  }
  return isLimitMarketOrder.value
    ? tGlobal('strategy.strategy_limit.button.execute_market_order')
    : tGlobal('strategy.strategy_limit.button.execute_limit_order')
})

const limitExecutionModeLockClass = computed(() => ({
  'disabled-mode': isLocked('limitExecutionMode') && !isLimitExecutionModeSpecialLocked.value,
  'post-only-btn-lock-muted': isLocked('limitExecutionMode') && !isLimitExecutionModeSpecialLocked.value,
}))
const isLimitExecutionModeSpecialLocked = computed(
  () =>
    props.mode === 'EMBEDDED' &&
    props.planType === 'plan_both_Scaled' &&
    props.presetParams?._scaledEmbeddedLockContext === 'LIMIT_PRICE' &&
    isLocked('limitExecutionMode'),
)

const limitButtonClass = computed(() => {
  return props.futuresSide === 'SELL' ? 'btn-red' : ''
})

const limitHandleSliderChange = (pct) => {
  if (isLocked('amount')) return
  limitIsSliderDragging.value = true
  if (!props.maxPosition || parseFloat(props.maxPosition) <= 0) return

  const total = parseFloat(props.maxPosition)
  const target = total * (pct / 100)
  const valStr = target.toFixed(6).replace(/\.?0+$/, '')
  update('amount', valStr)

  setTimeout(() => {
    limitIsSliderDragging.value = false
  }, 100)
}

watch(
  () => props.amount,
  (newVal) => {
    if (isPredictionMarket.value) {
      if (limitPmAmountSliderDragging.value) return
      if (!limitPmShowAmountMaxTools.value || limitPmPositionSharesValue.value <= 0) {
        limitPmAmountSliderValue.value = 0
        return
      }

      const amt = parseFloat(newVal) || 0
      const pct = Math.max(0, Math.min(100, (amt / limitPmPositionSharesValue.value) * 100))
      if (Math.abs(pct - limitPmAmountSliderValue.value) > 0.01) {
        limitPmAmountSliderValue.value = pct
      }
      return
    }

    if (limitIsSliderDragging.value) return
    if (!props.maxPosition || parseFloat(props.maxPosition) <= 0) {
      limitSliderValue.value = 0
      return
    }

    const amt = parseFloat(newVal) || 0
    const max = parseFloat(props.maxPosition)
    let pct = (amt / max) * 100
    pct = Math.max(0, Math.min(100, pct))

    if (Math.abs(pct - limitSliderValue.value) > 0.01) {
      limitSliderValue.value = pct
    }
  },
)

watch(
  () => props.maxPosition,
  () => {
    if (!props.amount) limitSliderValue.value = 0
  },
)

const showSlider = computed(() => {
  if (props.orderMode !== 'BY_BASE') return false
  if (props.marketType === 'FUTURES') return props.futuresAction === 'CLOSE'
  if (props.marketType === 'SPOT') return props.futuresSide === 'SELL'
  return false
})

const limitFormatPriceInput = (raw) => {
  return limitToSixSignificantText(raw)
}

const limitLivePriceText = computed(() => {
  const n = parseFloat(props.currentPriceRef)
  if (!Number.isFinite(n) || n <= 0) return ''
  return limitFormatPriceInput(n)
})

const limitGhostPriceText = computed(() => {
  if (isLimitMarketOrder.value) return ''
  const raw = String(limitPrice.value ?? '').trim()
  if (raw) return ''
  return limitLivePriceText.value
})

const limitHandlePriceTab = () => {
  if (isLocked('limitPrice') || isLimitMarketOrder.value) return
  if (!limitLivePriceText.value) return
  limitPrice.value = limitLivePriceText.value
}

const limitHandlePriceInput = (event) => {
  if (isLimitMarketOrder.value) return
  limitPrice.value = event?.target?.value ?? ''
}

const limitSyncPmLimitPriceInput = (event, nextValue) => {
  const input = event?.target
  if (input && input.value !== nextValue) {
    input.value = nextValue
  }
  limitPmForm.value.limitPrice = nextValue
}

const limitSyncPmTriggerPriceInput = (event, nextValue) => {
  const input = event?.target
  if (input && input.value !== nextValue) {
    input.value = nextValue
  }
  limitPmForm.value.triggerPrice = nextValue
}

const limitHandlePmPriceInput = (event) => {
  if (isLimitPmMarketOrder.value) return
  limitSyncPmLimitPriceInput(event, normalizePmCentsInputText(event?.target?.value))
}

const limitNormalizePmPriceBlur = (event) => {
  if (isLimitPmMarketOrder.value) return
  limitSyncPmLimitPriceInput(
    event,
    normalizePmCentsBlurText(event?.target?.value ?? limitPmForm.value.limitPrice),
  )
}

const limitHandlePmTriggerPriceInput = (event) => {
  limitSyncPmTriggerPriceInput(
    event,
    normalizePmCentsInputText(event?.target?.value),
  )
}

const limitNormalizePmTriggerPriceBlur = (event) => {
  limitSyncPmTriggerPriceInput(
    event,
    normalizePmCentsBlurText(event?.target?.value ?? limitPmForm.value.triggerPrice, {
      allowZero: false,
      allowHundred: false,
    }),
  )
}

const limitAdjustPriceByRatio = (delta) => {
  if (isLocked('limitPrice') || isLimitMarketOrder.value) return
  const raw = String(limitPrice.value || '').trim()
  if (!raw) return
  const current = parseFloat(raw)
  if (!Number.isFinite(current) || current <= 0) return

  const next = current * (1 + delta)
  if (!Number.isFinite(next) || next <= 0) return
  limitPrice.value = limitFormatPriceInput(next)
}

const limitAdjustPmLimitPrice = (delta) => {
  if (isLocked('limitPrice') || isLimitPmMarketOrder.value) return
  const rawValue = String(limitPmForm.value.limitPrice || '').trim()
  if (!rawValue) return
  const currentValue = Number(rawValue)
  if (!Number.isFinite(currentValue) || currentValue <= 0) return
  const nextValue = Number((currentValue + delta).toPrecision(12))
  if (!Number.isFinite(nextValue) || nextValue <= 0 || nextValue >= 100) return
  limitPmForm.value.limitPrice = String(Math.min(99, Math.max(1, nextValue))).replace(/\.0$/, '')
}

const limitHandlePmPriceTab = () => {
  if (isLocked('limitPrice') || isLimitPmMarketOrder.value) return
  if (String(limitPmForm.value.limitPrice || '').trim()) return
  if (!limitPmLivePriceText.value) return
  limitPmForm.value.limitPrice = limitPmLivePriceText.value
}

const limitFillPmMaxShares = () => {
  if (!limitPmShowAmountMaxTools.value) return
  update('amount', limitPmPositionSharesText.value)
}

const limitHandlePmAmountTab = (event) => {
  if (String(props.amount || '').trim()) return
  if (!limitPmShowAmountMaxTools.value) return
  event?.preventDefault()
  limitFillPmMaxShares()
}

const limitHandleAmountTabKey = (event) => {
  if (isPredictionMarket.value) {
    limitHandlePmAmountTab(event)
    return
  }
  handlePositionDataAmountTab(event, () => emit('handleAmountTab'))
}

const limitHandlePmAmountSliderChange = (pct) => {
  if (isLocked('amount') || !limitPmShowAmountMaxTools.value) return
  limitPmAmountSliderDragging.value = true
  const target = limitPmPositionSharesValue.value * (pct / 100)
  update('amount', target.toFixed(8).replace(/\.?0+$/, ''))
  setTimeout(() => {
    limitPmAmountSliderDragging.value = false
  }, 100)
}

const limitToggleExecutionMode = () => {
  if (isLocked('limitExecutionMode')) return
  update('limitExecutionMode', normalizeLimitExecutionMode(props.limitExecutionMode) === 'MARKET' ? 'LIMIT' : 'MARKET')
}

const limitToggleMarketSlippageType = () => {
  if (isLocked('marketSlippageType')) return

  let next = 'DISTANCE'
  if (props.marketSlippageType === 'DISTANCE') next = 'RATIO'
  else if (props.marketSlippageType === 'RATIO') next = 'NONE'

  update('marketSlippageType', next)
}

const visibleTimeInForceOptions = computed(() => {
  if (isLimitMarketOrder.value) {
    return [{ value: 'IOC', label: 'IOC' }]
  }
  return getLimitInExchangeTimeInForceOptions(props.exchangeId, props.marketType)
})

const isTimeInForceLocked = computed(() => {
  return isLimitMarketOrder.value || isLocked('timeInForce')
})

const limitExecutionModeButtonText = computed(() =>
  normalizeLimitExecutionMode(props.limitExecutionMode) === 'MARKET'
    ? tGlobal('strategy.strategy_limit.text.market_order')
    : tGlobal('strategy.strategy_limit.text.limit_order'),
)

const limitSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !props.submitBlockedReason,
      reason: props.submitBlockedReason,
    },
    {
      when: !isPredictionMarket.value && !isLimitMarketOrder.value,
      valid: Number.isFinite(limitToSixSignificantNumber(limitPrice.value)),
      reason: tGlobal('strategy.strategy_limit.dialog.enter_valid_exchange_order_price'),
    },
    {
      when: isPredictionMarket.value && !predictionMarketEnabled.value,
      valid: false,
      reason: tGlobal('ui.app.text.settings_preferences_prediction_market_disabled'),
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(String(limitPmForm.value.eventIdentifier || '').trim()),
      reason: tGlobal('ui.app.text.prediction_markets_fill_identifier_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(normalizePredictionMarketMarketInput(limitPmForm.value.eventIdentifier)),
      reason: tGlobal('ui.app.text.prediction_markets_invalid_specific_market_link'),
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(limitPmExecutionTokenId.value),
      reason: tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: !limitPmProviderAccountMismatchReason.value,
      reason: limitPmProviderAccountMismatchReason.value,
    },
    {
      when: isPredictionMarket.value && !isLimitPmMarketOrder.value,
      valid: parsePmCentsNumber(limitPmForm.value.limitPrice) !== null,
      reason: tGlobal('ui.app.text.prediction_markets_fill_limit_price_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: limitParsePositiveNumber(props.amount) !== null,
      reason: tGlobal('ui.app.text.prediction_markets_fill_amount_first'),
    },
    {
      when: isPredictionMarket.value && limitPmEffectiveValidityType.value === 'GTD',
      valid: limitIsScheduledDateTimeValid.value,
      reason: tGlobal('ui.app.text.prediction_markets_fill_expire_at_first'),
    },
    {
      when:
        (isPredictionMarket.value ? isLimitPmMarketOrder.value : isLimitMarketOrder.value) &&
        limitNormalizeMarketSlippageType(props.marketSlippageType) !== 'NONE',
      valid: limitParsePmSlippageValue() !== null,
      reason: tGlobal('strategy.strategy_limit.dialog.enter_valid_market_slippage_value'),
    },
  ]),
)

const limitHandleSubmit = () => {
  if (limitSubmitBlockedReason.value) {
    alert(limitSubmitBlockedReason.value)
    return
  }

  if (isPredictionMarket.value) {
    const triggerPriceText = String(limitPmForm.value.triggerPrice || '').trim()
    const parsedTriggerPrice = parsePmCentsNumber(triggerPriceText, {
      allowZero: false,
      allowHundred: false,
    })
    if (triggerPriceText && parsedTriggerPrice === null) {
      alert(tGlobal('strategy.strategy_cond.dialog.enter_valid_trigger_price'))
      return
    }
    const hasTriggerPrice = parsedTriggerPrice !== null && parsedTriggerPrice > 0
    const selectedTokenId = String(limitPmExecutionTokenId.value || '').trim()
    const pmSubmitFields = buildPmIdentifierSubmitFields({
      form: limitPmForm.value,
      selectedOption: limitPmSelectedOption.value,
      tokenId: selectedTokenId,
      selectedAccount: props.selectedAccount,
    })
    const normalizedLimitPrice = convertPmCentsTextToPrice(limitPmForm.value.limitPrice)
    const normalizedTriggerPrice = convertPmCentsTextToPrice(triggerPriceText)
    const rawMarketSlippageType = limitNormalizeMarketSlippageType(props.marketSlippageType)
    const marketSlippageValueText = String(props.marketSlippageValue ?? '').trim()
    const normalizedMarketSlippageType =
      isLimitPmMarketOrder.value && rawMarketSlippageType !== 'NONE'
        ? rawMarketSlippageType
        : 'NONE'
    const normalizedMarketSlippageValue =
      normalizedMarketSlippageType === 'NONE' ? '' : marketSlippageValueText

    emit('submitTask', {
    instant: takeSubmitInstant(),
      strategy_name: 'limit_in_exchange',
      marketType: 'PM',
      market_type: 'PM',
      ...pmSubmitFields,
      side: props.futuresSide === 'SELL' ? 'SELL' : 'BUY',
      triggerCondition: hasTriggerPrice ? props.triggerCondition : undefined,
      triggerPrice: hasTriggerPrice ? normalizedTriggerPrice || undefined : undefined,
      ...(hasTriggerPrice
        ? buildPmActivationPriceTypePayload(limitNormalizedPmTriggerPriceType.value)
        : {}),
      orderMode: props.orderMode,
      limitPrice: isLimitPmMarketOrder.value ? undefined : normalizedLimitPrice || undefined,
      validityType: limitPmEffectiveValidityType.value,
      postOnly: limitPmEffectivePostOnly.value,
      post_only: limitPmEffectivePostOnly.value,
      expireAt:
        limitPmEffectiveValidityType.value === 'GTD'
          ? limitBuildExpireAtIso() || undefined
          : undefined,
      amount: String(props.amount || '').trim(),
      limitExecutionMode: isLimitPmMarketOrder.value ? 'MARKET' : 'LIMIT',
      marketSlippageType: normalizedMarketSlippageType,
      marketSlippageValue: normalizedMarketSlippageValue,
    })
    return
  }

  let normalizedLimitPrice = null
  if (!isLimitMarketOrder.value) {
    normalizedLimitPrice = limitToSixSignificantNumber(limitPrice.value)
    if (!Number.isFinite(normalizedLimitPrice) || normalizedLimitPrice <= 0) {
      alert(tGlobal('strategy.strategy_limit.dialog.enter_valid_exchange_order_price'))
      return
    }
  }

  const normalizedTif = isLimitMarketOrder.value
    ? null
    : sanitizeLimitInExchangeTimeInForce(timeInForce.value, props.exchangeId, props.marketType)
  const rawMarketSlippageType = limitNormalizeMarketSlippageType(props.marketSlippageType)
  const rawMarketSlippageValueText = String(props.marketSlippageValue ?? '').trim()
  const parsedMarketSlippageValue = Number(rawMarketSlippageValueText)
  const hasValidMarketSlippageValue =
    rawMarketSlippageValueText !== '' &&
    Number.isFinite(parsedMarketSlippageValue) &&
    parsedMarketSlippageValue > 0
  const normalizedMarketSlippageType =
    isLimitMarketOrder.value && rawMarketSlippageType !== 'NONE' && hasValidMarketSlippageValue
      ? rawMarketSlippageType
      : 'NONE'
  const normalizedMarketSlippageValue =
    normalizedMarketSlippageType === 'NONE' ? '' : rawMarketSlippageValueText

  emit('submitTask', {
    instant: takeSubmitInstant(),
    limitExecutionMode: isLimitMarketOrder.value ? 'MARKET' : 'LIMIT',
    limitPrice: normalizedLimitPrice,
    postOnly: normalizedTif === 'PO',
    timeInForce: normalizedTif,
    marketType: props.marketType || 'FUTURES',
    marketSlippageType: normalizedMarketSlippageType,
    marketSlippageValue: normalizedMarketSlippageValue,
  })
}

onMounted(() => {
  scheduledTimeRefreshTimer = setInterval(() => {
    if (limitPmEffectiveValidityType.value === 'GTD') {
      scheduledTimeRefreshTrigger.value += 1
    }
  }, 60000)

  if (props.marketType === 'PM') {
    const initialSide = limitPmNormalizeSide(props.futuresSide || limitInitialPmSide)
    if (props.futuresSide !== initialSide) update('futuresSide', initialSide)
    if (!props.orderMode) update('orderMode', limitPmResolveOrderModeBySide(initialSide))
  }

  const savedDistanceKey = isPredictionMarket.value
    ? LIMIT_PM_MARKET_SLIPPAGE_DISTANCE_STORAGE_KEY
    : LIMIT_MARKET_SLIPPAGE_DISTANCE_STORAGE_KEY
  const savedRatioKey = isPredictionMarket.value
    ? LIMIT_PM_MARKET_SLIPPAGE_RATIO_STORAGE_KEY
    : LIMIT_MARKET_SLIPPAGE_RATIO_STORAGE_KEY
  const savedTypeKey = isPredictionMarket.value
    ? LIMIT_PM_MARKET_SLIPPAGE_TYPE_STORAGE_KEY
    : LIMIT_MARKET_SLIPPAGE_TYPE_STORAGE_KEY
  const cachedDistanceRef = isPredictionMarket.value
    ? limitPmCachedMarketSlippageDistance
    : limitCachedMarketSlippageDistance
  const cachedRatioRef = isPredictionMarket.value
    ? limitPmCachedMarketSlippageRatio
    : limitCachedMarketSlippageRatio

  const savedDistance = localStorage.getItem(savedDistanceKey)
  if (savedDistance) cachedDistanceRef.value = savedDistance

  const savedRatio = localStorage.getItem(savedRatioKey)
  if (savedRatio) cachedRatioRef.value = savedRatio

  const savedType = limitNormalizeMarketSlippageType(localStorage.getItem(savedTypeKey))
  const hasSlippageTypePreset = limitPresetHasAny(['marketSlippageType', 'market_slippage_type'])
  const hasSlippageValuePreset = limitPresetHasAny(['marketSlippageValue', 'market_slippage_value'])

  if (!hasSlippageTypePreset && savedType !== 'NONE' && savedType !== props.marketSlippageType) {
    update('marketSlippageType', savedType)
    return
  }

  if (hasSlippageValuePreset) return

  const currentType = limitNormalizeMarketSlippageType(props.marketSlippageType)
  if (currentType === 'DISTANCE' && cachedDistanceRef.value) {
    update('marketSlippageValue', cachedDistanceRef.value)
  } else if (currentType === 'RATIO' && cachedRatioRef.value) {
    update('marketSlippageValue', cachedRatioRef.value)
  }
})

watch(
  [() => props.marketSlippageType, () => props.marketType],
  ([newType, marketType]) => {
    const normalizedType = limitNormalizeMarketSlippageType(newType)
    const isPmMarketType = isPredictionMarketMarketType(marketType)
    const typeStorageKey = isPmMarketType
      ? LIMIT_PM_MARKET_SLIPPAGE_TYPE_STORAGE_KEY
      : LIMIT_MARKET_SLIPPAGE_TYPE_STORAGE_KEY
    const cachedDistanceRef = isPmMarketType
      ? limitPmCachedMarketSlippageDistance
      : limitCachedMarketSlippageDistance
    const cachedRatioRef = isPmMarketType
      ? limitPmCachedMarketSlippageRatio
      : limitCachedMarketSlippageRatio
    scheduleDeferredStorageWrite(typeStorageKey, normalizedType)

    if (normalizedType === 'NONE') {
      update('marketSlippageValue', '')
      return
    }

    if (normalizedType === 'DISTANCE') {
      update('marketSlippageValue', cachedDistanceRef.value)
      return
    }

    update('marketSlippageValue', cachedRatioRef.value)
  },
)

watch(
  () => props.marketSlippageValue,
  (newVal) => {
    const normalizedType = limitNormalizeMarketSlippageType(props.marketSlippageType)
    if (normalizedType === 'NONE') return

    const nextValue = newVal || ''
    const isPmMarketType = isPredictionMarket.value
    const cachedDistanceRef = isPmMarketType
      ? limitPmCachedMarketSlippageDistance
      : limitCachedMarketSlippageDistance
    const cachedRatioRef = isPmMarketType
      ? limitPmCachedMarketSlippageRatio
      : limitCachedMarketSlippageRatio
    const distanceStorageKey = isPmMarketType
      ? LIMIT_PM_MARKET_SLIPPAGE_DISTANCE_STORAGE_KEY
      : LIMIT_MARKET_SLIPPAGE_DISTANCE_STORAGE_KEY
    const ratioStorageKey = isPmMarketType
      ? LIMIT_PM_MARKET_SLIPPAGE_RATIO_STORAGE_KEY
      : LIMIT_MARKET_SLIPPAGE_RATIO_STORAGE_KEY
    if (normalizedType === 'DISTANCE') {
      if (nextValue === cachedDistanceRef.value) return
      cachedDistanceRef.value = nextValue
      scheduleDeferredStorageWrite(distanceStorageKey, nextValue)
      return
    }

    if (nextValue === cachedRatioRef.value) return
    cachedRatioRef.value = nextValue
    scheduleDeferredStorageWrite(ratioStorageKey, nextValue)
  },
)

onUnmounted(() => {
  if (scheduledTimeRefreshTimer) {
    clearInterval(scheduledTimeRefreshTimer)
  }
  stopLimitPmPricePolling()
  flushAllDeferredStorageWrites()
})

watch(limitPrice, (next) => {
  if (limitPriceNormalizeLock.value || isLimitMarketOrder.value) return
  const raw = String(next ?? '')
  if (!raw || limitIsTransientPriceInput(raw)) return

  const normalized = limitToSixSignificantText(raw)
  if (!normalized) return
  if (normalized === raw) return

  limitPriceNormalizeLock.value = true
  limitPrice.value = normalized
  limitPriceNormalizeLock.value = false
})

watch(
  () => [predictionMarketEnabled.value, props.marketType],
  ([enabled, marketType]) => {
    if (enabled) return
    if (!isPredictionMarketMarketType(marketType)) return
    update('marketType', 'FUTURES')
  },
  { immediate: true },
)

watch(
  () => props.marketType,
  (marketType) => {
    if (!isPredictionMarketMarketType(marketType)) {
      resetLimitPmPositionShares()
      stopLimitPmPricePolling()
      limitPmReferencePriceText.value = ''
      return
    }

    const normalizedSide = limitPmNormalizeSide(props.futuresSide || limitInitialPmSide)
    if (normalizedSide !== props.futuresSide) {
      update('futuresSide', normalizedSide)
    }
    if (props.mode !== 'EMBEDDED') {
      update('orderMode', limitPmResolveOrderModeBySide(normalizedSide))
    }
  },
  { immediate: true },
)

watch(
  () => [props.selectedAccount, limitPmExecutionTokenId.value, props.futuresSide, props.orderMode, props.marketType],
  () => {
    if (!isPredictionMarket.value) {
      resetLimitPmPositionShares()
      return
    }
    void loadLimitPmPositionShares()
  },
  { immediate: true },
)

watch(
  () => limitPmForm.value.validityType,
  (value) => {
    const normalized = isLimitPmMarketOrder.value
      ? limitPmMarketValidityOption.value
      : limitPmSanitizeValidityTypeForAccount(value)
    if (limitPmForm.value.validityType !== normalized) {
      limitPmForm.value.validityType = normalized
      return
    }
    if (!isLimitPmMarketOrder.value) {
      limitPmLastValidityType.value = normalized
      scheduleDeferredStorageWrite(LIMIT_PM_VALIDITY_STORAGE_KEY, normalized)
    }
  },
  { immediate: true },
)

watch(
  () => props.limitExecutionMode,
  (value, previousValue) => {
    if (!isPredictionMarket.value) return
    const normalized = normalizeLimitExecutionMode(value)
    if (normalized !== value) {
      update('limitExecutionMode', normalized)
      return
    }
    if (normalized === 'MARKET') {
      if (previousValue !== 'MARKET') {
        limitPmLastValidityType.value = limitPmSanitizeValidityTypeForAccount(
          limitPmForm.value.validityType,
        )
      }
      limitPmForm.value.validityType = limitPmMarketValidityOption.value
      return
    }
    limitPmForm.value.validityType = limitPmSanitizeValidityTypeForAccount(
      limitPmLastValidityType.value,
    )
  },
  { immediate: true },
)

watch(
  [limitPmSelectedProviderId, isPredictionMarket, isLimitPmMarketOrder],
  () => {
    if (!isPredictionMarket.value) return
    const normalized = isLimitPmMarketOrder.value
      ? limitPmMarketValidityOption.value
      : limitPmSanitizeValidityTypeForAccount(limitPmForm.value.validityType)
    if (limitPmForm.value.validityType !== normalized) {
      limitPmForm.value.validityType = normalized
    }
  },
  { immediate: true },
)

watch(
  () => [props.futuresSide, limitPmForm.value.outcomeSide],
  ([side, outcomeSide]) => {
    if (!isPredictionMarket.value) return
    const normalizedSide = limitPmNormalizeSide(side)
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(LIMIT_PM_SIDE_STORAGE_KEY, normalizedSide)
      if (limitPmForm.value.identifierMode !== 'TOKEN_ID') {
        localStorage.setItem(
          LIMIT_PM_OUTCOME_STORAGE_KEY,
          limitPmNormalizeOutcomeSide(outcomeSide),
        )
      }
    }
  },
)

watch(
  () => limitPmForm.value.identifierMode,
  (value) => {
    const normalizedMode = limitPmNormalizeIdentifierMode(value)
    if (limitPmForm.value.identifierMode !== normalizedMode) {
      limitPmForm.value.identifierMode = normalizedMode
      return
    }
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(LIMIT_PM_IDENTIFIER_MODE_STORAGE_KEY, normalizedMode)
    }
    if (normalizedMode === 'TOKEN_ID') {
      limitPmForm.value.outcomeSide = ''
    }
  },
  { immediate: true },
)

watch(
  () => [
    limitPmForm.value.eventIdentifier,
    limitPmForm.value.identifierMode,
    limitPmForm.value.outcomeSide,
    props.selectedAccount,
  ],
  () => {
    if (!isPredictionMarket.value) return
    stopLimitPmPricePolling()
    limitPmReferencePriceText.value = ''
  },
)

defineExpose({
  limitPmForm,
  limitPmExecutionTokenId,
})
const instantScenarioAvailable = computed(() => String(isPredictionMarket.value ? limitPmForm.value.triggerPrice || '' : props.triggerPrice ?? '').trim() === '')
const { enabled: instantEnabled, available: instantAvailable, takeSubmitInstant } = useInstantOrder(props, 'limit_in_exchange', instantScenarioAvailable, isLocked)
</script>

<template>
  <div
    class="strategy-wrapper"
    :class="{ 'prediction-market-strategy prediction-market-limit limit-inline-pm': isPredictionMarket }"
  >
    <div class="abs-help-container">
      <InfoIcon :title="$t('strategy.strategy_limit.tooltip.ordinary_limit_price_exchange_order_limit_ex_description')" align="right" width="340px">
        <div class="tt-desc">
          <b>{{ $t('strategy.strategy_limit.text.core_logic') }}</b>{{ $t('strategy.strategy_limit.text.directly_place_order_exchange_according_limit_price_set_optionally_wait_price_triggered_placing_order') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_limit.text.trigger_mechanism') }}</b>
          <br />{{ $t('strategy.strategy_limit.text.fill_price_trigger_order_placed_only_conditions_met') }} <br />{{ $t('strategy.strategy_limit.text.left_blank_order_placed_immediately_submission') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_limit.text.order_type') }}</b>
          <br />{{ $t('strategy.strategy_limit.text.gtc_resident_until_transaction_cancellation') }} <br />{{ $t('strategy.strategy_limit.text.ioc_slash_fok_immediate_matching_according_exchange_s_time_limit_rules') }} <br />{{ $t('strategy.strategy_limit.text.post_only_pending_orders_allowed_immediate_execution_not_allowed_rejection_result_failure') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_limit.text.price_input') }}</b>
          <br />{{ $t('strategy.strategy_limit.text.exchange_pending_order_price_background_display_real_time_price_value_entered_trading_pair_pressing') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_limit.text.status_description') }}</b>
          <br />{{ $t('strategy.strategy_limit.text.progress_displayed_pending_order_completed') }} <br />{{ $t('strategy.strategy_limit.text.full_deal_completed_partial_deal_closed_partially_completed') }}
        </div>
      </InfoIcon>
    </div>

    <!-- Row 1 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <template v-if="isPredictionMarket">
          <div class="split-labels-row limit-position-direction-labels">
            <label class="flex-1">{{ $t('ui.app.text.prediction_markets_direction_label') }}</label>
            <label class="flex-1">{{ $t('ui.app.text.prediction_markets_outcome_label') }}</label>
          </div>
          <div class="split-inputs-row">
            <div class="segmented-control pm-direction-control flex-1" :class="lockClass('futuresSide')">
              <input
                autocomplete="off"
                type="radio"
                id="limit_pm_buy"
                value="BUY"
                :checked="futuresSide === 'BUY'"
                @change="limitHandlePmSideChange('BUY')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="limit_pm_buy">{{ $t('ui.app.text.prediction_markets_side_buy') }}</label>
              <input
                autocomplete="off"
                type="radio"
                id="limit_pm_sell"
                value="SELL"
                :checked="futuresSide === 'SELL'"
                @change="limitHandlePmSideChange('SELL')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="limit_pm_sell">{{ $t('ui.app.text.prediction_markets_side_sell') }}</label>
            </div>
            <div class="segmented-control pm-outcome-control flex-1 disabled-mode">
              <input autocomplete="off" type="radio" id="limit_pm_outcome_yes" value="YES" :checked="limitPmForm.outcomeSide === 'YES'" disabled />
              <label for="limit_pm_outcome_yes">{{ limitPmOutcomeLabels.left }}</label>
              <input autocomplete="off" type="radio" id="limit_pm_outcome_no" value="NO" :checked="limitPmForm.outcomeSide === 'NO'" disabled />
              <label for="limit_pm_outcome_no">{{ limitPmOutcomeLabels.right }}</label>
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
              id="fBuy"
              value="BUY"
              :checked="futuresSide === 'BUY'"
              @change="update('futuresSide', 'BUY')"
              :disabled="isLocked('futuresSide')"
            />
            <label for="fBuy">{{ $t('strategy.strategy_limit.text.buy') }}</label>
            <input autocomplete="off"
              type="radio"
              id="fSell"
              value="SELL"
              :checked="futuresSide === 'SELL'"
              @change="update('futuresSide', 'SELL')"
              :disabled="isLocked('futuresSide')"
            />
            <label for="fSell">{{ $t('strategy.strategy_limit.text.sell') }}</label>
          </div>
        </template>
        <template v-else>
          <div class="split-labels-row limit-position-direction-labels">
            <label class="flex-1">{{ $t('strategy.strategy_limit.text.position') }}</label>
            <label class="flex-1">{{ $t('strategy.strategy_limit.text.direction') }}</label>
          </div>
          <div class="split-inputs-row">
            <div class="segmented-control flex-1" :class="lockClass('futuresAction')">
              <input autocomplete="off"
                type="radio"
                id="fOpen"
                value="OPEN"
                :checked="futuresAction === 'OPEN'"
                @change="handleFuturesActionChange('OPEN')"
                :disabled="isLocked('futuresAction')"
              />
              <label for="fOpen">{{ $t('strategy.strategy_limit.text.open_a_position') }}</label>
              <input autocomplete="off"
                type="radio"
                id="fClose"
                value="CLOSE"
                :checked="futuresAction === 'CLOSE'"
                @change="handleFuturesActionChange('CLOSE')"
                :disabled="isLocked('futuresAction')"
              />
              <label for="fClose">{{ $t('strategy.strategy_limit.text.close_position') }}</label>
            </div>

            <div class="segmented-control flex-1" :class="lockClass('futuresSide')">
              <input autocomplete="off"
                type="radio"
                id="fBuy"
                value="BUY"
                :checked="futuresSide === 'BUY'"
                @change="update('futuresSide', 'BUY')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="fBuy">
                <span class="order-entry-side-text is-stacked">{{
                  futuresAction === 'OPEN'
                    ? $t('strategy.strategy_limit.text.open_long')
                    : $t('strategy.strategy_limit.text.empty')
                }}</span>
              </label>
              <input autocomplete="off"
                type="radio"
                id="fSell"
                value="SELL"
                :checked="futuresSide === 'SELL'"
                @change="update('futuresSide', 'SELL')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="fSell">
                <span class="order-entry-side-text is-stacked">{{
                  futuresAction === 'OPEN'
                    ? $t('strategy.strategy_limit.text.open_short')
                    : $t('strategy.strategy_limit.text.pinduo')
                }}</span>
              </label>
            </div>
          </div>
        </template>
      </div>

      <div class="form-item-group">
        <label class="limit-row1-trigger-label">{{
          $t('strategy.strategy_limit.text.price_trigger_optional')
        }}</label>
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
            v-if="isPredictionMarket"
            class="input-wrapper compact-wrapper smart-input-wrapper callback-wrapper pm-trigger-input-wrapper"
            :class="lockClass('triggerPrice')"
          >
            <input
              autocomplete="off"
              type="text"
              inputmode="decimal"
              :value="limitPmForm.triggerPrice"
              @input="limitHandlePmTriggerPriceInput"
              @blur="limitNormalizePmTriggerPriceBlur"
              :placeholder="$t('strategy.strategy_limit.placeholder.default_is_immediate')"
              class="no-border real-input padding-left"
              :disabled="isLocked('triggerPrice')"
              :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
            />
            <span class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
          </div>
          <button
            v-if="isPredictionMarket"
            type="button"
            class="toggle-button pm-trigger-price-type-btn"
            :class="lockClass('pmTriggerPriceType')"
            :disabled="isLocked('pmTriggerPriceType')"
            :aria-label="$t('strategy.strategy_alert.text.price_type')"
            @click="limitTogglePmTriggerPriceType"
          >
            {{ limitPmTriggerPriceTypeLabel }}
          </button>
          <div v-else class="input-wrapper compact-wrapper" :class="lockClass('triggerPrice')">
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="triggerPrice"
              @input="update('triggerPrice', $event.target.value)"
              :placeholder="$t('strategy.strategy_limit.placeholder.default_is_immediate')"
              class="no-border"
              :disabled="isLocked('triggerPrice')"
              :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
            />
          </div>
        </div>
      </div>
    </div>

    <!-- Row 2 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <PredictionMarketIdentifierPicker class="order-entry-aligned-picker"
          v-if="isPredictionMarket"
          :key="limitPmIdentifierPickerResetKey"
          v-model="limitPmForm.eventIdentifier"
          :heading-text="limitPmIdentifierHeadingText"
          :placeholder="limitPmIdentifierPlaceholder"
          :confirmed-option="limitPmSelectedOption"
          :selected-account="selectedAccount"
          :disabled="isLocked('eventIdentifier')"
          @parsed="limitHandlePmIdentifierParsed"
          @selected="limitHandlePmIdentifierSelected"
          @cleared="limitHandlePmIdentifierCleared"
          @parse-error="(message) => alert(String(message || ''))"
        >
          <template #label-actions>
            <RefreshBtn
              inline
              @click="limitRefreshPmRuntime"
              :loading="limitPmPriceLoading"
              :title="$t('strategy.strategy_limit.tooltip.refresh_position_price')"
            />
            <InfoIcon width="264px" align="right">
              <div class="tt-desc" style="white-space: pre-line;">
                {{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}
              </div>
            </InfoIcon>
          </template>
        </PredictionMarketIdentifierPicker>
        <div v-else class="label-row limit-row2-left-label-row">
          <label>{{ $t('strategy.strategy_limit.text.trading_pair') }}</label>
          <RefreshBtn @click="emit('refreshPosition')" :title="$t('strategy.strategy_limit.tooltip.refresh_position_price')" />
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
          @enter="limitHandleEnterKey"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>

      <div class="form-item-group">
        <div class="order-mode-label-row">
          <label class="limit-row2-right-label">{{ $t('strategy.strategy_limit.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton :show="!isPredictionMarket && orderMode === 'BY_BASE' && (marketType === 'FUTURES' ? futuresAction !== 'CLOSE' : futuresSide === 'BUY')" />
        </div>
        <div class="segmented-control" :class="lockClass('orderMode')">
          <input autocomplete="off"
            type="radio"
            id="om_quote"
            value="BY_QUOTE"
            :checked="orderMode === 'BY_QUOTE'"
            @change="update('orderMode', 'BY_QUOTE')"
            :disabled="isLocked('orderMode')"
          />
          <label for="om_quote">{{ $t('strategy.strategy_limit.text.by_amount_u') }}</label>
          <input autocomplete="off"
            type="radio"
            id="om_base"
            value="BY_BASE"
            :checked="orderMode === 'BY_BASE'"
            @change="update('orderMode', 'BY_BASE')"
            :disabled="isLocked('orderMode')"
          />
          <label for="om_base">{{
            isPredictionMarket
              ? $t('ui.app.text.prediction_markets_order_mode_by_shares')
              : $t('strategy.strategy_limit.text.by_currency_amount')
          }}</label>
        </div>
      </div>
    </div>

    <!-- Row 3 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="split-labels-row">
          <label :class="isPredictionMarket ? 'flex-1' : 'flex-2'">{{
            isPredictionMarket
              ? $t('ui.app.text.prediction_markets_limit_price_label')
              : $t('strategy.strategy_limit.text.exchange_pending_order_price')
          }}</label>
          <label class="flex-1">{{
            isPredictionMarket
              ? $t('ui.app.text.prediction_markets_validity_label')
              : $t('strategy.strategy_limit.text.effective_time')
          }}</label>
        </div>
        <div class="split-inputs-row">
          <div :class="['sub-item-col', isPredictionMarket ? 'pm-price-col' : 'flex-2']">
            <div v-if="isPredictionMarket && !isLimitPmMarketOrder"
              class="input-wrapper smart-input-wrapper callback-wrapper pm-price-input-wrapper"
              :class="lockClass('limitPrice')"
            >
              <input
                v-if="limitPmGhostPriceText"
                autocomplete="off"
                type="text"
                class="no-border ghost-input pm-price-ghost-input"
                :value="limitPmGhostPriceText"
                disabled
              />
              <input
                autocomplete="off"
                type="text"
                inputmode="decimal"
                :value="limitPmForm.limitPrice"
                @input="limitHandlePmPriceInput"
                @blur="limitNormalizePmPriceBlur"
                @keydown.enter="limitHandleEnterKey"
                @keydown.tab.prevent="limitHandlePmPriceTab"
                class="no-border real-input padding-left"
                :placeholder="limitPmPricePlaceholder"
                :disabled="isLocked('limitPrice')"
                :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
              />
              <span class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
              <div class="joined-btns-col">
                <button
                  class="jb-btn-v plus"
                  type="button"
                  @click="limitAdjustPmLimitPrice(1)"
                  :disabled="isLocked('limitPrice')"
                >
                  +
                </button>
                <button
                  class="jb-btn-v minus"
                  type="button"
                  @click="limitAdjustPmLimitPrice(-1)"
                  :disabled="isLocked('limitPrice')"
                >
                  -
                </button>
              </div>
            </div>
            <div v-else-if="!isPredictionMarket && !isLimitMarketOrder"
              class="input-wrapper smart-input-wrapper callback-wrapper"
              :class="lockClass('limitPrice')"
            >
              <input autocomplete="off"
                type="text"
                class="no-border ghost-input price-ghost-input"
                :value="limitGhostPriceText"
                disabled
              />
              <input autocomplete="off"
                v-number-input
                min="0"
                type="number"
                :value="limitPrice"
                @input="limitHandlePriceInput"
                @keydown.enter="limitHandleEnterKey"
                @keydown.tab="limitHandlePriceTab"
                class="no-border real-input padding-left"
                :placeholder="
                  limitLivePriceText
                    ? ''
                    : $t('strategy.strategy_limit.text.please_enter_price')
                "
                :disabled="isLocked('limitPrice')"
                :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
              />
              <div class="joined-btns-col">
                <button
                  class="jb-btn-v plus"
                  @click="limitAdjustPriceByRatio(0.0001)"
                  :disabled="isLocked('limitPrice')"
                >
                  +
                </button>
                <button
                  class="jb-btn-v minus"
                  @click="limitAdjustPriceByRatio(-0.0001)"
                  :disabled="isLocked('limitPrice')"
                >
                  -
                </button>
              </div>
            </div>
            <div
              v-else
              class="input-wrapper disabled"
            >
              <input
                autocomplete="off"
                type="text"
                class="no-border"
                value="--"
                disabled
                style="text-align: center"
              />
            </div>
          </div>
          <div
            :class="[
              'sub-item-col flex-1',
              lockClass('timeInForce'),
              {
                'pm-validity-col': isPredictionMarket,
                'disabled-mode': isPredictionMarket ? isLimitPmMarketOrder : isTimeInForceLocked,
              },
            ]"
          >
            <CustomSelect
              v-if="isPredictionMarket"
              :model-value="limitPmEffectiveValidityOption"
              :options="limitValidityOptions"
              :disabled="isLimitPmMarketOrder"
              :storageKey="isLimitPmMarketOrder ? '' : 'pm_limit_validity_default'"
              @update:modelValue="limitPmForm.validityType = $event"
            />
            <CustomSelect
              v-else
              v-model="timeInForce"
              :options="visibleTimeInForceOptions"
              :disabled="isTimeInForceLocked"
              :storageKey="isLimitMarketOrder ? '' : 'limit_in_ex_tif_default'"
            />
          </div>
        </div>
      </div>

      <div class="form-item-group">
        <div class="label-row">
          <label class="limit-row3-amount-label">{{
            isPredictionMarket
              ? limitPmOrderAmountLabel
              : orderMode === 'BY_QUOTE'
                ? $t('strategy.strategy_limit.text.order_amount_u')
                : $t('strategy.strategy_limit.text.amount_currency_placed')
          }}</label>
          <SpotSellAccountHint :exchange-id="selectedAccount" :market-type="marketType" :side="futuresSide" :order-mode="orderMode" />
        </div>
        <div class="input-wrapper" :class="[lockClass('amount'), { 'suffix-input': isPredictionMarket ? limitPmShowAmountMaxTools : showMaxBtn, 'pm-amount-input-wrapper': isPredictionMarket && limitPmShowAmountMaxTools }]">
          <OkxMarginModeButton />
          <input autocomplete="off"
            v-number-input
            type="number"
            :step="isPredictionMarket ? limitPmAmountInputStep : undefined"
            min="0"
            :value="amount"
            @input="update('amount', $event.target.value)"
            @keydown.tab="limitHandleAmountTabKey"
            :placeholder="
              isPredictionMarket
                ? limitPmOrderAmountPlaceholder
                : amountPlaceholder ??
                  (isFetchingPos && (!maxPosition || maxPosition == 0)
                    ? '...'
                    : showMaxBtn
                      ? maxPosition
                      : '0.00')
            "
            class="no-border"
            :disabled="isLocked('amount')"
            :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
          />
          <span v-if="!isPredictionMarket && showMaxBtn && !isLocked('amount')" class="max-btn" @click="emit('fillMax')"
            >MAX</span
          >
          <span v-if="isPredictionMarket && limitPmShowAmountMaxTools && !isLocked('amount')" class="max-btn" @click="limitFillPmMaxShares"
            >MAX</span
          >
          <GetPositionDataButton
            v-if="mode !== 'EMBEDDED' && !isPredictionMarket && showSlider && !isLocked('amount')"
            :account-id="selectedAccount"
            :market-type="marketType"
          />
        </div>
      </div>
    </div>

    <!-- Row 4 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <template v-if="isPredictionMarket && limitPmEffectiveValidityType === 'GTD'">
          <div class="dual-input-container scheduled-time-container order-entry-aligned-fields" data-date-time-parts-input>
            <div class="sub-group scheduled-sub order-entry-field">
              <label>{{ $t('strategy.strategy_alert.text.year') }}</label>
              <div class="input-wrapper small-input" @click="limitFocusScheduledInputAtEnd">
                <input
                  :value="scheduledYear"
                  autocomplete="off"
                  class="no-border"
                  data-date-time-part="year"
                  inputmode="numeric"
                  type="text"
                  :placeholder="limitScheduledNowPlaceholders.year"
                  @beforeinput="preventNonDigitDateTimePartInput"
                  @input="limitHandleScheduledPartInput.year"
                  @keydown.left.exact="handleDateTimeInputPartArrowNavigation($event, 'year')"
                  @keydown.right.exact="handleDateTimeInputPartArrowNavigation($event, 'year')"
                  @keydown.backspace.exact="
                    handleDateTimeInputPartBackspaceNavigation($event, 'year')
                  "
                  @keydown.tab.exact="limitFillScheduledByTab('year')"
                />
              </div>
            </div>
            <div class="sub-group scheduled-sub order-entry-field">
              <label>{{ $t('strategy.strategy_alert.text.moon') }}</label>
              <div class="input-wrapper small-input" @click="limitFocusScheduledInputAtEnd">
                <input
                  :value="scheduledMonth"
                  autocomplete="off"
                  class="no-border"
                  data-date-time-part="month"
                  inputmode="numeric"
                  type="text"
                  :placeholder="limitScheduledNowPlaceholders.month"
                  @beforeinput="preventNonDigitDateTimePartInput"
                  @input="limitHandleScheduledPartInput.month"
                  @keydown.left.exact="handleDateTimeInputPartArrowNavigation($event, 'month')"
                  @keydown.right.exact="handleDateTimeInputPartArrowNavigation($event, 'month')"
                  @keydown.backspace.exact="
                    handleDateTimeInputPartBackspaceNavigation($event, 'month')
                  "
                  @keydown.tab.exact="limitFillScheduledByTab('month')"
                />
              </div>
            </div>
            <div class="sub-group scheduled-sub order-entry-field">
              <label>{{ $t('strategy.strategy_alert.text.day') }}</label>
              <div class="input-wrapper small-input" @click="limitFocusScheduledInputAtEnd">
                <input
                  :value="scheduledDay"
                  autocomplete="off"
                  class="no-border"
                  data-date-time-part="day"
                  inputmode="numeric"
                  type="text"
                  :placeholder="limitScheduledNowPlaceholders.day"
                  @beforeinput="preventNonDigitDateTimePartInput"
                  @input="limitHandleScheduledPartInput.day"
                  @keydown.left.exact="handleDateTimeInputPartArrowNavigation($event, 'day')"
                  @keydown.right.exact="handleDateTimeInputPartArrowNavigation($event, 'day')"
                  @keydown.backspace.exact="
                    handleDateTimeInputPartBackspaceNavigation($event, 'day')
                  "
                  @keydown.tab.exact="limitFillScheduledByTab('day')"
                />
              </div>
            </div>
            <div class="sub-group scheduled-sub order-entry-field">
              <label>{{ $t('strategy.strategy_alert.text.hour_2') }}</label>
              <div class="input-wrapper small-input" @click="limitFocusScheduledInputAtEnd">
                <input
                  :value="scheduledHour"
                  autocomplete="off"
                  class="no-border"
                  data-date-time-part="hour"
                  inputmode="numeric"
                  type="text"
                  :placeholder="limitScheduledNowPlaceholders.hour"
                  @beforeinput="preventNonDigitDateTimePartInput"
                  @input="limitHandleScheduledPartInput.hour"
                  @keydown.left.exact="handleDateTimeInputPartArrowNavigation($event, 'hour')"
                  @keydown.right.exact="handleDateTimeInputPartArrowNavigation($event, 'hour')"
                  @keydown.backspace.exact="
                    handleDateTimeInputPartBackspaceNavigation($event, 'hour')
                  "
                  @keydown.tab.exact="limitFillScheduledByTab('hour')"
                />
              </div>
            </div>
            <div class="sub-group scheduled-sub order-entry-field">
              <label>{{ $t('strategy.strategy_alert.text.point') }}</label>
              <div class="input-wrapper small-input" @click="limitFocusScheduledInputAtEnd">
                <input
                  :value="scheduledMinute"
                  autocomplete="off"
                  class="no-border"
                  data-date-time-part="minute"
                  inputmode="numeric"
                  type="text"
                  :placeholder="limitScheduledNowPlaceholders.minute"
                  @beforeinput="preventNonDigitDateTimePartInput"
                  @input="limitHandleScheduledPartInput.minute"
                  @keydown.left.exact="handleDateTimeInputPartArrowNavigation($event, 'minute')"
                  @keydown.right.exact="handleDateTimeInputPartArrowNavigation($event, 'minute')"
                  @keydown.backspace.exact="
                    handleDateTimeInputPartBackspaceNavigation($event, 'minute')
                  "
                  @keydown.tab.exact="limitFillScheduledByTab('minute')"
                />
              </div>
            </div>
          </div>
        </template>
        <template v-else-if="isPredictionMarket && isLimitPmMarketOrder">
          <label>{{ $t('strategy.strategy_limit.text.slippage_tolerance') }}</label>
          <div class="split-inputs-row pm-market-slippage-row">
            <button
              class="toggle-button flex-1 pm-market-slippage-type-btn"
              :class="lockClass('marketSlippageType')"
              @click="limitToggleMarketSlippageType"
              :disabled="isLocked('marketSlippageType')"
            >
              {{
                marketSlippageType === 'DISTANCE'
                  ? $t('strategy.strategy_limit.text.price_distance')
                  : marketSlippageType === 'RATIO'
                    ? $t('strategy.strategy_limit.text.proportion')
                    : $t('strategy.strategy_limit.text.none')
              }}
            </button>
            <div
              class="input-wrapper flex-1 pm-market-slippage-input-wrapper"
              :class="[
                lockClass('marketSlippageValue'),
                {
                  disabled: marketSlippageType === 'NONE',
                  'suffix-input': marketSlippageType !== 'NONE',
                  'is-none': marketSlippageType === 'NONE',
                },
              ]"
            >
              <input
                autocomplete="off"
                v-number-input
                :type="limitIsPmMarketSlippageDistance ? 'text' : 'number'"
                :inputmode="limitIsPmMarketSlippageDistance ? 'decimal' : undefined"
                :min="limitIsPmMarketSlippageDistance ? undefined : '0'"
                step="any"
                :value="marketSlippageType === 'NONE' ? '' : marketSlippageValue"
                @input="limitHandleMarketSlippageInput"
                @blur="limitNormalizeMarketSlippageBlur"
                class="no-border"
                :disabled="isLocked('marketSlippageValue') || marketSlippageType === 'NONE'"
                :placeholder="marketSlippageType === 'NONE' ? '--' : ''"
              />
              <span v-if="marketSlippageType !== 'NONE'" class="suffix pm-market-slippage-suffix">{{
                limitPmMarketSlippageUnitText
              }}</span>
            </div>
          </div>
        </template>
        <template v-else-if="isLimitMarketOrder">
          <label>{{ $t('strategy.strategy_limit.text.slippage_tolerance') }}</label>
          <div class="split-inputs-row limit-market-slippage-row">
            <button
              class="toggle-button flex-1 limit-market-slippage-type-btn"
              :class="lockClass('marketSlippageType')"
              @click="limitToggleMarketSlippageType"
              :disabled="isLocked('marketSlippageType')"
            >
              {{
                marketSlippageType === 'DISTANCE'
                  ? $t('strategy.strategy_limit.text.price_distance')
                  : marketSlippageType === 'RATIO'
                    ? $t('strategy.strategy_limit.text.proportion')
                    : $t('strategy.strategy_limit.text.none')
              }}
            </button>
            <div
              class="input-wrapper flex-1 suffix-input"
              :class="[
                lockClass('marketSlippageValue'),
                { disabled: marketSlippageType === 'NONE' },
              ]"
            >
              <input
                autocomplete="off"
                v-number-input
                type="number"
                min="0"
                step="any"
                :value="marketSlippageType === 'NONE' ? '' : marketSlippageValue"
                @input="limitHandleMarketSlippageInput"
                class="no-border"
                :disabled="isLocked('marketSlippageValue') || marketSlippageType === 'NONE'"
                :placeholder="marketSlippageType === 'NONE' ? '--' : ''"
                :style="marketSlippageType === 'NONE' ? 'text-align: center' : ''"
              />
              <span v-if="marketSlippageType !== 'NONE'" class="suffix">{{
                marketSlippageType === 'DISTANCE' ? 'USD' : '%'
              }}</span>
            </div>
          </div>
        </template>
        <template v-else>
          <label>{{ $t('strategy.strategy_limit.text.market_type') }}</label>
          <div class="segmented-control market-type-control" :class="lockClass('marketType')">
            <input autocomplete="off" type="radio" id="li_mt_futures" value="FUTURES" :checked="marketType === 'FUTURES'" @change="update('marketType', 'FUTURES')" :disabled="isLocked('marketType')" />
            <label for="li_mt_futures">{{ $t('strategy.strategy_limit.text.futures') }}</label>
            <input autocomplete="off" type="radio" id="li_mt_spot" value="SPOT" :checked="marketType === 'SPOT'" @change="update('marketType', 'SPOT')" :disabled="isLocked('marketType')" />
            <label for="li_mt_spot">{{ $t('strategy.strategy_limit.text.spot_goods') }}</label>
            <template v-if="predictionMarketEnabled">
              <input autocomplete="off" type="radio" id="li_mt_pm" value="PM" :checked="marketType === 'PM'" @change="update('marketType', 'PM')" :disabled="isLocked('marketType')" />
              <label for="li_mt_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
            </template>
          </div>
        </template>
      </div>

      <div class="form-item-group">
        <div class="top-row-dynamic">
          <div v-if="isPredictionMarket && limitPmShowAmountMaxTools" class="slider-row-full pm-slider-row-full">
            <AmountSlider
              v-if="!isLocked('amount')"
              v-model="limitPmAmountSliderValue"
              @change="limitHandlePmAmountSliderChange"
              :snap-nodes="PM_AMOUNT_SLIDER_NODES"
            />
          </div>
          <div v-else-if="!isPredictionMarket && showSlider" class="slider-row-full">
            <AmountSlider
              v-if="!isLocked('amount')"
              v-model="limitSliderValue"
              @change="limitHandleSliderChange"
              :snap-nodes="CHASE_NODES"
            />
          </div>
          <div v-else class="split-labels-row down-aligned" style="width: 100%">
            <label class="flex-2">{{ $t('strategy.strategy_limit.text.convert_market_order') }}</label>
            <label class="flex-3">&nbsp;</label>
          </div>
        </div>
        <div class="split-inputs-row">
          <div class="sub-item-col flex-2">
            <button
              class="smart-btn smart-btn-unified post-only-btn"
              :class="[
                { active: normalizeLimitExecutionMode(limitExecutionMode) === 'MARKET' },
                limitExecutionModeLockClass,
                { 'post-only-btn-soft-locked': isLimitExecutionModeSpecialLocked },
              ]"
              @click="limitToggleExecutionMode"
              :disabled="isLocked('limitExecutionMode')"
            >
              {{ limitExecutionModeButtonText }}
            </button>
          </div>
          <div class="sub-item-col flex-3 submit-col">
            <InstantOrderAction
              :available="instantAvailable"
              v-model="instantEnabled"
              :locked="isLocked('instant')"
              :lock-class="lockClass('instant')"
              :disabled="isSubmitting"
            >
              <GuardedActionButton
                :button-class="['action-btn', limitButtonClass]"
                :disabled="isSubmitting || effectiveHyperliquidSubmitBlocked || Boolean(limitSubmitBlockedReason)"
                :disabled-reason="limitSubmitBlockedReason"
                @click="limitHandleSubmit"
              >
                {{ submitBtnText }}
              </GuardedActionButton>
            </InstantOrderAction>
          </div>
        </div>
      </div>
    </div>

    <div v-if="isLimitMarketOrder || limitShouldShowPmExtraLeftRow" class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_limit.text.market_type') }}</label>
        <div class="segmented-control market-type-control" :class="lockClass('marketType')">
          <input autocomplete="off" type="radio" id="li_market_mt_futures" value="FUTURES" :checked="marketType === 'FUTURES'" @change="update('marketType', 'FUTURES')" :disabled="isLocked('marketType')" />
          <label for="li_market_mt_futures">{{ $t('strategy.strategy_limit.text.futures') }}</label>
          <input autocomplete="off" type="radio" id="li_market_mt_spot" value="SPOT" :checked="marketType === 'SPOT'" @change="update('marketType', 'SPOT')" :disabled="isLocked('marketType')" />
          <label for="li_market_mt_spot">{{ $t('strategy.strategy_limit.text.spot_goods') }}</label>
          <template v-if="predictionMarketEnabled">
            <input autocomplete="off" type="radio" id="li_market_mt_pm" value="PM" :checked="marketType === 'PM'" @change="update('marketType', 'PM')" :disabled="isLocked('marketType')" />
            <label for="li_market_mt_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
          </template>
        </div>
      </div>
      <div class="form-item-group"></div>
    </div>
  </div>
</template>

<style scoped>
.strategy-wrapper {
  display: flex;
  flex-direction: column;
  position: relative;
}

.form-row {
  gap: 20px;
  align-items: flex-end;
}

.form-item-group {
  position: relative;
}

.label-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
  height: 17px;
}

.compact-wrapper {
  height: 40px;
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

.sub-item-col {
  display: flex;
  min-width: 0;
}

.split-inputs-row.limit-market-slippage-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  column-gap: 8px;
  width: 100%;
  align-items: center;
}

.split-inputs-row.limit-market-slippage-row > .toggle-button,
.split-inputs-row.limit-market-slippage-row > .input-wrapper {
  width: 100%;
  min-width: 0;
}

.post-only-btn {
  width: 100%;
  justify-content: center;
  color: var(--text-secondary);
}
.post-only-btn.active {
  background-color: var(--bg-input);
}

.post-only-btn-lock-muted {
  color: var(--text-disabled) !important;
  font-weight: 400 !important;
}
.post-only-btn-soft-locked,
.post-only-btn-soft-locked:disabled {
  cursor: not-allowed !important;
}
.post-only-btn-soft-locked:hover,
.post-only-btn-soft-locked:disabled:hover {
  border-color: var(--border-color) !important;
  color: var(--text-secondary) !important;
}

.disabled-mode {
  opacity: 0.72;
}

.disabled-placeholder {
  width: 100%;
}

.price-ghost-input {
  left: 12px;
  width: calc(100% - 36px);
}

.top-row-dynamic {
  width: 100%;
  height: 21px;
  display: flex;
  align-items: center;
  margin-bottom: 0;
}

.slider-row-full {
  width: 100%;
  height: 17px;
  margin-bottom: 4px;
  display: flex;
  align-items: center;
}

.limit-position-direction-labels {
  margin-bottom: 4px;
  align-items: center;
  height: 17px;
}

.limit-position-direction-labels label {
  line-height: 17px;
}

.limit-row3-amount-label {
  margin-bottom: 6px;
}

.limit-row2-left-label-row {
  margin-bottom: 6px;
  height: 17px;
  align-items: center;
}

.limit-row2-right-label {
  margin-bottom: 6px;
}

.limit-row1-trigger-label {
  margin-bottom: 6px;
}

.scheduled-time-container.order-entry-aligned-fields {
  grid-template-columns: minmax(0, 3fr) repeat(4, minmax(0, 2fr));
}

.toggle-button {
  height: 40px;
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  color: var(--text-primary);
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  transition: all 0.2s;
  margin: 0;
}

.toggle-button:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.limit-market-slippage-type-btn {
  font-size: 12px;
}

.limit-inline-pm .pm-market-slippage-input-wrapper.is-none input {
  padding-right: 0;
  text-align: center;
}

.limit-inline-pm .pm-market-slippage-input-wrapper.is-none input::placeholder {
  text-align: center;
}
</style>

<style scoped src="@/components/strategies/predictionMarket/pm-strategy.css"></style>
<style scoped src="@/components/predictionMarkets/prediction-market.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
