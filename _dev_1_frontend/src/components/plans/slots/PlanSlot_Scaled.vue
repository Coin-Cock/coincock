<!-- src/components/plans/PlanSlot.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { computed, onUnmounted, ref, watch } from 'vue'
import TaskCard from '@/components/tasks/TaskCard.vue'
import TaskCardAction_TwapForceFillRemaining from '@/components/strategies/taskCardActions/TaskCardAction_TwapForceFillRemaining.vue'
import {
  TRAY_FIELD,
  TRAY_KIND,
  getTaskTrayDebugText,
  getTrayPlaceholderDisplayText,
  isTrayFilledTask,
} from '@/composables/plan/usePlanStore'
import {
  SCALED_SEGMENT_PARAM_MODE,
  normalizeScaledMarketType,
  normalizeScaledSegmentMode,
  resolveScaledSmartRuleProfile,
} from '@/composables/plan/scaledSmartRuleProfile'
import {
  formatPmPriceText,
  getPmCentSymbol,
} from '@/components/strategies/predictionMarket/pmShared'
import { usePlanSubTaskPagePreferences } from '@/composables/user/usePlanSubTaskPagePreferences'
import PlanSlotBase, {
  SlotIconAdd,
  SlotIconCopy,
  SlotIconLock,
  isEditingPlaceholderByTrayIndex,
  useSlotExpandState,
  usePlanSlotTaskExpandState,
  useSlotCancelEmitter,
  useSlotEditingState,
  useUnlockHint,
} from '../base/Base_PlanSlot.vue'

// ===== Module: scaledSlot =====
// ===== Inputs =====
const props = defineProps({
  slotData: { type: Object, required: true },
  currencyUnit: { type: String, default: 'U' },
  isLast: Boolean,
  planId: { type: String, default: '' },
  activeContext: { type: Object, default: null },
  showCopyBtn: { type: Boolean, default: false },
  copyPending: { type: Boolean, default: false },
  planType: { type: String, default: 'plan_both_Scaled' },
  planParams: { type: Object, default: () => ({}) },
  isPlanTerminal: { type: Boolean, default: false },
  planStatus: { type: String, default: 'DRAFT' },
  isPlanStopping: { type: Boolean, default: false },
  isOptimisticPlan: { type: Boolean, default: false },
})

// ===== Outputs =====
const emit = defineEmits([
  'lock-toggle',
  'copy-intent-start',
  'copy-intent-end',
  'copy-down',
  'add-task',
  'configure-slot',
  'cancel-task',
  'remove-task',
  'update-slot-title',
])

const { isExpanded, toggleExpand } = useSlotExpandState({
  storageKey: () => `slot_expand:${props.planId || props.planType}:slot:${props.slotData?.index}`,
})
const { expandedTaskIds, toggleTaskExpand } = usePlanSlotTaskExpandState(props)
const { showUnlockHint, triggerUnlockHint } = useUnlockHint()
const { handleTaskCancel } = useSlotCancelEmitter(emit, {
  isLocked: () => props.slotData.isLocked,
  onLocked: triggerUnlockHint,
})
const { getTaskClasses } = useSlotEditingState(props)
const { resolvePlanSubTaskDefaultConfigPage } = usePlanSubTaskPagePreferences()

const fmt = (n) => (typeof n === 'number' ? parseFloat(n.toPrecision(8)) : n)
const SCALED_GENERIC_TRIGGER_STRATEGIES = Object.freeze([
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
])
const SCALED_SPOT_GENERIC_TRIGGER_BLOCKED_STRATEGIES = new Set(['flip', 'strangle'])
const SCALED_PM_GENERIC_TRIGGER_ALLOWED_STRATEGIES = Object.freeze([
  'chase',
  'limit_in_exchange',
  'twap',
  'twbp',
  'trail',
  'btd',
  'wick',
])
const scaledSlotNormalizeStrategyName = (value) => {
  return String(value || '')
    .trim()
    .toLowerCase()
}

const scaledSegmentMode = computed(() =>
  normalizeScaledSegmentMode(props.planParams?.segmentParamMode),
)

const scaledSlotHasPredictionMarketIdentity = (params = {}) =>
  Boolean(
    params?.selectedTokenId ||
      params?.selected_token_id ||
      params?.tokenId ||
      params?.token_id ||
      params?.rawAssetId ||
      params?.raw_asset_id ||
      ['polymarket', 'hyperliquid'].includes(String(params?.exchange || '').trim().toLowerCase()),
  )

