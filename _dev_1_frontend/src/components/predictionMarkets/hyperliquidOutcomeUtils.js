const RAW_OUTCOME_ASSET_OFFSET = 100000000

const HL_SELECTOR_KIND_BY_TOKEN = {
  below: 'below',
  under: 'below',
  less: 'below',
  lower: 'below',
  above: 'above',
  over: 'above',
  greater: 'above',
  higher: 'above',
  exactly: 'exactly',
  exact: 'exactly',
  equal: 'exactly',
  equals: 'exactly',
  at: 'exactly',
  between: 'between',
  range: 'between',
}

const HL_MAINNET_HOSTS = new Set(['app.hyperliquid.xyz'])
const HL_TESTNET_HOSTS = new Set(['app.hyperliquid-testnet.xyz'])
const HL_MONTH_TO_NUMBER = {
  jan: '01',
  january: '01',
  feb: '02',
  february: '02',
  mar: '03',
  march: '03',
  apr: '04',
  april: '04',
  may: '05',
  jun: '06',
  june: '06',
  jul: '07',
  july: '07',
  aug: '08',
  august: '08',
  sep: '09',
  sept: '09',
  september: '09',
  oct: '10',
  october: '10',
  nov: '11',
  november: '11',
  dec: '12',
  december: '12',
}
const HL_NUMBER_TO_MONTH = {
  '01': 'jan',
  '02': 'feb',
  '03': 'mar',
  '04': 'apr',
  '05': 'may',
  '06': 'jun',
  '07': 'jul',
  '08': 'aug',
  '09': 'sep',
  '10': 'oct',
  '11': 'nov',
  '12': 'dec',
}

const normalizeText = (value) => String(value ?? '').trim()
const normalizeArray = (value) => (Array.isArray(value) ? value : [])

const safeDecode = (value) => {
  try {
    return decodeURIComponent(String(value ?? ''))
  } catch {
    return String(value ?? '')
  }
}

export const slugifyHyperliquidOutcomeText = (value) =>
  safeDecode(value)
    .trim()
    .toLowerCase()
    .replace(/&/g, ' and ')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '')

const slugTokens = (value) => slugifyHyperliquidOutcomeText(value).split('-').filter(Boolean)
const uniqueTokens = (values) => Array.from(new Set(values.flatMap((value) => slugTokens(value))))
const normalizeHlSelectorKind = (value) => HL_SELECTOR_KIND_BY_TOKEN[slugifyHyperliquidOutcomeText(value)] || ''

const stringSimilarity = (leftValue, rightValue) => {
  const left = String(leftValue || '')
  const right = String(rightValue || '')
  if (!left && !right) return 1
  if (!left || !right) return 0
  const previous = Array.from({ length: right.length + 1 }, (_, index) => index)
  const current = Array.from({ length: right.length + 1 }, () => 0)
  for (let leftIndex = 1; leftIndex <= left.length; leftIndex += 1) {
    current[0] = leftIndex
    for (let rightIndex = 1; rightIndex <= right.length; rightIndex += 1) {
      const substitutionCost = left[leftIndex - 1] === right[rightIndex - 1] ? 0 : 1
      current[rightIndex] = Math.min(
        previous[rightIndex] + 1,
        current[rightIndex - 1] + 1,
        previous[rightIndex - 1] + substitutionCost,
      )
    }
    for (let rightIndex = 0; rightIndex <= right.length; rightIndex += 1) {
      previous[rightIndex] = current[rightIndex]
    }
  }
  const distance = previous[right.length]
  return Math.max(0, 1 - distance / Math.max(left.length, right.length))
}

export const normalizeHyperliquidOutcomeSide = (row) => {
  const outcomeText = normalizeText(row?.outcome_label_raw || row?.outcome_label_display).toUpperCase()
  if (outcomeText === 'YES' || outcomeText === 'Y') return 'yes'
  if (outcomeText === 'NO' || outcomeText === 'N') return 'no'
  if (Number.isInteger(Number(row?.side_index))) return Number(row?.side_index) === 1 ? 'no' : 'yes'
  return Number(row?.outcome_index ?? 0) === 1 ? 'no' : 'yes'
}

