import api from '@/services/api/client'
import { tGlobal } from '@/i18n'

const pairList = (items) => [...new Set(items.map((item) => [item.base, item.quote].filter(Boolean).join('/')))].join('\n')

export function cpmSpotCostErrorMessage(error) {
  const detail = error?.response?.data?.detail
  return detail?.code === 'CPM_SPOT_AVG_REQUIRED'
    ? tGlobal('plan.cpm_spot_cost.dialog.child_missing_cost', { pairs: pairList(detail.items || []) })
    : ''
}

export async function validateCpmSpotChild(planId, strategyConfig) {
  const { data } = await api.post(`/plans/${planId}/cpm/spot-cost-check`, { strategy_config: strategyConfig })
  if (data.items.length) {
    alert(tGlobal('plan.cpm_spot_cost.dialog.child_missing_cost', { pairs: pairList(data.items) }))
    return false
  }
  return true
}

export async function confirmCpmPnlSpotCosts(planId) {
  const { data } = await api.post(`/plans/${planId}/cpm/spot-cost-check`, {})
  if (!data.items.length) return { accepted: true, cancelledTaskIds: [] }
  if (!confirm(tGlobal('plan.cpm_spot_cost.dialog.switch_missing_cost', { pairs: pairList(data.items) }))) {
    return { accepted: false, cancelledTaskIds: [] }
  }
  const result = await api.post(`/plans/${planId}/cpm/spot-cost-check`, {
    confirmed_task_ids: data.items.map((item) => item.task_id),
  })
  return { accepted: true, cancelledTaskIds: result.data.cancelled_task_ids, taskStatuses: result.data.task_statuses }
}
