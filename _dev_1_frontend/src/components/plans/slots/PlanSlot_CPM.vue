<!-- src/components/plans/PlanSlot.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { computed, ref, watch } from 'vue'
import TaskCard from '@/components/tasks/TaskCard.vue'
import TaskCardAction_TwapForceFillRemaining from '@/components/strategies/taskCardActions/TaskCardAction_TwapForceFillRemaining.vue'
import { usePlanSubTaskPagePreferences } from '@/composables/user/usePlanSubTaskPagePreferences'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import {
  CPM_MODE,
  TRAY_FIELD,
  TRAY_KIND,
  getCpmTrayKind,
  getTaskTrayDebugText,
  getTrayPlaceholderDisplayText,
  isTrayFilledTask,
  normalizeCpmMode,
} from '@/composables/plan/usePlanStore'
import { useAutoAliasPreferences } from '@/composables/user/useAutoAliasPreferences'
import PlanSlotBase, {
  getTrayTaskIndex,
  isEditingPlaceholderByTrayIndex,
  SlotIconAdd,
  SlotIconLock,
  SlotIconRemove,
  useSlotExpandState,
  usePlanSlotTaskExpandState,
  useSlotCancelEmitter,
  useSlotEditingState,
  useUnlockHint,
} from '../base/Base_PlanSlot.vue'

// ===== Module: cpmSlot =====
// ===== Inputs =====
const props = defineProps({
  slotData: { type: Object, required: true },
  currencyUnit: { type: String, default: 'U' },
  isLast: Boolean,
  planId: { type: String, default: '' },
  activeContext: { type: Object, default: null },
  planType: { type: String, default: 'plan_both_CPM' },
  planParams: { type: Object, default: () => ({}) },
  isPlanTerminal: { type: Boolean, default: false },
  // CPM 相关
  isCpmFormulaConfirmed: { type: Boolean, default: false },
  isCpmAlertSlot: { type: Boolean, default: false },
  isCpmTriggerLocked: { type: Boolean, default: false },
  planStatus: { type: String, default: 'DRAFT' }, // 接收 Plan 的状态 (RUNNING, PAUSED, DRAFT)
  isPlanStopping: { type: Boolean, default: false },
  isOptimisticPlan: { type: Boolean, default: false },
})

// ===== Outputs =====
const emit = defineEmits([
  'lock-toggle',
  'add-task',
  'configure-slot',
  'cancel-task',
  'remove-task',
  'remove-slot',
  'update-slot-title', // 用于更新 Slot 别名
])

const { localPlans } = usePlanStore()
const { isPlanSlotAutoAliasEnabled } = useAutoAliasPreferences()

const { isExpanded, toggleExpand } = useSlotExpandState({
  storageKey: () => `slot_expand:${props.planId || props.planType}:slot:${props.slotData?.index}`,
})
const { expandedTaskIds, toggleTaskExpand, setTaskExpanded } = usePlanSlotTaskExpandState(props)
const cpmSlotGetAutoExpandedFillTaskIdsKey = () =>
  `cpm_slot_fill_auto_expand_once:${props.planId || props.planType}:slot:${props.slotData?.index}`
const cpmSlotReadAutoExpandedFillTaskIdsState = () => {
  try {
    const raw = localStorage.getItem(cpmSlotGetAutoExpandedFillTaskIdsKey())
    if (raw === null) return { ids: new Set(), hasStoredState: false }
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return { ids: new Set(), hasStoredState: true }
    const ids = parsed
      .map((id) => String(id ?? '').trim())
      .filter((id) => id.length > 0)
    return { ids: new Set(ids), hasStoredState: true }
  } catch {
    return { ids: new Set(), hasStoredState: false }
  }
}
const cpmSlotPersistAutoExpandedFillTaskIds = (idsSet) => {
  try {
    localStorage.setItem(
      cpmSlotGetAutoExpandedFillTaskIdsKey(),
      JSON.stringify(Array.from(idsSet)),
    )
  } catch {
    //
  }
}
const cpmSlotInitialAutoExpandedState = cpmSlotReadAutoExpandedFillTaskIdsState()
const autoExpandedFillTaskIds = ref(cpmSlotInitialAutoExpandedState.ids)
const hasAutoExpandedFillTaskIdsStored = ref(cpmSlotInitialAutoExpandedState.hasStoredState)
const { showUnlockHint, triggerUnlockHint } = useUnlockHint()
const { handleTaskCancel } = useSlotCancelEmitter(emit, {
  isLocked: () => props.slotData.isLocked,
  onLocked: triggerUnlockHint,
})
const { getTaskClasses } = useSlotEditingState(props)
const { resolvePlanSubTaskDefaultConfigPage } = usePlanSubTaskPagePreferences()

