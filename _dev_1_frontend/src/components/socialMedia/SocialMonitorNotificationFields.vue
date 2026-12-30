<script setup>
import { computed } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import AlertNotificationButton from '@/components/strategies/alert/AlertNotificationButton.vue'
import { createAlertAudioOptions } from '@/components/strategies/alert/alertOptions'
import {
  requestSocialMonitorNotificationPermission,
  saveSocialMonitorNotification,
  socialMonitorAudioDefaultKey,
} from './socialMonitorNotificationSettings'

const props = defineProps({
  kind: { type: String, required: true },
  storageScope: { type: String, default: '' },
})
const settings = defineModel({ type: Object, required: true })
const audioOptions = computed(createAlertAudioOptions)

const update = (key, value) => {
  const next = { ...settings.value, [key]: value }
  settings.value = next
  if (props.storageScope) saveSocialMonitorNotification(props.storageScope, next)
  if (key === 'enableNotify' && value) {
    void requestSocialMonitorNotificationPermission(next)?.catch(() => {})
  }
}
</script>

<template>
  <div v-if="kind !== 'notify'" class="social-monitor-notification-fields" :class="{ 'is-audio': kind === 'audio' }">
    <div v-if="kind === 'audio'" class="social-monitor-labeled-control">
      <label>{{ $t('strategy.strategy_alert.tooltip.audible_alarm') }}</label>
      <AlertNotificationButton kind="audio" :active="settings.enableAudio" @toggle="update('enableAudio', !settings.enableAudio)" />
    </div>
    <div class="social-monitor-labeled-control">
      <label>{{ $t('strategy.strategy_alert.text.alert_audio') }}</label>
      <CustomSelect
        class="social-monitor-alert-audio-select"
        :model-value="settings.audioFile"
        :options="audioOptions"
        :storage-key="storageScope ? socialMonitorAudioDefaultKey(storageScope) : undefined"
        :aria-label="$t('strategy.strategy_alert.text.alert_audio')"
        @update:model-value="update('audioFile', $event)"
      />
    </div>
  </div>
  <div v-else class="social-monitor-labeled-control social-monitor-popup-control">
    <label>{{ $t('strategy.strategy_alert.tooltip.system_pop_up_window') }}</label>
    <AlertNotificationButton kind="notify" :active="settings.enableNotify" @toggle="update('enableNotify', !settings.enableNotify)" />
  </div>
</template>

<style scoped>
.social-monitor-notification-fields.is-audio {
  display: grid;
  grid-template-columns: var(--alert-notification-track) minmax(0, 1fr);
  gap: var(--alert-split-settings-gap);
  min-width: 0;
}

.social-monitor-labeled-control > label {
  overflow-wrap: anywhere;
}
</style>
