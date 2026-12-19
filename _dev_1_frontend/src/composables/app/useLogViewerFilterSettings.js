import { ref, watch } from 'vue'
import { isWebsiteDemo } from '@/websiteDemo/mode'

const filters = {
  showMeta: { storageKey: 'trade_log_show_meta', defaultValue: true },
  showFeedLogs: { storageKey: 'trade_log_show_feed', defaultValue: false },
  showPositionLogs: { storageKey: 'trade_log_show_position', defaultValue: false },
  showOrdersLogs: { storageKey: 'trade_log_show_orders', defaultValue: false },
  showSlotConfigLogs: { storageKey: 'trade_log_show_slot_config', defaultValue: false },
  showHistoryLogs: { storageKey: 'trade_log_show_history', defaultValue: false },
  showAuthLogs: { storageKey: 'trade_log_show_auth', defaultValue: true },
  showSettingsLogs: { storageKey: 'trade_log_show_settings', defaultValue: false },
  showWickLogs: { storageKey: 'trade_log_show_wick', defaultValue: false },
  showTwapLogs: { storageKey: 'trade_log_show_twap_family', defaultValue: false },
}

const readStoredBoolean = (storageKey, fallback) => {
  try {
    const rawValue = localStorage.getItem(storageKey)
    if (rawValue === null) return fallback
    return rawValue === 'true'
  } catch {
    return fallback
  }
}

const persistStoredBoolean = (storageKey, value) => {
  try {
    localStorage.setItem(storageKey, value ? 'true' : 'false')
  } catch {
    // ignore localStorage persistence failures
  }
}

const filterEntries = Object.entries(filters)
const models = Object.fromEntries(filterEntries.map(([key, { storageKey, defaultValue }]) => {
  if (isWebsiteDemo) return [key, ref(true)]
  const model = ref(readStoredBoolean(storageKey, defaultValue))
  watch(model, (value) => persistStoredBoolean(storageKey, value), { flush: 'sync' })
  return [key, model]
}))

export const normalizeLogViewerFilters = (snapshot) => Object.fromEntries(
  filterEntries.map(([key, { defaultValue }]) => [
    key, typeof snapshot?.[key] === 'boolean' ? snapshot[key] : defaultValue,
  ]),
)

const buildLogViewerFilterSnapshot = () => Object.fromEntries(
  filterEntries.map(([key]) => [key, models[key].value]),
)

const applyLogViewerFilterSettings = (snapshot) => {
  const normalized = normalizeLogViewerFilters(snapshot)
  for (const [key, model] of Object.entries(models)) model.value = normalized[key]
  return normalized
}

export function useLogViewerFilterSettings() {
  return {
    ...models,
    buildLogViewerFilterSnapshot,
    applyLogViewerFilterSettings,
    logViewerFilterDefaults: normalizeLogViewerFilters(),
  }
}
