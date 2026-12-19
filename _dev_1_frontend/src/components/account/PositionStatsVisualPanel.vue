<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import { tGlobal } from '@/i18n'
import {
  createLooseVerticalDragWindowController,
  resolveLooseVerticalDropTarget,
} from '@/composables/shared/useLooseVerticalDragDrop'
import {
  SETTINGS_SECTION_ID_ORDER_DATA,
  SETTINGS_SECTION_ID_POSITION_DATA,
  SETTINGS_SECTION_ID_SUBSCRIPTION_DATA,
} from '@/constants/user/settingsSections'
import PositionStatsAssetFilterModal from '@/components/account/PositionStatsAssetFilterModal.vue'
import TooltipJumpButton from '@/components/shared/TooltipJumpButton.vue'

const POSITION_STATS_VISUAL_SCOPE_ALL = 'ALL'
const POSITION_STATS_VISUAL_SCOPE_CHECKED = 'CHECKED'
const POSITION_STATS_ASSET_FILTER_MODE_BLACKLIST = 'blacklist'
const POSITION_STATS_ASSET_FILTER_MODE_WHITELIST = 'whitelist'
const POSITION_STATS_ASSET_FILTER_MODES = Object.freeze([
  POSITION_STATS_ASSET_FILTER_MODE_BLACKLIST,
  POSITION_STATS_ASSET_FILTER_MODE_WHITELIST,
])
const POSITION_STATS_VISUAL_METRIC_KEYS = Object.freeze([
  'netAsset',
  'remainingLiquidity',
  'grossExposure',
  'netExposure',
  'leverage',
  'futuresMarginUsed',
  'openOrderFundsUsed',
  'positionCount',
  'pnl',
  'profitLossRatio',
])
const POSITION_STATS_VISUAL_METRIC_KEY_SET = new Set(POSITION_STATS_VISUAL_METRIC_KEYS)
const POSITION_STATS_VISUAL_METRICS_DRAG_DATA_KEY =
  'application/x-position-stats-visual-metric-key'
const POSITION_STATS_NET_ASSET_LABEL_KEYS = Object.freeze([
  'ui.app.text.position_stats_visual_metric_net_asset',
  'ui.app.text.position_stats_visual_metric_total_equity',
])
const POSITION_STATS_DEFAULT_NET_ASSET_LABEL_KEY = POSITION_STATS_NET_ASSET_LABEL_KEYS[0]
const POSITION_STATS_TOTAL_EQUITY_LABEL_KEY = POSITION_STATS_NET_ASSET_LABEL_KEYS[1]
const POSITION_STATS_HIDDEN_SMALL_SECTION_ID = '__position-stats-hidden-small-section__'
const POSITION_STATS_CUSTOM_SECTION_ID = '__position-stats-custom-section__'
const POSITION_STATS_EXPOSURE_UNIT = 'USDC'
const ASSET_CLASS_CRYPTO = 'CRYPTO'
const ASSET_CLASS_TRADFI = 'TRADFI'
const ASSET_CLASS_PREDICTION_MARKET = 'PREDICTION_MARKET'
const STABLECOIN_VALUE_SCOPE_USDC = 'usdc'
const STABLECOIN_VALUE_SCOPE_USDC_USDT = 'usdc_usdt'
const STABLECOIN_VALUE_SCOPE_MAINSTREAM = 'mainstream_stablecoins'
const POSITION_STATS_FIAT_VALUE_SYMBOLS = Object.freeze([
  'USD',
  'EUR',
  'BRL',
  'TRY',
  'AED',
  'PLN',
  'ARS',
  'AUD',
  'COP',
  'GBP',
  'IDR',
  'KZT',
  'MXN',
  'SGD',
  'UAH',
  'ZAR',
  'JPY',
])
const STABLECOIN_VALUE_SCOPE_SEQUENCE = Object.freeze([
  STABLECOIN_VALUE_SCOPE_USDC,
  STABLECOIN_VALUE_SCOPE_USDC_USDT,
  STABLECOIN_VALUE_SCOPE_MAINSTREAM,
])
const STABLECOIN_VALUE_SCOPE_SYMBOLS = Object.freeze({
  [STABLECOIN_VALUE_SCOPE_USDC]: new Set(['USDC', ...POSITION_STATS_FIAT_VALUE_SYMBOLS]),
  [STABLECOIN_VALUE_SCOPE_USDC_USDT]: new Set(['USDC', 'USDT', ...POSITION_STATS_FIAT_VALUE_SYMBOLS]),
  [STABLECOIN_VALUE_SCOPE_MAINSTREAM]: new Set([
    'USDC',
    'USDT',
    'BFUSD',
    'DAI',
    'USDS',
    'USD1',
    'USDE',
    'PYUSD',
    'USDG',
    'RLUSD',
    'USDD',
    'U',
    'TUSD',
    'FDUSD',
    'USAT',
    'USDH',
    'GHO',
    ...POSITION_STATS_FIAT_VALUE_SYMBOLS,
  ]),
})
const POSITION_STATS_VALUE_SYMBOL_QUOTE_SUFFIXES = Object.freeze([
  'USDT',
  'USDC',
  'USDE',
  'FDUSD',
  'USDH',
  'EUR',
  'USD',
  'BRL',
  'TRY',
  'AED',
  'PLN',
  'ARS',
  'AUD',
  'COP',
  'GBP',
  'IDR',
  'KZT',
  'MXN',
  'SGD',
  'UAH',
  'ZAR',
  'JPY',
])
const TAU = Math.PI * 2
const CHART_COLORS = Object.freeze([
  '#3b82f6',
  '#f59e0b',
  '#22c55e',
  '#ec4899',
  '#8b5cf6',
  '#06b6d4',
  '#f97316',
  '#84cc16',
  '#60a5fa',
  '#fb7185',
  '#a78bfa',
  '#14b8a6',
])
const CHART_SIZE = 176
const CHART_CENTER_X = CHART_SIZE / 2
const CHART_TOP_OFFSET = 8
const CHART_OUTER_RADIUS = 99.2
const CHART_INNER_RADIUS = 60.8
const CHART_CENTER_Y = CHART_TOP_OFFSET + CHART_OUTER_RADIUS
const CHART_ACTIVE_OUTER_EXTENSION = 8
const CHART_TRACK_STROKE_WIDTH = CHART_OUTER_RADIUS - CHART_INNER_RADIUS

const props = defineProps({
  sections: {
    type: Array,
    default: () => [],
  },
  aggregationDegree: {
    type: String,
    default: 'low',
  },
  aggregationDegreeOptions: {
    type: Array,
    default: () => [],
  },
  aggregationDegreeSelectValue: {
    type: String,
    default: 'low',
  },
  aggregationDegreeSaving: {
    type: Boolean,
    default: false,
  },
  stablecoinValueScope: {
    type: String,
    default: STABLECOIN_VALUE_SCOPE_USDC,
  },
  stablecoinValueScopeSelectValue: {
    type: String,
    default: STABLECOIN_VALUE_SCOPE_USDC,
  },
  stablecoinValueScopeSaving: {
    type: Boolean,
    default: false,
  },
  chartStablecoinValueShareSelectValue: {
    type: Boolean,
    default: true,
  },
  chartStablecoinValueShareSaving: {
    type: Boolean,
    default: false,
  },
  equitySnapshotChartVisible: {
    type: Boolean,
    default: true,
  },
  equitySnapshotChartVisibleSaving: {
    type: Boolean,
    default: false,
  },
  visualScope: {
    type: String,
    default: POSITION_STATS_VISUAL_SCOPE_ALL,
  },
  visualScopeSaving: {
    type: Boolean,
    default: false,
  },
  accountOptions: {
    type: Array,
    default: () => [],
  },
  assetFilter: {
    type: Object,
    default: () => ({}),
  },
  assetFilterSaving: {
    type: Boolean,
    default: false,
  },
  visualMetricsLayout: {
    type: Array,
    default: () => [],
  },
  visualMetricsLayoutSaving: {
    type: Boolean,
    default: false,
  },
  hiddenSmallLabel: {
    type: String,
    default: '',
  },
  hiddenSmallLabelTooltip: {
    type: String,
    default: '',
  },
  hiddenSmallThresholdDraft: {
    type: [String, Number],
    default: '',
  },
  hiddenSmallThresholdPlaceholder: {
    type: [String, Number],
    default: '',
  },
  hiddenSmallThresholdSaving: {
    type: Boolean,
    default: false,
  },
  canSaveHiddenSmallThreshold: {
    type: Boolean,
    default: false,
  },
  addSectionSaving: {
    type: Boolean,
    default: false,
  },
  bulkCheckSaving: {
    type: Boolean,
    default: false,
  },
  repartitionSaving: {
    type: Boolean,
    default: false,
  },
  sortSaving: {
    type: Boolean,
    default: false,
  },
  runtimeErrorText: {
    type: String,
    default: '',
  },
})

const emit = defineEmits([
  'change-aggregation-degree',
  'change-stablecoin-value-scope',
  'change-chart-stablecoin-value-share',
  'change-equity-snapshot-chart-visible',
  'change-visual-scope',
  'change-asset-filter',
  'change-visual-metrics-layout',
  'open-settings-section',
  'input-hidden-small-threshold',
  'focus-hidden-small-threshold',
  'blur-hidden-small-threshold',
  'save-hidden-small-threshold',
  'add-section',
  'check-all',
  'uncheck-all',
  'repartition-by-market-tag',
  'sort-by-abs-exposure',
])

const hoveredSliceKey = ref('')
const visualScopeDraft = ref(normalizeVisualScope(props.visualScope))
const visualMetricsEditing = ref(false)
const visualMetricsDraftLayout = ref(normalizeVisualMetricsLayout(props.visualMetricsLayout))
const visualMetricsOptimisticLayout = ref(null)
const visualMetricsUnsavedDirty = ref(false)
const visualMetricsSessionChanged = ref(false)
const visualMetricDraggingKey = ref('')
const visualMetricDragOverKey = ref('')
const visualMetricDragOverPlacement = ref('after')
const visualMetricsGlassRef = ref(null)
const visualMetricsListRef = ref(null)
const visualMetricsBaselineListRef = ref(null)
const liquidityFlaskClipId = useId()
const visualMetricsExtraHeight = ref(0)
const visualMetricsBaselineListMinHeight = ref(0)
const aggregationDropdownOpen = ref(false)
const aggregationDropdownRef = ref(null)
const assetFilterModalOpen = ref(false)
const assetFilterSubmittedSignature = ref('')
const visualInfoButtonRef = ref(null)
const visualInfoTooltipRef = ref(null)
const metricInfoTooltip = ref({
  visible: false,
  text: '',
  left: 0,
  top: 0,
})
const aggregationOptionTooltip = ref({
  visible: false,
  titleSegments: [],
  descSegments: [],
  left: 0,
  top: 0,
})
const metricActionTooltip = ref({
  visible: false,
  text: '',
  left: 0,
  top: 0,
})
const visualInfoTooltip = ref({
  visible: false,
  left: 0,
  top: 0,
})
let visualInfoHideTimer = null
let visualMetricsMeasureFrame = null
const visualMetricsDragWindowController = createLooseVerticalDragWindowController({
  isActive: () => visualMetricsEditing.value && Boolean(visualMetricDraggingKey.value),
  onDragOver: handleVisualMetricWindowDragOver,
  onDrop: handleVisualMetricWindowDrop,
  onDragEnd: () => clearVisualMetricDragState(),
})

watch(
  () => props.visualScope,
  (nextScope) => {
    if (visualMetricsEditing.value) return
    visualScopeDraft.value = normalizeVisualScope(nextScope)
  },
)

watch(
  () => props.visualMetricsLayout,
  (nextLayout) => {
    if (
      visualMetricsOptimisticLayout.value &&
      visualMetricsLayoutSignature(nextLayout) === visualMetricsLayoutSignature(visualMetricsOptimisticLayout.value)
    ) {
      visualMetricsOptimisticLayout.value = null
      visualMetricsUnsavedDirty.value = false
    }
    if (visualMetricsEditing.value) return
    if (visualMetricsOptimisticLayout.value) return
    visualMetricsDraftLayout.value = normalizeVisualMetricsLayout(nextLayout)
  },
  { deep: true },
)

watch(
  () => props.visualMetricsLayoutSaving,
  (saving) => {
    if (saving || !visualMetricsOptimisticLayout.value) return
    const optimisticLayout = normalizeVisualMetricsLayout(visualMetricsOptimisticLayout.value)
    visualMetricsOptimisticLayout.value = null
    if (visualMetricsEditing.value) {
      visualMetricsDraftLayout.value = optimisticLayout
      visualMetricsUnsavedDirty.value = true
      return
    }
    if (!visualMetricsEditing.value) {
      visualMetricsDraftLayout.value = normalizeVisualMetricsLayout(props.visualMetricsLayout)
    }
  },
)

watch(
  () => [props.assetFilterSaving, props.assetFilter],
  closeAssetFilterModalAfterSaved,
  { deep: true },
)

onMounted(() => {
  document.addEventListener('pointerdown', handleDocumentPointerDown, true)
  window.addEventListener('keydown', handleWindowKeydown)
  window.addEventListener('beforeunload', handleBeforeUnload)
  window.addEventListener('resize', scheduleVisualMetricsMeasurement)
  scheduleVisualMetricsMeasurement()
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', handleDocumentPointerDown, true)
  window.removeEventListener('keydown', handleWindowKeydown)
  window.removeEventListener('beforeunload', handleBeforeUnload)
  window.removeEventListener('resize', scheduleVisualMetricsMeasurement)
  visualMetricsDragWindowController.stop()
  if (visualMetricsMeasureFrame) {
    window.cancelAnimationFrame(visualMetricsMeasureFrame)
    visualMetricsMeasureFrame = null
  }
  clearVisualInfoHideTimer()
})

function resolveUiText(key) {
  const translated = tGlobal(key)
  return translated && translated !== key ? translated : ''
}

function normalizeAssetFilterMode(value) {
  const normalized = String(value || '').trim().toLowerCase()
  return POSITION_STATS_ASSET_FILTER_MODES.includes(normalized)
    ? normalized
    : POSITION_STATS_ASSET_FILTER_MODE_BLACKLIST
}

function normalizeAssetFilterItems(items) {
  const rows = []
  const seen = new Set()
  ;(Array.isArray(items) ? items : []).forEach((item) => {
    const accountId = String(item?.account_id || item?.accountId || '').trim()
    const symbol = String(item?.symbol || '').trim().slice(0, 128)
    if (!accountId || !symbol) return
    const key = `${accountId}\u0000${symbol.toLocaleLowerCase()}`
    if (seen.has(key)) return
    seen.add(key)
    rows.push({ account_id: accountId, symbol })
  })
  return rows
}

function normalizeAssetFilter(value) {
  const source = value && typeof value === 'object' ? value : {}
  return {
    mode: normalizeAssetFilterMode(source.mode),
    blacklist: normalizeAssetFilterItems(source.blacklist),
    whitelist: normalizeAssetFilterItems(source.whitelist),
  }
}

function assetFilterSignature(value) {
  return JSON.stringify(normalizeAssetFilter(value))
}

const assetFilterEmpty = computed(() => {
  const filter = normalizeAssetFilter(props.assetFilter)
  return filter.blacklist.length === 0 && filter.whitelist.length === 0
})

function openAssetFilterModal() {
  assetFilterSubmittedSignature.value = ''
  assetFilterModalOpen.value = true
}

function closeAssetFilterModal() {
  assetFilterSubmittedSignature.value = ''
  assetFilterModalOpen.value = false
}

function saveAssetFilter(nextFilter) {
  const normalizedFilter = normalizeAssetFilter(nextFilter)
  assetFilterSubmittedSignature.value = assetFilterSignature(normalizedFilter)
  emit('change-asset-filter', normalizedFilter)
}

function closeAssetFilterModalAfterSaved() {
  if (!assetFilterModalOpen.value || !assetFilterSubmittedSignature.value || props.assetFilterSaving) return
  if (assetFilterSignature(props.assetFilter) !== assetFilterSubmittedSignature.value) {
    assetFilterSubmittedSignature.value = ''
    return
  }
  closeAssetFilterModal()
}

function normalizeVisualMetricsLayout(layout) {
  const normalizedRows = []
  const seen = new Set()
  const sourceLayout = Array.isArray(layout) ? layout : []
  sourceLayout.forEach((item) => {
    const key = String(item?.key || '').trim()
    if (!POSITION_STATS_VISUAL_METRIC_KEY_SET.has(key) || seen.has(key)) return
    seen.add(key)
    const normalizedItem = {
      key,
      visible: item?.visible !== false,
    }
    if (key === 'netAsset') {
      normalizedItem.netAssetLabelKey = normalizeNetAssetLabelKey(item?.netAssetLabelKey)
    }
    normalizedRows.push(normalizedItem)
  })
  POSITION_STATS_VISUAL_METRIC_KEYS.forEach((key) => {
    if (seen.has(key)) return
    const normalizedItem = { key, visible: true }
    if (key === 'netAsset') normalizedItem.netAssetLabelKey = POSITION_STATS_DEFAULT_NET_ASSET_LABEL_KEY
    normalizedRows.push(normalizedItem)
  })
  return normalizedRows
}

function normalizeNetAssetLabelKey(labelKey) {
  const key = String(labelKey || '').trim()
  return POSITION_STATS_NET_ASSET_LABEL_KEYS.includes(key) ? key : POSITION_STATS_DEFAULT_NET_ASSET_LABEL_KEY
}

function visualMetricsLayoutSignature(layout) {
  return normalizeVisualMetricsLayout(layout)
    .map((item) => `${item.key}:${item.visible ? '1' : '0'}:${item.netAssetLabelKey || ''}`)
    .join('|')
}

function emitVisualMetricsLayoutChange(layout = visualMetricsDraftLayout.value) {
  emit('change-visual-metrics-layout', normalizeVisualMetricsLayout(layout))
}

function startVisualMetricsEdit() {
  visualMetricsDraftLayout.value = normalizeVisualMetricsLayout(
    visualMetricsOptimisticLayout.value || props.visualMetricsLayout,
  )
  visualScopeDraft.value = normalizeVisualScope(props.visualScope)
  visualMetricsUnsavedDirty.value = false
  visualMetricsEditing.value = true
}

function stopVisualMetricsEdit({ discard = false } = {}) {
  if (discard) {
    visualMetricsDraftLayout.value = normalizeVisualMetricsLayout(
      visualMetricsOptimisticLayout.value || props.visualMetricsLayout,
    )
    visualMetricsOptimisticLayout.value = null
    visualScopeDraft.value = normalizeVisualScope(props.visualScope)
  }
  visualMetricsUnsavedDirty.value = false
  visualMetricsSessionChanged.value = false
  visualMetricsEditing.value = false
  clearVisualMetricDragState()
}

function saveVisualMetricsEdit() {
  if (!visualMetricsEditing.value) return
  const savedLayout = normalizeVisualMetricsLayout(visualMetricsDraftLayout.value)
  if (visualMetricsUnsavedDirty.value) {
    visualMetricsOptimisticLayout.value = savedLayout
    emitVisualMetricsLayoutChange(savedLayout)
  }
  if (visualScopeDirty.value) {
    emit('change-visual-scope', normalizeVisualScope(visualScopeDraft.value))
  }
  stopVisualMetricsEdit()
}

