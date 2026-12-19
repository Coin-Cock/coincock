<script setup>
import { computed, nextTick, onDeactivated, onUnmounted, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import { useI18n } from 'vue-i18n'
import AccountPagination from '@/components/account/AccountPagination.vue'
import HistoryProcessesDeleteFilter from '@/components/account/HistoryProcessesDeleteFilter.vue'
import BasePlanSettings, { SettingsSaveFooter } from '@/components/plans/base/Base_PlanSettings.vue'
import { getExchangeLogoMaskStyle } from '@/components/shared/exchangeLogoMasks'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import TrashButton from '@/components/shared/TrashButton.vue'
import { useAdjacentPageCache } from '@/composables/account/useAdjacentPageCache'
import { useToast } from '@/composables/shared/useToast'
import { useAccountRecordPaginationPreferences } from '@/composables/user/useAccountRecordPaginationPreferences'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'
import { formatPlainNumberText } from '@/utils/plainNumberText'

const HISTORY_PROCESSES_COLUMN_WIDTH = '120px'
const INSTRUMENT_COMPACT_EDGE_LENGTH = 5
const INSTRUMENT_COMPACT_MAX_LENGTH = 13
const COLUMN_DEFS = Object.freeze([
  { key: 'identity', labelKey: 'ui.app.text.history_processes_column_identity' },
  { key: 'terminal_status', labelKey: 'ui.app.text.history_processes_column_terminal_status' },
  { key: 'category', labelKey: 'ui.app.text.history_processes_column_category' },
  { key: 'instrument', labelKey: 'ui.app.text.history_processes_column_instrument' },
  { key: 'direction', labelKey: 'ui.app.text.history_processes_column_direction' },
  { key: 'filled_qty', labelKey: 'ui.app.text.history_processes_column_filled_qty' },
  { key: 'avg_price', labelKey: 'ui.app.text.history_processes_column_avg_price' },
  { key: 'filled_value', labelKey: 'ui.app.text.history_processes_column_filled_value' },
  { key: 'execution_identity', labelKey: 'ui.app.text.history_processes_column_execution_identity' },
  { key: 'estimated_fee', labelKey: 'ui.app.text.history_processes_column_estimated_fee' },
  { key: 'task_type', labelKey: 'ui.app.text.history_processes_column_task_type' },
  { key: 'process_source', labelKey: 'ui.app.text.history_processes_column_process_source' },
  { key: 'account', labelKey: 'ui.app.text.history_processes_column_account' },
  { key: 'record_time', labelKey: 'ui.app.text.history_processes_column_record_time' },
])
const COLUMN_DEF_MAP = new Map(COLUMN_DEFS.map((item) => [item.key, item]))
const SORTABLE_KEYS = new Set([
  'category',
  'terminal_status',
  'instrument',
  'filled_qty',
  'avg_price',
  'filled_value',
  'execution_identity',
  'estimated_fee',
  'task_type',
  'process_source',
  'account',
  'record_time',
])
const DEFAULT_COLUMN_KEYS = COLUMN_DEFS.map((item) => item.key)
const DEFAULT_SORT_DIRECTION = {
  category: 'desc',
  terminal_status: 'asc',
  instrument: 'asc',
  filled_qty: 'desc',
  avg_price: 'desc',
  filled_value: 'desc',
  execution_identity: 'asc',
  estimated_fee: 'desc',
  task_type: 'asc',
  process_source: 'asc',
  account: 'desc',
  record_time: 'desc',
}
const PROCESS_SOURCE_KIND = Object.freeze({
  plan: 'PLAN',
  independentTask: 'INDEPENDENT_TASK',
  childTask: 'CHILD_TASK',
})
const TERMINAL_STATUS_LABEL_KEYS = Object.freeze({
  COMPLETED: 'ui.app.text.history_processes_terminal_status_completed',
  PARTIAL: 'ui.app.text.history_processes_terminal_status_partial',
  CANCELLED: 'ui.app.text.history_processes_terminal_status_cancelled',
  FAILED: 'ui.app.text.history_processes_terminal_status_failed',
})
const DIRECTION_DISPLAY_DEFS = Object.freeze({
  BUY: {
    parts: [{ key: 'operation', labelKey: 'ui.app.text.settings_order_data_direction_buy', tone: 'buy' }],
  },
  SELL: {
    parts: [{ key: 'operation', labelKey: 'ui.app.text.settings_order_data_direction_sell', tone: 'sell' }],
  },
  OPEN_LONG: {
    parts: [
      { key: 'prefix', labelKey: 'ui.app.text.history_processes_direction_prefix_open', tone: '' },
      { key: 'operation', labelKey: 'ui.app.text.settings_order_data_direction_open_long', tone: 'buy' },
    ],
  },
  OPEN_SHORT: {
    parts: [
      { key: 'prefix', labelKey: 'ui.app.text.history_processes_direction_prefix_open', tone: '' },
      { key: 'operation', labelKey: 'ui.app.text.settings_order_data_direction_open_short', tone: 'sell' },
    ],
  },
  CLOSE_LONG: {
    parts: [
      { key: 'prefix', labelKey: 'ui.app.text.history_processes_direction_prefix_close', tone: '' },
      { key: 'operation', labelKey: 'ui.app.text.settings_order_data_direction_close_long', tone: 'sell' },
    ],
  },
  CLOSE_SHORT: {
    parts: [
      { key: 'prefix', labelKey: 'ui.app.text.history_processes_direction_prefix_close', tone: '' },
      { key: 'operation', labelKey: 'ui.app.text.settings_order_data_direction_close_short', tone: 'buy' },
    ],
  },
  BUY_YES: {
    parts: [
      { key: 'operation', labelKey: 'ui.app.text.settings_order_data_direction_buy', suffix: '-', tone: 'buy' },
      { key: 'outcome', text: 'YES', tone: 'yes' },
    ],
  },
  SELL_YES: {
    parts: [
      { key: 'operation', labelKey: 'ui.app.text.settings_order_data_direction_sell', suffix: '-', tone: 'sell' },
      { key: 'outcome', text: 'YES', tone: 'yes' },
    ],
  },
  BUY_NO: {
    parts: [
      { key: 'operation', labelKey: 'ui.app.text.settings_order_data_direction_buy', suffix: '-', tone: 'buy' },
      { key: 'outcome', text: 'NO', tone: 'no' },
    ],
  },
  SELL_NO: {
    parts: [
      { key: 'operation', labelKey: 'ui.app.text.settings_order_data_direction_sell', suffix: '-', tone: 'sell' },
      { key: 'outcome', text: 'NO', tone: 'no' },
    ],
  },
  GRID_LONG: {
    parts: [{ key: 'operation', labelKey: 'ui.app.text.history_processes_direction_grid_long', tone: 'buy' }],
  },
  GRID_SHORT: {
    parts: [{ key: 'operation', labelKey: 'ui.app.text.history_processes_direction_grid_short', tone: 'sell' }],
  },
  GRID_NEUTRAL: {
    parts: [{ key: 'operation', labelKey: 'ui.app.text.history_processes_direction_grid_neutral', tone: 'yes' }],
  },
})
const TRAY_KIND_LABEL_KEYS = Object.freeze({
  ce: 'ui.app.text.history_processes_tray_kind_cf01_entry',
  ct: 'ui.app.text.history_processes_tray_kind_cf01_tp',
  cb: 'ui.app.text.history_processes_tray_kind_cf01_be',
  cx: 'ui.app.text.history_processes_tray_kind_cf01_exit',
  '2e': 'ui.app.text.history_processes_tray_kind_cf02_entry',
  '2s': 'ui.app.text.history_processes_tray_kind_cf02_sl',
  '2t': 'ui.app.text.history_processes_tray_kind_cf02_tp',
  '2b': 'ui.app.text.history_processes_tray_kind_cf02_be',
  '2x': 'ui.app.text.history_processes_tray_kind_cf02_exit',
  sd: 'ui.app.text.history_processes_tray_kind_scaled',
  ca: 'ui.app.text.history_processes_tray_kind_cpm_alert',
  co: 'ui.app.text.history_processes_tray_kind_cpm_open',
  cc: 'ui.app.text.history_processes_tray_kind_cpm_close',
  hh: 'ui.app.text.history_processes_tray_kind_handoff_bracket_head',
  ha: 'ui.app.text.history_processes_tray_kind_handoff_bracket_relay_a',
  hb: 'ui.app.text.history_processes_tray_kind_handoff_bracket_relay_b',
  uh: 'ui.app.text.history_processes_tray_kind_handoff_custom_head',
  ua: 'ui.app.text.history_processes_tray_kind_handoff_custom_relay_a',
  ub: 'ui.app.text.history_processes_tray_kind_handoff_custom_relay_b',
  gc: 'ui.app.text.history_processes_tray_kind_gc',
})

const { t } = useI18n()
const { addToast } = useToast()
const { resolvedHistoryProcessesPageSize } = useAccountRecordPaginationPreferences()

const columnOrder = ref([...DEFAULT_COLUMN_KEYS])
const sortState = ref({ key: 'record_time', direction: 'desc' })
const page = ref(1)
const totalPages = ref(1)
const totalRecords = ref(0)
const sortLoading = ref(false)
const recordDemoTradesEnabled = ref(false)
const recordDemoTradesSaving = ref(false)
const errorText = ref('')
const scrollRef = ref(null)
const draggingColumnKey = ref('')
const dragOverColumnKey = ref('')
const dragOverPlacement = ref('after')
const manualRefreshPage = ref(null)
const deleteDialog = ref(null)
const deleting = ref(false)
const deleteCountdown = ref(0)
const deleteCancelButton = ref(null)
let deleteTrigger = null
let deleteTimer = null

const closeDeleteDialog = () => {
  if (deleting.value) return
  clearInterval(deleteTimer)
  deleteTimer = null
  deleteDialog.value = null
  deleteCountdown.value = 0
  deleteTrigger?.focus()
}

const openDeleteDialog = (record = null) => {
  if (deleting.value || deleteDialog.value) return
  deleteTrigger = document.activeElement
  const dialog = { record, stage: 'first', models: [], options: null, criteria: null, snapshot: null, optionsError: false }
  deleteDialog.value = dialog
  const openedDialog = deleteDialog.value
  if (!record) {
    api.get('/history-processes/deletion-options').then(({ data }) => {
      if (deleteDialog.value === openedDialog) {
        deleteDialog.value.options = data.options
      }
    }).catch(() => {
      if (deleteDialog.value === openedDialog) deleteDialog.value.optionsError = true
    })
  }
  nextTick(() => deleteCancelButton.value?.focus())
}

const deletionOptionLabel = (dimension, item) => {
  if (dimension === 'terminal_status') return terminalStatusText(item.value)
  if (dimension === 'direction') {
    if (item.value === '--') return t('ui.app.text.history_processes_delete_direction_unspecified')
    return directionParts(item.value).map((part) => part.text).join('')
  }
  if (dimension === 'account') return t('ui.app.text.history_processes_delete_account_option', { p0: item.exchange, p1: item.account_name })
  return item.value
}

const deletionSummary = computed(() => {
  const dialog = deleteDialog.value
  const criteria = dialog?.snapshot?.criteria
  if (!criteria) return ''
  const label = t(`ui.app.text.history_processes_delete_dimension_${criteria.dimension}`)
  const values = criteria.dimension === 'time'
    ? t('ui.app.text.history_processes_delete_time_summary', {
      p0: formatDateTimeInAppTimeZone(criteria.start_time), p1: formatDateTimeInAppTimeZone(criteria.end_time),
    })
    : criteria.values.map((value) => {
      const item = dialog.options[criteria.dimension].find((option) => option.value === value)
      return deletionOptionLabel(criteria.dimension, item)
    }).join(t('ui.app.text.history_processes_delete_model_separator'))
  return t('ui.app.text.history_processes_delete_filter_summary', { p0: label, p1: values })
})

const handleDeleteDialogKeydown = (event) => {
  if (event.key === 'Escape') closeDeleteDialog()
  if (event.key !== 'Tab') return
  const buttons = [...event.currentTarget.querySelectorAll('button:not(:disabled), input:not(:disabled), select:not(:disabled), [tabindex="0"]')]
  if (!buttons.length) {
    event.preventDefault()
    return
  }
  const first = buttons[0]
  const last = buttons[buttons.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

const deleteDialogMessage = computed(() => {
  const dialog = deleteDialog.value
  if (!dialog) return ''
  if (dialog.stage === 'references') {
    return t('ui.app.text.history_processes_delete_references', {
      p0: dialog.models.map((model) => model.nickname).join(t('ui.app.text.history_processes_delete_model_separator')),
    })
  }
  if (dialog.record) return t('ui.app.text.history_processes_delete_one_confirm', { p0: dialog.record.source_task_id })
  return dialog.stage === 'first'
    ? ''
    : t('ui.app.text.history_processes_delete_batch_second_confirm', { p0: dialog.snapshot.count })
})

const confirmDelete = async () => {
  const dialog = deleteDialog.value
  if (!dialog || deleting.value || deleteCountdown.value > 0) return
  if (!dialog.record && dialog.stage === 'first') {
    if (!dialog.criteria) return
    deleting.value = true
    try {
      const criteria = JSON.parse(JSON.stringify(dialog.criteria))
      const { data } = await api.post('/history-processes/deletion-preview', criteria)
      if (!data.count) {
        addToast({ title: t('ui.app.text.history_processes_delete_no_matches'), type: 'info', duration: 2000, size: 'small' })
        return
      }
      dialog.snapshot = { ...data, criteria }
      dialog.stage = 'second'
    } catch {
      addToast({ title: t('ui.app.text.history_processes_delete_failed'), type: 'error', duration: 2000, size: 'small' })
      return
    } finally {
      deleting.value = false
    }
    const deadline = Date.now() + 10000
    deleteCountdown.value = 10
    deleteTimer = setInterval(() => {
      deleteCountdown.value = Math.max(0, Math.ceil((deadline - Date.now()) / 1000))
      if (!deleteCountdown.value) {
        clearInterval(deleteTimer)
        deleteTimer = null
      }
    }, 200)
    return
  }
  deleting.value = true
  try {
    if (dialog.record) {
      await api.delete(`/history-processes/records/${encodeURIComponent(dialog.record.id)}`, {
        params: { confirm_references: dialog.stage === 'references' },
      })
    } else {
      await api.delete('/history-processes', {
        data: { ...dialog.snapshot.criteria, record_ids: dialog.snapshot.record_ids },
      })
    }
    deleting.value = false
    closeDeleteDialog()
    clearPageCache()
    page.value = 1
    await loadRecords({ targetPage: 1, reset: true })
  } catch (error) {
    const detail = error?.response?.data?.detail
    if (error?.response?.status === 409 && detail?.code === 'history_record_referenced') {
      dialog.stage = 'references'
      dialog.models = detail.models
    } else {
      addToast({
        title: t('ui.app.text.history_processes_delete_failed'),
        message: t(detail?.code === 'history_record_not_found'
          ? 'ui.app.text.history_processes_delete_not_found'
          : 'ui.app.text.history_processes_delete_failed'),
        type: 'error', size: 'small', duration: 2000, force: true,
      })
    }
  } finally {
    deleting.value = false
  }
}

let dragMoved = false

const orderedColumns = computed(() => {
  const seen = new Set()
  const result = []
  for (const key of columnOrder.value) {
    const def = COLUMN_DEF_MAP.get(key)
    if (!def || seen.has(key)) continue
    seen.add(key)
    result.push(def)
  }
  for (const def of COLUMN_DEFS) {
    if (!seen.has(def.key)) result.push(def)
  }
  return result
})

const gridTemplateColumns = computed(() =>
  [...orderedColumns.value.map(() => `minmax(${HISTORY_PROCESSES_COLUMN_WIDTH}, ${HISTORY_PROCESSES_COLUMN_WIDTH})`), '44px'].join(' '),
)

const paginationSummary = computed(() =>
  t('ui.app.text.history_processes_pagination_summary_param0_param1', {
    p0: totalRecords.value,
    p1: resolvedHistoryProcessesPageSize.value,
  }),
)
const recordDemoTradesTooltipStatus = computed(() =>
  recordDemoTradesEnabled.value
    ? t('ui.app.text.history_processes_record_demo_trades_tooltip_status_active')
    : t('ui.app.text.history_processes_record_demo_trades_tooltip_status_inactive'),
)
const recordDemoTradesTooltipDescription = computed(() =>
  recordDemoTradesEnabled.value
    ? t('ui.app.text.history_processes_record_demo_trades_tooltip_desc_active')
    : t('ui.app.text.history_processes_record_demo_trades_tooltip_desc_inactive'),
)

const normalizeColumnOrder = (rawOrder) => {
  const source = Array.isArray(rawOrder) ? rawOrder : DEFAULT_COLUMN_KEYS
  const seen = new Set()
  const result = []
  source.forEach((key) => {
    const normalizedKey = String(key || '').trim()
    if (!COLUMN_DEF_MAP.has(normalizedKey) || seen.has(normalizedKey)) return
    seen.add(normalizedKey)
    result.push(normalizedKey)
  })
  DEFAULT_COLUMN_KEYS.forEach((key) => {
    if (!seen.has(key)) result.push(key)
  })
  return result
}

const getApiErrorMessage = (error, fallbackKey) =>
  error?.response?.data?.detail || error?.message || tGlobal(fallbackKey)

const buildHistoryProcessesPageEntry = (snapshot) => ({
  snapshot: snapshot || null,
  records: Array.isArray(snapshot?.records) ? snapshot.records : [],
  pagination: snapshot?.pagination || {},
})

const applySnapshotMeta = (snapshot) => {
  columnOrder.value = normalizeColumnOrder(snapshot?.column_order)
  sortState.value = snapshot?.sort_state || { key: 'record_time', direction: 'desc' }
  if (snapshot?.settings && typeof snapshot.settings === 'object') {
    recordDemoTradesEnabled.value = Boolean(snapshot.settings.record_demo_trades)
  }
  const pagination = snapshot?.pagination || {}
  totalPages.value = Math.max(1, Number(pagination.total_pages) || 1)
  totalRecords.value = Math.max(0, Number(pagination.total) || 0)
}

const fetchHistoryProcessesPage = async (targetPage) => {
  const params = {
    page: targetPage,
    page_size: resolvedHistoryProcessesPageSize.value,
  }
  if (manualRefreshPage.value === targetPage) {
    params.manual_refresh = true
    manualRefreshPage.value = null
  }
  const { data } = await api.get('/history-processes', {
    params,
  })
  return buildHistoryProcessesPageEntry(data || {})
}

const {
  currentEntry: currentHistoryProcessesPageEntry,
  currentRecords: records,
  isCurrentPageLoading: loading,
  clearPageCache,
  ensurePageWindow,
  setPageEntry,
} = useAdjacentPageCache({
  page,
  totalPages,
  fetchPage: fetchHistoryProcessesPage,
})

const normalizeTargetPage = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0) return 1
  return Math.trunc(numeric)
}

const loadRecords = async ({ targetPage = page.value, silent = false, force = true, reset = false, manualRefresh = false } = {}) => {
  const normalizedTargetPage = normalizeTargetPage(targetPage)
  if (!silent) errorText.value = ''
  if (manualRefresh) manualRefreshPage.value = normalizedTargetPage
  try {
    const results = await ensurePageWindow({ targetPage: normalizedTargetPage, force, reset })
    const currentResult = results.find((item) => item.page === normalizedTargetPage)
    if (currentResult?.status === 'rejected') {
      errorText.value = getApiErrorMessage(currentResult.reason, 'ui.app.text.history_processes_load_failed')
      return
    }
    const currentEntry = currentResult?.value || currentHistoryProcessesPageEntry.value
    if (currentEntry?.snapshot) {
      applySnapshotMeta(currentEntry.snapshot)
    }
  } finally {
    if (manualRefreshPage.value === normalizedTargetPage) manualRefreshPage.value = null
  }
}

const handleRefreshClick = () => {
  loadRecords({ manualRefresh: true }).catch(() => {})
}

const handleRecordDemoTradesChange = async (event) => {
  if (recordDemoTradesSaving.value) return
  const nextEnabled = Boolean(event?.target?.checked)
  const previousEnabled = recordDemoTradesEnabled.value
  let deleteDemoRecords = false
  if (!nextEnabled && previousEnabled) {
    deleteDemoRecords = window.confirm(tGlobal('ui.app.text.history_processes_record_demo_trades_delete_confirm'))
  }
  recordDemoTradesEnabled.value = nextEnabled
  recordDemoTradesSaving.value = true
  try {
    const { data } = await api.post('/history-processes/settings', {
      record_demo_trades: nextEnabled,
      delete_demo_records: deleteDemoRecords,
    })
    recordDemoTradesEnabled.value = Boolean(data?.settings?.record_demo_trades)
    clearPageCache()
    await loadRecords({ targetPage: page.value, reset: true })
  } catch (error) {
    recordDemoTradesEnabled.value = previousEnabled
    addToast({
      title: tGlobal('ui.app.text.history_processes_record_demo_trades_save_failed_title'),
      message: getApiErrorMessage(error, 'ui.app.text.history_processes_record_demo_trades_save_failed'),
      type: 'error',
      duration: 1600,
      size: 'small',
      force: true,
    })
  } finally {
    recordDemoTradesSaving.value = false
  }
}

const changePage = (nextPage) => {
  page.value = nextPage
  loadRecords({ targetPage: nextPage, force: false }).catch(() => {})
}

const sortDirectionForClick = (columnKey) => {
  if (sortState.value?.key === columnKey) {
    return sortState.value.direction === 'asc' ? 'desc' : 'asc'
  }
  return DEFAULT_SORT_DIRECTION[columnKey] || 'asc'
}

const handleSortClick = async (columnKey) => {
  if (dragMoved) {
    dragMoved = false
    return
  }
  if (!SORTABLE_KEYS.has(columnKey) || sortLoading.value) return
  const nextDirection = sortDirectionForClick(columnKey)
  sortLoading.value = true
  try {
    const { data } = await api.post('/history-processes/sort', {
      key: columnKey,
      direction: nextDirection,
      page: page.value,
      page_size: resolvedHistoryProcessesPageSize.value,
    })
    const snapshot = data || {}
    const responsePage = Number(snapshot?.pagination?.page)
    if (Number.isFinite(responsePage) && responsePage > 0) {
      page.value = Math.trunc(responsePage)
    }
    clearPageCache()
    applySnapshotMeta(snapshot)
    setPageEntry(page.value, buildHistoryProcessesPageEntry(snapshot))
    void ensurePageWindow({ targetPage: page.value, force: false })
  } catch (error) {
    addToast({
      title: tGlobal('ui.app.text.history_processes_sort_failed_title'),
      message: getApiErrorMessage(error, 'ui.app.text.history_processes_sort_failed'),
      type: 'error',
      duration: 1600,
      size: 'small',
      force: true,
    })
  } finally {
    sortLoading.value = false
  }
}

const getSortTooltip = (columnKey) => {
  if (columnKey === 'identity') return t('ui.app.text.history_processes_sort_tooltip_identity')
  if (columnKey === 'direction') return t('ui.app.text.history_processes_sort_tooltip_direction')
  return t(`ui.app.text.history_processes_sort_tooltip_${columnKey}`)
}

const isSortActive = (columnKey) => sortState.value?.key === columnKey
const isSortDirectionActive = (columnKey, direction) =>
  isSortActive(columnKey) && sortState.value?.direction === direction

const reorderColumn = (sourceKey, targetKey, placement) => {
  if (!sourceKey || !targetKey || sourceKey === targetKey) return false
  const nextOrder = normalizeColumnOrder(columnOrder.value)
  const fromIndex = nextOrder.indexOf(sourceKey)
  if (fromIndex < 0) return false
  const [moved] = nextOrder.splice(fromIndex, 1)
  const targetIndex = nextOrder.indexOf(targetKey)
  if (targetIndex < 0) return false
  nextOrder.splice(placement === 'before' ? targetIndex : targetIndex + 1, 0, moved)
  columnOrder.value = nextOrder
  api.post('/history-processes/columns', { columns: nextOrder }).catch((error) => {
    addToast({
      title: tGlobal('ui.app.text.history_processes_columns_save_failed_title'),
      message: getApiErrorMessage(error, 'ui.app.text.history_processes_columns_save_failed'),
      type: 'error',
      duration: 1600,
      size: 'small',
      force: true,
    })
  })
  return true
}

const resolveColumnDropTarget = (clientX) => {
  const container = scrollRef.value
  if (!(container instanceof HTMLElement)) return null
  const cells = [...container.querySelectorAll('[data-history-column-key]')]
  for (const cell of cells) {
    const key = cell.dataset.historyColumnKey
    if (!key || key === draggingColumnKey.value) continue
    const rect = cell.getBoundingClientRect()
    if (clientX < rect.left || clientX > rect.right) continue
    return { key, placement: clientX < rect.left + rect.width / 2 ? 'before' : 'after' }
  }
  const fallback = cells.find((cell) => cell.dataset.historyColumnKey !== draggingColumnKey.value)
  if (!fallback) return null
  const containerRect = container.getBoundingClientRect()
  return {
    key: fallback.dataset.historyColumnKey,
    placement: clientX < containerRect.left ? 'before' : 'after',
  }
}

const updateDragTarget = (clientX) => {
  const match = resolveColumnDropTarget(clientX)
  if (!match) return false
  dragOverColumnKey.value = match.key
  dragOverPlacement.value = match.placement
  return true
}

const updateHorizontalAutoScroll = (clientX) => {
  const container = scrollRef.value
  if (!(container instanceof HTMLElement)) return
  const rect = container.getBoundingClientRect()
  const threshold = 52
  if (clientX < rect.left + threshold) container.scrollLeft -= 18
  else if (clientX > rect.right - threshold) container.scrollLeft += 18
}

const clearDragState = () => {
  draggingColumnKey.value = ''
  dragOverColumnKey.value = ''
  dragOverPlacement.value = 'after'
  window.removeEventListener('dragover', handleWindowDragOver)
  window.removeEventListener('drop', handleWindowDrop)
}

const handleColumnDragStart = (columnKey, event) => {
  draggingColumnKey.value = columnKey
  dragMoved = false
  if (event?.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.dropEffect = 'move'
    event.dataTransfer.setData('text/plain', columnKey)
  }
  window.addEventListener('dragover', handleWindowDragOver)
  window.addEventListener('drop', handleWindowDrop)
}

const handleColumnDragOver = (event) => {
  if (!draggingColumnKey.value) return
  dragMoved = true
  updateHorizontalAutoScroll(event.clientX)
  if (!updateDragTarget(event.clientX)) return
  event.preventDefault()
  if (event?.dataTransfer) event.dataTransfer.dropEffect = 'move'
}

const commitColumnDrop = (event) => {
  const sourceKey =
    draggingColumnKey.value || String(event?.dataTransfer?.getData('text/plain') || '').trim()
  if (!sourceKey) return false
  if (!dragOverColumnKey.value) updateDragTarget(Number(event?.clientX))
  if (!dragOverColumnKey.value) return false
  event?.preventDefault?.()
  reorderColumn(sourceKey, dragOverColumnKey.value, dragOverPlacement.value)
  return true
}

const handleColumnDrop = (event) => {
  commitColumnDrop(event)
  clearDragState()
}

function handleWindowDragOver(event) {
  handleColumnDragOver(event)
}

function handleWindowDrop(event) {
  commitColumnDrop(event)
  clearDragState()
}

const exchangeLogoStyle = (exchangeId) => getExchangeLogoMaskStyle(exchangeId, '--history-exchange-logo-mask')
const exchangeClass = (exchangeId) => {
  const normalizedExchangeId = String(exchangeId || '').trim().toLowerCase()
  return `is-${normalizedExchangeId === 'gateio' ? 'gate' : normalizedExchangeId || 'unknown'}`
}

const normalizeInstrumentText = (value) => String(value || '--').trim() || '--'

const isCompactInstrument = (value) => normalizeInstrumentText(value).length > INSTRUMENT_COMPACT_MAX_LENGTH

const compactInstrument = (value) => {
  const text = normalizeInstrumentText(value)
  if (!isCompactInstrument(text)) return text
  return `${text.slice(0, INSTRUMENT_COMPACT_EDGE_LENGTH)}...${text.slice(-INSTRUMENT_COMPACT_EDGE_LENGTH)}`
}

const formatNumber = (value, fallback = '') => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0) return fallback
  const fixed = numeric >= 100 ? numeric.toFixed(4) : numeric >= 1 ? numeric.toFixed(6) : numeric.toFixed(8)
  const text = formatPlainNumberText(fixed)
  return text.includes('.') ? text.replace(/0+$/, '').replace(/\.$/, '') : text
}

