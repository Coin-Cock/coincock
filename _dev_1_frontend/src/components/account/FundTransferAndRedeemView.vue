<script setup>
import { computed, nextTick, onDeactivated, onUnmounted, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated, usePageRefreshTask } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { useBaseData } from '@/composables/app/useBaseData'
import { usePositionRuntimeStore } from '@/composables/market/usePositionRuntimeStore'
import { useToast } from '@/composables/shared/useToast'
import {
  addSymbolToHistory,
  getSuggestedSymbolByPrefix,
  readSymbolHistory,
  SYMBOL_HISTORY_UPDATED_EVENT,
} from '@/utils/symbolHistory'
import {
  extractFundTransferAssetBase,
  FUND_TRANSFER_SUPPORTED_QUOTE_CURRENCIES,
  FUND_TRANSFER_PRIORITY_ROW_IDS,
  getFundTransferExchangeLayout,
  normalizeFundTransferAssetInput,
  sortFundTransferPositions,
} from '@/constants/account/fundTransferPanel'

const trackPageRefresh = usePageRefreshTask()
const { availableAccounts, loadAccounts } = useBaseData()
const {
  retainRuntimePolling,
  releaseRuntimePolling,
  findBucketRuntimeSnapshot,
  requestSpotEarnPositionsRefresh,
} = usePositionRuntimeStore()
const { addToast } = useToast()
const FUND_TRANSFER_ERROR_TOAST_DURATION = 15000
const FUND_TRANSFER_ENTRY_TOAST_DURATION = 2000

const selectedAccount = ref(localStorage.getItem('trade_fund_transfer_selected_account') || '')
const assetInput = ref('')
const isolatedPairBaseInput = ref('')
const isolatedPairQuoteInput = ref('')
const amountInput = ref('')
const selectedLeftKey = ref('')
const selectedRightKey = ref('')
const selectedEarnPositionId = ref('')
const snapshotAsset = ref('')
const snapshotBalanceMap = ref({})
const symbolHistory = ref([])
const assetInputRef = ref(null)
const isolatedPairBaseInputRef = ref(null)
const isolatedPairQuoteInputRef = ref(null)
const amountInputRef = ref(null)
const earnDisplayNameInputRef = ref(null)
const isLoadingAccounts = ref(false)
const isRefreshingSnapshot = ref(false)
let snapshotRequestNumber = 0
const isTriggeringEarnRefresh = ref(false)
const isSubmitting = ref(false)
const isSavingEarnDisplayName = ref(false)
const matrixRef = ref(null)
const refMap = { left: {}, right: {} }
const connector = ref({ visible: false, x1: 0, y1: 0, x2: 0, y2: 0, bx: 0, by: 0, actionKey: '' })
const isViewActive = ref(false)
const pendingAutoRefreshReason = ref('')
const editingEarnPositionId = ref('')
const editingEarnDisplayNameDraft = ref('')
let isRuntimePollingRetained = false

const EARN_KEY = 'earn'
const STORAGE_PREFIX = 'trade_assets_overview_fund_transfer_redeem_state:'
const QUOTE_CURRENCY_SET = new Set(FUND_TRANSFER_SUPPORTED_QUOTE_CURRENCIES)
const CONNECTOR_BOX_MASK_INSET_X = 0
const CONNECTOR_BOX_MASK_INSET_Y = 0

const EARN_NATURE_LOCKED = 'LOCKED'

const readState = (accountId) => {
  try {
    return JSON.parse(localStorage.getItem(`${STORAGE_PREFIX}${accountId}`) || '{}') || {}
  } catch {
    return {}
  }
}

const saveState = () => {
  const accountId = String(selectedAccount.value || '').trim()
  if (!accountId) return
  try {
    localStorage.setItem(
      `${STORAGE_PREFIX}${accountId}`,
        JSON.stringify({
          assetInput: assetInput.value,
          isolatedPairBaseInput: isolatedPairBaseInput.value,
          isolatedPairQuoteInput: isolatedPairQuoteInput.value,
          selectedLeftKey: selectedLeftKey.value,
          selectedRightKey: selectedRightKey.value,
          selectedEarnPositionId: selectedEarnPositionId.value,
      }),
    )
  } catch {
    // ignore
  }
}

const selectedExchangeId = computed(() => String(selectedAccount.value || '').split('/')[0] || '')
const selectedAccountName = computed(() => String(selectedAccount.value || '').split('/')[1] || '')
const selectedAccountDisplayName = computed(() => {
  const current = availableAccounts.value.find(
    (item) => !item.isBreak && !item.isLayoutSpacer && item.id === selectedAccount.value,
  )
  return String(current?.name || selectedAccountName.value || '').trim()
})
const exchangeLayout = computed(() => getFundTransferExchangeLayout(selectedExchangeId.value))
const leftEarnRow = computed(() => exchangeLayout.value?.earnRow || null)
function getRowBalanceMeta(rowId) {
  const normalizedId = String(rowId || '').trim()
  const rawAmount = String(snapshotBalanceMap.value?.[normalizedId] || '').trim()
  const hasValue = Boolean(rawAmount) && snapshotAsset.value === assetBase.value
  const parsedAmount = hasValue ? Number(rawAmount) : Number.NaN
  return {
    hasValue,
    rawAmount,
    amount: Number.isFinite(parsedAmount) ? parsedAmount : Number.NaN,
  }
}

const transferRows = computed(() =>
  (exchangeLayout.value?.rows || [])
    .map((row, index) => ({ row, index, balance: getRowBalanceMeta(row.id) }))
    .sort((a, b) => {
      const priorityRowId = String(FUND_TRANSFER_PRIORITY_ROW_IDS[selectedExchangeId.value] || '').trim()
      const aPinned = priorityRowId && a.row.id === priorityRowId
      const bPinned = priorityRowId && b.row.id === priorityRowId
      if (aPinned !== bPinned) return aPinned ? -1 : 1
      if (a.balance.hasValue !== b.balance.hasValue) return a.balance.hasValue ? -1 : 1
      if (a.balance.hasValue && b.balance.hasValue) {
        const aAmount = a.balance.amount
        const bAmount = b.balance.amount
        if (Number.isFinite(aAmount) && Number.isFinite(bAmount) && aAmount !== bAmount) return bAmount - aAmount
      }
      return a.index - b.index
    })
    .map((item) => item.row),
)
const leftRow = computed(() => transferRows.value.find((row) => row.id === selectedLeftKey.value) || null)
const rightRow = computed(() => transferRows.value.find((row) => row.id === selectedRightKey.value) || null)
const isEarnMode = computed(() => selectedLeftKey.value === EARN_KEY)
const assetBase = computed(() => extractFundTransferAssetBase(assetInput.value))
const spotRuntimeBucket = computed(() => findBucketRuntimeSnapshot(selectedAccount.value, 'SPOT') || null)
const earnPositions = computed(() => {
  const asset = assetBase.value
  if (!asset) return []
  const rows = Array.isArray(spotRuntimeBucket.value?.earn_positions) ? spotRuntimeBucket.value.earn_positions : []
  return rows
    .map((item) => normalizeRuntimeEarnPosition(item))
    .filter((item) => String(item?.asset || '').trim().toUpperCase() === asset)
})
const suggestedAsset = computed(() => {
  const base = assetBase.value
  if (!base) return ''
  return getSuggestedSymbolByPrefix(symbolHistory.value, base)
})
const suggestedIsolatedPairBase = computed(() => {
  const base = normalizeFundTransferAssetInput(isolatedPairBaseInput.value)
  if (!base) return ''
  return getSuggestedSymbolByPrefix(symbolHistory.value, base)
})
const suggestedIsolatedPairQuote = computed(() => {
  const quote = normalizeFundTransferAssetInput(isolatedPairQuoteInput.value)
  if (!quote) return ''
  return getSuggestedSymbolByPrefix(symbolHistory.value, quote)
})
const suggestedAmountValue = computed(() => {
  if (isEarnMode.value) {
    return String(selectedEarnPosition.value?.redeemableAmount || selectedEarnPosition.value?.amount || '').trim()
  }
  const currentRowId = String(selectedLeftKey.value || '').trim()
  if (!currentRowId) return ''
  return String(snapshotBalanceMap.value?.[currentRowId] || '').trim()
})
const suggestedAmountDisplay = computed(() => {
  if (String(amountInput.value || '').trim()) return ''
  const rawAmount = String(suggestedAmountValue.value || '').trim()
  if (!rawAmount) return '0.00'
  return formatBalanceAmount(rawAmount)
})
const pairRequired = computed(() => Boolean(leftRow.value?.backend?.requiresPair || rightRow.value?.backend?.requiresPair))
const submitLabel = computed(() => {
  if (!assetBase.value) return tGlobal('ui.app.text.fund_transfer_submit_asset_required')
  if (!String(amountInput.value || '').trim()) {
    return isEarnMode.value
      ? tGlobal('ui.app.text.fund_transfer_submit_redeem_amount_required')
      : tGlobal('ui.app.text.fund_transfer_submit_transfer_amount_required')
  }
  return isEarnMode.value
    ? tGlobal('ui.app.text.fund_transfer_submit_redeem')
    : tGlobal('ui.app.text.fund_transfer_submit_transfer')
})
const actionLabelKey = computed(() =>
  isEarnMode.value ? 'ui.app.text.fund_transfer_action_redeem' : 'ui.app.text.fund_transfer_action_transfer',
)
const amountLabelText = computed(() =>
  isEarnMode.value ? tGlobal('ui.app.text.fund_transfer_amount_label_redeem') : tGlobal('ui.app.text.fund_transfer_amount_label_transfer'),
)
const selectedLeftLabel = computed(() => (leftRow.value ? tGlobal(leftRow.value.labelKey) : ''))
const selectedRightLabel = computed(() => (rightRow.value ? tGlobal(rightRow.value.labelKey) : ''))
const isLoadingEarnPositions = computed(() =>
  isEarnMode.value && (isTriggeringEarnRefresh.value || spotRuntimeBucket.value?.earn_refresh_status === 'REFRESHING'),
)

