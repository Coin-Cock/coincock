<!-- src/components/plans/PlanCard.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed, onMounted, nextTick, watch } from 'vue'
import api from '@/services/api/client'
import PlanSlot from '../slots/PlanSlot_CFswing01.vue'
import CfSwingPnlPriceLabel from './CfSwingPnlPriceLabel.vue'
import CfSwingMergeButton from '../settings/CfSwingMergeButton.vue'
import { useCfSwingMergeSync } from '../settings/cfswingSlotMerge'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import PlanCardBase, {
  usePlanRuntimeStateFromBase,
  usePnlVisibilityFromBase,
} from '../base/Base_PlanCard.vue'
import { TRAY_FIELD, usePlanStore } from '@/composables/plan/usePlanStore'
import { acquirePlanStartLock, releasePlanStartLock } from '@/composables/plan/usePlanStartSingleFlight'
import { useBaseData } from '@/composables/app/useBaseData'
import {
  getCfSwingPlanDefaultAutoCloseOrdersPaused,
  getCfSwingPlanShowClosedSlots,
  setCfSwingPlanShowClosedSlots,
} from '@/composables/user/useCfSwingPlanPreferences'
import {
  shouldHideCfSwingAddSlotBtn,
} from '@/composables/user/useCfSwingMaxUnfinishedSlotsPreference'
import { fmtTime, formatPnlDisplay } from '@/components/plans/base/planDisplayFormatters'
import { useToast } from '@/composables/shared/useToast'
import { appendPlanTradingIdentityToPayload } from '@/composables/plan/planTradingIdentity'
import { getDefaultPlanFeedMode, normalizeFeedMode } from '@/utils/feedMode'
import { requiresHyperliquidPlanLastFeed } from './hyperliquidLastFeed'
import { isFormalTaskId } from '@/utils/recordId'

// ===== Module: cfSwing01Card =====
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
})
// ===== Outputs =====
const emit = defineEmits([
  'open-settings',
  'cancel-plan',
  'slot-action',
  'cancel-task',
  'copy-plan',
  'delete-plan',
  'toggle-pin',
  'update-alias',
])

const { addToast } = useToast()
const { confirmConfig, actionConfirmConfig } = useBaseData()
const cfSwing01CardGetSelectedAccountId = () => localStorage.getItem('trade_selected_account') || ''

const cfSwing01CardBuildDraftTaskPayload = (plan, strategyPayload) => {
  const draftTaskPayload = { ...strategyPayload }
  const planParams = plan?.params && typeof plan.params === 'object' ? plan.params : {}
  const nextExchange = String(draftTaskPayload.exchange || planParams.exchange || '').trim()
  const nextAccount = String(draftTaskPayload.account || planParams.account || '').trim()
  let nextAccountDesc = String(
    draftTaskPayload.account_desc || planParams.account_desc || '',
  ).trim()

  if (!nextExchange || !nextAccount) {
    const selectedAccountId = cfSwing01CardGetSelectedAccountId()
    const [selectedExchange, selectedAccount] = String(selectedAccountId || '').split('/')
    if (selectedExchange && selectedAccount) {
      const accObj = props.availableAccounts.find((accountItem) => accountItem.id === selectedAccountId)
      draftTaskPayload.exchange = nextExchange || selectedExchange
      draftTaskPayload.account = nextAccount || selectedAccount
      nextAccountDesc =
        nextAccountDesc || String(accObj?.name || selectedAccount || '').trim() || selectedAccount
    }
  } else {
    draftTaskPayload.exchange = nextExchange
    draftTaskPayload.account = nextAccount
  }

  if (!draftTaskPayload.account_desc && nextAccountDesc) {
    draftTaskPayload.account_desc = nextAccountDesc
  }

  return draftTaskPayload
}

const cfSwing01CardFormatLimitValue = (value, digits = 6) => {
  const parsed = Number.parseFloat(value)
  if (!Number.isFinite(parsed)) return String(value ?? '--')
  const text = parsed.toLocaleString('en-US', {
    useGrouping: false,
    maximumFractionDigits: digits,
  })
  return text.includes('.') ? text.replace(/0+$/, '').replace(/\.$/, '') : text
}

const cfSwing01CardResolveLimitOrderMode = (slotLimitInfo) => {
  const limitType = String(slotLimitInfo?.type || '')
    .trim()
    .toUpperCase()
  if (limitType !== 'ENTRY') return ''

  const unit = String(slotLimitInfo?.unit || '')
    .trim()
    .toUpperCase()
  if (unit === 'U' || unit === 'USDT' || unit === 'USD') return 'BY_QUOTE'
  return 'BY_BASE'
}

const cfSwing01CardResolveEntryPrice = (strategyPayload) => {
  const candidates = [
    strategyPayload?.entry_price,
    strategyPayload?.entryPrice,
    strategyPayload?.avg_price,
    strategyPayload?.avgPrice,
  ]
  for (const candidate of candidates) {
    const price = Number.parseFloat(candidate)
    if (Number.isFinite(price) && price > 0) return price
  }
  return 0
}

const cfSwing01CardResolvePlannedAmount = (strategyPayload, slotLimitInfo) => {
  const strategyName = String(strategyPayload?.strategy_name || '')
    .trim()
    .toLowerCase()
  if (strategyName === 'wick') {
    const s1Enabled =
      strategyPayload?.s1_enable === true ||
      String(strategyPayload?.s1_enable || '')
        .trim()
        .toLowerCase() === 'true'
    const s2Enabled =
      strategyPayload?.s2_enable === true ||
      String(strategyPayload?.s2_enable || '')
        .trim()
        .toLowerCase() === 'true'
    const s1 = Number.parseFloat(strategyPayload?.s1_amount)
    const s2 = Number.parseFloat(strategyPayload?.s2_amount)
    const total =
      (s1Enabled && Number.isFinite(s1) ? s1 : 0) +
      (s2Enabled && Number.isFinite(s2) ? s2 : 0)
    if (total > 0) return total
  }

  const amount = Number.parseFloat(strategyPayload?.amount)
  if (!Number.isFinite(amount)) return null

  const payloadOrderMode = String(strategyPayload?.orderMode || strategyPayload?.order_mode || '')
    .trim()
    .toUpperCase()
  const limitOrderMode = cfSwing01CardResolveLimitOrderMode(slotLimitInfo)
  if (strategyName === 'manual_entry' && payloadOrderMode && limitOrderMode && payloadOrderMode !== limitOrderMode) {
    const entryPrice = cfSwing01CardResolveEntryPrice(strategyPayload)
    if (entryPrice > 0) {
      if (limitOrderMode === 'BY_QUOTE' && payloadOrderMode === 'BY_BASE') return amount * entryPrice
      if (limitOrderMode === 'BY_BASE' && payloadOrderMode === 'BY_QUOTE') return amount / entryPrice
    }
  }

  return amount
}

const cfSwing01CardValidateSlotLimit = ({ strategyPayload, slotLimitInfo }) => {
  const limitType = String(slotLimitInfo?.type || '')
    .trim()
    .toUpperCase()
  if (limitType !== 'ENTRY' && limitType !== 'EXIT') return true

  const remainingLimit = Number.parseFloat(slotLimitInfo?.remaining)
  const plannedAmount = cfSwing01CardResolvePlannedAmount(strategyPayload, slotLimitInfo)
  if (!Number.isFinite(remainingLimit) || !Number.isFinite(plannedAmount)) return true
  if (plannedAmount <= remainingLimit + 1e-8) return true

  const unit = String(slotLimitInfo?.unit || 'U').trim() || 'U'
  const digits = unit === 'U' ? 2 : 6
  const amountText = cfSwing01CardFormatLimitValue(plannedAmount, digits)
  const remainingText = cfSwing01CardFormatLimitValue(remainingLimit, digits)
  const messageKey =
    limitType === 'ENTRY'
      ? 'strategy.strategy_manual_entry.dialog.entered_open_positions_param0_param1_which_exceeds_planned_remaining_quota_param2_param3_enter_fewer'
      : 'strategy.strategy_manual_exit.dialog.entered_closing_position_param0_param1_which_exceeds_planned_remaining_quota_param2_param3_enter_positions'
  alert(
    tGlobal(messageKey, {
      p0: amountText,
      p1: unit,
      p2: remainingText,
      p3: unit,
    }),
  )
  return false
}

const {
  removeTaskFromSlot,
  localPlans,
  updateSlotTask,
  saveDraftChildConfig,
  syncDraftPlanSlotsToBackend,
} = usePlanStore()

