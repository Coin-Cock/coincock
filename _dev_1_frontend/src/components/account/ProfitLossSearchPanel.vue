<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import { parseProfitLossSearch } from './profitLossSearch'

const draft = defineModel('draft', { type: String, required: true })
const halfWidth = defineModel('halfWidth', { type: Boolean, required: true })
const props = defineProps({ chinese: Boolean })
const emit = defineEmits(['execute', 'collapse'])
const input = ref(null)
const mirror = ref(null)
const composing = ref(false)
const preview = computed(() => parseProfitLossSearch(draft.value, props.chinese && halfWidth.value))
const editorText = computed({
  get: () => preview.value.normalized,
  set: (value) => {
    const cursor = input.value.selectionStart
    // 编辑时只替换发生变化的部分，关闭半角转换后仍能看到原始标点。
    const previous = preview.value.normalized
    let left = 0
    let right = 0
    const commonLength = Math.min(previous.length, value.length)
    while (left < commonLength && previous[left] === value[left]) left++
    while (right < commonLength - left && previous.at(-1 - right) === value.at(-1 - right)) right++
    draft.value = draft.value.slice(0, left)
      + value.slice(left, value.length - right)
      + draft.value.slice(previous.length - right)
    nextTick(() => {
      if (input.value && value !== preview.value.normalized) {
        input.value.value = preview.value.normalized
        input.value.setSelectionRange(cursor, cursor)
      }
    })
  },
})
const rules = [
  { symbols: ['||', ','], key: 'ui.app.text.profit_loss_stats_search_or' },
  { symbols: ['&&', '+'], key: 'ui.app.text.profit_loss_stats_search_and' },
  { symbols: ['!'], key: 'ui.app.text.profit_loss_stats_search_not' },
  { symbols: ['(', ')'], key: 'ui.app.text.profit_loss_stats_search_group' },
]
const execute = () => {
  if (preview.value.valid) emit('execute', preview.value.program)
}
onMounted(() => input.value?.focus())
</script>

<template>
  <div class="ledger-search">
    <div class="ledger-search__editor" :class="{ composing }">
      <div ref="mirror" class="ledger-search__text mirror" aria-hidden="true"><span
        v-for="(token, index) in preview.inputTokens"
        :key="index"
        :class="{ operator: token.operator }"
      >{{ token.input }}</span></div>
      <textarea
        ref="input"
        v-model="editorText"
        rows="2"
        spellcheck="false"
        class="ledger-search__text"
        :placeholder="$t('ui.app.text.profit_loss_stats_records_search_placeholder')"
        @compositionstart="composing = true"
        @compositionend="composing = false"
        @scroll="mirror.scrollTop = $event.target.scrollTop"
        @keydown.enter.stop
      ></textarea>
    </div>

    <div class="ledger-search__buttons">
      <button type="button" class="profit-loss-stats__save-btn execute" :disabled="!preview.valid" @click="execute">
        {{ $t('ui.app.text.profit_loss_stats_search_run') }}
      </button>
      <InfoIcon align="right" width="345px">
        <div class="ledger-search__help">
          <div>{{ $t('ui.app.text.profit_loss_stats_search_intro') }}</div>
          <div v-for="rule in rules" :key="rule.key">
            <code v-for="symbol in rule.symbols" :key="symbol">{{ symbol }}</code>
            {{ $t(rule.key) }}
          </div>
          <div>{{ $t('ui.app.text.profit_loss_stats_search_example') }}</div>
          <div>{{ $t('ui.app.text.profit_loss_stats_search_keys') }}</div>
        </div>
      </InfoIcon>
      <FloatingTooltip v-if="chinese" width="310px" align="end" placement="bottom">
        <button
          type="button"
          class="profit-loss-stats__save-btn smart-btn smart-btn-unified"
          :class="{ active: halfWidth }"
          :aria-pressed="halfWidth"
          @click="halfWidth = !halfWidth"
        >{{ $t('ui.app.text.profit_loss_stats_search_half') }}</button>
        <template #content>{{ $t('ui.app.text.profit_loss_stats_search_half_hint') }}</template>
      </FloatingTooltip>
      <button type="button" class="profit-loss-stats__save-btn" @click="emit('collapse')">
        {{ $t('ui.app.text.profit_loss_stats_search_close') }}
      </button>
    </div>

    <div class="ledger-search__preview">
      <div>{{ $t('ui.app.text.profit_loss_stats_search_preview') }}</div>
      <div class="rule-expression">
        <span v-for="(token, index) in preview.tokens" :key="index" :class="token.operator ? 'rule-expression__operator' : 'rule-expression__term'">
          {{ token.text }}
        </span>
      </div>
      <div v-if="preview.tokens.length && !preview.valid" class="invalid" role="alert">
        {{ $t('ui.app.text.profit_loss_stats_search_invalid') }}
      </div>
    </div>
  </div>
</template>

<style scoped src="./profitLossButtons.css"></style>
<style scoped>
.ledger-search {
  min-width: 0;
  display: grid;
  gap: 8px;
  font-size: 12px;
}
.ledger-search__editor {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  background: var(--bg-input);
  border: 1px solid var(--border-color);
  border-radius: 6px;
}
.ledger-search__editor:focus-within { border-color: var(--accent-gold); }
.ledger-search__text {
  grid-area: 1 / 1;
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  min-height: 48px;
  max-height: 102px;
  padding: 6px 9px;
  margin: 0;
  border: 0;
  font: inherit;
  line-height: 18px;
  letter-spacing: 0.55px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  overflow-y: auto;
  scrollbar-width: thin;
  scrollbar-gutter: stable;
}
.mirror { color: var(--text-primary); pointer-events: none; scrollbar-color: transparent transparent; }
.mirror::after { content: '\200b'; }
.composing .mirror { visibility: hidden; }
.composing textarea.ledger-search__text { color: var(--text-primary); }
textarea.ledger-search__text {
  height: 100%;
  resize: none;
  background: transparent;
  color: transparent;
  caret-color: var(--text-primary);
  outline: 0;
  position: relative;
}
textarea.ledger-search__text::placeholder { color: var(--text-tertiary); }
.ledger-search__buttons {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}
.ledger-search__buttons .profit-loss-stats__save-btn { width: auto; height: auto; white-space: nowrap; }
.ledger-search__buttons .smart-btn { color: var(--text-secondary); background: var(--bg-input); }
.ledger-search__buttons .execute,
.ledger-search__buttons .execute:hover:not(:disabled) {
  color: var(--search-green, var(--accent-green-base));
  border-color: currentColor;
}
:global([data-theme='light'] .ledger-search) { --search-green: #087847; }
.ledger-search__buttons .execute:hover:not(:disabled) {
  background: color-mix(in srgb, currentColor 14%, transparent);
}
.ledger-search__help { display: grid; gap: 7px; line-height: 1.6; }
.ledger-search__help code {
  display: inline-block;
  padding: 0 0.6em;
  margin-inline-end: 4px;
  border-radius: 4px;
  background: color-mix(in srgb, var(--text-primary) 12%, transparent);
  color: var(--text-primary);
  font-weight: 700;
}
.ledger-search__preview {
  display: grid;
  min-width: 0;
  gap: 6px;
  background: var(--bg-input);
  color: var(--text-secondary);
  border-radius: 6px;
  padding: 8px 10px;
}
.operator { color: #63b6ff; }
:global([data-theme='light'] .ledger-search .operator) { color: #075eae; }
.invalid { color: var(--accent-red); }
</style>
