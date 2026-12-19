<!-- src/components/plans/PlanCard.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed, onMounted, onUnmounted } from 'vue'
import api from '@/services/api/client'
import PlanSlot from '../slots/PlanSlot_Handoff.vue'
import PlanCardBase, {
  usePlanRuntimeStateFromBase,
} from '../base/Base_PlanCard.vue'
import { buildAmbiguousPairPlanThumbnailRows } from './planAmbiguousPairThumbnailRows'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useBaseData } from '@/composables/app/useBaseData'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'
import { fmtTime, formatPnlDisplay } from '@/components/plans/base/planDisplayFormatters'
import { useToast } from '@/composables/shared/useToast'
import { appendPlanTradingIdentityToPayload } from '@/composables/plan/planTradingIdentity'
import { getDefaultPlanFeedMode, normalizeFeedMode } from '@/utils/feedMode'
import { requiresHyperliquidPlanLastFeed } from './hyperliquidLastFeed'
import { getDisplayPlanReferenceId, isFormalTaskId } from '@/utils/recordId'
import { getHandoffTrayKind } from '@/composables/plan/usePlanStore'
import { acquirePlanStartLock, releasePlanStartLock } from '@/composables/plan/usePlanStartSingleFlight'
import { useHandoffTreeStart } from './useHandoffTreeStart'
import {
  isPlanRelaySpecificPrereqConditionAllowed,
} from '../base/planPrereqUtils'

const hasHandoffPlanPriceActivation = (params) => {
  if (!params || String(params.handoffType || '').toUpperCase() !== 'BRACKET') return false
  const triggerPrice = Number(params.triggerPrice)
  return Number.isFinite(triggerPrice) && triggerPrice > 0
}

const handoffCardSplitAliasByBase = (aliasText, symbolBaseText, enableHit = false) => {
  const alias = String(aliasText || '')
  const symbolBase = String(symbolBaseText || '').trim()
  if (!alias) return []
  if (!enableHit || !symbolBase || symbolBase === '--') return [{ text: alias, className: '' }]

  const aliasUpper = alias.toUpperCase()
  const symbolUpper = symbolBase.toUpperCase()
  const segments = []
  let cursor = 0

  while (cursor < alias.length) {
    const hitIndex = aliasUpper.indexOf(symbolUpper, cursor)
    if (hitIndex < 0) break
    if (hitIndex > cursor) {
      segments.push({ text: alias.slice(cursor, hitIndex), className: '' })
    }
    segments.push({
      text: alias.slice(hitIndex, hitIndex + symbolBase.length),
      className: 'spot-symbol-hit',
    })
    cursor = hitIndex + symbolBase.length
  }

  if (cursor < alias.length) {
    segments.push({ text: alias.slice(cursor), className: '' })
  }

  return segments.length > 0 ? segments : [{ text: alias, className: '' }]
}

// ===== Module: handoffCard =====
// ===== Inputs =====
const props = defineProps({
  plan: { type: Object, required: true },
  activeContext: { type: Object, default: null },
  globalTasks: { type: Object, default: () => ({}) },
  isPinned: { type: Boolean, default: false },
  planAlias: { type: String, default: '' },
  planAliasSegments: { type: Array, default: () => [] },
  allAliases: { type: Object, default: () => ({}) },
  availableAccounts: { type: Array, default: () => [] },
  hideTreeStartButton: { type: Boolean, default: false },
  treeRelayConfigureRequest: { type: Object, default: null },
  isTreeMemberCard: { type: Boolean, default: false },
  showTreeRecallButton: { type: Boolean, default: false },
  isOptimisticPlan: { type: Boolean, default: false },
  cardLayoutMode: { type: String, default: '' },
  thumbnailRows: { type: Array, default: () => [] },
  isFiveTileColumns: { type: Boolean, default: false },
})
// ===== Outputs =====
const emit = defineEmits([
  'open-settings',
  'cancel-plan',
  'slot-action',
  'cancel-task',
  'start-plan',
  'copy-plan',
  'delete-plan',
  'toggle-pin',
  'update-alias',
  'start-tree',
  'recall-tree-member',
])

const { addToast } = useToast()
const { confirmConfig, actionConfirmConfig } = useBaseData()
const { markPlanCancelling, clearPlanCancelling } = useCancellingStatus()
const handoffCardGetSelectedAccountId = () => localStorage.getItem('trade_selected_account') || ''

const {
  removeTaskFromSlot,
  addSlotToPlan,
  localPlans,
  removePlan,
  updateSlotTask,
  saveDraftChildConfig,
  applyRemotePlanSnapshot,
  applyAffectedDraftPlans,
  markOptimisticPlanPendingAction,
} =
  usePlanStore()

const remotePlanData = computed(() => {
  return props.globalTasks[props.plan.plan_id] || props.plan
})

