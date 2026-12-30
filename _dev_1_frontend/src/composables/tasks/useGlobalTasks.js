import { tGlobal } from '@/i18n'
import { ref } from 'vue'
import api from '@/services/api/client'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useToast } from '@/composables/shared/useToast'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'

const globalTasks = ref({})
const isFirstLoad = ref(true)
let fullSnapshotRevision = 0
const nextSnapshotMode = ref('')
const pruneMissingHistoryOnNextFullSnapshot = ref(false)
let optimisticSubmitSeq = 0
let activeFetchPromise = null
let fetchAgainRequested = false
const OPTIMISTIC_TASK_TTL_MS = 10000
const pendingOptimisticTaskTimers = new Map()
const pendingOptimisticTaskCancelDispatchIds = new Set()
const buildTaskSnapshotKey = (task) => {
  try {
    return JSON.stringify(task)
  } catch {
    return ''
  }
}

const isFrontendOptimisticTask = (task) =>
  Boolean(task && typeof task === 'object' && (task.is_optimistic || task._is_frontend_optimistic_task))

const getOptimisticCreatedAt = (task) => {
  const createdAt = Number(task?._optimistic_created_at || 0)
  return Number.isFinite(createdAt) && createdAt > 0 ? createdAt : Date.now()
}

const clearPendingOptimisticTaskTimer = (taskId) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return
  const timer = pendingOptimisticTaskTimers.get(normalizedTaskId)
  if (timer) clearTimeout(timer)
  pendingOptimisticTaskTimers.delete(normalizedTaskId)
}

const removeOptimisticTaskIfStillFake = (taskId) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return
  const latestTask = globalTasks.value?.[normalizedTaskId]
  if (isFrontendOptimisticTask(latestTask)) {
    const nextTasks = { ...globalTasks.value }
    delete nextTasks[normalizedTaskId]
    globalTasks.value = nextTasks
  }
  pendingOptimisticTaskTimers.delete(normalizedTaskId)
}

const scheduleOptimisticTaskExpiry = (taskId, task) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return
  clearPendingOptimisticTaskTimer(normalizedTaskId)
  const createdAt = getOptimisticCreatedAt(task)
  if (task && typeof task === 'object') {
    task._optimistic_created_at = createdAt
  }
  const remainingMs = createdAt + OPTIMISTIC_TASK_TTL_MS - Date.now()
  if (remainingMs <= 0) {
    removeOptimisticTaskIfStillFake(normalizedTaskId)
    return
  }
  const timer = setTimeout(() => {
    removeOptimisticTaskIfStillFake(normalizedTaskId)
  }, remainingMs)
  pendingOptimisticTaskTimers.set(normalizedTaskId, timer)
}

const pruneOptimisticTaskTimers = () => {
  pendingOptimisticTaskTimers.forEach((_, taskId) => {
    if (!isFrontendOptimisticTask(globalTasks.value?.[taskId])) {
      clearPendingOptimisticTaskTimer(taskId)
    }
  })
}

export const requestGlobalTasksFullSnapshot = ({ pruneMissingHistory = false } = {}) => {
  fullSnapshotRevision++
  nextSnapshotMode.value = 'full'
  if (pruneMissingHistory) {
    pruneMissingHistoryOnNextFullSnapshot.value = true
  }
}