const formatAvgPrice = (record, fill) => {
  const price = Number(fill?.avg_price)
  if (!Number.isFinite(price) || price <= 0) return '--'
  if (record?.category === 'PredMkt') return `${formatNumber(price * 100, '--')}¢`
  return formatNumber(price, '--')
}

const formatFilledValue = (fill) => {
  const qty = Number(fill?.qty)
  const avgPrice = Number(fill?.avg_price)
  if (!Number.isFinite(qty) || !Number.isFinite(avgPrice) || qty <= 0 || avgPrice <= 0) return '--'
  return formatNumber(qty * avgPrice, '--')
}

const formatFee = (value) => {
  if (value === null || value === undefined || String(value).trim() === '') return '--'
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric < 0) return '--'
  if (numeric === 0) return '0'
  return formatNumber(numeric, '--')
}

const executionIdentityText = (value) => {
  const text = String(value || '').trim().toLowerCase()
  if (text === 'maker') return 'Maker'
  if (text === 'taker') return 'Taker'
  return '--'
}

const terminalStatusText = (value) => {
  const key = TERMINAL_STATUS_LABEL_KEYS[String(value || '').trim().toUpperCase()]
  return key ? t(key) : '--'
}

const terminalStatusClass = (value) => {
  const status = String(value || '').trim().toLowerCase()
  return {
    'history-processes__terminal-status--completed': status === 'completed',
    'history-processes__terminal-status--partial': status === 'partial',
    'history-processes__terminal-status--cancelled': status === 'cancelled',
    'history-processes__terminal-status--failed': status === 'failed',
  }
}

