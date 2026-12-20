import { computed, ref } from 'vue'

export const PROFIT_LOSS_RECORDS_PAGE_SIZE_DEFAULT = 20
export const HISTORY_PROCESSES_PAGE_SIZE_DEFAULT = 50
export const BAYES_TOTAL_SAMPLES_PAGE_SIZE_DEFAULT = 50
export const NOTIFICATION_CENTER_PAGE_SIZE_DEFAULT = 10

const PROFIT_LOSS_RECORDS_PAGE_SIZE_STORAGE_KEY = 'trade_profit_loss_records_page_size'
const HISTORY_PROCESSES_PAGE_SIZE_STORAGE_KEY = 'trade_history_processes_page_size'
const BAYES_TOTAL_SAMPLES_PAGE_SIZE_STORAGE_KEY = 'trade_bayes_total_samples_page_size'
const NOTIFICATION_CENTER_PAGE_SIZE_STORAGE_KEY = 'trade_notification_center_page_size'

export const normalizePaginationSizeInput = (value) => {
  const digits = String(value ?? '').replace(/[^\d]/g, '')
  if (!digits) return ''

  const parsed = Number.parseInt(digits, 10)
  return Number.isFinite(parsed) && parsed > 0 ? String(parsed) : ''
}

const normalizeCommittedPaginationSizeInput = (value) => {
  const parsed = Number.parseInt(String(value ?? '').trim(), 10)
  return Number.isFinite(parsed) && parsed > 0 ? String(parsed) : ''
}

const readStoredPaginationSizeInput = (storageKey) => {
  if (typeof localStorage === 'undefined') return ''

  try {
    return normalizePaginationSizeInput(localStorage.getItem(storageKey) || '')
  } catch {
    return ''
  }
}

const persistPaginationSizeInput = (storageKey, value) => {
  if (typeof localStorage === 'undefined') return

  try {
    if (!value) {
      localStorage.removeItem(storageKey)
      return
    }
    localStorage.setItem(storageKey, value)
  } catch {
    // ignore
  }
}

const resolvePaginationSizeValue = (value, fallbackValue) => {
  const parsed = Number.parseInt(String(value ?? '').trim(), 10)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallbackValue
}

const profitLossRecordsPageSizeInput = ref(
  readStoredPaginationSizeInput(PROFIT_LOSS_RECORDS_PAGE_SIZE_STORAGE_KEY),
)
const historyProcessesPageSizeInput = ref(
  readStoredPaginationSizeInput(HISTORY_PROCESSES_PAGE_SIZE_STORAGE_KEY),
)
const bayesTotalSamplesPageSizeInput = ref(
  readStoredPaginationSizeInput(BAYES_TOTAL_SAMPLES_PAGE_SIZE_STORAGE_KEY),
)
const notificationCenterPageSizeInput = ref(
  readStoredPaginationSizeInput(NOTIFICATION_CENTER_PAGE_SIZE_STORAGE_KEY),
)

const setProfitLossRecordsPageSizeInput = (value) => {
  const normalizedValue = normalizePaginationSizeInput(value)
  profitLossRecordsPageSizeInput.value = normalizedValue
  persistPaginationSizeInput(PROFIT_LOSS_RECORDS_PAGE_SIZE_STORAGE_KEY, normalizedValue)
}

const setHistoryProcessesPageSizeInput = (value) => {
  const normalizedValue = normalizePaginationSizeInput(value)
  historyProcessesPageSizeInput.value = normalizedValue
  persistPaginationSizeInput(HISTORY_PROCESSES_PAGE_SIZE_STORAGE_KEY, normalizedValue)
}

const setBayesTotalSamplesPageSizeInput = (value) => {
  const normalizedValue = normalizePaginationSizeInput(value)
  bayesTotalSamplesPageSizeInput.value = normalizedValue
  persistPaginationSizeInput(BAYES_TOTAL_SAMPLES_PAGE_SIZE_STORAGE_KEY, normalizedValue)
}

