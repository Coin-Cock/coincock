<!-- src/components/plans/PlanCard.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed, watch } from 'vue'
import api from '@/services/api/client'
import PlanSlot from '../slots/PlanSlot_CPM.vue'
import { validateCpmSpotChild, cpmSpotCostErrorMessage } from '../slots/cpmSpotCost'
import PlanCardBase, {
  usePlanRuntimeStateFromBase,
  usePnlVisibilityFromBase,
} from '../base/Base_PlanCard.vue'
import { buildAmbiguousPairPlanThumbnailRows } from './planAmbiguousPairThumbnailRows'
import {
  usePlanStore,
  TRAY_FIELD,
  CPM_MODE,
  getCpmTrayKind,
  normalizeCpmMode,
} from '@/composables/plan/usePlanStore'
import { useBaseData } from '@/composables/app/useBaseData'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'
import { parsePositionCacheKey } from '@/composables/market/positionCacheKeys'
import { fmtTime, formatPnlDisplay } from '@/components/plans/base/planDisplayFormatters'
import { useToast } from '@/composables/shared/useToast'
import { useAutoAliasPreferences } from '@/composables/user/useAutoAliasPreferences'
import { getDefaultPlanFeedMode, normalizeFeedMode } from '@/utils/feedMode'
import { requiresHyperliquidPlanLastFeed } from './hyperliquidLastFeed'
import { appendPlanTradingIdentityToPayload } from '@/composables/plan/planTradingIdentity'
import { isFormalTaskId } from '@/utils/recordId'
import { acquirePlanStartLock, releasePlanStartLock } from '@/composables/plan/usePlanStartSingleFlight'

// ===== Module: cpmCard =====
// ===== Inputs =====
const props = defineProps({
  plan: { type: Object, required: true },
  activeContext: { type: Object, default: null },
  globalTasks: { type: Object, default: () => ({}) },
  isPinned: { type: Boolean, default: false },
  planAlias: { type: String, default: '' },
  allAliases: { type: Object, default: () => ({}) },
  availableAccounts: { type: Array, default: () => [] },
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
  'start-plan',
  'copy-plan',
  'delete-plan',
  'toggle-pin',
  'update-alias',
])

const { addToast } = useToast()
const { confirmConfig, actionConfirmConfig } = useBaseData()
const { handleRefreshCpmPnl, fetchGlobalTasks } = useGlobalTasks()
const { markTaskCancelling, clearTaskCancelling } = useCancellingStatus()
const { isPlanSlotAutoAliasEnabled } = useAutoAliasPreferences()

const showFillModal = ref(false)
const isFilling = ref(false)
const isCloseTranscriptionCreating = ref(false)
const fillFilter = ref('REAL')
const fillDirections = ref(['LONG'])
const cpmCardGetSelectedAccountId = () => localStorage.getItem('trade_selected_account') || ''

