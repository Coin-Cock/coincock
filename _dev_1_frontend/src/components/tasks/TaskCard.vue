<!-- src/components/TaskCard.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { isWebhookTask, webhookAliasError, webhookText } from '@/components/strategies/alert/objects/webhook/webhookDisplay'
import { computed, ref, onMounted, onUnmounted, watch } from 'vue'
import { getStatusClass } from '@/components/tasks/TaskCard.helpers'
import { getProcessStatusLabel } from '@/utils/processStatusLabel'
import { collectTaskCardLinkedAlertIds } from '@/components/strategies/shared/taskCardLinkedAlertIds'
import { TRAY_KIND } from '@/composables/plan/usePlanStore'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'
import { parseCompositeDirectAlertIdsFromTask } from '@/components/strategies/shared/alertCompositeTaskRefs'
import TaskCard_Banners from '@/components/tasks/TaskCard_Parts/TaskCard_Banners.vue'
import TaskCard_BasicInfo from '@/components/tasks/TaskCard_Parts/TaskCard_BasicInfo.vue'
import TaskCard_ProgressBar from '@/components/tasks/TaskCard_Parts/TaskCard_ProgressBar.vue'
import TaskCard_Header from '@/components/tasks/TaskCard_Parts/TaskCard_Header.vue'
import TaskCard_ThumbnailInfo from '@/components/tasks/TaskCard_Parts/TaskCard_ThumbnailInfo.vue'
import CloseAllThumbnail from '@/components/strategies/closeall/CloseAllThumbnail.vue'
import TaskCard_StrategyDetails from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails.vue'
import TaskCard_TimeInfo from '@/components/tasks/TaskCard_Parts/TaskCard_TimeInfo.vue'
import TaskCardAction_AlertNotificationToggles from '@/components/strategies/taskCardActions/TaskCardAction_AlertNotificationToggles.vue'
import { getDisplayRecordId } from '@/utils/recordId'
import { TASK_CARD_HIGHLIGHT_EVENT } from '@/utils/taskCardHighlight'
import {
  getPmMarketTypeTagText,
  getPmTaskMarketParts,
  isPredictionMarketTask,
} from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_PM.helpers'

const props = defineProps({
  task: { type: Object, required: true },
  isExpanded: { type: Boolean, default: false },
  allTasks: { type: Object, default: () => ({}) },
  isSubSlot: { type: Boolean, default: false },
  allowDelete: { type: Boolean, default: false },
  isPinned: { type: Boolean, default: false },
  taskAlias: { type: String, default: '' },
  taskAliasOverrideActive: { type: Boolean, default: false },
  isCpmAlertTask: { type: Boolean, default: false },
  hideAlertCopy: { type: Boolean, default: false },
  isThumbnail: { type: Boolean, default: false },
  isFiveTileColumns: { type: Boolean, default: false },
  forceCancellingActive: { type: Boolean, default: false },
})

const emit = defineEmits([
  'toggle-expand',
  'cancel-task',
  'pause-task',
  'copy-task',
  'delete-entry',
  'toggle-pin',
  'update-alias',
])
const TASK_CARD_EMPTY_TASKS = Object.freeze({})
const TASK_THUMBNAIL_COMPONENTS = { closeall: CloseAllThumbnail }

const showAliasInput = ref(false)
const aliasInputValue = ref('')
const localTaskAliasMap = ref({})
const TASK_ALIAS_STORAGE_KEY = 'task_aliases'
const highlightedTaskId = ref('')
const highlightedTaskTone = ref('')
const linkedHighlightedTaskIds = ref(new Set())
const TASK_CARD_LINKED_ALERT_HIGHLIGHT_EVENT = 'trade-task-card-linked-alert-highlight'

const handleCancel = (e) => emit('cancel-task', props.task.task_id, e)
const handlePause = (e) => emit('pause-task', props.task, e)
const handleCopy = (e) => emit('copy-task', props.task, e)
const handleExpand = () => emit('toggle-expand', props.task.task_id)
const handleDeleteEntry = (e) => emit('delete-entry', props.task, e)