const textOrDash = (value) => {
  if (value === null || value === undefined) return '--'
  const text = String(value).trim()
  return text || '--'
}

const resolveTrayKindLabel = (trayKind) => {
  const key = TRAY_KIND_LABEL_KEYS[String(trayKind || '').trim().toLowerCase()]
  return key ? t(key) : '--'
}

const processSourceLines = (record) => {
  const source = record?.process_source && typeof record.process_source === 'object' ? record.process_source : {}
  const kind = String(source.kind || '').trim().toUpperCase()
  if (kind === PROCESS_SOURCE_KIND.plan) {
    return [t('ui.app.text.history_processes_source_plan')]
  }
  if (kind === PROCESS_SOURCE_KIND.independentTask) {
    return [t('ui.app.text.history_processes_source_independent_task')]
  }
  if (kind !== PROCESS_SOURCE_KIND.childTask) return ['--']
  return [
    t('ui.app.text.history_processes_source_child_task_param0_param1', {
      p0: textOrDash(source.slot),
      p1: textOrDash(source.tray),
    }),
    t('ui.app.text.history_processes_source_parent_plan_param0', {
      p0: textOrDash(source.parent_id),
    }),
    t('ui.app.text.history_processes_source_type_param0', {
      p0: resolveTrayKindLabel(source.tray_kind),
    }),
  ]
}

