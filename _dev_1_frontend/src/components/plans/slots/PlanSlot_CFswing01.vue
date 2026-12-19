<!-- src/components/plans/PlanSlot.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { usePlanSlotHighlight } from '@/composables/plan/usePlanSlotHighlight'
import PlanSlotDispatchButton from './PlanSlotDispatchButton.vue'
import CfSwingAutoOrderReplenishButton from './CfSwingAutoOrderReplenishButton.vue'
import { useCfSwingMergeAutoAlias } from './cfswingMergeAutoAlias'
import { ref, computed, watch, onUnmounted, nextTick } from 'vue'
import TaskCard from '@/components/tasks/TaskCard.vue'
import TaskCardAction_TwapForceFillRemaining from '@/components/strategies/taskCardActions/TaskCardAction_TwapForceFillRemaining.vue'
import {
  TRAY_FIELD,
  TRAY_KIND,
  getTaskTrayDebugText,
  getTrayPlaceholderDisplayText,
  getTrayDebugTextFromIndex,
  isTrayFilledTask,
} from '@/composables/plan/usePlanStore'
// import { usePlanStore } from '@/composables/plan/usePlanStore' // 暂未使用，保留注释便于回溯
import PlanSlotBase, {
  isEditingPlaceholderByTrayIndex,
  SlotIconAdd,
  SlotIconLock,
  SlotIconRemove,
  SlotIconStatsToggle,
  useSlotExpandState,
  usePlanSlotTaskExpandState,
  useSlotCancelEmitter,
  useSlotEditingState,
  useUnlockHint,
} from '../base/Base_PlanSlot.vue'
import { useAutoAliasPreferences } from '@/composables/user/useAutoAliasPreferences'
import { usePlanSubTaskPagePreferences } from '@/composables/user/usePlanSubTaskPagePreferences'

// ===== Module: cfSwing01Slot =====
// ===== Inputs =====
const props = defineProps({
  slotData: { type: Object, required: true },
  currencyUnit: { type: String, default: 'U' },
  isLast: Boolean,
  planId: { type: String, default: '' },
  activeContext: { type: Object, default: null },
  // showCopyBtn: { type: Boolean, default: false }, // 暂未使用，保留注释便于回溯
  planType: { type: String, default: 'plan_both_CFswing01' },
  planParams: { type: Object, default: () => ({}) },
  isSeqDisabled: { type: Boolean, default: false },
  currentPrice: { type: Number, default: 0 },
  isPlanTerminal: { type: Boolean, default: false },
  disableAutoCloseToggle: { type: Boolean, default: false },
  // prereqLabel: { type: String, default: null }, // 暂未使用，保留注释便于回溯
  // postPlanCount: { type: Number, default: 0 }, // 暂未使用，保留注释便于回溯
  // triggerLabel: { type: String, default: '' }, // 暂未使用，保留注释便于回溯
  // totalPostPlanCount: { type: Number, default: 0 }, // 暂未使用，保留注释便于回溯
  // CPM 相关
  // isCpmFormulaConfirmed: { type: Boolean, default: false }, // 暂未使用，保留注释便于回溯
  // isCpmAlertSlot: { type: Boolean, default: false }, // 暂未使用，保留注释便于回溯
  // availableAccounts: { type: Array, default: () => [] }, // 暂未使用，保留注释便于回溯
  planRealtimeStats: { type: Object, default: () => ({}) },
  allSlotsState: { type: Array, default: () => [] },
  planStatus: { type: String, default: 'DRAFT' },
  isPlanStopping: { type: Boolean, default: false },
  headerHoverCloseMode: { type: String, default: '' },
  isOptimisticPlan: { type: Boolean, default: false },
})

// ===== Outputs =====
const isControlTargetHighlighted = usePlanSlotHighlight(() => props.planId, () => props.slotData.index)

const emit = defineEmits([
  'lock-toggle',
  // 'copy-down', // 暂未使用，保留注释便于回溯
  'add-task',
  'configure-slot',
  'toggle-auto-close-orders',
  'cancel-task',
  'remove-task',
  'remove-slot',
  'update-slot-title', // 用于更新 Slot 别名
  'slot-mass-close',
])

// const { localPlans } = usePlanStore() // 暂未使用，保留注释便于回溯

const isStatsPanelOpen = ref(false)
const showRealizedPnl = ref(false)
const showUnrealizedPnl = ref(false)
const isManualAreaVisible = ref(false)
let manualAreaRevealTimer = null
const { isPlanSlotAutoAliasEnabled } = useAutoAliasPreferences()

const cfSwing01SlotStatsPanelStorageKey = computed(() => {
  const slotIndex = props.slotData?.index
  const planKey = String(props.planId || props.planType || '').trim()
  if (!planKey || slotIndex === undefined || slotIndex === null) return ''
  return `cfswing01_slot_stats_panel:${planKey}:slot:${slotIndex}`
})

const cfSwing01SlotRealizedPnlStorageKey = computed(() => {
  const slotIndex = props.slotData?.index
  const planKey = String(props.planId || props.planType || '').trim()
  if (!planKey || slotIndex === undefined || slotIndex === null) return ''
  return `cfswing01_slot_pnl_realized:${planKey}:slot:${slotIndex}`
})

const cfSwing01SlotUnrealizedPnlStorageKey = computed(() => {
  const slotIndex = props.slotData?.index
  const planKey = String(props.planId || props.planType || '').trim()
  if (!planKey || slotIndex === undefined || slotIndex === null) return ''
  return `cfswing01_slot_pnl_unrealized:${planKey}:slot:${slotIndex}`
})

const cfSwing01SlotReadStatsPanelOpen = (storageKey) => {
  if (!storageKey) return null
  try {
    const raw = localStorage.getItem(storageKey)
    if (raw === null) return null
    return raw === 'true'
  } catch {
    return null
  }
}

const cfSwing01SlotPersistStatsPanelOpen = (storageKey, value) => {
  if (!storageKey) return
  try {
    localStorage.setItem(storageKey, value ? 'true' : 'false')
  } catch {
    //
  }
}

const cfSwing01SlotClearManualAreaRevealTimer = () => {
  if (manualAreaRevealTimer) {
    clearTimeout(manualAreaRevealTimer)
    manualAreaRevealTimer = null
  }
}

const { isExpanded, toggleExpand } = useSlotExpandState({
  storageKey: () => `slot_expand:${props.planId || props.planType}:slot:${props.slotData?.index}`,
})
const { expandedTaskIds, toggleTaskExpand, setTaskExpanded } = usePlanSlotTaskExpandState(props)
const { showUnlockHint, triggerUnlockHint } = useUnlockHint()
const { handleTaskCancel } = useSlotCancelEmitter(emit, {
  isLocked: () => props.slotData.isLocked,
  onLocked: triggerUnlockHint,
})
const { getTaskClasses, isEditingTask } = useSlotEditingState(props)
const { resolvePlanSubTaskDefaultConfigPage } = usePlanSubTaskPagePreferences()
const cfSwing01SlotGetTrayDebugText = (task) => getTaskTrayDebugText(task)
const cfSwing01SlotGetRealTaskIndex = (task) => {
  const tasks = props.slotData.tasks || []
  const sameObjectIndex = tasks.findIndex((t) => t === task)
  if (sameObjectIndex >= 0) return sameObjectIndex

  const uiKey = String(task?._ui_key || '').trim()
  if (uiKey) {
    const uiKeyIndex = tasks.findIndex((t) => String(t?._ui_key || '').trim() === uiKey)
    if (uiKeyIndex >= 0) return uiKeyIndex
  }

  const taskId = String(task?.task_id || '').trim()
  if (taskId) {
    const taskIdIndex = tasks.findIndex((t) => String(t?.task_id || '').trim() === taskId)
    if (taskIdIndex >= 0) return taskIdIndex
  }

  const trayKind = cfSwing01SlotGetTrayKind(task)
  const trayIndex = cfSwing01SlotGetTrayTaskIndex(task)
  if (trayKind && Number.isFinite(trayIndex)) {
    return tasks.findIndex(
      (t) =>
        cfSwing01SlotGetTrayKind(t) === trayKind &&
        cfSwing01SlotGetTrayTaskIndex(t) === trayIndex,
    )
  }

  return -1
}
const cfSwing01SlotIsEditingManualPlaceholder = (task) => {
  return isEditingPlaceholderByTrayIndex({
    activeContext: props.activeContext,
    planId: props.planId,
    slotIndex: props.slotData.index,
    task,
    trayTaskIndexField: TRAY_FIELD.taskIndex,
    trayKindField: TRAY_FIELD.kind,
    expectedTrayKind: TRAY_KIND.CF01_EXIT,
  })
}

watch(
  () => cfSwing01SlotStatsPanelStorageKey.value,
  (newKey, oldKey) => {
    if (newKey === oldKey) return
    const stored = cfSwing01SlotReadStatsPanelOpen(newKey)
    if (stored === null && oldKey && newKey) {
      cfSwing01SlotPersistStatsPanelOpen(newKey, isStatsPanelOpen.value)
      return
    }
    if (stored !== null) {
      isStatsPanelOpen.value = stored
    }
  },
  { immediate: true },
)

watch(
  isStatsPanelOpen,
  (open) => {
    cfSwing01SlotPersistStatsPanelOpen(cfSwing01SlotStatsPanelStorageKey.value, open)
  },
  { flush: 'post' },
)

watch(
  () => cfSwing01SlotRealizedPnlStorageKey.value,
  (newKey) => {
    const stored = cfSwing01SlotReadStatsPanelOpen(newKey)
    if (stored === null) {
      showRealizedPnl.value = true
      cfSwing01SlotPersistStatsPanelOpen(newKey, true)
      return
    }
    showRealizedPnl.value = stored
  },
  { immediate: true },
)

watch(
  () => cfSwing01SlotUnrealizedPnlStorageKey.value,
  (newKey) => {
    const stored = cfSwing01SlotReadStatsPanelOpen(newKey)
    if (stored === null) {
      showUnrealizedPnl.value = false
      cfSwing01SlotPersistStatsPanelOpen(newKey, false)
      return
    }
    showUnrealizedPnl.value = stored
  },
  { immediate: true },
)

watch(
  showRealizedPnl,
  (visible) => {
    cfSwing01SlotPersistStatsPanelOpen(cfSwing01SlotRealizedPnlStorageKey.value, visible)
  },
  { flush: 'post' },
)

watch(
  showUnrealizedPnl,
  (visible) => {
    cfSwing01SlotPersistStatsPanelOpen(cfSwing01SlotUnrealizedPnlStorageKey.value, visible)
  },
  { flush: 'post' },
)

const cfSwing01SlotResolveTakeProfitRatioPercent = () => {
  const sl = parseFloat(props.planParams?.globalStopLossRatio)
  const rr = parseFloat(props.planParams?.profitLossRatio)
  if (Number.isFinite(sl) && sl >= 0 && Number.isFinite(rr) && rr >= 0) {
    return sl * rr
  }

  const tp = parseFloat(props.planParams?.takeProfitRatio)
  if (Number.isFinite(tp) && tp >= 0) return tp
  return 0
}

const cfSwing01SlotResolveTpTriggerPrice = (entryPrice) => {
  const entry = parseFloat(entryPrice)
  if (!(entry > 0)) return 0
  const ratioPct = cfSwing01SlotResolveTakeProfitRatioPercent()
  if (!(ratioPct > 0)) return 0
  const ratio = ratioPct / 100
  const isLongPlan = props.planParams?.direction === 'OPEN_LONG'
  return isLongPlan ? entry * (1 + ratio) : entry * (1 - ratio)
}

