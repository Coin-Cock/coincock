const normalizeSignedZeroText = (text) => {
  if (/^[+-]?0(?:\.0+)?$/.test(text)) return '0'
  return text
}

const trimPlainNumberTrailingZeros = (text) => {
  const normalizedText = String(text ?? '')
  if (!normalizedText.includes('.')) return normalizeSignedZeroText(normalizedText)
  return normalizeSignedZeroText(normalizedText.replace(/0+$/, '').replace(/\.$/, ''))
}

const toPlainNumberText = (rawValue) => {
  if (rawValue === null || rawValue === undefined) return ''

  const text = String(rawValue).trim()
  if (!text) return ''
  if (!/[eE]/.test(text)) return text

  const lower = text.toLowerCase()
  const sign = lower.startsWith('-') ? '-' : ''
  const unsigned = sign ? lower.slice(1) : lower
  const [coefficient, exponentText] = unsigned.split('e')
  const exponent = Number.parseInt(exponentText, 10)
  if (!Number.isFinite(exponent)) return text

  const [integerPartRaw, fractionPartRaw = ''] = String(coefficient || '').split('.')
  const integerPart = integerPartRaw || '0'
  const fractionPart = fractionPartRaw || ''
  const digits = `${integerPart}${fractionPart}`.replace(/^0+(?=\d)/, '') || '0'

  if (exponent >= 0) {
    const integerLength = integerPart.length + exponent
    if (digits.length <= integerLength) {
      return `${sign}${digits}${'0'.repeat(integerLength - digits.length)}`
    }
    return `${sign}${digits.slice(0, integerLength)}.${digits.slice(integerLength)}`
  }

  const zeroCount = Math.max(0, Math.abs(exponent) - integerPart.length)
  const wholeCount = Math.max(0, integerPart.length + exponent)

  if (wholeCount > 0) {
    return `${sign}${digits.slice(0, wholeCount)}.${digits.slice(wholeCount)}`
  }

  return `${sign}0.${'0'.repeat(zeroCount)}${digits}`
}

const getFloatingArtifactFractionDigits = (plainNumberText) => {
  const unsignedText = String(plainNumberText || '').replace(/^[+-]/, '')
  const fractionPart = unsignedText.split('.')[1] || ''
  if (fractionPart.length < 12) return null

  const tailMatch = /(0{6,}|9{6,})\d{0,2}$/.exec(fractionPart)
  if (!tailMatch) return null

  return fractionPart.length - tailMatch[0].length
}

const sanitizeFloatingPointArtifactNumberText = (rawNumberText) => {
  const plainText = toPlainNumberText(rawNumberText)
  const fractionDigits = getFloatingArtifactFractionDigits(plainText)
  if (fractionDigits === null || fractionDigits > 100) return plainText

  const numericValue = Number(plainText)
  if (!Number.isFinite(numericValue)) return plainText

  const roundedText = trimPlainNumberTrailingZeros(numericValue.toFixed(fractionDigits))
  const roundedValue = Number(roundedText)
  const baseMagnitude = Math.max(Math.abs(numericValue), Math.abs(roundedValue), 1e-12)
  const tolerance = Number.EPSILON * baseMagnitude * 128

  if (Math.abs(numericValue - roundedValue) > tolerance) return plainText
  return roundedText
}

export const formatPlainNumberText = (rawValue) => toPlainNumberText(rawValue)

export const sanitizeFloatingPointArtifactText = (rawValue) => {
  if (rawValue === null || rawValue === undefined) return ''

  const text = String(rawValue)
  if (!/[.eE]/.test(text)) return text

  return text.replace(/[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/g, (match) => {
    if (!match.includes('.') && !/[eE]/.test(match)) return match
    return sanitizeFloatingPointArtifactNumberText(match)
  })
}
