<script setup>
import MarginModeLabel from '@/components/shared/MarginModeLabel.vue'
import { computed, nextTick, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { tGlobal } from '@/i18n'
import { useOrderRuntimeStore } from '@/composables/market/useOrderRuntimeStore'
import { resolveRuntimeSceneLabel } from '@/composables/market/runtimeSceneLabels'
import {
  createLooseVerticalDragWindowController,
  resolveLooseVerticalDropTarget,
} from '@/composables/shared/useLooseVerticalDragDrop'
import { useViewportDragAutoScroll } from '@/composables/shared/useViewportDragAutoScroll'
import { formatPolymarketSpecificMarketText } from '@/components/predictionMarkets/polymarketLinkUtils'
import { usePredictionMarketTokenCopy } from '@/components/predictionMarkets/usePredictionMarketTokenCopy'
import { getDateTimePartsInAppTimeZone } from '@/utils/appDateTime'

const MARKET_ORDER = Object.freeze(['FUTURES', 'SPOT'])
const ORDER_ACCOUNT_EXPANDED_STORAGE_KEY = 'trade_settings_order_accounts_expanded'
const ORDER_ACCOUNT_ORDER_STORAGE_KEY = 'trade_settings_order_accounts_order'
const ORDER_DATA_TARGET_STORAGE_KEY = 'trade_settings_order_data_target'
const ORDER_REFRESH_INTERVAL_DEFAULT_MINUTES = 60
const ORDER_DATA_JUMP_RETRY_INTERVAL_MS = 120
const ORDER_DATA_JUMP_RETRY_TIMEOUT_MS = 5000
const OPEN_ORDER_QUOTE_FOCUS_KIND = 'OPEN_ORDER_QUOTE'

const {
  runtimeSummary,
  runtimeLoading,
  runtimeErrorText,
  runtimeRevision,
  retainRuntimePolling,
  releaseRuntimePolling,
  requestRuntimeBucketAction,
  updateRuntimeSettings,
} = useOrderRuntimeStore()
const { copyPredictionMarketTokenId } = usePredictionMarketTokenCopy()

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
const pendingJumpTarget = ref(null)
const highlightedFocusKey = ref('')
const highlightedAccountIds = ref([])

let dragGhostEl = null
let pendingJumpRetryTimer = null
let pendingJumpRetryStartedAt = 0
const accountDragWindowController = createLooseVerticalDragWindowController({
  isActive: () => Boolean(draggingAccountId.value),
  onDragOver: handleAccountWindowDragOver,
  onDrop: handleAccountWindowDrop,
  onDragEnd: () => clearDragState(),
})
const {
  startViewportDragAutoScroll,
  updateViewportDragAutoScroll,
  stopViewportDragAutoScroll,
} = useViewportDragAutoScroll()

const rawAccountItems = computed(() => (Array.isArray(runtimeSummary.value?.items) ? runtimeSummary.value.items : []))
const errorText = computed(() => localErrorText.value || runtimeErrorText.value || '')
const runtimeRefreshIntervalMinutes = computed(() => {
  const numeric = Number.parseInt(runtimeSummary.value?.refresh_interval_minutes, 10)
  return Number.isFinite(numeric) && numeric > 0 ? numeric : ORDER_REFRESH_INTERVAL_DEFAULT_MINUTES
})

const orderRefreshIntervalPlaceholder = String(ORDER_REFRESH_INTERVAL_DEFAULT_MINUTES)

const formatRefreshIntervalDraftValue = (rawValue) => {
  const parsed = Number.parseInt(rawValue, 10)
  const normalized =
    Number.isFinite(parsed) && parsed > 0 ? parsed : ORDER_REFRESH_INTERVAL_DEFAULT_MINUTES
  return normalized === ORDER_REFRESH_INTERVAL_DEFAULT_MINUTES ? '' : String(normalized)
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
      parsedRefreshIntervalMinutes.value > 0 &&
      isRefreshIntervalDirty.value,
  )
})

