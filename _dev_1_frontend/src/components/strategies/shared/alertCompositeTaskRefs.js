const ALERT_COMPOSITE_MODES = new Set(['COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC'])
const ALERT_TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL'])

const normalizeTaskId = (value) => String(value || '').trim()

const parseCompositeFormulaTokens = (task) => {
  const params = task?.params || {}
  const rawTokens = params.compositeFormulaTokens || params.composite_formula_tokens || []
  if (Array.isArray(rawTokens)) return rawTokens
  try {
    const parsed = JSON.parse(String(rawTokens || '[]'))
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

const parseCompositeFormulaDisplayRefs = (task) => {
  const params = task?.params || {}
  const rawText =
    params.compositeFormulaDisplay || params.composite_formula_display || params.symbol || ''
  const matches = String(rawText || '').match(/\[([0-9a-z]{5})\]/g) || []
  const ids = []
  const seen = new Set()
  matches.forEach((item) => {
    const shortId = String(item || '').replace(/^\[|\]$/g, '').trim()
    if (!shortId || seen.has(shortId)) return
    seen.add(shortId)
    ids.push(shortId)
  })
  return ids
}

export const parseCompositeDirectAlertIdsFromTask = (task) => {
  if (!task || String(task.strategy_name || '').trim() !== 'alert') return []
  const alertMode = String(
    task?.alertMode ||
      task?.alert_mode ||
      task?.pmAlertMode ||
      task?.pm_alert_mode ||
      task?.params?.alertMode ||
      task?.params?.alert_mode ||
      task?.params?.pmAlertMode ||
      task?.params?.pm_alert_mode ||
      'SINGLE',
  )
    .trim()
    .toUpperCase()
  if (!ALERT_COMPOSITE_MODES.has(alertMode)) return []

  const ids = []
  const seen = new Set()
  parseCompositeFormulaTokens(task).forEach((token) => {
    if (String(token?.type || '').trim().toUpperCase() !== 'REF') return
    const taskId = normalizeTaskId(token?.taskId || token?.task_id)
    if (!taskId || seen.has(taskId)) return
    seen.add(taskId)
    ids.push(taskId)
  })
  if (ids.length > 0) return ids
  return parseCompositeFormulaDisplayRefs(task)
}

export const collectActiveCompositeChildAlertIds = (tasks) => {
  const childIds = new Set()
  Object.values(tasks || {}).forEach((task) => {
    const status = String(task?.status || '').trim().toUpperCase()
    if (ALERT_TERMINAL_STATUSES.has(status)) return
    parseCompositeDirectAlertIdsFromTask(task).forEach((taskId) => childIds.add(taskId))
  })
  return childIds
}
