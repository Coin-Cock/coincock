<!-- src/components/plans/PlanCard.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import api from '@/services/api/client'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import PlanSlot from '../slots/PlanSlot_Scaled.vue'
import PlanCardBase, { usePlanRuntimeStateFromBase } from '../base/Base_PlanCard.vue'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useBaseData } from '@/composables/app/useBaseData'
import { appendPlanTradingIdentityToPayload } from '@/composables/plan/planTradingIdentity'
import { fmtTime } from '@/components/plans/base/planDisplayFormatters'
import { useToast } from '@/composables/shared/useToast'
import { getDefaultPlanFeedMode, normalizeFeedMode } from '@/utils/feedMode'
import { requiresHyperliquidPlanLastFeed } from './hyperliquidLastFeed'
import { isFormalTaskId } from '@/utils/recordId'
import { isPlanPmAutoAliasParams } from './planPmAutoAlias'

// ===== Module: scaledCard =====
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
  isOptimisticPlan: { type: Boolean, default: false },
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
])

const { addToast } = useToast()
const { confirmConfig, actionConfirmConfig } = useBaseData()
const scaledCardGetSelectedAccountId = () => localStorage.getItem('trade_selected_account') || ''
const scaledCardIsPredictionMarketAutoAlias = isPlanPmAutoAliasParams
const isScaledStarting = ref(false)
const scaledCardSlotCopyPendingCount = ref(0)
const scaledCardSlotCopyInFlight = ref(false)
const scaledCardSlotCopyPending = computed(() => scaledCardSlotCopyPendingCount.value > 0)

const {
  removeTaskFromSlot,
  localPlans,
  saveDraftChildConfig,
  applyRemotePlanSnapshot,
} = usePlanStore()

const remotePlanData = computed(() => {
  return props.globalTasks[props.plan.plan_id] || props.plan
})

const scaledCardBuildSlotPlanParams = (params = {}) => {
  if (!params || typeof params !== 'object') return {}
  if (!scaledCardIsPredictionMarketAutoAlias(params)) return params

  const tokenId = String(
    params.selectedTokenId ||
      params.selected_token_id ||
      params.tokenId ||
      params.token_id ||
      params.rawAssetId ||
      params.raw_asset_id ||
      params.symbol ||
      '',
  ).trim()
  const providerId =
    String(params.provider_id || params.providerId || params.exchange || '')
      .trim()
      .toLowerCase() === 'hyperliquid'
      ? 'hyperliquid'
      : 'polymarket'
  const quoteCurrency = String(params.quoteCurrency || params.quote_currency || 'USDC')
    .trim()
    .toUpperCase()

  return {
    ...params,
    symbol: '',
    exchange: providerId,
    providerId,
    provider_id: providerId,
    marketType: 'PM',
    market_type: 'PM',
    quoteCurrency,
    quote_currency: quoteCurrency,
    ...(tokenId
      ? {
          selectedTokenId: tokenId,
          selected_token_id: tokenId,
          tokenId,
          token_id: tokenId,
          rawAssetId: params.rawAssetId || params.raw_asset_id || '',
          raw_asset_id: params.raw_asset_id || params.rawAssetId || '',
        }
      : {}),
  }
}

const scaledCardSlotPlanParams = computed(() =>
  scaledCardBuildSlotPlanParams(props.plan?.params || {}),
)

const scaledCardBuildCopyPlanPayload = () => {
  const planData = remotePlanData.value || props.plan || {}
  const params = planData.params && typeof planData.params === 'object' ? planData.params : {}
  return {
    type: 'plan_both_Scaled',
    planId: props.plan.plan_id,
    params: JSON.parse(JSON.stringify(params)),
  }
}