const isScaledPercentMode = computed(
  () =>
    scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.BE_ROI ||
    scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET,
)
const isScaledPredictionMarket = computed(
  () =>
    normalizeScaledMarketType(props.planParams?.marketType || props.planParams?.market_type) === 'PM' ||
    scaledSlotHasPredictionMarketIdentity(props.planParams),
)

const scaledSlotValueLabel = computed(() => {
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.LIMIT_PRICE) return tGlobal('plan.plan_slot_scaled.text.exchange_listed_order_price')
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE) return tGlobal('plan.plan_slot_scaled.text.cond_order_limit_price')
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.BE_ROI) return tGlobal('plan.plan_slot_scaled.text.capital_guaranteed_activation_ratio')
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET) return tGlobal('plan.plan_slot_scaled.text.pin_offset_ratio')
  return tGlobal('plan.plan_slot_scaled.text.price_trigger')
})

const scaledSlotFormatScaledSlotValue = (value) => {
  const base = fmt(value)
  if (base === null || base === undefined || base === '') return '--'
  if (isScaledPredictionMarket.value && !isScaledPercentMode.value) {
    const centsText = formatPmPriceText(base)
    return centsText ? `${centsText}${getPmCentSymbol()}` : '--'
  }
  return isScaledPercentMode.value ? `${base}%` : base
}

const showSlotDetails = computed(() => {
  return props.planType === 'plan_both_Scaled'
})

const slotLabel = computed(() => tGlobal('plan.plan_slot_scaled.text.position_param0', { p0: props.slotData.index }))

const manualPlaceholderText = computed(() => {
  return tGlobal('plan.plan_slot_scaled.placeholder.click_create_new_subtask')
})
const scaledSlotGetTrayDebugText = (task) => getTaskTrayDebugText(task)
const scaledSlotIsEditingPlaceholder = (task) => {
  return isEditingPlaceholderByTrayIndex({
    activeContext: props.activeContext,
    planId: props.planId,
    slotIndex: props.slotData.index,
    task,
    trayTaskIndexField: TRAY_FIELD.taskIndex,
    trayKindField: TRAY_FIELD.kind,
    expectedTrayKind: TRAY_KIND.SCALED,
  })
}
const SCALED_TRAY_START_INDEX = 1
const SCALED_COPY_SINGLE_CLICK_DELAY_MS = 180
const SCALED_COPY_LOADING_ALERT_MUTE_MS = 600
const hasRequestedInitialPlaceholder = ref(false)
let scaledSlotCopyClickTimer = null
let scaledSlotCopyIntentActive = false
let scaledSlotCopyLoadingAlertMutedUntil = 0
const scaledSlotGetScaledHintStorageKey = (hintName) => {
  const planScope = String(props.planId || props.planType || 'unknown')
  return `scaled_${hintName}_dismissed_v1:${planScope}`
}

const scaledSlotReadScaledHintDismissed = (hintName) => {
  try {
    return localStorage.getItem(scaledSlotGetScaledHintStorageKey(hintName)) === '1'
  } catch {
    return false
  }
}

const scaledSlotWriteScaledHintDismissed = (hintName, dismissed) => {
  try {
    const key = scaledSlotGetScaledHintStorageKey(hintName)
    if (dismissed) localStorage.setItem(key, '1')
    else localStorage.removeItem(key)
  } catch {
    // 忽略本地存储失败，避免影响主流程。
  }
}