const remotePlanData = computed(() => {
  return props.globalTasks[props.plan.plan_id] || props.plan
})
const cfSwing01BeProtectionIssues = computed(
  () => remotePlanData.value.realtime_stats?.beProtectionIssues || [],
)
const cfSwing01BeProtectionIssueText = computed(() => {
  const messages = {
    RETRYING: 'plan.plan_card_cfswing01.text.be_protection_retrying',
    STARTING: 'plan.plan_card_cfswing01.text.be_protection_starting',
    FAILED: 'plan.plan_card_cfswing01.text.be_protection_failed',
    UNKNOWN: 'plan.plan_card_cfswing01.text.be_protection_unknown',
  }
  return cfSwing01BeProtectionIssues.value
    .filter(({ reason }) => Object.hasOwn(messages, reason))
    .map(({ slotIndex, reason }) => tGlobal(messages[reason], { slot: slotIndex }))
    .join('\n')
})
useCfSwingMergeSync(() => props.plan, () => remotePlanData.value, () => props.globalTasks, localPlans)

const cfSwing01CardBuildCopyPlanPayload = () => {
  const planData = remotePlanData.value || props.plan || {}
  const params = planData.params && typeof planData.params === 'object' ? planData.params : {}
  return {
    type: 'plan_both_CFswing01',
    planId: props.plan.plan_id,
    params: JSON.parse(JSON.stringify(params)),
  }
}

const cfSwing01CardPnlStorageScopeKey = `plan:${String(props.plan?.plan_id || '').trim() || 'draft_cfswing01'}`
const { isRealizedPnlVisible, isUnrealizedPnlVisible } = usePnlVisibilityFromBase({
  defaultRealizedVisible: true,
  defaultUnrealizedVisible: false,
  storageScopeKey: cfSwing01CardPnlStorageScopeKey,
})

const cfSwing01CardMassCloseSubmitted = ref(false)
const cfSwing01CardHoveredMassCloseMode = ref('')

const cfSwing01CardSetHoveredMassCloseMode = (mode = '') => {
  const normalized = String(mode || '')
    .trim()
    .toUpperCase()
  cfSwing01CardHoveredMassCloseMode.value = ['CHASE', 'MARKET'].includes(normalized) ? normalized : ''
}