function cancelVisualMetricsEdit() {
  if (!visualMetricsEditing.value) return
  stopVisualMetricsEdit({ discard: true })
}

function requestStopVisualMetricsEdit() {
  if (!visualMetricsEditing.value) return
  if (!visualMetricsEditDirty.value) {
    stopVisualMetricsEdit()
    return
  }
  const shouldSave = window.confirm(resolveUiText('ui.app.text.position_stats_visual_metrics_edit_save_confirm'))
  if (shouldSave) {
    saveVisualMetricsEdit()
    return
  }
  cancelVisualMetricsEdit()
}

function toggleVisualMetricsEdit() {
  if ((props.visualMetricsLayoutSaving || props.visualScopeSaving) && !visualMetricsEditing.value) return
  if (visualMetricsEditing.value) {
    requestStopVisualMetricsEdit()
    return
  }
  startVisualMetricsEdit()
}

function handleWindowKeydown(event) {
  if (event?.key !== 'Escape' || !visualMetricsEditing.value) return
  event.preventDefault()
  requestStopVisualMetricsEdit()
}

function handleBeforeUnload(event) {
  if (!visualMetricsEditing.value) return
  if (!visualMetricsSessionChanged.value && !props.visualMetricsLayoutSaving && !props.visualScopeSaving) return
  event.preventDefault()
  event.returnValue = ''
}

function clearVisualMetricDragState() {
  visualMetricDraggingKey.value = ''
  visualMetricDragOverKey.value = ''
  visualMetricDragOverPlacement.value = 'after'
  visualMetricsDragWindowController.stop()
}

function updateVisualMetricsDraft(nextLayout, { persist = false } = {}) {
  visualMetricsDraftLayout.value = normalizeVisualMetricsLayout(nextLayout)
  if (!persist) {
    visualMetricsUnsavedDirty.value = true
    visualMetricsSessionChanged.value = true
    return
  }
  visualMetricsUnsavedDirty.value = false
  visualMetricsSessionChanged.value = true
  visualMetricsOptimisticLayout.value = normalizeVisualMetricsLayout(visualMetricsDraftLayout.value)
  emitVisualMetricsLayoutChange(visualMetricsDraftLayout.value)
}

function toggleVisualMetricVisible(metricKey) {
  if (!visualMetricsEditing.value) return
  const targetKey = String(metricKey || '').trim()
  const nextLayout = normalizeVisualMetricsLayout(visualMetricsDraftLayout.value).map((item) =>
    item.key === targetKey ? { ...item, visible: !item.visible } : item,
  )
  updateVisualMetricsDraft(nextLayout)
}

function toggleNetAssetMetricLabel() {
  if (!visualMetricsEditing.value) return
  const nextLayout = normalizeVisualMetricsLayout(visualMetricsDraftLayout.value).map((item) => {
    if (item.key !== 'netAsset') return item
    const currentKey = normalizeNetAssetLabelKey(item.netAssetLabelKey)
    return {
      ...item,
      netAssetLabelKey:
        currentKey === POSITION_STATS_TOTAL_EQUITY_LABEL_KEY
          ? POSITION_STATS_DEFAULT_NET_ASSET_LABEL_KEY
          : POSITION_STATS_TOTAL_EQUITY_LABEL_KEY,
    }
  })
  updateVisualMetricsDraft(nextLayout)
}

function handleVisualMetricDragStart(metricKey, event) {
  if (!visualMetricsEditing.value) return
  const targetKey = String(metricKey || '').trim()
  if (!POSITION_STATS_VISUAL_METRIC_KEY_SET.has(targetKey)) return
  visualMetricDraggingKey.value = targetKey
  visualMetricsDragWindowController.start()
  if (event?.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.setData(POSITION_STATS_VISUAL_METRICS_DRAG_DATA_KEY, targetKey)
  }
}

function handleVisualMetricDragOver(metricKey, event) {
  if (!visualMetricsEditing.value || !visualMetricDraggingKey.value) return
  const targetKey = String(metricKey || '').trim()
  if (!POSITION_STATS_VISUAL_METRIC_KEY_SET.has(targetKey) || targetKey === visualMetricDraggingKey.value) return
  event.preventDefault()
  const rect = event.currentTarget?.getBoundingClientRect?.()
  const placement = rect && event.clientY < rect.top + rect.height / 2 ? 'before' : 'after'
  visualMetricDragOverKey.value = targetKey
  visualMetricDragOverPlacement.value = placement
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
}

function handleVisualMetricListDragOver(event) {
  if (!visualMetricsEditing.value || !visualMetricDraggingKey.value) return
  const resolvedTarget = resolveVisualMetricDropTargetFromListEvent(event)
  if (!resolvedTarget) {
    if (
      visualMetricDragOverKey.value &&
      POSITION_STATS_VISUAL_METRIC_KEY_SET.has(visualMetricDragOverKey.value)
    ) {
      event.preventDefault()
      if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
    }
    return
  }
  event.preventDefault()
  visualMetricDragOverKey.value = resolvedTarget.targetKey
  visualMetricDragOverPlacement.value = resolvedTarget.placement
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
}

function handleVisualMetricDrop(metricKey, event) {
  if (!visualMetricsEditing.value) return
  event.preventDefault()
  const sourceKey =
    visualMetricDraggingKey.value ||
    String(event?.dataTransfer?.getData(POSITION_STATS_VISUAL_METRICS_DRAG_DATA_KEY) || '').trim()
  let targetKey = String(metricKey || '').trim()
  if (
    (!POSITION_STATS_VISUAL_METRIC_KEY_SET.has(targetKey) || targetKey === sourceKey) &&
    visualMetricDragOverKey.value &&
    visualMetricDragOverKey.value !== sourceKey &&
    POSITION_STATS_VISUAL_METRIC_KEY_SET.has(visualMetricDragOverKey.value)
  ) {
    targetKey = visualMetricDragOverKey.value
  }
  if (
    !POSITION_STATS_VISUAL_METRIC_KEY_SET.has(sourceKey) ||
    !POSITION_STATS_VISUAL_METRIC_KEY_SET.has(targetKey) ||
    sourceKey === targetKey
  ) {
    clearVisualMetricDragState()
    return
  }
  const sourceLayout = normalizeVisualMetricsLayout(visualMetricsDraftLayout.value)
  const movingItem = sourceLayout.find((item) => item.key === sourceKey)
  if (!movingItem) {
    clearVisualMetricDragState()
    return
  }
  const nextLayout = sourceLayout.filter((item) => item.key !== sourceKey)
  const targetIndex = nextLayout.findIndex((item) => item.key === targetKey)
  const insertIndex =
    targetIndex < 0
      ? nextLayout.length
      : targetIndex + (visualMetricDragOverPlacement.value === 'before' ? 0 : 1)
  nextLayout.splice(insertIndex, 0, movingItem)
  updateVisualMetricsDraft(nextLayout)
  clearVisualMetricDragState()
}

function handleVisualMetricListDrop(event) {
  if (!visualMetricsEditing.value) return
  const resolvedTarget =
    visualMetricDragOverKey.value && POSITION_STATS_VISUAL_METRIC_KEY_SET.has(visualMetricDragOverKey.value)
      ? {
          targetKey: visualMetricDragOverKey.value,
          placement: visualMetricDragOverPlacement.value,
        }
      : resolveVisualMetricDropTargetFromListEvent(event)
  if (!resolvedTarget) {
    clearVisualMetricDragState()
    return
  }
  visualMetricDragOverKey.value = resolvedTarget.targetKey
  visualMetricDragOverPlacement.value = resolvedTarget.placement
  handleVisualMetricDrop(resolvedTarget.targetKey, event)
}

function resolveVisualMetricDropTargetFromListEvent(event) {
  return resolveVisualMetricDropTarget(Number(event?.clientY))
}

function resolveVisualMetricDropTarget(clientY) {
  const sourceKey = String(visualMetricDraggingKey.value || '').trim()
  const match = resolveLooseVerticalDropTarget({
    containerEl: visualMetricsListRef.value,
    itemSelector: '.position-stats-visual__metric-item',
    sourceId: sourceKey,
    clientY,
    getItemId: (element) => element?.dataset?.visualMetricKey,
    allowItem: ({ targetId }) => POSITION_STATS_VISUAL_METRIC_KEY_SET.has(targetId),
  })
  if (!match) return null
  return {
    targetKey: match.targetId,
    placement: match.placement,
  }
}

function updateVisualMetricDragTargetFromClientY(clientY) {
  const resolvedTarget = resolveVisualMetricDropTarget(clientY)
  if (!resolvedTarget) return false
  visualMetricDragOverKey.value = resolvedTarget.targetKey
  visualMetricDragOverPlacement.value = resolvedTarget.placement
  return true
}

function handleVisualMetricWindowDragOver(event) {
  return updateVisualMetricDragTargetFromClientY(Number(event?.clientY))
}

function handleVisualMetricWindowDrop(event) {
  const resolvedTarget =
    updateVisualMetricDragTargetFromClientY(Number(event?.clientY)) ||
    Boolean(visualMetricDragOverKey.value)
  if (!resolvedTarget || !visualMetricDragOverKey.value) return false
  handleVisualMetricDrop(visualMetricDragOverKey.value, event)
  return true
}

const AGGREGATION_DEGREE_TOOLTIP_META = Object.freeze({
  low: {
    titleKey: 'ui.app.text.position_stats_aggregation_degree_low_tooltip_title',
    descKey: 'ui.app.text.position_stats_aggregation_degree_low_tooltip_desc',
    highlightKeys: ['ui.app.text.position_stats_aggregation_degree_highlight_cross_exchange'],
  },
  medium: {
    titleKey: 'ui.app.text.position_stats_aggregation_degree_medium_tooltip_title',
    descKey: 'ui.app.text.position_stats_aggregation_degree_medium_tooltip_desc',
    highlightKeys: [
      'ui.app.text.position_stats_aggregation_degree_highlight_cross_exchange',
      'ui.app.text.position_stats_aggregation_degree_highlight_all_directions',
    ],
  },
  high: {
    titleKey: 'ui.app.text.position_stats_aggregation_degree_high_tooltip_title',
    descKey: 'ui.app.text.position_stats_aggregation_degree_high_tooltip_desc',
    highlightKeys: [
      'ui.app.text.position_stats_aggregation_degree_highlight_cross_exchange',
      'ui.app.text.position_stats_aggregation_degree_highlight_all_asset_classes',
      'ui.app.text.position_stats_aggregation_degree_highlight_all_symbols',
      'ui.app.text.position_stats_aggregation_degree_highlight_all_directions',
    ],
  },
  maximum: {
    titleKey: 'ui.app.text.position_stats_aggregation_degree_maximum_tooltip_title',
    descKey: 'ui.app.text.position_stats_aggregation_degree_maximum_tooltip_desc',
    highlightKeys: [
      'ui.app.text.position_stats_aggregation_degree_highlight_cross_exchange',
      'ui.app.text.position_stats_aggregation_degree_highlight_all_asset_classes',
      'ui.app.text.position_stats_aggregation_degree_highlight_all_market_types',
      'ui.app.text.position_stats_aggregation_degree_highlight_all_symbols',
      'ui.app.text.position_stats_aggregation_degree_highlight_all_directions',
    ],
  },
})

function normalizeVisualScope(value) {
  return String(value || '').trim().toUpperCase() === POSITION_STATS_VISUAL_SCOPE_CHECKED
    ? POSITION_STATS_VISUAL_SCOPE_CHECKED
    : POSITION_STATS_VISUAL_SCOPE_ALL
}

function normalizeAggregationDegree(value) {
  const normalized = String(value || '')
    .trim()
    .toLowerCase()
  return ['low', 'medium', 'high', 'maximum'].includes(normalized) ? normalized : 'low'
}

function normalizeStablecoinValueScope(value) {
  const normalized = String(value || '')
    .trim()
    .toLowerCase()
  return STABLECOIN_VALUE_SCOPE_SEQUENCE.includes(normalized)
    ? normalized
    : STABLECOIN_VALUE_SCOPE_USDC
}

function buildHighlightedTextSegments(text, highlightedTexts) {
  const sourceText = String(text || '')
  const tokens = [...new Set((highlightedTexts || []).map((item) => String(item || '')).filter(Boolean))].sort(
    (left, right) => right.length - left.length,
  )
  if (!sourceText || !tokens.length) return [{ text: sourceText, highlighted: false }]
  const segments = []
  let cursor = 0
  while (cursor < sourceText.length) {
    let nextMatchIndex = -1
    let nextMatchToken = ''
    tokens.forEach((token) => {
      const index = sourceText.indexOf(token, cursor)
      if (index < 0) return
      if (nextMatchIndex === -1 || index < nextMatchIndex || (index === nextMatchIndex && token.length > nextMatchToken.length)) {
        nextMatchIndex = index
        nextMatchToken = token
      }
    })
    if (nextMatchIndex < 0 || !nextMatchToken) {
      segments.push({ text: sourceText.slice(cursor), highlighted: false })
      break
    }
    if (nextMatchIndex > cursor) {
      segments.push({ text: sourceText.slice(cursor, nextMatchIndex), highlighted: false })
    }
    segments.push({ text: nextMatchToken, highlighted: true })
    cursor = nextMatchIndex + nextMatchToken.length
  }
  return segments.filter((segment) => segment.text)
}

function segmentsPlainText(segments) {
  return (Array.isArray(segments) ? segments : []).map((segment) => String(segment?.text || '')).join('')
}

function estimateAggregationOptionTooltipHeight(option) {
  const titleText = segmentsPlainText(option?.tooltipTitleSegments)
  const descText = segmentsPlainText(option?.tooltipDescSegments)
  const lineCount = [...titleText.split('\n'), ...descText.split('\n')].reduce(
    (sum, line) => sum + Math.max(1, Math.ceil(line.length / 38)),
    0,
  )
  return Math.min(260, Math.max(112, 28 + lineCount * 17))
}

function estimateMetricTooltipHeight(text) {
  const lineCount = String(text || '')
    .split('\n')
    .reduce((sum, line) => sum + Math.max(1, Math.ceil(line.length / 34)), 0)
  return Math.min(220, Math.max(48, 22 + lineCount * 18))
}

function clampTooltipLeft(preferredLeft, width, padding = 10) {
  if (typeof window === 'undefined') return preferredLeft
  return Math.min(
    Math.max(preferredLeft, padding),
    Math.max(padding, window.innerWidth - width - padding),
  )
}

function resolveVerticalTooltipTop(rect, tooltipHeight, { preferBelow = false, padding = 10, offset = 8 } = {}) {
  if (typeof window === 'undefined') {
    return preferBelow ? rect.bottom + offset : rect.top - offset - tooltipHeight
  }
  const fitsBelow = rect.bottom + offset + tooltipHeight <= window.innerHeight - padding
  if (preferBelow && fitsBelow) return rect.bottom + offset
  const aboveTop = rect.top - offset - tooltipHeight
  if (aboveTop >= padding) return aboveTop
  if (fitsBelow) return rect.bottom + offset
  return Math.max(padding, Math.min(rect.bottom + offset, window.innerHeight - tooltipHeight - padding))
}

function handleDocumentPointerDown(event) {
  const target = event?.target
  if (
    visualInfoButtonRef.value instanceof HTMLElement &&
    visualInfoButtonRef.value.contains(target)
  ) {
    return
  }
  if (
    visualInfoTooltipRef.value instanceof HTMLElement &&
    visualInfoTooltipRef.value.contains(target)
  ) {
    return
  }
  hideVisualInfoTooltip()
  if (aggregationDropdownRef.value instanceof HTMLElement && aggregationDropdownRef.value.contains(target)) {
    return
  }
  aggregationDropdownOpen.value = false
  hideAggregationOptionTooltip()
}

function clearVisualInfoHideTimer() {
  if (!visualInfoHideTimer) return
  clearTimeout(visualInfoHideTimer)
  visualInfoHideTimer = null
}

function showVisualInfoTooltip(event) {
  const target = event?.currentTarget instanceof HTMLElement ? event.currentTarget : visualInfoButtonRef.value
  if (!(target instanceof HTMLElement) || typeof window === 'undefined') return
  clearVisualInfoHideTimer()
  const rect = target.getBoundingClientRect()
  const tooltipWidth = Math.min(480, window.innerWidth - 20)
  visualInfoTooltip.value = {
    visible: true,
    left: clampTooltipLeft(rect.right - tooltipWidth, tooltipWidth),
    top: Math.max(10, Math.min(rect.bottom + 8, window.innerHeight - 320)),
  }
}

function scheduleHideVisualInfoTooltip() {
  clearVisualInfoHideTimer()
  visualInfoHideTimer = setTimeout(() => {
    hideVisualInfoTooltip()
  }, 140)
}

function hideVisualInfoTooltip() {
  clearVisualInfoHideTimer()
  visualInfoTooltip.value = {
    ...visualInfoTooltip.value,
    visible: false,
  }
}

function openSettingsSection(sectionId) {
  emit('open-settings-section', sectionId)
  hideVisualInfoTooltip()
}

function hideMetricInfoTooltip() {
  metricInfoTooltip.value = {
    ...metricInfoTooltip.value,
    visible: false,
    text: '',
  }
}

function hideMetricActionTooltip() {
  metricActionTooltip.value = {
    ...metricActionTooltip.value,
    visible: false,
    text: '',
  }
}

function showMetricInfoTooltip(metric, event) {
  const target = event?.currentTarget instanceof HTMLElement ? event.currentTarget : event?.target
  if (!(target instanceof HTMLElement) || typeof window === 'undefined') return
  const text = String(metric?.tooltip || '').trim()
  if (!text) {
    hideMetricInfoTooltip()
    return
  }
  const rect = target.getBoundingClientRect()
  const tooltipWidth = 320
  const tooltipHeight = estimateMetricTooltipHeight(text)
  metricInfoTooltip.value = {
    visible: true,
    text,
    left: clampTooltipLeft(rect.left + rect.width / 2 - tooltipWidth / 2, tooltipWidth),
    top: resolveVerticalTooltipTop(rect, tooltipHeight, { preferBelow: true }),
  }
}

function moveMetricInfoTooltip(metric, event) {
  if (!metricInfoTooltip.value.visible) return
  showMetricInfoTooltip(metric, event)
}

function showMetricActionTooltip(text, event) {
  const target = event?.currentTarget instanceof HTMLElement ? event.currentTarget : event?.target
  if (!(target instanceof HTMLElement) || typeof window === 'undefined') return
  const tooltipText = String(text || '').trim()
  if (!tooltipText) {
    hideMetricActionTooltip()
    return
  }
  const rect = target.getBoundingClientRect()
  const tooltipWidth = Math.min(260, Math.max(148, tooltipText.length * 5.2))
  const tooltipHeight = estimateMetricTooltipHeight(tooltipText)
  metricActionTooltip.value = {
    visible: true,
    text: tooltipText,
    left: clampTooltipLeft(rect.left + rect.width / 2 - tooltipWidth / 2, tooltipWidth),
    top: resolveVerticalTooltipTop(rect, tooltipHeight, { preferBelow: true }),
  }
}

