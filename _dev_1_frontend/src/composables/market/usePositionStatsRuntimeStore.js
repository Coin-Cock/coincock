import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'

const POSITION_STATS_DEFAULT_HIDDEN_SMALL_THRESHOLD = 5

const runtimeSummary = ref({
  sections: [],
  items: [],
  account_options: [],
  aggregation_degree: 'low',
  stablecoin_value_scope: 'usdc',
  include_stablecoin_value_in_chart: true,
  visual_panel_visible: true,
  equity_snapshot_chart_visible: true,
  visual_scope: 'ALL',
  asset_filter: {
    mode: 'blacklist',
    blacklist: [],
    whitelist: [],
  },
  hidden_small_threshold: POSITION_STATS_DEFAULT_HIDDEN_SMALL_THRESHOLD,
  visual_metrics_layout: [],
  equity_snapshots: [],
})
const runtimeLoading = ref(false)
const runtimeErrorText = ref('')
const runtimeRevision = ref(0)

let pollTimer = null
let retainCount = 0
let settingsListenerAttached = false
let pollToken = 0
let activeLoadPromise = null
let queuedSilentReload = null
let visibleLoadCount = 0
let latestApplyToken = 0

const mutationSeq = createMutationSequence()

const beginLoading = (silent) => {
  if (silent) return
  visibleLoadCount += 1
  runtimeLoading.value = true
}

const endLoading = (silent) => {
  if (silent) return
  visibleLoadCount = Math.max(0, visibleLoadCount - 1)
  runtimeLoading.value = visibleLoadCount > 0
}

const applySummary = (summary) => {
  runtimeSummary.value = summary || {
    sections: [],
    items: [],
    account_options: [],
    aggregation_degree: 'low',
    stablecoin_value_scope: 'usdc',
    include_stablecoin_value_in_chart: true,
    visual_panel_visible: true,
    equity_snapshot_chart_visible: true,
    visual_scope: 'ALL',
    asset_filter: {
      mode: 'blacklist',
      blacklist: [],
      whitelist: [],
    },
    hidden_small_threshold: POSITION_STATS_DEFAULT_HIDDEN_SMALL_THRESHOLD,
    visual_metrics_layout: [],
    equity_snapshots: [],
  }
  runtimeErrorText.value = ''
  runtimeRevision.value += 1
}

const loadRuntimeSummary = async ({ silent = false } = {}) => {
  const requestToken = ++latestApplyToken
  beginLoading(silent)
  if (activeLoadPromise) {
    queuedSilentReload = queuedSilentReload === false ? false : silent
    return activeLoadPromise.finally(() => endLoading(silent))
  }

  activeLoadPromise = (async () => {
    try {
      const res = await api.get('/position-stats/runtime')
      if (requestToken === latestApplyToken) {
        applySummary(res.data)
      }
    } catch (error) {
      if (requestToken === latestApplyToken) {
        runtimeErrorText.value = error?.response?.data?.detail || error?.message || ''
      }
    } finally {
      activeLoadPromise = null
      endLoading(silent)
      if (queuedSilentReload !== null) {
        const nextSilent = queuedSilentReload
        queuedSilentReload = null
        void loadRuntimeSummary({ silent: nextSilent })
      }
    }
  })()
  return activeLoadPromise
}

const stopPolling = () => {
  pollToken += 1
  if (!pollTimer) return
  clearTimeout(pollTimer)
  pollTimer = null
}

const schedulePolling = (token) => {
  if (!retainCount || pollToken !== token) return
  if (pollTimer) clearTimeout(pollTimer)
  pollTimer = setTimeout(async () => {
    await loadRuntimeSummary({ silent: true })
    schedulePolling(token)
  }, getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.POSITION_STATS))
}

const startPolling = async () => {
  stopPolling()
  const token = pollToken
  await loadRuntimeSummary()
  schedulePolling(token)
}

const handlePollingSettingsUpdated = () => {
  if (!retainCount) return
  stopPolling()
  void startPolling()
}

const retainRuntimePolling = async ({ reload = false } = {}) => {
  retainCount += 1
  if (retainCount === 1) {
    if (!settingsListenerAttached && typeof window !== 'undefined') {
      window.addEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, handlePollingSettingsUpdated)
      settingsListenerAttached = true
    }
    await startPolling()
    return
  }
  if (!runtimeRevision.value || reload) await loadRuntimeSummary({ silent: true })
}

const releaseRuntimePolling = () => {
  retainCount = Math.max(0, retainCount - 1)
  if (retainCount) return
  stopPolling()
  if (settingsListenerAttached && typeof window !== 'undefined') {
    window.removeEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, handlePollingSettingsUpdated)
    settingsListenerAttached = false
  }
}

const runMutation = async (requester) => {
  const seq = mutationSeq.next()
  latestApplyToken += 1
  const response = await requester()
  if (mutationSeq.isCurrent(seq)) {
    applySummary(response?.data || response)
  }
  return runtimeSummary.value
}

const updateAccountScope = (accountId, enabled) =>
  runMutation(() => api.post(`/position-stats/accounts/${encodeURIComponent(accountId)}`, { enabled }))

const addSection = () => runMutation(() => api.post('/position-stats/sections'))

const updateSectionTitle = (sectionId, title) =>
  runMutation(() => api.patch(`/position-stats/sections/${encodeURIComponent(sectionId)}`, { title }))

const updateSectionCollapsed = (sectionId, collapsed) =>
  runMutation(() =>
    api.post(`/position-stats/sections/${encodeURIComponent(sectionId)}/collapsed`, { collapsed }),
  )

const moveSection = (sectionId, payload) =>
  runMutation(() => api.post(`/position-stats/sections/${encodeURIComponent(sectionId)}/move`, payload || {}))

