<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { ref, computed, watch } from 'vue'
import StrategyTwap from '@/components/strategies/StrategyTwap.vue'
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
  isPredictionMarketMarketType,
  normalizePmActivationPriceType,
  parsePmCentsNumber,
  resolvePmExecutionTokenIdFromStrategyRef,
  resolvePmFormFromStrategyRef,
  resolvePmProviderAccountMismatchReason,
  resolvePmSelectedOptionFromStrategyRef,
  resolvePredictionMarketProviderIdFromSource,
} from '@/components/strategies/predictionMarket/pmShared'

// ===== Module: twapView =====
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

const twapViewRuntime = useStrategyRuntime(props, {
  configMemoryFields: ['marketType', 'futuresAction', 'positionSide', 'spotSide', 'orderMode', 'orderAmount', 'triggerPrice', 'triggerCondition'],
  strategyKey: 'twap',
  enablePricePolling: false,
  defaultOrderMode: 'BY_QUOTE',
  tradePairControlBehavior: {
    autoComplete: true,
    microPosition: true,
    feedReference: false,
    marketRules: false,
  },
})
useScaledGenericTriggerAutoAlign(props, twapViewRuntime, { strategyKey: 'twap' })
const cpmDirectionLock = useCpmTaskDirectionLock(props, twapViewRuntime, {
  spotLockFields: ['spotSide'],
  predictionMarketLockFields: ['futuresSide'],
})

const TWAP_RANDOMIZATION_MAX = 100
const TWAP_EXECUTION_TYPE_STORAGE_KEY = 'twap_default_exec_type'
const TWAP_INSUFFICIENT_FUNDS_BEHAVIOR_STORAGE_KEY = 'twap_default_insufficient_funds_behavior'
const TWAP_TAIL_MODE_STORAGE_KEY = 'twap_default_tail_mode'
const TWAP_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY = 'twap_pm_trigger_price_type'
const delayHour = ref(0)
const delayMinute = ref(0)
const duration = ref(0)
const durationMinutes = ref(0)
const orderCount = ref('')
const isSmartSplit = ref(true)
const TWAP_RANDOMIZATION_DEFAULT = '20'
const TWAP_ORDER_COUNT_STORAGE_KEY = 'twap_order_count'
const TWAP_SMART_SPLIT_STORAGE_KEY = 'twap_is_smart_split'
const TWAP_RANDOMIZATION_STORAGE_KEY = 'twap_randomization'
const randomization = ref(TWAP_RANDOMIZATION_DEFAULT)
const twapStrategyRef = ref(null)
const twapViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedTask
    ? props.copiedTask
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)
const twapViewPmForm = computed(() => resolvePmFormFromStrategyRef(twapStrategyRef.value))
const twapViewPmExecutionTokenId = computed(() =>
  resolvePmExecutionTokenIdFromStrategyRef(twapStrategyRef.value),
)
const twapViewPmProviderId = computed(() =>
  resolvePredictionMarketProviderIdFromSource(
    {
      ...twapViewPresetParams.value,
      ...twapViewPmForm.value,
      ...(resolvePmSelectedOptionFromStrategyRef(twapStrategyRef.value) || {}),
    },
    props.selectedAccount,
  ),
)
const twapViewLocksFixedSplit = computed(
  () => isPredictionMarketMarketType(twapViewRuntime.marketType.value) && twapViewPmProviderId.value === 'polymarket',
)
const twapViewEffectiveSmartSplit = computed(
  () => !twapViewLocksFixedSplit.value && isSmartSplit.value,
)
const twapViewPmProviderAccountMismatchReason = computed(() =>
  isPredictionMarketMarketType(twapViewRuntime.marketType.value)
    ? resolvePmProviderAccountMismatchReason({
        form: twapViewPmForm.value,
        selectedOption: resolvePmSelectedOptionFromStrategyRef(twapStrategyRef.value),
        selectedAccount: props.selectedAccount,
      })
    : '',
)
const twapExecutionType = ref(
  String(localStorage.getItem(TWAP_EXECUTION_TYPE_STORAGE_KEY) || '').trim().toUpperCase() || 'CHASE',
)
const twapInsufficientFundsBehavior = ref(
  String(localStorage.getItem(TWAP_INSUFFICIENT_FUNDS_BEHAVIOR_STORAGE_KEY) || '')
    .trim()
    .toUpperCase() === 'CONTINUE'
    ? 'CONTINUE'
    : 'STOP',
)
const twapTailMode = ref(
  String(localStorage.getItem(TWAP_TAIL_MODE_STORAGE_KEY) || '').trim().toUpperCase() || 'FILL_REMAINING',
)