export const normalizeHyperliquidOutcomeSideForSubmit = (row) =>
  normalizeHyperliquidOutcomeSide(row) === 'no' ? 'NO' : 'YES'

export const normalizeHyperliquidRawAssetId = (value) => {
  const text = normalizeText(value)
  return /^\d+$/.test(text) ? text : ''
}

export const isHyperliquidRawAssetId = (value) => Boolean(normalizeHyperliquidRawAssetId(value))

export const normalizeHyperliquidLink = (value) => {
  const rawText = normalizeText(value)
  if (!rawText) return ''
  try {
    const url = new URL(rawText)
    if (!/^https?:$/i.test(url.protocol)) return ''
    const host = url.hostname.toLowerCase()
    if (!HL_MAINNET_HOSTS.has(host) && !HL_TESTNET_HOSTS.has(host)) return ''
    const parts = url.pathname.split('/').map((part) => safeDecode(part).trim()).filter(Boolean)
    if (parts[0]?.toLowerCase() !== 'trade' || !parts.at(-1)) return ''
    return url.toString()
  } catch {
    return ''
  }
}

export const isHyperliquidLink = (value) => Boolean(normalizeHyperliquidLink(value))

export const parseHyperliquidIdentifierInput = (rawValue) => {
  const identifier = normalizeText(rawValue)
  if (!identifier) return { slug: '', rawAssetId: '', environment: '' }
  if (/^\d+$/.test(identifier)) return { slug: '', rawAssetId: identifier, environment: '' }
  if (/^https?:\/\//i.test(identifier)) {
    try {
      const parsedUrl = new URL(identifier)
      const host = parsedUrl.hostname.toLowerCase()
      const environment = HL_TESTNET_HOSTS.has(host) ? 'testnet' : HL_MAINNET_HOSTS.has(host) ? 'mainnet' : ''
      const pathParts = parsedUrl.pathname
        .split('/')
        .map((part) => safeDecode(part).trim())
        .filter(Boolean)
      const slug = pathParts[0]?.toLowerCase() === 'trade' ? slugifyHyperliquidOutcomeText(pathParts.at(-1)) : ''
      return { slug, rawAssetId: '', environment }
    } catch {
      return { slug: slugifyHyperliquidOutcomeText(identifier), rawAssetId: '', environment: '' }
    }
  }
  return { slug: slugifyHyperliquidOutcomeText(identifier), rawAssetId: '', environment: '' }
}

const parseDescriptionFields = (description) => {
  const fields = {}
  String(description || '')
    .split('|')
    .forEach((part) => {
      const normalizedPart = String(part || '').trim().replace(/^metadata=/, '')
      const [rawKey, ...valueParts] = normalizedPart.split(':')
      const key = normalizeText(rawKey)
      if (!key || valueParts.length <= 0) return
      fields[key] = normalizeText(valueParts.join(':'))
    })
  return fields
}

const normalizeNumberText = (value) =>
  normalizeText(value)
    .replace(/,/g, '')
    .replace(/\.0+$/, '')
    .replace(/(\.\d*?)0+$/, '$1')
    .replace(/\.$/, '')

const buildHlNumberVariants = (value) => {
  const normalized = normalizeNumberText(value)
  if (!normalized) return []
  const variants = [normalized]
  if (normalized.includes('.')) variants.push(normalized.replace('.', ''))
  return Array.from(new Set(variants))
}

const buildHlSelectorValueVariants = (values) =>
  normalizeArray(values).map((value) => buildHlNumberVariants(value))

const parseNumberList = (value) =>
  normalizeText(value)
    .split(',')
    .map((item) => normalizeNumberText(item))
    .filter(Boolean)

const extractHlSelectorFromLabel = (label) => {
  const match = normalizeText(label).match(/\b([a-z]+)\s+(\d+(?:\.\d+)?)/i)
  if (!match) return null
  const [, rawKind, rawValue] = match
  const kind = normalizeHlSelectorKind(rawKind)
  if (!kind || kind === 'between') return null
  return { kind, values: [normalizeNumberText(rawValue)] }
}

const buildHlClassLabel = (className, t) => {
  if (className === 'priceBucket') return t('ui.app.text.utility_tool_pm_token_parser_hl_class_price_bucket')
  if (className === 'priceBinary') return t('ui.app.text.utility_tool_pm_token_parser_hl_class_price_binary')
  return normalizeText(className)
}