function moveMetricActionTooltip(text, event) {
  if (!metricActionTooltip.value.visible) return
  showMetricActionTooltip(text, event)
}

function showMetricValueTooltip(metric, event) {
  if (!metric?.showValueTooltip) return
  showMetricActionTooltip(metricValueUnitTooltipText.value, event)
}

function moveMetricValueTooltip(metric, event) {
  if (!metric?.showValueTooltip || !metricActionTooltip.value.visible) return
  showMetricActionTooltip(metricValueUnitTooltipText.value, event)
}

const aggregationDegreeDisplayOptions = computed(() =>
  (Array.isArray(props.aggregationDegreeOptions) ? props.aggregationDegreeOptions : []).map((option) => {
    const optionId = normalizeAggregationDegree(option?.id)
    const meta = AGGREGATION_DEGREE_TOOLTIP_META[optionId] || AGGREGATION_DEGREE_TOOLTIP_META.low
    const titleText = resolveUiText(meta.titleKey)
    const highlights = (Array.isArray(meta.highlightKeys) ? meta.highlightKeys : [])
      .map((key) => resolveUiText(key))
      .filter(Boolean)
    return {
      id: optionId,
      label: resolveUiText(option?.labelKey),
      tooltipTitle: titleText,
      tooltipTitleSegments: buildHighlightedTextSegments(titleText, highlights),
      tooltipDescSegments: buildHighlightedTextSegments(resolveUiText(meta.descKey), highlights),
    }
  }),
)

const currentAggregationDegreeOption = computed(
  () =>
    aggregationDegreeDisplayOptions.value.find(
      (option) => option.id === normalizeAggregationDegree(props.aggregationDegreeSelectValue),
    ) || aggregationDegreeDisplayOptions.value[0] || null,
)

function toggleAggregationDropdown() {
  if (props.aggregationDegreeSaving) return
  aggregationDropdownOpen.value = !aggregationDropdownOpen.value
  if (!aggregationDropdownOpen.value) hideAggregationOptionTooltip()
}

function hideAggregationOptionTooltip() {
  aggregationOptionTooltip.value = {
    ...aggregationOptionTooltip.value,
    visible: false,
    titleSegments: [],
    descSegments: [],
  }
}

function showAggregationOptionTooltip(option, event) {
  const target = event?.currentTarget instanceof HTMLElement ? event.currentTarget : event?.target
  if (!(target instanceof HTMLElement) || typeof window === 'undefined') return
  const tooltipWidth = Math.min(336, window.innerWidth - 20)
  const tooltipHeight = estimateAggregationOptionTooltipHeight(option)
  const rect = target.getBoundingClientRect()
  const preferRightLeft = rect.right + 12
  const maxLeft = window.innerWidth - tooltipWidth - 10
  const left =
    preferRightLeft <= maxLeft ? preferRightLeft : Math.max(10, rect.left - tooltipWidth - 12)
  aggregationOptionTooltip.value = {
    visible: true,
    titleSegments: Array.isArray(option?.tooltipTitleSegments) ? option.tooltipTitleSegments : [],
    descSegments: Array.isArray(option?.tooltipDescSegments) ? option.tooltipDescSegments : [],
    left,
    top: Math.max(10, Math.min(rect.top - 2, window.innerHeight - tooltipHeight - 10)),
  }
}

function moveAggregationOptionTooltip(option, event) {
  if (!aggregationOptionTooltip.value.visible) return
  showAggregationOptionTooltip(option, event)
}

function selectAggregationDegree(value) {
  const nextDegree = normalizeAggregationDegree(value)
  if (!nextDegree || nextDegree === normalizeAggregationDegree(props.aggregationDegreeSelectValue)) {
    aggregationDropdownOpen.value = false
    hideAggregationOptionTooltip()
    return
  }
  emit('change-aggregation-degree', nextDegree)
  aggregationDropdownOpen.value = false
  hideAggregationOptionTooltip()
}

function cycleStablecoinValueScope() {
  if (props.stablecoinValueScopeSaving) return
  const current = normalizeStablecoinValueScope(props.stablecoinValueScopeSelectValue)
  const currentIndex = STABLECOIN_VALUE_SCOPE_SEQUENCE.indexOf(current)
  const nextScope =
    STABLECOIN_VALUE_SCOPE_SEQUENCE[(currentIndex + 1) % STABLECOIN_VALUE_SCOPE_SEQUENCE.length]
  emit('change-stablecoin-value-scope', nextScope)
}

function parseNumeric(value) {
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value : null
  }
  const text = String(value ?? '')
    .replace(/,/g, '')
    .replace(/\s+/g, '')
    .replace(/[uUxX]$/, '')
    .trim()
  if (!text || text === '--') return null
  const parsed = Number.parseFloat(text)
  return Number.isFinite(parsed) ? parsed : null
}

function formatDecimal(value, digits = 2) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return '--'
  return numeric.toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

function formatSignedDecimal(value, digits = 2) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return '--'
  return numeric < 0 ? `-${formatDecimal(Math.abs(numeric), digits)}` : formatDecimal(numeric, digits)
}

function formatPercent(value, digits = 0) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return '--'
  return numeric.toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

function circleFillRatioFromSurfaceY(surfaceY) {
  const radius = 32
  const centerY = 56
  const normalizedY = Math.min(1, Math.max(-1, (surfaceY - centerY) / radius))
  return (
    Math.PI / 2 -
    Math.asin(normalizedY) -
    normalizedY * Math.sqrt(Math.max(0, 1 - normalizedY * normalizedY))
  ) / Math.PI
}

function resolveCircleFillSurfaceY(ratio) {
  const targetRatio = Math.min(1, Math.max(0, Number(ratio) || 0))
  if (targetRatio <= 0) return 88
  if (targetRatio >= 1) return 24
  let low = 24
  let high = 88
  for (let i = 0; i < 18; i += 1) {
    const mid = (low + high) / 2
    if (circleFillRatioFromSurfaceY(mid) > targetRatio) {
      low = mid
    } else {
      high = mid
    }
  }
  return (low + high) / 2
}

function polarPoint(radius, angle) {
  return {
    x: CHART_CENTER_X + Math.cos(angle) * radius,
    y: CHART_CENTER_Y + Math.sin(angle) * radius,
  }
}

function buildFullDonutPath(outerRadius, innerRadius) {
  return [
    `M ${CHART_CENTER_X} ${CHART_CENTER_Y - outerRadius}`,
    `A ${outerRadius} ${outerRadius} 0 1 1 ${CHART_CENTER_X} ${CHART_CENTER_Y + outerRadius}`,
    `A ${outerRadius} ${outerRadius} 0 1 1 ${CHART_CENTER_X} ${CHART_CENTER_Y - outerRadius}`,
    `L ${CHART_CENTER_X} ${CHART_CENTER_Y - innerRadius}`,
    `A ${innerRadius} ${innerRadius} 0 1 0 ${CHART_CENTER_X} ${CHART_CENTER_Y + innerRadius}`,
    `A ${innerRadius} ${innerRadius} 0 1 0 ${CHART_CENTER_X} ${CHART_CENTER_Y - innerRadius}`,
    'Z',
  ].join(' ')
}

function buildDonutSlicePath(startAngle, endAngle, outerRadius, innerRadius) {
  const sweep = Math.max(0, endAngle - startAngle)
  if (sweep >= TAU - 0.0001) {
    return buildFullDonutPath(outerRadius, innerRadius)
  }
  const largeArcFlag = sweep > Math.PI ? 1 : 0
  const outerStart = polarPoint(outerRadius, startAngle)
  const outerEnd = polarPoint(outerRadius, endAngle)
  const innerEnd = polarPoint(innerRadius, endAngle)
  const innerStart = polarPoint(innerRadius, startAngle)
  return [
    `M ${outerStart.x} ${outerStart.y}`,
    `A ${outerRadius} ${outerRadius} 0 ${largeArcFlag} 1 ${outerEnd.x} ${outerEnd.y}`,
    `L ${innerEnd.x} ${innerEnd.y}`,
    `A ${innerRadius} ${innerRadius} 0 ${largeArcFlag} 0 ${innerStart.x} ${innerStart.y}`,
    'Z',
  ].join(' ')
}

function isCustomSection(section) {
  return section?.isCustomSection === true || section?.id === POSITION_STATS_CUSTOM_SECTION_ID
}

function isHiddenSmallSection(section) {
  return section?.isHiddenSmallSection === true || section?.id === POSITION_STATS_HIDDEN_SMALL_SECTION_ID
}

function isCheckedScope() {
  return effectiveVisualScope.value === POSITION_STATS_VISUAL_SCOPE_CHECKED
}

function metricNumber(item, key) {
  return parseNumeric(item?.metrics?.[key])
}

function baseSymbolText(item) {
  return String(item?.baseSymbol || '')
    .trim()
    .toUpperCase()
}

function isStablecoinValueItem(item) {
  const scope = normalizeStablecoinValueScope(props.stablecoinValueScopeSelectValue)
  const stablecoinSymbols = STABLECOIN_VALUE_SCOPE_SYMBOLS[scope] || STABLECOIN_VALUE_SCOPE_SYMBOLS[STABLECOIN_VALUE_SCOPE_USDC]
  const itemMarketTag = String(item?.marketTag || '').trim().toUpperCase()
  const rows = [
    ...(Array.isArray(item?.runtimeContributionRows) ? item.runtimeContributionRows : []),
    ...(Array.isArray(item?.customContributionRows) ? item.customContributionRows : []),
  ]
  if (rows.length > 0) return rows.every((row) => isStablecoinValueContribution(row))
  if (!stablecoinSymbols.has(baseSymbolText(item))) return false
  return itemMarketTag === 'SPOT'
}

function contributionCount(item) {
  const runtimeCount = Array.isArray(item?.runtimeContributionRows) ? item.runtimeContributionRows.length : 0
  const customCount = Array.isArray(item?.customContributionRows) ? item.customContributionRows.length : 0
  if (runtimeCount || customCount) return runtimeCount + customCount
  return String(item?.kind || '').trim().toLowerCase() === 'custom' ? 1 : 0
}

function contributionPnlNumber(row) {
  return parseNumeric(row?.pnlValue ?? row?.pnl ?? row?.pnlText ?? row?.metrics?.pnl)
}

function contributionExposureNumber(row) {
  return parseNumeric(row?.exposureValue ?? row?.exposure ?? row?.exposureText ?? row?.metrics?.exposure)
}

function contributionLeverageNumber(row) {
  return parseNumeric(row?.leverageValue ?? row?.leverage ?? row?.leverageText ?? row?.metrics?.leverage)
}

function contributionMarginNumber(row) {
  return parseNumeric(row?.marginValue ?? row?.margin ?? row?.marginText)
}

function contributionAvgPriceNumber(row) {
  return parseNumeric(row?.avgPriceValue ?? row?.avgPrice ?? row?.avgPriceText)
}

function contributionQuantityNumber(row) {
  return parseNumeric(row?.quantityValue ?? row?.quantity ?? row?.quantityText ?? row?.metrics?.quantity)
}

function contributionQuantityAbs(row) {
  const quantity = contributionQuantityNumber(row)
  return quantity === null ? null : Math.abs(quantity)
}

function contributionAssetClass(row) {
  return String(row?.assetClass || row?.asset_class || '')
    .trim()
    .toUpperCase()
}

function contributionMarketTag(row) {
  return String(row?.marketTag || row?.market_tag || '')
    .trim()
    .toUpperCase()
}

function hasContributionPriceBinding(row) {
  return row?.hasPriceBinding === true
}

function contributionMarketType(row) {
  const normalized = String(row?.marketTypeLabel || row?.marketType || row?.market_type || '')
    .trim()
    .toUpperCase()
  if (normalized.startsWith('SPOT')) return 'SPOT'
  return normalized
}

function contributionRawMarketType(row) {
  return String(row?.marketTypeLabel || row?.marketType || row?.market_type || '')
    .trim()
    .toUpperCase()
    .replace(/\s+/g, '')
}

function contributionBaseSymbol(row) {
  const normalized = String(row?.symbolLabel || row?.symbol || row?.baseSymbol || '')
    .trim()
    .toUpperCase()
    .replace(/[-_/\s]/g, '')
  if (!normalized) return ''
  const scope = normalizeStablecoinValueScope(props.stablecoinValueScopeSelectValue)
  const stablecoinSymbols = STABLECOIN_VALUE_SCOPE_SYMBOLS[scope] || STABLECOIN_VALUE_SCOPE_SYMBOLS[STABLECOIN_VALUE_SCOPE_USDC]
  if (normalized === 'BFUSD' || stablecoinSymbols.has(normalized)) return normalized
  for (const quote of POSITION_STATS_VALUE_SYMBOL_QUOTE_SUFFIXES) {
    if (normalized.endsWith(quote) && normalized.length > quote.length) {
      return normalized.slice(0, -quote.length)
    }
  }
  return normalized
}

function isStablecoinValueContribution(row) {
  if (contributionMarketType(row) !== 'SPOT') return false
  const scope = normalizeStablecoinValueScope(props.stablecoinValueScopeSelectValue)
  const stablecoinSymbols = STABLECOIN_VALUE_SCOPE_SYMBOLS[scope] || STABLECOIN_VALUE_SCOPE_SYMBOLS[STABLECOIN_VALUE_SCOPE_USDC]
  return stablecoinSymbols.has(contributionBaseSymbol(row))
}

function isPerpContributionRow(row) {
  return contributionMarketTag(row) === 'PERP' || contributionMarketType(row) === 'PERP'
}

function isFuturesMarginContribution(row) {
  const assetClass = contributionAssetClass(row)
  return (
    isPerpContributionRow(row) &&
    (assetClass === ASSET_CLASS_CRYPTO || assetClass === ASSET_CLASS_TRADFI)
  )
}

function isSpotOpenOrderContribution(row) {
  return contributionRawMarketType(row) === 'SPOT(OO)'
}

function isPositiveMetric(value) {
  return value !== null && Number.isFinite(value) && value > 0
}

function isSpotOrPredictionNetAssetType(assetClass, marketTag) {
  return marketTag === 'SPOT' || assetClass === ASSET_CLASS_PREDICTION_MARKET
}

function buildLeverageDisplay(value) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) {
    return {
      numberText: '--',
      unitText: '',
    }
  }
  return {
    numberText: formatDecimal(numeric, 2),
    unitText: 'x',
  }
}

function contributionPnlTotals(item) {
  const runtimeRows = Array.isArray(item?.runtimeContributionRows) ? item.runtimeContributionRows : []
  const customRows = Array.isArray(item?.customContributionRows) ? item.customContributionRows : []
  const contributionRows = [...runtimeRows, ...customRows]
  let profitTotal = 0
  let lossTotalAbs = 0
  let hasParsedContributionPnl = false

  contributionRows.forEach((row) => {
    const pnlValue = contributionPnlNumber(row)
    if (pnlValue === null) return
    hasParsedContributionPnl = true
    if (pnlValue > 0) profitTotal += pnlValue
    if (pnlValue < 0) lossTotalAbs += Math.abs(pnlValue)
  })

  if (hasParsedContributionPnl) {
    return {
      profitTotal,
      lossTotalAbs,
    }
  }

  const itemPnlValue = metricNumber(item, 'pnl') ?? 0
  return {
    profitTotal: itemPnlValue > 0 ? itemPnlValue : 0,
    lossTotalAbs: itemPnlValue < 0 ? Math.abs(itemPnlValue) : 0,
  }
}

function contributionRows(item) {
  const runtimeRows = Array.isArray(item?.runtimeContributionRows) ? item.runtimeContributionRows : []
  const customRows = Array.isArray(item?.customContributionRows) ? item.customContributionRows : []
  return [...runtimeRows, ...customRows]
}

function futuresMarginFromContributionRows(item) {
  return contributionRows(item).reduce((sum, row) => {
    if (!isFuturesMarginContribution(row)) return sum
    const margin = contributionMarginNumber(row)
    return margin === null ? sum : sum + margin
  }, 0)
}

function openOrderFundsFromContributionRows(item) {
  return contributionRows(item).reduce((sum, row) => {
    if (!isSpotOpenOrderContribution(row)) return sum
    const exposure = contributionExposureNumber(row)
    return exposure === null ? sum : sum + Math.abs(exposure)
  }, 0)
}

function customContributionNetAssetValue(row) {
  const assetClass = contributionAssetClass(row)
  const marketTag = contributionMarketTag(row)
  const leverage = contributionLeverageNumber(row)
  const pnlValue = contributionPnlNumber(row)
  const pnl = pnlValue === null ? 0 : pnlValue
  const avgPrice = contributionAvgPriceNumber(row)
  const quantityAbs = contributionQuantityAbs(row)
  const isSpotOrPrediction = isSpotOrPredictionNetAssetType(assetClass, marketTag)
  const effectiveLeverage = isSpotOrPrediction ? 1 : leverage

  if (hasContributionPriceBinding(row)) {
    if (!isPositiveMetric(avgPrice) || !isPositiveMetric(quantityAbs) || !isPositiveMetric(effectiveLeverage)) return 0
    return (avgPrice * quantityAbs) / effectiveLeverage + pnl
  }

  if (isPositiveMetric(avgPrice)) {
    if (!isPositiveMetric(quantityAbs) || !isPositiveMetric(effectiveLeverage)) return 0
    return (avgPrice * quantityAbs) / effectiveLeverage + pnl
  }

  return 0
}

function runtimeContributionNetAssetValue(row) {
  const assetClass = contributionAssetClass(row)
  const marketTag = contributionMarketTag(row)
  const exposure = contributionExposureNumber(row)
  const pnlValue = contributionPnlNumber(row)
  const pnl = pnlValue === null ? 0 : pnlValue
  const margin = contributionMarginNumber(row)
  const avgPrice = contributionAvgPriceNumber(row)
  const quantityAbs = contributionQuantityAbs(row)

  if (assetClass === ASSET_CLASS_CRYPTO && marketTag === 'PERP') {
    if (margin !== null && margin > 0) return margin + pnl
    return 0
  }

  if (assetClass === ASSET_CLASS_CRYPTO && marketTag === 'SPOT') {
    if (isPositiveMetric(exposure)) return exposure
    if (isPositiveMetric(avgPrice) && isPositiveMetric(quantityAbs)) {
      return avgPrice * quantityAbs
    }
    return 0
  }

  if (assetClass === ASSET_CLASS_PREDICTION_MARKET && isSpotOrPredictionNetAssetType(assetClass, marketTag)) {
    return isPositiveMetric(exposure) ? exposure : 0
  }

  return 0
}

