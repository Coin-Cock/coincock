import { ref } from 'vue'
import { PLAN_ID_MIGRATED_EVENT } from '@/composables/plan/usePlanStore'

export const CF_SWING_PLAN_KEYS = Object.freeze(['CFSWING01', 'CFSWING02'])
export const CF_SWING_PLAN_CREATION_DEFAULTS = Object.freeze({
  showClosedSlotsPlans: [...CF_SWING_PLAN_KEYS],
  autoCloseOrdersPlans: [...CF_SWING_PLAN_KEYS],
})

const CF_SWING_PLAN_CREATION_DEFAULTS_STORAGE_KEY = 'trade_cfswing_plan_creation_defaults'
const CF_SWING_PLAN_UI_STATE_STORAGE_KEY = 'trade_cfswing_plan_ui_state'
const CF_SWING_PLAN_TYPE_TO_KEY = Object.freeze({
  plan_both_CFswing01: 'CFSWING01',
  plan_both_CFswing02: 'CFSWING02',
})

const normalizeBoolean = (value, fallback = false) => {
  if (value === true || value === false) return value
  const normalized = String(value || '')
    .trim()
    .toLowerCase()
  if (['1', 'true', 'yes', 'y', 'on'].includes(normalized)) return true
  if (['0', 'false', 'no', 'n', 'off'].includes(normalized)) return false
  return fallback
}

export const normalizeCfSwingPlanKey = (value) => {
  const rawText = String(value || '').trim()
  if (!rawText) return ''

  if (CF_SWING_PLAN_KEYS.includes(rawText)) return rawText

  const upper = rawText.toUpperCase()
  if (CF_SWING_PLAN_KEYS.includes(upper)) return upper

  return CF_SWING_PLAN_TYPE_TO_KEY[rawText] || ''
}

export const normalizeCfSwingPlanSelection = (value, fallback = []) => {
  const source = Array.isArray(value) ? value : fallback
  const next = []
  source.forEach((item) => {
    const normalized = normalizeCfSwingPlanKey(item)
    if (!normalized || next.includes(normalized)) return
    next.push(normalized)
  })
  return next
}

const normalizePlanUiStateEntry = (value, fallbackKey = '') => {
  const planKey = normalizeCfSwingPlanKey(value?.planKey || fallbackKey)
  if (!planKey) return null
  return {
    planKey,
    showClosedSlots: normalizeBoolean(value?.showClosedSlots, true),
    autoCloseOrdersPaused: normalizeBoolean(value?.autoCloseOrdersPaused, false),
  }
}

const readStoredCreationDefaults = () => {
  if (typeof localStorage === 'undefined') return { ...CF_SWING_PLAN_CREATION_DEFAULTS }

  try {
    const rawValue = localStorage.getItem(CF_SWING_PLAN_CREATION_DEFAULTS_STORAGE_KEY)
    if (!rawValue) return { ...CF_SWING_PLAN_CREATION_DEFAULTS }

    const parsed = JSON.parse(rawValue)
    return {
      showClosedSlotsPlans: normalizeCfSwingPlanSelection(
        parsed?.showClosedSlotsPlans,
        CF_SWING_PLAN_CREATION_DEFAULTS.showClosedSlotsPlans,
      ),
      autoCloseOrdersPlans: normalizeCfSwingPlanSelection(
        parsed?.autoCloseOrdersPlans,
        CF_SWING_PLAN_CREATION_DEFAULTS.autoCloseOrdersPlans,
      ),
    }
  } catch {
    return { ...CF_SWING_PLAN_CREATION_DEFAULTS }
  }
}

const persistCreationDefaults = () => {
  if (typeof localStorage === 'undefined') return

  try {
    localStorage.setItem(
      CF_SWING_PLAN_CREATION_DEFAULTS_STORAGE_KEY,
      JSON.stringify({
        showClosedSlotsPlans: [...cfSwingDefaultShowClosedSlotsPlans.value],
        autoCloseOrdersPlans: [...cfSwingDefaultAutoCloseOrdersPlans.value],
      }),
    )
  } catch {
    // ignore
  }
}

