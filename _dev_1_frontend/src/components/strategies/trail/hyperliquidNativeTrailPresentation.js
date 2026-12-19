export function getHyperliquidNativeTrailPreview({
  side,
  activationPrice,
  currentPrice,
  callbackMode,
  callbackRate,
  callbackDistance,
}) {
  const isBuy = String(side || '').toUpperCase() === 'BUY'
  const activation = Number(activationPrice)
  const current = Number(currentPrice)
  const hasActivation = Number.isFinite(activation) && activation > 0
  const hasCurrent = Number.isFinite(current) && current > 0
  const immediate = !hasActivation || (hasCurrent && (isBuy ? current <= activation : current >= activation))
  const anchor = immediate ? (hasCurrent ? current : NaN) : activation
  const callback = Number(callbackMode === 'DIST' ? callbackDistance : callbackRate)
  let triggerPrice = NaN
  if (['BUY', 'SELL'].includes(String(side || '').toUpperCase()) && callback > 0 && Number.isFinite(callback)) {
    triggerPrice = callbackMode === 'DIST'
      ? anchor + (isBuy ? callback : -callback)
      : anchor * (1 + (isBuy ? callback : -callback) / 100)
  }
  return { isBuy, hasActivation, immediate, triggerPrice: triggerPrice > 0 ? triggerPrice : NaN }
}
