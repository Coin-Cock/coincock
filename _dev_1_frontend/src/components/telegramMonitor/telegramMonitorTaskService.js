import api from '@/services/api/client'
import { createMonitorTaskDeletionGuard } from '@/composables/socialMedia/monitorTaskDeletion'
import { getBackendI18nPayloadRawValue } from '@/i18n/backendI18nPayload'

const normalizeList = (items) => (Array.isArray(items) ? items.filter(Boolean) : [])

export const normalizeTelegramMonitorGlobalKeywords = (value) => ({
  blacklistText: String(value?.blacklist_text ?? value?.blacklistText ?? ''),
  blacklistKeywords: normalizeList(value?.blacklist_keywords || value?.blacklistKeywords)
    .map((item) => String(item || '').trim())
    .filter(Boolean),
  whitelistText: String(value?.whitelist_text ?? value?.whitelistText ?? ''),
  whitelistKeywords: normalizeList(value?.whitelist_keywords || value?.whitelistKeywords)
    .map((item) => String(item || '').trim())
    .filter(Boolean),
  updatedAt: String(value?.updated_at ?? value?.updatedAt ?? ''),
})

export const normalizeTelegramMonitorTaskGroup = (group) => ({
  id: String(group?.telegram_task_group_id || group?.telegramTaskGroupId || group?.id || '').trim(),
  title: String(group?.telegram_task_group_title || group?.telegramTaskGroupTitle || group?.title || '').trim(),
  titleOriginal: String(group?.telegram_task_group_title || '').trim(),
  titlePayload: getBackendI18nPayloadRawValue(group, 'telegram_task_group_title'),
  collapsed: Boolean(group?.telegram_task_group_collapsed ?? group?.telegramTaskGroupCollapsed ?? group?.collapsed),
  taskIds: normalizeList(group?.telegram_task_group_task_ids || group?.telegramTaskGroupTaskIds || group?.taskIds)
    .map((item) => String(item || '').trim())
    .filter(Boolean),
})

export const normalizeTelegramMonitorTask = (task) => ({
  ...task,
  telegram_monitor_task_id: String(task?.telegram_monitor_task_id || task?.telegramMonitorTaskId || '').trim(),
  telegram_task_alias: String(task?.telegram_task_alias || '').trim(),
  telegram_account_id: String(task?.telegram_account_id || task?.telegramAccountId || '').trim(),
  telegram_task_group_id: String(task?.telegram_task_group_id || task?.telegramTaskGroupId || '').trim(),
  telegram_target_kind: String(task?.telegram_target_kind || task?.telegramTargetKind || '').trim(),
  telegram_target_card_id: String(task?.telegram_target_card_id || task?.telegramTargetCardId || '').trim(),
  telegram_sender_card_id: String(task?.telegram_sender_card_id || task?.telegramSenderCardId || '').trim(),
  telegram_sender_match_mode: String(task?.telegram_sender_match_mode || task?.telegramSenderMatchMode || '').trim(),
  telegram_topic_match_mode: String(task?.telegram_topic_match_mode || task?.telegramTopicMatchMode || '').trim(),
  telegram_topic_ids: normalizeList(task?.telegram_topic_ids || task?.telegramTopicIds).map((item) => Number(item)),
  telegram_keyword_text: String(task?.telegram_keyword_text ?? task?.telegramKeywordText ?? ''),
  telegram_keyword_blacklist_text: String(
    task?.telegram_keyword_blacklist_text ?? task?.telegramKeywordBlacklistText ?? '',
  ),
  telegram_keyword_whitelist_text: String(
    task?.telegram_keyword_whitelist_text ?? task?.telegramKeywordWhitelistText ?? '',
  ),
  telegram_keywords: normalizeList(task?.telegram_keywords || task?.telegramKeywords).map((item) => String(item || '')),
  telegram_negative_keywords: normalizeList(task?.telegram_negative_keywords || task?.telegramNegativeKeywords)
    .map((item) => String(item || '')),
  telegram_use_global_keywords: Boolean(task?.telegram_use_global_keywords ?? task?.telegramUseGlobalKeywords ?? true),
  telegram_task_runtime_ready: Boolean(task?.telegram_task_runtime_ready),
  telegram_task_runtime_status: String(task?.telegram_task_runtime_status || '').trim(),
  telegram_task_runtime_connected: Boolean(task?.telegram_task_runtime_connected),
  telegram_trigger_count: Number.isFinite(Number(task?.telegram_trigger_count ?? task?.telegramTriggerCount))
    ? Math.max(0, Math.floor(Number(task?.telegram_trigger_count ?? task?.telegramTriggerCount)))
    : 0,
})

const normalizeTaskSnapshot = (data) => ({
  tasks: normalizeList(data?.tasks).map(normalizeTelegramMonitorTask),
  globalKeywords: normalizeTelegramMonitorGlobalKeywords(data?.global_keywords || data?.globalKeywords),
  groups: normalizeList(data?.task_groups || data?.taskGroups).map(normalizeTelegramMonitorTaskGroup),
  defaultGroupId: String(data?.default_task_group_id || data?.defaultTaskGroupId || '').trim(),
})

const { readSnapshot, deleteTask } = createMonitorTaskDeletionGuard(
  (task) => task.telegram_monitor_task_id,
  normalizeTaskSnapshot,
)

export const fetchTelegramMonitorTasks = async (signal) => {
  return readSnapshot(api.get('/telegram-monitor/tasks', { signal }))
}

export const createTelegramMonitorTask = async (payload) => {
  const { data } = await api.post('/telegram-monitor/tasks', payload)
  return normalizeTelegramMonitorTask(data?.task || {})
}

