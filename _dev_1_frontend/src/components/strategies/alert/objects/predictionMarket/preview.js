import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { resolvePredictionMarketProviderIdFromSource } from '@/components/strategies/predictionMarket/pmShared'

export async function previewPredictionMarketAlert(dependencies) {
  const executionTokenId = dependencies.alertPmExecutionTokenId.value
  if (!executionTokenId) {
    dependencies.alertStopLoadingAnim()
    dependencies.alertResetPmPreviewValue()
    dependencies.alertResetPreviewValue()
    return
  }
  if (!dependencies.pmPreviewHasValue.value) {
    dependencies.pmCalculatedPrice.value = null
  }
  try {
    const selectedAccountName = String(dependencies.props.selectedAccount || '').split('/')[1] || ''
    const selectedProviderId = resolvePredictionMarketProviderIdFromSource(
      dependencies.alertPmSelectedOption.value || {},
      dependencies.props.selectedAccount,
    )
    const res = await api.get('/pm/price', {
      params: {
        event_identifier: executionTokenId,
        account: selectedAccountName || undefined,
        provider_id: selectedProviderId || undefined,
        outcome_side: undefined,
        price_type: dependencies.alertPriceType.value,
        scene: 'PM_ALERT_PRICE_PREVIEW',
        context_label: tGlobal('ui.app.text.prediction_markets_alert_context_label'),
      },
      timeout: 3000,
    })
    const currentValue = Number(res?.data?.price ?? res?.data?.reference_price ?? 0)
    if (Number.isFinite(currentValue) && currentValue > 0) {
      dependencies.alertSetPmPreviewValue(currentValue)
      dependencies.alertSetPreviewValue(currentValue)
    } else if (!dependencies.pmPreviewHasValue.value) {
      dependencies.alertResetPmPreviewValue()
      dependencies.alertResetPreviewValue()
    }
  } catch (e) {
    if (!dependencies.pmPreviewHasValue.value) {
      dependencies.alertResetPmPreviewValue()
      dependencies.alertResetPreviewValue()
    }
  } finally {
    dependencies.alertStopLoadingAnim()
  }
  return
}
