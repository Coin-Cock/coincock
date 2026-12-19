<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { ref, computed, watch } from 'vue'
import StrategyTwbp from '@/components/strategies/StrategyTwbp.vue'
import { useStrategyRuntime } from '../composables/useStrategyRuntime'
import { useScaledGenericTriggerAutoAlign } from '@/components/plans/slots/scaledGenericTriggerAutoAlign'
import { useCpmTaskDirectionLock } from '@/components/plans/slots/cpmTaskDirectionLock'
import { getDateTimePartsInAppTimeZone } from '@/utils/appDateTime'
import { getTimeZoneOffsetMinutes, getTimeZoneParts } from '@/utils/timeZone'
import { resolveFirstSubmitBlockReason } from '@/utils/submitValidation'
import {
  confirmPolymarketMarketBuyQuoteBelowMinIfNeeded,
  resolvePredictionMarketStrategyBlockedReason,
} from '@/composables/predictionMarkets/predictionMarketStrategyGuards'
import {
  PM_TWAP_FIXED_MIN_NOTIONAL,
  PM_TWAP_FIXED_STEP_SIZE,
  buildPmActivationPriceTypePayload,
  buildPmIdentifierSubmitFields,
  formatPmPriceText,
  isPredictionMarketMarketType,
  normalizePmActivationPriceType,
  parsePmCentsNumber,
  resolvePmExecutionTokenIdFromStrategyRef,
  resolvePmFormFromStrategyRef,
  resolvePmProviderAccountMismatchReason,
  resolvePmSelectedOptionFromStrategyRef,
  resolvePredictionMarketProviderIdFromSource,
} from '@/components/strategies/predictionMarket/pmShared'

// ===== Module: twbpView =====
// ===== Inputs =====
const props = defineProps({
  mode: { type: String, default: 'STANDALONE' },
  slotConfig: { type: Object, default: () => ({}) },
  planParams: { type: Object, default: null },
  selectedAccount: String,
  availableAccounts: { type: Array, default: () => [] },
  copiedTask: { type: Object, default: null },
  isSubmitting: Boolean,
})

// ===== Outputs =====
const emit = defineEmits(['submitTask'])

const twbpViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'futuresAction', 'positionSide', 'spotSide', 'orderMode', 'orderAmount', 'triggerPrice', 'triggerCondition'],
  strategyKey: 'twbp',
  enablePricePolling: false,
  defaultOrderMode: 'BY_QUOTE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: false,
    marketRules: false,
  },
})
useScaledGenericTriggerAutoAlign(props, twbpViewRuntime, { strategyKey: 'twbp' })
const cpmDirectionLock = useCpmTaskDirectionLock(props, twbpViewRuntime, {
  spotLockFields: ['spotSide'],
  predictionMarketLockFields: ['futuresSide'],
})

