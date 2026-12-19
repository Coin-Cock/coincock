<script setup>
import { computed, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import twitterDefaultAvatarUrl from '@/assets/images/twitter-monitor/twitter-default-avatar.jpg'
import {
  deleteTwitterMonitorChatRecord,
  fetchTwitterMonitorChatRecords,
} from '@/components/twitterMonitor/twitterMonitorTaskService'
import { buildTwitterMonitorCardGenerateConfirmText } from '@/components/twitterMonitor/twitterMonitorCardConfirmText'
import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'

const props = defineProps({
  selectedAccountId: { type: String, default: '' },
  cards: { type: Array, default: () => [] },
  avatarUrls: { type: Object, default: () => ({}) },
})

const emit = defineEmits([
  'generate-card-from-history',
  'loading-change',
  'locate-task',
  'storage-usage-change',
])

const records = ref([])
const loading = ref(false)
const avatarErrorKeys = ref(new Set())

const PUSH_ENGINE_X_ACTIVITY_API = 'x_activity_api'
const ACTIVITY_TWEET_EVENT_TYPES = new Set(['post.create', 'post.delete'])
const ACTIVITY_EVENT_LABEL_KEYS = Object.freeze({
  'post.create': 'ui.app.text.twitter_monitor_activity_event_post_create',
  'post.delete': 'ui.app.text.twitter_monitor_activity_event_post_delete',
  'profile.update.bio': 'ui.app.text.twitter_monitor_activity_event_profile_bio',
  'profile.update.profile_picture': 'ui.app.text.twitter_monitor_activity_event_profile_avatar',
  'profile.update.banner_picture': 'ui.app.text.twitter_monitor_activity_event_profile_banner',
  'profile.update.screenname': 'ui.app.text.twitter_monitor_activity_event_profile_display_name',
  'profile.update.handle': 'ui.app.text.twitter_monitor_activity_event_profile_handle',
  'profile.update.geo': 'ui.app.text.twitter_monitor_activity_event_profile_location',
  'profile.update.url': 'ui.app.text.twitter_monitor_activity_event_profile_url',
  'profile.update.verified_badge': 'ui.app.text.twitter_monitor_activity_event_profile_verified_badge',
  'profile.update.affiliate_badge': 'ui.app.text.twitter_monitor_activity_event_profile_affiliate_badge',
  'spaces.start': 'ui.app.text.twitter_monitor_activity_event_space_start',
  'spaces.end': 'ui.app.text.twitter_monitor_activity_event_space_end',
})
const CONTENT_TYPE_LABEL_KEYS = Object.freeze({
  post: 'ui.app.text.twitter_monitor_content_mode_post',
  reply: 'ui.app.text.twitter_monitor_content_mode_reply',
  retweet: 'ui.app.text.twitter_monitor_content_mode_retweet',
  quote: 'ui.app.text.twitter_monitor_content_mode_quote',
})

const normalizeText = (value) => String(value || '').trim()

const normalizeUsername = (value) => normalizeText(value).replace(/^@+/, '').trim()

const isValidUsername = (value) => /^[A-Za-z0-9_]{1,15}$/.test(normalizeUsername(value))

const sortedRecords = computed(() =>
  [...records.value].sort((left, right) =>
    String(right?.received_at || '').localeCompare(String(left?.received_at || '')),
  ),
)

const cardLookup = computed(() => {
  const byUserId = new Map()
  const byUsername = new Map()
  ;(Array.isArray(props.cards) ? props.cards : []).forEach((card) => {
    const userId = normalizeText(card?.twitter_user_id)
    const username = normalizeUsername(card?.twitter_username).toLowerCase()
    if (userId) byUserId.set(userId, card)
    if (username) byUsername.set(username, card)
  })
  return { byUserId, byUsername }
})

const formatRecordTime = (record) => {
  const timeText = String(record?.twitter_post_created_at || record?.received_at || '').trim()
  if (!timeText) return '--'
  return formatDateTimeInAppTimeZone(timeText, { fallback: timeText, includeSeconds: true })
}

const resolveAuthorCard = (record) => {
  const userId = normalizeText(record?.twitter_post_author_id)
  const username = normalizeUsername(record?.twitter_post_author_username).toLowerCase()
  return (
    (userId ? cardLookup.value.byUserId.get(userId) : null) ||
    (username ? cardLookup.value.byUsername.get(username) : null) ||
    null
  )
}

const getAuthorNameText = (record) => {
  const card = resolveAuthorCard(record)
  return (
    normalizeText(card?.twitter_card_name) ||
    normalizeText(card?.twitter_display_name) ||
    normalizeText(record?.twitter_post_author_name) ||
    getUsernameText(record) ||
    normalizeText(record?.twitter_post_author_id) ||
    '--'
  )
}

const getUsernameValue = (record) => normalizeUsername(record?.twitter_post_author_username)

const getUsernameText = (record) => {
  const username = getUsernameValue(record)
  return username ? `@${username}` : ''
}

const getAvatarErrorKey = (record, avatarUrl) =>
  `${normalizeText(record?.twitter_record_id)}::${normalizeText(avatarUrl)}`

const hasGeneratedCard = (record) => Boolean(resolveAuthorCard(record))

const isDefaultAvatarRecord = (record) => !hasGeneratedCard(record)

const getRecordAvatarUrl = (record) => {
  const card = resolveAuthorCard(record)
  const cardId = normalizeText(card?.twitter_card_id)
  const cardAvatarUrl = cardId ? normalizeText(props.avatarUrls[cardId]) : ''
  const avatarUrl = cardAvatarUrl || twitterDefaultAvatarUrl
  return avatarErrorKeys.value.has(getAvatarErrorKey(record, avatarUrl))
    ? twitterDefaultAvatarUrl
    : avatarUrl
}

const handleAvatarError = (record, avatarUrl) => {
  const nextKeys = new Set(avatarErrorKeys.value)
  nextKeys.add(getAvatarErrorKey(record, avatarUrl))
  avatarErrorKeys.value = nextKeys
}

const handleDefaultAvatarClick = (record) => {
  if (!isDefaultAvatarRecord(record)) return
  if (!props.selectedAccountId) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_account_required'))
    return
  }
  const username = getUsernameValue(record)
  if (!username) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_card_username_required'))
    return
  }
  if (!isValidUsername(username)) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_card_username_invalid'))
    return
  }
  if (!window.confirm(buildTwitterMonitorCardGenerateConfirmText())) return
  emit('generate-card-from-history', { username })
}

