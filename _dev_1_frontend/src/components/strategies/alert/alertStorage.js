import { PM_ALERT_MODE_VALUES, getAlertModeValues } from './alertOptions'

export const ALERT_PM_OUTCOME_SIDE_STORAGE_KEY = 'alert_pm_outcome_side'
export const ALERT_PM_IDENTIFIER_MODE_STORAGE_KEY = 'alert_pm_identifier_mode'

export const normalizeAlertMode = (
  rawValue,
  fallback = 'SINGLE',
  predictionMarketEnabled = true,
) => {
  const normalized = String(rawValue || '')
    .trim()
    .toUpperCase()
  if (normalized === 'PM_AVERAGE') return predictionMarketEnabled ? 'AVERAGE' : fallback
  if (!getAlertModeValues().has(normalized)) return fallback
  if (!predictionMarketEnabled && PM_ALERT_MODE_VALUES.has(normalized)) return fallback
  return normalized
}

export const readStoredAlertDefaultMode = (predictionMarketEnabled = true) => {
  if (typeof localStorage === 'undefined') return 'SINGLE'
  return normalizeAlertMode(localStorage.getItem('alert_mode_default'), 'SINGLE', predictionMarketEnabled)
}

export const normalizeAlertPmOutcomeSide = (rawValue) =>
  String(rawValue || '').trim().toUpperCase() === 'NO' ? 'NO' : 'YES'

export const readStoredAlertPmOutcomeSide = () => {
  const saved =
    typeof localStorage !== 'undefined' ? localStorage.getItem(ALERT_PM_OUTCOME_SIDE_STORAGE_KEY) : ''
  return normalizeAlertPmOutcomeSide(saved)
}

export const normalizeAlertPmIdentifierMode = (rawValue) =>
  ['TOKEN_ID', 'RAW_ASSET_ID'].includes(String(rawValue || '').trim().toUpperCase())
    ? String(rawValue || '').trim().toUpperCase()
    : 'URL'

export const readStoredAlertPmIdentifierMode = () => {
  const saved =
    typeof localStorage !== 'undefined'
      ? localStorage.getItem(ALERT_PM_IDENTIFIER_MODE_STORAGE_KEY)
      : ''
  return normalizeAlertPmIdentifierMode(saved)
}
