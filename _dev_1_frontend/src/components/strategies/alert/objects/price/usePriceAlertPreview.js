import { tGlobal } from '@/i18n'
import api from '@/services/api/client'

export function usePriceAlertPreview(dependencies) {
  const alertCalculatePreview = async () => {
    const mode = dependencies.alertMode.value
    const symbolsToFetch = dependencies.alertCollectSymbolsForMode(mode)
    const needsPricePreview = [
      'SINGLE',
      'AVERAGE',
      'VOLATILITY_SINGLE',
      'VOLATILITY_FORMULA',
    ].includes(mode)

    if (mode === 'TIMER') {
      dependencies.alertStopLoadingAnim()
      dependencies.alertSetPreviewValue(
        tGlobal('strategy.strategy_alert.text.start_timing_running'),
      )
      return
    }

    if (needsPricePreview && symbolsToFetch.size === 0) {
      dependencies.alertStopLoadingAnim()
      dependencies.alertResetPreviewValue()
      return
    }

    const priceMap = {}
    const exchange = dependencies.selectedExchangeId.value || 'binance'
    const account = String(dependencies.props.selectedAccount || '').split('/')[1] || ''
    const previewQuoteCurrency =
      mode === 'VOLATILITY_FORMULA'
        ? dependencies.alertVolatilityFormulaQuoteCurrency.value
        : dependencies.quoteCurrency.value

    if (needsPricePreview) {
      if (!dependencies.alertPreviewHasValue.value) {
        dependencies.calculatedPrice.value = null
      }
      const promises = Array.from(symbolsToFetch).map(async (sym) => {
        try {
          const hyperliquidDexType =
            exchange === 'hyperliquid'
              ? dependencies.alertHyperliquidDexMap.value[sym] || undefined
              : undefined
          const res = await api.get('/price', {
            params: {
              exchange,
              account,
              symbol: sym,
              quote_currency: previewQuoteCurrency,
              market_type: dependencies.alertEffectiveMarketType.value,
              price_type: dependencies.alertPriceType.value,
              scene: 'ALERT_PRICE_PREVIEW',
              hyperliquid_dex_type: hyperliquidDexType,
            },
            timeout: 1000,
          })
          if (res.data && res.data.price > 0) priceMap[sym] = res.data.price
        } catch (e) {
          console.error(tGlobal('strategy.strategy_alert.error.price_retrieval_failed'), e)
        }
      })

      await Promise.all(promises)
    }

    try {
      let result = null

      //  FUNDING 模式：调用 /funding API

      //  RSI 模式：调用 /rsi API

      if (['SINGLE', 'AVERAGE', 'VOLATILITY_SINGLE'].includes(dependencies.alertMode.value)) {
        if (priceMap[dependencies.symbol.value.toUpperCase()])
          result = priceMap[dependencies.symbol.value.toUpperCase()]
      } else {
        let evalStr = dependencies.volatilityFormulaInput.value.replace(/\^/g, '**')
        let missing = false
        for (const sym of symbolsToFetch) {
          const p = priceMap[sym]
          if (!p) {
            missing = true
            break
          }
          evalStr = evalStr.split(`[${sym}]`).join(p)
        }
        if (!missing) {
          if (/[^0-9.+\-*/()\\s]/.test(evalStr)) {
            result = 'Expr Err'
          } else {
            result = new Function(`return ${evalStr}`)()
          }
        }
      }
      dependencies.alertStopLoadingAnim()
      if (result !== null && result !== undefined && !isNaN(result)) {
        dependencies.alertSetPreviewValue(parseFloat(Number(result).toPrecision(6)))
      } else if (!dependencies.alertPreviewHasValue.value) {
        dependencies.alertResetPreviewValue()
      }
    } catch (e) {
      dependencies.alertStopLoadingAnim()
      dependencies.alertSetPreviewValue('Calc Err')
      console.error(tGlobal('strategy.strategy_alert.error.calculation_error'), e)
    }
  }
  return { alertCalculatePreview }
}
