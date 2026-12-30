export const OFFICIAL_NOTICES_DIRECTORY = 'official-notices'
export const OFFICIAL_NOTICES_FILENAME = '官方通知.json'
const sourceUrl = `https://coincock.app/${OFFICIAL_NOTICES_DIRECTORY}/`

export const OFFICIAL_NOTICE_LOCALES = ['zh-MY', 'en']
export const OFFICIAL_NOTICE_PRIORITIES = Object.freeze(['normal', 'important', 'urgent'])
const idPattern = /^[a-z0-9][a-z0-9._-]{0,127}$/i
const utcDateTimePattern = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/
const isNonEmptyText = (value) => typeof value === 'string' && value.trim().length > 0
const revisionPattern = /^[a-f0-9]{24}$/
const sourceNoticeFields = ['id', 'publishedAt', 'priority', 'content']

export const officialNoticeAssetName = (revision, locale, position) => `${revision}-${locale}-${position}.json`

function parseMetadata(item) {
  const { id, publishedAt, priority } = item ?? {}
  if (typeof id !== 'string' || !idPattern.test(id)) throw new Error('Invalid notification ID')
  if (!OFFICIAL_NOTICE_PRIORITIES.includes(priority)) throw new Error('Invalid notification priority')
  const timestamp = Date.parse(publishedAt)
  if (
    typeof publishedAt !== 'string' ||
    !utcDateTimePattern.test(publishedAt) ||
    !Number.isFinite(timestamp) ||
    new Date(timestamp).toISOString() !== publishedAt.replace(/Z$/, '.000Z')
  ) {
    throw new Error(`Invalid UTC publication date for notification ${id}`)
  }

  return { id, publishedAt, priority, timestamp }
}

function parseTranslation(translation) {
  const { title, body } = translation ?? {}
  if (!isNonEmptyText(title) || !isNonEmptyText(body)) {
    throw new Error('Missing notification title or body')
  }
  return { title, body }
}

function parseLocalizedNotice(item) {
  return { ...parseMetadata(item), ...parseTranslation(item) }
}

export function parseOfficialNotifications(feed) {
  if (!Array.isArray(feed?.notifications)) {
    throw new Error('Expected a notifications array')
  }

  const ids = new Set()
  const notifications = []
  for (const item of feed.notifications) {
    if (!item || typeof item !== 'object' || Object.keys(item).some((key) => !sourceNoticeFields.includes(key))) {
      throw new Error('Invalid notification source fields')
    }
    const notice = parseMetadata(item)
    if (ids.has(notice.id)) throw new Error(`Duplicate notification ID: ${notice.id}`)
    ids.add(notice.id)
    const content = Object.fromEntries(
      OFFICIAL_NOTICE_LOCALES.map((locale) => [locale, parseTranslation(item.content?.[locale])]),
    )
    notifications.push({ ...notice, content })
  }

  return notifications.sort((first, second) => second.timestamp - first.timestamp)
}

async function fetchNoticeJson(filename, signal) {
  const response = await fetch(new URL(encodeURIComponent(filename), sourceUrl), {
    cache: 'no-cache',
    credentials: 'omit',
    redirect: 'error',
    referrerPolicy: 'no-referrer',
    signal,
  })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response.json()
}

export async function fetchOfficialNoticeIndex(signal) {
  const { count, revision, notices } = await fetchNoticeJson(OFFICIAL_NOTICES_FILENAME, signal)
  if (
    !Number.isSafeInteger(count) || count < 0 ||
    typeof revision !== 'string' || !revisionPattern.test(revision) ||
    !Array.isArray(notices) || notices.length !== count ||
    notices.some((notice) => typeof notice?.id !== 'string' || !idPattern.test(notice.id) ||
      !OFFICIAL_NOTICE_PRIORITIES.includes(notice.priority)) ||
    new Set(notices.map(({ id }) => id)).size !== count
  ) {
    throw new Error('Invalid notification index')
  }
  return { count, revision, notices }
}

function fetchOfficialNoticeRange(revision, locale, start, end, signal) {
  const requests = []
  for (let position = start; position < end; position += 1) {
    requests.push(
      fetchNoticeJson(officialNoticeAssetName(revision, locale, position), signal).then(parseLocalizedNotice),
    )
  }
  return Promise.all(requests)
}

async function fetchWithFreshIndex(load, signal) {
  for (let attempt = 0; ; attempt += 1) {
    signal.throwIfAborted()
    const controller = new AbortController()
    const abort = () => controller.abort()
    signal.addEventListener('abort', abort, { once: true })
    const timeout = setTimeout(abort, 5000)
    try {
      return await load(controller.signal)
    } catch (error) {
      if (attempt === 1 || signal.aborted) throw error
    } finally {
      clearTimeout(timeout)
      signal.removeEventListener('abort', abort)
      abort()
    }
  }
}

async function loadOfficialNoticePage(requestedPage, pageSize, locale, signal, targetId, pageCache) {
  const { count, revision, notices: index } = await fetchOfficialNoticeIndex(signal)
  const targetPosition = targetId ? index.findIndex(({ id }) => id === targetId) : -1
  const totalPages = Math.max(1, Math.ceil(count / pageSize))
  const page = targetPosition >= 0
    ? Math.floor(targetPosition / pageSize) + 1
    : Math.min(requestedPage, totalPages)
  const key = (number) => `${revision}:${locale}:${pageSize}:${number}`
  const neighbors = [page - 1, page + 1].filter((number) => number >= 1 && number <= totalPages)
  const keep = new Set([page, ...neighbors].map(key))
  for (const cacheKey of pageCache.keys()) {
    if (!keep.has(cacheKey)) pageCache.delete(cacheKey)
  }

  const loadPageBody = async (number, pageSignal) => {
    const cacheKey = key(number)
    if (pageCache.has(cacheKey)) return pageCache.get(cacheKey)
    const start = (number - 1) * pageSize
    const end = Math.min(start + pageSize, count)
    const notices = await fetchOfficialNoticeRange(revision, locale, start, end, pageSignal)
    if (notices.some(({ id }, offset) => id !== index[start + offset].id)) {
      throw new Error('Notification page does not match the index')
    }
    pageSignal.throwIfAborted()
    pageCache.set(cacheKey, notices)
    return notices
  }

  const notices = await loadPageBody(page, signal)
  const prefetch = (prefetchSignal) => Promise.allSettled(neighbors.map((number) =>
    loadPageBody(number, prefetchSignal),
  ))
  return { page, totalPages, notices, targetFound: targetPosition >= 0, prefetch }
}

export function fetchOfficialNoticePage(requestedPage, pageSize, locale, signal, targetId, pageCache) {
  return fetchWithFreshIndex((attemptSignal) =>
    loadOfficialNoticePage(requestedPage, pageSize, locale, attemptSignal, targetId, pageCache), signal)
}

export function fetchPublishedNoticeIds(signal) {
  return fetchWithFreshIndex(async (attemptSignal) => {
    const { notices } = await fetchOfficialNoticeIndex(attemptSignal)
    return notices.map(({ id }) => id)
  }, signal)
}