const scaledCopyHintDismissed = ref(scaledSlotReadScaledHintDismissed('slot_copy_quick_adapt_hint'))
const scaledLockHintDismissed = ref(scaledSlotReadScaledHintDismissed('slot_lock_quick_adapt_hint'))
const isFirstScaledSlot = computed(() => Number(props.slotData.index) === 1)
const scaledPlanStatus = computed(() => String(props.planStatus || 'DRAFT').toUpperCase())
const scaledPlanStoppingActive = computed(() => props.isPlanStopping)
const showCopyQuickAdaptHint = computed(
  () => props.showCopyBtn && isFirstScaledSlot.value && !scaledCopyHintDismissed.value,
)
const showLockQuickAdaptHint = computed(
  () =>
    isFirstScaledSlot.value &&
    scaledPlanStatus.value === 'DRAFT' &&
    !props.isPlanTerminal &&
    !scaledLockHintDismissed.value,
)
const scaledSlotIsOptimisticLoadingTask = (task) => {
  if (!task || task.isPlaceholder) return false
  const status = String(task.status || '').trim().toUpperCase()
  const strategyName = scaledSlotNormalizeStrategyName(task.strategy_name)
  return Boolean(
    task._is_optimistic_slot_task ||
      task.is_optimistic ||
      task._is_frontend_optimistic_task ||
      status === 'LOADING' ||
      strategyName === 'loading...',
  )
}
const scaledSlotHasOptimisticLoadingTask = computed(() =>
  (props.slotData?.tasks || []).some(scaledSlotIsOptimisticLoadingTask),
)
const scaledSlotCopyButtonTitle = computed(() =>
  scaledSlotHasOptimisticLoadingTask.value
    ? tGlobal('plan.plan_slot_scaled.dialog.copy_blocked_until_slot_task_loaded')
    : tGlobal('plan.plan_slot_scaled.tooltip.single_click_copy_configuration_next_position_double_click_right_click_adapt_remaining_positions_batches'),
)

const scaledSlotDismissCopyQuickAdaptHint = () => {
  if (scaledCopyHintDismissed.value) return
  scaledCopyHintDismissed.value = true
  scaledSlotWriteScaledHintDismissed('slot_copy_quick_adapt_hint', true)
}

const scaledSlotDismissLockQuickAdaptHint = () => {
  if (scaledLockHintDismissed.value) return
  scaledLockHintDismissed.value = true
  scaledSlotWriteScaledHintDismissed('slot_lock_quick_adapt_hint', true)
}

watch(
  () => props.planId,
  () => {
    scaledCopyHintDismissed.value = scaledSlotReadScaledHintDismissed('slot_copy_quick_adapt_hint')
    scaledLockHintDismissed.value = scaledSlotReadScaledHintDismissed('slot_lock_quick_adapt_hint')
  },
)

const scaledSlotResolveScaledTrayIndex = (taskIndex, taskData = null) => {
  const fromTaskData = taskData?.params?.[TRAY_FIELD.taskIndex] ?? taskData?.[TRAY_FIELD.taskIndex]
  const parsedFromTaskData = Number.parseInt(fromTaskData, 10)
  if (Number.isFinite(parsedFromTaskData)) return parsedFromTaskData

  if (taskIndex !== undefined && taskIndex !== null && taskIndex >= 0) {
    const indexedTask = props.slotData.tasks?.[taskIndex]
    const fromIndexedTask =
      indexedTask?.params?.[TRAY_FIELD.taskIndex] ?? indexedTask?.[TRAY_FIELD.taskIndex]
    const parsedFromIndexedTask = Number.parseInt(fromIndexedTask, 10)
    if (Number.isFinite(parsedFromIndexedTask)) return parsedFromIndexedTask
  }

  return SCALED_TRAY_START_INDEX
}

const scaledSlotGetScaledRemainingQuota = (editingTaskId = null) => {
  const total = parseFloat(props.slotData.quota || 0)
  const tasks = props.slotData.tasks || []

  const used = tasks.reduce((sum, t) => {
    if (t.isPlaceholder || t.status === 'CANCELLED' || t.task_id === editingTaskId) return sum
    return sum + parseFloat(t.params?.amount || 0)
  }, 0)

  const remaining = total - used
  return Math.max(0, parseFloat(remaining.toFixed(6)))
}

