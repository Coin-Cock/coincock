import { tGlobal } from '@/i18n'
// 仓位配置与设置弹窗
import { ref, computed, nextTick } from 'vue'
import api from '@/services/api/client'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import {
  TRAY_FIELD,
  getTrayFilledPlaceholderText,
  isTrayFilledTask,
} from '@/composables/plan/usePlanStore'
import { usePlanSubTaskPagePreferences } from '@/composables/user/usePlanSubTaskPagePreferences'
import { isFormalTaskId } from '@/utils/recordId'
import { getAppScrollViewport } from '@/utils/appScrollViewport'

export function useSlotConfiguration(selectedAccount) {
  const {
    localPlans,
    updateSlotLock,
    updateSlotTask,
    addTaskToSlot,
    startOptimisticSlotTask,
    finishOptimisticSlotTask,
    failOptimisticSlotTask,
    removeSlotFromPlan,
    updateSlotTitle,
    saveDraftChildConfig,
  } = usePlanStore()

  const { globalTasks } = useGlobalTasks()
  const { rememberPlanLastConfirmedSubTaskPage } = usePlanSubTaskPagePreferences()

  // ============================================================
  // 状态与上下文
  // ============================================================
  const isConfiguringSlot = ref(false)
  const currentSlotContext = ref(null)
  const slotSelectedAccount = ref('')
  const isDispatching = ref(false)
  const activeAlertData = ref(null)
  const activeTaskCopyData = ref(null)
  const activePlanCopyData = ref(null)
  const currentView = ref(localStorage.getItem('trade_current_view') || 'STRATEGY')
  let copyReplayToken = 0
  const copiedZeroAsBlankFieldsByTaskStrategy = {
    chase: ['triggerPrice'],
    cond: ['triggerPrice'],
    flip: ['triggerPrice', 'forwardTakeProfitPrice', 'reverseTakeProfitPrice'],
    limit_in_exchange: ['triggerPrice'],
    ladder: ['triggerPrice'],
    strangle: ['triggerPrice'],
    trail: ['activationPrice'],
    btd: ['activationPrice'],
    twap: ['triggerPrice'],
    twbp: ['triggerPrice'],
    wick: ['triggerPrice', 'priceReqValue'],
  }
  const copiedZeroAsBlankFieldsByPlanType = {
    plan_both_Scaled: ['triggerPrice'],
    plan_both_grid01: ['triggerPrice'],
    plan_both_grid02: ['triggerPrice'],
    plan_both_handoff: ['triggerPrice'],
  }

  const isZeroLikeValue = (value) => {
    if (typeof value === 'number') return value === 0
    if (typeof value !== 'string') return false
    const text = value.trim()
    if (!text) return false
    const numeric = Number(text)
    return Number.isFinite(numeric) && numeric === 0
  }

  const normalizeCopiedBlankableFields = (source, fields = []) => {
    if (!source || typeof source !== 'object') return source
    if (!Array.isArray(fields) || fields.length === 0) return source

    const cloned = JSON.parse(JSON.stringify(source))
    fields.forEach((field) => {
      if (!Object.prototype.hasOwnProperty.call(cloned, field)) return
      if (isZeroLikeValue(cloned[field])) {
        cloned[field] = ''
      }
    })
    return cloned
  }
  const cloneCopyPayload = (payload) => {
    if (payload === null || payload === undefined) return payload
    return JSON.parse(JSON.stringify(payload))
  }

  const replayCopiedPayloadNextTick = (token, applyReplay) => {
    nextTick(() => {
      if (token !== copyReplayToken) return
      applyReplay()
    })
  }

  const stripCopiedTaskFields = (task) => {
    if (!task || typeof task !== 'object') return task
    const copied = JSON.parse(JSON.stringify(task))
    const strategy = String(copied.strategy_name || '').trim().toLowerCase()
    if (strategy === 'signal') {
      delete copied.targetTaskId
      delete copied.target_task_id
    }
    const blankableFields = copiedZeroAsBlankFieldsByTaskStrategy[strategy]
    return normalizeCopiedBlankableFields(copied, blankableFields)
  }

  const stripCopiedPlanFields = (payload) => {
    if (!payload || typeof payload !== 'object') return payload
    const copied = JSON.parse(JSON.stringify(payload))
    const type = String(copied.type || '').trim()
    const blankableFields = copiedZeroAsBlankFieldsByPlanType[type]
    if (!blankableFields || blankableFields.length === 0) return copied
    if (!copied.params || typeof copied.params !== 'object') return copied
    copied.params = normalizeCopiedBlankableFields(copied.params, blankableFields)
    return copied
  }
  const isAlertStrategyCopyPayload = (payload) =>
    String(payload?.strategy_name || '').trim().toLowerCase() === 'alert'

  const toFiniteIntOrNull = (value) => {
    const parsed = Number.parseInt(value, 10)
    return Number.isFinite(parsed) ? parsed : null
  }

  const pickFirstInt = (...values) => {
    for (const value of values) {
      const parsed = toFiniteIntOrNull(value)
      if (parsed !== null) return parsed
    }
    return null
  }

  const pickFirstText = (...values) => {
    for (const value of values) {
      const text = String(value ?? '').trim()
      if (text) return text
    }
    return ''
  }

  const getTaskTrayMetaLocal = (task, fallback = {}) => {
    const params = task?.params || {}
    return {
      slotIndex: pickFirstInt(
        task?.[TRAY_FIELD.slotIndex],
        params?.[TRAY_FIELD.slotIndex],
        fallback.slotIndex,
      ),
      taskIndex: pickFirstInt(
        task?.[TRAY_FIELD.taskIndex],
        params?.[TRAY_FIELD.taskIndex],
        fallback.taskIndex,
      ),
      kind: pickFirstText(task?.[TRAY_FIELD.kind], params?.[TRAY_FIELD.kind], fallback.kind),
    }
  }

  const resolveConfigTargetMeta = (ctx, strategyPayload = {}) => {
    const slotData = ctx?.slotData || {}
    const ctxParams = slotData?.params || {}
    const trayMeta = slotData?._trayMeta || {}
    const ctxTaskIndex = toFiniteIntOrNull(ctx?.taskIndex)
    const ctxTask = Array.isArray(slotData?.tasks) && ctxTaskIndex !== null
      ? slotData.tasks[ctxTaskIndex]
      : null
    const ctxTaskMeta = getTaskTrayMetaLocal(ctxTask, {})

    return {
      slotIndex: pickFirstInt(
        trayMeta?.[TRAY_FIELD.slotIndex],
        slotData?.[TRAY_FIELD.slotIndex],
        ctxParams?.[TRAY_FIELD.slotIndex],
        ctxTaskMeta.slotIndex,
        ctx?.slotIndex,
        strategyPayload?.[TRAY_FIELD.slotIndex],
        0,
      ) ?? 0,
      taskIndex: pickFirstInt(
        trayMeta?.[TRAY_FIELD.taskIndex],
        slotData?.[TRAY_FIELD.taskIndex],
        ctxParams?.[TRAY_FIELD.taskIndex],
        ctxTaskMeta.taskIndex,
        ctx?.taskIndex,
        strategyPayload?.[TRAY_FIELD.taskIndex],
        0,
      ) ?? 0,
      kind: pickFirstText(
        trayMeta?.[TRAY_FIELD.kind],
        slotData?.[TRAY_FIELD.kind],
        ctxParams?.[TRAY_FIELD.kind],
        ctxTaskMeta.kind,
        strategyPayload?.[TRAY_FIELD.kind],
      ),
    }
  }

  const applyConfigTargetMeta = (slotData, targetMeta) => {
    if (!slotData || typeof slotData !== 'object') return slotData
    const trayMeta = {
      ...(slotData._trayMeta || {}),
      [TRAY_FIELD.slotIndex]: targetMeta.slotIndex,
      [TRAY_FIELD.taskIndex]: targetMeta.taskIndex,
    }
    const next = {
      ...slotData,
      [TRAY_FIELD.slotIndex]: targetMeta.slotIndex,
      [TRAY_FIELD.taskIndex]: targetMeta.taskIndex,
      _trayMeta: trayMeta,
    }
    if (targetMeta.kind) {
      next[TRAY_FIELD.kind] = targetMeta.kind
      next._trayMeta[TRAY_FIELD.kind] = targetMeta.kind
    }
    return next
  }

  const normalizeSlotContextTarget = (ctx, strategyPayload = {}) => {
    if (!ctx || typeof ctx !== 'object') return ctx
    const targetMeta = resolveConfigTargetMeta(ctx, strategyPayload)
    return {
      ...ctx,
      slotIndex: targetMeta.slotIndex,
      taskIndex: targetMeta.taskIndex,
      slotData: applyConfigTargetMeta(ctx.slotData, targetMeta),
    }
  }

  const findSlotTaskByConfigTarget = (plan, slotIndex, targetMeta, fallbackTaskIndex) => {
    const slot = plan?.slots?.find((item) => Number(item?.index) === Number(slotIndex))
    const tasks = Array.isArray(slot?.tasks) ? slot.tasks : []
    const hasTrayTarget = Number.isFinite(targetMeta?.taskIndex) && !!targetMeta?.kind
    if (hasTrayTarget) {
      const matchedTask = tasks.find((task, visualIndex) => {
        const meta = getTaskTrayMetaLocal(task, {
          slotIndex,
          taskIndex: visualIndex,
        })
        return (
          Number(meta.slotIndex) === Number(slotIndex) &&
          Number(meta.taskIndex) === Number(targetMeta.taskIndex) &&
          String(meta.kind || '') === String(targetMeta.kind || '')
        )
      })
      if (matchedTask) return matchedTask
    }

    const directIndex = toFiniteIntOrNull(fallbackTaskIndex)
    return directIndex !== null ? tasks[directIndex] || null : null
  }

  // 设置弹窗状态
  const isSettingsModalOpen = ref(false)
  const settingsPlanContext = ref(null)

  // ============================================================
  // 计算属性与辅助方法
  // ============================================================
  const activeSlotContext = computed(() => {
    if (!isConfiguringSlot.value || !currentSlotContext.value) return null
    return {
      planId: currentSlotContext.value.planId,
      slotIndex: currentSlotContext.value.slotIndex,
      taskIndex: currentSlotContext.value.taskIndex,
      slotData: currentSlotContext.value.slotData,
    }
  })

  const resolveSlotSelectedAccountId = () => {
    const ctx = currentSlotContext.value
    if (!ctx || typeof ctx !== 'object') return selectedAccount.value || ''

    const slotExchange = String(ctx?.slotData?.exchange || '').trim().toLowerCase()
    const slotAccount = String(ctx?.slotData?.account || '').trim()
    if (slotExchange && slotAccount) return `${slotExchange}/${slotAccount}`

    if (ctx.planAccountId) return String(ctx.planAccountId || '').trim()
    return selectedAccount.value || ''
  }

  const resolveSelectedAccountMeta = (accountId) => {
    const normalizedAccountId = String(accountId || '').trim()
    if (!normalizedAccountId) return null

    const [exchange, account] = normalizedAccountId.split('/')
    if (!exchange || !account) return null

    const availableAccounts = Array.isArray(currentSlotContext.value?.availableAccounts)
      ? currentSlotContext.value.availableAccounts
      : []
    const matchedAccount = availableAccounts.find((item) => item && item.id === normalizedAccountId)

    return {
      exchange: String(exchange || '').trim().toLowerCase(),
      account: String(account || '').trim(),
      account_desc: String(matchedAccount?.name || account || '').trim(),
    }
  }

  const closeSlotConfig = () => {
    isConfiguringSlot.value = false
    currentSlotContext.value = null
    slotSelectedAccount.value = ''
  }

  const buildOptimisticDispatchPayload = (strategyPayloadWithTray, selectedAccountMeta) => {
    const optimisticTaskId = `temp_plan_task_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
    return {
      ...strategyPayloadWithTray,
      ...(selectedAccountMeta?.exchange && selectedAccountMeta?.account ? selectedAccountMeta : {}),
      task_id: optimisticTaskId,
      _ui_key: optimisticTaskId,
      status: 'LOADING',
      progress: tGlobal('ui.board_strategy.progress.progress'),
    }
  }

  const scrollToTop = () => {
    getAppScrollViewport().scrollTo({ top: 0, behavior: 'smooth' })
  }

  const handleCopyTask = (params) => {
    const replayToken = ++copyReplayToken
    activeTaskCopyData.value = null
    activePlanCopyData.value = null
    currentView.value = 'STRATEGY'
    nextTick(() => {
      if (replayToken !== copyReplayToken) return
      const copiedTask = stripCopiedTaskFields(params || null)
      if (isAlertStrategyCopyPayload(copiedTask)) {
        activeAlertData.value = copiedTask
        activeTaskCopyData.value = null
        replayCopiedPayloadNextTick(replayToken, () => {
          activeAlertData.value = cloneCopyPayload(copiedTask)
        })
      } else {
        activeAlertData.value = null
        activeTaskCopyData.value = copiedTask
        replayCopiedPayloadNextTick(replayToken, () => {
          activeTaskCopyData.value = cloneCopyPayload(copiedTask)
        })
      }
      scrollToTop()
    })
  }

  const handleCopyPlan = (payload) => {
    const replayToken = ++copyReplayToken
    activeAlertData.value = null
    activeTaskCopyData.value = null
    currentView.value = 'PLAN'
    nextTick(() => {
      if (replayToken !== copyReplayToken) return
      const copiedPlan = stripCopiedPlanFields(payload || null)
      activePlanCopyData.value = copiedPlan
      replayCopiedPayloadNextTick(replayToken, () => {
        activePlanCopyData.value = cloneCopyPayload(copiedPlan)
      })
      scrollToTop()
    })
  }

  // ============================================================
  // Slot 行为分发
  // ============================================================
  const handleSlotAction = async ({ event, planId, payload }) => {
    try {
      let plan = localPlans.value.find((p) => p.plan_id === planId)
      if (!plan) return

      // 同步后端数据（仅同步 price/quota，不影响配置逻辑）
      const remoteTask = globalTasks.value[planId]
      if (remoteTask && remoteTask.plan_state && remoteTask.plan_state.slots) {
        const targetIndex = payload.slotIndex
        const localSlot = plan.slots.find((s) => s.index === targetIndex)
        const remoteSlot = remoteTask.plan_state.slots.find((s) => s.index === targetIndex)
        if (localSlot && remoteSlot) {
          if (remoteSlot.price !== undefined) localSlot.price = remoteSlot.price
          if (remoteSlot.quota !== undefined) localSlot.quota = remoteSlot.quota
        }
      }

      if (event === 'remove-slot') {
        await removeSlotFromPlan(planId, payload)
      } else if (event === 'update-slot-title') {
        const nextTitle = String(payload?.title || '').trim()
        updateSlotTitle(planId, payload.slotIndex, nextTitle)
        const titledSlot = plan?.slots?.find((slot) => slot.index === payload.slotIndex)
        if (titledSlot) {
          titledSlot.title_auto = payload.autoGenerated === true
          titledSlot.title_refresh_entry_id = ''
        }
        const slotTitlePayloads = [titledSlot]
          .map((slot) => {
            if (!slot || typeof slot !== 'object') return null
            const slotIndex = Number.parseInt(slot.index, 10)
            if (!Number.isFinite(slotIndex) || slotIndex < 0) return null
            return {
              index: slotIndex,
              title: String(slot.title || '').trim(),
              title_auto: slot.title_auto === true,
              title_refresh_entry_id: slot.title_refresh_entry_id || '',
            }
          })
          .filter(Boolean)
        await api.patch(`/plans/${planId}/params`, {
          slot_titles: slotTitlePayloads,
        })
      } else if (event === 'lock-toggle') {
        updateSlotLock(planId, payload)
        const localPlan = localPlans.value.find((item) => item.plan_id === planId)
        const targetSlot = localPlan?.slots?.find((slot) => slot.index === payload)
        if (targetSlot) {
          await api.patch(`/plans/${planId}/params`, {
            slots: [
              {
                index: targetSlot.index,
                isLocked: !!targetSlot.isLocked,
              },
            ],
          })
        }
      } else if (event === 'configure-slot') {
        _handleConfigureSlot(plan, planId, payload)
      } else if (event === 'add-task') {
        addTaskToSlot(planId, payload)
      }
    } catch (e) {
      alert(tGlobal('plan.use_slot_configuration.dialog.internal_error_occurred_operating_check_console'))
    }
  }

  // ============================================================
  // 配置流程
  // ============================================================
  const _handleConfigureSlot = (plan, planId, payload) => {
    if (payload && payload.preparedContext) {
      currentSlotContext.value = normalizeSlotContextTarget(payload.preparedContext)
    } else {
      let mergedConfig = {}
      let planAccountId = null

      const slot = plan.slots.find((s) => s.index === payload.slotIndex)
      if (!slot) return

      mergedConfig = { ...slot }
      mergedConfig.taskIndex = payload.taskIndex

      // 注入后端 Slot State（供 BoardStrategy 读取 net_qty 等）
      const remotePlan = globalTasks.value[planId]
      if (remotePlan && remotePlan.plan_state && remotePlan.plan_state.slots_data) {
        mergedConfig.realtime_state = remotePlan.plan_state.slots_data[String(payload.slotIndex)]
      }

      if (payload.slotMeta && typeof payload.slotMeta === 'object') {
        mergedConfig = { ...mergedConfig, ...payload.slotMeta }
      }

      if (payload.taskData) {
        mergedConfig = { ...mergedConfig, ...payload.taskData }
        mergedConfig.strategy_name = payload.taskData.strategy_name
        mergedConfig.editing_task_id = payload.taskData.task_id
      } else if (payload.taskIndex !== undefined) {
        const existingTask = slot.tasks[payload.taskIndex]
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

      planAccountId =
        plan.params.exchange && plan.params.account
          ? `${plan.params.exchange}/${plan.params.account}`
          : null

      currentSlotContext.value = normalizeSlotContextTarget({
        planId,
        planType: plan.type,
        slotIndex: payload.slotIndex,
        taskIndex: payload.taskIndex,
        slotData: mergedConfig,
        planParams: plan.params,
        planAccountId,
        availableAccounts: [],
      })
    }

    if (currentSlotContext.value) {
      slotSelectedAccount.value = resolveSlotSelectedAccountId()
    }

    if (!currentSlotContext.value) return

    isConfiguringSlot.value = true
    nextTick(() => {
      scrollToTop()
    })
  }

  const handleConfirmSlotConfig = async (strategyPayload) => {
    if (isDispatching.value) return
    if (!currentSlotContext.value) return

    const normalizedCtx = normalizeSlotContextTarget(currentSlotContext.value, strategyPayload)
    currentSlotContext.value = normalizedCtx
    const { planId, slotIndex, taskIndex, onConfirm } = normalizedCtx
    const ctx = normalizedCtx
    const plan = localPlans.value.find((p) => p.plan_id === planId)
    const targetMeta = resolveConfigTargetMeta(ctx, strategyPayload)
    const targetTaskIndex = targetMeta.taskIndex
    const ctxSlotTask = findSlotTaskByConfigTarget(plan, slotIndex, targetMeta, taskIndex)
    if (isTrayFilledTask(ctx?.slotData) || isTrayFilledTask(ctxSlotTask)) {
      alert(getTrayFilledPlaceholderText())
      return
    }
    const resolvedTrayKind = targetMeta.kind
    const resolvedTaskIndex = targetTaskIndex
    const strategyPayloadWithTray = {
      ...strategyPayload,
      [TRAY_FIELD.slotIndex]: slotIndex,
      [TRAY_FIELD.taskIndex]: resolvedTaskIndex,
      [TRAY_FIELD.kind]: resolvedTrayKind,
    }
    const selectedAccountMeta = resolveSelectedAccountMeta(
      slotSelectedAccount.value || resolveSlotSelectedAccountId(),
    )
    if (selectedAccountMeta?.exchange && selectedAccountMeta?.account) {
      strategyPayloadWithTray.exchange = selectedAccountMeta.exchange
      strategyPayloadWithTray.account = selectedAccountMeta.account
      strategyPayloadWithTray.account_desc =
        selectedAccountMeta.account_desc ||
        strategyPayloadWithTray.account_desc ||
        selectedAccountMeta.account
    }
    if (typeof onConfirm === 'function') {
      isDispatching.value = true
      let optimisticStarted = false
      let optimisticTaskPayload = null
      let rollbackOptimisticTask = () => false
      try {
        optimisticTaskPayload = buildOptimisticDispatchPayload(
          strategyPayloadWithTray,
          selectedAccountMeta,
        )
        const startOptimisticTask = () => {
          if (optimisticStarted) return optimisticTaskPayload
          startOptimisticSlotTask(planId, slotIndex, targetTaskIndex, optimisticTaskPayload)
          closeSlotConfig()
          optimisticStarted = true
          return optimisticTaskPayload
        }
        const finalizeOptimisticTask = (finalConfig) => {
          if (optimisticStarted) {
            return finishOptimisticSlotTask(planId, slotIndex, targetTaskIndex, finalConfig)
          }
          return updateSlotTask(planId, slotIndex, targetTaskIndex, finalConfig)
        }
        rollbackOptimisticTask = () => {
          if (!optimisticStarted) return false
          return failOptimisticSlotTask(planId, slotIndex, targetTaskIndex, optimisticTaskPayload)
        }

        const confirmed = await onConfirm({
          strategyPayload: strategyPayloadWithTray,
          planId,
          slotIndex,
          taskIndex: targetTaskIndex,
          closeConfig: closeSlotConfig,
          optimisticTaskPayload,
          startOptimisticTask,
          finalizeOptimisticTask,
          rollbackOptimisticTask,
        })
        if (!confirmed) {
          rollbackOptimisticTask()
          return
        }
        rememberPlanLastConfirmedSubTaskPage(
          ctx?.planType || ctx?.planParams?.type || plan?.type || '',
          resolvedTrayKind,
          strategyPayloadWithTray?.strategy_name,
        )
      } catch (e) {
        rollbackOptimisticTask()
        console.error('Confirm Slot Error:', e)
      } finally {
        isDispatching.value = false
      }
      return
    }

    // 1. 如果计划已启动
    if (plan && (plan.status === 'RUNNING' || plan.status === 'PAUSED')) {
      const optimisticTaskPayload = buildOptimisticDispatchPayload(
        strategyPayloadWithTray,
        selectedAccountMeta,
      )
      isDispatching.value = true
      startOptimisticSlotTask(planId, slotIndex, targetTaskIndex, optimisticTaskPayload)
      closeSlotConfig()
      try {
        const existingTaskId = String(
          findSlotTaskByConfigTarget(plan, slotIndex, targetMeta, taskIndex)?.task_id ||
            strategyPayloadWithTray?.task_id ||
            '',
        ).trim()
        const nextTaskPayload = {
          ...strategyPayloadWithTray,
        }
        if (isFormalTaskId(existingTaskId)) {
          nextTaskPayload.task_id = existingTaskId
        } else if (!isFormalTaskId(nextTaskPayload.task_id)) {
          delete nextTaskPayload.task_id
        }

        const saveResult = await saveDraftChildConfig({
          planId,
          slotIndex,
          taskPayload: nextTaskPayload,
        })
        const finalTaskId = saveResult?.taskId || existingTaskId || nextTaskPayload.task_id
        if (!finalTaskId) {
          throw new Error('child task id missing')
        }
        const finalConfig = {
          ...strategyPayloadWithTray,
          ...selectedAccountMeta,
          task_id: finalTaskId,
          status: 'PENDING',
        }
        finishOptimisticSlotTask(planId, slotIndex, targetTaskIndex, finalConfig)
        rememberPlanLastConfirmedSubTaskPage(
          ctx?.planType || ctx?.planParams?.type || plan?.type || '',
          resolvedTrayKind,
          strategyPayloadWithTray?.strategy_name,
        )
      } catch (e) {
        failOptimisticSlotTask(planId, slotIndex, targetTaskIndex, optimisticTaskPayload)
        alert(tGlobal('plan.use_slot_configuration.dialog.failed_dispatch_task_param0', { p0: e.response?.data?.detail || e.message }))
      } finally {
        isDispatching.value = false
      }
    }
    // 2. 草稿计划：直接保存到后端，并立即拿真实 child id
    else {
      const optimisticTaskPayload = buildOptimisticDispatchPayload(
        strategyPayloadWithTray,
        selectedAccountMeta,
      )
      isDispatching.value = true
      startOptimisticSlotTask(planId, slotIndex, targetTaskIndex, optimisticTaskPayload)
      closeSlotConfig()
      try {
        const saveResult = await saveDraftChildConfig({
          planId,
          slotIndex,
          taskPayload: strategyPayloadWithTray,
        })
        const finalTaskId = saveResult?.taskId || strategyPayloadWithTray?.task_id
        if (!finalTaskId) {
          throw new Error('draft child task id missing')
        }
        finishOptimisticSlotTask(planId, slotIndex, targetTaskIndex, {
          ...strategyPayloadWithTray,
          ...selectedAccountMeta,
          task_id: finalTaskId,
        })
        rememberPlanLastConfirmedSubTaskPage(
          ctx?.planType || ctx?.planParams?.type || plan?.type || '',
          resolvedTrayKind,
          strategyPayloadWithTray?.strategy_name,
        )
      } catch (e) {
        failOptimisticSlotTask(planId, slotIndex, targetTaskIndex, optimisticTaskPayload)
        alert(tGlobal('plan.use_slot_configuration.dialog.failed_dispatch_task_param0', { p0: e.response?.data?.detail || e.message }))
      } finally {
        isDispatching.value = false
      }
    }
  }

  const handleCancelSlotConfig = () => {
    closeSlotConfig()
  }

  // ============================================================
  // 设置弹窗
  // ============================================================
  const handleOpenSettings = (plan) => {
    isSettingsModalOpen.value = false
    nextTick(() => {
      settingsPlanContext.value = plan
      isSettingsModalOpen.value = true
    })
  }

  const handleCloseSettings = () => {
    isSettingsModalOpen.value = false
    settingsPlanContext.value = null
  }

  // ============================================================
  // 导出
  // ============================================================
  return {
    isConfiguringSlot,
    currentSlotContext,
    activeSlotContext,
    isDispatching,
    slotSelectedAccount,
    activeAlertData,
    activeTaskCopyData,
    activePlanCopyData,
    currentView, // 暴露给外部使用 v-model 或 watch
    scrollToTop,
    handleCopyTask,
    handleCopyPlan,
    handleSlotAction,
    handleConfirmSlotConfig,
    handleCancelSlotConfig,
    isSettingsModalOpen,
    settingsPlanContext,
    handleOpenSettings,
    handleCloseSettings,
  }
}
