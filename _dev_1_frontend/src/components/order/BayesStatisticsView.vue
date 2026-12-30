<script setup>
import { computed, h, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { useI18n } from 'vue-i18n'
import AccountPagination from '@/components/account/AccountPagination.vue'
import { useAdjacentPageCache } from '@/composables/account/useAdjacentPageCache'
import AppContextMenu from '@/components/shared/AppContextMenu.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import {
  BAYES_TOTAL_SAMPLES_PAGE_SIZE_DEFAULT,
  useAccountRecordPaginationPreferences,
} from '@/composables/user/useAccountRecordPaginationPreferences'
import { getNextQuoteCurrencyForExchange } from '@/composables/market/exchangeQuoteRules'
import { getAppScrollViewport } from '@/utils/appScrollViewport'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'
import { formatPlainNumberText } from '@/utils/plainNumberText'

const BAYES_STATISTICS_LEAVE_REQUEST_EVENT = 'trade-bayes-statistics-leave-request'

const MARKET_TYPE_FUTURES = 'FUTURES'
const MARKET_TYPE_SPOT = 'SPOT'
const MARKET_TYPE_PM = 'PM'
const CLOSE_LOOP_LONG = 'LONG'
const CLOSE_LOOP_SHORT = 'SHORT'
const CLOSE_LOOP_BUY_SELL = 'BUY_SELL'
const SELECTED_MODEL_STORAGE_KEY = 'trade_bayes_statistics_selected_model_id'

const MARKET_TYPE_OPTIONS = Object.freeze([
  { value: MARKET_TYPE_FUTURES, labelKey: 'ui.app.text.bayes_market_type_futures' },
  { value: MARKET_TYPE_SPOT, labelKey: 'ui.app.text.bayes_market_type_spot' },
  { value: MARKET_TYPE_PM, labelKey: 'ui.app.text.bayes_market_type_pm' },
])

const FUTURES_CLOSE_LOOP_OPTIONS = Object.freeze([
  { value: CLOSE_LOOP_SHORT, labelKey: 'ui.app.text.bayes_close_loop_short' },
  { value: CLOSE_LOOP_LONG, labelKey: 'ui.app.text.bayes_close_loop_long' },
])

const PM_CLOSE_LOOP_OPTIONS = Object.freeze([
  { value: CLOSE_LOOP_BUY_SELL, labelKey: 'ui.app.text.bayes_close_loop_buy_sell' },
])

const makeBayesStrokeIconAttrs = (strokeWidth = '2.4') => ({
  xmlns: 'http://www.w3.org/2000/svg',
  width: '12',
  height: '12',
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  'stroke-width': strokeWidth,
  'stroke-linecap': 'round',
  'stroke-linejoin': 'round',
})

const BayesIconPlus = {
  name: 'BayesIconPlus',
  setup() {
    return () =>
      h('svg', { viewBox: '0 0 24 24', fill: 'none', 'aria-hidden': 'true' }, [
        h('path', {
          d: 'M3 12H21M12 3V21M21 12C21 16.9706 16.9706 21 12 21C7.02944 21 3 16.9706 3 12C3 7.02944 7.02944 3 12 3C16.9706 3 21 7.02944 21 12Z',
          stroke: 'currentColor',
          'stroke-width': '2',
        }),
      ])
  },
}

const BayesIconClose = {
  name: 'BayesIconClose',
  setup() {
    return () =>
      h('svg', makeBayesStrokeIconAttrs(), [
        h('line', { x1: '6', y1: '6', x2: '18', y2: '18' }),
        h('line', { x1: '18', y1: '6', x2: '6', y2: '18' }),
      ])
  },
}

const BayesIconJump = {
  name: 'BayesIconJump',
  setup() {
    return () =>
      h('svg', { viewBox: '0 0 24 24', fill: 'none', 'aria-hidden': 'true' }, [
        h('path', {
          d: 'M10.0002 5H8.2002C7.08009 5 6.51962 5 6.0918 5.21799C5.71547 5.40973 5.40973 5.71547 5.21799 6.0918C5 6.51962 5 7.08009 5 8.2002V15.8002C5 16.9203 5 17.4801 5.21799 17.9079C5.40973 18.2842 5.71547 18.5905 6.0918 18.7822C6.5192 19 7.07899 19 8.19691 19H15.8031C16.921 19 17.48 19 17.9074 18.7822C18.2837 18.5905 18.5905 18.2839 18.7822 17.9076C19 17.4802 19 16.921 19 15.8031V14M20 9V4M20 4H15M20 4L13 11',
          stroke: 'currentColor',
          'stroke-width': '2',
          'stroke-linecap': 'round',
          'stroke-linejoin': 'round',
        }),
      ])
  },
}

const BayesIconRemoveCircle = {
  name: 'BayesIconRemoveCircle',
  setup() {
    return () =>
      h('svg', { viewBox: '0 0 24 24', fill: 'none', 'aria-hidden': 'true' }, [
        h('path', {
          d: 'M5.5 5.5L18.5 18.5M21 12C21 16.9706 16.9706 21 12 21C7.02944 21 3 16.9706 3 12C3 7.02944 7.02944 3 12 3C16.9706 3 21 7.02944 21 12Z',
          stroke: 'currentColor',
          'stroke-width': '2',
        }),
      ])
  },
}

const { t } = useI18n()
const { resolvedBayesTotalSamplesPageSize } = useAccountRecordPaginationPreferences()

const models = ref([])
const samples = ref([])
const page = ref(1)
const totalPages = ref(0)
const totalRecords = ref(0)
const loading = ref(false)
const saving = ref(false)
const errorText = ref('')
const selectedModelId = ref(readStoredSelectedModelId())

const editMode = ref('')
const editDraft = ref(createEmptyDraft())
const editBaseline = ref('')

const draggingModelId = ref('')
const modelChipsRef = ref(null)
const modelDropPreview = ref({ index: -1, lineStartIndex: -1 })
const modelContextMenu = ref({ visible: false, x: 0, y: 0, modelId: '' })
const highlightedPoolSampleId = ref('')
let highlightedPoolSampleTimerId = null
let samplePageRequest = 0

const { clearPageCache, loadPageWindow, setPageEntry } = useAdjacentPageCache({
  page,
  totalPages: computed(() => totalPages.value || page.value),
  fetchPage: async (targetPage) => {
    const { data } = await api.get('/bayes-statistics', {
      params: { page: targetPage, page_size: resolvedBayesTotalSamplesPageSize.value },
    })
    return data
  },
})

const selectedModel = computed(
  () => models.value.find((model) => String(model?.id || '') === selectedModelId.value) || null,
)

const contextMenuModel = computed(
  () => models.value.find((model) => String(model?.id || '') === modelContextMenu.value.modelId) || null,
)

const isEditing = computed(() => Boolean(editMode.value))
const editTitleKey = computed(() =>
  editMode.value === 'create'
    ? 'ui.app.text.bayes_editor_title_new'
    : 'ui.app.text.bayes_editor_title_existing_param0',
)
const editTitleParams = computed(() => ({ p0: editDraft.value.nickname || '' }))

const editFingerprint = computed(() => JSON.stringify(normalizeDraftForSubmit(editDraft.value)))
const hasUnsavedEdit = computed(() => isEditing.value && editFingerprint.value !== editBaseline.value)

const editCloseLoopOptions = computed(() =>
  editDraft.value.market_type === MARKET_TYPE_FUTURES
    ? FUTURES_CLOSE_LOOP_OPTIONS
    : editDraft.value.market_type === MARKET_TYPE_PM
      ? PM_CLOSE_LOOP_OPTIONS
      : [{ value: CLOSE_LOOP_BUY_SELL, labelKey: 'ui.app.text.bayes_close_loop_buy_sell' }],
)

const addRangeBlockedReason = computed(() => {
  if (editDraft.value.market_type === MARKET_TYPE_PM) {
    if (!String(editDraft.value.pm_instrument || '').trim()) {
      return t('ui.app.text.bayes_pm_identifier_required')
    }
    if (!resolveDraftPmInstrument(editDraft.value)) {
      return t('ui.app.text.bayes_pm_identifier_unconfirmed')
    }
    return ''
  }
  if (!String(editDraft.value.symbol || '').trim() || !String(editDraft.value.quote_currency || '').trim()) {
    return t('ui.app.text.bayes_pair_required')
  }
  return ''
})
const canAddRange = computed(() => !addRangeBlockedReason.value)

const paginationSummary = computed(() =>
  t('ui.app.text.bayes_total_samples_pagination_summary_param0_param1', {
    p0: totalRecords.value,
    p1: resolvedBayesTotalSamplesPageSize.value,
  }),
)

const referencedModelsColumnStyle = computed(() => {
  const names = samples.value.flatMap((sample) =>
    Array.isArray(sample?.referenced_by) && sample.referenced_by.length
      ? sample.referenced_by
      : [t('ui.app.text.bayes_sample_unreferenced')],
  )
  const maxLength = Math.max(4, ...names.map((name) => Array.from(String(name || '')).length))
  const widthEm = Math.min(Math.max(maxLength + 1, 6), 26)
  return {
    '--bayes-refs-column-width': `clamp(70px, ${widthEm}em, 240px)`,
  }
})

const modelContextMenuItems = computed(() => {
  const model = contextMenuModel.value
  if (!model) return []
  const isSelected = selectedModelId.value === model.id
  return [
    {
      key: 'details',
      labelKey: 'ui.app.text.bayes_context_details',
      suffixLabelKey: isSelected ? 'ui.app.text.bayes_context_checked_suffix' : '',
    },
    {
      key: 'active',
      labelKey: model.active
        ? 'ui.app.text.bayes_context_active'
        : 'ui.app.text.bayes_context_inactive',
    },
    {
      key: 'edit',
      labelKey: 'ui.app.text.bayes_context_edit',
    },
  ]
})

function readStoredSelectedModelId() {
  if (typeof localStorage === 'undefined') return ''
  try {
    return String(localStorage.getItem(SELECTED_MODEL_STORAGE_KEY) || '')
  } catch {
    return ''
  }
}

