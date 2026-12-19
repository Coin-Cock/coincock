<script setup>
import { computed, ref } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { applyFeeRateSettingsSnapshot as applyGlobalFeeRateSettingsSnapshot } from '@/composables/settings/useFeeRateSettings'

const loading = ref(false)
const saving = ref(false)
const resetting = ref(false)
const errorText = ref('')
const successText = ref('')
const snapshot = ref({ rows: [] })
const draftValues = ref({})
const focusedFieldKey = ref('')

const POLYMARKET_TAKER_FEE_TABLE_ROWS = Object.freeze([
  { categoryKey: 'ui.app.text.settings_fee_rate_polymarket_taker_category_crypto', rate: '0.07' },
  { categoryKey: 'ui.app.text.settings_fee_rate_polymarket_taker_category_sports', rate: '0.03' },
  { categoryKey: 'ui.app.text.settings_fee_rate_polymarket_taker_category_finance', rate: '0.04' },
  { categoryKey: 'ui.app.text.settings_fee_rate_polymarket_taker_category_politics', rate: '0.04' },
  { categoryKey: 'ui.app.text.settings_fee_rate_polymarket_taker_category_economics', rate: '0.05' },
  { categoryKey: 'ui.app.text.settings_fee_rate_polymarket_taker_category_culture', rate: '0.05' },
  { categoryKey: 'ui.app.text.settings_fee_rate_polymarket_taker_category_weather', rate: '0.05' },
  { categoryKey: 'ui.app.text.settings_fee_rate_polymarket_taker_category_other_general', rate: '0.05' },
  { categoryKey: 'ui.app.text.settings_fee_rate_polymarket_taker_category_mentions', rate: '0.04' },
  { categoryKey: 'ui.app.text.settings_fee_rate_polymarket_taker_category_tech', rate: '0.04' },
  { categoryKey: 'ui.app.text.settings_fee_rate_polymarket_taker_category_geopolitics', rate: '0' },
])

const CELL_CONFIGS = Object.freeze([
  { marketKey: 'futures', sideKey: 'maker' },
  { marketKey: 'futures', sideKey: 'taker' },
  { marketKey: 'spot', sideKey: 'maker' },
  { marketKey: 'spot', sideKey: 'taker' },
  { marketKey: 'prediction', sideKey: 'maker' },
  { marketKey: 'prediction', sideKey: 'taker' },
])

const MARKET_TABLES = Object.freeze([
  {
    marketKey: 'futures',
    titleKey: 'ui.app.text.settings_fee_rate_market_futures',
  },
  {
    marketKey: 'spot',
    titleKey: 'ui.app.text.settings_fee_rate_market_spot',
  },
  {
    marketKey: 'prediction',
    titleKey: 'ui.app.text.settings_fee_rate_market_prediction',
  },
])

const exchangeLabelKeyMap = Object.freeze({
  binance: 'ui.app.text.settings_fee_rate_exchange_binance',
  okx: 'ui.app.text.settings_fee_rate_exchange_okx',
  bybit: 'ui.app.text.settings_fee_rate_exchange_bybit',
  bitget: 'ui.app.text.settings_fee_rate_exchange_bitget',
  gateio: 'ui.app.text.settings_fee_rate_exchange_gateio',
  hyperliquid: 'ui.app.text.settings_fee_rate_exchange_hyperliquid',
  polymarket: 'ui.app.text.settings_fee_rate_exchange_polymarket',
})

const buildFieldKey = (rowId, marketKey, sideKey) => `${rowId}::${marketKey}::${sideKey}`

const normalizePercentText = (raw) => {
  const source = String(raw ?? '').replace(/[^\d.-]/g, '')
  if (!source) return ''
  const hasNegative = source.includes('-')
  const unsigned = source.replace(/-/g, '')
  const firstDotIndex = unsigned.indexOf('.')
  const normalizedUnsigned =
    firstDotIndex < 0
      ? unsigned.replace(/\./g, '')
      : `${unsigned.slice(0, firstDotIndex).replace(/\./g, '') || '0'}.${unsigned
          .slice(firstDotIndex + 1)
          .replace(/\./g, '')}`

  if (!normalizedUnsigned) return hasNegative ? '-' : ''
  return hasNegative ? `-${normalizedUnsigned}` : normalizedUnsigned
}

