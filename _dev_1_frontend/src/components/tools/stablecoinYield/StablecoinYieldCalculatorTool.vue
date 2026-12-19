<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useToast } from '@/composables/shared/useToast'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import PredictionMarketYieldCalculator from '@/components/tools/stablecoinYield/PredictionMarketYieldCalculator.vue'
import {
  getAppTimeZoneOffsetLabel,
  getDateTimePartsInAppTimeZone,
  getAppLocale,
} from '@/utils/appDateTime'
import {
  hasAnyDateTimePartValue,
  STABLECOIN_DATE_PART_RULES,
  STABLECOIN_DURATION_DISPLAY_MODES,
  STABLECOIN_REWARD_TYPES,
  finalizeDateTimePartValue,
  resolveStablecoinYieldDisplayResult,
  sanitizeDateTimePartValue,
  useStablecoinYieldCalculator,
} from '@/components/tools/stablecoinYield/useStablecoinYieldCalculator'

const DATE_PART_CONFIGS = Object.freeze({
  date: Object.freeze([
    {
      key: 'year',
      placeholderKey: 'ui.app.text.utility_tool_stablecoin_yield_date_part_year_placeholder',
      widthClass: 'is-year',
    },
    {
      key: 'month',
      placeholderKey: 'ui.app.text.utility_tool_stablecoin_yield_date_part_month_placeholder',
      widthClass: 'is-month',
    },
    {
      key: 'day',
      placeholderKey: 'ui.app.text.utility_tool_stablecoin_yield_date_part_day_placeholder',
      widthClass: 'is-day',
    },
  ]),
  time: Object.freeze([
    {
      key: 'hour',
      placeholderKey: 'ui.app.text.utility_tool_stablecoin_yield_date_part_hour_placeholder',
      widthClass: 'is-hour',
    },
    {
      key: 'minute',
      placeholderKey: 'ui.app.text.utility_tool_stablecoin_yield_date_part_minute_placeholder',
      widthClass: 'is-minute',
    },
  ]),
})

const SCHEDULE_FIELD_CONFIG_MAP = Object.freeze({
  startAt: Object.freeze({
    key: 'startAt',
    labelKey: 'ui.app.text.utility_tool_stablecoin_yield_start_label',
  }),
  endAt: Object.freeze({
    key: 'endAt',
    labelKey: 'ui.app.text.utility_tool_stablecoin_yield_end_label',
  }),
  interestStartAt: Object.freeze({
    key: 'interestStartAt',
    labelKey: 'ui.app.text.utility_tool_stablecoin_yield_interest_start_label',
  }),
  redemptionAt: Object.freeze({
    key: 'redemptionAt',
    labelKey: 'ui.app.text.utility_tool_stablecoin_yield_redemption_label',
  }),
})

const SCHEDULE_ROW_CONFIGS = Object.freeze([
  Object.freeze([SCHEDULE_FIELD_CONFIG_MAP.startAt, SCHEDULE_FIELD_CONFIG_MAP.endAt]),
  Object.freeze([
    SCHEDULE_FIELD_CONFIG_MAP.interestStartAt,
    SCHEDULE_FIELD_CONFIG_MAP.redemptionAt,
  ]),
])
const OPTIONAL_SCHEDULE_FIELD_KEYS = new Set(['interestStartAt', 'redemptionAt'])

const SCHEDULE_PART_SEQUENCE = Object.freeze(
  SCHEDULE_ROW_CONFIGS.flatMap((scheduleRow) =>
    scheduleRow.flatMap(({ key: scheduleKey }) =>
      [...DATE_PART_CONFIGS.date, ...DATE_PART_CONFIGS.time].map(({ key: partKey }) => ({
        scheduleKey,
        partKey,
      })),
    ),
  ),
)
const SCHEDULE_FIELD_PART_KEYS = Object.freeze(
  [...DATE_PART_CONFIGS.date, ...DATE_PART_CONFIGS.time].map(({ key }) => key),
)

const { t } = useI18n()
const { addToast } = useToast()
const CLOCK_TICK_MS = 1000
const YIELD_MARKET_MODES = Object.freeze({
  CRYPTO: 'crypto',
  PREDICTION: 'prediction',
})
const YIELD_MARKET_MODE_OPTIONS = Object.freeze([
  Object.freeze({
    id: 'crypto',
    value: YIELD_MARKET_MODES.CRYPTO,
    labelKey: 'ui.app.text.utility_tool_stablecoin_yield_mode_crypto',
  }),
  Object.freeze({
    id: 'prediction',
    value: YIELD_MARKET_MODES.PREDICTION,
    labelKey: 'ui.app.text.utility_tool_stablecoin_yield_mode_prediction',
  }),
])

const { form, result } = useStablecoinYieldCalculator({
  t,
  addToast,
})
const yieldMarketMode = ref(YIELD_MARKET_MODES.CRYPTO)
const durationDisplayMode = ref(STABLECOIN_DURATION_DISPLAY_MODES.REMAINING)
const currentTimeMs = ref(Date.now())
const schedulePartInputRefs = new Map()
const schedulePartSelectionSkipSet = new WeakSet()
let currentTimeTimer = null