function persistSelectedModelId(modelId) {
  selectedModelId.value = String(modelId || '')
  if (typeof localStorage === 'undefined') return
  try {
    if (selectedModelId.value) localStorage.setItem(SELECTED_MODEL_STORAGE_KEY, selectedModelId.value)
    else localStorage.removeItem(SELECTED_MODEL_STORAGE_KEY)
  } catch {
    // ignore
  }
}

function createEmptyDraft() {
  return {
    id: '',
    nickname: '',
    note: '',
    market_type: MARKET_TYPE_FUTURES,
    symbol: '',
    quote_currency: 'USDT',
    pm_instrument: '',
    pm_confirmed_option: null,
    close_loop_type: CLOSE_LOOP_SHORT,
    sample_ranges: [],
    prior_sample_size: '',
    prior_win_rate: '',
  }
}

function normalizeInstrumentForDraft(draft) {
  if (draft.market_type === MARKET_TYPE_PM) return resolveDraftPmInstrument(draft)
  const base = String(draft.symbol || '').trim().toUpperCase()
  const quote = String(draft.quote_currency || '').trim().toUpperCase()
  if (!base || !quote) return ''
  return draft.market_type === MARKET_TYPE_SPOT ? `${base}/${quote}` : `${base}-${quote}`
}

function resolveDraftPmInstrument(draft) {
  return resolvePmInstrumentFromOption(draft?.pm_confirmed_option)
}

function resolvePmInstrumentFromOption(option) {
  const providerId = String(option?.provider_id || option?.providerId || option?.exchange || '')
    .trim()
    .toLowerCase()
  const tokenId = String(
    option?.token_id ||
      option?.selected_token_id ||
      option?.selectedTokenId ||
      option?.tokenId ||
      '',
  ).trim()
  const rawAssetId = String(option?.raw_asset_id || option?.rawAssetId || '').trim()
  return providerId === 'hyperliquid' ? rawAssetId || tokenId : tokenId || rawAssetId
}

function normalizeCloseLoopForDraft(draft) {
  const value = String(draft.close_loop_type || '').trim()
  const validValues = editCloseLoopOptions.value.map((option) => option.value)
  return validValues.includes(value) ? value : editCloseLoopOptions.value[0]?.value || CLOSE_LOOP_BUY_SELL
}

function normalizeDraftForSubmit(draft) {
  return {
    nickname: String(draft.nickname || '').trim(),
    note: String(draft.note || ''),
    sample_ranges: normalizeRangeList(draft.sample_ranges),
    prior_sample_size: String(draft.prior_sample_size || '').trim(),
    prior_win_rate: String(draft.prior_win_rate || '').trim(),
    active: Boolean(models.value.find((model) => model.id === draft.id)?.active),
  }
}

function normalizeRangeList(ranges) {
  const seen = new Set()
  const result = []
  ;(Array.isArray(ranges) ? ranges : []).forEach((range) => {
    const marketType = String(range?.market_type || '').trim().toUpperCase()
    const instrument = String(range?.instrument || range?.instrument_key || '').trim()
    const closeLoopType = normalizeCloseLoopForRange(marketType, range?.close_loop_type)
    if (!marketType || !instrument || !closeLoopType) return
    const key = `${marketType}|${instrument}|${closeLoopType}`
    if (seen.has(key)) return
    seen.add(key)
    result.push({
      market_type: marketType,
      instrument,
      instrument_key: instrument,
      close_loop_type: closeLoopType,
    })
  })
  return result
}

function draftFromModel(model) {
  return {
    ...createEmptyDraft(),
    id: String(model?.id || ''),
    nickname: String(model?.nickname || ''),
    note: String(model?.note || ''),
    sample_ranges: normalizeRangeList(model?.sample_ranges),
    prior_sample_size: model?.prior_sample_size ? String(model.prior_sample_size) : '',
    prior_win_rate: model?.prior_win_rate ? formatPlainNumberText(String(model.prior_win_rate)) : '',
  }
}

function normalizeCloseLoopForRange(marketType, value) {
  const text = String(value || '').trim()
  if (marketType === MARKET_TYPE_FUTURES) {
    return FUTURES_CLOSE_LOOP_OPTIONS.some((option) => option.value === text)
      ? text
      : CLOSE_LOOP_SHORT
  }
  if (marketType === MARKET_TYPE_PM) {
    return PM_CLOSE_LOOP_OPTIONS.some((option) => option.value === text)
      ? text
      : CLOSE_LOOP_BUY_SELL
  }
  return CLOSE_LOOP_BUY_SELL
}

function applyModels(snapshot) {
  models.value = Array.isArray(snapshot?.models) ? snapshot.models : []
  if (selectedModelId.value && !models.value.some((model) => model.id === selectedModelId.value)) {
    persistSelectedModelId('')
  }
}

async function loadState({ targetPage = page.value, silent = false, force = false, reset = false } = {}) {
  const request = ++samplePageRequest
  if (reset) {
    clearPageCache()
    totalPages.value = 0
  }
  page.value = targetPage
  if (!silent) errorText.value = ''
  loading.value = true
  try {
    const requests = loadPageWindow({ targetPage, force })
    const result = await requests.get(targetPage)
    if (request !== samplePageRequest) return
    if (result?.status === 'rejected') throw result.reason
    const data = result?.value
    if (!data) return
    applyModels(data)
    samples.value = Array.isArray(data.samples) ? data.samples : []
    totalPages.value = Math.max(1, Number(data.pagination?.total_pages) || 1)
    totalRecords.value = Math.max(0, Number(data.pagination?.total) || 0)
    page.value = Number(data.pagination?.page) || targetPage
    if (page.value !== targetPage) {
      clearPageCache()
      setPageEntry(page.value, data)
      loadPageWindow({ targetPage: page.value })
    } else if (targetPage < totalPages.value && !requests.has(targetPage + 1)) {
      loadPageWindow({ targetPage })
    }
  } catch (error) {
    if (request === samplePageRequest) {
      errorText.value = error?.response?.data?.detail || error?.message || tGlobal('ui.app.text.bayes_load_failed')
    }
  } finally {
    if (request === samplePageRequest) loading.value = false
  }
}

function refreshAfterModelChange(snapshot) {
  applyModels(snapshot)
  return loadState({ silent: true, reset: true })
}

function openCreateEditor() {
  editMode.value = 'create'
  editDraft.value = createEmptyDraft()
  editBaseline.value = JSON.stringify(normalizeDraftForSubmit(editDraft.value))
  scrollToEditor()
}

function openEditModel(model) {
  if (!model) return
  persistSelectedModelId(model.id)
  editMode.value = 'edit'
  editDraft.value = draftFromModel(model)
  editBaseline.value = JSON.stringify(normalizeDraftForSubmit(editDraft.value))
  closeContextMenu()
  scrollToEditor()
}

function scrollToEditor() {
  nextTick(() => {
    getAppScrollViewport().scrollTo({ top: 0, behavior: 'smooth' })
  })
}

function confirmDiscardEdit() {
  if (!hasUnsavedEdit.value) return true
  return window.confirm(tGlobal('ui.app.text.bayes_unsaved_confirm'))
}

function cancelEdit() {
  if (!confirmDiscardEdit()) return
  editMode.value = ''
  editDraft.value = createEmptyDraft()
  editBaseline.value = ''
}

function addDraftRange() {
  if (!canAddRange.value) return
  const range = {
    market_type: editDraft.value.market_type,
    instrument: normalizeInstrumentForDraft(editDraft.value),
    close_loop_type: normalizeCloseLoopForDraft(editDraft.value),
  }
  const nextRanges = normalizeRangeList([...editDraft.value.sample_ranges, range])
  if (nextRanges.length === editDraft.value.sample_ranges.length) {
    window.alert(tGlobal('ui.app.text.bayes_range_duplicate'))
    return
  }
  editDraft.value.sample_ranges = nextRanges
}

function removeDraftRange(index) {
  if (!window.confirm(tGlobal('ui.app.text.bayes_range_remove_confirm'))) return
  editDraft.value.sample_ranges = editDraft.value.sample_ranges.filter((_, currentIndex) => currentIndex !== index)
}

function updateDraftMarketType(value) {
  editDraft.value.market_type = value
  editDraft.value.close_loop_type = normalizeCloseLoopForDraft(editDraft.value)
  if (value !== MARKET_TYPE_PM) editDraft.value.pm_confirmed_option = null
}

function handleDraftPmSelected(option) {
  editDraft.value.pm_confirmed_option = option || null
}

function handleDraftPmCleared() {
  editDraft.value.pm_confirmed_option = null
}

function handleDraftPmParseError(message) {
  window.alert(String(message || tGlobal('ui.app.text.prediction_markets_invalid_specific_market_link')))
}

function toggleDraftQuoteCurrency() {
  editDraft.value.quote_currency = getNextQuoteCurrencyForExchange('', editDraft.value.quote_currency, false)
}

async function saveEditor() {
  if (saving.value) return
  const payload = normalizeDraftForSubmit(editDraft.value)
  if (!payload.nickname) {
    window.alert(tGlobal('ui.app.text.bayes_nickname_required'))
    return
  }
  if (payload.nickname.length > 32) {
    window.alert(tGlobal('ui.app.text.bayes_nickname_too_long'))
    return
  }
  if (!payload.sample_ranges.length) {
    window.alert(tGlobal('ui.app.text.bayes_ranges_required'))
    return
  }
  saving.value = true
  try {
    const previousModelIds = new Set(models.value.map((model) => String(model?.id || '')))
    const requestPayload = {
      ...payload,
      prior_sample_size: payload.prior_sample_size || 0,
      prior_win_rate: payload.prior_win_rate || 0,
    }
    const response =
      editMode.value === 'create'
        ? await api.post('/bayes-statistics/models', requestPayload)
        : await api.patch(`/bayes-statistics/models/${encodeURIComponent(editDraft.value.id)}`, requestPayload)
    await refreshAfterModelChange(response.data || {})
    if (editMode.value === 'create') {
      const newestModel = (response.data?.models || []).find((model) => !previousModelIds.has(String(model?.id || '')))
      if (newestModel) persistSelectedModelId(newestModel.id)
    }
    editMode.value = ''
    editDraft.value = createEmptyDraft()
    editBaseline.value = ''
  } catch (error) {
    window.alert(error?.response?.data?.detail || error?.message || tGlobal('ui.app.text.bayes_save_failed'))
  } finally {
    saving.value = false
  }
}