const updateSectionChecked = (sectionId, checked) =>
  runMutation(() => api.post(`/position-stats/sections/${encodeURIComponent(sectionId)}/checked`, { checked }))

const deleteSection = (sectionId) =>
  runMutation(() => api.delete(`/position-stats/sections/${encodeURIComponent(sectionId)}`))

const addCustomItem = (sectionId) => runMutation(() => api.post('/position-stats/custom-items', { sectionId }))

const updateCustomItem = (itemId, patch) =>
  runMutation(() => api.patch(`/position-stats/custom-items/${encodeURIComponent(itemId)}`, patch || {}))

const deleteCustomItem = (itemId) =>
  runMutation(() => api.delete(`/position-stats/custom-items/${encodeURIComponent(itemId)}`))

const updateItemChecked = (itemId, checked) =>
  runMutation(() => api.post(`/position-stats/items/${encodeURIComponent(itemId)}/checked`, { checked }))

const moveItem = (itemId, payload) =>
  runMutation(() => api.post(`/position-stats/items/${encodeURIComponent(itemId)}/move`, payload || {}))

const repartitionByMarketTag = () =>
  runMutation(() => api.post('/position-stats/layout/repartition-by-market-tag'))

const sortByAbsExposure = () =>
  runMutation(() => api.post('/position-stats/layout/sort-by-abs-exposure'))

const updateAggregationDegree = (aggregationDegree) =>
  runMutation(() => api.post('/position-stats/settings/aggregation-degree', { aggregationDegree }))

const updateStablecoinValueScope = (stablecoinValueScope) =>
  runMutation(() =>
    api.post('/position-stats/settings/stablecoin-value-scope', { stablecoinValueScope }),
  )

const updateIncludeStablecoinValueInChart = (includeStablecoinValueInChart) =>
  runMutation(() =>
    api.post('/position-stats/settings/include-stablecoin-value-in-chart', {
      includeStablecoinValueInChart,
    }),
  )

const updateVisualPanelVisible = (visualPanelVisible) =>
  runMutation(() =>
    api.post('/position-stats/settings/visual-panel-visible', { visualPanelVisible }),
  )

const updateEquitySnapshotChartVisible = (equitySnapshotChartVisible) =>
  runMutation(() =>
    api.post('/position-stats/settings/equity-snapshot-chart-visible', {
      equitySnapshotChartVisible,
    }),
  )

const updateVisualScope = (visualScope) =>
  runMutation(() => api.post('/position-stats/settings/visual-scope', { visualScope }))

const updateAssetFilter = (assetFilter) =>
  runMutation(() => api.post('/position-stats/settings/asset-filter', assetFilter || {}))

const clearEquitySnapshots = () =>
  runMutation(() => api.post('/position-stats/equity-snapshots/clear'))

const resetEquitySnapshotsFromDate = (startDate) =>
  runMutation(() => api.post('/position-stats/equity-snapshots/reset-from-date', { startDate }))

const updateHiddenSmallThreshold = (hiddenSmallThreshold) =>
  runMutation(() =>
    api.post('/position-stats/settings/hidden-small-threshold', { hiddenSmallThreshold }),
  )

const updateVisualMetricsLayout = (metrics) =>
  runMutation(() =>
    api.post('/position-stats/settings/visual-metrics-layout', { metrics: Array.isArray(metrics) ? metrics : [] }),
  )

const updateItemFreshness = (itemId, freshness) =>
  runMutation(() => api.post(`/position-stats/items/${encodeURIComponent(itemId)}/freshness`, { freshness }))

const refreshItem = (itemId) =>
  runMutation(() => api.post(`/position-stats/items/${encodeURIComponent(itemId)}/refresh`))

const bindCustomItemExistingSubscription = (itemId, payload) =>
  runMutation(() =>
    api.post(
      `/position-stats/custom-items/${encodeURIComponent(itemId)}/binding/from-subscription`,
      payload || {},
    ),
  )

const updateCustomItemBindingFreshness = (itemId, freshness) =>
  runMutation(() =>
    api.post(`/position-stats/custom-items/${encodeURIComponent(itemId)}/binding/freshness`, {
      freshness,
    }),
  )

const unbindCustomItemSubscriptionReference = (itemId) =>
  runMutation(() => api.delete(`/position-stats/custom-items/${encodeURIComponent(itemId)}/binding`))

export function usePositionStatsRuntimeStore() {
  const isPageRefreshing = usePageRefreshStatus()
  return {
    runtimeSummary,
    runtimeLoading,
    runtimeErrorText,
    runtimeRevision,
    loadRuntimeSummary,
    retainRuntimePolling: () => retainRuntimePolling({ reload: isPageRefreshing() }),
    releaseRuntimePolling,
    updateAccountScope,
    addSection,
    updateSectionTitle,
    updateSectionCollapsed,
    moveSection,
    updateSectionChecked,
    deleteSection,
    addCustomItem,
    updateCustomItem,
    deleteCustomItem,
    updateItemChecked,
    moveItem,
    repartitionByMarketTag,
    sortByAbsExposure,
    updateAggregationDegree,
    updateStablecoinValueScope,
    updateIncludeStablecoinValueInChart,
    updateVisualPanelVisible,
    updateEquitySnapshotChartVisible,
    updateVisualScope,
    updateAssetFilter,
    clearEquitySnapshots,
    resetEquitySnapshotsFromDate,
    updateHiddenSmallThreshold,
    updateVisualMetricsLayout,
    updateItemFreshness,
    refreshItem,
    bindCustomItemExistingSubscription,
    updateCustomItemBindingFreshness,
    unbindCustomItemSubscriptionReference,
  }
}
