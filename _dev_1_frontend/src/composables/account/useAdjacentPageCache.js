import { computed, ref, unref } from 'vue'

const normalizePageNumber = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0) return 1
  return Math.trunc(numeric)
}

const normalizeTotalPages = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0) return 0
  return Math.max(1, Math.trunc(numeric))
}

const resolveWindowPages = (page, totalPages) => {
  const currentPage = normalizePageNumber(page)
  const normalizedTotalPages = normalizeTotalPages(totalPages)
  const maxPage = normalizedTotalPages || currentPage + 1
  const pages = []
  if (currentPage > 1) pages.push(currentPage - 1)
  pages.push(currentPage)
  if (currentPage < maxPage) pages.push(currentPage + 1)
  return pages
}

export function useAdjacentPageCache({
  page,
  totalPages,
  fetchPage,
  getRecords = (entry) => entry?.records,
} = {}) {
  if (typeof fetchPage !== 'function') {
    throw new TypeError('useAdjacentPageCache requires fetchPage')
  }

  const entries = ref(new Map())
  const loadingPages = ref(new Set())
  const activeWindowPages = ref(new Set())

  let cacheScopeSeq = 0
  let loadingTokenSeq = 0
  const loadingPageTokens = new Map()
  const loadingPagePromises = new Map()

  const currentPageNumber = computed(() => normalizePageNumber(unref(page)))
  const currentEntry = computed(() => entries.value.get(currentPageNumber.value) || null)
  const currentRecords = computed(() => {
    const records = getRecords(currentEntry.value)
    return Array.isArray(records) ? records : []
  })
  const isCurrentPageCached = computed(() => entries.value.has(currentPageNumber.value))
  const isCurrentPageLoading = computed(() => loadingPages.value.has(currentPageNumber.value))
  const isCurrentPagePending = computed(() => !isCurrentPageCached.value && isCurrentPageLoading.value)
  const isAnyPageLoading = computed(() => loadingPages.value.size > 0)

  const commitLoadingPages = () => {
    loadingPages.value = new Set(loadingPageTokens.keys())
  }

  const pruneToWindow = (windowPages) => {
    const windowSet = new Set(windowPages)
    activeWindowPages.value = windowSet
    entries.value = new Map([...entries.value.entries()].filter(([pageNumber]) => windowSet.has(pageNumber)))
    for (const pageNumber of [...loadingPageTokens.keys()]) {
      if (!windowSet.has(pageNumber)) {
        loadingPageTokens.delete(pageNumber)
        loadingPagePromises.delete(pageNumber)
      }
    }
    commitLoadingPages()
  }

  const clearPageCache = () => {
    cacheScopeSeq += 1
    entries.value = new Map()
    activeWindowPages.value = new Set()
    loadingPageTokens.clear()
    loadingPagePromises.clear()
    commitLoadingPages()
  }

  const setPageEntry = (pageNumber, entry) => {
    const normalizedPage = normalizePageNumber(pageNumber)
    entries.value = new Map(entries.value).set(normalizedPage, entry || null)
  }

  const loadPageNumber = async (pageNumber, { force = false, scopeSeq = cacheScopeSeq } = {}) => {
    const normalizedPage = normalizePageNumber(pageNumber)
    if (!force && entries.value.has(normalizedPage)) return entries.value.get(normalizedPage)
    if (loadingPagePromises.has(normalizedPage)) return loadingPagePromises.get(normalizedPage)

    const loadingToken = ++loadingTokenSeq
    loadingPageTokens.set(normalizedPage, loadingToken)
    commitLoadingPages()

    const loadingPromise = (async () => {
      const entry = await fetchPage(normalizedPage)
      if (scopeSeq !== cacheScopeSeq) return null
      if (loadingPageTokens.get(normalizedPage) !== loadingToken) return null
      if (!activeWindowPages.value.has(normalizedPage)) return null
      setPageEntry(normalizedPage, entry)
      return entry
    })()
    loadingPagePromises.set(normalizedPage, loadingPromise)

    try {
      return await loadingPromise
    } finally {
      if (loadingPageTokens.get(normalizedPage) === loadingToken) {
        loadingPageTokens.delete(normalizedPage)
        loadingPagePromises.delete(normalizedPage)
        commitLoadingPages()
      }
    }
  }

  const loadPageWindow = ({ targetPage = unref(page), force = false, reset = false } = {}) => {
    if (reset) clearPageCache()
    const normalizedTargetPage = normalizePageNumber(targetPage)
    const windowPages = resolveWindowPages(normalizedTargetPage, unref(totalPages))
    const scopeSeq = cacheScopeSeq
    pruneToWindow(windowPages)
    return new Map(windowPages.map((pageNumber) => [
      pageNumber,
      loadPageNumber(pageNumber, { force, scopeSeq })
        .then((value) => ({ page: pageNumber, status: 'fulfilled', value }))
        .catch((reason) => ({ page: pageNumber, status: 'rejected', reason })),
    ]))
  }

  const ensurePageWindow = (options) => Promise.all(loadPageWindow(options).values())

  return {
    entries,
    currentEntry,
    currentRecords,
    isCurrentPageCached,
    isCurrentPageLoading,
    isCurrentPagePending,
    isAnyPageLoading,
    clearPageCache,
    ensurePageWindow,
    loadPageWindow,
    setPageEntry,
  }
}
