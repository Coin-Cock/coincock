<!-- src/components/strategies/StrategyChase.vue -->
<script setup>
import SpotSellAccountHint from '@/components/shared/SpotSellAccountHint.vue'
import InstantOrderAction from '@/components/shared/InstantOrderAction.vue'
import { useInstantOrder } from '@/components/strategies/composables/useInstantOrder'
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { tGlobal } from '@/i18n'
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import GateNativeChaseStop from './chase/GateNativeChaseStop.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import { useHyperliquidTradePairSubmitBlocked } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { syncFuturesActionSideChange } from '@/components/strategies/composables/useFuturesActionSideSync'
import {
  applyPmIdentifierPreset,
  formatPmOptionalPriceText,
  getPmActivationPriceTypeLabel,
  getPmCentSymbol,
  isPredictionMarketMarketType,
  normalizePmActivationPriceType,
  normalizePmCentsBlurText,
  normalizePmCentsDistanceBlurText,
  normalizePmCentsDistanceInputText,
  normalizePmCentsInputText,
  usePredictionMarketIdentifierState,
  usePredictionMarketPositionShares,
} from '@/components/strategies/predictionMarket/pmShared'
import {
  alertSubmitBlockReason,
  isSubmitPositiveNumber,
  resolveFirstSubmitBlockReason,
} from '@/utils/submitValidation'
import {
  flushAllDeferredStorageWrites,
  scheduleDeferredStorageWrite,
} from '@/utils/deferredStorage'

const props = defineProps({
  marketType: String,
  spotSide: String,
  futuresAction: String,
  futuresSide: String,
  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  exchangeId: { type: String, default: '' },
  selectedAccount: { type: String, default: '' },
  orderMode: String,
  amount: [Number, String],
  showMaxBtn: Boolean,
  maxPosition: [Number, String],
  amountPlaceholder: { type: [Number, String], default: null },
  isFetchingPos: Boolean,
  chaseInterval: [Number, String],
  isSubmitting: Boolean,
  submitBlockedReason: { type: String, default: '' },
  triggerPrice: [Number, String],
  triggerCondition: String,
  pmTriggerPriceType: { type: String, default: 'LAST' },
  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  lockedFields: { type: Array, default: () => [] },
  executionMode: { type: String, default: 'LIMIT_CHASE' },
  executionVenue: { type: String, default: 'LOCAL' },
  //  追逐/滑点控制 (独立缓存，但通过 Props 与父组件交互)
  chaseStopType: { type: String, default: 'NONE' },
  chaseStopValue: [Number, String],
  gateNativeStopType: { type: String, default: 'DISTANCE' },
  gateNativeStopValue: [Number, String],
  okxNativeChaseObject: { type: String, default: 'BBO_PRICE' },
  okxNativeChaseType: { type: String, default: 'DISTANCE' },
  okxNativeChaseValue: [Number, String],
})

const emit = defineEmits([
  'update:marketType',
  'update:spotSide',
  'update:futuresAction',
  'update:futuresSide',
  'update:symbol',
  'update:quoteCurrency',
  'update:orderMode',
  'update:amount',
  'update:chaseInterval',
  'update:triggerPrice',
  'update:pmTriggerPriceType',
  'update:executionMode',
  'update:executionVenue',
  'toggleTriggerCondition',
  'handleTabComplete',
  'toggleQuote',
  'handleAmountTab',
  'fillMax',
  'submitTask',
  'refreshPosition',
  'update:chaseStopType',
  'update:chaseStopValue',
  'update:gateNativeStopType',
  'update:gateNativeStopValue',
  'update:okxNativeChaseObject',
  'update:okxNativeChaseType',
  'update:okxNativeChaseValue',
])

