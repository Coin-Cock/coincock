import { tGlobal } from '@/i18n'
import { getProcessStatusLabel } from '@/utils/processStatusLabel'
import { isPlanRelaySpecificPrereqConditionAllowed } from '@/components/plans/base/planPrereqUtils'
import { normalizeStoredControlProcessTargets } from '@/components/strategies/controlProcess/controlProcessTargets'
import { TRAY_FIELD } from '@/composables/plan/usePlanStore'
import {
  resolvePlanTypeDisplayLabel,
  resolveStrategyTypeDisplayLabel,
} from '@/composables/user/useTradingPanelTabCustomNames'
import { getDisplayPlanReferenceId, getDisplayRecordId } from '@/utils/recordId'

export const PLAN_TREE_CARD_TYPE = 'plan_tree_card'

const TREE_MEMBER_TYPES = new Set(['plan_both_handoff', 'plan_both_gc'])
const TREE_PARENT_TYPES = new Set(['plan_both_handoff', 'plan_both_gc'])
const TREE_ROOT_WAITING_STATUSES = new Set(['DRAFT', 'WAITING', 'PENDING', 'WAITING_DISPATCH'])
const TREE_TERMINAL_STATUSES = new Set(['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'])
const TREE_NON_RUNNING_ACTIVE_STATUSES = new Set([
  'WAITING',
  'PENDING',
  'WAITING_DISPATCH',
])

const normalizeText = (value) => String(value || '').trim()
const normalizeStatus = (value) => normalizeText(value || 'DRAFT').toUpperCase()
const normalizeStrategyName = (value) => normalizeText(value).toLowerCase()
const normalizeInt = (value) => {
  const parsed = Number.parseInt(value, 10)
  return Number.isFinite(parsed) ? parsed : null
}

export const isPlanTreeCardItem = (item) => item?._ui_type === PLAN_TREE_CARD_TYPE

export const getPlanTreeCardKey = (rootPlanId) => `tree:${normalizeText(rootPlanId)}`

const isTreeMemberPlan = (plan) => TREE_MEMBER_TYPES.has(plan?.type)

const isTreeParentPlan = (plan) => TREE_PARENT_TYPES.has(plan?.type)

const getPlanId = (plan) => normalizeText(plan?.plan_id)

const getPlanRuntime = (plan, globalTasks = {}) => {
  const planId = getPlanId(plan)
  const remote = planId ? globalTasks?.[planId] : null
  if (!remote) return plan || {}
  return {
    ...plan,
    ...remote,
    params: {
      ...plan?.params,
      ...remote?.params,
    },
  }
}

export const getPlanTreeRuntimeStatus = (plan, globalTasks = {}) => {
  const runtime = getPlanRuntime(plan, globalTasks)
  return normalizeStatus(runtime?.status || plan?.status)
}

const getDisplayPlanId = (planId) => getDisplayPlanReferenceId(planId) || '--'
const getDisplayTaskId = (taskId, fallback = '--') => getDisplayRecordId(taskId) || fallback

const getTooltipLabel = (key) => tGlobal(`plan.plan_card_tree.tooltip.${key}`)
const TOOLTIP_PLACEHOLDER = '--'

const normalizeTooltipValue = (value) => {
  const normalizedValue = normalizeText(value)
  return normalizedValue || TOOLTIP_PLACEHOLDER
}

const getPlanTypeText = (plan) => {
  const resolvedLabel = resolvePlanTypeDisplayLabel(plan?.type)
  if (resolvedLabel) return resolvedLabel
  const normalizedType = normalizeText(plan?.type)
  if (normalizedType === 'plan_both_handoff') return 'HANDOFF'
  if (normalizedType === 'plan_both_gc') return 'GC'
  if (normalizedType === 'plan_both_grid01') return 'GRID01'
  if (normalizedType === 'plan_both_grid02') return 'GRID02'
  if (normalizedType === 'plan_both_CPM') return 'CPM'
  if (normalizedType === 'plan_both_Scaled') return 'SCALED'
  if (normalizedType === 'plan_both_CFswing01') return 'CFSWING01'
  if (normalizedType === 'plan_both_CFswing02') return 'CFSWING02'
  return normalizeTooltipValue(normalizedType)
}

