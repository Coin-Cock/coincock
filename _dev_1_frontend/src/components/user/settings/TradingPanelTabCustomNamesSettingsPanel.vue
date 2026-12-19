<script setup>
import { useI18n } from 'vue-i18n'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import {
  TRADING_PANEL_TAB_CUSTOM_NAME_MAX_LENGTH,
  useTradingPanelTabCustomNames,
} from '@/composables/user/useTradingPanelTabCustomNames'
import TradingPanelTabOverflowSettingsPanel from '@/components/user/settings/TradingPanelTabOverflowSettingsPanel.vue'

const { t } = useI18n()

const {
  strategyMenuTabs: strategyTabs,
  planTabs,
  hasCustomTradingPanelTabNames,
  setTradingPanelTabCustomName,
  setTradingPanelTabVisible,
  resetTradingPanelTabCustomName,
  resetAllTradingPanelTabCustomNames,
} = useTradingPanelTabCustomNames()

const handleInput = (key, event) => {
  setTradingPanelTabCustomName(key, event?.target?.value || '')
}

const handleVisibilityChange = (key, event) => {
  setTradingPanelTabVisible(key, Boolean(event?.target?.checked))
}

const handleResetAll = () => {
  if (!hasCustomTradingPanelTabNames.value) return
  if (!confirm(t('ui.app.text.settings_tab_custom_names_reset_all_confirm'))) return
  resetAllTradingPanelTabCustomNames()
}
</script>

