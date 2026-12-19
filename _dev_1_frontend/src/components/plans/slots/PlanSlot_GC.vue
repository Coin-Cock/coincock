<script setup>
import { tGlobal } from '@/i18n'
import { usePlanSlotHighlight } from '@/composables/plan/usePlanSlotHighlight'
import PlanSlotDispatchButton from './PlanSlotDispatchButton.vue'
import { computed, ref, watch } from 'vue'
import TaskCard from '@/components/tasks/TaskCard.vue'
import TaskCardAction_TwapForceFillRemaining from '@/components/strategies/taskCardActions/TaskCardAction_TwapForceFillRemaining.vue'
import {
  TRAY_FIELD,
  TRAY_KIND,
  getTaskTrayDebugText,
  getTrayPlaceholderDisplayText,
  isTrayFilledTask,
} from '@/composables/plan/usePlanStore'
import { usePlanSubTaskPagePreferences } from '@/composables/user/usePlanSubTaskPagePreferences'
import PlanSlotBase, {
  SlotIconAdd,
  SlotIconLock,
  SlotIconRemove,
  SlotIconStatsToggle,
  isEditingPlaceholderByTrayIndex,
  useSlotExpandState,
  usePlanSlotTaskExpandState,
  useSlotCancelEmitter,
  useSlotEditingState,
  useUnlockHint,
} from '../base/Base_PlanSlot.vue'

const props = defineProps({
  slotData: { type: Object, required: true },
  currencyUnit: { type: String, default: 'U' },
  isLast: { type: Boolean, default: false },
  planId: { type: String, default: '' },
  activeContext: { type: Object, default: null },
  planType: { type: String, default: 'plan_both_gc' },
  isPlanTerminal: { type: Boolean, default: false },
  planStatus: { type: String, default: 'DRAFT' },
  isPlanStopping: { type: Boolean, default: false },
  isOptimisticPlan: { type: Boolean, default: false },
})

const isControlTargetHighlighted = usePlanSlotHighlight(() => props.planId, () => props.slotData.index)

const emit = defineEmits([
  'lock-toggle',
  'add-task',
  'configure-slot',
  'cancel-task',
  'remove-task',
  'remove-slot',
  'update-slot-title',
])

const { isExpanded, toggleExpand } = useSlotExpandState({
  storageKey: () => `slot_expand:${props.planId || props.planType}:slot:${props.slotData?.index}`,
})
const { expandedTaskIds, toggleTaskExpand } = usePlanSlotTaskExpandState(props)
const { showUnlockHint, triggerUnlockHint } = useUnlockHint()
const { handleTaskCancel } = useSlotCancelEmitter(emit, {
  isLocked: () => !!props.slotData?.isLocked,
  onLocked: triggerUnlockHint,
})
const { getTaskClasses } = useSlotEditingState(props)
const { resolvePlanSubTaskDefaultConfigPage } = usePlanSubTaskPagePreferences()

const GC_TRAY_START_INDEX = 1
const GC_TERMINAL_STATUSES = new Set(['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'])
const GC_PM_MARKET_TYPES = new Set(['PM', 'PREDICTION_MARKET'])
const GC_ALL_STRATEGY_TABS = [
  'ladder',
  'limit_in_exchange',
  'chase',
  'cond',
  'break_even',
  'twap',
  'trail',
  'btd',
  'wick',
  'strangle',
  'flip',
  'closeall',
  'signal',
  'twbp',
  'controlprocess',
  'alert',
  'manual_entry',
  'manual_exit',
]
const hasRequestedInitialPlaceholder = ref(false)
const isStatsPanelOpen = ref(true)
const gcSlotPlanStoppingActive = computed(() => props.isPlanStopping)

const gcSlotStatsPanelStorageKey = computed(() => {
  const slotIndex = props.slotData?.index
  const planKey = String(props.planId || props.planType || '').trim()
  if (!planKey || slotIndex === undefined || slotIndex === null) return ''
  return `gc_slot_stats_panel:${planKey}:slot:${slotIndex}`
})

const gcSlotReadStatsPanelOpen = (storageKey) => {
  if (!storageKey) return null
  try {
    const raw = localStorage.getItem(storageKey)
    if (raw === null) return null
    return raw === 'true'
  } catch {
    return null
  }
}

const gcSlotPersistStatsPanelOpen = (storageKey, value) => {
  if (!storageKey) return
  try {
    localStorage.setItem(storageKey, value ? 'true' : 'false')
  } catch {
    //
  }
}

