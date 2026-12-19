import { tGlobal } from '@/i18n'
import { ref, watch } from 'vue'
import { requestTerminalCloseTranscription } from '@/composables/plan/useTerminalCloseTranscription'
import api from '@/services/api/client'
import { createDraftTaskId, isFormalPlanId, isFormalTaskId } from '@/utils/recordId'
import { usePlanSubTaskPagePreferences } from '@/composables/user/usePlanSubTaskPagePreferences'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'

// 轻量 tray 协议字段（前后端统一短键，减少传输体积）
export const TRAY_FIELD = Object.freeze({
  slotIndex: '_si',
  taskIndex: '_ti',
  kind: '_tk',
})

export const TRAY_STATE = Object.freeze({
  placeholder: 'P',
  active: 'A',
  deprecated: 'D',
})

export const TRAY_FILLED_FLAG_KEY = 'f'
const TRAY_FILLED_TASK_PARAM_KEY = '_trayFilled'
const FILLED_TERMINAL_TASK_STATUSES = new Set(['COMPLETED', 'PARTIAL'])

export const TRAY_OP = Object.freeze({
  upsert: 'u',
  deprecate: 'd',
  recycle: 'r',
})

export const TRAY_KIND = Object.freeze({
  CF01_ENTRY: 'ce',
  CF01_TP: 'ct',
  CF01_BE: 'cb',
  CF01_EXIT: 'cx',
  CF02_ENTRY: '2e',
  CF02_SL: '2s',
  CF02_TP: '2t',
  CF02_BE: '2b',
  CF02_EXIT: '2x',
  SCALED: 'sd',
  CPM_ALERT: 'ca',
  CPM_OPEN: 'co',
  CPM_CLOSE: 'cc',
  HANDOFF_BRACKET_HEAD: 'hh',
  HANDOFF_BRACKET_RELAY_A: 'ha',
  HANDOFF_BRACKET_RELAY_B: 'hb',
  HANDOFF_CUSTOM_HEAD: 'uh',
  HANDOFF_CUSTOM_RELAY_A: 'ua',
  HANDOFF_CUSTOM_RELAY_B: 'ub',
  GC: 'gc',
})

export const CPM_MODE = Object.freeze({
  OPEN: 'OPEN',
  CLOSE: 'CLOSE',
})

const HANDOFF_TYPE = Object.freeze({
  BRACKET: 'BRACKET',
  CUSTOM: 'CUSTOM',
})

const HANDOFF_ROLE_KEY = Object.freeze({
  HEAD: 'HEAD',
  RELAY_1: 'RELAY_1',
  RELAY_2: 'RELAY_2',
})

const HANDOFF_TRAY_KIND_MAP = Object.freeze({
  [HANDOFF_TYPE.BRACKET]: Object.freeze({
    [HANDOFF_ROLE_KEY.HEAD]: TRAY_KIND.HANDOFF_BRACKET_HEAD,
    [HANDOFF_ROLE_KEY.RELAY_1]: TRAY_KIND.HANDOFF_BRACKET_RELAY_A,
    [HANDOFF_ROLE_KEY.RELAY_2]: TRAY_KIND.HANDOFF_BRACKET_RELAY_B,
  }),
  [HANDOFF_TYPE.CUSTOM]: Object.freeze({
    [HANDOFF_ROLE_KEY.HEAD]: TRAY_KIND.HANDOFF_CUSTOM_HEAD,
    [HANDOFF_ROLE_KEY.RELAY_1]: TRAY_KIND.HANDOFF_CUSTOM_RELAY_A,
    [HANDOFF_ROLE_KEY.RELAY_2]: TRAY_KIND.HANDOFF_CUSTOM_RELAY_B,
  }),
})

const HANDOFF_HEAD_TRAY_KIND_SET = new Set([
  TRAY_KIND.HANDOFF_BRACKET_HEAD,
  TRAY_KIND.HANDOFF_CUSTOM_HEAD,
])

export const normalizeHandoffType = (value, fallback = HANDOFF_TYPE.BRACKET) => {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
  if (normalized === HANDOFF_TYPE.BRACKET) return HANDOFF_TYPE.BRACKET
  if (normalized === HANDOFF_TYPE.CUSTOM) return HANDOFF_TYPE.CUSTOM
  return String(fallback || '').trim().toUpperCase() === HANDOFF_TYPE.CUSTOM
    ? HANDOFF_TYPE.CUSTOM
    : HANDOFF_TYPE.BRACKET
}

export const normalizeCpmMode = (value, fallback = CPM_MODE.CLOSE) => {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
  if (normalized === CPM_MODE.OPEN) return CPM_MODE.OPEN
  if (normalized === CPM_MODE.CLOSE) return CPM_MODE.CLOSE
  return String(fallback || '').trim().toUpperCase() === CPM_MODE.OPEN
    ? CPM_MODE.OPEN
    : CPM_MODE.CLOSE
}

export const getCpmTrayKind = (cpmMode) =>
  normalizeCpmMode(cpmMode) === CPM_MODE.OPEN ? TRAY_KIND.CPM_OPEN : TRAY_KIND.CPM_CLOSE

const normalizeHandoffRoleKey = (roleOrSlot) => {
  if (roleOrSlot === 0 || roleOrSlot === '0') return HANDOFF_ROLE_KEY.HEAD
  if (roleOrSlot === 1 || roleOrSlot === '1') return HANDOFF_ROLE_KEY.RELAY_1
  if (roleOrSlot === 2 || roleOrSlot === '2') return HANDOFF_ROLE_KEY.RELAY_2
  const normalizedRole = String(roleOrSlot || '')
    .trim()
    .toUpperCase()
  if (normalizedRole === HANDOFF_ROLE_KEY.HEAD) return HANDOFF_ROLE_KEY.HEAD
  if (normalizedRole === HANDOFF_ROLE_KEY.RELAY_1) return HANDOFF_ROLE_KEY.RELAY_1
  if (normalizedRole === HANDOFF_ROLE_KEY.RELAY_2) return HANDOFF_ROLE_KEY.RELAY_2
  return HANDOFF_ROLE_KEY.HEAD
}

export const getHandoffTrayKind = (handoffType, roleOrSlot) => {
  const normalizedType = normalizeHandoffType(handoffType)
  const roleKey = normalizeHandoffRoleKey(roleOrSlot)
  return HANDOFF_TRAY_KIND_MAP[normalizedType]?.[roleKey] || ''
}

export const isHandoffHeadTrayKind = (trayKind) =>
  HANDOFF_HEAD_TRAY_KIND_SET.has(String(trayKind || '').trim().toLowerCase())

export const TRAY_PLAN_STATE_KEY = 'tr'
export const TRAY_UPDATES_KEY = 'tu'
export const SHOW_TRAY_DEBUG_INDEX = true
const PENDING_TRAY_OP_TIMEOUT_MS = 5000
const PENDING_SLOT_LOCK_TIMEOUT_MS = 5000
const OPTIMISTIC_SLOT_TASK_FADE_REMOVE_MS = 320
const OPTIMISTIC_SLOT_TASK_TTL_MS = 10000
const OPTIMISTIC_PLAN_TTL_MS = 10000
const PLAN_TERMINAL_STATUSES = new Set(['COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL'])
const PLAN_ACTIVE_SYNC_STATUSES = new Set(['DRAFT', 'PENDING', 'RUNNING', 'WAITING', 'PAUSED', 'SETTLING'])
const PLAN_SYNC_SNAPSHOT_MODE = Object.freeze({
  full: 'full',
  activeOnly: 'active_only',
})
export const PLAN_ID_MIGRATED_EVENT = 'trade-plan-id-migrated'
export const OPTIMISTIC_PLAN_ACTION_READY_EVENT = 'trade-optimistic-plan-action-ready'
const PLAN_ALIAS_STORAGE_KEY = 'plan_aliases'

const localPlans = ref([])
const pendingTrayOpsByPlan = new Map()
const pendingSlotLocksByPlan = new Map()
const pendingOptimisticSlotTaskCleanupTimers = new Map()
const pendingOptimisticSlotTaskTtlTimers = new Map()
const dispatchedOptimisticSlotTaskCancels = new Set()
const {
  markTaskCancelling: markStoreTaskCancelling,
  clearTaskCancelling: clearStoreTaskCancelling,
  markPlanCancelling: markStorePlanCancelling,
} = useCancellingStatus()

const ensurePlanUiKey = (plan) => {
  if (!plan || typeof plan !== 'object') return ''
  const currentUiKey = String(plan._ui_key || '').trim()
  if (currentUiKey) return currentUiKey
  const fallbackUiKey = String(plan.plan_id || '').trim() || createDraftTaskId('plan_ui')
  plan._ui_key = fallbackUiKey
  return fallbackUiKey
}

const buildSlotTaskCleanupKey = (planId, slotIndex, taskIndex, trayKind = '') =>
  `${String(planId || '').trim()}|${toInt(slotIndex, 0)}|${toInt(taskIndex, 0)}|${String(trayKind || '').trim()}`

const clearPendingOptimisticSlotTaskCleanupTimer = (cleanupKey) => {
  const timer = pendingOptimisticSlotTaskCleanupTimers.get(cleanupKey)
  if (!timer) return
  clearTimeout(timer)
  pendingOptimisticSlotTaskCleanupTimers.delete(cleanupKey)
}

const clearPendingOptimisticSlotTaskTtlTimer = (cleanupKey) => {
  const timer = pendingOptimisticSlotTaskTtlTimers.get(cleanupKey)
  if (!timer) return
  clearTimeout(timer)
  pendingOptimisticSlotTaskTtlTimers.delete(cleanupKey)
}

const clearPendingOptimisticSlotTaskTimers = (cleanupKey) => {
  clearPendingOptimisticSlotTaskCleanupTimer(cleanupKey)
  clearPendingOptimisticSlotTaskTtlTimer(cleanupKey)
}

const scheduleOptimisticSlotTaskPendingCancel = (taskId) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId || dispatchedOptimisticSlotTaskCancels.has(normalizedTaskId)) return
  dispatchedOptimisticSlotTaskCancels.add(normalizedTaskId)
  markStoreTaskCancelling(normalizedTaskId)
  void api
    .post(`/tasks/${normalizedTaskId}/cancel`)
    .catch((error) => {
      clearStoreTaskCancelling(normalizedTaskId)
      console.warn('[PlanStore] optimistic slot task pending cancel failed:', error)
    })
    .finally(() => {
      dispatchedOptimisticSlotTaskCancels.delete(normalizedTaskId)
    })
}

