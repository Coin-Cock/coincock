<script setup>
import { computed, nextTick, onDeactivated, onUnmounted, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import { getBackendI18nPayloadRawValue } from '@/i18n/backendI18nPayload'
import api from '@/services/api/client'
import { useAdjacentPageCache } from '@/composables/account/useAdjacentPageCache'
import { useToast } from '@/composables/shared/useToast'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import {
  convertAppTimeZoneLocalToUtcDate,
  formatDateTimeInAppTimeZone,
  getDateTimePartsInAppTimeZone,
} from '@/utils/appDateTime'
import AccountPagination from '@/components/account/AccountPagination.vue'
import { useAccountRecordPaginationPreferences } from '@/composables/user/useAccountRecordPaginationPreferences'
import { importProfitLossLedgers } from './profitLossLedgerImport'
import ProfitLossTrendChart from '@/components/account/ProfitLossTrendChart.vue'
import VisibilityIcon from '@/components/shared/VisibilityIcon.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'

const ACTIVE_LEDGER_STORAGE_KEY = 'trade_profit_loss_active_ledger'
const ALL_LEDGERS_OPTION_ID = '__ALL__'
const LABEL_STATS_OPTION_ID = '__LABEL_STATS__'
const SYSTEM_LEDGER_KEY_ORDER_PNL = 'order_pnl'
const SYSTEM_LEDGER_KEY_FEE = 'fee'
const SYSTEM_LEDGER_KEY_ORDER = {
  [SYSTEM_LEDGER_KEY_ORDER_PNL]: 0,
  [SYSTEM_LEDGER_KEY_FEE]: 1,
}
const PROFIT_LOSS_VIEW_LEDGER = 'ledger'
const PROFIT_LOSS_VIEW_ALL = 'all'
const PROFIT_LOSS_VIEW_LABEL = 'label'
const LEDGER_SENSITIVE_VISIBILITY_STORAGE_KEY_PREFIX = 'trade_profit_loss_sensitive_visibility:'
const TREND_CHART_VISIBLE_STORAGE_KEY_PREFIX = 'trade_profit_loss_trend_chart_visible:'
const LOCAL_CURRENCY_MODE_ENABLED_STORAGE_KEY_PREFIX = 'trade_profit_loss_local_currency_mode_enabled:'
const LOCAL_CURRENCY_NAME_STORAGE_KEY_PREFIX = 'trade_profit_loss_local_currency_name:'
const LOCAL_CURRENCY_RATE_STORAGE_KEY_PREFIX = 'trade_profit_loss_local_currency_rate:'
const LEDGER_RECORD_INPUT_SIGN_STORAGE_KEY_PREFIX = 'trade_profit_loss_record_input_sign:'
const LEDGER_LABEL_PANEL_VISIBLE_STORAGE_KEY_PREFIX = 'trade_profit_loss_label_panel_visible:'
const LEDGER_LABEL_SELECTED_COLOR_STORAGE_KEY_PREFIX = 'trade_profit_loss_label_selected_color:'
const LABEL_STATS_SELECTED_KEYS_STORAGE_KEY = 'trade_profit_loss_label_stats_selected_keys'
const AGGREGATE_PAGE_VISIBILITY_STORAGE_KEY_PREFIX = 'trade_profit_loss_aggregate_page_visibility:'
const SENSITIVE_VALUE_MASK = '***'
const NEW_RECORD_VISIBLE_DURATION_MS = 10_000
const SENSITIVE_VALUE_CLICK_REVEAL_DURATION_MS = 3_000
const SENSITIVE_VALUE_HOVER_DELAY_MS = 2_000
const SENSITIVE_VALUE_HOVER_LEAVE_DURATION_MS = 3_000
const RECORD_JUMP_HIGHLIGHT_DURATION_MS = 2_400
const SUMMARY_METRIC_CURRENT_CAPITAL = 'current-capital'
const SUMMARY_METRIC_TOTAL_PNL = 'total-pnl'
const SUMMARY_METRIC_WIN_RATE = 'win-rate'
const SUMMARY_METRIC_PROFIT_LOSS_RATIO = 'profit-loss-ratio'
const DEFAULT_LEDGER_LABEL_COLOR = 'red'
const LEDGER_LABEL_COLOR_OPTIONS = [
  { value: 'red', color: '#ef4444' },
  { value: 'orange', color: '#f97316' },
  { value: 'yellow', color: '#facc15' },
  { value: 'light_green', color: '#86efac' },
  { value: 'cyan', color: '#22d3ee' },
  { value: 'blue', color: '#3b82f6' },
  { value: 'pink', color: '#ec4899' },
  { value: 'gray', color: '#9ca3af' },
]
const LEDGER_LABEL_COLOR_MAP_ENTRIES = [
  ...LEDGER_LABEL_COLOR_OPTIONS,
  { value: 'black', color: '#111827' },
  { value: 'white', color: '#f8fafc' },
]
const LEDGER_LABEL_COLOR_MAP = new Map(
  LEDGER_LABEL_COLOR_MAP_ENTRIES.map((option) => [option.value, option.color]),
)
const LEDGER_LABEL_COLOR_OPTION_SET = new Set(
  LEDGER_LABEL_COLOR_OPTIONS.map((option) => option.value),
)

const readActiveLedgerId = () => {
  try {
    return String(localStorage.getItem(ACTIVE_LEDGER_STORAGE_KEY) || '').trim()
  } catch {
    return ''
  }
}

const readLedgerSensitiveVisibility = (ledgerId) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  if (!normalizedLedgerId || normalizedLedgerId === ALL_LEDGERS_OPTION_ID || normalizedLedgerId === LABEL_STATS_OPTION_ID) return false
  try {
    return localStorage.getItem(`${LEDGER_SENSITIVE_VISIBILITY_STORAGE_KEY_PREFIX}${normalizedLedgerId}`) === '1'
  } catch {
    return false
  }
}

const persistActiveLedgerId = (ledgerId) => {
  try {
    if (ledgerId) {
      localStorage.setItem(ACTIVE_LEDGER_STORAGE_KEY, ledgerId)
      return
    }
    localStorage.removeItem(ACTIVE_LEDGER_STORAGE_KEY)
  } catch {
    // ignore localStorage persistence failures
  }
}

