import { parseCompositeDirectAlertIdsFromTask } from '@/components/strategies/shared/alertCompositeTaskRefs'

const normalizeTaskId = (value) => String(value ?? '').trim()

const normalizeTaskIdList = (value) => {
  const rawList = Array.isArray(value) ? value : []
  const normalized = []
  const seen = new Set()

  rawList.forEach((item) => {
    const taskId = normalizeTaskId(item)
    if (!taskId || seen.has(taskId)) return
    seen.add(taskId)
    normalized.push(taskId)
  })

  return normalized
}

export const collectTaskCardLinkedAlertIds = (task) => {
  const strategyName = String(task?.strategy_name || '')
    .trim()
    .toLowerCase()

  if (strategyName === 'signal') {
    return normalizeTaskIdList([task?.params?.targetTaskId])
  }

  if (strategyName === 'alert') {
    return normalizeTaskIdList(parseCompositeDirectAlertIdsFromTask(task))
  }

  return []
}
