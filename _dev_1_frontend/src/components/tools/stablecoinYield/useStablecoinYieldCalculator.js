import { reactive, ref, watch } from 'vue'
import { appTimeZone } from '@/composables/app/useLocaleTimeZoneSettings'
import {
  convertAppTimeZoneLocalToUtcDate,
  getDateTimePartsInAppTimeZone,
} from '@/utils/appDateTime'

export const STABLECOIN_REWARD_TYPES = Object.freeze({
  INTEREST: 'interest',
  AIRDROP: 'airdrop',
})

export const STABLECOIN_DURATION_DISPLAY_MODES = Object.freeze({
  REMAINING: 'remaining',
  TOTAL: 'total',
})

export const STABLECOIN_DATE_PART_RULES = Object.freeze({
  year: Object.freeze({ min: 2000, max: 2099, maxLength: 4 }),
  month: Object.freeze({ min: 1, max: 12, maxLength: 2 }),
  day: Object.freeze({ min: 1, max: 31, maxLength: 2 }),
  hour: Object.freeze({ min: 0, max: 23, maxLength: 2 }),
  minute: Object.freeze({ min: 0, max: 59, maxLength: 2 }),
})

const MINUTE_MS = 60 * 1000
const DAY_MS = 24 * 60 * 60 * 1000
const DAYS_PER_YEAR = 365
const STABLECOIN_FORM_STORAGE_KEY = 'trade_utility_stablecoin_yield_form'
const DEFAULT_BASE_SYMBOLS = Object.freeze({
  targetSymbol: 'USD1',
  benchmarkSymbol: 'USDC',
  quoteSymbol: 'USDT',
})

const createDateTimeParts = () => ({
  year: '',
  month: '',
  day: '',
  hour: '',
  minute: '',
})

const hasOwn = (target, key) => Object.prototype.hasOwnProperty.call(target ?? {}, key)

const pickStoredValue = (target, key, fallbackValue) =>
  hasOwn(target, key) ? target[key] : fallbackValue

const createInitialForm = (overrides = {}) => ({
  targetSymbol: pickStoredValue(overrides, 'targetSymbol', DEFAULT_BASE_SYMBOLS.targetSymbol),
  benchmarkSymbol: pickStoredValue(
    overrides,
    'benchmarkSymbol',
    DEFAULT_BASE_SYMBOLS.benchmarkSymbol,
  ),
  quoteSymbol: pickStoredValue(overrides, 'quoteSymbol', DEFAULT_BASE_SYMBOLS.quoteSymbol),
  targetQuotePrice: pickStoredValue(overrides, 'targetQuotePrice', ''),
  targetExpectedQuotePrice: pickStoredValue(overrides, 'targetExpectedQuotePrice', ''),
  benchmarkBuyQuotePrice: pickStoredValue(overrides, 'benchmarkBuyQuotePrice', ''),
  benchmarkSellQuotePrice: pickStoredValue(overrides, 'benchmarkSellQuotePrice', ''),
  exchangeAmount: pickStoredValue(overrides, 'exchangeAmount', '1'),
  networkFeeAmount: pickStoredValue(overrides, 'networkFeeAmount', ''),
  startAt: {
    ...createDateTimeParts(),
    ...overrides.startAt,
  },
  endAt: {
    ...createDateTimeParts(),
    ...overrides.endAt,
  },
  interestStartAt: {
    ...createDateTimeParts(),
    ...overrides.interestStartAt,
  },
  redemptionAt: {
    ...createDateTimeParts(),
    ...overrides.redemptionAt,
  },
  rewardType: pickStoredValue(overrides, 'rewardType', STABLECOIN_REWARD_TYPES.INTEREST),
  officialAnnualRate: pickStoredValue(overrides, 'officialAnnualRate', ''),
  airdropTokenTotal: pickStoredValue(overrides, 'airdropTokenTotal', ''),
  airdropTokenPrice: pickStoredValue(overrides, 'airdropTokenPrice', ''),
  subscriptionCap: pickStoredValue(overrides, 'subscriptionCap', ''),
})

