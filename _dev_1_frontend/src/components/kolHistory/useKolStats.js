import { onScopeDispose, reactive, ref, watch } from 'vue'
import { useSocialRecordPageWindow } from '@/composables/socialMedia/useSocialRecordPageWindow'
import { kolStatsPageSize } from '@/composables/user/useSocialMonitorRecordPageSize'
import { useSidebarNavigation } from '@/composables/app/useSidebarNavigation'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { kolPath, kolText } from './useKolHistory'

const pendingWrites = new Map()

function useOrder(id) {
  const key = 'trade_kol_history_order:' + id
  const order = reactive({ active: 'time', time: true, roi: true })
  try {
    const saved = JSON.parse(localStorage.getItem(key))
    if (['time', 'roi'].includes(saved?.active) && typeof saved.time === 'boolean' && typeof saved.roi === 'boolean') {
      Object.assign(order, saved)
    }
  } catch { /* Storage is optional. */ }
  function sortBy(field) {
    if (order.active === field) order[field] = !order[field]
    else order.active = field
    try { localStorage.setItem(key, JSON.stringify(order)) } catch { /* Session only. */ }
  }
  return { order, sortBy }
}

export function useKolStats(id) {
  const path = kolPath + '/' + id + '/stats'
  const { order, sortBy } = useOrder(id)
  const { activeNavId } = useSidebarNavigation()
  const size = kolStatsPageSize.size
  const scope = ref(null)
  const saving = reactive(new Set())
  const summary = ref(null)
  const busy = ref(false)
  const failed = ref(false)
  const expired = ref(false)
  const loading = ref(false)
  const records = ref([])
  const page = ref(1)
  const pages = ref(1)
  let sequence = 0
  let calculation
  let disposed = false
  const windowCache = useSocialRecordPageWindow({
    page, pages,
    async fetchPage(target, { signal }) {
      const params = { page: target, page_size: size.value, sort: order.active, descending: order[order.active] }
      const { data } = await api.get(path + '/' + summary.value.token, { params, signal })
      return data
    },
  })

  async function loadPage(target, reset = false) {
    if (!summary.value || expired.value) return
    const current = ++sequence
    loading.value = true
    failed.value = false
    try {
      const data = await windowCache.read(target, { reset, fromCache: !reset })
      if (sequence !== current) return
      records.value = data.records
      page.value = data.page
      pages.value = data.pages
      windowCache.accept(data)
    } catch (error) {
      if (sequence !== current) return
      if (error.response?.status === 410) expire()
      else failed.value = true
    } finally {
      if (sequence === current) loading.value = false
    }
  }

  function expire() {
    expired.value = true
    windowCache.clear()
  }

  async function refresh() {
    if (disposed || saving.size) return
    calculation?.abort()
    const current = new AbortController()
    calculation = current
    const signal = current.signal
    sequence++
    windowCache.clear()
    busy.value = true
    expired.value = false
    failed.value = false
    loading.value = false
    summary.value = null
    records.value = []
    pages.value = 1
    page.value = 1
    try {
      if (pendingWrites.has(id)) {
        await Promise.allSettled([...pendingWrites.get(id)])
        if (signal.aborted) return
      }
      if (!scope.value) {
        const response = await api.get(path + '/scope', { signal })
        if (signal.aborted) return
        scope.value = response.data
      }
      const { data } = await api.post(path, null, { signal, timeout: 0 })
      if (signal.aborted) return
      scope.value = data.scope
      summary.value = data
      void loadPage(1, true)
    } catch {
      if (!signal.aborted) failed.value = true
    } finally {
      if (!signal.aborted) busy.value = false
    }
  }

  async function toggle(field) {
    if (!scope.value || saving.has(field)) return
    saving.add(field)
    const write = api.put(path + '/scope', { scope: field, enabled: !scope.value[field] })
    if (!pendingWrites.has(id)) pendingWrites.set(id, new Set())
    const writes = pendingWrites.get(id)
    writes.add(write)
    try {
      const { data } = await write
      scope.value[field] = data[field]
    } catch {
      if (!disposed) window.alert(tGlobal(kolText + 'failed'))
    } finally {
      writes.delete(write)
      if (!writes.size) pendingWrites.delete(id)
      saving.delete(field)
      if (!saving.size) void refresh()
    }
  }

  watch([size, order], () => loadPage(1, true))
  watch(activeNavId, nav => {
    if (nav === 'social-media-monitor' && !saving.size) {
      scope.value = null
      void refresh()
    }
  })
  void refresh()
  onScopeDispose(() => {
    disposed = true
    sequence++
    calculation?.abort()
  })
  return { path, order, sortBy, scope, saving, summary, busy, failed, expired, expire, loading, records, page, pages, loadPage, refresh, toggle }
}
