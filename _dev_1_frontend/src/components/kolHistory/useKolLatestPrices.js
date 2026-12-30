import { onScopeDispose, ref, watch } from 'vue'
import api from '@/services/api/client'

function readPreference(storageKey) {
  try {
    return localStorage.getItem(storageKey) !== 'false'
  } catch {
    return true
  }
}

export function useKolLatestPrices(path) {
  const storageKey = 'trade_kol_history_show_latest_prices:' + path()
  const enabled = ref(readPreference(storageKey))
  const latest = ref({})
  const updating = ref(false)
  let request

  function cancel({ clear = false } = {}) {
    request?.abort()
    request = null
    updating.value = false
    if (clear) latest.value = {}
  }

  async function update(rows, { clear = false } = {}) {
    cancel({ clear })
    if (!enabled.value || !rows.length) return

    const current = new AbortController()
    request = current
    updating.value = true
    const endpoint = path() + '/latest-prices'
    const ids = rows.map(row => row.id)
    const snapshot = {}
    let minute
    try {
      // Bound each request without limiting users who configured larger pages.
      for (let offset = 0; offset < ids.length; offset += 20) {
        const batch = ids.slice(offset, offset + 20)
        try {
          const { data } = await api.post(endpoint, { call_ids: batch, minute }, { signal: current.signal, timeout: 90_000 })
          if (request !== current) return
          minute = data.minute
          for (const id of batch) snapshot[id] = data.prices[id] ?? null
        } catch {
          if (request !== current) return
          for (const id of batch) snapshot[id] = null
        }
      }
      if (request === current) latest.value = snapshot
    } finally {
      if (request === current) {
        request = null
        updating.value = false
      }
    }
  }

  watch(enabled, (value) => {
    try {
      localStorage.setItem(storageKey, String(value))
    } catch {
      // The current session can still use the toggle.
    }
    if (!value) cancel({ clear: true })
  }, { flush: 'sync' })
  onScopeDispose(cancel)

  return { enabled, latest, updating, update, cancel }
}