const persistLedgerSensitiveVisibility = (ledgerId, isVisible) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  if (!normalizedLedgerId || normalizedLedgerId === ALL_LEDGERS_OPTION_ID || normalizedLedgerId === LABEL_STATS_OPTION_ID) return
  try {
    localStorage.setItem(
      `${LEDGER_SENSITIVE_VISIBILITY_STORAGE_KEY_PREFIX}${normalizedLedgerId}`,
      isVisible ? '1' : '0',
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const resolveLocalCurrencyStorageScopeId = (ledgerId) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  return normalizedLedgerId || ALL_LEDGERS_OPTION_ID
}

const resolveLocalCurrencyStorageKey = (storageKeyPrefix, ledgerId) =>
  `${storageKeyPrefix}${resolveLocalCurrencyStorageScopeId(ledgerId)}`

const readTrendChartVisible = (ledgerId) => {
  try {
    const storedValue = localStorage.getItem(
      resolveLocalCurrencyStorageKey(TREND_CHART_VISIBLE_STORAGE_KEY_PREFIX, ledgerId),
    )
    if (storedValue === null) return true
    return storedValue === '1'
  } catch {
    return true
  }
}

const persistTrendChartVisible = (ledgerId, isVisible) => {
  try {
    localStorage.setItem(
      resolveLocalCurrencyStorageKey(TREND_CHART_VISIBLE_STORAGE_KEY_PREFIX, ledgerId),
      isVisible ? '1' : '0',
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const readLocalCurrencyModeEnabled = (ledgerId) => {
  try {
    const storedValue = localStorage.getItem(
      resolveLocalCurrencyStorageKey(LOCAL_CURRENCY_MODE_ENABLED_STORAGE_KEY_PREFIX, ledgerId),
    )
    if (storedValue === null) return true
    return storedValue === '1'
  } catch {
    return true
  }
}

const persistLocalCurrencyModeEnabled = (ledgerId, isEnabled) => {
  try {
    localStorage.setItem(
      resolveLocalCurrencyStorageKey(LOCAL_CURRENCY_MODE_ENABLED_STORAGE_KEY_PREFIX, ledgerId),
      isEnabled ? '1' : '0',
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const readLocalCurrencyName = (ledgerId) => {
  try {
    return String(
      localStorage.getItem(resolveLocalCurrencyStorageKey(LOCAL_CURRENCY_NAME_STORAGE_KEY_PREFIX, ledgerId)) || '',
    ).trim()
  } catch {
    return ''
  }
}

const persistLocalCurrencyName = (ledgerId, value) => {
  try {
    localStorage.setItem(
      resolveLocalCurrencyStorageKey(LOCAL_CURRENCY_NAME_STORAGE_KEY_PREFIX, ledgerId),
      String(value || '').trim(),
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const readLocalCurrencyRate = (ledgerId) => {
  try {
    return String(
      localStorage.getItem(resolveLocalCurrencyStorageKey(LOCAL_CURRENCY_RATE_STORAGE_KEY_PREFIX, ledgerId)) || '',
    ).trim()
  } catch {
    return ''
  }
}

const persistLocalCurrencyRate = (ledgerId, value) => {
  try {
    localStorage.setItem(
      resolveLocalCurrencyStorageKey(LOCAL_CURRENCY_RATE_STORAGE_KEY_PREFIX, ledgerId),
      String(value || '').trim(),
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const readLedgerRecordInputSign = (ledgerId) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  if (!normalizedLedgerId || normalizedLedgerId === ALL_LEDGERS_OPTION_ID || normalizedLedgerId === LABEL_STATS_OPTION_ID) return '+'
  try {
    const storedValue = localStorage.getItem(`${LEDGER_RECORD_INPUT_SIGN_STORAGE_KEY_PREFIX}${normalizedLedgerId}`)
    return storedValue === '-' ? '-' : '+'
  } catch {
    return '+'
  }
}

const persistLedgerRecordInputSign = (ledgerId, sign) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  if (!normalizedLedgerId || normalizedLedgerId === ALL_LEDGERS_OPTION_ID || normalizedLedgerId === LABEL_STATS_OPTION_ID) return
  try {
    localStorage.setItem(
      `${LEDGER_RECORD_INPUT_SIGN_STORAGE_KEY_PREFIX}${normalizedLedgerId}`,
      sign === '-' ? '-' : '+',
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const readLedgerLabelPanelVisible = (ledgerId) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  if (!normalizedLedgerId || normalizedLedgerId === ALL_LEDGERS_OPTION_ID || normalizedLedgerId === LABEL_STATS_OPTION_ID) return false
  try {
    return localStorage.getItem(`${LEDGER_LABEL_PANEL_VISIBLE_STORAGE_KEY_PREFIX}${normalizedLedgerId}`) === '1'
  } catch {
    return false
  }
}

const persistLedgerLabelPanelVisible = (ledgerId, isVisible) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  if (!normalizedLedgerId || normalizedLedgerId === ALL_LEDGERS_OPTION_ID || normalizedLedgerId === LABEL_STATS_OPTION_ID) return
  try {
    localStorage.setItem(
      `${LEDGER_LABEL_PANEL_VISIBLE_STORAGE_KEY_PREFIX}${normalizedLedgerId}`,
      isVisible ? '1' : '0',
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const readLedgerLabelSelectedColor = (ledgerId) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  if (!normalizedLedgerId || normalizedLedgerId === ALL_LEDGERS_OPTION_ID || normalizedLedgerId === LABEL_STATS_OPTION_ID) return DEFAULT_LEDGER_LABEL_COLOR
  try {
    const storedValue = String(
      localStorage.getItem(`${LEDGER_LABEL_SELECTED_COLOR_STORAGE_KEY_PREFIX}${normalizedLedgerId}`) || '',
    ).trim()
    return LEDGER_LABEL_COLOR_OPTION_SET.has(storedValue) ? storedValue : DEFAULT_LEDGER_LABEL_COLOR
  } catch {
    return DEFAULT_LEDGER_LABEL_COLOR
  }
}

const persistLedgerLabelSelectedColor = (ledgerId, color) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  if (!normalizedLedgerId || normalizedLedgerId === ALL_LEDGERS_OPTION_ID || normalizedLedgerId === LABEL_STATS_OPTION_ID) return
  const normalizedColor = LEDGER_LABEL_COLOR_OPTION_SET.has(color) ? color : DEFAULT_LEDGER_LABEL_COLOR
  try {
    localStorage.setItem(
      `${LEDGER_LABEL_SELECTED_COLOR_STORAGE_KEY_PREFIX}${normalizedLedgerId}`,
      normalizedColor,
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const readLabelStatsSelectedKeys = () => {
  try {
    const parsed = JSON.parse(localStorage.getItem(LABEL_STATS_SELECTED_KEYS_STORAGE_KEY) || '[]')
    return Array.isArray(parsed)
      ? parsed.map((item) => String(item || '').trim().toLocaleLowerCase()).filter(Boolean)
      : []
  } catch {
    return []
  }
}

const persistLabelStatsSelectedKeys = (labelKeys) => {
  const normalizedKeys = Array.isArray(labelKeys)
    ? labelKeys.map((item) => String(item || '').trim().toLocaleLowerCase()).filter(Boolean)
    : []
  try {
    localStorage.setItem(
      LABEL_STATS_SELECTED_KEYS_STORAGE_KEY,
      JSON.stringify([...new Set(normalizedKeys)]),
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const readAggregatePageVisibility = (pageId) => {
  const normalizedPageId = String(pageId || '').trim()
  if (normalizedPageId !== ALL_LEDGERS_OPTION_ID && normalizedPageId !== LABEL_STATS_OPTION_ID) return false
  try {
    return localStorage.getItem(`${AGGREGATE_PAGE_VISIBILITY_STORAGE_KEY_PREFIX}${normalizedPageId}`) === '1'
  } catch {
    return false
  }
}

const persistAggregatePageVisibility = (pageId, isVisible) => {
  const normalizedPageId = String(pageId || '').trim()
  if (normalizedPageId !== ALL_LEDGERS_OPTION_ID && normalizedPageId !== LABEL_STATS_OPTION_ID) return
  try {
    localStorage.setItem(
      `${AGGREGATE_PAGE_VISIBILITY_STORAGE_KEY_PREFIX}${normalizedPageId}`,
      isVisible ? '1' : '0',
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const snapshot = ref({
  items: [],
  active_ledger_id: '',
  record_page: {
    page: 1,
    page_size: 20,
    total_records: 0,
    total_pages: 1,
    unfiltered_total_records: 0,
    records: [],
  },
  view_summary: {},
  chart_points: [],
})
const recordPageMeta = ref({
  page: 1,
  pageSize: 20,
  totalRecords: 0,
  totalPages: 1,
  unfilteredTotalRecords: 0,
  records: [],
})
const activeLedgerId = ref(readActiveLedgerId())
const loading = ref(false)
const errorText = ref('')
const creatingLedger = ref(false)
const deletingLedgerId = ref('')
const savingLedger = ref(false)
const creatingRecord = ref(false)
const creatingLabel = ref(false)
const deletingRecordId = ref('')
const deletingLabelId = ref('')
const togglingLedgerIncludeInAllStats = ref(false)
const renamingRecordId = ref('')
const savingRecordEdit = ref(false)
const editingRecordAmountId = ref('')
const editingRecordAmountDraft = ref('')
const editingRecordTimeId = ref('')
const editingRecordTimeDraft = ref('')
const showSensitiveValues = ref(readLedgerSensitiveVisibility(activeLedgerId.value))
const localCurrencyModeEnabled = ref(readLocalCurrencyModeEnabled(activeLedgerId.value))
const localCurrencyNameDraft = ref(readLocalCurrencyName(activeLedgerId.value))
const localCurrencyRateDraft = ref(readLocalCurrencyRate(activeLedgerId.value))
const useLocalCurrencyForRecordInput = ref(false)
const recordAmountSignMode = ref(readLedgerRecordInputSign(activeLedgerId.value))
const labelPanelVisible = ref(readLedgerLabelPanelVisible(activeLedgerId.value))
const labelColorMenuOpen = ref(false)
const selectedLabelColor = ref(readLedgerLabelSelectedColor(activeLedgerId.value))
const activeLabelIds = ref([])
const justCreatedActiveLabelIds = ref([])
const isLedgerTitleEditing = ref(false)
const ledgerDropdownOpen = ref(false)
const labelStatsExpanded = ref(false)
const activeLabelStatKeys = ref(readLabelStatsSelectedKeys())
const allLedgersPageVisible = ref(readAggregatePageVisibility(ALL_LEDGERS_OPTION_ID))
const labelStatsPageVisible = ref(readAggregatePageVisibility(LABEL_STATS_OPTION_ID))
const ledgerRecordsPage = ref(1)
const aggregateRecordsPage = ref(1)
const ledgerDropdownRef = ref(null)
const labelStatsOptionRef = ref(null)
const ledgerRecordsTableRef = ref(null)
const recordSearchInputRef = ref(null)
const initialCapitalInputRef = ref(null)
const recordAmountInputRef = ref(null)
const recordAliasInputRef = ref(null)
const importInputRef = ref(null)
const recordEditorInputRef = ref(null)
const pendingRecordJumpTarget = ref(null)
const pendingRecordAmountAutoFocusLedgerId = ref('')
const temporarilyVisibleRecordLedgerId = ref('')
const temporarilyVisibleRecordId = ref('')
const jumpHighlightedRecordLedgerId = ref('')
const jumpHighlightedRecordId = ref('')
const revealedTrendChartKeys = ref([])
const revealedSensitiveValueKeys = ref([])
const trendChartVisible = ref(readTrendChartVisible(activeLedgerId.value))
const recordSearchVisible = ref(false)

const ledgerAliasDraft = ref('')
const initialCapitalDraft = ref('')
const newRecordAmount = ref('')
const newRecordAlias = ref('')
const newLabelName = ref('')
const renameRecordAliasDraft = ref('')
const recordSearchDraft = ref('')
const appliedRecordSearchKeyword = ref('')

let temporarilyVisibleRecordTimerId = null
let jumpHighlightedRecordTimerId = null
let sensitiveValueHoverDelayTimerId = null
let sensitiveValueHoverPendingKey = ''
let shouldPreserveRecordInlineEditOnLedgerSync = false
let ledgerLoadRequestSeq = 0
const sensitiveValueClickRevealTimerIds = new Map()
const sensitiveValueHoverLeaveTimerIds = new Map()
const sensitiveValueHoverActiveKeys = new Set()

const { addToast } = useToast()
const { resolvedProfitLossRecordsPageSize } = useAccountRecordPaginationPreferences()
const defaultRecordAliasText = computed(() =>
  tGlobal('ui.app.text.profit_loss_stats_record_alias_default'),
)

const normalizeLabelStatKey = (value) => String(value || '').trim().toLocaleLowerCase()

const clampPage = (page, totalPages) => {
  const normalizedTotalPages = Math.max(1, Number(totalPages) || 1)
  const numericPage = Number(page)
  if (!Number.isFinite(numericPage)) return 1
  return Math.min(normalizedTotalPages, Math.max(1, Math.trunc(numericPage)))
}

const paginateItems = (items, currentPage, pageSize) => {
  const normalizedItems = Array.isArray(items) ? items : []
  const startIndex = (currentPage - 1) * pageSize
  return normalizedItems.slice(startIndex, startIndex + pageSize)
}

const ledgers = computed(() => (Array.isArray(snapshot.value?.items) ? snapshot.value.items : []))
const isSystemLedger = (ledger) => ledger?.is_system === true
const systemLedgers = computed(() =>
  ledgers.value
    .filter((ledger) => isSystemLedger(ledger))
    .sort((left, right) => {
      const leftOrder = SYSTEM_LEDGER_KEY_ORDER[String(left?.system_key || '')] ?? 10_000
      const rightOrder = SYSTEM_LEDGER_KEY_ORDER[String(right?.system_key || '')] ?? 10_000
      if (leftOrder !== rightOrder) return leftOrder - rightOrder
      return String(left?.id || '').localeCompare(String(right?.id || ''))
    }),
)
const regularLedgers = computed(() => ledgers.value.filter((ledger) => !isSystemLedger(ledger)))
const profitLossChartPoints = computed(() =>
  Array.isArray(snapshot.value?.chart_points) ? snapshot.value.chart_points : [],
)
const selectedLabelStatKeysSet = computed(() => new Set(activeLabelStatKeys.value))
const isLabelStatsSelected = computed(() => activeLedgerId.value === LABEL_STATS_OPTION_ID)
const selectionMode = computed(() => {
  if (activeLedgerId.value === LABEL_STATS_OPTION_ID) return PROFIT_LOSS_VIEW_LABEL
  return activeLedgerId.value === ALL_LEDGERS_OPTION_ID ? PROFIT_LOSS_VIEW_ALL : PROFIT_LOSS_VIEW_LEDGER
})
const isLedgerSelected = computed(() => selectionMode.value === PROFIT_LOSS_VIEW_LEDGER)
const isAllLedgersSelected = computed(() => selectionMode.value === PROFIT_LOSS_VIEW_ALL)
const isAggregateSelection = computed(() => selectionMode.value !== PROFIT_LOSS_VIEW_LEDGER)
const buildProfitLossRecordPage = (page = {}) => ({
  page: clampPage(page.page, page.total_pages),
  pageSize: Number(page.page_size) || resolvedProfitLossRecordsPageSize.value,
  totalRecords: Math.max(0, Number(page.total_records) || 0),
  totalPages: Math.max(1, Number(page.total_pages) || 1),
  unfilteredTotalRecords: Math.max(0, Number(page.unfiltered_total_records) || 0),
  records: Array.isArray(page.records) ? page.records : [],
})
const buildProfitLossRecordPageEntry = (payload) => ({
  payload: payload || null,
  recordPage: buildProfitLossRecordPage(payload?.record_page || {}),
})
const currentProfitLossRecordsPageNumber = computed(() =>
  isAggregateSelection.value ? aggregateRecordsPage.value : ledgerRecordsPage.value,
)
const fetchProfitLossRecordPage = async (targetPage) => {
  const { data } = await api.get('/account/profit-loss-ledgers', {
    params: buildLedgerRequestParams({ pageOverride: targetPage }),
  })
  return buildProfitLossRecordPageEntry(data || {})
}
const {
  currentEntry: currentProfitLossRecordPageEntry,
  isCurrentPageLoading: recordsLoading,
  clearPageCache: clearProfitLossRecordPageCache,
  ensurePageWindow: ensureProfitLossRecordPageWindow,
  setPageEntry: setProfitLossRecordPageEntry,
} = useAdjacentPageCache({
  page: currentProfitLossRecordsPageNumber,
  totalPages: computed(() => recordPageMeta.value.totalPages),
  fetchPage: fetchProfitLossRecordPage,
  getRecords: (entry) => entry?.recordPage?.records,
})
const currentRecordPage = computed(() =>
  currentProfitLossRecordPageEntry.value?.recordPage || recordPageMeta.value,
)
const activeLedger = computed(
  () =>
    !isLedgerSelected.value
      ? null
      : ledgers.value.find((item) => String(item?.id || '') === activeLedgerId.value) || null,
)
const isActiveLedgerSystem = computed(() => isSystemLedger(activeLedger.value))
const canEditActiveLedgerTitle = computed(() => Boolean(activeLedger.value) && !isActiveLedgerSystem.value)
const isActiveLedgerIncludedInAllStats = computed(
  () => activeLedger.value?.include_in_all_stats !== false,
)
const activeRecords = computed(() => (isLedgerSelected.value ? currentRecordPage.value.records : []))
const ledgersIncludedInAllStats = computed(() =>
  ledgers.value.filter((ledger) => ledger?.include_in_all_stats !== false),
)
const getResolvedRecordLabels = (record) => {
  if (Array.isArray(record?.resolved_labels)) return record.resolved_labels.filter(Boolean)
  const labelIds = Array.isArray(record?.label_ids) ? record.label_ids : []
  return labelIds
    .map((labelId) => activeLedgerLabelMap.value.get(String(labelId || '').trim()))
    .filter(Boolean)
}
const normalizeRecordSearchKeyword = (value) => String(value || '').trim().toLocaleLowerCase()
const doesRecordMatchSearch = (record, keyword = appliedRecordSearchKeyword.value) => {
  const normalizedKeyword = normalizeRecordSearchKeyword(keyword)
  if (!normalizedKeyword) return true
  const aliasText = normalizeRecordSearchKeyword(record?.alias)
  if (aliasText.includes(normalizedKeyword)) return true
  return getResolvedRecordLabels(record).some((label) =>
    normalizeRecordSearchKeyword(label?.name).includes(normalizedKeyword),
  )
}
const filterRecordsBySearchKeyword = (records) => {
  const sourceRecords = Array.isArray(records) ? records : []
  if (!appliedRecordSearchKeyword.value) return sourceRecords
  return sourceRecords.filter((record) => doesRecordMatchSearch(record))
}
const filteredActiveRecords = computed(() =>
  activeRecords.value,
)
const ledgerRecordsTotalPages = computed(() =>
  isLedgerSelected.value ? currentRecordPage.value.totalPages : 1,
)
const pagedActiveRecords = computed(() =>
  activeRecords.value,
)
const allLedgerLabels = computed(() =>
  Array.isArray(activeLedger.value?.labels) ? activeLedger.value.labels : [],
)
const activeLedgerLabels = computed(() =>
  allLedgerLabels.value.filter((label) => label?.is_selectable !== false),
)
const activeLedgerLabelMap = computed(
  () => new Map(allLedgerLabels.value.map((label) => [String(label?.id || ''), label])),
)
const selectedLabelColorHex = computed(
  () => LEDGER_LABEL_COLOR_MAP.get(selectedLabelColor.value) || LEDGER_LABEL_COLOR_MAP.get(DEFAULT_LEDGER_LABEL_COLOR),
)
const editingRecord = computed(
  () =>
    activeRecords.value.find((record) => String(record?.id || '') === renamingRecordId.value) ||
    null,
)
const activeEditingRecordId = computed(
  () => renamingRecordId.value || editingRecordAmountId.value || editingRecordTimeId.value || '',
)
const activeEditingField = computed(() => {
  if (editingRecordAmountId.value) return 'amount'
  if (renamingRecordId.value) return 'alias'
  if (editingRecordTimeId.value) return 'time'
  return ''
})
const activeEditingRecord = computed(
  () =>
    activeRecords.value.find((record) => String(record?.id || '') === activeEditingRecordId.value) ||
    null,
)
const isRecordEditorVisible = computed(
  () => Boolean(activeEditingField.value && activeEditingRecord.value),
)
const isRecordLabelEditMode = computed(() => Boolean(isRecordEditorVisible.value && activeEditingRecord.value))
const isLabelPanelShown = computed(() => Boolean(labelPanelVisible.value || isRecordLabelEditMode.value))
const activeRecordLabelIds = computed(() =>
  Array.isArray(activeEditingRecord.value?.label_ids) ? activeEditingRecord.value.label_ids : [],
)
const allLedgerLabelStatOptions = computed(() => {
  const optionMap = new Map()

  for (const ledger of ledgers.value) {
    const ledgerId = String(ledger?.id || '').trim()
    if (!ledgerId) continue

    for (const label of Array.isArray(ledger?.labels) ? ledger.labels : []) {
      const labelId = String(label?.id || '').trim()
      const labelName = String(label?.name || '').trim()
      if (!labelId || !labelName) continue
      const isSelectable = label?.is_selectable !== false
      const matchedRecordCount = Number(label?.record_count || 0)
      if (!isSelectable && matchedRecordCount <= 0) continue
      const labelKey = normalizeLabelStatKey(label?.key || labelName)
      if (!labelKey) continue

      if (!optionMap.has(labelKey)) {
        optionMap.set(labelKey, {
          key: labelKey,
          name: labelName,
          color: String(label?.color || '').trim() || DEFAULT_LEDGER_LABEL_COLOR,
          source_labels: [],
          matched_record_count: 0,
        })
      }

      const option = optionMap.get(labelKey)
      option.source_labels.push({
        ledger_id: ledgerId,
        ledger_alias: String(ledger?.alias || '').trim(),
        label_id: labelId,
      })
      option.matched_record_count += matchedRecordCount
    }
  }

  return [...optionMap.values()].sort((left, right) =>
    String(left.name || '').localeCompare(String(right.name || ''), 'zh-CN', { sensitivity: 'base' }),
  )
})
const selectedLabelStatOptions = computed(() =>
  allLedgerLabelStatOptions.value.filter((item) => selectedLabelStatKeysSet.value.has(item.key)),
)
const labelStatsRequiredLabelIdsByLedger = computed(() => {
  const ledgerToLabelMap = new Map()
  const requiredLabelCount = selectedLabelStatKeysSet.value.size
  if (!requiredLabelCount) return new Map()

  for (const option of selectedLabelStatOptions.value) {
    for (const source of option.source_labels || []) {
      const ledgerId = String(source?.ledger_id || '').trim()
      const labelId = String(source?.label_id || '').trim()
      if (!ledgerId || !labelId) continue
      if (!ledgerToLabelMap.has(ledgerId)) ledgerToLabelMap.set(ledgerId, new Map())
      ledgerToLabelMap.get(ledgerId).set(option.key, labelId)
    }
  }

  return new Map(
    [...ledgerToLabelMap.entries()]
      .filter(([, labelMap]) => labelMap.size === requiredLabelCount)
      .map(([ledgerId, labelMap]) => [ledgerId, [...labelMap.values()]]),
  )
})
const currentTrendChartRevealKey = computed(() =>
  isLedgerSelected.value
    ? String(activeLedger.value?.id || '').trim()
    : isAllLedgersSelected.value
      ? ALL_LEDGERS_OPTION_ID
      : `${LABEL_STATS_OPTION_ID}:${[...selectedLabelStatKeysSet.value].sort().join('|') || '__EMPTY__'}`,
)
const currentTrendChartStorageScopeKey = computed(() => currentTrendChartRevealKey.value)
const currentSensitiveValueScopeKey = computed(() => currentTrendChartRevealKey.value)
const buildFilteredLedgerStatsView = (ledger, filteredRecords) => {
  const sourceRecords = Array.isArray(filteredRecords) ? filteredRecords : []
  const initialCapitalText = String(ledger?.initial_capital_text ?? ledger?.initial_capital ?? '0')
  const initialCapital = Number(initialCapitalText)
  const totalPnl = sourceRecords.reduce(
    (sum, record) => sum + Number(record?.realized_pnl_text ?? record?.realized_pnl ?? 0),
    0,
  )
  const currentCapital = (Number.isFinite(initialCapital) ? initialCapital : 0) + totalPnl

  return {
    ...ledger,
    records: sourceRecords,
    total_realized_pnl: totalPnl,
    total_realized_pnl_text: formatPlainNumberText(totalPnl),
    current_capital: currentCapital,
    current_capital_text: formatPlainNumberText(currentCapital),
    record_count: sourceRecords.length,
  }
}
const buildAggregateReadonlyRecord = (ledger, record, labelMap) => {
  const recordLabelIds = (Array.isArray(record?.label_ids) ? record.label_ids : [])
    .map((labelId) => String(labelId || '').trim())
    .filter(Boolean)
  const ledgerId = String(ledger?.id || '').trim()

  return {
    ...record,
    source_key: `${ledgerId}:${String(record?.id || '').trim()}`,
    source_ledger_id: ledgerId,
    source_ledger_alias: String(ledger?.alias || '').trim(),
    resolved_labels: recordLabelIds.map((labelId) => labelMap.get(labelId)).filter(Boolean),
    sort_timestamp: new Date(record?.created_at || '').getTime(),
  }
}
const sortAggregateReadonlyRecords = (items) =>
  [...items].sort((left, right) => {
    const leftTimestamp = Number.isFinite(left.sort_timestamp) ? left.sort_timestamp : 0
    const rightTimestamp = Number.isFinite(right.sort_timestamp) ? right.sort_timestamp : 0
    if (rightTimestamp !== leftTimestamp) return rightTimestamp - leftTimestamp
    return String(right.source_key || '').localeCompare(String(left.source_key || ''))
  })
const labelStatsLedgers = computed(() =>
  ledgers.value.flatMap((ledger) => {
    const ledgerId = String(ledger?.id || '').trim()
    const requiredLabelIds = labelStatsRequiredLabelIdsByLedger.value.get(ledgerId)
    if (!ledgerId || !requiredLabelIds?.length) return []

    const filteredRecords = (Array.isArray(ledger?.records) ? ledger.records : []).filter((record) =>
      requiredLabelIds.every((labelId) =>
        (Array.isArray(record?.label_ids) ? record.label_ids : []).some(
          (recordLabelId) => String(recordLabelId || '').trim() === labelId,
        ),
      ),
    )
    if (!filteredRecords.length) return []
    return [buildFilteredLedgerStatsView(ledger, filteredRecords)]
  }),
)
const allLedgersRecords = computed(() => {
  const items = []

  for (const ledger of ledgersIncludedInAllStats.value) {
    const labelMap = new Map(
      (Array.isArray(ledger?.labels) ? ledger.labels : []).map((label) => [String(label?.id || '').trim(), label]),
    )
    for (const record of Array.isArray(ledger?.records) ? ledger.records : []) {
      items.push(buildAggregateReadonlyRecord(ledger, record, labelMap))
    }
  }

  return sortAggregateReadonlyRecords(items)
})
const selectedLedgers = computed(() => {
  if (isLabelStatsSelected.value) return labelStatsLedgers.value
  if (isAllLedgersSelected.value) return ledgersIncludedInAllStats.value
  return activeLedger.value ? [activeLedger.value] : []
})
const labelStatsRecords = computed(() => {
  const items = []

  for (const ledger of ledgers.value) {
    const ledgerId = String(ledger?.id || '').trim()
    const requiredLabelIds = labelStatsRequiredLabelIdsByLedger.value.get(ledgerId)
    if (!ledgerId || !requiredLabelIds?.length) continue

    const labelMap = new Map(
      (Array.isArray(ledger?.labels) ? ledger.labels : []).map((label) => [String(label?.id || '').trim(), label]),
    )

    for (const record of Array.isArray(ledger?.records) ? ledger.records : []) {
      const recordLabelIds = (Array.isArray(record?.label_ids) ? record.label_ids : []).map((labelId) => String(labelId || '').trim())
      if (!requiredLabelIds.every((labelId) => recordLabelIds.includes(labelId))) continue

      items.push(buildAggregateReadonlyRecord(ledger, record, labelMap))
    }
  }

  return sortAggregateReadonlyRecords(items)
})
const aggregateReadonlyRecords = computed(() =>
  isAggregateSelection.value ? currentRecordPage.value.records : [],
)
const filteredAggregateReadonlyRecords = computed(() =>
  aggregateReadonlyRecords.value,
)
const aggregateRecordsTotalPages = computed(() =>
  isAggregateSelection.value ? currentRecordPage.value.totalPages : 1,
)
const pagedAggregateReadonlyRecords = computed(() =>
  aggregateReadonlyRecords.value,
)
const currentAggregatePageValuesVisible = computed(() =>
  isAllLedgersSelected.value ? allLedgersPageVisible.value : labelStatsPageVisible.value,
)
const isTrendChartProtected = computed(() => {
  if (!hasLedgers.value) return false
  if (isAggregateSelection.value) return !currentAggregatePageValuesVisible.value
  return Boolean(activeLedger.value) && !showSensitiveValues.value
})
const isTrendChartRevealed = computed(() =>
  Boolean(
    currentTrendChartRevealKey.value &&
      revealedTrendChartKeys.value.includes(currentTrendChartRevealKey.value),
  ),
)
const isTrendChartMasked = computed(
  () => isTrendChartProtected.value && !isTrendChartRevealed.value,
)
const hasLedgers = computed(() => ledgers.value.length > 0)
const hasRegularLedgers = computed(() => regularLedgers.value.length > 0)
const shouldShowLedgerCreationHint = computed(() => !loading.value && !hasRegularLedgers.value)
const activeLedgerUnfilteredRecordCount = computed(() =>
  isLedgerSelected.value ? currentRecordPage.value.unfilteredTotalRecords : 0,
)
const activeLedgerFilteredRecordCount = computed(() =>
  isLedgerSelected.value ? currentRecordPage.value.totalRecords : 0,
)
const shouldShowActiveRecordsEmpty = computed(() =>
  isLedgerSelected.value && activeLedgerUnfilteredRecordCount.value <= 0,
)
const shouldShowActiveRecordsSearchEmpty = computed(() =>
  isLedgerSelected.value &&
  activeLedgerUnfilteredRecordCount.value > 0 &&
  activeLedgerFilteredRecordCount.value <= 0,
)
const aggregateUnfilteredRecordCount = computed(() =>
  isAggregateSelection.value ? currentRecordPage.value.unfilteredTotalRecords : 0,
)
const aggregateFilteredRecordCount = computed(() =>
  isAggregateSelection.value ? currentRecordPage.value.totalRecords : 0,
)
const shouldShowAggregateRecordsEmpty = computed(() =>
  isAggregateSelection.value && aggregateUnfilteredRecordCount.value <= 0,
)
const shouldShowAggregateRecordsSearchEmpty = computed(() =>
  isAggregateSelection.value &&
  aggregateUnfilteredRecordCount.value > 0 &&
  aggregateFilteredRecordCount.value <= 0,
)

const resolveExistingLedgerId = (items, ...candidates) => {
  const availableIds = new Set(
    (Array.isArray(items) ? items : [])
      .map((item) => String(item?.id || '').trim())
      .filter(Boolean),
  )
  for (const candidate of candidates) {
    const normalized = String(candidate || '').trim()
    if (normalized === ALL_LEDGERS_OPTION_ID) return normalized
    if (normalized === LABEL_STATS_OPTION_ID) return normalized
    if (normalized && availableIds.has(normalized)) return normalized
  }
  return Array.isArray(items) && items.length ? String(items[0]?.id || '').trim() : ''
}

const applySnapshot = (payload, { preferredLedgerId = '' } = {}) => {
  const items = Array.isArray(payload?.items) ? payload.items : []
  const nextActiveFromPayload = String(payload?.active_ledger_id || '').trim()
  const nextRecordPage = payload?.record_page || snapshot.value.record_page
  snapshot.value = {
    ...payload,
    items,
    active_ledger_id: nextActiveFromPayload,
    record_page: nextRecordPage,
    view_summary: payload?.view_summary || {},
    chart_points: Array.isArray(payload?.chart_points) ? payload.chart_points : [],
  }
  recordPageMeta.value = buildProfitLossRecordPage(nextRecordPage)
  activeLedgerId.value = resolveExistingLedgerId(
    items,
    preferredLedgerId,
    activeLedgerId.value,
    nextActiveFromPayload,
  )
  const responsePage = Number(payload?.record_page?.page)
  if (Number.isFinite(responsePage) && responsePage > 0) {
    if (activeLedgerId.value === ALL_LEDGERS_OPTION_ID || activeLedgerId.value === LABEL_STATS_OPTION_ID) {
      aggregateRecordsPage.value = responsePage
    } else {
      ledgerRecordsPage.value = responsePage
    }
  }
}

const patchLedgerSnapshotItem = (ledgerId, patch) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  if (!normalizedLedgerId || !Array.isArray(snapshot.value?.items)) return false
  let matched = false
  const nextItems = snapshot.value.items.map((item) => {
    if (String(item?.id || '').trim() !== normalizedLedgerId) return item
    matched = true
    return {
      ...item,
      ...(patch && typeof patch === 'object' ? patch : {}),
    }
  })
  if (!matched) return false
  snapshot.value = {
    ...snapshot.value,
    items: nextItems,
  }
  return true
}

const resolveLedgerIncludedInAllStatsFromPayload = (payload, ledgerId) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  if (!normalizedLedgerId) return null
  const items = Array.isArray(payload?.items) ? payload.items : []
  const matchedLedger =
    items.find((item) => String(item?.id || '').trim() === normalizedLedgerId) || null
  if (!matchedLedger || !Object.prototype.hasOwnProperty.call(matchedLedger, 'include_in_all_stats')) {
    return null
  }
  return matchedLedger.include_in_all_stats !== false
}

const clearErrorText = () => {
  errorText.value = ''
}

const showToast = (preference, message = tGlobal(preference), type = 'success') => {
  addToast({
    preference,
    title: tGlobal('ui.app.text.profit_loss_stats_title'),
    message,
    type,
    duration: 1800,
  })
}

const showErrorToast = (preference, error) =>
  showToast(preference, getApiErrorMessage(error, preference), 'error')

const getApiErrorMessage = (error, fallbackKey) =>
  error?.response?.data?.detail || error?.message || tGlobal(fallbackKey)

const normalizeDecimalInput = (rawValue, { allowNegative = true } = {}) => {
  const source = String(rawValue ?? '').replace(/[^\d.-]/g, '')
  if (!source) return ''
  const hasNegative = allowNegative && source.includes('-')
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

const normalizeComparableDecimal = (rawValue, { emptyAsZero = false } = {}) => {
  const text = String(rawValue ?? '').trim()
  if (!text) return emptyAsZero ? '0' : ''
  const numeric = Number(text)
  if (!Number.isFinite(numeric)) return text
  return formatPlainNumberText(numeric)
}

const isValidDecimalText = (rawValue, { allowNegative = true, allowEmpty = false } = {}) => {
  const text = String(rawValue ?? '').trim()
  if (!text) return allowEmpty
  if (!allowNegative && text.startsWith('-')) return false
  return Number.isFinite(Number(text))
}

const formatInputAmount = (value) => formatPlainNumberText(value ?? '')

const formatAmount = (value, { signed = false } = {}) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return '--'
  const rounded = Math.round(numeric * 100) / 100
  const absoluteText = Math.abs(rounded).toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })
  if (rounded < 0) return `-${absoluteText}`
  if (signed && rounded > 0) return `+${absoluteText}`
  return absoluteText
}

const formatWinRateText = (positiveCount, lossCount) => {
  const denominator = Number(positiveCount) + Number(lossCount)
  if (!Number.isFinite(denominator) || denominator <= 0) return '0.00%'
  const rate = (Number(positiveCount) / denominator) * 100
  return `${formatAmount(rate)}%`
}

const formatProfitLossRatioText = (profitAbsSum, lossAbsSum) => {
  const profit = Math.abs(Number(profitAbsSum))
  const loss = Math.abs(Number(lossAbsSum))

  if (!Number.isFinite(profit) && !Number.isFinite(loss)) return '0.00 : 1'
  if (loss === 0) return `${formatAmount(Number.isFinite(profit) ? profit : 0)} : 1`
  if (profit === 0) return `${formatAmount(0)} : ${formatAmount(loss)}`

  return `${formatAmount(profit / loss)} : 1`
}

const clearTemporaryVisibleRecord = () => {
  temporarilyVisibleRecordLedgerId.value = ''
  temporarilyVisibleRecordId.value = ''
  if (temporarilyVisibleRecordTimerId !== null) {
    clearTimeout(temporarilyVisibleRecordTimerId)
    temporarilyVisibleRecordTimerId = null
  }
}

const setTemporaryVisibleRecord = (ledgerId, recordId) => {
  clearTemporaryVisibleRecord()
  const normalizedLedgerId = String(ledgerId || '').trim()
  const normalizedRecordId = String(recordId || '').trim()
  if (!normalizedLedgerId || !normalizedRecordId) return
  temporarilyVisibleRecordLedgerId.value = normalizedLedgerId
  temporarilyVisibleRecordId.value = normalizedRecordId
  temporarilyVisibleRecordTimerId = window.setTimeout(() => {
    clearTemporaryVisibleRecord()
  }, NEW_RECORD_VISIBLE_DURATION_MS)
}

const normalizeSensitiveValueKey = (key) => String(key || '').trim()

const clearSensitiveValueTimer = (timerMap, key) => {
  const normalizedKey = normalizeSensitiveValueKey(key)
  if (!normalizedKey || !timerMap.has(normalizedKey)) return
  clearTimeout(timerMap.get(normalizedKey))
  timerMap.delete(normalizedKey)
}

const showSensitiveValueKey = (key) => {
  const normalizedKey = normalizeSensitiveValueKey(key)
  if (!normalizedKey || revealedSensitiveValueKeys.value.includes(normalizedKey)) return
  revealedSensitiveValueKeys.value = [...revealedSensitiveValueKeys.value, normalizedKey]
}

const hideSensitiveValueKey = (key) => {
  const normalizedKey = normalizeSensitiveValueKey(key)
  if (!normalizedKey || !revealedSensitiveValueKeys.value.includes(normalizedKey)) return
  revealedSensitiveValueKeys.value = revealedSensitiveValueKeys.value.filter((item) => item !== normalizedKey)
}

const hideSensitiveValueKeyIfIdle = (key) => {
  const normalizedKey = normalizeSensitiveValueKey(key)
  if (
    !normalizedKey ||
    sensitiveValueHoverActiveKeys.has(normalizedKey) ||
    sensitiveValueClickRevealTimerIds.has(normalizedKey) ||
    sensitiveValueHoverLeaveTimerIds.has(normalizedKey)
  ) {
    return
  }
  hideSensitiveValueKey(normalizedKey)
}

const clearSensitiveValueHoverDelay = (key = '') => {
  const normalizedKey = normalizeSensitiveValueKey(key)
  if (normalizedKey && sensitiveValueHoverPendingKey !== normalizedKey) return
  if (sensitiveValueHoverDelayTimerId !== null) {
    clearTimeout(sensitiveValueHoverDelayTimerId)
    sensitiveValueHoverDelayTimerId = null
  }
  sensitiveValueHoverPendingKey = ''
}

const clearSensitiveValueReveals = () => {
  clearSensitiveValueHoverDelay()
  for (const timerId of sensitiveValueClickRevealTimerIds.values()) {
    clearTimeout(timerId)
  }
  for (const timerId of sensitiveValueHoverLeaveTimerIds.values()) {
    clearTimeout(timerId)
  }
  sensitiveValueClickRevealTimerIds.clear()
  sensitiveValueHoverLeaveTimerIds.clear()
  sensitiveValueHoverActiveKeys.clear()
  revealedSensitiveValueKeys.value = []
}

const revealSensitiveValueForDuration = (key) => {
  const normalizedKey = normalizeSensitiveValueKey(key)
  if (!normalizedKey) return
  showSensitiveValueKey(normalizedKey)
  clearSensitiveValueTimer(sensitiveValueClickRevealTimerIds, normalizedKey)
  sensitiveValueClickRevealTimerIds.set(
    normalizedKey,
    window.setTimeout(() => {
      sensitiveValueClickRevealTimerIds.delete(normalizedKey)
      hideSensitiveValueKeyIfIdle(normalizedKey)
    }, SENSITIVE_VALUE_CLICK_REVEAL_DURATION_MS),
  )
}

const startSensitiveValueHoverReveal = (key) => {
  const normalizedKey = normalizeSensitiveValueKey(key)
  if (!normalizedKey) return
  clearSensitiveValueHoverDelay()
  clearSensitiveValueTimer(sensitiveValueHoverLeaveTimerIds, normalizedKey)
  sensitiveValueHoverPendingKey = normalizedKey
  sensitiveValueHoverDelayTimerId = window.setTimeout(() => {
    if (sensitiveValueHoverPendingKey !== normalizedKey) return
    sensitiveValueHoverPendingKey = ''
    sensitiveValueHoverDelayTimerId = null
    sensitiveValueHoverActiveKeys.add(normalizedKey)
    showSensitiveValueKey(normalizedKey)
  }, SENSITIVE_VALUE_HOVER_DELAY_MS)
}

const stopSensitiveValueHoverReveal = (key) => {
  const normalizedKey = normalizeSensitiveValueKey(key)
  if (!normalizedKey) return
  clearSensitiveValueHoverDelay(normalizedKey)
  if (!sensitiveValueHoverActiveKeys.has(normalizedKey)) return
  sensitiveValueHoverActiveKeys.delete(normalizedKey)
  clearSensitiveValueTimer(sensitiveValueHoverLeaveTimerIds, normalizedKey)
  sensitiveValueHoverLeaveTimerIds.set(
    normalizedKey,
    window.setTimeout(() => {
      sensitiveValueHoverLeaveTimerIds.delete(normalizedKey)
      hideSensitiveValueKeyIfIdle(normalizedKey)
    }, SENSITIVE_VALUE_HOVER_LEAVE_DURATION_MS),
  )
}

const isSensitiveValueRevealed = (key) =>
  revealedSensitiveValueKeys.value.includes(normalizeSensitiveValueKey(key))

const resolveSummaryMetricRevealKey = (metricId) =>
  `summary:${currentSensitiveValueScopeKey.value}:${normalizeSensitiveValueKey(metricId)}`

const resolveRecordAmountRevealKey = (record) => {
  const sourceKey = String(record?.source_key || '').trim()
  const sourceLedgerId = String(record?.source_ledger_id || activeLedgerId.value || '').trim()
  const recordId = String(record?.id || '').trim()
  const normalizedRecordKey = sourceKey || (sourceLedgerId && recordId ? `${sourceLedgerId}:${recordId}` : '')
  return normalizedRecordKey ? `record:${currentSensitiveValueScopeKey.value}:${normalizedRecordKey}` : ''
}

const isSummaryMetricVisible = (metricId) =>
  summaryMetricsVisible.value || isSensitiveValueRevealed(resolveSummaryMetricRevealKey(metricId))

const handleSensitiveValueClick = (key, event) => {
  event?.stopPropagation?.()
  revealSensitiveValueForDuration(key)
}

const handleSummaryMetricSensitiveMouseEnter = (metricId) => {
  if (summaryMetricsVisible.value) return
  startSensitiveValueHoverReveal(resolveSummaryMetricRevealKey(metricId))
}

const handleSummaryMetricSensitiveMouseLeave = (metricId) => {
  stopSensitiveValueHoverReveal(resolveSummaryMetricRevealKey(metricId))
}

const handleRecordAmountSensitiveMouseEnter = (record) => {
  if (isRecordAmountVisible(record)) return
  startSensitiveValueHoverReveal(resolveRecordAmountRevealKey(record))
}

const handleRecordAmountSensitiveMouseLeave = (record) => {
  stopSensitiveValueHoverReveal(resolveRecordAmountRevealKey(record))
}

const clearJumpHighlightedRecord = () => {
  jumpHighlightedRecordLedgerId.value = ''
  jumpHighlightedRecordId.value = ''
  if (jumpHighlightedRecordTimerId !== null) {
    clearTimeout(jumpHighlightedRecordTimerId)
    jumpHighlightedRecordTimerId = null
  }
}

const setJumpHighlightedRecord = (ledgerId, recordId) => {
  clearJumpHighlightedRecord()
  const normalizedLedgerId = String(ledgerId || '').trim()
  const normalizedRecordId = String(recordId || '').trim()
  if (!normalizedLedgerId || !normalizedRecordId) return
  jumpHighlightedRecordLedgerId.value = normalizedLedgerId
  jumpHighlightedRecordId.value = normalizedRecordId
  jumpHighlightedRecordTimerId = window.setTimeout(() => {
    clearJumpHighlightedRecord()
  }, RECORD_JUMP_HIGHLIGHT_DURATION_MS)
}

const removeTrendChartRevealForKey = (key) => {
  const normalizedKey = String(key || '').trim()
  if (!normalizedKey) return
  revealedTrendChartKeys.value = revealedTrendChartKeys.value.filter((item) => item !== normalizedKey)
}

const clearTrendChartReveals = () => {
  revealedTrendChartKeys.value = []
}

const revealTrendChart = () => {
  if (!isTrendChartProtected.value) return
  const currentKey = currentTrendChartRevealKey.value
  if (!currentKey || revealedTrendChartKeys.value.includes(currentKey)) return
  revealedTrendChartKeys.value = [...revealedTrendChartKeys.value, currentKey]
}

const formatDateTimeText = (isoText) => {
  return formatDateTimeInAppTimeZone(isoText, {
    includeSeconds: true,
    replaceDateSlashes: true,
  })
}

const formatRecordDateText = (isoText) =>
  formatDateTimeInAppTimeZone(isoText, {
    includeTime: false,
    replaceDateSlashes: true,
  })

const formatRecordTimeText = (isoText) =>
  formatDateTimeInAppTimeZone(isoText, {
    includeDate: false,
    includeTime: true,
    includeSeconds: true,
  })

const formatRecordTimeInputText = (isoText) => {
  const parts = getDateTimePartsInAppTimeZone(isoText)
  if (!parts) return ''
  return `${parts.year}-${String(parts.month).padStart(2, '0')}-${String(parts.day).padStart(2, '0')} ${String(parts.hour).padStart(2, '0')}:${String(parts.minute).padStart(2, '0')}:${String(parts.second).padStart(2, '0')}`
}

const parseRecordTimeInputToUtcIso = (rawValue) => {
  const text = String(rawValue || '').trim()
  const matched = text.match(
    /^(\d{4})-(\d{2})-(\d{2})[\sT](\d{2}):(\d{2})(?::(\d{2}))?$/,
  )
  if (!matched) {
    throw new Error(tGlobal('ui.app.text.profit_loss_stats_record_time_invalid'))
  }
  const [, yearText, monthText, dayText, hourText, minuteText, secondText = '0'] = matched
  const utcDate = convertAppTimeZoneLocalToUtcDate({
    year: Number(yearText),
    month: Number(monthText),
    day: Number(dayText),
    hour: Number(hourText),
    minute: Number(minuteText),
    second: Number(secondText),
  })
  if (!(utcDate instanceof Date) || Number.isNaN(utcDate.getTime())) {
    throw new Error(tGlobal('ui.app.text.profit_loss_stats_record_time_invalid'))
  }
  return utcDate.toISOString()
}

const summarizeLedgerStats = (ledger) => {
  const records = Array.isArray(ledger?.records) ? ledger.records : []
  let totalPnl = 0
  let positiveCount = 0
  let lossCount = 0
  let profitAbsSum = 0
  let lossAbsSum = 0

  for (const record of records) {
    const pnl = Number(record?.realized_pnl_text ?? record?.realized_pnl ?? 0)
    if (!Number.isFinite(pnl)) continue
    totalPnl += pnl
    if (pnl < 0) {
      lossCount += 1
      lossAbsSum += Math.abs(pnl)
    } else if (pnl > 0) {
      positiveCount += 1
      profitAbsSum += pnl
    }
  }

  const initialCapital = Number(ledger?.initial_capital_text ?? ledger?.initial_capital ?? 0)
  return {
    currentCapital: (Number.isFinite(initialCapital) ? initialCapital : 0) + totalPnl,
    totalPnl,
    recordCount: records.length,
    positiveCount,
    lossCount,
    profitAbsSum,
    lossAbsSum,
  }
}

const buildStatsFromLedgers = (items) => {
  const source = Array.isArray(items) ? items : []
  return source.reduce(
    (summary, ledger) => {
      const ledgerStats = summarizeLedgerStats(ledger)
      summary.currentCapital += ledgerStats.currentCapital
      summary.totalPnl += ledgerStats.totalPnl
      summary.recordCount += ledgerStats.recordCount
      summary.positiveCount += ledgerStats.positiveCount
      summary.lossCount += ledgerStats.lossCount
      summary.profitAbsSum += ledgerStats.profitAbsSum
      summary.lossAbsSum += ledgerStats.lossAbsSum
      return summary
    },
    {
      currentCapital: 0,
      totalPnl: 0,
      recordCount: 0,
      positiveCount: 0,
      lossCount: 0,
      profitAbsSum: 0,
      lossAbsSum: 0,
    },
  )
}

const labelStatsSummary = computed(() => buildStatsFromLedgers(labelStatsLedgers.value))
const normalizeSummaryStats = (summary) => ({
  currentCapital: Number(summary?.current_capital ?? summary?.currentCapital ?? 0) || 0,
  totalPnl: Number(summary?.total_realized_pnl ?? summary?.totalPnl ?? 0) || 0,
  recordCount: Math.max(0, Number(summary?.record_count ?? summary?.recordCount ?? 0) || 0),
  positiveCount: Math.max(0, Number(summary?.positive_count ?? summary?.positiveCount ?? 0) || 0),
  lossCount: Math.max(0, Number(summary?.loss_count ?? summary?.lossCount ?? 0) || 0),
  profitAbsSum: Math.max(0, Number(summary?.profit_abs_sum ?? summary?.profitAbsSum ?? 0) || 0),
  lossAbsSum: Math.max(0, Number(summary?.loss_abs_sum ?? summary?.lossAbsSum ?? 0) || 0),
})
const viewSummaryStats = computed(() => normalizeSummaryStats(snapshot.value?.view_summary || {}))

const summaryMetricsVisible = computed(() =>
  isAggregateSelection.value ? currentAggregatePageValuesVisible.value : showSensitiveValues.value,
)

const displayStats = computed(() =>
  viewSummaryStats.value,
)

const displayStatsWinRateText = computed(() =>
  formatWinRateText(displayStats.value.positiveCount, displayStats.value.lossCount),
)

const displayStatsProfitLossRatioText = computed(() =>
  formatProfitLossRatioText(displayStats.value.profitAbsSum, displayStats.value.lossAbsSum),
)

const normalizedLocalCurrencyName = computed(() => String(localCurrencyNameDraft.value || '').trim())
const localCurrencyRateNumber = computed(() => {
  if (!isValidDecimalText(localCurrencyRateDraft.value, { allowNegative: false })) return 0
  const numeric = Number(localCurrencyRateDraft.value)
  return Number.isFinite(numeric) && numeric > 0 ? numeric : 0
})
const hasLocalCurrencyConfig = computed(
  () => Boolean(normalizedLocalCurrencyName.value) && localCurrencyRateNumber.value > 0,
)
const shouldShowLocalCurrencySettingsRow = computed(
  () => !localCurrencyModeEnabled.value,
)
const shouldUseLocalCurrencyForAggregateStats = computed(
  () => isAggregateSelection.value && !localCurrencyModeEnabled.value && hasLocalCurrencyConfig.value,
)
const canToggleRecordInputCurrency = computed(
  () =>
    isLedgerSelected.value &&
    !localCurrencyModeEnabled.value &&
    hasLocalCurrencyConfig.value,
)

const convertUsdNumberToLocalNumber = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || localCurrencyRateNumber.value <= 0) return 0
  return numeric * localCurrencyRateNumber.value
}

const parseDecimalTextToBigIntParts = (rawValue) => {
  const text = String(rawValue ?? '').trim()
  if (!text) return null
  const unsignedText = text.replace(/^[+-]/, '')
  if (!/^\d*(?:\.\d*)?$/.test(unsignedText)) return null
  const sign = text.startsWith('-') ? -1n : 1n
  const [integerPartRaw, fractionPartRaw = ''] = unsignedText.split('.')
  const integerPart = integerPartRaw || '0'
  const fractionPart = fractionPartRaw || ''
  const digitText = `${integerPart}${fractionPart}`.replace(/^0+(?=\d)/, '') || '0'
  return {
    sign,
    digits: BigInt(digitText),
    scale: fractionPart.length,
  }
}

const divideDecimalTextRounded = (numeratorText, denominatorText, precision = 2) => {
  const numerator = parseDecimalTextToBigIntParts(numeratorText)
  const denominator = parseDecimalTextToBigIntParts(denominatorText)
  const precisionDigits = Math.max(0, Math.trunc(Number(precision) || 0))
  if (!numerator || !denominator || denominator.digits === 0n) return ''

  const scaledNumerator =
    numerator.digits * 10n ** BigInt(denominator.scale + precisionDigits)
  const scaledDenominator = denominator.digits * 10n ** BigInt(numerator.scale)
  if (scaledDenominator === 0n) return ''

  let roundedScaled = scaledNumerator / scaledDenominator
  const remainder = scaledNumerator % scaledDenominator
  if (remainder * 2n >= scaledDenominator) {
    roundedScaled += 1n
  }

  const signedRoundedScaled = numerator.sign === denominator.sign ? roundedScaled : -roundedScaled
  const isNegative = signedRoundedScaled < 0n
  const absoluteText = (isNegative ? -signedRoundedScaled : signedRoundedScaled)
    .toString()
    .padStart(precisionDigits + 1, '0')

  if (precisionDigits === 0) {
    return `${isNegative ? '-' : ''}${absoluteText}`
  }

  const splitIndex = absoluteText.length - precisionDigits
  const integerText = absoluteText.slice(0, splitIndex) || '0'
  const fractionText = absoluteText.slice(splitIndex)
  return `${isNegative ? '-' : ''}${integerText}.${fractionText}`
}

const convertLocalAmountTextToUsdText = (value) => {
  return divideDecimalTextRounded(value, localCurrencyRateDraft.value, 2)
}

const formatAggregateMetricAmount = (value, options = {}) =>
  shouldUseLocalCurrencyForAggregateStats.value
    ? formatAmount(convertUsdNumberToLocalNumber(value), options)
    : formatAmount(value, options)

const aggregateMetricUnitText = computed(() =>
  shouldUseLocalCurrencyForAggregateStats.value
    ? normalizedLocalCurrencyName.value
    : tGlobal('ui.app.text.profit_loss_stats_currency_unit'),
)
const localCurrencyRateLabelText = computed(() =>
  normalizedLocalCurrencyName.value
    ? tGlobal('ui.app.text.profit_loss_stats_local_currency_rate_label_param0', {
        p0: normalizedLocalCurrencyName.value,
      })
    : tGlobal('ui.app.text.profit_loss_stats_local_currency_rate_label'),
)
const recordAmountInputUnitText = computed(() =>
  useLocalCurrencyForRecordInput.value && canToggleRecordInputCurrency.value
    ? normalizedLocalCurrencyName.value
    : tGlobal('ui.app.text.profit_loss_stats_currency_unit'),
)
const signedRecordAmountPreviewSign = computed(() => (recordAmountSignMode.value === '-' ? '-' : '+'))

const activeLedgerDisplayLabel = computed(() =>
  isLabelStatsSelected.value
    ? tGlobal('ui.app.text.profit_loss_stats_label_stats_title')
    : isAllLedgersSelected.value
    ? tGlobal('ui.app.text.profit_loss_stats_all_ledgers_option')
    : activeLedger.value?.alias || '--',
)
const canDownloadLedgers = computed(() => !isLabelStatsSelected.value)

const exportLedgers = computed(() =>
  isLedgerSelected.value ? (activeLedger.value ? [activeLedger.value] : []) : ledgers.value,
)

const buildLedgerExportPayload = (sourceLedgers, scope) => ({
  version: 1,
  scope,
  exported_at: new Date().toISOString(),
  items: (Array.isArray(sourceLedgers) ? sourceLedgers : []).map((ledger) => ({
    alias: ledger.alias,
    initial_capital_text: ledger.initial_capital_text ?? ledger.initial_capital,
    include_in_all_stats: ledger?.include_in_all_stats !== false,
    created_at: ledger.created_at,
    updated_at: ledger.updated_at,
    labels: (Array.isArray(ledger.labels) ? ledger.labels : []).map((label) => ({
      id: label.id,
      name: label.name,
      color: label.color,
      is_selectable: label.is_selectable !== false,
      created_at: label.created_at,
      updated_at: label.updated_at,
    })),
    records: (Array.isArray(ledger.records) ? ledger.records : []).map((record) => ({
      alias: record.alias,
      realized_pnl_text: record.realized_pnl_text ?? record.realized_pnl,
      label_ids: Array.isArray(record.label_ids) ? record.label_ids : [],
      created_at: record.created_at,
      updated_at: record.updated_at,
    })),
  })),
})

const exportPayload = computed(() =>
  buildLedgerExportPayload(exportLedgers.value, isLedgerSelected.value ? 'single' : 'all'),
)

const isDefaultRecordAlias = (alias) =>
  String(alias || '').trim() === String(defaultRecordAliasText.value || '').trim()

const formatRecordAliasForDisplay = (alias) => String(alias || '').replace(/\\n/g, '\n')

const resolveAmountClass = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return ''
  if (numeric > 0) return 'is-positive'
  if (numeric < 0) return 'is-negative'
  return ''
}

const resolveLabelColorHex = (label) =>
  LEDGER_LABEL_COLOR_MAP.get(String(label?.color || '').trim()) ||
  LEDGER_LABEL_COLOR_MAP.get(DEFAULT_LEDGER_LABEL_COLOR)

const normalizeHexColor = (rawColor) => {
  const normalized = String(rawColor || '').trim().replace('#', '')
  if (/^[\da-fA-F]{6}$/.test(normalized)) return `#${normalized.toLowerCase()}`
  return ''
}

const srgbChannelToLinear = (channelHex) => {
  const channel = parseInt(channelHex, 16) / 255
  if (channel <= 0.04045) return channel / 12.92
  return ((channel + 0.055) / 1.055) ** 2.4
}

const resolveRelativeLuminance = (hexColor) => {
  const normalized = normalizeHexColor(hexColor)
  if (!normalized) return 1
  const rawHex = normalized.slice(1)
  const red = srgbChannelToLinear(rawHex.slice(0, 2))
  const green = srgbChannelToLinear(rawHex.slice(2, 4))
  const blue = srgbChannelToLinear(rawHex.slice(4, 6))
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue
}

const resolveContrastRatio = (firstLuminance, secondLuminance) => {
  const brighter = Math.max(firstLuminance, secondLuminance)
  const darker = Math.min(firstLuminance, secondLuminance)
  return (brighter + 0.05) / (darker + 0.05)
}

const resolveSolidTagTextColor = (hexColor) => {
  const backgroundLuminance = resolveRelativeLuminance(hexColor)
  const lightTextColor = '#f8fafc'
  const darkTextColor = '#111827'
  const lightContrast = resolveContrastRatio(
    backgroundLuminance,
    resolveRelativeLuminance(lightTextColor),
  )
  const darkContrast = resolveContrastRatio(
    backgroundLuminance,
    resolveRelativeLuminance(darkTextColor),
  )
  return darkContrast >= lightContrast ? darkTextColor : lightTextColor
}

const resolveLabelTagStyle = (label, { solid = false } = {}) => {
  const colorHex = resolveLabelColorHex(label)
  return solid
    ? {
        '--tag-color': colorHex,
        '--tag-solid-text': resolveSolidTagTextColor(colorHex),
      }
    : {
        '--tag-color': colorHex,
      }
}

const resolveRecordLabels = (record) => getResolvedRecordLabels(record)

const hasRecordLabels = (record) => resolveRecordLabels(record).length > 0

const shouldShowRecordLabelRow = (record) =>
  hasRecordLabels(record) || activeEditingRecordId.value === String(record?.id || '')

const isLedgerLabelActive = (label) => {
  const labelId = String(label?.id || '').trim()
  if (!labelId) return false
  if (justCreatedActiveLabelIds.value.includes(labelId)) return true
  return activeLabelIds.value.includes(labelId)
}

const shouldRenderLedgerLabelAsActive = (label) =>
  Boolean(isRecordLabelEditMode.value || isLedgerLabelActive(label))

const isLabelColorVisible = (label, { force = false } = {}) =>
  Boolean(force || shouldRenderLedgerLabelAsActive(label))

const resetRecordSearch = () => {
  recordSearchVisible.value = false
  recordSearchDraft.value = ''
  appliedRecordSearchKeyword.value = ''
}

const applyRecordSearch = () => {
  appliedRecordSearchKeyword.value = normalizeRecordSearchKeyword(recordSearchDraft.value)
}

const handleRecordSearchInput = (event) => {
  recordSearchDraft.value = String(event?.target?.value || '')
  if (!String(recordSearchDraft.value || '').trim()) {
    appliedRecordSearchKeyword.value = ''
  }
}

const handleRecordSearchKeydown = (event) => {
  if (event?.key !== 'Enter') return
  event.preventDefault()
  applyRecordSearch()
}

const toggleRecordSearch = () => {
  if (!recordSearchVisible.value) {
    recordSearchVisible.value = true
    void focusInputElement(recordSearchInputRef)
    return
  }
  resetRecordSearch()
}

const toggleLedgerIncludeInAllStats = async () => {
  if (!activeLedger.value || togglingLedgerIncludeInAllStats.value) return
  const currentLedgerId = String(activeLedger.value.id || '').trim()
  if (!currentLedgerId) return
  const previousIncludedInAllStats = isActiveLedgerIncludedInAllStats.value
  const nextIncludedInAllStats = !previousIncludedInAllStats
  togglingLedgerIncludeInAllStats.value = true
  clearErrorText()
  patchLedgerSnapshotItem(currentLedgerId, {
    include_in_all_stats: nextIncludedInAllStats,
  })
  try {
    const { data } = await api.patch(`/account/profit-loss-ledgers/${currentLedgerId}`, {
      includeInAllStats: nextIncludedInAllStats,
    })
    const returnedIncludedInAllStats = resolveLedgerIncludedInAllStatsFromPayload(
      data,
      currentLedgerId,
    )
    if (returnedIncludedInAllStats !== nextIncludedInAllStats) {
      throw new Error(tGlobal('ui.app.text.profit_loss_stats_all_ledgers_participation_backend_not_applied'))
    }
    await loadLedgers({ silent: true, preferredLedgerId: currentLedgerId })
  } catch (error) {
    patchLedgerSnapshotItem(currentLedgerId, {
      include_in_all_stats: previousIncludedInAllStats,
    })
    showErrorToast('ui.app.text.profit_loss_stats_all_ledgers_participation_save_failed', error)
  } finally {
    togglingLedgerIncludeInAllStats.value = false
  }
}

const toggleSensitiveValuesVisibility = () => {
  clearSensitiveValueReveals()
  showSensitiveValues.value = !showSensitiveValues.value
  persistLedgerSensitiveVisibility(activeLedgerId.value, showSensitiveValues.value)
  if (!showSensitiveValues.value) {
    removeTrendChartRevealForKey(activeLedgerId.value)
  }
}

const toggleAllLedgersPageVisibility = () => {
  clearSensitiveValueReveals()
  allLedgersPageVisible.value = !allLedgersPageVisible.value
  persistAggregatePageVisibility(ALL_LEDGERS_OPTION_ID, allLedgersPageVisible.value)
  if (!allLedgersPageVisible.value) {
    removeTrendChartRevealForKey(ALL_LEDGERS_OPTION_ID)
  }
}

const toggleLabelStatsPageVisibility = () => {
  clearSensitiveValueReveals()
  labelStatsPageVisible.value = !labelStatsPageVisible.value
  persistAggregatePageVisibility(LABEL_STATS_OPTION_ID, labelStatsPageVisible.value)
  if (!labelStatsPageVisible.value) {
    removeTrendChartRevealForKey(currentTrendChartRevealKey.value)
  }
}

const toggleTrendChartVisible = () => {
  trendChartVisible.value = !trendChartVisible.value
  persistTrendChartVisible(activeLedgerId.value, trendChartVisible.value)
}

const toggleLocalCurrencyMode = () => {
  localCurrencyModeEnabled.value = !localCurrencyModeEnabled.value
  persistLocalCurrencyModeEnabled(activeLedgerId.value, localCurrencyModeEnabled.value)
  syncRecordInputCurrencyMode()
}

const handleLocalCurrencyNameInput = (event) => {
  localCurrencyNameDraft.value = String(event?.target?.value || '').trim()
}

const handleLocalCurrencyRateInput = (event) => {
  localCurrencyRateDraft.value = normalizeDecimalInput(event?.target?.value, { allowNegative: false })
}

const convertRecordAmountDraftUnit = (toLocalCurrency) => {
  const normalized = normalizeRecordAmountDraft(newRecordAmount.value)
  if (!isValidDecimalText(normalized, { allowNegative: true }) || localCurrencyRateNumber.value <= 0) return
  const numeric = Number(normalized)
  if (!Number.isFinite(numeric)) return
  if (toLocalCurrency) {
    newRecordAmount.value = formatPlainNumberText(numeric * localCurrencyRateNumber.value)
    return
  }
  const convertedText = convertLocalAmountTextToUsdText(normalized)
  if (!convertedText) return
  newRecordAmount.value = convertedText
}

const toggleRecordInputCurrency = () => {
  if (!canToggleRecordInputCurrency.value) return
  const nextUseLocalCurrency = !useLocalCurrencyForRecordInput.value
  convertRecordAmountDraftUnit(nextUseLocalCurrency)
  useLocalCurrencyForRecordInput.value = nextUseLocalCurrency
}

const toggleRecordAmountSignMode = () => {
  const nextSign = recordAmountSignMode.value === '-' ? '+' : '-'
  recordAmountSignMode.value = nextSign
  persistLedgerRecordInputSign(activeLedgerId.value, nextSign)
}

const toggleLabelPanel = () => {
  if (!activeLedger.value) return
  labelPanelVisible.value = !labelPanelVisible.value
  persistLedgerLabelPanelVisible(activeLedgerId.value, labelPanelVisible.value)
  if (!labelPanelVisible.value) {
    labelColorMenuOpen.value = false
    justCreatedActiveLabelIds.value = []
  }
}

const toggleLabelColorMenu = () => {
  labelColorMenuOpen.value = !labelColorMenuOpen.value
}

const selectLabelColor = (color) => {
  if (!LEDGER_LABEL_COLOR_OPTION_SET.has(color)) return
  selectedLabelColor.value = color
  persistLedgerLabelSelectedColor(activeLedgerId.value, color)
  labelColorMenuOpen.value = false
}

const toggleLedgerLabelActive = (label) => {
  const labelId = String(label?.id || '').trim()
  if (!labelId) return
  if (justCreatedActiveLabelIds.value.includes(labelId)) {
    justCreatedActiveLabelIds.value = justCreatedActiveLabelIds.value.filter((item) => item !== labelId)
    return
  }
  const nextIds = activeLabelIds.value.includes(labelId)
    ? activeLabelIds.value.filter((item) => item !== labelId)
    : [...activeLabelIds.value, labelId]
  activeLabelIds.value = nextIds
}

const normalizeRecordAmountDraft = (rawValue) =>
  normalizeDecimalInput(rawValue, { allowNegative: true })

const resolveSignedRecordAmountText = (rawValue) => {
  const normalized = normalizeRecordAmountDraft(rawValue)
  if (!isValidDecimalText(normalized, { allowNegative: true })) return ''
  const numeric = Number(normalized)
  if (!Number.isFinite(numeric)) return ''
  const signedNumeric = recordAmountSignMode.value === '-' ? -numeric : numeric
  return formatPlainNumberText(signedNumeric)
}

const resolveRecordAmountSubmitText = (rawValue) => {
  const signedAmountText = resolveSignedRecordAmountText(rawValue)
  if (!signedAmountText) return ''
  return useLocalCurrencyForRecordInput.value && canToggleRecordInputCurrency.value
    ? convertLocalAmountTextToUsdText(signedAmountText)
    : signedAmountText
}

const syncRecordInputCurrencyMode = () => {
  const shouldAutoUseLocalCurrency = canToggleRecordInputCurrency.value
  if (shouldAutoUseLocalCurrency) {
    if (!useLocalCurrencyForRecordInput.value) {
      convertRecordAmountDraftUnit(true)
      useLocalCurrencyForRecordInput.value = true
    }
    return
  }

  if (useLocalCurrencyForRecordInput.value && localCurrencyRateNumber.value > 0) {
    convertRecordAmountDraftUnit(false)
  }
  useLocalCurrencyForRecordInput.value = false
}

const isRecordAmountVisible = (record) => {
  const sourceLedgerId = String(record?.source_ledger_id || activeLedgerId.value || '').trim()
  const recordId = String(record?.id || '').trim()
  if (!sourceLedgerId || !recordId) return false
  if (isAggregateSelection.value) {
    if (currentAggregatePageValuesVisible.value) return true
  } else if (showSensitiveValues.value) {
    return true
  }
  return (
    (temporarilyVisibleRecordLedgerId.value === sourceLedgerId &&
      temporarilyVisibleRecordId.value === recordId) ||
    isSensitiveValueRevealed(resolveRecordAmountRevealKey(record))
  )
}

const isJumpHighlightedRecord = (record) =>
  jumpHighlightedRecordLedgerId.value === activeLedgerId.value &&
  jumpHighlightedRecordId.value === String(record?.id || '').trim()

const ledgerAliasDirty = computed(() => {
  if (!activeLedger.value) return false
  return String(ledgerAliasDraft.value || '').trim() !== String(activeLedger.value.alias || '').trim()
})

const initialCapitalDirty = computed(() => {
  if (!activeLedger.value) return false
  return (
    normalizeComparableDecimal(initialCapitalDraft.value) !==
    normalizeComparableDecimal(activeLedger.value.initial_capital_text ?? activeLedger.value.initial_capital)
  )
})

const canSaveLedger = computed(
  () =>
    Boolean(activeLedger.value) &&
    !savingLedger.value &&
    (ledgerAliasDirty.value || initialCapitalDirty.value) &&
    Boolean(String(ledgerAliasDraft.value || '').trim()) &&
    isValidDecimalText(initialCapitalDraft.value, { allowNegative: false }),
)

const canCreateRecord = computed(
  () =>
    Boolean(activeLedger.value) &&
    Boolean(String(newRecordAmount.value || '').trim()) &&
    !creatingRecord.value &&
    !isRecordEditorVisible.value &&
    Boolean(resolveRecordAmountSubmitText(newRecordAmount.value)),
)

const canCreateLabel = computed(
  () =>
    Boolean(activeLedger.value) &&
    !creatingLabel.value &&
    Boolean(String(newLabelName.value || '').trim()) &&
    LEDGER_LABEL_COLOR_OPTION_SET.has(selectedLabelColor.value),
)

const canSaveRecordAlias = computed(
  () =>
    Boolean(editingRecord.value) &&
    Boolean(String(renameRecordAliasDraft.value || '').trim()) &&
    !savingRecordEdit.value,
)

const canSaveRecordAmount = computed(
  () =>
    Boolean(editingRecordAmountId.value) &&
    Boolean(activeEditingRecord.value) &&
    !savingRecordEdit.value &&
    isValidDecimalText(editingRecordAmountDraft.value, { allowNegative: true }),
)

const canSaveRecordTime = computed(() => {
  if (!editingRecordTimeId.value || !activeEditingRecord.value || savingRecordEdit.value) return false
  try {
    parseRecordTimeInputToUtcIso(editingRecordTimeDraft.value)
    return true
  } catch {
    return false
  }
})

const canConfirmRecordEdit = computed(() => {
  switch (activeEditingField.value) {
    case 'amount':
      return canSaveRecordAmount.value
    case 'alias':
      return canSaveRecordAlias.value
    case 'time':
      return canSaveRecordTime.value
    default:
      return false
  }
})

const toggleLedgerDropdown = () => {
  if (!hasLedgers.value) return
  ledgerDropdownOpen.value = !ledgerDropdownOpen.value
}

const closeLedgerDropdown = () => {
  ledgerDropdownOpen.value = false
}

const handleClickOutside = (event) => {
  if (ledgerDropdownRef.value && !ledgerDropdownRef.value.contains(event.target)) {
    closeLedgerDropdown()
  }
}

const selectLedger = (ledgerId) => {
  const nextLedgerId = String(ledgerId || '').trim()
  activeLedgerId.value = nextLedgerId
  if (nextLedgerId === ALL_LEDGERS_OPTION_ID) {
    aggregateRecordsPage.value = 1
  } else {
    ledgerRecordsPage.value = 1
  }
  closeLedgerDropdown()
  void loadLedgers({ silent: true, pageOverride: 1, resetRecordPageCache: true })
}

const selectLabelStatsPage = ({ reload = true } = {}) => {
  activeLedgerId.value = LABEL_STATS_OPTION_ID
  labelStatsExpanded.value = true
  aggregateRecordsPage.value = 1
  if (reload) {
    void loadLedgers({ silent: true, pageOverride: 1, resetRecordPageCache: true })
  }
}

const scrollLabelStatsOptionIntoView = async () => {
  await nextTick()
  if (typeof requestAnimationFrame !== 'function') return
  requestAnimationFrame(() => {
    const optionElement = labelStatsOptionRef.value
    if (!(optionElement instanceof HTMLElement)) return
    optionElement.scrollIntoView({
      behavior: 'smooth',
      block: 'start',
      inline: 'nearest',
    })
  })
}

const selectLabelStatsOption = () => {
  selectLabelStatsPage()
  void scrollLabelStatsOptionIntoView()
}

const toggleLabelStatsSelection = (labelKey) => {
  const normalizedLabelKey = String(labelKey || '').trim()
  if (!normalizedLabelKey) return
  const matched = allLedgerLabelStatOptions.value.find((item) => item.key === normalizedLabelKey)
  if (!matched) return
  selectLabelStatsPage({ reload: false })
  const nextKeys = selectedLabelStatKeysSet.value.has(normalizedLabelKey)
    ? activeLabelStatKeys.value.filter((item) => item !== normalizedLabelKey)
    : [...activeLabelStatKeys.value, normalizedLabelKey]
  activeLabelStatKeys.value = [...new Set(nextKeys)]
  persistLabelStatsSelectedKeys(activeLabelStatKeys.value)
  labelStatsExpanded.value = true
  aggregateRecordsPage.value = 1
  void loadLedgers({ silent: true, pageOverride: 1, resetRecordPageCache: true })
}

const resolveLedgerRecordElement = (recordId) => {
  if (!(ledgerRecordsTableRef.value instanceof HTMLElement)) return null
  const normalizedRecordId = String(recordId || '').trim()
  if (!normalizedRecordId) return null
  return [...ledgerRecordsTableRef.value.querySelectorAll('[data-record-id]')].find(
    (element) => element.getAttribute('data-record-id') === normalizedRecordId,
  ) || null
}

const scrollToLedgerRecord = async (ledgerId, recordId) => {
  await nextTick()
  requestAnimationFrame(() => {
    const recordElement = resolveLedgerRecordElement(recordId)
    if (!(recordElement instanceof HTMLElement)) return
    recordElement.scrollIntoView({ behavior: 'smooth', block: 'center' })
    setJumpHighlightedRecord(ledgerId, recordId)
  })
}

const tryConsumePendingRecordJump = async () => {
  const target = pendingRecordJumpTarget.value
  if (!target || !isLedgerSelected.value) return
  if (String(activeLedgerId.value || '').trim() !== String(target.ledgerId || '').trim()) return
  const matched = activeRecords.value.some((record) => String(record?.id || '').trim() === String(target.recordId || '').trim())
  if (!matched) return
  pendingRecordJumpTarget.value = null
  setTemporaryVisibleRecord(target.ledgerId, target.recordId)
  await scrollToLedgerRecord(target.ledgerId, target.recordId)
}

const jumpToLedgerRecord = (record) => {
  const ledgerId = String(record?.source_ledger_id || '').trim()
  const recordId = String(record?.id || '').trim()
  if (!ledgerId || !recordId) return
  pendingRecordAmountAutoFocusLedgerId.value = ''
  pendingRecordJumpTarget.value = {
    ledgerId,
    recordId,
  }
  activeLedgerId.value = ledgerId
  closeLedgerDropdown()
  void loadLedgers({ silent: true, preferredLedgerId: ledgerId, targetRecordId: recordId })
}

const handleLabelStatsRecordKeydown = (record, event) => {
  if (event?.key !== 'Enter' && event?.key !== ' ') return
  event.preventDefault()
  jumpToLedgerRecord(record)
}

const syncLedgerRecordsPageForRecordId = (ledgerId, recordId) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  const normalizedRecordId = String(recordId || '').trim()
  if (!normalizedLedgerId || !normalizedRecordId) return
  if (String(activeLedgerId.value || '').trim() !== normalizedLedgerId) return
  const recordIndex = activeRecords.value.findIndex(
    (item) => String(item?.id || '').trim() === normalizedRecordId,
  )
  if (recordIndex < 0) return
  ledgerRecordsPage.value = Math.floor(recordIndex / resolvedProfitLossRecordsPageSize.value) + 1
}

const startLedgerTitleEdit = () => {
  if (!canEditActiveLedgerTitle.value) return
  ledgerAliasDraft.value = String(activeLedger.value.alias || '')
  isLedgerTitleEditing.value = true
}

const cancelLedgerTitleEdit = () => {
  ledgerAliasDraft.value = activeLedger.value ? String(activeLedger.value.alias || '') : ''
  isLedgerTitleEditing.value = false
}

const clearRecordInlineEdits = () => {
  renamingRecordId.value = ''
  renameRecordAliasDraft.value = ''
  editingRecordAmountId.value = ''
  editingRecordAmountDraft.value = ''
  editingRecordTimeId.value = ''
  editingRecordTimeDraft.value = ''
}

const shouldAutoFocusRecordAmountForLedger = (ledgerId) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  return Boolean(
    normalizedLedgerId &&
      normalizedLedgerId !== ALL_LEDGERS_OPTION_ID &&
      normalizedLedgerId !== LABEL_STATS_OPTION_ID,
  )
}

const queueRecordAmountAutoFocus = (ledgerId = activeLedgerId.value) => {
  const normalizedLedgerId = String(ledgerId || '').trim()
  pendingRecordAmountAutoFocusLedgerId.value = shouldAutoFocusRecordAmountForLedger(normalizedLedgerId)
    ? normalizedLedgerId
    : ''
  void tryConsumePendingRecordAmountAutoFocus()
}

const resolveRefElement = (inputRef) => {
  const target = inputRef.value
  return Array.isArray(target) ? target[0] || null : target || null
}

const focusInputElement = async (inputRef, { selectAll = false } = {}) => {
  await nextTick()
  requestAnimationFrame(() => {
    const inputEl = resolveRefElement(inputRef)
    if (!(inputEl instanceof HTMLInputElement) && !(inputEl instanceof HTMLTextAreaElement)) return
    inputEl.focus()
    if (selectAll && typeof inputEl.select === 'function') inputEl.select()
  })
}

const cancelRecordRename = () => {
  clearRecordInlineEdits()
}

const handleRecordEditorKeydown = (event) => {
  if (event?.key === 'Escape') {
    event.preventDefault()
    clearRecordInlineEdits()
    return
  }
  if (event?.key !== 'Enter' || event?.shiftKey) return
  event.preventDefault()
  void confirmRecordEdit()
}

const isRecordCellEditing = (record, field) => {
  const recordId = String(record?.id || '')
  if (!recordId) return false
  if (field === 'amount') return editingRecordAmountId.value === recordId
  if (field === 'alias') return renamingRecordId.value === recordId
  if (field === 'time') return editingRecordTimeId.value === recordId
  return false
}

const isTextEntryElement = (target) =>
  target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement

const isCaretAtInputEnd = (target) => {
  if (!isTextEntryElement(target)) return false
  const selectionStart = Number(target.selectionStart)
  const selectionEnd = Number(target.selectionEnd)
  const valueLength = String(target.value || '').length
  return selectionStart === valueLength && selectionEnd === valueLength
}

const isCaretAtInputStart = (target) => {
  if (!isTextEntryElement(target)) return false
  const selectionStart = Number(target.selectionStart)
  const selectionEnd = Number(target.selectionEnd)
  return selectionStart === 0 && selectionEnd === 0
}

const focusRecordAmountInputAndSelect = () => {
  if (!(recordAmountInputRef.value instanceof HTMLInputElement)) return
  recordAmountInputRef.value.focus()
  recordAmountInputRef.value.select()
}

const tryConsumePendingRecordAmountAutoFocus = async () => {
  const pendingLedgerId = String(pendingRecordAmountAutoFocusLedgerId.value || '').trim()
  if (!shouldAutoFocusRecordAmountForLedger(pendingLedgerId)) return
  if (loading.value || !isLedgerSelected.value || !activeLedger.value || isRecordEditorVisible.value) return
  if (String(activeLedgerId.value || '').trim() !== pendingLedgerId) return

  await nextTick()
  requestAnimationFrame(() => {
    const latestPendingLedgerId = String(pendingRecordAmountAutoFocusLedgerId.value || '').trim()
    if (latestPendingLedgerId !== pendingLedgerId) return
    if (loading.value || !isLedgerSelected.value || !activeLedger.value || isRecordEditorVisible.value) return
    if (String(activeLedgerId.value || '').trim() !== pendingLedgerId) return
    if (!(recordAmountInputRef.value instanceof HTMLInputElement)) return
    focusRecordAmountInputAndSelect()
    pendingRecordAmountAutoFocusLedgerId.value = ''
  })
}

const focusInitialCapitalInputAndSelect = () => {
  if (!(initialCapitalInputRef.value instanceof HTMLInputElement)) return
  initialCapitalInputRef.value.focus()
  initialCapitalInputRef.value.select()
}

const focusRecordAliasInput = () => {
  if (!isTextEntryElement(recordAliasInputRef.value)) return
  recordAliasInputRef.value.focus()
  recordAliasInputRef.value.select()
}

const handleRecordAmountInputAreaClick = (event) => {
  const target = event?.target
  if (target instanceof HTMLElement && target.closest('button')) return
  focusRecordAmountInputAndSelect()
}

const handleInitialCapitalInputAreaClick = (event) => {
  const target = event?.target
  if (target instanceof HTMLElement && target.closest('button')) return
  focusInitialCapitalInputAndSelect()
}

const handleRecordAmountKeydown = (event) => {
  const target = event?.target
  if (event?.key === 'Tab') {
    event.preventDefault()
    toggleRecordAmountSignMode()
    return
  }
  if (event?.key === 'ArrowRight' && isCaretAtInputEnd(target)) {
    event.preventDefault()
    focusRecordAliasInput()
    return
  }

  if (event?.key !== 'Enter') return
  event.preventDefault()
  focusRecordAliasInput()
}

const handleRecordAliasKeydown = (event) => {
  if (event?.key === 'Enter') {
    event.preventDefault()
    void createRecord()
    return
  }
  if (event?.key !== 'ArrowLeft') return
  if (!isCaretAtInputStart(event?.target)) return
  event.preventDefault()
  focusRecordAmountInputAndSelect()
}

const buildLedgerRequestParams = ({ pageOverride = null, targetRecordId = '' } = {}) => {
  const view = selectionMode.value
  const hasPageOverride = pageOverride !== null && pageOverride !== undefined && Number.isFinite(Number(pageOverride))
  const page = hasPageOverride
    ? Number(pageOverride)
    : isAggregateSelection.value
      ? aggregateRecordsPage.value
      : ledgerRecordsPage.value
  const params = {
    view,
    page: clampPage(page, Number.MAX_SAFE_INTEGER),
    page_size: resolvedProfitLossRecordsPageSize.value,
    search: appliedRecordSearchKeyword.value,
  }
  if (params.search) {
    const keyword = normalizeRecordSearchKeyword(params.search)
    const matchingKeys = allLedgerLabelStatOptions.value
      .filter(({ key, name }) => key.startsWith('pnl:') && normalizeRecordSearchKeyword(name).includes(keyword))
      .map(({ key }) => key)
    if (matchingKeys.length) params.search_label_keys = JSON.stringify(matchingKeys)
  }
  if (isLedgerSelected.value && activeLedgerId.value) {
    params.ledger_id = activeLedgerId.value
  }
  if (isLabelStatsSelected.value) {
    params.label_keys = JSON.stringify(activeLabelStatKeys.value)
  }
  const normalizedTargetRecordId = String(targetRecordId || '').trim()
  if (normalizedTargetRecordId) {
    params.target_record_id = normalizedTargetRecordId
  }
  return params
}

const resolveProfitLossRecordsTargetPage = (pageOverride = null) => {
  const hasPageOverride = pageOverride !== null && pageOverride !== undefined && Number.isFinite(Number(pageOverride))
  const page = hasPageOverride ? Number(pageOverride) : currentProfitLossRecordsPageNumber.value
  return clampPage(page, Number.MAX_SAFE_INTEGER)
}

const loadLedgers = async ({
  silent = false,
  preferredLedgerId = '',
  pageOverride = null,
  targetRecordId = '',
  resetRecordPageCache = false,
} = {}) => {
  const requestSeq = ++ledgerLoadRequestSeq
  if (!silent) {
    loading.value = true
    errorText.value = ''
  }
  try {
    if (resetRecordPageCache) clearProfitLossRecordPageCache()
    if (targetRecordId) {
      const { data } = await api.get('/account/profit-loss-ledgers', {
        params: buildLedgerRequestParams({ pageOverride, targetRecordId }),
      })
      if (requestSeq !== ledgerLoadRequestSeq) return
      const entry = buildProfitLossRecordPageEntry(data || {})
      clearProfitLossRecordPageCache()
      clearErrorText()
      applySnapshot(data || {}, { preferredLedgerId })
      setProfitLossRecordPageEntry(entry.recordPage.page, entry)
      void ensureProfitLossRecordPageWindow({ targetPage: entry.recordPage.page, force: false })
      return
    }

    const targetPage = resolveProfitLossRecordsTargetPage(pageOverride)
    const results = await ensureProfitLossRecordPageWindow({ targetPage, force: true })
    if (requestSeq !== ledgerLoadRequestSeq) return
    const currentResult = results.find((item) => item.page === targetPage)
    if (currentResult?.status === 'rejected') throw currentResult.reason
    const currentEntry = currentResult?.value || currentProfitLossRecordPageEntry.value
    if (!currentEntry?.payload) return
    clearErrorText()
    applySnapshot(currentEntry.payload, { preferredLedgerId })
    setProfitLossRecordPageEntry(currentEntry.recordPage.page, currentEntry)
    if (currentEntry.recordPage.page !== targetPage) {
      void ensureProfitLossRecordPageWindow({ targetPage: currentEntry.recordPage.page, force: false })
    }
  } catch (error) {
    if (requestSeq !== ledgerLoadRequestSeq) return
    const message = getApiErrorMessage(error, 'ui.app.text.profit_loss_stats_load_failed')
    if (silent) showToast('ui.app.text.profit_loss_stats_load_failed', message, 'error')
    else errorText.value = message
  } finally {
    if (!silent) loading.value = false
  }
}

const createLedger = async () => {
  if (creatingLedger.value) return
  const alias = String(
    window.prompt(tGlobal('ui.app.text.profit_loss_stats_new_ledger_placeholder'), '') || '',
  ).trim()
  if (!alias) return
  creatingLedger.value = true
  clearErrorText()
  try {
    const { data } = await api.post('/account/profit-loss-ledgers', { alias })
    const nextLedgerId = String(data?.active_ledger_id || '').trim()
    activeLedgerId.value = nextLedgerId || activeLedgerId.value
    ledgerRecordsPage.value = 1
    await loadLedgers({ silent: true, preferredLedgerId: nextLedgerId, pageOverride: 1 })
    showToast('ui.app.text.profit_loss_stats_ledger_created_success')
  } catch (error) {
    showErrorToast('ui.app.text.profit_loss_stats_ledger_create_failed', error)
  } finally {
    creatingLedger.value = false
  }
}

const deleteLedgerFromList = async (ledger, event) => {
  event?.stopPropagation?.()
  const ledgerId = String(ledger?.id || '').trim()
  if (isSystemLedger(ledger)) return
  if (!ledgerId || deletingLedgerId.value) return
  const confirmed = window.confirm(
    tGlobal('ui.app.text.profit_loss_stats_ledger_delete_confirm_param0', {
      p0: String(ledger?.alias || ''),
    }),
  )
  if (!confirmed) return
  const shouldDownload = window.confirm(
    tGlobal('ui.app.text.profit_loss_stats_ledger_delete_download_confirm_param0', {
      p0: String(ledger?.alias || ''),
    }),
  )
  const confirmedAgain = window.confirm(
    tGlobal('ui.app.text.profit_loss_stats_ledger_delete_confirm_param0', {
      p0: String(ledger?.alias || ''),
    }),
  )
  if (!confirmedAgain) return
  if (shouldDownload) {
    try {
      const payload = await fetchLedgerExportPayload({ scope: 'single', ledgerId })
      triggerLedgerExportDownload(
        payload,
        String(ledger?.alias || 'ledger').replace(/[\\/:*?"<>|]+/g, '_'),
      )
    } catch (error) {
      showErrorToast('ui.app.text.profit_loss_stats_load_failed', error)
      return
    }
  }
  deletingLedgerId.value = ledgerId
  clearErrorText()
  try {
    const { data } = await api.delete(`/account/profit-loss-ledgers/${ledgerId}`)
    await loadLedgers({ silent: true, preferredLedgerId: data?.active_ledger_id || '', pageOverride: 1 })
    closeLedgerDropdown()
    showToast('ui.app.text.profit_loss_stats_ledger_deleted_success')
  } catch (error) {
    showErrorToast('ui.app.text.profit_loss_stats_ledger_delete_failed', error)
  } finally {
    deletingLedgerId.value = ''
  }
}

const saveLedger = async () => {
  if (!canSaveLedger.value || !activeLedger.value) return
  const payload = {}
  if (ledgerAliasDirty.value) payload.alias = String(ledgerAliasDraft.value || '').trim()
  if (initialCapitalDirty.value) {
    payload.initialCapital = normalizeDecimalInput(initialCapitalDraft.value, { allowNegative: false })
  }
  savingLedger.value = true
  clearErrorText()
  try {
    await api.patch(`/account/profit-loss-ledgers/${activeLedger.value.id}`, payload)
    await loadLedgers({ silent: true, preferredLedgerId: activeLedger.value.id })
    isLedgerTitleEditing.value = false
  } catch (error) {
    showErrorToast('ui.app.text.profit_loss_stats_initial_capital_save_failed', error)
  } finally {
    savingLedger.value = false
  }
}

const createRecord = async () => {
  if (!canCreateRecord.value || !activeLedger.value) return
  const currentLedgerId = activeLedger.value.id
  creatingRecord.value = true
  clearErrorText()
  try {
    const { data } = await api.post(`/account/profit-loss-ledgers/${currentLedgerId}/records`, {
      alias:
        String(newRecordAlias.value || '').trim() ||
        tGlobal('ui.app.text.profit_loss_stats_record_alias_default'),
      realizedPnl: resolveRecordAmountSubmitText(newRecordAmount.value),
      labelIds: [...new Set([...activeLabelIds.value, ...justCreatedActiveLabelIds.value])],
    })
    const newestRecordId = String(data?.created_record_id || '').trim()
    if (newestRecordId) {
      ledgerRecordsPage.value = 1
      await loadLedgers({ silent: true, preferredLedgerId: currentLedgerId, pageOverride: 1 })
      setTemporaryVisibleRecord(currentLedgerId, newestRecordId)
    } else {
      await loadLedgers({ silent: true, preferredLedgerId: currentLedgerId, pageOverride: 1 })
    }
    newRecordAlias.value = ''
    newRecordAmount.value = ''
    showToast('ui.app.text.profit_loss_stats_record_created_success')
  } catch (error) {
    showErrorToast('ui.app.text.profit_loss_stats_record_create_failed', error)
  } finally {
    creatingRecord.value = false
  }
}

const createLabel = async () => {
  if (!canCreateLabel.value || !activeLedger.value) return
  const currentLedgerId = activeLedger.value.id
  creatingLabel.value = true
  clearErrorText()
  try {
    const { data } = await api.post(`/account/profit-loss-ledgers/${currentLedgerId}/labels`, {
      name: String(newLabelName.value || '').trim(),
      color: selectedLabelColor.value,
    })
    const createdLabelId = String(data?.created_label_id || '').trim()
    await loadLedgers({ silent: true, preferredLedgerId: currentLedgerId })
    justCreatedActiveLabelIds.value = createdLabelId ? [createdLabelId] : []
    newLabelName.value = ''
    showToast('ui.app.text.profit_loss_stats_label_created_success')
  } catch (error) {
    showErrorToast('ui.app.text.profit_loss_stats_label_create_failed', error)
  } finally {
    creatingLabel.value = false
  }
}

const deleteLabel = async (label) => {
  if (!activeLedger.value || !label || deletingLabelId.value || isRecordLabelEditMode.value) return
  const labelId = String(label?.id || '').trim()
  if (!labelId) return
  deletingLabelId.value = labelId
  clearErrorText()
  try {
    await api.delete(`/account/profit-loss-ledgers/${activeLedger.value.id}/labels/${labelId}`)
    await loadLedgers({ silent: true, preferredLedgerId: activeLedger.value.id })
    activeLabelIds.value = activeLabelIds.value.filter((item) => item !== labelId)
    justCreatedActiveLabelIds.value = justCreatedActiveLabelIds.value.filter((item) => item !== labelId)
    showToast('ui.app.text.profit_loss_stats_label_deleted_success')
  } catch (error) {
    showErrorToast('ui.app.text.profit_loss_stats_label_delete_failed', error)
  } finally {
    deletingLabelId.value = ''
  }
}

const updateRecordLabelIds = async (record, nextLabelIds) => {
  if (!activeLedger.value || !record || savingRecordEdit.value) return
  savingRecordEdit.value = true
  clearErrorText()
  try {
    await api.patch(
      `/account/profit-loss-ledgers/${activeLedger.value.id}/records/${record.id}`,
      { labelIds: nextLabelIds },
    )
    shouldPreserveRecordInlineEditOnLedgerSync = true
    await loadLedgers({ silent: true, preferredLedgerId: activeLedger.value.id })
  } catch (error) {
    showErrorToast('ui.app.text.profit_loss_stats_record_update_failed', error)
  } finally {
    savingRecordEdit.value = false
  }
}

const addLabelToEditingRecord = async (label) => {
  const record = activeEditingRecord.value
  const labelId = String(label?.id || '').trim()
  if (!record || !labelId || activeRecordLabelIds.value.includes(labelId)) return
  await updateRecordLabelIds(record, [...activeRecordLabelIds.value, labelId])
}

const removeLabelFromEditingRecord = async (label) => {
  const record = activeEditingRecord.value
  const labelId = String(label?.id || '').trim()
  if (!record || !labelId) return
  await updateRecordLabelIds(
    record,
    activeRecordLabelIds.value.filter((item) => String(item || '') !== labelId),
  )
}

const handleLedgerLabelClick = (label) => {
  if (isRecordLabelEditMode.value) {
    void addLabelToEditingRecord(label)
    return
  }
  toggleLedgerLabelActive(label)
}

const startRecordRename = (record) => {
  clearRecordInlineEdits()
  renamingRecordId.value = String(record?.id || '')
  renameRecordAliasDraft.value = String(record?.alias || '')
  void focusInputElement(recordEditorInputRef, { selectAll: true })
}

const saveRecordAlias = async () => {
  if (!canSaveRecordAlias.value || !activeLedger.value || !editingRecord.value) return
  savingRecordEdit.value = true
  clearErrorText()
  try {
    await api.patch(
      `/account/profit-loss-ledgers/${activeLedger.value.id}/records/${editingRecord.value.id}`,
      { alias: String(renameRecordAliasDraft.value || '').trim() },
    )
    await loadLedgers({ silent: true, preferredLedgerId: activeLedger.value.id })
    cancelRecordRename()
    showToast('ui.app.text.profit_loss_stats_record_renamed_success')
  } catch (error) {
    showErrorToast('ui.app.text.profit_loss_stats_record_rename_failed', error)
  } finally {
    savingRecordEdit.value = false
  }
}

const startRecordAmountEdit = (record) => {
  clearRecordInlineEdits()
  editingRecordAmountId.value = String(record?.id || '')
  editingRecordAmountDraft.value = String(record?.realized_pnl_text ?? record?.realized_pnl ?? '')
  void focusInputElement(recordEditorInputRef, { selectAll: true })
}

const saveRecordAmount = async () => {
  const record = activeEditingRecord.value
  if (!activeLedger.value || !record || !canSaveRecordAmount.value) return
  savingRecordEdit.value = true
  clearErrorText()
  try {
    await api.patch(
      `/account/profit-loss-ledgers/${activeLedger.value.id}/records/${record.id}`,
      {
        realizedPnl: normalizeDecimalInput(editingRecordAmountDraft.value, { allowNegative: true }),
      },
    )
    await loadLedgers({ silent: true, preferredLedgerId: activeLedger.value.id })
    clearRecordInlineEdits()
  } catch (error) {
    showErrorToast('ui.app.text.profit_loss_stats_record_update_failed', error)
  } finally {
    savingRecordEdit.value = false
  }
}

const startRecordTimeEdit = (record) => {
  clearRecordInlineEdits()
  editingRecordTimeId.value = String(record?.id || '')
  editingRecordTimeDraft.value = formatRecordTimeInputText(record?.created_at)
  void focusInputElement(recordEditorInputRef)
}

const saveRecordTime = async () => {
  const record = activeEditingRecord.value
  if (!activeLedger.value || !record || !canSaveRecordTime.value) return
  savingRecordEdit.value = true
  clearErrorText()
  try {
    await api.patch(
      `/account/profit-loss-ledgers/${activeLedger.value.id}/records/${record.id}`,
      {
        createdAt: parseRecordTimeInputToUtcIso(editingRecordTimeDraft.value),
      },
    )
    await loadLedgers({ silent: true, preferredLedgerId: activeLedger.value.id })
    clearRecordInlineEdits()
  } catch (error) {
    showToast(
      'ui.app.text.profit_loss_stats_record_update_failed',
      error instanceof Error
        ? error.message
        : getApiErrorMessage(error, 'ui.app.text.profit_loss_stats_record_update_failed'),
      'error',
    )
  } finally {
    savingRecordEdit.value = false
  }
}

const confirmRecordEdit = async () => {
  if (!canConfirmRecordEdit.value) return
  switch (activeEditingField.value) {
    case 'amount':
      await saveRecordAmount()
      return
    case 'alias':
      await saveRecordAlias()
      return
    case 'time':
      await saveRecordTime()
      return
    default:
      return
  }
}

const ledgerImporting = ref(false)
const triggerImport = () => {
  if (!ledgerImporting.value) importInputRef.value?.click?.()
}

const handleImportFile = async (event) => {
  const file = event?.target?.files?.[0]
  if (!file || ledgerImporting.value) return

  ledgerImporting.value = true
  try {
    const text = await file.text()
    const parsed = JSON.parse(text)
    const data = await importProfitLossLedgers(api, parsed?.items)
    const importedLedgerId = String(data?.active_ledger_id || '').trim()
    activeLedgerId.value = importedLedgerId || activeLedgerId.value
    ledgerRecordsPage.value = 1
    await loadLedgers({ silent: true, preferredLedgerId: importedLedgerId, pageOverride: 1 })
    showToast('ui.app.text.profit_loss_stats_import_success')
  } catch (error) {
    if (error.response?.status === 413) {
      showToast('ui.app.text.profit_loss_stats_import_failed', t('ui.app.text.profit_loss_stats_import_too_large'), 'error')
    } else {
      showErrorToast('ui.app.text.profit_loss_stats_import_failed', error)
    }
  } finally {
    ledgerImporting.value = false
    event.target.value = ''
  }
}

const fetchLedgerExportPayload = async ({ scope = 'all', ledgerId = '' } = {}) => {
  const { data } = await api.get('/account/profit-loss-ledgers/export', {
    params: {
      scope,
      ledger_id: ledgerId,
    },
  })
  for (const ledger of data?.items || []) {
    for (const record of ledger.records || []) {
      record.alias = getBackendI18nPayloadRawValue(record, 'alias')
    }
  }
  return data || {}
}

const downloadLedgers = async () => {
  if (!canDownloadLedgers.value) return
  try {
    const payload = await fetchLedgerExportPayload({
      scope: isAllLedgersSelected.value ? 'all' : 'single',
      ledgerId: isAllLedgersSelected.value ? '' : String(activeLedger.value?.id || '').trim(),
    })
    triggerLedgerExportDownload(
      payload,
      isAllLedgersSelected.value
        ? 'all-ledgers'
        : String(activeLedger.value?.alias || 'ledger').replace(/[\\/:*?"<>|]+/g, '_'),
    )
  } catch (error) {
    showErrorToast('ui.app.text.profit_loss_stats_load_failed', error)
  }
}

const triggerLedgerExportDownload = (payload, scopeLabel) => {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  const timestampParts = getDateTimePartsInAppTimeZone(new Date())
  const timestampText = timestampParts
    ? `${String(timestampParts.year).padStart(4, '0')}-${String(timestampParts.month).padStart(2, '0')}-${String(timestampParts.day).padStart(2, '0')} ${String(timestampParts.hour).padStart(2, '0')}-${String(timestampParts.minute).padStart(2, '0')}-${String(timestampParts.second).padStart(2, '0')}`
    : new Date().toISOString().slice(0, 19).replace('T', ' ').replace(/:/g, '-')
  anchor.href = url
  anchor.download = `profit-loss-${String(scopeLabel || 'ledger').replace(/[\\/:*?"<>|]+/g, '_')}-${timestampText}.json`
  anchor.click()
  URL.revokeObjectURL(url)
}

const deleteRecord = async (record) => {
  if (!activeLedger.value || !record || deletingRecordId.value) return
  const confirmed = window.confirm(
    tGlobal('ui.app.text.profit_loss_stats_record_delete_confirm_param0', {
      p0: String(record.alias || ''),
    }),
  )
  if (!confirmed) return
  deletingRecordId.value = String(record.id || '')
  clearErrorText()
  try {
    await api.delete(
      `/account/profit-loss-ledgers/${activeLedger.value.id}/records/${record.id}`,
    )
    await loadLedgers({ silent: true, preferredLedgerId: activeLedger.value.id })
    if (renamingRecordId.value === String(record.id || '')) cancelRecordRename()
    showToast('ui.app.text.profit_loss_stats_record_deleted_success')
  } catch (error) {
    showErrorToast('ui.app.text.profit_loss_stats_record_delete_failed', error)
  } finally {
    deletingRecordId.value = ''
  }
}

watch(activeLedgerId, (ledgerId) => {
  persistActiveLedgerId(ledgerId)
  labelStatsExpanded.value = ledgerId === LABEL_STATS_OPTION_ID
  showSensitiveValues.value = readLedgerSensitiveVisibility(ledgerId)
  trendChartVisible.value = readTrendChartVisible(ledgerId)
  localCurrencyModeEnabled.value = readLocalCurrencyModeEnabled(ledgerId)
  localCurrencyNameDraft.value = readLocalCurrencyName(ledgerId)
  localCurrencyRateDraft.value = readLocalCurrencyRate(ledgerId)
  recordAmountSignMode.value = readLedgerRecordInputSign(ledgerId)
  labelPanelVisible.value = readLedgerLabelPanelVisible(ledgerId)
  selectedLabelColor.value = readLedgerLabelSelectedColor(ledgerId)
  activeLabelIds.value = []
  justCreatedActiveLabelIds.value = []
  labelColorMenuOpen.value = false
  newLabelName.value = ''
  resetRecordSearch()
  clearSensitiveValueReveals()
  syncRecordInputCurrencyMode()
  if (String(pendingRecordJumpTarget.value?.ledgerId || '').trim() === String(ledgerId || '').trim()) {
    pendingRecordAmountAutoFocusLedgerId.value = ''
    return
  }
  queueRecordAmountAutoFocus(ledgerId)
}, { immediate: true })

watch(appliedRecordSearchKeyword, () => {
  if (isAggregateSelection.value) {
    aggregateRecordsPage.value = 1
    void loadLedgers({ silent: true, pageOverride: 1, resetRecordPageCache: true })
    return
  }
  ledgerRecordsPage.value = 1
  void loadLedgers({ silent: true, pageOverride: 1, resetRecordPageCache: true })
})

watch(ledgerRecordsPage, (page, previousPage) => {
  if (page === previousPage || !isLedgerSelected.value) return
  void loadLedgers({ silent: true })
})

watch(aggregateRecordsPage, (page, previousPage) => {
  if (page === previousPage || !isAggregateSelection.value) return
  void loadLedgers({ silent: true })
})

watch(resolvedProfitLossRecordsPageSize, () => {
  ledgerRecordsPage.value = 1
  aggregateRecordsPage.value = 1
  void loadLedgers({ silent: true, pageOverride: 1, resetRecordPageCache: true })
})

watch(activeLabelStatKeys, (value) => {
  persistLabelStatsSelectedKeys(value)
}, { deep: true })

watch(localCurrencyNameDraft, (value) => {
  persistLocalCurrencyName(activeLedgerId.value, value)
})

watch(localCurrencyRateDraft, (value, previousValue) => {
  persistLocalCurrencyRate(activeLedgerId.value, value)
  const previousRate = Number(previousValue)
  const nextRate = Number(value)
  if (
    useLocalCurrencyForRecordInput.value &&
    (!Number.isFinite(nextRate) || nextRate <= 0) &&
    Number.isFinite(previousRate) &&
    previousRate > 0
  ) {
    const normalized = normalizeRecordAmountDraft(newRecordAmount.value)
    if (isValidDecimalText(normalized, { allowNegative: true })) {
      newRecordAmount.value = formatPlainNumberText(Number(normalized) / previousRate)
    }
    useLocalCurrencyForRecordInput.value = false
  }
})

watch([canToggleRecordInputCurrency, localCurrencyModeEnabled], () => {
  syncRecordInputCurrencyMode()
})

watch(
  activeLedger,
  (ledger) => {
    isLedgerTitleEditing.value = false
    ledgerAliasDraft.value = ledger ? String(ledger.alias || '') : ''
    initialCapitalDraft.value = ledger
      ? formatInputAmount(ledger.initial_capital_text ?? ledger.initial_capital)
      : ''
    if (shouldPreserveRecordInlineEditOnLedgerSync) {
      shouldPreserveRecordInlineEditOnLedgerSync = false
    } else {
      clearRecordInlineEdits()
    }
  },
  { immediate: true },
)

watch(activeLedgerLabels, (labels) => {
  const availableIds = new Set(labels.map((label) => String(label?.id || '').trim()).filter(Boolean))
  const nextActiveIds = activeLabelIds.value.filter((labelId) => availableIds.has(labelId))
  const nextJustCreatedIds = justCreatedActiveLabelIds.value.filter((labelId) => availableIds.has(labelId))
  if (nextActiveIds.length !== activeLabelIds.value.length) {
    activeLabelIds.value = nextActiveIds
  }
  if (nextJustCreatedIds.length !== justCreatedActiveLabelIds.value.length) {
    justCreatedActiveLabelIds.value = nextJustCreatedIds
  }
})

watch(allLedgerLabelStatOptions, (options) => {
  const availableKeys = new Set(options.map((item) => String(item?.key || '').trim()).filter(Boolean))
  const nextKeys = activeLabelStatKeys.value.filter((labelKey) => availableKeys.has(labelKey))
  if (nextKeys.length === activeLabelStatKeys.value.length) return
  activeLabelStatKeys.value = nextKeys
}, { immediate: true })

watch(activeRecords, (records) => {
  ledgerRecordsPage.value = clampPage(ledgerRecordsPage.value, ledgerRecordsTotalPages.value)
  const editingIds = [renamingRecordId.value, editingRecordAmountId.value, editingRecordTimeId.value].filter(Boolean)
  if (!editingIds.length) return
  const matched = records.some((record) => editingIds.includes(String(record?.id || '')))
  if (matched) return
  clearRecordInlineEdits()
})

watch(aggregateReadonlyRecords, () => {
  aggregateRecordsPage.value = clampPage(aggregateRecordsPage.value, aggregateRecordsTotalPages.value)
})

watch(activeLedgerId, (ledgerId) => {
  if (String(pendingRecordJumpTarget.value?.ledgerId || '').trim() === String(ledgerId || '').trim()) return
  ledgerRecordsPage.value = 1
  aggregateRecordsPage.value = 1
})

watch([activeLedgerId, activeLedger, loading, isRecordEditorVisible], () => {
  void tryConsumePendingRecordAmountAutoFocus()
}, { immediate: true })

watch(activeLabelStatKeys, () => {
  if (!isLabelStatsSelected.value) return
  aggregateRecordsPage.value = 1
  void loadLedgers({ silent: true, pageOverride: 1, resetRecordPageCache: true })
}, { deep: true })

watch([activeLedgerId, activeRecords], () => {
  void tryConsumePendingRecordJump()
}, { immediate: true })

onMounted(() => {
  document.addEventListener('click', handleClickOutside)
  queueRecordAmountAutoFocus()
  return loadLedgers()
})

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside)
  clearTemporaryVisibleRecord()
  clearSensitiveValueReveals()
  clearJumpHighlightedRecord()
  clearTrendChartReveals()
})

onActivated(() => {
  queueRecordAmountAutoFocus()
  return loadLedgers({ silent: true })
})

onDeactivated(() => {
  pendingRecordAmountAutoFocusLedgerId.value = ''
  clearTemporaryVisibleRecord()
  clearSensitiveValueReveals()
  clearJumpHighlightedRecord()
  clearTrendChartReveals()
})
</script>

<template>
  <div class="profit-loss-stats">
    <input
      ref="importInputRef"
      type="file"
      accept="application/json"
      class="profit-loss-stats__import-input"
      @change="handleImportFile"
    />

    <section class="trade-panel profit-loss-stats__panel profit-loss-stats__panel--top">
      <div
        v-if="trendChartVisible"
        class="profit-loss-stats__chart-shell"
        :class="{ 'is-masked': isTrendChartMasked }"
      >
        <ProfitLossTrendChart
          :ledgers="selectedLedgers"
          :profit-loss-series="profitLossChartPoints"
          :storage-scope-key="currentTrendChartStorageScopeKey"
        />

        <button
          v-if="isTrendChartMasked"
          type="button"
          class="profit-loss-stats__chart-mask"
          :title="$t('ui.app.text.profit_loss_stats_chart_click_to_show')"
          @click="revealTrendChart"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="52"
            height="52"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.7"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <path
              d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"
            ></path>
            <line x1="1" y1="1" x2="23" y2="23"></line>
          </svg>
          <span>{{ $t('ui.app.text.profit_loss_stats_chart_click_to_show') }}</span>
        </button>
      </div>

      <div v-if="errorText" class="profit-loss-stats__feedback profit-loss-stats__feedback--error">
        {{ errorText }}
      </div>

      <div v-if="loading && !hasLedgers" class="profit-loss-stats__loading">
        {{ $t('ui.app.text.profit_loss_stats_loading') }}
      </div>

      <div
        v-else
        class="profit-loss-stats__ledger-toolbar"
        :class="{ 'has-trend-chart': trendChartVisible }"
      >
        <div class="profit-loss-stats__ledger-row">
          <label class="profit-loss-stats__inline-label">
            {{ $t('ui.app.text.profit_loss_stats_ledger_select_label') }}
          </label>

          <div
            ref="ledgerDropdownRef"
            class="profit-loss-stats__ledger-select"
            :class="{ 'is-open': ledgerDropdownOpen }"
          >
            <button
              type="button"
              class="profit-loss-stats__ledger-trigger"
              :disabled="!hasLedgers"
              @click="toggleLedgerDropdown"
            >
              <span class="profit-loss-stats__ledger-trigger-label">
                {{ activeLedgerDisplayLabel }}
              </span>
              <svg viewBox="0 0 1024 1024" width="10" height="10" aria-hidden="true">
                <path
                  d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
                  fill="currentColor"
                ></path>
              </svg>
            </button>

            <div v-if="ledgerDropdownOpen" class="profit-loss-stats__ledger-menu">
              <div
                v-for="ledger in regularLedgers"
                :key="ledger.id"
                class="profit-loss-stats__ledger-option"
                v-option-title="ledger.alias"
                :class="{ 'is-active': ledger.id === activeLedgerId }"
                @click="selectLedger(ledger.id)"
              >
                <span class="profit-loss-stats__ledger-option-label">{{ ledger.alias }}</span>
                <button
                  type="button"
                  class="profit-loss-stats__ledger-delete-btn"
                  title=""
                  @click="deleteLedgerFromList(ledger, $event)"
                >
                  ×
                </button>
              </div>
              <div
                v-for="ledger in systemLedgers"
                :key="ledger.id"
                class="profit-loss-stats__ledger-option profit-loss-stats__ledger-option--centered"
                v-option-title="ledger.alias"
                :class="{ 'is-active': ledger.id === activeLedgerId }"
                @click="selectLedger(ledger.id)"
              >
                <span class="profit-loss-stats__ledger-option-label">{{ ledger.alias }}</span>
              </div>
              <div
                class="profit-loss-stats__ledger-option profit-loss-stats__ledger-option--centered"
                v-option-title
                :class="{ 'is-active': isAllLedgersSelected }"
                @click="selectLedger(ALL_LEDGERS_OPTION_ID)"
              >
                <span class="profit-loss-stats__ledger-option-label">
                  📒 {{ $t('ui.app.text.profit_loss_stats_all_ledgers_option') }}
                </span>
              </div>
              <div
                ref="labelStatsOptionRef"
                class="profit-loss-stats__ledger-option profit-loss-stats__ledger-option--centered"
                v-option-title
                :class="{ 'is-active': isLabelStatsSelected }"
                @click="selectLabelStatsOption"
              >
                <span class="profit-loss-stats__ledger-option-label">
                  🏷️ {{ $t('ui.app.text.profit_loss_stats_label_stats_option') }}
                </span>
              </div>
              <div v-if="isLabelStatsSelected && labelStatsExpanded" class="profit-loss-stats__ledger-submenu">
                <div
                  v-if="!allLedgerLabelStatOptions.length"
                  class="profit-loss-stats__ledger-option profit-loss-stats__ledger-option--nested profit-loss-stats__ledger-option--muted"
                  v-option-title
                >
                  <span class="profit-loss-stats__ledger-option-label">
                    {{ $t('ui.app.text.profit_loss_stats_label_stats_option_empty') }}
                  </span>
                </div>
                <template v-else>
                  <div
                    v-for="labelOption in allLedgerLabelStatOptions"
                    :key="labelOption.key"
                    class="profit-loss-stats__ledger-option profit-loss-stats__ledger-option--nested"
                    v-option-title="labelOption.name"
                    :class="{ 'is-active': selectedLabelStatKeysSet.has(labelOption.key) }"
                    @click.stop="toggleLabelStatsSelection(labelOption.key)"
                  >
                    <span class="profit-loss-stats__ledger-option-label">
                      •&nbsp;&nbsp;{{ labelOption.name }}
                    </span>
                    <span
                      v-if="selectedLabelStatKeysSet.has(labelOption.key)"
                      class="profit-loss-stats__ledger-option-check"
                      aria-hidden="true"
                    ></span>
                  </div>
                </template>
              </div>
            </div>
          </div>
        </div>

        <div class="profit-loss-stats__toolbar-actions">
          <button
            type="button"
            class="profit-loss-stats__action-btn profit-loss-stats__action-btn--toggle-icon profit-loss-stats__action-btn--trend-chart"
            :class="{ 'is-inactive': !trendChartVisible }"
            :title="$t('ui.app.text.profit_loss_stats_trend_chart_toggle_tooltip')"
            @click="toggleTrendChartVisible"
          >
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path
                d="M4 5V19C4 19.5523 4.44772 20 5 20H19"
                stroke="currentColor"
                stroke-width="3"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
              <path
                d="M18 9L13 13.9999L10.5 11.4998L7 14.9998"
                stroke="currentColor"
                stroke-width="3"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>

          <button
            type="button"
            class="profit-loss-stats__action-btn profit-loss-stats__action-btn--toggle-icon profit-loss-stats__action-btn--currency"
            :class="{ 'is-inactive': !localCurrencyModeEnabled }"
            :title="$t('ui.app.text.profit_loss_stats_local_currency_toggle_tooltip')"
            @click="toggleLocalCurrencyMode"
          >
            <span class="profit-loss-stats__currency-symbol">$</span>
          </button>

          <button
            type="button"
            class="profit-loss-stats__action-btn"
            :disabled="!canDownloadLedgers"
            :title="$t('ui.app.text.profit_loss_stats_download_tooltip')"
            @click="downloadLedgers"
          >
            {{ $t('ui.app.text.profit_loss_stats_download_button') }}
          </button>

          <button
            type="button"
            class="profit-loss-stats__action-btn"
            :title="$t('ui.app.text.profit_loss_stats_import_tooltip')"
            @click="triggerImport"
            :disabled="ledgerImporting"
          >
            {{ $t(ledgerImporting ? 'ui.app.text.profit_loss_stats_importing' : 'ui.app.text.profit_loss_stats_import_button') }}
          </button>

          <button
            type="button"
            class="profit-loss-stats__action-btn profit-loss-stats__action-btn--create-ledger"
            :disabled="creatingLedger"
            @click="createLedger"
          >
            <span v-if="shouldShowLedgerCreationHint" class="exclamation-icon">!</span>
            {{ $t('ui.app.text.profit_loss_stats_create_ledger_button') }}
          </button>
        </div>
      </div>

      <div v-if="shouldShowLocalCurrencySettingsRow" class="profit-loss-stats__local-currency-row">
        <div class="profit-loss-stats__field profit-loss-stats__field--local-currency">
          <label>{{ $t('ui.app.text.profit_loss_stats_local_currency_name_label') }}</label>
          <div class="input-wrapper settings-inline-input-shell profit-loss-stats__local-currency-input">
            <input
              v-model="localCurrencyNameDraft"
              class="no-border"
              type="text"
              @input="handleLocalCurrencyNameInput"
            />
          </div>
        </div>
        <div class="profit-loss-stats__field profit-loss-stats__field--local-currency">
          <label>{{ localCurrencyRateLabelText }}</label>
          <div class="input-wrapper settings-inline-input-shell profit-loss-stats__local-currency-input">
            <input
              v-model="localCurrencyRateDraft"
              class="no-border"
              type="text"
              inputmode="decimal"
              @input="handleLocalCurrencyRateInput"
            />
          </div>
        </div>
      </div>
    </section>

    <section v-if="hasLedgers" class="trade-panel profit-loss-stats__panel profit-loss-stats__panel--bottom">
      <template v-if="isLedgerSelected">
      <div class="profit-loss-stats__headline-row">
        <div class="profit-loss-stats__title-area">
          <template v-if="isLedgerTitleEditing">
            <div class="profit-loss-stats__title-edit-row">
              <div class="input-wrapper profit-loss-stats__title-input-shell">
                <input
                v-model="ledgerAliasDraft"
                class="no-border profit-loss-stats__title-input"
                type="text"
                maxlength="32"
                @keydown.enter.prevent="saveLedger"
                @keydown.esc.prevent="cancelLedgerTitleEdit"
              />
              </div>
              <button
                type="button"
                class="profit-loss-stats__save-btn profit-loss-stats__save-btn--inline"
                @click="saveLedger"
              >
                {{ $t('ui.app.text.settings_position_data_save_button') }}
              </button>
              <button
                type="button"
                class="profit-loss-stats__save-btn profit-loss-stats__save-btn--inline profit-loss-stats__save-btn--danger-hover"
                @click="cancelLedgerTitleEdit"
              >
                {{ $t('ui.app.text.profit_loss_stats_cancel_button') }}
              </button>
            </div>
          </template>
          <template v-else>
            <div class="profit-loss-stats__title-display">
              <h3 class="profit-loss-stats__ledger-title">
                {{ activeLedger?.alias || '--' }}
              </h3>
              <InfoIcon
                v-if="activeLedger?.system_key === SYSTEM_LEDGER_KEY_ORDER_PNL"
                class="profit-loss-stats__edit-btn profit-loss-stats__fifo-info"
                :title="$t('ui.app.text.profit_loss_stats_fifo_title')"
                width="360px"
                tabindex="0"
                :aria-label="$t('ui.app.text.profit_loss_stats_fifo_title')"
              >
                <div class="tt-desc">{{ $t('ui.app.text.profit_loss_stats_fifo_rule') }}</div>
                <div class="tt-desc">{{ $t('ui.app.text.profit_loss_stats_fifo_example') }}</div>
                <div class="tt-desc">{{ $t('ui.app.text.profit_loss_stats_fifo_grid') }}</div>
              </InfoIcon>
              <button
                v-if="canEditActiveLedgerTitle"
                type="button"
                class="profit-loss-stats__edit-btn"
                @click="startLedgerTitleEdit"
              >
                <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path
                    fill-rule="evenodd"
                    clip-rule="evenodd"
                    d="m3.99 16.854-1.314 3.504a.75.75 0 0 0 .966.965l3.503-1.314a3 3 0 0 0 1.068-.687L18.36 9.175s-.354-1.061-1.414-2.122c-1.06-1.06-2.122-1.414-2.122-1.414L4.677 15.786a3 3 0 0 0-.687 1.068zm12.249-12.63 1.383-1.383c.248-.248.579-.406.925-.348.487.08 1.232.322 1.934 1.025.703.703.945 1.447 1.025 1.934.058.346-.1.677-.348.925L19.774 7.76s-.353-1.06-1.414-2.12c-1.06-1.062-2.121-1.415-2.121-1.415z"
                    fill="currentColor"
                  />
                </svg>
              </button>
              <button
                type="button"
                class="profit-loss-stats__edit-btn profit-loss-stats__aggregate-toggle-btn"
                :class="{ 'is-active': !isActiveLedgerIncludedInAllStats }"
                :title="
                  isActiveLedgerIncludedInAllStats
                    ? $t('ui.app.text.profit_loss_stats_all_ledgers_include_tooltip')
                    : $t('ui.app.text.profit_loss_stats_all_ledgers_exclude_tooltip')
                "
                :disabled="togglingLedgerIncludeInAllStats"
                @click="toggleLedgerIncludeInAllStats"
              >
                <svg
                  v-if="!isActiveLedgerIncludedInAllStats"
                  viewBox="0 0 20 20"
                  fill="none"
                  aria-hidden="true"
                >
                  <path
                    d="M10 17.982c-4.059 0-7.394-3.032-7.904-6.954l3.904.008v-.007l2.417-2.437c2.668 4.575 1.986 3.405 3.282 5.627L14.907 11H17.925c-.511 4-3.866 6.982-7.925 6.982zm0-16.018c4.085 0 7.458 3.036 7.936 7H14v.048l-1.96 1.995-2.247-3.866.006-.005-1.045-1.792-1.412 1.415.009-.006L5.122 9H2.064c.478-4 3.851-7.036 7.936-7.036zM10 0C4.477 0 0 4.478 0 10c0 5.523 4.477 10 10 10s10-4.477 10-10C20 4.478 15.523 0 10 0z"
                    fill="currentColor"
                  />
                </svg>
                <svg
                  v-else
                  viewBox="0 0 20 20"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="butt"
                  aria-hidden="true"
                >
                  <circle cx="10" cy="10" r="9"></circle>
                  <line x1="1" y1="10" x2="19" y2="10"></line>
                </svg>
              </button>
              <button
                type="button"
                class="profit-loss-stats__edit-btn profit-loss-stats__visibility-btn"
                :title="
                  showSensitiveValues
                    ? $t('ui.app.text.profit_loss_stats_hide_sensitive_values_tooltip')
                    : $t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')
                "
                @click="toggleSensitiveValuesVisibility"
              >
                <VisibilityIcon :visible="showSensitiveValues" />
              </button>
            </div>
          </template>
        </div>

        <div class="profit-loss-stats__capital-row">
          <label class="profit-loss-stats__inline-label">
            {{ $t('ui.app.text.profit_loss_stats_initial_capital_title') }}
          </label>
          <div
            class="input-wrapper suffix-input settings-inline-input-shell profit-loss-stats__compact-input"
            @click="handleInitialCapitalInputAreaClick"
          >
            <input
              ref="initialCapitalInputRef"
              v-model="initialCapitalDraft"
              class="no-border"
              type="text"
              inputmode="decimal"
              @input="
                initialCapitalDraft = normalizeDecimalInput($event.target.value, { allowNegative: false })
              "
              @keydown.enter.prevent="saveLedger"
            />
            <span class="suffix settings-inline-input-shell__suffix profit-loss-stats__compact-suffix">
              {{ $t('ui.app.text.profit_loss_stats_currency_unit') }}
            </span>
          </div>
          <button
            type="button"
            class="profit-loss-stats__save-btn"
            @click="saveLedger"
          >
            {{ $t('ui.app.text.settings_position_data_save_button') }}
          </button>
        </div>
      </div>

      <div
        class="profit-loss-stats__block profit-loss-stats__block--compose"
        :class="{ 'is-label-panel-shown': isLabelPanelShown }"
      >
        <div class="profit-loss-stats__record-create-row">
          <div class="profit-loss-stats__inline-input-group profit-loss-stats__inline-input-group--record">
              <span class="profit-loss-stats__inline-label">
                {{ $t('ui.app.text.profit_loss_stats_record_amount_label') }}
              </span>
              <div
                class="input-wrapper suffix-input settings-inline-input-shell profit-loss-stats__compact-input profit-loss-stats__record-create-amount-input"
                @click="handleRecordAmountInputAreaClick"
              >
                <button
                  type="button"
                  class="profit-loss-stats__record-sign-toggle"
                  :class="{ 'is-negative': recordAmountSignMode === '-' }"
                  @click="toggleRecordAmountSignMode"
                >
                  {{ signedRecordAmountPreviewSign }}
                </button>
                <input
                  ref="recordAmountInputRef"
                  v-model="newRecordAmount"
                  class="no-border profit-loss-stats__record-create-amount-control"
                  type="text"
                  inputmode="decimal"
                  @input="newRecordAmount = normalizeRecordAmountDraft($event.target.value)"
                  @keydown="handleRecordAmountKeydown"
                />
                <button
                  v-if="canToggleRecordInputCurrency"
                  type="button"
                  class="suffix settings-inline-input-shell__suffix profit-loss-stats__compact-suffix profit-loss-stats__record-unit-toggle"
                  :class="{
                    'is-ready': useLocalCurrencyForRecordInput,
                    'is-local': useLocalCurrencyForRecordInput,
                  }"
                  @click="toggleRecordInputCurrency"
                >
                  {{ recordAmountInputUnitText }}
                </button>
                <span
                  v-else
                  class="suffix settings-inline-input-shell__suffix profit-loss-stats__compact-suffix"
                >
                  {{ $t('ui.app.text.profit_loss_stats_currency_unit') }}
                </span>
              </div>
          </div>

          <div class="input-wrapper suffix-input settings-inline-input-shell profit-loss-stats__input-shell profit-loss-stats__record-remark-input">
            <textarea
              ref="recordAliasInputRef"
              v-model="newRecordAlias"
              class="no-border"
              rows="2"
              maxlength="128"
              :placeholder="$t('ui.app.text.profit_loss_stats_record_alias_placeholder')"
              @keydown="handleRecordAliasKeydown"
            ></textarea>
            <button
              type="button"
              class="profit-loss-stats__label-toggle-btn"
              :class="{ 'is-active': isLabelPanelShown }"
              @click="toggleLabelPanel"
            >
              {{ $t('ui.app.text.profit_loss_stats_label_toggle_button') }}
            </button>
          </div>

          <button
            type="button"
            class="profit-loss-stats__save-btn profit-loss-stats__save-btn--inline profit-loss-stats__save-btn--gold profit-loss-stats__record-add-btn"
            :disabled="!canCreateRecord"
            @click="createRecord"
          >
            {{ $t('ui.app.text.profit_loss_stats_record_add_button') }}
          </button>
        </div>

        <div
          v-if="isLabelPanelShown"
          class="profit-loss-stats__label-panel"
          :class="{ 'is-record-edit-mode': isRecordLabelEditMode }"
        >
          <div v-if="!isRecordLabelEditMode" class="profit-loss-stats__label-create-row">
            <div class="input-wrapper settings-inline-input-shell profit-loss-stats__input-shell profit-loss-stats__label-name-input">
              <input
                v-model="newLabelName"
                class="no-border"
                type="text"
                maxlength="24"
                :placeholder="$t('ui.app.text.profit_loss_stats_label_name_placeholder')"
                @keydown.enter.prevent="createLabel"
              />
            </div>

            <div class="profit-loss-stats__label-color-picker">
              <button
                type="button"
                class="profit-loss-stats__label-color-btn profit-loss-stats__label-color-btn--trigger"
                :class="{ 'is-open': labelColorMenuOpen }"
                :style="{ '--label-color': selectedLabelColorHex }"
                @click="toggleLabelColorMenu"
              ></button>
              <div v-if="labelColorMenuOpen" class="profit-loss-stats__label-color-options">
                <button
                  v-for="option in LEDGER_LABEL_COLOR_OPTIONS"
                  :key="option.value"
                  type="button"
                  class="profit-loss-stats__label-color-btn profit-loss-stats__label-color-btn--option"
                  :class="{ 'is-selected': selectedLabelColor === option.value }"
                  :style="{ '--label-color': option.color }"
                  @click="selectLabelColor(option.value)"
                ></button>
              </div>
            </div>

            <button
              type="button"
              class="profit-loss-stats__save-btn profit-loss-stats__save-btn--inline profit-loss-stats__label-add-btn"
              :disabled="!canCreateLabel"
              @click="createLabel"
            >
              {{ $t('ui.app.text.profit_loss_stats_label_add_button') }}
            </button>
          </div>

          <div v-if="activeLedgerLabels.length" class="profit-loss-stats__label-plain-list">
            <div
              v-for="label in activeLedgerLabels"
              :key="label.id"
              class="profit-loss-stats__tag"
              :class="{
                'is-active': shouldRenderLedgerLabelAsActive(label),
                'is-color-visible': isLabelColorVisible(label),
                'is-picker': isRecordLabelEditMode,
                'is-solid': shouldRenderLedgerLabelAsActive(label),
                'has-remove': !isRecordLabelEditMode,
              }"
              :style="resolveLabelTagStyle(label, { solid: shouldRenderLedgerLabelAsActive(label) })"
            >
              <button
                type="button"
                class="profit-loss-stats__tag-body"
                @click="handleLedgerLabelClick(label)"
              >
                <span class="profit-loss-stats__tag-text">{{ label.name }}</span>
              </button>
              <button
                v-if="!isRecordLabelEditMode"
                type="button"
                class="profit-loss-stats__tag-remove"
                :disabled="deletingLabelId === label.id"
                @click.stop="deleteLabel(label)"
              >
                ×
              </button>
            </div>
          </div>
        </div>
      </div>
      </template>

      <template v-else-if="isAllLedgersSelected">
        <div class="profit-loss-stats__headline-row profit-loss-stats__headline-row--readonly">
          <div class="profit-loss-stats__title-area">
            <div class="profit-loss-stats__title-display profit-loss-stats__title-display--readonly-page">
              <h3 class="profit-loss-stats__ledger-title">
                {{ $t('ui.app.text.profit_loss_stats_all_ledgers_option') }}
              </h3>
              <button
                type="button"
                class="profit-loss-stats__edit-btn profit-loss-stats__visibility-btn"
                :title="
                  allLedgersPageVisible
                    ? $t('ui.app.text.profit_loss_stats_hide_sensitive_values_tooltip')
                    : $t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')
                "
                @click="toggleAllLedgersPageVisibility"
              >
                <svg
                  v-if="allLedgersPageVisible"
                  xmlns="http://www.w3.org/2000/svg"
                  width="14"
                  height="14"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  aria-hidden="true"
                >
                  <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                  <circle cx="12" cy="12" r="3"></circle>
                </svg>
                <svg
                  v-else
                  xmlns="http://www.w3.org/2000/svg"
                  width="16"
                  height="16"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2.4"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  aria-hidden="true"
                >
                  <path
                    d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"
                  ></path>
                  <line x1="2" y1="2" x2="22" y2="22"></line>
                </svg>
              </button>
            </div>
          </div>
        </div>
      </template>

      <template v-else-if="isLabelStatsSelected">
        <div class="profit-loss-stats__headline-row profit-loss-stats__headline-row--readonly">
          <div class="profit-loss-stats__title-area profit-loss-stats__title-area--stack">
            <div class="profit-loss-stats__title-display profit-loss-stats__title-display--label-stats">
              <h3 class="profit-loss-stats__ledger-title">
                {{ $t('ui.app.text.profit_loss_stats_label_stats_title') }}
              </h3>
              <button
                type="button"
                class="profit-loss-stats__edit-btn profit-loss-stats__visibility-btn"
                :title="
                  labelStatsPageVisible
                    ? $t('ui.app.text.profit_loss_stats_hide_sensitive_values_tooltip')
                    : $t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')
                "
                @click="toggleLabelStatsPageVisibility"
              >
                <svg
                  v-if="labelStatsPageVisible"
                  xmlns="http://www.w3.org/2000/svg"
                  width="14"
                  height="14"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  aria-hidden="true"
                >
                  <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                  <circle cx="12" cy="12" r="3"></circle>
                </svg>
                <svg
                  v-else
                  xmlns="http://www.w3.org/2000/svg"
                  width="16"
                  height="16"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2.4"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  aria-hidden="true"
                >
                  <path
                    d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"
                  ></path>
                  <line x1="2" y1="2" x2="22" y2="22"></line>
                </svg>
              </button>
              <span
                v-for="labelOption in selectedLabelStatOptions"
                :key="labelOption.key"
                class="profit-loss-stats__tag is-color-visible is-solid"
                :style="resolveLabelTagStyle(labelOption, { solid: true })"
              >
                <span class="profit-loss-stats__tag-text">{{ labelOption.name }}</span>
              </span>
            </div>
            <p class="profit-loss-stats__readonly-hint">
              {{
                selectedLabelStatOptions.length
                  ? $t('ui.app.text.profit_loss_stats_readonly_jump_hint')
                  : $t('ui.app.text.profit_loss_stats_label_stats_select_prompt')
              }}
            </p>
          </div>
        </div>
      </template>

      <div
        class="profit-loss-stats__metrics-row"
        :class="{
          'profit-loss-stats__metrics-row--aggregate': isAggregateSelection,
          'profit-loss-stats__metrics-row--after-label-panel': isLedgerSelected && isLabelPanelShown,
          'profit-loss-stats__metrics-row--search-open': recordSearchVisible,
        }"
      >
        <template v-if="!isLabelStatsSelected">
          <div class="profit-loss-stats__metrics-summary">
            <div class="profit-loss-stats__metric">
              <span class="profit-loss-stats__metric-label">
                {{ $t('ui.app.text.profit_loss_stats_current_capital_title') }}
              </span>
              <span
                class="profit-loss-stats__metric-value"
                @mouseenter="handleSummaryMetricSensitiveMouseEnter(SUMMARY_METRIC_CURRENT_CAPITAL)"
                @mouseleave="handleSummaryMetricSensitiveMouseLeave(SUMMARY_METRIC_CURRENT_CAPITAL)"
              >
                <template v-if="isSummaryMetricVisible(SUMMARY_METRIC_CURRENT_CAPITAL)">
                  {{
                    isAggregateSelection
                      ? formatAggregateMetricAmount(displayStats.currentCapital)
                      : formatAmount(displayStats.currentCapital)
                  }}
                  <span class="profit-loss-stats__metric-unit">
                    {{
                      isAggregateSelection
                        ? aggregateMetricUnitText
                        : $t('ui.app.text.profit_loss_stats_currency_unit')
                    }}
                  </span>
                </template>
                <button
                  v-else
                  type="button"
                  class="profit-loss-stats__metric-reveal-btn"
                  :title="$t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')"
                  @click="handleSensitiveValueClick(resolveSummaryMetricRevealKey(SUMMARY_METRIC_CURRENT_CAPITAL), $event)"
                >
                  {{ SENSITIVE_VALUE_MASK }}
                </button>
              </span>
            </div>

            <div class="profit-loss-stats__metric">
              <span class="profit-loss-stats__metric-label">
                {{ $t('ui.app.text.profit_loss_stats_total_realized_title') }}
              </span>
              <span
                class="profit-loss-stats__metric-value"
                :class="
                  isSummaryMetricVisible(SUMMARY_METRIC_TOTAL_PNL)
                    ? resolveAmountClass(
                        shouldUseLocalCurrencyForAggregateStats
                          ? convertUsdNumberToLocalNumber(displayStats.totalPnl)
                          : displayStats.totalPnl,
                      )
                    : ''
                "
                @mouseenter="handleSummaryMetricSensitiveMouseEnter(SUMMARY_METRIC_TOTAL_PNL)"
                @mouseleave="handleSummaryMetricSensitiveMouseLeave(SUMMARY_METRIC_TOTAL_PNL)"
              >
                <template v-if="isSummaryMetricVisible(SUMMARY_METRIC_TOTAL_PNL)">
                  {{
                    isAggregateSelection
                      ? formatAggregateMetricAmount(displayStats.totalPnl, { signed: true })
                      : formatAmount(displayStats.totalPnl, { signed: true })
                  }}
                  <span class="profit-loss-stats__metric-unit">
                    {{
                      isAggregateSelection
                        ? aggregateMetricUnitText
                        : $t('ui.app.text.profit_loss_stats_currency_unit')
                    }}
                  </span>
                </template>
                <button
                  v-else
                  type="button"
                  class="profit-loss-stats__metric-reveal-btn"
                  :title="$t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')"
                  @click="handleSensitiveValueClick(resolveSummaryMetricRevealKey(SUMMARY_METRIC_TOTAL_PNL), $event)"
                >
                  {{ SENSITIVE_VALUE_MASK }}
                </button>
              </span>
            </div>

            <div class="profit-loss-stats__metric">
              <span class="profit-loss-stats__metric-label">
                {{ $t('ui.app.text.profit_loss_stats_record_count_title') }}
              </span>
              <span class="profit-loss-stats__metric-value">
                {{ displayStats.recordCount }}
              </span>
            </div>

            <div class="profit-loss-stats__metric">
              <span class="profit-loss-stats__metric-label">
                {{ $t('ui.app.text.profit_loss_stats_win_rate_title') }}
              </span>
              <span
                class="profit-loss-stats__metric-value"
                @mouseenter="handleSummaryMetricSensitiveMouseEnter(SUMMARY_METRIC_WIN_RATE)"
                @mouseleave="handleSummaryMetricSensitiveMouseLeave(SUMMARY_METRIC_WIN_RATE)"
              >
                <template v-if="isSummaryMetricVisible(SUMMARY_METRIC_WIN_RATE)">{{ displayStatsWinRateText }}</template>
                <button
                  v-else
                  type="button"
                  class="profit-loss-stats__metric-reveal-btn"
                  :title="$t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')"
                  @click="handleSensitiveValueClick(resolveSummaryMetricRevealKey(SUMMARY_METRIC_WIN_RATE), $event)"
                >
                  {{ SENSITIVE_VALUE_MASK }}
                </button>
              </span>
            </div>

            <div class="profit-loss-stats__metric">
              <span class="profit-loss-stats__metric-label">
                {{ $t('ui.app.text.profit_loss_stats_profit_loss_ratio_title') }}
              </span>
              <span
                class="profit-loss-stats__metric-value"
                @mouseenter="handleSummaryMetricSensitiveMouseEnter(SUMMARY_METRIC_PROFIT_LOSS_RATIO)"
                @mouseleave="handleSummaryMetricSensitiveMouseLeave(SUMMARY_METRIC_PROFIT_LOSS_RATIO)"
              >
                <template v-if="isSummaryMetricVisible(SUMMARY_METRIC_PROFIT_LOSS_RATIO)">{{ displayStatsProfitLossRatioText }}</template>
                <button
                  v-else
                  type="button"
                  class="profit-loss-stats__metric-reveal-btn"
                  :title="$t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')"
                  @click="handleSensitiveValueClick(resolveSummaryMetricRevealKey(SUMMARY_METRIC_PROFIT_LOSS_RATIO), $event)"
                >
                  {{ SENSITIVE_VALUE_MASK }}
                </button>
              </span>
            </div>
          </div>

          <div class="profit-loss-stats__metrics-actions">
            <div
              class="input-wrapper settings-inline-input-shell profit-loss-stats__metric-search-shell"
              :class="{ 'is-open': recordSearchVisible }"
              :aria-hidden="recordSearchVisible ? 'false' : 'true'"
            >
              <input
                ref="recordSearchInputRef"
                v-model="recordSearchDraft"
                class="no-border"
                type="text"
                :tabindex="recordSearchVisible ? 0 : -1"
                :placeholder="$t('ui.app.text.profit_loss_stats_records_search_placeholder')"
                @input="handleRecordSearchInput"
                @keydown="handleRecordSearchKeydown"
              />
            </div>

            <button
              type="button"
              class="profit-loss-stats__metric-search-btn"
              :class="{ 'is-active': recordSearchVisible || appliedRecordSearchKeyword }"
              :title="$t('ui.app.text.profit_loss_stats_records_search_scope_tooltip')"
              @click="toggleRecordSearch"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M15.7955 15.8111L21 21M18 10.5C18 14.6421 14.6421 18 10.5 18C6.35786 18 3 14.6421 3 10.5C3 6.35786 6.35786 3 10.5 3C14.6421 3 18 6.35786 18 10.5Z"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
          </div>
        </template>

        <template v-else>
          <div class="profit-loss-stats__metrics-summary profit-loss-stats__metrics-summary--aggregate">
            <div class="profit-loss-stats__metric">
              <span class="profit-loss-stats__metric-label">
                {{ $t('ui.app.text.profit_loss_stats_total_realized_title') }}
              </span>
              <span
                class="profit-loss-stats__metric-value"
                :class="
                  isSummaryMetricVisible(SUMMARY_METRIC_TOTAL_PNL)
                    ? resolveAmountClass(
                        shouldUseLocalCurrencyForAggregateStats
                          ? convertUsdNumberToLocalNumber(displayStats.totalPnl)
                          : displayStats.totalPnl,
                      )
                    : ''
                "
                @mouseenter="handleSummaryMetricSensitiveMouseEnter(SUMMARY_METRIC_TOTAL_PNL)"
                @mouseleave="handleSummaryMetricSensitiveMouseLeave(SUMMARY_METRIC_TOTAL_PNL)"
              >
                <template v-if="isSummaryMetricVisible(SUMMARY_METRIC_TOTAL_PNL)">
                  {{ formatAggregateMetricAmount(displayStats.totalPnl, { signed: true }) }}
                  <span class="profit-loss-stats__metric-unit">
                    {{ aggregateMetricUnitText }}
                  </span>
                </template>
                <button
                  v-else
                  type="button"
                  class="profit-loss-stats__metric-reveal-btn"
                  :title="$t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')"
                  @click="handleSensitiveValueClick(resolveSummaryMetricRevealKey(SUMMARY_METRIC_TOTAL_PNL), $event)"
                >
                  {{ SENSITIVE_VALUE_MASK }}
                </button>
              </span>
            </div>

            <div class="profit-loss-stats__metric">
              <span class="profit-loss-stats__metric-label">
                {{ $t('ui.app.text.profit_loss_stats_record_count_title') }}
              </span>
              <span class="profit-loss-stats__metric-value">
                {{ displayStats.recordCount }}
              </span>
            </div>

            <div class="profit-loss-stats__metric">
              <span class="profit-loss-stats__metric-label">
                {{ $t('ui.app.text.profit_loss_stats_win_rate_title') }}
              </span>
              <span
                class="profit-loss-stats__metric-value"
                @mouseenter="handleSummaryMetricSensitiveMouseEnter(SUMMARY_METRIC_WIN_RATE)"
                @mouseleave="handleSummaryMetricSensitiveMouseLeave(SUMMARY_METRIC_WIN_RATE)"
              >
                <template v-if="isSummaryMetricVisible(SUMMARY_METRIC_WIN_RATE)">{{ displayStatsWinRateText }}</template>
                <button
                  v-else
                  type="button"
                  class="profit-loss-stats__metric-reveal-btn"
                  :title="$t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')"
                  @click="handleSensitiveValueClick(resolveSummaryMetricRevealKey(SUMMARY_METRIC_WIN_RATE), $event)"
                >
                  {{ SENSITIVE_VALUE_MASK }}
                </button>
              </span>
            </div>

            <div class="profit-loss-stats__metric">
              <span class="profit-loss-stats__metric-label">
                {{ $t('ui.app.text.profit_loss_stats_profit_loss_ratio_title') }}
              </span>
              <span
                class="profit-loss-stats__metric-value"
                @mouseenter="handleSummaryMetricSensitiveMouseEnter(SUMMARY_METRIC_PROFIT_LOSS_RATIO)"
                @mouseleave="handleSummaryMetricSensitiveMouseLeave(SUMMARY_METRIC_PROFIT_LOSS_RATIO)"
              >
                <template v-if="isSummaryMetricVisible(SUMMARY_METRIC_PROFIT_LOSS_RATIO)">{{ displayStatsProfitLossRatioText }}</template>
                <button
                  v-else
                  type="button"
                  class="profit-loss-stats__metric-reveal-btn"
                  :title="$t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')"
                  @click="handleSensitiveValueClick(resolveSummaryMetricRevealKey(SUMMARY_METRIC_PROFIT_LOSS_RATIO), $event)"
                >
                  {{ SENSITIVE_VALUE_MASK }}
                </button>
              </span>
            </div>
          </div>

          <div class="profit-loss-stats__metrics-actions">
            <div
              class="input-wrapper settings-inline-input-shell profit-loss-stats__metric-search-shell"
              :class="{ 'is-open': recordSearchVisible }"
              :aria-hidden="recordSearchVisible ? 'false' : 'true'"
            >
              <input
                ref="recordSearchInputRef"
                v-model="recordSearchDraft"
                class="no-border"
                type="text"
                :tabindex="recordSearchVisible ? 0 : -1"
                :placeholder="$t('ui.app.text.profit_loss_stats_records_search_placeholder')"
                @input="handleRecordSearchInput"
                @keydown="handleRecordSearchKeydown"
              />
            </div>

            <button
              type="button"
              class="profit-loss-stats__metric-search-btn"
              :class="{ 'is-active': recordSearchVisible || appliedRecordSearchKeyword }"
              :title="$t('ui.app.text.profit_loss_stats_records_search_scope_tooltip')"
              @click="toggleRecordSearch"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M15.7955 15.8111L21 21M18 10.5C18 14.6421 14.6421 18 10.5 18C6.35786 18 3 14.6421 3 10.5C3 6.35786 6.35786 3 10.5 3C14.6421 3 18 6.35786 18 10.5Z"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
          </div>
        </template>
      </div>

      <template v-if="isLedgerSelected">
      <div class="profit-loss-stats__block">
        <div v-if="isRecordEditorVisible" class="profit-loss-stats__record-editor-row">
          <template v-if="activeEditingField === 'amount'">
            <div class="input-wrapper suffix-input settings-inline-input-shell profit-loss-stats__record-editor-input-shell profit-loss-stats__record-editor-input-shell--amount">
              <input
                ref="recordEditorInputRef"
                v-model="editingRecordAmountDraft"
                class="no-border"
                type="text"
                inputmode="decimal"
                :placeholder="$t('ui.app.text.profit_loss_stats_record_amount_placeholder')"
                @input="editingRecordAmountDraft = normalizeDecimalInput($event.target.value, { allowNegative: true })"
                @keydown="handleRecordEditorKeydown"
              />
              <span class="suffix settings-inline-input-shell__suffix profit-loss-stats__record-editor-suffix">
                {{ $t('ui.app.text.profit_loss_stats_currency_unit') }}
              </span>
            </div>
          </template>

          <template v-else-if="activeEditingField === 'alias'">
            <div class="input-wrapper settings-inline-input-shell profit-loss-stats__input-shell profit-loss-stats__record-editor-input-shell profit-loss-stats__record-editor-input-shell--alias">
              <textarea
                ref="recordEditorInputRef"
                v-model="renameRecordAliasDraft"
                class="no-border"
                rows="2"
                maxlength="128"
                :placeholder="$t('ui.app.text.profit_loss_stats_record_alias_placeholder')"
                @keydown="handleRecordEditorKeydown"
              ></textarea>
            </div>
          </template>

          <template v-else>
            <div class="input-wrapper settings-inline-input-shell profit-loss-stats__record-editor-input-shell profit-loss-stats__record-editor-input-shell--time">
              <input
                ref="recordEditorInputRef"
                v-model="editingRecordTimeDraft"
                class="no-border"
                type="text"
                :placeholder="$t('ui.app.text.profit_loss_stats_record_time_placeholder')"
                @keydown="handleRecordEditorKeydown"
              />
            </div>
          </template>

          <div class="profit-loss-stats__record-editor-actions">
            <button
              type="button"
              class="profit-loss-stats__save-btn profit-loss-stats__save-btn--inline profit-loss-stats__save-btn--gold"
              :disabled="!canConfirmRecordEdit"
              @click="confirmRecordEdit"
            >
              {{ $t('ui.app.text.profit_loss_stats_record_edit_confirm_button') }}
            </button>
            <button
              type="button"
              class="profit-loss-stats__save-btn profit-loss-stats__save-btn--inline profit-loss-stats__save-btn--cancel"
              @click="clearRecordInlineEdits"
            >
              {{ $t('ui.app.text.profit_loss_stats_cancel_button') }}
            </button>
          </div>
        </div>

        <div v-if="recordsLoading && !pagedActiveRecords.length" class="profit-loss-stats__empty-records">
          {{ $t('ui.app.text.profit_loss_stats_loading') }}
        </div>

        <div v-else-if="shouldShowActiveRecordsEmpty" class="profit-loss-stats__empty-records">
          {{ $t('ui.app.text.profit_loss_stats_records_empty') }}
        </div>

        <div v-else-if="shouldShowActiveRecordsSearchEmpty" class="profit-loss-stats__empty-records">
          {{ $t('ui.app.text.profit_loss_stats_records_search_empty') }}
        </div>

        <div v-else class="profit-loss-stats__records-shell">
          <div ref="ledgerRecordsTableRef" class="profit-loss-stats__records-table">
            <div class="profit-loss-stats__records-head">
              <div>{{ $t('ui.app.text.profit_loss_stats_records_pnl_header') }}</div>
              <div>{{ $t('ui.app.text.profit_loss_stats_records_alias_header') }}</div>
              <div>{{ $t('ui.app.text.profit_loss_stats_records_time_header') }}</div>
              <div></div>
            </div>

            <div
              v-for="record in pagedActiveRecords"
              :key="record.id"
              class="profit-loss-stats__records-item"
              :class="{ 'is-jump-highlighted': isJumpHighlightedRecord(record) }"
              :data-record-id="record.id"
            >
              <div class="profit-loss-stats__records-row">
                <div
                  class="profit-loss-stats__records-cell profit-loss-stats__records-cell--amount"
                  :class="[
                    isRecordAmountVisible(record) ? resolveAmountClass(record.realized_pnl_text ?? record.realized_pnl) : '',
                    { 'is-editing': isRecordCellEditing(record, 'amount') },
                  ]"
                >
                <div class="profit-loss-stats__records-cell-layout profit-loss-stats__records-cell-layout--amount">
                  <span
                    class="profit-loss-stats__record-amount-text"
                    @mouseenter="handleRecordAmountSensitiveMouseEnter(record)"
                    @mouseleave="handleRecordAmountSensitiveMouseLeave(record)"
                  >
                    <template v-if="isRecordAmountVisible(record)">
                      {{ formatAmount(record.realized_pnl_text ?? record.realized_pnl, { signed: true }) }}
                      {{ $t('ui.app.text.profit_loss_stats_currency_unit') }}
                    </template>
                    <button
                      v-else
                      type="button"
                      class="profit-loss-stats__metric-reveal-btn profit-loss-stats__record-amount-reveal-btn"
                      :title="$t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')"
                      @click="handleSensitiveValueClick(resolveRecordAmountRevealKey(record), $event)"
                    >
                      {{ SENSITIVE_VALUE_MASK }}
                    </button>
                  </span>
                  <button
                    type="button"
                    class="profit-loss-stats__edit-btn profit-loss-stats__edit-btn--cell"
                    @click="startRecordAmountEdit(record)"
                  >
                    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                      <path
                        fill-rule="evenodd"
                        clip-rule="evenodd"
                        d="m3.99 16.854-1.314 3.504a.75.75 0 0 0 .966.965l3.503-1.314a3 3 0 0 0 1.068-.687L18.36 9.175s-.354-1.061-1.414-2.122c-1.06-1.06-2.122-1.414-2.122-1.414L4.677 15.786a3 3 0 0 0-.687 1.068zm12.249-12.63 1.383-1.383c.248-.248.579-.406.925-.348.487.08 1.232.322 1.934 1.025.703.703.945 1.447 1.025 1.934.058.346-.1.677-.348.925L19.774 7.76s-.353-1.06-1.414-2.12c-1.06-1.062-2.121-1.415-2.121-1.415z"
                        fill="currentColor"
                      />
                    </svg>
                  </button>
                </div>
              </div>

                <div
                  class="profit-loss-stats__records-cell profit-loss-stats__records-cell--main"
                  :class="{ 'is-editing': isRecordCellEditing(record, 'alias') }"
                >
                <div class="profit-loss-stats__records-cell-layout">
                  <span
                    class="profit-loss-stats__record-alias"
                    :class="{ 'is-default': isDefaultRecordAlias(record.alias) }"
                  >
                    {{ formatRecordAliasForDisplay(record.alias) }}
                  </span>
                  <button
                    type="button"
                    class="profit-loss-stats__edit-btn profit-loss-stats__edit-btn--cell"
                    @click="startRecordRename(record)"
                  >
                    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                      <path
                        fill-rule="evenodd"
                        clip-rule="evenodd"
                        d="m3.99 16.854-1.314 3.504a.75.75 0 0 0 .966.965l3.503-1.314a3 3 0 0 0 1.068-.687L18.36 9.175s-.354-1.061-1.414-2.122c-1.06-1.06-2.122-1.414-2.122-1.414L4.677 15.786a3 3 0 0 0-.687 1.068zm12.249-12.63 1.383-1.383c.248-.248.579-.406.925-.348.487.08 1.232.322 1.934 1.025.703.703.945 1.447 1.025 1.934.058.346-.1.677-.348.925L19.774 7.76s-.353-1.06-1.414-2.12c-1.06-1.062-2.121-1.415-2.121-1.415z"
                        fill="currentColor"
                      />
                    </svg>
                  </button>
                </div>
              </div>

                <div
                  class="profit-loss-stats__records-cell profit-loss-stats__records-cell--time"
                  :class="{ 'is-editing': isRecordCellEditing(record, 'time') }"
                >
                <div class="profit-loss-stats__records-cell-layout">
                  <div class="profit-loss-stats__record-time-stack">
                    <span class="profit-loss-stats__record-time-line">
                      {{ formatRecordDateText(record.created_at) }}
                    </span>
                    <span class="profit-loss-stats__record-time-line">
                      {{ formatRecordTimeText(record.created_at) }}
                    </span>
                  </div>
                  <button
                    type="button"
                    class="profit-loss-stats__edit-btn profit-loss-stats__edit-btn--cell"
                    @click="startRecordTimeEdit(record)"
                  >
                    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                      <path
                        fill-rule="evenodd"
                        clip-rule="evenodd"
                        d="m3.99 16.854-1.314 3.504a.75.75 0 0 0 .966.965l3.503-1.314a3 3 0 0 0 1.068-.687L18.36 9.175s-.354-1.061-1.414-2.122c-1.06-1.06-2.122-1.414-2.122-1.414L4.677 15.786a3 3 0 0 0-.687 1.068zm12.249-12.63 1.383-1.383c.248-.248.579-.406.925-.348.487.08 1.232.322 1.934 1.025.703.703.945 1.447 1.025 1.934.058.346-.1.677-.348.925L19.774 7.76s-.353-1.06-1.414-2.12c-1.06-1.062-2.121-1.415-2.121-1.415z"
                        fill="currentColor"
                      />
                    </svg>
                  </button>
                </div>
              </div>

                <div class="profit-loss-stats__records-cell profit-loss-stats__records-cell--delete">
                <button
                  type="button"
                  class="profit-loss-stats__trash-btn"
                  :disabled="deletingRecordId === record.id"
                  @click="deleteRecord(record)"
                >
                  <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                    <path
                      d="M10 11V17"
                      stroke="currentColor"
                      stroke-width="1.8"
                      stroke-linecap="round"
                    />
                    <path
                      d="M14 11V17"
                      stroke="currentColor"
                      stroke-width="1.8"
                      stroke-linecap="round"
                    />
                    <path
                      d="M4 7H20"
                      stroke="currentColor"
                      stroke-width="1.8"
                      stroke-linecap="round"
                    />
                    <path
                      d="M6 7L7 19C7.07 19.84 7.77 20.5 8.61 20.5H15.39C16.23 20.5 16.93 19.84 17 19L18 7"
                      stroke="currentColor"
                      stroke-width="1.8"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    />
                    <path
                      d="M9.5 7V4.8C9.5 4.36 9.86 4 10.3 4H13.7C14.14 4 14.5 4.36 14.5 4.8V7"
                      stroke="currentColor"
                      stroke-width="1.8"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    />
                  </svg>
                </button>
                </div>
              </div>

              <div
                v-if="shouldShowRecordLabelRow(record)"
                class="profit-loss-stats__records-label-row"
                :class="{ 'is-editing': activeEditingRecordId === String(record.id || '') }"
              >
                <div class="profit-loss-stats__records-label-list">
                  <span v-if="!resolveRecordLabels(record).length" class="profit-loss-stats__records-label-empty">
                    {{ $t('ui.app.text.profit_loss_stats_record_label_edit_hint') }}
                  </span>
                  <div
                    v-for="label in resolveRecordLabels(record)"
                    :key="label.id"
                    class="profit-loss-stats__tag profit-loss-stats__tag--record is-color-visible is-solid"
                    :class="{
                      'is-editing': activeEditingRecordId === String(record.id || ''),
                      'has-remove': activeEditingRecordId === String(record.id || ''),
                    }"
                    :style="resolveLabelTagStyle(label, { solid: true })"
                  >
                    <span class="profit-loss-stats__tag-text">{{ label.name }}</span>
                    <button
                      v-if="activeEditingRecordId === String(record.id || '')"
                      type="button"
                      class="profit-loss-stats__tag-remove"
                      @click.stop="removeLabelFromEditingRecord(label)"
                    >
                      ×
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <AccountPagination
            v-model="ledgerRecordsPage"
            :total-pages="ledgerRecordsTotalPages"
          />
        </div>
      </div>
      </template>

      <template v-else-if="isAggregateSelection">
        <div class="profit-loss-stats__block">
          <div v-if="recordsLoading && !pagedAggregateReadonlyRecords.length" class="profit-loss-stats__empty-records">
            {{ $t('ui.app.text.profit_loss_stats_loading') }}
          </div>

          <div v-else-if="shouldShowAggregateRecordsEmpty" class="profit-loss-stats__empty-records">
            {{
              isLabelStatsSelected
                ? (
                    selectedLabelStatOptions.length
                      ? $t('ui.app.text.profit_loss_stats_label_stats_records_empty')
                      : $t('ui.app.text.profit_loss_stats_label_stats_select_prompt')
                  )
                : $t('ui.app.text.profit_loss_stats_all_ledgers_records_empty')
            }}
          </div>

          <div v-else-if="shouldShowAggregateRecordsSearchEmpty" class="profit-loss-stats__empty-records">
            {{ $t('ui.app.text.profit_loss_stats_records_search_empty') }}
          </div>

          <div v-else class="profit-loss-stats__records-shell">
            <div class="profit-loss-stats__records-table profit-loss-stats__records-table--readonly">
              <div class="profit-loss-stats__records-head">
                <div>{{ $t('ui.app.text.profit_loss_stats_records_pnl_header') }}</div>
                <div>{{ $t('ui.app.text.profit_loss_stats_records_alias_header') }}</div>
                <div>{{ $t('ui.app.text.profit_loss_stats_records_time_header') }}</div>
                <div>{{ $t('ui.app.text.profit_loss_stats_readonly_jump_header') }}</div>
              </div>

              <div
                v-for="record in pagedAggregateReadonlyRecords"
                :key="record.source_key"
                class="profit-loss-stats__records-item profit-loss-stats__records-item--readonly"
                tabindex="0"
                role="button"
                @click="jumpToLedgerRecord(record)"
                @keydown="handleLabelStatsRecordKeydown(record, $event)"
              >
                <div class="profit-loss-stats__records-row">
                  <div
                    class="profit-loss-stats__records-cell profit-loss-stats__records-cell--amount"
                    :class="isRecordAmountVisible(record) ? resolveAmountClass(record.realized_pnl_text ?? record.realized_pnl) : ''"
                  >
                    <div class="profit-loss-stats__records-cell-layout profit-loss-stats__records-cell-layout--amount">
                      <span
                        class="profit-loss-stats__record-amount-text"
                        @mouseenter="handleRecordAmountSensitiveMouseEnter(record)"
                        @mouseleave="handleRecordAmountSensitiveMouseLeave(record)"
                      >
                        <template v-if="isRecordAmountVisible(record)">
                          {{ formatAmount(record.realized_pnl_text ?? record.realized_pnl, { signed: true }) }}
                          {{ $t('ui.app.text.profit_loss_stats_currency_unit') }}
                        </template>
                        <button
                          v-else
                          type="button"
                          class="profit-loss-stats__metric-reveal-btn profit-loss-stats__record-amount-reveal-btn"
                          :title="$t('ui.app.text.profit_loss_stats_show_sensitive_values_tooltip')"
                          @click="handleSensitiveValueClick(resolveRecordAmountRevealKey(record), $event)"
                        >
                          {{ SENSITIVE_VALUE_MASK }}
                        </button>
                      </span>
                    </div>
                  </div>

                  <div class="profit-loss-stats__records-cell profit-loss-stats__records-cell--main">
                    <div class="profit-loss-stats__records-cell-layout">
                      <div class="profit-loss-stats__record-alias-stack">
                        <span
                          class="profit-loss-stats__record-alias"
                          :class="{ 'is-default': isDefaultRecordAlias(record.alias) }"
                        >
                          {{ formatRecordAliasForDisplay(record.alias) }}
                        </span>
                        <span class="profit-loss-stats__record-ledger-hint">
                          {{ $t('ui.app.text.profit_loss_stats_readonly_source_ledger_param0', { p0: record.source_ledger_alias }) }}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div class="profit-loss-stats__records-cell profit-loss-stats__records-cell--time">
                    <div class="profit-loss-stats__records-cell-layout">
                      <div class="profit-loss-stats__record-time-stack">
                        <span class="profit-loss-stats__record-time-line">
                          {{ formatRecordDateText(record.created_at) }}
                        </span>
                        <span class="profit-loss-stats__record-time-line">
                          {{ formatRecordTimeText(record.created_at) }}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div class="profit-loss-stats__records-cell profit-loss-stats__records-cell--jump">
                    <span class="profit-loss-stats__records-jump-indicator">↗</span>
                  </div>
                </div>

                <div
                  v-if="hasRecordLabels(record)"
                  class="profit-loss-stats__records-label-row"
                >
                  <div class="profit-loss-stats__records-label-list">
                    <div
                      v-for="label in resolveRecordLabels(record)"
                      :key="`${record.source_key}:${label.id}`"
                      class="profit-loss-stats__tag profit-loss-stats__tag--record is-color-visible is-solid"
                      :style="resolveLabelTagStyle(label, { solid: true })"
                    >
                      <span class="profit-loss-stats__tag-text">{{ label.name }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <AccountPagination
              v-model="aggregateRecordsPage"
              :total-pages="aggregateRecordsTotalPages"
            />
          </div>
        </div>
      </template>
    </section>
  </div>
</template>

<style scoped>
.profit-loss-stats {
  display: flex;
  flex-direction: column;
  gap: 14px;
  --profit-loss-row-edit-btn-shift-y: 0px;
}

.profit-loss-stats__import-input {
  display: none;
}

.profit-loss-stats__panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 18px 18px 16px;
}

.profit-loss-stats__chart-shell {
  position: relative;
  border-radius: 12px;
  overflow: hidden;
}

.profit-loss-stats__chart-shell.is-masked :deep(.profit-loss-trend-chart) {
  filter: grayscale(1);
  opacity: 0.18;
  pointer-events: none;
  user-select: none;
}

.profit-loss-stats__chart-mask {
  position: absolute;
  inset: 0;
  z-index: 4;
  border: none;
  border-radius: 12px;
  background: var(--bg-card);
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--border-color) 82%, transparent);
  color: var(--text-secondary);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  cursor: pointer;
  transition:
    background-color 0.2s ease,
    color 0.2s ease;
}

.profit-loss-stats__chart-mask:hover {
  color: var(--text-primary);
}

.profit-loss-stats__chart-mask svg {
  display: block;
}

.profit-loss-stats__chart-mask span {
  font-size: 13px;
  line-height: 1.2;
  font-weight: 600;
}

.profit-loss-stats__title {
  margin: 0;
  font-size: 16px;
  line-height: 1.2;
  font-weight: 700;
  color: var(--text-primary);
}

.profit-loss-stats__feedback {
  font-size: 12px;
  line-height: 1.45;
}

.profit-loss-stats__feedback--error {
  color: var(--accent-red);
}

.profit-loss-stats__loading,
.profit-loss-stats__empty-records {
  font-size: 12px;
  color: var(--text-secondary);
}

.profit-loss-stats__ledger-toolbar,
.profit-loss-stats__ledger-row,
.profit-loss-stats__headline-row,
.profit-loss-stats__capital-row,
.profit-loss-stats__title-display,
.profit-loss-stats__inline-input-group {
  display: flex;
  align-items: center;
  gap: 10px;
}

.profit-loss-stats__ledger-toolbar,
.profit-loss-stats__headline-row {
  justify-content: space-between;
}

.profit-loss-stats__ledger-toolbar {
  gap: 8px;
}

.profit-loss-stats__ledger-toolbar.has-trend-chart {
  margin-top: 0;
}

.profit-loss-stats__toolbar-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.profit-loss-stats__local-currency-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 10px;
}

.profit-loss-stats__field.profit-loss-stats__field--local-currency {
  flex-direction: row;
  align-items: center;
  gap: 10px;
}

.profit-loss-stats__field.profit-loss-stats__field--local-currency label {
  flex: 0 0 auto;
  white-space: nowrap;
}

.profit-loss-stats__local-currency-input {
  flex: 1 1 auto;
  min-width: 0;
  height: auto;
  min-height: 0;
  padding: 3px 12px;
}

.profit-loss-stats__ledger-row {
  min-width: 0;
  flex: 1 1 auto;
}

.profit-loss-stats__inline-label {
  flex: 0 0 auto;
  font-size: 12px;
  line-height: 1.2;
  color: var(--text-secondary);
  white-space: nowrap;
}

.profit-loss-stats__ledger-select {
  position: relative;
  width: min(320px, 100%);
  min-width: 0;
}

.profit-loss-stats__ledger-trigger {
  width: 100%;
  min-height: 0;
  padding: 3px 10px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-primary);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
  font-size: 12px;
  line-height: 1.2;
}

.profit-loss-stats__ledger-trigger:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.profit-loss-stats__ledger-trigger-label,
.profit-loss-stats__ledger-option-label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.profit-loss-stats__ledger-menu {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  right: 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  max-height: 220px;
  overflow-y: auto;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: color-mix(in srgb, var(--bg-input) 92%, black 8%);
  box-shadow: 0 6px 14px rgba(0, 0, 0, 0.16);
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.profit-loss-stats__ledger-menu::-webkit-scrollbar {
  width: 4px;
}

.profit-loss-stats__ledger-menu::-webkit-scrollbar-track {
  background: transparent;
}

.profit-loss-stats__ledger-menu::-webkit-scrollbar-thumb {
  background-color: var(--text-tertiary);
  border-radius: 4px;
}

.profit-loss-stats__ledger-menu::-webkit-scrollbar-thumb:hover {
  background-color: var(--text-secondary);
}

.profit-loss-stats__ledger-option {
  min-height: 28px;
  padding: 2px 6px 2px 10px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 11px;
  line-height: 1.2;
  color: var(--text-primary);
  cursor: pointer;
}

.profit-loss-stats__ledger-option--centered {
  justify-content: center;
  padding-left: 10px;
  padding-right: 10px;
  text-align: center;
}

.profit-loss-stats__ledger-option:hover {
  background: color-mix(in srgb, var(--bg-segment) 78%, var(--bg-input) 22%);
}

.profit-loss-stats__ledger-option.is-active {
  background: color-mix(in srgb, var(--bg-segment) 82%, var(--bg-input) 18%);
}

.profit-loss-stats__ledger-submenu {
  display: flex;
  flex-direction: column;
}

.profit-loss-stats__ledger-option--nested {
  padding-left: 24px;
}

.profit-loss-stats__ledger-option--muted {
  color: var(--text-secondary);
  cursor: default;
}

.profit-loss-stats__ledger-option-check {
  position: relative;
  width: 12px;
  height: 9px;
  flex-shrink: 0;
}

.profit-loss-stats__ledger-option-check::before {
  content: '';
  position: absolute;
  left: 2px;
  top: -1px;
  width: 4px;
  height: 8px;
  border-right: 1.7px solid color-mix(in srgb, var(--accent-gold) 82%, white 18%);
  border-bottom: 1.7px solid color-mix(in srgb, var(--accent-gold) 82%, white 18%);
  transform: rotate(42deg);
}

.profit-loss-stats__ledger-delete-btn {
  width: 18px;
  height: 18px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  flex-shrink: 0;
  padding: 0;
  font-size: 12px;
  line-height: 1;
}

.profit-loss-stats__ledger-delete-btn:hover:not(:disabled) {
  color: var(--accent-red);
  background: color-mix(in srgb, var(--accent-red) 12%, transparent);
}

.profit-loss-stats__title-input-shell,
.profit-loss-stats__input-shell,
.profit-loss-stats__compact-input {
  min-width: 0;
  height: auto;
  min-height: 0;
  padding: 3px 12px;
}

.profit-loss-stats__title-area {
  display: flex;
  align-items: center;
  min-width: 0;
  flex: 1 1 auto;
}

.profit-loss-stats__title-area--stack {
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}

.profit-loss-stats__title-edit-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.profit-loss-stats__title-input-shell {
  width: min(260px, 100%);
}

.profit-loss-stats__title-display {
  min-width: 0;
}

.profit-loss-stats__title-display--label-stats {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.profit-loss-stats__title-display--readonly-page {
  display: flex;
  align-items: center;
  gap: 8px;
}

.profit-loss-stats__title-display--readonly-page .profit-loss-stats__ledger-title,
.profit-loss-stats__title-display--label-stats .profit-loss-stats__ledger-title {
  transform: none;
}

.profit-loss-stats__title-display--readonly-page .profit-loss-stats__visibility-btn,
.profit-loss-stats__title-display--label-stats .profit-loss-stats__visibility-btn {
  transform: none;
  align-self: center;
}

.profit-loss-stats__ledger-title {
  margin: 0;
  font-size: 21px;
  line-height: 1.2;
  font-weight: 700;
  color: var(--text-primary);
  transform: translateY(-6px);
}

.profit-loss-stats__readonly-hint {
  margin: 0;
  font-size: 11px;
  line-height: 1.45;
  color: var(--text-secondary);
}

.profit-loss-stats__edit-btn {
  width: 20px;
  height: 20px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: color 0.2s ease;
    transform: translateY(-4px);
}

.profit-loss-stats__edit-btn:hover {
  color: var(--accent-gold);
}

.profit-loss-stats__fifo-info {
  cursor: help;
}

.profit-loss-stats__visibility-btn {
  margin-left: -4px;
}

.profit-loss-stats__aggregate-toggle-btn {
  margin-left: -2px;
}

.profit-loss-stats__aggregate-toggle-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.profit-loss-stats__aggregate-toggle-btn.is-active {
  color: var(--text-secondary);
}

.profit-loss-stats__aggregate-toggle-btn + .profit-loss-stats__visibility-btn {
  margin-left: 0px;
}

.profit-loss-stats__aggregate-toggle-btn svg {
  width: 14px;
  height: 14px;
}

.profit-loss-stats__edit-btn svg {
  width: 14px;
  height: 14px;
  display: block;
}

.profit-loss-stats__visibility-btn svg {
  width: 16px;
  height: 16px;
}

.profit-loss-stats__title-input {
  min-width: 0;
  height: auto;
  font-size: 14px;
  line-height: 1.2;
  font-weight: 700;
}

.profit-loss-stats__field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.profit-loss-stats__field label {
  margin: 0;
  font-size: 12px;
  line-height: 1.2;
  color: var(--text-secondary);
}

.profit-loss-stats__field--amount {
  width: 140px;
}

.profit-loss-stats__field--remark {
  flex: 1 1 auto;
}

.profit-loss-stats__capital-row {
  justify-content: flex-end;
  flex-wrap: wrap;
}

.profit-loss-stats__input-shell :deep(input),
.profit-loss-stats__compact-input :deep(input) {
  min-width: 0;
  height: auto;
  font-size: 12px;
  line-height: 1.2;
}

.profit-loss-stats__compact-input {
  width: 108px;
  min-width: 108px;
}

.profit-loss-stats__compact-input :deep(input) {
  text-align: right;
}

.profit-loss-stats__record-create-amount-input {
  width: 162px;
  min-width: 162px;
  gap: 6px;
}

.profit-loss-stats__record-create-amount-control {
  min-width: 0;
  flex: 1 1 auto;
}

.profit-loss-stats__compact-suffix {
  display: inline-flex;
  align-items: center;
  height: 100%;
  margin-left: 4px;
  flex-shrink: 0;
  font-size: 11px;
  line-height: 1;
  color: var(--text-secondary);
}

.profit-loss-stats__record-sign-toggle {
  flex: 0 0 auto;
  min-width: 16px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-primary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 15px;
  line-height: 1;
  font-weight: 700;
  cursor: pointer;
  transition: color 0.2s ease;
}

.profit-loss-stats__record-sign-toggle:hover {
  color: var(--accent-gold);
}

.profit-loss-stats__record-sign-toggle.is-negative {
  color: var(--text-primary);
}

.profit-loss-stats__record-unit-toggle {
  padding: 0;
  border: none;
  background: transparent;
  cursor: pointer;
  transition:
    color 0.2s ease,
    text-shadow 0.2s ease,
    transform 0.2s ease;
}

.profit-loss-stats__record-unit-toggle.is-ready {
  color: var(--text-primary);
  font-weight: 700;
  animation: profit-loss-stats-unit-glow 1.8s ease-in-out infinite;
}

.profit-loss-stats__record-unit-toggle.is-local {
  color: var(--accent-gold);
  font-weight: 700;
}

.profit-loss-stats__record-unit-toggle:hover {
  color: var(--accent-gold);
}

.profit-loss-stats__save-btn,
.profit-loss-stats__action-btn {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 0;
  padding: 3px 10px;
  border-radius: 6px;
  border: 1px solid var(--border-color);
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  font-family: inherit;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    color 0.2s ease,
    background-color 0.2s ease;
}

.profit-loss-stats__save-btn {
  width: 44px;
  min-width: 44px;
  padding: 3px 6px;
  line-height: 1;
}

.profit-loss-stats__action-btn {
  min-width: 60px;
  min-height: 24px;
  line-height: 1;
}

.profit-loss-stats__toolbar-actions .profit-loss-stats__action-btn {
  min-width: 0;
  padding: 3px 8px;
  align-self: center;
}

.profit-loss-stats__action-btn--create-ledger {
  position: relative;
  overflow: visible;
}

.profit-loss-stats__action-btn--create-ledger .exclamation-icon {
  pointer-events: none;
}

.profit-loss-stats__save-btn:hover:not(:disabled),
.profit-loss-stats__action-btn:hover:not(:disabled) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.profit-loss-stats__save-btn:disabled,
.profit-loss-stats__action-btn:disabled {
  opacity: 0.55;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

.profit-loss-stats__action-btn--compact {
  min-width: 42px;
  padding: 3px 6px;
}

.profit-loss-stats__action-btn--toggle-icon {
  position: relative;
  min-width: 28px;
  width: 28px;
  padding: 3px 0;
}

.profit-loss-stats__action-btn--currency {
  font-weight: 700;
}

.profit-loss-stats__action-btn--trend-chart svg {
  position: relative;
  z-index: 1;
  width: 17px;
  height: 14px;
  display: block;
  flex: 0 0 auto;
  margin-bottom: 2px;
}

.profit-loss-stats__currency-symbol {
  position: relative;
  z-index: 1;
}

.profit-loss-stats__action-btn--toggle-icon.is-inactive::after {
  content: '';
  position: absolute;
  left: 5px;
  right: 5px;
  top: 50%;
  height: 1.5px;
  border-radius: 999px;
  background: currentColor;
  transform: translateY(-50%) rotate(32deg);
}

.profit-loss-stats__save-btn--inline {
  width: 44px;
  min-width: 44px;
}

.profit-loss-stats__save-btn--gold {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.profit-loss-stats__save-btn--gold:hover:not(:disabled) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
  background: color-mix(in srgb, var(--accent-gold) 10%, var(--bg-card));
}

.profit-loss-stats__save-btn--danger-hover:hover:not(:disabled) {
  border-color: var(--accent-red);
  color: var(--accent-red);
}

.profit-loss-stats__save-btn--cancel {
  border-color: var(--accent-red);
  color: var(--accent-red);
}

.profit-loss-stats__save-btn--cancel:hover:not(:disabled) {
  border-color: var(--accent-red);
  color: var(--accent-red);
  background: color-mix(in srgb, var(--accent-red) 10%, var(--bg-card));
}

.profit-loss-stats__action-btn--danger {
  color: var(--accent-red);
}

.profit-loss-stats__action-btn--danger:hover:not(:disabled) {
  border-color: var(--accent-red);
  color: var(--accent-red);
}

.profit-loss-stats__block,
.profit-loss-stats__metrics-row {
  padding-top: 14px;
  border-top: 1px solid color-mix(in srgb, var(--border-color) 74%, transparent);
}

.profit-loss-stats__block--compose {
  padding-top: 0;
  border-top: none;
}

.profit-loss-stats__block {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.profit-loss-stats__block.profit-loss-stats__block--compose {
  gap: 0;
}

.profit-loss-stats__block-title {
  font-size: 12px;
  line-height: 1.2;
  font-weight: 700;
  color: var(--text-primary);
}

.profit-loss-stats__block-title--inline {
  white-space: nowrap;
}

.profit-loss-stats__record-create-row {
  --record-create-control-height: 48px;
  position: relative;
  z-index: 2;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  gap: 10px;
  align-items: center;
}

.profit-loss-stats__inline-input-group--record {
  min-height: var(--record-create-control-height);
  gap: 8px;
}

.profit-loss-stats__record-create-row .profit-loss-stats__record-create-amount-input,
.profit-loss-stats__record-create-row .profit-loss-stats__record-remark-input,
.profit-loss-stats__record-create-row .profit-loss-stats__record-add-btn {
  box-sizing: border-box;
  height: var(--record-create-control-height);
  min-height: var(--record-create-control-height);
}

.profit-loss-stats__record-remark-input {
  min-width: 0;
  gap: 10px;
  padding-right: 10px;
}

.profit-loss-stats__record-remark-input :deep(textarea.no-border) {
  flex: 1 1 auto;
  width: 100%;
  min-width: 0;
  height: 32px;
  min-height: 32px;
  max-height: 32px;
  padding: 0;
  border: none;
  outline: none;
  resize: none;
  overflow-y: auto;
  background: transparent;
  color: var(--text-primary);
  font-family: inherit;
  font-size: 12px;
  line-height: 16px;
  font-weight: 500;
  white-space: pre-wrap;
  word-break: break-word;
}

.profit-loss-stats__record-create-row .profit-loss-stats__record-sign-toggle {
  width: 16px;
  min-width: 16px;
  height: 100%;
  line-height: 1;
  transform: translateY(-1px);
}

.profit-loss-stats__label-toggle-btn {
  flex: 0 0 auto;
  align-self: stretch;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 44px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1;
  font-weight: 700;
  font-family: inherit;
  cursor: pointer;
  transition: color 0.2s ease;
}

.profit-loss-stats__label-toggle-btn:hover,
.profit-loss-stats__label-toggle-btn.is-active,
.profit-loss-stats__label-toggle-btn.is-active:hover:not(:disabled) {
  color: var(--accent-gold);
}

.profit-loss-stats__label-panel {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 28px;
  margin: 9px -6px 0;
  padding: 4px 6px 6px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--bg-card);
}

.profit-loss-stats__label-panel.is-record-edit-mode {
  border-color: var(--border-color);
}

.profit-loss-stats__label-create-row {
  display: grid;
  grid-template-columns: minmax(0, 180px) auto minmax(0, 1fr) auto;
  align-items: center;
  justify-content: stretch;
  min-height: 28px;
  gap: 10px;
}

.profit-loss-stats__label-name-input {
  min-width: 0;
}

.profit-loss-stats__label-add-btn {
  grid-column: 4;
  width: auto;
  min-width: 68px;
  padding: 3px 10px;
}

.profit-loss-stats__label-color-picker {
  grid-column: 2 / 4;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  justify-content: stretch;
  gap: 6px;
  min-width: 0;
}

.profit-loss-stats__label-color-options {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  justify-self: end;
  gap: 6px;
}

.profit-loss-stats__label-color-btn {
  position: relative;
  width: 18px;
  height: 18px;
  padding: 0;
  border: 1px solid color-mix(in srgb, var(--label-color) 54%, var(--border-color));
  border-radius: 999px;
  background:
    radial-gradient(circle at 32% 28%, rgba(255, 255, 255, 0.56) 0 16%, rgba(255, 255, 255, 0.14) 30%, transparent 46%),
    linear-gradient(
      145deg,
      color-mix(in srgb, var(--label-color) 90%, white 10%),
      color-mix(in srgb, var(--label-color) 88%, black 12%)
    );
  cursor: pointer;
  flex: 0 0 auto;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.34),
    inset 0 -1px 0 rgba(0, 0, 0, 0.18),
    0 1px 2px rgba(0, 0, 0, 0.18);
  transition:
    transform 0.2s ease,
    box-shadow 0.2s ease,
    border-color 0.2s ease;
}

.profit-loss-stats__label-color-btn:hover {
  transform: translateY(-1px);
}

.profit-loss-stats__label-color-btn--trigger:hover,
.profit-loss-stats__label-color-btn--trigger.is-open {
  transform: none;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.34),
    inset 0 -1px 0 rgba(0, 0, 0, 0.18),
    0 0 0 1px color-mix(in srgb, var(--label-color) 24%, transparent),
    0 2px 5px rgba(0, 0, 0, 0.22);
}

.profit-loss-stats__label-color-btn--option {
  border: none;
  background: var(--label-color);
  box-shadow: none;
  transition:
    border-color 0.2s ease,
    outline-color 0.2s ease;
}

.profit-loss-stats__label-color-btn--option:hover {
  transform: none;
}

.profit-loss-stats__label-color-btn.is-selected {
  outline: 2px solid color-mix(in srgb, var(--accent-gold) 72%, transparent);
  outline-offset: 1px;
}

.profit-loss-stats__label-list-row {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  min-height: 28px;
  gap: 6px;
}

.profit-loss-stats__label-chip-shell {
  position: relative;
  display: inline-flex;
  align-items: center;
}

.profit-loss-stats__label-empty,
.profit-loss-stats__records-label-empty {
  font-size: 11px;
  line-height: 1.2;
  color: var(--text-secondary);
}

.profit-loss-stats__label-plain-list {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  flex-wrap: wrap;
  gap: 6px 8px;
}

.profit-loss-stats__tag {
  --tag-color: var(--border-color);
  --tag-stroke: color-mix(in srgb, var(--border-color) 78%, var(--text-secondary));
  --tag-fill: color-mix(in srgb, var(--bg-card) 90%, var(--bg-input) 10%);
  --tag-text: var(--text-secondary);
  position: relative;
  display: inline-flex;
  align-items: center;
  min-width: 0;
  max-width: 240px;
  min-height: 24px;
  color: var(--tag-text);
  border: 1px dashed var(--tag-stroke);
  border-radius: 6px;
  background: var(--tag-fill);
  box-shadow: none;
  overflow: hidden;
}

.profit-loss-stats__tag::before,
.profit-loss-stats__tag::after {
  content: '';
  position: absolute;
  left: 1px;
  right: 1px;
  pointer-events: none;
  opacity: 0;
}

.profit-loss-stats__tag::before {
  top: 1px;
  height: 44%;
  border-radius: 5px 5px 4px 4px;
  background: linear-gradient(
    to bottom,
    rgba(255, 255, 255, 0.24),
    rgba(255, 255, 255, 0.1) 48%,
    rgba(255, 255, 255, 0)
  );
}

.profit-loss-stats__tag::after {
  bottom: 1px;
  height: 8px;
  border-radius: 0 0 5px 5px;
  background: linear-gradient(to top, rgba(0, 0, 0, 0.22), rgba(0, 0, 0, 0));
}

.profit-loss-stats__tag.is-color-visible {
  --tag-fill: color-mix(in srgb, var(--tag-color) 18%, var(--bg-card));
  --tag-stroke: color-mix(in srgb, var(--tag-color) 52%, var(--border-color));
  --tag-text: color-mix(in srgb, var(--tag-color) 70%, var(--text-primary));
}

.profit-loss-stats__tag.is-picker {
  --tag-fill: color-mix(in srgb, var(--tag-color) 12%, var(--bg-card));
}

.profit-loss-stats__tag.is-solid {
  --tag-stroke: var(--tag-color);
  --tag-fill: var(--tag-color);
  --tag-text: var(--tag-solid-text, var(--text-primary));
  border-style: solid;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.22),
    inset 0 -2px 0 rgba(0, 0, 0, 0.28),
    0 2px 0 rgba(0, 0, 0, 0.22),
    0 5px 10px rgba(0, 0, 0, 0.22);
}

.profit-loss-stats__tag.is-solid::before,
.profit-loss-stats__tag.is-solid::after {
  opacity: 1;
}

.profit-loss-stats__tag-body,
.profit-loss-stats__tag-text,
.profit-loss-stats__tag-remove {
  position: relative;
  z-index: 1;
}

.profit-loss-stats__tag-body {
  display: inline-flex;
  align-items: center;
  min-width: 0;
  max-width: 100%;
  padding: 3px 10px;
  border: none;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  line-height: 1;
  cursor: pointer;
}

.profit-loss-stats__tag-text {
  display: block;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  line-height: 1;
  font-weight: 400;
}

.profit-loss-stats__tag.is-solid .profit-loss-stats__tag-text {
  font-weight: 600;
}

.profit-loss-stats__tag--record {
  padding-left: 0;
}

.profit-loss-stats__tag--record.has-remove {
  padding-right: 0;
}

.profit-loss-stats__tag--record .profit-loss-stats__tag-text {
  padding: 3px 10px;
}

.profit-loss-stats__tag-remove {
  position: relative;
  z-index: 2;
  width: auto;
  height: auto;
  padding: 3px 8px 3px 4px;
  border: none;
  background: transparent;
  color: inherit;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
  pointer-events: auto;
}

.profit-loss-stats__tag-remove:hover:not(:disabled) {
  color: var(--accent-red);
}

.profit-loss-stats__tag-remove:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.profit-loss-stats__label-chip {
  --label-chip-fill: color-mix(in srgb, var(--bg-input) 88%, var(--bg-card) 12%);
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 24px;
  max-width: 180px;
  padding: 0 14px 0 8px;
  border: 1px solid color-mix(in srgb, var(--border-color) 82%, var(--text-secondary));
  border-radius: 999px;
  background: var(--label-chip-fill);
  color: var(--text-primary);
  font-family: inherit;
  font-size: 11px;
  line-height: 1;
  cursor: pointer;
}

.profit-loss-stats__label-chip.is-color-visible {
  --label-chip-fill: color-mix(in srgb, var(--label-color) 72%, var(--bg-card) 28%);
  border-color: color-mix(in srgb, var(--label-color) 72%, var(--border-color));
}

.profit-loss-stats__label-chip svg {
  position: static;
  z-index: 0;
  width: 14px;
  height: 14px;
  color: color-mix(in srgb, var(--border-color) 82%, var(--text-secondary));
  flex: 0 0 auto;
  pointer-events: none;
}

.profit-loss-stats__label-chip.is-color-visible svg {
  color: color-mix(in srgb, var(--label-color) 72%, var(--border-color));
}

.profit-loss-stats__label-chip span,
.profit-loss-stats__label-chip button {
  position: relative;
  z-index: 1;
}

.profit-loss-stats__label-chip-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 700;
}

.profit-loss-stats__label-check {
  color: var(--text-primary);
  font-size: 11px;
  text-align: center;
}

.profit-loss-stats__label-remove-btn {
  grid-column: 3;
  width: 14px;
  height: 18px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-primary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
}

.profit-loss-stats__label-remove-btn:hover:not(:disabled) {
  color: var(--accent-red);
}

.profit-loss-stats__label-remove-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.profit-loss-stats__label-remove-btn--static {
  pointer-events: none;
}

.profit-loss-stats__label-remove-btn--floating {
  position: absolute;
  top: 50%;
  right: 0;
  transform: translateY(-50%);
  z-index: 2;
}

.profit-loss-stats__record-editor-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 10px;
  align-items: center;
}

.profit-loss-stats__record-editor-actions {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.profit-loss-stats__record-editor-input-shell {
  width: 100%;
  min-width: 0;
  min-height: 0;
  padding: 3px 10px;
  border-color: var(--border-color);
  background-color: var(--bg-card);
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.1),
    0 0 6px 1px rgba(255, 255, 255, 0.15);
}

.profit-loss-stats__record-editor-input-shell:hover,
.profit-loss-stats__record-editor-input-shell:focus-within {
  border-color: var(--text-primary);
  background-color: var(--bg-card);
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.2),
    0 0 8px 2px rgba(255, 255, 255, 0.25);
}

.profit-loss-stats__record-editor-input-shell :deep(input.no-border),
.profit-loss-stats__record-editor-input-shell :deep(textarea.no-border) {
  width: 100%;
  min-width: 0;
  min-height: 0;
  height: auto;
  padding: 0;
  border: none;
  outline: none;
  background: transparent;
  font-family: inherit;
  font-size: 12px;
  line-height: 1.2;
  font-weight: 600;
  color: var(--text-primary);
}

.profit-loss-stats__record-editor-input-shell :deep(textarea.no-border) {
  resize: none;
  overflow: hidden;
  white-space: pre-wrap;
  word-break: break-word;
}

.profit-loss-stats__record-editor-input-shell--amount :deep(input.no-border) {
  text-align: right;
}

.profit-loss-stats__record-editor-input-shell--time {
  align-items: center;
}

.profit-loss-stats__record-editor-suffix {
  display: inline-flex;
  align-items: center;
  height: 100%;
  margin-left: 4px;
  flex-shrink: 0;
  font-size: 11px;
  line-height: 1;
  color: var(--text-secondary);
}

.profit-loss-stats__metrics-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  column-gap: 12px;
  row-gap: 8px;
}

.profit-loss-stats__metrics-row--search-open {
  grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
}

.profit-loss-stats__metrics-row--aggregate {
  padding-top: 0;
  border-top: none;
}

.profit-loss-stats__metrics-row--after-label-panel {
  padding-top: 0;
  border-top: none;
}

.profit-loss-stats__metrics-summary {
  width: 100%;
  min-width: 0;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 22px;
}

.profit-loss-stats__metric {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  min-width: 0;
  flex: 0 1 auto;
}

.profit-loss-stats__metrics-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  min-width: 0;
  overflow: visible;
  flex: 0 0 auto;
  max-width: 100%;
}

