import { ref } from 'vue'
import { PLAN_TAB_DEFINITIONS } from '@/composables/user/useTradingPanelTabCustomNames'

export const PLAN_AUTO_START_ON_CREATE_PLAN_KEYS = Object.freeze(
  PLAN_TAB_DEFINITIONS.map((item) => item.key),
)

export const PLAN_AUTO_START_ON_CREATE_DEFAULT = Object.freeze([])

const PLAN_AUTO_START_ON_CREATE_STORAGE_KEY = 'trade_plan_auto_start_on_create_plan_keys'

const normalizePlanAutoStartOnCreatePlanKeys = (value, fallback = PLAN_AUTO_START_ON_CREATE_DEFAULT) => {
  const rawItems = Array.isArray(value) ? value : fallback
  const nextItems = []

  rawItems.forEach((item) => {
    const normalized = String(item || '')
      .trim()
      .toUpperCase()
    if (!PLAN_AUTO_START_ON_CREATE_PLAN_KEYS.includes(normalized)) return
    if (nextItems.includes(normalized)) return
    nextItems.push(normalized)
  })

  return nextItems
}

const readStoredPlanAutoStartOnCreatePlanKeys = () => {
  if (typeof localStorage === 'undefined') return [...PLAN_AUTO_START_ON_CREATE_DEFAULT]

  try {
    const rawValue = localStorage.getItem(PLAN_AUTO_START_ON_CREATE_STORAGE_KEY)
    if (!rawValue) return [...PLAN_AUTO_START_ON_CREATE_DEFAULT]
    return normalizePlanAutoStartOnCreatePlanKeys(JSON.parse(rawValue))
  } catch {
    return [...PLAN_AUTO_START_ON_CREATE_DEFAULT]
  }
}

const persistPlanAutoStartOnCreatePlanKeys = (value) => {
  if (typeof localStorage === 'undefined') return

  try {
    const normalized = normalizePlanAutoStartOnCreatePlanKeys(value)
    if (normalized.length <= 0) {
      localStorage.removeItem(PLAN_AUTO_START_ON_CREATE_STORAGE_KEY)
      return
    }
    localStorage.setItem(PLAN_AUTO_START_ON_CREATE_STORAGE_KEY, JSON.stringify(normalized))
  } catch {
    // ignore
  }
}

const planAutoStartOnCreatePlanKeys = ref(readStoredPlanAutoStartOnCreatePlanKeys())

const setPlanAutoStartOnCreatePlanKeys = (value) => {
  const normalized = normalizePlanAutoStartOnCreatePlanKeys(value)
  planAutoStartOnCreatePlanKeys.value = normalized
  persistPlanAutoStartOnCreatePlanKeys(normalized)
}

export function usePlanAutoStartOnCreatePreferences() {
  return {
    planAutoStartOnCreatePlanKeys,
    setPlanAutoStartOnCreatePlanKeys,
  }
}

export { normalizePlanAutoStartOnCreatePlanKeys }
