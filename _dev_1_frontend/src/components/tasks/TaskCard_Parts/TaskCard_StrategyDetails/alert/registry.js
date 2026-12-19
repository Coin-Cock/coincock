import { singleCard } from './price'
import { webhookCard } from './webhook'
import { averageCard } from './average'
import { relativeStrengthCard } from './relativeStrength'
import { processStateCard } from './processState'
import { positionQuantityCard } from './positionQuantity'
import { fundingCard } from './funding'
import { rsiCard } from './rsi'
import { volumeCard } from './volume'
import { volume_volatility_singleCard } from './volumeVolatility'
import { volatility_singleCard } from './volatility'
import { volatility_formulaCard } from './volatilityFormula'
import { timerCard } from './timer'
import { scheduled_timeCard } from './scheduledTime'
import { pm_priceCard, pm_averageCard, pm_volatilityCard } from './predictionMarket'
import { social_mediaCard } from './socialMedia'
import { composite_arithmeticCard, composite_logicCard } from './composite'
import { getAlertMode } from './shared'

const profiles = {
  WEBHOOK: webhookCard,
  PROCESS_STATE: processStateCard,
  POSITION_QUANTITY: positionQuantityCard,
  RELATIVE_STRENGTH: relativeStrengthCard,
  SINGLE: singleCard,
  AVERAGE: averageCard,
  FUNDING: fundingCard,
  RSI: rsiCard,
  VOLUME: volumeCard,
  VOLUME_VOLATILITY_SINGLE: volume_volatility_singleCard,
  VOLATILITY_SINGLE: volatility_singleCard,
  VOLATILITY_FORMULA: volatility_formulaCard,
  TIMER: timerCard,
  SCHEDULED_TIME: scheduled_timeCard,
  PM_PRICE: pm_priceCard,
  PM_AVERAGE: pm_averageCard,
  PM_VOLATILITY: pm_volatilityCard,
  SOCIAL_MEDIA: social_mediaCard,
  COMPOSITE_ARITHMETIC: composite_arithmeticCard,
  COMPOSITE_LOGIC: composite_logicCard,
}

export const getCardProfile = (task) => profiles[getAlertMode(task?.params)]