.profit-loss-stats__metrics-row--search-open .profit-loss-stats__metrics-actions {
  width: 100%;
}

.profit-loss-stats__metric-label {
  font-size: 12px;
  line-height: 1.2;
  color: var(--text-secondary);
  white-space: nowrap;
}

.profit-loss-stats__metric-value {
  display: inline-flex;
  align-items: baseline;
  gap: 4px;
  font-size: 12px;
  line-height: 1.2;
  font-weight: 700;
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.profit-loss-stats__metric-reveal-btn {
  padding: 0;
  border: none;
  background: transparent;
  color: inherit;
  font: inherit;
  line-height: 1;
  cursor: pointer;
}

.profit-loss-stats__metric-reveal-btn:hover {
  color: var(--accent-gold);
}

.profit-loss-stats__metric-reveal-btn:focus-visible {
  outline: 1px solid color-mix(in srgb, var(--accent-gold) 72%, transparent);
  outline-offset: 2px;
}

.profit-loss-stats__record-amount-reveal-btn {
  min-width: 100%;
  text-align: right;
}

.profit-loss-stats__metric-search-shell {
  width: 0;
  max-width: 0;
  min-width: 0;
  opacity: 0;
  transform: translateX(10px);
  flex: 0 0 auto;
  overflow: hidden;
  transition:
    width 0.24s ease,
    max-width 0.24s ease,
    opacity 0.2s ease,
    transform 0.24s ease;
}

.profit-loss-stats__metric-search-shell.is-open {
  width: clamp(180px, 20vw, 260px);
  max-width: min(260px, calc(100vw - 96px));
  opacity: 1;
  transform: translateX(0);
}

.profit-loss-stats__metrics-row--search-open .profit-loss-stats__metric-search-shell.is-open {
  width: auto;
  max-width: none;
  flex: 1 1 auto;
}

.profit-loss-stats__metric-search-shell :deep(input) {
  min-width: 0;
  height: auto;
  font-size: 12px;
  line-height: 1.2;
}

.profit-loss-stats__metric-search-btn {
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: color 0.2s ease;
}

.profit-loss-stats__metric-search-btn:hover,
.profit-loss-stats__metric-search-btn.is-active {
  color: var(--text-primary);
}

.profit-loss-stats__metric-search-btn:hover {
  color: var(--accent-gold);
}

.profit-loss-stats__metric-search-btn svg {
  width: 16px;
  height: 16px;
  display: block;
}

.profit-loss-stats__metric-unit {
  font-size: inherit;
  line-height: inherit;
  color: var(--text-tertiary);
}

@keyframes profit-loss-stats-unit-glow {
  0%,
  100% {
    text-shadow: 0 0 0 color-mix(in srgb, var(--accent-gold) 0%, transparent);
  }
  50% {
    text-shadow: 0 0 8px color-mix(in srgb, var(--accent-gold) 72%, transparent);
  }
}

.profit-loss-stats__records-shell {
  overflow: hidden;
}

.profit-loss-stats__records-table {
  width: 100%;
  min-width: 0;
}

.profit-loss-stats__records-head,
.profit-loss-stats__records-row {
  display: grid;
  grid-template-columns: 22fr 86fr 22fr 5fr;
  column-gap: 0;
  align-items: center;
}

.profit-loss-stats__records-head {
  min-height: 38px;
  padding: 0 12px;
  border-bottom: none;
  border-radius: 12px;
  background: color-mix(in srgb, var(--text-primary) 8%, var(--bg-card));
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 800;
  letter-spacing: 0.01em;
}

.profit-loss-stats__records-item {
  border-bottom: 1px solid color-mix(in srgb, var(--border-color) 56%, transparent);
}

.profit-loss-stats__records-item.is-jump-highlighted {
  background: color-mix(in srgb, var(--accent-gold) 10%, transparent);
}

.profit-loss-stats__records-item--readonly {
  cursor: pointer;
  transition:
    background-color 0.18s ease,
    box-shadow 0.18s ease;
}

.profit-loss-stats__records-item--readonly:hover,
.profit-loss-stats__records-item--readonly:focus-visible {
  background: color-mix(in srgb, var(--bg-segment) 72%, transparent);
  outline: none;
}

.profit-loss-stats__records-row {
  padding: 11px 0;
}

.profit-loss-stats__records-label-row {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  min-height: 39px;
  padding: 0 22px 9px 0;
}

.profit-loss-stats__records-label-row.is-editing {
  background: color-mix(in srgb, var(--accent-gold) 5%, transparent);
}

.profit-loss-stats__records-label-list {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  width: 100%;
  flex-wrap: wrap;
  gap: 6px;
}

.profit-loss-stats__label-chip--record {
  cursor: default;
}

.profit-loss-stats__label-chip--record.is-editing {
  cursor: pointer;
}

.profit-loss-stats__label-chip--record:disabled {
  opacity: 1;
}

.profit-loss-stats__records-cell {
  position: relative;
  min-width: 0;
  padding: 0 4px;
  font-size: 12px;
  color: var(--text-primary);
}

.profit-loss-stats__records-cell.is-editing::before {
  content: '';
  position: absolute;
  inset: -7px 0;
  border-radius: 8px;
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--accent-gold) 52%, transparent);
  pointer-events: none;
}