const update = (key, val) => emit(`update:${key}`, val)
const chasePresetHasAny = (keys = []) => {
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
const pmForm = ref({
  eventIdentifier: '',
  identifierMode: 'URL',
  outcomeSide: '',
  triggerPrice: '',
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
  debugLabel: 'PM-CHASE',
})

const chaseRefreshPmPositionShares = () => {
  void loadPmPositionShares({
    refresh: true,
    scene: POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH,
  })
}

const chaseNormalizeExecutionVenue = (rawVal) =>
  String(rawVal || '').trim().toUpperCase() === 'EXCHANGE' ? 'EXCHANGE' : 'LOCAL'

const chaseMapExecutionVenueToUi = (rawVal) =>
  chaseNormalizeExecutionVenue(rawVal) === 'EXCHANGE' ? 'EXCHANGE_NATIVE' : 'LOCAL_DISPATCH'

const chaseMapExecutionVenueToBackend = (rawVal) =>
  String(rawVal || '').trim().toUpperCase() === 'EXCHANGE_NATIVE' ? 'EXCHANGE' : 'LOCAL'

const CHASE_EXECUTION_VENUE_STORAGE_KEY = 'chase_mock_execution_venue'
const CHASE_OKX_NATIVE_OBJECT_STORAGE_KEY = 'chase_okx_native_target_object'
const CHASE_OKX_NATIVE_TYPE_STORAGE_KEY = 'chase_okx_native_target_type_default'
const CHASE_PM_BBO_OBJECT_STORAGE_KEY = 'chase_pm_bbo_target_object'
const CHASE_PM_BBO_TYPE_STORAGE_KEY = 'chase_pm_bbo_target_type_default'
const chaseGetSavedExecutionVenueDefault = () => {
  const savedRaw = String(localStorage.getItem(CHASE_EXECUTION_VENUE_STORAGE_KEY) || '')
    .trim()
    .toUpperCase()
  return savedRaw === 'EXCHANGE_NATIVE' ? 'EXCHANGE_NATIVE' : 'LOCAL_DISPATCH'
}
const chaseNormalizeOkxNativeObject = (rawVal) =>
  String(rawVal || '').trim().toUpperCase() === 'BBO_DISTANCE' ? 'BBO_DISTANCE' : 'BBO_PRICE'
const chaseNormalizeOkxNativeType = (rawVal) =>
  String(rawVal || '').trim().toUpperCase() === 'RATIO' ? 'RATIO' : 'DISTANCE'
const chaseNativeObjectStorageKey = computed(() =>
  isPredictionMarket.value ? CHASE_PM_BBO_OBJECT_STORAGE_KEY
    : chaseIsGateNative.value ? 'chase_gate_native_target_object' : CHASE_OKX_NATIVE_OBJECT_STORAGE_KEY,
)
const chaseNativeTypeStorageKey = computed(() =>
  isPredictionMarket.value ? CHASE_PM_BBO_TYPE_STORAGE_KEY
    : chaseIsGateNative.value ? 'chase_gate_native_target_type' : CHASE_OKX_NATIVE_TYPE_STORAGE_KEY,
)

//  本地缓存状态
const chaseCachedDistance = ref('')
const chaseCachedRatio = ref('')
const chaseLocalIntervalCache = ref('1')
const chaseOkxNativeValueInputRef = ref(null)
const chaseExecutionVenueMock = ref(chaseMapExecutionVenueToUi(props.executionVenue))
const chaseExecutionVenueBeforeMarket = ref('')
const CHASE_INTERVAL_STORAGE_KEY = 'chase_local_dispatch_interval'
const chaseUseIntervalCache = computed(() => true)

const chaseSanitizeIntervalInput = (rawVal) => {
  const text = String(rawVal ?? '').replace(/[^\d.]/g, '')
  if (text === '') return ''
  const firstDotIndex = text.indexOf('.')
  if (firstDotIndex === -1) return text
  const integerPart = text.slice(0, firstDotIndex)
  const decimalPart = text.slice(firstDotIndex + 1).replace(/\./g, '')
  return `${integerPart}.${decimalPart}`
}

const chaseCanPersistLocalInterval = (rawVal) => {
  const text = String(rawVal ?? '')
  if (text === '' || text === '.' || text.endsWith('.')) return false
  const num = Number(text)
  return Number.isFinite(num) && num > 0
}

const chaseNormalizeInterval = (rawVal, allowEmpty = false) => {
  const text = chaseSanitizeIntervalInput(rawVal).trim()
  if (text === '.') return allowEmpty ? '' : '1'
  if (text === '') return allowEmpty ? '' : '1'
  if (text.endsWith('.')) {
    const finalizedText = text.slice(0, -1)
    if (finalizedText === '') return allowEmpty ? '' : '1'
    const finalizedNum = Number(finalizedText)
    return Number.isFinite(finalizedNum) && finalizedNum > 0 ? finalizedText : allowEmpty ? '' : '1'
  }
  const num = Number(text)
  if (!Number.isFinite(num) || num <= 0) return allowEmpty ? '' : '1'
  return text
}

const chasePersistLocalIntervalCache = (val) => {
  if (!chaseUseIntervalCache.value) return
  scheduleDeferredStorageWrite(CHASE_INTERVAL_STORAGE_KEY, val)
}

const chaseBlockIntervalInvalidKeys = (event) => {
  if (['e', 'E', '+', '-'].includes(event.key)) {
    event.preventDefault()
  }
}

const chaseHandleIntervalInput = (event) => {
  if (chaseShouldLockInterval.value) return
  const raw = event?.target?.value
  const sanitized = chaseSanitizeIntervalInput(raw)
  if (event?.target && event.target.value !== sanitized) event.target.value = sanitized
  update('chaseInterval', sanitized)
  if (chaseCanPersistLocalInterval(sanitized)) {
    chaseLocalIntervalCache.value = sanitized
    chasePersistLocalIntervalCache(sanitized)
  }
}

const chaseFinalizeIntervalInput = () => {
  if (chaseShouldLockInterval.value) return
  const normalized = chaseNormalizeInterval(props.chaseInterval, false)
  if (String(props.chaseInterval ?? '') !== normalized) {
    update('chaseInterval', normalized)
  }
  chaseLocalIntervalCache.value = normalized
  chasePersistLocalIntervalCache(normalized)
}

const chaseNormalizedExchangeId = computed(() =>
  String(props.exchangeId || '')
    .trim()
    .toLowerCase(),
)
const chaseMustUseLocalVenue = computed(() => props.marketType === 'SPOT' || isPredictionMarket.value)
const chaseCanChooseExecutionVenue = computed(() =>
  ['okx', 'gateio', 'gate'].includes(chaseNormalizedExchangeId.value) && props.marketType === 'FUTURES',
)
const chaseIsMarketMode = computed(
  () => String(props.executionMode || '').trim().toUpperCase() === 'MARKET',
)
const chaseIsExchangeNativeVenue = computed(() => chaseExecutionVenueMock.value === 'EXCHANGE_NATIVE')
const chaseIsGateNative = computed(() =>
  ['gateio', 'gate'].includes(chaseNormalizedExchangeId.value) &&
  props.marketType === 'FUTURES' && chaseIsExchangeNativeVenue.value && !chaseIsMarketMode.value,
)
const chaseNativeField = (suffix) => `${chaseIsGateNative.value ? 'gate' : 'okx'}NativeChase${suffix}`
const chaseShouldLockInterval = computed(
  () => chaseIsExchangeNativeVenue.value || chaseIsMarketMode.value,
)
const chaseUseOkxNativeTargetControls = computed(
  () => chaseCanChooseExecutionVenue.value && chaseIsExchangeNativeVenue.value,
)
const chaseShowBboTargetControls = computed(
  () => isPredictionMarket.value && !chaseIsMarketMode.value,
)
const chaseUseRightTargetControls = computed(
  () => chaseUseOkxNativeTargetControls.value || chaseShowBboTargetControls.value,
)
const chaseExecutionVenueOptions = computed(() => {
  const localOption = {
    value: 'LOCAL_DISPATCH',
    label: tGlobal('strategy.strategy_chase.text.local_dispatch'),
  }
  const exchangeOption = {
    value: 'EXCHANGE_NATIVE',
    label: tGlobal('strategy.strategy_chase.text.exchange_native'),
  }
  return chaseCanChooseExecutionVenue.value ? [localOption, exchangeOption] : [localOption]
})
watch(
  () => props.executionVenue,
  (newVal) => {
    if (chaseMustUseLocalVenue.value) {
      if (chaseExecutionVenueMock.value !== 'LOCAL_DISPATCH') {
        chaseExecutionVenueMock.value = 'LOCAL_DISPATCH'
      }
      if (chaseNormalizeExecutionVenue(newVal) !== 'LOCAL') {
        emit('update:executionVenue', 'LOCAL')
      }
      return
    }
    if (chaseIsMarketMode.value) {
      if (chaseExecutionVenueMock.value !== 'LOCAL_DISPATCH') {
        chaseExecutionVenueMock.value = 'LOCAL_DISPATCH'
      }
      if (chaseNormalizeExecutionVenue(newVal) !== 'LOCAL') {
        emit('update:executionVenue', 'LOCAL')
      }
      return
    }
    if (!chaseCanChooseExecutionVenue.value) {
      if (chaseExecutionVenueMock.value !== 'LOCAL_DISPATCH') {
        chaseExecutionVenueMock.value = 'LOCAL_DISPATCH'
      }
      if (chaseNormalizeExecutionVenue(newVal) !== 'LOCAL') {
        emit('update:executionVenue', 'LOCAL')
      }
      return
    }
    const mapped = chaseMapExecutionVenueToUi(newVal)
    if (chaseExecutionVenueMock.value !== mapped) {
      chaseExecutionVenueMock.value = mapped
    }
  },
  { immediate: true },
)
watch(
  chaseExecutionVenueMock,
  (newVal) => {
    if (chaseMustUseLocalVenue.value && newVal !== 'LOCAL_DISPATCH') {
      chaseExecutionVenueMock.value = 'LOCAL_DISPATCH'
      return
    }
    if (chaseIsMarketMode.value && newVal !== 'LOCAL_DISPATCH') {
      chaseExecutionVenueMock.value = 'LOCAL_DISPATCH'
      return
    }
    if (!chaseCanChooseExecutionVenue.value && newVal !== 'LOCAL_DISPATCH') {
      chaseExecutionVenueMock.value = 'LOCAL_DISPATCH'
      return
    }
    const mapped = chaseCanChooseExecutionVenue.value
      ? chaseMapExecutionVenueToBackend(newVal)
      : 'LOCAL'
    if (mapped !== chaseNormalizeExecutionVenue(props.executionVenue)) {
      emit('update:executionVenue', mapped)
    }
  },
  { immediate: true },
)
watch(
  [chaseCanChooseExecutionVenue, chaseMustUseLocalVenue],
  ([canChoose, mustUseLocalVenue]) => {
    if (mustUseLocalVenue) {
      if (chaseExecutionVenueMock.value !== 'LOCAL_DISPATCH') {
        chaseExecutionVenueMock.value = 'LOCAL_DISPATCH'
      }
      if (chaseNormalizeExecutionVenue(props.executionVenue) !== 'LOCAL') {
        emit('update:executionVenue', 'LOCAL')
      }
      return
    }
    if (chaseIsMarketMode.value) {
      if (chaseExecutionVenueMock.value !== 'LOCAL_DISPATCH') {
        chaseExecutionVenueMock.value = 'LOCAL_DISPATCH'
      }
      if (chaseNormalizeExecutionVenue(props.executionVenue) !== 'LOCAL') {
        emit('update:executionVenue', 'LOCAL')
      }
      return
    }
    if (!canChoose) {
      if (chaseExecutionVenueMock.value !== 'LOCAL_DISPATCH') {
        chaseExecutionVenueMock.value = 'LOCAL_DISPATCH'
      }
      if (chaseNormalizeExecutionVenue(props.executionVenue) !== 'LOCAL') {
        emit('update:executionVenue', 'LOCAL')
      }
      return
    }
    const savedDefault = chasePresetHasAny(['executionVenue'])
      ? chaseMapExecutionVenueToUi(props.executionVenue)
      : chaseGetSavedExecutionVenueDefault()
    if (chaseExecutionVenueMock.value !== savedDefault) {
      chaseExecutionVenueMock.value = savedDefault
    }
  },
  { immediate: true },
)
watch(
  chaseIsMarketMode,
  (isMarket, wasMarket) => {
    if (isMarket) {
      if (chaseCanChooseExecutionVenue.value && chaseExecutionVenueMock.value !== 'LOCAL_DISPATCH') {
        chaseExecutionVenueBeforeMarket.value = chaseExecutionVenueMock.value
      }
      if (chaseExecutionVenueMock.value !== 'LOCAL_DISPATCH') {
        chaseExecutionVenueMock.value = 'LOCAL_DISPATCH'
      }
      if (chaseNormalizeExecutionVenue(props.executionVenue) !== 'LOCAL') {
        emit('update:executionVenue', 'LOCAL')
      }
      return
    }
    if (wasMarket && chaseCanChooseExecutionVenue.value) {
      const restoreVal =
        chaseExecutionVenueBeforeMarket.value || chaseGetSavedExecutionVenueDefault()
      if (chaseExecutionVenueMock.value !== restoreVal) {
        chaseExecutionVenueMock.value = restoreVal
      }
    }
  },
  { immediate: true },
)
watch(
  () => props.okxNativeChaseType,
  (newVal) => {
    const normalized = chaseNormalizeOkxNativeType(newVal)
    if (String(newVal || '').trim().toUpperCase() !== normalized) {
      update('okxNativeChaseType', normalized)
      return
    }
    scheduleDeferredStorageWrite(chaseNativeTypeStorageKey.value, normalized)
  },
  { immediate: true },
)
watch(
  chaseIsExchangeNativeVenue,
  (isNative, wasNative) => {
    if (isNative) {
      const currentLocal = chaseSanitizeIntervalInput(props.chaseInterval)
      if (chaseCanPersistLocalInterval(currentLocal)) {
        chaseLocalIntervalCache.value = currentLocal
        chasePersistLocalIntervalCache(currentLocal)
      }
      if (String(props.chaseInterval ?? '') !== '1') {
        update('chaseInterval', '1')
      }
      return
    }
    if (wasNative) {
      const restoreVal = chaseNormalizeInterval(chaseLocalIntervalCache.value, false)
      if (String(props.chaseInterval ?? '') !== restoreVal) {
        update('chaseInterval', restoreVal)
      }
    }
  },
  { immediate: true },
)
watch(
  () => props.chaseInterval,
  (newVal) => {
    if (chaseShouldLockInterval.value) return
    const sanitized = chaseSanitizeIntervalInput(newVal)
    if (String(newVal ?? '') !== sanitized) {
      update('chaseInterval', sanitized)
      return
    }
    if (chaseCanPersistLocalInterval(sanitized)) {
      chaseLocalIntervalCache.value = sanitized
      chasePersistLocalIntervalCache(sanitized)
    }
  },
)

//  初始化与监听
onMounted(() => {
  // 1. 恢复缓存
  const savedDist = localStorage.getItem('chase_stop_distance')
  if (savedDist) chaseCachedDistance.value = savedDist

  const savedRatio = localStorage.getItem('chase_stop_ratio')
  if (savedRatio) chaseCachedRatio.value = savedRatio
  const hasIntervalPreset = chasePresetHasAny(['chaseInterval', 'chase_interval'])
  const savedLocalInterval = chaseUseIntervalCache.value && !hasIntervalPreset
    ? localStorage.getItem(CHASE_INTERVAL_STORAGE_KEY)
    : null
  const sanitizedSavedLocalInterval = chaseSanitizeIntervalInput(savedLocalInterval)
  if (chaseCanPersistLocalInterval(sanitizedSavedLocalInterval)) {
    chaseLocalIntervalCache.value = sanitizedSavedLocalInterval
  }
  if (!chaseIsExchangeNativeVenue.value) {
    const initialLocalInterval = chaseNormalizeInterval(
      chaseCanPersistLocalInterval(sanitizedSavedLocalInterval)
        ? sanitizedSavedLocalInterval
        : props.chaseInterval,
      false,
    )
    update('chaseInterval', initialLocalInterval)
    chaseLocalIntervalCache.value = initialLocalInterval
    chasePersistLocalIntervalCache(initialLocalInterval)
  }

  // 2. 恢复上次选择的类型与对应数值
  const savedType = localStorage.getItem('chase_stop_type_default')
  const savedOkxNativeType = localStorage.getItem(chaseNativeTypeStorageKey.value)
  const hasOkxNativeTypePreset = chasePresetHasAny(['okxNativeChaseType', 'okx_native_chase_type', 'gateNativeChaseType'])
  if (savedOkxNativeType && !hasOkxNativeTypePreset) {
    const normalizedNativeType = chaseNormalizeOkxNativeType(savedOkxNativeType)
    if (normalizedNativeType !== chaseNormalizeOkxNativeType(props.okxNativeChaseType)) {
      update('okxNativeChaseType', normalizedNativeType)
    }
  }

  // 如果有保存的类型且与当前不同，优先切换类型
  // 注意：切换类型后，watch(chaseStopType) 会自动触发并负责恢复对应的 cachedValue
  // 这样避免了 Race Condition (即在类型未切换完成时错误地更新了 Value，导致旧类型的缓存被覆盖)
  const hasStopTypePreset = chasePresetHasAny(['chaseStopType', 'chase_stop_type'])
  const hasStopValuePreset = chasePresetHasAny(['chaseStopValue', 'chase_stop_value'])
  if (savedType && !hasStopTypePreset && savedType !== props.chaseStopType) {
    update('chaseStopType', savedType)
  }
  // 如果类型一致（或无保存类型，使用默认），则手动检查是否需要填充数值
  else if (!hasStopValuePreset) {
    const currentType = hasStopTypePreset ? props.chaseStopType : savedType || props.chaseStopType
    if (currentType === 'DISTANCE' && chaseCachedDistance.value) {
      update('chaseStopValue', chaseCachedDistance.value)
    } else if (currentType === 'RATIO' && chaseCachedRatio.value) {
      update('chaseStopValue', chaseCachedRatio.value)
    }
  }
})

//  监听 Props 类型切换，恢复对应缓存值，并持久化类型选择
watch(
  () => props.chaseStopType,
  (newType) => {
    scheduleDeferredStorageWrite('chase_stop_type_default', newType) // 保存当前选择

    //  NONE 模式不需要恢复任何值
    if (newType === 'NONE') {
      return
    }

    if (newType === 'DISTANCE') {
      update('chaseStopValue', chaseCachedDistance.value)
    } else if (newType === 'RATIO') {
      update('chaseStopValue', chaseCachedRatio.value)
    }
  },
)

//  监听 Props 数值变化，更新对应缓存
watch(
  () => props.chaseStopValue,
  (newVal) => {
    //  NONE 模式不需要缓存值
    if (props.chaseStopType === 'NONE') return

    if (props.chaseStopType === 'DISTANCE') {
      if (newVal !== chaseCachedDistance.value) {
        chaseCachedDistance.value = newVal || ''
        scheduleDeferredStorageWrite('chase_stop_distance', newVal || '')
      }
    } else if (props.chaseStopType === 'RATIO') {
      if (newVal !== chaseCachedRatio.value) {
        chaseCachedRatio.value = newVal || ''
        scheduleDeferredStorageWrite('chase_stop_ratio', newVal || '')
      }
    }
  },
)

onUnmounted(() => {
  flushAllDeferredStorageWrites()
})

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

const chaseHandleSpotSideChange = (side) => {
  update('futuresSide', side)
  update('spotSide', side)
}

const chaseHandlePmSideChange = (side) => {
  update('futuresSide', side)
  update('spotSide', side)
  if (side === 'SELL' && props.orderMode !== 'BY_BASE') update('orderMode', 'BY_BASE')
  if (side !== 'SELL' && props.orderMode !== 'BY_QUOTE') update('orderMode', 'BY_QUOTE')
}

//  三态切换：价距 -> 比例 -> 无
const chaseToggleStopType = () => {
  if (isLocked('chaseStopType')) return

  let next = 'DISTANCE'
  if (props.chaseStopType === 'DISTANCE') next = 'RATIO'
  else if (props.chaseStopType === 'RATIO') next = 'NONE'
  else next = 'DISTANCE'

  update('chaseStopType', next)
}

const chaseToggleMarketMode = () => {
  if (isLocked('executionMode')) return
  const next = props.executionMode === 'MARKET' ? 'LIMIT_CHASE' : 'MARKET'
  update('executionMode', next)
}

const chaseToggleOkxNativeType = () => {
  if (isLocked(chaseNativeField('Type'))) return
  const next = chaseNormalizeOkxNativeType(props.okxNativeChaseType) === 'DISTANCE' ? 'RATIO' : 'DISTANCE'
  update('okxNativeChaseType', next)
}

const chaseNormalizedPmTriggerPriceType = computed(() =>
  normalizePmActivationPriceType(props.pmTriggerPriceType),
)

const chasePmTriggerPriceTypeLabel = computed(() =>
  getPmActivationPriceTypeLabel(chaseNormalizedPmTriggerPriceType.value),
)

const chaseTogglePmTriggerPriceType = () => {
  if (!isPredictionMarket.value || isLocked('pmTriggerPriceType')) return
  update(
    'pmTriggerPriceType',
    chaseNormalizedPmTriggerPriceType.value === 'MID' ? 'LAST' : 'MID',
  )
}

const chaseSelectOkxNativeValueInput = (event) => {
  if (isLocked(chaseNativeField('Value'))) return
  if (event?.preventDefault) event.preventDefault()
  const inputEl = chaseOkxNativeValueInputRef.value
  if (!inputEl) return
  inputEl.focus()
  inputEl.select()
}

const chaseIsPmStopDistanceInput = computed(
  () => isPredictionMarket.value && props.chaseStopType === 'DISTANCE',
)
const chaseIsPmBboDistanceInput = computed(
  () =>
    isPredictionMarket.value &&
    chaseNormalizeOkxNativeType(props.okxNativeChaseType) === 'DISTANCE',
)

const chaseHandleStopValueInput = (event) => {
  const rawValue = event?.target?.value
  const nextValue = chaseIsPmStopDistanceInput.value
    ? normalizePmCentsDistanceInputText(rawValue)
    : rawValue
  if (event?.target && event.target.value !== nextValue) event.target.value = nextValue
  update('chaseStopValue', nextValue)
}

const chaseNormalizeStopValueBlur = (event) => {
  if (!chaseIsPmStopDistanceInput.value) return
  const nextValue = normalizePmCentsDistanceBlurText(event?.target?.value ?? props.chaseStopValue)
  if (event?.target && event.target.value !== nextValue) event.target.value = nextValue
  update('chaseStopValue', nextValue)
}

const chaseHandleNativeValueInput = (event) => {
  const rawValue = event?.target?.value
  const nextValue = chaseIsPmBboDistanceInput.value
    ? normalizePmCentsDistanceInputText(rawValue)
    : rawValue
  if (event?.target && event.target.value !== nextValue) event.target.value = nextValue
  update('okxNativeChaseValue', nextValue)
}

const chaseNormalizeNativeValueBlur = (event) => {
  if (!chaseIsPmBboDistanceInput.value) return
  const nextValue = normalizePmCentsDistanceBlurText(
    event?.target?.value ?? props.okxNativeChaseValue,
  )
  if (event?.target && event.target.value !== nextValue) event.target.value = nextValue
  update('okxNativeChaseValue', nextValue)
}

const chaseHandlePmTriggerPriceInput = (event) => {
  const nextValue = normalizePmCentsInputText(event?.target?.value)
  pmForm.value.triggerPrice = nextValue
  if (event?.target) event.target.value = nextValue
  update('triggerPrice', nextValue)
}

const chaseNormalizePmTriggerPriceBlur = (event) => {
  const nextValue = normalizePmCentsBlurText(event?.target?.value ?? pmForm.value.triggerPrice, {
    allowZero: false,
    allowHundred: false,
  })
  pmForm.value.triggerPrice = nextValue
  if (event?.target) event.target.value = nextValue
  update('triggerPrice', nextValue)
}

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
      pmForm.value.triggerPrice = formatPmOptionalPriceText(newVal.triggerPrice)
    }
    if (props.mode === 'EMBEDDED' && newVal) {
      if (newVal.price) update('triggerPrice', newVal.price)
    }
  },
  { immediate: true, deep: true },
)