const isPmAccount = (accountItem) => {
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

const marketTypesForAccount = (accountItem) => (isPmAccount(accountItem) ? ['PM'] : MARKET_ORDER)

const accountItems = computed(() => {
  const indexedItems = []
  rawAccountItems.value.forEach((item, index) => {
    const accountId = String(item?.account_id || '').trim()
    if (!isPmAccount(item)) {
      indexedItems.push({ item, index, accountId })
    }
    const pmVisualItem = buildPmVisualAccountItem(item)
    if (pmVisualItem) {
      indexedItems.push({
        item: pmVisualItem,
        index: index + 0.1,
        accountId: String(pmVisualItem?.account_id || '').trim(),
      })
    }
  })
  return sortAccountEntriesBySavedOrder(indexedItems).map((entry) => entry.item)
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

const marketTitleKey = (marketType) => {
  if (marketType === 'SPOT') return 'ui.app.text.settings_order_data_market_spot'
  if (marketType === 'PM') return 'ui.app.text.settings_order_data_market_pm'
  return 'ui.app.text.settings_order_data_market_futures'
}

function readAccountOrderIds() {
  try {
    const raw = localStorage.getItem(ORDER_ACCOUNT_ORDER_STORAGE_KEY)
    const parsed = JSON.parse(raw || '[]')
    if (!Array.isArray(parsed)) return []
    return parsed.map((item) => String(item || '').trim()).filter(Boolean)
  } catch {
    return []
  }
}

const persistAccountOrderIds = (value) => {
  try {
    localStorage.setItem(ORDER_ACCOUNT_ORDER_STORAGE_KEY, JSON.stringify(Array.isArray(value) ? value : []))
  } catch {
    // ignore localStorage persistence failures
  }
}

const syncAccountOrder = (items) => {
  const currentIds = Array.isArray(items)
    ? items.map((item) => String(item?.account_id || '').trim()).filter(Boolean)
    : []
  const shouldPruneMissingAccountCache = runtimeRevision.value > 0
  const nextOrder = []
  for (const accountId of accountOrderIds.value) {
    const normalizedAccountId = String(accountId || '').trim()
    if (!normalizedAccountId || nextOrder.includes(normalizedAccountId)) continue
    if (shouldPruneMissingAccountCache && !currentIds.includes(normalizedAccountId)) continue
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
    const raw = localStorage.getItem(ORDER_ACCOUNT_EXPANDED_STORAGE_KEY)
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
    localStorage.setItem(ORDER_ACCOUNT_EXPANDED_STORAGE_KEY, JSON.stringify(value || {}))
  } catch {
    // ignore localStorage persistence failures
  }
}

const syncExpandedAccounts = (items) => {
  const currentIds = []
  for (const item of Array.isArray(items) ? items : []) {
    const accountId = String(item?.account_id || '').trim()
    if (!accountId || currentIds.includes(accountId)) continue
    currentIds.push(accountId)
  }
  const shouldPruneMissingAccountCache = runtimeRevision.value > 0

  const nextMap = {}
  for (const accountId of currentIds) {
    if (Object.prototype.hasOwnProperty.call(expandedAccountMap.value, accountId)) {
      nextMap[accountId] = Boolean(expandedAccountMap.value[accountId])
      continue
    }
    nextMap[accountId] = true
  }

  if (!shouldPruneMissingAccountCache) {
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

const isAccountExpanded = (accountId) => expandedAccountMap.value[String(accountId || '').trim()] !== false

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

const ensureAccountExpanded = (accountId) => {
  const key = String(accountId || '').trim()
  if (!key || isAccountExpanded(key)) return
  const nextMap = {
    ...expandedAccountMap.value,
    [key]: true,
  }
  expandedAccountMap.value = nextMap
  persistExpandedAccountMap(nextMap)
}

const accountOrderStyle = (accountId) => {
  const key = String(accountId || '').trim()
  const orderIndex = accountOrderIds.value.indexOf(key)
  return { order: orderIndex >= 0 ? orderIndex : accountOrderIds.value.length }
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
  ghost.classList.add('settings-order__drag-ghost')
  ghost.style.position = 'fixed'
  ghost.style.top = '-9999px'
  ghost.style.left = '-9999px'
  ghost.style.width = `${Math.round(rect.width)}px`
  ghost.style.height = `${Math.round(rect.height)}px`
  ghost.style.pointerEvents = 'none'
  ghost.style.zIndex = '99999'
  document.body.appendChild(ghost)
  dragGhostEl = ghost
  const anchorX = Number.isFinite(anchor?.x) && anchor.x >= 0 ? Math.min(anchor.x, rect.width) : rect.width / 2
  const anchorY = Number.isFinite(anchor?.y) && anchor.y >= 0 ? Math.min(anchor.y, rect.height) : rect.height / 2
  return { ghost, anchorX, anchorY }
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
    draggingAccountId.value || String(event?.dataTransfer?.getData('text/plain') || '').trim()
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

const marketClientStatusKey = (bucket) => {
  const status = String(bucket?.client_status || '').trim().toUpperCase()
  if (status === 'CONNECTED') return 'ui.app.text.settings_order_data_client_connected'
  if (status === 'CONNECTING') return 'ui.app.text.settings_order_data_client_connecting'
  if (status === 'RECONNECTING') return 'ui.app.text.settings_order_data_client_reconnecting'
  if (status === 'ERROR') return 'ui.app.text.settings_order_data_client_error'
  return 'ui.app.text.settings_order_data_client_disconnected'
}

const marketClientTooltipKey = (bucket) => {
  const status = String(bucket?.client_status || '').trim().toUpperCase()
  if (status === 'CONNECTED') return 'ui.app.text.settings_order_data_client_connected_tooltip'
  if (status === 'CONNECTING') return 'ui.app.text.settings_order_data_client_connecting_tooltip'
  if (status === 'RECONNECTING') return 'ui.app.text.settings_order_data_client_reconnecting_tooltip'
  if (status === 'ERROR') return 'ui.app.text.settings_order_data_client_error_tooltip'
  return 'ui.app.text.settings_order_data_client_disconnected_tooltip'
}

const marketClientToneClass = (bucket) => {
  const status = String(bucket?.client_status || '').trim().toUpperCase()
  if (status === 'CONNECTED') return 'is-success'
  if (status === 'ERROR') return 'is-danger'
  if (status === 'CONNECTING' || status === 'RECONNECTING') return 'is-warn'
  return 'is-muted'
}

const marketInlineRefreshState = (bucket) => {
  if (bucket?.refresh_in_flight) {
    return {
      labelKey: 'ui.app.text.settings_order_data_refreshing',
      tooltipKey: 'ui.app.text.settings_order_data_refreshing_tooltip',
      toneClass: 'is-warn',
    }
  }
  if (String(bucket?.refresh_status || '').trim().toUpperCase() === 'ERROR') {
    return {
      labelKey: 'ui.app.text.settings_order_data_refresh_failed',
      tooltipKey: 'ui.app.text.settings_order_data_refresh_failed_tooltip',
      toneClass: 'is-danger',
    }
  }
  return null
}

const isBucketBusy = (bucket) => Boolean(bucket?.refresh_in_flight || bucket?.is_busy)
const isBucketConnected = (bucket) => Boolean(bucket?.client_connected)

const resolveConnectionAction = (bucket) => {
  if (isBucketConnected(bucket)) {
    return { action: 'disconnect', tooltipKey: 'ui.app.text.settings_order_data_disconnect_tooltip' }
  }
  return { action: 'connect', tooltipKey: 'ui.app.text.settings_order_data_connect_tooltip' }
}

const formatNumber = (value, fallback = tGlobal('ui.app.text.settings_order_data_placeholder_empty')) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return fallback
  const text = numeric.toFixed(12).replace(/\.?0+$/, '')
  return text || '0'
}

const formatSignificantNumber = (
  value,
  significantDigits = 6,
  fallback = tGlobal('ui.app.text.settings_order_data_placeholder_empty'),
) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return fallback
  if (numeric === 0) return '0'
  return formatNumber(Number(numeric.toPrecision(significantDigits)), fallback)
}

const formatPrice = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0) return tGlobal('ui.app.text.settings_order_data_placeholder_empty')
  const absValue = Math.abs(numeric)
  if (absValue === 0) return '0'
  const exponent = Math.floor(Math.log10(absValue))
  const decimals = Math.max(0, 5 - exponent)
  return Number(numeric.toFixed(decimals)).toString()
}

const formatPmPrice = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric) || numeric <= 0) return tGlobal('ui.app.text.settings_order_data_placeholder_empty')
  return formatNumber(numeric * 100)
}

const formatOrderValue = (order) => {
  const value = Number(order?.value ?? Number(order?.price || 0) * Number(order?.quantity || 0))
  return formatSignificantNumber(value)
}

const formatOrderQuantity = (order) => formatNumber(order?.quantity ?? order?.amount ?? order?.remaining)
const formatOrderPrice = (order, group) => (group?.isPm ? formatPmPrice(order?.price) : formatPrice(order?.price))

const formatOrderEffectiveTime = (order) => {
  const text = String(order?.effective_time || '').trim().toUpperCase()
  return text || tGlobal('ui.app.text.settings_order_data_placeholder_empty')
}

const padDateTimePart = (value) => String(value || 0).padStart(2, '0')

const formatTimestamp = (value) => {
  const parts = getDateTimePartsInAppTimeZone(value)
  if (!parts) return tGlobal('ui.app.text.settings_order_data_placeholder_empty')
  return `${padDateTimePart(parts.month)}/${padDateTimePart(parts.day)} ${padDateTimePart(parts.hour)}:${padDateTimePart(parts.minute)}`
}

const formatOrderUpdatedText = (updatedAt, updatedScene) => {
  const base = formatTimestamp(updatedAt)
  const scene = resolveRuntimeSceneLabel(updatedScene)
  return scene ? `${base} ${scene}` : base
}