const handlePinClick = () => emit('toggle-pin', props.task.task_id)

const getLocalAliasMap = () => {
  try {
    const raw = localStorage.getItem(TASK_ALIAS_STORAGE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

const setLocalAliasMap = (nextMap) => {
  localTaskAliasMap.value = nextMap
  try {
    localStorage.setItem(TASK_ALIAS_STORAGE_KEY, JSON.stringify(nextMap))
  } catch {
    //
  }
}

const normalizeText = (value) => String(value ?? '').trim()
const isOptimisticTaskCard = computed(() =>
  Boolean(
    props.task?.is_optimistic ||
      props.task?._is_frontend_optimistic_task ||
      props.task?._is_optimistic_slot_task,
  ),
)

const getTaskMarketType = (params) =>
  String(params?.marketType || params?.market_type || 'FUTURES')
    .trim()
    .toUpperCase()

const getPairParts = (params) => {
  const rawSymbol = normalizeText(params?.symbol)
  let quote = normalizeText(params?.quote_currency).toUpperCase()
  if (!rawSymbol) return { base: '--', quote }

  const splitParts = rawSymbol.split(/[/-]/).filter(Boolean)
  let base = rawSymbol
  if (splitParts.length >= 2) {
    base = splitParts[0]
    if (!quote) quote = String(splitParts[1] || '').toUpperCase()
  } else if (quote) {
    const symbolUpper = rawSymbol.toUpperCase()
    if (symbolUpper.endsWith(quote) && rawSymbol.length > quote.length) {
      base = rawSymbol.slice(0, rawSymbol.length - quote.length)
    }
  }
  return { base: base || '--', quote }
}

const getPairDisplay = (params) => {
  const { base, quote } = getPairParts(params)
  if (!base || base === '--') return ''
  if (!quote) return base
  const separator = getTaskMarketType(params) === 'SPOT' ? '/' : '-'
  return `${base}${separator}${quote}`
}

const splitAliasByFullSymbol = (aliasText, symbolBaseText, enableHit = false) => {
  const alias = String(aliasText || '')
  const symbolBase = String(symbolBaseText || '').trim()
  if (!alias) return []
  if (!enableHit || !symbolBase || symbolBase === '--') return [{ text: alias, hit: false }]

  const aliasUpper = alias.toUpperCase()
  const symbolUpper = symbolBase.toUpperCase()
  const segments = []
  let cursor = 0

  while (cursor < alias.length) {
    const hitIndex = aliasUpper.indexOf(symbolUpper, cursor)
    if (hitIndex < 0) break

    if (hitIndex > cursor) {
      segments.push({ text: alias.slice(cursor, hitIndex), hit: false })
    }

    const hitEnd = hitIndex + symbolBase.length
    segments.push({ text: alias.slice(hitIndex, hitEnd), hit: true })
    cursor = hitEnd
  }

  if (cursor < alias.length) {
    segments.push({ text: alias.slice(cursor), hit: false })
  }

  return segments.length ? segments : [{ text: alias, hit: false }]
}

const effectiveTaskAlias = computed(() => {
  if (isOptimisticTaskCard.value) return ''

  const suppressAlertDefaultAlias = (aliasText) => {
    const normalizedAlias = String(aliasText || '').trim()
    if (!normalizedAlias) return ''
    if (props.task?.strategy_name !== 'alert') return normalizedAlias

    const defaultAlertAlias = getPairDisplay(props.task?.params)
    if (!defaultAlertAlias) return normalizedAlias
    if (!isWebhookTask(props.task) && normalizedAlias.toUpperCase() === defaultAlertAlias.toUpperCase()) return ''
    return normalizedAlias
  }

  const aliasFromParent = suppressAlertDefaultAlias(props.taskAlias)
  if (aliasFromParent) return aliasFromParent
  if (props.taskAliasOverrideActive) return ''
  const taskId = String(props.task?.task_id || '').trim()
  if (!taskId) return ''
  const aliasFromLocal = suppressAlertDefaultAlias(localTaskAliasMap.value?.[taskId])
  if (aliasFromLocal) return aliasFromLocal
  return suppressAlertDefaultAlias(props.task?.params?.taskAlias)
})

const isSpotTask = computed(() => getTaskMarketType(props.task?.params) === 'SPOT')
const isPmTask = computed(() => isPredictionMarketTask(props.task))

const taskPairParts = computed(() =>
  isPmTask.value ? getPmTaskMarketParts(props.task) : getPairParts(props.task?.params),
)

const taskPairSeparator = computed(() => (isPmTask.value ? '' : isSpotTask.value ? '/' : '-'))

const taskMarketTagText = computed(() =>
  isPmTask.value
    ? getPmMarketTypeTagText()
    : isSpotTask.value
      ? tGlobal('ui.task_card.text.spot')
      : tGlobal('ui.task_card.text.futures'),
)
const taskPairLabelKey = computed(() =>
  isPmTask.value ? 'ui.task_card.text.specific_market' : 'ui.task_card.text.trading_pair',
)

const taskPairBaseClass = computed(() =>
  isSpotTask.value && taskPairParts.value.base !== '--' ? 'spot-symbol-hit' : '',
)

const shouldShowBasicInfo = computed(
  () => !isPmTask.value && !['controlprocess', 'closeall'].includes(String(props.task?.strategy_name || '').trim()),
)
const shouldShowAlertDrawerNotificationToggles = computed(
  () =>
    String(props.task?.strategy_name || '').trim() === 'alert' &&
    !props.isSubSlot &&
    !isCancellingActive.value &&
    !TASK_TERMINAL_STATUSES.has(String(props.task?.status || '').toUpperCase()),
)

const effectiveAliasSegments = computed(() =>
  splitAliasByFullSymbol(effectiveTaskAlias.value, taskPairParts.value.base, isSpotTask.value),
)

const handleAliasClick = () => {
  showAliasInput.value = true
  aliasInputValue.value = effectiveTaskAlias.value
}

const saveAlias = () => {
  const taskId = String(props.task?.task_id || '').trim()
  const alias = String(aliasInputValue.value || '').trim()
  if (isWebhookTask(props.task) && webhookAliasError(alias)) {
    alert(webhookText('task_nickname_required'))
    return
  }
  const nextMap = { ...localTaskAliasMap.value }
  if (taskId) {
    if (alias) nextMap[taskId] = alias
    else delete nextMap[taskId]
    setLocalAliasMap(nextMap)
  }
  emit('update-alias', { taskId: props.task.task_id, alias })
  showAliasInput.value = false
}

const closeAliasInput = () => {
  showAliasInput.value = false
  aliasInputValue.value = effectiveTaskAlias.value
}

const TASK_TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL'])
const TASK_CANCELLING_STATUSES = new Set(['CANCELLING', 'CANCELING'])
const normalizeTaskStatus = (status) => String(status || '').toUpperCase()

const isCpmAlertTrayTask = computed(() => props.task?.params?._tk === TRAY_KIND.CPM_ALERT)
const { isTaskCancelling, clearTaskCancelling, getCancellingText } = useCancellingStatus()
const isCancellingActive = computed(() => {
  const taskId = props.task?.task_id
  const status = normalizeTaskStatus(props.task?.status)
  const cancelling =
    props.forceCancellingActive || TASK_CANCELLING_STATUSES.has(status) || isTaskCancelling(taskId)
  return cancelling && !TASK_TERMINAL_STATUSES.has(status)
})

const statusClass = computed(() => {
  if (isCancellingActive.value) {
    return 'cancelling'
  }
  return getStatusClass(props.task?.status)
})

const statusText = computed(() => {
  const status = normalizeTaskStatus(props.task?.status)
  if (isCancellingActive.value) {
    return getCancellingText()
  }
  return getProcessStatusLabel(status) || status
})

watch(
  () => props.task?.status,
  (status) => {
    if (TASK_TERMINAL_STATUSES.has(normalizeTaskStatus(status))) {
      clearTaskCancelling(props.task?.task_id)
    }
  },
  { immediate: true },
)

// [修改] 增加 Wick 的颜色判断逻辑
const directionClass = computed(() => {
  const t = props.task
  if (!t || !t.params) return ''
  if (t.strategy_name === 'break_even')
    return t.params.closeSide === 'LONG' ? 'is-short' : 'is-long'

  /* 修改开始: Wick 颜色逻辑 */
  if (t.strategy_name === 'wick') {
    // DIP (下跌接针) -> 接多 -> 绿色
    // PUMP (上涨接针) -> 接空 -> 红色
    const sc = t.params.scenario
    return sc === 'DIP' || sc === 'DOWN' ? 'is-long' : 'is-short'
  }
  /* 修改结束 */

  return t.params.side === 'BUY' ? 'is-long' : t.params.side === 'SELL' ? 'is-short' : ''
})

const isSignalLocked = computed(() => {
  const t = props.task
  if (t.strategy_name !== 'signal' || t.status !== 'PAUSED') return false
  const target = props.allTasks[t.params?.targetTaskId]
  return target && target.status === 'PAUSED'
})

const alertCompositeChildLockInfo = computed(() => {
  if (String(props.task?.strategy_name || '').trim() !== 'alert') {
    return { locked: false, parentTaskId: '', parentDisplayId: '' }
  }

  const taskId = normalizeText(props.task?.task_id).toLowerCase()
  if (!taskId) {
    return { locked: false, parentTaskId: '', parentDisplayId: '' }
  }

  for (const [candidateTaskId, candidateTask] of Object.entries(props.allTasks || {})) {
    const normalizedCandidateTaskId = normalizeText(candidateTaskId).toLowerCase()
    if (!normalizedCandidateTaskId || normalizedCandidateTaskId === taskId) continue
    if (!candidateTask || String(candidateTask.strategy_name || '').trim() !== 'alert')
      continue
    if (TASK_TERMINAL_STATUSES.has(String(candidateTask.status || '').toUpperCase())) continue
    if (!parseCompositeDirectAlertIdsFromTask(candidateTask).includes(taskId)) continue

    const parentTaskId = normalizeText(candidateTask.task_id || candidateTaskId).toLowerCase()
    return {
      locked: true,
      parentTaskId,
      parentDisplayId: getDisplayRecordId(parentTaskId),
    }
  }

  return { locked: false, parentTaskId: '', parentDisplayId: '' }
})

const isAlertCompositeChildControlLocked = computed(() => alertCompositeChildLockInfo.value.locked)

const alertCompositeChildControlLockTooltip = computed(() => {
  if (!isAlertCompositeChildControlLocked.value) return ''
  return tGlobal('ui.task_card.tooltip.locked_by_composite_alert_param0', {
    p0: alertCompositeChildLockInfo.value.parentDisplayId || '-----',
  })
})

const getFlipParamSummary = (task) => {
  if (task.strategy_name !== 'flip') return ''
  const p = task.params
  const parts = []
  if (p.forwardBeMethod && p.forwardBeMethod !== 'NONE' && p.forwardBeRoi)
    parts.push(tGlobal('ui.task_card.text.zhengbao_param0', { p0: p.forwardBeRoi }))
  if (p.reverseBeMethod && p.reverseBeMethod !== 'NONE' && p.reverseBeRoi)
    parts.push(tGlobal('ui.task_card.text.anti_guarantee_param0', { p0: p.reverseBeRoi }))
  if (p.reverseStopMethod && p.reverseStopMethod !== 'NONE' && p.reverseStopPrice) {
    parts.push(tGlobal('ui.task_card.text.inverse_loss_price_param0', { p0: p.reverseStopPrice }))
  }
  return parts.join(' ')
}

const showPostFactoHint = computed(() => Boolean(props.task?.showPostFactoHint))
const detailAllTasks = computed(() => {
  const strategyName = String(props.task?.strategy_name || '').trim()
  return ['alert', 'signal'].includes(strategyName) ? props.allTasks : TASK_CARD_EMPTY_TASKS
})

const isExternallyHighlighted = computed(
  () => String(props.task?.task_id || '').trim() !== '' && highlightedTaskId.value === String(props.task?.task_id || '').trim(),
)
const isExternallyHighlightedCyan = computed(
  () => isExternallyHighlighted.value && highlightedTaskTone.value === 'cyan',
)
const isExternallyHighlightedGold = computed(
  () => isExternallyHighlighted.value && highlightedTaskTone.value !== 'cyan',
)
const taskCardLinkedAlertIds = computed(() => collectTaskCardLinkedAlertIds(props.task))
const isLinkedAlertHighlighted = computed(() => {
  const taskId = String(props.task?.task_id || '').trim()
  if (!taskId) return false
  return linkedHighlightedTaskIds.value.has(taskId)
})

const handleTaskCardHighlight = (event) => {
  highlightedTaskId.value = String(event?.detail?.taskId || '').trim()
  highlightedTaskTone.value = String(event?.detail?.tone || '').trim()
}

const handleTaskCardLinkedAlertHighlight = (event) => {
  const linkedAlertIds = Array.isArray(event?.detail?.linkedAlertIds)
    ? event.detail.linkedAlertIds
    : []
  linkedHighlightedTaskIds.value = new Set(
    linkedAlertIds
      .map((taskId) => String(taskId || '').trim())
      .filter((taskId) => taskId.length > 0),
  )
}

const dispatchTaskCardLinkedAlertHighlight = (linkedAlertIds = []) => {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent(TASK_CARD_LINKED_ALERT_HIGHLIGHT_EVENT, {
      detail: {
        linkedAlertIds: (Array.isArray(linkedAlertIds) ? linkedAlertIds : [])
          .map((taskId) => String(taskId || '').trim())
          .filter((taskId) => taskId.length > 0),
      },
    }),
  )
}

const handleCardMouseEnter = () => {
  if (taskCardLinkedAlertIds.value.length <= 0) return
  dispatchTaskCardLinkedAlertHighlight(taskCardLinkedAlertIds.value)
}

const handleCardMouseLeave = () => {
  if (taskCardLinkedAlertIds.value.length <= 0) return
  dispatchTaskCardLinkedAlertHighlight([])
}

onMounted(() => {
  localTaskAliasMap.value = getLocalAliasMap()
  if (typeof window !== 'undefined') {
    window.addEventListener(TASK_CARD_HIGHLIGHT_EVENT, handleTaskCardHighlight)
    window.addEventListener(
      TASK_CARD_LINKED_ALERT_HIGHLIGHT_EVENT,
      handleTaskCardLinkedAlertHighlight,
    )
  }
})

onUnmounted(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener(TASK_CARD_HIGHLIGHT_EVENT, handleTaskCardHighlight)
    window.removeEventListener(
      TASK_CARD_LINKED_ALERT_HIGHLIGHT_EVENT,
      handleTaskCardLinkedAlertHighlight,
    )
  }
})
</script>

