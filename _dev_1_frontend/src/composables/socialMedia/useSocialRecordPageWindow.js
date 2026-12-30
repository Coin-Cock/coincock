import { onScopeDispose } from 'vue'
import { useAdjacentPageCache } from '@/composables/account/useAdjacentPageCache'

export function useSocialRecordPageWindow({ page, pages, fetchPage }) {
  let controller = new AbortController()
  const cache = useAdjacentPageCache({
    page,
    totalPages: pages,
    fetchPage: target => fetchPage(target, { signal: controller.signal }),
  })

  function clear() {
    controller.abort()
    cache.clearPageCache()
    controller = new AbortController()
  }

  async function read(target, { fromCache = false, locateId, reset = false } = {}) {
    if (reset) clear()
    if (!fromCache) return fetchPage(target, { locateId, signal: controller.signal })

    const result = await cache.loadPageWindow({ targetPage: target }).get(target)
    if (result.status === 'rejected') throw result.reason
    return result.value
  }

  function accept(data, { prefetch = true } = {}) {
    cache.setPageEntry(data.page, data)
    if (prefetch) cache.loadPageWindow({ targetPage: data.page })
  }

  onScopeDispose(clear)
  return { read, accept, clear }
}
