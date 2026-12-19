import { computed, ref, watch } from 'vue'

export const TRADING_CARD_FILTER_EXCLUSION_RULE_INTERSECTION = 'INTERSECTION'
export const TRADING_CARD_FILTER_EXCLUSION_RULE_UNION = 'UNION'
export const TRADING_CARD_FILTER_EXCLUSION_RULE_DEFAULT =
  TRADING_CARD_FILTER_EXCLUSION_RULE_INTERSECTION
export const TRADING_CARD_FILTER_EXCLUSION_RULE_OPTIONS = Object.freeze([
  TRADING_CARD_FILTER_EXCLUSION_RULE_INTERSECTION,
  TRADING_CARD_FILTER_EXCLUSION_RULE_UNION,
])

const STORAGE_KEY = 'trade_card_filter_exclusion_rule_by_card'

export const normalizeTradingCardFilterExclusionRule = (value) => {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
  return TRADING_CARD_FILTER_EXCLUSION_RULE_OPTIONS.includes(normalized)
    ? normalized
    : TRADING_CARD_FILTER_EXCLUSION_RULE_DEFAULT
}

const readStoredValue = () => {
  if (typeof localStorage === 'undefined') return normalizeTradingCardFilterExclusionRules()
  try {
    return normalizeTradingCardFilterExclusionRules(JSON.parse(localStorage.getItem(STORAGE_KEY)))
  } catch {
    return normalizeTradingCardFilterExclusionRules()
  }
}

export const normalizeTradingCardFilterExclusionRules = (value) => ({
  task: normalizeTradingCardFilterExclusionRule(value?.task),
  plan: normalizeTradingCardFilterExclusionRule(value?.plan),
})

const cardFilterExclusionRule = ref(readStoredValue())

const persistValue = (value) => {
  if (typeof localStorage === 'undefined') return
  localStorage.setItem(STORAGE_KEY, JSON.stringify(value))
}

const cardFilterExclusionRulePreference = computed({
  get() {
    return cardFilterExclusionRule.value
  },
  set(nextValue) {
    cardFilterExclusionRule.value = normalizeTradingCardFilterExclusionRules(nextValue)
    persistValue(cardFilterExclusionRule.value)
  },
})

watch(cardFilterExclusionRule, persistValue, { deep: true })

export function useTradingCardFilterExclusionRulePreference() {
  return {
    cardFilterExclusionRule,
    cardFilterExclusionRulePreference,
  }
}