<template>
  <div class="settings-tab-custom-names">
    <div class="premium-setting-header settings-tab-custom-names__header">
      <div class="settings-tab-custom-names__header-main">
        <div class="premium-setting-title-row">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_tab_custom_names_title') }}
          </h3>
          <InfoIcon width="360px" align="right">
            <div class="tt-desc premium-setting-tooltip-text">
              {{ $t('ui.app.text.settings_tab_custom_names_description') }}
            </div>
          </InfoIcon>
        </div>
      </div>
      <button
        type="button"
        class="settings-tab-custom-names__reset-all-btn"
        :disabled="!hasCustomTradingPanelTabNames"
        @click="handleResetAll"
      >
        {{ $t('ui.app.text.settings_tab_custom_names_reset_all') }}
      </button>
    </div>

    <div class="settings-tab-custom-names__overflow-row">
      <TradingPanelTabOverflowSettingsPanel />
    </div>

    <section class="settings-tab-custom-names__group">
      <div class="settings-tab-custom-names__group-header">
        <h4 class="settings-tab-custom-names__group-title">
          {{ $t('ui.app.text.settings_tab_custom_names_strategy_group') }}
        </h4>
        <span class="settings-tab-custom-names__head-label">
          {{ $t('ui.app.text.settings_tab_custom_names_original_name_column') }}
        </span>
      </div>
      <div
        v-for="item in strategyTabs"
        :key="`strategy-tab-custom-name-${item.key}`"
        class="settings-tab-custom-names__row"
      >
        <span class="settings-tab-custom-names__toggle-wrap">
          <input
            :id="`settings-tab-custom-visible-${item.key}`"
            class="settings-tab-custom-names__toggle"
            type="checkbox"
            :checked="item.visible"
            :aria-label="t('ui.app.text.settings_tab_custom_names_visibility_aria', { p0: item.originalLabel })"
            @change="handleVisibilityChange(item.key, $event)"
          />
        </span>
        <div class="input-wrapper settings-inline-input-shell settings-tab-custom-names__input-wrap">
          <input
            :id="`settings-tab-custom-name-${item.key}`"
            class="no-border settings-inline-input-control settings-tab-custom-names__input"
            type="text"
            autocomplete="off"
            spellcheck="false"
            :maxlength="TRADING_PANEL_TAB_CUSTOM_NAME_MAX_LENGTH"
            :value="item.customName"
            :placeholder="$t('ui.app.text.settings_tab_custom_names_default_hint')"
            :aria-label="item.originalLabel"
            @input="handleInput(item.key, $event)"
          />
          <span class="settings-tab-custom-names__input-hint">
            {{ item.englishLabel }}
          </span>
        </div>
        <button
          type="button"
          class="settings-tab-custom-names__restore-btn"
          @click="resetTradingPanelTabCustomName(item.key)"
        >
          {{ item.originalLabel }}
        </button>
      </div>
    </section>

    <section class="settings-tab-custom-names__group">
      <div class="settings-tab-custom-names__group-header">
        <h4 class="settings-tab-custom-names__group-title">
          {{ $t('ui.app.text.settings_tab_custom_names_plan_group') }}
        </h4>
        <span class="settings-tab-custom-names__head-label">
          {{ $t('ui.app.text.settings_tab_custom_names_original_name_column') }}
        </span>
      </div>
      <div
        v-for="item in planTabs"
        :key="`plan-tab-custom-name-${item.key}`"
        class="settings-tab-custom-names__row"
      >
        <span class="settings-tab-custom-names__toggle-wrap">
          <input
            :id="`settings-tab-custom-visible-${item.key}`"
            class="settings-tab-custom-names__toggle"
            type="checkbox"
            :checked="item.visible"
            :aria-label="t('ui.app.text.settings_tab_custom_names_visibility_aria', { p0: item.originalLabel })"
            @change="handleVisibilityChange(item.key, $event)"
          />
        </span>
        <div class="input-wrapper settings-inline-input-shell settings-tab-custom-names__input-wrap">
          <input
            :id="`settings-tab-custom-name-${item.key}`"
            class="no-border settings-inline-input-control settings-tab-custom-names__input"
            type="text"
            autocomplete="off"
            spellcheck="false"
            :maxlength="TRADING_PANEL_TAB_CUSTOM_NAME_MAX_LENGTH"
            :value="item.customName"
            :placeholder="$t('ui.app.text.settings_tab_custom_names_default_hint')"
            :aria-label="item.originalLabel"
            @input="handleInput(item.key, $event)"
          />
          <span class="settings-tab-custom-names__input-hint">
            {{ item.englishLabel }}
          </span>
        </div>
        <button
          type="button"
          class="settings-tab-custom-names__restore-btn"
          @click="resetTradingPanelTabCustomName(item.key)"
        >
          {{ item.originalLabel }}
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.settings-tab-custom-names {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.settings-tab-custom-names__overflow-row {
  padding: 2px 0 2px 0;
}

.settings-tab-custom-names__header {
  position: relative;
  display: block;
  min-height: 34px;
}

.settings-tab-custom-names__header-main {
  min-width: 0;
  padding-right: 124px;
}

.settings-tab-custom-names__header-main :deep(.premium-setting-title) {
  margin-bottom: 0;
}

.settings-tab-custom-names__reset-all-btn {
  position: absolute;
  top: 0;
  right: 0;
  min-height: 28px;
  padding: 0 10px;
  border: 1px solid color-mix(in srgb, var(--border-color) 88%, transparent);
  border-radius: 7px;
  background: color-mix(in srgb, var(--bg-card) 90%, black 10%);
  color: color-mix(in srgb, var(--text-primary) 88%, var(--text-secondary));
  font-size: 11px;
  font-weight: 700;
  line-height: 1;
  cursor: pointer;
  transition:
    color 0.18s ease,
    border-color 0.18s ease,
    background-color 0.18s ease,
    opacity 0.18s ease;
}

.settings-tab-custom-names__reset-all-btn:hover:not(:disabled) {
  color: var(--accent-gold);
  border-color: color-mix(in srgb, var(--accent-gold) 52%, var(--border-color));
}

.settings-tab-custom-names__reset-all-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.settings-tab-custom-names__group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.settings-tab-custom-names__group + .settings-tab-custom-names__group {
  padding-top: 12px;
  border-top: 1px solid color-mix(in srgb, var(--border-color) 78%, transparent);
}

.settings-tab-custom-names__group-title {
  margin: 0;
  grid-column: 1 / 3;
  font-size: 12px;
  font-weight: 700;
  color: color-mix(in srgb, var(--text-primary) 88%, var(--text-secondary));
  letter-spacing: 0.02em;
  white-space: nowrap;
}

.settings-tab-custom-names__group-header {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr) 148px;
  align-items: center;
  column-gap: 10px;
}