.profit-loss-stats__records-cell--amount {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  font-variant-numeric: tabular-nums;
  font-weight: 700;
  min-height: 100%;
}

.profit-loss-stats__records-cell--main {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  min-width: 0;
  min-height: 100%;
  margin-left: 0;
}

.profit-loss-stats__records-cell--time {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  font-size: 11px;
  line-height: 1.25;
  color: var(--text-secondary);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  min-height: 100%;
}

.profit-loss-stats__records-head > :nth-child(3),
.profit-loss-stats__records-cell--time {
  padding-left: 4px;
}

.profit-loss-stats__records-head > :nth-child(1),
.profit-loss-stats__records-head > :nth-child(2) {
  transform: translateX(-6px);
}

.profit-loss-stats__records-head > :nth-child(3) {
  transform: translateX(6px);
}

.profit-loss-stats__records-cell--delete {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  min-height: 100%;
}

.profit-loss-stats__records-cell--jump {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  min-height: 100%;
  color: var(--text-secondary);
}

.profit-loss-stats__records-jump-indicator {
  font-size: 13px;
  line-height: 1;
}

.profit-loss-stats__record-alias {
  display: inline-block;
  max-width: 100%;
  white-space: pre-wrap;
  font-weight: 600;
  line-height: 1.35;
  color: var(--text-primary);
  word-break: break-word;
}