const normalizeSymbol = (rawValue) =>
  String(rawValue ?? '')
    .trim()
    .toUpperCase()
    .replace(/\s+/g, '')

const normalizeDateTimeDigits = (partKey, rawValue) => {
  const maxLength = STABLECOIN_DATE_PART_RULES[partKey]?.maxLength ?? 2
  return String(rawValue ?? '')
    .replace(/\D/g, '')
    .slice(0, maxLength)
}

const clampDateTimeValue = (partKey, parsedValue) => {
  const rules = STABLECOIN_DATE_PART_RULES[partKey]
  if (!rules || !Number.isFinite(parsedValue)) return Number.NaN

  return Math.min(rules.max, Math.max(rules.min, parsedValue))
}

export const sanitizeDateTimePartValue = (partKey, rawValue) => {
  const digits = normalizeDateTimeDigits(partKey, rawValue)
  const rules = STABLECOIN_DATE_PART_RULES[partKey]
  if (!rules || !digits) return digits

  if (digits.length < rules.maxLength) return digits

  const clampedValue = clampDateTimeValue(partKey, Number(digits))
  if (!Number.isFinite(clampedValue)) return ''

  return String(clampedValue).padStart(rules.maxLength, '0')
}

export const finalizeDateTimePartValue = (partKey, rawValue) => {
  const digits = normalizeDateTimeDigits(partKey, rawValue)
  const rules = STABLECOIN_DATE_PART_RULES[partKey]
  if (!rules || !digits) return ''

  const clampedValue = clampDateTimeValue(partKey, Number(digits))
  if (!Number.isFinite(clampedValue)) return ''

  if (partKey === 'year') {
    return digits.length === rules.maxLength
      ? String(clampedValue).padStart(rules.maxLength, '0')
      : digits
  }

  return String(clampedValue).padStart(rules.maxLength, '0')
}

const sanitizeStoredFormTextValue = (rawValue) => String(rawValue ?? '').trim()

const sanitizeStoredRewardType = (rawValue) =>
  rawValue === STABLECOIN_REWARD_TYPES.AIRDROP
    ? STABLECOIN_REWARD_TYPES.AIRDROP
    : STABLECOIN_REWARD_TYPES.INTEREST

const resolveEffectiveBenchmarkSymbol = (rawBenchmarkSymbol, rawQuoteSymbol) =>
  normalizeSymbol(rawBenchmarkSymbol) || normalizeSymbol(rawQuoteSymbol)

const createStoredDateTimeParts = (rawParts = {}) => ({
  year: sanitizeDateTimePartValue('year', rawParts?.year),
  month: sanitizeDateTimePartValue('month', rawParts?.month),
  day: '',
  hour: sanitizeDateTimePartValue('hour', rawParts?.hour),
  minute: sanitizeDateTimePartValue('minute', rawParts?.minute),
})

