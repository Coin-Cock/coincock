import { validateRequired as predictionMarket_validateRequired } from '../objects/predictionMarket/submission'
import { validateRequired as socialMedia_validateRequired } from '../objects/socialMedia/submission'
import { validateRequired as price_validateRequired } from '../objects/price/submission'
import { validateRequired as timer_validateRequired } from '../objects/timer/submission'
import { validateRequired as scheduledTime_validateRequired } from '../objects/scheduledTime/submission'
import { validateRequired as composite_validateRequired } from '../objects/composite/submission'
import { validateRequired as volatilityFormula_validateRequired } from '../objects/volatilityFormula/submission'
import { validateThreshold as rsi_validateThreshold } from '../objects/rsi/submission'
import { validateThreshold as volume_validateThreshold } from '../objects/volume/submission'
import { validateThreshold as volumeVolatility_validateThreshold } from '../objects/volumeVolatility/submission'

const required = {
  PM_PRICE: predictionMarket_validateRequired,
  PM_AVERAGE: predictionMarket_validateRequired,
  PM_VOLATILITY: predictionMarket_validateRequired,
  SOCIAL_MEDIA: socialMedia_validateRequired,
  SINGLE: price_validateRequired,
  AVERAGE: price_validateRequired,
  FUNDING: price_validateRequired,
  RSI: price_validateRequired,
  VOLUME: price_validateRequired,
  VOLUME_VOLATILITY_SINGLE: price_validateRequired,
  VOLATILITY_SINGLE: price_validateRequired,
  TIMER: timer_validateRequired,
  SCHEDULED_TIME: scheduledTime_validateRequired,
  COMPOSITE_ARITHMETIC: composite_validateRequired,
  COMPOSITE_LOGIC: composite_validateRequired,
  VOLATILITY_FORMULA: volatilityFormula_validateRequired,
}

const thresholds = {
  RSI: rsi_validateThreshold,
  VOLUME: volume_validateThreshold,
  VOLUME_VOLATILITY_SINGLE: volumeVolatility_validateThreshold,
}

export const alertValidateObjectRequired = (dependencies) =>
  dependencies.alertIsPredictionMarketMode.value
    ? predictionMarket_validateRequired(dependencies)
    : required[dependencies.alertMode.value](dependencies)

export const alertValidateObjectThreshold = (dependencies) => {
  const validate = thresholds[dependencies.alertMode.value]
  return validate ? validate(dependencies) : true
}