export const updateTelegramMonitorTask = async (telegramMonitorTaskId, payload) => {
  const { data } = await api.patch(
    `/telegram-monitor/tasks/${encodeURIComponent(telegramMonitorTaskId)}`,
    payload,
  )
  return normalizeTelegramMonitorTask(data?.task || {})
}

export const fetchTelegramMonitorGlobalKeywords = async () => {
  const { data } = await api.get('/telegram-monitor/global-keywords')
  return normalizeTelegramMonitorGlobalKeywords(data?.global_keywords || data?.globalKeywords)
}

export const saveTelegramMonitorGlobalKeywords = async (payload) => {
  const { data } = await api.put('/telegram-monitor/global-keywords', {
    blacklistText: String(payload?.blacklistText || ''),
    blacklistKeywords: normalizeList(payload?.blacklistKeywords).map((item) => String(item || '')),
    whitelistText: String(payload?.whitelistText || ''),
    whitelistKeywords: normalizeList(payload?.whitelistKeywords).map((item) => String(item || '')),
  })
  return normalizeTelegramMonitorGlobalKeywords(data?.global_keywords || data?.globalKeywords)
}

export const deleteTelegramMonitorTask = async (telegramMonitorTaskId) => {
  const { data } = await deleteTask(
    telegramMonitorTaskId,
    api.delete(`/telegram-monitor/tasks/${encodeURIComponent(telegramMonitorTaskId)}`),
  )
  return normalizeTelegramMonitorTask(data?.task || {})
}

export const createTelegramMonitorTaskGroup = async () => {
  return readSnapshot(api.post('/telegram-monitor/task-groups', {}))
}

export const updateTelegramMonitorTaskGroup = async (telegramTaskGroupId, payload) => {
  return readSnapshot(api.patch(
    `/telegram-monitor/task-groups/${encodeURIComponent(telegramTaskGroupId)}`,
    payload,
  ))
}

export const deleteTelegramMonitorTaskGroup = async (telegramTaskGroupId) => {
  return readSnapshot(api.delete(`/telegram-monitor/task-groups/${encodeURIComponent(telegramTaskGroupId)}`))
}

export const saveTelegramMonitorTaskGroupLayout = async ({ groups, defaultGroupId }) => {
  return readSnapshot(api.put('/telegram-monitor/task-groups/layout', {
    taskGroups: normalizeList(groups).map((group) => ({
      id: group.id,
      title: group.title === group.titleOriginal ? group.titlePayload : group.title,
      collapsed: Boolean(group.collapsed),
      taskIds: normalizeList(group.taskIds),
    })),
    defaultTaskGroupId: defaultGroupId,
  }))
}

export const normalizeTelegramMonitorChatRecordStorageUsage = (value) => ({
  recordBytes: Number(value?.record_bytes ?? value?.recordBytes ?? 0) || 0,
  mediaBytes: Number(value?.media_bytes ?? value?.mediaBytes ?? 0) || 0,
  totalBytes: Number(value?.total_bytes ?? value?.totalBytes ?? 0) || 0,
})

export const fetchTelegramMonitorChatRecords = async ({ telegramAccountId, page, pageSize, objectKey, locateId }) => {
  const { data } = await api.get('/telegram-monitor/chat-records', {
    params: { telegramAccountId, page, page_size: pageSize, object_key: objectKey || undefined, locate_id: locateId },
  })
  return {
    records: normalizeList(data?.records),
    pagination: data?.pagination,
    storageUsage: normalizeTelegramMonitorChatRecordStorageUsage(data?.storage_usage || data?.storageUsage || {}),
  }
}

export const fetchTelegramMonitorChatRecordFileBlob = async (telegramRecordId, options = {}) => {
  const { data } = await api.get(`/telegram-monitor/chat-records/${encodeURIComponent(telegramRecordId)}/file`, {
    params: options.purpose ? { purpose: options.purpose } : undefined,
    responseType: 'blob',
    signal: options.signal,
    onDownloadProgress: options.onDownloadProgress,
    timeout: 0,
  })
  return data
}

export const openTelegramMonitorChatRecordFileFolder = async (telegramRecordId) => {
  const { data } = await api.post(
    `/telegram-monitor/chat-records/${encodeURIComponent(telegramRecordId)}/file/open-folder`,
    {},
  )
  return data || {}
}

export const normalizeTelegramMonitorChatRecordSettings = (value) => ({
  maxRecords: Number.isFinite(Number(value?.max_records ?? value?.maxRecords))
    ? Number(value?.max_records ?? value?.maxRecords)
    : 10000,
  updatedAt: String(value?.updated_at ?? value?.updatedAt ?? ''),
})

export const fetchTelegramMonitorChatRecordSettings = async () => {
  const { data } = await api.get('/telegram-monitor/chat-record-settings')
  return normalizeTelegramMonitorChatRecordSettings(data?.settings || data)
}

export const saveTelegramMonitorChatRecordSettings = async ({ maxRecords }) => {
  const { data } = await api.put('/telegram-monitor/chat-record-settings', {
    maxRecords: Number(maxRecords),
  })
  return normalizeTelegramMonitorChatRecordSettings(data?.settings || data)
}

export const clearTelegramMonitorChatRecords = async () => {
  const { data } = await api.delete('/telegram-monitor/chat-records')
  return data || {}
}

export const deleteTelegramMonitorChatRecord = async (telegramRecordId) => {
  const { data } = await api.delete(`/telegram-monitor/chat-records/${encodeURIComponent(telegramRecordId)}`)
  return data || {}
}

export const deleteTelegramMonitorChatRecordsByObject = async ({ objectKey, telegramAccountId }) => {
  const { data } = await api.post('/telegram-monitor/chat-records/delete-by-object', {
    objectKey,
    telegramAccountId,
  })
  return data || {}
}
