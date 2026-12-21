<!-- src/views/BoardPlan.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { TRADE_PAIR_QUOTE_RESOLVER_KEY } from '@/composables/user/tradePairConfigBindings'
import { computed, nextTick, onMounted, onUnmounted, provide, ref, watch } from 'vue'
import { fitButtonText as vFitButtonText } from '@/directives/fitButtonText'
import {
  HYPERLIQUID_HIP3_SELECTED_ACCOUNT_DEMO_KEY,
  HYPERLIQUID_HIP3_SELECTED_ACCOUNT_KEY,
} from '@/composables/tools/useHyperliquidHip3Catalog'
import {
  createHyperliquidTradePairSelection,
  provideHyperliquidTradePairSelection,
} from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import {
  getDefaultQuoteCurrencyForExchange,
  getNextQuoteCurrencyForExchange,
  normalizeQuoteCurrencyForExchange,
} from '@/composables/market/exchangeQuoteRules'
import { useMarketRules } from '@/composables/market/useMarketRules'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useBaseData } from '@/composables/app/useBaseData'
import { useToast } from '@/composables/shared/useToast'
import { useHyperliquidOrderConfirmation } from './hyperliquidOrderConfirmation'
import { useDraggableTabs } from '@/composables/shared/useDraggableTabs'
import { isTradePairCompleteForConvenientQuoteMode } from '@/utils/submitValidation'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import {
  ensureCfSwingPlanUiStateMigrationListener,
  seedCfSwingPlanUiState,
} from '@/composables/user/useCfSwingPlanPreferences'
import { usePlanAutoStartOnCreatePreferences } from '@/composables/user/usePlanAutoStartOnCreatePreferences'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import {
  PLAN_TAB_ORDER_STORAGE_KEY,
  TRADING_PANEL_MAIN_PLAN_ORDER,
  useTradingPanelTabCustomNames,
} from '@/composables/user/useTradingPanelTabCustomNames'
import { useTradingPanelTabOverflowPreferences } from '@/composables/user/useTradingPanelTabOverflowPreferences'
import {
  applyPlanTradingIdentityToParams,
  isPlanTradingIdentityExempt,
} from '@/composables/plan/planTradingIdentity'
import {
  resolveBinanceUsdcAutoQuoteCurrency,
  useBinanceUsdcPairsState,
} from '@/components/user/settings/BinanceUsdcPairsSettingsView.vue'
import {
  addQuoteSymbolToHistory,
  addSymbolToHistory,
  getSuggestedSymbolByPrefix,
  readSymbolHistory,
  SYMBOL_HISTORY_UPDATED_EVENT,
} from '@/utils/symbolHistory'
import { createDraftPlanId } from '@/utils/recordId'
import PlanScaled from '@/components/plans/forms/PlanScaled.vue'
import PlanGrid01 from '@/components/plans/forms/PlanGrid01.vue'
import PlanGrid02 from '@/components/plans/forms/PlanGrid02.vue'
import PlanCFswing01 from '@/components/plans/forms/PlanCFswing01.vue'
import PlanCFswing02 from '@/components/plans/forms/PlanCFswing02.vue'
import PlanHandoff from '@/components/plans/forms/PlanHandoff.vue'
import PlanCPM from '@/components/plans/forms/PlanCPM.vue'
import PlanGC from '@/components/plans/forms/PlanGC.vue'

defineOptions({
  name: 'BoardPlan',
})

const props = defineProps({
  availableAccounts: Array,
  selectedAccount: String,
  isBaseAmountLocked: Boolean,
  copiedPlan: { type: Object, default: null },
  showSwitchHint: Boolean,
})
const emit = defineEmits([
  'update:selectedAccount',
  'switch-to-strategy',
  'plan-config-committed',
  'start-plan',
])

const {
  fetchMarketRules,
  currentStepSize,
  currentMinNotional,
  currentMinSize,
  currentContractSize,
  currentTickSize,
  resetMarketRules,
} = useMarketRules()
const { insertOptimisticDraftPlan, createDraftPlan } = usePlanStore()
const {
  confirmConfig,
  autoSwitchBinanceUsdc,
  convenientQuoteUnitEnabled,
} = useBaseData()
const { planAutoStartOnCreatePlanKeys } = usePlanAutoStartOnCreatePreferences()
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const { planTabLabelMap, visiblePlanTabKeys } = useTradingPanelTabCustomNames()
const { planTabVisibleWidthRatio } = useTradingPanelTabOverflowPreferences()
const { binanceUsdcPairs, isBinanceUsdcPair } = useBinanceUsdcPairsState()
const { addToast } = useToast()
const symbol = ref('')
const quoteCurrency = ref('USDT')
const scaledMarketType = ref('FUTURES')
const handoffMarketType = ref('FUTURES')
const copiedPlanVersion = ref(0)
/* 修改开始：从 localStorage 读取默认 Tab */
const currentTab = ref(localStorage.getItem('trade_plan_tab') || 'CFSWING01')
/* 修改结束 */

const resolveBoardPlanActiveMarketType = () => {
  if (currentTab.value === 'GRID02') return 'PM'
  if (currentTab.value === 'HANDOFF') return handoffMarketType.value
  if (currentTab.value === 'SCALED') return scaledMarketType.value
  return 'FUTURES'
}

const activePlanMarketType = computed(resolveBoardPlanActiveMarketType)

const selectedAccountIsDemo = computed(() => {
  const account = (props.availableAccounts || []).find(
    (item) => item.id === props.selectedAccount && !item.isBreak,
  )
  return Boolean(account?.local_account_is_demo)
})

