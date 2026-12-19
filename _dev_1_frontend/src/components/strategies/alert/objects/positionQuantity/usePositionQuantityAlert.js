import { computed, markRaw, nextTick, onUnmounted, reactive, ref, watch } from 'vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { createTradePairConfigBindings } from '@/composables/user/tradePairConfigBindings'
import { useBaseData } from '@/composables/app/useBaseData'
import { useBinanceUsdcPairsState, resolveBinanceUsdcAutoQuoteCurrency } from '@/components/user/settings/BinanceUsdcPairsSettingsView.vue'
import { createHyperliquidTradePairSelection } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { getDefaultQuoteCurrencyForExchange, getNextQuoteCurrencyForExchange } from '@/composables/market/exchangeQuoteRules'
import { getSuggestedSymbolByPrefix } from '@/utils/symbolHistory'
import { isPredictionMarketAccountId, isPredictionMarketCapableAccountId } from '@/composables/predictionMarkets/predictionMarketAccount'
import { buildPmIdentifierSubmitFields, usePredictionMarketIdentifierState, resolvePmProviderAccountMismatchReason,
  applyPmIdentifierPreset } from '@/components/strategies/predictionMarket/pmShared'
import { FRONTEND_POLLING_KEYS, getFrontendPollingIntervalMs } from '@/composables/app/useFrontendPollingSettings'
import { POSITION_QUANTITY_MODE, quantityText, quantityNumber, quantityAccountText } from './positionQuantityDisplay'
import { ALERT_QUANTITY_CONDITIONS } from '../../shared/alertConditions'
import { createPositionQuantityJumpMemorySource, pendingPositionQuantityScopeJump } from './usePositionQuantityScopeJump'

export const sanitizeQuantityThreshold = (value) => {
  const parts = String(value).replace(/[^0-9.]/g, '').split('.')
  return parts.length > 1 ? `${parts.shift()}.${parts.join('')}` : parts[0]
}

