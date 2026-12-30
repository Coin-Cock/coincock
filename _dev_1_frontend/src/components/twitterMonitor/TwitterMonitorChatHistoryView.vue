<script setup>
import { computed, ref, watch } from 'vue'
import KolMarkButton from '@/components/kolHistory/KolMarkButton.vue'
import MonitorRecordLink from '@/components/socialMedia/MonitorRecordLink.vue'
import { getTwitterPostLink } from '@/components/socialMedia/monitorRecordLinks'
import { useKolTarget } from '@/components/kolHistory/useKolHistory'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import AccountPagination from '@/components/account/AccountPagination.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import TwitterMonitorMedia from './TwitterMonitorMedia.vue'
import { useMonitorArchivePages } from '@/composables/socialMedia/useMonitorArchivePages'
import { useToast } from '@/composables/shared/useToast'
import { twitterRecordPageSize } from '@/composables/user/useSocialMonitorRecordPageSize'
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

const { page, totalPages, records, loading, failed, refresh, selectPage, reload, loadFreshPage } = useMonitorArchivePages({
  pageSize: twitterRecordPageSize.size,
  fetchPage: ({ page, pageSize }) => fetchTwitterMonitorChatRecords({ page, pageSize }),
  emit,
})
const avatarErrorKeys = ref(new Set())
const kolHighlight = useKolTarget('twitter', 'history', async (target) => {
  const result = await fetchTwitterMonitorChatRecords({ page: 1, pageSize: twitterRecordPageSize.size.value, locateId: target.record_id })
  if (!result.records.some(record => record.twitter_record_id === target.record_id)) return false
  await loadFreshPage(result.pagination.page)
  return records.value.some(record => record.twitter_record_id === target.record_id)
})
watch(page, () => { kolHighlight.value = '' })
const { addToast } = useToast()

const copyPostId = async (postId) => {
  try {
    await navigator.clipboard.writeText(postId)
    addToast({
      title: tGlobal('ui.app.text.utility_tools_toast_copied_title'),
      type: 'success',
      size: 'small',
      force: true,
    })
  } catch {
    addToast({
      title: tGlobal('ui.app.text.utility_tools_toast_copy_failed_title'),
      type: 'error',
      size: 'small',
    })
  }
}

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
  const timeText = normalizeText(record.received_at)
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

