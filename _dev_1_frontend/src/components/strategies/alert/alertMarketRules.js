import {
  ALERT_MARKET_TYPE_VALUES,
  ALERT_VOLUME_UNIT_LOCKED_MAP,
  ALERT_VOLUME_UNIT_OPTIONS_MAP,
} from './alertOptions'

export const normalizeAlertMarketType = (value, fallback = 'FUTURES') => {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
  return ALERT_MARKET_TYPE_VALUES.has(normalized) ? normalized : fallback
}

export const normalizeAlertVolumeUnit = (rawValue, fallback = 'BASE') => {
  const normalized = String(rawValue || '')
    .trim()
    .toUpperCase()
  return ['BASE', 'QUOTE', 'CONTRACT'].includes(normalized) ? normalized : fallback
}

export const getAlertMarketScopedKey = (exchangeId, currentMarketType) =>
  `${String(exchangeId || '')
    .trim()
    .toLowerCase()}|${String(currentMarketType || '')
    .trim()
    .toUpperCase()}`

export const getAvailableAlertVolumeUnits = (exchangeId, currentMarketType) => {
  const units = ALERT_VOLUME_UNIT_OPTIONS_MAP[getAlertMarketScopedKey(exchangeId, currentMarketType)]
  return Array.isArray(units) && units.length === 2 ? [...units] : ['BASE', 'QUOTE']
}

export const getLockedAlertVolumeUnit = (exchangeId, currentMarketType) =>
  ALERT_VOLUME_UNIT_LOCKED_MAP[getAlertMarketScopedKey(exchangeId, currentMarketType)] || ''

export const getAlertVolumeUnitStorageKey = (exchangeId, currentMarketType) =>
  `alert_volume_unit_${String(exchangeId || '')
    .trim()
    .toLowerCase()}_${String(currentMarketType || 'FUTURES')
    .trim()
    .toUpperCase()}`
