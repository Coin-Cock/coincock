export const ALERT_COMPOSITE_LOGIC_EXPRESSION_PATTERN = /^(?:\s*(?:0|1|&&|\|\||!|\(|\))\s*)+$/

export const ALERT_FORMULA_OPERATOR_CHAR_MAP = Object.freeze({
  VOLATILITY: new Set(['(', ')', '+', '-', '*', '/', '^']),
  ARITHMETIC: new Set(['(', ')', '+', '-', '*', '/', '^', '|']),
  LOGIC: new Set(['(', ')', '&', '|', '!']),
})

export const buildAlertFormulaExampleSegments = (formula, operatorGroup = 'ARITHMETIC') => {
  const operatorChars =
    ALERT_FORMULA_OPERATOR_CHAR_MAP[operatorGroup] || ALERT_FORMULA_OPERATOR_CHAR_MAP.ARITHMETIC
  const segments = []
  let buffer = ''

  for (const char of String(formula || '')) {
    const isOperator = operatorChars.has(char)
    if (isOperator) {
      if (buffer) {
        segments.push({ text: buffer, isOperator: false })
        buffer = ''
      }
      segments.push({ text: char, isOperator: true })
      continue
    }
    buffer += char
  }

  if (buffer) {
    segments.push({ text: buffer, isOperator: false })
  }

  return segments
}
