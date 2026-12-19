import { usePriceAlertPreview } from '../objects/price/usePriceAlertPreview'
import { previewPredictionMarketAlert } from '../objects/predictionMarket/preview'
import { previewFundingAlert } from '../objects/funding/preview'
import { previewRsiAlert } from '../objects/rsi/preview'
import { previewVolumeAlert } from '../objects/volume/preview'

export function useAlertPreviewRequest(dependencies) {
  const { alertCalculatePreview: previewPrice } = usePriceAlertPreview(dependencies)
  const handlers = {
    FUNDING: previewFundingAlert,
    RSI: previewRsiAlert,
    VOLUME: previewVolumeAlert,
    PM_PRICE: previewPredictionMarketAlert,
    PM_AVERAGE: previewPredictionMarketAlert,
    PM_VOLATILITY: previewPredictionMarketAlert,
  }
  const alertCalculatePreview = () => {
    dependencies.alertStartLoadingAnim()
    if (dependencies.alertIsPredictionMarketMode.value)
      return previewPredictionMarketAlert(dependencies)
    const handler = handlers[dependencies.alertMode.value]
    return handler ? handler(dependencies) : previewPrice()
  }
  return { alertCalculatePreview }
}