const selectedPairInfo = computed(() => {
  const base = normalizeFundTransferAssetInput(isolatedPairBaseInput.value)
  const quote = normalizeFundTransferAssetInput(isolatedPairQuoteInput.value)
  return {
    base,
    pair: base && quote ? `${base}/${quote}` : '',
    pairSlug: base && quote ? `${base}${quote}` : '',
    quote,
    gatePair: base && quote ? `${base}_${quote}` : '',
  }
})

const decoratedEarnPositions = computed(() =>
  sortFundTransferPositions(
    earnPositions.value.filter((item) => !isOnchainEarnPosition(item)).map((item) => {
      const category = String(item?.category || '').trim()
      const titleKey = getEarnCategoryTitleKey(selectedExchangeId.value, category)
      const displayNameKey = String(item?.displayNameKey || '').trim()
      const displayNameText = displayNameKey ? tGlobal(displayNameKey) : String(item?.displayName || '').trim()
      const id = [selectedExchangeId.value, category, item?.activityId, item?.productId, item?.positionId, item?.tokenIndex, item?.asset].filter(Boolean).join('::')
      return {
        ...item,
        id,
        title: tGlobal(titleKey),
        activityId: String(item?.activityId || item?.productId || item?.positionId || item?.tokenIndex || '').trim(),
        displayName: displayNameText || tGlobal(titleKey),
      }
    }),
  ),
)

const selectedEarnPosition = computed(
  () => decoratedEarnPositions.value.find((item) => item.id === selectedEarnPositionId.value) || decoratedEarnPositions.value[0] || null,
)
const activeEditingEarnPosition = computed(
  () => decoratedEarnPositions.value.find((item) => item.id === editingEarnPositionId.value) || null,
)

const isPairForbiddenMissing = computed(() => pairRequired.value && !selectedPairInfo.value.pairSlug)
const isPairAssetMismatch = computed(() => {
  if (!pairRequired.value || !assetBase.value) return false
  const { base, quote } = selectedPairInfo.value
  if (!base || !quote) return false
  return assetBase.value !== base && assetBase.value !== quote
})
const submitDisabled = computed(() => {
  if (isSubmitting.value || !selectedAccount.value) return true
  if (isLoadingEarnPositions.value) return true
  if (!assetBase.value || !String(amountInput.value || '').trim()) return true
  if (isPairForbiddenMissing.value) return true
  if (isPairAssetMismatch.value) return true
  if (isEarnMode.value && !selectedEarnPosition.value) return true
  if (!isEarnMode.value && selectedLeftKey.value === selectedRightKey.value) return true
  return false
})

function buildSummaryParts(summaryKey, rawValues, accentKeys = []) {
  const entries = Object.entries(rawValues)
  if (!entries.length) return []

  const accentKeySet = new Set(accentKeys)
  const markerMap = new Map()
  const templateValues = {}

  entries.forEach(([key, value], index) => {
    const marker = `__FT_SUMMARY_${index}__`
    templateValues[key] = marker
    markerMap.set(marker, {
      text: String(value ?? ''),
      accent: accentKeySet.has(key),
    })
  })

  const pattern = new RegExp(`(${Array.from(markerMap.keys()).join('|')})`, 'g')
  return tGlobal(summaryKey, templateValues)
    .split(pattern)
    .filter(Boolean)
    .map((chunk) => markerMap.get(chunk) || { text: chunk, accent: false })
}

const transferSummaryParts = computed(() => {
  const accountLabel = selectedAccountDisplayName.value
  const amountText = String(amountInput.value || '').trim()
  if (!accountLabel || !assetBase.value || !amountText) return []

  if (isEarnMode.value) {
    const position = selectedEarnPosition.value
    if (!position || !selectedRightLabel.value) return []
    return buildSummaryParts(
      'ui.app.text.fund_transfer_summary_redeem',
      {
        p0: accountLabel,
        p1: amountText,
        p2: assetBase.value,
        p3: position.displayName || position.title || '--',
        p4: position.activityId || '--',
        p5: selectedRightLabel.value,
      },
      ['p0', 'p1', 'p2', 'p3', 'p5'],
    )
  }

  if (!selectedLeftLabel.value || !selectedRightLabel.value || selectedLeftKey.value === selectedRightKey.value) return []
  return buildSummaryParts(
    'ui.app.text.fund_transfer_summary_transfer',
    {
      p0: accountLabel,
      p1: amountText,
      p2: assetBase.value,
      p3: selectedLeftLabel.value,
      p4: selectedRightLabel.value,
    },
    ['p0', 'p1', 'p2', 'p3', 'p4'],
  )
})

function getDefaultKeys() {
  const rows = transferRows.value
  if (!rows.length) return { left: '', right: '' }
  const left = rows[0]?.id || ''
  const right = rows.find((row) => row.id !== left)?.id || left
  return { left, right }
}

function ensureDistinctSelection(changedSide = 'left') {
  if (!transferRows.value.length) return
  if (selectedLeftKey.value === selectedRightKey.value && selectedLeftKey.value !== EARN_KEY) {
    const fallback = transferRows.value.find((row) => row.id !== selectedLeftKey.value)
    if (!fallback) return
    if (changedSide === 'left') selectedRightKey.value = fallback.id
    else selectedLeftKey.value = fallback.id
  }
}

function persistAndSync() {
  saveState()
  queueConnectorUpdate()
}

function getEarnCategoryTitleKey(exchangeId, category) {
  const normalized = String(category || '').trim().toUpperCase()
  if (String(exchangeId || '').toLowerCase() === 'hyperliquid') return 'ui.app.text.fund_transfer_earn_category_supply'
  if (normalized === 'FLEXIBLE' || normalized === 'FLEXIBLESAVING' || normalized === 'UNI') {
    return 'ui.app.text.fund_transfer_earn_category_flexible'
  }
  return 'ui.app.text.fund_transfer_earn_category_locked'
}

function normalizeEarnNature(value) {
  const normalized = String(value || '').trim().toUpperCase()
  return normalized === EARN_NATURE_LOCKED ? EARN_NATURE_LOCKED : 'FLEXIBLE'
}

function isOnchainEarnPosition(item) {
  return String(item?.category || '').trim().toUpperCase() === 'ONCHAIN'
}

function normalizeRuntimeEarnPosition(item) {
  const raw = item && typeof item.raw === 'object' && !Array.isArray(item.raw) ? item.raw : item
  const productId = String(item?.productId || item?.product_id || '').trim()
  const positionId = String(item?.positionId || item?.position_id || '').trim()
  const tokenIndex = String(item?.tokenIndex || item?.token_index || '').trim()
  const activityId = String(item?.activityId || item?.activity_id || productId || positionId || tokenIndex || item?.asset || '').trim()
  const amount = String(item?.amount_text || item?.amount || '').trim()
  const redeemableAmount = String(item?.redeemableAmount || item?.redeemable_amount || amount).trim()
  const rawAccountType = String(item?.accountType || item?.account_type || '').trim()
  const accountType = rawAccountType.toLowerCase() === 'earn' ? '' : rawAccountType
  const displayName = String(item?.displayName || item?.display_name || activityId || item?.asset || '').trim()
  return {
    ...item,
    raw,
    asset: String(item?.asset || '').trim().toUpperCase(),
    amount,
    redeemableAmount,
    category: String(item?.category || '').trim(),
    productId,
    positionId,
    tokenIndex,
    activityId,
    displayName,
    accountType,
    earnNature: normalizeEarnNature(item?.earnNature || item?.earn_nature),
    earn_nature: normalizeEarnNature(item?.earnNature || item?.earn_nature),
  }
}

function getEarnNatureLabelKey(item) {
  return normalizeEarnNature(item?.earnNature || item?.earn_nature) === EARN_NATURE_LOCKED
    ? 'ui.app.text.fund_transfer_earn_nature_locked'
    : 'ui.app.text.fund_transfer_earn_nature_flexible'
}

function setRef(side, key, el) {
  if (el) refMap[side][key] = el
  else delete refMap[side][key]
}

function loadSymbolHistory() {
  symbolHistory.value = readSymbolHistory()
}

async function retainPositionRuntimePolling() {
  if (isRuntimePollingRetained) return
  isRuntimePollingRetained = true
  await retainRuntimePolling()
}

function releasePositionRuntimePolling() {
  if (!isRuntimePollingRetained) return
  isRuntimePollingRetained = false
  releaseRuntimePolling()
}

async function triggerSpotEarnPositionsRefresh({ afterAction = false } = {}) {
  if (!selectedAccount.value || isTriggeringEarnRefresh.value) return
  isTriggeringEarnRefresh.value = true
  try {
    await requestSpotEarnPositionsRefresh(selectedAccount.value)
  } catch (error) {
    addToast({
      preference: 'earn_position_refresh',
      title: tGlobal(afterAction
        ? 'ui.app.text.fund_transfer_refresh_failed_title'
        : 'ui.app.text.fund_transfer_error_title'),
      message: afterAction
        ? tGlobal('ui.app.text.fund_transfer_earn_positions_failed')
        : getApiErrorMessage(error, 'ui.app.text.fund_transfer_earn_positions_failed'),
      type: afterAction ? 'warning' : 'error',
      duration: FUND_TRANSFER_ERROR_TOAST_DURATION,
    })
  } finally {
    isTriggeringEarnRefresh.value = false
  }
}

