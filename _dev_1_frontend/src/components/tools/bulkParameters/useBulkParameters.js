import { computed, onActivated, onDeactivated, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useBaseData } from '@/composables/app/useBaseData'
import { systemPowerLocked } from '@/composables/app/systemPowerState'
import {
  bulkResult, bulkRunning, bulkStatusKnown, bulkTransportError, executeBulkJob, syncBulkJob,
} from './runtime'

const QUOTES = {
  binance: ['USDT', 'USDC'], bybit: ['USDT', 'USDC'], okx: ['USDT'],
  bitget: ['USDT', 'USDC'], gateio: ['USDT'], hyperliquid: ['USDC'],
}

export function useBulkParameters() {
  const { t } = useI18n()
  const text = (key, params) => t(`ui.app.text.utility_bulk_${key}`, params)
  const { availableAccounts, loadAccounts } = useBaseData()
  const selected = ref('')
  const leverageSelected = ref({})
  const leverageValues = ref({})
  const adjustMargin = ref(false)
  const margin = ref('')
  const quotes = ref([])
  const excluded = ref([])
  const exclusionInput = ref('')
  const filtersExpanded = ref(localStorage.getItem('tools_futures_parameters_filters_expanded') === 'true')
  watch(filtersExpanded, (value) => {
    localStorage.setItem('tools_futures_parameters_filters_expanded', String(value))
  }, { flush: 'sync' })
  const exchange = computed(() => selected.value.split('/')[0])
  const marginLocked = computed(() => exchange.value === 'okx')
  const accounts = computed(() => availableAccounts.value)
  const supported = computed(() => Object.hasOwn(QUOTES, exchange.value))
  const allowedQuotes = computed(() => supported.value ? QUOTES[exchange.value] : [])
  const excludedPairs = computed(() => excluded.value.flatMap(
    (base) => quotes.value.map((quote) => `${base}-${quote}`),
  ))
  const leverageKinds = computed(() => {
    if (['okx', 'gateio'].includes(exchange.value)) return ['cross', 'isolated_long', 'isolated_short']
    if (['bybit', 'bitget'].includes(exchange.value) && adjustMargin.value && margin.value === 'isolated') {
      return ['isolated_long', 'isolated_short']
    }
    return ['unified']
  })
  const leverageSettings = computed(() => Object.fromEntries(leverageKinds.value
    .filter((kind) => leverageSelected.value[kind])
    .map((kind) => [kind, Number(leverageValues.value[kind])])))
  const validLeverage = (raw = '') => {
    const allowsDecimal = ['bybit', 'okx', 'gateio'].includes(exchange.value)
    const pattern = allowsDecimal ? /^\d+(?:\.\d{1,2})?$/ : /^\d+$/
    if (raw.trim() !== raw || !pattern.test(raw)) return false
    const value = Number(raw)
    return Number.isFinite(value) && (allowsDecimal ? value >= 1 : value > 0)
  }
  const resetLeverage = () => { leverageSelected.value = {}; leverageValues.value = {} }
  const resetValues = () => {
    resetLeverage()
    margin.value = ''
  }
  const blockedReason = computed(() => {
    if (bulkRunning.value) return text('running')
    if (systemPowerLocked.value) return t('ui.app.text.power_commands_locked')
    if (!bulkStatusKnown.value || bulkTransportError.value) return text('status_failed')
    if (!selected.value) return text('choose_account')
    if (!supported.value) return text('unsupported_exchange')
    if (!Object.keys(leverageSettings.value).length && !adjustMargin.value) return text('choose_action')
    if (!quotes.value.length) return text('choose_quotes')
    if (exclusionInput.value.trim()) return text('add_exclusions_first')
    if (adjustMargin.value && !margin.value) return text('choose_margin')
    if (leverageKinds.value.some((kind) => leverageSelected.value[kind] && !validLeverage(leverageValues.value[kind]))) return text('invalid_leverage')
    return ''
  })
  watch(selected, () => {
    if (marginLocked.value) adjustMargin.value = false
    resetValues()
    quotes.value = [...allowedQuotes.value]
  })
  watch(adjustMargin, resetValues, { flush: 'sync' })
  watch(margin, resetLeverage, { flush: 'sync' })
  const toggleLeverage = (kind) => {
    leverageSelected.value[kind] = !leverageSelected.value[kind]
    leverageValues.value[kind] = ''
  }
  watch(accounts, (items) => {
    if (selected.value && !items.some((item) => item.id === selected.value)) selected.value = ''
  })
  const toggleQuote = (quote) => {
    if (allowedQuotes.value.length === 1 || !allowedQuotes.value.includes(quote)) return
    quotes.value = quotes.value.includes(quote)
      ? quotes.value.filter((item) => item !== quote) : [...quotes.value, quote]
  }
  const addExclusions = () => {
    const values = exclusionInput.value.replace(/\s/g, '').toUpperCase().split(/[,\uFF0C]/).filter(Boolean)
    if (values.some((value) => !/^[A-Z0-9][A-Z0-9._-]*$/.test(value))) {
      alert(text('invalid_symbols'))
      return
    }
    excluded.value = [...new Set([...excluded.value, ...values])]
    exclusionInput.value = ''
  }
  const submit = async () => {
    if (blockedReason.value) {
      alert(blockedReason.value)
      return
    }
    if (!confirm(text('execute_confirmation'))) return
    const [venue, ...accountParts] = selected.value.split('/')
    await executeBulkJob({
      exchange: venue, account: accountParts.join('/'),
      leverage_settings: { ...leverageSettings.value },
      adjust_margin: adjustMargin.value,
      margin_mode: adjustMargin.value ? margin.value : null,
      quotes: [...quotes.value], excluded: [...excluded.value],
    })
  }
  onMounted(() => { void loadAccounts(selected); void syncBulkJob() })
  onActivated(() => { resetValues(); void syncBulkJob() })
  onDeactivated(resetValues)
  onUnmounted(resetValues)
  return {
    text, accounts, selected, leverageKinds, leverageSelected, leverageValues, toggleLeverage, adjustMargin, margin, marginLocked,
    quotes, excluded, exclusionInput, filtersExpanded, allowedQuotes, excludedPairs,
    blockedReason, toggleQuote, addExclusions,
    submit, bulkResult, bulkRunning,
  }
}
