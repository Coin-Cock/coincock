const SYMBOL_HISTORY_KEY = 'trade-symbol-history'
const QUOTE_SYMBOL_HISTORY_KEY = 'trade-quote-symbol-history'
const SYMBOL_HISTORY_LIMIT = 300
export const SYMBOL_HISTORY_UPDATED_EVENT = 'trade-symbol-history-updated'
export const QUOTE_SYMBOL_HISTORY_UPDATED_EVENT = 'trade-quote-symbol-history-updated'

const normalizeBaseSymbol = (value) => {
  const raw = String(value || '').trim().toUpperCase()
  if (!raw) return ''
  const base = raw.includes('/') ? raw.split('/')[0] : raw
  if (!base || base === 'MULTI') return ''
  return base
}

const normalizeQuoteSymbol = (value) => {
  const raw = String(value || '').trim().toUpperCase()
  if (!raw) return ''
  return raw.includes('/') ? raw.split('/').pop() || '' : raw
}

const normalizeHitCount = (value) => {
  const n = Number(value)
  if (!Number.isFinite(n)) return 0
  const i = Math.floor(n)
  return i > 0 ? i : 0
}

const sortHistoryByPriority = (items) => {
  return [...items].sort((a, b) => {
    const countA = normalizeHitCount(a?.count)
    const countB = normalizeHitCount(b?.count)
    if (countA !== countB) return countB - countA
    return String(a?.symbol || '').localeCompare(String(b?.symbol || ''))
  })
}

const sanitizeHistoryArray = (source, normalizeSymbol = normalizeBaseSymbol) => {
  if (!Array.isArray(source)) return []
  const counts = new Map()

  for (const item of source) {
    const base = normalizeSymbol(item?.symbol)
    const count = normalizeHitCount(item?.count)
    if (!base || count <= 0) continue
    counts.set(base, (counts.get(base) || 0) + count)
  }

  const merged = Array.from(counts.entries()).map(([symbol, count]) => ({ symbol, count }))
  return sortHistoryByPriority(merged).slice(0, SYMBOL_HISTORY_LIMIT)
}

export const readSymbolHistory = () => {
  if (typeof localStorage === 'undefined') return []
  try {
    const parsed = JSON.parse(localStorage.getItem(SYMBOL_HISTORY_KEY) || '[]')
    return sanitizeHistoryArray(parsed)
  } catch {
    return []
  }
}

export const readQuoteSymbolHistory = () => {
  if (typeof localStorage === 'undefined') return []
  try {
    const parsed = JSON.parse(localStorage.getItem(QUOTE_SYMBOL_HISTORY_KEY) || '[]')
    return sanitizeHistoryArray(parsed, normalizeQuoteSymbol)
  } catch {
    return []
  }
}

const dispatchHistoryUpdatedEvent = (eventName, history) => {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent(eventName, {
      detail: history,
    }),
  )
}

const writeHistory = (storageKey, eventName, history, normalizeSymbol) => {
  const sanitized = sanitizeHistoryArray(history, normalizeSymbol)
  if (typeof localStorage !== 'undefined') {
    try {
      localStorage.setItem(storageKey, JSON.stringify(sanitized))
    } catch {
      // ignore write failures
    }
  }
  dispatchHistoryUpdatedEvent(eventName, sanitized)
  return sanitized
}

const writeSymbolHistory = (history) =>
  writeHistory(SYMBOL_HISTORY_KEY, SYMBOL_HISTORY_UPDATED_EVENT, history, normalizeBaseSymbol)

const writeQuoteSymbolHistory = (history) =>
  writeHistory(
    QUOTE_SYMBOL_HISTORY_KEY,
    QUOTE_SYMBOL_HISTORY_UPDATED_EVENT,
    history,
    normalizeQuoteSymbol,
  )

const getSuggestedByPrefix = (history, partial, normalizeSymbol) => {
  const prefix = normalizeSymbol(partial)
  if (!prefix || !Array.isArray(history)) return ''

  let bestSymbol = ''
  let bestCount = -1
  for (const item of history) {
    const candidate = normalizeSymbol(item?.symbol)
    if (!candidate || candidate === prefix || !candidate.startsWith(prefix)) continue
    const count = normalizeHitCount(item?.count)
    if (
      count > bestCount ||
      (count === bestCount && candidate.localeCompare(bestSymbol) < 0)
    ) {
      bestSymbol = candidate
      bestCount = count
    }
  }
  return bestSymbol
}

export const getSuggestedSymbolByPrefix = (history, partial) =>
  getSuggestedByPrefix(history, partial, normalizeBaseSymbol)

export const getSuggestedQuoteSymbolByPrefix = (history, partial) =>
  getSuggestedByPrefix(history, partial, normalizeQuoteSymbol)

const addSymbolToHistoryPool = ({
  symbol,
  readHistory,
  writeHistoryFn,
  normalizeSymbol,
}) => {
  const base = normalizeSymbol(symbol)
  if (!base) return readHistory()

  const current = readHistory()
  const counts = new Map()
  for (const item of current) {
    const key = normalizeSymbol(item?.symbol)
    const count = normalizeHitCount(item?.count)
    if (!key || count <= 0) continue
    counts.set(key, count)
  }
  counts.set(base, (counts.get(base) || 0) + 1)
  const merged = Array.from(counts.entries()).map(([symbolName, count]) => ({
    symbol: symbolName,
    count,
  }))
  return writeHistoryFn(merged)
}

export const addSymbolToHistory = (symbol) =>
  addSymbolToHistoryPool({
    symbol,
    readHistory: readSymbolHistory,
    writeHistoryFn: writeSymbolHistory,
    normalizeSymbol: normalizeBaseSymbol,
  })

export const addQuoteSymbolToHistory = (symbol) =>
  addSymbolToHistoryPool({
    symbol,
    readHistory: readQuoteSymbolHistory,
    writeHistoryFn: writeQuoteSymbolHistory,
    normalizeSymbol: normalizeQuoteSymbol,
  })

const addSymbolsToHistoryPool = ({
  symbols = [],
  readHistory,
  writeHistoryFn,
  normalizeSymbol,
}) => {
  if (!Array.isArray(symbols) || symbols.length === 0) return readHistory()

  const current = readHistory()
  const counts = new Map()
  for (const item of current) {
    const key = normalizeSymbol(item?.symbol)
    const count = normalizeHitCount(item?.count)
    if (!key || count <= 0) continue
    counts.set(key, count)
  }

  let changed = false
  for (const symbol of symbols) {
    const base = normalizeSymbol(symbol)
    if (!base) continue
    counts.set(base, (counts.get(base) || 0) + 1)
    changed = true
  }
  if (!changed) return current

  const merged = Array.from(counts.entries()).map(([symbolName, count]) => ({
    symbol: symbolName,
    count,
  }))
  return writeHistoryFn(merged)
}

export const addSymbolsToHistory = (symbols = []) =>
  addSymbolsToHistoryPool({
    symbols,
    readHistory: readSymbolHistory,
    writeHistoryFn: writeSymbolHistory,
    normalizeSymbol: normalizeBaseSymbol,
  })

export const addQuoteSymbolsToHistory = (symbols = []) =>
  addSymbolsToHistoryPool({
    symbols,
    readHistory: readQuoteSymbolHistory,
    writeHistoryFn: writeQuoteSymbolHistory,
    normalizeSymbol: normalizeQuoteSymbol,
  })
