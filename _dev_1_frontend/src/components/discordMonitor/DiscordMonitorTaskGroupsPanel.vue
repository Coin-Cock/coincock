<script setup>
import { tGlobal } from '@/i18n'
import {
  createDiscordMonitorTaskGroup,
  deleteDiscordMonitorTaskGroup,
  updateDiscordMonitorTaskGroup,
} from '@/components/discordMonitor/discordMonitorTaskService'

const props = defineProps({
  groups: { type: Array, default: () => [] },
  defaultGroupId: { type: String, default: '' },
})

const emit = defineEmits(['refresh'])

const getGroupTitle = (group) =>
  String(group?.title || '').trim() ||
  tGlobal('ui.app.text.discord_monitor_task_default_group_title')

const handleCreate = async () => {
  const title = window.prompt(tGlobal('ui.app.text.discord_monitor_task_group_create_prompt'))
  if (title === null) return
  await createDiscordMonitorTaskGroup({ discordTaskGroupTitle: String(title || '').trim() })
  emit('refresh')
}

const handleRename = async (group) => {
  const title = window.prompt(
    tGlobal('ui.app.text.discord_monitor_task_group_rename_prompt'),
    String(group?.title || '').trim(),
  )
  if (title === null) return
  await updateDiscordMonitorTaskGroup(group.id, {
    discordTaskGroupTitle: String(title || '').trim(),
  })
  emit('refresh')
}

const handleSetDefault = async (group) => {
  if (group.id === props.defaultGroupId) return
  await updateDiscordMonitorTaskGroup(group.id, { default: true })
  emit('refresh')
}

const handleDelete = async (group) => {
  if (group.id === props.defaultGroupId) {
    window.alert(tGlobal('ui.app.text.discord_monitor_task_group_default_delete_blocked'))
    return
  }
  if (!window.confirm(tGlobal('ui.app.text.discord_monitor_task_group_delete_confirm'))) return
  await deleteDiscordMonitorTaskGroup(group.id)
  emit('refresh')
}
</script>

<template>
  <section class="discord-monitor-task-groups">
    <header>
      <h3>{{ $t('ui.app.text.discord_monitor_task_groups_title') }}</h3>
      <button type="button" @click="handleCreate">
        {{ $t('ui.app.text.discord_monitor_task_group_add_button') }}
      </button>
    </header>
    <div v-if="!groups.length" class="discord-monitor-task-groups__empty">
      {{ $t('ui.app.text.discord_monitor_task_groups_empty') }}
    </div>
    <article v-for="group in groups" :key="group.id" class="discord-monitor-task-groups__item">
      <div>
        <strong>{{ getGroupTitle(group) }}</strong>
        <small v-if="group.id === defaultGroupId">{{
          $t('ui.app.text.discord_monitor_task_group_default_badge')
        }}</small>
      </div>
      <div class="discord-monitor-task-groups__actions">
        <button type="button" @click="handleSetDefault(group)">
          {{ $t('ui.app.text.discord_monitor_task_group_set_default_button') }}
        </button>
        <button type="button" @click="handleRename(group)">
          {{ $t('ui.app.text.discord_monitor_task_group_rename_button') }}
        </button>
        <button type="button" @click="handleDelete(group)">
          {{ $t('ui.app.text.discord_monitor_task_group_delete_button') }}
        </button>
      </div>
    </article>
  </section>
</template>

<style scoped>
.discord-monitor-task-groups {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 12px;
  border: 1px solid var(--border-color);
  border-radius: 7px;
  background: color-mix(in srgb, var(--bg-card) 92%, #5865f2 8%);
}
.discord-monitor-task-groups header,
.discord-monitor-task-groups__item,
.discord-monitor-task-groups__actions {
  display: flex;
  align-items: center;
}
.discord-monitor-task-groups header,
.discord-monitor-task-groups__item {
  justify-content: space-between;
  gap: 10px;
}
.discord-monitor-task-groups h3 {
  margin: 0;
  color: var(--text-primary);
  font-size: 13px;
}
.discord-monitor-task-groups__item {
  padding-top: 7px;
  border-top: 1px solid var(--border-color);
}
.discord-monitor-task-groups strong,
.discord-monitor-task-groups small {
  display: block;
}
.discord-monitor-task-groups strong {
  color: var(--text-primary);
  font-size: 12px;
}
.discord-monitor-task-groups small,
.discord-monitor-task-groups__empty {
  color: var(--text-tertiary);
  font-size: 11px;
}
.discord-monitor-task-groups__actions {
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 5px;
}
.discord-monitor-task-groups button {
  min-height: 25px;
  padding: 3px 7px;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 11px;
  cursor: pointer;
}
</style>
