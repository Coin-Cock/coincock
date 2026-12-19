import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'
import { buildPositionCacheKey } from '@/composables/market/positionCacheKeys'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'

const runtimeSummary = ref({ items: [] })
const runtimeLoading = ref(false)
const runtimeErrorText = ref('')
const runtimeRevision = ref(0)

let runtimePollTimer = null
let runtimePollRetainCount = 0
let runtimePollingSettingsListenerAttached = false
let runtimePollToken = 0
let activeLoadPromise = null
let queuedSilentReload = null
let runtimeVisibleLoadCount = 0
const runtimeSettingsSaveSeq = createMutationSequence()

const beginRuntimeVisibleLoading = (silent) => {
  if (silent) return
  runtimeVisibleLoadCount += 1
  runtimeLoading.value = true
}

const endRuntimeVisibleLoading = (silent) => {
  if (silent) return
  runtimeVisibleLoadCount = Math.max(0, runtimeVisibleLoadCount - 1)
  runtimeLoading.value = runtimeVisibleLoadCount > 0
}

const normalizeMarketType = (marketType) => String(marketType || '').trim().toUpperCase()

const splitSelectedAccount = (selectedAccount) => {
  const raw = String(selectedAccount || '').trim()
  if (!raw.includes('/')) return { exchange: '', account: '' }
  const [exchange, account] = raw.split('/', 2)
  return {
    exchange: String(exchange || '').trim().toLowerCase(),
    account: String(account || '').trim(),
  }
}

const findAccountRuntimeItem = (selectedAccount) => {
  const targetId = String(selectedAccount || '').trim()
  if (!targetId) return null
  const items = Array.isArray(runtimeSummary.value?.items) ? runtimeSummary.value.items : []
  return items.find((item) => String(item?.account_id || '').trim() === targetId) || null
}

const findBucketRuntimeSnapshot = (selectedAccount, marketType = 'FUTURES') => {
  const accountItem = findAccountRuntimeItem(selectedAccount)
  if (!accountItem) return null
  const normalizedMarketType = normalizeMarketType(marketType)
  return accountItem?.markets?.[normalizedMarketType] || null
}

const buildBucketCacheFromRuntime = (selectedAccount, marketType = 'FUTURES') => {
  const bucket = findBucketRuntimeSnapshot(selectedAccount, marketType)
  const cache = {}
  const sourcePositions = bucket?.position_data_uses_separate_cache ? bucket.trading_positions : bucket?.positions
  const positions = Array.isArray(sourcePositions) ? sourcePositions : []
  for (const row of positions) {
    const key = buildPositionCacheKey(
      bucket?.exchange,
      row?.market_type || marketType,
      row?.symbol,
      row?.quote_currency,
      row?.hyperliquid_dex_type || '',
    )
    if (!key) continue
    cache[key] = {
      long: Number(row?.long || 0),
      margin_modes: row?.margin_modes,
      short: Number(row?.short || 0),
      long_entry: Number(row?.long_entry || 0),
      short_entry: Number(row?.short_entry || 0),
      _updated_at: row?.updated_at || '',
      _updated_scene: row?.updated_scene || '',
      display_symbol: row?.display_symbol || '',
    }
  }
  return cache
}

const getPositionEntryFromRuntime = (
  selectedAccount,
  marketType,
  symbol,
  quoteCurrency,
  hyperliquidDexType = '',
) => {
  const bucket = findBucketRuntimeSnapshot(selectedAccount, marketType)
  const sourcePositions = bucket?.position_data_uses_separate_cache ? bucket.trading_positions : bucket?.positions
  const positions = Array.isArray(sourcePositions) ? sourcePositions : []
  const cacheKey = buildPositionCacheKey(
    bucket?.exchange,
    marketType,
    symbol,
    quoteCurrency,
    hyperliquidDexType,
  )
  if (!cacheKey) return null
  return positions.find((row) => String(row?.position_key || '').trim() === cacheKey) || null
}

