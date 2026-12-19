import { dispatchPlanCardHighlight } from '@/utils/planCardHighlight'
import { hasBTDSkipActivationConfig } from '@/components/strategies/BTD/BTDTracking'
import { dispatchTaskCardHighlight } from '@/utils/taskCardHighlight'
import { dispatchPlanSlotHighlight } from '@/composables/plan/usePlanSlotHighlight'
import { isFormalPlanId, isFormalTaskId } from '@/utils/recordId'
import { TRAY_FIELD, TRAY_KIND } from '@/composables/plan/usePlanStore'

export const CONTROL_PROCESS_TYPE = Object.freeze({
  GENERAL_STOP: 'GENERAL_STOP',
  GENERAL_START_PLAN: 'GENERAL_START_PLAN',
  GENERAL_DISPATCH_PLAN_SLOTS: 'GENERAL_DISPATCH_PLAN_SLOTS',
  GENERAL_SKIP_BUILTIN_ACTIVATION: 'GENERAL_SKIP_BUILTIN_ACTIVATION',
  HANDOFF_SKIP_EXTERNAL_ACTIVATION: 'HANDOFF_SKIP_EXTERNAL_ACTIVATION',
  TWAP_FORCE_FILL_REMAINING: 'TWAP_FORCE_FILL_REMAINING',
  CFSWING_FULL_CHASE: 'CFSWING_FULL_CHASE',
  CFSWING_FULL_MARKET: 'CFSWING_FULL_MARKET',
  CPM_UNCONDITIONAL_TRIGGER: 'CPM_UNCONDITIONAL_TRIGGER',
  GC_FINALIZE: 'GC_FINALIZE',
})

const TERMINAL_STATUS_SET = new Set(['COMPLETED', 'PARTIAL', 'CANCELLED', 'FAILED'])
const CF_PLAN_STRATEGY_SET = new Set(['plan_both_cfswing01', 'plan_both_cfswing02'])
const CF_ENTRY_TRAY_KIND_SET = new Set([TRAY_KIND.CF01_ENTRY, TRAY_KIND.CF02_ENTRY])
const CPM_PLAN_STRATEGY = 'plan_both_cpm'
const GC_PLAN_STRATEGY = 'plan_both_gc'
const EXTERNAL_ACTIVATION_PLAN_STRATEGY_SET = new Set(['plan_both_handoff', 'plan_both_gc'])
const TWAP_TASK_STRATEGY_SET = new Set(['twap', 'twbp'])
const TWAP_FORCE_FILL_REMAINING_STATUS_SET = new Set(['RUNNING', 'WAITING', 'WAITING_DISPATCH'])
const SKIP_BUILTIN_ACTIVATION_EXCLUDED_STRATEGY_SET = new Set([
  'cond',
  'break_even',
  'signal',
  'manual_entry',
  'manual_exit',
  'controlprocess',
])
const RUNNING_STATUS = 'RUNNING'
const SCOPE_PRIORITY = Object.freeze({
  TASK: 0,
  PLAN: 1,
  SUB_TASK: 2,
})
const TEXT_COLLATOR = new Intl.Collator('zh-CN', {
  numeric: true,
  sensitivity: 'base',
})