const slotLabel = computed(() =>
  tGlobal('plan.plan_slot_scaled.text.position_param0', { p0: props.slotData.index }),
)
const manualPlaceholderText = computed(() =>
  tGlobal('plan.plan_slot_scaled.placeholder.click_create_new_subtask'),
)

watch(
  () => gcSlotStatsPanelStorageKey.value,
  (newKey, oldKey) => {
    if (newKey === oldKey) return
    const stored = gcSlotReadStatsPanelOpen(newKey)
    if (stored === null && oldKey && newKey) {
      gcSlotPersistStatsPanelOpen(newKey, isStatsPanelOpen.value)
      return
    }
    isStatsPanelOpen.value = stored ?? true
  },
  { immediate: true },
)

watch(
  isStatsPanelOpen,
  (open) => {
    gcSlotPersistStatsPanelOpen(gcSlotStatsPanelStorageKey.value, open)
  },
  { flush: 'post' },
)

const sortedAllTasks = computed(() => {
  const tasks = props.slotData.tasks || []
  if (tasks.length === 0) return []
  return [...tasks]
})

const gcSlotNormalizeText = (value) => String(value ?? '').trim()
const gcSlotNormalizeUpper = (value) => gcSlotNormalizeText(value).toUpperCase()

const gcSlotAsBool = (value) => {
  if (typeof value === 'boolean') return value
  if (typeof value === 'number') return value !== 0
  if (typeof value === 'string') {
    return ['1', 'true', 'yes', 'y', 'on'].includes(value.trim().toLowerCase())
  }
  return !!value
}

const gcSlotToPositiveNumber = (value) => {
  const parsed = Number.parseFloat(value)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
}

const GC_QUOTE_VALUE_UNITS = new Set([
  'U',
  'USD',
  'USDT',
  'USDC',
  'BUSD',
  'FDUSD',
  'QUOTE',
  'QUOTE_VALUE',
])

const GC_FILLED_QTY_FIELDS_BY_STRATEGY = {
  limit_in_exchange: ['filled_qty'],
  ladder: ['filled_qty'],
  pm_limit: ['filled_qty'],
  chase: ['filled_qty'],
  pm_chase: ['filled_qty'],
  cond: ['filled_qty'],
  break_even: ['filled_qty'],
  pm_break_even: ['filled_qty'],
  twap: ['filled_qty'],
  pm_twap: ['filled_qty'],
  twbp: ['filled_qty'],
  pm_twbp: ['filled_qty'],
  trail: ['filled_qty'],
  btd: ['filled_qty'],
  pm_trail: ['filled_qty'],
  pm_btd: ['filled_qty'],
  signal: ['filled_qty'],
  pm_signal: ['filled_qty'],
  manual_entry: ['filled_qty'],
  manual_exit: ['filled_qty'],
}

const gcSlotNormalizeUnit = (value) =>
  gcSlotNormalizeUpper(value)
    .replace(/\s+/g, '')
    .replace(/[_-]?AMOUNT$/, '')

const gcSlotIsQuoteValueUnit = (value) => {
  const unit = gcSlotNormalizeUnit(value)
  if (!unit) return false
  return GC_QUOTE_VALUE_UNITS.has(unit) || unit.includes('QUOTE') || unit.endsWith('VALUE')
}

const gcSlotGetTaskStrategyName = (task) =>
  gcSlotNormalizeText(task?.strategy_name || task?.params?.strategy_name).toLowerCase()

const gcSlotShouldIgnoreForStats = (task) =>
  ['alert', 'controlprocess'].includes(gcSlotGetTaskStrategyName(task))

const gcSlotIsTerminalTask = (task) =>
  !task?.isPlaceholder &&
  !gcSlotShouldIgnoreForStats(task) &&
  GC_TERMINAL_STATUSES.has(gcSlotNormalizeUpper(task?.status))

const gcSlotGetTaskTrayIndex = (task, fallbackIndex = 0) => {
  const parsed = Number.parseInt(
    task?.params?.[TRAY_FIELD.taskIndex] ?? task?.[TRAY_FIELD.taskIndex],
    10,
  )
  if (Number.isFinite(parsed)) return parsed
  return fallbackIndex + GC_TRAY_START_INDEX
}

const gcSlotIsPredictionMarket = (task) => {
  const params = task?.params || {}
  const marketType = gcSlotNormalizeUpper(
    params.marketType || params.market_type || task?.marketType || task?.market_type,
  )
  return (
    GC_PM_MARKET_TYPES.has(marketType) ||
    Boolean(
      params.selectedTokenId ||
        params.selected_token_id ||
        params.tokenId ||
        params.token_id ||
        task?.selectedTokenId ||
        task?.selected_token_id ||
        task?.tokenId ||
        task?.token_id,
    )
  )
}