const isCpm = computed(() => props.planType === 'plan_both_CPM')
const isCpmMutationLocked = computed(() => props.isCpmTriggerLocked === true)
const cpmSlotPlanStoppingActive = computed(() => props.isPlanStopping)
const cpmSlotResolveDefaultAliasText = () => {
  if (props.isCpmAlertSlot) return ''
  return tGlobal('plan.plan_slot_cpm.tooltip.position_param0', { p0: props.slotData.index })
}
const cpmSlotShouldAutoSeedTitle = computed(
  () =>
    isCpm.value &&
    !props.isCpmAlertSlot &&
    isPlanSlotAutoAliasEnabled.value &&
    !String(props.slotData?.title || '').trim(),
)

// CPM 槽位标签显示逻辑
const slotLabel = computed(() => {
  if (props.isCpmAlertSlot) return tGlobal('plan.plan_slot_cpm.text.alarm_group')
  // 即使有 title，这里也只显示绝对序号
  return tGlobal('plan.plan_slot_cpm.tooltip.position_param0', { p0: props.slotData.index })
})

const manualPlaceholderText = computed(() => {
  if (props.isCpmAlertSlot) return tGlobal('plan.plan_slot_cpm.placeholder.click_configure_alerts')
  if (props.planParams?.cpmMode === 'OPEN') return tGlobal('plan.plan_slot_cpm.placeholder.click_configure_position_opening_task')
  return tGlobal('plan.plan_slot_cpm.placeholder.click_configure_closing_task')
})
const cpmSlotGetTrayDebugText = (task) => getTaskTrayDebugText(task)
const CPM_ALERT_TRAY_START_INDEX = 1
const CPM_TASK_TRAY_START_INDEX = 101
const CPM_DELETE_RECORD_STATUSES = new Set(['EMPTY', 'COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'])
const hasRequestedInitialPlaceholder = ref(false)
const cpmTrayKind = computed(() =>
  getCpmTrayKind(normalizeCpmMode(props.planParams?.cpmMode, CPM_MODE.CLOSE)),
)
const cpmSlotGetCpmTaskTrayIndex = (task, fallback = Number.NaN) => {
  return getTrayTaskIndex(task, TRAY_FIELD.taskIndex, fallback)
}
const cpmSlotIsEditingPlaceholder = (task) => {
  const expectedTrayKind = props.isCpmAlertSlot ? TRAY_KIND.CPM_ALERT : cpmTrayKind.value
  return isEditingPlaceholderByTrayIndex({
    activeContext: props.activeContext,
    planId: props.planId,
    slotIndex: props.slotData.index,
    task,
    trayTaskIndexField: TRAY_FIELD.taskIndex,
    trayKindField: TRAY_FIELD.kind,
    expectedTrayKind,
  })
}
const cpmSlotGetAlertRibbonIndex = (task, visualIndex) => {
  const trayIndex = cpmSlotGetCpmTaskTrayIndex(task, Number.NaN)
  if (Number.isFinite(trayIndex)) return trayIndex
  return CPM_ALERT_TRAY_START_INDEX + visualIndex
}
const cpmSlotShouldDeleteRecord = (task) =>
  CPM_DELETE_RECORD_STATUSES.has(String(task?.status || '').trim().toUpperCase())

