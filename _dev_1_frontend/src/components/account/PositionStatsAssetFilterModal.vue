<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { tGlobal } from '@/i18n'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'

const MODE_BLACKLIST = 'blacklist'
const MODE_WHITELIST = 'whitelist'
const MODE_KEYS = Object.freeze([MODE_BLACKLIST, MODE_WHITELIST])

const props = defineProps({
  accountOptions: {
    type: Array,
    default: () => [],
  },
  sections: {
    type: Array,
    default: () => [],
  },
  assetFilter: {
    type: Object,
    default: () => ({}),
  },
  saving: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['close', 'save'])

const modalRef = ref(null)
const dragOffset = ref({ x: 0, y: 0 })
const dragState = ref(null)
const selectedAccountId = ref('')
const symbolDraft = ref('')
const symbolInputFocused = ref(false)
const draft = ref(normalizeAssetFilter(props.assetFilter))
const baselineSignature = ref(assetFilterSignature(draft.value))

const modeOptions = computed(() => [
  {
    id: MODE_BLACKLIST,
    label: tGlobal('ui.app.text.position_stats_asset_filter_blacklist_mode'),
  },
  {
    id: MODE_WHITELIST,
    label: tGlobal('ui.app.text.position_stats_asset_filter_whitelist_mode'),
  },
])

const selectableAccounts = computed(() =>
  (Array.isArray(props.accountOptions) ? props.accountOptions : [])
    .filter((account) => isRealAccountOption(account))
    .map((account) => ({
      id: String(account.id || '').trim(),
      name: String(account.name || account.account_desc || account.account || account.id || '').trim(),
    })),
)

const accountNameMap = computed(() => {
  const map = new Map()
  selectableAccounts.value.forEach((account) => {
    map.set(account.id, account.name || account.id)
  })
  return map
})

const activeMode = computed(() => normalizeMode(draft.value.mode))
const activeItems = computed(() => normalizeItems(draft.value[activeMode.value]))
const accountSymbolSuggestions = computed(() => collectAccountSymbolSuggestions(selectedAccountId.value))
const filteredSymbolSuggestions = computed(() => {
  const query = normalizedSymbolDraft.value.toLocaleLowerCase()
  if (!query) return []
  return accountSymbolSuggestions.value
    .filter((symbol) => symbol.toLocaleLowerCase().includes(query))
    .sort((left, right) => {
      const leftText = left.toLocaleLowerCase()
      const rightText = right.toLocaleLowerCase()
      const leftStarts = leftText.startsWith(query)
      const rightStarts = rightText.startsWith(query)
      if (leftStarts !== rightStarts) return leftStarts ? -1 : 1
      return left.localeCompare(right)
    })
    .slice(0, 8)
})
const inlineSymbolCompletion = computed(() => {
  const query = normalizedSymbolDraft.value
  const suggestion = filteredSymbolSuggestions.value[0] || ''
  if (!query || !suggestion) return ''
  return suggestion.toLocaleLowerCase().startsWith(query.toLocaleLowerCase())
    ? suggestion.slice(query.length)
    : ''
})
const activeAccountColumnWidth = computed(() => {
  const longestNameWidth = activeItems.value.reduce((maxWidth, item) => {
    return Math.max(maxWidth, estimateTextWidth(accountName(item.account_id)))
  }, estimateTextWidth(tGlobal('ui.app.text.position_stats_asset_filter_account_header')))
  return Math.min(154, Math.max(74, Math.ceil(longestNameWidth + 14)))
})
const isDirty = computed(() => assetFilterSignature(draft.value) !== baselineSignature.value)
const normalizedSymbolDraft = computed(() => String(symbolDraft.value || '').trim().slice(0, 128))
const canAddItem = computed(
  () => Boolean(selectedAccountId.value && normalizedSymbolDraft.value) && !props.saving,
)
const canSave = computed(() => isDirty.value && !props.saving)
const showSymbolSuggestions = computed(
  () => symbolInputFocused.value && Boolean(selectedAccountId.value) && filteredSymbolSuggestions.value.length > 0,
)
const showInlineSymbolCompletion = computed(
  () => symbolInputFocused.value && Boolean(inlineSymbolCompletion.value),
)

onMounted(() => {
  window.addEventListener('beforeunload', handleBeforeUnload)
})

onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', handleBeforeUnload)
  stopDrag()
})

