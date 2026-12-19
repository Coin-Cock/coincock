<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import api from '@/services/api/client'
import { useToast } from '@/composables/shared/useToast'
import {
  formatPolymarketCentsText,
  getPolymarketIdentifierMode,
  normalizePolymarketMarketInput,
} from '@/components/predictionMarkets/polymarketLinkUtils'
import {
  PM_YIELD_ALLOCATION_AMOUNT_STORAGE_KEY,
  PM_YIELD_IDENTIFIER_INPUT_STORAGE_KEY,
  persistStoredToolInputValue,
  readStoredToolInputValue,
} from '@/components/tools/polymarketToolStorage'
import { formatDateTimeInAppTimeZone, getAppTimeZoneOffsetLabel } from '@/utils/appDateTime'
const DAY_MS = 24 * 60 * 60 * 1000
const YEAR_DAYS = 365
const REFRESH_DELAY_MS = 420
const { t } = useI18n()
const { addToast } = useToast()
const allocationAmount = ref(readStoredToolInputValue(PM_YIELD_ALLOCATION_AMOUNT_STORAGE_KEY))
const identifierInput = ref(readStoredToolInputValue(PM_YIELD_IDENTIFIER_INPUT_STORAGE_KEY))
const parsedEventTitle = ref('')
const parsedOptions = ref([])
const selectedOption = ref(null)
const snapshot = ref(null)
const isParsing = ref(false)
const isLoadingSnapshot = ref(false)
const nowMs = ref(Date.now())
let parseSeq = 0
let snapshotSeq = 0
let amountRefreshTimer = null
let clockTimer = window.setInterval(() => {
  nowMs.value = Date.now()
}, 1000)
const normalizedAllocationAmount = computed(() => String(allocationAmount.value || '').trim())
const hasAllocationAmount = computed(() => Boolean(normalizedAllocationAmount.value))
const selectedTokenId = computed(() => String(selectedOption.value?.token_id || '').trim())
const isBusy = computed(() => isParsing.value || isLoadingSnapshot.value)
const hasParsedOptions = computed(() => parsedOptions.value.length > 0)
const parsePositiveAmount = (value) => {
  const text = String(value ?? '').trim()
  if (!text) return null
  const numeric = Number.parseFloat(text)
  return Number.isFinite(numeric) && numeric > 0 ? numeric : NaN
}
const formatNumber = (value, minDigits = 2, maxDigits = 4) => {
  const numeric = Number.parseFloat(String(value ?? ''))
  if (!Number.isFinite(numeric)) return '--'
  return new Intl.NumberFormat('en-US', {
    minimumFractionDigits: minDigits,
    maximumFractionDigits: maxDigits,
  }).format(numeric)
}
const formatSignedNumber = (value, minDigits = 2, maxDigits = 4) => {
  const numeric = Number.parseFloat(String(value ?? ''))
  if (!Number.isFinite(numeric)) return '--'
  const prefix = numeric > 0 ? '+' : ''
  return `${prefix}${formatNumber(numeric, minDigits, maxDigits)}`
}
const formatPercent = (value) => {
  const numeric = Number.parseFloat(String(value ?? ''))
  if (!Number.isFinite(numeric)) return '--'
  return `${formatSignedNumber(numeric * 100, 2, 2)}%`
}
const formatDuration = (durationMs) => {
  if (!Number.isFinite(durationMs)) return '--'
  if (durationMs <= 0) return t('ui.app.text.utility_tool_pm_yield_expired')
  const totalMinutes = Math.max(1, Math.floor(durationMs / 60000))
  const days = Math.floor(totalMinutes / 1440)
  const hours = Math.floor((totalMinutes % 1440) / 60)
  const minutes = totalMinutes % 60
  const parts = []
  if (days) parts.push(t('ui.app.text.utility_tool_stablecoin_yield_duration_days', { p0: days }))
  if (hours) parts.push(t('ui.app.text.utility_tool_stablecoin_yield_duration_hours', { p0: hours }))
  if (!days && minutes) {
    parts.push(t('ui.app.text.utility_tool_stablecoin_yield_duration_minutes', { p0: minutes }))
  }
  return parts.join(' ') || t('ui.app.text.utility_tool_stablecoin_yield_duration_minutes', { p0: 1 })
}
const normalizePickerOptionKey = (row) =>
  `${String(row?.market_slug || '').trim()}-${String(row?.outcome_index ?? '').trim()}-${String(row?.token_id || '').trim()}`
