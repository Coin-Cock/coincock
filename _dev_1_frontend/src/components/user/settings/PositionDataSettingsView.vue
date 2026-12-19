<script setup>
import MarginModeLabel from '@/components/shared/MarginModeLabel.vue'
import { computed, nextTick, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { SlotIconLock } from '@/components/plans/base/Base_PlanSlot.vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { usePositionRuntimeStore } from '@/composables/market/usePositionRuntimeStore'
import { usePositionStatsRuntimeStore } from '@/composables/market/usePositionStatsRuntimeStore'
import { holdingCategory, holdingCategoryClass, isHoldingValueUnit } from '@/composables/market/holdingCategories'
import { resolveRuntimeSceneLabel } from '@/composables/market/runtimeSceneLabels'
import {
  createLooseVerticalDragWindowController,
  resolveLooseVerticalDropTarget,
} from '@/composables/shared/useLooseVerticalDragDrop'
import { useViewportDragAutoScroll } from '@/composables/shared/useViewportDragAutoScroll'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { formatPolymarketSpecificMarketText } from '@/components/predictionMarkets/polymarketLinkUtils'
import { usePredictionMarketTokenCopy } from '@/components/predictionMarkets/usePredictionMarketTokenCopy'
import { getDateTimePartsInAppTimeZone } from '@/utils/appDateTime'

const MARKET_ORDER = Object.freeze(['FUTURES', 'SPOT'])
const POSITION_ACCOUNT_EXPANDED_STORAGE_KEY = 'trade_settings_position_accounts_expanded'
const POSITION_ACCOUNT_ORDER_STORAGE_KEY = 'trade_settings_position_accounts_order'
const POSITION_DATA_TARGET_STORAGE_KEY = 'trade_settings_position_data_target'
const POSITION_REFRESH_INTERVAL_DEFAULT_MINUTES = 60
const POSITION_SPOT_AVG_SAVE_TIMEOUT_MS = 12000
const POSITION_DATA_JUMP_RETRY_INTERVAL_MS = 120
const POSITION_DATA_JUMP_RETRY_TIMEOUT_MS = 5000
const EARN_NATURE_LOCKED = 'LOCKED'

const {
  loadRuntimeSummary,
  runtimeSummary,
  runtimeLoading,
  runtimeErrorText,
  runtimeRevision,
  retainRuntimePolling,
  releaseRuntimePolling,
  requestRuntimeBucketAction,
  updateRuntimeSettings,
} = usePositionRuntimeStore()
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const {
  runtimeSummary: statsRuntimeSummary,
  retainRuntimePolling: retainStatsPolling,
  releaseRuntimePolling: releaseStatsPolling,
} = usePositionStatsRuntimeStore()
const { copyPredictionMarketTokenId } = usePredictionMarketTokenCopy()

const positionSymbolCategoryClass = (row) => holdingCategoryClass(holdingCategory({
  isPrediction: row.marketType === 'PM',
  isBalance: Boolean(row.isAccountBalance),
  isEarn: Boolean(row.isEarnPosition),
  isLocked: Boolean(row.isEarnLocked),
  isSpot: row.marketType === 'SPOT',
  isStable: isHoldingValueUnit(row.symbol, statsRuntimeSummary.value?.stablecoin_value_scope),
  direction: row.marketType === 'PM'
    ? (row.outcomeToneClass === 'is-no' ? 'NO' : 'YES')
    : row.direction,
}))

const localErrorText = ref('')
const actioningMap = ref({})
const expandedAccountMap = ref(readExpandedAccountMap())
const accountOrderIds = ref(readAccountOrderIds())
const draggingAccountId = ref('')
const dragOverAccountId = ref('')
const dragOverPlacement = ref('before')
const accountListRef = ref(null)
const runtimePollingAttached = ref(false)
const refreshIntervalDraft = ref('')
const refreshIntervalSaving = ref(false)
const refreshIntervalFocused = ref(false)
const editingSpotAvgRowId = ref('')
const spotAvgDraftMap = ref({})
const spotAvgOptimisticMap = ref({})
const spotAvgPendingMap = ref({})
const spotAvgTimedOutSeqMap = ref({})
const pmRuntimeSummary = ref({ items: [], updated_at: '' })
const pmRuntimeLoading = ref(false)
const pmRuntimeErrorText = ref('')
const pmRuntimeLoaded = ref(false)
const pendingJumpTarget = ref(null)
const highlightedFocusKey = ref('')
const highlightedAccountIds = ref([])
const highlightedSpotAvg = ref(false)
const {
  startViewportDragAutoScroll,
  updateViewportDragAutoScroll,
  stopViewportDragAutoScroll,
} = useViewportDragAutoScroll()

let dragGhostEl = null
let pendingJumpRetryTimer = null
let pendingJumpRetryStartedAt = 0
const accountDragWindowController = createLooseVerticalDragWindowController({
  isActive: () => Boolean(draggingAccountId.value),
  onDragOver: handleAccountWindowDragOver,
  onDrop: handleAccountWindowDrop,
  onDragEnd: () => clearDragState(),
})
const spotAvgInputRefs = new Map()
const spotAvgSaveTimers = new Map()
const spotAvgRequestSeqMap = new Map()

const rawAccountItems = computed(() => (Array.isArray(runtimeSummary.value?.items) ? runtimeSummary.value.items : []))
const errorText = computed(() => localErrorText.value || runtimeErrorText.value || '')
const runtimeRefreshIntervalMinutes = computed(() => {
  const numeric = Number.parseInt(runtimeSummary.value?.refresh_interval_minutes, 10)
  return Number.isFinite(numeric) && numeric > 0 ? numeric : POSITION_REFRESH_INTERVAL_DEFAULT_MINUTES
})
const positionRefreshIntervalPlaceholder = String(POSITION_REFRESH_INTERVAL_DEFAULT_MINUTES)
const isPredictionMarketAccountItem = (accountItem) => {
  const exchange = String(accountItem?.exchange || '').trim().toLowerCase()
  const accountId = String(accountItem?.account_id || '').trim().toLowerCase()
  const markets = accountItem?.markets || {}
  return (
    exchange === 'polymarket' ||
    accountId.endsWith('#pm') ||
    Boolean(markets.PM && !markets.FUTURES && !markets.SPOT)
  )
}

const stripPmVisualAccountSuffix = (value) =>
  String(value || '').trim().replace(/#pm$/i, '')

const buildPmVisualAccountId = (accountItem) => {
  const exchange = String(accountItem?.exchange || '').trim().toLowerCase()
  const account = String(accountItem?.account || '').trim()
  const canonical = stripPmVisualAccountSuffix(
    accountItem?.source_account_id ||
      accountItem?.account_id ||
      (exchange && account ? `${exchange}/${account}` : account),
  )
  if (!canonical) return ''
  return exchange === 'polymarket' ? canonical : `${canonical}#pm`
}

const formatPmVisualAccountLabel = (accountItem) => {
  const exchange = String(accountItem?.exchange || '').trim().toLowerCase()
  const fallback = String(accountItem?.account_desc || accountItem?.account_id || '').trim()
  if (exchange === 'polymarket') {
    return fallback || tGlobal('ui.app.text.position_stats_exchange_polymarket')
  }
  return tGlobal('ui.app.text.settings_pm_visual_account_title_param0', {
    p0: fallback || stripPmVisualAccountSuffix(accountItem?.account_id),
  })
}

const buildPmVisualAccountItem = (accountItem) => {
  const bucket = accountItem?.markets?.PM || null
  if (!bucket) return null
  const exchange = String(accountItem?.exchange || bucket?.exchange || 'polymarket').trim().toLowerCase()
  const account = String(accountItem?.account || bucket?.account || '').trim()
  const sourceAccountId = stripPmVisualAccountSuffix(
    accountItem?.source_account_id ||
      accountItem?.account_id ||
      bucket?.account_id ||
      (exchange && account ? `${exchange}/${account}` : account),
  )
  if (!sourceAccountId) return null
  const visualAccountId = buildPmVisualAccountId({ ...accountItem, exchange, account, account_id: sourceAccountId })
  return {
    ...accountItem,
    source_account_id: sourceAccountId,
    account_id: visualAccountId,
    exchange,
    account,
    account_desc: formatPmVisualAccountLabel({ ...accountItem, exchange, account_id: sourceAccountId }),
    markets: {
      PM: {
        ...bucket,
        account_id: sourceAccountId,
        exchange,
        account,
        market_type: 'PM',
      },
    },
  }
}

const formatPositionRefreshIntervalDraftValue = (rawValue) => {
  const parsed = Number.parseInt(rawValue, 10)
  const normalized =
    Number.isFinite(parsed) && parsed > 0
      ? parsed
      : POSITION_REFRESH_INTERVAL_DEFAULT_MINUTES
  return normalized === POSITION_REFRESH_INTERVAL_DEFAULT_MINUTES ? '' : String(normalized)
}

const normalizeRefreshIntervalText = (raw) => {
  const digits = String(raw ?? '').replace(/[^\d]/g, '')
  if (!digits) return ''
  const parsed = Number.parseInt(digits, 10)
  return Number.isFinite(parsed) && parsed > 0 ? String(parsed) : ''
}

const parsedRefreshIntervalMinutes = computed(() => {
  const parsed = Number.parseInt(refreshIntervalDraft.value, 10)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
})

const isRefreshIntervalDirty = computed(() => {
  if (!refreshIntervalDraft.value) return false
  return String(parsedRefreshIntervalMinutes.value || '') !== String(runtimeRefreshIntervalMinutes.value)
})

const canSaveRefreshInterval = computed(() => {
  return Boolean(
    !refreshIntervalSaving.value &&
      parsedRefreshIntervalMinutes.value &&
      parsedRefreshIntervalMinutes.value === Number(parsedRefreshIntervalMinutes.value) &&
      parsedRefreshIntervalMinutes.value > 0 &&
      isRefreshIntervalDirty.value,
  )
})

const accountItems = computed(() => {
  const indexedItems = rawAccountItems.value
    .filter((item) => !isPredictionMarketAccountItem(item))
    .map((item, index) => ({
      item,
      index,
      accountId: String(item?.account_id || '').trim(),
    }))
  return sortAccountEntriesBySavedOrder(indexedItems).map((entry) => entry.item)
})

const pmAccountItems = computed(() => {
  const items = Array.isArray(pmRuntimeSummary.value?.items) ? pmRuntimeSummary.value.items : []
  return items.map((item) => buildPmVisualAccountItem(item)).filter(Boolean)
})
const shouldPruneMissingAccountCache = computed(() => {
  if (!runtimeRevision.value) return false
  if (!predictionMarketEnabled.value) return true
  return pmRuntimeLoaded.value
})

function sortAccountEntriesBySavedOrder(entries) {
  const orderMap = new Map(accountOrderIds.value.map((id, index) => [id, index]))
  return [...entries].sort((left, right) => {
    const leftOrder = orderMap.has(left.accountId) ? orderMap.get(left.accountId) : Number.MAX_SAFE_INTEGER
    const rightOrder = orderMap.has(right.accountId) ? orderMap.get(right.accountId) : Number.MAX_SAFE_INTEGER
    if (leftOrder !== rightOrder) return leftOrder - rightOrder
    return left.index - right.index
  })
}

function collectVisibleAccountOrderItems() {
  const items = (Array.isArray(runtimeSummary.value?.items) ? runtimeSummary.value.items : []).filter(
    (item) => !isPredictionMarketAccountItem(item),
  )
  if (predictionMarketEnabled.value) {
    items.push(...pmAccountItems.value)
  }
  return items
}

function accountOrderStyle(accountId) {
  const key = String(accountId || '').trim()
  const orderIndex = accountOrderIds.value.indexOf(key)
  return {
    order: orderIndex >= 0 ? orderIndex : accountOrderIds.value.length,
  }
}

const normalizePmBucket = (accountItem) => {
  const bucket = accountItem?.markets?.PM || null
  if (!bucket) return null
  const exchange = String(accountItem?.exchange || bucket?.exchange || 'polymarket').trim().toLowerCase()
  const account = String(accountItem?.account || bucket?.account || '').trim()
  const sourceAccountId = stripPmVisualAccountSuffix(
    accountItem?.source_account_id ||
      bucket?.account_id ||
      accountItem?.account_id ||
      (exchange && account ? `${exchange}/${account}` : account),
  )
  return {
    ...bucket,
    account_id: sourceAccountId,
    exchange,
    account,
  }
}

const formatPmTitle = (positionRow) =>
  formatPolymarketSpecificMarketText(
    positionRow?.event_identifier || positionRow?.market_identifier || positionRow?.token_id || '',
    positionRow?.market_title || positionRow?.display_symbol || '',
    '--',
  )

const formatPmCents = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0) return '--'
  return `${formatNumber(numeric * 100)} ¢`
}

const formatPmUsd = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric < 0) return '--'
  return `${numeric.toFixed(2)} U`
}

const getPmChangeRatio = (currentValue, baseValue) => {
  const current = Number(currentValue)
  const base = Number(baseValue)
  if (!Number.isFinite(current) || !Number.isFinite(base) || base <= 0) return null
  return ((current - base) / base) * 100
}

const formatPmChangeRatio = (ratio) => {
  const numeric = Number(ratio)
  if (!Number.isFinite(numeric)) return '--'
  const prefix = numeric >= 0 ? '+' : ''
  return `${prefix}${numeric.toFixed(2)}%`
}

const getPmChangeMeta = (ratio) => {
  const numeric = Number(ratio)
  if (!Number.isFinite(numeric)) {
    return {
      text: '--',
      arrow: '',
      toneClass: 'is-flat',
    }
  }
  if (numeric > 0) {
    return {
      text: formatPmChangeRatio(numeric),
      arrow: '↑',
      toneClass: 'is-up',
    }
  }
  if (numeric < 0) {
    return {
      text: formatPmChangeRatio(numeric),
      arrow: '↓',
      toneClass: 'is-down',
    }
  }
  return {
    text: formatPmChangeRatio(0),
    arrow: '→',
    toneClass: 'is-flat',
  }
}

const formatPmMetricWithChange = (valueText, ratio) => {
  const meta = getPmChangeMeta(ratio)
  return {
    valueText,
    badgeText: meta.text === '--' ? '--' : `${meta.arrow} ${meta.text}`,
    toneClass: meta.toneClass,
  }
}

const normalizePmOutcomeText = (value) => String(value || '').trim()

const resolvePmOutcomeDisplay = (positionRow) => {
  const displayText = normalizePmOutcomeText(
    positionRow?.outcome_label_display ||
      positionRow?.outcome_label_raw ||
      positionRow?.outcome ||
      '',
  )
  const fallbackText = displayText || '--'
  const rawText = normalizePmOutcomeText(
    positionRow?.outcome_label_raw ||
      positionRow?.outcome ||
      positionRow?.outcome_label_display ||
      '',
  ).toUpperCase()
  const indexValue = Number(positionRow?.outcome_index)
  const isNo = rawText === 'NO' || indexValue === 1
  const isYes = rawText === 'YES' || indexValue === 0
  return {
    text: fallbackText,
    toneClass: isNo ? 'is-no' : isYes ? 'is-yes' : '',
  }
}