const buildHlQuestionTitle = (fields, question, t) =>
  [
    normalizeText(fields.underlying).toUpperCase(),
    buildHlClassLabel(fields.class, t),
    normalizeText(fields.expiry),
  ]
    .filter(Boolean)
    .join(' ') || normalizeText(question?.name)

const buildHlOutcomeSelector = (fields, outcomePosition, outcome, t) => {
  if (outcomePosition < 0) {
    return {
      kind: 'fallback',
      values: [slugifyHyperliquidOutcomeText(outcome?.name)].filter(Boolean),
      label: normalizeText(outcome?.name),
    }
  }
  const thresholds = parseNumberList(fields.priceThresholds)
  if (fields.class === 'priceBucket' && thresholds.length > 0) {
    if (outcomePosition <= 0) {
      return {
        kind: 'below',
        values: [thresholds[0]],
        label: t('ui.app.text.utility_tool_pm_token_parser_hl_bucket_below', { p0: thresholds[0] }),
      }
    }
    if (outcomePosition >= thresholds.length) {
      return {
        kind: 'above',
        values: [thresholds[thresholds.length - 1]],
        label: t('ui.app.text.utility_tool_pm_token_parser_hl_bucket_above', {
          p0: thresholds[thresholds.length - 1],
        }),
      }
    }
    return {
      kind: 'between',
      values: [thresholds[outcomePosition - 1], thresholds[outcomePosition]],
      label: t('ui.app.text.utility_tool_pm_token_parser_hl_bucket_between', {
        p0: thresholds[outcomePosition - 1],
        p1: thresholds[outcomePosition],
      }),
    }
  }
  const targetPrice = normalizeNumberText(fields.targetPrice)
  if (fields.class === 'priceBinary' && targetPrice) {
    return {
      kind: 'target',
      values: [targetPrice],
      label: t('ui.app.text.utility_tool_pm_token_parser_hl_target_price', { p0: targetPrice }),
    }
  }
  const outcomeName = normalizeText(outcome?.name)
  const labelSelector = extractHlSelectorFromLabel(outcomeName)
  if (labelSelector) return { ...labelSelector, label: outcomeName }
  return {
    kind: fields.class ? 'named' : '',
    values: [slugifyHyperliquidOutcomeText(outcomeName)].filter(Boolean),
    label: outcomeName,
  }
}

const buildHlClassSlugAlias = (className) => {
  if (className === 'priceBucket') return 'price range'
  if (className === 'priceBinary') return 'price binary'
  return normalizeText(className)
}

const buildHlExpirySlugParts = (expiry) => {
  const expiryText = normalizeText(expiry)
  const match = expiryText.match(/^(\d{4})(\d{2})(\d{2})-(\d{4})$/)
  if (!match) return slugTokens(expiryText)
  const [, , month, day, hhmm] = match
  return [`${month}${day}-${hhmm}`, HL_NUMBER_TO_MONTH[month] || month, String(Number.parseInt(day, 10)), hhmm]
}