const chaseSliderValue = ref(0)
const chaseIsSliderDragging = ref(false)
const CHASE_NODES = [0, 25, 33, 50, 66, 75, 100]
const chaseSliderMax = computed(() =>
  isPredictionMarket.value ? pmPositionSharesValue.value : parseFloat(props.maxPosition) || 0,
)

const chaseHandleSliderChange = (pct) => {
  if (isLocked('amount')) return
  chaseIsSliderDragging.value = true
  if (!chaseSliderMax.value || parseFloat(chaseSliderMax.value) <= 0) return

  const total = parseFloat(chaseSliderMax.value)
  const target = total * (pct / 100)

  let valStr = target.toFixed(6).replace(/\.?0+$/, '')
  update('amount', valStr)

  setTimeout(() => {
    chaseIsSliderDragging.value = false
  }, 100)
}

watch(
  () => props.amount,
  (newVal) => {
    if (chaseIsSliderDragging.value) return
    if (!chaseSliderMax.value || parseFloat(chaseSliderMax.value) <= 0) {
      chaseSliderValue.value = 0
      return
    }
    const amt = parseFloat(newVal) || 0
    const max = parseFloat(chaseSliderMax.value)
    let pct = (amt / max) * 100
    pct = Math.max(0, Math.min(100, pct))

    if (Math.abs(pct - chaseSliderValue.value) > 0.01) {
      chaseSliderValue.value = pct
    }
  },
)