const directionParts = (value) => {
  const code = String(value || '').trim().toUpperCase()
  const definition = DIRECTION_DISPLAY_DEFS[code]
  if (!definition) return [{ key: 'operation', text: '--', tone: '' }]
  return definition.parts.map((part) => ({
    key: part.key,
    text: `${part.labelKey ? t(part.labelKey) : part.text || ''}${part.suffix || ''}`,
    tone: part.tone || '',
  }))
}

const directionPartClass = (part) => ({
  'history-processes__direction-part--buy': part?.tone === 'buy',
  'history-processes__direction-part--sell': part?.tone === 'sell',
  'history-processes__direction-part--yes': part?.tone === 'yes',
  'history-processes__direction-part--no': part?.tone === 'no',
})

const displayFills = (record) => {
  const fills = Array.isArray(record?.fills) ? record.fills : []
  if (fills.length > 0) return fills
  return [{ sequence: 1, direction: record?.direction || '--', qty: null, avg_price: null, execution_identity: '', estimated_fee: '' }]
}

const strangleFillRoleLabels = {
  ACCIDENTAL_OPEN: 'strategy.strategy_strangle.oco.accidental_open',
  EMERGENCY_CLOSE: 'strategy.strategy_strangle.oco.emergency_close',
}

const cellText = (record, columnKey) => {
  if (columnKey === 'category') return record?.category || '--'
  if (columnKey === 'terminal_status') return terminalStatusText(record?.status)
  if (columnKey === 'task_type') return record?.task_type || '--'
  if (columnKey === 'account') return record?.account || '--'
  if (columnKey === 'record_time') return formatDateTimeInAppTimeZone(record?.record_time, { includeSeconds: true })
  return '--'
}