.settings-tab-custom-names__row {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr) 148px;
  align-items: center;
  gap: 6px;
}

.settings-tab-custom-names__head-label {
  display: block;
  grid-column: 3;
  text-align: right;
  font-size: 12px;
  font-weight: 700;
  color: color-mix(in srgb, var(--text-primary) 88%, var(--text-secondary));
  line-height: 1.2;
  letter-spacing: 0.02em;
  white-space: nowrap;
}

.settings-tab-custom-names__toggle-wrap {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.settings-tab-custom-names__toggle {
  appearance: none;
  width: 24px;
  height: 24px;
  margin: 0;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  cursor: pointer;
  transition:
    border-color 0.18s ease,
    background-color 0.18s ease,
    box-shadow 0.18s ease;
}

.settings-tab-custom-names__toggle:hover {
  border-color: var(--text-tertiary);
}

.settings-tab-custom-names__toggle:checked {
  border-color: var(--border-color);
  background-color: var(--bg-input);
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'%3E%3Cpath fill='none' stroke='%23848e9c' stroke-linecap='round' stroke-linejoin='round' stroke-width='2.6' d='M3.2 9.3 7.2 13.2 14.8 4.9'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: center;
  background-size: 14px 14px;
}

.settings-tab-custom-names__toggle:checked:hover {
  border-color: var(--text-tertiary);
}

.settings-tab-custom-names__toggle:focus {
  outline: none;
  border-color: var(--accent-gold);
  background-color: var(--bg-card);
}

.settings-tab-custom-names__toggle:not(:checked) {
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.1),
    0 0 6px 1px rgba(255, 255, 255, 0.15);
}

.settings-tab-custom-names__toggle:not(:checked):hover {
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.2),
    0 0 8px 2px rgba(255, 255, 255, 0.25);
}

.settings-tab-custom-names__input-wrap {
  position: relative;
  min-width: 0;
}

.settings-tab-custom-names__input {
  min-width: 0;
  width: 100%;
  padding-right: 110px !important;
}

.settings-tab-custom-names__input::placeholder {
  color: color-mix(in srgb, var(--text-tertiary) 74%, transparent);
  font-style: italic;
}

.settings-tab-custom-names__input-hint {
  position: absolute;
  top: 50%;
  right: 10px;
  transform: translateY(-50%);
  max-width: 92px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  pointer-events: none;
  color: color-mix(in srgb, var(--text-tertiary) 88%, transparent);
  font-size: 11px;
  line-height: 1;
  text-align: right;
}

.settings-tab-custom-names__restore-btn {
  width: 100%;
  padding: 0;
  border: none;
  background: transparent;
  color: color-mix(in srgb, var(--text-tertiary) 88%, transparent);
  font-size: 12px;
  font-weight: 500;
  line-height: 1.2;
  cursor: pointer;
  white-space: nowrap;
  text-align: right;
  overflow: hidden;
  text-overflow: ellipsis;
  transition: color 0.18s ease;
}

.settings-tab-custom-names__restore-btn:hover {
  color: var(--accent-gold);
}

@media (max-width: 900px) {
  .settings-tab-custom-names__header {
    min-height: 0;
  }

  .settings-tab-custom-names__header-main {
    padding-right: 0;
    padding-top: 34px;
  }

  .settings-tab-custom-names__reset-all-btn {
    top: 0;
    right: 0;
  }

  .settings-tab-custom-names__group-header {
    display: none;
  }

  .settings-tab-custom-names__row {
    grid-template-columns: 24px minmax(0, 1fr);
    gap: 6px;
  }

  .settings-tab-custom-names__restore-btn {
    text-align: left;
  }
}
</style>