const pmCopyTooltipKey = (displayRow) =>
  String(displayRow?.exchange || '').trim().toLowerCase() === 'hyperliquid'
    ? 'ui.task_card.tooltip.copy_raw_asset_id'
    : 'ui.task_card.tooltip.copy_token_id'

const buildPmDisplayRows = (bucket) => {
  if (!isBucketConnected(bucket)) return []
  const rows = []
  const positions = Array.isArray(bucket?.positions) ? bucket.positions : []
  const fallbackScene = String(bucket?.last_refresh_scene || bucket?.client_last_scene || '').trim()

  for (const positionRow of positions) {
    const quantity = Number(positionRow?.position_size ?? positionRow?.long ?? 0)
    const avgPrice = Number(positionRow?.avg_price ?? positionRow?.long_entry ?? 0)
    const currentPrice = Number(
      positionRow?.current_price ?? positionRow?.last_trade_price ?? positionRow?.midpoint ?? avgPrice,
    )
    const currentValue = Number(positionRow?.current_value ?? positionRow?.value ?? 0)
    const avgValue = Number.isFinite(quantity) && Number.isFinite(avgPrice) ? quantity * avgPrice : 0
    const priceChangeRatio = getPmChangeRatio(currentPrice, avgPrice)
    const valueChangeRatio = getPmChangeRatio(currentValue, avgValue)
    const outcomeDisplay = resolvePmOutcomeDisplay(positionRow)

    rows.push({
      key: String(
        positionRow?.position_key ||
          positionRow?.token_id ||
          positionRow?.market_identifier ||
          positionRow?.display_symbol ||
          '',
      ),
      exchange: String(bucket?.exchange || 'polymarket').trim().toLowerCase(),
      account: String(bucket?.account || '').trim(),
      accountId: String(bucket?.account_id || bucket?.account || '').trim(),
      marketType: 'PM',
      tokenId: String(positionRow?.token_id || '').trim(),
      symbol: String(positionRow?.token_id || positionRow?.position_key || '').trim(),
      direction: '',
      titleText: formatPmTitle(positionRow),
      amount: Number.isFinite(quantity) ? quantity : 0,
      avgPrice: Number.isFinite(avgPrice) ? avgPrice : 0,
      currentPrice: Number.isFinite(currentPrice) ? currentPrice : 0,
      currentValue: Number.isFinite(currentValue) ? currentValue : 0,
      avgValue: Number.isFinite(avgValue) ? avgValue : 0,
      outcomeText: outcomeDisplay.text,
      outcomeToneClass: outcomeDisplay.toneClass,
      avgPriceText: formatPmCents(avgPrice),
      currentPriceMetric: formatPmMetricWithChange(formatPmCents(currentPrice), priceChangeRatio),
      currentValueMetric: formatPmMetricWithChange(formatPmUsd(currentValue), valueChangeRatio),
      updatedAt: positionRow?.updated_at,
      updatedScene: positionRow?.updated_scene || fallbackScene,
    })
  }

  rows.sort((left, right) => {
    const valueDiff = Number(right.currentValue || 0) - Number(left.currentValue || 0)
    if (Math.abs(valueDiff) > 1e-8) return valueDiff
    return String(left.titleText || '').localeCompare(String(right.titleText || ''))
  })

  return rows.concat(buildAssetBalanceDisplayRows(bucket, fallbackScene))
}

function readAccountOrderIds() {
  try {
    const raw = localStorage.getItem(POSITION_ACCOUNT_ORDER_STORAGE_KEY)
    const parsed = JSON.parse(raw || '[]')
    if (!Array.isArray(parsed)) return []
    return parsed.map((item) => String(item || '').trim()).filter(Boolean)
  } catch {
    return []
  }
}

const persistAccountOrderIds = (value) => {
  try {
    localStorage.setItem(POSITION_ACCOUNT_ORDER_STORAGE_KEY, JSON.stringify(Array.isArray(value) ? value : []))
  } catch {
    // ignore localStorage persistence failures
  }
}

const syncAccountOrder = (items) => {
  const currentIds = Array.isArray(items)
    ? items.map((item) => String(item?.account_id || '').trim()).filter(Boolean)
    : []
  const nextOrder = []
  for (const accountId of accountOrderIds.value) {
    const normalizedAccountId = String(accountId || '').trim()
    if (!normalizedAccountId || nextOrder.includes(normalizedAccountId)) continue
    if (shouldPruneMissingAccountCache.value && !currentIds.includes(normalizedAccountId)) continue
    nextOrder.push(normalizedAccountId)
  }
  for (const accountId of currentIds) {
    if (!nextOrder.includes(accountId)) nextOrder.push(accountId)
  }
  const currentText = JSON.stringify(accountOrderIds.value)
  const nextText = JSON.stringify(nextOrder)
  if (currentText === nextText) return
  accountOrderIds.value = nextOrder
  persistAccountOrderIds(nextOrder)
}

function readExpandedAccountMap() {
  try {
    const raw = localStorage.getItem(POSITION_ACCOUNT_EXPANDED_STORAGE_KEY)
    const parsed = JSON.parse(raw || '{}')
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    return Object.fromEntries(
      Object.entries(parsed).map(([key, value]) => [String(key), Boolean(value)]),
    )
  } catch {
    return {}
  }
}

const persistExpandedAccountMap = (value) => {
  try {
    localStorage.setItem(POSITION_ACCOUNT_EXPANDED_STORAGE_KEY, JSON.stringify(value || {}))
  } catch {
    // ignore localStorage persistence failures
  }
}

const collectVisibleExpandedAccountIds = () => {
  const ids = []
  const appendItems = (items) => {
    for (const item of Array.isArray(items) ? items : []) {
      const accountId = String(item?.account_id || '').trim()
      if (!accountId || ids.includes(accountId)) continue
      ids.push(accountId)
    }
  }

  appendItems(
    (Array.isArray(runtimeSummary.value?.items) ? runtimeSummary.value.items : []).filter(
      (item) => !isPredictionMarketAccountItem(item),
    ),
  )
  if (predictionMarketEnabled.value) {
    appendItems(pmRuntimeSummary.value?.items)
  }
  return ids
}

const syncExpandedAccounts = () => {
  const currentIds = collectVisibleExpandedAccountIds()
  const nextMap = {}
  for (const accountId of currentIds) {
    if (Object.prototype.hasOwnProperty.call(expandedAccountMap.value, accountId)) {
      nextMap[accountId] = Boolean(expandedAccountMap.value[accountId])
      continue
    }
    nextMap[accountId] = true
  }

  if (!shouldPruneMissingAccountCache.value) {
    for (const [accountId, expanded] of Object.entries(expandedAccountMap.value)) {
      const normalizedAccountId = String(accountId || '').trim()
      if (!normalizedAccountId || Object.prototype.hasOwnProperty.call(nextMap, normalizedAccountId)) {
        continue
      }
      nextMap[normalizedAccountId] = Boolean(expanded)
    }
  }

  if (JSON.stringify(expandedAccountMap.value) === JSON.stringify(nextMap)) return
  expandedAccountMap.value = nextMap
  persistExpandedAccountMap(nextMap)
}

const buildActionKey = (accountId, marketType, action) => `${accountId}::${marketType}::${action}`

const setActioning = (accountId, marketType, action, value) => {
  const key = buildActionKey(accountId, marketType, action)
  actioningMap.value = {
    ...actioningMap.value,
    [key]: Boolean(value),
  }
}

const isActioning = (accountId, marketType, action) =>
  Boolean(actioningMap.value[buildActionKey(accountId, marketType, action)])

const isAccountExpanded = (accountId) => expandedAccountMap.value[String(accountId || '').trim()] !== false

const ensureAccountExpanded = (accountId) => {
  const normalizedAccountId = String(accountId || '').trim()
  if (!normalizedAccountId || isAccountExpanded(normalizedAccountId)) return
  expandedAccountMap.value = {
    ...expandedAccountMap.value,
    [normalizedAccountId]: true,
  }
}

const toggleAccountExpanded = (accountId) => {
  const key = String(accountId || '').trim()
  if (!key) return
  const nextMap = {
    ...expandedAccountMap.value,
    [key]: !isAccountExpanded(key),
  }
  expandedAccountMap.value = nextMap
  persistExpandedAccountMap(nextMap)
}

const clearDragGhost = () => {
  if (!dragGhostEl) return
  dragGhostEl.remove()
  dragGhostEl = null
}

const clearDragState = () => {
  draggingAccountId.value = ''
  dragOverAccountId.value = ''
  dragOverPlacement.value = 'before'
  accountDragWindowController.stop()
  stopViewportDragAutoScroll()
  clearDragGhost()
}

const createDragGhost = (sourceEl, anchor = null) => {
  clearDragGhost()
  const rect = sourceEl.getBoundingClientRect()
  const ghost = sourceEl.cloneNode(true)
  ghost.classList.add('settings-position-drag-ghost')
  ghost.style.position = 'fixed'
  ghost.style.top = '-9999px'
  ghost.style.left = '-9999px'
  ghost.style.width = `${Math.round(rect.width)}px`
  ghost.style.height = `${Math.round(rect.height)}px`
  ghost.style.pointerEvents = 'none'
  ghost.style.zIndex = '99999'
  document.body.appendChild(ghost)
  dragGhostEl = ghost
  const anchorX =
    Number.isFinite(anchor?.x) && anchor.x >= 0 ? Math.min(anchor.x, rect.width) : rect.width / 2
  const anchorY =
    Number.isFinite(anchor?.y) && anchor.y >= 0 ? Math.min(anchor.y, rect.height) : rect.height / 2
  return { ghost, rect, anchorX, anchorY }
}

const reorderAccountItems = (sourceAccountId, targetAccountId, placement = 'before') => {
  const sourceId = String(sourceAccountId || '').trim()
  const targetId = String(targetAccountId || '').trim()
  if (!sourceId || !targetId || sourceId === targetId) return

  const nextOrder = [...accountOrderIds.value]
  const fromIndex = nextOrder.indexOf(sourceId)
  if (fromIndex < 0) return

  const [movedId] = nextOrder.splice(fromIndex, 1)
  const targetIndex = nextOrder.indexOf(targetId)
  if (targetIndex < 0) return
  const insertIndex = placement === 'after' ? targetIndex + 1 : targetIndex
  nextOrder.splice(insertIndex, 0, movedId)
  accountOrderIds.value = nextOrder
  persistAccountOrderIds(nextOrder)
}

const handleAccountDragStart = (accountId, event) => {
  const key = String(accountId || '').trim()
  if (!key) return
  draggingAccountId.value = key
  dragOverAccountId.value = ''
  dragOverPlacement.value = 'before'
  accountDragWindowController.start()
  startViewportDragAutoScroll(event)
  if (event?.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.dropEffect = 'move'
    event.dataTransfer.setData('text/plain', key)
    const sourceEl = event.currentTarget
    if (sourceEl instanceof HTMLElement) {
      const rect = sourceEl.getBoundingClientRect()
      const { ghost, anchorX, anchorY } = createDragGhost(sourceEl, {
        x: Number(event?.clientX) - rect.left,
        y: Number(event?.clientY) - rect.top,
      })
      event.dataTransfer.setDragImage(ghost, anchorX, anchorY)
    }
  }
}

const resolveAccountDropTarget = (containerEl, clientY) => {
  return resolveLooseVerticalDropTarget({
    containerEl,
    itemSelector: '[data-account-id]',
    sourceId: draggingAccountId.value,
    clientY,
    getItemId: (element) => element?.dataset?.accountId,
  })
}

const updateAccountDropTarget = (clientY) => {
  const match = resolveAccountDropTarget(accountListRef.value, clientY)
  if (!match) return false
  dragOverAccountId.value = match.targetId
  dragOverPlacement.value = match.placement
  return true
}

const handleAccountsDragOver = (event) => {
  if (!draggingAccountId.value) return
  updateViewportDragAutoScroll(event)
  if (!updateAccountDropTarget(event.clientY)) return
  event.preventDefault()
  if (event?.dataTransfer) event.dataTransfer.dropEffect = 'move'
}

const handleAccountsDrop = (event) => {
  const sourceId =
    draggingAccountId.value ||
    String(event?.dataTransfer?.getData('text/plain') || '').trim()
  if (!sourceId) return

  const match = resolveAccountDropTarget(accountListRef.value, event.clientY)
  if (!match?.targetId) {
    clearDragState()
    return
  }

  event.preventDefault()
  reorderAccountItems(sourceId, match.targetId, match.placement)
  clearDragState()
}

function handleAccountWindowDragOver(event) {
  updateViewportDragAutoScroll(event)
  return updateAccountDropTarget(Number(event?.clientY))
}

function handleAccountWindowDrop(event) {
  if (!dragOverAccountId.value) updateAccountDropTarget(Number(event?.clientY))
  if (!dragOverAccountId.value) return false
  handleAccountsDrop(event)
  return true
}

const handleAccountDragEnd = () => {
  clearDragState()
}

const formatNumber = (value, fallback = '--') => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return fallback
  const text = numeric.toFixed(12).replace(/\.?0+$/, '')
  return text || '0'
}

const formatPrice = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0) return '--'
  const absValue = Math.abs(numeric)
  if (absValue === 0) return '0'
  const exponent = Math.floor(Math.log10(absValue))
  const decimals = Math.max(0, 5 - exponent)
  return Number(numeric.toFixed(decimals)).toString()
}

const padDateTimePart = (value) => String(value || 0).padStart(2, '0')

const formatTimestamp = (value) => {
  const parts = getDateTimePartsInAppTimeZone(value)
  if (!parts) return tGlobal('ui.app.text.settings_position_data_time_empty')
  return `${padDateTimePart(parts.month)}/${padDateTimePart(parts.day)} ${padDateTimePart(parts.hour)}:${padDateTimePart(parts.minute)}`
}

const formatPositionUpdatedText = (updatedAt, updatedScene) => {
  const base = formatTimestamp(updatedAt)
  const scene = resolveRuntimeSceneLabel(updatedScene)
  return scene ? `${base} ${scene}` : base
}

const pmAccountLabel = (accountItem) =>
  accountItem?.account_desc || accountItem?.account_id || 'Polymarket'

const formatDisplayAmount = (displayRow) => {
  if (displayRow?.isEarnPosition && displayRow?.amountText) return displayRow.amountText
  if (displayRow?.isAccountBalance && displayRow?.amountText) return displayRow.amountText
  const baseText = formatNumber(displayRow?.amount)
  if (!displayRow?.direction) return baseText
  if (baseText === '--') return baseText
  return displayRow.direction === 'SHORT' ? `-${baseText}` : `+${baseText}`
}

const readOptionalNumber = (value) => {
  if (value === null || value === undefined || value === '') return null
  const numeric = Number(value)
  return Number.isFinite(numeric) ? numeric : null
}

