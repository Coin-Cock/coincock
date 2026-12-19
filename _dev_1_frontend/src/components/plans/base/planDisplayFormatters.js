import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'
import { getDisplayPlanReferenceId } from '@/utils/recordId'

export const fmtTime = (tStr) => {
  return formatDateTimeInAppTimeZone(tStr, {
    fallback: '--',
    replaceDateSlashes: true,
  })
}

export const formatPnlDisplay = (pnl) => {
  if (pnl === null || pnl === undefined || isNaN(pnl)) return '0.00'
  const num = Number(pnl)
  const fixed = num.toFixed(2)
  if (num > 0) return `+${fixed}`
  return fixed
}

export const formatHandoffLabel = (p, aliasMap = {}) => {
  if (!p) return ''
  const level = p.params?.level || 1
  const alias = aliasMap[p.plan_id]
  const displayPlanId = getDisplayPlanReferenceId(p.plan_id) || '--'
  const name = alias ? alias : `ID:${displayPlanId}`
  return `[L${level}] ${name}`
}
