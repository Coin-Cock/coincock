import { buildRelativeStrengthConfirmation } from './objects/relativeStrength/confirmation'
import { buildProcessStateConfirmation } from './objects/processState/processStateDisplay'
import { buildPositionQuantityConfirmation } from './objects/positionQuantity/positionQuantityDisplay'
import { buildWebhookConfirmation } from './objects/webhook/webhookDisplay'

const profiles = { RELATIVE_STRENGTH: buildRelativeStrengthConfirmation, PROCESS_STATE: buildProcessStateConfirmation,
  POSITION_QUANTITY: buildPositionQuantityConfirmation, WEBHOOK: buildWebhookConfirmation }

export const buildAlertObjectConfirmation = (payload) => profiles[payload.alertMode]?.(payload)
