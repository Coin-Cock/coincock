const FORMAL_RECORD_ID_PATTERN = /^[0-9a-z]{4}[pt]$/
const FORMAL_PLAN_ID_PATTERN = /^[0-9a-z]{4}p$/
const FORMAL_TASK_ID_PATTERN = /^[0-9a-z]{4}t$/
const FORMAL_PREDICTION_MARKET_ID_PATTERN = FORMAL_TASK_ID_PATTERN

const normalizeRecordId = (value) => String(value || '').trim().toLowerCase()

const randomDraftSuffix = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`

export const createDraftPlanId = () => `dp_${randomDraftSuffix()}`

export const createDraftTaskId = (scope = 'task') => `dt_${String(scope || 'task').trim()}_${randomDraftSuffix()}`

export const isFormalRecordId = (value) => FORMAL_RECORD_ID_PATTERN.test(normalizeRecordId(value))

export const isFormalPlanId = (value) => FORMAL_PLAN_ID_PATTERN.test(normalizeRecordId(value))

export const isFormalTaskId = (value) => FORMAL_TASK_ID_PATTERN.test(normalizeRecordId(value))

export const isFormalPredictionMarketId = (value) =>
  FORMAL_PREDICTION_MARKET_ID_PATTERN.test(normalizeRecordId(value))

export const isDraftPlanId = (value) => normalizeRecordId(value).startsWith('dp_')

export const getDisplayRecordId = (value) => (isFormalRecordId(value) ? String(value || '').trim() : '')

export const getDisplayPlanReferenceId = (value) => {
  const rawValue = String(value || '').trim()
  if (!rawValue) return ''
  if (isFormalPlanId(rawValue)) return rawValue
  return ''
}

export const shouldShowPlanId = (planId) => !!getDisplayRecordId(planId)

export const shouldShowTaskId = (task) => !task?.isPlaceholder && !!getDisplayRecordId(task?.task_id)