const dispatchOptimisticPlanActionReady = ({ planId, action }) => {
  const normalizedPlanId = String(planId || '').trim()
  const normalizedAction = String(action || '').trim()
  if (!normalizedPlanId || !normalizedAction || typeof window === 'undefined') return
  setTimeout(() => {
    window.dispatchEvent(
      new CustomEvent(OPTIMISTIC_PLAN_ACTION_READY_EVENT, {
        detail: { planId: normalizedPlanId, action: normalizedAction },
      }),
    )
    if (normalizedAction === 'start') {
      const plan = localPlans.value.find(
        (item) => String(item?.plan_id || '').trim() === normalizedPlanId,
      )
      if (plan) delete plan._optimistic_pending_start_ready
    }
  }, 0)
}

export const toInt = (value, fallback = 0) => {
  const parsed = Number.parseInt(value, 10)
  return Number.isFinite(parsed) ? parsed : fallback
}

export const getTrayDebugTextFromIndex = (index) => {
  if (!SHOW_TRAY_DEBUG_INDEX) return ''
  const idx = Number.parseInt(index, 10)
  if (!Number.isFinite(idx) || idx < 0) return ''
  return `#${idx}`
}

export const getTaskTrayDebugText = (task) =>
  getTrayDebugTextFromIndex(task?.params?.[TRAY_FIELD.taskIndex])

export const isFilledTerminalTaskStatus = (status) =>
  FILLED_TERMINAL_TASK_STATUSES.has(String(status || '').trim().toUpperCase())

export const isTrayFilled = (tray) => tray?.[TRAY_FILLED_FLAG_KEY] === true

export const isTrayFilledTask = (task) =>
  task?.[TRAY_FILLED_TASK_PARAM_KEY] === true || task?.params?.[TRAY_FILLED_TASK_PARAM_KEY] === true

export const getTrayFilledPlaceholderText = () =>
  tGlobal('plan.plan_slot_common.text.current_tray_unavailable_filled')

export const getTrayPlaceholderDisplayText = (task, fallbackText) =>
  isTrayFilledTask(task) ? getTrayFilledPlaceholderText() : fallbackText

const isTerminalPlanStatus = (status) =>
  PLAN_TERMINAL_STATUSES.has(String(status || '').trim().toUpperCase())

const isValidTrayState = (state) =>
  state === TRAY_STATE.placeholder || state === TRAY_STATE.active || state === TRAY_STATE.deprecated

const buildTrayKey = (slotIndex, taskIndex, trayKind) =>
  `${toInt(slotIndex, 0)}|${toInt(taskIndex, 0)}|${trayKind || ''}`

const normalizeTrayUpdate = (update) => {
  if (!update || typeof update !== 'object') return null
  const slotIndex = toInt(update.s, Number.NaN)
  const taskIndex = toInt(update.i, Number.NaN)
  const trayKind = String(update.k || '')
  if (!Number.isFinite(slotIndex) || !Number.isFinite(taskIndex) || !trayKind) return null
  return {
    o: String(update.o || TRAY_OP.upsert).toLowerCase(),
    s: slotIndex,
    i: taskIndex,
    k: trayKind,
    st: update.st,
    t: update.t,
    x: update.x,
  }
}

const getExpectedTrayStateFromUpdate = (update) => {
  if (update.o === TRAY_OP.deprecate) return TRAY_STATE.deprecated
  if (update.o === TRAY_OP.recycle) return TRAY_STATE.placeholder
  if (isValidTrayState(update.st)) return update.st
  if (update.t) return TRAY_STATE.active
  return TRAY_STATE.placeholder
}

const isPendingTrayUpdateAcked = (update, remoteTray, removedTaskId) => {
  if (!remoteTray) return false
  if (update.o === TRAY_OP.recycle && removedTaskId && remoteTray.st === TRAY_STATE.active) {
    return Boolean(remoteTray.t) && String(remoteTray.t) !== removedTaskId
  }
  const expectedState = getExpectedTrayStateFromUpdate(update)
  if (String(remoteTray.st || '') !== expectedState) return false
  if (expectedState === TRAY_STATE.active && update.t && String(remoteTray.t || '') !== String(update.t))
    return false
  return true
}

const applyPendingTrayUpdate = (baseTray, update) => {
  const nextTray = baseTray
    ? { ...baseTray }
    : {
        s: update.s,
        i: update.i,
        k: update.k,
        st: TRAY_STATE.placeholder,
        t: null,
        x: null,
      }
  if (baseTray?.[TRAY_FILLED_FLAG_KEY] === true || isFilledTerminalTaskStatus(update.x)) {
    nextTray[TRAY_FILLED_FLAG_KEY] = true
  }

  if (update.o === TRAY_OP.deprecate) {
    nextTray.st = TRAY_STATE.deprecated
    nextTray.t = null
    nextTray.x = null
    return nextTray
  }

  if (update.o === TRAY_OP.recycle) {
    nextTray.st = TRAY_STATE.placeholder
    nextTray.t = null
    nextTray.x = null
    return nextTray
  }

  const expectedState = getExpectedTrayStateFromUpdate(update)
  nextTray.st = expectedState

  if (update.t !== undefined && update.t !== null) nextTray.t = update.t
  else if (expectedState !== TRAY_STATE.active) nextTray.t = null

  if (update.x !== undefined && update.x !== null) nextTray.x = update.x
  else if (expectedState !== TRAY_STATE.active) nextTray.x = null

  return nextTray
}

const registerPendingTrayUpdates = (planId, updates, removedTaskId) => {
  if (!planId || !Array.isArray(updates) || updates.length === 0) return
  const now = Date.now()
  let planPending = pendingTrayOpsByPlan.get(planId)
  if (!planPending) {
    planPending = new Map()
    pendingTrayOpsByPlan.set(planId, planPending)
  }

  updates.forEach((raw) => {
    const normalized = normalizeTrayUpdate(raw)
    if (!normalized) return
    const trayKey = buildTrayKey(normalized.s, normalized.i, normalized.k)
    planPending.set(trayKey, {
      update: normalized,
      removedTaskId,
      expireAt: now + PENDING_TRAY_OP_TIMEOUT_MS,
    })
  })
}

const dropAckedAndExpiredPendingTrayUpdates = (planId, remoteTrays = []) => {
  const planPending = pendingTrayOpsByPlan.get(planId)
  if (!planPending || planPending.size === 0) return null

  const now = Date.now()
  const remoteTrayMap = new Map()
  remoteTrays.forEach((tray) => {
    const trayKey = buildTrayKey(tray?.s, tray?.i, tray?.k)
    remoteTrayMap.set(trayKey, tray)
  })

  for (const [trayKey, pending] of planPending.entries()) {
    if (pending.expireAt <= now) {
      planPending.delete(trayKey)
      continue
    }
    const remoteTray = remoteTrayMap.get(trayKey)
    if (isPendingTrayUpdateAcked(pending.update, remoteTray, pending.removedTaskId)) {
      planPending.delete(trayKey)
    }
  }

  if (planPending.size === 0) {
    pendingTrayOpsByPlan.delete(planId)
    return null
  }
  return planPending
}

const mergeRemoteTraysWithPending = (planId, remoteTrays = []) => {
  const remoteList = Array.isArray(remoteTrays) ? remoteTrays : []
  const pending = dropAckedAndExpiredPendingTrayUpdates(planId, remoteList)
  if (!pending || pending.size === 0) return remoteList

  const merged = new Map()
  remoteList.forEach((tray) => {
    const trayKey = buildTrayKey(tray?.s, tray?.i, tray?.k)
    merged.set(trayKey, { ...tray })
  })

  for (const { update } of pending.values()) {
    const trayKey = buildTrayKey(update.s, update.i, update.k)
    const baseTray = merged.get(trayKey)
    merged.set(trayKey, applyPendingTrayUpdate(baseTray, update))
  }

  return [...merged.values()].sort((a, b) => {
    const slotA = toInt(a?.s, 999999)
    const slotB = toInt(b?.s, 999999)
    if (slotA !== slotB) return slotA - slotB
    return toInt(a?.i, 999999) - toInt(b?.i, 999999)
  })
}

const registerPendingSlotLock = (planId, slotIndex, locked) => {
  const normalizedPlanId = String(planId || '').trim()
  const normalizedSlotIndex = toInt(slotIndex, Number.NaN)
  if (!normalizedPlanId || !Number.isFinite(normalizedSlotIndex)) return
  let slotMap = pendingSlotLocksByPlan.get(normalizedPlanId)
  if (!slotMap) {
    slotMap = new Map()
    pendingSlotLocksByPlan.set(normalizedPlanId, slotMap)
  }
  slotMap.set(normalizedSlotIndex, {
    locked: !!locked,
    expireAt: Date.now() + PENDING_SLOT_LOCK_TIMEOUT_MS,
  })
}

const resolvePendingSlotLock = (planId, slotIndex, remoteLocked, localLocked) => {
  const normalizedPlanId = String(planId || '').trim()
  const normalizedSlotIndex = toInt(slotIndex, Number.NaN)
  const fallbackValue = remoteLocked ?? localLocked ?? false
  if (!normalizedPlanId || !Number.isFinite(normalizedSlotIndex)) return fallbackValue

  const slotMap = pendingSlotLocksByPlan.get(normalizedPlanId)
  if (!slotMap) return fallbackValue

  const pending = slotMap.get(normalizedSlotIndex)
  if (!pending) return fallbackValue

  if (pending.expireAt <= Date.now()) {
    slotMap.delete(normalizedSlotIndex)
    if (slotMap.size <= 0) pendingSlotLocksByPlan.delete(normalizedPlanId)
    return fallbackValue
  }

  if (typeof remoteLocked === 'boolean' && remoteLocked === pending.locked) {
    slotMap.delete(normalizedSlotIndex)
    if (slotMap.size <= 0) pendingSlotLocksByPlan.delete(normalizedPlanId)
    return remoteLocked
  }

  return pending.locked
}

const resolveSlotDefaultTrayKind = (slot) => {
  if (!slot || typeof slot !== 'object') return ''
  if (slot.defaultTrayKind) return slot.defaultTrayKind
  if (slot.trayKind) return slot.trayKind
  if (slot._trayKind) return slot._trayKind

  const slotMetaKind = slot._trayMeta?.[TRAY_FIELD.kind]
  if (slotMetaKind) return slotMetaKind

  const tasks = Array.isArray(slot.tasks) ? slot.tasks : []
  const firstWithKind = tasks.find((task) => task?.params?.[TRAY_FIELD.kind])
  return firstWithKind?.params?.[TRAY_FIELD.kind] || ''
}