const getStrategyLabelText = (strategyName) => {
  const resolvedLabel = resolveStrategyTypeDisplayLabel(strategyName)
  if (resolvedLabel) return resolvedLabel
  const normalizedStrategy = normalizeText(strategyName).toLowerCase()
  if (normalizedStrategy === 'controlprocess') return 'CTRL'
  return normalizeTooltipValue(normalizedStrategy)
}

const getStatusText = (status) => {
  const normalizedStatus = normalizeStatus(status)
  if (normalizedStatus === 'WAITING_CONFIG') {
    return tGlobal('plan.plan_card_tree.text.waiting_config')
  }
  return getProcessStatusLabel(normalizedStatus) || normalizedStatus
}

const getRelayStatusText = (relayNode, isTerminalPlan) => {
  const taskId = normalizeText(relayNode?.taskId)
  if (!taskId && isTerminalPlan) return TOOLTIP_PLACEHOLDER
  const status = normalizeStatus(relayNode?.status)
  return getStatusText(status)
}

const getLightClass = (status) => {
  const normalizedStatus = normalizeStatus(status)
  if (normalizedStatus === 'DRAFT') return 'draft'
  if (normalizedStatus === 'WAITING_DISPATCH') return 'draft'
  if (TREE_NON_RUNNING_ACTIVE_STATUSES.has(normalizedStatus)) return 'waiting'
  if (normalizedStatus === 'RUNNING') return 'running'
  if (normalizedStatus === 'COMPLETED') return 'completed'
  if (normalizedStatus === 'PARTIAL') return 'partial'
  if (normalizedStatus === 'FAILED') return 'failed'
  if (normalizedStatus === 'CANCELLED') return 'cancelled'
  return 'other'
}

const buildTooltipRow = (label, value) => ({
  label: normalizeText(label),
  value: normalizeTooltipValue(value),
})

const buildTooltipSection = (rows = []) => ({
  rows: (Array.isArray(rows) ? rows : [])
    .map((row) => ({
      label: normalizeText(row?.label),
      value: normalizeTooltipValue(row?.value),
    }))
    .filter((row) => row.label),
})

const buildTooltipContent = (sections = []) => {
  const normalizedSections = (Array.isArray(sections) ? sections : [])
    .map((section) => buildTooltipSection(section?.rows))
    .filter((section) => section.rows.length > 0)
  return {
    sections: normalizedSections,
    text: normalizedSections
      .map((section) => section.rows.map((row) => `${row.label}: ${row.value}`).join('\n'))
      .join('\n\n'),
  }
}

const buildPlanTooltipData = ({ planId, status, alias, headTask = null, headTaskAlias = '' }) => buildTooltipContent([
  {
    rows: [
      buildTooltipRow(getTooltipLabel('plan_id_label'), getDisplayPlanId(planId)),
      buildTooltipRow(getTooltipLabel('plan_status_label'), getStatusText(status)),
      buildTooltipRow(getTooltipLabel('plan_alias_label'), alias),
    ],
  },
  {
    rows: [
      buildTooltipRow(getTooltipLabel('head_id_label'), headTask ? getDisplayTaskId(headTask?.task_id, '--') : TOOLTIP_PLACEHOLDER),
      buildTooltipRow(getTooltipLabel('head_type_label'), headTask ? getStrategyLabelText(headTask?.strategy_name || headTask?.params?.strategy_name) : TOOLTIP_PLACEHOLDER),
      buildTooltipRow(getTooltipLabel('head_status_label'), headTask ? getStatusText(headTask?.status) : TOOLTIP_PLACEHOLDER),
      buildTooltipRow(getTooltipLabel('head_alias_label'), headTask ? headTaskAlias : TOOLTIP_PLACEHOLDER),
    ],
  },
])