const cpmSlotResolveCpmTrayIndex = (taskIndex, taskData = null) => {
  const defaultIndex = props.isCpmAlertSlot ? CPM_ALERT_TRAY_START_INDEX : CPM_TASK_TRAY_START_INDEX
  const fromTaskData =
    taskData?.params?.[TRAY_FIELD.taskIndex] ??
    taskData?.[TRAY_FIELD.taskIndex]
  const parsedFromTaskData = Number.parseInt(fromTaskData, 10)
  if (Number.isFinite(parsedFromTaskData)) return parsedFromTaskData

  if (taskIndex !== undefined && taskIndex !== null && taskIndex >= 0) {
    const indexedTask = props.slotData.tasks?.[taskIndex]
    const fromIndexedTask =
      indexedTask?.params?.[TRAY_FIELD.taskIndex] ??
      indexedTask?.[TRAY_FIELD.taskIndex]
    const parsedFromIndexedTask = Number.parseInt(fromIndexedTask, 10)
    if (Number.isFinite(parsedFromIndexedTask)) return parsedFromIndexedTask
  }

  return defaultIndex
}

const cpmSlotGetAllowedStrategies = (isAlertSlot, isOpenMode) => {
  if (isAlertSlot) return ['alert']
  if (!isOpenMode) return ['chase']
  return [
    'chase',
    'limit_in_exchange',
    'cond',
    'twap',
    'twbp',
    'trail',
    'btd',
    'flip',
    'strangle',
    'wick',
  ]
}