const readStoredForm = () => {
  try {
    const rawValue = localStorage.getItem(STABLECOIN_FORM_STORAGE_KEY)
    if (!rawValue) return null

    const parsed = JSON.parse(rawValue)
    const storedForm = {}

    if (hasOwn(parsed, 'targetSymbol')) {
      storedForm.targetSymbol = normalizeSymbol(parsed?.targetSymbol)
    }
    if (hasOwn(parsed, 'benchmarkSymbol')) {
      storedForm.benchmarkSymbol = normalizeSymbol(parsed?.benchmarkSymbol)
    }
    if (hasOwn(parsed, 'quoteSymbol')) {
      storedForm.quoteSymbol = normalizeSymbol(parsed?.quoteSymbol)
    }
    if (hasOwn(parsed, 'targetQuotePrice')) {
      storedForm.targetQuotePrice = sanitizeStoredFormTextValue(parsed?.targetQuotePrice)
    }
    if (hasOwn(parsed, 'targetExpectedQuotePrice')) {
      storedForm.targetExpectedQuotePrice = sanitizeStoredFormTextValue(
        parsed?.targetExpectedQuotePrice,
      )
    }
    if (hasOwn(parsed, 'benchmarkBuyQuotePrice')) {
      storedForm.benchmarkBuyQuotePrice = sanitizeStoredFormTextValue(
        parsed?.benchmarkBuyQuotePrice,
      )
    }
    if (hasOwn(parsed, 'benchmarkSellQuotePrice')) {
      storedForm.benchmarkSellQuotePrice = sanitizeStoredFormTextValue(
        parsed?.benchmarkSellQuotePrice,
      )
    }
    if (hasOwn(parsed, 'exchangeAmount')) {
      storedForm.exchangeAmount = sanitizeStoredFormTextValue(parsed?.exchangeAmount)
    }
    if (hasOwn(parsed, 'startAt')) {
      storedForm.startAt = createStoredDateTimeParts(parsed?.startAt)
    }
    if (hasOwn(parsed, 'endAt')) {
      storedForm.endAt = createStoredDateTimeParts(parsed?.endAt)
    }
    if (hasOwn(parsed, 'interestStartAt')) {
      storedForm.interestStartAt = createStoredDateTimeParts(parsed?.interestStartAt)
    }
    if (hasOwn(parsed, 'redemptionAt')) {
      storedForm.redemptionAt = createStoredDateTimeParts(parsed?.redemptionAt)
    }
    if (hasOwn(parsed, 'rewardType')) {
      storedForm.rewardType = sanitizeStoredRewardType(parsed?.rewardType)
    }
    if (hasOwn(parsed, 'officialAnnualRate')) {
      storedForm.officialAnnualRate = sanitizeStoredFormTextValue(parsed?.officialAnnualRate)
    }
    if (hasOwn(parsed, 'airdropTokenTotal')) {
      storedForm.airdropTokenTotal = sanitizeStoredFormTextValue(parsed?.airdropTokenTotal)
    }
    if (hasOwn(parsed, 'airdropTokenPrice')) {
      storedForm.airdropTokenPrice = sanitizeStoredFormTextValue(parsed?.airdropTokenPrice)
    }
    if (hasOwn(parsed, 'subscriptionCap')) {
      storedForm.subscriptionCap = sanitizeStoredFormTextValue(parsed?.subscriptionCap)
    }

    return storedForm
  } catch {
    return null
  }
}

const persistForm = (form) => {
  try {
    localStorage.setItem(
      STABLECOIN_FORM_STORAGE_KEY,
      JSON.stringify({
        targetSymbol: normalizeSymbol(form.targetSymbol),
        benchmarkSymbol: normalizeSymbol(form.benchmarkSymbol),
        quoteSymbol: normalizeSymbol(form.quoteSymbol),
        targetQuotePrice: sanitizeStoredFormTextValue(form.targetQuotePrice),
        targetExpectedQuotePrice: sanitizeStoredFormTextValue(form.targetExpectedQuotePrice),
        benchmarkBuyQuotePrice: sanitizeStoredFormTextValue(form.benchmarkBuyQuotePrice),
        benchmarkSellQuotePrice: sanitizeStoredFormTextValue(form.benchmarkSellQuotePrice),
        exchangeAmount: sanitizeStoredFormTextValue(form.exchangeAmount),
        startAt: createStoredDateTimeParts(form.startAt),
        endAt: createStoredDateTimeParts(form.endAt),
        interestStartAt: createStoredDateTimeParts(form.interestStartAt),
        redemptionAt: createStoredDateTimeParts(form.redemptionAt),
        rewardType: sanitizeStoredRewardType(form.rewardType),
        officialAnnualRate: sanitizeStoredFormTextValue(form.officialAnnualRate),
        airdropTokenTotal: sanitizeStoredFormTextValue(form.airdropTokenTotal),
        airdropTokenPrice: sanitizeStoredFormTextValue(form.airdropTokenPrice),
        subscriptionCap: sanitizeStoredFormTextValue(form.subscriptionCap),
      }),
    )
  } catch {
    return
  }
}

