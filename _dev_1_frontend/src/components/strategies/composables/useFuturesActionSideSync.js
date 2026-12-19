export const syncFuturesActionSideChange = ({
  nextAction,
  currentAction,
  currentSide,
  isActionLocked,
  isSideLocked,
  update,
}) => {
  const targetAction = String(nextAction || '')
    .trim()
    .toUpperCase()
  if (!['OPEN', 'CLOSE'].includes(targetAction)) return
  if (isActionLocked) return

  update('futuresAction', targetAction)

  const currentActionNormalized = String(currentAction || '')
    .trim()
    .toUpperCase()
  if (targetAction === currentActionNormalized) return
  if (isSideLocked) return

  const currentSideNormalized = String(currentSide || '')
    .trim()
    .toUpperCase()
  const nextSide = currentSideNormalized === 'BUY' ? 'SELL' : 'BUY'
  update('futuresSide', nextSide)
}
