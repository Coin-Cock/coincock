import { ref } from 'vue'

export const AUTO_BUILD_RELAY_TREE_CARDS_DEFAULT = true

const AUTO_BUILD_RELAY_TREE_CARDS_STORAGE_KEY = 'trade_auto_build_relay_tree_cards'

const normalizeBooleanPreference = (value, fallback = AUTO_BUILD_RELAY_TREE_CARDS_DEFAULT) => {
  if (value === true || value === false) return value
  const normalized = String(value || '')
    .trim()
    .toLowerCase()
  if (['1', 'true', 'yes', 'y', 'on'].includes(normalized)) return true
  if (['0', 'false', 'no', 'n', 'off'].includes(normalized)) return false
  return fallback
}

const readStoredAutoBuildRelayTreeCardsEnabled = () => {
  if (typeof localStorage === 'undefined') return AUTO_BUILD_RELAY_TREE_CARDS_DEFAULT

  try {
    return normalizeBooleanPreference(
      localStorage.getItem(AUTO_BUILD_RELAY_TREE_CARDS_STORAGE_KEY),
    )
  } catch {
    return AUTO_BUILD_RELAY_TREE_CARDS_DEFAULT
  }
}

const persistAutoBuildRelayTreeCardsEnabled = (value) => {
  if (typeof localStorage === 'undefined') return

  try {
    localStorage.setItem(AUTO_BUILD_RELAY_TREE_CARDS_STORAGE_KEY, value ? '1' : '0')
  } catch {
    // ignore
  }
}

const autoBuildRelayTreeCardsEnabled = ref(readStoredAutoBuildRelayTreeCardsEnabled())

const setAutoBuildRelayTreeCardsEnabled = (value) => {
  const normalized = normalizeBooleanPreference(value)
  autoBuildRelayTreeCardsEnabled.value = normalized
  persistAutoBuildRelayTreeCardsEnabled(normalized)
}

export function usePlanTreeCardPreferences() {
  return {
    autoBuildRelayTreeCardsEnabled,
    setAutoBuildRelayTreeCardsEnabled,
  }
}

export { normalizeBooleanPreference as normalizePlanTreeCardBooleanPreference }