const scaledCardHandlePlanFeedModeUpdate = (mode) => {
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

const planTitle = computed(() => 'SCALED')

const planDirectionClass = computed(() => '')
const scaledCardBaseCoin = computed(() => {
  const symbol = String(props.plan?.params?.symbol || '')
  if (!symbol) return '--'
  return symbol.split('/')[0] || '--'
})

const SCALED_POSITION_OPERATION = Object.freeze({
  OPEN: 'OPEN',
  CLOSE: 'CLOSE',
})

const SCALED_POSITION_DIRECTION = Object.freeze({
  LONG: 'LONG',
  SHORT: 'SHORT',
})

const SCALED_SEGMENT_PARAM_MODE = Object.freeze({
  GENERIC_TRIGGER: 'GENERIC_TRIGGER',
  LIMIT_PRICE: 'LIMIT_PRICE',
  COND_LIMIT_PRICE: 'COND_LIMIT_PRICE',
  BE_ROI: 'BE_ROI',
  WICK_OFFSET: 'WICK_OFFSET',
})

const SCALED_SEGMENT_MODE_LABEL = Object.freeze({
  [SCALED_SEGMENT_PARAM_MODE.GENERIC_TRIGGER]: tGlobal('plan.plan_card_scaled.text.universal_price_trigger'),
  [SCALED_SEGMENT_PARAM_MODE.LIMIT_PRICE]: tGlobal('plan.plan_card_scaled.text.exclusive_ordinary_limit_price'),
  [SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE]: tGlobal('plan.plan_card_scaled.text.exclusive_cond_order_limit_price'),
  [SCALED_SEGMENT_PARAM_MODE.BE_ROI]: tGlobal('plan.plan_card_scaled.text.exclusive_capital_loss'),
  [SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET]: tGlobal('plan.plan_card_scaled.text.dedicated_needle_pick_up_list'),
})

const scaledCardNormalizeScaledSegmentMode = (raw) => {
  const v = String(raw || '')
    .trim()
    .toUpperCase()
  return Object.values(SCALED_SEGMENT_PARAM_MODE).includes(v)
    ? v
    : SCALED_SEGMENT_PARAM_MODE.GENERIC_TRIGGER
}

const scaledSegmentMode = computed(() =>
  scaledCardNormalizeScaledSegmentMode(props.plan?.params?.segmentParamMode),
)

const scaledSegmentModeLabel = computed(
  () =>
    SCALED_SEGMENT_MODE_LABEL[scaledSegmentMode.value] || SCALED_SEGMENT_MODE_LABEL.GENERIC_TRIGGER,
)

const isScaledPercentRangeMode = computed(
  () =>
    scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.BE_ROI ||
    scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET,
)

const scaledRangeLabel = computed(() => {
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.LIMIT_PRICE)
    return tGlobal('plan.plan_card_scaled.text.exchange_limit_order_range_default')
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE)
    return tGlobal('plan.plan_card_scaled.text.cond_order_limit_price_range_default')
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.BE_ROI) return tGlobal('plan.plan_card_scaled.text.breakeven_activation_ratio_interval_default')
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET)
    return tGlobal('plan.plan_card_scaled.text.pin_offset_proportion_interval_default')
  return tGlobal('plan.plan_card_scaled.text.price_range_default')
})

const scaledCardFormatScaledRangeValue = (value, usePercent = false) => {
  if (value === null || value === undefined || value === '') return '--'
  const txt = String(value).trim()
  if (!txt) return '--'
  if (!usePercent) return txt
  return txt.endsWith('%') ? txt : `${txt}%`
}

const scaledRangeText = computed(() => {
  const usePercent = isScaledPercentRangeMode.value
  const minVal = scaledCardFormatScaledRangeValue(props.plan?.params?.minPrice, usePercent)
  const maxVal = scaledCardFormatScaledRangeValue(props.plan?.params?.maxPrice, usePercent)
  return `${minVal} ~ ${maxVal}`
})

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

const scaledCardAllChildTasks = computed(() =>
  mergedSlots.value
    .flatMap((slot) => slot.tasks || [])
    .filter((task) => task && !task.isPlaceholder),
)

const scaledCardToFiniteNumber = (value) => {
  const num = parseFloat(value)
  return Number.isFinite(num) ? num : null
}

const scaledCardResolveOperationDirection = (task) => {
  const params = task?.params || {}
  const action = String(params.action || '').trim().toUpperCase()
  const side = String(params.side || '').trim().toUpperCase()
  const closeSide = String(params.closeSide || '').trim().toUpperCase()

  if (action === SCALED_POSITION_OPERATION.OPEN) {
    if (side === 'BUY')
      return { operation: SCALED_POSITION_OPERATION.OPEN, direction: SCALED_POSITION_DIRECTION.LONG }
    if (side === 'SELL')
      return { operation: SCALED_POSITION_OPERATION.OPEN, direction: SCALED_POSITION_DIRECTION.SHORT }
  }

  if (action === SCALED_POSITION_OPERATION.CLOSE) {
    if (side === 'SELL')
      return {
        operation: SCALED_POSITION_OPERATION.CLOSE,
        direction: SCALED_POSITION_DIRECTION.LONG,
      }
    if (side === 'BUY')
      return {
        operation: SCALED_POSITION_OPERATION.CLOSE,
        direction: SCALED_POSITION_DIRECTION.SHORT,
      }
  }

  if (closeSide === 'LONG') {
    return {
      operation: SCALED_POSITION_OPERATION.CLOSE,
      direction: SCALED_POSITION_DIRECTION.LONG,
    }
  }
  if (closeSide === 'SHORT') {
    return {
      operation: SCALED_POSITION_OPERATION.CLOSE,
      direction: SCALED_POSITION_DIRECTION.SHORT,
    }
  }

  return null
}

const scaledCardExtractFilledQty = (task) => {
  const stats = task?.realtime_stats || {}
  const qtyCandidates = [
    stats.real_filled,
    stats.filled_qty,
    stats.last_filled_qty,
    stats.filled,
  ]

  let fallback = null
  for (const raw of qtyCandidates) {
    const parsed = scaledCardToFiniteNumber(raw)
    if (parsed === null) continue
    if (fallback === null) fallback = parsed
    if (parsed > 0) return parsed
  }

  return fallback || 0
}

const scaledCardExtractFilledPrice = (task) => {
  const stats = task?.realtime_stats || {}
  const priceCandidates = [
    stats.real_filled_price,
    stats.avg_fill_price,
    stats.filled_price,
    stats.avg_price,
    stats.last_filled_price,
    task?.avg_price,
    task?.filled_avg_price,
  ]

  for (const raw of priceCandidates) {
    const parsed = scaledCardToFiniteNumber(raw)
    if (parsed !== null && parsed > 0) return parsed
  }

  const filledQty = scaledCardExtractFilledQty(task)
  const filledValueCandidates = [stats.real_filled_value, stats.filled_value]
  for (const raw of filledValueCandidates) {
    const filledValue = scaledCardToFiniteNumber(raw)
    if (filledValue !== null && filledValue > 0 && filledQty > 0) {
      return filledValue / filledQty
    }
  }

  return 0
}

