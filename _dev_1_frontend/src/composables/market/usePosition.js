import { tGlobal } from '@/i18n'
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { getPositionCacheEntry } from '@/composables/market/positionCacheKeys'
import { useMarketRules } from '@/composables/market/useMarketRules'
import { usePositionRuntimeStore } from '@/composables/market/usePositionRuntimeStore'

const positionCache = ref({})

export function usePosition({ marginMode = ref('isolated') } = {}) {
  let activeFetchRequestId = 0
  let currentAmountRef = null

  const maxPosition = ref(0)
  const positionEntryPrice = ref(0)
  const positionLongEntry = ref(0)
  const positionShortEntry = ref(0)
  const positionLongAmt = ref(0)
  const positionShortAmt = ref(0)
  const isFetchingPos = ref(false)
  const currentPriceRef = ref(0)

  const currentSelectedAccount = ref('')
  const currentSymbol = ref('')
  const currentQuoteCurrency = ref('')
  const currentMarketType = ref('FUTURES')
  const currentHyperliquidDexType = ref('')
  const currentFuturesSide = ref('')

  const {
    runtimeRevision,
    retainRuntimePolling,
    releaseRuntimePolling,
    buildBucketCacheFromRuntime,
    requestSinglePositionRefresh,
  } = usePositionRuntimeStore()
  const {
    currentStepSize,
    currentMinNotional,
    currentMinSize,
    currentTickSize,
    currentContractSize,
    resetMarketRules,
    applyMarketRulesFromCache,
    fetchMarketRules,
  } = useMarketRules()

  const normalizeMarketType = (marketType) => String(marketType || '').trim().toUpperCase()

  const resetMarketSnapshot = () => {
    currentPriceRef.value = 0
    resetMarketRules()
  }

  const clearPositionSnapshot = () => {
    maxPosition.value = 0
    positionEntryPrice.value = 0
    positionLongEntry.value = 0
    positionShortEntry.value = 0
    positionLongAmt.value = 0
    positionShortAmt.value = 0
  }

  const invalidateMarketSnapshot = () => {
    activeFetchRequestId += 1
    isFetchingPos.value = false
    resetMarketSnapshot()
  }

  const resetPositionData = () => {
    clearPositionSnapshot()
    resetMarketSnapshot()
  }

  const syncBucketCacheFromRuntime = () => {
    if (!currentSelectedAccount.value) {
      positionCache.value = {}
      return
    }
    positionCache.value = buildBucketCacheFromRuntime(
      currentSelectedAccount.value,
      currentMarketType.value,
    )
  }

  const getCurrentCachedEntry = () => {
    if (!currentSelectedAccount.value || !currentSymbol.value) return null
    const exchangeId = String(currentSelectedAccount.value || '').split('/')[0] || ''
    const cached = getPositionCacheEntry(
      positionCache.value,
      exchangeId,
      currentMarketType.value,
      currentSymbol.value,
      currentQuoteCurrency.value,
      currentHyperliquidDexType.value,
    )
    return ['okx', 'gateio'].includes(exchangeId) && currentMarketType.value === 'FUTURES'
      ? cached?.margin_modes?.[marginMode.value] || null
      : cached
  }

  const applyPositionSnapshotFromCache = () => {
    const cached = getCurrentCachedEntry()
    if (!cached) {
      clearPositionSnapshot()
      return
    }

    positionLongAmt.value = Number(cached.long || 0)
    positionShortAmt.value = Number(cached.short || 0)
    positionLongEntry.value = Number(cached.long_entry || 0)
    positionShortEntry.value = Number(cached.short_entry || 0)
    maxPosition.value = positionLongAmt.value + positionShortAmt.value

    if (currentMarketType.value === 'FUTURES') {
      positionEntryPrice.value =
        currentFuturesSide.value === 'BUY'
          ? positionLongEntry.value
          : positionShortEntry.value
    } else {
      positionEntryPrice.value = positionLongEntry.value
    }
  }

  const setPositionContext = (
    symbol,
    selectedAccount,
    quoteCurrency,
    futuresSide,
    amountRef,
    marketType = 'FUTURES',
    hyperliquidDexType = '',
  ) => {
    currentSelectedAccount.value = String(selectedAccount || '').trim()
    currentSymbol.value = String(symbol || '').trim().toUpperCase()
    currentQuoteCurrency.value = String(quoteCurrency || '').trim().toUpperCase()
    currentFuturesSide.value = String(futuresSide || '').trim().toUpperCase()
    currentMarketType.value = normalizeMarketType(marketType)
    currentHyperliquidDexType.value = String(hyperliquidDexType || '').trim().toLowerCase()
    currentAmountRef = amountRef || null
  }

  const loadPositionCache = async (selectedAccount, marketType = 'FUTURES') => {
    currentSelectedAccount.value = String(selectedAccount || '').trim()
    currentMarketType.value = normalizeMarketType(marketType)
    syncBucketCacheFromRuntime()
    applyPositionSnapshotFromCache()
  }

  const refreshMarketRulesOnly = async (
    symbol,
    selectedAccount,
    quoteCurrency,
    futuresSide,
    amountRef,
    marketType = 'FUTURES',
    hyperliquidDexType = '',
    { force = true, scene = '' } = {},
  ) => {
    setPositionContext(
      symbol,
      selectedAccount,
      quoteCurrency,
      futuresSide,
      amountRef,
      marketType,
      hyperliquidDexType,
    )
    if (!currentSymbol.value || !currentSelectedAccount.value) {
      resetMarketRules()
      return null
    }
    return fetchMarketRules(
      currentSymbol.value,
      currentSelectedAccount.value,
      currentQuoteCurrency.value,
      currentMarketType.value,
      currentHyperliquidDexType.value,
      { force, scene },
    )
  }

  const refreshPositionOnly = async (
    symbol,
    selectedAccount,
    quoteCurrency,
    futuresSide,
    amountRef,
    marketType = 'FUTURES',
    hyperliquidDexType = '',
    scene = '',
  ) => {
    const requestId = ++activeFetchRequestId
    setPositionContext(
      symbol,
      selectedAccount,
      quoteCurrency,
      futuresSide,
      amountRef,
      marketType,
      hyperliquidDexType,
    )

    if (!currentSymbol.value || !currentSelectedAccount.value) {
      resetPositionData(currentAmountRef)
      if (requestId === activeFetchRequestId) isFetchingPos.value = false
      return null
    }

    syncBucketCacheFromRuntime()
    applyPositionSnapshotFromCache()

    isFetchingPos.value = true
    try {
      const refreshResult = await requestSinglePositionRefresh(
        currentSelectedAccount.value,
        currentSymbol.value,
        currentQuoteCurrency.value,
        currentMarketType.value,
        currentHyperliquidDexType.value,
        currentFuturesSide.value,
        scene,
        currentMarketType.value === 'FUTURES' && ['okx', 'gateio'].includes(currentSelectedAccount.value.split('/')[0]) ? marginMode.value : '',
      )
      if (requestId !== activeFetchRequestId) return refreshResult

      if (refreshResult?.status === 'error') {
        throw new Error(refreshResult.message || 'Failed to refresh positions')
      }

      syncBucketCacheFromRuntime()
      applyPositionSnapshotFromCache()
      return refreshResult
    } catch (e) {
      if (requestId !== activeFetchRequestId) return null
      console.error(tGlobal('ui.use_position.error.failed_query_position'), e)
      if (!getCurrentCachedEntry()) clearPositionSnapshot()
      return null
    } finally {
      if (requestId === activeFetchRequestId) {
        isFetchingPos.value = false
      }
    }
  }

  const fetchPosition = async (
    symbol,
    selectedAccount,
    quoteCurrency,
    futuresSide,
    amountRef,
    marketType = 'FUTURES',
    hyperliquidDexType = '',
    options = {},
  ) => {
    const {
      refreshRemote = true,
      loadMarketRules: shouldLoadMarketRules = true,
      forceMarketRules = false,
    } = options || {}

    const requestId = ++activeFetchRequestId
    setPositionContext(
      symbol,
      selectedAccount,
      quoteCurrency,
      futuresSide,
      amountRef,
      marketType,
      hyperliquidDexType,
    )

    if (!currentSymbol.value || !currentSelectedAccount.value) {
      resetPositionData(currentAmountRef)
      if (requestId === activeFetchRequestId) isFetchingPos.value = false
      return
    }

    syncBucketCacheFromRuntime()
    applyPositionSnapshotFromCache()

    try {
      if (shouldLoadMarketRules) {
        applyMarketRulesFromCache(
          currentSelectedAccount.value,
          currentMarketType.value,
          currentSymbol.value,
          currentQuoteCurrency.value,
          currentHyperliquidDexType.value,
        )
        await fetchMarketRules(
            currentSymbol.value,
            currentSelectedAccount.value,
            currentQuoteCurrency.value,
            currentMarketType.value,
            currentHyperliquidDexType.value,
            { force: forceMarketRules },
        )
      }
    } catch (e) {
      console.error(tGlobal('ui.use_position.error.failed_query_position'), e)
      if (!getCurrentCachedEntry()) resetMarketRules()
    }

    if (!refreshRemote) {
      if (requestId === activeFetchRequestId) isFetchingPos.value = false
      return
    }

    await refreshPositionOnly(
      currentSymbol.value,
      currentSelectedAccount.value,
      currentQuoteCurrency.value,
      currentFuturesSide.value,
      currentAmountRef,
      currentMarketType.value,
      currentHyperliquidDexType.value,
      '',
    )
  }

  watch(runtimeRevision, () => {
    syncBucketCacheFromRuntime()
    applyPositionSnapshotFromCache()
  })
  watch(marginMode, applyPositionSnapshotFromCache)

  onMounted(() => {
    retainRuntimePolling()
  })

  onUnmounted(() => {
    releaseRuntimePolling()
  })

  return {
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
    currentContractSize,
    resetMarketSnapshot,
    currentMinSize,
    currentTickSize,
    invalidateMarketSnapshot,
    resetPositionData,
    loadPositionCache,
    refreshPositionOnly,
    refreshMarketRulesOnly,
    fetchPosition,
  }
}