const normalizeComparablePercent = (raw, { emptyAsZero = false } = {}) => {
  const text = normalizePercentText(raw)
  if (!text) return emptyAsZero ? '0' : ''
  const numeric = Number(text)
  return Number.isFinite(numeric) ? String(numeric) : text
}

const normalizePercentForSave = (raw) => {
  const text = normalizePercentText(raw)
  return text || '0'
}

const isValidPercentText = (value) => {
  const text = String(value ?? '').trim()
  if (!text) return true
  const numeric = Number(text)
  return Number.isFinite(numeric)
}

const buildBackendValueMap = (rows) => {
  const map = {}
  for (const row of Array.isArray(rows) ? rows : []) {
    const rowId = String(row?.id || '').trim()
    if (!rowId) continue
    for (const cell of CELL_CONFIGS) {
      if (!row?.[cell.marketKey] || typeof row[cell.marketKey] !== 'object') continue
      map[buildFieldKey(rowId, cell.marketKey, cell.sideKey)] = String(
        row?.[cell.marketKey]?.[cell.sideKey] ?? '',
      )
    }
  }
  return map
}

const backendValueMap = computed(() => buildBackendValueMap(snapshot.value?.rows))
const defaultValueMap = computed(() => buildBackendValueMap(snapshot.value?.defaultRows))

const applySnapshot = (payload) => {
  const previousMap = backendValueMap.value
  const nextSnapshot = {
    rows: Array.isArray(payload?.rows) ? payload.rows : [],
    defaultRows: Array.isArray(payload?.default_rows)
      ? payload.default_rows
      : Array.isArray(payload?.defaultRows)
        ? payload.defaultRows
        : [],
  }
  const nextMap = buildBackendValueMap(nextSnapshot.rows)
  const nextDrafts = { ...draftValues.value }

  for (const [fieldKey, backendValue] of Object.entries(nextMap)) {
    if (focusedFieldKey.value === fieldKey) continue
    const currentDraft = nextDrafts[fieldKey]
    if (
      currentDraft === undefined ||
      currentDraft === previousMap[fieldKey] ||
      currentDraft === backendValue
    ) {
      nextDrafts[fieldKey] = backendValue
    }
  }

  draftValues.value = nextDrafts
  snapshot.value = nextSnapshot
  applyGlobalFeeRateSettingsSnapshot(payload || {})
}

const loadSettings = async ({ silent = false } = {}) => {
  if (!silent) loading.value = true
  if (!silent) {
    errorText.value = ''
    successText.value = ''
  }
  try {
    const { data } = await api.get('/settings/fee-rate-settings')
    applySnapshot(data || {})
  } catch (error) {
    errorText.value =
      error?.response?.data?.detail || tGlobal('ui.app.text.settings_fee_rate_load_failed')
  } finally {
    if (!silent) loading.value = false
  }
}

const rows = computed(() => (Array.isArray(snapshot.value?.rows) ? snapshot.value.rows : []))

const buildDisplayRows = (marketKey) => {
  const marketRows = rows.value.filter((row) => row?.[marketKey] && typeof row[marketKey] === 'object')
  return marketRows.map((row, index) => {
    const previousRow = marketRows[index - 1]
    const showExchangeCell =
      !previousRow || String(previousRow?.exchange_id || '').trim() !== String(row?.exchange_id || '').trim()
    let exchangeRowSpan = 1
    if (showExchangeCell) {
      for (let cursor = index + 1; cursor < marketRows.length; cursor += 1) {
        if (String(marketRows[cursor]?.exchange_id || '').trim() !== String(row?.exchange_id || '').trim()) break
        exchangeRowSpan += 1
      }
    }
    return {
      ...row,
      showExchangeCell,
      exchangeRowSpan,
    }
  })
}

const displayRowsByMarket = computed(() => {
  return MARKET_TABLES.reduce((acc, marketTable) => {
    acc[marketTable.marketKey] = buildDisplayRows(marketTable.marketKey)
    return acc
  }, {})
})

const dirtyFieldKeys = computed(() => {
  const keys = []
  for (const [fieldKey, backendValue] of Object.entries(backendValueMap.value)) {
    if (
      normalizeComparablePercent(draftValues.value[fieldKey], { emptyAsZero: true }) !==
      normalizeComparablePercent(backendValue, { emptyAsZero: true })
    ) {
      keys.push(fieldKey)
    }
  }
  return keys
})