provide(HYPERLIQUID_HIP3_SELECTED_ACCOUNT_KEY, computed(() => props.selectedAccount || ''))
provide(HYPERLIQUID_HIP3_SELECTED_ACCOUNT_DEMO_KEY, selectedAccountIsDemo)
const hyperliquidTradePair = provideHyperliquidTradePairSelection(
  createHyperliquidTradePairSelection({
    symbolRef: symbol,
    quoteCurrencyRef: quoteCurrency,
    exchangeIdRef: computed(() => String(props.selectedAccount || '').split('/')[0] || ''),
    selectedAccountIdRef: computed(() => props.selectedAccount || ''),
    selectedAccountIsDemoRef: selectedAccountIsDemo,
    marketTypeRef: activePlanMarketType,
  }),
)
const isPredictionMarketPlanMarketType = (value) =>
  String(value || '').trim().toUpperCase() === 'PM'
const effectiveHyperliquidSubmitBlocked = computed(
  () =>
    !isPredictionMarketPlanMarketType(activePlanMarketType.value) &&
    hyperliquidTradePair.submitBlocked.value,
)

const normalizeBaseSymbol = (val) =>
  String(val || '')
    .trim()
    .toUpperCase()

const normalizePairSymbol = (val) => {
  const raw = String(val || '').trim()
  if (!raw) return raw
  const parts = raw.split('/')
  if (parts.length === 2) {
    return `${normalizeBaseSymbol(parts[0])}/${normalizeBaseSymbol(parts[1])}`
  }
  return raw.toUpperCase()
}

const readPlanQuoteCurrencyForHistory = (params = {}) => {
  const direct = String(params.quoteCurrency || params.quote_currency || '').trim().toUpperCase()
  if (direct) return direct
  const parts = String(params.symbol || '').split('/')
  return parts.length >= 2 ? String(parts[1] || '').trim().toUpperCase() : ''
}

const resolvePlanAutoSwitchBinanceUsdcQuote = ({
  marketTypeValue = activePlanMarketType.value,
  symbolValue = symbol.value,
  quoteValue = quoteCurrency.value,
} = {}) =>
  resolveBinanceUsdcAutoQuoteCurrency({
    enabled: autoSwitchBinanceUsdc.value,
    accountId: props.selectedAccount,
    marketType: marketTypeValue,
    symbol: symbolValue,
    currentQuote: quoteValue,
    isPair: isBinanceUsdcPair,
  })

const applyPlanAutoSwitchBinanceUsdcQuote = (options = {}) => {
  const nextQuote = resolvePlanAutoSwitchBinanceUsdcQuote(options)
  if (!nextQuote || nextQuote === quoteCurrency.value) return false
  quoteCurrency.value = nextQuote
  return true
}

provide(TRADE_PAIR_QUOTE_RESOLVER_KEY, (value) =>
  resolvePlanAutoSwitchBinanceUsdcQuote({ quoteValue: value }) || value,
)

watch(
  () => props.selectedAccount,
  (newVal) => {
    if (!newVal) return
    const acc = props.availableAccounts.find((a) => a.id === newVal)
    if (!acc) return

    const exchange = newVal.split('/')[0]
    if (convenientQuoteUnitEnabled.value) {
      quoteCurrency.value = getDefaultQuoteCurrencyForExchange(
        exchange,
        Boolean(acc.local_account_is_demo),
      )
    }
  },
  { immediate: true },
)

const suggestedSymbol = ref('')
const symbolHistory = ref([])
const isSubmitting = ref(false)
const confirmHyperliquidOpening = useHyperliquidOrderConfirmation()

watch(
  currentTab,
  (tab) => {
    if (String(tab || '').trim().toUpperCase() !== 'SCALED') {
      scaledMarketType.value = 'FUTURES'
    }
  },
  { immediate: true },
)

// === [配置区] ===
// === [配置区] ===
const visibleLimit = 5
const planTabsBarRef = ref(null)
const planOverflowMeasureRef = ref(null)
// 模板回调只登记 DOM 节点，布局依赖实际测得的宽度。
const planTabMeasureRefs = new Map()
const planTabWidthMap = ref({})
const planTabsBarWidthPx = ref(0)
const planOverflowTriggerWidthPx = ref(0)
let planTabsResizeObserver = null

const setPlanTabMeasureRef = (key, element) => {
  if (element) {
    planTabMeasureRefs.set(key, element)
  } else {
    planTabMeasureRefs.delete(key)
  }
}

const syncPlanTabMeasurements = () => {
  const nextWidthMap = {}

  defaultTabsOrder.forEach((key) => {
    const currentElement = planTabMeasureRefs.get(key)
    if (!currentElement) return
    nextWidthMap[key] = Math.ceil(currentElement.getBoundingClientRect().width)
  })

  planTabWidthMap.value = nextWidthMap
  planTabsBarWidthPx.value = planTabsBarRef.value
    ? Math.ceil(planTabsBarRef.value.getBoundingClientRect().width)
    : 0
  planOverflowTriggerWidthPx.value = planOverflowMeasureRef.value
    ? Math.ceil(planOverflowMeasureRef.value.getBoundingClientRect().width)
    : 0
}

const queuePlanTabMeasurement = () => {
  nextTick(() => {
    syncPlanTabMeasurements()
  })
}

const normalizePlanTradePairControlPayload = (rawPayload, fallbackScene) => {
  const payload =
    rawPayload && typeof rawPayload === 'object'
      ? rawPayload
      : { scene: typeof rawPayload === 'string' ? rawPayload : '' }
  return {
    autoComplete: Boolean(payload.autoComplete),
    fetchMarketRules: Boolean(payload.fetchMarketRules),
    marketType: String(payload.marketType || '')
      .trim()
      .toUpperCase(),
    scene:
      String(payload.scene || fallbackScene || POSITION_SCENE_KEYS.MANUAL_REFRESH).trim() ||
      POSITION_SCENE_KEYS.MANUAL_REFRESH,
  }
}

