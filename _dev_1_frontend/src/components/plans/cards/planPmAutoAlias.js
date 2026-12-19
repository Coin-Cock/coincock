const normalizeText = (value) => String(value || '').trim()

const normalizeUpperText = (value) => normalizeText(value).toUpperCase()

export const normalizePlanPmAutoAliasMarketType = (value) => {
  const normalized = normalizeUpperText(value)
  if (normalized === 'PM' || normalized === 'PREDICTION_MARKET') return 'PM'
  return normalized
}

export const isPlanPmAutoAliasParams = (params = {}) =>
  normalizePlanPmAutoAliasMarketType(params?.marketType || params?.market_type) === 'PM' ||
  ['polymarket', 'hyperliquid'].includes(normalizeText(params?.exchange).toLowerCase()) ||
  Boolean(
    params?.selectedTokenId ||
      params?.selected_token_id ||
      params?.tokenId ||
      params?.token_id ||
      params?.rawAssetId ||
      params?.raw_asset_id,
  )

const resolvePlanPmAutoAliasProviderId = (params = {}) => {
  const provider = normalizeText(params.provider_id || params.providerId || params.exchange).toLowerCase()
  if (provider === 'hyperliquid') return 'hyperliquid'
  const account = normalizeText(params.account_id || params.account).toLowerCase()
  return account.startsWith('hyperliquid/') ? 'hyperliquid' : 'polymarket'
}

const resolvePlanPmAutoAliasFullMarketLabel = (params = {}, fallback = '') =>
  normalizeText(
    params.market_group_title ||
      params.marketGroupTitle ||
      params.instrument_label ||
      params.instrumentLabel ||
      params.market_label_display ||
      params.marketLabelDisplay ||
      params.market_question ||
      params.marketQuestion ||
      params.event_title ||
      params.eventTitle ||
      fallback,
  )

const normalizePlanPmOutcomeSide = (value) => {
  const normalized = normalizeUpperText(value)
  if (normalized === 'NO') return 'NO'
  if (normalized === 'YES') return 'YES'
  return ''
}

const normalizePlanPmOutcomeLabel = (value) => {
  const text = normalizeText(value)
  const normalized = text.toUpperCase()
  if (normalized === 'YES' || normalized === 'NO') return normalized
  return text
}

const resolvePlanPmOutcomeSide = (params = {}) =>
  normalizePlanPmOutcomeSide(
    params.outcomeSide ||
      params.outcome_side ||
      params.outcome_label_raw ||
      params.outcomeLabelRaw,
  )

const resolvePlanPmOutcomeLabel = (params = {}, side = '') => {
  const directLabel = normalizePlanPmOutcomeLabel(
    params.outcome_label_display || params.outcomeLabelDisplay,
  )
  if (directLabel) return directLabel

  const labels = params.outcome_labels || params.outcomeLabels || {}
  const normalizedSide = normalizePlanPmOutcomeSide(side)
  const sideLabel =
    normalizedSide === 'YES'
      ? labels.yes || labels.YES || labels.left
      : normalizedSide === 'NO'
        ? labels.no || labels.NO || labels.right
        : ''
  const resolvedSideLabel = normalizePlanPmOutcomeLabel(sideLabel)
  if (resolvedSideLabel) return resolvedSideLabel

  return normalizePlanPmOutcomeLabel(params.outcome_label_raw || params.outcomeLabelRaw || normalizedSide)
}

export const resolvePlanPmAutoAliasMarketLabel = (params = {}, fallback = '') =>
  resolvePlanPmAutoAliasProviderId(params) === 'hyperliquid'
    ? normalizeText(
        params.market_option_label ||
          params.marketOptionLabel ||
          params.market_alias_label ||
          params.marketAliasLabel,
      ) || resolvePlanPmAutoAliasFullMarketLabel(params, fallback)
    : normalizeText(
        params.market_alias_label ||
          params.marketAliasLabel ||
          params.alias_market_label ||
          params.aliasMarketLabel ||
          resolvePlanPmAutoAliasFullMarketLabel(params, fallback),
      )

export const buildPlanPmAutoAliasPrefixParts = (params = {}, { fallback = '' } = {}) => {
  if (!isPlanPmAutoAliasParams(params)) return { text: '', segments: [] }

  const marketLabel = resolvePlanPmAutoAliasMarketLabel(params, fallback)
  if (!marketLabel) return { text: '', segments: [] }

  const outcomeSide = resolvePlanPmOutcomeSide(params)
  const outcomeLabel = resolvePlanPmOutcomeLabel(params, outcomeSide)
  if (!outcomeLabel) {
    const text = `${marketLabel} `
    return { text, segments: [{ text }] }
  }

  const outcomeClass =
    outcomeSide === 'NO'
      ? 'pm-auto-alias-outcome--no'
      : outcomeSide === 'YES'
        ? 'pm-auto-alias-outcome--yes'
        : ''
  const prefixText = `${marketLabel} | `
  return {
    text: `${prefixText}${outcomeLabel} `,
    segments: [
      { text: prefixText },
      { text: outcomeLabel, className: outcomeClass },
      { text: ' ' },
    ],
  }
}

export const buildPlanPmAutoAliasPrefixText = (params = {}, options = {}) =>
  buildPlanPmAutoAliasPrefixParts(params, options).text

export const buildPlanPmAutoAliasSegments = (aliasText, params = {}, options = {}) => {
  const alias = String(aliasText || '')
  if (!alias) return []

  const prefixParts = buildPlanPmAutoAliasPrefixParts(params, options)
  if (!prefixParts.text || !alias.startsWith(prefixParts.text)) return []

  const rest = alias.slice(prefixParts.text.length)
  return [
    ...prefixParts.segments,
    ...(rest ? [{ text: rest }] : []),
  ].filter((segment) => segment.text)
}