const appendHyperliquidOutcomeRows = ({ rows, environment, fields, questionTitle, selector, outcome }) => {
  const outcomeId = Number.parseInt(outcome?.outcome, 10)
  if (!Number.isFinite(outcomeId)) return
  const className = normalizeText(fields?.class)
  const underlying = normalizeText(fields?.underlying).toUpperCase()
  const expiry = normalizeText(fields?.expiry)
  const normalizedQuestionTitle = normalizeText(questionTitle)
  const outcomeSegment = normalizeText(selector?.label)
  const fallbackOutcomeName = normalizeText(outcome?.name)
  const labelParts = [questionTitle, outcomeSegment]
    .map((item) => normalizeText(item))
    .filter(Boolean)
    .filter((item, index, items) => items.indexOf(item) === index)
  const marketLabel = labelParts.join(' ') || fallbackOutcomeName
  const marketGroupLabel = normalizedQuestionTitle || outcomeSegment || fallbackOutcomeName
  const marketOptionLabel =
    normalizedQuestionTitle && outcomeSegment && normalizedQuestionTitle !== outcomeSegment ? outcomeSegment : ''

  normalizeArray(outcome?.sideSpecs).forEach((sideSpec, sideIndex) => {
    const sideName = normalizeText(sideSpec?.name)
    if (!sideName) return
    const encoding = outcomeId * 10 + sideIndex
    const searchSlug = slugifyHyperliquidOutcomeText([
      normalizedQuestionTitle,
      underlying,
      buildHlClassSlugAlias(className),
      ...buildHlExpirySlugParts(expiry),
      outcomeSegment,
      fallbackOutcomeName,
      sideName,
    ].join(' '))
    rows.push({
      _hl_key: `${environment}-${encoding}`,
      _hl_unit_key: `${environment}-${outcomeId}`,
      provider_id: 'hyperliquid',
      exchange: 'hyperliquid',
      market_label_display: marketLabel,
      market_group_label: marketGroupLabel,
      market_option_label: marketOptionLabel,
      class_name: className,
      underlying,
      expiry,
      selector_kind: normalizeText(selector?.kind),
      selector_values: normalizeArray(selector?.values).map((item) => normalizeNumberText(item) || slugifyHyperliquidOutcomeText(item)),
      selector_value_variants: buildHlSelectorValueVariants(selector?.values),
      side_slug: slugifyHyperliquidOutcomeText(sideName),
      search_slug: searchSlug,
      search_tokens: uniqueTokens([searchSlug]),
      outcome_label_display: sideName,
      outcome_label_raw: sideName,
      outcome_id: outcomeId,
      side_index: sideIndex,
      outcome_index: sideIndex,
      _outcome_side: normalizeHyperliquidOutcomeSide({ outcome_label_raw: sideName, side_index: sideIndex }),
      raw_asset_id: String(RAW_OUTCOME_ASSET_OFFSET + encoding),
      token_id: String(RAW_OUTCOME_ASSET_OFFSET + encoding),
      market_slug: `${environment}-${outcomeId}`,
      event_slug: `${environment}-${outcomeId}`,
      event_title: marketLabel,
      market_question: marketLabel,
    })
  })
}

export const buildHyperliquidOutcomeRows = (payload, environment = 'mainnet', t = (key) => key) => {
  const outcomeMeta = payload?.outcome_meta || payload || {}
  const rawOutcomes = Array.isArray(outcomeMeta.outcomes) ? outcomeMeta.outcomes : []
  const outcomesById = new Map()
  rawOutcomes.forEach((outcome) => {
    const outcomeId = Number.parseInt(outcome?.outcome, 10)
    if (Number.isFinite(outcomeId)) outcomesById.set(outcomeId, outcome)
  })

  const rows = []
  const groupedOutcomeIds = new Set()
  normalizeArray(outcomeMeta.questions).forEach((question) => {
    const fields = parseDescriptionFields(question?.description)
    const questionTitle = buildHlQuestionTitle(fields, question, t)
    const questionOutcomes = []
    const fallbackOutcomeId = Number.parseInt(question?.fallbackOutcome, 10)
    if (Number.isFinite(fallbackOutcomeId)) questionOutcomes.push({ outcomeId: fallbackOutcomeId, outcomePosition: -1 })
    normalizeArray(question?.namedOutcomes).forEach((rawOutcomeId, outcomePosition) => {
      const outcomeId = Number.parseInt(rawOutcomeId, 10)
      if (Number.isFinite(outcomeId)) questionOutcomes.push({ outcomeId, outcomePosition })
    })
    questionOutcomes.forEach(({ outcomeId, outcomePosition }) => {
      const outcome = outcomesById.get(outcomeId)
      if (!outcome || !Number.isFinite(outcomeId)) return
      const selector = buildHlOutcomeSelector(fields, outcomePosition, outcome, t)
      groupedOutcomeIds.add(outcomeId)
      appendHyperliquidOutcomeRows({ rows, environment, fields, questionTitle, selector, outcome })
    })
  })
  rawOutcomes.forEach((outcome) => {
    const outcomeId = Number.parseInt(outcome?.outcome, 10)
    if (!Number.isFinite(outcomeId) || groupedOutcomeIds.has(outcomeId)) return
    const fields = parseDescriptionFields(outcome?.description)
    const hasStructuredTitle = Boolean(fields.class || fields.underlying || fields.expiry)
    const questionTitle = hasStructuredTitle ? buildHlQuestionTitle(fields, outcome, t) : ''
    const selector = buildHlOutcomeSelector(fields, 0, outcome, t)
    appendHyperliquidOutcomeRows({ rows, environment, fields, questionTitle, selector, outcome })
  })
  return rows
}

