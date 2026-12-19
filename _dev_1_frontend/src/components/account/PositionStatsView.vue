<script setup>
import { computed, nextTick, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import { useToast } from '@/composables/shared/useToast'
import InlineEditActions from '@/components/shared/InlineEditActions.vue'
import { useViewportDragAutoScroll } from '@/composables/shared/useViewportDragAutoScroll'
import { usePositionStatsRuntimeStore } from '@/composables/market/usePositionStatsRuntimeStore'
import { STABLECOIN_VALUE_SCOPE_SYMBOLS, holdingCategory, holdingCategoryClass, HOLDING_CATEGORY_ORDER } from '@/composables/market/holdingCategories'
import { usePositionRuntimeStore } from '@/composables/market/usePositionRuntimeStore'
import { useOrderRuntimeStore } from '@/composables/market/useOrderRuntimeStore'
import { getDateTimePartsInAppTimeZone } from '@/utils/appDateTime'
import { useSidebarNavigation } from '@/composables/app/useSidebarNavigation'
import PositionStatsVisualPanel from '@/components/account/PositionStatsVisualPanel.vue'
import ProfitLossTrendChart from '@/components/account/ProfitLossTrendChart.vue'
import {
  SETTINGS_SECTION_ID_ORDER_DATA,
  SETTINGS_SECTION_ID_POSITION_DATA,
  SETTINGS_SECTION_ID_SUBSCRIPTION_DATA,
  SETTINGS_SECTION_SWITCH_EVENT,
  SETTINGS_STORAGE_KEY,
} from '@/constants/user/settingsSections'
import api from '@/services/api/client'
import { POSITION_STATS_CREATE_ALERT_SUBSCRIPTION_EVENT } from '@/constants/account/positionStatsBinding'

const POSITION_STATS_TEXT_MAX_LENGTH = 32
const POSITION_STATS_ITEM_EXPAND_STATE_STORAGE_KEY =
  'trade_assets_overview_position_stats_item_expand_state'
const POSITION_DATA_TARGET_STORAGE_KEY = 'trade_settings_position_data_target'
const ORDER_DATA_TARGET_STORAGE_KEY = 'trade_settings_order_data_target'
const POSITION_STATS_SECTION_COLLAPSE_CONFIRM_TIMEOUT_MS = 11000
const POSITION_STATS_DRAG_CONFIRM_TIMEOUT_MS = 11000
const POSITION_STATS_ITEM_CHECK_CONFIRM_TIMEOUT_MS = 11000
const POSITION_STATS_CUSTOM_TOOLTIP_HIDE_DELAY_MS = 180
const POSITION_STATS_DRAG_DATA_ITEM_ID = 'application/x-position-stats-item-id'
const POSITION_STATS_DRAG_DATA_SECTION_ID = 'application/x-position-stats-section-id'
const POSITION_STATS_CUSTOM_SECTION_ID = '__position-stats-custom-section__'
const POSITION_STATS_HIDDEN_SMALL_SECTION_ID = '__position-stats-hidden-small-section__'
const SMALL_ASSET_CONVERSION_REFERENCES = Object.freeze([
  {
    textKey: 'ui.app.text.position_stats_small_assets_convert_hint',
    labelKey: 'ui.app.text.position_stats_small_assets_convert_link',
    confirmKey: 'ui.app.text.position_stats_small_assets_convert_confirm',
    url: 'https://www.binance.com/convert/DOGE/USDC',
  },
  {
    textKey: 'ui.app.text.position_stats_small_assets_dust_hint',
    labelKey: 'ui.app.text.position_stats_small_assets_dust_link',
    confirmKey: 'ui.app.text.position_stats_small_assets_dust_confirm',
    url: 'https://www.binance.com/my/wallet/account/main/dust-convert',
  },
])

function openSmallAssetConversionReference(reference) {
  if (!window.confirm(tGlobal(reference.confirmKey))) return
  window.open(reference.url, '_blank', 'noopener,noreferrer')
}

const POSITION_STATS_VISUAL_SCOPE_ALL = 'ALL'
const POSITION_STATS_VISUAL_SCOPE_CHECKED = 'CHECKED'
const POSITION_STATS_ASSET_FILTER_MODE_BLACKLIST = 'blacklist'
const POSITION_STATS_ASSET_FILTER_MODE_WHITELIST = 'whitelist'
const POSITION_STATS_ASSET_FILTER_MODES = Object.freeze([
  POSITION_STATS_ASSET_FILTER_MODE_BLACKLIST,
  POSITION_STATS_ASSET_FILTER_MODE_WHITELIST,
])
const CONNECTION_NOTICE_PAGE_POSITION = 'position'
const CONNECTION_NOTICE_PAGE_ORDER = 'order'
const CONNECTION_NOTICE_MARKET_ORDER = Object.freeze(['FUTURES', 'SPOT', 'PM'])
const CONNECTION_NOTICE_PM_VISUAL_SUFFIX = '#pm'
const POSITION_STATS_DEFAULT_HIDDEN_SMALL_THRESHOLD = 5
const POSITION_STATS_AGGREGATE_PREFIX = 'aggregate'
const SOURCE_KIND_CUSTOM = 'custom'
const SOURCE_KIND_RUNTIME = 'runtime'
const ASSET_CLASS_CRYPTO = 'CRYPTO'
const ASSET_CLASS_TRADFI = 'TRADFI'
const ASSET_CLASS_PREDICTION_MARKET = 'PREDICTION_MARKET'
const MARKET_TAG_SPOT = 'SPOT'
const MARKET_TAG_SPOT_OPEN_ORDERS = 'SPOT (OO)'
const MARKET_TAG_PERP = 'PERP'
const MARKET_TAG_PRED = 'PRED'
const MARKET_TAG_PM = 'PredictionMarket'
const MARKET_TAG_PM_SHORT = 'PredMkt'
const POSITION_STATS_SYMBOL_QUOTE_SUFFIXES = Object.freeze([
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
const DIRECTION_LONG = 'LONG'
const DIRECTION_SHORT = 'SHORT'
const DIRECTION_YES = 'YES'
const DIRECTION_NO = 'NO'
const STABLECOIN_VALUE_SCOPE_USDC = 'usdc'
const STABLECOIN_VALUE_SCOPE_USDC_USDT = 'usdc_usdt'
const STABLECOIN_VALUE_SCOPE_MAINSTREAM = 'mainstream_stablecoins'
const STABLECOIN_VALUE_SCOPES = Object.freeze([
  STABLECOIN_VALUE_SCOPE_USDC,
  STABLECOIN_VALUE_SCOPE_USDC_USDT,
  STABLECOIN_VALUE_SCOPE_MAINSTREAM,
])

const {
  runtimeSummary,
  runtimeLoading,
  runtimeErrorText,
  retainRuntimePolling,
  releaseRuntimePolling,
  updateAccountScope,
  addSection: addBackendSection,
  updateSectionTitle,
  updateSectionCollapsed,
  updateSectionChecked: updateBackendSectionChecked,
  deleteSection: deleteBackendSection,
  addCustomItem: addBackendCustomItem,
  updateCustomItem,
  deleteCustomItem: deleteBackendCustomItem,
  updateItemChecked: updateBackendItemChecked,
  moveSection,
  moveItem,
  repartitionByMarketTag: repartitionByMarketTagLayout,
  sortByAbsExposure: sortByAbsExposureLayout,
  updateAggregationDegree: updateBackendAggregationDegree,
  updateStablecoinValueScope: updateBackendStablecoinValueScope,
  updateIncludeStablecoinValueInChart: updateBackendIncludeStablecoinValueInChart,
  updateVisualPanelVisible: updateBackendVisualPanelVisible,
  updateEquitySnapshotChartVisible: updateBackendEquitySnapshotChartVisible,
  updateVisualScope: updateBackendVisualScope,
  updateAssetFilter: updateBackendAssetFilter,
  clearEquitySnapshots: clearBackendEquitySnapshots,
  resetEquitySnapshotsFromDate: resetBackendEquitySnapshotsFromDate,
  updateHiddenSmallThreshold: updateBackendHiddenSmallThreshold,
  updateVisualMetricsLayout: updateBackendVisualMetricsLayout,
  updateItemFreshness,
  refreshItem,
  bindCustomItemExistingSubscription,
  updateCustomItemBindingFreshness,
  unbindCustomItemSubscriptionReference,
} = usePositionStatsRuntimeStore()
const {
  runtimeSummary: positionRuntimeSummary,
  retainRuntimePolling: retainPositionRuntimePolling,
  releaseRuntimePolling: releasePositionRuntimePolling,
  loadRuntimeSummary: loadPositionRuntimeSummary,
  requestRuntimeBucketAction: requestPositionRuntimeBucketAction,
} = usePositionRuntimeStore()
const {
  runtimeSummary: orderRuntimeSummary,
  retainRuntimePolling: retainOrderRuntimePolling,
  releaseRuntimePolling: releaseOrderRuntimePolling,
  loadRuntimeSummary: loadOrderRuntimeSummary,
  requestRuntimeBucketAction: requestOrderRuntimeBucketAction,
} = useOrderRuntimeStore()
const { selectNav } = useSidebarNavigation()
const { addToast } = useToast()
const {
  startViewportDragAutoScroll,
  updateViewportDragAutoScroll,
  stopViewportDragAutoScroll,
} = useViewportDragAutoScroll()

const editingSectionId = ref('')
const sectionTitleDrafts = ref({})
const editingItemId = ref('')
const customItemDrafts = ref({})
const expandedSectionControlMap = ref({})
const sectionCollapsedOverrideMap = ref({})
const optimisticSectionOrder = ref(null)
const optimisticItemMove = ref(null)
const optimisticCustomItemPatchMap = ref({})
const itemExpandStateMap = ref(readStoredItemExpandState())
const draggingSectionId = ref('')
const sectionDragOverId = ref('')
const sectionDragOverPlacement = ref('after')
const draggingItemId = ref('')
const draggingSourceSectionId = ref('')
const dragTargetSectionId = ref('')
const dragOverItemId = ref('')
const dragOverPlacement = ref('after')
const accountSavingMap = ref({})
const sectionSavingMap = ref({})
const sectionCheckSavingMap = ref({})
const itemSavingMap = ref({})
const itemRefreshingMap = ref({})
const freshnessSavingMap = ref({})
const bindingSavingMap = ref({})
const bindingPanelItemId = ref('')
const bindingPanelLoadingMap = ref({})
const bindingPanelErrorMap = ref({})
const bindingPanelItemsMap = ref({})
const bindingPanelSavingFeedIdMap = ref({})
const addSectionSaving = ref(false)
const addCustomItemSavingMap = ref({})
const bulkSectionCheckSaving = ref(false)
const layoutRepartitionSaving = ref(false)
const layoutSortSaving = ref(false)
const aggregationDegreeSaving = ref(false)
const aggregationDegreeDraft = ref('')
const stablecoinValueScopeSaving = ref(false)
const stablecoinValueScopeDraft = ref('')
const chartStablecoinValueShareSaving = ref(false)
const chartStablecoinValueShareDraft = ref(null)
const visualPanelVisibilitySaving = ref(false)
const visualPanelVisibilityDraft = ref(null)
const equitySnapshotChartVisibleSaving = ref(false)
const equitySnapshotChartVisibleDraft = ref(null)
const visualScopeSaving = ref(false)
const visualScopeDraft = ref('')
const assetFilterSaving = ref(false)
const equitySnapshotHistorySaving = ref(false)
const hiddenSmallThresholdSaving = ref(false)
const visualMetricsLayoutSaving = ref(false)
const hiddenSmallThresholdDraft = ref('')
const hiddenSmallThresholdFocused = ref(false)
const highlightedItemId = ref('')
const positionStatsTooltip = ref({
  visible: false,
  text: '',
  left: 0,
  top: 0,
})
const pendingSectionOrderConfirmation = ref(null)
const pendingItemOrderConfirmation = ref(null)
const optimisticItemCheckedMap = ref({})
const connectionNoticeActioningMap = ref({})
const ignoredConnectionNoticeMap = ref({})
const pmPositionRuntimeSummary = ref({ items: [], updated_at: '' })

const sectionTitleInputRefs = new Map()
const itemFieldRefs = new Map()
const sectionCollapseConfirmTimers = new Map()
const itemCheckConfirmTimers = new Map()
let sectionDragConfirmTimer = null
let itemDragConfirmTimer = null
let positionStatsTooltipHideTimer = null
let positionStatsTooltipTargetHovered = false
let positionStatsTooltipHovered = false
let visualMetricsLayoutSaveChain = Promise.resolve()
let visualMetricsLayoutPendingSaveCount = 0

const positionStatsAggregationDegreeOptions = Object.freeze([
  { id: 'low', labelKey: 'ui.app.text.position_stats_aggregation_degree_low' },
  { id: 'medium', labelKey: 'ui.app.text.position_stats_aggregation_degree_medium' },
  { id: 'high', labelKey: 'ui.app.text.position_stats_aggregation_degree_high' },
  { id: 'maximum', labelKey: 'ui.app.text.position_stats_aggregation_degree_maximum' },
])

function applyOptimisticSectionOrder(sections) {
  const order = Array.isArray(optimisticSectionOrder.value) ? optimisticSectionOrder.value : null
  if (!order?.length) return sections
  const sectionMap = new Map(sections.map((section) => [String(section?.id || '').trim(), section]))
  const orderedSections = order.map((sectionId) => sectionMap.get(sectionId)).filter(Boolean)
  const orderedIdSet = new Set(order)
  sections.forEach((section) => {
    const sectionId = String(section?.id || '').trim()
    if (!sectionId || orderedIdSet.has(sectionId)) return
    orderedSections.push(section)
  })
  return orderedSections
}

function applyOptimisticItemOrder(sections) {
  const move = optimisticItemMove.value
  if (!move?.itemId || !move?.targetSectionId || !Array.isArray(move.sourceIds) || !move.sourceIds.length) {
    return sections
  }
  const movedIds = new Set(move.sourceIds)
  const movingDisplayId = String(move.itemId || '').trim()
  const movedItems = []
  const nextSections = sections.map((section) => {
    const sectionItems = Array.isArray(section?.items) ? section.items : []
    const nextItems = []
    sectionItems.forEach((item) => {
      const itemId = String(item?.id || '').trim()
      if (itemId === movingDisplayId || movedIds.has(itemId)) {
        movedItems.push(item)
        return
      }
      nextItems.push(item)
    })
    return {
      ...section,
      items: nextItems,
      itemIds: nextItems.map((item) => item.id),
    }
  })
  if (!movedItems.length) return sections
  const targetSectionIndex = nextSections.findIndex((section) => section?.id === move.targetSectionId)
  if (targetSectionIndex < 0) return sections
  const targetSection = nextSections[targetSectionIndex]
  const targetItems = Array.isArray(targetSection.items) ? [...targetSection.items] : []
  let insertIndex = targetItems.length
  if (move.targetItemId) {
    const targetIndex = targetItems.findIndex((item) => item?.id === move.targetItemId)
    if (targetIndex >= 0) insertIndex = move.placement === 'before' ? targetIndex : targetIndex + 1
  }
  targetItems.splice(insertIndex, 0, ...movedItems)
  nextSections[targetSectionIndex] = {
    ...targetSection,
    items: targetItems,
    itemIds: targetItems.map((item) => item.id),
  }
  return nextSections
}

function customDisplayStripeClass(assetClass, marketTag, direction) {
  if (assetClass === ASSET_CLASS_PREDICTION_MARKET) {
    return direction === DIRECTION_NO ? 'is-prediction-no' : 'is-prediction-yes'
  }
  if (marketTag === MARKET_TAG_SPOT) return 'is-spot'
  return direction === DIRECTION_SHORT ? 'is-short' : 'is-long'
}

function optimisticCustomMetricItems(displayItem, metrics) {
  if (hasCustomPriceBinding(displayItem)) return displayItem?.metricItems || []
  const sourceItems = Array.isArray(displayItem?.metricItems) ? displayItem.metricItems : []
  return sourceItems
    .map((metricItem) => ({
      ...metricItem,
      value: String(metrics?.[metricItem.key] || '').trim(),
    }))
    .filter((metricItem) => metricItem.value)
}

function optimisticCustomManualMetrics(raw, assetClass, marketTag, direction) {
  const quantity = parseDisplayMetricNumber(raw.quantityText)
  const avgPrice = parseDisplayMetricNumber(raw.avgPriceText)
  const latestPrice = parseDisplayMetricNumber(raw.latestPriceText)
  const isSpotOrPrediction = marketTag === MARKET_TAG_SPOT || assetClass === ASSET_CLASS_PREDICTION_MARKET
  const leverage = isSpotOrPrediction ? 1 : parseDisplayMetricNumber(raw.leverageText)
  const usesDirectionalPnl =
    marketTag === MARKET_TAG_PERP &&
    [ASSET_CLASS_CRYPTO, ASSET_CLASS_TRADFI].includes(assetClass)
  const signedQuantity =
    quantity === null
      ? null
      : usesDirectionalPnl && direction === DIRECTION_SHORT
        ? -Math.abs(quantity)
        : Math.abs(quantity)
  let exposure = ''
  let pnl = ''
  if (quantity !== null && latestPrice !== null && latestPrice > 0) {
    exposure = isSpotOrPrediction
      ? String(Math.abs(quantity) * latestPrice)
      : String(signedQuantity * latestPrice)
    if (avgPrice !== null && avgPrice > 0) {
      pnl = usesDirectionalPnl && signedQuantity < 0
        ? String((avgPrice - latestPrice) * Math.abs(quantity))
        : String((latestPrice - avgPrice) * Math.abs(quantity))
    }
  }
  return {
    exposure,
    quantity: quantity === null ? '' : String(usesDirectionalPnl && direction === DIRECTION_SHORT ? -Math.abs(quantity) : Math.abs(quantity)),
    leverage: leverage === null ? '' : String(leverage),
    pnl,
  }
}

function optimisticCustomDisplayItem(displayItem, draft) {
  const assetClass = normalizeAssetClass(draft?.assetClass)
  const marketTag = normalizeMarketTag(draft?.marketTag)
  const direction = normalizeDirection(draft?.direction)
  const symbols = parseCustomNameSymbols(draft?.name)
  const identity = symbols.identityTag || '--'
  const raw = {
    ...displayItem?.raw,
    ...draft,
    assetClass,
    marketTag,
    direction,
  }
  const metrics = hasCustomPriceBinding(raw)
    ? displayItem?.metrics || {}
    : optimisticCustomManualMetrics(raw, assetClass, marketTag, direction)
  const nextItem = {
    ...displayItem,
    raw,
    assetClass,
    marketTag,
    direction,
    displayName: String(raw.name || '').trim() || '--',
    displayRemark: String(raw.remark || '').trim(),
    baseSymbol: symbols.baseSymbol,
    pairSymbol: symbols.pairSymbol,
    tags: [formatAssetClassTag(assetClass), marketTag, direction, identity],
    stripeClass: customDisplayStripeClass(assetClass, marketTag, direction),
    metrics,
  }
  nextItem.metricItems = optimisticCustomMetricItems(nextItem, metrics)
  return nextItem
}

function applyOptimisticCustomItemPatches(sections) {
  const patchMap = optimisticCustomItemPatchMap.value || {}
  if (!Object.keys(patchMap).length) return sections
  return sections.map((section) => {
    if (!Array.isArray(section?.items) || !section.items.length) return section
    let changed = false
    const items = section.items.map((item) => {
      const itemId = String(item?.id || '').trim()
      const patch = itemId ? patchMap[itemId] : null
      if (!patch || item?.kind !== SOURCE_KIND_CUSTOM) return item
      changed = true
      return optimisticCustomDisplayItem(item, patch)
    })
    return changed ? { ...section, items } : section
  })
}

const accountOptions = computed(() =>
  Array.isArray(runtimeSummary.value?.account_options) ? runtimeSummary.value.account_options : [],
)
const hasSelectedPositionStatsAccount = computed(() =>
  accountOptions.value.some((account) => account?.enabled === true),
)
const displaySections = computed(() => {
  if (accountOptions.value.length > 0 && !hasSelectedPositionStatsAccount.value) return []
  const sections = Array.isArray(runtimeSummary.value?.sections) ? runtimeSummary.value.sections : []
  return applyOptimisticCustomItemPatches(applyOptimisticItemOrder(applyOptimisticSectionOrder(sections)))
})
const displayAccountOptions = computed(() => {
  return accountOptions.value
})

const selectedConnectionNoticeAccounts = computed(() =>
  accountOptions.value
    .filter((account) => account?.enabled === true)
    .map((account) => {
      const id = normalizeConnectionNoticeAccountId(account?.id)
      if (!id) return null
      return {
        ...account,
        id,
        name: String(account?.name || account?.account_desc || account?.id || '').trim() || id,
      }
    })
    .filter(Boolean),
)
const selectedConnectionNoticeAccountIds = computed(() =>
  selectedConnectionNoticeAccounts.value.map((account) => account.id),
)
const positionStatsConnectionNotices = computed(() => {
  const notices = []
  for (const account of selectedConnectionNoticeAccounts.value) {
    const positionTargets = [
      ...collectDisconnectedConnectionBuckets(
        positionRuntimeSummary.value,
        account.id,
        [MARKET_TAG_PERP, MARKET_TAG_SPOT],
        CONNECTION_NOTICE_PAGE_POSITION,
      ),
      ...collectDisconnectedConnectionBuckets(
        pmPositionRuntimeSummary.value,
        account.id,
        [MARKET_TAG_PM],
        CONNECTION_NOTICE_PAGE_POSITION,
      ),
    ]
    const orderTargets = collectDisconnectedConnectionBuckets(
      orderRuntimeSummary.value,
      account.id,
      [MARKET_TAG_PERP, MARKET_TAG_SPOT, MARKET_TAG_PM],
      CONNECTION_NOTICE_PAGE_ORDER,
    )
    const positionNotice = buildConnectionNotice(account, CONNECTION_NOTICE_PAGE_POSITION, positionTargets)
    const orderNotice = buildConnectionNotice(account, CONNECTION_NOTICE_PAGE_ORDER, orderTargets)
    if (positionNotice) notices.push(positionNotice)
    if (orderNotice) notices.push(orderNotice)
  }
  return notices
})
const positionStatsAggregationDegree = computed(() =>
  String(runtimeSummary.value?.aggregation_degree || 'low').trim().toLowerCase() || 'low',
)
const positionStatsStablecoinValueScope = computed(() => {
  const normalized = String(runtimeSummary.value?.stablecoin_value_scope || STABLECOIN_VALUE_SCOPE_USDC)
    .trim()
    .toLowerCase()
  return STABLECOIN_VALUE_SCOPES.includes(normalized) ? normalized : STABLECOIN_VALUE_SCOPE_USDC
})
const hiddenSmallThresholdValue = computed(() => {
  const numeric = Number(runtimeSummary.value?.hidden_small_threshold)
  return Number.isFinite(numeric) && numeric >= 0 ? numeric : POSITION_STATS_DEFAULT_HIDDEN_SMALL_THRESHOLD
})
const positionStatsAggregationDegreeSelectValue = computed(() =>
  aggregationDegreeSaving.value && aggregationDegreeDraft.value
    ? aggregationDegreeDraft.value
    : positionStatsAggregationDegree.value,
)
const positionStatsStablecoinValueScopeSelectValue = computed(() =>
  stablecoinValueScopeSaving.value && stablecoinValueScopeDraft.value
    ? stablecoinValueScopeDraft.value
    : positionStatsStablecoinValueScope.value,
)
const positionStatsChartStablecoinValueShare = computed(() =>
  runtimeSummary.value?.include_stablecoin_value_in_chart !== false,
)
const positionStatsChartStablecoinValueShareSelectValue = computed(() =>
  chartStablecoinValueShareSaving.value && chartStablecoinValueShareDraft.value !== null
    ? chartStablecoinValueShareDraft.value
    : positionStatsChartStablecoinValueShare.value,
)
const positionStatsVisualPanelVisible = computed(() =>
  visualPanelVisibilitySaving.value && visualPanelVisibilityDraft.value !== null
    ? visualPanelVisibilityDraft.value
    : runtimeSummary.value?.visual_panel_visible !== false,
)
const positionStatsEquitySnapshotChartVisible = computed(() =>
  equitySnapshotChartVisibleSaving.value && equitySnapshotChartVisibleDraft.value !== null
    ? equitySnapshotChartVisibleDraft.value
    : runtimeSummary.value?.equity_snapshot_chart_visible !== false,
)
const positionStatsVisualScope = computed(() =>
  visualScopeSaving.value && visualScopeDraft.value
    ? normalizePositionStatsVisualScope(visualScopeDraft.value)
    : normalizePositionStatsVisualScope(runtimeSummary.value?.visual_scope),
)
const positionStatsAssetFilter = computed(() =>
  normalizePositionStatsAssetFilter(runtimeSummary.value?.asset_filter),
)
const positionStatsEquitySnapshots = computed(() =>
  Array.isArray(runtimeSummary.value?.equity_snapshots) ? runtimeSummary.value.equity_snapshots : [],
)
const positionStatsVisualMetricsLayout = computed(() =>
  Array.isArray(runtimeSummary.value?.visual_metrics_layout)
    ? runtimeSummary.value.visual_metrics_layout
    : [],
)
const hiddenSmallThresholdPlaceholder = computed(() => String(hiddenSmallThresholdValue.value))
const normalizedHiddenSmallThresholdDraft = computed(() =>
  String(hiddenSmallThresholdDraft.value || '')
    .replace(/[^\d.]/g, '')
    .replace(/(\..*)\./g, '$1'),
)
const parsedHiddenSmallThreshold = computed(() => {
  const text = normalizedHiddenSmallThresholdDraft.value.trim()
  if (!text) return null
  const numeric = Number.parseFloat(text)
  return Number.isFinite(numeric) && numeric >= 0 ? numeric : null
})
const isHiddenSmallThresholdDirty = computed(() => {
  if (!normalizedHiddenSmallThresholdDraft.value.trim()) return false
  return Number(parsedHiddenSmallThreshold.value) !== Number(hiddenSmallThresholdValue.value)
})
const canSaveHiddenSmallThreshold = computed(
  () =>
    !hiddenSmallThresholdSaving.value &&
    parsedHiddenSmallThreshold.value !== null &&
    isHiddenSmallThresholdDirty.value,
)

function translatePositionStatsText(key, params = {}) {
  return tGlobal(key, params)
}

function normalizePositionStatsVisualScope(value) {
  return String(value || '').trim().toUpperCase() === POSITION_STATS_VISUAL_SCOPE_CHECKED
    ? POSITION_STATS_VISUAL_SCOPE_CHECKED
    : POSITION_STATS_VISUAL_SCOPE_ALL
}

function normalizePositionStatsAssetFilterMode(value) {
  const normalized = String(value || '').trim().toLowerCase()
  return POSITION_STATS_ASSET_FILTER_MODES.includes(normalized)
    ? normalized
    : POSITION_STATS_ASSET_FILTER_MODE_BLACKLIST
}

function normalizePositionStatsAssetFilterItems(items) {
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

function normalizePositionStatsAssetFilter(value) {
  const source = value && typeof value === 'object' ? value : {}
  return {
    mode: normalizePositionStatsAssetFilterMode(source.mode),
    blacklist: normalizePositionStatsAssetFilterItems(source.blacklist),
    whitelist: normalizePositionStatsAssetFilterItems(source.whitelist),
  }
}

const displayHiddenSmallLabel = computed(() => tGlobal('ui.app.text.position_stats_hidden_small_label'))
const displayHiddenSmallGroupTitle = computed(() => tGlobal('ui.app.text.position_stats_hidden_small_group_title'))
const displayDragLockedItemTooltip = computed(() =>
  tGlobal('ui.app.text.position_stats_drag_locked_item_tooltip'),
)
const displayHiddenSmallCheckboxTooltip = computed(() =>
  tGlobal('ui.app.text.position_stats_hidden_small_checkbox_tooltip'),
)
const displayHiddenSmallLabelTooltip = computed(
  () => tGlobal('ui.app.text.position_stats_hidden_small_label_tooltip'),
)
const hasDisplayItems = computed(() =>
  displaySections.value.some((section) => Array.isArray(section.items) && section.items.length > 0),
)

function hasSectionDisplayItems(section) {
  return Array.isArray(section?.items) && section.items.length > 0
}

function canMoveSection(section) {
  return section?.canMoveSection !== false
}

function canCollapseSection(section) {
  return section?.canCollapseSection !== false
}

function isSectionCollapsed(section) {
  const sectionId = String(section?.id || '').trim()
  if (sectionId && sectionCollapsedOverrideMap.value?.[sectionId]) {
    return sectionCollapsedOverrideMap.value[sectionId].collapsed === true
  }
  if (isHiddenSmallSection(section)) return true
  return section?.collapsed === true
}

function canToggleSectionChecked(section) {
  return hasSectionDisplayItems(section) && section?.isCustomSection !== true && section?.isHiddenSmallSection !== true
}

function getSectionDisplayItems(section) {
  return Array.isArray(section?.items) ? section.items : []
}

function isCustomSectionItem(section, displayItem) {
  return section?.isCustomSection === true && displayItem?.kind === SOURCE_KIND_CUSTOM
}

function isDisplayItemChecked(section, displayItem) {
  if (isCustomSectionItem(section, displayItem) || displayItem?.hiddenSmall) return false
  const optimisticChecked = optimisticItemCheckedMap.value?.[String(displayItem?.id || '').trim()]
  if (typeof optimisticChecked === 'boolean') return optimisticChecked
  return displayItem?.checked === true
}

function isHiddenSmallSection(section) {
  return section?.isHiddenSmallSection === true || section?.id === POSITION_STATS_HIDDEN_SMALL_SECTION_ID
}

function isHiddenSmallItem(displayItem) {
  return displayItem?.hiddenSmall === true
}

function usesLockedItemDragTooltip(section) {
  return isCustomSection(section) || isHiddenSmallSection(section)
}

function isCustomDisplayItem(displayItem) {
  return displayItem?.kind === SOURCE_KIND_CUSTOM
}

function canDragDisplayItem(displayItem) {
  if (isCustomDisplayItem(displayItem)) return true
  return !isHiddenSmallItem(displayItem) || displayItem?.dragLockedToSectionId === POSITION_STATS_HIDDEN_SMALL_SECTION_ID
}

function displaySectionTitle(section) {
  if (isHiddenSmallSection(section)) {
    return displayHiddenSmallGroupTitle.value
  }
  if (isCustomSection(section)) {
    return tGlobal('ui.app.text.position_stats_custom_group_title')
  }
  const sectionId = String(section?.id || '').trim()
  const defaultMatch = sectionId.match(/^section-(\d+)$/)
  if (defaultMatch) {
    const defaultTitle = tGlobal('ui.app.text.position_stats_default_section_title_param0', {
      p0: defaultMatch[1],
    })
    if (!String(section?.title || '').trim() || String(section?.title || '').trim() === defaultTitle) {
      return defaultTitle
    }
  }
  return String(section?.title || '').trim()
}

function isCustomSection(section) {
  return section?.isCustomSection === true || section?.id === POSITION_STATS_CUSTOM_SECTION_ID
}

function customSectionTooltip() {
  return tGlobal('ui.app.text.position_stats_custom_group_tooltip')
}

function isSectionBulkChecked(section) {
  const items = getSectionDisplayItems(section)
  return items.length > 0 && items.some((item) => item?.checked !== false)
}

function isSectionBulkActionDisabled(section) {
  if (!canToggleSectionChecked(section)) return true
  const items = getSectionDisplayItems(section)
  if (isMapFlag(sectionCheckSavingMap, section?.id)) return true
  return items.some((item) => isMapFlag(itemSavingMap, item?.id))
}

function setSectionItemSavingFlags(section, value) {
  const nextMap = { ...itemSavingMap.value }
  for (const item of getSectionDisplayItems(section)) {
    const itemId = String(item?.id || '').trim()
    if (!itemId) continue
    nextMap[itemId] = Boolean(value)
  }
  itemSavingMap.value = nextMap
}

function sanitizeItemExpandState(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return {}
  return Object.fromEntries(
    Object.entries(raw)
      .map(([itemId, expanded]) => {
        const normalized = String(itemId || '').trim()
        return normalized ? [normalized, Boolean(expanded)] : null
      })
      .filter(Boolean),
  )
}

function readStoredItemExpandState() {
  try {
    return sanitizeItemExpandState(
      JSON.parse(localStorage.getItem(POSITION_STATS_ITEM_EXPAND_STATE_STORAGE_KEY) || 'null'),
    )
  } catch {
    return {}
  }
}

function persistItemExpandState(nextState) {
  const sanitizedState = sanitizeItemExpandState(nextState)
  itemExpandStateMap.value = sanitizedState
  try {
    localStorage.setItem(POSITION_STATS_ITEM_EXPAND_STATE_STORAGE_KEY, JSON.stringify(sanitizedState))
  } catch {
    // ignore
  }
}

function isItemExpanded(itemId) {
  return itemExpandStateMap.value[String(itemId || '').trim()] === true
}

function toggleItemExpanded(itemId) {
  const normalized = String(itemId || '').trim()
  if (!normalized) return
  persistItemExpandState({
    ...itemExpandStateMap.value,
    [normalized]: !isItemExpanded(normalized),
  })
}

function setMapFlag(targetRef, key, value) {
  targetRef.value = {
    ...targetRef.value,
    [key]: Boolean(value),
  }
}

function isMapFlag(targetRef, key) {
  return Boolean(targetRef.value?.[key])
}

function setMapValue(targetRef, key, value) {
  targetRef.value = {
    ...targetRef.value,
    [key]: value,
  }
}

function deleteMapValue(targetRef, key) {
  const nextMap = { ...targetRef.value }
  delete nextMap[key]
  targetRef.value = nextMap
}

function normalizeConnectionNoticeAccountId(value) {
  return String(value || '').trim()
}

function stripConnectionNoticePmSuffix(value) {
  return normalizeConnectionNoticeAccountId(value).replace(/#pm$/i, '')
}

function normalizeConnectionNoticeMarketType(value) {
  const normalized = String(value || '').trim().toUpperCase()
  if (normalized === MARKET_TAG_PERP) return 'FUTURES'
  if (normalized === MARKET_TAG_PM.toUpperCase() || normalized === 'PM') return 'PM'
  return normalized
}

function connectionNoticeRuntimeItems(summary) {
  return Array.isArray(summary?.items) ? summary.items : []
}

function connectionNoticeAccountFallbackId(accountItem) {
  const exchange = String(accountItem?.exchange || '').trim().toLowerCase()
  const account = String(accountItem?.account || '').trim()
  return exchange && account ? `${exchange}/${account}` : ''
}

function connectionNoticeAccountSourceId(accountItem) {
  return stripConnectionNoticePmSuffix(
    accountItem?.source_account_id ||
      accountItem?.account_id ||
      connectionNoticeAccountFallbackId(accountItem),
  )
}

function isConnectionNoticeAccountMatch(accountItem, accountId) {
  const target = normalizeConnectionNoticeAccountId(accountId)
  if (!target) return false
  const itemAccountId = normalizeConnectionNoticeAccountId(
    accountItem?.account_id || connectionNoticeAccountFallbackId(accountItem),
  )
  const sourceAccountId = connectionNoticeAccountSourceId(accountItem)
  return (
    itemAccountId === target ||
    sourceAccountId === target ||
    stripConnectionNoticePmSuffix(itemAccountId) === stripConnectionNoticePmSuffix(target)
  )
}

function connectionNoticeBucketRequestAccountId(accountItem, bucket, fallbackAccountId) {
  const bucketExchange = String(bucket?.exchange || accountItem?.exchange || '').trim().toLowerCase()
  const bucketAccount = String(bucket?.account || accountItem?.account || '').trim()
  if (bucketExchange && bucketAccount) return `${bucketExchange}/${bucketAccount}`
  return stripConnectionNoticePmSuffix(
    bucket?.account_id ||
      accountItem?.source_account_id ||
      accountItem?.account_id ||
      fallbackAccountId,
  )
}

function connectionNoticeBucketId(target) {
  return [
    target.pageId,
    target.requestAccountId,
    target.visualAccountId,
    target.marketType,
    target.status,
  ]
    .map((part) => String(part || '').trim())
    .join('|')
}

function collectDisconnectedConnectionBuckets(summary, accountId, marketTypes, pageId) {
  const allowedMarketTypes = new Set(
    (Array.isArray(marketTypes) ? marketTypes : [])
      .map(normalizeConnectionNoticeMarketType)
      .filter(Boolean),
  )
  if (!allowedMarketTypes.size) return []
  const targets = []
  for (const accountItem of connectionNoticeRuntimeItems(summary)) {
    if (!accountItem || typeof accountItem !== 'object') continue
    if (!isConnectionNoticeAccountMatch(accountItem, accountId)) continue
    const markets = accountItem?.markets && typeof accountItem.markets === 'object' ? accountItem.markets : {}
    for (const marketType of CONNECTION_NOTICE_MARKET_ORDER) {
      if (!allowedMarketTypes.has(marketType)) continue
      const bucket = markets?.[marketType]
      if (!bucket || bucket?.client_connected) continue
      const requestAccountId = connectionNoticeBucketRequestAccountId(accountItem, bucket, accountId)
      if (!requestAccountId) continue
      const target = {
        pageId,
        requestAccountId,
        visualAccountId: normalizeConnectionNoticeAccountId(accountItem?.account_id || requestAccountId),
        marketType,
        status: String(bucket?.client_status || '').trim().toUpperCase() || 'DISCONNECTED',
      }
      target.bucketId = connectionNoticeBucketId(target)
      targets.push(target)
    }
  }
  return targets
}

function buildConnectionNoticeId(pageId, accountId) {
  return JSON.stringify([String(pageId || '').trim(), normalizeConnectionNoticeAccountId(accountId)])
}

function connectionNoticeAccountIdFromId(noticeId) {
  try {
    const parsed = JSON.parse(noticeId)
    return normalizeConnectionNoticeAccountId(Array.isArray(parsed) ? parsed[1] : '')
  } catch {
    return ''
  }
}

function connectionNoticePageLabelKey(pageId) {
  return pageId === CONNECTION_NOTICE_PAGE_ORDER
    ? 'ui.app.text.position_stats_connection_gap_order_page'
    : 'ui.app.text.position_stats_connection_gap_position_page'
}

function buildConnectionNotice(account, pageId, targets) {
  const disconnectedTargets = Array.isArray(targets) ? targets.filter((target) => target?.bucketId) : []
  if (!disconnectedTargets.length) return null
  const id = buildConnectionNoticeId(pageId, account.id)
  const signature = disconnectedTargets
    .map((target) => target.bucketId)
    .sort()
    .join('\n')
  if (ignoredConnectionNoticeMap.value?.[id] === signature) return null
  return {
    id,
    pageId,
    accountId: account.id,
    accountName: account.name,
    pageLabelKey: connectionNoticePageLabelKey(pageId),
    signature,
    targets: disconnectedTargets,
  }
}

function connectionNoticeHighlightAccountIds(notice) {
  const accountId = normalizeConnectionNoticeAccountId(notice?.accountId)
  if (!accountId) return []
  const shouldIncludePmAccount =
    accountId.toLowerCase().startsWith('hyperliquid/') ||
    (Array.isArray(notice?.targets) && notice.targets.some((target) => target?.marketType === 'PM'))
  return [
    accountId,
    ...(shouldIncludePmAccount ? [`${stripConnectionNoticePmSuffix(accountId)}${CONNECTION_NOTICE_PM_VISUAL_SUFFIX}`] : []),
  ].filter((item, index, array) => item && array.indexOf(item) === index)
}

async function loadPmPositionRuntimeSummary() {
  try {
    const res = await api.get('/pm/positions/runtime')
    pmPositionRuntimeSummary.value = res.data || { items: [], updated_at: '' }
  } catch {
    pmPositionRuntimeSummary.value = { items: [], updated_at: '' }
  }
}

function openConnectionNoticeSettings(notice) {
  const accountIds = connectionNoticeHighlightAccountIds(notice)
  if (!accountIds.length) return
  if (notice?.pageId === CONNECTION_NOTICE_PAGE_ORDER) {
    persistOrderDataTarget({ accountIds })
    localStorage.setItem('trade_current_view', 'USER')
    selectNav('settings')
    window.dispatchEvent(
      new CustomEvent(SETTINGS_SECTION_SWITCH_EVENT, {
        detail: { sectionId: SETTINGS_SECTION_ID_ORDER_DATA },
      }),
    )
    return
  }
  persistPositionDataTarget({ accountIds })
  localStorage.setItem('trade_current_view', 'USER')
  selectNav('settings')
  window.dispatchEvent(
    new CustomEvent(SETTINGS_SECTION_SWITCH_EVENT, {
      detail: { sectionId: SETTINGS_SECTION_ID_POSITION_DATA },
    }),
  )
}

async function connectConnectionNotice(notice) {
  const noticeId = String(notice?.id || '')
  if (!noticeId || isMapFlag(connectionNoticeActioningMap, noticeId)) return
  const targets = Array.isArray(notice?.targets) ? notice.targets : []
  if (!targets.length) return
  setMapFlag(connectionNoticeActioningMap, noticeId, true)
  try {
    for (const target of targets) {
      if (target?.pageId === CONNECTION_NOTICE_PAGE_ORDER) {
        await requestOrderRuntimeBucketAction('connect', target.requestAccountId, target.marketType)
      } else {
        await requestPositionRuntimeBucketAction('connect', target.requestAccountId, target.marketType)
      }
    }
    if (notice.pageId === CONNECTION_NOTICE_PAGE_ORDER) {
      await loadOrderRuntimeSummary({ silent: true })
    } else {
      await Promise.all([
        loadPositionRuntimeSummary({ silent: true }),
        targets.some((target) => target?.marketType === 'PM')
          ? loadPmPositionRuntimeSummary()
          : Promise.resolve(),
      ])
    }
  } catch (error) {
    showSaveError('ui.app.text.position_stats_connection_gap_connect_failed_title', error)
  } finally {
    setMapFlag(connectionNoticeActioningMap, noticeId, false)
  }
}

function ignoreConnectionNotice(notice) {
  const noticeId = String(notice?.id || '')
  const signature = String(notice?.signature || '')
  if (!noticeId || !signature) return
  ignoredConnectionNoticeMap.value = {
    ...ignoredConnectionNoticeMap.value,
    [noticeId]: signature,
  }
}

function pruneConnectionNoticeIgnores() {
  const selectedIds = new Set(selectedConnectionNoticeAccountIds.value)
  const nextMap = {}
  for (const [noticeId, signature] of Object.entries(ignoredConnectionNoticeMap.value || {})) {
    const accountId = connectionNoticeAccountIdFromId(noticeId)
    if (accountId && selectedIds.has(accountId)) nextMap[noticeId] = signature
  }
  ignoredConnectionNoticeMap.value = nextMap
}

function clearSectionCollapseConfirmTimer(sectionId) {
  const timer = sectionCollapseConfirmTimers.get(sectionId)
  if (!timer) return
  clearTimeout(timer)
  sectionCollapseConfirmTimers.delete(sectionId)
}

function clearAllSectionCollapseConfirmTimers() {
  sectionCollapseConfirmTimers.forEach((timer) => clearTimeout(timer))
  sectionCollapseConfirmTimers.clear()
}

function clearSectionDragConfirmTimer() {
  if (!sectionDragConfirmTimer) return
  clearTimeout(sectionDragConfirmTimer)
  sectionDragConfirmTimer = null
}

function clearItemDragConfirmTimer() {
  if (!itemDragConfirmTimer) return
  clearTimeout(itemDragConfirmTimer)
  itemDragConfirmTimer = null
}

function isAggregateDisplayItem(displayItem) {
  const itemId = String(displayItem?.id || '').trim()
  return itemId.startsWith(`${POSITION_STATS_AGGREGATE_PREFIX}:`)
}

function setOptimisticItemChecked(itemId, checked) {
  const normalized = String(itemId || '').trim()
  if (!normalized) return
  optimisticItemCheckedMap.value = {
    ...optimisticItemCheckedMap.value,
    [normalized]: Boolean(checked),
  }
}

function clearOptimisticItemChecked(itemId) {
  const normalized = String(itemId || '').trim()
  if (!normalized || !(normalized in (optimisticItemCheckedMap.value || {}))) return
  deleteMapValue(optimisticItemCheckedMap, normalized)
}

function setOptimisticCustomItemPatch(itemId, draft) {
  const normalized = String(itemId || '').trim()
  if (!normalized) return
  optimisticCustomItemPatchMap.value = {
    ...optimisticCustomItemPatchMap.value,
    [normalized]: { ...draft, id: normalized },
  }
}

function clearOptimisticCustomItemPatch(itemId) {
  const normalized = String(itemId || '').trim()
  if (!normalized || !(normalized in (optimisticCustomItemPatchMap.value || {}))) return
  deleteMapValue(optimisticCustomItemPatchMap, normalized)
}

function findSummaryDisplayItem(summary, itemId) {
  const normalized = String(itemId || '').trim()
  if (!normalized) return null
  const sections = Array.isArray(summary?.sections) ? summary.sections : []
  for (const section of sections) {
    const match = Array.isArray(section?.items)
      ? section.items.find((item) => String(item?.id || '').trim() === normalized)
      : null
    if (match) return match
  }
  return null
}

function syncConfirmedOptimisticCustomItems(summary) {
  const patchMap = optimisticCustomItemPatchMap.value || {}
  const itemIds = Object.keys(patchMap)
  if (!summary || !itemIds.length) return
  itemIds.forEach((itemId) => {
    const patch = patchMap[itemId]
    const displayItem = findSummaryDisplayItem(summary, itemId)
    if (!displayItem) {
      clearOptimisticCustomItemPatch(itemId)
      return
    }
    const sameName = String(displayItem?.displayName || '').trim() === (String(patch?.name || '').trim() || '--')
    const sameMarketTag = normalizeMarketTag(displayItem?.marketTag) === normalizeMarketTag(patch?.marketTag)
    if (sameName && sameMarketTag) clearOptimisticCustomItemPatch(itemId)
  })
}

function clearItemCheckConfirmTimer(itemId) {
  const normalized = String(itemId || '').trim()
  if (!normalized) return
  const timer = itemCheckConfirmTimers.get(normalized)
  if (!timer) return
  clearTimeout(timer)
  itemCheckConfirmTimers.delete(normalized)
}

function clearAllItemCheckConfirmTimers() {
  itemCheckConfirmTimers.forEach((timer) => clearTimeout(timer))
  itemCheckConfirmTimers.clear()
}

function startOptimisticItemCheckedConfirmation(itemId, checked) {
  const normalized = String(itemId || '').trim()
  if (!normalized) return
  clearItemCheckConfirmTimer(normalized)
  setOptimisticItemChecked(normalized, checked)
  const timer = setTimeout(() => {
    clearOptimisticItemChecked(normalized)
    itemCheckConfirmTimers.delete(normalized)
  }, POSITION_STATS_ITEM_CHECK_CONFIRM_TIMEOUT_MS)
  itemCheckConfirmTimers.set(normalized, timer)
}

function syncConfirmedOptimisticItemChecked(summary) {
  if (!summary || !itemCheckConfirmTimers.size) return
  const nextIdsToClear = []
  const sections = Array.isArray(summary?.sections) ? summary.sections : []
  for (const [itemId] of itemCheckConfirmTimers.entries()) {
    const displayItem = sections
      .flatMap((section) => (Array.isArray(section?.items) ? section.items : []))
      .find((item) => String(item?.id || '').trim() === itemId)
    if (!displayItem) {
      nextIdsToClear.push(itemId)
      continue
    }
    const optimisticChecked = optimisticItemCheckedMap.value?.[itemId]
    if (typeof optimisticChecked === 'boolean' && (displayItem?.checked === true) === optimisticChecked) {
      nextIdsToClear.push(itemId)
    }
  }
  nextIdsToClear.forEach((itemId) => {
    clearItemCheckConfirmTimer(itemId)
    clearOptimisticItemChecked(itemId)
  })
}

function applyOptimisticSectionMove(sectionId, targetSectionId, placement) {
  const currentOrder = displaySections.value.map((section) => String(section?.id || '').trim()).filter(Boolean)
  const movingId = String(sectionId || '').trim()
  if (!movingId || !currentOrder.includes(movingId)) return false
  const nextOrder = currentOrder.filter((id) => id !== movingId)
  const targetId = String(targetSectionId || '').trim()
  let insertIndex = nextOrder.length
  if (targetId) {
    const targetIndex = nextOrder.indexOf(targetId)
    if (targetIndex >= 0) insertIndex = placement === 'before' ? targetIndex : targetIndex + 1
  }
  nextOrder.splice(insertIndex, 0, movingId)
  if (nextOrder.join('\u0001') === currentOrder.join('\u0001')) return false
  optimisticSectionOrder.value = nextOrder
  clearSectionDragConfirmTimer()
  sectionDragConfirmTimer = setTimeout(() => {
    optimisticSectionOrder.value = null
    pendingSectionOrderConfirmation.value = null
    sectionDragConfirmTimer = null
  }, POSITION_STATS_DRAG_CONFIRM_TIMEOUT_MS)
  return true
}

function runtimeSourceIdsForDisplayItem(displayItem) {
  const sourceIds = Array.isArray(displayItem?.aggregateSourceItemIds)
    ? displayItem.aggregateSourceItemIds
    : []
  const normalizedSourceIds = sourceIds.map((itemId) => String(itemId || '').trim()).filter(Boolean)
  if (normalizedSourceIds.length) return normalizedSourceIds
  const itemId = String(displayItem?.id || '').trim()
  return itemId ? [itemId] : []
}

function findDisplayItem(itemId) {
  const normalized = String(itemId || '').trim()
  if (!normalized) return null
  for (const section of displaySections.value) {
    const match = Array.isArray(section?.items)
      ? section.items.find((item) => item?.id === normalized)
      : null
    if (match) return match
  }
  return null
}

function applyOptimisticItemMove(itemId, targetSectionId, targetItemId, placement) {
  const displayItem = findDisplayItem(itemId)
  if (displayItem && displayItem?.id === targetItemId) return false
  const sourceIds = runtimeSourceIdsForDisplayItem(displayItem)
  if (!displayItem || !sourceIds.length || !targetSectionId) return false
  optimisticItemMove.value = {
    itemId,
    targetSectionId,
    targetItemId,
    placement: placement === 'before' ? 'before' : 'after',
    sourceIds,
  }
  clearItemDragConfirmTimer()
  itemDragConfirmTimer = setTimeout(() => {
    optimisticItemMove.value = null
    pendingItemOrderConfirmation.value = null
    itemDragConfirmTimer = null
  }, POSITION_STATS_DRAG_CONFIRM_TIMEOUT_MS)
  return true
}

function sectionOrderSnapshot(sections) {
  return (Array.isArray(sections) ? sections : [])
    .map((section) => String(section?.id || '').trim())
    .filter(Boolean)
}

function itemOrderSnapshot(sections) {
  return (Array.isArray(sections) ? sections : [])
    .map((section) => ({
      sectionId: String(section?.id || '').trim(),
      itemIds: (Array.isArray(section?.items) ? section.items : [])
        .map((item) => String(item?.id || '').trim())
        .filter(Boolean),
    }))
    .filter((section) => section.sectionId)
}

function stringArrayEquals(left, right) {
  if (!Array.isArray(left) || !Array.isArray(right) || left.length !== right.length) return false
  return left.every((item, index) => item === right[index])
}

function sectionOrderMatches(summary, expectedOrder) {
  return stringArrayEquals(sectionOrderSnapshot(summary?.sections), expectedOrder)
}

function itemOrderMatches(summary, expectedOrder) {
  const actual = itemOrderSnapshot(summary?.sections)
  if (!Array.isArray(expectedOrder) || actual.length !== expectedOrder.length) return false
  return expectedOrder.every((expectedSection, index) => {
    const actualSection = actual[index]
    return (
      actualSection?.sectionId === expectedSection.sectionId &&
      stringArrayEquals(actualSection?.itemIds, expectedSection.itemIds)
    )
  })
}

function syncConfirmedOptimisticOrders(summary) {
  if (pendingSectionOrderConfirmation.value && sectionOrderMatches(summary, pendingSectionOrderConfirmation.value)) {
    clearOptimisticSectionMove()
  }
  if (pendingItemOrderConfirmation.value && itemOrderMatches(summary, pendingItemOrderConfirmation.value)) {
    clearOptimisticItemMove()
  }
}

function beforeSectionItemsEnter(el) {
  el.style.height = '0px'
  el.style.opacity = '0'
  el.style.overflow = 'hidden'
  el.style.transform = 'translateY(-6px)'
}

function enterSectionItems(el) {
  requestAnimationFrame(() => {
    el.style.height = `${el.scrollHeight}px`
    el.style.opacity = '1'
    el.style.transform = 'translateY(0)'
  })
}

function afterSectionItemsTransition(el) {
  el.style.height = ''
  el.style.opacity = ''
  el.style.overflow = ''
  el.style.transform = ''
}

function beforeSectionItemsLeave(el) {
  el.style.height = `${el.scrollHeight}px`
  el.style.opacity = '1'
  el.style.overflow = 'hidden'
  el.style.transform = 'translateY(0)'
  void el.offsetHeight
}

function leaveSectionItems(el) {
  requestAnimationFrame(() => {
    el.style.height = '0px'
    el.style.opacity = '0'
    el.style.transform = 'translateY(-6px)'
  })
}

function clearOptimisticSectionMove() {
  clearSectionDragConfirmTimer()
  optimisticSectionOrder.value = null
  pendingSectionOrderConfirmation.value = null
}

function clearOptimisticItemMove() {
  clearItemDragConfirmTimer()
  optimisticItemMove.value = null
  pendingItemOrderConfirmation.value = null
}

function setSectionCollapsedOverride(sectionId, collapsed) {
  sectionCollapsedOverrideMap.value = {
    ...sectionCollapsedOverrideMap.value,
    [sectionId]: { collapsed },
  }
}

function clearSectionCollapsedOverride(sectionId) {
  deleteMapValue(sectionCollapsedOverrideMap, sectionId)
}

function limitPositionStatsText(value) {
  return String(value ?? '').slice(0, POSITION_STATS_TEXT_MAX_LENGTH)
}

function normalizeHiddenSmallThresholdText(value) {
  const text = String(value ?? '').replace(/[^\d.]/g, '')
  const [integerPart = '', ...decimalParts] = text.split('.')
  if (!decimalParts.length) return integerPart
  return `${integerPart}.${decimalParts.join('')}`
}

function formatHiddenSmallThresholdDraftValue(value) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0) return ''
  return String(numeric)
}

function syncHiddenSmallThresholdDraft() {
  if (hiddenSmallThresholdSaving.value) return
  if (hiddenSmallThresholdFocused.value) return
  if (isHiddenSmallThresholdDirty.value) return
  hiddenSmallThresholdDraft.value = formatHiddenSmallThresholdDraftValue(hiddenSmallThresholdValue.value)
}

function errorMessage(error) {
  return error?.response?.data?.detail || error?.message || '-'
}

function showSaveError(titleKey, error) {
  addToast({
    preference: titleKey,
    title: tGlobal(titleKey),
    message: errorMessage(error),
    type: 'error',
  })
}

async function togglePositionStatsAccount(account) {
  const accountId = String(account?.id || '').trim()
  if (!accountId || isMapFlag(accountSavingMap, accountId)) return
  setMapFlag(accountSavingMap, accountId, true)
  try {
    await updateAccountScope(accountId, !account.enabled)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_account_scope_save_failed_title', error)
  } finally {
    setMapFlag(accountSavingMap, accountId, false)
  }
}

function setSectionTitleDraft(sectionId, value) {
  sectionTitleDrafts.value = {
    ...sectionTitleDrafts.value,
    [sectionId]: limitPositionStatsText(value),
  }
}

function setSectionTitleInputRef(sectionId, el) {
  if (!el) {
    sectionTitleInputRefs.delete(sectionId)
    return
  }
  sectionTitleInputRefs.set(sectionId, el)
}

function focusSectionTitleInput(sectionId) {
  const target = sectionTitleInputRefs.get(sectionId)
  if (!target || typeof target.focus !== 'function') return
  target.focus()
  if (typeof target.select === 'function') target.select()
}

function startEditingSection(section) {
  if (section?.canEditTitle === false) return
  editingSectionId.value = section.id
  setSectionTitleDraft(section.id, displaySectionTitle(section))
  nextTick(() => focusSectionTitleInput(section.id))
}

async function saveSectionTitle(section) {
  const sectionId = String(section?.id || '').trim()
  if (!sectionId || isMapFlag(sectionSavingMap, sectionId)) return
  const draft = limitPositionStatsText(sectionTitleDrafts.value?.[sectionId]).trim()
  const nextTitle = draft || displaySectionTitle(section)
  setMapFlag(sectionSavingMap, sectionId, true)
  try {
    await updateSectionTitle(sectionId, nextTitle)
    editingSectionId.value = ''
  } catch (error) {
    showSaveError('ui.app.text.position_stats_section_save_failed_title', error)
  } finally {
    setMapFlag(sectionSavingMap, sectionId, false)
  }
}

async function addSection() {
  if (addSectionSaving.value) return
  addSectionSaving.value = true
  try {
    const summary = await addBackendSection()
    const sectionId = summary?.created_section_id || ''
    if (sectionId) {
      const section = summary.sections?.find((item) => item.id === sectionId)
      if (section) startEditingSection(section)
    }
  } catch (error) {
    showSaveError('ui.app.text.position_stats_section_save_failed_title', error)
  } finally {
    addSectionSaving.value = false
  }
}

async function deleteEmptySection(section) {
  const sectionId = String(section?.id || '').trim()
  if (!sectionId || section.itemIds?.length || isMapFlag(sectionSavingMap, sectionId)) return
  setMapFlag(sectionSavingMap, sectionId, true)
  try {
    await deleteBackendSection(sectionId)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_section_save_failed_title', error)
  } finally {
    setMapFlag(sectionSavingMap, sectionId, false)
  }
}

function isSectionControlsExpanded(sectionId) {
  return Boolean(expandedSectionControlMap.value?.[sectionId])
}

function toggleSectionControls(section) {
  const sectionId = String(section?.id || '').trim()
  if (!sectionId) return
  editingItemId.value = ''
  customItemDrafts.value = {}
  bindingPanelItemId.value = ''
  expandedSectionControlMap.value = {
    ...expandedSectionControlMap.value,
    [sectionId]: !isSectionControlsExpanded(sectionId),
  }
  if (isSectionCollapsed(section)) {
    void toggleSectionCollapsed(section)
  }
}

async function updateSectionChecked(section) {
  const sectionId = String(section?.id || '').trim()
  if (!sectionId || isSectionBulkActionDisabled(section)) return
  const nextChecked = !isSectionBulkChecked(section)
  setMapFlag(sectionCheckSavingMap, sectionId, true)
  setSectionItemSavingFlags(section, true)
  try {
    await updateBackendSectionChecked(sectionId, nextChecked)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_item_save_failed_title', error)
  } finally {
    setSectionItemSavingFlags(section, false)
    setMapFlag(sectionCheckSavingMap, sectionId, false)
  }
}

async function updateItemChecked(displayItem, section = null) {
  if (
    !displayItem ||
    isMapFlag(itemSavingMap, displayItem.id) ||
    (section && isMapFlag(sectionCheckSavingMap, section.id))
  ) {
    return
  }
  const itemId = String(displayItem?.id || '').trim()
  const nextChecked = !isDisplayItemChecked(section, displayItem)
  if (isAggregateDisplayItem(displayItem)) {
    startOptimisticItemCheckedConfirmation(itemId, nextChecked)
  }
  setMapFlag(itemSavingMap, displayItem.id, true)
  try {
    await updateBackendItemChecked(displayItem.id, nextChecked)
  } catch (error) {
    clearItemCheckConfirmTimer(itemId)
    clearOptimisticItemChecked(itemId)
    showSaveError('ui.app.text.position_stats_item_save_failed_title', error)
  } finally {
    setMapFlag(itemSavingMap, displayItem.id, false)
  }
}

async function updateAggregationDegree(payload) {
  const nextDegree = String(
    typeof payload === 'string' ? payload : payload?.target?.value || '',
  )
    .trim()
    .toLowerCase()
  if (!nextDegree || nextDegree === positionStatsAggregationDegree.value || aggregationDegreeSaving.value) return
  aggregationDegreeDraft.value = nextDegree
  aggregationDegreeSaving.value = true
  try {
    await updateBackendAggregationDegree(nextDegree)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_aggregation_degree_save_failed_title', error)
  } finally {
    aggregationDegreeSaving.value = false
    aggregationDegreeDraft.value = ''
  }
}

async function updateStablecoinValueScope(payload) {
  const nextScope = String(
    typeof payload === 'string' ? payload : payload?.target?.value || '',
  )
    .trim()
    .toLowerCase()
  if (
    !nextScope ||
    nextScope === positionStatsStablecoinValueScope.value ||
    stablecoinValueScopeSaving.value
  ) {
    return
  }
  stablecoinValueScopeDraft.value = nextScope
  stablecoinValueScopeSaving.value = true
  try {
    await updateBackendStablecoinValueScope(nextScope)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_stablecoin_value_scope_save_failed_title', error)
  } finally {
    stablecoinValueScopeSaving.value = false
    stablecoinValueScopeDraft.value = ''
  }
}

async function updateIncludeStablecoinValueInChart(payload) {
  const nextValue =
    typeof payload === 'boolean'
      ? payload
      : String(payload?.target?.value ?? payload ?? '')
          .trim()
          .toLowerCase() === 'true'
  if (
    nextValue === positionStatsChartStablecoinValueShare.value ||
    chartStablecoinValueShareSaving.value
  ) {
    return
  }
  chartStablecoinValueShareDraft.value = nextValue
  chartStablecoinValueShareSaving.value = true
  try {
    await updateBackendIncludeStablecoinValueInChart(nextValue)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_chart_stablecoin_value_share_save_failed_title', error)
  } finally {
    chartStablecoinValueShareSaving.value = false
    chartStablecoinValueShareDraft.value = null
  }
}

async function toggleVisualPanelVisible() {
  if (visualPanelVisibilitySaving.value) return
  const nextValue = !positionStatsVisualPanelVisible.value
  visualPanelVisibilityDraft.value = nextValue
  visualPanelVisibilitySaving.value = true
  try {
    await updateBackendVisualPanelVisible(nextValue)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_visual_panel_visibility_save_failed_title', error)
  } finally {
    visualPanelVisibilitySaving.value = false
    visualPanelVisibilityDraft.value = null
  }
}

async function updateEquitySnapshotChartVisible(nextValue) {
  if (
    typeof nextValue !== 'boolean' ||
    nextValue === positionStatsEquitySnapshotChartVisible.value ||
    equitySnapshotChartVisibleSaving.value
  ) {
    return
  }
  equitySnapshotChartVisibleDraft.value = nextValue
  equitySnapshotChartVisibleSaving.value = true
  try {
    await updateBackendEquitySnapshotChartVisible(nextValue)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_equity_snapshot_chart_save_failed_title', error)
  } finally {
    equitySnapshotChartVisibleSaving.value = false
    equitySnapshotChartVisibleDraft.value = null
  }
}

async function updateVisualScope(nextScope) {
  const normalizedScope = normalizePositionStatsVisualScope(nextScope)
  if (normalizedScope === positionStatsVisualScope.value || visualScopeSaving.value) return
  visualScopeDraft.value = normalizedScope
  visualScopeSaving.value = true
  try {
    await updateBackendVisualScope(normalizedScope)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_visual_scope_save_failed_title', error)
  } finally {
    visualScopeSaving.value = false
    visualScopeDraft.value = ''
  }
}

async function updateAssetFilter(nextFilter) {
  if (assetFilterSaving.value) return
  assetFilterSaving.value = true
  try {
    await updateBackendAssetFilter(normalizePositionStatsAssetFilter(nextFilter))
  } catch (error) {
    showSaveError('ui.app.text.position_stats_asset_filter_save_failed_title', error)
  } finally {
    assetFilterSaving.value = false
  }
}

async function clearEquitySnapshotHistory() {
  if (equitySnapshotHistorySaving.value) return
  equitySnapshotHistorySaving.value = true
  try {
    await clearBackendEquitySnapshots()
  } catch (error) {
    showSaveError('ui.app.text.position_stats_equity_snapshot_history_clear_failed_title', error)
  } finally {
    equitySnapshotHistorySaving.value = false
  }
}

async function resetEquitySnapshotHistoryFromDate(startDate) {
  const normalizedDate = String(startDate || '').trim()
  if (!normalizedDate || equitySnapshotHistorySaving.value) return
  equitySnapshotHistorySaving.value = true
  try {
    await resetBackendEquitySnapshotsFromDate(normalizedDate)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_equity_snapshot_history_reset_failed_title', error)
  } finally {
    equitySnapshotHistorySaving.value = false
  }
}

async function updateVisualMetricsLayout(metrics) {
  const submittedMetrics = Array.isArray(metrics) ? metrics : []
  visualMetricsLayoutPendingSaveCount += 1
  visualMetricsLayoutSaving.value = true
  const saveJob = visualMetricsLayoutSaveChain
    .catch(() => {})
    .then(() => updateBackendVisualMetricsLayout(submittedMetrics))
  visualMetricsLayoutSaveChain = saveJob
  try {
    await saveJob
  } catch (error) {
    showSaveError('ui.app.text.position_stats_visual_metrics_layout_save_failed_title', error)
  } finally {
    visualMetricsLayoutPendingSaveCount = Math.max(0, visualMetricsLayoutPendingSaveCount - 1)
    if (!visualMetricsLayoutPendingSaveCount) {
      visualMetricsLayoutSaving.value = false
    }
  }
}

function handleHiddenSmallThresholdInput(event) {
  hiddenSmallThresholdDraft.value = normalizeHiddenSmallThresholdText(event?.target?.value)
}

function handleHiddenSmallThresholdFocus() {
  hiddenSmallThresholdFocused.value = true
}

function handleHiddenSmallThresholdBlur() {
  hiddenSmallThresholdFocused.value = false
}

async function saveHiddenSmallThreshold() {
  if (!canSaveHiddenSmallThreshold.value) return
  hiddenSmallThresholdSaving.value = true
  const submittedDraft = hiddenSmallThresholdDraft.value
  try {
    const summary = await updateBackendHiddenSmallThreshold(parsedHiddenSmallThreshold.value)
    const nextValue = Number(summary?.hidden_small_threshold)
    if (hiddenSmallThresholdDraft.value === submittedDraft) {
      hiddenSmallThresholdDraft.value = formatHiddenSmallThresholdDraftValue(
        Number.isFinite(nextValue) && nextValue >= 0
          ? nextValue
          : (parsedHiddenSmallThreshold.value ?? 0),
      )
    }
  } catch (error) {
    showSaveError('ui.app.text.position_stats_hidden_small_save_failed_title', error)
  } finally {
    hiddenSmallThresholdSaving.value = false
  }
}

async function setAllVisibleSectionsChecked(nextChecked) {
  if (bulkSectionCheckSaving.value) return
  const targetSections = displaySections.value.filter((section) => {
    if (!canToggleSectionChecked(section)) return false
    const items = getSectionDisplayItems(section)
    if (!items.length) return false
    return nextChecked
      ? items.some((item) => item?.checked !== true)
      : items.some((item) => item?.checked === true)
  })
  if (!targetSections.length) return
  bulkSectionCheckSaving.value = true
  try {
    for (const section of targetSections) {
      const sectionId = String(section?.id || '').trim()
      if (!sectionId) continue
      setMapFlag(sectionCheckSavingMap, sectionId, true)
      setSectionItemSavingFlags(section, true)
      try {
        await updateBackendSectionChecked(sectionId, nextChecked)
      } finally {
        setSectionItemSavingFlags(section, false)
        setMapFlag(sectionCheckSavingMap, sectionId, false)
      }
    }
  } catch (error) {
    showSaveError('ui.app.text.position_stats_section_save_failed_title', error)
  } finally {
    bulkSectionCheckSaving.value = false
  }
}

async function repartitionVisibleItemsByMarketTag() {
  if (layoutRepartitionSaving.value || positionStatsAggregationDegree.value === 'maximum') return
  const confirmed = confirm(
    tGlobal('ui.app.text.position_stats_visual_repartition_by_market_tag_confirm'),
  )
  if (!confirmed) return
  layoutRepartitionSaving.value = true
  try {
    await repartitionByMarketTagLayout()
  } catch (error) {
    showSaveError('ui.app.text.position_stats_layout_action_failed_title', error)
  } finally {
    layoutRepartitionSaving.value = false
  }
}

async function sortVisibleItemsByAbsExposure() {
  if (layoutSortSaving.value) return
  const confirmed = confirm(tGlobal('ui.app.text.position_stats_visual_sort_by_abs_exposure_confirm'))
  if (!confirmed) return
  layoutSortSaving.value = true
  try {
    await sortByAbsExposureLayout()
  } catch (error) {
    showSaveError('ui.app.text.position_stats_layout_action_failed_title', error)
  } finally {
    layoutSortSaving.value = false
  }
}

function getItemRaw(displayItem) {
  return displayItem?.raw || {}
}

function setItemFieldRef(itemId, fieldName, el) {
  const key = `${itemId}::${fieldName}`
  if (!el) {
    itemFieldRefs.delete(key)
    return
  }
  itemFieldRefs.set(key, el)
}

function focusItemField(itemId, fieldName) {
  const target = itemFieldRefs.get(`${itemId}::${fieldName}`)
  if (!target || typeof target.focus !== 'function') return
  target.focus()
  if (typeof target.select === 'function') target.select()
}

function beginEditCustomItem(displayItemOrId) {
  const item =
    typeof displayItemOrId === 'string'
      ? findDisplayItemById(displayItemOrId)
      : displayItemOrId
  if (!item || item.kind !== SOURCE_KIND_CUSTOM) return
  const draft = enforceCustomDraftConstraints({ ...getItemRaw(item), id: item.id })
  editingItemId.value = item.id
  customItemDrafts.value = {
    [item.id]: draft,
  }
  if (bindingPanelItemId.value !== item.id) bindingPanelItemId.value = ''
  nextTick(() => focusItemField(item.id, 'name'))
}

function findDisplayItemById(itemId) {
  const normalized = String(itemId || '').trim()
  if (!normalized) return null
  for (const section of displaySections.value) {
    const match = Array.isArray(section.items)
      ? section.items.find((entry) => entry?.id === normalized)
      : null
    if (match) return match
  }
  return null
}

function getCustomDraft(itemId) {
  return customItemDrafts.value?.[itemId] || {}
}

function isCustomDraftStablecoinValueName(draft) {
  const name = String(draft?.name || '').trim().toUpperCase()
  return Boolean(name) && STABLECOIN_VALUE_SCOPE_SYMBOLS[STABLECOIN_VALUE_SCOPE_MAINSTREAM].has(name)
}

function isCustomDraftLeverageLocked(draft) {
  return (
    normalizeAssetClass(draft?.assetClass) === ASSET_CLASS_PREDICTION_MARKET ||
    normalizeMarketTag(draft?.marketTag) === MARKET_TAG_SPOT
  )
}

function enforceCustomDraftConstraints(draft) {
  const nextDraft = { ...draft }
  if (isCustomDraftStablecoinValueName(nextDraft)) {
    nextDraft.marketTag = MARKET_TAG_SPOT
    if (normalizeAssetClass(nextDraft?.assetClass) === ASSET_CLASS_PREDICTION_MARKET) {
      nextDraft.direction = DIRECTION_LONG
    }
  }
  if (isCustomDraftLeverageLocked(nextDraft)) {
    nextDraft.leverageText = '1'
  }
  return nextDraft
}

function isCustomMarketTagLockedAsSpot(itemId) {
  return isCustomDraftStablecoinValueName(getCustomDraft(itemId))
}

function isCustomLeverageLocked(itemId) {
  return isCustomDraftLeverageLocked(getCustomDraft(itemId))
}

function customLeverageText(itemId) {
  const draft = getCustomDraft(itemId)
  return isCustomDraftLeverageLocked(draft) ? '1' : draft.leverageText || ''
}

function customMarketTagText(itemId) {
  const draft = getCustomDraft(itemId)
  return isCustomDraftStablecoinValueName(draft) ? MARKET_TAG_SPOT : normalizeMarketTag(draft.marketTag)
}

function customPredictionMarketMarketTagText(itemId) {
  return customMarketTagText(itemId) === MARKET_TAG_SPOT ? MARKET_TAG_SPOT : MARKET_TAG_PRED
}

function customMarketTagTooltip(itemId, label) {
  if (isCustomMarketTagLockedAsSpot(itemId)) {
    return tGlobal('ui.app.text.position_stats_custom_stablecoin_market_tag_locked_tooltip')
  }
  return tagTooltipText(label, 'marketTag')
}

function updateCustomDraftField(itemId, fieldName, value) {
  const nextValue = ['name', 'remark'].includes(fieldName) ? limitPositionStatsText(value) : value
  const currentDraft = getCustomDraft(itemId)
  const nextDraft = enforceCustomDraftConstraints({
    ...currentDraft,
    [fieldName]: nextValue,
  })
  const marketTagChanged = normalizeMarketTag(currentDraft.marketTag) !== normalizeMarketTag(nextDraft.marketTag)
  customItemDrafts.value = {
    ...customItemDrafts.value,
    [itemId]: nextDraft,
  }
  if ((['assetClass', 'marketTag'].includes(fieldName) || marketTagChanged) && bindingPanelItemId.value === itemId) {
    bindingPanelItemId.value = ''
  }
}

function normalizeAssetClass(value) {
  const normalized = String(value || '').trim().toUpperCase()
  if (normalized === ASSET_CLASS_CRYPTO) return ASSET_CLASS_CRYPTO
  if (normalized === ASSET_CLASS_PREDICTION_MARKET || normalized === 'PREDICTIONMARKET') {
    return ASSET_CLASS_PREDICTION_MARKET
  }
  return ASSET_CLASS_TRADFI
}

function normalizeMarketTag(value) {
  const normalized = String(value || '').trim().toUpperCase()
  if (normalized === MARKET_TAG_PERP) return MARKET_TAG_PERP
  if (normalized === MARKET_TAG_PRED || normalized === 'PM' || normalized === String(MARKET_TAG_PM).toUpperCase()) return MARKET_TAG_PRED
  return MARKET_TAG_SPOT
}

function resolveCustomDraftForBinding(itemId) {
  const draft = getCustomDraft(itemId)
  if (draft && Object.keys(draft).length) return draft
  const displayItem = findDisplayItemById(itemId)
  return getItemRaw(displayItem)
}

function resolveCustomBindingMarketTag(itemId) {
  const draft = resolveCustomDraftForBinding(itemId)
  if (normalizeAssetClass(draft?.assetClass) === ASSET_CLASS_PREDICTION_MARKET) {
    return normalizeMarketTag(draft?.marketTag) === MARKET_TAG_SPOT ? MARKET_TAG_SPOT : MARKET_TAG_PRED
  }
  return normalizeMarketTag(draft?.marketTag)
}

function isPerpLikeBindingMarketType(marketType) {
  const normalized = String(marketType || '').trim().toUpperCase()
  return ['PERP', 'PERPETUAL', 'FUTURES', 'FUTURE', 'SWAP', 'LINEAR', 'INVERSE'].includes(normalized)
}

function matchesCustomBindingMarketTag(itemId, feedItem) {
  const targetTag = resolveCustomBindingMarketTag(itemId)
  const marketType = String(feedItem?.market_type || '').trim().toUpperCase()
  const exchange = String(feedItem?.exchange || '').trim().toLowerCase()
  const isPm = marketType === 'PM' || ['polymarket', 'hyperliquid'].includes(exchange)
  if (targetTag === MARKET_TAG_PRED) return isPm
  if (isPm) return false
  if (targetTag === MARKET_TAG_PERP) return isPerpLikeBindingMarketType(marketType)
  return marketType === MARKET_TAG_SPOT
}

function normalizeDirection(value) {
  const normalized = String(value || '').trim().toUpperCase()
  if (normalized === DIRECTION_SHORT) return DIRECTION_SHORT
  if (normalized === DIRECTION_NO) return DIRECTION_NO
  if (normalized === DIRECTION_YES) return DIRECTION_YES
  return DIRECTION_LONG
}

function formatAssetClassTag(assetClass) {
  if (assetClass === ASSET_CLASS_CRYPTO) return 'Crypto'
  if (assetClass === ASSET_CLASS_PREDICTION_MARKET) return MARKET_TAG_PM_SHORT
  return 'TradFi'
}

function tagTooltipText(label, kind) {
  const text = String(label || '').trim()
  if (!text) return ''
  if (kind === 'assetClass') return translatePositionStatsText('ui.app.text.position_stats_tag_asset_class_param0', { p0: text })
  if (kind === 'marketTag') return translatePositionStatsText('ui.app.text.position_stats_tag_market_type_param0', { p0: text })
  if (kind === 'direction') return translatePositionStatsText('ui.app.text.position_stats_tag_direction_param0', { p0: text })
  if (kind === 'identity') return translatePositionStatsText('ui.app.text.position_stats_tag_identity_param0', { p0: text })
  return text
}

function displayItemTagKinds(displayItem) {
  return ['assetClass', 'marketTag', 'direction', 'identity']
}

function displayItemTagTooltip(displayItem, tag, index) {
  const kinds = displayItemTagKinds(displayItem)
  const kind = kinds[index] || ''
  const text = String(tag || '').trim()
  if (isPredictionMarketTokenIdTag(text)) {
    const key = isHyperliquidPredictionMarketDisplayItem(displayItem)
      ? 'ui.app.text.position_stats_tag_identity_raw_asset_id_param0'
      : 'ui.app.text.position_stats_tag_identity_token_id_param0'
    return translatePositionStatsText(key, { p0: text })
  }
  return tagTooltipText(tag, kind)
}

function isPredictionMarketTokenIdTag(value) {
  const text = String(value || '').trim()
  return text.length > 8 && /^\d+$/.test(text)
}

function isHyperliquidPredictionMarketDisplayItem(displayItem) {
  if (!isPredictionMarketDisplayItem(displayItem)) return false
  return (Array.isArray(displayItem?.components) ? displayItem.components : []).some(
    (component) => String(component?.exchange || '').trim().toLowerCase() === 'hyperliquid',
  )
}

function shortenPredictionMarketIdentity(value) {
  const text = String(value || '').trim()
  if (text.length <= 8) return text
  return `${text.slice(0, 2)}...${text.slice(-2)}`
}

function displayItemTagText(displayItem, tag, index) {
  if (String(tag || '').trim() === MARKET_TAG_PM) return MARKET_TAG_PM_SHORT
  const kinds = displayItemTagKinds(displayItem)
  if (isPredictionMarketTokenIdTag(tag)) {
    return shortenPredictionMarketIdentity(tag)
  }
  return tag
}

async function copyPositionStatsClipboardText(text, successTitleKey, failedTitleKey) {
  const content = String(text || '').trim()
  if (!content) return
  try {
    if (!navigator?.clipboard?.writeText) throw new Error('Clipboard API unavailable')
    await navigator.clipboard.writeText(content)
    addToast({
      title: tGlobal(successTitleKey),
      message: '',
      type: 'success',
      size: 'small',
      force: true,
    })
  } catch {
    addToast({
      title: tGlobal(failedTitleKey),
      message: '',
      type: 'error',
      size: 'small',
      force: true,
    })
  }
}

async function copyPredictionMarketTokenId(tag) {
  const tokenId = String(tag || '').trim()
  if (!isPredictionMarketTokenIdTag(tokenId)) return
  await copyPositionStatsClipboardText(
    tokenId,
    'ui.app.text.position_stats_token_id_copied_title',
    'ui.app.text.position_stats_token_id_copy_failed_title',
  )
}

async function copyPositionStatsSymbolText(value) {
  const symbol = String(value || '').trim()
  if (!symbol || symbol === '--') return
  await copyPositionStatsClipboardText(
    symbol,
    'ui.app.text.position_stats_symbol_copied_title',
    'ui.app.text.position_stats_symbol_copy_failed_title',
  )
}

function isDisplayItemCopyableSymbolTag(displayItem, tag, index) {
  const kinds = displayItemTagKinds(displayItem)
  const text = String(tag || '').trim()
  return kinds[index] === 'identity' && Boolean(text) && text !== '--'
}

function copyDisplayItemSymbolTag(displayItem, tag, index) {
  if (!isDisplayItemCopyableSymbolTag(displayItem, tag, index)) return
  if (isPredictionMarketTokenIdTag(tag)) {
    void copyPredictionMarketTokenId(tag)
    return
  }
  void copyPositionStatsSymbolText(tag)
}

function isPredictionMarketDisplayItem(displayItem) {
  const assetClass = String(displayItem?.assetClass || '')
    .trim()
    .toUpperCase()
    .replace(/[_\s-]/g, '')
  if (assetClass === 'PREDICTIONMARKET') return true
  return Array.isArray(displayItem?.tags) && displayItem.tags.some((tag) => {
    const text = String(tag || '').trim()
    return text === MARKET_TAG_PM || text === MARKET_TAG_PM_SHORT
  })
}

function displayItemNameText(displayItem) {
  const displayName = String(displayItem?.displayName || '').trim()
  if (isPredictionMarketDisplayItem(displayItem)) return displayName
  return formatDisplayPairText(displayName) || displayName
}

function parseCustomNameSymbols(value) {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
    .replace(/[-_/\s]/g, '')
  if (!normalized) return { pairSymbol: '', baseSymbol: '', identityTag: '' }
  if (normalized === 'BFUSD') return { pairSymbol: '', baseSymbol: normalized, identityTag: normalized }
  for (const quote of POSITION_STATS_SYMBOL_QUOTE_SUFFIXES) {
    if (normalized.endsWith(quote) && normalized.length > quote.length) {
      const baseSymbol = normalized.slice(0, -quote.length)
      return {
        pairSymbol: normalized,
        baseSymbol,
        identityTag: baseSymbol,
      }
    }
  }
  return {
    pairSymbol: '',
    baseSymbol: normalized,
    identityTag: normalized,
  }
}

function resolveCustomIdentityTag(item) {
  const draft = item || {}
  return parseCustomNameSymbols(draft.name).identityTag || '--'
}

function cycleDraftValue(itemId, fieldName, options) {
  const draft = getCustomDraft(itemId)
  if (fieldName === 'marketTag' && isCustomDraftStablecoinValueName(draft)) {
    updateCustomDraftField(itemId, fieldName, MARKET_TAG_SPOT)
    return
  }
  const currentValue = String(draft[fieldName] || '')
  const currentIndex = options.indexOf(currentValue)
  updateCustomDraftField(itemId, fieldName, options[(currentIndex + 1 + options.length) % options.length])
}

function cycleCustomAssetClass(itemId) {
  const draft = getCustomDraft(itemId)
  const options = [ASSET_CLASS_CRYPTO, ASSET_CLASS_TRADFI, ASSET_CLASS_PREDICTION_MARKET]
  const current = normalizeAssetClass(draft.assetClass)
  const next = options[(options.indexOf(current) + 1 + options.length) % options.length]
  const patch =
    next === ASSET_CLASS_PREDICTION_MARKET
      ? { assetClass: next, marketTag: MARKET_TAG_PRED, direction: DIRECTION_YES }
      : {
          assetClass: next,
          marketTag: normalizeMarketTag(draft.marketTag) === MARKET_TAG_PRED ? MARKET_TAG_SPOT : normalizeMarketTag(draft.marketTag),
          direction: [DIRECTION_LONG, DIRECTION_SHORT].includes(normalizeDirection(draft.direction))
            ? normalizeDirection(draft.direction)
            : DIRECTION_LONG,
        }
  customItemDrafts.value = {
    ...customItemDrafts.value,
    [itemId]: enforceCustomDraftConstraints({ ...draft, ...patch }),
  }
  if (bindingPanelItemId.value === itemId) bindingPanelItemId.value = ''
}

function cycleCustomPredictionMarketMarketTag(itemId) {
  const draft = getCustomDraft(itemId)
  if (isCustomDraftStablecoinValueName(draft)) {
    updateCustomDraftField(itemId, 'marketTag', MARKET_TAG_SPOT)
    return
  }
  const current = normalizeMarketTag(draft.marketTag)
  const next = current === MARKET_TAG_SPOT ? MARKET_TAG_PRED : MARKET_TAG_SPOT
  customItemDrafts.value = {
    ...customItemDrafts.value,
    [itemId]: enforceCustomDraftConstraints({
      ...draft,
      marketTag: next,
      direction: next === MARKET_TAG_SPOT ? DIRECTION_LONG : normalizeDirection(draft.direction) === DIRECTION_NO ? DIRECTION_NO : DIRECTION_YES,
    }),
  }
  if (bindingPanelItemId.value === itemId) bindingPanelItemId.value = ''
}

function cycleCustomPredictionMarketDirection(itemId) {
  const draft = getCustomDraft(itemId)
  if (normalizeMarketTag(draft.marketTag) === MARKET_TAG_SPOT) {
    updateCustomDraftField(itemId, 'direction', DIRECTION_LONG)
    return
  }
  updateCustomDraftField(
    itemId,
    'direction',
    normalizeDirection(draft.direction) === DIRECTION_NO ? DIRECTION_YES : DIRECTION_NO,
  )
}

function confirmEditCustomItem(itemId) {
  if (editingItemId.value !== itemId || isMapFlag(itemSavingMap, itemId)) return
  setMapFlag(itemSavingMap, itemId, true)
  const draft = enforceCustomDraftConstraints({ ...getCustomDraft(itemId) })
  if (hasCustomPriceBinding(draft)) {
    draft.latestPriceText = ''
  }
  setOptimisticCustomItemPatch(itemId, draft)
  editingItemId.value = ''
  const nextDrafts = { ...customItemDrafts.value }
  delete nextDrafts[itemId]
  customItemDrafts.value = nextDrafts
  if (bindingPanelItemId.value === itemId) bindingPanelItemId.value = ''
  void (async () => {
    try {
      await updateCustomItem(itemId, draft)
      clearOptimisticCustomItemPatch(itemId)
    } catch (error) {
      clearOptimisticCustomItemPatch(itemId)
      showSaveError('ui.app.text.position_stats_item_save_failed_title', error)
    } finally {
      setMapFlag(itemSavingMap, itemId, false)
    }
  })()
}

function cancelEditCustomItem(itemId) {
  editingItemId.value = ''
  const nextDrafts = { ...customItemDrafts.value }
  delete nextDrafts[itemId]
  customItemDrafts.value = nextDrafts
  if (bindingPanelItemId.value === itemId) bindingPanelItemId.value = ''
}

function handleCustomEditEscape(itemId) {
  if (editingItemId.value !== itemId) return
  if (bindingPanelItemId.value === itemId) {
    bindingPanelItemId.value = ''
    return
  }
  cancelEditCustomItem(itemId)
}

async function deleteCustomItem(displayItem) {
  const itemId = String(displayItem?.id || '').trim()
  if (!itemId || isMapFlag(itemSavingMap, itemId)) return
  const itemName = String(displayItem?.name || getItemRaw(displayItem)?.name || itemId).trim() || itemId
  if (
    !confirm(
      tGlobal('ui.app.text.position_stats_delete_custom_item_confirm_param0', {
        p0: itemName,
      }),
    )
  ) {
    return
  }
  setMapFlag(itemSavingMap, itemId, true)
  try {
    await deleteBackendCustomItem(itemId)
    cancelEditCustomItem(itemId)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_item_save_failed_title', error)
  } finally {
    setMapFlag(itemSavingMap, itemId, false)
  }
}

async function addCustomItem(sectionId) {
  const normalizedSectionId = String(sectionId || '').trim()
  if (!normalizedSectionId || isMapFlag(addCustomItemSavingMap, normalizedSectionId)) return
  setMapFlag(addCustomItemSavingMap, normalizedSectionId, true)
  try {
    const summary = await addBackendCustomItem(normalizedSectionId)
    const itemId = summary?.created_item_id || ''
    if (itemId) {
      await nextTick()
      beginEditCustomItem(itemId)
    }
  } catch (error) {
    showSaveError('ui.app.text.position_stats_item_save_failed_title', error)
  } finally {
    setMapFlag(addCustomItemSavingMap, normalizedSectionId, false)
  }
}

function handleCustomItemEnter(itemId, fieldName) {
  const draft = getCustomDraft(itemId)
  const order = hasCustomPriceBinding(draft)
    ? ['name', 'remark', 'avgPriceText', 'quantityText', 'leverageText']
    : ['name', 'remark', 'avgPriceText', 'quantityText', 'leverageText', 'latestPriceText']
  const effectiveOrder = isCustomDraftLeverageLocked(draft) ? order.filter((field) => field !== 'leverageText') : order
  const nextField = effectiveOrder[effectiveOrder.indexOf(fieldName) + 1]
  if (!nextField) {
    void confirmEditCustomItem(itemId)
    return
  }
  focusItemField(itemId, nextField)
}

function escapeDatasetSelector(value) {
  const text = String(value || '')
  if (typeof CSS !== 'undefined' && typeof CSS.escape === 'function') return CSS.escape(text)
  return text.replace(/["\\]/g, '\\$&')
}

function clearDraggingState() {
  draggingItemId.value = ''
  draggingSourceSectionId.value = ''
  dragTargetSectionId.value = ''
  dragOverItemId.value = ''
  dragOverPlacement.value = 'after'
  stopViewportDragAutoScroll()
}

function clearSectionDraggingState() {
  draggingSectionId.value = ''
  sectionDragOverId.value = ''
  sectionDragOverPlacement.value = 'after'
  stopViewportDragAutoScroll()
}

function handleItemDragStart(sectionId, itemId, event) {
  const displayItem = findDisplayItemById(itemId)
  if (!canDragDisplayItem(displayItem)) {
    event?.preventDefault?.()
    return
  }
  if (draggingSectionId.value) clearSectionDraggingState()
  draggingItemId.value = itemId
  draggingSourceSectionId.value = sectionId
  startViewportDragAutoScroll(event)
  if (event?.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.dropEffect = 'move'
    writeDragData(event, POSITION_STATS_DRAG_DATA_ITEM_ID, itemId)
    writeDragData(event, 'text/plain', itemId)
  }
}

function handleSectionDragStart(section, event) {
  const sectionId = String(section?.id || '').trim()
  if (!sectionId || !canMoveSection(section)) return
  if (draggingItemId.value) clearDraggingState()
  draggingSectionId.value = sectionId
  startViewportDragAutoScroll(event)
  if (event?.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.dropEffect = 'move'
    writeDragData(event, POSITION_STATS_DRAG_DATA_SECTION_ID, sectionId)
    writeDragData(event, 'text/plain', sectionId)
  }
}

function readDragData(event, type) {
  try {
    return String(event?.dataTransfer?.getData(type) || '').trim()
  } catch {
    return ''
  }
}

function hasDragDataType(event, type) {
  try {
    const types = event?.dataTransfer?.types
    if (!types) return false
    if (typeof types.includes === 'function') return types.includes(type)
    if (typeof types.contains === 'function') return types.contains(type)
    return Array.from(types).includes(type)
  } catch {
    return false
  }
}

function draggedSectionIdFromEvent(event) {
  if (draggingItemId.value) return ''
  const sectionId = draggingSectionId.value || readDragData(event, POSITION_STATS_DRAG_DATA_SECTION_ID)
  if (sectionId) return sectionId
  return hasDragDataType(event, POSITION_STATS_DRAG_DATA_ITEM_ID) ? '' : readDragData(event, 'text/plain')
}

function draggedItemIdFromEvent(event) {
  if (draggingSectionId.value) return ''
  const itemId = draggingItemId.value || readDragData(event, POSITION_STATS_DRAG_DATA_ITEM_ID)
  if (itemId) return itemId
  return hasDragDataType(event, POSITION_STATS_DRAG_DATA_SECTION_ID) ? '' : readDragData(event, 'text/plain')
}

function canDropItemIntoSection(itemId, targetSection) {
  const draggedItem = findDisplayItemById(itemId)
  if (isCustomDisplayItem(draggedItem)) {
    return isCustomSection(targetSection)
  }
  if (isCustomSection(targetSection)) return false
  const hiddenSmallDrag = isHiddenSmallItem(draggedItem)
  if (hiddenSmallDrag) return isHiddenSmallSection(targetSection)
  return !isHiddenSmallSection(targetSection)
}

function writeDragData(event, type, value) {
  try {
    event?.dataTransfer?.setData(type, value)
  } catch {
    // 某些内嵌浏览器会拒绝自定义 MIME，text/plain 兜底仍可识别。
  }
}

function resolveItemDropTarget(section, clientY, draggedItemId = draggingItemId.value) {
  const itemIds = (section?.itemIds || []).filter((itemId) => itemId !== draggedItemId)
  if (!itemIds.length) return null
  const containerEl = document.querySelector(`[data-position-stats-section-id="${section.id}"]`)
  if (!(containerEl instanceof HTMLElement)) return { targetItemId: itemIds[itemIds.length - 1], placement: 'after' }

  let bestMatch = null
  for (const itemId of itemIds) {
    const itemEl = containerEl.querySelector(`[data-position-stats-item-id="${escapeDatasetSelector(itemId)}"]`)
    if (!(itemEl instanceof HTMLElement)) continue
    const rect = itemEl.getBoundingClientRect()
    const midpoint = rect.top + rect.height / 2
    const placement = clientY < midpoint ? 'before' : 'after'
    const anchorY = placement === 'before' ? rect.top : rect.bottom
    const distance = Math.abs(clientY - anchorY)
    if (!bestMatch || distance < bestMatch.distance) bestMatch = { targetItemId: itemId, placement, distance }
  }
  return bestMatch
}

function resolveSectionDropTarget(clientY, draggedSectionId = draggingSectionId.value) {
  const sectionIds = displaySections.value
    .filter((section) => canMoveSection(section))
    .map((section) => String(section?.id || '').trim())
    .filter((sectionId) => sectionId && sectionId !== draggedSectionId)
  if (!sectionIds.length) return null

  let bestMatch = null
  for (const sectionId of sectionIds) {
    const sectionEl = document.querySelector(`[data-position-stats-section-id="${escapeDatasetSelector(sectionId)}"]`)
    if (!(sectionEl instanceof HTMLElement)) continue
    const rect = sectionEl.getBoundingClientRect()
    const midpoint = rect.top + rect.height / 2
    const placement = clientY < midpoint ? 'before' : 'after'
    const anchorY = placement === 'before' ? rect.top : rect.bottom
    const distance = Math.abs(clientY - anchorY)
    if (!bestMatch || distance < bestMatch.distance) {
      bestMatch = { targetSectionId: sectionId, placement, distance }
    }
  }
  return bestMatch
}

function handleSectionsDragOver(event) {
  const sectionId = draggedSectionIdFromEvent(event)
  if (!sectionId) return
  updateViewportDragAutoScroll(event)
  event.preventDefault()
  const match = resolveSectionDropTarget(event.clientY, sectionId)
  sectionDragOverId.value = match?.targetSectionId || ''
  sectionDragOverPlacement.value = match?.placement || 'after'
  if (event?.dataTransfer) event.dataTransfer.dropEffect = 'move'
}

async function handleSectionsDrop(event, presetMatch = null) {
  const sectionId = draggedSectionIdFromEvent(event)
  if (!sectionId) return
  event.preventDefault()
  event.stopPropagation?.()
  const match = presetMatch || resolveSectionDropTarget(event.clientY, sectionId)
  applyOptimisticSectionMove(sectionId, match?.targetSectionId || '', match?.placement || 'after')
  const expectedOrder = sectionOrderSnapshot(displaySections.value)
  pendingSectionOrderConfirmation.value = expectedOrder
  try {
    const summary = await moveSection(sectionId, {
      targetSectionId: match?.targetSectionId || '',
      placement: match?.placement || 'after',
    })
    if (sectionOrderMatches(summary, expectedOrder)) clearOptimisticSectionMove()
  } catch (error) {
    clearOptimisticSectionMove()
    showSaveError('ui.app.text.position_stats_section_save_failed_title', error)
  } finally {
    clearSectionDraggingState()
  }
}

function handleSectionDragOver(section, event) {
  const sectionDragId = draggedSectionIdFromEvent(event)
  if (sectionDragId) {
    updateViewportDragAutoScroll(event)
    event.preventDefault()
    event.stopPropagation?.()
    const sectionId = String(section?.id || '').trim()
    if (sectionId && sectionId !== sectionDragId && canMoveSection(section)) {
      const rect = event.currentTarget?.getBoundingClientRect?.()
      sectionDragOverId.value = sectionId
      sectionDragOverPlacement.value = rect && event.clientY < rect.top + rect.height / 2 ? 'before' : 'after'
    }
    if (event?.dataTransfer) event.dataTransfer.dropEffect = 'move'
    return
  }
  const itemId = draggedItemIdFromEvent(event)
  if (!itemId) return
  if (!canDropItemIntoSection(itemId, section)) return
  updateViewportDragAutoScroll(event)
  event.preventDefault()
  dragTargetSectionId.value = section.id
  const match = resolveItemDropTarget(section, event.clientY, itemId)
  dragOverItemId.value = match?.targetItemId || ''
  dragOverPlacement.value = match?.placement || 'after'
  if (event?.dataTransfer) event.dataTransfer.dropEffect = 'move'
}

async function handleSectionDrop(targetSection, event) {
  const sectionDragId = draggedSectionIdFromEvent(event)
  if (sectionDragId) {
    const sectionId = String(targetSection?.id || '').trim()
    const rect = event.currentTarget?.getBoundingClientRect?.()
    const placement = rect && event.clientY < rect.top + rect.height / 2 ? 'before' : 'after'
    await handleSectionsDrop(
      event,
      sectionId && sectionId !== sectionDragId && canMoveSection(targetSection)
        ? { targetSectionId: sectionId, placement }
        : null,
    )
    return
  }
  const itemId = draggedItemIdFromEvent(event)
  if (!itemId) return
  if (!canDropItemIntoSection(itemId, targetSection)) return
  event.preventDefault()
  event.stopPropagation?.()
  const match = resolveItemDropTarget(targetSection, event.clientY, itemId)
  applyOptimisticItemMove(itemId, targetSection.id, match?.targetItemId || '', match?.placement || 'after')
  const expectedOrder = itemOrderSnapshot(displaySections.value)
  pendingItemOrderConfirmation.value = expectedOrder
  try {
    const summary = await moveItem(itemId, {
      sectionId: targetSection.id,
      targetItemId: match?.targetItemId || '',
      placement: match?.placement || 'after',
    })
    if (itemOrderMatches(summary, expectedOrder)) clearOptimisticItemMove()
  } catch (error) {
    clearOptimisticItemMove()
    showSaveError('ui.app.text.position_stats_item_save_failed_title', error)
  } finally {
    clearDraggingState()
  }
}

async function toggleSectionCollapsed(section) {
  const sectionId = String(section?.id || '').trim()
  if (!sectionId || !canCollapseSection(section) || isMapFlag(sectionSavingMap, sectionId)) return
  const previousCollapsed = isSectionCollapsed(section)
  const nextCollapsed = !previousCollapsed
  if (isHiddenSmallSection(section) || isCustomSection(section)) {
    setSectionCollapsedOverride(sectionId, nextCollapsed)
    return
  }
  clearSectionCollapseConfirmTimer(sectionId)
  setSectionCollapsedOverride(sectionId, nextCollapsed)
  const confirmTimer = setTimeout(() => {
    clearSectionCollapsedOverride(sectionId)
    sectionCollapseConfirmTimers.delete(sectionId)
  }, POSITION_STATS_SECTION_COLLAPSE_CONFIRM_TIMEOUT_MS)
  sectionCollapseConfirmTimers.set(sectionId, confirmTimer)
  setMapFlag(sectionSavingMap, sectionId, true)
  try {
    await updateSectionCollapsed(sectionId, nextCollapsed)
    clearSectionCollapseConfirmTimer(sectionId)
    clearSectionCollapsedOverride(sectionId)
  } catch (error) {
    clearSectionCollapseConfirmTimer(sectionId)
    clearSectionCollapsedOverride(sectionId)
    showSaveError('ui.app.text.position_stats_section_save_failed_title', error)
  } finally {
    setMapFlag(sectionSavingMap, sectionId, false)
  }
}

function isOpenOrderContributionRow(row) {
  const marketType = String(row?.marketTypeLabel || '').trim().toUpperCase()
  return Boolean(row?.isOpenOrderQuote) || marketType === MARKET_TAG_SPOT_OPEN_ORDERS
}

function sortRuntimeContributionRows(rows) {
  return rows
    .map((row, index) => ({
      row,
      index,
      isOpenOrder: isOpenOrderContributionRow(row),
    }))
    .sort((left, right) => Number(right.isOpenOrder) - Number(left.isOpenOrder) || left.index - right.index)
    .map((entry) => entry.row)
}

function getDisplayRuntimeContributionRows(displayItem) {
  const rows = Array.isArray(displayItem?.runtimeContributionRows) ? displayItem.runtimeContributionRows : []
  return sortRuntimeContributionRows(rows)
}

function getDisplayOpenOrderContributionRows(displayItem) {
  return getDisplayRuntimeContributionRows(displayItem).filter((row) => isOpenOrderContributionRow(row))
}

function getDisplayPositionContributionRows(displayItem) {
  return getDisplayRuntimeContributionRows(displayItem).filter((row) => !isOpenOrderContributionRow(row))
}

function getDisplayCustomContributionRows(displayItem) {
  return Array.isArray(displayItem?.customContributionRows) ? displayItem.customContributionRows : []
}

function hasDisplayOpenOrderContributionRows(displayItem) {
  return getDisplayOpenOrderContributionRows(displayItem).length > 0
}

function hasDisplayPositionContributionRows(displayItem) {
  return getDisplayPositionContributionRows(displayItem).length > 0
}

function hasDisplayCustomContributionRows(displayItem) {
  return getDisplayCustomContributionRows(displayItem).length > 0
}

function contributionItemCount(displayItem) {
  const runtimeCount = getDisplayRuntimeContributionRows(displayItem).length
  const customCount = getDisplayCustomContributionRows(displayItem).length
  const total = runtimeCount + customCount
  return total > 0 ? total : 1
}

function parseDisplayMetricNumber(value) {
  const text = String(value || '').replace(/,/g, '').replace(/\s/g, '').replace(/[Ux]$/i, '')
  if (!text || text === '--') return null
  const numeric = Number.parseFloat(text)
  return Number.isFinite(numeric) ? numeric : null
}

function contributionHoldingCategory(row) {
  const assetClass = String(row?.assetClassLabel || '').trim()
  return holdingCategory({
    isOpenOrder: isOpenOrderContributionRow(row),
    isPrediction: [MARKET_TAG_PM, MARKET_TAG_PM_SHORT, ASSET_CLASS_PREDICTION_MARKET].includes(assetClass),
    isBalance: Boolean(row?.isPositionBalance),
    isEarn: Boolean(row?.isEarnPosition),
    isLocked: row?.earnNature === 'LOCKED',
    isSpot: isSpotContributionRow(row),
    isStable: valueUnitSymbolsForCurrentScope().has(row?.baseSymbol || contributionBaseSymbol(row)),
    direction: String(row?.direction || '').trim().toUpperCase(),
  })
}

function rowStripeInfo(row, fallbackIndex = 0) {
  const category = contributionHoldingCategory(row)
  return {
    order: HOLDING_CATEGORY_ORDER[category],
    stripeClass: holdingCategoryClass(category),
    exposure: Math.abs(parseDisplayMetricNumber(row?.exposureText) ?? 0),
    fallbackIndex,
  }
}

function displayItemStripeSegments(displayItem) {
  const rows = [
    ...getDisplayRuntimeContributionRows(displayItem),
    ...getDisplayCustomContributionRows(displayItem),
  ]
  if (!rows.length) {
    return [{
      stripeClass: holdingCategoryClass(contributionHoldingCategory({
        assetClassLabel: displayItem?.assetClass,
        marketTypeLabel: displayItem?.marketTag,
        baseSymbol: displayItemBaseSymbol(displayItem),
        direction: displayItem?.direction,
      })),
      percent: 100,
    }]
  }
  const infos = rows.map((row, index) => rowStripeInfo(row, index))
  const weightedInfos = infos.filter((info) => info.exposure > 0)
  const sourceInfos = weightedInfos.length ? weightedInfos : infos
  if (!sourceInfos.length) return []
  const total = sourceInfos.reduce((sum, info) => sum + (weightedInfos.length ? info.exposure : 1), 0)
  if (total <= 0) return []
  return [...sourceInfos]
    .sort((left, right) => left.order - right.order || left.fallbackIndex - right.fallbackIndex)
    .map((info) => ({
      stripeClass: info.stripeClass,
      percent: ((weightedInfos.length ? info.exposure : 1) / total) * 100,
    }))
}

function displayItemStripeSegmentStyle(segment) {
  const percent = Number(segment?.percent)
  return {
    flexBasis: `${Number.isFinite(percent) && percent > 0 ? percent : 0}%`,
  }
}

function sectionAggregateItemCount(section) {
  return getSectionDisplayItems(section).length
}

function sectionContributionItemCount(section) {
  return getSectionDisplayItems(section).reduce(
    (sum, displayItem) => sum + contributionItemCount(displayItem),
    0,
  )
}

function splitMetricTextParts(value, { unitSuffix = '', colorMode = 'value' } = {}) {
  const text = String(value || '').trim()
  if (!text || text === '--') {
    return {
      prefix: '',
      numeric: '--',
      suffix: '',
      tone: 'neutral',
      colorMode,
    }
  }

  let working = text
  let suffix = ''
  if (unitSuffix && working.endsWith(unitSuffix)) {
    suffix = unitSuffix
    working = working.slice(0, -unitSuffix.length).trimEnd()
  }

  let prefix = ''
  let numeric = working
  const firstChar = working.charAt(0)
  if (firstChar === '+' || firstChar === '-') {
    prefix = firstChar
    numeric = working.slice(1)
  }

  const tone = prefix === '+' ? 'positive' : prefix === '-' ? 'negative' : 'neutral'
  return {
    prefix,
    numeric,
    suffix,
    tone,
    colorMode,
  }
}

function metricChipParts(metricItem) {
  const key = String(metricItem?.key || '').trim()
  const value = String(metricItem?.value || '').trim()
  if (key === 'exposure') return splitMetricTextParts(value, { unitSuffix: ' U', colorMode: 'sign' })
  if (key === 'quantity') return splitMetricTextParts(value, { colorMode: 'sign' })
  if (key === 'pnl') return splitMetricTextParts(value, { unitSuffix: ' U', colorMode: 'value' })
  return null
}

function breakdownCellParts(value, type) {
  if (type === 'exposure') return splitMetricTextParts(value, { unitSuffix: ' U', colorMode: 'sign' })
  if (type === 'quantity') return splitMetricTextParts(value, { colorMode: 'sign' })
  if (type === 'pnl') return splitMetricTextParts(value, { unitSuffix: ' U', colorMode: 'value' })
  if (type === 'margin') return splitMetricTextParts(value, { unitSuffix: ' U', colorMode: 'neutral' })
  return splitMetricTextParts(value, { colorMode: 'neutral' })
}

function breakdownRowIndex(index, offset = 0) {
  return String(Number(index) + Number(offset) + 1)
}

function breakdownMarketTypeLabel(row) {
  const category = contributionHoldingCategory(row)
  const labelCategory = ['LONG', 'SHORT', 'YES', 'NO'].includes(category) ? 'perp' : category.toLowerCase()
  return tGlobal(`ui.app.text.position_stats_holding_category_${labelCategory}`)
}

function breakdownMarketTypeTooltip(row) {
  const tooltipKey = String(row?.marketTypeTooltipKey || '').trim()
  if (tooltipKey) {
    return translatePositionStatsText(tooltipKey, row?.marketTypeTooltipParams || {})
  }
  return String(row?.marketTypeTooltip || '').trim()
}

function breakdownSymbolLabel(row) {
  return formatDisplayPairText(String(row?.symbolLabel || '').trim()) || String(row?.symbolLabel || '--').trim() || '--'
}

function breakdownSymbolCopyText(row) {
  const symbol = breakdownSymbolLabel(row)
  return symbol && symbol !== '--' ? symbol : ''
}

function copyBreakdownSymbol(row) {
  const symbol = breakdownSymbolCopyText(row)
  if (!symbol) return
  void copyPositionStatsSymbolText(symbol)
}

function breakdownAssetClassLabel(row) {
  const label = String(row?.assetClassLabel || '--').trim()
  return label === MARKET_TAG_PM ? MARKET_TAG_PM_SHORT : label || '--'
}

function formatDisplayPairText(value) {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
    .replace(/[-_/\s]/g, '')
  if (!normalized) return ''
  if (normalized === 'BFUSD') return normalized
  for (const quote of POSITION_STATS_SYMBOL_QUOTE_SUFFIXES) {
    if (normalized.endsWith(quote) && normalized.length > quote.length) {
      return `${normalized.slice(0, -quote.length)}-${quote}`
    }
  }
  return normalized
}

function breakdownSourceLabel(row) {
  const sourceLabelKey = String(row?.sourceLabelKey || '').trim()
  if (sourceLabelKey) return translatePositionStatsText(sourceLabelKey)
  return String(row?.sourceLabel || '--').trim() || '--'
}

function breakdownExchangeLabel(row) {
  const exchangeLabelKey = String(row?.exchangeLabelKey || '').trim()
  if (exchangeLabelKey) return translatePositionStatsText(exchangeLabelKey)
  return String(row?.exchangeLabel || '--').trim() || '--'
}

function displayItemSourceLabel(displayItem) {
  const sourceLabelKey = String(displayItem?.sourceLabelKey || '').trim()
  if (sourceLabelKey) return translatePositionStatsText(sourceLabelKey)
  return String(displayItem?.sourceLabel || '--').trim() || '--'
}

function displayItemBaseSymbol(displayItem) {
  return String(displayItem?.baseSymbol || '')
    .trim()
    .toUpperCase()
}

function contributionRowsForDisplayItem(displayItem) {
  return [
    ...getDisplayRuntimeContributionRows(displayItem),
    ...getDisplayCustomContributionRows(displayItem),
  ]
}

function isSpotContributionRow(row) {
  return String(row?.marketTypeLabel || '')
    .trim()
    .toUpperCase()
    .startsWith('SPOT')
}

function valueUnitSymbolsForCurrentScope() {
  const stablecoinSymbols =
    STABLECOIN_VALUE_SCOPE_SYMBOLS[positionStatsStablecoinValueScopeSelectValue.value] ||
    STABLECOIN_VALUE_SCOPE_SYMBOLS[STABLECOIN_VALUE_SCOPE_USDC]
  return stablecoinSymbols
}

function contributionBaseSymbol(row) {
  const normalized = String(row?.symbolLabel || row?.symbol || row?.baseSymbol || '')
    .trim()
    .toUpperCase()
    .replace(/[-_/\s]/g, '')
  if (!normalized) return ''
  const valueUnitSymbols = valueUnitSymbolsForCurrentScope()
  if (normalized === 'BFUSD' || valueUnitSymbols.has(normalized)) return normalized
  for (const quote of POSITION_STATS_SYMBOL_QUOTE_SUFFIXES) {
    if (normalized.endsWith(quote) && normalized.length > quote.length) {
      return normalized.slice(0, -quote.length)
    }
  }
  return normalized
}

function isValueUnitContributionRow(row) {
  return isSpotContributionRow(row) && valueUnitSymbolsForCurrentScope().has(contributionBaseSymbol(row))
}

function isStablecoinValueDisplayItem(displayItem) {
  const stablecoinSymbols = valueUnitSymbolsForCurrentScope()
  const itemMarketTag = String(displayItem?.marketTag || '').trim().toUpperCase()
  const rows = contributionRowsForDisplayItem(displayItem)
  if (rows.length > 0) return rows.every(isValueUnitContributionRow)
  if (!stablecoinSymbols.has(displayItemBaseSymbol(displayItem))) return false
  return itemMarketTag === MARKET_TAG_SPOT
}

function exposureMetricLabelKey(displayItem) {
  return isStablecoinValueDisplayItem(displayItem)
    ? 'ui.app.text.position_stats_metric_value'
    : 'ui.app.text.position_stats_metric_exposure'
}

function breakdownExposureHeaderKey(displayItem) {
  return isStablecoinValueDisplayItem(displayItem)
    ? 'ui.app.text.position_stats_breakdown_contribution_value'
    : 'ui.app.text.position_stats_breakdown_value'
}

function persistPositionDataTarget(target) {
  if (typeof localStorage === 'undefined') return
  try {
    if (!target) {
      localStorage.removeItem(POSITION_DATA_TARGET_STORAGE_KEY)
      return
    }
    localStorage.setItem(POSITION_DATA_TARGET_STORAGE_KEY, JSON.stringify(target))
  } catch {
    // ignore storage failures
  }
}

function persistOrderDataTarget(target) {
  if (typeof localStorage === 'undefined') return
  try {
    if (!target) {
      localStorage.removeItem(ORDER_DATA_TARGET_STORAGE_KEY)
      return
    }
    localStorage.setItem(ORDER_DATA_TARGET_STORAGE_KEY, JSON.stringify(target))
  } catch {
    // ignore storage failures
  }
}

function openPositionDataSettings(row) {
  const focusKey = String(row?.focusKey || '').trim()
  if (!focusKey) return
  persistPositionDataTarget({
    focusKey,
  })
  localStorage.setItem('trade_current_view', 'USER')
  selectNav('settings')
  window.dispatchEvent(
    new CustomEvent(SETTINGS_SECTION_SWITCH_EVENT, {
      detail: { sectionId: SETTINGS_SECTION_ID_POSITION_DATA },
    }),
  )
}

function openOrderDataSettings(row) {
  const focusKey = String(row?.focusKey || '').trim()
  persistOrderDataTarget(focusKey ? { focusKey } : null)
  localStorage.setItem('trade_current_view', 'USER')
  selectNav('settings')
  window.dispatchEvent(
    new CustomEvent(SETTINGS_SECTION_SWITCH_EVENT, {
      detail: { sectionId: SETTINGS_SECTION_ID_ORDER_DATA },
    }),
  )
}

function openRuntimeSourceSettings(row) {
  if (isOpenOrderContributionRow(row)) {
    openOrderDataSettings(row)
    return
  }
  openPositionDataSettings(row)
}

function runtimeSourceJumpTooltip(row) {
  return tGlobal(
    isOpenOrderContributionRow(row)
      ? 'ui.app.text.position_stats_breakdown_order_runtime_jump_tooltip'
      : 'ui.app.text.position_stats_breakdown_runtime_jump_tooltip',
  )
}

function openPositionStatsSettingsSection(sectionId) {
  const normalized = String(sectionId || '').trim()
  if (
    ![
      SETTINGS_SECTION_ID_POSITION_DATA,
      SETTINGS_SECTION_ID_ORDER_DATA,
      SETTINGS_SECTION_ID_SUBSCRIPTION_DATA,
    ].includes(normalized)
  ) {
    return
  }
  if (normalized === SETTINGS_SECTION_ID_POSITION_DATA) {
    persistPositionDataTarget(null)
  }
  localStorage.setItem('trade_current_view', 'USER')
  selectNav('settings')
  window.dispatchEvent(
    new CustomEvent(SETTINGS_SECTION_SWITCH_EVENT, {
      detail: { sectionId: normalized },
    }),
  )
}

async function jumpToCustomContributionItem(itemId) {
  const normalized = String(itemId || '').trim()
  if (!normalized) return
  const targetItem = findDisplayItemById(normalized)
  if (!targetItem) return
  highlightedItemId.value = normalized
  const section = displaySections.value.find((entry) =>
    Array.isArray(entry?.items) && entry.items.some((item) => item?.id === normalized),
  )
  if (section && isSectionCollapsed(section)) {
    setSectionCollapsedOverride(section.id, false)
    await nextTick()
  }
  const targetEl = document.querySelector(`[data-position-stats-item-id="${escapeDatasetSelector(normalized)}"]`)
  if (targetEl instanceof HTMLElement) targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function formatTwoDigits(value) {
  return String(Number(value) || 0).padStart(2, '0')
}

function getUpdatedAtParts(displayItem) {
  const parts = getDateTimePartsInAppTimeZone(displayItem?.updatedAt)
  if (!parts) return null
  return {
    timeText: `${formatTwoDigits(parts.hour)}:${formatTwoDigits(parts.minute)}:${formatTwoDigits(parts.second)}`,
  }
}

function hasUpdatedAt(displayItem) {
  return Boolean(getUpdatedAtParts(displayItem))
}

function updatedAtTimeText(displayItem) {
  return getUpdatedAtParts(displayItem)?.timeText || ''
}

function freshnessTooltip(freshness) {
  const normalized = String(freshness || 'A').toUpperCase()
  return tGlobal(`ui.app.text.position_stats_freshness_${normalized.toLowerCase()}_tooltip`)
}

function resolveCustomTooltip(displayItem) {
  const itemId = String(displayItem?.id || '').trim()
  const editing = editingItemId.value === itemId
  if (editing && hasCustomPriceBinding(getCustomDraft(itemId))) {
    return tGlobal('ui.app.text.position_stats_custom_binding_unbind_tooltip')
  }
  return customFreshnessTooltip(displayItem)
}

function clearPositionStatsTooltipHideTimer() {
  if (!positionStatsTooltipHideTimer) return
  clearTimeout(positionStatsTooltipHideTimer)
  positionStatsTooltipHideTimer = null
}

function closePositionStatsTooltip() {
  clearPositionStatsTooltipHideTimer()
  positionStatsTooltip.value = {
    ...positionStatsTooltip.value,
    visible: false,
    text: '',
  }
}

function hidePositionStatsTooltip() {
  positionStatsTooltipTargetHovered = false
  clearPositionStatsTooltipHideTimer()
  positionStatsTooltipHideTimer = setTimeout(() => {
    positionStatsTooltipHideTimer = null
    if (positionStatsTooltipTargetHovered || positionStatsTooltipHovered) return
    closePositionStatsTooltip()
  }, POSITION_STATS_CUSTOM_TOOLTIP_HIDE_DELAY_MS)
}

function showPositionStatsTooltip(event) {
  const target = event?.target
  const tooltipEl =
    target instanceof Element ? target.closest('[data-position-stats-tooltip]') : null
  const text = tooltipEl?.getAttribute('data-position-stats-tooltip') || ''
  if (typeof window === 'undefined') return
  if (!tooltipEl || !text.trim()) {
    positionStatsTooltipTargetHovered = false
    hidePositionStatsTooltip()
    return
  }
  positionStatsTooltipTargetHovered = true
  clearPositionStatsTooltipHideTimer()
  const rect = tooltipEl.getBoundingClientRect()
  const padding = 10
  const tooltipWidth = Math.min(320, Math.max(168, text.length * 6.5))
  const left = Math.min(
    Math.max(rect.left + rect.width / 2 - tooltipWidth / 2, padding),
    Math.max(padding, window.innerWidth - tooltipWidth - padding),
  )
  positionStatsTooltip.value = {
    visible: true,
    text,
    left,
    top: Math.max(padding, rect.top - 8),
  }
}

function movePositionStatsTooltip(event) {
  if (!positionStatsTooltip.value.visible) return
  showPositionStatsTooltip(event)
}

function handlePositionStatsTooltipEnter() {
  positionStatsTooltipHovered = true
  clearPositionStatsTooltipHideTimer()
}

function handlePositionStatsTooltipLeave() {
  positionStatsTooltipHovered = false
  hidePositionStatsTooltip()
}

function hasCustomPriceBinding(source) {
  return Boolean(source?.hasPriceBinding || source?.priceBinding?.enabled)
}

function customBindingFreshness(source) {
  if (!hasCustomPriceBinding(source)) return 'D'
  const normalized = String(source?.bindingFreshness || source?.freshness || source?.priceBinding?.freshness || 'A').toUpperCase()
  return ['A', 'B', 'C'].includes(normalized) ? normalized : 'A'
}

function customFreshnessTooltip(displayItem) {
  if (!hasCustomPriceBinding(displayItem)) {
    return tGlobal('ui.app.text.position_stats_custom_binding_empty_tooltip')
  }
  return tGlobal(
    `ui.app.text.position_stats_custom_binding_${customBindingFreshness(displayItem).toLowerCase()}_tooltip`,
  )
}

function normalizeBindingFeedItem(item) {
  const marketType = String(item?.market_type || '').trim().toUpperCase()
  const exchange = String(item?.exchange || item?.provider_id || '').trim().toLowerCase()
  const isPm = ['polymarket', 'hyperliquid'].includes(exchange) || marketType === 'PM'
  const symbol = String(item?.display_symbol || item?.symbol || '').trim() || '--'
  const account = String(item?.account_name || item?.account_id || '').trim()
  const priceType = String(item?.price_type || 'LAST').trim().toUpperCase()
  const refCount = Number(item?.ref_count || (Array.isArray(item?.references) ? item.references.length : 0) || 0)
  return {
    ...item,
    feed_id: String(
      item?.feed_id ||
        (isPm
          ? `pm-${exchange || 'polymarket'}-${item?.raw_asset_id || item?.rawAssetId || item?.token_id || item?.symbol || symbol}`
          : `${exchange}-${marketType}-${symbol}-${priceType}`),
    ).trim(),
    exchange: exchange || (isPm ? 'polymarket' : ''),
    market_type: isPm ? 'PM' : marketType,
    symbol: item?.symbol || symbol,
    display_symbol: symbol,
    account_name: account,
    account_id: item?.account_id || account,
    price_type: priceType,
    token_id: item?.token_id || item?.raw_asset_id || item?.rawAssetId || item?.symbol || '',
    raw_asset_id: item?.raw_asset_id || item?.rawAssetId || '',
    ref_count: refCount,
    event_identifier: item?.event_identifier || item?.market_identifier || item?.symbol || '',
    market_identifier: item?.market_identifier || '',
    market_group_label: item?.market_group_label || item?.marketGroupLabel || '',
    market_option_label: item?.market_option_label || item?.marketOptionLabel || '',
    outcome: item?.outcome || '',
    outcome_label_display: item?.outcome_label_display || '',
    outcome_label_raw: item?.outcome_label_raw || '',
    price_env: item?.price_env || 'LIVE',
  }
}

function bindingFeedItems(itemId) {
  return Array.isArray(bindingPanelItemsMap.value?.[itemId])
    ? bindingPanelItemsMap.value[itemId]
    : []
}

function isBindingPanelOpen(itemId) {
  return bindingPanelItemId.value === itemId
}

function formatBindingFeedTitle(item) {
  return String(item?.display_symbol || item?.symbol || '').trim() || '--'
}

function formatBindingFeedMeta(item) {
  const parts = [
    String(item?.exchange || '').trim().toUpperCase(),
    String(item?.market_type || '').trim().toUpperCase(),
    String(item?.price_type || 'LAST').trim().toUpperCase(),
    String(item?.account_name || item?.account_id || '').trim(),
  ].filter(Boolean)
  return parts.join(' · ')
}

function buildExistingSubscriptionPayload(item) {
  return {
    feedId: item?.feed_id,
    feed_id: item?.feed_id,
    exchange: item?.exchange,
    account: item?.account_name || item?.account_id,
    accountName: item?.account_name || item?.account_id,
    account_name: item?.account_name || item?.account_id,
    accountId: item?.account_id || item?.account_name,
    account_id: item?.account_id || item?.account_name,
    marketType: item?.market_type,
    market_type: item?.market_type,
    symbol: item?.symbol,
    displaySymbol: item?.display_symbol,
    display_symbol: item?.display_symbol,
    priceType: item?.price_type,
    price_type: item?.price_type,
    priceEnv: item?.price_env,
    price_env: item?.price_env,
    tokenId: item?.token_id || item?.raw_asset_id || item?.rawAssetId || item?.symbol,
    token_id: item?.token_id || item?.raw_asset_id || item?.rawAssetId || item?.symbol,
    rawAssetId: item?.raw_asset_id || item?.rawAssetId,
    raw_asset_id: item?.raw_asset_id || item?.rawAssetId,
    eventIdentifier: item?.event_identifier || item?.symbol,
    event_identifier: item?.event_identifier || item?.symbol,
    marketIdentifier: item?.market_identifier,
    market_identifier: item?.market_identifier,
    marketGroupLabel: item?.market_group_label || item?.marketGroupLabel,
    market_group_label: item?.market_group_label || item?.marketGroupLabel,
    marketOptionLabel: item?.market_option_label || item?.marketOptionLabel,
    market_option_label: item?.market_option_label || item?.marketOptionLabel,
    outcomeSide: item?.outcome,
    outcome_side: item?.outcome,
    outcomeLabelDisplay: item?.outcome_label_display,
    outcome_label_display: item?.outcome_label_display,
    outcomeLabelRaw: item?.outcome_label_raw,
    outcome_label_raw: item?.outcome_label_raw,
    currentPrice: item?.current_price,
    current_price: item?.current_price,
    currentValue: item?.current_value,
    current_value: item?.current_value,
    price: item?.price,
    lastPrice: item?.last_price,
    last_price: item?.last_price,
    bestBid: item?.best_bid,
    best_bid: item?.best_bid,
    bestAsk: item?.best_ask,
    best_ask: item?.best_ask,
    midpoint: item?.midpoint,
    lastTradePrice: item?.last_trade_price,
    last_trade_price: item?.last_trade_price,
    updatedAt: item?.updated_at,
    updated_at: item?.updated_at,
  }
}

async function loadCustomBindingOptions(itemId) {
  const normalizedId = String(itemId || '').trim()
  if (!normalizedId || isMapFlag(bindingPanelLoadingMap, normalizedId)) return
  if (typeof document !== 'undefined' && document.activeElement instanceof HTMLElement) {
    document.activeElement.blur()
  }
  bindingPanelItemId.value = normalizedId
  setMapFlag(bindingPanelLoadingMap, normalizedId, true)
  setMapValue(bindingPanelErrorMap, normalizedId, '')
  try {
    const [runtimeRes, pmRuntimeRes] = await Promise.all([
      api.get('/subscriptions/runtime').catch((error) => {
        throw error
      }),
      api.get('/pm/subscriptions/runtime').catch(() => ({ data: { items: [] } })),
    ])
    const normalItems = Array.isArray(runtimeRes?.data?.items) ? runtimeRes.data.items : []
    const pmItems = Array.isArray(pmRuntimeRes?.data?.items) ? pmRuntimeRes.data.items : []
    const merged = [...normalItems, ...pmItems]
      .map(normalizeBindingFeedItem)
      .filter((item) => item.feed_id)
      .filter((item) => matchesCustomBindingMarketTag(normalizedId, item))
    setMapValue(bindingPanelItemsMap, normalizedId, merged)
  } catch (error) {
    setMapValue(bindingPanelItemsMap, normalizedId, [])
    setMapValue(bindingPanelErrorMap, normalizedId, errorMessage(error))
  } finally {
    setMapFlag(bindingPanelLoadingMap, normalizedId, false)
  }
}

async function selectCustomBindingOption(itemId, item) {
  const normalizedId = String(itemId || '').trim()
  const feedId = String(item?.feed_id || '').trim()
  if (!normalizedId || !feedId || bindingPanelSavingFeedIdMap.value?.[normalizedId]) return
  setMapValue(bindingPanelSavingFeedIdMap, normalizedId, feedId)
  setMapValue(bindingPanelErrorMap, normalizedId, '')
  try {
    await bindCustomItemExistingSubscription(normalizedId, buildExistingSubscriptionPayload(item))
    beginEditCustomItem(normalizedId)
    bindingPanelItemId.value = ''
  } catch (error) {
    setMapValue(bindingPanelErrorMap, normalizedId, errorMessage(error))
  } finally {
    deleteMapValue(bindingPanelSavingFeedIdMap, normalizedId)
  }
}

function goCreateAlertSubscriptionFromBinding() {
  localStorage.setItem('trade_current_view', 'STRATEGY')
  localStorage.setItem('trade_strategy_tab', 'alert')
  selectNav('trading-panel')
  window.dispatchEvent(new CustomEvent(POSITION_STATS_CREATE_ALERT_SUBSCRIPTION_EVENT))
}

function nextFreshness(freshness) {
  const order = ['A', 'B', 'C', 'D']
  const current = String(freshness || 'A').toUpperCase()
  return order[(Math.max(0, order.indexOf(current)) + 1) % order.length]
}

function nextCustomBindingFreshness(freshness) {
  const order = ['A', 'B', 'C']
  const current = String(freshness || 'A').toUpperCase()
  return order[(Math.max(0, order.indexOf(current)) + 1) % order.length]
}

async function cycleFreshness(displayItem) {
  const itemId = String(displayItem?.id || '').trim()
  if (!itemId || isMapFlag(freshnessSavingMap, itemId)) return
  setMapFlag(freshnessSavingMap, itemId, true)
  try {
    await updateItemFreshness(itemId, nextFreshness(displayItem.freshness))
  } catch (error) {
    showSaveError('ui.app.text.position_stats_item_save_failed_title', error)
  } finally {
    setMapFlag(freshnessSavingMap, itemId, false)
  }
}

async function openCustomBindingSelection(displayItem) {
  const itemId = String(displayItem?.id || '').trim()
  if (!itemId) return
  if (bindingPanelItemId.value === itemId) {
    bindingPanelItemId.value = ''
    return
  }
  await loadCustomBindingOptions(itemId)
}

async function enterCustomEditAndOpenBindingSelection(displayItem) {
  const itemId = String(displayItem?.id || '').trim()
  if (!itemId) return
  beginEditCustomItem(displayItem)
  await nextTick()
  await openCustomBindingSelection(displayItem)
}

async function cycleCustomBindingFreshness(displayItem) {
  const itemId = String(displayItem?.id || '').trim()
  if (!itemId || isMapFlag(bindingSavingMap, itemId)) return
  setMapFlag(bindingSavingMap, itemId, true)
  try {
    await updateCustomItemBindingFreshness(itemId, nextCustomBindingFreshness(customBindingFreshness(displayItem)))
  } catch (error) {
    showSaveError('ui.app.text.position_stats_item_save_failed_title', error)
  } finally {
    setMapFlag(bindingSavingMap, itemId, false)
  }
}

async function unbindCustomBinding(displayItem) {
  const itemId = String(displayItem?.id || '').trim()
  if (!itemId || isMapFlag(bindingSavingMap, itemId)) return
  if (!confirm(tGlobal('ui.app.text.position_stats_custom_binding_unbind_confirm'))) return
  setMapFlag(bindingSavingMap, itemId, true)
  try {
    await unbindCustomItemSubscriptionReference(itemId)
    beginEditCustomItem(itemId)
    if (bindingPanelItemId.value === itemId) bindingPanelItemId.value = ''
  } catch (error) {
    showSaveError('ui.app.text.position_stats_item_save_failed_title', error)
  } finally {
    setMapFlag(bindingSavingMap, itemId, false)
  }
}

function handleCustomFreshnessClick(displayItem, event) {
  event?.stopPropagation?.()
  const editing = editingItemId.value === displayItem?.id
  if (editing) {
    if (hasCustomPriceBinding(displayItem) || hasCustomPriceBinding(getCustomDraft(displayItem.id))) {
      void unbindCustomBinding(displayItem)
      return
    }
    void openCustomBindingSelection(displayItem)
    return
  }
  if (hasCustomPriceBinding(displayItem)) {
    void cycleCustomBindingFreshness(displayItem)
    return
  }
  void enterCustomEditAndOpenBindingSelection(displayItem)
}

async function refreshCurrentItem(displayItem) {
  const itemId = String(displayItem?.id || '').trim()
  if (!itemId || isMapFlag(itemRefreshingMap, itemId)) return
  setMapFlag(itemRefreshingMap, itemId, true)
  try {
    await refreshItem(itemId)
  } catch (error) {
    showSaveError('ui.app.text.position_stats_item_refresh_failed_title', error)
  } finally {
    setMapFlag(itemRefreshingMap, itemId, false)
  }
}

onActivated(async () => {
  await Promise.all([
    retainRuntimePolling(),
    retainPositionRuntimePolling(),
    retainOrderRuntimePolling(),
    loadPmPositionRuntimeSummary(),
  ])
})

watch(runtimeSummary, (summary) => {
  syncConfirmedOptimisticOrders(summary)
  syncConfirmedOptimisticItemChecked(summary)
  syncConfirmedOptimisticCustomItems(summary)
  syncHiddenSmallThresholdDraft()
})

watch(selectedConnectionNoticeAccountIds, () => {
  pruneConnectionNoticeIgnores()
})

watch(
  hiddenSmallThresholdValue,
  () => {
    syncHiddenSmallThresholdDraft()
  },
  { immediate: true },
)

onDeactivated(() => {
  highlightedItemId.value = ''
  expandedSectionControlMap.value = {}
  editingItemId.value = ''
  customItemDrafts.value = {}
  bindingPanelItemId.value = ''
  sectionCollapsedOverrideMap.value = {}
  clearAllSectionCollapseConfirmTimers()
  clearAllItemCheckConfirmTimers()
  clearOptimisticSectionMove()
  clearOptimisticItemMove()
  optimisticItemCheckedMap.value = {}
  optimisticCustomItemPatchMap.value = {}
  closePositionStatsTooltip()
  clearPositionStatsTooltipHideTimer()
  clearDraggingState()
  clearSectionDraggingState()
  releaseRuntimePolling()
  releasePositionRuntimePolling()
  releaseOrderRuntimePolling()
})

onBeforeUnmount(() => {
  highlightedItemId.value = ''
  clearAllSectionCollapseConfirmTimers()
  clearAllItemCheckConfirmTimers()
  clearOptimisticSectionMove()
  clearOptimisticItemMove()
  optimisticItemCheckedMap.value = {}
  optimisticCustomItemPatchMap.value = {}
  closePositionStatsTooltip()
  clearPositionStatsTooltipHideTimer()
})
</script>

<template>
  <div
    class="position-stats"
    @pointerover="showPositionStatsTooltip"
    @pointermove="movePositionStatsTooltip"
    @pointerleave="hidePositionStatsTooltip"
    @focusin="showPositionStatsTooltip"
    @focusout="hidePositionStatsTooltip"
  >
    <section class="trade-panel position-stats__account-selector-panel">
      <div
        class="position-stats__account-selector account-selector-group full-width"
        :class="{ 'is-empty': !accountOptions.length }"
      >
        <template v-if="accountOptions.length">
          <template v-for="account in displayAccountOptions" :key="account.id">
            <div v-if="account.isLayoutSpacer" class="account-flex-row-spacer"></div>
            <div
              v-else-if="account.isBreak"
              class="flex-break"
              :class="{ 'account-flex-empty-row': account.isEmptyRow }"
            ></div>
            <template v-else>
              <input
                :id="`position-stats-account-${account.id}`"
                class="account-radio-input"
                type="checkbox"
                :checked="account.enabled"
                :disabled="isMapFlag(accountSavingMap, account.id)"
                @change="togglePositionStatsAccount(account)"
              />
              <label :for="`position-stats-account-${account.id}`" class="account-radio-label">
                {{ account.name }}
              </label>
            </template>
          </template>
        </template>
        <div v-else class="position-stats__account-selector-empty">
          {{ $t('ui.app.text.position_stats_account_selector_empty') }}
        </div>
      </div>
      <div
        v-if="positionStatsConnectionNotices.length"
        class="position-stats__connection-notices"
      >
        <div
          v-for="notice in positionStatsConnectionNotices"
          :key="notice.id"
          class="position-stats__connection-notice-row"
        >
          <div class="position-stats__connection-notice-message">
            <span>
              {{ $t('ui.app.text.position_stats_connection_gap_before_page_param0', { p0: notice.accountName }) }}
            </span>
            <span class="position-stats__connection-notice-page">{{ $t(notice.pageLabelKey) }}</span>
            <button
              type="button"
              class="position-stats__breakdown-link-btn position-stats__connection-notice-jump-btn"
              :data-position-stats-tooltip="$t('ui.app.text.position_stats_connection_gap_jump_tooltip')"
              @click="openConnectionNoticeSettings(notice)"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M10.0002 5H8.2002C7.08009 5 6.51962 5 6.0918 5.21799C5.71547 5.40973 5.40973 5.71547 5.21799 6.0918C5 6.51962 5 7.08009 5 8.2002V15.8002C5 16.9203 5 17.4801 5.21799 17.9079C5.40973 18.2842 5.71547 18.5905 6.0918 18.7822C6.5192 19 7.07899 19 8.19691 19H15.8031C16.921 19 17.48 19 17.9074 18.7822C18.2837 18.5905 18.5905 18.2839 18.7822 17.9076C19 17.4802 19 16.921 19 15.8031V14M20 9V4M20 4H15M20 4L13 11" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
              </svg>
            </button>
            <span>{{ $t('ui.app.text.position_stats_connection_gap_after_page') }}</span>
          </div>
          <div class="position-stats__connection-notice-actions">
            <button
              type="button"
              class="position-stats__connection-notice-action position-stats__connection-notice-action--connect"
              :title="$t('ui.app.text.position_stats_connection_gap_connect_tooltip')"
              :disabled="isMapFlag(connectionNoticeActioningMap, notice.id)"
              @click="connectConnectionNotice(notice)"
            >
              {{ $t('ui.app.text.position_stats_connection_gap_connect_all') }}
            </button>
            <button
              type="button"
              class="position-stats__connection-notice-action position-stats__connection-notice-action--ignore"
              :title="$t('ui.app.text.position_stats_connection_gap_ignore_tooltip')"
              @click="ignoreConnectionNotice(notice)"
            >
              {{ $t('ui.app.text.position_stats_connection_gap_ignore') }}
            </button>
          </div>
        </div>
      </div>
      <div class="position-stats__account-selector-footer">
        <div class="position-stats__account-selector-warning">
          {{ $t('ui.app.text.position_stats_account_selector_performance_warning') }}
        </div>
        <button
          type="button"
          class="position-stats__visual-toggle-btn"
          :class="{ 'is-collapsed': !positionStatsVisualPanelVisible }"
          :title="
            positionStatsVisualPanelVisible
              ? $t('ui.app.text.position_stats_visual_panel_collapse_tooltip')
              : $t('ui.app.text.position_stats_visual_panel_expand_tooltip')
          "
          :aria-label="
            positionStatsVisualPanelVisible
              ? $t('ui.app.text.position_stats_visual_panel_collapse_tooltip')
              : $t('ui.app.text.position_stats_visual_panel_expand_tooltip')
          "
          :aria-pressed="positionStatsVisualPanelVisible"
          :disabled="visualPanelVisibilitySaving"
          @click="toggleVisualPanelVisible"
        >
          <svg
            v-if="positionStatsVisualPanelVisible"
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            aria-hidden="true"
          >
            <path d="M6.25 5.5l5.75 3.9 5.75-3.9" />
            <path d="M6.25 18.5l5.75-3.9 5.75 3.9" />
          </svg>
          <svg
            v-else
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            aria-hidden="true"
          >
            <path d="M6.25 9.4 12 5.5l5.75 3.9" />
            <path d="M6.25 14.6 12 18.5l5.75-3.9" />
          </svg>
        </button>
      </div>
    </section>

    <section v-if="positionStatsVisualPanelVisible" class="trade-panel position-stats__visual-panel">
      <PositionStatsVisualPanel
        :sections="displaySections"
        :aggregation-degree="positionStatsAggregationDegree"
        :aggregation-degree-options="positionStatsAggregationDegreeOptions"
        :aggregation-degree-select-value="positionStatsAggregationDegreeSelectValue"
        :aggregation-degree-saving="aggregationDegreeSaving"
        :stablecoin-value-scope="positionStatsStablecoinValueScope"
        :stablecoin-value-scope-select-value="positionStatsStablecoinValueScopeSelectValue"
        :stablecoin-value-scope-saving="stablecoinValueScopeSaving"
        :chart-stablecoin-value-share-select-value="positionStatsChartStablecoinValueShareSelectValue"
        :chart-stablecoin-value-share-saving="chartStablecoinValueShareSaving"
        :equity-snapshot-chart-visible="positionStatsEquitySnapshotChartVisible"
        :equity-snapshot-chart-visible-saving="equitySnapshotChartVisibleSaving"
        :visual-scope="positionStatsVisualScope"
        :visual-scope-saving="visualScopeSaving"
        :account-options="accountOptions"
        :asset-filter="positionStatsAssetFilter"
        :asset-filter-saving="assetFilterSaving"
        :visual-metrics-layout="positionStatsVisualMetricsLayout"
        :visual-metrics-layout-saving="visualMetricsLayoutSaving"
        :hidden-small-label="displayHiddenSmallLabel"
        :hidden-small-label-tooltip="displayHiddenSmallLabelTooltip"
        :hidden-small-threshold-draft="hiddenSmallThresholdDraft"
        :hidden-small-threshold-placeholder="hiddenSmallThresholdPlaceholder"
        :hidden-small-threshold-saving="hiddenSmallThresholdSaving"
        :can-save-hidden-small-threshold="canSaveHiddenSmallThreshold"
        :add-section-saving="addSectionSaving"
        :bulk-check-saving="bulkSectionCheckSaving"
        :repartition-saving="layoutRepartitionSaving"
        :sort-saving="layoutSortSaving"
        :runtime-error-text="runtimeErrorText"
        @change-aggregation-degree="updateAggregationDegree"
        @change-stablecoin-value-scope="updateStablecoinValueScope"
        @change-chart-stablecoin-value-share="updateIncludeStablecoinValueInChart"
        @change-equity-snapshot-chart-visible="updateEquitySnapshotChartVisible"
        @change-visual-scope="updateVisualScope"
        @change-asset-filter="updateAssetFilter"
        @change-visual-metrics-layout="updateVisualMetricsLayout"
        @open-settings-section="openPositionStatsSettingsSection"
        @input-hidden-small-threshold="handleHiddenSmallThresholdInput"
        @focus-hidden-small-threshold="handleHiddenSmallThresholdFocus"
        @blur-hidden-small-threshold="handleHiddenSmallThresholdBlur"
        @save-hidden-small-threshold="saveHiddenSmallThreshold"
        @add-section="addSection"
        @check-all="setAllVisibleSectionsChecked(true)"
        @uncheck-all="setAllVisibleSectionsChecked(false)"
        @repartition-by-market-tag="repartitionVisibleItemsByMarketTag"
        @sort-by-abs-exposure="sortVisibleItemsByAbsExposure"
      />
    </section>

    <section
      v-if="positionStatsEquitySnapshotChartVisible"
      class="trade-panel position-stats__equity-snapshot-panel"
    >
      <ProfitLossTrendChart
        :equity-snapshots="positionStatsEquitySnapshots"
        :equity-history-saving="equitySnapshotHistorySaving"
        storage-scope-key="position-stats-equity-snapshots"
        chart-kind="equity"
        @clear-equity-snapshots="clearEquitySnapshotHistory"
        @reset-equity-snapshots-from-date="resetEquitySnapshotHistoryFromDate"
      />
    </section>

    <div
      class="position-stats__sections"
      :class="{
        'is-dragging': Boolean(draggingItemId),
        'is-section-dragging': Boolean(draggingSectionId),
      }"
      @dragover="handleSectionsDragOver"
      @drop="handleSectionsDrop"
    >
      <section
        v-for="section in displaySections"
        :key="section.id"
        :data-position-stats-section-id="section.id"
        class="position-stats__section"
        :class="{
          'is-drag-target': dragTargetSectionId === section.id,
          'is-drag-source': draggingSourceSectionId === section.id,
          'is-section-dragging': draggingSectionId === section.id,
          'has-section-drop-indicator-before': sectionDragOverId === section.id && sectionDragOverPlacement === 'before',
          'has-section-drop-indicator-after': sectionDragOverId === section.id && sectionDragOverPlacement === 'after',
          'is-controls-expanded': isSectionControlsExpanded(section.id),
          'is-collapsed': isSectionCollapsed(section),
          'is-custom-section': isCustomSection(section),
          'is-hidden-small-section': isHiddenSmallSection(section),
        }"
        @dragover="handleSectionDragOver(section, $event)"
        @drop="handleSectionDrop(section, $event)"
      >
        <div class="position-stats__section-header">
          <div
            class="position-stats__section-leading-actions"
            :class="{ 'is-single-action': !canMoveSection(section) }"
          >
            <button
              v-if="canMoveSection(section)"
              type="button"
              class="position-stats__section-leading-btn position-stats__section-drag-btn"
              :data-position-stats-tooltip="$t('ui.app.text.position_stats_drag_section_tooltip')"
              draggable="true"
              @dragstart="handleSectionDragStart(section, $event)"
              @dragend="clearSectionDraggingState"
            >
              <span class="position-stats__section-drag-dot"></span>
              <span class="position-stats__section-drag-dot"></span>
              <span class="position-stats__section-drag-dot"></span>
              <span class="position-stats__section-drag-dot"></span>
            </button>
            <button
              v-if="canCollapseSection(section) || isCustomSection(section)"
              type="button"
              class="position-stats__section-leading-btn position-stats__section-collapse-btn"
              :class="{ 'is-collapsed': isSectionCollapsed(section) }"
              :data-position-stats-tooltip="$t(isSectionCollapsed(section) ? 'ui.app.text.position_stats_expand_section_tooltip' : 'ui.app.text.position_stats_collapse_section_tooltip')"
              :disabled="isMapFlag(sectionSavingMap, section.id)"
              @click="toggleSectionCollapsed(section)"
            >
              <svg viewBox="0 0 10 10" aria-hidden="true">
                <path d="M2 3.5 5 6.5 8 3.5"></path>
              </svg>
            </button>
          </div>
          <div class="position-stats__section-title-block" :class="{ 'is-editing': editingSectionId === section.id }">
            <input
              v-if="editingSectionId === section.id"
              :ref="(el) => setSectionTitleInputRef(section.id, el)"
              :value="sectionTitleDrafts[section.id] || ''"
              class="position-stats__section-title-input"
              :maxlength="POSITION_STATS_TEXT_MAX_LENGTH"
              @input="setSectionTitleDraft(section.id, $event.target.value)"
              @keydown.enter.prevent="saveSectionTitle(section)"
              @blur="saveSectionTitle(section)"
            />
            <div v-else class="position-stats__section-title">
              {{ displaySectionTitle(section) }}
              <button
                v-if="isCustomSection(section)"
                type="button"
                class="position-stats__section-title-info-btn"
                :data-position-stats-tooltip="customSectionTooltip()"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <circle cx="12" cy="12" r="10"></circle>
                  <line x1="12" y1="16" x2="12" y2="12"></line>
                  <line x1="12" y1="8" x2="12.01" y2="8"></line>
                </svg>
              </button>
            </div>
          </div>

          <div class="position-stats__section-side">
            <div class="position-stats__section-stats">
              <div class="position-stats__section-stats-line">
                {{ $t('ui.app.text.position_stats_section_aggregate_count_label') }} {{ sectionAggregateItemCount(section) }}
              </div>
              <div class="position-stats__section-stats-line">
                {{ $t('ui.app.text.position_stats_section_contribution_count_label') }} {{ sectionContributionItemCount(section) }}
              </div>
            </div>

            <div class="position-stats__section-actions">
              <button
                v-if="editingSectionId !== section.id && section.canEditTitle !== false"
                type="button"
                class="position-stats__mini-btn position-stats__edit-section-btn"
                :data-position-stats-tooltip="$t('ui.app.text.position_stats_edit_section_title_tooltip')"
                :disabled="isMapFlag(sectionSavingMap, section.id)"
                @click="startEditingSection(section)"
              >
                ✎
              </button>
              <button
                v-else-if="section.canEditTitle !== false"
                type="button"
                class="position-stats__mini-btn position-stats__confirm-section-title-btn"
                :data-position-stats-tooltip="$t('ui.app.text.position_stats_confirm_section_title_tooltip')"
                :disabled="isMapFlag(sectionSavingMap, section.id)"
                @mousedown.prevent
                @click="saveSectionTitle(section)"
              >
                <svg viewBox="0 0 18 18" aria-hidden="true">
                  <path d="M3.2 9.3 7.2 13.2 14.8 4.9"></path>
                </svg>
              </button>
              <button
                v-if="section.canAddCustomItem !== false"
                type="button"
                class="position-stats__mini-btn position-stats__add-custom-btn"
                :data-position-stats-tooltip="$t('ui.app.text.position_stats_add_custom_item_tooltip')"
                :disabled="isMapFlag(addCustomItemSavingMap, section.id)"
                @click="addCustomItem(section.id)"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <line x1="12" y1="5" x2="12" y2="19"></line>
                  <line x1="5" y1="12" x2="19" y2="12"></line>
                </svg>
              </button>
              <button
                v-if="section.canEditTitle !== false && !(section.itemIds || []).length"
                type="button"
                class="position-stats__mini-btn position-stats__delete-section-btn"
                :data-position-stats-tooltip="$t('ui.app.text.position_stats_delete_empty_section_tooltip')"
                @click="deleteEmptySection(section)"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M6 7V18C6 19.1046 6.89543 20 8 20H16C17.1046 20 18 19.1046 18 18V7M6 7H5M6 7H8M18 7H19M18 7H16M10 11V16M14 11V16M8 7V5C8 3.89543 8.89543 3 10 3H14C15.1046 3 16 3.89543 16 5V7M8 7H16" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
              </button>
              <button
                v-if="hasSectionDisplayItems(section)"
                type="button"
                class="position-stats__mini-btn position-stats__expand-controls-btn"
                :class="{ 'is-active': isSectionControlsExpanded(section.id) }"
                :data-position-stats-tooltip="$t('ui.app.text.position_stats_toggle_item_controls_tooltip')"
                @click="toggleSectionControls(section)"
              >
              <svg
                v-if="isSectionControlsExpanded(section.id)"
                viewBox="0 0 48 48"
                aria-hidden="true"
                class="position-stats__expand-controls-btn-icon position-stats__expand-controls-btn-icon--active"
              >
                <path d="M32.6 22.6a1.9 1.9 0 0 0 0 2.8l5.9 6a2.1 2.1 0 0 0 2.7.2 1.9 1.9 0 0 0 .2-3L38.8 26H44a2 2 0 0 0 0-4h-5.2l2.6-2.6a1.9 1.9 0 0 0-.2-3 2.1 2.1 0 0 0-2.7.2Z"></path>
                <path d="M15.4 25.4a1.9 1.9 0 0 0 0-2.8l-5.9-6a2.1 2.1 0 0 0-2.7-.2 1.9 1.9 0 0 0-.2 3L9.2 22H4a2 2 0 0 0 0 4h5.2l-2.6 2.6a1.9 1.9 0 0 0 .2 3 2.1 2.1 0 0 0 2.7-.2Z"></path>
                <path d="M26 6V42a2 2 0 0 0 4 0V6a2 2 0 0 0-4 0Z"></path>
                <path d="M22 42V6a2 2 0 0 0-4 0V42a2 2 0 0 0 4 0Z"></path>
              </svg>
              <svg v-else viewBox="0 0 24 24" aria-hidden="true" class="position-stats__expand-controls-btn-icon">
                <path d="M17.2928932,12 L6.70710678,12 L9.85355339,15.1464466 C10.0488155,15.3417088 10.0488155,15.6582912 9.85355339,15.8535534 C9.65829124,16.0488155 9.34170876,16.0488155 9.14644661,15.8535534 L5.14644661,11.8535534 C4.95118446,11.6582912 4.95118446,11.3417088 5.14644661,11.1464466 L9.14644661,7.14644661 C9.34170876,6.95118446 9.65829124,6.95118446 9.85355339,7.14644661 C10.0488155,7.34170876 10.0488155,7.65829124 9.85355339,7.85355339 L6.70710678,11 L17.2928932,11 L14.1464466,7.85355339 C13.9511845,7.65829124 13.9511845,7.34170876 14.1464466,7.14644661 C14.3417088,6.95118446 14.6582912,6.95118446 14.8535534,7.14644661 L18.8535534,11.1464466 C19.0488155,11.3417088 19.0488155,11.6582912 18.8535534,11.8535534 L14.8535534,15.8535534 C14.6582912,16.0488155 14.3417088,16.0488155 14.1464466,15.8535534 C13.9511845,15.6582912 13.9511845,15.3417088 14.1464466,15.1464466 L17.2928932,12 Z M20,3.5 C20,3.22385763 20.2238576,3 20.5,3 C20.7761424,3 21,3.22385763 21,3.5 L21,19.5 C21,19.7761424 20.7761424,20 20.5,20 C20.2238576,20 20,19.7761424 20,19.5 L20,3.5 Z M3,3.5 C3,3.22385763 3.22385763,3 3.5,3 C3.77614237,3 4,3.22385763 4,3.5 L4,19.5 C4,19.7761424 3.77614237,20 3.5,20 C3.22385763,20 3,19.7761424 3,19.5 L3,3.5 Z"></path>
              </svg>
              </button>
              <button
                v-if="canToggleSectionChecked(section) && isSectionControlsExpanded(section.id)"
                type="button"
                class="position-stats__check-btn position-stats__section-check-btn"
                :class="{ 'is-checked': isSectionBulkChecked(section) }"
                :data-position-stats-tooltip="$t(isSectionBulkChecked(section) ? 'ui.app.text.position_stats_uncheck_section_tooltip' : 'ui.app.text.position_stats_check_section_tooltip')"
                :disabled="isSectionBulkActionDisabled(section)"
                @click="updateSectionChecked(section)"
              ></button>
            </div>
          </div>
        </div>

        <Transition
          name="position-stats-section-items"
          @before-enter="beforeSectionItemsEnter"
          @enter="enterSectionItems"
          @after-enter="afterSectionItemsTransition"
          @before-leave="beforeSectionItemsLeave"
          @leave="leaveSectionItems"
          @after-leave="afterSectionItemsTransition"
        >
          <div v-if="!isSectionCollapsed(section)" class="position-stats__items">
            <div
              v-for="displayItem in section.items"
              :key="displayItem.id"
              :data-position-stats-item-id="displayItem.id"
              class="position-stats__item"
              :class="{
                'is-dragging': draggingItemId === displayItem.id,
                'has-drop-indicator-before': dragOverItemId === displayItem.id && dragOverPlacement === 'before',
                'has-drop-indicator-after': dragOverItemId === displayItem.id && dragOverPlacement === 'after',
              }"
            >
            <div class="position-stats__item-left">
              <button
                type="button"
                class="position-stats__drag-btn"
                :data-position-stats-tooltip="usesLockedItemDragTooltip(section) ? displayDragLockedItemTooltip : $t('ui.app.text.position_stats_drag_item_tooltip')"
                :draggable="canDragDisplayItem(displayItem)"
                :disabled="!canDragDisplayItem(displayItem)"
                @dragstart="handleItemDragStart(section.id, displayItem.id, $event)"
                @dragend="clearDraggingState"
              >
                <span class="position-stats__drag-dot"></span>
                <span class="position-stats__drag-dot"></span>
                <span class="position-stats__drag-dot"></span>
                <span class="position-stats__drag-dot"></span>
              </button>
              <button
                type="button"
                class="position-stats__check-btn"
                :class="{ 'is-checked': isDisplayItemChecked(section, displayItem) }"
                :data-position-stats-tooltip="isHiddenSmallItem(displayItem) ? displayHiddenSmallCheckboxTooltip : $t(isDisplayItemChecked(section, displayItem) ? 'ui.app.text.position_stats_uncheck_tooltip' : 'ui.app.text.position_stats_check_tooltip')"
                :disabled="
                  isMapFlag(sectionCheckSavingMap, section.id) ||
                  isMapFlag(itemSavingMap, displayItem.id) ||
                  isCustomSectionItem(section, displayItem) ||
                  isHiddenSmallItem(displayItem)
                "
                @click="updateItemChecked(displayItem, section)"
              ></button>
            </div>

              <div
                class="position-stats__item-card"
                :class="[
                  displayItem.stripeClass,
                  {
                    'is-editing': editingItemId === displayItem.id && displayItem.kind === SOURCE_KIND_CUSTOM,
                    'is-binding-expanded': isBindingPanelOpen(displayItem.id),
                    'is-jump-highlighted': highlightedItemId === displayItem.id,
                  },
                ]"
              @click="displayItem.editable && editingItemId !== displayItem.id && beginEditCustomItem(displayItem)"
              @keydown.esc.stop.prevent="handleCustomEditEscape(displayItem.id)"
            >
              <div class="position-stats__item-stripe" aria-hidden="true">
                <span
                  v-for="(segment, segmentIndex) in displayItemStripeSegments(displayItem)"
                  :key="`${displayItem.id}-stripe-${segmentIndex}`"
                  class="position-stats__item-stripe-segment"
                  :class="segment.stripeClass"
                  :style="displayItemStripeSegmentStyle(segment)"
                ></span>
              </div>
              <template v-if="editingItemId === displayItem.id && displayItem.kind === SOURCE_KIND_CUSTOM">
                <div class="position-stats__item-row position-stats__item-row--top">
                  <div class="position-stats__name-edit-group">
                    <input
                      :ref="(el) => setItemFieldRef(displayItem.id, 'name', el)"
                      :value="getCustomDraft(displayItem.id).name || ''"
                      class="position-stats__name-input"
                      :placeholder="$t('ui.app.text.position_stats_custom_name_placeholder')"
                      :maxlength="POSITION_STATS_TEXT_MAX_LENGTH"
                      @input="updateCustomDraftField(displayItem.id, 'name', $event.target.value)"
                      @keydown.enter.prevent="handleCustomItemEnter(displayItem.id, 'name')"
                    />
                    <input
                      :ref="(el) => setItemFieldRef(displayItem.id, 'remark', el)"
                      :value="getCustomDraft(displayItem.id).remark || ''"
                      class="position-stats__name-input position-stats__remark-input"
                      :placeholder="$t('ui.app.text.position_stats_custom_remark_placeholder')"
                      :maxlength="POSITION_STATS_TEXT_MAX_LENGTH"
                      @input="updateCustomDraftField(displayItem.id, 'remark', $event.target.value)"
                      @keydown.enter.prevent="handleCustomItemEnter(displayItem.id, 'remark')"
                    />
                  </div>
                  <div class="position-stats__tags position-stats__tags--editing">
                    <button type="button" class="position-stats__tag is-clickable" :data-position-stats-tooltip="tagTooltipText(formatAssetClassTag(normalizeAssetClass(getCustomDraft(displayItem.id).assetClass)), 'assetClass')" @click.stop="cycleCustomAssetClass(displayItem.id)">
                      {{ formatAssetClassTag(normalizeAssetClass(getCustomDraft(displayItem.id).assetClass)) }}
                    </button>
                    <template v-if="normalizeAssetClass(getCustomDraft(displayItem.id).assetClass) === ASSET_CLASS_PREDICTION_MARKET">
                      <button
                        type="button"
                        class="position-stats__tag"
                        :class="{
                          'is-clickable': !isCustomMarketTagLockedAsSpot(displayItem.id),
                          'is-locked': isCustomMarketTagLockedAsSpot(displayItem.id),
                        }"
                        :data-position-stats-tooltip="customMarketTagTooltip(displayItem.id, customPredictionMarketMarketTagText(displayItem.id))"
                        :aria-disabled="isCustomMarketTagLockedAsSpot(displayItem.id)"
                        @click.stop="cycleCustomPredictionMarketMarketTag(displayItem.id)"
                      >
                        {{ customPredictionMarketMarketTagText(displayItem.id) }}
                      </button>
                      <button
                        v-if="customPredictionMarketMarketTagText(displayItem.id) !== MARKET_TAG_SPOT"
                        type="button"
                        class="position-stats__tag is-clickable"
                        :data-position-stats-tooltip="tagTooltipText(normalizeDirection(getCustomDraft(displayItem.id).direction) === DIRECTION_NO ? DIRECTION_NO : DIRECTION_YES, 'direction')"
                        @click.stop="cycleCustomPredictionMarketDirection(displayItem.id)"
                      >
                        {{ normalizeDirection(getCustomDraft(displayItem.id).direction) === DIRECTION_NO ? DIRECTION_NO : DIRECTION_YES }}
                      </button>
                      <span v-else class="position-stats__tag" :data-position-stats-tooltip="tagTooltipText(DIRECTION_LONG, 'direction')">{{ DIRECTION_LONG }}</span>
                      <span class="position-stats__tag" :data-position-stats-tooltip="tagTooltipText(resolveCustomIdentityTag(getCustomDraft(displayItem.id)), 'identity')">{{ shortenPredictionMarketIdentity(resolveCustomIdentityTag(getCustomDraft(displayItem.id))) }}</span>
                    </template>
                    <template v-else>
                      <button
                        type="button"
                        class="position-stats__tag"
                        :class="{
                          'is-clickable': !isCustomMarketTagLockedAsSpot(displayItem.id),
                          'is-locked': isCustomMarketTagLockedAsSpot(displayItem.id),
                        }"
                        :data-position-stats-tooltip="customMarketTagTooltip(displayItem.id, customMarketTagText(displayItem.id))"
                        :aria-disabled="isCustomMarketTagLockedAsSpot(displayItem.id)"
                        @click.stop="cycleDraftValue(displayItem.id, 'marketTag', [MARKET_TAG_SPOT, MARKET_TAG_PERP])"
                      >
                        {{ customMarketTagText(displayItem.id) }}
                      </button>
                      <button type="button" class="position-stats__tag is-clickable" :data-position-stats-tooltip="tagTooltipText(normalizeDirection(getCustomDraft(displayItem.id).direction), 'direction')" @click.stop="cycleDraftValue(displayItem.id, 'direction', [DIRECTION_LONG, DIRECTION_SHORT])">
                        {{ normalizeDirection(getCustomDraft(displayItem.id).direction) }}
                      </button>
                      <span class="position-stats__tag" :data-position-stats-tooltip="tagTooltipText(resolveCustomIdentityTag(getCustomDraft(displayItem.id)), 'identity')">{{ resolveCustomIdentityTag(getCustomDraft(displayItem.id)) }}</span>
                    </template>
                    <button
                      type="button"
                      class="position-stats__mini-btn position-stats__delete-section-btn position-stats__delete-custom-item-btn"
                      :data-position-stats-tooltip="$t('ui.app.text.position_stats_delete_custom_item_tooltip')"
                      @mousedown.stop.prevent
                      @click.stop="deleteCustomItem(displayItem)"
                    >
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M6 7V18C6 19.1046 6.89543 20 8 20H16C17.1046 20 18 19.1046 18 18V7M6 7H5M6 7H8M18 7H19M18 7H16M10 11V16M14 11V16M8 7V5C8 3.89543 8.89543 3 10 3H14C15.1046 3 16 3.89543 16 5V7M8 7H16" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
                      </svg>
                    </button>
                  </div>
                </div>

                <div class="position-stats__item-row position-stats__item-row--bottom">
                  <button
                    type="button"
                    class="position-stats__freshness-btn position-stats__custom-binding-btn"
                    :class="[
                      `is-${customBindingFreshness(getCustomDraft(displayItem.id)).toLowerCase()}`,
                      {
                        'is-unbound': !hasCustomPriceBinding(getCustomDraft(displayItem.id)),
                        'is-unbind-mode': hasCustomPriceBinding(getCustomDraft(displayItem.id)),
                      },
                    ]"
                    :data-position-stats-tooltip="resolveCustomTooltip(getCustomDraft(displayItem.id))"
                    :disabled="isMapFlag(bindingSavingMap, displayItem.id)"
                    @mousedown.stop.prevent
                    @click.stop="handleCustomFreshnessClick(displayItem, $event)"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <circle class="wifi-dot" cx="18.728" cy="18.728" r="1.637"></circle>
                      <path class="wifi-arc wifi-arc-1" d="M13.818 19.363a5.552 5.552 0 0 1 5.546-5.545"></path>
                      <path class="wifi-arc wifi-arc-2" d="M7.909 20.363a10.467 10.467 0 0 1 10.455-10.454"></path>
                      <path class="wifi-arc wifi-arc-3" d="M3 19.363A17.384 17.384 0 0 1 19.364 3"></path>
                      <path class="wifi-x" d="M7 7 17 17M17 7 7 17"></path>
                    </svg>
                  </button>
                  <div
                    class="position-stats__metric-editor"
                    :class="{ 'position-stats__metric-editor--bound': hasCustomPriceBinding(getCustomDraft(displayItem.id)) }"
                  >
                    <div class="position-stats__metric-field">
                      <span class="position-stats__metric-label">{{ $t('ui.app.text.position_stats_metric_avg_price') }}</span>
                      <div class="position-stats__metric-input-shell has-unit-u">
                        <input :ref="(el) => setItemFieldRef(displayItem.id, 'avgPriceText', el)" :value="getCustomDraft(displayItem.id).avgPriceText || ''" class="position-stats__metric-input" @input="updateCustomDraftField(displayItem.id, 'avgPriceText', $event.target.value)" @keydown.enter.prevent="handleCustomItemEnter(displayItem.id, 'avgPriceText')" />
                      </div>
                    </div>
                    <div class="position-stats__metric-field">
                      <span class="position-stats__metric-label">{{ $t('ui.app.text.position_stats_metric_quantity') }}</span>
                      <div class="position-stats__metric-input-shell">
                        <input :ref="(el) => setItemFieldRef(displayItem.id, 'quantityText', el)" :value="getCustomDraft(displayItem.id).quantityText || ''" class="position-stats__metric-input" @input="updateCustomDraftField(displayItem.id, 'quantityText', $event.target.value)" @keydown.enter.prevent="handleCustomItemEnter(displayItem.id, 'quantityText')" />
                      </div>
                    </div>
                    <div class="position-stats__metric-field">
                      <span class="position-stats__metric-label">{{ $t('ui.app.text.position_stats_metric_leverage') }}</span>
                      <div class="position-stats__metric-input-shell has-unit-x">
                        <input :ref="(el) => setItemFieldRef(displayItem.id, 'leverageText', el)" :value="customLeverageText(displayItem.id)" class="position-stats__metric-input" :disabled="isCustomLeverageLocked(displayItem.id)" @input="updateCustomDraftField(displayItem.id, 'leverageText', $event.target.value)" @keydown.enter.prevent="handleCustomItemEnter(displayItem.id, 'leverageText')" />
                      </div>
                    </div>
                    <div v-if="!hasCustomPriceBinding(getCustomDraft(displayItem.id))" class="position-stats__metric-field">
                      <span class="position-stats__metric-label">{{ $t('ui.app.text.position_stats_metric_latest_price') }}</span>
                      <div class="position-stats__metric-input-shell has-unit-u">
                        <input :ref="(el) => setItemFieldRef(displayItem.id, 'latestPriceText', el)" :value="getCustomDraft(displayItem.id).latestPriceText || ''" class="position-stats__metric-input" @input="updateCustomDraftField(displayItem.id, 'latestPriceText', $event.target.value)" @keydown.enter.prevent="handleCustomItemEnter(displayItem.id, 'latestPriceText')" />
                      </div>
                    </div>
                  </div>
                  <InlineEditActions
                    position-stats-tooltip
                    :cancel-label="$t('ui.app.text.position_stats_cancel_custom_item_tooltip')"
                    :confirm-label="$t('ui.app.text.position_stats_confirm_custom_item_tooltip')"
                    @cancel="cancelEditCustomItem(displayItem.id)"
                    @confirm="confirmEditCustomItem(displayItem.id)"
                  />
                </div>
                <div
                  v-if="isBindingPanelOpen(displayItem.id)"
                  class="position-stats__breakdown position-stats__binding-panel"
                  @click.stop
                >
                  <div
                    v-if="isMapFlag(bindingPanelLoadingMap, displayItem.id)"
                    class="position-stats__binding-row position-stats__binding-row--status"
                  >
                    {{ $t('ui.app.text.position_stats_subscription_binding_loading') }}
                  </div>
                  <div
                    v-else-if="bindingPanelErrorMap[displayItem.id]"
                    class="position-stats__binding-row position-stats__binding-row--error"
                  >
                    {{ bindingPanelErrorMap[displayItem.id] }}
                  </div>
                  <button
                    v-else-if="!bindingFeedItems(displayItem.id).length"
                    type="button"
                    class="position-stats__binding-row position-stats__binding-row--create position-stats__binding-row--empty"
                    @click.stop="goCreateAlertSubscriptionFromBinding"
                  >
                    <span class="position-stats__binding-create-copy">
                      {{ $t('ui.app.text.position_stats_subscription_binding_empty_prompt') }}
                    </span>
                    <span class="position-stats__binding-create-cta">
                      {{ $t('ui.app.text.position_stats_subscription_binding_create_cta') }}
                    </span>
                  </button>
                  <template v-else>
                    <button
                      v-for="feedItem in bindingFeedItems(displayItem.id)"
                      :key="feedItem.feed_id"
                      type="button"
                      class="position-stats__binding-row position-stats__binding-row--option"
                      v-option-title
                      :disabled="bindingPanelSavingFeedIdMap[displayItem.id] === feedItem.feed_id"
                      @click.stop="selectCustomBindingOption(displayItem.id, feedItem)"
                    >
                      <span class="position-stats__binding-title">
                        {{ formatBindingFeedTitle(feedItem) }}
                      </span>
                      <span class="position-stats__binding-meta">
                        {{ formatBindingFeedMeta(feedItem) }}
                      </span>
                      <span class="position-stats__binding-ref">
                        {{ $t('ui.app.text.settings_subscription_data_reference_total_label') }} :
                        {{ feedItem.ref_count || 0 }}
                      </span>
                    </button>
                    <button
                      type="button"
                      class="position-stats__binding-row position-stats__binding-row--create"
                      @click.stop="goCreateAlertSubscriptionFromBinding"
                    >
                      <span class="position-stats__binding-create-copy">
                        {{ $t('ui.app.text.position_stats_subscription_binding_create_option_prompt') }}
                      </span>
                      <span class="position-stats__binding-create-cta">
                        {{ $t('ui.app.text.position_stats_subscription_binding_create_cta') }}
                      </span>
                    </button>
                  </template>
                </div>
              </template>

              <template v-else-if="displayItem.kind === SOURCE_KIND_RUNTIME">
                <div
                  class="position-stats__item-header"
                  :class="{ 'is-expanded': isItemExpanded(displayItem.id) }"
                  role="button"
                  tabindex="0"
                  :aria-expanded="isItemExpanded(displayItem.id)"
                  @click="toggleItemExpanded(displayItem.id)"
                  @keydown.enter.prevent="toggleItemExpanded(displayItem.id)"
                  @keydown.space.prevent="toggleItemExpanded(displayItem.id)"
                >
                  <div class="position-stats__item-row position-stats__item-row--top">
                    <div class="position-stats__item-name">
                      <span class="position-stats__item-name-main" :data-position-stats-tooltip="displayItem.displayName">{{ displayItemNameText(displayItem) }}</span>
                    </div>
                    <div class="position-stats__item-top-actions">
                      <div class="position-stats__item-top-meta">
                        <span class="position-stats__item-top-meta-label">{{ $t('ui.app.text.position_stats_item_contribution_count_label') }}</span>
                        <span class="position-stats__item-top-meta-value">{{ contributionItemCount(displayItem) }}</span>
                      </div>
                      <div class="position-stats__tags" :class="{ 'position-stats__tags--single-line': isPredictionMarketDisplayItem(displayItem) }">
                        <template v-for="(tag, tagIndex) in displayItem.tags" :key="`${displayItem.id}-${tag}`">
                          <button
                            v-if="isDisplayItemCopyableSymbolTag(displayItem, tag, tagIndex)"
                            type="button"
                            class="position-stats__tag position-stats__tag--copyable"
                            :data-position-stats-tooltip="displayItemTagTooltip(displayItem, tag, tagIndex)"
                            @click.stop="copyDisplayItemSymbolTag(displayItem, tag, tagIndex)"
                          >
                            {{ displayItemTagText(displayItem, tag, tagIndex) }}
                          </button>
                          <span v-else class="position-stats__tag" :data-position-stats-tooltip="displayItemTagTooltip(displayItem, tag, tagIndex)">
                            {{ displayItemTagText(displayItem, tag, tagIndex) }}
                          </span>
                        </template>
                      </div>
                    </div>
                  </div>

                  <div class="position-stats__item-row position-stats__item-row--bottom">
                    <div class="position-stats__metrics-line">
                      <button
                        type="button"
                        class="position-stats__freshness-btn"
                        :class="`is-${String(displayItem.freshness || 'A').toLowerCase()}`"
                        :data-position-stats-tooltip="freshnessTooltip(displayItem.freshness)"
                        :disabled="isMapFlag(freshnessSavingMap, displayItem.id)"
                        @click.stop="cycleFreshness(displayItem)"
                      >
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                          <circle class="wifi-dot" cx="18.728" cy="18.728" r="1.637"></circle>
                          <path class="wifi-arc wifi-arc-1" d="M13.818 19.363a5.552 5.552 0 0 1 5.546-5.545"></path>
                          <path class="wifi-arc wifi-arc-2" d="M7.909 20.363a10.467 10.467 0 0 1 10.455-10.454"></path>
                          <path class="wifi-arc wifi-arc-3" d="M3 19.363A17.384 17.384 0 0 1 19.364 3"></path>
                        </svg>
                      </button>
                      <span v-for="metricItem in displayItem.metricItems" :key="`${displayItem.id}-${metricItem.key}`" class="position-stats__metric-chip">
                        <span class="position-stats__metric-chip-label">{{ metricItem.key === 'exposure' ? $t(exposureMetricLabelKey(displayItem)) : $t(metricItem.labelKey) }}</span>
                        <template v-if="metricChipParts(metricItem)">
                          <span
                            v-if="metricChipParts(metricItem).prefix"
                            class="position-stats__metric-chip-sign"
                            :class="[
                              `is-${metricChipParts(metricItem).tone}`,
                              { 'is-value-tone': metricChipParts(metricItem).colorMode === 'value' },
                            ]"
                          >{{ metricChipParts(metricItem).prefix }}</span>
                          <span
                            class="position-stats__metric-chip-value"
                            :class="[
                              `is-${metricChipParts(metricItem).tone}`,
                              { 'is-value-tone': metricChipParts(metricItem).colorMode === 'value' },
                            ]"
                          >{{ metricChipParts(metricItem).numeric }}</span>
                          <span v-if="metricChipParts(metricItem).suffix" class="position-stats__metric-chip-suffix">{{ metricChipParts(metricItem).suffix }}</span>
                        </template>
                        <template v-else>
                          <span class="position-stats__metric-chip-value">{{ metricItem.value }}</span>
                        </template>
                      </span>
                      <button
                        type="button"
                        class="position-stats__inline-refresh-btn"
                        :data-position-stats-tooltip="$t('ui.app.text.position_stats_refresh_item_tooltip')"
                        :disabled="isMapFlag(itemRefreshingMap, displayItem.id)"
                        @click.stop="refreshCurrentItem(displayItem)"
                      >
                        ↻
                      </button>
                    </div>
                    <div class="position-stats__item-meta">
                      <div v-if="hasUpdatedAt(displayItem)" class="position-stats__updated-at">
                        <span class="position-stats__updated-at-label">{{ $t('ui.app.text.position_stats_updated_at_label') }}</span>
                        <span class="position-stats__updated-at-value">
                          {{ updatedAtTimeText(displayItem) }}
                        </span>
                      </div>
                      <div v-if="displayItem.kind === SOURCE_KIND_CUSTOM" class="position-stats__source-label">
                        {{ displayItemSourceLabel(displayItem) }}
                      </div>
                    </div>
                  </div>
                </div>

                <div
                  v-if="isItemExpanded(displayItem.id)"
                  class="position-stats__breakdown position-stats__breakdown--detail"
                >
                  <div class="position-stats__breakdown-scroll">
                    <div class="position-stats__breakdown-table">
                      <template v-if="hasDisplayPositionContributionRows(displayItem)">
                        <div class="position-stats__breakdown-grid position-stats__breakdown-grid--header">
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header position-stats__breakdown-cell--serial">{{ $t('ui.app.text.position_stats_breakdown_serial') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_source_type') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_asset_class') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_market_type') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_symbol') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header" :data-position-stats-tooltip="$t('ui.app.text.position_stats_breakdown_unit_u_tooltip')">{{ $t(breakdownExposureHeaderKey(displayItem)) }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_quantity') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_leverage') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header" :data-position-stats-tooltip="$t('ui.app.text.position_stats_breakdown_unit_u_tooltip')">{{ $t('ui.app.text.position_stats_breakdown_pnl') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header" :data-position-stats-tooltip="$t('ui.app.text.position_stats_breakdown_unit_u_tooltip')">{{ $t('ui.app.text.position_stats_breakdown_margin') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_avg_price') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_exchange') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_account') }}</span>
                        </div>
                        <div
                          v-for="(row, rowIndex) in getDisplayPositionContributionRows(displayItem)"
                          :key="row.id"
                          class="position-stats__breakdown-grid position-stats__breakdown-grid--row"
                        >
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--serial">{{ breakdownRowIndex(rowIndex) }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--source">
                            <span>{{ breakdownSourceLabel(row) }}</span>
                            <button
                              type="button"
                              class="position-stats__breakdown-link-btn"
                              :data-position-stats-tooltip="runtimeSourceJumpTooltip(row)"
                              @click.stop="openRuntimeSourceSettings(row)"
                            >
                              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                                <path d="M10.0002 5H8.2002C7.08009 5 6.51962 5 6.0918 5.21799C5.71547 5.40973 5.40973 5.71547 5.21799 6.0918C5 6.51962 5 7.08009 5 8.2002V15.8002C5 16.9203 5 17.4801 5.21799 17.9079C5.40973 18.2842 5.71547 18.5905 6.0918 18.7822C6.5192 19 7.07899 19 8.19691 19H15.8031C16.921 19 17.48 19 17.9074 18.7822C18.2837 18.5905 18.5905 18.2839 18.7822 17.9076C19 17.4802 19 16.921 19 15.8031V14M20 9V4M20 4H15M20 4L13 11" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                              </svg>
                            </button>
                          </span>
                          <span class="position-stats__breakdown-cell">{{ breakdownAssetClassLabel(row) }}</span>
                          <span class="position-stats__breakdown-cell" :data-position-stats-tooltip="breakdownMarketTypeTooltip(row)">{{ breakdownMarketTypeLabel(row) }}</span>
                          <span class="position-stats__breakdown-cell">
                            <span
                              v-if="breakdownSymbolCopyText(row)"
                              class="position-stats__breakdown-symbol-copy"
                              :data-position-stats-tooltip="breakdownSymbolCopyText(row)"
                              @click.stop="copyBreakdownSymbol(row)"
                            >
                              {{ breakdownSymbolLabel(row) }}
                            </span>
                            <span v-else>{{ breakdownSymbolLabel(row) }}</span>
                          </span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.exposureText, 'exposure').numeric === '--'">--</template>
                            <template v-else>
                              <span
                                v-if="breakdownCellParts(row.exposureText, 'exposure').prefix"
                                class="position-stats__breakdown-sign"
                                :class="`is-${breakdownCellParts(row.exposureText, 'exposure').tone}`"
                              >{{ breakdownCellParts(row.exposureText, 'exposure').prefix }}</span>
                              <span class="position-stats__breakdown-value">{{ breakdownCellParts(row.exposureText, 'exposure').numeric }}</span>
                              <span v-if="breakdownCellParts(row.exposureText, 'exposure').suffix" class="position-stats__breakdown-suffix">{{ breakdownCellParts(row.exposureText, 'exposure').suffix }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.quantityText, 'quantity').numeric === '--'">--</template>
                            <template v-else>
                              <span
                                v-if="breakdownCellParts(row.quantityText, 'quantity').prefix"
                                class="position-stats__breakdown-sign"
                                :class="`is-${breakdownCellParts(row.quantityText, 'quantity').tone}`"
                              >{{ breakdownCellParts(row.quantityText, 'quantity').prefix }}</span>
                              <span class="position-stats__breakdown-value">{{ breakdownCellParts(row.quantityText, 'quantity').numeric }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">{{ row.leverageText }}</span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.pnlText, 'pnl').numeric === '--'">--</template>
                            <template v-else>
                              <span
                                v-if="breakdownCellParts(row.pnlText, 'pnl').prefix"
                                class="position-stats__breakdown-sign is-value-tone"
                                :class="`is-${breakdownCellParts(row.pnlText, 'pnl').tone}`"
                              >{{ breakdownCellParts(row.pnlText, 'pnl').prefix }}</span>
                              <span
                                class="position-stats__breakdown-value is-value-tone"
                                :class="`is-${breakdownCellParts(row.pnlText, 'pnl').tone}`"
                              >{{ breakdownCellParts(row.pnlText, 'pnl').numeric }}</span>
                              <span v-if="breakdownCellParts(row.pnlText, 'pnl').suffix" class="position-stats__breakdown-suffix">{{ breakdownCellParts(row.pnlText, 'pnl').suffix }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.marginText, 'margin').numeric === '--'">--</template>
                            <template v-else>
                              <span class="position-stats__breakdown-value">{{ breakdownCellParts(row.marginText, 'margin').numeric }}</span>
                              <span v-if="breakdownCellParts(row.marginText, 'margin').suffix" class="position-stats__breakdown-suffix">{{ breakdownCellParts(row.marginText, 'margin').suffix }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">{{ row.avgPriceText }}</span>
                          <span class="position-stats__breakdown-cell">{{ breakdownExchangeLabel(row) }}</span>
                          <span class="position-stats__breakdown-cell">{{ row.accountNameLabel }}</span>
                        </div>
                      </template>
                      <template v-if="hasDisplayOpenOrderContributionRows(displayItem)">
                        <div v-if="hasDisplayPositionContributionRows(displayItem)" class="position-stats__breakdown-divider" aria-hidden="true"></div>
                        <div class="position-stats__breakdown-grid position-stats__breakdown-grid--header">
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header position-stats__breakdown-cell--serial">{{ $t('ui.app.text.position_stats_breakdown_serial') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_source_type') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_asset_class') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_market_type') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_symbol') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header" :data-position-stats-tooltip="$t('ui.app.text.position_stats_breakdown_unit_u_tooltip')">{{ $t(breakdownExposureHeaderKey(displayItem)) }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_quantity') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_leverage') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header" :data-position-stats-tooltip="$t('ui.app.text.position_stats_breakdown_unit_u_tooltip')">{{ $t('ui.app.text.position_stats_breakdown_pnl') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header" :data-position-stats-tooltip="$t('ui.app.text.position_stats_breakdown_unit_u_tooltip')">{{ $t('ui.app.text.position_stats_breakdown_margin') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_avg_price') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_exchange') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_account') }}</span>
                        </div>
                        <div
                          v-for="(row, rowIndex) in getDisplayOpenOrderContributionRows(displayItem)"
                          :key="row.id"
                          class="position-stats__breakdown-grid position-stats__breakdown-grid--row"
                        >
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--serial">{{ breakdownRowIndex(rowIndex, getDisplayPositionContributionRows(displayItem).length) }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--source">
                            <span>{{ breakdownSourceLabel(row) }}</span>
                            <button
                              type="button"
                              class="position-stats__breakdown-link-btn"
                              :data-position-stats-tooltip="runtimeSourceJumpTooltip(row)"
                              @click.stop="openRuntimeSourceSettings(row)"
                            >
                              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                                <path d="M10.0002 5H8.2002C7.08009 5 6.51962 5 6.0918 5.21799C5.71547 5.40973 5.40973 5.71547 5.21799 6.0918C5 6.51962 5 7.08009 5 8.2002V15.8002C5 16.9203 5 17.4801 5.21799 17.9079C5.40973 18.2842 5.71547 18.5905 6.0918 18.7822C6.5192 19 7.07899 19 8.19691 19H15.8031C16.921 19 17.48 19 17.9074 18.7822C18.2837 18.5905 18.5905 18.2839 18.7822 17.9076C19 17.4802 19 16.921 19 15.8031V14M20 9V4M20 4H15M20 4L13 11" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                              </svg>
                            </button>
                          </span>
                          <span class="position-stats__breakdown-cell">{{ breakdownAssetClassLabel(row) }}</span>
                          <span class="position-stats__breakdown-cell" :data-position-stats-tooltip="breakdownMarketTypeTooltip(row)">{{ breakdownMarketTypeLabel(row) }}</span>
                          <span class="position-stats__breakdown-cell">
                            <span
                              v-if="breakdownSymbolCopyText(row)"
                              class="position-stats__breakdown-symbol-copy"
                              :data-position-stats-tooltip="breakdownSymbolCopyText(row)"
                              @click.stop="copyBreakdownSymbol(row)"
                            >
                              {{ breakdownSymbolLabel(row) }}
                            </span>
                            <span v-else>{{ breakdownSymbolLabel(row) }}</span>
                          </span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.exposureText, 'exposure').numeric === '--'">--</template>
                            <template v-else>
                              <span
                                v-if="breakdownCellParts(row.exposureText, 'exposure').prefix"
                                class="position-stats__breakdown-sign"
                                :class="`is-${breakdownCellParts(row.exposureText, 'exposure').tone}`"
                              >{{ breakdownCellParts(row.exposureText, 'exposure').prefix }}</span>
                              <span class="position-stats__breakdown-value">{{ breakdownCellParts(row.exposureText, 'exposure').numeric }}</span>
                              <span v-if="breakdownCellParts(row.exposureText, 'exposure').suffix" class="position-stats__breakdown-suffix">{{ breakdownCellParts(row.exposureText, 'exposure').suffix }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.quantityText, 'quantity').numeric === '--'">--</template>
                            <template v-else>
                              <span
                                v-if="breakdownCellParts(row.quantityText, 'quantity').prefix"
                                class="position-stats__breakdown-sign"
                                :class="`is-${breakdownCellParts(row.quantityText, 'quantity').tone}`"
                              >{{ breakdownCellParts(row.quantityText, 'quantity').prefix }}</span>
                              <span class="position-stats__breakdown-value">{{ breakdownCellParts(row.quantityText, 'quantity').numeric }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">{{ row.leverageText }}</span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.pnlText, 'pnl').numeric === '--'">--</template>
                            <template v-else>
                              <span
                                v-if="breakdownCellParts(row.pnlText, 'pnl').prefix"
                                class="position-stats__breakdown-sign is-value-tone"
                                :class="`is-${breakdownCellParts(row.pnlText, 'pnl').tone}`"
                              >{{ breakdownCellParts(row.pnlText, 'pnl').prefix }}</span>
                              <span
                                class="position-stats__breakdown-value is-value-tone"
                                :class="`is-${breakdownCellParts(row.pnlText, 'pnl').tone}`"
                              >{{ breakdownCellParts(row.pnlText, 'pnl').numeric }}</span>
                              <span v-if="breakdownCellParts(row.pnlText, 'pnl').suffix" class="position-stats__breakdown-suffix">{{ breakdownCellParts(row.pnlText, 'pnl').suffix }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.marginText, 'margin').numeric === '--'">--</template>
                            <template v-else>
                              <span class="position-stats__breakdown-value">{{ breakdownCellParts(row.marginText, 'margin').numeric }}</span>
                              <span v-if="breakdownCellParts(row.marginText, 'margin').suffix" class="position-stats__breakdown-suffix">{{ breakdownCellParts(row.marginText, 'margin').suffix }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">{{ row.avgPriceText }}</span>
                          <span class="position-stats__breakdown-cell">{{ breakdownExchangeLabel(row) }}</span>
                          <span class="position-stats__breakdown-cell">{{ row.accountNameLabel }}</span>
                        </div>
                      </template>
                      <template v-if="hasDisplayCustomContributionRows(displayItem)">
                        <div v-if="hasDisplayPositionContributionRows(displayItem) || hasDisplayOpenOrderContributionRows(displayItem)" class="position-stats__breakdown-divider" aria-hidden="true"></div>
                        <div class="position-stats__breakdown-grid position-stats__breakdown-grid--header">
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header position-stats__breakdown-cell--serial">{{ $t('ui.app.text.position_stats_breakdown_serial') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_source_type') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_asset_class') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_market_type') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_symbol') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header" :data-position-stats-tooltip="$t('ui.app.text.position_stats_breakdown_unit_u_tooltip')">{{ $t(breakdownExposureHeaderKey(displayItem)) }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_quantity') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_leverage') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header" :data-position-stats-tooltip="$t('ui.app.text.position_stats_breakdown_unit_u_tooltip')">{{ $t('ui.app.text.position_stats_breakdown_pnl') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header" :data-position-stats-tooltip="$t('ui.app.text.position_stats_breakdown_unit_u_tooltip')">{{ $t('ui.app.text.position_stats_breakdown_margin') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header">{{ $t('ui.app.text.position_stats_breakdown_avg_price') }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--header position-stats__breakdown-cell--span-2">{{ $t('ui.app.text.position_stats_breakdown_remark') }}</span>
                        </div>
                        <button
                          v-for="(row, rowIndex) in getDisplayCustomContributionRows(displayItem)"
                          :key="row.id"
                          type="button"
                          class="position-stats__breakdown-grid position-stats__breakdown-grid--row position-stats__breakdown-grid--custom-row"
                          @click.stop="jumpToCustomContributionItem(row.itemId)"
                        >
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--serial">{{ breakdownRowIndex(rowIndex, getDisplayPositionContributionRows(displayItem).length + getDisplayOpenOrderContributionRows(displayItem).length) }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--source">
                            <span>{{ breakdownSourceLabel(row) }}</span>
                            <span
                              class="position-stats__breakdown-link-btn position-stats__breakdown-link-btn--static"
                              :data-position-stats-tooltip="$t('ui.app.text.position_stats_breakdown_custom_jump_tooltip')"
                              aria-hidden="true"
                            >
                              <svg viewBox="0 0 24 24" fill="none">
                                <path d="M10.0002 5H8.2002C7.08009 5 6.51962 5 6.0918 5.21799C5.71547 5.40973 5.40973 5.71547 5.21799 6.0918C5 6.51962 5 7.08009 5 8.2002V15.8002C5 16.9203 5 17.4801 5.21799 17.9079C5.40973 18.2842 5.71547 18.5905 6.0918 18.7822C6.5192 19 7.07899 19 8.19691 19H15.8031C16.921 19 17.48 19 17.9074 18.7822C18.2837 18.5905 18.5905 18.2839 18.7822 17.9076C19 17.4802 19 16.921 19 15.8031V14M20 9V4M20 4H15M20 4L13 11" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                              </svg>
                            </span>
                          </span>
                          <span class="position-stats__breakdown-cell">{{ breakdownAssetClassLabel(row) }}</span>
                          <span class="position-stats__breakdown-cell" :data-position-stats-tooltip="breakdownMarketTypeTooltip(row)">{{ breakdownMarketTypeLabel(row) }}</span>
                          <span class="position-stats__breakdown-cell">
                            <span
                              v-if="breakdownSymbolCopyText(row)"
                              class="position-stats__breakdown-symbol-copy"
                              :data-position-stats-tooltip="breakdownSymbolCopyText(row)"
                              @click.stop="copyBreakdownSymbol(row)"
                            >
                              {{ breakdownSymbolLabel(row) }}
                            </span>
                            <span v-else>{{ breakdownSymbolLabel(row) }}</span>
                          </span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.exposureText, 'exposure').numeric === '--'">--</template>
                            <template v-else>
                              <span
                                v-if="breakdownCellParts(row.exposureText, 'exposure').prefix"
                                class="position-stats__breakdown-sign"
                                :class="`is-${breakdownCellParts(row.exposureText, 'exposure').tone}`"
                              >{{ breakdownCellParts(row.exposureText, 'exposure').prefix }}</span>
                              <span class="position-stats__breakdown-value">{{ breakdownCellParts(row.exposureText, 'exposure').numeric }}</span>
                              <span v-if="breakdownCellParts(row.exposureText, 'exposure').suffix" class="position-stats__breakdown-suffix">{{ breakdownCellParts(row.exposureText, 'exposure').suffix }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.quantityText, 'quantity').numeric === '--'">--</template>
                            <template v-else>
                              <span
                                v-if="breakdownCellParts(row.quantityText, 'quantity').prefix"
                                class="position-stats__breakdown-sign"
                                :class="`is-${breakdownCellParts(row.quantityText, 'quantity').tone}`"
                              >{{ breakdownCellParts(row.quantityText, 'quantity').prefix }}</span>
                              <span class="position-stats__breakdown-value">{{ breakdownCellParts(row.quantityText, 'quantity').numeric }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">{{ row.leverageText }}</span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.pnlText, 'pnl').numeric === '--'">--</template>
                            <template v-else>
                              <span
                                v-if="breakdownCellParts(row.pnlText, 'pnl').prefix"
                                class="position-stats__breakdown-sign is-value-tone"
                                :class="`is-${breakdownCellParts(row.pnlText, 'pnl').tone}`"
                              >{{ breakdownCellParts(row.pnlText, 'pnl').prefix }}</span>
                              <span
                                class="position-stats__breakdown-value is-value-tone"
                                :class="`is-${breakdownCellParts(row.pnlText, 'pnl').tone}`"
                              >{{ breakdownCellParts(row.pnlText, 'pnl').numeric }}</span>
                              <span v-if="breakdownCellParts(row.pnlText, 'pnl').suffix" class="position-stats__breakdown-suffix">{{ breakdownCellParts(row.pnlText, 'pnl').suffix }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">
                            <template v-if="breakdownCellParts(row.marginText, 'margin').numeric === '--'">--</template>
                            <template v-else>
                              <span class="position-stats__breakdown-value">{{ breakdownCellParts(row.marginText, 'margin').numeric }}</span>
                              <span v-if="breakdownCellParts(row.marginText, 'margin').suffix" class="position-stats__breakdown-suffix">{{ breakdownCellParts(row.marginText, 'margin').suffix }}</span>
                            </template>
                          </span>
                          <span class="position-stats__breakdown-cell">{{ row.avgPriceText }}</span>
                          <span class="position-stats__breakdown-cell position-stats__breakdown-cell--span-2">{{ row.remarkLabel }}</span>
                        </button>
                      </template>
                    </div>
                  </div>
                </div>
              </template>

              <template v-else>
                <div class="position-stats__item-row position-stats__item-row--top">
                  <div class="position-stats__item-name">
                    <span class="position-stats__item-name-main" :data-position-stats-tooltip="displayItem.displayName">{{ displayItem.displayName }}</span>
                    <span v-if="displayItem.displayRemark" class="position-stats__item-remark">
                      {{ displayItem.displayRemark }}
                    </span>
                  </div>
                  <div class="position-stats__item-top-actions">
                    <div class="position-stats__tags" :class="{ 'position-stats__tags--single-line': isPredictionMarketDisplayItem(displayItem) }">
                      <template v-for="(tag, tagIndex) in displayItem.tags" :key="`${displayItem.id}-${tag}`">
                        <button
                          v-if="isDisplayItemCopyableSymbolTag(displayItem, tag, tagIndex)"
                          type="button"
                          class="position-stats__tag position-stats__tag--copyable"
                          :data-position-stats-tooltip="displayItemTagTooltip(displayItem, tag, tagIndex)"
                          @click.stop="copyDisplayItemSymbolTag(displayItem, tag, tagIndex)"
                        >
                          {{ displayItemTagText(displayItem, tag, tagIndex) }}
                        </button>
                        <span v-else class="position-stats__tag" :data-position-stats-tooltip="displayItemTagTooltip(displayItem, tag, tagIndex)">
                          {{ displayItemTagText(displayItem, tag, tagIndex) }}
                        </span>
                      </template>
                    </div>
                  </div>
                </div>

                <div class="position-stats__item-row position-stats__item-row--bottom">
                  <div class="position-stats__metrics-line">
                    <button
                      type="button"
                      class="position-stats__freshness-btn position-stats__custom-binding-btn"
                      :class="[
                        `is-${customBindingFreshness(displayItem).toLowerCase()}`,
                        { 'is-unbound': !hasCustomPriceBinding(displayItem) },
                      ]"
                      :data-position-stats-tooltip="resolveCustomTooltip(displayItem)"
                      :disabled="isMapFlag(bindingSavingMap, displayItem.id)"
                      @click.stop="handleCustomFreshnessClick(displayItem, $event)"
                    >
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <circle class="wifi-dot" cx="18.728" cy="18.728" r="1.637"></circle>
                        <path class="wifi-arc wifi-arc-1" d="M13.818 19.363a5.552 5.552 0 0 1 5.546-5.545"></path>
                        <path class="wifi-arc wifi-arc-2" d="M7.909 20.363a10.467 10.467 0 0 1 10.455-10.454"></path>
                        <path class="wifi-arc wifi-arc-3" d="M3 19.363A17.384 17.384 0 0 1 19.364 3"></path>
                        <path class="wifi-x" d="M7 7 17 17M17 7 7 17"></path>
                      </svg>
                    </button>
                    <span v-for="metricItem in displayItem.metricItems" :key="`${displayItem.id}-${metricItem.key}`" class="position-stats__metric-chip">
                      {{ $t(metricItem.labelKey) }} {{ metricItem.value }}
                    </span>
                  </div>
                  <div class="position-stats__item-meta">
                    <div v-if="hasUpdatedAt(displayItem)" class="position-stats__updated-at">
                      <span class="position-stats__updated-at-label">{{ $t('ui.app.text.position_stats_updated_at_label') }}</span>
                      <span class="position-stats__updated-at-value">
                        {{ updatedAtTimeText(displayItem) }}
                      </span>
                    </div>
                    <div class="position-stats__source-label">
                      {{ displayItemSourceLabel(displayItem) }}
                    </div>
                  </div>
                </div>
              </template>
            </div>
            </div>
          </div>
        </Transition>
        <div
          v-if="isHiddenSmallSection(section)"
          class="position-stats__account-selector-warning position-stats__small-assets-guidance"
        >
          <div>{{ $t('ui.app.text.position_stats_small_assets_subscription_hint') }}</div>
          <div v-for="reference in SMALL_ASSET_CONVERSION_REFERENCES" :key="reference.url">
            {{ $t(reference.textKey) }}
            <button
              type="button"
              class="position-stats__breakdown-link-btn position-stats__small-assets-reference-btn"
              :aria-label="$t(reference.labelKey)"
              :data-position-stats-tooltip="$t(reference.labelKey)"
              @click="openSmallAssetConversionReference(reference)"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M10.0002 5H8.2002C7.08009 5 6.51962 5 6.0918 5.21799C5.71547 5.40973 5.40973 5.71547 5.21799 6.0918C5 6.51962 5 7.08009 5 8.2002V15.8002C5 16.9203 5 17.4801 5.21799 17.9079C5.40973 18.2842 5.71547 18.5905 6.0918 18.7822C6.5192 19 7.07899 19 8.19691 19H15.8031C16.921 19 17.48 19 17.9074 18.7822C18.2837 18.5905 18.5905 18.2839 18.7822 17.9076C19 17.4802 19 16.921 19 15.8031V14M20 9V4M20 4H15M20 4L13 11" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
              </svg>
            </button>
          </div>
          <div>{{ $t('ui.app.text.position_stats_small_assets_reference_notice') }}</div>
        </div>
      </section>
    </div>

    <section v-if="runtimeLoading && !displaySections.length" class="trade-panel position-stats__loading">
      {{ $t('ui.app.text.position_stats_loading') }}
    </section>
    <section v-else-if="!hasDisplayItems && !runtimeLoading" class="trade-panel position-stats__loading">
      {{ $t('ui.app.text.position_stats_empty') }}
    </section>
    <Teleport to="body">
      <div
        v-if="positionStatsTooltip.visible"
        class="position-stats__custom-tooltip"
        :style="{
          left: `${positionStatsTooltip.left}px`,
          top: `${positionStatsTooltip.top}px`,
        }"
        @pointerenter="handlePositionStatsTooltipEnter"
        @pointerleave="handlePositionStatsTooltipLeave"
      >
        {{ positionStatsTooltip.text }}
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.position-stats {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.position-stats__custom-tooltip {
  position: fixed;
  z-index: var(--z-floating-tooltip, 2147483000);
  max-width: min(320px, calc(100vw - 20px));
  min-width: 76px;
  padding: 6px 8px;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-segment);
  color: var(--text-primary);
  font-size: 11px;
  line-height: 1.35;
  white-space: pre-line;
  overflow-wrap: anywhere;
  word-break: break-word;
  text-align: left;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.18);
  pointer-events: auto;
  user-select: text;
  transform: translateY(-100%);
}

.position-stats__account-selector-panel {
  padding: 12px 5px 5px 10px;
}

.position-stats__account-selector {
  width: 100%;
}

.position-stats__connection-notices {
  display: flex;
  flex-direction: column;
  gap: 5px;
  width: 100%;
  margin-top: 8px;
}

.position-stats__connection-notice-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-width: 0;
}

.position-stats__connection-notice-message {
  flex: 1 1 auto;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 3px;
  min-width: 0;
  color: color-mix(in srgb, var(--accent-red) 88%, var(--text-primary) 12%);
  font-size: 12px;
  font-weight: 700;
  line-height: 18px;
  overflow-wrap: anywhere;
}

.position-stats__connection-notice-page {
  color: var(--text-primary);
}

.position-stats__connection-notice-jump-btn {
  flex: 0 0 auto;
  margin: 0 1px;
  color: color-mix(in srgb, var(--accent-red) 68%, var(--accent-gold) 32%);
}

.position-stats__connection-notice-actions {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 5px;
}

.position-stats__connection-notice-action {
  min-width: 0;
  height: 18px;
  padding: 0 7px;
  border: 1px solid color-mix(in srgb, var(--border-color) 78%, transparent);
  border-radius: 999px;
  background: color-mix(in srgb, var(--bg-input) 72%, transparent);
  color: var(--text-secondary);
  font-size: 10px;
  font-weight: 700;
  line-height: 16px;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color 0.16s ease,
    border-color 0.16s ease,
    color 0.16s ease,
    transform 0.12s ease,
    opacity 0.16s ease;
}

.position-stats__connection-notice-action:hover:not(:disabled) {
  color: #fff;
  transform: translateY(-1px);
}

.position-stats__connection-notice-action--connect:hover:not(:disabled) {
  border-color: color-mix(in srgb, var(--accent-green) 82%, transparent);
  background: color-mix(in srgb, var(--accent-green) 78%, #0b1411 22%);
}

.position-stats__connection-notice-action--ignore:hover:not(:disabled) {
  border-color: color-mix(in srgb, var(--accent-red) 82%, transparent);
  background: color-mix(in srgb, var(--accent-red) 78%, #17080b 22%);
}

.position-stats__connection-notice-action:disabled {
  opacity: 0.55;
  cursor: wait;
  transform: none;
}

.position-stats__account-selector-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  min-height: 18px;
  margin-top: 2px;
}

.position-stats__connection-notices + .position-stats__account-selector-footer {
  margin-top: 9px;
}

.position-stats__account-selector-warning {
  flex: 1 1 auto;
  min-width: 0;
  color: color-mix(in srgb, var(--text-secondary) 34%, transparent);
  font-size: 11px;
  line-height: 1.35;
  text-align: left;
  overflow-wrap: anywhere;
  transition: color 0.18s ease;
}

.position-stats__account-selector-footer:hover .position-stats__account-selector-warning,
.position-stats__account-selector-footer:focus-within .position-stats__account-selector-warning,
.position-stats__small-assets-guidance:hover,
.position-stats__small-assets-guidance:focus-within {
  color: var(--text-primary);
}

.position-stats__small-assets-guidance {
  margin-top: 100px;
  line-height: 20px;
}

.position-stats__small-assets-reference-btn {
  margin-top: 2px;
  vertical-align: top;
}

.position-stats__visual-toggle-btn {
  flex: 0 0 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 18px;
  padding: 0;
  border: none;
  background: transparent;
  color: #8b949e;
  cursor: pointer;
  appearance: none;
  -webkit-appearance: none;
  transition:
    color 0.18s ease,
    transform 0.18s ease,
    opacity 0.18s ease;
}

.position-stats__visual-toggle-btn svg {
  display: block;
  width: 17px;
  height: 15px;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.position-stats__visual-toggle-btn:hover:not(:disabled),
.position-stats__visual-toggle-btn:focus-visible {
  color: #9aa4b2;
  transform: scale(1.05);
  outline: none;
}

.position-stats__visual-toggle-btn:disabled {
  cursor: not-allowed;
  opacity: 0.48;
}

.position-stats__account-selector-empty,
.position-stats__runtime-error,
.position-stats__loading {
  font-size: 12px;
  color: var(--text-secondary);
}

.position-stats__runtime-error {
  margin-top: 10px;
  color: var(--accent-red);
}

.position-stats__visual-panel {
  min-height: 369px;
  padding: 8px 14px 8px;
  overflow: visible;
}

.position-stats__equity-snapshot-panel {
  padding: 14px;
  overflow: visible;
}

.position-stats__sections,
.position-stats__items {
  display: flex;
  flex-direction: column;
}

.position-stats__sections {
  gap: 18px;
}

.position-stats__items {
  gap: 12px;
}

.position-stats-section-items-enter-active,
.position-stats-section-items-leave-active {
  transition:
    height 0.28s cubic-bezier(0.22, 1, 0.36, 1),
    opacity 0.2s ease,
    transform 0.28s cubic-bezier(0.22, 1, 0.36, 1);
  will-change: height, opacity, transform;
}

.position-stats-section-items-leave-active {
  transition-duration: 0.22s;
}

.position-stats__section {
  position: relative;
  padding: 8px 6px;
  border: 1px dashed transparent;
  border-radius: 14px;
  transition: border-color 0.18s ease, background-color 0.18s ease;
}

.position-stats__sections.is-dragging .position-stats__section {
  border-color: rgba(148, 163, 184, 0.18);
  background: rgba(148, 163, 184, 0.03);
}

.position-stats__sections.is-section-dragging .position-stats__section {
  border-color: rgba(148, 163, 184, 0.16);
  background: rgba(148, 163, 184, 0.025);
}

.position-stats__section.is-drag-target {
  border-color: var(--accent-gold);
  background: rgba(255, 184, 0, 0.07);
}

.position-stats__section.is-section-dragging {
  opacity: 0.64;
}

.position-stats__section::after {
  content: '';
  position: absolute;
  left: 6px;
  right: 6px;
  height: 2px;
  border-radius: 999px;
  background: transparent;
  opacity: 0;
  pointer-events: none;
}

.position-stats__section.has-section-drop-indicator-before::after {
  top: -10px;
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
  opacity: 1;
}

.position-stats__section.has-section-drop-indicator-after::after {
  bottom: -10px;
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
  opacity: 1;
}

.position-stats__section-header {
  display: grid;
  grid-template-columns: 10px minmax(0, 1fr) auto;
  gap: 5px;
  align-items: start;
  margin-bottom: 10px;
}

.position-stats__section.is-collapsed .position-stats__section-header {
  margin-bottom: 0;
}

.position-stats__section-leading-actions {
  display: grid;
  grid-template-rows: 10px 10px;
  gap: 4px;
  width: 10px;
  height: 24px;
  align-self: start;
}

.position-stats__section-leading-actions.is-single-action,
.position-stats__section.is-hidden-small-section .position-stats__section-leading-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 24px;
}

.position-stats__section-leading-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 10px;
  height: 10px;
  padding: 0;
  border: none;
  border-radius: 2px;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.position-stats__section-leading-btn:hover:not(:disabled) {
  color: var(--accent-gold);
  background: rgba(148, 163, 184, 0.1);
}

.position-stats__section-leading-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.position-stats__section-drag-btn {
  display: grid;
  grid-template-columns: repeat(2, 2px);
  grid-template-rows: repeat(2, 2px);
  place-content: center;
  place-items: center;
  gap: 2px;
  cursor: grab;
  transform: translateY(1px);
}

.position-stats__section-drag-dot {
  display: block;
  width: 2px;
  height: 2px;
  border-radius: 999px;
  background: currentColor;
}

.position-stats__section-collapse-btn svg {
  width: 8px;
  height: 8px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
  transition: transform 0.16s ease;
}

.position-stats__section-collapse-btn.is-collapsed svg {
  transform: rotate(-90deg);
}

.position-stats__section-title-block {
  position: relative;
  display: flex;
  align-items: center;
  min-height: 24px;
  padding-left: 4px;
}

.position-stats__section-side {
  display: flex;
  align-items: flex-start;
  justify-content: flex-end;
  gap: 10px;
  min-width: 0;
}

.position-stats__section-stats {
  display: grid;
  grid-template-rows: repeat(2, 10px);
  gap: 4px;
  align-content: start;
  min-height: 24px;
  padding-top: 1px;
}

.position-stats__section-stats-line {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  color: var(--text-tertiary);
  font-size: 9px;
  line-height: 1;
  white-space: nowrap;
}

.position-stats__section-title,
.position-stats__section-title-input {
  color: var(--text-primary);
  font-size: 20px;
  font-weight: 700;
  line-height: 1.2;
}

.position-stats__section-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.position-stats__section-title-info-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  height: 14px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  cursor: help;
}

.position-stats__section-title-info-btn svg {
  width: 12px;
  height: 12px;
}

.position-stats__section-title-info-btn:hover,
.position-stats__section-title-info-btn:focus-visible {
  color: var(--accent-gold);
}

.position-stats__section.is-custom-section .position-stats__section-title {
  color: var(--text-secondary);
}

.position-stats__section.is-hidden-small-section .position-stats__section-title {
  color: var(--text-secondary);
}

.position-stats__section-title-input {
  width: 100%;
  height: 24px;
  border: none;
  background: transparent;
  outline: none;
  padding: 0;
}

.position-stats__section-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  align-items: flex-start;
  padding-right: 2px;
  flex-wrap: nowrap;
}

.position-stats__icon-btn,
.position-stats__mini-btn,
.position-stats__drag-btn,
.position-stats__check-btn,
.position-stats__inline-refresh-btn,
.position-stats__freshness-btn {
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.position-stats__icon-btn {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  font-size: 20px;
  line-height: 1;
}

.position-stats__mini-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border-radius: 0;
}

.position-stats__mini-btn svg {
  display: block;
  width: 17px;
  height: 17px;
  fill: none;
}

.position-stats__mini-btn:hover {
  color: var(--accent-gold);
}

.position-stats__confirm-section-title-btn {
  color: var(--accent-green);
}

.position-stats__confirm-section-title-btn:hover:not(:disabled) {
  color: var(--accent-gold);
}

.position-stats__delete-section-btn:hover {
  color: var(--accent-red);
}

.position-stats__confirm-section-title-btn path {
  fill: none;
  stroke: currentColor;
  stroke-width: 2.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.position-stats__expand-controls-btn svg {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.95;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.position-stats__expand-controls-btn svg.position-stats__expand-controls-btn-icon--active {
  width: 16.5px;
  height: 16.5px;
  fill: currentColor;
  stroke: none;
}

.position-stats__expand-controls-btn.is-active,
.position-stats__expand-controls-btn.is-active:hover:not(:disabled) {
  color: var(--text-secondary);
}

.position-stats__item {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 0;
  gap: 0;
  align-items: stretch;
  transition: grid-template-columns 0.24s ease, gap 0.24s ease;
}

.position-stats__section.is-controls-expanded .position-stats__item {
  grid-template-columns: minmax(0, 1fr) 22px;
  gap: 6px;
}

.position-stats__item::after {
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

.position-stats__item.has-drop-indicator-before::after {
  top: -7px;
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
  opacity: 1;
}

.position-stats__item.has-drop-indicator-after::after {
  bottom: -7px;
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
  opacity: 1;
}

.position-stats__item-left {
  grid-column: 2;
  grid-row: 1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  align-self: start;
  height: 52px;
  padding: 4px 0;
  gap: 2px;
  align-items: center;
  overflow: hidden;
  opacity: 0;
  pointer-events: none;
  transform: translateX(4px);
  transition: opacity 0.16s ease, transform 0.2s ease;
}

.position-stats__section.is-controls-expanded .position-stats__item-left {
  opacity: 1;
  pointer-events: auto;
  transform: translateX(0);
}

.position-stats__drag-btn {
  display: grid;
  grid-template-columns: repeat(2, 4px);
  grid-template-rows: repeat(2, 4px);
  place-content: center;
  place-items: center;
  gap: 5px;
  width: 22px;
  height: 22px;
  padding: 0;
  cursor: grab;
}

.position-stats__drag-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.position-stats__drag-dot {
  display: block;
  width: 4px;
  height: 4px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.78);
}

.position-stats__check-btn {
  appearance: none;
  width: 18px;
  height: 18px;
  border: 1px solid var(--border-color);
  border-radius: 7px;
  background: var(--bg-input);
}

.position-stats__check-btn.is-checked {
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'%3E%3Cpath fill='none' stroke='%2322c55e' stroke-linecap='round' stroke-linejoin='round' stroke-width='2.8' d='M3.2 9.3 7.2 13.2 14.8 4.9'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: center;
  background-size: 14px 14px;
}

.position-stats__check-btn.is-checked:hover:not(:disabled) {
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'%3E%3Cpath fill='none' stroke='%2322c55e' stroke-linecap='round' stroke-linejoin='round' stroke-width='2.8' d='M3.2 9.3 7.2 13.2 14.8 4.9'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: center;
  background-size: 14px 14px;
}

.position-stats__section-check-btn {
  position: relative;
}

.position-stats__section-check-btn.is-checked {
  background-image: none;
}

.position-stats__section-check-btn.is-checked::after {
  content: '';
  position: absolute;
  inset: 0;
  background-color: var(--accent-gold);
  -webkit-mask-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'%3E%3Cpath fill='none' stroke='%23000' stroke-linecap='round' stroke-linejoin='round' stroke-width='2.8' d='M3.2 9.3 7.2 13.2 14.8 4.9'/%3E%3C/svg%3E");
  mask-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'%3E%3Cpath fill='none' stroke='%23000' stroke-linecap='round' stroke-linejoin='round' stroke-width='2.8' d='M3.2 9.3 7.2 13.2 14.8 4.9'/%3E%3C/svg%3E");
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
  -webkit-mask-size: 14px 14px;
  mask-size: 14px 14px;
}

.position-stats__item-card {
  grid-column: 1;
  grid-row: 1;
  position: relative;
  min-height: 52px;
  padding: 2px 11px 2px 13px;
  border: 1px solid var(--border-color);
  border-radius: 11px;
  background: var(--bg-header);
  overflow: hidden;
}

.position-stats__item-card.is-editing {
  border-color: color-mix(in srgb, var(--accent-gold) 72%, var(--border-color));
  box-shadow:
    0 0 0 1px color-mix(in srgb, var(--accent-gold) 44%, transparent),
    0 0 22px color-mix(in srgb, var(--accent-gold) 30%, transparent);
}

.position-stats__item-card.is-binding-expanded {
  background: var(--bg-header);
}

.position-stats__item-card.is-jump-highlighted {
  box-shadow:
    inset 0 0 0 1px color-mix(in srgb, var(--accent-gold) 88%, transparent),
    0 0 0 1px color-mix(in srgb, var(--accent-gold) 48%, transparent),
    0 0 18px color-mix(in srgb, var(--accent-gold) 22%, transparent);
}

.position-stats__item-card.is-binding-expanded .position-stats__item-row--top,
.position-stats__item-card.is-binding-expanded .position-stats__item-row--bottom {
  filter: brightness(0.62);
}

:global([data-theme='light']) .position-stats__item-card.is-binding-expanded .position-stats__item-row--top,
:global([data-theme='light']) .position-stats__item-card.is-binding-expanded .position-stats__item-row--bottom {
  filter: none;
}

.position-stats__item-stripe {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 4px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.position-stats__item-stripe-segment {
  flex: 0 0 auto;
  min-height: 1px;
}

.position-stats__item-stripe-segment {
  background: var(--holding-color);
}

.position-stats__item-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  min-width: 0;
}

.position-stats__item-row--top {
  min-height: 26px;
  align-items: center;
  margin-bottom: 4px;
}

.position-stats__item-row--bottom {
  min-height: 14px;
  align-items: center;
  justify-content: flex-start;
}

.position-stats__item-header {
  margin: -2px -11px 0 -13px;
  padding: 2px 11px 2px 13px;
  border-radius: 10px 10px 0 0;
  cursor: pointer;
  outline: none;
  background: var(--bg-header);
  transition: background-color 0.18s ease;
}

.position-stats__item-header:hover,
.position-stats__item-header:focus-visible {
  background: rgba(148, 163, 184, 0.05);
}

.position-stats__item-header.is-expanded {
  padding-bottom: 8px;
}

.position-stats__item-name {
  flex: 1 1 auto;
  display: flex;
  flex-wrap: nowrap;
  align-items: center;
  min-height: 26px;
  min-width: 0;
  overflow: hidden;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.25;
}

.position-stats__item-name-main,
.position-stats__item-remark {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.position-stats__item-name-main {
  flex: 0 1 auto;
}

.position-stats__item-remark {
  flex: 0 1 auto;
  margin-left: 2ch;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-secondary);
}

.position-stats__item-top-actions,
.position-stats__tags,
.position-stats__metrics-line {
  display: flex;
  align-items: center;
  min-width: 0;
}

.position-stats__item-top-actions {
  flex: 0 0 auto;
  justify-content: flex-end;
  gap: 8px;
}

.position-stats__item-top-meta {
  color: var(--text-tertiary);
  font-size: 9px;
  line-height: 1;
  white-space: nowrap;
}

.position-stats__item-top-meta-value {
  color: inherit;
}

.position-stats__item-header.is-expanded .position-stats__item-top-meta-value {
  color: var(--text-primary);
}

.position-stats__tags {
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 6px;
}

.position-stats__tags--single-line {
  flex: 0 0 auto;
  flex-wrap: nowrap;
  white-space: nowrap;
}

.position-stats__tags--single-line .position-stats__tag {
  max-width: 92px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.position-stats__tags--editing {
  flex: 1 1 auto;
  flex-wrap: nowrap;
  overflow: hidden;
}

.position-stats__tag {
  display: inline-flex;
  align-items: center;
  min-height: 17px;
  padding: 0 7px;
  border-radius: 999px;
  border: 1px solid rgba(148, 163, 184, 0.22);
  background: rgba(148, 163, 184, 0.08);
  color: var(--text-secondary);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.04em;
}

.position-stats__tag.is-clickable {
  cursor: pointer;
}

.position-stats__tag.is-locked,
.position-stats__tag:disabled {
  cursor: not-allowed;
  opacity: 0.78;
}

.position-stats__tag--copyable {
  appearance: none;
  cursor: pointer;
}

.position-stats__tag--copyable:hover,
.position-stats__tag--copyable:focus-visible {
  border-color: var(--accent-gold);
  color: var(--text-primary);
  outline: none;
}

.position-stats__metrics-line {
  flex-wrap: wrap;
  gap: 4px 8px;
}

.position-stats__metric-chip {
  display: inline-flex;
  align-items: center;
  min-height: 13px;
  font-size: 10px;
  line-height: 1.2;
  color: var(--text-primary);
  white-space: nowrap;
}

.position-stats__metric-chip + .position-stats__metric-chip {
  margin-left: 24px;
}

.position-stats__metric-chip-label,
.position-stats__metric-chip-suffix,
.position-stats__breakdown-value,
.position-stats__breakdown-suffix {
  color: inherit;
}

.position-stats__metric-chip-label {
  margin-right: 1ch;
}

.position-stats__metric-chip-suffix {
  margin-left: 1ch;
}

.position-stats__metric-chip-sign.is-positive,
.position-stats__metric-chip-value.is-positive.is-value-tone,
.position-stats__breakdown-sign.is-positive,
.position-stats__breakdown-value.is-positive.is-value-tone {
  color: var(--accent-green);
}

.position-stats__metric-chip-sign.is-negative,
.position-stats__metric-chip-value.is-negative.is-value-tone,
.position-stats__breakdown-sign.is-negative,
.position-stats__breakdown-value.is-negative.is-value-tone {
  color: var(--accent-red);
}

.position-stats__metric-chip-sign:not(.is-value-tone),
.position-stats__breakdown-sign:not(.is-value-tone) {
  font-weight: 700;
}

:global([data-theme='dark']) .position-stats__metric-chip-sign.is-positive:not(.is-value-tone),
:global([data-theme='hyperliquid']) .position-stats__metric-chip-sign.is-positive:not(.is-value-tone),
:global([data-theme='dark']) .position-stats__breakdown-sign.is-positive:not(.is-value-tone),
:global([data-theme='hyperliquid']) .position-stats__breakdown-sign.is-positive:not(.is-value-tone) {
  color: color-mix(in srgb, var(--accent-green) 76%, #9dff72 24%);
}

:global([data-theme='dark']) .position-stats__metric-chip-sign.is-negative:not(.is-value-tone),
:global([data-theme='hyperliquid']) .position-stats__metric-chip-sign.is-negative:not(.is-value-tone),
:global([data-theme='dark']) .position-stats__breakdown-sign.is-negative:not(.is-value-tone),
:global([data-theme='hyperliquid']) .position-stats__breakdown-sign.is-negative:not(.is-value-tone) {
  color: color-mix(in srgb, var(--accent-red) 72%, #ff7a7a 28%);
}

:global([data-theme='light']) .position-stats__metric-chip-sign.is-positive:not(.is-value-tone),
:global([data-theme='light']) .position-stats__breakdown-sign.is-positive:not(.is-value-tone) {
  color: color-mix(in srgb, var(--accent-green) 84%, #0b7a34 16%);
}

:global([data-theme='light']) .position-stats__metric-chip-sign.is-negative:not(.is-value-tone),
:global([data-theme='light']) .position-stats__breakdown-sign.is-negative:not(.is-value-tone) {
  color: color-mix(in srgb, var(--accent-red) 86%, #a62323 14%);
}

.position-stats__freshness-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 11px;
  height: 11px;
  padding: 0;
  color: rgba(148, 163, 184, 0.82);
}

.position-stats__freshness-btn svg {
  width: 11px;
  height: 11px;
  overflow: visible;
}

.position-stats__freshness-btn .wifi-dot,
.position-stats__freshness-btn .wifi-arc,
.position-stats__freshness-btn .wifi-x {
  fill: none;
  stroke: #8b949e;
  stroke-width: 2;
  stroke-linecap: round;
}

.position-stats__freshness-btn .wifi-x {
  display: none;
  stroke: var(--accent-red);
  stroke-width: 2.4;
}

.position-stats__freshness-btn .wifi-dot {
  fill: #8b949e;
  stroke: none;
}

.position-stats__freshness-btn.is-a .wifi-dot,
.position-stats__freshness-btn.is-a .wifi-arc-1,
.position-stats__freshness-btn.is-b .wifi-dot,
.position-stats__freshness-btn.is-b .wifi-arc-1,
.position-stats__freshness-btn.is-b .wifi-arc-2,
.position-stats__freshness-btn.is-c .wifi-dot,
.position-stats__freshness-btn.is-c .wifi-arc {
  fill: none;
  stroke: var(--accent-green);
}

.position-stats__freshness-btn.is-a .wifi-dot,
.position-stats__freshness-btn.is-b .wifi-dot,
.position-stats__freshness-btn.is-c .wifi-dot {
  fill: var(--accent-green);
  stroke: none;
}

.position-stats__freshness-btn.is-c {
  filter: drop-shadow(0 0 4px rgba(34, 197, 94, 0.72));
  animation: position-stats-freshness-pulse 1.8s ease-in-out infinite;
}

.position-stats__freshness-btn.is-d .wifi-dot {
  fill: var(--accent-red);
}

.position-stats__freshness-btn.is-unbound .wifi-dot,
.position-stats__freshness-btn.is-unbound .wifi-arc {
  fill: none;
  stroke: #8b949e;
}

.position-stats__freshness-btn.is-unbound .wifi-dot {
  fill: #8b949e;
  stroke: none;
}

.position-stats__custom-binding-btn.is-unbind-mode:hover:not(:disabled) .wifi-dot,
.position-stats__custom-binding-btn.is-unbind-mode:hover:not(:disabled) .wifi-arc {
  fill: none;
  stroke: var(--accent-red);
}

.position-stats__custom-binding-btn.is-unbind-mode:hover:not(:disabled) .wifi-dot {
  fill: var(--accent-red);
  stroke: none;
}

.position-stats__custom-binding-btn.is-unbind-mode:hover:not(:disabled) .wifi-x {
  display: block;
}

.position-stats__inline-refresh-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  align-self: center;
  width: 13px;
  height: 13px;
  padding: 0;
  font-size: 10px;
  line-height: 13px;
}

.position-stats__inline-refresh-btn:hover:not(:disabled),
.position-stats__freshness-btn:hover:not(:disabled),
.position-stats__icon-btn:hover:not(:disabled),
.position-stats__drag-btn:hover,
.position-stats__check-btn:hover {
  color: var(--text-primary);
  background: rgba(148, 163, 184, 0.1);
}

.position-stats__check-btn:hover {
  background-color: rgba(148, 163, 184, 0.1);
}

.position-stats__icon-btn:disabled,
.position-stats__inline-refresh-btn:disabled,
.position-stats__freshness-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.position-stats__check-btn:disabled {
  opacity: 1;
  cursor: not-allowed;
  border-color: rgba(148, 163, 184, 0.26);
  background: rgba(148, 163, 184, 0.08);
}

.position-stats__check-btn.is-checked:disabled {
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'%3E%3Cpath fill='none' stroke='%238b949e' stroke-linecap='round' stroke-linejoin='round' stroke-width='2.8' d='M3.2 9.3 7.2 13.2 14.8 4.9'/%3E%3C/svg%3E");
}

.position-stats__section-check-btn.is-checked:disabled::after {
  background-color: #8b949e;
}

.position-stats__item-meta {
  margin-left: auto;
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  color: var(--text-secondary);
  text-align: right;
}

.position-stats__item-header.is-expanded .position-stats__updated-at-value {
  color: var(--text-primary);
}

.position-stats__updated-at {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 4px;
  color: inherit;
  white-space: nowrap;
}

.position-stats__updated-at-label {
  font-size: 9px;
  line-height: 1.2;
  font-weight: 400;
}

.position-stats__updated-at-value {
  font-size: 9px;
  line-height: 1.2;
  font-weight: 500;
}

.position-stats__source-label {
  font-size: 9px;
  line-height: 1.2;
  color: inherit;
  white-space: nowrap;
  margin-left: auto;
}

.position-stats__breakdown {
  position: relative;
  margin: 0 -11px -2px -13px;
  padding: 8px 11px 8px 13px;
  border-top: 1px solid rgba(148, 163, 184, 0.16);
  background: linear-gradient(to right, transparent 0 4px, var(--bg-body) 4px 100%);
  border-radius: 0 0 11px 11px;
  z-index: 0;
}

.position-stats__breakdown--detail::before {
  content: '';
  position: absolute;
  left: 1px;
  top: 1px;
  bottom: 4px;
  width: 88px;
  border-radius: 3px 11px 11px 11px;
  background: var(--bg-body);
  pointer-events: none;
  z-index: 0;
}

.position-stats__breakdown-scroll {
  position: relative;
  z-index: 1;
  overflow-x: auto;
  overflow-y: hidden;
  padding-bottom: 4px;
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.position-stats__breakdown-scroll::-webkit-scrollbar {
  height: 4px;
}

.position-stats__breakdown-scroll::-webkit-scrollbar-track {
  background: transparent;
}

.position-stats__breakdown-scroll::-webkit-scrollbar-thumb {
  background-color: var(--text-tertiary);
  border-radius: 4px;
}

.position-stats__breakdown-scroll::-webkit-scrollbar-thumb:hover {
  background-color: var(--text-secondary);
}

.position-stats__breakdown-table {
  --position-stats-breakdown-column-width: 69.5px;
  --position-stats-breakdown-column-width-narrow: calc(var(--position-stats-breakdown-column-width) * 0.8);
  --position-stats-breakdown-column-width-serial: calc(var(--position-stats-breakdown-column-width) * 0.2);
  --position-stats-breakdown-column-gap: 18px;
  --position-stats-breakdown-row-gap: 6px;
  --position-stats-breakdown-header-gap: calc(var(--position-stats-breakdown-row-gap) * 1.5);
  width: max-content;
  min-width: calc(
    var(--position-stats-breakdown-column-width-serial) +
    var(--position-stats-breakdown-column-width-narrow) * 8 +
    var(--position-stats-breakdown-column-width) * 4 +
    var(--position-stats-breakdown-column-gap) * 12
  );
}

.position-stats__breakdown-grid {
  display: grid;
  grid-template-columns:
    minmax(0, var(--position-stats-breakdown-column-width-serial))
    minmax(0, var(--position-stats-breakdown-column-width))
    minmax(0, var(--position-stats-breakdown-column-width-narrow))
    minmax(0, var(--position-stats-breakdown-column-width-narrow))
    minmax(0, var(--position-stats-breakdown-column-width-narrow))
    minmax(0, var(--position-stats-breakdown-column-width))
    minmax(0, var(--position-stats-breakdown-column-width))
    minmax(0, var(--position-stats-breakdown-column-width-narrow))
    minmax(0, var(--position-stats-breakdown-column-width))
    minmax(0, var(--position-stats-breakdown-column-width-narrow))
    minmax(0, var(--position-stats-breakdown-column-width-narrow))
    minmax(0, var(--position-stats-breakdown-column-width-narrow))
    minmax(0, var(--position-stats-breakdown-column-width-narrow));
  gap: var(--position-stats-breakdown-column-gap);
  align-items: center;
  width: max-content;
}

.position-stats__breakdown-grid--header {
  margin-bottom: var(--position-stats-breakdown-header-gap);
}

.position-stats__breakdown-grid--row {
  min-height: 24px;
  align-items: start;
}

.position-stats__breakdown-grid--row + .position-stats__breakdown-grid--row {
  margin-top: var(--position-stats-breakdown-row-gap);
}

.position-stats__breakdown-grid--custom-row {
  border: none;
  padding: 0;
  margin: 0;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
  appearance: none;
  -webkit-appearance: none;
}

.position-stats__breakdown-cell {
  min-width: 0;
  color: var(--text-primary);
  font-size: 10px;
  line-height: 1.25;
  text-align: left;
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.position-stats__breakdown-sign.is-positive {
  color: var(--accent-green);
}

.position-stats__breakdown-sign.is-negative {
  color: var(--accent-red);
}

.position-stats__breakdown-cell--header {
  color: var(--text-secondary);
  font-weight: 700;
  white-space: nowrap;
}

.position-stats__breakdown-cell--serial {
  text-align: left;
}

.position-stats__breakdown-cell--source {
  display: inline-flex;
  align-items: flex-start;
  gap: 4px;
}

.position-stats__breakdown-cell--span-2 {
  grid-column: span 2;
}

.position-stats__breakdown-symbol-copy {
  display: inline-block;
  margin: 0;
  padding: 0;
  border-radius: 4px;
  color: inherit;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 0.14s ease, color 0.14s ease, transform 0.08s ease;
}

.position-stats__breakdown-symbol-copy:hover {
  background: transparent;
  color: var(--text-primary);
}

.position-stats__breakdown-symbol-copy:active {
  transform: translateY(1px) scale(0.985);
}

.position-stats__breakdown-link-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  padding: 0;
  border: none;
  background: transparent;
  color: color-mix(in srgb, var(--text-secondary) 84%, var(--accent-gold) 16%);
  cursor: pointer;
  transition: color 0.18s ease, transform 0.18s ease;
  text-rendering: geometricPrecision;
  -webkit-font-smoothing: antialiased;
}

.position-stats__breakdown-link-btn:hover {
  color: color-mix(in srgb, var(--text-primary) 88%, var(--accent-gold) 12%);
  transform: translateY(-1px);
}

.position-stats__breakdown-link-btn svg {
  width: 13px;
  height: 13px;
  overflow: visible;
  shape-rendering: geometricPrecision;
}

.position-stats__breakdown-link-btn--static {
  cursor: inherit;
  opacity: 0.9;
}

.position-stats__breakdown-link-btn--static:hover {
  color: color-mix(in srgb, var(--text-secondary) 84%, var(--accent-gold) 16%);
  transform: none;
}

:global([data-theme='light']) .position-stats__breakdown-link-btn {
  color: color-mix(in srgb, var(--text-secondary) 74%, #5f6773 26%);
}

:global([data-theme='light']) .position-stats__breakdown-link-btn:hover {
  color: color-mix(in srgb, var(--text-primary) 82%, #616977 18%);
}

:global([data-theme='light']) .position-stats__breakdown-link-btn--static:hover {
  color: color-mix(in srgb, var(--text-secondary) 74%, #5f6773 26%);
}

.position-stats__breakdown-divider {
  height: 1px;
  margin: 9px 0 8px;
  background: linear-gradient(
    90deg,
    transparent 0%,
    color-mix(in srgb, var(--border-color) 72%, transparent) 12%,
    color-mix(in srgb, var(--border-color) 72%, transparent) 88%,
    transparent 100%
  );
}

.position-stats__binding-panel {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.position-stats__binding-row {
  display: grid;
  grid-template-columns: minmax(0, 1.2fr) minmax(0, 1.8fr) auto;
  gap: 8px;
  align-items: center;
  min-height: 26px;
  padding: 4px 7px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 10px;
  line-height: 1.25;
  text-align: left;
}

.position-stats__binding-row--option {
  cursor: pointer;
}

.position-stats__binding-row--option:hover:not(:disabled) {
  border-color: color-mix(in srgb, var(--accent-green) 40%, transparent);
  background: color-mix(in srgb, var(--accent-green) 10%, transparent);
  color: var(--text-primary);
}

.position-stats__binding-row--option:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.position-stats__binding-row--status,
.position-stats__binding-row--error {
  grid-template-columns: 1fr;
}

.position-stats__binding-row--error {
  color: var(--accent-red);
}

.position-stats__binding-row--create {
  grid-template-columns: minmax(0, 1fr) auto;
  cursor: pointer;
}

.position-stats__binding-row--empty {
  cursor: pointer;
}

.position-stats__binding-row--create:hover {
  background: color-mix(in srgb, var(--accent-gold) 12%, transparent);
}

.position-stats__binding-create-copy,
.position-stats__binding-create-cta {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.position-stats__binding-create-copy {
  color: var(--text-secondary);
}

.position-stats__binding-create-cta {
  justify-self: end;
  color: var(--text-primary);
  font-weight: 700;
}

.position-stats__binding-title,
.position-stats__binding-meta,
.position-stats__binding-ref {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.position-stats__binding-title {
  color: var(--text-primary);
  font-weight: 700;
}

.position-stats__binding-ref {
  justify-self: end;
  color: var(--text-secondary);
}

.position-stats__name-edit-group {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  flex: 0 1 56%;
  width: 56%;
  min-width: 0;
  column-gap: 12px;
  align-items: center;
}

.position-stats__name-input,
.position-stats__metric-input {
  width: 100%;
  min-width: 0;
  border: none;
  border-bottom: 1px solid rgba(148, 163, 184, 0.24);
  background: transparent;
  color: var(--text-primary);
  outline: none;
}

.position-stats__name-input {
  font-size: 15px;
  font-weight: 700;
  line-height: 1.25;
  padding: 0 0 4px;
}

.position-stats__metric-editor {
  display: grid;
  grid-template-columns: 1fr 1fr 0.8fr 1fr;
  gap: 10px;
  flex: 1 1 auto;
  min-width: 0;
}

.position-stats__metric-editor--bound {
  grid-template-columns: 1fr 1fr 0.8fr;
}

.position-stats__metric-field {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 6px;
  align-items: center;
  min-width: 0;
  height: 18px;
}

.position-stats__metric-label {
  font-size: 10px;
  line-height: 18px;
  color: var(--text-secondary);
  white-space: nowrap;
}

.position-stats__metric-input {
  display: block;
  height: 18px;
  box-sizing: border-box;
  font-size: 11px;
  line-height: 18px;
  padding: 0;
}

.position-stats__metric-input:disabled {
  color: var(--text-secondary);
  cursor: not-allowed;
  opacity: 1;
}

.position-stats__metric-input-shell {
  position: relative;
  display: block;
  min-width: 0;
  height: 18px;
}

.position-stats__metric-input-shell.has-unit-u::after,
.position-stats__metric-input-shell.has-unit-x::after {
  position: absolute;
  right: 0;
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-secondary);
  font-size: 10px;
}

.position-stats__metric-input-shell.has-unit-u::after {
  content: 'U';
}

.position-stats__metric-input-shell.has-unit-x::after {
  content: 'x';
}

.position-stats__metric-input-shell.has-unit-u .position-stats__metric-input,
.position-stats__metric-input-shell.has-unit-x .position-stats__metric-input {
  padding-right: 14px;
}

@keyframes position-stats-freshness-pulse {
  0%,
  100% {
    opacity: 0.78;
  }
  50% {
    opacity: 1;
  }
}

@media (max-width: 760px) {
  .position-stats__item-row {
    flex-direction: column;
    align-items: flex-start;
    gap: 6px;
  }

  .position-stats__item-top-actions,
  .position-stats__tags,
  .position-stats__metrics-line {
    justify-content: flex-start;
  }

  .position-stats__item-meta,
  .position-stats__source-label {
    text-align: left;
    justify-content: flex-start;
  }

  .position-stats__metric-editor,
  .position-stats__name-edit-group,
  .position-stats__breakdown-grid,
  .position-stats__breakdown-grid--custom-row,
  .position-stats__binding-row {
    grid-template-columns: 1fr;
    width: 100%;
  }

  .position-stats__binding-ref {
    justify-self: start;
  }
}
</style>
