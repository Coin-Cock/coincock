import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

export const CF_SWING_AUTO_CLEAR_INVALID_AUTO_ORDER_HISTORY_DEFAULT = true

const cfSwingAutoClearInvalidAutoOrderHistory = ref(
  CF_SWING_AUTO_CLEAR_INVALID_AUTO_ORDER_HISTORY_DEFAULT,
)
const cfSwingAutoOrderHistoryCleanupSettingsReady = ref(false)
const cfSwingAutoOrderHistoryCleanupSettingsLoading = ref(false)
const cfSwingAutoOrderHistoryCleanupSaveSeq = createMutationSequence()

let loadCfSwingAutoOrderHistoryCleanupSettingsPromise = null

const normalizeBooleanSetting = (
  value,
  fallback = CF_SWING_AUTO_CLEAR_INVALID_AUTO_ORDER_HISTORY_DEFAULT,
) => {
  if (value === undefined || value === null) return Boolean(fallback)
  if (typeof value === 'boolean') return value
  const normalized = String(value).trim().toLowerCase()
  if (['true', '1', 'yes', 'on'].includes(normalized)) return true
  if (['false', '0', 'no', 'off'].includes(normalized)) return false
  return Boolean(fallback)
}

const applyCfSwingAutoOrderHistoryCleanupSettingsPayload = (payload = {}) => {
  cfSwingAutoClearInvalidAutoOrderHistory.value = normalizeBooleanSetting(
    payload?.auto_clear_invalid_auto_order_history,
  )
  return {
    autoClearInvalidAutoOrderHistory: cfSwingAutoClearInvalidAutoOrderHistory.value,
  }
}

export function useCfSwingAutoOrderHistoryCleanupSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const loadCfSwingAutoOrderHistoryCleanupSettings = async () => {
    if (loadCfSwingAutoOrderHistoryCleanupSettingsPromise) {
      return loadCfSwingAutoOrderHistoryCleanupSettingsPromise
    }

    cfSwingAutoOrderHistoryCleanupSettingsLoading.value = true
    loadCfSwingAutoOrderHistoryCleanupSettingsPromise = api
      .get('/settings/cfswing-auto-order-history-cleanup')
      .then(({ data }) => {
        applyCfSwingAutoOrderHistoryCleanupSettingsPayload(data || {})
        cfSwingAutoOrderHistoryCleanupSettingsReady.value = true
        return data || {}
      })
      .finally(() => {
        cfSwingAutoOrderHistoryCleanupSettingsLoading.value = false
        loadCfSwingAutoOrderHistoryCleanupSettingsPromise = null
      })

    return loadCfSwingAutoOrderHistoryCleanupSettingsPromise
  }

  const ensureCfSwingAutoOrderHistoryCleanupSettingsLoaded = async () => {
    if (cfSwingAutoOrderHistoryCleanupSettingsReady.value && !isPageRefreshing()) return
    await loadCfSwingAutoOrderHistoryCleanupSettings()
  }

  const updateCfSwingAutoOrderHistoryCleanupSettings = async ({
    autoClearInvalidAutoOrderHistory,
  } = {}) => {
    const payload = {}
    const previousPayload = {
      auto_clear_invalid_auto_order_history: cfSwingAutoClearInvalidAutoOrderHistory.value,
    }
    if (autoClearInvalidAutoOrderHistory !== undefined) {
      payload.auto_clear_invalid_auto_order_history = normalizeBooleanSetting(
        autoClearInvalidAutoOrderHistory,
        cfSwingAutoClearInvalidAutoOrderHistory.value,
      )
    }
    if (!Object.keys(payload).length) return previousPayload

    const seq = cfSwingAutoOrderHistoryCleanupSaveSeq.next()
    const optimisticPayload = {
      auto_clear_invalid_auto_order_history:
        payload.auto_clear_invalid_auto_order_history !== undefined
          ? payload.auto_clear_invalid_auto_order_history
          : previousPayload.auto_clear_invalid_auto_order_history,
    }
    applyCfSwingAutoOrderHistoryCleanupSettingsPayload(optimisticPayload)

    try {
      const { data } = await api.post(
        '/settings/cfswing-auto-order-history-cleanup',
        payload,
      )
      const nextPayload = data || optimisticPayload
      if (cfSwingAutoOrderHistoryCleanupSaveSeq.isCurrent(seq)) {
        applyCfSwingAutoOrderHistoryCleanupSettingsPayload(nextPayload)
        cfSwingAutoOrderHistoryCleanupSettingsReady.value = true
      }
      return nextPayload
    } catch (error) {
      if (cfSwingAutoOrderHistoryCleanupSaveSeq.isCurrent(seq)) {
        applyCfSwingAutoOrderHistoryCleanupSettingsPayload(previousPayload)
      }
      throw error
    }
  }

  return {
    cfSwingAutoClearInvalidAutoOrderHistory,
    cfSwingAutoOrderHistoryCleanupSettingsReady,
    cfSwingAutoOrderHistoryCleanupSettingsLoading,
    loadCfSwingAutoOrderHistoryCleanupSettings,
    ensureCfSwingAutoOrderHistoryCleanupSettingsLoaded,
    updateCfSwingAutoOrderHistoryCleanupSettings,
  }
}