<template>
  <div
    class="card"
    :class="[
      {
        collapsed: !isExpanded,
        'sub-slot-card': isSubSlot,
        'has-alias-popup': showAliasInput,
        'has-alert-tooltip': task.strategy_name === 'alert' && !isExpanded && !isThumbnail,
        'is-thumbnail-card': isThumbnail,
        'linked-highlight': isLinkedAlertHighlighted,
        'linked-highlight-gold': isExternallyHighlightedGold,
        'linked-highlight-cyan': isExternallyHighlightedCyan,
        'task-card-fading-out': !!task._is_optimistic_slot_task_failing,
      },
      task.strategy_name === 'alert' ? 'is-alert' : '',
      directionClass,
    ]"
    @mouseenter="handleCardMouseEnter"
    @mouseleave="handleCardMouseLeave"
  >
    <TaskCard_Header
      :task="task"
      :is-sub-slot="isSubSlot"
      :allow-delete="allowDelete"
      :is-pinned="isPinned"
      :is-cpm-alert-task="isCpmAlertTask"
      :hide-alert-copy="hideAlertCopy"
      :is-cpm-alert-tray-task="isCpmAlertTrayTask"
      :is-signal-locked="isSignalLocked"
      :is-alert-composite-child-control-locked="isAlertCompositeChildControlLocked"
      :alert-composite-child-control-lock-tooltip="alertCompositeChildControlLockTooltip"
      :is-cancelling-active="isCancellingActive"
      :status-class="statusClass"
      :status-text="statusText"
      :is-expanded="isExpanded"
      :is-thumbnail="isThumbnail"
      :is-five-tile-columns="isFiveTileColumns"
      :show-alias-input="showAliasInput"
      :effective-task-alias="effectiveTaskAlias"
      :effective-alias-segments="effectiveAliasSegments"
      :drawer-extra-action-count="shouldShowAlertDrawerNotificationToggles ? 2 : 0"
      v-model:alias-input-value="aliasInputValue"
      @toggle-expand="handleExpand"
      @toggle-pin="handlePinClick"
      @pause-task="handlePause"
      @copy-task="handleCopy"
      @delete-entry="handleDeleteEntry"
      @cancel-task="handleCancel"
      @open-alias="handleAliasClick"
      @close-alias="closeAliasInput"
      @save-alias="saveAlias"
    >
      <template #drawer-extra-actions>
        <slot name="drawer-extra-actions" />
        <TaskCardAction_AlertNotificationToggles
          v-if="shouldShowAlertDrawerNotificationToggles"
          :task="task"
        />
      </template>
      <template #header-right-actions>
        <slot name="header-right-actions" />
      </template>
    </TaskCard_Header>

    <!-- Body -->
    <component
      :is="TASK_THUMBNAIL_COMPONENTS[task.strategy_name] || TaskCard_ThumbnailInfo"
      v-if="isThumbnail && !isExpanded"
      :task="task"
      :task-pair-parts="taskPairParts"
      :task-pair-separator="taskPairSeparator"
      :task-market-tag-text="taskMarketTagText"
      :task-pair-base-class="taskPairBaseClass"
      :task-pair-label-key="taskPairLabelKey"
      :flip-param-summary="getFlipParamSummary(task)"
    />

    <div class="body" v-show="isExpanded">
      <template v-if="task.strategy_name === 'alert'">
        <TaskCard_StrategyDetails :task="task" :all-tasks="detailAllTasks" />
        <TaskCard_Banners :task="task" :show-post-facto-hint="showPostFactoHint" />
        <TaskCard_TimeInfo :task="task" />
      </template>
      <template v-else>
        <TaskCard_BasicInfo
          v-if="shouldShowBasicInfo"
          :task="task"
          :task-pair-parts="taskPairParts"
          :task-pair-separator="taskPairSeparator"
          :task-market-tag-text="taskMarketTagText"
          :task-pair-base-class="taskPairBaseClass"
          :task-pair-label-key="taskPairLabelKey"
          :flip-param-summary="getFlipParamSummary(task)"
        />

        <TaskCard_StrategyDetails :task="task" :all-tasks="detailAllTasks" />

        <TaskCard_ProgressBar v-if="task.params?.instant !== true" :task="task" />

        <TaskCard_TimeInfo :task="task" />

        <TaskCard_Banners :task="task" :show-post-facto-hint="showPostFactoHint" />
      </template>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped>
/* 原有样式继承 */
.sub-slot-card {
  box-shadow: none;
  border-radius: 4px;
}
.sub-slot-card .header {
  padding: 6px 8px;
  min-height: 28px;
}
.sub-slot-card .body {
  padding: 8px;
  font-size: 12px;
}
.sub-slot-card .info-row {
  margin-bottom: 4px;
}

.card.has-alias-popup {
  overflow: visible;
  content-visibility: visible;
  z-index: 30;
}

.card.has-alert-tooltip {
  overflow: visible;
  z-index: 20;
}

.card.has-alert-tooltip:hover,
.card.has-alert-tooltip:focus-within {
  z-index: 80;
}
</style>
