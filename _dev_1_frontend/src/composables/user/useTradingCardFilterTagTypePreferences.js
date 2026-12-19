import { computed, ref, watch } from 'vue'

const STORAGE_KEY = 'trade_card_filter_tag_types_by_card'

export const TRADING_CARD_FILTER_TAG_TYPE_OPTIONS = Object.freeze([
  'EXCHANGE',
  'TASK_STRATEGY',
  'PLAN_STRATEGY',
  'STATUS',
  'ACTION_NATURE',
  'ACTION_DIRECTION',
  'MARKET_TYPE',
])

export const DEFAULT_TRADING_CARD_FILTER_TAG_TYPES = Object.freeze({
  task: Object.freeze(['EXCHANGE', 'TASK_STRATEGY', 'STATUS']),
  plan: Object.freeze(['EXCHANGE', 'PLAN_STRATEGY', 'STATUS']),
})

const normalizeTradingCardFilterTagType = (value) => {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
  return TRADING_CARD_FILTER_TAG_TYPE_OPTIONS.includes(normalized) ? normalized : ''
}

export const normalizeTradingCardFilterTagTypes = (value) => {
  return Object.fromEntries(
    ['task', 'plan'].map((scope) => {
      const items = value?.[scope] ?? DEFAULT_TRADING_CARD_FILTER_TAG_TYPES[scope]
      const normalizedSet = new Set(
        (Array.isArray(items) ? items : []).map(normalizeTradingCardFilterTagType),
      )
      const excludedType = scope === 'task' ? 'PLAN_STRATEGY' : 'TASK_STRATEGY'
      return [
        scope,
        TRADING_CARD_FILTER_TAG_TYPE_OPTIONS.filter(
          (type) => type !== excludedType && normalizedSet.has(type),
        ),
      ]
    }),
  )
}

const readStoredTagTypes = () => {
  if (typeof localStorage === 'undefined') return normalizeTradingCardFilterTagTypes()

  try {
    const rawValue = localStorage.getItem(STORAGE_KEY)
    if (!rawValue) return normalizeTradingCardFilterTagTypes()

    const parsedValue = JSON.parse(rawValue)
    return normalizeTradingCardFilterTagTypes(parsedValue)
  } catch {
    return normalizeTradingCardFilterTagTypes()
  }
}

const persistTagTypes = (value) => {
  if (typeof localStorage === 'undefined') return

  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(normalizeTradingCardFilterTagTypes(value)))
  } catch {
    //
  }
}

const cardFilterTagTypes = ref(readStoredTagTypes())

const replaceTradingCardFilterTagTypes = (value) => {
  cardFilterTagTypes.value = normalizeTradingCardFilterTagTypes(value)
  persistTagTypes(cardFilterTagTypes.value)
}

watch(
  cardFilterTagTypes,
  (value) => {
    const normalizedValue = normalizeTradingCardFilterTagTypes(value)
    if (JSON.stringify(normalizedValue) !== JSON.stringify(value)) {
      cardFilterTagTypes.value = normalizedValue
      return
    }
    persistTagTypes(normalizedValue)
  },
  { deep: true },
)

export function useTradingCardFilterTagTypePreferences(scope) {
  const cardFilterTagTypeSet = computed(() => new Set(cardFilterTagTypes.value[scope]))

  const isTradingCardFilterTagTypeEnabled = (type) =>
    cardFilterTagTypeSet.value.has(normalizeTradingCardFilterTagType(type))

  return {
    cardFilterTagTypes,
    cardFilterTagTypeSet,
    isTradingCardFilterTagTypeEnabled,
    replaceTradingCardFilterTagTypes,
  }
}