const extractHlExpirySuffix = (tokens) => {
  for (let index = 0; index < tokens.length; index += 1) {
    const month = HL_MONTH_TO_NUMBER[tokens[index]]
    if (!month || index + 2 >= tokens.length) continue
    const day = tokens[index + 1]
    const hhmm = tokens[index + 2]
    if (!/^\d{1,2}$/.test(day) || !/^\d{4}$/.test(hhmm)) continue
    return `${month}${String(Number.parseInt(day, 10)).padStart(2, '0')}-${hhmm}`
  }
  for (let index = 0; index < tokens.length; index += 1) {
    if (/^\d{8}$/.test(tokens[index]) && index + 1 < tokens.length && /^\d{4}$/.test(tokens[index + 1])) {
      return `${tokens[index].slice(-4)}-${tokens[index + 1]}`
    }
  }
  return ''
}

const extractHlNumericSelectorValue = (tokens, index) => {
  const nextValue = tokens[index + 1] || ''
  const decimalValue = tokens[index + 2] || ''
  if (!/^\d+$/.test(nextValue)) return ''
  if (/^\d+$/.test(decimalValue) && nextValue.length <= 2 && decimalValue.length <= 3) {
    return normalizeNumberText(`${nextValue}.${decimalValue}`)
  }
  return normalizeNumberText(nextValue)
}

const extractHlSelector = (tokens) => {
  for (let index = 0; index < tokens.length; index += 1) {
    const token = tokens[index]
    const selectorKind = normalizeHlSelectorKind(token)
    const selectorValue = extractHlNumericSelectorValue(tokens, index)
    if (['below', 'above', 'exactly'].includes(selectorKind) && selectorValue) {
      return { kind: selectorKind, values: [selectorValue] }
    }
    if (selectorKind === 'between') {
      const followingNumbers = tokens
        .slice(index + 1, index + 4)
        .filter((item) => /^\d+(?:\.\d+)?$/.test(item))
        .map((item) => normalizeNumberText(item))
      if (followingNumbers.length >= 2) return { kind: 'between', values: followingNumbers.slice(0, 2) }
    }
  }
  return { kind: '', values: [] }
}

const slugContainsSideTokens = (tokens, sideSlug) => {
  const sideTokens = slugTokens(sideSlug)
  if (tokens.length <= 0 || sideTokens.length <= 0 || sideTokens.length > tokens.length) return false
  return tokens.some((_, startIndex) =>
    sideTokens.every((sideToken, sideIndex) => tokens[startIndex + sideIndex] === sideToken),
  )
}

const extractHlSideSlugs = (tokens, candidates) => {
  const matchedSideSlugs = Array.from(new Set(candidates.map((row) => row.side_slug).filter(Boolean)))
    .map((sideSlug) => ({ sideSlug, tokenCount: slugTokens(sideSlug).length }))
    .filter((item) => item.tokenCount > 0 && slugContainsSideTokens(tokens, item.sideSlug))
  if (matchedSideSlugs.length <= 0) return []
  const maxTokenCount = Math.max(...matchedSideSlugs.map((item) => item.tokenCount))
  return matchedSideSlugs.filter((item) => item.tokenCount === maxTokenCount).map((item) => item.sideSlug)
}

const extractHlQueryFeatures = (slug, candidates) => {
  const tokens = slugTokens(slug)
  const tokenSet = new Set(tokens)
  const selector = extractHlSelector(tokens)
  let className = ''
  if (tokenSet.has('price') && tokenSet.has('range')) className = 'priceBucket'
  else if (tokenSet.has('price') && tokenSet.has('binary')) className = 'priceBinary'
  const underlying = Array.from(new Set(candidates.map((row) => row.underlying).filter(Boolean)))
    .sort((left, right) => right.length - left.length)
    .find((item) => tokenSet.has(slugifyHyperliquidOutcomeText(item))) || ''
  return {
    slug,
    tokens,
    className,
    underlying,
    expirySuffix: extractHlExpirySuffix(tokens),
    selectorKind: selector.kind,
    selectorValues: selector.values,
    sideSlugs: extractHlSideSlugs(tokens, candidates),
  }
}

