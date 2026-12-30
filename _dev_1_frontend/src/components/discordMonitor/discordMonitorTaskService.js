import api from '@/services/api/client'
import { createMonitorTaskDeletionGuard } from '@/composables/socialMedia/monitorTaskDeletion'
import { getBackendI18nPayloadRawValue } from '@/i18n/backendI18nPayload'

const normalizeList = (items) => (Array.isArray(items) ? items.filter(Boolean) : [])

export const normalizeDiscordMonitorCard = (card) => ({
  ...card,
  discord_card_id: String(card?.discord_card_id || '').trim(),
  discord_card_type: String(card?.discord_card_type || '').trim(),
  discord_account_id: String(card?.discord_account_id || '').trim(),
  discord_guild_id: String(card?.discord_guild_id || '').trim(),
  discord_channel_id: String(card?.discord_channel_id || '').trim(),
  discord_thread_id: String(card?.discord_thread_id || '').trim(),
  discord_user_id: String(card?.discord_user_id || '').trim(),
  discord_card_nickname: String(card?.discord_card_nickname || '').trim(),
  discord_object_name: String(card?.discord_object_name || '').trim(),
})

export const normalizeDiscordMonitorCards = (cards) => ({
  guilds: normalizeList(cards?.guilds).map(normalizeDiscordMonitorCard),
  channels: normalizeList(cards?.channels).map(normalizeDiscordMonitorCard),
  threads: normalizeList(cards?.threads).map(normalizeDiscordMonitorCard),
  members: normalizeList(cards?.members).map(normalizeDiscordMonitorCard),
})

export const normalizeDiscordMonitorTaskGroup = (group) => ({
  id: String(group?.discord_task_group_id || '').trim(),
  title: String(group?.discord_task_group_title || '').trim(),
  titleOriginal: String(group?.discord_task_group_title || '').trim(),
  titlePayload: getBackendI18nPayloadRawValue(group, 'discord_task_group_title'),
  collapsed: Boolean(group?.discord_task_group_collapsed),
  taskIds: normalizeList(group?.discord_task_group_task_ids).map((item) =>
    String(item || '').trim(),
  ),
})

export const normalizeDiscordMonitorTask = (task) => ({
  ...task,
  discord_monitor_task_id: String(task?.discord_monitor_task_id || '').trim(),
  discord_task_alias: String(task?.discord_task_alias || '').trim(),
  discord_account_id: String(task?.discord_account_id || '').trim(),
  discord_task_group_id: String(task?.discord_task_group_id || '').trim(),
  discord_target_card_id: String(task?.discord_target_card_id || '').trim(),
  discord_sender_card_id: String(task?.discord_sender_card_id || '').trim(),
  discord_guild_id: String(task?.discord_guild_id || '').trim(),
  discord_channel_id: String(task?.discord_channel_id || '').trim(),
  discord_thread_id: String(task?.discord_thread_id || '').trim(),
  discord_sender_id: String(task?.discord_sender_id || '').trim(),
  discord_keyword_mode: String(task?.discord_keyword_mode || 'off').trim(),
  discord_keyword_blacklist_text: String(task?.discord_keyword_blacklist_text || '').trim(),
  discord_keyword_whitelist_text: String(task?.discord_keyword_whitelist_text || '').trim(),
  discord_keywords: normalizeList(task?.discord_keywords).map((item) => String(item || '').trim()),
  discord_negative_keywords: normalizeList(task?.discord_negative_keywords).map((item) =>
    String(item || '').trim(),
  ),
  discord_use_global_keywords: Boolean(task?.discord_use_global_keywords),
  discord_enable_media: Boolean(task?.discord_enable_media),
  discord_enable_message_record: Boolean(task?.discord_enable_message_record),
  discord_task_runtime_ready: Boolean(task?.discord_task_runtime_ready),
  discord_task_runtime_status: String(task?.discord_task_runtime_status || '').trim(),
  discord_task_runtime_connected: Boolean(task?.discord_task_runtime_connected),
  discord_trigger_cool_down_seconds: Number(task?.discord_trigger_cool_down_seconds || 0) || 0,
  discord_trigger_count: Math.max(0, Number(task?.discord_trigger_count || 0) || 0),
})

const normalizeDiscordTaskSnapshot = (data) => ({
  tasks: normalizeList(data?.tasks).map(normalizeDiscordMonitorTask),
  groups: normalizeList(data?.task_groups).map(normalizeDiscordMonitorTaskGroup),
  defaultGroupId: String(data?.default_task_group_id || '').trim(),
})

export const fetchDiscordMonitorCaptureGuilds = async (discordAccountId) => {
  const { data } = await api.get('/discord-monitor/capture/guilds', {
    params: { discordAccountId },
  })
  return normalizeList(data?.guilds)
}

export const fetchDiscordMonitorCaptureChannels = async ({ discordAccountId, guildId }) => {
  const { data } = await api.get('/discord-monitor/capture/channels', {
    params: { discordAccountId, guildId },
  })
  return normalizeList(data?.channels)
}

export const fetchDiscordMonitorCaptureMembers = async ({ discordAccountId, guildId }) => {
  const { data } = await api.get('/discord-monitor/capture/members', {
    params: { discordAccountId, guildId },
  })
  return {
    members: normalizeList(data?.members),
    unavailable: Boolean(data?.unavailable),
    reason: String(data?.reason || '').trim(),
  }
}

export const fetchDiscordMonitorCards = async () => {
  const { data } = await api.get('/discord-monitor/cards')
  return normalizeDiscordMonitorCards(data?.cards)
}