const formatFixedTwo = (value, fallback = '--') => {
  const numeric = readOptionalNumber(value)
  if (!Number.isFinite(numeric)) return fallback
  return numeric.toFixed(2)
}

const formatPlainNumber = (value, fallback = '--') => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return fallback
  return numeric.toLocaleString('en-US', {
    useGrouping: false,
    maximumFractionDigits: 18,
  })
}

const truncateSignificantDigits = (text, maxDigits = 10) => {
  const source = String(text || '')
  if (!source || source === '--') return source || '--'
  let result = ''
  let significantDigits = 0
  let seenNonZeroDigit = false
  for (const char of source) {
    if (!/\d/.test(char)) {
      result += char
      continue
    }
    const shouldCount = seenNonZeroDigit || char !== '0'
    if (shouldCount && significantDigits >= maxDigits) {
      return `${result}...`
    }
    result += char
    if (shouldCount) {
      seenNonZeroDigit = true
      significantDigits += 1
    }
  }
  return result
}

const formatSummaryAmount = (displayRow) => {
  if (displayRow?.isEarnPosition) {
    return displayRow.amountText || formatPlainNumber(displayRow?.amount)
  }
  if (displayRow?.isAccountBalance) {
    return displayRow.amountText || formatPlainNumber(displayRow?.amount)
  }
  if (!displayRow?.isSpot) return formatDisplayAmount(displayRow)
  return truncateSignificantDigits(formatPlainNumber(displayRow?.amount))
}

const normalizeEarnNature = (value) => {
  const normalized = String(value || '').trim().toUpperCase()
  return normalized === EARN_NATURE_LOCKED ? EARN_NATURE_LOCKED : 'FLEXIBLE'
}

const isOnchainEarnRow = (row) => String(row?.category || '').trim().toUpperCase() === 'ONCHAIN'

const buildAssetBalanceDisplayRows = (bucket, fallbackScene = '') => {
  const balances = Array.isArray(bucket?.asset_balances) ? bucket.asset_balances : []
  if (!balances.length) return []
  const exchange = String(bucket?.exchange || '').trim().toLowerCase()
  const account = String(bucket?.account || '').trim()
  const marketType = String(bucket?.market_type || '').trim().toUpperCase()
  const accountId = String(
    bucket?.account_id || (marketType === 'PM' ? account : (exchange && account ? `${exchange}/${account}` : '')),
  ).trim()

  return balances
    .map((balanceRow, index) => {
      const asset = String(balanceRow?.asset || '').trim().toUpperCase()
      const isValueUnit = isHoldingValueUnit(asset, statsRuntimeSummary.value?.stablecoin_value_scope)
      const amount = Number(isValueUnit ? balanceRow.available_amount : balanceRow.total_amount)
      if (!asset || !Number.isFinite(amount) || amount === 0) return null
      const accountType = String(balanceRow?.account_type || '').trim()
      const amountText = String(
        isValueUnit ? balanceRow.available_amount_text : balanceRow.total_amount_text,
      ).trim()
      const canEditSpotAvg = marketType === 'SPOT'
        && !isValueUnit
      return {
        key: `asset-balance::${asset}::${accountType || index}`,
        rowId: `asset-balance::${exchange}::${account}::${asset}::${accountType || index}`,
        isAccountBalance: true,
        exchange,
        account,
        accountId,
        accountType,
        marketType,
        positionKey: `asset-balance::${asset}::${accountType || index}`,
        symbol: asset,
        displaySymbol: asset,
        titleText: asset,
        accountTypeLabel: String(balanceRow?.account_type_label || '').trim(),
        amount,
        amountText,
        avgPrice: readOptionalNumber(balanceRow?.avg_price),
        margin: null,
        showAvgPrice: canEditSpotAvg,
        showHoverDetails: canEditSpotAvg,
        showMarginDetail: false,
        isSpot: canEditSpotAvg,
        updatedAt: balanceRow?.updated_at,
        updatedScene: balanceRow?.updated_scene || fallbackScene,
        direction: '',
      }
    })
    .filter(Boolean)
}

const buildEarnDisplayRows = (bucket, fallbackScene = '') => {
  const earnPositions = Array.isArray(bucket?.earn_positions) ? bucket.earn_positions : []
  if (!earnPositions.length) return []
  const exchange = String(bucket?.exchange || '').trim().toLowerCase()
  const account = String(bucket?.account || '').trim()
  const accountId = exchange && account ? `${exchange}/${account}` : ''

  return earnPositions
    .filter((earnRow) => !isOnchainEarnRow(earnRow))
    .map((earnRow, index) => {
      const asset = String(earnRow?.asset || '').trim().toUpperCase()
      const amount = Number(earnRow?.amount ?? earnRow?.amount_text ?? 0)
      if (!asset || !Number.isFinite(amount) || amount === 0) return null
      const positionKey = String(earnRow?.position_key || '').trim() || `earn::${asset}::${index}`
      const displayName = String(earnRow?.display_name || '').trim()
      const accountTypeLabel = displayName || tGlobal('ui.app.text.settings_position_data_earn_label')
      const amountText = String(earnRow?.amount_text || '').trim() || formatPlainNumber(amount)
      const earnNature = normalizeEarnNature(earnRow?.earnNature || earnRow?.earn_nature)
      return {
        key: `earn-position::${positionKey}`,
        rowId: buildSpotAvgRowId(exchange, account, `earn-position::${positionKey}`),
        isEarnPosition: true,
        exchange,
        account,
        accountId,
        accountType: String(earnRow?.account_type || 'earn').trim(),
        marketType: 'SPOT',
        positionKey: `earn-position::${positionKey}`,
        symbol: asset,
        displaySymbol: asset,
        accountTypeLabel,
        earnNature,
        isEarnLocked: earnNature === EARN_NATURE_LOCKED,
        amount,
        amountText,
        avgPrice: null,
        margin: null,
        showAvgPrice: false,
        showHoverDetails: false,
        showMarginDetail: false,
        isSpot: false,
        updatedAt: earnRow?.updated_at,
        updatedScene: earnRow?.updated_scene || fallbackScene,
        direction: '',
      }
    })
    .filter(Boolean)
}

const formatDetailAmount = (displayRow) => formatDisplayAmount(displayRow)

const normalizeSpotAvgDraftText = (raw) =>
  String(raw ?? '')
    .replace(/[^\d.]/g, '')
    .replace(/(\..*)\./g, '$1')

const setSpotAvgInputRef = (rowId, el) => {
  if (!rowId) return
  if (el) {
    spotAvgInputRefs.set(rowId, el)
    return
  }
  spotAvgInputRefs.delete(rowId)
}

const unsetMapEntry = (targetRef, key) => {
  const normalizedKey = String(key || '').trim()
  if (!normalizedKey || !Object.prototype.hasOwnProperty.call(targetRef.value, normalizedKey)) return
  const next = { ...targetRef.value }
  delete next[normalizedKey]
  targetRef.value = next
}

const setMapEntry = (targetRef, key, value) => {
  const normalizedKey = String(key || '').trim()
  if (!normalizedKey) return
  targetRef.value = {
    ...targetRef.value,
    [normalizedKey]: value,
  }
}

const buildSpotAvgRowId = (exchange, account, positionKey) => {
  const normalizedExchange = String(exchange || '').trim().toLowerCase()
  const normalizedAccount = String(account || '').trim()
  const normalizedPositionKey = String(positionKey || '').trim()
  if (!normalizedExchange || !normalizedAccount || !normalizedPositionKey) return ''
  return `${normalizedExchange}/${normalizedAccount}::${normalizedPositionKey}`
}

