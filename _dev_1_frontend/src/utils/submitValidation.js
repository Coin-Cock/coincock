export const parseSubmitNumber = (value) => {
  if (value === null || value === undefined) return Number.NaN
  if (typeof value === 'string' && value.trim() === '') return Number.NaN

  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : Number.NaN
}

export const isSubmitFiniteNumber = (value) => Number.isFinite(parseSubmitNumber(value))

export const isSubmitPositiveNumber = (value) => {
  const parsed = parseSubmitNumber(value)
  return Number.isFinite(parsed) && parsed > 0
}

export const isSubmitPositiveInteger = (value) => {
  const parsed = parseSubmitNumber(value)
  return Number.isInteger(parsed) && parsed > 0
}

export const resolveFirstSubmitBlockReason = (checks = []) => {
  for (const check of checks) {
    if (!check) continue
    if (check.when === false) continue
    if (check.valid) continue

    return typeof check.reason === 'function' ? check.reason() : String(check.reason || '')
  }
  return ''
}

export const alertSubmitBlockReason = (reason) => {
  const normalized = String(reason || '').trim()
  if (!normalized) return false
  alert(normalized)
  return true
}

export const isTradePairCompleteForConvenientQuoteMode = ({
  convenientQuoteUnitEnabled,
  symbol,
  quoteCurrency,
} = {}) => {
  if (!String(symbol ?? '').trim()) return false
  if (convenientQuoteUnitEnabled === false) {
    return Boolean(String(quoteCurrency ?? '').trim())
  }
  return true
}
