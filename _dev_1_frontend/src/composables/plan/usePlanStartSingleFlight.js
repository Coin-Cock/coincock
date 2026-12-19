const planStartLocks = new Set()

const normalizePlanStartLockKey = (planId) => String(planId || '').trim()

export const acquirePlanStartLock = (planId) => {
  const key = normalizePlanStartLockKey(planId)
  if (!key) return false
  if (planStartLocks.has(key)) return false
  planStartLocks.add(key)
  return true
}

export const releasePlanStartLock = (planId) => {
  const key = normalizePlanStartLockKey(planId)
  if (!key) return
  planStartLocks.delete(key)
}
