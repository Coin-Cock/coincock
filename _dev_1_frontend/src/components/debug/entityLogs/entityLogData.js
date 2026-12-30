import { shallowRef } from 'vue'
import { readLogBodyCache, TRADE_LOG_SOURCE } from '../logBodyCache'

export const tradeLogSnapshot = shallowRef(null)
export const isMonitorLogKind = (kind) => ['twitter', 'telegram', 'discord'].includes(kind)
let loadingCache

export const publishTradeLogs = (logs) => {
  tradeLogSnapshot.value = [...logs]
}

export const loadCachedTradeLogs = () => {
  if (tradeLogSnapshot.value !== null) return
  if (!loadingCache) {
    loadingCache = readLogBodyCache(TRADE_LOG_SOURCE)
      .then((snapshot) => {
        if (tradeLogSnapshot.value === null) publishTradeLogs(snapshot?.items ?? [])
      })
      .catch(() => {})
      .finally(() => { loadingCache = undefined })
  }
  return loadingCache
}

export const logTimestamp = (log) => Date.parse(log.time_iso) || 0

export const logIdentity = (log) =>
  JSON.stringify([log.time_iso, log.time, log.tag, log.msg, log.marker])

export const matchesRecordLog = (log, id) => {
  const tag = String(log.tag || '')
  return tag === id || tag.endsWith(`-${id}`)
}

export const mergeEntityLogs = (...groups) => {
  const unique = new Map()
  groups.flat().forEach((log) => unique.set(logIdentity(log), log))
  return [...unique.values()].sort((a, b) => logTimestamp(a) - logTimestamp(b))
}
