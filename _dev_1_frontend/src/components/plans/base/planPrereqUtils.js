import { getDisplayPlanReferenceId, isFormalPlanId } from '@/utils/recordId'

const PREREQ_PARENT_TYPES = new Set(['plan_both_handoff', 'plan_both_gc'])
const PREREQ_ACTIVE_STATUSES = new Set(['RUNNING', 'EX_WAITING', 'WAITING', 'PENDING', 'PAUSED', 'SETTLING'])
const RELAY_SPECIFIC_CONDITIONS = new Set(['ANY_COMPLETED', 'RELAY_A_COMPLETED', 'RELAY_B_COMPLETED'])
const DEFAULT_PREREQ_CONDITION = 'PLAN_COMPLETED'
const PREREQ_TYPE_LABELS = {
  plan_both_handoff: 'HANDOFF',
  plan_both_gc: 'GC',
}

const normalizeText = (value) => String(value || '').trim()
const normalizePlanType = (value) => normalizeText(value)
const normalizeCondition = (value) => normalizeText(value || DEFAULT_PREREQ_CONDITION).toUpperCase()

export const isPlanTypeSupportedAsPrereqParent = (planType) =>
  PREREQ_PARENT_TYPES.has(normalizePlanType(planType))

export const isPlanSelectableAsPrereq = (plan) => {
  if (plan?._is_optimistic_plan) return false
  if (!isPlanTypeSupportedAsPrereqParent(plan?.type)) return false
  if (!isFormalPlanId(plan?.plan_id)) return false
  const status = normalizeText(plan?.status).toUpperCase()
  if (status === 'DRAFT') return true
  return PREREQ_ACTIVE_STATUSES.has(status)
}

export const isPlanRelaySpecificPrereqConditionAllowed = (plan) => {
  return normalizePlanType(plan?.type) === 'plan_both_handoff'
}

export const normalizePrereqConditionForParentPlan = (plan, rawCondition) => {
  const normalized = normalizeCondition(rawCondition)
  if (normalized === DEFAULT_PREREQ_CONDITION) return DEFAULT_PREREQ_CONDITION
  if (!RELAY_SPECIFIC_CONDITIONS.has(normalized)) return DEFAULT_PREREQ_CONDITION
  return isPlanRelaySpecificPrereqConditionAllowed(plan) ? normalized : DEFAULT_PREREQ_CONDITION
}

export const resolvePrereqHighlightRelayRoles = (plan, rawCondition) => {
  const normalized = normalizePrereqConditionForParentPlan(plan, rawCondition)
  if (normalized === 'PLAN_COMPLETED') {
    return isPlanRelaySpecificPrereqConditionAllowed(plan) ? ['relayA', 'relayB'] : []
  }
  if (normalized === 'RELAY_A_COMPLETED') return ['relayA']
  if (normalized === 'RELAY_B_COMPLETED') return ['relayB']
  return isPlanRelaySpecificPrereqConditionAllowed(plan) ? ['relayA', 'relayB'] : []
}

export const resolvePlanPrereqDisplayName = (plan, aliasMap = {}) => {
  if (!plan) return ''
  const alias = normalizeText(aliasMap?.[plan.plan_id])
  if (alias) return alias
  const displayPlanId = getDisplayPlanReferenceId(plan.plan_id) || '--'
  return `ID:${displayPlanId}`
}

export const formatPlanPrereqLabel = (plan, aliasMap = {}) => {
  if (!plan) return ''
  const level = plan?.params?.level || 1
  const typeLabel = PREREQ_TYPE_LABELS[normalizePlanType(plan?.type)] || 'PLAN'
  const name = resolvePlanPrereqDisplayName(plan, aliasMap)
  return `[L${level}] (${typeLabel}) ${name}`
}