const handoffCardThumbnailRows = computed(() => {
  const handoffType = String(props.plan?.params?.handoffType || props.plan?.params?.handoff_type || '')
    .trim()
    .toUpperCase()
  if (handoffType !== 'CUSTOM') return props.thumbnailRows
  return buildAmbiguousPairPlanThumbnailRows(props.plan, {
    thumbnailRows: props.thumbnailRows,
    globalTasks: props.globalTasks,
    planAlias: props.planAlias,
  })
})

const handoffCardBuildCopyPlanPayload = () => {
  const planData = remotePlanData.value || props.plan || {}
  const params = planData.params && typeof planData.params === 'object' ? planData.params : {}
  const copiedParams = JSON.parse(JSON.stringify(params))
  delete copiedParams.prereq_id
  delete copiedParams.prereq_condition
  delete copiedParams.prereq_alias
  delete copiedParams.level
  return {
    type: 'plan_both_handoff',
    planId: props.plan.plan_id,
    params: copiedParams,
  }
}

const handoffCardHandlePlanFeedModeUpdate = (mode) => {
  const normalizedMode = normalizeFeedMode(mode, getDefaultPlanFeedMode(props.plan?.type))
  const applyMode = (target) => {
    if (!target || typeof target !== 'object') return
    const params = target.params && typeof target.params === 'object' ? target.params : {}
    target.params = params
    params.feedMode = normalizedMode
    params.feed_mode = normalizedMode
    params.marketFeedMode = normalizedMode
    params.market_feed_mode = normalizedMode
  }
  applyMode(props.plan)
  applyMode(props.globalTasks?.[props.plan.plan_id])
}

const {
  handoffTreePostPlanCount: totalPostPlanCount,
  handleStartHandoffTree: handoffCardHandleStartTree,
} = useHandoffTreeStart({
  rootPlan: computed(() => props.plan),
  availableAccounts: computed(() => props.availableAccounts),
  onFeedModeResolved: handoffCardHandlePlanFeedModeUpdate,
})

const baseCoin = computed(() => {
  const marketType = String(props.plan.params?.marketType || props.plan.params?.market_type || '')
    .trim()
    .toUpperCase()
  if (marketType === 'PM') {
    return (
      props.plan.params?.market_label_display ||
      props.plan.params?.marketLabelDisplay ||
      props.plan.params?.event_title ||
      props.plan.params?.eventTitle ||
      props.plan.params?.selectedTokenId ||
      tGlobal('ui.app.text.settings_preferences_prediction_market_title')
    )
  }
  const s = props.plan.params?.symbol
  return s ? s.split('/')[0] : tGlobal('plan.plan_card_handoff.text.currency')
})

const planAliasSegments = computed(() => {
  if (Array.isArray(props.planAliasSegments) && props.planAliasSegments.length) {
    return props.planAliasSegments
  }
  const marketType = String(
    props.plan.params?.marketType || props.plan.params?.market_type || '',
  )
    .trim()
    .toUpperCase()
  return handoffCardSplitAliasByBase(props.planAlias, baseCoin.value, marketType === 'SPOT')
})

const planTitle = computed(() => {
  if (props.plan.type === 'plan_both_handoff') return 'HANDOFF'
  return 'HANDOFF'
})

const planDirectionClass = computed(() => {
  // Handoff
  if (props.plan.type === 'plan_both_handoff') {
    if (props.plan.params?.handoffType === 'CUSTOM') return ''
    const dir = props.plan.params?.direction
    const action = props.plan.params?.action
    const isGreen = (dir === 'LONG' && action === 'OPEN') || (dir === 'SHORT' && action === 'CLOSE')
    return isGreen ? 'is-long-plan' : 'is-short-plan'
  }
  return ''
})

// 计算该计划被多少个后续计划依赖 (Handoff 专用)
const postPlanCount = computed(() => {
  if (props.plan.type !== 'plan_both_handoff' || !props.plan.plan_id) return 0
  return localPlans.value.filter((p) => p.params?.prereq_id === props.plan.plan_id).length
})

// 格式化前置依赖标签 (Handoff 专用)
// 格式化前置依赖标签 (Handoff 专用)
const prereqLabel = computed(() => {
  if (props.plan.type !== 'plan_both_handoff') return null
  const p = props.plan.params

  // 1. 获取自身层级 (优先使用 params.level，默认为 1)
  const myLevel = p.level || 1
  const myLevelStr = tGlobal('plan.plan_card_handoff.text.my_level_str', { p0: myLevel })

  if (!p?.prereq_id || p.prereq_id === 'NONE') return null

  // 2. 获取前置对象的真实层级
  let parentLevel = 1
  const parentPlan = localPlans.value.find((x) => x.plan_id === p.prereq_id)

  if (parentPlan && parentPlan.params && parentPlan.params.level) {
    parentLevel = parentPlan.params.level
  } else {
    // 回退逻辑：如果找不到 parent，姑且认为它是上一级
    parentLevel = Math.max(1, (p.level || 1) - 1)
  }

  const levelPrefix = `[L${parentLevel}]`

  let name = ''
  if (parentPlan) {
    const parentPlanId = String(parentPlan.plan_id || '').trim()
    if (props.allAliases && props.allAliases[parentPlanId]) {
      name = props.allAliases[parentPlanId]
    } else {
      name = `ID:${getDisplayPlanReferenceId(parentPlanId) || '--'}`
    }
  } else if (props.allAliases && props.allAliases[p.prereq_id]) {
    name = props.allAliases[p.prereq_id]
  } else if (p.prereq_alias) {
    name = p.prereq_alias
  } else {
    name = `ID:${getDisplayPlanReferenceId(p.prereq_id) || '--'}`
  }
  return tGlobal('plan.plan_card_handoff.text.pre_dependency_param0_param1', { p0: levelPrefix, p1: name })
})