const hlSelectorValuesMatch = (query, candidate) => {
  const queryValues = normalizeArray(query.selectorValues)
  const candidateValues = normalizeArray(candidate.selector_values)
  const candidateValueVariants = normalizeArray(candidate.selector_value_variants)
  if (queryValues.length <= 0 || candidateValues.length !== queryValues.length) return false
  return queryValues.every((queryValue, index) => {
    const queryVariants = buildHlNumberVariants(queryValue)
    const candidateVariants = normalizeArray(candidateValueVariants[index]).length > 0
      ? normalizeArray(candidateValueVariants[index])
      : buildHlNumberVariants(candidateValues[index])
    return queryVariants.some((variant) => candidateVariants.includes(variant))
  })
}

const hlSelectorMatches = (query, candidate) => {
  if (!hlSelectorValuesMatch(query, candidate)) return false
  if (candidate.selector_kind === query.selectorKind) return true
  return candidate.selector_kind === 'target' && ['above', 'below', 'exactly'].includes(query.selectorKind)
}

const hlCandidatePassesHardFilters = (query, candidate) => {
  if (query.className && candidate.class_name !== query.className) return false
  if (query.underlying && candidate.underlying !== query.underlying) return false
  if (query.expirySuffix && !normalizeText(candidate.expiry).endsWith(query.expirySuffix)) return false
  if (query.selectorKind && !hlSelectorMatches(query, candidate)) return false
  if (query.sideSlugs.length > 0 && !query.sideSlugs.includes(candidate.side_slug)) return false
  return true
}

const hasMeaningfulHlHardFilter = (query) =>
  Boolean(query.className || query.underlying || query.expirySuffix || query.selectorKind)

const scoreHlCandidate = (query, candidate) => {
  const queryTokenSet = new Set(query.tokens)
  const candidateTokenSet = new Set(normalizeArray(candidate.search_tokens))
  if (queryTokenSet.size <= 0 || candidateTokenSet.size <= 0) return 0
  const intersectionCount = Array.from(queryTokenSet).filter((token) => candidateTokenSet.has(token)).length
  const unionCount = new Set([...queryTokenSet, ...candidateTokenSet]).size
  const jaccardScore = unionCount ? intersectionCount / unionCount : 0
  const sequenceScore = stringSimilarity(query.slug, candidate.search_slug)
  let score = jaccardScore * 0.55 + sequenceScore * 0.25
  if (query.className && candidate.class_name === query.className) score += 0.04
  if (query.underlying && candidate.underlying === query.underlying) score += 0.06
  if (query.expirySuffix && normalizeText(candidate.expiry).endsWith(query.expirySuffix)) score += 0.05
  if (query.selectorKind && hlSelectorMatches(query, candidate)) {
    score += candidate.selector_kind === query.selectorKind ? 0.08 : 0.1
  } else if (
    query.selectorValues.length > 0 &&
    query.selectorValues.every((value) => candidateTokenSet.has(slugifyHyperliquidOutcomeText(value)))
  ) {
    score += 0.06
  }
  if (query.sideSlugs.length > 0 && query.sideSlugs.includes(candidate.side_slug)) score += 0.07
  if (query.sideSlugs.length > 0 && !query.sideSlugs.includes(candidate.side_slug)) score -= 0.12
  return Math.max(0, Math.min(1, score))
}

const expandHyperliquidRowsByUnits = (matchedRows, rows) => {
  const unitKeys = new Set(matchedRows.map((row) => row._hl_unit_key).filter(Boolean))
  if (unitKeys.size <= 0) return []
  return rows.filter((row) => unitKeys.has(row._hl_unit_key))
}

const buildHyperliquidHighlightedRawAssetIds = (query, matchedRows) => {
  if (!query?.sideSlugs?.length) return []
  return matchedRows
    .filter((row) => query.sideSlugs.includes(row.side_slug))
    .map((row) => normalizeText(row.raw_asset_id))
    .filter(Boolean)
}