const resolveKolAuthorCard = (record) => {
  const userId = normalizeText(record.twitter_post_author_id)
  return userId ? cardLookup.value.byUserId.get(userId) : resolveAuthorCard(record)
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

const getUsernameValue = (record) =>
  normalizeUsername(record.twitter_post_author_username || resolveAuthorCard(record)?.twitter_username)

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

const getTriggerStatusText = (record) => {
  if (record.twitter_activity_post_filter_mismatch) {
    return tGlobal(`ui.app.text.twitter_monitor_activity_post_filter_${record.twitter_activity_post_filter_mismatch}`)
  }
  if (!record.twitter_triggered) return tGlobal('ui.app.text.twitter_monitor_history_not_triggered')
  if (isActivityRecord(record) && typeof record.twitter_activity_keyword_filter_enabled === 'boolean') {
    return tGlobal(record.twitter_activity_keyword_filter_enabled
      ? 'ui.app.text.twitter_monitor_history_triggered_filter_matched'
      : 'ui.app.text.twitter_monitor_history_triggered_filter_off')
  }
  return tGlobal('ui.app.text.twitter_monitor_history_triggered')
}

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

const getEventLabel = (record) => {
  if (!isActivityRecord(record)) return getContentTypeText(record)
  const type = getActivityEventType(record)
  if (type === 'post.create' && ['reply', 'quote', 'retweet'].includes(record.twitter_content_type)) {
    return [getActivityEventText(record), getContentTypeText(record)].join(' · ')
  }
  return getActivityEventText(record)
}

const getTextParts = (record) => {
  const chars = Array.from(record.twitter_post_text)
  const parts = []
  let cursor = 0
  for (const [start, end] of record.twitter_highlight_ranges ?? []) {
    if (start > cursor) parts.push({ text: chars.slice(cursor, start).join('') })
    parts.push({ text: chars.slice(start, end).join(''), hit: true })
    cursor = end
  }
  if (cursor < chars.length) parts.push({ text: chars.slice(cursor).join('') })
  return parts
}

const handleDeleteRecord = async (record) => {
  const recordId = String(record?.twitter_record_id || '').trim()
  if (!recordId) return
  if (!window.confirm(tGlobal('ui.app.text.twitter_monitor_history_delete_confirm'))) return
  await deleteTwitterMonitorChatRecord(recordId)
  await reload()
}

onMounted(refresh)

defineExpose({
  refresh: reload,
})
</script>

<template>
  <section class="trade-panel twitter-monitor-history monitor-archive-record-panel">
    <div v-if="loading && !records.length" class="twitter-monitor-history__empty">
      {{ $t('ui.app.text.loading') }}
    </div>
    <div v-else-if="!sortedRecords.length" class="twitter-monitor-history__empty">
      {{ $t(failed ? 'ui.app.text.social_monitor_archive_load_failed' : 'ui.app.text.twitter_monitor_history_empty') }}
    </div>
    <article
      v-for="record in sortedRecords"
      :key="record.twitter_record_id"
      class="twitter-monitor-history-item"
      :class="{ 'kol-jump-highlight': kolHighlight === record.twitter_record_id }"
    >
      <FloatingTooltip
        :disabled="typeof record.twitter_triggered !== 'boolean'"
        placement="right"
        tooltip-class="dense-floating-tooltip"
        trigger-class="status-marker"
        :tabindex="typeof record.twitter_triggered === 'boolean' ? 0 : undefined"
        :aria-label="typeof record.twitter_triggered === 'boolean'
          ? getTriggerStatusText(record) : undefined"
      >
        <span class="status-dot" :class="{ triggered: record.twitter_triggered }"></span>
        <template #content>
          <div class="tt-desc status-text">{{ getTriggerStatusText(record) }}</div>
          <div v-if="isActivityRecord(record)" class="status-charge">
            {{ $t(getActivityEventType(record) === 'post.delete'
              ? 'ui.app.text.twitter_monitor_history_activity_delete_free'
              : 'ui.app.text.twitter_monitor_history_activity_charge_note') }}
          </div>
        </template>
      </FloatingTooltip>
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

      <div class="body">
        <div class="headline">
          <div class="identity">
            <strong
              class="author"
              :class="{ hit: record.twitter_publisher_matched && getUsernameText(record) === getAuthorNameText(record) }"
              :title="getAuthorNameText(record)"
            >{{ getAuthorNameText(record) }}</strong>
            <span
              v-if="getUsernameText(record) && getUsernameText(record) !== getAuthorNameText(record)"
              class="handle"
              :class="{ hit: record.twitter_publisher_matched }"
              :title="getUsernameText(record)"
            >
              {{ getUsernameText(record) }}
            </span>
            <span
              class="event"
              :class="{ deleted: getActivityEventType(record) === 'post.delete' }"
              :title="getEventLabel(record)"
            >
              {{ getEventLabel(record) }}
            </span>
            <div class="twitter-record-actions">
              <KolMarkButton platform="twitter" tab="history" :card-id="resolveKolAuthorCard(record)?.twitter_card_id"
                :record-id="record.twitter_record_id" :time="record.twitter_post_created_at || record.received_at"
                :body="record.twitter_post_text" />
              <MonitorRecordLink v-if="isTweetLikeRecord(record)" platform="twitter"
                :href="getTwitterPostLink(record.twitter_post_id, record.twitter_post_url)" />
            </div>
          </div>
          <time :datetime="record.received_at">{{ formatRecordTime(record) }}</time>
        </div>
        <div class="input-wrapper read-only-wrapper post-content">
          <p v-if="record.twitter_post_text" dir="auto" :class="{ 'deleted-post-text': getActivityEventType(record) === 'post.delete' }">
            <span v-for="(part, index) in getTextParts(record)" :key="index" :class="{ hit: part.hit }">{{ part.text }}</span>
          </p>
          <p v-if="record.twitter_broadcast_id">
            {{ $t('ui.app.text.twitter_monitor_history_broadcast_id', { id: record.twitter_broadcast_id }) }}
          </p>
          <p v-if="record.twitter_profile_cleared">
            {{ $t('ui.app.text.twitter_monitor_history_empty_value') }}
          </p>
          <p v-if="record.twitter_image_unavailable">
            {{ $t('ui.app.text.twitter_monitor_media_unavailable') }}
          </p>
          <div v-if="record.twitter_media_items.length" class="media-list">
            <TwitterMonitorMedia
              v-for="(item, index) in record.twitter_media_items"
              :key="item.twitter_media_file_name"
              :record-id="record.twitter_record_id"
              :index="index"
              :item="item"
              :avatar="getActivityEventType(record) === 'profile.update.profile_picture'"
            />
          </div>
        </div>
        <div class="foot">
          <span class="engine" :class="{ activity: isActivityRecord(record) }">
            <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path v-if="isActivityRecord(record)" d="M23,12a1,1,0,0,1-1,1H17a1,1,0,0,1-.832-.445l-.866-1.3-2.354,7.06A1,1,0,0,1,12,19h-.038a1,1,0,0,1-.932-.757L8.862,9.574l-.914,2.742A1,1,0,0,1,7,13H2a1,1,0,0,1,0-2H6.279L8.052,5.684a1,1,0,0,1,1.918.074l2.168,8.668,1.914-5.742a1,1,0,0,1,1.78-.239L17.535,11H22A1,1,0,0,1,23,12Z"/>
              <g v-else>
                <path v-for="dy in [-6, 0, 6]" :key="dy" :transform="'translate(0 ' + dy + ')'" d="M16.5,14a4.06,4.06,0,0,1-2.92-1.25,2,2,0,0,0-3.17,0,4,4,0,0,1-5.83,0A2.1,2.1,0,0,0,3,12a1,1,0,0,1,0-2,4,4,0,0,1,2.91,1.25,2,2,0,0,0,3.17,0,4,4,0,0,1,5.83,0,2,2,0,0,0,3.17,0A4.06,4.06,0,0,1,21,10a1,1,0,0,1,0,2,2.12,2.12,0,0,0-1.59.75A4,4,0,0,1,16.5,14Z"/>
              </g>
            </svg>
            {{ getPushEngineText(record) }}
          </span>
          <button
            type="button"
            class="task monitor-history-task-link"
            :class="{ 'copy-press-feedback': record.twitter_task_exists }"
            :disabled="!record.twitter_task_exists"
            :title="record.twitter_rule_preview"
            @click="emit('locate-task', record.twitter_monitor_task_id)"
          >
            {{ record.twitter_task_display_label }}
          </button>
          <div class="actions">
            <button
              v-if="isTweetLikeRecord(record) && record.twitter_post_id"
              type="button"
              class="post-id copy-press-feedback"
              title="post_id"
              @click="copyPostId(record.twitter_post_id)"
            >
              {{ record.twitter_post_id }}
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
      </div>
    </article>
  </section>
  <AccountPagination
    class="monitor-archive-pagination"
    :model-value="page"
    :total-pages="totalPages"
    @update:model-value="selectPage"
  />
</template>

<style scoped>
.twitter-monitor-history {
  --muted: color-mix(in srgb, var(--text-secondary) 80%, var(--text-primary));
  --avatar: 42px;
  --record-spacing: clamp(10.5px, 2.25vw, 27px);
  container-type: inline-size;
  order: 2;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--record-spacing);
  padding: var(--record-spacing);
  color: var(--text-primary);
}