const gcSlotResolveMarketType = (task) => {
  if (gcSlotIsPredictionMarket(task)) return 'PM'
  const params = task?.params || {}
  const marketType = gcSlotNormalizeUpper(
    params.marketType || params.market_type || task?.marketType || task?.market_type,
  )
  if (marketType === 'SPOT') return 'SPOT'
  if (GC_PM_MARKET_TYPES.has(marketType)) return 'PM'
  return 'FUTURES'
}

const gcSlotStripPmOutcomeSuffix = (value) =>
  gcSlotNormalizeText(value)
    .replace(/\s+\[[^[\]]+\]\s*$/, '')
    .trim()

const gcSlotResolvePmTokenId = (task) => {
  const params = task?.params || {}
  return gcSlotNormalizeText(
    params.selectedTokenId ||
      params.selected_token_id ||
      params.tokenId ||
      params.token_id ||
      task?.selectedTokenId ||
      task?.selected_token_id ||
      task?.tokenId ||
      task?.token_id,
  )
}

const gcSlotResolvePmMarketLabel = (task, tokenId) => {
  const params = task?.params || {}
  const label = gcSlotStripPmOutcomeSuffix(
    task?.market_label_short ||
      task?.short_market_label ||
      params.market_label_short ||
      params.short_market_label ||
      task?.market_label_display ||
      params.market_label_display ||
      task?.instrument_label ||
      task?.title ||
      params.title,
  )
  if (label) return label
  if (!tokenId) return '--'
  return tokenId.length > 14 ? `${tokenId.slice(0, 8)}...${tokenId.slice(-4)}` : tokenId
}

const gcSlotResolveCryptoPair = (task) => {
  const params = task?.params || {}
  const rawSymbol = gcSlotNormalizeUpper(params.symbol || task?.symbol)
  let symbolBase = ''
  let symbolQuote = ''

  if (rawSymbol.includes('/')) {
    const parts = rawSymbol.split('/')
    symbolBase = gcSlotNormalizeUpper(parts[0])
    symbolQuote = gcSlotNormalizeUpper(parts[1])
  } else if (rawSymbol.includes('-')) {
    const parts = rawSymbol.split('-')
    symbolBase = gcSlotNormalizeUpper(parts[0])
    symbolQuote = gcSlotNormalizeUpper(parts[1])
  } else {
    symbolBase = rawSymbol
  }

  const base = gcSlotNormalizeUpper(
    params.base ||
      params.baseAsset ||
      params.base_asset ||
      params.coin ||
      task?.base ||
      task?.baseAsset ||
      symbolBase,
  )
  const quote = gcSlotNormalizeUpper(
    params.quoteCurrency ||
      params.quote_currency ||
      params.quote ||
      params.quoteAsset ||
      params.quote_asset ||
      task?.quoteCurrency ||
      task?.quote_currency ||
      symbolQuote,
  )

  if (!base || !quote) return null
  return { base, quote }
}

const gcSlotResolveMarketIdentity = (task) => {
  const marketType = gcSlotResolveMarketType(task)
  if (marketType === 'PM') {
    const tokenId = gcSlotResolvePmTokenId(task)
    if (!tokenId) return null
    return {
      marketType,
      identityKey: `PM:${tokenId}`,
      label: gcSlotResolvePmMarketLabel(task, tokenId),
    }
  }

  const pair = gcSlotResolveCryptoPair(task)
  if (!pair) return null
  const separator = marketType === 'SPOT' ? '/' : '-'
  return {
    marketType,
    identityKey: `${marketType}:${pair.base}/${pair.quote}`,
    label: `${pair.base}${separator}${pair.quote}`,
  }
}

const gcSlotGetOrderMode = (task) => {
  const stats = task?.realtime_stats || {}
  const params = task?.params || {}
  return gcSlotNormalizeUpper(
    stats.orderMode ||
      stats.order_mode ||
      params.orderMode ||
      params.order_mode ||
      params.fillMode ||
      params.fill_mode,
  )
}

const gcSlotGetFilledUnit = (task) => {
  const stats = task?.realtime_stats || {}
  const params = task?.params || {}
  return gcSlotNormalizeUnit(
    stats.unit ||
      stats.filled_unit ||
      stats.quantity_unit ||
      params.unit ||
      params.amountType ||
      params.amount_type ||
      task?.unit,
  )
}