const resolveDirectionToneClass = (marketType, direction) => {
  const text = String(direction || '').trim().toUpperCase()
  if (marketType === 'FUTURES') {
    if (text === 'OPEN_LONG' || text === 'CLOSE_SHORT') return 'is-up'
    if (text === 'OPEN_SHORT' || text === 'CLOSE_LONG') return 'is-down'
  }
  if (text === 'BUY') return 'is-up'
  if (text === 'SELL') return 'is-down'
  return 'is-muted'
}

const resolveGroupDirectionLabelKey = (marketType, direction) => {
  const normalizedMarketType = String(marketType || '').trim().toUpperCase()
  const text = String(direction || '').trim().toUpperCase()
  if (normalizedMarketType === 'FUTURES') {
    if (text === 'OPEN_LONG') return 'ui.app.text.settings_order_data_direction_label_open_long'
    if (text === 'OPEN_SHORT') return 'ui.app.text.settings_order_data_direction_label_open_short'
    if (text === 'CLOSE_LONG') return 'ui.app.text.settings_order_data_direction_label_close_long'
    if (text === 'CLOSE_SHORT') return 'ui.app.text.settings_order_data_direction_label_close_short'
  }
  if (text === 'BUY') return 'ui.app.text.settings_order_data_direction_label_buy'
  if (text === 'SELL') return 'ui.app.text.settings_order_data_direction_label_sell'
  return 'ui.app.text.settings_order_data_direction_label_unknown'
}

const normalizePmOutcomeSide = (value) => {
  const text = String(value || '').trim().toUpperCase()
  if (text === 'Y') return 'YES'
  if (text === 'N') return 'NO'
  if (text === 'YES') return 'YES'
  if (text === 'NO') return 'NO'
  return ''
}

const normalizePmOutcomeIndexSide = (value) => {
  if (value === null || value === undefined || value === '') return ''
  const numeric = Number.parseInt(value, 10)
  if (!Number.isFinite(numeric)) return ''
  return numeric === 1 ? 'NO' : 'YES'
}

const normalizePmOutcomeDisplayText = (value) => String(value ?? '').trim()

const resolvePmOutcomeToneSide = (source) =>
  normalizePmOutcomeSide(source?.outcome) ||
  normalizePmOutcomeSide(source?.outcome_label_raw) ||
  normalizePmOutcomeSide(source?.outcome_label_display) ||
  normalizePmOutcomeIndexSide(source?.outcome_index)

const resolvePmOutcomeDisplayText = (source, toneSide = '') =>
  normalizePmOutcomeDisplayText(source?.outcome_label_display) ||
  normalizePmOutcomeDisplayText(source?.outcome_label_raw) ||
  normalizePmOutcomeDisplayText(source?.outcome) ||
  toneSide

const formatGroupDirectionLabel = (group) => {
  const baseLabel = tGlobal(group?.directionLabelKey || 'ui.app.text.settings_order_data_direction_label_unknown')
  const outcomeText = String(group?.pmOutcomeDisplayText || '').trim()
  if (!group?.isPm || !outcomeText) return baseLabel
  return `${baseLabel}-`
}

const resolveOrderPriceToneClass = (group) => {
  const outcomeSide = String(group?.pmOutcomeToneSide || '').trim().toUpperCase()
  if (outcomeSide === 'YES') return 'is-pm-yes'
  if (outcomeSide === 'NO') return 'is-pm-no'
  return ''
}

const resolvePmOutcomeToneClass = (group) => {
  const outcomeSide = String(group?.pmOutcomeToneSide || '').trim().toUpperCase()
  if (outcomeSide === 'YES') return 'is-pm-yes'
  if (outcomeSide === 'NO') return 'is-pm-no'
  return ''
}

const pmCopyTooltipKey = (group) =>
  String(group?.exchange || '').trim().toLowerCase() === 'hyperliquid'
    ? 'ui.task_card.tooltip.copy_raw_asset_id'
    : 'ui.task_card.tooltip.copy_token_id'

const valueLabelText = (group) =>
  group?.isPm
    ? `${tGlobal('ui.app.text.settings_order_data_value_label')} (U)`
    : tGlobal('ui.app.text.settings_order_data_value_label')

