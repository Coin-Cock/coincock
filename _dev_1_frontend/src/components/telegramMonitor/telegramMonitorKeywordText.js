export const TELEGRAM_MONITOR_KEYWORD_EMPTY_ROW_ID = '__telegram-monitor-keyword-empty-row__'

const normalizeLineBreaks = (value) => String(value ?? '').replace(/\r\n?/g, '\n')

export const parseTelegramMonitorKeywordExpressionTerms = (expression) => {
  const terms = []
  let current = ''
  const text = String(expression || '')
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index]
    const nextChar = text[index + 1]
    if (char === '\\' && nextChar === '+') {
      current += '+'
      index += 1
      continue
    }
    if (char === '+') {
      const term = current.trim()
      if (term) terms.push(term)
      current = ''
      continue
    }
    current += char
  }
  const tail = current.trim()
  if (tail) terms.push(tail)
  return terms
}

const escapeTelegramMonitorKeywordExpressionTerm = (term) =>
  String(term || '').replace(/\+/g, '\\+')

const TELEGRAM_MONITOR_KEYWORD_ESCAPABLE_OPERATORS = new Set(['+', ',', '，'])
const TELEGRAM_MONITOR_KEYWORD_OPERATOR_CHARS = new Set(['+', ',', '，'])

const pushTelegramMonitorKeywordInputSegment = (segments, type, text) => {
  if (!text) return
  const previous = segments[segments.length - 1]
  if (previous?.type === type) {
    previous.text += text
    return
  }
  segments.push({ type, text })
}

export const buildTelegramMonitorKeywordInputSegments = (value) => {
  const segments = []
  const text = normalizeLineBreaks(value)
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index]
    const nextChar = text[index + 1]
    if (char === '\\' && TELEGRAM_MONITOR_KEYWORD_ESCAPABLE_OPERATORS.has(nextChar)) {
      pushTelegramMonitorKeywordInputSegment(segments, 'text', `${char}${nextChar}`)
      index += 1
      continue
    }
    if (TELEGRAM_MONITOR_KEYWORD_OPERATOR_CHARS.has(char)) {
      pushTelegramMonitorKeywordInputSegment(segments, 'operator', char)
      continue
    }
    pushTelegramMonitorKeywordInputSegment(segments, 'text', char)
  }
  return segments
}

export const normalizeTelegramMonitorKeywordExpression = (expression) =>
  parseTelegramMonitorKeywordExpressionTerms(expression)
    .map(escapeTelegramMonitorKeywordExpressionTerm)
    .join('+')

export const displayTelegramMonitorKeywordExpression = (expression) =>
  parseTelegramMonitorKeywordExpressionTerms(expression).join('+')

export const parseTelegramMonitorKeywordText = (value) => {
  const rows = normalizeLineBreaks(value).split('\n')
  return rows.map((row) => {
    const fields = []
    let current = ''
    for (let index = 0; index < row.length; index += 1) {
      const char = row[index]
      const nextChar = row[index + 1]
      if (char === '\\' && nextChar === ',') {
        current += ','
        index += 1
        continue
      }
      if (char === '\\' && nextChar === '，') {
        current += '，'
        index += 1
        continue
      }
      if (char === ',' || char === '，') {
        const field = normalizeTelegramMonitorKeywordExpression(current)
        if (field) fields.push(field)
        current = ''
        continue
      }
      current += char
    }
    const tail = normalizeTelegramMonitorKeywordExpression(current)
    if (tail) fields.push(tail)
    return fields
  })
}

export const flattenTelegramMonitorKeywordRows = (rows) =>
  (Array.isArray(rows) ? rows : []).flatMap((row) => (Array.isArray(row) ? row : []))

const escapeTelegramMonitorKeywordField = (field) =>
  String(field || '')
    .replace(/,/g, '\\,')
    .replace(/，/g, '\\，')

const buildTelegramMonitorKeywordChipSegments = (field) => {
  const terms = parseTelegramMonitorKeywordExpressionTerms(field)
  if (!terms.length) return [{ type: 'text', text: '' }]
  return terms.flatMap((term, index) => {
    const segments = []
    if (index > 0) {
      segments.push({ type: 'operator', text: '+' })
    }
    segments.push({ type: 'text', text: term })
    return segments
  })
}

export const buildTelegramMonitorKeywordText = (rows) =>
  (Array.isArray(rows) ? rows : [])
    .map((row) => {
      const fields = Array.isArray(row) ? row.map((field) => String(field || '').trim()).filter(Boolean) : []
      return fields.length ? `${fields.map(escapeTelegramMonitorKeywordField).join(',')},` : ''
    })
    .join('\n')

export const mergeTelegramMonitorKeywordRows = (existingRows, inputText) => {
  const nextRows = (Array.isArray(existingRows) ? existingRows : []).map((row) =>
    Array.isArray(row) ? [...row] : [],
  )
  const seen = new Set(flattenTelegramMonitorKeywordRows(nextRows))
  const incomingRows = parseTelegramMonitorKeywordText(inputText)
  const pendingRows = []

  incomingRows.forEach((row) => {
    if (!row.length) {
      pendingRows.push([])
      return
    }
    const freshFields = row.filter((field) => {
      if (seen.has(field)) return false
      seen.add(field)
      return true
    })
    if (freshFields.length) {
      nextRows.push(...pendingRows, freshFields)
      pendingRows.length = 0
    }
  })

  return nextRows
}

export const buildTelegramMonitorKeywordChipRows = (rows) =>
  (Array.isArray(rows) ? rows : []).map((row, rowIndex) => {
    const fields = Array.isArray(row) ? row : []
    if (!fields.length) {
      return [
        {
          id: `${TELEGRAM_MONITOR_KEYWORD_EMPTY_ROW_ID}-${rowIndex}`,
          text: '',
          empty: true,
        },
      ]
    }
    return fields.map((field) => ({
      id: `${rowIndex}-${field}`,
      text: field,
      displayText: displayTelegramMonitorKeywordExpression(field),
      segments: buildTelegramMonitorKeywordChipSegments(field),
      empty: false,
    }))
  })

export const buildTelegramMonitorMixedKeywordChipRows = (blacklistRows, whitelistRows) => {
  const safeBlacklistRows = Array.isArray(blacklistRows) ? blacklistRows : []
  const safeWhitelistRows = Array.isArray(whitelistRows) ? whitelistRows : []
  const rowCount = Math.max(safeBlacklistRows.length, safeWhitelistRows.length)
  return Array.from({ length: rowCount }, (_, rowIndex) => {
    const blacklistChips = buildTelegramMonitorKeywordChipRows([safeBlacklistRows[rowIndex] || []])[0]
      .filter((chip) => !chip.empty)
      .map((chip) => ({ ...chip, id: `blacklist-${chip.id}`, type: 'blacklist' }))
    const whitelistChips = buildTelegramMonitorKeywordChipRows([safeWhitelistRows[rowIndex] || []])[0]
      .filter((chip) => !chip.empty)
      .map((chip) => ({ ...chip, id: `whitelist-${chip.id}`, type: 'whitelist' }))
    const chips = [...blacklistChips, ...whitelistChips]
    if (!chips.length) {
      return [
        {
          id: `${TELEGRAM_MONITOR_KEYWORD_EMPTY_ROW_ID}-${rowIndex}`,
          text: '',
          type: '',
          empty: true,
        },
      ]
    }
    return chips
  })
}

export const removeTelegramMonitorKeywordField = (rows, field) =>
  (Array.isArray(rows) ? rows : [])
    .map((row) => (Array.isArray(row) ? row.filter((item) => item !== field) : []))