const applyPlanSuggestedSymbolIfNeeded = (enabled) => {
  if (!enabled) return false
  if (!suggestedSymbol.value) return false
  symbol.value = normalizeBaseSymbol(suggestedSymbol.value)
  suggestedSymbol.value = ''
  return true
}

const runPlanTradePairControl = async (
  rawPayload,
  fallbackScene = POSITION_SCENE_KEYS.MANUAL_REFRESH,
) => {
  const payload = normalizePlanTradePairControlPayload(rawPayload, fallbackScene)
  applyPlanSuggestedSymbolIfNeeded(payload.autoComplete)

  if (!payload.fetchMarketRules) return

  const normalizedSymbol = normalizeBaseSymbol(symbol.value)
  if (!payload.marketType || !props.selectedAccount || !normalizedSymbol) return
  const isPredictionMarket = isPredictionMarketPlanMarketType(payload.marketType)
  if (
    !isPredictionMarket &&
    !isTradePairCompleteForConvenientQuoteMode({
      convenientQuoteUnitEnabled: convenientQuoteUnitEnabled.value,
      symbol: normalizedSymbol,
      quoteCurrency: quoteCurrency.value,
    })
  ) {
    return
  }
  if (
    !isPredictionMarket &&
    String(props.selectedAccount || '').split('/')[0] === 'hyperliquid' &&
    hyperliquidTradePair.submitBlocked.value
  ) {
    return
  }

  await fetchMarketRules(
    normalizedSymbol,
    props.selectedAccount,
    quoteCurrency.value,
    payload.marketType,
    hyperliquidTradePair.selectedDexType.value || '',
    { force: true, scene: payload.scene },
  )
}

// === [核心逻辑] 使用通用 Composable ===
const defaultTabsOrder = TRADING_PANEL_MAIN_PLAN_ORDER
const effectiveVisiblePlanTabKeys = computed(() =>
  visiblePlanTabKeys.value.filter((key) => predictionMarketEnabled.value || key !== 'GRID02'),
)
const dropdownOpen = ref(false)
const planTabMeasurementSignature = computed(() =>
  defaultTabsOrder.map((key) => planTabLabelMap.value[key] || '').join('|'),
)
const planVisibleTabsMaxWidthPx = computed(() =>
  Math.floor(planTabsBarWidthPx.value * planTabVisibleWidthRatio.value),
)

const {
  tabsOrder,
  fixedTabs,
  overflowPool,
  dynamicTabName,
  dropdownList,
  handleTabClickBase,
  handleDragStart,
  handleDragEnd,
  handleDragOver,
  handleDrop,
  dragOverTab, // 暴露出来给模板用
} = useDraggableTabs(
  defaultTabsOrder,
  PLAN_TAB_ORDER_STORAGE_KEY,
  'trade_plan_dynamic_tab',
  currentTab,
  {
    overflowMode: 'width',
    visibleLimit,
    fallbackVisibleLimit: visibleLimit,
    maxVisibleWidthPxRef: planVisibleTabsMaxWidthPx,
    tabWidthMapRef: planTabWidthMap,
    overflowTriggerWidthPxRef: planOverflowTriggerWidthPx,
    leadingWidthPxRef: 16,
    visibleTabKeysRef: effectiveVisiblePlanTabKeys,
  },
)

const handleTabClick = (key) => {
  handleTabClickBase(key)
  dropdownOpen.value = false
}

watch(
  effectiveVisiblePlanTabKeys,
  (visibleKeys) => {
    if (Array.isArray(visibleKeys) && visibleKeys.includes(currentTab.value)) return
    currentTab.value = Array.isArray(visibleKeys) && visibleKeys.length > 0 ? visibleKeys[0] : ''
  },
  { immediate: true },
)

watch(planTabMeasurementSignature, () => {
  queuePlanTabMeasurement()
})

watch(
  () => tabsOrder.value.join('|'),
  () => {
    queuePlanTabMeasurement()
  },
)

const handleTabComplete = (payload = null) => {
  runPlanTradePairControl(payload, POSITION_SCENE_KEYS.TAB_COMPLETE)
}
watch(
  [
    symbol,
    () => props.selectedAccount,
    quoteCurrency,
    currentTab,
    () => hyperliquidTradePair.selectedDexType.value,
    () => hyperliquidTradePair.submitBlocked.value,
  ],
  () => {
    resetMarketRules()
  },
  { immediate: false },
)

const handleRefreshSymbolData = (payload = null) => {
  runPlanTradePairControl(payload, POSITION_SCENE_KEYS.MANUAL_REFRESH)
}

const PLAN_TYPE_TO_TAB_KEY = Object.freeze({
  plan_both_Scaled: 'SCALED',
  plan_both_grid01: 'GRID01',
  plan_both_grid02: 'GRID02',
  plan_both_CFswing01: 'CFSWING01',
  plan_both_CFswing02: 'CFSWING02',
  plan_both_handoff: 'HANDOFF',
  plan_both_CPM: 'CPM',
  plan_both_gc: 'GC',
})

const boardPlanNormalizeCopyPayload = (payload) => {
  if (!payload || typeof payload !== 'object') return null
  const type = String(payload.type || '').trim()
  const params = payload.params && typeof payload.params === 'object' ? payload.params : null
  if (!type || !params) return null
  return { type, params }
}