const inputTargetSymbol = computed(
  () =>
    String(form.targetSymbol ?? '')
      .trim()
      .toUpperCase()
      .replace(/\s+/g, '') || 'USD1',
)
const rawBenchmarkSymbol = computed(() =>
  String(form.benchmarkSymbol ?? '')
    .trim()
    .toUpperCase()
    .replace(/\s+/g, ''),
)
const inputQuoteSymbol = computed(
  () =>
    String(form.quoteSymbol ?? '')
      .trim()
      .toUpperCase()
      .replace(/\s+/g, '') || 'USDT',
)
const effectiveBenchmarkInputSymbol = computed(
  () => rawBenchmarkSymbol.value || inputQuoteSymbol.value,
)
const hasExplicitBenchmarkSymbol = computed(() => Boolean(rawBenchmarkSymbol.value))
const benchmarkSymbolForDisplay = computed(
  () =>
    displayResult.value?.benchmarkSymbol ||
    result.value?.benchmarkSymbol ||
    effectiveBenchmarkInputSymbol.value,
)
const benchmarkSymbolPlaceholder = computed(() =>
  t('ui.app.text.utility_tool_stablecoin_yield_benchmark_symbol_empty_placeholder', {
    p0: inputQuoteSymbol.value,
  }),
)
const targetPriceLabel = computed(() =>
  t('ui.app.text.utility_tool_stablecoin_yield_pair_exchange_average_label', {
    p0: inputTargetSymbol.value,
    p1: inputQuoteSymbol.value,
  }),
)
const benchmarkBuyPriceLabel = computed(() =>
  t('ui.app.text.utility_tool_stablecoin_yield_benchmark_buy_price_label', {
    p0: inputTargetSymbol.value,
    p1: rawBenchmarkSymbol.value,
    p2: inputQuoteSymbol.value,
  }),
)
const benchmarkSellPricePlaceholder = computed(() => {
  const buyPriceValue = String(form.benchmarkBuyQuotePrice ?? '').trim()
  if (!buyPriceValue) return ''

  return t('ui.app.text.utility_tool_stablecoin_yield_follow_buy_price_placeholder', {
    p0: buyPriceValue,
  })
})
const benchmarkSellPriceLabel = computed(() =>
  t('ui.app.text.utility_tool_stablecoin_yield_benchmark_sell_price_label', {
    p0: inputTargetSymbol.value,
    p1: rawBenchmarkSymbol.value,
    p2: inputQuoteSymbol.value,
  }),
)
const targetExpectedPriceLabel = computed(() =>
  t('ui.app.text.utility_tool_stablecoin_yield_pair_expected_price_label', {
    p0: inputTargetSymbol.value,
    p1: inputQuoteSymbol.value,
  }),
)
const exchangeAmountSymbol = computed(() => effectiveBenchmarkInputSymbol.value)
const networkFeeSymbol = computed(() => effectiveBenchmarkInputSymbol.value)
const subscriptionCapLabel = computed(() =>
  t('ui.app.text.utility_tool_stablecoin_yield_subscription_cap_dynamic_label', {
    p0: inputTargetSymbol.value,
  }),
)
const isAirdropReward = computed(() => form.rewardType === STABLECOIN_REWARD_TYPES.AIRDROP)
const isPredictionYieldMode = computed(() => yieldMarketMode.value === YIELD_MARKET_MODES.PREDICTION)

const displayResult = computed(() =>
  resolveStablecoinYieldDisplayResult({
    baseResult: result.value,
    durationMode: durationDisplayMode.value,
    currentTimeMs: currentTimeMs.value,
  }),
)

const currentRewardTypeLabel = computed(() =>
  t(
    !isAirdropReward.value
      ? 'ui.app.text.utility_tool_stablecoin_yield_reward_type_interest'
      : 'ui.app.text.utility_tool_stablecoin_yield_reward_type_airdrop',
  ),
)

const toggleRewardType = () => {
  form.rewardType =
    form.rewardType === STABLECOIN_REWARD_TYPES.INTEREST
      ? STABLECOIN_REWARD_TYPES.AIRDROP
      : STABLECOIN_REWARD_TYPES.INTEREST
}

const toggleDurationDisplayMode = () => {
  durationDisplayMode.value =
    durationDisplayMode.value === STABLECOIN_DURATION_DISPLAY_MODES.REMAINING
      ? STABLECOIN_DURATION_DISPLAY_MODES.TOTAL
      : STABLECOIN_DURATION_DISPLAY_MODES.REMAINING
}

const formatThousandsValue = (rawValue) => {
  const sanitized = String(rawValue ?? '')
    .replace(/,/g, '')
    .replace(/[^\d.]/g, '')

  if (!sanitized) return ''

  const [integerPartRaw = '', ...decimalParts] = sanitized.split('.')
  const integerPart = integerPartRaw.replace(/^0+(?=\d)/, '') || integerPartRaw || '0'
  const decimalPart = decimalParts.join('')
  const formattedIntegerPart = integerPart.replace(/\B(?=(\d{3})+(?!\d))/g, ',')

  return decimalParts.length ? `${formattedIntegerPart}.${decimalPart}` : formattedIntegerPart
}

const updateFormattedNumberField = (field, event) => {
  form[field] = formatThousandsValue(event.target.value)
}

form.subscriptionCap = formatThousandsValue(form.subscriptionCap)
form.airdropTokenTotal = formatThousandsValue(form.airdropTokenTotal)

const finalizeDatePart = (target, partKey) => {
  target[partKey] = finalizeDateTimePartValue(partKey, target[partKey])
}

const getDatePartMaxLength = (partKey) => STABLECOIN_DATE_PART_RULES[partKey]?.maxLength ?? 2

const isOptionalScheduleFieldPartiallyFilled = (scheduleKey) => {
  if (!OPTIONAL_SCHEDULE_FIELD_KEYS.has(scheduleKey)) return false

  const scheduleParts = form[scheduleKey]
  if (!hasAnyDateTimePartValue(scheduleParts)) return false

  return Object.keys(STABLECOIN_DATE_PART_RULES).some((partKey) => {
    const partLength = String(scheduleParts?.[partKey] ?? '').replace(/\D/g, '').length

    return partLength < getDatePartMaxLength(partKey)
  })
}

const getSchedulePartRefKey = (scheduleKey, partKey) => `${scheduleKey}:${partKey}`

const setSchedulePartInputRef = (scheduleKey, partKey, element) => {
  const refKey = getSchedulePartRefKey(scheduleKey, partKey)

  if (element) {
    schedulePartInputRefs.set(refKey, element)
    return
  }

  schedulePartInputRefs.delete(refKey)
}

const selectInputElementContent = (inputElement) => {
  if (!inputElement) return

  window.requestAnimationFrame(() => {
    inputElement.select()
  })
}

const handleSchedulePartSelect = (event) => {
  const inputElement = event.target
  if (inputElement && schedulePartSelectionSkipSet.has(inputElement)) {
    schedulePartSelectionSkipSet.delete(inputElement)
    return
  }

  selectInputElementContent(inputElement)
}

