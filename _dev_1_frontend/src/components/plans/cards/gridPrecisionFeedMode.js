export const GRID_PRECISION_FEED_MODE = 'PRECISION'

const GRID_PRECISION_FEED_MODE_KEYS = new Set(['GRID01', 'GRID02'])
const GRID_PRECISION_PLAN_TYPE_KEYS = Object.freeze({
  plan_both_grid01: 'GRID01',
  plan_both_grid02: 'GRID02',
})

export const isGridPrecisionFeedModePlan = (rawKey = '') => {
  const text = String(rawKey || '').trim()
  if (!text) return false
  if (GRID_PRECISION_FEED_MODE_KEYS.has(text.toUpperCase())) return true
  return Boolean(GRID_PRECISION_PLAN_TYPE_KEYS[text])
}

export const applyGridPrecisionFeedModeLocks = (sourceMap = {}) => {
  const nextMap = { ...sourceMap }
  GRID_PRECISION_FEED_MODE_KEYS.forEach((key) => {
    nextMap[key] = GRID_PRECISION_FEED_MODE
  })
  return nextMap
}

export const resolveGridPrecisionFeedMode = (rawKey = '', fallbackMode = GRID_PRECISION_FEED_MODE) =>
  isGridPrecisionFeedModePlan(rawKey) ? GRID_PRECISION_FEED_MODE : fallbackMode
