<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { isAndroidNative } from '@/services/api/clientPlatform'
import {
  androidAlertMonitor,
  openAndroidAlertSettings,
  refreshAndroidAlertMonitor,
  toggleAndroidAlertMonitor,
} from './alertAndroidMonitor'

const busy = ref(false)
const error = ref(false)
let timer

async function run(action) {
  busy.value = true
  error.value = false
  try {
    await action()
  } catch {
    error.value = true
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  if (!isAndroidNative) return
  const check = () => { void refreshAndroidAlertMonitor()?.catch(() => {}) }
  check()
  timer = setInterval(check, 2000)
})
onBeforeUnmount(() => { clearInterval(timer) })
</script>

<template>
  <div v-if="isAndroidNative" class="alert-monitor-settings">
    <button type="button" class="notification-center__read-button" :disabled="busy" @click="run(toggleAndroidAlertMonitor)">
      {{ $t(androidAlertMonitor.running
        ? 'ui.alert_notifications.android_monitor_stop' : 'ui.alert_notifications.android_monitor_start') }}
    </button>
    <button type="button" class="notification-center__read-button" :disabled="busy"
      @click="run(() => openAndroidAlertSettings('notifications'))">
      {{ $t('ui.alert_notifications.android_monitor_notifications') }}
    </button>
    <button type="button" class="notification-center__read-button" :disabled="busy"
      @click="run(() => openAndroidAlertSettings('app'))">
      {{ $t('ui.alert_notifications.android_monitor_app_settings') }}
    </button>
    <p v-if="error" role="status">{{ $t('ui.alert_notifications.android_monitor_failed') }}</p>
    <p v-else-if="androidAlertMonitor.running" role="status">
      {{ $t(androidAlertMonitor.ready
        ? 'ui.alert_notifications.android_monitor_running' : 'ui.alert_notifications.android_monitor_connecting') }}
    </p>
    <p>{{ $t('ui.alert_notifications.android_monitor_hint') }}</p>
  </div>
</template>

<style scoped>
.alert-monitor-settings {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.alert-monitor-settings p {
  flex-basis: 100%;
  margin: 0;
  color: var(--text-secondary);
}
</style>