const resolveSlotPlaceholderStrategy = (slot, fallback = 'placeholder') => {
  if (!slot || typeof slot !== 'object') return fallback
  return slot.placeholderStrategy || slot.defaultPlaceholderStrategy || fallback
}

export const getTaskTrayMeta = (task, fallback = {}) => {
  const p = task?.params || {}
  return {
    slotIndex: toInt(p[TRAY_FIELD.slotIndex], toInt(fallback.slotIndex, 0)),
    taskIndex: toInt(p[TRAY_FIELD.taskIndex], toInt(fallback.taskIndex, 0)),
    kind: p[TRAY_FIELD.kind] || fallback.kind || '',
  }
}

const buildPlaceholderUiKey = (slotIndex, taskIndex, trayKind) =>
  `tray_placeholder:${toInt(slotIndex, 0)}:${toInt(taskIndex, 0)}:${String(trayKind || '').trim()}`

export const buildPlaceholderTask = ({
  slotIndex,
  taskIndex,
  trayKind,
  strategyName = 'placeholder',
  extraParams = {},
  trayFilled = false,
}) => ({
  task_id: createDraftTaskId(`tray_${slotIndex}_${taskIndex}`),
  _ui_key: buildPlaceholderUiKey(slotIndex, taskIndex, trayKind),
  [TRAY_FILLED_TASK_PARAM_KEY]: trayFilled === true,
  strategy_name: strategyName,
  status: 'EMPTY',
  isPlaceholder: true,
  params: {
    [TRAY_FIELD.slotIndex]: toInt(slotIndex, 0),
    [TRAY_FIELD.taskIndex]: toInt(taskIndex, 0),
    [TRAY_FIELD.kind]: trayKind || '',
    [TRAY_FILLED_TASK_PARAM_KEY]: trayFilled === true,
    ...extraParams,
  },
})

export const sortTasksByTrayIndex = (tasks = []) =>
  [...tasks].sort((a, b) => {
    const ma = getTaskTrayMeta(a, { taskIndex: 999999 })
    const mb = getTaskTrayMeta(b, { taskIndex: 999999 })
    return ma.taskIndex - mb.taskIndex
  })

const buildOptimisticSlotTask = ({
  taskId,
  strategyName,
  status = 'LOADING',
  progress,
  taskMeta,
  taskParams = {},
}) => ({
  task_id: taskId,
  _ui_key: taskId,
  _is_optimistic_slot_task: true,
  _optimistic_created_at: Number(taskParams?._optimistic_created_at || 0) || Date.now(),
  isPlaceholder: false,
  strategy_name: strategyName,
  status,
  progress: progress || tGlobal('ui.board_strategy.progress.progress'),
  params: {
    ...taskParams,
    [TRAY_FIELD.slotIndex]: taskMeta.slotIndex,
    [TRAY_FIELD.taskIndex]: taskMeta.taskIndex,
    [TRAY_FIELD.kind]: taskMeta.kind,
  },
})

const resolveSlotTaskArrayIndex = (slot, taskIndex, taskMeta) => {
  const tasks = Array.isArray(slot?.tasks) ? slot.tasks : []
  const targetKey = buildTrayKey(taskMeta?.slotIndex, taskMeta?.taskIndex, taskMeta?.kind)
  const directIndex = Number.parseInt(taskIndex, 10)
  if (Number.isFinite(directIndex) && tasks[directIndex]) {
    const directMeta = getTaskTrayMeta(tasks[directIndex], {
      slotIndex: slot?.index,
      taskIndex: directIndex,
      kind: resolveSlotDefaultTrayKind(slot),
    })
    if (buildTrayKey(directMeta.slotIndex, directMeta.taskIndex, directMeta.kind) === targetKey) {
      return directIndex
    }
  }

  if (!targetKey) return -1

  return tasks.findIndex((task, visualIndex) => {
    const meta = getTaskTrayMeta(task, {
      slotIndex: slot?.index,
      taskIndex: visualIndex,
      kind: resolveSlotDefaultTrayKind(slot),
    })
    return buildTrayKey(meta.slotIndex, meta.taskIndex, meta.kind) === targetKey
  })
}

const isPreservableOptimisticSlotTask = (task) =>
  Boolean(
    task &&
      typeof task === 'object' &&
      !task.isPlaceholder &&
      task._is_optimistic_slot_task &&
      !task._is_optimistic_slot_task_failing,
  )

const getOptimisticSlotTaskCreatedAt = (task) => {
  const createdAt = Number(task?._optimistic_created_at || 0)
  return Number.isFinite(createdAt) && createdAt > 0 ? createdAt : Date.now()
}

const scheduleOptimisticSlotTaskExpiry = ({
  planId,
  slotIndex,
  taskIndex,
  trayKind,
  taskUiKey,
  createdAt,
}) => {
  const cleanupKey = buildSlotTaskCleanupKey(planId, slotIndex, taskIndex, trayKind)
  clearPendingOptimisticSlotTaskTtlTimer(cleanupKey)
  const normalizedCreatedAt = Number(createdAt || 0) || Date.now()
  const removeIfStillOptimistic = () => {
    const latestPlan = localPlans.value.find((p) => p.plan_id === planId)
    const latestSlot = latestPlan?.slots?.find((s) => s.index === slotIndex)
    if (!latestSlot) {
      pendingOptimisticSlotTaskTtlTimers.delete(cleanupKey)
      return
    }

    const trayKey = buildTrayKey(slotIndex, taskIndex, trayKind)
    const latestTaskIndex = (latestSlot.tasks || []).findIndex((task, visualIndex) => {
      if (!isPreservableOptimisticSlotTask(task)) return false
      if (taskUiKey && task._ui_key !== taskUiKey) return false
      const meta = getTaskTrayMeta(task, {
        slotIndex,
        taskIndex: visualIndex,
        kind: resolveSlotDefaultTrayKind(latestSlot),
      })
      return buildTrayKey(meta.slotIndex, meta.taskIndex, meta.kind) === trayKey
    })

    if (latestTaskIndex >= 0) {
      latestSlot.tasks.splice(latestTaskIndex, 1)
      latestSlot.tasks = sortTasksByTrayIndex(latestSlot.tasks || [])
      latestSlot._allowEmpty = latestSlot.tasks.length === 0
    }
    pendingOptimisticSlotTaskTtlTimers.delete(cleanupKey)
  }

  const remainingMs = normalizedCreatedAt + OPTIMISTIC_SLOT_TASK_TTL_MS - Date.now()
  if (remainingMs <= 0) {
    removeIfStillOptimistic()
    return
  }

  const timer = setTimeout(removeIfStillOptimistic, remainingMs)
  pendingOptimisticSlotTaskTtlTimers.set(cleanupKey, timer)
}

export const buildTrayUpdate = ({
  op,
  slotIndex,
  taskIndex,
  trayKind,
  trayState,
  taskId,
  taskStatus,
}) => {
  const payload = {
    o: op,
    s: toInt(slotIndex, 0),
    i: toInt(taskIndex, 0),
    k: trayKind || '',
  }
  if (trayState) payload.st = trayState
  if (taskId) payload.t = taskId
  if (taskStatus) payload.x = taskStatus
  return payload
}

const postTrayUpdates = async (planId, updates, extraPayload = {}, options = {}) => {
  if (!planId || !Array.isArray(updates) || updates.length === 0) return
  // 先记录本地待确认操作，避免轮询旧快照造成 UI 闪烁
  registerPendingTrayUpdates(planId, updates, options.removedTaskId)
  try {
    // compact payload: { tu: [...] }
    await api.patch(`/plans/${planId}/params`, { ...extraPayload, [TRAY_UPDATES_KEY]: updates })
  } catch (e) {
    // optimistic 过渡假卡仍可能命中临时 plan_id；这类 404 先静默跳过。
    const code = e?.response?.status
    if (code !== 404) {
      console.warn(`[tray-sync] patch failed for plan ${planId}:`, e?.response?.data || e?.message)
    }
    if (options.rethrowOnError) throw e
  }
}

const normalizeSlotTasks = (slot) => {
  const tasks = Array.isArray(slot?.tasks) ? slot.tasks : []
  const defaultKind = resolveSlotDefaultTrayKind(slot)
  const next = tasks.map((task, visualIndex) => {
    const meta = getTaskTrayMeta(task, {
      slotIndex: slot.index,
      taskIndex: visualIndex,
      kind: defaultKind,
    })
    return {
      ...task,
      params: {
        ...task.params,
        [TRAY_FIELD.slotIndex]: meta.slotIndex,
        [TRAY_FIELD.taskIndex]: meta.taskIndex,
        [TRAY_FIELD.kind]: meta.kind,
      },
    }
  })
  slot.tasks = sortTasksByTrayIndex(next)
}

const ensurePlanTaskMeta = (plan) => {
  if (!plan || !Array.isArray(plan.slots)) return
  plan.slots.forEach((slot) => normalizeSlotTasks(slot))
}

const isDraftPlanRecord = (plan) => String(plan?.status || '').trim().toUpperCase() === 'DRAFT'

const initPlans = () => {
  localPlans.value = []
}

initPlans()

const movePendingTrayOpsMapKey = (fromPlanId, toPlanId) => {
  const fromKey = String(fromPlanId || '').trim()
  const toKey = String(toPlanId || '').trim()
  if (!fromKey || !toKey || fromKey === toKey) return

  const fromPending = pendingTrayOpsByPlan.get(fromKey)
  if (!fromPending) return

  pendingTrayOpsByPlan.delete(fromKey)
  const toPending = pendingTrayOpsByPlan.get(toKey)
  if (!toPending) {
    pendingTrayOpsByPlan.set(toKey, fromPending)
    return
  }

  for (const [trayKey, pending] of fromPending.entries()) {
    toPending.set(trayKey, pending)
  }
}