function createConnectorState(partial = {}) {
  return {
    visible: false,
    x1: 0,
    y1: 0,
    x2: 0,
    y2: 0,
    bx: 0,
    by: 0,
    actionKey: actionLabelKey.value,
    ...partial,
  }
}

function queueConnectorUpdate() {
  nextTick(() => {
    updateConnector()
    if (typeof window !== 'undefined') {
      requestAnimationFrame(() => updateConnector())
    }
  })
}

function updateConnector() {
  const root = matrixRef.value
  const leftEl = selectedLeftKey.value === EARN_KEY ? refMap.left[EARN_KEY] : refMap.left[selectedLeftKey.value]
  const rightEl = refMap.right[selectedRightKey.value]
  if (!root || !leftEl || !rightEl || selectedLeftKey.value === selectedRightKey.value) {
    connector.value = createConnectorState()
    return
  }
  const rootRect = root.getBoundingClientRect()
  const leftRect = leftEl.getBoundingClientRect()
  const rightRect = rightEl.getBoundingClientRect()
  const x1 = leftRect.right - rootRect.left
  const y1 = leftRect.top + leftRect.height / 2 - rootRect.top
  const x2 = rightRect.left - rootRect.left
  const y2 = rightRect.top + rightRect.height / 2 - rootRect.top
  const bx = (x1 + x2) / 2
  const by = (y1 + y2) / 2
  connector.value = createConnectorState({
    visible: true,
    x1,
    y1,
    x2,
    y2,
    bx,
    by,
    actionKey: actionLabelKey.value,
  })
}

function clearFundSnapshot({ clearPositions = true } = {}) {
  snapshotAsset.value = ''
  snapshotBalanceMap.value = {}
  if (clearPositions) {
    selectedEarnPositionId.value = ''
  }
}

function applySnapshot(snapshot) {
  const nextAsset = String(snapshot?.asset || '').trim().toUpperCase()
  const nextBalances = {}
  for (const item of Array.isArray(snapshot?.balances) ? snapshot.balances : []) {
    const rowId = String(item?.rowId || '').trim()
    const amountText = String(item?.amount || '').trim()
    if (!rowId || !amountText) continue
    nextBalances[rowId] = amountText
  }
  snapshotAsset.value = nextAsset
  snapshotBalanceMap.value = nextBalances
  if (!decoratedEarnPositions.value.some((item) => item.id === selectedEarnPositionId.value)) {
    selectedEarnPositionId.value = decoratedEarnPositions.value[0]?.id || ''
  }
}

function formatBalanceAmount(amountText) {
  const text = String(amountText || '').trim()
  if (!text) return ''
  if (QUOTE_CURRENCY_SET.has(assetBase.value)) {
    const normalized = text.startsWith('-') ? text.slice(1) : text
    const [integerPart = '0', fractionPart = ''] = normalized.split('.')
    const fixedFraction = `${fractionPart || ''}00`.slice(0, 2)
    const result = `${integerPart}.${fixedFraction}`
    return text.startsWith('-') ? `-${result}` : result
  }
  return text
}

function getRowBalanceText(rowId) {
  const { hasValue, rawAmount } = getRowBalanceMeta(rowId)
  if (!hasValue || !assetBase.value) return ''
  return `${formatBalanceAmount(rawAmount)} ${assetBase.value}`
}

function getEarnPositionAmountText(item) {
  const rawAmount = String(item?.amount || item?.redeemableAmount || '').trim()
  if (!rawAmount) return '--'
  return `${formatBalanceAmount(rawAmount)} ${item?.asset || assetBase.value || ''}`.trim()
}

function handleAssetInput(event) {
  const nextValue = normalizeFundTransferAssetInput(event?.target?.value ?? '')
  if (nextValue !== assetInput.value) clearFundSnapshot()
  assetInput.value = nextValue
  persistAndSync()
}

function handleIsolatedPairBaseInput(event) {
  const nextValue = normalizeFundTransferAssetInput(event?.target?.value ?? '')
  if (nextValue !== isolatedPairBaseInput.value) clearFundSnapshot()
  isolatedPairBaseInput.value = nextValue
  persistAndSync()
}

function handleIsolatedPairQuoteInput(event) {
  const nextValue = normalizeFundTransferAssetInput(event?.target?.value ?? '')
  if (nextValue !== isolatedPairQuoteInput.value) clearFundSnapshot()
  isolatedPairQuoteInput.value = nextValue
  persistAndSync()
}

function selectInputText(input) {
  if (!input || typeof input.select !== 'function') return
  requestAnimationFrame(() => input.select())
}

function focusAndSelectInput(targetRef) {
  const input = targetRef?.value
  if (!input || typeof input.focus !== 'function') return
  input.focus()
  selectInputText(input)
}

function handleAssetFieldKeydown(event) {
  if (event?.key !== 'Enter' && event?.key !== 'ArrowRight') return
  event.preventDefault()
  focusAndSelectInput(pairRequired.value ? isolatedPairBaseInputRef : amountInputRef)
}

function handleIsolatedPairBaseFieldKeydown(event) {
  if (event?.key === 'ArrowLeft') {
    event.preventDefault()
    focusAndSelectInput(assetInputRef)
    return
  }
  if (event?.key !== 'Enter' && event?.key !== 'ArrowRight') return
  event.preventDefault()
  focusAndSelectInput(isolatedPairQuoteInputRef)
}

function handleIsolatedPairQuoteFieldKeydown(event) {
  if (event?.key === 'ArrowLeft') {
    event.preventDefault()
    focusAndSelectInput(isolatedPairBaseInputRef)
    return
  }
  if (event?.key !== 'Enter' && event?.key !== 'ArrowRight') return
  event.preventDefault()
  focusAndSelectInput(amountInputRef)
}

function handleAmountFieldKeydown(event) {
  if (pairRequired.value && (event?.key === 'Enter' || event?.key === 'ArrowRight' || event?.key === 'ArrowDown')) {
    event.preventDefault()
    focusAndSelectInput(isolatedPairBaseInputRef)
    return
  }
  if (event?.key !== 'ArrowLeft') return
  event.preventDefault()
  focusAndSelectInput(pairRequired.value ? isolatedPairQuoteInputRef : assetInputRef)
}

function handleAmountTab(event) {
  const suggestion = String(suggestedAmountValue.value || '').trim()
  if (!suggestion) return
  event.preventDefault()
  amountInput.value = suggestion
}

function handleAssetTab(event) {
  const suggestion = String(suggestedAsset.value || '').trim()
  if (!suggestion) return
  event.preventDefault()
  if (suggestion !== assetInput.value) clearFundSnapshot()
  assetInput.value = suggestion
  persistAndSync()
}

function handleIsolatedPairBaseTab(event) {
  const suggestion = String(suggestedIsolatedPairBase.value || '').trim()
  if (!suggestion) return
  event.preventDefault()
  if (suggestion !== isolatedPairBaseInput.value) clearFundSnapshot()
  isolatedPairBaseInput.value = suggestion
  persistAndSync()
}

function handleIsolatedPairQuoteTab(event) {
  const suggestion = String(suggestedIsolatedPairQuote.value || '').trim()
  if (!suggestion) return
  event.preventDefault()
  if (suggestion !== isolatedPairQuoteInput.value) clearFundSnapshot()
  isolatedPairQuoteInput.value = suggestion
  persistAndSync()
}

function onLeftKeyChange(key) {
  selectedLeftKey.value = key
  ensureDistinctSelection('left')
  persistAndSync()
  if (key === EARN_KEY) {
    pendingAutoRefreshReason.value = ''
    void triggerSpotEarnPositionsRefresh()
  }
}

function onRightKeyChange(key) {
  if (key === selectedLeftKey.value) return
  selectedRightKey.value = key
  ensureDistinctSelection('right')
  persistAndSync()
}

function onLeftEarnSelect(id) {
  selectedEarnPositionId.value = id
  saveState()
}

async function focusEarnDisplayNameInput() {
  await nextTick()
  if (!(earnDisplayNameInputRef.value instanceof HTMLInputElement)) return
  earnDisplayNameInputRef.value.focus()
  earnDisplayNameInputRef.value.select()
}

function startEarnDisplayNameEdit(item, event) {
  event?.preventDefault?.()
  event?.stopPropagation?.()
  const itemId = String(item?.id || '').trim()
  if (!itemId) return
  editingEarnPositionId.value = itemId
  editingEarnDisplayNameDraft.value = String(item?.displayName || item?.activityId || '').trim()
  void focusEarnDisplayNameInput()
}

function cancelEarnDisplayNameEdit() {
  editingEarnPositionId.value = ''
  editingEarnDisplayNameDraft.value = ''
}

async function confirmEarnDisplayNameEdit(item) {
  if (isSavingEarnDisplayName.value) return
  const exchange = String(selectedExchangeId.value || '').trim()
  const activityId = String(item?.activityId || '').trim()
  const displayName = String(editingEarnDisplayNameDraft.value || '').trim()
  if (!exchange || !activityId || !displayName) return
  isSavingEarnDisplayName.value = true
  try {
    await api.post('/account/fund-transfer/earn-display-name', {
      exchange,
      activityId,
      displayName,
    })
    cancelEarnDisplayNameEdit()
    await triggerSpotEarnPositionsRefresh()
  } catch (error) {
    addToast({
      preference: 'earn_display_name',
      title: tGlobal('ui.app.text.fund_transfer_error_title'),
      message: getApiErrorMessage(error, 'ui.app.text.fund_transfer_earn_display_name_save_failed'),
      type: 'error',
      duration: FUND_TRANSFER_ERROR_TOAST_DURATION,
    })
  } finally {
    isSavingEarnDisplayName.value = false
  }
}

