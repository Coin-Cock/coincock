export const getBTDTrackingPreview = ({
  side,
  currentPrice,
  activationPrice,
  callbackMode,
  callbackRate,
  callbackDistance,
  rsiMode = 'NONE',
}) => {
  if (!['BUY', 'SELL'].includes(side)) return null
  const current = Number(currentPrice)
  const activation = Number(activationPrice)
  const hasActivation = Number.isFinite(activation) && activation > 0
  const hasCurrent = Number.isFinite(current) && current > 0
  const tracksHighest = side === 'BUY'
  const waitsForActivation =
    hasActivation && hasCurrent
      ? tracksHighest
        ? activation > current
        : activation < current
      : hasActivation
        ? null
        : false
  const base = waitsForActivation !== false ? activation : hasCurrent ? current : NaN
  const callback = Number(callbackMode === 'DIST' ? callbackDistance : callbackRate)
  const distance = callbackMode === 'DIST' ? callback : (base * callback) / 100
  const trigger = tracksHighest ? base - distance : base + distance
  const triggerPrice =
    rsiMode === 'NONE' &&
    Number.isFinite(callback) &&
    callback > 0 &&
    Number.isFinite(trigger) &&
    trigger > 0
      ? trigger
      : null
  return { tracksHighest, waitsForActivation, basePrice: base, triggerPrice }
}

export const getBTDActionKey = ({ marketType, side, action }) => {
  if (marketType === 'PM' || marketType === 'SPOT') {
    return side === 'BUY' ? 'buy' : 'sell'
  }
  if (action === 'OPEN') return side === 'BUY' ? 'open_long' : 'open_short'
  return side === 'BUY' ? 'close_short' : 'close_long'
}

export const hasBTDSkipActivationConfig = (params) => {
  if (['>=', '<='].includes(params.rsiMode)) {
    const threshold = Number(params.rsiThreshold)
    return (
      params.rsiThreshold !== '' &&
      params.rsiThreshold != null &&
      Number.isFinite(threshold) &&
      threshold >= 0 &&
      threshold <= 100
    )
  }
  return Number.isFinite(Number(params.activationPrice)) && Number(params.activationPrice) > 0
}
