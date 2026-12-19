<script>
import { computed, defineComponent, ref } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { useI18n } from 'vue-i18n'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { useToast } from '@/composables/shared/useToast'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'
import api from '@/services/api/client'
import { useBaseData } from '@/composables/app/useBaseData'

export const normalizeBinanceUsdcPairSymbol = (value) =>
  String(value || '')
    .trim()
    .toUpperCase()
    .replace(/\s+/g, '')

export const normalizeBinanceUsdcPairList = (list) => {
  const source = Array.isArray(list) ? list : []
  const nextList = []

  source.forEach((item) => {
    const normalized = normalizeBinanceUsdcPairSymbol(item)
    if (!normalized || nextList.includes(normalized)) return
    nextList.push(normalized)
  })

  return nextList
}

const binanceUsdcPairs = ref([])
const binanceUsdcPairCount = ref(0)
const defaultBinanceUsdcPairCount = ref(0)
const binanceUsdcPairsLoaded = ref(false)
let binanceUsdcPairsLoadingPromise = null
const binanceUsdcPairsSaveSeq = createMutationSequence()

export const replaceBinanceUsdcPairsFromBackend = (payload) => {
  const symbols = normalizeBinanceUsdcPairList(payload?.symbols)
  binanceUsdcPairs.value = symbols
  binanceUsdcPairCount.value = Number(payload?.count) || symbols.length
  defaultBinanceUsdcPairCount.value =
    Number(payload?.default_count) || defaultBinanceUsdcPairCount.value || symbols.length
  binanceUsdcPairsLoaded.value = true
  return symbols
}

export const loadBinanceUsdcPairs = async ({ force = false } = {}) => {
  if (binanceUsdcPairsLoadingPromise && !force) return binanceUsdcPairsLoadingPromise

  binanceUsdcPairsLoadingPromise = api
    .get('/settings/binance-usdc-pairs')
    .then(({ data }) => replaceBinanceUsdcPairsFromBackend(data || {}))
    .finally(() => {
      binanceUsdcPairsLoadingPromise = null
    })

  return binanceUsdcPairsLoadingPromise
}

export const ensureBinanceUsdcPairsLoaded = () => {
  if (binanceUsdcPairsLoaded.value) return
  void loadBinanceUsdcPairs()
}

export const isBinanceUsdcPair = (symbol) =>
  binanceUsdcPairs.value.includes(normalizeBinanceUsdcPairSymbol(symbol))

export const resolveBinanceUsdcAutoQuoteCurrency = ({
  enabled,
  accountId,
  marketType,
  symbol,
  currentQuote,
  isPair = isBinanceUsdcPair,
} = {}) => {
  if (!enabled || !accountId || !symbol) return ''

  const exchange = String(accountId || '')
    .split('/')[0]
    .trim()
    .toLowerCase()
  if (exchange !== 'binance') return ''

  const { availableAccounts } = useBaseData()
  const account = availableAccounts.value.find((item) => item.id === accountId && !item.isBreak)
  if (account?.local_account_is_demo) return ''

  const normalizedMarketType = String(marketType || '')
    .trim()
    .toUpperCase()
  const normalizedQuote = String(currentQuote || '')
    .trim()
    .toUpperCase()

  if (
    !['FUTURES', 'FUTURE', 'SWAP', 'PERP', 'PERPETUAL', 'CONTRACT'].includes(
      normalizedMarketType,
    )
  ) {
    return ''
  }

  return isPair(normalizeBinanceUsdcPairSymbol(symbol))
    ? 'USDC'
    : normalizedQuote === 'USDC'
      ? 'USDT'
      : ''
}

export function useBinanceUsdcPairsState() {
  ensureBinanceUsdcPairsLoaded()
  return {
    binanceUsdcPairs,
    binanceUsdcPairCount,
    defaultBinanceUsdcPairCount,
    loadBinanceUsdcPairs,
    isBinanceUsdcPair,
  }
}

