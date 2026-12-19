import api from '@/services/api/client'
import { tGlobal } from '@/i18n'

export async function previewRsiAlert(dependencies) {
  const exchange = dependencies.props.selectedAccount
    ? dependencies.props.selectedAccount.split('/')[0]
    : 'binance'
  const account = dependencies.props.selectedAccount
    ? dependencies.props.selectedAccount.split('/')[1]
    : ''
  try {
    const res = await api.get('/rsi', {
      params: {
        exchange,
        account,
        symbol: dependencies.symbol.value.toUpperCase(),
        quote_currency: dependencies.quoteCurrency.value,
        timeframe: dependencies.rsiTimeframe.value,
        market_type: dependencies.alertEffectiveMarketType.value,
        hyperliquid_dex_type:
          dependencies.singleTradePairSelection.selectedDexType.value || undefined,
      },
      timeout: 5000,
    })
    if (res.data && res.data.rsi !== null && res.data.rsi !== undefined) {
      dependencies.alertStopLoadingAnim()
      dependencies.alertSetPreviewValue(res.data.rsi)
      return
    }
  } catch (e) {
    console.error(tGlobal('strategy.strategy_alert.error.failed_get_rsi'), e)
  }
  dependencies.alertStopLoadingAnim()
  dependencies.alertResetPreviewValue()
  return
}