const twapViewNormalizePositiveInt = (rawVal) => {
  const digits = String(rawVal ?? '').replace(/\D+/g, '')
  if (!digits) return ''
  const normalized = String(parseInt(digits, 10))
  return Number(normalized) > 0 ? normalized : ''
}

const twapViewNormalizeRandomization = (rawVal) => {
  const normalized = twapViewNormalizePositiveInt(rawVal)
  if (!normalized) return ''
  return String(Math.min(parseInt(normalized, 10), TWAP_RANDOMIZATION_MAX))
}

const twapViewRandomizationForSubmit = (rawVal) => {
  const normalized = twapViewNormalizeRandomization(rawVal)
  if (!normalized) return 0
  return parseInt(normalized, 10)
}

const twapViewNormalizeInsufficientFundsBehavior = (rawVal) =>
  String(rawVal || '').trim().toUpperCase() === 'CONTINUE' ? 'CONTINUE' : 'STOP'

const twapViewUseCache = () => typeof window !== 'undefined'

const twapViewReadStoredPmTriggerPriceType = () => {
  const saved = twapViewUseCache() ? localStorage.getItem(TWAP_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY) : ''
  return normalizePmActivationPriceType(saved)
}

const pmTriggerPriceType = ref(twapViewReadStoredPmTriggerPriceType())

