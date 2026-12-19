<script setup>
import { computed, reactive, ref, watch } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import ConditionMultiSelect from '@/components/shared/ConditionMultiSelect.vue'
import CloseAllSegmented from '../closeall/CloseAllSegmented.vue'
import CloseAllFilter from '../closeall/CloseAllFilter.vue'
import CloseAllHelp from '../closeall/CloseAllHelp.vue'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import {
  CLOSE_ALL_BASES,
  closeAllDefaultConfig,
  closeAllQuotes,
  closeAllExcludedPairs,
  applyCloseAllQuoteUnit,
  closeAllText as text,
} from '../closeall/closeAllConfig'

const props = defineProps({
  mode: { type: String, default: 'STANDALONE' },
  selectedAccount: String,
  availableAccounts: Array,
  isSubmitting: Boolean,
  slotConfig: { type: Object, default: () => ({}) },
  planParams: Object,
  copiedTask: Object,
})
const emit = defineEmits(['submitTask'])
const marketType = ref('FUTURES')
const config = reactive(closeAllDefaultConfig())
const exclusionInput = ref('')
const exchange = computed(() => String(props.selectedAccount || '').split('/')[0])
const supported = computed(() =>
  ['binance', 'okx', 'bybit', 'bitget', 'gateio', 'hyperliquid'].includes(exchange.value),
)
const units = computed(() => closeAllQuotes(exchange.value, marketType.value))
const lockedUnit = computed(() => (units.value.length === 1 ? units.value[0] : ''))
const quoteAvailable = computed(() => marketType.value === 'FUTURES' && units.value.length === 2)
const options = computed(() =>
  CLOSE_ALL_BASES.filter((key) => key !== 'quote' || quoteAvailable.value).map((id) => ({
    id,
    label: text(id),
    dividerAfter: id === 'unconditional',
  })),
)
const selectedFilters = computed(() =>
  ['value', 'profit', 'loss'].filter((key) => config.bases.includes(key)),
)
const activeConditions = computed(() =>
  CLOSE_ALL_BASES.filter((key) => key !== 'unconditional' && config.bases.includes(key)),
)
const conditionNumber = (key) => text('condition_numbers')[activeConditions.value.indexOf(key)]
const excludedPairs = computed(() =>
  closeAllExcludedPairs(config, exchange.value, marketType.value),
)
const marketLocked = computed(
  () =>
    props.mode === 'EMBEDDED' && (props.slotConfig._readOnlyFields || []).includes('marketType'),
)
const blockedReason = computed(() => {
  if (!supported.value) return text('invalid_target')
  if (
    !config.bases.length ||
    selectedFilters.value.some(
      (key) =>
        config[key].threshold === '' ||
        !Number.isFinite(Number(config[key].threshold)) ||
        Number(config[key].threshold) < 0,
    )
  )
    return text('invalid_config')
  if (!['CHASE', 'MARKET'].includes(config.execution)) return text('choose_execution')
  if (exclusionInput.value.trim()) return text('add_exclusions_first')
  return ''
})
const toggleBasis = ({ id }) => {
  if (id === 'unconditional') {
    config.bases = ['unconditional']
    return
  }
  const next = config.bases.filter((key) => key !== 'unconditional')
  if (id === 'quote' && !next.includes(id)) applyCloseAllQuoteUnit(config, config.quote)
  config.bases = next.includes(id) ? next.filter((key) => key !== id) : [...next, id]
  if (!config.bases.length) config.bases = ['unconditional']
}
const addExclusions = () => {
  const values = exclusionInput.value
    .replace(/\s/g, '')
    .toUpperCase()
    .split(/[,\uFF0C]/)
    .filter(Boolean)
  if (values.some((value) => !/^[A-Z0-9][A-Z0-9._-]*$/.test(value))) {
    alert(text('invalid_symbols'))
    return
  }
  config.excluded = [...new Set([...config.excluded, ...values])]
  exclusionInput.value = ''
}
const align = () => {
  if (!quoteAvailable.value) config.bases = config.bases.filter((key) => key !== 'quote')
  if (!config.bases.length) config.bases = ['unconditional']
  if (!units.value.includes(config.quote)) config.quote = units.value[0]
  if (marketType.value === 'SPOT') config.direction = 'SELL'
  else if (config.direction === 'SELL') config.direction = 'LONG'
  for (const key of ['value', 'profit', 'loss']) {
    if (lockedUnit.value) config[key].unit = lockedUnit.value
    if (key !== 'value' && marketType.value === 'SPOT') config[key].priceType = 'LAST'
  }
}
watch([marketType, exchange], align, { immediate: true })
const applyPreset = (preset) => {
  if (!preset?.closeAllConfig) return
  marketType.value = preset.marketType
  Object.assign(
    config,
    typeof preset.closeAllConfig === 'string'
      ? JSON.parse(preset.closeAllConfig)
      : JSON.parse(JSON.stringify(preset.closeAllConfig)),
  )
  align()
}
watch(() => props.copiedTask, applyPreset, { immediate: true })
watch(
  () => props.slotConfig,
  (value) => {
    if (props.mode !== 'EMBEDDED') return
    if (marketLocked.value && props.planParams?.marketType)
      marketType.value = props.planParams.marketType
    applyPreset(value)
  },
  { immediate: true, deep: true },
)
const submit = () => {
  if (blockedReason.value || props.isSubmitting) return
  emit('submitTask', {
    strategy_name: 'closeall',
    marketType: marketType.value,
    market_type: marketType.value,
    closeAllConfig: JSON.stringify(config),
    side: config.direction === 'SHORT' ? 'BUY' : 'SELL',
    action: 'CLOSE',
    futuresAction: 'CLOSE',
    futuresSide: config.direction === 'SHORT' ? 'BUY' : 'SELL',
    orderMode: 'BY_BASE',
    instant: false,
    _meta: { optimistic: true },
  })
}
usePageConfigMemory(
  'strategy:closeall',
  {
    marketType: { source: marketType, allowed: ['FUTURES', 'SPOT'] },
    'closeall.config': computed({
      get: () => config,
      set: (value) => {
        Object.assign(config, value)
        align()
      },
    }),
  },
  { enabled: () => props.mode !== 'EMBEDDED' && !props.copiedTask },
)
</script>
<template>
  <div class="strategy-form closeall-form">
    <CloseAllHelp />
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ text('basis') }}</label>
        <ConditionMultiSelect
          class="closeall-basis-picker"
          :options="options"
          :selection-separator="text('basis_separator')"
          :selected-ids="config.bases"
          @toggle-item="toggleBasis"
        />
      </div>
      <div class="form-item-group">
        <label>{{ text('market') }}</label>
        <CloseAllSegmented
          v-model="marketType"
          class="market-type-control"
          :disabled="marketLocked"
          :options="
            ['FUTURES', 'SPOT'].map((value) => ({
              value,
              label: text(value === 'SPOT' ? 'spot' : 'futures'),
            }))
          "
        />
      </div>
    </div>
    <section v-if="config.bases.includes('quote')" class="closeall-outline">
      <div class="form-row order-entry-aligned-row">
        <div class="form-item-group">
          <label
            ><span class="closeall-condition-number">{{ conditionNumber('quote') }}{{ ' ' }}</span
            ><span class="closeall-primary-label">{{ text('quote') }}</span
            >{{ ' ' }}{{ text('matched_quote', { unit: config.quote }) }}</label
          ><CloseAllSegmented
            :model-value="config.quote"
            @update:model-value="applyCloseAllQuoteUnit(config, $event)"
            :options="units.map((value) => ({ value, label: value }))"
          />
        </div>
        <div class="form-item-group"></div>
      </div>
      <div class="dashed-outline"></div>
    </section>
    <section v-for="key in selectedFilters" :key="key" class="closeall-outline">
      <CloseAllFilter
        v-model:rule="config[key]"
        :kind="key"
        :number="conditionNumber(key)"
        :market-type="marketType"
        :locked-unit="lockedUnit"
        :short="config.direction === 'SHORT'"
      />
      <div class="dashed-outline"></div>
    </section>
    <section v-if="config.bases.includes('exclude')" class="closeall-outline">
      <div class="form-row order-entry-aligned-row closeall-exclude-row">
        <div class="form-item-group">
          <div class="label-row">
            <label
              ><span class="closeall-condition-number"
                >{{ conditionNumber('exclude') }}{{ ' ' }}</span
              ><span class="closeall-primary-label">{{ text('exclude_symbols') }}</span
              >{{ ' ' }}{{ text('exclude_unit_hint') }}</label
            ><button class="insert-btn" @click="config.excluded = []">
              {{ text('clear') }}
            </button>
          </div>
          <div class="input-wrapper">
            <input
              v-model="exclusionInput"
              class="no-border"
              :placeholder="text('exclude_placeholder')"
              @keydown.enter.prevent="addExclusions"
            /><button class="input-text-action closeall-add-button" @click="addExclusions">
              {{ text('add') }}
            </button>
          </div>
        </div>
        <div class="form-item-group">
          <div class="trail-desc-container closeall-excluded order-entry-row-content">
            <div class="closeall-excluded-items">
              <span v-for="pair in excludedPairs" :key="pair" class="closeall-excluded-pair">{{
                pair
              }}</span>
              <span v-if="!excludedPairs.length">{{ text('none') }}</span>
              <span class="desc-sub closeall-excluded-note">{{ text('excluded_note') }}</span>
            </div>
          </div>
        </div>
      </div>
      <div class="dashed-outline"></div>
    </section>
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group closeall-final-half order-entry-aligned-fields">
        <div class="form-item-group order-entry-field">
          <label>{{ text('direction') }}</label
          ><CloseAllSegmented
            class="order-entry-direction"
            v-model="config.direction"
            :disabled="marketType === 'SPOT'"
            :options="
              (marketType === 'SPOT' ? ['SELL'] : ['SHORT', 'LONG']).map((value) => ({
                value,
                className: value === 'SHORT' ? 'BUY' : 'SELL',
                label: text({ LONG: 'close_long', SHORT: 'close_short', SELL: 'sell' }[value]),
              }))
            "
          >
            <template #label="{ option }">
              <span class="order-entry-side-text" :class="{ 'is-stacked': marketType !== 'SPOT' }">
                {{ option.label }}
              </span>
            </template>
          </CloseAllSegmented>
        </div>
        <div class="form-item-group order-entry-field">
          <label>{{ text('execution') }}</label
          ><CustomSelect
            v-model="config.execution"
            storage-key="closeall_default_exec_type"
            :options="
              ['CHASE', 'MARKET'].map((value) => ({
                value,
                label: text(value === 'CHASE' ? 'chase' : 'market_order'),
              }))
            "
          />
        </div>
      </div>
      <div class="form-item-group closeall-final-half order-entry-aligned-fields">
        <div class="form-item-group order-entry-field">
          <div class="label-row">
            <label>{{ text('require_confirmation') }}</label
            ><InfoIcon :title="text('confirmation_tip')"
              ><div class="tt-desc">{{ text('confirmation_tip') }}</div></InfoIcon
            >
          </div>
          <button
            class="smart-btn smart-btn-unified"
            :title="text('confirmation_tip')"
            :class="{ active: config.confirm }"
            @click="config.confirm = !config.confirm"
          >
            {{ text(config.confirm ? 'yes' : 'no') }}
          </button>
        </div>
        <div class="form-item-group order-entry-field closeall-submit">
          <GuardedActionButton
            class="order-entry-row-control"
            :button-class="['action-btn', { 'btn-purple': mode === 'EMBEDDED' }]"
            :disabled="isSubmitting || Boolean(blockedReason)"
            :disabled-reason="blockedReason"
            @click="submit"
            >{{ text('submit') }}</GuardedActionButton
          >
        </div>
      </div>
    </div>
  </div>