async function patchModel(model, payload) {
  if (!model?.id) return
  const { data } = await api.patch(`/bayes-statistics/models/${encodeURIComponent(model.id)}`, payload)
  await refreshAfterModelChange(data || {})
}

async function handleModelClick(model) {
  if (!model?.id) return
  if (selectedModelId.value !== String(model.id)) {
    persistSelectedModelId(model.id)
    return
  }
  try {
    await patchModel(model, { active: !model.active })
  } catch (error) {
    window.alert(error?.response?.data?.detail || error?.message || tGlobal('ui.app.text.bayes_save_failed'))
  }
}

async function toggleModelActive(model) {
  if (!model) return
  try {
    await patchModel(model, { active: !model.active })
  } catch (error) {
    window.alert(error?.response?.data?.detail || error?.message || tGlobal('ui.app.text.bayes_save_failed'))
  }
}

async function deleteSelectedModel() {
  const model = selectedModel.value
  if (!model) return
  if (!window.confirm(tGlobal('ui.app.text.bayes_delete_confirm_first_param0', { p0: model.nickname }))) return
  if (!window.confirm(tGlobal('ui.app.text.bayes_delete_confirm_second_param0', { p0: model.nickname }))) return
  try {
    const { data } = await api.delete(`/bayes-statistics/models/${encodeURIComponent(model.id)}`)
    await refreshAfterModelChange(data || {})
    persistSelectedModelId('')
  } catch (error) {
    window.alert(error?.response?.data?.detail || error?.message || tGlobal('ui.app.text.bayes_delete_failed'))
  }
}

function handleModelContextMenu(model, event) {
  const menuWidth = 210
  const menuHeight = 120
  modelContextMenu.value = {
    visible: true,
    x: Math.min(event.clientX, Math.max(8, window.innerWidth - menuWidth - 8)),
    y: Math.min(event.clientY, Math.max(8, window.innerHeight - menuHeight - 8)),
    modelId: model?.id || '',
  }
}

function closeContextMenu() {
  modelContextMenu.value = { visible: false, x: 0, y: 0, modelId: '' }
}

async function handleContextMenuSelect(item) {
  const model = contextMenuModel.value
  if (!model) return
  if (item?.key === 'details') {
    persistSelectedModelId(selectedModelId.value === model.id ? '' : model.id)
    closeContextMenu()
    return
  }
  if (item?.key === 'active') {
    await toggleModelActive(model)
    closeContextMenu()
    return
  }
  if (item?.key === 'edit') {
    persistSelectedModelId(model.id)
    openEditModel(model)
  }
}

function handleGlobalPointerDown(event) {
  const target = event?.target
  if (target instanceof Element && target.closest('.app-context-menu')) return
  closeContextMenu()
}

function handleDragStart(model, event) {
  draggingModelId.value = model?.id || ''
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('text/plain', draggingModelId.value)
  addDocumentDragListeners()
}

function handleDragEnd() {
  draggingModelId.value = ''
  clearModelDropPreview()
  removeDocumentDragListeners()
}

function clearModelDropPreview() {
  modelDropPreview.value = { index: -1, lineStartIndex: -1 }
}

function resolveModelPreviewRenderIndex() {
  if (!draggingModelId.value) return -1
  const targetLogicalIndex = Math.max(0, Number(modelDropPreview.value.index) || 0)
  let nonDraggingCount = 0

  for (let renderIndex = 0; renderIndex <= models.value.length; renderIndex += 1) {
    if (nonDraggingCount >= targetLogicalIndex) return renderIndex
    const model = models.value[renderIndex]
    if (!model) break
    if (String(model.id) !== draggingModelId.value) nonDraggingCount += 1
  }

  return models.value.length
}

function isModelPreviewPosition(index) {
  return resolveModelPreviewRenderIndex() === index
}

function shouldBreakBeforeModelPreview(index) {
  return (
    isModelPreviewPosition(index) &&
    modelDropPreview.value.lineStartIndex > 0 &&
    modelDropPreview.value.index === modelDropPreview.value.lineStartIndex
  )
}

function buildVisualLines(entries) {
  const lines = []
  entries.forEach((entry) => {
    const previousLine = lines[lines.length - 1]
    if (!previousLine || entry.rect.top > previousLine.bottom + 1) {
      lines.push({
        entries: [entry],
        top: entry.rect.top,
        bottom: entry.rect.bottom,
        left: entry.rect.left,
        right: entry.rect.right,
      })
      return
    }

    previousLine.entries.push(entry)
    previousLine.top = Math.min(previousLine.top, entry.rect.top)
    previousLine.bottom = Math.max(previousLine.bottom, entry.rect.bottom)
    previousLine.left = Math.min(previousLine.left, entry.rect.left)
    previousLine.right = Math.max(previousLine.right, entry.rect.right)
  })
  return lines
}

function resolveModelVisualLineIndex(event) {
  const targetRowEl = modelChipsRef.value
  if (!(targetRowEl instanceof HTMLElement)) return { index: 0, lineStartIndex: 0 }
  const rowRect = targetRowEl.getBoundingClientRect()
  const pointerX = Number(event?.clientX ?? rowRect.left)
  const pointerY = Number(event?.clientY ?? rowRect.top)
  const clampedX = Math.min(Math.max(pointerX, rowRect.left), rowRect.right)
  const chipEntries = Array.from(targetRowEl.querySelectorAll('[data-bayes-model-chip="true"]'))
    .filter((chip) => chip instanceof HTMLElement)
    .map((chip, domIndex) => {
      const rect = chip.getBoundingClientRect()
      return {
        domIndex,
        rect,
        modelId: chip.dataset.modelId || '',
        isDragging: chip.dataset.modelId === draggingModelId.value,
        logicalIndex: -1,
      }
    })

  if (!chipEntries.length) return { index: 0, lineStartIndex: 0 }

  let nextLogicalIndex = 0
  chipEntries.forEach((entry) => {
    if (entry.isDragging) return
    entry.logicalIndex = nextLogicalIndex
    nextLogicalIndex += 1
  })

  const visualLines = buildVisualLines(chipEntries)
  let targetLine = visualLines[0]

  if (pointerY <= visualLines[0].top) {
    targetLine = visualLines[0]
  } else if (pointerY >= visualLines[visualLines.length - 1].bottom) {
    targetLine = visualLines[visualLines.length - 1]
  } else {
    let nearestDistance = Number.POSITIVE_INFINITY
    visualLines.forEach((line) => {
      const distance =
        pointerY < line.top
          ? line.top - pointerY
          : pointerY > line.bottom
            ? pointerY - line.bottom
            : 0
      if (distance < nearestDistance) {
        nearestDistance = distance
        targetLine = line
      }
    })
  }

  const lineCandidates = targetLine.entries.filter((entry) => !entry.isDragging)
  if (!lineCandidates.length) {
    const index = chipEntries
      .slice(0, targetLine.entries[0]?.domIndex ?? 0)
      .filter((entry) => !entry.isDragging).length
    return { index, lineStartIndex: index }
  }

  const lineStartIndex = lineCandidates[0].logicalIndex
  const lineLeft = Math.min(...lineCandidates.map((entry) => entry.rect.left))
  const lineRight = Math.max(...lineCandidates.map((entry) => entry.rect.right))
  if (clampedX <= lineLeft) return { index: lineCandidates[0].logicalIndex, lineStartIndex }
  if (clampedX >= lineRight) {
    return {
      index: lineCandidates[lineCandidates.length - 1].logicalIndex + 1,
      lineStartIndex,
    }
  }

  let index = lineCandidates[lineCandidates.length - 1].logicalIndex + 1
  for (let i = 0; i < lineCandidates.length; i += 1) {
    const candidate = lineCandidates[i]
    if (clampedX < candidate.rect.left + candidate.rect.width / 2) {
      index = candidate.logicalIndex
      break
    }
  }
  return { index, lineStartIndex }
}

function handleModelPanelDragOver(event) {
  if (!draggingModelId.value) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  modelDropPreview.value = resolveModelVisualLineIndex(event)
}

function handleModelPanelDrop(event) {
  event.preventDefault()
  const sourceId = draggingModelId.value || event.dataTransfer?.getData('text/plain')
  if (!sourceId) {
    handleDragEnd()
    return
  }
  const sourceModel = models.value.find((model) => model.id === sourceId)
  if (!sourceModel) {
    handleDragEnd()
    return
  }
  const target = resolveModelVisualLineIndex(event) || modelDropPreview.value
  const withoutSource = models.value.filter((model) => model.id !== sourceId)
  const insertIndex = Math.min(Math.max(0, Number(target.index) || 0), withoutSource.length)
  const nextModels = [...withoutSource]
  nextModels.splice(insertIndex, 0, sourceModel)
  persistModelOrder(nextModels)
  handleDragEnd()
}

function handleDocumentDragOver(event) {
  handleModelPanelDragOver(event)
}

function handleDocumentDrop(event) {
  handleModelPanelDrop(event)
}

function addDocumentDragListeners() {
  document.addEventListener('dragover', handleDocumentDragOver)
  document.addEventListener('drop', handleDocumentDrop)
}

function removeDocumentDragListeners() {
  document.removeEventListener('dragover', handleDocumentDragOver)
  document.removeEventListener('drop', handleDocumentDrop)
}

async function persistModelOrder(nextModels) {
  models.value = nextModels
  try {
    const { data } = await api.put('/bayes-statistics/models/layout', {
      model_order: nextModels.map((model) => model.id),
    })
    await refreshAfterModelChange(data || {})
  } catch (error) {
    window.alert(error?.response?.data?.detail || error?.message || tGlobal('ui.app.text.bayes_layout_save_failed'))
    loadState({ silent: true, force: true }).catch(() => {})
  }
}

function selectedModelHasSample(sample) {
  const model = selectedModel.value
  return Boolean(model && Array.isArray(model.sample_ids) && model.sample_ids.includes(sample?.id))
}

function handleAddDraftRangeClick() {
  if (addRangeBlockedReason.value) {
    window.alert(addRangeBlockedReason.value)
    return
  }
  addDraftRange()
}