const buildRelayTooltipData = ({ taskId, status, alias, isTerminalPlan = false }) => buildTooltipContent([
  {
    rows: [
      buildTooltipRow(getTooltipLabel('id_label'), taskId ? getDisplayTaskId(taskId, '--') : TOOLTIP_PLACEHOLDER),
      buildTooltipRow(getTooltipLabel('status_label'), getRelayStatusText({ taskId, status }, isTerminalPlan)),
      buildTooltipRow(getTooltipLabel('alias_label'), alias),
    ],
  },
])

const buildTargetTooltipData = ({ typeText, status, alias }) => buildTooltipContent([
  {
    rows: [
      buildTooltipRow(getTooltipLabel('type_label'), typeText),
      buildTooltipRow(getTooltipLabel('status_label'), getStatusText(status)),
      buildTooltipRow(getTooltipLabel('alias_label'), alias),
    ],
  },
])

const getTaskAlias = (task, taskAliases = {}) => {
  const taskId = normalizeText(task?.task_id)
  return normalizeText(taskAliases?.[taskId] || task?.params?.taskAlias || task?.params?.task_alias)
}

const mergeTaskRuntime = (task, globalTasks = {}) => {
  if (!task || task.isPlaceholder) return task || null
  const taskId = normalizeText(task?.task_id)
  const remote = taskId ? globalTasks?.[taskId] : null
  if (!remote) return { ...task }
  return {
    ...task,
    ...remote,
    params: {
      ...task?.params,
      ...remote?.params,
    },
  }
}

const sortSlotTasks = (tasks = []) =>
  [...tasks].sort((left, right) => {
    const leftIndex = Number.parseInt(left?.params?.[TRAY_FIELD.taskIndex] ?? 999999, 10)
    const rightIndex = Number.parseInt(right?.params?.[TRAY_FIELD.taskIndex] ?? 999999, 10)
    return leftIndex - rightIndex
  })

const getMergedSlotTasks = (plan, globalTasks = {}, slotIndex) => {
  const slot = (Array.isArray(plan?.slots) ? plan.slots : []).find(
    (item) => Number(item?.index) === Number(slotIndex),
  )
  return sortSlotTasks((slot?.tasks || []).map((task) => mergeTaskRuntime(task, globalTasks)).filter(Boolean))
}

const getRoleSlotIndex = (role) => (role === 'head' ? 0 : role === 'relayA' ? 1 : 2)

const getRoleTasks = (plan, globalTasks = {}, role) =>
  getMergedSlotTasks(plan, globalTasks, getRoleSlotIndex(role)).filter((task) => !task?.isPlaceholder)

const getTaskStatus = (task) => normalizeStatus(task?.status || 'WAITING_CONFIG')

const normalizePrereqTrigger = (rawTrigger, parentPlanId = '') => {
  if (!rawTrigger || typeof rawTrigger !== 'object') return null
  const parentId = normalizeText(rawTrigger.parent_plan_id)
  const source = normalizeText(rawTrigger.source).toLowerCase()
  const condition = normalizeText(rawTrigger.condition).toUpperCase()
  if (!parentId || !source || !condition) return null
  if (normalizeText(parentPlanId) && normalizeText(parentPlanId) !== parentId) return null
  return {
    parentPlanId: parentId,
    source,
    condition,
    activatedAt: normalizeText(rawTrigger.activated_at),
  }
}

const isControlProcessTask = (task) =>
  normalizeStrategyName(task?.strategy_name || task?.params?.strategy_name) === 'controlprocess'

const getControlTargetsFromTask = (task) =>
  normalizeStoredControlProcessTargets(task?.params?.controlTargets || task?.params?.control_targets || [])

const getTaskParentPlanId = (task) => normalizeText(task?.parent_plan_id || task?.parentPlanId || task?.parent_id)

const getTaskSlotIndex = (task) => normalizeInt(task?.params?.[TRAY_FIELD.slotIndex] ?? task?.[TRAY_FIELD.slotIndex])

const getTaskIds = (tasks = []) =>
  tasks.map((task) => normalizeText(task?.task_id)).filter(Boolean)