const isCfSwing01 = computed(() => props.planType === 'plan_both_CFswing01')
const cfSwing01SlotNormalizeBool = (value) => {
  if (value === true || value === 1 || value === '1') return true
  if (typeof value === 'string') {
    const normalized = value.trim().toLowerCase()
    return ['true', 'yes', 'y', 'on'].includes(normalized)
  }
  return false
}
const isAutoCloseOrdersPaused = computed(() =>
  cfSwing01SlotNormalizeBool(props.slotData?.auto_close_orders_paused),
)
const isAutoCloseOrdersToggleDisabled = computed(
  () =>
    props.isPlanTerminal ||
    props.disableAutoCloseToggle ||
    ['CHASE', 'MARKET'].includes(
      String(props.slotData?._manualCloseModeLocal || props.slotData?.realtime_state?.manual_close_mode || '')
        .trim()
        .toUpperCase(),
    ),
)
const ENTRY_TERMINAL_STATUSES = ['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED']
const cfSwing01SlotIsTerminalStatus = (status) =>
  ENTRY_TERMINAL_STATUSES.includes(String(status || '').toUpperCase())

// CPM 槽位标签显示逻辑
const slotLabel = computed(() => {
  return tGlobal('plan.plan_slot_cfswing01.text.position_param0', { p0: props.slotData.index })
})

const cfSwing01SlotFindActiveTask = (tasks, predicate) => {
  if (!tasks) return undefined
  const matches = tasks.filter(predicate)
  if (matches.length === 0) return undefined
  const active = matches.find((t) => !cfSwing01SlotIsTerminalStatus(t?.status))
  if (active) return active
  const completed = matches.find((t) => String(t?.status || '').toUpperCase() === 'COMPLETED')
  if (completed) return completed
  const partial = matches.find((t) => String(t?.status || '').toUpperCase() === 'PARTIAL')
  if (partial) return partial
  const cancelled = matches.find((t) => String(t?.status || '').toUpperCase() === 'CANCELLED')
  if (cancelled) return cancelled
  return matches[0]
}

const cfSwing01SlotAsBool = (value) => {
  if (typeof value === 'boolean') return value
  if (typeof value === 'string') {
    return ['1', 'true', 'yes', 'y', 'on'].includes(value.trim().toLowerCase())
  }
  return !!value
}

const cfSwing01SlotIsAutomatedTask = (task) => {
  if (!task) return false
  const p = task.params || {}
  return cfSwing01SlotAsBool(p._is_automated ?? task._is_automated)
}

const cfSwing01SlotIsTpTask = (task) => {
  if (!task || task.isPlaceholder) return false
  const p = task.params || {}
  const trayKind = p?.[TRAY_FIELD.kind] ?? task?.[TRAY_FIELD.kind]
  if (trayKind) return trayKind === TRAY_KIND.CF01_TP

  const strategyName = String(task.strategy_name || '').toLowerCase()
  const action = String(p.action || task.action || '').toUpperCase()
  if (!cfSwing01SlotIsAutomatedTask(task) || cfSwing01SlotAsBool(p?.is_entry_order)) return false
  if (action !== 'CLOSE') return false
  return strategyName === 'limit_in_exchange' || strategyName === 'cond'
}

const cfSwing01SlotGetTrayKind = (task) =>
  String(task?.params?.[TRAY_FIELD.kind] ?? task?.[TRAY_FIELD.kind] ?? '').trim()

const cfSwing01SlotIsBeTask = (task) =>
  !task?.isPlaceholder && cfSwing01SlotGetTrayKind(task) === TRAY_KIND.CF01_BE &&
  cfSwing01SlotIsAutomatedTask(task)

const cfSwing01SlotGetTrayTaskIndex = (task) => {
  const raw = task?.params?.[TRAY_FIELD.taskIndex] ?? task?.[TRAY_FIELD.taskIndex]
  const parsed = Number.parseInt(raw, 10)
  return Number.isFinite(parsed) ? parsed : Number.NaN
}

const cfSwing01SlotFindTrayPlaceholder = (trayKind, trayIndex) =>
  (props.slotData.tasks || []).find(
    (task) =>
      task?.isPlaceholder &&
      cfSwing01SlotGetTrayKind(task) === trayKind &&
      cfSwing01SlotGetTrayTaskIndex(task) === trayIndex,
  ) || null

const cfSwing01SlotIsManualAreaTask = (task) => {
  if (!task) return false
  const trayKind = cfSwing01SlotGetTrayKind(task)
  if (trayKind === TRAY_KIND.CF01_EXIT) return true
  if (
    trayKind === TRAY_KIND.CF01_ENTRY ||
    trayKind === TRAY_KIND.CF01_TP ||
    trayKind === TRAY_KIND.CF01_BE
  ) {
    return false
  }

  const trayIndex = cfSwing01SlotGetTrayTaskIndex(task)
  if (Number.isFinite(trayIndex)) return trayIndex >= 101

  const p = task?.params || {}
  if (task?.isPlaceholder) return false
  return !cfSwing01SlotAsBool(p._is_automated) && !cfSwing01SlotAsBool(p.is_entry_order)
}

const cfSwing01SlotIsEntryAreaTask = (task) => {
  if (!task || task.isPlaceholder) return false
  const trayKind = cfSwing01SlotGetTrayKind(task)
  if (trayKind) return trayKind === TRAY_KIND.CF01_ENTRY

  const trayIndex = cfSwing01SlotGetTrayTaskIndex(task)
  if (Number.isFinite(trayIndex)) return trayIndex === 0

  const p = task.params || {}
  return cfSwing01SlotAsBool(p.is_entry_order) || String(p.action || task.action || '').toUpperCase() === 'OPEN'
}

// ============================================================
//  Handoff 专用逻辑（暂时注释保留）
// ============================================================

const manualPlaceholderText = computed(() => {
  return tGlobal('plan.plan_slot_cfswing01.placeholder.click_manually_close_position_advance')
})
const cfSwing01SlotEntryTrayPlaceholder = computed(() =>
  cfSwing01SlotFindTrayPlaceholder(TRAY_KIND.CF01_ENTRY, 0),
)
const cfSwing01SlotTpTrayPlaceholder = computed(() =>
  cfSwing01SlotFindTrayPlaceholder(TRAY_KIND.CF01_TP, 1),
)
const cfSwing01SlotBeTrayPlaceholder = computed(() =>
  cfSwing01SlotFindTrayPlaceholder(TRAY_KIND.CF01_BE, 2),
)
const cfSwing01SlotEntryPlaceholderText = computed(() =>
  getTrayPlaceholderDisplayText(
    cfSwing01SlotEntryTrayPlaceholder.value,
    props.isSeqDisabled
      ? tGlobal('plan.plan_slot_cfswing01.text.is_seq_disabled')
      : tGlobal('plan.plan_slot_cfswing01.text.configuring_a_position'),
  ),
)

// ============================================================
//  CFswing01通用逻辑
// ============================================================

const entryTask = computed(() => {
  if (!isCfSwing01.value) return null
  const tasks = props.slotData.tasks || []
  return cfSwing01SlotFindActiveTask(tasks, (task) => cfSwing01SlotIsEntryAreaTask(task)) || null
})

const tpTask = computed(() => {
  if (!isCfSwing01.value) return null
  const tasks = props.slotData.tasks || []
  const predicate = (t) => cfSwing01SlotIsTpTask(t)
  return cfSwing01SlotFindActiveTask(tasks, predicate) || null
})

const beTask = computed(() => {
  if (!isCfSwing01.value) return null
  const tasks = props.slotData.tasks || []
  return cfSwing01SlotFindActiveTask(tasks, cfSwing01SlotIsBeTask) || null
})

const sortedAllTasks = computed(() => {
  const tasks = props.slotData.tasks || []

  if (isCfSwing01.value) {
    const excludeIds = new Set()
    if (entryTask.value) excludeIds.add(entryTask.value.task_id)
    tasks.forEach((t) => {
      if (cfSwing01SlotIsTpTask(t)) excludeIds.add(t.task_id)
      if (cfSwing01SlotIsBeTask(t)) excludeIds.add(t.task_id)
    })
    return tasks.filter((t) => !excludeIds.has(t.task_id) && cfSwing01SlotIsManualAreaTask(t))
  }

  return []
})

const isEntryComplete = computed(() => {
  // 优先使用后端推送的实时状态
  const rs = props.slotData.realtime_state
  if (rs) {
    // 只要有成交量，就视为建仓开始/完成，解锁后续操作
    return rs.entry_filled > 0
  }

  const t = entryTask.value
  if (!t) return false

  // 1. 正常完成
  if (t.status === 'COMPLETED') return true

  // 2. 部分完成/手动停止，但有成交量
  if (['PARTIAL', 'CANCELLED'].includes(t.status)) {
    const qty = parseFloat(
      t.realtime_stats?.filled_qty ||
        t.realtime_stats?.real_filled ||
        t.realtime_stats?.last_filled_qty ||
        0,
    )
    return qty > 0
  }

  return false
})

const isEntryEnded = computed(() => {
  const rs = props.slotData.realtime_state
  if (typeof rs?.entry_ended === 'boolean') return rs.entry_ended

  const status = entryTask.value?.status
  if (!status) return false
  return ENTRY_TERMINAL_STATUSES.includes(status)
})

const cfSwing01SlotTpMode = computed(() => {
  const mode = String(props.slotData.realtime_state?.tp_mode || '')
    .trim()
    .toLowerCase()
  if (mode === 'cond' || mode === 'limit_in_exchange') return mode
  return 'limit_in_exchange'
})