const parsePositiveNumber = (rawValue) => {
  const normalized = String(rawValue ?? '')
    .replace(/,/g, '')
    .trim()
  if (!normalized) return Number.NaN

  const parsed = Number(normalized)
  if (!Number.isFinite(parsed) || parsed <= 0) return Number.NaN

  return parsed
}

const parseNonNegativeNumber = (rawValue, fallbackValue = Number.NaN) => {
  const normalized = String(rawValue ?? '')
    .replace(/,/g, '')
    .trim()
  if (!normalized) return fallbackValue

  const parsed = Number(normalized)
  if (!Number.isFinite(parsed) || parsed < 0) return Number.NaN

  return parsed
}

const getConfiguredTimeZoneDateParts = (date) => getDateTimePartsInAppTimeZone(date)

export const hasAnyDateTimePartValue = (rawParts) =>
  Object.keys(STABLECOIN_DATE_PART_RULES).some((partKey) =>
    Boolean(normalizeDateTimeDigits(partKey, rawParts?.[partKey])),
  )

export const parseDateTimeParts = (rawParts) => {
  const yearRaw = normalizeDateTimeDigits('year', rawParts?.year)
  const monthRaw = normalizeDateTimeDigits('month', rawParts?.month)
  const dayRaw = normalizeDateTimeDigits('day', rawParts?.day)
  const hourRaw = normalizeDateTimeDigits('hour', rawParts?.hour)
  const minuteRaw = normalizeDateTimeDigits('minute', rawParts?.minute)

  if (!yearRaw || !monthRaw || !dayRaw || !hourRaw || !minuteRaw) return null
  if (yearRaw.length !== STABLECOIN_DATE_PART_RULES.year.maxLength) return null

  const year = Number(yearRaw)
  const month = Number(monthRaw)
  const day = Number(dayRaw)
  const hour = Number(hourRaw)
  const minute = Number(minuteRaw)

  if (
    !Number.isFinite(year) ||
    !Number.isFinite(month) ||
    !Number.isFinite(day) ||
    !Number.isFinite(hour) ||
    !Number.isFinite(minute)
  ) {
    return null
  }

  if (
    month < STABLECOIN_DATE_PART_RULES.month.min ||
    month > STABLECOIN_DATE_PART_RULES.month.max ||
    day < STABLECOIN_DATE_PART_RULES.day.min ||
    day > STABLECOIN_DATE_PART_RULES.day.max ||
    hour < STABLECOIN_DATE_PART_RULES.hour.min ||
    hour > STABLECOIN_DATE_PART_RULES.hour.max ||
    minute < STABLECOIN_DATE_PART_RULES.minute.min ||
    minute > STABLECOIN_DATE_PART_RULES.minute.max
  ) {
    return null
  }

  const parsed = convertAppTimeZoneLocalToUtcDate({
    year,
    month,
    day,
    hour,
    minute,
    second: 0,
  })
  const parsedParts = getConfiguredTimeZoneDateParts(parsed)

  if (
    !parsedParts ||
    parsedParts.year !== year ||
    parsedParts.month !== month ||
    parsedParts.day !== day ||
    parsedParts.hour !== hour ||
    parsedParts.minute !== minute
  ) {
    return null
  }

  return parsed
}