const loadRuntimeSummary = async ({ silent = false } = {}) => {
  beginRuntimeVisibleLoading(silent)

  if (activeLoadPromise) {
    if (queuedSilentReload === null || queuedSilentReload === true) {
      queuedSilentReload = silent
    } else if (!silent) {
      queuedSilentReload = false
    }
    return activeLoadPromise.finally(() => {
      endRuntimeVisibleLoading(silent)
    })
  }

  activeLoadPromise = (async () => {
    try {
      const res = await api.get('/positions/runtime')
      runtimeSummary.value = res.data || { items: [] }
      runtimeErrorText.value = ''
      runtimeRevision.value += 1
    } catch (error) {
      runtimeErrorText.value = error?.message || ''
    } finally {
      activeLoadPromise = null
      endRuntimeVisibleLoading(silent)
      if (queuedSilentReload !== null) {
        const nextSilent = queuedSilentReload
        queuedSilentReload = null
        void loadRuntimeSummary({ silent: nextSilent })
      }
    }
  })()

  return activeLoadPromise
}

const stopRuntimePolling = () => {
  runtimePollToken += 1
  if (!runtimePollTimer) return
  clearTimeout(runtimePollTimer)
  runtimePollTimer = null
}

const handleRuntimePollingSettingsUpdated = () => {
  if (!runtimePollRetainCount) return
  stopRuntimePolling()
  void startRuntimePolling()
}

const scheduleRuntimePolling = (token) => {
  if (!runtimePollRetainCount || runtimePollToken !== token) return
  if (runtimePollTimer) {
    clearTimeout(runtimePollTimer)
    runtimePollTimer = null
  }
  runtimePollTimer = setTimeout(async () => {
    await loadRuntimeSummary({ silent: true })
    scheduleRuntimePolling(token)
  }, getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.POSITION_RUNTIME))
}

const startRuntimePolling = async () => {
  stopRuntimePolling()
  const token = runtimePollToken
  await loadRuntimeSummary()
  scheduleRuntimePolling(token)
}

const retainRuntimePolling = async ({ reload = false } = {}) => {
  runtimePollRetainCount += 1
  if (runtimePollRetainCount === 1) {
    if (!runtimePollingSettingsListenerAttached && typeof window !== 'undefined') {
      window.addEventListener(
        FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
        handleRuntimePollingSettingsUpdated,
      )
      runtimePollingSettingsListenerAttached = true
    }
    await startRuntimePolling()
    return
  }
  if (!runtimeRevision.value || reload) {
    await loadRuntimeSummary({ silent: true })
  }
}

const releaseRuntimePolling = () => {
  runtimePollRetainCount = Math.max(0, runtimePollRetainCount - 1)
  if (!runtimePollRetainCount) {
    stopRuntimePolling()
    if (runtimePollingSettingsListenerAttached && typeof window !== 'undefined') {
      window.removeEventListener(
        FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
        handleRuntimePollingSettingsUpdated,
      )
      runtimePollingSettingsListenerAttached = false
    }
  }
}