function buildRefreshParams(reason) {
  return {
    exchange: selectedExchangeId.value,
    account: selectedAccountName.value,
    asset: assetBase.value || undefined,
    pairSlug: selectedPairInfo.value.pairSlug || undefined,
    currencyPair: selectedPairInfo.value.gatePair || undefined,
    includeEarnPositions: isEarnMode.value ? false : undefined,
    reason,
  }
}

async function requestSnapshot({ reason = 'manual', writeHistory = false } = {}) {
  if (!selectedExchangeId.value || !selectedAccountName.value) return
  const params = buildRefreshParams(reason)
  const refreshContext = JSON.stringify(params)
  const requestNumber = ++snapshotRequestNumber
  const isCurrent = () => requestNumber === snapshotRequestNumber
    && refreshContext === JSON.stringify(buildRefreshParams(reason))
  isRefreshingSnapshot.value = true
  try {
    const response = await api.get('/account/fund-transfer/snapshot', {
      params,
      timeout: 20000,
    })
    if (!isCurrent()) return
    applySnapshot(response?.data?.snapshot)
    if (writeHistory && assetBase.value) addSymbolToHistory(assetInput.value || assetBase.value)
  } catch (error) {
    if (isCurrent()) {
      addToast({
        preference: 'fund_refresh',
        title: tGlobal(reason === 'post_action'
          ? 'ui.app.text.fund_transfer_refresh_failed_title'
          : 'ui.app.text.fund_transfer_error_title'),
        message: reason === 'post_action'
          ? tGlobal('ui.app.text.fund_transfer_refresh_failed')
          : getApiErrorMessage(error, 'ui.app.text.fund_transfer_refresh_failed'),
        type: reason === 'post_action' ? 'warning' : 'error',
        duration: FUND_TRANSFER_ERROR_TOAST_DURATION,
      })
    }
  } finally {
    if (requestNumber === snapshotRequestNumber) {
      isRefreshingSnapshot.value = false
      if (pendingAutoRefreshReason.value && isViewActive.value) void runPendingAutoRefresh()
    }
  }
}

function scheduleAutoRefresh(reason) {
  pendingAutoRefreshReason.value = String(reason || '').trim()
}

async function runPendingAutoRefresh() {
  if (!isViewActive.value || isRefreshingSnapshot.value) return
  const reason = String(pendingAutoRefreshReason.value || '').trim()
  if (!reason || !selectedExchangeId.value || !selectedAccountName.value) return
  pendingAutoRefreshReason.value = ''
  if (isEarnMode.value) {
    await triggerSpotEarnPositionsRefresh()
    return
  }
  await requestSnapshot({ reason })
}

async function handleManualRefresh() {
  await requestSnapshot({ reason: 'manual', writeHistory: true })
  if (isEarnMode.value) void triggerSpotEarnPositionsRefresh()
}

function buildTransferRequestPayload() {
  if (selectedLeftKey.value === selectedRightKey.value) {
    throw new Error(tGlobal('ui.app.text.fund_transfer_error_same_account'))
  }
  const pairSlug = selectedPairInfo.value.pairSlug || undefined
  return {
    exchange: selectedExchangeId.value,
    account: selectedAccountName.value,
    asset: assetBase.value,
    amount: String(amountInput.value || '').trim(),
    fromRowId: selectedLeftKey.value,
    toRowId: selectedRightKey.value,
    pairSlug,
    symbol: pairSlug,
    currencyPair: selectedPairInfo.value.gatePair || undefined,
  }
}

function buildRedeemRequestPayload() {
  const exchangeId = selectedExchangeId.value
  const position = selectedEarnPosition.value
  if (!position) throw new Error(tGlobal('ui.app.text.fund_transfer_error_earn_position_required'))

  const amountText = String(amountInput.value || '').trim()
  const asset = assetBase.value
  const routeContext = {
    targetRowId: selectedRightKey.value,
    pairSlug: selectedPairInfo.value.pairSlug || undefined,
    currencyPair: selectedPairInfo.value.gatePair || undefined,
  }

  if (exchangeId === 'binance') {
    const category = String(position.category || '').trim().toUpperCase()
    if (category === 'FLEXIBLE' || category === 'FLEXIBLESAVING' || category === 'UNI') {
      return {
        exchange: exchangeId,
        account: selectedAccountName.value,
        asset,
        category: 'FLEXIBLE',
        productId: position.productId,
        amount: amountText,
        redeemAll: false,
        ...routeContext,
      }
    }
    return {
      exchange: exchangeId,
      account: selectedAccountName.value,
      asset,
      amount: amountText,
      category: 'LOCKED',
      positionId: position.positionId,
      ...routeContext,
    }
  }

  if (exchangeId === 'okx') {
    const rate = String(position.raw?.rate || position.raw?.annualizedRate || position.raw?.apr || '').trim()
    if (!rate) throw new Error(tGlobal('ui.app.text.fund_transfer_error_earn_rate_required'))
    return {
      exchange: exchangeId,
      account: selectedAccountName.value,
      asset,
      amount: amountText,
      rate,
      ...routeContext,
    }
  }

  if (exchangeId === 'bybit') {
    return {
      exchange: exchangeId,
      account: selectedAccountName.value,
      asset,
      amount: amountText,
      category: String(position.category || 'FlexibleSaving'),
      productId: position.productId,
      accountType: position.accountType || 'FUND',
      ...routeContext,
    }
  }

  if (exchangeId === 'bitget') {
    return {
      exchange: exchangeId,
      account: selectedAccountName.value,
      asset,
      amount: amountText,
      productId: position.productId,
      periodType: String(position.category || 'flexible'),
      orderId: position.positionId || position.raw?.orderId || '',
      ...routeContext,
    }
  }

  if (exchangeId === 'gateio') {
    const category = String(position.category || '').trim().toUpperCase()
    return {
      ...(category === 'FIXED_TERM'
        ? {
            exchange: exchangeId,
            account: selectedAccountName.value,
            asset,
            amount: amountText,
            category: 'FIXED_TERM',
            orderId: position.positionId || position.raw?.orderId || '',
          }
        : {
            exchange: exchangeId,
            account: selectedAccountName.value,
            category: 'UNI',
            asset,
            amount: amountText,
          }),
      ...routeContext,
    }
  }

  if (exchangeId === 'hyperliquid') {
    if (!String(position.tokenIndex || '').trim()) throw new Error(tGlobal('ui.app.text.fund_transfer_error_earn_position_required'))
    return {
      exchange: exchangeId,
      account: selectedAccountName.value,
      asset,
      amount: amountText,
      tokenIndex: position.tokenIndex,
      ...routeContext,
    }
  }

  throw new Error(tGlobal('ui.app.text.fund_transfer_error_exchange_unsupported'))
}

function getApiErrorMessage(error, fallbackKey) {
  const detail = error?.response?.data?.detail
  const message = error?.response?.data?.message
  const objectToText = (value) => {
    if (typeof value === 'string') return value
    if (value && typeof value === 'object') {
      try {
        return JSON.stringify(value)
      } catch {
        return String(value)
      }
    }
    return String(value || '')
  }
  const rawMessage = objectToText(detail || message || error?.message || '').trim()
  if (/code=-5011/i.test(rawMessage) && /this asset is not supported/i.test(rawMessage)) {
    return tGlobal('ui.app.text.fund_transfer_error_asset_not_supported')
  }
  return rawMessage || tGlobal(fallbackKey)
}

function showFundTransferEntryToast() {
  addToast({
    preference: 'fund_entry',
    title: tGlobal('ui.app.text.fund_transfer_entry_notice_title'),
    message: tGlobal('ui.app.text.fund_transfer_entry_notice_message'),
    type: 'warning',
    duration: FUND_TRANSFER_ENTRY_TOAST_DURATION,
  })
}