// 核心：数据合并
const mergedSlots = computed(() => {
  if (props.plan.type !== 'plan_both_handoff') return []

  const sourceSlots = Array.isArray(props.plan.slots)
    ? [...props.plan.slots].sort((a, b) => Number(a.index) - Number(b.index))
    : []

  const preserveLocalAccountFields = (localTask, mergedTask) => {
    const nextTask = { ...mergedTask }
    const localParams = localTask?.params || {}
    const nextParams = { ...mergedTask?.params }

    ;['exchange', 'account', 'account_desc'].forEach((field) => {
      if (localTask?.[field] !== undefined && localTask?.[field] !== '') {
        nextTask[field] = localTask[field]
      }
      if (localParams[field] !== undefined && localParams[field] !== '') {
        nextParams[field] = localParams[field]
      }
    })

    nextTask.params = nextParams
    return nextTask
  }

  const mergeRemoteTask = (task) => {
    if (!task || task.isPlaceholder) return task
    const remoteTask = props.globalTasks?.[task.task_id]
    if (!remoteTask) return { ...task }
    return preserveLocalAccountFields(task, {
      ...task,
      ...remoteTask,
      params: {
        ...task.params,
        ...remoteTask.params,
      },
    })
  }

  const buildRoleTask = (role, slotIndex) => {
    const trayKind = getHandoffTrayKind(props.plan.params?.handoffType, slotIndex)
    const slot = sourceSlots.find((s) => Number(s.index) === Number(slotIndex))
    const orderedTasks = (slot?.tasks || [])
      .map((t) => mergeRemoteTask(t))
      .sort((a, b) => {
        const ai = Number.parseInt(a?.params?._ti ?? 999999, 10)
        const bi = Number.parseInt(b?.params?._ti ?? 999999, 10)
        return ai - bi
      })

    const firstTask = orderedTasks[0]
    const taskObj =
      firstTask ||
      {
        task_id: `handoff_placeholder_${slotIndex}`,
        status: 'WAITING_CONFIG',
        isPlaceholder: true,
        strategy_name: 'placeholder',
        params: { _si: slotIndex, _ti: slotIndex, _tk: trayKind },
      }

    return {
      ...taskObj,
      params: {
        ...taskObj.params,
        _si: taskObj?.params?._si ?? slotIndex,
        _ti: taskObj?.params?._ti ?? slotIndex,
        _tk: taskObj?.params?._tk || trayKind,
      },
      _handoff_role: role,
      _si: slotIndex,
    }
  }

  return [
    {
      index: 0,
      isLocked: false,
      tasks: [buildRoleTask('HEAD', 0), buildRoleTask('RELAY_1', 1), buildRoleTask('RELAY_2', 2)],
      _is_handoff_container: true,
    },
  ]
})

const { planStatus, isPlanReallyOver, isPlanTerminal, isPlanStopping, currencyUnitDisplay } =
  usePlanRuntimeStateFromBase(props)

const handoffCardFormatPnl = (pnl) => formatPnlDisplay(pnl)