const slotStats = computed(() => {
  // 优先使用后端 Slot State
  const rs = props.slotData.realtime_state
  if (rs) {
    const entryQtyFromState = parseFloat(rs.entry_filled || 0)
    const entryQtyFromTask = cfSwing01SlotGetTaskFilledQtyLocal(entryTask.value)
    const entryQty = Math.max(
      Number.isFinite(entryQtyFromState) ? entryQtyFromState : 0,
      Number.isFinite(entryQtyFromTask) ? entryQtyFromTask : 0,
    )
    const netQtyFromState = parseFloat(rs.net_qty)
    let netQty = Number.isFinite(netQtyFromState) ? Math.max(0, netQtyFromState) : NaN

    // 防抖兜底：若后端瞬时 net_qty=0 但本地任务尚未出现平仓成交，避免误判为“已平仓”。
    const localRemainingQty = cfSwing01SlotGetLocalRemainingQtyForSlot(
      props.slotData,
      entryTask.value,
    )

    if (!Number.isFinite(netQty)) {
      netQty = localRemainingQty
    } else if (netQty <= 1e-8 && localRemainingQty > 1e-8) {
      netQty = localRemainingQty
    }

    const avgPriceCandidates = [
      entryTask.value?.realtime_stats?.avg_fill_price,
      entryTask.value?.realtime_stats?.filled_price,
      entryTask.value?.realtime_stats?.avg_price,
      entryTask.value?.realtime_stats?.last_filled_price,
      rs.avg_price,
    ]
    let avgPrice = 0
    for (const candidate of avgPriceCandidates) {
      const val = parseFloat(candidate || 0)
      if (Number.isFinite(val) && val > 0) {
        avgPrice = val
        break
      }
    }
    const entryStats = entryTask.value?.realtime_stats || {}
    let entryCost = entryQty > 0 && avgPrice > 0 ? entryQty * avgPrice : 0
    if (entryCost <= 0) {
      const entryCostCandidates = [
        rs.entry_filled_value,
        entryStats.real_filled_value,
        entryStats.filled_value,
        entryStats.last_filled_value,
        entryTask.value?.params?.amount,
      ]
      for (const candidate of entryCostCandidates) {
        const value = parseFloat(candidate || 0)
        if (Number.isFinite(value) && value > 0) {
          entryCost = value
          break
        }
      }
    }

    // 如果还没建仓
    if (entryQty <= 0) {
      return {
        progressStr: rs.merge_closed ? tGlobal('plan.cf_merge.closed_progress') : tGlobal('plan.plan_slot_cfswing01.text.progress_str'),
        avgEntry: 0,
        avgLabel: tGlobal('plan.plan_slot_cfswing01.text.avg_label'),
        entryCost: 0,
        remainingCost: 0,
        realizedPnl: Number(rs.realized_pnl || 0),
        unrealizedPnl: 0,
        entryQty: 0,
        remainingQty: 0,
      }
    }

    const closedQty = Math.max(0, entryQty - netQty)
    const leftPct = ((netQty / entryQty) * 100).toFixed(1)

    const curPrice = Number(props.currentPrice)
    const isLongDir = props.planParams?.direction === 'OPEN_LONG'
    const pnlQty = Number(rs.pnl_net_qty)
    const pnlAvgPrice = Number(rs.avg_price)
    const priceDiff = isLongDir ? curPrice - pnlAvgPrice : pnlAvgPrice - curPrice
    const unrealized = curPrice > 0 && pnlQty > 0 && pnlAvgPrice > 0 ? priceDiff * pnlQty : 0
    const remainingCost = netQty > 0 && avgPrice > 0 ? netQty * avgPrice : 0

    let coinName = tGlobal('plan.plan_slot_cfswing01.text.coin_name')
    if (props.planParams?.symbol) coinName = props.planParams.symbol.split('/')[0]

    return {
      progressStr: tGlobal('plan.plan_slot_cfswing01.text.progress_str_2', { p0: closedQty.toFixed(4), p1: entryQty.toFixed(4), p2: coinName, p3: netQty.toFixed(4) }),
      avgEntry: avgPrice,
      avgLabel: isLongDir ? tGlobal('plan.plan_slot_cfswing01.text.is_long_dir') : tGlobal('plan.plan_slot_cfswing01.text.average_price_short_opening'),
      entryCost,
      remainingCost,
      realizedPnl: rs.realized_pnl || 0,
      unrealizedPnl: unrealized,
      entryQty: entryQty,
      remainingQty: netQty,
    }
  }

  // 槽位统计尚未到达时，只展示本地成交进度。
  const eTask = entryTask.value
  const entryStats = eTask?.realtime_stats || {}
  const entryQty = parseFloat(
    entryStats.filled_qty || entryStats.real_filled || entryStats.last_filled_qty || 0,
  )

  if (!eTask || (eTask.status !== 'COMPLETED' && entryQty <= 0)) {
    return {
      progressStr: tGlobal('plan.plan_slot_cfswing01.status.progress_str'),
      avgEntry: 0,
      avgLabel: tGlobal('plan.plan_slot_cfswing01.status.avg_label'),
      entryCost: 0,
      remainingCost: 0,
      realizedPnl: 0,
      unrealizedPnl: 0,
      entryQty: 0,
      remainingQty: 0,
    }
  }
  const entryAvg = parseFloat(
    entryStats.filled_price || entryStats.avg_price || entryStats.last_filled_price || 0,
  )

  if (entryQty <= 0) {
    return {
      progressStr: tGlobal('plan.plan_slot_cfswing01.text.progress_str_3'),
      avgEntry: 0,
      avgLabel: tGlobal('plan.plan_slot_cfswing01.text.avg_label'),
      entryCost: 0,
      remainingCost: 0,
      realizedPnl: 0,
      unrealizedPnl: 0,
      entryQty: 0,
      remainingQty: 0,
    }
  }

  const isLong = eTask.params?.side === 'BUY'
  let closedQty = 0

  const allTasks = props.slotData.tasks || []
  allTasks.forEach((t) => {
    if (t.isPlaceholder || t.task_id === eTask.task_id || t.params?.is_entry_order) return
    if (t.status === 'COMPLETED') {
      const s = t.realtime_stats || {}
      const q = parseFloat(s.filled_qty || s.real_filled || s.last_filled_qty || 0)
      if (q > 0) closedQty += q
    }
  })

  const safeClosed = Math.min(closedQty, entryQty)
  const remainingQty = Math.max(0, entryQty - safeClosed)
  const leftPct = ((remainingQty / entryQty) * 100).toFixed(1)

  const remainingCost = remainingQty > 0 && entryAvg > 0 ? remainingQty * entryAvg : 0
  let entryCost = entryQty > 0 && entryAvg > 0 ? entryQty * entryAvg : 0
  if (entryCost <= 0) {
    const fallbackCandidates = [
      entryStats.real_filled_value,
      entryStats.filled_value,
      entryStats.last_filled_value,
      eTask?.params?.amount,
    ]
    for (const candidate of fallbackCandidates) {
      const value = parseFloat(candidate || 0)
      if (Number.isFinite(value) && value > 0) {
        entryCost = value
        break
      }
    }
  }

  let coinName = tGlobal('plan.plan_slot_cfswing01.text.coin_name')
  if (eTask.params?.symbol) coinName = eTask.params.symbol.split('/')[0]

  return {
    progressStr: `${safeClosed.toFixed(4)} / ${entryQty.toFixed(4)} ${coinName} (${leftPct}% left)`,
    avgEntry: entryAvg,
    avgLabel: isLong ? tGlobal('plan.plan_slot_cfswing01.text.is_long_dir') : tGlobal('plan.plan_slot_cfswing01.text.average_price_short_opening'),
    entryCost,
    remainingCost,
    realizedPnl: 0,
    unrealizedPnl: 0,
    entryQty: entryQty,
    remainingQty: remainingQty,
  }
})

const cfSwing01SlotDisableAutoOrderReplenish = computed(
  () => props.planStatus !== 'RUNNING' || props.isPlanStopping || props.isOptimisticPlan ||
    props.disableAutoCloseToggle,
)
const cfSwing01SlotRemainingQty = computed(() => {
  const qty = Number(slotStats.value?.remainingQty || 0)
  return Number.isFinite(qty) ? Math.max(0, qty) : 0
})
const cfSwing01SlotCanShowAutoTrayPlaceholder = computed(
  () =>
    isCfSwing01.value &&
    !props.isPlanTerminal &&
    !isAutoCloseOrdersPaused.value &&
    isEntryEnded.value &&
    isEntryComplete.value &&
    cfSwing01SlotRemainingQty.value > 1e-8,
)
const cfSwing01SlotShouldShowTpTray = computed(
  () => !!tpTask.value || cfSwing01SlotCanShowAutoTrayPlaceholder.value,
)
const cfSwing01SlotShouldShowBeTray = computed(
  () => !!beTask.value || cfSwing01SlotCanShowAutoTrayPlaceholder.value,
)

const slotCostDisplayText = computed(() => {
  const initial = Number(slotStats.value?.entryCost || 0)
  if (!Number.isFinite(initial) || initial <= 0) return '--'
  const remaining = Number(slotStats.value?.remainingCost || 0)
  const safeRemaining = Number.isFinite(remaining) && remaining > 0 ? remaining : 0
  return `${safeRemaining.toFixed(2)} / ${initial.toFixed(2)} U`
})

const hasAutoAliasInjected = ref(false)
const hasAutoCloseAliasInjected = ref(false)
const hasAutoCollapsedAfterClose = ref(false)
const hasSeededInitialManualPlaceholder = ref(false)
let autoCollapseAfterCloseTimer = null

const seedFlagStorageKey = computed(() => {
  const pid = props.planId || '__draft__'
  return `cf_manual_seed:${pid}:slot:${props.slotData?.index ?? 0}`
})

const cfSwing01SlotReadSeedFlag = () => {
  try {
    return localStorage.getItem(seedFlagStorageKey.value) === '1'
  } catch {
    return false
  }
}

const cfSwing01SlotWriteSeedFlag = (value) => {
  try {
    localStorage.setItem(seedFlagStorageKey.value, value ? '1' : '0')
  } catch {
    // 忽略本地存储写入失败，避免影响槽位展示流程。
  }
}

const cfSwing01SlotClearAutoCollapseAfterCloseTimer = () => {
  if (autoCollapseAfterCloseTimer) {
    clearTimeout(autoCollapseAfterCloseTimer)
    autoCollapseAfterCloseTimer = null
  }
}

onUnmounted(() => {
  cfSwing01SlotClearAutoCollapseAfterCloseTimer()
  cfSwing01SlotClearManualAreaRevealTimer()
})

const isSlotFullyClosed = computed(() => {
  if (props.slotData.realtime_state?.merge_closed) return true
  const stats = slotStats.value || {}
  const entryQty = Number(stats.entryQty || 0)
  const remainingQty = Math.abs(Number(stats.remainingQty || 0))
  return entryQty > 0 && remainingQty <= 1e-8
})

const avgEntryPriceForAlias = computed(() => {
  if (!isCfSwing01.value) return NaN
  const candidates = [
    props.slotData.realtime_state?.avg_price,
    entryTask.value?.realtime_stats?.avg_fill_price,
    entryTask.value?.realtime_stats?.filled_price,
    entryTask.value?.realtime_stats?.avg_price,
    entryTask.value?.realtime_stats?.last_filled_price,
    entryTask.value?.avg_price,
    entryTask.value?.filled_avg_price,
    slotStats.value?.avgEntry,
  ]
  for (const value of candidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > 0) return n
  }
  return NaN
})

const entryInitialCostForAlias = computed(() => {
  const initial = Number(slotStats.value?.entryCost || 0)
  return Number.isFinite(initial) && initial > 0 ? initial : NaN
})

const isEntryAliasReady = computed(() => {
  const status = String(entryTask.value?.status || '').toUpperCase()
  return status === 'COMPLETED' || status === 'PARTIAL'
})

const entryAliasText = computed(() => {
  const avgPrice = Number(avgEntryPriceForAlias.value)
  const initialCost = Number(entryInitialCostForAlias.value)
  if (!Number.isFinite(avgPrice) || avgPrice <= 0) return ''
  if (!Number.isFinite(initialCost) || initialCost <= 0) return ''
  const directionWord =
    props.planParams?.direction === 'OPEN_LONG'
      ? tGlobal('plan.plan_slot_cfswing01.text.auto_alias_open_long')
      : tGlobal('plan.plan_slot_cfswing01.text.auto_alias_open_short')
  return tGlobal('plan.plan_slot_cfswing01.text.auto_alias_entry_param0_param1_param2', {
    p0: avgPrice.toFixed(2),
    p1: directionWord,
    p2: initialCost.toFixed(2),
  })
})

const cfSwing01SlotGetTaskFilledQtyLocal = (task) => {
  if (!task) return 0
  const s = task.realtime_stats || {}
  const candidates = [
    s.filled_qty,
    s.last_filled_qty,
    task.filled_qty,
    task.last_filled_qty,
  ]

  let best = 0
  for (const value of candidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > best) best = n
  }
  return best
}

const cfSwing01SlotGetTaskAvgFillPriceLocal = (task) => {
  if (!task) return 0
  const s = task.realtime_stats || {}
  const candidates = [
    s.avg_fill_price,
    s.filled_price,
    s.avg_price,
    s.last_filled_price,
    task.avg_price,
    task.filled_avg_price,
  ]
  for (const value of candidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > 0) return n
  }
  return 0
}

const slotFinalCloseAvg = computed(() => {
  if (!isSlotFullyClosed.value) return NaN
  const tasks = props.slotData.tasks || []
  const entryTaskId = String(entryTask.value?.task_id || '').trim()
  let totalQty = 0
  let weightedNotional = 0

  tasks.forEach((task) => {
    if (!task || task.isPlaceholder) return
    if (String(task.task_id || '').trim() === entryTaskId) return
    if (cfSwing01SlotAsBool(task.params?.is_entry_order)) return

    const qty = cfSwing01SlotGetTaskFilledQtyLocal(task)
    const avgPrice = cfSwing01SlotGetTaskAvgFillPriceLocal(task)
    if (!(qty > 0) || !(avgPrice > 0)) return
    totalQty += qty
    weightedNotional += qty * avgPrice
  })

  if (totalQty > 0 && weightedNotional > 0) {
    return weightedNotional / totalQty
  }

  const entryAvg = Number(avgEntryPriceForAlias.value)
  const entryQty = Number(slotStats.value?.entryQty || 0)
  const realized = Number(slotStats.value?.realizedPnl || props.slotData?.realtime_state?.realized_pnl || 0)
  if (
    Number.isFinite(entryAvg) &&
    entryAvg > 0 &&
    Number.isFinite(entryQty) &&
    entryQty > 0 &&
    Number.isFinite(realized)
  ) {
    const isLong = props.planParams?.direction === 'OPEN_LONG'
    const inferredCloseAvg = isLong ? entryAvg + realized / entryQty : entryAvg - realized / entryQty
    if (Number.isFinite(inferredCloseAvg) && inferredCloseAvg > 0) return inferredCloseAvg
  }

  return Number.isFinite(entryAvg) && entryAvg > 0 ? entryAvg : NaN
})

