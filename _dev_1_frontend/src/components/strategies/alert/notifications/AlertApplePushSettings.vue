<script setup>
import { onMounted, ref } from 'vue'
import {
  applePushAvailable,
  applePushEnabled,
  applePushRefreshing,
  isAppleHomeScreen,
  refreshApplePush,
  showApplePushSettings,
  toggleApplePush,
} from './alertApplePush'

const busy = ref(false)
const status = ref('')

onMounted(async () => {
  if (!isAppleHomeScreen) return
  try {
    await refreshApplePush()
    if (!applePushAvailable.value) status.value = 'web_push_failed'
  } catch {
    status.value = 'web_push_failed'
  }
})

async function toggle(disable = false) {
  busy.value = true
  status.value = ''
  try {
    await toggleApplePush({ disable })
    status.value = applePushEnabled.value ? 'web_push_enabled' : 'web_push_disabled'
  } catch {
    status.value = 'web_push_failed'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div v-if="showApplePushSettings">
    <template v-if="isAppleHomeScreen">
      <button v-if="applePushAvailable" type="button" class="notification-center__read-button"
        :disabled="busy || applePushRefreshing" @click="toggle()">
        {{ $t(applePushAvailable.repair ? 'ui.alert_notifications.web_push_reenable'
          : applePushAvailable.registered ? 'ui.alert_notifications.web_push_disable'
          : 'ui.alert_notifications.web_push_enable') }}
      </button>
      <button v-if="applePushAvailable?.repair" type="button" class="notification-center__read-button"
        :disabled="busy || applePushRefreshing" @click="toggle(true)">
        {{ $t('ui.alert_notifications.web_push_disable') }}
      </button>
      <p v-if="status || applePushAvailable?.repair" role="status">
        {{ $t(`ui.alert_notifications.${status || 'web_push_reenable_hint'}`) }}
      </p>
    </template>
    <p v-else>{{ $t('ui.alert_notifications.web_push_install') }}</p>
  </div>
</template>
