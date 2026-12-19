import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { createTradePairConfigBindings } from '@/composables/user/tradePairConfigBindings'
import { tGlobal } from '@/i18n'
import { ref, computed, watch, onMounted, onUnmounted, unref } from 'vue'
import api from '@/services/api/client'
import {
  getDefaultQuoteCurrencyForExchange,
  getNextQuoteCurrencyForExchange,
  normalizeQuoteCurrencyForExchange,
} from '@/composables/market/exchangeQuoteRules'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import { usePosition } from '@/composables/market/usePosition'
import { provideOkxMarginMode } from '@/composables/market/useOkxMarginMode'
import { useBaseData } from '@/composables/app/useBaseData'
import {
  resolveBinanceUsdcAutoQuoteCurrency,
  useBinanceUsdcPairsState,
} from '@/components/user/settings/BinanceUsdcPairsSettingsView.vue'
import {
  createHyperliquidTradePairSelection,
  provideHyperliquidTradePairSelection,
} from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import {
  getSuggestedSymbolByPrefix,
  readSymbolHistory,
  SYMBOL_HISTORY_UPDATED_EVENT,
} from '@/utils/symbolHistory'
import { isTradePairCompleteForConvenientQuoteMode } from '@/utils/submitValidation'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'

const STRATEGY_DIRECTION_STORAGE = {
  spotSide: 'strategy_spot_side',
  futuresAction: 'strategy_futures_action',
  futuresSide: 'strategy_futures_side',
  beCloseSide: 'strategy_be_close_side',
}

const SPOT_SIDE_OPTIONS = ['BUY', 'SELL']
const FUTURES_ACTION_OPTIONS = ['OPEN', 'CLOSE']
const FUTURES_SIDE_OPTIONS = ['BUY', 'SELL']

const getStoredOption = (key, options, fallback) => {
  const saved = localStorage.getItem(key)
  return options.includes(saved) ? saved : fallback
}

const normalizeBaseSymbol = (value) => {
  const raw = String(value || '').trim().toUpperCase()
  if (!raw) return ''
  return raw.includes('/') ? raw.split('/')[0] : raw
}

const normalizeRuntimeMarketType = (raw, fallback = 'FUTURES') => {
  const text = String(raw || '').trim().toUpperCase()
  if (text === 'PM' || text === 'PREDICTION_MARKET') return 'PM'
  if (text === 'SPOT' || text === 'CASH') return 'SPOT'
  if (['FUTURES', 'FUTURE', 'SWAP', 'PERP', 'PERPETUAL', 'CONTRACT'].includes(text)) {
    return 'FUTURES'
  }
  return fallback
}

const getStrategyMarketTypeStorageKey = (strategyKey) => {
  const key = String(strategyKey || '').trim().toLowerCase()
  return key ? `strategy_${key}_market_type` : ''
}

const normalizeAmountInputText = (rawValue) => {
  if (rawValue === null || rawValue === undefined) return ''

  const text = String(rawValue).trim()
  if (!text) return ''

  const numericValue = Number(text)
  if (!Number.isFinite(numericValue)) return text

  return formatPlainNumberText(text)
}

const getStoredMarketType = (strategyKey, fallback = 'FUTURES') => {
  const normalizedFallback = normalizeRuntimeMarketType(fallback)
  const storageKey = getStrategyMarketTypeStorageKey(strategyKey)
  if (!storageKey || typeof localStorage === 'undefined') return normalizedFallback
  return normalizeRuntimeMarketType(localStorage.getItem(storageKey), normalizedFallback)
}

const resolveStrategyPriceScene = (strategyKey) => {
  const normalizedKey = String(strategyKey || '').trim().toLowerCase()
  if (normalizedKey === 'trail') return 'TRAIL_FORM_CURRENT_PRICE'
  if (normalizedKey === 'btd') return 'BTD_FORM_CURRENT_PRICE'
  if (normalizedKey === 'strangle') return 'STRANGLE_FORM_CURRENT_PRICE'
  if (normalizedKey === 'manual_entry') return 'MANUAL_ENTRY_FORM_CURRENT_PRICE'
  if (['limit_in_exchange', 'ladder'].includes(normalizedKey)) return 'LIMIT_IN_EX_FORM_PRICE_BACKGROUND'
  if (normalizedKey === 'flip') return 'FLIP_FORM_PNL_ESTIMATE'
  return 'STRATEGY_FORM_PRICE_LINKAGE'
}

