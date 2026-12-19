import { computed, ref, watch } from 'vue'

const STORAGE_KEY = 'trade_card_filter_hover_highlight_by_card'

export const normalizeTradingCardFilterHoverHighlight = (value) => ({
  task: value?.task === true,
  plan: value?.plan === true,
})

const readStoredValue = () => {
  if (typeof localStorage === 'undefined') return normalizeTradingCardFilterHoverHighlight()
  try {
    return normalizeTradingCardFilterHoverHighlight(JSON.parse(localStorage.getItem(STORAGE_KEY)))
  } catch {
    return normalizeTradingCardFilterHoverHighlight()
  }
}

const cardFilterHoverHighlightEnabled = ref(readStoredValue())

const persistValue = (value) => {
  if (typeof localStorage === 'undefined') return
  localStorage.setItem(STORAGE_KEY, JSON.stringify(value))
}

const cardFilterHoverHighlightPreference = computed({
  get() {
    return cardFilterHoverHighlightEnabled.value
  },
  set(nextValue) {
    cardFilterHoverHighlightEnabled.value = normalizeTradingCardFilterHoverHighlight(nextValue)
    persistValue(cardFilterHoverHighlightEnabled.value)
  },
})

watch(cardFilterHoverHighlightEnabled, persistValue, { deep: true })

export function useTradingCardFilterHoverPreference() {
  return {
    cardFilterHoverHighlightEnabled,
    cardFilterHoverHighlightPreference,
  }
}