const getSchedulePartSequenceIndex = (scheduleKey, partKey) =>
  SCHEDULE_PART_SEQUENCE.findIndex(
    (item) => item.scheduleKey === scheduleKey && item.partKey === partKey,
  )

const focusSchedulePartByIndex = (targetIndex) => {
  if (targetIndex < 0 || targetIndex >= SCHEDULE_PART_SEQUENCE.length) return

  const targetPart = SCHEDULE_PART_SEQUENCE[targetIndex]
  const nextInput = schedulePartInputRefs.get(
    getSchedulePartRefKey(targetPart.scheduleKey, targetPart.partKey),
  )
  if (!nextInput) return

  window.requestAnimationFrame(() => {
    nextInput.focus()
    nextInput.select()
  })
}

const focusSchedulePartAtEnd = (scheduleKey, partKey) => {
  const inputElement = schedulePartInputRefs.get(getSchedulePartRefKey(scheduleKey, partKey))
  if (!inputElement) return false

  window.requestAnimationFrame(() => {
    schedulePartSelectionSkipSet.add(inputElement)
    inputElement.focus()

    const caretIndex = String(inputElement.value ?? '').length
    inputElement.setSelectionRange(caretIndex, caretIndex)
  })

  return true
}

const focusNextSchedulePart = (scheduleKey, partKey) => {
  const currentIndex = getSchedulePartSequenceIndex(scheduleKey, partKey)
  if (currentIndex < 0 || currentIndex >= SCHEDULE_PART_SEQUENCE.length - 1) return

  focusSchedulePartByIndex(currentIndex + 1)
}

const hasNextSchedulePart = (scheduleKey, partKey) => {
  const currentIndex = getSchedulePartSequenceIndex(scheduleKey, partKey)
  return currentIndex >= 0 && currentIndex < SCHEDULE_PART_SEQUENCE.length - 1
}

const focusRelativeSchedulePart = (scheduleKey, partKey, offset) => {
  const currentIndex = getSchedulePartSequenceIndex(scheduleKey, partKey)
  const totalParts = SCHEDULE_PART_SEQUENCE.length
  if (currentIndex < 0 || !totalParts || !offset) return

  const targetIndex = (currentIndex + offset + totalParts) % totalParts
  focusSchedulePartByIndex(targetIndex)
}

const handleSchedulePartArrowNavigation = (scheduleKey, partKey, event) => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
  if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return

  event.preventDefault()
  focusRelativeSchedulePart(scheduleKey, partKey, event.key === 'ArrowRight' ? 1 : -1)
}

const getPreviousScheduleFieldPartKey = (partKey) => {
  const currentIndex = SCHEDULE_FIELD_PART_KEYS.indexOf(partKey)
  if (currentIndex <= 0) return ''

  return SCHEDULE_FIELD_PART_KEYS[currentIndex - 1]
}

const handleSchedulePartBackspaceNavigation = (scheduleKey, partKey, event) => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
  if (event.key !== 'Backspace') return

  const inputElement = event.target
  if (String(inputElement?.value ?? '') !== '') return

  const previousPartKey = getPreviousScheduleFieldPartKey(partKey)
  if (!previousPartKey) return
  if (!focusSchedulePartAtEnd(scheduleKey, previousPartKey)) return

  event.preventDefault()
}

const handleSchedulePartKeydown = (scheduleKey, partKey, event) => {
  handleSchedulePartBackspaceNavigation(scheduleKey, partKey, event)
  if (event.defaultPrevented) return

  handleSchedulePartArrowNavigation(scheduleKey, partKey, event)
}

const handleSchedulePartTabNavigation = (scheduleKey, partKey, event) => {
  if (event.shiftKey || event.altKey || event.ctrlKey || event.metaKey) return
  if (!hasNextSchedulePart(scheduleKey, partKey)) return

  event.preventDefault()
  focusNextSchedulePart(scheduleKey, partKey)
}

const updateDatePart = (scheduleKey, target, partKey, event) => {
  const nextValue = sanitizeDateTimePartValue(partKey, event.target.value)
  target[partKey] = nextValue

  if (nextValue.length >= getDatePartMaxLength(partKey)) {
    focusNextSchedulePart(scheduleKey, partKey)
  }
}

const formatNumber = (value, maximumFractionDigits = 8, minimumFractionDigits = 0) => {
  if (!Number.isFinite(value)) return '--'

  return new Intl.NumberFormat(getAppLocale(), {
    minimumFractionDigits,
    maximumFractionDigits,
  }).format(value)
}

const formatPercent = (value, maximumFractionDigits = 4) => {
  if (!Number.isFinite(value)) return '--'

  return `${new Intl.NumberFormat(getAppLocale(), {
    minimumFractionDigits: 0,
    maximumFractionDigits,
    signDisplay: 'exceptZero',
  }).format(value * 100)}%`
}

const formatDuration = (durationMs) => {
  if (!Number.isFinite(durationMs) || durationMs <= 0) return '--'

  const totalMinutes = Math.round(durationMs / 60000)
  const days = Math.floor(totalMinutes / 1440)
  const hours = Math.floor((totalMinutes % 1440) / 60)
  const minutes = totalMinutes % 60
  const parts = []

  if (days) parts.push(t('ui.app.text.utility_tool_stablecoin_yield_duration_days', { p0: days }))
  if (hours)
    parts.push(t('ui.app.text.utility_tool_stablecoin_yield_duration_hours', { p0: hours }))
  if (minutes || !parts.length) {
    parts.push(t('ui.app.text.utility_tool_stablecoin_yield_duration_minutes', { p0: minutes }))
  }

  return parts.join(' ')
}

const resultSummaryText = computed(() => {
  if (!displayResult.value) return '--'

  return formatPercent(displayResult.value.equivalentAnnualRate)
})

const resultSummarySuffix = computed(() =>
  t('ui.app.text.utility_tool_stablecoin_yield_summary_suffix', {
    p0: benchmarkSymbolForDisplay.value,
  }),
)