const scaledCardUniformOperationDirection = computed(() => {
  const tasks = scaledCardAllChildTasks.value
  if (!tasks.length) return null

  let first = null
  for (const task of tasks) {
    const resolved = scaledCardResolveOperationDirection(task)
    if (!resolved) return null
    if (!first) {
      first = resolved
      continue
    }
    if (first.operation !== resolved.operation || first.direction !== resolved.direction) {
      return null
    }
  }

  return first
})

const scaledCardPanelStats = computed(() => {
  const uniform = scaledCardUniformOperationDirection.value
  if (!uniform) return { canShow: false }

  let totalQty = 0
  let totalValue = 0
  for (const task of scaledCardAllChildTasks.value) {
    const qty = scaledCardExtractFilledQty(task)
    const price = scaledCardExtractFilledPrice(task)
    if (!(qty > 0) || !(price > 0)) continue
    totalQty += qty
    totalValue += qty * price
  }

  if (!(totalQty > 0) || !(totalValue > 0)) {
    return { canShow: false, ...uniform }
  }

  return {
    canShow: true,
    ...uniform,
    totalQty,
    avgPrice: totalValue / totalQty,
  }
})

const scaledCardPanelLeftLabel = computed(() => {
  const uniform = scaledCardUniformOperationDirection.value
  if (!uniform) return tGlobal('plan.plan_card_scaled.text.current_total_coin_qty')
  return ''
})

const scaledCardPanelLeftLabelType = computed(() => {
  const uniform = scaledCardUniformOperationDirection.value
  if (!uniform) return 'plain'
  return 'with-direction'
})

const scaledCardPanelLeftDirectionWord = computed(() => {
  const uniform = scaledCardUniformOperationDirection.value
  if (!uniform) return ''

  if (uniform.operation === SCALED_POSITION_OPERATION.CLOSE) {
    return uniform.direction === SCALED_POSITION_DIRECTION.LONG
      ? tGlobal('plan.plan_card_scaled.text.close_long_word')
      : tGlobal('plan.plan_card_scaled.text.close_short_word')
  }

  return uniform.direction === SCALED_POSITION_DIRECTION.LONG
    ? tGlobal('plan.plan_card_scaled.text.open_long_word')
    : tGlobal('plan.plan_card_scaled.text.open_short_word')
})

const scaledCardResolveDirectionToneClass = (operation, direction) => {
  if (operation === SCALED_POSITION_OPERATION.OPEN) {
    if (direction === SCALED_POSITION_DIRECTION.LONG) return 'text-green'
    if (direction === SCALED_POSITION_DIRECTION.SHORT) return 'text-red'
    return ''
  }

  if (operation === SCALED_POSITION_OPERATION.CLOSE) {
    if (direction === SCALED_POSITION_DIRECTION.LONG) return 'text-red'
    if (direction === SCALED_POSITION_DIRECTION.SHORT) return 'text-green'
  }
  return ''
}

const scaledCardPanelLeftDirectionClass = computed(() => {
  const uniform = scaledCardUniformOperationDirection.value
  if (!uniform) return ''
  return scaledCardResolveDirectionToneClass(uniform.operation, uniform.direction)
})

const scaledCardPanelRightLabelType = computed(() => {
  const uniform = scaledCardUniformOperationDirection.value
  if (!uniform) return 'plain'
  return 'with-direction'
})

const scaledCardPanelRightLabelText = computed(() => {
  const uniform = scaledCardUniformOperationDirection.value
  if (!uniform) return tGlobal('plan.plan_card_scaled.text.current_avg_price')
  return tGlobal('plan.plan_card_scaled.text.current_avg_price')
})

const scaledCardPanelRightDirectionWord = computed(() => {
  const uniform = scaledCardUniformOperationDirection.value
  if (!uniform) return ''

  if (uniform.operation === SCALED_POSITION_OPERATION.CLOSE) {
    return uniform.direction === SCALED_POSITION_DIRECTION.LONG
      ? tGlobal('plan.plan_card_scaled.text.close_long_word')
      : tGlobal('plan.plan_card_scaled.text.close_short_word')
  }

  return uniform.direction === SCALED_POSITION_DIRECTION.LONG
    ? tGlobal('plan.plan_card_scaled.text.open_long_word')
    : tGlobal('plan.plan_card_scaled.text.open_short_word')
})

const scaledCardPanelRightDirectionClass = computed(() => {
  const uniform = scaledCardUniformOperationDirection.value
  if (!uniform) return ''
  return scaledCardResolveDirectionToneClass(uniform.operation, uniform.direction)
})

const scaledCardPanelQtyText = computed(() => {
  const stats = scaledCardPanelStats.value
  if (!stats.canShow) return '--'
  return `${stats.totalQty.toFixed(4)} ${scaledCardBaseCoin.value}`
})

