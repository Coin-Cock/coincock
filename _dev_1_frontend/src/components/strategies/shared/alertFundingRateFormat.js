const normalizeFundingRatePercentText = (value) => {
  const normalizedValue = value === 0 ? 0 : value
  let text = normalizedValue.toLocaleString('en-US', {
    useGrouping: false,
    maximumFractionDigits: 20,
  })

  if (!text.includes('.')) return `${text}.00%`

  let [integerPart, decimalPart = ''] = text.split('.')
  decimalPart = decimalPart.replace(/0+$/, '')

  if (!decimalPart) decimalPart = '00'
  else if (decimalPart.length === 1) decimalPart = `${decimalPart}0`

  return `${integerPart}.${decimalPart}%`
}

export const formatAlertFundingRatePercent = (value, multiplier = 1) => {
  const numericValue = Number.parseFloat(value)
  if (!Number.isFinite(numericValue)) return '--'
  const percentValue = Number.parseFloat((numericValue * multiplier).toPrecision(15))
  return normalizeFundingRatePercentText(percentValue)
}
