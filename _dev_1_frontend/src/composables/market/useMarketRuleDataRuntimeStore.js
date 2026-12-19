import { ref } from 'vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'

const settingsSnapshot = ref({ enabled: false, unused_retention_days: 7, update_interval_hours: 24 })
const settingsLoading = ref(false)
const runtimeSummary = ref({ items: [] })
const runtimeLoading = ref(false)
const errorText = ref('')
let timer = null
let retainCount = 0
let generation = 0
let pending = null

const loadRuntimeSummary = async () => {
  if (!settingsSnapshot.value.enabled) return
  if (pending) return pending
  const requestGeneration = generation
  runtimeLoading.value = true
  pending = (async () => {
    try {
      const { data } = await api.get('/market-rule-data/runtime')
      if (requestGeneration === generation && settingsSnapshot.value.enabled) runtimeSummary.value = data
      errorText.value = ''
    } catch {
      errorText.value = tGlobal('ui.app.text.market_rule_data_load_failed')
    } finally {
      runtimeLoading.value = false
      pending = null
    }
  })()
  return pending
}

const stop = () => {
  generation += 1
  clearTimeout(timer)
  timer = null
}
const poll = async () => {
  const current = generation
  await loadRuntimeSummary()
  if (current === generation && retainCount && settingsSnapshot.value.enabled) timer = setTimeout(poll, 5000)
}
const retainRuntimePolling = async () => {
  retainCount += 1
  if (retainCount !== 1) return
  settingsLoading.value = true
  try {
    const { data } = await api.get('/settings/market-rule-data')
    settingsSnapshot.value = data
    if (retainCount && data.enabled) await poll()
  } catch {
    errorText.value = tGlobal('ui.app.text.market_rule_data_load_failed')
  } finally {
    settingsLoading.value = false
  }
}
const releaseRuntimePolling = () => {
  retainCount = Math.max(0, retainCount - 1)
  if (!retainCount) stop()
}
const updateSettings = async (payload) => {
  settingsLoading.value = true
  try {
    const { data } = await api.post('/settings/market-rule-data', payload)
    settingsSnapshot.value = data
    stop()
    if (data.enabled && retainCount) void poll()
    errorText.value = ''
  } catch (error) {
    errorText.value = tGlobal('ui.app.text.market_rule_data_save_failed')
    throw error
  } finally {
    settingsLoading.value = false
  }
}

export function useMarketRuleDataRuntimeStore() {
  return { settingsSnapshot, settingsLoading, runtimeSummary, runtimeLoading, errorText,
    retainRuntimePolling, releaseRuntimePolling, updateSettings, loadRuntimeSummary }
}
