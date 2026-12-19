import { computed, ref } from 'vue'

export const TASK_CARD_VISUAL_GAP_DEFAULT = 12
export const PLAN_CARD_VISUAL_GAP_DEFAULT = 16

const TASK_CARD_VISUAL_GAP_STORAGE_KEY = 'trade_task_card_visual_gap'
const PLAN_CARD_VISUAL_GAP_STORAGE_KEY = 'trade_plan_card_visual_gap'

export const normalizeCardGapInput = (value) => {
  const digits = String(value ?? '').replace(/[^\d]/g, '')
  if (!digits) return ''

  const parsed = Number.parseInt(digits, 10)
  return Number.isFinite(parsed) && parsed >= 0 ? String(parsed) : ''
}

const normalizeCommittedCardGapInput = (value) => {
  const parsed = Number.parseInt(String(value ?? '').trim(), 10)
  return Number.isFinite(parsed) && parsed >= 0 ? String(parsed) : ''
}

const readStoredCardGapInput = (storageKey) => {
  if (typeof localStorage === 'undefined') return ''

  try {
    return normalizeCardGapInput(localStorage.getItem(storageKey) || '')
  } catch {
    return ''
  }
}

const persistCardGapInput = (storageKey, value) => {
  if (typeof localStorage === 'undefined') return

  try {
    if (!value && value !== '0') {
      localStorage.removeItem(storageKey)
      return
    }

    localStorage.setItem(storageKey, value)
  } catch {
    // ignore
  }
}

const resolveCardGapValue = (value, fallbackValue) => {
  const parsed = Number.parseInt(String(value ?? '').trim(), 10)
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : fallbackValue
}

const taskCardVisualGapInput = ref(readStoredCardGapInput(TASK_CARD_VISUAL_GAP_STORAGE_KEY))
const planCardVisualGapInput = ref(readStoredCardGapInput(PLAN_CARD_VISUAL_GAP_STORAGE_KEY))

const setTaskCardVisualGapInput = (value) => {
  const normalizedValue = normalizeCardGapInput(value)
  taskCardVisualGapInput.value = normalizedValue
  persistCardGapInput(TASK_CARD_VISUAL_GAP_STORAGE_KEY, normalizedValue)
}

const setPlanCardVisualGapInput = (value) => {
  const normalizedValue = normalizeCardGapInput(value)
  planCardVisualGapInput.value = normalizedValue
  persistCardGapInput(PLAN_CARD_VISUAL_GAP_STORAGE_KEY, normalizedValue)
}

const commitTaskCardVisualGapInput = () => {
  const normalizedValue = normalizeCommittedCardGapInput(taskCardVisualGapInput.value)
  taskCardVisualGapInput.value = normalizedValue
  persistCardGapInput(TASK_CARD_VISUAL_GAP_STORAGE_KEY, normalizedValue)
}

const commitPlanCardVisualGapInput = () => {
  const normalizedValue = normalizeCommittedCardGapInput(planCardVisualGapInput.value)
  planCardVisualGapInput.value = normalizedValue
  persistCardGapInput(PLAN_CARD_VISUAL_GAP_STORAGE_KEY, normalizedValue)
}

export function useTradingCardSpacingPreferences() {
  const resolvedTaskCardVisualGap = computed(() =>
    resolveCardGapValue(taskCardVisualGapInput.value, TASK_CARD_VISUAL_GAP_DEFAULT),
  )

  const resolvedPlanCardVisualGap = computed(() =>
    resolveCardGapValue(planCardVisualGapInput.value, PLAN_CARD_VISUAL_GAP_DEFAULT),
  )

  return {
    taskCardVisualGapInput,
    planCardVisualGapInput,
    resolvedTaskCardVisualGap,
    resolvedPlanCardVisualGap,
    setTaskCardVisualGapInput,
    setPlanCardVisualGapInput,
    commitTaskCardVisualGapInput,
    commitPlanCardVisualGapInput,
  }
}

export { normalizeCardGapInput as normalizeTradingCardSpacingInput }