const copyInstrument = async (record) => {
  const text = String(record?.instrument || '--').trim() || '--'
  try {
    await navigator.clipboard.writeText(text)
    addToast({
      title: tGlobal('ui.app.text.history_processes_copy_success_title'),
      message: text,
      type: 'success',
      duration: 1200,
      size: 'small',
      force: true,
    })
  } catch {
    window.prompt(tGlobal('ui.app.text.history_processes_copy_fallback_prompt'), text)
  }
}

onMounted(() => {
  return loadRecords().catch(() => {})
})

onActivated(() => {
  return loadRecords({ silent: true }).catch(() => {})
})

onUnmounted(() => {
  clearDragState()
  clearInterval(deleteTimer)
})

onDeactivated(closeDeleteDialog)

watch(resolvedHistoryProcessesPageSize, () => {
  page.value = 1
  loadRecords({ targetPage: 1, reset: true }).catch(() => {})
})
</script>

<template>
  <section class="trade-panel history-processes">
    <div class="history-processes__header">
      <div class="history-processes__summary">{{ paginationSummary }}</div>
      <div class="history-processes__header-controls">
        <label class="history-processes__demo-toggle" :class="{ 'is-saving': recordDemoTradesSaving }">
          <input
            type="checkbox"
            :checked="recordDemoTradesEnabled"
            :disabled="recordDemoTradesSaving"
            @change="handleRecordDemoTradesChange"
          />
          <span>{{ $t('ui.app.text.history_processes_record_demo_trades_label') }}</span>
        </label>
        <InfoIcon class="history-processes__demo-toggle-info" width="320px" align="right">
          <div class="tt-desc premium-setting-tooltip-text history-processes__demo-toggle-tooltip">
            <span>{{ recordDemoTradesTooltipStatus }}</span>
            <span>{{ recordDemoTradesTooltipDescription }}</span>
          </div>
        </InfoIcon>
        <button type="button" class="history-processes__refresh-btn" :disabled="loading" @click="handleRefreshClick">
          {{ $t('ui.app.text.history_processes_refresh') }}
        </button>
        <TrashButton
          :title="$t('ui.app.text.history_processes_delete_all')"
          :aria-label="$t('ui.app.text.history_processes_delete_all')"
          :disabled="deleting || !totalRecords"
          @click="openDeleteDialog()"
        />
      </div>
    </div>

    <div v-if="errorText" class="history-processes__feedback history-processes__feedback--error">
      {{ errorText }}
    </div>

    <div
      ref="scrollRef"
      class="history-processes__scroll"
      :class="{ 'is-dragging-column': draggingColumnKey }"
      @dragover="handleColumnDragOver"
      @drop="handleColumnDrop"
    >
      <div class="history-processes__table" :style="{ gridTemplateColumns }">
        <div
          v-for="column in orderedColumns"
          :key="column.key"
          class="history-processes__head-cell"
          :class="{
            'is-sort-active': isSortActive(column.key),
            'is-drag-source': draggingColumnKey === column.key,
            'has-drop-before': dragOverColumnKey === column.key && dragOverPlacement === 'before',
            'has-drop-after': dragOverColumnKey === column.key && dragOverPlacement === 'after',
          }"
          :data-history-column-key="column.key"
        >
          <FloatingTooltip
            v-if="column.key === 'estimated_fee'"
            placement="bottom"
            align="start"
            tooltip-class="history-processes-head-floating-tooltip"
          >
            <span class="history-processes__head-label">{{ $t(column.labelKey) }}</span>
            <template #content>
              <span class="tt-desc">{{ $t('ui.app.text.history_processes_estimated_fee_tooltip') }}</span>
            </template>
          </FloatingTooltip>
          <span v-else class="history-processes__head-label">{{ $t(column.labelKey) }}</span>
          <button
            type="button"
            class="history-processes__head-combo"
            :class="{ 'is-active': isSortActive(column.key) }"
            :title="column.key === 'estimated_fee' ? undefined : getSortTooltip(column.key)"
            :disabled="sortLoading"
            draggable="true"
            @click.stop="handleSortClick(column.key)"
            @dragstart="handleColumnDragStart(column.key, $event)"
            @dragend="clearDragState"
          >
            <span class="history-processes__sort-stack">
              <span class="history-processes__sort-triangle history-processes__sort-triangle--up" :class="{ 'is-active': isSortDirectionActive(column.key, 'asc') }"></span>
              <span class="history-processes__sort-triangle history-processes__sort-triangle--down" :class="{ 'is-active': isSortDirectionActive(column.key, 'desc') }"></span>
            </span>
            <span class="history-processes__drag-half">
              <span></span>
              <span></span>
              <span></span>
            </span>
          </button>
        </div>

        <div class="history-processes__head-cell" aria-hidden="true"></div>
        <template v-if="records.length">
          <template v-for="record in records" :key="record.id">
            <div
              v-for="column in orderedColumns"
              :key="`${record.id}:${column.key}`"
              class="history-processes__cell"
              :class="`history-processes__cell--${column.key}`"
            >
              <div v-if="column.key === 'identity'" class="history-processes__identity">
                <span
                  class="history-processes__exchange-logo"
                  :class="exchangeClass(record.exchange)"
                  :style="exchangeLogoStyle(record.exchange)"
                ></span>
                <span class="history-processes__task-id">{{ record.source_task_id || '--' }}</span>
              </div>

              <template v-else-if="column.key === 'instrument'">
                <div v-if="displayFills(record).some(fill => fill.instrument)" class="history-processes__fill-stack">
                  <span v-for="fill in displayFills(record)" :key="fill.sequence" class="history-processes__instrument-text" :title="fill.instrument">{{ fill.instrument }}</span>
                </div>
                <button
                  v-else-if="isCompactInstrument(record.instrument)"
                  type="button"
                  class="history-processes__instrument-btn"
                  :title="record.instrument || '--'"
                  @click="copyInstrument(record)"
                >
                  {{ compactInstrument(record.instrument) }}
                </button>
                <span v-else class="history-processes__instrument-text">
                  {{ compactInstrument(record.instrument) }}
                </span>
              </template>

              <div v-else-if="column.key === 'direction'" class="history-processes__fill-stack">
                <span v-for="fill in displayFills(record)" :key="fill.sequence" class="history-processes__direction-line">
                  <span v-if="strangleFillRoleLabels[fill.fill_role]" class="history-processes__fill-role">
                    {{ $t(strangleFillRoleLabels[fill.fill_role]) }}
                  </span>
                  <span
                    v-for="part in directionParts(fill.direction)"
                    :key="`${fill.sequence}:${part.key}`"
                    class="history-processes__direction-part"
                    :class="directionPartClass(part)"
                  >
                    {{ part.text }}
                  </span>
                </span>
              </div>
              <div v-else-if="column.key === 'filled_qty'" class="history-processes__fill-stack">
                <span v-for="fill in displayFills(record)" :key="fill.sequence">{{ formatNumber(fill.qty, '--') || '--' }}</span>
              </div>
              <div v-else-if="column.key === 'avg_price'" class="history-processes__fill-stack">
                <span v-for="fill in displayFills(record)" :key="fill.sequence">{{ formatAvgPrice(record, fill) || '--' }}</span>
              </div>
              <div v-else-if="column.key === 'filled_value'" class="history-processes__fill-stack">
                <span v-for="fill in displayFills(record)" :key="fill.sequence">{{ formatFilledValue(fill) || '--' }}</span>
              </div>
              <div v-else-if="column.key === 'execution_identity'" class="history-processes__fill-stack">
                <span
                  v-for="fill in displayFills(record)"
                  :key="fill.sequence"
                  class="history-processes__execution-identity"
                >
                  {{ executionIdentityText(fill.execution_identity) }}
                </span>
              </div>
              <div v-else-if="column.key === 'estimated_fee'" class="history-processes__fill-stack">
                <span v-for="fill in displayFills(record)" :key="fill.sequence">{{ formatFee(fill.estimated_fee) }}</span>
              </div>
              <span
                v-else-if="column.key === 'terminal_status'"
                class="history-processes__terminal-status"
                :class="terminalStatusClass(record.status)"
              >
                {{ terminalStatusText(record.status) }}
              </span>
              <div v-else-if="column.key === 'process_source'" class="history-processes__source">
                <span v-for="line in processSourceLines(record)" :key="line">{{ line }}</span>
              </div>
              <span v-else>{{ cellText(record, column.key) }}</span>
            </div>
            <div class="history-processes__cell">
              <TrashButton
                :title="$t('ui.app.text.history_processes_delete_one')"
                :aria-label="$t('ui.app.text.history_processes_delete_one')"
                :disabled="deleting"
                @click="openDeleteDialog(record)"
              />
            </div>
          </template>
        </template>

        <div
          v-else
          class="history-processes__empty"
          :style="{ gridColumn: `1 / span ${orderedColumns.length + 1}` }"
        >
          {{ loading ? $t('ui.app.text.history_processes_loading') : $t('ui.app.text.history_processes_empty') }}
        </div>
      </div>
    </div>

    <AccountPagination v-model="page" :total-pages="totalPages" @update:modelValue="changePage" />
    <Teleport to="body">
      <BasePlanSettings
        v-if="deleteDialog"
        class="history-delete-modal"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="history-delete-title"
        :aria-describedby="deleteDialogMessage ? 'history-delete-message' : undefined"
        @close="closeDeleteDialog"
        @keydown="handleDeleteDialogKeydown"
        @click.self="closeDeleteDialog"
      >
        <template #title>
          <h3 id="history-delete-title">{{ $t('ui.app.text.history_processes_delete_title') }}</h3>
        </template>
        <template #actions>
          <button ref="deleteCancelButton" type="button" class="modal-action-btn cancel" :disabled="deleting" @click="closeDeleteDialog">{{ $t('ui.app.text.history_processes_delete_cancel') }}</button>
        </template>
        <div class="history-delete-body simple-scrollbar">
          <p v-if="deleteDialogMessage" id="history-delete-message">{{ deleteDialogMessage }}</p>
          <template v-if="!deleteDialog.record && deleteDialog.stage === 'first'">
            <HistoryProcessesDeleteFilter
              v-if="deleteDialog.options"
              v-model="deleteDialog.criteria"
              :options="deleteDialog.options"
              :option-label="deletionOptionLabel"
            />
            <p v-else>{{ $t(deleteDialog.optionsError ? 'ui.app.text.history_processes_delete_options_failed' : 'ui.app.text.history_processes_loading') }}</p>
          </template>
          <p v-if="deletionSummary">{{ deletionSummary }}</p>
        </div>
        <SettingsSaveFooter
          :text="deleteCountdown > 0 ? $t('ui.app.text.history_processes_delete_wait', { p0: deleteCountdown }) : $t('ui.app.text.history_processes_delete_confirm')"
          :disabled="deleting || deleteCountdown > 0 || (!deleteDialog.record && deleteDialog.stage === 'first' && !deleteDialog.criteria)"
          @save="confirmDelete"
        />
      </BasePlanSettings>
    </Teleport>
  </section>