const handoffCardHandleHandoffConfirm = async ({
  planId,
  slotIndex,
  taskIndex,
  strategyPayload,
  startOptimisticTask,
  finalizeOptimisticTask,
  rollbackOptimisticTask,
}) => {
  const plan = localPlans.value.find((p) => p.plan_id === planId) || props.plan
  if (!plan) return false
  const planStatus = String(plan.status || '')
    .trim()
    .toUpperCase()

  startOptimisticTask()

  if (['RUNNING', 'PAUSED', 'WAITING', 'PENDING'].includes(planStatus)) {
    try {
      const strategyConfig = { ...strategyPayload }
      if (slotIndex === 0 && taskIndex === 0) {
        strategyConfig.is_entry_order = true
      }

      const existingTaskId = String(
        plan?.slots?.find((slot) => slot.index === slotIndex)?.tasks?.[taskIndex]?.task_id ||
          strategyPayload?.task_id ||
          '',
      ).trim()
      if (isFormalTaskId(existingTaskId)) {
        strategyConfig.task_id = existingTaskId
      } else if (!isFormalTaskId(strategyConfig.task_id)) {
        delete strategyConfig.task_id
      }

      const saveResult = await saveDraftChildConfig({
        planId,
        slotIndex,
        taskPayload: strategyConfig,
      })
      const childId = saveResult?.taskId || strategyConfig.task_id
      if (!childId) {
        throw new Error('child task id missing')
      }
      const queued = !!saveResult?.dispatch?.queued
      const finalConfig = {
        ...strategyConfig,
        task_id: childId,
        status: queued ? 'WAITING' : 'PENDING',
        progress: queued ? tGlobal('plan.plan_card_handoff.progress.queued') : tGlobal('plan.plan_card_handoff.progress.waiting_strategy_execution'),
      }
      finalizeOptimisticTask(finalConfig)
      return true
    } catch (e) {
      rollbackOptimisticTask()
      alert(tGlobal('plan.plan_card_handoff.dialog.failed_dispatch_task_param0', { p0: e.response?.data?.detail || e.message }))
      return false
    }
  } else {
    try {
      const saveResult = await saveDraftChildConfig({
        planId,
        slotIndex,
        taskPayload: strategyPayload,
      })
      const finalTaskId = saveResult?.taskId || strategyPayload?.task_id
      if (!finalTaskId) throw new Error('draft child task id missing')
      finalizeOptimisticTask({
        ...strategyPayload,
        task_id: finalTaskId,
      })
      return true
    } catch (e) {
      rollbackOptimisticTask()
      alert(tGlobal('plan.plan_card_handoff.dialog.failed_dispatch_task_param0', { p0: e.response?.data?.detail || e.message }))
      return false
    }
  }

}

const handoffCardBuildHandoffSlotContext = (payload) => {
  const planId = props.plan.plan_id
  const plan = localPlans.value.find((p) => p.plan_id === planId) || props.plan
  if (!plan) return null

  const slotIndex = payload.slotIndex
  const taskIndex = payload.taskIndex

  const slot = plan.slots.find((s) => s.index === slotIndex)
  if (!slot) return null

  let mergedConfig = { ...slot }
  mergedConfig.taskIndex = taskIndex

  const remotePlan = props.globalTasks[planId]
  if (remotePlan && remotePlan.plan_state && remotePlan.plan_state.slots_data) {
    mergedConfig.realtime_state = remotePlan.plan_state.slots_data[String(slotIndex)]
  }

  if (payload.slotMeta && typeof payload.slotMeta === 'object') {
    mergedConfig = { ...mergedConfig, ...payload.slotMeta }
  }

  if (payload.taskData) {
    mergedConfig = { ...mergedConfig, ...payload.taskData }
    mergedConfig.strategy_name = payload.taskData.strategy_name
    mergedConfig.editing_task_id = payload.taskData.task_id
  } else if (taskIndex !== undefined) {
    const existingTask = slot.tasks[taskIndex]
    if (existingTask && !existingTask.isPlaceholder) {
      mergedConfig = { ...mergedConfig, ...existingTask.params }
      mergedConfig.strategy_name = existingTask.strategy_name
      mergedConfig.editing_task_id = existingTask.task_id
    }
  }

  if (payload.slotMeta && typeof payload.slotMeta === 'object') {
    if (Array.isArray(payload.slotMeta._readOnlyFields) || Array.isArray(mergedConfig._readOnlyFields)) {
      mergedConfig._readOnlyFields = [
        ...new Set([...(mergedConfig._readOnlyFields || []), ...(payload.slotMeta._readOnlyFields || [])]),
      ]
    }
  }

  const planAccountId =
    plan.params.exchange && plan.params.account
      ? `${plan.params.exchange}/${plan.params.account}`
      : null

  return {
    planId,
    planType: plan.type,
    slotIndex,
    taskIndex,
    slotData: mergedConfig,
    planParams: plan.params,
    planAccountId,
    availableAccounts: props.availableAccounts,
    onConfirm: ({
      strategyPayload,
      startOptimisticTask,
      finalizeOptimisticTask,
      rollbackOptimisticTask,
    }) =>
      handoffCardHandleHandoffConfirm({
        planId,
        slotIndex,
        taskIndex,
        strategyPayload,
        startOptimisticTask,
        finalizeOptimisticTask,
        rollbackOptimisticTask,
      }),
  }
}

const handoffCardHandleSlotAction = async (event, payload) => {
  if (event === 'remove-task') {
    try {
      await removeTaskFromSlot(props.plan.plan_id, payload.slotIndex, payload.taskIndex, {
        deleteRecord: true,
      })
    } catch (error) {
      alert(tGlobal('plan.plan_card_handoff.dialog.startup_failed_param0', { p0: error?.response?.data?.detail || error?.message || '--' }))
    }
  } else if (event === 'configure-slot' && props.plan.type === 'plan_both_handoff') {
    const preparedContext = handoffCardBuildHandoffSlotContext(payload)
    if (!preparedContext) return
    emit('slot-action', { event, planId: props.plan.plan_id, payload: { preparedContext } })
  } else {
    emit('slot-action', { event, planId: props.plan.plan_id, payload })
  }
}

