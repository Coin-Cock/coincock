<script setup>
import { computed, onActivated, ref } from 'vue'
import { useTradingPanelTabCustomNames } from '@/composables/user/useTradingPanelTabCustomNames'
import { readCustomSelectDefault, setTradingPanelSelectDefault } from '@/utils/customSelectDefault'
import { strategySelectDefaults } from '@/components/strategies/shared/tradingPanelSelectDefaults'
import { planSelectDefaults } from '@/components/plans/forms/planSelectDefaults'

const { strategyMenuTabs, planTabs } = useTradingPanelTabCustomNames()
const groups = computed(() => [...strategyMenuTabs.value, ...planTabs.value].map(tab => ({
  ...tab,
  fields: strategySelectDefaults[tab.key] ?? planSelectDefaults[tab.key] ?? [],
})))
const revision = ref(0)
onActivated(() => revision.value++)

const selections = computed(() => {
  void revision.value
  return Object.fromEntries(groups.value.flatMap(group => group.fields.map(field => {
    const stored = readCustomSelectDefault(field.key)
    const value = field.options().some(option => String(option.value) === stored) ? stored : field.initial
    return [field.key, String(value)]
  })))
})

function choose(field, value) {
  if (readCustomSelectDefault(field.key) === String(value)) return
  setTradingPanelSelectDefault(field.key, value)
  revision.value++
}
</script>

<template>
  <section class="trade-panel select-defaults">
    <h2>{{ $t('ui.trading_panel_select_defaults.title') }}</h2>
    <details v-for="group in groups" :key="group.key" class="select-defaults__group">
      <summary>{{ group.displayLabel }}</summary>
      <p v-if="!group.fields.length">{{ $t('ui.trading_panel_select_defaults.empty') }}</p>
      <fieldset v-for="field in group.fields" :key="field.key">
        <legend>
          {{ $t(field.title) }}<template v-if="field.context"> · {{ typeof field.context === 'function' ? field.context() : $t(field.context) }}</template>
        </legend>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="(option, index) in field.options()" :key="option.value">
            <input :id="`defaults-${group.key}-${field.key}-${index}`" type="radio"
              :name="`defaults-${group.key}-${field.key}`" class="select-defaults__radio"
              :checked="selections[field.key] === String(option.value)"
              @click="choose(field, option.value)"
              @change="choose(field, option.value)">
            <label class="select-defaults__chip" :for="`defaults-${group.key}-${field.key}-${index}`">
              {{ option.label }}
            </label>
          </template>
        </div>
      </fieldset>
    </details>
  </section>
</template>

<style scoped>
.select-defaults { padding-block: 12px 16px; }
.select-defaults h2 { margin: 0 0 12px; font-size: 16px; }
.select-defaults__group { border-block-start: 1px solid var(--border-color); }
.select-defaults__group summary { padding: 11px 2px; font-size: 14px; font-weight: 650; cursor: pointer; }
.select-defaults__group p, .select-defaults legend { color: var(--text-secondary); font-size: 12px; }
.select-defaults fieldset { min-inline-size: 0; margin: 0 0 13px; padding: 0; border: 0; }
.select-defaults legend { padding: 0 0 6px; }
.select-defaults__radio { position: absolute; opacity: 0; width: 1px; height: 1px; }
.select-defaults__chip {
  display: inline-flex;
  align-items: center;
  min-height: 35px;
  max-width: 100%;
  padding: 4px 9px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-secondary);
  overflow-wrap: anywhere;
  cursor: pointer;
}
.select-defaults__radio:checked + .select-defaults__chip { border-color: var(--accent-gold); color: var(--text-primary); }
.select-defaults__radio:focus-visible + .select-defaults__chip { outline: 2px solid var(--accent-gold); outline-offset: 2px; }
</style>