const readStoredPlanUiStateMap = () => {
  if (typeof localStorage === 'undefined') return {}

  try {
    const rawValue = localStorage.getItem(CF_SWING_PLAN_UI_STATE_STORAGE_KEY)
    if (!rawValue) return {}

    const parsed = JSON.parse(rawValue)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}

    const nextMap = {}
    Object.entries(parsed).forEach(([planId, entry]) => {
      const normalizedPlanId = String(planId || '').trim()
      if (!normalizedPlanId) return
      const normalizedEntry = normalizePlanUiStateEntry(entry)
      if (!normalizedEntry) return
      nextMap[normalizedPlanId] = normalizedEntry
    })
    return nextMap
  } catch {
    return {}
  }
}

const persistPlanUiStateMap = () => {
  if (typeof localStorage === 'undefined') return

  try {
    if (Object.keys(cfSwingPlanUiStateMap.value).length <= 0) {
      localStorage.removeItem(CF_SWING_PLAN_UI_STATE_STORAGE_KEY)
      return
    }
    localStorage.setItem(
      CF_SWING_PLAN_UI_STATE_STORAGE_KEY,
      JSON.stringify(cfSwingPlanUiStateMap.value),
    )
  } catch {
    // ignore
  }
}

const storedCreationDefaults = readStoredCreationDefaults()
const cfSwingDefaultShowClosedSlotsPlans = ref([
  ...storedCreationDefaults.showClosedSlotsPlans,
])
const cfSwingDefaultAutoCloseOrdersPlans = ref([
  ...storedCreationDefaults.autoCloseOrdersPlans,
])
const cfSwingPlanUiStateMap = ref(readStoredPlanUiStateMap())

const setCfSwingDefaultShowClosedSlotsPlans = (value) => {
  cfSwingDefaultShowClosedSlotsPlans.value = normalizeCfSwingPlanSelection(
    value,
    CF_SWING_PLAN_CREATION_DEFAULTS.showClosedSlotsPlans,
  )
  persistCreationDefaults()
}

const setCfSwingDefaultAutoCloseOrdersPlans = (value) => {
  cfSwingDefaultAutoCloseOrdersPlans.value = normalizeCfSwingPlanSelection(
    value,
    CF_SWING_PLAN_CREATION_DEFAULTS.autoCloseOrdersPlans,
  )
  persistCreationDefaults()
}

export const isCfSwingDefaultShowClosedSlotsEnabled = (planKey) =>
  cfSwingDefaultShowClosedSlotsPlans.value.includes(normalizeCfSwingPlanKey(planKey))

export const isCfSwingDefaultAutoCloseOrdersEnabled = (planKey) =>
  cfSwingDefaultAutoCloseOrdersPlans.value.includes(normalizeCfSwingPlanKey(planKey))

const resolvePlanId = (plan) =>
  String(plan?.plan_id || plan?.planId || plan?.id || '').trim()

const resolvePlanKeyFromPlan = (plan, fallbackKey = '') =>
  normalizeCfSwingPlanKey(
    plan?.type || plan?.params?.type || plan?.planType || plan?.planKey || fallbackKey,
  )

const setPlanUiStateEntry = (planId, nextEntry) => {
  const normalizedPlanId = String(planId || '').trim()
  const normalizedEntry = normalizePlanUiStateEntry(nextEntry)
  if (!normalizedPlanId || !normalizedEntry) return null

  cfSwingPlanUiStateMap.value = {
    ...cfSwingPlanUiStateMap.value,
    [normalizedPlanId]: normalizedEntry,
  }
  persistPlanUiStateMap()
  return normalizedEntry
}

