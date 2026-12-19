import { computed, ref, watch } from 'vue'
import { parseCompositeDirectAlertIdsFromTask } from '@/components/strategies/shared/alertCompositeTaskRefs'

const TASK_ALERT_CHILD_STASH_STATE_STORAGE_KEY = 'task_alert_child_stash_state'
const ALERT_STASHABLE_STATUSES = new Set([
  'RUNNING',
  'WAITING',
  'PENDING',
  'PAUSED',
  'WAITING_DISPATCH',
])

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

const readAlertChildStashState = () => {
  try {
    const raw = localStorage.getItem(TASK_ALERT_CHILD_STASH_STATE_STORAGE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') return {}
    return Object.fromEntries(
      Object.entries(parsed)
        .map(([taskId, childIds]) => [normalizeTaskId(taskId), normalizeTaskIdList(childIds)])
        .filter(([taskId, childIds]) => taskId && childIds.length > 0),
    )
  } catch {
    return {}
  }
}

const isSameTaskIdSet = (leftIds = [], rightIds = []) => {
  if (leftIds.length !== rightIds.length) return false
  const leftSet = new Set(leftIds)
  if (leftSet.size !== rightIds.length) return false
  return rightIds.every((taskId) => leftSet.has(taskId))
}

export const useTaskListAlertStash = ({
  tasksRef,
  expandedTasksRef,
  autoExpandMapRef,
}) => {
  const taskAlertChildStashState = ref(readAlertChildStashState())

  const persistAlertChildStashState = (nextState) => {
    const normalizedState = Object.fromEntries(
      Object.entries(nextState || {})
        .map(([taskId, childIds]) => [normalizeTaskId(taskId), normalizeTaskIdList(childIds)])
        .filter(([taskId, childIds]) => taskId && childIds.length > 0),
    )
    taskAlertChildStashState.value = normalizedState
    try {
      localStorage.setItem(
        TASK_ALERT_CHILD_STASH_STATE_STORAGE_KEY,
        JSON.stringify(normalizedState),
      )
    } catch {
      //
    }
  }

  const setAlertChildStashEntry = (parentTaskId, childIds) => {
    const normalizedParentTaskId = normalizeTaskId(parentTaskId)
    if (!normalizedParentTaskId) return
    persistAlertChildStashState({
      ...taskAlertChildStashState.value,
      [normalizedParentTaskId]: normalizeTaskIdList(childIds),
    })
  }

  const removeAlertChildStashEntry = (parentTaskId) => {
    const normalizedParentTaskId = normalizeTaskId(parentTaskId)
    if (!normalizedParentTaskId) return
    if (
      !Object.prototype.hasOwnProperty.call(
        taskAlertChildStashState.value,
        normalizedParentTaskId,
      )
    ) {
      return
    }
    const nextState = { ...taskAlertChildStashState.value }
    delete nextState[normalizedParentTaskId]
    persistAlertChildStashState(nextState)
  }

  const parseCompositeDirectAlertIds = (task) =>
    normalizeTaskIdList(parseCompositeDirectAlertIdsFromTask(task))

  const pruneAlertChildStashState = (tasks) => {
    const taskEntries = Object.entries(tasks || {})
    if (taskEntries.length <= 0) return

    const nextState = {}
    let changed = false

    Object.entries(taskAlertChildStashState.value || {}).forEach(([parentTaskId, storedChildIds]) => {
      const task = tasks?.[parentTaskId]
      if (!task) {
        nextState[parentTaskId] = normalizeTaskIdList(storedChildIds)
        return
      }

      const status = String(task?.status || '').trim().toUpperCase()
      const currentChildIds = parseCompositeDirectAlertIds(task)
      const normalizedStoredChildIds = normalizeTaskIdList(storedChildIds)

      if (
        ALERT_STASHABLE_STATUSES.has(status) &&
        currentChildIds.length > 0 &&
        isSameTaskIdSet(currentChildIds, normalizedStoredChildIds)
      ) {
        nextState[parentTaskId] = normalizedStoredChildIds
        return
      }

      changed = true
    })

    if (
      changed ||
      Object.keys(nextState).length !== Object.keys(taskAlertChildStashState.value || {}).length
    ) {
      persistAlertChildStashState(nextState)
    }
  }

  watch(
    tasksRef,
    (nextTasks) => {
      pruneAlertChildStashState(nextTasks || {})
    },
    { deep: false, immediate: true },
  )

  const activeAlertChildStashMap = computed(() => {
    const nextMap = {}
    Object.entries(tasksRef.value || {}).forEach(([parentTaskId, task]) => {
      const status = String(task?.status || '').trim().toUpperCase()
      if (!ALERT_STASHABLE_STATUSES.has(status)) return
      const currentChildIds = parseCompositeDirectAlertIds(task)
      if (currentChildIds.length <= 0) return
      const storedChildIds = normalizeTaskIdList(taskAlertChildStashState.value?.[parentTaskId])
      if (!isSameTaskIdSet(currentChildIds, storedChildIds)) return
      nextMap[parentTaskId] = storedChildIds
    })
    return nextMap
  })

  const hiddenAlertTaskIdsByStash = computed(() => {
    const hiddenIds = new Set()
    Object.values(activeAlertChildStashMap.value || {}).forEach((childIds) => {
      normalizeTaskIdList(childIds).forEach((taskId) => hiddenIds.add(taskId))
    })
    return hiddenIds
  })

  const isTaskHiddenByAlertStash = (task) =>
    hiddenAlertTaskIdsByStash.value.has(normalizeTaskId(task?.task_id))

  const isAlertChildrenStashed = (task) =>
    Object.prototype.hasOwnProperty.call(
      activeAlertChildStashMap.value,
      normalizeTaskId(task?.task_id),
    )

  const getStashedChildIdsForParent = (task) =>
    normalizeTaskIdList(activeAlertChildStashMap.value?.[normalizeTaskId(task?.task_id)] || [])

  const getStashedChildCountForParent = (task) => getStashedChildIdsForParent(task).length

  const toggleAlertChildrenStash = (task) => {
    if (!task?.task_id) return
    const parentTaskId = normalizeTaskId(task.task_id)
    const directChildIds = parseCompositeDirectAlertIds(task)
    if (directChildIds.length <= 0) return

    if (isAlertChildrenStashed(task)) {
      removeAlertChildStashEntry(parentTaskId)
      return
    }

    directChildIds.forEach((childTaskId) => {
      expandedTasksRef.value.delete(childTaskId)
      if (autoExpandMapRef.value[childTaskId]) delete autoExpandMapRef.value[childTaskId]
    })
    setAlertChildStashEntry(parentTaskId, directChildIds)
  }

  const cleanupAlertTaskStashState = (taskId) => {
    removeAlertChildStashEntry(taskId)
  }

  return {
    isTaskHiddenByAlertStash,
    isAlertChildrenStashed,
    getStashedChildCountForParent,
    toggleAlertChildrenStash,
    cleanupAlertTaskStashState,
  }
}