const escapeDatasetSelector = (value) => {
  const text = String(value || '')
  if (typeof CSS !== 'undefined' && typeof CSS.escape === 'function') return CSS.escape(text)
  return text.replace(/["\\]/g, '\\$&')
}

const buildRuntimePositionFocusKey = (displayRow) => {
  const rawMarketType = String(displayRow?.marketType || '').trim().toUpperCase()
  const marketType = rawMarketType === 'FUTURES' ? 'PERP' : rawMarketType
  const symbol = marketType === 'PM'
    ? String(displayRow?.symbol || '').trim()
    : String(displayRow?.symbol || '').trim().toUpperCase()
  const parts = [
    String(displayRow?.exchange || '').trim().toLowerCase(),
    String(displayRow?.accountId || displayRow?.account || '').trim(),
    marketType,
    symbol,
  ]
  if (marketType === 'PERP' && !displayRow?.isAccountBalance) {
    parts.push(String(displayRow?.direction || '').trim().toUpperCase())
  }
  if (displayRow?.isAccountBalance) {
    parts.push('BALANCE')
    parts.push(String(displayRow?.accountType || '').trim())
  }
  if (displayRow?.isEarnPosition) {
    parts.push('EARN')
    parts.push(String(displayRow?.accountType || '').trim())
  }
  return parts.filter(Boolean).join('|')
}

const buildRuntimePositionFocusKeyWithMarketType = (
  displayRow,
  marketTypeOverride,
) => {
  const marketType = String(marketTypeOverride || '').trim().toUpperCase()
  if (!marketType) return ''
  const symbol =
    marketType === 'PM'
      ? String(displayRow?.symbol || '').trim()
      : String(displayRow?.symbol || '').trim().toUpperCase()
  const parts = [
    String(displayRow?.exchange || '').trim().toLowerCase(),
    String(displayRow?.accountId || displayRow?.account || '').trim(),
    marketType,
    symbol,
  ]
  if (marketType === 'FUTURES' || marketType === 'PERP') {
    parts.push(String(displayRow?.direction || '').trim().toUpperCase())
  }
  if (displayRow?.isAccountBalance) {
    parts.push('BALANCE')
    parts.push(String(displayRow?.accountType || '').trim())
  }
  if (displayRow?.isEarnPosition) {
    parts.push('EARN')
    parts.push(String(displayRow?.accountType || '').trim())
  }
  return parts.filter(Boolean).join('|')
}

const buildRuntimePositionFocusKeys = (displayRow) => {
  const rawMarketType = String(displayRow?.marketType || '').trim().toUpperCase()
  const keys = [buildRuntimePositionFocusKey(displayRow)]
  if (displayRow?.isAccountBalance) {
    keys.push(buildRuntimePositionFocusKeyWithMarketType(displayRow, rawMarketType === 'PM' ? 'PM' : 'SPOT'))
  } else if (displayRow?.isEarnPosition) {
    keys.push(buildRuntimePositionFocusKeyWithMarketType(displayRow, 'SPOT'))
  } else if (rawMarketType === 'FUTURES') {
    keys.push(buildRuntimePositionFocusKeyWithMarketType(displayRow, 'PERP'))
  }
  return [...new Set(keys.filter(Boolean))]
}

const isRuntimePositionJumpHighlighted = (displayRow) =>
  buildRuntimePositionFocusKeys(displayRow).includes(highlightedFocusKey.value)

const findRuntimePositionFocusElement = (focusKey) => {
  const normalized = String(focusKey || '').trim()
  if (!normalized) return null
  const targetSelector = `[data-position-focus-key="${escapeDatasetSelector(normalized)}"]`
  const directEl = document.querySelector(targetSelector)
  if (directEl instanceof HTMLElement) return directEl
  for (const el of document.querySelectorAll('[data-position-focus-keys]')) {
    const keys = String(el.getAttribute('data-position-focus-keys') || '').split('\n')
    if (keys.includes(normalized) && el instanceof HTMLElement) return el
  }
  return null
}

const readPendingJumpTarget = () => {
  if (typeof localStorage === 'undefined') return null
  try {
    const raw = localStorage.getItem(POSITION_DATA_TARGET_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (parsed?.highlightSpotAvg === true) return { highlightSpotAvg: true }
    const focusKey = String(parsed?.focusKey || '').trim()
    if (focusKey) return { focusKey }
    const accountIds = Array.isArray(parsed?.accountIds)
      ? parsed.accountIds.map((item) => String(item || '').trim()).filter(Boolean)
      : []
    const uniqueAccountIds = [...new Set(accountIds)]
    if (uniqueAccountIds.length) return { accountIds: uniqueAccountIds }
    return null
  } catch {
    return null
  }
}

const clearPendingJumpTarget = () => {
  pendingJumpTarget.value = null
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.removeItem(POSITION_DATA_TARGET_STORAGE_KEY)
  } catch {
    // ignore storage failures
  }
}

const clearPendingJumpRetryTimer = () => {
  if (pendingJumpRetryTimer === null) return
  clearTimeout(pendingJumpRetryTimer)
  pendingJumpRetryTimer = null
}

const syncPendingJumpTargetFromStorage = () => {
  const storedTarget = readPendingJumpTarget()
  if (hasPendingJumpTarget(storedTarget)) pendingJumpTarget.value = storedTarget
  return pendingJumpTarget.value
}

const hasPendingJumpTarget = (target) =>
  Boolean(target?.highlightSpotAvg || target?.focusKey || (Array.isArray(target?.accountIds) && target.accountIds.length))

const pendingJumpAccountIds = (target) => {
  if (Array.isArray(target?.accountIds) && target.accountIds.length) {
    return [...new Set(target.accountIds.map((item) => String(item || '').trim()).filter(Boolean))]
  }
  const focusAccountId = String(target?.focusKey || '').split('|')[1] || ''
  return focusAccountId ? [focusAccountId] : []
}

const isAccountItemMatchingFocusAccount = (item, focusAccountId) => {
  const focusId = String(focusAccountId || '').trim()
  if (!focusId) return false
  const accountId = String(item?.account_id || '').trim()
  const sourceAccountId = stripPmVisualAccountSuffix(item?.source_account_id || accountId)
  return accountId === focusId || sourceAccountId === focusId
}

const ensurePendingJumpTargetAccountExpanded = (target) => {
  const accountIds = pendingJumpAccountIds(target)
  if (!accountIds.length) return
  collectVisibleAccountOrderItems().forEach((item) => {
    if (accountIds.some((accountId) => isAccountItemMatchingFocusAccount(item, accountId))) {
      ensureAccountExpanded(item?.account_id)
    }
  })
}

const isAccountJumpHighlighted = (accountId) => highlightedAccountIds.value.includes(String(accountId || '').trim())

const findAccountJumpElements = (accountIds) => {
  const ids = Array.isArray(accountIds) ? accountIds.map((item) => String(item || '').trim()).filter(Boolean) : []
  if (!ids.length) return []
  const elements = []
  for (const id of ids) {
    const selector = `[data-account-id="${escapeDatasetSelector(id)}"]`
    const targetEl = document.querySelector(selector)
    if (targetEl instanceof HTMLElement) elements.push(targetEl)
  }
  return elements
}

const tryScrollToPendingJumpTarget = async () => {
  const target = syncPendingJumpTargetFromStorage()
  if (!hasPendingJumpTarget(target)) return false
  if (target.highlightSpotAvg) {
    highlightedSpotAvg.value = true
    clearPendingJumpTarget()
    pendingJumpRetryStartedAt = 0
    clearPendingJumpRetryTimer()
    return true
  }
  ensurePendingJumpTargetAccountExpanded(target)
  await nextTick()
  if (Array.isArray(target?.accountIds) && target.accountIds.length) {
    const targetEls = findAccountJumpElements(target.accountIds)
    if (!targetEls.length) return false
    highlightedAccountIds.value = target.accountIds
    await nextTick()
    const highlightedEls = findAccountJumpElements(target.accountIds).filter((el) =>
      el.classList.contains('is-jump-highlighted'),
    )
    if (!highlightedEls.length) return false
    highlightedEls[0].scrollIntoView({ behavior: 'smooth', block: 'center' })
    clearPendingJumpTarget()
    pendingJumpRetryStartedAt = 0
    clearPendingJumpRetryTimer()
    return true
  }
  const targetEl = findRuntimePositionFocusElement(target.focusKey)
  if (!(targetEl instanceof HTMLElement)) return false
  highlightedFocusKey.value = target.focusKey
  await nextTick()
  const highlightedEl = findRuntimePositionFocusElement(target.focusKey)
  if (!(highlightedEl instanceof HTMLElement)) return false
  if (!highlightedEl.classList.contains('is-jump-highlighted')) return false
  highlightedEl.scrollIntoView({ behavior: 'smooth', block: 'center' })
  clearPendingJumpTarget()
  pendingJumpRetryStartedAt = 0
  clearPendingJumpRetryTimer()
  return true
}

const requestPendingJumpTargetScroll = (resetWindow = false) => {
  const target = syncPendingJumpTargetFromStorage()
  if (!hasPendingJumpTarget(target)) return
  if (resetWindow || pendingJumpRetryStartedAt <= 0) {
    pendingJumpRetryStartedAt = Date.now()
  }
  clearPendingJumpRetryTimer()

  const attempt = async () => {
    const jumped = await tryScrollToPendingJumpTarget()
    if (jumped) return
    if (!hasPendingJumpTarget(pendingJumpTarget.value)) {
      pendingJumpRetryStartedAt = 0
      return
    }
    if (Date.now() - pendingJumpRetryStartedAt >= POSITION_DATA_JUMP_RETRY_TIMEOUT_MS) {
      pendingJumpRetryStartedAt = 0
      return
    }
    pendingJumpRetryTimer = setTimeout(attempt, POSITION_DATA_JUMP_RETRY_INTERVAL_MS)
  }

  void attempt()
}

const isSpotAvgEditing = (displayRow) => {
  const rowId = String(displayRow?.rowId || '').trim()
  return Boolean(rowId) && editingSpotAvgRowId.value === rowId
}

const isSpotAvgPending = (displayRow) => {
  const rowId = String(displayRow?.rowId || '').trim()
  return Boolean(rowId) && spotAvgPendingMap.value[rowId] === true
}

const readSpotAvgValue = (displayRow) => {
  const rowId = String(displayRow?.rowId || '').trim()
  if (rowId && Object.prototype.hasOwnProperty.call(spotAvgOptimisticMap.value, rowId)) {
    return readOptionalNumber(spotAvgOptimisticMap.value[rowId])
  }
  return readOptionalNumber(displayRow?.avgPrice)
}

const isSpotAvgEmpty = (displayRow) => readSpotAvgValue(displayRow) === null
const isSpotAvgJumpHighlighted = (displayRow) => highlightedSpotAvg.value && isSpotAvgEmpty(displayRow)

const formatSpotAvgValue = (value) => {
  const numeric = readOptionalNumber(value)
  if (numeric === null) return '--'
  if (numeric === 0) return '0'
  const absValue = Math.abs(numeric)
  if (!Number.isFinite(absValue) || absValue <= 0) return '--'
  const exponent = Math.floor(Math.log10(absValue))
  const decimals = Math.max(0, 5 - exponent)
  return Number(numeric.toFixed(decimals)).toString()
}

const formatDisplaySpotAvg = (displayRow) => formatSpotAvgValue(readSpotAvgValue(displayRow))

const formatSpotAvgDraftValue = (value) => {
  const numeric = readOptionalNumber(value)
  if (numeric === null) return ''
  return formatPlainNumber(numeric, '')
}

const parsedSpotAvgDraftValue = (rowId) => {
  const normalizedRowId = String(rowId || '').trim()
  if (!normalizedRowId) return null
  const text = normalizeSpotAvgDraftText(spotAvgDraftMap.value[normalizedRowId] ?? '').trim()
  if (!text) return null
  const numeric = Number.parseFloat(text)
  return Number.isFinite(numeric) && numeric >= 0 ? numeric : null
}

const isSpotAvgDraftClear = (rowId) => {
  const normalizedRowId = String(rowId || '').trim()
  if (!normalizedRowId) return false
  return !normalizeSpotAvgDraftText(spotAvgDraftMap.value[normalizedRowId] ?? '').trim()
}

const canConfirmSpotAvgEdit = (displayRow) => {
  const rowId = String(displayRow?.rowId || '').trim()
  if (!rowId || isSpotAvgPending(displayRow)) return false
  return isSpotAvgDraftClear(rowId) || parsedSpotAvgDraftValue(rowId) !== null
}

const clearSpotAvgSaveTimer = (rowId) => {
  const normalizedRowId = String(rowId || '').trim()
  if (!normalizedRowId) return
  const timerId = spotAvgSaveTimers.get(normalizedRowId)
  if (timerId !== undefined) {
    clearTimeout(timerId)
    spotAvgSaveTimers.delete(normalizedRowId)
  }
}

const clearSpotAvgDraft = (rowId) => {
  unsetMapEntry(spotAvgDraftMap, rowId)
}

const focusSpotAvgInput = async (rowId) => {
  await nextTick()
  const inputEl = spotAvgInputRefs.get(rowId)
  if (!(inputEl instanceof HTMLInputElement)) return
  inputEl.focus()
  inputEl.select()
}

const beginSpotAvgEdit = (displayRow) => {
  if (!displayRow?.isSpot || isSpotAvgPending(displayRow)) return
  const rowId = String(displayRow?.rowId || '').trim()
  if (!rowId) return
  if (editingSpotAvgRowId.value && editingSpotAvgRowId.value !== rowId) {
    clearSpotAvgDraft(editingSpotAvgRowId.value)
  }
  editingSpotAvgRowId.value = rowId
  setMapEntry(spotAvgDraftMap, rowId, formatSpotAvgDraftValue(readSpotAvgValue(displayRow)))
  void focusSpotAvgInput(rowId)
}

const cancelSpotAvgEdit = (displayRowOrRowId) => {
  const rowId =
    typeof displayRowOrRowId === 'string'
      ? String(displayRowOrRowId || '').trim()
      : String(displayRowOrRowId?.rowId || '').trim()
  if (!rowId) return
  if (editingSpotAvgRowId.value === rowId) {
    editingSpotAvgRowId.value = ''
  }
  clearSpotAvgDraft(rowId)
}

const handleSpotAvgDraftInput = (displayRow, event) => {
  const rowId = String(displayRow?.rowId || '').trim()
  if (!rowId) return
  setMapEntry(spotAvgDraftMap, rowId, normalizeSpotAvgDraftText(event?.target?.value))
}

const handleSpotAvgDraftEscape = (displayRow) => {
  if (!isSpotAvgEditing(displayRow)) return
  cancelSpotAvgEdit(displayRow)
}

const handleSpotAvgSaveTimeout = (displayRow, requestSeq) => {
  const rowId = String(displayRow?.rowId || '').trim()
  if (!rowId || spotAvgRequestSeqMap.get(rowId) !== requestSeq) return
  clearSpotAvgSaveTimer(rowId)
  setMapEntry(spotAvgTimedOutSeqMap, rowId, requestSeq)
  unsetMapEntry(spotAvgPendingMap, rowId)
  unsetMapEntry(spotAvgOptimisticMap, rowId)
  localErrorText.value = tGlobal('ui.app.text.settings_position_data_avg_price_save_timeout')
}

const syncSpotAvgRuntimeAfterSave = async (displayRow, requestSeq) => {
  const rowId = String(displayRow?.rowId || '').trim()
  try {
    await loadRuntimeSummary({ silent: true })
  } catch {
    // 运行态同步失败时保留乐观值，等待下一轮轮询自然收敛。
  } finally {
    if (spotAvgRequestSeqMap.get(rowId) !== requestSeq) return
    unsetMapEntry(spotAvgOptimisticMap, rowId)
  }
}

const confirmSpotAvgEdit = async (displayRow) => {
  if (!displayRow?.isSpot || !isSpotAvgEditing(displayRow) || isSpotAvgPending(displayRow)) return
  const rowId = String(displayRow?.rowId || '').trim()
  const clearDraft = isSpotAvgDraftClear(rowId)
  const nextAvgPrice = clearDraft ? null : parsedSpotAvgDraftValue(rowId)
  if (!rowId || (!clearDraft && nextAvgPrice === null)) return

  const requestSeq = Number(spotAvgRequestSeqMap.get(rowId) || 0) + 1
  spotAvgRequestSeqMap.set(rowId, requestSeq)
  unsetMapEntry(spotAvgTimedOutSeqMap, rowId)
  editingSpotAvgRowId.value = ''
  clearSpotAvgDraft(rowId)
  setMapEntry(spotAvgOptimisticMap, rowId, nextAvgPrice)
  setMapEntry(spotAvgPendingMap, rowId, true)
  localErrorText.value = ''
  clearSpotAvgSaveTimer(rowId)
  spotAvgSaveTimers.set(
    rowId,
    setTimeout(() => handleSpotAvgSaveTimeout(displayRow, requestSeq), POSITION_SPOT_AVG_SAVE_TIMEOUT_MS),
  )

  try {
    await api.post('/positions/runtime/spot-avg-price', {
      exchange: displayRow.exchange,
      account: displayRow.account,
      symbol: displayRow.symbol,
      ...(clearDraft ? { clear_avg_price: true } : { avg_price: nextAvgPrice }),
    })
    if (spotAvgRequestSeqMap.get(rowId) !== requestSeq) return
    clearSpotAvgSaveTimer(rowId)
    const timedOutSeq = spotAvgTimedOutSeqMap.value[rowId]
    unsetMapEntry(spotAvgTimedOutSeqMap, rowId)
    unsetMapEntry(spotAvgPendingMap, rowId)
    if (timedOutSeq === requestSeq) {
      void loadRuntimeSummary({ silent: true })
      return
    }
    void syncSpotAvgRuntimeAfterSave(displayRow, requestSeq)
  } catch (error) {
    if (spotAvgRequestSeqMap.get(rowId) !== requestSeq) return
    clearSpotAvgSaveTimer(rowId)
    unsetMapEntry(spotAvgTimedOutSeqMap, rowId)
    unsetMapEntry(spotAvgPendingMap, rowId)
    unsetMapEntry(spotAvgOptimisticMap, rowId)
    localErrorText.value = tGlobal('ui.app.text.settings_position_data_avg_price_save_failed_param0', {
      p0: error?.response?.data?.detail || error?.message || '-',
    })
  }
}

const marketTitleKey = (marketType) =>
  marketType === 'FUTURES'
    ? 'ui.app.text.settings_position_data_market_futures'
    : 'ui.app.text.settings_position_data_market_spot'

const marketAccountNoteKey = (exchange, marketType) => {
  if (marketType !== 'SPOT') return ''
  return {
    okx: 'ui.app.text.settings_position_data_okx_trading_note',
    bybit: 'ui.app.text.settings_position_data_bybit_unified_note',
  }[exchange] || ''
}

const bucketClientStatusKey = (bucket) => {
  const status = String(bucket?.client_status || '').trim().toUpperCase()
  if (status === 'CONNECTED') return 'ui.app.text.settings_position_data_client_connected'
  if (status === 'CONNECTING') return 'ui.app.text.settings_position_data_client_connecting'
  if (status === 'RECONNECTING') return 'ui.app.text.settings_position_data_client_reconnecting'
  if (status === 'ERROR') return 'ui.app.text.settings_position_data_client_error'
  return 'ui.app.text.settings_position_data_client_disconnected'
}

const bucketClientTooltipKey = (bucket) => {
  const status = String(bucket?.client_status || '').trim().toUpperCase()
  if (status === 'CONNECTED') return 'ui.app.text.settings_position_data_client_connected_tooltip'
  if (status === 'CONNECTING') return 'ui.app.text.settings_position_data_client_connecting_tooltip'
  if (status === 'RECONNECTING') return 'ui.app.text.settings_position_data_client_reconnecting_tooltip'
  if (status === 'ERROR') return 'ui.app.text.settings_position_data_client_error_tooltip'
  return 'ui.app.text.settings_position_data_client_disconnected_tooltip'
}

const bucketClientToneClass = (bucket) => {
  const status = String(bucket?.client_status || '').trim().toUpperCase()
  if (status === 'CONNECTED') return 'is-success'
  if (status === 'ERROR') return 'is-danger'
  if (status === 'CONNECTING' || status === 'RECONNECTING') return 'is-warn'
  return 'is-muted'
}

const bucketInlineRefreshState = (bucket) => {
  if (bucket?.refresh_in_flight) {
    return {
      labelKey: 'ui.app.text.settings_position_data_refreshing',
      tooltipKey: 'ui.app.text.settings_position_data_refreshing_tooltip',
      toneClass: 'is-warn',
    }
  }
  if (String(bucket?.refresh_status || '').trim().toUpperCase() === 'ERROR') {
    return {
      labelKey: 'ui.app.text.settings_position_data_refresh_failed',
      tooltipKey: 'ui.app.text.settings_position_data_refresh_failed_tooltip',
      toneClass: 'is-danger',
    }
  }
  return null
}

const isBucketBusy = (bucket) => Boolean(bucket?.refresh_in_flight || bucket?.is_busy)
const isBucketConnected = (bucket) => Boolean(bucket?.client_connected)

const hasVisibleAvgPrice = (value) => {
  const numeric = Number(value)
  return Number.isFinite(numeric) && numeric > 0
}

const loadPmRuntimeSummary = async ({ silent = false } = {}) => {
  if (!silent) pmRuntimeLoading.value = true
  pmRuntimeErrorText.value = ''
  try {
    const res = await api.get('/pm/positions/runtime')
    pmRuntimeSummary.value = res.data || { items: [], updated_at: '' }
    pmRuntimeLoaded.value = true
  } catch (error) {
    pmRuntimeErrorText.value = error?.response?.data?.detail || error?.message || ''
  } finally {
    if (!silent) pmRuntimeLoading.value = false
  }
}

const runPmBucketAction = async (accountItem, action) => {
  const bucket = normalizePmBucket(accountItem)
  const accountId = accountItem?.account_id || ''
  const exchange = String(bucket?.exchange || accountItem?.exchange || 'polymarket').trim().toLowerCase()
  const sourceAccountId = stripPmVisualAccountSuffix(accountItem?.source_account_id || accountId)
  const account = String(accountItem?.account || sourceAccountId.split('/')[1] || sourceAccountId).trim()
  if (!bucket || !accountId || !account) return

  setActioning(accountId, 'PM', action, true)
  try {
    await api.post(`/positions/runtime/${action}`, null, {
      params: {
        exchange,
        account,
        market_type: 'PM',
      },
    })
    await loadPmRuntimeSummary({ silent: true })
  } catch (error) {
    console.error(
      tGlobal('ui.app.text.settings_position_data_action_failed_param0', { p0: error?.message || '-' }),
      error,
    )
    localErrorText.value = tGlobal('ui.app.text.settings_position_data_action_failed_param0', {
      p0: error?.response?.data?.detail || error?.message || '-',
    })
  } finally {
    setActioning(accountId, 'PM', action, false)
  }
}

const resolveConnectionAction = (bucket) => {
  if (bucket?.client_connected) {
    return {
      action: 'disconnect',
      endpoint: '/positions/runtime/disconnect',
      tooltipKey: 'ui.app.text.settings_position_data_disconnect_tooltip',
    }
  }
  return {
    action: 'connect',
    endpoint: '/positions/runtime/connect',
    tooltipKey: 'ui.app.text.settings_position_data_connect_tooltip',
  }
}

const getDisplayRowNotional = (displayRow) => {
  const amount = Math.abs(Number(displayRow?.amount || 0))
  const avgPrice = Number(displayRow?.avgPrice || 0)
  if (!Number.isFinite(amount) || amount <= 0) return 0
  if (!Number.isFinite(avgPrice) || avgPrice <= 0) return 0
  return amount * avgPrice
}

const formatFuturesDisplaySymbol = (value) => {
  const text = String(value || '').trim()
  if (!text) return '--'
  return text.replace('/', '-')
}

const buildDisplayRows = (bucket) => {
  if (!bucket) return []
  const connected = isBucketConnected(bucket)
  const rows = []
  const sourcePositions = connected && Array.isArray(bucket?.positions) ? bucket.positions : []
  const positions = ['okx', 'gateio'].includes(bucket?.exchange) && bucket?.market_type === 'FUTURES'
    ? sourcePositions.flatMap((row) => Object.entries(row.margin_modes || {}).map(([mode, detail]) => ({ ...row, ...detail, marginMode: mode, position_key: `${row.position_key}::${mode}` })))
    : sourcePositions
  const fallbackScene = String(bucket?.last_refresh_scene || bucket?.client_last_scene || '').trim()
  const exchange = String(bucket?.exchange || '').trim().toLowerCase()
  const account = String(bucket?.account || '').trim()
  const accountId = exchange && account ? `${exchange}/${account}` : ''
  const balanceRows = connected
    ? buildAssetBalanceDisplayRows(bucket, fallbackScene)
      .filter((row) => isHoldingValueUnit(row.symbol, statsRuntimeSummary.value?.stablecoin_value_scope)
        === (bucket.market_type === 'FUTURES'))
    : []
  for (const positionRow of positions) {
    if (bucket?.market_type === 'FUTURES') {
      if (Number(positionRow.long || 0) > 0) {
        rows.push({
          key: `${positionRow.position_key}::LONG`,
          rowId: buildSpotAvgRowId(exchange, account, `${positionRow.position_key}::LONG`),
          exchange,
          account,
          accountId,
          marketType: 'FUTURES',
          positionKey: `${positionRow.position_key}::LONG`,
          symbol: positionRow.symbol,
          displaySymbol: formatFuturesDisplaySymbol(positionRow.display_symbol),
          amount: positionRow.long,
          marginMode: positionRow.marginMode,
          avgPrice: readOptionalNumber(positionRow.long_entry),
          margin: readOptionalNumber(positionRow.long_margin),
          showAvgPrice: hasVisibleAvgPrice(positionRow.long_entry),
          showHoverDetails: true,
          showMarginDetail: true,
          isSpot: false,
          updatedAt: positionRow.updated_at,
          updatedScene: positionRow.updated_scene || fallbackScene,
          direction: 'LONG',
        })
      }
      if (Number(positionRow.short || 0) > 0) {
        rows.push({
          key: `${positionRow.position_key}::SHORT`,
          rowId: buildSpotAvgRowId(exchange, account, `${positionRow.position_key}::SHORT`),
          exchange,
          account,
          accountId,
          marketType: 'FUTURES',
          positionKey: `${positionRow.position_key}::SHORT`,
          symbol: positionRow.symbol,
          displaySymbol: formatFuturesDisplaySymbol(positionRow.display_symbol),
          amount: positionRow.short,
          marginMode: positionRow.marginMode,
          avgPrice: readOptionalNumber(positionRow.short_entry),
          margin: readOptionalNumber(positionRow.short_margin),
          showAvgPrice: hasVisibleAvgPrice(positionRow.short_entry),
          showHoverDetails: true,
          showMarginDetail: true,
          isSpot: false,
          updatedAt: positionRow.updated_at,
          updatedScene: positionRow.updated_scene || fallbackScene,
          direction: 'SHORT',
        })
      }
      continue
    }

    rows.push({
      key: positionRow.position_key,
      rowId: buildSpotAvgRowId(exchange, account, positionRow.position_key),
      exchange,
      account,
      accountId,
      marketType: 'SPOT',
      positionKey: positionRow.position_key,
      accountTypeLabel: bucket.position_data_uses_separate_cache
        ? tGlobal('ui.app.text.settings_position_data_funding_label')
        : '',
      symbol: positionRow.symbol,
      displaySymbol: positionRow.display_symbol,
      amount: positionRow.long,
      avgPrice: readOptionalNumber(positionRow.avg_price),
      margin: null,
      showAvgPrice: true,
      showHoverDetails: true,
      showMarginDetail: false,
      isSpot: true,
      updatedAt: positionRow.updated_at,
      updatedScene: positionRow.updated_scene || fallbackScene,
      direction: '',
    })
  }
  if (bucket?.market_type === 'FUTURES') {
    rows.sort((left, right) => {
      const valueDiff = getDisplayRowNotional(right) - getDisplayRowNotional(left)
      if (Math.abs(valueDiff) > 1e-8) return valueDiff
      return String(left?.displaySymbol || '').localeCompare(String(right?.displaySymbol || ''))
    })
    return rows.concat(balanceRows)
  }
  if (bucket?.market_type === 'SPOT') {
    rows.sort((left, right) =>
      Number(isHoldingValueUnit(left.symbol, statsRuntimeSummary.value?.stablecoin_value_scope))
      - Number(isHoldingValueUnit(right.symbol, statsRuntimeSummary.value?.stablecoin_value_scope)),
    )
    const earnRows = connected ? buildEarnDisplayRows(bucket, fallbackScene) : []
    earnRows.sort((left, right) => Number(left.isEarnLocked) - Number(right.isEarnLocked))
    return balanceRows.concat(rows, earnRows)
  }
  return rows
}

watch(
  [accountItems, pmAccountItems, runtimeLoading, pmRuntimeLoading],
  () => {
    syncPendingJumpTargetFromStorage()
    if (!pendingJumpTarget.value) return
    if (runtimeLoading.value || pmRuntimeLoading.value) return
    requestPendingJumpTargetScroll()
  },
  { deep: true },
)

const syncRuntimeDerivedState = () => {
  syncExpandedAccounts()
  syncAccountOrder(collectVisibleAccountOrderItems())
  if (!runtimeErrorText.value) localErrorText.value = ''
}

const syncRefreshIntervalDraft = () => {
  if (refreshIntervalSaving.value) return
  if (refreshIntervalFocused.value) return
  if (isRefreshIntervalDirty.value) return
  refreshIntervalDraft.value = formatPositionRefreshIntervalDraftValue(
    runtimeRefreshIntervalMinutes.value,
  )
}

const attachRuntimePolling = async () => {
  if (runtimePollingAttached.value) return
  runtimePollingAttached.value = true
  await retainStatsPolling()
  await retainRuntimePolling()
  await loadPmRuntimeSummary({ silent: true })
  syncRuntimeDerivedState()
}

const detachRuntimePolling = () => {
  if (!runtimePollingAttached.value) return
  runtimePollingAttached.value = false
  releaseStatsPolling()
  releaseRuntimePolling()
}

watch(
  () => runtimeSummary.value?.updated_at,
  () => {
    syncRuntimeDerivedState()
    syncRefreshIntervalDraft()
    void loadPmRuntimeSummary({ silent: true })
  },
)

watch(
  () => pmRuntimeSummary.value?.updated_at,
  () => {
    syncRuntimeDerivedState()
  },
)

watch(
  runtimeRefreshIntervalMinutes,
  () => {
    syncRefreshIntervalDraft()
  },
  { immediate: true },
)

const handleRefreshIntervalInput = (event) => {
  refreshIntervalDraft.value = normalizeRefreshIntervalText(event?.target?.value)
}

const handleRefreshIntervalFocus = () => {
  refreshIntervalFocused.value = true
}

const handleRefreshIntervalBlur = () => {
  refreshIntervalFocused.value = false
}

const saveRefreshInterval = async () => {
  if (!canSaveRefreshInterval.value) return
  refreshIntervalSaving.value = true
  localErrorText.value = ''
  const submittedDraft = refreshIntervalDraft.value
  try {
    const summary = await updateRuntimeSettings({
      refreshIntervalMinutes: parsedRefreshIntervalMinutes.value,
    })
    const nextMinutes = Number.parseInt(summary?.refresh_interval_minutes, 10)
    if (refreshIntervalDraft.value === submittedDraft) {
      refreshIntervalDraft.value = formatPositionRefreshIntervalDraftValue(
        Number.isFinite(nextMinutes) && nextMinutes > 0
          ? nextMinutes
          : parsedRefreshIntervalMinutes.value,
      )
    }
  } catch (error) {
    if (refreshIntervalDraft.value === submittedDraft) {
      localErrorText.value = tGlobal('ui.app.text.settings_position_data_interval_save_failed_param0', {
        p0: error?.message || '-',
      })
    }
  } finally {
    refreshIntervalSaving.value = false
  }
}

const runBucketAction = async (accountItem, marketType, action) => {
  const accountId = accountItem?.account_id || ''
  if (!accountId) return

  setActioning(accountId, marketType, action, true)
  try {
    await requestRuntimeBucketAction(action, accountItem.account_id, marketType)
    syncRuntimeDerivedState()
  } catch (error) {
    console.error(
      tGlobal('ui.app.text.settings_position_data_action_failed_param0', { p0: error?.message || '-' }),
      error,
    )
    localErrorText.value = tGlobal('ui.app.text.settings_position_data_action_failed_param0', {
      p0: error?.message || '-',
    })
  } finally {
    setActioning(accountId, marketType, action, false)
  }
}

const clearSpotAvgSaveRuntime = () => {
  spotAvgSaveTimers.forEach((timerId) => clearTimeout(timerId))
  spotAvgSaveTimers.clear()
  spotAvgInputRefs.clear()
}

onMounted(() => {
  syncPendingJumpTargetFromStorage()
  return loadPmRuntimeSummary({ silent: true })
})

onActivated(() => {
  syncPendingJumpTargetFromStorage()
  const initialization = attachRuntimePolling()
  requestPendingJumpTargetScroll(true)
  return initialization
})

onDeactivated(() => {
  highlightedSpotAvg.value = false
  highlightedFocusKey.value = ''
  highlightedAccountIds.value = []
  clearPendingJumpRetryTimer()
  clearDragState()
  detachRuntimePolling()
})

onBeforeUnmount(() => {
  highlightedSpotAvg.value = false
  highlightedFocusKey.value = ''
  highlightedAccountIds.value = []
  clearPendingJumpRetryTimer()
  clearDragState()
  detachRuntimePolling()
  clearSpotAvgSaveRuntime()
})
</script>

<template>
  <div class="settings-position">
    <section class="trade-panel settings-position__summary">
      <div class="premium-setting-title-row">
        <div class="settings-position__summary-title">
          {{ $t('ui.app.text.settings_section_position_data_title') }}
        </div>
        <InfoIcon width="420px" align="right">
          <div class="tt-desc premium-setting-tooltip-text">
            {{ $t('ui.app.text.settings_position_data_page_intro') }}
          </div>
        </InfoIcon>
      </div>
      <div class="settings-position__summary-controls settings-compact-control-row">
        <label class="settings-position__summary-control-label settings-compact-control-label">
          {{ $t('ui.app.text.settings_position_data_refresh_interval_label') }}
        </label>
        <div class="input-wrapper suffix-input settings-inline-input-shell settings-position__summary-input settings-compact-control-input">
          <input
            autocomplete="off"
            type="text"
            class="no-border"
            :value="refreshIntervalDraft"
            :placeholder="positionRefreshIntervalPlaceholder"
            @input="handleRefreshIntervalInput"
            @focus="handleRefreshIntervalFocus"
            @blur="handleRefreshIntervalBlur"
          />
          <span class="suffix settings-inline-input-shell__suffix settings-position__summary-input-suffix">
            {{ $t('ui.app.text.settings_position_data_refresh_interval_suffix') }}
          </span>
        </div>
        <button
          type="button"
          class="settings-position__summary-save-btn settings-compact-control-save-btn"
          :disabled="!canSaveRefreshInterval"
          :data-settings-dirty="isRefreshIntervalDirty && !refreshIntervalSaving || undefined"
          @click="saveRefreshInterval"
        >
          {{ $t('ui.app.text.settings_position_data_save_button') }}
        </button>
      </div>
      <div v-if="errorText" class="settings-position__summary-error">
        {{ errorText }}
      </div>
    </section>

    <section v-if="runtimeLoading && !accountItems.length" class="trade-panel settings-position__loading">
      {{ $t('ui.app.text.settings_position_data_loading') }}
    </section>

    <div
      ref="accountListRef"
      class="settings-position__accounts"
      @dragover="handleAccountsDragOver"
      @drop="handleAccountsDrop"
    >
      <section
        v-for="pmAccountItem in predictionMarketEnabled ? pmAccountItems : []"
        :key="pmAccountItem.account_id"
        :data-account-id="pmAccountItem.account_id"
        :style="accountOrderStyle(pmAccountItem.account_id)"
        class="trade-panel settings-position__account settings-position__account--pm"
        :class="{
          'is-collapsed': !isAccountExpanded(pmAccountItem.account_id),
          'is-jump-highlighted': isAccountJumpHighlighted(pmAccountItem.account_id),
          'is-dragging': draggingAccountId === pmAccountItem.account_id,
          'has-drop-indicator-before':
            dragOverAccountId === pmAccountItem.account_id &&
            dragOverPlacement === 'before' &&
            draggingAccountId !== pmAccountItem.account_id,
          'has-drop-indicator-after':
            dragOverAccountId === pmAccountItem.account_id &&
            dragOverPlacement === 'after' &&
            draggingAccountId !== pmAccountItem.account_id,
        }"
      >
        <div class="settings-position__account-header">
          <div
            class="settings-position__account-toggle settings-position__account-toggle--pm"
            draggable="true"
            @dragstart="handleAccountDragStart(pmAccountItem.account_id, $event)"
            @dragend="handleAccountDragEnd"
          >
            <div class="settings-position__account-header-main">
              <span class="settings-position__account-title">
                {{ pmAccountLabel(pmAccountItem) }}
              </span>
              <span class="settings-position__account-subtitle">
                {{ pmAccountItem.source_account_id || pmAccountItem.account_id }}
              </span>
            </div>

            <div class="settings-position__market-actions settings-position__account-actions">
              <button
                type="button"
                class="settings-position__icon-btn"
                :title="$t(resolveConnectionAction(normalizePmBucket(pmAccountItem)).tooltipKey)"
                :aria-label="$t(resolveConnectionAction(normalizePmBucket(pmAccountItem)).tooltipKey)"
                :disabled="
                  isActioning(
                    pmAccountItem.account_id,
                    'PM',
                    resolveConnectionAction(normalizePmBucket(pmAccountItem)).action,
                  ) ||
                  isBucketBusy(normalizePmBucket(pmAccountItem))
                "
                @click="
                  runPmBucketAction(
                    pmAccountItem,
                    resolveConnectionAction(normalizePmBucket(pmAccountItem)).action,
                  )
                "
              >
                <svg
                  v-if="normalizePmBucket(pmAccountItem)?.client_connected"
                  viewBox="0 0 24 24"
                  fill="none"
                  class="settings-position__icon-btn-svg"
                >
                  <path
                    d="M16.949 14.121 19.071 12a5.008 5.008 0 0 0 0-7.071 5.006 5.006 0 0 0-7.071 0l-.707.707 1.414 1.414.707-.707a3.007 3.007 0 0 1 4.243 0 3.005 3.005 0 0 1 0 4.243l-2.122 2.121a2.723 2.723 0 0 1-.844.57L13.414 12l1.414-1.414-.707-.707a4.965 4.965 0 0 0-3.535-1.465c-.235 0-.464.032-.691.066L3.707 2.293 2.293 3.707l18 18 1.414-1.414-5.536-5.536c.277-.184.538-.396.778-.636zm-6.363 3.536a3.007 3.007 0 0 1-4.243 0 3.005 3.005 0 0 1 0-4.243l1.476-1.475-1.414-1.414L4.929 12a5.008 5.008 0 0 0 0 7.071 4.983 4.983 0 0 0 3.535 1.462A4.982 4.982 0 0 0 12 19.071l.707-.707-1.414-1.414-.707.707z"
                    fill="currentColor"
                  />
                </svg>
                <svg
                  v-else
                  viewBox="0 0 16 16"
                  fill="none"
                  class="settings-position__icon-btn-svg settings-position__icon-btn-svg--connect"
                >
                  <path
                    d="M7.05025 1.53553C8.03344 0.552348 9.36692 0 10.7574 0C13.6528 0 16 2.34721 16 5.24264C16 6.63308 15.4477 7.96656 14.4645 8.94975L12.4142 11L11 9.58579L13.0503 7.53553C13.6584 6.92742 14 6.10264 14 5.24264C14 3.45178 12.5482 2 10.7574 2C9.89736 2 9.07258 2.34163 8.46447 2.94975L6.41421 5L5 3.58579L7.05025 1.53553Z"
                    fill="currentColor"
                  />
                  <path
                    d="M7.53553 13.0503L9.58579 11L11 12.4142L8.94975 14.4645C7.96656 15.4477 6.63308 16 5.24264 16C2.34721 16 0 13.6528 0 10.7574C0 9.36693 0.552347 8.03344 1.53553 7.05025L3.58579 5L5 6.41421L2.94975 8.46447C2.34163 9.07258 2 9.89736 2 10.7574C2 12.5482 3.45178 14 5.24264 14C6.10264 14 6.92742 13.6584 7.53553 13.0503Z"
                    fill="currentColor"
                  />
                  <path
                    d="M5.70711 11.7071L11.7071 5.70711L10.2929 4.29289L4.29289 10.2929L5.70711 11.7071Z"
                    fill="currentColor"
                  />
                </svg>
              </button>

              <button
                v-if="isBucketConnected(normalizePmBucket(pmAccountItem))"
                type="button"
                class="settings-position__icon-btn"
                :title="$t('ui.app.text.settings_position_data_refresh_tooltip')"
                :aria-label="$t('ui.app.text.settings_position_data_refresh_tooltip')"
                :disabled="
                  isActioning(pmAccountItem.account_id, 'PM', 'refresh') ||
                  isBucketBusy(normalizePmBucket(pmAccountItem))
                "
                @click="runPmBucketAction(pmAccountItem, 'refresh')"
              >
                <svg viewBox="0 0 24 24" fill="none" class="settings-position__icon-btn-svg">
                  <path
                    d="M11 2L13 3.99545L12.9408 4.05474M13 18.0001L11 19.9108L11.0297 19.9417M12.9408 4.05474L11 6M12.9408 4.05474C12.6323 4.01859 12.3183 4 12 4C7.58172 4 4 7.58172 4 12C4 14.5264 5.17107 16.7793 7 18.2454M17 5.75463C18.8289 7.22075 20 9.47362 20 12C20 16.4183 16.4183 20 12 20C11.6716 20 11.3477 19.9802 11.0297 19.9417M13 22.0001L11.0297 19.9417"
                    stroke="currentColor"
                    stroke-width="2"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>

              <button
                type="button"
                class="settings-position__icon-btn settings-position__account-chevron-btn settings-position__account-chevron-btn--pm"
                :title="
                  isAccountExpanded(pmAccountItem.account_id)
                    ? $t('ui.app.text.settings_position_data_collapse')
                    : $t('ui.app.text.settings_position_data_expand')
                "
                :aria-label="
                  isAccountExpanded(pmAccountItem.account_id)
                    ? $t('ui.app.text.settings_position_data_collapse')
                    : $t('ui.app.text.settings_position_data_expand')
                "
                @click="toggleAccountExpanded(pmAccountItem.account_id)"
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  class="settings-position__account-chevron"
                  :class="{ 'is-collapsed': !isAccountExpanded(pmAccountItem.account_id) }"
                >
                  <path
                    d="M6 9l6 6 6-6"
                    stroke="currentColor"
                    stroke-width="2"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>
            </div>
          </div>
        </div>

        <div v-if="isAccountExpanded(pmAccountItem.account_id)" class="settings-position__account-body">
          <div
            v-if="normalizePmBucket(pmAccountItem)?.last_error"
            class="settings-position__market-meta"
          >
            <div class="settings-position__meta-row">
              <span class="settings-position__meta-label">
                {{ $t('ui.app.text.settings_position_data_last_error_label') }}
              </span>
              <span class="settings-position__meta-value settings-position__meta-value--error">
                {{ normalizePmBucket(pmAccountItem)?.last_error }}
              </span>
            </div>
          </div>

          <div
            v-if="buildPmDisplayRows(normalizePmBucket(pmAccountItem)).length"
            class="settings-position__position-list"
          >
            <article
              v-for="displayRow in buildPmDisplayRows(normalizePmBucket(pmAccountItem))"
              :key="displayRow.key"
              :data-position-focus-key="buildRuntimePositionFocusKey(displayRow)"
              :data-position-focus-keys="buildRuntimePositionFocusKeys(displayRow).join('\n')"
              class="settings-position__position-item settings-position__position-item--pm"
              :class="{ 'is-jump-highlighted jump-highlight-outline': isRuntimePositionJumpHighlighted(displayRow) }"
            >
              <div class="settings-position__position-top">
                <div
                  class="settings-position__symbol"
                  :class="[positionSymbolCategoryClass(displayRow), { 'settings-position__symbol--with-account-type': displayRow.accountTypeLabel }]"
                >
                  <SlotIconLock
                    v-if="displayRow.isEarnLocked"
                    class="settings-position__earn-lock-icon"
                    :locked="true"
                  />
                  <span
                    class="settings-position__copyable-title"
                    :class="{ 'is-copyable': displayRow.tokenId }"
                    :title="
                      displayRow.tokenId
                        ? $t(pmCopyTooltipKey(displayRow))
                        : displayRow.titleText
                    "
                    @click.stop="displayRow.tokenId && copyPredictionMarketTokenId(displayRow)"
                  >
                    {{ displayRow.titleText }}
                  </span>
                  <span v-if="displayRow.accountTypeLabel" class="settings-inline-sub-label">
                    {{ displayRow.accountTypeLabel }}
                  </span>
                </div>
                <div class="settings-position__updated-at">
                  {{ formatPositionUpdatedText(displayRow.updatedAt, displayRow.updatedScene) }}
                </div>
              </div>

              <div
                class="settings-position__position-line settings-position__position-line--pm"
                :class="{ 'settings-position__position-line--balance': (displayRow.isAccountBalance && !displayRow.isSpot) || displayRow.isEarnPosition }"
              >
                <template v-if="(displayRow.isAccountBalance && !displayRow.isSpot) || displayRow.isEarnPosition">
                  <span class="settings-position__pm-metric">
                    <span class="settings-position__line-label">
                      {{ $t('ui.app.text.settings_position_data_quantity_label') }}
                    </span>
                    <span
                      class="settings-position__line-value"
                      :class="{ 'settings-position__line-value--locked-earn': displayRow.isEarnLocked }"
                    >
                      {{ formatSummaryAmount(displayRow) }}
                    </span>
                  </span>
                </template>

                <template v-else>
                <span class="settings-position__pm-metric">
                  <span class="settings-position__line-label">
                    {{ $t('ui.app.text.settings_position_data_pm_outcome_label') }}
                  </span>
                  <span
                    class="settings-position__line-value settings-position__pm-outcome-value"
                    :class="displayRow.outcomeToneClass"
                  >
                    {{ displayRow.outcomeText }}
                  </span>
                </span>

                <span class="settings-position__pm-metric">
                  <span class="settings-position__line-label">
                    {{ $t('ui.app.text.settings_position_data_avg_price_label') }}
                  </span>
                  <span class="settings-position__line-value">
                    {{ displayRow.avgPriceText }}
                  </span>
                </span>

                <span class="settings-position__pm-metric">
                  <span class="settings-position__line-label">
                    {{ $t('ui.app.text.settings_position_data_pm_current_price_label') }}
                  </span>
                  <span class="settings-position__line-value settings-position__pm-value-inline">
                    <span>{{ displayRow.currentPriceMetric.valueText }}</span>
                    <span class="settings-position__change-badge" :class="displayRow.currentPriceMetric.toneClass">
                      {{ displayRow.currentPriceMetric.badgeText }}
                    </span>
                  </span>
                </span>

                <span class="settings-position__pm-metric">
                  <span class="settings-position__line-label">
                    {{ $t('ui.app.text.settings_position_data_pm_quantity_label') }}
                  </span>
                  <span class="settings-position__line-value">
                    {{ formatNumber(displayRow.amount) }}
                  </span>
                </span>

                <span class="settings-position__pm-metric">
                  <span class="settings-position__line-label">
                    {{ $t('ui.app.text.settings_position_data_pm_current_value_label') }}
                  </span>
                  <span class="settings-position__line-value settings-position__pm-value-inline">
                    <span>{{ displayRow.currentValueMetric.valueText }}</span>
                    <span class="settings-position__change-badge" :class="displayRow.currentValueMetric.toneClass">
                      {{ displayRow.currentValueMetric.badgeText }}
                    </span>
                  </span>
                </span>
                </template>
              </div>
            </article>
          </div>

          <div v-else class="settings-position__empty">
            {{ $t('ui.app.text.settings_position_data_no_positions') }}
          </div>
        </div>
      </section>

      <section
        v-for="accountItem in accountItems"
        :key="accountItem.account_id"
        :data-account-id="accountItem.account_id"
        :style="accountOrderStyle(accountItem.account_id)"
        class="trade-panel settings-position__account"
        :class="{
          'is-collapsed': !isAccountExpanded(accountItem.account_id),
          'is-jump-highlighted': isAccountJumpHighlighted(accountItem.account_id),
          'is-dragging': draggingAccountId === accountItem.account_id,
          'has-drop-indicator-before':
            dragOverAccountId === accountItem.account_id &&
            dragOverPlacement === 'before' &&
            draggingAccountId !== accountItem.account_id,
          'has-drop-indicator-after':
            dragOverAccountId === accountItem.account_id &&
            dragOverPlacement === 'after' &&
            draggingAccountId !== accountItem.account_id,
        }"
      >
      <div class="settings-position__account-header">
        <button
          type="button"
          class="settings-position__account-toggle"
          :aria-expanded="isAccountExpanded(accountItem.account_id)"
          draggable="true"
          @click="toggleAccountExpanded(accountItem.account_id)"
          @dragstart="handleAccountDragStart(accountItem.account_id, $event)"
          @dragend="handleAccountDragEnd"
        >
          <div class="settings-position__account-header-main">
            <span class="settings-position__account-title">
              {{ accountItem.account_desc || accountItem.account_id }}
            </span>
            <span class="settings-position__account-subtitle">
              {{ accountItem.account_id }}
            </span>
          </div>
          <svg
            viewBox="0 0 24 24"
            fill="none"
            class="settings-position__account-chevron"
            :class="{ 'is-collapsed': !isAccountExpanded(accountItem.account_id) }"
          >
            <path
              d="M6 9l6 6 6-6"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>
      </div>

      <div v-if="isAccountExpanded(accountItem.account_id)" class="settings-position__account-body">
        <div class="settings-position__market-grid">
        <section
          v-for="marketType in MARKET_ORDER"
          :key="marketType"
          class="settings-position__market"
        >
          <div class="settings-position__market-header">
            <div class="settings-position__market-header-main">
              <div class="settings-position__market-toolbar">
                <div class="settings-position__market-title">
                  {{ $t(marketTitleKey(marketType)) }}
                  <span
                    v-if="marketAccountNoteKey(accountItem.exchange, marketType)"
                    class="settings-position__market-account-note"
                  >
                    {{ $t(marketAccountNoteKey(accountItem.exchange, marketType)) }}
                  </span>
                </div>
                <span
                  class="settings-position__badge"
                  :class="bucketClientToneClass(accountItem.markets?.[marketType])"
                  :title="$t(bucketClientTooltipKey(accountItem.markets?.[marketType]))"
                >
                  {{ $t(bucketClientStatusKey(accountItem.markets?.[marketType])) }}
                </span>
                <span
                  v-if="bucketInlineRefreshState(accountItem.markets?.[marketType])"
                  class="settings-position__inline-state"
                  :class="bucketInlineRefreshState(accountItem.markets?.[marketType]).toneClass"
                  :title="$t(bucketInlineRefreshState(accountItem.markets?.[marketType]).tooltipKey)"
                >
                  {{ $t(bucketInlineRefreshState(accountItem.markets?.[marketType]).labelKey) }}
                </span>
              </div>
            </div>

            <div class="settings-position__market-actions">
              <button
                type="button"
                class="settings-position__icon-btn"
                :title="$t(resolveConnectionAction(accountItem.markets?.[marketType]).tooltipKey)"
                :aria-label="$t(resolveConnectionAction(accountItem.markets?.[marketType]).tooltipKey)"
                :disabled="
                  isActioning(
                    accountItem.account_id,
                    marketType,
                    resolveConnectionAction(accountItem.markets?.[marketType]).action,
                  ) ||
                  isBucketBusy(accountItem.markets?.[marketType])
                "
                @click="
                  runBucketAction(
                    accountItem,
                    marketType,
                    resolveConnectionAction(accountItem.markets?.[marketType]).action,
                  )
                "
              >
                <svg
                  v-if="accountItem.markets?.[marketType]?.client_connected"
                  viewBox="0 0 24 24"
                  fill="none"
                  class="settings-position__icon-btn-svg"
                >
                  <path
                    d="M16.949 14.121 19.071 12a5.008 5.008 0 0 0 0-7.071 5.006 5.006 0 0 0-7.071 0l-.707.707 1.414 1.414.707-.707a3.007 3.007 0 0 1 4.243 0 3.005 3.005 0 0 1 0 4.243l-2.122 2.121a2.723 2.723 0 0 1-.844.57L13.414 12l1.414-1.414-.707-.707a4.965 4.965 0 0 0-3.535-1.465c-.235 0-.464.032-.691.066L3.707 2.293 2.293 3.707l18 18 1.414-1.414-5.536-5.536c.277-.184.538-.396.778-.636zm-6.363 3.536a3.007 3.007 0 0 1-4.243 0 3.005 3.005 0 0 1 0-4.243l1.476-1.475-1.414-1.414L4.929 12a5.008 5.008 0 0 0 0 7.071 4.983 4.983 0 0 0 3.535 1.462A4.982 4.982 0 0 0 12 19.071l.707-.707-1.414-1.414-.707.707z"
                    fill="currentColor"
                  />
                </svg>
                <svg
                  v-else
                  viewBox="0 0 16 16"
                  fill="none"
                  class="settings-position__icon-btn-svg settings-position__icon-btn-svg--connect"
                >
                  <path
                    d="M7.05025 1.53553C8.03344 0.552348 9.36692 0 10.7574 0C13.6528 0 16 2.34721 16 5.24264C16 6.63308 15.4477 7.96656 14.4645 8.94975L12.4142 11L11 9.58579L13.0503 7.53553C13.6584 6.92742 14 6.10264 14 5.24264C14 3.45178 12.5482 2 10.7574 2C9.89736 2 9.07258 2.34163 8.46447 2.94975L6.41421 5L5 3.58579L7.05025 1.53553Z"
                    fill="currentColor"
                  />
                  <path
                    d="M7.53553 13.0503L9.58579 11L11 12.4142L8.94975 14.4645C7.96656 15.4477 6.63308 16 5.24264 16C2.34721 16 0 13.6528 0 10.7574C0 9.36693 0.552347 8.03344 1.53553 7.05025L3.58579 5L5 6.41421L2.94975 8.46447C2.34163 9.07258 2 9.89736 2 10.7574C2 12.5482 3.45178 14 5.24264 14C6.10264 14 6.92742 13.6584 7.53553 13.0503Z"
                    fill="currentColor"
                  />
                  <path
                    d="M5.70711 11.7071L11.7071 5.70711L10.2929 4.29289L4.29289 10.2929L5.70711 11.7071Z"
                    fill="currentColor"
                  />
                </svg>
              </button>
              <button
                v-if="isBucketConnected(accountItem.markets?.[marketType])"
                type="button"
                class="settings-position__icon-btn"
                :title="$t('ui.app.text.settings_position_data_refresh_tooltip')"
                :aria-label="$t('ui.app.text.settings_position_data_refresh_tooltip')"
                :disabled="
                  isActioning(accountItem.account_id, marketType, 'refresh') ||
                  isBucketBusy(accountItem.markets?.[marketType])
                "
                @click="runBucketAction(accountItem, marketType, 'refresh')"
              >
                <svg viewBox="0 0 24 24" fill="none" class="settings-position__icon-btn-svg">
                  <path
                    d="M11 2L13 3.99545L12.9408 4.05474M13 18.0001L11 19.9108L11.0297 19.9417M12.9408 4.05474L11 6M12.9408 4.05474C12.6323 4.01859 12.3183 4 12 4C7.58172 4 4 7.58172 4 12C4 14.5264 5.17107 16.7793 7 18.2454M17 5.75463C18.8289 7.22075 20 9.47362 20 12C20 16.4183 16.4183 20 12 20C11.6716 20 11.3477 19.9802 11.0297 19.9417M13 22.0001L11.0297 19.9417"
                    stroke="currentColor"
                    stroke-width="2"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>
            </div>
          </div>

          <div
            v-if="accountItem.markets?.[marketType]?.last_error"
            class="settings-position__market-meta"
          >
            <div class="settings-position__meta-row">
              <span class="settings-position__meta-label">
                {{ $t('ui.app.text.settings_position_data_last_error_label') }}
              </span>
              <span class="settings-position__meta-value settings-position__meta-value--error">
                {{ accountItem.markets?.[marketType]?.last_error }}
              </span>
            </div>
          </div>

          <div v-if="buildDisplayRows(accountItem.markets?.[marketType]).length" class="settings-position__position-list">
            <article
              v-for="displayRow in buildDisplayRows(accountItem.markets?.[marketType])"
              :key="displayRow.key"
              :data-position-focus-key="buildRuntimePositionFocusKey(displayRow)"
              :data-position-focus-keys="buildRuntimePositionFocusKeys(displayRow).join('\n')"
              class="settings-position__position-item"
              :class="{
                'is-jump-highlighted jump-highlight-outline': isRuntimePositionJumpHighlighted(displayRow),
                'has-hover-details': displayRow.showHoverDetails,
                'is-details-open': isSpotAvgEditing(displayRow),
              }"
            >
              <div class="settings-position__position-top">
                <div
                  class="settings-position__symbol"
                  :class="[positionSymbolCategoryClass(displayRow), { 'settings-position__symbol--with-account-type': displayRow.accountTypeLabel }]"
                >
                  <SlotIconLock
                    v-if="displayRow.isEarnLocked"
                    class="settings-position__earn-lock-icon"
                    :locked="true"
                  />
                  {{ displayRow.displaySymbol }}
                  <span v-if="displayRow.accountTypeLabel" class="settings-inline-sub-label">
                    {{ displayRow.accountTypeLabel }}
                  </span>
                </div>
                <div class="settings-position__updated-at">
                  {{ formatPositionUpdatedText(displayRow.updatedAt, displayRow.updatedScene) }}
                </div>
              </div>

              <div
                class="settings-position__position-line settings-position__position-line--summary"
                :class="{ 'settings-position__position-line--balance': (displayRow.isAccountBalance && !displayRow.isSpot) || displayRow.isEarnPosition }"
              >
                <template v-if="(displayRow.isAccountBalance && !displayRow.isSpot) || displayRow.isEarnPosition">
                  <span class="settings-position__line-metric settings-position__line-metric--left">
                    <span class="settings-position__line-label">
                      {{ $t('ui.app.text.settings_position_data_quantity_label') }}
                    </span>
                    <span
                      class="settings-position__line-value"
                      :class="{ 'settings-position__line-value--locked-earn': displayRow.isEarnLocked }"
                    >
                      {{ formatSummaryAmount(displayRow) }}
                    </span>
                  </span>
                </template>
                <template v-else>
                <template v-if="displayRow.isSpot">
                  <span class="settings-position__line-metric settings-position__line-metric--left settings-position__line-metric--spot-avg">
                    <span class="settings-position__line-label">
                      {{ $t('ui.app.text.settings_position_data_avg_price_label') }}
                    </span>
                    <span class="settings-position__line-value settings-position__line-value--spot-avg">
                      <span
                        class="settings-position__spot-avg-text"
                        :class="{ 'is-empty': isSpotAvgEmpty(displayRow) }"
                      >
                        {{ formatDisplaySpotAvg(displayRow) }}
                      </span>
                      <button
                        type="button"
                        class="settings-position__spot-avg-edit-btn add-slot-hint-anchor"
                        :class="{ 'has-spot-avg-jump-hint': isSpotAvgJumpHighlighted(displayRow) }"
                        :title="$t('ui.app.text.settings_position_data_avg_price_edit_tooltip')"
                        :aria-label="$t('ui.app.text.settings_position_data_avg_price_edit_tooltip')"
                        :disabled="isSpotAvgPending(displayRow)"
                        @click.stop="beginSpotAvgEdit(displayRow)"
                      >
                        <span v-if="isSpotAvgJumpHighlighted(displayRow)" class="exclamation-icon" aria-hidden="true">{{ $t('ui.app.text.jump_hint_indicator') }}</span>
                        ✎
                      </button>
                    </span>
                  </span>
                </template>
                <span v-else-if="displayRow.showAvgPrice" class="settings-position__line-metric settings-position__line-metric--left">
                  <span class="settings-position__line-label">
                    {{ $t('ui.app.text.settings_position_data_avg_price_label') }}
                  </span>
                  <span class="settings-position__line-value">
                    {{ formatPrice(displayRow.avgPrice) }}
                  </span>
                </span>
                <span v-else class="settings-position__line-metric settings-position__line-metric--left" aria-hidden="true">
                  <span class="settings-position__line-placeholder"></span>
                </span>
                <span class="settings-position__line-metric settings-position__line-metric--right">
                  <span class="settings-position__line-label">
                    {{ $t('ui.app.text.settings_position_data_quantity_label') }}
                  </span>
                  <span class="settings-position__line-value">
                    {{ formatSummaryAmount(displayRow) }}
                    <MarginModeLabel :mode="displayRow.marginMode" />
                  </span>
                </span>
                </template>
              </div>

              <div v-if="displayRow.showHoverDetails" class="settings-position__hover-details">
                <template v-if="displayRow.isSpot">
                  <div class="settings-position__detail-row settings-position__detail-row--spot-avg">
                    <span class="settings-position__line-label">
                      {{ $t('ui.app.text.settings_position_data_avg_price_label') }}
                    </span>
                    <span
                      v-if="!isSpotAvgEditing(displayRow)"
                      class="settings-position__line-value settings-position__line-value--spot-avg settings-position__line-value--spot-avg-detail"
                    >
                      <span
                        class="settings-position__spot-avg-text"
                        :class="{ 'is-empty': isSpotAvgEmpty(displayRow) }"
                      >
                        {{ formatDisplaySpotAvg(displayRow) }}
                      </span>
                      <button
                        type="button"
                        class="settings-position__spot-avg-edit-btn add-slot-hint-anchor"
                        :class="{ 'has-spot-avg-jump-hint': isSpotAvgJumpHighlighted(displayRow) }"
                        :title="$t('ui.app.text.settings_position_data_avg_price_edit_tooltip')"
                        :aria-label="$t('ui.app.text.settings_position_data_avg_price_edit_tooltip')"
                        :disabled="isSpotAvgPending(displayRow)"
                        @click.stop="beginSpotAvgEdit(displayRow)"
                      >
                        <span v-if="isSpotAvgJumpHighlighted(displayRow)" class="exclamation-icon" aria-hidden="true">{{ $t('ui.app.text.jump_hint_indicator') }}</span>
                        ✎
                      </button>
                    </span>
                    <div v-else class="settings-position__spot-avg-edit-inline">
                      <div class="input-wrapper suffix-input settings-inline-input-shell settings-position__spot-avg-input-shell">
                        <input
                          :ref="(el) => setSpotAvgInputRef(displayRow.rowId, el)"
                          :value="spotAvgDraftMap[displayRow.rowId] || ''"
                          type="text"
                          class="no-border settings-inline-input-control settings-position__spot-avg-input"
                          :placeholder="$t('ui.app.text.settings_position_data_avg_price_placeholder')"
                          inputmode="decimal"
                          autocomplete="off"
                          @input="handleSpotAvgDraftInput(displayRow, $event)"
                          @keydown.enter.prevent="confirmSpotAvgEdit(displayRow)"
                          @keydown.esc.stop.prevent="handleSpotAvgDraftEscape(displayRow)"
                        />
                      </div>
                      <button
                        type="button"
                        class="settings-position__spot-avg-edit-action settings-position__spot-avg-edit-action--confirm"
                        :title="$t('ui.app.text.settings_position_data_avg_price_confirm_tooltip')"
                        :aria-label="$t('ui.app.text.settings_position_data_avg_price_confirm_tooltip')"
                        :disabled="!canConfirmSpotAvgEdit(displayRow)"
                        @click.stop="confirmSpotAvgEdit(displayRow)"
                      >
                        <svg viewBox="0 0 18 18" aria-hidden="true">
                          <path d="M3.2 9.3 7.2 13.2 14.8 4.9"></path>
                        </svg>
                      </button>
                      <button
                        type="button"
                        class="settings-position__spot-avg-edit-action settings-position__spot-avg-edit-action--cancel"
                        :title="$t('ui.app.text.settings_position_data_avg_price_cancel_tooltip')"
                        :aria-label="$t('ui.app.text.settings_position_data_avg_price_cancel_tooltip')"
                        @click.stop="cancelSpotAvgEdit(displayRow)"
                      >
                        <svg viewBox="0 0 18 18" aria-hidden="true">
                          <path d="M4.6 4.6 13.4 13.4M13.4 4.6 4.6 13.4"></path>
                        </svg>
                      </button>
                    </div>
                  </div>
                  <div class="settings-position__detail-row">
                    <span class="settings-position__line-label">
                      {{ $t('ui.app.text.settings_position_data_quantity_label') }}
                    </span>
                    <span class="settings-position__line-value">
                      {{ formatDetailAmount(displayRow) }}
                    </span>
                  </div>
                </template>
                <template v-else>
                  <div class="settings-position__detail-row">
                    <span class="settings-position__line-label">
                      {{ $t('ui.app.text.settings_position_data_avg_price_label') }}
                    </span>
                    <span class="settings-position__line-value">
                      {{ formatPrice(displayRow.avgPrice) }}
                    </span>
                  </div>
                  <div class="settings-position__detail-row">
                    <span class="settings-position__line-label">
                      {{ $t('ui.app.text.settings_position_data_quantity_label') }}
                    </span>
                    <span class="settings-position__line-value">
                      {{ formatDetailAmount(displayRow) }}
                    </span>
                  </div>
                  <div v-if="displayRow.showMarginDetail" class="settings-position__detail-row">
                    <span class="settings-position__line-label">
                      {{ $t('ui.app.text.settings_position_data_margin_label') }}
                    </span>
                    <span class="settings-position__line-value">
                      {{ formatFixedTwo(displayRow.margin) }}
                    </span>
                  </div>
                </template>
              </div>
            </article>
          </div>

          <div v-else class="settings-position__empty">
            {{ $t('ui.app.text.settings_position_data_no_positions') }}
          </div>
        </section>
        </div>
      </div>
      </section>
    </div>

    <section
      v-if="
        !runtimeLoading &&
        !pmRuntimeLoading &&
        !accountItems.length &&
        !(predictionMarketEnabled && pmAccountItems.length)
      "
      class="trade-panel settings-position__empty-panel"
    >
      {{ $t('ui.app.text.settings_position_data_empty') }}
    </section>
  </div>
