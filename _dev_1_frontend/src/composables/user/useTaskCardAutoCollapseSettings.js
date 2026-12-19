import { computed, ref } from 'vue'

const TASK_CARD_AUTO_COLLAPSE_ON_CREATE_ENABLED_STORAGE_KEY =
  'trade_task_card_auto_collapse_enabled'
const TASK_CARD_AUTO_COLLAPSE_AFTER_CREATE_SECONDS_STORAGE_KEY =
  'trade_task_card_auto_collapse_seconds'
const TASK_CARD_AUTO_COLLAPSE_ON_FINISH_ENABLED_STORAGE_KEY =
  'trade_task_card_auto_collapse_on_finish_enabled'
const TASK_CARD_AUTO_COLLAPSE_AFTER_FINISH_SECONDS_STORAGE_KEY =
  'trade_task_card_auto_collapse_after_finish_seconds'

export const TASK_CARD_AUTO_COLLAPSE_SECONDS_DEFAULT = 15

const readStoredEnabled = (storageKey, fallbackValue = true) => {
  try {
    const raw = localStorage.getItem(storageKey)
    if (raw === null) return fallbackValue
    return raw !== 'false'
  } catch {
    return fallbackValue
  }
}

export const normalizeSecondsInput = (value) => {
  const digits = String(value ?? '').replace(/[^\d]/g, '')
  if (!digits) return ''
  const parsed = Number.parseInt(digits, 10)
  return Number.isFinite(parsed) && parsed > 0 ? String(parsed) : ''
}

const readStoredSecondsInput = (storageKey) => {
  try {
    return normalizeSecondsInput(localStorage.getItem(storageKey) || '')
  } catch {
    return ''
  }
}

const persistEnabled = (storageKey, value) => {
  try {
    localStorage.setItem(storageKey, value ? 'true' : 'false')
  } catch {
    // ignore
  }
}

const persistSecondsInput = (storageKey, value) => {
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

const taskCardAutoCollapseOnCreateEnabled = ref(
  readStoredEnabled(TASK_CARD_AUTO_COLLAPSE_ON_CREATE_ENABLED_STORAGE_KEY, true),
)
const taskCardAutoCollapseAfterCreateSecondsInput = ref(
  readStoredSecondsInput(TASK_CARD_AUTO_COLLAPSE_AFTER_CREATE_SECONDS_STORAGE_KEY),
)
const taskCardAutoCollapseOnFinishEnabled = ref(
  readStoredEnabled(TASK_CARD_AUTO_COLLAPSE_ON_FINISH_ENABLED_STORAGE_KEY, true),
)
const taskCardAutoCollapseAfterFinishSecondsInput = ref(
  readStoredSecondsInput(TASK_CARD_AUTO_COLLAPSE_AFTER_FINISH_SECONDS_STORAGE_KEY),
)

const setTaskCardAutoCollapseOnCreateEnabled = (value) => {
  taskCardAutoCollapseOnCreateEnabled.value = value === true
  persistEnabled(
    TASK_CARD_AUTO_COLLAPSE_ON_CREATE_ENABLED_STORAGE_KEY,
    taskCardAutoCollapseOnCreateEnabled.value,
  )
}

const setTaskCardAutoCollapseAfterCreateSecondsInput = (value) => {
  const nextValue = normalizeSecondsInput(value)
  taskCardAutoCollapseAfterCreateSecondsInput.value = nextValue
  persistSecondsInput(TASK_CARD_AUTO_COLLAPSE_AFTER_CREATE_SECONDS_STORAGE_KEY, nextValue)
}

const commitTaskCardAutoCollapseAfterCreateSecondsInput = () => {
  const normalized = normalizeSecondsInput(taskCardAutoCollapseAfterCreateSecondsInput.value)
  taskCardAutoCollapseAfterCreateSecondsInput.value = normalized
  persistSecondsInput(TASK_CARD_AUTO_COLLAPSE_AFTER_CREATE_SECONDS_STORAGE_KEY, normalized)
}

const setTaskCardAutoCollapseOnFinishEnabled = (value) => {
  taskCardAutoCollapseOnFinishEnabled.value = value === true
  persistEnabled(
    TASK_CARD_AUTO_COLLAPSE_ON_FINISH_ENABLED_STORAGE_KEY,
    taskCardAutoCollapseOnFinishEnabled.value,
  )
}

const setTaskCardAutoCollapseAfterFinishSecondsInput = (value) => {
  const nextValue = normalizeSecondsInput(value)
  taskCardAutoCollapseAfterFinishSecondsInput.value = nextValue
  persistSecondsInput(TASK_CARD_AUTO_COLLAPSE_AFTER_FINISH_SECONDS_STORAGE_KEY, nextValue)
}

const commitTaskCardAutoCollapseAfterFinishSecondsInput = () => {
  const normalized = normalizeSecondsInput(taskCardAutoCollapseAfterFinishSecondsInput.value)
  taskCardAutoCollapseAfterFinishSecondsInput.value = normalized
  persistSecondsInput(TASK_CARD_AUTO_COLLAPSE_AFTER_FINISH_SECONDS_STORAGE_KEY, normalized)
}

export function useTaskCardAutoCollapseSettings() {
  const resolvedTaskCardAutoCollapseAfterCreateSeconds = computed(() => {
    const parsed = Number.parseInt(taskCardAutoCollapseAfterCreateSecondsInput.value, 10)
    return Number.isFinite(parsed) && parsed > 0 ? parsed : TASK_CARD_AUTO_COLLAPSE_SECONDS_DEFAULT
  })

  const resolvedTaskCardAutoCollapseAfterFinishSeconds = computed(() => {
    const parsed = Number.parseInt(taskCardAutoCollapseAfterFinishSecondsInput.value, 10)
    return Number.isFinite(parsed) && parsed > 0 ? parsed : TASK_CARD_AUTO_COLLAPSE_SECONDS_DEFAULT
  })

  return {
    taskCardAutoCollapseOnCreateEnabled,
    taskCardAutoCollapseAfterCreateSecondsInput,
    resolvedTaskCardAutoCollapseAfterCreateSeconds,
    taskCardAutoCollapseOnFinishEnabled,
    taskCardAutoCollapseAfterFinishSecondsInput,
    resolvedTaskCardAutoCollapseAfterFinishSeconds,
    setTaskCardAutoCollapseOnCreateEnabled,
    setTaskCardAutoCollapseAfterCreateSecondsInput,
    commitTaskCardAutoCollapseAfterCreateSecondsInput,
    setTaskCardAutoCollapseOnFinishEnabled,
    setTaskCardAutoCollapseAfterFinishSecondsInput,
    commitTaskCardAutoCollapseAfterFinishSecondsInput,
  }
}