const getActivityEventType = (record) => normalizeText(record?.twitter_activity_event_type)

const isActivityRecord = (record) =>
  normalizeText(record?.twitter_push_engine).toLowerCase() === PUSH_ENGINE_X_ACTIVITY_API

const isTweetLikeRecord = (record) => {
  if (!isActivityRecord(record)) return true
  return ACTIVITY_TWEET_EVENT_TYPES.has(getActivityEventType(record))
}

const getActivityEventText = (record) => {
  const eventType = getActivityEventType(record)
  const labelKey = ACTIVITY_EVENT_LABEL_KEYS[eventType]
  return labelKey ? tGlobal(labelKey) : eventType || '--'
}

const getContentTypeText = (record) => {
  const contentType = normalizeText(record?.twitter_content_type)
  const labelKey = CONTENT_TYPE_LABEL_KEYS[contentType]
  if (labelKey) return tGlobal(labelKey)
  return contentType || getActivityEventText(record)
}

const getPushEngineText = (record) =>
  isActivityRecord(record)
    ? tGlobal('ui.app.text.twitter_monitor_push_engine_x_activity_api')
    : tGlobal('ui.app.text.twitter_monitor_push_engine_filtered_stream')

const getTweetText = (record) => normalizeText(record?.twitter_post_text) || '--'

const getTweetMetaItems = (record) =>
  [
    { key: 'task', label: tGlobal('ui.app.text.twitter_monitor_history_task_label'), value: normalizeText(record?.twitter_task_display_label || record?.twitter_monitor_task_id), action: 'task' },
    { key: 'engine', label: tGlobal('ui.app.text.twitter_monitor_history_push_engine_label'), value: getPushEngineText(record) },
    { key: 'type', label: tGlobal('ui.app.text.twitter_monitor_history_content_type_label'), value: getContentTypeText(record) },
    { key: 'rule', label: tGlobal('ui.app.text.twitter_monitor_history_matching_rule_label'), value: normalizeText(record?.twitter_matching_rule_tag) },
  ].filter((item) => item.value)

