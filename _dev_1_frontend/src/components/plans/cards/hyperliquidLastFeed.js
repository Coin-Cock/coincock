export const requiresHyperliquidPlanLastFeed = (plan = {}) => {
  if (plan.feed_requires_ws_last) return true
  const params = plan.params || {}
  if (String(params.exchange || '').trim().toLowerCase() !== 'hyperliquid') return false
  const type = String(plan.type || plan.strategy_name || '').toUpperCase()
  if (['GRID01', 'PLAN_BOTH_GRID01'].includes(type)) return true
  if (['CFSWING01', 'CFSWING02', 'PLAN_BOTH_CFSWING01', 'PLAN_BOTH_CFSWING02'].includes(type)) {
    return String(params.pnlPriceType || 'MARK').toUpperCase() === 'LAST'
  }
  if (['SCALED', 'HANDOFF', 'PLAN_BOTH_SCALED', 'PLAN_BOTH_HANDOFF'].includes(type)) {
    return Number(params.triggerPrice) > 0
  }
  return false
}