async function handleSubmit() {
  if (submitDisabled.value || isSubmitting.value) return
  const earnMode = isEarnMode.value
  const refreshContext = JSON.stringify(buildRefreshParams('post_action'))
  const submittedAmount = amountInput.value
  const stillOnSubmittedContext = () => refreshContext === JSON.stringify(buildRefreshParams('post_action'))
  const clearSubmittedAmount = () => {
    if (stillOnSubmittedContext() && amountInput.value === submittedAmount) amountInput.value = ''
  }
  const refreshAfterAction = () => {
    if (!stillOnSubmittedContext()) return
    void requestSnapshot({ reason: 'post_action' })
    if (earnMode) void triggerSpotEarnPositionsRefresh({ afterAction: true })
  }
  let requestId
  isSubmitting.value = true
  try {
    const payload = earnMode ? buildRedeemRequestPayload() : buildTransferRequestPayload()
    requestId = crypto.randomUUID()
    const path = earnMode ? '/account/fund-transfer/earn-redeem' : '/account/fund-transfer/transfer-chain'
    const { data } = await api.post(path, { ...payload, requestId }, { timeout: 70000 })
    if (data?.requestId !== requestId || (!data.success && !data.partialSuccess)) throw new Error()
    clearSubmittedAmount()
    if (data.partialSuccess) {
      addToast({
        preference: 'fund_partial',
        title: tGlobal('ui.app.text.fund_transfer_partial_success_title'),
        message: tGlobal('ui.app.text.fund_transfer_partial_redeem_message'),
        type: 'warning',
        duration: FUND_TRANSFER_ERROR_TOAST_DURATION,
      })
    } else {
      addToast({
        preference: 'fund_success',
        title: tGlobal('ui.app.text.fund_transfer_success_title'),
        message: tGlobal(earnMode
          ? 'ui.app.text.fund_transfer_success_redeem_message'
          : 'ui.app.text.fund_transfer_success_transfer_message'),
        type: 'success',
        duration: 2600,
      })
    }
    refreshAfterAction()
  } catch (error) {
    const detail = error?.response?.data?.detail
    const status = error?.response?.status
    const unknown = detail?.code === 'fund_outcome_unknown'
      || (requestId && detail?.code !== 'fund_submission_failed' && (!error?.response || status >= 500))
    const partial = detail?.code === 'fund_partial_success'
    const fallbackKey = earnMode ? 'ui.app.text.fund_transfer_redeem_failed' : 'ui.app.text.fund_transfer_transfer_failed'
    if (unknown || partial) {
      clearSubmittedAmount()
      const values = { requestId, count: detail?.completedSteps ?? 0 }
      addToast({
        preference: unknown ? 'fund_unknown' : 'fund_partial',
        title: tGlobal(unknown
          ? 'ui.app.text.fund_transfer_unknown_title'
          : 'ui.app.text.fund_transfer_partial_success_title'),
        message: tGlobal(unknown
          ? (values.count ? 'ui.app.text.fund_transfer_partial_unknown_message' : 'ui.app.text.fund_transfer_unknown_message')
          : 'ui.app.text.fund_transfer_partial_message', values),
        type: 'warning',
        duration: FUND_TRANSFER_ERROR_TOAST_DURATION,
      })
      if (values.count) refreshAfterAction()
      return
    }
    addToast({
      preference: 'fund_failure',
      title: tGlobal('ui.app.text.fund_transfer_error_title'),
      message: detail?.code === 'fund_request_id_conflict'
        ? tGlobal('ui.app.text.fund_transfer_request_id_conflict')
        : detail?.code === 'fund_submission_failed'
          ? detail.message || tGlobal(fallbackKey)
          : getApiErrorMessage(error, fallbackKey),
      type: 'error',
      duration: FUND_TRANSFER_ERROR_TOAST_DURATION,
    })
  } finally {
    isSubmitting.value = false
  }
}

function restoreAccountState() {
  const accountId = String(selectedAccount.value || '').trim()
  if (!accountId) return
  const saved = readState(accountId)
  const defaults = getDefaultKeys()
  assetInput.value = String(saved.assetInput || '')
  isolatedPairBaseInput.value = String(saved.isolatedPairBaseInput || '')
  isolatedPairQuoteInput.value = String(saved.isolatedPairQuoteInput || '')
  amountInput.value = ''
  selectedLeftKey.value =
    saved.selectedLeftKey === EARN_KEY
      ? EARN_KEY
      : transferRows.value.some((row) => row.id === saved.selectedLeftKey)
        ? String(saved.selectedLeftKey || '')
        : defaults.left
  selectedRightKey.value =
    transferRows.value.some((row) => row.id === saved.selectedRightKey) &&
    String(saved.selectedRightKey || '') !== selectedLeftKey.value
      ? String(saved.selectedRightKey || '')
      : defaults.right
  selectedEarnPositionId.value = String(saved.selectedEarnPositionId || '')
  ensureDistinctSelection('left')
  queueConnectorUpdate()
}

function loadAccountsAndSync() {
  isLoadingAccounts.value = true
  return loadAccounts(selectedAccount).finally(() => {
    isLoadingAccounts.value = false
    if (isViewActive.value) void trackPageRefresh(runPendingAutoRefresh)
  })
}

watch(
  availableAccounts,
  (list) => {
    if (!list?.length) return
    if (!list.some((item) => !item.isBreak && item.id === selectedAccount.value)) {
      const first = list.find((item) => !item.isBreak)
      if (first) selectedAccount.value = first.id
    }
  },
  { immediate: true },
)

watch(
  selectedAccount,
  (next) => {
    if (!next) return
    try {
      localStorage.setItem('trade_fund_transfer_selected_account', next)
    } catch {
      // ignore
    }
    restoreAccountState()
    clearFundSnapshot()
    if (isViewActive.value) {
      scheduleAutoRefresh('account_change')
      void trackPageRefresh(runPendingAutoRefresh)
    }
  },
  { immediate: true },
)

watch(
  [selectedLeftKey, selectedRightKey, selectedEarnPositionId],
  () => {
    saveState()
    queueConnectorUpdate()
  },
  { deep: true },
)

watch(
  decoratedEarnPositions,
  (rows) => {
    if (rows.some((item) => item.id === selectedEarnPositionId.value)) return
    selectedEarnPositionId.value = rows[0]?.id || ''
  },
  { deep: true },
)

watch(
  [snapshotBalanceMap, earnPositions, isLoadingEarnPositions],
  () => {
    queueConnectorUpdate()
  },
  { deep: true },
)

watch(assetInput, () => {
  saveState()
  queueConnectorUpdate()
})

watch([isolatedPairBaseInput, isolatedPairQuoteInput], () => {
  saveState()
  queueConnectorUpdate()
})

watch(
  transferRows,
  () => {
    const defaults = getDefaultKeys()
    if (!transferRows.value.some((row) => row.id === selectedLeftKey.value) && selectedLeftKey.value !== EARN_KEY) {
      selectedLeftKey.value = defaults.left
    }
    if (!transferRows.value.some((row) => row.id === selectedRightKey.value) || selectedLeftKey.value === selectedRightKey.value) {
      selectedRightKey.value = defaults.right
    }
    ensureDistinctSelection('left')
    queueConnectorUpdate()
  },
  { immediate: true },
)

let symbolHistoryListener = null

onMounted(async () => {
  loadSymbolHistory()
  if (typeof window !== 'undefined') {
    symbolHistoryListener = () => loadSymbolHistory()
    window.addEventListener(SYMBOL_HISTORY_UPDATED_EVENT, symbolHistoryListener)
    window.addEventListener('resize', queueConnectorUpdate)
  }
  const stored = String(localStorage.getItem('trade_fund_transfer_selected_account') || '').trim()
  if (stored) selectedAccount.value = stored
  await loadAccountsAndSync()
  await nextTick()
  queueConnectorUpdate()
  if (isViewActive.value) await runPendingAutoRefresh()
})

onActivated(() => {
  isViewActive.value = true
  clearFundSnapshot()
  showFundTransferEntryToast()
  scheduleAutoRefresh('open')
  return Promise.all([retainPositionRuntimePolling(), runPendingAutoRefresh()])
})

onDeactivated(() => {
  isViewActive.value = false
  clearFundSnapshot()
  releasePositionRuntimePolling()
})

onUnmounted(() => {
  releasePositionRuntimePolling()
  if (typeof window !== 'undefined') {
    if (symbolHistoryListener) window.removeEventListener(SYMBOL_HISTORY_UPDATED_EVENT, symbolHistoryListener)
    window.removeEventListener('resize', queueConnectorUpdate)
  }
})
</script>

