import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { getDateTimePartsInAppTimeZone } from '@/utils/appDateTime'

const storageKey = (ledger) => 'trade_profit_loss_filters:' + ledger

const readFilters = (ledger) => {
  const empty = { range: { start: '', end: '' }, draft: '', halfWidth: true }
  if (!ledger) return empty
  try {
    return JSON.parse(localStorage.getItem(storageKey(ledger))) ?? empty
  } catch {
    return empty
  }
}

export function useProfitLossFilters(ledgerId, reload) {
  const { t, locale } = useI18n()
  const chinese = computed(() => /^zh(?:-|$)/i.test(locale.value))
  const preferences = ref(readFilters(ledgerId.value))
  const rangeDialogOpen = ref(false)
  const recordSearchVisible = ref(false)
  const appliedProgram = ref([])
  const hasRange = computed(() => Boolean(preferences.value.range.start || preferences.value.range.end))
  const scopedStats = computed(() => recordSearchVisible.value || hasRange.value)
  const awaitingSearch = computed(() => recordSearchVisible.value && !appliedProgram.value.length)
  const formatBound = (value, emptyKey) => {
    if (!value) return t(emptyKey)
    const parts = getDateTimePartsInAppTimeZone(value)
    const values = Object.fromEntries(Object.entries(parts).map(([key, number]) => [
      key, String(number).padStart(2, '0'),
    ]))
    return t('ui.app.text.profit_loss_stats_range_date', values)
  }
  const rangeText = computed(() => t(
    hasRange.value ? 'ui.app.text.profit_loss_stats_range_selected' : 'ui.app.text.profit_loss_stats_range_default',
    {
      start: formatBound(preferences.value.range.start, 'ui.app.text.profit_loss_stats_range_first'),
      end: formatBound(preferences.value.range.end, 'ui.app.text.profit_loss_stats_range_last'),
    },
  ))

  watch(ledgerId, (id) => {
    recordSearchVisible.value = false
    rangeDialogOpen.value = false
    appliedProgram.value = []
    preferences.value = readFilters(id)
  }, { flush: 'sync' })

  watch(preferences, (value) => {
    if (!ledgerId.value) return
    try {
      localStorage.setItem(storageKey(ledgerId.value), JSON.stringify(value))
    } catch {
      // 浏览器禁用本地存储时，当前页面仍可检索。
    }
  }, { deep: true, flush: 'sync' })

  const saveRange = (range) => {
    preferences.value.range = range
    rangeDialogOpen.value = false
    reload()
  }
  const executeSearch = (program) => {
    appliedProgram.value = program
    reload()
  }
  const clearResults = () => {
    if (appliedProgram.value.length) executeSearch([])
  }
  const collapseSearch = () => {
    recordSearchVisible.value = false
    clearResults()
  }
  watch([() => preferences.value.draft, () => preferences.value.halfWidth, locale], clearResults, { flush: 'sync' })

  return {
    preferences, chinese, rangeText, rangeDialogOpen, recordSearchVisible, appliedProgram,
    hasRange, scopedStats, awaitingSearch, saveRange, executeSearch, collapseSearch,
  }
}