const boardPlanApplyCopiedPlanSharedFields = (payload) => {
  const normalized = boardPlanNormalizeCopyPayload(payload)
  if (!normalized) return

  const nextTab = PLAN_TYPE_TO_TAB_KEY[normalized.type]
  if (nextTab) currentTab.value = nextTab

  const params = normalized.params
  const rawSymbol = String(params.symbol || '').trim()
  if (rawSymbol) {
    symbol.value = normalizeBaseSymbol(rawSymbol.split('/')[0] || rawSymbol)
  }

  const quoteFromParams = String(params.quoteCurrency || params.quote_currency || '')
    .trim()
    .toUpperCase()
  if (quoteFromParams) {
    quoteCurrency.value = quoteFromParams
  } else if (rawSymbol.includes('/')) {
    const inferredQuote = String(rawSymbol.split('/')[1] || '')
      .trim()
      .toUpperCase()
    if (inferredQuote) quoteCurrency.value = inferredQuote
  }

  const marketType = String(params.marketType || params.market_type || '')
    .trim()
    .toUpperCase()
  if (normalized.type === 'plan_both_Scaled' && marketType) {
    scaledMarketType.value = marketType
  }
  if (normalized.type === 'plan_both_handoff' && marketType) {
    handoffMarketType.value = marketType
  }
}

watch(
  currentTab,
  (newVal) => {
    localStorage.setItem('trade_plan_tab', newVal)
  },
  { immediate: true },
)

watch(
  () => props.copiedPlan,
  (value) => {
    if (!value || typeof value !== 'object') return
    boardPlanApplyCopiedPlanSharedFields(value)
    copiedPlanVersion.value += 1
  },
  { deep: true },
)

// [新增] 币安 USDC 自动跳转逻辑
watch(
  [
    () => props.selectedAccount,
    symbol,
    autoSwitchBinanceUsdc,
    convenientQuoteUnitEnabled,
    binanceUsdcPairs,
    activePlanMarketType,
  ],
  ([, newSym, , , , currentMarketType]) => {
    applyPlanAutoSwitchBinanceUsdcQuote({
      symbolValue: normalizeBaseSymbol(newSym),
      marketTypeValue: currentMarketType,
    })
  },
  { immediate: true },
)

const toggleQuote = () => {
  if (!convenientQuoteUnitEnabled.value) return
  const exchange = props.selectedAccount ? props.selectedAccount.split('/')[0] : ''
  quoteCurrency.value = getNextQuoteCurrencyForExchange(
    exchange,
    quoteCurrency.value,
    selectedAccountIsDemo.value,
    activePlanMarketType.value,
  )
}

watch(
  [() => props.selectedAccount, quoteCurrency, selectedAccountIsDemo, convenientQuoteUnitEnabled, activePlanMarketType],
  ([accountId, currentQuote, accountIsDemo]) => {
    if (!convenientQuoteUnitEnabled.value) return
    const exchange = String(accountId || '').split('/')[0]
    const normalizedQuote = normalizeQuoteCurrencyForExchange(
      exchange,
      currentQuote,
      accountIsDemo,
      activePlanMarketType.value,
    )
    if (normalizedQuote !== String(currentQuote || '').trim().toUpperCase()) {
      quoteCurrency.value = normalizedQuote
    }
  },
  { immediate: true },
)

const getSelectedAccountContext = () => {
  const currentId = props.selectedAccount
  const accObj = props.availableAccounts.find((a) => a.id === currentId)

  let exchange = ''
  let account = ''
  let accountDesc = tGlobal('ui.board_plan.text.account_desc')

  if (accObj) {
    accountDesc = accObj.name
    const parts = accObj.id.split('/')
    exchange = parts[0] || ''
    account = parts[1] || accObj.id
    return { exchange, account, accountDesc }
  }

  if (currentId) {
    const parts = currentId.split('/')
    exchange = parts[0] || ''
    account = parts[1] || currentId
    accountDesc = account || tGlobal('ui.board_plan.text.account_desc')
  }

  return { exchange, account, accountDesc }
}

const normalizeExecutePayload = (payload) => {
  if (!payload || typeof payload !== 'object') return null

  if (!payload.params || typeof payload.params !== 'object') return null

  return {
    type: payload.type || payload.params.type,
    params: { ...payload.params },
    slots: Array.isArray(payload.slots) ? payload.slots : [],
    openingSides: payload.openingSides,
    confirmMessage: payload.confirmMessage || '',
  }
}

const isBaseAmountPlanOpenParams = (planType, params) => {
  const normalizedType = String(planType || '').trim()
  const normalizedOrderMode = String(params?.orderMode || '')
    .trim()
    .toUpperCase()

  if (normalizedOrderMode !== 'BY_BASE') return false

  if (normalizedType === 'plan_both_CFswing01' || normalizedType === 'plan_both_CFswing02') {
    return true
  }

  if (normalizedType === 'plan_both_handoff') {
    const handoffType = String(params?.handoffType || '')
      .trim()
      .toUpperCase()
    const marketType = String(params?.marketType || params?.market_type || '')
      .trim()
      .toUpperCase()
    const action = String(params?.action || '')
      .trim()
      .toUpperCase()
    return handoffType === 'BRACKET' && marketType !== 'PM' && action === 'OPEN'
  }

  if (normalizedType === 'plan_both_Scaled') {
    const marketType = String(params?.marketType || params?.market_type || '')
      .trim()
      .toUpperCase()
    const action = String(params?.action || params?.futuresAction || '')
      .trim()
      .toUpperCase()
    return marketType === 'FUTURES' && action === 'OPEN'
  }

  return false
}

const PLAN_TYPE_TO_AUTO_START_OPTION_KEY = Object.freeze({
  plan_both_CFswing01: 'CFSWING01',
  plan_both_Scaled: 'SCALED',
  plan_both_CPM: 'CPM',
  plan_both_handoff: 'HANDOFF',
  plan_both_CFswing02: 'CFSWING02',
  plan_both_grid01: 'GRID01',
  plan_both_grid02: 'GRID02',
  plan_both_gc: 'GC',
})

