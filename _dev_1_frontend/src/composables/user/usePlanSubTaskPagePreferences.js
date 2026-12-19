import { ref } from 'vue'

export const PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_DEFAULT = 'remember_last_per_plan'
export const PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_REMEMBER_LAST = 'remember_last_per_plan'
export const PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_OPTIONS = Object.freeze([
  'chase',
  'limit_in_exchange',
  'ladder',
  'cond',
  'trail',
  'btd',
  'closeall',
  PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_REMEMBER_LAST,
])

const PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_STORAGE_KEY = 'trade_plan_sub_task_default_config_page'
const PLAN_LAST_CONFIRMED_SUB_TASK_PAGE_MAP_STORAGE_KEY =
  'trade_plan_last_confirmed_sub_task_page_map_by_tray'

const normalizePlanSubTaskDefaultConfigPage = (value) => {
  const normalizedValue = String(value || '')
    .trim()
    .toLowerCase()
  return PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_OPTIONS.includes(normalizedValue)
    ? normalizedValue
    : PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_DEFAULT
}

const normalizeStrategyName = (value) =>
  String(value || '')
    .trim()
    .toLowerCase()

const normalizeTrayKind = (value) =>
  String(value || '')
    .trim()
    .toLowerCase()

const buildPlanTrayMemoryKey = (planScopeKey, trayKind) => {
  const normalizedPlanScopeKey = String(planScopeKey || '').trim()
  const normalizedTrayKind = normalizeTrayKind(trayKind)
  if (!normalizedPlanScopeKey || !normalizedTrayKind) return ''
  return `${normalizedPlanScopeKey}::${normalizedTrayKind}`
}

const readStoredPlanSubTaskDefaultConfigPage = () => {
  if (typeof localStorage === 'undefined') return PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_DEFAULT

  try {
    return normalizePlanSubTaskDefaultConfigPage(
      localStorage.getItem(PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_STORAGE_KEY),
    )
  } catch {
    return PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_DEFAULT
  }
}

const readStoredPlanLastConfirmedSubTaskPageMap = () => {
  if (typeof localStorage === 'undefined') return {}

  try {
    const rawValue = localStorage.getItem(PLAN_LAST_CONFIRMED_SUB_TASK_PAGE_MAP_STORAGE_KEY)
    if (!rawValue) return {}

    const parsedValue = JSON.parse(rawValue)
    if (!parsedValue || typeof parsedValue !== 'object' || Array.isArray(parsedValue)) return {}

    const nextMap = {}
    Object.entries(parsedValue).forEach(([memoryKey, strategyName]) => {
      const normalizedMemoryKey = String(memoryKey || '').trim()
      const normalizedStrategyName = normalizeStrategyName(strategyName)
      if (!normalizedMemoryKey || !normalizedStrategyName) return
      nextMap[normalizedMemoryKey] = normalizedStrategyName
    })
    return nextMap
  } catch {
    return {}
  }
}

const persistPlanSubTaskDefaultConfigPage = (value) => {
  if (typeof localStorage === 'undefined') return

  try {
    localStorage.setItem(PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_STORAGE_KEY, value)
  } catch {
    // ignore
  }
}

const persistPlanLastConfirmedSubTaskPageMap = (value) => {
  if (typeof localStorage === 'undefined') return

  try {
    if (!value || Object.keys(value).length === 0) {
      localStorage.removeItem(PLAN_LAST_CONFIRMED_SUB_TASK_PAGE_MAP_STORAGE_KEY)
      return
    }

    localStorage.setItem(
      PLAN_LAST_CONFIRMED_SUB_TASK_PAGE_MAP_STORAGE_KEY,
      JSON.stringify(value),
    )
  } catch {
    // ignore
  }
}

const planSubTaskDefaultConfigPage = ref(readStoredPlanSubTaskDefaultConfigPage())
const planLastConfirmedSubTaskPageMap = ref(readStoredPlanLastConfirmedSubTaskPageMap())

const setPlanSubTaskDefaultConfigPage = (value) => {
  const normalizedValue = normalizePlanSubTaskDefaultConfigPage(value)
  planSubTaskDefaultConfigPage.value = normalizedValue
  persistPlanSubTaskDefaultConfigPage(normalizedValue)
}