<template>
  <section class="trade-panel fund-transfer-panel">
    <div class="form-item account-header">
      <div class="account-selector-group full-width">
        <template v-for="(acc, index) in availableAccounts" :key="`${acc.id || index}`">
          <div v-if="acc.isLayoutSpacer" class="account-flex-row-spacer"></div>
          <div
            v-else-if="acc.isBreak"
            class="flex-break"
            :class="{ 'account-flex-empty-row': acc.isEmptyRow }"
          ></div>
          <template v-else>
            <input
              :id="`ft-account-${acc.id}`"
              v-model="selectedAccount"
              class="account-radio-input"
              type="radio"
              :value="acc.id"
            />
            <label :for="`ft-account-${acc.id}`" class="account-radio-label">
              {{ acc.name }}
            </label>
          </template>
        </template>
      </div>
    </div>

    <div class="fund-transfer-panel__inputs">
      <div class="fund-transfer-panel__inline-fields">
        <div class="fund-transfer-panel__inline-group fund-transfer-panel__inline-group--asset">
          <label class="fund-transfer-panel__inline-label">{{ $t('ui.app.text.fund_transfer_asset_label') }}</label>
          <div class="input-wrapper smart-input-wrapper settings-inline-input-shell fund-transfer-panel__inline-input">
            <input
              class="no-border symbol-input ghost-input"
              :value="suggestedAsset"
              autocomplete="off"
              disabled
            />
            <input
              class="no-border symbol-input real-input"
              ref="assetInputRef"
              :value="normalizeFundTransferAssetInput(assetInput)"
              :placeholder="$t('ui.app.text.fund_transfer_asset_placeholder')"
              autocomplete="off"
              spellcheck="false"
              @input="handleAssetInput"
              @keydown="handleAssetFieldKeydown"
              @keydown.tab.prevent="handleAssetTab"
            />
          </div>
        </div>

        <div class="fund-transfer-panel__inline-group fund-transfer-panel__inline-group--amount">
          <label class="fund-transfer-panel__inline-label">{{ amountLabelText }}</label>
          <div class="input-wrapper smart-input-wrapper settings-inline-input-shell fund-transfer-panel__inline-input">
            <input
              class="no-border symbol-input ghost-input fund-transfer-panel__amount-input"
              :value="suggestedAmountDisplay"
              autocomplete="off"
              disabled
            />
            <input
              ref="amountInputRef"
              v-model="amountInput"
              class="no-border symbol-input real-input fund-transfer-panel__amount-input"
              v-number-input
              type="number"
              step="any"
              min="0"
              autocomplete="off"
              placeholder=""
              @keydown="handleAmountFieldKeydown"
              @keydown.tab="handleAmountTab"
            />
          </div>
        </div>

        <button
          type="button"
          class="compact-gold-action fund-transfer-panel__refresh-btn"
          :disabled="isRefreshingSnapshot || !selectedAccount"
          @click="handleManualRefresh"
        >
          {{ $t('ui.app.text.fund_transfer_refresh_button') }}
        </button>
      </div>

      <div v-if="pairRequired" class="fund-transfer-panel__pair-row">
        <div class="fund-transfer-panel__inline-group fund-transfer-panel__inline-group--isolated-pair">
          <label class="fund-transfer-panel__inline-label">{{ $t('ui.app.text.fund_transfer_isolated_pair_label') }}</label>
          <div class="fund-transfer-panel__pair-inputs">
            <div class="input-wrapper smart-input-wrapper settings-inline-input-shell fund-transfer-panel__pair-input-shell">
              <input
                class="no-border symbol-input ghost-input fund-transfer-panel__pair-input"
                :value="suggestedIsolatedPairBase"
                autocomplete="off"
                disabled
              />
              <input
                ref="isolatedPairBaseInputRef"
                class="no-border symbol-input real-input fund-transfer-panel__pair-input"
                :value="normalizeFundTransferAssetInput(isolatedPairBaseInput)"
                :placeholder="$t('ui.app.text.fund_transfer_isolated_pair_base_placeholder')"
                autocomplete="off"
                spellcheck="false"
                @input="handleIsolatedPairBaseInput"
                @keydown="handleIsolatedPairBaseFieldKeydown"
                @keydown.tab.prevent="handleIsolatedPairBaseTab"
              />
            </div>
            <span class="fund-transfer-panel__pair-slash">/</span>
            <div class="input-wrapper smart-input-wrapper settings-inline-input-shell fund-transfer-panel__pair-input-shell">
              <input
                class="no-border symbol-input ghost-input fund-transfer-panel__pair-input"
                :value="suggestedIsolatedPairQuote"
                autocomplete="off"
                disabled
              />
              <input
                ref="isolatedPairQuoteInputRef"
                class="no-border symbol-input real-input fund-transfer-panel__pair-input"
                :value="normalizeFundTransferAssetInput(isolatedPairQuoteInput)"
                :placeholder="$t('ui.app.text.fund_transfer_isolated_pair_quote_placeholder')"
                autocomplete="off"
                spellcheck="false"
                @input="handleIsolatedPairQuoteInput"
                @keydown="handleIsolatedPairQuoteFieldKeydown"
                @keydown.tab.prevent="handleIsolatedPairQuoteTab"
              />
            </div>
          </div>
        </div>
      </div>
    </div>

    <div ref="matrixRef" class="fund-transfer-panel__matrix">
      <div class="fund-transfer-panel__matrix-head">
        <div class="fund-transfer-panel__matrix-head-left">{{ $t('ui.app.text.fund_transfer_source_label') }}</div>
        <div></div>
        <div class="fund-transfer-panel__matrix-head-right">{{ $t('ui.app.text.fund_transfer_target_label') }}</div>
      </div>

      <div
        v-for="row in transferRows"
        :key="row.id"
        class="fund-transfer-panel__row"
        :class="{ 'is-compact-row': !getRowBalanceText(row.id) }"
      >
        <div class="fund-transfer-panel__cell">
          <input
            :id="`ft-left-${row.id}`"
            :name="`ft-left-${selectedExchangeId}`"
            class="account-radio-input"
            type="radio"
            :checked="selectedLeftKey === row.id"
            @change="() => onLeftKeyChange(row.id)"
          />
          <label
            :ref="(el) => setRef('left', row.id, el)"
            :for="`ft-left-${row.id}`"
            class="account-radio-label fund-transfer-panel__option-card"
            :class="{ 'is-active-row': selectedLeftKey === row.id, 'has-balance': Boolean(getRowBalanceText(row.id)) }"
          >
            <div class="fund-transfer-panel__option-title">{{ $t(row.labelKey) }}</div>
            <div v-if="row.noteKey" class="fund-transfer-panel__option-note">
              {{ $t(row.noteKey) }}
            </div>
            <div v-if="getRowBalanceText(row.id)" class="fund-transfer-panel__option-balance">
              {{ getRowBalanceText(row.id) }}
            </div>
          </label>
        </div>

        <div class="fund-transfer-panel__connector-gap"></div>

        <div class="fund-transfer-panel__cell fund-transfer-panel__cell--right">
          <input
            :id="`ft-right-${row.id}`"
            :name="`ft-right-${selectedExchangeId}`"
            class="account-radio-input"
            type="radio"
            :checked="selectedRightKey === row.id"
            :disabled="selectedLeftKey === row.id"
            @change="() => onRightKeyChange(row.id)"
          />
          <label
            :ref="(el) => setRef('right', row.id, el)"
            :for="`ft-right-${row.id}`"
            class="account-radio-label fund-transfer-panel__option-card"
            :class="{
              'is-active-row': selectedRightKey === row.id,
              'is-disabled': selectedLeftKey === row.id,
              'has-balance': Boolean(getRowBalanceText(row.id)),
            }"
          >
            <div class="fund-transfer-panel__option-title">{{ $t(row.labelKey) }}</div>
            <div v-if="row.noteKey" class="fund-transfer-panel__option-note">
              {{ $t(row.noteKey) }}
            </div>
            <div v-if="getRowBalanceText(row.id)" class="fund-transfer-panel__option-balance">
              {{ getRowBalanceText(row.id) }}
            </div>
          </label>
        </div>
      </div>

      <div class="fund-transfer-panel__row fund-transfer-panel__row--earn">
        <div class="fund-transfer-panel__cell">
          <input
            id="ft-left-earn"
            name="ft-left-earn"
            class="account-radio-input"
            type="radio"
            :checked="selectedLeftKey === EARN_KEY"
            @change="() => onLeftKeyChange(EARN_KEY)"
          />
          <label
            :ref="(el) => setRef('left', EARN_KEY, el)"
            for="ft-left-earn"
            class="account-radio-label fund-transfer-panel__option-card fund-transfer-panel__option-card--earn"
            :class="{ 'is-active-row': selectedLeftKey === EARN_KEY }"
          >
            <div class="fund-transfer-panel__option-title">
              {{ $t(leftEarnRow?.labelKey || 'ui.app.text.fund_transfer_option_earn') }}
            </div>
          </label>
        </div>
        <div class="fund-transfer-panel__connector-gap"></div>
        <div class="fund-transfer-panel__cell fund-transfer-panel__cell--right"></div>
      </div>

      <svg
        v-if="connector.visible"
        class="fund-transfer-panel__connector-svg"
        :viewBox="`0 0 ${matrixRef?.clientWidth || 1} ${matrixRef?.clientHeight || 1}`"
        preserveAspectRatio="none"
      >
        <defs>
          <marker
            id="fund-transfer-connector-arrow"
            markerWidth="8"
            markerHeight="8"
            refX="7"
            refY="4"
            orient="auto"
            markerUnits="userSpaceOnUse"
          >
            <path d="M0 0 L8 4 L0 8 Z" fill="var(--accent-gold)" />
          </marker>
        </defs>
        <line
          :x1="connector.x1"
          :y1="connector.y1"
          :x2="connector.x2"
          :y2="connector.y2"
          class="fund-transfer-panel__connector-line"
          marker-end="url(#fund-transfer-connector-arrow)"
        />
      </svg>

      <button
        v-if="connector.visible"
        type="button"
        tabindex="-1"
        class="action-btn fund-transfer-panel__connector-box"
        @click="handleSubmit"
        :style="{
          left: `${connector.bx}px`,
          top: `${connector.by}px`,
          '--ft-connector-mask-inset-x': `${CONNECTOR_BOX_MASK_INSET_X}px`,
          '--ft-connector-mask-inset-y': `${CONNECTOR_BOX_MASK_INSET_Y}px`,
        }"
      >
        {{ $t(connector.actionKey) }}
      </button>
    </div>

    <transition name="fade">
      <section v-if="isEarnMode" class="fund-transfer-panel__earn-panel">
        <div class="fund-transfer-panel__earn-title-row">
          <h2>{{ $t('ui.app.text.fund_transfer_earn_positions_title') }}</h2>
          <span>{{ $t('ui.app.text.fund_transfer_earn_positions_onchain_notice') }}</span>
        </div>

        <div class="fund-transfer-panel__earn-table-head">
          <span>{{ $t('ui.app.text.fund_transfer_earn_positions_table_asset') }}</span>
          <span>{{ $t('ui.app.text.fund_transfer_earn_positions_table_nature') }}</span>
          <span>{{ $t('ui.app.text.fund_transfer_earn_positions_table_id') }}</span>
          <span>{{ $t('ui.app.text.fund_transfer_earn_positions_table_name') }}</span>
          <span>{{ $t('ui.app.text.fund_transfer_earn_positions_table_amount') }}</span>
        </div>

        <div v-if="isLoadingEarnPositions" class="fund-transfer-panel__empty">
          {{ $t('ui.app.text.fund_transfer_loading') }}
        </div>
        <div v-else-if="!decoratedEarnPositions.length" class="fund-transfer-panel__empty">
          {{ $t('ui.app.text.fund_transfer_earn_positions_empty') }}
        </div>
        <div v-else class="fund-transfer-panel__earn-list">
          <template v-for="item in decoratedEarnPositions" :key="item.id">
            <input
              :id="`ft-earn-${item.id}`"
              name="ft-earn-position"
              class="account-radio-input"
              type="radio"
              :checked="selectedEarnPositionId === item.id"
              @change="() => onLeftEarnSelect(item.id)"
            />
            <label
              :for="`ft-earn-${item.id}`"
              class="account-radio-label fund-transfer-panel__earn-row"
              :class="{ 'is-active-row': selectedEarnPositionId === item.id }"
            >
              <span class="fund-transfer-panel__earn-cell fund-transfer-panel__earn-cell--asset">{{ item.asset || '--' }}</span>
              <span class="fund-transfer-panel__earn-cell fund-transfer-panel__earn-cell--nature">
                {{ $t(getEarnNatureLabelKey(item)) }}
              </span>
              <span class="fund-transfer-panel__earn-cell fund-transfer-panel__earn-cell--id">{{ item.activityId || '--' }}</span>
              <span class="fund-transfer-panel__earn-cell fund-transfer-panel__earn-cell--name">
                <template v-if="editingEarnPositionId === item.id">
                  <span class="input-wrapper settings-inline-input-shell fund-transfer-panel__earn-name-input-shell">
                    <input
                      ref="earnDisplayNameInputRef"
                      v-model="editingEarnDisplayNameDraft"
                      class="no-border fund-transfer-panel__earn-name-input"
                      type="text"
                      maxlength="48"
                      @click.stop
                      @keydown.enter.prevent="confirmEarnDisplayNameEdit(item)"
                      @keydown.esc.prevent="cancelEarnDisplayNameEdit"
                    />
                  </span>
                  <button
                    type="button"
                    class="fund-transfer-panel__earn-name-action"
                    :disabled="!String(editingEarnDisplayNameDraft || '').trim()"
                    @click.stop.prevent="confirmEarnDisplayNameEdit(item)"
                  >
                    <svg viewBox="0 0 28 28" aria-hidden="true">
                      <path
                        d="M5 15 L11 20 L23 7"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="3.4"
                        stroke-linecap="square"
                        stroke-linejoin="miter"
                      />
                    </svg>
                  </button>
                  <button
                    type="button"
                    class="fund-transfer-panel__earn-name-action fund-transfer-panel__earn-name-action--cancel"
                    :disabled="isSavingEarnDisplayName"
                    @click.stop.prevent="cancelEarnDisplayNameEdit"
                  >
                    <svg viewBox="0 0 28 28" aria-hidden="true">
                      <path
                        d="M6 6 L22 22"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="3.4"
                        stroke-linecap="square"
                      />
                      <path
                        d="M22 6 L6 22"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="3.4"
                        stroke-linecap="square"
                      />
                    </svg>
                  </button>
                </template>
                <template v-else>
                  <span class="fund-transfer-panel__earn-name-text">
                    {{ item.displayName || item.title }}
                  </span>
                  <button
                    type="button"
                    class="fund-transfer-panel__earn-name-edit-btn"
                    @click.stop.prevent="startEarnDisplayNameEdit(item, $event)"
                  >
                    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                      <path
                        fill-rule="evenodd"
                        clip-rule="evenodd"
                        d="m3.99 16.854-1.314 3.504a.75.75 0 0 0 .966.965l3.503-1.314a3 3 0 0 0 1.068-.687L18.36 9.175s-.354-1.061-1.414-2.122c-1.06-1.06-2.122-1.414-2.122-1.414L4.677 15.786a3 3 0 0 0-.687 1.068zm12.249-12.63 1.383-1.383c.248-.248.579-.406.925-.348.487.08 1.232.322 1.934 1.025.703.703.945 1.447 1.025 1.934.058.346-.1.677-.348.925L19.774 7.76s-.353-1.06-1.414-2.12c-1.06-1.062-2.121-1.415-2.121-1.415z"
                        fill="currentColor"
                      />
                    </svg>
                  </button>
                </template>
              </span>
              <span class="fund-transfer-panel__earn-cell fund-transfer-panel__earn-cell--amount">{{ getEarnPositionAmountText(item) }}</span>
            </label>
          </template>
        </div>
      </section>
    </transition>

    <div v-if="transferSummaryParts.length" class="fund-transfer-panel__summary-row">
      <div class="input-wrapper settings-inline-input-shell fund-transfer-panel__summary-shell">
        <div class="fund-transfer-panel__summary-text">
          <span
            v-for="(part, index) in transferSummaryParts"
            :key="`${index}-${part.text}`"
            :class="{ 'fund-transfer-panel__summary-accent': part.accent }"
          >{{ part.text }}</span>
        </div>
      </div>
    </div>

    <div class="fund-transfer-panel__actions">
      <button class="action-btn" :disabled="submitDisabled" @click="handleSubmit">
        {{ submitLabel }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.fund-transfer-panel {
  padding: 10px 4px 18px;
  --fund-transfer-option-note-active-color: color-mix(
    in srgb,
    var(--text-primary) 76%,
    var(--text-secondary) 24%
  );
}

.fund-transfer-panel .account-header {
  margin-bottom: 12px;
  padding: 0 6px;
}

.fund-transfer-panel__inputs {
  display: grid;
  gap: 10px;
  padding: 14px 6px 2px;
  border-top: 1px solid var(--border-color);
}

.fund-transfer-panel__inline-fields {
  display: grid;
  grid-template-columns: minmax(0, 0.95fr) minmax(0, 1.15fr) auto;
  gap: 10px;
  align-items: center;
}

.fund-transfer-panel__pair-row {
  width: calc((100% - 10px) / 2);
  max-width: 100%;
}

.fund-transfer-panel__inline-group {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 10px;
  align-items: center;
  min-width: 0;
}

.fund-transfer-panel__inline-label {
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.2;
  white-space: nowrap;
}

.fund-transfer-panel__inline-input {
  min-width: 0;
}

.fund-transfer-panel__inline-input :deep(input.no-border),
.fund-transfer-panel__inline-input input.no-border {
  text-align: left;
}

.smart-input-wrapper.fund-transfer-panel__inline-input .ghost-input,
.smart-input-wrapper.fund-transfer-panel__pair-input-shell .ghost-input {
  left: 12px;
  width: calc(100% - 24px);
  transform: translateY(2.7px);
}

.smart-input-wrapper.fund-transfer-panel__inline-input .real-input,
.smart-input-wrapper.fund-transfer-panel__pair-input-shell .real-input {
  width: 100%;
}

.fund-transfer-panel__pair-inputs {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  gap: 6px;
  align-items: center;
  min-width: 0;
}

.fund-transfer-panel__pair-input-shell {
  min-width: 0;
}

.fund-transfer-panel__pair-input {
  text-align: left;
}

.fund-transfer-panel__pair-slash {
  color: var(--text-primary);
  font-size: 14px;
  line-height: 1;
  font-weight: 700;
}

.fund-transfer-panel__refresh-btn {
  align-self: stretch;
  height: auto;
}

.fund-transfer-panel__matrix {
  position: relative;
  margin-top: 12px;
  padding: 14px 6px 6px;
  border-top: 1px solid var(--border-color);
}

.fund-transfer-panel__matrix-head,
.fund-transfer-panel__row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 148px minmax(0, 1fr);
  gap: 10px;
  align-items: center;
}

