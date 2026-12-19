const scheduledWrites = new Map()
let unloadListenerAttached = false

const isBrowser = () => typeof window !== 'undefined' && typeof localStorage !== 'undefined'

const flushEntry = (key) => {
  const entry = scheduledWrites.get(key)
  if (!entry) return
  scheduledWrites.delete(key)
  if (entry.timerId) {
    clearTimeout(entry.timerId)
    entry.timerId = null
  }

  try {
    if (entry.kind === 'remove') {
      localStorage.removeItem(key)
    } else {
      localStorage.setItem(key, entry.value)
    }
  } catch {
    //
  }
}

const ensureUnloadListener = () => {
  if (unloadListenerAttached || !isBrowser()) return
  unloadListenerAttached = true
  window.addEventListener('beforeunload', flushAllDeferredStorageWrites)
}

export const scheduleDeferredStorageWrite = (key, value, delayMs = 120) => {
  if (!isBrowser()) return
  ensureUnloadListener()

  const existing = scheduledWrites.get(key)
  if (existing?.timerId) clearTimeout(existing.timerId)

  const entry = {
    kind: 'write',
    value: String(value ?? ''),
    timerId: setTimeout(() => flushEntry(key), Math.max(0, Number(delayMs) || 0)),
  }
  scheduledWrites.set(key, entry)
}

export const scheduleDeferredStorageRemoval = (key, delayMs = 120) => {
  if (!isBrowser()) return
  ensureUnloadListener()

  const existing = scheduledWrites.get(key)
  if (existing?.timerId) clearTimeout(existing.timerId)

  const entry = {
    kind: 'remove',
    value: '',
    timerId: setTimeout(() => flushEntry(key), Math.max(0, Number(delayMs) || 0)),
  }
  scheduledWrites.set(key, entry)
}

export const flushDeferredStorageWrite = (key) => {
  if (!isBrowser()) return
  flushEntry(key)
}

export const flushAllDeferredStorageWrites = () => {
  if (!isBrowser()) return
  for (const key of [...scheduledWrites.keys()]) {
    flushEntry(key)
  }
}