function normalizeMode(value) {
  const normalized = String(value || '').trim().toLowerCase()
  return MODE_KEYS.includes(normalized) ? normalized : MODE_BLACKLIST
}

function isRealAccountOption(account) {
  const id = String(account?.id || '').trim()
  if (!id) return false
  if (account?.isBreak || account?.isLayoutSpacer || account?.isEmptyRow) return false
  return !id.startsWith('api-account-layout-') && !id.startsWith('trading-panel-visible-')
}

function estimateTextWidth(value) {
  return [...String(value || '')].reduce((width, char) => {
    if (/[\u2E80-\u9FFF\uF900-\uFAFF]/u.test(char)) return width + 13
    if (/[A-Z0-9]/.test(char)) return width + 7.4
    return width + 6.4
  }, 0)
}

function collectAccountSymbolSuggestions(accountId) {
  const normalizedAccountId = String(accountId || '').trim()
  const selectedAccountName = normalizedAccountId ? accountName(normalizedAccountId) : ''
  const suggestions = []
  const seen = new Set()
  ;(Array.isArray(props.sections) ? props.sections : []).forEach((section) => {
    ;(Array.isArray(section?.items) ? section.items : []).forEach((item) => {
      const rows = Array.isArray(item?.runtimeContributionRows) ? item.runtimeContributionRows : []
      const components = Array.isArray(item?.components) ? item.components : []
      const length = Math.max(rows.length, components.length)
      for (let index = 0; index < length; index += 1) {
        const row = rows[index] || {}
        const component = components[index] || {}
        const componentAccountId = String(
          component?.accountId || component?.account_id || component?.account || '',
        ).trim()
        const rowAccountName = String(row?.accountNameLabel || '').trim()
        if (normalizedAccountId) {
          if (componentAccountId) {
            if (componentAccountId !== normalizedAccountId) continue
          } else if (rowAccountName && rowAccountName !== selectedAccountName) {
            continue
          } else if (!rowAccountName) {
            continue
          }
        }
        const symbol = String(
          row?.symbolLabel ||
            component?.symbolLabel ||
            component?.displaySymbol ||
            component?.displayName ||
            component?.symbol ||
            '',
        ).trim()
        const key = symbol.toLocaleLowerCase()
        if (!symbol || seen.has(key)) continue
        seen.add(key)
        suggestions.push(symbol)
      }
    })
  })
  return suggestions
}

function normalizeItems(items) {
  const rows = []
  const seen = new Set()
  ;(Array.isArray(items) ? items : []).forEach((item) => {
    const accountId = String(item?.account_id || item?.accountId || '').trim()
    const symbol = String(item?.symbol || '').trim().slice(0, 128)
    if (!accountId || !symbol) return
    const key = `${accountId}\u0000${symbol.toLocaleLowerCase()}`
    if (seen.has(key)) return
    seen.add(key)
    rows.push({ account_id: accountId, symbol })
  })
  return rows
}

function normalizeAssetFilter(value) {
  const source = value && typeof value === 'object' ? value : {}
  return {
    mode: normalizeMode(source.mode),
    blacklist: normalizeItems(source.blacklist),
    whitelist: normalizeItems(source.whitelist),
  }
}

function assetFilterSignature(value) {
  const normalized = normalizeAssetFilter(value)
  return JSON.stringify(normalized)
}

function accountName(accountId) {
  return accountNameMap.value.get(accountId) || accountId || '--'
}

function setMode(mode) {
  draft.value = {
    ...draft.value,
    mode: normalizeMode(mode),
  }
}

function handleSymbolInput(event) {
  symbolDraft.value = String(event?.target?.value || '').slice(0, 128)
}

function completeSymbolDraft(event) {
  const suggestion = filteredSymbolSuggestions.value[0]
  if (!suggestion) return
  event.preventDefault()
  symbolDraft.value = suggestion
}

function selectSymbolSuggestion(symbol) {
  symbolDraft.value = String(symbol || '').slice(0, 128)
  symbolInputFocused.value = false
}