async function toggleSelectedModelSample(sample) {
  const model = selectedModel.value
  if (!model || !sample?.id) return
  const hasSample = selectedModelHasSample(sample)
  if (hasSample && !window.confirm(tGlobal('ui.app.text.bayes_sample_remove_confirm'))) return
  try {
    const url = `/bayes-statistics/models/${encodeURIComponent(model.id)}/samples/${encodeURIComponent(sample.id)}`
    const { data } = hasSample ? await api.delete(url) : await api.post(url)
    await refreshAfterModelChange(data || {})
  } catch (error) {
    window.alert(error?.response?.data?.detail || error?.message || tGlobal('ui.app.text.bayes_save_failed'))
  }
}

function clearPoolSampleHighlight() {
  highlightedPoolSampleId.value = ''
  if (highlightedPoolSampleTimerId !== null) {
    window.clearTimeout(highlightedPoolSampleTimerId)
    highlightedPoolSampleTimerId = null
  }
}

function highlightPoolSample(sampleId) {
  clearPoolSampleHighlight()
  highlightedPoolSampleId.value = sampleId
  highlightedPoolSampleTimerId = window.setTimeout(() => {
    highlightedPoolSampleId.value = ''
    highlightedPoolSampleTimerId = null
  }, 5000)
}

async function jumpToPoolSample(sample) {
  const sampleId = String(sample?.id || '').trim()
  if (!sampleId) return
  try {
    let targetPage = page.value
    if (!samples.value.some((item) => String(item?.id || '') === sampleId)) {
      const { data } = await api.get(`/bayes-statistics/samples/${encodeURIComponent(sampleId)}/position`, {
        params: { page_size: resolvedBayesTotalSamplesPageSize.value },
      })
      targetPage = Number(data?.page) || 1
    }
    if (targetPage !== page.value) {
      await loadState({ targetPage })
    } else if (!samples.value.some((item) => String(item?.id || '') === sampleId)) {
      await loadState({ targetPage })
    }
    await nextTick()
    const target = document.querySelector(`[data-bayes-pool-sample-id="${sampleId}"]`)
    target?.scrollIntoView?.({ behavior: 'smooth', block: 'center', inline: 'nearest' })
    highlightPoolSample(sampleId)
  } catch (error) {
    window.alert(error?.response?.data?.detail || error?.message || tGlobal('ui.app.text.bayes_sample_jump_failed'))
  }
}

function formatNumber(value) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return '0'
  return formatPlainNumberText(numeric.toFixed(Math.abs(numeric) >= 1 ? 4 : 8))
}

function formatFixed2(value) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return '0.00'
  const formatted = numeric.toFixed(2)
  return formatted === '-0.00' ? '0.00' : formatted
}

function formatFullNumber(value) {
  const text = String(value ?? '').trim()
  return text || '0'
}

function formatPercent(value) {
  const numeric = Number(value)
  const formatted = Number.isFinite(numeric) ? formatPlainNumberText(numeric.toFixed(2)) : '0'
  return tGlobal('ui.app.text.bayes_percent_param0', { p0: formatted })
}

function formatTime(value) {
  if (!value) return tGlobal('ui.app.text.bayes_empty_value_placeholder')
  return formatDateTimeInAppTimeZone(value)
}

function rangeDisplay(range) {
  const parts = rangeDisplayParts(range)
  return `[${parts.marketType}] [${parts.instrument}] [${parts.closeLoop}]`
}

function rangeDisplayPartList(range, options) {
  const parts = rangeDisplayParts(range, options)
  return [parts.marketType, parts.instrument, parts.closeLoop]
}

function compactMiddleText(value, limit = 34) {
  const text = String(value || '').trim()
  if (text.length <= limit) return text
  const headLength = Math.max(8, Math.floor((limit - 3) * 0.56))
  const tailLength = Math.max(6, limit - 3 - headLength)
  return `${text.slice(0, headLength)}...${text.slice(-tailLength)}`
}

function rangeDisplayParts(range, { compactInstrument = false } = {}) {
  const instrument = String(range?.instrument || range?.instrument_key || '').trim()
  return {
    marketType: marketTypeText(range?.market_type),
    instrument: compactInstrument ? compactMiddleText(instrument) : instrument,
    closeLoop: closeLoopText(range?.close_loop_type),
  }
}

function closeLoopText(value) {
  const text = String(value || '').trim()
  if (text === CLOSE_LOOP_SHORT) return t('ui.app.text.bayes_close_loop_short')
  if (text === CLOSE_LOOP_LONG) return t('ui.app.text.bayes_close_loop_long')
  if (text === CLOSE_LOOP_BUY_SELL) return t('ui.app.text.bayes_close_loop_buy_sell')
  return t('ui.app.text.bayes_empty_value_placeholder')
}

function marketTypeText(value) {
  if (value === MARKET_TYPE_SPOT) return t('ui.app.text.bayes_market_type_spot')
  if (value === MARKET_TYPE_PM) return t('ui.app.text.bayes_market_type_pm')
  return t('ui.app.text.bayes_market_type_futures')
}

function sampleReferenceNames(sample) {
  return Array.isArray(sample?.referenced_by) && sample.referenced_by.length
    ? sample.referenced_by
    : [t('ui.app.text.bayes_sample_unreferenced')]
}

function winRateToneClass(value) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return ''
  const percentValue = Math.abs(numeric) <= 1 ? numeric * 100 : numeric
  if (percentValue === 50) return ''
  return percentValue > 50 ? 'is-profit' : 'is-loss'
}

function isPredictionMarketSample(sample) {
  return String(sample?.market_type || '').trim().toUpperCase() === MARKET_TYPE_PM
}

async function copySampleInstrument(sample) {
  if (!isPredictionMarketSample(sample)) return
  const text = String(sample?.instrument || sample?.instrument_key || '').trim()
  if (!text || !navigator?.clipboard?.writeText) return
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    // ignore
  }
}

function handleBeforeUnload(event) {
  if (!hasUnsavedEdit.value) return
  event.preventDefault()
  event.returnValue = ''
}

function handleExternalLeaveRequest(event) {
  if (confirmDiscardEdit()) return
  event.preventDefault()
}

function selectSamplePage(nextPage) {
  clearPoolSampleHighlight()
  void loadState({ targetPage: nextPage })
}

watch(resolvedBayesTotalSamplesPageSize, () => {
  clearPoolSampleHighlight()
  void loadState({ targetPage: 1, reset: true })
})

onMounted(() => {
  window.addEventListener('beforeunload', handleBeforeUnload)
  window.addEventListener('pointerdown', handleGlobalPointerDown, true)
  window.addEventListener(BAYES_STATISTICS_LEAVE_REQUEST_EVENT, handleExternalLeaveRequest)
  return loadState().catch(() => {})
})

onBeforeUnmount(() => {
  samplePageRequest += 1
  clearPageCache()
  removeDocumentDragListeners()
  window.removeEventListener('beforeunload', handleBeforeUnload)
  window.removeEventListener('pointerdown', handleGlobalPointerDown, true)
  window.removeEventListener(BAYES_STATISTICS_LEAVE_REQUEST_EVENT, handleExternalLeaveRequest)
  clearPoolSampleHighlight()
})
</script>