</template>

<style scoped>
.settings-position {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.settings-position__summary {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 18px 18px 16px;
}

.settings-position__summary-title {
  font-size: 18px;
  font-weight: 700;
  color: var(--text-primary);
}

.settings-position__summary-desc {
  font-size: 13px;
  line-height: 1.65;
  color: var(--text-secondary);
  white-space: pre-wrap;
}

.settings-position__summary-input {
  width: 108px;
  min-width: 108px;
}

.settings-position__summary-input :deep(input) {
  text-align: right;
  font-size: 12px;
  height: auto;
  line-height: 1.2;
}

.settings-position__summary-input-suffix {
  display: inline-flex;
  align-items: center;
  height: 100%;
  font-size: 11px;
  color: var(--text-secondary);
  margin-left: 4px;
  flex-shrink: 0;
}

.settings-position__summary-error {
  font-size: 12px;
  color: var(--accent-red);
}

.settings-position__loading,
.settings-position__empty-panel {
  padding: 18px;
  font-size: 13px;
  color: var(--text-secondary);
}

.settings-position__accounts {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.settings-position__account {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 14px;
  transition:
    border-color 0.2s ease,
    background-color 0.2s ease;
}

.settings-position__account.is-jump-highlighted {
  border-color: color-mix(in srgb, var(--accent-gold) 78%, var(--border-color));
  box-shadow:
    inset 0 0 0 1px color-mix(in srgb, var(--accent-gold) 88%, transparent),
    0 0 0 1px color-mix(in srgb, var(--accent-gold) 34%, transparent),
    0 0 18px color-mix(in srgb, var(--accent-gold) 20%, transparent);
}

.settings-position__account::after {
  content: '';
  position: absolute;
  left: 14px;
  right: 14px;
  height: 2px;
  border-radius: 999px;
  background: transparent;
  opacity: 0;
  pointer-events: none;
}

.settings-position__account.is-dragging {
  opacity: 0.28;
}

.settings-position__account.has-drop-indicator-before::after,
.settings-position__account.has-drop-indicator-after::after {
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
  opacity: 1;
}

.settings-position__account.has-drop-indicator-before::after {
  top: -1px;
}

.settings-position__account.has-drop-indicator-after::after {
  bottom: -1px;
}

.settings-position__account-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
}

.settings-position__account-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding: 0;
  background: none;
  border: none;
  outline: none;
  appearance: none;
  cursor: grab;
  text-align: left;
  color: inherit;
}

