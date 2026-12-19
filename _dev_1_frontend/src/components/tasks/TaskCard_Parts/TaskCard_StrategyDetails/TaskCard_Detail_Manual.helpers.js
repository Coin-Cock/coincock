import { tGlobal } from '@/i18n'
import { readPositiveProgressValue } from './TaskCard_Detail_ProgressCommon.helpers'
import {
  fmtPrice,
  formatPnlDisplay,
} from '@/components/tasks/taskDisplayFormatters'
import { getProcessStatusLabel } from '@/utils/processStatusLabel'

export const getManualAvgPrice = (t) => {
  if (!t) return '--'
  const s = t.realtime_stats || {}
  const raw = readPositiveProgressValue(s.avg_price, s.filled_price)
  if (raw === null || raw === undefined || raw === '') return '--'
  return fmtPrice(raw)
}

export const getManualEntryProgressText = (t) => {
  if (!t) return '--'
  if (t.status === 'COMPLETED') return tGlobal('ui.formatters.status.completed')
  return getProcessStatusLabel(t.status) || t.progress || '--'
}

export const getManualExitProgressText = (t) => {
  if (!t) return '--'
  const baseText =
    t.status === 'COMPLETED'
      ? tGlobal('ui.formatters.progress.completed')
      : getProcessStatusLabel(t.status) || t.progress || '--'
  const p = t.params || {}
  const s = t.realtime_stats || {}
  const pnlRaw =
    p.contributedPnl ??
    p.contributed_pnl ??
    p.estimatedContributionPnl ??
    p.estimated_contribution_pnl ??
    s.contributedPnl ??
    s.contributed_pnl
  const pnlVal = Number(pnlRaw)
  if (!Number.isFinite(pnlVal)) return baseText
  return tGlobal('ui.formatters.text.param0_contributed_profit_loss_param1_u', {
    p0: baseText,
    p1: formatPnlDisplay(pnlVal),
  })
}