const gcSlotCanUseRealFilledAsQty = (task) => {
  const orderMode = gcSlotGetOrderMode(task)
  if (orderMode === 'BY_QUOTE') return false
  if (orderMode === 'BY_BASE') return true

  const unit = gcSlotGetFilledUnit(task)
  if (!unit) return false
  if (gcSlotIsQuoteValueUnit(unit)) return false

  const pair = gcSlotResolveCryptoPair(task)
  if (pair?.quote && unit === pair.quote) return false
  if (pair?.base && unit === pair.base) return true
  return true
}

const gcSlotPickPositiveNumber = (source, fields) => {
  if (!source || typeof source !== 'object') return null
  for (const field of fields) {
    const parsed = gcSlotToPositiveNumber(source[field])
    if (parsed !== null) return parsed
  }
  return null
}

const gcSlotExtractStrangleFilledQty = (task) => {
  const stats = task?.realtime_stats || {}
  const filledSide = gcSlotNormalizeUpper(stats.actual_filled_side || stats.first_filled_side)
  if (filledSide === 'LONG') {
    return gcSlotPickPositiveNumber(stats, ['long_filled_qty', 'filled_qty'])
  }
  if (filledSide === 'SHORT') {
    return gcSlotPickPositiveNumber(stats, ['short_filled_qty', 'filled_qty'])
  }
  return gcSlotPickPositiveNumber(stats, ['filled_qty', 'long_filled_qty', 'short_filled_qty'])
}

const gcSlotExtractStrangleFilledPrice = (task) => {
  const stats = task?.realtime_stats || {}
  const filledSide = gcSlotNormalizeUpper(stats.actual_filled_side || stats.first_filled_side)
  if (filledSide === 'LONG') {
    return gcSlotPickPositiveNumber(stats, ['long_filled_price', 'filled_price'])
  }
  if (filledSide === 'SHORT') {
    return gcSlotPickPositiveNumber(stats, ['short_filled_price', 'filled_price'])
  }
  return gcSlotPickPositiveNumber(stats, ['filled_price', 'long_filled_price', 'short_filled_price'])
}

const gcSlotExtractWickFilledQty = (task) => {
  const stats = task?.realtime_stats || {}
  const wickStep = gcSlotResolveWickSinglePhase1(task, gcSlotResolveMarketType(task))
  if (wickStep?.stepKey === 'S1') {
    return gcSlotPickPositiveNumber(stats, ['s1_filled_qty', 'filled_qty'])
  }
  if (wickStep?.stepKey === 'S2') {
    return gcSlotPickPositiveNumber(stats, ['s2_filled_qty', 'filled_qty'])
  }
  return gcSlotPickPositiveNumber(stats, ['filled_qty', 'close_filled_qty'])
}

const gcSlotExtractWickFilledPrice = (task) => {
  const stats = task?.realtime_stats || {}
  const wickStep = gcSlotResolveWickSinglePhase1(task, gcSlotResolveMarketType(task))
  if (wickStep?.stepKey === 'S1') {
    return gcSlotPickPositiveNumber(stats, ['s1_filled_price', 'filled_price'])
  }
  if (wickStep?.stepKey === 'S2') {
    return gcSlotPickPositiveNumber(stats, ['s2_filled_price', 'filled_price'])
  }
  return gcSlotPickPositiveNumber(stats, ['filled_price', 'close_avg_price'])
}

const gcSlotNormalizeDirection = (value, marketType) => {
  const direction = gcSlotNormalizeUpper(value)
  if (!direction) return ''
  if (marketType === 'SPOT' || marketType === 'PM') {
    if (direction === 'BUY' || direction === 'SELL') return direction
    return ''
  }
  if (['OPEN_LONG', 'OPEN_SHORT', 'CLOSE_LONG', 'CLOSE_SHORT'].includes(direction)) {
    return direction
  }
  return ''
}