const getNextTrayTaskIndex = (slot, trayKind, minTaskIndex = 0) => {
  const tasks = Array.isArray(slot?.tasks) ? slot.tasks : []
  const allIndices = tasks.map((t) => getTaskTrayMeta(t).taskIndex).filter((v) => Number.isFinite(v))
  const sameKindIndices = tasks
    .map((t) => getTaskTrayMeta(t))
    .filter((m) => m.kind === trayKind)
    .map((m) => m.taskIndex)
    .filter((v) => Number.isFinite(v))

  if (sameKindIndices.length > 0) return Math.max(...sameKindIndices) + 1
  if (allIndices.length > 0) return Math.max(Math.max(...allIndices) + 1, toInt(minTaskIndex, 0))
  return toInt(minTaskIndex, 0)
}

const buildActiveTaskFromRemote = (slot, tray, remoteTask, cachedTask = null) => {
  const fallbackKind = resolveSlotDefaultTrayKind(slot)
  const baseParams = {
    [TRAY_FIELD.slotIndex]: toInt(tray.s, 0),
    [TRAY_FIELD.taskIndex]: toInt(tray.i, 0),
    [TRAY_FIELD.kind]: tray.k || fallbackKind,
  }
  const localSnapshot =
    cachedTask && typeof cachedTask === 'object' && !cachedTask.isPlaceholder ? cachedTask : null

  if (!remoteTask) {
    if (localSnapshot) {
      return {
        ...localSnapshot,
        task_id: tray.t || localSnapshot.task_id || `dt_pending_${tray.s}_${tray.i}`,
        [TRAY_FILLED_TASK_PARAM_KEY]: isTrayFilled(tray) || localSnapshot?.[TRAY_FILLED_TASK_PARAM_KEY] === true,
        isPlaceholder: false,
        status: tray.x || localSnapshot.status || 'PENDING',
        params: {
          ...localSnapshot.params,
          ...baseParams,
          [TRAY_FILLED_TASK_PARAM_KEY]:
            isTrayFilled(tray) || localSnapshot?.params?.[TRAY_FILLED_TASK_PARAM_KEY] === true,
        },
      }
    }

    return {
      task_id: tray.t || `dt_pending_${tray.s}_${tray.i}`,
      [TRAY_FILLED_TASK_PARAM_KEY]: isTrayFilled(tray),
      isPlaceholder: false,
      status: tray.x || 'PENDING',
      strategy_name: 'loading...',
      params: {
        ...baseParams,
        [TRAY_FILLED_TASK_PARAM_KEY]: isTrayFilled(tray),
      },
    }
  }

  const shouldDispatchPendingCancel = Boolean(localSnapshot?._optimistic_pending_cancel)
  const nextTask = {
    ...localSnapshot,
    ...remoteTask,
    task_id:
      remoteTask.task_id || tray.t || localSnapshot?.task_id || `tray_pending_${tray.s}_${tray.i}`,
    _ui_key:
      String(remoteTask?._ui_key || '').trim() ||
      String(localSnapshot?._ui_key || '').trim() ||
      remoteTask.task_id ||
      tray.t ||
      localSnapshot?.task_id ||
      `tray_pending_${tray.s}_${tray.i}`,
    _is_optimistic_slot_task: false,
    _is_optimistic_slot_task_failing: false,
    [TRAY_FILLED_TASK_PARAM_KEY]: isTrayFilled(tray) || isFilledTerminalTaskStatus(remoteTask.status || tray.x),
    isPlaceholder: false,
    status: remoteTask.status || tray.x || localSnapshot?.status || 'PENDING',
    strategy_name: remoteTask.strategy_name || localSnapshot?.strategy_name || 'loading...',
    params: (() => {
      const nextParams = {
        ...localSnapshot?.params,
        ...remoteTask.params,
        ...baseParams,
        [TRAY_FILLED_TASK_PARAM_KEY]:
          isTrayFilled(tray) || isFilledTerminalTaskStatus(remoteTask.status || tray.x),
      }
      const localAccountFields = localSnapshot?.params || {}
      ;['exchange', 'account', 'account_desc'].forEach((field) => {
        if (localAccountFields[field] !== undefined && localAccountFields[field] !== '') {
          nextParams[field] = localAccountFields[field]
        }
      })
      return nextParams
    })(),
    exchange:
      localSnapshot?.exchange !== undefined && localSnapshot?.exchange !== ''
        ? localSnapshot.exchange
        : remoteTask.exchange,
    account:
      localSnapshot?.account !== undefined && localSnapshot?.account !== ''
        ? localSnapshot.account
        : remoteTask.account,
    account_desc:
      localSnapshot?.account_desc !== undefined && localSnapshot?.account_desc !== ''
        ? localSnapshot.account_desc
        : remoteTask.account_desc,
  }
  delete nextTask._optimistic_pending_cancel

  if (shouldDispatchPendingCancel) {
    scheduleOptimisticSlotTaskPendingCancel(nextTask.task_id)
  }

  return nextTask
}

const findRemoteTaskByTrayMeta = (activeTasksMap, planId, tray) => {
  if (!activeTasksMap || typeof activeTasksMap !== 'object' || !tray) return null
  const traySlotIndex = toInt(tray.s, Number.NaN)
  const trayTaskIndex = toInt(tray.i, Number.NaN)
  const trayKind = String(tray.k || '').trim()
  if (!Number.isFinite(traySlotIndex) || !Number.isFinite(trayTaskIndex) || !trayKind) return null

  for (const task of Object.values(activeTasksMap)) {
    if (!task || typeof task !== 'object') continue
    if (String(task.parent_id || '').trim() !== String(planId || '').trim()) continue
    const params = task.params && typeof task.params === 'object' ? task.params : {}
    if (toInt(params[TRAY_FIELD.slotIndex], Number.NaN) !== traySlotIndex) continue
    if (toInt(params[TRAY_FIELD.taskIndex], Number.NaN) !== trayTaskIndex) continue
    if (String(params[TRAY_FIELD.kind] || '').trim() !== trayKind) continue
    return task
  }

  return null
}

const collectRemoteTasksByTrayKey = (activeTasksMap, planId, slotIndex) => {
  const remoteTaskMap = new Map()
  if (!activeTasksMap || typeof activeTasksMap !== 'object') return remoteTaskMap

  const normalizedPlanId = String(planId || '').trim()
  const normalizedSlotIndex = toInt(slotIndex, Number.NaN)
  if (!normalizedPlanId || !Number.isFinite(normalizedSlotIndex)) return remoteTaskMap

  for (const task of Object.values(activeTasksMap)) {
    if (!task || typeof task !== 'object') continue
    if (String(task.parent_id || '').trim() !== normalizedPlanId) continue
    const params = task.params && typeof task.params === 'object' ? task.params : {}
    const taskSlotIndex = toInt(params[TRAY_FIELD.slotIndex], Number.NaN)
    const taskIndex = toInt(params[TRAY_FIELD.taskIndex], Number.NaN)
    const trayKind = String(params[TRAY_FIELD.kind] || '').trim()
    if (taskSlotIndex !== normalizedSlotIndex) continue
    if (!Number.isFinite(taskIndex) || !trayKind) continue
    remoteTaskMap.set(buildTrayKey(taskSlotIndex, taskIndex, trayKind), task)
  }

  return remoteTaskMap
}

const buildTrayFromRemoteTask = (task, fallback = {}) => {
  const meta = getTaskTrayMeta(task, fallback)
  return {
    s: meta.slotIndex,
    i: meta.taskIndex,
    k: meta.kind,
    st: TRAY_STATE.active,
    t: task?.task_id || '',
    x: task?.status || '',
    [TRAY_FILLED_FLAG_KEY]: isFilledTerminalTaskStatus(task?.status),
  }
}

const buildPlaceholderFromTray = (slot, tray) => {
  const trayKind = tray.k || resolveSlotDefaultTrayKind(slot)
  const strategyName = resolveSlotPlaceholderStrategy(slot)
  return buildPlaceholderTask({
    slotIndex: tray.s,
    taskIndex: tray.i,
    trayKind,
    strategyName,
    trayFilled: isTrayFilled(tray),
  })
}

