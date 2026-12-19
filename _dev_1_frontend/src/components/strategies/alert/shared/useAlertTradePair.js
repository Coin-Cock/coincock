import { computed } from 'vue'
import { getNextQuoteCurrencyForExchange } from '@/composables/market/exchangeQuoteRules'
import { createHyperliquidTradePairSelection } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { resolveBinanceUsdcAutoQuoteCurrency } from '@/components/user/settings/BinanceUsdcPairsSettingsView.vue'
import { getSuggestedSymbolByPrefix } from '@/utils/symbolHistory'
import {
  ALERT_MARKET_TYPE_FUTURES_ONLY_MODES,
  ALERT_MARKET_TYPE_HIDDEN_MODES,
} from '@/components/strategies/alert/alertOptions'

export function useAlertTradePair(dependencies) {
  const selectedAccountIsDemo = computed(() => {
    const accountText = String(dependencies.props.selectedAccount || '')
      .trim()
      .toLowerCase()
    return accountText.includes('demo') || accountText.includes('testnet')
  })

  const singleTradePairSelection = createHyperliquidTradePairSelection({
    symbolRef: dependencies.symbol,
    quoteCurrencyRef: dependencies.quoteCurrency,
    exchangeIdRef: dependencies.selectedExchangeId,
    selectedAccountIdRef: computed(() => dependencies.props.selectedAccount || ''),
    selectedAccountIsDemoRef: selectedAccountIsDemo,
    marketTypeRef: computed(() =>
      ALERT_MARKET_TYPE_HIDDEN_MODES.has(dependencies.alertMode.value)
        ? ''
        : ALERT_MARKET_TYPE_FUTURES_ONLY_MODES.has(dependencies.alertMode.value)
          ? 'FUTURES'
          : String(dependencies.marketType.value || 'FUTURES')
              .trim()
              .toUpperCase(),
    ),
  })

  const alertIsSinglePairMode = computed(() =>
    [
      'SINGLE',
      'AVERAGE',
      'FUNDING',
      'RSI',
      'VOLUME',
      'VOLUME_VOLATILITY_SINGLE',
      'VOLATILITY_SINGLE',
    ].includes(dependencies.alertMode.value),
  )
  const resolveAlertAutoSwitchBinanceUsdcQuote = ({
    marketTypeValue = dependencies.alertEffectiveMarketType.value,
    symbolValue = dependencies.symbol.value,
    quoteValue = dependencies.quoteCurrency.value,
  } = {}) =>
    resolveBinanceUsdcAutoQuoteCurrency({
      enabled: dependencies.autoSwitchBinanceUsdc.value,
      accountId: dependencies.props.selectedAccount,
      marketType: marketTypeValue,
      symbol: symbolValue,
      currentQuote: quoteValue,
      isPair: dependencies.isBinanceUsdcPair,
    })

  const applyAlertAutoSwitchBinanceUsdcQuote = (options = {}) => {
    const nextQuote = resolveAlertAutoSwitchBinanceUsdcQuote(options)
    if (!nextQuote || nextQuote === dependencies.quoteCurrency.value) return false
    dependencies.quoteCurrency.value = nextQuote
    return true
  }
  return {
    selectedAccountIsDemo,
    singleTradePairSelection,
    alertIsSinglePairMode,
    resolveAlertAutoSwitchBinanceUsdcQuote,
    applyAlertAutoSwitchBinanceUsdcQuote,
  }
}

export function useAlertSymbolCompletion(dependencies) {
  const alertGetSuggestion = (val) => {
    if (!val || !dependencies.props.symbolHistory) return ''
    const upper = val.toUpperCase()
    return getSuggestedSymbolByPrefix(dependencies.props.symbolHistory, upper)
  }
  const suggestedSingle = computed(() => alertGetSuggestion(dependencies.symbol.value))

  const alertTriggerFromTabCompletion = () => {
    dependencies.skipNextStableTrigger = true
    dependencies.alertManualRefresh()
  }

  const handleTabComplete = (field) => {
    if (field === 'SINGLE' && suggestedSingle.value) {
      dependencies.symbol.value = suggestedSingle.value
      alertTriggerFromTabCompletion()
    }
  }
  return { alertGetSuggestion, suggestedSingle, alertTriggerFromTabCompletion, handleTabComplete }
}

export function useAlertQuoteToggle(dependencies) {
  const alertHandleToggleQuote = () => {
    if (dependencies.isLocked('symbol')) return
    if (!dependencies.convenientQuoteUnitEnabled.value) return
    dependencies.quoteCurrency.value = getNextQuoteCurrencyForExchange(
      dependencies.selectedExchangeId.value,
      dependencies.quoteCurrency.value,
      dependencies.selectedAccountIsDemo.value,
      dependencies.marketType.value,
    )
  }
  return { alertHandleToggleQuote }
}