const buildDisplayResult = (baseResult, rewardDurationMs, durationMs) => {
  if (
    !baseResult ||
    !Number.isFinite(rewardDurationMs) ||
    !Number.isFinite(durationMs) ||
    rewardDurationMs < 0 ||
    durationMs < 0
  ) {
    return null
  }

  const durationDays = durationMs / DAY_MS
  const durationYears = durationDays / DAYS_PER_YEAR
  const rewardDurationDays = rewardDurationMs / DAY_MS
  const rewardDurationYears = rewardDurationDays / DAYS_PER_YEAR

  let rewardQuoteValue = baseResult.rewardQuoteValue
  let rewardBenchmarkAmount = baseResult.rewardBenchmarkAmount
  let rewardMeta = baseResult.rewardMeta
  const networkFeeAmount = Number.isFinite(baseResult.networkFeeAmount)
    ? baseResult.networkFeeAmount
    : 0
  const networkFeeQuoteValue = networkFeeAmount * baseResult.benchmarkSellQuotePrice

  if (baseResult.rewardType === STABLECOIN_REWARD_TYPES.INTEREST) {
    const officialAnnualRate = baseResult.rewardMeta?.officialAnnualRate
    const rewardTargetAmount =
      baseResult.acquiredTargetAmount * officialAnnualRate * rewardDurationYears

    rewardQuoteValue = rewardTargetAmount * baseResult.targetExpectedQuotePrice
    rewardBenchmarkAmount = rewardQuoteValue / baseResult.benchmarkSellQuotePrice
    rewardMeta = {
      ...baseResult.rewardMeta,
      rewardTargetAmount,
    }
  }

  const expectedFinalQuoteValue =
    baseResult.expectedPrincipalQuoteValue + rewardQuoteValue - networkFeeQuoteValue
  const expectedFinalBenchmarkAmount =
    baseResult.expectedPrincipalBenchmarkAmount + rewardBenchmarkAmount - networkFeeAmount
  const rewardReturn = rewardBenchmarkAmount / baseResult.initialBenchmarkAmount
  const profitAmount = expectedFinalBenchmarkAmount - baseResult.initialBenchmarkAmount
  const totalReturn = expectedFinalBenchmarkAmount / baseResult.initialBenchmarkAmount - 1
  const equivalentAnnualRate = durationYears > 0 ? totalReturn / durationYears : Number.NaN

  return {
    ...baseResult,
    rewardDurationMs,
    rewardDurationDays,
    rewardDurationYears,
    durationMs,
    durationDays,
    durationYears,
    rewardQuoteValue,
    rewardBenchmarkAmount,
    rewardReturn,
    networkFeeAmount,
    networkFeeQuoteValue,
    expectedFinalQuoteValue,
    expectedFinalBenchmarkAmount,
    profitAmount,
    totalReturn,
    equivalentAnnualRate,
    rewardMeta,
  }
}

const floorTimestampToMinute = (timestamp) => Math.floor(timestamp / MINUTE_MS) * MINUTE_MS

export const resolveStablecoinYieldDisplayResult = ({
  baseResult,
  durationMode,
  currentTimeMs,
}) => {
  if (!baseResult) return null

  const totalDurationMs = baseResult.totalDurationMs ?? baseResult.durationMs
  const totalRewardDurationMs = baseResult.rewardDurationMs ?? totalDurationMs
  if (
    durationMode !== STABLECOIN_DURATION_DISPLAY_MODES.REMAINING ||
    !Number.isFinite(currentTimeMs)
  ) {
    return buildDisplayResult(baseResult, totalRewardDurationMs, totalDurationMs)
  }

  const currentMinuteMs = floorTimestampToMinute(currentTimeMs)
  let remainingDurationMs = totalDurationMs
  let remainingRewardDurationMs = totalRewardDurationMs

  if (currentMinuteMs >= baseResult.redemptionAtMs) {
    remainingDurationMs = 0
    remainingRewardDurationMs = 0
  } else if (currentMinuteMs >= baseResult.endAtMs) {
    remainingDurationMs = baseResult.redemptionAtMs - currentMinuteMs
    remainingRewardDurationMs = 0
  } else if (currentMinuteMs > baseResult.startAtMs) {
    remainingDurationMs = baseResult.redemptionAtMs - currentMinuteMs
    if (currentMinuteMs >= baseResult.interestStartAtMs) {
      remainingRewardDurationMs = baseResult.endAtMs - currentMinuteMs
    } else {
      remainingRewardDurationMs = baseResult.endAtMs - baseResult.interestStartAtMs
    }
  }

  return buildDisplayResult(baseResult, remainingRewardDurationMs, remainingDurationMs)
}