const TWBP_RANDOMIZATION_MAX = 100
const TWBP_EXECUTION_TYPE_STORAGE_KEY = 'twbp_default_exec_type'
const TWBP_INSUFFICIENT_FUNDS_BEHAVIOR_STORAGE_KEY = 'twbp_default_insufficient_funds_behavior'
const TWBP_TAIL_MODE_STORAGE_KEY = 'twbp_default_tail_mode'
const TWBP_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY = 'twbp_pm_trigger_price_type'
const delayHour = ref(0)
const delayMinute = ref(0)
const duration = ref(0)
const durationMinutes = ref(0)
const orderCount = ref('')
const isSmartSplit = ref(true)
const priceRangeLower = ref('')
const priceRangeUpper = ref('')
const TWBP_RANDOMIZATION_DEFAULT = '20'
const TWBP_ORDER_COUNT_STORAGE_KEY = 'twbp_order_count'
const TWBP_SMART_SPLIT_STORAGE_KEY = 'twbp_is_smart_split'
const TWBP_RANDOMIZATION_STORAGE_KEY = 'twbp_randomization'
const randomization = ref(TWBP_RANDOMIZATION_DEFAULT)
const twbpStrategyRef = ref(null)
const twbpViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedTask
    ? props.copiedTask
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)
const twbpViewPmForm = computed(() => resolvePmFormFromStrategyRef(twbpStrategyRef.value))
const twbpViewPmExecutionTokenId = computed(() =>
  resolvePmExecutionTokenIdFromStrategyRef(twbpStrategyRef.value),
)
const twbpViewPmProviderId = computed(() =>
  resolvePredictionMarketProviderIdFromSource(
    {
      ...twbpViewPresetParams.value,
      ...twbpViewPmForm.value,
      ...(resolvePmSelectedOptionFromStrategyRef(twbpStrategyRef.value) || {}),
    },
    props.selectedAccount,
  ),
)
const twbpViewLocksFixedSplit = computed(
  () => isPredictionMarketMarketType(twbpViewRuntime.marketType.value) && twbpViewPmProviderId.value === 'polymarket',
)
const twbpViewEffectiveSmartSplit = computed(
  () => !twbpViewLocksFixedSplit.value && isSmartSplit.value,
)
const twbpViewPmProviderAccountMismatchReason = computed(() =>
  isPredictionMarketMarketType(twbpViewRuntime.marketType.value)
    ? resolvePmProviderAccountMismatchReason({
        form: twbpViewPmForm.value,
        selectedOption: resolvePmSelectedOptionFromStrategyRef(twbpStrategyRef.value),
        selectedAccount: props.selectedAccount,
      })
    : '',
)
const twbpExecutionType = ref(
  String(localStorage.getItem(TWBP_EXECUTION_TYPE_STORAGE_KEY) || '').trim().toUpperCase() || 'CHASE',
)
const twbpInsufficientFundsBehavior = ref(
  String(localStorage.getItem(TWBP_INSUFFICIENT_FUNDS_BEHAVIOR_STORAGE_KEY) || '')
    .trim()
    .toUpperCase() === 'CONTINUE'
    ? 'CONTINUE'
    : 'STOP',
)
const twbpTailMode = ref(
  String(localStorage.getItem(TWBP_TAIL_MODE_STORAGE_KEY) || '').trim().toUpperCase() || 'IGNORE_REMAINING',
)

const twbpViewNormalizePositiveInt = (rawVal) => {
  const digits = String(rawVal ?? '').replace(/\D+/g, '')
  if (!digits) return ''
  const normalized = String(parseInt(digits, 10))
  return Number(normalized) > 0 ? normalized : ''
}

const twbpViewNormalizeRandomization = (rawVal) => {
  const normalized = twbpViewNormalizePositiveInt(rawVal)
  if (!normalized) return ''
  return String(Math.min(parseInt(normalized, 10), TWBP_RANDOMIZATION_MAX))
}

const twbpViewRandomizationForSubmit = (rawVal) => {
  const normalized = twbpViewNormalizeRandomization(rawVal)
  if (!normalized) return 0
  return parseInt(normalized, 10)
}

const twbpViewNormalizeInsufficientFundsBehavior = (rawVal) =>
  String(rawVal || '').trim().toUpperCase() === 'CONTINUE' ? 'CONTINUE' : 'STOP'

const twbpViewUseCache = () => typeof window !== 'undefined'

const twbpViewReadStoredPmTriggerPriceType = () => {
  const saved = twbpViewUseCache() ? localStorage.getItem(TWBP_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY) : ''
  return normalizePmActivationPriceType(saved)
}

const pmTriggerPriceType = ref(twbpViewReadStoredPmTriggerPriceType())

const twbpViewConfirmHyperliquidQuoteBelowMinIfNeeded = ({
  providerId = '',
  orderMode = '',
  singleOrderAmount = 0,
} = {}) => {
  const normalizedProviderId = String(providerId || '').trim().toLowerCase()
  if (normalizedProviderId !== 'hyperliquid') return true
  if (String(orderMode || '').trim().toUpperCase() !== 'BY_QUOTE') return true
  const amount = Number(singleOrderAmount)
  if (!Number.isFinite(amount) || amount <= 0 || amount > 10) return true
  if (typeof globalThis.confirm !== 'function') return true
  return globalThis.confirm(
    tGlobal('ui.app.text.prediction_markets_hyperliquid_twap_min_single_order_confirm'),
  )
}

const twbpViewLoadPositiveInt = (key, fallback = '') => {
  if (!twbpViewUseCache()) return fallback
  const cached = localStorage.getItem(key)
  if (cached === null || cached === '') return fallback
  return twbpViewNormalizePositiveInt(cached) || fallback
}