const buildSlotsFromRemote = (plan, remoteTask, activeTasksMap, deletedTaskIds) => {
  const planId = plan?.plan_id || remoteTask?.task_id || ''
  const remoteState = remoteTask?.plan_state || {}
  const remoteSlots = Array.isArray(remoteState.slots) ? remoteState.slots : []
  const remoteTrays = Array.isArray(remoteState[TRAY_PLAN_STATE_KEY])
    ? remoteState[TRAY_PLAN_STATE_KEY].map((tray) =>
        deletedTaskIds?.has(String(tray.t || ''))
          ? { ...tray, st: TRAY_STATE.placeholder, t: null, x: null }
          : tray,
      )
    : []
  const trays = mergeRemoteTraysWithPending(planId, remoteTrays)

  const localSlotMap = new Map((plan.slots || []).map((s) => [toInt(s.index), s]))
  const remoteSlotMap = new Map(remoteSlots.map((s) => [toInt(s.index), s]))

  const allIndices = new Set([...localSlotMap.keys(), ...remoteSlotMap.keys()])

  const nextSlots = [...allIndices]
    .sort((a, b) => a - b)
    .map((idx) => {
      const localSlot = localSlotMap.get(idx) || {}
      const remoteSlot = remoteSlotMap.get(idx) || {}
      const slot = {
        ...localSlot,
        ...remoteSlot,
        index: idx,
        role: remoteSlot.role || localSlot.role || 'UNKNOWN',
        isLocked: resolvePendingSlotLock(
          planId,
          idx,
          typeof remoteSlot.isLocked === 'boolean' ? remoteSlot.isLocked : undefined,
          typeof localSlot.isLocked === 'boolean' ? localSlot.isLocked : undefined,
        ),
        _allowEmpty: localSlot._allowEmpty ?? false,
        title: remoteSlot.title || localSlot.title || '',
        price: remoteSlot.price ?? localSlot.price,
        quota: remoteSlot.quota ?? localSlot.quota,
      }

      const traysInSlotAll = trays.filter((tr) => toInt(tr.s) === idx)
      const blockedTrayKeys = new Set(
        traysInSlotAll
          .filter((tr) => tr.st === TRAY_STATE.placeholder || tr.st === TRAY_STATE.deprecated)
          .map((tr) => buildTrayKey(tr.s, tr.i, tr.k || resolveSlotDefaultTrayKind(slot))),
      )
      const traysInSlot = traysInSlotAll
        .filter((tr) => tr.st !== TRAY_STATE.deprecated)
        .sort((a, b) => toInt(a.i, 999999) - toInt(b.i, 999999))
      const localTasksInSlot = Array.isArray(localSlot.tasks) ? localSlot.tasks : []
      const localTaskById = new Map()
      const localTaskByTrayKey = new Map()
      const remoteTaskByTrayKey = collectRemoteTasksByTrayKey(activeTasksMap, planId, idx)
      const renderedTrayKeys = new Set()

      localTasksInSlot.forEach((task, visualIndex) => {
        const meta = getTaskTrayMeta(task, {
          slotIndex: idx,
          taskIndex: visualIndex,
          kind: resolveSlotDefaultTrayKind(localSlot),
        })
        const trayKey = buildTrayKey(meta.slotIndex, meta.taskIndex, meta.kind)
        if (!task) return
        if (task.isPlaceholder) {
          blockedTrayKeys.add(trayKey)
          return
        }
        if (task.task_id) localTaskById.set(String(task.task_id), task)
        localTaskByTrayKey.set(trayKey, task)
      })

      if (traysInSlot.length > 0) {
        slot.tasks = traysInSlot
          .map((tr) => {
            const trayTaskId = tr?.t ? String(tr.t) : ''
            const trayKey = buildTrayKey(tr.s, tr.i, tr.k || resolveSlotDefaultTrayKind(slot))
            const localTrayTask = localTaskByTrayKey.get(trayKey)
            const cachedTask =
              trayTaskId && !isPreservableOptimisticSlotTask(localTrayTask)
                ? localTaskById.get(trayTaskId)
                : localTrayTask
            renderedTrayKeys.add(trayKey)
            if (tr.st === TRAY_STATE.placeholder) {
              blockedTrayKeys.add(trayKey)
              if (isPreservableOptimisticSlotTask(cachedTask)) return cachedTask
              return buildPlaceholderFromTray(slot, tr)
            }
            const remoteTask = trayTaskId
              ? activeTasksMap?.[trayTaskId]
              : remoteTaskByTrayKey.get(trayKey) || findRemoteTaskByTrayMeta(activeTasksMap, planId, tr)
            if (remoteTask) {
              clearPendingOptimisticSlotTaskTimers(
                buildSlotTaskCleanupKey(
                  planId,
                  toInt(tr.s, idx),
                  toInt(tr.i, 0),
                  tr.k || resolveSlotDefaultTrayKind(slot),
                ),
              )
              return buildActiveTaskFromRemote(slot, tr, remoteTask, cachedTask)
            }
            return buildActiveTaskFromRemote(slot, tr, remoteTask, cachedTask)
          })
          .filter(Boolean)
      } else {
        // running plans render only from backend tray truth source.
        slot.tasks = []
      }

      remoteTaskByTrayKey.forEach((remoteTask, trayKey) => {
        if (renderedTrayKeys.has(trayKey)) return
        if (blockedTrayKeys.has(trayKey)) return
        const cachedTask =
          localTaskById.get(String(remoteTask?.task_id || '')) || localTaskByTrayKey.get(trayKey)
        const remoteTray = buildTrayFromRemoteTask(remoteTask, {
          slotIndex: idx,
          kind: resolveSlotDefaultTrayKind(slot),
        })
        clearPendingOptimisticSlotTaskTimers(
          buildSlotTaskCleanupKey(
            planId,
            remoteTray.s,
            remoteTray.i,
            remoteTray.k || resolveSlotDefaultTrayKind(slot),
          ),
        )
        const nextTask = buildActiveTaskFromRemote(slot, remoteTray, remoteTask, cachedTask)
        if (nextTask) {
          slot.tasks.push(nextTask)
          renderedTrayKeys.add(trayKey)
        }
      })

      localTaskByTrayKey.forEach((localTask, trayKey) => {
        if (renderedTrayKeys.has(trayKey)) return
        if (!isPreservableOptimisticSlotTask(localTask)) return
        slot.tasks.push(localTask)
        renderedTrayKeys.add(trayKey)
      })

      slot.tasks = sortTasksByTrayIndex(slot.tasks || [])

      return slot
    })

  return nextSlots
}

const replaceLocalPlan = (planId, nextPlan, options = {}) => {
  const normalizedPlanId = String(planId || '').trim()
  if (!normalizedPlanId || !nextPlan || typeof nextPlan !== 'object') return null
  const idx = localPlans.value.findIndex((item) => String(item?.plan_id || '').trim() === normalizedPlanId)
  if (idx === -1) return null
  const previous = localPlans.value[idx]
  const merged = {
    ...previous,
    ...nextPlan,
  }
  if (options.keepUiKey !== false) {
    merged._ui_key = previous?._ui_key || nextPlan?._ui_key || merged.plan_id
  }
  ensurePlanUiKey(merged)
  ensurePlanTaskMeta(merged)
  localPlans.value[idx] = merged
  return merged
}

const insertOptimisticDraftPlan = (plan) => {
  if (!plan || typeof plan !== 'object') return null
  const optimisticPlan = {
    ...plan,
    _is_optimistic_plan: true,
  }
  if (!Array.isArray(optimisticPlan.slots)) optimisticPlan.slots = []
  ensurePlanUiKey(optimisticPlan)
  optimisticPlan.slots.forEach((slot) => {
    if (!Array.isArray(slot.tasks)) slot.tasks = []
    if (typeof slot._allowEmpty !== 'boolean') slot._allowEmpty = false
    normalizeSlotTasks(slot)
  })
  localPlans.value.unshift(optimisticPlan)
  return optimisticPlan
}

const markOptimisticPlanPendingAction = (planId, action) => {
  const normalizedPlanId = String(planId || '').trim()
  const normalizedAction = String(action || '').trim()
  if (!normalizedPlanId || !normalizedAction) return false
  const plan = localPlans.value.find(
    (item) => String(item?.plan_id || '').trim() === normalizedPlanId,
  )
  if (!plan?._is_optimistic_plan) return false

  if (normalizedAction === 'cancel') {
    plan._optimistic_pending_cancel = true
    plan._optimistic_pending_start = false
    return true
  }
  if (normalizedAction === 'start') {
    if (plan._optimistic_pending_cancel) return false
    plan._optimistic_pending_start = true
    return true
  }
  return false
}

const markOptimisticSlotTaskPendingCancel = (planId, slotIndex, taskIndex, taskId = '') => {
  const normalizedPlanId = String(planId || '').trim()
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedPlanId) return false
  const plan = localPlans.value.find(
    (item) => String(item?.plan_id || '').trim() === normalizedPlanId,
  )
  const normalizedSlotIndex = toInt(slotIndex, Number.NaN)
  const slot = plan?.slots?.find((item) => toInt(item?.index, Number.NaN) === normalizedSlotIndex)
  if (!slot || !Array.isArray(slot.tasks)) return false

  let targetIndex = toInt(taskIndex, Number.NaN)
  let targetTask = Number.isFinite(targetIndex) ? slot.tasks[targetIndex] : null
  if (
    !targetTask ||
    (normalizedTaskId && String(targetTask.task_id || '').trim() !== normalizedTaskId)
  ) {
    targetIndex = slot.tasks.findIndex(
      (task) => normalizedTaskId && String(task?.task_id || '').trim() === normalizedTaskId,
    )
    targetTask = targetIndex >= 0 ? slot.tasks[targetIndex] : null
  }
  if (!isPreservableOptimisticSlotTask(targetTask)) return false
  targetTask._optimistic_pending_cancel = true
  return true
}

const applyRemotePlanSnapshot = (remotePlan, options = {}) => {
  if (!remotePlan || typeof remotePlan !== 'object') return null
  const planId = String(remotePlan.plan_id || remotePlan.task_id || '').trim()
  if (!planId) return null

  const existing =
    localPlans.value.find((item) => String(item?.plan_id || '').trim() === planId) || null
  const remotePlanAlias = String(
    remotePlan?.params?.planAlias ||
      remotePlan?.planAlias ||
      remotePlan?.params?.plan_alias ||
      remotePlan?.plan_alias ||
      '',
  ).trim()
  const nextPlan = {
    ...existing,
    ...remotePlan,
    plan_id: planId,
    type: remotePlan.type || remotePlan.strategy_name || existing?.type || '',
    status: remotePlan.status || existing?.status || 'DRAFT',
    params: { ...existing?.params, ...remotePlan.params },
    slots: buildSlotsFromRemote(
      existing || remotePlan,
      remotePlan,
      options.activeTasksMap || {},
      options.deletedTaskIds,
    ),
  }
  if (remotePlanAlias) {
    nextPlan.planAlias = remotePlanAlias
    nextPlan.plan_alias = remotePlanAlias
    nextPlan.params.planAlias = remotePlanAlias
    nextPlan.params.plan_alias = remotePlanAlias
  } else {
    const cachedPlanAlias = String(
      existing?.params?.planAlias ||
        existing?.planAlias ||
        existing?.params?.plan_alias ||
        existing?.plan_alias ||
        '',
    ).trim()
    if (cachedPlanAlias) {
      nextPlan.planAlias = cachedPlanAlias
      nextPlan.plan_alias = cachedPlanAlias
      nextPlan.params.planAlias = cachedPlanAlias
      nextPlan.params.plan_alias = cachedPlanAlias
    }
  }

  const clientCreateKey = String(remotePlan.client_create_key || remotePlan.clientCreateKey || '').trim()
  if (!existing && clientCreateKey) {
    const optimisticIdx = localPlans.value.findIndex(
      (item) =>
        Boolean(item?._is_optimistic_plan) &&
        String(item?.client_create_key || item?.clientCreateKey || '').trim() === clientCreateKey,
    )
    if (optimisticIdx !== -1) {
      const optimisticPlan = localPlans.value[optimisticIdx]
      const pendingAction = optimisticPlan?._optimistic_pending_cancel
        ? 'cancel'
        : optimisticPlan?._optimistic_pending_start
          ? 'start'
          : ''
      movePendingTrayOpsMapKey(optimisticPlan?.plan_id, planId)
      localPlans.value[optimisticIdx] = {
        ...optimisticPlan,
        ...nextPlan,
        _is_optimistic_plan: false,
        _ui_key: optimisticPlan?._ui_key || nextPlan.plan_id,
      }
      delete localPlans.value[optimisticIdx]._optimistic_pending_start
      delete localPlans.value[optimisticIdx]._optimistic_pending_cancel
      if (pendingAction === 'start') {
        localPlans.value[optimisticIdx]._optimistic_pending_start_ready = true
      }
      ensurePlanTaskMeta(localPlans.value[optimisticIdx])
      if (pendingAction === 'cancel') {
        markStorePlanCancelling(planId)
      }
      if (pendingAction) {
        dispatchOptimisticPlanActionReady({ planId, action: pendingAction })
      }
      return localPlans.value[optimisticIdx]
    }
  }

  if (existing) {
    return replaceLocalPlan(planId, nextPlan, { keepUiKey: true })
  }

  if (!Array.isArray(nextPlan.slots)) nextPlan.slots = []
  ensurePlanUiKey(nextPlan)
  nextPlan.slots.forEach((slot) => {
    if (!Array.isArray(slot.tasks)) slot.tasks = []
    if (typeof slot._allowEmpty !== 'boolean') slot._allowEmpty = false
    normalizeSlotTasks(slot)
  })
  localPlans.value.unshift(nextPlan)
  return localPlans.value[0] || nextPlan
}