const closeRoiTextForAlias = computed(() => {
  const entryAvg = Number(avgEntryPriceForAlias.value)
  const closeAvg = Number(slotFinalCloseAvg.value)
  if (!Number.isFinite(entryAvg) || entryAvg <= 0) return ''
  if (!Number.isFinite(closeAvg) || closeAvg <= 0) return ''
  const isLong = props.planParams?.direction === 'OPEN_LONG'
  const rawRoi = isLong ? ((closeAvg - entryAvg) / entryAvg) * 100 : ((entryAvg - closeAvg) / entryAvg) * 100
  if (!Number.isFinite(rawRoi)) return ''
  const safeRoi = Math.abs(rawRoi) < 0.005 ? 0 : rawRoi
  const sign = safeRoi >= 0 ? '+' : ''
  return `${sign}${safeRoi.toFixed(2)}%`
})

const closeAliasText = computed(() => {
  const entryQty = Number(slotStats.value?.entryQty || 0)
  const qty = Number.isFinite(entryQty) && entryQty > 0 ? entryQty : 0
  const qtyText = qty.toFixed(8).replace(/\.?0+$/, '')
  const symbolRaw = props.planParams?.symbol || entryTask.value?.params?.symbol || ''
  const baseSymbol = symbolRaw
    ? String(symbolRaw).split('/')[0].toUpperCase()
    : tGlobal('plan.plan_slot_cfswing01.text.coin_name')
  const roiText =
    closeRoiTextForAlias.value || tGlobal('plan.plan_slot_cfswing01.text.auto_alias_roi_calc_failed')
  return tGlobal('plan.plan_slot_cfswing01.text.auto_alias_closed_param0_param1_param2', {
    p0: qtyText,
    p1: baseSymbol,
    p2: roiText,
  })
})

const cfSwing01SlotGetOrderModeLocal = () =>
  String(
    props.planParams?.orderMode ||
      props.planParams?.order_mode ||
      props.planRealtimeStats?.orderMode ||
      props.planRealtimeStats?.order_mode ||
      '',
  ).toUpperCase()

const cfSwing01SlotIsByQuoteOrderModeLocal = () => cfSwing01SlotGetOrderModeLocal() === 'BY_QUOTE'

const cfSwing01SlotGetEntryAvgPriceForSlot = (slot, task) => {
  const candidates = [
    slot?.realtime_state?.avg_price,
    task?.realtime_stats?.avg_fill_price,
    task?.realtime_stats?.filled_price,
    task?.realtime_stats?.avg_price,
    task?.realtime_stats?.last_filled_price,
    task?.avg_price,
    task?.filled_avg_price,
    task?.params?.entry_price,
    task?.params?.entryPrice,
  ]
  for (const value of candidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > 0) return n
  }
  return 0
}

const cfSwing01SlotGetTaskStatusLocal = (task) => {
  if (!task) return 'UNKNOWN'
  return String(task.status || '').toUpperCase()
}

const cfSwing01SlotPlanStatus = computed(() => String(props.planStatus || 'DRAFT').trim().toUpperCase())
const cfSwing01SlotManualCloseMode = computed(() => {
  const mode = String(
    props.slotData?._manualCloseModeLocal || props.slotData?.realtime_state?.manual_close_mode || '',
  )
    .trim()
    .toUpperCase()
  return ['CHASE', 'MARKET'].includes(mode) ? mode : ''
})
const cfSwing01SlotHeaderHoverCloseMode = computed(() => {
  const mode = String(props.headerHoverCloseMode || '')
    .trim()
    .toUpperCase()
  return ['CHASE', 'MARKET'].includes(mode) ? mode : ''
})
const cfSwing01SlotHasRuntimeTask = computed(() =>
  (props.slotData?.tasks || []).some((task) => {
    if (!task || task.isPlaceholder) return false
    const status = cfSwing01SlotGetTaskStatusLocal(task)
    return !['DRAFT', 'COMPLETED', 'FAILED', 'CANCELLED'].includes(status)
  }),
)
const cfSwing01SlotPlanStoppingActive = computed(() => props.isPlanStopping)
const cfSwing01SlotHeaderCloseDisabled = computed(() => cfSwing01SlotPlanStoppingActive.value)
const cfSwing01SlotShouldShowHeaderCloseButtons = computed(() => {
  if (props.isPlanTerminal) return false
  if (cfSwing01SlotPlanStatus.value !== 'RUNNING' && !props.isPlanStopping) return false
  if (!isEntryEnded.value) return false
  if (cfSwing01SlotManualCloseMode.value) return false
  if (isSlotFullyClosed.value) return false
  const remainingQty = Number(slotStats.value?.remainingQty || 0)
  return remainingQty > 1e-8 || cfSwing01SlotHasRuntimeTask.value
})

const cfSwing01SlotGetEntryTaskFromSlot = (slot) => {
  const tasks = slot?.tasks || []
  let entry = tasks.find((t) => t?.params?.is_entry_order && !t?.isPlaceholder)
  if (entry) return entry

  const candidates = tasks.filter((t) => !t?.isPlaceholder && !t?.params?._is_automated)
  if (candidates.length === 0) return null

  return [...candidates].sort((a, b) =>
    (a.creation_time || '').localeCompare(b.creation_time || ''),
  )[0]
}

const cfSwing01SlotIsEntryEndedForSlot = (slot, task) => {
  const endedFromState = slot?.realtime_state?.entry_ended
  const endedByState =
    typeof endedFromState === 'boolean' ? endedFromState : cfSwing01SlotAsBool(endedFromState)
  const endedByTask = ENTRY_TERMINAL_STATUSES.includes(cfSwing01SlotGetTaskStatusLocal(task))
  return endedByState || endedByTask
}

const cfSwing01SlotGetEntryFilledForSlot = (slot, task) => {
  const filledQtyFromState = parseFloat(slot?.realtime_state?.entry_filled)
  const filledQtyFromTask = cfSwing01SlotGetTaskFilledQtyLocal(task)
  const filledQty = Math.max(
    0,
    Number.isFinite(filledQtyFromState) ? filledQtyFromState : 0,
    Number.isFinite(filledQtyFromTask) ? filledQtyFromTask : 0,
  )

  if (!cfSwing01SlotIsByQuoteOrderModeLocal()) return filledQty

  const avgPrice = cfSwing01SlotGetEntryAvgPriceForSlot(slot, task)
  if (avgPrice > 0 && filledQty > 0) return filledQty * avgPrice

  const s = task?.realtime_stats || {}
  const quoteFallbackCandidates = [
    slot?.realtime_state?.entry_filled_value,
    s.real_filled_value,
    s.filled_value,
    task?.params?.amount,
  ]
  for (const value of quoteFallbackCandidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > 0) return n
  }

  return 0
}

const cfSwing01SlotGetLocalRemainingQtyForSlot = (slot, task) => {
  const realtimeState = slot?.realtime_state || {}
  const entryFilledFromState = parseFloat(realtimeState.entry_filled)
  const entryFilledFromTask = cfSwing01SlotGetTaskFilledQtyLocal(task)
  const entryQty = Math.max(
    0,
    Number.isFinite(entryFilledFromState) ? entryFilledFromState : 0,
    Number.isFinite(entryFilledFromTask) ? entryFilledFromTask : 0,
  )
  if (!(entryQty > 0)) return 0

  const tasks = Array.isArray(slot?.tasks) ? slot.tasks : []
  const entryTaskId = String(task?.task_id || '').trim()
  let localClosedQty = 0
  tasks.forEach((currentTask) => {
    if (!currentTask || currentTask.isPlaceholder) return
    if (String(currentTask.task_id || '').trim() === entryTaskId) return
    if (cfSwing01SlotAsBool(currentTask.params?.is_entry_order)) return
    if (cfSwing01SlotGetTaskStatusLocal(currentTask) !== 'COMPLETED') return

    const filledQty = cfSwing01SlotGetTaskFilledQtyLocal(currentTask)
    if (filledQty > 0) localClosedQty += filledQty
  })

  const safeClosedQty = Math.min(localClosedQty, entryQty)
  return Math.max(0, entryQty - safeClosedQty)
}

const cfSwing01SlotGetEntryBudgetOccupiedForSlot = (slot, task) => {
  const rs = slot?.realtime_state || {}
  const netQtyFromState = parseFloat(rs.net_qty)
  let netQty = Number.isFinite(netQtyFromState) ? Math.max(0, netQtyFromState) : NaN

  const localRemainingQty = cfSwing01SlotGetLocalRemainingQtyForSlot(slot, task)
  if (!Number.isFinite(netQty)) {
    netQty = localRemainingQty
  } else if (netQty <= 1e-8 && localRemainingQty > 1e-8) {
    netQty = localRemainingQty
  }

  if (netQty <= 1e-8) return 0
  if (!cfSwing01SlotIsByQuoteOrderModeLocal()) return netQty

  const avgPriceCandidates = [
    rs.avg_price,
    task?.realtime_stats?.avg_fill_price,
    task?.realtime_stats?.filled_price,
    task?.realtime_stats?.avg_price,
    task?.realtime_stats?.last_filled_price,
    task?.avg_price,
    task?.filled_avg_price,
  ]
  let avgPrice = 0
  for (const value of avgPriceCandidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > 0) {
      avgPrice = n
      break
    }
  }
  if (avgPrice > 0 && netQty > 0) return netQty * avgPrice

  // 兜底：若价格缺失，回落到旧逻辑（可能不够精确，但不至于归零）
  return cfSwing01SlotGetEntryFilledForSlot(slot, task)
}

const cfSwing01SlotGetEntryPlannedAmountForTask = (task) => {
  if (!task) return 0
  const params = task.params || {}
  const strategy = String(task.strategy_name || params.strategy_name || '').toLowerCase()

  if (strategy === 'wick') {
    const s1Enabled = cfSwing01SlotAsBool(params.s1_enable)
    const s2Enabled = cfSwing01SlotAsBool(params.s2_enable)
    const s1Amount = parseFloat(params.s1_amount || 0)
    const s2Amount = parseFloat(params.s2_amount || 0)

    let wickPlanned = 0
    if (s1Enabled && Number.isFinite(s1Amount) && s1Amount > 0) wickPlanned += s1Amount
    if (s2Enabled && Number.isFinite(s2Amount) && s2Amount > 0) wickPlanned += s2Amount

    if (wickPlanned > 0) return wickPlanned
  }

  const planned = parseFloat(params.amount || task.amount || 0)
  if (!Number.isFinite(planned)) return 0

  const taskOrderMode = String(params.orderMode || params.order_mode || '').toUpperCase()
  const planOrderMode = cfSwing01SlotGetOrderModeLocal()
  if (strategy === 'manual_entry' && taskOrderMode && taskOrderMode !== planOrderMode) {
    const entryPrice = cfSwing01SlotGetEntryAvgPriceForSlot(null, task)
    if (entryPrice > 0) {
      if (planOrderMode === 'BY_QUOTE' && taskOrderMode === 'BY_BASE') return planned * entryPrice
      if (planOrderMode === 'BY_BASE' && taskOrderMode === 'BY_QUOTE') return planned / entryPrice
    }
  }

  return planned
}

