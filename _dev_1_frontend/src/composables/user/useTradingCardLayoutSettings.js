import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'

export const TRADING_CARD_VIEW_MODE_LIST = 'LIST'
export const TRADING_CARD_VIEW_MODE_TILE = 'TILE'
export const TRADING_CARD_VIEW_MODE_OPTIONS = Object.freeze([
  TRADING_CARD_VIEW_MODE_LIST,
  TRADING_CARD_VIEW_MODE_TILE,
])
export const TRADING_CARD_TASK_VIEW_MODE_DEFAULT = TRADING_CARD_VIEW_MODE_LIST
export const TRADING_CARD_PLAN_VIEW_MODE_DEFAULT = TRADING_CARD_VIEW_MODE_TILE
export const TRADING_CARD_TILE_COLUMNS_DEFAULT = 3
export const TRADING_CARD_TILE_COLUMNS_MIN = 2
export const TRADING_CARD_TILE_COLUMNS_MAX = 5
const TRADING_CARD_THUMBNAIL_TYPOGRAPHY_BY_COLUMNS = Object.freeze({
  2: Object.freeze({
    fontSize: '13px',
    subtextFontSize: '12px',
    padding: '8px 10px 9px',
    rowGap: '3px',
    lineHeight: '1.25',
    iconSize: '15px',
  }),
  3: Object.freeze({
    fontSize: '11.25px',
    subtextFontSize: '10.25px',
    padding: '9px 11px 10px',
    rowGap: '4px',
    lineHeight: '1.3',
    iconSize: '13px',
  }),
  4: Object.freeze({
    fontSize: '9.75px',
    subtextFontSize: '8.75px',
    padding: '10px 12px 11px',
    rowGap: '5px',
    lineHeight: '1.35',
    iconSize: '11px',
  }),
  5: Object.freeze({
    fontSize: '8.25px',
    subtextFontSize: '7.25px',
    padding: '11px 12px 12px',
    rowGap: '6px',
    lineHeight: '1.4',
    iconSize: '9.5px',
  }),
})

const taskCardViewMode = ref(TRADING_CARD_TASK_VIEW_MODE_DEFAULT)
const taskCardTileColumns = ref(TRADING_CARD_TILE_COLUMNS_DEFAULT)
const planCardViewMode = ref(TRADING_CARD_PLAN_VIEW_MODE_DEFAULT)
const planCardTileColumns = ref(TRADING_CARD_TILE_COLUMNS_DEFAULT)
const tradingCardLayoutSettingsReady = ref(false)
const tradingCardLayoutSettingsLoading = ref(false)
const tradingCardLayoutSaveSeq = createMutationSequence()

let loadTradingCardLayoutSettingsPromise = null

export const normalizeTradingCardViewMode = (value, fallback = TRADING_CARD_VIEW_MODE_LIST) => {
  const normalized = String(value || '').trim().toUpperCase()
  return TRADING_CARD_VIEW_MODE_OPTIONS.includes(normalized) ? normalized : fallback
}

export const normalizeTradingCardTileColumns = (
  value,
  fallback = TRADING_CARD_TILE_COLUMNS_DEFAULT,
) => {
  const parsed = Number.parseInt(value, 10)
  if (!Number.isFinite(parsed)) return fallback
  return Math.min(
    Math.max(parsed, TRADING_CARD_TILE_COLUMNS_MIN),
    TRADING_CARD_TILE_COLUMNS_MAX,
  )
}

export const getTradingCardThumbnailTypography = (columns) =>
  TRADING_CARD_THUMBNAIL_TYPOGRAPHY_BY_COLUMNS[
    normalizeTradingCardTileColumns(columns)
  ] || TRADING_CARD_THUMBNAIL_TYPOGRAPHY_BY_COLUMNS[TRADING_CARD_TILE_COLUMNS_DEFAULT]

const applyTradingCardLayoutSettingsPayload = (payload = {}) => {
  taskCardViewMode.value = normalizeTradingCardViewMode(
    payload?.task_view_mode,
    TRADING_CARD_TASK_VIEW_MODE_DEFAULT,
  )
  taskCardTileColumns.value = normalizeTradingCardTileColumns(payload?.task_tile_columns)
  planCardViewMode.value = normalizeTradingCardViewMode(
    payload?.plan_view_mode,
    TRADING_CARD_PLAN_VIEW_MODE_DEFAULT,
  )
  planCardTileColumns.value = normalizeTradingCardTileColumns(payload?.plan_tile_columns)

  return {
    taskViewMode: taskCardViewMode.value,
    taskTileColumns: taskCardTileColumns.value,
    planViewMode: planCardViewMode.value,
    planTileColumns: planCardTileColumns.value,
  }
}

