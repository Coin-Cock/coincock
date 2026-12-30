import { computed, onScopeDispose, ref, watch } from 'vue'
import { useAdjacentPageCache } from '@/composables/account/useAdjacentPageCache'

export function useMonitorArchivePages({ accountId, pageSize, objectKey, fetchPage, emit, active = () => true }) {
  const page = ref(1)
  const totalPages = ref(0)
  const loading = ref(false)
  const failed = ref(false)
  let request = 0

  const { currentRecords: records, clearPageCache, loadPageWindow } = useAdjacentPageCache({
    page,
    totalPages: computed(() => totalPages.value || page.value),
    fetchPage: (targetPage) => fetchPage({
      accountId: accountId?.(), page: targetPage, pageSize: pageSize.value, objectKey: objectKey?.value,
    }),
  })

  function setLoading(value) {
    loading.value = value
    emit('loading-change', value)
  }

  async function load(targetPage, { force = false, reset = false } = {}) {
    const currentRequest = ++request
    if (reset) {
      clearPageCache()
      totalPages.value = 0
    }
    page.value = targetPage
    failed.value = false
    if ((accountId && !accountId()) || !active()) {
      setLoading(false)
      emit('storage-usage-change', { recordBytes: 0, mediaBytes: 0, totalBytes: 0 })
      return
    }
    setLoading(true)
    try {
      const results = loadPageWindow({ targetPage, force })
      const current = await results.get(targetPage)
      if (currentRequest !== request || !active()) return
      if (current?.status === 'rejected') throw current.reason
      if (!current?.value) return
      const { pagination, storageUsage } = current.value
      totalPages.value = pagination.total_pages
      if (pagination.page !== targetPage) {
        await load(pagination.page, { force, reset: true })
        return
      }
      emit('storage-usage-change', storageUsage)
      if (targetPage < totalPages.value && !results.has(targetPage + 1)) loadPageWindow({ targetPage })
    } catch {
      if (currentRequest === request) failed.value = true
    } finally {
      if (currentRequest === request) setLoading(false)
    }
  }

  const refresh = () => load(page.value, { force: true })
  const selectPage = (targetPage) => load(targetPage)
  watch([pageSize, ...(accountId ? [accountId] : []), ...(objectKey ? [objectKey] : [])], () => {
    void load(1, { reset: true })
  }, { flush: 'post' })
  onScopeDispose(() => {
    request += 1
    clearPageCache()
    setLoading(false)
  })
  return {
    page, totalPages, records, loading, failed, refresh, selectPage,
    loadFreshPage: (targetPage) => load(targetPage, { force: true, reset: true }),
    reload: () => load(page.value, { force: true, reset: true }),
  }
}