export default defineComponent({
  name: 'BinanceUsdcPairsSettingsView',
  components: {
    InfoIcon,
  },
  setup() {
    const draftSymbol = ref('')
    const actionFeedback = ref({ type: '', message: '' })
    const { t } = useI18n()
    const { addToast } = useToast()
    const {
      binanceUsdcPairs,
      binanceUsdcPairCount,
      defaultBinanceUsdcPairCount,
      loadBinanceUsdcPairs,
    } = useBinanceUsdcPairsState()

    const currentCountText = computed(
      () => `${binanceUsdcPairCount.value}/${defaultBinanceUsdcPairCount.value}`,
    )

    const setFeedback = (type, message) => {
      actionFeedback.value = {
        type: String(type || ''),
        message: String(message || ''),
      }
    }

    const refreshList = async ({ silent = false, force = true } = {}) => {
      if (!silent) setFeedback('', '')
      try {
        await loadBinanceUsdcPairs({ force })
        if (!silent) {
          setFeedback('success', t('ui.app.text.settings_binance_usdc_pairs_loaded_message'))
        }
      } catch (error) {
        setFeedback(
          'error',
          error?.response?.data?.detail || t('ui.app.text.settings_binance_usdc_pairs_load_failed'),
        )
      }
    }

    const handleAdd = async () => {
      const normalized = normalizeBinanceUsdcPairSymbol(draftSymbol.value)
      if (!normalized) {
        setFeedback('warning', t('ui.app.text.settings_binance_usdc_pairs_invalid_message'))
        return
      }

      setFeedback('', '')
      const previousSymbols = [...binanceUsdcPairs.value]
      const previousCount = binanceUsdcPairCount.value
      const seq = binanceUsdcPairsSaveSeq.next()
      const optimisticSymbols = normalizeBinanceUsdcPairList([...previousSymbols, normalized])
      binanceUsdcPairs.value = optimisticSymbols
      binanceUsdcPairCount.value = optimisticSymbols.length
      try {
        const { data } = await api.post('/settings/binance-usdc-pairs', { symbol: normalized })
        if (binanceUsdcPairsSaveSeq.isCurrent(seq)) {
          replaceBinanceUsdcPairsFromBackend(data || {})
        }
        draftSymbol.value = ''
        setFeedback(
          'success',
          t('ui.app.text.settings_binance_usdc_pairs_added_message', { p0: normalized }),
        )
      } catch (error) {
        if (binanceUsdcPairsSaveSeq.isCurrent(seq)) {
          binanceUsdcPairs.value = previousSymbols
          binanceUsdcPairCount.value = previousCount
        }
        setFeedback(
          'error',
          error?.response?.data?.detail || t('ui.app.text.settings_binance_usdc_pairs_invalid_message'),
        )
      }
    }

    const handleRemove = async (symbol) => {
      setFeedback('', '')
      const previousSymbols = [...binanceUsdcPairs.value]
      const previousCount = binanceUsdcPairCount.value
      const seq = binanceUsdcPairsSaveSeq.next()
      const optimisticSymbols = previousSymbols.filter((item) => item !== symbol)
      binanceUsdcPairs.value = optimisticSymbols
      binanceUsdcPairCount.value = optimisticSymbols.length
      try {
        const { data } = await api.delete(`/settings/binance-usdc-pairs/${encodeURIComponent(symbol)}`)
        if (binanceUsdcPairsSaveSeq.isCurrent(seq)) {
          replaceBinanceUsdcPairsFromBackend(data || {})
        }
        setFeedback(
          'success',
          t('ui.app.text.settings_binance_usdc_pairs_removed_message', { p0: symbol }),
        )
      } catch (error) {
        if (binanceUsdcPairsSaveSeq.isCurrent(seq)) {
          binanceUsdcPairs.value = previousSymbols
          binanceUsdcPairCount.value = previousCount
        }
        setFeedback(
          'error',
          error?.response?.data?.detail || t('ui.app.text.settings_binance_usdc_pairs_invalid_message'),
        )
      }
    }

    const handleReset = async () => {
      setFeedback('', '')
      const previousSymbols = [...binanceUsdcPairs.value]
      const previousCount = binanceUsdcPairCount.value
      const seq = binanceUsdcPairsSaveSeq.next()
      binanceUsdcPairs.value = []
      binanceUsdcPairCount.value = 0
      try {
        const { data } = await api.post('/settings/binance-usdc-pairs/reset')
        if (binanceUsdcPairsSaveSeq.isCurrent(seq)) {
          replaceBinanceUsdcPairsFromBackend(data || {})
        }
        setFeedback('success', t('ui.app.text.settings_binance_usdc_pairs_reset_message'))
      } catch (error) {
        if (binanceUsdcPairsSaveSeq.isCurrent(seq)) {
          binanceUsdcPairs.value = previousSymbols
          binanceUsdcPairCount.value = previousCount
        }
        setFeedback(
          'error',
          error?.response?.data?.detail || t('ui.app.text.settings_binance_usdc_pairs_reset_failed'),
        )
      }
    }

    onMounted(() => {
      return refreshList({ silent: true })
    })

    return {
      actionFeedback,
      draftSymbol,
      binanceUsdcPairs,
      currentCountText,
      handleAdd,
      handleRemove,
      handleReset,
      refreshList,
    }
  },
})
</script>