const cpmSlotBuildCpmSlotMeta = (taskIndex, taskData = null) => {
  const isAlertSlot = props.isCpmAlertSlot || props.slotData.index === 0
  const trayIndex = cpmSlotResolveCpmTrayIndex(taskIndex, taskData)
  const mode = props.planParams?.cpmMode || 'CLOSE'
  const title = props.slotData.title || tGlobal('plan.plan_slot_cpm.tooltip.position_param0', { p0: props.slotData.index })
  const isOpenMode = mode === 'OPEN'
  const defaultExecutionMode =
    props.planParams?.defaultExecutionMode === 'MARKET' ? 'MARKET' : 'LIMIT_CHASE'
  const defaultCloseSide = props.planParams?.direction === 'OPEN_LONG' ? 'SELL' : 'BUY'
  const defaultOpenSide = props.planParams?.direction === 'OPEN_LONG' ? 'BUY' : 'SELL'
  const cpmFuturesAction = isOpenMode ? 'OPEN' : 'CLOSE'
  const cpmFuturesSide = isOpenMode ? defaultOpenSide : defaultCloseSide
  const cpmSpotPmSide = isOpenMode ? 'BUY' : 'SELL'

  const allowedStrategies = cpmSlotGetAllowedStrategies(isAlertSlot, isOpenMode)
  const taskStrategyName = String(taskData?.strategy_name || '')
    .trim()
    .toLowerCase()
  const preferredStrategy = isAlertSlot
    ? 'alert'
    : allowedStrategies.includes(taskStrategyName)
      ? taskStrategyName
      : resolvePlanSubTaskDefaultConfigPage({
          planScopeKey: props.planType,
          trayKind: isAlertSlot ? TRAY_KIND.CPM_ALERT : cpmTrayKind.value,
          allowedStrategies,
          fallbackStrategy: 'chase',
        })
  const readOnlyFields = isAlertSlot
    ? ['expiry', 'isOnce', 'triggerFreq']
    : mode === 'OPEN'
      ? ['triggerPrice', 'triggerCondition', 'futuresAction']
      : ['triggerPrice', 'triggerCondition', 'futuresAction', 'orderMode']

  const configTitle = isAlertSlot
    ? tGlobal('plan.plan_slot_cpm.tooltip.is_alert_slot', { p0: trayIndex })
    : tGlobal('plan.plan_slot_cpm.tooltip.configure_task_param0', { p0: title })

  const headerRows = isAlertSlot
    ? []
    : [{ label: tGlobal('plan.plan_slot_cpm.tooltip.model'), value: mode === 'OPEN' ? tGlobal('plan.plan_slot_cpm.tooltip.joint_opening') : tGlobal('plan.plan_slot_cpm.tooltip.joint_closing') }]

  return {
    ...(isAlertSlot
      ? {
          strategy_name: 'alert',
          expiry: 'FOREVER',
          triggerFreq: 1,
          isOnce: true,
        }
      : {
          strategy_name: preferredStrategy,
          futuresAction: cpmFuturesAction,
          futuresSide: cpmFuturesSide,
          spotSide: cpmSpotPmSide,
          side: cpmSpotPmSide,
          executionMode: defaultExecutionMode,
          orderMode: isOpenMode ? 'BY_QUOTE' : 'BY_BASE',
        }),
    _configTitle: configTitle,
    _headerMeta: {
      mode: headerRows.length > 0 ? 'BASIC' : 'NONE',
      rows: headerRows,
    },
    _preferredStrategy: preferredStrategy,
    _allowedStrategies: allowedStrategies,
    _readOnlyFields: [...readOnlyFields, 'instant'],
    instant: false,
    _cpmEmbeddedLockContext: isAlertSlot ? 'ALERT_SLOT' : 'TASK_SLOT',
    _cpmMode: mode,
    _cpmFuturesAction: cpmFuturesAction,
    _cpmFuturesSide: cpmFuturesSide,
    _cpmSpotPmSide: cpmSpotPmSide,
    _cpmTriggerType: props.planParams?.cpmTriggerType || 'PNL',
    _allowManualEntry: false,
    _trayMeta: {
      [TRAY_FIELD.slotIndex]: props.slotData.index,
      [TRAY_FIELD.taskIndex]: trayIndex,
      [TRAY_FIELD.kind]: isAlertSlot ? TRAY_KIND.CPM_ALERT : cpmTrayKind.value,
    },
    [TRAY_FIELD.slotIndex]: props.slotData.index,
    [TRAY_FIELD.taskIndex]: trayIndex,
    [TRAY_FIELD.kind]: isAlertSlot ? TRAY_KIND.CPM_ALERT : cpmTrayKind.value,
  }
}

// ============================================================
//  CPM 通用逻辑
// ============================================================

const sortedAllTasks = computed(() => {
  const tasks = props.slotData.tasks || []
  if (tasks.length === 0) {
    if (props.slotData?._allowEmpty) return []
    if (!props.isCpmAlertSlot) return []
    return [{
      task_id: `placeholder_${props.slotData.index}`,
      status: 'EMPTY',
      isPlaceholder: true,
      strategy_name: props.isCpmAlertSlot ? 'alert' : 'placeholder',
      params: {
        [TRAY_FIELD.slotIndex]: props.slotData.index,
        [TRAY_FIELD.taskIndex]: props.isCpmAlertSlot
          ? CPM_ALERT_TRAY_START_INDEX
          : CPM_TASK_TRAY_START_INDEX,
        [TRAY_FIELD.kind]: props.isCpmAlertSlot ? TRAY_KIND.CPM_ALERT : cpmTrayKind.value,
      },
    }]
  }
  return [...tasks]
})