const normalizeParsedOptions = (rows = []) =>
  (Array.isArray(rows) ? rows : [])
    .map((row) => ({ ...row, _pm_yield_key: normalizePickerOptionKey(row) }))
    .filter((row) => row._pm_yield_key && row.token_id)
const clearResult = () => {
  snapshot.value = null
  selectedOption.value = null
}
const clearParseState = () => {
  parsedEventTitle.value = ''
  parsedOptions.value = []
}
const showSmallToast = ({ titleKey, message, messageKey, type = 'warning' }) => {
  addToast({
    title: t(titleKey),
    message: message || t(messageKey),
    type,
    size: 'small',
  })
}
const resolveSnapshotProjection = computed(() => {
  const data = snapshot.value
  if (!data) return null
  const cost = Number.parseFloat(String(data.basis_cost ?? ''))
  const profit = Number.parseFloat(String(data.basis_profit ?? ''))
  const endAtMs = Date.parse(String(data.end_at || ''))
  const remainingMs = Number.isFinite(endAtMs) ? endAtMs - nowMs.value : NaN
  const years = remainingMs > 0 ? remainingMs / DAY_MS / YEAR_DAYS : NaN
  const totalReturn = Number.isFinite(cost) && cost > 0 ? profit / cost : NaN
  const annualizedRate = Number.isFinite(totalReturn) && Number.isFinite(years) && years > 0
    ? totalReturn / years
    : NaN
  return {
    remainingMs,
    totalReturn,
    annualizedRate,
    profit,
  }
})
const endAtText = computed(() => {
  const endAt = snapshot.value?.end_at
  if (!endAt) return '--'
  const timeText = formatDateTimeInAppTimeZone(endAt, { replaceDateSlashes: true })
  return `${t('ui.app.text.utility_tool_pm_yield_end_at_prefix')}${timeText} [${getAppTimeZoneOffsetLabel(endAt)}]`
})
const expectedProfitText = computed(() => {
  const profit = resolveSnapshotProjection.value?.profit
  if (!Number.isFinite(profit)) return '--'
  const suffix = hasAllocationAmount.value
    ? 'U'
    : t('ui.app.text.utility_tool_pm_yield_profit_per_share_suffix')
  return `${formatSignedNumber(profit, 2, 4)} ${suffix}`
})
const requestYieldSnapshot = async (tokenId, option, { quiet = false } = {}) => {
  const amount = normalizedAllocationAmount.value
  if (amount) {
    const numericAmount = parsePositiveAmount(amount)
    if (!Number.isFinite(numericAmount)) {
      if (!quiet) {
        showSmallToast({
          titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
          messageKey: 'ui.app.text.utility_tool_pm_yield_amount_invalid',
        })
      }
      return
    }
  }
  const currentSeq = ++snapshotSeq
  isLoadingSnapshot.value = true
  try {
    const params = { token_id: tokenId }
    if (amount) params.amount = amount
    const res = await api.get('/pm/yield-snapshot', { params, timeout: 15000 })
    if (currentSeq !== snapshotSeq) return
    selectedOption.value = option || selectedOption.value || { token_id: tokenId }
    snapshot.value = res?.data || null
  } catch (error) {
    if (currentSeq !== snapshotSeq) return
    snapshot.value = null
    showSmallToast({
      titleKey: 'ui.app.text.prediction_markets_request_failed',
      message: String(error?.response?.data?.detail || error?.message || t('ui.app.text.prediction_markets_request_failed')),
      type: 'error',
    })
  } finally {
    if (currentSeq === snapshotSeq) isLoadingSnapshot.value = false
  }
}
const handleParse = async () => {
  const normalized = normalizePolymarketMarketInput(identifierInput.value)
  if (!normalized) {
    showSmallToast({
      titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
      messageKey: 'ui.app.text.utility_tool_pm_token_parser_missing_input',
    })
    return
  }
  const identifierMode = getPolymarketIdentifierMode(normalized)
  clearResult()
  clearParseState()
  isParsing.value = true
  const currentSeq = ++parseSeq
  try {
    const res = await api.get('/pm/parse-token-ids', {
      params: { event_identifier: normalized },
      timeout: 15000,
    })
    if (currentSeq !== parseSeq) return
    const options = normalizeParsedOptions(res?.data?.items)
    parsedEventTitle.value = String(res?.data?.event_title || '').trim()
    if (identifierMode === 'TOKEN_ID') {
      const picked = options.find((row) => String(row.token_id || '').trim() === normalized) || {
        token_id: normalized,
      }
      await requestYieldSnapshot(normalized, picked)
      return
    }
    parsedOptions.value = options
    if (!options.length) {
      showSmallToast({
        titleKey: 'ui.app.text.utility_tools_toast_missing_data_title',
        messageKey: 'ui.app.text.utility_tool_pm_yield_no_options',
      })
    }
  } catch (error) {
    if (currentSeq !== parseSeq) return
    showSmallToast({
      titleKey: 'ui.app.text.prediction_markets_request_failed',
      message: String(error?.response?.data?.detail || error?.message || t('ui.app.text.utility_tool_pm_token_parser_parse_failed')),
      type: 'error',
    })
  } finally {
    if (currentSeq === parseSeq) isParsing.value = false
  }
}
const handleSelectOption = async (option) => {
  const picked = parsedOptions.value.find((row) => row._pm_yield_key === option?._pm_yield_key)
  if (!picked?.token_id) return
  parsedOptions.value = []
  await requestYieldSnapshot(String(picked.token_id).trim(), picked)
}
const handleIdentifierInput = () => {
  clearResult()
  clearParseState()
}
watch(allocationAmount, () => {
  persistStoredToolInputValue(PM_YIELD_ALLOCATION_AMOUNT_STORAGE_KEY, allocationAmount.value)
  if (!snapshot.value || !selectedTokenId.value) return
  if (amountRefreshTimer) window.clearTimeout(amountRefreshTimer)
  amountRefreshTimer = window.setTimeout(() => {
    const amount = normalizedAllocationAmount.value
    if (amount && !Number.isFinite(parsePositiveAmount(amount))) return
    requestYieldSnapshot(selectedTokenId.value, selectedOption.value, { quiet: true })
  }, REFRESH_DELAY_MS)
})
watch(identifierInput, (value) => {
  persistStoredToolInputValue(PM_YIELD_IDENTIFIER_INPUT_STORAGE_KEY, value)
})
onBeforeUnmount(() => {
  if (amountRefreshTimer) window.clearTimeout(amountRefreshTimer)
  if (clockTimer) {
    window.clearInterval(clockTimer)
    clockTimer = null
  }
})
</script>
<template>
  <div class="pm-yield-calculator">
    <div class="pm-yield-calculator__risk-note">
      {{ $t('ui.app.text.utility_tool_pm_yield_risk_note') }}
    </div>
    <div class="pm-yield-calculator__toolbar">
      <div class="input-wrapper pm-yield-calculator__amount-shell">
        <input
          v-model.trim="allocationAmount"
          type="text"
          inputmode="decimal"
          class="no-border"
          autocomplete="off"
          :placeholder="$t('ui.app.text.utility_tool_pm_yield_amount_placeholder')"
        />
        <span class="pm-yield-calculator__suffix">U</span>
      </div>
      <div class="input-wrapper pm-yield-calculator__parser-input">
        <input
          v-model.trim="identifierInput"
          type="text"
          class="no-border"
          autocomplete="off"
          :disabled="isBusy"
          :placeholder="$t('ui.app.text.utility_tool_pm_token_parser_input_placeholder')"
          @input="handleIdentifierInput"
          @keydown.enter.prevent="handleParse"
        />
      </div>
      <button
        type="button"
        class="action-btn pm-yield-calculator__parse-btn"
        :disabled="isBusy"
        @click="handleParse"
      >
        {{
          isBusy
            ? $t('ui.app.text.utility_tool_pm_token_parser_parsing')
            : $t('ui.app.text.utility_tool_pm_token_parser_parse')
        }}
      </button>
    </div>
    <div v-if="parsedEventTitle && hasParsedOptions" class="pm-yield-calculator__event-title">
      {{ parsedEventTitle }}
    </div>
    <div v-if="hasParsedOptions" class="pm-yield-calculator__options">
      <button
        v-for="option in parsedOptions"
        :key="option._pm_yield_key"
        type="button"
        class="pm-yield-calculator__option"
        @click="handleSelectOption(option)"
      >
        <span class="pm-yield-calculator__option-market">
          {{ option.market_label_display || option.market_question || '--' }}
        </span>
        <span class="pm-yield-calculator__option-outcome">
          {{ option.outcome_label_display || option.outcome_label_raw || '--' }}
        </span>
      </button>
    </div>
    <section
      v-if="snapshot"
      class="pm-yield-calculator__result"
      :class="{ 'has-average': hasAllocationAmount }"
    >
      <article class="pm-yield-calculator__metric">
        <div class="pm-yield-calculator__metric-label">
          {{ $t('ui.app.text.utility_tool_pm_yield_best_ask_label') }}
        </div>
        <div class="pm-yield-calculator__metric-value">
          {{ formatPolymarketCentsText(snapshot.best_ask) }}
        </div>
      </article>
      <article class="pm-yield-calculator__metric">
        <div class="pm-yield-calculator__metric-label">
          {{ $t('ui.app.text.utility_tool_pm_yield_remaining_label') }}
        </div>
        <div class="pm-yield-calculator__metric-value">
          {{ formatDuration(resolveSnapshotProjection?.remainingMs) }}
        </div>
        <div class="pm-yield-calculator__metric-subtext">{{ endAtText }}</div>
      </article>
      <article v-if="hasAllocationAmount" class="pm-yield-calculator__metric">
        <div class="pm-yield-calculator__metric-label">
          {{ $t('ui.app.text.utility_tool_pm_yield_average_price_label') }}
        </div>
        <div class="pm-yield-calculator__metric-value">
          {{ formatPolymarketCentsText(snapshot.estimated_average_price) }}
        </div>
      </article>
      <article class="pm-yield-calculator__metric">
        <div class="pm-yield-calculator__metric-label">
          {{ $t('ui.app.text.utility_tool_pm_yield_annualized_label') }}
        </div>
        <div class="pm-yield-calculator__metric-value">
          {{ formatPercent(resolveSnapshotProjection?.annualizedRate) }}
        </div>
        <div v-if="hasAllocationAmount" class="pm-yield-calculator__metric-subtext">
          {{ $t('ui.app.text.utility_tool_pm_yield_expected_profit_label') }}:
          {{ expectedProfitText }}
        </div>
      </article>
    </section>
  </div>
