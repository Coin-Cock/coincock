<script setup>
import TaskNotificationToggleButton from '@/components/shared/TaskNotificationToggleButton.vue'
import { reactive } from 'vue'
import api from '@/services/api/client'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import { requestTaskNotificationPermission, warnTaskNotification } from '@/components/shared/taskNotificationPermission'

const props = defineProps({ task: { type: Object, required: true } })
const { globalTasks } = useGlobalTasks()
const saving = reactive({ enableAudio: false, enableNotify: false })

async function toggle(key) {
  const id = props.task.task_id
  if (!id || saving[key] || props.task._is_frontend_optimistic_task) return
  const enabled = !props.task.params[key]
  saving[key] = true
  try {
    if (key === 'enableNotify' && enabled) void requestTaskNotificationPermission()
    const { data } = await api.put(`/tasks/${encodeURIComponent(id)}/alert-notification`, { key, enabled })
    const current = globalTasks.value[id]
    if (current) current.params[key] = data.enabled
  } catch {
    warnTaskNotification('settings_failed')
  } finally {
    saving[key] = false
  }
}
</script>

<template>
  <div class="trading-card-drawer-actions">
    <TaskNotificationToggleButton kind="audio" :active="task.params.enableAudio"
      :disabled="saving.enableAudio" @toggle="toggle('enableAudio')" />
    <TaskNotificationToggleButton kind="notify" :active="task.params.enableNotify"
      :disabled="saving.enableNotify" @toggle="toggle('enableNotify')" />
  </div>
</template>