</template>
<style scoped>
.closeall-form {
  position: relative;
}
.closeall-primary-label {
  color: var(--text-primary);
}
.closeall-basis-picker :deep(.filter-select-separator) {
  color: var(--accent-gold);
}
.closeall-outline :deep(.closeall-condition-number) {
  color: var(--accent-gold);
  white-space: pre;
}
.closeall-outline {
  position: relative;
  width: 100%;
  margin-bottom: 20px;
}
.closeall-outline :deep(.form-row) {
  margin-bottom: 0;
}
.closeall-outline > .dashed-outline {
  inset: -8px;
}
.closeall-final-half {
  column-gap: 12px;
}
.closeall-final-half > .form-item-group {
  flex: 1;
  min-width: 0;
  margin-bottom: 0;
}
.closeall-excluded {
  min-height: 62px;
  height: auto;
  font-size: 12px;
  color: var(--text-primary);
}
.closeall-excluded-items {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 20px;
}
.closeall-excluded-pair {
  white-space: nowrap;
}
.closeall-excluded-note {
  margin-left: auto;
  text-align: right;
  white-space: nowrap;
}
.closeall-exclude-row {
  align-items: stretch;
}
.closeall-add-button {
  border: 0;
  background: transparent;
  padding: 0;
  font-size: 12px;
  margin-left: 8px;
  cursor: pointer;
}
.closeall-add-button:hover {
  color: var(--accent-gold);
}
.closeall-submit {
  justify-content: flex-end;
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