.fund-transfer-panel__matrix-head {
  padding: 0 4px 4px;
  color: var(--text-secondary);
  font-size: 11px;
}

.fund-transfer-panel__matrix-head-left {
  text-align: left;
}

.fund-transfer-panel__matrix-head-right {
  text-align: right;
}

.fund-transfer-panel__row {
  min-height: 62px;
  margin-top: 10px;
}

.fund-transfer-panel__row.is-compact-row {
  min-height: 0;
}

.fund-transfer-panel__row--earn {
  margin-top: 10px;
  min-height: 0;
}

.fund-transfer-panel__cell {
  display: flex;
  align-items: stretch;
}

.fund-transfer-panel__cell--right {
  justify-content: flex-end;
}

.fund-transfer-panel__connector-gap {
  min-height: 1px;
}

.fund-transfer-panel__option-card {
  display: flex;
  flex-direction: column;
  justify-content: center;
  width: 100%;
  min-height: 62px;
  padding: 8px 12px;
  border-radius: 12px;
  gap: 4px;
  background: color-mix(in srgb, var(--bg-input) 90%, transparent);
}

.fund-transfer-panel__option-card:not(.has-balance) {
  gap: 0;
  justify-content: flex-start;
  min-height: 0;
  padding-top: 8px;
  padding-bottom: 8px;
}

.fund-transfer-panel__option-card.is-disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.fund-transfer-panel__option-card.is-active-row {
  border-color: var(--accent-gold);
  background: rgba(252, 213, 53, 0.12);
  color: var(--accent-gold);
}

.fund-transfer-panel__option-card--earn {
  justify-content: center;
  min-height: 0;
  padding-top: 8px;
  padding-bottom: 8px;
}

.fund-transfer-panel__option-title {
  min-width: 0;
  color: var(--text-primary);
  font-size: 15px;
  font-weight: 700;
  line-height: 1.2;
  text-align: left;
  white-space: normal;
  word-break: break-word;
}

.fund-transfer-panel__option-card--earn .fund-transfer-panel__option-title {
  text-align: center;
}

.fund-transfer-panel__option-balance {
  min-width: 0;
  color: var(--text-primary);
  font-size: 13px;
  line-height: 1.2;
  text-align: right;
  white-space: normal;
  word-break: break-word;
}

.fund-transfer-panel__option-note {
  min-width: 0;
  color: var(--text-secondary);
  margin-top: 3px;
  font-size: 9px;
  font-weight: 400;
  line-height: 1.25;
  text-align: left;
  white-space: normal;
  word-break: break-word;
}

.fund-transfer-panel__option-card.is-active-row .fund-transfer-panel__option-balance {
  color: var(--accent-gold);
}

.fund-transfer-panel__option-card.is-active-row .fund-transfer-panel__option-note {
  color: var(--fund-transfer-option-note-active-color);
  font-weight: 400;
}

.fund-transfer-panel__connector-svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 0;
}

.fund-transfer-panel__connector-line {
  stroke: var(--accent-gold);
  stroke-width: 2;
  stroke-linecap: round;
  opacity: 0.95;
}