export function useGlobalTasks() {
  const { syncLocalPlansWithBackend } = usePlanStore()
  const { markTaskCancelling, clearTaskCancelling } = useCancellingStatus()

  const fetchGlobalTasks = async () => {
    if (activeFetchPromise) {
      fetchAgainRequested = true
      return activeFetchPromise
    }

    activeFetchPromise = (async () => {
      try {
        const snapshotMode =
          isFirstLoad.value || nextSnapshotMode.value === 'full' ? 'full' : 'active_only'
        const params = snapshotMode === 'full' ? {} : { active_only: true }
        const revision = fullSnapshotRevision
        const shouldPruneMissingHistory =
          snapshotMode === 'full' && pruneMissingHistoryOnNextFullSnapshot.value

        const res = await api.get('/tasks', { params, headers: { 'Cache-Control': 'no-cache' } })
        if (!res.data || typeof res.data !== 'object' || Array.isArray(res.data)) return false

        // [核心优化] 保持 UI 稳定性：合并时保留本地已存在的 _ui_key
        const backendTasks = res.data || {}
        const currentTasks = globalTasks.value
        const mergedTasks = {}
        const deletedTaskIds = []

        // 先遍历后端返回的任务
        for (const [id, task] of Object.entries(backendTasks)) {
          if (task?._deleted) {
            deletedTaskIds.push(String(id))
            clearPendingOptimisticTaskTimer(id)
            continue
          }
          const existing = currentTasks[id]
          if (isFrontendOptimisticTask(existing)) {
            clearPendingOptimisticTaskTimer(id)
          }
          // 如果本地已有该任务且有 _ui_key，继承过来
          if (existing && existing._ui_key) {
            task._ui_key = existing._ui_key
          }
          if (existing && Number.isFinite(Number(existing._ui_submit_seq))) {
            task._ui_submit_seq = Number(existing._ui_submit_seq)
          }
          const snapshotKey = buildTaskSnapshotKey(task)
          if (existing && !isFrontendOptimisticTask(existing) && existing._snapshotKey === snapshotKey) {
            mergedTasks[id] = existing
            continue
          }
          task._snapshotKey = snapshotKey
          mergedTasks[id] = task
        }

        const deletedTaskIdSet = new Set(deletedTaskIds)
        const optimisticTasksToPreserve = {}
        for (const [id, task] of Object.entries(currentTasks)) {
          if (!isFrontendOptimisticTask(task)) continue
          if (mergedTasks[id] || deletedTaskIdSet.has(id)) continue
          optimisticTasksToPreserve[id] = task
        }

        if (snapshotMode === 'full') {
          globalTasks.value = { ...optimisticTasksToPreserve, ...mergedTasks }
          isFirstLoad.value = false
          if (revision === fullSnapshotRevision) {
            nextSnapshotMode.value = ''
            pruneMissingHistoryOnNextFullSnapshot.value = false
          }
        } else {
          const nextTasks = { ...globalTasks.value, ...mergedTasks }
          deletedTaskIds.forEach((taskId) => {
            delete nextTasks[taskId]
          })
          globalTasks.value = nextTasks
        }
        pruneOptimisticTaskTimers()

        syncLocalPlansWithBackend(globalTasks.value, {
          snapshotMode,
          pruneMissingTerminalHistory: shouldPruneMissingHistory,
          deletedTaskIds,
        })
        return true
      } catch {
        // 连接状态由底栏健康检查展示，后台轮询失败不重复写控制台。
      } finally {
        activeFetchPromise = null
        if (fetchAgainRequested) {
          fetchAgainRequested = false
          void fetchGlobalTasks()
        }
      }
    })()

    return activeFetchPromise
  }

  const scheduleOptimisticTaskPendingCancel = (taskId) => {
    const normalizedTaskId = String(taskId || '').trim()
    if (!normalizedTaskId || pendingOptimisticTaskCancelDispatchIds.has(normalizedTaskId)) return
    pendingOptimisticTaskCancelDispatchIds.add(normalizedTaskId)
    markTaskCancelling(normalizedTaskId)
    void api
      .post(`/tasks/${normalizedTaskId}/cancel`)
      .then(() => fetchGlobalTasks())
      .catch((error) => {
        clearTaskCancelling(normalizedTaskId)
        console.warn('[useGlobalTasks] optimistic task pending cancel failed:', error)
      })
      .finally(() => {
        pendingOptimisticTaskCancelDispatchIds.delete(normalizedTaskId)
      })
  }

  const markOptimisticTaskPendingCancel = (taskId) => {
    const normalizedTaskId = String(taskId || '').trim()
    if (!normalizedTaskId) return false
    const task = globalTasks.value?.[normalizedTaskId]
    if (!isFrontendOptimisticTask(task)) return false
    markTaskCancelling(normalizedTaskId)
    globalTasks.value = {
      ...globalTasks.value,
      [normalizedTaskId]: {
        ...task,
        _optimistic_pending_cancel: true,
      },
    }
    return true
  }

  /* 乐观 UI 处理器 */
  const handleStartOptimisticTask = (fakeTask) => {
    // 分配一个永久的 UI Key，用于在 ID 变化时保持 DOM 稳定
    fakeTask._ui_key = fakeTask.task_id
    fakeTask._ui_submit_seq = ++optimisticSubmitSeq
    fakeTask._is_frontend_optimistic_task = true
    fakeTask._optimistic_created_at = getOptimisticCreatedAt(fakeTask)
    fakeTask._snapshotKey = buildTaskSnapshotKey(fakeTask)

    // 插入到最前面
    globalTasks.value = { [fakeTask.task_id]: fakeTask, ...globalTasks.value }
    scheduleOptimisticTaskExpiry(fakeTask.task_id, fakeTask)
  }

  const handleResolveOptimisticTask = ({ tempId, task }) => {
    const tempTask = globalTasks.value[tempId]
    if (!tempTask || !task || typeof task !== 'object') return

    const realId = String(task.task_id || '').trim()
    if (!realId) return

    const nextTasks = { ...globalTasks.value }
    delete nextTasks[tempId]
    clearPendingOptimisticTaskTimer(tempId)
    clearPendingOptimisticTaskTimer(realId)

    const existingRealTask = nextTasks[realId]
    const shouldDispatchPendingCancel = Boolean(tempTask._optimistic_pending_cancel)
    const resolvedTask =
      existingRealTask && !isFrontendOptimisticTask(existingRealTask)
        ? { ...task, ...existingRealTask }
        : { ...task }

    resolvedTask._ui_key = resolvedTask._ui_key || tempTask._ui_key || tempId
    if (Number.isFinite(Number(tempTask._ui_submit_seq))) {
      resolvedTask._ui_submit_seq = Number(tempTask._ui_submit_seq)
    }
    delete resolvedTask.is_optimistic
    delete resolvedTask._is_frontend_optimistic_task
    delete resolvedTask._optimistic_created_at
    delete resolvedTask._optimistic_pending_cancel
    resolvedTask._snapshotKey = buildTaskSnapshotKey(resolvedTask)

    globalTasks.value = { [realId]: resolvedTask, ...nextTasks }
    if (shouldDispatchPendingCancel) {
      scheduleOptimisticTaskPendingCancel(realId)
    }
    pruneOptimisticTaskTimers()
  }

  const handleEndOptimisticTask = (tempId) => {
    clearPendingOptimisticTaskTimer(tempId)
    if (globalTasks.value[tempId]) {
      const newTasks = { ...globalTasks.value }
      delete newTasks[tempId]
      globalTasks.value = newTasks
    }
  }

  /* CPM 持仓刷新 */
  const { addToast } = useToast()

  const handleRefreshCpmPnl = (plan, targetSpec = null) => {
    // targetSpec 格式: { exchange: 'binance', account: 'real_1' }

    let targets = []

    if (targetSpec && targetSpec.exchange && targetSpec.account) {
      // 1. 如果指定了目标，只刷新这一个
      targets.push(targetSpec)
      console.log(tGlobal('ui.use_global_tasks.text.accurate_refresh_param0_slash_param1', { p0: targetSpec.exchange, p1: targetSpec.account }))
    } else {
      // 2. 如果没指定（极少情况），才回退到刷新该计划涉及的所有账户
      // 这里做一个优化：只刷新 Plan 里出现过的账户，而不是所有可用账户
      const planAccounts = new Set()
      // 收集该计划下所有活跃任务涉及的账户
      if (globalTasks.value[plan.plan_id]) {
        console.warn(tGlobal('ui.use_global_tasks.text.no_refresh_target_specified_skip_refresh_save_resources'))
        return
      }
    }

    const refreshPromises = targets.map((t) => {
      return api
        .post('/positions/refresh', null, {
          params: { exchange: t.exchange, account: t.account, market_type: 'FUTURES' },
        })
        .catch((e) => console.warn(`Refresh failed for ${t.exchange}/${t.account}`, e))
    })

    if (refreshPromises.length > 0) {
      // 不 await，让它在后台跑，不阻塞 UI
      Promise.all(refreshPromises).then(async () => {
        // 刷新完成后，强制拉取一次最新状态
        await fetchGlobalTasks()

        addToast({
          preference: 'task_position_update',
          title: tGlobal('ui.use_global_tasks.tooltip.positions_updated'), // 简短文案
          message: tGlobal('ui.use_global_tasks.tooltip.message'),
          type: 'success',
          duration: 2000,
        })
      })
    }
  }

  return {
    globalTasks,
    isFirstLoad,
    fetchGlobalTasks,
    handleStartOptimisticTask,
    handleResolveOptimisticTask,
    handleEndOptimisticTask,
    markOptimisticTaskPendingCancel,
    handleRefreshCpmPnl,
  }
}