const getReturnClass = (value) => ({
  'is-positive': Number.isFinite(value) && value > 0,
  'is-negative': Number.isFinite(value) && value < 0,
})

const formatSignedNumber = (value, maximumFractionDigits = 2) => {
  if (!Number.isFinite(value)) return '--'

  return new Intl.NumberFormat(getAppLocale(), {
    minimumFractionDigits: maximumFractionDigits,
    maximumFractionDigits,
    signDisplay: 'exceptZero',
  }).format(value)
}

const extractDateTimeParts = (timestamp) => {
  const parts = getDateTimePartsInAppTimeZone(timestamp)
  if (!parts) return {}

  return {
    year: String(parts.year ?? '--'),
    month: String(parts.month ?? '--').padStart(2, '0'),
    day: String(parts.day ?? '--').padStart(2, '0'),
    hour: String(parts.hour ?? '--').padStart(2, '0'),
    minute: String(parts.minute ?? '--').padStart(2, '0'),
    second: String(parts.second ?? '--').padStart(2, '0'),
  }
}

const currentTimeText = computed(() => {
  const parts = extractDateTimeParts(currentTimeMs.value)
  const text = t('ui.app.text.utility_tool_stablecoin_yield_current_time_value', {
    p0: parts.year ?? '--',
    p1: parts.month ?? '--',
    p2: parts.day ?? '--',
    p3: parts.hour ?? '--',
    p4: parts.minute ?? '--',
    p5: parts.second ?? '--',
  })
  return `${text} [${getAppTimeZoneOffsetLabel(currentTimeMs.value)}]`
})

const durationMetricLabel = computed(() =>
  t(
    durationDisplayMode.value === STABLECOIN_DURATION_DISPLAY_MODES.REMAINING
      ? 'ui.app.text.utility_tool_stablecoin_yield_remaining_duration_label'
      : 'ui.app.text.utility_tool_stablecoin_yield_total_duration_label',
  ),
)

onMounted(() => {
  currentTimeTimer = window.setInterval(() => {
    currentTimeMs.value = Date.now()
  }, CLOCK_TICK_MS)
})

onBeforeUnmount(() => {
  if (currentTimeTimer !== null) {
    window.clearInterval(currentTimeTimer)
    currentTimeTimer = null
  }
})
</script>