const twbpViewLoadBool = (key, fallback) => {
  if (!twbpViewUseCache()) return fallback
  const cached = localStorage.getItem(key)
  if (cached === 'true') return true
  if (cached === 'false') return false
  return fallback
}

const twbpViewLoadRandomization = () => {
  if (!twbpViewUseCache()) return TWBP_RANDOMIZATION_DEFAULT
  const cached = localStorage.getItem(TWBP_RANDOMIZATION_STORAGE_KEY)
  if (cached === null) return TWBP_RANDOMIZATION_DEFAULT
  return twbpViewNormalizeRandomization(cached)
}

orderCount.value = twbpViewLoadPositiveInt(TWBP_ORDER_COUNT_STORAGE_KEY, '')
isSmartSplit.value = twbpViewLoadBool(TWBP_SMART_SPLIT_STORAGE_KEY, true)
randomization.value = twbpViewLoadRandomization()

watch(
  orderCount,
  (newVal) => {
    const normalized = twbpViewNormalizePositiveInt(newVal)
    if ((newVal ?? '') !== normalized) {
      orderCount.value = normalized
      return
    }
    if (!twbpViewUseCache()) return
    localStorage.setItem(TWBP_ORDER_COUNT_STORAGE_KEY, normalized)
  },
  { immediate: true },
)

watch(
  isSmartSplit,
  (newVal) => {
    if (!twbpViewUseCache()) return
    localStorage.setItem(TWBP_SMART_SPLIT_STORAGE_KEY, newVal ? 'true' : 'false')
  },
  { immediate: true },
)

watch(
  randomization,
  (newVal) => {
    const normalized = twbpViewNormalizeRandomization(newVal)
    if (String(newVal ?? '') !== normalized) {
      randomization.value = normalized
      return
    }
    if (!twbpViewUseCache()) return
    localStorage.setItem(TWBP_RANDOMIZATION_STORAGE_KEY, String(normalized))
  },
  { immediate: true },
)

watch(
  [() => twbpViewRuntime.marketType.value, pmTriggerPriceType],
  ([marketType, priceType]) => {
    const normalized = normalizePmActivationPriceType(priceType)
    if (pmTriggerPriceType.value !== normalized) {
      pmTriggerPriceType.value = normalized
      return
    }
    if (!isPredictionMarketMarketType(marketType) || !twbpViewUseCache()) return
    localStorage.setItem(TWBP_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY, normalized)
  },
  { immediate: true },
)

const ET_TIME_ZONE = 'America/New_York'
const TWBP_QUICK_TARGETS = Object.freeze({
  US_STOCK_OPEN: { hour: 9, minute: 30 },
  US_STOCK_CLOSE: { hour: 16, minute: 0 },
  US_STOCK_PREMARKET: { hour: 4, minute: 0 },
  US_FUTURES_OPEN: { hour: 18, minute: 0 },
})
const TWBP_LOCAL_WEEKDAY_LABEL_KEYS = Object.freeze([
  'strategy.strategy_view_twbp.label.weekday_short_sunday',
  'strategy.strategy_view_twbp.label.weekday_short_monday',
  'strategy.strategy_view_twbp.label.weekday_short_tuesday',
  'strategy.strategy_view_twbp.label.weekday_short_wednesday',
  'strategy.strategy_view_twbp.label.weekday_short_thursday',
  'strategy.strategy_view_twbp.label.weekday_short_friday',
  'strategy.strategy_view_twbp.label.weekday_short_saturday',
])

const lockedFields = computed(() => {
  const embeddedLocks = props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : []
  return cpmDirectionLock.withCpmDirectionLockedFields(embeddedLocks)
})

const twbpStartTimeHint = computed(() => {
  const h = parseInt(delayHour.value) || 0
  const m = parseInt(delayMinute.value) || 0
  if (h === 0 && m === 0) return ''

  const target = new Date(Date.now() + (h * 60 + m) * 60000)
  const parts = getDateTimePartsInAppTimeZone(target)
  if (!parts) return ''
  return tGlobal('strategy.strategy_view_twbp.text.param0_slash_param1_param2_param3_start', {
    p0: parts.month,
    p1: parts.day,
    p2: String(parts.hour).padStart(2, '0'),
    p3: String(parts.minute).padStart(2, '0'),
  })
})