export const seedCfSwingPlanUiState = (
  plan,
  { showClosedSlots, autoCloseOrdersPaused } = {},
) => {
  const planId = resolvePlanId(plan)
  const planKey = resolvePlanKeyFromPlan(plan)
  if (!planId || !planKey) return null

  const existing = cfSwingPlanUiStateMap.value[planId]
  if (existing?.planKey === planKey) return existing

  return setPlanUiStateEntry(planId, {
    planKey,
    showClosedSlots:
      typeof showClosedSlots === 'boolean'
        ? showClosedSlots
        : isCfSwingDefaultShowClosedSlotsEnabled(planKey),
    autoCloseOrdersPaused:
      typeof autoCloseOrdersPaused === 'boolean'
        ? autoCloseOrdersPaused
        : !isCfSwingDefaultAutoCloseOrdersEnabled(planKey),
  })
}

export const getCfSwingPlanShowClosedSlots = (plan, fallback = true) => {
  const planId = resolvePlanId(plan)
  const planKey = resolvePlanKeyFromPlan(plan)
  if (!planId || !planKey) return fallback
  const existing = cfSwingPlanUiStateMap.value[planId]
  return existing?.planKey === planKey
    ? normalizeBoolean(existing.showClosedSlots, fallback)
    : fallback
}

export const setCfSwingPlanShowClosedSlots = (plan, visible) => {
  const planId = resolvePlanId(plan)
  const planKey = resolvePlanKeyFromPlan(plan)
  if (!planId || !planKey) return null
  const existing = cfSwingPlanUiStateMap.value[planId]
  return setPlanUiStateEntry(planId, {
    planKey,
    showClosedSlots: normalizeBoolean(visible, true),
    autoCloseOrdersPaused: normalizeBoolean(existing?.autoCloseOrdersPaused, false),
  })
}

export const getCfSwingPlanDefaultAutoCloseOrdersPaused = (plan, fallback = false) => {
  const planId = resolvePlanId(plan)
  const planKey = resolvePlanKeyFromPlan(plan)
  if (!planId || !planKey) return fallback
  const existing = cfSwingPlanUiStateMap.value[planId]
  return existing?.planKey === planKey
    ? normalizeBoolean(existing.autoCloseOrdersPaused, fallback)
    : fallback
}

export const migrateCfSwingPlanUiState = (fromPlanId, toPlanId) => {
  const normalizedFromPlanId = String(fromPlanId || '').trim()
  const normalizedToPlanId = String(toPlanId || '').trim()
  if (!normalizedFromPlanId || !normalizedToPlanId || normalizedFromPlanId === normalizedToPlanId) {
    return
  }

  const existing = cfSwingPlanUiStateMap.value[normalizedFromPlanId]
  if (!existing) return

  const nextMap = { ...cfSwingPlanUiStateMap.value }
  if (!nextMap[normalizedToPlanId]) {
    nextMap[normalizedToPlanId] = existing
  }
  delete nextMap[normalizedFromPlanId]
  cfSwingPlanUiStateMap.value = nextMap
  persistPlanUiStateMap()
}

let cfSwingPlanUiStateMigrationListenerBound = false

export const ensureCfSwingPlanUiStateMigrationListener = () => {
  if (cfSwingPlanUiStateMigrationListenerBound) return
  if (typeof window === 'undefined') return

  window.addEventListener(PLAN_ID_MIGRATED_EVENT, (event) => {
    migrateCfSwingPlanUiState(event?.detail?.fromPlanId, event?.detail?.toPlanId)
  })
  cfSwingPlanUiStateMigrationListenerBound = true
}

export function useCfSwingPlanPreferences() {
  ensureCfSwingPlanUiStateMigrationListener()

  return {
    cfSwingDefaultShowClosedSlotsPlans,
    cfSwingDefaultAutoCloseOrdersPlans,
    setCfSwingDefaultShowClosedSlotsPlans,
    setCfSwingDefaultAutoCloseOrdersPlans,
    seedCfSwingPlanUiState,
    getCfSwingPlanShowClosedSlots,
    setCfSwingPlanShowClosedSlots,
    getCfSwingPlanDefaultAutoCloseOrdersPaused,
  }
}
