import { computed, ref } from 'vue'

export const CF_SWING01_MAX_UNFINISHED_SLOTS_DEFAULT = 999
export const CF_SWING02_MAX_UNFINISHED_SLOTS_DEFAULT = 999

const CF_SWING01_MAX_UNFINISHED_SLOTS_STORAGE_KEY = 'trade_cfswing01_max_unfinished_slots'
const CF_SWING02_MAX_UNFINISHED_SLOTS_STORAGE_KEY = 'trade_cfswing02_max_unfinished_slots'

export const normalizeMaxSlotsInput = (value) => {
  const digits = String(value ?? '').replace(/[^\d]/g, '')
  if (!digits) return ''

  const parsed = Number.parseInt(digits, 10)
  return Number.isFinite(parsed) && parsed > 0 ? String(parsed) : ''
}

const normalizeCommittedMaxSlotsInput = (value) => {
  const parsed = Number.parseInt(String(value ?? '').trim(), 10)
  return Number.isFinite(parsed) && parsed > 0 ? String(parsed) : ''
}

const readStoredMaxSlotsInput = (storageKey) => {
  if (typeof localStorage === 'undefined') return ''

  try {
    return normalizeMaxSlotsInput(localStorage.getItem(storageKey) || '')
  } catch {
    return ''
  }
}

const persistMaxSlotsInput = (storageKey, value) => {
  if (typeof localStorage === 'undefined') return

  try {
    if (!value) {
      localStorage.removeItem(storageKey)
      return
    }

    localStorage.setItem(storageKey, value)
  } catch {
    // ignore
  }
}

const resolveMaxSlotsValue = (value, fallbackValue) => {
  const parsed = Number.parseInt(String(value ?? '').trim(), 10)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallbackValue
}

const cfSwing01MaxUnfinishedSlotsInput = ref(
  readStoredMaxSlotsInput(CF_SWING01_MAX_UNFINISHED_SLOTS_STORAGE_KEY),
)
const cfSwing02MaxUnfinishedSlotsInput = ref(
  readStoredMaxSlotsInput(CF_SWING02_MAX_UNFINISHED_SLOTS_STORAGE_KEY),
)

const setCfSwing01MaxUnfinishedSlotsInput = (value) => {
  const normalizedValue = normalizeMaxSlotsInput(value)
  cfSwing01MaxUnfinishedSlotsInput.value = normalizedValue
  persistMaxSlotsInput(CF_SWING01_MAX_UNFINISHED_SLOTS_STORAGE_KEY, normalizedValue)
}

const setCfSwing02MaxUnfinishedSlotsInput = (value) => {
  const normalizedValue = normalizeMaxSlotsInput(value)
  cfSwing02MaxUnfinishedSlotsInput.value = normalizedValue
  persistMaxSlotsInput(CF_SWING02_MAX_UNFINISHED_SLOTS_STORAGE_KEY, normalizedValue)
}

const commitCfSwing01MaxUnfinishedSlotsInput = () => {
  const normalizedValue = normalizeCommittedMaxSlotsInput(cfSwing01MaxUnfinishedSlotsInput.value)
  cfSwing01MaxUnfinishedSlotsInput.value = normalizedValue
  persistMaxSlotsInput(CF_SWING01_MAX_UNFINISHED_SLOTS_STORAGE_KEY, normalizedValue)
}

const commitCfSwing02MaxUnfinishedSlotsInput = () => {
  const normalizedValue = normalizeCommittedMaxSlotsInput(cfSwing02MaxUnfinishedSlotsInput.value)
  cfSwing02MaxUnfinishedSlotsInput.value = normalizedValue
  persistMaxSlotsInput(CF_SWING02_MAX_UNFINISHED_SLOTS_STORAGE_KEY, normalizedValue)
}

export const resolveCfSwing01MaxUnfinishedSlots = () =>
  resolveMaxSlotsValue(cfSwing01MaxUnfinishedSlotsInput.value, CF_SWING01_MAX_UNFINISHED_SLOTS_DEFAULT)

export const resolveCfSwing02MaxUnfinishedSlots = () =>
  resolveMaxSlotsValue(cfSwing02MaxUnfinishedSlotsInput.value, CF_SWING02_MAX_UNFINISHED_SLOTS_DEFAULT)

export const shouldHideCfSwingAddSlotBtn = (planKey, unfinishedSlotCount) => {
  const maxSlots =
    planKey === 'CFSWING02'
      ? resolveCfSwing02MaxUnfinishedSlots()
      : resolveCfSwing01MaxUnfinishedSlots()

  return unfinishedSlotCount >= maxSlots
}

export function useCfSwingMaxUnfinishedSlotsPreference() {
  const resolvedCfSwing01MaxUnfinishedSlots = computed(resolveCfSwing01MaxUnfinishedSlots)
  const resolvedCfSwing02MaxUnfinishedSlots = computed(resolveCfSwing02MaxUnfinishedSlots)

  return {
    cfSwing01MaxUnfinishedSlotsInput,
    cfSwing02MaxUnfinishedSlotsInput,
    resolvedCfSwing01MaxUnfinishedSlots,
    resolvedCfSwing02MaxUnfinishedSlots,
    setCfSwing01MaxUnfinishedSlotsInput,
    setCfSwing02MaxUnfinishedSlotsInput,
    commitCfSwing01MaxUnfinishedSlotsInput,
    commitCfSwing02MaxUnfinishedSlotsInput,
  }
}