<template>
  <div class="bayes-statistics">
    <section
      v-if="isEditing"
      class="trade-panel bayes-statistics__panel bayes-statistics__editor editing-glow"
    >
      <div class="bayes-statistics__panel-header bayes-statistics__editor-header">
        <h3 class="bayes-statistics__panel-title">
          {{ $t(editTitleKey, editTitleParams) }}
        </h3>
        <div class="bayes-statistics__header-actions">
          <button
            type="button"
            class="bayes-statistics__action-btn bayes-statistics__action-btn--primary"
            :disabled="saving"
            @click="saveEditor"
          >
            {{ $t('ui.app.text.bayes_save_button') }}
          </button>
          <button
            type="button"
            class="bayes-statistics__action-btn bayes-statistics__action-btn--cancel"
            :disabled="saving"
            @click="cancelEdit"
          >
            {{ $t('ui.app.text.bayes_cancel_button') }}
          </button>
        </div>
      </div>

      <div class="bayes-statistics__form-grid">
        <label class="bayes-statistics__field bayes-statistics__field--nickname">
          <span class="bayes-statistics__field-label">{{ $t('ui.app.text.bayes_nickname_label') }}</span>
          <input
            v-model="editDraft.nickname"
            autocomplete="off"
            type="text"
            maxlength="32"
            class="bayes-statistics__input"
          />
        </label>

        <label class="bayes-statistics__field bayes-statistics__field--note">
          <span class="bayes-statistics__field-label">{{ $t('ui.app.text.bayes_note_label') }}</span>
          <textarea
            v-model="editDraft.note"
            class="bayes-statistics__textarea simple-scrollbar"
            rows="4"
          ></textarea>
        </label>

        <div class="bayes-statistics__prior-row">
          <label class="bayes-statistics__field">
            <span class="bayes-statistics__field-label">{{ $t('ui.app.text.bayes_prior_sample_size_label') }}</span>
            <input
              v-model="editDraft.prior_sample_size"
              autocomplete="off"
              inputmode="numeric"
              type="text"
              class="bayes-statistics__input"
            />
          </label>

          <label class="bayes-statistics__field">
            <span class="bayes-statistics__field-label">{{ $t('ui.app.text.bayes_prior_win_rate_label') }}</span>
            <span class="bayes-statistics__input-unit-wrap">
              <input
                v-model="editDraft.prior_win_rate"
                autocomplete="off"
                inputmode="decimal"
                type="text"
                class="bayes-statistics__input bayes-statistics__input--with-unit"
              />
              <span class="bayes-statistics__input-unit">{{ $t('ui.app.text.bayes_percent_unit') }}</span>
            </span>
          </label>
        </div>

        <div class="bayes-statistics__field bayes-statistics__field--wide bayes-statistics__range-section">
          <div class="bayes-statistics__range-shell">
            <div class="bayes-statistics__range-title">
              <span>{{ $t('ui.app.text.bayes_sample_ranges_label') }}</span>
            </div>
            <div class="bayes-statistics__range-builder">
              <label class="bayes-statistics__field bayes-statistics__range-control">
                <span class="bayes-statistics__field-label">{{ $t('ui.app.text.bayes_market_type_label') }}</span>
                <span class="segmented-control market-type-control bayes-statistics__market-control">
                  <template v-for="option in MARKET_TYPE_OPTIONS" :key="option.value">
                    <input
                      :id="`bayes-editor-market-${option.value}`"
                      type="radio"
                      name="bayes-editor-market"
                      :value="option.value"
                      :checked="editDraft.market_type === option.value"
                      @change="updateDraftMarketType(option.value)"
                    />
                    <label :for="`bayes-editor-market-${option.value}`">
                      {{ $t(option.labelKey) }}
                    </label>
                  </template>
                </span>
              </label>

              <div class="bayes-statistics__field bayes-statistics__range-control">
                <span
                  v-if="editDraft.market_type !== MARKET_TYPE_PM"
                  class="bayes-statistics__field-label"
                >
                  {{ $t('ui.app.text.bayes_pair_label') }}
                </span>
                <TradePairSymbolInput
                  v-if="editDraft.market_type !== MARKET_TYPE_PM"
                  v-model:symbol="editDraft.symbol"
                  v-model:quoteCurrency="editDraft.quote_currency"
                  class="bayes-statistics__pair-input"
                  :separator="editDraft.market_type === MARKET_TYPE_SPOT ? '/' : '-'"
                  @toggle-quote="toggleDraftQuoteCurrency"
                />

                <PredictionMarketIdentifierPicker
                  v-else
                  v-model="editDraft.pm_instrument"
                  class="bayes-statistics__pm-input"
                  :heading-text="$t('ui.app.text.prediction_markets_identifier_label')"
                  :placeholder="$t('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id')"
                  :confirmed-option="editDraft.pm_confirmed_option"
                  @selected="handleDraftPmSelected"
                  @cleared="handleDraftPmCleared"
                  @parse-error="handleDraftPmParseError"
                >
                  <template #label-actions>
                    <InfoIcon
                      class="bayes-statistics__pm-info-icon"
                      width="264px"
                      align="right"
                    >
                      <div class="tt-desc bayes-statistics__pm-info-text">
                        {{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}
                      </div>
                    </InfoIcon>
                  </template>
                </PredictionMarketIdentifierPicker>
              </div>

              <label class="bayes-statistics__field bayes-statistics__range-control">
                <span class="bayes-statistics__field-label">{{ $t('ui.app.text.bayes_close_loop_type_label') }}</span>
                <span class="segmented-control bayes-statistics__close-loop-control">
                  <template v-for="option in editCloseLoopOptions" :key="option.value">
                    <input
                      :id="`bayes-editor-loop-${option.value}`"
                      type="radio"
                      name="bayes-editor-close-loop"
                      :value="option.value"
                      :checked="normalizeCloseLoopForDraft(editDraft) === option.value"
                      :disabled="editDraft.market_type !== MARKET_TYPE_FUTURES"
                      @change="editDraft.close_loop_type = option.value"
                    />
                    <label :for="`bayes-editor-loop-${option.value}`">
                      {{ $t(option.labelKey) }}
                    </label>
                  </template>
                </span>
              </label>

              <button
                type="button"
                class="bayes-statistics__action-btn bayes-statistics__range-add"
                :class="{ 'is-blocked': !canAddRange }"
                @click="handleAddDraftRangeClick"
              >
                {{ $t('ui.app.text.bayes_add_range_button') }}
              </button>
            </div>
          </div>

          <div class="bayes-statistics__range-list simple-scrollbar">
            <button
              v-for="(range, index) in editDraft.sample_ranges"
              :key="`${range.market_type}-${range.instrument}-${range.close_loop_type}`"
              type="button"
              class="bayes-statistics__range-chip"
              :title="rangeDisplay(range)"
              @click="removeDraftRange(index)"
            >
              <template v-for="(part, partIndex) in rangeDisplayPartList(range, { compactInstrument: true })" :key="`${range.market_type}-${range.instrument}-${range.close_loop_type}-${partIndex}`">
                <span class="bayes-statistics__range-chip-part">[{{ part }}]</span>
              </template>
              <BayesIconClose aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>
    </section>

    <section class="trade-panel bayes-statistics__panel bayes-statistics__models">
      <div class="bayes-statistics__panel-header">
        <h3 class="bayes-statistics__panel-title">
          {{ $t('ui.app.text.bayes_models_title') }}
        </h3>
      </div>
      <div
        ref="modelChipsRef"
        class="bayes-statistics__model-chips account-selector-group"
        @dragover.prevent="handleModelPanelDragOver"
        @drop="handleModelPanelDrop"
      >
        <template v-for="(model, index) in models" :key="model.id">
          <span
            v-if="shouldBreakBeforeModelPreview(index)"
            class="bayes-statistics__model-drop-break"
            aria-hidden="true"
          ></span>
          <span
            v-if="isModelPreviewPosition(index)"
            class="bayes-statistics__model-drop-indicator"
            aria-hidden="true"
          ></span>

          <button
            type="button"
            class="account-radio-label bayes-statistics__model-chip"
            :class="{
              'is-active': model.active,
              'is-selected': selectedModelId === model.id,
              'is-dragging': draggingModelId === model.id,
            }"
            draggable="true"
            data-bayes-model-chip="true"
            :data-model-id="model.id"
            @click="handleModelClick(model)"
            @contextmenu.prevent.stop="handleModelContextMenu(model, $event)"
            @dragstart="handleDragStart(model, $event)"
            @dragend="handleDragEnd"
          >
            {{ model.nickname }}
          </button>
        </template>
        <span
          v-if="isModelPreviewPosition(models.length)"
          class="bayes-statistics__model-drop-indicator"
          aria-hidden="true"
        ></span>
        <button
          type="button"
          class="account-radio-label bayes-statistics__model-chip bayes-statistics__model-chip--add"
          @click="openCreateEditor"
        >
          {{ $t('ui.app.text.bayes_add_model_button') }}
        </button>
      </div>

      <AppContextMenu
        :visible="modelContextMenu.visible"
        :x="modelContextMenu.x"
        :y="modelContextMenu.y"
        :items="modelContextMenuItems"
        @select="handleContextMenuSelect"
      />
    </section>

    <section class="trade-panel bayes-statistics__panel bayes-statistics__details">
      <template v-if="selectedModel">
        <div class="bayes-statistics__panel-header">
          <h3 class="bayes-statistics__panel-title">
            {{ selectedModel.nickname }}
          </h3>
          <div class="bayes-statistics__header-actions">
            <button
              type="button"
              class="bayes-statistics__action-btn"
              @click="openEditModel(selectedModel)"
            >
              {{ $t('ui.app.text.bayes_edit_button') }}
            </button>
            <button
              type="button"
              class="bayes-statistics__action-btn bayes-statistics__action-btn--danger"
              @click="deleteSelectedModel"
            >
              {{ $t('ui.app.text.bayes_delete_button') }}
            </button>
          </div>
        </div>

        <div class="bayes-statistics__detail-lines">
          <div class="bayes-statistics__detail-split-row">
            <div class="bayes-statistics__detail-line">
              <span>{{ $t('ui.app.text.bayes_active_status_label') }}</span>
              <strong
                class="bayes-statistics__status-value"
                :class="selectedModel.active ? 'is-active' : 'is-inactive'"
              >
                {{
                  selectedModel.active
                    ? $t('ui.app.text.bayes_active_status_active')
                    : $t('ui.app.text.bayes_active_status_inactive')
                }}
              </strong>
            </div>
            <div class="bayes-statistics__detail-line">
              <span>{{ $t('ui.app.text.bayes_model_created_at_label') }}</span>
              <strong>{{ formatTime(selectedModel.created_at) }}</strong>
            </div>
          </div>

          <div class="bayes-statistics__detail-split-row">
            <div class="bayes-statistics__detail-block">
              <span>{{ $t('ui.app.text.bayes_note_label') }}</span>
              <strong class="bayes-statistics__detail-note">
                {{ selectedModel.note || $t('ui.app.text.bayes_empty_value_placeholder') }}
              </strong>
            </div>
            <div class="bayes-statistics__detail-block">
              <span>{{ $t('ui.app.text.bayes_sample_ranges_label') }}</span>
              <strong class="bayes-statistics__detail-range-lines">
                <template v-if="selectedModel.sample_ranges?.length">
                  <span
                    v-for="range in selectedModel.sample_ranges"
                    :key="`${range.market_type}-${range.instrument}-${range.close_loop_type}`"
                  >
                    {{ rangeDisplay(range) }}
                  </span>
                </template>
                <template v-else>
                  {{ $t('ui.app.text.bayes_empty_value_placeholder') }}
                </template>
              </strong>
            </div>
          </div>

          <div class="bayes-statistics__detail-prior-row">
            <div class="bayes-statistics__detail-line">
              <span>{{ $t('ui.app.text.bayes_prior_sample_size_label') }}</span>
              <strong>{{ selectedModel.prior_sample_size || 0 }}</strong>
            </div>
            <div class="bayes-statistics__detail-line">
              <span>{{ $t('ui.app.text.bayes_prior_win_rate_label') }}</span>
              <strong>{{ formatPercent(selectedModel.prior_win_rate || 0) }}</strong>
            </div>
          </div>

          <div class="bayes-statistics__metric-row">
            <div class="bayes-statistics__metric-box">
              <span>{{ $t('ui.app.text.bayes_current_sample_count_label') }}</span>
              <strong>{{ selectedModel.stats?.current_sample_count || 0 }}</strong>
            </div>
            <div class="bayes-statistics__metric-box">
              <span>{{ $t('ui.app.text.bayes_current_win_rate_label') }}</span>
              <strong :class="winRateToneClass(selectedModel.stats?.current_win_rate || 0)">
                {{ formatPercent(selectedModel.stats?.current_win_rate || 0) }}
              </strong>
            </div>
          </div>
        </div>

        <div class="bayes-statistics__sample-box">
          <div class="bayes-statistics__sample-box-title">
            {{ $t('ui.app.text.bayes_model_samples_title') }}
          </div>
          <div class="bayes-statistics__sample-table-wrap simple-scrollbar">
            <div class="bayes-statistics__sample-table">
              <div class="bayes-statistics__sample-table-row bayes-statistics__sample-table-row--header">
                <div class="bayes-statistics__sample-table-cell">{{ $t('ui.app.text.bayes_category_header') }}</div>
                <div class="bayes-statistics__sample-table-cell">{{ $t('ui.app.text.bayes_instrument_header') }}</div>
                <div class="bayes-statistics__sample-table-cell">{{ $t('ui.app.text.bayes_close_loop_type_header') }}</div>
                <div class="bayes-statistics__sample-table-cell">{{ $t('ui.app.text.bayes_realized_fee_header') }}</div>
                <div class="bayes-statistics__sample-table-cell">{{ $t('ui.app.text.bayes_realized_pnl_header') }}</div>
                <div class="bayes-statistics__sample-table-cell bayes-statistics__sample-table-cell--action bayes-statistics__sample-table-cell--jump">{{ $t('ui.app.text.bayes_jump_header') }}</div>
                <div class="bayes-statistics__sample-table-cell bayes-statistics__sample-table-cell--action bayes-statistics__sample-table-cell--remove">{{ $t('ui.app.text.bayes_remove_header') }}</div>
              </div>

            <div
              v-for="sample in selectedModel.samples"
              :key="sample.id"
              class="bayes-statistics__sample-table-row"
            >
              <div class="bayes-statistics__sample-table-cell">{{ sample.category || $t('ui.app.text.bayes_empty_value_placeholder') }}</div>
              <div class="bayes-statistics__sample-table-cell">
                <button
                  v-if="isPredictionMarketSample(sample)"
                  type="button"
                  class="bayes-statistics__copy-instrument"
                  :title="$t('ui.app.text.bayes_copy_instrument_tooltip')"
                  @click="copySampleInstrument(sample)"
                >
                  {{ sample.instrument }}
                </button>
                <template v-else>
                  {{ sample.instrument }}
                </template>
              </div>
              <div class="bayes-statistics__sample-table-cell">{{ closeLoopText(sample.close_loop_type) }}</div>
              <div class="bayes-statistics__sample-table-cell">
                <FloatingTooltip
                  trigger-tag="span"
                  trigger-class="bayes-statistics__number-tooltip-wrap"
                  tooltip-class="dense-floating-tooltip"
                  width="180px"
                >
                  <span>{{ formatFixed2(sample.fee_total_value) }}</span>
                  <template #content>
                    <div class="tt-desc">{{ formatFullNumber(sample.fee_total_value) }}</div>
                  </template>
                </FloatingTooltip>
              </div>
              <div class="bayes-statistics__sample-table-cell">
                <FloatingTooltip
                  trigger-tag="span"
                  trigger-class="bayes-statistics__number-tooltip-wrap"
                  tooltip-class="dense-floating-tooltip"
                  width="180px"
                >
                  <strong :class="{ 'is-profit': sample.realized_pnl_value > 0, 'is-loss': sample.realized_pnl_value < 0 }">
                    {{ formatFixed2(sample.realized_pnl_value) }}
                  </strong>
                  <template #content>
                    <div class="tt-desc">{{ formatFullNumber(sample.realized_pnl_value) }}</div>
                  </template>
                </FloatingTooltip>
              </div>
              <div class="bayes-statistics__sample-table-cell bayes-statistics__sample-table-cell--action bayes-statistics__sample-table-cell--jump">
                <button
                  type="button"
                  class="bayes-statistics__table-icon-btn bayes-statistics__table-icon-btn--jump"
                  :title="$t('ui.app.text.bayes_model_sample_jump_tooltip')"
                  @click="jumpToPoolSample(sample)"
                >
                  <BayesIconJump />
                </button>
              </div>
              <div class="bayes-statistics__sample-table-cell bayes-statistics__sample-table-cell--action bayes-statistics__sample-table-cell--remove">
                <button
                  type="button"
                  class="bayes-statistics__table-icon-btn bayes-statistics__table-icon-btn--remove"
                  :title="$t('ui.app.text.bayes_model_sample_remove_tooltip')"
                  @click="toggleSelectedModelSample(sample)"
                >
                  <BayesIconRemoveCircle />
                </button>
              </div>
            </div>
            <div
              v-if="!selectedModel.samples?.length"
              class="bayes-statistics__empty bayes-statistics__table-empty"
            >
              {{ $t('ui.app.text.bayes_model_samples_empty') }}
            </div>
            </div>
          </div>
        </div>
      </template>

      <div
        v-else
        class="bayes-statistics__empty"
      >
        {{ $t('ui.app.text.bayes_details_empty') }}
      </div>
    </section>

    <section class="trade-panel bayes-statistics__panel bayes-statistics__pool">
      <div class="bayes-statistics__panel-header">
        <h3 class="bayes-statistics__panel-title">
          {{ $t('ui.app.text.bayes_total_samples_title') }}
        </h3>
        <div class="bayes-statistics__pool-header-actions">
          <div class="bayes-statistics__panel-subtitle">
            {{ paginationSummary }}
          </div>
          <button
            type="button"
            class="bayes-statistics__action-btn"
            :disabled="loading"
            @click="loadState({ force: true })"
          >
            {{ $t('ui.app.text.history_processes_refresh') }}
          </button>
        </div>
      </div>

      <div
        v-if="errorText"
        class="bayes-statistics__error"
      >
        {{ errorText }}
      </div>

      <div class="bayes-statistics__pool-table-wrap simple-scrollbar">
        <div
          class="bayes-statistics__pool-table"
          :style="referencedModelsColumnStyle"
        >
          <div class="bayes-statistics__pool-table-row bayes-statistics__pool-table-row--header">
            <div class="bayes-statistics__pool-table-cell">{{ $t('ui.app.text.bayes_category_header') }}</div>
            <div class="bayes-statistics__pool-table-cell">{{ $t('ui.app.text.bayes_instrument_header') }}</div>
            <div class="bayes-statistics__pool-table-cell">{{ $t('ui.app.text.bayes_close_loop_type_header') }}</div>
            <div class="bayes-statistics__pool-table-cell">{{ $t('ui.app.text.bayes_realized_fee_header') }}</div>
            <div class="bayes-statistics__pool-table-cell">{{ $t('ui.app.text.bayes_realized_pnl_header') }}</div>
            <div class="bayes-statistics__pool-table-cell">{{ $t('ui.app.text.bayes_sample_created_at_header') }}</div>
            <div class="bayes-statistics__pool-table-cell">{{ $t('ui.app.text.bayes_referenced_models_header') }}</div>
            <div class="bayes-statistics__pool-table-cell bayes-statistics__pool-table-cell--action">
              {{ $t('ui.app.text.bayes_reference_action_header') }}
            </div>
          </div>

          <div
            v-for="sample in samples"
            :key="sample.id"
            class="bayes-statistics__pool-table-row"
            :class="{ 'is-jump-highlighted': highlightedPoolSampleId === sample.id }"
            :data-bayes-pool-sample-id="sample.id"
          >
            <div class="bayes-statistics__pool-table-cell">{{ sample.category || $t('ui.app.text.bayes_empty_value_placeholder') }}</div>
            <div class="bayes-statistics__pool-table-cell">
              <button
                v-if="isPredictionMarketSample(sample)"
                type="button"
                class="bayes-statistics__copy-instrument"
                :title="$t('ui.app.text.bayes_copy_instrument_tooltip')"
                @click="copySampleInstrument(sample)"
              >
                {{ sample.instrument }}
              </button>
              <template v-else>
                {{ sample.instrument }}
              </template>
            </div>
            <div class="bayes-statistics__pool-table-cell">{{ closeLoopText(sample.close_loop_type) }}</div>
            <div class="bayes-statistics__pool-table-cell">
              <FloatingTooltip
                trigger-tag="span"
                trigger-class="bayes-statistics__number-tooltip-wrap"
                tooltip-class="dense-floating-tooltip"
                width="180px"
              >
                <span>{{ formatFixed2(sample.fee_total_value) }}</span>
                <template #content>
                  <div class="tt-desc">{{ formatFullNumber(sample.fee_total_value) }}</div>
                </template>
              </FloatingTooltip>
            </div>
            <div class="bayes-statistics__pool-table-cell">
              <FloatingTooltip
                trigger-tag="span"
                trigger-class="bayes-statistics__number-tooltip-wrap"
                tooltip-class="dense-floating-tooltip"
                width="180px"
              >
                <strong :class="{ 'is-profit': sample.realized_pnl_value > 0, 'is-loss': sample.realized_pnl_value < 0 }">
                  {{ formatFixed2(sample.realized_pnl_value) }}
                </strong>
                <template #content>
                  <div class="tt-desc">{{ formatFullNumber(sample.realized_pnl_value) }}</div>
                </template>
              </FloatingTooltip>
            </div>
            <div class="bayes-statistics__pool-table-cell">{{ formatTime(sample.created_at) }}</div>
            <div class="bayes-statistics__pool-table-cell bayes-statistics__pool-table-cell--refs">
              <span
                v-for="name in sampleReferenceNames(sample)"
                :key="`${sample.id}-${name}`"
              >
                {{ name }}
              </span>
            </div>
            <div class="bayes-statistics__pool-table-cell bayes-statistics__pool-table-cell--action">
              <FloatingTooltip
                v-if="selectedModel"
                trigger-tag="span"
                trigger-class="bayes-statistics__sample-toggle-wrap"
                tooltip-class="dense-floating-tooltip"
                width="260px"
              >
                <button
                  type="button"
                  class="bayes-statistics__sample-toggle"
                  :class="{ 'is-referenced': selectedModelHasSample(sample) }"
                  @click="toggleSelectedModelSample(sample)"
                >
                  <BayesIconRemoveCircle
                    v-if="selectedModelHasSample(sample)"
                    class="bayes-statistics__reference-remove-icon"
                    aria-hidden="true"
                  />
                  <BayesIconPlus v-else aria-hidden="true" />
                </button>
                <template #content>
                  <div class="tt-desc">
                    {{
                      selectedModelHasSample(sample)
                        ? $t('ui.app.text.bayes_total_sample_remove_tooltip')
                        : $t('ui.app.text.bayes_total_sample_add_tooltip')
                    }}
                  </div>
                </template>
              </FloatingTooltip>
              <span
                v-else
                class="bayes-statistics__action-placeholder"
              >
                {{ $t('ui.app.text.bayes_empty_value_placeholder') }}
              </span>
            </div>
          </div>

          <div
            v-if="!loading && !samples.length"
            class="bayes-statistics__empty bayes-statistics__table-empty"
          >
            {{ $t('ui.app.text.bayes_total_samples_empty') }}
          </div>
        </div>
      </div>

      <AccountPagination
        :model-value="page"
        :total-pages="totalPages"
        @update:model-value="selectSamplePage"
      />
    </section>
  </div>