const shouldAutoStartPlanOnCreate = (planType) => {
  const normalizedType = String(planType || '').trim()
  const optionKey = PLAN_TYPE_TO_AUTO_START_OPTION_KEY[normalizedType]
  if (!optionKey) return false
  return planAutoStartOnCreatePlanKeys.value.includes(optionKey)
}

const handleExecutePlan = async (payload) => {
  if (isSubmitting.value) return
  const normalized = normalizeExecutePayload(payload)
  if (!normalized || !normalized.type || !normalized.params) return

  const params = { ...normalized.params }
  params.convenient_quote_unit_enabled = convenientQuoteUnitEnabled.value
  params.convenientQuoteUnitEnabled = convenientQuoteUnitEnabled.value
  if (typeof params.symbol === 'string' && normalized.type !== 'plan_both_grid02') {
    params.symbol = normalizePairSymbol(params.symbol)
  }

  const { exchange, account, accountDesc } = getSelectedAccountContext()
  params.exchange = exchange
  params.account = account
  params.account_desc = accountDesc
  const isIdentityExempt = isPlanTradingIdentityExempt(normalized.type, params)
  if (
    exchange === 'hyperliquid' &&
    !isIdentityExempt &&
    !isPredictionMarketPlanMarketType(params.marketType || params.market_type)
  ) {
    if (hyperliquidTradePair.submitBlocked.value) {
      addToast({
        title: tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first'),
        type: 'warning',
        size: 'small',
      })
      return
    }
  }

  applyPlanTradingIdentityToParams(normalized.type, params, {
    exchangeId: exchange,
    hyperliquidDexType: hyperliquidTradePair.selectedDexType.value || '',
  })

  const shouldConsumeBaseAmountUnlock = isBaseAmountPlanOpenParams(normalized.type, params)
  if (shouldConsumeBaseAmountUnlock && props.isBaseAmountLocked) {
    alert(
      tGlobal(
        'strategy.strategy_view_chase.dialog.currently_function_opening_position_based_coin_quantity_locked_place_order_based_quoted_quantity_instead',
      ),
    )
    return
  }

  if (confirmConfig.value.planCreate && normalized.confirmMessage) {
    let confirmMsg = normalized.confirmMessage
    if (!confirmMsg.includes(tGlobal('ui.board_plan.text.account'))) {
      confirmMsg = confirmMsg.replace(
        tGlobal('ui.board_plan.text.confirm_plan_execution'),
        tGlobal('ui.board_plan.text.confirm_plan_execution_account_param0', { p0: accountDesc }),
      )
    }
    if (!confirm(confirmMsg)) return
  }

  const selectedAccount = props.selectedAccount
  const submittedTab = currentTab.value
  const isCurrent = () =>
    props.selectedAccount === selectedAccount && currentTab.value === submittedTab
  isSubmitting.value = true
  try {
    const confirmed = await confirmHyperliquidOpening({
      selectedAccount,
      params,
      openingSides: normalized.openingSides,
      isCurrent,
    })
    if (!confirmed || !isCurrent()) return
  } finally {
    isSubmitting.value = false
  }

  const uniqueId = createDraftPlanId()
  const clientCreateKey = uniqueId

  if (shouldConsumeBaseAmountUnlock) {
    emit('plan-config-committed', {
      type: normalized.type,
      params: { ...params },
      slots: Array.isArray(normalized.slots) ? normalized.slots : [],
    })
  }

  const newPlan = {
    plan_id: uniqueId,
    type: normalized.type,
    status: 'DRAFT',
    params,
    slots: Array.isArray(normalized.slots) ? normalized.slots : [],
    client_create_key: clientCreateKey,
    _optimistic_created_at: Date.now(),
  }

  if (
    newPlan.type === 'plan_both_CFswing01' ||
    newPlan.type === 'plan_both_CFswing02'
  ) {
    const seededUiState = seedCfSwingPlanUiState(newPlan)
    const defaultAutoCloseOrdersPaused = Boolean(seededUiState?.autoCloseOrdersPaused)
    newPlan.slots = newPlan.slots.map((slot) => ({
      ...slot,
      auto_close_orders_paused: defaultAutoCloseOrdersPaused,
    }))
  }

  insertOptimisticDraftPlan(newPlan)
  isSubmitting.value = true
  createDraftPlan({ plan: newPlan, clientCreateKey })
    .then((createdPlan) => {
      if (!isPredictionMarketPlanMarketType(params.marketType || params.market_type)) {
        addSymbolToHistory(params.symbol)
        addQuoteSymbolToHistory(readPlanQuoteCurrencyForHistory(params))
      }

      addToast({
        title: tGlobal('ui.board_plan.tooltip.order_placed_successfully'),
        type: 'success',
        size: 'small',
      })

      if (!shouldAutoStartPlanOnCreate(normalized.type)) return
      if (createdPlan?._optimistic_pending_start_ready) return

      const resolvedPlanId = String(createdPlan?.plan_id || '').trim()
      if (!resolvedPlanId) return
      emit('start-plan', resolvedPlanId)
    })
    .catch((e) => {
      console.error('[BoardPlan] create draft failed:', e)
      alert(e?.response?.data?.detail || e?.message || tGlobal('ui.board_plan.text.create_draft_failed'))
    })
    .finally(() => {
      isSubmitting.value = false
    })
}
const loadSymbolHistory = () => {
  symbolHistory.value = readSymbolHistory()
}
watch(symbol, (val) => {
  const upper = normalizeBaseSymbol(val)
  if (val !== upper) {
    symbol.value = upper
    return
  }
  suggestedSymbol.value = ''
  if (upper) {
    const match = getSuggestedSymbolByPrefix(symbolHistory.value, upper)
    if (match) suggestedSymbol.value = match
  }
})
onMounted(() => {
  ensureCfSwingPlanUiStateMigrationListener()
  loadSymbolHistory()
  queuePlanTabMeasurement()

  if (typeof ResizeObserver !== 'undefined' && planTabsBarRef.value) {
    planTabsResizeObserver = new ResizeObserver(() => {
      syncPlanTabMeasurements()
    })
    planTabsResizeObserver.observe(planTabsBarRef.value)
  }

  if (typeof window !== 'undefined') {
    window.addEventListener(SYMBOL_HISTORY_UPDATED_EVENT, loadSymbolHistory)
    window.addEventListener('resize', syncPlanTabMeasurements)
  }
})