watch(
  () => chaseSliderMax.value,
  () => {
    if (!props.amount) chaseSliderValue.value = 0
  },
)

const showSlider = computed(() => {
  if (isPredictionMarket.value) {
    return (
      props.orderMode === 'BY_BASE' &&
      String(props.futuresSide || '').trim().toUpperCase() === 'SELL'
    )
  }
  if (props.orderMode !== 'BY_BASE') return false
  if (props.marketType === 'FUTURES') return props.futuresAction === 'CLOSE'
  if (props.marketType === 'SPOT') return props.futuresSide === 'SELL'
  return false
})

const chaseShowMaxButton = computed(() =>
  isPredictionMarket.value
    ? props.orderMode === 'BY_BASE' && String(props.futuresSide || '').trim().toUpperCase() === 'SELL'
    : props.showMaxBtn,
)
const chaseAmountLabel = computed(() => {
  if (isPredictionMarket.value) {
    return props.orderMode === 'BY_BASE'
      ? tGlobal('ui.app.text.prediction_markets_amount_shares_label')
      : tGlobal('strategy.strategy_chase.text.order_amount_u')
  }
  return props.orderMode === 'BY_QUOTE'
    ? tGlobal('strategy.strategy_chase.text.order_amount_u')
    : tGlobal('strategy.strategy_chase.text.order_quantity')
})
const chaseAmountPlaceholder = computed(() => {
  if (isPredictionMarket.value) {
    if (chaseShowMaxButton.value) {
      if (pmPositionLoading.value && pmExecutionTokenId.value) return '...'
      if (pmExecutionTokenId.value) return pmPositionSharesText.value
    }
    return props.orderMode === 'BY_BASE'
      ? tGlobal('ui.app.text.prediction_markets_amount_shares_placeholder')
      : tGlobal('ui.app.text.prediction_markets_amount_placeholder')
  }
  return (
    props.amountPlaceholder ??
    (props.isFetchingPos && (!props.maxPosition || props.maxPosition == 0)
      ? '...'
      : props.showMaxBtn
        ? props.maxPosition
        : '0.00')
  )
})
const chaseFillAmountMax = () => {
  if (isPredictionMarket.value) {
    if (!chaseShowMaxButton.value) return
    update('amount', pmPositionSharesText.value)
    return
  }
  emit('fillMax')
}
const chaseDistanceSuffix = computed(() =>
  isPredictionMarket.value && props.chaseStopType === 'DISTANCE' ? getPmCentSymbol() : 'USD',
)
const chaseBboDistanceSuffix = computed(() =>
  isPredictionMarket.value && chaseNormalizeOkxNativeType(props.okxNativeChaseType) === 'DISTANCE'
    ? getPmCentSymbol()
    : 'USD',
)
const chaseIntervalSuffix = computed(() =>
  isPredictionMarket.value
    ? tGlobal('ui.task_card.text.frequency_suffix_minutes')
    : tGlobal('ui.task_card.text.frequency_suffix_seconds'),
)