const twbpEndTimeHint = computed(() => {
  const dH = parseInt(delayHour.value) || 0
  const dM = parseInt(delayMinute.value) || 0
  const duH = parseInt(duration.value) || 0
  const duM = parseInt(durationMinutes.value) || 0
  if (duH === 0 && duM === 0) return ''

  const target = new Date(Date.now() + ((dH + duH) * 60 + (dM + duM)) * 60000)
  const parts = getDateTimePartsInAppTimeZone(target)
  if (!parts) return ''
  const weekdayKey =
    TWBP_LOCAL_WEEKDAY_LABEL_KEYS[
      new Date(Date.UTC(parts.year, parts.month - 1, parts.day)).getUTCDay()
    ]
  const weekdayText = weekdayKey ? tGlobal(weekdayKey) : ''
  return tGlobal('strategy.strategy_view_twbp.text.param0_slash_param1_param2_param3_end', {
    p0: parts.month,
    p1: parts.day,
    p2: String(parts.hour).padStart(2, '0'),
    p3: String(parts.minute).padStart(2, '0'),
    p4: weekdayText,
  })
})

const convertEtLocalToUtcMs = (year, month, day, hour, minute) => {
  const baseUtcMs = Date.UTC(year, month - 1, day, hour, minute, 0)
  let utcMs = baseUtcMs
  for (let i = 0; i < 4; i += 1) {
    const offsetMin = getTimeZoneOffsetMinutes(ET_TIME_ZONE, new Date(utcMs))
    const nextUtcMs = baseUtcMs - offsetMin * 60000
    if (Math.abs(nextUtcMs - utcMs) < 1000) {
      utcMs = nextUtcMs
      break
    }
    utcMs = nextUtcMs
  }
  return utcMs
}

const addDaysToYmd = (year, month, day, days) => {
  const anchor = new Date(Date.UTC(year, month - 1, day))
  anchor.setUTCDate(anchor.getUTCDate() + days)
  return {
    year: anchor.getUTCFullYear(),
    month: anchor.getUTCMonth() + 1,
    day: anchor.getUTCDate(),
  }
}

const resolveNextEtTargetDate = (referenceDate, targetHour, targetMinute) => {
  const refEt = getTimeZoneParts(referenceDate, ET_TIME_ZONE)
  let targetYmd = { year: refEt.year, month: refEt.month, day: refEt.day }
  let targetMs = convertEtLocalToUtcMs(
    targetYmd.year,
    targetYmd.month,
    targetYmd.day,
    targetHour,
    targetMinute,
  )

  // 若目标时点已过，则取下一交易日同一美东时点
  while (targetMs <= referenceDate.getTime()) {
    targetYmd = addDaysToYmd(targetYmd.year, targetYmd.month, targetYmd.day, 1)
    targetMs = convertEtLocalToUtcMs(
      targetYmd.year,
      targetYmd.month,
      targetYmd.day,
      targetHour,
      targetMinute,
    )
  }

  return new Date(targetMs)
}

const setQuickDuration = (quickKey) => {
  const target = TWBP_QUICK_TARGETS[quickKey]
  if (!target) return

  const h = Math.max(0, Number.parseInt(delayHour.value, 10) || 0)
  const m = Math.max(0, Number.parseInt(delayMinute.value, 10) || 0)
  const delayTotalMinutes = h * 60 + m

  const referenceDate = new Date(Date.now() + delayTotalMinutes * 60000)
  const targetDate = resolveNextEtTargetDate(referenceDate, target.hour, target.minute)
  const totalMinutes = Math.max(0, Math.ceil((targetDate.getTime() - referenceDate.getTime()) / 60000))

  duration.value = Math.floor(totalMinutes / 60)
  durationMinutes.value = totalMinutes % 60
}

const addDelayHour24 = () => {
  const h = Math.max(0, Number.parseInt(delayHour.value, 10) || 0)
  delayHour.value = h + 24
}

const addDurationHour24 = () => {
  const h = Math.max(0, Number.parseInt(duration.value, 10) || 0)
  duration.value = h + 24
}

const toggleSmartSplit = () => {
  isSmartSplit.value = !isSmartSplit.value
}