function exposureStatsFromContributionRows(item) {
  const runtimeRows = Array.isArray(item?.runtimeContributionRows) ? item.runtimeContributionRows : []
  const customRows = Array.isArray(item?.customContributionRows) ? item.customContributionRows : []
  let netAsset = 0
  let grossExposure = 0
  let netExposure = 0
  let hasContributionRows = false

  runtimeRows.forEach((row) => {
    hasContributionRows = true
    netAsset += runtimeContributionNetAssetValue(row)
    const exposure = contributionExposureNumber(row)
    if (exposure === null) return
    if (isStablecoinValueContribution(row)) {
      return
    }
    grossExposure += Math.abs(exposure)
    netExposure += exposure
  })

  customRows.forEach((row) => {
    hasContributionRows = true
    netAsset += customContributionNetAssetValue(row)
    const exposure = contributionExposureNumber(row)
    if (exposure === null) return
    if (isStablecoinValueContribution(row)) {
      return
    }
    grossExposure += Math.abs(exposure)
    netExposure += exposure
  })

  if (hasContributionRows) {
    return {
      netAsset,
      grossExposure,
      netExposure,
    }
  }

  const exposure = metricNumber(item, 'exposure')
  if (exposure === null) {
    return {
      netAsset: 0,
      grossExposure: 0,
      netExposure: 0,
    }
  }
  if (isStablecoinValueItem(item)) {
    return {
      netAsset: Math.abs(exposure),
      grossExposure: 0,
      netExposure: 0,
    }
  }
  const itemAssetClass = String(item?.assetClass || '').trim().toUpperCase()
  const itemMarketTag = String(item?.marketTag || '').trim().toUpperCase()
  const itemNetAsset =
    isPositiveMetric(exposure) &&
    (itemAssetClass === ASSET_CLASS_PREDICTION_MARKET ||
      (itemAssetClass === ASSET_CLASS_CRYPTO && itemMarketTag === 'SPOT'))
      ? Math.abs(exposure)
      : 0
  return {
    netAsset: itemNetAsset,
    grossExposure: Math.abs(exposure),
    netExposure: exposure,
  }
}

function formatProfitLossRatioRawValue(value) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric === 0) return '0'
  return `${formatDecimal(numeric, 2)} (U)`
}

function buildSignedMetricDisplay(value, { unit = '', colorNumber = false } = {}) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) {
    return {
      signText: '',
      numberText: '--',
      unitText: '',
      signTone: 'neutral',
      numberTone: 'neutral',
      colorNumber,
    }
  }
  const signTone = numeric > 0 ? 'positive' : numeric < 0 ? 'negative' : 'neutral'
  return {
    signText: numeric > 0 ? '+' : numeric < 0 ? '-' : '',
    numberText: formatDecimal(Math.abs(numeric), 2),
    unitText: unit,
    signTone,
    numberTone: signTone,
    colorNumber,
  }
}

function buildProfitLossRatioDisplay(profitTotal, lossTotalAbs, ratioText) {
  const hasOnlyOneZeroSide =
    (profitTotal > 0 && lossTotalAbs === 0) ||
    (profitTotal === 0 && lossTotalAbs > 0)
  return {
    text: ratioText,
    numeratorText: profitTotal > 0 && lossTotalAbs > 0 ? formatDecimal(profitTotal / lossTotalAbs, 2) : null,
    denominatorText: profitTotal > 0 && lossTotalAbs > 0 ? '1' : null,
    highlightNumerator: profitTotal > 0 && lossTotalAbs > 0 && !hasOnlyOneZeroSide,
  }
}

function chartBaseLabel(item) {
  const baseSymbol = String(item?.baseSymbol || '').trim().toUpperCase()
  if (baseSymbol) return baseSymbol
  return String(item?.displayName || '').trim() || '--'
}

const normalizedAggregationDegree = computed(() => normalizeAggregationDegree(props.aggregationDegree))
const normalizedStablecoinValueScope = computed(() =>
  normalizeStablecoinValueScope(props.stablecoinValueScopeSelectValue),
)
const effectiveVisualScope = computed(() =>
  visualMetricsEditing.value
    ? normalizeVisualScope(visualScopeDraft.value)
    : normalizeVisualScope(props.visualScope),
)
const visualScopeDirty = computed(
  () => normalizeVisualScope(visualScopeDraft.value) !== normalizeVisualScope(props.visualScope),
)
const visualMetricsEditDirty = computed(() => visualMetricsUnsavedDirty.value || visualScopeDirty.value)
const chartStablecoinValueShareEnabled = computed(() => Boolean(props.chartStablecoinValueShareSelectValue))
const chartStablecoinValueShareTooltip = computed(() =>
  chartStablecoinValueShareEnabled.value
    ? resolveUiText('ui.app.text.position_stats_visual_stablecoin_value_share_on_tooltip')
    : resolveUiText('ui.app.text.position_stats_visual_stablecoin_value_share_off_tooltip'),
)
const visualScopeButtonText = computed(() =>
  isCheckedScope()
    ? resolveUiText('ui.app.text.position_stats_visual_scope_checked')
    : resolveUiText('ui.app.text.position_stats_visual_scope_all'),
)
const visualScopeButtonTooltip = computed(() =>
  isCheckedScope()
    ? resolveUiText('ui.app.text.position_stats_visual_scope_checked_tooltip')
    : resolveUiText('ui.app.text.position_stats_visual_scope_all_tooltip'),
)
const metricValueUnitTooltipText = computed(() =>
  resolveUiText('ui.app.text.position_stats_visual_metric_value_usdc_tooltip'),
)
const summaryMetricLabelMap = computed(() => ({
  netAsset: resolveUiText(
    normalizeNetAssetLabelKey(
      visualMetricsEffectiveLayout.value.find((item) => item.key === 'netAsset')?.netAssetLabelKey,
    ),
  ),
  remainingLiquidity: resolveUiText('ui.app.text.position_stats_visual_metric_remaining_liquidity'),
  futuresMarginUsed: resolveUiText('ui.app.text.position_stats_visual_metric_futures_margin_used'),
  openOrderFundsUsed: resolveUiText('ui.app.text.position_stats_visual_metric_open_order_funds_used'),
  grossExposure: resolveUiText('ui.app.text.position_stats_visual_metric_gross_exposure'),
  netExposure: resolveUiText('ui.app.text.position_stats_visual_metric_net_exposure'),
  leverage: resolveUiText('ui.app.text.position_stats_visual_metric_leverage'),
  positionCount: resolveUiText('ui.app.text.position_stats_visual_metric_position_count'),
  pnl: resolveUiText('ui.app.text.position_stats_visual_metric_unrealized_pnl'),
  profitLossRatio: resolveUiText('ui.app.text.position_stats_visual_metric_profit_loss_ratio'),
}))

const summaryMetricTooltipMap = computed(() => {
  const scopeSuffix = isCheckedScope() ? 'checked' : 'all'
  const formulaText = (metricKey) =>
    resolveUiText(`ui.app.text.position_stats_visual_formula_${metricKey}_${scopeSuffix}`)
  return {
    netAsset: formulaText('net_asset'),
    remainingLiquidity: formulaText('remaining_liquidity'),
    futuresMarginUsed: formulaText('futures_margin_used'),
    openOrderFundsUsed: formulaText('open_order_funds_used'),
    grossExposure: formulaText('gross_exposure'),
    netExposure: formulaText('net_exposure'),
    leverage: formulaText('leverage'),
    positionCount: formulaText('position_count'),
    pnl: formulaText('unrealized_pnl'),
    profitLossRatio: formulaText('profit_loss_ratio'),
  }
})

const stablecoinValueScopeTooltip = computed(() => {
  const scope = normalizedStablecoinValueScope.value
  if (scope === STABLECOIN_VALUE_SCOPE_USDC_USDT) {
    return resolveUiText('ui.app.text.position_stats_visual_stablecoin_scope_usdc_usdt_tooltip')
  }
  if (scope === STABLECOIN_VALUE_SCOPE_MAINSTREAM) {
    return resolveUiText('ui.app.text.position_stats_visual_stablecoin_scope_mainstream_tooltip')
  }
  return resolveUiText('ui.app.text.position_stats_visual_stablecoin_scope_usdc_tooltip')
})

const statsEligibleSections = computed(() => {
  return (Array.isArray(props.sections) ? props.sections : []).filter((section) => {
    if (isHiddenSmallSection(section)) return false
    if (isCustomSection(section)) return false
    return Array.isArray(section?.items) && section.items.length > 0
  })
})

const scopedStatsItems = computed(() =>
  statsEligibleSections.value.flatMap((section) =>
    (Array.isArray(section?.items) ? section.items : []).filter((item) =>
      isCheckedScope() ? item?.checked === true : true,
    ),
  ),
)

const eligibleBulkSections = computed(() =>
  (Array.isArray(props.sections) ? props.sections : []).filter(
    (section) =>
      !isCustomSection(section) &&
      !isHiddenSmallSection(section) &&
      Array.isArray(section?.items) &&
      section.items.length > 0,
  ),
)
const hasAnyDisplayItems = computed(() =>
  (Array.isArray(props.sections) ? props.sections : []).some(
    (section) => Array.isArray(section?.items) && section.items.length > 0,
  ),
)

const canCheckAll = computed(
  () =>
    !props.bulkCheckSaving &&
    eligibleBulkSections.value.some((section) =>
      section.items.some((item) => item?.checked !== true),
    ),
)
const canUncheckAll = computed(
  () =>
    !props.bulkCheckSaving &&
    eligibleBulkSections.value.some((section) =>
      section.items.some((item) => item?.checked === true),
    ),
)
const canRepartitionByMarketTag = computed(
  () =>
    !props.repartitionSaving &&
    normalizedAggregationDegree.value !== 'maximum' &&
    hasAnyDisplayItems.value,
)
const canSortByAbsExposure = computed(
  () => !props.sortSaving && hasAnyDisplayItems.value,
)

const summaryStats = computed(() => {
  let netAsset = 0
  let futuresMarginUsed = 0
  let openOrderFundsUsed = 0
  let grossExposure = 0
  let netExposure = 0
  let positionCount = 0
  let pnlTotal = 0
  let profitTotal = 0
  let lossTotalAbs = 0

  scopedStatsItems.value.forEach((item) => {
    const exposureStats = exposureStatsFromContributionRows(item)
    netAsset += exposureStats.netAsset
    futuresMarginUsed += futuresMarginFromContributionRows(item)
    openOrderFundsUsed += openOrderFundsFromContributionRows(item)
    grossExposure += exposureStats.grossExposure
    netExposure += exposureStats.netExposure
    const pnlValue = metricNumber(item, 'pnl') ?? 0
    pnlTotal += pnlValue
    const contributionPnl = contributionPnlTotals(item)
    profitTotal += contributionPnl.profitTotal
    lossTotalAbs += contributionPnl.lossTotalAbs
    positionCount += contributionCount(item)
  })

  let profitLossRatioText = '--'
  if (profitTotal > 0 && lossTotalAbs > 0) {
    profitLossRatioText = `${formatDecimal(profitTotal / lossTotalAbs, 2)} : 1`
  } else if (profitTotal > 0 || lossTotalAbs > 0) {
    profitLossRatioText = `${formatProfitLossRatioRawValue(profitTotal)} : ${formatProfitLossRatioRawValue(lossTotalAbs)}`
  } else if (scopedStatsItems.value.length > 0) {
    profitLossRatioText = '0 : 0'
  }

  return {
    netAsset,
    futuresMarginUsed,
    openOrderFundsUsed,
    remainingLiquidity: netAsset - futuresMarginUsed - openOrderFundsUsed,
    grossExposure,
    netExposure,
    leverage: grossExposure > 0 && netAsset > 0 ? grossExposure / netAsset : null,
    positionCount,
    pnlTotal,
    profitTotal,
    lossTotalAbs,
    profitLossRatioText,
    profitLossRatioDisplay: buildProfitLossRatioDisplay(profitTotal, lossTotalAbs, profitLossRatioText),
  }
})

const remainingLiquidityRatio = computed(() => {
  const netAsset = Number(summaryStats.value.netAsset)
  const remainingLiquidity = Number(summaryStats.value.remainingLiquidity)
  if (!Number.isFinite(netAsset) || netAsset <= 0 || !Number.isFinite(remainingLiquidity)) return 0
  return Math.min(1, Math.max(0, remainingLiquidity / netAsset))
})

const remainingLiquidityRatioPercentText = computed(() =>
  `${formatPercent(remainingLiquidityRatio.value * 100, 0)}%`,
)

const remainingLiquidityWaterOffset = computed(() =>
  formatDecimal(resolveCircleFillSurfaceY(remainingLiquidityRatio.value), 2).replace(/,/g, ''),
)

const metricCards = computed(() => [
  {
    key: 'netAsset',
    label: summaryMetricLabelMap.value.netAsset,
    value: `${formatDecimal(summaryStats.value.netAsset, 2)} U`,
    tone: 'neutral',
    showValueTooltip: true,
    tooltip: summaryMetricTooltipMap.value.netAsset,
  },
  {
    key: 'remainingLiquidity',
    label: summaryMetricLabelMap.value.remainingLiquidity,
    value: `${formatSignedDecimal(summaryStats.value.remainingLiquidity, 2)} U`,
    liquidityRatioPercentText: remainingLiquidityRatioPercentText.value,
    liquidityWaterOffset: remainingLiquidityWaterOffset.value,
    tone: 'neutral',
    showValueTooltip: true,
    tooltip: summaryMetricTooltipMap.value.remainingLiquidity,
  },
  {
    key: 'futuresMarginUsed',
    label: summaryMetricLabelMap.value.futuresMarginUsed,
    value: `${formatDecimal(summaryStats.value.futuresMarginUsed, 2)} U`,
    tone: 'neutral',
    showValueTooltip: true,
    tooltip: summaryMetricTooltipMap.value.futuresMarginUsed,
  },
  {
    key: 'openOrderFundsUsed',
    label: summaryMetricLabelMap.value.openOrderFundsUsed,
    value: `${formatDecimal(summaryStats.value.openOrderFundsUsed, 2)} U`,
    tone: 'neutral',
    showValueTooltip: true,
    tooltip: summaryMetricTooltipMap.value.openOrderFundsUsed,
  },
  {
    key: 'grossExposure',
    label: summaryMetricLabelMap.value.grossExposure,
    value: `${formatDecimal(summaryStats.value.grossExposure, 2)} U`,
    tone: 'neutral',
    showValueTooltip: true,
    tooltip: summaryMetricTooltipMap.value.grossExposure,
  },
  {
    key: 'netExposure',
    label: summaryMetricLabelMap.value.netExposure,
    value: `${formatSignedDecimal(summaryStats.value.netExposure, 2)} U`,
    structuredValue: buildSignedMetricDisplay(summaryStats.value.netExposure, { unit: 'U', colorNumber: false }),
    tone:
      summaryStats.value.netExposure > 0
        ? 'positive'
        : summaryStats.value.netExposure < 0
          ? 'negative'
          : 'neutral',
    showValueTooltip: true,
    tooltip: summaryMetricTooltipMap.value.netExposure,
  },
  {
    key: 'leverage',
    label: summaryMetricLabelMap.value.leverage,
    value: summaryStats.value.leverage === null ? '--' : `${formatDecimal(summaryStats.value.leverage, 2)} x`,
    structuredValue: buildLeverageDisplay(summaryStats.value.leverage),
    tone: 'neutral',
    tooltip: summaryMetricTooltipMap.value.leverage,
  },
  {
    key: 'positionCount',
    label: summaryMetricLabelMap.value.positionCount,
    value: formatDecimal(summaryStats.value.positionCount, 0),
    tone: 'neutral',
    tooltip: summaryMetricTooltipMap.value.positionCount,
  },
  {
    key: 'pnl',
    label: summaryMetricLabelMap.value.pnl,
    value: `${formatSignedDecimal(summaryStats.value.pnlTotal, 2)} U`,
    structuredValue: buildSignedMetricDisplay(summaryStats.value.pnlTotal, { unit: 'U', colorNumber: true }),
    tone:
      summaryStats.value.pnlTotal > 0
        ? 'positive'
        : summaryStats.value.pnlTotal < 0
          ? 'negative'
          : 'neutral',
    showValueTooltip: true,
    tooltip: summaryMetricTooltipMap.value.pnl,
  },
  {
    key: 'profitLossRatio',
    label: summaryMetricLabelMap.value.profitLossRatio,
    value: summaryStats.value.profitLossRatioText,
    structuredValue: summaryStats.value.profitLossRatioDisplay,
    tone: 'neutral',
    tooltip: summaryMetricTooltipMap.value.profitLossRatio,
  },
])

const metricCardMap = computed(() => new Map(metricCards.value.map((metric) => [metric.key, metric])))
const visualMetricsEffectiveLayout = computed(() => {
  if (visualMetricsEditing.value) return normalizeVisualMetricsLayout(visualMetricsDraftLayout.value)
  if (visualMetricsOptimisticLayout.value) return normalizeVisualMetricsLayout(visualMetricsOptimisticLayout.value)
  return normalizeVisualMetricsLayout(props.visualMetricsLayout)
})
const displayMetricCards = computed(() =>
  visualMetricsEffectiveLayout.value
    .map((layoutItem) => {
      const metric = metricCardMap.value.get(layoutItem.key)
      if (!metric) return null
      return {
        ...metric,
        layoutVisible: layoutItem.visible !== false,
      }
    })
    .filter((metric) => metric && (visualMetricsEditing.value || metric.layoutVisible)),
)
const visualMetricsBaselineCards = computed(() =>
  visualMetricsEffectiveLayout.value
    .map((layoutItem) => metricCardMap.value.get(layoutItem.key))
    .filter(Boolean),
)

watch(
  displayMetricCards,
  () => {
    scheduleVisualMetricsMeasurement()
  },
  { deep: true, flush: 'post' },
)

watch(
  visualMetricsBaselineCards,
  () => {
    scheduleVisualMetricsMeasurement()
  },
  { deep: true, flush: 'post' },
)

function visualMetricVisibleTooltip(metric) {
  return metric?.layoutVisible
    ? resolveUiText('ui.app.text.position_stats_visual_metric_visible_tooltip')
    : resolveUiText('ui.app.text.position_stats_visual_metric_hidden_tooltip')
}

function scheduleVisualMetricsMeasurement() {
  if (typeof window === 'undefined') return
  if (visualMetricsMeasureFrame) window.cancelAnimationFrame(visualMetricsMeasureFrame)
  visualMetricsMeasureFrame = window.requestAnimationFrame(() => {
    visualMetricsMeasureFrame = null
    nextTick(measureVisualMetricsOverflow)
  })
}

function measureVisualMetricsOverflow() {
  if (!visualMetricsGlassRef.value || visualMetricsEditing.value) {
    visualMetricsExtraHeight.value = 0
    visualMetricsBaselineListMinHeight.value = 0
    return
  }
  const visibleExtraHeight = measureVisualMetricsListExtraHeight(visualMetricsListRef.value)
  const baselineSize = measureVisualMetricsBaselineSize(visualMetricsBaselineListRef.value)
  visualMetricsBaselineListMinHeight.value = baselineSize.minHeight
  const baselineExtraHeight = baselineSize.extraHeight
  visualMetricsExtraHeight.value = Math.max(0, visibleExtraHeight, baselineExtraHeight)
}

