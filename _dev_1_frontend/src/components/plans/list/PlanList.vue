<!-- src/components/plans/bases/PlanList.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed, defineAsyncComponent, watch, onMounted, onUnmounted } from 'vue'
import api from '@/services/api/client'
import {
  formatCFswing01PlanAutoAlias,
  formatCFswing02PlanAutoAlias,
  formatGrid01PlanAutoAlias,
  formatGrid02PlanAutoAlias,
  formatHandoffPlanAutoAlias,
  formatScaledPlanAutoAlias,
} from '../cards/planAutoAliasFormatters'
import { buildPlanTreeCards, isPlanTreeCardItem } from '../cards/PlanCard_Tree.helpers'
import {
  buildPlanPmAutoAliasPrefixText,
  buildPlanPmAutoAliasSegments,
} from '../cards/planPmAutoAlias'
import AppContextMenu from '@/components/shared/AppContextMenu.vue'
import TradingCardFilterBar from '@/components/shared/TradingCardFilterBar.vue'
import { getProcessStatusLabel } from '@/utils/processStatusLabel'
import { PLAN_ID_MIGRATED_EVENT, usePlanStore } from '@/composables/plan/usePlanStore'
import { useAutoAliasPreferences } from '@/composables/user/useAutoAliasPreferences'
import { usePlanTreeCardPreferences } from '@/composables/user/usePlanTreeCardPreferences'
import { TRADING_CARD_FILTER_EXCLUSION_RULE_INTERSECTION } from '@/composables/user/useTradingCardFilterExclusionRulePreference'
import { useTradingCardFilterTagTypePreferences } from '@/composables/user/useTradingCardFilterTagTypePreferences'
import { useTradingCardSpacingPreferences } from '@/composables/user/useTradingCardSpacingPreferences'
import {
  TRADING_CARD_VIEW_MODE_LIST,
  TRADING_CARD_VIEW_MODE_TILE,
  getTradingCardThumbnailTypography,
  normalizeTradingCardTileColumns,
} from '@/composables/user/useTradingCardLayoutSettings'
import { buildPlanThumbnailRows } from './planThumbnailRows'
import { getPlanSemanticFilterTags } from '../cards/planSemanticFilterTags'
import { PLAN_CARD_HIGHLIGHT_EVENT } from '@/utils/planCardHighlight'
import { TASK_CARD_HIGHLIGHT_EVENT } from '@/utils/taskCardHighlight'
import { getTradingCardSemanticFilterTagMeta } from '@/components/shared/tradingCardSemanticFilterTags'

// ============================================================
// Props & Emits
// ============================================================
const props = defineProps({
  localPlans: { type: Array, default: () => [] },
  activeContext: { type: Object, default: null },
  globalTasks: { type: Object, default: () => ({}) },
  contentReady: { type: Boolean, required: true },
  availableAccounts: { type: Array, default: () => [] },
  cardFilterExclusionRule: {
    type: String,
    default: TRADING_CARD_FILTER_EXCLUSION_RULE_INTERSECTION,
  },
  enablePlanCardFilterHoverHighlight: { type: Boolean, default: true },
  cardLayoutMode: { type: String, default: TRADING_CARD_VIEW_MODE_LIST },
  tileColumns: { type: [Number, String], default: 3 },
})
const emit = defineEmits([
  'slot-action',
  'open-settings',
  'cancel-plan',
  'cancel-task',
  'start-plan',
  'copy-plan',
  'start-tree',
  'refresh',
])
const { removePlan, applyRemotePlanSnapshot } = usePlanStore()
const { isPlanAutoAliasEnabled } = useAutoAliasPreferences()
const { autoBuildRelayTreeCardsEnabled } = usePlanTreeCardPreferences()
const { isTradingCardFilterTagTypeEnabled } = useTradingCardFilterTagTypePreferences('plan')
const { resolvedPlanCardVisualGap } = useTradingCardSpacingPreferences()
const PLAN_CARD_EXPAND_BUCKET_KEY = 'trade_plan_card_expand_state'
const PLAN_BATCH_DELETE_TERMINAL_STATUSES = new Set(['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'])
const PLAN_ALIAS_STORAGE_KEY = 'plan_aliases'
const PLAN_AUTO_ALIAS_STORAGE_KEY = 'plan_auto_aliases'
const PLAN_MANUAL_ALIAS_STORAGE_KEY = 'plan_manual_aliases'
const TASK_ALIAS_STORAGE_KEY = 'task_aliases'
const planListNormalizePlanId = (value) => String(value ?? '').trim()
const planListNormalizeIdList = (value) =>
  Array.isArray(value) ? value.map((item) => planListNormalizePlanId(item)).filter(Boolean) : []

const planCardComponentLoaders = {
  cpm: () => import('../cards/PlanCard_CPM.vue'),
  handoff: () => import('../cards/PlanCard_Handoff.vue'),
  scaled: () => import('../cards/PlanCard_Scaled.vue'),
  gc: () => import('../cards/PlanCard_GC.vue'),
  cfSwing01: () => import('../cards/PlanCard_CFswing01.vue'),
  cfSwing02: () => import('../cards/PlanCard_CFswing02.vue'),
  grid01: () => import('../cards/PlanCard_Grid01.vue'),
  grid02: () => import('../cards/PlanCard_Grid02.vue'),
  tree: () => import('../cards/PlanCard_Tree.vue'),
}

const PlanCardCPM = defineAsyncComponent(planCardComponentLoaders.cpm)
const PlanCardHandoff = defineAsyncComponent(planCardComponentLoaders.handoff)
const PlanCardScaled = defineAsyncComponent(planCardComponentLoaders.scaled)
const PlanCardGC = defineAsyncComponent(planCardComponentLoaders.gc)
const PlanCardCFswing01 = defineAsyncComponent(planCardComponentLoaders.cfSwing01)
const PlanCardCFswing02 = defineAsyncComponent(planCardComponentLoaders.cfSwing02)
const PlanCardGrid01 = defineAsyncComponent(planCardComponentLoaders.grid01)
const PlanCardGrid02 = defineAsyncComponent(planCardComponentLoaders.grid02)
const PlanCardTree = defineAsyncComponent(planCardComponentLoaders.tree)
const planListCardComponentsReady = ref(false)

const planListIsTileView = computed(() => props.cardLayoutMode === TRADING_CARD_VIEW_MODE_TILE)
const planListTileColumns = computed(() => normalizeTradingCardTileColumns(props.tileColumns))
const planListIsFiveTileColumns = computed(() => planListTileColumns.value === 5)
const planListThumbnailTypography = computed(() =>
  getTradingCardThumbnailTypography(planListTileColumns.value),
)
const planListStyleVars = computed(() => ({
  '--plan-card-gap': `${resolvedPlanCardVisualGap.value}px`,
  '--trading-card-tile-columns': planListTileColumns.value,
  '--trading-card-thumbnail-info-font-size': planListThumbnailTypography.value.fontSize,
  '--trading-card-thumbnail-subtext-font-size': planListThumbnailTypography.value.subtextFontSize,
  '--trading-card-thumbnail-info-padding': planListThumbnailTypography.value.padding,
  '--trading-card-thumbnail-row-gap': planListThumbnailTypography.value.rowGap,
  '--trading-card-thumbnail-info-line-height': planListThumbnailTypography.value.lineHeight,
  '--trading-card-thumbnail-icon-size': planListThumbnailTypography.value.iconSize,
}))
const planListContentReady = computed(() => props.contentReady && planListCardComponentsReady.value)