watch(
  () =>
    sortedAllTasks.value
      .filter((task) => !task?.isPlaceholder && !!task?.params?._is_automated && !!task?.task_id)
      .map((task) => String(task.task_id)),
  (taskIds, prevTaskIds) => {
    if (!hasAutoExpandedFillTaskIdsStored.value && prevTaskIds === undefined) {
      for (const taskId of taskIds) {
        if (!autoExpandedFillTaskIds.value.has(taskId)) {
          setTaskExpanded(taskId, true)
          autoExpandedFillTaskIds.value.add(taskId)
        }
      }
      cpmSlotPersistAutoExpandedFillTaskIds(autoExpandedFillTaskIds.value)
      hasAutoExpandedFillTaskIdsStored.value = true
      return
    }

    let changed = false
    // 仅首次自动展开一键填充生成的任务卡，避免覆盖用户后续手动折叠
    for (const taskId of taskIds) {
      if (!autoExpandedFillTaskIds.value.has(taskId)) {
        setTaskExpanded(taskId, true)
        autoExpandedFillTaskIds.value.add(taskId)
        changed = true
      }
    }

    if (changed) {
      cpmSlotPersistAutoExpandedFillTaskIds(autoExpandedFillTaskIds.value)
      hasAutoExpandedFillTaskIdsStored.value = true
    }
  },
  { immediate: true },
)

watch(
  () => [
    props.slotData?.tasks?.length || 0,
    !!props.slotData?._allowEmpty,
    props.isPlanTerminal,
    props.isCpmAlertSlot,
    props.slotData?.index,
    props.isCpmTriggerLocked,
  ],
  ([taskCount, allowEmpty, isTerminal, isAlertSlot, _slotIndex, isTriggerLocked]) => {
    if (isTerminal || allowEmpty || isAlertSlot || taskCount > 0 || isTriggerLocked) {
      hasRequestedInitialPlaceholder.value = false
      return
    }
    if (hasRequestedInitialPlaceholder.value) return
    hasRequestedInitialPlaceholder.value = true
    emit('add-task', {
      slotIndex: props.slotData.index,
      trayKind: cpmTrayKind.value,
      placeholderStrategy: 'placeholder',
      minTaskIndex: CPM_TASK_TRAY_START_INDEX,
      bootstrapCount: 1,
    })
  },
  { immediate: true },
)

watch(
  [cpmSlotShouldAutoSeedTitle, () => props.slotData.index],
  ([shouldSeed]) => {
    if (!shouldSeed) return
    const title = cpmSlotResolveDefaultAliasText()
    if (!String(title || '').trim()) return
    emit('update-slot-title', {
      slotIndex: props.slotData.index,
      title,
    })
  },
  { immediate: true },
)

const cpmSlotHandleAddTask = () => {
  if (props.isPlanTerminal) return
  if (isCpmMutationLocked.value) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }

  emit('add-task', {
    slotIndex: props.slotData.index,
    trayKind: props.isCpmAlertSlot ? TRAY_KIND.CPM_ALERT : cpmTrayKind.value,
    placeholderStrategy: props.isCpmAlertSlot ? 'alert' : 'placeholder',
    minTaskIndex: props.isCpmAlertSlot ? CPM_ALERT_TRAY_START_INDEX : CPM_TASK_TRAY_START_INDEX,
    bootstrapCount: 1,
  })
}

const cpmSlotHandleLock = () => emit('lock-toggle', props.slotData.index)

const cpmSlotHandleBodyClick = (task) => {
  if (props.isPlanTerminal) return
  if (props.isOptimisticPlan) return
  if (isTrayFilledTask(task)) return
  if (isCpmMutationLocked.value) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }

  const realIndex = props.slotData.tasks.findIndex((t) => t.task_id === task.task_id)
  const taskIndex = realIndex === -1 ? undefined : realIndex

  if (task.isPlaceholder) {
    emit('configure-slot', {
      slotIndex: props.slotData.index,
      taskIndex,
      taskData: task,
      slotMeta: cpmSlotBuildCpmSlotMeta(taskIndex, task),
    })
  }
}