const handoffCardHandleDeletePlan = () => {
  if (!actionConfirmConfig.value.planDelete || confirm(tGlobal('plan.plan_card_handoff.dialog.sure_delete_policy_record'))) {
    emit('delete-plan', props.plan.plan_id)
  }
}

const handoffCardApplyDraftRootDeleteResult = (result, rootPlanId) => {
  const activeTasksMap = props.globalTasks || {}
  applyAffectedDraftPlans(result?.affected_draft_plans, activeTasksMap)

  const cancelledPlanIds = Array.isArray(result?.cancelled_plan_ids)
    ? result.cancelled_plan_ids
        .map((planId) => String(planId || '').trim())
        .filter(Boolean)
    : []
  cancelledPlanIds.forEach((planId) => markPlanCancelling(planId))

  const terminalStatuses = new Set(['COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL'])
  ;(Array.isArray(result?.cancelled_plans) ? result.cancelled_plans : []).forEach((remotePlan) => {
    if (!remotePlan || typeof remotePlan !== 'object') return
    const planId = String(remotePlan.plan_id || remotePlan.task_id || '').trim()
    if (!planId) return
    applyRemotePlanSnapshot(
      {
        ...remotePlan,
        plan_id: planId,
        type: remotePlan.type || remotePlan.strategy_name,
      },
      { activeTasksMap },
    )
    if (terminalStatuses.has(String(remotePlan.status || '').toUpperCase())) {
      clearPlanCancelling(planId)
    }
  })

  removePlan(rootPlanId)
}

const handoffCardHandleCancelPlanHandoff = async () => {
  const id = props.plan.plan_id
  const plan = localPlans.value.find((p) => p.plan_id === id)

  if (plan?._is_optimistic_plan) {
    if (actionConfirmConfig.value.planDelete && !confirm(tGlobal('plan.plan_card_handoff.dialog.confirm_deletion_draft_plan'))) return
    if (markOptimisticPlanPendingAction(id, 'cancel')) {
      markPlanCancelling(id)
    }
    return
  }

  if (plan && plan.status === 'DRAFT') {
    if (actionConfirmConfig.value.planDelete && !confirm(tGlobal('plan.plan_card_handoff.dialog.confirm_deletion_draft_plan'))) return

    try {
      const res = await api.delete(`/plans/handoff/${id}/draft-root`)
      handoffCardApplyDraftRootDeleteResult(res?.data, id)
    } catch (e) {
      alert(tGlobal('plan.plan_card_handoff.dialog.startup_failed_param0', { p0: e?.response?.data?.detail || e.message }))
      return
    }
    return
  }

  if (actionConfirmConfig.value.planStop && !confirm(tGlobal('plan.plan_card_handoff.dialog.confirm_stop_strategy_cancel_subtasks_together')))
    return

  try {
    markPlanCancelling(id)
    await api.post(`/tasks/${id}/cancel`)
  } catch (e) {
    if (e.response && e.response.status === 404) {
      removePlan(id)
    } else {
      clearPlanCancelling(id)
      console.error(tGlobal('plan.plan_card_handoff.status.stop_request_failed'), e)
    }
  }
}