const scaledCardPanelAvgText = computed(() => {
  const stats = scaledCardPanelStats.value
  if (!stats.canShow) return '--'
  return stats.avgPrice.toFixed(2)
})

const { planStatus, isPlanReallyOver, isPlanTerminal, isPlanStopping, currencyUnitDisplay } =
  usePlanRuntimeStateFromBase(props)
const isScaledFinalizing = ref(false)
const scaledCardFinalizeBtnDisabled = computed(
  () => isScaledFinalizing.value || isPlanStopping.value || planStatus.value.class === 'settling',
)
const scaledCardShowFinalizeBtn = computed(() => {
  if (props.plan?.type !== 'plan_both_Scaled') return false
  if (isPlanTerminal.value) return false
  const cls = String(planStatus.value?.class || '')
  return ['running', 'waiting', 'paused', 'settling'].includes(cls)
})

const progressWidth = computed(() => 0)
let scaledCardDraftPricePollTimer = null

const scaledCardResolveDraftPriceParams = () => {
  if (props.plan?.type !== 'plan_both_Scaled') return null

  const symbolRaw = String(props.plan?.params?.symbol || '').trim().toUpperCase()
  if (!symbolRaw) return null

  const symbolParts = symbolRaw.split('/')
  const baseSymbol = (symbolParts[0] || '').trim()
  const quoteSymbol = (symbolParts[1] || props.plan?.params?.quote_currency || props.plan?.params?.quoteCurrency || '')
    .trim()
    .toUpperCase()
  if (!baseSymbol || !quoteSymbol) return null

  let exchange = String(props.plan?.params?.exchange || '')
    .trim()
    .toLowerCase()
  let account = String(props.plan?.params?.account || '')
    .trim()

  if (!exchange) {
    const selectedAccountId = scaledCardGetSelectedAccountId()
    const [selectedExchange, selectedAccount] = String(selectedAccountId || '').split('/')
    const normalizedSelectedExchange = String(selectedExchange || '')
      .trim()
      .toLowerCase()
    const normalizedSelectedAccount = String(selectedAccount || '').trim()
    exchange = normalizedSelectedExchange
    account = account || normalizedSelectedAccount
  }

  if (!exchange) return null

  const marketType = String(props.plan?.params?.marketType || props.plan?.params?.market_type || '')
    .trim()
    .toUpperCase()
  if (!marketType) return null

  const resolvedDexType = props.plan?.params?.hyperliquidDexType || props.plan?.params?.hyperliquid_dex_type

  return {
    exchange,
    account,
    symbol: baseSymbol,
    quote_currency: quoteSymbol,
    market_type: marketType,
    hyperliquid_dex_type: resolvedDexType || undefined,
  }
}

const scaledCardShouldPollDraftPrice = computed(() => {
  if (props.plan?.type !== 'plan_both_Scaled') return false
  if (isPlanReallyOver.value || isPlanTerminal.value) return false
  return String(planStatus.value?.class || '').toLowerCase() === 'draft'
})

const scaledCardPollDraftPrice = async () => {
  if (!scaledCardShouldPollDraftPrice.value) return
  const params = scaledCardResolveDraftPriceParams()
  if (!params) return

  try {
    await api.get('/price', {
      params: {
        ...params,
        scene: 'PLAN_SCALED_DRAFT_PRICE',
        context_label: `Scaled-${String(props.plan?.plan_id || '').trim() || '--'}`,
      },
      timeout: 1000,
    })
  } catch {
    // 草稿预热询价失败不阻断主流程，下轮继续尝试。
  }
}

const scaledCardStopDraftPricePolling = () => {
  if (!scaledCardDraftPricePollTimer) return
  clearInterval(scaledCardDraftPricePollTimer)
  scaledCardDraftPricePollTimer = null
}

const scaledCardEnsureDraftPricePolling = () => {
  if (!scaledCardShouldPollDraftPrice.value) {
    scaledCardStopDraftPricePolling()
    return
  }
  if (!scaledCardResolveDraftPriceParams()) {
    scaledCardStopDraftPricePolling()
    return
  }
  if (scaledCardDraftPricePollTimer) return

  scaledCardPollDraftPrice()
  scaledCardDraftPricePollTimer = setInterval(() => {
    scaledCardPollDraftPrice()
  }, getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.LIVE_PRICE))
}

const handleFrontendPollingSettingsUpdated = () => {
  if (!scaledCardDraftPricePollTimer) return
  scaledCardEnsureDraftPricePolling()
}

const scaledCardHandleCopyDownScaled = async (payload) => {
  const sourceIndex = payload.index
  const mode = payload.mode
  const planId = props.plan.plan_id
  const pendingAlreadyStarted = payload.pendingAlreadyStarted === true
  if (scaledCardSlotCopyInFlight.value) {
    if (pendingAlreadyStarted) scaledCardHandleCopyIntentEnd()
    return
  }
  scaledCardSlotCopyInFlight.value = true
  if (!pendingAlreadyStarted) {
    scaledCardSlotCopyPendingCount.value += 1
  }
  try {
    const res = await api.post(`/plans/${planId}/scaled/slots/copy`, {
      sourceSlotIndex: sourceIndex,
      mode,
    })
    const remotePlan = res?.data?.plan
    if (remotePlan) {
      applyRemotePlanSnapshot(
        {
          ...remotePlan,
          plan_id: res?.data?.plan_id || remotePlan.task_id || remotePlan.plan_id,
        },
        { activeTasksMap: res?.data?.active_tasks || {} },
      )
    }
  } catch (e) {
    alert(
      tGlobal('plan.use_slot_configuration.dialog.failed_dispatch_task_param0', {
        p0: e.response?.data?.detail || e.message,
      }),
    )
  } finally {
    scaledCardSlotCopyInFlight.value = false
    scaledCardSlotCopyPendingCount.value = Math.max(0, scaledCardSlotCopyPendingCount.value - 1)
  }
}