const getActivityDetailRows = (record) =>
  [
    { key: 'event', label: tGlobal('ui.app.text.twitter_monitor_history_event_type_label'), value: getActivityEventText(record) },
    { key: 'uuid', label: tGlobal('ui.app.text.twitter_monitor_history_event_uuid_label'), value: normalizeText(record?.twitter_activity_event_uuid) },
    { key: 'content', label: tGlobal('ui.app.text.twitter_monitor_history_event_content_label'), value: getTweetText(record) },
    { key: 'task', label: tGlobal('ui.app.text.twitter_monitor_history_task_label'), value: normalizeText(record?.twitter_task_display_label || record?.twitter_monitor_task_id), action: 'task' },
    { key: 'rule', label: tGlobal('ui.app.text.twitter_monitor_history_rule_preview_label'), value: normalizeText(record?.twitter_rule_preview) },
  ].filter((item) => item.value)

const handleOpenPost = (record) => {
  const url = normalizeText(record?.twitter_post_url)
  if (!url) return
  window.open(url, '_blank', 'noopener,noreferrer')
}

const refresh = async () => {
  loading.value = true
  emit('loading-change', true)
  try {
    const snapshot = await fetchTwitterMonitorChatRecords({
      twitterAccountId: props.selectedAccountId,
      limit: 800,
    })
    records.value = snapshot.records
    emit('storage-usage-change', snapshot.storageUsage)
  } finally {
    loading.value = false
    emit('loading-change', false)
  }
}

const handleDeleteRecord = async (record) => {
  const recordId = String(record?.twitter_record_id || '').trim()
  if (!recordId) return
  if (!window.confirm(tGlobal('ui.app.text.twitter_monitor_history_delete_confirm'))) return
  await deleteTwitterMonitorChatRecord(recordId)
  await refresh()
}

watch(
  () => props.selectedAccountId,
  () => {
    refresh().catch(() => {})
  },
)

onMounted(refresh)

defineExpose({
  refresh,
})
</script>

