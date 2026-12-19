export const formatAlertVolumeTimeframeText = (timeframe) => {
  const normalized = String(timeframe ?? '')
    .trim()
    .toLowerCase()
  if (!normalized) return ''
  if (normalized.endsWith('m')) return `${normalized.slice(0, -1)}min`
  return normalized
}
