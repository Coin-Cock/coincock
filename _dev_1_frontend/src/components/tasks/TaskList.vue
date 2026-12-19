<!-- src/TaskList.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, onMounted, onUnmounted, computed, watch } from 'vue'
import api from '@/services/api/client'
import TaskList_ItemEntry from './TaskList_Parts/TaskList_ItemEntry.vue'
import AppContextMenu from '@/components/shared/AppContextMenu.vue'
import TradingCardFilterBar from '@/components/shared/TradingCardFilterBar.vue'
import { formatStrategyName } from '@/components/tasks/taskDisplayFormatters'
import { getProcessStatusLabel } from '@/utils/processStatusLabel'
import { useBaseData } from '@/composables/app/useBaseData'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'
import { useAutoAliasPreferences } from '@/composables/user/useAutoAliasPreferences'
import { TRADING_CARD_FILTER_EXCLUSION_RULE_INTERSECTION } from '@/composables/user/useTradingCardFilterExclusionRulePreference'
import { useTradingCardFilterTagTypePreferences } from '@/composables/user/useTradingCardFilterTagTypePreferences'
import { useTaskCardAutoCollapseSettings } from '@/composables/user/useTaskCardAutoCollapseSettings'
import { useTradingCardSpacingPreferences } from '@/composables/user/useTradingCardSpacingPreferences'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import {
  TRADING_CARD_VIEW_MODE_LIST,
  TRADING_CARD_VIEW_MODE_TILE,
  getTradingCardThumbnailTypography,
  normalizeTradingCardTileColumns,
} from '@/composables/user/useTradingCardLayoutSettings'
import { ALERT_TASK_HIGHLIGHT_EVENT } from '@/utils/alertTaskHighlight'
import { useTaskListItemDecorators } from '@/components/tasks/composables/useTaskListItemDecorators'
import { collectTaskCardLinkedAlertIds } from '@/components/strategies/shared/taskCardLinkedAlertIds'
import { getTaskDisplayStrategyName } from '@/components/strategies/taskStrategyDisplayType'
import { getTaskSemanticFilterTags } from '@/components/strategies/taskSemanticFilterTags'
import { buildTaskCopyPayload } from '@/components/tasks/taskCopyPayload'
import { getTradingCardSemanticFilterTagMeta } from '@/components/shared/tradingCardSemanticFilterTags'

const props = defineProps({
  tasks: { type: Object, default: () => ({}) },
  contentReady: { type: Boolean, required: true },
  cardFilterExclusionRule: {
    type: String,
    default: TRADING_CARD_FILTER_EXCLUSION_RULE_INTERSECTION,
  },
  enableTaskCardFilterHoverHighlight: { type: Boolean, default: true },
  cardLayoutMode: { type: String, default: TRADING_CARD_VIEW_MODE_LIST },
  tileColumns: { type: [Number, String], default: 3 },
})

const emit = defineEmits(['copy-task', 'refresh'])

const { globalSoundEffects, actionConfirmConfig } = useBaseData()
const { markTaskCancelling, clearTaskCancelling } = useCancellingStatus()
const { markOptimisticTaskPendingCancel } = useGlobalTasks()
const { isTaskAutoAliasEnabled } = useAutoAliasPreferences()
const { isTradingCardFilterTagTypeEnabled } = useTradingCardFilterTagTypePreferences('task')
const {
  taskCardAutoCollapseOnCreateEnabled,
  taskCardAutoCollapseOnFinishEnabled,
  resolvedTaskCardAutoCollapseAfterCreateSeconds,
  resolvedTaskCardAutoCollapseAfterFinishSeconds,
} = useTaskCardAutoCollapseSettings()
const { resolvedTaskCardVisualGap } = useTradingCardSpacingPreferences()

// 移除本地 tasks ref
const expandedTasks = ref(new Set())
const autoExpandMap = ref({})
const TASK_CARD_EXPAND_STATE_STORAGE_KEY = 'task_card_expand_state'