<template>
  <section class="trade-panel stablecoin-yield-tool">
    <header class="stablecoin-yield-tool__toolbar">
      <div class="stablecoin-yield-tool__title-block">
        <div class="stablecoin-yield-tool__title-row">
          <h2 class="utility-tool-title">
            {{ $t('ui.app.text.utility_tool_stablecoin_yield_title') }}
          </h2>
          <InfoIcon width="420px">
            <div class="tt-desc">
              {{ $t('ui.app.text.utility_tool_stablecoin_yield_description') }}
            </div>
          </InfoIcon>
        </div>
      </div>
      <div class="stablecoin-yield-tool__market-toggle" role="radiogroup">
        <template v-for="option in YIELD_MARKET_MODE_OPTIONS" :key="option.id">
          <input
            :id="`stablecoin-yield-mode-${option.id}`"
            v-model="yieldMarketMode"
            class="stablecoin-yield-tool__market-toggle-input"
            type="radio"
            name="stablecoin-yield-mode"
            :value="option.value"
          />
          <label
            :for="`stablecoin-yield-mode-${option.id}`"
            class="stablecoin-yield-tool__market-toggle-option"
            :class="`stablecoin-yield-tool__market-toggle-option--${option.id}`"
          >
            {{ $t(option.labelKey) }}
          </label>
        </template>
      </div>
    </header>

    <PredictionMarketYieldCalculator v-if="isPredictionYieldMode" />

    <template v-else>
    <section class="stablecoin-yield-tool__section">
      <div class="stablecoin-yield-tool__section-title">
        {{ $t('ui.app.text.utility_tool_stablecoin_yield_section_symbols') }}
      </div>
      <div class="stablecoin-yield-tool__row">
        <div class="form-item-group stablecoin-yield-tool__field">
          <label>{{ $t('ui.app.text.utility_tool_stablecoin_yield_target_symbol_label') }}</label>
          <div class="input-wrapper">
            <input
              v-model.trim="form.targetSymbol"
              type="text"
              class="no-border symbol-input"
              spellcheck="false"
            />
          </div>
        </div>

        <div class="form-item-group stablecoin-yield-tool__field">
          <label>{{ $t('ui.app.text.utility_tool_stablecoin_yield_quote_symbol_label') }}</label>
          <div class="input-wrapper">
            <input
              v-model.trim="form.quoteSymbol"
              type="text"
              class="no-border symbol-input"
              spellcheck="false"
            />
          </div>
        </div>

        <div class="form-item-group stablecoin-yield-tool__field">
          <label>{{
            $t('ui.app.text.utility_tool_stablecoin_yield_benchmark_symbol_label')
          }}</label>
          <div class="input-wrapper">
            <input
              v-model.trim="form.benchmarkSymbol"
              type="text"
              class="no-border symbol-input"
              spellcheck="false"
              :placeholder="benchmarkSymbolPlaceholder"
            />
          </div>
        </div>
      </div>
    </section>

    <section class="stablecoin-yield-tool__section">
      <div class="stablecoin-yield-tool__section-title">
        {{ $t('ui.app.text.utility_tool_stablecoin_yield_section_prices') }}
      </div>
      <div class="stablecoin-yield-tool__row">
        <div class="form-item-group stablecoin-yield-tool__field">
          <label>{{ $t('ui.app.text.utility_tool_stablecoin_yield_exchange_cost_label') }}</label>
          <div class="input-wrapper stablecoin-yield-tool__input-with-suffix">
            <input
              v-model.trim="form.exchangeAmount"
              v-number-input
              type="number"
              min="0"
              step="any"
              class="no-border"
            />
            <span class="stablecoin-yield-tool__input-suffix">{{ exchangeAmountSymbol }}</span>
          </div>
        </div>

        <div class="form-item-group stablecoin-yield-tool__field">
          <label>{{ targetPriceLabel }}</label>
          <div class="input-wrapper">
            <input
              v-model.trim="form.targetQuotePrice"
              v-number-input
              type="number"
              min="0"
              step="any"
              class="no-border"
            />
          </div>
        </div>

        <div class="form-item-group stablecoin-yield-tool__field">
          <label>{{ targetExpectedPriceLabel }}</label>
          <div class="input-wrapper">
            <input
              v-model.trim="form.targetExpectedQuotePrice"
              v-number-input
              type="number"
              min="0"
              step="any"
              class="no-border"
            />
          </div>
        </div>
      </div>

      <div class="stablecoin-yield-tool__row stablecoin-yield-tool__row--prices-secondary">
        <div v-if="hasExplicitBenchmarkSymbol" class="form-item-group stablecoin-yield-tool__field">
          <label>{{ benchmarkBuyPriceLabel }}</label>
          <div class="input-wrapper">
            <input
              v-model.trim="form.benchmarkBuyQuotePrice"
              v-number-input
              type="number"
              min="0"
              step="any"
              class="no-border"
            />
          </div>
        </div>
        <div
          v-else
          class="form-item-group stablecoin-yield-tool__field stablecoin-yield-tool__field--ghost"
          aria-hidden="true"
        ></div>

        <div v-if="hasExplicitBenchmarkSymbol" class="form-item-group stablecoin-yield-tool__field">
          <label>{{ benchmarkSellPriceLabel }}</label>
          <div class="input-wrapper">
            <input
              v-model.trim="form.benchmarkSellQuotePrice"
              v-number-input
              type="number"
              min="0"
              step="any"
              class="no-border"
              :placeholder="benchmarkSellPricePlaceholder"
            />
          </div>
        </div>
        <div
          v-else
          class="form-item-group stablecoin-yield-tool__field stablecoin-yield-tool__field--ghost"
          aria-hidden="true"
        ></div>

        <div class="form-item-group stablecoin-yield-tool__field">
          <label>{{ $t('ui.app.text.utility_tool_stablecoin_yield_network_fee_label') }}</label>
          <div class="input-wrapper stablecoin-yield-tool__input-with-suffix">
            <input
              v-model.trim="form.networkFeeAmount"
              v-number-input
              type="number"
              min="0"
              step="any"
              class="no-border"
            />
            <span class="stablecoin-yield-tool__input-suffix">{{ networkFeeSymbol }}</span>
          </div>
        </div>
      </div>
    </section>

    <section class="stablecoin-yield-tool__section">
      <div class="stablecoin-yield-tool__section-heading">
        <div class="stablecoin-yield-tool__section-title">
          {{ $t('ui.app.text.utility_tool_stablecoin_yield_section_schedule') }}
        </div>
        <div class="stablecoin-yield-tool__section-meta">
          {{ currentTimeText }}
        </div>
      </div>
      <div
        v-for="(scheduleRow, rowIndex) in SCHEDULE_ROW_CONFIGS"
        :key="`schedule-row-${rowIndex}`"
        class="stablecoin-yield-tool__row stablecoin-yield-tool__row--time"
      >
        <div
          v-for="scheduleField in scheduleRow"
          :key="scheduleField.key"
          class="form-item-group stablecoin-yield-tool__time-block"
          :class="{
            'is-incomplete': isOptionalScheduleFieldPartiallyFilled(scheduleField.key),
          }"
        >
          <label>{{ $t(scheduleField.labelKey) }}</label>
          <div class="stablecoin-yield-tool__time-inputs">
            <div
              class="input-wrapper stablecoin-yield-tool__time-group stablecoin-yield-tool__time-group--date"
              :class="{ 'input-error': isOptionalScheduleFieldPartiallyFilled(scheduleField.key) }"
            >
              <template
                v-for="(part, index) in DATE_PART_CONFIGS.date"
                :key="`${scheduleField.key}-${part.key}`"
              >
                <div class="stablecoin-yield-tool__time-cell" :class="part.widthClass">
                  <input
                    :ref="
                      (element) => setSchedulePartInputRef(scheduleField.key, part.key, element)
                    "
                    :value="form[scheduleField.key][part.key]"
                    type="text"
                    class="no-border stablecoin-yield-tool__time-cell-input"
                    inputmode="numeric"
                    autocomplete="off"
                    spellcheck="false"
                    :maxlength="getDatePartMaxLength(part.key)"
                    :placeholder="$t(part.placeholderKey)"
                    @focus="handleSchedulePartSelect"
                    @click="handleSchedulePartSelect"
                    @keydown.tab="
                      handleSchedulePartTabNavigation(scheduleField.key, part.key, $event)
                    "
                    @keydown="
                      handleSchedulePartKeydown(scheduleField.key, part.key, $event)
                    "
                    @input="
                      updateDatePart(scheduleField.key, form[scheduleField.key], part.key, $event)
                    "
                    @blur="finalizeDatePart(form[scheduleField.key], part.key)"
                  />
                </div>
                <span
                  v-if="index < DATE_PART_CONFIGS.date.length - 1"
                  :key="`${scheduleField.key}-${part.key}-divider`"
                  class="stablecoin-yield-tool__time-divider"
                />
              </template>
            </div>

            <div
              class="input-wrapper stablecoin-yield-tool__time-group stablecoin-yield-tool__time-group--clock"
              :class="{ 'input-error': isOptionalScheduleFieldPartiallyFilled(scheduleField.key) }"
            >
              <template
                v-for="(part, index) in DATE_PART_CONFIGS.time"
                :key="`${scheduleField.key}-clock-${part.key}`"
              >
                <div class="stablecoin-yield-tool__time-cell" :class="part.widthClass">
                  <input
                    :ref="
                      (element) => setSchedulePartInputRef(scheduleField.key, part.key, element)
                    "
                    :value="form[scheduleField.key][part.key]"
                    type="text"
                    class="no-border stablecoin-yield-tool__time-cell-input"
                    inputmode="numeric"
                    autocomplete="off"
                    spellcheck="false"
                    :maxlength="getDatePartMaxLength(part.key)"
                    :placeholder="$t(part.placeholderKey)"
                    @focus="handleSchedulePartSelect"
                    @click="handleSchedulePartSelect"
                    @keydown.tab="
                      handleSchedulePartTabNavigation(scheduleField.key, part.key, $event)
                    "
                    @keydown="
                      handleSchedulePartKeydown(scheduleField.key, part.key, $event)
                    "
                    @input="
                      updateDatePart(scheduleField.key, form[scheduleField.key], part.key, $event)
                    "
                    @blur="finalizeDatePart(form[scheduleField.key], part.key)"
                  />
                </div>
                <span
                  v-if="index < DATE_PART_CONFIGS.time.length - 1"
                  :key="`${scheduleField.key}-clock-${part.key}-divider`"
                  class="stablecoin-yield-tool__time-divider"
                />
              </template>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="stablecoin-yield-tool__section">
      <div class="stablecoin-yield-tool__section-title">
        {{ $t('ui.app.text.utility_tool_stablecoin_yield_section_reward') }}
      </div>

      <div class="stablecoin-yield-tool__reward-layout" :class="{ 'is-airdrop': isAirdropReward }">
        <div class="stablecoin-yield-tool__reward-fields">
          <div class="stablecoin-yield-tool__row stablecoin-yield-tool__row--reward">
            <button
              type="button"
              class="stablecoin-yield-tool__type-toggle"
              @click="toggleRewardType"
            >
              <span class="stablecoin-yield-tool__type-toggle-title">
                {{ currentRewardTypeLabel }}
              </span>
            </button>

            <div
              v-if="!isAirdropReward"
              class="form-item-group stablecoin-yield-tool__field stablecoin-yield-tool__field--control"
            >
              <label>{{
                $t('ui.app.text.utility_tool_stablecoin_yield_official_apy_label')
              }}</label>
              <div class="input-wrapper stablecoin-yield-tool__input-with-suffix">
                <input
                  v-model.trim="form.officialAnnualRate"
                  v-number-input
                  type="number"
                  min="0"
                  step="any"
                  class="no-border"
                />
                <span class="stablecoin-yield-tool__input-suffix">%</span>
              </div>
            </div>

            <div
              v-else
              class="form-item-group stablecoin-yield-tool__field stablecoin-yield-tool__field--control"
            >
              <label>{{
                $t('ui.app.text.utility_tool_stablecoin_yield_airdrop_price_label')
              }}</label>
              <div class="input-wrapper">
                <input
                  v-model.trim="form.airdropTokenPrice"
                  v-number-input
                  type="number"
                  min="0"
                  step="any"
                  class="no-border"
                />
              </div>
            </div>
          </div>

          <div
            v-if="isAirdropReward"
            class="stablecoin-yield-tool__row stablecoin-yield-tool__row--reward"
          >
            <div
              class="form-item-group stablecoin-yield-tool__field stablecoin-yield-tool__field--control"
            >
              <label>{{ subscriptionCapLabel }}</label>
              <div class="input-wrapper">
                <input
                  :value="form.subscriptionCap"
                  type="text"
                  inputmode="decimal"
                  class="no-border"
                  @input="updateFormattedNumberField('subscriptionCap', $event)"
                />
              </div>
            </div>

            <div
              class="form-item-group stablecoin-yield-tool__field stablecoin-yield-tool__field--control"
            >
              <label>{{
                $t('ui.app.text.utility_tool_stablecoin_yield_airdrop_total_label')
              }}</label>
              <div class="input-wrapper">
                <input
                  :value="form.airdropTokenTotal"
                  type="text"
                  inputmode="decimal"
                  class="no-border"
                  @input="updateFormattedNumberField('airdropTokenTotal', $event)"
                />
              </div>
            </div>
          </div>
        </div>

        <div
          class="form-item-group stablecoin-yield-tool__summary-panel"
          :class="{ 'is-airdrop': isAirdropReward }"
        >
          <label>{{ $t('ui.app.text.utility_tool_stablecoin_yield_result_label') }}</label>
          <div class="stablecoin-yield-tool__summary-box">
            <div class="stablecoin-yield-tool__result-inline-value">
              <template v-if="displayResult">
                <span class="stablecoin-yield-tool__result-inline-text">
                  {{ $t('ui.app.text.utility_tool_stablecoin_yield_summary_prefix') }}
                </span>
                <span
                  class="stablecoin-yield-tool__result-inline-rate"
                  :class="getReturnClass(displayResult.equivalentAnnualRate)"
                >
                  {{ resultSummaryText }}
                </span>
                <span class="stablecoin-yield-tool__result-inline-text">
                  {{ resultSummarySuffix }}
                </span>
              </template>
              <template v-else>--</template>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section
      v-if="displayResult"
      class="stablecoin-yield-tool__section stablecoin-yield-tool__section--result"
    >
      <div class="stablecoin-yield-tool__metrics">
        <button
          type="button"
          class="stablecoin-yield-tool__metric-card stablecoin-yield-tool__metric-card--interactive"
          @click="toggleDurationDisplayMode"
        >
          <div class="stablecoin-yield-tool__metric-label">
            {{ durationMetricLabel }}
          </div>
          <div class="stablecoin-yield-tool__metric-value">
            {{ formatDuration(displayResult.durationMs) }}
          </div>
        </button>

        <article class="stablecoin-yield-tool__metric-card">
          <div class="stablecoin-yield-tool__metric-label">
            {{ $t('ui.app.text.utility_tool_stablecoin_yield_expected_final_amount_label') }}
          </div>
          <div class="stablecoin-yield-tool__metric-value">
            {{ formatNumber(displayResult.expectedFinalBenchmarkAmount, 2, 2) }}
            {{ benchmarkSymbolForDisplay }}
          </div>
        </article>

        <article class="stablecoin-yield-tool__metric-card">
          <div class="stablecoin-yield-tool__metric-label">
            {{ $t('ui.app.text.utility_tool_stablecoin_yield_price_impact_label') }}
          </div>
          <div
            class="stablecoin-yield-tool__metric-value stablecoin-yield-tool__metric-value--stacked"
            :class="getReturnClass(displayResult.priceImpactAmount)"
          >
            <span>{{ formatPercent(displayResult.priceImpactReturn) }}</span>
            <span>
              {{ formatSignedNumber(displayResult.priceImpactAmount, 2) }}
              {{ benchmarkSymbolForDisplay }}
            </span>
          </div>
        </article>

        <article class="stablecoin-yield-tool__metric-card">
          <div class="stablecoin-yield-tool__metric-label">
            {{ $t('ui.app.text.utility_tool_stablecoin_yield_final_total_return_label') }}
          </div>
          <div
            class="stablecoin-yield-tool__metric-value stablecoin-yield-tool__metric-value--stacked"
            :class="getReturnClass(displayResult.totalReturn)"
          >
            <span>{{ formatPercent(displayResult.totalReturn) }}</span>
            <span>
              {{ formatSignedNumber(displayResult.profitAmount, 2) }}
              {{ benchmarkSymbolForDisplay }}
            </span>
          </div>
        </article>
      </div>
    </section>
    </template>
  </section>