const gcSlotResolveStrangleDirection = (task) => {
  const params = task?.params || {}
  if (!gcSlotAsBool(params.strangleOCO)) return ''
  const stats = task?.realtime_stats || {}
  const longStatus = gcSlotNormalizeUpper(stats.long_status)
  const shortStatus = gcSlotNormalizeUpper(stats.short_status)
  const filledSide = gcSlotNormalizeUpper(stats.actual_filled_side || stats.first_filled_side)
  if (filledSide === 'LONG' && (longStatus !== 'FILLED' && longStatus !== 'PARTIAL')) return ''
  if (filledSide === 'SHORT' && (shortStatus !== 'FILLED' && shortStatus !== 'PARTIAL')) return ''
  if (filledSide === 'LONG' && shortStatus !== 'CANCELLED') return ''
  if (filledSide === 'SHORT' && longStatus !== 'CANCELLED') return ''
  const direct = gcSlotNormalizeDirection(
    stats.actual_filled_direction ||
      stats.filled_direction ||
      params.actual_filled_direction ||
      params.filled_direction,
    'FUTURES',
  )
  if (direct) return direct

  if (filledSide === 'LONG') return 'OPEN_LONG'
  if (filledSide === 'SHORT') return 'OPEN_SHORT'
  return ''
}

const gcSlotResolveWickSinglePhase1 = (task, marketType) => {
  const params = task?.params || {}
  const s1Enabled = gcSlotAsBool(params.s1_enable)
  const s1ReboundEnabled = gcSlotAsBool(params.s1_rb_enable)
  const s2Enabled = gcSlotAsBool(params.s2_enable)
  const s2ReboundEnabled = gcSlotAsBool(params.s2_rb_enable)
  const enabledCount = [s1Enabled, s1ReboundEnabled, s2Enabled, s2ReboundEnabled].filter(Boolean).length
  if (enabledCount !== 1) return null
  if (s1ReboundEnabled || s2ReboundEnabled) return null
  if (!s1Enabled && !s2Enabled) return null

  const scenario = gcSlotNormalizeUpper(params.scenario) === 'PUMP' ? 'PUMP' : 'DIP'
  const stepKey = s1Enabled ? 'S1' : 'S2'
  if (marketType === 'SPOT' || marketType === 'PM') {
    return { stepKey, direction: scenario === 'PUMP' ? 'SELL' : 'BUY' }
  }
  if (stepKey === 'S1') {
    return { stepKey, direction: scenario === 'PUMP' ? 'CLOSE_LONG' : 'CLOSE_SHORT' }
  }
  return { stepKey, direction: scenario === 'PUMP' ? 'OPEN_SHORT' : 'OPEN_LONG' }
}

const gcSlotResolveTaskDirection = (task, marketType) => {
  const strategyName = gcSlotGetTaskStrategyName(task)
  if (strategyName === 'flip') return ''
  if (strategyName === 'strangle') return gcSlotResolveStrangleDirection(task)
  if (strategyName === 'wick' || strategyName === 'pm_wick') {
    return gcSlotResolveWickSinglePhase1(task, marketType)?.direction || ''
  }

  const params = task?.params || {}
  const stats = task?.realtime_stats || {}
  const direct = gcSlotNormalizeDirection(
    stats.actual_filled_direction ||
      stats.filled_direction ||
      params.actual_filled_direction ||
      params.filled_direction ||
      params.direction,
    marketType,
  )
  if (direct) return direct

  const side = gcSlotNormalizeUpper(params.side || params.futuresSide || task?.side)
  if (marketType === 'SPOT' || marketType === 'PM') {
    if (side === 'BUY' || side === 'SELL') return side
    return ''
  }

  const action = gcSlotNormalizeUpper(params.action || params.futuresAction || task?.action)
  if (action === 'OPEN') {
    if (side === 'BUY') return 'OPEN_LONG'
    if (side === 'SELL') return 'OPEN_SHORT'
  }
  if (action === 'CLOSE') {
    if (side === 'SELL') return 'CLOSE_LONG'
    if (side === 'BUY') return 'CLOSE_SHORT'
  }

  const closeSide = gcSlotNormalizeUpper(params.closeSide || params.close_side)
  if (closeSide === 'LONG') return 'CLOSE_LONG'
  if (closeSide === 'SHORT') return 'CLOSE_SHORT'
  return ''
}

const gcSlotExtractFilledQty = (task) => {
  const stats = task?.realtime_stats || {}
  const strategyName = gcSlotGetTaskStrategyName(task)
  if (strategyName === 'wick' || strategyName === 'pm_wick') {
    return gcSlotExtractWickFilledQty(task)
  }
  if (strategyName === 'strangle') {
    return gcSlotExtractStrangleFilledQty(task)
  }

  const strategyFields = GC_FILLED_QTY_FIELDS_BY_STRATEGY[strategyName]
  if (strategyFields) {
    return (
      gcSlotPickPositiveNumber(stats, strategyFields) ??
      gcSlotPickPositiveNumber(task?.params, strategyFields) ??
      gcSlotPickPositiveNumber(task, strategyFields)
    )
  }

  // real_filled 在 TWAP/TWBP 的 BY_QUOTE 中是成交额，只有单位明确为币数时才兜底读取。
  if (gcSlotCanUseRealFilledAsQty(task)) {
    return gcSlotToPositiveNumber(stats.real_filled)
  }
  return null
}