</template>

<style scoped>
.history-delete-modal :deep(.modal-content) {
  max-width: calc(100vw - 24px);
  max-height: calc(100vh - 24px);
}
.history-delete-modal :deep(.modal-body) { min-height: 0; }
.history-delete-body {
  max-height: calc(100vh - 160px);
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: 12px;
  color: var(--text-secondary);
}
.history-delete-body p { margin: 0; white-space: pre-line; overflow-wrap: anywhere; line-height: 1.6; }
:global(body .floating-tooltip.history-processes-head-floating-tooltip) {
  width: max-content;
  max-width: min(280px, calc(100vw - 16px));
  padding: 6px 8px;
  border-radius: 5px;
  background-color: var(--bg-segment);
  border-color: var(--border-color);
  color: var(--text-primary);
  font-size: 11px;
  font-weight: 400;
  line-height: 1.35;
}

:global(body .floating-tooltip.history-processes-head-floating-tooltip .tt-desc) {
  color: inherit;
  font-size: inherit;
}

.history-processes {
  --history-data-text-color: var(--text-primary);
  --history-head-text-color: var(--text-tertiary);
  --history-direction-buy-color: #37c783;
  --history-direction-sell-color: #ff6673;
  --history-direction-yes-color: #5aa8ff;
  --history-direction-no-color: #f59e42;
  --history-terminal-completed-color: #60a5fa;
  --history-terminal-partial-color: #c084fc;
  --history-terminal-cancelled-color: #fbbf24;
  --history-terminal-failed-color: #f87171;
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
  padding-top: 11px;
  padding-left: 12px;
  padding-right: 12px;
}