const twbpViewApplyPreset = (params) => {
  twbpViewRuntime.applyCommonPreset(params)
  if (!params || typeof params !== 'object') return
  const isPmPreset = isPredictionMarketMarketType(params.marketType || params.market_type)

  if (params.delayHours !== undefined && params.delayHours !== null) {
    const floatHours = parseFloat(params.delayHours) || 0
    delayHour.value = Math.floor(floatHours)
    delayMinute.value = Math.round((floatHours - Math.floor(floatHours)) * 60)
  }
  if (params.duration !== undefined && params.duration !== null) {
    const floatDuration = parseFloat(params.duration) || 0
    duration.value = Math.floor(floatDuration)
    durationMinutes.value = Math.round((floatDuration - Math.floor(floatDuration)) * 60)
  }
  if (params.orderCount !== undefined && params.orderCount !== null) {
    orderCount.value = params.orderCount
  }
  if (params.isSmartSplit !== undefined) {
    isSmartSplit.value = params.isSmartSplit === true || String(params.isSmartSplit) === 'true'
  }
  if (params.executionMode) {
    twbpExecutionType.value = params.executionMode === 'MARKET' ? 'MARKET' : 'CHASE'
  }
  if (params.insufficientFundsBehavior || params.insufficient_funds_behavior) {
    twbpInsufficientFundsBehavior.value = twbpViewNormalizeInsufficientFundsBehavior(
      params.insufficientFundsBehavior || params.insufficient_funds_behavior,
    )
  }
  if (params.twbpTailMode || params.twbp_tail_mode) {
    const mode = String(params.twbpTailMode || params.twbp_tail_mode).toUpperCase()
    if (mode === 'IGNORE_REMAINING' || mode === 'FILL_REMAINING') {
      twbpTailMode.value = mode
    }
  }
  if (params.priceRangeLower !== undefined && params.priceRangeLower !== null) {
    priceRangeLower.value = isPmPreset ? formatPmPriceText(params.priceRangeLower) : String(params.priceRangeLower)
  }
  if (params.priceRangeUpper !== undefined && params.priceRangeUpper !== null) {
    priceRangeUpper.value = isPmPreset ? formatPmPriceText(params.priceRangeUpper) : String(params.priceRangeUpper)
  }
  if (params.randomization !== undefined && params.randomization !== null) {
    randomization.value = twbpViewNormalizeRandomization(params.randomization)
  }
  const presetPmTriggerPriceType =
    params.pmTriggerPriceType ??
    params.pm_trigger_price_type ??
    params.triggerPriceType ??
    params.trigger_price_type
  if (presetPmTriggerPriceType !== undefined && presetPmTriggerPriceType !== null) {
    pmTriggerPriceType.value = normalizePmActivationPriceType(presetPmTriggerPriceType)
  }
}

watch(
  () => [props.slotConfig, props.planParams, props.mode],
  ([slotConfig, planParams, mode]) => {
    if (mode !== 'EMBEDDED') return
    twbpViewApplyPreset(planParams)
    twbpViewApplyPreset(slotConfig)
  },
  { immediate: true, deep: true },
)

watch(
  () => props.copiedTask,
  (value) => {
    if (props.mode !== 'STANDALONE' || !value) return
    twbpViewApplyPreset(value)
  },
  { immediate: true, deep: true },
)

const twbpViewSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'twbp',
        marketType: twbpViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
      reason: resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'twbp',
        marketType: twbpViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
    },
    {
      when: !isPredictionMarketMarketType(twbpViewRuntime.marketType.value),
      valid: !twbpViewRuntime.tradePairSubmitBlockedReason.value,
      reason: twbpViewRuntime.tradePairSubmitBlockedReason.value,
    },
    {
      when: isPredictionMarketMarketType(twbpViewRuntime.marketType.value),
      valid: Boolean(String(twbpViewPmForm.value.eventIdentifier || '').trim()),
      reason: tGlobal('ui.app.text.prediction_markets_fill_identifier_first'),
    },
    {
      when: isPredictionMarketMarketType(twbpViewRuntime.marketType.value),
      valid: Boolean(twbpViewPmExecutionTokenId.value),
      reason: tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'),
    },
    {
      when: isPredictionMarketMarketType(twbpViewRuntime.marketType.value),
      valid: !twbpViewPmProviderAccountMismatchReason.value,
      reason: twbpViewPmProviderAccountMismatchReason.value,
    },
    {
      valid:
        twbpViewRuntime.amount.value &&
        parseFloat(twbpViewRuntime.amount.value) > 0,
      reason: tGlobal('strategy.strategy_view_twbp.dialog.enter_valid_order_quantity'),
    },
    {
      valid:
        (parseFloat(duration.value) || 0) + (parseFloat(durationMinutes.value) || 0) / 60 > 0,
      reason: tGlobal('strategy.strategy_view_twbp.dialog.enter_valid_effective_duration'),
    },
    {
      when:
        isPredictionMarketMarketType(twbpViewRuntime.marketType.value)
          ? twbpViewLocksFixedSplit.value || !twbpViewEffectiveSmartSplit.value
          : !isSmartSplit.value,
      valid: orderCount.value && parseFloat(orderCount.value) > 0,
      reason: tGlobal('strategy.strategy_view_twbp.dialog.fill_number_batches'),
    },
    {
      valid:
        Number.isFinite(parseFloat(priceRangeLower.value)) &&
        Number.isFinite(parseFloat(priceRangeUpper.value)) &&
        parseFloat(priceRangeLower.value) >= 0 &&
        parseFloat(priceRangeUpper.value) > 0,
      reason: tGlobal('strategy.strategy_view_twbp.dialog.enter_valid_price_range'),
    },
    {
      valid:
        !Number.isFinite(parseFloat(priceRangeLower.value)) ||
        !Number.isFinite(parseFloat(priceRangeUpper.value)) ||
        parseFloat(priceRangeLower.value) < parseFloat(priceRangeUpper.value),
      reason: tGlobal('strategy.strategy_view_twbp.dialog.price_range_lower_must_less_than_upper'),
    },
  ]),
)

