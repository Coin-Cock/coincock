import { computed, inject, provide, ref, watch } from 'vue'
import {
  HYPERLIQUID_MAINNET_DEX,
  buildHyperliquidTradePairSelectionKey,
  normalizeHyperliquidHip3Network,
  resolveHyperliquidTradePairOptions,
  resolveHyperliquidAccountNetwork,
} from '@/composables/tools/useHyperliquidHip3Catalog'

export const HYPERLIQUID_TRADE_PAIR_SELECTION_KEY = Symbol('hyperliquid-trade-pair-selection')

function normalizeBaseSymbol(raw) {
  const text = String(raw || '').trim().toUpperCase()
  if (!text) return ''
  if (text.includes(':')) return normalizeBaseSymbol(text.split(':', 2)[1])
  if (text.includes('/')) return normalizeBaseSymbol(text.split('/', 2)[0])
  if (text.includes('_')) return normalizeBaseSymbol(text.split('_', 2)[0])
  return text
}

function normalizeQuoteSymbol(raw) {
  return String(raw || '').trim().toUpperCase()
}

function normalizeDexType(raw, fallback = '') {
  const text = String(raw || '').trim().toLowerCase()
  return text || String(fallback || '').trim().toLowerCase()
}

function normalizeMarketType(raw) {
  const text = String(raw || '').trim().toUpperCase()
  if (text === 'SPOT' || text === 'CASH') return 'SPOT'
  if (['FUTURES', 'FUTURE', 'SWAP', 'PERP', 'PERPETUAL', 'CONTRACT'].includes(text)) {
    return 'FUTURES'
  }
  return ''
}

function normalizeSelectionOption(raw = null) {
  if (!raw || typeof raw !== 'object') return null
  const baseSymbol = normalizeBaseSymbol(raw.base_symbol || raw.coin)
  const quoteSymbol = normalizeQuoteSymbol(raw.quote_symbol)
  const dex = normalizeDexType(raw.dex)
  const network = normalizeHyperliquidHip3Network(
    raw.network,
    resolveHyperliquidAccountNetwork(false),
  )
  const selectionKey =
    String(raw.selection_key || '').trim() ||
    buildHyperliquidTradePairSelectionKey(baseSymbol, quoteSymbol, dex, network)
  if (!baseSymbol || !quoteSymbol || !dex || !network || !selectionKey) return null
  return {
    ...raw,
    network,
    base_symbol: baseSymbol,
    coin: baseSymbol,
    quote_symbol: quoteSymbol,
    dex,
    selection_key: selectionKey,
  }
}

export function createHyperliquidTradePairSelection({
  symbolRef,
  quoteCurrencyRef,
  exchangeIdRef,
  selectedAccountIdRef,
  selectedAccountIsDemoRef,
  marketTypeRef,
}) {
  const confirmedOption = ref(null)
  const suspendInvalidation = ref(false)

  const isHyperliquidExchange = computed(
    () => String(exchangeIdRef?.value || '').trim().toLowerCase() === 'hyperliquid',
  )
  const normalizedSymbol = computed(() => normalizeBaseSymbol(symbolRef?.value))
  const normalizedQuote = computed(() => normalizeQuoteSymbol(quoteCurrencyRef?.value))
  const normalizedMarketType = computed(() => normalizeMarketType(marketTypeRef?.value))
  const selectedNetwork = computed(() =>
    resolveHyperliquidAccountNetwork(selectedAccountIsDemoRef?.value),
  )
  const requiresConfirmation = computed(
    () =>
      isHyperliquidExchange.value &&
      normalizedMarketType.value !== '' &&
      normalizedMarketType.value !== 'SPOT',
  )

  const options = computed(() =>
    requiresConfirmation.value
      ? resolveHyperliquidTradePairOptions({
          symbol: normalizedSymbol.value,
          exchangeId: exchangeIdRef?.value,
          selectedAccountId: selectedAccountIdRef?.value,
          selectedAccountIsDemo: selectedAccountIsDemoRef?.value,
        })
      : [],
  )

  const isConfirmed = computed(() => {
    if (!requiresConfirmation.value) return false
    const option = normalizeSelectionOption(confirmedOption.value)
    if (!option) return false
    return (
      option.selection_key ===
      buildHyperliquidTradePairSelectionKey(
        normalizedSymbol.value,
        normalizedQuote.value,
        option.dex,
        option.network,
      )
    )
  })

  const selectedDexType = computed(() => {
    if (!requiresConfirmation.value || !isConfirmed.value) return ''
    return normalizeDexType(confirmedOption.value?.dex, HYPERLIQUID_MAINNET_DEX)
  })

  const submitBlocked = computed(() => requiresConfirmation.value && !isConfirmed.value)

  const clearConfirmation = () => {
    confirmedOption.value = null
  }

  const confirmOption = (rawOption) => {
    const option = normalizeSelectionOption(rawOption)
    if (!option) {
      clearConfirmation()
      return
    }
    suspendInvalidation.value = true
    confirmedOption.value = option
    if (symbolRef) symbolRef.value = option.base_symbol
    if (quoteCurrencyRef) quoteCurrencyRef.value = option.quote_symbol
    Promise.resolve().then(() => {
      suspendInvalidation.value = false
    })
  }

  watch(
    [
      normalizedSymbol,
      normalizedQuote,
      isHyperliquidExchange,
      selectedAccountIdRef,
      selectedAccountIsDemoRef,
      normalizedMarketType,
    ],
    () => {
      if (suspendInvalidation.value) return
      if (!requiresConfirmation.value) {
        clearConfirmation()
        return
      }
      const option = normalizeSelectionOption(confirmedOption.value)
      if (!option) return
      const currentKey = buildHyperliquidTradePairSelectionKey(
        normalizedSymbol.value,
        normalizedQuote.value,
        option.dex,
        selectedNetwork.value,
      )
      if (!currentKey || option.selection_key !== currentKey) {
        clearConfirmation()
      }
    },
    { immediate: true },
  )

  watch(
    options,
    (nextOptions) => {
      const option = normalizeSelectionOption(confirmedOption.value)
      if (!option) return
      const stillExists = (nextOptions || []).some((item) => item.selection_key === option.selection_key)
      if (!stillExists) clearConfirmation()
    },
    { immediate: true },
  )

  return {
    options,
    confirmedOption,
    isConfirmed,
    requiresConfirmation,
    submitBlocked,
    selectedDexType,
    clearConfirmation,
    confirmOption,
  }
}

export function provideHyperliquidTradePairSelection(state) {
  provide(HYPERLIQUID_TRADE_PAIR_SELECTION_KEY, state)
  return state
}

export function useInjectedHyperliquidTradePairSelection() {
  return inject(HYPERLIQUID_TRADE_PAIR_SELECTION_KEY, null)
}

export function useHyperliquidTradePairSubmitBlocked() {
  const state = useInjectedHyperliquidTradePairSelection()
  return computed(() => Boolean(state?.submitBlocked?.value))
}