const cpmSlotHandleRemoveTask = async (task) => {
  if (props.isPlanTerminal) return
  if (isTrayFilledTask(task)) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }

  // CPM 警报组删除逻辑：非草稿实任务只发取消意图，暂停和公式清理由后端统一处理。
  if (props.isCpmAlertSlot) {
    // 警报组现在按 task index(_ti) 作为稳定编号，不再根据视觉位置判断“位移”。
    // 只有删除“实意警报任务”时，才需要重置公式确认状态。
    if (!task.isPlaceholder) {
      if (props.planStatus !== 'DRAFT') {
        const realIndex = props.slotData.tasks.findIndex((t) => t === task || t.task_id === task.task_id)
        if (cpmSlotShouldDeleteRecord(task)) {
          if (realIndex !== -1) {
            emit('remove-task', { slotIndex: props.slotData.index, taskIndex: realIndex })
          }
          return
        }

        const msg =
          tGlobal('plan.plan_slot_cpm.placeholder.deleting_alert_task_affect_existing_formula_matches') +
          tGlobal('plan.plan_slot_cpm.placeholder.system_following') +
          tGlobal('plan.plan_slot_cpm.placeholder.forced_suspension_strategy') +
          tGlobal('plan.plan_slot_cpm.placeholder.clear_formula_needs_reconfigured_according_task_number') +
          tGlobal('plan.plan_slot_cpm.text.sure_want_continue')

        if (!confirm(msg)) return

        emit('cancel-task', task.task_id)
        return
      } else {
        const targetPlan = localPlans.value.find((p) => p.plan_id === props.planId)

        if (targetPlan) {
          if (targetPlan.params.cpmFormula || targetPlan.plan_state?.formula_confirmed) {
            if (!confirm(tGlobal('plan.plan_slot_cpm.dialog.deleting_alarm_task_clear_current_formula_cancel_confirmation_status_continue'))) return
          }

          targetPlan.params.cpmFormula = ''
          if (targetPlan.plan_state) targetPlan.plan_state.formula_confirmed = false
        }
      }
    }
  }

  const realIndex = props.slotData.tasks.findIndex((t) => t === task || t.task_id === task.task_id)
  if (realIndex !== -1) {
    emit('remove-task', { slotIndex: props.slotData.index, taskIndex: realIndex })
  }
}

const cpmSlotHandleRemoveSlot = () => {
  if (props.isPlanTerminal) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }
  emit('remove-slot', { slotIndex: props.slotData.index })
}

const isSlotEmpty = computed(() => {
  if (!props.slotData.tasks || props.slotData.tasks.length === 0) return true
  // 只要有一个是非 placeholder 的实任务，就不算空
  return props.slotData.tasks.every((t) => t.isPlaceholder)
})
</script>