function addItem() {
  if (!canAddItem.value) return
  const mode = activeMode.value
  const nextItem = {
    account_id: selectedAccountId.value,
    symbol: normalizedSymbolDraft.value,
  }
  const duplicateKey = `${nextItem.account_id}\u0000${nextItem.symbol.toLocaleLowerCase()}`
  const nextItems = [
    nextItem,
    ...normalizeItems(draft.value[mode]).filter(
      (item) => `${item.account_id}\u0000${item.symbol.toLocaleLowerCase()}` !== duplicateKey,
    ),
  ]
  draft.value = {
    ...draft.value,
    [mode]: nextItems,
  }
  symbolDraft.value = ''
}

function removeItem(index) {
  const mode = activeMode.value
  const nextItems = normalizeItems(draft.value[mode]).filter((_, itemIndex) => itemIndex !== index)
  draft.value = {
    ...draft.value,
    [mode]: nextItems,
  }
}

function requestClose() {
  if (isDirty.value && !window.confirm(tGlobal('ui.app.text.position_stats_asset_filter_discard_confirm'))) {
    return
  }
  emit('close')
}

function saveChanges() {
  if (!canSave.value) return
  const payload = normalizeAssetFilter(draft.value)
  emit('save', payload)
}

function handleBeforeUnload(event) {
  if (!isDirty.value) return
  event.preventDefault()
  event.returnValue = ''
}

function startDrag(event) {
  if (event.button !== 0) return
  const rect = modalRef.value?.getBoundingClientRect?.()
  dragState.value = {
    startX: event.clientX,
    startY: event.clientY,
    offsetX: dragOffset.value.x,
    offsetY: dragOffset.value.y,
    width: rect?.width || 0,
    height: rect?.height || 0,
  }
  document.addEventListener('mousemove', handleDragMove)
  document.addEventListener('mouseup', stopDrag)
}

function handleDragMove(event) {
  const state = dragState.value
  if (!state) return
  dragOffset.value = {
    x: state.offsetX + event.clientX - state.startX,
    y: state.offsetY + event.clientY - state.startY,
  }
}

function stopDrag() {
  dragState.value = null
  document.removeEventListener('mousemove', handleDragMove)
  document.removeEventListener('mouseup', stopDrag)
}
</script>

