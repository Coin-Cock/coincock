const PM_INLINE_STRATEGIES = new Set([
  'limit_in_exchange',
  'ladder',
  'chase',
  'break_even',
  'twap',
  'twbp',
  'trail',
  'btd',
  'signal',
])
const PM_ALERT_MODES = new Set(['PM_PRICE', 'PM_AVERAGE', 'PM_VOLATILITY'])

const normalizeText = (value) => String(value ?? '').trim()
const normalizeUpperText = (value) => normalizeText(value).toUpperCase()

const readFirstText = (...values) => {
  for (const value of values) {
    const text = normalizeText(value)
    if (text) return text
  }
  return ''
}

const isPmMarketTask = (task, params) => {
  const marketType = normalizeUpperText(params.marketType || params.market_type || task?.marketType || task?.market_type)
  return marketType === 'PM' || marketType === 'PREDICTION_MARKET'
}

const isPmInlineTask = (strategyName, task, params) =>
  PM_INLINE_STRATEGIES.has(strategyName) && isPmMarketTask(task, params)

const getPmAlertMode = (task, params) =>
  normalizeUpperText(
    params.pmAlertMode ||
      params.pm_alert_mode ||
      task?.pmAlertMode ||
      task?.pm_alert_mode ||
      params.alertMode ||
      params.alert_mode ||
      task?.alertMode ||
      task?.alert_mode,
  )

const isPmAlertTask = (strategyName, task, params) =>
  strategyName === 'alert' && (PM_ALERT_MODES.has(getPmAlertMode(task, params)) || isPmMarketTask(task, params))

const applyPmInlineCopyFields = (payload, task, params) => {
  const eventIdentifier = readFirstText(
    params.eventIdentifier,
    params.event_identifier,
    task?.eventIdentifier,
    task?.event_identifier,
    params.originalEventIdentifier,
    params.original_event_identifier,
    task?.originalEventIdentifier,
    task?.original_event_identifier,
    params.selectedTokenId,
    params.selected_token_id,
    params.token_id,
    task?.selectedTokenId,
    task?.selected_token_id,
    task?.token_id,
  )
  const tokenId = readFirstText(
    params.selectedTokenId,
    params.selected_token_id,
    params.token_id,
    task?.selectedTokenId,
    task?.selected_token_id,
    task?.token_id,
  )
  const outcomeSide = readFirstText(
    params.outcomeSide,
    params.outcome_side,
    task?.outcomeSide,
    task?.outcome_side,
  )
  const identifierMode = readFirstText(
    params.identifierMode,
    params.identifier_mode,
    task?.identifierMode,
    task?.identifier_mode,
  )

  payload.marketType = 'PM'
  payload.market_type = 'PM'
  if (eventIdentifier) {
    payload.eventIdentifier = eventIdentifier
    payload.event_identifier = eventIdentifier
  }
  if (tokenId) {
    payload.selectedTokenId = tokenId
    payload.selected_token_id = tokenId
    payload.token_id = tokenId
  }
  if (outcomeSide) {
    const normalizedOutcomeSide = normalizeUpperText(outcomeSide) === 'NO' ? 'NO' : 'YES'
    payload.outcomeSide = normalizedOutcomeSide
    payload.outcome_side = normalizedOutcomeSide
  }
  if (identifierMode) {
    const normalizedIdentifierMode = normalizeUpperText(identifierMode) === 'TOKEN_ID' ? 'TOKEN_ID' : 'URL'
    payload.identifierMode = normalizedIdentifierMode
    payload.identifier_mode = normalizedIdentifierMode
  }
}

const applyPmAlertCopyFields = (payload, task, params) => {
  const pmAlertMode = getPmAlertMode(task, params)
  if (!PM_ALERT_MODES.has(pmAlertMode)) return
  payload.alertMode = pmAlertMode
  payload.alert_mode = pmAlertMode
  payload.pmAlertMode = pmAlertMode
  payload.pm_alert_mode = pmAlertMode
}

export const buildTaskCopyPayload = (task) => {
  const params = task?.params && typeof task.params === 'object' ? task.params : {}
  const payload = {
    ...params,
    strategy_name: task?.strategy_name,
  }
  const strategyName = String(task?.strategy_name || '').trim().toLowerCase()
  if (isPmInlineTask(strategyName, task, params)) {
    applyPmInlineCopyFields(payload, task, params)
    return payload
  }
  const isPmSpecificStrategy = isPmAlertTask(strategyName, task, params)
  if (!isPmSpecificStrategy) return payload

  applyPmInlineCopyFields(payload, task, params)
  if (isPmAlertTask(strategyName, task, params)) applyPmAlertCopyFields(payload, task, params)

  const tokenId = readFirstText(
    task?.selectedTokenId,
    task?.selected_token_id,
    task?.token_id,
    params.selectedTokenId,
    params.selected_token_id,
    params.token_id,
  )
  if (!tokenId) return payload

  payload.selectedTokenId = tokenId
  payload.selected_token_id = tokenId
  payload.token_id = tokenId
  payload.eventIdentifier = tokenId
  payload.event_identifier = tokenId
  payload.originalEventIdentifier = tokenId
  payload.original_event_identifier = tokenId
  payload.identifierMode = 'TOKEN_ID'
  payload.identifier_mode = 'TOKEN_ID'
  return payload
}
