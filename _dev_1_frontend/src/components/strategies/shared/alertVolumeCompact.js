const ALERT_VOLUME_COMPACT_FACTORS = Object.freeze({
  K: 1e3,
  M: 1e6,
  B: 1e9,
})

export const ALERT_VOLUME_COMPACT_UNITS = Object.freeze(['K', 'M', 'B'])

const parseFiniteVolume = (value) => {
  const numeric = Number.parseFloat(value)
  return Number.isFinite(numeric) ? numeric : null
}

export const normalizeAlertVolumeCompactUnit = (value, fallback = 'K') => {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
  return ALERT_VOLUME_COMPACT_UNITS.includes(normalized) ? normalized : fallback
}

export const cycleAlertVolumeCompactUnit = (value) => {
  const normalized = normalizeAlertVolumeCompactUnit(value, ALERT_VOLUME_COMPACT_UNITS[0])
  const currentIndex = ALERT_VOLUME_COMPACT_UNITS.indexOf(normalized)
  return ALERT_VOLUME_COMPACT_UNITS[(currentIndex + 1) % ALERT_VOLUME_COMPACT_UNITS.length]
}

export const getAlertVolumeCompactUnitFactor = (unit) =>
  ALERT_VOLUME_COMPACT_FACTORS[normalizeAlertVolumeCompactUnit(unit, 'K')]

export const expandAlertCompactVolumeValue = (value, unit) => {
  const numeric = parseFiniteVolume(value)
  if (numeric === null) return null
  return numeric * getAlertVolumeCompactUnitFactor(unit)
}

export const formatAlertCompactVolumeNumberOnly = (
  value,
  unit,
  { fractionDigits = 3, fallback = '--' } = {},
) => {
  const numeric = parseFiniteVolume(value)
  if (numeric === null) return fallback
  const normalizedUnit = normalizeAlertVolumeCompactUnit(unit, 'K')
  const factor = ALERT_VOLUME_COMPACT_FACTORS[normalizedUnit]
  return (numeric / factor).toFixed(fractionDigits)
}

export const formatAlertCompactVolumeByUnit = (value, unit, options = {}) => {
  const numericText = formatAlertCompactVolumeNumberOnly(value, unit, options)
  if (numericText === options.fallback) return numericText
  return `${numericText}${normalizeAlertVolumeCompactUnit(unit, 'K')}`
}

export const pickAlertCompactVolumeUnit = (value, fallback = 'K') => {
  const numeric = parseFiniteVolume(value)
  if (numeric === null) return normalizeAlertVolumeCompactUnit(fallback, 'K')
  const absValue = Math.abs(numeric)
  if (absValue >= ALERT_VOLUME_COMPACT_FACTORS.B) return 'B'
  if (absValue >= ALERT_VOLUME_COMPACT_FACTORS.M) return 'M'
  return 'K'
}

export const formatAlertCompactVolumeAuto = (
  value,
  { fractionDigits = 3, fallback = '--', fallbackUnit = 'K' } = {},
) => {
  const numeric = parseFiniteVolume(value)
  if (numeric === null) return fallback
  const compactUnit = pickAlertCompactVolumeUnit(numeric, fallbackUnit)
  return formatAlertCompactVolumeByUnit(numeric, compactUnit, {
    fractionDigits,
    fallback,
  })
}