<template>
  <PlanSlotBase
    :isLocked="slotData.isLocked"
    :isExpanded="isExpanded"
    :isPlanTerminal="isPlanTerminal"
    :headerClass="{ 'alert-group-header': isCpmAlertSlot }"
    :aliasEnabled="isCpm && !isCpmAlertSlot"
    :aliasTitle="slotData.title || ''"
    :aliasSlotIndex="slotData.index"
    @toggle-expand="toggleExpand"
    @update-slot-title="emit('update-slot-title', $event)"
  >
    <template #header-left>
      <span class="slot-index">{{ slotLabel }}</span>
    </template>
    <template #header-right>
      <span v-if="slotData.title" class="slot-title-tag">{{ slotData.title }}</span>
    </template>

    <template #action-lock>
      <button class="slot-action-btn slot-action-btn--lock lock-btn" @click.stop="cpmSlotHandleLock">
        <SlotIconLock :locked="slotData.isLocked" />
        <div v-if="showUnlockHint" class="slot-unlock-hint-bubble">{{ $t('plan.plan_slot_cpm.text.unlock_position_first') }}</div>
      </button>
    </template>

    <template #action-add>
      <button
        v-if="!slotData.isLocked && !isPlanTerminal"
        class="slot-action-btn slot-action-btn--add add-btn"
        @click.stop="cpmSlotHandleAddTask"
        :disabled="isCpmMutationLocked"
        :class="{ 'disabled-btn': isCpmMutationLocked }"
        :title="
          isCpmMutationLocked
            ? $t('plan.plan_slot_cpm.text.joint_execution_triggered_cannot_add_or_configure_subtasks')
            : isCpmAlertSlot && isCpmFormulaConfirmed
            ? $t('plan.plan_slot_cpm.text.is_cpm_formula_confirmed')
            : $t('plan.plan_slot_cpm.text.add_task')
        "
      >
        <SlotIconAdd />
      </button>
    </template>

    <template #action-remove-slot>
      <button
        v-if="isCpm && !isCpmAlertSlot && isSlotEmpty && props.isLast"
        class="slot-action-btn slot-action-btn--remove remove-slot-btn"
        @click.stop="cpmSlotHandleRemoveSlot"
      >
        <SlotIconRemove />
      </button>
    </template>

    <!-- Manual Tasks Area (CPM) -->
    <div v-if="sortedAllTasks.length > 0" class="manual-tasks-area">
      <template v-for="(task, i) in sortedAllTasks" :key="task._ui_key || task.task_id || i">
        <!-- 修改开始：增加外层容器以支持 CPM 色带 -->
        <div class="manual-task-row">
          <!-- CPM 警报组灰色色带：显示稳定 task index(_ti) -->
          <div v-if="isCpmAlertSlot" class="ribbon-strip ribbon-gray">
            {{ cpmSlotGetAlertRibbonIndex(task, i) }}
          </div>

          <!-- 内容区域 (如果有色带，添加 has-ribbon 类以增加左内边距) -->
          <div class="manual-task-content" :class="{ 'has-ribbon': isCpmAlertSlot }">
            <div
              v-if="task.isPlaceholder"
              class="empty-slot-hint"
              :class="{
                'editing-glow': cpmSlotIsEditingPlaceholder(task),
                'disabled-placeholder': isCpmMutationLocked || isOptimisticPlan || isTrayFilledTask(task),
              }"
              :title="
                isTrayFilledTask(task)
                  ? getTrayPlaceholderDisplayText(task, manualPlaceholderText)
                  : isOptimisticPlan
                  ? $t('plan.plan_slot_scaled.text.wait_backend_create_then_configure')
                  : isCpmMutationLocked
                  ? $t('plan.plan_slot_cpm.text.joint_execution_triggered_cannot_add_or_configure_subtasks')
                  : ''
              "
              :style="isCpmMutationLocked || isOptimisticPlan || isTrayFilledTask(task) ? 'pointer-events: none;' : ''"
              :data-tray-debug="cpmSlotGetTrayDebugText(task)"
              @click="cpmSlotHandleBodyClick(task)"
            >
              <span>{{ getTrayPlaceholderDisplayText(task, manualPlaceholderText) }}</span>

              <!-- CPM 警报组如果公式已确认，禁止显示删除按钮 -->
              <!-- 始终显示删除按钮，不再判断 isCpmFormulaConfirmed 或 RUNNING -->
              <button v-if="!isTrayFilledTask(task)" class="remove-placeholder-btn" @click.stop="cpmSlotHandleRemoveTask(task)">
                <!-- 修改结束 -->
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  width="12"
                  height="12"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                >
                  <polyline points="3 6 5 6 21 6"></polyline>
                  <path
                    d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"
                  ></path>
                </svg>
              </button>
            </div>
            <TaskCard
              v-else
              :task="task"
              :class="getTaskClasses(task)"
              :isExpanded="expandedTaskIds.has(task.task_id)"
              :allowDelete="false"
              :isSubSlot="true"
              :isCpmAlertTask="isCpmAlertSlot"
              :force-cancelling-active="cpmSlotPlanStoppingActive"
              @toggle-expand="toggleTaskExpand"
              @cancel-task="handleTaskCancel"
              @delete-entry="cpmSlotHandleRemoveTask"
            >
              <template #header-right-actions>
                <TaskCardAction_TwapForceFillRemaining :task="task" />
              </template>
            </TaskCard>
          </div>
        </div>
        <!-- 修改结束 -->
      </template>
    </div>
  </PlanSlotBase>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';
</style>
