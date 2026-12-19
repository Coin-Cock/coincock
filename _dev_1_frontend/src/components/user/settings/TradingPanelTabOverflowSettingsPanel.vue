<script setup>
import {
  DEFAULT_PLAN_TAB_VISIBLE_WIDTH_PERCENT,
  DEFAULT_STRATEGY_TAB_VISIBLE_WIDTH_PERCENT,
  useTradingPanelTabOverflowPreferences,
} from '@/composables/user/useTradingPanelTabOverflowPreferences'

const {
  strategyTabVisibleWidthPercentInput,
  planTabVisibleWidthPercentInput,
  setStrategyTabVisibleWidthPercentInput,
  setPlanTabVisibleWidthPercentInput,
  commitStrategyTabVisibleWidthPercentInput,
  commitPlanTabVisibleWidthPercentInput,
} = useTradingPanelTabOverflowPreferences()

const handleStrategyInput = (event) => {
  setStrategyTabVisibleWidthPercentInput(event?.target?.value || '')
}

const handlePlanInput = (event) => {
  setPlanTabVisibleWidthPercentInput(event?.target?.value || '')
}

const handleStrategyBlur = () => {
  commitStrategyTabVisibleWidthPercentInput()
}

const handlePlanBlur = () => {
  commitPlanTabVisibleWidthPercentInput()
}
</script>

<template>
  <div class="settings-tab-overflow">
    <div class="settings-tab-overflow__list">
      <label class="settings-tab-overflow__row" for="settings-strategy-tab-visible-width-percent">
        <span class="settings-tab-overflow__label">
          {{ $t('ui.app.text.settings_tab_overflow_strategy_label') }}
        </span>
        <span class="input-wrapper suffix-input settings-inline-input-shell settings-tab-overflow__input-wrap">
          <input
            id="settings-strategy-tab-visible-width-percent"
            class="no-border settings-inline-input-control settings-tab-overflow__input"
            type="text"
            inputmode="decimal"
            autocomplete="off"
            spellcheck="false"
            :value="strategyTabVisibleWidthPercentInput"
            :placeholder="String(DEFAULT_STRATEGY_TAB_VISIBLE_WIDTH_PERCENT)"
            @input="handleStrategyInput"
            @blur="handleStrategyBlur"
          />
          <span class="suffix settings-inline-input-shell__suffix settings-tab-overflow__suffix">%</span>
        </span>
      </label>

      <label class="settings-tab-overflow__row" for="settings-plan-tab-visible-width-percent">
        <span class="settings-tab-overflow__label">
          {{ $t('ui.app.text.settings_tab_overflow_plan_label') }}
        </span>
        <span class="input-wrapper suffix-input settings-inline-input-shell settings-tab-overflow__input-wrap">
          <input
            id="settings-plan-tab-visible-width-percent"
            class="no-border settings-inline-input-control settings-tab-overflow__input"
            type="text"
            inputmode="decimal"
            autocomplete="off"
            spellcheck="false"
            :value="planTabVisibleWidthPercentInput"
            :placeholder="String(DEFAULT_PLAN_TAB_VISIBLE_WIDTH_PERCENT)"
            @input="handlePlanInput"
            @blur="handlePlanBlur"
          />
          <span class="suffix settings-inline-input-shell__suffix settings-tab-overflow__suffix">%</span>
        </span>
      </label>
    </div>
  </div>
</template>

<style scoped>
.settings-tab-overflow {
  display: block;
}

.settings-tab-overflow__list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 50px;
}

.settings-tab-overflow__row {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 12px;
  min-width: 0;
}

.settings-tab-overflow__label {
  min-width: 0;
  flex: 0 1 auto;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  line-height: 1.35;
}

.settings-tab-overflow__input-wrap {
  position: relative;
  width: 84px;
  min-width: 84px;
}

.settings-tab-overflow__input {
  text-align: right;
}

.settings-tab-overflow__input::placeholder {
  color: color-mix(in srgb, var(--text-tertiary) 82%, transparent);
}

@media (max-width: 900px) {
  .settings-tab-overflow__list {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
