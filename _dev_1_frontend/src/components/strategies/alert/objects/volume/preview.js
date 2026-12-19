import api from '@/services/api/client'
import { tGlobal } from '@/i18n'

export async function previewVolumeAlert(dependencies) {
  const exchange = dependencies.props.selectedAccount
    ? dependencies.props.selectedAccount.split('/')[0]
    : 'binance'
  const account = dependencies.props.selectedAccount
    ? dependencies.props.selectedAccount.split('/')[1]
    : ''
  try {
    const res = await api.get('/volume', {
      params: {
        exchange,
        account,
        symbol: dependencies.symbol.value.toUpperCase(),
        quote_currency: dependencies.quoteCurrency.value,
        timeframe: dependencies.volumeTimeframe.value,
        volume_unit: dependencies.volumeUnit.value,
        market_type: dependencies.alertEffectiveMarketType.value,
        hyperliquid_dex_type:
          dependencies.singleTradePairSelection.selectedDexType.value || undefined,
      },
      timeout: 5000,
    })
    if (res.data && res.data.volume !== null && res.data.volume !== undefined) {
      dependencies.alertStopLoadingAnim()
      dependencies.alertSetPreviewValue(res.data.volume)
      return
    }
  } catch (e) {
    console.error(tGlobal('strategy.strategy_alert.error.failed_get_volume'), e)
  }
  dependencies.alertStopLoadingAnim()
  dependencies.alertResetPreviewValue()
  return
}