function measureVisualMetricsListExtraHeight(listEl) {
  if (!listEl) return 0
  const metricLines = Array.from(listEl.querySelectorAll('.position-stats-visual__metric-line'))
  let extraHeight = 0
  metricLines.forEach((line) => {
    const lineHeight = Number.parseFloat(window.getComputedStyle(line).lineHeight) || 13.2
    const baselineHeight = Math.max(lineHeight, 14)
    const height = line.getBoundingClientRect().height
    extraHeight += Math.max(0, Math.ceil(height - baselineHeight))
  })
  return Math.max(0, extraHeight)
}

function measureVisualMetricsBaselineSize(listEl) {
  if (!listEl) return { minHeight: 0, extraHeight: 0 }
  const computedStyle = window.getComputedStyle(listEl)
  const baseMinHeight = Number.parseFloat(computedStyle.minHeight) || 0
  const gap = Number.parseFloat(computedStyle.rowGap || computedStyle.gap) || 0
  const metricItems = Array.from(listEl.querySelectorAll('.position-stats-visual__metric-item'))
  const contentHeight = metricItems.reduce((total, item, index) => {
    const line = item.querySelector('.position-stats-visual__metric-line')
    const lineHeight = line?.getBoundingClientRect().height || item.getBoundingClientRect().height || 0
    return total + lineHeight + (index > 0 ? gap : 0)
  }, 0)
  const minHeight = Math.max(baseMinHeight, Math.ceil(contentHeight))
  return {
    minHeight,
    extraHeight: Math.max(0, minHeight - baseMinHeight),
  }
}

const chartGroups = computed(() => {
  const grouped = new Map()
  const includeStablecoinValueInChart = chartStablecoinValueShareEnabled.value
  scopedStatsItems.value.forEach((item) => {
    const rows = contributionRows(item)
    if (rows.length) {
      rows.forEach((row) => {
        if (!includeStablecoinValueInChart && isStablecoinValueContribution(row)) return
        const exposure = contributionExposureNumber(row)
        if (exposure === null) return
        const label = chartBaseLabel(item)
        if (!label || label === '--') return
        const current = grouped.get(label) || { key: label, label, netExposure: 0 }
        current.netExposure += exposure
        grouped.set(label, current)
      })
      return
    }
    if (!includeStablecoinValueInChart && isStablecoinValueItem(item)) return
    const label = chartBaseLabel(item)
    if (!label || label === '--') return
    const exposure = metricNumber(item, 'exposure')
    if (exposure === null) return
    const current = grouped.get(label) || { key: label, label, netExposure: 0 }
    current.netExposure += exposure
    grouped.set(label, current)
  })
  return [...grouped.values()]
    .map((item) => ({
      ...item,
      valueAbs: Math.abs(item.netExposure),
    }))
    .filter((item) => item.valueAbs > 0)
    .sort((left, right) => right.valueAbs - left.valueAbs || left.label.localeCompare(right.label, 'en-US'))
})

const chartTotal = computed(() =>
  chartGroups.value.reduce((total, item) => total + item.valueAbs, 0),
)

const chartSlices = computed(() => {
  if (!chartGroups.value.length || chartTotal.value <= 0) return []
  let angleOffset = -Math.PI / 2
  return chartGroups.value.map((item, index) => {
    const ratio = item.valueAbs / chartTotal.value
    const angleSpan = ratio * TAU
    const isActive = hoveredSliceKey.value === item.key
    const startAngle = angleOffset
    const endAngle = angleOffset + angleSpan
    const outerRadius = isActive
      ? CHART_OUTER_RADIUS + CHART_ACTIVE_OUTER_EXTENSION
      : CHART_OUTER_RADIUS
    const slice = {
      key: item.key,
      label: item.label,
      ratio,
      percentageText: `${formatDecimal(ratio * 100, 2)}%`,
      color: CHART_COLORS[index % CHART_COLORS.length],
      path: buildDonutSlicePath(startAngle, endAngle, outerRadius, CHART_INNER_RADIUS),
    }
    angleOffset += angleSpan
    return slice
  })
})

function toggleVisualScope() {
  visualScopeDraft.value = isCheckedScope()
    ? POSITION_STATS_VISUAL_SCOPE_ALL
    : POSITION_STATS_VISUAL_SCOPE_CHECKED
  if (visualMetricsEditing.value) {
    visualMetricsSessionChanged.value = true
  }
}

function toggleChartStablecoinValueShare() {
  if (props.chartStablecoinValueShareSaving) return
  emit('change-chart-stablecoin-value-share', !chartStablecoinValueShareEnabled.value)
}

function toggleEquitySnapshotChartVisible() {
  if (visualMetricsEditing.value || props.equitySnapshotChartVisibleSaving) return
  emit('change-equity-snapshot-chart-visible', !props.equitySnapshotChartVisible)
}

function setHoveredSlice(key) {
  hoveredSliceKey.value = String(key || '').trim()
}

function clearHoveredSlice() {
  hoveredSliceKey.value = ''
}

function isMetricValueStructured(metric) {
  if (visualMetricsEditing.value) return false
  return Boolean(metric?.structuredValue)
}
</script>

<template>
  <div class="position-stats-visual">
    <button
      ref="visualInfoButtonRef"
      type="button"
      class="position-stats-visual__info-btn"
      :aria-label="resolveUiText('ui.app.text.position_stats_visual_info_button_label')"
      :aria-expanded="visualInfoTooltip.visible"
      @mouseenter="showVisualInfoTooltip"
      @mouseleave="scheduleHideVisualInfoTooltip"
      @focus="showVisualInfoTooltip"
      @blur="scheduleHideVisualInfoTooltip"
      @click.stop="showVisualInfoTooltip"
    >
      <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="10" />
        <line x1="12" y1="16" x2="12" y2="12" />
        <line x1="12" y1="8" x2="12.01" y2="8" />
      </svg>
    </button>
    <div class="position-stats-visual__columns">
      <div class="position-stats-visual__column position-stats-visual__column--left">
        <div
          ref="visualMetricsGlassRef"
          class="position-stats-visual__metrics-glass"
          :class="{ 'is-editing': visualMetricsEditing }"
          :style="{
            '--position-stats-visual-extra-height': `${visualMetricsEditing ? 0 : visualMetricsExtraHeight}px`,
            '--position-stats-visual-metrics-list-min-height': `${visualMetricsEditing ? 0 : visualMetricsBaselineListMinHeight}px`,
          }"
        >
          <div class="position-stats-visual__metrics-header">
            <div class="position-stats-visual__metrics-heading">
              <span class="position-stats-visual__metrics-title">
                {{ resolveUiText('ui.app.text.position_stats_visual_metrics_title') }}
              </span>
              <button
                type="button"
                class="position-stats-visual__snapshot-chart-btn"
                :class="{ 'is-active': equitySnapshotChartVisible }"
                :data-position-stats-tooltip="resolveUiText('ui.app.text.position_stats_equity_snapshot_chart_toggle_tooltip')"
                :aria-pressed="equitySnapshotChartVisible"
                :disabled="visualMetricsEditing || equitySnapshotChartVisibleSaving"
                @click="toggleEquitySnapshotChartVisible"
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
                v-if="visualMetricsEditing"
                type="button"
                class="position-stats-visual__scope-btn position-stats-visual__scope-btn--inline"
                :class="{ 'is-checked': isCheckedScope() }"
                :data-position-stats-tooltip="visualScopeButtonTooltip"
                @click="toggleVisualScope"
              >
                <svg
                  v-if="isCheckedScope()"
                  viewBox="0 0 24 24"
                  fill="none"
                  aria-hidden="true"
                >
                  <path fill-rule="evenodd" clip-rule="evenodd" d="M6 3C4.34315 3 3 4.34315 3 6V18C3 19.6569 4.34315 21 6 21H18C19.6569 21 21 19.6569 21 18V6C21 4.34315 19.6569 3 18 3H6ZM17.8 8.6C18.1314 8.15817 18.0418 7.53137 17.6 7.2C17.1582 6.86863 16.5314 6.95817 16.2 7.4L10.8918 14.4776L8.70711 12.2929C8.31658 11.9024 7.68342 11.9024 7.29289 12.2929C6.90237 12.6834 6.90237 13.3166 7.29289 13.7071L10.2929 16.7071C10.4979 16.9121 10.7817 17.018 11.0709 16.9975C11.3601 16.9769 11.6261 16.8319 11.8 16.6L17.8 8.6Z" fill="currentColor"/>
                </svg>
                <span v-else>{{ visualScopeButtonText }}</span>
              </button>
            </div>
            <div class="position-stats-visual__metrics-header-actions">
              <button
                v-if="visualMetricsEditing"
                type="button"
                class="position-stats-visual__metrics-edit-action position-stats-visual__metrics-edit-action--cancel"
                :data-position-stats-tooltip="resolveUiText('ui.app.text.position_stats_visual_metrics_cancel_tooltip')"
                @click="cancelVisualMetricsEdit"
              >
                <svg viewBox="0 0 18 18" aria-hidden="true">
                  <path d="M4.6 4.6 13.4 13.4M13.4 4.6 4.6 13.4"></path>
                </svg>
              </button>
              <button
                v-if="visualMetricsEditing"
                type="button"
                class="position-stats-visual__metrics-edit-action position-stats-visual__metrics-edit-action--confirm"
                :data-position-stats-tooltip="resolveUiText('ui.app.text.position_stats_visual_metrics_save_tooltip')"
                @click="saveVisualMetricsEdit"
              >
                <svg viewBox="0 0 18 18" aria-hidden="true">
                  <path d="M3.2 9.3 7.2 13.2 14.8 4.9"></path>
                </svg>
              </button>
              <button
                type="button"
                class="position-stats-visual__metrics-edit-btn"
                :class="{ 'is-active': visualMetricsEditing, 'is-saving': visualMetricsLayoutSaving || visualScopeSaving }"
                :data-position-stats-tooltip="resolveUiText('ui.app.text.position_stats_visual_metrics_edit_tooltip')"
                :aria-pressed="visualMetricsEditing"
                :disabled="(visualMetricsLayoutSaving || visualScopeSaving) && !visualMetricsEditing"
                @click="toggleVisualMetricsEdit"
              >
                <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path d="M12 15.2A3.2 3.2 0 1 0 12 8.8a3.2 3.2 0 0 0 0 6.4Z"></path>
                  <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06A1.65 1.65 0 0 0 15.08 19.3a1.65 1.65 0 0 0-1 .57l-.08.08a2 2 0 0 1-4 0l-.08-.08a1.65 1.65 0 0 0-1-.57 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.6 15a1.65 1.65 0 0 0-.57-1l-.08-.08a2 2 0 0 1 0-4l.08-.08a1.65 1.65 0 0 0 .57-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 8.92 4.7a1.65 1.65 0 0 0 1-.57l.08-.08a2 2 0 0 1 4 0l.08.08a1.65 1.65 0 0 0 1 .57 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9c.2.3.37.63.48 1l.08.08a2 2 0 0 1 0 4l-.08.08c-.11.37-.28.7-.48 1Z"></path>
                </svg>
              </button>
            </div>
          </div>
          <div
            ref="visualMetricsListRef"
            class="position-stats-visual__metrics-list"
            @dragover="handleVisualMetricListDragOver"
            @drop="handleVisualMetricListDrop"
          >
            <div
              v-for="metric in displayMetricCards"
              :key="metric.key"
              :data-visual-metric-key="metric.key"
              class="position-stats-visual__metric-item"
              :class="{
                'is-hidden-draft': visualMetricsEditing && !metric.layoutVisible,
                'is-dragging': visualMetricDraggingKey === metric.key,
                'has-drop-indicator-before': visualMetricDragOverKey === metric.key && visualMetricDragOverPlacement === 'before',
                'has-drop-indicator-after': visualMetricDragOverKey === metric.key && visualMetricDragOverPlacement === 'after',
              }"
              @dragover="handleVisualMetricDragOver(metric.key, $event)"
              @drop.stop="handleVisualMetricDrop(metric.key, $event)"
              @dragend="clearVisualMetricDragState"
            >
              <div class="position-stats-visual__metric-line">
                <span class="position-stats-visual__metric-label-wrap">
                  <template v-if="visualMetricsEditing">
                    <button
                      type="button"
                      class="position-stats-visual__metric-drag-btn"
                      draggable="true"
                      :data-position-stats-tooltip="resolveUiText('ui.app.text.position_stats_visual_metric_drag_tooltip')"
                      @dragstart="handleVisualMetricDragStart(metric.key, $event)"
                    >
                      <span class="position-stats-visual__metric-drag-dot"></span>
                      <span class="position-stats-visual__metric-drag-dot"></span>
                      <span class="position-stats-visual__metric-drag-dot"></span>
                      <span class="position-stats-visual__metric-drag-dot"></span>
                    </button>
                    <button
                      type="button"
                      class="position-stats-visual__metric-check-btn"
                      :class="{ 'is-checked': metric.layoutVisible }"
                      :data-position-stats-tooltip="visualMetricVisibleTooltip(metric)"
                      @click="toggleVisualMetricVisible(metric.key)"
                    ></button>
                  </template>
                  <span class="position-stats-visual__metric-label-cell">
                    <span
                      class="position-stats-visual__metric-label"
                      :class="{ 'has-tooltip': metric.tooltip }"
                      @pointerenter="showMetricInfoTooltip(metric, $event)"
                      @pointermove="moveMetricInfoTooltip(metric, $event)"
                      @pointerleave="hideMetricInfoTooltip"
                    >
                      {{ metric.label }}
                    </span>
                    <button
                      v-if="visualMetricsEditing && metric.key === 'netAsset'"
                      type="button"
                      class="position-stats-visual__metric-label-switch"
                      @pointerenter="showMetricActionTooltip(resolveUiText('ui.app.text.position_stats_visual_metric_net_asset_switch_tooltip'), $event)"
                      @pointermove="moveMetricActionTooltip(resolveUiText('ui.app.text.position_stats_visual_metric_net_asset_switch_tooltip'), $event)"
                      @pointerleave="hideMetricActionTooltip"
                      @focus="showMetricActionTooltip(resolveUiText('ui.app.text.position_stats_visual_metric_net_asset_switch_tooltip'), $event)"
                      @blur="hideMetricActionTooltip"
                      @click="toggleNetAssetMetricLabel"
                    >
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M18.7153 1.71609C18.3241 1.32351 18.3241 0.687013 18.7153 0.294434C19.1066 -0.0981448 19.7409 -0.0981448 20.1321 0.294434L22.4038 2.57397L22.417 2.58733C23.1935 3.37241 23.1917 4.64056 22.4116 5.42342L20.1371 7.70575C19.7461 8.09808 19.1122 8.09808 18.7213 7.70575C18.3303 7.31342 18.3303 6.67733 18.7213 6.285L20.0018 5L4.99998 5C4.4477 5 3.99998 5.44772 3.99998 6V13C3.99998 13.5523 3.55227 14 2.99998 14C2.4477 14 1.99998 13.5523 1.99998 13V6C1.99998 4.34315 3.34313 3 4.99998 3H19.9948L18.7153 1.71609Z" />
                        <path d="M22 11C22 10.4477 21.5523 10 21 10C20.4477 10 20 10.4477 20 11V18C20 18.5523 19.5523 19 19 19L4.00264 19L5.28213 17.7161C5.67335 17.3235 5.67335 16.687 5.28212 16.2944C4.8909 15.9019 4.2566 15.9019 3.86537 16.2944L1.59369 18.574L1.58051 18.5873C0.803938 19.3724 0.805727 20.6406 1.58588 21.4234L3.86035 23.7058C4.25133 24.0981 4.88523 24.0981 5.2762 23.7058C5.66718 23.3134 5.66718 22.6773 5.2762 22.285L3.99563 21L19 21C20.6568 21 22 19.6569 22 18L22 11Z" />
                      </svg>
                    </button>
                  </span>
                </span>
                <span
                  v-if="visualMetricsEditing"
                  class="position-stats-visual__metric-value"
                >
                  --
                </span>
                <template v-else-if="metric.key === 'profitLossRatio' && metric.structuredValue?.numeratorText">
                  <span
                    class="position-stats-visual__metric-value position-stats-visual__metric-value--ratio"
                    :class="`is-${metric.tone}`"
                  >
                    <span
                      class="position-stats-visual__metric-ratio-numerator"
                      :class="{ 'is-highlight': metric.structuredValue?.highlightNumerator }"
                    >
                      {{ metric.structuredValue.numeratorText }}
                    </span>
                    <span class="position-stats-visual__metric-ratio-separator"> : </span>
                    <span class="position-stats-visual__metric-ratio-denominator">
                      {{ metric.structuredValue.denominatorText }}
                    </span>
                  </span>
                </template>
                <template v-else-if="['netExposure', 'pnl'].includes(metric.key) && isMetricValueStructured(metric)">
                  <span
                    class="position-stats-visual__metric-value position-stats-visual__metric-value--signed"
                    :class="{ 'has-tooltip': metric.showValueTooltip }"
                    @pointerenter="showMetricValueTooltip(metric, $event)"
                    @pointermove="moveMetricValueTooltip(metric, $event)"
                    @pointerleave="hideMetricActionTooltip"
                  >
                    <span
                      v-if="metric.structuredValue.signText"
                      class="position-stats-visual__metric-sign"
                      :class="`is-${metric.structuredValue.signTone}`"
                    >
                      {{ metric.structuredValue.signText }}
                    </span>
                    <span
                      class="position-stats-visual__metric-signed-number"
                      :class="{ [`is-${metric.structuredValue.numberTone}`]: metric.structuredValue.colorNumber }"
                    >
                      {{ metric.structuredValue.numberText }}
                    </span>
                    <span
                      v-if="metric.structuredValue.unitText"
                      class="position-stats-visual__metric-signed-unit"
                    >
                      {{ metric.structuredValue.unitText }}
                    </span>
                  </span>
                </template>
                <template v-else-if="metric.key === 'remainingLiquidity'">
                  <span
                    class="position-stats-visual__metric-value position-stats-visual__metric-value--liquidity"
                    :class="`is-${metric.tone}`"
                  >
                    <span
                      class="position-stats-visual__metric-liquidity-text"
                      :class="{ 'has-tooltip': metric.showValueTooltip }"
                      @pointerenter="showMetricValueTooltip(metric, $event)"
                      @pointermove="moveMetricValueTooltip(metric, $event)"
                      @pointerleave="hideMetricActionTooltip"
                    >{{ metric.value }}</span>
                    <span class="position-stats-visual__liquidity-flask" aria-hidden="true">
                      <svg viewBox="0 0 100 100">
                        <defs>
                          <clipPath :id="liquidityFlaskClipId">
                            <circle cx="50" cy="56" r="32" />
                          </clipPath>
                        </defs>