const rememberPlanLastConfirmedSubTaskPage = (planScopeKey, trayKind, strategyName) => {
  const memoryKey = buildPlanTrayMemoryKey(planScopeKey, trayKind)
  const normalizedStrategyName = normalizeStrategyName(strategyName)

  if (!memoryKey || !normalizedStrategyName || normalizedStrategyName === 'placeholder') {
    return
  }

  if (planLastConfirmedSubTaskPageMap.value[memoryKey] === normalizedStrategyName) return

  const nextMap = {
    ...planLastConfirmedSubTaskPageMap.value,
    [memoryKey]: normalizedStrategyName,
  }
  planLastConfirmedSubTaskPageMap.value = nextMap
  persistPlanLastConfirmedSubTaskPageMap(nextMap)
}

const migratePlanLastConfirmedSubTaskPage = (fromPlanId, toPlanId) => {
  const normalizedFromPlanId = String(fromPlanId || '').trim()
  const normalizedToPlanId = String(toPlanId || '').trim()

  if (!normalizedFromPlanId || !normalizedToPlanId || normalizedFromPlanId === normalizedToPlanId) {
    return
  }

  const nextMap = { ...planLastConfirmedSubTaskPageMap.value }
  let changed = false

  Object.entries(planLastConfirmedSubTaskPageMap.value).forEach(([memoryKey, strategyName]) => {
    const keyText = String(memoryKey || '').trim()
    if (!keyText.startsWith(`${normalizedFromPlanId}::`)) return

    const trayKind = keyText.slice(`${normalizedFromPlanId}::`.length)
    const nextMemoryKey = buildPlanTrayMemoryKey(normalizedToPlanId, trayKind)
    if (!nextMemoryKey) return
    if (!nextMap[nextMemoryKey]) {
      nextMap[nextMemoryKey] = strategyName
    }
    delete nextMap[keyText]
    changed = true
  })

  if (!changed) {
    return
  }

  planLastConfirmedSubTaskPageMap.value = nextMap
  persistPlanLastConfirmedSubTaskPageMap(nextMap)
}

const resetPlanLastConfirmedSubTaskPageMap = () => {
  planLastConfirmedSubTaskPageMap.value = {}
  persistPlanLastConfirmedSubTaskPageMap({})
}

const resolvePlanSubTaskDefaultConfigPage = ({
  planScopeKey = '',
  trayKind = '',
  allowedStrategies = [],
  fallbackStrategy = '',
} = {}) => {
  const normalizedAllowedStrategies = (Array.isArray(allowedStrategies) ? allowedStrategies : [])
    .map((item) => normalizeStrategyName(item))
    .filter(Boolean)
  const allowedStrategySet = new Set(normalizedAllowedStrategies)
  const normalizedFallbackStrategy = normalizeStrategyName(fallbackStrategy)

  if (planSubTaskDefaultConfigPage.value === PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_REMEMBER_LAST) {
    const memoryKey = buildPlanTrayMemoryKey(planScopeKey, trayKind)
    const rememberedStrategy = planLastConfirmedSubTaskPageMap.value[memoryKey]
    if (rememberedStrategy && allowedStrategySet.has(rememberedStrategy)) {
      return rememberedStrategy
    }
  } else if (allowedStrategySet.has(planSubTaskDefaultConfigPage.value)) {
    return planSubTaskDefaultConfigPage.value
  }

  if (normalizedFallbackStrategy && allowedStrategySet.has(normalizedFallbackStrategy)) {
    return normalizedFallbackStrategy
  }

  return normalizedAllowedStrategies[0] || normalizedFallbackStrategy || 'chase'
}

export function usePlanSubTaskPagePreferences() {
  return {
    planSubTaskDefaultConfigPage,
    setPlanSubTaskDefaultConfigPage,
    rememberPlanLastConfirmedSubTaskPage,
    migratePlanLastConfirmedSubTaskPage,
    resetPlanLastConfirmedSubTaskPageMap,
    resolvePlanSubTaskDefaultConfigPage,
  }
}

export { normalizePlanSubTaskDefaultConfigPage }