.settings-position__account-toggle--pm {
  min-height: 24px;
}

.settings-position__account-toggle--pm:active {
  cursor: grabbing;
}

.settings-position__account-toggle:active {
  cursor: grabbing;
}

.settings-position__account-header-main {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 5px;
  min-width: 0;
  min-height: 18px;
}

.settings-position__account-title {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.2;
  min-width: 0;
}

.settings-position__account-subtitle {
  font-size: 10px;
  color: var(--text-secondary);
  line-height: 1.2;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.settings-position__account-chevron {
  width: 14px;
  height: 14px;
  flex: 0 0 auto;
  color: var(--text-secondary);
  transition:
    color 0.2s ease,
    transform 0.2s ease;
}

.settings-position__account-header:hover .settings-position__account-chevron {
  color: var(--accent-gold);
}

.settings-position__account-header:hover .settings-position__account-title {
  color: var(--accent-gold);
}

.settings-position__account-chevron.is-collapsed {
  transform: rotate(-90deg);
}

.settings-position__account-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.settings-position__account-actions {
  flex: 0 0 auto;
}

.settings-position__account-chevron-btn {
  color: var(--text-secondary);
}

.settings-position__account-toggle--pm .settings-position__account-actions {
  align-items: center;
}

.settings-position__account-chevron-btn--pm {
  transform: translateX(4px);
}

.settings-position__market-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.settings-position__market {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  padding: 4px 9px 7px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--bg-input);
}

