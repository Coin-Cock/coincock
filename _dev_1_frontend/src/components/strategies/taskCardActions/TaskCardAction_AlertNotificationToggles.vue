<script setup>
import { tGlobal } from '@/i18n'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { isMobile } from '@/services/api/clientPlatform'
import { requestMobileAlertPermission } from '@/components/strategies/alert/notifications/alertMobileDelivery'
import { updateApplePushTaskPreference } from '@/components/strategies/alert/notifications/alertApplePush'
import {
  ALERT_TASK_NOTIFICATION_PREFS_UPDATED_EVENT,
  resolveAlertTaskNotificationPrefs,
  setAlertTaskNotificationOverride,
} from '@/components/strategies/shared/alertTaskNotificationPrefs'

const props = defineProps({
  task: { type: Object, required: true },
})

const taskId = computed(() => String(props.task?.task_id || '').trim())
const enableAudio = ref(true)
const enableNotify = ref(false)
const updatingNotify = ref(false)

const syncAlertDrawerToggleState = () => {
  const prefs = resolveAlertTaskNotificationPrefs(props.task)
  enableAudio.value = prefs.enableAudio
  enableNotify.value = prefs.enableNotify
}

watch(
  () => [
    props.task?.task_id,
    props.task?.params?.enableAudio,
    props.task?.params?.enableNotify,
    props.task?.notifications?.audio,
    props.task?.notifications?.notify,
  ],
  syncAlertDrawerToggleState,
  { immediate: true },
)

const requestDesktopNotificationPermission = async () => {
  if (typeof window === 'undefined' || !('Notification' in window)) {
    alert(tGlobal('strategy.strategy_alert.dialog.current_browser_not_support_desktop_notifications'))
    return false
  }

  if (Notification.permission === 'granted') return true

  try {
    const permission = await Notification.requestPermission()
    if (permission === 'granted') return true
    alert(tGlobal('strategy.strategy_alert.dialog.notification_permission_denied'))
    return false
  } catch (error) {
    console.error(
      tGlobal('strategy.strategy_alert.dialog.notification_permission_request_failed'),
      error,
    )
    alert(tGlobal('strategy.strategy_alert.dialog.unable_request_notification_permission_non_https'))
    return false
  }
}

const handleToggleAudio = (event) => {
  event?.stopPropagation?.()
  if (!taskId.value) return

  const nextValue = !enableAudio.value
  enableAudio.value = nextValue
  setAlertTaskNotificationOverride(taskId.value, 'enableAudio', nextValue)
}

const handleToggleNotify = async (event) => {
  event?.stopPropagation?.()
  const id = taskId.value
  if (!id || updatingNotify.value) return

  const nextValue = !enableNotify.value
  updatingNotify.value = true
  try {
    if (nextValue) {
      const granted = await (isMobile ? requestMobileAlertPermission() : requestDesktopNotificationPermission())
      if (!granted) return
    }
    await updateApplePushTaskPreference(id, nextValue)
    setAlertTaskNotificationOverride(id, 'enableNotify', nextValue)
  } catch {
    window.alert(tGlobal('ui.alert_notifications.web_push_failed'))
  } finally {
    updatingNotify.value = false
  }
}

const handleAlertTaskNotificationPrefsUpdated = (event) => {
  const updatedTaskId = String(event?.detail?.taskId || '').trim()
  if (updatedTaskId && updatedTaskId !== taskId.value) return
  syncAlertDrawerToggleState()
}

onMounted(() => {
  if (typeof window === 'undefined') return
  window.addEventListener(
    ALERT_TASK_NOTIFICATION_PREFS_UPDATED_EVENT,
    handleAlertTaskNotificationPrefsUpdated,
  )
})

onUnmounted(() => {
  if (typeof window === 'undefined') return
  window.removeEventListener(
    ALERT_TASK_NOTIFICATION_PREFS_UPDATED_EVENT,
    handleAlertTaskNotificationPrefsUpdated,
  )
})
</script>

<template>
  <div class="alert-drawer-toggle-group">
    <button
      type="button"
      class="alert-drawer-toggle-btn"
      :class="{ active: enableAudio }"
      :title="$t('strategy.strategy_alert.tooltip.audible_alarm')"
      :aria-pressed="enableAudio ? 'true' : 'false'"
      @click="handleToggleAudio"
    >
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
      >
        <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path>
        <path d="M13.73 21a2 2 0 0 1-3.46 0"></path>
      </svg>
    </button>
    <button
      type="button"
      class="alert-drawer-toggle-btn"
      :class="{ active: enableNotify }"
      :title="$t('strategy.strategy_alert.tooltip.system_pop_up_window')"
      :aria-pressed="enableNotify ? 'true' : 'false'"
      :disabled="updatingNotify"
      @click="handleToggleNotify"
    >
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
      >
        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
      </svg>
    </button>
  </div>
</template>

<style scoped>
.alert-drawer-toggle-group {
  display: flex;
  align-items: center;
  gap: 10px;
  order: 1;
  margin-left: 9px;
}

.alert-drawer-toggle-btn {
  width: 11px;
  height: 11px;
  padding: 0;
  border: none;
  background: transparent;
  cursor: pointer;
  color: var(--text-tertiary);
  transition: all 0.2s ease;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.alert-drawer-toggle-btn svg {
  width: 100%;
  height: 100%;
  pointer-events: none;
}

.alert-drawer-toggle-btn:hover {
  color: var(--text-primary);
  transform: scale(1.1);
}

.alert-drawer-toggle-btn.active {
  color: var(--accent-gold);
}

.alert-drawer-toggle-btn.active:hover {
  color: var(--accent-gold);
}
</style>