const formatOrderDisplaySymbol = (marketType, symbol, tokenId) => {
  const source = marketType === 'PM' ? tokenId || symbol : symbol || tokenId
  const text = String(source || '').trim()
  if (!text) return tGlobal('ui.app.text.settings_order_data_placeholder_empty')
  if (marketType === 'PM') return text
  return text.replace(/:.*$/, '').replace(/\//g, '-')
}

const formatPmOrderTitle = (group) =>
  formatPolymarketSpecificMarketText(
    group?.eventIdentifier || group?.marketIdentifier || group?.tokenId || '',
    group?.marketTitle || group?.displaySymbol || '',
    tGlobal('ui.app.text.settings_order_data_placeholder_empty'),
  )

const escapeDatasetSelector = (value) => {
  const text = String(value || '')
  if (typeof CSS !== 'undefined' && typeof CSS.escape === 'function') return CSS.escape(text)
  return text.replace(/["\\]/g, '\\$&')
}

const buildOrderDataFocusKey = (group) => {
  const marketType = String(group?.marketType || '').trim().toUpperCase()
  const symbol =
    marketType === 'PM'
      ? 'USDC'
      : String(group?.quote || group?.symbol || '').trim().toUpperCase()
  const parts = [
    String(group?.exchange || '').trim().toLowerCase(),
    String(group?.accountId || group?.account || '').trim(),
    marketType,
    symbol,
  ]
  return parts.filter(Boolean).join('|')
}

const isOpenOrderQuoteContributionGroup = (group) => {
  const marketType = String(group?.marketType || '').trim().toUpperCase()
  const direction = String(group?.direction || '').trim().toUpperCase()
  if (marketType === 'FUTURES') return direction === 'OPEN_LONG' || direction === 'OPEN_SHORT'
  if (marketType === 'SPOT' || marketType === 'PM') return direction === 'BUY'
  return false
}

const buildOrderDataStatsFocusKey = (group) => {
  if (!isOpenOrderQuoteContributionGroup(group)) return ''
  const marketType = String(group?.marketType || '').trim().toUpperCase()
  const symbol =
    marketType === 'PM'
      ? 'USDC'
      : String(group?.quote || group?.symbol || '').trim().toUpperCase()
  const statsMarketType = marketType === 'PM' ? 'PM' : 'SPOT'
  const parts = [
    String(group?.exchange || '').trim().toLowerCase(),
    String(group?.accountId || group?.account || '').trim(),
    statsMarketType,
    symbol,
    OPEN_ORDER_QUOTE_FOCUS_KIND,
  ]
  return parts.filter(Boolean).join('|')
}

const orderGroupFocusKeys = (group) =>
  [...new Set([buildOrderDataFocusKey(group), buildOrderDataStatsFocusKey(group)].filter(Boolean))]

const isOrderGroupJumpHighlighted = (group) => orderGroupFocusKeys(group).includes(highlightedFocusKey.value)

const buildOrderGroupRows = (bucket) => {
  const groups = Array.isArray(bucket?.order_groups) ? bucket.order_groups : []
  return groups.map((group, index) => {
    const marketType = String(group?.market_type || bucket?.market_type || '').trim().toUpperCase()
    const direction = String(group?.direction || '').trim().toUpperCase()
    const symbol = String(group?.symbol || '').trim()
    const tokenId = String(group?.token_id || '').trim()
    const marketTitle = String(group?.market_title || '').trim()
    const marketIdentifier = String(group?.market_identifier || group?.market_slug || group?.event_slug || '').trim()
    const eventIdentifier = String(group?.event_identifier || '').trim()
    const orders = Array.isArray(group?.orders) ? group.orders : []
    const pmOutcomeToneSide = marketType === 'PM' ? resolvePmOutcomeToneSide(group) : ''
    const pmOutcomeDisplayText =
      marketType === 'PM' ? resolvePmOutcomeDisplayText(group, pmOutcomeToneSide) : ''
    return {
      key: String(group?.group_key || `${symbol || tokenId || 'group'}::${direction || index}`),
      marketType,
      exchange: String(group?.exchange || bucket?.exchange || '').trim().toLowerCase(),
      account: String(group?.account || bucket?.account || '').trim(),
      accountId: String(
        bucket?.account_id ||
          group?.account_id ||
          ((bucket?.exchange || group?.exchange) && (bucket?.account || group?.account)
            ? `${bucket?.exchange || group?.exchange}/${bucket?.account || group?.account}`
            : bucket?.account || group?.account || ''),
      ).trim(),
      symbol,
      quote: String(group?.quote || '').trim().toUpperCase(),
      tokenId,
      marketTitle,
      marketIdentifier,
      eventIdentifier,
      direction,
      updatedAt: group?.updated_at || bucket?.last_refresh_finished_at,
      updatedScene: group?.updated_scene || bucket?.last_refresh_scene || bucket?.client_last_scene,
      directionToneClass: resolveDirectionToneClass(marketType, direction),
      directionLabelKey: resolveGroupDirectionLabelKey(marketType, direction),
      pmOutcomeToneSide,
      pmOutcomeDisplayText,
      orderCount: Number(group?.order_count || orders.length || 0),
      totalQuantity: Number(group?.total_quantity || 0),
      totalValue: Number(group?.total_value || 0),
      orders: orders.map((order, orderIndex) => ({
        ...order,
        rowKey: String(
          order?.rowKey ||
            order?.id ||
            order?.orderId ||
          order?.ordId ||
            `${String(group?.group_key || symbol || tokenId || 'order')}::${orderIndex}`,
        ),
      })),
      isPm: marketType === 'PM',
      displaySymbol: formatOrderDisplaySymbol(marketType, symbol, tokenId),
      titleText:
        marketType === 'PM'
          ? formatPmOrderTitle({
              eventIdentifier,
              marketIdentifier,
              tokenId,
              marketTitle,
              displaySymbol: String(group?.display_symbol || symbol || '').trim(),
            })
          : formatOrderDisplaySymbol(marketType, symbol, tokenId),
    }
  })
}

const marketBucket = (accountItem, marketType) => accountItem?.markets?.[marketType] || null
const pmBucket = (accountItem) => marketBucket(accountItem, 'PM')
const buildPmOrderGroupRows = (accountItem) => buildOrderGroupRows(pmBucket(accountItem))

const syncRefreshIntervalDraft = () => {
  if (refreshIntervalSaving.value) return
  if (refreshIntervalFocused.value) return
  if (isRefreshIntervalDirty.value) return
  refreshIntervalDraft.value = formatRefreshIntervalDraftValue(runtimeRefreshIntervalMinutes.value)
}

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
      refreshIntervalDraft.value = formatRefreshIntervalDraftValue(
        Number.isFinite(nextMinutes) && nextMinutes > 0 ? nextMinutes : parsedRefreshIntervalMinutes.value,
      )
    }
  } catch (error) {
    if (refreshIntervalDraft.value === submittedDraft) {
      localErrorText.value = tGlobal('ui.app.text.settings_order_data_interval_save_failed_param0', {
        p0: error?.message || '-',
      })
    }
  } finally {
    refreshIntervalSaving.value = false
  }
}