const cfSwing01SlotGetEntryBudgetConsumed = () => {
  const slots =
    Array.isArray(props.allSlotsState) && props.allSlotsState.length > 0
      ? props.allSlotsState
      : [props.slotData]

  const consumedFromSlots = slots.reduce((sum, slot) => {
    const entry = cfSwing01SlotGetEntryTaskFromSlot(slot)

    if (cfSwing01SlotIsEntryEndedForSlot(slot, entry)) {
      const occupied = cfSwing01SlotGetEntryBudgetOccupiedForSlot(slot, entry)
      return sum + Math.max(0, Number.isFinite(occupied) ? occupied : 0)
    }

    if (!entry) return sum

    const planned = cfSwing01SlotGetEntryPlannedAmountForTask(entry)
    if (Number.isFinite(planned) && planned > 0) {
      return sum + planned
    }

    // 兜底：若任务详情瞬时缺失，至少按已成交占用，避免额度瞬时归零
    const fallbackFilled = cfSwing01SlotGetEntryFilledForSlot(slot, entry)
    if (Number.isFinite(fallbackFilled) && fallbackFilled > 0) {
      return sum + fallbackFilled
    }

    return sum
  }, 0)

  // 面板统计值只反映已建仓占用；slot 聚合值还包含“未终态 entry 的预占额度”。
  // 这里取较大值，避免未成交 entry 把计划剩余额度错误显示为满额。
  const stats = props.planRealtimeStats || {}
  const consumedFromPlanStats = cfSwing01SlotIsByQuoteOrderModeLocal()
    ? parseFloat(stats.investedAmount)
    : parseFloat(stats.investedQty)
  if (Number.isFinite(consumedFromPlanStats) && consumedFromPlanStats >= 0) {
    return Math.max(consumedFromPlanStats, consumedFromSlots)
  }

  return consumedFromSlots
}

const cfSwing01SlotGetCfLimitInfo = ({ isEntry, isAutoStrategy, editingTaskId = null }) => {
  if (isEntry) {
    const totalPlanAmount = parseFloat(props.planParams?.totalAmount || 0)
    const consumedEntryBudget = cfSwing01SlotGetEntryBudgetConsumed()
    const planOrderMode = cfSwing01SlotGetOrderModeLocal()
    const unit =
      planOrderMode === 'BY_QUOTE'
        ? 'U'
        : props.planParams?.symbol?.split('/')[0] || tGlobal('plan.plan_slot_cfswing01.text.coin_name')

    const total = Number.isFinite(totalPlanAmount) ? totalPlanAmount : 0
    const consumedValue = Number.isFinite(consumedEntryBudget) ? consumedEntryBudget : 0

    return {
      type: 'ENTRY',
      label: tGlobal('plan.plan_slot_cfswing01.label.plan_remaining_balance'),
      total,
      remaining: Math.max(0, total - consumedValue),
      unit,
      warnThreshold: 0.0001,
    }
  }

  let limitQty = 0
  let displayTotal = 0
  const rs = props.slotData.realtime_state || {}
  const tasks = props.slotData.tasks || []

  if (isAutoStrategy) {
    const net = parseFloat(rs.net_qty || 0)
    if (Number.isFinite(net) && net > 0) {
      displayTotal = net
      limitQty = net
    } else {
      let entryFilled = parseFloat(rs.entry_filled || 0)
      if (!(Number.isFinite(entryFilled) && entryFilled > 0)) {
        entryFilled = cfSwing01SlotGetTaskFilledQtyLocal(entryTask.value)
      }
      if (!(Number.isFinite(entryFilled) && entryFilled > 0)) {
        entryFilled = parseFloat(props.slotData.amount || 0)
      }
      displayTotal = Number.isFinite(entryFilled) ? entryFilled : 0
      limitQty = displayTotal
    }
  } else {
    const net = parseFloat(rs.net_qty || 0)
    if (Number.isFinite(net)) {
      displayTotal = Math.max(0, net)
    } else {
      let slotEntryFilled = cfSwing01SlotGetTaskFilledQtyLocal(entryTask.value)
      let slotExitsFilled = 0
      tasks.forEach((t) => {
        if (
          !t ||
          t.task_id === entryTask.value?.task_id ||
          t.isPlaceholder ||
          t.params?.is_entry_order
        )
          return
        slotExitsFilled += cfSwing01SlotGetTaskFilledQtyLocal(t)
      })
      displayTotal = Math.max(0, slotEntryFilled - slotExitsFilled)
    }

    let pendingManualQty = 0
    const activeStatuses = [
      'EX_WAITING',
      'WAITING_DISPATCH',
      'PENDING',
      'WAITING',
      'RUNNING',
      'SETTLING',
      'PAUSED',
    ]
    tasks.forEach((t) => {
      if (
        !t ||
        t.isPlaceholder ||
        t.task_id === editingTaskId ||
        t.params?.is_entry_order ||
        t.params?._is_automated
      )
        return
      const status = cfSwing01SlotGetTaskStatusLocal(t)
      if (!activeStatuses.includes(status)) return

      let totalPlan = 0
      if (t.strategy_name === 'wick') {
        const s1 = parseFloat(t.params?.s1_amount || 0)
        if (cfSwing01SlotAsBool(t.params?.s1_enable)) totalPlan += s1
      } else {
        totalPlan = parseFloat(t.params?.amount || 0)
      }
      const filledManual = cfSwing01SlotGetTaskFilledQtyLocal(t)
      pendingManualQty += Math.max(
        0,
        (Number.isFinite(totalPlan) ? totalPlan : 0) -
          (Number.isFinite(filledManual) ? filledManual : 0),
      )
    })

    limitQty = Math.max(0, displayTotal - pendingManualQty)
  }

  const sym = props.planParams?.symbol || ''
  const unit = sym.split('/')[0] || tGlobal('plan.plan_slot_cfswing01.text.coin_name')
  return {
    type: 'EXIT',
    label: tGlobal('plan.plan_slot_cfswing01.label.available_positions_remaining'),
    total: parseFloat((Number.isFinite(displayTotal) ? displayTotal : 0).toFixed(6)),
    remaining: parseFloat((Number.isFinite(limitQty) ? limitQty : 0).toFixed(6)),
    unit,
    warnThreshold: 0.0001,
  }
}

const cfSwing01SlotBuildCfWickConstraints = ({ isEntry, limitInfo }) => {
  const isLongPlan = props.planParams?.direction === 'OPEN_LONG'
  const maxAmt = limitInfo?.remaining
  if (isEntry) {
    return {
      forceS1Enable: false,
      forceS2Enable: true,
      lockS1: true,
      lockS2: true,
      lockS2Sub: true,
      forceScenario: isLongPlan ? 'DIP' : 'PUMP',
      lockScenario: true,
      maxAmount: maxAmt,
    }
  }
  return {
    forceS1Enable: true,
    forceS2Enable: false,
    lockS1: true,
    lockS2: true,
    lockS1Sub: true,
    forceScenario: isLongPlan ? 'PUMP' : 'DIP',
    lockScenario: true,
    maxAmount: maxAmt,
    forceAmount: maxAmt,
    highlightAmount: true,
  }
}

