import api from '@/services/api/client'
import { createMonitorTaskDeletionGuard } from '@/composables/socialMedia/monitorTaskDeletion'
import { getBackendI18nPayloadRawValue } from '@/i18n/backendI18nPayload'

const normalizeList = (items) => (Array.isArray(items) ? items.filter(Boolean) : [])
const avatarObjectUrlCache = new Map()
const avatarObjectUrlPending = new Map()
const avatarCacheKeyByCardId = new Map()
let avatarCacheGeneration = 0

const getTwitterMonitorCardId = (card) => String(card?.twitter_card_id || '').trim()
const getTwitterMonitorAvatarVersion = (card) => String(card?.twitter_avatar_updated_at || '').trim()
const getTwitterMonitorAvatarCacheKey = (card) => {
  const cardId = getTwitterMonitorCardId(card)
  const avatarVersion = getTwitterMonitorAvatarVersion(card)
  return cardId && avatarVersion ? `${cardId}:${avatarVersion}` : ''
}

const revokeAvatarObjectUrl = (cacheKey) => {
  const objectUrl = avatarObjectUrlCache.get(cacheKey)
  if (objectUrl && typeof URL !== 'undefined') URL.revokeObjectURL(objectUrl)
  avatarObjectUrlCache.delete(cacheKey)
}

const replaceAvatarCacheKey = (cardId, nextCacheKey) => {
  const previousCacheKey = avatarCacheKeyByCardId.get(cardId)
  if (previousCacheKey && previousCacheKey !== nextCacheKey) revokeAvatarObjectUrl(previousCacheKey)
  if (nextCacheKey) {
    avatarCacheKeyByCardId.set(cardId, nextCacheKey)
  } else {
    avatarCacheKeyByCardId.delete(cardId)
  }
}

export const normalizeTwitterMonitorCard = (card) => ({
  ...card,
  twitter_card_id: String(card?.twitter_card_id || card?.twitterCardId || '').trim(),
  twitter_card_type: String(card?.twitter_card_type || card?.twitterCardType || 'user').trim(),
  twitter_card_name: String(card?.twitter_card_name || card?.twitterCardName || '').trim(),
  twitter_rule_fragment: String(card?.twitter_rule_fragment || card?.twitterRuleFragment || '').trim(),
  twitter_user_id: String(card?.twitter_user_id || card?.twitterUserId || '').trim(),
  twitter_username: String(card?.twitter_username || card?.twitterUsername || '').trim(),
  twitter_display_name: String(card?.twitter_display_name || card?.twitterDisplayName || '').trim(),
  twitter_profile_image_url: String(card?.twitter_profile_image_url || card?.twitterProfileImageUrl || '').trim(),
  twitter_profile_url: String(card?.twitter_profile_url || card?.twitterProfileUrl || '').trim(),
  twitter_description: String(card?.twitter_description || card?.twitterDescription || '').trim(),
  twitter_website_url: String(card?.twitter_website_url || card?.twitterWebsiteUrl || '').trim(),
  twitter_verified: Boolean(card?.twitter_verified ?? card?.twitterVerified),
  twitter_verified_type: String(card?.twitter_verified_type || card?.twitterVerifiedType || '').trim(),
  twitter_avatar_available: Boolean(card?.twitter_avatar_available ?? card?.twitterAvatarAvailable),
  twitter_avatar_mime: String(card?.twitter_avatar_mime || card?.twitterAvatarMime || '').trim(),
  twitter_avatar_extension: String(card?.twitter_avatar_extension || card?.twitterAvatarExtension || '').trim(),
  twitter_avatar_updated_at: String(card?.twitter_avatar_updated_at || card?.twitterAvatarUpdatedAt || '').trim(),
  twitter_public_metrics:
    card?.twitter_public_metrics && typeof card.twitter_public_metrics === 'object'
      ? card.twitter_public_metrics
      : card?.twitterPublicMetrics && typeof card.twitterPublicMetrics === 'object'
        ? card.twitterPublicMetrics
        : {},
  twitter_lookup_updated_at: String(card?.twitter_lookup_updated_at || card?.twitterLookupUpdatedAt || '').trim(),
  source: card?.source && typeof card.source === 'object' ? card.source : {},
})

