export const POSITION_QUANTITY_FEED_KEY = 'alert_position_quantity'
export const POSITION_QUANTITY_REST_REASON = 'strategy.strategy_alert.position_quantity.rest_only'
export const isPositionQuantityFeedKey = (key) => key === POSITION_QUANTITY_FEED_KEY
export const positionQuantityFeedReason = (strategy, params) =>
  strategy === 'alert' && params?.alertMode === 'POSITION_QUANTITY' ? POSITION_QUANTITY_REST_REASON : ''
export const lockPositionQuantityFeedMap = (map) => ({ ...map, [POSITION_QUANTITY_FEED_KEY]: 'SAVER' })
export const resolvePositionQuantityFeedMode = (key, mode) => isPositionQuantityFeedKey(key) ? 'SAVER' : mode