const cfSwing01SlotBuildCfSlotMeta = ({ taskIndex = 0, taskData = null, forceType = null }) => {
  const strategyName = forceType === 'ENTRY' ? 'entry' : taskData?.strategy_name || ''
  const normalizedStrategyName = String(strategyName || '').toLowerCase()
  const taskParams = taskData?.params || {}
  const actionFromTask = String(taskParams.action || taskData?.action || '').toUpperCase()
  const trayKindFromTask = taskParams?.[TRAY_FIELD.kind] ?? taskData?.[TRAY_FIELD.kind]
  const trayIndexFromTaskRaw = taskParams?.[TRAY_FIELD.taskIndex] ?? taskData?.[TRAY_FIELD.taskIndex]
  const trayIndexFromTask = Number.parseInt(trayIndexFromTaskRaw, 10)
  const isLongPlan = props.planParams?.direction === 'OPEN_LONG'
  const planSymbolRaw = String(props.planParams?.symbol || '')
    .trim()
    .toUpperCase()
  const planSymbolParts = planSymbolRaw.split('/')
  const symbolBase = (planSymbolParts[0] || '').trim()
  const symbolQuote = String(
    planSymbolParts[1] || props.planParams?.quote_currency || props.planParams?.quoteCurrency || '',
  )
    .trim()
    .toUpperCase()
  const symbolDexType = String(
    props.planParams?.hyperliquidDexType || props.planParams?.hyperliquid_dex_type || '',
  )
    .trim()
    .toLowerCase()
  const isEntry =
    forceType === 'ENTRY' ||
    trayKindFromTask === TRAY_KIND.CF01_ENTRY ||
    (Number.isFinite(trayIndexFromTask) && trayIndexFromTask === 0) ||
    !!taskData?.is_entry_order ||
    cfSwing01SlotAsBool(taskParams?.is_entry_order) ||
    (!taskData && taskIndex === 0) ||
    (!taskData?._is_automated && strategyName === 'entry' && !trayKindFromTask)
  const isAutoStrategy = cfSwing01SlotAsBool(taskData?._is_automated ?? taskParams._is_automated)
  const isTpByStrategy =
    !isEntry &&
    isAutoStrategy &&
    actionFromTask === 'CLOSE' &&
    (normalizedStrategyName === 'limit_in_exchange' || normalizedStrategyName === 'cond')
  const isTP = !isEntry && (trayKindFromTask === TRAY_KIND.CF01_TP || isTpByStrategy)
  const isBE = !isEntry && isAutoStrategy && strategyName === 'break_even'
  const isWick = !isEntry && normalizedStrategyName === 'wick'
  const isManualClose = !isEntry && !isTP && !isBE
  const tpPreferredStrategy =
    normalizedStrategyName === 'cond' || cfSwing01SlotTpMode.value === 'cond'
      ? 'cond'
      : 'limit_in_exchange'
  const trayKind = isEntry
    ? TRAY_KIND.CF01_ENTRY
    : isTP
      ? TRAY_KIND.CF01_TP
      : isBE
        ? TRAY_KIND.CF01_BE
        : TRAY_KIND.CF01_EXIT
  const trayIndex = isEntry
    ? 0
    : isTP
      ? 1
      : isBE
        ? 2
        : Number.parseInt(
            taskData?.params?.[TRAY_FIELD.taskIndex] ??
              taskData?.[TRAY_FIELD.taskIndex] ??
              taskIndex ??
              101,
            10,
          )

  const allowedStrategies = isEntry
    ? ['chase', 'limit_in_exchange', 'ladder', 'cond', 'twap', 'twbp', 'trail', 'btd', 'signal', 'wick', 'manual_entry']
    : isTP
      ? ['limit_in_exchange', 'cond']
      : isBE
        ? ['break_even']
        : isWick
          ? ['wick']
          : ['chase', 'limit_in_exchange', 'cond', 'break_even', 'twap', 'twbp', 'trail', 'btd', 'signal', 'wick', 'manual_exit']

  const readOnlyFields = []
  if (isEntry) {
    readOnlyFields.push('marketType', 'futuresAction', 'symbol', 'futuresSide', 'orderMode')
  } else if (isTP) {
    readOnlyFields.push(
      'marketType',
      'futuresAction',
      'symbol',
      'futuresSide',
      'orderMode',
      'amount',
      'triggerPrice',
      'triggerCondition',
    )
    if (tpPreferredStrategy === 'cond') {
      readOnlyFields.push('triggerPriceRef', 'orderType', 'orderPrice', 'timeInForce')
    } else {
      readOnlyFields.push('limitPrice', 'timeInForce', 'limitExecutionMode')
    }
  } else if (isBE) {
    readOnlyFields.push('symbol', 'closeSide', 'amountType', 'amount', 'triggerType')
  } else if (isManualClose) {
    readOnlyFields.push(
      'marketType',
      'futuresAction',
      'symbol',
      'futuresSide',
      'orderMode',
      'closeSide',
    )
  }

  const limitInfo = cfSwing01SlotGetCfLimitInfo({
    isEntry,
    isAutoStrategy,
    editingTaskId: taskData?.task_id || null,
  })

  const totalDigits = limitInfo.type === 'ENTRY' ? 2 : 4
  const entryPrice = Number.isFinite(avgEntryPriceForAlias.value)
    ? avgEntryPriceForAlias.value
    : parseFloat(taskData?.entryPrice || 0)
  const tpTriggerPriceRaw = cfSwing01SlotResolveTpTriggerPrice(entryPrice)
  const tpTriggerPrice =
    tpTriggerPriceRaw > 0 ? parseFloat(tpTriggerPriceRaw.toPrecision(6)) : 0
  const autoTpPrice =
    tpTriggerPrice > 0
      ? tpTriggerPrice
      : undefined
  const preferredStrategy = isEntry
    ? 'chase'
    : isTP
      ? tpPreferredStrategy
      : isBE
        ? 'break_even'
        : isWick
          ? 'wick'
          : 'chase'
  const taskStrategyName = String(taskData?.strategy_name || '')
    .trim()
    .toLowerCase()
  const resolvedPreferredStrategy = allowedStrategies.includes(taskStrategyName)
    ? taskStrategyName
    : resolvePlanSubTaskDefaultConfigPage({
        planScopeKey: props.planType,
        trayKind,
        allowedStrategies,
        fallbackStrategy: preferredStrategy,
      })
  const configTitle = isEntry
    ? tGlobal('plan.plan_slot_cfswing01.tooltip.is_entry', { p0: props.slotData.index })
    : isTP
      ? tGlobal('plan.plan_slot_cfswing01.tooltip.is_tp', { p0: props.slotData.index })
      : isBE
        ? tGlobal('plan.plan_slot_cfswing01.tooltip.is_be', { p0: props.slotData.index })
        : isWick
          ? tGlobal('plan.plan_slot_cfswing01.text.is_wick', { p0: props.slotData.index })
          : tGlobal('plan.plan_slot_cfswing01.text.chicken_feet_position_param0_manual_closing', { p0: props.slotData.index })

  return {
    marketType: 'FUTURES',
    strategy_name: resolvedPreferredStrategy,
    futuresAction: isEntry ? 'OPEN' : 'CLOSE',
    futuresSide: isEntry ? (isLongPlan ? 'BUY' : 'SELL') : isLongPlan ? 'SELL' : 'BUY',
    orderMode: isEntry ? cfSwing01SlotGetOrderModeLocal() || 'BY_QUOTE' : 'BY_BASE',
    symbol: symbolBase,
    quote_currency: symbolQuote,
    ...(symbolDexType
      ? {
          hyperliquidDexType: symbolDexType,
          hyperliquid_dex_type: symbolDexType,
        }
      : {}),
    closeSide: isLongPlan ? 'LONG' : 'SHORT',
    beCloseSide: isLongPlan ? 'LONG' : 'SHORT',
    ...(isBE
      ? {
          beExecutionType: 'MARKET_MONITOR',
          bePremiumType: props.planParams?.bePremiumType || 'DEFAULT_USDT',
          bePremiumRate: props.planParams?.bePremiumRate ?? 0.05,
          beTriggerRoi: props.planParams?.beTriggerRoi ?? 2.0,
          beTriggerType: 'ROI',
          beAmountType: 'COIN',
        }
      : {}),
    ...(isTP && tpPreferredStrategy === 'cond'
      ? {
          side: isLongPlan ? 'SELL' : 'BUY',
          triggerPriceRef: 'LAST',
          triggerPrice: tpTriggerPrice,
          triggerCondition: isLongPlan ? '>=' : '<=',
          orderType: 'MARKET',
          orderPrice: 0,
          timeInForce: 'GTC',
          limitExecutionMode: 'LIMIT',
        }
      : {}),
    ...(isTP && tpPreferredStrategy !== 'cond'
      ? {
          limitPrice: autoTpPrice || 0,
          timeInForce: 'GTC',
          limitExecutionMode: 'LIMIT',
          triggerPrice: 0,
          triggerCondition: isLongPlan ? '>=' : '<=',
        }
      : {}),
    ...(limitInfo?.type === 'EXIT'
      ? {
          amount: limitInfo.remaining,
        }
      : {}),
    ...(isManualClose && Number.isFinite(entryPrice) && entryPrice > 0
      ? {
          _manualEntryAvgPrice: entryPrice,
        }
      : {}),
    _configTitle: configTitle,
    _headerMeta: {
      mode: 'LIMIT',
      rows: [
        {
          label: limitInfo.label,
          value: Number.isFinite(limitInfo.remaining)
            ? Number(limitInfo.remaining.toFixed(totalDigits))
            : 0,
          total: Number.isFinite(limitInfo.total)
            ? Number(limitInfo.total.toFixed(totalDigits))
            : 0,
          unit: limitInfo.unit,
          warn: limitInfo.remaining < (limitInfo.warnThreshold || 0),
        },
      ],
    },
    _preferredStrategy: resolvedPreferredStrategy,
    _limitInfo: limitInfo,
    _allowedStrategies: allowedStrategies,
    _readOnlyFields: [...readOnlyFields, 'instant'],
    instant: false,
    _allowManualEntry: isEntry,
    _allowManualExit: isManualClose,
    _wickConstraints: cfSwing01SlotBuildCfWickConstraints({ isEntry, limitInfo }),
    _trayMeta: {
      [TRAY_FIELD.slotIndex]: props.slotData.index,
      [TRAY_FIELD.taskIndex]: trayIndex,
      [TRAY_FIELD.kind]: trayKind,
    },
    [TRAY_FIELD.slotIndex]: props.slotData.index,
    [TRAY_FIELD.taskIndex]: trayIndex,
    [TRAY_FIELD.kind]: trayKind,
  }
}

const cfSwing01SlotHandleLock = () => {
  if (isSlotFullyClosed.value) return
  emit('lock-toggle', { slotIndex: props.slotData.index })
}

const cfSwing01SlotHandleAutoCloseOrdersToggle = () => {
  if (isAutoCloseOrdersToggleDisabled.value) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }
  emit('toggle-auto-close-orders', {
    slotIndex: props.slotData.index,
    nextPaused: !isAutoCloseOrdersPaused.value,
  })
}

const cfSwing01SlotHandleMassClose = (mode) => {
  if (!cfSwing01SlotShouldShowHeaderCloseButtons.value) return
  if (cfSwing01SlotHeaderCloseDisabled.value) return
  emit('slot-mass-close', {
    slotIndex: props.slotData.index,
    mode,
  })
}

const cfSwing01SlotHandleAddTask = () => {
  if (props.isPlanTerminal) return
  if (!isEntryEnded.value) return
  emit('add-task', {
    slotIndex: props.slotData.index,
    trayKind: TRAY_KIND.CF01_EXIT,
    placeholderStrategy: 'placeholder',
    minTaskIndex: 101,
    bootstrapCount: 1,
  })
}

const cfSwing01SlotHandleBodyClick = (task, taskIndex) => {
  if (props.isPlanTerminal) return
  if (props.isOptimisticPlan) return
  if (props.isSeqDisabled) return
  if (isTrayFilledTask(task)) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }

  const passedIndex = Number.parseInt(taskIndex, 10)
  const realIndex = Number.isFinite(passedIndex) && passedIndex >= 0
    ? passedIndex
    : cfSwing01SlotGetRealTaskIndex(task)

  if (task.isPlaceholder) {
    // 传递 taskData 以便 App.vue 能识别是 alert 还是 chase 等默认值
    emit('configure-slot', {
      slotIndex: props.slotData.index,
      taskIndex: realIndex,
      taskData: task,
      slotMeta: cfSwing01SlotBuildCfSlotMeta({ taskIndex: realIndex, taskData: task }),
    })
  }
}

/* 修改开始：重构 cfSwing01SlotHandleRemoveTask，增加 DRAFT 阶段的重置逻辑 */
const cfSwing01SlotHandleRemoveTask = async (task) => {
  if (props.isPlanTerminal) return
  if (isTrayFilledTask(task)) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }

  const taskId = task?.task_id
  const realIndex = props.slotData.tasks.findIndex((t) => t === task || t.task_id === taskId)

  if (realIndex !== -1 || taskId) {
    emit('remove-task', {
      slotIndex: props.slotData.index,
      taskIndex: realIndex,
      taskId,
    })
  }
}

const cfSwing01SlotHandleRemoveSlot = () => {
  if (props.isPlanTerminal) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }
  emit('remove-slot', { slotIndex: props.slotData.index })
}

const cfSwing01SlotHandleEntrySubSlotClick = () => {
  if (props.isPlanTerminal) return
  if (props.isOptimisticPlan) return
  if (isTrayFilledTask(cfSwing01SlotEntryTrayPlaceholder.value)) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }
  if (props.isSeqDisabled) return
  emit('configure-slot', {
    slotIndex: props.slotData.index,
    taskIndex: 0,
    slotMeta: cfSwing01SlotBuildCfSlotMeta({ taskIndex: 0, forceType: 'ENTRY' }),
  })
}

// ============================
// CFswing01 子卡槽展开状态记忆（TP / BE）
// 目标：补发导致 task_id 变化后，仍继承同卡槽的展开/折叠状态
// ============================
const CFSWING01_SUBSLOT_TYPES = ['tp', 'be']

const cfSwing01SlotSubSlotExpandStorageKey = computed(() => {
  const slotIndex = props.slotData?.index
  const planKey = String(props.planId || props.planType || '').trim()
  if (!planKey || slotIndex === undefined || slotIndex === null) return ''
  return `cfswing01_subslot_expand:${planKey}:slot:${slotIndex}`
})

const cfSwing01SlotNormalizeSubSlotExpandState = (raw) => {
  const base = { tp: false, be: false }
  if (!raw || typeof raw !== 'object') return base
  return {
    tp: !!raw.tp,
    be: !!raw.be,
  }
}

const cfSwing01SlotSubSlotExpandState = ref(cfSwing01SlotNormalizeSubSlotExpandState(null))

const cfSwing01SlotReadSubSlotExpandState = (storageKey) => {
  if (!storageKey) return null
  try {
    const raw = localStorage.getItem(storageKey)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    return cfSwing01SlotNormalizeSubSlotExpandState(parsed)
  } catch {
    return null
  }
}

const cfSwing01SlotPersistSubSlotExpandState = (storageKey, state) => {
  if (!storageKey) return
  try {
    localStorage.setItem(storageKey, JSON.stringify(cfSwing01SlotNormalizeSubSlotExpandState(state)))
  } catch {
    //
  }
}

const cfSwing01SlotNormalizeSubSlotType = (slotType) => {
  const normalized = String(slotType || '').trim().toLowerCase()
  return CFSWING01_SUBSLOT_TYPES.includes(normalized) ? normalized : ''
}

const cfSwing01SlotGetSubSlotTaskId = (slotType) => {
  const normalized = cfSwing01SlotNormalizeSubSlotType(slotType)
  if (normalized === 'tp') return String(tpTask.value?.task_id || '').trim()
  if (normalized === 'be') return String(beTask.value?.task_id || '').trim()
  return ''
}

const cfSwing01SlotHasRealTaskId = (taskId) => {
  const normalized = String(taskId || '').trim()
  if (!normalized) return false
  const tasks = props.slotData.tasks || []
  return tasks.some((t) => String(t?.task_id || '').trim() === normalized)
}

const cfSwing01SlotSetSubSlotExpandState = (slotType, expanded) => {
  const normalized = cfSwing01SlotNormalizeSubSlotType(slotType)
  if (!normalized) return
  const nextState = {
    ...cfSwing01SlotSubSlotExpandState.value,
    [normalized]: !!expanded,
  }
  cfSwing01SlotSubSlotExpandState.value = nextState
  cfSwing01SlotPersistSubSlotExpandState(cfSwing01SlotSubSlotExpandStorageKey.value, nextState)
}