const preloadPlanListCardComponents = async () => {
  try {
    await Promise.all(Object.values(planCardComponentLoaders).map((loader) => loader()))
  } finally {
    planListCardComponentsReady.value = true
  }
}

function planListReadAliasMap(storageKey) {
  try {
    const raw = localStorage.getItem(storageKey)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}
function planListWriteAliasMap(storageKey, value) {
  try {
    localStorage.setItem(storageKey, JSON.stringify(value || {}))
  } catch {
    //
  }
}

// ============================================================
// 计划卡类型分发
// ============================================================
const getPlanCardComponent = (plan) => {
  if (plan.type === 'plan_both_CPM') return PlanCardCPM
  if (plan.type === 'plan_both_Scaled') return PlanCardScaled
  if (plan.type === 'plan_both_CFswing01') return PlanCardCFswing01
  if (plan.type === 'plan_both_CFswing02') return PlanCardCFswing02
  if (plan.type === 'plan_both_handoff') return PlanCardHandoff
  if (plan.type === 'plan_both_gc') return PlanCardGC
  if (plan.type === 'plan_both_grid01') return PlanCardGrid01
  if (plan.type === 'plan_both_grid02') return PlanCardGrid02
  const unknownType = plan?.type || 'UNKNOWN'
  throw new Error(
    tGlobal('plan.plan_list.error.planlist_unrecognized_plan_type_param0', { p0: unknownType }),
  )
}

// ============================================================
// 置顶 / 别名 / 筛选器状态
// ============================================================

// 计划 (Plan) 的置顶
const savedPlanPinned = localStorage.getItem('plan_pinned_ids')
// [修复] 变量名错误: savedPinned -> savedPlanPinned
const pinnedPlanIds = ref(savedPlanPinned ? JSON.parse(savedPlanPinned) : [])

// 计划别名
const planAliasMap = ref(planListReadAliasMap(PLAN_ALIAS_STORAGE_KEY))
const planAutoAliasMap = ref(planListReadAliasMap(PLAN_AUTO_ALIAS_STORAGE_KEY))
const planManualAliasMap = ref(planListReadAliasMap(PLAN_MANUAL_ALIAS_STORAGE_KEY))

// 任务别名：脉络卡 CTRL 圆形小枝 tooltip 使用
const taskAliasMap = ref(planListReadAliasMap(TASK_ALIAS_STORAGE_KEY))

// 筛选器
const PLAN_ONLY_VISIBLE_FILTER_TAG_STORAGE_KEY = 'plan_only_visible_filter_tag'
const savedExcluded = localStorage.getItem('plan_excluded_tags')
const excludedTags = ref(new Set(savedExcluded ? JSON.parse(savedExcluded) : []))
const hoveredFilterKeys = ref(new Set())
const hoveredFilterSource = ref('')
const hoveredPlanCardId = ref('')
const hoveredPlanCardTone = ref('')
const hoveredPlanCardRelayRoles = ref([])
const hoveredTaskCardId = ref('')
const hoveredTaskCardTone = ref('')
const planListReadOnlyVisibleFilterTagKey = () => {
  try {
    return String(localStorage.getItem(PLAN_ONLY_VISIBLE_FILTER_TAG_STORAGE_KEY) || '').trim()
  } catch {
    return ''
  }
}
const planOnlyVisibleFilterTagKey = ref(planListReadOnlyVisibleFilterTagKey())
const planListPersistOnlyVisibleFilterTagKey = (value) => {
  try {
    const normalizedValue = String(value || '').trim()
    if (!normalizedValue) {
      localStorage.removeItem(PLAN_ONLY_VISIBLE_FILTER_TAG_STORAGE_KEY)
      return
    }
    localStorage.setItem(PLAN_ONLY_VISIBLE_FILTER_TAG_STORAGE_KEY, normalizedValue)
  } catch {
    //
  }
}
const planListSetOnlyVisibleFilterTagKey = (value) => {
  planOnlyVisibleFilterTagKey.value = String(value || '').trim()
  planListPersistOnlyVisibleFilterTagKey(planOnlyVisibleFilterTagKey.value)
}
const planListPersistExcludedTags = (value) => {
  localStorage.setItem('plan_excluded_tags', JSON.stringify([...value]))
}
const planListEnsureTagIncluded = (key) => {
  const normalizedKey = String(key || '').trim()
  if (!normalizedKey || !excludedTags.value.has(normalizedKey)) return
  const nextExcludedTags = new Set(excludedTags.value)
  nextExcludedTags.delete(normalizedKey)
  excludedTags.value = nextExcludedTags
  planListPersistExcludedTags(nextExcludedTags)
}
const deletingPlanIds = ref(new Set())
const planFilterContextMenu = ref({
  visible: false,
  x: 0,
  y: 0,
  tagKey: '',
  tagLabel: '',
  tagType: '',
})
const planFilterContextMenuCanDelete = computed(
  () =>
    planFilterContextMenu.value.tagType === 'STATUS' &&
    PLAN_BATCH_DELETE_TERMINAL_STATUSES.has(planFilterContextMenu.value.tagKey) &&
    planListGetBatchDeleteTargets(planFilterContextMenu.value.tagKey).length > 0,
)
const planFilterContextMenuItems = computed(() => {
  if (!planFilterContextMenu.value.tagKey) return []

  const items = [
    {
      key: 'only-visible',
      labelKey: 'ui.app.text.filter_context_menu_only_show_current_tag',
      suffixLabel:
        planOnlyVisibleFilterTagKey.value === planFilterContextMenu.value.tagKey ? '√' : '',
    },
  ]

  if (planFilterContextMenuCanDelete.value) {
    items.push({
      key: 'delete',
      labelKey: 'ui.app.text.filter_context_menu_delete_all_records_of_this_type',
      tone: 'danger',
    })
  }

  return items
})

// ============================================================
// 持久化监听
// ============================================================

watch(
  pinnedPlanIds,
  (newVal) => {
    localStorage.setItem('plan_pinned_ids', JSON.stringify(newVal))
  },
  { deep: true },
)

watch(
  planAliasMap,
  (newVal) => {
    planListWriteAliasMap(PLAN_ALIAS_STORAGE_KEY, newVal)
  },
  { deep: true },
)

watch(
  planAutoAliasMap,
  (newVal) => {
    planListWriteAliasMap(PLAN_AUTO_ALIAS_STORAGE_KEY, newVal)
  },
  { deep: true },
)

watch(
  planManualAliasMap,
  (newVal) => {
    planListWriteAliasMap(PLAN_MANUAL_ALIAS_STORAGE_KEY, newVal)
  },
  { deep: true },
)

watch(
  taskAliasMap,
  (newVal) => {
    planListWriteAliasMap(TASK_ALIAS_STORAGE_KEY, newVal)
  },
  { deep: true },
)

watch(
  excludedTags,
  (newVal) => {
    localStorage.setItem('plan_excluded_tags', JSON.stringify([...newVal]))
  },
  { deep: true },
)

// ============================================================
// 自动别名处理
// ============================================================
const processedAutoAliasIds = new Set()
const planAutoAliasFormatters = {
  plan_both_CFswing01: formatCFswing01PlanAutoAlias,
  plan_both_CFswing02: formatCFswing02PlanAutoAlias,
  plan_both_grid01: formatGrid01PlanAutoAlias,
  plan_both_grid02: formatGrid02PlanAutoAlias,
  plan_both_handoff: formatHandoffPlanAutoAlias,
  plan_both_Scaled: formatScaledPlanAutoAlias,
}

const planListBuildAutoAliasText = (plan) => {
  const formatter = planAutoAliasFormatters[plan?.type]
  return typeof formatter === 'function' ? String(formatter(plan) || '').trim() : ''
}

const planListBuildPmAutoAliasPrefixOptions = (plan) =>
  plan?.type === 'plan_both_grid02'
    ? { fallback: tGlobal('ui.app.text.settings_preferences_prediction_market_title') }
    : plan?.type === 'plan_both_handoff'
      ? { fallback: plan?.params?.selectedTokenId || plan?.params?.selected_token_id || '' }
      : {}

const planListBuildLegacyPmAutoAliasText = (plan, nextAliasText = '') => {
  const params = plan?.params || {}
  const nextAlias = String(nextAliasText || '').trim()
  if (!nextAlias) return ''

  const nextPmPrefix = buildPlanPmAutoAliasPrefixText(
    params,
    planListBuildPmAutoAliasPrefixOptions(plan),
  )
  if (!nextPmPrefix || !nextAlias.startsWith(nextPmPrefix)) return ''

  const legacyPrefix =
    plan?.type === 'plan_both_grid02'
      ? tGlobal('ui.app.text.settings_preferences_prediction_market_title')
      : tGlobal('ui.app.text.sidebar_prediction_markets')
  return `${legacyPrefix}${nextAlias.slice(nextPmPrefix.length)}`.trim()
}

const planListHasRemotePlanAlias = (plan) =>
  Boolean(String(plan?.params?.planAlias || plan?.planAlias || '').trim())

const planListIsAutoAliasActive = (plan) => {
  if (plan?._is_optimistic_plan) return false
  const planId = String(plan?.plan_id || '').trim()
  if (!planId) return false
  if (planManualAliasMap.value[planId]) return false
  const alias = String(planAliasMap.value[planId] || '').trim()
  if (!alias) return false
  return String(planAutoAliasMap.value[planId] || '').trim() === alias
}

const planListBuildPlanAliasSegments = (plan) => {
  if (!planListIsAutoAliasActive(plan)) return []
  const alias = String(planAliasMap.value[plan.plan_id] || '')
  return buildPlanPmAutoAliasSegments(
    alias,
    plan?.params || {},
    planListBuildPmAutoAliasPrefixOptions(plan),
  )
}

watch(
  [() => props.localPlans, isPlanAutoAliasEnabled],
  ([plans, enabled]) => {
    if (!enabled) return
    if (!plans) return

    let changes = null

    const tryApplyPlanAutoAlias = (plan, formatter) => {
      // 如果当前已有别名(无论是否在本次会话处理过)，则标记已处理并跳过
      const planId = String(plan?.plan_id || '').trim()
      if (!planId) return
      if (planManualAliasMap.value[planId]) {
        processedAutoAliasIds.add(planId)
        return
      }
      const currentAlias = String(planAliasMap.value[planId] || '').trim()
      const aliasText = planListBuildAutoAliasText(plan)
      if (!aliasText) return

      if (currentAlias || (changes && changes[planId])) {
        const recordedAutoAlias = String(planAutoAliasMap.value[planId] || '').trim()
        const legacyAutoAlias = planListBuildLegacyPmAutoAliasText(plan, aliasText)
        if (
          currentAlias &&
          !planListHasRemotePlanAlias(plan) &&
          (currentAlias === recordedAutoAlias ||
            (!recordedAutoAlias && currentAlias === legacyAutoAlias))
        ) {
          if (!changes) changes = { ...planAliasMap.value }
          changes[planId] = aliasText
          planAutoAliasMap.value = { ...planAutoAliasMap.value, [planId]: aliasText }
          const nextManualAliasMap = { ...planManualAliasMap.value }
          delete nextManualAliasMap[planId]
          planManualAliasMap.value = nextManualAliasMap
        }
        processedAutoAliasIds.add(planId)
        return
      }

      // 如果本次会话已经处理过该ID(意味着用户可能删除了别名)，则不再自动添加
      if (processedAutoAliasIds.has(planId)) return

      if (!changes) changes = { ...planAliasMap.value }
      changes[planId] = aliasText
      planAutoAliasMap.value = { ...planAutoAliasMap.value, [planId]: aliasText }
      const nextManualAliasMap = { ...planManualAliasMap.value }
      delete nextManualAliasMap[planId]
      planManualAliasMap.value = nextManualAliasMap
      processedAutoAliasIds.add(planId)
    }

    plans.forEach((plan) => {
      if (!plan?.plan_id) return
      if (plan._is_optimistic_plan) return
      const formatter = planAutoAliasFormatters[plan.type]
      if (!formatter) return
      tryApplyPlanAutoAlias(plan, formatter)
    })

    if (changes) {
      planAliasMap.value = changes
    }
  },
  { deep: true, immediate: true },
)

watch(
  () => props.localPlans.map((plan) => String(plan?.plan_id || '').trim()),
  (planIds) => {
    const currentIds = new Set(planIds.filter(Boolean))
    for (const planId of [...deletingPlanIds.value]) {
      if (!currentIds.has(planId)) planListUnmarkDeletingPlan(planId)
    }
  },
  { deep: false },
)

const planListHandlePlanIdMigrated = (event) => {
  const fromPlanId = String(event?.detail?.fromPlanId || '').trim()
  const toPlanId = String(event?.detail?.toPlanId || '').trim()
  if (!fromPlanId || !toPlanId || fromPlanId === toPlanId) return

  const fromTreeKey = `tree:${fromPlanId}`
  const toTreeKey = `tree:${toPlanId}`

  const pinnedPlanIndex = pinnedPlanIds.value.indexOf(fromPlanId)
  if (pinnedPlanIndex !== -1 && !pinnedPlanIds.value.includes(toPlanId)) {
    const nextPinnedPlanIds = [...pinnedPlanIds.value]
    nextPinnedPlanIds.splice(pinnedPlanIndex, 1, toPlanId)
    pinnedPlanIds.value = nextPinnedPlanIds
  }

  const pinnedTreeIndex = pinnedPlanIds.value.indexOf(fromTreeKey)
  if (pinnedTreeIndex !== -1 && !pinnedPlanIds.value.includes(toTreeKey)) {
    const nextPinnedPlanIds = [...pinnedPlanIds.value]
    nextPinnedPlanIds.splice(pinnedTreeIndex, 1, toTreeKey)
    pinnedPlanIds.value = nextPinnedPlanIds
  }

  if (
    Object.prototype.hasOwnProperty.call(planAliasMap.value, fromPlanId) ||
    Object.prototype.hasOwnProperty.call(planAliasMap.value, fromTreeKey)
  ) {
    const nextAliasMap = { ...planAliasMap.value }
    if (!Object.prototype.hasOwnProperty.call(nextAliasMap, toPlanId)) {
      nextAliasMap[toPlanId] = nextAliasMap[fromPlanId]
    }
    delete nextAliasMap[fromPlanId]
    if (!Object.prototype.hasOwnProperty.call(nextAliasMap, toTreeKey)) {
      nextAliasMap[toTreeKey] = nextAliasMap[fromTreeKey]
    }
    delete nextAliasMap[fromTreeKey]
    planAliasMap.value = nextAliasMap
  }

  if (processedAutoAliasIds.has(fromPlanId)) {
    processedAutoAliasIds.delete(fromPlanId)
    processedAutoAliasIds.add(toPlanId)
  }

  if (hoveredPlanCardId.value === fromPlanId) {
    hoveredPlanCardId.value = toPlanId
  }
}

// ============================================================
// 辅助函数
// ============================================================
const getItemTypeLabel = (item) => {
  if (isPlanTreeCardItem(item)) return 'TREE'
  if (item.type === 'plan_both_CFswing01') return 'CF01'
  if (item.type === 'plan_both_CFswing02') return 'CF02'
  if (item.type === 'plan_both_Scaled') return 'SCALED'
  if (item.type === 'plan_both_handoff') return 'HANDOFF'
  if (item.type === 'plan_both_gc') return 'GC'
  if (item.type === 'plan_both_grid01') return 'GRID01'
  if (item.type === 'plan_both_grid02') return 'GRID02'
  if (item.type === 'plan_both_CPM') return 'CPM'
  return 'UNKNOWN'
}

const planListBuildPlanThumbnailRows = (plan) =>
  buildPlanThumbnailRows(plan, {
    globalTasks: props.globalTasks,
    isFiveTileColumns: planListIsFiveTileColumns.value,
    planAlias: plan?._is_optimistic_plan
      ? ''
      : planAliasMap.value[String(plan?.plan_id || '').trim()],
  })

const getItemRealStatus = (item) => {
  if (isPlanTreeCardItem(item)) return item.status
  const remote = props.globalTasks[item.plan_id]
  if (remote) return remote.status
  return item.status
}

const PLAN_FILTER_EXCHANGE_PREFIX = 'EXCHANGE:'
const PLAN_EXCHANGE_LABEL_MAP = {
  binance: 'BINANCE',
  okx: 'OKX',
  bybit: 'BYBIT',
  bitget: 'BITGET',
  gate: 'GATE',
  hyperliquid: 'HYPERLIQUID',
}

const planListNormalizeExchangeId = (value) => {
  const normalized = String(value || '')
    .trim()
    .toLowerCase()
  if (!normalized) return ''
  if (normalized === 'gateio') return 'gate'
  return Object.prototype.hasOwnProperty.call(PLAN_EXCHANGE_LABEL_MAP, normalized) ? normalized : ''
}

const planListGetItemExchangeId = (item) => planListNormalizeExchangeId(item?.params?.exchange)

const planTreeCards = computed(() =>
  autoBuildRelayTreeCardsEnabled.value
    ? buildPlanTreeCards({
        plans: props.localPlans,
        globalTasks: props.globalTasks,
        planAliases: planAliasMap.value,
        taskAliases: taskAliasMap.value,
      })
    : [],
)

const planTreeHiddenPlanIds = computed(() => {
  const ids = new Set()
  planTreeCards.value.forEach((tree) => {
    ;(tree.memberPlanIds || []).forEach((planId) => ids.add(planId))
  })
  return ids
})

const planListGetVisiblePlanLikeItems = () => [
  ...planTreeCards.value,
  ...props.localPlans.filter((plan) => !planTreeHiddenPlanIds.value.has(plan?.plan_id)),
]

const planListGetSortStatus = (item) =>
  isPlanTreeCardItem(item) ? getItemRealStatus(item.rootPlan) : getItemRealStatus(item)

const planListGetExchangeFilterKey = (item) => {
  const exchangeId = planListGetItemExchangeId(item)
  return exchangeId ? `${PLAN_FILTER_EXCHANGE_PREFIX}${exchangeId}` : ''
}

const planListGetExchangeFilterLabel = (key) => {
  const exchangeId = String(key || '').startsWith(PLAN_FILTER_EXCHANGE_PREFIX)
    ? String(key).slice(PLAN_FILTER_EXCHANGE_PREFIX.length)
    : ''
  return PLAN_EXCHANGE_LABEL_MAP[exchangeId] || exchangeId.toUpperCase()
}

const planListGetFilterTagLabel = (key, type) => {
  const semanticMeta = getTradingCardSemanticFilterTagMeta(key)
  if (semanticMeta) return tGlobal(semanticMeta.labelKey)
  if (type === 'STRATEGY') return key
  if (type === 'EXCHANGE') return planListGetExchangeFilterLabel(key)
  return getProcessStatusLabel(key) || key
}

const planListBuildHoverFilterKeys = (item) => {
  const keys = new Set()
  const typeLabel = String(getItemTypeLabel(item) || '').trim()
  const status = String(getItemRealStatus(item) || '').trim()
  if (typeLabel) keys.add(typeLabel)
  if (status) keys.add(status)
  const exchangeFilterKey = planListGetExchangeFilterKey(item)
  if (exchangeFilterKey) keys.add(exchangeFilterKey)
  getPlanSemanticFilterTags(item).forEach((key) => keys.add(key))
  return keys
}

const planListBuildAllowedFilterKeys = (
  item,
  {
    allowPlanStrategyFilterTags,
    allowStatusFilterTags,
    allowExchangeFilterTags,
    allowActionNatureFilterTags,
    allowActionDirectionFilterTags,
    allowMarketTypeFilterTags,
  },
) => {
  const keys = new Set()
  const typeLabel = String(getItemTypeLabel(item) || '').trim()
  if (allowPlanStrategyFilterTags && typeLabel) keys.add(typeLabel)
  const status = String(getItemRealStatus(item) || '').trim()
  if (allowStatusFilterTags && status) keys.add(status)
  const exchangeFilterKey = planListGetExchangeFilterKey(item)
  if (allowExchangeFilterTags && exchangeFilterKey) keys.add(exchangeFilterKey)
  getPlanSemanticFilterTags(item).forEach((key) => {
    const meta = getTradingCardSemanticFilterTagMeta(key)
    if (!meta) return
    if (meta.type === 'ACTION_NATURE' && allowActionNatureFilterTags) keys.add(key)
    if (meta.type === 'ACTION_DIRECTION' && allowActionDirectionFilterTags) keys.add(key)
    if (meta.type === 'MARKET_TYPE' && allowMarketTypeFilterTags) keys.add(key)
  })
  return keys
}

const planListIsHiddenByExcludedFilterTags = (itemFilterKeys, activeExcludedTags) => {
  if (!activeExcludedTags.length) return false
  if (props.cardFilterExclusionRule === TRADING_CARD_FILTER_EXCLUSION_RULE_INTERSECTION) {
    return activeExcludedTags.every((key) => itemFilterKeys.has(key))
  }
  return activeExcludedTags.some((key) => itemFilterKeys.has(key))
}

const planListHandlePlanMouseEnter = (item) => {
  if (!props.enablePlanCardFilterHoverHighlight) return
  hoveredFilterSource.value = 'plan'
  hoveredFilterKeys.value = planListBuildHoverFilterKeys(item)
}

const planListClearHoveredFilterKeys = () => {
  hoveredFilterSource.value = ''
  hoveredFilterKeys.value = new Set()
}

const planListHandlePlanCardHighlight = (event) => {
  hoveredPlanCardId.value = String(event?.detail?.planId || '').trim()
  hoveredPlanCardTone.value = String(event?.detail?.tone || '').trim()
  hoveredPlanCardRelayRoles.value = Array.isArray(event?.detail?.relayRoles)
    ? event.detail.relayRoles.map((role) => String(role || '').trim()).filter(Boolean)
    : []
}

const planListHandleTaskCardHighlight = (event) => {
  hoveredTaskCardId.value = String(event?.detail?.taskId || '').trim()
  hoveredTaskCardTone.value = String(event?.detail?.tone || '').trim()
}

const planListIsPlanCardHighlighted = (planId) =>
  !!hoveredPlanCardId.value && hoveredPlanCardId.value === String(planId || '').trim()

const planListIsPlanCardCyanHighlighted = (planId) =>
  planListIsPlanCardHighlighted(planId) && hoveredPlanCardTone.value === 'cyan'

const planListIsPlanCardGoldHighlighted = (planId) =>
  planListIsPlanCardHighlighted(planId) && hoveredPlanCardTone.value !== 'cyan'

const planListRemoveStoredExpandState = (planId) => {
  const normalizedPlanId = String(planId || '').trim()
  if (!normalizedPlanId) return
  try {
    const raw = localStorage.getItem(PLAN_CARD_EXPAND_BUCKET_KEY)
    if (!raw) return
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') return
    const storageKey = `plan_card_expand:${normalizedPlanId}`
    if (!Object.prototype.hasOwnProperty.call(parsed, storageKey)) return
    delete parsed[storageKey]
    localStorage.setItem(PLAN_CARD_EXPAND_BUCKET_KEY, JSON.stringify(parsed))
  } catch {
    //
  }
}

const planListMarkDeletingPlan = (planId) => {
  const normalizedPlanId = String(planId || '').trim()
  if (!normalizedPlanId) return
  const nextSet = new Set(deletingPlanIds.value)
  nextSet.add(normalizedPlanId)
  deletingPlanIds.value = nextSet
}

const planListUnmarkDeletingPlan = (planId) => {
  const normalizedPlanId = String(planId || '').trim()
  if (!normalizedPlanId || !deletingPlanIds.value.has(normalizedPlanId)) return
  const nextSet = new Set(deletingPlanIds.value)
  nextSet.delete(normalizedPlanId)
  deletingPlanIds.value = nextSet
}

const planListCleanupLocalPlanState = (planId) => {
  const normalizedPlanId = String(planId || '').trim()
  if (!normalizedPlanId) return

  removePlan(normalizedPlanId)

  const pinnedIndex = pinnedPlanIds.value.indexOf(normalizedPlanId)
  if (pinnedIndex !== -1) pinnedPlanIds.value.splice(pinnedIndex, 1)

  if (Object.prototype.hasOwnProperty.call(planAliasMap.value, normalizedPlanId)) {
    const nextAliasMap = { ...planAliasMap.value }
    delete nextAliasMap[normalizedPlanId]
    planAliasMap.value = nextAliasMap
  }

  planListRemoveStoredExpandState(normalizedPlanId)
  planListClearHoveredFilterKeys()
}

const planListGetBatchDeleteTargets = (statusKey) =>
  props.localPlans.filter((plan) => {
    if (!plan?.plan_id) return false
    if (
      String(getItemRealStatus(plan) || '')
        .trim()
        .toUpperCase() !== statusKey
    )
      return false
    return !deletingPlanIds.value.has(plan.plan_id)
  })

const planListCloseFilterContextMenu = () => {
  planFilterContextMenu.value = {
    visible: false,
    x: 0,
    y: 0,
    tagKey: '',
    tagLabel: '',
    tagType: '',
  }
}

const planListHandleGlobalPointerDown = (event) => {
  const target = event?.target
  if (target instanceof Element && target.closest('.app-context-menu')) return
  planListCloseFilterContextMenu()
}

const planListResolveContextMenuPosition = (event) => {
  const menuWidth = 188
  const menuHeight = 76
  const maxX = Math.max(8, window.innerWidth - menuWidth - 8)
  const maxY = Math.max(8, window.innerHeight - menuHeight - 8)
  return {
    x: Math.min(event.clientX, maxX),
    y: Math.min(event.clientY, maxY),
  }
}

const planListHandleFilterTagContextMenu = (tag, event) => {
  const { x, y } = planListResolveContextMenuPosition(event)
  planFilterContextMenu.value = {
    visible: true,
    x,
    y,
    tagKey: tag.key,
    tagLabel: tag.label,
    tagType: tag.type,
  }
}

const planListHandleFilterContextMenuSelect = async (item) => {
  if (!item) return

  if (item.key === 'only-visible') {
    const currentTagKey = String(planFilterContextMenu.value.tagKey || '').trim()
    if (planOnlyVisibleFilterTagKey.value !== currentTagKey) {
      planListEnsureTagIncluded(currentTagKey)
    }
    planListSetOnlyVisibleFilterTagKey(
      planOnlyVisibleFilterTagKey.value === currentTagKey ? '' : currentTagKey,
    )
    planListCloseFilterContextMenu()
    return
  }

  if (item.key === 'delete') {
    await planListHandleBatchDeleteFromMenu()
  }
}

const planListIsHoverHighlightEnabled = computed(() => {
  if (hoveredFilterSource.value === 'plan') return props.enablePlanCardFilterHoverHighlight
  return false
})

// ============================================================
// 筛选标签计算
// ============================================================
const filterTags = computed(() => {
  const counts = {}
  const typeMap = {}
  const allowPlanStrategyFilterTags = isTradingCardFilterTagTypeEnabled('PLAN_STRATEGY')
  const allowStatusFilterTags = isTradingCardFilterTagTypeEnabled('STATUS')
  const allowExchangeFilterTags = isTradingCardFilterTagTypeEnabled('EXCHANGE')
  const allowActionNatureFilterTags = isTradingCardFilterTagTypeEnabled('ACTION_NATURE')
  const allowActionDirectionFilterTags = isTradingCardFilterTagTypeEnabled('ACTION_DIRECTION')
  const allowMarketTypeFilterTags = isTradingCardFilterTagTypeEnabled('MARKET_TYPE')

  // 统计 Plans / 纯前端脉络卡
  planListGetVisiblePlanLikeItems().forEach((plan) => {
    const typeLabel = getItemTypeLabel(plan)
    if (allowPlanStrategyFilterTags) {
      counts[typeLabel] = (counts[typeLabel] || 0) + 1
      typeMap[typeLabel] = 'STRATEGY'
    }

    const status = getItemRealStatus(plan)
    if (allowStatusFilterTags) {
      counts[status] = (counts[status] || 0) + 1
      typeMap[status] = 'STATUS'
    }

    const exchangeFilterKey = planListGetExchangeFilterKey(plan)
    if (exchangeFilterKey && allowExchangeFilterTags) {
      counts[exchangeFilterKey] = (counts[exchangeFilterKey] || 0) + 1
      typeMap[exchangeFilterKey] = 'EXCHANGE'
    }
    getPlanSemanticFilterTags(plan).forEach((key) => {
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
      label: planListGetFilterTagLabel(key, typeMap[key]),
      type: typeMap[key],
      count,
      isActive: !excludedTags.value.has(key),
      isHoverLinked: planListIsHoverHighlightEnabled.value && hoveredFilterKeys.value.has(key),
    }))
    .sort((a, b) => b.count - a.count)
})

const visibleFilterTags = computed(() => {
  const currentOnlyVisibleTagKey = String(planOnlyVisibleFilterTagKey.value || '').trim()
  if (!currentOnlyVisibleTagKey) return filterTags.value
  const matchedTag = filterTags.value.find((tag) => tag.key === currentOnlyVisibleTagKey)
  return matchedTag ? [matchedTag] : filterTags.value
})
const planListIsOnlyVisibleFilterActive = computed(() => {
  const currentOnlyVisibleTagKey = String(planOnlyVisibleFilterTagKey.value || '').trim()
  return (
    !!currentOnlyVisibleTagKey &&
    filterTags.value.some((tag) => tag.key === currentOnlyVisibleTagKey)
  )
})

watch(
  () => props.enablePlanCardFilterHoverHighlight,
  (planEnabled) => {
    if (hoveredFilterSource.value === 'plan' && !planEnabled) {
      planListClearHoveredFilterKeys()
    }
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
  planListPersistExcludedTags(nextExcludedTags)
}

// ============================================================
// 排序逻辑
// ============================================================
const sortedItems = computed(() => {
  const allowPlanStrategyFilterTags = isTradingCardFilterTagTypeEnabled('PLAN_STRATEGY')
  const allowStatusFilterTags = isTradingCardFilterTagTypeEnabled('STATUS')
  const allowExchangeFilterTags = isTradingCardFilterTagTypeEnabled('EXCHANGE')
  const allowActionNatureFilterTags = isTradingCardFilterTagTypeEnabled('ACTION_NATURE')
  const allowActionDirectionFilterTags = isTradingCardFilterTagTypeEnabled('ACTION_DIRECTION')
  const allowMarketTypeFilterTags = isTradingCardFilterTagTypeEnabled('MARKET_TYPE')
  const currentOnlyVisibleTagKey = String(planOnlyVisibleFilterTagKey.value || '').trim()
  const shouldEnforceOnlyVisibleTag =
    !!currentOnlyVisibleTagKey &&
    filterTags.value.some((tag) => tag.key === currentOnlyVisibleTagKey)
  const activeExcludedTagKeys = filterTags.value
    .filter((tag) => excludedTags.value.has(tag.key))
    .map((tag) => tag.key)
  let combined = planListGetVisiblePlanLikeItems()

  // [第一步]：筛选
  combined = combined.filter((item) => {
    const itemFilterKeys = planListBuildAllowedFilterKeys(item, {
      allowPlanStrategyFilterTags,
      allowStatusFilterTags,
      allowExchangeFilterTags,
      allowActionNatureFilterTags,
      allowActionDirectionFilterTags,
      allowMarketTypeFilterTags,
    })
    if (planListIsHiddenByExcludedFilterTags(itemFilterKeys, activeExcludedTagKeys)) {
      return false
    }
    if (shouldEnforceOnlyVisibleTag) {
      if (!itemFilterKeys.has(currentOnlyVisibleTagKey)) return false
    }
    return true
  })

  // [第二步]：分离置顶
  const pinnedList = []
  const normalList = []

  combined.forEach((item) => {
    const id = isPlanTreeCardItem(item) ? item.treeKey : item.plan_id
    const isPinned = pinnedPlanIds.value.includes(id)

    if (isPinned) {
      pinnedList.push(item)
    } else {
      normalList.push(item)
    }
  })

  // [第三步]：置顶排序
  pinnedList.sort((a, b) => {
    const idA = isPlanTreeCardItem(a) ? a.treeKey : a.plan_id
    const idxA = pinnedPlanIds.value.indexOf(idA)

    const idB = isPlanTreeCardItem(b) ? b.treeKey : b.plan_id
    const idxB = pinnedPlanIds.value.indexOf(idB)

    return idxA - idxB
  })

  // [第四步]：非置顶任务的默认排序（运行中 > 历史）
  const normalActive = normalList
    .filter((t) =>
      ['RUNNING', 'SETTLING', 'PENDING', 'WAITING', 'PAUSED', 'DRAFT'].includes(
        planListGetSortStatus(t),
      ),
    )
    .sort(
      (a, b) =>
        new Date(b.start_time || b.creation_time).getTime() -
        new Date(a.start_time || a.creation_time).getTime(),
    )

  const normalHistory = normalList
    .filter(
      (t) =>
        !['RUNNING', 'SETTLING', 'PENDING', 'WAITING', 'PAUSED', 'DRAFT'].includes(
          planListGetSortStatus(t),
        ),
    )
    .sort(
      (a, b) =>
        new Date(b.end_time || b.creation_time).getTime() -
        new Date(a.end_time || a.creation_time).getTime(),
    )

  return [...pinnedList, ...normalActive, ...normalHistory]
})

// ============================================================
// 事件处理
// ============================================================

const handleTogglePin = (id) => {
  const normalizedId = String(id || '').trim()
  const idx = pinnedPlanIds.value.indexOf(normalizedId)
  if (idx !== -1) pinnedPlanIds.value.splice(idx, 1)
  else pinnedPlanIds.value.unshift(normalizedId)
}

const handleUpdateAlias = async ({ planId, alias }) => {
  const normalizedPlanId = String(planId || '').trim()
  const isTreeAlias = normalizedPlanId.startsWith('tree:')
  const nextAlias = String(alias || '').trim()
  if (!nextAlias) {
    const newMap = { ...planAliasMap.value }
    if (isTreeAlias) delete newMap[normalizedPlanId]
    else newMap[normalizedPlanId] = ''
    planAliasMap.value = newMap
    if (!isTreeAlias) {
      const nextAutoAliasMap = { ...planAutoAliasMap.value }
      delete nextAutoAliasMap[normalizedPlanId]
      planAutoAliasMap.value = nextAutoAliasMap
      const nextManualAliasMap = { ...planManualAliasMap.value }
      nextManualAliasMap[normalizedPlanId] = true
      planManualAliasMap.value = nextManualAliasMap
    }
  } else {
    planAliasMap.value = { ...planAliasMap.value, [normalizedPlanId]: nextAlias }
    if (!isTreeAlias) {
      const nextAutoAliasMap = { ...planAutoAliasMap.value }
      delete nextAutoAliasMap[normalizedPlanId]
      planAutoAliasMap.value = nextAutoAliasMap
      planManualAliasMap.value = { ...planManualAliasMap.value, [normalizedPlanId]: true }
    }
  }
  if (isTreeAlias) return
  try {
    await api.patch(`/plans/${normalizedPlanId}/params`, { planAlias: nextAlias })
  } catch (e) {
    console.warn('[PlanList] save plan alias failed:', e?.response?.data || e?.message)
  }
}

watch(
  [() => props.localPlans, () => props.globalTasks],
  ([plans, globalTasks]) => {
    if (!Array.isArray(plans) || plans.length === 0) return
    const nextPlanAliases = { ...planAliasMap.value }
    const nextPlanAutoAliases = { ...planAutoAliasMap.value }
    const nextPlanManualAliases = { ...planManualAliasMap.value }
    const nextTaskAliases = { ...taskAliasMap.value }

    plans.forEach((plan) => {
      if (!plan?.plan_id) return
      if (plan._is_optimistic_plan) return
      const remotePlan = globalTasks?.[plan.plan_id] || {}
      const resolvedPlanAlias = String(
        remotePlan?.params?.planAlias ||
          remotePlan?.planAlias ||
          plan?.params?.planAlias ||
          plan?.planAlias ||
          '',
      ).trim()
      if (resolvedPlanAlias) {
        const hasExplicitEmptyAlias =
          Object.prototype.hasOwnProperty.call(nextPlanAliases, plan.plan_id) &&
          !String(nextPlanAliases[plan.plan_id] || '').trim()
        if (!hasExplicitEmptyAlias) {
          nextPlanAliases[plan.plan_id] = resolvedPlanAlias
          delete nextPlanAutoAliases[plan.plan_id]
          nextPlanManualAliases[plan.plan_id] = true
        }
      } else if (
        Object.prototype.hasOwnProperty.call(nextPlanAliases, plan.plan_id) &&
        !String(nextPlanAliases[plan.plan_id] || '').trim()
      ) {
        delete nextPlanAliases[plan.plan_id]
      }
    })

    Object.values(globalTasks || {}).forEach((task) => {
      if (!task?.task_id) return
      const resolvedTaskAlias = String(task?.params?.taskAlias || task?.taskAlias || '').trim()
      if (resolvedTaskAlias) nextTaskAliases[task.task_id] = resolvedTaskAlias
    })

    planAliasMap.value = nextPlanAliases
    planAutoAliasMap.value = nextPlanAutoAliases
    planManualAliasMap.value = nextPlanManualAliases
    taskAliasMap.value = nextTaskAliases
  },
  { deep: true, immediate: true },
)

const planListDeletePlanRecord = async (
  planId,
  { suppressRefresh = false, suppressErrorAlert = false } = {},
) => {
  const normalizedPlanId = String(planId || '').trim()
  if (!normalizedPlanId) return { ok: false, errorMessage: '' }
  if (deletingPlanIds.value.has(normalizedPlanId)) return { ok: true, errorMessage: '' }

  planListMarkDeletingPlan(normalizedPlanId)

  let responseData = null
  try {
    const response = await api.delete(`/plans/${normalizedPlanId}`)
    responseData = response?.data || null
  } catch (e) {
    if (e?.response?.status !== 404) {
      planListUnmarkDeletingPlan(normalizedPlanId)
      const errorMessage = e.response?.data?.detail || e.message || '--'
      if (!suppressErrorAlert) {
        alert(tGlobal('plan.plan_list.dialog.operation_failed_param0', { p0: errorMessage }))
      }
      return { ok: false, errorMessage }
    }
  }

  planListCleanupLocalPlanState(normalizedPlanId)
  const affectedDraftPlans = Array.isArray(responseData?.affected_draft_plans)
    ? responseData.affected_draft_plans
    : []
  affectedDraftPlans.forEach((remotePlan) => {
    if (!remotePlan || typeof remotePlan !== 'object') return
    applyRemotePlanSnapshot(
      {
        ...remotePlan,
        plan_id: remotePlan.task_id || remotePlan.plan_id,
        type: remotePlan.strategy_name || remotePlan.type,
      },
      { activeTasksMap: props.globalTasks || {} },
    )
  })
  planListUnmarkDeletingPlan(normalizedPlanId)
  if (!suppressRefresh) emit('refresh')
  return { ok: true, errorMessage: '' }
}

const handleDeletePlanRecord = async (planId) => {
  await planListDeletePlanRecord(planId)
}

const planListHandleBatchDeleteFromMenu = async () => {
  const { tagKey: statusKey, tagLabel: statusLabel } = planFilterContextMenu.value
  planListCloseFilterContextMenu()
  if (!PLAN_BATCH_DELETE_TERMINAL_STATUSES.has(statusKey)) return

  const targets = planListGetBatchDeleteTargets(statusKey)
  if (targets.length <= 0) {
    alert(
      tGlobal('plan.plan_list.dialog.no_status_plan_records_to_delete_param0', {
        p0: statusLabel,
      }),
    )
    return
  }

  if (
    !confirm(
      tGlobal('plan.plan_list.dialog.confirm_delete_all_status_plan_records_param0', {
        p0: statusLabel,
      }),
    )
  ) {
    return
  }

  const targetPlanIds = targets.map((plan) => planListNormalizePlanId(plan.plan_id)).filter(Boolean)
  targetPlanIds.forEach((planId) => planListMarkDeletingPlan(planId))

  try {
    const response = await api.post('/plans/history-records/delete-by-status', {
      status: statusKey,
      tag: '[SYS]',
    })
    const removedPlanIds = planListNormalizeIdList(response.data?.removed_record_ids)
    const removedPlanIdSet = new Set(removedPlanIds)
    removedPlanIds.forEach((planId) => planListCleanupLocalPlanState(planId))
    targetPlanIds.forEach((planId) => {
      if (!removedPlanIdSet.has(planId)) planListUnmarkDeletingPlan(planId)
    })
    emit('refresh')

    const pendingCount = Number(response.data?.pending_count || 0)
    if (pendingCount > 0) {
      alert(
        tGlobal(
          'plan.plan_list.dialog.batch_delete_plan_records_pending_history_process_param0_param1',
          {
            p0: Number(response.data?.removed_count || 0),
            p1: pendingCount,
          },
        ),
      )
    }
  } catch (e) {
    targetPlanIds.forEach((planId) => planListUnmarkDeletingPlan(planId))
    const errorMessage =
      e.response?.data?.detail || e.message || tGlobal('ui.task_list.message.network_error')
    alert(
      tGlobal('plan.plan_list.dialog.operation_failed_param0', {
        p0: errorMessage,
      }),
    )
  }
}

const handlePlanCopy = (payload) => {
  if (!payload || typeof payload !== 'object') return
  emit('copy-plan', payload)
}

onMounted(() => {
  void preloadPlanListCardComponents()
  window.addEventListener('pointerdown', planListHandleGlobalPointerDown, true)
  window.addEventListener('resize', planListCloseFilterContextMenu)
  window.addEventListener('scroll', planListCloseFilterContextMenu, true)
  window.addEventListener(PLAN_ID_MIGRATED_EVENT, planListHandlePlanIdMigrated)
  window.addEventListener(PLAN_CARD_HIGHLIGHT_EVENT, planListHandlePlanCardHighlight)
  window.addEventListener(TASK_CARD_HIGHLIGHT_EVENT, planListHandleTaskCardHighlight)
})

onUnmounted(() => {
  window.removeEventListener('pointerdown', planListHandleGlobalPointerDown, true)
  window.removeEventListener('resize', planListCloseFilterContextMenu)
  window.removeEventListener('scroll', planListCloseFilterContextMenu, true)
  window.removeEventListener(PLAN_ID_MIGRATED_EVENT, planListHandlePlanIdMigrated)
  window.removeEventListener(PLAN_CARD_HIGHLIGHT_EVENT, planListHandlePlanCardHighlight)
  window.removeEventListener(TASK_CARD_HIGHLIGHT_EVENT, planListHandleTaskCardHighlight)
})
</script>

<template>
  <div class="plan-list-container" :style="planListStyleVars">
    <template v-if="planListContentReady">
      <!-- ==========================================================
           筛选栏
      =========================================================== -->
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
          @contextmenu.prevent.stop="planListHandleFilterTagContextMenu(tag, $event)"
        >
          {{ tag.label }} <span class="count">({{ tag.count }})</span>
        </div>
        <div class="filter-spacer" v-for="i in 8" :key="'spacer-' + i"></div>
        <div v-if="planListIsOnlyVisibleFilterActive" class="filter-only-visible-hint">
          {{ $t('ui.app.text.filter_context_menu_only_show_current_tag_active_hint') }}
        </div>
      </TradingCardFilterBar>

      <AppContextMenu
        :visible="planFilterContextMenu.visible"
        :x="planFilterContextMenu.x"
        :y="planFilterContextMenu.y"
        :items="planFilterContextMenuItems"
        @select="planListHandleFilterContextMenuSelect"
      />

      <!-- ==========================================================
           列表渲染
      =========================================================== -->
      <TransitionGroup
        name="list"
        tag="div"
        class="plan-card-list-grid"
        :class="{
          'is-tile-view': planListIsTileView,
          'is-tile-columns-5': planListIsFiveTileColumns,
        }"
      >
        <template v-for="item in sortedItems" :key="item._ui_key || item.plan_id">
          <!-- 渲染 Tree -->
          <PlanCardTree
            v-if="isPlanTreeCardItem(item)"
            :class="{ 'plan-card-tree-full-row': planListIsTileView }"
            :tree="item"
            :activeContext="activeContext"
            :globalTasks="globalTasks"
            :isPinned="pinnedPlanIds.includes(item.treeKey)"
            :treeAlias="planAliasMap[item.treeKey]"
            :all-aliases="planAliasMap"
            :available-accounts="availableAccounts"
            :card-layout-mode="cardLayoutMode"
            :tile-columns="planListTileColumns"
            :highlighted-plan-id="hoveredPlanCardId"
            :highlight-tone="hoveredPlanCardTone"
            :highlighted-relay-roles="hoveredPlanCardRelayRoles"
            :highlighted-task-id="hoveredTaskCardId"
            :highlighted-task-tone="hoveredTaskCardTone"
            @slot-action="emit('slot-action', $event)"
            @open-settings="emit('open-settings', $event)"
            @cancel-plan="emit('cancel-plan', $event)"
            @cancel-task="emit('cancel-task', $event)"
            @start-plan="emit('start-plan', $event)"
            @copy-plan="handlePlanCopy"
            @delete-plan="handleDeletePlanRecord"
            @toggle-pin="handleTogglePin"
            @update-alias="handleUpdateAlias"
            @start-tree="emit('start-tree', $event)"
            @mouseenter="planListHandlePlanMouseEnter(item)"
            @mouseleave="planListClearHoveredFilterKeys"
          />

          <!-- 渲染 Plan -->
          <component
            v-else-if="item.plan_id"
            :is="getPlanCardComponent(item)"
            :class="{
              'linked-highlight-gold': planListIsPlanCardGoldHighlighted(item.plan_id),
              'linked-highlight-cyan': planListIsPlanCardCyanHighlighted(item.plan_id),
            }"
            :plan="item"
            :activeContext="activeContext"
            :globalTasks="globalTasks"
            :isPinned="pinnedPlanIds.includes(item.plan_id)"
            :planAlias="item._is_optimistic_plan ? '' : planAliasMap[item.plan_id]"
            :planAliasSegments="
              item._is_optimistic_plan ? [] : planListBuildPlanAliasSegments(item)
            "
            :all-aliases="planAliasMap"
            :available-accounts="availableAccounts"
            :is-optimistic-plan="!!item._is_optimistic_plan"
            :card-layout-mode="cardLayoutMode"
            :thumbnail-rows="planListBuildPlanThumbnailRows(item)"
            :is-five-tile-columns="planListIsFiveTileColumns"
            @slot-action="emit('slot-action', $event)"
            @open-settings="emit('open-settings', $event)"
            @cancel-plan="emit('cancel-plan', $event)"
            @cancel-task="emit('cancel-task', $event)"
            @start-plan="emit('start-plan', $event)"
            @copy-plan="handlePlanCopy"
            @delete-plan="handleDeletePlanRecord"
            @toggle-pin="handleTogglePin"
            @update-alias="handleUpdateAlias"
            @start-tree="emit('start-tree', $event)"
            @mouseenter="planListHandlePlanMouseEnter(item)"
            @mouseleave="planListClearHoveredFilterKeys"
          />
        </template>
      </TransitionGroup>
    </template>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped src="@/components/plans/base/plancard.css"></style>
