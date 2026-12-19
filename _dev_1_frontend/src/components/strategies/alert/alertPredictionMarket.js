import { splitPolymarketCentsText } from '@/components/predictionMarkets/polymarketLinkUtils'

export const getAlertPmPreviewValue = ({ calculatedPrice, previewHasValue, loadingDots }) => {
  if (calculatedPrice === null && !previewHasValue) return loadingDots
  const priceParts = splitPolymarketCentsText(calculatedPrice)
  return priceParts.amount
}

export const getAlertPmPreviewValueSuffix = ({ calculatedPrice, previewHasValue }) => {
  if (calculatedPrice === null && !previewHasValue) return ''
  const priceParts = splitPolymarketCentsText(calculatedPrice)
  if (priceParts.amount === '--') return ''
  return priceParts.suffix ? ` ${priceParts.suffix}` : ''
}

export const resolveAlertPmOutcomeLabels = ({ selectedOption, parsedOptions }) => {
  const fallback = { left: 'YES', right: 'NO' }
  const selected = selectedOption
  const options = Array.isArray(parsedOptions) ? parsedOptions : []
  if (!selected && options.length === 2) {
    const ordered = [...options].sort(
      (a, b) => Number(a?.outcome_index || 0) - Number(b?.outcome_index || 0),
    )
    return {
      left: String(ordered[0]?.outcome_label_display || 'YES').trim() || 'YES',
      right: String(ordered[1]?.outcome_label_display || 'NO').trim() || 'NO',
    }
  }
  if (!selected) return fallback

  const groupKey = String(
    selected.market_slug || selected.market_question || selected.market_label_display || '',
  )
    .trim()
    .toLowerCase()
  const groupItems = options.filter(
    (item) =>
      String(item?.market_slug || item?.market_question || item?.market_label_display || '')
        .trim()
        .toLowerCase() === groupKey,
  )
  if (groupItems.length >= 2) {
    const ordered = [...groupItems].sort(
      (a, b) => Number(a?.outcome_index || 0) - Number(b?.outcome_index || 0),
    )
    return {
      left: String(ordered[0]?.outcome_label_display || 'YES').trim() || 'YES',
      right: String(ordered[1]?.outcome_label_display || 'NO').trim() || 'NO',
    }
  }

  const selectedLabel =
    String(selected.outcome_label_display || selected.outcome_label_raw || 'YES').trim() || 'YES'
  return {
    left: Number(selected?.outcome_index ?? 0) === 0 ? selectedLabel : fallback.left,
    right: Number(selected?.outcome_index ?? 0) === 1 ? selectedLabel : fallback.right,
  }
}
