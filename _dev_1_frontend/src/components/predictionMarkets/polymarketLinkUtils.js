const POLYMARKET_HOST_RE = /(^|\.)polymarket\.com$/i
const POLYMARKET_TOKEN_ID_RE = /^\d{20,}$/

const normalizeRawText = (value) => String(value ?? '').trim()

export const normalizePolymarketLink = (value) => {
  const rawText = normalizeRawText(value)
  if (!rawText) return ''

  try {
    const url = new URL(rawText)
    if (!/^https?:$/i.test(url.protocol)) return ''
    if (!POLYMARKET_HOST_RE.test(url.hostname)) return ''
    return url.toString()
  } catch {
    return ''
  }
}

export const isPolymarketLink = (value) => normalizePolymarketLink(value) !== ''

export const isPolymarketTokenId = (value) => POLYMARKET_TOKEN_ID_RE.test(normalizeRawText(value))

export const getPolymarketIdentifierMode = (value) => {
  const rawText = normalizeRawText(value)
  if (!rawText) return ''
  if (POLYMARKET_TOKEN_ID_RE.test(rawText)) return 'TOKEN_ID'
  if (normalizePolymarketLink(rawText)) return 'URL'
  return ''
}

export const normalizePolymarketMarketInput = (value) => {
  const rawText = normalizeRawText(value)
  if (!rawText) return ''
  if (POLYMARKET_TOKEN_ID_RE.test(rawText)) return rawText
  const normalizedLink = normalizePolymarketLink(rawText)
  if (normalizedLink) return normalizedLink
  return ''
}

export const isPolymarketMarketInput = (value) => normalizePolymarketMarketInput(value) !== ''

export const formatPolymarketLinkDisplayText = (value) => {
  const normalizedLink = normalizePolymarketLink(value)
  if (!normalizedLink) return ''

  const hashIndex = normalizedLink.indexOf('#')
  const linkWithoutHash = hashIndex >= 0 ? normalizedLink.slice(0, hashIndex) : normalizedLink
  const lastSlashIndex = linkWithoutHash.lastIndexOf('/')
  const lastQuestionIndex = linkWithoutHash.lastIndexOf('?')

  if (lastSlashIndex < 0) return ''

  const rawSegment =
    lastQuestionIndex > lastSlashIndex
      ? linkWithoutHash.slice(lastSlashIndex + 1, lastQuestionIndex)
      : linkWithoutHash.slice(lastSlashIndex + 1)

  if (!rawSegment) return ''

  let decodedSegment = rawSegment
  try {
    decodedSegment = decodeURIComponent(rawSegment)
  } catch {
    decodedSegment = rawSegment
  }

  const normalizedSegment = decodedSegment
    .replace(/-/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase()

  if (!normalizedSegment) return ''

  return lastQuestionIndex > lastSlashIndex ? `${normalizedSegment} ?` : normalizedSegment
}

const formatPolymarketUrlDisplayText = (value, fallback = '--') => {
  const rawText = normalizeRawText(value)
  if (!rawText) return fallback

  const hashIndex = rawText.indexOf('#')
  const textWithoutHash = hashIndex >= 0 ? rawText.slice(0, hashIndex) : rawText
  const questionIndex = textWithoutHash.indexOf('?')
  const textWithoutQuery =
    questionIndex >= 0 ? textWithoutHash.slice(0, questionIndex) : textWithoutHash

  const eventPathIndex = textWithoutQuery.indexOf('/event/')
  const pathText =
    eventPathIndex >= 0
      ? textWithoutQuery.slice(eventPathIndex + '/event/'.length)
      : textWithoutQuery.replace(/^https?:\/\/[^/]+\/?/i, '')

  const normalizedText = String(pathText || '')
    .replace(/-/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase()

  if (!normalizedText) return fallback
  return questionIndex >= 0 ? `${normalizedText}?` : normalizedText
}

export const formatPolymarketSpecificMarketText = (
  rawIdentifier,
  marketLabelDisplay,
  fallback = '--',
) => {
  const identifierMode = getPolymarketIdentifierMode(rawIdentifier)
  const marketLabelText = String(marketLabelDisplay ?? '').trim()

  if (identifierMode === 'TOKEN_ID') {
    return marketLabelText || fallback
  }

  if (identifierMode === 'URL') {
    return formatPolymarketUrlDisplayText(rawIdentifier, fallback)
  }

  return marketLabelText || formatPolymarketLinkDisplayText(rawIdentifier) || fallback
}

export const formatPolymarketCentsText = (
  value,
  { includeUnit = true, unit = '¢', fallback = '--' } = {},
) => {
  const numericValue = Number.parseFloat(String(value ?? '').trim())
  if (!Number.isFinite(numericValue)) return fallback

  const centsValue = Number((numericValue * 100).toFixed(6))
  if (!Number.isFinite(centsValue)) return fallback

  const centsText = String(centsValue)
    .replace(/\.0+$/, '')
    .replace(/(\.\d*?)0+$/, '$1')
    .replace(/\.$/, '')

  return includeUnit ? `${centsText} ${unit}` : centsText
}

export const splitPolymarketCentsText = (value, { unit = '¢', fallback = '--' } = {}) => {
  const formatted = formatPolymarketCentsText(value, { includeUnit: false, fallback })
  if (formatted === fallback) {
    return { amount: fallback, suffix: '' }
  }
  return { amount: formatted, suffix: unit }
}