const hasDirtyFields = computed(() => dirtyFieldKeys.value.length > 0)

const allDirtyFieldsValid = computed(() =>
  dirtyFieldKeys.value.every((fieldKey) => isValidPercentText(draftValues.value[fieldKey])),
)

const canSave = computed(() =>
  Boolean(!saving.value && !resetting.value && hasDirtyFields.value && allDirtyFieldsValid.value),
)

const readDraftValue = (rowId, marketKey, sideKey) => {
  return String(draftValues.value[buildFieldKey(rowId, marketKey, sideKey)] ?? '')
}

const readDefaultValue = (rowId, marketKey, sideKey) => {
  return String(defaultValueMap.value[buildFieldKey(rowId, marketKey, sideKey)] ?? '')
}

const isDefaultDraftValue = (rowId, marketKey, sideKey) => {
  const defaultValue = readDefaultValue(rowId, marketKey, sideKey)
  if (!defaultValue) return false
  return (
    normalizeComparablePercent(readDraftValue(rowId, marketKey, sideKey), { emptyAsZero: true }) ===
    normalizeComparablePercent(defaultValue, { emptyAsZero: true })
  )
}

const readDisplayValue = (rowId, marketKey, sideKey) => {
  if (isDefaultDraftValue(rowId, marketKey, sideKey)) return ''
  return readDraftValue(rowId, marketKey, sideKey)
}

const isPolymarketTakerCell = (row, marketKey, sideKey) =>
  marketKey === 'prediction' &&
  sideKey === 'taker' &&
  String(row?.exchange_id || '').trim().toLowerCase() === 'polymarket'

const updateDraftValue = (rowId, marketKey, sideKey, rawValue) => {
  const fieldKey = buildFieldKey(rowId, marketKey, sideKey)
  const normalizedValue = normalizePercentText(rawValue)
  const defaultValue = readDefaultValue(rowId, marketKey, sideKey)
  draftValues.value = {
    ...draftValues.value,
    [fieldKey]: normalizedValue || defaultValue || '',
  }
}

const setFocusedFieldKey = (rowId, marketKey, sideKey, focused) => {
  const fieldKey = buildFieldKey(rowId, marketKey, sideKey)
  if (focused) {
    focusedFieldKey.value = fieldKey
    return
  }
  if (focusedFieldKey.value === fieldKey) {
    focusedFieldKey.value = ''
  }
}

const selectInputContent = (event) => {
  const inputEl = event?.currentTarget?.querySelector?.('input')
  if (!(inputEl instanceof HTMLInputElement)) return
  inputEl.focus()
  requestAnimationFrame(() => {
    inputEl.select()
  })
}

const buildSaveRowsPayload = () => {
  return rows.value.map((row) => {
    const payloadRow = { id: row.id }
    for (const marketTable of MARKET_TABLES) {
      if (!row?.[marketTable.marketKey] || typeof row[marketTable.marketKey] !== 'object') continue
      payloadRow[marketTable.marketKey] = {
        maker: normalizePercentForSave(readDraftValue(row.id, marketTable.marketKey, 'maker')),
        taker: normalizePercentForSave(readDraftValue(row.id, marketTable.marketKey, 'taker')),
      }
    }
    return payloadRow
  })
}

const resolveInputWidth = (rowId, marketKey, sideKey) => {
  const text = readDisplayValue(rowId, marketKey, sideKey) || readDefaultValue(rowId, marketKey, sideKey)
  const charCount = Math.max(String(text || '').length, 1)
  return `${Math.max(charCount, 2)}ch`
}

const saveSettings = async () => {
  if (!canSave.value) return
  saving.value = true
  errorText.value = ''
  successText.value = ''
  const submittedDrafts = { ...draftValues.value }
  try {
    const { data } = await api.post('/settings/fee-rate-settings', {
      rows: buildSaveRowsPayload(),
    })
    if (JSON.stringify(submittedDrafts) === JSON.stringify(draftValues.value)) {
      applySnapshot(data || {})
      successText.value = tGlobal('ui.app.text.settings_fee_rate_saved_success')
    }
  } catch (error) {
    if (JSON.stringify(submittedDrafts) === JSON.stringify(draftValues.value)) {
      errorText.value = tGlobal('ui.app.text.settings_fee_rate_save_failed_param0', {
        p0: error?.response?.data?.detail || error?.message || '-',
      })
    }
  } finally {
    saving.value = false
  }
}

