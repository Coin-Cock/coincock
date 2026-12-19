import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'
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
      const res = await api.get('/orders/runtime')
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
    refresh: '/orders/runtime/refresh',
    connect: '/orders/runtime/connect',
    disconnect: '/orders/runtime/disconnect',
    reconnect: '/orders/runtime/reconnect',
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

const updateRuntimeSettings = async ({ refreshIntervalMinutes } = {}) => {
  const hasRefreshInterval = refreshIntervalMinutes !== undefined && refreshIntervalMinutes !== null
  const minutes = hasRefreshInterval ? Number.parseInt(refreshIntervalMinutes, 10) : null
  if (!hasRefreshInterval || !Number.isFinite(minutes) || minutes <= 0) {
    return { status: 'invalid' }
  }

  const previousSummary = runtimeSummary.value
  const seq = runtimeSettingsSaveSeq.next()
  runtimeSummary.value = {
    ...runtimeSummary.value,
    refresh_interval_minutes: minutes,
  }

  try {
    const res = await api.post('/orders/runtime/settings', {
      refresh_interval_minutes: minutes,
    })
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

export function useOrderRuntimeStore() {
  const isPageRefreshing = usePageRefreshStatus()
  return {
    runtimeSummary,
    runtimeLoading,
    runtimeErrorText,
    runtimeRevision,
    loadRuntimeSummary,
    retainRuntimePolling: () => retainRuntimePolling({ reload: isPageRefreshing() }),
    releaseRuntimePolling,
    requestRuntimeBucketAction,
    updateRuntimeSettings,
  }
}