const cfSwing01SlotApplySubSlotExpandToTask = (slotType, taskId, retries = 5) => {
  const normalizedType = cfSwing01SlotNormalizeSubSlotType(slotType)
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedType || !normalizedTaskId) return
  if (cfSwing01SlotGetSubSlotTaskId(normalizedType) !== normalizedTaskId) return

  const shouldExpand = !!cfSwing01SlotSubSlotExpandState.value[normalizedType]
  setTaskExpanded(normalizedTaskId, shouldExpand)

  if (retries <= 0) return
  const isApplied = expandedTaskIds.value.has(normalizedTaskId) === shouldExpand
  if (isApplied) return

  setTimeout(() => {
    cfSwing01SlotApplySubSlotExpandToTask(normalizedType, normalizedTaskId, retries - 1)
  }, 30)
}

const cfSwing01SlotHandleSubSlotToggleExpand = (slotType, taskId) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return
  // 仅真实任务参与记忆，避免占位态污染偏好。
  if (!cfSwing01SlotHasRealTaskId(normalizedTaskId)) return

  toggleTaskExpand(normalizedTaskId)
  nextTick(() => {
    const expanded = expandedTaskIds.value.has(normalizedTaskId)
    cfSwing01SlotSetSubSlotExpandState(slotType, expanded)
  })
}

watch(
  () => cfSwing01SlotSubSlotExpandStorageKey.value,
  (newKey, oldKey) => {
    const stored = cfSwing01SlotReadSubSlotExpandState(newKey)
    if (stored) {
      cfSwing01SlotSubSlotExpandState.value = stored
    } else if (oldKey && newKey) {
      cfSwing01SlotPersistSubSlotExpandState(newKey, cfSwing01SlotSubSlotExpandState.value)
    } else {
      // 首次无持久化时，从当前可见任务推断一次初值
      const inferred = {
        ...cfSwing01SlotSubSlotExpandState.value,
      }
      CFSWING01_SUBSLOT_TYPES.forEach((slotType) => {
        const id = cfSwing01SlotGetSubSlotTaskId(slotType)
        if (!id) return
        inferred[slotType] = expandedTaskIds.value.has(id)
      })
      cfSwing01SlotSubSlotExpandState.value = cfSwing01SlotNormalizeSubSlotExpandState(inferred)
    }

    nextTick(() => {
      CFSWING01_SUBSLOT_TYPES.forEach((slotType) => {
        const id = cfSwing01SlotGetSubSlotTaskId(slotType)
        if (!id) return
        cfSwing01SlotApplySubSlotExpandToTask(slotType, id)
      })
    })
  },
  { immediate: true },
)

const cfSwing01SlotWatchSubSlotTaskIdChange = (slotType, taskIdGetter) => {
  watch(
    () => String(taskIdGetter() || '').trim(),
    (newId, oldId) => {
      if (!isCfSwing01.value) return
      const normalizedNewId = String(newId || '').trim()
      const normalizedOldId = String(oldId || '').trim()
      if (!normalizedNewId || normalizedNewId === normalizedOldId) return
      cfSwing01SlotApplySubSlotExpandToTask(slotType, normalizedNewId)
    },
    { immediate: true },
  )
}

cfSwing01SlotWatchSubSlotTaskIdChange('tp', () => tpTask.value?.task_id)
cfSwing01SlotWatchSubSlotTaskIdChange('be', () => beTask.value?.task_id)

watch(
  () => entryTask.value?.status,
  (newStatus) => {
    // 仅针对 鸡爪策略 (CFswing01)
    if (!isCfSwing01.value) return
    if (props.isPlanTerminal) return

    // 只有当建仓单进入结束态时，才允许后续卡槽/手动平仓区逻辑
    if (!ENTRY_TERMINAL_STATUSES.includes(newStatus)) return
    if (hasSeededInitialManualPlaceholder.value) return

    const tasks = props.slotData.tasks || []
    const hasManualExit = tasks.some(
      (t) =>
        !t.isPlaceholder &&
        t.task_id !== entryTask.value?.task_id &&
        cfSwing01SlotIsManualAreaTask(t) &&
        !t.params?._is_automated,
    )
    const hasManualPlaceholder = tasks.some(
      (t) => t.isPlaceholder && cfSwing01SlotIsManualAreaTask(t),
    )

    if (hasManualExit || hasManualPlaceholder) {
      hasSeededInitialManualPlaceholder.value = true
      cfSwing01SlotWriteSeedFlag(true)
      return
    }

    // 仅首次补齐一个手动平仓空槽，后续允许用户删到 0 个。
    setTimeout(() => {
      emit('add-task', {
        slotIndex: props.slotData.index,
        trayKind: TRAY_KIND.CF01_EXIT,
        placeholderStrategy: 'placeholder',
        minTaskIndex: 101,
        bootstrapCount: 1,
      })
      hasSeededInitialManualPlaceholder.value = true
      cfSwing01SlotWriteSeedFlag(true)
    }, 200)
  },
  { immediate: true },
)

watch(
  [() => props.planId, () => props.slotData.index],
  () => {
    hasSeededInitialManualPlaceholder.value = cfSwing01SlotReadSeedFlag()
    hasAutoAliasInjected.value = false
    hasAutoCloseAliasInjected.value = false
    hasAutoCollapsedAfterClose.value = false
    isManualAreaVisible.value = false
    cfSwing01SlotClearAutoCollapseAfterCloseTimer()
    cfSwing01SlotClearManualAreaRevealTimer()
  },
  { immediate: true },
)

watch(
  [() => isSlotFullyClosed.value, () => props.slotData.isLocked],
  ([closed, locked]) => {
    if (!closed || props.isPlanTerminal) return
    if (!locked) {
      emit('lock-toggle', {
        slotIndex: props.slotData.index,
        forceLocked: true,
        silent: true,
      })
    }
  },
  { immediate: true },
)

watch(
  () => isEntryEnded.value,
  (ended) => {
    cfSwing01SlotClearManualAreaRevealTimer()
    if (!ended) {
      isManualAreaVisible.value = false
      return
    }

    manualAreaRevealTimer = setTimeout(() => {
      manualAreaRevealTimer = null
      if (!isEntryEnded.value) return
      isManualAreaVisible.value = true
    }, 500)
  },
  { immediate: true },
)

watch(
  () => props.slotData.title,
  (title) => {
    if (String(title || '').trim()) {
      hasAutoAliasInjected.value = true
    }
  },
  { immediate: true },
)

watch(
  [() => isEntryAliasReady.value, () => entryAliasText.value, isPlanSlotAutoAliasEnabled],
  ([ready, aliasText, enabled]) => {
    if (!enabled) return
    if (!ready) return
    if (hasAutoAliasInjected.value) return
    if (String(props.slotData.title || '').trim()) return
    if (!String(aliasText || '').trim()) return
    hasAutoAliasInjected.value = true
    emit('update-slot-title', {
      slotIndex: props.slotData.index,
      title: aliasText,
      autoGenerated: true,
    })
  },
  { immediate: true },
)

watch(
  [() => isSlotFullyClosed.value, isPlanSlotAutoAliasEnabled],
  ([closed, enabled]) => {
    if (!enabled) return
    if (!closed) {
      hasAutoCloseAliasInjected.value = false
      cfSwing01SlotClearAutoCollapseAfterCloseTimer()
      return
    }
    if (hasAutoCloseAliasInjected.value) return
    if (String(props.slotData.title || '').trim() && props.slotData.title_auto !== true) return

    const nextCloseAliasText = closeAliasText.value
    hasAutoAliasInjected.value = true
    hasAutoCloseAliasInjected.value = true
    if (String(props.slotData.title || '').trim() === nextCloseAliasText) return
    emit('update-slot-title', {
      slotIndex: props.slotData.index,
      title: nextCloseAliasText,
      autoGenerated: true,
    })
  },
  { immediate: true },
)

watch(
  () => isSlotFullyClosed.value,
  (closed) => {
    if (!closed) {
      cfSwing01SlotClearAutoCollapseAfterCloseTimer()
      return
    }
    if (hasAutoCollapsedAfterClose.value) return

    cfSwing01SlotClearAutoCollapseAfterCloseTimer()
    autoCollapseAfterCloseTimer = setTimeout(() => {
      autoCollapseAfterCloseTimer = null
      hasAutoCollapsedAfterClose.value = true
      if (!isSlotFullyClosed.value) return
      if (isExpanded.value) {
        toggleExpand()
      }
    }, 30000)
  },
  { immediate: true },
)

// 判断是否为视觉上的“空槽位”（无任务或仅有占位符）
useCfSwingMergeAutoAlias(() => ({
  slot: props.slotData,
  entryId: entryTask.value?.task_id,
  ready: isEntryAliasReady.value,
  enabled: isPlanSlotAutoAliasEnabled.value,
  aliasText: isSlotFullyClosed.value ? closeAliasText.value : entryAliasText.value,
}), emit)

const isSlotEmpty = computed(() => {
  if (!props.slotData.tasks || props.slotData.tasks.length === 0) return true
  // 只要有一个是非 placeholder 的实任务，就不算空
  return props.slotData.tasks.every((t) => t.isPlaceholder)
})
</script>