export function useStablecoinYieldCalculator({ t, addToast }) {
  const storedForm = readStoredForm() ?? {}
  const form = reactive(createInitialForm(storedForm))
  const result = ref(null)

  const pushSmallToast = ({ titleKey, messageKey, params, type = 'warning' }) => {
    addToast({
      title: t(titleKey),
      message: t(messageKey, params),
      type,
      size: 'small',
    })
  }

  const failCalculation = ({ silent, titleKey, messageKey, params }) => {
    result.value = null

    if (!silent) {
      pushSmallToast({
        titleKey,
        messageKey,
        params,
      })
    }

    return null
  }

  const calculateYield = ({ silent = false } = {}) => {
    const dateTimeFormat = t('ui.app.text.utility_tool_stablecoin_yield_datetime_format')
    const targetSymbol = normalizeSymbol(form.targetSymbol)
    const quoteSymbol = normalizeSymbol(form.quoteSymbol)
    const benchmarkSymbol = resolveEffectiveBenchmarkSymbol(form.benchmarkSymbol, quoteSymbol)
    const hasExplicitBenchmarkSymbol = Boolean(normalizeSymbol(form.benchmarkSymbol))

    if (!targetSymbol) {
      return failCalculation({
        silent,
        titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
        messageKey: 'ui.app.text.utility_tool_stablecoin_yield_target_symbol_required',
      })
    }

    if (!quoteSymbol) {
      return failCalculation({
        silent,
        titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
        messageKey: 'ui.app.text.utility_tool_stablecoin_yield_quote_symbol_required',
      })
    }

    const exchangeAmount = parsePositiveNumber(form.exchangeAmount)
    if (!Number.isFinite(exchangeAmount)) {
      return failCalculation({
        silent,
        titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
        messageKey: 'ui.app.text.utility_tool_stablecoin_yield_exchange_amount_required',
      })
    }

    const networkFeeAmount = parseNonNegativeNumber(form.networkFeeAmount, 0)
    if (!Number.isFinite(networkFeeAmount)) {
      return failCalculation({
        silent,
        titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
        messageKey: 'ui.app.text.utility_tool_stablecoin_yield_network_fee_required',
      })
    }

    let benchmarkBuyQuotePrice = 1
    let benchmarkSellQuotePrice = 1
    if (hasExplicitBenchmarkSymbol) {
      benchmarkBuyQuotePrice = parsePositiveNumber(form.benchmarkBuyQuotePrice)
      if (!Number.isFinite(benchmarkBuyQuotePrice)) {
        return failCalculation({
          silent,
          titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
          messageKey: 'ui.app.text.utility_tool_stablecoin_yield_benchmark_buy_price_required',
        })
      }

      const rawBenchmarkSellQuotePrice = String(form.benchmarkSellQuotePrice ?? '').trim()
      if (!rawBenchmarkSellQuotePrice) {
        benchmarkSellQuotePrice = benchmarkBuyQuotePrice
      } else {
        benchmarkSellQuotePrice = parsePositiveNumber(form.benchmarkSellQuotePrice)
      }

      if (!Number.isFinite(benchmarkSellQuotePrice)) {
        return failCalculation({
          silent,
          titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
          messageKey: 'ui.app.text.utility_tool_stablecoin_yield_benchmark_sell_price_required',
        })
      }
    }

    const targetQuotePrice = parsePositiveNumber(form.targetQuotePrice)
    if (!Number.isFinite(targetQuotePrice)) {
      return failCalculation({
        silent,
        titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
        messageKey: 'ui.app.text.utility_tool_stablecoin_yield_target_price_required',
      })
    }

    const targetExpectedQuotePrice = parsePositiveNumber(form.targetExpectedQuotePrice)
    if (!Number.isFinite(targetExpectedQuotePrice)) {
      return failCalculation({
        silent,
        titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
        messageKey: 'ui.app.text.utility_tool_stablecoin_yield_target_expected_price_required',
      })
    }

    const startAt = parseDateTimeParts(form.startAt)
    if (!startAt) {
      return failCalculation({
        silent,
        titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
        messageKey: 'ui.app.text.utility_tool_stablecoin_yield_start_required',
        params: { p0: dateTimeFormat },
      })
    }

    const endAt = parseDateTimeParts(form.endAt)
    if (!endAt) {
      return failCalculation({
        silent,
        titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
        messageKey: 'ui.app.text.utility_tool_stablecoin_yield_end_required',
        params: { p0: dateTimeFormat },
      })
    }

    const parsedInterestStartAt = parseDateTimeParts(form.interestStartAt)
    const interestStartAt =
      parsedInterestStartAt &&
      parsedInterestStartAt.getTime() >= startAt.getTime() &&
      parsedInterestStartAt.getTime() < endAt.getTime()
        ? parsedInterestStartAt
        : startAt

    const parsedRedemptionAt = parseDateTimeParts(form.redemptionAt)
    const redemptionAt =
      parsedRedemptionAt && parsedRedemptionAt.getTime() > endAt.getTime()
        ? parsedRedemptionAt
        : endAt

    const rewardDurationMs = endAt.getTime() - interestStartAt.getTime()

    const totalDurationMs = redemptionAt.getTime() - startAt.getTime()
    if (totalDurationMs <= 0) {
      return failCalculation({
        silent,
        titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
        messageKey: 'ui.app.text.utility_tool_stablecoin_yield_redemption_after_start_required',
      })
    }

    const settlementWaitDurationMs = redemptionAt.getTime() - endAt.getTime()

    const durationDays = totalDurationMs / DAY_MS
    const durationYears = durationDays / DAYS_PER_YEAR
    const rewardDurationDays = rewardDurationMs / DAY_MS
    const rewardDurationYears = rewardDurationDays / DAYS_PER_YEAR
    const initialBenchmarkAmount = exchangeAmount
    const initialQuoteValue = initialBenchmarkAmount * benchmarkBuyQuotePrice
    const acquiredTargetAmount = initialQuoteValue / targetQuotePrice
    const expectedPrincipalQuoteValue = acquiredTargetAmount * targetExpectedQuotePrice

    let rewardQuoteValue = 0
    let rewardMeta = null

    if (form.rewardType === STABLECOIN_REWARD_TYPES.INTEREST) {
      const officialAnnualRatePercent = parsePositiveNumber(form.officialAnnualRate)
      if (!Number.isFinite(officialAnnualRatePercent)) {
        return failCalculation({
          silent,
          titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
          messageKey: 'ui.app.text.utility_tool_stablecoin_yield_official_apy_required',
        })
      }

      const officialAnnualRate = officialAnnualRatePercent / 100
      const rewardTargetAmount = acquiredTargetAmount * officialAnnualRate * rewardDurationYears
      rewardQuoteValue = rewardTargetAmount * targetExpectedQuotePrice
      rewardMeta = {
        officialAnnualRate,
        rewardTargetAmount,
      }
    } else {
      const airdropTokenTotal = parsePositiveNumber(form.airdropTokenTotal)
      if (!Number.isFinite(airdropTokenTotal)) {
        return failCalculation({
          silent,
          titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
          messageKey: 'ui.app.text.utility_tool_stablecoin_yield_airdrop_total_required',
        })
      }

      const airdropTokenPrice = parsePositiveNumber(form.airdropTokenPrice)
      if (!Number.isFinite(airdropTokenPrice)) {
        return failCalculation({
          silent,
          titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
          messageKey: 'ui.app.text.utility_tool_stablecoin_yield_airdrop_price_required',
        })
      }

      const subscriptionCap = parsePositiveNumber(form.subscriptionCap)
      if (!Number.isFinite(subscriptionCap)) {
        return failCalculation({
          silent,
          titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
          messageKey: 'ui.app.text.utility_tool_stablecoin_yield_subscription_cap_required',
        })
      }

      const rewardTokenAmount = (airdropTokenTotal * acquiredTargetAmount) / subscriptionCap
      rewardQuoteValue = rewardTokenAmount * airdropTokenPrice
      rewardMeta = {
        airdropTokenTotal,
        airdropTokenPrice,
        subscriptionCap,
        rewardTokenAmount,
      }
    }

    const expectedPrincipalBenchmarkAmount = expectedPrincipalQuoteValue / benchmarkSellQuotePrice
    const rewardBenchmarkAmount = rewardQuoteValue / benchmarkSellQuotePrice
    const rewardReturn = rewardBenchmarkAmount / initialBenchmarkAmount
    const networkFeeQuoteValue = networkFeeAmount * benchmarkSellQuotePrice
    const expectedFinalQuoteValue =
      expectedPrincipalQuoteValue + rewardQuoteValue - networkFeeQuoteValue
    const expectedFinalBenchmarkAmount =
      expectedPrincipalBenchmarkAmount + rewardBenchmarkAmount - networkFeeAmount
    const priceImpactAmount = expectedPrincipalBenchmarkAmount - initialBenchmarkAmount
    const profitAmount = expectedFinalBenchmarkAmount - initialBenchmarkAmount
    const priceImpactReturn = expectedPrincipalBenchmarkAmount / initialBenchmarkAmount - 1
    const totalReturn = expectedFinalBenchmarkAmount / initialBenchmarkAmount - 1
    const equivalentAnnualRate = totalReturn / durationYears

    result.value = {
      rewardType: form.rewardType,
      targetSymbol,
      benchmarkSymbol,
      quoteSymbol,
      startAtMs: startAt.getTime(),
      endAtMs: endAt.getTime(),
      interestStartAtMs: interestStartAt.getTime(),
      redemptionAtMs: redemptionAt.getTime(),
      benchmarkBuyQuotePrice,
      benchmarkSellQuotePrice,
      targetQuotePrice,
      targetExpectedQuotePrice,
      exchangeAmount,
      networkFeeAmount,
      networkFeeQuoteValue,
      initialBenchmarkAmount,
      totalDurationMs,
      rewardDurationMs,
      settlementWaitDurationMs,
      durationMs: totalDurationMs,
      durationDays,
      durationYears,
      rewardDurationDays,
      rewardDurationYears,
      acquiredTargetAmount,
      expectedPrincipalQuoteValue,
      expectedPrincipalBenchmarkAmount,
      expectedFinalQuoteValue,
      expectedFinalBenchmarkAmount,
      priceImpactAmount,
      priceImpactReturn,
      rewardQuoteValue,
      rewardBenchmarkAmount,
      rewardReturn,
      profitAmount,
      totalReturn,
      equivalentAnnualRate,
      rewardMeta,
    }

    if (!silent) {
      pushSmallToast({
        titleKey: 'ui.app.text.utility_tools_toast_generated_title',
        messageKey: 'ui.app.text.utility_tool_stablecoin_yield_generated_success',
        type: 'success',
      })
    }

    return result.value
  }

  watch(
    form,
    () => {
      persistForm(form)
      calculateYield({ silent: true })
    },
    { deep: true, immediate: true },
  )

  watch(appTimeZone, () => {
    calculateYield({ silent: true })
  })

  return {
    form,
    result,
    calculateYield,
  }
}