const readAliasMap = (storageKey) => {
  try {
    const rawValue = localStorage.getItem(storageKey)
    if (!rawValue) return {}
    const parsed = JSON.parse(rawValue)
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

const normalizeStrategyName = (value) =>
  String(value || '')
    .trim()
    .toLowerCase()

const normalizeStatus = (value) =>
  String(value || '')
    .trim()
    .toUpperCase()

const isPredictionMarketTask = (task) => {
  const params = task?.params || {}
  const marketType = String(params.marketType || params.market_type || task?.marketType || task?.market_type || '')
    .trim()
    .toUpperCase()
  return marketType === 'PM' || marketType === 'PREDICTION_MARKET'
}

const isNonTerminalStatus = (value) => {
  const normalizedStatus = normalizeStatus(value)
  return !!normalizedStatus && !TERMINAL_STATUS_SET.has(normalizedStatus)
}

const parseNumber = (value) => {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : NaN
}

const getTaskFilledQty = (task) => {
  if (!task || typeof task !== 'object') return 0
  const stats = task.realtime_stats || {}
  const candidates = [
    stats.real_filled,
    stats.filled_qty,
    stats.filled,
    stats.last_filled_qty,
    stats.executed_qty,
    task.params?.filled_qty,
    task.params?.filled,
    task.filled_qty,
    task.filled,
  ]
  for (const candidate of candidates) {
    const qty = parseNumber(candidate)
    if (Number.isFinite(qty) && qty > 0) return qty
  }
  return 0
}

const getSlotEntryTask = (slot) => {
  const tasks = slot?.tasks || []
  const explicitEntry = tasks.find((task) => task?.params?.is_entry_order && !task?.isPlaceholder)
  if (explicitEntry) return explicitEntry

  const fallback = tasks
    .filter((task) => !task?.isPlaceholder && !task?.params?._is_automated)
    .sort((left, right) => {
      const leftIndex = Number.parseInt(left?.params?._ti ?? 999999, 10)
      const rightIndex = Number.parseInt(right?.params?._ti ?? 999999, 10)
      return leftIndex - rightIndex
    })
  return fallback[0] || null
}

const getSlotEntryQty = (slot) => {
  const entryQtyFromState = parseNumber(slot?.realtime_state?.entry_filled)
  const entryQtyFromTask = getTaskFilledQty(getSlotEntryTask(slot))
  return Math.max(
    0,
    Number.isFinite(entryQtyFromState) ? entryQtyFromState : 0,
    Number.isFinite(entryQtyFromTask) ? entryQtyFromTask : 0,
  )
}

const getSlotRemainingQty = (slot, entryQty) => {
  const realtimeState = slot?.realtime_state || {}
  const netQtyFromState = parseNumber(realtimeState.net_qty)
  if (Number.isFinite(netQtyFromState)) return Math.max(0, netQtyFromState)

  const closeQtyFromState = parseNumber(realtimeState.close_filled)
  if (Number.isFinite(closeQtyFromState)) {
    return Math.max(0, entryQty - Math.max(0, closeQtyFromState))
  }

  const entryTaskId = String(getSlotEntryTask(slot)?.task_id || '').trim()
  let closedQtyFromTasks = 0
  ;(slot?.tasks || []).forEach((task) => {
    if (!task || task.isPlaceholder) return
    if (String(task?.task_id || '').trim() === entryTaskId) return
    if (task?.params?.is_entry_order) return
    if (String(task?.status || '').toUpperCase() !== 'COMPLETED') return
    closedQtyFromTasks += getTaskFilledQty(task)
  })

  return Math.max(0, entryQty - Math.max(0, closedQtyFromTasks))
}

const isSlotFullyClosed = (slot) => {
  const entryQty = getSlotEntryQty(slot)
  if (!(entryQty > 0)) return false
  return Math.abs(getSlotRemainingQty(slot, entryQty)) <= 1e-8
}

const isPlanTarget = (task) => normalizeStrategyName(task?.strategy_name).startsWith('plan_')
const isOptimisticPlanRecord = (task) => !!task?._is_optimistic_plan
const normalizeInt = (value) => {
  const parsed = Number.parseInt(value, 10)
  return Number.isFinite(parsed) ? parsed : null
}

const getTaskTrayKind = (task) =>
  String(task?.params?.[TRAY_FIELD.kind] || task?.params?._tk || task?._tk || '')
    .trim()
    .toLowerCase()

const getTaskSlotIndex = (task) =>
  normalizeInt(task?.params?.[TRAY_FIELD.slotIndex] ?? task?.params?._si ?? task?._si)

const getTaskParentPlanId = (task) =>
  String(task?.parent_plan_id || task?.parentPlanId || task?.parent_id || '').trim()

const getTaskParentPlanType = (task) =>
  normalizeStrategyName(task?.parent_plan_type || task?.parentPlanType || '')

const isCfEntryTrayTask = (task) => {
  const trayKind = getTaskTrayKind(task)
  const parentPlanId = getTaskParentPlanId(task)
  const parentPlanType = getTaskParentPlanType(task)
  const slotIndex = getTaskSlotIndex(task)

  return (
    CF_ENTRY_TRAY_KIND_SET.has(trayKind) &&
    !!parentPlanId &&
    CF_PLAN_STRATEGY_SET.has(parentPlanType) &&
    slotIndex !== null &&
    slotIndex >= 0
  )
}

const getParentPlanStatus = (task, tasksMap) => {
  const parentPlanId = getTaskParentPlanId(task)
  if (!parentPlanId) return ''
  return normalizeStatus(
    tasksMap?.[parentPlanId]?.status || task?.parent_plan_status || task?.parentPlanStatus || '',
  )
}

const resolveTargetScope = (task) => {
  if (task?.scope) {
    const normalizedScope = String(task.scope || '')
      .trim()
      .toUpperCase()
    if (normalizedScope === 'PLAN') return 'PLAN'
    if (normalizedScope === 'SUB_TASK') return 'SUB_TASK'
    if (normalizedScope === 'TASK') return 'TASK'
    if (normalizedScope === 'SLOT') return 'SLOT'
  }

  if (isPlanTarget(task)) return 'PLAN'
  return task?.parent_id ? 'SUB_TASK' : 'TASK'
}

const resolveTargetAlias = (task, aliasMaps) => {
  const taskId = String(task?.task_id || task?.id || '').trim()
  if (!taskId) return ''
  if (isPlanTarget(task)) return String(aliasMaps?.planAliases?.[taskId] || '').trim()
  return String(aliasMaps?.taskAliases?.[taskId] || '').trim()
}

const buildTargetOption = (task, aliasMaps) => {
  const id = String(task?.task_id || task?.id || '').trim()
  if (!id) return null

  const alias = resolveTargetAlias(task, aliasMaps)
  const scope = resolveTargetScope(task)
  const strategyName = normalizeStrategyName(task?.strategy_name)

  return {
    id,
    alias,
    displayName: alias || id,
    displayId: id,
    scope,
    strategyName,
    status: normalizeStatus(task?.status),
    targetActionType: isCfEntryTrayTask(task) ? 'CF_SLOT_MASS_CLOSE' : 'DIRECT',
    targetPlanId: getTaskParentPlanId(task),
    targetPlanType: getTaskParentPlanType(task),
    targetSlotIndex: getTaskSlotIndex(task),
  }
}

const hasPositiveNumberField = (params, camelKey, snakeKey = camelKey) => {
  if (!params || typeof params !== 'object') return false
  const rawValue = params[camelKey] ?? params[snakeKey]
  const parsed = Number(rawValue)
  return Number.isFinite(parsed) && parsed > 0
}

const hasRsiActivationField = (params) => {
  if (!params || typeof params !== 'object') return false
  const rsiMode = String(params.rsiMode ?? params.rsi_mode ?? 'NONE')
    .trim()
    .toUpperCase()
  if (!['<=', '>='].includes(rsiMode)) return false
  return hasPositiveNumberField(params, 'rsiThreshold', 'rsi_threshold')
}

const hasSkipBuiltinActivationConfig = (task) => {
  const strategyName = normalizeStrategyName(task?.strategy_name)
  const params = task?.params || {}
  const isPredictionMarket = isPredictionMarketTask(task)

  if (strategyName === 'btd') return hasBTDSkipActivationConfig(params)
  if (strategyName === 'twap' || strategyName === 'twbp') {
    return (
      hasPositiveNumberField(params, 'triggerPrice', 'trigger_price') ||
      hasPositiveNumberField(params, 'delayHours', 'delay_hours')
    )
  }
  if (strategyName === 'alert') {
    const alertMode = String(params.alertMode ?? params.alert_mode ?? '')
      .trim()
      .toUpperCase()
    return alertMode === 'TIMER' && hasPositiveNumberField(params, 'delayHours', 'delay_hours')
  }
  if (strategyName === 'trail') {
    if (isPredictionMarket) return hasPositiveNumberField(params, 'activationPrice', 'activation_price')
    return hasRsiActivationField(params)
  }
  if (strategyName === 'break_even' && isPredictionMarket) {
    return (
      hasPositiveNumberField(params, 'triggerPrice', 'trigger_price') ||
      hasPositiveNumberField(params, 'triggerRoi', 'trigger_roi')
    )
  }
  if (
    strategyName === 'chase' ||
    strategyName === 'flip' ||
    strategyName === 'wick' ||
    strategyName === 'strangle' ||
    strategyName === 'limit_in_exchange'
    || strategyName === 'ladder'
  ) {
    return hasPositiveNumberField(params, 'triggerPrice', 'trigger_price')
  }
  if (strategyName === 'plan_both_scaled') {
    return hasPositiveNumberField(params, 'triggerPrice', 'trigger_price')
  }
  if (strategyName === 'plan_both_grid01' || strategyName === 'plan_both_grid02') {
    return (
      hasPositiveNumberField(params, 'triggerPrice', 'trigger_price') ||
      hasRsiActivationField(params)
    )
  }
  if (strategyName === 'plan_both_handoff') {
    const handoffType = String(params.handoffType ?? params.handoff_type ?? '')
      .trim()
      .toUpperCase()
    return handoffType === 'BRACKET' && hasPositiveNumberField(params, 'triggerPrice', 'trigger_price')
  }
  return false
}

const shouldIncludeTargetForType = (task, controlType, tasksMap) => {
  const strategyName = normalizeStrategyName(task?.strategy_name)
  const isPredictionMarket = isPredictionMarketTask(task)
  if (!strategyName) return false
  if (isOptimisticPlanRecord(task)) return false

  if (
    (controlType === CONTROL_PROCESS_TYPE.CFSWING_FULL_CHASE ||
      controlType === CONTROL_PROCESS_TYPE.CFSWING_FULL_MARKET) &&
    isCfEntryTrayTask(task)
  ) {
    return isNonTerminalStatus(getParentPlanStatus(task, tasksMap)) && task?.slot_is_fully_closed !== true
  }

  const status = normalizeStatus(task?.status)
  if (!isNonTerminalStatus(status)) return false

  if (controlType === CONTROL_PROCESS_TYPE.GENERAL_STOP) return true
  if (controlType === CONTROL_PROCESS_TYPE.GENERAL_START_PLAN) {
    return isPlanTarget(task)
  }
  if (controlType === CONTROL_PROCESS_TYPE.GENERAL_SKIP_BUILTIN_ACTIVATION) {
    if (isPlanTarget(task)) {
      if (strategyName === 'plan_both_scaled') return hasSkipBuiltinActivationConfig(task)
      if (strategyName === 'plan_both_grid01' || strategyName === 'plan_both_grid02') {
        return hasSkipBuiltinActivationConfig(task)
      }
      if (strategyName === 'plan_both_handoff') {
        return hasSkipBuiltinActivationConfig(task)
      }
      return false
    }
    return (
      (isPredictionMarket || !SKIP_BUILTIN_ACTIVATION_EXCLUDED_STRATEGY_SET.has(strategyName)) &&
      hasSkipBuiltinActivationConfig(task)
    )
  }
  if (controlType === CONTROL_PROCESS_TYPE.HANDOFF_SKIP_EXTERNAL_ACTIVATION) {
    return isPlanTarget(task) && EXTERNAL_ACTIVATION_PLAN_STRATEGY_SET.has(strategyName)
  }
  if (controlType === CONTROL_PROCESS_TYPE.TWAP_FORCE_FILL_REMAINING) {
    return TWAP_TASK_STRATEGY_SET.has(strategyName) && TWAP_FORCE_FILL_REMAINING_STATUS_SET.has(status)
  }
  if (
    controlType === CONTROL_PROCESS_TYPE.CFSWING_FULL_CHASE ||
    controlType === CONTROL_PROCESS_TYPE.CFSWING_FULL_MARKET
  ) {
    return CF_PLAN_STRATEGY_SET.has(strategyName)
  }
  if (controlType === CONTROL_PROCESS_TYPE.CPM_UNCONDITIONAL_TRIGGER) {
    return strategyName === CPM_PLAN_STRATEGY
  }
  if (controlType === CONTROL_PROCESS_TYPE.GC_FINALIZE) {
    return strategyName === GC_PLAN_STRATEGY
  }
  return false
}

const normalizeStoredTarget = (rawTarget) => {
  if (!rawTarget || typeof rawTarget !== 'object') return null
  const id = String(rawTarget.id || rawTarget.task_id || rawTarget.value || '').trim()
  if (!id) return null

  const strategyName = normalizeStrategyName(rawTarget.strategyName || rawTarget.strategy_name)
  const alias = String(rawTarget.alias || '').trim()
  const scope = resolveTargetScope({
    ...rawTarget,
    task_id: id,
    strategy_name: strategyName,
  })

  return {
    id,
    alias,
    displayName: String(rawTarget.displayName || alias || id).trim() || id,
    displayId: String(rawTarget.displayId || id).trim() || id,
    scope,
    strategyName,
    status: normalizeStatus(rawTarget.status),
    targetActionType: String(rawTarget.targetActionType || 'DIRECT').trim().toUpperCase(),
    targetPlanId: String(rawTarget.targetPlanId || rawTarget.parent_plan_id || '').trim(),
    targetPlanType: normalizeStrategyName(rawTarget.targetPlanType || rawTarget.parent_plan_type),
    targetSlotIndex: normalizeInt(rawTarget.targetSlotIndex ?? rawTarget.slot_index),
    targetPlanAlias: String(rawTarget.targetPlanAlias || '').trim(),
  }
}

export const readControlProcessAliasMaps = () => ({
  taskAliases: readAliasMap('task_aliases'),
  planAliases: readAliasMap('plan_aliases'),
})

export const normalizeControlProcessType = (value) => {
  const normalizedValue = String(value || '')
    .trim()
    .toUpperCase()
  if (CONTROL_PROCESS_TYPE[normalizedValue]) {
    return CONTROL_PROCESS_TYPE[normalizedValue]
  }
  const knownValues = Object.values(CONTROL_PROCESS_TYPE)
  return knownValues.includes(normalizedValue)
    ? normalizedValue
    : CONTROL_PROCESS_TYPE.GENERAL_STOP
}

export const buildControlProcessTargetOptions = (
  tasksMap,
  controlType,
  { aliasMaps = {}, excludeIds = [], sourceSlot = null } = {},
) => {
  const excludedIdSet = new Set(
    (Array.isArray(excludeIds) ? excludeIds : [])
      .map((item) => String(item || '').trim())
      .filter(Boolean),
  )

  const result = []

  if (controlType === CONTROL_PROCESS_TYPE.GENERAL_DISPATCH_PLAN_SLOTS) {
    Object.values(tasksMap || {}).filter((task) =>
      !isOptimisticPlanRecord(task) && !excludedIdSet.has(task.task_id) &&
      isNonTerminalStatus(task.status) && task.params?.autoDispatch === false &&
      (CF_PLAN_STRATEGY_SET.has(normalizeStrategyName(task.strategy_name)) ||
        normalizeStrategyName(task.strategy_name) === GC_PLAN_STRATEGY),
    ).sort((a, b) => TEXT_COLLATOR.compare(a.task_id, b.task_id)).forEach((plan) => {
      const planAlias = resolveTargetAlias(plan, aliasMaps)
      result.push({
        id: plan.task_id, displayId: plan.task_id, alias: planAlias,
        label: planAlias || plan.task_id, scope: 'PLAN', isGroup: true,
        strategyName: normalizeStrategyName(plan.strategy_name),
      })
      ;(plan.controlSlots || []).forEach((slot) => {
        if (isControlProcessOwnSlotTarget({ targetPlanId: plan.task_id, targetSlotIndex: slot.index }, sourceSlot)) return
        result.push({
          id: `${plan.task_id}:slot:${slot.index}`,
          displayId: `#${slot.index}`, alias: String(slot.title || '').trim(),
          displayName: `${planAlias || plan.task_id} #${slot.index}`,
          scope: 'SLOT', parentGroupId: plan.task_id,
          strategyName: normalizeStrategyName(plan.strategy_name), status: plan.status,
          targetActionType: 'PLAN_SLOT_DISPATCH', targetPlanId: plan.task_id,
          targetPlanType: normalizeStrategyName(plan.strategy_name),
          targetSlotIndex: slot.index, targetPlanAlias: planAlias,
        })
      })
    })
    return result
  }

  Object.values(tasksMap || {}).forEach((task) => {
    const nextOption = buildTargetOption(task, aliasMaps)
    if (!nextOption) return
    if (excludedIdSet.has(nextOption.id)) return
    if (!shouldIncludeTargetForType(task, controlType, tasksMap)) return
    result.push(nextOption)
  })

  result.sort((left, right) => {
    const scopeDiff =
      (SCOPE_PRIORITY[left.scope] ?? Number.MAX_SAFE_INTEGER) -
      (SCOPE_PRIORITY[right.scope] ?? Number.MAX_SAFE_INTEGER)
    if (scopeDiff !== 0) return scopeDiff

    const nameDiff = TEXT_COLLATOR.compare(left.displayName, right.displayName)
    if (nameDiff !== 0) return nameDiff
    return TEXT_COLLATOR.compare(left.displayId, right.displayId)
  })

  return result
}

export const buildControlProcessSourceTaskMap = (globalTasks, localPlans) => {
  const result = {}
  const localPlanIdSet = new Set()
  const localPlanChildTaskIdSet = new Set()

  ;(Array.isArray(localPlans) ? localPlans : []).forEach((plan) => {
    const planId = String(plan?.plan_id || '').trim()
    if (plan?._is_optimistic_plan) return
    if (isFormalPlanId(planId)) {
      localPlanIdSet.add(planId)
      result[planId] = {
        task_id: planId,
        strategy_name: plan?.type,
        status: plan?.status,
        params: plan?.params || {},
        controlSlots: plan?.slots || [],
        _is_optimistic_plan: !!plan?._is_optimistic_plan,
      }
    }

    ;(plan?.slots || []).forEach((slot) => {
      ;(slot?.tasks || []).forEach((task) => {
        if (!task || task.isPlaceholder) return
        const taskId = String(task?.task_id || '').trim()
        if (!isFormalTaskId(taskId)) return
        localPlanChildTaskIdSet.add(taskId)

        result[taskId] = {
          task_id: taskId,
          strategy_name: task?.strategy_name || task?.params?.strategy_name,
          status: task?.status,
          parent_id: planId || task?.parent_id || '',
          parent_plan_id: planId || task?.parent_id || '',
          parent_plan_type: plan?.type || '',
          parent_plan_status: plan?.status || '',
          slot_is_fully_closed: isSlotFullyClosed(slot),
          _si: task?.params?.[TRAY_FIELD.slotIndex] ?? task?.params?._si ?? slot?.index,
          _tk: task?.params?.[TRAY_FIELD.kind] ?? task?.params?._tk ?? '',
          params: task?.params || {},
        }
      })
    })
  })

  Object.entries(globalTasks || {}).forEach(([taskId, task]) => {
    const normalizedTaskId = String(taskId || '').trim()
    if (!normalizedTaskId || task?._deleted) return

    const normalizedParentId = String(task?.parent_id || '').trim()
    const isDetachedLocalPlanChild =
      normalizedParentId &&
      localPlanIdSet.has(normalizedParentId) &&
      !localPlanChildTaskIdSet.has(normalizedTaskId)
    if (isDetachedLocalPlanChild) return

    result[normalizedTaskId] = {
      ...result[normalizedTaskId],
      ...task,
      task_id: normalizedTaskId,
      controlSlots: localPlanIdSet.has(normalizedTaskId)
        ? result[normalizedTaskId].controlSlots
        : task?.plan_state?.slots || [],
    }
  })

  return result
}

export const normalizeStoredControlProcessTargets = (rawTargets) => {
  const normalizedTargets = []
  const seenIds = new Set()

  for (const rawTarget of Array.isArray(rawTargets) ? rawTargets : []) {
    const normalizedTarget = normalizeStoredTarget(rawTarget)
    if (!normalizedTarget || seenIds.has(normalizedTarget.id)) continue
    seenIds.add(normalizedTarget.id)
    normalizedTargets.push(normalizedTarget)
  }

  return normalizedTargets
}

export const mergeControlProcessTargetsWithOptions = (targets, options) => {
  const optionMap = new Map((Array.isArray(options) ? options : []).map((item) => [item.id, item]))

  return normalizeStoredControlProcessTargets(targets).map((target) => optionMap.get(target.id) || target)
}

export const serializeControlProcessTargets = (targets) =>
  normalizeStoredControlProcessTargets(targets).map((target) => ({
    id: target.id,
    alias: target.alias,
    displayName: target.displayName,
    displayId: target.displayId,
    scope: target.scope,
    strategyName: target.strategyName,
    status: target.status,
    targetActionType: target.targetActionType,
    targetPlanId: target.targetPlanId,
    targetPlanType: target.targetPlanType,
    targetSlotIndex: target.targetSlotIndex,
    targetPlanAlias: target.targetPlanAlias,
  }))

export const clearControlProcessTargetHighlight = () => {
  dispatchPlanCardHighlight('')
  dispatchTaskCardHighlight('')
  dispatchPlanSlotHighlight()
}

export const dispatchControlProcessTargetHighlight = (target) => {
  clearControlProcessTargetHighlight()
  const targetId = String(target?.id || '').trim()
  if (!targetId) return
  if (target?.targetActionType === 'PLAN_SLOT_DISPATCH') {
    dispatchPlanSlotHighlight(target.targetPlanId, target.targetSlotIndex)
    return
  }
  if (String(target?.scope || '').trim().toUpperCase() === 'PLAN') {
    dispatchPlanCardHighlight(targetId)
    return
  }
  dispatchTaskCardHighlight(targetId)
}

export const isControlProcessOwnSlotTarget = (target, sourceSlot) =>
  Boolean(sourceSlot?.planId) && target.targetPlanId === sourceSlot.planId &&
  Number(target.targetSlotIndex) === sourceSlot.slotIndex