const buildRuntimeLookup = (plans = [], globalTasks = {}) => {
  const planById = new Map()
  const taskById = new Map()

  ;(Array.isArray(plans) ? plans : []).forEach((plan) => {
    const planId = getPlanId(plan)
    if (planId) planById.set(planId, getPlanRuntime(plan, globalTasks))
    ;(plan?.slots || []).forEach((slot) => {
      ;(slot?.tasks || []).forEach((task) => {
        const taskId = normalizeText(task?.task_id)
        if (!taskId || task?.isPlaceholder) return
        taskById.set(taskId, mergeTaskRuntime(task, globalTasks))
      })
    })
  })

  Object.entries(globalTasks || {}).forEach(([id, item]) => {
    const normalizedId = normalizeText(id)
    if (!normalizedId || item?._deleted) return
    const strategyName = normalizeStrategyName(item?.strategy_name)
    if (strategyName.startsWith('plan_')) {
      const localPlan = planById.get(normalizedId)
      if (!localPlan) return
      planById.set(normalizedId, {
        ...localPlan,
        ...item,
        params: {
          ...localPlan?.params,
          ...item?.params,
        },
      })
      return
    }

    const localTask = taskById.get(normalizedId)
    if (!localTask) return
    taskById.set(normalizedId, {
      ...localTask,
      ...item,
      params: {
        ...localTask?.params,
        ...item?.params,
      },
    })
  })

  return { planById, taskById }
}

const resolveTargetNode = (target, lookup, aliasMaps = {}) => {
  const targetId = normalizeText(target?.id || target?.task_id || target?.value)
  if (!targetId) return null

  const plan = lookup.planById.get(targetId)
  const task = lookup.taskById.get(targetId)
  const normalizedScope = normalizeText(target?.scope).toUpperCase()
  const isPlanTarget = normalizedScope === 'PLAN' || !!plan
  if (isPlanTarget && !plan) return null
  if (!isPlanTarget && !task) return null
  const targetScope = isPlanTarget ? 'PLAN' : normalizedScope === 'SUB_TASK' ? 'SUB_TASK' : 'TASK'
  const status = isPlanTarget
    ? normalizeStatus(plan?.status || target?.status)
    : normalizeStatus(task?.status || target?.status)
  const alias = isPlanTarget
    ? normalizeText(aliasMaps.planAliases?.[targetId] || target?.alias)
    : normalizeText(aliasMaps.taskAliases?.[targetId] || target?.alias || task?.params?.taskAlias)
  const displayId = isPlanTarget
    ? getDisplayPlanId(targetId)
    : getDisplayTaskId(targetId, normalizeText(target?.displayId) || '--')
  const targetPlanId = isPlanTarget
    ? targetId
    : normalizeText(target?.targetPlanId || getTaskParentPlanId(task))
  const targetSlotIndex = isPlanTarget
    ? null
    : normalizeInt(target?.targetSlotIndex ?? getTaskSlotIndex(task))
  const typeText = isPlanTarget ? getPlanTypeText(plan) : getStrategyLabelText(task?.strategy_name || task?.params?.strategy_name)
  const tooltipData = buildTargetTooltipData({ typeText, status, alias })

  return {
    id: targetId,
    key: `${targetScope.toLowerCase()}:${targetId}`,
    scope: targetScope,
    displayId,
    alias,
    status,
    statusText: getStatusText(status),
    lightClass: getLightClass(status),
    targetPlanId,
    targetSlotIndex,
    tooltipData,
    tooltipText: tooltipData.text,
    hoverTarget: { scope: targetScope, id: targetId },
  }
}

const buildControlledTargetNode = (task, target, lookup, aliasMaps = {}) => {
  const taskId = normalizeText(task?.task_id)
  const targetNode = resolveTargetNode(target, lookup, aliasMaps)
  if (!taskId || !targetNode) return null

  return {
    ...targetNode,
    key: `control-target:${taskId}:${targetNode.id}`,
    controlledTargets: [targetNode],
  }
}