<template>
  <PlanSlotBase
    :class="{ 'linked-highlight-gold': isControlTargetHighlighted }"
    :isLocked="slotData.isLocked"
    :isExpanded="isExpanded"
    :isPlanTerminal="isPlanTerminal"
    :statsPanelVisible="isCfSwing01 && isStatsPanelOpen"
    :aliasEnabled="true"
    :aliasTitle="slotData.title || ''"
    :aliasSlotIndex="slotData.index"
    @toggle-expand="toggleExpand"
    @update-slot-title="emit('update-slot-title', $event)"
  >
    <template #header-left>
      <PlanSlotDispatchButton :plan-id="planId" :slot-data="slotData"
        :disabled="isPlanStopping || isPlanTerminal || isOptimisticPlan || Boolean(activeContext)" />
      <span class="slot-index">{{ slotLabel }}</span>
    </template>
    <template #header-right>
      <span v-if="slotData.title" class="slot-title-tag">{{ slotData.title }}</span>
      <button
        v-if="cfSwing01SlotShouldShowHeaderCloseButtons"
        class="slot-header-chip-btn"
        :class="{
          'is-active': cfSwing01SlotManualCloseMode === 'CHASE',
          'is-hover-sync': cfSwing01SlotHeaderHoverCloseMode === 'CHASE',
        }"
        :title="$t('plan.plan_slot_cfswing01.tooltip.slot_chase_close')"
        :disabled="cfSwing01SlotHeaderCloseDisabled"
        @click.stop="cfSwing01SlotHandleMassClose('CHASE')"
      >
        {{ $t('plan.plan_slot_cfswing01.text.slot_chase_close') }}
      </button>
      <button
        v-if="cfSwing01SlotShouldShowHeaderCloseButtons"
        class="slot-header-chip-btn"
        :class="{
          'is-active': cfSwing01SlotManualCloseMode === 'MARKET',
          'is-hover-sync': cfSwing01SlotHeaderHoverCloseMode === 'MARKET',
        }"
        :title="$t('plan.plan_slot_cfswing01.tooltip.slot_market_close')"
        :disabled="cfSwing01SlotHeaderCloseDisabled"
        @click.stop="cfSwing01SlotHandleMassClose('MARKET')"
      >
        {{ $t('plan.plan_slot_cfswing01.text.slot_market_close') }}
      </button>
    </template>

    <template #action-stats-toggle>
      <button
        v-if="isCfSwing01"
        class="slot-action-btn stats-toggle-btn"
        :class="{ active: isStatsPanelOpen }"
        @click.stop="isStatsPanelOpen = !isStatsPanelOpen"
        :title="$t('plan.plan_slot_cfswing01.tooltip.view_position_statistics')"
      >
        <SlotIconStatsToggle />
      </button>
    </template>

    <template #action-auto-close-toggle>
      <button
        v-if="isCfSwing01"
        class="slot-action-btn auto-close-orders-toggle-btn"
        :class="{ active: isAutoCloseOrdersPaused }"
        :disabled="isAutoCloseOrdersToggleDisabled"
        @click.stop="cfSwing01SlotHandleAutoCloseOrdersToggle"
        :title="
          isAutoCloseOrdersPaused
            ? $t('plan.plan_slot_cfswing01.tooltip.resume_auto_close_orders')
            : $t('plan.plan_slot_cfswing01.tooltip.pause_auto_close_orders')
        "
      >
        <svg
          class="slot-auto-close-icon"
          viewBox="0 0 16 16"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
          focusable="false"
        >
          <path class="slot-auto-close-body" d="M8 1.7V3.3" />
          <path
            class="slot-auto-close-body"
            d="M4.25 4.1H11.75C12.94 4.1 13.9 5.06 13.9 6.25V10.05C13.9 11.24 12.94 12.2 11.75 12.2H4.25C3.06 12.2 2.1 11.24 2.1 10.05V6.25C2.1 5.06 3.06 4.1 4.25 4.1Z"
          />
          <circle class="slot-auto-close-eye" cx="5.8" cy="8.15" r="1.12" />
          <circle class="slot-auto-close-eye" cx="10.2" cy="8.15" r="1.12" />
          <line
            v-if="isAutoCloseOrdersPaused"
            class="slot-auto-close-slash"
            x1="2.55"
            y1="12.85"
            x2="13.45"
            y2="3.15"
          />
        </svg>
      </button>
    </template>

    <template #action-lock>
      <button
        v-if="isCfSwing01"
        class="slot-action-btn slot-action-btn--lock lock-btn"
        :title="isSlotFullyClosed ? $t('plan.plan_slot_cfswing01.text.is_slot_fully_closed') : $t('plan.plan_slot_cfswing01.text.lock_slash_unlock_position')"
        @click.stop="cfSwing01SlotHandleLock"
      >
        <SlotIconLock :locked="slotData.isLocked" />
        <div v-if="showUnlockHint" class="slot-unlock-hint-bubble">{{ $t('plan.plan_slot_cfswing01.text.unlock_position_first') }}</div>
      </button>
    </template>

    <template #action-add>
      <button
        v-if="isCfSwing01 && isEntryEnded && !isPlanTerminal"
        class="slot-action-btn slot-action-btn--add add-btn"
        @click.stop="cfSwing01SlotHandleAddTask"
        :title="$t('plan.plan_slot_cfswing01.tooltip.add_task')"
      >
        <SlotIconAdd />
      </button>
    </template>

    <template #action-remove-slot>
      <button
        v-if="isCfSwing01 && isSlotEmpty && !entryTask && props.isLast"
        class="slot-action-btn slot-action-btn--remove remove-slot-btn"
        @click.stop="cfSwing01SlotHandleRemoveSlot"
      >
        <SlotIconRemove />
      </button>
    </template>

    <template #stats-panel>
      <div class="stat-grid-row">
        <div class="stat-item">
          <span class="stat-label">{{ $t('plan.plan_slot_cfswing01.text.position_closing_progress') }}</span>
          <span class="stat-value">{{ slotStats.progressStr }}</span>
        </div>
        <div class="stat-item">
          <span class="stat-label"
            >{{ $t('plan.plan_slot_cfswing01.text.realized_profit_loss') }}
            <span class="eye-icon" @click="showRealizedPnl = !showRealizedPnl">👁</span></span
          >
          <span
            class="stat-value"
            :class="{
              'text-green': slotStats.realizedPnl > 0,
              'text-red': slotStats.realizedPnl < 0,
            }"
          >
            {{ showRealizedPnl ? slotStats.realizedPnl.toFixed(2) + ' U' : '***' }}
          </span>
        </div>
      </div>
      <div class="stat-grid-row">
        <div class="stat-item stat-item-paired">
          <div class="stat-mini-item">
            <span class="stat-label">{{ slotStats.avgLabel }}</span>
            <span class="stat-value">{{
              slotStats.avgEntry > 0 ? slotStats.avgEntry.toFixed(2) : '--'
            }}</span>
          </div>
          <div class="stat-mini-item stat-mini-item-cost">
            <span class="stat-label">{{ $t('plan.plan_slot_cfswing01.text.entry_cost') }}</span>
            <span class="stat-value">{{ slotCostDisplayText }}</span>
          </div>
        </div>
        <div class="stat-item">
          <span class="stat-label"
            >{{ $t('plan.plan_slot_cfswing01.text.unrealized_profit_loss') }}
            <span class="eye-icon" @click="showUnrealizedPnl = !showUnrealizedPnl">👁</span></span
          >
          <span class="stat-value">
            {{ showUnrealizedPnl ? slotStats.unrealizedPnl.toFixed(2) + ' U' : '***' }}
          </span>
        </div>
      </div>
    </template>
    <!-- CFswing01 SubSlots -->
    <div v-if="isCfSwing01" class="cf-subslot-container">
      <div class="subslot-rows">
        <div class="subslot-row">
          <div class="side-badge entry">ENTRY</div>
          <div class="content-area">
            <template v-if="entryTask">
              <TaskCard
                :task="entryTask"
                :class="getTaskClasses(entryTask)"
                :isExpanded="expandedTaskIds.has(entryTask.task_id)"
                :allTasks="activeContext ? {} : {}"
                :isSubSlot="true"
                :allowDelete="false"
                :force-cancelling-active="cfSwing01SlotPlanStoppingActive"
                @toggle-expand="toggleTaskExpand"
                @cancel-task="handleTaskCancel"
                @delete-entry="cfSwing01SlotHandleRemoveTask"
              >
                <template #header-right-actions>
                  <TaskCardAction_TwapForceFillRemaining :task="entryTask" />
                </template>
              </TaskCard>
            </template>
            <div
              v-else
              class="empty-slot-hint sub-empty"
              :class="[
                {
                  'disabled-placeholder':
                    isSeqDisabled ||
                    isOptimisticPlan ||
                    isTrayFilledTask(cfSwing01SlotEntryTrayPlaceholder),
                },
                { 'editing-glow': isEditingTask(0) },
              ]"
              :title="
                isTrayFilledTask(cfSwing01SlotEntryTrayPlaceholder)
                  ? cfSwing01SlotEntryPlaceholderText
                  : isOptimisticPlan
                  ? $t('plan.plan_slot_scaled.text.wait_backend_create_then_configure')
                  : ''
              "
              :style="isOptimisticPlan || isTrayFilledTask(cfSwing01SlotEntryTrayPlaceholder) ? 'pointer-events: none;' : ''"
              :data-tray-debug="getTrayDebugTextFromIndex(0)"
              @click="cfSwing01SlotHandleEntrySubSlotClick"
            >
              <span>{{ cfSwing01SlotEntryPlaceholderText }}</span>
            </div>
          </div>
        </div>

        <div class="subslot-row" v-if="cfSwing01SlotShouldShowTpTray">
          <div class="side-badge tp">TP</div>
          <div class="content-area">
            <template v-if="tpTask">
              <TaskCard
                :task="tpTask"
                :class="getTaskClasses(tpTask)"
                :isExpanded="expandedTaskIds.has(tpTask.task_id)"
                :isSubSlot="true"
                :force-cancelling-active="cfSwing01SlotPlanStoppingActive"
                @toggle-expand="(taskId) => cfSwing01SlotHandleSubSlotToggleExpand('tp', taskId)"
                @cancel-task="handleTaskCancel"
                @delete-entry="cfSwing01SlotHandleRemoveTask"
              >
                <template #header-right-actions>
                  <TaskCardAction_TwapForceFillRemaining :task="tpTask" />
                </template>
              </TaskCard>
            </template>
            <CfSwingAutoOrderReplenishButton
              v-else
              :plan-id="planId"
              :slot-index="Number(slotData.index)"
              :tray-index="1"
              strategy="tp"
              :placeholder="cfSwing01SlotTpTrayPlaceholder"
              :disabled="cfSwing01SlotDisableAutoOrderReplenish"
            />
          </div>
        </div>

        <div class="subslot-row" v-if="cfSwing01SlotShouldShowBeTray">
          <div class="side-badge be">BE</div>
          <div class="content-area">
            <template v-if="beTask">
              <TaskCard
                :task="beTask"
                :class="getTaskClasses(beTask)"
                :isExpanded="expandedTaskIds.has(beTask.task_id)"
                :isSubSlot="true"
                :force-cancelling-active="cfSwing01SlotPlanStoppingActive"
                @toggle-expand="(taskId) => cfSwing01SlotHandleSubSlotToggleExpand('be', taskId)"
                @cancel-task="handleTaskCancel"
                @delete-entry="cfSwing01SlotHandleRemoveTask"
              >
                <template #header-right-actions>
                  <TaskCardAction_TwapForceFillRemaining :task="beTask" />
                </template>
              </TaskCard>
            </template>
            <CfSwingAutoOrderReplenishButton
              v-else
              :plan-id="planId"
              :slot-index="Number(slotData.index)"
              :tray-index="2"
              strategy="break_even"
              :placeholder="cfSwing01SlotBeTrayPlaceholder"
              :disabled="cfSwing01SlotDisableAutoOrderReplenish"
            />
          </div>
        </div>

      </div>
    </div>

    <!-- Manual Tasks Area (CFswing01) -->
    <div v-if="isManualAreaVisible && sortedAllTasks.length > 0" class="manual-tasks-area">
      <template v-for="(task, i) in sortedAllTasks" :key="task._ui_key || task.task_id || i">
        <!-- 修改开始：增加外层容器以支持色带 -->
        <div class="manual-task-row">
          <!-- 内容区域 (如果有色带，添加 has-ribbon 类以增加左内边距) -->
          <div class="manual-task-content">
            <div
              v-if="task.isPlaceholder"
              class="empty-slot-hint"
              :class="{
                'editing-glow': cfSwing01SlotIsEditingManualPlaceholder(task),
                'disabled-placeholder': isOptimisticPlan || isTrayFilledTask(task),
              }"
              :title="
                isTrayFilledTask(task)
                  ? getTrayPlaceholderDisplayText(task, manualPlaceholderText)
                  : isOptimisticPlan
                  ? $t('plan.plan_slot_scaled.text.wait_backend_create_then_configure')
                  : ''
              "
              :style="isOptimisticPlan || isTrayFilledTask(task) ? 'pointer-events: none;' : ''"
              :data-tray-debug="cfSwing01SlotGetTrayDebugText(task)"
              @click="cfSwing01SlotHandleBodyClick(task, cfSwing01SlotGetRealTaskIndex(task))"
            >
              <span>{{ getTrayPlaceholderDisplayText(task, manualPlaceholderText) }}</span>

              <button v-if="!isTrayFilledTask(task)" class="remove-placeholder-btn" @click.stop="cfSwing01SlotHandleRemoveTask(task)">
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
              :isCpmAlertTask="false"
              :force-cancelling-active="cfSwing01SlotPlanStoppingActive"
              @toggle-expand="toggleTaskExpand"
              @cancel-task="handleTaskCancel"
              @delete-entry="cfSwing01SlotHandleRemoveTask"
            >
              <template #header-right-actions>
                <TaskCardAction_TwapForceFillRemaining :task="task" />
              </template>
            </TaskCard>
          </div>
        </div>
      </template>
    </div>
  </PlanSlotBase>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';

.stat-item-paired {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-width: 0;
}

.stat-mini-item {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.stat-mini-item-cost {
  margin-left: auto;
  justify-content: flex-end;
}
</style>