<template>
  <section class="trade-panel twitter-monitor-history">
    <div v-if="loading && !records.length" class="twitter-monitor-history__empty">
      {{ $t('ui.app.text.loading') }}
    </div>
    <div v-else-if="!sortedRecords.length" class="twitter-monitor-history__empty">
      {{ $t('ui.app.text.twitter_monitor_history_empty') }}
    </div>
    <article
      v-for="record in sortedRecords"
      :key="record.twitter_record_id"
      class="twitter-monitor-history-item"
    >
      <button
        v-if="isDefaultAvatarRecord(record)"
        type="button"
        class="twitter-monitor-history-item__avatar twitter-monitor-history-item__avatar--button"
        :aria-label="$t('ui.app.text.twitter_monitor_history_generate_card_from_avatar_title', { p0: getUsernameText(record) || getAuthorNameText(record) })"
        :title="$t('ui.app.text.twitter_monitor_history_generate_card_from_avatar_title', { p0: getUsernameText(record) || getAuthorNameText(record) })"
        @click="handleDefaultAvatarClick(record)"
      >
        <img
          :src="getRecordAvatarUrl(record)"
          alt=""
          @error="handleAvatarError(record, getRecordAvatarUrl(record))"
        />
      </button>
      <div v-else class="twitter-monitor-history-item__avatar" aria-hidden="true">
        <img
          :src="getRecordAvatarUrl(record)"
          alt=""
          @error="handleAvatarError(record, getRecordAvatarUrl(record))"
        />
      </div>

      <div class="twitter-monitor-history-item__body">
        <div class="twitter-monitor-history-item__topline">
          <div class="twitter-monitor-history-item__identity">
            <strong class="twitter-monitor-history-item__name">{{ getAuthorNameText(record) }}</strong>
            <span v-if="getUsernameText(record)" class="twitter-monitor-history-item__username">
              {{ getUsernameText(record) }}
            </span>
            <time class="twitter-monitor-history-item__time">{{ formatRecordTime(record) }}</time>
          </div>
          <div class="twitter-monitor-history-item__actions">
            <button
              v-if="record.twitter_post_url"
              type="button"
              class="twitter-monitor-history-item__icon-btn"
              :aria-label="$t('ui.app.text.twitter_monitor_history_open_post')"
              :title="$t('ui.app.text.twitter_monitor_history_open_post')"
              @click="handleOpenPost(record)"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M14 4h6v6"></path>
                <path d="M10 14 20 4"></path>
                <path d="M20 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h4"></path>
              </svg>
            </button>
            <button
              type="button"
              class="twitter-monitor-history-item__icon-btn twitter-monitor-history-item__icon-btn--danger"
              :aria-label="$t('ui.app.text.telegram_monitor_task_delete_button')"
              :title="$t('ui.app.text.telegram_monitor_task_delete_button')"
              @click="handleDeleteRecord(record)"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M3 6h18"></path>
                <path d="M8 6V4h8v2"></path>
                <path d="M6 6l1 14h10l1-14"></path>
                <path d="M10 10v6"></path>
                <path d="M14 10v6"></path>
              </svg>
            </button>
          </div>
        </div>

        <p v-if="isTweetLikeRecord(record)" class="twitter-monitor-history-item__text">
          {{ getTweetText(record) }}
        </p>
        <div v-else class="twitter-monitor-history-item__details">
          <div
            v-for="detail in getActivityDetailRows(record)"
            :key="detail.key"
            class="twitter-monitor-history-item__detail-row"
          >
            <span class="twitter-monitor-history-item__detail-label">{{ detail.label }}</span>
            <button
              v-if="detail.action === 'task'"
              type="button"
              class="twitter-monitor-history-item__plain-action"
              @click="emit('locate-task', record.twitter_monitor_task_id)"
            >
              {{ detail.value }}
            </button>
            <span v-else class="twitter-monitor-history-item__detail-value">{{ detail.value }}</span>
          </div>
        </div>

        <div v-if="isTweetLikeRecord(record)" class="twitter-monitor-history-item__meta">
          <template
            v-for="item in getTweetMetaItems(record)"
            :key="item.key"
          >
            <button
              v-if="item.action === 'task'"
              type="button"
              class="twitter-monitor-history-item__meta-item twitter-monitor-history-item__plain-action"
              @click="emit('locate-task', record.twitter_monitor_task_id)"
            >
              <span>{{ item.label }}</span>
              <span>{{ item.value }}</span>
            </button>
            <span v-else class="twitter-monitor-history-item__meta-item">
              <span>{{ item.label }}</span>
              <span>{{ item.value }}</span>
            </span>
          </template>
        </div>
      </div>
    </article>
  </section>
</template>

<style scoped>
.twitter-monitor-history {
  --twitter-monitor-history-bg: #ffffff;
  --twitter-monitor-history-divider: #eff3f4;
  --twitter-monitor-history-icon: #536471;
  --twitter-monitor-history-meta-line-height: 14px;
  --twitter-monitor-history-avatar-size: calc(var(--twitter-monitor-history-meta-line-height) * 3.5);
  order: 2;
  display: flex;
  flex-direction: column;
  gap: 0;
  padding: 0;
  border-color: var(--twitter-monitor-history-divider);
  background: var(--twitter-monitor-history-bg);
  overflow: hidden;
}

.twitter-monitor-history__empty {
  padding: 30px 10px;
  color: var(--text-tertiary);
  font-size: 13px;
  text-align: center;
}

.twitter-monitor-history-item {
  display: grid;
  grid-template-columns: var(--twitter-monitor-history-avatar-size) minmax(0, 1fr);
  gap: 10px;
  min-width: 0;
  padding: 10px 16px 9px;
  border-bottom: 1px solid var(--twitter-monitor-history-divider);
  background: var(--twitter-monitor-history-bg);
  color: var(--text-primary);
}

.twitter-monitor-history-item:last-child {
  border-bottom: none;
}

.twitter-monitor-history-item__avatar {
  width: var(--twitter-monitor-history-avatar-size);
  height: var(--twitter-monitor-history-avatar-size);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  align-self: start;
  padding: 0;
  border: none;
  border-radius: 50%;
  background: color-mix(in srgb, var(--text-tertiary) 12%, transparent);
  overflow: hidden;
}

