<script setup>
import { ref } from 'vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { useDebugSettings } from '@/composables/app/useDebugSettings'
import { useBaseData } from '@/composables/app/useBaseData'
import { tGlobal } from '@/i18n'

const { debugModeEnabled, loadDebugSettings, updateDebugSettings } = useDebugSettings()
const { handleStandardRestartService } = useBaseData()
const loading = ref(true)
const ready = ref(false)
const failed = ref(false)
const options = [
  { id: 'on', value: true, labelKey: 'ui.app.text.settings_general_debug_mode_on' },
  { id: 'off', value: false, labelKey: 'ui.app.text.settings_general_debug_mode_off' },
]

onMounted(async () => {
  try {
    await loadDebugSettings()
    ready.value = true
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
})

const updateEnabled = async (value) => {
  if (loading.value || value === debugModeEnabled.value) return
  loading.value = true
  failed.value = false
  try {
    const restart = value && window.confirm(tGlobal('ui.app.text.settings_general_debug_mode_restart_confirm'))
    await updateDebugSettings(value)
    if (restart) await handleStandardRestartService({ skipConfirmation: true, source: 'debug_enabled' })
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="trade-panel settings-panel-preferences__panel">
    <section class="settings-panel-preferences__setting">
      <div class="premium-setting-header">
        <div class="premium-setting-title-row">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_general_debug_mode_title') }}
          </h3>
          <InfoIcon width="320px" align="right">
            <div class="tt-desc premium-setting-tooltip-text">
              {{ $t('ui.app.text.settings_general_debug_mode_description') }}
            </div>
          </InfoIcon>
        </div>
      </div>
      <div
        class="settings-panel-preferences__chip-row"
        role="group"
        :aria-label="$t('ui.app.text.settings_general_debug_mode_title')"
        :aria-busy="loading"
      >
        <template v-for="option in options" :key="option.id">
          <input
            :id="`general-debug-mode-${option.id}`"
            class="account-radio-input"
            type="radio"
            name="general-debug-mode"
            :checked="ready && debugModeEnabled === option.value"
            :disabled="loading || !ready"
            @change="updateEnabled(option.value)"
          />
          <label
            :for="`general-debug-mode-${option.id}`"
            class="account-radio-label settings-panel-preferences__chip-label"
          >
            {{ $t(option.labelKey) }}
          </label>
        </template>
      </div>
      <div v-if="failed" class="general-debug-settings__error" role="alert">
        {{ $t('ui.app.text.settings_general_debug_mode_failed') }}
      </div>
    </section>
  </section>
</template>

<style scoped>
.general-debug-settings__error {
  margin-top: 8px;
  color: var(--accent-red);
  font-size: 12px;
  line-height: 1.6;
}
</style>