.settings-position__market-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 5px;
  flex-wrap: wrap;
  min-height: 18px;
}

.settings-position__market-header-main {
  display: flex;
  align-items: center;
  min-width: 0;
  flex: 1 1 auto;
}

.settings-position__market-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  min-width: 0;
}

.settings-position__market-title {
  display: inline-flex;
  align-items: center;
  min-height: 16px;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.1;
  color: var(--text-primary);
}

.settings-position__market-account-note {
  margin-left: 4px;
  color: var(--text-secondary);
  font-size: 10px;
  font-weight: 400;
}

.settings-position__badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0 6px;
  border-radius: 999px;
  font-size: 10px;
  line-height: 1.2;
  border: 1px solid transparent;
  min-height: 16px;
  box-sizing: border-box;
}

.settings-position__inline-state {
  display: inline-flex;
  align-items: center;
  font-size: 10px;
  line-height: 1.2;
  color: var(--text-secondary);
  white-space: nowrap;
  min-height: 16px;
}

.settings-position__inline-state.is-warn {
  color: var(--accent-gold);
}

.settings-position__inline-state.is-danger {
  color: var(--accent-red);
}

.settings-position__badge.is-success {
  color: var(--accent-green);
  border-color: color-mix(in srgb, var(--accent-green) 40%, transparent);
  background: color-mix(in srgb, var(--accent-green) 12%, transparent);
}