const collectTrayUpsertsFromPlan = (plan) => {
  const updates = []
  ;(plan.slots || []).forEach((slot) => {
    ;(slot.tasks || []).forEach((task, visualIndex) => {
      const meta = getTaskTrayMeta(task, {
        slotIndex: slot.index,
        taskIndex: visualIndex,
        kind: resolveSlotDefaultTrayKind(slot),
      })
      const state = task.isPlaceholder ? TRAY_STATE.placeholder : TRAY_STATE.active
      updates.push(
        buildTrayUpdate({
          op: TRAY_OP.upsert,
          slotIndex: meta.slotIndex,
          taskIndex: meta.taskIndex,
          trayKind: meta.kind,
          trayState: state,
          taskId: task.isPlaceholder ? undefined : task.task_id,
          taskStatus: task.isPlaceholder ? undefined : task.status,
        }),
      )
    })
  })
  return updates
}

const buildDraftPlanSlotPayloads = (plan) => {
  if (!plan || !Array.isArray(plan.slots)) return []
  return plan.slots
    .map((slot) => {
      if (!slot || typeof slot !== 'object') return null
      const slotIndex = toInt(slot.index, Number.NaN)
      if (!Number.isFinite(slotIndex) || slotIndex < 0) return null

      const nextPayload = {
        index: slotIndex,
      }

      if (slot.role !== undefined) nextPayload.role = slot.role
      if (slot.isLocked !== undefined) nextPayload.isLocked = !!slot.isLocked
      if (slot.title !== undefined) nextPayload.title = slot.title || ''
      if (slot.price !== undefined && slot.price !== null && slot.price !== '') {
        nextPayload.price = slot.price
      }
      if (slot.quota !== undefined && slot.quota !== null && slot.quota !== '') {
        nextPayload.quota = slot.quota
      }

      for (const fieldKey of [
        'sl_price',
        'rr_ratio',
        'be_risk_ratio',
        'sl_ratio',
        'tp_ratio',
        'tp_price',
        'be_ratio',
        'param_locked',
        'auto_close_orders_paused',
      ]) {
        if (slot[fieldKey] !== undefined) nextPayload[fieldKey] = slot[fieldKey]
      }

      return nextPayload
    })
    .filter(Boolean)
}