export const buildHyperliquidMarketTitle = (rows) => {
  const sourceRow = normalizeArray(rows)[0]
  if (!sourceRow) return ''
  const labelParts = [normalizeText(sourceRow.market_group_label), normalizeText(sourceRow.market_option_label)]
    .filter(Boolean)
    .filter((item, index, items) => items.indexOf(item) === index)
  return labelParts.join(' ') || normalizeText(sourceRow.market_label_display)
}

export const matchHyperliquidRowsFromInput = ({
  rawValue,
  rows,
  environment = '',
  t = (key) => key,
} = {}) => {
  const candidates = normalizeArray(rows)
  const parsedInput = parseHyperliquidIdentifierInput(rawValue)
  if (parsedInput.environment && environment && parsedInput.environment !== environment) {
    return {
      rows: [],
      error: t('ui.app.text.utility_tool_pm_token_parser_hl_env_mismatch'),
      rawAssetId: parsedInput.rawAssetId,
      highlightedRawAssetIds: [],
      parsedInput,
    }
  }
  if (parsedInput.rawAssetId) {
    const exactRow = candidates.find((row) => normalizeText(row.raw_asset_id) === parsedInput.rawAssetId)
    return {
      rows: exactRow ? expandHyperliquidRowsByUnits([exactRow], candidates) : [],
      error: '',
      rawAssetId: parsedInput.rawAssetId,
      highlightedRawAssetIds: exactRow ? [parsedInput.rawAssetId] : [],
      parsedInput,
    }
  }
  if (!parsedInput.slug) return { rows: [], error: '', rawAssetId: '', highlightedRawAssetIds: [], parsedInput }
  const query = extractHlQueryFeatures(parsedInput.slug, candidates)
  const hardMatches = candidates.filter((candidate) => hlCandidatePassesHardFilters(query, candidate))
  if (hardMatches.length > 0 && hasMeaningfulHlHardFilter(query)) {
    return {
      rows: expandHyperliquidRowsByUnits(hardMatches, candidates),
      error: '',
      rawAssetId: '',
      highlightedRawAssetIds: buildHyperliquidHighlightedRawAssetIds(query, hardMatches),
      parsedInput,
    }
  }
  const scored = candidates
    .map((candidate) => ({ candidate, score: scoreHlCandidate(query, candidate) }))
    .sort((left, right) => right.score - left.score)
  if (scored.length <= 0 || scored[0].score < 0.58) {
    return { rows: [], error: '', rawAssetId: '', highlightedRawAssetIds: [], parsedInput }
  }
  const topScore = scored[0].score
  const selectedRows = scored
    .slice(0, 8)
    .filter((item) => item.score >= Math.max(0.58, topScore - 0.04))
    .map((item) => item.candidate)
  return {
    rows: expandHyperliquidRowsByUnits(selectedRows, candidates),
    error: '',
    rawAssetId: '',
    highlightedRawAssetIds: buildHyperliquidHighlightedRawAssetIds(query, selectedRows),
    parsedInput,
  }
}

export const normalizeHyperliquidPickerOptions = (rows = []) =>
  normalizeArray(rows).map((row) => ({
    ...row,
    provider_id: 'hyperliquid',
    providerId: 'hyperliquid',
    exchange: 'hyperliquid',
    token_id: normalizeText(row.token_id || row.raw_asset_id),
    selected_token_id: normalizeText(row.token_id || row.raw_asset_id),
    raw_asset_id: normalizeText(row.raw_asset_id || row.token_id),
    outcome_index: Number(row.outcome_index ?? row.side_index ?? 0),
    outcomeSide: normalizeHyperliquidOutcomeSideForSubmit(row),
    outcome_side: normalizeHyperliquidOutcomeSideForSubmit(row),
    market_question: normalizeText(row.market_question || row.market_label_display),
    event_title: normalizeText(row.event_title || row.market_label_display),
  }))

export const resolveHyperliquidEnvironmentFromInput = (rawValue) => {
  const parsed = parseHyperliquidIdentifierInput(rawValue)
  return parsed.environment || ''
}