export const normalizeTwitterMonitorTaskGroup = (group) => ({
  id: String(group?.twitter_task_group_id || group?.twitterTaskGroupId || group?.id || '').trim(),
  title: String(group?.twitter_task_group_title || group?.twitterTaskGroupTitle || group?.title || '').trim(),
  titleOriginal: String(group?.twitter_task_group_title || '').trim(),
  titlePayload: getBackendI18nPayloadRawValue(group, 'twitter_task_group_title'),
  collapsed: Boolean(group?.twitter_task_group_collapsed ?? group?.twitterTaskGroupCollapsed ?? group?.collapsed),
  taskIds: normalizeList(group?.twitter_task_group_task_ids || group?.twitterTaskGroupTaskIds || group?.taskIds)
    .map((item) => String(item || '').trim())
    .filter(Boolean),
})

export const normalizeTwitterMonitorGlobalKeywords = (value) => ({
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

export const normalizeTwitterMonitorActivityLocalFilters = (value) => {
  const source = value && typeof value === 'object' ? value : {}
  const mode = String(source.mode || source.keywordMode || 'off').trim() === 'on' ? 'on' : 'off'
  const blacklistText = String(source.blacklist_text ?? source.blacklistText ?? '')
  const whitelistText = String(source.whitelist_text ?? source.whitelistText ?? '')
  return {
    mode,
    blacklist_text: mode === 'on' ? blacklistText : '',
    whitelist_text: mode === 'on' ? whitelistText : '',
    keywords: mode === 'on'
      ? normalizeList(source.keywords || source.whitelist_keywords || source.whitelistKeywords)
        .map((item) => String(item || '').trim())
        .filter(Boolean)
      : [],
    negative_keywords: mode === 'on'
      ? normalizeList(source.negative_keywords || source.negativeKeywords || source.blacklist_keywords || source.blacklistKeywords)
        .map((item) => String(item || '').trim())
        .filter(Boolean)
      : [],
    use_global_keywords: Boolean(source.use_global_keywords ?? source.useGlobalKeywords ?? true),
    ...(mode === 'off' && source.deleted_post_id ? { deleted_post_id: String(source.deleted_post_id) } : {}),
  }
}

export const normalizeTwitterMonitorTask = (task) => ({
  ...task,
  twitter_monitor_task_id: String(task?.twitter_monitor_task_id || task?.twitterMonitorTaskId || '').trim(),
  twitter_task_alias: String(task?.twitter_task_alias || task?.twitterTaskAlias || '').trim(),
  twitter_account_id: String(task?.twitter_account_id || task?.twitterAccountId || '').trim(),
  twitter_task_group_id: String(task?.twitter_task_group_id || task?.twitterTaskGroupId || '').trim(),
  twitter_push_engine: String(task?.twitter_push_engine || task?.twitterPushEngine || 'filtered_stream').trim(),
  twitter_content_modes: normalizeList(task?.twitter_content_modes || task?.twitterContentModes)
    .map((item) => String(item || '').trim())
    .filter(Boolean),
  twitter_visual_rules:
    task?.twitter_visual_rules && typeof task.twitter_visual_rules === 'object'
      ? task.twitter_visual_rules
      : task?.twitterVisualRules && typeof task.twitterVisualRules === 'object'
        ? task.twitterVisualRules
        : {},
  twitter_rule_preview: String(task?.twitter_rule_preview || task?.twitterRulePreview || '').trim(),
  twitter_activity_event_types: normalizeList(task?.twitter_activity_event_types || task?.twitterActivityEventTypes)
    .map((item) => String(item || '').trim())
    .filter(Boolean),
  twitter_activity_card_ids: normalizeList(task?.twitter_activity_card_ids || task?.twitterActivityCardIds)
    .map((item) => String(item || '').trim())
    .filter(Boolean),
  twitter_activity_user_ids: normalizeList(task?.twitter_activity_user_ids || task?.twitterActivityUserIds)
    .map((item) => String(item || '').trim())
    .filter(Boolean),
  twitter_activity_local_filters: normalizeTwitterMonitorActivityLocalFilters(
    task?.twitter_activity_local_filters || task?.twitterActivityLocalFilters,
  ),
  twitter_activity_rule_preview: String(task?.twitter_activity_rule_preview || task?.twitterActivityRulePreview || '').trim(),
  twitter_enable_message_record: Boolean(
    task?.twitter_enable_message_record ?? task?.twitterEnableMessageRecord,
  ),
  twitter_enable_media: Boolean(task?.twitter_enable_media ?? task?.twitterEnableMedia),
  twitter_task_limit_mode:
    String(task?.twitter_task_limit_mode ?? task?.twitterTaskLimitMode ?? 'amount').trim() === 'count'
      ? 'count'
      : 'amount',
  twitter_task_budget_amount: Number.isFinite(Number(task?.twitter_task_budget_amount ?? task?.twitterTaskBudgetAmount))
    ? Math.max(0, Number(task?.twitter_task_budget_amount ?? task?.twitterTaskBudgetAmount))
    : 0,
  twitter_task_consumed_amount: Number.isFinite(Number(task?.twitter_task_consumed_amount ?? task?.twitterTaskConsumedAmount))
    ? Math.max(0, Number(task?.twitter_task_consumed_amount ?? task?.twitterTaskConsumedAmount))
    : 0,
  twitter_task_push_limit_count: Number.isFinite(Number(task?.twitter_task_push_limit_count ?? task?.twitterTaskPushLimitCount))
    ? Math.max(0, Math.floor(Number(task?.twitter_task_push_limit_count ?? task?.twitterTaskPushLimitCount)))
    : 0,
  twitter_task_push_count: Number.isFinite(Number(task?.twitter_task_push_count ?? task?.twitterTaskPushCount))
    ? Math.max(0, Math.floor(Number(task?.twitter_task_push_count ?? task?.twitterTaskPushCount)))
    : 0,
  twitter_task_limit_paused: Boolean(task?.twitter_task_limit_paused ?? task?.twitterTaskLimitPaused),
  twitter_task_limit_pause_mode:
    String(task?.twitter_task_limit_pause_mode ?? task?.twitterTaskLimitPauseMode ?? '').trim() === 'count'
      ? 'count'
      : String(task?.twitter_task_limit_pause_mode ?? task?.twitterTaskLimitPauseMode ?? '').trim() === 'amount'
        ? 'amount'
        : '',
  twitter_activity_event_push_count: Number.isFinite(Number(task?.twitter_activity_event_push_count ?? task?.twitterActivityEventPushCount))
    ? Math.max(0, Math.floor(Number(task?.twitter_activity_event_push_count ?? task?.twitterActivityEventPushCount)))
    : 0,
  twitter_rule_field_ids: normalizeList(task?.twitter_rule_field_ids || task?.twitterRuleFieldIds)
    .map((item) => String(item || '').trim())
    .filter(Boolean),
  twitter_trigger_count: Number.isFinite(Number(task?.twitter_trigger_count ?? task?.twitterTriggerCount))
    ? Math.max(0, Math.floor(Number(task?.twitter_trigger_count ?? task?.twitterTriggerCount)))
    : 0,
  twitter_task_runtime_ready: Boolean(task?.twitter_task_runtime_ready),
  twitter_task_runtime_status: String(task?.twitter_task_runtime_status || '').trim(),
  twitter_task_runtime_connected: Boolean(task?.twitter_task_runtime_connected),
  twitter_task_runtime_push_engine: String(task?.twitter_task_runtime_push_engine || '').trim(),
  twitter_task_remote_stop_pending: Boolean(task?.twitter_task_remote_stop_pending),
})

const hasSnapshotKey = (data, key) => Object.prototype.hasOwnProperty.call(data || {}, key)

const normalizeTwitterTaskSnapshot = (data) => {
  const source = data || {}
  const snapshot = {}
  if (hasSnapshotKey(source, 'twitter_remote_stop_pending')) {
    snapshot.remoteStopPending = Boolean(source.twitter_remote_stop_pending)
  }
  if (hasSnapshotKey(source, 'tasks')) {
    snapshot.tasks = normalizeList(source.tasks).map(normalizeTwitterMonitorTask)
  }
  if (hasSnapshotKey(source, 'task_groups') || hasSnapshotKey(source, 'taskGroups')) {
    snapshot.groups = normalizeList(source.task_groups || source.taskGroups).map(normalizeTwitterMonitorTaskGroup)
  }
  if (hasSnapshotKey(source, 'default_task_group_id') || hasSnapshotKey(source, 'defaultTaskGroupId')) {
    snapshot.defaultGroupId = String(source.default_task_group_id || source.defaultTaskGroupId || '').trim()
  }
  if (hasSnapshotKey(source, 'global_keywords') || hasSnapshotKey(source, 'globalKeywords')) {
    snapshot.globalKeywords = normalizeTwitterMonitorGlobalKeywords(source.global_keywords || source.globalKeywords)
  }
  return snapshot
}

export const fetchTwitterMonitorAccountBalance = async (twitterAccountId, signal) => {
  const { data } = await api.get(
    `/twitter-monitor/accounts/${encodeURIComponent(twitterAccountId)}/balance`,
    { signal },
  )
  return Number.isFinite(data?.balance) ? data.balance : null
}

export const fetchTwitterMonitorCards = async (signal) => {
  const { data } = await api.get('/twitter-monitor/cards', { signal })
  return normalizeList(data?.cards).map(normalizeTwitterMonitorCard)
}

export const generateTwitterMonitorCard = async (payload) => {
  const { data } = await api.post('/twitter-monitor/cards/generate', payload)
  return { card: normalizeTwitterMonitorCard(data.card), updatedExisting: data.updated_existing }
}

export const refreshTwitterMonitorCard = async (twitterCardId, twitterAccountId) => {
  const { data } = await api.post(`/twitter-monitor/cards/${encodeURIComponent(twitterCardId)}/refresh`, null, {
    params: { twitterAccountId },
  })
  return normalizeTwitterMonitorCard(data?.card || {})
}

export const updateTwitterMonitorCard = async (twitterCardId, payload) => {
  const { data } = await api.patch(`/twitter-monitor/cards/${encodeURIComponent(twitterCardId)}`, payload)
  return normalizeTwitterMonitorCard(data?.card || {})
}

export const deleteTwitterMonitorCard = async (twitterCardId, deleteHistory = false) => {
  const { data } = await api.delete(`/twitter-monitor/cards/${encodeURIComponent(twitterCardId)}`, {
    params: { delete_history: deleteHistory },
  })
  return normalizeTwitterMonitorCard(data?.card || {})
}

export const getTwitterMonitorCardAvatarObjectUrl = async (card) => {
  const cardId = getTwitterMonitorCardId(card)
  const cacheKey = getTwitterMonitorAvatarCacheKey(card)
  if (!cardId || !cacheKey || !card?.twitter_avatar_available) {
    replaceAvatarCacheKey(cardId, '')
    return ''
  }
  const cachedUrl = avatarObjectUrlCache.get(cacheKey)
  if (cachedUrl) {
    replaceAvatarCacheKey(cardId, cacheKey)
    return cachedUrl
  }
  const pendingRequest = avatarObjectUrlPending.get(cacheKey)
  if (pendingRequest) return pendingRequest
  replaceAvatarCacheKey(cardId, cacheKey)
  const requestGeneration = avatarCacheGeneration
  const request = api
    .get(`/twitter-monitor/cards/${encodeURIComponent(cardId)}/avatar`, { responseType: 'blob' })
    .then(({ data }) => {
      if (!data || !data.size || typeof URL === 'undefined') return ''
      if (requestGeneration !== avatarCacheGeneration || avatarCacheKeyByCardId.get(cardId) !== cacheKey) return ''
      const objectUrl = URL.createObjectURL(data)
      avatarObjectUrlCache.set(cacheKey, objectUrl)
      return objectUrl
    })
    .catch(() => '')
    .finally(() => {
      avatarObjectUrlPending.delete(cacheKey)
    })
  avatarObjectUrlPending.set(cacheKey, request)
  return request
}

export const pruneTwitterMonitorAvatarObjectUrlCache = (cards) => {
  const validCacheKeys = new Set(
    normalizeList(cards)
      .filter((card) => card?.twitter_avatar_available)
      .map(getTwitterMonitorAvatarCacheKey)
      .filter(Boolean),
  )
  Array.from(avatarObjectUrlCache.keys()).forEach((cacheKey) => {
    if (!validCacheKeys.has(cacheKey)) revokeAvatarObjectUrl(cacheKey)
  })
  Array.from(avatarCacheKeyByCardId.entries()).forEach(([cardId, cacheKey]) => {
    if (!validCacheKeys.has(cacheKey)) avatarCacheKeyByCardId.delete(cardId)
  })
}

export const revokeAllTwitterMonitorAvatarObjectUrls = () => {
  avatarCacheGeneration += 1
  Array.from(avatarObjectUrlCache.keys()).forEach(revokeAvatarObjectUrl)
  avatarObjectUrlPending.clear()
  avatarCacheKeyByCardId.clear()
}

const { readSnapshot, deleteTask } = createMonitorTaskDeletionGuard(
  (task) => task.twitter_monitor_task_id,
  normalizeTwitterTaskSnapshot,
)

export const fetchTwitterMonitorTasks = async (signal) => {
  return readSnapshot(api.get('/twitter-monitor/tasks', { signal }))
}

export const fetchTwitterMonitorGlobalKeywords = async () => {
  const { data } = await api.get('/twitter-monitor/global-keywords')
  return normalizeTwitterMonitorGlobalKeywords(data?.global_keywords || data?.globalKeywords)
}

export const saveTwitterMonitorGlobalKeywords = async (payload) => {
  const { data } = await api.put('/twitter-monitor/global-keywords', {
    blacklistText: String(payload?.blacklistText || ''),
    blacklistKeywords: normalizeList(payload?.blacklistKeywords).map((item) => String(item || '')),
    whitelistText: String(payload?.whitelistText || ''),
    whitelistKeywords: normalizeList(payload?.whitelistKeywords).map((item) => String(item || '')),
  })
  return normalizeTwitterMonitorGlobalKeywords(data?.global_keywords || data?.globalKeywords)
}

export const fetchTwitterMonitorTaskFormLayout = async () => {
  const { data } = await api.get('/twitter-monitor/task-form-layout')
  return {
    pinnedRuleFieldIds: normalizeList(data?.layout?.pinnedRuleFieldIds)
      .map((item) => String(item || '').trim())
      .filter(Boolean),
  }
}

export const updateTwitterMonitorTaskFormLayout = async ({ pinnedRuleFieldIds }) => {
  const { data } = await api.put('/twitter-monitor/task-form-layout', {
    pinnedRuleFieldIds: normalizeList(pinnedRuleFieldIds)
      .map((item) => String(item || '').trim())
      .filter(Boolean),
  })
  return {
    pinnedRuleFieldIds: normalizeList(data?.layout?.pinnedRuleFieldIds)
      .map((item) => String(item || '').trim())
      .filter(Boolean),
  }
}

export const createTwitterMonitorTask = async (payload) => {
  const { data } = await api.post('/twitter-monitor/tasks', payload)
  return normalizeTwitterMonitorTask(data?.task || {})
}

export const updateTwitterMonitorTask = async (twitterMonitorTaskId, payload) => {
  const { data } = await api.patch(
    `/twitter-monitor/tasks/${encodeURIComponent(twitterMonitorTaskId)}`,
    payload,
  )
  return normalizeTwitterMonitorTask(data?.task || {})
}

export const deleteTwitterMonitorTask = async (twitterMonitorTaskId) => {
  const { data } = await deleteTask(
    twitterMonitorTaskId,
    api.delete(`/twitter-monitor/tasks/${encodeURIComponent(twitterMonitorTaskId)}`),
  )
  return normalizeTwitterMonitorTask(data?.task || {})
}

export const createTwitterMonitorTaskGroup = async (payload = {}) => {
  return readSnapshot(api.post('/twitter-monitor/task-groups', payload))
}

export const updateTwitterMonitorTaskGroup = async (twitterTaskGroupId, payload) => {
  return readSnapshot(api.patch(
    `/twitter-monitor/task-groups/${encodeURIComponent(twitterTaskGroupId)}`,
    payload,
  ))
}

export const deleteTwitterMonitorTaskGroup = async (twitterTaskGroupId) => {
  return readSnapshot(api.delete(`/twitter-monitor/task-groups/${encodeURIComponent(twitterTaskGroupId)}`))
}

export const saveTwitterMonitorTaskGroupLayout = async ({ groups, defaultGroupId }) => {
  return readSnapshot(api.put('/twitter-monitor/task-groups/layout', {
    taskGroups: normalizeList(groups).map((group) => ({
      id: group.id,
      title: group.title === group.titleOriginal ? group.titlePayload : group.title,
      collapsed: Boolean(group.collapsed),
      taskIds: normalizeList(group.taskIds),
    })),
    defaultTaskGroupId: defaultGroupId,
  }))
}

export const normalizeTwitterMonitorChatRecordSettings = (value) => ({
  maxRecords: Number.isFinite(Number(value?.max_records ?? value?.maxRecords))
    ? Number(value?.max_records ?? value?.maxRecords)
    : 10000,
  updatedAt: String(value?.updated_at ?? value?.updatedAt ?? ''),
})

export const normalizeTwitterMonitorChatRecordStorageUsage = (value) => ({
  recordBytes: Number(value?.record_bytes ?? value?.recordBytes ?? 0) || 0,
  mediaBytes: Number(value?.media_bytes ?? value?.mediaBytes ?? 0) || 0,
  totalBytes: Number(value?.total_bytes ?? value?.totalBytes ?? 0) || 0,
})

export const fetchTwitterMonitorChatRecords = async ({ page, pageSize, locateId }) => {
  const { data } = await api.get('/twitter-monitor/chat-records', {
    params: { page, page_size: pageSize, locate_id: locateId },
  })
  return {
    records: normalizeList(data?.records),
    pagination: data?.pagination,
    storageUsage: normalizeTwitterMonitorChatRecordStorageUsage(data?.storage_usage || data?.storageUsage || {}),
  }
}

export const fetchTwitterMonitorMedia = async (recordId, index, preview, signal) => {
  const { data } = await api.get(
    `/twitter-monitor/chat-records/${encodeURIComponent(recordId)}/media/${index}`,
    { params: { preview }, responseType: 'blob', signal },
  )
  return data
}

export const fetchTwitterMonitorChatRecordSettings = async () => {
  const { data } = await api.get('/twitter-monitor/chat-record-settings')
  return normalizeTwitterMonitorChatRecordSettings(data?.settings || data)
}

export const saveTwitterMonitorChatRecordSettings = async ({ maxRecords }) => {
  const { data } = await api.put('/twitter-monitor/chat-record-settings', {
    maxRecords: Number(maxRecords),
  })
  return normalizeTwitterMonitorChatRecordSettings(data?.settings || data)
}

export const clearTwitterMonitorChatRecords = async () => {
  const { data } = await api.delete('/twitter-monitor/chat-records')
  return data || {}
}

export const deleteTwitterMonitorChatRecord = async (twitterRecordId) => {
  const { data } = await api.delete(`/twitter-monitor/chat-records/${encodeURIComponent(twitterRecordId)}`)
  return data || {}
}