export function useTradingCardLayoutSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const isTaskCardTileView = computed(() => taskCardViewMode.value === TRADING_CARD_VIEW_MODE_TILE)
  const isPlanCardTileView = computed(() => planCardViewMode.value === TRADING_CARD_VIEW_MODE_TILE)

  const loadTradingCardLayoutSettings = async () => {
    if (loadTradingCardLayoutSettingsPromise) return loadTradingCardLayoutSettingsPromise

    tradingCardLayoutSettingsLoading.value = true
    loadTradingCardLayoutSettingsPromise = api
      .get('/settings/trading-card-layout')
      .then(({ data }) => {
        applyTradingCardLayoutSettingsPayload(data || {})
        tradingCardLayoutSettingsReady.value = true
        return data || {}
      })
      .finally(() => {
        tradingCardLayoutSettingsLoading.value = false
        loadTradingCardLayoutSettingsPromise = null
      })

    return loadTradingCardLayoutSettingsPromise
  }

  const ensureTradingCardLayoutSettingsLoaded = async () => {
    if (tradingCardLayoutSettingsReady.value && !isPageRefreshing()) return
    await loadTradingCardLayoutSettings()
  }

  const updateTradingCardLayoutSettings = async ({
    taskViewMode,
    taskTileColumns,
    planViewMode,
    planTileColumns,
  } = {}) => {
    const payload = {}
    const previousPayload = {
      task_view_mode: taskCardViewMode.value,
      task_tile_columns: taskCardTileColumns.value,
      plan_view_mode: planCardViewMode.value,
      plan_tile_columns: planCardTileColumns.value,
    }
    if (taskViewMode !== undefined) {
      payload.task_view_mode = normalizeTradingCardViewMode(
        taskViewMode,
        TRADING_CARD_TASK_VIEW_MODE_DEFAULT,
      )
    }
    if (taskTileColumns !== undefined) {
      payload.task_tile_columns = normalizeTradingCardTileColumns(taskTileColumns)
    }
    if (planViewMode !== undefined) {
      payload.plan_view_mode = normalizeTradingCardViewMode(
        planViewMode,
        TRADING_CARD_PLAN_VIEW_MODE_DEFAULT,
      )
    }
    if (planTileColumns !== undefined) {
      payload.plan_tile_columns = normalizeTradingCardTileColumns(planTileColumns)
    }
    if (!Object.keys(payload).length) return previousPayload

    const seq = tradingCardLayoutSaveSeq.next()
    const optimisticPayload = {
      task_view_mode: payload.task_view_mode ?? previousPayload.task_view_mode,
      task_tile_columns: payload.task_tile_columns ?? previousPayload.task_tile_columns,
      plan_view_mode: payload.plan_view_mode ?? previousPayload.plan_view_mode,
      plan_tile_columns: payload.plan_tile_columns ?? previousPayload.plan_tile_columns,
    }
    applyTradingCardLayoutSettingsPayload(optimisticPayload)

    try {
      const { data } = await api.post('/settings/trading-card-layout', payload)
      const nextPayload = data || optimisticPayload
      if (tradingCardLayoutSaveSeq.isCurrent(seq)) {
        applyTradingCardLayoutSettingsPayload(nextPayload)
        tradingCardLayoutSettingsReady.value = true
      }
      return nextPayload
    } catch (error) {
      if (tradingCardLayoutSaveSeq.isCurrent(seq)) {
        applyTradingCardLayoutSettingsPayload(previousPayload)
      }
      throw error
    }
  }

  return {
    taskCardViewMode,
    taskCardTileColumns,
    planCardViewMode,
    planCardTileColumns,
    isTaskCardTileView,
    isPlanCardTileView,
    tradingCardLayoutSettingsReady,
    tradingCardLayoutSettingsLoading,
    loadTradingCardLayoutSettings,
    ensureTradingCardLayoutSettingsLoaded,
    updateTradingCardLayoutSettings,
  }
}