export function usePlanStore() {
  const { migratePlanLastConfirmedSubTaskPage } = usePlanSubTaskPagePreferences()

  const addPlan = (plan) => {
    if (!Array.isArray(plan.slots)) plan.slots = []
    ensurePlanUiKey(plan)
    plan.slots.forEach((slot) => {
      if (!Array.isArray(slot.tasks)) slot.tasks = []
      if (typeof slot._allowEmpty !== 'boolean') slot._allowEmpty = false
      normalizeSlotTasks(slot)
    })
    localPlans.value.unshift(plan)
  }

  const addSlotToPlan = (planId) => {
    const plan = localPlans.value.find((p) => p.plan_id === planId)
    if (!plan) return

    const newIndex = plan.slots.length > 0 ? Math.max(...plan.slots.map((s) => s.index)) + 1 : 1
    plan.slots.push({
      index: newIndex,
      price: null,
      quota: null,
      isLocked: false,
      _allowEmpty: false,
      tasks: [],
    })
  }

  const removePlan = (id) => {
    localPlans.value = localPlans.value.filter((p) => p.plan_id !== id)
    pendingTrayOpsByPlan.delete(id)
  }

  const migratePlanReferenceId = (fromPlanId, toPlanId) => {
    const normalizedFromPlanId = String(fromPlanId || '').trim()
    const normalizedToPlanId = String(toPlanId || '').trim()
    if (!normalizedFromPlanId || !normalizedToPlanId || normalizedFromPlanId === normalizedToPlanId) {
      return
    }

    localPlans.value.forEach((plan) => {
      if (!plan?.params || String(plan.params.prereq_id || '').trim() !== normalizedFromPlanId) {
        return
      }

      plan.params.prereq_id = normalizedToPlanId
      const currentPrereqAlias = String(plan.params.prereq_alias || '').trim()
      if (!currentPrereqAlias || currentPrereqAlias.startsWith('ID:')) {
        plan.params.prereq_alias = `ID:${normalizedToPlanId}`
      }
    })

    try {
      const rawAliasMap = localStorage.getItem(PLAN_ALIAS_STORAGE_KEY)
      if (rawAliasMap) {
        const parsedAliasMap = JSON.parse(rawAliasMap)
        if (parsedAliasMap && typeof parsedAliasMap === 'object' && !Array.isArray(parsedAliasMap)) {
          const nextAliasMap = { ...parsedAliasMap }
          if (Object.prototype.hasOwnProperty.call(nextAliasMap, normalizedFromPlanId)) {
            if (!Object.prototype.hasOwnProperty.call(nextAliasMap, normalizedToPlanId)) {
              nextAliasMap[normalizedToPlanId] = nextAliasMap[normalizedFromPlanId]
            }
            delete nextAliasMap[normalizedFromPlanId]
            localStorage.setItem(PLAN_ALIAS_STORAGE_KEY, JSON.stringify(nextAliasMap))
          }
        }
      }
    } catch {
      // ignore localStorage migration failures
    }

    migratePlanLastConfirmedSubTaskPage(normalizedFromPlanId, normalizedToPlanId)

    if (typeof window !== 'undefined') {
      window.dispatchEvent(
        new CustomEvent(PLAN_ID_MIGRATED_EVENT, {
          detail: {
            fromPlanId: normalizedFromPlanId,
            toPlanId: normalizedToPlanId,
          },
        }),
      )
    }
  }

  const updateSlotLock = (planId, slotIndex) => {
    const plan = localPlans.value.find((p) => p.plan_id === planId)
    if (!plan) return
    const slot = plan.slots.find((s) => s.index === slotIndex)
    if (slot) {
      slot.isLocked = !slot.isLocked
      registerPendingSlotLock(planId, slotIndex, slot.isLocked)
    }
  }

  const addTaskToSlot = (planId, slotPayload) => {
    const plan = localPlans.value.find((p) => p.plan_id === planId)
    if (!plan) return

    const slotIndex = typeof slotPayload === 'object' ? slotPayload?.slotIndex : slotPayload
    const slot = plan.slots.find((s) => s.index === slotIndex)
    if (!slot) return
    slot._allowEmpty = false

    const payload = typeof slotPayload === 'object' ? slotPayload || {} : {}
    const trayKind =
      payload.trayKind ||
      payload[TRAY_FIELD.kind] ||
      resolveSlotDefaultTrayKind(slot) ||
      resolveSlotDefaultTrayKind({ tasks: slot.tasks })
    if (!trayKind) {
      console.warn(`[tray-sync] missing tray kind, skip add-task. plan=${planId} slot=${slotIndex}`)
      return
    }

    const placeholderStrategy =
      payload.placeholderStrategy || resolveSlotPlaceholderStrategy(slot, 'placeholder')
    const minTaskIndex = toInt(payload.minTaskIndex, 0)
    const bootstrapCount = Math.max(toInt(payload.bootstrapCount, 1), 1)
    const updates = []

    const createOne = (taskIndex) => {
      const placeholder = buildPlaceholderTask({
        slotIndex,
        taskIndex,
        trayKind,
        strategyName: placeholderStrategy,
      })
      updates.push(
        buildTrayUpdate({
          op: TRAY_OP.upsert,
          slotIndex,
          taskIndex,
          trayKind,
          trayState: TRAY_STATE.placeholder,
        }),
      )
      return placeholder
    }

    if (!Array.isArray(slot.tasks) || slot.tasks.length === 0) {
      const startIndex = getNextTrayTaskIndex(slot, trayKind, minTaskIndex)
      const placeholders = []
      for (let offset = 0; offset < bootstrapCount; offset += 1) {
        placeholders.push(createOne(startIndex + offset))
      }
      slot.tasks = placeholders
    } else {
      const nextIdx = getNextTrayTaskIndex(slot, trayKind, minTaskIndex)
      slot.tasks = [...slot.tasks, createOne(nextIdx)]
    }

    slot.tasks = sortTasksByTrayIndex(slot.tasks)
    void postTrayUpdates(planId, updates)
  }

  const removeTaskFromSlot = async (planId, slotIndex, taskIndex, options = {}) => {
    const plan = localPlans.value.find((p) => p.plan_id === planId)
    if (!plan) return

    const slot = plan.slots.find((s) => s.index === slotIndex)
    if (!slot || !slot.tasks?.[taskIndex]) return

    const target = slot.tasks[taskIndex]
    const meta = getTaskTrayMeta(target, {
      slotIndex,
      taskIndex,
      kind: resolveSlotDefaultTrayKind(slot),
    })

    if (target.isPlaceholder) {
      if (isTrayFilledTask(target)) return
      slot.tasks.splice(taskIndex, 1)
      slot._allowEmpty = slot.tasks.length === 0
      await postTrayUpdates(planId, [
        buildTrayUpdate({
          op: TRAY_OP.deprecate,
          slotIndex: meta.slotIndex,
          taskIndex: meta.taskIndex,
          trayKind: meta.kind,
        }),
      ])
      return
    }

    const previousTasks = Array.isArray(slot.tasks) ? [...slot.tasks] : []
    const placeholder = buildPlaceholderTask({
      slotIndex: meta.slotIndex,
      taskIndex: meta.taskIndex,
      trayKind: meta.kind,
    })
    slot.tasks.splice(taskIndex, 1, placeholder)
    slot._allowEmpty = false
    slot.tasks = sortTasksByTrayIndex(slot.tasks)

    try {
      const shouldDeleteRecord =
        options?.deleteRecord === true ||
        (options?.deleteRecord !== false && isDraftPlanRecord(plan))
      const childDeletes = shouldDeleteRecord && target?.task_id ? [{ task_id: target.task_id }] : []
      await postTrayUpdates(
        planId,
        [
          buildTrayUpdate({
            op: TRAY_OP.recycle,
            slotIndex: meta.slotIndex,
            taskIndex: meta.taskIndex,
            trayKind: meta.kind,
          }),
        ],
        childDeletes.length > 0 ? { child_deletes: childDeletes } : {},
        shouldDeleteRecord ? { rethrowOnError: true, removedTaskId: String(target.task_id || '') } : {},
      )
    } catch (error) {
      slot.tasks = previousTasks
      slot._allowEmpty = previousTasks.length === 0
      throw error
    }
  }

  const applyAffectedDraftPlans = (affectedDraftPlans = [], activeTasksMap = {}) => {
    if (!Array.isArray(affectedDraftPlans) || affectedDraftPlans.length <= 0) return
    affectedDraftPlans.forEach((remotePlan) => {
      if (!remotePlan || typeof remotePlan !== 'object') return
      applyRemotePlanSnapshot(
        {
          ...remotePlan,
          plan_id: remotePlan.task_id || remotePlan.plan_id,
          type: remotePlan.strategy_name || remotePlan.type,
        },
        { activeTasksMap },
      )
    })
  }

  const deleteDraftPlan = async (planId, { activeTasksMap = {} } = {}) => {
    const normalizedPlanId = String(planId || '').trim()
    if (!normalizedPlanId) return null
    const res = await api.delete(`/plans/${normalizedPlanId}`)
    applyAffectedDraftPlans(res?.data?.affected_draft_plans, activeTasksMap)
    removePlan(normalizedPlanId)
    return res?.data || null
  }

  const startOptimisticSlotTask = (planId, slotIndex, taskIndex, taskConfig = {}) => {
    const plan = localPlans.value.find((p) => p.plan_id === planId)
    if (!plan) return null
    const slot = plan.slots.find((s) => s.index === slotIndex)
    if (!slot) return null
    slot._allowEmpty = false

    const currentTask = slot.tasks?.[taskIndex]
    const fallbackMeta = getTaskTrayMeta(currentTask, {
      slotIndex,
      taskIndex: taskIndex ?? 0,
      kind: resolveSlotDefaultTrayKind(slot),
    })

    const taskMeta = {
      slotIndex: toInt(taskConfig?.[TRAY_FIELD.slotIndex], fallbackMeta.slotIndex),
      taskIndex: toInt(taskConfig?.[TRAY_FIELD.taskIndex], fallbackMeta.taskIndex),
      kind: taskConfig?.[TRAY_FIELD.kind] || fallbackMeta.kind,
    }
    const tempId =
      String(taskConfig?.task_id || '').trim() ||
      `temp_plan_task_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
    const cleanupKey = buildSlotTaskCleanupKey(
      planId,
      taskMeta.slotIndex,
      taskMeta.taskIndex,
      taskMeta.kind,
    )
    clearPendingOptimisticSlotTaskTimers(cleanupKey)

    const optimisticTask = buildOptimisticSlotTask({
      taskId: tempId,
      strategyName: taskConfig.strategy_name,
      status: taskConfig.status || 'LOADING',
      progress: taskConfig.progress || tGlobal('ui.board_strategy.progress.progress'),
      taskMeta,
      taskParams: taskConfig,
    })
    const targetIndex = resolveSlotTaskArrayIndex(slot, taskIndex, taskMeta)

    if (targetIndex >= 0) {
      slot.tasks[targetIndex] = optimisticTask
    } else {
      slot.tasks = [...(slot.tasks || []), optimisticTask]
    }
    slot.tasks = sortTasksByTrayIndex(slot.tasks)
    scheduleOptimisticSlotTaskExpiry({
      planId,
      slotIndex: taskMeta.slotIndex,
      taskIndex: taskMeta.taskIndex,
      trayKind: taskMeta.kind,
      taskUiKey: optimisticTask._ui_key,
      createdAt: getOptimisticSlotTaskCreatedAt(optimisticTask),
    })
    return optimisticTask
  }

  const finishOptimisticSlotTask = (planId, slotIndex, taskIndex, taskConfig = {}) => {
    const task = updateSlotTask(planId, slotIndex, taskIndex, taskConfig)
    const taskMeta = getTaskTrayMeta(task, {
      slotIndex,
      taskIndex,
      kind: taskConfig?.[TRAY_FIELD.kind] || '',
    })
    clearPendingOptimisticSlotTaskTimers(
      buildSlotTaskCleanupKey(planId, taskMeta.slotIndex, taskMeta.taskIndex, taskMeta.kind),
    )
    return task
  }

  const failOptimisticSlotTask = (planId, slotIndex, taskIndex, taskConfig = {}) => {
    const plan = localPlans.value.find((p) => p.plan_id === planId)
    if (!plan) return false
    const slot = plan.slots.find((s) => s.index === slotIndex)
    if (!slot) return false

    const fallbackMeta = {
      slotIndex: toInt(taskConfig?.[TRAY_FIELD.slotIndex], slotIndex),
      taskIndex: toInt(taskConfig?.[TRAY_FIELD.taskIndex], taskIndex ?? 0),
      kind: taskConfig?.[TRAY_FIELD.kind] || resolveSlotDefaultTrayKind(slot),
    }
    const targetIndex = resolveSlotTaskArrayIndex(slot, taskIndex, fallbackMeta)
    const targetTask = targetIndex >= 0 ? slot.tasks?.[targetIndex] : null
    if (!targetTask || targetTask.isPlaceholder || !targetTask._is_optimistic_slot_task) return false

    targetTask._is_optimistic_slot_task_failing = true
    const taskMeta = getTaskTrayMeta(targetTask, {
      slotIndex,
      taskIndex,
      kind: taskConfig?.[TRAY_FIELD.kind] || resolveSlotDefaultTrayKind(slot),
    })
    const cleanupKey = buildSlotTaskCleanupKey(
      planId,
      taskMeta.slotIndex,
      taskMeta.taskIndex,
      taskMeta.kind,
    )
    clearPendingOptimisticSlotTaskTimers(cleanupKey)

    const timer = setTimeout(() => {
      const latestPlan = localPlans.value.find((p) => p.plan_id === planId)
      const latestSlot = latestPlan?.slots?.find((s) => s.index === slotIndex)
      if (!latestSlot) {
        pendingOptimisticSlotTaskCleanupTimers.delete(cleanupKey)
        return
      }
      const latestTaskIndex = (latestSlot.tasks || []).findIndex(
        (task) =>
          task &&
          task._is_optimistic_slot_task &&
          task._ui_key === targetTask._ui_key,
      )
      if (latestTaskIndex >= 0) {
        latestSlot.tasks.splice(latestTaskIndex, 1)
        latestSlot.tasks = sortTasksByTrayIndex(latestSlot.tasks || [])
        latestSlot._allowEmpty = latestSlot.tasks.length === 0
      }
      pendingOptimisticSlotTaskCleanupTimers.delete(cleanupKey)
    }, OPTIMISTIC_SLOT_TASK_FADE_REMOVE_MS)

    pendingOptimisticSlotTaskCleanupTimers.set(cleanupKey, timer)
    return true
  }

  const updateSlotTask = (planId, slotIndex, taskIndex, taskConfig) => {
    try {
      const plan = localPlans.value.find((p) => p.plan_id === planId)
      if (!plan) return null
      const slot = plan.slots.find((s) => s.index === slotIndex)
      if (!slot) return null
      slot._allowEmpty = false

      const currentTask = slot.tasks?.[taskIndex]
      const fallbackMeta = getTaskTrayMeta(currentTask, {
        slotIndex,
        taskIndex: taskIndex ?? 0,
        kind: resolveSlotDefaultTrayKind(slot),
      })

      const taskMeta = {
        slotIndex: toInt(taskConfig?.[TRAY_FIELD.slotIndex], fallbackMeta.slotIndex),
        taskIndex: toInt(taskConfig?.[TRAY_FIELD.taskIndex], fallbackMeta.taskIndex),
        kind: taskConfig?.[TRAY_FIELD.kind] || fallbackMeta.kind,
      }
      const newTask = {
        task_id:
          taskConfig.task_id ||
          (currentTask && !currentTask.isPlaceholder ? currentTask.task_id : '') ||
          createDraftTaskId('configured'),
        _ui_key:
          String(taskConfig?._ui_key || '').trim() ||
          String(currentTask?._ui_key || '').trim() ||
          taskConfig.task_id ||
          (currentTask && !currentTask.isPlaceholder ? currentTask.task_id : '') ||
          createDraftTaskId('configured_ui'),
        strategy_name: taskConfig.strategy_name,
        status: taskConfig.status || 'WAITING_DISPATCH',
        progress: taskConfig.progress || tGlobal('plan.use_plan_store.progress.configuration_saved'),
        isPlaceholder: false,
        params: {
          ...taskConfig,
          [TRAY_FIELD.slotIndex]: taskMeta.slotIndex,
          [TRAY_FIELD.taskIndex]: taskMeta.taskIndex,
          [TRAY_FIELD.kind]: taskMeta.kind,
        },
      }

      const targetIndex = resolveSlotTaskArrayIndex(slot, taskIndex, taskMeta)
      if (targetIndex >= 0) {
        slot.tasks[targetIndex] = newTask
      } else {
        slot.tasks = [...(slot.tasks || []), newTask]
      }
      slot.tasks = sortTasksByTrayIndex(slot.tasks)

      void postTrayUpdates(
        planId,
        [
          buildTrayUpdate({
            op: TRAY_OP.upsert,
            slotIndex: taskMeta.slotIndex,
            taskIndex: taskMeta.taskIndex,
            trayKind: taskMeta.kind,
            trayState: TRAY_STATE.active,
            taskId: newTask.task_id,
            taskStatus: newTask.status,
          }),
        ],
      )
      return newTask
    } catch (e) {
      console.error('update slot task failed:', e)
      return null
    }
  }

  const syncLocalPlansWithBackend = (activeTasksMap, options = {}) => {
    const snapshotMode =
      options?.snapshotMode === PLAN_SYNC_SNAPSHOT_MODE.activeOnly
        ? PLAN_SYNC_SNAPSHOT_MODE.activeOnly
        : PLAN_SYNC_SNAPSHOT_MODE.full
    const isFullSnapshot = snapshotMode === PLAN_SYNC_SNAPSHOT_MODE.full
    const pruneMissingTerminalHistory = Boolean(options?.pruneMissingTerminalHistory)
    const deletedTaskIds = new Set(
      Array.isArray(options?.deletedTaskIds) ? options.deletedTaskIds.map((id) => String(id || '').trim()) : [],
    )

    const initialCount = localPlans.value.length
    const nextPlans = []
    const remoteSnapshotQueue = []

    localPlans.value.forEach((plan) => {
      if (deletedTaskIds.has(String(plan.plan_id || '').trim())) {
        pendingTrayOpsByPlan.delete(plan.plan_id)
        return
      }
      const remoteTask = activeTasksMap[plan.plan_id]

      if (plan._is_optimistic_plan) {
        const createdAt = Number(plan._optimistic_created_at || 0)
        if (createdAt > 0 && Date.now() - createdAt < OPTIMISTIC_PLAN_TTL_MS) {
          nextPlans.push(plan)
          return
        }
        pendingTrayOpsByPlan.delete(plan.plan_id)
        return
      }

      if (remoteTask?.status) {
        remoteSnapshotQueue.push({
          ...remoteTask,
          plan_id: plan.plan_id,
          type: remoteTask.strategy_name || plan.type,
        })
        nextPlans.push(plan)
        return
      }

      ensurePlanTaskMeta(plan)
      if (!isFullSnapshot) {
        nextPlans.push(plan)
        return
      }
      if (pruneMissingTerminalHistory && isTerminalPlanStatus(plan.status)) {
        pendingTrayOpsByPlan.delete(plan.plan_id)
        return
      }
      if (isTerminalPlanStatus(plan.status)) {
        pendingTrayOpsByPlan.delete(plan.plan_id)
        nextPlans.push(plan)
        return
      }
      if (plan._local_start_time && Date.now() - plan._local_start_time < 5000) {
        nextPlans.push(plan)
        return
      }
      pendingTrayOpsByPlan.delete(plan.plan_id)
    })

    localPlans.value = nextPlans

    remoteSnapshotQueue.forEach((snapshot) => {
      applyRemotePlanSnapshot(snapshot, { activeTasksMap, deletedTaskIds })
    })

    if (localPlans.value.length !== initialCount) {
      console.log('[sync] cleaned missing plans from local store')
    }

    const localPlanIds = new Set(localPlans.value.map((p) => p.plan_id))
    let addedCount = 0

    for (const [taskId, task] of Object.entries(activeTasksMap)) {
      const strategyName = task.strategy_name || ''
      if (!strategyName.startsWith('plan_')) continue
      if (localPlanIds.has(taskId)) continue

      const taskStatus = String(task.status || '').trim().toUpperCase()
      if (!isFullSnapshot && !PLAN_ACTIVE_SYNC_STATUSES.has(taskStatus)) continue

      const restoredPlan = {
        plan_id: taskId,
        type: strategyName,
        status: task.status,
        params: { ...task.params },
        slots: [],
        _restored_from_backend: true,
        _restore_time: Date.now(),
      }
      applyRemotePlanSnapshot({ ...task, ...restoredPlan }, { activeTasksMap, deletedTaskIds })
      addedCount++
    }

    if (addedCount > 0) {
      console.log(
        `[sync] restored ${addedCount} ${isFullSnapshot ? 'plans' : 'running plans'} from backend`,
      )
    }
  }

  const removeSlotFromPlan = (planId, payload) => {
    const targetIndex =
      typeof payload === 'object' ? Number.parseInt(payload?.slotIndex, 10) : Number.parseInt(payload, 10)
    if (!Number.isFinite(targetIndex) || targetIndex < 0) return

    const plan = localPlans.value.find((p) => p.plan_id === planId)
    if (!plan) return

    const slotIdx = plan.slots.findIndex((s) => s.index === targetIndex)
    if (slotIdx === -1) return

    const removeLocalSlot = () => {
      plan.slots.splice(slotIdx, 1)
    }

    return api
      .delete(`/plans/${planId}/slots/${targetIndex}`)
      .then(() => {
        removeLocalSlot()
      })
      .catch((e) => {
        const detail = e?.response?.data?.detail || e?.message || '--'
        alert(tGlobal('plan.use_plan_store.dialog.slot_delete_failed_param0', { p0: detail }))
      })
  }

  const updateSlotTitle = (planId, slotIndex, title) => {
    const plan = localPlans.value.find((p) => p.plan_id === planId)
    if (!plan) return
    const slot = plan.slots.find((s) => s.index === slotIndex)
    if (slot) slot.title = title
  }

  const syncPlanTraysToBackend = (planId, planOverride = null) => {
    const plan = planOverride || localPlans.value.find((p) => p.plan_id === planId)
    if (!plan) return Promise.resolve()
    const updates = collectTrayUpsertsFromPlan(plan)
    return postTrayUpdates(planId, updates)
  }

  const syncDraftPlanSlotsToBackend = async (planId, planOverride = null) => {
    const normalizedPlanId = String(planId || '').trim()
    if (!normalizedPlanId) return null
    const plan = planOverride || localPlans.value.find((p) => p.plan_id === normalizedPlanId)
    if (!plan) return null
    if (!isDraftPlanRecord(plan)) return null

    const res = await api.patch(`/plans/${normalizedPlanId}/params`, {
      slots: buildDraftPlanSlotPayloads(plan),
    })
    const remotePlan = res?.data?.plan
    if (remotePlan) {
      applyRemotePlanSnapshot(
        {
          ...remotePlan,
          plan_id: res?.data?.plan_id || remotePlan.task_id || remotePlan.plan_id,
        },
        { activeTasksMap: {} },
      )
    }
    return (
      localPlans.value.find((item) => String(item?.plan_id || '').trim() === normalizedPlanId) || plan
    )
  }

  const createDraftPlan = async ({ plan, clientCreateKey }) => {
    const payloadPlan = plan && typeof plan === 'object' ? plan : null
    if (!payloadPlan) throw new Error('missing draft plan payload')
    const res = await api.post('/plans/draft', {
      type: payloadPlan.type,
      params: payloadPlan.params || {},
      slots: payloadPlan.slots || [],
      clientCreateKey,
    })
    const remotePlan = res?.data?.plan
    if (!remotePlan) throw new Error('draft plan response missing plan')
    return applyRemotePlanSnapshot(
      {
        ...remotePlan,
        plan_id: res?.data?.plan_id || remotePlan.task_id || remotePlan.plan_id,
        client_create_key: res?.data?.client_create_key || clientCreateKey,
      },
      { activeTasksMap: {} },
    )
  }

  const saveDraftChildConfig = async ({ planId, slotIndex, taskPayload }) => {
    const plan = localPlans.value.find((item) => String(item?.plan_id || '').trim() === String(planId || '').trim())
    if (!plan) throw new Error('plan not found')
    const res = await api.patch(`/plans/${planId}/params`, {
      child_updates: [
        {
          slot_index: slotIndex,
          task_id: taskPayload?.task_id || '',
          params: taskPayload,
        },
      ],
    })
    const remotePlan = res?.data?.plan
    if (remotePlan) {
      applyRemotePlanSnapshot(
        {
          ...remotePlan,
          plan_id: res?.data?.plan_id || remotePlan.task_id || remotePlan.plan_id,
        },
        { activeTasksMap: {} },
      )
    }
    const assignment = Array.isArray(res?.data?.child_assignments) ? res.data.child_assignments[0] : null
    return {
      taskId: assignment?.task_id || '',
      assignment,
      dispatch: assignment?.dispatch || null,
      plan: localPlans.value.find((item) => String(item?.plan_id || '').trim() === String(planId || '').trim()) || plan,
    }
  }

  const saveDraftChildConfigs = async ({ planId, items }) => {
    const normalizedItems = Array.isArray(items) ? items.filter((item) => item && typeof item === 'object') : []
    if (normalizedItems.length <= 0) return { childAssignments: [], plan: null }
    const res = await api.patch(`/plans/${planId}/params`, {
      child_updates: normalizedItems.map((item) => ({
        slot_index: item.slotIndex,
        task_id: item.taskPayload?.task_id || '',
        params: item.taskPayload,
      })),
    })
    const remotePlan = res?.data?.plan
    if (remotePlan) {
      applyRemotePlanSnapshot(
        {
          ...remotePlan,
          plan_id: res?.data?.plan_id || remotePlan.task_id || remotePlan.plan_id,
        },
        { activeTasksMap: {} },
      )
    }
    return {
      childAssignments: Array.isArray(res?.data?.child_assignments) ? res.data.child_assignments : [],
      plan:
        localPlans.value.find((item) => String(item?.plan_id || '').trim() === String(planId || '').trim()) ||
        null,
    }
  }

  const createTerminalCloseTranscriptionDraft = async ({ planId, executionMode }) => {
    const normalizedPlanId = String(planId || '').trim()
    if (!normalizedPlanId) throw new Error('missing source plan id')
    const mode = executionMode === 'MARKET' ? 'MARKET' : 'CHASE'
    const res = await requestTerminalCloseTranscription(normalizedPlanId, mode)
    const remotePlan = res?.data?.plan
    if (!remotePlan) throw new Error('terminal close transcription response missing plan')
    return applyRemotePlanSnapshot(
      {
        ...remotePlan,
        plan_id: res?.data?.plan_id || remotePlan.task_id || remotePlan.plan_id,
      },
      { activeTasksMap: {} },
    )
  }

  return {
    localPlans,
    addPlan,
    insertOptimisticDraftPlan,
    markOptimisticPlanPendingAction,
    markOptimisticSlotTaskPendingCancel,
    applyRemotePlanSnapshot,
    createDraftPlan,
    createTerminalCloseTranscriptionDraft,
    saveDraftChildConfig,
    saveDraftChildConfigs,
    startOptimisticSlotTask,
    finishOptimisticSlotTask,
    failOptimisticSlotTask,
    deleteDraftPlan,
    applyAffectedDraftPlans,
    addSlotToPlan,
    removePlan,
    migratePlanReferenceId,
    updateSlotLock,
    updateSlotTask,
    addTaskToSlot,
    removeTaskFromSlot,
    syncLocalPlansWithBackend,
    removeSlotFromPlan,
    updateSlotTitle,
    syncPlanTraysToBackend,
    syncDraftPlanSlotsToBackend,
  }
}