const buildControlTargetNodes = (tasks, lookup, aliasMaps) => {
  const targetNodeMap = new Map()
  tasks
    .filter((task) => isControlProcessTask(task))
    .flatMap((task) => getControlTargetsFromTask(task)
      .map((target) => buildControlledTargetNode(task, target, lookup, aliasMaps)))
    .filter(Boolean)
    .forEach((targetNode) => {
      if (!targetNodeMap.has(targetNode.key)) targetNodeMap.set(targetNode.key, targetNode)
    })
  return [...targetNodeMap.values()]
}

const buildRelayNode = (plan, globalTasks, role, taskAliases) => {
  const roleTasks = getRoleTasks(plan, globalTasks, role)
  const task = roleTasks[0] || null
  const roleLabel = role === 'relayA' ? 'A' : 'B'
  const status = getTaskStatus(task)
  const taskId = normalizeText(task?.task_id)
  const alias = getTaskAlias(task, taskAliases)
  const isTerminalPlan = TREE_TERMINAL_STATUSES.has(normalizeStatus(plan?.status))
  const tooltipData = buildRelayTooltipData({ taskId, status, alias, isTerminalPlan })
  return {
    role,
    taskId,
    taskIds: roleTasks.map((roleTask) => normalizeText(roleTask?.task_id)).filter(Boolean),
    displayId: roleLabel,
    alias,
    status,
    statusText: getStatusText(status),
    lightClass: taskId ? getLightClass(status) : 'off',
    tooltipData,
    tooltipText: tooltipData.text,
    hoverTarget: taskId ? { scope: 'TASK', id: taskId } : null,
  }
}

const getRoleControlTasks = (plan, globalTasks, role) => {
  return getRoleTasks(plan, globalTasks, role)
}

const getRelayModeText = (plan) => {
  const type = normalizeText(plan?.params?.handoffType).toUpperCase()
  const mode = normalizeText(plan?.params?.relayMode).toUpperCase()
  if (type === 'BRACKET' || mode === 'CANCEL_OTHER') return 'OCO'
  if (mode === 'KEEP_OTHER') return 'ONO'
  return 'OCO'
}

const groupChildrenByCondition = (plan, children) => {
  const grouped = { all: [], relayA: [], relayB: [] }
  if (!isPlanRelaySpecificPrereqConditionAllowed(plan)) {
    grouped.all = [...children]
    return grouped
  }
  children.forEach((child) => {
    const condition = normalizeText(child?.plan?.params?.prereq_condition || 'PLAN_COMPLETED').toUpperCase()
    if (condition === 'RELAY_A_COMPLETED') grouped.relayA.push(child)
    else if (condition === 'RELAY_B_COMPLETED') grouped.relayB.push(child)
    else grouped.all.push(child)
  })
  return grouped
}