const handoffCardHandleStartPlanHandoff = async (
  planId = props.plan.plan_id,
  skipConfirm = false,
  silent = false,
) => {
  if (!acquirePlanStartLock(planId)) return
  const plan = localPlans.value.find((p) => p.plan_id === planId)
  if (!plan) {
    releasePlanStartLock(planId)
    return
  }

  const selectedAccountId = handoffCardGetSelectedAccountId()

  if (!plan.params.exchange || !plan.params.account) {
    if (!selectedAccountId) {
      alert(tGlobal('plan.plan_card_handoff.dialog.select_trading_account_top_first'))
      return
    }
  }

  if (!skipConfirm && confirmConfig.value.planStart) {
    const confirmSymbolText =
      String(plan.params?.marketType || plan.params?.market_type || '').trim().toUpperCase() === 'PM'
        ? plan.params.market_label_display ||
          plan.params.marketLabelDisplay ||
          plan.params.event_title ||
          plan.params.eventTitle ||
          plan.params.selectedTokenId ||
          plan.params.symbol
        : plan.params.symbol
    if (
      !confirm(
        tGlobal('plan.plan_card_handoff.dialog.confirm_launch_plan_trading_pair_param0_total_amount_param1_note_configured_subtasks_automatically_dispatched', { p0: confirmSymbolText, p1: plan.params.totalAmount }),
      )
    )
      return
  }

  try {
    const payload = new URLSearchParams()
    const planFeedMode = normalizeFeedMode(
      plan.params?.feedMode ||
        plan.params?.feed_mode ||
        plan.params?.marketFeedMode ||
        plan.params?.market_feed_mode,
      getDefaultPlanFeedMode(plan.type),
    )
    handoffCardHandlePlanFeedModeUpdate(planFeedMode)

    payload.append('strategy_name', plan.type)
    payload.append('feedMode', planFeedMode)

    payload.append('symbol', plan.params.symbol)
    payload.append('totalAmount', plan.params.totalAmount)
    payload.append('orderMode', plan.params.orderMode)
    appendPlanTradingIdentityToPayload(payload, plan.type, plan.params)

    if (plan.params.exchange && plan.params.account) {
      payload.append('exchange', plan.params.exchange)
      payload.append('account', plan.params.account)
      payload.append('account_desc', plan.params.account_desc || plan.params.account)
    } else {
      const [exchange, accName] = selectedAccountId.split('/')
      if (!exchange || !accName) {
        alert(tGlobal('plan.plan_card_handoff.dialog.select_trading_account_top_first'))
        return
      }

      payload.append('exchange', exchange)
      payload.append('account', accName)

      const accObj = props.availableAccounts.find((a) => a.id === selectedAccountId)
      const friendlyName = accObj ? accObj.name : accName
      payload.append('account_desc', friendlyName)

      plan.params.exchange = exchange
      plan.params.account = accName
      plan.params.account_desc = friendlyName
    }

    payload.append('handoffType', plan.params.handoffType)
    payload.append('relayMode', plan.params.relayMode)
    payload.append('direction', plan.params.direction)
    payload.append('action', plan.params.action)

    if (plan.params.handoffType === 'BRACKET') {
      payload.append('tpRatio', plan.params.tpRatio)
      payload.append('slRatio', plan.params.slRatio)
      if (plan.params.triggerPrice) {
        payload.append('triggerPrice', plan.params.triggerPrice)
        payload.append('triggerCondition', plan.params.triggerCondition)
      }
    }

    const startPayload = {
      exchange: payload.get('exchange') || '',
      account: payload.get('account') || '',
      account_desc: payload.get('account_desc') || '',
      feedMode: planFeedMode,
    }
    const res = await api.post(`/plans/${planId}/start`, startPayload)

    if (res.data && res.data.status === 'success') {
      const realTaskId = planId
      if (
        (plan.params.prereq_id && plan.params.prereq_id !== 'NONE') ||
        hasHandoffPlanPriceActivation(plan.params)
      ) {
        plan.status = 'WAITING'
      } else {
        plan.status = 'RUNNING'
      }

      plan._local_start_time = Date.now()

      const dispatchCount = Number.parseInt(res.data?.dispatch_count, 10) || 0

      if (!silent) {
        addToast({
          preference: 'handoff_start',
          title: tGlobal('plan.plan_card_handoff.tooltip.plan_started'),
          message: tGlobal('plan.plan_card_handoff.tooltip.message', { p0: dispatchCount }),
          type: 'success',
          duration: 1000,
        })
      }
    }
  } catch (e) {
    alert(tGlobal('plan.plan_card_handoff.dialog.startup_failed_param0', { p0: e.response?.data?.detail || e.message }))
  } finally {
    releasePlanStartLock(planId)
  }
}

const isRootPlan = computed(() => {
  const pid = props.plan.params?.prereq_id
  return !pid || pid === 'NONE'
})

const isPrereqStarted = computed(() => {
  if (isRootPlan.value) return true

  const pid = props.plan.params?.prereq_id
  const parent = localPlans.value.find((p) => p.plan_id === pid)

  if (parent && parent.status !== 'DRAFT') return true
  return false
})

const triggerLabel = computed(() => {
  if (props.plan.type !== 'plan_both_handoff') return ''

  if (isRootPlan.value) return tGlobal('plan.plan_card_handoff.status.trigger_condition_none')

  const parentPlan = localPlans.value.find((p) => p.plan_id === props.plan.params?.prereq_id) || null
  if (!isPlanRelaySpecificPrereqConditionAllowed(parentPlan)) {
    return tGlobal('plan.plan_card_handoff.text.trigger_condition_anyway')
  }

  const cond = props.plan.params?.prereq_condition
  if (cond === 'PLAN_COMPLETED') return tGlobal('plan.plan_card_handoff.text.trigger_condition_anyway')
  if (cond === 'RELAY_A_COMPLETED') return tGlobal('plan.plan_card_handoff.text.trigger_condition_tp')
  if (cond === 'RELAY_B_COMPLETED') return tGlobal('plan.plan_card_handoff.text.trigger_condition_b_sl')
  return tGlobal('plan.plan_card_handoff.text.trigger_condition_any_completed')
})