<template>
  <div class="position-stats-asset-filter-modal" role="presentation">
    <div
      ref="modalRef"
      class="position-stats-asset-filter-modal__window"
      :style="{ transform: `translate(${dragOffset.x}px, ${dragOffset.y}px)` }"
      role="dialog"
      aria-modal="true"
      :aria-label="$t('ui.app.text.position_stats_asset_filter_title')"
    >
        <div class="position-stats-asset-filter-modal__header" @mousedown="startDrag">
          <h3>{{ $t('ui.app.text.position_stats_asset_filter_title') }}</h3>
          <button
            type="button"
            class="position-stats-asset-filter-modal__close-btn"
            :aria-label="$t('ui.app.text.position_stats_asset_filter_cancel_button')"
            @mousedown.stop
            @click="requestClose"
          >
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div class="position-stats-asset-filter-modal__body">
          <div class="position-stats-asset-filter-modal__mode-tabs">
            <button
              v-for="option in modeOptions"
              :key="option.id"
              type="button"
              class="position-stats-asset-filter-modal__mode-btn"
              :class="{ 'is-active': activeMode === option.id }"
              :aria-pressed="activeMode === option.id"
              @click="setMode(option.id)"
            >
              {{ option.label }}
            </button>
          </div>

          <div class="position-stats-asset-filter-modal__add-row">
            <select
              v-option-title
              v-model="selectedAccountId"
              class="position-stats-asset-filter-modal__select"
              :disabled="saving"
            >
              <option value="">{{ $t('ui.app.text.position_stats_asset_filter_account_placeholder') }}</option>
              <option v-for="account in selectableAccounts" :key="account.id" :value="account.id">
                {{ account.name }}
              </option>
            </select>
            <div class="position-stats-asset-filter-modal__input-wrap">
              <div
                v-if="showInlineSymbolCompletion"
                class="position-stats-asset-filter-modal__inline-completion"
                aria-hidden="true"
              >
                <span class="position-stats-asset-filter-modal__inline-completion-prefix">{{ symbolDraft }}</span><span>{{ inlineSymbolCompletion }}</span>
              </div>
              <input
                class="position-stats-asset-filter-modal__input"
                :value="symbolDraft"
                :placeholder="$t('ui.app.text.position_stats_asset_filter_symbol_placeholder')"
                maxlength="128"
                autocomplete="off"
                :disabled="saving"
                @input="handleSymbolInput"
                @focus="symbolInputFocused = true"
                @blur="symbolInputFocused = false"
                @keydown.tab="completeSymbolDraft"
                @keydown.enter.prevent="addItem"
              />
              <div v-if="showSymbolSuggestions" class="position-stats-asset-filter-modal__suggestions">
                <button
                  v-for="symbol in filteredSymbolSuggestions"
                  :key="symbol"
                  type="button"
                  class="position-stats-asset-filter-modal__suggestion"
                  v-option-title
                  @mousedown.prevent="selectSymbolSuggestion(symbol)"
                >
                  {{ symbol }}
                </button>
              </div>
            </div>
            <button
              type="button"
              class="position-stats-asset-filter-modal__add-btn"
              :disabled="!canAddItem"
              @click="addItem"
            >
              {{ $t('ui.app.text.position_stats_asset_filter_add_button') }}
            </button>
          </div>

          <div
            class="position-stats-asset-filter-modal__list-box"
            :style="{ '--position-stats-asset-filter-account-column-width': `${activeAccountColumnWidth}px` }"
          >
            <div class="position-stats-asset-filter-modal__list-header">
              <span class="position-stats-asset-filter-modal__header-cell">
                {{ $t('ui.app.text.position_stats_asset_filter_account_header') }}
              </span>
              <span class="position-stats-asset-filter-modal__header-cell">
                {{ $t('ui.app.text.position_stats_asset_filter_symbol_header') }}
              </span>
              <span class="position-stats-asset-filter-modal__header-cell position-stats-asset-filter-modal__header-cell--delete">
                {{ $t('ui.app.text.position_stats_asset_filter_delete_header') }}
              </span>
            </div>
            <div v-if="activeItems.length" class="position-stats-asset-filter-modal__list">
              <div
                v-for="(item, index) in activeItems"
                :key="`${item.account_id}-${item.symbol}-${index}`"
                class="position-stats-asset-filter-modal__item"
              >
                <FloatingTooltip
                  placement="top"
                  align="start"
                  tooltip-class="compact-floating-tooltip"
                  trigger-tag="span"
                  trigger-class="position-stats-asset-filter-modal__cell position-stats-asset-filter-modal__cell--account"
                >
                  <span>{{ accountName(item.account_id) }}</span>
                  <template #content>
                    <span class="tt-desc">{{ accountName(item.account_id) }}</span>
                  </template>
                </FloatingTooltip>
                <FloatingTooltip
                  placement="top"
                  align="start"
                  tooltip-class="compact-floating-tooltip"
                  trigger-tag="span"
                  trigger-class="position-stats-asset-filter-modal__cell position-stats-asset-filter-modal__cell--symbol"
                >
                  <span>{{ item.symbol }}</span>
                  <template #content>
                    <span class="tt-desc">{{ item.symbol }}</span>
                  </template>
                </FloatingTooltip>
                <button
                  type="button"
                  class="position-stats-asset-filter-modal__remove-btn"
                  :aria-label="$t('ui.app.text.position_stats_asset_filter_remove_button')"
                  :disabled="saving"
                  @click="removeItem(index)"
                >
                  <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                    <path d="M18 6 6 18M6 6l12 12" />
                  </svg>
                </button>
              </div>
            </div>
            <div v-else class="position-stats-asset-filter-modal__empty">
              {{ $t('ui.app.text.position_stats_asset_filter_empty') }}
            </div>
          </div>
        </div>

        <div class="position-stats-asset-filter-modal__footer">
          <button
            type="button"
            class="position-stats-asset-filter-modal__save-btn"
            :disabled="!canSave"
            @click="saveChanges"
          >
            {{ $t('ui.app.text.position_stats_asset_filter_save_button') }}
          </button>
        </div>
      </div>
  </div>
</template>

<style scoped>
.position-stats-asset-filter-modal {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, 0.6);
}

.position-stats-asset-filter-modal__window {
  width: min(430px, calc(100vw - 28px));
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--bg-card);
  color: var(--text-primary);
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.4);
  will-change: transform;
}

.position-stats-asset-filter-modal__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 32px;
  padding: 5px 8px 5px 12px;
  border-bottom: 1px solid var(--border-color);
  background: var(--bg-header);
  cursor: grab;
  user-select: none;
}