:global([data-theme='light']) .history-processes {
  --history-direction-buy-color: #064e3b;
  --history-direction-sell-color: #991b1b;
  --history-direction-yes-color: #0b3a7d;
  --history-direction-no-color: #78350f;
  --history-terminal-completed-color: #0b3a7d;
  --history-terminal-partial-color: #4c1d95;
  --history-terminal-cancelled-color: #78350f;
  --history-terminal-failed-color: #7f1d1d;
}

.history-processes__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 24px;
}

.history-processes__summary {
  font-size: 12px;
  color: var(--text-tertiary);
}

.history-processes__header-controls {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex: 0 0 auto;
}

.history-processes__demo-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
  transform: translateY(2px);
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1;
  min-height: 24px;
  white-space: nowrap;
  cursor: pointer;
}

.history-processes__demo-toggle span {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
}

.history-processes__demo-toggle input {
  flex: 0 0 auto;
  margin: 0;
  width: 13px;
  height: 13px;
  accent-color: var(--accent-gold);
}

.history-processes__demo-toggle input:disabled {
  cursor: not-allowed;
}

.history-processes__demo-toggle.is-saving {
  opacity: 0.7;
  cursor: not-allowed;
}

.history-processes__demo-toggle-info {
  display: inline-flex;
  align-items: center;
}