const twbpViewHandleSubmit = () => {
  const isPredictionMarket = isPredictionMarketMarketType(twbpViewRuntime.marketType.value)
  if (!isPredictionMarket && !twbpViewRuntime.ensureTradePairReadyForSubmit()) return

  if (!twbpViewRuntime.amount.value || parseFloat(twbpViewRuntime.amount.value) <= 0) {
    alert(tGlobal('strategy.strategy_view_twbp.dialog.enter_valid_order_quantity'))
    return
  }

  const totalDuration =
    (parseFloat(duration.value) || 0) + (parseFloat(durationMinutes.value) || 0) / 60
  if (totalDuration <= 0) {
    alert(tGlobal('strategy.strategy_view_twbp.dialog.enter_valid_effective_duration'))
    return
  }

  const pmForm = twbpViewPmForm.value
  const pmSelectedOption = resolvePmSelectedOptionFromStrategyRef(twbpStrategyRef.value)
  const twbpPmProviderIdForSubmit = isPredictionMarket
    ? resolvePredictionMarketProviderIdFromSource(
        {
          ...pmForm,
          ...(pmSelectedOption || {}),
        },
        props.selectedAccount,
      )
    : ''
  const effectiveSmartSplit = isPredictionMarket
    ? twbpPmProviderIdForSubmit !== 'polymarket' && isSmartSplit.value
    : isSmartSplit.value
  if (!effectiveSmartSplit && (!orderCount.value || parseFloat(orderCount.value) <= 0)) {
    alert(tGlobal('strategy.strategy_view_twbp.dialog.fill_number_batches'))
    return
  }

  const pmRangeLowerNumber = parsePmCentsNumber(priceRangeLower.value, { allowZero: true })
  const pmRangeUpperNumber = parsePmCentsNumber(priceRangeUpper.value, { allowHundred: true })
  const parsedRangeLower = isPredictionMarket
    ? pmRangeLowerNumber === null
      ? Number.NaN
      : Number((pmRangeLowerNumber / 100).toFixed(8))
    : parseFloat(priceRangeLower.value)
  const parsedRangeUpper = isPredictionMarket
    ? pmRangeUpperNumber === null
      ? Number.NaN
      : Number((pmRangeUpperNumber / 100).toFixed(8))
    : parseFloat(priceRangeUpper.value)
  if (
    !Number.isFinite(parsedRangeLower) ||
    !Number.isFinite(parsedRangeUpper) ||
    parsedRangeLower < 0 ||
    parsedRangeUpper <= 0
  ) {
    alert(tGlobal('strategy.strategy_view_twbp.dialog.enter_valid_price_range'))
    return
  }
  if (parsedRangeLower >= parsedRangeUpper) {
    alert(tGlobal('strategy.strategy_view_twbp.dialog.price_range_lower_must_less_than_upper'))
    return
  }

  const pmTokenId = twbpViewPmExecutionTokenId.value
  if (isPredictionMarket && !pmTokenId) {
    alert(tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'))
    return
  }
  if (isPredictionMarket && twbpViewPmProviderAccountMismatchReason.value) {
    alert(twbpViewPmProviderAccountMismatchReason.value)
    return
  }
  const pmTriggerPriceText = String(pmForm.triggerPrice ?? '').trim()
  const pmTriggerPriceNumber = pmTriggerPriceText ? parsePmCentsNumber(pmTriggerPriceText) : null
  if (pmTriggerPriceText && pmTriggerPriceNumber === null) {
    alert(tGlobal('strategy.strategy_cond.dialog.enter_valid_trigger_price'))
    return
  }
  const pmTriggerPrice =
    pmTriggerPriceNumber === null ? 0 : Number((pmTriggerPriceNumber / 100).toFixed(8))

  const executionMode =
    isPredictionMarket || twbpExecutionType.value === 'MARKET' ? 'MARKET' : 'LIMIT_CHASE'
  const timeoutBehavior = 'CANCEL'

  const payload = twbpViewRuntime.buildBasePayload('twbp', {
    executionMode,
    timeoutBehavior,
    twbpTailMode: twbpTailMode.value,
    duration: totalDuration,
    orderCount: effectiveSmartSplit ? 0 : orderCount.value,
    isSmartSplit: effectiveSmartSplit,
    insufficientFundsBehavior: twbpInsufficientFundsBehavior.value,
    insufficient_funds_behavior: twbpInsufficientFundsBehavior.value,
    randomization: twbpViewRandomizationForSubmit(randomization.value),
    priceRangeLower: parsedRangeLower,
    priceRangeUpper: parsedRangeUpper,
    delayHours: (parseFloat(delayHour.value) || 0) + (parseFloat(delayMinute.value) || 0) / 60,
    ...(isPredictionMarket
      ? {
      marketType: 'PM',
      market_type: 'PM',
      orderMode: twbpViewRuntime.orderMode.value,
      order_mode: twbpViewRuntime.orderMode.value,
      executionMode: 'MARKET',
      execution_mode: 'MARKET',
      triggerPrice: pmTriggerPrice,
      trigger_price: pmTriggerPrice,
      ...buildPmActivationPriceTypePayload(pmTriggerPriceType.value),
      ...buildPmIdentifierSubmitFields({
        form: pmForm,
        selectedOption: pmSelectedOption,
        tokenId: pmTokenId,
        selectedAccount: props.selectedAccount,
      }),
      }
    : {}),
    _meta: { optimistic: true },
  })

  if (isPredictionMarket && String(payload.side || '').trim().toUpperCase() === 'BUY') {
    payload.minNotional = PM_TWAP_FIXED_MIN_NOTIONAL
    payload.min_notional = PM_TWAP_FIXED_MIN_NOTIONAL
    payload.stepSize = PM_TWAP_FIXED_STEP_SIZE
    payload.step_size = PM_TWAP_FIXED_STEP_SIZE
  }

  const twbpPmProviderId = String(
    payload.providerId || payload.provider_id || payload.exchange || twbpPmProviderIdForSubmit,
  )
    .trim()
    .toLowerCase()
  if (
    isPredictionMarket &&
    !confirmPolymarketMarketBuyQuoteBelowMinIfNeeded({
      enabled:
        twbpPmProviderId === 'polymarket' &&
        props.mode !== 'EMBEDDED' &&
        executionMode === 'MARKET' &&
        !effectiveSmartSplit,
      selectedAccount: props.selectedAccount,
      marketType: payload.marketType,
      side: payload.side,
      orderMode: payload.orderMode,
      singleOrderAmount: Number(payload.amount) / Number(orderCount.value),
    })
  ) {
    return
  }

  if (
    isPredictionMarket &&
    !effectiveSmartSplit &&
    !twbpViewConfirmHyperliquidQuoteBelowMinIfNeeded({
      providerId: twbpPmProviderId,
      orderMode: payload.orderMode,
      singleOrderAmount: Number(payload.amount) / Number(orderCount.value),
    })
  ) {
    return
  }

  emit('submitTask', payload)
}

usePageConfigMemory('strategy:twbp', {
  'delayHour': delayHour,
  'delayMinute': delayMinute,
  'duration': duration,
  'durationMinutes': durationMinutes,
  'orderCount': orderCount,
  'isSmartSplit': isSmartSplit,
  'twbp.priceRangeLower': priceRangeLower,
  'twbp.priceRangeUpper': priceRangeUpper,
  'randomization': randomization,
  executionMethod: { source: twbpExecutionType, allowed: ['CHASE', 'MARKET'] },
  insufficientFundsBehavior: { source: twbpInsufficientFundsBehavior, allowed: ['CONTINUE', 'STOP'] },
  splitTailMode: { source: twbpTailMode, allowed: ['FILL_REMAINING', 'IGNORE_REMAINING'] },
  'pmTriggerPriceType': pmTriggerPriceType,
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategyTwbp
    ref="twbpStrategyRef"
    :mode="mode"
    :presetParams="twbpViewPresetParams"
    :lockedFields="lockedFields"
    v-model:marketType="twbpViewRuntime.marketType.value"
    v-model:spotSide="twbpViewRuntime.spotSide.value"
    v-model:futuresAction="twbpViewRuntime.futuresAction.value"
    v-model:futuresSide="twbpViewRuntime.futuresSide.value"
    v-model:delayHour="delayHour"
    v-model:delayMinute="delayMinute"
    v-model:triggerPrice="twbpViewRuntime.triggerPrice.value"
    v-model:pmTriggerPriceType="pmTriggerPriceType"
    v-model:priceRangeLower="priceRangeLower"
    v-model:priceRangeUpper="priceRangeUpper"
    v-model:symbol="twbpViewRuntime.symbol.value"
    v-model:quoteCurrency="twbpViewRuntime.quoteCurrency.value"
    v-model:orderMode="twbpViewRuntime.orderMode.value"
    v-model:twbpExecutionType="twbpExecutionType"
    v-model:twbpInsufficientFundsBehavior="twbpInsufficientFundsBehavior"
    v-model:twbpTailMode="twbpTailMode"
    v-model:amount="twbpViewRuntime.amount.value"
    v-model:duration="duration"
    v-model:durationMinutes="durationMinutes"
    v-model:orderCount="orderCount"
    v-model:randomization="randomization"
    v-model:isSmartSplit="isSmartSplit"
    :triggerCondition="twbpViewRuntime.triggerCondition.value"
    :twbpStartTimeHint="twbpStartTimeHint"
    :twbpEndTimeHint="twbpEndTimeHint"
    :suggestedSymbol="twbpViewRuntime.suggestedSymbol.value"
    :selectedAccount="selectedAccount"
    :showMaxBtn="twbpViewRuntime.showMaxBtn.value"
    :maxPosition="twbpViewRuntime.smartMaxPositionDisplay.value"
    :amountPlaceholder="mode === 'EMBEDDED' ? (slotConfig?._embeddedAmountPlaceholder ?? null) : null"
    :isFetchingPos="twbpViewRuntime.isFetchingPos.value"
    :isSubmitting="isSubmitting"
    :submitBlockedReason="twbpViewSubmitBlockedReason"
    @toggleTriggerCondition="twbpViewRuntime.toggleTriggerCondition"
    @handleTabComplete="twbpViewRuntime.handleTabComplete"
    @toggleQuote="twbpViewRuntime.toggleQuote"
    @handleAmountTab="twbpViewRuntime.handleAmountTab"
    @fillMax="twbpViewRuntime.fillMax"
    @setQuickDuration="setQuickDuration"
    @addDelayHour24="addDelayHour24"
    @addDurationHour24="addDurationHour24"
    @toggleSmartSplit="toggleSmartSplit"
    @submitTask="twbpViewHandleSubmit"
    @refreshPosition="twbpViewRuntime.refreshPosition"
  />
</template>