.position-stats-asset-filter-modal__header:active {
  cursor: grabbing;
}

.position-stats-asset-filter-modal__header h3 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.15;
}

.position-stats-asset-filter-modal__close-btn,
.position-stats-asset-filter-modal__remove-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: color 0.16s ease, background-color 0.16s ease;
}

.position-stats-asset-filter-modal__close-btn {
  width: 22px;
  height: 22px;
  border-radius: 5px;
}

.position-stats-asset-filter-modal__close-btn:hover,
.position-stats-asset-filter-modal__remove-btn:hover:not(:disabled) {
  color: var(--accent-red);
  background: color-mix(in srgb, var(--accent-red) 10%, transparent);
}

.position-stats-asset-filter-modal__close-btn svg,
.position-stats-asset-filter-modal__remove-btn svg {
  width: 15px;
  height: 15px;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
}

.position-stats-asset-filter-modal__body {
  display: grid;
  gap: 10px;
  padding: 14px 14px 10px;
}

.position-stats-asset-filter-modal__mode-tabs {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  height: 28px;
  gap: 3px;
  padding: 3px;
  border-radius: 6px;
  background: var(--bg-segment);
}

.position-stats-asset-filter-modal__mode-btn,
.position-stats-asset-filter-modal__add-btn,
.position-stats-asset-filter-modal__save-btn {
  height: 28px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 0.16s ease, background-color 0.16s ease, color 0.16s ease;
}

.position-stats-asset-filter-modal__mode-btn {
  height: 100%;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--text-secondary);
}

.position-stats-asset-filter-modal__mode-btn + .position-stats-asset-filter-modal__mode-btn {
  border-left: none;
}

.position-stats-asset-filter-modal__mode-btn.is-active {
  color: var(--text-primary);
  background: var(--bg-segment-active);
  box-shadow: var(--shadow-segment);
}

.position-stats-asset-filter-modal__select,
.position-stats-asset-filter-modal__input {
  width: 100%;
  min-width: 0;
  height: 30px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-primary);
  font-size: 12px;
  outline: none;
}

.position-stats-asset-filter-modal__select {
  padding: 0 16px 0 8px;
}

.position-stats-asset-filter-modal__input {
  padding: 0 9px;
}

.position-stats-asset-filter-modal__input-wrap {
  position: relative;
  min-width: 0;
  border-radius: 6px;
  background: var(--bg-input);
}

.position-stats-asset-filter-modal__input-wrap .position-stats-asset-filter-modal__input {
  position: relative;
  z-index: 1;
  background: transparent;
}

.position-stats-asset-filter-modal__inline-completion {
  position: absolute;
  inset: 0;
  z-index: 0;
  display: flex;
  align-items: center;
  min-width: 0;
  padding: 0 9px;
  color: var(--text-tertiary);
  font-size: 12px;
  line-height: 30px;
  white-space: nowrap;
  overflow: hidden;
  pointer-events: none;
}

.position-stats-asset-filter-modal__inline-completion-prefix {
  color: transparent;
}

.position-stats-asset-filter-modal__select:focus,
.position-stats-asset-filter-modal__input:focus {
  border-color: var(--accent-gold);
}

.position-stats-asset-filter-modal__add-row {
  display: grid;
  grid-template-columns: 154px minmax(0, 1fr) max-content;
  gap: 6px;
}

.position-stats-asset-filter-modal__add-btn {
  min-width: 0;
  padding: 0 5px;
}

.position-stats-asset-filter-modal__suggestions {
  position: absolute;
  top: calc(100% + 3px);
  right: 0;
  left: 0;
  z-index: 10;
  display: grid;
  max-height: 152px;
  overflow-y: auto;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-card);
  box-shadow: 0 10px 22px rgba(0, 0, 0, 0.28);
}

.position-stats-asset-filter-modal__suggestion {
  min-width: 0;
  height: 26px;
  padding: 0 9px;
  border: none;
  background: transparent;
  color: var(--text-primary);
  font-size: 12px;
  text-align: left;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}

.position-stats-asset-filter-modal__suggestion:hover,
.position-stats-asset-filter-modal__suggestion:focus-visible {
  background: color-mix(in srgb, var(--bg-segment-active) 72%, transparent);
}