const gcSlotExtractFilledPrice = (task, filledQty = null) => {
  const stats = task?.realtime_stats || {}
  const strategyName = gcSlotGetTaskStrategyName(task)
  if (strategyName === 'wick' || strategyName === 'pm_wick') {
    return gcSlotExtractWickFilledPrice(task)
  }
  if (strategyName === 'strangle') {
    return gcSlotExtractStrangleFilledPrice(task)
  }

  const candidates = [
    stats.real_filled_price,
    stats.avg_fill_price,
    stats.filled_price,
    stats.avg_price,
    stats.last_filled_price,
    task?.avg_price,
    task?.filled_avg_price,
  ]
  for (const raw of candidates) {
    const parsed = gcSlotToPositiveNumber(raw)
    if (parsed !== null) return parsed
  }

  const qty = filledQty ?? gcSlotExtractFilledQty(task)
  if (!(qty > 0)) return null
  const valueCandidates = [stats.real_filled_value, stats.filled_value, stats.last_filled_value]
  for (const raw of valueCandidates) {
    const filledValue = gcSlotToPositiveNumber(raw)
    if (filledValue !== null) return filledValue / qty
  }
  return null
}

const gcSlotFormatSignificant = (value, digits) => {
  const num = Number.parseFloat(value)
  if (!Number.isFinite(num)) return '--'
  const text = num.toPrecision(digits)
  return text
    .replace(/(\.\d*?[1-9])0+(e|$)/i, '$1$2')
    .replace(/\.0+(e|$)/i, '$1')
    .replace(/\.$/, '')
}

const gcSlotStatsPanelData = computed(() => {
  const terminalTasks = sortedAllTasks.value
    .map((task, index) => ({ task, index }))
    .filter(({ task }) => gcSlotIsTerminalTask(task))
  if (terminalTasks.length <= 0) return { canShow: false }

  let commonMarket = null
  let commonDirection = ''
  const weightedRows = []
  const missingRows = []

  for (const { task, index } of terminalTasks) {
    if (gcSlotGetTaskStrategyName(task) === 'flip') return { canShow: false }

    const market = gcSlotResolveMarketIdentity(task)
    if (!market) return { canShow: false }
    const direction = gcSlotResolveTaskDirection(task, market.marketType)
    if (!direction) return { canShow: false }

    if (!commonMarket) {
      commonMarket = market
      commonDirection = direction
    } else if (
      commonMarket.marketType !== market.marketType ||
      commonMarket.identityKey !== market.identityKey ||
      commonDirection !== direction
    ) {
      return { canShow: false }
    }

    const qty = gcSlotExtractFilledQty(task)
    const price = gcSlotExtractFilledPrice(task, qty)
    const missingFields = []
    if (!(price > 0)) missingFields.push(tGlobal('plan.plan_slot_gc.text.avg_price'))
    if (!(qty > 0)) missingFields.push(tGlobal('plan.plan_slot_gc.text.qty'))

    if (missingFields.length > 0) {
      missingRows.push({
        trayIndex: gcSlotGetTaskTrayIndex(task, index),
        missingText: missingFields.join(', '),
      })
      continue
    }

    weightedRows.push({ qty, price })
  }

  if (missingRows.length > 0) {
    return { canShow: true, market: commonMarket, direction: commonDirection, missingRows }
  }

  const totalQty = weightedRows.reduce((sum, row) => sum + row.qty, 0)
  if (!(totalQty > 0)) return { canShow: false }
  const totalValue = weightedRows.reduce((sum, row) => sum + row.qty * row.price, 0)

  return {
    canShow: true,
    market: commonMarket,
    direction: commonDirection,
    missingRows: [],
    avgPrice: totalValue / totalQty,
    totalQty,
  }
})

const gcSlotStatsPanelCanShow = computed(() => gcSlotStatsPanelData.value.canShow)
const gcSlotStatsPanelMarketLabel = computed(() => gcSlotStatsPanelData.value.market?.label || '--')
const gcSlotStatsAvgText = computed(() =>
  gcSlotFormatSignificant(gcSlotStatsPanelData.value.avgPrice, 6),
)
const gcSlotStatsQtyText = computed(() =>
  gcSlotFormatSignificant(gcSlotStatsPanelData.value.totalQty, 10),
)