const scaledCardHandleCopyIntentStart = () => {
  scaledCardSlotCopyPendingCount.value += 1
}

const scaledCardHandleCopyIntentEnd = () => {
  scaledCardSlotCopyPendingCount.value = Math.max(0, scaledCardSlotCopyPendingCount.value - 1)
}

const scaledCardFormatQuotaValue = (value) => {
  const parsed = Number.parseFloat(value)
  if (!Number.isFinite(parsed)) return String(value ?? '--')
  const text = parsed.toLocaleString('en-US', {
    useGrouping: false,
    maximumFractionDigits: 6,
  })
  return text.includes('.') ? text.replace(/0+$/, '').replace(/\.$/, '') : text
}

const scaledCardResolvePlannedAmount = (strategyPayload) => {
  const strategyName = String(strategyPayload?.strategy_name || '')
    .trim()
    .toLowerCase()

  if (strategyName === 'strangle') {
    const longAmount = Number.parseFloat(strategyPayload?.strangleLongAmount)
    const shortAmount = Number.parseFloat(strategyPayload?.strangleShortAmount)
    const hasLongAmount = Number.isFinite(longAmount)
    const hasShortAmount = Number.isFinite(shortAmount)
    const strangleOco =
      strategyPayload?.strangleOCO === true ||
      String(strategyPayload?.strangleOCO || '')
        .trim()
        .toLowerCase() === 'true'

    if (hasLongAmount && hasShortAmount) {
      return strangleOco ? Math.max(longAmount, shortAmount) : longAmount + shortAmount
    }
  }

  const amount = Number.parseFloat(strategyPayload?.amount)
  return Number.isFinite(amount) ? amount : null
}

const scaledCardCalculateSlotRemainingQuota = (slot, editingTaskId = '') => {
  const total = Number.parseFloat(slot?.quota)
  if (!Number.isFinite(total)) return null

  const used = (slot?.tasks || []).reduce((sum, task) => {
    if (!task || task.isPlaceholder || task.status === 'CANCELLED') return sum
    if (editingTaskId && task.task_id === editingTaskId) return sum
    const amount = Number.parseFloat(task.params?.amount)
    return Number.isFinite(amount) ? sum + amount : sum
  }, 0)

  return Math.max(0, Number.parseFloat((total - used).toFixed(6)))
}

const scaledCardResolveSlotRemainingQuota = ({ slot, editingTaskId, slotLimitInfo }) => {
  const limitRemaining = Number.parseFloat(slotLimitInfo?.remaining)
  if (Number.isFinite(limitRemaining)) return Math.max(0, limitRemaining)
  return scaledCardCalculateSlotRemainingQuota(slot, editingTaskId)
}

const scaledCardValidateSlotQuota = ({
  strategyPayload,
  slot,
  editingTaskId = '',
  slotLimitInfo = null,
}) => {
  const remainingQuota = scaledCardResolveSlotRemainingQuota({
    slot,
    editingTaskId,
    slotLimitInfo,
  })
  const plannedAmount = scaledCardResolvePlannedAmount(strategyPayload)
  if (!Number.isFinite(remainingQuota) || !Number.isFinite(plannedAmount)) return true
  if (plannedAmount <= remainingQuota + 1e-8) return true

  const unit =
    String(slotLimitInfo?.unit || currencyUnitDisplay.value || 'U')
      .trim() || 'U'
  alert(
    tGlobal('plan.plan_card_scaled.dialog.subtask_amount_param0_exceeds_remaining_quota_param1_param2', {
      p0: scaledCardFormatQuotaValue(plannedAmount),
      p1: scaledCardFormatQuotaValue(remainingQuota),
      p2: unit,
    }),
  )
  return false
}