.profit-loss-stats__record-alias-stack {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  width: 100%;
}

.profit-loss-stats__record-ledger-hint {
  font-size: 10px;
  line-height: 1.25;
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.profit-loss-stats__record-alias.is-default {
  color: var(--text-secondary);
  font-weight: 400;
}

.profit-loss-stats__records-head > :nth-child(2) {
  margin-left: 0;
}

.profit-loss-stats__records-cell-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 16px;
  align-items: center;
  gap: 6px;
  min-width: 0;
  width: 100%;
}

.profit-loss-stats__record-amount-text {
  display: inline-flex;
  align-items: baseline;
  justify-content: flex-end;
  width: 56px;
  text-align: right;
  justify-self: end;
}

.profit-loss-stats__edit-btn--cell {
  width: 16px;
  height: 16px;
  flex: 0 0 auto;
  justify-self: end;
  padding: 0;
  border: none;
  background: transparent;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--text-secondary);
  cursor: pointer;
  opacity: 0;
  pointer-events: none;
  transform: translateY(var(--profit-loss-row-edit-btn-shift-y));
  transition:
    color 0.2s ease,
    opacity 0.2s ease;
}

.profit-loss-stats__records-cell:hover .profit-loss-stats__edit-btn--cell,
.profit-loss-stats__records-cell:focus-within .profit-loss-stats__edit-btn--cell {
  opacity: 1;
  pointer-events: auto;
}