const buildPlanNode = ({ plan, childrenMap, globalTasks, aliasMaps, lookup, visiting }) => {
  const planId = getPlanId(plan)
  if (!planId || visiting.has(planId)) return null
  visiting.add(planId)

  const runtime = getPlanRuntime(plan, globalTasks)
  const status = normalizeStatus(runtime?.status || plan?.status)
  const alias = normalizeText(aliasMaps.planAliases?.[planId])
  const rawChildren = childrenMap.get(planId) || []
  const childNodes = rawChildren
    .map((childPlan) =>
      buildPlanNode({
        plan: childPlan,
        childrenMap,
        globalTasks,
        aliasMaps,
        lookup,
        visiting,
      }),
    )
    .filter(Boolean)
  visiting.delete(planId)

  const isHandoff = plan?.type === 'plan_both_handoff'
  const headControlTasks = getRoleControlTasks(plan, globalTasks, 'head')
  const headTasks = isHandoff ? getRoleTasks(plan, globalTasks, 'head') : []
  const headTask = headTasks[0] || null
  const headTaskAlias = getTaskAlias(headTask, aliasMaps.taskAliases)
  const gcControlTasks = plan?.type === 'plan_both_gc'
    ? (Array.isArray(plan?.slots) ? plan.slots : [])
        .flatMap((slot) => getMergedSlotTasks(plan, globalTasks, slot?.index))
        .filter((task) => !task?.isPlaceholder)
    : []
  const planTaskIds = plan?.type === 'plan_both_gc'
    ? getTaskIds(gcControlTasks)
    : getTaskIds(headTasks)
  const prereqTrigger = normalizePrereqTrigger(runtime?.plan_state?.prereq_trigger, plan?.params?.prereq_id)
  const tooltipData = buildPlanTooltipData({
    planId,
    status,
    alias,
    headTask,
    headTaskAlias,
  })

  return {
    key: `plan:${planId}`,
    planId,
    plan,
    planType: plan?.type,
    displayId: getDisplayPlanId(planId),
    alias,
    status,
    statusText: getStatusText(status),
    lightClass: getLightClass(status),
    tooltipData,
    tooltipText: tooltipData.text,
    hoverTarget: { scope: 'PLAN', id: planId },
    isHandoff,
    planTaskIds,
    relayModeText: isHandoff ? getRelayModeText(plan) : '',
    relayA: isHandoff ? buildRelayNode(plan, globalTasks, 'relayA', aliasMaps.taskAliases) : null,
    relayB: isHandoff ? buildRelayNode(plan, globalTasks, 'relayB', aliasMaps.taskAliases) : null,
    planControlTargets: buildControlTargetNodes(
      plan?.type === 'plan_both_gc' ? gcControlTasks : headControlTasks,
      lookup,
      aliasMaps,
    ),
    relayAControlTargets: isHandoff
      ? buildControlTargetNodes(getRoleControlTasks(plan, globalTasks, 'relayA'), lookup, aliasMaps)
      : [],
    relayBControlTargets: isHandoff
      ? buildControlTargetNodes(getRoleControlTasks(plan, globalTasks, 'relayB'), lookup, aliasMaps)
      : [],
    prereqTrigger,
    children: groupChildrenByCondition(plan, childNodes),
  }
}

const collectBranchStatuses = (node, result = []) => {
  if (!node) return result
  result.push(node.status)
  if (node.relayA) result.push(node.relayA.status)
  if (node.relayB) result.push(node.relayB.status)
  ;(node.planControlTargets || []).forEach((target) => result.push(target.status))
  ;(node.relayAControlTargets || []).forEach((target) => result.push(target.status))
  ;(node.relayBControlTargets || []).forEach((target) => result.push(target.status))
  ;['all', 'relayA', 'relayB'].forEach((key) => {
    ;(node.children?.[key] || []).forEach((child) => collectBranchStatuses(child, result))
  })
  return result
}

const collectPlanLevels = (plans) => {
  let maxLevel = 1
  const rows = []
  plans.forEach((plan) => {
    const level = Number.parseInt(plan?.params?.level || 1, 10)
    const safeLevel = Number.isFinite(level) ? level : 1
    maxLevel = Math.max(maxLevel, safeLevel)
    rows.push({ plan, level: safeLevel })
  })
  return { maxLevel, rows }
}

const resolveTreeStatus = ({ rootPlan, memberPlans, rootNode, globalTasks }) => {
  const rootStatus = getPlanTreeRuntimeStatus(rootPlan, globalTasks)
  if (TREE_ROOT_WAITING_STATUSES.has(rootStatus)) {
    return {
      raw: 'WAITING',
      text: tGlobal('plan.plan_card_tree.status.waiting_trigger'),
      class: 'waiting',
    }
  }

  const branchStatuses = collectBranchStatuses(rootNode).map((status) => normalizeStatus(status))
  if (branchStatuses.some((status) => !TREE_TERMINAL_STATUSES.has(status))) {
    return { raw: 'RUNNING', text: getProcessStatusLabel('RUNNING'), class: 'running' }
  }
  if (branchStatuses.some((status) => status === 'PARTIAL')) {
    return { raw: 'PARTIAL', text: getProcessStatusLabel('PARTIAL'), class: 'partial' }
  }
  if (branchStatuses.some((status) => status === 'FAILED')) {
    return { raw: 'FAILED', text: getProcessStatusLabel('FAILED'), class: 'failed' }
  }

  const { maxLevel, rows } = collectPlanLevels(memberPlans)
  const deepestPlans = rows.filter((item) => item.level === maxLevel).map((item) => item.plan)
  const hasDeepestCompleted = deepestPlans.some(
    (plan) => getPlanTreeRuntimeStatus(plan, globalTasks) === 'COMPLETED',
  )
  if (!hasDeepestCompleted) {
    return { raw: 'CANCELLED', text: getProcessStatusLabel('CANCELLED'), class: 'cancelled' }
  }
  return { raw: 'COMPLETED', text: getProcessStatusLabel('COMPLETED'), class: 'completed' }
}