.history-processes__demo-toggle-tooltip {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.history-processes__refresh-btn {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  min-height: 24px;
  padding: 3px 8px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  font-family: inherit;
  line-height: 1;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    color 0.2s ease,
    background-color 0.2s ease;
}

.history-processes__refresh-btn:hover:not(:disabled) {
  color: var(--accent-gold);
  border-color: var(--accent-gold);
}

.history-processes__refresh-btn:disabled {
  opacity: 0.55;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

.history-processes__feedback {
  font-size: 12px;
  line-height: 1.45;
}

.history-processes__feedback--error {
  color: var(--danger-color, #ef4444);
}

.history-processes__scroll {
  overflow-x: auto;
  overflow-y: hidden;
  padding-bottom: 4px;
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.history-processes__scroll::-webkit-scrollbar {
  height: 4px;
}

.history-processes__scroll::-webkit-scrollbar-track {
  background: transparent;
}

.history-processes__scroll::-webkit-scrollbar-thumb {
  background-color: var(--text-tertiary);
  border-radius: 4px;
}

.history-processes__scroll::-webkit-scrollbar-thumb:hover {
  background-color: var(--text-secondary);
}

.history-processes__table {
  display: grid;
  width: max-content;
  min-width: 100%;
  align-items: start;
}

.history-processes__head-cell,
.history-processes__cell {
  position: relative;
  min-height: 36px;
  padding: 8px 10px;
  font-size: 12px;
  line-height: 1.35;
  color: var(--history-data-text-color);
  background: transparent;
  align-self: stretch;
}

.history-processes__head-cell {
  display: flex;
  align-items: center;
  gap: 4px;
  min-height: 34px;
  font-size: 11px;
  font-weight: 700;
  color: var(--history-head-text-color);
}

.history-processes__head-combo {
  --history-processes-combo-glyph-width: 4.5px;
  --history-processes-combo-glyph-height: 10px;
  --history-processes-combo-drag-height: 8.5px;
  --history-processes-combo-line-thickness: 1.5px;

  display: inline-grid;
  grid-template-columns: 6.5px 6.5px;
  place-items: center;
  place-content: center;
  gap: 0.625px;
  width: 15px;
  height: 15px;
  padding: 0;
  border: none;
  border-radius: 3px;
  background: transparent;
  color: var(--text-tertiary);
  opacity: 0;
  cursor: grab;
}

.history-processes__head-cell:hover .history-processes__head-combo,
.history-processes__head-combo.is-active {
  opacity: 1;
}

.history-processes__sort-stack {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: space-between;
  width: var(--history-processes-combo-glyph-width);
  height: var(--history-processes-combo-glyph-height);
  gap: 0;
}

.history-processes__sort-triangle {
  width: 0;
  height: 0;
  border-left: calc(var(--history-processes-combo-glyph-width) / 2) solid transparent;
  border-right: calc(var(--history-processes-combo-glyph-width) / 2) solid transparent;
}

.history-processes__sort-triangle--up {
  border-bottom: 4px solid currentColor;
}

.history-processes__sort-triangle--down {
  border-top: 4px solid currentColor;
}

.history-processes__sort-triangle.is-active {
  color: var(--accent-gold);
}

.history-processes__drag-half {
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  justify-content: space-between;
  width: var(--history-processes-combo-glyph-width);
  height: var(--history-processes-combo-drag-height);
  gap: 0;
}

.history-processes__drag-half span {
  flex: 0 0 var(--history-processes-combo-line-thickness);
  width: var(--history-processes-combo-glyph-width);
  height: var(--history-processes-combo-line-thickness);
  min-height: var(--history-processes-combo-line-thickness);
  border-radius: var(--history-processes-combo-line-thickness);
  background: currentColor;
}

.history-processes__head-cell.has-drop-before::before,
.history-processes__head-cell.has-drop-after::after {
  content: '';
  position: absolute;
  top: 4px;
  bottom: 4px;
  width: 2px;
  border-radius: 2px;
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
}

.history-processes__head-cell.has-drop-before::before {
  left: 0;
}

.history-processes__head-cell.has-drop-after::after {
  right: 0;
}

.history-processes__cell {
  align-items: flex-start;
  word-break: break-word;
}

.history-processes__identity {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.history-processes__exchange-logo {
  width: 18px;
  height: 18px;
  flex: 0 0 auto;
  opacity: 0.96;
  background:
    linear-gradient(
      135deg,
      rgba(255, 255, 255, 0.96) 0%,
      rgba(214, 220, 228, 0.94) 24%,
      rgba(168, 176, 187, 0.9) 52%,
      rgba(116, 124, 136, 0.86) 76%,
      rgba(228, 233, 240, 0.9) 100%
    );
  -webkit-mask-image: var(--history-exchange-logo-mask);
  mask-image: var(--history-exchange-logo-mask);
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
  -webkit-mask-size: var(--history-logo-mask-size, contain);
  mask-size: var(--history-logo-mask-size, contain);
  filter:
    drop-shadow(0 0 0.55px rgba(255, 255, 255, 0.55))
    drop-shadow(0 1px 1px rgba(0, 0, 0, 0.5));
}

.history-processes__exchange-logo:not([style*='--history-exchange-logo-mask']) {
  display: none;
}

.history-processes__exchange-logo.is-binance {
  --history-logo-mask-size: 77% auto;
}

.history-processes__exchange-logo.is-bybit {
  width: 20px;
  --history-logo-mask-size: 100% auto;
}

.history-processes__exchange-logo.is-bitget {
  width: 19px;
  --history-logo-mask-size: 93% auto;
}

.history-processes__exchange-logo.is-okx {
  width: 20px;
  --history-logo-mask-size: 92% auto;
}

.history-processes__exchange-logo.is-gate {
  --history-logo-mask-size: 73% auto;
}

.history-processes__exchange-logo.is-hyperliquid {
  --history-logo-mask-size: 80% auto;
}

.history-processes__exchange-logo.is-polymarket {
  width: 21px;
  --history-logo-mask-size: 104% auto;
}

.history-processes__task-id {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  color: var(--history-data-text-color);
}

.history-processes__instrument-text,
.history-processes__instrument-btn {
  display: inline-block;
  max-width: 100%;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: clip;
  color: var(--history-data-text-color);
  font-size: 12px;
  line-height: 1.35;
  text-align: left;
  vertical-align: top;
}

.history-processes__instrument-btn {
  padding: 0;
  border: none;
  background: transparent;
  cursor: copy;
  transition: transform 0.12s ease;
}

.history-processes__instrument-btn:active {
  transform: translateY(1px) scale(0.985);
}

.history-processes__fill-stack {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  min-height: 16px;
}

.history-processes__fill-stack > span {
  min-height: 16px;
  color: var(--history-data-text-color);
}

.history-processes__direction-line {
  white-space: nowrap;
}

.history-processes__fill-role {
  margin-inline-end: 5px;
}

.history-processes__execution-identity {
  font-weight: 400;
}

.history-processes__terminal-status {
  font-weight: 700;
  color: var(--history-data-text-color);
}

.history-processes__terminal-status--completed {
  color: var(--history-terminal-completed-color);
}

.history-processes__terminal-status--partial {
  color: var(--history-terminal-partial-color);
}

.history-processes__terminal-status--cancelled {
  color: var(--history-terminal-cancelled-color);
}

.history-processes__terminal-status--failed {
  color: var(--history-terminal-failed-color);
}

.history-processes__source {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  color: var(--history-data-text-color);
}

.history-processes__direction-part {
  color: var(--history-data-text-color);
}

.history-processes__direction-part--buy {
  color: var(--history-direction-buy-color);
}

.history-processes__direction-part--sell {
  color: var(--history-direction-sell-color);
}

.history-processes__direction-part--yes {
  color: var(--history-direction-yes-color);
}

.history-processes__direction-part--no {
  color: var(--history-direction-no-color);
}

.history-processes__empty {
  position: sticky;
  left: 0;
  justify-self: start;
  padding: 18px 12px;
  color: var(--text-tertiary);
  font-size: 13px;
  text-align: left;
}

@media (max-width: 720px) {
  .history-processes__header {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>