const twapViewConfirmHyperliquidQuoteBelowMinIfNeeded = ({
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

const twapViewLoadPositiveInt = (key, fallback = '') => {
  if (!twapViewUseCache()) return fallback
  const cached = localStorage.getItem(key)
  if (cached === null || cached === '') return fallback
  return twapViewNormalizePositiveInt(cached) || fallback
}

const twapViewLoadBool = (key, fallback) => {
  if (!twapViewUseCache()) return fallback
  const cached = localStorage.getItem(key)
  if (cached === 'true') return true
  if (cached === 'false') return false
  return fallback
}

const twapViewLoadRandomization = () => {
  if (!twapViewUseCache()) return TWAP_RANDOMIZATION_DEFAULT
  const cached = localStorage.getItem(TWAP_RANDOMIZATION_STORAGE_KEY)
  if (cached === null) return TWAP_RANDOMIZATION_DEFAULT
  return twapViewNormalizeRandomization(cached)
}

orderCount.value = twapViewLoadPositiveInt(TWAP_ORDER_COUNT_STORAGE_KEY, '')
isSmartSplit.value = twapViewLoadBool(TWAP_SMART_SPLIT_STORAGE_KEY, true)
randomization.value = twapViewLoadRandomization()

watch(
  orderCount,
  (newVal) => {
    const normalized = twapViewNormalizePositiveInt(newVal)
    if ((newVal ?? '') !== normalized) {
      orderCount.value = normalized
      return
    }
    if (!twapViewUseCache()) return
    localStorage.setItem(TWAP_ORDER_COUNT_STORAGE_KEY, normalized)
  },
  { immediate: true },
)

watch(
  isSmartSplit,
  (newVal) => {
    if (!twapViewUseCache()) return
    localStorage.setItem(TWAP_SMART_SPLIT_STORAGE_KEY, newVal ? 'true' : 'false')
  },
  { immediate: true },
)

watch(
  randomization,
  (newVal) => {
    const normalized = twapViewNormalizeRandomization(newVal)
    if (String(newVal ?? '') !== normalized) {
      randomization.value = normalized
      return
    }
    if (!twapViewUseCache()) return
    localStorage.setItem(TWAP_RANDOMIZATION_STORAGE_KEY, String(normalized))
  },
  { immediate: true },
)

watch(
  [() => twapViewRuntime.marketType.value, pmTriggerPriceType],
  ([marketType, priceType]) => {
    const normalized = normalizePmActivationPriceType(priceType)
    if (pmTriggerPriceType.value !== normalized) {
      pmTriggerPriceType.value = normalized
      return
    }
    if (!isPredictionMarketMarketType(marketType) || !twapViewUseCache()) return
    localStorage.setItem(TWAP_PM_TRIGGER_PRICE_TYPE_STORAGE_KEY, normalized)
  },
  { immediate: true },
)

const ET_TIME_ZONE = 'America/New_York'
const TWAP_QUICK_TARGETS = Object.freeze({
  US_STOCK_OPEN: { hour: 9, minute: 30 },
  US_STOCK_CLOSE: { hour: 16, minute: 0 },
  US_STOCK_PREMARKET: { hour: 4, minute: 0 },
  US_FUTURES_OPEN: { hour: 18, minute: 0 },
})
const TWAP_LOCAL_WEEKDAY_LABEL_KEYS = Object.freeze([
  'strategy.strategy_view_twap.label.weekday_short_sunday',
  'strategy.strategy_view_twap.label.weekday_short_monday',
  'strategy.strategy_view_twap.label.weekday_short_tuesday',
  'strategy.strategy_view_twap.label.weekday_short_wednesday',
  'strategy.strategy_view_twap.label.weekday_short_thursday',
  'strategy.strategy_view_twap.label.weekday_short_friday',
  'strategy.strategy_view_twap.label.weekday_short_saturday',
])

const lockedFields = computed(() => {
  const embeddedLocks = props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : []
  return cpmDirectionLock.withCpmDirectionLockedFields(embeddedLocks)
})

const twapStartTimeHint = computed(() => {
  const h = parseInt(delayHour.value) || 0
  const m = parseInt(delayMinute.value) || 0
  if (h === 0 && m === 0) return ''

  const target = new Date(Date.now() + (h * 60 + m) * 60000)
  const parts = getDateTimePartsInAppTimeZone(target)
  if (!parts) return ''
  return tGlobal('strategy.strategy_view_twap.text.param0_slash_param1_param2_param3_start', {
    p0: parts.month,
    p1: parts.day,
    p2: String(parts.hour).padStart(2, '0'),
    p3: String(parts.minute).padStart(2, '0'),
  })
})

const twapEndTimeHint = computed(() => {
  const dH = parseInt(delayHour.value) || 0
  const dM = parseInt(delayMinute.value) || 0
  const duH = parseInt(duration.value) || 0
  const duM = parseInt(durationMinutes.value) || 0
  if (duH === 0 && duM === 0) return ''

  const target = new Date(Date.now() + ((dH + duH) * 60 + (dM + duM)) * 60000)
  const parts = getDateTimePartsInAppTimeZone(target)
  if (!parts) return ''
  const weekdayKey =
    TWAP_LOCAL_WEEKDAY_LABEL_KEYS[
      new Date(Date.UTC(parts.year, parts.month - 1, parts.day)).getUTCDay()
    ]
  const weekdayText = weekdayKey ? tGlobal(weekdayKey) : ''
  return tGlobal('strategy.strategy_view_twap.text.param0_slash_param1_param2_param3_end', {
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
  const target = TWAP_QUICK_TARGETS[quickKey]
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

const twapViewApplyPreset = (params) => {
  twapViewRuntime.applyCommonPreset(params)
  if (!params || typeof params !== 'object') return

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
    twapExecutionType.value = params.executionMode === 'MARKET' ? 'MARKET' : 'CHASE'
  }
  if (params.insufficientFundsBehavior || params.insufficient_funds_behavior) {
    twapInsufficientFundsBehavior.value = twapViewNormalizeInsufficientFundsBehavior(
      params.insufficientFundsBehavior || params.insufficient_funds_behavior,
    )
  }
  if (params.twapTailMode || params.twap_tail_mode) {
    const mode = String(params.twapTailMode || params.twap_tail_mode).toUpperCase()
    if (mode === 'IGNORE_REMAINING' || mode === 'FILL_REMAINING') {
      twapTailMode.value = mode
    }
  }
  if (params.randomization !== undefined && params.randomization !== null) {
    randomization.value = twapViewNormalizeRandomization(params.randomization)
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
    twapViewApplyPreset(planParams)
    twapViewApplyPreset(slotConfig)
  },
  { immediate: true, deep: true },
)

watch(
  () => props.copiedTask,
  (value) => {
    if (props.mode !== 'STANDALONE' || !value) return
    twapViewApplyPreset(value)
  },
  { immediate: true, deep: true },
)

const twapViewSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'twap',
        marketType: twapViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
      reason: resolvePredictionMarketStrategyBlockedReason({
        selectedAccount: props.selectedAccount,
        strategyKey: 'twap',
        marketType: twapViewRuntime.marketType.value,
        cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first'),
      }),
    },
    {
      when: !isPredictionMarketMarketType(twapViewRuntime.marketType.value),
      valid: !twapViewRuntime.tradePairSubmitBlockedReason.value,
      reason: twapViewRuntime.tradePairSubmitBlockedReason.value,
    },
    {
      when: isPredictionMarketMarketType(twapViewRuntime.marketType.value),
      valid: Boolean(String(twapViewPmForm.value.eventIdentifier || '').trim()),
      reason: tGlobal('ui.app.text.prediction_markets_fill_identifier_first'),
    },
    {
      when: isPredictionMarketMarketType(twapViewRuntime.marketType.value),
      valid: Boolean(twapViewPmExecutionTokenId.value),
      reason: tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'),
    },
    {
      when: isPredictionMarketMarketType(twapViewRuntime.marketType.value),
      valid: !twapViewPmProviderAccountMismatchReason.value,
      reason: twapViewPmProviderAccountMismatchReason.value,
    },
    {
      valid:
        twapViewRuntime.amount.value &&
        parseFloat(twapViewRuntime.amount.value) > 0,
      reason: tGlobal('strategy.strategy_view_twap.dialog.enter_valid_order_quantity'),
    },
    {
      valid:
        (parseFloat(duration.value) || 0) + (parseFloat(durationMinutes.value) || 0) / 60 > 0,
      reason: tGlobal('strategy.strategy_view_twap.dialog.enter_valid_effective_duration'),
    },
    {
      when:
        isPredictionMarketMarketType(twapViewRuntime.marketType.value)
          ? twapViewLocksFixedSplit.value || !twapViewEffectiveSmartSplit.value
          : !isSmartSplit.value,
      valid: orderCount.value && parseFloat(orderCount.value) > 0,
      reason: tGlobal('strategy.strategy_view_twap.dialog.fill_number_batches'),
    },
  ]),
)

const twapViewHandleSubmit = () => {
  const isPredictionMarket = isPredictionMarketMarketType(twapViewRuntime.marketType.value)
  if (!isPredictionMarket && !twapViewRuntime.ensureTradePairReadyForSubmit()) return

  if (!twapViewRuntime.amount.value || parseFloat(twapViewRuntime.amount.value) <= 0) {
    alert(tGlobal('strategy.strategy_view_twap.dialog.enter_valid_order_quantity'))
    return
  }

  const totalDuration =
    (parseFloat(duration.value) || 0) + (parseFloat(durationMinutes.value) || 0) / 60
  if (totalDuration <= 0) {
    alert(tGlobal('strategy.strategy_view_twap.dialog.enter_valid_effective_duration'))
    return
  }

  const pmForm = twapViewPmForm.value
  const pmSelectedOption = resolvePmSelectedOptionFromStrategyRef(twapStrategyRef.value)
  const twapPmProviderIdForSubmit = isPredictionMarket
    ? resolvePredictionMarketProviderIdFromSource(
        {
          ...pmForm,
          ...(pmSelectedOption || {}),
        },
        props.selectedAccount,
      )
    : ''
  const effectiveSmartSplit = isPredictionMarket
    ? twapPmProviderIdForSubmit !== 'polymarket' && isSmartSplit.value
    : isSmartSplit.value
  if (!effectiveSmartSplit && (!orderCount.value || parseFloat(orderCount.value) <= 0)) {
    alert(tGlobal('strategy.strategy_view_twap.dialog.fill_number_batches'))
    return
  }

  const pmTokenId = twapViewPmExecutionTokenId.value
  if (isPredictionMarket && !pmTokenId) {
    alert(tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'))
    return
  }
  if (isPredictionMarket && twapViewPmProviderAccountMismatchReason.value) {
    alert(twapViewPmProviderAccountMismatchReason.value)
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
    isPredictionMarket || twapExecutionType.value === 'MARKET' ? 'MARKET' : 'LIMIT_CHASE'
  const timeoutBehavior = 'CANCEL'

  const payload = twapViewRuntime.buildBasePayload('twap', {
    executionMode,
    timeoutBehavior,
    duration: totalDuration,
    orderCount: effectiveSmartSplit ? 0 : orderCount.value,
    isSmartSplit: effectiveSmartSplit,
    insufficientFundsBehavior: twapInsufficientFundsBehavior.value,
    insufficient_funds_behavior: twapInsufficientFundsBehavior.value,
    twapTailMode: twapTailMode.value,
    randomization: twapViewRandomizationForSubmit(randomization.value),
    delayHours: (parseFloat(delayHour.value) || 0) + (parseFloat(delayMinute.value) || 0) / 60,
    ...(isPredictionMarket
      ? {
      marketType: 'PM',
      market_type: 'PM',
      orderMode: twapViewRuntime.orderMode.value,
      order_mode: twapViewRuntime.orderMode.value,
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

  const twapPmProviderId = String(
    payload.providerId || payload.provider_id || payload.exchange || twapPmProviderIdForSubmit,
  )
    .trim()
    .toLowerCase()
  if (
    isPredictionMarket &&
    !confirmPolymarketMarketBuyQuoteBelowMinIfNeeded({
      enabled:
        twapPmProviderId === 'polymarket' &&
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
    !twapViewConfirmHyperliquidQuoteBelowMinIfNeeded({
      providerId: twapPmProviderId,
      orderMode: payload.orderMode,
      singleOrderAmount: Number(payload.amount) / Number(orderCount.value),
    })
  ) {
    return
  }

  emit('submitTask', payload)
}

usePageConfigMemory('strategy:twap', {
  'delayHour': delayHour,
  'delayMinute': delayMinute,
  'duration': duration,
  'durationMinutes': durationMinutes,
  'orderCount': orderCount,
  'isSmartSplit': isSmartSplit,
  'randomization': randomization,
  executionMethod: { source: twapExecutionType, allowed: ['CHASE', 'MARKET'] },
  insufficientFundsBehavior: { source: twapInsufficientFundsBehavior, allowed: ['CONTINUE', 'STOP'] },
  splitTailMode: { source: twapTailMode, allowed: ['FILL_REMAINING', 'IGNORE_REMAINING'] },
  'pmTriggerPriceType': pmTriggerPriceType,
}, { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })
</script>

<template>
  <StrategyTwap
    ref="twapStrategyRef"
    :mode="mode"
    :presetParams="twapViewPresetParams"
    :lockedFields="lockedFields"
    v-model:marketType="twapViewRuntime.marketType.value"
    v-model:spotSide="twapViewRuntime.spotSide.value"
    v-model:futuresAction="twapViewRuntime.futuresAction.value"
    v-model:futuresSide="twapViewRuntime.futuresSide.value"
    v-model:delayHour="delayHour"
    v-model:delayMinute="delayMinute"
    v-model:triggerPrice="twapViewRuntime.triggerPrice.value"
    v-model:pmTriggerPriceType="pmTriggerPriceType"
    v-model:symbol="twapViewRuntime.symbol.value"
    v-model:quoteCurrency="twapViewRuntime.quoteCurrency.value"
    v-model:orderMode="twapViewRuntime.orderMode.value"
    v-model:twapExecutionType="twapExecutionType"
    v-model:twapInsufficientFundsBehavior="twapInsufficientFundsBehavior"
    v-model:twapTailMode="twapTailMode"
    v-model:amount="twapViewRuntime.amount.value"
    v-model:duration="duration"
    v-model:durationMinutes="durationMinutes"
    v-model:orderCount="orderCount"
    v-model:randomization="randomization"
    v-model:isSmartSplit="isSmartSplit"
    :triggerCondition="twapViewRuntime.triggerCondition.value"
    :twapStartTimeHint="twapStartTimeHint"
    :twapEndTimeHint="twapEndTimeHint"
    :suggestedSymbol="twapViewRuntime.suggestedSymbol.value"
    :selectedAccount="selectedAccount"
    :showMaxBtn="twapViewRuntime.showMaxBtn.value"
    :maxPosition="twapViewRuntime.smartMaxPositionDisplay.value"
    :amountPlaceholder="mode === 'EMBEDDED' ? (slotConfig?._embeddedAmountPlaceholder ?? null) : null"
    :isFetchingPos="twapViewRuntime.isFetchingPos.value"
    :isSubmitting="isSubmitting"
    :submitBlockedReason="twapViewSubmitBlockedReason"
    @toggleTriggerCondition="twapViewRuntime.toggleTriggerCondition"
    @handleTabComplete="twapViewRuntime.handleTabComplete"
    @toggleQuote="twapViewRuntime.toggleQuote"
    @handleAmountTab="twapViewRuntime.handleAmountTab"
    @fillMax="twapViewRuntime.fillMax"
    @setQuickDuration="setQuickDuration"
    @addDelayHour24="addDelayHour24"
    @addDurationHour24="addDurationHour24"
    @toggleSmartSplit="toggleSmartSplit"
    @submitTask="twapViewHandleSubmit"
    @refreshPosition="twapViewRuntime.refreshPosition"
  />
</template>