</template>
<style scoped>
.pm-yield-calculator {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.pm-yield-calculator__risk-note {
  color: #ff5b5b;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.45;
  white-space: pre-line;
}
.pm-yield-calculator__toolbar {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 5fr) minmax(92px, 2fr);
  gap: 8px;
  align-items: stretch;
}
.pm-yield-calculator__amount-shell,
.pm-yield-calculator__parser-input {
  min-height: 40px;
  padding: 0 10px;
}
.pm-yield-calculator__amount-shell {
  display: flex;
  align-items: center;
}
.pm-yield-calculator__amount-shell input {
  padding-right: 8px;
}
.pm-yield-calculator__suffix {
  flex: 0 0 auto;
  font-size: 12px;
  color: var(--text-secondary);
}
.pm-yield-calculator__parse-btn {
  width: 100%;
  height: 40px;
  margin-top: 0;
}
.pm-yield-calculator__event-title {
  font-size: 14px;
  font-weight: 600;
  line-height: 1.35;
  color: var(--accent-gold);
}
.pm-yield-calculator__options {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--bg-input);
}
.pm-yield-calculator__option {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 12px;
  align-items: center;
  padding: 9px 10px;
  border: 0;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  background: transparent;
  color: var(--text-primary);
  text-align: left;
  cursor: pointer;
}
.pm-yield-calculator__option:last-child {
  border-bottom: 0;
}
.pm-yield-calculator__option:hover {
  background: color-mix(in srgb, var(--accent-gold) 10%, transparent);
}
.pm-yield-calculator__option-market,
.pm-yield-calculator__option-outcome {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.pm-yield-calculator__option-market {
  font-size: 13px;
  font-weight: 600;
}
.pm-yield-calculator__option-outcome {
  color: var(--accent-gold);
  font-size: 12px;
}
.pm-yield-calculator__result {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}
.pm-yield-calculator__result.has-average {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.pm-yield-calculator__metric {
  display: flex;
  min-height: 92px;
  flex-direction: column;
  justify-content: flex-start;
  align-items: flex-start;
  gap: 7px;
  padding: 12px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 10px;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.035), rgba(255, 255, 255, 0.018));
}
.pm-yield-calculator__metric-label {
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.25;
  text-align: left;
}
.pm-yield-calculator__metric-value {
  color: var(--text-primary);
  font-size: 21px;
  font-weight: 700;
  line-height: 1.1;
  text-align: left;
}
.pm-yield-calculator__metric-subtext {
  color: var(--text-secondary);
  font-size: 11px;
  line-height: 1.35;
  text-align: left;
}
@media (max-width: 860px) {
  .pm-yield-calculator__toolbar,
  .pm-yield-calculator__result,
  .pm-yield-calculator__result.has-average {
    grid-template-columns: 1fr;
  }
}
</style>