const scaledSlotBuildScaledSlotMeta = (taskIndex, taskData = null) => {
  const editingTaskId =
    taskIndex !== undefined && taskIndex !== null && taskIndex >= 0
      ? props.slotData.tasks?.[taskIndex]?.task_id || null
      : null
  const trayIndex = scaledSlotResolveScaledTrayIndex(taskIndex, taskData)

  const remainingQuota = scaledSlotGetScaledRemainingQuota(editingTaskId)
  const remainingQuotaText = String(parseFloat(remainingQuota.toFixed(6)))
  const quotaVal = parseFloat(props.slotData.quota || 0)
  const mode = scaledSegmentMode.value
  const slotPriceValue = props.slotData.price
  const planSymbolRaw = String(props.planParams?.symbol || '')
    .trim()
    .toUpperCase()
  const planSymbolParts = planSymbolRaw.split('/')
  const planPmIdentityToken = String(
    props.planParams?.selectedTokenId ||
      props.planParams?.selected_token_id ||
      props.planParams?.tokenId ||
      props.planParams?.token_id ||
      props.planParams?.rawAssetId ||
      props.planParams?.raw_asset_id ||
      '',
  ).trim()
  const planPmProviderId =
    String(
      props.planParams?.provider_id ||
        props.planParams?.providerId ||
        props.planParams?.exchange ||
        '',
    )
      .trim()
      .toLowerCase() === 'hyperliquid'
      ? 'hyperliquid'
      : 'polymarket'
  const rawPlanMarketType = String(
    props.planParams?.marketType ||
      props.planParams?.market_type ||
      (planPmIdentityToken || scaledSlotHasPredictionMarketIdentity(props.planParams) ? 'PM' : ''),
  ).trim()
  const planMarketType = rawPlanMarketType ? normalizeScaledMarketType(rawPlanMarketType) : ''
  const planBaseSymbol = (planSymbolParts[0] || '').trim()
  const planQuoteSymbol = String(
    planSymbolParts[1] ||
      props.planParams?.quote_currency ||
      props.planParams?.quoteCurrency ||
      (planMarketType === 'PM' ? 'USDC' : ''),
  )
    .trim()
    .toUpperCase()
  const planDexType = String(
    props.planParams?.hyperliquidDexType || props.planParams?.hyperliquid_dex_type || '',
  )
    .trim()
    .toLowerCase()
  const planSymbol =
    planMarketType === 'PM'
      ? ''
      : planBaseSymbol && planQuoteSymbol
      ? `${planBaseSymbol}/${planQuoteSymbol}`
      : planSymbolRaw
  const planPmSelectedTokenId = String(
    planPmIdentityToken ||
      (planMarketType === 'PM' ? props.planParams?.symbol : '') ||
      '',
  ).trim()
  const planPmOutcomeSide = String(
    props.planParams?.outcomeSide || props.planParams?.outcome_side || '',
  )
    .trim()
    .toUpperCase()
  const planOrderMode = String(props.planParams?.orderMode || 'BY_QUOTE')
  const planFuturesAction = String(
    props.planParams?.futuresAction || props.planParams?.action || '',
  )
    .trim()
    .toUpperCase()
  const smartRuleProfile = resolveScaledSmartRuleProfile({
    exchangeId: String(props.planParams?.selectedAccount || '')
      .split('/')[0]
      .trim()
      .toLowerCase(),
    marketType: planMarketType,
    futuresAction: planFuturesAction,
    segmentParamMode: mode,
  })
  const shouldForceFuturesAction =
    planMarketType === 'FUTURES' &&
    smartRuleProfile.showFuturesActionControl &&
    ['OPEN', 'CLOSE'].includes(planFuturesAction)

  let preferredStrategy = 'chase'
  let allowedStrategies = [...SCALED_GENERIC_TRIGGER_STRATEGIES]
  const readOnlyFields = ['symbol', 'orderMode']
  const forcedParams = {
    symbol: planSymbol,
    quote_currency: planQuoteSymbol,
    orderMode: planOrderMode,
  }
  if (planMarketType) {
    forcedParams.marketType = planMarketType
    forcedParams.market_type = planMarketType
    readOnlyFields.push('marketType')
  }
  if (planMarketType === 'PM') {
    forcedParams.symbol = ''
    forcedParams.exchange = planPmProviderId
    forcedParams.providerId = planPmProviderId
    forcedParams.provider_id = planPmProviderId
    forcedParams.quote_currency = planQuoteSymbol || 'USDC'
    forcedParams.eventIdentifier = planPmSelectedTokenId
    forcedParams.event_identifier = planPmSelectedTokenId
    forcedParams.originalEventIdentifier = planPmSelectedTokenId
    forcedParams.original_event_identifier = planPmSelectedTokenId
    forcedParams.selectedTokenId = planPmSelectedTokenId
    forcedParams.selected_token_id = planPmSelectedTokenId
    forcedParams.tokenId = planPmSelectedTokenId
    forcedParams.token_id = planPmSelectedTokenId
    forcedParams.rawAssetId = props.planParams?.rawAssetId || props.planParams?.raw_asset_id || ''
    forcedParams.raw_asset_id = props.planParams?.raw_asset_id || props.planParams?.rawAssetId || ''
    forcedParams.identifierMode = planPmProviderId === 'hyperliquid' ? 'RAW_ASSET_ID' : 'TOKEN_ID'
    forcedParams.identifier_mode = forcedParams.identifierMode
    forcedParams.outcomeSide = planPmOutcomeSide === 'NO' ? 'NO' : 'YES'
    forcedParams.outcome_side = forcedParams.outcomeSide
    forcedParams.outcome_label_display =
      props.planParams?.outcome_label_display ||
      props.planParams?.outcomeLabelDisplay ||
      forcedParams.outcomeSide
    forcedParams.outcome_label_raw =
      props.planParams?.outcome_label_raw || props.planParams?.outcomeLabelRaw || forcedParams.outcomeSide
    forcedParams.event_title = props.planParams?.event_title || props.planParams?.eventTitle || ''
    forcedParams.market_label_display =
      props.planParams?.market_label_display ||
      props.planParams?.marketLabelDisplay ||
      props.planParams?.instrument_label ||
      ''
    forcedParams.market_option_label =
      props.planParams?.market_option_label || props.planParams?.marketOptionLabel || ''
    forcedParams.marketOptionLabel =
      props.planParams?.marketOptionLabel || props.planParams?.market_option_label || ''
    forcedParams.market_group_label =
      props.planParams?.market_group_label || props.planParams?.marketGroupLabel || ''
    forcedParams.marketGroupLabel =
      props.planParams?.marketGroupLabel || props.planParams?.market_group_label || ''
    forcedParams.market_alias_label =
      props.planParams?.market_alias_label || props.planParams?.marketAliasLabel || ''
    forcedParams.marketAliasLabel =
      props.planParams?.marketAliasLabel || props.planParams?.market_alias_label || ''
    forcedParams.market_question = props.planParams?.market_question || props.planParams?.marketQuestion || ''
    forcedParams.market_slug = props.planParams?.market_slug || props.planParams?.marketSlug || ''
    readOnlyFields.push('marketType', 'eventIdentifier', 'selectedTokenId', 'identifierMode', 'outcomeSide')
  }
  if (shouldForceFuturesAction) {
    forcedParams.futuresAction = planFuturesAction
    forcedParams.action = planFuturesAction
    readOnlyFields.push('futuresAction')
  }
  if (planDexType) {
    forcedParams.hyperliquidDexType = planDexType
    forcedParams.hyperliquid_dex_type = planDexType
  }
  let wickConstraints = null

  if (mode === SCALED_SEGMENT_PARAM_MODE.LIMIT_PRICE) {
    preferredStrategy = 'limit_in_exchange'
    allowedStrategies = ['limit_in_exchange']
    readOnlyFields.push('triggerPrice', 'triggerCondition', 'limitExecutionMode')
    forcedParams.limitExecutionMode = 'LIMIT'
    forcedParams.limit_execution_mode = 'LIMIT'
    forcedParams.limitPrice = slotPriceValue
    forcedParams.triggerPrice = ''
  } else if (mode === SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE) {
    preferredStrategy = 'cond'
    allowedStrategies = ['cond']
    readOnlyFields.push('orderType', 'orderPrice')
    forcedParams.orderType = 'LIMIT'
    forcedParams.orderPrice = slotPriceValue
  } else if (mode === SCALED_SEGMENT_PARAM_MODE.BE_ROI) {
    preferredStrategy = 'break_even'
    allowedStrategies = ['break_even']
    readOnlyFields.push('triggerType', 'amountType')
    forcedParams.triggerType = 'ROI'
    forcedParams.triggerRoi = slotPriceValue
    forcedParams.amountType = planOrderMode === 'BY_BASE' ? 'COIN' : 'U'
  } else if (mode === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET) {
    preferredStrategy = 'wick'
    allowedStrategies = ['wick']
    readOnlyFields.push('triggerPrice', 'triggerCondition')
    forcedParams.offsetPct = slotPriceValue
    forcedParams.triggerPrice = ''
  } else {
    if (planMarketType === 'PM') {
      allowedStrategies = [...SCALED_PM_GENERIC_TRIGGER_ALLOWED_STRATEGIES]
    } else if (planMarketType === 'SPOT') {
      allowedStrategies = allowedStrategies.filter(
        (strategy) => !SCALED_SPOT_GENERIC_TRIGGER_BLOCKED_STRATEGIES.has(strategy),
      )
    }
    forcedParams.triggerPrice = slotPriceValue
  }

  const taskStrategyName = scaledSlotNormalizeStrategyName(taskData?.strategy_name)
  preferredStrategy = allowedStrategies.includes(taskStrategyName)
    ? taskStrategyName
    : resolvePlanSubTaskDefaultConfigPage({
        planScopeKey: props.planType,
        trayKind: TRAY_KIND.SCALED,
        allowedStrategies,
        fallbackStrategy: preferredStrategy,
      })

  return {
    _configTitle: tGlobal('plan.plan_slot_scaled.tooltip.config_title', { p0: props.slotData.index }),
    _headerMeta: {
      mode: 'BASIC',
      rows: [
        { label: scaledSlotValueLabel.value, value: scaledSlotFormatScaledSlotValue(props.slotData.price) },
        {
          label: tGlobal('plan.plan_slot_scaled.label.remaining_quota'),
          value: remainingQuota,
          total: Number.isFinite(quotaVal) ? quotaVal : 0,
          unit: props.currencyUnit,
          warn: remainingQuota < 0.0001,
        },
      ],
    },
    _limitInfo: {
      type: 'QUOTA',
      label: tGlobal('plan.plan_slot_scaled.label.remaining_quota'),
      total: Number.isFinite(quotaVal) ? quotaVal : 0,
      remaining: remainingQuota,
      unit: props.currencyUnit,
      warnThreshold: 0.0001,
    },
    _embeddedAmountPlaceholder: remainingQuotaText,
    _embeddedAmountFillValue: remainingQuota > 0 ? remainingQuotaText : '',
    _scaledFlipFuturesActionEditable: true,
    _scaledWickS2QuotaOnly: true,
    _scaledWickS2AmountPlaceholder: remainingQuotaText,
    _scaledWickS2AmountFillValue: remainingQuota > 0 ? remainingQuotaText : '',
    _scaledWickS2MaxAmount: remainingQuota > 0 ? remainingQuotaText : '',
    _scaledWickOffsetHighlight: mode === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET,
    _scaledEmbeddedLockContext:
      mode === SCALED_SEGMENT_PARAM_MODE.LIMIT_PRICE
        ? 'LIMIT_PRICE'
        : mode === SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE
          ? 'COND_LIMIT_PRICE'
          : mode === SCALED_SEGMENT_PARAM_MODE.BE_ROI
            ? 'BE_ROI'
            : mode === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET
              ? 'WICK_OFFSET'
              : 'GENERIC_TRIGGER',
    _scaledPlanId: props.planId,
    _scaledConfigSessionKey: [
      'scaled-config',
      props.planId || props.planType,
      props.slotData.index,
      trayIndex,
      Date.now(),
      Math.random().toString(36).slice(2, 8),
    ].join(':'),
    _preferredStrategy: preferredStrategy,
    _allowedStrategies: allowedStrategies,
    _readOnlyFields: [...readOnlyFields, 'instant'],
    instant: false,
    _wickConstraints: wickConstraints,
    _scaledSegmentParamMode: mode,
    ...(remainingQuota > 0 ? { amount: remainingQuotaText } : {}),
    ...forcedParams,
    _allowManualEntry: false,
    _trayMeta: {
      [TRAY_FIELD.slotIndex]: props.slotData.index,
      [TRAY_FIELD.taskIndex]: trayIndex,
      [TRAY_FIELD.kind]: TRAY_KIND.SCALED,
    },
    [TRAY_FIELD.slotIndex]: props.slotData.index,
    [TRAY_FIELD.taskIndex]: trayIndex,
    [TRAY_FIELD.kind]: TRAY_KIND.SCALED,
  }
}