export const createDiscordMonitorCard = async ({
  cardType,
  discordAccountId,
  source,
  nickname = '',
}) => {
  const { data } = await api.post('/discord-monitor/cards', {
    cardType,
    discordAccountId,
    source,
    nickname,
  })
  return normalizeDiscordMonitorCard(data?.card || {})
}

export const updateDiscordMonitorCard = async (discordCardId, payload) => {
  const { data } = await api.patch(
    `/discord-monitor/cards/${encodeURIComponent(discordCardId)}`,
    payload,
  )
  return normalizeDiscordMonitorCard(data?.card || {})
}

export const deleteDiscordMonitorCard = async (discordCardId) => {
  const { data } = await api.delete(`/discord-monitor/cards/${encodeURIComponent(discordCardId)}`)
  return normalizeDiscordMonitorCard(data?.card || {})
}

const { readSnapshot, deleteTask } = createMonitorTaskDeletionGuard(
  (task) => task.discord_monitor_task_id,
  normalizeDiscordTaskSnapshot,
)

export const fetchDiscordMonitorTasks = async () => {
  return readSnapshot(api.get('/discord-monitor/tasks'))
}

export const createDiscordMonitorTask = async (payload) => {
  const { data } = await api.post('/discord-monitor/tasks', payload)
  return normalizeDiscordMonitorTask(data?.task || {})
}

export const updateDiscordMonitorTask = async (discordMonitorTaskId, payload) => {
  const { data } = await api.patch(
    `/discord-monitor/tasks/${encodeURIComponent(discordMonitorTaskId)}`,
    payload,
  )
  return normalizeDiscordMonitorTask(data?.task || {})
}

export const deleteDiscordMonitorTask = async (discordMonitorTaskId) => {
  const { data } = await deleteTask(
    discordMonitorTaskId,
    api.delete(`/discord-monitor/tasks/${encodeURIComponent(discordMonitorTaskId)}`),
  )
  return normalizeDiscordMonitorTask(data?.task || {})
}

export const createDiscordMonitorTaskGroup = async (payload = {}) => {
  return readSnapshot(api.post('/discord-monitor/task-groups', payload))
}

export const updateDiscordMonitorTaskGroup = async (discordTaskGroupId, payload) => {
  return readSnapshot(api.patch(
    `/discord-monitor/task-groups/${encodeURIComponent(discordTaskGroupId)}`,
    payload,
  ))
}

export const deleteDiscordMonitorTaskGroup = async (discordTaskGroupId) => {
  return readSnapshot(api.delete(
    `/discord-monitor/task-groups/${encodeURIComponent(discordTaskGroupId)}`,
  ))
}

export const saveDiscordMonitorTaskGroupLayout = async ({ groups, defaultGroupId }) => {
  return readSnapshot(api.put('/discord-monitor/task-groups/layout', {
    taskGroups: normalizeList(groups).map((group) => ({
      id: group.id,
      title: group.title === group.titleOriginal ? group.titlePayload : group.title,
      collapsed: Boolean(group.collapsed),
      taskIds: normalizeList(group.taskIds),
    })),
    defaultTaskGroupId: defaultGroupId,
  }))
}

export const fetchDiscordMonitorGlobalKeywords = async () => {
  const { data } = await api.get('/discord-monitor/global-keywords')
  return data?.global_keywords || {}
}

export const saveDiscordMonitorGlobalKeywords = async (payload) => {
  const { data } = await api.put('/discord-monitor/global-keywords', payload)
  return data?.global_keywords || {}
}

export const normalizeDiscordMonitorChatRecordSettings = (value) => ({
  maxRecords: Number(value?.max_records || 10000) || 10000,
  updatedAt: String(value?.updated_at || '').trim(),
})

export const normalizeDiscordMonitorChatRecordStorageUsage = (value) => {
  const recordBytes = Number(value?.record_bytes || 0) || 0
  const mediaBytes = Number(value?.media_bytes || 0) || 0
  return {
    recordBytes,
    mediaBytes,
    totalBytes: recordBytes + mediaBytes,
  }
}

export const fetchDiscordMonitorChatRecords = async ({ discordAccountId, page, pageSize }) => {
  const { data } = await api.get('/discord-monitor/chat-records', {
    params: { discordAccountId, page, page_size: pageSize },
  })
  return {
    records: normalizeList(data?.records),
    pagination: data?.pagination,
    storageUsage: normalizeDiscordMonitorChatRecordStorageUsage(data?.storage_usage),
  }
}

export const fetchDiscordMonitorChatRecordFileBlob = async (
  discordRecordId,
  { attachmentIndex = 0, signal, onDownloadProgress } = {},
) => {
  const { data } = await api.get(
    `/discord-monitor/chat-records/${encodeURIComponent(discordRecordId)}/file`,
    {
      params: { attachmentIndex: Number(attachmentIndex) || 0 },
      responseType: 'blob',
      signal,
      onDownloadProgress,
      timeout: 0,
    },
  )
  return data
}

export const fetchDiscordMonitorChatRecordSettings = async () => {
  const { data } = await api.get('/discord-monitor/chat-record-settings')
  return normalizeDiscordMonitorChatRecordSettings(data?.settings || data)
}

export const saveDiscordMonitorChatRecordSettings = async ({ maxRecords }) => {
  const { data } = await api.put('/discord-monitor/chat-record-settings', {
    maxRecords: Number(maxRecords),
  })
  return normalizeDiscordMonitorChatRecordSettings(data?.settings || data)
}

export const clearDiscordMonitorChatRecords = async () => {
  const { data } = await api.delete('/discord-monitor/chat-records')
  return data || {}
}

export const deleteDiscordMonitorChatRecord = async (discordRecordId) => {
  const { data } = await api.delete(
    `/discord-monitor/chat-records/${encodeURIComponent(discordRecordId)}`,
  )
  return data || {}
}