</template>

<style scoped>
.stablecoin-yield-tool {
  --stablecoin-reward-control-width: 124px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
}

.stablecoin-yield-tool__toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.stablecoin-yield-tool__title-block {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.stablecoin-yield-tool__title-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex-wrap: wrap;
}

.stablecoin-yield-tool__market-toggle {
  box-sizing: border-box;
  position: relative;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  margin-left: auto;
  min-width: 138px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: color-mix(in srgb, var(--bg-input) 80%, transparent);
  padding: 1px;
}

.stablecoin-yield-tool__market-toggle-input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.stablecoin-yield-tool__market-toggle-option {
  box-sizing: border-box;
  flex: 1 1 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  white-space: nowrap;
  margin: 0;
  padding: 3px 10px;
  border-radius: 5px;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.2;
  color: var(--text-secondary);
  cursor: pointer;
  user-select: none;
  transition: all 0.2s ease;
}

.stablecoin-yield-tool__market-toggle-option:hover {
  color: var(--text-primary);
}

.stablecoin-yield-tool__market-toggle-input:checked
  + .stablecoin-yield-tool__market-toggle-option--crypto {
  color: #ffffff;
  font-weight: 700;
  background: linear-gradient(
    180deg,
    color-mix(in srgb, var(--accent-blue-base) 90%, white) 0%,
    var(--accent-blue-base) 100%
  );
  box-shadow:
    0 1px 3px rgba(0, 0, 0, 0.3),
    0 0 0 1px color-mix(in srgb, var(--accent-blue-base) 24%, transparent);
}