const scaledCardHandleConfirm = async ({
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

  const editingTaskId = String(
    slot.tasks?.[taskIndex]?.task_id || strategyPayload?.task_id || '',
  ).trim()
  const quotaPassed = scaledCardValidateSlotQuota({
    strategyPayload,
    slot,
    editingTaskId,
    slotLimitInfo,
  })
  if (!quotaPassed) return false

  startOptimisticTask()

  if (plan.status === 'RUNNING' || plan.status === 'PAUSED') {
    try {
      const existingTaskId = String(
        slot.tasks?.[taskIndex]?.task_id || strategyPayload?.task_id || '',
      ).trim()
      const taskPayload = { ...strategyPayload }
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
        status: 'PENDING',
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
    alert(
      tGlobal('plan.use_slot_configuration.dialog.failed_dispatch_task_param0', {
        p0: e.response?.data?.detail || e.message,
      }),
    )
    return false
  }
}

const scaledCardBuildSlotContext = (payload) => {
  const planId = props.plan.plan_id
  const plan = localPlans.value.find((p) => p.plan_id === planId) || props.plan
  if (!plan) return null

  const slotIndex = payload.slotIndex
  const taskIndex = payload.taskIndex
  const slot = plan.slots?.find((s) => s.index === slotIndex)
  if (!slot) return null

  let mergedConfig = { ...slot }
  mergedConfig.taskIndex = taskIndex

  const remotePlan = props.globalTasks[planId]
  if (remotePlan && remotePlan.plan_state && remotePlan.plan_state.slots_data) {
    mergedConfig.realtime_state = remotePlan.plan_state.slots_data[String(slotIndex)]
  }

  if (payload.taskData) {
    mergedConfig = { ...mergedConfig, ...payload.taskData }
    mergedConfig.strategy_name = payload.taskData.strategy_name
    mergedConfig.editing_task_id = payload.taskData.task_id
  } else if (taskIndex !== undefined) {
    const existingTask = slot.tasks?.[taskIndex]
    if (existingTask && !existingTask.isPlaceholder) {
      mergedConfig = { ...mergedConfig, ...existingTask.params }
      mergedConfig.strategy_name = existingTask.strategy_name
      mergedConfig.editing_task_id = existingTask.task_id
    }
  }

  if (payload.slotMeta && typeof payload.slotMeta === 'object') {
    const mergedReadOnlyFields = Array.isArray(mergedConfig._readOnlyFields)
      ? mergedConfig._readOnlyFields
      : []
    const slotMetaReadOnlyFields = Array.isArray(payload.slotMeta._readOnlyFields)
      ? payload.slotMeta._readOnlyFields
      : []
    const readOnlyFields = [
      ...new Set([...mergedReadOnlyFields, ...slotMetaReadOnlyFields]),
    ]
    mergedConfig = { ...mergedConfig, ...payload.slotMeta }
    if (Array.isArray(payload.slotMeta._readOnlyFields) || Array.isArray(mergedConfig._readOnlyFields)) {
      mergedConfig._readOnlyFields = readOnlyFields
    }
  }

  const planAccountId =
    plan.params?.exchange && plan.params?.account
      ? `${plan.params.exchange}/${plan.params.account}`
      : null

  const slotPlanParams = scaledCardBuildSlotPlanParams(plan.params || {})

  return {
    planId,
    planType: plan.type,
    slotIndex,
    taskIndex,
    slotData: mergedConfig,
    planParams: slotPlanParams,
    planAccountId,
    availableAccounts: props.availableAccounts,
    onConfirm: ({
      strategyPayload,
      startOptimisticTask,
      finalizeOptimisticTask,
      rollbackOptimisticTask,
    }) =>
      scaledCardHandleConfirm({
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

const scaledCardHandleSlotAction = async (event, payload) => {
  if (event === 'remove-task') {
    try {
      await removeTaskFromSlot(props.plan.plan_id, payload.slotIndex, payload.taskIndex, {
        deleteRecord: true,
      })
    } catch (error) {
      alert(tGlobal('plan.plan_card_scaled.dialog.startup_failed_param0', { p0: error?.response?.data?.detail || error?.message || '--' }))
    }
  } else if (event === 'copy-down') {
    await scaledCardHandleCopyDownScaled(payload)
  } else if (event === 'copy-intent-start') {
    scaledCardHandleCopyIntentStart()
  } else if (event === 'copy-intent-end') {
    scaledCardHandleCopyIntentEnd()
  } else if (event === 'configure-slot' && props.plan.type === 'plan_both_Scaled') {
    const preparedContext = scaledCardBuildSlotContext(payload)
    if (!preparedContext) return
    emit('slot-action', { event, planId: props.plan.plan_id, payload: { preparedContext } })
  } else {
    emit('slot-action', { event, planId: props.plan.plan_id, payload })
  }
}

const scaledCardHandleDeletePlan = () => {
  if (!actionConfirmConfig.value.planDelete || confirm(tGlobal('plan.plan_card_scaled.dialog.sure_delete_policy_record'))) {
    emit('delete-plan', props.plan.plan_id)
  }
}

const scaledCardHandleStartPlanScaled = async (skipConfirm = false, silent = false) => {
  if (isScaledStarting.value) return
  const plan = localPlans.value.find((p) => p.plan_id === props.plan.plan_id)
  if (!plan) return

  const selectedAccountId = scaledCardGetSelectedAccountId()

  if (!plan.params.exchange || !plan.params.account) {
    if (!selectedAccountId) {
      alert(tGlobal('plan.plan_card_scaled.dialog.select_trading_account_top_first'))
      return
    }
  }

  if (!skipConfirm && confirmConfig.value.planStart) {
    if (
      !confirm(
        tGlobal('plan.plan_card_scaled.dialog.confirm_launch_plan_trading_pair_param0_total_amount_param1_note_configured_subtasks_automatically_dispatched', { p0: plan.params.symbol, p1: plan.params.totalAmount }),
      )
    )
      return
  }

  try {
    isScaledStarting.value = true
    const payload = new URLSearchParams()
    const planFeedMode = normalizeFeedMode(
      plan.params?.feedMode ||
        plan.params?.feed_mode ||
        plan.params?.marketFeedMode ||
        plan.params?.market_feed_mode,
      getDefaultPlanFeedMode(plan.type),
    )
    scaledCardHandlePlanFeedModeUpdate(planFeedMode)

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
        alert(tGlobal('plan.plan_card_scaled.dialog.select_trading_account_top_first'))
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

    payload.append('orderCount', plan.params.orderCount)
    payload.append('minPrice', plan.params.minPrice)
    payload.append('maxPrice', plan.params.maxPrice)
    payload.append('distMode', plan.params.distMode)
    payload.append('segmentParamMode', scaledCardNormalizeScaledSegmentMode(plan.params?.segmentParamMode))

    if (plan.params.triggerPrice) {
      payload.append('triggerPrice', plan.params.triggerPrice)
      payload.append('triggerCondition', plan.params.triggerCondition)
    }
    const startPayload = {
      exchange: payload.get('exchange') || '',
      account: payload.get('account') || '',
      account_desc: payload.get('account_desc') || '',
      feedMode: planFeedMode,
    }

    const res = await api.post(`/plans/${props.plan.plan_id}/start`, startPayload)

    if (res.data && res.data.status === 'success') {
      plan.status = plan.params.triggerPrice ? 'WAITING' : 'RUNNING'
      plan._local_start_time = Date.now()

      const dispatchCount = Number.parseInt(res.data?.dispatch_count, 10) || 0

      if (!silent) {
        addToast({
          preference: 'scaled_start',
          title: tGlobal('plan.plan_card_scaled.tooltip.plan_started'),
          message: tGlobal('plan.plan_card_scaled.tooltip.message_2', { p0: dispatchCount }),
          type: 'success',
          duration: 1000,
        })
      }
    }
  } catch (e) {
    alert(tGlobal('plan.plan_card_scaled.dialog.startup_failed_param0', { p0: e.response?.data?.detail || e.message }))
  } finally {
    isScaledStarting.value = false
  }
}

const scaledCardHandleSingleStart = () => {
  if (!!props.activeContext) return
  scaledCardHandleStartPlanScaled()
}

const scaledCardHandleFinalizePlan = async () => {
  if (scaledCardFinalizeBtnDisabled.value) return

  if (!confirm(tGlobal('plan.plan_card_scaled.dialog.confirm_finish_plan_cancel_unfinished_subtasks'))) {
    return
  }

  const planId = props.plan?.plan_id
  if (!planId) return

  try {
    isScaledFinalizing.value = true
    const res = await api.post(`/plans/${planId}/scaled/finalize`)
    const finalStatus = String(res?.data?.final_status || '').toUpperCase()
    const localPlan = localPlans.value.find((p) => p.plan_id === planId)
    if (localPlan && finalStatus) {
      localPlan.status = finalStatus
    }

    addToast({
      preference: 'scaled_finalize',
      title: tGlobal('plan.plan_card_scaled.tooltip.finalize_requested'),
      message: tGlobal('plan.plan_card_scaled.tooltip.finalize_waiting_children'),
      type: 'success',
      duration: 1200,
    })
  } catch (e) {
    alert(
      tGlobal('plan.plan_card_scaled.dialog.finish_plan_failed_param0', {
        p0: e.response?.data?.detail || e.message,
      }),
    )
  } finally {
    isScaledFinalizing.value = false
  }
}

onMounted(() => {
  if (typeof window !== 'undefined') {
    window.addEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleFrontendPollingSettingsUpdated,
    )
  }
  scaledCardEnsureDraftPricePolling()
})

watch(
  () => [
    scaledCardShouldPollDraftPrice.value,
    props.plan?.params?.symbol,
    props.plan?.params?.exchange,
    props.plan?.params?.quote_currency,
  ],
  () => {
    scaledCardEnsureDraftPricePolling()
  },
  { immediate: true },
)

onUnmounted(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleFrontendPollingSettingsUpdated,
    )
  }
  scaledCardStopDraftPricePolling()
})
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
    :showCopyBtn="!scaledCardSlotCopyPending"
    :copyBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :copyDrawerBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :showStartBtn="
      !scaledCardSlotCopyPending &&
      (plan.status === 'DRAFT' || planStatus.text === $t('plan.plan_card_scaled.status.to_be_configured'))
    "
    :startBtnDisabled="!!activeContext"
    :startBtnTitle="''"
    :showDeleteBtn="isPlanTerminal"
    :showCancelBtn="!isPlanReallyOver && !isPlanTerminal"
    :cancelBtnLabel="planStatus.class === 'running' ? $t('plan.plan_card_scaled.text.stopping_strategy') : $t('plan.plan_card_scaled.text.cancel_plans')"
    :cancelBtnDisabled="!!activeContext"
    @open-settings="emit('open-settings', plan)"
    @toggle-pin="emit('toggle-pin', plan.plan_id)"
    @update-feed-mode="scaledCardHandlePlanFeedModeUpdate"
    @update-alias="(alias) => emit('update-alias', { planId: plan.plan_id, alias })"
    @start-plan="scaledCardHandleSingleStart"
    @copy-plan="!scaledCardSlotCopyPending && emit('copy-plan', scaledCardBuildCopyPlanPayload())"
    @delete-plan="scaledCardHandleDeletePlan"
    @cancel-plan="emit('cancel-plan', plan.plan_id)"
  >
    <template #tooltip-content>
      <template v-if="plan.type === 'plan_both_Scaled'">
        <div class="tt-row"> {{ $t('plan.plan_card_scaled.text.account_number_fixed') }}{{
            plan.params?.account_desc ||
            plan.params?.account ||
            remotePlanData.params?.account_desc ||
            $t('plan.plan_card_scaled.text.not_selected')
          }}
        </div>
        <div class="tt-row">{{ $t('plan.plan_card_scaled.text.trading_pair_default') }}{{ plan.params?.symbol }}</div>
        <div class="tt-row"> {{ $t('plan.plan_card_scaled.text.price_trigger_fixed') }}{{
            plan.params?.triggerPrice
              ? `${plan.params?.triggerCondition === '>=' ? '≥' : '≤'} ${plan.params?.triggerPrice}`
              : $t('plan.plan_card_scaled.text.none_immediately')
          }}
        </div>
        <div class="tt-row">{{ $t('plan.plan_card_scaled.text.piece_parameter_type_fixed') }}{{ scaledSegmentModeLabel }}</div>
        <div class="tt-row">{{ scaledRangeLabel }}：{{ scaledRangeText }}</div>
        <div class="tt-divider"></div>
        <div class="tt-row"> {{ $t('plan.plan_card_scaled.text.start_time') }}{{ remotePlanData.start_time ? fmtTime(remotePlanData.start_time) : '--' }}
        </div>
        <div class="tt-row"> {{ $t('plan.plan_card_scaled.text.end_time') }}{{ remotePlanData.end_time ? fmtTime(remotePlanData.end_time) : '--' }}
        </div>
      </template>
    </template>

    <template #extra-controls-after-start>
      <button
        v-if="scaledCardShowFinalizeBtn"
        class="start-btn"
        @click.stop="scaledCardHandleFinalizePlan"
        :disabled="scaledCardFinalizeBtnDisabled"
        :style="scaledCardFinalizeBtnDisabled ? 'opacity: 0.3; cursor: not-allowed' : ''"
      >
        {{ $t('plan.plan_card_scaled.text.finish_plan_early') }}
      </button>
    </template>

    <template #default="{ isExpanded }">
      <div v-if="plan.type === 'plan_both_Scaled' && isExpanded" class="cf-swing-panel">
        <div class="panel-row">
          <div class="panel-item">
            <span v-if="scaledCardPanelLeftLabelType === 'with-direction'" class="label"
              >{{ $t('plan.plan_card_scaled.text.current_prefix') }}<span
                :class="scaledCardPanelLeftDirectionClass"
                >{{ scaledCardPanelLeftDirectionWord }}</span
              >{{ $t('plan.plan_card_scaled.text.total_coin_qty_suffix') }}</span
            >
            <span v-else class="label">{{ scaledCardPanelLeftLabel }}</span>
            <div class="dot-spacer"></div>
            <span class="value">{{ scaledCardPanelQtyText }}</span>
          </div>
          <div class="panel-item">
            <span v-if="scaledCardPanelRightLabelType === 'with-direction'" class="label"
              >{{ $t('plan.plan_card_scaled.text.current_prefix') }}<span
                :class="scaledCardPanelRightDirectionClass"
                >{{ scaledCardPanelRightDirectionWord }}</span
              >{{ $t('plan.plan_card_scaled.text.avg_suffix') }}</span
            >
            <span v-else class="label">{{ scaledCardPanelRightLabelText }}</span>
            <div class="dot-spacer"></div>
            <span class="value">{{ scaledCardPanelAvgText }}</span>
          </div>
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
            :copyPending="scaledCardSlotCopyInFlight"
            :showCopyBtn="
              plan.status === 'DRAFT' &&
              slot.isLocked &&
              idx < plan.slots.length - 1 &&
              !plan.slots[idx + 1].isLocked
            "
            :planType="plan.type"
            :planParams="scaledCardSlotPlanParams"
            :is-plan-terminal="isPlanTerminal"
            :is-optimistic-plan="isOptimisticPlan"
            :is-plan-stopping="isPlanStopping"
            :plan-status="String(planStatus.class || 'draft').toUpperCase()"
            @lock-toggle="scaledCardHandleSlotAction('lock-toggle', $event)"
            @copy-intent-start="scaledCardHandleSlotAction('copy-intent-start', $event)"
            @copy-intent-end="scaledCardHandleSlotAction('copy-intent-end', $event)"
            @copy-down="scaledCardHandleSlotAction('copy-down', $event)"
            @add-task="scaledCardHandleSlotAction('add-task', $event)"
            @configure-slot="scaledCardHandleSlotAction('configure-slot', $event)"
            @remove-slot="scaledCardHandleSlotAction('remove-slot', $event)"
            @remove-task="scaledCardHandleSlotAction('remove-task', $event)"
            @cancel-task="emit('cancel-task', $event)"
            @update-slot-title="scaledCardHandleSlotAction('update-slot-title', $event)"
          />
        </div>
      </div>
    </template>
  </PlanCardBase>
</template>