.settings-position__badge.is-danger {
  color: var(--accent-red);
  border-color: color-mix(in srgb, var(--accent-red) 40%, transparent);
  background: color-mix(in srgb, var(--accent-red) 12%, transparent);
}

.settings-position__badge.is-warn {
  color: var(--accent-gold);
  border-color: color-mix(in srgb, var(--accent-gold) 40%, transparent);
  background: color-mix(in srgb, var(--accent-gold) 12%, transparent);
}

.settings-position__badge.is-muted {
  color: var(--text-secondary);
  border-color: var(--border-color);
  background: var(--bg-card);
}

.settings-position__market-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  justify-content: flex-end;
  min-height: 24px;
}

.settings-position__icon-btn {
  padding: 0;
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: none;
  border: none;
  outline: none;
  appearance: none;
  border-radius: 6px;
  color: var(--text-primary);
  cursor: pointer;
  transition:
    color 0.2s ease,
    transform 0.2s ease;
}

.settings-position__icon-btn:hover:not(:disabled) {
  color: var(--accent-gold);
  transform: translateY(-1px);
}

.settings-position__icon-btn:disabled {
  opacity: 0.55;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

.settings-position__icon-btn-svg {
  width: 14px;
  height: 14px;
}

.settings-position__icon-btn-svg.settings-position__icon-btn-svg--connect {
  width: 10px;
  height: 10px;
}

.settings-position__market-meta {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.settings-position__meta-row {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  font-size: 11px;
}

.settings-position__meta-label {
  color: var(--text-secondary);
}

.settings-position__meta-value {
  text-align: right;
  color: var(--text-primary);
  word-break: break-word;
}

.settings-position__meta-value--error {
  color: var(--accent-red);
}

.settings-position__position-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.settings-position__position-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--bg-card);
  border: 1px solid var(--border-color);
}

.settings-position__position-item.is-jump-highlighted {
  border-color: var(--jump-highlight-border);
}

.settings-position__position-item--pm {
  background: var(--bg-card);
  border-color: var(--border-color);
}

.settings-position__position-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.settings-position__symbol {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-primary);
}

.settings-position__copyable-title {
  display: inline-flex;
  min-width: 0;
  transition:
    transform 0.14s ease,
    color 0.16s ease;
}

.settings-position__copyable-title.is-copyable {
  cursor: pointer;
}

.settings-position__copyable-title.is-copyable:hover {
  color: var(--accent-gold);
}

.settings-position__copyable-title.is-copyable:active {
  transform: translateY(1px);
}

.settings-position__symbol--with-account-type {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.settings-position__earn-lock-icon {
  width: 10px;
  height: 10px;
  flex: 0 0 auto;
  color: #c3b091;
}

.settings-position__symbol {
  color: var(--holding-color);
}

.settings-position__updated-at {
  flex: 0 0 auto;
  font-size: 9px;
  line-height: 1;
  color: var(--text-secondary);
  text-align: right;
}

.settings-position__position-line {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  align-items: center;
  font-size: 12px;
}

.settings-position__position-line--pm {
  grid-template-columns:
    minmax(0, 3fr)
    minmax(0, 3fr)
    minmax(0, 5fr)
    minmax(0, 3fr)
    minmax(0, 5fr);
  gap: 10px;
  align-items: start;
}

.settings-position__position-line--balance {
  grid-template-columns: minmax(0, 1fr);
}

.settings-position__line-metric {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.settings-position__line-metric--left {
  justify-content: flex-start;
}

.settings-position__line-metric--right {
  justify-content: flex-end;
}

.settings-position__line-label {
  color: var(--text-secondary);
  white-space: nowrap;
}

.settings-position__line-value {
  color: var(--text-primary);
  font-weight: 600;
  white-space: nowrap;
}

.settings-position__line-value--locked-earn {
  color: #a5adba;
}

:global([data-theme='light']) .settings-position__line-value--locked-earn {
  color: #4b5563;
}

.settings-position__line-value--spot-avg {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
}

.settings-position__line-value--spot-avg-detail {
  justify-content: flex-end;
}

.settings-position__line-metric--spot-avg {
  align-items: flex-start;
}

.settings-position__spot-avg-text {
  color: #ff78b2;
}

.settings-position__spot-avg-text.is-empty {
  color: var(--text-secondary);
}

[data-theme='light'] .settings-position__spot-avg-text {
  color: #c53b74;
}

[data-theme='light'] .settings-position__spot-avg-text.is-empty {
  color: var(--text-secondary);
}

.settings-position__spot-avg-edit-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  border-radius: 0;
  font-size: 15px;
  line-height: 1;
  transition:
    color 0.18s ease,
    transform 0.18s ease;
}

.settings-position__spot-avg-edit-btn:hover:not(:disabled) {
  color: var(--accent-gold);
  transform: translateY(-1px);
}

.settings-position__spot-avg-edit-btn:disabled {
  color: var(--text-tertiary);
  cursor: not-allowed;
  opacity: 0.6;
}

.settings-position__spot-avg-edit-btn.has-spot-avg-jump-hint {
  color: var(--accent-gold);
}

.settings-position__spot-avg-edit-inline {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  min-width: 0;
  width: min(100%, 208px);
}

.settings-position__spot-avg-input-shell {
  width: 128px;
  min-width: 128px;
  height: auto;
  min-height: 0;
  padding: 3px 12px;
}

.settings-position__spot-avg-input {
  text-align: left;
}

.settings-position__spot-avg-input-shell:focus-within {
  border-color: var(--accent-gold);
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent-gold) 52%, transparent);
}

.settings-position__spot-avg-edit-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  padding: 0;
}

.settings-position__spot-avg-edit-action svg {
  width: 16px;
  height: 16px;
}

.settings-position__spot-avg-edit-action path {
  fill: none;
  stroke: currentColor;
  stroke-width: 2.2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.settings-position__spot-avg-edit-action--confirm {
  color: var(--accent-green);
}

.settings-position__spot-avg-edit-action--cancel {
  color: var(--accent-red);
}

.settings-position__spot-avg-edit-action:disabled {
  color: var(--text-tertiary);
  cursor: not-allowed;
  opacity: 0.55;
}

.settings-position__pm-metric {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.settings-position__pm-value-inline {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  white-space: normal;
}

.settings-position__pm-outcome-value.is-yes {
  color: var(--accent-blue-base);
}

.settings-position__pm-outcome-value.is-no {
  color: var(--accent-orange-base);
}

.settings-position__change-badge {
  display: inline-flex;
  align-items: center;
  min-height: 18px;
  padding: 0 6px;
  border-radius: 999px;
  border: 1px solid var(--border-color);
  background: color-mix(in srgb, var(--bg-card) 82%, transparent);
  font-size: 11px;
  line-height: 1.2;
  font-weight: 700;
}

.settings-position__change-badge.is-up {
  color: var(--accent-green);
  border-color: color-mix(in srgb, var(--accent-green) 40%, transparent);
  background: color-mix(in srgb, var(--accent-green) 12%, transparent);
}

.settings-position__change-badge.is-down {
  color: var(--accent-red);
  border-color: color-mix(in srgb, var(--accent-red) 40%, transparent);
  background: color-mix(in srgb, var(--accent-red) 12%, transparent);
}

.settings-position__change-badge.is-flat {
  color: var(--text-secondary);
  border-color: var(--border-color);
}

.settings-position__hover-details {
  display: none;
  flex-direction: column;
  gap: 4px;
}

.settings-position__detail-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 12px;
}

.settings-position__detail-row--spot-avg {
  align-items: center;
}

.settings-position__position-item.has-hover-details:hover .settings-position__position-line--summary,
.settings-position__position-item.has-hover-details:focus-within .settings-position__position-line--summary,
.settings-position__position-item.is-details-open .settings-position__position-line--summary {
  display: none;
}

.settings-position__position-item.has-hover-details:hover .settings-position__hover-details,
.settings-position__position-item.has-hover-details:focus-within .settings-position__hover-details,
.settings-position__position-item.is-details-open .settings-position__hover-details {
  display: flex;
}

.settings-position__line-placeholder {
  display: inline-block;
  width: 1px;
  height: 1px;
}

.settings-position__empty {
  padding: 16px 12px;
  border: 1px dashed var(--border-color);
  border-radius: 8px;
  font-size: 12px;
  color: var(--text-secondary);
  background: var(--bg-card);
}

@media (max-width: 980px) {
  .settings-position__market-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 680px) {
  .settings-position__summary-controls {
    flex-wrap: wrap;
    align-items: stretch;
  }

  .settings-position__summary-input {
    flex: 1 1 96px;
  }

  .settings-position__position-top,
  .settings-position__meta-row {
    flex-direction: column;
    align-items: flex-start;
  }

  .settings-position__meta-value,
  .settings-position__updated-at {
    text-align: left;
  }

  .settings-position__position-line {
    grid-template-columns: 1fr;
  }

  .settings-position__position-line--pm {
    grid-template-columns: 1fr;
  }

  .settings-position__detail-row--spot-avg {
    flex-direction: column;
    align-items: flex-start;
  }

  .settings-position__spot-avg-edit-inline {
    width: 100%;
    justify-content: flex-start;
  }

  .settings-position__spot-avg-input-shell {
    width: 100%;
    min-width: 0;
  }
}

:global(.settings-position-drag-ghost) {
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--bg-card);
  box-shadow: 0 16px 28px rgba(0, 0, 0, 0.32);
  opacity: 0.96;
}

:global(.settings-position-drag-ghost::after) {
  display: none;
}
</style>