.position-stats-asset-filter-modal__add-btn:disabled,
.position-stats-asset-filter-modal__save-btn:disabled,
.position-stats-asset-filter-modal__remove-btn:disabled {
  opacity: 0.48;
  cursor: not-allowed;
}

.position-stats-asset-filter-modal__list-box {
  min-height: 126px;
  max-height: 190px;
  overflow-y: auto;
  border: 1px solid color-mix(in srgb, var(--border-color) 84%, transparent);
  border-radius: 7px;
  background: color-mix(in srgb, var(--bg-input) 58%, transparent);
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.position-stats-asset-filter-modal__list-header {
  position: sticky;
  top: 0;
  z-index: 1;
  display: grid;
  grid-template-columns:
    var(--position-stats-asset-filter-account-column-width, 124px)
    minmax(0, 1fr)
    24px;
  align-items: center;
  gap: 8px;
  min-height: 26px;
  padding: 0 11px 0 14px;
  border-bottom: 1px solid color-mix(in srgb, var(--border-color) 72%, transparent);
  background: color-mix(in srgb, var(--bg-header) 84%, var(--bg-input) 16%);
  color: var(--text-tertiary);
  font-size: 11px;
  font-weight: 600;
}

.position-stats-asset-filter-modal__header-cell {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  justify-self: start;
  text-align: left;
}

.position-stats-asset-filter-modal__header-cell--delete {
  width: 24px;
  justify-self: center;
  text-align: center;
}

.position-stats-asset-filter-modal__list-box::-webkit-scrollbar {
  width: 4px;
}

.position-stats-asset-filter-modal__list-box::-webkit-scrollbar-track {
  background: transparent;
}

.position-stats-asset-filter-modal__list-box::-webkit-scrollbar-thumb {
  border-radius: 4px;
  background-color: var(--text-tertiary);
}

.position-stats-asset-filter-modal__list-box::-webkit-scrollbar-thumb:hover {
  background-color: var(--text-secondary);
}

.position-stats-asset-filter-modal__list {
  display: grid;
  gap: 3px;
  padding: 6px;
}

.position-stats-asset-filter-modal__item {
  display: grid;
  grid-template-columns:
    var(--position-stats-asset-filter-account-column-width, 124px)
    minmax(0, 1fr)
    24px;
  align-items: center;
  gap: 8px;
  min-height: 28px;
  padding: 0 5px 0 8px;
  border-radius: 6px;
  color: var(--text-primary);
  font-size: 12px;
}

.position-stats-asset-filter-modal__item:hover {
  background: rgba(148, 163, 184, 0.1);
}

:deep(.position-stats-asset-filter-modal__cell) {
  display: inline-block;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

:deep(.position-stats-asset-filter-modal__cell--account) {
  width: var(--position-stats-asset-filter-account-column-width, 124px);
  color: var(--text-secondary);
}

:deep(.position-stats-asset-filter-modal__cell--symbol) {
  width: 100%;
  color: var(--text-primary);
}

.position-stats-asset-filter-modal__remove-btn {
  width: 22px;
  height: 22px;
  border-radius: 5px;
  justify-self: center;
}

.position-stats-asset-filter-modal__empty {
  display: grid;
  min-height: 124px;
  place-items: center;
  color: var(--text-tertiary);
  font-size: 12px;
}

.position-stats-asset-filter-modal__footer {
  display: flex;
  justify-content: flex-end;
  padding: 0 14px 14px;
}

.position-stats-asset-filter-modal__save-btn {
  min-width: 92px;
  border-color: var(--accent-gold);
  color: var(--accent-gold);
  background: transparent;
}

.position-stats-asset-filter-modal__save-btn:hover:not(:disabled) {
  background: color-mix(in srgb, var(--accent-gold) 12%, transparent);
}

@media (max-width: 460px) {
  .position-stats-asset-filter-modal__item {
    grid-template-columns: 104px minmax(0, 1fr) 24px;
  }

  .position-stats-asset-filter-modal__list-header {
    grid-template-columns: 104px minmax(0, 1fr) 24px;
  }

  :deep(.position-stats-asset-filter-modal__cell--account) {
    width: 104px;
  }

  :deep(.position-stats-asset-filter-modal__cell--symbol) {
    width: 100%;
  }
}
</style>