const resetSettings = async () => {
  resetting.value = true
  errorText.value = ''
  successText.value = ''
  try {
    const { data } = await api.post('/settings/fee-rate-settings/reset')
    applySnapshot(data || {})
    successText.value = tGlobal('ui.app.text.settings_fee_rate_reset_success')
  } catch (error) {
    errorText.value = tGlobal('ui.app.text.settings_fee_rate_reset_failed_param0', {
      p0: error?.response?.data?.detail || error?.message || '-',
    })
  } finally {
    resetting.value = false
  }
}

const resolveExchangeLabel = (exchangeId) => {
  const key = exchangeLabelKeyMap[String(exchangeId || '').trim().toLowerCase()]
  return key ? tGlobal(key) : String(exchangeId || '').trim()
}

onMounted(() => {
  return loadSettings()
})

onActivated(() => {
  return loadSettings({ silent: true })
})
</script>

<template>
  <section class="trade-panel fee-rate-settings">
    <div class="fee-rate-settings__header">
      <div class="fee-rate-settings__header-copy">
        <div class="premium-setting-title-row">
          <h2 class="fee-rate-settings__title">
            {{ $t('ui.app.text.settings_fee_rate_title') }}
          </h2>
          <InfoIcon width="420px" align="right">
            <div class="tt-desc premium-setting-tooltip-text">
              {{ $t('ui.app.text.settings_fee_rate_description') }}
            </div>
          </InfoIcon>
        </div>
      </div>

      <div class="fee-rate-settings__actions">
        <button
          type="button"
          class="fee-rate-settings__ghost-btn"
          :disabled="loading || resetting"
          @click="resetSettings"
        >
          {{ $t('ui.app.text.settings_fee_rate_reset_button') }}
        </button>
        <button
          type="button"
          class="fee-rate-settings__save-btn"
          :disabled="!canSave"
          :data-settings-dirty="hasDirtyFields && !saving || undefined"
          @click="saveSettings"
        >
          {{ $t('ui.app.text.settings_position_data_save_button') }}
        </button>
      </div>
    </div>

    <div v-if="errorText" class="fee-rate-settings__feedback fee-rate-settings__feedback--error">
      {{ errorText }}
    </div>
    <div
      v-else-if="successText"
      class="fee-rate-settings__feedback fee-rate-settings__feedback--success"
    >
      {{ successText }}
    </div>

    <div v-if="loading && !rows.length" class="fee-rate-settings__loading">
      {{ $t('ui.app.text.settings_fee_rate_loading') }}
    </div>

    <div v-else class="fee-rate-settings__tables">
      <section
        v-for="marketTable in MARKET_TABLES"
        :key="marketTable.marketKey"
        class="fee-rate-settings__table-card"
      >
        <div class="fee-rate-settings__table-title">
          {{ $t(marketTable.titleKey) }}
        </div>

        <div class="fee-rate-settings__table-shell">
          <table class="fee-rate-settings__table">
            <thead>
              <tr>
                <th class="fee-rate-settings__th fee-rate-settings__th--exchange">
                  {{ $t('ui.app.text.settings_fee_rate_exchange_header') }}
                </th>
                <th class="fee-rate-settings__th fee-rate-settings__th--settle">
                  {{ $t('ui.app.text.settings_fee_rate_settle_header') }}
                </th>
                <th class="fee-rate-settings__th fee-rate-settings__th--sub">
                  {{ $t('ui.app.text.settings_fee_rate_role_maker') }}
                </th>
                <th class="fee-rate-settings__th fee-rate-settings__th--sub">
                  {{ $t('ui.app.text.settings_fee_rate_role_taker') }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in displayRowsByMarket[marketTable.marketKey] || []"
                :key="`${marketTable.marketKey}-${row.id}`"
                class="fee-rate-settings__row"
              >
                <td
                  v-if="row.showExchangeCell"
                  :rowspan="row.exchangeRowSpan"
                  class="fee-rate-settings__td fee-rate-settings__td--exchange"
                >
                  {{ resolveExchangeLabel(row.exchange_id) }}
                </td>
                <td class="fee-rate-settings__td fee-rate-settings__td--settle">
                  {{ row.settle_label }}
                </td>

                <td
                  v-for="sideKey in ['maker', 'taker']"
                  :key="`${marketTable.marketKey}-${sideKey}-${row.id}`"
                  class="fee-rate-settings__td fee-rate-settings__td--input"
                  @click="selectInputContent"
                >
                  <div class="input-wrapper fee-rate-settings__input">
                    <input
                      :value="readDisplayValue(row.id, marketTable.marketKey, sideKey)"
                      :placeholder="readDefaultValue(row.id, marketTable.marketKey, sideKey)"
                      :style="{ width: resolveInputWidth(row.id, marketTable.marketKey, sideKey) }"
                      type="text"
                      class="no-border"
                      inputmode="decimal"
                      spellcheck="false"
                      @input="
                        updateDraftValue(row.id, marketTable.marketKey, sideKey, $event.target.value)
                      "
                      @focus="setFocusedFieldKey(row.id, marketTable.marketKey, sideKey, true)"
                      @blur="setFocusedFieldKey(row.id, marketTable.marketKey, sideKey, false)"
                    />
                    <span class="fee-rate-settings__input-suffix">%</span>
                    <InfoIcon
                      v-if="isPolymarketTakerCell(row, marketTable.marketKey, sideKey)"
                      class="fee-rate-settings__pm-info"
                      width="520px"
                      align="right"
                      tooltip-class="fee-rate-settings-pm-floating-tooltip"
                      @click.stop
                    >
                      <div class="tt-desc fee-rate-settings__pm-tooltip">
                        <p>{{ $t('ui.app.text.settings_fee_rate_polymarket_taker_info_line_1') }}</p>
                        <p>{{ $t('ui.app.text.settings_fee_rate_polymarket_taker_info_line_2') }}</p>
                        <div class="tt-divider-small"></div>
                        <p>{{ $t('ui.app.text.settings_fee_rate_polymarket_taker_formula_intro') }}</p>
                        <div class="tt-example-block">
                          {{ $t('ui.app.text.settings_fee_rate_polymarket_taker_formula_main') }}
                        </div>
                        <div class="fee-rate-settings__pm-formula-note">
                          {{ $t('ui.app.text.settings_fee_rate_polymarket_taker_formula_note') }}
                        </div>
                        <table class="tt-table">
                          <thead>
                            <tr>
                              <th>{{ $t('ui.app.text.settings_fee_rate_polymarket_taker_table_category') }}</th>
                              <th>{{ $t('ui.app.text.settings_fee_rate_polymarket_taker_table_rate') }}</th>
                            </tr>
                          </thead>
                          <tbody>
                            <tr
                              v-for="item in POLYMARKET_TAKER_FEE_TABLE_ROWS"
                              :key="item.categoryKey"
                            >
                              <td>{{ $t(item.categoryKey) }}</td>
                              <td>
                                <span class="fee-rate-settings__pm-rate-pill">{{ item.rate }}</span>
                              </td>
                            </tr>
                          </tbody>
                        </table>
                        <div class="tt-divider-small"></div>
                        <p>{{ $t('ui.app.text.settings_fee_rate_polymarket_taker_default_reason') }}</p>
                      </div>
                    </InfoIcon>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </section>
</template>

<style scoped>
.fee-rate-settings {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
}

.fee-rate-settings__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.fee-rate-settings__header-copy {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.fee-rate-settings__title {
  margin: 0;
  font-size: 18px;
  line-height: 1.15;
  color: var(--text-primary);
}

.fee-rate-settings__description {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--text-secondary);
  white-space: pre-wrap;
}

.fee-rate-settings__actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.fee-rate-settings__save-btn,
.fee-rate-settings__ghost-btn {
  height: 30px;
  padding: 0 12px;
  border-radius: 6px;
  border: 1px solid var(--border-color);
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    color 0.2s ease,
    background-color 0.2s ease;
}

.fee-rate-settings__ghost-btn:hover:not(:disabled),
.fee-rate-settings__save-btn:hover:not(:disabled) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.fee-rate-settings__save-btn:disabled,
.fee-rate-settings__ghost-btn:disabled {
  opacity: 0.55;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

.fee-rate-settings__feedback {
  padding: 6px 8px;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.5;
}

.fee-rate-settings__feedback--error {
  border: 1px solid color-mix(in srgb, var(--accent-red) 35%, transparent);
  background: color-mix(in srgb, var(--accent-red) 10%, transparent);
  color: var(--accent-red);
}

.fee-rate-settings__feedback--success {
  border: 1px solid color-mix(in srgb, var(--accent-green) 35%, transparent);
  background: color-mix(in srgb, var(--accent-green) 10%, transparent);
  color: var(--accent-green);
}

.fee-rate-settings__loading {
  padding: 18px 0 4px;
  font-size: 13px;
  color: var(--text-secondary);
}

.fee-rate-settings__tables {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.fee-rate-settings__table-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.fee-rate-settings__table-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: 0.02em;
}

.fee-rate-settings__table-shell {
  overflow-x: auto;
}

.fee-rate-settings__table {
  width: 100%;
  min-width: 520px;
  border-collapse: separate;
  border-spacing: 0;
  background: color-mix(in srgb, var(--bg-card) 92%, transparent);
  border: 1px solid var(--border-color);
  border-radius: 10px;
  overflow: hidden;
}

.fee-rate-settings__th,
.fee-rate-settings__td {
  border-right: 1px solid color-mix(in srgb, var(--border-color) 85%, transparent);
  border-bottom: 1px solid color-mix(in srgb, var(--border-color) 85%, transparent);
}

.fee-rate-settings__th:last-child,
.fee-rate-settings__td:last-child {
  border-right: none;
}

.fee-rate-settings__row:last-child .fee-rate-settings__td {
  border-bottom: none;
}

.fee-rate-settings__th {
  padding: 7px 8px;
  background: color-mix(in srgb, var(--bg-input) 88%, transparent);
  color: var(--text-secondary);
  font-size: 11px;
  font-weight: 600;
  text-align: center;
  white-space: nowrap;
}

.fee-rate-settings__td {
  padding: 6px 8px;
  background: transparent;
  font-size: 12px;
}

.fee-rate-settings__td--exchange {
  width: 124px;
  font-weight: 700;
  color: var(--text-primary);
  white-space: nowrap;
  vertical-align: middle;
}

.fee-rate-settings__td--settle {
  width: 66px;
  text-align: center;
  color: var(--text-secondary);
  font-weight: 600;
  letter-spacing: 0.03em;
}

.fee-rate-settings__td--input {
  min-width: 58px;
  padding: 0;
  text-align: center;
  cursor: text;
}

.fee-rate-settings__td--input:hover {
  background: color-mix(in srgb, var(--bg-input) 56%, transparent);
}

.fee-rate-settings__input {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 1px;
  width: fit-content;
  max-width: 100%;
  height: 30px;
  min-height: 30px;
  margin: 0 auto;
  padding: 0 2px;
  border: none;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}

.fee-rate-settings__input :deep(input) {
  flex: 0 0 auto;
  min-width: 2ch;
  text-align: center;
  font-size: 12px;
  caret-color: var(--text-primary);
}

.fee-rate-settings__input :deep(input::placeholder) {
  color: color-mix(in srgb, var(--text-tertiary) 82%, transparent);
}

.fee-rate-settings__input-suffix {
  position: static;
  flex: 0 0 auto;
  font-size: 10px;
  color: var(--text-tertiary);
  pointer-events: none;
  user-select: none;
}

.fee-rate-settings__pm-info {
  margin-left: 4px;
}

:global(body .floating-tooltip.fee-rate-settings-pm-floating-tooltip) {
  max-width: calc(100vw - 16px);
  max-height: min(72vh, 620px);
  overflow-y: auto;
}

:global(.fee-rate-settings-pm-floating-tooltip .floating-tooltip__arrow) {
  display: none;
}

.fee-rate-settings__pm-tooltip {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.fee-rate-settings__pm-tooltip p {
  margin: 0;
}

.fee-rate-settings__pm-formula-note {
  color: var(--tooltip-text-secondary);
  font-size: 11px;
  line-height: 1.5;
}

.fee-rate-settings__pm-rate-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 38px;
  padding: 1px 6px;
  border-radius: 7px;
  background: var(--tooltip-tag-bg);
  color: var(--tooltip-tag-text);
  font-family: 'Binance PLEX', Consolas, monospace;
}

@media (max-width: 900px) {
  .fee-rate-settings__header {
    flex-direction: column;
    align-items: stretch;
  }

  .fee-rate-settings__actions {
    justify-content: flex-end;
  }
}
</style>