const handoffCardPrereqConditionTooltipText = computed(() => {
  const parentPlan = localPlans.value.find((p) => p.plan_id === props.plan.params?.prereq_id) || null
  if (!isRootPlan.value && !isPlanRelaySpecificPrereqConditionAllowed(parentPlan)) {
    return tGlobal('plan.plan_handoff.label.no_matter_what')
  }

  const cond = props.plan.params?.prereq_condition
  if (cond === 'PLAN_COMPLETED') {
    return tGlobal('plan.plan_card_handoff.text.completed_overall')
  }
  if (cond === 'RELAY_A_COMPLETED') {
    return tGlobal('plan.plan_card_handoff.text.completed_passed_relay_single_tp_single_only')
  }
  if (cond === 'RELAY_B_COMPLETED') {
    return tGlobal('plan.plan_card_handoff.text.completed_passed_relay_single_b_sl_single_only')
  }
  return tGlobal('plan.plan_handoff.label.any_side_completed')
})

const handoffCardHandleSingleStart = () => {
  if (!!props.activeContext) return

  if (props.plan.type === 'plan_both_handoff' && !isRootPlan.value && !isPrereqStarted.value) {
    const prevLvl = (props.plan.params?.level || 2) - 1
    if (
      !confirm(
        tGlobal('plan.plan_card_handoff.dialog.front_end_strategy_l_param0_not_started_yet_starting_plan_alone_waiting_state_until', { p0: prevLvl }),
      )
    ) {
      return
    }
  }
  handoffCardHandleStartPlanHandoff()
}

const handoffCardHandleRecallTreeMember = () => {
  emit('recall-tree-member', props.plan.plan_id)
}


</script>