const cpmCardHandlePlanFeedModeUpdate = (mode) => {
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

const cpmCardResolveSelectedAccountContext = () => {
  const selectedId = cpmCardGetSelectedAccountId()
  if (!selectedId) return { exchange: '', account: '', account_desc: '' }
  const [exchange, account] = String(selectedId).split('/')
  const accountObj = props.availableAccounts.find((a) => a.id === selectedId)
  return {
    exchange: exchange || '',
    account: account || '',
    account_desc: accountObj?.name || account || '',
  }
}

const cpmCardResolveDispatchAccountContext = (raw = {}, planParams = {}) => {
  const source = raw && typeof raw === 'object' ? raw : {}
  const fallback = planParams && typeof planParams === 'object' ? planParams : {}
  const selected = cpmCardResolveSelectedAccountContext()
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

const cpmCardBuildCopyPlanPayload = () => {
  const remotePlan = props.globalTasks[props.plan.plan_id] || props.plan || {}
  const params = remotePlan.params && typeof remotePlan.params === 'object' ? remotePlan.params : {}
  return {
    type: 'plan_both_CPM',
    planId: props.plan.plan_id,
    params: JSON.parse(JSON.stringify(params)),
  }
}

const cpmCardHandleAutoFillCPM = () => {
  if (planStatus.value.class !== 'draft' || isPlanStopping.value) return
  showFillModal.value = true
  fillFilter.value = 'REAL'

  if (props.plan && props.plan.params) {
    const def = props.plan.params.direction === 'OPEN_LONG' ? 'LONG' : 'SHORT'
    fillDirections.value = [def]
  } else {
    fillDirections.value = ['SHORT']
  }
}

const cpmCardToggleDirection = (dir) => {
  if (isFilling.value) return
  const idx = fillDirections.value.indexOf(dir)
  if (idx > -1) {
    fillDirections.value.splice(idx, 1)
  } else {
    fillDirections.value.push(dir)
  }
}

const cpmCardCloseFillModal = () => {
  if (isFilling.value) return
  showFillModal.value = false
}

const cpmCardCreateCPMTask = (pos, side, execMode, slotIndex, taskIndex, cpmMode) => {
  const trayKind = getCpmTrayKind(normalizeCpmMode(cpmMode, CPM_MODE.CLOSE))
  const params = {
    exchange: pos.exchange,
    account: pos.account,
    account_desc: pos.accountDesc,
    symbol: pos.symbol,
    quote_currency: pos.quoteCurrency,
    marketType: pos.marketType,
    side: side,
    action: 'CLOSE',
    amount: pos.amount,
    orderMode: 'BY_BASE',
    executionMode: execMode === 'CHASE' ? 'LIMIT_CHASE' : 'MARKET',
    chaseInterval: 1.0,
    triggerPrice: 0,
    _is_automated: true,
    [TRAY_FIELD.slotIndex]: slotIndex,
    [TRAY_FIELD.taskIndex]: taskIndex,
    [TRAY_FIELD.kind]: trayKind,
  }
  if (pos.exchange === 'hyperliquid' && pos.hyperliquidDexType) {
    params.hyperliquidDexType = pos.hyperliquidDexType
    params.hyperliquid_dex_type = pos.hyperliquidDexType
  }
  return {
    task_id: `cpm_auto_${Date.now()}_${Math.random().toString(36).substr(2, 5)}`,
    strategy_name: 'chase',
    status: 'WAITING_DISPATCH',
    progress: tGlobal('plan.plan_card_cpm.progress.progress'),
    isPlaceholder: false,
    params,
  }
}

const cpmCardAutoFillCPM = async (mode, filterType = 'REAL', targetDirections = []) => {
  const plan = props.plan
  if (!plan || plan.type !== 'plan_both_CPM') return

  if (!targetDirections || targetDirections.length === 0) {
    const defDir = plan.params.direction === 'OPEN_LONG' ? 'LONG' : 'SHORT'
    targetDirections = [defDir]
  }

  const demoKeywords = ['模拟', '仿真', '模', '拟', '仿', 'demo', 'test', 'paper', 'sandbox']
  const allPositions = []
  const processedKeys = new Set()

  for (const acc of props.availableAccounts) {
    if (acc.isBreak) continue

    const lowerName = String(acc.name || '').toLowerCase()
    const lowerId = String(acc.id || '').toLowerCase()
    const isDemoAccount = demoKeywords.some((k) => lowerName.includes(k) || lowerId.includes(k))

    if (filterType === 'REAL' && isDemoAccount) continue
    if (filterType === 'DEMO' && !isDemoAccount) continue

    const [ex, accName] = acc.id.split('/')

    try {
      await api.post('/positions/refresh', null, {
        params: { exchange: ex, account: accName, market_type: 'FUTURES' },
      })
      const res = await api.get('/positions/cache', {
        params: { exchange: ex, account: accName, market_type: 'FUTURES' },
      })
      const posData = res.data || {}

      for (const [keyStr, data] of Object.entries(posData)) {
        const parsedKey = parsePositionCacheKey(keyStr)
        if (!parsedKey || parsedKey.marketType !== 'FUTURES') continue

        const coin = parsedKey.symbol
        const quote = parsedKey.quoteCurrency
        const dexType =
          ex === 'hyperliquid'
            ? parsedKey.hyperliquidDexType || 'mainnet'
            : ''

        for (const dir of targetDirections) {
          const sideKey = dir.toLowerCase()
          const qty = parseFloat(data[sideKey] || 0)

          if (qty > 0) {
            const uniqueKey = `${ex}_${accName}_${parsedKey.marketType}_${coin}_${quote}_${dexType}_${dir}`

            if (processedKeys.has(uniqueKey)) continue
            processedKeys.add(uniqueKey)

            const orderSide = dir === 'LONG' ? 'SELL' : 'BUY'

            allPositions.push({
              exchange: ex,
              account: accName,
              accountDesc: acc.name,
              symbol: coin,
              quoteCurrency: quote,
              marketType: parsedKey.marketType,
              hyperliquidDexType: dexType,
              amount: qty,
              fullSymbol: `${coin}/${quote}`,
              orderSide: orderSide,
              posDir: dir,
            })
          }
        }
      }
    } catch (e) {
      console.error(`Fetch pos failed for ${acc.id}`, e)
    }
  }

  if (allPositions.length === 0) {
    alert(tGlobal('plan.plan_card_cpm.dialog.no_matching_position_param0_detected', { p0: filterType === 'REAL' ? tGlobal('plan.plan_card_cpm.dialog.firm_offer') : tGlobal('plan.plan_card_cpm.dialog.simulation') }))
    return
  }

  const localPlan = localPlans.value.find((p) => p.plan_id === plan.plan_id)
  if (!localPlan) {
    throw new Error('CPM plan not found in local store')
  }

  const originalSlots = Array.isArray(localPlan.slots) ? localPlan.slots : []
  const alertSlot = originalSlots.find((s) => s.index === 0)
  const slotBlueprints = []
  const draftItems = []
  if (alertSlot) {
    slotBlueprints.push({
      ...alertSlot,
      tasks: Array.isArray(alertSlot.tasks) ? [...alertSlot.tasks] : [],
    })
  }

  let startIndex = alertSlot ? 1 : 1

  if (mode === 'BY_COIN') {
    const grouped = {}
    allPositions.forEach((p) => {
      const key = `${p.fullSymbol}_${p.hyperliquidDexType || ''}_${p.posDir}`

      if (!grouped[key]) grouped[key] = []
      grouped[key].push(p)
    })

    for (const positions of Object.values(grouped)) {
      if (positions.length === 0) continue
      const first = positions[0]
      const dirLabel = first.posDir === 'LONG' ? tGlobal('plan.plan_card_cpm.text.pingduo') : tGlobal('plan.plan_card_cpm.text.flat')
      const dexSuffix =
        first.exchange === 'hyperliquid' && first.hyperliquidDexType
          ? ` [${first.hyperliquidDexType}]`
          : ''

      const slotIndex = startIndex++
      slotBlueprints.push({
        index: slotIndex,
        role: 'EXIT_TASK',
        isLocked: false,
        title: isPlanSlotAutoAliasEnabled.value ? `${first.fullSymbol}${dexSuffix} ${dirLabel}` : '',
        tasks: [],
      })
      positions.forEach((pos, idx) => {
        const task = cpmCardCreateCPMTask(
          pos,
          pos.orderSide,
          plan.params.defaultExecutionMode,
          slotIndex,
          101 + idx,
          plan.params?.cpmMode,
        )
        draftItems.push({
          slotIndex,
          taskIndex: idx,
          taskPayload: {
            ...task.params,
            strategy_name: task.strategy_name,
            progress: task.progress,
            status: 'WAITING_DISPATCH',
          },
        })
      })
    }
  } else {
    const grouped = {}
    allPositions.forEach((p) => {
      const key = `${p.exchange}/${p.account}`
      if (!grouped[key]) grouped[key] = { name: p.accountDesc, positions: [] }
      grouped[key].positions.push(p)
    })
    for (const group of Object.values(grouped)) {
      const slotIndex = startIndex++
      slotBlueprints.push({
        index: slotIndex,
        role: 'EXIT_TASK',
        isLocked: false,
        title: isPlanSlotAutoAliasEnabled.value ? group.name : '',
        tasks: [],
      })
      group.positions.forEach((pos, idx) => {
        const task = cpmCardCreateCPMTask(
          pos,
          pos.orderSide,
          plan.params.defaultExecutionMode,
          slotIndex,
          101 + idx,
          plan.params?.cpmMode,
        )
        draftItems.push({
          slotIndex,
          taskIndex: idx,
          taskPayload: {
            ...task.params,
            strategy_name: task.strategy_name,
            progress: task.progress,
            status: 'WAITING_DISPATCH',
          },
        })
      })
    }
  }

  const childDeletes = []
  originalSlots.forEach((slot) => {
    if (Number(slot?.index) === 0) return
    ;(slot?.tasks || []).forEach((task) => {
      if (!task || task.isPlaceholder) return
      if (!isFormalTaskId(task.task_id)) return
      childDeletes.push({ task_id: task.task_id })
    })
  })

  await api.patch(`/plans/${plan.plan_id}/params`, {
    slots: slotBlueprints.map((slot) => ({
      index: slot.index,
      role: slot.role,
      isLocked: !!slot.isLocked,
      title: slot.title || '',
    })),
    child_deletes: childDeletes,
  })

  localPlan.slots = slotBlueprints

  for (const item of draftItems) {
    const saveResult = await saveDraftChildConfig({
      planId: plan.plan_id,
      slotIndex: item.slotIndex,
      taskPayload: item.taskPayload,
    })
    updateSlotTask(plan.plan_id, item.slotIndex, item.taskIndex, {
      ...item.taskPayload,
      task_id: saveResult?.taskId || item.taskPayload?.task_id,
      strategy_name: item.taskPayload.strategy_name,
      status: 'WAITING_DISPATCH',
    })
  }
}

const cpmCardExecuteFill = async (mode) => {
  if (isFilling.value) return
  if (fillDirections.value.length === 0) return alert(tGlobal('plan.plan_card_cpm.dialog.select_one_closing_direction'))

  isFilling.value = true

  setTimeout(async () => {
    try {
      await cpmCardAutoFillCPM(mode, fillFilter.value, fillDirections.value)
      showFillModal.value = false

      addToast({
        preference: 'cpm_filled',
        title: tGlobal('plan.plan_card_cpm.tooltip.filling_completed'),
        message:
          tGlobal('plan.plan_card_cpm.tooltip.message'),
        type: 'warning', // 用黄色警告色引起注意
        duration: 1000,
      })
    } catch (e) {
      console.error(e)
    } finally {
      isFilling.value = false
    }
  }, 50)
}

const {
  removeTaskFromSlot,
  localPlans,
  updateSlotTask,
  createTerminalCloseTranscriptionDraft,
  saveDraftChildConfig,
  syncDraftPlanSlotsToBackend,
} = usePlanStore()

const cpmCardPnlStorageScopeKey = `plan:${String(props.plan?.plan_id || '').trim() || 'draft_cpm'}`
const { isUnrealizedPnlVisible } = usePnlVisibilityFromBase({
  defaultUnrealizedVisible: true,
  storageScopeKey: cpmCardPnlStorageScopeKey,
})

const cpmCardAddCpmSlotToPlan = () => {
  if (isPlanStopping.value) return
  if (isCpmTriggered.value) {
    cpmCardRejectTriggeredMutation()
    return
  }
  const plan = localPlans.value.find((p) => p.plan_id === props.plan.plan_id)
  if (!plan) return

  const newIndex = plan.slots.length > 0 ? Math.max(...plan.slots.map((s) => s.index)) + 1 : 1
  const previousSlotCount = Array.isArray(plan.slots) ? plan.slots.length : 0
  plan.slots.push({
    index: newIndex,
    role: plan.params?.cpmMode === 'OPEN' ? 'OPEN_TASK' : 'EXIT_TASK',
    isLocked: false,
    tasks: [],
    title: isPlanSlotAutoAliasEnabled.value
      ? tGlobal('plan.plan_card_cpm.tooltip.position_param0', { p0: newIndex })
      : '',
  })

  if (String(plan.status || '').trim().toUpperCase() !== 'DRAFT') return
  syncDraftPlanSlotsToBackend(plan.plan_id, plan).catch((error) => {
    if (Array.isArray(plan.slots) && plan.slots.length > previousSlotCount) {
      plan.slots.splice(previousSlotCount)
    }
    alert(tGlobal('plan.plan_card_cpm.dialog.operation_failed_param0', { p0: error?.response?.data?.detail || error?.message || '--' }))
  })
}

const remotePlanData = computed(() => {
  return props.globalTasks[props.plan.plan_id] || props.plan
})

const cpmCardThumbnailRows = computed(() =>
  buildAmbiguousPairPlanThumbnailRows(props.plan, {
    thumbnailRows: props.thumbnailRows,
    globalTasks: props.globalTasks,
    planAlias: props.planAlias,
  }),
)

const baseCoin = computed(() => {
  const s = props.plan.params?.symbol
  return s ? s.split('/')[0] : tGlobal('plan.plan_card_cpm.text.currency')
})

const planTitle = computed(() => 'CPM')

const planDirectionClass = computed(() => '')

// 核心：数据合并
const mergedSlots = computed(() => {
  if (!props.plan || !props.plan.slots) return []

  return props.plan.slots.map((slot) => {
    const newSlot = { ...slot, tasks: [] }

    newSlot.tasks = (slot.tasks || [])
      .map((task) => {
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
      newSlot.tasks.forEach((t) => {
        if (['WAITING', 'PENDING', 'WAITING_DISPATCH', 'WAITING_CONFIG'].includes(t.status)) {
          t.status = 'CANCELLED'
        }
      })
    }

    return newSlot
  })
})

const { planStatus, isPlanReallyOver, isPlanTerminal, isPlanStopping, currencyUnitDisplay } =
  usePlanRuntimeStateFromBase(props)
const isCpmRunning = computed(
  () => props.plan.type === 'plan_both_CPM' && planStatus.value.class === 'running',
)
const isCpmPending = computed(
  () => props.plan.type === 'plan_both_CPM' && planStatus.value.class === 'pending',
)
const isCpmTriggered = computed(() => {
  if (props.plan.type !== 'plan_both_CPM') return false
  const remote = remotePlanData.value || {}
  const remoteTriggered = remote?.plan_state?.triggered === true
  const localTriggered = props.plan?.plan_state?.triggered === true
  return remoteTriggered || localTriggered
})

const cpmCardCanCloseTranscribe = computed(() => {
  const remoteState = remotePlanData.value?.plan_state?.terminalCloseTranscription
  const localState = props.plan?.plan_state?.terminalCloseTranscription
  const state = remoteState || localState
  return state?.canTranscribe === true
})
const cpmCardShowCloseTranscriptionBtn = computed(
  () => isPlanTerminal.value && cpmCardCanCloseTranscribe.value,
)

const cpmCardHandleCloseTranscription = async () => {
  if (isCloseTranscriptionCreating.value) return
  if (!cpmCardCanCloseTranscribe.value) return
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

const cpmCardRejectTriggeredMutation = () => {
  alert(tGlobal('plan.plan_card_cpm.dialog.joint_execution_triggered_cannot_add_or_configure_new_subtasks'))
}

const cpmCardHandleOpenSettings = () => {
  if (isCpmPending.value) {
    return
  }
  if (isCpmRunning.value) {
    addToast({
      preference: 'cpm_edit',
      title: tGlobal('plan.plan_card_cpm.text.pause_current_policy_editing_policy_details_configuration'),
      message: '',
      type: 'info',
      duration: 1000,
    })
    return
  }
  emit('open-settings', props.plan)
}

const cpmCardGetAlertTaskIndex = (task) => {
  const localIdx = Number.parseInt(task?.params?._ti, 10)
  if (Number.isFinite(localIdx)) return localIdx

  const taskId = task?.task_id
  const remoteIdx = Number.parseInt(props.globalTasks?.[taskId]?.params?._ti, 10)
  if (Number.isFinite(remoteIdx)) return remoteIdx

  return Number.NaN
}

const CPM_ALERT_TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL'])
const CPM_CARD_FORMULA_PATTERN = /^(?:\s*(?:\d+|&&|\|\||!|\(|\))\s*)+$/

/* 前端公式状态计算逻辑 */
const formulaStatusInfo = computed(() => {
  if (
    props.plan.type !== 'plan_both_CPM' ||
    props.plan.params.cpmTriggerType !== 'FORMULA' ||
    !props.plan.params.cpmFormula
  ) {
    return null
  }

  const formula = props.plan.params.cpmFormula
  const alertSlot = mergedSlots.value.find((s) => s.index === 0)
  if (!alertSlot || !alertSlot.tasks) return null
  const normalizedFormula = String(formula ?? '')
    .replace(/（/g, '(')
    .replace(/）/g, ')')
    .replace(/！/g, '!')
    .trim()
  if (!CPM_CARD_FORMULA_PATTERN.test(normalizedFormula)) {
    return {
      text: tGlobal('plan.plan_card_cpm.text.parse_error'),
      color: 'var(--text-tertiary)',
      isEstablishedImmediate: false,
    }
  }
  const formulaHasNegation = normalizedFormula.includes('!')
  const remotePlanState = remotePlanData.value?.plan_state || props.plan.plan_state || {}
  const formulaSyncPending = remotePlanState?.formula_sync_pending === true
  const formulaSyncGateTs = Number(remotePlanState?.formula_sync_gate_ts || 0)

  // 1. 获取所有警报的触发状态 (Key = tray task index _ti)
  const alertStates = {}
  const alertMetaMap = {}
  let hasTriggeredInFormula = false

  alertSlot.tasks.forEach((task) => {
    if (task.isPlaceholder) return
    const trayIndex = cpmCardGetAlertTaskIndex(task)
    if (!Number.isFinite(trayIndex)) return

    const isTriggered =
      task.status === 'COMPLETED' || (task.realtime_stats && task.realtime_stats.trigger_count > 0)
    const taskStatus = String(task.status || '').toUpperCase()
    const sampleTs = Number(task?.realtime_stats?.sample_ts || 0)

    alertStates[trayIndex] = isTriggered
    alertMetaMap[trayIndex] = {
      isTriggered,
      isTerminal: CPM_ALERT_TERMINAL_STATUSES.has(taskStatus),
      sampleTs,
    }
  })

  // 2. 解析公式
  const formulaNums = [...new Set((normalizedFormula.match(/\d+/g) || []).map(Number))]
  hasTriggeredInFormula = formulaNums.some((num) => alertStates[num] === true)
  const waitingFormulaSync = formulaNums.some((num) => {
    const meta = alertMetaMap[num]
    if (!meta) return true
    if (meta.isTriggered || meta.isTerminal) return false
    if (formulaSyncPending) return true
    if (formulaSyncGateTs > 0 && meta.sampleTs < formulaSyncGateTs) return true
    if (planStatus.value.class !== 'running' && formulaHasNegation) return true
    return false
  })

  if (waitingFormulaSync) {
    return {
      text: tGlobal('plan.plan_card_cpm.text.awaiting_formula_sync'),
      color: 'var(--accent-gold)',
      isEstablishedImmediate: false,
    }
  }

  const evalStr = normalizedFormula.replace(
    /\b\d+\b/g,
    (numText) => (alertStates[Number(numText)] === true).toString(),
  )

  // 3. 尝试计算
  let isFullyMet = false
  try {
    // 仅允许 bool 和 逻辑运算符，防止注入
    // 这里环境受控，简单 eval 即可

    isFullyMet = new Function(`return ${evalStr}`)()
  } catch (e) {
    return {
      text: tGlobal('plan.plan_card_cpm.text.parse_error'),
      color: 'var(--text-tertiary)',
      isEstablishedImmediate: false,
    }
  }

  if (isFullyMet) {
    return {
      text: tGlobal('plan.plan_card_cpm.text.established'),
      color: 'var(--accent-green)',
      isEstablishedImmediate: true,
    }
  } else if (hasTriggeredInFormula) {
    return {
      text: tGlobal('plan.plan_card_cpm.text.partially_established'),
      color: 'var(--accent-gold)',
      isEstablishedImmediate: false,
    }
  } else {
    return {
      text: tGlobal('plan.plan_card_cpm.text.not_established'),
      color: 'var(--text-tertiary)',
      isEstablishedImmediate: false,
    }
  }
})

const cpmPanelData = computed(() => {
  if (props.plan.type !== 'plan_both_CPM') return null
  const stats = remotePlanData.value.realtime_stats || {}

  // 默认为 true，只有后端明确返回 false 时才显示未完成
  let allPlannedQtyCovered = true
  if (stats.is_covered !== undefined) {
    allPlannedQtyCovered = stats.is_covered
  }

  // 获取所有非 alert 类型的子任务
  const exitTasks = Object.values(props.globalTasks).filter(
    (t) => t.parent_id === props.plan.plan_id && t.strategy_name !== 'alert',
  )

  for (const task of exitTasks) {
    const planned = parseFloat(task.params?.amount || 0)
    // 简化逻辑：这里主要用于前端展示，后端会有更严谨的检查
    // 如果是平仓单，且计划量 > 0
    if (task.params?.action === 'CLOSE' && planned > 0) {
      // 如果子任务还没完成，粗略认为未覆盖 (或者可以结合后端返回的状态)
      if (task.status !== 'COMPLETED') {
        // 这里只是为了 UI 变色，精确逻辑依赖后端 plan_state
        // 既然目前无法轻易获取每个子任务对应的实时持仓，我们依赖后端返回的整体状态
        // 如果没有后端状态，默认 True，直到发现有未完成的任务
        // 但其实这里应该读取 plan_state 里的标志位
      }
    }
  }

  // 后端在 plan_state 里也未必有这个字段，暂时用前端逻辑：
  // 只要有正在运行的子任务，就认为还没完成覆盖
  // 或者直接使用 planStatus != COMPLETED

  // 根据文档： tGlobal('plan.plan_card_cpm.text.position_opening_status_unfinished_there_sub_task_planned_position_closing_quantity_greater_actual_position')
  // 这个判断很难在前端做，因为前端没有所有交易所的实时持仓快照。
  // 我们暂时显示一个静态值或默认值，或者利用后端传回的字段 (如果未来实现了)
  // 目前假定：只要计划在运行，且还没结束，就是 tGlobal('plan.plan_card_cpm.text.not_completed_slash_progress')

  const pollIntervalFromStats = Number(stats.position_poll_interval)
  const pollIntervalFromState = Number(remotePlanData.value.plan_state?.position_poll_interval)
  const pollIntervalFromParams = Number(props.plan.params?.cpmPositionPollSeconds)
  const normalizedPositionPollInterval = [pollIntervalFromStats, pollIntervalFromState, pollIntervalFromParams].find(
    (v) => Number.isFinite(v) && v > 0,
  ) || 1.0

  return {
    currentPnl: stats.current_pnl,
    triggerPnl: props.plan.params.cpmTriggerValue || 0,
    monitorInterval: remotePlanData.value.plan_state?.monitor_interval || 0,
    positionPollInterval: Number(normalizedPositionPollInterval.toFixed(1)),
    formulaConfirmed: remotePlanData.value.plan_state?.formula_confirmed === true,
    allPlannedQtyCovered: allPlannedQtyCovered, // 使用新逻辑
    triggerType: props.plan.params.cpmTriggerType || 'PNL',
    formula: props.plan.params.cpmFormula || '--',
  }
})

const formatPnl = (pnl) => formatPnlDisplay(pnl)

const progressWidth = computed(() => 0)

const cpmCardForceOpenAction = (payload, planParams, slotIndex) => {
  if (slotIndex === 0 || planParams?.cpmMode !== 'OPEN') return payload
  return {
    ...payload,
    futuresAction: 'OPEN',
    action: 'OPEN',
  }
}

const cpmCardHandleCpmConfirm = async ({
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
  if (isCpmTriggered.value) {
    cpmCardRejectTriggeredMutation()
    return false
  }

  const isAlertSlot = slotIndex === 0
  const normalizedPayload = cpmCardForceOpenAction(strategyPayload, plan.params, slotIndex)

  try {
    const accountCtx = cpmCardResolveDispatchAccountContext(normalizedPayload, plan.params)
    if (!await validateCpmSpotChild(planId, { ...normalizedPayload, ...accountCtx })) return false
  } catch (error) {
    alert(cpmSpotCostErrorMessage(error) || tGlobal('plan.plan_card_cpm.dialog.failed_dispatch_task_param0', {
      p0: error?.message,
    }))
    return false
  }

  if (isAlertSlot) {
    if (plan.status === 'RUNNING') {
      if (
        !confirm(
          tGlobal('plan.plan_card_cpm.dialog.modifying_running_alert_group_configuration_requires_pausing_policy_clicking_ok_automatically_pause_strategy_reset'),
        )
      ) {
        return
      }
    }
  }

  if (plan.status === 'RUNNING' || plan.status === 'PAUSED') {
    try {
      const existingTaskId = String(
        plan?.slots?.find((slot) => slot.index === slotIndex)?.tasks?.[taskIndex]?.task_id ||
          normalizedPayload?.task_id ||
          '',
      ).trim()

      const accountCtx = cpmCardResolveDispatchAccountContext(normalizedPayload, plan.params)
      const taskPayload = {
        ...normalizedPayload,
        exchange: accountCtx.exchange,
        account: accountCtx.account,
        account_desc: accountCtx.account_desc,
      }
      if (isFormalTaskId(existingTaskId)) {
        taskPayload.task_id = existingTaskId
      } else if (!isFormalTaskId(taskPayload.task_id)) {
        delete taskPayload.task_id
      }

      startOptimisticTask()
      const saveResult = await saveDraftChildConfig({
        planId,
        slotIndex,
        taskPayload,
      })
      const childId = saveResult?.taskId || taskPayload.task_id
      if (!childId) {
        throw new Error('child task id missing')
      }
      const finalConfig = {
        ...taskPayload,
        task_id: childId,
        status: 'PENDING',
      }
      finalizeOptimisticTask(finalConfig)

      const ex = accountCtx.exchange
      const acc = accountCtx.account
      if (ex && acc) {
        handleRefreshCpmPnl(plan, { exchange: ex, account: acc })
      }

      return true
    } catch (e) {
      rollbackOptimisticTask()
      alert(cpmSpotCostErrorMessage(e) || tGlobal('plan.plan_card_cpm.dialog.failed_dispatch_task_param0', { p0: e.response?.data?.detail || e.message }))
      return false
    }
  } else {
    try {
      const accountCtx = cpmCardResolveDispatchAccountContext(normalizedPayload, plan.params)
      const draftPayload = {
        ...normalizedPayload,
        ...accountCtx,
      }
      startOptimisticTask()
      const saveResult = await saveDraftChildConfig({
        planId,
        slotIndex,
        taskPayload: draftPayload,
      })
      const finalTaskId = saveResult?.taskId || draftPayload?.task_id
      if (!finalTaskId) throw new Error('draft child task id missing')
      finalizeOptimisticTask({
        ...draftPayload,
        task_id: finalTaskId,
      })
      return true
    } catch (e) {
      rollbackOptimisticTask()
      alert(cpmSpotCostErrorMessage(e) || tGlobal('plan.plan_card_cpm.dialog.failed_dispatch_task_param0', { p0: e.response?.data?.detail || e.message }))
      return false
    }
  }

}

const cpmCardBuildCpmSlotContext = (payload) => {
  const planId = props.plan.plan_id
  const plan = localPlans.value.find((p) => p.plan_id === planId) || props.plan
  if (!plan) return null

  const slotIndex = payload.slotIndex
  const taskIndex = payload.taskIndex
  const isAlertSlot = slotIndex === 0

  let mergedConfig = {}
  let planAccountId = null

  if (isAlertSlot) {
    mergedConfig = {}
    if (payload.slotMeta && typeof payload.slotMeta === 'object') {
      mergedConfig = { ...mergedConfig, ...payload.slotMeta }
    }
    mergedConfig = { ...mergedConfig, ...payload.taskData }
    mergedConfig.taskIndex = taskIndex
    mergedConfig.strategy_name = payload.taskData?.strategy_name || 'alert'
    mergedConfig.editing_task_id = payload.taskData?.task_id || null
    mergedConfig.index = 0

    if (payload.taskData?.params) {
      Object.assign(mergedConfig, payload.taskData.params)
    }

    planAccountId =
      plan.params.exchange && plan.params.account
        ? `${plan.params.exchange}/${plan.params.account}`
        : cpmCardGetSelectedAccountId() || null

  } else {
    const slot = plan.slots.find((s) => s.index === slotIndex)
    if (!slot) return null

    mergedConfig = { ...slot }
    mergedConfig.taskIndex = taskIndex

    const remotePlan = props.globalTasks[planId]
    if (remotePlan && remotePlan.plan_state && remotePlan.plan_state.slots_data) {
      mergedConfig.realtime_state = remotePlan.plan_state.slots_data[String(slotIndex)]
    }

    const defMode = plan.params.defaultExecutionMode
    const payloadStrategyName = String(payload.taskData?.strategy_name || '').trim().toLowerCase()
    const existingStrategyName = String(slot.tasks?.[taskIndex]?.strategy_name || '')
      .trim()
      .toLowerCase()
    const strategyHint = payloadStrategyName || existingStrategyName
    const shouldApplyCpmDefaultExecutionMode =
      strategyHint === '' || strategyHint === 'placeholder' || strategyHint === 'chase'

    if (defMode && shouldApplyCpmDefaultExecutionMode) {
      if (!mergedConfig.executionMode && !payload.taskData?.executionMode) {
        mergedConfig.executionMode = defMode === 'CHASE' ? 'LIMIT_CHASE' : 'MARKET'
      }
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

    if (plan.params?.cpmMode === 'OPEN') {
      mergedConfig.futuresAction = 'OPEN'
      mergedConfig.action = 'OPEN'
      mergedConfig._readOnlyFields = [
        ...new Set([...(mergedConfig._readOnlyFields || []), 'futuresAction']),
      ]
    }

    planAccountId =
      plan.params.exchange && plan.params.account
        ? `${plan.params.exchange}/${plan.params.account}`
        : null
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
    planParams: plan.params,
    planAccountId,
    availableAccounts: props.availableAccounts,
    suppressAccountSync: true,
    onConfirm: ({
      strategyPayload,
      startOptimisticTask,
      finalizeOptimisticTask,
      rollbackOptimisticTask,
    }) =>
      cpmCardHandleCpmConfirm({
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

const cpmCardHandleSlotAction = async (event, payload) => {
  if (isPlanStopping.value && (event === 'add-task' || event === 'configure-slot')) return
  if (isCpmTriggered.value && (event === 'add-task' || event === 'configure-slot')) {
    cpmCardRejectTriggeredMutation()
    return
  }

  if (event === 'remove-task') {
    try {
      await removeTaskFromSlot(props.plan.plan_id, payload.slotIndex, payload.taskIndex, {
        deleteRecord: true,
      })
    } catch (error) {
      alert(tGlobal('plan.plan_card_cpm.dialog.operation_failed_param0', { p0: error?.response?.data?.detail || error?.message || '--' }))
    }
    return
  }
  if (event === 'configure-slot' && props.plan.type === 'plan_both_CPM') {
    const preparedContext = cpmCardBuildCpmSlotContext(payload)
    if (!preparedContext) return
    emit('slot-action', { event, planId: props.plan.plan_id, payload: { preparedContext } })
    return
  } else {
    emit('slot-action', { event, planId: props.plan.plan_id, payload })
  }
}

const cpmCardHandleCpmTaskCancel = async (taskId) => {
  const plan = localPlans.value.find((p) => p.plan_id === props.plan.plan_id)
  if (!plan) return

  let targetSlotIndex = -1
  let targetTaskIndex = -1
  let taskToCancel = null

  for (const slot of plan.slots || []) {
    if (!slot.tasks) continue
    const tIdx = slot.tasks.findIndex((t) => t.task_id === taskId)
    if (tIdx !== -1) {
      targetSlotIndex = slot.index
      targetTaskIndex = tIdx
      taskToCancel = slot.tasks[tIdx]
      break
    }
  }

  if (targetSlotIndex === -1) return

  const isAlertSlot = targetSlotIndex === 0
  const isDraft = plan.status === 'DRAFT'

  if (isAlertSlot) {
    if (plan.status === 'RUNNING') {
      const msg =
        tGlobal('plan.plan_card_cpm.status.warning_canceling_running_alert_task_result') +
        tGlobal('plan.plan_card_cpm.status.policy_forced_suspension') +
        tGlobal('plan.plan_card_cpm.status.formula_confirmation_status_cleared_need_reconfigured') +
        tGlobal('plan.plan_card_cpm.status.task_card_permanently_deleted') +
        tGlobal('plan.plan_card_cpm.status.sure_want_continue')

      if (!confirm(msg)) return
    } else if (plan.status !== 'DRAFT') {
      if (!confirm(tGlobal('plan.plan_card_cpm.dialog.confirm_delete_alert_task_formula_cleared'))) return
    }

    try {
      if (plan.status !== 'DRAFT') {
        markTaskCancelling(taskId)
        await api.post(`/tasks/${taskId}/cancel`)
        await fetchGlobalTasks()

        const params = taskToCancel?.params || {}
        const ex = params.exchange
        const acc = params.account
        if (ex && acc) {
          handleRefreshCpmPnl(plan, { exchange: ex, account: acc })
        }

        if (plan.status === 'RUNNING') {
          addToast({
            preference: 'cpm_alert_removed',
            title: tGlobal('plan.plan_card_cpm.tooltip.alert_removed'),
            message: tGlobal('plan.plan_card_cpm.tooltip.message_2'),
            type: 'success',
            duration: 2000,
          })
        }
      } else {
        plan.params.cpmFormula = ''
        if (plan.plan_state) plan.plan_state.formula_confirmed = false
        await removeTaskFromSlot(plan.plan_id, targetSlotIndex, targetTaskIndex)
      }
    } catch (e) {
      clearTaskCancelling(taskId)
      alert(tGlobal('plan.plan_card_cpm.dialog.operation_failed_param0', { p0: e.message }))
    }
    return
  }

  if (!isDraft) {
    if (!confirm(tGlobal('plan.plan_card_cpm.dialog.confirm_stop_slash_cancel_task'))) return
  }

  try {
    if (!isDraft) {
      markTaskCancelling(taskId)
      await api.post(`/tasks/${taskId}/cancel`)
      await fetchGlobalTasks()
    } else {
      await removeTaskFromSlot(plan.plan_id, targetSlotIndex, targetTaskIndex)
    }

    if (!isDraft) {
      const params = taskToCancel?.params || {}
      const ex = params.exchange
      const acc = params.account
      if (ex && acc) {
        handleRefreshCpmPnl(plan, { exchange: ex, account: acc })
      } else {
        handleRefreshCpmPnl(plan)
      }
    }
  } catch (e) {
    if (e.response && e.response.status === 404) {
      clearTaskCancelling(taskId)
      if (targetSlotIndex !== -1) {
        await removeTaskFromSlot(plan.plan_id, targetSlotIndex, targetTaskIndex)

        const params = taskToCancel?.params || {}
        const ex = params.exchange
        const acc = params.account
        if (ex && acc) {
          handleRefreshCpmPnl(plan, { exchange: ex, account: acc })
        }
      }
    } else {
      clearTaskCancelling(taskId)
      alert(tGlobal('plan.plan_card_cpm.dialog.operation_failed_param0', { p0: e.message }))
    }
  }
}

const cpmCardHandleDeletePlan = () => {
  if (!actionConfirmConfig.value.planDelete || confirm(tGlobal('plan.plan_card_cpm.dialog.sure_delete_policy_record'))) {
    emit('delete-plan', props.plan.plan_id)
  }
}

const cpmCardWaitForBackendPlanReady = async (planId, { timeoutMs = 4000, intervalMs = 150 } = {}) => {
  const startedAt = Date.now()
  while (Date.now() - startedAt < timeoutMs) {
    try {
      const res = await api.get('/tasks')
      const remotePlan = res?.data?.[planId]
      const status = String(remotePlan?.status || '').trim().toUpperCase()
      if (remotePlan && status !== 'DRAFT') {
        return remotePlan
      }
    } catch (e) {
      console.warn('[CPM] wait backend ready failed:', e?.message || e)
    }

    await new Promise((resolve) => setTimeout(resolve, intervalMs))
  }
  return null
}

const cpmCardHandleStartPlanCpm = async (skipConfirm = false, silent = false) => {
  if (!acquirePlanStartLock(props.plan.plan_id)) return
  const plan = localPlans.value.find((p) => p.plan_id === props.plan.plan_id)
  if (!plan) {
    releasePlanStartLock(props.plan.plan_id)
    return
  }

  const remotePlan = props.globalTasks[plan.plan_id]

  if (plan.params.cpmTriggerType === 'PNL' && !parseFloat(plan.params.cpmTriggerValue)) {
    alert(tGlobal('plan.plan_card_cpm.dialog.cpm_plan_startup_failed_pnl_trigger_mode_total_profit_loss_threshold_cannot_0_empty'))
    return
  }
  if (plan.params.cpmTriggerType === 'FORMULA') {
    const isConfirmed =
      plan.plan_state?.formula_confirmed || remotePlan?.plan_state?.formula_confirmed
    if (!plan.params.cpmFormula || !isConfirmed) {
      alert(tGlobal('plan.plan_card_cpm.dialog.cpm_plan_startup_failed_alert_combination_mode_formula_not_set_not_confirmed_set_details'))
      return
    }
  }

  if (
    plan.params.cpmTriggerType === 'PNL' &&
    Number.isFinite(remotePlan?.realtime_stats?.current_pnl)
  ) {
    const currentPnl = remotePlan.realtime_stats.current_pnl
    const triggerVal = plan.params.cpmTriggerValue
    let willTriggerImmediately = false

    if (triggerVal > 0 && currentPnl >= triggerVal) willTriggerImmediately = true
    if (triggerVal < 0 && currentPnl <= triggerVal) willTriggerImmediately = true

    if (
      willTriggerImmediately &&
      !confirm(
        tGlobal('plan.plan_card_cpm.dialog.warning_current_total_floating_profit_loss_param0_u_reached_trigger_condition_param1_u_started', { p0: currentPnl.toFixed(2), p1: triggerVal.toFixed(2) }),
      )
    ) {
      return
    }
  }

  if (!skipConfirm && confirmConfig.value.planStart) {
    const trigStr = plan.params.cpmTriggerType === 'PNL' ? tGlobal('plan.plan_card_cpm.text.total_profit_loss') : tGlobal('plan.plan_card_cpm.text.alarm_group_formula')
    if (
      !confirm(
        tGlobal('plan.plan_card_cpm.dialog.confirm_launch_plan_strategy_type_conditional_joint_opening_closing_positions_trigger_condition_joint_opening', { p0: trigStr }),
      )
    ) {
      return
    }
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
    cpmCardHandlePlanFeedModeUpdate(planFeedMode)
    payload.append('strategy_name', plan.type)
    payload.append('feedMode', planFeedMode)

    const selectedAccountId = cpmCardGetSelectedAccountId()
    const [exchange, accName] = selectedAccountId.split('/')
    payload.append('exchange', exchange)
    payload.append('account', accName)
    const accObj = props.availableAccounts.find((a) => a.id === selectedAccountId)
    const friendlyName = accObj ? accObj.name : accName
    payload.append('account_desc', friendlyName)

    payload.append('cpmTriggerType', plan.params.cpmTriggerType)
    payload.append('cpmTriggerValue', plan.params.cpmTriggerValue || '0')
    payload.append('cpmFormula', plan.params.cpmFormula || '')
    payload.append('formula_confirmed', plan.plan_state?.formula_confirmed ? 'true' : 'false')
    payload.append('direction', plan.params.direction)
    payload.append('defaultExecutionMode', plan.params.defaultExecutionMode)
    payload.append('symbol', 'MULTI/ASSETS')
    payload.append('totalAmount', '0')
    appendPlanTradingIdentityToPayload(payload, plan.type, plan.params)
    const startPayload = {
      exchange: payload.get('exchange') || '',
      account: payload.get('account') || '',
      account_desc: payload.get('account_desc') || '',
      feedMode: planFeedMode,
    }

    const res = await api.post(`/plans/${props.plan.plan_id}/start`, startPayload)
    if (res.data && res.data.status === 'success') {
      const realTaskId = props.plan.plan_id
      plan.status = 'PENDING'
      plan._local_start_time = Date.now()
      await cpmCardWaitForBackendPlanReady(realTaskId)

      const dispatchCount = Number.parseInt(res.data?.dispatch_count, 10) || 0

      if (!silent) {
        addToast({
          preference: 'cpm_start',
          title: tGlobal('plan.plan_card_cpm.tooltip.plan_started'),
          message: tGlobal('plan.plan_card_cpm.tooltip.message_3', { p0: dispatchCount }),
          type: 'success',
          duration: 1000,
        })
      }
    }
  } catch (e) {
    alert(tGlobal('plan.plan_card_cpm.dialog.startup_failed_param0', { p0: e.response?.data?.detail || e.message }))
  } finally {
    releasePlanStartLock(props.plan.plan_id)
  }
}

const cpmCardHandleSingleStart = () => {
  if (props.activeContext) return
  cpmCardHandleStartPlanCpm()
}

const cpmCardHandleForceTrigger = async () => {
  if (isPlanStopping.value || isPlanTerminal.value || isCpmTriggered.value) return
  if (
    confirm(
      tGlobal('plan.plan_card_cpm.dialog.confirm_force_trigger_i_ignore_current_conditions_directly_trigger_execution_joint_opening_closing_positions'),
    )
  ) {
    try {
      await api.post(`/tasks/${props.plan.plan_id}/manual_trigger_cpm`)
      addToast({
        preference: 'cpm_trigger',
        title: tGlobal('plan.plan_card_cpm.tooltip.trigger_command_sent'),
        message: tGlobal('plan.plan_card_cpm.tooltip.message_4'),
        type: 'success',
      })
    } catch (e) {
      alert(tGlobal('plan.plan_card_cpm.dialog.trigger_failed_param0', { p0: e.response?.data?.detail || e.message }))
    }
  }
}

const isCpmPaused = computed(() => {
  if (props.plan.type !== 'plan_both_CPM') return false
  return planStatus.value.class === 'paused'
})

const cpmCardToggleCpmPause = async () => {
  if (isPlanStopping.value) return
  if (isCpmTriggered.value) return
  if (isCpmPaused.value) {
    // 恢复
    const remotePlan = props.globalTasks[props.plan.plan_id]
    let shouldConfirmImmediateTrigger = false
    let immediateTriggerMessage = ''

    if (
      props.plan.params?.cpmTriggerType === 'PNL' &&
      Number.isFinite(remotePlan?.realtime_stats?.current_pnl)
    ) {
      const currentPnl = remotePlan.realtime_stats.current_pnl
      const triggerVal = props.plan.params.cpmTriggerValue
      let willTriggerImmediately = false

      if (triggerVal > 0 && currentPnl >= triggerVal) willTriggerImmediately = true
      if (triggerVal < 0 && currentPnl <= triggerVal) willTriggerImmediately = true

      if (willTriggerImmediately) {
        shouldConfirmImmediateTrigger = true
        immediateTriggerMessage = tGlobal(
          'plan.plan_card_cpm.dialog.warning_current_total_floating_profit_loss_param0_u_reached_trigger_condition_param1_u_restored',
          { p0: currentPnl.toFixed(2), p1: triggerVal.toFixed(2) },
        )
      }
    }

    if (props.plan.params?.cpmTriggerType === 'FORMULA') {
      // 1. 检查确认状态 (原有逻辑)
      if (!cpmPanelData.value.formulaConfirmed) {
        alert(tGlobal('plan.plan_card_cpm.dialog.cpm_plan_recovery_failed_alarm_combination_mode_formula_not_confirmed_set_details_page'))
        return
      }

      // 2. 新增：检查公式当前是否已满足
      // 直接复用 computed 属性 formulaStatusInfo 的计算结果
      if (formulaStatusInfo.value?.isEstablishedImmediate === true) {
        shouldConfirmImmediateTrigger = true
        immediateTriggerMessage = tGlobal(
          'plan.plan_card_cpm.dialog.warning_current_alert_status_met_formula_conditions_formula_param0_status_established_restored_immediately_joint',
          { p0: props.plan.params.cpmFormula },
        )
      }
    }

    if (shouldConfirmImmediateTrigger && !confirm(immediateTriggerMessage)) {
      return
    }

    try {
      await api.post(`/tasks/${props.plan.plan_id}/resume`)
    } catch (e) {
      alert(tGlobal('plan.plan_card_cpm.dialog.recovery_failed_param0', { p0: e.response?.data?.detail || e.message }))
    }
  } else {
    // 暂停逻辑
    try {
      await api.post(`/tasks/${props.plan.plan_id}/pause`)
      addToast({
        preference: 'cpm_pause',
        title: tGlobal('plan.plan_card_cpm.tooltip.cpm_paused'),
        message:
          tGlobal('plan.plan_card_cpm.tooltip.message_5'),
        type: 'info',
        duration: 1000,
      })
    } catch (e) {
      alert(tGlobal('plan.plan_card_cpm.dialog.pause_failed_param0', { p0: e.response?.data?.detail || e.message }))
    }
  }
}

watch(
  () => props.globalTasks[props.plan.plan_id]?.plan_state?.formula_confirmed,
  (newVal, oldVal) => {
    if (
      oldVal === true &&
      newVal === false &&
      props.plan.type === 'plan_both_CPM' &&
      props.plan.params.cpmTriggerType === 'FORMULA'
    ) {
      console.log(tGlobal('plan.plan_card_cpm.text.cpm_param0_formula_confirmation_status_invalid_confirm_again', { p0: String(props.plan.plan_id || '').trim() }))
    }
  },
)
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
    :cardLayoutMode="cardLayoutMode"
    :thumbnailRows="cpmCardThumbnailRows"
    :isFiveTileColumns="isFiveTileColumns"
    :showStartBtn="planStatus.class === 'draft'"
    :startBtnDisabled="
      !!activeContext ||
      (plan.type === 'plan_both_CPM' &&
        ((plan.params.cpmTriggerType === 'PNL' && !parseFloat(plan.params.cpmTriggerValue)) ||
          (plan.params.cpmTriggerType === 'FORMULA' && !cpmPanelData?.formulaConfirmed)))
    "
    :startBtnTitle="
      plan.type === 'plan_both_CPM' &&
            ((plan.params.cpmTriggerType === 'PNL' && !parseFloat(plan.params.cpmTriggerValue)) ||
              (plan.params.cpmTriggerType === 'FORMULA' && !cpmPanelData?.formulaConfirmed))
        ? $t('plan.plan_card_cpm.text.click_small_gear_upper_left_corner_first_fill_total_profit_loss_triggers_position_closing')
        : ''
    "
    :showCopyBtn="true"
    :copyBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :copyDrawerBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :showDeleteBtn="isPlanTerminal"
    :showCancelBtn="
      (!isPlanReallyOver && !isPlanTerminal) ||
      (plan.type === 'plan_both_CPM' && plan.status === 'DRAFT')
    "
    :cancelBtnLabel="planStatus.class === 'running' ? $t('plan.plan_card_cpm.text.stopping_strategy') : $t('plan.plan_card_cpm.text.cancel_plans')"
    :cancelBtnDisabled="!!activeContext"
    :settingsBtnClass="{
      'settings-hint-gear':
        plan.type === 'plan_both_CPM' &&
        (planStatus.class === 'running' || planStatus.class === 'pending'),
      'pending-config-glow':
        plan.type === 'plan_both_CPM' &&
        plan.status === 'DRAFT' &&
        ((plan.params.cpmTriggerType === 'FORMULA' && !cpmPanelData.formulaConfirmed) ||
          (plan.params.cpmTriggerType === 'PNL' && !parseFloat(plan.params.cpmTriggerValue))),
      'warn-config-glow':
        plan.type === 'plan_both_CPM' &&
        plan.status !== 'DRAFT' &&
        ((plan.params.cpmTriggerType === 'FORMULA' && !cpmPanelData.formulaConfirmed) ||
          (plan.params.cpmTriggerType === 'PNL' && !parseFloat(plan.params.cpmTriggerValue))),
    }"
    :settingsBtnDisabled="isCpmPending"
    :settingsBtnTitle="
      plan.type === 'plan_both_CPM' && planStatus.class === 'running'
        ? $t('plan.plan_card_cpm.text.pause_current_policy_editing_policy_details_configuration')
        : $t('plan.plan_card_cpm.text.configuration_policy_details')
    "
    @open-settings="cpmCardHandleOpenSettings"
    @toggle-pin="emit('toggle-pin', plan.plan_id)"
    @update-feed-mode="cpmCardHandlePlanFeedModeUpdate"
    @update-alias="(alias) => emit('update-alias', { planId: plan.plan_id, alias })"
    @start-plan="cpmCardHandleSingleStart"
    @copy-plan="emit('copy-plan', cpmCardBuildCopyPlanPayload())"
    @delete-plan="cpmCardHandleDeletePlan"
    @cancel-plan="emit('cancel-plan', plan.plan_id)"
  >
    <template #gear-extra>
      <span
        v-if="
          plan.type === 'plan_both_CPM' &&
          ((plan.params.cpmTriggerType === 'FORMULA' && !cpmPanelData.formulaConfirmed) ||
            (plan.params.cpmTriggerType === 'PNL' && !parseFloat(plan.params.cpmTriggerValue)))
        "
        class="exclamation-icon"
      >
        !
      </span>
    </template>

    <template #tooltip-content>
      <template v-if="plan.type === 'plan_both_CPM'">
        <div class="tt-row"> {{ $t('plan.plan_card_cpm.text.joint_opening_closing_conditions_default') }} {{ cpmPanelData.triggerPnl !== 0 ? $t('plan.plan_card_cpm.text.total_p_l_based_imported_positions') : $t('plan.plan_card_cpm.text.alert_combinations_formula_based') }}
        </div>
        <div class="tt-row"> {{ $t('plan.plan_card_cpm.text.position_fixed') }} {{ plan.params?.cpmMode === 'OPEN' ? $t('plan.plan_card_cpm.text.open_a_position') : $t('plan.plan_card_cpm.text.close_position') }}
        </div>
        <div class="tt-row"> {{ $t('plan.plan_card_cpm.text.orientation_default') }} {{
            plan.params?.cpmMode === 'OPEN'
              ? plan.params?.direction === 'OPEN_LONG'
                ? $t('plan.plan_card_cpm.text.open_long')
                : $t('plan.plan_card_cpm.text.open_short')
              : plan.params?.direction === 'OPEN_LONG'
                ? $t('plan.plan_card_cpm.text.pinduo')
                : $t('plan.plan_card_cpm.text.empty')
          }}
        </div>
        <div class="tt-row"> {{ $t('plan.plan_card_cpm.text.closing_method_default') }} {{ plan.params?.defaultExecutionMode === 'MARKET' ? $t('plan.plan_card_cpm.text.market_price') : $t('plan.plan_card_cpm.text.follow_up_order_1s') }}
        </div>
        <div class="tt-divider"></div>
        <div class="tt-row"> {{ $t('plan.plan_card_cpm.text.start_time') }}{{ remotePlanData.start_time ? fmtTime(remotePlanData.start_time) : '--' }}
        </div>
        <div class="tt-row"> {{ $t('plan.plan_card_cpm.text.end_time') }}{{ remotePlanData.end_time ? fmtTime(remotePlanData.end_time) : '--' }}
        </div>
      </template>
    </template>

    <template #extra-controls>
      <!-- 只有当计划未终结时才显示“新增仓位”按钮 -->
      <button
        v-if="plan.type === 'plan_both_CPM' && !isPlanTerminal"
        class="icon-btn add-slot-btn"
        @click.stop="cpmCardAddCpmSlotToPlan()"
        :title="
          isCpmTriggered
            ? $t('plan.plan_card_cpm.tooltip.joint_execution_triggered_cannot_add_slot')
            : $t('plan.plan_card_cpm.tooltip.add_new_position')
        "
        :disabled="isPlanStopping || isCpmTriggered"
        :style="isPlanStopping || isCpmTriggered ? 'opacity: 0.3; cursor: not-allowed' : ''"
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

      <button
        v-if="
          plan.type === 'plan_both_CPM' &&
          planStatus.class === 'draft' &&
          !isPlanStopping &&
          !activeContext &&
          plan.params?.cpmMode !== 'OPEN'
        "
        class="fill-btn"
        @click.stop="cpmCardHandleAutoFillCPM()"
        :title="$t('plan.plan_card_cpm.tooltip.click_automatically_fill_currencies_default_closing_direction_accounts_slots_strategy_card')"
      >
        {{ $t('plan.plan_card_cpm.text.one_click_filling') }}
      </button>
    </template>

    <template #extra-controls-after-start>
      <button
        v-if="plan.type === 'plan_both_CPM' && !isPlanTerminal && plan.status !== 'DRAFT'"
        class="icon-btn pause-btn header-pause-btn"
        :class="{ 'is-paused': isCpmPaused }"
        @click.stop="cpmCardToggleCpmPause"
        :title="
          isCpmTriggered
            ? $t('plan.plan_card_cpm.tooltip.joint_execution_triggered_cannot_pause')
            : isCpmPaused
              ? $t('plan.plan_card_cpm.text.is_cpm_paused')
              : $t('plan.plan_card_cpm.text.pause_plan')
        "
        :disabled="isPlanStopping || isCpmTriggered"
        :style="isPlanStopping || isCpmTriggered ? 'opacity: 0.3; cursor: not-allowed' : ''"
      >
        <svg
          v-if="isCpmPaused"
          xmlns="http://www.w3.org/2000/svg"
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="currentColor"
          stroke="none"
        >
          <polygon points="5 3 19 12 5 21 5 3"></polygon>
        </svg>
        <svg
          v-else
          xmlns="http://www.w3.org/2000/svg"
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="currentColor"
          stroke="none"
        >
          <rect x="6" y="4" width="4" height="16"></rect>
          <rect x="14" y="4" width="4" height="16"></rect>
        </svg>
      </button>

      <!-- 无条件触发按钮 -->
      <button
        v-if="
          plan.type === 'plan_both_CPM' &&
          !isPlanTerminal && !isCpmTriggered &&
          (['running', 'pending', 'paused'].includes(planStatus.class) || isPlanStopping)
        "
        class="force-trigger-btn"
        @click.stop="cpmCardHandleForceTrigger"
        :title="$t('plan.plan_card_cpm.tooltip.ignore_conditions_directly_execute_joint_opening_closing_positions')"
        :disabled="isPlanStopping"
        :style="isPlanStopping ? 'opacity: 0.3; cursor: not-allowed' : ''"
      >
        {{ $t('plan.plan_card_cpm.text.unconditional_trigger') }}
      </button>

      <button
        v-if="cpmCardShowCloseTranscriptionBtn"
        class="force-trigger-btn"
        @click.stop="cpmCardHandleCloseTranscription"
        :title="$t('plan.plan_terminal_close_transcription.tooltip.button')"
        :disabled="isCloseTranscriptionCreating"
        :style="isCloseTranscriptionCreating ? 'opacity: 0.3; cursor: not-allowed' : ''"
      >
        {{ $t('plan.plan_terminal_close_transcription.text.button') }}
      </button>
    </template>

    <template #default="{ isExpanded }">
      <div v-if="plan.type === 'plan_both_CPM' && isExpanded" class="cpm-panel">
        <div class="panel-row">
          <template v-if="plan.params.cpmTriggerType === 'PNL'">
            <div class="panel-item">
              <span class="label">{{
                $t('plan.plan_card_cpm.text.current_total_floating_profit_loss_param0s_per_once', {
                  p0: cpmPanelData.positionPollInterval.toFixed(1),
                })
              }}</span>
              <button
                class="icon-btn eye-btn"
                @click.stop="isUnrealizedPnlVisible = !isUnrealizedPnlVisible"
              >
                <svg
                  v-if="isUnrealizedPnlVisible"
                  width="14"
                  height="14"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                >
                  <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                  <circle cx="12" cy="12" r="3"></circle>
                </svg>
                <svg
                  v-else
                  width="14"
                  height="14"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                >
                  <path
                    d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"
                  ></path>
                  <line x1="1" y1="1" x2="23" y2="23"></line>
                </svg>
              </button>
              <div class="dot-spacer"></div>
              <span
                class="value"
                v-if="!isUnrealizedPnlVisible"
                >***</span
              >
              <span
                class="value"
                v-else-if="String(plan.status || '').toUpperCase() === 'PENDING' || !Number.isFinite(cpmPanelData.currentPnl)"
                >{{ $t('plan.plan_card_cpm.text.waiting_for_all_pnl_data') }}</span
              >
              <span class="value" v-else>{{ formatPnl(cpmPanelData.currentPnl) }} U</span>
            </div>
            <div class="panel-item">
              <span class="label">{{ $t('plan.plan_card_cpm.text.total_profit_loss_triggers_joint_opening_closing_positions') }}</span>
              <div class="dot-spacer"></div>
              <span
                class="value"
                :class="{
                  'text-green':
                    Number.isFinite(cpmPanelData.currentPnl) && cpmPanelData.currentPnl >= cpmPanelData.triggerPnl && cpmPanelData.triggerPnl > 0,
                  'text-red':
                    Number.isFinite(cpmPanelData.currentPnl) && cpmPanelData.currentPnl <= cpmPanelData.triggerPnl && cpmPanelData.triggerPnl < 0,
                }"
                >{{ formatPnl(cpmPanelData.triggerPnl) }} U</span
              >
            </div>
          </template>

          <template v-else>
            <div class="panel-item">
              <span class="label">{{ $t('plan.plan_card_cpm.text.alarm_group_formula') }}</span>
              <div class="dot-spacer"></div>
              <span class="value" style="font-family: monospace; letter-spacing: 1px">
                {{ cpmPanelData.formula }}
                <span
                  v-if="formulaStatusInfo"
                  :style="{ color: formulaStatusInfo.color, marginLeft: '8px', fontSize: '11px' }"
                >
                  {{ formulaStatusInfo.text }}
                </span>
              </span>
            </div>
            <div class="panel-item" aria-hidden="true"></div>
          </template>
        </div>
      </div>

      <div class="plan-body" v-show="isExpanded">
        <div class="plan-progress-bar" v-show="progressWidth > 0">
          <div class="pp-fill" :style="{ width: progressWidth + '%' }"></div>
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
            :planParams="plan.params"
            :is-plan-terminal="isPlanTerminal"
            :is-cpm-formula-confirmed="cpmPanelData ? cpmPanelData.formulaConfirmed : false"
            :is-cpm-alert-slot="plan.type === 'plan_both_CPM' && slot.index === 0"
            :is-cpm-trigger-locked="isCpmTriggered"
            :is-optimistic-plan="isOptimisticPlan"
            :is-plan-stopping="isPlanStopping"
            :plan-status="String(planStatus.class || 'draft').toUpperCase()"
            @add-task="cpmCardHandleSlotAction('add-task', $event)"
            @lock-toggle="cpmCardHandleSlotAction('lock-toggle', $event)"
            @configure-slot="cpmCardHandleSlotAction('configure-slot', $event)"
            @remove-slot="cpmCardHandleSlotAction('remove-slot', $event)"
            @remove-task="cpmCardHandleSlotAction('remove-task', $event)"
            @cancel-task="cpmCardHandleCpmTaskCancel"
            @update-slot-title="cpmCardHandleSlotAction('update-slot-title', $event)"
          />
        </div>
      </div>

      <!-- 一键填充配置弹窗 -->
      <div v-if="showFillModal" class="modal-overlay" @click.self="cpmCardCloseFillModal">
        <div class="fill-modal-content">
          <div class="modal-header">
            <h3>{{ $t('plan.plan_card_cpm.text.one_click_configuration_filling') }}</h3>
            <button class="close-btn" @click="cpmCardCloseFillModal" :disabled="isFilling">×</button>
          </div>

          <div class="modal-body">
            <div class="filter-switch-row">
              <div
                class="filter-option"
                :class="{ active: fillFilter === 'REAL' }"
                @click="!isFilling && (fillFilter = 'REAL')"
              >
                {{ $t('plan.plan_card_cpm.text.real_account') }}
              </div>
              <div
                class="filter-option"
                :class="{ active: fillFilter === 'DEMO' }"
                @click="!isFilling && (fillFilter = 'DEMO')"
              >
                {{ $t('plan.plan_card_cpm.text.analog_disk') }}
              </div>
            </div>

            <button
              class="fill-option-btn"
              :class="{ disabled: isFilling }"
              @click="cpmCardExecuteFill('BY_COIN')"
            >
              <span class="btn-title">{{ isFilling ? $t('plan.plan_card_cpm.text.is_filling') : $t('plan.plan_card_cpm.text.group_by_currency') }}</span>
              <span class="btn-desc">{{ $t('plan.plan_card_cpm.text.positions_different_currencies_same_account_combined_displayed') }}</span>
            </button>

            <button
              class="fill-option-btn"
              :class="{ disabled: isFilling }"
              @click="cpmCardExecuteFill('BY_ACCOUNT')"
            >
              <span class="btn-title">{{ isFilling ? $t('plan.plan_card_cpm.text.is_filling') : $t('plan.plan_card_cpm.text.group_by_account') }}</span>
              <span class="btn-desc">{{ $t('plan.plan_card_cpm.text.positions_different_currencies_same_account_combined_displayed') }}</span>
            </button>

            <div class="dir-checkbox-row">
              <div
                class="checkbox-item"
                :class="{ active: fillDirections.includes('LONG'), disabled: isFilling }"
                @click="cpmCardToggleDirection('LONG')"
              >
                <div class="checkbox-box">
                  <svg
                    v-if="fillDirections.includes('LONG')"
                    viewBox="0 0 24 24"
                    width="14"
                    height="14"
                    stroke="currentColor"
                    stroke-width="3"
                    fill="none"
                  >
                    <polyline points="20 6 9 17 4 12"></polyline>
                  </svg>
                </div>
                <span class="cb-label">{{ $t('plan.plan_card_cpm.text.close_long') }}</span>
              </div>

              <div
                class="checkbox-item"
                :class="{ active: fillDirections.includes('SHORT'), disabled: isFilling }"
                @click="cpmCardToggleDirection('SHORT')"
              >
                <div class="checkbox-box">
                  <svg
                    v-if="fillDirections.includes('SHORT')"
                    viewBox="0 0 24 24"
                    width="14"
                    height="14"
                    stroke="currentColor"
                    stroke-width="3"
                    fill="none"
                  >
                    <polyline points="20 6 9 17 4 12"></polyline>
                  </svg>
                </div>
                <span class="cb-label">{{ $t('plan.plan_card_cpm.text.close_short') }}</span>
              </div>
            </div>

            <div v-if="fillFilter === 'REAL'" class="filter-hint">
              {{ $t('plan.plan_card_cpm.text.accounts_account_aliases_simulation_slash_test_slash_demo_automatically_excluded') }}
            </div>
            <div v-else class="filter-hint demo">{{ $t('plan.plan_card_cpm.text.only_includes_accounts_account_alias_simulation_slash_test_slash_demo') }}</div>
          </div>
        </div>
      </div>
    </template>
  </PlanCardBase>
</template>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  background-color: rgba(0, 0, 0, 0.6);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 2000;
  backdrop-filter: blur(2px);
}

.fill-modal-content {
  width: 320px;
  background-color: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.5);
  overflow: hidden;
  animation: popIn 0.2s cubic-bezier(0.175, 0.885, 0.32, 1.275);
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  background-color: var(--bg-header);
  border-bottom: 1px solid var(--border-color);
}

.modal-header h3 {
  margin: 0;
  font-size: 14px;
  color: var(--text-primary);
}

.close-btn {
  background: none;
  border: none;
  color: var(--text-secondary);
  font-size: 18px;
  cursor: pointer;
  padding: 0;
  line-height: 1;
}
.close-btn:hover {
  color: var(--text-primary);
}

.modal-body {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.fill-option-btn {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  padding: 12px;
  background-color: var(--bg-input);
  border: 1px solid var(--border-color);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
  text-align: left;
}

.fill-option-btn:hover {
  border-color: var(--accent-gold);
  background-color: var(--bg-segment);
}

.btn-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 4px;
}

.btn-desc {
  font-size: 11px;
  color: var(--text-secondary);
}

@keyframes popIn {
  from {
    opacity: 0;
    transform: scale(0.9);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}
.filter-switch-row {
  display: flex;
  background-color: var(--bg-input);
  border-radius: 6px;
  padding: 3px;
  margin-bottom: 8px;
}
.filter-option {
  flex: 1;
  text-align: center;
  padding: 6px 0;
  font-size: 12px;
  color: var(--text-secondary);
  cursor: pointer;
  border-radius: 4px;
  transition: all 0.2s;
  font-weight: 500;
}
.filter-option.active {
  background-color: #0b0e11;
  color: #ffffff;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3);
  font-weight: 600;
}
[data-theme='light'] .filter-option.active {
  background-color: #ffffff;
  color: #000;
}

.dir-checkbox-row {
  display: flex;
  gap: 16px;
  margin-top: 12px;
  margin-bottom: 4px;
  padding: 0 4px;
  justify-content: center;
}
.checkbox-item {
  display: flex;
  align-items: center;
  cursor: pointer;
  user-select: none;
  padding: 4px 0;
  border-radius: 0;
  border: none;
  transition: all 0.2s;
  background-color: transparent;
}
.checkbox-item:hover {
  background-color: transparent;
  opacity: 0.8;
}
.checkbox-item.active {
  background-color: transparent;
  border-color: transparent;
}

.checkbox-item.disabled {
  opacity: 0.5;
  pointer-events: none;
}
.checkbox-box {
  width: 16px;
  height: 16px;
  border: 1px solid var(--text-tertiary);
  border-radius: 3px;
  margin-right: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: transparent;
  background-color: var(--bg-card);
  transition: all 0.2s;
}
.checkbox-item.active .checkbox-box {
  background-color: var(--accent-gold);
  border-color: var(--accent-gold);
  color: #1e2329;
}
.cb-label {
  font-size: 12px;
  color: var(--text-primary);
  font-weight: 500;
}

.fill-option-btn.disabled {
  opacity: 0.6;
  cursor: not-allowed;
  pointer-events: none;
}

.filter-hint {
  font-size: 10px;
  color: var(--text-tertiary);
  margin-top: 4px;
  text-align: center;
}
.filter-hint.demo {
  color: var(--accent-gold);
}

:deep(.header-pause-btn) {
  margin-right: 6px;
  margin-top: 1px;
}

:deep(.gear-btn.settings-hint-gear) {
  opacity: 0.3;
  cursor: help;
}

:deep(.gear-btn.settings-hint-gear:disabled) {
  opacity: 0.3 !important;
  cursor: help !important;
}
</style>