const readPendingJumpTarget = () => {
  if (typeof localStorage === 'undefined') return null
  try {
    const raw = localStorage.getItem(ORDER_DATA_TARGET_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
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
    localStorage.removeItem(ORDER_DATA_TARGET_STORAGE_KEY)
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
  Boolean(target?.focusKey || (Array.isArray(target?.accountIds) && target.accountIds.length))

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
  accountItems.value.forEach((item) => {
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
  const targetSelector = `[data-order-focus-key="${escapeDatasetSelector(target.focusKey)}"]`
  const statsTargetSelector = `[data-order-stats-focus-key="${escapeDatasetSelector(target.focusKey)}"]`
  const targetEl = document.querySelector(targetSelector) || document.querySelector(statsTargetSelector)
  if (!(targetEl instanceof HTMLElement)) return false
  highlightedFocusKey.value = target.focusKey
  await nextTick()
  const highlightedEl =
    document.querySelector(`${targetSelector}.is-jump-highlighted`) ||
    document.querySelector(`${statsTargetSelector}.is-jump-highlighted`)
  if (!(highlightedEl instanceof HTMLElement)) return false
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
    if (Date.now() - pendingJumpRetryStartedAt >= ORDER_DATA_JUMP_RETRY_TIMEOUT_MS) {
      pendingJumpRetryStartedAt = 0
      return
    }
    pendingJumpRetryTimer = setTimeout(attempt, ORDER_DATA_JUMP_RETRY_INTERVAL_MS)
  }

  void attempt()
}

const runBucketAction = async (accountItem, marketType, action) => {
  const accountId = accountItem?.account_id || ''
  if (!accountId) return

  setActioning(accountId, marketType, action, true)
  localErrorText.value = ''
  try {
    await requestRuntimeBucketAction(action, accountItem.account_id, marketType)
  } catch (error) {
    console.error(
      tGlobal('ui.app.text.settings_order_data_action_failed_param0', { p0: error?.message || '-' }),
      error,
    )
    localErrorText.value = tGlobal('ui.app.text.settings_order_data_action_failed_param0', {
      p0: error?.message || '-',
    })
  } finally {
    setActioning(accountId, marketType, action, false)
  }
}

const attachRuntimePolling = async () => {
  if (runtimePollingAttached.value) return
  runtimePollingAttached.value = true
  await retainRuntimePolling()
}

const detachRuntimePolling = () => {
  if (!runtimePollingAttached.value) return
  runtimePollingAttached.value = false
  releaseRuntimePolling()
}

watch(
  rawAccountItems,
  () => {
    syncAccountOrder(accountItems.value)
    syncExpandedAccounts(accountItems.value)
    syncPendingJumpTargetFromStorage()
    if (!pendingJumpTarget.value || runtimeLoading.value) return
    requestPendingJumpTargetScroll()
  },
  { immediate: true, deep: true },
)

watch(
  [accountItems, runtimeLoading],
  () => {
    syncPendingJumpTargetFromStorage()
    if (!pendingJumpTarget.value || runtimeLoading.value) return
    requestPendingJumpTargetScroll()
  },
  { deep: true },
)

watch(
  runtimeRefreshIntervalMinutes,
  () => {
    syncRefreshIntervalDraft()
  },
  { immediate: true },
)

onMounted(() => {
  syncPendingJumpTargetFromStorage()
})

onActivated(() => {
  syncPendingJumpTargetFromStorage()
  const initialization = attachRuntimePolling()
  requestPendingJumpTargetScroll(true)
  return initialization
})

onDeactivated(() => {
  highlightedFocusKey.value = ''
  highlightedAccountIds.value = []
  clearPendingJumpRetryTimer()
  clearDragState()
  detachRuntimePolling()
})

onBeforeUnmount(() => {
  highlightedFocusKey.value = ''
  highlightedAccountIds.value = []
  clearPendingJumpRetryTimer()
  clearDragState()
  detachRuntimePolling()
})
</script>

<template>
  <div class="settings-order">
    <section class="trade-panel settings-order__summary">
      <div class="premium-setting-title-row">
        <div class="settings-order__summary-title">
          {{ $t('ui.app.text.settings_section_order_data_title') }}
        </div>
        <InfoIcon width="420px" align="right">
          <div class="tt-desc premium-setting-tooltip-text">
            {{ $t('ui.app.text.settings_order_data_page_intro') }}
          </div>
        </InfoIcon>
      </div>

      <div class="settings-order__summary-controls settings-compact-control-row">
        <label class="settings-order__summary-control-label settings-compact-control-label">
          {{ $t('ui.app.text.settings_order_data_refresh_interval_label') }}
        </label>
        <div class="input-wrapper suffix-input settings-inline-input-shell settings-order__summary-input settings-compact-control-input">
          <input
            autocomplete="off"
            type="text"
            class="no-border"
            :value="refreshIntervalDraft"
            :placeholder="orderRefreshIntervalPlaceholder"
            @input="handleRefreshIntervalInput"
            @focus="handleRefreshIntervalFocus"
            @blur="handleRefreshIntervalBlur"
          />
          <span class="suffix settings-inline-input-shell__suffix settings-order__summary-input-suffix">
            {{ $t('ui.app.text.settings_order_data_refresh_interval_suffix') }}
          </span>
        </div>
        <button
          type="button"
          class="settings-order__summary-save-btn settings-compact-control-save-btn"
          :disabled="!canSaveRefreshInterval"
          :data-settings-dirty="isRefreshIntervalDirty && !refreshIntervalSaving || undefined"
          @click="saveRefreshInterval"
        >
          {{ $t('ui.app.text.settings_order_data_save_button') }}
        </button>
      </div>

      <div v-if="errorText" class="settings-order__summary-error">
        {{ errorText }}
      </div>
    </section>

    <section v-if="runtimeLoading && !accountItems.length" class="trade-panel settings-order__loading">
      {{ $t('ui.app.text.settings_order_data_loading') }}
    </section>

    <div
      ref="accountListRef"
      class="settings-order__accounts"
      @dragover="handleAccountsDragOver"
      @drop="handleAccountsDrop"
    >
      <section
        v-for="accountItem in accountItems"
        :key="accountItem.account_id"
        :data-account-id="accountItem.account_id"
        :style="accountOrderStyle(accountItem.account_id)"
        class="trade-panel settings-order__account"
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
        <div class="settings-order__account-header">
          <div
            v-if="isPmAccount(accountItem)"
            class="settings-order__account-toggle settings-order__account-toggle--pm"
            draggable="true"
            @dragstart="handleAccountDragStart(accountItem.account_id, $event)"
            @dragend="handleAccountDragEnd"
          >
            <div class="settings-order__account-header-main">
              <span class="settings-order__account-title">
                {{ accountItem.account_desc || accountItem.account_id }}
              </span>
              <span class="settings-order__account-subtitle">
                {{ accountItem.source_account_id || accountItem.account_id }}
              </span>
            </div>

            <div class="settings-order__market-actions settings-order__account-actions">
              <button
                type="button"
                class="settings-order__icon-btn"
                :title="$t(resolveConnectionAction(pmBucket(accountItem)).tooltipKey)"
                :aria-label="$t(resolveConnectionAction(pmBucket(accountItem)).tooltipKey)"
                :disabled="
                  isActioning(
                    accountItem.account_id,
                    'PM',
                    resolveConnectionAction(pmBucket(accountItem)).action,
                  ) ||
                  isBucketBusy(pmBucket(accountItem))
                "
                @click="
                  runBucketAction(
                    accountItem,
                    'PM',
                    resolveConnectionAction(pmBucket(accountItem)).action,
                  )
                "
              >
                <svg
                  v-if="isBucketConnected(pmBucket(accountItem))"
                  viewBox="0 0 24 24"
                  fill="none"
                  class="settings-order__icon-btn-svg"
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
                  class="settings-order__icon-btn-svg settings-order__icon-btn-svg--connect"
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
                v-if="isBucketConnected(pmBucket(accountItem))"
                type="button"
                class="settings-order__icon-btn"
                :title="$t('ui.app.text.settings_order_data_refresh_tooltip')"
                :aria-label="$t('ui.app.text.settings_order_data_refresh_tooltip')"
                :disabled="
                  isActioning(accountItem.account_id, 'PM', 'refresh') ||
                  isBucketBusy(pmBucket(accountItem))
                "
                @click="runBucketAction(accountItem, 'PM', 'refresh')"
              >
                <svg viewBox="0 0 24 24" fill="none" class="settings-order__icon-btn-svg">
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
                class="settings-order__icon-btn settings-order__account-chevron-btn settings-order__account-chevron-btn--pm"
                :title="
                  isAccountExpanded(accountItem.account_id)
                    ? $t('ui.app.text.settings_order_data_collapse')
                    : $t('ui.app.text.settings_order_data_expand')
                "
                :aria-label="
                  isAccountExpanded(accountItem.account_id)
                    ? $t('ui.app.text.settings_order_data_collapse')
                    : $t('ui.app.text.settings_order_data_expand')
                "
                @click="toggleAccountExpanded(accountItem.account_id)"
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  class="settings-order__account-chevron"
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
          </div>

          <button
            v-else
            type="button"
            class="settings-order__account-toggle"
            :aria-expanded="isAccountExpanded(accountItem.account_id)"
            draggable="true"
            @click="toggleAccountExpanded(accountItem.account_id)"
            @dragstart="handleAccountDragStart(accountItem.account_id, $event)"
            @dragend="handleAccountDragEnd"
          >
            <div class="settings-order__account-header-main">
              <span class="settings-order__account-title">
                {{ accountItem.account_desc || accountItem.account_id }}
              </span>
              <span class="settings-order__account-subtitle">
                {{ accountItem.account_id }}
              </span>
            </div>
            <svg
              viewBox="0 0 24 24"
              fill="none"
              class="settings-order__account-chevron"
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

        <div v-if="isAccountExpanded(accountItem.account_id)" class="settings-order__account-body">
          <template v-if="isPmAccount(accountItem)">
            <div
              v-if="pmBucket(accountItem)?.last_error"
              class="settings-order__market-meta"
            >
              <div class="settings-order__meta-row">
                <span class="settings-order__meta-label">
                  {{ $t('ui.app.text.settings_order_data_last_error_label') }}
                </span>
                <span class="settings-order__meta-value settings-order__meta-value--error">
                  {{ pmBucket(accountItem)?.last_error }}
                </span>
              </div>
            </div>

            <div v-if="buildPmOrderGroupRows(accountItem).length" class="settings-order__group-list">
              <article
                v-for="group in buildPmOrderGroupRows(accountItem)"
                :key="group.key"
                :data-order-focus-key="buildOrderDataFocusKey(group)"
                :data-order-stats-focus-key="buildOrderDataStatsFocusKey(group)"
                class="settings-order__group"
                :class="{ 'is-jump-highlighted': isOrderGroupJumpHighlighted(group) }"
              >
                <div class="settings-order__group-header">
                  <div class="settings-order__group-header-main">
                    <div
                      class="settings-order__group-title"
                      :class="[
                        group.directionToneClass,
                        { 'is-copyable-token': group.isPm && group.tokenId },
                      ]"
                      :title="
                        group.isPm && group.tokenId
                          ? $t(pmCopyTooltipKey(group))
                          : group.titleText
                      "
                      @click.stop="group.isPm && group.tokenId && copyPredictionMarketTokenId(group)"
                    >
                      {{ group.titleText || $t('ui.app.text.settings_order_data_placeholder_empty') }}
                    </div>
                    <span class="settings-inline-sub-label">
                      <span>{{ formatGroupDirectionLabel(group) }}</span>
                      <span
                        v-if="group.pmOutcomeDisplayText"
                        class="settings-order__pm-outcome-tag"
                        :class="resolvePmOutcomeToneClass(group)"
                      >
                        {{ group.pmOutcomeDisplayText }}
                      </span>
                    </span>
                  </div>
                  <span class="settings-order__updated-at">
                    {{ formatOrderUpdatedText(group.updatedAt, group.updatedScene) }}
                  </span>
                </div>

                <div class="settings-order__order-head">
                  <span class="settings-order__order-head-cell settings-order__order-head-cell--price">
                    {{ $t('ui.app.text.settings_order_data_price_label') }}
                  </span>
                  <span class="settings-order__order-head-cell settings-order__order-head-cell--quantity">
                    {{ $t('ui.app.text.settings_order_data_quantity_label') }}
                  </span>
                  <span class="settings-order__order-head-cell settings-order__order-head-cell--value">
                    {{ valueLabelText(group) }}
                  </span>
                  <span class="settings-order__order-head-cell settings-order__order-head-cell--effective-time">
                    {{ $t('ui.app.text.settings_order_data_effective_time_label') }}
                  </span>
                </div>

                <div class="settings-order__order-list">
                  <div
                    v-for="order in group.orders"
                    :key="order.rowKey"
                    class="settings-order__order-row"
                  >
                    <span
                      class="settings-order__order-cell settings-order__order-cell--price"
                    >
                      <span
                        class="settings-order__order-price-value"
                        :class="resolveOrderPriceToneClass(group)"
                      >
                        {{ formatOrderPrice(order, group) }}
                      </span>
                      <span v-if="group.isPm"> ¢</span>
                    </span>

                    <span class="settings-order__order-cell settings-order__order-cell--quantity">
                      {{ formatOrderQuantity(order) }}
                    </span>

                    <span class="settings-order__order-cell settings-order__order-cell--value">
                      {{ formatOrderValue(order) }}
                    </span>

                    <span class="settings-order__order-cell settings-order__order-cell--effective-time">
                      {{ formatOrderEffectiveTime(order) }}
                    </span>
                  </div>
                </div>
              </article>
            </div>

            <div v-else class="settings-order__empty-order-list">
              {{ $t('ui.app.text.settings_order_data_no_orders') }}
            </div>
          </template>

          <div v-else class="settings-order__market-grid">
            <section v-for="marketType in marketTypesForAccount(accountItem)" :key="marketType" class="settings-order__market">
              <div class="settings-order__market-header">
                <div class="settings-order__market-header-main">
                  <div class="settings-order__market-toolbar">
                    <div class="settings-order__market-title">
                      {{ $t(marketTitleKey(marketType)) }}
                    </div>
                    <span
                      class="settings-order__badge"
                      :class="marketClientToneClass(marketBucket(accountItem, marketType))"
                      :title="$t(marketClientTooltipKey(marketBucket(accountItem, marketType)))"
                    >
                      {{ $t(marketClientStatusKey(marketBucket(accountItem, marketType))) }}
                    </span>
                    <span
                      v-if="marketInlineRefreshState(marketBucket(accountItem, marketType))"
                      class="settings-order__inline-state"
                      :class="marketInlineRefreshState(marketBucket(accountItem, marketType)).toneClass"
                      :title="$t(marketInlineRefreshState(marketBucket(accountItem, marketType)).tooltipKey)"
                    >
                      {{ $t(marketInlineRefreshState(marketBucket(accountItem, marketType)).labelKey) }}
                    </span>
                  </div>
                </div>

                <div class="settings-order__market-actions">
                  <button
                    type="button"
                    class="settings-order__icon-btn"
                    :title="$t(resolveConnectionAction(marketBucket(accountItem, marketType)).tooltipKey)"
                    :aria-label="$t(resolveConnectionAction(marketBucket(accountItem, marketType)).tooltipKey)"
                    :disabled="
                      isActioning(
                        accountItem.account_id,
                        marketType,
                        resolveConnectionAction(marketBucket(accountItem, marketType)).action,
                      ) ||
                      isBucketBusy(marketBucket(accountItem, marketType))
                    "
                    @click="
                      runBucketAction(
                        accountItem,
                        marketType,
                        resolveConnectionAction(marketBucket(accountItem, marketType)).action,
                      )
                    "
                  >
                    <svg
                      v-if="isBucketConnected(marketBucket(accountItem, marketType))"
                      viewBox="0 0 24 24"
                      fill="none"
                      class="settings-order__icon-btn-svg"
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
                      class="settings-order__icon-btn-svg settings-order__icon-btn-svg--connect"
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
                    v-if="isBucketConnected(marketBucket(accountItem, marketType))"
                    type="button"
                    class="settings-order__icon-btn"
                    :title="$t('ui.app.text.settings_order_data_refresh_tooltip')"
                    :aria-label="$t('ui.app.text.settings_order_data_refresh_tooltip')"
                    :disabled="
                      isActioning(accountItem.account_id, marketType, 'refresh') ||
                      isBucketBusy(marketBucket(accountItem, marketType))
                    "
                    @click="runBucketAction(accountItem, marketType, 'refresh')"
                  >
                    <svg viewBox="0 0 24 24" fill="none" class="settings-order__icon-btn-svg">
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
                v-if="marketBucket(accountItem, marketType)?.last_error"
                class="settings-order__market-meta"
              >
                <div class="settings-order__meta-row">
                  <span class="settings-order__meta-label">
                    {{ $t('ui.app.text.settings_order_data_last_error_label') }}
                  </span>
                  <span class="settings-order__meta-value settings-order__meta-value--error">
                    {{ marketBucket(accountItem, marketType)?.last_error }}
                  </span>
                </div>
              </div>

              <div v-if="buildOrderGroupRows(marketBucket(accountItem, marketType)).length" class="settings-order__group-list">
                <article
                  v-for="group in buildOrderGroupRows(marketBucket(accountItem, marketType))"
                  :key="group.key"
                  :data-order-focus-key="buildOrderDataFocusKey(group)"
                  :data-order-stats-focus-key="buildOrderDataStatsFocusKey(group)"
                  class="settings-order__group"
                  :class="{ 'is-jump-highlighted': isOrderGroupJumpHighlighted(group) }"
                >
                  <div class="settings-order__group-header">
                    <div class="settings-order__group-header-main">
                      <div
                        class="settings-order__group-title"
                        :class="[
                          group.directionToneClass,
                          { 'is-copyable-token': group.isPm && group.tokenId },
                        ]"
                        :title="
                          group.isPm && group.tokenId
                            ? $t(pmCopyTooltipKey(group))
                            : group.titleText
                        "
                        @click.stop="group.isPm && group.tokenId && copyPredictionMarketTokenId(group)"
                      >
                        {{ group.titleText || $t('ui.app.text.settings_order_data_placeholder_empty') }}
                      </div>
                      <span class="settings-inline-sub-label">
                        <span>{{ formatGroupDirectionLabel(group) }}</span>
                        <span
                          v-if="group.pmOutcomeDisplayText"
                          class="settings-order__pm-outcome-tag"
                          :class="resolvePmOutcomeToneClass(group)"
                        >
                          {{ group.pmOutcomeDisplayText }}
                        </span>
                      </span>
                    </div>
                    <span class="settings-order__updated-at">
                      {{ formatOrderUpdatedText(group.updatedAt, group.updatedScene) }}
                    </span>
                  </div>

                  <div
                    class="settings-order__order-head"
                  >
                    <span class="settings-order__order-head-cell settings-order__order-head-cell--price">
                      {{ $t('ui.app.text.settings_order_data_price_label') }}
                    </span>
                    <span class="settings-order__order-head-cell settings-order__order-head-cell--quantity">
                      {{ $t('ui.app.text.settings_order_data_quantity_label') }}
                    </span>
                    <span class="settings-order__order-head-cell settings-order__order-head-cell--value">
                      {{ valueLabelText(group) }}
                    </span>
                    <span class="settings-order__order-head-cell settings-order__order-head-cell--effective-time">
                      {{ $t('ui.app.text.settings_order_data_effective_time_label') }}
                    </span>
                  </div>

                  <div class="settings-order__order-list">
                    <div
                      v-for="order in group.orders"
                      :key="order.rowKey"
                      class="settings-order__order-row"
                    >
                      <span
                        class="settings-order__order-cell settings-order__order-cell--price"
                      >
                        <span
                          class="settings-order__order-price-value"
                          :class="resolveOrderPriceToneClass(group)"
                        >
                          {{ formatOrderPrice(order, group) }}
                        </span>
                        <span v-if="group.isPm"> ¢</span>
                      </span>

                      <span class="settings-order__order-cell settings-order__order-cell--quantity">
                        {{ formatOrderQuantity(order) }}
                        <MarginModeLabel :mode="['okx', 'gateio'].includes(group.exchange) && group.marketType === 'FUTURES' ? order.margin_mode : ''" />
                      </span>

                      <span class="settings-order__order-cell settings-order__order-cell--value">
                        {{ formatOrderValue(order) }}
                      </span>

                      <span class="settings-order__order-cell settings-order__order-cell--effective-time">
                        {{ formatOrderEffectiveTime(order) }}
                      </span>
                    </div>
                  </div>
                </article>
              </div>

              <div v-else class="settings-order__empty-order-list">
                {{ $t('ui.app.text.settings_order_data_no_orders') }}
              </div>
            </section>
          </div>
        </div>
      </section>
    </div>

    <section v-if="!runtimeLoading && !accountItems.length" class="trade-panel settings-order__empty-panel">
      {{ $t('ui.app.text.settings_order_data_empty') }}
    </section>
  </div>
</template>

<style scoped>
.settings-order {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.settings-order__summary {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 18px 18px 16px;
}

.settings-order__summary-title {
  font-size: 18px;
  font-weight: 700;
  color: var(--text-primary);
}

.settings-order__summary-input {
  width: 108px;
  min-width: 108px;
}

.settings-order__summary-input :deep(input) {
  text-align: right;
  font-size: 12px;
  height: auto;
  line-height: 1.2;
}

.settings-order__summary-input-suffix {
  display: inline-flex;
  align-items: center;
  height: 100%;
  font-size: 11px;
  color: var(--text-secondary);
  margin-left: 4px;
  flex-shrink: 0;
}

.settings-order__summary-error {
  font-size: 12px;
  color: var(--accent-red);
}

.settings-order__loading,
.settings-order__empty-panel {
  padding: 18px;
  font-size: 13px;
  color: var(--text-secondary);
}

.settings-order__accounts {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.settings-order__account {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 14px;
}

.settings-order__account.is-jump-highlighted {
  border-color: color-mix(in srgb, var(--accent-gold) 78%, var(--border-color));
  box-shadow:
    inset 0 0 0 1px color-mix(in srgb, var(--accent-gold) 88%, transparent),
    0 0 0 1px color-mix(in srgb, var(--accent-gold) 34%, transparent),
    0 0 18px color-mix(in srgb, var(--accent-gold) 20%, transparent);
}

.settings-order__account::after {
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

.settings-order__account.is-dragging {
  opacity: 0.28;
}

.settings-order__account.has-drop-indicator-before::after,
.settings-order__account.has-drop-indicator-after::after {
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
  opacity: 1;
}

.settings-order__account.has-drop-indicator-before::after {
  top: -1px;
}

.settings-order__account.has-drop-indicator-after::after {
  bottom: -1px;
}

.settings-order__account-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
}

.settings-order__account-toggle {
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

.settings-order__account-toggle:active {
  cursor: grabbing;
}

.settings-order__account-toggle--pm {
  min-height: 24px;
}

.settings-order__account-header-main {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 5px;
  min-width: 0;
  min-height: 18px;
}

.settings-order__account-title {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.2;
  min-width: 0;
}

.settings-order__account-subtitle {
  font-size: 10px;
  color: var(--text-secondary);
  line-height: 1.2;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.settings-order__account-chevron {
  width: 14px;
  height: 14px;
  flex: 0 0 auto;
  color: var(--text-tertiary);
  transition: transform 0.2s ease, color 0.2s ease;
}

.settings-order__account-chevron.is-collapsed {
  transform: rotate(-90deg);
}

.settings-order__account-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.settings-order__account-actions {
  flex: 0 0 auto;
}

.settings-order__account-chevron-btn--pm {
  transform: translateX(4px);
}

.settings-order__market-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.settings-order__market-grid--single {
  grid-template-columns: minmax(0, 1fr);
}

.settings-order__market {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  padding: 4px 9px 7px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--bg-input);
}

.settings-order__market-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 5px;
  flex-wrap: wrap;
  min-height: 18px;
}

.settings-order__market-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  min-width: 0;
}

.settings-order__market-title {
  display: inline-flex;
  align-items: center;
  min-height: 16px;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.1;
  color: var(--text-primary);
}

.settings-order__badge,
.settings-order__inline-state,
.settings-order__direction-badge,
.settings-order__group-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 16px;
  padding: 0 6px;
  border-radius: 999px;
  font-size: 10px;
  line-height: 1.2;
  white-space: nowrap;
  box-sizing: border-box;
}

.settings-order__badge.is-success,
.settings-order__inline-state.is-success,
.settings-order__direction-badge.is-up {
  color: var(--accent-green);
  border: 1px solid color-mix(in srgb, var(--accent-green) 40%, transparent);
  background: color-mix(in srgb, var(--accent-green) 12%, transparent);
}

.settings-order__badge.is-danger,
.settings-order__inline-state.is-danger,
.settings-order__direction-badge.is-down {
  color: var(--accent-red);
  border: 1px solid color-mix(in srgb, var(--accent-red) 40%, transparent);
  background: color-mix(in srgb, var(--accent-red) 12%, transparent);
}

.settings-order__badge.is-warn,
.settings-order__inline-state.is-warn {
  color: var(--accent-gold);
  border: 1px solid color-mix(in srgb, var(--accent-gold) 40%, transparent);
  background: color-mix(in srgb, var(--accent-gold) 12%, transparent);
}

.settings-order__badge.is-muted,
.settings-order__inline-state.is-muted,
.settings-order__direction-badge.is-muted {
  color: var(--text-secondary);
  border: 1px solid var(--border-color);
  background: var(--bg-card);
}

.settings-order__inline-state,
.settings-order__inline-state.is-success,
.settings-order__inline-state.is-danger,
.settings-order__inline-state.is-warn,
.settings-order__inline-state.is-muted {
  min-height: 16px;
  padding: 0;
  border: none;
  background: none;
}

.settings-order__market-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex: 0 0 auto;
  justify-content: flex-end;
  min-height: 24px;
}

