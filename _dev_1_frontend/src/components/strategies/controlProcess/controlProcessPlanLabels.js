import { tGlobal } from '@/i18n'
import { resolvePlanTypeDisplayLabel } from '@/composables/user/useTradingPanelTabCustomNames'

const PLAN_TYPES = Object.freeze({
  plan_both_cfswing01: 'plan_both_CFswing01',
  plan_both_cfswing02: 'plan_both_CFswing02',
  plan_both_gc: 'plan_both_gc',
})

export const resolveControlProcessPlanTypeLabel = (planType) =>
  tGlobal('strategy.strategy_controlprocess.text.plan_type_param0', {
    p0: resolvePlanTypeDisplayLabel(PLAN_TYPES[String(planType || '').trim().toLowerCase()]),
  })