.twitter-monitor-history-item__avatar--button {
  cursor: pointer;
}

.twitter-monitor-history-item__avatar--button:hover,
.twitter-monitor-history-item__avatar--button:focus-visible {
  outline: 2px solid color-mix(in srgb, var(--twitter-monitor-history-icon) 72%, transparent);
  outline-offset: 2px;
}

.twitter-monitor-history-item__avatar img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.twitter-monitor-history-item__body {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.twitter-monitor-history-item__topline {
  min-width: 0;
  min-height: var(--twitter-monitor-history-meta-line-height);
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  gap: 8px;
  align-items: start;
}

.twitter-monitor-history-item__identity {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 5px;
  overflow: hidden;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: var(--twitter-monitor-history-meta-line-height);
  white-space: nowrap;
}

.twitter-monitor-history-item__name {
  min-width: 0;
  overflow: hidden;
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 800;
  line-height: var(--twitter-monitor-history-meta-line-height);
  text-overflow: ellipsis;
}

.twitter-monitor-history-item__username,
.twitter-monitor-history-item__time {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  color: var(--text-secondary);
  line-height: var(--twitter-monitor-history-meta-line-height);
  text-overflow: ellipsis;
}

.twitter-monitor-history-item__time {
  flex-shrink: 0;
}

.twitter-monitor-history-item__actions {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 2px;
  min-height: var(--twitter-monitor-history-meta-line-height);
}

.twitter-monitor-history-item__icon-btn {
  width: 22px;
  height: 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: var(--twitter-monitor-history-icon);
  cursor: pointer;
}

.twitter-monitor-history-item__icon-btn:hover,
.twitter-monitor-history-item__icon-btn:focus-visible {
  background: color-mix(in srgb, var(--twitter-monitor-history-icon) 12%, transparent);
  outline: none;
}

.twitter-monitor-history-item__icon-btn--danger:hover,
.twitter-monitor-history-item__icon-btn--danger:focus-visible {
  color: var(--accent-red);
  background: color-mix(in srgb, var(--accent-red) 12%, transparent);
}

.twitter-monitor-history-item__icon-btn svg {
  width: 17.5px;
  height: 17.5px;
  display: block;
  stroke: currentColor;
  stroke-width: 1.9;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.twitter-monitor-history-item__text {
  margin: 0;
  color: var(--text-primary);
  font-size: 14px;
  line-height: 1.38;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.twitter-monitor-history-item__meta {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 2px;
  color: var(--text-secondary);
  font-size: 11px;
  line-height: 1.25;
}

.twitter-monitor-history-item__meta-item {
  min-width: 0;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: inherit;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.twitter-monitor-history-item__details {
  min-width: 0;
  display: grid;
  gap: 3px;
  margin-top: 1px;
}

.twitter-monitor-history-item__detail-row {
  min-width: 0;
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 8px;
  align-items: start;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.35;
}

.twitter-monitor-history-item__detail-label {
  color: var(--text-tertiary);
  white-space: nowrap;
}

.twitter-monitor-history-item__detail-value {
  min-width: 0;
  color: var(--text-primary);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.twitter-monitor-history-item__plain-action {
  min-width: 0;
  padding: 0;
  border: none;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  text-decoration: none;
}

.twitter-monitor-history-item__plain-action:hover,
.twitter-monitor-history-item__plain-action:focus-visible {
  color: var(--accent-gold);
  outline: none;
}

:global([data-theme='light'] .twitter-monitor-history) {
  --twitter-monitor-history-bg: #ffffff;
  --twitter-monitor-history-divider: #eff3f4;
  --twitter-monitor-history-icon: #536471;
}

:global([data-theme='dark'] .twitter-monitor-history),
:global([data-theme='hyperliquid'] .twitter-monitor-history) {
  --twitter-monitor-history-bg: #000000;
  --twitter-monitor-history-divider: #2f3336;
  --twitter-monitor-history-icon: #71767b;
}

@media (max-width: 640px) {
  .twitter-monitor-history-item {
    padding-right: 12px;
    padding-left: 12px;
  }

  .twitter-monitor-history-item__identity {
    align-items: flex-start;
    flex-wrap: wrap;
    white-space: normal;
  }
}
</style>