export function usePositionQuantityAlert(props, emit, f) {
  const { autoSwitchBinanceUsdc, convenientQuoteUnitEnabled } = useBaseData()
  const { binanceUsdcPairs, isBinanceUsdcPair } = useBinanceUsdcPairsState()
  const marketType = ref('FUTURES'), positionSide = ref('LONG'), spotQuantityScope = ref('TRADABLE')
  const symbol = ref(''), quoteCurrency = ref('USDT'), triggerPrice = ref(''), triggerCondition = ref('>')
  const queryDelayMs = ref('3000'), current = ref(null), loading = ref(false), queryError = ref('')
  const selectedAccount = computed(() => props.selectedAccount || '')
  const exchange = computed(() => selectedAccount.value.split('/')[0])
  const account = computed(() => selectedAccount.value.slice(exchange.value.length + 1))
  const isDemo = computed(() => f.selectedAccountIsDemo)
  quoteCurrency.value = getDefaultQuoteCurrencyForExchange(exchange.value, isDemo.value)
  const selection = createHyperliquidTradePairSelection({ symbolRef: symbol, quoteCurrencyRef: quoteCurrency,
    exchangeIdRef: exchange, selectedAccountIdRef: selectedAccount, selectedAccountIsDemoRef: isDemo, marketTypeRef: marketType })
  const presetPair = ref(null)
  watch([selection.options, presetPair], () => {
    const preset = presetPair.value
    if (!preset) return
    if (selectedAccount.value !== preset.account || symbol.value !== preset.symbol || quoteCurrency.value !== preset.quote) {
      presetPair.value = null
      return
    }
    const option = selection.options.value.find(item => item.base_symbol === preset.symbol &&
      item.quote_symbol === preset.quote && item.dex === preset.dex)
    if (option) { selection.confirmOption(option); presetPair.value = null }
  })
  const pmForm = reactive({ eventIdentifier: '', identifierMode: 'URL', outcomeSide: '' })
  const pm = usePredictionMarketIdentifierState()
  const suggestedSymbol = computed(() => getSuggestedSymbolByPrefix(props.symbolHistory || [], symbol.value))
  const scopeJumpRequested = props.mode === 'STANDALONE' && pendingPositionQuantityScopeJump.value
  usePageConfigMemory('strategy:alert:position-quantity', {
    marketType: { source: createPositionQuantityJumpMemorySource(marketType, scopeJumpRequested), allowed: () => f.predictionMarketEnabled ? ['FUTURES', 'SPOT', 'PM'] : ['FUTURES', 'SPOT'] },
    ...createTradePairConfigBindings(symbol, quoteCurrency, { available: () => marketType.value !== 'PM' }),
    'alert.quantity.direction': { source: positionSide, allowed: ['LONG', 'SHORT'] },
    'alert.quantity.scope': { source: createPositionQuantityJumpMemorySource(spotQuantityScope, scopeJumpRequested), allowed: ['TRADABLE', 'ALL'] },
    'alert.quantity.threshold': triggerPrice, 'alert.quantity.condition': { source: triggerCondition, allowed: ALERT_QUANTITY_CONDITIONS },
    'alert.quantity.delay': queryDelayMs,
  }, { enabled: () => !props.presetData && props.mode !== 'EMBEDDED' })
  const targetBlockedReason = computed(() => {
    if (!selectedAccount.value) return quantityText('invalid_target')
    if (marketType.value === 'PM') {
      if (!isPredictionMarketCapableAccountId(selectedAccount.value)) return quantityText('invalid_target')
      const mismatch = resolvePmProviderAccountMismatchReason({ form: pmForm,
        selectedOption: pm.selectedOption.value, selectedAccount: selectedAccount.value })
      if (mismatch) return mismatch
      if (!pm.executionTokenId.value) return tGlobal('ui.app.text.prediction_markets_choose_specific_market_first')
    } else {
      if (isPredictionMarketAccountId(selectedAccount.value) || !/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(symbol.value)) return quantityText('invalid_target')
      if (marketType.value === 'FUTURES' && (!quoteCurrency.value || selection.submitBlocked.value)) return quantityText('invalid_target')
    }
    return ''
  })
  const blockedReason = computed(() => {
    if (f.alertTriggerCountReason) return f.alertTriggerCountReason
    if (targetBlockedReason.value) return targetBlockedReason.value
    if (!/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(triggerPrice.value) || !Number.isFinite(Number(triggerPrice.value))) return quantityText('invalid_threshold')
    if (Number(queryDelayMs.value) < 1 || !Number.isSafeInteger(Number(queryDelayMs.value)) ||
        f.triggerFreq === '' || !Number.isFinite(Number(f.triggerFreq)) || Number(f.triggerFreq) < 0) return quantityText('invalid_delay')
    if (f.expiry === 'CUSTOM' && (!Number.isFinite(Date.parse(f.expiryTimeISO)) || Date.parse(f.expiryTimeISO) <= Date.now())) return quantityText('invalid_expiry')
    return ''
  })
  const targetPayload = () => ({
    exchange: exchange.value, account: account.value, marketType: marketType.value,
    symbol: symbol.value.toUpperCase(), quoteCurrency: marketType.value === 'FUTURES' ? quoteCurrency.value : '',
    positionSide: positionSide.value, spotQuantityScope: spotQuantityScope.value,
    selectedTokenId: marketType.value === 'PM' ? pm.executionTokenId.value : '',
    hyperliquid_dex_type: marketType.value === 'FUTURES' ? selection.selectedDexType.value : '',
  })
  let timer, requestVersion = 0, controller, disposed = false
  const clearTimer = () => clearTimeout(timer)
  const refresh = async () => {
    clearTimer()
    const version = ++requestVersion
    controller?.abort()
    if (targetBlockedReason.value || disposed) return
    controller = new AbortController()
    loading.value = true
    queryError.value = ''
    try {
      const response = await api.post('/alerts/position-quantity/preview', targetPayload(), { signal: controller.signal })
      if (version === requestVersion) current.value = response.data.quantity
    } catch (error) {
      if (version === requestVersion) {
        current.value = null
        queryError.value = error.response?.data?.detail || quantityText('query_failed')
      }
    } finally {
      if (version === requestVersion && !disposed) {
        loading.value = false
        timer = setTimeout(refresh, getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.LIVE_PRICE))
      }
    }
  }
  watch([selectedAccount, marketType, positionSide, spotQuantityScope, symbol, quoteCurrency,
    pm.executionTokenId, selection.selectedDexType], () => {
    clearTimer()
    requestVersion++
    controller?.abort()
    current.value = null
    loading.value = false
    queryError.value = ''
    if (!targetBlockedReason.value) timer = setTimeout(refresh, 2000)
  }, { immediate: true })
  watch(selectedAccount, () => {
    quoteCurrency.value = getDefaultQuoteCurrencyForExchange(exchange.value, isDemo.value)
    pm.handleIdentifierCleared(pmForm)
    pm.pickerResetKey.value++
  })
  watch([selectedAccount, symbol, marketType, autoSwitchBinanceUsdc, convenientQuoteUnitEnabled, binanceUsdcPairs], () => {
    if (!convenientQuoteUnitEnabled.value) return
    const next = resolveBinanceUsdcAutoQuoteCurrency({ enabled: autoSwitchBinanceUsdc.value,
      accountId: selectedAccount.value, marketType: marketType.value, symbol: symbol.value,
      currentQuote: quoteCurrency.value, isPair: isBinanceUsdcPair })
    if (next) quoteCurrency.value = next
  })
  watch(() => props.presetData || props.presetParams, raw => {
    const data = { ...raw, ...raw?.params, ...raw?.args }
    if (data.alertMode !== POSITION_QUANTITY_MODE) return
    marketType.value = data.marketType
    positionSide.value = data.positionSide
    spotQuantityScope.value = data.spotQuantityScope
    symbol.value = data.symbol || ''
    quoteCurrency.value = data.quoteCurrency || ''
    triggerPrice.value = String(data.triggerPrice ?? '')
    triggerCondition.value = data.triggerCondition
    queryDelayMs.value = String(data.queryDelayMs)
    if (exchange.value === 'hyperliquid' && data.marketType === 'FUTURES') {
      presetPair.value = { account: selectedAccount.value, symbol: data.symbol, quote: data.quoteCurrency, dex: data.hyperliquid_dex_type }
    }
    applyPmIdentifierPreset({ presetParams: data, formRef: { value: pmForm }, selectedOptionRef: pm.selectedOption,
      parsedTitleRef: pm.parsedTitle, parsedOptionsRef: pm.parsedOptions })
    pm.pickerResetKey.value++
  }, { immediate: true })
  onUnmounted(() => { disposed = true; requestVersion++; clearTimer(); controller?.abort() })
  const submit = () => {
    if (blockedReason.value || props.isSubmitting) return
    emit('submitTask', { strategy_name: 'alert', ...targetPayload(), alertMode: POSITION_QUANTITY_MODE,
      quote_currency: marketType.value === 'FUTURES' ? quoteCurrency.value : '',
      ...(marketType.value === 'PM' ? buildPmIdentifierSubmitFields({ form: pmForm,
        selectedOption: pm.selectedOption.value, tokenId: pm.executionTokenId.value, selectedAccount: selectedAccount.value }) : {}),
      triggerPrice: triggerPrice.value, triggerCondition: triggerCondition.value, queryDelayMs: Number(queryDelayMs.value),
      triggerFreq: Number(f.triggerFreq), isOnce: f.alertEffectiveIsOnce, expiry: f.expiry,
      expiryTimeISO: f.expiry === 'CUSTOM' ? f.expiryTimeISO : undefined,
      enableAudio: f.enableAudio, enableNotify: f.enableNotify, audioFile: f.selectedAudio,
      feedMode: 'SAVER', feed_mode: 'SAVER', marketFeedMode: 'SAVER', market_feed_mode: 'SAVER',
    })
  }
  return { marketType, positionSide, spotQuantityScope, symbol, quoteCurrency, triggerPrice, triggerCondition,
    queryDelayMs, loading, queryError, selection: markRaw(selection), suggestedSymbol, pmForm, pm,
    currentText: computed(() => loading.value && current.value == null ? '...' : quantityNumber(current.value)),
    accountText: computed(() => quantityAccountText(exchange.value, marketType.value, spotQuantityScope.value)),
    blockedReason, refresh, submit,
    selectPmTarget: async (option) => { pm.handleIdentifierSelected(option, pmForm); await nextTick(); await refresh() },
    complete: async () => { if (suggestedSymbol.value) symbol.value = suggestedSymbol.value; await nextTick(); await refresh() },
    toggleQuote: () => { if (convenientQuoteUnitEnabled.value) quoteCurrency.value = getNextQuoteCurrencyForExchange(exchange.value, quoteCurrency.value, isDemo.value, marketType.value) },
  }
}
