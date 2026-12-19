<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed } from 'vue'
import api from '@/services/api/client'
import { fmtTime } from '@/components/plans/base/planDisplayFormatters'
import PlanSlot from '../slots/PlanSlot_GC.vue'
import PlanCardBase, { usePlanRuntimeStateFromBase } from '../base/Base_PlanCard.vue'
import { buildAmbiguousPairPlanThumbnailRows } from './planAmbiguousPairThumbnailRows'
import { buildPlanThumbnailRows } from '../list/planThumbnailRows'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useBaseData } from '@/composables/app/useBaseData'
import { useToast } from '@/composables/shared/useToast'
import { appendPlanTradingIdentityToPayload } from '@/composables/plan/planTradingIdentity'
import { getDefaultPlanFeedMode, normalizeFeedMode } from '@/utils/feedMode'
import { requiresHyperliquidPlanLastFeed } from './hyperliquidLastFeed'
import { getDisplayPlanReferenceId, isFormalTaskId } from '@/utils/recordId'
import {
  isPlanRelaySpecificPrereqConditionAllowed,
  isPlanTypeSupportedAsPrereqParent,
} from '../base/planPrereqUtils'
import { acquirePlanStartLock, releasePlanStartLock } from '@/composables/plan/usePlanStartSingleFlight'

const props = defineProps({
  plan: { type: Object, required: true },
  activeContext: { type: Object, default: null },
  globalTasks: { type: Object, default: () => ({}) },
  isPinned: { type: Boolean, default: false },
  planAlias: { type: String, default: '' },
  allAliases: { type: Object, default: () => ({}) },
  availableAccounts: { type: Array, default: () => [] },
  isTreeMemberCard: { type: Boolean, default: false },
  showTreeRecallButton: { type: Boolean, default: false },
  isOptimisticPlan: { type: Boolean, default: false },
  cardLayoutMode: { type: String, default: '' },
  thumbnailRows: { type: Array, default: () => [] },
  isFiveTileColumns: { type: Boolean, default: false },
})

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
  'recall-tree-member',
])

const { addToast } = useToast()
const { confirmConfig, actionConfirmConfig } = useBaseData()
const isCloseTranscriptionCreating = ref(false)
const {
  removeTaskFromSlot,
  addSlotToPlan,
  removeSlotFromPlan,
  updateSlotLock,
  localPlans,
  updateSlotTask,
  createTerminalCloseTranscriptionDraft,
  saveDraftChildConfig,
  syncDraftPlanSlotsToBackend,
} = usePlanStore()

const gcCardGetSelectedAccountId = () => localStorage.getItem('trade_selected_account') || ''
const gcCardResolveSelectedAccountContext = () => {
  const selectedId = gcCardGetSelectedAccountId()
  if (!selectedId) return { exchange: '', account: '', account_desc: '' }
  const [exchange, account] = String(selectedId).split('/')
  const accountObj = props.availableAccounts.find((a) => a.id === selectedId)
  return {
    exchange: exchange || '',
    account: account || '',
    account_desc: accountObj?.name || account || '',
  }
}

const gcCardResolveDispatchAccountContext = (raw = {}, planParams = {}) => {
  const source = raw && typeof raw === 'object' ? raw : {}
  const fallback = planParams && typeof planParams === 'object' ? planParams : {}
  const selected = gcCardResolveSelectedAccountContext()
  return {
    exchange: source.exchange || selected.exchange || fallback.exchange || '',
    account: source.account || selected.account || fallback.account || '',
    account_desc:
      source.account_desc ||
      selected.account_desc ||
      fallback.account_desc ||
      fallback.account ||
      selected.account ||
      '',
  }
}

const remotePlanData = computed(() => props.globalTasks[props.plan.plan_id] || props.plan)

const gcCardBuildCopyPlanPayload = () => {
  const planData = remotePlanData.value || props.plan || {}
  const params = planData.params && typeof planData.params === 'object' ? planData.params : {}
  const copiedParams = JSON.parse(JSON.stringify(params))
  delete copiedParams.prereq_id
  delete copiedParams.prereq_condition
  delete copiedParams.prereq_alias
  delete copiedParams.level
  return {
    type: 'plan_both_gc',
    planId: props.plan.plan_id,
    params: copiedParams,
  }
}

