<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useBaseData } from '@/composables/app/useBaseData'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import {
  getSuggestedQuoteSymbolByPrefix,
  QUOTE_SYMBOL_HISTORY_UPDATED_EVENT,
  readQuoteSymbolHistory,
} from '@/utils/symbolHistory'

const props = defineProps({
  symbol: { type: [String, Number], default: '' },
  quoteCurrency: { type: [String, Number], default: '' },
  suggestedSymbol: { type: [String, Number], default: '' },
  exchangeId: { type: String, default: '' },
  selectedAccount: { type: String, default: '' },
  selectedAccountIsDemo: { type: [Boolean, String], default: false },
  selectionState: { type: Object, default: null },
  separator: { type: String, default: '-' },
  disabled: { type: Boolean, default: false },
  placeholder: { type: String, default: 'BTC' },
  quoteToggleSuffix: { type: String, default: '⇄' },
  showQuoteToggleSuffix: { type: Boolean, default: true },
  forceManualQuote: { type: Boolean, default: false },
})

const emit = defineEmits([
  'update:symbol',
  'update:quoteCurrency',
  'toggle-quote',
  'tab-complete',
  'enter',
])

const { convenientQuoteUnitEnabled } = useBaseData()
const baseInputRef = ref(null)
const quoteInputRef = ref(null)
const quoteSymbolHistory = ref([])
const suggestedQuoteSymbol = ref('')

const useManualQuoteInput = computed(() => props.forceManualQuote || !convenientQuoteUnitEnabled.value)

const normalizeQuoteSymbol = (value) => String(value || '').trim().toUpperCase()

const loadQuoteSymbolHistory = () => {
  quoteSymbolHistory.value = readQuoteSymbolHistory()
}

const updateSuggestedQuoteSymbol = () => {
  suggestedQuoteSymbol.value = ''
  if (!useManualQuoteInput.value) return
  const key = normalizeQuoteSymbol(props.quoteCurrency)
  if (!key) return

  const match = getSuggestedQuoteSymbolByPrefix(quoteSymbolHistory.value, key)
  if (match) suggestedQuoteSymbol.value = normalizeQuoteSymbol(match)
}

const handleQuoteSymbolHistoryUpdated = () => {
  loadQuoteSymbolHistory()
  updateSuggestedQuoteSymbol()
}

const focusInputAt = (input, index) => {
  if (!input) return
  nextTick(() => {
    input.focus()
    input.setSelectionRange(index, index)
  })
}

const focusAndSelectInput = (input) => {
  if (!input) return
  nextTick(() => {
    input.focus()
    input.select()
  })
}

const handleBaseKeydown = (event) => {
  const isManualQuoteMode = useManualQuoteInput.value
  if (event.key === 'Tab') {
    event.preventDefault()
    emit('tab-complete', event)
    if (isManualQuoteMode) focusAndSelectInput(quoteInputRef.value)
    return
  }
  if (event.key === 'Enter') {
    if (isManualQuoteMode) {
      event.preventDefault()
      focusAndSelectInput(quoteInputRef.value)
      return
    }
    emit('enter', event)
    return
  }
  if (
    isManualQuoteMode &&
    event.key === 'ArrowRight' &&
    !event.altKey &&
    !event.ctrlKey &&
    !event.metaKey &&
    !event.shiftKey
  ) {
    const input = event.target
    const textLength = String(input?.value ?? '').length
    if (input?.selectionStart === textLength && input?.selectionEnd === textLength) {
      event.preventDefault()
      focusInputAt(quoteInputRef.value, 0)
    }
  }
}

const handleQuoteKeydown = (event) => {
  if (event.key === 'Tab') {
    const nextQuote = normalizeQuoteSymbol(suggestedQuoteSymbol.value)
    if (!nextQuote) return
    event.preventDefault()
    emit('update:quoteCurrency', nextQuote)
    suggestedQuoteSymbol.value = ''
    return
  }
  if (event.key === 'Enter') {
    emit('enter', event)
    return
  }
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return

  const input = event.target
  const atStart = input?.selectionStart === 0 && input?.selectionEnd === 0
  if (event.key === 'ArrowLeft' && atStart) {
    event.preventDefault()
    focusInputAt(baseInputRef.value, String(props.symbol ?? '').length)
    return
  }
  if (event.key === 'Backspace' && atStart && !String(input?.value ?? '')) {
    event.preventDefault()
    focusInputAt(baseInputRef.value, String(props.symbol ?? '').length)
  }
}