const gcSlotGetTrayDebugText = (task) => getTaskTrayDebugText(task)

const gcSlotIsEditingPlaceholder = (task) => {
  return isEditingPlaceholderByTrayIndex({
    activeContext: props.activeContext,
    planId: props.planId,
    slotIndex: props.slotData.index,
    task,
    trayTaskIndexField: TRAY_FIELD.taskIndex,
    trayKindField: TRAY_FIELD.kind,
    expectedTrayKind: TRAY_KIND.GC,
  })
}

const gcSlotResolveTrayIndex = (taskIndex, taskData = null) => {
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

  const currentMaxTrayIndex = (props.slotData.tasks || []).reduce((maxVal, task) => {
    const parsed = Number.parseInt(
      task?.params?.[TRAY_FIELD.taskIndex] ?? task?.[TRAY_FIELD.taskIndex],
      10,
    )
    if (!Number.isFinite(parsed)) return maxVal
    return Math.max(maxVal, parsed)
  }, GC_TRAY_START_INDEX - 1)

  return currentMaxTrayIndex + 1
}

const gcSlotBuildSlotMeta = (taskIndex, taskData = null) => {
  const trayIndex = gcSlotResolveTrayIndex(taskIndex, taskData)
  const taskStrategyName = String(taskData?.strategy_name || '')
    .trim()
    .toLowerCase()
  const preferredStrategy = GC_ALL_STRATEGY_TABS.includes(taskStrategyName)
    ? taskStrategyName
    : resolvePlanSubTaskDefaultConfigPage({
        planScopeKey: props.planType,
        trayKind: TRAY_KIND.GC,
        allowedStrategies: GC_ALL_STRATEGY_TABS,
        fallbackStrategy: 'manual_entry',
      })
  const configTitle = tGlobal('plan.plan_slot_cpm.tooltip.configure_task_param0', {
    p0: props.slotData.title || `#${props.slotData.index}`,
  })

  return {
    _configTitle: configTitle,
    _headerMeta: {
      mode: 'NONE',
      rows: [],
    },
    _preferredStrategy: preferredStrategy,
    _allowControlProcess: true,
    _allowManualEntry: true,
    _allowManualExit: true,
    _trayMeta: {
      [TRAY_FIELD.slotIndex]: props.slotData.index,
      [TRAY_FIELD.taskIndex]: trayIndex,
      [TRAY_FIELD.kind]: TRAY_KIND.GC,
    },
    [TRAY_FIELD.slotIndex]: props.slotData.index,
    [TRAY_FIELD.taskIndex]: trayIndex,
    [TRAY_FIELD.kind]: TRAY_KIND.GC,
  }
}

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
      trayKind: TRAY_KIND.GC,
      placeholderStrategy: 'placeholder',
      minTaskIndex: GC_TRAY_START_INDEX,
      bootstrapCount: 1,
    })
  },
  { immediate: true },
)

const gcSlotHandleAddTask = () => {
  if (props.isPlanTerminal) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }
  emit('add-task', {
    slotIndex: props.slotData.index,
    trayKind: TRAY_KIND.GC,
    placeholderStrategy: 'placeholder',
    minTaskIndex: GC_TRAY_START_INDEX,
    bootstrapCount: 1,
  })
}

const gcSlotHandleBodyClick = (task) => {
  if (props.isPlanTerminal) return
  if (props.isOptimisticPlan) return
  if (isTrayFilledTask(task)) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }

  const realIndex = props.slotData.tasks.findIndex((t) => t.task_id === task.task_id)
  const taskIndex = realIndex === -1 ? undefined : realIndex
  if (!task.isPlaceholder) return

  emit('configure-slot', {
    slotIndex: props.slotData.index,
    taskIndex,
    taskData: task,
    slotMeta: gcSlotBuildSlotMeta(taskIndex, task),
  })
}

const gcSlotHandleRemoveTask = (task) => {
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

const gcSlotHandleLock = () => emit('lock-toggle', props.slotData.index)

const gcSlotHandleRemoveSlot = () => {
  if (props.isPlanTerminal) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }
  if (!props.isLast || !isSlotEmpty.value) return
  emit('remove-slot', { slotIndex: props.slotData.index })
}

const isSlotEmpty = computed(() => {
  if (!props.slotData.tasks || props.slotData.tasks.length === 0) return true
  return props.slotData.tasks.every((task) => task.isPlaceholder)
})
</script>

