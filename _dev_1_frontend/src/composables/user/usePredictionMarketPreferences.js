import { computed, ref } from 'vue'

const PREDICTION_MARKET_ENABLED_STORAGE_KEY = 'trade_prediction_market_enabled'

export const normalizePredictionMarketEnabled = (value, fallback = false) => {
  if (value === true || value === false) return value

  const normalized = String(value || '')
    .trim()
    .toLowerCase()

  if (['1', 'true', 'yes', 'y', 'on'].includes(normalized)) return true
  if (['0', 'false', 'no', 'n', 'off'].includes(normalized)) return false
  return fallback
}

const readStoredPredictionMarketEnabled = () => {
  if (typeof localStorage === 'undefined') return false

  try {
    return normalizePredictionMarketEnabled(localStorage.getItem(PREDICTION_MARKET_ENABLED_STORAGE_KEY))
  } catch {
    return false
  }
}

const persistPredictionMarketEnabled = (value) => {
  if (typeof localStorage === 'undefined') return

  try {
    localStorage.setItem(PREDICTION_MARKET_ENABLED_STORAGE_KEY, value ? '1' : '0')
  } catch {
    // ignore
  }
}

const predictionMarketEnabled = ref(readStoredPredictionMarketEnabled())

const setPredictionMarketEnabled = (value) => {
  const normalized = normalizePredictionMarketEnabled(value)
  predictionMarketEnabled.value = normalized
  persistPredictionMarketEnabled(normalized)
}

const predictionMarketEnabledPreference = computed({
  get: () => predictionMarketEnabled.value,
  set: setPredictionMarketEnabled,
})

export function usePredictionMarketPreferences() {
  return {
    predictionMarketEnabled,
    predictionMarketEnabledPreference,
    setPredictionMarketEnabled,
  }
}

export { predictionMarketEnabled, predictionMarketEnabledPreference, setPredictionMarketEnabled }
