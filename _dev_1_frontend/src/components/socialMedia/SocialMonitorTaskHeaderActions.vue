<script setup>
import { computed, reactive } from 'vue'
import { tGlobal } from '@/i18n'
import EntityLogButton from '@/components/debug/entityLogs/EntityLogButton.vue'
import TaskNotificationToggleButton from '@/components/shared/TaskNotificationToggleButton.vue'
import { requestTaskNotificationPermission, warnTaskNotification } from '@/components/shared/taskNotificationPermission'

const props = defineProps({
  platform: { type: String, required: true },
  task: { type: Object, required: true },
  save: { type: Function, required: true },
  disabled: Boolean,
})
const emit = defineEmits(['updated'])
const saving = reactive({ enableAudio: false, enableNotify: false })
const taskId = computed(() => props.task[`${props.platform}_monitor_task_id`])
const settings = computed(() => props.task.notification)
const resolveLogDetails = () => ({
  typeLabel: tGlobal(`ui.entity_log_window.text.${props.platform}_type`),
  alias: props.task[`${props.platform}_task_alias`] || '',
})

async function toggle(key) {
  if (props.disabled || saving[key] || !taskId.value) return
  saving[key] = true
  const notification = { [key]: !settings.value[key] }
  try {
    if (notification.enableNotify) void requestTaskNotificationPermission()
    const id = taskId.value
    const updated = await props.save(id, { notification })
    if (id === taskId.value) {
      emit('updated', { ...props.task, notification: { ...settings.value, [key]: updated.notification[key] } })
    }
  } catch {
    warnTaskNotification('settings_failed')
  } finally {
    saving[key] = false
  }
}
</script>

<template>
  <div v-if="taskId && !disabled" class="social-monitor-task-header-actions">
    <TaskNotificationToggleButton kind="audio" :active="settings.enableAudio"
      :disabled="saving.enableAudio" @toggle="toggle('enableAudio')" />
    <TaskNotificationToggleButton kind="notify" :active="settings.enableNotify"
      :disabled="saving.enableNotify" @toggle="toggle('enableNotify')" />
    <EntityLogButton :kind="platform" :record-id="taskId" :resolve-details="resolveLogDetails" />
  </div>
</template>

<style scoped>
.social-monitor-task-header-actions {
  --entity-log-button-size: 11px;
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: var(--task-card-drawer-icon-gap);
  margin-inline-start: -1px;
}
</style>
