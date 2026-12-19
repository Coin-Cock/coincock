import { tGlobal } from '@/i18n'

const wickCountdownAnchorMap = new Map()
const TWAP_PROGRESS_STRATEGY_NAMES = new Set(['twap', 'pm_twap'])
const TWBP_PROGRESS_STRATEGY_NAMES = new Set(['twbp', 'pm_twbp'])

export const normalizeProgressStrategyName = (task) => {
  const name = String(task?.strategy_name || '').trim().toLowerCase()
  if (name === 'pm_twap') return 'twap'
  if (name === 'pm_twbp') return 'twbp'
  return name
}

const getWickTaskAnchorKey = (t) => {
  const id =
    t?.task_id ||
    t?.id ||
    t?._id ||
    `${t?.strategy_name || 'wick'}|${t?.creation_time || ''}|${t?.start_time || ''}|${t?.params?.symbol || ''}`
  return id ? String(id) : ''
}

const clearWickTaskAnchor = (t) => {
  const key = getWickTaskAnchorKey(t)
  if (key) wickCountdownAnchorMap.delete(key)
}

const wickEnabled = (value) => value === true || String(value).toLowerCase() === 'true'
const wickPhase = (value) => {
  const n = Number(value)
  return Number.isFinite(n) && n > 0 ? n : 1
}

export const isWickPhase1AllDone = (t) => {
  if (!t || t.strategy_name !== 'wick') return false
  const p = t.params || {}
  const s = t.realtime_stats || {}

  const s1Done = !wickEnabled(p.s1_enable) || wickPhase(s.s1_phase) >= 2
  const s2Done = !wickEnabled(p.s2_enable) || wickPhase(s.s2_phase) >= 2
  return s1Done && s2Done
}

export const shouldShowWickCountdownBar = (t) => {
  if (!t || t.strategy_name !== 'wick') return false
  if (t.status !== 'RUNNING') return false
  return !isWickPhase1AllDone(t)
}

export const getTwapBarWidths = (t) => {
  let solid = 0
  let ghost = 0
  try {
    const totalAmount = parseFloat(t.params?.amount || 0)
    if (totalAmount > 0 && t.realtime_stats) {
      const realFilled = parseFloat(t.realtime_stats.real_filled || 0)
      const theoFilled = parseFloat(t.realtime_stats.theo_filled || 0)
      solid = (realFilled / totalAmount) * 100
      ghost = (theoFilled / totalAmount) * 100
    }
  } catch (e) {
    console.error(tGlobal('ui.formatters.error.failed_calculate_progress_bar_width'), e)
  }
  solid = Math.min(Math.max(solid, 0), 100)
  ghost = Math.min(Math.max(ghost, 0), 100)
  return { solid, ghost }
}

export const getTwbpBarWidths = (t) => {
  let solid = 0
  let ghost = 0
  try {
    const totalAmount = parseFloat(t.params?.amount || 0)
    if (totalAmount > 0 && t.realtime_stats) {
      const realFilled = parseFloat(t.realtime_stats.real_filled || 0)
      const theoFilled = parseFloat(t.realtime_stats.balance_filled || 0)
      solid = (realFilled / totalAmount) * 100
      ghost = (theoFilled / totalAmount) * 100
    }
  } catch (e) {
    console.error(tGlobal('ui.formatters.error.failed_calculate_progress_bar_width'), e)
  }
  solid = Math.min(Math.max(solid, 0), 100)
  ghost = Math.min(Math.max(ghost, 0), 100)
  return { solid, ghost }
}

export const getBarWidths = (t) => {
  if (t.strategy_name === 'wick') {
    if (['SETTLING', 'COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL'].includes(t.status)) {
      clearWickTaskAnchor(t)
      return { solid: 100, ghost: 100 }
    }
    if (t.status === 'WAITING') {
      clearWickTaskAnchor(t)
      return { solid: 0, ghost: 0 }
    }
    if (t.status === 'RUNNING' || t.status === 'PAUSED') {
      if (isWickPhase1AllDone(t)) {
        clearWickTaskAnchor(t)
        return { solid: 0, ghost: 0 }
      }

      const s = t.realtime_stats || {}
      const p = t.params || {}

      if (t.status === 'PAUSED') {
        clearWickTaskAnchor(t)
        return { solid: 0, ghost: 0 }
      }

      const s1Phase1Done = !wickEnabled(p.s1_enable) || wickPhase(s.s1_phase) >= 2
      const s2Phase1Done = !wickEnabled(p.s2_enable) || wickPhase(s.s2_phase) >= 2
      const isS1Waiting = wickEnabled(p.s1_enable) && !s1Phase1Done && !s.s1_target
      const isS2Waiting = wickEnabled(p.s2_enable) && !s2Phase1Done && !s.s2_target
      if (!s.current_price || isS1Waiting || isS2Waiting) {
        clearWickTaskAnchor(t)
        return { solid: 0, ghost: 0 }
      }

      const freq = parseFloat(p.frequency || 3.0)
      if (freq <= 0) return { solid: 0, ghost: 0 }

      const now = Date.now() / 1000

      if (s && s.last_swim_ts) {
        const lastTs = parseFloat(s.last_swim_ts)
        if (!Number.isFinite(lastTs) || lastTs <= 0) {
          clearWickTaskAnchor(t)
          return { solid: 0, ghost: 0 }
        }
        const key = getWickTaskAnchorKey(t)
        let anchor = key ? wickCountdownAnchorMap.get(key) : null
        if (!anchor || anchor.lastSwimTs !== lastTs) {
          anchor = {
            lastSwimTs: lastTs,
            localAnchorTs: now,
          }
          if (key) wickCountdownAnchorMap.set(key, anchor)
        }
        const elapsed = now - anchor.localAnchorTs

        if (elapsed < freq) {
          const progress = 1 - elapsed / freq
          return { solid: Math.max(0, progress) * 100, ghost: 0 }
        } else {
          return { solid: 0, ghost: 0 }
        }
      }

      return { solid: 0, ghost: 0 }
    }
    return { solid: 0, ghost: 0 }
  }

  if (['SETTLING', 'COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL'].includes(t.status)) {
    return { solid: 100, ghost: 100 }
  }
  if (t.status === 'WAITING') return { solid: 0, ghost: 0 }

  if (
    t.strategy_name === 'chase' ||
    t.strategy_name === 'trail' ||
    t.strategy_name === 'btd' ||
    t.strategy_name === 'break_even' ||
    t.strategy_name === 'signal' ||
    t.strategy_name === 'strangle' ||
    t.status === 'LOADING'
  ) {
    return { solid: 0, ghost: 100 }
  }

  const normalizedStrategyName = normalizeProgressStrategyName(t)
  if (TWAP_PROGRESS_STRATEGY_NAMES.has(normalizedStrategyName)) return getTwapBarWidths(t)
  if (TWBP_PROGRESS_STRATEGY_NAMES.has(normalizedStrategyName)) return getTwbpBarWidths(t)

  return { solid: 0, ghost: 0 }
}
