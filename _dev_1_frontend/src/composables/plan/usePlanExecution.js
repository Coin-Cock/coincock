import { tGlobal } from '@/i18n'
// 计划执行与调度
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import { useToast } from '@/composables/shared/useToast'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'
import api from '@/services/api/client'
import { appendPlanTradingIdentityToPayload } from '@/composables/plan/planTradingIdentity'
import {
  getDefaultPlanFeedMode,
  normalizeFeedMode,
  resolveFeedModeFromParams,
} from '@/utils/feedMode'
import { resolveGridPrecisionFeedMode } from '@/components/plans/cards/gridPrecisionFeedMode'
import { acquirePlanStartLock, releasePlanStartLock } from '@/composables/plan/usePlanStartSingleFlight'

export function usePlanExecution({ selectedAccount, availableAccounts, confirmConfig, actionConfirmConfig }) {
  const {
    localPlans,
    removePlan,
    removeTaskFromSlot,
    deleteDraftPlan,
    markOptimisticPlanPendingAction,
    markOptimisticSlotTaskPendingCancel,
  } = usePlanStore()
  const { globalTasks, fetchGlobalTasks } = useGlobalTasks()
  const { addToast } = useToast()
  const { markPlanCancelling, clearPlanCancelling, markTaskCancelling, clearTaskCancelling } =
    useCancellingStatus()

  // ============================================================
  // 计划停止/删除
  // ============================================================
  const handleCancelPlan = async (id, options = {}) => {
    const plan = localPlans.value.find((p) => p.plan_id === id)
    const skipConfirm = Boolean(options?.skipConfirm)
    const shouldConfirmPlanDelete = actionConfirmConfig.value.planDelete
    const shouldConfirmPlanStop = actionConfirmConfig.value.planStop

    if (plan?._is_optimistic_plan) {
      if (
        !skipConfirm &&
        shouldConfirmPlanDelete &&
        !confirm(tGlobal('plan.use_plan_execution.dialog.confirm_delete_draft_plan'))
      ) {
        return
      }
      if (markOptimisticPlanPendingAction(id, 'cancel')) {
        markPlanCancelling(id)
      }
      return
    }

    // 1. 如果是 draft 计划，删除对应后端草稿实体
    if (plan && plan.status === 'DRAFT') {
      if (
        !skipConfirm &&
        shouldConfirmPlanDelete &&
        !confirm(tGlobal('plan.use_plan_execution.dialog.confirm_delete_draft_plan'))
      )
        return
      try {
        await deleteDraftPlan(id, { activeTasksMap: globalTasks.value })
      } catch (e) {
        if (e?.response?.status === 404) {
          removePlan(id)
        } else {
          alert(tGlobal('plan.use_plan_execution.dialog.operation_failed_param0', { p0: e?.response?.data?.detail || e.message }))
          return
        }
      }
      return
    }

    // 2. 如果是运行中的任务，发送停止请求
    if (
      !skipConfirm &&
      shouldConfirmPlanStop &&
      !confirm(tGlobal('plan.use_plan_execution.dialog.confirm_stopping_strategy_cancel_subtasks_together'))
    )
      return

    try {
      markPlanCancelling(id)
      await api.post(`/tasks/${id}/cancel`)
    } catch (e) {
      // 如果后端返回 404，说明任务不存在或仅是本地残留，直接删除本地
      if (e.response && e.response.status === 404) {
        clearPlanCancelling(id)
        removePlan(id)
      } else {
        clearPlanCancelling(id)
        console.error(tGlobal('plan.use_plan_execution.status.stop_request_failed'), e)
      }
    }

    // 注意：这里不要再 removePlan(id)，等待轮询更新状态为 CANCELLED
  }

  // ============================================================
  // 子任务取消
  // ============================================================
  const handleChildTaskCancel = async (taskId) => {
    let targetPlanId = null
    let targetSlotIndex = -1
    let targetTaskIndex = -1
    let targetTask = null
    let isFoundLocal = false
    for (const p of localPlans.value) {
      for (const s of p.slots) {
        if (s.tasks) {
          const tIdx = s.tasks.findIndex((t) => t.task_id === taskId)
          if (tIdx !== -1) {
            targetPlanId = p.plan_id
            targetSlotIndex = s.index
            targetTaskIndex = tIdx
            targetTask = s.tasks[tIdx]
            isFoundLocal = true
            break
          }
        }
      }
      if (isFoundLocal) break
    }

    const parentPlan = localPlans.value.find((p) => p.plan_id === targetPlanId)
    const isDraft = parentPlan && parentPlan.status === 'DRAFT'
    if (!isDraft) {
      if (!confirm(tGlobal('plan.use_plan_execution.dialog.confirm_stop_slash_cancel_task'))) return
    }

    try {
      if (targetTask?._is_optimistic_slot_task) {
        markTaskCancelling(taskId)
        markOptimisticSlotTaskPendingCancel(
          targetPlanId,
          targetSlotIndex,
          targetTaskIndex,
          taskId,
        )
        return
      }

      if (!isDraft) {
        markTaskCancelling(taskId)
        await api.post(`/tasks/${taskId}/cancel`)
        // 运行中的任务取消后不直接移除，等待后端返回 PARTIAL/CANCELLED 实际状态。
        await fetchGlobalTasks()
      }

      if (isFoundLocal && isDraft) {
        await removeTaskFromSlot(targetPlanId, targetSlotIndex, targetTaskIndex)
      } else if (!isDraft) {
        addToast({
          preference: 'plan_cancel',
          title: tGlobal('plan.use_plan_execution.tooltip.cancellation_request_sent'),
          message: tGlobal('plan.use_plan_execution.tooltip.message'),
          type: 'info',
          duration: 1000,
        })
      }
    } catch (e) {
      if (e.response && e.response.status === 404) {
        clearTaskCancelling(taskId)
        console.log(tGlobal('plan.use_plan_execution.status.local_draft_tasks_delete_them_directly'))
        if (isFoundLocal) {
          await removeTaskFromSlot(targetPlanId, targetSlotIndex, targetTaskIndex)
        }
      } else {
        clearTaskCancelling(taskId)
        alert(tGlobal('plan.use_plan_execution.dialog.operation_failed_param0', { p0: e.message }))
      }
    }
  }

  // ============================================================
  // 计划启动
  // ============================================================
  const handleStartPlan = async (planId, skipConfirm = false, silent = false) => {
    if (!acquirePlanStartLock(planId)) return ''
    const plan = localPlans.value.find((p) => p.plan_id === planId)
    if (!plan) {
      releasePlanStartLock(planId)
      return ''
    }
    const planParams =
      plan.params && typeof plan.params === 'object'
        ? plan.params
        : (plan.params = {})

    if (!skipConfirm && confirmConfig.value.planStart) {
      if (!selectedAccount.value) {
        alert(tGlobal('plan.use_plan_execution.dialog.select_trading_account_top_first'))
        releasePlanStartLock(planId)
        return ''
      }

      if (
        !confirm(
          tGlobal('plan.use_plan_execution.dialog.confirm_launch_plan_trading_pair_param0_total_amount_param1_note_configured_subtasks_automatically_dispatched', { p0: planParams.symbol, p1: planParams.totalAmount }),
        )
      ) {
        releasePlanStartLock(planId)
        return ''
      }
    }

    if (plan._is_optimistic_plan) {
      markOptimisticPlanPendingAction(planId, 'start')
      releasePlanStartLock(planId)
      return ''
    }

    try {
      const payload = new URLSearchParams()
      const planFeedMode = resolveGridPrecisionFeedMode(
        plan.type,
        resolveFeedModeFromParams(
          planParams,
          getDefaultPlanFeedMode(plan.type),
        ),
      )
      planParams.feedMode = normalizeFeedMode(planFeedMode)
      planParams.feed_mode = planParams.feedMode

      payload.append('strategy_name', plan.type)
      payload.append('feedMode', planParams.feedMode)

      payload.append('symbol', planParams.symbol)
      payload.append('totalAmount', planParams.totalAmount)
      payload.append('orderMode', planParams.orderMode)
      appendPlanTradingIdentityToPayload(payload, plan.type, planParams)

      if (planParams.prereq_id && planParams.prereq_id !== 'NONE') {
        payload.append('prereq_id', planParams.prereq_id)
        payload.append('prereq_condition', planParams.prereq_condition || 'PLAN_COMPLETED')
        payload.append('level', planParams.level || 1)
        if (planParams.prereq_alias) {
          payload.append('prereq_alias', planParams.prereq_alias)
        }
      }

      /* 优先使用计划自带账户信息，避免被全局账户覆盖 */
      if (planParams.exchange && planParams.account) {
        // 1. 计划已有账户信息：直接使用
        payload.append('exchange', planParams.exchange)
        payload.append('account', planParams.account)
        payload.append('account_desc', planParams.account_desc || planParams.account)
      } else {
        // 2. 仅当计划缺失账户信息时，才回退到全局选择
        const [exchange, accName] = selectedAccount.value.split('/')
        if (exchange && accName) {
          payload.append('exchange', exchange)
          payload.append('account', accName)

          const accObj = availableAccounts.value.find((a) => a.id === selectedAccount.value)
          const friendlyName = accObj ? accObj.name : accName
          payload.append('account_desc', friendlyName)

          // 回写到本地对象，避免下次仍走兜底
          planParams.exchange = exchange
          planParams.account = accName
          planParams.account_desc = friendlyName
        }
      }

      const startPayload = {
        exchange: payload.get('exchange') || '',
        account: payload.get('account') || '',
        account_desc: payload.get('account_desc') || '',
        feedMode: planParams.feedMode,
      }
      const hyperliquidDexType =
        payload.get('hyperliquid_dex_type') || payload.get('hyperliquidDexType') || ''
      if (hyperliquidDexType) {
        startPayload.hyperliquidDexType = hyperliquidDexType
      }

      const res = await api.post(`/plans/${planId}/start`, startPayload)

      if (res.data && res.data.status === 'success') {
        const realTaskId = planId
        const prereqId = String(planParams.prereq_id || '').trim()
        const hasPrereq = !!prereqId && prereqId !== 'NONE'

        // 带前置依赖的计划启动后本地先进入 WAITING，与单卡启动逻辑保持一致。
        plan.status = hasPrereq ? 'WAITING' : 'RUNNING'

        plan._local_start_time = Date.now()

        const dispatchCount = Number.parseInt(res.data?.dispatch_count, 10) || 0

        if (!silent) {
          addToast({
            preference: 'plan_start',
            title: tGlobal('plan.use_plan_execution.tooltip.plan_started'),
            message: tGlobal('plan.use_plan_execution.tooltip.message_2', { p0: dispatchCount }),
            type: 'success',
            duration: 1000,
          })
        }

        return realTaskId
      }
    } catch (e) {
      alert(tGlobal('plan.use_plan_execution.dialog.startup_failed_param0', { p0: e.response?.data?.detail || e.message }))
    } finally {
      releasePlanStartLock(planId)
    }

    return ''
  }

  // ============================================================
  // 策略树启动
  // ============================================================
  const handleStartTree = async (idList) => {
    if (!selectedAccount.value) return alert(tGlobal('plan.use_plan_execution.dialog.select_trading_account_top_first'))

    const planIds = Array.isArray(idList) ? idList : []

    for (const id of planIds) {
      const realPlanId = (await handleStartPlan(id, true, true)) || id

      let attempts = 0
      while (attempts < 25) {
        await new Promise((r) => setTimeout(r, 200))
        const remoteTask = globalTasks.value[realPlanId]
        if (remoteTask && remoteTask.status !== 'DRAFT') {
          break
        }
        if (attempts % 2 === 0) {
          await fetchGlobalTasks()
        }
        attempts++
      }
    }

    addToast({
      preference: 'plan_tree_start',
      title: tGlobal('plan.plan_card_tree.button.start_tree'),
      message: tGlobal(
        'plan.use_plan_execution.dialog.policy_tree_startup_instructions_sent_param0_plans_total',
        { p0: planIds.length },
      ),
      type: 'success',
      size: 'normal',
      duration: 1000,
    })
  }

  // ============================================================
  // 导出
  // ============================================================
  return {
    handleCancelPlan,
    handleChildTaskCancel,
    handleStartPlan,
    handleStartTree,
  }
}