const cfSwing01CardHandlePlanFeedModeUpdate = (mode) => {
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

const baseCoin = computed(() => {
  const s = props.plan.params?.symbol
  return s ? s.split('/')[0] : tGlobal('plan.plan_card_cfswing01.text.currency')
})

const planTitle = computed(() => {
  if (props.plan.type === 'plan_both_CFswing01') return 'CF01'
  // if (props.plan.type === 'plan_both_handoff') return 'HANDOFF'
  // if (props.plan.type === 'plan_both_CPM') return 'CPM'
  // return 'SCALED'
  return 'CF01'
})

const planDirectionClass = computed(() => {
  // CFswing01
  if (props.plan.type === 'plan_both_CFswing01') {
    const dir = props.plan.params?.direction
    if (dir === 'OPEN_LONG') return 'is-long-plan'
    if (dir === 'OPEN_SHORT') return 'is-short-plan'
  }
  return ''
})

const cfSwing01CardResolveProfitLossRatio = (params = {}) => {
  const rr = parseFloat(params?.profitLossRatio)
  if (Number.isFinite(rr) && rr >= 0) return parseFloat(rr.toFixed(4))

  const sl = parseFloat(params?.globalStopLossRatio)
  const tp = parseFloat(params?.takeProfitRatio)
  if (Number.isFinite(sl) && sl > 0 && Number.isFinite(tp) && tp >= 0) {
    return parseFloat((tp / sl).toFixed(4))
  }

  return 0
}

const cfSwing01CardNormalizePlanSymbol = (rawSymbol = '') => {
  const normalized = String(rawSymbol || '')
    .trim()
    .toUpperCase()
  if (!normalized) return ''

  if (normalized.includes('/')) {
    const [baseRaw, quoteRaw] = normalized.split('/', 2)
    const base = String(baseRaw || '').trim()
    const quote = String(quoteRaw || '').trim()
    if (!base || !quote) return ''
    return `${base}/${quote}`
  }

  return ''
}

// 核心：数据合并
const mergedSlots = computed(() => {
  if (!props.plan || !props.plan.slots) return []

  return props.plan.slots.map((slot) => {
    const newSlot = { ...slot, tasks: [] }

    if (props.plan.type === 'plan_both_CFswing01') {
      const pState = props.globalTasks[props.plan.plan_id]?.plan_state
      const remoteSlot = Array.isArray(pState?.slots)
        ? pState.slots.find((item) => Number(item?.index) === Number(slot.index))
        : null
      if (remoteSlot && typeof remoteSlot === 'object') {
        const { tasks: _remoteTasks, ...remoteSlotMeta } = remoteSlot
        const localTitle = String(slot.title || '').trim()
        const remoteTitle = String(remoteSlotMeta.title || '').trim()
        Object.assign(newSlot, remoteSlotMeta)
        newSlot.title = remoteTitle || localTitle || ''
        if ('isLocked' in slot) {
          newSlot.isLocked = !!slot.isLocked
        }
      }
      if (pState && pState.slots_data) {
        newSlot.realtime_state = pState.slots_data[String(slot.index)]
      }
    }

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

const cfSwing01CardNormalizeBool = (value) => {
  if (value === true || value === 1 || value === '1') return true
  if (typeof value === 'string') {
    const normalized = value.trim().toLowerCase()
    return ['true', 'yes', 'y', 'on'].includes(normalized)
  }
  return false
}
const cfSwing01CardRemoteMassCloseActive = computed(() =>
  cfSwing01CardNormalizeBool(remotePlanData.value?.plan_state?.mass_close_context?.active),
)
const cfSwing01CardDisableAutoCloseToggle = computed(
  () => cfSwing01CardMassCloseSubmitted.value || cfSwing01CardRemoteMassCloseActive.value,
)
const cfSwing01CardIsLivePlan = (plan) => {
  if (!plan || typeof plan !== 'object') return false
  const planId = String(plan.plan_id || '').trim()
  if (!planId || planId.toLowerCase().startsWith('draft')) return false
  const status = String(plan.status || '')
    .trim()
    .toUpperCase()
  return ['RUNNING', 'EX_WAITING', 'PAUSED', 'WAITING', 'PENDING', 'SETTLING'].includes(status)
}
const cfSwing01CardSubmitSlotParams = async (planId, slotPayloads) => {
  if (!planId || !Array.isArray(slotPayloads) || slotPayloads.length <= 0) {
    return { ok: true, detail: '' }
  }
  try {
    await api.patch(`/plans/${planId}/params`, { slots: slotPayloads })
    return { ok: true, detail: '' }
  } catch (e) {
    const detail = e?.response?.data?.detail || e?.message || ''
    console.warn('[CF01] slot params sync failed:', e?.response?.data || e?.message)
    return { ok: false, detail }
  }
}
const cfSwing01CardBuildSlotParamPayload = (slot) => {
  if (!slot || typeof slot !== 'object') return null
  const slotIndex = Number.parseInt(slot.index, 10)
  if (!Number.isFinite(slotIndex) || slotIndex < 0) return null

  const payload = {
    index: slotIndex,
    isLocked: !!slot.isLocked,
    auto_close_orders_paused: cfSwing01CardNormalizeBool(slot.auto_close_orders_paused),
  }
  const slotTitle = String(slot.title || '').trim()
  if (slotTitle) payload.title = slotTitle
  return payload
}
const cfSwing01CardSetSlotLockLocal = (planId, slotIndex, locked) => {
  const targetPlan = localPlans.value.find((item) => item.plan_id === planId)
  const targetSlot = targetPlan?.slots?.find((item) => Number(item.index) === Number(slotIndex))
  if (!targetSlot) return null
  targetSlot.isLocked = !!locked
  return targetSlot
}
const cfSwing01CardPersistLocalPlans = () => {
  return
}
const cfSwing01CardSetSlotAutoClosePauseLocal = (planId, slotIndex, paused) => {
  const targets = [localPlans.value.find((item) => item.plan_id === planId), props.plan].filter(
    (plan, idx, arr) => plan && Array.isArray(plan.slots) && arr.indexOf(plan) === idx,
  )
  let firstTargetSlot = null
  targets.forEach((plan) => {
    const targetSlot = plan.slots.find((item) => Number(item.index) === Number(slotIndex))
    if (!targetSlot) return
    targetSlot.auto_close_orders_paused = !!paused
    if (!firstTargetSlot) firstTargetSlot = targetSlot
  })
  return firstTargetSlot
}
const cfSwing01CardMarkAllSlotsAutoClosePausedLocal = (planId, paused = true) => {
  const targets = [localPlans.value.find((item) => item.plan_id === planId), props.plan].filter(
    (plan, idx, arr) => plan && Array.isArray(plan.slots) && arr.indexOf(plan) === idx,
  )
  if (!targets.length) return
  targets.forEach((plan) => {
    plan.slots.forEach((slot) => {
      if (!slot || typeof slot !== 'object') return
      slot.auto_close_orders_paused = !!paused
    })
  })
}
const cfSwing01CardPatchSlotRuntimeStateLocal = (planId, slotIndex, patch = {}) => {
  const targets = [localPlans.value.find((item) => item.plan_id === planId), props.plan].filter(
    (plan, idx, arr) => plan && Array.isArray(plan.slots) && arr.indexOf(plan) === idx,
  )
  if (!targets.length || !patch || typeof patch !== 'object') return
  targets.forEach((plan) => {
    const targetSlot = plan.slots.find((slot) => Number(slot.index) === Number(slotIndex))
    if (!targetSlot) return
    const previousState =
      targetSlot.realtime_state && typeof targetSlot.realtime_state === 'object'
        ? targetSlot.realtime_state
        : {}
    targetSlot.realtime_state = {
      ...previousState,
      ...patch,
    }
  })
}
const cfSwing01CardSetSlotManualCloseModeLocal = (planId, slotIndex, mode = '') => {
  const normalized = String(mode || '')
    .trim()
    .toUpperCase()
  const nextMode = ['CHASE', 'MARKET'].includes(normalized) ? normalized : ''
  const targets = [localPlans.value.find((item) => item.plan_id === planId), props.plan].filter(
    (plan, idx, arr) => plan && Array.isArray(plan.slots) && arr.indexOf(plan) === idx,
  )
  if (!targets.length) return
  targets.forEach((plan) => {
    const targetSlot = plan.slots.find((slot) => Number(slot.index) === Number(slotIndex))
    if (!targetSlot) return
    if (nextMode) targetSlot._manualCloseModeLocal = nextMode
    else delete targetSlot._manualCloseModeLocal
  })
}
const cfSwing01CardAutoCloseTogglePendingSlots = ref(new Set())
const cfSwing01CardHandleAutoCloseOrdersToggle = async (payload = {}) => {
  if (cfSwing01CardDisableAutoCloseToggle.value) return
  const slotIndex = Number.parseInt(payload?.slotIndex, 10)
  if (!Number.isFinite(slotIndex) || slotIndex < 0) return

  if (cfSwing01CardAutoCloseTogglePendingSlots.value.has(slotIndex)) return

  const targetPlan =
    localPlans.value.find((planItem) => planItem.plan_id === props.plan.plan_id) || props.plan
  const targetSlot = targetPlan?.slots?.find((slot) => Number(slot.index) === slotIndex)
  if (!targetSlot) return

  const previousPaused = cfSwing01CardNormalizeBool(targetSlot.auto_close_orders_paused)
  const nextPaused =
    typeof payload?.nextPaused === 'boolean' ? payload.nextPaused : !previousPaused

  cfSwing01CardSetSlotAutoClosePauseLocal(props.plan.plan_id, slotIndex, nextPaused)

  if (!cfSwing01CardIsLivePlan(targetPlan)) return

  cfSwing01CardAutoCloseTogglePendingSlots.value.add(slotIndex)
  try {
    const syncResult = await cfSwing01CardSubmitSlotParams(props.plan.plan_id, [
      {
        index: slotIndex,
        auto_close_orders_paused: nextPaused,
      },
    ])
    if (!syncResult.ok) {
      cfSwing01CardSetSlotAutoClosePauseLocal(props.plan.plan_id, slotIndex, previousPaused)
      alert(
        tGlobal('plan.plan_card_cfswing01.dialog.auto_close_orders_toggle_failed_param0', {
          p0: syncResult.detail || '--',
        }),
      )
    }
  } finally {
    cfSwing01CardAutoCloseTogglePendingSlots.value.delete(slotIndex)
  }
}

const cfSwing01CardHandleLockToggle = async (payload = {}) => {
  const slotIndex =
    typeof payload === 'object'
      ? Number.parseInt(payload?.slotIndex, 10)
      : Number.parseInt(payload, 10)
  if (!Number.isFinite(slotIndex) || slotIndex < 0) return

  const forceLocked =
    typeof payload === 'object' && typeof payload?.forceLocked === 'boolean'
      ? payload.forceLocked
      : null
  const silent = typeof payload === 'object' && payload?.silent === true

  const targetPlan =
    localPlans.value.find((planItem) => planItem.plan_id === props.plan.plan_id) || props.plan
  const targetSlot = targetPlan?.slots?.find((slot) => Number(slot.index) === slotIndex)
  if (!targetSlot) return

  const previousLocked = !!targetSlot.isLocked
  const nextLocked = typeof forceLocked === 'boolean' ? forceLocked : !previousLocked
  if (previousLocked === nextLocked) return

  cfSwing01CardSetSlotLockLocal(props.plan.plan_id, slotIndex, nextLocked)
  cfSwing01CardPersistLocalPlans()

  if (!cfSwing01CardIsLivePlan(targetPlan)) return

  const syncResult = await cfSwing01CardSubmitSlotParams(props.plan.plan_id, [
    {
      index: slotIndex,
      isLocked: nextLocked,
    },
  ])

  if (syncResult.ok) return

  if (forceLocked !== true) {
    cfSwing01CardSetSlotLockLocal(props.plan.plan_id, slotIndex, previousLocked)
    cfSwing01CardPersistLocalPlans()
  }

  if (silent) {
    console.warn('[CF01] slot lock sync failed:', syncResult.detail || '--')
    return
  }

  alert(
    tGlobal('plan.plan_card_cfswing01.dialog.slot_lock_toggle_failed_param0', {
      p0: syncResult.detail || '--',
    }),
  )
}

const cfSwing01CardShowClosedSlots = ref(true)
const cfSwing01CardAddSlotHintDismissed = ref(false)

const cfSwing01CardGetAddSlotHintScopeKey = () => {
  const planId = String(props.plan?.plan_id || '').trim()
  if (planId) return planId
  const fallbackType = String(props.plan?.type || 'plan_both_CFswing01').trim()
  const symbol = String(props.plan?.params?.symbol || '')
    .trim()
    .toUpperCase()
  return `${fallbackType}:${symbol || 'DRAFT'}`
}

const cfSwing01CardGetAddSlotHintStorageKey = () =>
  `plan_cfswing01_add_slot_hint_dismissed_v1:${cfSwing01CardGetAddSlotHintScopeKey()}`

const cfSwing01CardReadAddSlotHintDismissed = () => {
  try {
    return localStorage.getItem(cfSwing01CardGetAddSlotHintStorageKey()) === '1'
  } catch {
    return false
  }
}

const cfSwing01CardWriteAddSlotHintDismissed = (dismissed) => {
  try {
    const key = cfSwing01CardGetAddSlotHintStorageKey()
    if (dismissed) localStorage.setItem(key, '1')
    else localStorage.removeItem(key)
  } catch {
    //
  }
}

const cfSwing01CardSyncAddSlotHintDismissed = () => {
  cfSwing01CardAddSlotHintDismissed.value = cfSwing01CardReadAddSlotHintDismissed()
}

const cfSwing01CardDismissAddSlotHint = () => {
  if (cfSwing01CardAddSlotHintDismissed.value) return
  cfSwing01CardAddSlotHintDismissed.value = true
  cfSwing01CardWriteAddSlotHintDismissed(true)
}

const cfSwing01CardParseNumber = (value) => {
  const parsed = Number.parseFloat(value)
  return Number.isFinite(parsed) ? parsed : NaN
}

const cfSwing01CardGetTaskFilledQty = (task) => {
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
    const qty = cfSwing01CardParseNumber(candidate)
    if (Number.isFinite(qty) && qty > 0) return qty
  }
  return 0
}

const cfSwing01CardGetEntryTask = (slot) => {
  const tasks = slot?.tasks || []
  const explicitEntry = tasks.find((task) => task?.params?.is_entry_order && !task?.isPlaceholder)
  if (explicitEntry) return explicitEntry

  const fallback = tasks
    .filter((task) => !task?.isPlaceholder && !task?.params?._is_automated)
    .sort((a, b) => {
      const idxA = Number.parseInt(a?.params?._ti ?? 999999, 10)
      const idxB = Number.parseInt(b?.params?._ti ?? 999999, 10)
      return idxA - idxB
    })
  return fallback[0] || null
}

const cfSwing01CardGetSlotEntryQty = (slot) => {
  const entryQtyFromState = cfSwing01CardParseNumber(slot?.realtime_state?.entry_filled)
  const entryQtyFromTask = cfSwing01CardGetTaskFilledQty(cfSwing01CardGetEntryTask(slot))
  return Math.max(
    0,
    Number.isFinite(entryQtyFromState) ? entryQtyFromState : 0,
    Number.isFinite(entryQtyFromTask) ? entryQtyFromTask : 0,
  )
}

const cfSwing01CardGetSlotRemainingQty = (slot, entryQty) => {
  const rs = slot?.realtime_state || {}
  const netQtyFromState = cfSwing01CardParseNumber(rs.net_qty)
  if (Number.isFinite(netQtyFromState)) return Math.max(0, netQtyFromState)

  const closeQtyFromState = cfSwing01CardParseNumber(rs.close_filled)
  if (Number.isFinite(closeQtyFromState))
    return Math.max(0, entryQty - Math.max(0, closeQtyFromState))

  const entryTaskId = String(cfSwing01CardGetEntryTask(slot)?.task_id || '').trim()
  let closedQtyFromTasks = 0
  ;(slot?.tasks || []).forEach((task) => {
    if (!task || task.isPlaceholder) return
    if (String(task?.task_id || '').trim() === entryTaskId) return
    if (task?.params?.is_entry_order) return
    if (String(task?.status || '').toUpperCase() !== 'COMPLETED') return
    closedQtyFromTasks += cfSwing01CardGetTaskFilledQty(task)
  })

  return Math.max(0, entryQty - Math.max(0, closedQtyFromTasks))
}

const cfSwing01CardIsSlotFullyClosed = (slot) => {
  if (slot.realtime_state?.merge_closed) return true
  const entryQty = cfSwing01CardGetSlotEntryQty(slot)
  if (!(entryQty > 0)) return false
  const remainingQty = Math.abs(cfSwing01CardGetSlotRemainingQty(slot, entryQty))
  return remainingQty <= 1e-8
}

const filteredSlots = computed(() => {
  if (cfSwing01CardShowClosedSlots.value) return mergedSlots.value
  return mergedSlots.value.filter((slot) => !cfSwing01CardIsSlotFullyClosed(slot))
})

const cfSwing01CardSyncClosedSlotVisibility = () => {
  cfSwing01CardShowClosedSlots.value = getCfSwingPlanShowClosedSlots(props.plan, true)
}

const cfSwing01CardToggleClosedSlots = () => {
  const nextVisible = !cfSwing01CardShowClosedSlots.value
  cfSwing01CardShowClosedSlots.value = nextVisible
  setCfSwingPlanShowClosedSlots(props.plan, nextVisible)
}

const firstEmptySlotIndex = computed(() => {
  if (props.plan.type !== 'plan_both_CFswing01') return 99999
  const idx = mergedSlots.value.findIndex((s) => {
    return !s.tasks || s.tasks.length === 0 || s.tasks[0].isPlaceholder
  })
  return idx === -1 ? 99999 : mergedSlots.value[idx].index
})

const { planStatus, isPlanReallyOver, isPlanTerminal, isPlanStopping, currencyUnitDisplay } =
  usePlanRuntimeStateFromBase(props)

const shouldShowCloseAvg = computed(() => isPlanReallyOver.value || isPlanTerminal.value)

const cfSwing01PanelData = computed(() => {
  const stats = remotePlanData.value.realtime_stats || {}
  const displayPrice = cfSwing01CardIsDraft.value
    ? 0
    : stats.realtimePrice || 0

  return {
    symbol: props.plan.params?.symbol || '--/--',
    realtimePrice: displayPrice,
    stopLossTriggerPrice: stats.stopLossTriggerPrice || 0,
    investedAmount: stats.investedAmount || 0,
    totalPlanAmount: stats.totalPlanAmount || props.plan.params?.totalAmount || 0,
    investedQty: stats.investedQty || 0,
    realizedPnl: stats.realizedPnl || 0,
    unrealizedPnl: stats.unrealizedPnl || 0,
    progressStatus: stats.progressStatus || tGlobal('plan.plan_card_cfswing01.text.not_started'),
    avgEntryPrice: stats.avgEntryPrice || 0,
    closeAvgPrice: stats.closeAvgPrice || 0,
    closeFilledQty: stats.closeFilledQty || 0,
    direction: props.plan.params?.direction || 'OPEN_SHORT',
  }
})

const cfSwing01RealtimePriceText = computed(() => {
  const price = Number(cfSwing01PanelData.value.realtimePrice || 0)
  return Number.isFinite(price) && price > 0 ? price.toFixed(2) : '--'
})

const cfSwing01CardInvestmentProgressPct = computed(() => {
  const total = Number(cfSwing01PanelData.value.totalPlanAmount || 0)
  if (!Number.isFinite(total) || total <= 0) return 0
  const used =
    props.plan.params?.orderMode === 'BY_BASE'
      ? Number(cfSwing01PanelData.value.investedQty || 0)
      : Number(cfSwing01PanelData.value.investedAmount || 0)
  if (!Number.isFinite(used) || used <= 0) return 0
  return Math.max(0, Math.round((used / total) * 100))
})

const cfSwing01CardAdjustedAvgEntryPrice = computed(() => {
  const avg = Number(cfSwing01PanelData.value.avgEntryPrice || 0)
  const realized = Number(cfSwing01PanelData.value.realizedPnl || 0)
  const qty = Number(cfSwing01PanelData.value.investedQty || 0)
  const isLong = cfSwing01PanelData.value.direction === 'OPEN_LONG'
  if (!Number.isFinite(avg) || avg <= 0) return 0
  if (!Number.isFinite(qty) || qty <= 0) return 0
  if (!Number.isFinite(realized)) return avg
  const adjusted = isLong ? avg - realized / qty : avg + realized / qty
  return Number.isFinite(adjusted) && adjusted > 0 ? adjusted : 0
})

const cfSwing01CardBreakEvenTooltipText = computed(() => {
  const isLong = cfSwing01PanelData.value.direction === 'OPEN_LONG'
  const directionText = isLong
    ? tGlobal('plan.plan_card_cfswing01.text.open_long')
    : tGlobal('plan.plan_card_cfswing01.text.open_short')
  const pullbackText = isLong
    ? tGlobal('plan.plan_card_cfswing01.text.pullback')
    : tGlobal('plan.plan_card_cfswing01.text.rebound')
  const realized = Number(cfSwing01PanelData.value.realizedPnl || 0)

  const tailText =
    realized > 0
      ? tGlobal('plan.plan_card_cfswing01.tooltip.break_even_tail_profit_pullback')
      : realized < 0
        ? tGlobal('plan.plan_card_cfswing01.tooltip.break_even_tail_loss_neutralized')
        : tGlobal('plan.plan_card_cfswing01.tooltip.break_even_tail_zero')

  return [
    tGlobal('plan.plan_card_cfswing01.tooltip.break_even_line_1_param0', { p0: directionText }),
    tGlobal('plan.plan_card_cfswing01.tooltip.break_even_line_2_param0', { p0: pullbackText }),
    tailText,
  ].join('\n')
})

const cfSwing01CardStopLossTriggerText = computed(() => {
  const triggerPrice = Number(cfSwing01PanelData.value.stopLossTriggerPrice)
  if (!Number.isFinite(triggerPrice)) return '--'
  if (triggerPrice < 0) return tGlobal('plan.plan_card_cfswing01.text.never_trigger')
  return triggerPrice.toFixed(2)
})

const cfSwing01CardFormatPnl = (pnl) => formatPnlDisplay(pnl)

const progressWidth = computed(() => 0)

const cfSwing01CardHandleAddSlot = async () => {
  if (isPlanStopping.value) return
  const plan = localPlans.value.find((p) => p.plan_id === props.plan.plan_id)
  if (!plan) return
  if (shouldHideCfSwingAddSlotBtn('CFSWING01', cfSwing01CardUnfinishedSlotCount.value)) return

  cfSwing01CardDismissAddSlotHint()
  const newIndex = plan.slots.length > 0 ? Math.max(...plan.slots.map((s) => s.index)) + 1 : 1
  const previousSlotCount = Array.isArray(plan.slots) ? plan.slots.length : 0

  const newSlot = {
    index: newIndex,
    price: null,
    quota: null,
    isLocked: false,
    auto_close_orders_paused: getCfSwingPlanDefaultAutoCloseOrdersPaused(plan, false),
    tasks: [],
  }
  plan.slots.push(newSlot)

  if (String(plan.status || '').trim().toUpperCase() === 'DRAFT') {
    const syncPlan = await syncDraftPlanSlotsToBackend(plan.plan_id, plan).catch((error) => {
      if (Array.isArray(plan.slots) && plan.slots.length > previousSlotCount) {
        plan.slots.splice(previousSlotCount)
      }
      alert(
        tGlobal('plan.use_slot_configuration.dialog.failed_dispatch_task_param0', {
          p0: error?.response?.data?.detail || error?.message || '--',
        }),
      )
      return null
    })
    if (syncPlan) {
      const latestSlot = Array.isArray(syncPlan.slots)
        ? syncPlan.slots.find((slot) => Number(slot?.index) === newIndex)
        : null
      if (latestSlot) Object.assign(newSlot, latestSlot)
    }
    return
  }

  if (!cfSwing01CardIsLivePlan(plan)) return
  const slotPayload = cfSwing01CardBuildSlotParamPayload(newSlot)
  if (!slotPayload) return
  const syncResult = await cfSwing01CardSubmitSlotParams(plan.plan_id, [slotPayload])
  if (!syncResult.ok) {
    console.warn('[CF01] add slot sync failed:', syncResult.detail || '--')
  }
}

const cfSwing01CardHandleConfirm = async ({
  planId,
  slotIndex,
  taskIndex,
  strategyPayload,
  startOptimisticTask,
  finalizeOptimisticTask,
  rollbackOptimisticTask,
  slotLimitInfo,
}) => {
  const plan = localPlans.value.find((p) => p.plan_id === planId) || props.plan
  if (!plan) return false

  const slot = plan.slots?.find((s) => s.index === slotIndex)
  if (!slot) return false

  const isEntryLimitType =
    String(slotLimitInfo?.type || '')
      .trim()
      .toUpperCase() === 'ENTRY'
  const isExitLimitType =
    String(slotLimitInfo?.type || '')
      .trim()
      .toUpperCase() === 'EXIT'
  if ((isEntryLimitType || isExitLimitType) && !cfSwing01CardValidateSlotLimit({
    strategyPayload,
    slotLimitInfo,
  })) {
    return false
  }

  startOptimisticTask()

  if (plan.status === 'RUNNING' || plan.status === 'PAUSED') {
    try {
      const existingTaskId = String(
        plan?.slots?.find((slot) => slot.index === slotIndex)?.tasks?.[taskIndex]?.task_id ||
          strategyPayload?.task_id ||
          '',
      ).trim()
      const draftPayload = cfSwing01CardBuildDraftTaskPayload(plan, strategyPayload)
      if (isFormalTaskId(existingTaskId)) {
        draftPayload.task_id = existingTaskId
      } else if (!isFormalTaskId(draftPayload.task_id)) {
        delete draftPayload.task_id
      }

      const saveResult = await saveDraftChildConfig({
        planId,
        slotIndex,
        taskPayload: draftPayload,
      })
      const finalTaskId = saveResult?.taskId || draftPayload.task_id
      if (!finalTaskId) {
        throw new Error('child task id missing')
      }
      finalizeOptimisticTask({
        ...draftPayload,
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
  }

  try {
    const draftPayload = cfSwing01CardBuildDraftTaskPayload(plan, strategyPayload)
    const saveResult = await saveDraftChildConfig({
      planId,
      slotIndex,
      taskPayload: draftPayload,
    })
    const finalTaskId = saveResult?.taskId || draftPayload.task_id
    if (!finalTaskId) throw new Error('draft child task id missing')
    finalizeOptimisticTask({
      ...draftPayload,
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

const cfSwing01CardBuildSlotContext = (payload) => {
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
      cfSwing01CardHandleConfirm({
        planId,
        slotIndex,
        taskIndex,
        strategyPayload,
        startOptimisticTask,
        finalizeOptimisticTask,
        rollbackOptimisticTask,
        slotLimitInfo: mergedConfig?._limitInfo || null,
      }),
  }
}

const cfSwing01CardHandleSlotAction = async (event, payload) => {
  if (event === 'lock-toggle') {
    await cfSwing01CardHandleLockToggle(payload)
    return
  }
  if (event === 'toggle-auto-close-orders') {
    await cfSwing01CardHandleAutoCloseOrdersToggle(payload)
    return
  }
  if (event === 'slot-mass-close') {
    await cfSwing01CardHandleSlotMassClose(payload)
    return
  }
  if (event === 'remove-slot') {
    emit('slot-action', { event, planId: props.plan.plan_id, payload })
    return
  }
  if (event === 'remove-task') {
    const plan = localPlans.value.find((p) => p.plan_id === props.plan.plan_id)
    const slot = plan?.slots?.find((s) => s.index === payload.slotIndex)

    let targetTaskIndex = payload.taskIndex
    if (slot && payload?.taskId) {
      const byTaskIdIndex = slot.tasks.findIndex((t) => t.task_id === payload.taskId)
      if (byTaskIdIndex !== -1) targetTaskIndex = byTaskIdIndex
    }

    if (targetTaskIndex !== undefined && targetTaskIndex !== null && targetTaskIndex !== -1) {
      try {
        await removeTaskFromSlot(props.plan.plan_id, payload.slotIndex, targetTaskIndex, {
          deleteRecord: true,
        })
      } catch (error) {
        alert(
          tGlobal('plan.use_slot_configuration.dialog.failed_dispatch_task_param0', {
            p0: error?.response?.data?.detail || error?.message || '--',
          }),
        )
      }
    }
  } else if (event === 'configure-slot' && props.plan.type === 'plan_both_CFswing01') {
    const preparedContext = cfSwing01CardBuildSlotContext(payload)
    if (!preparedContext) return
    emit('slot-action', { event, planId: props.plan.plan_id, payload: { preparedContext } })
  } else {
    emit('slot-action', { event, planId: props.plan.plan_id, payload })
  }
}

const cfSwing01CardHandleDeletePlan = () => {
  if (
    !actionConfirmConfig.value.planDelete ||
    confirm(tGlobal('plan.plan_card_cfswing01.dialog.sure_delete_policy_record'))
  ) {
    emit('delete-plan', props.plan.plan_id)
  }
}

const cfSwing01CardUnfinishedSlotCount = computed(() => {
  return mergedSlots.value.filter((slot) => !cfSwing01CardIsSlotFullyClosed(slot)).length
})

const cfSwing01CardShouldShowAddSlotBtn = computed(() => {
  if (props.plan.type !== 'plan_both_CFswing01') return false
  if (isPlanTerminal.value) return false
  if (cfSwing01CardMassCloseSubmitted.value) return false
  if (shouldHideCfSwingAddSlotBtn('CFSWING01', cfSwing01CardUnfinishedSlotCount.value)) return false
  return true
})

const cfSwing01CardIsDraft = computed(
  () => props.plan.status === 'DRAFT' || planStatus.value.class === 'draft',
)

const cfSwing01CardShouldShowAddSlotHint = computed(() => {
  if (!cfSwing01CardShouldShowAddSlotBtn.value) return false
  if (!cfSwing01CardIsDraft.value) return false
  return !cfSwing01CardAddSlotHintDismissed.value
})

const cfSwing01CardHandleStartPlanCfSwing01 = async (skipConfirm = false, silent = false) => {
  if (!acquirePlanStartLock(props.plan.plan_id)) return
  const plan = localPlans.value.find((p) => p.plan_id === props.plan.plan_id)
  if (!plan) {
    releasePlanStartLock(props.plan.plan_id)
    return
  }

  const normalizedSymbol = cfSwing01CardNormalizePlanSymbol(plan.params?.symbol)
  if (!normalizedSymbol) {
    alert(tGlobal('plan.plan_cfswing01.text.enter_trading_pair_estimation'))
    return
  }
  plan.params.symbol = normalizedSymbol

  const selectedAccountId = cfSwing01CardGetSelectedAccountId()

  if (!plan.params.exchange || !plan.params.account) {
    if (!selectedAccountId) {
      alert(tGlobal('plan.plan_card_cfswing01.dialog.select_trading_account_top_first'))
      return
    }
  }

  if (!skipConfirm && confirmConfig.value.planStart) {
    if (
      !confirm(
        tGlobal(
          plan.params.autoDispatch === false
            ? 'plan.manual_dispatch.dialog.confirm_start_manual'
            : 'plan.plan_card_cfswing01.dialog.confirm_launch_plan_trading_pair_param0_total_amount_param1_note_configured_subtasks_automatically_dispatched',
          { p0: plan.params.symbol, p1: plan.params.totalAmount },
        ),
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
    cfSwing01CardHandlePlanFeedModeUpdate(planFeedMode)

    payload.append('strategy_name', plan.type)
    payload.append('feedMode', planFeedMode)
    payload.append('symbol', normalizedSymbol)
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
        alert(tGlobal('plan.plan_card_cfswing01.dialog.select_trading_account_top_first'))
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

    payload.append('direction', plan.params.direction)
    const dynamicProfitEnabled =
      typeof plan.params?.dynamic_profit_enabled === 'boolean'
        ? plan.params.dynamic_profit_enabled
        : false
    const dynamicLossEnabled =
      typeof plan.params?.dynamic_loss_enabled === 'boolean'
        ? plan.params.dynamic_loss_enabled
        : true
    plan.params.dynamic_profit_enabled = dynamicProfitEnabled
    plan.params.dynamic_loss_enabled = dynamicLossEnabled
    payload.append('dynamic_profit_enabled', dynamicProfitEnabled ? 'true' : 'false')
    payload.append('dynamic_loss_enabled', dynamicLossEnabled ? 'true' : 'false')
    payload.append('globalStopLossRatio', plan.params.globalStopLossRatio)
    const resolvedProfitLossRatio = cfSwing01CardResolveProfitLossRatio(plan.params)
    payload.append('profitLossRatio', resolvedProfitLossRatio)
    payload.append('beTriggerRoi', plan.params.beTriggerRoi)
    payload.append('bePremiumType', plan.params.bePremiumType)
    payload.append('bePremiumRate', plan.params.bePremiumRate)
    plan.params.profitLossRatio = resolvedProfitLossRatio
    const startPayload = {
      exchange: payload.get('exchange') || '',
      account: payload.get('account') || '',
      account_desc: payload.get('account_desc') || '',
      feedMode: planFeedMode,
    }

    const res = await api.post(`/plans/${props.plan.plan_id}/start`, startPayload)

    if (res.data && res.data.status === 'success') {
      plan.status = 'RUNNING'
      plan._local_start_time = Date.now()

      const dispatchCount = Number.parseInt(res.data?.dispatch_count, 10) || 0

      if (!silent) {
        addToast({
          preference: 'cfswing01_start',
          title: tGlobal('plan.plan_card_cfswing01.tooltip.plan_started'),
          message: tGlobal('plan.plan_card_cfswing01.tooltip.message', { p0: dispatchCount }),
          type: 'success',
          duration: 1000,
        })
      }
    }
  } catch (e) {
    alert(
      tGlobal('plan.plan_card_cfswing01.dialog.startup_failed_param0', {
        p0: e.response?.data?.detail || e.message,
      }),
    )
  } finally {
    releasePlanStartLock(props.plan.plan_id)
  }
}

const cfSwing01CardHandleSingleStart = () => {
  if (!!props.activeContext) return

  if (props.plan.type === 'plan_both_CFswing01') {
    cfSwing01CardHandleStartPlanCfSwing01()
    return
  }
}

const cfSwing01CardLockAllSlotsLocal = () => {
  const planId = String(props.plan?.plan_id ?? '')
  const localPlan = localPlans.value.find((p) => String(p?.plan_id ?? '') === planId)
  const targets = [localPlan, props.plan].filter(
    (p, idx, arr) => p && Array.isArray(p.slots) && arr.indexOf(p) === idx,
  )
  if (!targets.length) return
  targets.forEach((plan) => {
    plan.slots.forEach((slot) => {
      if (!slot || typeof slot !== 'object') return
      slot.isLocked = true
    })
  })
}

const cfSwing01CardHandleMassClose = async (mode) => {
  if (isPlanStopping.value) return
  const isChase = mode === 'CHASE'
  const actionName = isChase
    ? tGlobal('plan.plan_card_cfswing01.text.is_chase')
    : tGlobal('plan.plan_card_cfswing01.text.whole_city_flat')
  const strategyDesc = isChase
    ? tGlobal('plan.plan_card_cfswing01.text.is_chase_2')
    : tGlobal('plan.plan_card_cfswing01.text.use_market_strategy_immediate_market_price_execution')

  const msg =
    tGlobal('plan.plan_card_cfswing01.text.confirm_execution_param0', { p0: actionName }) +
    tGlobal('plan.plan_card_cfswing01.text.operation_perform_following_process') +
    tGlobal(
      'plan.plan_card_cfswing01.text.immediately_stop_slash_cancel_ongoing_position_opening_tasks_entry',
    ) +
    tGlobal('plan.plan_card_cfswing01.text.calculate_current_total_remaining_positions') +
    tGlobal('plan.plan_card_cfswing01.text.param0_closes_positions', { p0: strategyDesc }) +
    tGlobal('plan.plan_card_cfswing01.text.sure_want_continue')

  if (!confirm(msg)) return

  try {
    cfSwing01CardMassCloseSubmitted.value = true
    cfSwing01CardLockAllSlotsLocal()
    const res = await api.post(`/tasks/${props.plan.plan_id}/mass_close`, { mode })
    if (res.data?.status === 'success') {
      cfSwing01CardMarkAllSlotsAutoClosePausedLocal(props.plan.plan_id, true)
      cfSwing01CardPersistLocalPlans()
      addToast({
        preference: 'cfswing01_market_close',
        title: tGlobal('plan.plan_card_cfswing01.tooltip.instruction_sent'),
        message: tGlobal('plan.plan_card_cfswing01.tooltip.message_2'),
        type: 'success',
      })
    } else {
      cfSwing01CardMassCloseSubmitted.value = false
    }
  } catch (e) {
    cfSwing01CardMassCloseSubmitted.value = false
    alert(
      tGlobal('plan.plan_card_cfswing01.dialog.execution_failed_param0', {
        p0: e.response?.data?.detail || e.message,
      }),
    )
  }
}

const cfSwing01CardHandleSlotMassClose = async (payload = {}) => {
  if (isPlanStopping.value) return
  const slotIndex = Number.parseInt(payload?.slotIndex, 10)
  if (!Number.isFinite(slotIndex) || slotIndex < 0) return

  const mode = String(payload?.mode || 'CHASE').trim().toUpperCase() === 'MARKET' ? 'MARKET' : 'CHASE'
  const slotLabel = tGlobal('plan.plan_slot_cfswing01.text.position_param0', { p0: slotIndex })
  const actionName =
    mode === 'CHASE'
      ? tGlobal('plan.plan_slot_cfswing01.text.slot_chase_close')
      : tGlobal('plan.plan_slot_cfswing01.text.slot_market_close')
  const strategyDesc =
    mode === 'CHASE'
      ? tGlobal('plan.plan_slot_cfswing01.text.slot_chase_close_strategy')
      : tGlobal('plan.plan_slot_cfswing01.text.slot_market_close_strategy')

  if (
    !confirm(
      tGlobal('plan.plan_slot_cfswing01.dialog.confirm_slot_close_param0_param1_param2', {
        p0: slotLabel,
        p1: actionName,
        p2: strategyDesc,
      }),
    )
  ) {
    return
  }

  const targetPlan =
    localPlans.value.find((planItem) => planItem.plan_id === props.plan.plan_id) || props.plan
  const targetSlot = targetPlan?.slots?.find((slot) => Number(slot.index) === slotIndex)
  const previousPaused = cfSwing01CardNormalizeBool(targetSlot?.auto_close_orders_paused)
  const previousLocalManualMode = String(targetSlot?._manualCloseModeLocal || '')
    .trim()
    .toUpperCase()
  const previousManualMode = String(targetSlot?.realtime_state?.manual_close_mode || '')
    .trim()
    .toUpperCase()

  try {
    cfSwing01CardSetSlotAutoClosePauseLocal(props.plan.plan_id, slotIndex, true)
    cfSwing01CardSetSlotManualCloseModeLocal(props.plan.plan_id, slotIndex, mode)
    cfSwing01CardPatchSlotRuntimeStateLocal(props.plan.plan_id, slotIndex, {
      manual_close_mode: mode,
    })
    cfSwing01CardPersistLocalPlans()
    const res = await api.post(`/tasks/${props.plan.plan_id}/mass_close`, {
      mode,
      slot_index: slotIndex,
    })
    if (res.data?.status === 'success') {
      addToast({
        preference: 'cfswing01_slot_close',
        title: tGlobal('plan.plan_card_cfswing01.tooltip.instruction_sent'),
        message: tGlobal('plan.plan_slot_cfswing01.tooltip.slot_close_message_param0', {
          p0: slotLabel,
        }),
        type: 'success',
      })
    } else {
      cfSwing01CardSetSlotAutoClosePauseLocal(props.plan.plan_id, slotIndex, previousPaused)
      cfSwing01CardSetSlotManualCloseModeLocal(
        props.plan.plan_id,
        slotIndex,
        previousLocalManualMode,
      )
      cfSwing01CardPatchSlotRuntimeStateLocal(props.plan.plan_id, slotIndex, {
        manual_close_mode: previousManualMode,
      })
      cfSwing01CardPersistLocalPlans()
    }
  } catch (e) {
    cfSwing01CardSetSlotAutoClosePauseLocal(props.plan.plan_id, slotIndex, previousPaused)
    cfSwing01CardSetSlotManualCloseModeLocal(
      props.plan.plan_id,
      slotIndex,
      previousLocalManualMode,
    )
    cfSwing01CardPatchSlotRuntimeStateLocal(props.plan.plan_id, slotIndex, {
      manual_close_mode: previousManualMode,
    })
    cfSwing01CardPersistLocalPlans()
    alert(
      tGlobal('plan.plan_card_cfswing01.dialog.execution_failed_param0', {
        p0: e.response?.data?.detail || e.message,
      }),
    )
  }
}

onMounted(() => {
  cfSwing01CardSyncClosedSlotVisibility()
  cfSwing01CardSyncAddSlotHintDismissed()
})

watch(
  () => [props.plan?.plan_id, props.plan?.params?.symbol],
  () => {
    cfSwing01CardSyncClosedSlotVisibility()
    cfSwing01CardSyncAddSlotHintDismissed()
  },
  { immediate: true },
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
    :showStartBtn="
      plan.status === 'DRAFT' ||
      planStatus.text === $t('plan.plan_card_cfswing01.status.to_be_configured')
    "
    :showCopyBtn="true"
    :copyBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :copyDrawerBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :startBtnDisabled="!!activeContext"
    :startBtnTitle="''"
    :showDeleteBtn="isPlanTerminal"
    :showCancelBtn="!isPlanReallyOver && !isPlanTerminal"
    :cancelBtnLabel="
      planStatus.class === 'running'
        ? $t('plan.plan_card_cfswing01.text.stopping_strategy')
        : $t('plan.plan_card_cfswing01.text.cancel_plans')
    "
    :cancelBtnDisabled="!!activeContext"
    @open-settings="emit('open-settings', plan)"
    @toggle-pin="emit('toggle-pin', plan.plan_id)"
    @update-feed-mode="cfSwing01CardHandlePlanFeedModeUpdate"
    @update-alias="(alias) => emit('update-alias', { planId: plan.plan_id, alias })"
    @start-plan="cfSwing01CardHandleSingleStart"
    @copy-plan="emit('copy-plan', cfSwing01CardBuildCopyPlanPayload())"
    @delete-plan="cfSwing01CardHandleDeletePlan"
    @cancel-plan="emit('cancel-plan', plan.plan_id)"
  >
    <template #left-extra>
      <span
        v-if="cfSwing01BeProtectionIssueText"
        class="be-protection-warning"
        role="status"
        :title="cfSwing01BeProtectionIssueText"
        :aria-label="cfSwing01BeProtectionIssueText"
      >
        {{ $t('plan.plan_card_cfswing01.text.be_protection_warning') }}
      </span>
      <button
        type="button"
        class="tool-icon-btn slot-visibility-btn"
        :class="{ active: !cfSwing01CardShowClosedSlots }"
        @click.stop="cfSwing01CardToggleClosedSlots"
        :title="
          cfSwing01CardShowClosedSlots
            ? $t('plan.plan_card_cfswing01.tooltip.hide_closed_slots')
            : $t('plan.plan_card_cfswing01.tooltip.show_closed_slots')
        "
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 17 17"
          aria-hidden="true"
          focusable="false"
        >
          <path
            d="M2.6 6.1L6.5 2.5L10.4 6.1L14.3 2.5V11.4L10.4 15L6.5 11.4L2.6 15V6.1Z"
            class="slot-visibility-shape"
          />
          <line class="slot-visibility-fold" x1="6.5" y1="2.5" x2="6.5" y2="11.4" />
          <line class="slot-visibility-fold" x1="10.4" y1="6.1" x2="10.4" y2="15" />
          <line
            v-if="!cfSwing01CardShowClosedSlots"
            class="slot-visibility-slash"
            x1="2"
            y1="15"
            x2="15"
            y2="2"
          />
        </svg>
      </button>
      <CfSwingMergeButton :plan="plan" :remote="remotePlanData" :display-slots="mergedSlots" :disabled="!!activeContext" />
    </template>

    <template #tooltip-content>
      <!-- CFswing01 Tooltip -->
      <template v-if="plan.type === 'plan_both_CFswing01'">
        <div class="tt-row">
          {{ $t('plan.plan_card_cfswing01.text.account_number_fixed')
          }}{{
            plan.params?.account_desc ||
            plan.params?.account ||
            remotePlanData.params?.account_desc ||
            $t('plan.plan_card_cfswing01.text.not_selected')
          }}
        </div>
        <div class="tt-row">
          {{ $t('plan.plan_card_cfswing01.text.trading_pair_fixed') }}{{ plan.params?.symbol }}
        </div>
        <div class="tt-row">
          {{ $t('plan.plan_card_cfswing01.text.orientation_fixed')
          }}{{
            plan.params?.direction === 'OPEN_LONG'
              ? $t('plan.plan_card_cfswing01.text.open_long')
              : $t('plan.plan_card_cfswing01.text.open_short')
          }}
        </div>
        <div class="tt-row">
          {{ $t('plan.plan_card_cfswing01.text.global_stop_loss_ratio_default')
          }}{{ plan.params?.globalStopLossRatio }}%
        </div>
        <div class="tt-row">
          {{ $t('plan.plan_card_cfswing01.text.profit_loss_ratio_fixed')
          }}{{ cfSwing01CardResolveProfitLossRatio(plan.params) }}:1
        </div>
        <div class="tt-row">
          {{ $t('plan.plan_card_cfswing01.text.capital_guaranteed_activation_ratio_fixed')
          }}{{ plan.params?.beTriggerRoi }}%
        </div>
        <div class="tt-row">
          {{
            $t(
              'plan.plan_card_cfswing01.text.capital_guaranteed_premium_requirements_warehouse_default',
            )
          }}{{ plan.params?.bePremiumRate }}%
        </div>
        <div class="tt-row">
          {{ $t(plan.params?.autoDispatch === true
            ? 'plan.manual_dispatch.tooltip.dispatch_mode_auto_fixed'
            : 'plan.manual_dispatch.tooltip.dispatch_mode_manual_fixed') }}
        </div>
        <div class="tt-divider"></div>
        <div class="tt-row">
          {{ $t('plan.plan_card_cfswing01.text.start_time')
          }}{{ remotePlanData.start_time ? fmtTime(remotePlanData.start_time) : '--' }}
        </div>
        <div class="tt-row">
          {{ $t('plan.plan_card_cfswing01.text.end_time')
          }}{{ remotePlanData.end_time ? fmtTime(remotePlanData.end_time) : '--' }}
        </div>
      </template>
    </template>

    <template #extra-controls>
      <!-- 只有当计划未终结时才显示“新增仓位”按钮 -->
      <button
        v-if="cfSwing01CardShouldShowAddSlotBtn"
        class="icon-btn add-slot-btn add-slot-hint-anchor"
        @click.stop="cfSwing01CardHandleAddSlot"
        :title="$t('plan.plan_card_cfswing01.tooltip.add_new_position')"
        :disabled="isPlanStopping"
        :style="isPlanStopping ? 'opacity: 0.3; cursor: not-allowed' : ''"
      >
        <span v-if="cfSwing01CardShouldShowAddSlotHint" class="exclamation-icon">!</span>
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
        v-if="
          plan.type === 'plan_both_CFswing01' &&
          (planStatus.class === 'running' || isPlanStopping) &&
          !isPlanTerminal
        "
        class="mass-close-btn chase"
        @mouseenter="cfSwing01CardSetHoveredMassCloseMode('CHASE')"
        @mouseleave="cfSwing01CardSetHoveredMassCloseMode()"
        @click.stop="cfSwing01CardHandleMassClose('CHASE')"
        :title="
          $t(
            'plan.plan_card_cfswing01.tooltip.full_chasing_orders_closing_positions_cancel_open_orders_use_limitchase_strategy_timeout_order_taking',
          )
        "
        :disabled="isPlanStopping"
        :style="isPlanStopping ? 'opacity: 0.3; cursor: not-allowed' : ''"
      >
        {{ $t('plan.plan_card_cfswing01.text.is_chase') }}
      </button>

      <button
        v-if="
          plan.type === 'plan_both_CFswing01' &&
          (planStatus.class === 'running' || isPlanStopping) &&
          !isPlanTerminal
        "
        class="mass-close-btn market"
        @mouseenter="cfSwing01CardSetHoveredMassCloseMode('MARKET')"
        @mouseleave="cfSwing01CardSetHoveredMassCloseMode()"
        @click.stop="cfSwing01CardHandleMassClose('MARKET')"
        :title="
          $t(
            'plan.plan_card_cfswing01.tooltip.close_positions_full_market_price_cancel_open_orders_immediately_close_current_positions_market_price',
          )
        "
        :disabled="isPlanStopping"
        :style="isPlanStopping ? 'opacity: 0.3; cursor: not-allowed' : ''"
      >
        {{ $t('plan.plan_card_cfswing01.text.whole_city_flat') }}
      </button>
    </template>

    <template #default="{ isExpanded }">
      <!-- CFswing01 Panel -->
      <div v-if="plan.type === 'plan_both_CFswing01' && isExpanded" class="cf-swing-panel">
        <div v-if="cfSwing01BeProtectionIssueText" class="be-protection-warning-details">
          {{ cfSwing01BeProtectionIssueText }}
        </div>
        <div class="panel-row">
          <div class="panel-item">
            <span v-if="shouldShowCloseAvg" class="label">{{
                  $t('plan.plan_card_cfswing01.text.should_show_close_avg', {
                    p0: cfSwing01PanelData.symbol,
                  })
            }}</span>
            <CfSwingPnlPriceLabel
              v-else
              :plan="plan"
              :runtime-plan="remotePlanData"
              :symbol="cfSwing01PanelData.symbol"
            />
            <div class="dot-spacer"></div>
            <span class="value" v-if="shouldShowCloseAvg">{{
              cfSwing01PanelData.closeFilledQty > 0
                ? cfSwing01PanelData.closeAvgPrice.toFixed(2)
                : '--'
            }}</span>
            <span class="value" v-else>{{ cfSwing01RealtimePriceText }}</span>
          </div>
          <div class="panel-item">
            <span class="label">{{
              $t('plan.plan_card_cfswing01.text.global_stop_loss_trigger_price')
            }}</span>
            <div class="dot-spacer"></div>
            <span class="value accent-gold">{{ cfSwing01CardStopLossTriggerText }}</span>
          </div>
        </div>
        <div class="panel-row">
          <div class="panel-item">
            <!-- 根据 orderMode 动态显示成本 -->
            <span class="label">{{
              plan.params?.orderMode === 'BY_BASE'
                ? $t('plan.plan_card_cfswing01.text.total_currency_amount_currently_opened')
                : $t('plan.plan_card_cfswing01.text.current_total_cost_holding_positions')
            }}</span>
            <div class="dot-spacer"></div>
            <span class="value" v-if="plan.params?.orderMode === 'BY_BASE'"
              >{{ cfSwing01PanelData.investedQty.toFixed(4) }} {{ baseCoin }} /
              {{ cfSwing01PanelData.totalPlanAmount }} {{ baseCoin }} ({{
                cfSwing01CardInvestmentProgressPct
              }}%)</span
            >
            <span class="value" v-else
              >{{ cfSwing01PanelData.investedAmount.toFixed(2) }} U /
              {{ cfSwing01PanelData.totalPlanAmount }} U ({{
                cfSwing01CardInvestmentProgressPct
              }}%)</span
            >
          </div>
          <div class="panel-item">
            <!-- 根据 orderMode 互换显示 -->
            <span class="label">{{
              plan.params?.orderMode === 'BY_BASE'
                ? $t('plan.plan_card_cfswing01.text.current_total_cost_holding_positions')
                : $t('plan.plan_card_cfswing01.text.total_currency_amount_currently_opened')
            }}</span>
            <div class="dot-spacer"></div>
            <span class="value" v-if="plan.params?.orderMode === 'BY_BASE'"
              >{{ cfSwing01PanelData.investedAmount.toFixed(2) }} U</span
            >
            <span class="value" v-else
              >{{ cfSwing01PanelData.investedQty.toFixed(4) }} {{ baseCoin }}</span
            >
          </div>
        </div>
        <div class="panel-row">
          <div class="panel-item">
            <span class="label">{{
              $t('plan.plan_card_cfswing01.text.current_unrealized_profit_loss')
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
            <span class="value" v-if="isUnrealizedPnlVisible"
              >{{ cfSwing01CardFormatPnl(cfSwing01PanelData.unrealizedPnl) }} U</span
            >
            <span class="value" v-else>***</span>
          </div>
          <div class="panel-item">
            <span class="label">{{
              $t('plan.plan_card_cfswing01.text.current_profit_loss_achieved')
            }}</span>
            <button
              class="icon-btn eye-btn"
              @click.stop="isRealizedPnlVisible = !isRealizedPnlVisible"
            >
              <svg
                v-if="isRealizedPnlVisible"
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
            <span class="value" v-if="isRealizedPnlVisible"
              >{{ cfSwing01CardFormatPnl(cfSwing01PanelData.realizedPnl) }} U</span
            >
            <span class="value" v-else>***</span>
          </div>
        </div>
        <div class="panel-row">
          <div class="panel-item">
            <span class="label"
              >{{ $t('plan.plan_card_cfswing01.text.current')
              }}<span
                :class="{
                  'text-green': cfSwing01PanelData.direction === 'OPEN_LONG',
                  'text-red': cfSwing01PanelData.direction === 'OPEN_SHORT',
                }"
                >{{
                  cfSwing01PanelData.direction === 'OPEN_LONG'
                    ? $t('plan.plan_card_cfswing01.text.open_long')
                    : $t('plan.plan_card_cfswing01.text.open_short')
                }}</span
              >{{ $t('plan.plan_card_cfswing01.text.average_price') }}</span
            >
            <div class="dot-spacer"></div>
            <span class="value">{{ cfSwing01PanelData.avgEntryPrice.toFixed(2) }}</span>
          </div>
          <div class="panel-item">
            <span class="label label-with-info-icon"
              >{{ $t('plan.plan_card_cfswing01.text.break_even_price') }}
              <InfoIcon
                class="break-even-info-icon"
                :title="$t('plan.plan_card_cfswing01.tooltip.break_even_title')"
                align="right"
                width="360px"
              >
                <div class="tt-desc break-even-tooltip-text">
                  {{ cfSwing01CardBreakEvenTooltipText }}
                </div>
              </InfoIcon></span
            >
            <div class="dot-spacer"></div>
            <span class="value">{{
              cfSwing01CardAdjustedAvgEntryPrice > 0
                ? cfSwing01CardAdjustedAvgEntryPrice.toFixed(2)
                : '--'
            }}</span>
          </div>
        </div>
      </div>

      <div class="plan-body" v-show="isExpanded">
        <div class="plan-progress-bar" v-show="progressWidth > 0">
          <div class="pp-fill" :style="{ width: progressWidth + '%' }"></div>
        </div>
        <div class="slots-wrapper">
          <PlanSlot
            v-for="(slot, idx) in filteredSlots"
            :key="slot.index"
            :slotData="slot"
            :all-slots-state="mergedSlots"
            :currencyUnit="currencyUnitDisplay"
            :isLast="idx === filteredSlots.length - 1"
            :planId="plan.plan_id"
            :activeContext="activeContext"
            :showCopyBtn="false"
            :planType="plan.type"
            :planParams="plan.params"
            :isSeqDisabled="slot.index > firstEmptySlotIndex"
            :current-price="cfSwing01PanelData.realtimePrice"
            :is-plan-terminal="isPlanTerminal"
            :disable-auto-close-toggle="
              cfSwing01CardDisableAutoCloseToggle ||
              cfSwing01CardAutoCloseTogglePendingSlots.has(Number(slot.index))
            "
            :header-hover-close-mode="cfSwing01CardHoveredMassCloseMode"
            :available-accounts="availableAccounts"
            :plan-realtime-stats="remotePlanData.realtime_stats || {}"
            :is-optimistic-plan="isOptimisticPlan"
            :is-plan-stopping="isPlanStopping"
            :plan-status="String(planStatus.class || 'draft').toUpperCase()"
            @lock-toggle="cfSwing01CardHandleSlotAction('lock-toggle', $event)"
            @add-task="cfSwing01CardHandleSlotAction('add-task', $event)"
            @configure-slot="cfSwing01CardHandleSlotAction('configure-slot', $event)"
            @toggle-auto-close-orders="
              cfSwing01CardHandleSlotAction('toggle-auto-close-orders', $event)
            "
            @remove-slot="cfSwing01CardHandleSlotAction('remove-slot', $event)"
            @remove-task="cfSwing01CardHandleSlotAction('remove-task', $event)"
            @cancel-task="emit('cancel-task', $event)"
            @update-slot-title="cfSwing01CardHandleSlotAction('update-slot-title', $event)"
            @slot-mass-close="cfSwing01CardHandleSlotAction('slot-mass-close', $event)"
          />
        </div>
      </div>
    </template>
  </PlanCardBase>
</template>

<style scoped>
.be-protection-warning {
  color: var(--accent-gold);
  white-space: nowrap;
}

.be-protection-warning-details {
  color: var(--accent-gold);
  white-space: pre-line;
}

.plan-card :deep(.cf-swing-panel) {
  position: relative;
  z-index: 20;
}

.plan-card :deep(.plan-body) {
  position: relative;
  z-index: 30;
  overflow: visible;
}

.label-with-info-icon {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}

.label-with-info-icon :deep(.info-icon-wrapper) {
  display: inline-flex;
  align-items: center;
  transform: translateY(1px);
}

.break-even-info-icon :deep(.info-tooltip) {
  top: calc(100% + 8px) !important;
  left: 8px !important;
  right: auto !important;
  margin-top: 0 !important;
  transform: none !important;
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-word;
  transition:
    opacity 0.2s,
    visibility 0.2s !important;
  animation: none !important;
  z-index: 2200;
}

.break-even-info-icon :deep(.info-tooltip.is-right::after) {
  left: 16px !important;
  right: auto !important;
  margin-left: 0 !important;
}

.break-even-info-icon :deep(.info-icon-wrapper:hover .info-tooltip) {
  animation: none !important;
  transform: none !important;
}

.break-even-tooltip-text {
  white-space: pre-line;
  line-height: 1.45;
}

.slot-visibility-btn {
  appearance: none;
  -webkit-appearance: none;
  border: none;
  background: transparent;
  padding: 0;
  margin: 0;
  position: relative;
  top: -0.5px;
  left: -1px;
  color: var(--text-tertiary);
}

.slot-visibility-btn svg {
  width: 100%;
  height: 100%;
  display: block;
}

.slot-visibility-btn .slot-visibility-shape {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.35;
  stroke-linejoin: round;
  stroke-linecap: round;
}

.slot-visibility-btn .slot-visibility-fold {
  stroke: currentColor;
  stroke-width: 1.15;
  stroke-linecap: round;
}

.slot-visibility-btn .slot-visibility-slash {
  stroke: currentColor;
  stroke-width: 1.3;
  stroke-linecap: round;
}

.slot-visibility-btn:hover {
  color: var(--text-primary);
}

.slot-visibility-btn.active {
  color: var(--text-primary);
}
</style>