.settings-order__icon-btn,
.settings-order__account-chevron-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: none;
  border-radius: 6px;
  background: none;
  color: var(--text-primary);
  cursor: pointer;
  transition:
    color 0.2s ease,
    transform 0.2s ease;
}

.settings-order__icon-btn:hover:not(:disabled),
.settings-order__account-chevron-btn:hover:not(:disabled) {
  color: var(--accent-gold);
  transform: translateY(-1px);
}

.settings-order__icon-btn:disabled,
.settings-order__account-chevron-btn:disabled {
  opacity: 0.55;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

.settings-order__icon-btn-svg,
.settings-order__account-chevron-btn-icon {
  width: 14px;
  height: 14px;
}

.settings-order__icon-btn-svg--connect {
  width: 13px;
  height: 13px;
}

.settings-order__market-meta {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.settings-order__meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 11px;
  line-height: 1.4;
}

.settings-order__meta-label {
  color: var(--text-secondary);
}

.settings-order__meta-value {
  color: var(--text-primary);
  min-width: 0;
  word-break: break-word;
}

.settings-order__meta-value--error {
  color: var(--accent-red);
}

.settings-order__group-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.settings-order__group {
  --settings-order-effective-column-width: 32px;
  --settings-order-order-columns: minmax(0, 1.05fr) minmax(0, 1.15fr) minmax(0, 1fr) var(--settings-order-effective-column-width);
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px 10px 9px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--bg-card);
}