onUnmounted(() => {
  if (planTabsResizeObserver) {
    planTabsResizeObserver.disconnect()
    planTabsResizeObserver = null
  }

  if (typeof window !== 'undefined') {
    window.removeEventListener(SYMBOL_HISTORY_UPDATED_EVENT, loadSymbolHistory)
    window.removeEventListener('resize', syncPlanTabMeasurements)
  }
})
</script>

<template>
  <div class="plan-view-content">
    <div ref="planTabsBarRef" class="folder-tabs-bar">
      <!-- 切换回战术面板按钮 -->
      <div class="switch-btn-container">
        <FloatingTooltip placement="left" align="center" tooltip-class="compact-floating-tooltip">
          <div class="switch-btn" @click="emit('switch-to-strategy')">
            <span v-if="showSwitchHint" class="exclamation-icon" aria-hidden="true">!</span>
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <polyline points="15 18 9 12 15 6"></polyline>
            </svg>
          </div>
          <template #content>
            <span class="tt-desc">{{ $t('ui.board_plan.tooltip.data_tooltip') }}</span>
          </template>
        </FloatingTooltip>
      </div>

      <!-- 1. 固定显示的 Folder Tabs -->
      <div
        v-for="(key, index) in fixedTabs"
        :key="key"
        class="folder-tab"
        :class="{
          'first-tab': index === 0,
          active: currentTab === key,
          'drag-over': dragOverTab === key,
        }"
        draggable="true"
        @dragstart="handleDragStart(key, $event)"
        @dragend="handleDragEnd"
        @dragover="handleDragOver(key, $event)"
        @drop="handleDrop(key)"
        @click="handleTabClick(key)"
      >
        <span class="folder-tab__label" :title="planTabLabelMap[key]">
          {{ planTabLabelMap[key] }}
        </span>
      </div>

      <!-- 2. 动态 Folder Tab -->
      <div
        v-if="overflowPool.length > 0"
        class="folder-tab"
        :class="{
          'first-tab': fixedTabs.length === 0,
          active: currentTab === dynamicTabName,
          'drag-over': dragOverTab === dynamicTabName,
        }"
        draggable="true"
        @dragstart="handleDragStart(dynamicTabName, $event)"
        @dragend="handleDragEnd"
        @dragover="handleDragOver(dynamicTabName, $event)"
        @drop="handleDrop(dynamicTabName)"
        @click="handleTabClick(dynamicTabName)"
      >
        <span class="folder-tab__label" :title="planTabLabelMap[dynamicTabName]">
          {{ planTabLabelMap[dynamicTabName] }}
        </span>
      </div>

      <!-- 3. 下拉菜单触发器 -->
      <div
        v-if="overflowPool.length > 0"
        class="tab-more-container"
        @mouseenter="dropdownOpen = true"
        @mouseleave="dropdownOpen = false"
      >
        <div class="tab-more-btn" :class="{ open: dropdownOpen }" @click.stop="dropdownOpen = !dropdownOpen">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor">
            <path d="M12 16L6 10H18L12 16Z"></path>
          </svg>
        </div>

        <Transition name="fade-fast">
          <div class="tab-dropdown-menu" v-if="dropdownOpen">
            <div
              v-for="key in dropdownList"
              :key="key"
              class="dropdown-item"
              v-option-title="planTabLabelMap[key]"
              :class="{ active: currentTab === key }"
              draggable="true"
              @dragstart="handleDragStart(key, $event)"
              @dragend="handleDragEnd"
              @click="handleTabClick(key)"
            >
              <span class="dd-label" :title="planTabLabelMap[key]">
                {{ planTabLabelMap[key] }}
              </span>
              <svg v-if="currentTab === key" class="check-icon" viewBox="0 0 24 24">
                <path
                  d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41L9 16.17z"
                  fill="currentColor"
                />
              </svg>
            </div>
          </div>
        </Transition>
      </div>
    </div>

    <div class="tab-measure-layer" aria-hidden="true">
      <div
        v-for="key in defaultTabsOrder"
        :key="`plan-measure-${key}`"
        :ref="(element) => setPlanTabMeasureRef(key, element)"
        class="folder-tab folder-tab--measure"
      >
        <span class="folder-tab__label">{{ planTabLabelMap[key] }}</span>
      </div>
      <div ref="planOverflowMeasureRef" class="tab-measure-layer__overflow">
        <div class="tab-more-container">
          <div class="tab-more-btn">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor">
              <path d="M12 16L6 10H18L12 16Z"></path>
            </svg>
          </div>
        </div>
      </div>
    </div>

    <div v-fit-button-text class="folder-content-area">
      <PlanScaled
        v-if="currentTab === 'SCALED'"
        v-model:symbol="symbol"
        v-model:marketType="scaledMarketType"
        :copiedPlan="props.copiedPlan"
        :copiedPlanVersion="copiedPlanVersion"
        :suggestedSymbol="suggestedSymbol"
        :quoteCurrency="quoteCurrency"
        :selectedAccount="selectedAccount"
        :isSubmitting="isSubmitting"
        :hyperliquidSubmitBlocked="effectiveHyperliquidSubmitBlocked"
        :hyperliquidDexType="hyperliquidTradePair.selectedDexType.value"
        :stepSize="currentStepSize"
        :minNotional="currentMinNotional"
        :minSize="currentMinSize"
        @update:quoteCurrency="quoteCurrency = $event"
        @handleTabComplete="handleTabComplete"
        @refreshSymbolData="handleRefreshSymbolData"
        @toggleQuote="toggleQuote"
        @execute-plan="handleExecutePlan"
      />

      <PlanGrid01
        v-else-if="currentTab === 'GRID01'"
        v-model:symbol="symbol"
        :copiedPlan="props.copiedPlan"
        :copiedPlanVersion="copiedPlanVersion"
        :suggestedSymbol="suggestedSymbol"
        :quoteCurrency="quoteCurrency"
        :selectedAccount="selectedAccount"
        :isSubmitting="isSubmitting"
        :hyperliquidSubmitBlocked="effectiveHyperliquidSubmitBlocked"
        :hyperliquidDexType="hyperliquidTradePair.selectedDexType.value"
        :stepSize01="currentStepSize"
        :minNotional01="currentMinNotional"
        :contractSize01="currentContractSize"
        @update:quoteCurrency="quoteCurrency = $event"
        @handleTabComplete="handleTabComplete"
        @refreshSymbolData="handleRefreshSymbolData"
        @toggleQuote="toggleQuote"
        @execute-plan="handleExecutePlan"
      />

      <PlanGrid02
        v-else-if="currentTab === 'GRID02'"
        v-model:symbol="symbol"
        :copiedPlan="props.copiedPlan"
        :copiedPlanVersion="copiedPlanVersion"
        :suggestedSymbol="suggestedSymbol"
        :quoteCurrency="quoteCurrency"
        :selectedAccount="selectedAccount"
        :isSubmitting="isSubmitting"
        :hyperliquidSubmitBlocked="effectiveHyperliquidSubmitBlocked"
        :hyperliquidDexType="hyperliquidTradePair.selectedDexType.value"
        :stepSize02="currentStepSize"
        :minNotional02="currentMinNotional"
        :contractSize02="currentContractSize"
        @handleTabComplete="handleTabComplete"
        @refreshSymbolData="handleRefreshSymbolData"
        @toggleQuote="toggleQuote"
        @execute-plan="handleExecutePlan"
      />

      <PlanCFswing01
        v-else-if="currentTab === 'CFSWING01'"
        v-model:symbol="symbol"
        :copiedPlan="props.copiedPlan"
        :copiedPlanVersion="copiedPlanVersion"
        :suggestedSymbol="suggestedSymbol"
        :quoteCurrency="quoteCurrency"
        :selectedAccount="selectedAccount"
        :isSubmitting="isSubmitting"
        :hyperliquidSubmitBlocked="effectiveHyperliquidSubmitBlocked"
        @update:quoteCurrency="quoteCurrency = $event"
        @handleTabComplete="handleTabComplete"
        @toggleQuote="toggleQuote"
        @execute-plan="handleExecutePlan"
      />

      <PlanCFswing02
        v-else-if="currentTab === 'CFSWING02'"
        v-model:symbol="symbol"
        :copiedPlan="props.copiedPlan"
        :copiedPlanVersion="copiedPlanVersion"
        :suggestedSymbol="suggestedSymbol"
        :quoteCurrency="quoteCurrency"
        :selectedAccount="selectedAccount"
        :isSubmitting="isSubmitting"
        :hyperliquidSubmitBlocked="effectiveHyperliquidSubmitBlocked"
        @update:quoteCurrency="quoteCurrency = $event"
        @handleTabComplete="handleTabComplete"
        @toggleQuote="toggleQuote"
        @execute-plan="handleExecutePlan"
      />

      <PlanHandoff
        v-else-if="currentTab === 'HANDOFF'"
        v-model:symbol="symbol"
        v-model:marketType="handoffMarketType"
        :copiedPlan="props.copiedPlan"
        :copiedPlanVersion="copiedPlanVersion"
        :suggestedSymbol="suggestedSymbol"
        :quoteCurrency="quoteCurrency"
        :selectedAccount="selectedAccount"
        :isSubmitting="isSubmitting"
        :hyperliquidSubmitBlocked="effectiveHyperliquidSubmitBlocked"
        :hyperliquidDexType="hyperliquidTradePair.selectedDexType.value"
        :stepSize="currentStepSize"
        :minNotional="currentMinNotional"
        :minSize="currentMinSize"
        :contractSize="currentContractSize"
        :tickSize="currentTickSize"
        @update:quoteCurrency="quoteCurrency = $event"
        @handleTabComplete="handleTabComplete"
        @refreshSymbolData="handleRefreshSymbolData"
        @toggleQuote="toggleQuote"
        @execute-plan="handleExecutePlan"
      />

      <PlanCPM
        v-else-if="currentTab === 'CPM'"
        v-model:symbol="symbol"
        :copiedPlan="props.copiedPlan"
        :copiedPlanVersion="copiedPlanVersion"
        :suggestedSymbol="suggestedSymbol"
        :quoteCurrency="quoteCurrency"
        :selectedAccount="selectedAccount"
        :isSubmitting="isSubmitting"
        :hyperliquidSubmitBlocked="effectiveHyperliquidSubmitBlocked"
        @execute-plan="handleExecutePlan"
      />

      <PlanGC
        v-else-if="currentTab === 'GC'"
        v-model:symbol="symbol"
        :copiedPlan="props.copiedPlan"
        :copiedPlanVersion="copiedPlanVersion"
        :suggestedSymbol="suggestedSymbol"
        :quoteCurrency="quoteCurrency"
        :selectedAccount="selectedAccount"
        :isSubmitting="isSubmitting"
        :hyperliquidSubmitBlocked="effectiveHyperliquidSubmitBlocked"
        @handleTabComplete="handleTabComplete"
        @toggleQuote="toggleQuote"
        @execute-plan="handleExecutePlan"
      />
    </div>
  </div>