</template>

<style scoped>
.bayes-statistics {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.bayes-statistics__panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 12px;
}

.bayes-statistics__details {
  gap: 10px;
}

.bayes-statistics__panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-width: 0;
}

.bayes-statistics__editor-header,
.bayes-statistics__details > .bayes-statistics__panel-header,
.bayes-statistics__pool > .bayes-statistics__panel-header {
  align-items: center;
}

.bayes-statistics__details > .bayes-statistics__panel-header {
  margin-bottom: 16px;
}

.bayes-statistics__panel-title {
  margin: 0;
  color: var(--text-primary);
  font-size: 14px;
  font-weight: 700;
  line-height: 24px;
}

.bayes-statistics__details > .bayes-statistics__panel-header .bayes-statistics__panel-title,
.bayes-statistics__pool > .bayes-statistics__panel-header .bayes-statistics__panel-title {
  font-size: 14px;
  line-height: 24px;
}

.bayes-statistics__panel-subtitle {
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 24px;
  white-space: nowrap;
}

.bayes-statistics__pool-header-actions,
.bayes-statistics__header-actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
}

.bayes-statistics__action-btn {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  height: 24px;
  min-height: 24px;
  padding: 3px 6px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-card);
  color: var(--text-primary);
  font-family: inherit;
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  cursor: pointer;
  transition:
    border-color 0.18s ease,
    color 0.18s ease,
    background-color 0.18s ease,
    opacity 0.18s ease;
}