.fund-transfer-panel__connector-box {
  position: absolute;
  z-index: 2;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  isolation: isolate;
  width: auto;
  min-width: 62px;
  height: 44px;
  margin-top: 0;
  padding: 0 6px;
  border: 2px solid var(--accent-gold);
  border-radius: 999px;
  background: transparent !important;
  color: var(--accent-gold);
  font-size: 15px;
  font-weight: 400;
  line-height: 1;
  text-align: center;
  transform: translate(-50%, calc(-50% + 8px));
}

.fund-transfer-panel__connector-box::before {
  content: '';
  position: absolute;
  inset: var(--ft-connector-mask-inset-y, 2px) var(--ft-connector-mask-inset-x, 7px);
  z-index: -1;
  border-radius: inherit;
  background: var(--bg-card);
}


.fund-transfer-panel__earn-panel {
  margin-top: 14px;
  padding: 14px 6px 0;
  border-top: 1px solid var(--border-color);
}

.fund-transfer-panel__earn-title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 10px;
}

.fund-transfer-panel__earn-title-row h2 {
  margin: 0;
  font-size: 16px;
}

.fund-transfer-panel__earn-title-row span {
  color: var(--text-secondary);
  font-size: 11px;
  line-height: 1.2;
}

.fund-transfer-panel__earn-table-head {
  display: grid;
  grid-template-columns: minmax(0, 0.72fr) minmax(0, 0.72fr) minmax(0, 1.15fr) minmax(0, 1.55fr) minmax(0, 0.95fr);
  align-items: center;
  gap: 12px;
  min-height: 38px;
  padding: 0 14px;
  border-radius: 12px;
  background: color-mix(in srgb, var(--text-primary) 8%, var(--bg-card));
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 800;
}

.fund-transfer-panel__earn-table-head > span:last-child {
  text-align: right;
}

.fund-transfer-panel__earn-table-head > span:first-child {
  padding-left: 20px;
}

.fund-transfer-panel__empty {
  margin-top: 8px;
  padding: 12px 10px;
  border: 1px dashed var(--border-color);
  border-radius: 8px;
  color: var(--text-secondary);
  font-size: 12px;
}

.fund-transfer-panel__earn-list {
  display: grid;
  gap: 8px;
  margin-top: 8px;
}

.fund-transfer-panel__earn-row {
  display: grid;
  grid-template-columns: minmax(0, 0.72fr) minmax(0, 0.72fr) minmax(0, 1.15fr) minmax(0, 1.55fr) minmax(0, 0.95fr);
  gap: 12px;
  width: 100%;
  min-height: 0;
  padding: 6px 12px;
  border: 2px solid transparent;
  border-radius: 8px;
  background: color-mix(in srgb, var(--bg-input) 90%, transparent);
  align-items: center;
}

.fund-transfer-panel__earn-row.is-active-row {
  border-color: var(--accent-gold);
  background: color-mix(in srgb, var(--bg-input) 90%, transparent);
}

.fund-transfer-panel__earn-row.is-active-row .fund-transfer-panel__earn-cell {
  color: var(--text-primary);
}

.fund-transfer-panel__earn-cell {
  min-width: 0;
  font-size: 13px;
  line-height: 1.25;
  white-space: normal;
  word-break: break-word;
}

.fund-transfer-panel__earn-cell--asset {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  text-align: left;
  font-weight: 700;
}

.fund-transfer-panel__earn-cell--asset::before {
  content: '';
  display: inline-block;
  width: 14px;
  height: 14px;
  flex-shrink: 0;
  background-color: var(--accent-gold);
  mask-image: url("data:image/svg+xml,%3Csvg%20width%3D%2228%22%20height%3D%2228%22%20viewBox%3D%220%200%2028%2028%22%20fill%3D%22none%22%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%3E%3Cpath%20d%3D%22M5%2015%20L11%2020%20L23%207%22%20stroke%3D%22black%22%20stroke-width%3D%223.4%22%20stroke-linecap%3D%22square%22%20stroke-linejoin%3D%22miter%22/%3E%3C/svg%3E");
  mask-repeat: no-repeat;
  mask-position: center;
  mask-size: contain;
  -webkit-mask-image: url("data:image/svg+xml,%3Csvg%20width%3D%2228%22%20height%3D%2228%22%20viewBox%3D%220%200%2028%2028%22%20fill%3D%22none%22%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%3E%3Cpath%20d%3D%22M5%2015%20L11%2020%20L23%207%22%20stroke%3D%22black%22%20stroke-width%3D%223.4%22%20stroke-linecap%3D%22square%22%20stroke-linejoin%3D%22miter%22/%3E%3C/svg%3E");
  -webkit-mask-repeat: no-repeat;
  -webkit-mask-position: center;
  -webkit-mask-size: contain;
  opacity: 0;
}

.fund-transfer-panel__earn-row.is-active-row .fund-transfer-panel__earn-cell--asset::before {
  opacity: 1;
}

.fund-transfer-panel__earn-cell--id {
  text-align: left;
  color: var(--text-secondary);
}

.fund-transfer-panel__earn-cell--nature {
  text-align: left;
  color: var(--text-primary);
  font-weight: 700;
}

.fund-transfer-panel__earn-cell--name {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  text-align: left;
}

.fund-transfer-panel__earn-name-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.fund-transfer-panel__earn-name-edit-btn,
.fund-transfer-panel__earn-name-action {
  width: 16px;
  height: 16px;
  padding: 0;
  border: none;
  background: transparent;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--text-secondary);
  cursor: pointer;
  flex: 0 0 auto;
}

.fund-transfer-panel__earn-name-edit-btn {
  margin-left: auto;
  opacity: 0;
  pointer-events: none;
  transition: color 0.2s ease, opacity 0.2s ease;
}

.fund-transfer-panel__earn-name-edit-btn svg {
  width: 12px;
  height: 12px;
}

.fund-transfer-panel__earn-row:hover .fund-transfer-panel__earn-name-edit-btn,
.fund-transfer-panel__earn-name-edit-btn:focus-visible {
  opacity: 1;
  pointer-events: auto;
}

.fund-transfer-panel__earn-name-edit-btn:hover,
.fund-transfer-panel__earn-name-action:hover:not(:disabled) {
  color: var(--accent-gold);
}

.fund-transfer-panel__earn-name-action {
  color: #22c55e;
}

.fund-transfer-panel__earn-name-action svg {
  width: 13px;
  height: 13px;
}

.fund-transfer-panel__earn-name-action--cancel {
  color: #ef4444;
}

.fund-transfer-panel__earn-name-action:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.fund-transfer-panel__earn-name-input-shell {
  flex: 1 1 auto;
  min-height: 0;
  padding: 4px 8px;
}

.fund-transfer-panel__earn-name-input {
  width: 100%;
  font-size: 12px;
}

.fund-transfer-panel__earn-cell--amount {
  text-align: right;
  font-weight: 700;
}

.fund-transfer-panel__summary-row {
  padding: 14px 6px 0;
}

.fund-transfer-panel__summary-shell {
  min-height: 0;
  height: auto;
  padding-top: 8px;
  padding-bottom: 8px;
}

.fund-transfer-panel__summary-text {
  width: 100%;
  color: var(--text-primary);
  font-size: 12px;
  line-height: 1.6;
  white-space: normal;
  word-break: break-word;
}

.fund-transfer-panel__summary-accent {
  color: var(--accent-gold);
}

.fund-transfer-panel__actions {
  display: flex;
  justify-content: flex-end;
  padding: 16px 6px 0;
}

@media (max-width: 920px) {
  .fund-transfer-panel__matrix-head,
  .fund-transfer-panel__row {
    grid-template-columns: minmax(0, 1fr) 92px minmax(0, 1fr);
  }

  .fund-transfer-panel__earn-table-head,
  .fund-transfer-panel__earn-row {
    grid-template-columns: minmax(0, 0.7fr) minmax(0, 0.7fr) minmax(0, 0.95fr) minmax(0, 1.2fr) minmax(0, 0.9fr);
  }
}

@media (max-width: 640px) {
  .fund-transfer-panel__inline-fields {
    grid-template-columns: 1fr;
  }

  .fund-transfer-panel__pair-row {
    width: 100%;
  }

  .fund-transfer-panel__inline-group {
    grid-template-columns: 72px minmax(0, 1fr);
  }

  .fund-transfer-panel__refresh-btn {
    width: 100%;
  }

  .fund-transfer-panel__matrix-head,
  .fund-transfer-panel__row {
    grid-template-columns: minmax(0, 1fr) 70px minmax(0, 1fr);
    gap: 6px;
  }

  .fund-transfer-panel__row {
    min-height: 58px;
  }

  .fund-transfer-panel__row.is-compact-row {
    min-height: 0;
  }

  .fund-transfer-panel__option-card {
    min-height: 58px;
    padding: 7px 10px;
  }

  .fund-transfer-panel__option-card:not(.has-balance) {
    padding-top: 8px;
    padding-bottom: 8px;
  }

  .fund-transfer-panel__option-title {
    font-size: 14px;
  }

  .fund-transfer-panel__connector-box {
    min-width: 58px;
    height: 40px;
    padding: 0 5px;
    font-size: 13px;
  }

  .fund-transfer-panel__earn-table-head,
  .fund-transfer-panel__earn-row {
    grid-template-columns: minmax(0, 0.72fr) minmax(0, 0.72fr) minmax(0, 0.9fr) minmax(0, 1fr) minmax(0, 0.9fr);
    gap: 8px;
  }

  .fund-transfer-panel__actions .action-btn {
    width: 100%;
  }
}
</style>