const requestRuntimeBucketAction = async (action, selectedAccount, marketType = 'FUTURES') => {
  const { exchange, account } = splitSelectedAccount(selectedAccount)
  const normalizedMarketType = normalizeMarketType(marketType)
  const submittedAccount =
    normalizedMarketType === 'PM' ? String(account || '').replace(/#pm$/i, '') : account
  const endpointMap = {
    refresh: '/positions/runtime/refresh',
    connect: '/positions/runtime/connect',
    disconnect: '/positions/runtime/disconnect',
    reconnect: '/positions/runtime/reconnect',
  }
  const endpoint = endpointMap[action]
  if (!endpoint || !exchange || !submittedAccount || !normalizedMarketType) return { status: 'invalid' }
  const res = await api.post(endpoint, null, {
    params: {
      exchange,
      account: submittedAccount,
      market_type: normalizedMarketType,
    },
  })
  await loadRuntimeSummary({ silent: true })
  return res.data || { status: 'ok' }
}

const requestSpotEarnPositionsRefresh = async (selectedAccount) => {
  const { exchange, account } = splitSelectedAccount(selectedAccount)
  if (!exchange || !account) return { status: 'invalid' }
  const res = await api.post('/positions/runtime/refresh-spot-earn', null, {
    params: {
      exchange,
      account,
    },
  })
  await loadRuntimeSummary({ silent: true })
  return res.data || { status: 'ok' }
}

const requestSinglePositionRefresh = async (
  selectedAccount,
  symbol,
  quoteCurrency,
  marketType = 'FUTURES',
  hyperliquidDexType = '',
  positionSide = '',
  scene = '',
  marginMode = '',
) => {
  const { exchange, account } = splitSelectedAccount(selectedAccount)
  const normalizedMarketType = normalizeMarketType(marketType)
  if (!exchange || !account || !symbol || !quoteCurrency || !normalizedMarketType) {
    return { status: 'invalid' }
  }
  const res = await api.post('/position/refresh-single', null, {
    params: {
      exchange,
      account,
      symbol,
      quote_currency: quoteCurrency,
      market_type: normalizedMarketType,
      hyperliquid_dex_type: hyperliquidDexType || undefined,
      position_side: positionSide || undefined,
      margin_mode: marginMode || undefined,
      scene: scene || undefined,
    },
  })
  await loadRuntimeSummary({ silent: true })
  return res.data || { status: 'ok' }
}

const normalizeAggregationDegree = (value) => {
  const normalized = String(value || '').trim().toLowerCase()
  return ['low', 'medium', 'high', 'maximum'].includes(normalized) ? normalized : ''
}

const updateRuntimeSettings = async ({ refreshIntervalMinutes, aggregationDegree } = {}) => {
  const hasRefreshInterval = refreshIntervalMinutes !== undefined && refreshIntervalMinutes !== null
  const hasAggregationDegree = aggregationDegree !== undefined && aggregationDegree !== null
  const minutes = hasRefreshInterval ? Number.parseInt(refreshIntervalMinutes, 10) : null
  const normalizedAggregationDegree = hasAggregationDegree ? normalizeAggregationDegree(aggregationDegree) : ''
  if (hasRefreshInterval && (!Number.isFinite(minutes) || minutes <= 0)) {
    return { status: 'invalid' }
  }
  if (hasAggregationDegree && !normalizedAggregationDegree) {
    return { status: 'invalid' }
  }
  if (!hasRefreshInterval && !hasAggregationDegree) {
    return { status: 'invalid' }
  }
  const previousSummary = runtimeSummary.value
  const seq = runtimeSettingsSaveSeq.next()
  runtimeSummary.value = {
    ...runtimeSummary.value,
    ...(hasRefreshInterval ? { refresh_interval_minutes: minutes } : {}),
  }
  const payload = {
    ...(hasRefreshInterval ? { refresh_interval_minutes: minutes } : {}),
    ...(hasAggregationDegree ? { aggregation_degree: normalizedAggregationDegree } : {}),
  }
  try {
    const res = await api.post('/positions/runtime/settings', payload)
    const nextSummary = res.data || { items: [] }
    if (runtimeSettingsSaveSeq.isCurrent(seq)) {
      runtimeSummary.value = nextSummary
      runtimeErrorText.value = ''
      runtimeRevision.value += 1
    }
    return nextSummary
  } catch (error) {
    if (runtimeSettingsSaveSeq.isCurrent(seq)) {
      runtimeSummary.value = previousSummary
    }
    throw error
  }
}

export function usePositionRuntimeStore() {
  const isPageRefreshing = usePageRefreshStatus()
  return {
    runtimeSummary,
    runtimeLoading,
    runtimeErrorText,
    runtimeRevision,
    loadRuntimeSummary,
    retainRuntimePolling: () => retainRuntimePolling({ reload: isPageRefreshing() }),
    releaseRuntimePolling,
    findAccountRuntimeItem,
    findBucketRuntimeSnapshot,
    buildBucketCacheFromRuntime,
    getPositionEntryFromRuntime,
    requestRuntimeBucketAction,
    requestSpotEarnPositionsRefresh,
    requestSinglePositionRefresh,
    updateRuntimeSettings,
  }
}