// ============================================================
//  Scaled 通用逻辑
// ============================================================

const sortedAllTasks = computed(() => {
  const tasks = props.slotData.tasks || []
  if (tasks.length === 0) return []
  return [...tasks]
})

watch(
  () => [props.slotData?.tasks?.length || 0, !!props.slotData?._allowEmpty, props.isPlanTerminal],
  ([taskCount, allowEmpty, isTerminal]) => {
    if (isTerminal || allowEmpty || taskCount > 0) {
      hasRequestedInitialPlaceholder.value = false
      return
    }
    if (hasRequestedInitialPlaceholder.value) return
    hasRequestedInitialPlaceholder.value = true
    emit('add-task', {
      slotIndex: props.slotData.index,
      trayKind: TRAY_KIND.SCALED,
      placeholderStrategy: 'placeholder',
      minTaskIndex: SCALED_TRAY_START_INDEX,
      bootstrapCount: 1,
    })
  },
  { immediate: true },
)

const scaledSlotHandleLock = () => {
  scaledSlotDismissLockQuickAdaptHint()
  emit('lock-toggle', props.slotData.index)
}

const scaledSlotStartCopyIntent = () => {
  if (scaledSlotCopyIntentActive) return
  scaledSlotCopyIntentActive = true
  emit('copy-intent-start')
}