const taskListReadExpandState = () => {
  try {
    const raw = localStorage.getItem(TASK_CARD_EXPAND_STATE_STORAGE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

const taskListExpandState = ref(taskListReadExpandState())
const taskListIsTileView = computed(() => props.cardLayoutMode === TRADING_CARD_VIEW_MODE_TILE)
const taskListTileColumns = computed(() => normalizeTradingCardTileColumns(props.tileColumns))
const taskListIsFiveTileColumns = computed(() => taskListTileColumns.value === 5)
const taskListThumbnailTypography = computed(() =>
  getTradingCardThumbnailTypography(taskListTileColumns.value),
)
const taskListStyleVars = computed(() => ({
  '--task-card-list-gap': `${resolvedTaskCardVisualGap.value}px`,
  '--trading-card-tile-columns': taskListTileColumns.value,
  '--trading-card-thumbnail-info-font-size': taskListThumbnailTypography.value.fontSize,
  '--trading-card-thumbnail-subtext-font-size': taskListThumbnailTypography.value.subtextFontSize,
  '--trading-card-thumbnail-info-padding': taskListThumbnailTypography.value.padding,
  '--trading-card-thumbnail-row-gap': taskListThumbnailTypography.value.rowGap,
  '--trading-card-thumbnail-info-line-height': taskListThumbnailTypography.value.lineHeight,
  '--trading-card-thumbnail-icon-size': taskListThumbnailTypography.value.iconSize,
}))

const taskListPersistExpandState = (nextState) => {
  taskListExpandState.value = nextState
  try {
    localStorage.setItem(TASK_CARD_EXPAND_STATE_STORAGE_KEY, JSON.stringify(nextState))
  } catch {
    //
  }
}

const taskListNormalizeTaskId = (value) => String(value ?? '').trim()
const taskListNormalizeIdList = (value) =>
  Array.isArray(value) ? value.map((item) => taskListNormalizeTaskId(item)).filter(Boolean) : []
const TASK_LIST_EMPTY_TASKS = Object.freeze({})
const tasksRef = computed(() => props.tasks || {})
const {
  isTaskHidden: taskListIsTaskHiddenByDecorator,
  isTaskStacked: taskListIsTaskStacked,
  getTaskStackLayerCount: taskListGetTaskStackLayerCount,
  toggleTaskStackedState,
  cleanupTaskDecoratorState,
} = useTaskListItemDecorators({
  tasksRef,
  expandedTasksRef: expandedTasks,
  autoExpandMapRef: autoExpandMap,
})

const taskListIsIndependentExpandableTask = (task) =>
  !!task &&
  !task.parent_id &&
  !!taskListNormalizeTaskId(task.task_id) &&
  !taskListIsTaskHiddenByDecorator(task)

const taskListIsOptimisticTask = (task) =>
  Boolean(
    task &&
      typeof task === 'object' &&
      (task.is_optimistic || task._is_frontend_optimistic_task || task._is_optimistic_slot_task),
  )

const taskListGetStoredExpandState = (taskId) => {
  const normalizedTaskId = taskListNormalizeTaskId(taskId)
  if (!normalizedTaskId) return null
  if (!Object.prototype.hasOwnProperty.call(taskListExpandState.value, normalizedTaskId))
    return null
  return !!taskListExpandState.value[normalizedTaskId]
}

const taskListSetStoredExpandState = (taskId, expanded) => {
  const normalizedTaskId = taskListNormalizeTaskId(taskId)
  if (!normalizedTaskId) return
  taskListPersistExpandState({
    ...taskListExpandState.value,
    [normalizedTaskId]: !!expanded,
  })
}

const taskListRemoveStoredExpandState = (taskId) => {
  const normalizedTaskId = taskListNormalizeTaskId(taskId)
  if (!normalizedTaskId) return
  if (!Object.prototype.hasOwnProperty.call(taskListExpandState.value, normalizedTaskId)) return
  const nextState = { ...taskListExpandState.value }
  delete nextState[normalizedTaskId]
  taskListPersistExpandState(nextState)
}

const TASK_ONLY_VISIBLE_FILTER_TAG_STORAGE_KEY = 'task_only_visible_filter_tag'
const TASK_ALIAS_STORAGE_KEY = 'task_aliases'
const savedExcluded = localStorage.getItem('task_excluded_tags')
const initialExcluded = savedExcluded ? JSON.parse(savedExcluded) : []
const excludedTags = ref(new Set(initialExcluded))
const hoveredFilterKeys = ref(new Set())
const taskListReadOnlyVisibleFilterTagKey = () => {
  try {
    return String(localStorage.getItem(TASK_ONLY_VISIBLE_FILTER_TAG_STORAGE_KEY) || '').trim()
  } catch {
    return ''
  }
}
const taskOnlyVisibleFilterTagKey = ref(taskListReadOnlyVisibleFilterTagKey())
const taskListPersistOnlyVisibleFilterTagKey = (value) => {
  try {
    const normalizedValue = String(value || '').trim()
    if (!normalizedValue) {
      localStorage.removeItem(TASK_ONLY_VISIBLE_FILTER_TAG_STORAGE_KEY)
      return
    }
    localStorage.setItem(TASK_ONLY_VISIBLE_FILTER_TAG_STORAGE_KEY, normalizedValue)
  } catch {
    //
  }
}
const taskListSetOnlyVisibleFilterTagKey = (value) => {
  taskOnlyVisibleFilterTagKey.value = String(value || '').trim()
  taskListPersistOnlyVisibleFilterTagKey(taskOnlyVisibleFilterTagKey.value)
}
const taskListPersistExcludedTags = (value) => {
  localStorage.setItem('task_excluded_tags', JSON.stringify([...value]))
}
const taskListEnsureTagIncluded = (key) => {
  const normalizedKey = String(key || '').trim()
  if (!normalizedKey || !excludedTags.value.has(normalizedKey)) return
  const nextExcludedTags = new Set(excludedTags.value)
  nextExcludedTags.delete(normalizedKey)
  excludedTags.value = nextExcludedTags
  taskListPersistExcludedTags(nextExcludedTags)
}

// 【新增】置顶与别名存储
const savedPinned = localStorage.getItem('task_pinned_ids')
const pinnedIds = ref(savedPinned ? JSON.parse(savedPinned) : []) // 数组，存ID，越靠前越在上面

const aliasMap = ref(taskListReadAliasMap(TASK_ALIAS_STORAGE_KEY))
const removingTaskIds = ref(new Set())
const TASK_BATCH_DELETE_TERMINAL_STATUSES = new Set(['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'])
const taskFilterContextMenu = ref({
  visible: false,
  x: 0,
  y: 0,
  tagKey: '',
  tagLabel: '',
  tagType: '',
})
const taskFilterContextMenuCanDelete = computed(
  () =>
    taskFilterContextMenu.value.tagType === 'STATUS' &&
    TASK_BATCH_DELETE_TERMINAL_STATUSES.has(taskFilterContextMenu.value.tagKey) &&
    taskListGetBatchDeleteTargets(taskFilterContextMenu.value.tagKey).length > 0,
)
const taskFilterContextMenuItems = computed(() => {
  if (!taskFilterContextMenu.value.tagKey) return []

  const items = [
    {
      key: 'only-visible',
      labelKey: 'ui.app.text.filter_context_menu_only_show_current_tag',
      suffixLabel:
        taskOnlyVisibleFilterTagKey.value === taskFilterContextMenu.value.tagKey ? '√' : '',
    },
  ]

  if (taskFilterContextMenuCanDelete.value) {
    items.push({
      key: 'delete',
      labelKey: 'ui.app.text.filter_context_menu_delete_all_records_of_this_type',
      tone: 'danger',
    })
  }

  return items
})

// 监听保存
watch(
  pinnedIds,
  (newVal) => {
    localStorage.setItem('task_pinned_ids', JSON.stringify(newVal))
  },
  { deep: true },
)
watch(
  aliasMap,
  (newVal) => {
    taskListWriteAliasMap(TASK_ALIAS_STORAGE_KEY, newVal)
  },
  { deep: true },
)

// === 自动别名处理 state ===
const processedAutoAliasIds = new Set()

const normalizeText = (value) => String(value ?? '').trim()

const getTaskMarketType = (params) =>
  String(params?.marketType || params?.market_type || 'FUTURES')
    .trim()
    .toUpperCase()

const isSpotMarket = (params) => getTaskMarketType(params) === 'SPOT'

const getPairParts = (params) => {
  const rawSymbol = normalizeText(params?.symbol)
  let quote = normalizeText(params?.quote_currency).toUpperCase()
  if (!rawSymbol) return { base: '', quote }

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
  return { base, quote }
}

const getMarketSymbolDisplay = (params) => {
  const { base, quote } = getPairParts(params)
  if (!base) return ''
  if (!quote) return base
  return isSpotMarket(params) ? `${base}/${quote}` : `${base}-${quote}`
}

const getTaskActionText = (p, strategy) => {
  // 特殊策略：仅显示币种
  if (['strangle', 'wick', 'flip'].includes(strategy)) return ''

  const isBuy = p.side === 'BUY' || p.futuresSide === 'BUY'
  const isSell = p.side === 'SELL' || p.futuresSide === 'SELL'
  const isClose = p.action === 'CLOSE'

  if (isSpotMarket(p)) {
    if (isBuy) return tGlobal('ui.task_list.text.buy')
    if (isSell) return tGlobal('ui.task_list.text.sell')
    return ''
  }

  // Manual Entry 特殊处理
  if (strategy === 'manual_entry') {
    if (p.futuresSide === 'BUY') return tGlobal('ui.task_list.text.open_long')
    if (p.futuresSide === 'SELL') return tGlobal('ui.task_list.text.open_short')
  }

  // 默认为 OPEN
  if (isClose) {
    if (isBuy) return tGlobal('ui.task_list.text.empty')
    if (isSell) return tGlobal('ui.task_list.text.pinduo')
  } else {
    if (isBuy) return tGlobal('ui.task_list.text.open_long')
    if (isSell) return tGlobal('ui.task_list.text.open_short')
  }
  return ''
}

const TASK_FILTER_EXCHANGE_PREFIX = 'EXCHANGE:'
const TASK_EXCHANGE_LABEL_MAP = {
  binance: 'BINANCE',
  okx: 'OKX',
  bybit: 'BYBIT',
  bitget: 'BITGET',
  gate: 'GATE',
  hyperliquid: 'HYPERLIQUID',
}

const taskListNormalizeExchangeId = (value) => {
  const normalized = String(value || '')
    .trim()
    .toLowerCase()
  if (!normalized) return ''
  if (normalized === 'gateio') return 'gate'
  return Object.prototype.hasOwnProperty.call(TASK_EXCHANGE_LABEL_MAP, normalized) ? normalized : ''
}

const taskListGetExchangeId = (task) => taskListNormalizeExchangeId(task?.params?.exchange)

const taskListGetExchangeFilterKey = (task) => {
  const exchangeId = taskListGetExchangeId(task)
  return exchangeId ? `${TASK_FILTER_EXCHANGE_PREFIX}${exchangeId}` : ''
}

const taskListGetExchangeFilterLabel = (key) => {
  const exchangeId = String(key || '').startsWith(TASK_FILTER_EXCHANGE_PREFIX)
    ? String(key).slice(TASK_FILTER_EXCHANGE_PREFIX.length)
    : ''
  return TASK_EXCHANGE_LABEL_MAP[exchangeId] || exchangeId.toUpperCase()
}

const taskListGetFilterTagLabel = (key, type) => {
  const semanticMeta = getTradingCardSemanticFilterTagMeta(key)
  if (semanticMeta) return tGlobal(semanticMeta.labelKey)
  if (type === 'STRATEGY') return formatStrategyName(key)
  if (type === 'EXCHANGE') return taskListGetExchangeFilterLabel(key)
  return getProcessStatusLabel(key) || key
}

const taskListGetStrategyFilterKey = (task) => getTaskDisplayStrategyName(task)
const taskListNeedsAllTasksMap = (task) => {
  const strategyName = String(task?.strategy_name || '').trim()
  return ['alert', 'signal'].includes(strategyName)
}

const taskListBuildHoverFilterKeys = (task) => {
  const keys = new Set()
  const strategyName = taskListGetStrategyFilterKey(task)
  const status = String(task?.status || '').trim()
  if (strategyName) keys.add(strategyName)
  if (status) keys.add(status)
  const exchangeFilterKey = taskListGetExchangeFilterKey(task)
  if (exchangeFilterKey) keys.add(exchangeFilterKey)
  getTaskSemanticFilterTags(task).forEach((key) => keys.add(key))
  return keys
}

const taskListBuildAllowedFilterKeys = (
  task,
  {
    allowTaskStrategyFilterTags,
    allowStatusFilterTags,
    allowExchangeFilterTags,
    allowActionNatureFilterTags,
    allowActionDirectionFilterTags,
    allowMarketTypeFilterTags,
  },
) => {
  const keys = new Set()
  const strategyFilterKey = taskListGetStrategyFilterKey(task)
  if (allowTaskStrategyFilterTags && strategyFilterKey) keys.add(strategyFilterKey)
  const status = String(task?.status || '').trim()
  if (allowStatusFilterTags && status) keys.add(status)
  const exchangeFilterKey = taskListGetExchangeFilterKey(task)
  if (allowExchangeFilterTags && exchangeFilterKey) keys.add(exchangeFilterKey)
  getTaskSemanticFilterTags(task).forEach((key) => {
    const meta = getTradingCardSemanticFilterTagMeta(key)
    if (!meta) return
    if (meta.type === 'ACTION_NATURE' && allowActionNatureFilterTags) keys.add(key)
    if (meta.type === 'ACTION_DIRECTION' && allowActionDirectionFilterTags) keys.add(key)
    if (meta.type === 'MARKET_TYPE' && allowMarketTypeFilterTags) keys.add(key)
  })
  return keys
}

const taskListIsHiddenByExcludedFilterTags = (itemFilterKeys, activeExcludedTags) => {
  if (!activeExcludedTags.length) return false
  if (props.cardFilterExclusionRule === TRADING_CARD_FILTER_EXCLUSION_RULE_INTERSECTION) {
    return activeExcludedTags.every((key) => itemFilterKeys.has(key))
  }
  return activeExcludedTags.some((key) => itemFilterKeys.has(key))
}

const taskListHandleTaskMouseEnter = (task) => {
  hoveredTaskId.value = taskListNormalizeTaskId(task?.task_id)
  if (props.enableTaskCardFilterHoverHighlight) {
    hoveredFilterKeys.value = taskListBuildHoverFilterKeys(task)
  }
}

const taskListClearHoveredFilterKeys = () => {
  hoveredFilterKeys.value = new Set()
  hoveredTaskId.value = ''
}

const taskListMarkRemovingTask = (taskId) => {
  const normalizedTaskId = taskListNormalizeTaskId(taskId)
  if (!normalizedTaskId) return
  const nextSet = new Set(removingTaskIds.value)
  nextSet.add(normalizedTaskId)
  removingTaskIds.value = nextSet
}

const taskListUnmarkRemovingTask = (taskId) => {
  const normalizedTaskId = taskListNormalizeTaskId(taskId)
  if (!normalizedTaskId || !removingTaskIds.value.has(normalizedTaskId)) return
  const nextSet = new Set(removingTaskIds.value)
  nextSet.delete(normalizedTaskId)
  removingTaskIds.value = nextSet
}

const taskListCleanupLocalTaskState = (taskId) => {
  const normalizedTaskId = taskListNormalizeTaskId(taskId)
  if (!normalizedTaskId) return

  expandedTasks.value.delete(normalizedTaskId)
  taskListRemoveStoredExpandState(normalizedTaskId)
  cleanupTaskDecoratorState(normalizedTaskId)

  const pinnedIndex = pinnedIds.value.indexOf(normalizedTaskId)
  if (pinnedIndex !== -1) pinnedIds.value.splice(pinnedIndex, 1)

  if (Object.prototype.hasOwnProperty.call(aliasMap.value, normalizedTaskId)) {
    const nextAliasMap = { ...aliasMap.value }
    delete nextAliasMap[normalizedTaskId]
    aliasMap.value = nextAliasMap
  }

  knownTaskIds.delete(normalizedTaskId)
  manualToggleDisabledIds.delete(normalizedTaskId)
  delete previousTaskStatus.value[normalizedTaskId]

  if (Object.prototype.hasOwnProperty.call(autoExpandMap.value, normalizedTaskId)) {
    const nextAutoExpandMap = { ...autoExpandMap.value }
    delete nextAutoExpandMap[normalizedTaskId]
    autoExpandMap.value = nextAutoExpandMap
  }

  taskListClearHoveredFilterKeys()
}

const taskListGetBatchDeleteTargets = (statusKey) =>
  Object.values(props.tasks || {}).filter((task) => {
    if (!task) return false
    if (task.parent_id) return false
    if (String(task.strategy_name || '').startsWith('plan_')) return false
    if (taskListIsTaskHiddenByDecorator(task)) return false
    if (
      String(task.status || '')
        .trim()
        .toUpperCase() !== statusKey
    )
      return false
    return !removingTaskIds.value.has(task.task_id)
  })

const taskListCloseFilterContextMenu = () => {
  taskFilterContextMenu.value = {
    visible: false,
    x: 0,
    y: 0,
    tagKey: '',
    tagLabel: '',
    tagType: '',
  }
}

const taskListHandleGlobalPointerDown = (event) => {
  const target = event?.target
  if (target instanceof Element && target.closest('.app-context-menu')) return
  taskListCloseFilterContextMenu()
}

const taskListResolveContextMenuPosition = (event) => {
  const menuWidth = 188
  const menuHeight = 76
  const maxX = Math.max(8, window.innerWidth - menuWidth - 8)
  const maxY = Math.max(8, window.innerHeight - menuHeight - 8)
  return {
    x: Math.min(event.clientX, maxX),
    y: Math.min(event.clientY, maxY),
  }
}

const taskListHandleFilterTagContextMenu = (tag, event) => {
  const { x, y } = taskListResolveContextMenuPosition(event)
  taskFilterContextMenu.value = {
    visible: true,
    x,
    y,
    tagKey: tag.key,
    tagLabel: tag.label,
    tagType: tag.type,
  }
}

const taskListHandleFilterContextMenuSelect = async (item) => {
  if (!item) return

  if (item.key === 'only-visible') {
    const currentTagKey = String(taskFilterContextMenu.value.tagKey || '').trim()
    if (taskOnlyVisibleFilterTagKey.value !== currentTagKey) {
      taskListEnsureTagIncluded(currentTagKey)
    }
    taskListSetOnlyVisibleFilterTagKey(
      taskOnlyVisibleFilterTagKey.value === currentTagKey ? '' : currentTagKey,
    )
    taskListCloseFilterContextMenu()
    return
  }

  if (item.key === 'delete') {
    await taskListHandleBatchDeleteFromMenu()
  }
}

const runAutoAlias = () => {
  if (!isTaskAutoAliasEnabled.value) return
  if (!props.tasks) return

  let changes = null

  Object.values(props.tasks).forEach((t) => {
    // 仅处理独立任务 & 非取消状态
    if (!t.parent_id && t.status !== 'CANCELLED' && !taskListIsTaskHiddenByDecorator(t)) {
      if (taskListIsOptimisticTask(t)) return
      if (t.strategy_name === 'alert') return

      // 已经有别名、已被手动清空或本轮已处理，跳过
      if (
        Object.prototype.hasOwnProperty.call(aliasMap.value, t.task_id) ||
        processedAutoAliasIds.has(t.task_id)
      ) {
        processedAutoAliasIds.add(t.task_id)
        return
      }

      const p = t.params || {}
      if (!p.symbol) return

      const actionText = getTaskActionText(p, t.strategy_name)
      const symbolDisplay = getMarketSymbolDisplay(p)
      const autoAlias = actionText ? `${symbolDisplay} ${actionText}` : symbolDisplay

      if (!changes) changes = { ...aliasMap.value }
      changes[t.task_id] = autoAlias
      processedAutoAliasIds.add(t.task_id)
    }
  })

  if (changes) {
    aliasMap.value = changes
  }
}

// 监听 tasks 和 开关
watch(
  [() => props.tasks, isTaskAutoAliasEnabled],
  () => {
    runAutoAlias()
  },
  { deep: true, immediate: true },
)

// 记录上一次轮询时各任务的状态，用于检测状态突变
const previousTaskStatus = ref({})

// 终结状态集合
const TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL'])
const ACTIVE_TASK_STATUSES = new Set([
  'EX_WAITING',
  'RUNNING',
  'SETTLING',
  'PENDING',
  'WAITING',
  'PAUSED',
  'LOADING',
])

// 标签过滤计算
const filterTags = computed(() => {
  if (!props.tasks) return []
  const counts = {}
  const typeMap = {}
  const allowTaskStrategyFilterTags = isTradingCardFilterTagTypeEnabled('TASK_STRATEGY')
  const allowStatusFilterTags = isTradingCardFilterTagTypeEnabled('STATUS')
  const allowExchangeFilterTags = isTradingCardFilterTagTypeEnabled('EXCHANGE')
  const allowActionNatureFilterTags = isTradingCardFilterTagTypeEnabled('ACTION_NATURE')
  const allowActionDirectionFilterTags = isTradingCardFilterTagTypeEnabled('ACTION_DIRECTION')
  const allowMarketTypeFilterTags = isTradingCardFilterTagTypeEnabled('MARKET_TYPE')

  Object.values(props.tasks).forEach((t) => {
    if (t.parent_id) return
    if (t.strategy_name && t.strategy_name.startsWith('plan_')) return
    if (removingTaskIds.value.has(t.task_id)) return
    if (taskListIsTaskHiddenByDecorator(t)) return
    const strat = taskListGetStrategyFilterKey(t)
    if (strat && allowTaskStrategyFilterTags) {
      counts[strat] = (counts[strat] || 0) + 1
      typeMap[strat] = 'STRATEGY'
    }
    const stat = t.status
    if (stat && allowStatusFilterTags) {
      counts[stat] = (counts[stat] || 0) + 1
      typeMap[stat] = 'STATUS'
    }
    const exchangeFilterKey = taskListGetExchangeFilterKey(t)
    if (exchangeFilterKey && allowExchangeFilterTags) {
      counts[exchangeFilterKey] = (counts[exchangeFilterKey] || 0) + 1
      typeMap[exchangeFilterKey] = 'EXCHANGE'
    }
    getTaskSemanticFilterTags(t).forEach((key) => {
      const meta = getTradingCardSemanticFilterTagMeta(key)
      if (!meta) return
      if (meta.type === 'ACTION_NATURE' && !allowActionNatureFilterTags) return
      if (meta.type === 'ACTION_DIRECTION' && !allowActionDirectionFilterTags) return
      if (meta.type === 'MARKET_TYPE' && !allowMarketTypeFilterTags) return
      counts[key] = (counts[key] || 0) + 1
      typeMap[key] = meta.type
    })
  })

  return Object.entries(counts)
    .map(([key, count]) => ({
      key,
      label: taskListGetFilterTagLabel(key, typeMap[key]),
      type: typeMap[key],
      count,
      isActive: !excludedTags.value.has(key),
      isHoverLinked: props.enableTaskCardFilterHoverHighlight && hoveredFilterKeys.value.has(key),
    }))
    .sort((a, b) => b.count - a.count)
}) // END filterTags

const visibleFilterTags = computed(() => {
  const currentOnlyVisibleTagKey = String(taskOnlyVisibleFilterTagKey.value || '').trim()
  if (!currentOnlyVisibleTagKey) return filterTags.value
  const matchedTag = filterTags.value.find((tag) => tag.key === currentOnlyVisibleTagKey)
  return matchedTag ? [matchedTag] : filterTags.value
})
const taskListIsOnlyVisibleFilterActive = computed(() => {
  const currentOnlyVisibleTagKey = String(taskOnlyVisibleFilterTagKey.value || '').trim()
  return (
    !!currentOnlyVisibleTagKey &&
    filterTags.value.some((tag) => tag.key === currentOnlyVisibleTagKey)
  )
})

watch(
  () => props.enableTaskCardFilterHoverHighlight,
  (enabled) => {
    if (!enabled) hoveredFilterKeys.value = new Set()
  },
)

const toggleTag = (key) => {
  const nextExcludedTags = new Set(excludedTags.value)
  if (nextExcludedTags.has(key)) {
    nextExcludedTags.delete(key)
  } else {
    nextExcludedTags.add(key)
  }
  excludedTags.value = nextExcludedTags
  taskListPersistExcludedTags(nextExcludedTags)
}

// 【修改】排序逻辑：置顶 > 普通(运行 > 历史)
const sortedTasks = computed(() => {
  if (!props.tasks) return []
  const list = Object.values(props.tasks)
  const allowTaskStrategyFilterTags = isTradingCardFilterTagTypeEnabled('TASK_STRATEGY')
  const allowStatusFilterTags = isTradingCardFilterTagTypeEnabled('STATUS')
  const allowExchangeFilterTags = isTradingCardFilterTagTypeEnabled('EXCHANGE')
  const allowActionNatureFilterTags = isTradingCardFilterTagTypeEnabled('ACTION_NATURE')
  const allowActionDirectionFilterTags = isTradingCardFilterTagTypeEnabled('ACTION_DIRECTION')
  const allowMarketTypeFilterTags = isTradingCardFilterTagTypeEnabled('MARKET_TYPE')
  const currentOnlyVisibleTagKey = String(taskOnlyVisibleFilterTagKey.value || '').trim()
  const shouldEnforceOnlyVisibleTag =
    !!currentOnlyVisibleTagKey &&
    filterTags.value.some((tag) => tag.key === currentOnlyVisibleTagKey)
  const activeExcludedTagKeys = filterTags.value
    .filter((tag) => excludedTags.value.has(tag.key))
    .map((tag) => tag.key)
  const getTime = (t, field) => (t[field] ? new Date(t[field]).getTime() : 0)
  const getSubmitSeq = (t) => {
    const v = Number(t?._ui_submit_seq)
    return Number.isFinite(v) ? v : 0
  }

  // 1. 基础过滤
  const visibleList = list.filter((t) => {
    if (t.parent_id) return false
    if (t.strategy_name.startsWith('plan_')) return false
    if (taskListIsTaskHiddenByDecorator(t)) return false
    const itemFilterKeys = taskListBuildAllowedFilterKeys(t, {
      allowTaskStrategyFilterTags,
      allowStatusFilterTags,
      allowExchangeFilterTags,
      allowActionNatureFilterTags,
      allowActionDirectionFilterTags,
      allowMarketTypeFilterTags,
    })
    if (taskListIsHiddenByExcludedFilterTags(itemFilterKeys, activeExcludedTagKeys)) {
      return false
    }
    if (removingTaskIds.value.has(t.task_id)) return false
    if (shouldEnforceOnlyVisibleTag && !itemFilterKeys.has(currentOnlyVisibleTagKey)) {
      return false
    }
    return true
  })

  // 2. 分离置顶任务和普通任务
  const pinnedSet = new Set(pinnedIds.value)
  const pinnedTasks = []
  const normalTasks = []

  visibleList.forEach((t) => {
    if (pinnedSet.has(t.task_id)) {
      pinnedTasks.push(t)
    } else {
      normalTasks.push(t)
    }
  })

  // 3. 置顶任务排序：按 pinnedIds 数组的顺序（数组越前越靠上 -> 越晚置顶的在数组头部）
  pinnedTasks.sort((a, b) => {
    return pinnedIds.value.indexOf(a.task_id) - pinnedIds.value.indexOf(b.task_id)
  })

  // 4. 普通任务排序：原逻辑 (活跃 > 历史)
  const active = normalTasks
    .filter((t) => ACTIVE_TASK_STATUSES.has(t.status))
    .sort((a, b) => {
      const bSeq = getSubmitSeq(b)
      const aSeq = getSubmitSeq(a)
      if (bSeq !== aSeq) return bSeq - aSeq
      return (
        (getTime(b, 'start_time') || getTime(b, 'creation_time')) -
        (getTime(a, 'start_time') || getTime(a, 'creation_time'))
      )
    })

  const history = normalTasks
    .filter((t) => !ACTIVE_TASK_STATUSES.has(t.status))
    .sort(
      (a, b) =>
        (getTime(b, 'end_time') || getTime(b, 'creation_time')) -
        (getTime(a, 'end_time') || getTime(a, 'creation_time')),
    )

  return [...pinnedTasks, ...active, ...history]
})

const isTaskExpanded = (t) => expandedTasks.value.has(t.task_id)

const hoveredAlertTaskId = ref('')
const hoveredTaskId = ref('')
const hoveredTaskLinkedAlertIds = computed(() => {
  const hoveredTask = tasksRef.value?.[hoveredTaskId.value]
  return new Set(collectTaskCardLinkedAlertIds(hoveredTask))
})

const isLinkedAlertHighlighted = (alertId) => {
  const normalizedAlertId = String(alertId || '').trim()
  if (!normalizedAlertId) return false
  if (hoveredAlertTaskId.value && hoveredAlertTaskId.value === normalizedAlertId) return true
  if (hoveredTaskLinkedAlertIds.value.has(normalizedAlertId)) return true
  return false
}

const knownTaskIds = new Set()
const manualToggleDisabledIds = new Set()
const hasInitializedTaskSnapshot = ref(false)

const TASK_CARD_AUTO_COLLAPSE_PHASE_CREATE = 'create'
const TASK_CARD_AUTO_COLLAPSE_PHASE_FINISH = 'finish'

const taskListReadAutoCollapseSeconds = (phase) =>
  phase === TASK_CARD_AUTO_COLLAPSE_PHASE_FINISH
    ? resolvedTaskCardAutoCollapseAfterFinishSeconds.value
    : resolvedTaskCardAutoCollapseAfterCreateSeconds.value

const taskListIsAutoCollapseEnabled = (phase) =>
  phase === TASK_CARD_AUTO_COLLAPSE_PHASE_FINISH
    ? taskCardAutoCollapseOnFinishEnabled.value
    : taskCardAutoCollapseOnCreateEnabled.value

const taskListClearAutoCollapseByPhase = (phase) => {
  autoExpandMap.value = Object.fromEntries(
    Object.entries(autoExpandMap.value || {}).filter(([, entry]) => entry?.phase !== phase),
  )
}

const taskListRefreshAutoCollapseByPhase = (phase, seconds) => {
  if (!taskListIsAutoCollapseEnabled(phase)) return
  const expiresAt = Date.now() + seconds * 1000
  autoExpandMap.value = Object.fromEntries(
    Object.entries(autoExpandMap.value || {}).map(([taskId, entry]) => [
      taskId,
      entry?.phase === phase ? { ...entry, expiresAt } : entry,
    ]),
  )
}

watch(taskCardAutoCollapseOnCreateEnabled, (enabled) => {
  if (enabled) return
  taskListClearAutoCollapseByPhase(TASK_CARD_AUTO_COLLAPSE_PHASE_CREATE)
})

watch(taskCardAutoCollapseOnFinishEnabled, (enabled) => {
  if (enabled) return
  taskListClearAutoCollapseByPhase(TASK_CARD_AUTO_COLLAPSE_PHASE_FINISH)
})

watch(resolvedTaskCardAutoCollapseAfterCreateSeconds, (seconds) => {
  taskListRefreshAutoCollapseByPhase(TASK_CARD_AUTO_COLLAPSE_PHASE_CREATE, seconds)
})

watch(resolvedTaskCardAutoCollapseAfterFinishSeconds, (seconds) => {
  taskListRefreshAutoCollapseByPhase(TASK_CARD_AUTO_COLLAPSE_PHASE_FINISH, seconds)
})

const taskListScheduleAutoCollapse = (taskId, phase) => {
  const normalizedTaskId = taskListNormalizeTaskId(taskId)
  if (!normalizedTaskId || !taskListIsAutoCollapseEnabled(phase)) return
  autoExpandMap.value = {
    ...autoExpandMap.value,
    [normalizedTaskId]: {
      phase,
      expiresAt: Date.now() + taskListReadAutoCollapseSeconds(phase) * 1000,
    },
  }
}

const taskListTriggerAutoExpand = (task, phase) => {
  if (!taskListIsIndependentExpandableTask(task)) return
  const taskId = taskListNormalizeTaskId(task.task_id)
  if (!taskId) return
  if (manualToggleDisabledIds.has(taskId)) return
  if (expandedTasks.value.has(taskId)) return
  expandedTasks.value.add(taskId)
  taskListScheduleAutoCollapse(taskId, phase)
}

const taskListApplyStoredExpandState = (tasks) => {
  Object.values(tasks || {}).forEach((task) => {
    if (!taskListIsIndependentExpandableTask(task)) return
    const taskId = taskListNormalizeTaskId(task.task_id)
    const expanded = taskListGetStoredExpandState(taskId)
    if (expanded === null) return
    manualToggleDisabledIds.add(taskId)
    if (expanded) expandedTasks.value.add(taskId)
    else expandedTasks.value.delete(taskId)
  })
}

const taskListShouldPlayCompletionSound = (task) => {
  if (!task) return false

  const soundEffects = Array.isArray(globalSoundEffects.value) ? globalSoundEffects.value : []
  if (!soundEffects.length) return false

  const strategyName = String(task.strategy_name || '')
  const isPlanTask = strategyName.startsWith('plan_')
  const isSubTask = Boolean(task.parent_id)

  if (isPlanTask) return soundEffects.includes('PLAN')
  if (isSubTask) return soundEffects.includes('SUB_TASK')
  return soundEffects.includes('TASK')
}

// 监听 props.tasks 变化，执行副作用（声音、自动展开）
watch(
  () => props.tasks,
  (newTasks) => {
    if (!newTasks) return
    taskListApplyStoredExpandState(newTasks)

    // 首轮仅建立快照，避免页面初次加载时把历史任务都当作“新任务”自动展开
    if (!hasInitializedTaskSnapshot.value) {
      for (const [id, task] of Object.entries(newTasks)) {
        knownTaskIds.add(id)
        previousTaskStatus.value[id] = task.status
      }
      hasInitializedTaskSnapshot.value = true
      return
    }

    let shouldPlaySound = false

    for (const [id, task] of Object.entries(newTasks)) {
      const oldStatus = previousTaskStatus.value[id]
      const newStatus = task.status
      const becameTerminal =
        oldStatus && !TERMINAL_STATUSES.has(oldStatus) && TERMINAL_STATUSES.has(newStatus)

      if (becameTerminal && newStatus !== 'CANCELLED' && taskListShouldPlayCompletionSound(task)) {
        shouldPlaySound = true
      }

      if (becameTerminal) {
        taskListTriggerAutoExpand(task, TASK_CARD_AUTO_COLLAPSE_PHASE_FINISH)
      }

      previousTaskStatus.value[id] = newStatus
    }

    if (shouldPlaySound) {
      try {
        const audio = new Audio('/finish_alert.mp3')
        audio.volume = 0.6
        audio.play().catch((e) => console.error(tGlobal('ui.task_list.error.playback_failed'), e))
      } catch (e) {
        //
      }
    }

    // 新任务自动展开一次，并按创建后的设置决定是否自动折叠（仅独立任务卡）
    Object.values(newTasks).forEach((t) => {
      if (!knownTaskIds.has(t.task_id)) {
        taskListTriggerAutoExpand(t, TASK_CARD_AUTO_COLLAPSE_PHASE_CREATE)
        knownTaskIds.add(t.task_id)
      }
    })

    const nowTs = Date.now()
    for (const [tid, entry] of Object.entries(autoExpandMap.value)) {
      const task = newTasks[tid]
      if (!task || manualToggleDisabledIds.has(tid)) {
        delete autoExpandMap.value[tid]
        continue
      }
      if (nowTs > Number(entry?.expiresAt || 0)) {
        if (expandedTasks.value.has(tid)) expandedTasks.value.delete(tid)
        delete autoExpandMap.value[tid]
      }
    }

    // 清理已不存在任务的缓存状态
    for (const id of knownTaskIds) {
      if (!newTasks[id]) knownTaskIds.delete(id)
    }
    for (const id of manualToggleDisabledIds) {
      if (!newTasks[id]) manualToggleDisabledIds.delete(id)
    }
    for (const id of Object.keys(previousTaskStatus.value)) {
      if (!newTasks[id]) delete previousTaskStatus.value[id]
    }
    for (const id of expandedTasks.value) {
      if (!newTasks[id]) expandedTasks.value.delete(id)
    }
    for (const id of [...removingTaskIds.value]) {
      if (!newTasks[id]) taskListUnmarkRemovingTask(id)
    }
  },
  { deep: false, immediate: true },
)

const toggleExpand = (id) => {
  manualToggleDisabledIds.add(id)
  if (autoExpandMap.value[id]) delete autoExpandMap.value[id]
  if (expandedTasks.value.has(id)) expandedTasks.value.delete(id)
  else expandedTasks.value.add(id)
  if (taskListIsIndependentExpandableTask(props.tasks[id])) {
    taskListSetStoredExpandState(id, expandedTasks.value.has(id))
  }
}

const cancelTask = async (id, event) => {
  if (event) event.stopPropagation()
  const task = props.tasks[id]
  if (!task) return
  const shouldConfirmStop = actionConfirmConfig.value.tacticalStop

  if (shouldConfirmStop && task.strategy_name === 'alert' && task.status === 'RUNNING') {
    const linkedSignals = Object.values(props.tasks).filter(
      (t) =>
        t.strategy_name === 'signal' &&
        ['RUNNING', 'WAITING', 'PAUSED'].includes(t.status) &&
        t.params?.targetTaskId === id,
    )
    if (
      linkedSignals.length > 0 &&
      !confirm(
        tGlobal(
          'ui.task_list.dialog.warning_alarm_bound_param0_running_signal_orders_canceling_cause_them_stop_sure',
          { p0: linkedSignals.length },
        ),
      )
    )
      return
  }

  if (shouldConfirmStop && task.strategy_name !== 'alert') {
    const actionText = ['WAITING', 'PENDING', 'PAUSED'].includes(task.status)
      ? tGlobal('ui.task_list.status.cancel')
      : tGlobal('ui.task_list.status.stop')
    if (!confirm(tGlobal('ui.task_list.dialog.confirm_param0_task', { p0: actionText }))) return
  }

  try {
    if (taskListIsOptimisticTask(task)) {
      manualToggleDisabledIds.add(id)
      if (markOptimisticTaskPendingCancel(id)) return
    }

    // 手动停止后不应触发自动展开/自动折叠逻辑
    manualToggleDisabledIds.add(id)
    markTaskCancelling(id)
    await api.post(`/tasks/${id}/cancel`)
    if (autoExpandMap.value[id]) delete autoExpandMap.value[id]
    emit('refresh')
  } catch (e) {
    clearTaskCancelling(id)
    const msg =
      e.response?.data?.detail || e.message || tGlobal('ui.task_list.message.network_error')
    alert(tGlobal('ui.task_list.dialog.operation_failed_param0', { p0: msg }))
  }
}

const togglePause = async (t, event) => {
  if (event) event.stopPropagation()
  const isPaused = t.status === 'PAUSED'
  const action = isPaused ? 'resume' : 'pause'
  if (t.strategy_name === 'signal' && isPaused) {
    const target = props.tasks[t.params?.targetTaskId]
    if (target && target.status === 'PAUSED')
      return alert(
        tGlobal('ui.task_list.dialog.unable_resume_associated_alert_source_paused_state'),
      )
  }
  try {
    await api.post(`/tasks/${t.task_id}/${action}`)
    emit('refresh')
  } catch (e) {
    if (e.response && e.response.data)
      alert(
        tGlobal('ui.task_list.dialog.operation_failed_param0_2', { p0: e.response.data.detail }),
      )
  }
}

const copyTask = (t, event) => {
  if (event) event.stopPropagation()
  emit('copy-task', buildTaskCopyPayload(t))
}

const taskListDeleteTaskRecord = async (
  task,
  { skipConfirm = false, suppressRefresh = false, suppressErrorAlert = false } = {},
) => {
  const taskId = taskListNormalizeTaskId(task?.task_id)
  if (!taskId) return { ok: false, errorMessage: '' }
  if (removingTaskIds.value.has(taskId)) return { ok: true, errorMessage: '' }

  if (
    !skipConfirm &&
    actionConfirmConfig.value.tacticalDelete &&
    !confirm(tGlobal('ui.task_list.dialog.sure_delete_task_record'))
  ) {
    return { ok: false, cancelled: true, errorMessage: '' }
  }

  taskListMarkRemovingTask(taskId)

  try {
    await api.delete(`/tasks/${taskId}`)
  } catch (e) {
    if (e?.response?.status !== 404) {
      taskListUnmarkRemovingTask(taskId)
      const errorMessage =
        e.response?.data?.detail || e.message || tGlobal('ui.task_list.message.network_error')
      if (!suppressErrorAlert) {
        alert(tGlobal('ui.task_list.dialog.operation_failed_param0', { p0: errorMessage }))
      }
      return { ok: false, errorMessage }
    }
  }

  taskListCleanupLocalTaskState(taskId)
  if (!suppressRefresh) emit('refresh')
  return { ok: true, errorMessage: '' }
}

const handleDeleteTask = async (task, event) => {
  if (event) event.stopPropagation()
  await taskListDeleteTaskRecord(task)
}

const taskListHandleBatchDeleteFromMenu = async () => {
  const { tagKey: statusKey, tagLabel: statusLabel } = taskFilterContextMenu.value
  taskListCloseFilterContextMenu()
  if (!TASK_BATCH_DELETE_TERMINAL_STATUSES.has(statusKey)) return

  const targets = taskListGetBatchDeleteTargets(statusKey)
  if (targets.length <= 0) {
    alert(
      tGlobal('ui.task_list.dialog.no_status_task_records_to_delete_param0', { p0: statusLabel }),
    )
    return
  }

  if (
    !confirm(
      tGlobal('ui.task_list.dialog.confirm_delete_all_status_task_records_param0', {
        p0: statusLabel,
      }),
    )
  ) {
    return
  }

  const targetIds = targets.map((task) => taskListNormalizeTaskId(task.task_id)).filter(Boolean)
  targetIds.forEach((taskId) => taskListMarkRemovingTask(taskId))

  try {
    const response = await api.post('/tasks/history-records/delete-by-status', {
      status: statusKey,
      tag: '[SYS]',
    })
    const removedTaskIds = taskListNormalizeIdList(response.data?.removed_task_ids)
    const removedTaskIdSet = new Set(removedTaskIds)
    removedTaskIds.forEach((taskId) => taskListCleanupLocalTaskState(taskId))
    targetIds.forEach((taskId) => {
      if (!removedTaskIdSet.has(taskId)) taskListUnmarkRemovingTask(taskId)
    })
    emit('refresh')

    const pendingCount = Number(response.data?.pending_count || 0)
    if (pendingCount > 0) {
      alert(
        tGlobal(
          'ui.task_list.dialog.batch_delete_task_records_pending_history_process_param0_param1',
          {
            p0: Number(response.data?.removed_count || 0),
            p1: pendingCount,
          },
        ),
      )
    }
  } catch (e) {
    targetIds.forEach((taskId) => taskListUnmarkRemovingTask(taskId))
    const errorMessage =
      e.response?.data?.detail || e.message || tGlobal('ui.task_list.message.network_error')
    alert(
      tGlobal('ui.task_list.dialog.operation_failed_param0', {
        p0: errorMessage,
      }),
    )
  }
}

// 【新增】处理置顶切换
const handleTogglePin = (taskId) => {
  const idx = pinnedIds.value.indexOf(taskId)
  if (idx !== -1) {
    pinnedIds.value.splice(idx, 1) // 取消置顶
  } else {
    pinnedIds.value.unshift(taskId) // 加到最前面 (即显示的最上方)
  }
}

const handleRequestRefresh = () => {
  emit('refresh')
}

// 【新增】处理别名更新
function taskListReadAliasMap(storageKey) {
  try {
    const raw = localStorage.getItem(storageKey)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

function taskListWriteAliasMap(storageKey, value) {
  try {
    localStorage.setItem(storageKey, JSON.stringify(value || {}))
  } catch {
    //
  }
}

const handleUpdateAlias = async ({ taskId, alias }) => {
  const nextAlias = String(alias || '').trim()
  if (!nextAlias) {
    aliasMap.value = { ...aliasMap.value, [taskId]: '' }
  } else {
    aliasMap.value = { ...aliasMap.value, [taskId]: nextAlias }
  }
  try {
    await api.patch(`/tasks/${taskId}/alias`, { alias: nextAlias })
  } catch (e) {
    console.warn('[TaskList] save task alias failed:', e?.response?.data || e?.message)
  }
}

const taskListHasAliasOverride = (task) => {
  const taskId = String(task?.task_id || '').trim()
  return Boolean(taskId && Object.prototype.hasOwnProperty.call(aliasMap.value, taskId))
}

const taskListResolveTaskAlias = (task) => {
  if (taskListIsOptimisticTask(task)) return ''
  const taskId = String(task?.task_id || '').trim()
  if (taskId && Object.prototype.hasOwnProperty.call(aliasMap.value, taskId)) {
    return aliasMap.value[taskId]
  }
  return task?.params?.taskAlias || ''
}

watch(
  () => props.tasks,
  (tasks) => {
    if (!tasks || typeof tasks !== 'object') return
    const nextAliasMap = { ...aliasMap.value }
    Object.values(tasks).forEach((task) => {
      if (!task?.task_id) return
      if (taskListIsOptimisticTask(task)) return
      const taskId = String(task.task_id || '').trim()
      const resolvedAlias = String(
        task?.params?.taskAlias ||
          task?.params?.task_alias ||
          task?.taskAlias ||
          task?.task_alias ||
          '',
      ).trim()
      const hasAliasOverride = Object.prototype.hasOwnProperty.call(nextAliasMap, taskId)
      if (resolvedAlias) {
        if (!hasAliasOverride || nextAliasMap[taskId]) nextAliasMap[taskId] = resolvedAlias
      }
    })
    aliasMap.value = nextAliasMap
  },
  { deep: true, immediate: true },
)

const taskListHandleAlertTaskHighlight = (event) => {
  hoveredAlertTaskId.value = String(event?.detail?.taskId || '').trim()
}

onMounted(() => {
  window.addEventListener('pointerdown', taskListHandleGlobalPointerDown, true)
  window.addEventListener('resize', taskListCloseFilterContextMenu)
  window.addEventListener('scroll', taskListCloseFilterContextMenu, true)
  window.addEventListener(ALERT_TASK_HIGHLIGHT_EVENT, taskListHandleAlertTaskHighlight)
})
onUnmounted(() => {
  window.removeEventListener('pointerdown', taskListHandleGlobalPointerDown, true)
  window.removeEventListener('resize', taskListCloseFilterContextMenu)
  window.removeEventListener('scroll', taskListCloseFilterContextMenu, true)
  window.removeEventListener(ALERT_TASK_HIGHLIGHT_EVENT, taskListHandleAlertTaskHighlight)
})
</script>

<template>
  <template v-if="contentReady">
    <TradingCardFilterBar v-if="visibleFilterTags.length > 0">
      <div
        v-for="tag in visibleFilterTags"
        :key="tag.key"
        class="filter-tag"
        :class="{
          active: tag.isActive,
          inactive: !tag.isActive,
          'hover-linked': tag.isHoverLinked,
        }"
        @click="toggleTag(tag.key)"
        @contextmenu.prevent.stop="taskListHandleFilterTagContextMenu(tag, $event)"
      >
        {{ tag.label }} <span class="count">({{ tag.count }})</span>
      </div>
      <div class="filter-spacer" v-for="i in 8" :key="'spacer-' + i"></div>
      <div v-if="taskListIsOnlyVisibleFilterActive" class="filter-only-visible-hint">
        {{ $t('ui.app.text.filter_context_menu_only_show_current_tag_active_hint') }}
      </div>
    </TradingCardFilterBar>

    <AppContextMenu
      :visible="taskFilterContextMenu.visible"
      :x="taskFilterContextMenu.x"
      :y="taskFilterContextMenu.y"
      :items="taskFilterContextMenuItems"
      @select="taskListHandleFilterContextMenuSelect"
    />

    <TransitionGroup
      name="list"
      tag="div"
      class="list-container"
      :class="{
        'is-tile-view': taskListIsTileView,
        'is-tile-columns-5': taskListIsFiveTileColumns,
      }"
      :style="taskListStyleVars"
    >
      <TaskList_ItemEntry
        v-for="t in sortedTasks"
        :key="t._ui_key || t.task_id"
        :task="t"
        :all-tasks="taskListNeedsAllTasksMap(t) ? props.tasks : TASK_LIST_EMPTY_TASKS"
        :is-expanded="isTaskExpanded(t)"
        :is-thumbnail="taskListIsTileView && !isTaskExpanded(t)"
        :is-five-tile-columns="taskListIsFiveTileColumns"
        :is-linked-highlighted="isLinkedAlertHighlighted(t.task_id)"
        :is-pinned="pinnedIds.includes(t.task_id)"
        :task-alias="taskListResolveTaskAlias(t)"
        :task-alias-override-active="taskListHasAliasOverride(t)"
        :allow-delete="true"
        :is-stacked="taskListIsTaskStacked(t)"
        :stacked-child-count="taskListGetTaskStackLayerCount(t)"
        @mouseenter="taskListHandleTaskMouseEnter(t)"
        @mouseleave="taskListClearHoveredFilterKeys"
        @toggle-expand="toggleExpand"
        @cancel-task="cancelTask"
        @delete-entry="handleDeleteTask"
        @pause-task="togglePause"
        @toggle-stack="toggleTaskStackedState"
        @copy-task="copyTask"
        @toggle-pin="handleTogglePin"
        @update-alias="handleUpdateAlias"
        @request-refresh="handleRequestRefresh"
      />
    </TransitionGroup>
  </template>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>

<style scoped>
/* Alias Text Styling matching PlanCard exactly */
:deep(.alias-text) {
  font-weight: 600;
  color: var(--text-primary);
  font-size: 11px;
  margin-right: 0;
  letter-spacing: 0.5px;
  background: rgba(255, 255, 255, 0.05);
  padding: 1px 6px;
  border-radius: 4px;
  display: inline-flex;
  align-items: center;
  height: 20px;
}
</style>
