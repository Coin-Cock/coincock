<script setup>
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { useHotkeys } from '@/components/hotkeys/useHotkeys'
import { HOTKEY_TYPES } from '@/components/hotkeys/hotkeyRules'
const { settings, busy, error, updateSetting } = useHotkeys()
const change = (key, value) => updateSetting(key, value).catch(() => {})
const toggle = (key, value) =>
  change(
    key,
    settings.value[key].includes(value)
      ? settings.value[key].filter((item) => item !== value)
      : [...settings.value[key], value],
  )
</script>

<template>
  <section class="trade-panel settings-panel-preferences__panel">
    <section class="settings-panel-preferences__setting">
      <div class="premium-setting-header">
        <h3 class="premium-setting-title">{{ $t('ui.hotkeys.master') }}</h3>
      </div>
      <div class="settings-panel-preferences__chip-row hotkey-settings-options">
        <template v-for="value in [true, false]" :key="String(value)">
          <input
            :id="`hotkey-settings-enabled-${value}`"
            type="radio"
            name="hotkey-settings-enabled"
            class="account-radio-input"
            :checked="settings.enabled === value"
            :disabled="busy"
            @change="change('enabled', value)"
          />
          <label
            :for="`hotkey-settings-enabled-${value}`"
            class="account-radio-label settings-panel-preferences__chip-label"
            >{{ $t(value ? 'ui.hotkeys.on' : 'ui.hotkeys.off') }}</label
          >
        </template>
      </div>
    </section>
    <template v-if="settings.enabled">
      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">{{ $t('ui.hotkeys.display') }}</h3>
        </div>
        <div class="settings-panel-preferences__chip-row hotkey-settings-options">
          <template v-for="value in ['always', 'hover', 'manual']" :key="value">
            <input
              :id="`hotkey-settings-display-${value}`"
              type="radio"
              name="hotkey-settings-display"
              class="account-radio-input"
              :checked="settings.display === value"
              @change="change('display', value)"
            />
            <label
              :for="`hotkey-settings-display-${value}`"
              class="account-radio-label settings-panel-preferences__chip-label"
              >{{ $t(`ui.hotkeys.display_${value}`) }}</label
            >
          </template>
        </div>
      </section>
      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-title-row">
          <h3 class="premium-setting-title">{{ $t('ui.hotkeys.initial') }}</h3>
          <InfoIcon width="320px" align="right"
            ><div class="tt-desc premium-setting-tooltip-text">
              {{ $t('ui.hotkeys.initial_info') }}
            </div></InfoIcon
          >
        </div>
        <div class="settings-panel-preferences__chip-row hotkey-settings-options">
          <template v-for="value in [true, false]" :key="String(value)">
            <input
              :id="`hotkey-settings-initial-${value}`"
              type="radio"
              name="hotkey-settings-initial"
              class="account-radio-input"
              :checked="settings.initialEnabled === value"
              @change="change('initialEnabled', value)"
            />
            <label
              :for="`hotkey-settings-initial-${value}`"
              class="account-radio-label settings-panel-preferences__chip-label"
              >{{ $t(value ? 'ui.hotkeys.on' : 'ui.hotkeys.off') }}</label
            >
          </template>
        </div>
      </section>
      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">{{ $t('ui.hotkeys.functions') }}</h3>
        </div>
        <div class="settings-panel-preferences__chip-row hotkey-settings-options">
          <template v-for="type in HOTKEY_TYPES" :key="type">
            <input
              :id="`hotkey-settings-function-${type}`"
              type="checkbox"
              class="account-radio-input"
              :checked="settings.functions.includes(type)"
              @change="toggle('functions', type)"
            />
            <label
              :for="`hotkey-settings-function-${type}`"
              class="account-radio-label settings-panel-preferences__chip-label"
              >{{ $t(`ui.hotkeys.type_${type}`) }}</label
            >
          </template>
        </div>
      </section>
      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-title-row">
          <h3 class="premium-setting-title">{{ $t('ui.hotkeys.confirmation') }}</h3>
          <InfoIcon width="320px" align="right"
            ><div class="tt-desc premium-setting-tooltip-text" style="white-space: pre-line">
              {{ $t('ui.hotkeys.confirmation_info') }}
            </div></InfoIcon
          >
        </div>
        <div class="settings-panel-preferences__chip-row hotkey-settings-options">
          <template v-for="type in settings.functions" :key="type">
            <input
              :id="`hotkey-settings-confirmation-${type}`"
              type="checkbox"
              class="account-radio-input"
              :checked="settings.confirmation.includes(type)"
              @change="toggle('confirmation', type)"
            />
            <label
              :for="`hotkey-settings-confirmation-${type}`"
              class="account-radio-label settings-panel-preferences__chip-label"
              >{{ $t(`ui.hotkeys.type_${type}`) }}</label
            >
          </template>
        </div>
      </section>
      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">{{ $t('ui.hotkeys.cooldown_label') }}</h3>
        </div>
        <div class="input-wrapper suffix-input settings-inline-input-shell hotkey-cooldown-input">
          <input
            class="no-border"
            v-number-input
            type="number"
            min="0"
            max="86400"
            step="0.1"
            :value="settings.cooldown ?? ''"
            placeholder="5"
            @change="change('cooldown', $event.target.value)"
          /><span class="suffix settings-inline-input-shell__suffix">s</span>
        </div>
      </section>
    </template>
    <p v-if="error" class="hotkey-error" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
.hotkey-cooldown-input {
  position: relative;
  width: 98px;
  min-width: 98px;
}
.hotkey-cooldown-input input.no-border {
  text-align: right;
}
.hotkey-cooldown-input input::placeholder {
  color: color-mix(in srgb, var(--text-tertiary) 82%, transparent);
}
.hotkey-error {
  color: var(--accent-red);
  font-size: 12px;
}
</style>