<g :clip-path="`url(#${liquidityFlaskClipId})`">
                          <!-- 后层波浪 B (将曲线波长拉宽至 120) -->
                          <g :style="{ transform: `translateY(${metric.liquidityWaterOffset}px)` }">
                            <path
                              class="position-stats-visual__liquidity-water position-stats-visual__liquidity-water--b"
                              d="M 0 0 Q 30 -14, 60 0 T 120 0 Q 150 -14, 180 0 T 240 0 L 240 120 L 0 120 Z"
                            />
                          </g>
                          <!-- 前层波浪 A (将曲线波长拉宽至 120) -->
                          <g :style="{ transform: `translateY(${metric.liquidityWaterOffset}px)` }">
                            <path
                              class="position-stats-visual__liquidity-water position-stats-visual__liquidity-water--a"
                              d="M 0 0 Q 30 -14, 60 0 T 120 0 Q 150 -14, 180 0 T 240 0 L 240 120 L 0 120 Z"
                            />
                          </g>
                        </g>
                        <line x1="42.5" y1="15" x2="57.5" y2="15" fill="none" stroke="currentColor" stroke-width="6" stroke-linecap="round" />
                        <circle cx="50" cy="56" r="32" fill="none" stroke="currentColor" stroke-width="6" />
                      </svg>
                    </span>&nbsp;
                    <span class="position-stats-visual__metric-liquidity-percent">
                      {{ metric.liquidityRatioPercentText }}
                    </span>
                  </span>
                </template>
                <template v-else-if="metric.key === 'leverage' && isMetricValueStructured(metric)">
                  <span
                    class="position-stats-visual__metric-value position-stats-visual__metric-value--leverage"
                    :class="`is-${metric.tone}`"
                  >
                    <span class="position-stats-visual__metric-leverage-number">
                      {{ metric.structuredValue.numberText }}
                    </span>
                    <span
                      v-if="metric.structuredValue.unitText"
                      class="position-stats-visual__metric-leverage-unit"
                    >
                      {{ metric.structuredValue.unitText }}
                    </span>
                  </span>
                </template>
                <span
                  v-else
                  class="position-stats-visual__metric-value"
                  :class="[`is-${metric.tone}`, { 'has-tooltip': metric.showValueTooltip }]"
                  @pointerenter="showMetricValueTooltip(metric, $event)"
                  @pointermove="moveMetricValueTooltip(metric, $event)"
                  @pointerleave="hideMetricActionTooltip"
                >
                  {{ metric.value }}
                </span>
              </div>
            </div>
          </div>
          <div
            v-if="!visualMetricsEditing"
            ref="visualMetricsBaselineListRef"
            class="position-stats-visual__metrics-list position-stats-visual__metrics-list--baseline"
            aria-hidden="true"
          >
            <div
              v-for="metric in visualMetricsBaselineCards"
              :key="`${metric.key}-baseline`"
              class="position-stats-visual__metric-item"
            >
              <div class="position-stats-visual__metric-line">
                <span class="position-stats-visual__metric-label-wrap">
                  <span class="position-stats-visual__metric-label-cell">
                    <span class="position-stats-visual__metric-label">
                      {{ metric.label }}
                    </span>
                  </span>
                </span>
                <span
                  class="position-stats-visual__metric-value"
                  :class="`is-${metric.tone}`"
                >
                  {{ metric.value }}
                </span>
              </div>
            </div>
          </div>
        </div>

        <div class="position-stats-visual__actions">
          <div class="position-stats-visual__action-row">
            <button
              type="button"
              class="position-stats-visual__action-btn"
              :disabled="!canCheckAll"
              @click="emit('check-all')"
            >
              {{ resolveUiText('ui.app.text.position_stats_visual_check_all') }}
            </button>
            <button
              type="button"
              class="position-stats-visual__action-btn"
              :disabled="!canUncheckAll"
              @click="emit('uncheck-all')"
            >
              {{ resolveUiText('ui.app.text.position_stats_visual_uncheck_all') }}
            </button>
          </div>
          <div class="position-stats-visual__action-row">
            <button
              type="button"
              class="position-stats-visual__action-btn"
              :disabled="!canRepartitionByMarketTag"
              :data-position-stats-tooltip="resolveUiText('ui.app.text.position_stats_visual_repartition_by_market_tag_tooltip')"
              @click="emit('repartition-by-market-tag')"
            >
              {{ resolveUiText('ui.app.text.position_stats_visual_repartition_by_market_tag') }}
            </button>
            <button
              type="button"
              class="position-stats-visual__action-btn"
              :disabled="!canSortByAbsExposure"
              @click="emit('sort-by-abs-exposure')"
            >
              {{ resolveUiText('ui.app.text.position_stats_visual_sort_by_abs_exposure') }}
            </button>
          </div>
        </div>

        <div class="position-stats-visual__left-footer settings-compact-control-row">
          <label
            class="position-stats-visual__footer-label settings-compact-control-label"
            for="position-stats-hidden-small-threshold"
            :data-position-stats-tooltip="hiddenSmallLabelTooltip"
          >
            {{ hiddenSmallLabel }}
          </label>
          <div
            class="input-wrapper prefix-input suffix-input settings-inline-input-shell position-stats-visual__hidden-small-input settings-compact-control-input"
          >
            <span class="prefix settings-inline-input-shell__prefix position-stats-visual__hidden-small-prefix">≤</span>
            <input
              id="position-stats-hidden-small-threshold"
              autocomplete="off"
              type="text"
              inputmode="decimal"
              spellcheck="false"
              class="no-border"
              :value="hiddenSmallThresholdDraft"
              :placeholder="hiddenSmallThresholdPlaceholder"
              :disabled="hiddenSmallThresholdSaving"
              @input="emit('input-hidden-small-threshold', $event)"
              @focus="emit('focus-hidden-small-threshold', $event)"
              @blur="emit('blur-hidden-small-threshold', $event)"
              @keydown.enter.prevent="emit('save-hidden-small-threshold')"
            />
            <span class="suffix settings-inline-input-shell__suffix position-stats-visual__hidden-small-suffix">U</span>
          </div>
          <button
            type="button"
            class="position-stats-visual__save-btn settings-compact-control-save-btn"
            :disabled="!canSaveHiddenSmallThreshold"
            @click="emit('save-hidden-small-threshold')"
          >
            {{ resolveUiText('ui.app.text.settings_position_data_save_button') }}
          </button>
        </div>
      </div>

      <div class="position-stats-visual__column position-stats-visual__column--right">
        <button
          type="button"
          class="position-stats-visual__unit-btn"
          :class="[
            `is-${normalizedStablecoinValueScope}`,
            { 'is-saving': stablecoinValueScopeSaving },
          ]"
          :data-position-stats-tooltip="stablecoinValueScopeTooltip"
          :disabled="stablecoinValueScopeSaving"
          @click.stop="cycleStablecoinValueScope"
        >
          <span class="position-stats-visual__unit-icon-stack" aria-hidden="true">
            <svg class="position-stats-visual__unit-icon position-stats-visual__unit-icon--usdt" viewBox="0 0 32 32">
              <g fill="none" fill-rule="evenodd">
                <circle cx="16" cy="16" r="16" fill="#26A17B" />
                <path fill="#FFF" d="M17.922 17.383v-.002c-.11.008-.677.042-1.942.042-1.01 0-1.721-.03-1.971-.042v.003c-3.888-.171-6.79-.848-6.79-1.658 0-.809 2.902-1.486 6.79-1.66v2.644c.254.018.982.061 1.988.061 1.207 0 1.812-.05 1.925-.06v-2.643c3.88.173 6.775.85 6.775 1.658 0 .81-2.895 1.485-6.775 1.657m0-3.59v-2.366h5.414V7.819H8.595v3.608h5.414v2.365c-4.4.202-7.709 1.074-7.709 2.118 0 1.044 3.309 1.915 7.709 2.118v7.582h3.913v-7.584c4.393-.202 7.694-1.073 7.694-2.116 0-1.043-3.301-1.914-7.694-2.117" />
              </g>
            </svg>
            <svg
              v-if="normalizedStablecoinValueScope === STABLECOIN_VALUE_SCOPE_MAINSTREAM"
              class="position-stats-visual__unit-icon position-stats-visual__unit-icon--mainstream"
              viewBox="0 0 397.1 397.1"
            >
              <defs>
                <radialGradient id="positionStatsVisualUnitMainstreamFill" cx="-105.9487" cy="595.9377" r="1" gradientTransform="matrix(2.517574e-14 411.151 289.409 -1.772119e-14 -172270.75 43621.418)" gradientUnits="userSpaceOnUse">
                  <stop offset="3.125000e-02" stop-color="#3A3A3A" />
                  <stop offset="1" stop-color="#1C1C1C" />
                </radialGradient>
                <linearGradient id="positionStatsVisualUnitMainstreamStroke" gradientUnits="userSpaceOnUse" x1="198.5745" y1="399.1429" x2="198.5745" y2="1.994" gradientTransform="matrix(1 0 0 -1 0 399.1429)">
                  <stop offset="0" stop-color="#FFFFFF" />
                  <stop offset="1" stop-color="#111111" />
                </linearGradient>
              </defs>
              <path fill="#111111" stroke="#111111" stroke-width="7.0536" d="M198.6,7.1L198.6,7.1c105.8,0,191.5,85.7,191.5,191.5v0c0,105.7-85.7,191.5-191.5,191.5h0  C92.8,390.1,7.1,304.3,7.1,198.6v0C7.1,92.8,92.8,7.1,198.6,7.1z" />
              <path fill="url(#positionStatsVisualUnitMainstreamFill)" fill-opacity="0.7" d="M198.6,3.6L198.6,3.6c-107.7,0-195,87.3-195,195v0c0,107.7,87.3,195,195,195h0c107.7,0,195-87.3,195-195v0  C393.6,90.9,306.3,3.6,198.6,3.6z" />
              <path fill="none" stroke="url(#positionStatsVisualUnitMainstreamStroke)" stroke-width="7.1429" d="M198.6,3.6L198.6,3.6c-107.7,0-195,87.3-195,195v0c0,107.7,87.3,195,195,195h0c107.7,0,195-87.3,195-195v0  C393.6,90.9,306.3,3.6,198.6,3.6z" />
              <path fill="#FFFFFF" fill-rule="evenodd" clip-rule="evenodd" d="M167.4,38.1C92.1,52.6,35.2,118.9,35.2,198.4s56.9,145.8,132.2,160.3v-15.3c-67-14.3-117.2-73.8-117.2-145  s50.2-130.7,117.2-145V38.1z M229.8,53.5V38.2c75.2,14.6,131.9,80.8,131.9,160.2s-56.7,145.6-131.9,160.2v-15.3  c66.8-14.4,116.9-73.8,116.9-144.9S296.6,67.9,229.8,53.5z" />
              <path fill="#FFFFFF" d="M221.7,193c12.5,2.4,22.1,7,29,13.7c6.9,6.6,10.3,15.1,10.3,25.4v16.3c0,12.4-4.5,22.4-13.4,30  c-8.9,7.5-20.7,11.2-35.2,11.2h-5v25.9h-17.2v-25.9h-5.3c-9.6,0-18-2.1-25.4-6.4c-7.3-4.4-13.1-10.5-17.2-18.3c-4-8-6-17.1-6-27.5  h17.2c0,10.5,2.9,19.1,8.6,25.7c5.9,6.4,13.7,9.7,23.2,9.7h26.6c9.4,0,17-2.2,22.8-6.6c5.7-4.6,8.6-10.5,8.6-17.8v-16.3  c0-5.8-2.2-10.7-6.5-14.8c-4.2-4.1-9.9-6.7-17.2-7.9l-43.1-7.6c-12.1-2.2-21.6-6.8-28.3-13.7c-6.7-7-10.1-15.7-10.1-26.2v-13.7  c0-12.4,4.3-22.2,12.9-29.5c8.8-7.5,20.4-11.2,34.7-11.2h4.3V81.6h17.2v25.9h5.5c13.6,0,24.5,4.4,32.8,13.2  c8.3,8.6,12.5,20.1,12.5,34.3h-17.2c0-9.3-2.6-16.8-7.7-22.4c-5.1-5.6-11.9-8.4-20.4-8.4h-27.1c-9.1,0-16.4,2.2-21.8,6.6  c-5.4,4.2-8.1,10-8.1,17.3v13.7c0,5.9,2,10.9,6,15c4.2,4.1,9.8,6.8,17,8.1L221.7,193z" />
            </svg>
            <svg class="position-stats-visual__unit-icon position-stats-visual__unit-icon--usdc" viewBox="0 0 32 32">
              <g fill="none">
                <circle fill="#3E73C4" cx="16" cy="16" r="16" />
                <g fill="#FFF">
                  <path d="M20.022 18.124c0-2.124-1.28-2.852-3.84-3.156-1.828-.243-2.193-.728-2.193-1.578 0-.85.61-1.396 1.828-1.396 1.097 0 1.707.364 2.011 1.275a.458.458 0 0 0 .427.303h.975a.416.416 0 0 0 .427-.425v-.06a3.04 3.04 0 0 0-2.743-2.489V9.142c0-.243-.183-.425-.487-.486h-.915c-.243 0-.426.182-.487.486v1.396c-1.829.242-2.986 1.456-2.986 2.974 0 2.002 1.218 2.791 3.778 3.095 1.707.303 2.255.668 2.255 1.639 0 .97-.853 1.638-2.011 1.638-1.585 0-2.133-.667-2.316-1.578-.06-.242-.244-.364-.427-.364h-1.036a.416.416 0 0 0-.426.425v.06c.243 1.518 1.219 2.61 3.23 2.914v1.457c0 .242.183.425.487.485h.915c.243 0 .426-.182.487-.485V21.34c1.829-.303 3.047-1.578 3.047-3.217z" />
                  <path d="M12.892 24.497c-4.754-1.7-7.192-6.98-5.424-11.653.914-2.55 2.925-4.491 5.424-5.402.244-.121.365-.303.365-.607v-.85c0-.242-.121-.424-.365-.485-.061 0-.183 0-.244.06a10.895 10.895 0 0 0-7.13 13.717c1.096 3.4 3.717 6.01 7.13 7.102.244.121.488 0 .548-.243.061-.06.061-.122.061-.243v-.85c0-.182-.182-.424-.365-.546zm6.46-18.936c-.244-.122-.488 0-.548.242-.061.061-.061.122-.061.243v.85c0 .243.182.485.365.607 4.754 1.7 7.192 6.98 5.424 11.653-.914 2.55-2.925 4.491-5.424 5.402-.244.121-.365.303-.365.607v.85c0 .242.121.424.365.485.061 0 .183 0 .244-.06a10.895 10.895 0 0 0 7.13-13.717c-1.096-3.46-3.778-6.07-7.13-7.162z" />
                </g>
              </g>
            </svg>
            <span v-if="normalizedStablecoinValueScope === STABLECOIN_VALUE_SCOPE_MAINSTREAM" class="position-stats-visual__unit-plus">+14</span>
          </span>
        </button>
        <button
          type="button"
          class="position-stats-visual__chart-share-btn"
          :class="{ 'is-active': chartStablecoinValueShareEnabled }"
          :data-position-stats-tooltip="chartStablecoinValueShareTooltip"
          :aria-label="resolveUiText('ui.app.text.position_stats_visual_stablecoin_value_share_label')"
          :aria-pressed="chartStablecoinValueShareEnabled"
          :disabled="chartStablecoinValueShareSaving"
          @click.stop="toggleChartStablecoinValueShare"
        >
          <svg
            v-if="chartStablecoinValueShareEnabled"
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
            <path
              d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"
            ></path>
            <line x1="1" y1="1" x2="23" y2="23"></line>
          </svg>
        </button>
        <div class="position-stats-visual__chart-area">
          <button
            type="button"
            class="position-stats-visual__asset-filter-btn"
            :data-position-stats-tooltip="resolveUiText('ui.app.text.position_stats_asset_filter_tooltip')"
            :aria-label="resolveUiText('ui.app.text.position_stats_asset_filter_button_label')"
            :aria-expanded="assetFilterModalOpen"
            @click.stop="openAssetFilterModal"
          >
            <span
              v-if="assetFilterEmpty"
              class="exclamation-icon position-stats-visual__asset-filter-empty-hint"
              aria-hidden="true"
            >!</span>
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path
                d="M8 6.00067L21 6.00139M8 12.0007L21 12.0015M8 18.0007L21 18.0015M3.5 6H3.51M3.5 12H3.51M3.5 18H3.51M4 6C4 6.27614 3.77614 6.5 3.5 6.5C3.22386 6.5 3 6.27614 3 6C3 5.72386 3.22386 5.5 3.5 5.5C3.77614 5.5 4 5.72386 4 6ZM4 12C4 12.2761 3.77614 12.5 3.5 12.5C3.22386 12.5 3 12.2761 3 12C3 11.7239 3.22386 11.5 3.5 11.5C3.77614 11.5 4 11.7239 4 12ZM4 18C4 18.2761 3.77614 18.5 3.5 18.5C3.22386 18.5 3 18.2761 3 18C3 17.7239 3.22386 17.5 3.5 17.5C3.77614 17.5 4 17.7239 4 18Z"
              />
            </svg>
          </button>
          <div class="position-stats-visual__chart-shell">
            <svg
              v-if="chartSlices.length"
              class="position-stats-visual__chart-svg"
              :viewBox="`0 0 ${CHART_SIZE} ${CHART_SIZE}`"
              aria-hidden="true"
            >
              <circle
                :cx="CHART_CENTER_X"
                :cy="CHART_CENTER_Y"
                :r="(CHART_OUTER_RADIUS + CHART_INNER_RADIUS) / 2"
                :stroke-width="CHART_TRACK_STROKE_WIDTH"
                class="position-stats-visual__chart-track"
              />
              <g
                v-for="slice in chartSlices"
                :key="slice.key"
                @mouseenter="setHoveredSlice(slice.key)"
                @mouseleave="clearHoveredSlice"
              >
                <path
                  :d="slice.path"
                  class="position-stats-visual__chart-slice"
                  :class="{ 'is-active': hoveredSliceKey === slice.key }"
                  :fill="slice.color"
                />
              </g>
            </svg>
            <div v-else class="position-stats-visual__chart-empty">
              {{ resolveUiText('ui.app.text.position_stats_visual_chart_empty') }}
            </div>
          </div>

          <div class="position-stats-visual__legend-scroll">
            <div class="position-stats-visual__legend-grid">
              <button
                v-for="slice in chartSlices"
                :key="`${slice.key}-legend`"
                type="button"
                class="position-stats-visual__legend-item"
                :class="{ 'is-active': hoveredSliceKey === slice.key }"
                @mouseenter="setHoveredSlice(slice.key)"
                @mouseleave="clearHoveredSlice"
                @focus="setHoveredSlice(slice.key)"
                @blur="clearHoveredSlice"
              >
                <span class="position-stats-visual__legend-swatch" :style="{ backgroundColor: slice.color }"></span>
                <span class="position-stats-visual__legend-meta">
                  <span class="position-stats-visual__legend-text">{{ slice.label }}</span>
                  <span class="position-stats-visual__legend-ratio">{{ slice.percentageText }}</span>
                </span>
              </button>
            </div>
          </div>
        </div>

        <div class="position-stats-visual__right-footer">
          <div class="position-stats-visual__aggregation-degree">
            <label
              class="position-stats-visual__footer-label"
              for="position-stats-aggregation-degree-trigger"
            >
              {{ resolveUiText('ui.app.text.position_stats_aggregation_degree_label') }}
            </label>
            <div
              ref="aggregationDropdownRef"
              class="position-stats-visual__aggregation-select-shell"
              :class="{
                'is-open': aggregationDropdownOpen,
                'is-disabled': aggregationDegreeSaving,
              }"
            >
              <button
                id="position-stats-aggregation-degree-trigger"
                type="button"
                class="position-stats-visual__aggregation-trigger"
                :disabled="aggregationDegreeSaving"
                @click="toggleAggregationDropdown"
              >
                <span class="position-stats-visual__aggregation-trigger-text">
                  {{ currentAggregationDegreeOption?.label || aggregationDegreeSelectValue }}
                </span>
                <svg class="position-stats-visual__aggregation-trigger-arrow" viewBox="0 0 1024 1024" aria-hidden="true">
                  <path
                    d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
                    fill="currentColor"
                  ></path>
                </svg>
              </button>
              <div
                v-if="aggregationDropdownOpen"
                class="position-stats-visual__aggregation-dropdown"
              >
                <button
                  v-for="option in aggregationDegreeDisplayOptions"
                  :key="option.id"
                  type="button"
                  class="position-stats-visual__aggregation-option"
                  v-option-title
                  :class="{ 'is-selected': option.id === normalizeAggregationDegree(aggregationDegreeSelectValue) }"
                  @click="selectAggregationDegree(option.id)"
                  @pointerenter="showAggregationOptionTooltip(option, $event)"
                  @pointermove="moveAggregationOptionTooltip(option, $event)"
                  @pointerleave="hideAggregationOptionTooltip"
                >
                  {{ option.label }}
                </button>
              </div>
            </div>
          </div>

          <button
            type="button"
            class="position-stats-visual__add-section-btn"
            :disabled="addSectionSaving"
            @click="emit('add-section')"
          >
            {{ resolveUiText('ui.app.text.position_stats_add_section_tooltip') }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="runtimeErrorText" class="position-stats-visual__runtime-error">
      {{ runtimeErrorText }}
    </div>
    <Teleport to="body">
      <div
        v-if="metricInfoTooltip.visible"
        class="position-stats-visual__floating-tooltip"
        :style="{
          left: `${metricInfoTooltip.left}px`,
          top: `${metricInfoTooltip.top}px`,
        }"
      >
        {{ metricInfoTooltip.text }}
      </div>
    </Teleport>
    <Teleport to="body">
      <div
        v-if="metricActionTooltip.visible"
        class="position-stats-visual__floating-tooltip"
        :style="{
          left: `${metricActionTooltip.left}px`,
          top: `${metricActionTooltip.top}px`,
        }"
      >
        {{ metricActionTooltip.text }}
      </div>
    </Teleport>
    <Teleport to="body">
      <div
        v-if="visualInfoTooltip.visible"
        ref="visualInfoTooltipRef"
        class="position-stats-visual__info-tooltip"
        :style="{
          left: `${visualInfoTooltip.left}px`,
          top: `${visualInfoTooltip.top}px`,
        }"
        @mouseenter="clearVisualInfoHideTimer"
        @mouseleave="scheduleHideVisualInfoTooltip"
      >
        <div class="position-stats-visual__info-tooltip-item">
          <span>{{ resolveUiText('ui.app.text.position_stats_visual_info_item_1_before_position_data') }}</span>
          <TooltipJumpButton
            :label="resolveUiText('ui.app.text.position_stats_visual_info_position_data_link_label')"
            @click.stop="openSettingsSection(SETTINGS_SECTION_ID_POSITION_DATA)"
          />
          <span>{{ resolveUiText('ui.app.text.position_stats_visual_info_item_1_between_position_and_order_data') }}</span>
          <TooltipJumpButton
            :label="resolveUiText('ui.app.text.position_stats_visual_info_order_data_link_label')"
            @click.stop="openSettingsSection(SETTINGS_SECTION_ID_ORDER_DATA)"
          />
          <span>{{ resolveUiText('ui.app.text.position_stats_visual_info_item_1_between_order_and_subscription_data') }}</span>
          <TooltipJumpButton
            :label="resolveUiText('ui.app.text.position_stats_visual_info_subscription_data_link_label')"
            @click.stop="openSettingsSection(SETTINGS_SECTION_ID_SUBSCRIPTION_DATA)"
          />
          <span>{{ resolveUiText('ui.app.text.position_stats_visual_info_item_1_after_subscription_data_link') }}</span>
        </div>
        <div class="position-stats-visual__info-tooltip-item">
          {{ resolveUiText('ui.app.text.position_stats_visual_info_item_2') }}
        </div>
        <div class="position-stats-visual__info-tooltip-item">
          {{ resolveUiText('ui.app.text.position_stats_visual_info_item_3') }}
        </div>
        <div class="position-stats-visual__info-tooltip-item">
          {{ resolveUiText('ui.app.text.position_stats_visual_info_item_4') }}
        </div>
      </div>
    </Teleport>
    <Teleport to="body">
      <div
        v-if="aggregationOptionTooltip.visible"
        class="position-stats-visual__aggregation-option-tooltip"
        :style="{
          left: `${aggregationOptionTooltip.left}px`,
          top: `${aggregationOptionTooltip.top}px`,
        }"
      >
        <div class="position-stats-visual__aggregation-option-tooltip-title">
          <template
            v-for="(segment, segmentIndex) in aggregationOptionTooltip.titleSegments"
            :key="`aggregation-option-tooltip-${segmentIndex}`"
          >
            <span
              :class="{
                'position-stats-visual__aggregation-option-tooltip-highlight': segment.highlighted,
              }"
            >
              {{ segment.text }}
            </span>
          </template>
        </div>
        <div class="position-stats-visual__aggregation-option-tooltip-desc">
          <template
            v-for="(segment, segmentIndex) in aggregationOptionTooltip.descSegments"
            :key="`aggregation-option-tooltip-desc-${segmentIndex}`"
          >
            <span
              :class="{
                'position-stats-visual__aggregation-option-tooltip-highlight': segment.highlighted,
              }"
            >
              {{ segment.text }}
            </span>
          </template>
        </div>
      </div>
    </Teleport>
    <PositionStatsAssetFilterModal
      v-if="assetFilterModalOpen"
      :account-options="accountOptions"
      :sections="sections"
      :asset-filter="assetFilter"
      :saving="assetFilterSaving"
      @close="closeAssetFilterModal"
      @save="saveAssetFilter"
    />
  </div>
