import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { formatAlertFundingRatePercent } from '@/components/strategies/shared/alertFundingRateFormat'

export async function previewFundingAlert(dependencies) {
  const exchange = dependencies.props.selectedAccount
    ? dependencies.props.selectedAccount.split('/')[0]
    : 'binance'
  try {
    const res = await api.get('/funding', {
      params: {
        exchange,
        symbol: dependencies.symbol.value.toUpperCase(),
        quote_currency: dependencies.quoteCurrency.value,
        hyperliquid_dex_type:
          dependencies.singleTradePairSelection.selectedDexType.value || undefined,
      },
      timeout: 3000,
    })
    if (Number.isFinite(res.data?.rate)) {
      dependencies.alertStopLoadingAnim()
      dependencies.alertSetPreviewValue(formatAlertFundingRatePercent(res.data.rate, 100))
      return
    }
  } catch (e) {
    console.error(tGlobal('strategy.strategy_alert.error.failed_obtain_funding_rate'), e)
  }
  dependencies.alertStopLoadingAnim()
  dependencies.alertResetPreviewValue()
  return
}