.bayes-statistics__action-btn:hover:not(:disabled) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.bayes-statistics__action-btn:disabled,
.bayes-statistics__range-add:disabled {
  cursor: not-allowed;
  opacity: 0.48;
}

.bayes-statistics__range-add.is-blocked {
  border-color: color-mix(in srgb, #000 72%, var(--border-color));
  background: color-mix(in srgb, #000 78%, var(--bg-input));
  color: var(--text-tertiary);
  cursor: pointer;
  opacity: 1;
}

.bayes-statistics__range-add.is-blocked:hover {
  border-color: color-mix(in srgb, #000 72%, var(--border-color));
  background: color-mix(in srgb, #000 78%, var(--bg-input));
  color: var(--text-tertiary);
}

.bayes-statistics__action-btn--primary {
  color: var(--accent-gold);
  border-color: var(--accent-gold);
}

.bayes-statistics__action-btn--primary:hover:not(:disabled) {
  background: color-mix(in srgb, var(--accent-gold) 14%, transparent);
}

.bayes-statistics__action-btn--cancel {
  color: var(--accent-red);
  border-color: color-mix(in srgb, var(--accent-red) 72%, var(--border-color));
}

.bayes-statistics__action-btn--cancel:hover:not(:disabled),
.bayes-statistics__action-btn--danger:hover:not(:disabled) {
  color: var(--accent-red);
  border-color: var(--accent-red);
  background: color-mix(in srgb, var(--accent-red) 12%, transparent);
}

.bayes-statistics__editor.editing-glow {
  border-color: color-mix(in srgb, var(--accent-gold) 88%, #ffffff 12%);
  border-width: 2px;
  border-style: dashed;
  box-shadow:
    0 0 16px color-mix(in srgb, var(--accent-gold) 68%, transparent),
    0 0 34px color-mix(in srgb, var(--accent-gold) 38%, transparent),
    inset 0 0 16px color-mix(in srgb, var(--accent-gold) 18%, transparent);
  animation: bayes-editor-glow 1.35s infinite ease-in-out;
}

@keyframes bayes-editor-glow {
  0%,
  100% {
    box-shadow:
      0 0 14px color-mix(in srgb, var(--accent-gold) 62%, transparent),
      0 0 28px color-mix(in srgb, var(--accent-gold) 32%, transparent),
      inset 0 0 14px color-mix(in srgb, var(--accent-gold) 16%, transparent);
  }
  50% {
    box-shadow:
      0 0 22px color-mix(in srgb, var(--accent-gold) 78%, transparent),
      0 0 46px color-mix(in srgb, var(--accent-gold) 48%, transparent),
      inset 0 0 20px color-mix(in srgb, var(--accent-gold) 24%, transparent);
  }
}

.bayes-statistics__form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  grid-auto-rows: auto;
  gap: 10px 14px;
}

.bayes-statistics__field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.bayes-statistics__field--nickname {
  grid-column: 1;
  grid-row: 1;
}

.bayes-statistics__field--note {
  grid-column: 2;
  grid-row: 1 / span 2;
  align-self: stretch;
}

.bayes-statistics__field--wide,
.bayes-statistics__range-section {
  grid-column: 1 / -1;
}

.bayes-statistics__prior-row {
  grid-column: 1;
  grid-row: 2;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  min-width: 0;
}

.bayes-statistics__field-label {
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.2;
}

.bayes-statistics__input,
.bayes-statistics__textarea {
  width: 100%;
  min-width: 0;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-primary);
  font: inherit;
  font-size: 12px;
  outline: none;
}

.bayes-statistics__input {
  height: 34px;
  padding: 0 10px;
}

.bayes-statistics__input-unit-wrap {
  position: relative;
  display: block;
  min-width: 0;
}

.bayes-statistics__input--with-unit {
  padding-right: 26px;
}

.bayes-statistics__input-unit {
  position: absolute;
  top: 50%;
  right: 10px;
  color: var(--text-tertiary);
  font-size: 12px;
  line-height: 1;
  pointer-events: none;
  transform: translateY(-50%);
}

.bayes-statistics__textarea {
  flex: 1 1 auto;
  min-height: 98px;
  max-height: none;
  resize: none;
  overflow-y: auto;
  padding: 8px 10px;
  line-height: 1.45;
}

.bayes-statistics__field--note .bayes-statistics__textarea {
  height: 100%;
}

.bayes-statistics__range-section {
  gap: 8px;
}

.bayes-statistics__range-title {
  position: absolute;
  top: -8px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: max-content;
  padding: 0 12px;
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 700;
  line-height: 1.2;
  text-align: center;
}

.bayes-statistics__range-shell {
  position: relative;
  min-width: 0;
  margin-top: 8px;
  padding: 20px 10px 10px;
  border: 1px dashed color-mix(in srgb, var(--border-color) 82%, transparent);
  border-radius: 8px;
}

.bayes-statistics__range-builder {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  align-items: stretch;
  min-width: 0;
}

.bayes-statistics__range-control {
  display: grid;
  grid-template-rows: 15px 40px;
  gap: 5px;
  min-height: 60px;
  margin-bottom: 0;
}

.bayes-statistics__range-control > .bayes-statistics__field-label {
  display: flex;
  align-items: center;
  height: 15px;
  line-height: 1;
}

.bayes-statistics__market-control,
.bayes-statistics__close-loop-control,
.bayes-statistics__pair-input,
.bayes-statistics__pm-input {
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
}

.bayes-statistics__pair-input {
  height: 40px;
  min-height: 40px;
}

.bayes-statistics__market-control,
.bayes-statistics__close-loop-control {
  box-sizing: border-box;
  height: 40px;
  min-height: 40px;
  padding: 3px;
}

.bayes-statistics__range-add {
  min-width: 84px;
  height: 40px;
  min-height: 40px;
  box-sizing: border-box;
  padding-inline: 6px;
  align-self: end;
}

.bayes-statistics__range-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 94px;
  overflow-y: auto;
}

.bayes-statistics__pm-input :deep(.pm-identifier-picker__input-shell) {
  height: 40px;
}

.bayes-statistics__pm-info-text {
  white-space: pre-line;
}

.bayes-statistics__range-chip {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  max-width: 100%;
  min-height: 28px;
  border: 1px solid color-mix(in srgb, #9b6cf0 42%, var(--border-color));
  border-radius: 6px;
  background: color-mix(in srgb, #9b6cf0 8%, var(--bg-input));
  color: var(--text-primary);
  padding: 4px 8px;
  font-size: 12px;
  line-height: 1.2;
  cursor: pointer;
  white-space: nowrap;
}

.bayes-statistics__range-chip-part {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.bayes-statistics__range-chip svg {
  flex: 0 0 auto;
  margin-left: auto;
}

.bayes-statistics__models {
  --account-selector-inline-end-reserve: 0;
}

.bayes-statistics__model-chips {
  align-items: flex-start;
  min-height: 30px;
  padding-right: 0;
}

.bayes-statistics__model-chip {
  border-color: var(--border-color);
  background: var(--bg-input);
  color: var(--text-secondary);
}

.bayes-statistics__model-chip.is-active {
  border-color: color-mix(in srgb, #a77cff 62%, var(--border-color));
  background: color-mix(in srgb, #8a5be8 16%, var(--bg-input));
  color: color-mix(in srgb, #d8c6ff 78%, var(--text-primary));
  font-weight: 700;
}

.bayes-statistics__model-chip.is-selected {
  box-shadow: 0 0 0 0.5px var(--accent-gold);
}

.bayes-statistics__model-chip.is-active.is-selected {
  border-color: var(--accent-gold);
  box-shadow: none;
}

.bayes-statistics__model-chip.is-dragging {
  opacity: 0.5;
}

.bayes-statistics__model-drop-indicator {
  width: 2px;
  height: 22px;
  flex: 0 0 2px;
  margin-bottom: var(--account-selector-row-gap);
  border-radius: 999px;
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
}

.bayes-statistics__model-drop-break {
  width: 100%;
  height: 0;
  flex: 0 0 100%;
}

.bayes-statistics__model-chip--add {
  border-style: dashed;
  color: var(--text-secondary);
  background: transparent;
}

.bayes-statistics__detail-lines {
  --bayes-detail-left-label-width: 72px;
  --bayes-detail-right-label-width: 84px;
  --bayes-detail-label-width: var(--bayes-detail-left-label-width);
  --bayes-detail-label-gap: 5px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.bayes-statistics__detail-line {
  display: grid;
  grid-template-columns: var(--bayes-detail-label-width) minmax(0, 1fr);
  gap: var(--bayes-detail-label-gap);
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.45;
}

.bayes-statistics__detail-line > span,
.bayes-statistics__detail-block > span {
  white-space: nowrap;
}

.bayes-statistics__detail-line strong,
.bayes-statistics__detail-block strong {
  min-width: 0;
  color: var(--text-primary);
  font-weight: 400;
  word-break: break-word;
}

.bayes-statistics__status-value.is-active {
  color: var(--accent-green);
}

.bayes-statistics__status-value.is-inactive {
  color: var(--accent-red);
}

.bayes-statistics__detail-split-row,
.bayes-statistics__detail-prior-row {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(0, 4fr);
  gap: 14px;
}

.bayes-statistics__metric-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.bayes-statistics__detail-block {
  display: grid;
  grid-template-columns: var(--bayes-detail-label-width) minmax(0, 1fr);
  gap: var(--bayes-detail-label-gap);
  align-items: start;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.45;
}

.bayes-statistics__detail-split-row > :first-child,
.bayes-statistics__detail-prior-row > :first-child {
  --bayes-detail-label-width: var(--bayes-detail-left-label-width);
}

.bayes-statistics__detail-split-row > :last-child,
.bayes-statistics__detail-prior-row > :last-child {
  --bayes-detail-label-width: var(--bayes-detail-right-label-width);
}

.bayes-statistics__detail-range-lines {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.bayes-statistics__detail-note {
  white-space: pre-wrap;
}

.bayes-statistics__metric-box {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  min-width: 0;
  padding: 10px;
  border: 1px dashed color-mix(in srgb, var(--border-color) 84%, transparent);
  border-radius: 8px;
  background: color-mix(in srgb, var(--bg-input) 24%, transparent);
}

.bayes-statistics__metric-box span {
  color: var(--text-primary);
  font-size: 12px;
  line-height: 1.2;
}

.bayes-statistics__metric-box strong {
  color: var(--text-primary);
  font-size: 26px;
  font-weight: 800;
  line-height: 1;
}

.bayes-statistics__metric-box strong.is-profit {
  color: var(--accent-green);
}

.bayes-statistics__metric-box strong.is-loss {
  color: var(--accent-red);
}

.bayes-statistics__sample-box {
  display: flex;
  flex-direction: column;
  gap: 8px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: color-mix(in srgb, var(--bg-input) 42%, transparent);
  padding: 10px;
}

.bayes-statistics__sample-box-title {
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 700;
}

.bayes-statistics__sample-table-wrap,
.bayes-statistics__pool-table-wrap {
  max-height: 300px;
  overflow: auto;
  border: none;
  border-radius: 0;
  background: transparent;
}

.bayes-statistics__pool-table-wrap {
  max-height: 520px;
}

.bayes-statistics__sample-table,
.bayes-statistics__pool-table {
  --bayes-data-column-width: 70px;
  --bayes-action-column-width: 42px;
  --bayes-pool-action-column-width: 62px;
  --bayes-sticky-mask-width: 12px;
  display: flex;
  flex-direction: column;
  gap: 7px;
  width: max-content;
  min-width: 100%;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.35;
}

.bayes-statistics__pool-table {
  --bayes-refs-column-width: 70px;
  min-width: 100%;
}

.bayes-statistics__sample-table-row,
.bayes-statistics__pool-table-row {
  display: grid;
  align-items: stretch;
  min-height: 34px;
  border: none;
}

.bayes-statistics__sample-table-row {
  grid-template-columns: repeat(5, minmax(var(--bayes-data-column-width), 1fr)) repeat(2, var(--bayes-action-column-width));
}

.bayes-statistics__pool-table-row {
  grid-template-columns:
    repeat(6, minmax(var(--bayes-data-column-width), 1fr))
    var(--bayes-refs-column-width)
    var(--bayes-pool-action-column-width);
}

.bayes-statistics__sample-table-row--header,
.bayes-statistics__pool-table-row--header {
  position: sticky;
  top: 0;
  z-index: 4;
  min-height: 32px;
  background: var(--bg-card);
  color: var(--text-primary);
  font-weight: 700;
}

.bayes-statistics__sample-table-cell,
.bayes-statistics__pool-table-cell {
  display: flex;
  align-items: center;
  min-width: 0;
  padding: 6px 7px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bayes-statistics__sample-table-cell--action,
.bayes-statistics__pool-table-cell--action {
  justify-content: center;
  padding: 0;
  background: var(--bg-card);
  overflow: visible;
  color: var(--text-primary);
}

.bayes-statistics__sample-table-cell--jump,
.bayes-statistics__sample-table-cell--remove,
.bayes-statistics__pool-table-cell--action {
  position: sticky;
  z-index: 3;
}

.bayes-statistics__sample-table-cell--jump {
  right: var(--bayes-action-column-width);
  box-shadow: calc(-1 * var(--bayes-sticky-mask-width)) 0 0 var(--bg-card);
}

.bayes-statistics__sample-table-cell--remove,
.bayes-statistics__pool-table-cell--action {
  right: 0;
}

.bayes-statistics__pool-table-cell--action {
  box-shadow: calc(-1 * var(--bayes-sticky-mask-width)) 0 0 var(--bg-card);
}

.bayes-statistics__sample-table-row--header .bayes-statistics__sample-table-cell--action,
.bayes-statistics__pool-table-row--header .bayes-statistics__pool-table-cell--action {
  z-index: 5;
}

.bayes-statistics__pool-table-cell--refs {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  gap: 2px;
  color: color-mix(in srgb, #c5a9ff 70%, var(--text-primary));
}

.bayes-statistics__pool-table-cell--refs span {
  white-space: nowrap;
}

.bayes-statistics__number-tooltip-wrap {
  display: inline-flex;
  align-items: center;
  min-width: 0;
  max-width: 100%;
  cursor: default;
}

.bayes-statistics__copy-instrument {
  min-width: 0;
  width: 100%;
  padding: 0;
  border: none;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
  transition:
    color 0.16s ease,
    transform 0.12s ease;
}

.bayes-statistics__copy-instrument:hover {
  color: var(--accent-gold);
}

.bayes-statistics__copy-instrument:active {
  transform: translateY(1px) scale(0.99);
}

.bayes-statistics__table-icon-btn,
.bayes-statistics__sample-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: color 0.18s ease, opacity 0.18s ease;
}

.bayes-statistics__table-icon-btn svg {
  width: 15px;
  height: 15px;
}

.bayes-statistics__sample-toggle svg {
  width: 15px;
  height: 15px;
}

.bayes-statistics__sample-toggle svg path {
  stroke-width: 2.4;
}

.bayes-statistics__reference-remove-icon {
  transform: rotate(-45deg);
  transform-origin: center;
}

.bayes-statistics__table-icon-btn--jump:hover {
  color: #4da3ff;
}

.bayes-statistics__table-icon-btn--remove:hover {
  color: var(--accent-red);
}

.bayes-statistics__sample-toggle {
  font-size: 15px;
  font-weight: 900;
}

.bayes-statistics__sample-toggle.is-referenced {
  opacity: 0.62;
  color: var(--text-tertiary);
}

.bayes-statistics__sample-toggle:hover {
  color: var(--accent-gold);
}

.bayes-statistics__sample-toggle.is-referenced:hover {
  color: var(--accent-red);
}

.bayes-statistics__sample-toggle-wrap {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.bayes-statistics__action-placeholder {
  color: var(--text-tertiary);
  font-size: 12px;
}

.bayes-statistics__pool-table-row.is-jump-highlighted {
  background: color-mix(in srgb, var(--accent-gold) 12%, transparent);
  outline: 1px solid color-mix(in srgb, var(--accent-gold) 68%, transparent);
  outline-offset: -1px;
}

.bayes-statistics__pool-table-row.is-jump-highlighted .bayes-statistics__pool-table-cell--action {
  background: var(--bg-card);
  box-shadow:
    calc(-1 * var(--bayes-sticky-mask-width)) 0 0 var(--bg-card),
    inset 1px 0 0 color-mix(in srgb, var(--bg-card) 86%, transparent);
}

.bayes-statistics__table-empty {
  min-width: 100%;
}

.bayes-statistics__empty,
.bayes-statistics__error {
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.4;
  padding: 10px;
}

.bayes-statistics__error {
  color: var(--accent-red);
  border: 1px solid color-mix(in srgb, var(--accent-red) 40%, var(--border-color));
  border-radius: 7px;
  background: color-mix(in srgb, var(--accent-red) 8%, var(--bg-input));
}

.is-profit {
  color: var(--accent-green);
}

.is-loss {
  color: var(--accent-red);
}

@media (max-width: 1100px) {
  .bayes-statistics__range-add {
    width: 100%;
  }
}

@media (max-width: 760px) {
  .bayes-statistics__panel-header,
  .bayes-statistics__editor-header {
    align-items: flex-start;
    flex-direction: column;
  }

  .bayes-statistics__pool-header-actions,
  .bayes-statistics__header-actions {
    width: 100%;
    justify-content: flex-end;
  }

  .bayes-statistics__form-grid,
  .bayes-statistics__detail-split-row,
  .bayes-statistics__detail-prior-row,
  .bayes-statistics__metric-row {
    grid-template-columns: 1fr;
  }

  .bayes-statistics__field--nickname,
  .bayes-statistics__field--note,
  .bayes-statistics__prior-row {
    grid-column: 1;
    grid-row: auto;
  }

  .bayes-statistics__prior-row,
  .bayes-statistics__range-builder {
    grid-template-columns: 1fr;
  }

  .bayes-statistics__detail-line,
  .bayes-statistics__detail-block {
    grid-template-columns: var(--bayes-detail-label-width) minmax(0, 1fr);
    gap: 6px;
  }
}
</style>