</template>

<style scoped>
.position-stats-visual {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: auto;
  min-height: 353px;
}

.position-stats-visual__info-btn {
  position: absolute;
  top: -3px;
  right: -6px;
  z-index: 5;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  cursor: help;
  transition: color 0.18s ease, transform 0.18s ease;
}

.position-stats-visual__info-btn:hover,
.position-stats-visual__info-btn:focus-visible,
.position-stats-visual__info-btn[aria-expanded='true'] {
  color: var(--accent-gold);
  transform: translateY(-1px);
}

.position-stats-visual__info-btn svg {
  width: 16px;
  height: 16px;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.position-stats-visual__columns {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 16px;
  flex: 1 0 auto;
  min-height: 0;
}

.position-stats-visual__column {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}

.position-stats-visual__column--right {
  position: relative;
  padding-bottom: 28px;
}

.position-stats-visual__action-btn,
.position-stats-visual__add-section-btn,
.position-stats-visual__aggregation-select {
  min-height: 24px;
  border: 1px solid color-mix(in srgb, var(--border-color) 84%, transparent 16%);
  border-radius: 8px;
  background: color-mix(in srgb, var(--bg-input) 86%, transparent 14%);
  color: var(--text-primary);
  font-size: 10px;
  line-height: 1.2;
  transition:
    border-color 0.18s ease,
    background-color 0.18s ease,
    box-shadow 0.18s ease,
    transform 0.18s ease;
}

.position-stats-visual__add-section-btn,
.position-stats-visual__action-btn {
  padding: 0 10px;
}

.position-stats-visual__scope-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 20px;
  min-height: 20px;
  padding: 0 3px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--accent-gold);
  cursor: pointer;
  font-size: 10px;
  font-weight: 700;
  line-height: 1;
  white-space: nowrap;
}

.position-stats-visual__scope-btn svg {
  width: 16px;
  height: 16px;
  display: block;
}

.position-stats-visual__scope-btn.is-checked {
  color: var(--accent-gold);
}

:global([data-theme='light']) .position-stats-visual__scope-btn.is-checked {
  color: var(--accent-gold);
}

.position-stats-visual__unit-btn {
  position: absolute;
  top: 88px;
  left: 50%;
  z-index: 2;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border: none;
  background: transparent;
  color: inherit;
  cursor: pointer;
  transform: translate(-50%, -50%);
}

.position-stats-visual__chart-share-btn {
  position: absolute;
  top: 132.8px;
  left: 50%;
  z-index: 2;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 13px;
  height: 13px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  transform: translate(-50%, -50%);
}

.position-stats-visual__asset-filter-btn {
  position: absolute;
  top: -3px;
  left: calc(50% - 142px);
  z-index: 3;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  transition: color 0.18s ease, transform 0.18s ease;
}

.position-stats-visual__asset-filter-btn:hover,
.position-stats-visual__asset-filter-btn:focus-visible,
.position-stats-visual__asset-filter-btn[aria-expanded='true'] {
  color: var(--accent-gold);
  transform: translateY(-1px);
}

.position-stats-visual__asset-filter-btn svg {
  width: 16px;
  height: 16px;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.position-stats-visual__asset-filter-empty-hint {
  pointer-events: none;
}

.position-stats-visual__unit-icon-stack {
  position: relative;
  display: block;
  width: 18px;
  height: 18px;
}

.position-stats-visual__unit-icon {
  position: absolute;
  top: 0;
  left: 0;
  width: 18px;
  height: 18px;
  display: block;
  transition:
    opacity 0.18s ease,
    transform 0.22s ease;
}

.position-stats-visual__unit-icon--usdc {
  z-index: 2;
}

.position-stats-visual__unit-icon--usdt {
  z-index: 1;
  opacity: 0;
}

.position-stats-visual__unit-icon--mainstream {
  z-index: 0;
  opacity: 0;
}

.position-stats-visual__unit-btn.is-usdc_usdt .position-stats-visual__unit-icon--usdc {
  transform: translateX(-4px);
}

.position-stats-visual__unit-btn.is-usdc_usdt .position-stats-visual__unit-icon--usdt {
  opacity: 1;
  transform: translateX(4px);
}

.position-stats-visual__unit-btn.is-mainstream_stablecoins .position-stats-visual__unit-icon--usdc {
  transform: translateX(-8px);
}

.position-stats-visual__unit-btn.is-mainstream_stablecoins .position-stats-visual__unit-icon--usdt {
  opacity: 1;
  transform: translateX(0);
}

.position-stats-visual__unit-btn.is-mainstream_stablecoins .position-stats-visual__unit-icon--mainstream {
  opacity: 1;
  transform: translateX(8px);
}

.position-stats-visual__unit-btn.is-usdc_usdt:hover .position-stats-visual__unit-icon--usdc,
.position-stats-visual__unit-btn.is-usdc_usdt:focus-visible .position-stats-visual__unit-icon--usdc {
  transform: translateX(-11px);
}

.position-stats-visual__unit-btn.is-usdc_usdt:hover .position-stats-visual__unit-icon--usdt,
.position-stats-visual__unit-btn.is-usdc_usdt:focus-visible .position-stats-visual__unit-icon--usdt {
  transform: translateX(11px);
}

.position-stats-visual__unit-btn.is-mainstream_stablecoins:hover .position-stats-visual__unit-icon--usdc,
.position-stats-visual__unit-btn.is-mainstream_stablecoins:focus-visible .position-stats-visual__unit-icon--usdc {
  transform: translateX(-16px);
}

.position-stats-visual__unit-btn.is-mainstream_stablecoins:hover .position-stats-visual__unit-icon--usdt,
.position-stats-visual__unit-btn.is-mainstream_stablecoins:focus-visible .position-stats-visual__unit-icon--usdt {
  transform: translateX(0);
}

.position-stats-visual__unit-btn.is-mainstream_stablecoins:hover .position-stats-visual__unit-icon--mainstream,
.position-stats-visual__unit-btn.is-mainstream_stablecoins:focus-visible .position-stats-visual__unit-icon--mainstream {
  transform: translateX(16px);
}

.position-stats-visual__unit-plus {
  position: absolute;
  right: -14px;
  bottom: -7px;
  z-index: 3;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 11px;
  padding: 0 3px;
  border-radius: 999px;
  background: var(--bg-panel);
  color: var(--text-primary);
  font-size: 8px;
  font-weight: 700;
  line-height: 1;
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--border-color) 80%, transparent 20%);
}

.position-stats-visual__unit-btn:disabled,
.position-stats-visual__chart-share-btn:disabled {
  cursor: not-allowed;
  opacity: 0.62;
}

.position-stats-visual__chart-share-btn:hover:not(:disabled),
.position-stats-visual__chart-share-btn:focus-visible {
  color: var(--text-primary);
}

.position-stats-visual__chart-share-btn svg {
  width: 100%;
  height: 100%;
  display: block;
}

.position-stats-visual__scope-btn:hover:not(:disabled) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.position-stats-visual__action-btn:hover:not(:disabled),
.position-stats-visual__action-btn:focus-visible {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent-gold) 40%, transparent 60%);
}

.position-stats-visual__add-section-btn:hover:not(:disabled),
.position-stats-visual__aggregation-select:hover:not(:disabled) {
  border-color: color-mix(in srgb, var(--accent-primary) 38%, var(--border-color) 62%);
  background: color-mix(in srgb, var(--bg-input) 82%, rgba(255, 255, 255, 0.1) 18%);
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.12);
}

.position-stats-visual__action-btn:hover:not(:disabled) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
  background: color-mix(in srgb, var(--bg-input) 88%, rgba(255, 215, 0, 0.08) 12%);
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.12);
}

.position-stats-visual__scope-btn:disabled,
.position-stats-visual__action-btn:disabled,
.position-stats-visual__add-section-btn:disabled,
.position-stats-visual__aggregation-select:disabled {
  cursor: not-allowed;
  opacity: 0.52;
  box-shadow: none;
}

.position-stats-visual__metrics-glass {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 0;
  min-height: calc(255px + var(--position-stats-visual-extra-height, 0px));
  padding: 6px 12px 12px;
  border-radius: 16px;
  border: 1px solid rgba(255, 255, 255, 0.22);
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.16), rgba(255, 255, 255, 0.05) 58%, rgba(255, 255, 255, 0.02)),
    linear-gradient(135deg, rgba(255, 255, 255, 0.12), rgba(255, 255, 255, 0) 62%);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.26),
    inset 0 -1px 0 rgba(255, 255, 255, 0.05),
    0 12px 24px rgba(15, 23, 42, 0.1);
  backdrop-filter: blur(12px) saturate(132%);
  -webkit-backdrop-filter: blur(12px) saturate(132%);
  position: relative;
  overflow: hidden;
}

.position-stats-visual__metrics-glass.is-editing {
  border-color: color-mix(in srgb, var(--accent-gold) 76%, transparent 24%);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.26),
    inset 0 -1px 0 rgba(255, 255, 255, 0.05),
    0 0 0 1px color-mix(in srgb, var(--accent-gold) 26%, transparent 74%),
    0 0 18px color-mix(in srgb, var(--accent-gold) 18%, transparent 82%),
    0 12px 24px rgba(15, 23, 42, 0.1);
}

.position-stats-visual__metrics-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-width: 0;
  min-height: 26px;
}

.position-stats-visual__metrics-heading {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
}

.position-stats-visual__metrics-title {
  min-width: 0;
  color: var(--text-primary);
  font-size: 15px;
  font-weight: 700;
  line-height: 1.15;
  white-space: nowrap;
}

.position-stats-visual__metrics-header-actions {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  margin-right: -4px;
  min-width: 0;
}

.position-stats-visual__snapshot-chart-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  transition:
    color 0.18s ease,
    opacity 0.18s ease,
    transform 0.18s ease;
}

.position-stats-visual__snapshot-chart-btn.is-active {
  color: var(--text-primary);
}

.position-stats-visual__snapshot-chart-btn:hover:not(:disabled),
.position-stats-visual__snapshot-chart-btn:focus-visible {
  color: var(--text-primary);
  transform: translateY(-1px);
  outline: none;
}

.position-stats-visual__snapshot-chart-btn.is-active:hover:not(:disabled),
.position-stats-visual__snapshot-chart-btn.is-active:focus-visible {
  color: var(--text-primary);
}

.position-stats-visual__snapshot-chart-btn:disabled {
  cursor: not-allowed;
  opacity: 0.42;
  transform: none;
}

.position-stats-visual__snapshot-chart-btn svg {
  width: 17px;
  height: 14px;
  display: block;
}

.position-stats-visual__metrics-edit-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  padding: 0;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: color-mix(in srgb, var(--text-tertiary) 52%, transparent 48%);
  cursor: pointer;
  transition:
    color 0.18s ease,
    background-color 0.18s ease,
    transform 0.18s ease;
}

.position-stats-visual__metrics-edit-btn:hover:not(:disabled),
.position-stats-visual__metrics-edit-btn:focus-visible {
  color: color-mix(in srgb, var(--text-tertiary) 70%, transparent 30%);
  background: transparent;
  transform: none;
}

.position-stats-visual__metrics-edit-btn.is-active {
  color: var(--accent-gold);
  background: transparent;
  transform: none;
}

.position-stats-visual__metrics-edit-btn:disabled {
  cursor: not-allowed;
  opacity: 0.62;
  transform: none;
}

.position-stats-visual__metrics-edit-btn svg {
  width: 16px;
  height: 16px;
  stroke: currentColor;
  stroke-width: 1.25;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.position-stats-visual__metrics-edit-btn.is-active svg {
  stroke-width: 1.9;
}

.position-stats-visual__metrics-edit-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  height: 14px;
  padding: 0;
  border: none;
  border-radius: 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition:
    color 0.18s ease,
    transform 0.18s ease;
}

.position-stats-visual__metrics-edit-action svg {
  display: block;
  width: 14px;
  height: 14px;
  fill: none;
}