.stablecoin-yield-tool__market-toggle-input:checked
  + .stablecoin-yield-tool__market-toggle-option--prediction {
  color: #241700;
  font-weight: 700;
  background: linear-gradient(
    180deg,
    color-mix(in srgb, var(--accent-gold) 92%, white) 0%,
    var(--accent-gold) 100%
  );
  box-shadow:
    0 1px 3px rgba(0, 0, 0, 0.3),
    0 0 0 1px color-mix(in srgb, var(--accent-gold) 24%, transparent);
}

.stablecoin-yield-tool__title-row :deep(.info-tooltip) {
  left: 0;
  transform: none;
  max-width: min(420px, calc(100vw - 48px));
}

.stablecoin-yield-tool__title-row :deep(.info-tooltip)::after {
  left: 9px;
  margin-left: 0;
}

.stablecoin-yield-tool__section {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.02);
}

.stablecoin-yield-tool__section-title {
  font-size: 11px;
  font-weight: 700;
  color: var(--text-tertiary);
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.stablecoin-yield-tool__section-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.stablecoin-yield-tool__section-meta {
  flex: none;
  padding-top: 1px;
  font-size: 10px;
  line-height: 1.2;
  color: rgba(255, 255, 255, 0.4);
  text-align: right;
  white-space: nowrap;
}

.stablecoin-yield-tool__row {
  display: flex;
  flex-wrap: nowrap;
  align-items: flex-end;
  gap: 8px 12px;
}

.stablecoin-yield-tool__field {
  flex: 1 1 0;
  min-width: 0;
}

.stablecoin-yield-tool__field--ghost {
  visibility: hidden;
  pointer-events: none;
}

.stablecoin-yield-tool__field--control {
  flex: 0 0 var(--stablecoin-reward-control-width);
}

.stablecoin-yield-tool__time-block {
  flex: 1 1 0;
  min-width: 0;
}

.stablecoin-yield-tool__time-block.is-incomplete > label {
  color: var(--accent-red);
}

.stablecoin-yield-tool__row--time {
  flex-wrap: nowrap;
  gap: 12px 28px;
}

.stablecoin-yield-tool :deep(.form-item-group) {
  margin-bottom: 0;
}

.stablecoin-yield-tool :deep(.form-item-group > label) {
  display: block;
  margin-bottom: 6px;
  font-size: 11px;
}

.stablecoin-yield-tool :deep(.input-wrapper) {
  height: 36px;
  padding: 0 12px;
  border-radius: 5px;
}

.stablecoin-yield-tool :deep(.input-wrapper input.no-border) {
  width: 100%;
  font-size: 13px;
}

.stablecoin-yield-tool__input-with-suffix {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-right: 10px;
}

.stablecoin-yield-tool__input-with-suffix input {
  flex: 1 1 auto;
  min-width: 0;
  width: auto;
}

.stablecoin-yield-tool__input-suffix {
  flex: none;
  font-size: 12px;
  color: var(--text-tertiary);
  white-space: nowrap;
}

.stablecoin-yield-tool .symbol-input {
  text-transform: uppercase;
}

.stablecoin-yield-tool__time-inputs {
  display: flex;
  flex-wrap: nowrap;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.stablecoin-yield-tool :deep(.input-wrapper.stablecoin-yield-tool__time-group) {
  padding: 0;
}

.stablecoin-yield-tool__time-group {
  display: flex;
  align-items: center;
  min-width: 0;
  overflow: hidden;
}

.stablecoin-yield-tool__time-group.input-error {
  border-color: var(--accent-red);
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent-red) 18%, transparent);
}