const scaledSlotEndCopyIntent = () => {
  if (!scaledSlotCopyIntentActive) return
  scaledSlotCopyIntentActive = false
  emit('copy-intent-end')
}

const scaledSlotClearCopyTimer = () => {
  if (!scaledSlotCopyClickTimer) return
  clearTimeout(scaledSlotCopyClickTimer)
  scaledSlotCopyClickTimer = null
}

const scaledSlotBlockCopyWhileLoading = () => {
  if (props.copyPending) {
    scaledSlotClearCopyTimer()
    scaledSlotEndCopyIntent()
    return true
  }
  if (!scaledSlotHasOptimisticLoadingTask.value) return false
  scaledSlotClearCopyTimer()
  scaledSlotEndCopyIntent()
  if (Date.now() < scaledSlotCopyLoadingAlertMutedUntil) return true
  alert(tGlobal('plan.plan_slot_scaled.dialog.copy_blocked_until_slot_task_loaded'))
  scaledSlotCopyLoadingAlertMutedUntil = Date.now() + SCALED_COPY_LOADING_ALERT_MUTE_MS
  return true
}

const scaledSlotEmitCopy = (mode) => {
  if (scaledSlotBlockCopyWhileLoading()) return
  if (mode === 'REMAINING') {
    const confirmed = confirm(
      tGlobal('plan.plan_slot_scaled.dialog.batch_adaptation_confirmation_task_configuration_current_slot_automatically_calculated_according_fund_ratio_applied_unlocked'),
    )
    if (!confirmed) {
      scaledSlotEndCopyIntent()
      return
    }
  }
  scaledSlotCopyIntentActive = false
  emit('copy-down', { index: props.slotData.index, mode, pendingAlreadyStarted: true })
}