export function useStrategyRuntime(
  props,
  {
    strategyKey = '',
    enablePricePolling = true,
    priceRequestTimeoutMs = 800,
    forceFutures = false,
    defaultOrderMode = 'BY_QUOTE',
    directionSideRepresentsPosition = false,
    configMemoryFields = [],
    tradePairControlBehavior = {},
    referencePriceType = null,
  } = {},
) {
  const strategyPriceScene = resolveStrategyPriceScene(strategyKey)
  const normalizedTradePairControlBehavior = {
    autoComplete: tradePairControlBehavior.autoComplete !== false,
    microPosition: tradePairControlBehavior.microPosition !== false,
    feedReference: tradePairControlBehavior.feedReference !== false,
    marketRules: tradePairControlBehavior.marketRules !== false,
  }
  const {
    autoSwitchBinanceUsdc,
    convenientQuoteUnitEnabled,
  } = useBaseData()
  const { binanceUsdcPairs, isBinanceUsdcPair } = useBinanceUsdcPairsState()
  const marginMode = ref('isolated')
  const {
    positionCache,
    maxPosition,
    positionEntryPrice,
    positionLongEntry,
    positionShortEntry,
    positionLongAmt,
    positionShortAmt,
    isFetchingPos,
    currentPriceRef,
    currentStepSize,
    currentMinNotional,
    currentMinSize,
    currentTickSize,
    resetPositionData,
    resetMarketSnapshot,
    loadPositionCache,
    refreshPositionOnly,
    refreshMarketRulesOnly,
    fetchPosition,
  } = usePosition({ marginMode })

  const symbol = ref('')
  const quoteCurrency = ref('USDT')
  const orderMode = ref(defaultOrderMode)
  const amount = ref('')
  const marketType = ref(forceFutures ? 'FUTURES' : getStoredMarketType(strategyKey, 'FUTURES'))
  const okxMargin = provideOkxMarginMode(props, {
    mode: marginMode,
    marketType: () => marketType.value,
    onModeChange: () => fetchPositionOnce(),
  })
  const spotSide = ref(getStoredOption(STRATEGY_DIRECTION_STORAGE.spotSide, SPOT_SIDE_OPTIONS, 'BUY'))
  const futuresAction = ref(
    getStoredOption(STRATEGY_DIRECTION_STORAGE.futuresAction, FUTURES_ACTION_OPTIONS, 'OPEN'),
  )
  const futuresSide = ref(
    getStoredOption(STRATEGY_DIRECTION_STORAGE.futuresSide, FUTURES_SIDE_OPTIONS, 'BUY'),
  )
  const triggerPrice = ref('')
  const triggerCondition = ref('>=')
  const hasManualTriggerConditionOverride = ref(false)

  const symbolHistory = ref([])
  const suggestedSymbol = ref('')
  const priceTrend = ref('')
  const isApplyingCommonPreset = ref(false)
  let commonPresetApplyToken = 0

  let pricePollingTimer = null
  let pricePollingGeneration = 0
  let pendingPriceGeneration = null

  const selectedExchangeId = computed(() => {
    if (!props.selectedAccount) return ''
    return String(props.selectedAccount).split('/')[0] || ''
  })

  const selectedAccountName = computed(() => {
    const account = (props.availableAccounts || []).find(
      (a) => a.id === props.selectedAccount && !a.isBreak,
    )
    return account ? account.name : tGlobal('strategy.use_strategy_runtime.text.name')
  })

  const selectedAccountIsDemo = computed(() => {
    const account = (props.availableAccounts || []).find(
      (a) => a.id === props.selectedAccount && !a.isBreak,
    )
    return Boolean(account?.local_account_is_demo)
  })

  const slotLimitInfo = computed(() => {
    if (props.mode !== 'EMBEDDED') return null
    const limitInfo = props.slotConfig?._limitInfo
    return limitInfo && typeof limitInfo === 'object' ? limitInfo : null
  })

  const remainingQuota = computed(() => {
    if (props.mode !== 'EMBEDDED' || !props.slotConfig) return 0

    const total = parseFloat(props.slotConfig.quota || 0)
    if (!Number.isFinite(total) || total <= 0) return 0

    const tasks = props.slotConfig.tasks || []
    const editingId = props.slotConfig.editing_task_id

    const used = tasks.reduce((sum, t) => {
      if (t.isPlaceholder || t.status === 'CANCELLED' || t.task_id === editingId) {
        return sum
      }
      return sum + parseFloat(t.params?.amount || 0)
    }, 0)

    const left = total - used
    return Math.max(0, parseFloat(left.toFixed(6)))
  })

  const smartMaxPosition = computed(() => {
    if (props.mode === 'EMBEDDED') {
      if (slotLimitInfo.value && Number.isFinite(parseFloat(slotLimitInfo.value.remaining))) {
        return parseFloat(slotLimitInfo.value.remaining)
      }

      const slotQuota = parseFloat(props.slotConfig?.quota || 0)
      if (Number.isFinite(slotQuota) && slotQuota > 0) {
        return slotQuota
      }
    }

    if (marketType.value === 'FUTURES' && futuresAction.value === 'CLOSE') {
      if (strategyKey === 'flip') {
        if (futuresSide.value === 'BUY') return positionLongAmt.value
        if (futuresSide.value === 'SELL') return positionShortAmt.value
      } else {
        if (futuresSide.value === 'BUY') return positionShortAmt.value
        if (futuresSide.value === 'SELL') return positionLongAmt.value
      }
    }

    return maxPosition.value
  })

  const smartMaxPositionDisplay = computed(() => formatPlainNumberText(smartMaxPosition.value))
  const maxPositionDisplay = computed(() => formatPlainNumberText(maxPosition.value))
  const positionLongAmtDisplay = computed(() => formatPlainNumberText(positionLongAmt.value))
  const positionShortAmtDisplay = computed(() => formatPlainNumberText(positionShortAmt.value))
  const embeddedAmountTabFillValue = computed(() => {
    if (props.mode !== 'EMBEDDED') return ''

    const raw =
      props.slotConfig?._embeddedAmountFillValue ?? props.slotConfig?._embeddedAmountPlaceholder
    const num = Number(raw)
    if (Number.isFinite(num) && num > 0) {
      return formatPlainNumberText(num)
    }

    const text = String(raw ?? '').trim()
    return text && Number(text) > 0 ? text : ''
  })

  const showMaxBtn = computed(() => {
    const normalizedMarketType = String(marketType.value || '').trim().toUpperCase()
    const normalizedOrderMode = String(orderMode.value || '').trim().toUpperCase()
    const normalizedSpotSide = String(spotSide.value || '').trim().toUpperCase()
    const normalizedFuturesSide = String(futuresSide.value || '').trim().toUpperCase()

    if (normalizedOrderMode !== 'BY_BASE' || !symbol.value) return false

    if (normalizedMarketType === 'SPOT') {
      return normalizedSpotSide === 'SELL' || normalizedFuturesSide === 'SELL'
    }

    return normalizedMarketType === 'FUTURES' && futuresAction.value === 'CLOSE'
  })

  const getDefaultQuoteCurrencyForAccount = () => {
    return getDefaultQuoteCurrencyForExchange(selectedExchangeId.value, selectedAccountIsDemo.value)
  }

  const effectiveMarketType = computed(() =>
    forceFutures ? 'FUTURES' : normalizeRuntimeMarketType(marketType.value),
  )
  const isPredictionMarketType = computed(() => effectiveMarketType.value === 'PM')
  const isTradePairReadyForRemoteQuery = () =>
    isTradePairCompleteForConvenientQuoteMode({
      convenientQuoteUnitEnabled: convenientQuoteUnitEnabled.value,
      symbol: symbol.value,
      quoteCurrency: quoteCurrency.value,
    })
  const resolveAutoSwitchBinanceUsdcQuote = ({
    marketTypeValue = effectiveMarketType.value,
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

  const applyAutoSwitchBinanceUsdcQuote = (options = {}) => {
    const nextQuote = resolveAutoSwitchBinanceUsdcQuote(options)
    if (!nextQuote || nextQuote === quoteCurrency.value) return false
    quoteCurrency.value = nextQuote
    return true
  }

  const hyperliquidTradePair = provideHyperliquidTradePairSelection(
    createHyperliquidTradePairSelection({
      symbolRef: symbol,
      quoteCurrencyRef: quoteCurrency,
      exchangeIdRef: selectedExchangeId,
      selectedAccountIdRef: computed(() => props.selectedAccount || ''),
      selectedAccountIsDemoRef: selectedAccountIsDemo,
      marketTypeRef: effectiveMarketType,
    }),
  )

  const loadSymbolHistory = () => {
    symbolHistory.value = readSymbolHistory()
  }

  const handleSymbolHistoryUpdated = () => {
    loadSymbolHistory()
    updateSuggestedSymbol()
  }

  const updateSuggestedSymbol = () => {
    priceTrend.value = ''
    const key = normalizeBaseSymbol(symbol.value)
    suggestedSymbol.value = ''
    if (!key) return

    const match = getSuggestedSymbolByPrefix(symbolHistory.value, key)
    if (match) suggestedSymbol.value = normalizeBaseSymbol(match)
  }

  const stopPricePolling = () => {
    pricePollingGeneration += 1
    if (!pricePollingTimer) return
    clearInterval(pricePollingTimer)
    pricePollingTimer = null
  }

  const pollPrice = async () => {
    if (!enablePricePolling) return
    if (effectiveMarketType.value === 'PM') return
    if (!props.selectedAccount || !isTradePairReadyForRemoteQuery()) return
    if (selectedExchangeId.value === 'hyperliquid' && hyperliquidTradePair.submitBlocked.value) return
    const generation = pricePollingGeneration
    if (pendingPriceGeneration === generation) return
    pendingPriceGeneration = generation

    try {
      const exchange = selectedExchangeId.value
      const account = String(props.selectedAccount || '').split('/')[1] || ''
      const requestedPriceType = unref(referencePriceType) || undefined
      const res = await api.get('/price', {
        params: {
          exchange,
          account,
          symbol: symbol.value,
          quote_currency: quoteCurrency.value,
          market_type: effectiveMarketType.value,
          scene: strategyPriceScene,
          price_type: requestedPriceType,
          hyperliquid_dex_type:
            selectedExchangeId.value === 'hyperliquid' && effectiveMarketType.value === 'FUTURES'
              ? hyperliquidTradePair.selectedDexType.value || undefined
              : undefined,
        },
        timeout: priceRequestTimeoutMs,
      })
      if (generation === pricePollingGeneration && requestedPriceType === (unref(referencePriceType) || undefined) && res?.data && res.data.price > 0) {
        currentPriceRef.value = res.data.price
      }
    } catch {
      // ignore intermittent price failures
    } finally {
      if (pendingPriceGeneration === generation) pendingPriceGeneration = null
    }
  }

  const startPricePolling = () => {
    stopPricePolling()
    if (!enablePricePolling) return
    if (effectiveMarketType.value === 'PM') return
    if (!props.selectedAccount || !isTradePairReadyForRemoteQuery()) return

    pollPrice()
    pricePollingTimer = setInterval(
      pollPrice,
      getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.LIVE_PRICE),
    )
  }

  const handleFrontendPollingSettingsUpdated = () => {
    if (!pricePollingTimer) return
    startPricePolling()
  }

  const fetchPositionOnce = (scene = POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH) => {
    if (!props.selectedAccount) return
    if (effectiveMarketType.value === 'PM') {
      resetPositionData(amount)
      currentPriceRef.value = 0
      return
    }
    if (!isTradePairReadyForRemoteQuery()) return
    if (selectedExchangeId.value === 'hyperliquid' && hyperliquidTradePair.submitBlocked.value) {
      resetPositionData(amount)
      currentPriceRef.value = 0
      return
    }
    let positionSide = ''
    if (marketType.value === 'FUTURES') {
      const normalizedAction = String(futuresAction.value || '').trim().toUpperCase()
      const normalizedSide = String(futuresSide.value || '').trim().toUpperCase()
      if (normalizedAction === 'OPEN') {
        positionSide = normalizedSide === 'SELL' ? 'SHORT' : 'LONG'
      } else if (normalizedAction === 'CLOSE') {
        if (strategyKey === 'flip') {
          positionSide = normalizedSide === 'SELL' ? 'SHORT' : 'LONG'
        } else {
          positionSide = normalizedSide === 'BUY' ? 'SHORT' : 'LONG'
        }
      }
    }
    return refreshPositionOnly(
      symbol.value,
      props.selectedAccount,
      quoteCurrency.value,
      positionSide,
      amount,
      effectiveMarketType.value,
      selectedExchangeId.value === 'hyperliquid' && effectiveMarketType.value === 'FUTURES'
        ? hyperliquidTradePair.selectedDexType.value || ''
        : '',
      scene,
    )
  }

  const fetchMarketRulesOnce = (scene = '') => {
    if (!props.selectedAccount) return
    if (effectiveMarketType.value === 'PM') {
      resetMarketSnapshot()
      return
    }
    if (!isTradePairReadyForRemoteQuery()) return
    if (selectedExchangeId.value === 'hyperliquid' && hyperliquidTradePair.submitBlocked.value) return
    refreshMarketRulesOnly(
      symbol.value,
      props.selectedAccount,
      quoteCurrency.value,
      futuresSide.value,
      amount,
      effectiveMarketType.value,
      selectedExchangeId.value === 'hyperliquid' && effectiveMarketType.value === 'FUTURES'
        ? hyperliquidTradePair.selectedDexType.value || ''
        : '',
      { force: true, scene },
    )
  }

  const applySuggestedSymbolForTradePairControl = () => {
    if (!normalizedTradePairControlBehavior.autoComplete) return false
    const nextSuggested = normalizeBaseSymbol(suggestedSymbol.value)
    if (!nextSuggested) return false

    symbol.value = nextSuggested
    suggestedSymbol.value = ''
    return true
  }

  const runTradePairControlAction = (scene = POSITION_SCENE_KEYS.MANUAL_REFRESH) => {
    if (!props.selectedAccount) return

    const shouldQueryRemote =
      normalizedTradePairControlBehavior.microPosition ||
      normalizedTradePairControlBehavior.feedReference ||
      normalizedTradePairControlBehavior.marketRules

    if (effectiveMarketType.value === 'PM') {
      if (shouldQueryRemote) {
        resetPositionData(amount)
        currentPriceRef.value = 0
      }
      return
    }

    if (!isTradePairReadyForRemoteQuery()) return

    if (selectedExchangeId.value === 'hyperliquid' && hyperliquidTradePair.submitBlocked.value) {
      if (shouldQueryRemote) {
        resetPositionData(amount)
        currentPriceRef.value = 0
      }
      return
    }

    if (normalizedTradePairControlBehavior.microPosition) {
      fetchPositionOnce(scene)
    }
    if (normalizedTradePairControlBehavior.marketRules) {
      fetchMarketRulesOnce(scene)
    }
    if (normalizedTradePairControlBehavior.feedReference) {
      startPricePolling()
    }
  }

  const triggerPositionAndPrice = (
    scene = POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH,
  ) => {
    runTradePairControlAction(scene)
  }

  const refreshPosition = () => {
    runTradePairControlAction(POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH)
  }

  const handleTabComplete = () => {
    applySuggestedSymbolForTradePairControl()
    runTradePairControlAction(POSITION_SCENE_KEYS.TAB_COMPLETE)
  }

  const tradePairCompleteForSubmit = computed(() =>
    isPredictionMarketType.value ||
    isTradePairCompleteForConvenientQuoteMode({
      convenientQuoteUnitEnabled: convenientQuoteUnitEnabled.value,
      symbol: symbol.value,
      quoteCurrency: quoteCurrency.value,
    }),
  )

  const tradePairSubmitBlockedReason = computed(() =>
    tradePairCompleteForSubmit.value
      ? ''
      : tGlobal('strategy.strategy_wick.dialog.enter_trading_pair'),
  )

  const ensureTradePairReadyForSubmit = () => {
    const reason = tradePairSubmitBlockedReason.value
    if (!reason) return true
    alert(reason)
    return false
  }

  const toggleQuote = () => {
    if (!convenientQuoteUnitEnabled.value) return
    quoteCurrency.value = getNextQuoteCurrencyForExchange(
      selectedExchangeId.value,
      quoteCurrency.value,
      selectedAccountIsDemo.value,
      effectiveMarketType.value,
    )
  }

  const handleAmountTab = () => {
    if (String(amount.value ?? '').trim()) return

    if (embeddedAmountTabFillValue.value) {
      amount.value = embeddedAmountTabFillValue.value
      return
    }

    if (showMaxBtn.value && smartMaxPosition.value > 0) {
      amount.value = normalizeAmountInputText(smartMaxPosition.value)
    }
  }

  watch(
    [selectedExchangeId, quoteCurrency, selectedAccountIsDemo, convenientQuoteUnitEnabled, effectiveMarketType],
    ([exchangeId, currentQuote, accountIsDemo]) => {
      if (!convenientQuoteUnitEnabled.value) return
      const normalizedQuote = normalizeQuoteCurrencyForExchange(
        exchangeId,
        currentQuote,
        accountIsDemo,
        effectiveMarketType.value,
      )
      if (normalizedQuote !== String(currentQuote || '').trim().toUpperCase()) {
        quoteCurrency.value = normalizedQuote
      }
    },
    { immediate: true },
  )

  const fillMax = (value = null) => {
    if (value !== null && value !== undefined) {
      amount.value = normalizeAmountInputText(value)
      return
    }
    if (smartMaxPosition.value > 0) {
      amount.value = normalizeAmountInputText(smartMaxPosition.value)
    }
  }

  const toggleTriggerCondition = () => {
    hasManualTriggerConditionOverride.value = true
    triggerCondition.value = triggerCondition.value === '>=' ? '<=' : '>='
  }

  const isEmbeddedFieldReadOnly = (field) => {
    if (props.mode !== 'EMBEDDED') return false
    const readOnlyFields = props.slotConfig?._readOnlyFields
    return Array.isArray(readOnlyFields) && readOnlyFields.includes(field)
  }

  const presetHasAny = (source, keys = []) => {
    if (!source || typeof source !== 'object') return false
    const nested = source.params && typeof source.params === 'object' ? source.params : null
    return keys.some(
      (key) =>
        Object.prototype.hasOwnProperty.call(source, key) ||
        (nested && Object.prototype.hasOwnProperty.call(nested, key)),
    )
  }

  const shouldKeepEmbeddedInitialOrderMode = () =>
    props.mode === 'EMBEDDED' &&
    (presetHasAny(props.planParams, ['orderMode', 'order_mode']) ||
      presetHasAny(props.slotConfig, ['orderMode', 'order_mode']))

  const canAutoSyncOrderMode = () => {
    if (isApplyingCommonPreset.value) return false
    return !isEmbeddedFieldReadOnly('orderMode')
  }

  const syncOrderModeByCurrentMarketDirection = () => {
    if (!canAutoSyncOrderMode()) return
    if (defaultOrderMode !== 'BY_QUOTE') return

    const normalizedMarketType = normalizeRuntimeMarketType(marketType.value)
    if (normalizedMarketType === 'PM') {
      if (!FUTURES_SIDE_OPTIONS.includes(futuresSide.value)) return
      orderMode.value = futuresSide.value === 'SELL' ? 'BY_BASE' : 'BY_QUOTE'
      return
    }

    if (normalizedMarketType === 'FUTURES') {
      if (!FUTURES_ACTION_OPTIONS.includes(futuresAction.value)) return
      orderMode.value = futuresAction.value === 'OPEN' ? 'BY_QUOTE' : 'BY_BASE'
      return
    }

    if (normalizedMarketType === 'SPOT') {
      if (!SPOT_SIDE_OPTIONS.includes(spotSide.value)) return
      orderMode.value = spotSide.value === 'BUY' ? 'BY_QUOTE' : 'BY_BASE'
    }
  }

  const initOrderModeFromPmSideOnce = () => {
    if (!canAutoSyncOrderMode()) return
    if (shouldKeepEmbeddedInitialOrderMode()) return
    if (normalizeRuntimeMarketType(marketType.value) !== 'PM') return
    if (defaultOrderMode !== 'BY_QUOTE') return
    if (!FUTURES_SIDE_OPTIONS.includes(futuresSide.value)) return
    orderMode.value = futuresSide.value === 'SELL' ? 'BY_BASE' : 'BY_QUOTE'
  }

  const initOrderModeFromFuturesActionOnce = () => {
    if (!canAutoSyncOrderMode()) return
    if (shouldKeepEmbeddedInitialOrderMode()) return
    if (marketType.value !== 'FUTURES') return
    if (defaultOrderMode !== 'BY_QUOTE') return
    if (!FUTURES_ACTION_OPTIONS.includes(futuresAction.value)) return
    orderMode.value = futuresAction.value === 'OPEN' ? 'BY_QUOTE' : 'BY_BASE'
  }

  const initOrderModeFromSpotSideOnce = () => {
    if (!canAutoSyncOrderMode()) return
    if (shouldKeepEmbeddedInitialOrderMode()) return
    if (marketType.value !== 'SPOT') return
    if (defaultOrderMode !== 'BY_QUOTE') return
    if (!SPOT_SIDE_OPTIONS.includes(spotSide.value)) return
    orderMode.value = spotSide.value === 'BUY' ? 'BY_QUOTE' : 'BY_BASE'
  }

  const applyCommonPreset = (params) => {
    if (!params || typeof params !== 'object') return
    if (!okxMargin.locked.value && ['cross', 'isolated'].includes(params.margin_mode)) marginMode.value = params.margin_mode
    const applyToken = ++commonPresetApplyToken
    isApplyingCommonPreset.value = true
    Promise.resolve().then(() => {
      if (commonPresetApplyToken === applyToken) {
        isApplyingCommonPreset.value = false
        // 计划默认金额模式不覆盖新平仓子任务的方向默认值；已配置子任务及锁定字段保持原值。
        if (
          props.mode === 'EMBEDDED' &&
          !presetHasAny(props.slotConfig, ['orderMode', 'order_mode']) &&
          marketType.value === 'FUTURES' &&
          futuresAction.value === 'CLOSE'
        ) {
          syncOrderModeByCurrentMarketDirection()
        }
      }
    })

    if (params.symbol) {
      const normalized = normalizeBaseSymbol(params.symbol)
      symbol.value = normalized === 'MULTI' ? '' : normalized
    }
    if (params.quote_currency || params.quoteCurrency) {
      quoteCurrency.value = String(params.quote_currency || params.quoteCurrency).toUpperCase()
    }
    if (params.orderMode) orderMode.value = params.orderMode
    if (params.amount !== undefined && params.amount !== null && params.amount !== '') {
      amount.value = params.amount
    }
    if (params.marketType || params.market_type) {
      marketType.value = params.marketType || params.market_type
    }
    if (params.spotSide) spotSide.value = params.spotSide
    if (params.futuresAction) futuresAction.value = params.futuresAction
    if (params.futuresSide || params.side) {
      futuresSide.value = params.futuresSide || params.side
    }
    if (params.triggerPrice !== undefined && params.triggerPrice !== null && params.triggerPrice !== '') {
      triggerPrice.value = params.triggerPrice
    }
    if (params.triggerCondition) triggerCondition.value = params.triggerCondition

    const presetDexType = String(
      params.hyperliquidDexType || params.hyperliquid_dex_type || '',
    )
      .trim()
      .toLowerCase()
    const presetMarketType = normalizeRuntimeMarketType(
      params.marketType || params.market_type || marketType.value,
    )
    if (
      selectedExchangeId.value === 'hyperliquid' &&
      presetDexType &&
      presetMarketType === 'FUTURES' &&
      typeof hyperliquidTradePair?.confirmOption === 'function'
    ) {
      hyperliquidTradePair.confirmOption({
        base_symbol: normalizeBaseSymbol(params.symbol),
        quote_symbol: params.quote_currency || params.quoteCurrency || quoteCurrency.value,
        dex: presetDexType,
      })
    }
  }

  const buildBasePayload = (strategyName, overrides = {}) => {
    const normalizedSymbol = normalizeBaseSymbol(symbol.value)
    const payload = {
      strategy_name: strategyName,
      symbol: normalizedSymbol,
      quote_currency: quoteCurrency.value,
      quoteCurrency: quoteCurrency.value,
      convenient_quote_unit_enabled: convenientQuoteUnitEnabled.value,
      convenientQuoteUnitEnabled: convenientQuoteUnitEnabled.value,
      amount: amount.value,
      orderMode: orderMode.value,
      marketType: effectiveMarketType.value,
      market_type: effectiveMarketType.value,
      side: effectiveMarketType.value === 'SPOT' ? spotSide.value : futuresSide.value,
      action: effectiveMarketType.value === 'FUTURES' ? futuresAction.value : '',
      triggerPrice: triggerPrice.value || 0,
      triggerCondition: triggerCondition.value,
      ...overrides,
      ...okxMargin.payload(),
    }
    if (effectiveMarketType.value === 'PM') {
      payload.side = futuresSide.value || spotSide.value || payload.side
      payload.action = ''
    }
    if (selectedExchangeId.value === 'hyperliquid' && effectiveMarketType.value === 'FUTURES') {
      payload.hyperliquidDexType = hyperliquidTradePair.selectedDexType.value || ''
      payload.hyperliquid_dex_type = hyperliquidTradePair.selectedDexType.value || ''
    }
    return payload
  }

  watch(futuresAction, (value) => {
    if (!FUTURES_ACTION_OPTIONS.includes(value)) return
    localStorage.setItem(STRATEGY_DIRECTION_STORAGE.futuresAction, value)

    // 兼容拆分前行为：合约仓位在开/平仓切换时自动联动下单模式
    if (marketType.value !== 'FUTURES') return
    if (canAutoSyncOrderMode()) {
      orderMode.value = value === 'OPEN' ? 'BY_QUOTE' : 'BY_BASE'
    }
  })

  watch(futuresSide, (value) => {
    if (!FUTURES_SIDE_OPTIONS.includes(value)) return
    localStorage.setItem(STRATEGY_DIRECTION_STORAGE.futuresSide, value)

    if (normalizeRuntimeMarketType(marketType.value) !== 'PM') return
    if (canAutoSyncOrderMode() && defaultOrderMode === 'BY_QUOTE') {
      orderMode.value = value === 'SELL' ? 'BY_BASE' : 'BY_QUOTE'
    }
  })

  watch(spotSide, (value) => {
    if (!SPOT_SIDE_OPTIONS.includes(value)) return
    localStorage.setItem(STRATEGY_DIRECTION_STORAGE.spotSide, value)

    if (marketType.value !== 'SPOT') return
    if (canAutoSyncOrderMode()) {
      orderMode.value = value === 'BUY' ? 'BY_QUOTE' : 'BY_BASE'
    }
  })

  watch(marketType, (value) => {
    const normalized = forceFutures ? 'FUTURES' : normalizeRuntimeMarketType(value)
    if (normalized !== value) {
      marketType.value = normalized
      return
    }
    const storageKey = getStrategyMarketTypeStorageKey(strategyKey)
    if (!storageKey || typeof localStorage === 'undefined') return
    localStorage.setItem(storageKey, normalized)
  }, { immediate: true })

  watch(currentPriceRef, (next, prev) => {
    if (next > prev) priceTrend.value = 'up'
    else if (next < prev) priceTrend.value = 'down'
  })

  const canAutoAlignTriggerCondition = computed(() => {
    if (props.mode !== 'EMBEDDED') return false
    const slotCfg = props.slotConfig
    if (!slotCfg || typeof slotCfg !== 'object') return false

    const hasSlotTriggerPrice =
      slotCfg.triggerPrice !== undefined &&
      slotCfg.triggerPrice !== null &&
      `${slotCfg.triggerPrice}`.trim() !== ''
    if (!hasSlotTriggerPrice) return false

    const hasExplicitSlotCondition =
      typeof slotCfg.triggerCondition === 'string' && slotCfg.triggerCondition.trim() !== ''
    return !hasExplicitSlotCondition
  })

  const getAutoAlignedTriggerCondition = () => {
    const trigger = parseFloat(triggerPrice.value)
    const livePrice = parseFloat(currentPriceRef.value)
    if (!Number.isFinite(trigger) || trigger <= 0) return null
    if (!Number.isFinite(livePrice) || livePrice <= 0) return null
    return trigger < livePrice ? '<=' : '>='
  }

  watch(
    [canAutoAlignTriggerCondition, triggerPrice, currentPriceRef],
    () => {
      if (!canAutoAlignTriggerCondition.value) return
      if (hasManualTriggerConditionOverride.value) return

      const aligned = getAutoAlignedTriggerCondition()
      if (!aligned || aligned === triggerCondition.value) return
      triggerCondition.value = aligned
    },
    { immediate: true },
  )

  watch(
    () => props.slotConfig,
    () => {
      hasManualTriggerConditionOverride.value = false
    },
    { immediate: true },
  )

  watch(
    () => props.selectedAccount,
    (newValue) => {
      if (!newValue) {
        stopPricePolling()
        return
      }

      if (normalizeRuntimeMarketType(marketType.value) !== 'PM') {
        loadPositionCache(newValue, marketType.value)
      } else {
        resetPositionData(amount)
      }
      if (props.mode !== 'EMBEDDED') {
        if (convenientQuoteUnitEnabled.value) {
          quoteCurrency.value = getDefaultQuoteCurrencyForAccount()
        }
      }
    },
    { immediate: true },
  )

  watch(symbol, () => {
    stopPricePolling()
    updateSuggestedSymbol()
    if (!symbol.value) currentPriceRef.value = 0
  })

  // 自动绑定当前交易对并读取共享仓位；手动刷新才发起单币仓位查询。
  watch(
    [
      () => props.selectedAccount,
      symbol,
      quoteCurrency,
      effectiveMarketType,
      futuresSide,
      convenientQuoteUnitEnabled,
      () => hyperliquidTradePair.selectedDexType.value,
      () => hyperliquidTradePair.submitBlocked.value,
    ],
    () => {
      const canReadPosition =
        effectiveMarketType.value !== 'PM' &&
        isTradePairReadyForRemoteQuery() &&
        !(selectedExchangeId.value === 'hyperliquid' && hyperliquidTradePair.submitBlocked.value)
      fetchPosition(
        canReadPosition ? symbol.value : '',
        props.selectedAccount,
        quoteCurrency.value,
        futuresSide.value,
        amount,
        effectiveMarketType.value,
        selectedExchangeId.value === 'hyperliquid' && effectiveMarketType.value === 'FUTURES'
          ? hyperliquidTradePair.selectedDexType.value || ''
          : '',
        { refreshRemote: false, loadMarketRules: false },
      )
    },
    { immediate: true, flush: 'post' },
  )

  watch(
    [
      () => props.selectedAccount,
      symbol,
      autoSwitchBinanceUsdc,
      convenientQuoteUnitEnabled,
      binanceUsdcPairs,
      effectiveMarketType,
    ],
    ([, newSymbol, , , , currentMarketType]) => {
      applyAutoSwitchBinanceUsdcQuote({
        symbolValue: normalizeBaseSymbol(newSymbol),
        marketTypeValue: currentMarketType,
      })
    },
    { immediate: true },
  )

  onMounted(() => {
    initOrderModeFromFuturesActionOnce()
    initOrderModeFromSpotSideOnce()
    initOrderModeFromPmSideOnce()
    loadSymbolHistory()
    if (typeof window !== 'undefined') {
      window.addEventListener(SYMBOL_HISTORY_UPDATED_EVENT, handleSymbolHistoryUpdated)
      window.addEventListener(
        FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
        handleFrontendPollingSettingsUpdated,
      )
    }
    if (props.selectedAccount) {
      if (normalizeRuntimeMarketType(marketType.value) !== 'PM') {
        loadPositionCache(props.selectedAccount, marketType.value)
      }
    }
  })

  watch(marketType, (newMarketType) => {
    if (!props.selectedAccount) return
    if (normalizeRuntimeMarketType(newMarketType) === 'PM') {
      resetPositionData(amount)
      syncOrderModeByCurrentMarketDirection()
      return
    }
    loadPositionCache(props.selectedAccount, newMarketType)
    syncOrderModeByCurrentMarketDirection()
  })

  watch(
    [() => hyperliquidTradePair.submitBlocked.value, () => hyperliquidTradePair.selectedDexType.value],
    ([blocked, dexType], [prevBlocked, prevDexType]) => {
      if (selectedExchangeId.value !== 'hyperliquid') return
      const nextDexType = String(dexType || '').trim().toLowerCase()
      if (!nextDexType || blocked) return

      const becameConfirmed = Boolean(prevBlocked) && !blocked
      const changedConfirmedDex =
        !blocked &&
        String(prevDexType || '').trim().toLowerCase() !== nextDexType

      if (becameConfirmed || changedConfirmedDex) {
        runTradePairControlAction(POSITION_SCENE_KEYS.HL_CONFIRM_SUBNET)
      }
    },
    { immediate: false },
  )

  watch(orderMode, () => {
    // 兼容拆分前行为：独立模式下切换下单模式时清空数量，避免旧值误用
    if (props.mode !== 'EMBEDDED' && !isApplyingCommonPreset.value) {
      amount.value = ''
    }
  })

  onUnmounted(() => {
    if (typeof window !== 'undefined') {
      window.removeEventListener(SYMBOL_HISTORY_UPDATED_EVENT, handleSymbolHistoryUpdated)
      window.removeEventListener(
        FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
        handleFrontendPollingSettingsUpdated,
      )
    }
    stopPricePolling()
  })

  const rememberedPositionSide = computed({
    get: () => {
      const longSide = futuresAction.value === 'CLOSE' && !directionSideRepresentsPosition ? 'SELL' : 'BUY'
      return futuresSide.value === longSide ? 'LONG' : 'SHORT'
    },
    set: (value) => {
      const longSide = futuresAction.value === 'CLOSE' && !directionSideRepresentsPosition ? 'SELL' : 'BUY'
      futuresSide.value = value === 'LONG' ? longSide : longSide === 'BUY' ? 'SELL' : 'BUY'
    },
  })
  const configMemoryBindings = {
    marketType: { source: marketType, allowed: forceFutures ? ['FUTURES'] : ['FUTURES', 'SPOT', 'PM'] },
    ...createTradePairConfigBindings(symbol, quoteCurrency, {
      available: () => !isPredictionMarketType.value,
      resolveQuote: (value) => resolveAutoSwitchBinanceUsdcQuote({ quoteValue: value }) || value,
    }),
    futuresAction: { source: futuresAction, allowed: FUTURES_ACTION_OPTIONS, defaultValue: 'OPEN' },
    positionSide: { source: rememberedPositionSide, allowed: ['LONG', 'SHORT'], defaultValue: 'LONG' },
    spotSide: { source: spotSide, allowed: SPOT_SIDE_OPTIONS, defaultValue: 'BUY' },
    orderMode: { source: orderMode, allowed: ['BY_QUOTE', 'BY_BASE'], defaultValue: defaultOrderMode },
    orderAmount: amount,
    triggerPrice,
    triggerCondition: { source: triggerCondition, allowed: ['>=', '<='] },
  }
  usePageConfigMemory(`strategy:${strategyKey}`, Object.fromEntries(
    Object.entries(configMemoryBindings).filter(([key]) =>
      key === 'tradePairSymbol' || key === 'tradePairQuoteCurrency' || configMemoryFields.includes(key)),
  ), { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask })

  return {
    symbol,
    quoteCurrency,
    orderMode,
    amount,
    marketType,
    spotSide,
    futuresAction,
    futuresSide,
    triggerPrice,
    triggerCondition,
    hasManualTriggerConditionOverride,
    selectedAccountIsDemo,

    symbolHistory,
    suggestedSymbol,
    priceTrend,

    selectedExchangeId,
    selectedAccountName,
    slotLimitInfo,
    remainingQuota,
    smartMaxPosition,
    smartMaxPositionDisplay,
    showMaxBtn,

    positionCache,
    maxPosition,
    maxPositionDisplay,
    positionEntryPrice,
    positionLongEntry,
    positionShortEntry,
    positionLongAmt,
    positionShortAmt,
    positionLongAmtDisplay,
    positionShortAmtDisplay,
    isFetchingPos,
    currentPriceRef,
    currentStepSize,
    currentMinNotional,

    resetPositionData,
    currentMinSize,
    currentTickSize,
    resetMarketSnapshot,
    loadPositionCache,
    fetchPosition,

    pollPrice,
    startPricePolling,
    stopPricePolling,
    fetchPositionOnce,
    fetchMarketRulesOnce,
    triggerPositionAndPrice,
    refreshPosition,
    handleTabComplete,
    tradePairCompleteForSubmit,
    tradePairSubmitBlockedReason,
    ensureTradePairReadyForSubmit,
    toggleQuote,
    handleAmountTab,
    fillMax,
    toggleTriggerCondition,

    applyCommonPreset,
    buildBasePayload,
    normalizeBaseSymbol,
    hyperliquidTradePair,
    isPredictionMarketType,
  }
}