<template>
  <section class="trade-panel binance-usdc-settings">
    <div class="binance-usdc-settings__header">
      <div class="premium-setting-title-row">
        <h2 class="binance-usdc-settings__title">
          {{ $t('ui.app.text.settings_binance_usdc_pairs_title') }}
        </h2>
        <InfoIcon width="420px" align="right">
          <div class="tt-desc premium-setting-tooltip-text">
            {{ $t('ui.app.text.settings_binance_usdc_pairs_description') }}
          </div>
        </InfoIcon>
      </div>
    </div>

    <div class="binance-usdc-settings__controls-row">
      <div class="binance-usdc-settings__toolbar">
        <div class="input-wrapper settings-inline-input-shell binance-usdc-settings__input">
          <input
            v-model.trim="draftSymbol"
            type="text"
            class="no-border symbol-input"
            :placeholder="$t('ui.app.text.settings_binance_usdc_pairs_input_placeholder')"
            spellcheck="false"
            @keydown.enter.prevent="handleAdd"
          />
        </div>

        <button
          type="button"
          class="account-radio-label binance-usdc-settings__action-btn"
          @click="handleAdd"
        >
          {{ $t('ui.app.text.settings_binance_usdc_pairs_add_button') }}
        </button>

        <button
          type="button"
          class="account-radio-label binance-usdc-settings__action-btn"
          @click="handleReset"
        >
          {{ $t('ui.app.text.settings_binance_usdc_pairs_reset_button') }}
        </button>
      </div>

      <div class="binance-usdc-settings__summary">
        <div class="binance-usdc-settings__summary-item">
          <span class="binance-usdc-settings__summary-label">
            {{ $t('ui.app.text.settings_binance_usdc_pairs_current_count') }}
          </span>
          <span class="binance-usdc-settings__summary-value">{{ currentCountText }}</span>
        </div>
      </div>
    </div>

    <div
      v-if="actionFeedback.message"
      class="binance-usdc-settings__feedback"
      :class="`is-${actionFeedback.type || 'info'}`"
    >
      {{ actionFeedback.message }}
    </div>

    <div v-if="binanceUsdcPairs.length" class="binance-usdc-settings__list">
      <div
        v-for="symbol in binanceUsdcPairs"
        :key="symbol"
        class="binance-usdc-settings__chip account-radio-label settings-panel-preferences__chip-label"
      >
        <span class="binance-usdc-settings__chip-text">{{ symbol }}</span>
        <button
          type="button"
          class="binance-usdc-settings__chip-remove"
          :title="$t('ui.app.text.settings_binance_usdc_pairs_remove_button')"
          @click="handleRemove(symbol)"
        >
          ×
        </button>
      </div>
    </div>

    <div v-else class="binance-usdc-settings__empty">
      {{ $t('ui.app.text.settings_binance_usdc_pairs_empty') }}
    </div>
  </section>
</template>

<style scoped>
.binance-usdc-settings {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 16px;
}

.binance-usdc-settings__header {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.binance-usdc-settings__title {
  margin: 0;
  font-size: 18px;
  line-height: 1.15;
  color: var(--text-primary);
}

.binance-usdc-settings__description {
  margin: 0;
  font-size: 12px;
  line-height: 1.55;
  color: var(--text-secondary);
  white-space: pre-wrap;
}

.binance-usdc-settings__controls-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 16px;
}

.binance-usdc-settings__summary {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-left: auto;
  justify-content: flex-end;
}

.binance-usdc-settings__summary-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  font-size: 11px;
}

.binance-usdc-settings__summary-label {
  color: var(--text-secondary);
}

.binance-usdc-settings__summary-value {
  color: var(--text-primary);
  font-weight: 700;
}

.binance-usdc-settings__toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  flex: 1 1 420px;
}

.binance-usdc-settings__input {
  width: 226px;
  height: auto;
  min-height: 0;
  padding: 3px 12px;
}

.binance-usdc-settings__input input.no-border {
  height: auto;
  line-height: 1.2;
}

.binance-usdc-settings__action-btn {
  white-space: nowrap;
}

.binance-usdc-settings__feedback {
  padding: 6px 8px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  font-size: 11px;
  line-height: 1.45;
}

.binance-usdc-settings__feedback.is-success {
  color: var(--accent-green);
}

.binance-usdc-settings__feedback.is-warning,
.binance-usdc-settings__feedback.is-error {
  color: var(--accent-red);
}

.binance-usdc-settings__list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.binance-usdc-settings__chip-remove {
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: 12px;
  line-height: 1;
  padding: 0;
}

.binance-usdc-settings__chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: default;
}

.binance-usdc-settings__chip-text {
  color: inherit;
}

.binance-usdc-settings__chip,
.binance-usdc-settings__chip-text {
  color: #fff;
}

.binance-usdc-settings__chip-remove:hover {
  color: var(--accent-red);
}

.binance-usdc-settings__empty {
  font-size: 12px;
  color: var(--text-secondary);
}
</style>