const comparePlansForTree = (left, right) => {
  const leftLevel = Number.parseInt(left?.params?.level || 1, 10)
  const rightLevel = Number.parseInt(right?.params?.level || 1, 10)
  if (leftLevel !== rightLevel) return leftLevel - rightLevel
  return (
    new Date(left?.creation_time || left?.start_time || 0).getTime() -
    new Date(right?.creation_time || right?.start_time || 0).getTime()
  )
}

export const buildPlanTreeCards = ({ plans = [], globalTasks = {}, planAliases = {}, taskAliases = {} }) => {
  const allPlans = Array.isArray(plans) ? plans : []
  const candidatePlans = allPlans.filter((plan) => isTreeMemberPlan(plan) && getPlanId(plan))
  const planMap = new Map(candidatePlans.map((plan) => [getPlanId(plan), plan]))
  const childrenMap = new Map()
  const hasValidParent = new Set()

  candidatePlans.forEach((plan) => {
    const parentId = normalizeText(plan?.params?.prereq_id)
    if (!parentId || parentId === 'NONE') return
    const parentPlan = planMap.get(parentId)
    if (!isTreeParentPlan(parentPlan)) return
    if (!childrenMap.has(parentId)) childrenMap.set(parentId, [])
    childrenMap.get(parentId).push(plan)
    hasValidParent.add(getPlanId(plan))
  })

  childrenMap.forEach((children) => children.sort(comparePlansForTree))

  const roots = candidatePlans
    .filter((plan) => !hasValidParent.has(getPlanId(plan)))
    .sort(comparePlansForTree)
  const lookup = buildRuntimeLookup(allPlans, globalTasks)
  const aliasMaps = { planAliases, taskAliases }
  const emittedPlanIds = new Set()

  return roots
    .map((rootPlan) => {
      const memberPlans = []
      const queue = [rootPlan]
      const seen = new Set()
      while (queue.length > 0) {
        const currentPlan = queue.shift()
        const currentId = getPlanId(currentPlan)
        if (!currentId || seen.has(currentId)) continue
        seen.add(currentId)
        memberPlans.push(currentPlan)
        ;(childrenMap.get(currentId) || []).forEach((child) => queue.push(child))
      }

      if (memberPlans.length < 2) return null
      const memberPlanIds = memberPlans.map((plan) => getPlanId(plan)).filter(Boolean)
      if (memberPlanIds.some((planId) => emittedPlanIds.has(planId))) return null
      memberPlanIds.forEach((planId) => emittedPlanIds.add(planId))

      const rootNode = buildPlanNode({
        plan: rootPlan,
        childrenMap,
        globalTasks,
        aliasMaps,
        lookup,
        visiting: new Set(),
      })
      if (!rootNode) return null

      const treeStatus = resolveTreeStatus({ rootPlan, memberPlans, rootNode, globalTasks })
      const rootPlanId = getPlanId(rootPlan)
      return {
        _ui_type: PLAN_TREE_CARD_TYPE,
        _ui_key: getPlanTreeCardKey(rootPlanId),
        treeKey: getPlanTreeCardKey(rootPlanId),
        rootPlanId,
        rootPlan,
        rootNode,
        memberPlans,
        memberPlanIds,
        memberPlanIdSet: new Set(memberPlanIds),
        status: treeStatus.raw,
        treeStatus,
        creation_time: rootPlan?.creation_time,
        start_time: rootPlan?.start_time,
        end_time: rootPlan?.end_time,
      }
    })
    .filter(Boolean)
}