<template>
  <PlanSlotBase
    :class="{ 'linked-highlight-gold': isControlTargetHighlighted }"
    :isLocked="slotData.isLocked"
    :isExpanded="isExpanded"
    :isPlanTerminal="isPlanTerminal"
    :statsPanelVisible="gcSlotStatsPanelCanShow && isStatsPanelOpen"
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
    </template>

    <template #action-stats-toggle>
      <button
        v-if="gcSlotStatsPanelCanShow"
        class="slot-action-btn stats-toggle-btn"
        :class="{ active: isStatsPanelOpen }"
        @click.stop="isStatsPanelOpen = !isStatsPanelOpen"
        :title="$t('plan.plan_slot_gc.tooltip.view_ended_task_stats')"
      >
        <SlotIconStatsToggle />
      </button>
    </template>

    <template #action-lock>
      <button class="slot-action-btn slot-action-btn--lock lock-btn" @click.stop="gcSlotHandleLock">
        <SlotIconLock :locked="slotData.isLocked" />
        <div v-if="showUnlockHint" class="slot-unlock-hint-bubble">{{ $t('plan.plan_slot_cpm.text.unlock_position_first') }}</div>
      </button>
    </template>

    <template #action-add>
      <button
        v-if="!slotData.isLocked && !isPlanTerminal"
        class="slot-action-btn slot-action-btn--add add-btn"
        @click.stop="gcSlotHandleAddTask"
        :title="$t('plan.plan_slot_scaled.tooltip.add_task')"
      >
        <SlotIconAdd />
      </button>
    </template>

    <template #action-remove-slot>
      <button
        v-if="isSlotEmpty && isLast"
        class="slot-action-btn slot-action-btn--remove remove-slot-btn"
        @click.stop="gcSlotHandleRemoveSlot"
      >
        <SlotIconRemove />
      </button>
    </template>

    <template #stats-panel>
      <div v-if="gcSlotStatsPanelData.missingRows?.length" class="gc-slot-stat-missing-list">
        <div
          v-for="row in gcSlotStatsPanelData.missingRows"
          :key="row.trayIndex"
          class="gc-slot-stat-missing-row"
        >
          {{
            $t('plan.plan_slot_gc.text.task_missing_params_param0_param1', {
              p0: row.trayIndex,
              p1: row.missingText,
            })
          }}
        </div>
      </div>
      <div v-else class="stat-grid-row">
        <div class="stat-item">
          <span class="stat-label">{{
            $t('plan.plan_slot_gc.text.ended_task_avg_price_param0', {
              p0: gcSlotStatsPanelMarketLabel,
            })
          }}</span>
          <span class="stat-value">{{ gcSlotStatsAvgText }}</span>
        </div>
        <div class="stat-item">
          <span class="stat-label">{{
            $t('plan.plan_slot_gc.text.ended_task_qty_param0', {
              p0: gcSlotStatsPanelMarketLabel,
            })
          }}</span>
          <span class="stat-value">{{ gcSlotStatsQtyText }}</span>
        </div>
      </div>
    </template>

    <div v-if="sortedAllTasks.length > 0" class="manual-tasks-area">
      <template v-for="(task, i) in sortedAllTasks" :key="task._ui_key || task.task_id || i">
        <div class="manual-task-row">
          <div class="manual-task-content">
            <div
              v-if="task.isPlaceholder"
              class="empty-slot-hint"
              :class="{
                'editing-glow': gcSlotIsEditingPlaceholder(task),
                'disabled-placeholder': isOptimisticPlan || isTrayFilledTask(task),
              }"
              :title="isTrayFilledTask(task) ? getTrayPlaceholderDisplayText(task, manualPlaceholderText) : ''"
              :style="isTrayFilledTask(task) ? 'pointer-events: none;' : ''"
              :data-tray-debug="gcSlotGetTrayDebugText(task)"
              @click="gcSlotHandleBodyClick(task)"
            >
              <span>{{ getTrayPlaceholderDisplayText(task, manualPlaceholderText) }}</span>

              <button v-if="!isTrayFilledTask(task)" class="remove-placeholder-btn" @click.stop="gcSlotHandleRemoveTask(task)">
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
              :force-cancelling-active="gcSlotPlanStoppingActive"
              @toggle-expand="toggleTaskExpand"
              @cancel-task="handleTaskCancel"
              @delete-entry="gcSlotHandleRemoveTask"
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

.gc-slot-stat-missing-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.gc-slot-stat-missing-row {
  color: var(--text-secondary);
  font-family: var(--font-code-example);
  font-size: 11px;
  line-height: 1.45;
}
</style>