.profit-loss-stats__edit-btn--cell:hover:not(:disabled) {
  color: var(--accent-gold);
}

.profit-loss-stats__edit-btn--cell:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.profit-loss-stats__edit-btn--cell svg {
  width: 12px;
  height: 12px;
}

.profit-loss-stats__trash-btn {
  width: 18px;
  height: 18px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.profit-loss-stats__trash-btn:hover:not(:disabled) {
  color: var(--accent-red);
}

.profit-loss-stats__trash-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.profit-loss-stats__trash-btn svg {
  width: 14px;
  height: 14px;
  display: block;
}

.profit-loss-stats__record-time-stack {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
}

.profit-loss-stats__record-time-line {
  display: block;
  white-space: nowrap;
}

.is-positive {
  color: var(--accent-green) !important;
}

.is-negative {
  color: var(--accent-red) !important;
}

@media (max-width: 980px) {
  .profit-loss-stats__ledger-toolbar,
  .profit-loss-stats__headline-row {
    flex-direction: column;
    align-items: stretch;
  }

  .profit-loss-stats__ledger-row,
  .profit-loss-stats__capital-row {
    flex-wrap: wrap;
  }

  .profit-loss-stats__toolbar-actions {
    justify-content: flex-end;
  }

  .profit-loss-stats__ledger-select,
  .profit-loss-stats__title-input-shell {
    width: 100%;
  }

  .profit-loss-stats__record-create-row {
    grid-template-columns: 1fr;
  }

  .profit-loss-stats__metrics-row {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
  }

  .profit-loss-stats__metrics-row--search-open {
    grid-template-columns: none;
  }

  .profit-loss-stats__metrics-summary {
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
  }

  .profit-loss-stats__local-currency-row {
    grid-template-columns: 1fr;
  }

  .profit-loss-stats__metrics-actions {
    justify-content: flex-start;
  }

  .profit-loss-stats__metric-search-shell {
    width: 0;
    max-width: 0;
  }

  .profit-loss-stats__metric-search-shell.is-open {
    width: min(100%, 260px);
    max-width: min(100%, 260px);
  }

  .profit-loss-stats__inline-input-group {
    justify-content: space-between;
  }

  .profit-loss-stats__metric {
    justify-content: space-between;
    min-width: 0;
  }

}

@media (max-width: 700px) {
  .profit-loss-stats__records-head,
  .profit-loss-stats__records-row {
    grid-template-columns: 22fr 86fr 22fr 5fr;
    gap: 8px;
  }
}
</style>