.settings-order__group.is-jump-highlighted {
  border-color: color-mix(in srgb, var(--accent-gold) 78%, var(--border-color));
  box-shadow:
    inset 0 0 0 1px color-mix(in srgb, var(--accent-gold) 88%, transparent),
    0 0 0 1px color-mix(in srgb, var(--accent-gold) 34%, transparent),
    0 0 18px color-mix(in srgb, var(--accent-gold) 20%, transparent);
}

.settings-order__group-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 5px;
  min-height: 18px;
}

.settings-order__group-header-main {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  min-width: 0;
}

.settings-order__group-title {
  display: inline-flex;
  align-items: center;
  min-height: 16px;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  transition:
    transform 0.14s ease,
    color 0.16s ease;
}

.settings-order__group-title.is-copyable-token {
  cursor: pointer;
}

.settings-order__group-title.is-copyable-token:hover {
  color: var(--accent-gold);
}

.settings-order__group-title.is-copyable-token:active {
  transform: translateY(1px);
}

.settings-order__group-title.is-up {
  color: var(--accent-green);
}

.settings-order__group-title.is-down {
  color: var(--accent-red);
}

.settings-order__group-count {
  min-width: 24px;
  padding: 0 6px;
  background: rgba(148, 163, 184, 0.14);
  color: var(--text-secondary);
}