.stablecoin-yield-tool__time-group.input-error .stablecoin-yield-tool__time-divider {
  background: color-mix(in srgb, var(--accent-red) 40%, transparent);
}

.stablecoin-yield-tool__time-group--date {
  flex: 7 1 0;
}

.stablecoin-yield-tool__time-group--clock {
  flex: 4 1 0;
}

.stablecoin-yield-tool__time-cell {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 1 1 0;
  min-width: 0;
}

.stablecoin-yield-tool__time-cell.is-year {
  flex: 3 1 0;
}

.stablecoin-yield-tool__time-cell.is-month {
  flex: 2 1 0;
}

.stablecoin-yield-tool__time-cell.is-day {
  flex: 2 1 0;
}

.stablecoin-yield-tool__time-cell.is-hour,
.stablecoin-yield-tool__time-cell.is-minute {
  flex: 2 1 0;
}

.stablecoin-yield-tool__time-cell-input {
  height: 100%;
  padding: 0 1px;
  text-align: center;
  font-size: 12px;
}

.stablecoin-yield-tool__time-divider {
  flex: none;
  width: 1px;
  height: 18px;
  background: rgba(255, 255, 255, 0.12);
}

.stablecoin-yield-tool__type-toggle {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 var(--stablecoin-reward-control-width);
  height: 36px;
  padding: 0 8px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  color: inherit;
  text-align: center;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    color 0.2s ease,
    transform 0.2s ease;
}

.stablecoin-yield-tool__type-toggle:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
  transform: translateY(-1px);
}

.stablecoin-yield-tool__type-toggle-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-primary);
}

.stablecoin-yield-tool__reward-layout {
  display: flex;
  align-items: stretch;
  gap: 12px;
}

.stablecoin-yield-tool__reward-fields {
  display: flex;
  flex: 0 0 auto;
  min-width: 0;
  flex-direction: column;
  gap: 8px;
}

.stablecoin-yield-tool__summary-panel {
  display: flex;
  flex: 1 1 0;
  min-width: 0;
  flex-direction: column;
}

.stablecoin-yield-tool__summary-panel.is-airdrop {
  flex-basis: 320px;
}

.stablecoin-yield-tool__summary-box {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  flex: 1 1 auto;
  min-width: 0;
  padding: 0 12px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.03);
}

.stablecoin-yield-tool__summary-panel:not(.is-airdrop) .stablecoin-yield-tool__summary-box {
  min-height: 36px;
}

.stablecoin-yield-tool__result-inline-value {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-start;
  gap: 4px;
  min-width: 0;
  font-size: 18px;
  font-weight: 700;
  line-height: 1.2;
  word-break: break-word;
  text-align: left;
}

.stablecoin-yield-tool__result-inline-text {
  color: var(--text-primary);
}

.stablecoin-yield-tool__result-inline-rate {
  color: var(--text-primary);
}

.stablecoin-yield-tool__result-inline-rate.is-positive,
.stablecoin-yield-tool__metric-value.is-positive {
  color: var(--accent-green);
}

.stablecoin-yield-tool__result-inline-rate.is-negative,
.stablecoin-yield-tool__metric-value.is-negative {
  color: var(--accent-red);
}

.stablecoin-yield-tool__metrics {
  display: flex;
  flex-wrap: nowrap;
  gap: 8px;
}

.stablecoin-yield-tool__metric-card {
  display: flex;
  flex: 1 1 0;
  min-width: 0;
  flex-direction: column;
  gap: 8px;
  min-height: 78px;
  padding: 10px 12px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.02);
}

.stablecoin-yield-tool__metric-card--interactive {
  appearance: none;
  border: 1px solid rgba(255, 255, 255, 0.06);
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    background 0.2s ease;
}

.stablecoin-yield-tool__metric-card--interactive:focus-visible {
  outline: 1px solid rgba(255, 255, 255, 0.18);
  outline-offset: 0;
}

.stablecoin-yield-tool__metric-card--interactive:hover {
  border-color: rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.03);
}

.stablecoin-yield-tool__metric-label {
  font-size: 11px;
  color: var(--text-secondary);
}

.stablecoin-yield-tool__metric-value {
  font-size: 15px;
  font-weight: 700;
  line-height: 1.25;
  color: var(--text-primary);
  word-break: break-word;
}

.stablecoin-yield-tool__metric-value--stacked {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

@media (max-width: 900px) {
  .stablecoin-yield-tool__row {
    flex-wrap: wrap;
  }

  .stablecoin-yield-tool__row--time {
    flex-wrap: wrap;
  }

  .stablecoin-yield-tool__reward-layout {
    flex-wrap: wrap;
  }

  .stablecoin-yield-tool__type-toggle {
    flex-basis: 100%;
  }

  .stablecoin-yield-tool__field--control,
  .stablecoin-yield-tool__summary-panel {
    flex-basis: 100%;
  }

  .stablecoin-yield-tool__field--ghost {
    display: none;
  }

  .stablecoin-yield-tool__time-block {
    flex-basis: 100%;
  }
}

@media (max-width: 720px) {
  .stablecoin-yield-tool__section-heading {
    flex-wrap: wrap;
  }

  .stablecoin-yield-tool__section-meta {
    width: 100%;
    text-align: left;
  }

  .stablecoin-yield-tool__metrics {
    flex-wrap: wrap;
  }

  .stablecoin-yield-tool__field,
  .stablecoin-yield-tool__metric-card {
    flex-basis: 100%;
  }

  .stablecoin-yield-tool__summary-box {
    justify-content: flex-start;
    padding: 10px 12px;
  }

  .stablecoin-yield-tool__result-inline-value {
    justify-content: flex-start;
    font-size: 16px;
    text-align: left;
  }

  .stablecoin-yield-tool__time-block {
    flex-basis: 100%;
  }

  .stablecoin-yield-tool__time-group--clock {
    flex: 4 1 0;
  }
}
</style>
<style scoped src="@/assets/styles/utility-tool-title.css"></style>