.twitter-monitor-history__empty {
  color: var(--muted);
  text-align: center;
  font-size: 13px;
}

.twitter-monitor-history-item {
  position: relative;
  display: grid;
  grid-template-columns: var(--avatar) minmax(0, 1fr);
  gap: 14px;
  align-items: start;
}

.twitter-monitor-history-item :deep(.status-marker) {
  position: absolute;
  top: calc(var(--avatar) / 2);
  left: calc(-1 * var(--record-spacing));
  display: flex;
  align-items: center;
  width: min(16px, var(--record-spacing));
  height: 24px;
  transform: translateY(-50%);
}

.twitter-monitor-history-item :deep(.status-marker[tabindex]) {
  cursor: help;
}

.status-dot {
  width: 5px;
  height: 10px;
  border-radius: 0 5px 5px 0;
  background: var(--text-secondary);
}

.status-dot.triggered {
  background: var(--accent-gold);
}

.tt-desc.status-text {
  color: var(--text-primary);
}

.status-charge {
  margin-top: 4px;
  color: color-mix(in srgb, var(--tooltip-text-secondary) 86%, var(--tooltip-bg));
  font-size: 11px;
  line-height: 1.45;
}

.twitter-monitor-history-item__avatar {
  width: var(--avatar);
  height: var(--avatar);
  padding: 0;
  border: none;
  border-radius: 50%;
  overflow: hidden;
  background: var(--bg-input);
}