.settings-order__updated-at {
  flex: 0 0 auto;
  font-size: 9px;
  line-height: 1;
  color: var(--text-secondary);
  text-align: right;
}

.settings-order__order-head {
  display: grid;
  grid-template-columns: var(--settings-order-order-columns);
  column-gap: 10px;
  margin-top: 6px;
  padding: 0;
  align-items: center;
}

.settings-order__order-head-cell {
  display: inline-flex;
  align-items: center;
  min-width: 0;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.2;
  white-space: nowrap;
}

.settings-order__order-head-cell--price {
  justify-content: flex-start;
  text-align: left;
}

.settings-order__order-head-cell--quantity {
  justify-content: flex-start;
  text-align: left;
}

.settings-order__order-head-cell--value {
  justify-content: flex-start;
  text-align: left;
}

.settings-order__order-head-cell--effective-time {
  justify-content: flex-end;
  text-align: right;
}

.settings-order__order-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.settings-order__order-row {
  display: grid;
  grid-template-columns: var(--settings-order-order-columns);
  column-gap: 10px;
  align-items: center;
  padding: 2px 0;
  border: none;
  border-radius: 0;
  background: transparent;
}

.settings-order__order-cell {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.2;
  white-space: nowrap;
}

.settings-order__order-cell--price {
  justify-content: flex-start;
  text-align: left;
}

.settings-order__pm-outcome-tag.is-pm-yes,
.settings-order__order-price-value.is-pm-yes {
  color: var(--accent-blue-base);
}

.settings-order__pm-outcome-tag.is-pm-no,
.settings-order__order-price-value.is-pm-no {
  color: var(--accent-orange-base);
}

.settings-order__order-cell--quantity {
  justify-content: flex-start;
  text-align: left;
}

.settings-order__order-cell--value {
  justify-content: flex-start;
  text-align: left;
}

.settings-order__order-cell--effective-time {
  justify-content: flex-end;
  text-align: right;
}

.settings-order__empty-order-list {
  font-size: 12px;
  color: var(--text-secondary);
}

@media (max-width: 1120px) {
  .settings-order__market-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

</style>
