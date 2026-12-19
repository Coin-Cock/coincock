<script setup>
import { computed, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { useSubscriptionDataRuntimeStore } from '@/composables/market/useSubscriptionDataRuntimeStore'
import { useSubscriptionDataDisplayPreferences } from '@/composables/market/useSubscriptionDataDisplayPreferences'
import {
  createLooseVerticalDragWindowController,
  resolveLooseVerticalDropTarget,
} from '@/composables/shared/useLooseVerticalDragDrop'
import { useViewportDragAutoScroll } from '@/composables/shared/useViewportDragAutoScroll'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { usePredictionMarketTokenCopy } from '@/components/predictionMarkets/usePredictionMarketTokenCopy'
import { formatPolymarketSpecificMarketText } from '@/components/predictionMarkets/polymarketLinkUtils'

const {
  settingsSnapshot,
  settingsLoading,
  settingsErrorText,
  runtimeSummary,
  runtimeLoading,
  runtimeErrorText,
  runtimeRevision,
  retainRuntimePolling,
  releaseRuntimePolling,
  updateSettings,
} = useSubscriptionDataRuntimeStore()
const { subscriptionAnimationEnabled, setSubscriptionAnimationEnabled } =
  useSubscriptionDataDisplayPreferences()
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const { copyPredictionMarketTokenId } = usePredictionMarketTokenCopy()

const refreshIntervalDraft = ref('')
const refreshIntervalSaving = ref(false)
const refreshIntervalFocused = ref(false)
const localErrorText = ref('')
const runtimePollingAttached = ref(false)
const expandedFeedMap = ref(readExpandedFeedMap())
const taskAliasMap = ref({})
const planAliasMap = ref({})
const feedOrderIds = ref(readFeedOrderIds())
const draggingFeedId = ref('')
const dragOverFeedId = ref('')
const dragOverPlacement = ref('before')
const feedListRef = ref(null)
const {
  startViewportDragAutoScroll,
  updateViewportDragAutoScroll,
  stopViewportDragAutoScroll,
} = useViewportDragAutoScroll()

const TASK_ALIAS_STORAGE_KEY = 'task_aliases'
const PLAN_ALIAS_STORAGE_KEY = 'plan_aliases'
const SUBSCRIPTION_ORDER_STORAGE_KEY = 'trade_settings_subscription_order'
const SUBSCRIPTION_EXPANDED_STORAGE_KEY = 'trade_settings_subscription_expanded'
const SUBSCRIPTION_REFRESH_INTERVAL_DEFAULT_SECONDS = 5
const SUBSCRIPTION_TEMP_TTL_DEFAULT_SECONDS = 15
let dragGhostEl = null
const feedDragWindowController = createLooseVerticalDragWindowController({
  isActive: () => Boolean(draggingFeedId.value),
  onDragOver: handleFeedWindowDragOver,
  onDrop: handleFeedWindowDrop,
  onDragEnd: () => clearDragState(),
})

const REFERENCE_STRATEGY_LABEL_MAP = Object.freeze({
  ALERT: 'Alert',
  BE: 'BreakEven',
  CHASE: 'Chase',
  COND: 'Cond',
  FLIP: 'Flip',
  LIMIT: 'Limit',
  LIMIT_EX: 'LimitInExchange',
  MANUAL: 'Manual',
  SIGNAL: 'Signal',
  STRANGLE: 'Strangle',
  TRAIL: 'Trail',
  TWAP: 'Twap',
  TWBP: 'Twbp',
  WICK: 'Wick',
  SCALED: 'Scaled',
  CPM: 'CPM',
  CF01: 'CFswing01',
  CF02: 'CFswing02',
  HANDOFF: 'Handoff',
  GC: 'GC',
  GRID01: 'Grid01',
  GRID02: 'Grid02',
  PLAN: 'Plan',
  TASK: 'Task',
})

const enableOptions = Object.freeze([
  {
    id: 'enabled',
    value: true,
    labelKey: 'ui.app.text.settings_subscription_data_enabled_option',
  },
  {
    id: 'disabled',
    value: false,
    labelKey: 'ui.app.text.settings_subscription_data_disabled_option',
  },
])
const subscriptionItems = computed(() =>
  Array.isArray(runtimeSummary.value?.items) ? runtimeSummary.value.items : [],
)
const pmSubscriptionItems = computed(() =>
  Array.isArray(pmRuntimeSummary.value?.items) ? pmRuntimeSummary.value.items : [],
)
const pmRuntimeSummary = ref({ items: [], updated_at: '' })
const pmRuntimeLoading = ref(false)
const pmRuntimeErrorText = ref('')
const pmRuntimeLoaded = ref(false)
const orderedSubscriptionItems = computed(() => {
  const displayItems = [
    ...subscriptionItems.value,
    ...(predictionMarketEnabled.value ? pmSubscriptionCards.value : []),
  ]
  const indexedItems = displayItems.map((item, index) => ({
    item,
    index,
    feedId: String(item?.feed_id || '').trim(),
  }))
  const orderMap = new Map(feedOrderIds.value.map((id, index) => [id, index]))
  indexedItems.sort((left, right) => {
    const leftOrder = orderMap.has(left.feedId) ? orderMap.get(left.feedId) : Number.MAX_SAFE_INTEGER
    const rightOrder = orderMap.has(right.feedId) ? orderMap.get(right.feedId) : Number.MAX_SAFE_INTEGER
    if (leftOrder !== rightOrder) return leftOrder - rightOrder
    return left.index - right.index
  })
  return indexedItems.map((entry) => entry.item)
})
const errorText = computed(
  () =>
    localErrorText.value ||
    settingsErrorText.value ||
    runtimeErrorText.value ||
    pmRuntimeErrorText.value ||
    '',
)
const subscriptionEnabled = computed(() => Boolean(settingsSnapshot.value?.enabled))
const runtimeRefreshIntervalSeconds = computed(() => {
  const numeric = Number.parseInt(settingsSnapshot.value?.refresh_interval_seconds, 10)
  return Number.isFinite(numeric) && numeric > 0 ? numeric : SUBSCRIPTION_REFRESH_INTERVAL_DEFAULT_SECONDS
})
const tempSubscriptionTtlSeconds = computed(() => {
  const numeric = Number.parseInt(settingsSnapshot.value?.temp_subscription_ttl_seconds, 10)
  return Number.isFinite(numeric) && numeric > 0 ? numeric : SUBSCRIPTION_TEMP_TTL_DEFAULT_SECONDS
})
const subscriptionRefreshIntervalPlaceholder = String(SUBSCRIPTION_REFRESH_INTERVAL_DEFAULT_SECONDS)
const subscriptionTempTtlPlaceholder = String(SUBSCRIPTION_TEMP_TTL_DEFAULT_SECONDS)
const formatSubscriptionDraftValue = (rawValue, defaultValue) => {
  const parsed = Number.parseInt(rawValue, 10)
  const normalized = Number.isFinite(parsed) && parsed > 0 ? parsed : defaultValue
  return normalized === defaultValue ? '' : String(normalized)
}
const tempSubscriptionTtlDraft = ref('')
const tempSubscriptionTtlSaving = ref(false)
const tempSubscriptionTtlFocused = ref(false)

const normalizeRefreshIntervalText = (raw) => {
  const digits = String(raw ?? '').replace(/[^\d]/g, '')
  if (!digits) return ''
  const parsed = Number.parseInt(digits, 10)
  return Number.isFinite(parsed) && parsed > 0 ? String(parsed) : ''
}

const parsedRefreshIntervalSeconds = computed(() => {
  const parsed = Number.parseInt(refreshIntervalDraft.value, 10)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
})
const parsedTempSubscriptionTtlSeconds = computed(() => {
  const parsed = Number.parseInt(tempSubscriptionTtlDraft.value, 10)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
})

const isRefreshIntervalDirty = computed(() => {
  if (!refreshIntervalDraft.value) return false
  return String(parsedRefreshIntervalSeconds.value || '') !== String(runtimeRefreshIntervalSeconds.value)
})
const isTempSubscriptionTtlDirty = computed(() => {
  if (!tempSubscriptionTtlDraft.value) return false
  return (
    String(parsedTempSubscriptionTtlSeconds.value || '') !== String(tempSubscriptionTtlSeconds.value)
  )
})

const canSaveRefreshInterval = computed(() => {
  return Boolean(
    subscriptionEnabled.value &&
      parsedRefreshIntervalSeconds.value &&
      parsedRefreshIntervalSeconds.value === Number(parsedRefreshIntervalSeconds.value) &&
      parsedRefreshIntervalSeconds.value > 0 &&
      isRefreshIntervalDirty.value,
  )
})
const canSaveTempSubscriptionTtl = computed(() => {
  return Boolean(
    subscriptionEnabled.value &&
      parsedTempSubscriptionTtlSeconds.value &&
      parsedTempSubscriptionTtlSeconds.value === Number(parsedTempSubscriptionTtlSeconds.value) &&
      parsedTempSubscriptionTtlSeconds.value > 0 &&
      isTempSubscriptionTtlDirty.value,
  )
})

const loadPmRuntimeSummary = async ({ silent = false } = {}) => {
  if (!silent) pmRuntimeLoading.value = true
  pmRuntimeErrorText.value = ''
  try {
    const res = await api.get('/pm/subscriptions/runtime')
    pmRuntimeSummary.value = res.data || { items: [], updated_at: '' }
    pmRuntimeLoaded.value = true
  } catch (error) {
    pmRuntimeErrorText.value = error?.response?.data?.detail || error?.message || ''
  } finally {
    if (!silent) pmRuntimeLoading.value = false
  }
}

const syncRefreshIntervalDraft = () => {
  if (refreshIntervalSaving.value) return
  if (refreshIntervalFocused.value) return
  if (isRefreshIntervalDirty.value) return
  refreshIntervalDraft.value = formatSubscriptionDraftValue(
    runtimeRefreshIntervalSeconds.value,
    SUBSCRIPTION_REFRESH_INTERVAL_DEFAULT_SECONDS,
  )
}
const syncTempSubscriptionTtlDraft = () => {
  if (tempSubscriptionTtlSaving.value) return
  if (tempSubscriptionTtlFocused.value) return
  if (isTempSubscriptionTtlDirty.value) return
  tempSubscriptionTtlDraft.value = formatSubscriptionDraftValue(
    tempSubscriptionTtlSeconds.value,
    SUBSCRIPTION_TEMP_TTL_DEFAULT_SECONDS,
  )
}

const attachRuntimePolling = async () => {
  if (runtimePollingAttached.value) return
  runtimePollingAttached.value = true
  await retainRuntimePolling()
  await loadPmRuntimeSummary({ silent: true })
  syncRefreshIntervalDraft()
}

const detachRuntimePolling = () => {
  if (!runtimePollingAttached.value) return
  runtimePollingAttached.value = false
  releaseRuntimePolling()
}

const handleRefreshIntervalInput = (event) => {
  refreshIntervalDraft.value = normalizeRefreshIntervalText(event?.target?.value)
}

const handleRefreshIntervalFocus = () => {
  refreshIntervalFocused.value = true
}

const handleRefreshIntervalBlur = () => {
  refreshIntervalFocused.value = false
}
const handleTempSubscriptionTtlInput = (event) => {
  tempSubscriptionTtlDraft.value = normalizeRefreshIntervalText(event?.target?.value)
}
const handleTempSubscriptionTtlFocus = () => {
  tempSubscriptionTtlFocused.value = true
}
const handleTempSubscriptionTtlBlur = () => {
  tempSubscriptionTtlFocused.value = false
}

const saveRefreshInterval = async () => {
  if (!canSaveRefreshInterval.value) return
  refreshIntervalSaving.value = true
  localErrorText.value = ''
  const submittedDraft = refreshIntervalDraft.value
  try {
    const snapshot = await updateSettings({
      refreshIntervalSeconds: parsedRefreshIntervalSeconds.value,
    })
    const nextSeconds = Number.parseInt(snapshot?.refresh_interval_seconds, 10)
    if (refreshIntervalDraft.value === submittedDraft) {
      refreshIntervalDraft.value = formatSubscriptionDraftValue(
        Number.isFinite(nextSeconds) && nextSeconds > 0
          ? nextSeconds
          : parsedRefreshIntervalSeconds.value,
        SUBSCRIPTION_REFRESH_INTERVAL_DEFAULT_SECONDS,
      )
    }
  } catch (error) {
    if (refreshIntervalDraft.value === submittedDraft) {
      localErrorText.value = tGlobal('ui.app.text.settings_subscription_data_interval_save_failed_param0', {
        p0: error?.response?.data?.detail || error?.message || '-',
      })
    }
  } finally {
    refreshIntervalSaving.value = false
  }
}
const saveTempSubscriptionTtl = async () => {
  if (!canSaveTempSubscriptionTtl.value) return
  tempSubscriptionTtlSaving.value = true
  localErrorText.value = ''
  const submittedDraft = tempSubscriptionTtlDraft.value
  try {
    const snapshot = await updateSettings({
      tempSubscriptionTtlSeconds: parsedTempSubscriptionTtlSeconds.value,
    })
    const nextSeconds = Number.parseInt(snapshot?.temp_subscription_ttl_seconds, 10)
    if (tempSubscriptionTtlDraft.value === submittedDraft) {
      tempSubscriptionTtlDraft.value = formatSubscriptionDraftValue(
        Number.isFinite(nextSeconds) && nextSeconds > 0
          ? nextSeconds
          : parsedTempSubscriptionTtlSeconds.value,
        SUBSCRIPTION_TEMP_TTL_DEFAULT_SECONDS,
      )
    }
  } catch (error) {
    if (tempSubscriptionTtlDraft.value === submittedDraft) {
      localErrorText.value = tGlobal('ui.app.text.settings_subscription_data_ttl_save_failed_param0', {
        p0: error?.response?.data?.detail || error?.message || '-',
      })
    }
  } finally {
    tempSubscriptionTtlSaving.value = false
  }
}

const handleEnabledChange = async (nextEnabled) => {
  if (subscriptionEnabled.value === nextEnabled) return
  localErrorText.value = ''
  try {
    await updateSettings({ enabled: nextEnabled })
  } catch (error) {
    localErrorText.value = tGlobal('ui.app.text.settings_subscription_data_toggle_failed_param0', {
      p0: error?.response?.data?.detail || error?.message || '-',
    })
  }
}

const dataSourceLabel = (mode) => {
  const normalized = String(mode || '').trim().toUpperCase()
  if (normalized === 'WS') return tGlobal('ui.app.text.feed_data_source_websocket')
  if (normalized === 'REST_FAST') return tGlobal('ui.app.text.feed_data_source_rest_api_fast')
  if (normalized === 'REST_SLOW') return tGlobal('ui.app.text.feed_data_source_rest_api_slow')
  if (normalized === 'REST') return tGlobal('ui.app.text.feed_data_source_rest_api_fast')
  return tGlobal('ui.app.text.feed_data_source_unknown')
}

const dataSourcePulseClass = (mode) => {
  const normalized = String(mode || '').trim().toUpperCase()
  if (normalized === 'WS') return 'is-websocket'
  if (normalized === 'REST' || normalized === 'REST_FAST' || normalized === 'REST_SLOW') return 'is-rest'
  return ''
}

const desiredDataSourceMode = (item) =>
  String(item?.desired_mode || item?.effective_mode || 'REST_FAST').trim().toUpperCase()

const actualDataSourceMode = (item) =>
  String(item?.actual_mode || item?.effective_mode || '').trim().toUpperCase()

const channelStatusLevel = (item) => {
  const desiredMode = desiredDataSourceMode(item)
  const actualMode = actualDataSourceMode(item)
  const status = String(item?.channel_status || '').trim().toUpperCase()
  if (actualMode && actualMode === desiredMode) return 'ok'
  if (status === 'ERROR') return 'error'
  if (desiredMode === 'WS' && actualMode === 'REST_FAST') return 'fallback'
  return 'error'
}

const channelStatusClass = (item) => `is-${channelStatusLevel(item)}`

const channelStatusTooltip = (item) => {
  const desiredMode = desiredDataSourceMode(item)
  const actualMode = actualDataSourceMode(item)
  const level = channelStatusLevel(item)
  const actualLabel = actualMode ? dataSourceLabel(actualMode) : tGlobal('ui.app.text.feed_data_source_unknown')
  const desiredLabel = desiredMode ? dataSourceLabel(desiredMode) : tGlobal('ui.app.text.feed_data_source_unknown')
  const lines = [
    tGlobal('ui.app.text.settings_subscription_data_actual_channel_line_param0', {
      p0: actualLabel,
    }),
  ]
  if (level === 'fallback') {
    lines.push(tGlobal('ui.app.text.settings_subscription_data_channel_fallback_reason'))
  } else if (level === 'error') {
    const errorText =
      String(item?.channel_error || item?.channel_status_message || '').trim() ||
      tGlobal('ui.app.text.settings_subscription_data_channel_unknown_error')
    lines[0] = tGlobal('ui.app.text.settings_subscription_data_actual_channel_line_param0', {
      p0: `${actualLabel} (${errorText})`,
    })
  }
  lines.push(
    tGlobal('ui.app.text.settings_subscription_data_desired_channel_line_param0', {
      p0: desiredLabel,
    }),
  )
  return lines.join('\n')
}

const normalizeSubscriptionText = (value) => String(value ?? '').trim()

const stripPmOutcomeSuffix = (value) =>
  normalizeSubscriptionText(value)
    .replace(/\s+\[[^[\]]+\]\s*$/, '')
    .trim()

const formatPmSubscriptionTitle = (item) => {
  const marketLabel =
    stripPmOutcomeSuffix(
      item?.market_question ||
        item?.market_title ||
        item?.market_label_display ||
        item?.event_title ||
        item?.display_symbol,
    ) || '--'
  const rawIdentifier =
    item?.event_identifier || item?.market_identifier || item?.token_id || item?.raw_asset_id || ''
  const providerId = normalizeSubscriptionText(item?.exchange || item?.provider_id).toLowerCase()
  if (providerId === 'hyperliquid') return marketLabel
  if (marketLabel !== '--') return marketLabel
  return formatPolymarketSpecificMarketText(rawIdentifier, '', marketLabel)
}

const formatTitleSymbol = (item) => {
  if (isPmSubscriptionItem(item)) return formatPmSubscriptionTitle(item)

  const baseText = String(item?.display_symbol || item?.symbol || '').trim() || '--'
  const marketType = String(item?.market_type || '')
    .trim()
    .toUpperCase()
  if (marketType !== 'FUTURES') return baseText

  const firstSpaceIndex = baseText.indexOf(' ')
  if (firstSpaceIndex < 0) {
    return baseText.replace('/', '-')
  }
  const symbolText = baseText.slice(0, firstSpaceIndex).replace('/', '-')
  const suffixText = baseText.slice(firstSpaceIndex)
  return `${symbolText}${suffixText}`
}

const formatFeedIdLabel = (item) => {
  const feedId = String(item?.feed_id || '').trim()
  return feedId || ''
}

const marketTagLabel = (marketType) =>
  String(marketType || '').trim().toUpperCase() === 'PM'
    ? 'PRED'
    : String(marketType || '').trim().toUpperCase() === 'SPOT'
      ? 'SPOT'
      : 'PERP'

const intentLabel = (intent) => {
  const normalized = String(intent || '').trim().toUpperCase()
  if (normalized === 'PRECISION') return tGlobal('ui.app.text.feed_intent_precision')
  if (normalized === 'SAVER') return tGlobal('ui.app.text.feed_intent_saver')
  if (normalized === 'THRIFTY') return tGlobal('ui.app.text.feed_intent_thrifty')
  return tGlobal('ui.app.text.feed_data_source_unknown')
}

const buildPmFeedDisplay = (item) => ({
  feed_id: String(
    item.feed_id ||
      `pm-${item.exchange || item.provider_id || 'polymarket'}-${item.raw_asset_id || item.rawAssetId || item.token_id || item.symbol || 'unknown'}`,
  ).trim(),
  exchange: item.exchange || item.provider_id || 'polymarket',
  market_type: 'PM',
  price_type: item.price_type || 'LAST',
  symbol: item.display_symbol || item.symbol || '--',
  token_id: item.token_id || item.raw_asset_id || item.rawAssetId || item.symbol || '',
  raw_asset_id: item.raw_asset_id || item.rawAssetId || '',
  display_symbol: item.display_symbol || item.symbol || '--',
  effective_mode: String(item.effective_mode || 'REST_FAST').trim().toUpperCase() || 'REST_FAST',
  intent: String(item.intent || '').trim().toUpperCase(),
  outcome: item.outcome || '',
  outcome_label_display: item.outcome_label_display || '',
  outcome_label_raw: item.outcome_label_raw || '',
  market_title: item.market_title || item.marketTitle || '',
  market_question: item.market_question || item.marketQuestion || '',
  market_label_display: item.market_label_display || item.marketLabelDisplay || '',
  event_title: item.event_title || item.eventTitle || '',
  ref_count: Number(item.ref_count || (Array.isArray(item.references) ? item.references.length : 0) || 0),
  references: Array.isArray(item.references) ? item.references : [],
  account_name: item.account_name || item.account_id || '--',
  account_id: item.account_id || '',
  current_price: item.current_price,
  current_value: item.current_value,
  position_size: item.position_size,
  event_identifier: item.event_identifier || item.market_identifier || item.raw_asset_id || item.rawAssetId || item.symbol || '--',
  market_identifier: item.market_identifier || '',
  market_group_label: item.market_group_label || item.marketGroupLabel || '',
  market_option_label: item.market_option_label || item.marketOptionLabel || '',
  price_env: item.price_env || 'LIVE',
})
const isPmSubscriptionItem = (item) =>
  ['polymarket', 'hyperliquid'].includes(String(item?.exchange || item?.provider_id || '').trim().toLowerCase()) ||
  String(item?.market_type || '').trim().toUpperCase() === 'PM'
const handleSubscriptionTitleClick = (item, event) => {
  if (!isPmSubscriptionItem(item) || !item?.token_id) return
  event?.stopPropagation()
  event?.preventDefault()
  copyPredictionMarketTokenId(item)
}
const normalizePmOutcomeLabel = (value) => String(value || '').trim()
const pmOutcomeTagLabel = (item) => {
  if (!isPmSubscriptionItem(item)) return ''
  return (
    normalizePmOutcomeLabel(item?.outcome_label_display) ||
    normalizePmOutcomeLabel(item?.outcome_label_raw) ||
    normalizePmOutcomeLabel(item?.outcome).toUpperCase()
  )
}
const pmOutcomeTagClass = (item) => {
  if (!isPmSubscriptionItem(item)) return ''
  const outcome = String(item?.outcome || '').trim().toUpperCase()
  const label = pmOutcomeTagLabel(item).toUpperCase()
  if (outcome === 'NO' || label === 'NO') return 'subscription-data__context-chip--pm-no'
  return 'subscription-data__context-chip--pm-yes'
}

const pmSubscriptionCards = computed(() => {
  return pmSubscriptionItems.value.map(buildPmFeedDisplay).sort((left, right) => {
    const refDiff = Number(right.ref_count || 0) - Number(left.ref_count || 0)
    if (Math.abs(refDiff) > 1e-8) return refDiff
    return String(left.display_symbol || '').localeCompare(String(right.display_symbol || ''))
  })
})

const readAliasMap = (storageKey) => {
  try {
    const raw = localStorage.getItem(storageKey)
    const parsed = JSON.parse(raw || '{}')
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    return parsed
  } catch {
    return {}
  }
}

const syncAliasMaps = () => {
  taskAliasMap.value = readAliasMap(TASK_ALIAS_STORAGE_KEY)
  planAliasMap.value = readAliasMap(PLAN_ALIAS_STORAGE_KEY)
}

function readFeedOrderIds() {
  try {
    const raw = localStorage.getItem(SUBSCRIPTION_ORDER_STORAGE_KEY)
    const parsed = JSON.parse(raw || '[]')
    if (!Array.isArray(parsed)) return []
    return parsed.map((item) => String(item || '').trim()).filter(Boolean)
  } catch {
    return []
  }
}

const persistFeedOrderIds = (value) => {
  try {
    localStorage.setItem(
      SUBSCRIPTION_ORDER_STORAGE_KEY,
      JSON.stringify(Array.isArray(value) ? value : []),
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

function readExpandedFeedMap() {
  try {
    const raw = localStorage.getItem(SUBSCRIPTION_EXPANDED_STORAGE_KEY)
    const parsed = JSON.parse(raw || '{}')
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    return Object.fromEntries(
      Object.entries(parsed).map(([key, value]) => [String(key), Boolean(value)]),
    )
  } catch {
    return {}
  }
}

const persistExpandedFeedMap = (value) => {
  try {
    localStorage.setItem(SUBSCRIPTION_EXPANDED_STORAGE_KEY, JSON.stringify(value || {}))
  } catch {
    // ignore localStorage persistence failures
  }
}

const syncFeedOrder = (items) => {
  const currentIds = Array.isArray(items)
    ? items.map((item) => String(item?.feed_id || '').trim()).filter(Boolean)
    : []
  const shouldPruneMissingFeedCache =
    runtimeRevision.value > 0 && (!predictionMarketEnabled.value || pmRuntimeLoaded.value)
  const nextOrder = []
  for (const feedId of feedOrderIds.value) {
    const normalizedFeedId = String(feedId || '').trim()
    if (!normalizedFeedId || nextOrder.includes(normalizedFeedId)) continue
    if (shouldPruneMissingFeedCache && !currentIds.includes(normalizedFeedId)) continue
    nextOrder.push(normalizedFeedId)
  }
  for (const feedId of currentIds) {
    if (!nextOrder.includes(feedId)) nextOrder.push(feedId)
  }
  const currentText = JSON.stringify(feedOrderIds.value)
  const nextText = JSON.stringify(nextOrder)
  if (currentText === nextText) return
  feedOrderIds.value = nextOrder
  persistFeedOrderIds(nextOrder)
}

const syncExpandedFeeds = (items) => {
  const currentIds = Array.isArray(items)
    ? items.map((item) => String(item?.feed_id || '').trim()).filter(Boolean)
    : []
  const shouldPruneMissingFeedCache =
    runtimeRevision.value > 0 && (!predictionMarketEnabled.value || pmRuntimeLoaded.value)

  const nextMap = {}
  for (const feedId of currentIds) {
    if (Object.prototype.hasOwnProperty.call(expandedFeedMap.value, feedId)) {
      nextMap[feedId] = Boolean(expandedFeedMap.value[feedId])
      continue
    }
    nextMap[feedId] = false
  }

  if (!shouldPruneMissingFeedCache) {
    for (const [feedId, expanded] of Object.entries(expandedFeedMap.value)) {
      const normalizedFeedId = String(feedId || '').trim()
      if (!normalizedFeedId || Object.prototype.hasOwnProperty.call(nextMap, normalizedFeedId)) {
        continue
      }
      nextMap[normalizedFeedId] = Boolean(expanded)
    }
  }

  if (JSON.stringify(expandedFeedMap.value) === JSON.stringify(nextMap)) return
  expandedFeedMap.value = nextMap
  persistExpandedFeedMap(nextMap)
}

const clearDragGhost = () => {
  if (!dragGhostEl) return
  dragGhostEl.remove()
  dragGhostEl = null
}

const clearDragState = () => {
  draggingFeedId.value = ''
  dragOverFeedId.value = ''
  dragOverPlacement.value = 'before'
  feedDragWindowController.stop()
  stopViewportDragAutoScroll()
  clearDragGhost()
}

const createDragGhost = (sourceEl, anchor = null) => {
  clearDragGhost()
  const rect = sourceEl.getBoundingClientRect()
  const ghost = sourceEl.cloneNode(true)
  ghost.classList.add('subscription-data-drag-ghost')
  ghost.style.position = 'fixed'
  ghost.style.top = '-9999px'
  ghost.style.left = '-9999px'
  ghost.style.width = `${Math.round(rect.width)}px`
  ghost.style.height = `${Math.round(rect.height)}px`
  ghost.style.pointerEvents = 'none'
  ghost.style.zIndex = '99999'
  document.body.appendChild(ghost)
  dragGhostEl = ghost
  const anchorX =
    Number.isFinite(anchor?.x) && anchor.x >= 0 ? Math.min(anchor.x, rect.width) : rect.width / 2
  const anchorY =
    Number.isFinite(anchor?.y) && anchor.y >= 0 ? Math.min(anchor.y, rect.height) : rect.height / 2
  return { ghost, rect, anchorX, anchorY }
}

const reorderFeedItems = (sourceFeedId, targetFeedId, placement = 'before') => {
  const sourceId = String(sourceFeedId || '').trim()
  const targetId = String(targetFeedId || '').trim()
  if (!sourceId || !targetId || sourceId === targetId) return

  const nextOrder = [...feedOrderIds.value]
  const fromIndex = nextOrder.indexOf(sourceId)
  if (fromIndex < 0) return

  const [movedId] = nextOrder.splice(fromIndex, 1)
  const targetIndex = nextOrder.indexOf(targetId)
  if (targetIndex < 0) return
  const insertIndex = placement === 'after' ? targetIndex + 1 : targetIndex
  nextOrder.splice(insertIndex, 0, movedId)
  feedOrderIds.value = nextOrder
  persistFeedOrderIds(nextOrder)
}

const handleFeedDragStart = (feedId, event) => {
  const key = String(feedId || '').trim()
  if (!key) return
  draggingFeedId.value = key
  dragOverFeedId.value = ''
  dragOverPlacement.value = 'before'
  feedDragWindowController.start()
  startViewportDragAutoScroll(event)
  if (event?.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.dropEffect = 'move'
    event.dataTransfer.setData('text/plain', key)
    const sourceEl = event.currentTarget
    if (sourceEl instanceof HTMLElement) {
      const rect = sourceEl.getBoundingClientRect()
      const { ghost, anchorX, anchorY } = createDragGhost(sourceEl, {
        x: Number(event?.clientX) - rect.left,
        y: Number(event?.clientY) - rect.top,
      })
      event.dataTransfer.setDragImage(ghost, anchorX, anchorY)
    }
  }
}

const resolveFeedDropTarget = (containerEl, clientY) => {
  return resolveLooseVerticalDropTarget({
    containerEl,
    itemSelector: '[data-feed-id]',
    sourceId: draggingFeedId.value,
    clientY,
    getItemId: (element) => element?.dataset?.feedId,
  })
}

const updateFeedDropTarget = (clientY) => {
  const match = resolveFeedDropTarget(feedListRef.value, clientY)
  if (!match) return false
  dragOverFeedId.value = match.targetId
  dragOverPlacement.value = match.placement
  return true
}

const handleFeedsDragOver = (event) => {
  if (!draggingFeedId.value) return
  updateViewportDragAutoScroll(event)
  if (!updateFeedDropTarget(event.clientY)) return
  event.preventDefault()
  if (event?.dataTransfer) event.dataTransfer.dropEffect = 'move'
}

const handleFeedsDrop = (event) => {
  const sourceId =
    draggingFeedId.value ||
    String(event?.dataTransfer?.getData('text/plain') || '').trim()
  if (!sourceId) return

  const match = resolveFeedDropTarget(feedListRef.value, event.clientY)
  if (!match?.targetId) {
    clearDragState()
    return
  }

  event.preventDefault()
  reorderFeedItems(sourceId, match.targetId, match.placement)
  clearDragState()
}

function handleFeedWindowDragOver(event) {
  updateViewportDragAutoScroll(event)
  return updateFeedDropTarget(Number(event?.clientY))
}

function handleFeedWindowDrop(event) {
  if (!dragOverFeedId.value) updateFeedDropTarget(Number(event?.clientY))
  if (!dragOverFeedId.value) return false
  handleFeedsDrop(event)
  return true
}

const handleFeedDragEnd = () => {
  clearDragState()
}

const extractStrategyTokenFromDetail = (detail) => {
  const normalized = String(detail || '').split('·')[0].trim().toUpperCase()
  return normalized || ''
}

const formatReferenceFallbackTitle = (reference) => {
  const strategyToken = extractStrategyTokenFromDetail(reference?.detail)
  const strategyLabel = REFERENCE_STRATEGY_LABEL_MAP[strategyToken] || strategyToken || 'Task'
  const taskId = String(reference?.task_id || '').trim()
  const planId = String(reference?.plan_id || '').trim()
  const isPlanReference = Boolean(planId && taskId && planId === taskId)

  if (isPlanReference) return `${strategyLabel}-${String(planId || '').trim() || '--'}`
  if (taskId) return `${strategyLabel}-${String(taskId || '').trim() || '--'}`
  return String(reference?.title || '--').trim() || '--'
}

const formatReferenceMainTitle = (reference) => {
  return formatReferenceFallbackTitle(reference)
}

const formatReferenceAlias = (reference) => {
  const taskId = String(reference?.task_id || '').trim()
  const planId = String(reference?.plan_id || '').trim()
  const isPlanReference = Boolean(planId && taskId && planId === taskId)

  if (isPlanReference) {
    const alias = String(planAliasMap.value?.[planId] || '').trim()
    if (alias) return alias
  }

  if (taskId) {
    const alias = String(taskAliasMap.value?.[taskId] || '').trim()
    if (alias) return alias
  }

  const detail = String(reference?.detail || '').trim()
  if (detail) return detail

  return ''
}

const formatExchangeLabel = (exchange) => {
  const normalized = String(exchange || '').trim().toLowerCase()
  if (!normalized) return '--'
  if (normalized === 'gateio') return 'Gate.io'
  if (normalized === 'okx') return 'OKX'
  if (normalized === 'bybit') return 'Bybit'
  if (normalized === 'bitget') return 'Bitget'
  if (normalized === 'binance') return 'Binance'
  if (normalized === 'hyperliquid') return 'Hyperliquid'
  if (normalized === 'polymarket') return 'Polymarket'
  return normalized.toUpperCase()
}

const formatPriceTypeLabel = (priceType) => {
  const normalized = String(priceType || '').trim().toUpperCase()
  if (normalized === 'MARK') return 'mark'
  if (normalized === 'INDEX') return 'index'
  if (normalized === 'MID') return 'mid'
  if (normalized === 'ORACLE') return 'oracle'
  if (normalized === 'BEST_BID') return 'bid1'
  if (normalized === 'BEST_ASK') return 'ask1'
  return 'last'
}

const isFeedExpanded = (feedId) => Boolean(expandedFeedMap.value[String(feedId || '').trim()])

const toggleFeedExpanded = (feedId) => {
  const key = String(feedId || '').trim()
  if (!key) return
  const nextMap = {
    ...expandedFeedMap.value,
    [key]: !isFeedExpanded(key),
  }
  expandedFeedMap.value = nextMap
  persistExpandedFeedMap(nextMap)
}

watch(
  runtimeRefreshIntervalSeconds,
  () => {
    syncRefreshIntervalDraft()
  },
  { immediate: true },
)
watch(
  tempSubscriptionTtlSeconds,
  () => {
    syncTempSubscriptionTtlDraft()
  },
  { immediate: true },
)

watch(
  subscriptionEnabled,
  (enabled) => {
    if (!enabled) {
      refreshIntervalFocused.value = false
      tempSubscriptionTtlFocused.value = false
    }
    syncRefreshIntervalDraft()
    syncTempSubscriptionTtlDraft()
  },
  { immediate: true },
)

watch(
  orderedSubscriptionItems,
  (items) => {
    syncFeedOrder(items)
    syncExpandedFeeds(items)
    syncAliasMaps()
  },
  { immediate: true },
)
watch(subscriptionAnimationEnabled, (value) => {
  setSubscriptionAnimationEnabled(Boolean(value))
})
watch(runtimeRevision, () => {
  if (!subscriptionEnabled.value || !predictionMarketEnabled.value) return
  void loadPmRuntimeSummary({ silent: true })
})

onMounted(() => {
  syncAliasMaps()
  return Promise.all([attachRuntimePolling(), loadPmRuntimeSummary({ silent: true })])
})

onActivated(() => {
  syncAliasMaps()
  return attachRuntimePolling()
})

onDeactivated(() => {
  clearDragState()
  detachRuntimePolling()
})

onBeforeUnmount(() => {
  clearDragState()
  detachRuntimePolling()
})
</script>

<template>
  <div class="subscription-data">
    <section class="trade-panel subscription-data__summary">
      <div class="premium-setting-header">
        <div class="premium-setting-title-row">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_subscription_data_title') }}
          </h3>
          <InfoIcon width="420px" align="right">
            <div class="tt-desc premium-setting-tooltip-text">
              {{ $t('ui.app.text.settings_subscription_data_description') }}
            </div>
          </InfoIcon>
        </div>
      </div>

      <div class="subscription-data__switch-block">
        <div class="subscription-data__mode-toggle" role="radiogroup">
          <template v-for="option in enableOptions" :key="option.id">
            <input
              :id="`subscription-data-enabled-${option.id}`"
              class="subscription-data__mode-toggle-input"
              type="radio"
              name="subscription-data-enabled"
              :checked="subscriptionEnabled === option.value"
              :disabled="settingsLoading"
              @change="handleEnabledChange(option.value)"
            />
            <label
              :for="`subscription-data-enabled-${option.id}`"
              class="subscription-data__mode-toggle-option"
              :class="`subscription-data__mode-toggle-option--${option.id}`"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>

        <div v-if="subscriptionEnabled" class="subscription-data__summary-controls">
          <div class="subscription-data__control-group">
            <span class="subscription-data__summary-control-label">
              {{ $t('ui.app.text.settings_position_data_refresh_interval_label') }}
            </span>
            <div class="input-wrapper suffix-input settings-inline-input-shell subscription-data__summary-input">
              <input
                :value="refreshIntervalDraft"
                type="text"
                class="no-border"
                inputmode="numeric"
                spellcheck="false"
                :placeholder="subscriptionRefreshIntervalPlaceholder"
                @input="handleRefreshIntervalInput"
                @focus="handleRefreshIntervalFocus"
                @blur="handleRefreshIntervalBlur"
                @keydown.enter.prevent="saveRefreshInterval"
              />
              <span class="suffix settings-inline-input-shell__suffix subscription-data__summary-input-suffix">
                {{ $t('ui.app.text.settings_subscription_data_refresh_interval_suffix') }}
              </span>
            </div>
            <button
              type="button"
              class="subscription-data__summary-save-btn"
              :disabled="!canSaveRefreshInterval"
              :data-settings-dirty="isRefreshIntervalDirty && !refreshIntervalSaving || undefined"
              @click="saveRefreshInterval"
            >
              {{ $t('ui.app.text.settings_position_data_save_button') }}
            </button>
          </div>
        </div>
      </div>

      <div v-if="subscriptionEnabled" class="subscription-data__secondary-row">
        <label class="subscription-data__animation-toggle">
          <input v-model="subscriptionAnimationEnabled" type="checkbox" />
          <span>{{ $t('ui.app.text.settings_subscription_data_animation_enabled_label') }}</span>
        </label>

        <div class="subscription-data__control-group subscription-data__control-group--ttl">
          <span class="subscription-data__summary-label-with-info">
            <span class="subscription-data__summary-control-label">
              {{ $t('ui.app.text.settings_subscription_data_temp_ttl_label') }}
            </span>
            <InfoIcon class="subscription-data__summary-info-icon" width="360px" align="right">
              <div class="tt-desc premium-setting-tooltip-text">
                {{ $t('ui.app.text.settings_subscription_data_temp_ttl_tooltip') }}
              </div>
            </InfoIcon>
          </span>
          <div class="input-wrapper suffix-input settings-inline-input-shell subscription-data__summary-input">
            <input
              :value="tempSubscriptionTtlDraft"
              type="text"
              class="no-border"
              inputmode="numeric"
              spellcheck="false"
              :placeholder="subscriptionTempTtlPlaceholder"
              @input="handleTempSubscriptionTtlInput"
              @focus="handleTempSubscriptionTtlFocus"
              @blur="handleTempSubscriptionTtlBlur"
              @keydown.enter.prevent="saveTempSubscriptionTtl"
            />
            <span class="suffix settings-inline-input-shell__suffix subscription-data__summary-input-suffix">
              {{ $t('ui.app.text.settings_subscription_data_temp_ttl_suffix') }}
            </span>
          </div>
          <button
            type="button"
            class="subscription-data__summary-save-btn"
            :disabled="!canSaveTempSubscriptionTtl"
            :data-settings-dirty="isTempSubscriptionTtlDirty && !tempSubscriptionTtlSaving || undefined"
            @click="saveTempSubscriptionTtl"
            >
            {{ $t('ui.app.text.settings_position_data_save_button') }}
          </button>
        </div>
      </div>

      <div v-if="errorText" class="subscription-data__error">
        {{ errorText }}
      </div>
    </section>

    <section
      v-if="
        subscriptionEnabled &&
        (runtimeLoading || (predictionMarketEnabled && pmRuntimeLoading)) &&
        !orderedSubscriptionItems.length
      "
      class="trade-panel subscription-data__loading"
    >
      {{ $t('ui.app.text.settings_subscription_data_loading') }}
    </section>

    <section
      v-else-if="
        subscriptionEnabled &&
        !runtimeLoading &&
        !(predictionMarketEnabled && pmRuntimeLoading) &&
        !orderedSubscriptionItems.length
      "
      class="trade-panel subscription-data__empty-panel"
    >
      {{ $t('ui.app.text.settings_subscription_data_empty') }}
    </section>

    <div
      v-if="
        subscriptionEnabled &&
        orderedSubscriptionItems.length
      "
      ref="feedListRef"
      class="subscription-data__list"
      @dragover="handleFeedsDragOver"
      @drop="handleFeedsDrop"
    >
      <section
        v-for="item in orderedSubscriptionItems"
        :key="item.feed_id"
        class="trade-panel subscription-data__card"
        :data-feed-id="item.feed_id"
        :class="{
          'is-collapsed': !isFeedExpanded(item.feed_id),
          'is-dragging': draggingFeedId === item.feed_id,
          'has-drop-indicator-before':
            dragOverFeedId === item.feed_id &&
            dragOverPlacement === 'before' &&
            draggingFeedId !== item.feed_id,
          'has-drop-indicator-after':
            dragOverFeedId === item.feed_id &&
            dragOverPlacement === 'after' &&
            draggingFeedId !== item.feed_id,
        }"
      >
        <div class="subscription-data__card-header">
          <button
            type="button"
            class="subscription-data__card-toggle"
            :aria-expanded="isFeedExpanded(item.feed_id)"
            draggable="true"
            @click="toggleFeedExpanded(item.feed_id)"
            @dragstart="handleFeedDragStart(item.feed_id, $event)"
            @dragend="handleFeedDragEnd"
          >
              <div class="subscription-data__card-title-wrap">
                <div class="subscription-data__card-title-row">
                  <h3
                    class="subscription-data__card-title"
                    :class="{ 'is-copyable-token': isPmSubscriptionItem(item) && item.token_id }"
                    :title="
                      isPmSubscriptionItem(item) && item.token_id
                        ? $t(item.exchange === 'hyperliquid' ? 'ui.task_card.tooltip.copy_raw_asset_id' : 'ui.task_card.tooltip.copy_token_id')
                        : formatTitleSymbol(item)
                    "
                    @click="handleSubscriptionTitleClick(item, $event)"
                  >
                    {{ formatTitleSymbol(item) }}
                  </h3>
                <span
                  v-if="!isPmSubscriptionItem(item) && formatFeedIdLabel(item)"
                  class="subscription-data__card-feed-id"
                >
                  {{ formatFeedIdLabel(item) }}
                </span>
                <span
                  class="subscription-data__channel-light"
                  :class="channelStatusClass(item)"
                  :title="channelStatusTooltip(item)"
                ></span>
                <span
                  class="subscription-data__header-meta-item subscription-data__header-meta-item--data-source"
                  :class="[
                    dataSourcePulseClass(desiredDataSourceMode(item)),
                    { 'is-animation-disabled': !subscriptionAnimationEnabled },
                  ]"
                  :data-text="dataSourceLabel(desiredDataSourceMode(item))"
                >
                  {{ dataSourceLabel(desiredDataSourceMode(item)) }}
                </span>
                <span
                  v-if="pmOutcomeTagLabel(item)"
                  class="settings-context-chip subscription-data__context-chip"
                  :class="pmOutcomeTagClass(item)"
                >
                  {{ pmOutcomeTagLabel(item) }}
                </span>
                <span
                  v-if="!isPmSubscriptionItem(item)"
                  class="settings-context-chip subscription-data__context-chip"
                >
                  {{ marketTagLabel(item.market_type) }}
                </span>
                <span class="settings-context-chip subscription-data__context-chip">
                  {{ formatPriceTypeLabel(item.price_type) }}
                </span>
                <span class="settings-context-chip subscription-data__context-chip">
                  {{ formatExchangeLabel(item.exchange) }}
                </span>
                <span
                  v-if="isPmSubscriptionItem(item)"
                  class="settings-context-chip subscription-data__context-chip subscription-data__context-chip--pm"
                >
                  PRED
                </span>
              </div>
            </div>

            <div class="subscription-data__card-toolbar">
              <div class="subscription-data__header-meta">
                <span class="subscription-data__header-meta-item">
                  {{ $t('ui.app.text.settings_subscription_data_reference_total_label') }} :
                  {{ item.ref_count || 0 }}
                </span>
              </div>
              <svg
                viewBox="0 0 24 24"
                fill="none"
                class="subscription-data__card-chevron"
                :class="{ 'is-collapsed': !isFeedExpanded(item.feed_id) }"
              >
                <path
                  d="M6 9l6 6 6-6"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </div>
          </button>
        </div>

        <div v-if="isFeedExpanded(item.feed_id)" class="subscription-data__reference-list">
          <article
            v-for="reference in item.references"
            :key="`${item.feed_id}-${reference.owner_key || reference.task_id || reference.plan_id || reference.title}`"
            class="subscription-data__reference-item"
          >
            <div class="subscription-data__reference-top">
              <div class="subscription-data__reference-title">
                <span>{{ formatReferenceMainTitle(reference) }}</span>
                <span
                  v-if="formatReferenceAlias(reference)"
                  class="subscription-data__reference-alias"
                >
                  {{ `" ${formatReferenceAlias(reference)} "` }}
                </span>
              </div>
              <div class="subscription-data__reference-top-right">
                <span class="subscription-data__reference-intent">
                  {{ $t('ui.app.text.settings_subscription_data_reference_intent_label') }}
                  {{ intentLabel(reference.intent) }}
                </span>
                <span
                  class="subscription-data__reference-count"
                  :title="$t('ui.app.text.settings_subscription_data_reference_count_label')"
                >
                  {{ $t('ui.app.text.settings_subscription_data_reference_item_count_label') }}: {{ reference.count }}
                </span>
              </div>
            </div>
          </article>

          <div v-if="!item.references?.length" class="subscription-data__reference-empty">
            {{ $t('ui.app.text.settings_subscription_data_reference_empty') }}
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.subscription-data {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.subscription-data__summary {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 18px;
}

.subscription-data__summary .premium-setting-desc {
  white-space: pre-wrap;
}

.subscription-data__switch-block {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.subscription-data__summary-control-label {
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.2;
}

.subscription-data__summary-label-with-info {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 14px;
  white-space: nowrap;
}

.subscription-data__summary-label-with-info :deep(.info-icon-wrapper) {
  display: inline-flex;
  align-items: center;
}

.subscription-data__mode-toggle {
  box-sizing: border-box;
  position: relative;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  min-width: 116px;
  min-height: 0;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: color-mix(in srgb, var(--bg-input) 80%, transparent);
  padding: 1px;
}

.subscription-data__mode-toggle-input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.subscription-data__mode-toggle-option {
  box-sizing: border-box;
  flex: 1 1 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  white-space: nowrap;
  min-height: 0;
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

.subscription-data__mode-toggle-option:hover {
  color: var(--text-primary);
}

.subscription-data__mode-toggle-input:checked + .subscription-data__mode-toggle-option--enabled {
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

.subscription-data__mode-toggle-input:checked + .subscription-data__mode-toggle-option--disabled {
  color: #ffffff;
  font-weight: 600;
  background: color-mix(in srgb, var(--text-primary) 12%, var(--bg-card));
  box-shadow:
    0 1px 3px rgba(0, 0, 0, 0.3),
    0 0 0 1px color-mix(in srgb, var(--border-color) 15%, transparent);
}

.subscription-data__summary-controls {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  justify-content: flex-end;
  margin-left: auto;
  min-width: 0;
}

.subscription-data__control-group {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  flex: 0 1 auto;
  min-width: 0;
}

.subscription-data__secondary-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: nowrap;
}

.subscription-data__control-group--ttl {
  justify-content: flex-end;
  margin-left: auto;
  flex-wrap: nowrap;
}

.subscription-data__summary-input {
  width: 108px;
  min-width: 108px;
  height: auto;
  min-height: 0;
  padding: 3px 12px;
}

.subscription-data__summary-input :deep(input) {
  text-align: right;
  font-size: 12px;
  height: auto;
  line-height: 1.2;
}

.subscription-data__summary-input-suffix {
  display: inline-flex;
  align-items: center;
  height: 100%;
  font-size: 11px;
  color: var(--text-secondary);
  margin-left: 4px;
  flex-shrink: 0;
}

.subscription-data__summary-save-btn {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 0;
  padding: 3px 12px;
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

.subscription-data__summary-save-btn:hover:not(:disabled) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.subscription-data__summary-save-btn:disabled {
  opacity: 0.55;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

.subscription-data__animation-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.2;
  min-height: 14px;
  white-space: nowrap;
  cursor: pointer;
}

.subscription-data__animation-toggle span {
  display: inline-flex;
  align-items: center;
  min-height: 14px;
}

.subscription-data__animation-toggle input {
  margin: 0;
  width: 13px;
  height: 13px;
  accent-color: var(--accent-gold);
}

.subscription-data__error {
  padding: 10px 12px;
  border: 1px solid rgba(220, 106, 106, 0.35);
  border-radius: 10px;
  background: rgba(220, 106, 106, 0.08);
  color: #ffb0b0;
  font-size: 12px;
  line-height: 1.6;
}

.subscription-data__loading,
.subscription-data__empty-panel {
  padding: 18px;
  font-size: 13px;
  color: var(--text-secondary);
}

.subscription-data__list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.subscription-data__card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 14px;
  transition:
    border-color 0.2s ease,
    background-color 0.2s ease,
    opacity 0.2s ease,
    transform 0.2s ease;
}

.subscription-data__card::after {
  content: '';
  position: absolute;
  left: 16px;
  right: 16px;
  height: 2px;
  border-radius: 999px;
  background: transparent;
  opacity: 0;
  pointer-events: none;
}

.subscription-data__card.is-dragging {
  opacity: 0.28;
}

.subscription-data__card.has-drop-indicator-before::after,
.subscription-data__card.has-drop-indicator-after::after {
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
  opacity: 1;
}

.subscription-data__card.has-drop-indicator-before::after {
  top: -1px;
}

.subscription-data__card.has-drop-indicator-after::after {
  bottom: -1px;
}

.subscription-data__card-header {
  width: 100%;
}

.subscription-data__card-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding: 0;
  border: none;
  background: none;
  color: inherit;
  text-align: left;
  cursor: grab;
}

.subscription-data__card-toggle:active {
  cursor: grabbing;
}

.subscription-data__card-title-wrap {
  min-width: 0;
  flex: 1 1 auto;
}

.subscription-data__card-title-row {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-wrap: nowrap;
  min-height: 18px;
  min-width: 0;
}

.subscription-data__card-title {
  flex: 1 1 auto;
  min-width: 0;
  margin: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  font-weight: 700;
  line-height: 1.2;
  color: var(--text-primary);
  transition:
    transform 0.14s ease,
    color 0.16s ease;
}

.subscription-data__card-title.is-copyable-token {
  cursor: pointer;
}

.subscription-data__card-title.is-copyable-token:active {
  transform: translateY(1px);
}

.subscription-data__card-feed-id {
  flex: 0 0 auto;
  font-size: 10px;
  line-height: 1.2;
  color: var(--text-secondary);
  opacity: 0.92;
  white-space: nowrap;
}

.subscription-data__channel-light {
  flex: 0 0 auto;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  border: 1px solid color-mix(in srgb, var(--bg-card) 55%, transparent);
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--border-color) 45%, transparent);
}

.subscription-data__channel-light.is-ok {
  background: #4ade80;
  box-shadow:
    0 0 0 1px color-mix(in srgb, #4ade80 42%, transparent),
    0 0 8px color-mix(in srgb, #4ade80 55%, transparent);
}

.subscription-data__channel-light.is-fallback {
  background: #facc15;
  box-shadow:
    0 0 0 1px color-mix(in srgb, #facc15 42%, transparent),
    0 0 8px color-mix(in srgb, #facc15 52%, transparent);
}

.subscription-data__channel-light.is-error {
  background: #f87171;
  box-shadow:
    0 0 0 1px color-mix(in srgb, #f87171 48%, transparent),
    0 0 9px color-mix(in srgb, #f87171 54%, transparent);
}

.subscription-data__context-chip {
  flex: 0 0 auto;
  min-height: 16px;
  padding: 0 6px;
  font-size: 9px;
}

.subscription-data__context-chip--pm-yes {
  border-color: color-mix(in srgb, #39b7ff 58%, transparent);
  background: color-mix(in srgb, #123f5a 64%, var(--bg-input));
  color: #8bdcff;
}

.subscription-data__context-chip--pm-no {
  border-color: color-mix(in srgb, #ff9b3d 58%, transparent);
  background: color-mix(in srgb, #5a3212 66%, var(--bg-input));
  color: #ffc078;
}

.subscription-data__context-chip--pm {
  border-color: color-mix(in srgb, var(--text-secondary) 36%, transparent);
  background: color-mix(in srgb, var(--text-secondary) 12%, var(--bg-input));
  color: var(--text-secondary);
}

.subscription-data__card-toolbar {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
  min-width: 0;
  min-height: 18px;
}

.subscription-data__header-meta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-wrap: nowrap;
  justify-content: flex-end;
  min-width: 0;
}

.subscription-data__header-meta-item {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 10px;
  line-height: 1.2;
  color: var(--text-primary);
  white-space: nowrap;
  font-weight: 600;
}

.subscription-data__header-meta-item--data-source {
  position: relative;
  display: inline-block;
  color: #ffffff;
  text-shadow: 0 0 6px rgba(255, 255, 255, 0.08);
}

.subscription-data__header-meta-item--data-source::after {
  content: attr(data-text);
  position: absolute;
  inset: 0;
  color: transparent;
  pointer-events: none;
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  text-shadow: none;
  will-change: background-position, filter;
}

.subscription-data__header-meta-item--data-source.is-animation-disabled {
  color: #ffffff;
}

.subscription-data__header-meta-item--data-source.is-animation-disabled::after {
  display: none;
}

.subscription-data__header-meta-item--data-source.is-websocket::after {
  background-image: linear-gradient(
    90deg,
    rgba(220, 220, 220, 0.72) 0%,
    rgba(220, 220, 220, 0.72) 39%,
    rgba(110, 110, 110, 0.96) 46%,
    rgba(255, 255, 255, 1) 50%,
    rgba(96, 96, 96, 0.98) 54%,
    rgba(220, 220, 220, 0.72) 61%,
    rgba(220, 220, 220, 0.72) 100%
  );
  background-size: 320% 100%;
  animation: subscription-data-source-pulse-ws 1.05s linear infinite;
  filter: drop-shadow(0 0 6px rgba(255, 255, 255, 0.22));
}

.subscription-data__header-meta-item--data-source.is-rest::after {
  background-image: linear-gradient(
    90deg,
    rgba(220, 220, 220, 0.72) 0%,
    rgba(220, 220, 220, 0.72) 40%,
    rgba(110, 110, 110, 0.96) 46%,
    rgba(255, 255, 255, 1) 50%,
    rgba(96, 96, 96, 0.98) 54%,
    rgba(220, 220, 220, 0.72) 60%,
    rgba(220, 220, 220, 0.72) 100%
  );
  background-size: 320% 100%;
  animation: subscription-data-source-pulse-rest 3.15s linear infinite;
  filter: drop-shadow(0 0 4px rgba(255, 255, 255, 0.16));
}

.subscription-data__card-chevron {
  width: 14px;
  height: 14px;
  flex: 0 0 auto;
  color: var(--text-secondary);
  transition:
    color 0.2s ease,
    transform 0.2s ease;
}

.subscription-data__card-toggle:hover .subscription-data__card-chevron {
  color: var(--accent-gold);
}

.subscription-data__card-toggle:hover .subscription-data__card-title {
  color: var(--accent-gold);
}

.subscription-data__card-chevron.is-collapsed {
  transform: rotate(-90deg);
}

@keyframes subscription-data-source-pulse-ws {
  0% {
    background-position: 220% 0;
  }
  100% {
    background-position: -220% 0;
  }
}

@keyframes subscription-data-source-pulse-rest {
  0% {
    background-position: 220% 0;
  }
  100% {
    background-position: -220% 0;
  }
}

.subscription-data__reference-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.subscription-data__reference-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 7px 10px;
  border-radius: 8px;
  border: 1px solid var(--border-color);
  background: var(--bg-input);
}

.subscription-data__reference-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.subscription-data__reference-top-right {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.subscription-data__reference-title {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 11px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.25;
}

.subscription-data__reference-alias {
  font-size: 10px;
  font-weight: 500;
  color: var(--text-secondary);
  opacity: 0.92;
}

.subscription-data__reference-intent {
  display: inline-flex;
  align-items: center;
  min-height: 18px;
  padding: 0 6px;
  border-radius: 999px;
  border: 1px solid color-mix(in srgb, var(--border-color) 85%, transparent);
  background: color-mix(in srgb, var(--text-primary) 8%, var(--bg-card));
  color: var(--text-secondary);
  font-size: 10px;
  line-height: 1.2;
  white-space: nowrap;
}

.subscription-data__reference-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 18px;
  padding: 0 6px;
  border-radius: 999px;
  background: color-mix(in srgb, var(--text-primary) 12%, var(--bg-card));
  color: var(--text-secondary);
  font-size: 10px;
  font-weight: 600;
  white-space: nowrap;
}

.subscription-data__reference-empty {
  padding: 14px 12px;
  border: 1px dashed var(--border-color);
  border-radius: 8px;
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 12px;
}

@media (max-width: 780px) {
  .subscription-data__switch-block {
    align-items: stretch;
  }

  .subscription-data__summary-controls {
    align-items: stretch;
    justify-content: flex-start;
    margin-left: 0;
  }

  .subscription-data__control-group {
    align-items: stretch;
  }

  .subscription-data__secondary-row {
    align-items: stretch;
    flex-wrap: wrap;
  }

  .subscription-data__control-group--ttl {
    justify-content: flex-start;
    margin-left: 0;
    flex-wrap: wrap;
  }

  .subscription-data__summary-input {
    flex: 1 1 96px;
    min-width: 96px;
  }

  .subscription-data__card-toggle,
  .subscription-data__reference-top {
    flex-direction: column;
    align-items: flex-start;
  }

  .subscription-data__header-meta {
    justify-content: flex-start;
  }

  .subscription-data__reference-top-right {
    justify-content: flex-start;
  }
}

:global(.subscription-data-drag-ghost) {
  border: 1px solid var(--border-color);
  border-radius: 10px;
  background: var(--bg-card);
  box-shadow: 0 16px 28px rgba(0, 0, 0, 0.32);
  opacity: 0.96;
}

:global(.subscription-data-drag-ghost::after) {
  display: none;
}
</style>