const scaledSlotHandleCopyClick = () => {
  if (scaledSlotBlockCopyWhileLoading()) return
  scaledSlotDismissCopyQuickAdaptHint()
  scaledSlotStartCopyIntent()
  scaledSlotClearCopyTimer()
  scaledSlotCopyClickTimer = setTimeout(() => {
    scaledSlotCopyClickTimer = null
    scaledSlotEmitCopy('NEXT')
  }, SCALED_COPY_SINGLE_CLICK_DELAY_MS)
}

const scaledSlotHandleCopyRemaining = () => {
  if (scaledSlotBlockCopyWhileLoading()) return
  scaledSlotDismissCopyQuickAdaptHint()
  scaledSlotStartCopyIntent()
  scaledSlotClearCopyTimer()
  scaledSlotEmitCopy('REMAINING')
}

const scaledSlotHandleAddTask = () => {
  if (props.isPlanTerminal) return
  emit('add-task', {
    slotIndex: props.slotData.index,
    trayKind: TRAY_KIND.SCALED,
    placeholderStrategy: 'placeholder',
    minTaskIndex: SCALED_TRAY_START_INDEX,
    bootstrapCount: 1,
  })
}

const scaledSlotHandleBodyClick = (task) => {
  if (props.isPlanTerminal) return
  if (props.isOptimisticPlan) return
  if (isTrayFilledTask(task)) return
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
      slotMeta: scaledSlotBuildScaledSlotMeta(taskIndex, task),
    })
  }
}