<template>
  <PlanCardBase
    :planDirectionClass="planDirectionClass"
    :planId="plan.plan_id"
    :planFeedWsLastLocked="requiresHyperliquidPlanLastFeed(remotePlanData)"
    :planFeedMode="
      remotePlanData?.params?.feedMode ||
      remotePlanData?.params?.feed_mode ||
      remotePlanData?.params?.marketFeedMode ||
      remotePlanData?.params?.market_feed_mode ||
      getDefaultPlanFeedMode(plan.type)
    "
    :planFeedSource="globalTasks[plan.plan_id]?.fs || ''"
    :isPlanDraft="plan.status === 'DRAFT' || planStatus.class === 'draft'"
    :isOptimisticPlan="isOptimisticPlan"
    :exchangeId="plan.params?.exchange || ''"
    :title="planTitle"
    :taskStatsSlots="mergedSlots"
    :status="planStatus"
    :isPinned="isPinned"
    :alias="planAlias"
    :aliasSegments="planAliasSegments"
    :lightPlanIdValue="isTreeMemberCard"
    :cardLayoutMode="cardLayoutMode"
    :thumbnailRows="handoffCardThumbnailRows"
    :isFiveTileColumns="isFiveTileColumns"
    :showCopyBtn="!isTreeMemberCard"
    :copyBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :copyDrawerBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :showStartBtn="plan.status === 'DRAFT' || planStatus.text === $t('plan.plan_card_handoff.status.to_be_configured')"
    :startBtnDisabled="!!activeContext"
    :startBtnTitle="''"
    :showDeleteBtn="isPlanTerminal"
    :showCancelBtn="!isPlanReallyOver && !isPlanTerminal"
    :cancelBtnLabel="planStatus.class === 'running' ? $t('plan.plan_card_handoff.text.stopping_strategy') : $t('plan.plan_card_handoff.text.cancel_plans')"
    :cancelBtnDisabled="!!activeContext"
    @open-settings="emit('open-settings', plan)"
    @toggle-pin="emit('toggle-pin', plan.plan_id)"
    @update-feed-mode="handoffCardHandlePlanFeedModeUpdate"
    @update-alias="(alias) => emit('update-alias', { planId: plan.plan_id, alias })"
    @start-plan="handoffCardHandleSingleStart"
    @copy-plan="emit('copy-plan', handoffCardBuildCopyPlanPayload())"
    @delete-plan="handoffCardHandleDeletePlan"
    @cancel-plan="handoffCardHandleCancelPlanHandoff"
  >
    <template #tooltip-content>
      <template v-if="plan.type === 'plan_both_handoff'">
        <div class="tt-row"> {{ $t('plan.plan_card_handoff.text.account_number_fixed') }}{{
            plan.params?.account_desc ||
            plan.params?.account ||
            remotePlanData.params?.account_desc ||
            $t('plan.plan_card_handoff.text.not_selected')
          }}
        </div>
        <div class="tt-row"> {{ $t('plan.plan_card_handoff.text.relay_order_type_fixed') }}{{ plan.params?.handoffType === 'BRACKET' ? $t('plan.plan_handoff.label.bracket') : $t('plan.plan_handoff.label.custom') }}
        </div>
        <div class="tt-row"> {{ $t('plan.plan_card_handoff.text.pre_trigger_conditions_fixed') }}{{
            handoffCardPrereqConditionTooltipText
          }}
        </div>

        <template v-if="plan.params?.handoffType === 'BRACKET'">
          <div class="tt-row">{{ $t('plan.plan_card_handoff.text.trading_pair_fixed') }}{{ plan.params?.symbol }}</div>
          <div class="tt-row"> {{ $t('plan.plan_card_handoff.text.price_trigger_fixed') }}{{
              plan.params?.triggerPrice
                ? `${plan.params?.triggerCondition === '>=' ? '≥' : '≤'} ${plan.params?.triggerPrice}`
                : $t('plan.plan_card_handoff.text.none_immediately')
            }}
          </div>
          <div class="tt-row"> {{ $t('plan.plan_card_handoff.text.orientation_fixed') }}{{
              String(plan.params?.marketType || plan.params?.market_type || '').trim().toUpperCase() === 'SPOT'
                ? $t('plan.plan_handoff.text.buy')
                : plan.params?.direction === 'LONG'
                ? $t('plan.plan_card_handoff.text.open_long')
                : plan.params?.direction === 'SHORT'
                  ? $t('plan.plan_card_handoff.text.open_short')
                  : plan.params?.direction
            }}
            ({{
              String(plan.params?.marketType || plan.params?.market_type || '').trim().toUpperCase() === 'SPOT'
                ? $t('plan.plan_handoff.text.spot_goods')
                : plan.params?.action === 'OPEN'
                ? $t('plan.plan_card_handoff.text.open_a_position')
                : plan.params?.action === 'CLOSE'
                  ? $t('plan.plan_card_handoff.text.close_position')
                  : plan.params?.action
            }})
          </div>
        </template>
        <div class="tt-divider"></div>
        <div class="tt-row">
          {{ $t('plan.plan_card_handoff.label.start_time') }}{{ remotePlanData.start_time ? fmtTime(remotePlanData.start_time) : '--' }}
        </div>
        <div class="tt-row">{{ $t('plan.plan_card_handoff.label.end_time') }}{{ remotePlanData.end_time ? fmtTime(remotePlanData.end_time) : '--' }}</div>
      </template>
    </template>

    <template #extra-controls>
      <button
        v-if="
          plan.type === 'plan_both_handoff' &&
          !isPlanStopping && !isPlanTerminal &&
          !hideTreeStartButton &&
          planStatus.class === 'draft' &&
          totalPostPlanCount > 0 &&
          (isRootPlan || isPrereqStarted)
        "
        class="tree-start-btn"
        @click.stop="handoffCardHandleStartTree"
        :title="$t('plan.plan_card_handoff.tooltip.start_tree')"
      >
        {{ $t('plan.plan_card_handoff.button.start_tree') }}
      </button>
    </template>

    <template #extra-controls-after-cancel>
      <button
        v-if="showTreeRecallButton"
        class="trading-toggle-pill-btn"
        @click.stop="handoffCardHandleRecallTreeMember"
      >
        {{ $t('plan.plan_card_tree.button.recall_plan') }}
      </button>
    </template>

    <template #default="{ isExpanded }">
    <div class="plan-body" v-show="isExpanded">
      <div class="slots-wrapper">
        <PlanSlot
          v-for="(slot, idx) in mergedSlots"
          :key="slot.index"
          :slotData="slot"
          :currencyUnit="currencyUnitDisplay"
          :isLast="idx === plan.slots.length - 1"
          :planId="plan.plan_id"
          :activeContext="activeContext"
          :planType="plan.type"
          :planParams="plan.params"
          :tree-relay-configure-request="treeRelayConfigureRequest"
          :isSeqDisabled="
            plan.type === 'plan_both_handoff' &&
            slot.index > 0 &&
            !mergedSlots[0].tasks.some((t) => t.status === 'COMPLETED')
          "
          :is-plan-terminal="isPlanTerminal"
          :postPlanCount="postPlanCount"
          :prereqLabel="prereqLabel"
          :triggerLabel="triggerLabel"
          :totalPostPlanCount="totalPostPlanCount"
          :available-accounts="availableAccounts"
          :is-optimistic-plan="isOptimisticPlan"
          :is-plan-stopping="isPlanStopping"
            :plan-status="String(planStatus.class || 'draft').toUpperCase()"
          @lock-toggle="handoffCardHandleSlotAction('lock-toggle', $event)"
          @add-task="handoffCardHandleSlotAction('add-task', $event)"
          @configure-slot="handoffCardHandleSlotAction('configure-slot', $event)"
          @remove-slot="handoffCardHandleSlotAction('remove-slot', $event)"
          @remove-task="handoffCardHandleSlotAction('remove-task', $event)"
          @cancel-task="emit('cancel-task', $event)"
          @update-slot-title="handoffCardHandleSlotAction('update-slot-title', $event)"
        />
      </div>
    </div>
    </template>
  </PlanCardBase>
</template>