.twitter-monitor-history-item__avatar--button {
  cursor: pointer;
}

.twitter-monitor-history-item__avatar--button:hover {
  outline: 2px solid var(--muted);
  outline-offset: 2px;
}

.twitter-monitor-history-item__avatar img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.body {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 7px;
}

.headline, .identity, .foot, .actions, .engine {
  display: flex;
  align-items: center;
}

.headline, .foot {
  font-size: 12px;
  color: var(--muted);
}

.headline {
  min-height: var(--avatar);
  flex-direction: column;
  align-items: stretch;
  justify-content: space-between;
  gap: 3px;
}

.identity {
  --twitter-author-font-size: 15px;
  align-items: baseline;
  gap: 9px;
  line-height: 1.15;
}

.twitter-record-actions {
  --monitor-record-action-width: 24px;
  --monitor-record-action-height: 1.15em;
  --monitor-record-icon-size: 1em;
  display: flex;
  align-items: center;
  gap: 4.5px;
  flex: none;
  align-self: center;
  margin-inline-start: auto;
  font-size: var(--twitter-author-font-size);
}

.twitter-record-actions:empty { display: none; }

.media-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.post-id {
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
  text-align: right;
  color: color-mix(in srgb, var(--text-secondary) 68%, var(--text-tertiary));
}

.post-id:hover {
  color: var(--muted);
}

.foot {
  flex-wrap: wrap;
  gap: 4px 9px;
  line-height: 1.55;
}

.author, .handle, .event, .task {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.author {
  font-size: var(--twitter-author-font-size);
  font-weight: 700;
  color: var(--text-primary);
}

.handle {
  font-size: 13px;
}

.event {
  color: color-mix(in srgb, var(--text-primary) 76%, var(--text-secondary));
  font-weight: 550;
}

.event::before {
  display: inline-block;
  content: '';
  width: 3px;
  height: 3px;
  margin: 0 9px 3px 0;
  border-radius: 50%;
  background: var(--text-secondary);
}

.deleted { color: var(--accent-red); }

time {
  font-size: 11px;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}

.body p {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 15px;
  line-height: 1.65;
}

.post-content.input-wrapper {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  height: auto;
  padding: 8px 13px;
  background-color: var(--bg-segment);
}

.post-content.input-wrapper:hover,
.post-content.input-wrapper:focus-within {
  border-color: var(--border-color);
}

.post-content .deleted-post-text,
.post-content .deleted-post-text .hit {
  color: var(--accent-red);
  text-decoration: line-through;
}

.hit {
  color: var(--accent-gold);
  font-weight: 750;
}

.engine {
  gap: 5px;
  padding: 2px 8px 2px 6px;
  border-radius: 6px;
  color: color-mix(in srgb, #369cff 72%, var(--text-primary));
  background: color-mix(in srgb, currentColor 10%, transparent);
  font-size: 11px;
  font-weight: 600;
}

.engine.activity {
  color: color-mix(in srgb, #18b69e 68%, var(--text-primary));
}

.engine svg { width: 16px; height: 16px; }

.task, .post-id, .twitter-monitor-history-item__icon-btn {
  background: none;
  border: 0;
  padding: 0;
  font: inherit;
  cursor: pointer;
}

.task { color: inherit; font-weight: 600; }
.actions { min-width: 0; margin-left: auto; }

.post-id + .twitter-monitor-history-item__icon-btn--danger {
  margin-inline-start: 1.5px;
}

.twitter-monitor-history-item__icon-btn {
  display: grid;
  flex-shrink: 0;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  color: var(--text-secondary);
}

.twitter-monitor-history-item__icon-btn svg {
  width: 16px;
  height: 16px;
  stroke: currentColor;
  stroke-width: 1.7;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.twitter-monitor-history-item__icon-btn:hover {
  background: transparent;
  transform: none;
  color: var(--text-primary);
}

.twitter-monitor-history-item__icon-btn--danger:hover { color: var(--accent-red); }

@container (max-width: 540px) {
  .twitter-monitor-history-item { --avatar: 34px; gap: 10px; }
  .identity { gap: 6px; }
  .body p { font-size: 14px; }
  .foot { column-gap: 6px; }
  .task { max-width: calc(100% - 68px); }
}
</style>