const scaledSlotHandleRemoveTask = (task) => {
  if (props.isPlanTerminal) return
  if (isTrayFilledTask(task)) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }
  const realIndex = props.slotData.tasks.findIndex((t) => t === task || t.task_id === task.task_id)
  if (realIndex !== -1) {
    emit('remove-task', { slotIndex: props.slotData.index, taskIndex: realIndex })
  }
}

onUnmounted(() => {
  scaledSlotClearCopyTimer()
  scaledSlotEndCopyIntent()
})
</script>

<template>
  <PlanSlotBase
    :isLocked="slotData.isLocked"
    :preserveActionsOnLock="true"
    :isExpanded="isExpanded"
    :isPlanTerminal="isPlanTerminal"
    :aliasEnabled="true"
    :aliasTitle="slotData.title || ''"
    :aliasSlotIndex="slotData.index"
    @toggle-expand="toggleExpand"
    @update-slot-title="emit('update-slot-title', $event)"
  >
    <template #header-left>
      <span class="slot-index">{{ slotLabel }}</span>

      <template v-if="showSlotDetails">
        <span class="slot-price"
          >{{ scaledSlotValueLabel }} @ {{ scaledSlotFormatScaledSlotValue(slotData.price) }}</span
        >
        <span class="slot-quota">({{ fmt(slotData.quota) }} {{ currencyUnit }})</span>
      </template>
    </template>

    <template #header-right>
      <span v-if="slotData.title" class="slot-title-tag">{{ slotData.title }}</span>
    </template>

    <template #action-copy>
      <button
        v-if="showCopyBtn"
        class="slot-action-btn slot-action-btn--copy copy-btn copy-btn-active copy-hint-anchor"
        :class="{ 'copy-btn-blocked': copyPending || scaledSlotHasOptimisticLoadingTask }"
        :disabled="copyPending"
        :title="scaledSlotCopyButtonTitle"
        :aria-disabled="copyPending || scaledSlotHasOptimisticLoadingTask ? 'true' : 'false'"
        @click.stop="scaledSlotHandleCopyClick"
        @dblclick.stop="scaledSlotHandleCopyRemaining"
        @contextmenu.prevent.stop="scaledSlotHandleCopyRemaining"
      >
        <span v-if="showCopyQuickAdaptHint" class="exclamation-icon">!</span>
        <SlotIconCopy />
      </button>
    </template>

    <template #action-lock>
      <button
        class="slot-action-btn slot-action-btn--lock lock-btn lock-hint-anchor"
        @click.stop="scaledSlotHandleLock"
      >
        <span v-if="showLockQuickAdaptHint" class="exclamation-icon">!</span>
        <SlotIconLock :locked="slotData.isLocked" />
        <div v-if="showUnlockHint" class="slot-unlock-hint-bubble">{{ $t('plan.plan_slot_scaled.text.unlock_position_first') }}</div>
      </button>
    </template>

    <template #action-add>
      <button
        v-if="!slotData.isLocked && !isPlanTerminal"
        class="slot-action-btn slot-action-btn--add add-btn"
        @click.stop="scaledSlotHandleAddTask"
        :title="$t('plan.plan_slot_scaled.tooltip.add_task')"
      >
        <SlotIconAdd />
      </button>
    </template>

    <!-- Manual Tasks Area (Scaled) -->
    <div v-if="sortedAllTasks.length > 0" class="manual-tasks-area">
      <template v-for="(task, i) in sortedAllTasks" :key="task._ui_key || task.task_id || i">
        <div class="manual-task-row">
          <div class="manual-task-content">
            <div
              v-if="task.isPlaceholder"
              class="empty-slot-hint"
              :class="{
                'editing-glow': scaledSlotIsEditingPlaceholder(task),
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
              :data-tray-debug="scaledSlotGetTrayDebugText(task)"
              @click="scaledSlotHandleBodyClick(task)"
            >
              <span>{{ getTrayPlaceholderDisplayText(task, manualPlaceholderText) }}</span>

              <button v-if="!isTrayFilledTask(task)" class="remove-placeholder-btn" @click.stop="scaledSlotHandleRemoveTask(task)">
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
              :force-cancelling-active="scaledPlanStoppingActive"
              @toggle-expand="toggleTaskExpand"
              @cancel-task="handleTaskCancel"
              @delete-entry="scaledSlotHandleRemoveTask"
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

.copy-btn-blocked {
  cursor: not-allowed;
  opacity: 0.58;
  filter: grayscale(0.25);
}
</style>