.position-stats-visual__metrics-edit-action path {
  fill: none;
  stroke: currentColor;
  stroke-width: 2.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.position-stats-visual__metrics-edit-action--confirm {
  color: var(--accent-green);
}

.position-stats-visual__metrics-edit-action--cancel {
  color: var(--accent-red);
}

.position-stats-visual__metrics-edit-action--confirm:hover {
  color: var(--accent-green);
}

.position-stats-visual__metrics-edit-action--cancel:hover {
  color: var(--accent-red);
}

.position-stats-visual__metrics-edit-action:hover {
  transform: scale(1.12);
}

.position-stats-visual__metrics-list {
  display: flex;
  flex-direction: column;
  justify-content: space-evenly;
  flex: 0 0 auto;
  gap: 8px;
  min-height: max(
    calc(255px - 6px - 12px - 26px - 6px),
    var(--position-stats-visual-metrics-list-min-height, 0px)
  );
  align-items: stretch;
}

.position-stats-visual__metrics-glass.is-editing .position-stats-visual__metrics-list {
  justify-content: flex-start;
  gap: 8px;
  min-height: 0;
}

.position-stats-visual__metrics-list--baseline {
  position: absolute;
  top: 38px;
  right: 12px;
  left: 12px;
  z-index: 0;
  visibility: hidden;
  pointer-events: none;
}

:global([data-theme='dark'] .position-stats-visual__metrics-glass),
:global([data-theme='hyperliquid'] .position-stats-visual__metrics-glass) {
  border-color: rgba(255, 255, 255, 0.18);
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.12), rgba(255, 255, 255, 0.04) 58%, rgba(255, 255, 255, 0.015)),
    linear-gradient(135deg, rgba(255, 255, 255, 0.08), rgba(255, 255, 255, 0) 62%);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.16),
    inset 0 -1px 0 rgba(255, 255, 255, 0.03),
    0 12px 24px rgba(0, 0, 0, 0.18);
}

:global([data-theme='dark'] .position-stats-visual__metrics-glass.is-editing),
:global([data-theme='hyperliquid'] .position-stats-visual__metrics-glass.is-editing) {
  border-color: color-mix(in srgb, var(--accent-gold) 78%, transparent 22%);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.16),
    inset 0 -1px 0 rgba(255, 255, 255, 0.03),
    0 0 0 1px color-mix(in srgb, var(--accent-gold) 24%, transparent 76%),
    0 0 18px color-mix(in srgb, var(--accent-gold) 18%, transparent 82%),
    0 12px 24px rgba(0, 0, 0, 0.18);
}

.position-stats-visual__metric-item {
  position: relative;
  display: block;
  min-width: 0;
  min-height: 0;
  width: 100%;
  line-height: 1.2;
}

.position-stats-visual__metric-line {
  display: flow-root;
  width: 100%;
}

.position-stats-visual__metrics-glass.is-editing .position-stats-visual__metric-line {
  display: grid;
  grid-template-columns: 14px 14px minmax(0, 1fr) auto;
  align-items: center;
  gap: 5px;
  min-height: 19px;
}

.position-stats-visual__metric-item.is-hidden-draft {
  opacity: 0.48;
}

.position-stats-visual__metric-item.is-dragging {
  opacity: 0.42;
}

.position-stats-visual__metric-item::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  height: 2px;
  border-radius: 999px;
  background: transparent;
  opacity: 0;
  pointer-events: none;
}

.position-stats-visual__metric-item.has-drop-indicator-before::after {
  top: -5px;
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
  opacity: 1;
}

.position-stats-visual__metric-item.has-drop-indicator-after::after {
  bottom: -5px;
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
  opacity: 1;
}

.position-stats-visual__metric-label-wrap {
  display: inline;
  gap: 5px;
  min-width: 0;
}

.position-stats-visual__metrics-glass.is-editing .position-stats-visual__metric-label-wrap {
  display: contents;
}

.position-stats-visual__metric-drag-btn {
  display: inline-grid;
  grid-template-columns: repeat(2, 3px);
  grid-template-rows: repeat(2, 3px);
  place-content: center;
  place-items: center;
  gap: 4px;
  width: 14px;
  height: 14px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: grab;
  margin-right: 5px;
  vertical-align: -2px;
}

.position-stats-visual__metrics-glass.is-editing .position-stats-visual__metric-drag-btn {
  margin-right: 0;
  vertical-align: baseline;
}

.position-stats-visual__metric-drag-btn:hover,
.position-stats-visual__metric-check-btn:hover {
  background: rgba(148, 163, 184, 0.1);
}

.position-stats-visual__metric-drag-dot {
  display: block;
  width: 3px;
  height: 3px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.82);
}

.position-stats-visual__metric-check-btn {
  appearance: none;
  display: inline-block;
  width: 14px;
  height: 14px;
  padding: 0;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-input);
  cursor: pointer;
  margin-right: 5px;
  vertical-align: -2px;
}

.position-stats-visual__metrics-glass.is-editing .position-stats-visual__metric-check-btn {
  margin-right: 0;
  vertical-align: baseline;
}

.position-stats-visual__metric-check-btn.is-checked {
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'%3E%3Cpath fill='none' stroke='%2322c55e' stroke-linecap='round' stroke-linejoin='round' stroke-width='2.8' d='M3.2 9.3 7.2 13.2 14.8 4.9'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: center;
  background-size: 11px 11px;
}

.position-stats-visual__metric-label {
  min-width: 0;
  font-size: 11px;
  color: var(--text-primary);
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-word;
  line-height: 1.2;
}

.position-stats-visual__metric-label-cell {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.position-stats-visual__metric-label-switch {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 0.675em;
  height: 0.675em;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.position-stats-visual__metric-label-switch svg {
  display: block;
  width: 100%;
  height: 100%;
  fill: currentColor;
}

.position-stats-visual__metric-label-switch:hover,
.position-stats-visual__metric-label-switch:focus-visible {
  color: var(--text-primary);
  outline: none;
}

.position-stats-visual__metrics-glass.is-editing .position-stats-visual__metric-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  overflow-wrap: normal;
  word-break: normal;
}

.position-stats-visual__metrics-glass.is-editing .position-stats-visual__metric-label-cell {
  min-width: 0;
}

.position-stats-visual__metric-label.has-tooltip {
  cursor: help;
}

.position-stats-visual__metric-value.has-tooltip,
.position-stats-visual__metric-liquidity-text.has-tooltip {
  cursor: help;
}

.position-stats-visual__floating-tooltip,
.position-stats-visual__aggregation-option-tooltip {
  position: fixed;
  z-index: var(--z-floating-tooltip, 2147483000);
  pointer-events: none;
  border: 1px solid var(--tooltip-border);
  border-radius: 6px;
  background: var(--tooltip-bg);
  box-shadow: var(--tooltip-shadow);
  color: var(--tooltip-text-primary);
}

.position-stats-visual__floating-tooltip {
  max-width: min(320px, calc(100vw - 20px));
  min-width: 168px;
  padding: 10px 12px;
  font-size: 12px;
  line-height: 1.45;
  white-space: pre-line;
}

.position-stats-visual__info-tooltip {
  position: fixed;
  z-index: var(--z-floating-tooltip, 2147483000);
  width: min(480px, calc(100vw - 20px));
  max-height: calc(100vh - 20px);
  overflow: auto;
  pointer-events: auto;
  padding: 12px 14px;
  border: 1px solid var(--tooltip-border);
  border-radius: 6px;
  background: var(--tooltip-bg);
  box-shadow: var(--tooltip-shadow);
  color: var(--tooltip-text-primary);
  font-size: 12px;
  line-height: 1.55;
}

.position-stats-visual__info-tooltip-item {
  white-space: pre-line;
}

.position-stats-visual__info-tooltip-item + .position-stats-visual__info-tooltip-item {
  margin-top: 10px;
}

.position-stats-visual__aggregation-select-shell {
  position: relative;
  width: 88px;
  min-width: 88px;
}

.position-stats-visual__aggregation-trigger {
  width: 100%;
  height: 24px;
  min-height: 24px;
  padding: 0 8px;
  border: 1px solid color-mix(in srgb, var(--border-color) 84%, transparent 16%);
  border-radius: 8px;
  background: color-mix(in srgb, var(--bg-input) 86%, transparent 14%);
  color: var(--text-primary);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 10px;
  line-height: 1.2;
  transition:
    border-color 0.18s ease,
    background-color 0.18s ease,
    box-shadow 0.18s ease;
}

.position-stats-visual__aggregation-trigger:hover:not(:disabled),
.position-stats-visual__aggregation-select-shell.is-open .position-stats-visual__aggregation-trigger {
  border-color: color-mix(in srgb, var(--accent-primary) 38%, var(--border-color) 62%);
  background: color-mix(in srgb, var(--bg-input) 82%, rgba(255, 255, 255, 0.1) 18%);
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.12);
}

.position-stats-visual__aggregation-trigger:disabled {
  cursor: not-allowed;
  opacity: 0.52;
  box-shadow: none;
}

.position-stats-visual__aggregation-trigger-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.position-stats-visual__aggregation-trigger-arrow {
  flex: 0 0 auto;
  width: 10px;
  height: 10px;
  color: var(--text-secondary);
  transition: transform 0.18s ease;
}

.position-stats-visual__aggregation-select-shell.is-open .position-stats-visual__aggregation-trigger-arrow {
  transform: rotate(180deg);
}

.position-stats-visual__aggregation-dropdown {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  width: 100%;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: color-mix(in srgb, var(--bg-card) 96%, rgba(12, 17, 24, 0.9) 4%);
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.24);
  overflow: hidden;
  z-index: 8;
}

.position-stats-visual__aggregation-option {
  width: 100%;
  min-height: 24px;
  padding: 0 8px;
  border: none;
  background: transparent;
  color: var(--text-primary);
  text-align: left;
  font-size: 10px;
  line-height: 24px;
  transition: background-color 0.14s ease, color 0.14s ease;
}

.position-stats-visual__aggregation-option:hover,
.position-stats-visual__aggregation-option.is-selected {
  background: color-mix(in srgb, var(--bg-input) 82%, rgba(255, 255, 255, 0.08) 18%);
}

.position-stats-visual__aggregation-option.is-selected {
  color: var(--accent-gold);
}

.position-stats-visual__aggregation-option-tooltip {
  width: min(336px, calc(100vw - 20px));
  padding: 10px 12px;
}

.position-stats-visual__aggregation-option-tooltip-title {
  font-size: 12px;
  line-height: 1.45;
  color: var(--tooltip-text-primary);
}

.position-stats-visual__aggregation-option-tooltip-highlight {
  color: var(--accent-gold);
}

.position-stats-visual__aggregation-option-tooltip-desc {
  margin-top: 4px;
  font-size: 11px;
  line-height: 1.45;
  color: var(--tooltip-text-secondary);
  white-space: pre-line;
}

.position-stats-visual__metric-value {
  float: right;
  min-width: 0;
  margin-left: 12px;
  font-size: 11px;
  font-weight: 700;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: visible;
  text-align: right;
  transform: translateY(5px);
  vertical-align: baseline;
  line-height: 1.2;
}

.position-stats-visual__metrics-glass.is-editing .position-stats-visual__metric-value {
  float: none;
  margin-left: 8px;
  transform: none;
  align-self: center;
}

.position-stats-visual__metric-value.is-positive {
  color: var(--accent-green);
}

.position-stats-visual__metric-value.is-negative {
  color: var(--accent-red);
}

.position-stats-visual__metric-value--ratio {
  display: inline-flex;
  align-items: baseline;
}

.position-stats-visual__metric-value--signed {
  display: inline-flex;
  align-items: baseline;
}

.position-stats-visual__metric-value--leverage {
  display: inline-flex;
  align-items: center;
}

.position-stats-visual__metric-value--liquidity {
  display: inline-flex;
  align-items: center;
}

.position-stats-visual__metric-liquidity-text {
  line-height: 1;
}

.position-stats-visual__metric-liquidity-percent {
  color: #31d7a8;     /* 比例数值采用水瓶同款翠绿色 */
  line-height: 1;
}

.position-stats-visual__liquidity-flask {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.45em;
  height: 1.45em;
  margin-left: 0.42em;
  color: #31d7a8;
  transform: translateY(-0.04em);
}

.position-stats-visual__liquidity-flask svg {
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
}





.position-stats-visual__liquidity-water {
  fill: #48d6b6;
  transform-origin: 0 0;
}

.position-stats-visual__liquidity-water--a {
  animation: position-stats-liquidity-wave-slide-a 3.2s linear infinite;
}

.position-stats-visual__liquidity-water--b {
  opacity: 0.45;
  animation: position-stats-liquidity-wave-slide-b 2.4s linear infinite;
}

@keyframes position-stats-liquidity-wave-slide-a {
  from {
    transform: translateX(0px);
  }
  to {
    transform: translateX(-120px); /* 对应 120px 波长的单向位移 */
  }
}

@keyframes position-stats-liquidity-wave-slide-b {
  from {
    transform: translateX(-40px); /* 错开初始相位，避免重合 */
  }
  to {
    transform: translateX(-160px); /* 同向滚动（速度不同），产生自然的液体视差与侧倾效果 */
  }
}






.position-stats-visual__metric-sign.is-positive {
  margin-right: 4px;
  color: var(--accent-green);
}

.position-stats-visual__metric-sign.is-negative {
  margin-right: 4px;
  color: var(--accent-red);
}

.position-stats-visual__metric-signed-number.is-positive {
  color: var(--accent-green);
}

.position-stats-visual__metric-signed-number.is-negative {
  color: var(--accent-red);
}

.position-stats-visual__metric-signed-unit {
  margin-left: 4px;
  color: var(--text-primary);
}

.position-stats-visual__metric-leverage-number {
  line-height: 1;
}

.position-stats-visual__metric-leverage-unit {
  display: inline-flex;
  align-items: center;
  margin-left: 4px;
  font-size: 0.82em;
  line-height: 1;
  color: var(--text-primary);
}

.position-stats-visual__metric-ratio-separator {
  margin: 0 4px;
}

.position-stats-visual__metric-ratio-numerator.is-highlight {
  color: var(--accent-gold);
}

.position-stats-visual__actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
}

.position-stats-visual__action-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.position-stats-visual__left-footer {
  display: grid;
  grid-template-columns: auto auto auto;
  gap: 6px;
  align-items: center;
  padding-top: 8px;
  min-height: 24px;
}

.position-stats-visual__footer-label {
  font-size: 11px;
  font-weight: 400;
  line-height: 1.2;
  color: var(--text-secondary);
  white-space: nowrap;
}

.position-stats-visual__hidden-small-input {
  width: 128px;
  min-width: 128px;
  height: 24px;
  border-radius: 8px;
}

.position-stats-visual__hidden-small-input :deep(input) {
  text-align: center;
}

.position-stats-visual__hidden-small-prefix,
.position-stats-visual__hidden-small-suffix {
  font-size: 10px;
}

.position-stats-visual__hidden-small-prefix {
  color: var(--text-primary);
  font-weight: 700;
}

.position-stats-visual__hidden-small-suffix {
  color: var(--text-tertiary);
  font-weight: 700;
}

.position-stats-visual__chart-area {
  position: relative;
  min-height: 0;
  flex: 1;
}

.position-stats-visual__chart-shell {
  display: flex;
  align-items: flex-start;
  justify-content: center;
  min-height: 248px;
  padding-top: 0;
}

.position-stats-visual__chart-svg {
  width: 176px;
  height: 176px;
  overflow: visible;
}

.position-stats-visual__chart-track,
.position-stats-visual__chart-slice {
  transition: filter 0.18s ease;
}

.position-stats-visual__chart-track {
  fill: none;
  stroke: color-mix(in srgb, var(--border-color) 52%, transparent 48%);
}

.position-stats-visual__chart-slice {
  transform-origin: center;
}

.position-stats-visual__chart-slice.is-active {
  filter: drop-shadow(0 10px 22px rgba(15, 23, 42, 0.2));
}

.position-stats-visual__chart-empty {
  font-size: 12px;
  color: var(--text-secondary);
  text-align: center;
}

.position-stats-visual__legend-scroll {
  position: absolute;
  top: 235.2px;
  right: 0;
  bottom: 0;
  left: 18px;
  overflow-y: auto;
  min-height: 0;
  padding-left: 0;
  padding-right: 0;
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.position-stats-visual__legend-scroll::-webkit-scrollbar {
  width: 4px;
}

.position-stats-visual__legend-scroll::-webkit-scrollbar-track {
  background: transparent;
}

.position-stats-visual__legend-scroll::-webkit-scrollbar-thumb {
  background-color: var(--text-tertiary);
  border-radius: 4px;
}

.position-stats-visual__legend-scroll::-webkit-scrollbar-thumb:hover {
  background-color: var(--text-secondary);
}

.position-stats-visual__legend-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 3.6px 17px;
}

.position-stats-visual__legend-item {
  --position-stats-legend-active-bg:
    rgba(148, 163, 184, 0.18);
  display: grid;
  justify-items: start;
  gap: 1.2px;
  min-width: 0;
  min-height: 24px;
  padding: 2px 4px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: var(--text-primary);
  text-align: left;
  transition:
    border-color 0.18s ease,
    background-color 0.18s ease,
    box-shadow 0.18s ease;
}

.position-stats-visual__legend-item.is-active {
  border-color: transparent;
  background: var(--position-stats-legend-active-bg);
  box-shadow: none;
  color: var(--text-primary);
}

.position-stats-visual__legend-item.is-active .position-stats-visual__legend-text {
  color: inherit !important;
}

.position-stats-visual__legend-item.is-active .position-stats-visual__legend-ratio {
  color: var(--accent-gold) !important;
}

:global([data-theme='light']) .position-stats-visual__legend-item {
  --position-stats-legend-active-bg:
    rgba(100, 116, 139, 0.18);
}

.position-stats-visual__legend-swatch {
  flex: 0 0 auto;
  width: 16.8px;
  height: 3.6px;
  border-radius: 999px;
}

.position-stats-visual__legend-meta {
  display: flex;
  align-items: baseline;
  gap: 4px;
  width: 100%;
  min-width: 0;
}

.position-stats-visual__legend-text {
  min-width: 0;
  font-size: 9.6px;
  font-weight: 600;
  line-height: 1.05;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.position-stats-visual__legend-ratio {
  flex: 0 0 auto;
  font-size: 9.6px;
  line-height: 1.05;
  color: var(--text-primary);
  white-space: nowrap;
}

.position-stats-visual__right-footer {
  position: absolute;
  right: 0;
  bottom: 2px;
  left: 22px;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 16px;
  align-items: center;
  min-height: 24px;
}

.position-stats-visual__aggregation-degree {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  justify-self: start;
}

.position-stats-visual__aggregation-select {
  min-width: 88px;
  height: 24px;
  padding: 0 8px;
  outline: none;
}

.position-stats-visual__add-section-btn,
.position-stats-visual__save-btn {
  height: 24px;
  border-radius: 8px;
}

.position-stats-visual__add-section-btn {
  font-size: 10px;
  justify-self: end;
}

.position-stats-visual__save-btn {
  padding: 0 6px;
}

.position-stats-visual__runtime-error {
  font-size: 12px;
  color: var(--accent-red);
}

@media (max-width: 980px) {
  .position-stats-visual__columns {
    grid-template-columns: minmax(0, 1fr);
  }

  .position-stats-visual__legend-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .position-stats-visual__action-row,
  .position-stats-visual__right-footer {
    grid-template-columns: minmax(0, 1fr);
  }

  .position-stats-visual__left-footer {
    grid-template-columns: minmax(0, 1fr);
  }

  .position-stats-visual__legend-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .position-stats-visual__chart-shell {
    min-height: 248px;
  }

  .position-stats-visual__chart-svg {
    width: 176px;
    height: 176px;
  }
}
</style>
