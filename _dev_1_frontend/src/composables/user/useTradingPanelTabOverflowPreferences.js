import { computed, ref } from 'vue'

export const DEFAULT_STRATEGY_TAB_VISIBLE_WIDTH_PERCENT = 90
export const DEFAULT_PLAN_TAB_VISIBLE_WIDTH_PERCENT = 95

const STRATEGY_TAB_VISIBLE_WIDTH_PERCENT_STORAGE_KEY = 'trade_strategy_tab_visible_width_percent'
const PLAN_TAB_VISIBLE_WIDTH_PERCENT_STORAGE_KEY = 'trade_plan_tab_visible_width_percent'

const sanitizePercentInput = (value) => {
  const rawValue = String(value ?? '')
  let nextValue = ''
  let dotUsed = false

  for (const char of rawValue) {
    if (char >= '0' && char <= '9') {
      nextValue += char
      continue
    }

    if (char === '.' && !dotUsed) {
      nextValue += nextValue ? '.' : '0.'
      dotUsed = true
    }
  }

  if (!nextValue) return ''
  if (nextValue === '0') return ''

  if (nextValue.startsWith('.')) {
    nextValue = `0${nextValue}`
  }

  if (nextValue.includes('.')) {
    const [integerPartRaw, decimalPartRaw = ''] = nextValue.split('.')
    const normalizedIntegerPart = String(Number.parseInt(integerPartRaw || '0', 10) || 0)
    nextValue = `${normalizedIntegerPart}.${decimalPartRaw}`
  } else {
    nextValue = String(Number.parseInt(nextValue, 10) || 0)
    if (nextValue === '0') return ''
  }

  const numericValue = Number.parseFloat(nextValue)
  if (Number.isFinite(numericValue) && numericValue <= 0 && !nextValue.endsWith('.')) {
    return ''
  }

  if (Number.isFinite(numericValue) && numericValue > 100) {
    return '100'
  }

  return nextValue.slice(0, 6)
}

const readStoredPercentInput = (storageKey) => {
  if (typeof localStorage === 'undefined') return ''
  return sanitizePercentInput(localStorage.getItem(storageKey) || '')
}

const persistPercentInput = (storageKey, value) => {
  if (typeof localStorage === 'undefined') return

  if (!value) {
    localStorage.removeItem(storageKey)
    return
  }

  localStorage.setItem(storageKey, value)
}

export const normalizeCommittedPercentInput = (value) => {
  const parsedValue = Number.parseFloat(String(value || '').trim())
  if (!Number.isFinite(parsedValue) || parsedValue <= 0) return ''
  return String(Math.min(parsedValue, 100))
}

const resolvePercentValue = (inputValue, fallbackValue) => {
  const parsedValue = Number.parseFloat(String(inputValue || '').trim())
  if (!Number.isFinite(parsedValue) || parsedValue <= 0) return fallbackValue
  return Math.min(parsedValue, 100)
}

const strategyTabVisibleWidthPercentInput = ref(
  readStoredPercentInput(STRATEGY_TAB_VISIBLE_WIDTH_PERCENT_STORAGE_KEY),
)
const planTabVisibleWidthPercentInput = ref(
  readStoredPercentInput(PLAN_TAB_VISIBLE_WIDTH_PERCENT_STORAGE_KEY),
)

const setStrategyTabVisibleWidthPercentInput = (value) => {
  const nextValue = sanitizePercentInput(value)
  strategyTabVisibleWidthPercentInput.value = nextValue
  persistPercentInput(STRATEGY_TAB_VISIBLE_WIDTH_PERCENT_STORAGE_KEY, nextValue)
}

const setPlanTabVisibleWidthPercentInput = (value) => {
  const nextValue = sanitizePercentInput(value)
  planTabVisibleWidthPercentInput.value = nextValue
  persistPercentInput(PLAN_TAB_VISIBLE_WIDTH_PERCENT_STORAGE_KEY, nextValue)
}

const commitStrategyTabVisibleWidthPercentInput = () => {
  const nextValue = normalizeCommittedPercentInput(strategyTabVisibleWidthPercentInput.value)
  strategyTabVisibleWidthPercentInput.value = nextValue
  persistPercentInput(STRATEGY_TAB_VISIBLE_WIDTH_PERCENT_STORAGE_KEY, nextValue)
}

const commitPlanTabVisibleWidthPercentInput = () => {
  const nextValue = normalizeCommittedPercentInput(planTabVisibleWidthPercentInput.value)
  planTabVisibleWidthPercentInput.value = nextValue
  persistPercentInput(PLAN_TAB_VISIBLE_WIDTH_PERCENT_STORAGE_KEY, nextValue)
}

export function useTradingPanelTabOverflowPreferences() {
  const resolvedStrategyTabVisibleWidthPercent = computed(() =>
    resolvePercentValue(
      strategyTabVisibleWidthPercentInput.value,
      DEFAULT_STRATEGY_TAB_VISIBLE_WIDTH_PERCENT,
    ),
  )
  const resolvedPlanTabVisibleWidthPercent = computed(() =>
    resolvePercentValue(
      planTabVisibleWidthPercentInput.value,
      DEFAULT_PLAN_TAB_VISIBLE_WIDTH_PERCENT,
    ),
  )

  const strategyTabVisibleWidthRatio = computed(
    () => resolvedStrategyTabVisibleWidthPercent.value / 100,
  )
  const planTabVisibleWidthRatio = computed(
    () => resolvedPlanTabVisibleWidthPercent.value / 100,
  )

  return {
    strategyTabVisibleWidthPercentInput,
    planTabVisibleWidthPercentInput,
    resolvedStrategyTabVisibleWidthPercent,
    resolvedPlanTabVisibleWidthPercent,
    strategyTabVisibleWidthRatio,
    planTabVisibleWidthRatio,
    setStrategyTabVisibleWidthPercentInput,
    setPlanTabVisibleWidthPercentInput,
    commitStrategyTabVisibleWidthPercentInput,
    commitPlanTabVisibleWidthPercentInput,
  }
}