const commitProfitLossRecordsPageSizeInput = () => {
  const normalizedValue = normalizeCommittedPaginationSizeInput(profitLossRecordsPageSizeInput.value)
  profitLossRecordsPageSizeInput.value = normalizedValue
  persistPaginationSizeInput(PROFIT_LOSS_RECORDS_PAGE_SIZE_STORAGE_KEY, normalizedValue)
}

const commitHistoryProcessesPageSizeInput = () => {
  const normalizedValue = normalizeCommittedPaginationSizeInput(historyProcessesPageSizeInput.value)
  historyProcessesPageSizeInput.value = normalizedValue
  persistPaginationSizeInput(HISTORY_PROCESSES_PAGE_SIZE_STORAGE_KEY, normalizedValue)
}

const commitBayesTotalSamplesPageSizeInput = () => {
  const normalizedValue = normalizeCommittedPaginationSizeInput(bayesTotalSamplesPageSizeInput.value)
  bayesTotalSamplesPageSizeInput.value = normalizedValue
  persistPaginationSizeInput(BAYES_TOTAL_SAMPLES_PAGE_SIZE_STORAGE_KEY, normalizedValue)
}

const setNotificationCenterPageSizeInput = (value) => {
  const normalizedValue = normalizePaginationSizeInput(value)
  notificationCenterPageSizeInput.value = normalizedValue
  persistPaginationSizeInput(NOTIFICATION_CENTER_PAGE_SIZE_STORAGE_KEY, normalizedValue)
}

const commitNotificationCenterPageSizeInput = () => {
  const normalizedValue = normalizeCommittedPaginationSizeInput(notificationCenterPageSizeInput.value)
  notificationCenterPageSizeInput.value = normalizedValue
  persistPaginationSizeInput(NOTIFICATION_CENTER_PAGE_SIZE_STORAGE_KEY, normalizedValue)
}

export function useAccountRecordPaginationPreferences() {
  const resolvedProfitLossRecordsPageSize = computed(() =>
    resolvePaginationSizeValue(
      profitLossRecordsPageSizeInput.value,
      PROFIT_LOSS_RECORDS_PAGE_SIZE_DEFAULT,
    ),
  )

  const resolvedHistoryProcessesPageSize = computed(() =>
    resolvePaginationSizeValue(
      historyProcessesPageSizeInput.value,
      HISTORY_PROCESSES_PAGE_SIZE_DEFAULT,
    ),
  )

  const resolvedBayesTotalSamplesPageSize = computed(() =>
    resolvePaginationSizeValue(
      bayesTotalSamplesPageSizeInput.value,
      BAYES_TOTAL_SAMPLES_PAGE_SIZE_DEFAULT,
    ),
  )

  const resolvedNotificationCenterPageSize = computed(() =>
    resolvePaginationSizeValue(
      notificationCenterPageSizeInput.value,
      NOTIFICATION_CENTER_PAGE_SIZE_DEFAULT,
    ),
  )

  return {
    profitLossRecordsPageSizeInput,
    historyProcessesPageSizeInput,
    bayesTotalSamplesPageSizeInput,
    notificationCenterPageSizeInput,
    resolvedProfitLossRecordsPageSize,
    resolvedHistoryProcessesPageSize,
    resolvedBayesTotalSamplesPageSize,
    resolvedNotificationCenterPageSize,
    setProfitLossRecordsPageSizeInput,
    setHistoryProcessesPageSizeInput,
    setBayesTotalSamplesPageSizeInput,
    setNotificationCenterPageSizeInput,
    commitProfitLossRecordsPageSizeInput,
    commitHistoryProcessesPageSizeInput,
    commitBayesTotalSamplesPageSizeInput,
    commitNotificationCenterPageSizeInput,
  }
}

export { normalizePaginationSizeInput as normalizeAccountRecordPaginationSizeInput }