const chaseHandleEnterKey = () => {
  emit('refreshPosition')
}

//  计算提交按钮文案
const chaseSubmitButtonText = computed(() => {
  if (effectiveHyperliquidSubmitBlocked.value) {
    return tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
  }
  if (props.mode === 'EMBEDDED')
    return tGlobal('strategy.strategy_chase.button.confirm_configuration')
  if (props.isSubmitting) return tGlobal('strategy.strategy_chase.button.submitting')
  if (props.executionMode === 'MARKET')
    return tGlobal('strategy.strategy_chase.button.take_order_market_price')
  return tGlobal('strategy.strategy_chase.text.execute_follow_up_order')
})

const chaseMarketToggleButtonText = computed(() =>
  props.executionMode === 'MARKET'
    ? tGlobal('strategy.strategy_chase.text.market_order')
    : tGlobal('strategy.strategy_chase.text.follow_up_order_short'),
)

const chaseButtonClass = computed(() => {
  return props.futuresSide === 'SELL' ? 'btn-red' : ''
})

const chaseHasSubmitContent = (value) => String(value ?? '').trim() !== ''
const chaseIsValidPmDistanceValue = (value) => {
  const parsed = Number(String(value ?? '').trim())
  return Number.isFinite(parsed) && parsed > 0 && parsed < 100
}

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
  () => [
    props.marketType,
    props.triggerPrice,
    props.futuresSide,
    pmExecutionTokenId.value,
  ],
  () => {
    if (!isPredictionMarket.value) {
      resetPmPositionShares()
      return
    }
    pmForm.value.triggerPrice = String(props.triggerPrice ?? '')
    void loadPmPositionShares()
  },
  { immediate: true },
)

defineExpose({
  pmForm,
  pmExecutionTokenId,
  pmSelectedOption,
})

const chaseSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !props.submitBlockedReason,
      reason: props.submitBlockedReason,
    },
    {
      when: isPredictionMarket.value && props.chaseStopType !== 'NONE',
      valid: chaseHasSubmitContent(props.chaseStopValue),
      reason: tGlobal('strategy.strategy_chase.dialog.chase_stop_value_required'),
    },
    {
      when: chaseIsPmStopDistanceInput.value,
      valid: chaseIsValidPmDistanceValue(props.chaseStopValue),
      reason: tGlobal('strategy.strategy_chase.dialog.chase_stop_value_required'),
    },
    {
      when: !isPredictionMarket.value && !chaseIsGateNative.value && props.chaseStopType !== 'NONE',
      valid: isSubmitPositiveNumber(props.chaseStopValue),
      reason: tGlobal('strategy.strategy_chase.dialog.chase_stop_value_required'),
    },
    {
      when: chaseIsGateNative.value && props.gateNativeStopType !== 'NONE' && chaseHasSubmitContent(props.gateNativeStopValue),
      valid: isSubmitPositiveNumber(props.gateNativeStopValue),
      reason: tGlobal('strategy.strategy_chase.dialog.gate_stop_value_invalid'),
    },
    {
      when:
        isPredictionMarket.value &&
        chaseUseRightTargetControls.value &&
        chaseNormalizeOkxNativeObject(props.okxNativeChaseObject) === 'BBO_DISTANCE',
      valid: chaseHasSubmitContent(props.okxNativeChaseValue),
      reason: tGlobal('strategy.strategy_chase.dialog.okx_native_distance_required'),
    },
    {
      when:
        chaseUseRightTargetControls.value &&
        chaseNormalizeOkxNativeObject(props.okxNativeChaseObject) === 'BBO_DISTANCE' &&
        chaseIsPmBboDistanceInput.value,
      valid: chaseIsValidPmDistanceValue(props.okxNativeChaseValue),
      reason: tGlobal('strategy.strategy_chase.dialog.okx_native_distance_required'),
    },
    {
      when:
        !isPredictionMarket.value &&
        chaseUseRightTargetControls.value &&
        chaseNormalizeOkxNativeObject(props.okxNativeChaseObject) === 'BBO_DISTANCE',
      valid: isSubmitPositiveNumber(props.okxNativeChaseValue),
      reason: tGlobal('strategy.strategy_chase.dialog.okx_native_distance_required'),
    },
  ]),
)

const chaseSubmitDisabled = computed(
  () =>
    Boolean(chaseSubmitBlockedReason.value) ||
    props.isSubmitting ||
    effectiveHyperliquidSubmitBlocked.value,
)

const chaseEmitSubmitTask = () => {
  if (alertSubmitBlockReason(chaseSubmitBlockedReason.value)) return
  emit('submitTask', { instant: takeSubmitInstant() })
}
const instantScenarioAvailable = computed(() => String(isPredictionMarket.value ? pmForm.value.triggerPrice || '' : props.triggerPrice ?? '').trim() === '' && (props.executionMode === 'MARKET' || (chaseCanChooseExecutionVenue.value && props.executionVenue === 'EXCHANGE')))
const { enabled: instantEnabled, available: instantAvailable, takeSubmitInstant } = useInstantOrder(props, 'chase', instantScenarioAvailable, isLocked)
</script>