const handleToggleQuote = () => {
  if (props.disabled || useManualQuoteInput.value) return
  emit('toggle-quote')
}

watch(
  [() => props.quoteCurrency, convenientQuoteUnitEnabled],
  () => {
    updateSuggestedQuoteSymbol()
  },
  { immediate: true },
)

onMounted(() => {
  loadQuoteSymbolHistory()
  updateSuggestedQuoteSymbol()
  if (typeof window !== 'undefined') {
    window.addEventListener(QUOTE_SYMBOL_HISTORY_UPDATED_EVENT, handleQuoteSymbolHistoryUpdated)
  }
})

onUnmounted(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener(QUOTE_SYMBOL_HISTORY_UPDATED_EVENT, handleQuoteSymbolHistoryUpdated)
  }
})
</script>

<template>
  <div
    class="input-wrapper smart-input-wrapper trade-pair-symbol-input"
    :class="{ 'is-manual-quote': !convenientQuoteUnitEnabled, disabled }"
  >
    <template v-if="!useManualQuoteInput">
      <input
        autocomplete="off"
        type="text"
        class="no-border symbol-input ghost-input"
        :value="suggestedSymbol"
        disabled
      />
      <input
        ref="baseInputRef"
        autocomplete="off"
        type="text"
        class="no-border symbol-input real-input"
        :placeholder="placeholder"
        :value="symbol"
        :disabled="disabled"
        @input="emit('update:symbol', $event.target.value)"
        @keydown="handleBaseKeydown"
      />
      <HyperliquidHip3SymbolBadge
        :symbol="String(symbol || '')"
        :exchange-id="exchangeId"
        :selected-account="selectedAccount"
        :selected-account-is-demo="selectedAccountIsDemo"
        :selection-state="selectionState"
      />
      <span class="separator">{{ separator }}</span>
      <div class="quote-toggle" @click="handleToggleQuote">
        <span>{{ quoteCurrency }}</span>
        <span v-if="showQuoteToggleSuffix && quoteToggleSuffix">{{ quoteToggleSuffix }}</span>
      </div>
    </template>

    <template v-else>
      <div class="trade-pair-symbol-input__manual-base">
        <input
          autocomplete="off"
          type="text"
          class="no-border symbol-input ghost-input"
          :value="suggestedSymbol"
          disabled
        />
        <input
          ref="baseInputRef"
          autocomplete="off"
          type="text"
          class="no-border symbol-input real-input trade-pair-symbol-input__manual-control"
          :placeholder="$t('ui.app.text.trade_pair_base_placeholder')"
          :value="symbol"
          :disabled="disabled"
          @input="emit('update:symbol', $event.target.value)"
          @keydown="handleBaseKeydown"
        />
      </div>
      <HyperliquidHip3SymbolBadge
        :symbol="String(symbol || '')"
        :exchange-id="exchangeId"
        :selected-account="selectedAccount"
        :selected-account-is-demo="selectedAccountIsDemo"
        :selection-state="selectionState"
      />
      <span class="trade-pair-symbol-input__divider" aria-hidden="true"></span>
      <div class="trade-pair-symbol-input__manual-quote">
        <input
          autocomplete="off"
          type="text"
          class="no-border symbol-input ghost-input"
          :value="suggestedQuoteSymbol"
          disabled
        />
        <input
          ref="quoteInputRef"
          autocomplete="off"
          type="text"
          class="no-border symbol-input real-input trade-pair-symbol-input__manual-control"
          :placeholder="$t('ui.app.text.trade_pair_quote_placeholder')"
          :value="quoteCurrency"
          :disabled="disabled"
          @input="emit('update:quoteCurrency', $event.target.value)"
          @keydown="handleQuoteKeydown"
        />
      </div>
    </template>
  </div>
</template>