const gcCardHandlePlanFeedModeUpdate = (mode) => {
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

const planTitle = computed(() => 'GC')
const planDirectionClass = computed(() => '')

const { planStatus, isPlanReallyOver, isPlanTerminal, isPlanStopping, currencyUnitDisplay } =
  usePlanRuntimeStateFromBase(props)

const gcCardTerminalStatuses = new Set(['COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL'])

const mergedSlots = computed(() => {
  if (!props.plan || !Array.isArray(props.plan.slots)) return []
  return [...props.plan.slots]
    .sort((a, b) => Number(a.index) - Number(b.index))
    .map((slot) => {
      const nextSlot = { ...slot, tasks: [] }
      nextSlot.tasks = (slot.tasks || [])
        .map((task) => {
          if (task?.isPlaceholder) return task
          const remoteTask = props.globalTasks[task.task_id]
          if (!remoteTask) return { ...task }
          return {
            ...task,
            ...remoteTask,
            params: {
              ...task.params,
              ...remoteTask.params,
            },
          }
        })
        .sort((a, b) => {
          const idxA = parseInt(a?.params?._ti ?? 999999, 10)
          const idxB = parseInt(b?.params?._ti ?? 999999, 10)
          return idxA - idxB
        })

      if (isPlanReallyOver.value) {
        nextSlot.tasks.forEach((task) => {
          if (
            ['WAITING', 'PENDING', 'WAITING_DISPATCH', 'WAITING_CONFIG', 'RUNNING', 'PAUSED'].includes(
              task.status,
            )
          ) {
            task.status = 'CANCELLED'
          }
        })
      }
      return nextSlot
    })
})

const gcCardThumbnailRows = computed(() => {
  const thumbnailPlan = {
    ...props.plan,
    slots: mergedSlots.value,
  }
  const thumbnailRows = buildPlanThumbnailRows(thumbnailPlan, {
    isFiveTileColumns: props.isFiveTileColumns,
    planAlias: props.planAlias,
  })
  return buildAmbiguousPairPlanThumbnailRows(thumbnailPlan, {
    thumbnailRows,
    planAlias: props.planAlias,
  })
})

const gcCardCanCloseTranscribe = computed(() => {
  const remoteState = remotePlanData.value?.plan_state?.terminalCloseTranscription
  const localState = props.plan?.plan_state?.terminalCloseTranscription
  const state = remoteState || localState
  return state?.canTranscribe === true
})
const gcCardShowCloseTranscriptionBtn = computed(
  () => isPlanTerminal.value && gcCardCanCloseTranscribe.value,
)

const gcCardHandleCloseTranscription = async () => {
  if (isCloseTranscriptionCreating.value) return
  if (!gcCardCanCloseTranscribe.value) return
  const executionMode = confirm(
    tGlobal('plan.plan_terminal_close_transcription.dialog.execution_mode_confirm'),
  )
    ? 'MARKET'
    : 'CHASE'

  isCloseTranscriptionCreating.value = true
  try {
    await createTerminalCloseTranscriptionDraft({
      planId: props.plan.plan_id,
      executionMode,
    })
    addToast({
      title: tGlobal('plan.plan_terminal_close_transcription.tooltip.draft_created'),
      type: 'success',
      size: 'small',
    })
  } catch (error) {
    console.error(error)
    alert(tGlobal('plan.plan_terminal_close_transcription.dialog.create_failed'))
  } finally {
    isCloseTranscriptionCreating.value = false
  }
}

const gcCardPostPlanCount = computed(() =>
  localPlans.value.filter((plan) => plan.params?.prereq_id === props.plan.plan_id).length,
)

const gcCardPrereqLabel = computed(() => {
  if (props.plan.type !== 'plan_both_gc') return null
  const params = props.plan.params || {}
  if (!params?.prereq_id || params.prereq_id === 'NONE') return null

  let parentLevel = 1
  const parentPlan = localPlans.value.find((plan) => plan.plan_id === params.prereq_id)
  if (parentPlan?.params?.level) {
    parentLevel = parentPlan.params.level
  } else {
    parentLevel = Math.max(1, (params.level || 1) - 1)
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
  } else if (props.allAliases && props.allAliases[params.prereq_id]) {
    name = props.allAliases[params.prereq_id]
  } else if (params.prereq_alias) {
    name = params.prereq_alias
  } else {
    name = `ID:${getDisplayPlanReferenceId(params.prereq_id) || '--'}`
  }

  return tGlobal('plan.plan_card_handoff.text.pre_dependency_param0_param1', {
    p0: levelPrefix,
    p1: name,
  })
})

const gcCardIsRootPlan = computed(() => {
  const prereqId = props.plan.params?.prereq_id
  return !prereqId || prereqId === 'NONE'
})

const gcCardTriggerLabel = computed(() => {
  if (props.plan.type !== 'plan_both_gc') return ''
  if (gcCardIsRootPlan.value) {
    return tGlobal('plan.plan_card_handoff.status.trigger_condition_none')
  }

  const parentPlan = localPlans.value.find((plan) => plan.plan_id === props.plan.params?.prereq_id) || null
  if (!isPlanRelaySpecificPrereqConditionAllowed(parentPlan)) {
    return tGlobal('plan.plan_card_handoff.text.trigger_condition_anyway')
  }

  const condition = props.plan.params?.prereq_condition
  if (condition === 'PLAN_COMPLETED') return tGlobal('plan.plan_card_handoff.text.trigger_condition_anyway')
  if (condition === 'RELAY_A_COMPLETED') return tGlobal('plan.plan_card_handoff.text.trigger_condition_tp')
  if (condition === 'RELAY_B_COMPLETED') return tGlobal('plan.plan_card_handoff.text.trigger_condition_b_sl')
  return tGlobal('plan.plan_card_handoff.text.trigger_condition_any_completed')
})

const gcCardGetDescendants = (parentId) => {
  const children = localPlans.value.filter(
    (plan) =>
      isPlanTypeSupportedAsPrereqParent(plan.type) && plan.params?.prereq_id === parentId,
  )
  let all = [...children]
  children.forEach((child) => {
    all = [...all, ...gcCardGetDescendants(child.plan_id)]
  })
  return all
}

const gcCardTotalPostPlanCount = computed(() => gcCardGetDescendants(props.plan.plan_id).length)

const gcCardAllChildTasks = computed(() =>
  mergedSlots.value.flatMap((slot) => slot.tasks || []).filter((task) => task && !task.isPlaceholder),
)

const gcCardPrereqConditionText = computed(() => {
  const params = (remotePlanData.value && remotePlanData.value.params) || props.plan?.params || {}
  const prereqId = String(params?.prereq_id || '')
    .trim()
    .toUpperCase()
  if (!prereqId || prereqId === 'NONE' || prereqId === 'NULL' || prereqId === 'UNDEFINED') {
    return tGlobal('plan.plan_handoff.label.none')
  }

  const parentPlan = localPlans.value.find((plan) => plan.plan_id === params?.prereq_id) || null
  if (!isPlanRelaySpecificPrereqConditionAllowed(parentPlan)) {
    return tGlobal('plan.plan_handoff.label.no_matter_what')
  }

  const condition = String(params?.prereq_condition || 'PLAN_COMPLETED')
    .trim()
    .toUpperCase()
  if (condition === 'PLAN_COMPLETED') {
    return tGlobal('plan.plan_handoff.label.no_matter_what')
  }
  if (condition === 'RELAY_A_COMPLETED') {
    return tGlobal('plan.plan_handoff.label.completed_passed_relay_single_tp_single_only')
  }
  if (condition === 'RELAY_B_COMPLETED') {
    return tGlobal('plan.plan_handoff.label.completed_passed_relay_single_b_sl_single_only')
  }
  return tGlobal('plan.plan_handoff.label.any_side_completed')
})

const gcCardAllChildTerminal = computed(() => {
  if (gcCardAllChildTasks.value.length <= 0) return false
  return gcCardAllChildTasks.value.every((task) =>
    gcCardTerminalStatuses.has(String(task.status || '').toUpperCase()),
  )
})

const isGcFinalizing = ref(false)
const gcCardFinalizeBtnDisabled = computed(() => isPlanStopping.value || isGcFinalizing.value)
const gcCardShowFinalizeBtn = computed(() => {
  if (props.plan?.type !== 'plan_both_gc') return false
  if (isPlanTerminal.value) return false
  if (!gcCardAllChildTerminal.value) return false
  const cls = String(planStatus.value?.class || '')
  return ['running', 'waiting', 'pending', 'paused', 'settling'].includes(cls)
})

const gcCardHandleConfirm = async ({
  planId,
  slotIndex,
  taskIndex,
  strategyPayload,
  startOptimisticTask,
  finalizeOptimisticTask,
  rollbackOptimisticTask,
}) => {
  const plan = localPlans.value.find((p) => p.plan_id === planId)
  if (!plan) return false

  const normalizedPayload =
    strategyPayload && typeof strategyPayload === 'object' ? { ...strategyPayload } : {}
  const accountCtx = gcCardResolveDispatchAccountContext(normalizedPayload, plan.params)
  if (accountCtx.exchange && accountCtx.account) {
    normalizedPayload.exchange = accountCtx.exchange
    normalizedPayload.account = accountCtx.account
    normalizedPayload.account_desc = accountCtx.account_desc || accountCtx.account
  }

  startOptimisticTask()

  if (plan.status === 'RUNNING' || plan.status === 'PAUSED') {
    try {
      const existingTaskId = String(
        plan?.slots?.find((slot) => slot.index === slotIndex)?.tasks?.[taskIndex]?.task_id ||
          normalizedPayload?.task_id ||
          '',
      ).trim()
      const taskPayload = { ...normalizedPayload }
      if (isFormalTaskId(existingTaskId)) {
        taskPayload.task_id = existingTaskId
      } else if (!isFormalTaskId(taskPayload.task_id)) {
        delete taskPayload.task_id
      }

      const saveResult = await saveDraftChildConfig({
        planId,
        slotIndex,
        taskPayload,
      })
      const finalTaskId = saveResult?.taskId || taskPayload.task_id
      if (!finalTaskId) {
        throw new Error('child task id missing')
      }
      finalizeOptimisticTask({
        ...taskPayload,
        task_id: finalTaskId,
        status: saveResult.dispatch.child_status,
      })
      return true
    } catch (e) {
      rollbackOptimisticTask()
      alert(
        tGlobal('plan.use_slot_configuration.dialog.failed_dispatch_task_param0', {
          p0: e.response?.data?.detail || e.message,
        }),
      )
      return false
    }
  } else {
    try {
      const saveResult = await saveDraftChildConfig({
        planId,
        slotIndex,
        taskPayload: normalizedPayload,
      })
      const finalTaskId = saveResult?.taskId || normalizedPayload?.task_id
      if (!finalTaskId) throw new Error('draft child task id missing')
      finalizeOptimisticTask({
        ...normalizedPayload,
        task_id: finalTaskId,
        status: plan.status === 'DRAFT' ? 'WAITING_DISPATCH' : saveResult.dispatch.child_status,
      })
      return true
    } catch (e) {
      rollbackOptimisticTask()
      alert(
        tGlobal('plan.use_slot_configuration.dialog.failed_dispatch_task_param0', {
          p0: e.response?.data?.detail || e.message,
        }),
      )
      return false
    }
  }

  rollbackOptimisticTask()
  return false
}

const gcCardBuildSlotContext = (payload) => {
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
    if (
      Array.isArray(payload.slotMeta._readOnlyFields) ||
      Array.isArray(mergedConfig._readOnlyFields)
    ) {
      mergedConfig._readOnlyFields = [
        ...new Set([
          ...(mergedConfig._readOnlyFields || []),
          ...(payload.slotMeta._readOnlyFields || []),
        ]),
      ]
    }
  }

  return {
    planId,
    planType: plan.type,
    slotIndex,
    taskIndex,
    slotData: mergedConfig,
    planParams: { type: plan.type },
    planAccountId:
      plan.params.exchange && plan.params.account
        ? `${plan.params.exchange}/${plan.params.account}`
        : null,
    availableAccounts: props.availableAccounts,
    suppressAccountSync: true,
    onConfirm: ({
      strategyPayload,
      startOptimisticTask,
      finalizeOptimisticTask,
      rollbackOptimisticTask,
    }) =>
      gcCardHandleConfirm({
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

const gcCardHandleSlotAction = async (event, payload) => {
  if (event === 'lock-toggle') {
    updateSlotLock(props.plan.plan_id, payload)
    return
  }
  if (event === 'remove-task') {
    try {
      await removeTaskFromSlot(props.plan.plan_id, payload.slotIndex, payload.taskIndex, {
        deleteRecord: true,
      })
    } catch (error) {
      alert(
        tGlobal('plan.use_slot_configuration.dialog.failed_dispatch_task_param0', {
          p0: error?.response?.data?.detail || error?.message || '--',
        }),
      )
    }
    return
  }
  if (event === 'remove-slot') {
    await removeSlotFromPlan(props.plan.plan_id, payload)
    return
  }
  if (event === 'configure-slot' && props.plan.type === 'plan_both_gc') {
    const preparedContext = gcCardBuildSlotContext(payload)
    if (!preparedContext) return
    emit('slot-action', { event, planId: props.plan.plan_id, payload: { preparedContext } })
    return
  }
  emit('slot-action', { event, planId: props.plan.plan_id, payload })
}

const gcCardHandleAddSlot = async () => {
  if (!!props.activeContext || isPlanTerminal.value || isPlanStopping.value) return
  const plan = localPlans.value.find((p) => p.plan_id === props.plan.plan_id)
  if (!plan) return
  const previousSlotCount = Array.isArray(plan.slots) ? plan.slots.length : 0
  addSlotToPlan(props.plan.plan_id)
  if (String(plan.status || '').trim().toUpperCase() !== 'DRAFT') return
  try {
    await syncDraftPlanSlotsToBackend(props.plan.plan_id, plan)
  } catch (error) {
    if (Array.isArray(plan.slots) && plan.slots.length > previousSlotCount) {
      plan.slots.splice(previousSlotCount)
    }
    alert(
      tGlobal('plan.use_slot_configuration.dialog.failed_dispatch_task_param0', {
        p0: error?.response?.data?.detail || error?.message || '--',
      }),
    )
  }
}

const gcCardHandleDeletePlan = () => {
  if (
    !actionConfirmConfig.value.planDelete ||
    confirm(tGlobal('plan.plan_card_scaled.dialog.sure_delete_policy_record'))
  ) {
    emit('delete-plan', props.plan.plan_id)
  }
}

const gcCardHandleStartPlan = async (skipConfirm = false, silent = false) => {
  if (!acquirePlanStartLock(props.plan.plan_id)) return
  const plan = localPlans.value.find((p) => p.plan_id === props.plan.plan_id)
  if (!plan) {
    releasePlanStartLock(props.plan.plan_id)
    return
  }
  const planParams = plan.params && typeof plan.params === 'object' ? plan.params : (plan.params = {})

  const selectedAccountId = gcCardGetSelectedAccountId()
  if (!planParams.exchange || !planParams.account) {
    if (!selectedAccountId) {
      alert(tGlobal('plan.plan_card_scaled.dialog.select_trading_account_top_first'))
      return
    }
  }

  if (!skipConfirm && confirmConfig.value.planStart) {
    if (
      !confirm(
        tGlobal(
          planParams.autoDispatch === false
            ? 'plan.manual_dispatch.dialog.confirm_start_manual'
            : 'plan.plan_card_handoff.dialog.confirm_launch_plan_trading_pair_param0_total_amount_param1_note_configured_subtasks_automatically_dispatched',
          {
            p0: planParams.symbol || '--',
            p1: planParams.totalAmount ?? 0,
          },
        ),
      )
    ) {
      return
    }
  }

  try {
    const payload = new URLSearchParams()
    const planFeedMode = normalizeFeedMode(
      planParams?.feedMode ||
        planParams?.feed_mode ||
        planParams?.marketFeedMode ||
        planParams?.market_feed_mode,
      getDefaultPlanFeedMode(plan.type),
    )
    gcCardHandlePlanFeedModeUpdate(planFeedMode)

    payload.append('strategy_name', plan.type)
    payload.append('feedMode', planFeedMode)
    payload.append('symbol', planParams.symbol || '')
    payload.append('totalAmount', planParams.totalAmount ?? 0)
    payload.append('orderMode', planParams.orderMode || 'BY_QUOTE')
    appendPlanTradingIdentityToPayload(payload, plan.type, planParams)

    if (planParams.exchange && planParams.account) {
      payload.append('exchange', planParams.exchange)
      payload.append('account', planParams.account)
      payload.append('account_desc', planParams.account_desc || planParams.account)
    } else {
      const [exchange, accName] = selectedAccountId.split('/')
      if (!exchange || !accName) {
        alert(tGlobal('plan.plan_card_scaled.dialog.select_trading_account_top_first'))
        return
      }

      payload.append('exchange', exchange)
      payload.append('account', accName)

      const accObj = props.availableAccounts.find((a) => a.id === selectedAccountId)
      const friendlyName = accObj ? accObj.name : accName
      payload.append('account_desc', friendlyName)

      planParams.exchange = exchange
      planParams.account = accName
      planParams.account_desc = friendlyName
    }

    const startPayload = {
      exchange: payload.get('exchange') || '',
      account: payload.get('account') || '',
      account_desc: payload.get('account_desc') || '',
      feedMode: planFeedMode,
    }

    const res = await api.post(`/plans/${props.plan.plan_id}/start`, startPayload)
    if (res.data && res.data.status === 'success') {
      const realTaskId = props.plan.plan_id
      if (planParams.prereq_id && planParams.prereq_id !== 'NONE') plan.status = 'WAITING'
      else plan.status = 'RUNNING'
      plan._local_start_time = Date.now()

      const dispatchCount = Number.parseInt(res.data?.dispatch_count, 10) || 0

      if (!silent) {
        addToast({
          preference: 'gc_start',
          title: tGlobal('plan.plan_card_scaled.tooltip.plan_started'),
          message: tGlobal('plan.plan_card_scaled.tooltip.message_2', { p0: dispatchCount }),
          type: 'success',
          duration: 1000,
        })
      }
    }
  } catch (e) {
    alert(
      tGlobal('plan.plan_card_scaled.dialog.startup_failed_param0', {
        p0: e.response?.data?.detail || e.message,
      }),
    )
  } finally {
    releasePlanStartLock(props.plan.plan_id)
  }
}

const gcCardHandleSingleStart = () => {
  if (!!props.activeContext) return
  gcCardHandleStartPlan()
}

const gcCardHandleFinalizePlan = async () => {
  if (gcCardFinalizeBtnDisabled.value) return

  if (!confirm(tGlobal('plan.plan_card_gc.dialog.confirm_finish_plan_all_children_terminal_only'))) {
    return
  }

  const planId = props.plan?.plan_id
  if (!planId) return

  try {
    isGcFinalizing.value = true
    const res = await api.post(`/plans/${planId}/gc/finalize`)
    const finalStatus = String(res?.data?.final_status || '').toUpperCase()
    const localPlan = localPlans.value.find((p) => p.plan_id === planId)
    if (localPlan && finalStatus) {
      localPlan.status = finalStatus
    }

    addToast({
      preference: 'gc_finalize',
      title: tGlobal('plan.plan_card_gc.tooltip.plan_finalized'),
      message: tGlobal('plan.plan_card_gc.tooltip.finish_plan_summary_param0_param1_param2', {
        p0: res?.data?.cancelled_children ?? 0,
        p1: (res?.data?.completed_children ?? 0) + (res?.data?.partial_children ?? 0),
        p2: res?.data?.total_children ?? 0,
      }),
      type: 'success',
      duration: 1200,
    })
  } catch (e) {
    alert(
      tGlobal('plan.plan_card_gc.dialog.finish_plan_failed_param0', {
        p0: e.response?.data?.detail || e.message,
      }),
    )
  } finally {
    isGcFinalizing.value = false
  }
}

const gcCardHandleRecallTreeMember = () => {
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
    :showInfoIcon="true"
    :isPinned="isPinned"
    :alias="planAlias"
    :lightPlanIdValue="isTreeMemberCard"
    :cardLayoutMode="cardLayoutMode"
    :thumbnailRows="gcCardThumbnailRows"
    :isFiveTileColumns="isFiveTileColumns"
    :showCopyBtn="!isTreeMemberCard"
    :copyBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :copyDrawerBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :showStartBtn="
      plan.status === 'DRAFT' || planStatus.text === $t('plan.plan_card_scaled.status.to_be_configured')
    "
    :startBtnDisabled="!!activeContext"
    :startBtnTitle="''"
    :showDeleteBtn="isPlanTerminal"
    :showCancelBtn="!isPlanReallyOver && !isPlanTerminal"
    :cancelBtnLabel="
      planStatus.class === 'running'
        ? $t('plan.plan_card_scaled.text.stopping_strategy')
        : $t('plan.plan_card_scaled.text.cancel_plans')
    "
    :cancelBtnDisabled="!!activeContext"
    @open-settings="emit('open-settings', plan)"
    @toggle-pin="emit('toggle-pin', plan.plan_id)"
    @update-feed-mode="gcCardHandlePlanFeedModeUpdate"
    @update-alias="(alias) => emit('update-alias', { planId: plan.plan_id, alias })"
    @start-plan="gcCardHandleSingleStart"
    @copy-plan="emit('copy-plan', gcCardBuildCopyPlanPayload())"
    @delete-plan="gcCardHandleDeletePlan"
    @cancel-plan="emit('cancel-plan', plan.plan_id)"
  >
    <template #tooltip-content>
      <template v-if="plan.type === 'plan_both_gc'">
        <div class="tt-row">
          {{ $t('plan.plan_card_handoff.text.account_number_fixed') }}{{
            plan.params?.account_desc ||
            plan.params?.account ||
            remotePlanData.params?.account_desc ||
            $t('plan.plan_card_handoff.text.not_selected')
          }}
        </div>
        <div class="tt-row">
          {{ $t('plan.plan_card_gc.tooltip.pre_trigger_conditions_fixed') }}
          {{ gcCardPrereqConditionText }}
        </div>
        <div class="tt-row">
          {{ $t(plan.params?.autoDispatch === true
            ? 'plan.manual_dispatch.tooltip.dispatch_mode_auto_fixed'
            : 'plan.manual_dispatch.tooltip.dispatch_mode_manual_fixed') }}
        </div>
        <div class="tt-divider"></div>
        <div class="tt-row">
          {{ $t('plan.plan_card_gc.tooltip.start_time') }}
          {{ remotePlanData.start_time ? fmtTime(remotePlanData.start_time) : '--' }}
        </div>
        <div class="tt-row">
          {{ $t('plan.plan_card_gc.tooltip.end_time') }}
          {{ remotePlanData.end_time ? fmtTime(remotePlanData.end_time) : '--' }}
        </div>
      </template>
    </template>

    <template #extra-controls>
      <button
        v-if="plan.type === 'plan_both_gc' && !isPlanTerminal"
        class="icon-btn add-slot-btn"
        @click.stop="gcCardHandleAddSlot"
        :title="$t('plan.plan_card_cpm.tooltip.add_new_position')"
        :disabled="isPlanStopping || !!activeContext"
        :style="isPlanStopping || !!activeContext ? 'opacity: 0.3; cursor: not-allowed' : ''"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2.5"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <line x1="12" y1="5" x2="12" y2="19"></line>
          <line x1="5" y1="12" x2="19" y2="12"></line>
        </svg>
      </button>
    </template>

    <template #extra-controls-after-start>
      <button
        v-if="gcCardShowFinalizeBtn"
        class="start-btn"
        @click.stop="gcCardHandleFinalizePlan"
        :disabled="gcCardFinalizeBtnDisabled"
        :style="gcCardFinalizeBtnDisabled ? 'opacity: 0.3; cursor: not-allowed' : ''"
      >
        {{ $t('plan.plan_card_scaled.text.finish_plan') }}
      </button>

      <button
        v-if="gcCardShowCloseTranscriptionBtn"
        class="force-trigger-btn"
        @click.stop="gcCardHandleCloseTranscription"
        :title="$t('plan.plan_terminal_close_transcription.tooltip.button')"
        :disabled="isCloseTranscriptionCreating"
        :style="isCloseTranscriptionCreating ? 'opacity: 0.3; cursor: not-allowed' : ''"
      >
        {{ $t('plan.plan_terminal_close_transcription.text.button') }}
      </button>
    </template>

    <template #extra-controls-after-cancel>
      <button
        v-if="showTreeRecallButton"
        class="trading-toggle-pill-btn"
        @click.stop="gcCardHandleRecallTreeMember"
      >
        {{ $t('plan.plan_card_tree.button.recall_plan') }}
      </button>
    </template>

    <template #default="{ isExpanded }">
      <div class="plan-body" v-show="isExpanded">
        <div v-if="plan.type === 'plan_both_gc'" class="gc-chain-panel">
          <div class="gc-chain-panel-scroll">
            <span class="chain-info-tag">
              {{ $t('plan.plan_slot_handoff.text.current_level') }}
              <span class="handoff-level-prefix">L</span
              ><span class="handoff-level-number">{{ plan.params?.level || 1 }}</span>
              <span style="opacity: 0.3; margin: 0 4px">|</span>
              {{ gcCardPrereqLabel || $t('plan.plan_slot_handoff.text.prerequisites_none') }}
              <span style="opacity: 0.3; margin: 0 4px">|</span>
              {{ gcCardTriggerLabel }}
              <span style="opacity: 0.3; margin: 0 4px">|</span>
              {{ $t('plan.plan_slot_handoff.text.directly_subordinate') }}{{ gcCardPostPlanCount }}
              <span style="opacity: 0.3; margin: 0 4px">|</span>
              {{ $t('plan.plan_slot_handoff.text.total_post_position_strategy_tree') }}{{ gcCardTotalPostPlanCount }}
            </span>
          </div>
        </div>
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
            :is-plan-terminal="isPlanTerminal"
            :is-plan-stopping="isPlanStopping"
            :plan-status="String(planStatus.class || 'draft').toUpperCase()"
            :is-optimistic-plan="isOptimisticPlan"
            @add-task="gcCardHandleSlotAction('add-task', $event)"
            @lock-toggle="gcCardHandleSlotAction('lock-toggle', $event)"
            @configure-slot="gcCardHandleSlotAction('configure-slot', $event)"
            @remove-slot="gcCardHandleSlotAction('remove-slot', $event)"
            @remove-task="gcCardHandleSlotAction('remove-task', $event)"
            @cancel-task="emit('cancel-task', $event)"
            @update-slot-title="gcCardHandleSlotAction('update-slot-title', $event)"
          />
        </div>
      </div>
    </template>
  </PlanCardBase>
</template>

<style scoped>
.gc-chain-panel {
  background-color: transparent;
  margin: -6px 0 2px 0;
  padding: 0;
}

.gc-chain-panel-scroll {
  display: flex;
  justify-content: flex-start;
  overflow-x: auto;
  overflow-y: hidden;
  scrollbar-width: none;
}

.gc-chain-panel-scroll::-webkit-scrollbar {
  display: none;
}

.gc-chain-panel .chain-info-tag {
  display: inline-flex;
  align-items: center;
  white-space: nowrap;
  font-size: 9px;
  background: var(--bg-segment);
  border: 1px solid var(--plan-border-color, var(--border-color));
  padding: 1px 4px;
  border-radius: 3px;
  color: var(--text-tertiary);
}

.gc-chain-panel .handoff-level-prefix {
  font-weight: 700;
  color: var(--text-primary);
}

.gc-chain-panel .handoff-level-number {
  font-weight: 700;
  color: var(--accent-gold);
}
</style>