<template>
  <div class="strategy-wrapper" :class="{ 'prediction-market-strategy': isPredictionMarket }">
    <div class="abs-help-container">
      <InfoIcon
        :title="
          $t(
            'strategy.strategy_chase.tooltip.chase_limit_order_chase_slash_chase_order_instructions',
          )
        "
        align="right"
        width="380px"
      >
        <div class="tt-desc">
          <b>{{ $t('strategy.strategy_chase.text.core_logic') }}</b
          >{{
            $t(
              'strategy.strategy_chase.text.use_limit_orders_continuously_chase_prices_ensure_maker_transactions_completed_best_price_possible_set',
            )
          }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('strategy.strategy_chase.text.how_it_works') }}</b>
          <br />{{
            $t(
              'strategy.strategy_chase.text.submit_pending_orders_postonly_according_set_frequency_default_1_second',
            )
          }}
          <br />{{
            $t(
              'strategy.strategy_chase.text.order_not_completed_order_canceled_immediately_order_re_placed_based_latest_market_price',
            )
          }}
          <br />{{
            $t(
              'strategy.strategy_chase.text.cycle_price_pursuit_until_transaction_completed_timeout_reached_default_10_minutes',
            )
          }}
          <br />{{
            $t(
              'strategy.strategy_chase.text.avoid_slippage_obtain_better_transaction_prices_market_orders',
            )
          }}
          <br />{{
            $t(
              'strategy.strategy_chase.text.exchange_native_chase_api_support',
            )
          }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('strategy.strategy_chase.text.maximum_chasing_distance_title') }}</b>
          <br />{{
            $t('strategy.strategy_chase.text.maximum_chasing_distance_intro')
          }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('strategy.strategy_chase.text.market_price_slippage_tolerance') }}</b>
          <br />{{
            $t(
              'strategy.strategy_chase.text.button_allowing_direct_market_order_placement_retained',
            )
          }}
          <br />{{
            $t(
              'strategy.strategy_chase.text.market_price_mode_maximum_chasing_distance_become_slippage_tolerance',
            )
          }}
          <br />{{
            $t(
              'strategy.strategy_chase.text.price_distance_slash_ratio_selected_pure_market_orders_no_longer_issued_but_converted_ioc',
            )
          }}
          <br />{{
            $t(
              'strategy.strategy_chase.text.example_open_long_market_price_set_price_distance_50_sell_price_60320_ioc_buy',
            )
          }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('strategy.strategy_chase.text.follow_up_order_unified_semantics_title') }}</b>
          <br />{{
            $t('strategy.strategy_chase.text.follow_up_order_unified_semantics_body')
          }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('strategy.strategy_chase.text.fixed_quantity_notice_title') }}</b>
          <br />{{ $t('strategy.strategy_chase.text.fixed_quantity_notice_conversion') }}
          <br />{{ $t('strategy.strategy_chase.text.fixed_quantity_notice_value') }}
        </div>
      </InfoIcon>
    </div>

    <!-- Row 1 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <template v-if="isPredictionMarket">
          <div class="split-labels-row chase-pm-split-labels">
            <label class="flex-1">{{ $t('ui.app.text.prediction_markets_direction_label') }}</label>
            <label class="flex-1">{{ $t('ui.app.text.prediction_markets_outcome_label') }}</label>
          </div>
          <div class="split-inputs-row chase-pm-split-row">
            <div class="segmented-control pm-direction-control flex-1" :class="lockClass('futuresSide')">
              <input
                autocomplete="off"
                type="radio"
                id="chase_pm_buy"
                value="BUY"
                :checked="futuresSide === 'BUY'"
                @change="chaseHandlePmSideChange('BUY')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="chase_pm_buy">{{ $t('ui.app.text.prediction_markets_side_buy') }}</label>
              <input
                autocomplete="off"
                type="radio"
                id="chase_pm_sell"
                value="SELL"
                :checked="futuresSide === 'SELL'"
                @change="chaseHandlePmSideChange('SELL')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="chase_pm_sell">{{ $t('ui.app.text.prediction_markets_side_sell') }}</label>
            </div>
            <div class="segmented-control pm-outcome-control flex-1 disabled-mode">
              <input autocomplete="off" type="radio" id="chase_pm_outcome_yes" value="YES" :checked="pmForm.outcomeSide === 'YES'" disabled />
              <label for="chase_pm_outcome_yes">{{ pmOutcomeLabels.left }}</label>
              <input autocomplete="off" type="radio" id="chase_pm_outcome_no" value="NO" :checked="pmForm.outcomeSide === 'NO'" disabled />
              <label for="chase_pm_outcome_no">{{ pmOutcomeLabels.right }}</label>
            </div>
          </div>
        </template>
        <template v-else-if="marketType === 'SPOT'">
          <div class="label-row">
            <label>{{ $t('strategy.strategy_chase.text.spot_direction') }}</label>
          </div>
          <div class="segmented-control" :class="lockClass('futuresSide')">
            <input
              autocomplete="off"
              type="radio"
              id="chase_spot_buy"
              value="BUY"
              :checked="futuresSide === 'BUY'"
              @change="chaseHandleSpotSideChange('BUY')"
              :disabled="isLocked('futuresSide')"
            />
            <label for="chase_spot_buy" class="BUY">{{
              $t('strategy.strategy_chase.text.buy')
            }}</label>
            <input
              autocomplete="off"
              type="radio"
              id="chase_spot_sell"
              value="SELL"
              :checked="futuresSide === 'SELL'"
              @change="chaseHandleSpotSideChange('SELL')"
              :disabled="isLocked('futuresSide')"
            />
            <label for="chase_spot_sell" class="SELL">{{
              $t('strategy.strategy_chase.text.sell')
            }}</label>
          </div>
        </template>
        <template v-else>
          <div class="split-labels-row">
            <label class="flex-1">{{ $t('strategy.strategy_chase.text.position') }}</label>
            <label class="flex-1">{{ $t('strategy.strategy_chase.text.direction') }}</label>
          </div>
          <div class="split-inputs-row">
            <div class="segmented-control flex-1" :class="lockClass('futuresAction')">
              <input
                autocomplete="off"
                type="radio"
                id="fOpen"
                value="OPEN"
                :checked="futuresAction === 'OPEN'"
                @change="handleFuturesActionChange('OPEN')"
                :disabled="isLocked('futuresAction')"
              /><label for="fOpen">{{ $t('strategy.strategy_chase.text.open_a_position') }}</label>
              <input
                autocomplete="off"
                type="radio"
                id="fClose"
                value="CLOSE"
                :checked="futuresAction === 'CLOSE'"
                @change="handleFuturesActionChange('CLOSE')"
                :disabled="isLocked('futuresAction')"
              /><label for="fClose">{{ $t('strategy.strategy_chase.text.close_position') }}</label>
            </div>

            <div class="segmented-control flex-1 order-entry-direction" :class="lockClass('futuresSide')">
              <input
                autocomplete="off"
                type="radio"
                id="fBuy"
                value="BUY"
                :checked="futuresSide === 'BUY'"
                @change="update('futuresSide', 'BUY')"
                :disabled="isLocked('futuresSide')"
              /><label for="fBuy" :class="futuresSide">
                <span class="order-entry-side-text is-stacked">{{
                  futuresAction === 'OPEN'
                    ? $t('strategy.strategy_chase.text.open_long')
                    : $t('strategy.strategy_chase.text.empty')
                }}</span>
              </label>
              <input
                autocomplete="off"
                type="radio"
                id="fSell"
                value="SELL"
                :checked="futuresSide === 'SELL'"
                @change="update('futuresSide', 'SELL')"
                :disabled="isLocked('futuresSide')"
              /><label for="fSell" :class="futuresSide">
                <span class="order-entry-side-text is-stacked">{{
                  futuresAction === 'OPEN'
                    ? $t('strategy.strategy_chase.text.open_short')
                    : $t('strategy.strategy_chase.text.pinduo')
                }}</span>
              </label>
            </div>
          </div>
        </template>
      </div>
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_chase.text.price_trigger_optional') }}</label>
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
              :value="pmForm.triggerPrice"
              @input="chaseHandlePmTriggerPriceInput"
              @blur="chaseNormalizePmTriggerPriceBlur"
              :placeholder="$t('strategy.strategy_chase.placeholder.default_is_immediate')"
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
            @click="chaseTogglePmTriggerPriceType"
          >
            {{ chasePmTriggerPriceTypeLabel }}
          </button>
          <div v-else class="input-wrapper compact-wrapper" :class="lockClass('triggerPrice')">
            <input
              autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="triggerPrice"
              @input="update('triggerPrice', $event.target.value)"
              :placeholder="$t('strategy.strategy_chase.placeholder.default_is_immediate')"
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
              @click="chaseRefreshPmPositionShares"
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
          <label>{{ $t('strategy.strategy_chase.text.trading_pair') }}</label>
          <RefreshBtn
            @click="emit('refreshPosition')"
            :title="$t('strategy.strategy_chase.tooltip.refresh_positions')"
          />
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
          @enter="chaseHandleEnterKey"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>
      <div class="form-item-group">
        <div class="order-mode-label-row">
          <label>{{ $t('strategy.strategy_chase.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton :show="!isPredictionMarket && orderMode === 'BY_BASE' && (marketType === 'FUTURES' ? futuresAction !== 'CLOSE' : futuresSide === 'BUY')" />
        </div>
        <div class="segmented-control" :class="lockClass('orderMode')">
          <input
            autocomplete="off"
            type="radio"
            id="om_quote"
            value="BY_QUOTE"
            :checked="orderMode === 'BY_QUOTE'"
            @change="update('orderMode', 'BY_QUOTE')"
            :disabled="isLocked('orderMode')"
          /><label for="om_quote">{{ $t('strategy.strategy_chase.text.by_amount_u') }}</label>
          <input
            autocomplete="off"
            type="radio"
            id="om_base"
            value="BY_BASE"
            :checked="orderMode === 'BY_BASE'"
            @change="update('orderMode', 'BY_BASE')"
            :disabled="isLocked('orderMode')"
          /><label for="om_base">{{
            isPredictionMarket
              ? $t('ui.app.text.prediction_markets_order_mode_by_shares')
              : $t('strategy.strategy_chase.text.by_currency_amount')
          }}</label>
        </div>
      </div>
    </div>

    <!-- Row 3 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="split-labels-row chase-row4-left-labels">
          <label>{{ $t('strategy.strategy_chase.text.execution_venue') }}</label>
          <label>{{ $t('strategy.strategy_chase.text.re_order_frequency_s') }}</label>
        </div>
        <div class="split-inputs-row chase-row4-left-inputs">
          <div class="custom-select-wrapper">
            <CustomSelect
              :modelValue="chaseExecutionVenueMock"
              @update:modelValue="(val) => (chaseExecutionVenueMock = val)"
              :options="chaseExecutionVenueOptions"
              :storage-key="
                chaseCanChooseExecutionVenue && !chaseIsMarketMode && !chaseMustUseLocalVenue
                  ? CHASE_EXECUTION_VENUE_STORAGE_KEY
                  : ''
              "
              :disabled="chaseMustUseLocalVenue || !chaseCanChooseExecutionVenue || chaseIsMarketMode"
            />
          </div>
          <div
            class="input-wrapper suffix-input small-input chase-interval-input"
            :class="[lockClass('chaseInterval'), { disabled: chaseShouldLockInterval }]"
          >
            <input
              autocomplete="off"
              type="text"
              inputmode="decimal"
              :value="chaseShouldLockInterval ? '' : chaseInterval"
              @input="chaseHandleIntervalInput"
              @blur="chaseFinalizeIntervalInput"
              @keydown="chaseBlockIntervalInvalidKeys"
              class="no-border"
              :class="{ 'input-placeholder-centered': chaseShouldLockInterval }"
              step="0.1"
              :disabled="isLocked('chaseInterval') || chaseShouldLockInterval"
              :placeholder="chaseShouldLockInterval ? $t('strategy.strategy_chase.placeholder.disabled_value') : ''"
            />
            <span v-if="!chaseShouldLockInterval" class="suffix">{{ chaseIntervalSuffix }}</span>
          </div>
        </div>
      </div>
      <div class="form-item-group">
        <div class="label-row">
          <label>{{ chaseAmountLabel }}</label>
          <SpotSellAccountHint :exchange-id="selectedAccount" :market-type="marketType" :side="spotSide" :order-mode="orderMode" />
        </div>
        <div class="input-wrapper" :class="[lockClass('amount'), { 'suffix-input': chaseShowMaxButton }]">
          <OkxMarginModeButton />
          <input
            autocomplete="off"
            v-number-input
            min="0"
            type="number"
            :value="amount"
            @input="update('amount', $event.target.value)"
            @keydown.tab.prevent="emit('handleAmountTab')"
            :placeholder="chaseAmountPlaceholder"
            class="no-border"
            :disabled="isLocked('amount')"
            :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
          />
          <span v-if="chaseShowMaxButton && !isLocked('amount')" class="max-btn" @click="chaseFillAmountMax"
            >MAX</span
          >
        </div>
      </div>
    </div>

    <!-- Row 4 -->
    <div class="form-row order-entry-aligned-row">
      <GateNativeChaseStop
        v-if="chaseIsGateNative"
        :stop-type="gateNativeStopType"
        :stop-value="gateNativeStopValue"
        :type-locked="isLocked('gateNativeStopType')"
        :value-locked="isLocked('gateNativeStopValue')"
        @update:stopType="update('gateNativeStopType', $event)"
        @update:stopValue="update('gateNativeStopValue', $event)"
      />
      <div v-else class="form-item-group">
        <label>{{
          executionMode === 'MARKET'
            ? $t('strategy.strategy_chase.text.slippage_tolerance')
            : $t('strategy.strategy_chase.text.maximum_chasing_distance')
        }}</label>
        <div class="split-inputs-row chase-stop-row">
          <button
            class="toggle-button flex-1 chase-stop-type-btn"
            :class="lockClass('chaseStopType')"
            @click="chaseToggleStopType"
            :disabled="isLocked('chaseStopType')"
          >
            {{
              chaseStopType === 'DISTANCE'
                ? $t('strategy.strategy_chase.text.price_distance')
                : chaseStopType === 'RATIO'
                  ? $t('strategy.strategy_chase.text.proportion')
                  : $t('strategy.strategy_chase.text.none')
            }}
          </button>
          <div
            class="input-wrapper flex-1 suffix-input"
            :class="[
              lockClass('chaseStopValue'),
              {
                disabled: chaseStopType === 'NONE',
                'chase-pm-price-distance-input': isPredictionMarket && chaseStopType === 'DISTANCE',
              },
            ]"
          >
            <input
              autocomplete="off"
              v-number-input
              :type="chaseIsPmStopDistanceInput ? 'text' : 'number'"
              :inputmode="chaseIsPmStopDistanceInput ? 'decimal' : undefined"
              :min="chaseIsPmStopDistanceInput ? undefined : '0'"
              step="any"
              :value="chaseStopType === 'NONE' ? '' : chaseStopValue"
              @input="chaseHandleStopValueInput"
              @blur="chaseNormalizeStopValueBlur"
              class="no-border"
              :disabled="isLocked('chaseStopValue') || chaseStopType === 'NONE'"
              :placeholder="chaseStopType === 'NONE' ? '--' : ''"
              :style="chaseStopType === 'NONE' ? 'text-align: center' : ''"
            />
            <span
              v-if="chaseStopType !== 'NONE'"
              class="suffix"
              :class="{ 'pm-price-suffix-inline': isPredictionMarket && chaseStopType === 'DISTANCE' }"
            >{{ chaseStopType === 'DISTANCE' ? chaseDistanceSuffix : '%' }}</span>
          </div>
        </div>
      </div>

      <div class="form-item-group">
        <template v-if="chaseUseRightTargetControls">
          <label>{{ $t('strategy.strategy_chase.text.target_object') }}</label>
          <div
            class="split-inputs-row chase-native-target-row"
            :class="{ 'is-distance-mode': chaseNormalizeOkxNativeObject(okxNativeChaseObject) === 'BBO_DISTANCE' }"
          >
            <div class="custom-select-wrapper">
              <CustomSelect
                :modelValue="chaseNormalizeOkxNativeObject(okxNativeChaseObject)"
                :disabled="isLocked(chaseNativeField('Object'))"
                @update:modelValue="(val) => update('okxNativeChaseObject', chaseNormalizeOkxNativeObject(val))"
                :options="[
                  { value: 'BBO_PRICE', label: $t('strategy.strategy_chase.text.best_bid_ask_price') },
                  { value: 'BBO_DISTANCE', label: $t('strategy.strategy_chase.text.best_bid_ask_distance') },
                ]"
                :storage-key="chaseNativeObjectStorageKey"
              />
            </div>

            <template v-if="chaseNormalizeOkxNativeObject(okxNativeChaseObject) === 'BBO_DISTANCE'">
              <button
                class="toggle-button chase-okx-native-type-btn"
                :class="lockClass(chaseNativeField('Type'))"
                @click="chaseToggleOkxNativeType"
                :disabled="isLocked(chaseNativeField('Type'))"
              >
                {{
                  chaseNormalizeOkxNativeType(okxNativeChaseType) === 'DISTANCE'
                    ? $t('strategy.strategy_chase.text.price_distance')
                    : $t('strategy.strategy_chase.text.proportion')
                }}
              </button>
              <div
                class="input-wrapper suffix-input"
                :class="[
                  lockClass(chaseNativeField('Value')),
                  {
                    'chase-pm-price-distance-input':
                      isPredictionMarket && chaseNormalizeOkxNativeType(okxNativeChaseType) === 'DISTANCE',
                  },
                ]"
                @mousedown="chaseSelectOkxNativeValueInput"
              >
                <input
                  ref="chaseOkxNativeValueInputRef"
                  autocomplete="off"
                  v-number-input
                  :type="chaseIsPmBboDistanceInput ? 'text' : 'number'"
                  :inputmode="chaseIsPmBboDistanceInput ? 'decimal' : undefined"
                  :min="chaseIsPmBboDistanceInput ? undefined : '0'"
                  step="any"
                  :value="okxNativeChaseValue"
                  @input="chaseHandleNativeValueInput"
                  @blur="chaseNormalizeNativeValueBlur"
                  class="no-border"
                  :disabled="isLocked(chaseNativeField('Value'))"
                />
                <span
                  class="suffix"
                  :class="{ 'pm-price-suffix-inline': isPredictionMarket && chaseNormalizeOkxNativeType(okxNativeChaseType) === 'DISTANCE' }"
                >{{ chaseNormalizeOkxNativeType(okxNativeChaseType) === 'DISTANCE' ? chaseBboDistanceSuffix : '%' }}</span>
              </div>
            </template>
          </div>
        </template>
        <template v-else>
          <div class="top-row-dynamic">
            <div v-if="showSlider" class="slider-row-full">
              <AmountSlider
                v-if="!isLocked('amount')"
                v-model="chaseSliderValue"
                @change="chaseHandleSliderChange"
                :snap-nodes="CHASE_NODES"
              />
            </div>
            <div v-else class="split-labels-row down-aligned" style="width: 100%">
              <label class="flex-2">{{
                $t('strategy.strategy_chase.text.convert_market_order')
              }}</label>
              <label class="flex-3">&nbsp;</label>
            </div>
          </div>

          <div class="split-inputs-row">
            <div class="sub-item-col flex-2">
              <div class="smart-btn-wrapper market-wrapper">
                <button
                  class="smart-btn smart-btn-unified toggle-market-btn"
                  :class="[{ active: executionMode === 'MARKET' }, lockClass('executionMode')]"
                  @click="chaseToggleMarketMode"
                  :disabled="isLocked('executionMode')"
                >
                  {{ chaseMarketToggleButtonText }}
                </button>
              </div>
            </div>

            <div class="sub-item-col flex-3">
              <InstantOrderAction
                :available="instantAvailable"
                v-model="instantEnabled"
                :locked="isLocked('instant')"
                :lock-class="lockClass('instant')"
                :disabled="isSubmitting"
              >
                <GuardedActionButton
                  :button-class="['action-btn', chaseButtonClass]"
                  :disabled="chaseSubmitDisabled"
                  :disabled-reason="chaseSubmitBlockedReason"
                  @click="chaseEmitSubmitTask"
                >
                  {{ chaseSubmitButtonText }}
                </GuardedActionButton>
              </InstantOrderAction>
            </div>
          </div>
        </template>
      </div>
    </div>

    <!-- Row 5 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_chase.text.market_type') }}</label>
        <div class="segmented-control market-type-control" :class="lockClass('marketType')">
          <input
            autocomplete="off"
            type="radio"
            id="chase_mt_futures"
            value="FUTURES"
            :checked="marketType === 'FUTURES'"
            @change="update('marketType', 'FUTURES')"
            :disabled="isLocked('marketType')"
          />
          <label for="chase_mt_futures">{{ $t('strategy.strategy_chase.text.futures') }}</label>
          <input
            autocomplete="off"
            type="radio"
            id="chase_mt_spot"
            value="SPOT"
            :checked="marketType === 'SPOT'"
            @change="update('marketType', 'SPOT')"
            :disabled="isLocked('marketType')"
          />
          <label for="chase_mt_spot">{{ $t('strategy.strategy_chase.text.spot_goods') }}</label>
          <template v-if="predictionMarketEnabled">
            <input
              autocomplete="off"
              type="radio"
              id="chase_mt_pm"
              value="PM"
              :checked="marketType === 'PM'"
              @change="update('marketType', 'PM')"
              :disabled="isLocked('marketType')"
            />
            <label for="chase_mt_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
          </template>
        </div>
      </div>
      <div class="form-item-group">
        <template v-if="chaseUseRightTargetControls">
          <div class="top-row-dynamic">
            <div v-if="showSlider" class="slider-row-full">
              <AmountSlider
                v-if="!isLocked('amount')"
                v-model="chaseSliderValue"
                @change="chaseHandleSliderChange"
                :snap-nodes="CHASE_NODES"
              />
            </div>
            <div v-else class="split-labels-row down-aligned" style="width: 100%">
              <label class="flex-2">{{
                $t('strategy.strategy_chase.text.convert_market_order')
              }}</label>
              <label class="flex-3">&nbsp;</label>
            </div>
          </div>

          <div class="split-inputs-row">
            <div class="sub-item-col flex-2">
              <div class="smart-btn-wrapper market-wrapper">
                <button
                  class="smart-btn smart-btn-unified toggle-market-btn"
                  :class="[{ active: executionMode === 'MARKET' }, lockClass('executionMode')]"
                  @click="chaseToggleMarketMode"
                  :disabled="isLocked('executionMode')"
                >
                  {{ chaseMarketToggleButtonText }}
                </button>
              </div>
            </div>

            <div class="sub-item-col flex-3">
              <InstantOrderAction
                :available="instantAvailable"
                v-model="instantEnabled"
                :locked="isLocked('instant')"
                :lock-class="lockClass('instant')"
                :disabled="isSubmitting"
              >
                <GuardedActionButton
                  :button-class="['action-btn', chaseButtonClass]"
                  :disabled="chaseSubmitDisabled"
                  :disabled-reason="chaseSubmitBlockedReason"
                  @click="chaseEmitSubmitTask"
                >
                  {{ chaseSubmitButtonText }}
                </GuardedActionButton>
              </InstantOrderAction>
            </div>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/predictionMarket/pm-strategy.css"></style>
