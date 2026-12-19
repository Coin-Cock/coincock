export const normalizeCompositeFormulaDisplay = (rawValue) =>
  String(rawValue || '')
    .replace(/（/g, '(')
    .replace(/）/g, ')')
    .replace(/！/g, '!')
    .replace(/\[ID:([0-9a-z]{5})\]/g, '[$1]')
    .trim()

export const buildCompositeShortIdLookup = (metaMap = {}) => {
  const lookup = new Map()

  Object.values(metaMap || {}).forEach((meta) => {
    const shortId = String(meta?.shortId || '')
      .trim()
      .toLowerCase()
    const taskId = String(meta?.taskId || '').trim()
    if (!shortId || !taskId) return
    lookup.set(shortId, taskId)
  })

  return { lookup }
}

export const parseCompositeFormulaInput = (
  rawValue,
  {
    lookup,
    unavailableMessage = (shortId) => String(shortId || ''),
  } = {},
) => {
  const sourceText = normalizeCompositeFormulaDisplay(rawValue)
  const tokens = []
  let refs = []
  let lastIndex = 0
  const regex = /\[([0-9a-z]{5})\]/g
  let match

  while ((match = regex.exec(sourceText)) !== null) {
    const shortId = String(match[1] || '')
      .trim()
      .toLowerCase()
    const taskId = lookup?.get(shortId)
    if (!taskId) {
      return {
        error: unavailableMessage(match[1]),
      }
    }

    const prefixText = sourceText.slice(lastIndex, match.index)
    if (prefixText) {
      tokens.push({ type: 'TEXT', value: prefixText })
    }
    tokens.push({ type: 'REF', taskId })
    refs.push(taskId)
    lastIndex = match.index + match[0].length
  }

  const tailText = sourceText.slice(lastIndex)
  if (tailText) {
    tokens.push({ type: 'TEXT', value: tailText })
  }

  refs = Array.from(new Set(refs))
  return { text: sourceText, tokens, refs, lookup }
}

export const normalizeCompositeArithmeticExpressionForEval = (expression) => {
  const sourceText = String(expression || '')
  const normalizedParts = []
  let absDepth = 0
  let prevTokenType = 'START'

  const canOpenAbsolute = () =>
    ['START', 'OPERATOR', 'OPEN_PAREN', 'OPEN_ABS'].includes(prevTokenType)

  for (const char of sourceText) {
    if (/\s/.test(char)) {
      normalizedParts.push(char)
      continue
    }
    if (/[0-9.]/.test(char)) {
      normalizedParts.push(char)
      prevTokenType = 'OPERAND'
      continue
    }
    if (char === '|') {
      if (canOpenAbsolute()) {
        normalizedParts.push('Math.abs(')
        absDepth += 1
        prevTokenType = 'OPEN_ABS'
      } else {
        if (absDepth <= 0) {
          throw new Error('arith-abs-close')
        }
        normalizedParts.push(')')
        absDepth -= 1
        prevTokenType = 'CLOSE_ABS'
      }
      continue
    }
    if (char === '(') {
      normalizedParts.push(char)
      prevTokenType = 'OPEN_PAREN'
      continue
    }
    if (char === ')') {
      normalizedParts.push(char)
      prevTokenType = 'CLOSE_PAREN'
      continue
    }
    if (['+', '-', '*', '/', '^'].includes(char)) {
      normalizedParts.push(char === '^' ? '**' : char)
      prevTokenType = 'OPERATOR'
      continue
    }
    throw new Error('arith-char')
  }

  if (absDepth > 0) {
    throw new Error('arith-abs-open')
  }

  return normalizedParts.join('')
}