</template>

<style scoped>
.plan-view-content {
  display: flex;
  flex-direction: column;
  width: 100%;
  position: relative;
}

.switch-btn-container {
  position: absolute;
  left: -8px;
  top: 0;
  bottom: 6px;
  width: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 10;
}

.switch-btn {
  position: relative;
  width: 24px;
  height: 24px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-tertiary);
  transition: all 0.2s;
  border-radius: 4px;
}
.switch-btn:hover {
  color: var(--accent-gold);
  background-color: transparent;
}
.first-tab {
  margin-left: 16px;
}

.folder-tabs-bar {
  display: flex;
  align-items: flex-end;
  background-color: transparent;
  padding: 0;
  border-bottom: 1px solid var(--border-color);
  position: relative;
  height: 28px;
}

.folder-tab {
  padding: 4px 12px 4px 12px;
  font-size: 14px;
  font-weight: normal;
  cursor: pointer;
  border-top-left-radius: 6px;
  border-top-right-radius: 6px;
  margin-right: 0px;
  position: relative;
  top: 0px;
  transition: all 0.2s;
  user-select: none;
  margin-bottom: -4px;
}
.folder-tab__label {
  display: block;
  max-width: 112px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.folder-tab.active {
  background-color: var(--bg-card);
  color: var(--text-primary);
  border: 1px solid var(--border-color);
  border-bottom: none;
  border-top: 2px solid var(--accent-gold);
  border-radius: 6px 6px 0 0;
  z-index: 5;
  position: relative;
  top: -8.5px;
  box-shadow: 0 6px 0 0 var(--bg-card);
}

.folder-tab.active::before {
  content: '';
  position: absolute;
  bottom: -5px;
  left: -6px;
  width: 6px;
  height: 6px;
  background-color: transparent;
  border-bottom-right-radius: 6px;
  box-shadow: 3px 3px 0 3px var(--bg-card);
  border-bottom: 1px solid var(--border-color);
  border-right: 1px solid var(--border-color);
}

.folder-tab.active::after {
  content: '';
  position: absolute;
  bottom: -5px;
  right: -6px;
  width: 6px;
  height: 6px;
  background-color: transparent;
  border-bottom-left-radius: 6px;
  box-shadow: -3px 3px 0 3px var(--bg-card);
  border-bottom: 1px solid var(--border-color);
  border-left: 1px solid var(--border-color);
}

.folder-tab.drag-over {
  border: 2px solid var(--accent-gold) !important;
  background-color: rgba(252, 213, 53, 0.1);
  top: -8.5px; /* 保持对齐 */
}

.folder-tab:not(.active) {
  color: var(--text-secondary);
  font-weight: 500;
  top: -8.5px;
}

.folder-tab:not(.active):hover {
  color: var(--text-primary);
  background-color: transparent;
}

.folder-content-area {
  background-color: var(--bg-card);
  padding-top: 21px;
  padding-bottom: 20px;
  padding-left: 16px;
  padding-right: 16px;
}

/* === 下拉菜单样式 === */
.tab-more-container {
  position: relative;
  height: 28px;
  display: flex;
  align-items: center;
  padding: 0 2px;
  margin-left: -12px;
  top: -2px;
}
.tab-more-btn {
  cursor: pointer;
  color: var(--text-tertiary);
  padding: 4px;
  transition:
    transform 0.2s,
    color 0.2s;
  display: flex;
  align-items: center;
  position: relative;
  top: -1px;
}
.tab-more-btn svg {
  width: 16px;
  height: 16px;
  margin-left: 8px;
  transition: transform 0.2s ease;
}
.tab-more-btn:hover,
.tab-more-container:hover .tab-more-btn {
  color: var(--text-primary);
}
.tab-more-btn.open svg {
  transform: rotate(180deg);
}

.tab-dropdown-menu {
  position: absolute;
  top: 100%;
  right: -10px;
  background-color: var(--bg-header);
  border: 1px solid #474d57;
  border-radius: 4px;
  box-shadow: 0 12px 36px rgba(0, 0, 0, 0.4);
  z-index: 200;
  min-width: 110px;
  padding: 4px 0;
  margin-top: 6px;
  margin-right: 6px;
}

.tab-dropdown-menu::before {
  content: '';
  position: absolute;
  top: -10px;
  left: 0;
  width: 100%;
  height: 10px;
  background: transparent;
}

.dropdown-item {
  padding: 8px 12px;
  font-size: 13px;
  color: var(--text-secondary);
  cursor: pointer;
  display: flex;
  justify-content: space-between;
  align-items: center;
  transition: all 0.2s;
}
.dd-label {
  display: block;
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dropdown-item:hover {
  background-color: var(--bg-segment-active);
  color: var(--text-primary);
}
.dropdown-item.active {
  color: var(--text-primary);
  font-weight: 500;
}
.check-icon {
  width: 14px;
  height: 14px;
  color: #ffffff;
  flex-shrink: 0;
  margin-left: 8px;
}
.fade-fast-enter-active,
.fade-fast-leave-active {
  transition:
    opacity 0.2s,
    transform 0.2s;
}
.fade-fast-enter-from,
.fade-fast-leave-to {
  opacity: 0;
  transform: translateY(-5px);
}

.tab-measure-layer {
  position: absolute;
  left: -9999px;
  top: 0;
  display: flex;
  align-items: center;
  visibility: hidden;
  pointer-events: none;
  white-space: nowrap;
  height: 0;
  overflow: hidden;
}

.folder-tab--measure {
  position: static;
  top: 0;
  margin-bottom: 0;
}

.tab-measure-layer__overflow {
  display: inline-flex;
  align-items: center;
}
</style>