<style scoped>
.strategy-wrapper {
  display: flex;
  flex-direction: column;
  position: relative;
}
.strategy-wrapper.prediction-market-strategy {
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
  position: relative;
}
.form-item-group label {
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 6px;
}
/* 左侧 label-row 容器 */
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
/* 标签行 */
.split-labels-row {
  display: flex;
  gap: 8px;
  width: 100%;
  margin-bottom: 4px; /* 统一高度控制 */
  align-items: center;
  height: 17px; /* 强制高度与左侧对齐 */
}
.split-labels-row label {
  margin-bottom: 0;
  line-height: 17px; /* 垂直居中 */
}
.split-inputs-row {
  display: flex;
  gap: 8px;
  width: 100%;
  align-items: center;
}
.chase-pm-split-labels {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  column-gap: 8px;
  width: 100%;
}
.chase-pm-split-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  column-gap: 8px;
}
.chase-pm-split-labels > label,
.chase-pm-split-row > .segmented-control {
  min-width: 0;
}
.chase-pm-split-row > .segmented-control {
  width: 100%;
}
.pm-direction-control label,
.pm-outcome-control label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding-left: 6px;
  padding-right: 6px;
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
.pm-trigger-input-wrapper .real-input {
  padding-right: 22px;
}
.chase-pm-price-distance-input {
  position: relative;
  padding-right: 12px;
}
.chase-pm-price-distance-input input.no-border {
  padding-right: 22px;
}
.pm-price-suffix-inline {
  position: absolute;
  top: 50%;
  right: 8px;
  width: 10px;
  margin: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
  color: var(--text-secondary);
  background: var(--bg-input);
  transform: translateY(-50%);
  pointer-events: none;
  z-index: 3;
}
.chase-pm-price-distance-input .suffix.pm-price-suffix-inline {
  top: 50%;
  right: 8px;
  width: 10px;
  margin: 0;
  line-height: 1;
  transform: translateY(-50%);
}
.split-inputs-row.chase-native-target-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  column-gap: 8px;
  width: 100%;
  align-items: center;
}
.split-inputs-row.chase-native-target-row.is-distance-mode {
  grid-template-columns: minmax(0, 4fr) minmax(0, 2fr) minmax(0, 3fr);
}
.split-inputs-row.chase-native-target-row > .custom-select-wrapper,
.split-inputs-row.chase-native-target-row > .toggle-button,
.split-inputs-row.chase-native-target-row > .input-wrapper {
  width: 100%;
  min-width: 0;
}
/* 比例类 - 确保 flex-1 也能撑开 */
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
.chase-okx-native-type-btn {
  font-size: 12px;
}
.small-input {
  padding-right: 4px;
}
.chase-row4-left-labels,
.chase-row4-left-inputs {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  column-gap: 8px;
  width: 100%;
}
.chase-row4-left-labels label {
  margin-left: 0;
  text-align: left;
}
.chase-row4-left-inputs > .custom-select-wrapper,
.chase-row4-left-inputs > .input-wrapper {
  min-width: 0;
  width: 100%;
}
.chase-interval-input {
  padding-right: 8px;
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
  margin-top: 0;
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
.btn-purple {
  background-color: #8e44ad !important;
}
.custom-select {
  font-size: 13px;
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
.binance-slider-wrapper {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
}

/* 布局辅助 */
.sub-item-col {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.toggle-market-btn {
  padding: 0 4px;
}

/*  动态顶部容器：强迫症级对齐 */
.top-row-dynamic {
  width: 100%;
  /* 强制固定高度，包含 margin 的空间 */
  height: 21px;
  display: flex;
  align-items: center; /* 垂直居中 */
  margin-bottom: 0px;
}
.slider-row-full {
  width: 100%;
  height: 17px; /* 滑块核心高度 */
  margin-bottom: 4px; /* 模拟 label 的下边距 */
  display: flex;
  align-items: center;
}
/*  市场模式工具提示样式 (复刻侧边栏风格) */
.market-wrapper {
  width: 100%; /* 确保填满 A 区 */
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
<style scoped src="./chase/stop-controls.css"></style>
