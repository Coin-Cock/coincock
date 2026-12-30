<script setup>
import TwitterRemoteStopNotice from './TwitterRemoteStopNotice.vue'
import { orderEntryTitle as vOrderEntryTitle } from '@/directives/orderEntryTitle'
import SocialMonitorNotificationFields from '@/components/socialMedia/SocialMonitorNotificationFields.vue'
import { readSocialMonitorNotification, requestSocialMonitorNotificationPermission } from '@/components/socialMedia/socialMonitorNotificationSettings'
import { computed, nextTick, onBeforeUnmount, onDeactivated, reactive, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import { useMonitorTaskJump } from '@/composables/socialMedia/useMonitorTaskJump'
import { tGlobal } from '@/i18n'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import TwitterActivityDeletedPostIdField from './TwitterActivityDeletedPostIdField.vue'
import TwitterPublisherSelect from './TwitterPublisherSelect.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import ConditionMultiSelect from '@/components/shared/ConditionMultiSelect.vue'
import MonitorKeywordRulePreview from '@/components/socialMedia/MonitorKeywordRulePreview.vue'
import { keywordTextIsValid } from '@/components/socialMedia/socialMonitorKeywordRules.js'
import TelegramMonitorTaskSettingsModal from '@/components/telegramMonitor/TelegramMonitorTaskSettingsModal.vue'
import TwitterMonitorTaskCard from '@/components/twitterMonitor/TwitterMonitorTaskCard.vue'
import TwitterMonitorTaskGroup from './TwitterMonitorTaskGroup.vue'
import TwitterMonitorTaskSettingsModal from '@/components/twitterMonitor/TwitterMonitorTaskSettingsModal.vue'
import TwitterActivityPostFilterFields from '@/components/twitterMonitor/TwitterActivityPostFilterFields.vue'
import TwitterActivityFilterWarning from '@/components/twitterMonitor/TwitterActivityFilterWarning.vue'
import TwitterMonitorBudgetNotice from '@/components/twitterMonitor/TwitterMonitorBudgetNotice.vue'
import { getTwitterMonitorTooltipTokenSegmentClass, getTwitterMonitorTooltipTokenSegments } from './twitterMonitorTooltipTokens'
import {
  getTwitterContentModeLabel as getContentModeLabel,
  twitterContentModeOptions as contentModeOptions,
  toggleTwitterFilteredMode,
} from './twitterContentModes'
import {
  canFilterTwitterActivityIdentity,
  isTwitterActivityPostIdentityValid,
  normalizeTwitterActivityPostFilter,
  TWITTER_ACTIVITY_POST_CREATE,
} from '@/components/twitterMonitor/twitterActivityPostFilter'
import twitterPublisherUsernameExampleImage from '@/assets/images/twitter-monitor/twitter-publisher-username-example.png'
import twitterHashtagKeywordExampleImage from '@/assets/images/twitter-monitor/twitter-hashtag-keyword-example.png'
import twitterCashtagKeywordExampleImage from '@/assets/images/twitter-monitor/twitter-cashtag-keyword-example.png'
import {
  buildTelegramMonitorKeywordInputSegments,
  buildTelegramMonitorMixedKeywordChipRows,
  buildTelegramMonitorKeywordText,
  displayTelegramMonitorKeywordExpression,
  flattenTelegramMonitorKeywordRows,
  mergeTelegramMonitorKeywordRows,
  parseTelegramMonitorKeywordExpressionTerms,
  parseTelegramMonitorKeywordText,
  removeTelegramMonitorKeywordField,
} from '@/components/telegramMonitor/telegramMonitorKeywordText'
import {
  createTwitterMonitorTask,
  createTwitterMonitorTaskGroup,
  deleteTwitterMonitorTask,
  deleteTwitterMonitorTaskGroup,
  fetchTwitterMonitorGlobalKeywords,
  fetchTwitterMonitorTaskFormLayout,
  fetchTwitterMonitorTasks,
  normalizeTwitterMonitorGlobalKeywords,
  saveTwitterMonitorGlobalKeywords,
  saveTwitterMonitorTaskGroupLayout,
  updateTwitterMonitorTaskFormLayout,
  updateTwitterMonitorTask,
  updateTwitterMonitorTaskGroup,
} from '@/components/twitterMonitor/twitterMonitorTaskService'
import { useTwitterMonitorTaskDrag } from './useTwitterMonitorTaskDrag'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'

const props = defineProps({
  selectedAccountId: { type: String, default: '' },
  accounts: { type: Array, default: () => [] },
  cards: { type: Array, default: () => [] },
  avatarUrls: { type: Object, default: () => ({}) },
  groupsTeleportTarget: { type: String, default: '' },
})

const emit = defineEmits(['tasks-change'])

const taskGroups = ref([])
const remoteStopPending = ref(false)
const tasks = ref([])
const defaultGroupId = ref('')
const loading = ref(false)
const saving = ref(false)
const togglingTaskIds = ref(new Set())
const editingGroupId = ref('')
const editingGroupTitle = ref('')
const editingTaskId = ref('')
const editingTaskAlias = ref('')
const settingsTaskId = ref('')
const settingsMediaDownload = ref(false)
const activityPostFilter = ref(normalizeTwitterActivityPostFilter())
const filteredContentModeSelect = ref(null)
const settingsBudgetDraft = ref('')
const settingsSaving = ref(false)
const settingsActivityKeywordEnabled = ref(false)
const settingsDeletedPostId = ref('')
const activityDeletedPostId = ref('')
const validDeletedPostId = (value) => !value || /^[1-9][0-9]{0,18}$/.test(value)
const settingsActivityKeywordTexts = reactive({
  blacklist: '',
  whitelist: '',
})
const settingsActivityUseGlobalKeywords = ref(true)
const settingsActivityBlacklistKeywordTextareaRef = ref(null)
const settingsActivityWhitelistKeywordTextareaRef = ref(null)
const settingsActivityBlacklistKeywordHighlightRef = ref(null)
const settingsActivityWhitelistKeywordHighlightRef = ref(null)
const setSettingsActivityBlacklistKeywordTextareaRef = (element) => {
  settingsActivityBlacklistKeywordTextareaRef.value = element
}
const setSettingsActivityWhitelistKeywordTextareaRef = (element) => {
  settingsActivityWhitelistKeywordTextareaRef.value = element
}
const setSettingsActivityBlacklistKeywordHighlightRef = (element) => {
  settingsActivityBlacklistKeywordHighlightRef.value = element
}
const setSettingsActivityWhitelistKeywordHighlightRef = (element) => {
  settingsActivityWhitelistKeywordHighlightRef.value = element
}
const languageDropdownOpen = ref(false)
const languageSelectRef = ref(null)
const contentFeatureDropdownOpen = ref(false)
const contentFeatureSelectRef = ref(null)
const excludedContentFeatureDropdownOpen = ref(false)
const excludedContentFeatureSelectRef = ref(null)
const operatorTextareaRefs = new Map()
const operatorHighlightRefs = new Map()
const taskAliasInputRefs = new Map()
let optimisticTwitterMonitorTaskSeq = 0
let taskPollingActive = false
let taskPollingRequestActive = false
let taskPollingTimer = null
const taskConfigTooltip = ref({
  visible: false,
  text: '',
  left: 0,
  top: 0,
})

const PUSH_ENGINE_FILTERED_STREAM = 'filtered_stream'
const PUSH_ENGINE_X_ACTIVITY_API = 'x_activity_api'
const TWITTER_MONITOR_ACTIVITY_POST_DELETE = 'post.delete'
const TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT = 'amount'
const TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT = 'count'
const TWITTER_MONITOR_PUSH_ENGINE_STORAGE_KEY = 'twitter_monitor_push_engine'
const TWITTER_MONITOR_FILTERED_MORE_STORAGE_KEY = 'twitter_monitor_filtered_more_expanded'
const TWITTER_MONITOR_TASK_MEDIA_DOWNLOAD_DEFAULT_STORAGE_KEY = 'twitter_monitor_task_media_download_default'
const TWITTER_MONITOR_TASK_BUDGET_DRAFT_STORAGE_KEY_PREFIX = 'twitter_monitor_task_budget_draft'
const TWITTER_MONITOR_TASK_LIMIT_MODE_STORAGE_KEY_PREFIX = 'twitter_monitor_task_limit_mode'
const TWITTER_MONITOR_TASK_CARD_COLLAPSE_STORAGE_KEY = 'trade_twitter_monitor_task_card_collapsed'
const TWITTER_MONITOR_FILTERED_PUBLISHER_STORAGE_KEY = 'twitter_monitor_filtered_publisher_draft'
const TWITTER_MONITOR_ACTIVITY_CARD_STORAGE_KEY = 'twitter_monitor_activity_card_default'
const TWITTER_MONITOR_ACTIVITY_KEYWORD_FILTER_ENABLED_STORAGE_KEY = 'twitter_monitor_activity_keyword_filter_enabled'
const TWITTER_MONITOR_ACTIVITY_EVENT_TYPE_DEFAULT_STORAGE_KEY = 'twitter_monitor_activity_event_type_default'
const TWITTER_MONITOR_ACTIVITY_KEYWORD_BLACKLIST_DRAFT_STORAGE_KEY = 'twitter_monitor_activity_keyword_blacklist_field_draft'
const TWITTER_MONITOR_ACTIVITY_KEYWORD_WHITELIST_DRAFT_STORAGE_KEY = 'twitter_monitor_activity_keyword_whitelist_field_draft'
const TWITTER_MONITOR_CUSTOM_TOOLTIP_HIDE_DELAY_MS = 180
const CONTENT_MODE_TOOLTIP_NOTE_PREFIX_KEY = 'ui.app.text.twitter_monitor_content_mode_tooltip_note_prefix'
const TWITTER_MONITOR_OPERATOR_TEXTAREA_VISIBLE_ROWS = 5
const TWITTER_MONITOR_ACTIVITY_KEYWORD_TEXTAREA_VISIBLE_ROWS = 5
const TWITTER_MONITOR_TASK_FORM_LAYOUT_SAVE_TIMEOUT_MS = 5000
const TWITTER_MONITOR_ACTIVITY_EVENT_TYPE_IDS = Object.freeze([
  'post.create',
  TWITTER_MONITOR_ACTIVITY_POST_DELETE,
  'profile.update.bio',
  'profile.update.profile_picture',
  'profile.update.banner_picture',
  'profile.update.screenname',
  'profile.update.handle',
  'profile.update.geo',
  'profile.update.url',
  'profile.update.verified_badge',
  'profile.update.affiliate_badge',
  'spaces.start',
  'spaces.end',
])
const activityKeywordTargetKeys = new Map([
  ['post.create', 'ui.app.text.twitter_monitor_activity_keyword_filter_target_tweet'],
  ['post.delete', 'ui.app.text.twitter_monitor_activity_keyword_filter_target_deleted_post'],
  ['profile.update.bio', 'ui.app.text.twitter_monitor_activity_keyword_filter_target_bio'],
  ['profile.update.screenname', 'ui.app.text.twitter_monitor_activity_keyword_filter_target_display_name'],
  ['profile.update.handle', 'ui.app.text.twitter_monitor_activity_keyword_filter_target_handle'],
  ['profile.update.geo', 'ui.app.text.twitter_monitor_activity_keyword_filter_target_location'],
  ['profile.update.url', 'ui.app.text.twitter_monitor_activity_keyword_filter_target_url'],
  ['profile.update.verified_badge', 'ui.app.text.twitter_monitor_activity_keyword_filter_target_verified_badge'],
  ['profile.update.affiliate_badge', 'ui.app.text.twitter_monitor_activity_keyword_filter_target_affiliate_badge'],
])
const TWITTER_MONITOR_ACTIVITY_PROFILE_IMAGE_EVENTS = new Set([
  'profile.update.profile_picture',
  'profile.update.banner_picture',
])
const isActivityMediaDownloadAllowed = (eventType) =>
  eventType === 'post.create' || TWITTER_MONITOR_ACTIVITY_PROFILE_IMAGE_EVENTS.has(eventType)
const TWITTER_MONITOR_DEFAULT_PINNED_RULE_FIELD_IDS = Object.freeze(['keywords', 'excludes'])
const TWITTER_MONITOR_OPERATOR_TEXTAREA_MODELS = Object.freeze([
  'mentions',
  'keywords',
  'excludes',
  'hashtags',
  'cashtags',
  'recipients',
  'retweetsOf',
  'urls',
  'conversationIds',
  'replyToTweetIds',
  'retweetTweetIds',
])
const TWITTER_MONITOR_CONTROLLED_RULE_FIELD_ORDER = Object.freeze([
  'keywords',
  'excludes',
  'hashtags',
  'cashtags',
  'mentions',
  'recipients',
  'retweetsOf',
  'retweetTweetIds',
  'replyToTweetIds',
  'conversationIds',
  'urls',
  'languages',
  'contentFeatures',
  'excludedContentFeatures',
])
const TWITTER_MONITOR_OPERATOR_FIELD_TYPE = 'operator'
const TWITTER_MONITOR_LANGUAGE_FIELD_TYPE = 'language'
const TWITTER_MONITOR_CONTENT_FEATURE_FIELD_TYPE = 'contentFeatures'
const TWITTER_MONITOR_EXCLUDED_CONTENT_FEATURE_FIELD_TYPE = 'excludedContentFeatures'
const TWITTER_MONITOR_CONTENT_MODE_NO_INTERSECTION_RULE_FIELDS = Object.freeze([
  { fieldId: 'recipients', requiredModeIds: ['reply'] },
  { fieldId: 'replyToTweetIds', requiredModeIds: ['reply'] },
  { fieldId: 'retweetsOf', requiredModeIds: ['retweet'] },
  { fieldId: 'retweetTweetIds', requiredModeIds: ['retweet'] },
])
const TWITTER_MONITOR_OPERATOR_FORBIDDEN_INPUT_CHARS = Object.freeze({
  recipients: '@',
  mentions: '@',
  hashtags: '#',
  cashtags: '$',
})
const TWITTER_MONITOR_RULE_USERNAME_PATTERN = /^[A-Za-z0-9_]{1,15}$/
const TWITTER_MONITOR_RULE_LANGUAGE_PATTERN = /^[a-z]{2,3}(?:-[a-z]{2})?$/i
const TWITTER_MONITOR_RULE_POST_ID_PATTERN = /^\d{1,25}$/
const TWITTER_MONITOR_RULE_HASHTAG_PATTERN = /^[\p{L}\p{N}_]+$/u
const TWITTER_MONITOR_RULE_CASHTAG_PATTERN = /^[A-Za-z][A-Za-z0-9_]{0,31}$/
const TWITTER_MONITOR_FILTERED_RULE_MAX_LENGTH = 1024
const TWITTER_MONITOR_EXCLUDED_CONTENT_FEATURE_FIELD_REQUIREMENTS = Object.freeze({
  hashtags: ['hashtags'],
  cashtags: ['cashtags'],
  mentions: ['mentions'],
  links: ['urls'],
})
let taskConfigTooltipHideTimer = null
let taskConfigTooltipTargetHovered = false
let taskConfigTooltipHovered = false

const readTwitterMonitorBooleanStorage = (key, fallback) => {
  if (typeof localStorage === 'undefined') return fallback
  try {
    const value = String(localStorage.getItem(key) || '').trim()
    if (value === 'true') return true
    if (value === 'false') return false
    return fallback
  } catch {
    return fallback
  }
}

const writeTwitterMonitorBooleanStorage = (key, value) => {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(key, value ? 'true' : 'false')
  } catch {
    // ignore localStorage persistence failures
  }
}

const readTwitterMonitorStringStorage = (key) => {
  if (typeof localStorage === 'undefined') return ''
  try {
    return String(localStorage.getItem(key) || '')
  } catch {
    return ''
  }
}

const writeTwitterMonitorStringStorage = (key, value) => {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(key, String(value ?? ''))
  } catch {
    // ignore localStorage persistence failures
  }
}

const normalizeTwitterMonitorPublisherDraft = (value) => {
  const text = String(value ?? '').trim()
  const withoutPrefix = text.startsWith('@') ? text.slice(1) : text
  return withoutPrefix.replace(/[^A-Za-z0-9_]/g, '').slice(0, 15)
}

const readDefaultFilteredPublisher = () =>
  normalizeTwitterMonitorPublisherDraft(readTwitterMonitorStringStorage(TWITTER_MONITOR_FILTERED_PUBLISHER_STORAGE_KEY))

const writeDefaultFilteredPublisher = (value) => {
  writeTwitterMonitorStringStorage(
    TWITTER_MONITOR_FILTERED_PUBLISHER_STORAGE_KEY,
    normalizeTwitterMonitorPublisherDraft(value),
  )
}

const readDefaultActivityCardId = () =>
  readTwitterMonitorStringStorage(TWITTER_MONITOR_ACTIVITY_CARD_STORAGE_KEY).trim()

const writeDefaultActivityCardId = (cardId) => {
  const normalizedCardId = String(cardId || '').trim()
  if (!normalizedCardId) return
  writeTwitterMonitorStringStorage(TWITTER_MONITOR_ACTIVITY_CARD_STORAGE_KEY, normalizedCardId)
}

const readTwitterMonitorTaskCardCollapseMap = () => {
  if (typeof localStorage === 'undefined') return {}
  try {
    const parsed = JSON.parse(localStorage.getItem(TWITTER_MONITOR_TASK_CARD_COLLAPSE_STORAGE_KEY) || '{}')
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {}
  } catch {
    return {}
  }
}

const collapsedTwitterTaskIds = ref(new Set(Object.keys(readTwitterMonitorTaskCardCollapseMap())))

const writeTwitterMonitorTaskCardCollapsed = (taskId, collapsed) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId || typeof localStorage === 'undefined') return
  try {
    const nextMap = readTwitterMonitorTaskCardCollapseMap()
    if (collapsed) nextMap[normalizedTaskId] = true
    else delete nextMap[normalizedTaskId]
    localStorage.setItem(TWITTER_MONITOR_TASK_CARD_COLLAPSE_STORAGE_KEY, JSON.stringify(nextMap))
  } catch {
    // ignore localStorage persistence failures
  }
}

function clearTaskConfigTooltipHideTimer() {
  if (!taskConfigTooltipHideTimer) return
  clearTimeout(taskConfigTooltipHideTimer)
  taskConfigTooltipHideTimer = null
}

function closeTaskConfigTooltip() {
  clearTaskConfigTooltipHideTimer()
  taskConfigTooltip.value = {
    ...taskConfigTooltip.value,
    visible: false,
    text: '',
  }
}

function hideTaskConfigTooltip() {
  taskConfigTooltipTargetHovered = false
  clearTaskConfigTooltipHideTimer()
  taskConfigTooltipHideTimer = setTimeout(() => {
    taskConfigTooltipHideTimer = null
    if (taskConfigTooltipTargetHovered || taskConfigTooltipHovered) return
    closeTaskConfigTooltip()
  }, TWITTER_MONITOR_CUSTOM_TOOLTIP_HIDE_DELAY_MS)
}

function showTaskConfigTooltip(event) {
  const target = event?.target
  const tooltipEl =
    target instanceof Element ? target.closest('[data-position-stats-tooltip]') : null
  const text = tooltipEl?.getAttribute('data-position-stats-tooltip') || ''
  if (typeof window === 'undefined') return
  if (!tooltipEl || !text.trim()) {
    taskConfigTooltipTargetHovered = false
    hideTaskConfigTooltip()
    return
  }
  taskConfigTooltipTargetHovered = true
  clearTaskConfigTooltipHideTimer()
  const rect = tooltipEl.getBoundingClientRect()
  const padding = 10
  const tooltipWidth = Math.min(320, Math.max(168, text.length * 6.5))
  const left = Math.min(
    Math.max(rect.left + rect.width / 2 - tooltipWidth / 2, padding),
    Math.max(padding, window.innerWidth - tooltipWidth - padding),
  )
  taskConfigTooltip.value = {
    visible: true,
    text,
    left,
    top: Math.max(padding, rect.top - 8),
  }
}

function moveTaskConfigTooltip(event) {
  if (!taskConfigTooltip.value.visible) return
  showTaskConfigTooltip(event)
}

function handleTaskConfigTooltipEnter() {
  taskConfigTooltipHovered = true
  clearTaskConfigTooltipHideTimer()
}

function handleTaskConfigTooltipLeave() {
  taskConfigTooltipHovered = false
  hideTaskConfigTooltip()
}

const normalizeTwitterMonitorBudgetDraft = (value) => {
  const text = String(value ?? '').replace(/[^0-9.]/g, '')
  const [integerPart, ...decimalParts] = text.split('.')
  const hasDecimalPoint = decimalParts.length > 0
  const hasIntegerDigits = integerPart.length > 0
  const integerText = hasIntegerDigits
    ? String(Number.parseInt(integerPart, 10) || 0)
    : hasDecimalPoint
      ? '0'
      : ''
  const decimalText = decimalParts.join('').slice(0, 3)
  if (!integerText && !decimalText) return ''
  return hasDecimalPoint ? `${integerText || '0'}.${decimalText}` : integerText
}

const normalizeTwitterMonitorCountDraft = (value) =>
  String(value ?? '')
    .replace(/\D/g, '')
    .replace(/^0+(?=\d)/, '')

const normalizeTwitterMonitorTaskLimitMode = (value) =>
  String(value || '').trim() === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
    ? TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
    : TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT

const normalizeTwitterMonitorTaskLimitDraft = (value, limitMode) =>
  normalizeTwitterMonitorTaskLimitMode(limitMode) === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
    ? normalizeTwitterMonitorCountDraft(value)
    : normalizeTwitterMonitorBudgetDraft(value)


const readDefaultMediaDownload = () =>
  readTwitterMonitorBooleanStorage(TWITTER_MONITOR_TASK_MEDIA_DOWNLOAD_DEFAULT_STORAGE_KEY, false)

const readDefaultActivityKeywordFilterEnabled = () =>
  readTwitterMonitorBooleanStorage(TWITTER_MONITOR_ACTIVITY_KEYWORD_FILTER_ENABLED_STORAGE_KEY, false)

const readDefaultActivityEventType = () => {
  const eventType = readTwitterMonitorStringStorage(TWITTER_MONITOR_ACTIVITY_EVENT_TYPE_DEFAULT_STORAGE_KEY).trim()
  return TWITTER_MONITOR_ACTIVITY_EVENT_TYPE_IDS.includes(eventType) ? eventType : ''
}

const confirmedPinnedRuleFieldIds = ref([...TWITTER_MONITOR_DEFAULT_PINNED_RULE_FIELD_IDS])
const pinnedRuleFieldIds = ref([...TWITTER_MONITOR_DEFAULT_PINNED_RULE_FIELD_IDS])
const taskFormLayoutSaveSeq = ref(0)
let taskFormLayoutSaveTimer = null

const readTwitterMonitorPushEngineDefault = () => {
  const saved = typeof localStorage !== 'undefined'
    ? String(localStorage.getItem(TWITTER_MONITOR_PUSH_ENGINE_STORAGE_KEY) || '').trim()
    : ''
  return [PUSH_ENGINE_FILTERED_STREAM, PUSH_ENGINE_X_ACTIVITY_API].includes(saved)
    ? saved
    : PUSH_ENGINE_FILTERED_STREAM
}

const normalizeTwitterMonitorBudgetPushEngine = (pushEngine) =>
  [PUSH_ENGINE_FILTERED_STREAM, PUSH_ENGINE_X_ACTIVITY_API].includes(String(pushEngine || '').trim())
    ? String(pushEngine || '').trim()
    : PUSH_ENGINE_FILTERED_STREAM

const getTwitterMonitorTaskLimitModeStorageKey = (pushEngine) =>
  `${TWITTER_MONITOR_TASK_LIMIT_MODE_STORAGE_KEY_PREFIX}_${normalizeTwitterMonitorBudgetPushEngine(pushEngine)}`

const readTwitterMonitorTaskLimitMode = (pushEngine) => {
  if (typeof localStorage === 'undefined') return TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT
  try {
    return normalizeTwitterMonitorTaskLimitMode(
      localStorage.getItem(getTwitterMonitorTaskLimitModeStorageKey(pushEngine)) || '',
    )
  } catch {
    return TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT
  }
}

const writeTwitterMonitorTaskLimitMode = (pushEngine, limitMode) => {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(
      getTwitterMonitorTaskLimitModeStorageKey(pushEngine),
      normalizeTwitterMonitorTaskLimitMode(limitMode),
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const getTwitterMonitorTaskBudgetDraftStorageKey = (pushEngine, limitMode) =>
  `${TWITTER_MONITOR_TASK_BUDGET_DRAFT_STORAGE_KEY_PREFIX}_${normalizeTwitterMonitorBudgetPushEngine(pushEngine)}_${normalizeTwitterMonitorTaskLimitMode(limitMode)}`

const readTwitterMonitorTaskBudgetDraft = (pushEngine, limitMode) => {
  if (typeof localStorage === 'undefined') return ''
  const normalizedLimitMode = normalizeTwitterMonitorTaskLimitMode(limitMode)
  try {
    return normalizeTwitterMonitorTaskLimitDraft(
      localStorage.getItem(getTwitterMonitorTaskBudgetDraftStorageKey(pushEngine, normalizedLimitMode)) || '',
      normalizedLimitMode,
    )
  } catch {
    return ''
  }
}

const writeTwitterMonitorTaskBudgetDraft = (pushEngine, limitMode, value) => {
  if (typeof localStorage === 'undefined') return
  const normalizedLimitMode = normalizeTwitterMonitorTaskLimitMode(limitMode)
  try {
    localStorage.setItem(
      getTwitterMonitorTaskBudgetDraftStorageKey(pushEngine, normalizedLimitMode),
      normalizeTwitterMonitorTaskLimitDraft(value, normalizedLimitMode),
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const readTwitterMonitorFilteredMoreExpanded = () =>
  typeof localStorage !== 'undefined'
  && localStorage.getItem(TWITTER_MONITOR_FILTERED_MORE_STORAGE_KEY) === 'true'

const filteredMoreExpanded = ref(readTwitterMonitorFilteredMoreExpanded())

const toggleFilteredMore = () => {
  filteredMoreExpanded.value = !filteredMoreExpanded.value
  if (typeof localStorage !== 'undefined') {
    localStorage.setItem(TWITTER_MONITOR_FILTERED_MORE_STORAGE_KEY, String(filteredMoreExpanded.value))
  }
  syncTwitterMonitorOperatorTextareaHeight()
}

const initialTwitterMonitorPushEngine = readTwitterMonitorPushEngineDefault()
const initialTwitterMonitorTaskLimitMode = readTwitterMonitorTaskLimitMode(initialTwitterMonitorPushEngine)
const initialTwitterMonitorActivityEventType = readDefaultActivityEventType()

const form = reactive({
  pushEngine: initialTwitterMonitorPushEngine,
  contentModeMatchMode: 'all',
  contentModes: [],
  publisher: readDefaultFilteredPublisher(),
  recipients: '',
  retweetsOf: '',
  urls: '',
  mentions: '',
  keywords: '',
  hashtags: '',
  cashtags: '',
  languageMatchMode: 'all',
  languages: [],
  conversationIds: '',
  replyToTweetIds: '',
  retweetTweetIds: '',
  excludes: '',
  contentFeatures: [],
  excludedContentFeatures: [],
  activityEventSelectionMode: 'selected',
  activityEventTypes: initialTwitterMonitorActivityEventType ? [initialTwitterMonitorActivityEventType] : [],
  activityCardId: readDefaultActivityCardId(),
  activityKeywordEnabled: readDefaultActivityKeywordFilterEnabled(),
  notification: readSocialMonitorNotification('twitter'),
  mediaDownload: readDefaultMediaDownload(),
  activityImageDownload: true,
  activityPostMediaDownload: false,
  taskLimitMode: initialTwitterMonitorTaskLimitMode,
  taskBudget: readTwitterMonitorTaskBudgetDraft(
    initialTwitterMonitorPushEngine,
    initialTwitterMonitorTaskLimitMode,
  ),
})

const activityBlacklistKeywordRows = ref([])
const activityWhitelistKeywordRows = ref([])
const activityBlacklistKeywordDraft = ref(readTwitterMonitorStringStorage(TWITTER_MONITOR_ACTIVITY_KEYWORD_BLACKLIST_DRAFT_STORAGE_KEY))
const activityWhitelistKeywordDraft = ref(readTwitterMonitorStringStorage(TWITTER_MONITOR_ACTIVITY_KEYWORD_WHITELIST_DRAFT_STORAGE_KEY))
const activityBlacklistKeywordDraftTextareaRef = ref(null)
const activityWhitelistKeywordDraftTextareaRef = ref(null)
const activityBlacklistKeywordDraftHighlightRef = ref(null)
const activityWhitelistKeywordDraftHighlightRef = ref(null)
const twitterMonitorGlobalKeywords = ref(normalizeTwitterMonitorGlobalKeywords({}))
const showActivityGlobalKeywordModal = ref(false)
const activityGlobalKeywordDraft = reactive({
  blacklistText: '',
  whitelistText: '',
})
const activityGlobalKeywordBlacklistTextareaRef = ref(null)
const activityGlobalKeywordWhitelistTextareaRef = ref(null)
const activityGlobalKeywordBlacklistHighlightRef = ref(null)
const activityGlobalKeywordWhitelistHighlightRef = ref(null)
const activityGlobalKeywordSaving = ref(false)

const pushEngineOptions = Object.freeze([
  { id: PUSH_ENGINE_FILTERED_STREAM, labelKey: 'ui.app.text.twitter_monitor_push_engine_filtered_stream' },
  { id: PUSH_ENGINE_X_ACTIVITY_API, labelKey: 'ui.app.text.twitter_monitor_push_engine_x_activity_api' },
])
const pushEngineOptionIds = Object.freeze(pushEngineOptions.map((option) => option.id))

const selectableContentModeOptions = Object.freeze(contentModeOptions.filter((option) => option.id !== 'all'))
const selectableContentModeIds = Object.freeze(selectableContentModeOptions.map((option) => option.id))
const contentModeLabelKeyMap = new Map(contentModeOptions.map((option) => [option.id, option.labelKey]))

const contentModeTooltipItems = Object.freeze([
  { id: 'post', title: 'Post', operatorLabel: '-is:reply -is:quote -is:retweet', bodyKey: 'ui.app.text.twitter_monitor_content_mode_tooltip_post' },
  { id: 'reply', title: 'Reply', operatorLabel: 'is:reply', bodyKey: 'ui.app.text.twitter_monitor_content_mode_tooltip_reply' },
  { id: 'quote', title: 'Quote', operatorLabel: 'is:quote', bodyKey: 'ui.app.text.twitter_monitor_content_mode_tooltip_quote' },
  { id: 'retweet', title: 'Repost', operatorLabel: 'is:retweet', bodyKey: 'ui.app.text.twitter_monitor_content_mode_tooltip_retweet' },
])

const contentFeatureOptions = Object.freeze([
  { id: 'links', labelKey: 'ui.app.text.twitter_monitor_content_feature_links' },
  { id: 'media', labelKey: 'ui.app.text.twitter_monitor_content_feature_media' },
  { id: 'images', labelKey: 'ui.app.text.twitter_monitor_content_feature_images' },
  { id: 'video_link', labelKey: 'ui.app.text.twitter_monitor_content_feature_video_link' },
  { id: 'hashtags', labelKey: 'ui.app.text.twitter_monitor_content_feature_hashtags' },
  { id: 'cashtags', labelKey: 'ui.app.text.twitter_monitor_content_feature_cashtags' },
  { id: 'mentions', labelKey: 'ui.app.text.twitter_monitor_content_feature_mentions' },
  { id: 'geo', labelKey: 'ui.app.text.twitter_monitor_content_feature_geo' },
])

const twitterMonitorRuleFieldTooltipConfigs = Object.freeze({
  excludes: {
    operatorLabel: '-keyword / -"exact phrase"',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_excludes_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_excludes_tooltip_scope',
      'ui.app.text.twitter_monitor_rule_field_excludes_tooltip_input',
    ],
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_excludes_tooltip_example_code',
    formulaKey: 'ui.app.text.twitter_monitor_rule_field_excludes_tooltip_example_formula',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_excludes_tooltip_example_desc',
    extraExampleLabelKey: 'ui.app.text.twitter_monitor_rule_field_tooltip_message_example_label',
    extraExampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_keyword_tokenization_tooltip_example_code',
    sectionSeparatorKeys: ['inputExample', 'extraExample'],
    noteSeparatorKeys: ['ui.app.text.twitter_monitor_rule_field_excludes_tooltip_note'],
    noteTokenKeys: ['ui.app.text.twitter_monitor_rule_field_keyword_tokenization_tooltip_note'],
    noteInlineTagKeys: ['ui.app.text.twitter_monitor_rule_field_keyword_tokenization_tooltip_note'],
    noteKeys: [
      'ui.app.text.twitter_monitor_rule_field_keyword_tokenization_tooltip_note',
      'ui.app.text.twitter_monitor_rule_field_excludes_tooltip_note',
    ],
  },
  keywords: {
    operatorLabel: 'keyword / "exact phrase"',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_keywords_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_keywords_tooltip_scope',
      'ui.app.text.twitter_monitor_rule_field_keywords_tooltip_input',
    ],
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_keywords_tooltip_example_code',
    formulaKey: 'ui.app.text.twitter_monitor_rule_field_keywords_tooltip_example_formula',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_keywords_tooltip_example_desc',
    extraExampleLabelKey: 'ui.app.text.twitter_monitor_rule_field_tooltip_message_example_label',
    extraExampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_keyword_tokenization_tooltip_example_code',
    sectionSeparatorKeys: ['inputExample', 'extraExample'],
    noteSeparatorKeys: ['ui.app.text.twitter_monitor_rule_field_keywords_tooltip_note'],
    noteTokenKeys: ['ui.app.text.twitter_monitor_rule_field_keyword_tokenization_tooltip_note'],
    noteInlineTagKeys: ['ui.app.text.twitter_monitor_rule_field_keyword_tokenization_tooltip_note'],
    noteKeys: [
      'ui.app.text.twitter_monitor_rule_field_keyword_tokenization_tooltip_note',
      'ui.app.text.twitter_monitor_rule_field_keywords_tooltip_note',
    ],
  },
  hashtags: {
    operatorLabel: '#',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_hashtags_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_hashtags_tooltip_input',
    ],
    bodyImageSrc: twitterHashtagKeywordExampleImage,
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_hashtags_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_hashtags_tooltip_example_desc',
    noteKeys: ['ui.app.text.twitter_monitor_rule_field_hashtags_tooltip_note'],
  },
  cashtags: {
    operatorLabel: '$',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_cashtags_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_cashtags_tooltip_input',
    ],
    bodyImageSrc: twitterCashtagKeywordExampleImage,
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_cashtags_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_cashtags_tooltip_example_desc',
    noteKeys: ['ui.app.text.twitter_monitor_rule_field_cashtags_tooltip_note'],
  },
  mentions: {
    operatorLabel: '@',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_mentions_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_mentions_tooltip_input',
    ],
    bodyTokenKeys: [
      'ui.app.text.twitter_monitor_rule_field_mentions_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_mentions_tooltip_input',
    ],
    exampleLabelKey: 'ui.app.text.twitter_monitor_rule_field_tooltip_message_example_label',
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_mentions_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_mentions_tooltip_example_desc',
    noteKeys: ['ui.app.text.twitter_monitor_rule_field_mentions_tooltip_note'],
  },
  recipients: {
    operatorLabel: 'to:',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_recipients_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_recipients_tooltip_input',
    ],
    bodyTokenKeys: [
      'ui.app.text.twitter_monitor_rule_field_recipients_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_recipients_tooltip_input',
    ],
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_recipients_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_recipients_tooltip_example_desc',
    noteKeys: ['ui.app.text.twitter_monitor_rule_field_recipients_tooltip_note'],
  },
  retweetsOf: {
    operatorLabel: 'retweets_of:',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_retweets_of_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_retweets_of_tooltip_input',
    ],
    bodyTokenKeys: [
      'ui.app.text.twitter_monitor_rule_field_retweets_of_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_retweets_of_tooltip_input',
    ],
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_retweets_of_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_retweets_of_tooltip_example_desc',
    noteKeys: ['ui.app.text.twitter_monitor_rule_field_retweets_of_tooltip_note'],
  },
  languages: {
    operatorLabel: 'lang:',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_languages_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_languages_tooltip_input',
    ],
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_languages_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_languages_tooltip_example_desc',
  },
  urls: {
    operatorLabel: 'url:',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_urls_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_urls_tooltip_input',
    ],
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_urls_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_urls_tooltip_example_desc',
    exampleDescHasTokens: true,
    noteKeys: ['ui.app.text.twitter_monitor_rule_field_urls_tooltip_note'],
    noteTokenKeys: ['ui.app.text.twitter_monitor_rule_field_urls_tooltip_note'],
  },
  conversationIds: {
    operatorLabel: 'conversation_id:',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_conversation_ids_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_conversation_ids_tooltip_input',
    ],
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_conversation_ids_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_conversation_ids_tooltip_example_desc',
  },
  replyToTweetIds: {
    operatorLabel: 'in_reply_to_tweet_id:',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_reply_to_tweet_ids_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_reply_to_tweet_ids_tooltip_input',
    ],
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_reply_to_tweet_ids_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_reply_to_tweet_ids_tooltip_example_desc',
    noteKeys: ['ui.app.text.twitter_monitor_rule_field_reply_to_tweet_ids_tooltip_note'],
  },
  retweetTweetIds: {
    operatorLabel: 'retweets_of_tweet_id:',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_retweet_tweet_ids_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_retweet_tweet_ids_tooltip_input',
    ],
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_retweet_tweet_ids_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_retweet_tweet_ids_tooltip_example_desc',
    noteKeys: ['ui.app.text.twitter_monitor_rule_field_retweet_tweet_ids_tooltip_note'],
  },
  contentFeatures: {
    operatorLabel: 'has:',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_content_features_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_content_features_tooltip_scope',
    ],
    exampleLabelKey: 'ui.app.text.twitter_monitor_rule_field_tooltip_select_example_label',
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_content_features_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_content_features_tooltip_example_desc',
  },
  excludedContentFeatures: {
    operatorLabel: '-has:',
    bodyKeys: [
      'ui.app.text.twitter_monitor_rule_field_excluded_content_features_tooltip_desc',
      'ui.app.text.twitter_monitor_rule_field_excluded_content_features_tooltip_scope',
    ],
    exampleLabelKey: 'ui.app.text.twitter_monitor_rule_field_tooltip_select_example_label',
    exampleCodeKey: 'ui.app.text.twitter_monitor_rule_field_excluded_content_features_tooltip_example_code',
    exampleDescKey: 'ui.app.text.twitter_monitor_rule_field_excluded_content_features_tooltip_example_desc',
  },
})

const languageOptions = Object.freeze([
  { id: 'am', labelKey: 'ui.app.text.twitter_monitor_language_am' },
  { id: 'ar', labelKey: 'ui.app.text.twitter_monitor_language_ar' },
  { id: 'hy', labelKey: 'ui.app.text.twitter_monitor_language_hy' },
  { id: 'eu', labelKey: 'ui.app.text.twitter_monitor_language_eu' },
  { id: 'bn', labelKey: 'ui.app.text.twitter_monitor_language_bn' },
  { id: 'bg', labelKey: 'ui.app.text.twitter_monitor_language_bg' },
  { id: 'ca', labelKey: 'ui.app.text.twitter_monitor_language_ca' },
  { id: 'hr', labelKey: 'ui.app.text.twitter_monitor_language_hr' },
  { id: 'cs', labelKey: 'ui.app.text.twitter_monitor_language_cs' },
  { id: 'da', labelKey: 'ui.app.text.twitter_monitor_language_da' },
  { id: 'nl', labelKey: 'ui.app.text.twitter_monitor_language_nl' },
  { id: 'en', labelKey: 'ui.app.text.twitter_monitor_language_en' },
  { id: 'et', labelKey: 'ui.app.text.twitter_monitor_language_et' },
  { id: 'fi', labelKey: 'ui.app.text.twitter_monitor_language_fi' },
  { id: 'fr', labelKey: 'ui.app.text.twitter_monitor_language_fr' },
  { id: 'ka', labelKey: 'ui.app.text.twitter_monitor_language_ka' },
  { id: 'de', labelKey: 'ui.app.text.twitter_monitor_language_de' },
  { id: 'el', labelKey: 'ui.app.text.twitter_monitor_language_el' },
  { id: 'gu', labelKey: 'ui.app.text.twitter_monitor_language_gu' },
  { id: 'iw', labelKey: 'ui.app.text.twitter_monitor_language_iw' },
  { id: 'hi', labelKey: 'ui.app.text.twitter_monitor_language_hi' },
  { id: 'hu', labelKey: 'ui.app.text.twitter_monitor_language_hu' },
  { id: 'in', labelKey: 'ui.app.text.twitter_monitor_language_in' },
  { id: 'it', labelKey: 'ui.app.text.twitter_monitor_language_it' },
  { id: 'ja', labelKey: 'ui.app.text.twitter_monitor_language_ja' },
  { id: 'kn', labelKey: 'ui.app.text.twitter_monitor_language_kn' },
  { id: 'ko', labelKey: 'ui.app.text.twitter_monitor_language_ko' },
  { id: 'lv', labelKey: 'ui.app.text.twitter_monitor_language_lv' },
  { id: 'lt', labelKey: 'ui.app.text.twitter_monitor_language_lt' },
  { id: 'ml', labelKey: 'ui.app.text.twitter_monitor_language_ml' },
  { id: 'mr', labelKey: 'ui.app.text.twitter_monitor_language_mr' },
  { id: 'no', labelKey: 'ui.app.text.twitter_monitor_language_no' },
  { id: 'fa', labelKey: 'ui.app.text.twitter_monitor_language_fa' },
  { id: 'pl', labelKey: 'ui.app.text.twitter_monitor_language_pl' },
  { id: 'pt', labelKey: 'ui.app.text.twitter_monitor_language_pt' },
  { id: 'ro', labelKey: 'ui.app.text.twitter_monitor_language_ro' },
  { id: 'ru', labelKey: 'ui.app.text.twitter_monitor_language_ru' },
  { id: 'sr', labelKey: 'ui.app.text.twitter_monitor_language_sr' },
  { id: 'zh-CN', labelKey: 'ui.app.text.twitter_monitor_language_zh_cn' },
  { id: 'sk', labelKey: 'ui.app.text.twitter_monitor_language_sk' },
  { id: 'sl', labelKey: 'ui.app.text.twitter_monitor_language_sl' },
  { id: 'es', labelKey: 'ui.app.text.twitter_monitor_language_es' },
  { id: 'sv', labelKey: 'ui.app.text.twitter_monitor_language_sv' },
  { id: 'ta', labelKey: 'ui.app.text.twitter_monitor_language_ta' },
  { id: 'te', labelKey: 'ui.app.text.twitter_monitor_language_te' },
  { id: 'th', labelKey: 'ui.app.text.twitter_monitor_language_th' },
  { id: 'zh-TW', labelKey: 'ui.app.text.twitter_monitor_language_zh_tw' },
  { id: 'tr', labelKey: 'ui.app.text.twitter_monitor_language_tr' },
  { id: 'uk', labelKey: 'ui.app.text.twitter_monitor_language_uk' },
  { id: 'ur', labelKey: 'ui.app.text.twitter_monitor_language_ur' },
  { id: 'vi', labelKey: 'ui.app.text.twitter_monitor_language_vi' },
])

const languageOptionIds = Object.freeze(languageOptions.map((option) => option.id))
const languageRuleCodeIds = Object.freeze(languageOptionIds.map((languageId) => languageId.toLowerCase()))
const contentFeatureIds = Object.freeze(contentFeatureOptions.map((option) => option.id))

const filteredControlledRuleFields = Object.freeze([
  { id: 'keywords', model: 'keywords', type: TWITTER_MONITOR_OPERATOR_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_keywords', placeholderKey: 'ui.app.text.twitter_monitor_rule_lines_placeholder' },
  { id: 'excludes', model: 'excludes', type: TWITTER_MONITOR_OPERATOR_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_excludes', placeholderKey: 'ui.app.text.twitter_monitor_rule_lines_placeholder' },
  { id: 'hashtags', model: 'hashtags', type: TWITTER_MONITOR_OPERATOR_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_hashtags', placeholderKey: 'ui.app.text.twitter_monitor_rule_lines_placeholder' },
  { id: 'cashtags', model: 'cashtags', type: TWITTER_MONITOR_OPERATOR_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_cashtags', placeholderKey: 'ui.app.text.twitter_monitor_rule_lines_placeholder' },
  { id: 'mentions', model: 'mentions', type: TWITTER_MONITOR_OPERATOR_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_mentions', placeholderKey: 'ui.app.text.twitter_monitor_rule_lines_placeholder' },
  { id: 'recipients', model: 'recipients', type: TWITTER_MONITOR_OPERATOR_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_recipients', placeholderKey: 'ui.app.text.twitter_monitor_rule_lines_placeholder' },
  { id: 'retweetsOf', model: 'retweetsOf', type: TWITTER_MONITOR_OPERATOR_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_retweets_of', placeholderKey: 'ui.app.text.twitter_monitor_rule_lines_placeholder' },
  { id: 'retweetTweetIds', model: 'retweetTweetIds', type: TWITTER_MONITOR_OPERATOR_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_retweet_tweet_ids', placeholderKey: 'ui.app.text.twitter_monitor_rule_post_reference_placeholder' },
  { id: 'replyToTweetIds', model: 'replyToTweetIds', type: TWITTER_MONITOR_OPERATOR_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_reply_to_tweet_ids', placeholderKey: 'ui.app.text.twitter_monitor_rule_post_reference_placeholder' },
  { id: 'conversationIds', model: 'conversationIds', type: TWITTER_MONITOR_OPERATOR_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_conversation_ids', placeholderKey: 'ui.app.text.twitter_monitor_rule_post_reference_placeholder' },
  { id: 'urls', model: 'urls', type: TWITTER_MONITOR_OPERATOR_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_urls', placeholderKey: 'ui.app.text.twitter_monitor_rule_url_placeholder' },
  { id: 'languages', type: TWITTER_MONITOR_LANGUAGE_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_rule_languages' },
  { id: 'contentFeatures', type: TWITTER_MONITOR_CONTENT_FEATURE_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_content_features_label' },
  { id: 'excludedContentFeatures', type: TWITTER_MONITOR_EXCLUDED_CONTENT_FEATURE_FIELD_TYPE, labelKey: 'ui.app.text.twitter_monitor_excluded_content_features_label' },
])
const filteredControlledRuleFieldMap = new Map(filteredControlledRuleFields.map((field) => [field.id, field]))
const filteredControlledRuleFieldIds = Object.freeze(filteredControlledRuleFields.map((field) => field.id))

const pushEngineSelectOptions = computed(() =>
  pushEngineOptions.map((option) => ({ value: option.id, label: tGlobal(option.labelKey) })),
)

const getContentModeTooltipNotePrefix = () => tGlobal(CONTENT_MODE_TOOLTIP_NOTE_PREFIX_KEY)

const getContentModeTooltipLines = (bodyKey) => String(tGlobal(bodyKey) || '').split('\n')

const isContentModeTooltipNoteLine = (line) => line.startsWith(getContentModeTooltipNotePrefix())

const getContentModeTooltipNoteRest = (line) =>
  line.slice(getContentModeTooltipNotePrefix().length)

const normalizeContentModes = (contentModes) => {
  const requestedModes = Array.isArray(contentModes) ? contentModes : []
  const normalizedModes = selectableContentModeIds.filter((modeId) => requestedModes.includes(modeId))
  return normalizedModes.length === selectableContentModeIds.length ? [] : normalizedModes
}

const selectedContentModes = computed(() =>
  form.contentModeMatchMode === 'all'
    ? []
    : normalizeContentModes(form.contentModes),
)

const isKnownPushEngineSelected = computed(() => pushEngineOptionIds.includes(form.pushEngine))
const isActivityPushEngineSelected = computed(() => form.pushEngine === PUSH_ENGINE_X_ACTIVITY_API)

const hasSelectedFilteredContentMode = computed(() => {
  if (form.contentModeMatchMode === 'all') return true
  if (form.contentModeMatchMode !== 'selected') return false
  const requestedModes = Array.isArray(form.contentModes) ? form.contentModes : []
  return selectableContentModeIds.some((modeId) => requestedModes.includes(modeId))
})

const hasFilteredPublisher = computed(() => Boolean(stripPrefix(form.publisher, '@')))

const filteredContentModeOptions = computed(() => contentModeOptions.map(({ id }) => ({
  id, label: getContentModeLabel(id), dividerAfter: id === 'all',
})))

const getContentModeFilterRule = (contentModes) => {
  const selectedModes = normalizeContentModes(contentModes)
  if (!selectedModes.length || selectedModes.length === selectableContentModeIds.length) return ''
  if (selectedModes.includes('post')) {
    return ['reply', 'retweet', 'quote']
      .filter((modeId) => !selectedModes.includes(modeId))
      .map((modeId) => `-is:${modeId}`)
      .join(' ')
  }
  return orGroup(selectedModes.map((modeId) => `is:${modeId}`))
}

const getLanguageLabel = (languageId) => {
  const option = languageOptions.find((item) => item.id === String(languageId || '').trim())
  return option ? `${tGlobal(option.labelKey)} ( ${option.id} )` : String(languageId || '').trim()
}

const normalizeLanguages = (languages) => {
  const requestedLanguages = Array.isArray(languages) ? languages : []
  const normalizedLanguages = languageOptionIds.filter((languageId) => requestedLanguages.includes(languageId))
  return normalizedLanguages.length === languageOptionIds.length ? [] : normalizedLanguages
}

const selectedLanguages = computed(() =>
  form.languageMatchMode === 'all'
    ? []
    : normalizeLanguages(form.languages),
)

const languageSummaryText = computed(() => {
  if (form.languageMatchMode === 'all') return tGlobal('ui.app.text.twitter_monitor_content_mode_all')
  const labels = normalizeLanguages(form.languages).map(getLanguageLabel)
  return labels.length ? labels.join(', ') : tGlobal('ui.app.text.twitter_monitor_content_mode_all')
})

const getContentFeatureLabel = (featureId) => {
  const option = contentFeatureOptions.find((item) => item.id === String(featureId || '').trim())
  return option ? tGlobal(option.labelKey) : String(featureId || '').trim()
}

const selectedContentFeatures = computed(() =>
  contentFeatureIds.filter((featureId) => form.contentFeatures.includes(featureId)),
)

const contentFeatureSummaryText = computed(() => {
  const labels = selectedContentFeatures.value.map(getContentFeatureLabel)
  return labels.length ? labels.join(', ') : tGlobal('ui.app.text.twitter_monitor_content_features_empty')
})

const selectedExcludedContentFeatures = computed(() =>
  contentFeatureIds.filter((featureId) => form.excludedContentFeatures.includes(featureId)),
)

const excludedContentFeatureSummaryText = computed(() => {
  const labels = selectedExcludedContentFeatures.value.map(getContentFeatureLabel)
  return labels.length ? labels.join(', ') : tGlobal('ui.app.text.twitter_monitor_content_features_empty')
})

const isMoreInactiveSelectField = (field) => [
  TWITTER_MONITOR_LANGUAGE_FIELD_TYPE,
  TWITTER_MONITOR_CONTENT_FEATURE_FIELD_TYPE,
  TWITTER_MONITOR_EXCLUDED_CONTENT_FEATURE_FIELD_TYPE,
].includes(field?.type)

const getMoreInactiveSelectSummaryText = (field) => {
  if (field?.type === TWITTER_MONITOR_LANGUAGE_FIELD_TYPE) {
    return tGlobal('ui.app.text.twitter_monitor_content_mode_all')
  }
  if (
    field?.type === TWITTER_MONITOR_CONTENT_FEATURE_FIELD_TYPE
    || field?.type === TWITTER_MONITOR_EXCLUDED_CONTENT_FEATURE_FIELD_TYPE
  ) {
    return tGlobal('ui.app.text.twitter_monitor_content_features_empty')
  }
  return '--'
}

const getTwitterMonitorRuleFieldTooltip = (fieldId) =>
  twitterMonitorRuleFieldTooltipConfigs[String(fieldId || '').trim()] || null

const hasTwitterMonitorRuleFieldTooltip = (fieldId) =>
  Boolean(getTwitterMonitorRuleFieldTooltip(fieldId))

const getTwitterMonitorRuleFieldTooltipBodyKeys = (fieldId) =>
  getTwitterMonitorRuleFieldTooltip(fieldId)?.bodyKeys || []

const getTwitterMonitorRuleFieldTooltipNoteKeys = (fieldId) =>
  getTwitterMonitorRuleFieldTooltip(fieldId)?.noteKeys || []

const getTwitterMonitorRuleFieldTooltipNoteTokenKeys = (fieldId) =>
  getTwitterMonitorRuleFieldTooltip(fieldId)?.noteTokenKeys || []

const shouldTokenizeTwitterMonitorRuleFieldTooltipNote = (fieldId, noteKey) =>
  getTwitterMonitorRuleFieldTooltipNoteTokenKeys(fieldId).includes(noteKey)

const getTwitterMonitorRuleFieldTooltipNoteInlineTagKeys = (fieldId) =>
  getTwitterMonitorRuleFieldTooltip(fieldId)?.noteInlineTagKeys || []

const getTwitterMonitorRuleFieldTooltipNoteTokenClass = (fieldId, noteKey) =>
  getTwitterMonitorRuleFieldTooltipNoteInlineTagKeys(fieldId).includes(noteKey)
    ? 'twitter-monitor-engine-tooltip__inline-tag'
    : 'twitter-monitor-tooltip-token'

const shouldSeparateTwitterMonitorRuleFieldTooltipSection = (fieldId, sectionKey) =>
  (getTwitterMonitorRuleFieldTooltip(fieldId)?.sectionSeparatorKeys || []).includes(sectionKey)

const shouldSeparateTwitterMonitorRuleFieldTooltipNote = (fieldId, noteKey) =>
  (getTwitterMonitorRuleFieldTooltip(fieldId)?.noteSeparatorKeys || []).includes(noteKey)

const getTwitterMonitorRuleFieldTooltipBodyTokenKeys = (fieldId) =>
  getTwitterMonitorRuleFieldTooltip(fieldId)?.bodyTokenKeys || []

const shouldTokenizeTwitterMonitorRuleFieldTooltipBody = (fieldId, bodyKey) =>
  getTwitterMonitorRuleFieldTooltipBodyTokenKeys(fieldId).includes(bodyKey)

const shouldTokenizeTwitterMonitorRuleFieldTooltipExampleDesc = (fieldId) =>
  Boolean(getTwitterMonitorRuleFieldTooltip(fieldId)?.exampleDescHasTokens)

const getTwitterMonitorRuleFieldTooltipBodyImageSrc = (fieldId) =>
  getTwitterMonitorRuleFieldTooltip(fieldId)?.bodyImageSrc || ''

const getTwitterMonitorRuleFieldTooltipKey = (fieldId, key) =>
  getTwitterMonitorRuleFieldTooltip(fieldId)?.[key] || ''

const getTwitterMonitorRuleFieldTooltipOperatorLabel = (fieldId) =>
  getTwitterMonitorRuleFieldTooltipKey(fieldId, 'operatorLabel')

const twitterMonitorRuleFieldTooltipFormulaParams = Object.freeze({
  or: '||',
  and: '&&',
})


const getTwitterMonitorRuleFieldFormulaSegments = (formula) => {
  const text = String(formula || '')
  const segments = []
  const tokenPattern = /\[([^\]]+)\]/g
  let cursor = 0
  let match = tokenPattern.exec(text)
  while (match) {
    if (match.index > cursor) {
      segments.push({ type: 'operator', text: text.slice(cursor, match.index) })
    }
    segments.push({ type: 'token', text: match[1] })
    cursor = tokenPattern.lastIndex
    match = tokenPattern.exec(text)
  }
  if (cursor < text.length) {
    segments.push({ type: 'operator', text: text.slice(cursor) })
  }
  return segments.filter((segment) => segment.text)
}

const getTwitterMonitorRuleFieldTooltipExampleLabelKey = (fieldId) =>
  getTwitterMonitorRuleFieldTooltipKey(fieldId, 'exampleLabelKey')
  || 'ui.app.text.twitter_monitor_rule_field_tooltip_input_example_label'

const activityEventOptions = Object.freeze([
  { id: 'post.create', labelKey: 'ui.app.text.twitter_monitor_activity_event_post_create' },
  { id: TWITTER_MONITOR_ACTIVITY_POST_DELETE, labelKey: 'ui.app.text.twitter_monitor_activity_event_post_delete' },
  { id: 'profile.update.bio', labelKey: 'ui.app.text.twitter_monitor_activity_event_profile_bio' },
  { id: 'profile.update.profile_picture', labelKey: 'ui.app.text.twitter_monitor_activity_event_profile_avatar' },
  { id: 'profile.update.banner_picture', labelKey: 'ui.app.text.twitter_monitor_activity_event_profile_banner' },
  { id: 'profile.update.screenname', labelKey: 'ui.app.text.twitter_monitor_activity_event_profile_display_name' },
  { id: 'profile.update.handle', labelKey: 'ui.app.text.twitter_monitor_activity_event_profile_handle' },
  { id: 'profile.update.geo', labelKey: 'ui.app.text.twitter_monitor_activity_event_profile_location' },
  { id: 'profile.update.url', labelKey: 'ui.app.text.twitter_monitor_activity_event_profile_url' },
  { id: 'profile.update.verified_badge', labelKey: 'ui.app.text.twitter_monitor_activity_event_profile_verified_badge' },
  { id: 'profile.update.affiliate_badge', labelKey: 'ui.app.text.twitter_monitor_activity_event_profile_affiliate_badge' },
  { id: 'spaces.start', labelKey: 'ui.app.text.twitter_monitor_activity_event_space_start' },
  { id: 'spaces.end', labelKey: 'ui.app.text.twitter_monitor_activity_event_space_end' },
])

const activityPrice005EventLabelKeys = Object.freeze([
  'ui.app.text.twitter_monitor_activity_event_post_create',
  'ui.app.text.twitter_monitor_activity_event_profile_bio',
  'ui.app.text.twitter_monitor_activity_event_profile_avatar',
  'ui.app.text.twitter_monitor_activity_event_profile_banner',
  'ui.app.text.twitter_monitor_activity_event_profile_display_name',
  'ui.app.text.twitter_monitor_activity_event_profile_handle',
  'ui.app.text.twitter_monitor_activity_event_profile_location',
  'ui.app.text.twitter_monitor_activity_event_profile_url',
  'ui.app.text.twitter_monitor_activity_event_profile_verified_badge',
  'ui.app.text.twitter_monitor_activity_event_profile_affiliate_badge',
  'ui.app.text.twitter_monitor_activity_event_space_start',
  'ui.app.text.twitter_monitor_activity_event_space_end',
])

const activityEventLabelKeyMap = new Map(activityEventOptions.map((option) => [option.id, option.labelKey]))
const activityEventSelectOptions = computed(() =>
  activityEventOptions.map((option) => ({ value: option.id, label: tGlobal(option.labelKey) })),
)

const accountMap = computed(() => {
  const nextMap = new Map()
  props.accounts.forEach((account) => {
    if (account?.id) nextMap.set(String(account.id), account)
  })
  return nextMap
})

const cardMap = computed(() => {
  const nextMap = new Map()
  props.cards.forEach((card) => {
    const cardId = String(card?.twitter_card_id || '').trim()
    if (cardId) nextMap.set(cardId, card)
  })
  return nextMap
})

const availableActivityCards = computed(() =>
  props.cards.filter((card) => {
    return Boolean(card.twitter_user_id)
  }),
)

const isAvailableActivityCardId = (cardId) => {
  const normalizedCardId = String(cardId || '').trim()
  return Boolean(normalizedCardId)
    && availableActivityCards.value.some(
      (card) => String(card?.twitter_card_id || '').trim() === normalizedCardId,
    )
}

const syncDefaultActivityCardSelection = () => {
  if (isAvailableActivityCardId(form.activityCardId)) return
  const storedCardId = readDefaultActivityCardId()
  form.activityCardId = isAvailableActivityCardId(storedCardId) ? storedCardId : ''
}

const availablePublisherUsernames = computed(() =>
  [...new Set(
    availableActivityCards.value
      .map((card) => String(card?.twitter_username || '').trim())
      .filter(Boolean),
  )],
)

const publisherSuggestion = computed(() => {
  const typed = stripPrefix(form.publisher, '@').toLowerCase()
  if (!typed) return ''
  return availablePublisherUsernames.value.find((username) => {
    const normalized = username.toLowerCase()
    return normalized.startsWith(typed) && normalized !== typed
  }) || ''
})

const normalizePinnedRuleFieldIds = (fieldIds) => {
  const result = []
  if (!Array.isArray(fieldIds)) return result
  fieldIds.forEach((fieldId) => {
    const id = String(fieldId || '').trim()
    if (filteredControlledRuleFieldIds.includes(id) && !result.includes(id)) {
      result.push(id)
    }
  })
  return result
}

const getFilteredControlledRuleField = (fieldId) =>
  filteredControlledRuleFieldMap.get(String(fieldId || '').trim()) || null

const isRuleFieldPinned = (fieldId) => pinnedRuleFieldIds.value.includes(String(fieldId || '').trim())

const pinnedFilteredRuleFields = computed(() =>
  pinnedRuleFieldIds.value
    .map(getFilteredControlledRuleField)
    .filter(Boolean),
)

const unpinnedFilteredRuleFields = computed(() =>
  TWITTER_MONITOR_CONTROLLED_RULE_FIELD_ORDER
    .filter((fieldId) => !isRuleFieldPinned(fieldId))
    .map(getFilteredControlledRuleField)
    .filter(Boolean),
)

const filteredRuleLayoutSlots = computed(() => {
  const slots = pinnedFilteredRuleFields.value.map((field) => ({
    type: 'field',
    key: `pinned-${field.id}`,
    field,
    pinned: true,
  }))
  slots.push({ type: 'more', key: 'filtered-more' })
  if (filteredMoreExpanded.value) {
    unpinnedFilteredRuleFields.value.forEach((field) => {
      slots.push({
        type: 'field',
        key: `more-${field.id}`,
        field,
        pinned: false,
      })
    })
  }
  return slots
})

const splitValues = (value) => {
  const source = String(value || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n')
  return source
    .split(/\n|,/)
    .map((item) => item.trim())
    .filter(Boolean)
}

const parseRuleOperatorExpressions = (value) =>
  flattenTelegramMonitorKeywordRows(parseTelegramMonitorKeywordText(value))
    .map((item) => String(item || '').trim())
    .filter(Boolean)

const parsePinnedRuleOperatorExpressions = (fieldId, value) =>
  isRuleFieldPinned(fieldId) ? parseRuleOperatorExpressions(value) : []

const getPinnedRuleSelection = (fieldId, values) =>
  isRuleFieldPinned(fieldId) ? values : []

const stripPrefix = (value, prefix) => {
  const text = String(value || '').trim()
  return prefix && text.startsWith(prefix) ? text.slice(prefix.length).trim() : text
}

const sanitizeTwitterUsernameDraft = (value) =>
  normalizeTwitterMonitorPublisherDraft(value)

const isTwitterRuleUsername = (value) =>
  TWITTER_MONITOR_RULE_USERNAME_PATTERN.test(stripPrefix(value, '@'))

const normalizeTwitterRulePostId = (value) => {
  const text = String(value || '').trim()
  const match = text.match(/\/(?:status|statuses)\/(\d+)/i)
  return match?.[1] || text
}

const isTwitterRulePostId = (value) =>
  TWITTER_MONITOR_RULE_POST_ID_PATTERN.test(normalizeTwitterRulePostId(value))

const isTwitterRuleHashtag = (value) =>
  TWITTER_MONITOR_RULE_HASHTAG_PATTERN.test(stripPrefix(value, '#'))

const isTwitterRuleCashtag = (value) =>
  TWITTER_MONITOR_RULE_CASHTAG_PATTERN.test(stripPrefix(value, '$').toUpperCase())

const normalizeBudgetDraft = (value) => normalizeTwitterMonitorBudgetDraft(value)

const normalizeCountDraft = (value) => normalizeTwitterMonitorCountDraft(value)

const parseBudgetAmount = (value) => {
  const amount = Number(normalizeBudgetDraft(value))
  return Number.isFinite(amount) && amount > 0 ? amount : null
}

const parseTaskPushLimitCount = (value) => {
  const count = Number.parseInt(normalizeCountDraft(value), 10)
  return Number.isFinite(count) && count > 0 ? count : null
}

const parseTaskLimitDraftValue = (value, limitMode) =>
  normalizeTwitterMonitorTaskLimitMode(limitMode) === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
    ? parseTaskPushLimitCount(value)
    : parseBudgetAmount(value)

const formatBudgetInputValue = (value) => {
  const amount = parseBudgetAmount(value)
  return amount === null ? '' : amount.toFixed(3).replace(/0+$/, '').replace(/\.$/, '')
}

const formatCountInputValue = (value) => {
  const count = parseTaskPushLimitCount(value)
  return count === null ? '' : String(count)
}

const formatTaskLimitInputValue = (value, limitMode) =>
  normalizeTwitterMonitorTaskLimitMode(limitMode) === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
    ? formatCountInputValue(value)
    : formatBudgetInputValue(value)

const setTaskBudgetDraft = (value) => {
  const limitMode = normalizeTwitterMonitorTaskLimitMode(form.taskLimitMode)
  const normalizedValue = normalizeTwitterMonitorTaskLimitDraft(value, limitMode)
  form.taskBudget = normalizedValue
  writeTwitterMonitorTaskBudgetDraft(form.pushEngine, limitMode, normalizedValue)
  return normalizedValue
}

const handleBudgetInput = (event) => {
  const value = setTaskBudgetDraft(event?.target?.value)
  applySanitizedInputTargetValue(event, value)
}

const handleBudgetBlur = () => {
  const value = formatTaskLimitInputValue(form.taskBudget, form.taskLimitMode)
  form.taskBudget = value
  writeTwitterMonitorTaskBudgetDraft(form.pushEngine, form.taskLimitMode, value)
}

const handleSettingsBudgetInput = (event) => {
  const value = normalizeTwitterMonitorTaskLimitDraft(event?.target?.value, getSettingsTaskLimitMode())
  settingsBudgetDraft.value = value
  applySanitizedInputTargetValue(event, value)
}

const getTaskLimitLabelKeyByMode = (limitMode) =>
  normalizeTwitterMonitorTaskLimitMode(limitMode) === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
    ? 'ui.app.text.twitter_monitor_task_count_label'
    : 'ui.app.text.twitter_monitor_task_budget_label'

const getTaskLimitUnitKeyByMode = (limitMode) =>
  normalizeTwitterMonitorTaskLimitMode(limitMode) === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
    ? 'ui.app.text.twitter_monitor_task_limit_unit_count'
    : 'ui.app.text.twitter_monitor_task_limit_unit_amount'

const getTaskLimitUnitText = (limitMode) => tGlobal(getTaskLimitUnitKeyByMode(limitMode))

const getTaskLimitInputMode = (limitMode) =>
  normalizeTwitterMonitorTaskLimitMode(limitMode) === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
    ? 'numeric'
    : 'decimal'

const setTaskLimitMode = (limitMode) => {
  const currentMode = normalizeTwitterMonitorTaskLimitMode(form.taskLimitMode)
  const nextMode = normalizeTwitterMonitorTaskLimitMode(limitMode)
  if (currentMode === nextMode) return
  writeTwitterMonitorTaskBudgetDraft(form.pushEngine, currentMode, form.taskBudget)
  form.taskLimitMode = nextMode
  writeTwitterMonitorTaskLimitMode(form.pushEngine, nextMode)
  form.taskBudget = readTwitterMonitorTaskBudgetDraft(form.pushEngine, nextMode)
}

const toggleTaskLimitMode = () => {
  setTaskLimitMode(
    normalizeTwitterMonitorTaskLimitMode(form.taskLimitMode) === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
      ? TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT
      : TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT,
  )
}

const removeInputCharacters = (value, characters) => {
  const blockedCharacters = new Set(String(characters || '').split(''))
  if (!blockedCharacters.size) return String(value || '')
  return String(value || '')
    .split('')
    .filter((character) => !blockedCharacters.has(character))
    .join('')
}

const getTwitterMonitorOperatorForbiddenInputChars = (model) =>
  TWITTER_MONITOR_OPERATOR_FORBIDDEN_INPUT_CHARS[String(model || '').trim()] || ''

const applySanitizedInputTargetValue = (event, value) => {
  const target = event?.target
  if (!target || target.value === value) return
  target.value = value
}

const preventForbiddenInputCharacter = (event, characters) => {
  if (!characters || !characters.includes(event?.key)) return false
  event.preventDefault()
  return true
}

const quotePhrase = (value) => {
  const text = String(value || '').trim()
  if (!text) return ''
  return `"${text.replace(/\\/g, '\\\\').replace(/"/g, '\\"')}"`
}

const shouldQuoteTextTerm = (text) =>
  /\s/.test(text)
  || text.toUpperCase() === 'OR'
  || /^[-#$@]/.test(text)
  || /[:()"]/.test(text)

const termRule = (value) => {
  const text = String(value || '').trim()
  if (!text) return ''
  return shouldQuoteTextTerm(text) ? quotePhrase(text) : text
}

const urlTermRule = (value) => {
  const text = String(value || '').trim()
  if (!text) return ''
  return /^(?:[a-z][a-z0-9+.-]*:\/\/|www\.)/i.test(text) || /[/?#=&:()]/.test(text) ? quotePhrase(text) : termRule(text)
}

const textRuleExpression = (expression) =>
  parseTelegramMonitorKeywordExpressionTerms(expression)
    .map(termRule)
    .filter(Boolean)
    .join(' ')

const orGroup = (items) => {
  const filtered = items.map((item) => String(item || '').trim()).filter(Boolean)
  if (!filtered.length) return ''
  return filtered.length === 1 ? filtered[0] : `(${filtered.join(' OR ')})`
}

const mentionRuleExpression = (expression) => {
  const terms = parseTelegramMonitorKeywordExpressionTerms(expression)
    .map((item) => stripPrefix(item, '@'))
    .filter(Boolean)
    .map((item) => `@${item}`)
  return terms.join(' ')
}

const usernameRuleExpression = (expression, operator) => {
  const prefix = `${operator}:`
  const terms = parseTelegramMonitorKeywordExpressionTerms(expression)
    .map((item) => stripPrefix(item, '@'))
    .filter(Boolean)
    .map((item) => `${prefix}${item}`)
  return terms.join(' ')
}

const prefixedRuleExpression = (expression, prefix, normalize = (value) => value) => {
  const terms = parseTelegramMonitorKeywordExpressionTerms(expression)
    .map((item) => stripPrefix(item, prefix))
    .map((item) => normalize(String(item || '').trim()))
    .filter(Boolean)
    .map((item) => `${prefix}${item}`)
  return terms.join(' ')
}

const urlRuleExpression = (expression) => {
  const terms = parseTelegramMonitorKeywordExpressionTerms(expression)
    .map((item) => urlTermRule(item))
    .filter(Boolean)
    .map((item) => `url:${item}`)
  return terms.join(' ')
}

const normalizePostId = (value) => normalizeTwitterRulePostId(value)

const postIdRuleExpression = (expression, operator) => {
  const prefix = `${operator}:`
  const terms = parseTelegramMonitorKeywordExpressionTerms(expression)
    .map((item) => normalizePostId(item))
    .filter(Boolean)
    .map((item) => `${prefix}${item}`)
  return terms.join(' ')
}

const excludeRuleExpression = (expression) => {
  const terms = parseTelegramMonitorKeywordExpressionTerms(expression)
    .map(termRule)
    .filter(Boolean)
  return orGroup(terms.map((term) => `-${term}`))
}

const compactRule = (rule) => String(rule || '').split(/\s+/).filter(Boolean).join(' ')

const visualRules = computed(() => ({
  publishers: [stripPrefix(form.publisher, '@')].filter(Boolean),
  recipients: parsePinnedRuleOperatorExpressions('recipients', form.recipients),
  retweetsOf: parsePinnedRuleOperatorExpressions('retweetsOf', form.retweetsOf),
  urls: parsePinnedRuleOperatorExpressions('urls', form.urls),
  mentions: parsePinnedRuleOperatorExpressions('mentions', form.mentions),
  keywords: parsePinnedRuleOperatorExpressions('keywords', form.keywords),
  hashtags: parsePinnedRuleOperatorExpressions('hashtags', form.hashtags),
  cashtags: parsePinnedRuleOperatorExpressions('cashtags', form.cashtags),
  languages: getPinnedRuleSelection('languages', selectedLanguages.value),
  conversationIds: parsePinnedRuleOperatorExpressions('conversationIds', form.conversationIds),
  replyToTweetIds: parsePinnedRuleOperatorExpressions('replyToTweetIds', form.replyToTweetIds),
  retweetTweetIds: parsePinnedRuleOperatorExpressions('retweetTweetIds', form.retweetTweetIds),
  excludes: parsePinnedRuleOperatorExpressions('excludes', form.excludes),
  contentFeatures: getPinnedRuleSelection('contentFeatures', selectedContentFeatures.value),
  excludedContentFeatures: getPinnedRuleSelection('excludedContentFeatures', selectedExcludedContentFeatures.value),
}))

const selectedContentModeIdsForValidation = computed(() =>
  selectedContentModes.value.length ? selectedContentModes.value : selectableContentModeIds,
)

const hasActiveFilteredRuleFieldValue = (fieldId) => {
  if (!isRuleFieldPinned(fieldId)) return false
  const rules = visualRules.value
  if (fieldId === 'languages') return selectedLanguages.value.length > 0
  if (fieldId === 'contentFeatures') return selectedContentFeatures.value.length > 0
  if (fieldId === 'excludedContentFeatures') return selectedExcludedContentFeatures.value.length > 0
  return Array.isArray(rules[fieldId]) && rules[fieldId].length > 0
}

const getFilteredContentModeNoIntersectionFields = () => {
  const selectedModeIds = selectedContentModeIdsForValidation.value
  return TWITTER_MONITOR_CONTENT_MODE_NO_INTERSECTION_RULE_FIELDS.filter((rule) => {
    if (!hasActiveFilteredRuleFieldValue(rule.fieldId)) return false
    return !rule.requiredModeIds.some((modeId) => selectedModeIds.includes(modeId))
  })
}

const filteredContentModeNoIntersectionFields = computed(() =>
  form.pushEngine === PUSH_ENGINE_FILTERED_STREAM ? getFilteredContentModeNoIntersectionFields() : [],
)

const hasFilteredContentModeNoIntersection = computed(() =>
  filteredContentModeNoIntersectionFields.value.length > 0,
)

const hasFilteredContentFeatureConflict = computed(() =>
  selectedContentFeatures.value.some((featureId) => selectedExcludedContentFeatures.value.includes(featureId)),
)

const filteredContentFeatureNoIntersectionFields = computed(() => {
  if (form.pushEngine !== PUSH_ENGINE_FILTERED_STREAM) return []
  const excludedFeatureSet = new Set(selectedExcludedContentFeatures.value)
  return Object.entries(TWITTER_MONITOR_EXCLUDED_CONTENT_FEATURE_FIELD_REQUIREMENTS)
    .filter(([featureId, fieldIds]) =>
      excludedFeatureSet.has(featureId)
      && fieldIds.some((fieldId) => hasActiveFilteredRuleFieldValue(fieldId)),
    )
    .map(([featureId]) => featureId)
})

const hasFilteredContentFeatureNoIntersection = computed(() =>
  filteredContentFeatureNoIntersectionFields.value.length > 0,
)

const buildFilteredContentModeNoIntersectionAlertText = (blockedFields) => {
  const currentModes = selectedContentModeIdsForValidation.value.map(getContentModeLabel).join(' / ')
  const lines = [tGlobal('ui.app.text.twitter_monitor_content_mode_no_intersection_alert_intro')]
  blockedFields.forEach((rule) => {
    const field = getFilteredControlledRuleField(rule.fieldId)
    const fieldLabel = field ? tGlobal(field.labelKey) : String(rule.fieldId || '').trim()
    lines.push(tGlobal('ui.app.text.twitter_monitor_content_mode_no_intersection_alert_item', {
      contentModes: currentModes,
      field: fieldLabel,
      requiredModes: rule.requiredModeIds.map(getContentModeLabel).join(' / '),
    }))
  })
  lines.push('', tGlobal('ui.app.text.twitter_monitor_content_mode_no_intersection_alert_footer'))
  return lines.join('\n')
}

const showFilteredContentModeNoIntersectionAlert = () => {
  const blockedFields = filteredContentModeNoIntersectionFields.value
  if (!blockedFields.length) return false
  window.alert(buildFilteredContentModeNoIntersectionAlertText(blockedFields))
  return true
}

const buildVisualRule = () => {
  const rules = visualRules.value
  const positiveGroups = [
    orGroup(rules.publishers.map((item) => `from:${item}`)),
    orGroup(rules.recipients.map((item) => usernameRuleExpression(item, 'to'))),
    orGroup(rules.retweetsOf.map((item) => usernameRuleExpression(item, 'retweets_of'))),
    orGroup(rules.urls.map(urlRuleExpression)),
    orGroup(rules.mentions.map(mentionRuleExpression)),
    orGroup(rules.keywords.map(textRuleExpression)),
    orGroup(rules.hashtags.map((item) => prefixedRuleExpression(item, '#'))),
    orGroup(rules.cashtags.map((item) => prefixedRuleExpression(item, '$', (value) => value.toUpperCase()))),
    orGroup(rules.languages.map((item) => `lang:${String(item || '').trim().toLowerCase()}`)),
    orGroup(rules.conversationIds.map((item) => postIdRuleExpression(item, 'conversation_id'))),
    orGroup(rules.replyToTweetIds.map((item) => postIdRuleExpression(item, 'in_reply_to_tweet_id'))),
    orGroup(rules.retweetTweetIds.map((item) => postIdRuleExpression(item, 'retweets_of_tweet_id'))),
  ].filter(Boolean)
  rules.contentFeatures.forEach((feature) => positiveGroups.push(`has:${feature}`))
  rules.excludedContentFeatures.forEach((feature) => positiveGroups.push(`-has:${feature}`))
  const excludeTerms = [
    ...rules.excludes.map(excludeRuleExpression),
  ].filter(Boolean)
  return compactRule([...positiveGroups, ...excludeTerms].join(' '))
}

const rulePreview = computed(() => {
  let rule = buildVisualRule()
  const contentModeFilterRule = getContentModeFilterRule(selectedContentModes.value)
  if (contentModeFilterRule) rule = [rule, contentModeFilterRule].filter(Boolean).join(' ')
  return compactRule(rule)
})

const selectedActivityEventType = computed({
  get: () => {
    const eventType = String(form.activityEventTypes?.[0] || '').trim()
    return activityEventLabelKeyMap.has(eventType) ? eventType : ''
  },
  set: (eventType) => {
    const normalizedEventType = String(eventType || '').trim()
    form.activityEventSelectionMode = 'selected'
    form.activityEventTypes = activityEventLabelKeyMap.has(normalizedEventType) ? [normalizedEventType] : []
  },
})

const selectedActivityEventTypes = computed(() =>
  selectedActivityEventType.value ? [selectedActivityEventType.value] : [],
)
const isActivityPostCreate = computed(() => selectedActivityEventType.value === TWITTER_ACTIVITY_POST_CREATE)

const createBudgetLocked = computed(() =>
  isActivityPushEngineSelected.value
  && selectedActivityEventType.value === TWITTER_MONITOR_ACTIVITY_POST_DELETE
  && form.taskLimitMode === TWITTER_MONITOR_TASK_LIMIT_MODE_AMOUNT,
)

const canActivityEventUseLocalFilters = computed(() => activityKeywordTargetKeys.has(selectedActivityEventType.value))

const activityKeywordTargetText = (eventType) =>
  tGlobal(activityKeywordTargetKeys.get(eventType), { event: tGlobal(activityEventLabelKeyMap.get(eventType)) })

const canActivityEventUseMediaDownload = computed(() =>
  isActivityMediaDownloadAllowed(selectedActivityEventType.value),
)

const canCurrentTaskUseMediaDownload = computed(() =>
  !isActivityPushEngineSelected.value || canActivityEventUseMediaDownload.value,
)


const activityMediaDownloadField = computed(() =>
  selectedActivityEventType.value === 'post.create' ? 'activityPostMediaDownload' : 'activityImageDownload',
)

const effectiveTaskMediaDownload = computed(() =>
  isActivityPushEngineSelected.value
    ? canActivityEventUseMediaDownload.value && form[activityMediaDownloadField.value]
    : form.mediaDownload,
)

const effectiveActivityKeywordEnabled = computed(() =>
  form.activityKeywordEnabled && canActivityEventUseLocalFilters.value,
)

const activityKeywordFilterMode = computed(() => (effectiveActivityKeywordEnabled.value ? 'on' : 'off'))
const activityBlacklistKeywordFields = computed(() => flattenTelegramMonitorKeywordRows(activityBlacklistKeywordRows.value))
const activityWhitelistKeywordFields = computed(() => flattenTelegramMonitorKeywordRows(activityWhitelistKeywordRows.value))
const activityKeywordChipRows = computed(() =>
  buildTelegramMonitorMixedKeywordChipRows(activityBlacklistKeywordRows.value, activityWhitelistKeywordRows.value),
)
const activityKeywordSubmittedFieldCount = computed(
  () => activityBlacklistKeywordFields.value.length + activityWhitelistKeywordFields.value.length,
)
const activityKeywordFilterMissingSubmittedFields = computed(
  () => effectiveActivityKeywordEnabled.value && activityKeywordSubmittedFieldCount.value === 0,
)

const showActivityDeletedPostId = computed(() =>
  isActivityPushEngineSelected.value
  && selectedActivityEventType.value === TWITTER_MONITOR_ACTIVITY_POST_DELETE
  && !effectiveActivityKeywordEnabled.value,
)

const activityLocalFilters = computed(() => ({
  mode: activityKeywordFilterMode.value,
  blacklist_text: effectiveActivityKeywordEnabled.value
    ? buildTelegramMonitorKeywordText(activityBlacklistKeywordRows.value)
    : '',
  whitelist_text: effectiveActivityKeywordEnabled.value
    ? buildTelegramMonitorKeywordText(activityWhitelistKeywordRows.value)
    : '',
  keywords: effectiveActivityKeywordEnabled.value ? activityWhitelistKeywordFields.value : [],
  negative_keywords: effectiveActivityKeywordEnabled.value ? activityBlacklistKeywordFields.value : [],
  use_global_keywords: true,
  ...(showActivityDeletedPostId.value && activityDeletedPostId.value
    ? { deleted_post_id: activityDeletedPostId.value }
    : {}),
}))

const selectedActivityCard = computed(() => {
  const cardId = String(form.activityCardId || '').trim()
  return availableActivityCards.value.find(
    (card) => String(card?.twitter_card_id || '').trim() === cardId,
  ) || null
})

const selectedActivityCards = computed(() => selectedActivityCard.value ? [selectedActivityCard.value] : [])

const selectedActivityUserIds = computed(() =>
  selectedActivityCards.value
    .map((card) => String(card.twitter_user_id || '').trim())
    .filter(Boolean),
)

const getActivityEventLabel = (eventType) => {
  const labelKey = activityEventLabelKeyMap.get(String(eventType || '').trim())
  return labelKey ? tGlobal(labelKey) : String(eventType || '').trim()
}

const extractTwitterMonitorTaskErrorDetail = (error) => {
  const visit = (value) => {
    if (!value) return ''
    if (typeof value === 'string') return value
    if (typeof value !== 'object') return ''
    return visit(value.detail) || visit(value.message) || visit(value.error)
  }
  return visit(error?.response?.data) || visit(error)
}

const twitterMonitorTaskErrorKeyMap = Object.freeze({
  twitter_monitor_task_account_required: 'ui.app.text.twitter_monitor_task_account_required',
  twitter_monitor_task_publisher_required: 'ui.app.text.twitter_monitor_task_publisher_required',
  twitter_monitor_task_rule_required: 'ui.app.text.twitter_monitor_task_rule_required',
  twitter_monitor_task_standalone_rule_required: 'ui.app.text.twitter_monitor_task_standalone_rule_required',
  twitter_monitor_content_mode_no_intersection: 'ui.app.text.twitter_monitor_content_mode_no_intersection_alert_intro',
  twitter_monitor_rule_username_invalid: 'ui.app.text.twitter_monitor_task_rule_username_invalid',
  twitter_monitor_rule_hashtag_invalid: 'ui.app.text.twitter_monitor_task_rule_hashtag_invalid',
  twitter_monitor_rule_cashtag_invalid: 'ui.app.text.twitter_monitor_task_rule_cashtag_invalid',
  twitter_monitor_rule_post_id_invalid: 'ui.app.text.twitter_monitor_task_rule_post_id_invalid',
  twitter_monitor_rule_language_invalid: 'ui.app.text.twitter_monitor_task_rule_language_invalid',
  twitter_monitor_content_feature_conflict: 'ui.app.text.twitter_monitor_task_content_feature_conflict',
  twitter_monitor_content_feature_no_intersection: 'ui.app.text.twitter_monitor_task_content_feature_no_intersection',
  twitter_monitor_task_rule_too_long: 'ui.app.text.twitter_monitor_task_rule_too_long',
  twitter_monitor_activity_event_type_required: 'ui.app.text.twitter_monitor_activity_event_type_required',
  twitter_monitor_activity_card_required: 'ui.app.text.twitter_monitor_activity_card_required',
  twitter_monitor_activity_user_id_required: 'ui.app.text.twitter_monitor_activity_card_required',
  twitter_monitor_activity_post_filter_invalid: 'ui.app.text.twitter_monitor_activity_post_filter_invalid',
  twitter_monitor_activity_deleted_post_id_invalid: 'ui.app.text.twitter_monitor_activity_deleted_post_id_invalid',
  twitter_monitor_activity_post_identity_invalid: 'ui.app.text.twitter_monitor_activity_post_filter_identity_invalid',
  twitter_monitor_task_budget_must_exceed_consumed_amount: 'ui.app.text.twitter_monitor_task_budget_must_exceed_consumed_amount_alert',
  twitter_monitor_task_count_must_exceed_push_count: 'ui.app.text.twitter_monitor_task_count_must_exceed_push_count_alert',
  twitter_monitor_task_limit_must_exceed_current_usage: 'ui.app.text.twitter_monitor_task_limit_must_exceed_current_usage',
})

const showTwitterMonitorTaskError = (error) => {
  const detail = extractTwitterMonitorTaskErrorDetail(error)
  const key = twitterMonitorTaskErrorKeyMap[detail] || 'ui.app.text.twitter_monitor_task_create_failed'
  window.alert(tGlobal(key))
}

const handlePublisherInput = (event) => {
  const value = sanitizeTwitterUsernameDraft(event?.target?.value)
  form.publisher = value
  writeDefaultFilteredPublisher(value)
  applySanitizedInputTargetValue(event, value)
}

const handlePublisherKeydown = (event) => {
  if (preventForbiddenInputCharacter(event, '@')) return
  if (event.key !== 'Tab' || !publisherSuggestion.value) return
  event.preventDefault()
  form.publisher = sanitizeTwitterUsernameDraft(publisherSuggestion.value)
  writeDefaultFilteredPublisher(form.publisher)
}

const handleTwitterMonitorOperatorTextareaKeydown = (model, event) => {
  preventForbiddenInputCharacter(event, getTwitterMonitorOperatorForbiddenInputChars(model))
}

const handleTwitterMonitorOperatorTextareaInput = (model, event) => {
  const key = String(model || '').trim()
  const forbiddenCharacters = getTwitterMonitorOperatorForbiddenInputChars(key)
  if (!forbiddenCharacters || event?.isComposing) {
    syncTwitterMonitorOperatorTextareaHeight()
    return
  }
  const value = removeInputCharacters(
    event?.target?.value,
    forbiddenCharacters,
  )
  if (key) form[key] = value
  applySanitizedInputTargetValue(event, value)
  syncTwitterMonitorOperatorTextareaHeight()
}

const setTwitterMonitorOperatorTextareaRef = (model, element) => {
  const key = String(model || '').trim()
  if (!key) return
  if (element) {
    operatorTextareaRefs.set(key, element)
  } else {
    operatorTextareaRefs.delete(key)
  }
}

const setTwitterMonitorOperatorHighlightRef = (model, element) => {
  const key = String(model || '').trim()
  if (!key) return
  if (element) {
    operatorHighlightRefs.set(key, element)
  } else {
    operatorHighlightRefs.delete(key)
  }
}

const setFilteredControlledSelectRef = (fieldId, element) => {
  const id = String(fieldId || '').trim()
  if (id === 'languages') {
    languageSelectRef.value = element
    return
  }
  if (id === 'contentFeatures') {
    contentFeatureSelectRef.value = element
    return
  }
  if (id === 'excludedContentFeatures') {
    excludedContentFeatureSelectRef.value = element
  }
}

const getRuleOperatorInputSegments = (model) =>
  buildTelegramMonitorKeywordInputSegments(form[String(model || '')] || '')

const syncTwitterMonitorOperatorTextareaHighlightScroll = (model) => {
  const key = String(model || '').trim()
  const textarea = operatorTextareaRefs.get(key)
  const highlight = operatorHighlightRefs.get(key)
  if (!textarea || !highlight) return
  highlight.scrollTop = textarea.scrollTop
  highlight.scrollLeft = textarea.scrollLeft
}

const measureTwitterMonitorOperatorTextarea = (model) => {
  const textarea = operatorTextareaRefs.get(model)
  if (!textarea) return null
  const highlight = operatorHighlightRefs.get(model)
  const styles = window.getComputedStyle(textarea)
  const lineHeight = Number.parseFloat(styles.lineHeight) || 17
  const paddingTop = Number.parseFloat(styles.paddingTop) || 0
  const paddingBottom = Number.parseFloat(styles.paddingBottom) || 0
  const borderTop = Number.parseFloat(styles.borderTopWidth) || 0
  const borderBottom = Number.parseFloat(styles.borderBottomWidth) || 0
  const maxVisibleHeight = Math.ceil(
    lineHeight * TWITTER_MONITOR_OPERATOR_TEXTAREA_VISIBLE_ROWS
      + paddingTop
      + paddingBottom
      + borderTop
      + borderBottom,
  )
  textarea.style.height = 'auto'
  textarea.style.overflowY = 'hidden'
  if (highlight) highlight.style.height = 'auto'
  const naturalHeight = Math.ceil(textarea.scrollHeight + borderTop + borderBottom)
  return {
    height: shouldUseScrollHeight(naturalHeight, maxVisibleHeight) ? maxVisibleHeight : naturalHeight,
    shouldScroll: shouldUseScrollHeight(naturalHeight, maxVisibleHeight),
  }
}

const shouldUseScrollHeight = (naturalHeight, maxVisibleHeight) => naturalHeight > maxVisibleHeight + 1

const applyTwitterMonitorOperatorTextareaHeight = (model, height, shouldScroll) => {
  const textarea = operatorTextareaRefs.get(model)
  if (!textarea || !height) return
  const nextHeight = `${height}px`
  textarea.style.height = nextHeight
  textarea.style.overflowY = shouldScroll ? 'auto' : 'hidden'
  const highlight = operatorHighlightRefs.get(model)
  if (highlight) highlight.style.height = nextHeight
  syncTwitterMonitorOperatorTextareaHighlightScroll(model)
}

const chunkOperatorFieldIds = (fieldIds) => {
  const rows = []
  for (let index = 0; index < fieldIds.length; index += 2) {
    const row = fieldIds
      .slice(index, index + 2)
      .filter((fieldId) => TWITTER_MONITOR_OPERATOR_TEXTAREA_MODELS.includes(fieldId))
    if (row.length > 1) rows.push(row)
  }
  return rows
}

const twitterMonitorOperatorTextareaRowPairs = computed(() => {
  const rows = chunkOperatorFieldIds(
    pinnedRuleFieldIds.value.filter((fieldId) => TWITTER_MONITOR_OPERATOR_TEXTAREA_MODELS.includes(fieldId)),
  )
  return rows
})

const syncTwitterMonitorOperatorTextareaHeight = async () => {
  await nextTick()
  const measurements = new Map()
  TWITTER_MONITOR_OPERATOR_TEXTAREA_MODELS.forEach((model) => {
    const measurement = measureTwitterMonitorOperatorTextarea(model)
    if (measurement) measurements.set(model, measurement)
  })
  twitterMonitorOperatorTextareaRowPairs.value.forEach((pair) => {
    const pairHeight = Math.max(...pair.map((model) => measurements.get(model)?.height || 0))
    pair.forEach((model) => {
      const measurement = measurements.get(model)
      if (measurement && pairHeight) measurement.height = pairHeight
    })
  })
  measurements.forEach((measurement, model) => {
    applyTwitterMonitorOperatorTextareaHeight(model, measurement.height, measurement.shouldScroll)
  })
}

const syncTwitterMonitorActivityKeywordTextareaHighlightScroll = (textareaRef, highlightRef) => {
  const textarea = textareaRef?.value
  const highlight = highlightRef?.value
  if (!textarea || !highlight) return
  highlight.scrollTop = textarea.scrollTop
  highlight.scrollLeft = textarea.scrollLeft
}

const syncTwitterMonitorActivityKeywordTextareaHeight = async (
  textareaRef,
  highlightRef = null,
  { collapseWhenBlurred = false } = {},
) => {
  await nextTick()
  const textarea = textareaRef?.value
  if (!textarea) return
  const styles = window.getComputedStyle(textarea)
  const lineHeight = Number.parseFloat(styles.lineHeight) || 17
  const paddingTop = Number.parseFloat(styles.paddingTop) || 0
  const paddingBottom = Number.parseFloat(styles.paddingBottom) || 0
  const borderTop = Number.parseFloat(styles.borderTopWidth) || 0
  const borderBottom = Number.parseFloat(styles.borderBottomWidth) || 0
  const minHeight = Number.parseFloat(styles.minHeight) || 40
  const highlight = highlightRef?.value
  if (collapseWhenBlurred && typeof document !== 'undefined' && document.activeElement !== textarea) {
    textarea.style.height = `${minHeight}px`
    textarea.style.overflowY = 'hidden'
    if (highlight) highlight.style.height = textarea.style.height
    syncTwitterMonitorActivityKeywordTextareaHighlightScroll(textareaRef, highlightRef)
    return
  }
  const maxVisibleHeight = Math.ceil(
    lineHeight * TWITTER_MONITOR_ACTIVITY_KEYWORD_TEXTAREA_VISIBLE_ROWS
      + paddingTop
      + paddingBottom
      + borderTop
      + borderBottom,
  )
  textarea.style.height = 'auto'
  textarea.style.overflowY = 'hidden'
  const naturalHeight = Math.ceil(textarea.scrollHeight + borderTop + borderBottom)
  const shouldScroll = shouldUseScrollHeight(naturalHeight, maxVisibleHeight)
  textarea.style.height = `${shouldScroll ? maxVisibleHeight : naturalHeight}px`
  textarea.style.overflowY = shouldScroll ? 'auto' : 'hidden'
  if (highlight) highlight.style.height = textarea.style.height
  syncTwitterMonitorActivityKeywordTextareaHighlightScroll(textareaRef, highlightRef)
}

const syncActivityKeywordTextareaHeight = () => {
  syncTwitterMonitorActivityKeywordTextareaHeight(
    activityBlacklistKeywordDraftTextareaRef,
    activityBlacklistKeywordDraftHighlightRef,
    { collapseWhenBlurred: true },
  )
  syncTwitterMonitorActivityKeywordTextareaHeight(
    activityWhitelistKeywordDraftTextareaRef,
    activityWhitelistKeywordDraftHighlightRef,
    { collapseWhenBlurred: true },
  )
}

const syncActivityGlobalKeywordTextareaHeight = () => {
  syncTwitterMonitorActivityKeywordTextareaHeight(activityGlobalKeywordBlacklistTextareaRef, activityGlobalKeywordBlacklistHighlightRef)
  syncTwitterMonitorActivityKeywordTextareaHeight(activityGlobalKeywordWhitelistTextareaRef, activityGlobalKeywordWhitelistHighlightRef)
}

const setActivityKeywordFilterEnabled = (value) => {
  if (!canActivityEventUseLocalFilters.value) {
    form.activityKeywordEnabled = false
    return
  }
  form.activityKeywordEnabled = Boolean(value)
  writeTwitterMonitorBooleanStorage(
    TWITTER_MONITOR_ACTIVITY_KEYWORD_FILTER_ENABLED_STORAGE_KEY,
    form.activityKeywordEnabled,
  )
  syncActivityKeywordTextareaHeight()
}

const toggleActivityKeywordFilter = () => {
  setActivityKeywordFilterEnabled(!effectiveActivityKeywordEnabled.value)
}

const addActivityKeywordField = (type) => {
  const isWhitelist = type === 'whitelist'
  const draft = isWhitelist ? activityWhitelistKeywordDraft.value : activityBlacklistKeywordDraft.value
  if (!String(draft || '').trim()) return
  if (!keywordTextIsValid(draft)) {
    window.alert(tGlobal('ui.app.text.social_monitor_keyword_rule_invalid'))
    return
  }
  if (isWhitelist) {
    activityWhitelistKeywordRows.value = mergeTelegramMonitorKeywordRows(activityWhitelistKeywordRows.value, draft)
    return
  }
  activityBlacklistKeywordRows.value = mergeTelegramMonitorKeywordRows(activityBlacklistKeywordRows.value, draft)
}

const removeActivityKeywordField = (type, field) => {
  if (type === 'whitelist') {
    activityWhitelistKeywordRows.value = removeTelegramMonitorKeywordField(activityWhitelistKeywordRows.value, field)
    return
  }
  activityBlacklistKeywordRows.value = removeTelegramMonitorKeywordField(activityBlacklistKeywordRows.value, field)
}

const removeActivityKeywordRow = (rowIndex) => {
  activityBlacklistKeywordRows.value = activityBlacklistKeywordRows.value.filter((_, index) => index !== rowIndex)
  activityWhitelistKeywordRows.value = activityWhitelistKeywordRows.value.filter((_, index) => index !== rowIndex)
}

const buildActivityKeywordTextFromFields = (text, fields) => {
  const rawText = String(text ?? '')
  if (rawText.trim()) return rawText
  const normalizedFields = (Array.isArray(fields) ? fields : [])
    .map((field) => String(field || '').trim())
    .filter(Boolean)
  return normalizedFields.length ? buildTelegramMonitorKeywordText([normalizedFields]) : ''
}

const syncActivityKeywordRowsFromFilters = (filters) => {
  const source = filters && typeof filters === 'object' ? filters : {}
  const blacklistText = buildActivityKeywordTextFromFields(source.blacklist_text, source.negative_keywords)
  const whitelistText = buildActivityKeywordTextFromFields(source.whitelist_text, source.keywords)
  activityBlacklistKeywordRows.value = parseTelegramMonitorKeywordText(blacklistText)
  activityWhitelistKeywordRows.value = parseTelegramMonitorKeywordText(whitelistText)
}

const syncActivityGlobalKeywordDraft = (settings) => {
  const normalized = normalizeTwitterMonitorGlobalKeywords(settings)
  twitterMonitorGlobalKeywords.value = normalized
  activityGlobalKeywordDraft.blacklistText = normalized.blacklistText
  activityGlobalKeywordDraft.whitelistText = normalized.whitelistText
}

const setActivityGlobalKeywordText = (type, event) => {
  const key = type === 'whitelist' ? 'whitelistText' : 'blacklistText'
  activityGlobalKeywordDraft[key] = String(event?.target?.value || '')
  syncActivityGlobalKeywordTextareaHeight()
}

const openActivityGlobalKeywordModal = async () => {
  showActivityGlobalKeywordModal.value = true
  syncActivityGlobalKeywordDraft(twitterMonitorGlobalKeywords.value)
  try {
    syncActivityGlobalKeywordDraft(await fetchTwitterMonitorGlobalKeywords())
  } catch (error) {
    console.error('[TwitterMonitorTaskConfigView] fetch activity global keywords failed', error)
  }
  await syncActivityGlobalKeywordTextareaHeight()
}

const closeActivityGlobalKeywordModal = () => {
  if (activityGlobalKeywordSaving.value) return
  showActivityGlobalKeywordModal.value = false
}

const saveActivityGlobalKeywordSettings = async () => {
  if (activityGlobalKeywordSaving.value || !keywordTextIsValid(activityGlobalKeywordDraft.blacklistText, activityGlobalKeywordDraft.whitelistText)) return
  activityGlobalKeywordSaving.value = true
  try {
    const blacklistKeywords = flattenTelegramMonitorKeywordRows(
      parseTelegramMonitorKeywordText(activityGlobalKeywordDraft.blacklistText),
    )
    const whitelistKeywords = flattenTelegramMonitorKeywordRows(
      parseTelegramMonitorKeywordText(activityGlobalKeywordDraft.whitelistText),
    )
    const savedSettings = await saveTwitterMonitorGlobalKeywords({
      blacklistText: activityGlobalKeywordDraft.blacklistText,
      blacklistKeywords,
      whitelistText: activityGlobalKeywordDraft.whitelistText,
      whitelistKeywords,
    })
    syncActivityGlobalKeywordDraft(savedSettings)
    showActivityGlobalKeywordModal.value = false
  } finally {
    activityGlobalKeywordSaving.value = false
  }
}

const clearTaskFormLayoutSaveTimer = () => {
  if (!taskFormLayoutSaveTimer) return
  window.clearTimeout(taskFormLayoutSaveTimer)
  taskFormLayoutSaveTimer = null
}

const applyConfirmedTaskFormLayout = (fieldIds) => {
  const normalizedFieldIds = normalizePinnedRuleFieldIds(fieldIds)
  confirmedPinnedRuleFieldIds.value = normalizedFieldIds
  pinnedRuleFieldIds.value = [...normalizedFieldIds]
  syncTwitterMonitorOperatorTextareaHeight()
}

const loadTwitterMonitorTaskFormLayout = async () => {
  const layout = await fetchTwitterMonitorTaskFormLayout()
  applyConfirmedTaskFormLayout(layout.pinnedRuleFieldIds)
}

const rollbackTaskFormLayoutIfPending = (seq) => {
  if (taskFormLayoutSaveSeq.value !== seq) return
  taskFormLayoutSaveTimer = null
  taskFormLayoutSaveSeq.value = 0
  pinnedRuleFieldIds.value = [...confirmedPinnedRuleFieldIds.value]
  syncTwitterMonitorOperatorTextareaHeight()
}

const savePinnedRuleFieldIds = async (nextFieldIds) => {
  const seq = taskFormLayoutSaveSeq.value + 1
  taskFormLayoutSaveSeq.value = seq
  clearTaskFormLayoutSaveTimer()
  taskFormLayoutSaveTimer = window.setTimeout(
    () => rollbackTaskFormLayoutIfPending(seq),
    TWITTER_MONITOR_TASK_FORM_LAYOUT_SAVE_TIMEOUT_MS,
  )
  try {
    const layout = await updateTwitterMonitorTaskFormLayout({ pinnedRuleFieldIds: nextFieldIds })
    if (taskFormLayoutSaveSeq.value !== seq) return
    clearTaskFormLayoutSaveTimer()
    taskFormLayoutSaveSeq.value = 0
    applyConfirmedTaskFormLayout(layout.pinnedRuleFieldIds)
  } catch (error) {
    if (taskFormLayoutSaveSeq.value !== seq) return
    clearTaskFormLayoutSaveTimer()
    taskFormLayoutSaveSeq.value = 0
    pinnedRuleFieldIds.value = [...confirmedPinnedRuleFieldIds.value]
    syncTwitterMonitorOperatorTextareaHeight()
    throw error
  }
}

const copyTaskRuleFieldLayoutToForm = (fieldIds) => {
  const normalizedFieldIds = normalizePinnedRuleFieldIds(fieldIds)
  pinnedRuleFieldIds.value = [...normalizedFieldIds]
  syncTwitterMonitorOperatorTextareaHeight()
  savePinnedRuleFieldIds(normalizedFieldIds).catch(() => {})
  return normalizedFieldIds
}

const togglePinnedRuleField = (fieldId) => {
  const id = String(fieldId || '').trim()
  if (!filteredControlledRuleFieldIds.includes(id)) return
  const nextFieldIds = pinnedRuleFieldIds.value.includes(id)
    ? pinnedRuleFieldIds.value.filter((item) => item !== id)
    : [...pinnedRuleFieldIds.value, id]
  pinnedRuleFieldIds.value = nextFieldIds
  syncTwitterMonitorOperatorTextareaHeight()
  savePinnedRuleFieldIds(nextFieldIds).catch(() => {})
}

const handleActivityEventDocumentClick = (event) => {
  const target = event?.target
  if (languageDropdownOpen.value && !languageSelectRef.value?.contains?.(target)) {
    languageDropdownOpen.value = false
  }
  if (contentFeatureDropdownOpen.value && !contentFeatureSelectRef.value?.contains?.(target)) {
    contentFeatureDropdownOpen.value = false
  }
  if (excludedContentFeatureDropdownOpen.value && !excludedContentFeatureSelectRef.value?.contains?.(target)) {
    excludedContentFeatureDropdownOpen.value = false
  }
}

const selectAllContentModes = () => {
  form.contentModeMatchMode = 'all'
  form.contentModes = []
}

const toggleContentMode = (modeId) => {
  const next = toggleTwitterFilteredMode(selectedContentModes.value, modeId)
  if (next === null) return
  if (!next.length) return selectAllContentModes()
  form.contentModeMatchMode = 'selected'
  form.contentModes = next
}

const selectAllLanguages = () => {
  form.languageMatchMode = 'all'
  form.languages = []
}

const toggleLanguage = (languageId) => {
  if (!languageOptionIds.includes(languageId)) return
  if (form.languageMatchMode === 'all') {
    form.languageMatchMode = 'selected'
    form.languages = []
  }
  const nextLanguages = form.languages.includes(languageId)
    ? form.languages.filter((item) => item !== languageId)
    : [...form.languages, languageId]
  if (!nextLanguages.length) {
    selectAllLanguages()
    return
  }
  if (nextLanguages.length === languageOptionIds.length) {
    selectAllLanguages()
    return
  }
  form.languages = normalizeLanguages(nextLanguages)
}

const toggleContentFeature = (featureId) => {
  if (!contentFeatureIds.includes(featureId)) return
  if (form.excludedContentFeatures.includes(featureId)) return
  form.contentFeatures = form.contentFeatures.includes(featureId)
    ? form.contentFeatures.filter((item) => item !== featureId)
    : [...form.contentFeatures, featureId]
}

const toggleExcludedContentFeature = (featureId) => {
  if (!contentFeatureIds.includes(featureId)) return
  if (form.contentFeatures.includes(featureId)) return
  form.excludedContentFeatures = form.excludedContentFeatures.includes(featureId)
    ? form.excludedContentFeatures.filter((item) => item !== featureId)
    : [...form.excludedContentFeatures, featureId]
}

const selectActivityCard = (cardId) => {
  const normalizedCardId = String(cardId || '').trim()
  form.activityCardId = normalizedCardId
  writeDefaultActivityCardId(normalizedCardId)
}


const formatMediaDownloadTooltip = (allowed, enabled) => {
  const label = tGlobal('ui.app.text.twitter_monitor_task_media_download')
  if (!allowed) return tGlobal('ui.app.text.twitter_monitor_task_toggle_locked_by_activity_event', { label })
  return tGlobal('ui.app.text.telegram_monitor_task_toggle_tooltip', {
    label,
    state: getSettingsToggleStateText(enabled),
  })
}

const getMediaDownloadTooltip = () =>
  formatMediaDownloadTooltip(canCurrentTaskUseMediaDownload.value, effectiveTaskMediaDownload.value)

const confirmMediaDownloadEnable = () => {
  if (typeof window === 'undefined') return true
  return window.confirm(tGlobal('ui.app.text.telegram_monitor_task_media_download_enable_confirm'))
}


const setMediaDownload = (value) => {
  const nextValue = Boolean(value)
  if (nextValue && !form.mediaDownload && !confirmMediaDownloadEnable()) return
  form.mediaDownload = nextValue
  writeTwitterMonitorBooleanStorage(TWITTER_MONITOR_TASK_MEDIA_DOWNLOAD_DEFAULT_STORAGE_KEY, form.mediaDownload)
}

const toggleMediaDownload = () => {
  if (!canCurrentTaskUseMediaDownload.value) return
  if (isActivityPushEngineSelected.value) {
    const field = activityMediaDownloadField.value
    if (!form[field] && !confirmMediaDownloadEnable()) return
    form[field] = !form[field]
    return
  }
  setMediaDownload(!form.mediaDownload)
}

const getSettingsToggleStateText = (enabled) =>
  tGlobal(enabled
    ? 'ui.app.text.telegram_monitor_task_toggle_on'
    : 'ui.app.text.telegram_monitor_task_toggle_off')

const settingsActivityKeywordFilterOptions = computed(() => [
  { id: 'off', label: tGlobal('ui.app.text.telegram_monitor_task_keyword_filter_off') },
  { id: 'on', label: tGlobal('ui.app.text.telegram_monitor_task_keyword_filter_on') },
])

const settingsActivityTask = computed(() => getSettingsTask())
const settingsActivityEventType = computed(() =>
  String(settingsActivityTask.value?.twitter_activity_event_types?.[0] || '').trim(),
)
const settingsActivityMediaDownloadAllowed = computed(() =>
  isActivityMediaDownloadAllowed(settingsActivityEventType.value),
)
const settingsMediaDownloadTooltip = computed(() =>
  formatMediaDownloadTooltip(settingsActivityMediaDownloadAllowed.value, settingsMediaDownload.value),
)
const settingsActivityKeywordAllowed = computed(() =>
  activityKeywordTargetKeys.has(settingsActivityEventType.value),
)
const settingsActivityKeywordActive = computed(() =>
  settingsActivityKeywordEnabled.value && settingsActivityKeywordAllowed.value,
)
const showSettingsDeletedPostId = computed(() =>
  settingsActivityEventType.value === TWITTER_MONITOR_ACTIVITY_POST_DELETE
  && !settingsActivityKeywordActive.value,
)
const settingsActivityGlobalKeywordInfluenceStateTextKey = computed(() =>
  settingsActivityUseGlobalKeywords.value
    ? 'ui.app.text.telegram_monitor_task_global_keyword_influence_on_text'
    : 'ui.app.text.telegram_monitor_task_global_keyword_influence_off_text',
)
const activityGlobalKeywordTexts = computed(() => ({
  blacklist: String(twitterMonitorGlobalKeywords.value?.blacklistText || twitterMonitorGlobalKeywords.value?.blacklist_text || ''),
  whitelist: String(twitterMonitorGlobalKeywords.value?.whitelistText || twitterMonitorGlobalKeywords.value?.whitelist_text || ''),
}))
const showSettingsActivityGlobalKeywordText = computed(() => ({
  blacklist: settingsActivityKeywordActive.value
    && settingsActivityUseGlobalKeywords.value
    && Boolean(activityGlobalKeywordTexts.value.blacklist.trim()),
  whitelist: settingsActivityKeywordActive.value
    && settingsActivityUseGlobalKeywords.value
    && Boolean(activityGlobalKeywordTexts.value.whitelist.trim()),
}))

const toggleSettingsMediaDownload = () => {
  if (!settingsActivityMediaDownloadAllowed.value || settingsSaving.value) return
  const nextValue = !settingsMediaDownload.value
  if (nextValue && !settingsMediaDownload.value && !confirmMediaDownloadEnable()) return
  settingsMediaDownload.value = nextValue
}

const restoreFocusedTextareaSelection = (textarea, selection) => {
  if (typeof document === 'undefined') return
  if (document.activeElement !== textarea || !selection) return
  try {
    textarea.setSelectionRange(selection.start, selection.end, selection.direction)
  } catch {
    // ignore selection restore failures
  }
}

const syncSettingsActivityKeywordTextareaHeight = async () => {
  await nextTick()
  ;[
    settingsActivityBlacklistKeywordTextareaRef.value,
    settingsActivityWhitelistKeywordTextareaRef.value,
  ].forEach((textarea) => {
    if (!textarea) return
    const scrollBox = textarea.closest('.twitter-monitor-task-card__settings-keyword-scroll')
    const previousScrollTop = scrollBox?.scrollTop ?? 0
    const wasAtBottom = scrollBox
      ? scrollBox.scrollTop + scrollBox.clientHeight >= scrollBox.scrollHeight - 2
      : false
    const selection = typeof document !== 'undefined' && document.activeElement === textarea
      ? {
          start: textarea.selectionStart,
          end: textarea.selectionEnd,
          direction: textarea.selectionDirection,
        }
      : null
    const styles = window.getComputedStyle(textarea)
    const borderTop = Number.parseFloat(styles.borderTopWidth) || 0
    const borderBottom = Number.parseFloat(styles.borderBottomWidth) || 0
    textarea.style.height = 'auto'
    textarea.style.overflowY = 'hidden'
    textarea.style.height = `${Math.ceil(textarea.scrollHeight + borderTop + borderBottom)}px`
    if (scrollBox) scrollBox.scrollTop = wasAtBottom ? scrollBox.scrollHeight : previousScrollTop
    restoreFocusedTextareaSelection(textarea, selection)
  })
}

const setSettingsActivityKeywordMode = (mode) => {
  settingsActivityKeywordEnabled.value = settingsActivityKeywordAllowed.value && mode === 'on'
  syncSettingsActivityKeywordTextareaHeight()
}

const selectAllActivityEvents = () => {
  const defaultEventType = readDefaultActivityEventType()
  form.activityEventSelectionMode = 'selected'
  form.activityEventTypes = defaultEventType ? [defaultEventType] : []
}

const joinPreviewValues = (values) => values.map((item) => String(item || '').trim()).filter(Boolean).join(' OR ')

const getActivityCardLabel = (card) => {
  const name = String(card?.twitter_card_name || card?.twitter_display_name || '').trim()
  const username = String(card?.twitter_username || '').trim()
  const userId = String(card?.twitter_user_id || '').trim()
  const handle = username ? `@${username}` : ''
  return [name || handle || userId, handle, userId].filter(Boolean).join(' / ')
}

const getActivityCardDisplayName = (card) =>
  String(card?.twitter_card_name || card?.twitter_display_name || '').trim()


const activityRulePreview = computed(() => {
  const eventTypes = selectedActivityEventTypes.value
  const activityCardLabels = selectedActivityCards.value.map(getActivityCardLabel)
  const localFilters = activityLocalFilters.value
  const parts = []
  if (eventTypes.length) {
    parts.push(`${tGlobal('ui.app.text.twitter_monitor_activity_preview_events')}: ${eventTypes.map(getActivityEventLabel).join(', ')}`)
  }
  if (activityCardLabels.length) {
    parts.push(`${tGlobal('ui.app.text.twitter_monitor_activity_preview_cards')}: ${joinPreviewValues(activityCardLabels)}`)
  }
  if (localFilters.mode === 'on' && localFilters.keywords.length) {
    parts.push(`${tGlobal('ui.app.text.twitter_monitor_activity_preview_local_keywords')}: ${joinPreviewValues(localFilters.keywords)}`)
  }
  if (localFilters.mode === 'on' && localFilters.negative_keywords.length) {
    parts.push(`${tGlobal('ui.app.text.twitter_monitor_activity_preview_local_excludes')}: ${joinPreviewValues(localFilters.negative_keywords)}`)
  }
  return parts.join(' | ')
})

const currentRulePreview = computed(() =>
  form.pushEngine === PUSH_ENGINE_X_ACTIVITY_API ? activityRulePreview.value : rulePreview.value,
)

const currentPreviewLabelKey = computed(() =>
  form.pushEngine === PUSH_ENGINE_X_ACTIVITY_API
    ? 'ui.app.text.twitter_monitor_activity_rule_preview_label'
    : 'ui.app.text.twitter_monitor_rule_preview_label',
)

const selectedTaskRuleFieldIds = computed(() =>
  form.pushEngine === PUSH_ENGINE_FILTERED_STREAM
    ? pinnedRuleFieldIds.value.filter((fieldId) => filteredControlledRuleFieldIds.includes(fieldId))
    : [],
)

const getRuleOperatorTerms = (model) =>
  parseRuleOperatorExpressions(form[String(model || '')])
    .flatMap(parseTelegramMonitorKeywordExpressionTerms)
    .map((item) => String(item || '').trim())
    .filter(Boolean)

const hasInvalidRuleUsernameTerms = (model) =>
  isRuleFieldPinned(model) && getRuleOperatorTerms(model).some((item) => !isTwitterRuleUsername(item))

const hasInvalidRulePostIdTerms = (model) =>
  isRuleFieldPinned(model) && getRuleOperatorTerms(model).some((item) => !isTwitterRulePostId(item))

const filteredRuleValidationMessageKey = computed(() => {
  if (form.pushEngine !== PUSH_ENGINE_FILTERED_STREAM) return ''
  if (hasFilteredPublisher.value && !isTwitterRuleUsername(form.publisher)) {
    return 'ui.app.text.twitter_monitor_task_rule_username_invalid'
  }
  if (
    hasInvalidRuleUsernameTerms('recipients')
    || hasInvalidRuleUsernameTerms('retweetsOf')
    || hasInvalidRuleUsernameTerms('mentions')
  ) {
    return 'ui.app.text.twitter_monitor_task_rule_username_invalid'
  }
  if (isRuleFieldPinned('hashtags') && getRuleOperatorTerms('hashtags').some((item) => !isTwitterRuleHashtag(item))) {
    return 'ui.app.text.twitter_monitor_task_rule_hashtag_invalid'
  }
  if (isRuleFieldPinned('cashtags') && getRuleOperatorTerms('cashtags').some((item) => !isTwitterRuleCashtag(item))) {
    return 'ui.app.text.twitter_monitor_task_rule_cashtag_invalid'
  }
  if (
    hasInvalidRulePostIdTerms('conversationIds')
    || hasInvalidRulePostIdTerms('replyToTweetIds')
    || hasInvalidRulePostIdTerms('retweetTweetIds')
  ) {
    return 'ui.app.text.twitter_monitor_task_rule_post_id_invalid'
  }
  if (
    isRuleFieldPinned('languages')
    && selectedLanguages.value.some((item) => {
      const languageCode = String(item || '').trim().toLowerCase()
      return !TWITTER_MONITOR_RULE_LANGUAGE_PATTERN.test(languageCode) || !languageRuleCodeIds.includes(languageCode)
    })
  ) {
    return 'ui.app.text.twitter_monitor_task_rule_language_invalid'
  }
  if (hasFilteredContentFeatureConflict.value) {
    return 'ui.app.text.twitter_monitor_task_content_feature_conflict'
  }
  if (hasFilteredContentFeatureNoIntersection.value) {
    return 'ui.app.text.twitter_monitor_task_content_feature_no_intersection'
  }
  if (rulePreview.value.length > TWITTER_MONITOR_FILTERED_RULE_MAX_LENGTH) {
    return 'ui.app.text.twitter_monitor_task_rule_too_long'
  }
  return ''
})

const hasStandaloneFilteredRule = computed(() => {
  const rules = visualRules.value
  const standaloneCollections = [
    rules.publishers,
    rules.recipients,
    rules.retweetsOf,
    rules.urls,
    rules.mentions,
    rules.keywords,
    rules.hashtags,
    rules.cashtags,
    rules.conversationIds,
    rules.replyToTweetIds,
    rules.retweetTweetIds,
  ]
  return Boolean(
    standaloneCollections.some((values) => values.length),
  )
})

const canCreateTask = computed(() => {
  if (!isKnownPushEngineSelected.value) return false
  if (!getCurrentTwitterMonitorTaskGroupId()) return false
  if (form.pushEngine === PUSH_ENGINE_X_ACTIVITY_API) {
    return Boolean(
      selectedActivityEventTypes.value.length
      && selectedActivityCards.value.length
      && !activityKeywordFilterMissingSubmittedFields.value
      && (!showActivityDeletedPostId.value || validDeletedPostId(activityDeletedPostId.value))
      && (!isActivityPostCreate.value || isTwitterActivityPostIdentityValid(activityPostFilter.value)),
    )
  }
  return Boolean(
    hasSelectedFilteredContentMode.value
    && hasFilteredPublisher.value
    && rulePreview.value
    && hasStandaloneFilteredRule.value
    && !filteredRuleValidationMessageKey.value
    && !hasFilteredContentModeNoIntersection.value,
  )
})

const groupedTasks = computed(() => {
  const taskMap = new Map(tasks.value.map((task) => [task.twitter_monitor_task_id, task]))
  const usedTaskIds = new Set()
  const groups = taskGroups.value.map((group) => {
    const groupTasks = group.taskIds
      .map((taskId) => taskMap.get(taskId))
      .filter(Boolean)
    groupTasks.forEach((task) => usedTaskIds.add(task.twitter_monitor_task_id))
    return { ...group, tasks: groupTasks }
  })
  const remainingTasks = tasks.value.filter((task) => !usedTaskIds.has(task.twitter_monitor_task_id))
  if (remainingTasks.length) {
    groups.push({
      id: 'twitter_task_group_unassigned',
      title: '',
      collapsed: false,
      taskIds: remainingTasks.map((task) => task.twitter_monitor_task_id),
      tasks: remainingTasks,
      readonly: true,
    })
  }
  return groups
})

const getAccountLabel = (accountId) => {
  const account = accountMap.value.get(String(accountId || '').trim())
  return account?.nickname || account?.name || account?.accountId || accountId || '--'
}

const getTaskId = (task) => String(task?.twitter_monitor_task_id || '').trim()

const { focusTaskFromHistory, highlightedTaskId, isGroupCollapsed, clearGroupExpansion } =
  useMonitorTaskJump({
    accountId: () => props.selectedAccountId,
    groups: groupedTasks,
    getTaskId,
    elementAttribute: 'data-twitter-monitor-task-id',
  })

const getCurrentTwitterMonitorTaskGroupId = () =>
  String(defaultGroupId.value || taskGroups.value[0]?.id || '').trim()

const isOptimisticTwitterMonitorTask = (task) =>
  Boolean(task?.is_optimistic || task?._is_frontend_optimistic_task)

const getTaskLabel = (task) =>
  String(task?.twitter_task_alias || '').trim() ||
  String(task?.twitter_monitor_task_id || '').trim() ||
  '--'

const isTwitterTaskCardCollapsed = (task) => collapsedTwitterTaskIds.value.has(getTaskId(task))

const toggleTwitterTaskCardCollapsed = (task) => {
  const taskId = getTaskId(task)
  if (!taskId) return
  const nextCollapsedIds = new Set(collapsedTwitterTaskIds.value)
  if (nextCollapsedIds.has(taskId)) nextCollapsedIds.delete(taskId)
  else nextCollapsedIds.add(taskId)
  collapsedTwitterTaskIds.value = nextCollapsedIds
  writeTwitterMonitorTaskCardCollapsed(taskId, nextCollapsedIds.has(taskId))
}

const isActivityTask = (task) => String(task?.twitter_push_engine || '').trim() === PUSH_ENGINE_X_ACTIVITY_API

const getTaskPushEngineLabel = (task) =>
  isActivityTask(task)
    ? tGlobal('ui.app.text.twitter_monitor_push_engine_x_activity_api')
    : tGlobal('ui.app.text.twitter_monitor_push_engine_filtered_stream')

const getTaskActivityEventNames = (task) =>
  (Array.isArray(task?.twitter_activity_event_types) ? task.twitter_activity_event_types : [])
    .map(getActivityEventLabel)
    .filter(Boolean)
    .join(', ') || '--'

const getTaskActivityCard = (task) => {
  const cardId = (Array.isArray(task?.twitter_activity_card_ids) ? task.twitter_activity_card_ids : [])
    .map((item) => String(item || '').trim())
    .find(Boolean)
  return cardId ? cardMap.value.get(cardId) || null : null
}

const getTaskActivityCardNames = (task) =>
  (Array.isArray(task?.twitter_activity_card_ids) ? task.twitter_activity_card_ids : [])
    .map((cardId) => {
      const card = cardMap.value.get(cardId)
      return card ? getActivityCardLabel(card) : String(cardId || '').trim()
    })
    .filter(Boolean)
    .join(', ') || '--'

const formatTaskCurrencyAmount = (amount, decimals = 2) => {
  const numericAmount = Number(amount)
  if (!Number.isFinite(numericAmount) || numericAmount <= 0) return '$0.00'
  return `$${numericAmount.toFixed(decimals)}`
}

const formatTaskBudgetCurrencyAmount = (amount) => {
  const numericAmount = Number(amount)
  if (!Number.isFinite(numericAmount) || numericAmount <= 0) return '$0.00'
  const hasMillPrecision = Math.round(numericAmount * 1000) % 10 !== 0
  return formatTaskCurrencyAmount(numericAmount, hasMillPrecision ? 3 : 2)
}

const getTaskBudgetAmount = (task) => {
  const amount = Number(task?.twitter_task_budget_amount)
  return Number.isFinite(amount) && amount > 0 ? amount : 0
}

const getTaskConsumedAmount = (task) => {
  const amount = Number(task?.twitter_task_consumed_amount)
  return Number.isFinite(amount) && amount > 0 ? amount : 0
}

const getSettingsTask = () =>
  tasks.value.find((task) => getTaskId(task) === settingsTaskId.value) || null

const getTaskLimitMode = (task) => normalizeTwitterMonitorTaskLimitMode(task?.twitter_task_limit_mode)

const isTaskLimitCountMode = (task) => getTaskLimitMode(task) === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT

const isTaskBudgetLocked = (task) =>
  isActivityTask(task)
  && task.twitter_activity_event_types?.[0] === TWITTER_MONITOR_ACTIVITY_POST_DELETE
  && !isTaskLimitCountMode(task)

const getTaskPushLimitCount = (task) => {
  const count = Number(task?.twitter_task_push_limit_count)
  return Number.isFinite(count) && count > 0 ? Math.floor(count) : 0
}

const getTaskPushCount = (task) => {
  const count = Number(task?.twitter_task_push_count)
  return Number.isFinite(count) ? Math.max(0, Math.floor(count)) : 0
}

const getTaskLimitPauseMode = (task) =>
  task?.twitter_task_limit_paused ? normalizeTwitterMonitorTaskLimitMode(task?.twitter_task_limit_pause_mode) : ''

const isTaskLimitCleared = (task, limitMode) => {
  const mode = normalizeTwitterMonitorTaskLimitMode(limitMode)
  if (mode === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT) {
    const pushLimitCount = getTaskPushLimitCount(task)
    return Boolean(pushLimitCount && pushLimitCount > getTaskPushCount(task))
  }
  const budgetAmount = getTaskBudgetAmount(task)
  return Boolean(budgetAmount && budgetAmount > getTaskConsumedAmount(task))
}

const isTaskLimitReached = (task) => {
  const pausedLimitMode = getTaskLimitPauseMode(task)
  if (pausedLimitMode) return !isTaskLimitCleared(task, pausedLimitMode)
  if (isTaskLimitCountMode(task)) {
    const pushLimitCount = getTaskPushLimitCount(task)
    return Boolean(pushLimitCount && getTaskPushCount(task) >= pushLimitCount)
  }
  const budgetAmount = getTaskBudgetAmount(task)
  return Boolean(budgetAmount && getTaskConsumedAmount(task) >= budgetAmount)
}

const isTaskStartBlocked = (task) => task?.enabled === false && isTaskLimitReached(task)

const getSettingsTaskLimitMode = () => getTaskLimitMode(getSettingsTask())

const getSettingsBudgetPlaceholder = (task) =>
  isTaskLimitCountMode(task)
    ? tGlobal('ui.app.text.twitter_monitor_task_settings_count_placeholder', {
        count: getTaskPushCount(task),
      })
    : tGlobal('ui.app.text.twitter_monitor_task_settings_budget_placeholder', {
        amount: formatTaskCurrencyAmount(getTaskConsumedAmount(task), 3),
      })

const handleSettingsBudgetBlur = () => {
  settingsBudgetDraft.value = formatTaskLimitInputValue(settingsBudgetDraft.value, getSettingsTaskLimitMode())
}

const getTaskConsumedBudgetText = (task) => {
  const consumedText = formatTaskCurrencyAmount(getTaskConsumedAmount(task), 3)
  if (isTaskLimitCountMode(task) && !getTaskPushLimitCount(task)) {
    return withUnlimitedPushLimit(consumedText)
  }
  const budgetAmount = getTaskBudgetAmount(task)
  return tGlobal('ui.app.text.twitter_monitor_task_card_consumed_with_budget', {
    consumed: consumedText,
    budget: budgetAmount || isTaskBudgetLocked(task)
      ? formatTaskBudgetCurrencyAmount(budgetAmount)
      : tGlobal('ui.app.text.twitter_monitor_task_card_budget_unlimited'),
  })
}

const withUnlimitedPushLimit = (text) =>
  tGlobal('ui.app.text.twitter_monitor_task_card_with_unlimited_push_limit', { value: text })

const getTaskPushedLimitText = (task, pushedCount = getTaskPushCount(task)) => {
  const pushLimitCount = getTaskPushLimitCount(task)
  if (!pushLimitCount) {
    return withUnlimitedPushLimit(tGlobal('ui.app.text.twitter_monitor_task_card_pushed_count_param0', {
      p0: pushedCount,
    }))
  }
  return tGlobal('ui.app.text.twitter_monitor_task_card_pushed_with_limit_param0_param1', {
    p0: pushedCount,
    p1: pushLimitCount,
  })
}

const showPushLimitInCostRow = (task) => !isActivityTask(task) && isTaskLimitCountMode(task)

const getTaskConsumedSubtext = (task) =>
  tGlobal('ui.app.text.twitter_monitor_task_card_consumed_subtext_param0', {
    p0: formatTaskCurrencyAmount(getTaskConsumedAmount(task), 3),
  })

const getTaskActivityPushCount = (task) => {
  const count = Number(task?.twitter_activity_event_push_count ?? task?.twitterActivityEventPushCount ?? 0)
  return Number.isFinite(count) ? Math.max(0, Math.floor(count)) : 0
}

const getTaskActivityMatchedCount = (task) => {
  const count = Number(task?.twitter_trigger_count ?? task?.twitterTriggerCount ?? 0)
  return Number.isFinite(count) ? Math.max(0, Math.floor(count)) : 0
}

const getTaskPublisherText = (task) => {
  if (isActivityTask(task)) {
    const card = getTaskActivityCard(task)
    return card ? getActivityCardDisplayName(card) || '--' : getTaskActivityCardNames(task)
  }
  const publishers = Array.isArray(task?.twitter_visual_rules?.publishers)
    ? task.twitter_visual_rules.publishers
    : []
  return publishers
    .map((item) => String(item || '').trim())
    .filter(Boolean)
    .map((item) => `@${stripPrefix(item, '@')}`)
    .join(', ') || '--'
}

const getTaskActivityPublisherUserId = (task) => {
  const card = getTaskActivityCard(task)
  return String(card?.twitter_user_id || '').trim()
}

const getTaskActivityPushCountText = (task) =>
  isTaskLimitCountMode(task) && getTaskPushLimitCount(task)
    ? getTaskPushedLimitText(task, getTaskActivityPushCount(task))
    : getTaskActivityPushCount(task)

const getTaskMonitorTriggerCountText = (task) =>
  tGlobal('ui.app.text.twitter_monitor_task_card_trigger_count_param0', {
    p0: getTaskActivityMatchedCount(task),
  })

const getTaskContentModeNames = (task) => {
  const contentModes = normalizeContentModes(task?.twitter_content_modes)
  if (!contentModes.length) return tGlobal('ui.app.text.twitter_monitor_content_mode_all')
  return contentModes.map(getContentModeLabel).join(', ')
}

const getTaskContentTypeText = (task) =>
  isActivityTask(task) ? getTaskActivityEventNames(task) : getTaskContentModeNames(task)

const getTaskContentTypeLabelKey = (task) =>
  isActivityTask(task)
    ? 'ui.app.text.twitter_monitor_activity_event_types_label'
    : 'ui.app.text.twitter_monitor_task_content_mode_label'

const getTaskRuleFieldDisplayText = (task, fieldId) => {
  const field = getFilteredControlledRuleField(fieldId)
  if (!field) return '--'
  const rules = task?.twitter_visual_rules && typeof task.twitter_visual_rules === 'object'
    ? task.twitter_visual_rules
    : {}
  if (fieldId === 'languages') {
    const languages = Array.isArray(rules.languages) ? rules.languages : []
    return languages.map(getLanguageLabel).filter(Boolean).join(', ') || '--'
  }
  if (fieldId === 'contentFeatures' || fieldId === 'excludedContentFeatures') {
    const features = Array.isArray(rules[fieldId]) ? rules[fieldId] : []
    return features.map(getContentFeatureLabel).filter(Boolean).join(', ') || '--'
  }
  const values = Array.isArray(rules[fieldId]) ? rules[fieldId] : []
  return values.map((item) => String(item || '').trim()).filter(Boolean).join(', ') || '--'
}

const displayTaskKeywordFields = (fields = []) =>
  fields.map(displayTelegramMonitorKeywordExpression).filter(Boolean)

const getTaskConditionFields = (task) => {
  if (isActivityTask(task)) {
    const filters = task?.twitter_activity_local_filters && typeof task.twitter_activity_local_filters === 'object'
      ? task.twitter_activity_local_filters
      : {}
    if (String(filters.mode || 'off').trim() !== 'on') {
      return [
        {
          id: 'activityKeywordMode',
          labelKey: 'ui.app.text.twitter_monitor_activity_keyword_filter_title',
          value: tGlobal('ui.app.text.telegram_monitor_task_keyword_filter_off'),
        },
      ]
    }
    const globalKeywords = filters.use_global_keywords ? twitterMonitorGlobalKeywords.value : {}
    return [
      {
        id: 'activityLocalBlacklist',
        kind: 'blacklist',
        fields: displayTaskKeywordFields(filters.negative_keywords),
        globalFields: displayTaskKeywordFields(globalKeywords.blacklistKeywords),
      },
      {
        id: 'activityLocalWhitelist',
        kind: 'whitelist',
        fields: displayTaskKeywordFields(filters.keywords),
        globalFields: displayTaskKeywordFields(globalKeywords.whitelistKeywords),
      },
    ]
  }
  return (Array.isArray(task?.twitter_rule_field_ids) ? task.twitter_rule_field_ids : [])
    .map((fieldId) => getFilteredControlledRuleField(fieldId))
    .filter(Boolean)
    .map((field) => ({
      id: field.id,
      labelKey: field.labelKey,
      value: getTaskRuleFieldDisplayText(task, field.id),
    }))
}

const getTaskConditionRows = (task) => {
  const fields = getTaskConditionFields(task)
  const rows = []
  for (let index = 0; index < fields.length; index += 2) {
    rows.push(fields.slice(index, index + 2))
  }
  return rows
}

const getTaskCardSummary = (task) => {
  const activity = isActivityTask(task)
  const showPushLimit = showPushLimitInCostRow(task)
  return {
    accountLabel: getAccountLabel(task.twitter_account_id),
    pushEngineLabel: getTaskPushEngineLabel(task),
    publisher: getTaskPublisherText(task),
    publisherUserId: activity ? getTaskActivityPublisherUserId(task) : '',
    contentTypeLabelKey: getTaskContentTypeLabelKey(task),
    contentType: getTaskContentTypeText(task),
    triggerCountText: activity ? '' : getTaskMonitorTriggerCountText(task),
    showPushLimit,
    countLimit: isTaskLimitCountMode(task),
    pushedLimitText: showPushLimit ? getTaskPushedLimitText(task) : '',
    consumedSubtext: showPushLimit ? getTaskConsumedSubtext(task) : '',
    consumedBudgetText: showPushLimit ? '' : getTaskConsumedBudgetText(task),
    activityPushCountText: activity ? getTaskActivityPushCountText(task) : '',
    activityMatchedCount: activity ? getTaskActivityMatchedCount(task) : '',
    conditionRows: getTaskConditionRows(task),
  }
}

const copyTextToClipboard = async (value) => {
  const text = String(value || '')
  if (!text) return
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text)
    return
  }
  const textarea = document.createElement('textarea')
  textarea.value = text
  textarea.setAttribute('readonly', '')
  textarea.style.position = 'fixed'
  textarea.style.left = '-9999px'
  textarea.style.top = '-9999px'
  document.body.appendChild(textarea)
  textarea.select()
  document.execCommand('copy')
  textarea.remove()
}

const copyTwitterMonitorTaskId = async (task) => {
  if (isOptimisticTwitterMonitorTask(task)) return
  await copyTextToClipboard(getTaskId(task))
}

const setTaskAliasInputRef = (taskId, element) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return
  if (element) taskAliasInputRefs.set(normalizedTaskId, element)
  else taskAliasInputRefs.delete(normalizedTaskId)
}

const emitTasksChange = () => {
  emit('tasks-change', {
    tasks: tasks.value,
    groups: taskGroups.value,
    defaultGroupId: defaultGroupId.value,
  })
}

const hasTaskSnapshotField = (snapshot, field) =>
  Object.prototype.hasOwnProperty.call(snapshot || {}, field)

const normalizeTwitterMonitorTaskSignatureList = (items) =>
  (Array.isArray(items) ? items : [])
    .map((item) => String(item || '').trim())
    .filter(Boolean)
    .sort()

const normalizeTwitterMonitorTaskSignatureObject = (value) => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return {}
  return Object.keys(value)
    .sort()
    .reduce((next, key) => {
      const item = value[key]
      if (Array.isArray(item)) {
        next[key] = normalizeTwitterMonitorTaskSignatureList(item)
      } else if (item && typeof item === 'object') {
        next[key] = normalizeTwitterMonitorTaskSignatureObject(item)
      } else if (typeof item === 'number') {
        next[key] = Number.isFinite(item) ? item : 0
      } else if (typeof item === 'boolean') {
        next[key] = item
      } else {
        next[key] = String(item || '').trim()
      }
      return next
    }, {})
}

const buildTwitterMonitorTaskSignature = (payload = {}) =>
  JSON.stringify({
    twitterPushEngine: String(payload.twitterPushEngine || '').trim(),
    twitterAccountId: String(payload.twitterAccountId || '').trim(),
    twitterContentModes: normalizeTwitterMonitorTaskSignatureList(payload.twitterContentModes),
    twitterVisualRules: normalizeTwitterMonitorTaskSignatureObject(payload.twitterVisualRules),
    twitterRulePreview: String(payload.twitterRulePreview || '').trim(),
    twitterRuleFieldIds: normalizeTwitterMonitorTaskSignatureList(payload.twitterRuleFieldIds),
    twitterActivityEventTypes: normalizeTwitterMonitorTaskSignatureList(payload.twitterActivityEventTypes),
    twitterActivityCardIds: normalizeTwitterMonitorTaskSignatureList(payload.twitterActivityCardIds),
    twitterActivityUserIds: normalizeTwitterMonitorTaskSignatureList(payload.twitterActivityUserIds),
    twitterActivityLocalFilters: normalizeTwitterMonitorTaskSignatureObject(payload.twitterActivityLocalFilters),
    twitterActivityPostFilter: normalizeTwitterMonitorTaskSignatureObject(payload.twitterActivityPostFilter),
    twitterActivityRulePreview: String(payload.twitterActivityRulePreview || '').trim(),
    notification: normalizeTwitterMonitorTaskSignatureObject(payload.notification),
    twitterEnableMedia: Boolean(payload.twitterEnableMedia),
    twitterTaskLimitMode: String(payload.twitterTaskLimitMode || 'amount').trim() || 'amount',
    twitterTaskBudgetAmount: Number(payload.twitterTaskBudgetAmount || 0) || 0,
    twitterTaskPushLimitCount: Number(payload.twitterTaskPushLimitCount || 0) || 0,
  })

const buildTwitterMonitorTaskSignatureFromTask = (task) =>
  buildTwitterMonitorTaskSignature({
    twitterPushEngine: task?.twitter_push_engine,
    twitterAccountId: task?.twitter_account_id,
    twitterContentModes: task?.twitter_content_modes,
    twitterVisualRules: task?.twitter_visual_rules,
    twitterRulePreview: task?.twitter_rule_preview,
    twitterRuleFieldIds: task?.twitter_rule_field_ids,
    twitterActivityEventTypes: task?.twitter_activity_event_types,
    twitterActivityCardIds: task?.twitter_activity_card_ids,
    twitterActivityUserIds: task?.twitter_activity_user_ids,
    twitterActivityLocalFilters: task?.twitter_activity_local_filters,
    twitterActivityPostFilter: task?.twitter_activity_post_filter,
    twitterActivityRulePreview: task?.twitter_activity_rule_preview,
    notification: task?.notification,
    twitterEnableMedia: task?.twitter_enable_media,
    twitterTaskLimitMode: task?.twitter_task_limit_mode,
    twitterTaskBudgetAmount: task?.twitter_task_budget_amount,
    twitterTaskPushLimitCount: task?.twitter_task_push_limit_count,
  })

const buildOptimisticTwitterMonitorTask = (tempTaskId, payload) => {
  const taskLimitMode = normalizeTwitterMonitorTaskLimitMode(payload.twitterTaskLimitMode)
  return {
    twitter_monitor_task_id: tempTaskId,
    twitter_task_alias: '',
    twitter_account_id: String(payload.twitterAccountId || '').trim(),
    twitter_task_group_id: getCurrentTwitterMonitorTaskGroupId(),
    twitter_push_engine: String(payload.twitterPushEngine || 'filtered_stream').trim() || 'filtered_stream',
    twitter_content_modes: normalizeTwitterMonitorTaskSignatureList(payload.twitterContentModes),
    twitter_visual_rules: normalizeTwitterMonitorTaskSignatureObject(payload.twitterVisualRules),
    twitter_rule_preview: String(payload.twitterRulePreview || '').trim(),
    twitter_activity_event_types: normalizeTwitterMonitorTaskSignatureList(payload.twitterActivityEventTypes),
    twitter_activity_card_ids: normalizeTwitterMonitorTaskSignatureList(payload.twitterActivityCardIds),
    twitter_activity_user_ids: normalizeTwitterMonitorTaskSignatureList(payload.twitterActivityUserIds),
    twitter_activity_local_filters: normalizeTwitterMonitorTaskSignatureObject(payload.twitterActivityLocalFilters),
    twitter_activity_post_filter: normalizeTwitterMonitorTaskSignatureObject(payload.twitterActivityPostFilter),
    twitter_activity_rule_preview: String(payload.twitterActivityRulePreview || '').trim(),
    notification: payload.notification,
    twitter_enable_media: Boolean(payload.twitterEnableMedia),
    twitter_task_limit_mode: taskLimitMode,
    twitter_task_budget_amount: taskLimitMode === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
      ? 0
      : Number(payload.twitterTaskBudgetAmount || 0) || 0,
    twitter_task_consumed_amount: 0,
    twitter_task_push_limit_count: taskLimitMode === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT
      ? Number(payload.twitterTaskPushLimitCount || 0) || 0
      : 0,
    twitter_task_push_count: 0,
    twitter_task_limit_paused: false,
    twitter_task_limit_pause_mode: '',
    twitter_activity_event_push_count: 0,
    twitter_rule_field_ids: normalizeTwitterMonitorTaskSignatureList(payload.twitterRuleFieldIds),
    twitter_trigger_count: 0,
    enabled: true,
    status: 'LOADING',
    creation_time: new Date().toISOString(),
    is_optimistic: true,
    _is_frontend_optimistic_task: true,
    _optimistic_signature: buildTwitterMonitorTaskSignature(payload),
    _ui_key: tempTaskId,
  }
}

const insertOptimisticTwitterMonitorTask = (task) => {
  const tempTaskId = getTaskId(task)
  if (!tempTaskId) return
  const targetGroupId = String(task.twitter_task_group_id || getCurrentTwitterMonitorTaskGroupId()).trim()
  tasks.value = [task, ...tasks.value.filter((item) => getTaskId(item) !== tempTaskId)]
  if (targetGroupId) {
    taskGroups.value = taskGroups.value.map((group) => {
      if (String(group?.id || '').trim() !== targetGroupId) return group
      return {
        ...group,
        collapsed: false,
        taskIds: [tempTaskId, ...group.taskIds.filter((taskId) => taskId !== tempTaskId)],
      }
    })
  }
  emitTasksChange()
}

const mergeOptimisticTwitterMonitorTasksIntoSnapshot = (snapshot) => {
  const optimisticTasks = tasks.value.filter((task) =>
    Boolean(task?.is_optimistic || task?._is_frontend_optimistic_task),
  )
  if (!optimisticTasks.length || !Array.isArray(snapshot?.tasks) || !Array.isArray(snapshot?.groups)) return snapshot
  const optimisticTaskIds = new Set(optimisticTasks.map(getTaskId).filter(Boolean))
  const optimisticTasksBySignature = new Map()
  optimisticTasks.forEach((task) => {
    const signature = String(task?._optimistic_signature || buildTwitterMonitorTaskSignatureFromTask(task))
    const queue = optimisticTasksBySignature.get(signature) || []
    queue.push(task)
    optimisticTasksBySignature.set(signature, queue)
  })
  const matchedOptimisticTaskIds = new Set()
  const snapshotTasks = snapshot.tasks.map((task) => {
    const signature = buildTwitterMonitorTaskSignatureFromTask(task)
    const queue = optimisticTasksBySignature.get(signature) || []
    const optimisticTask = queue.shift()
    if (!optimisticTask) return task
    const optimisticTaskId = getTaskId(optimisticTask)
    if (optimisticTaskId) matchedOptimisticTaskIds.add(optimisticTaskId)
    return {
      ...task,
      _ui_key: optimisticTask?._ui_key || optimisticTaskId || getTaskId(task),
    }
  })
  const remainingOptimisticTasks = optimisticTasks.filter((task) => !matchedOptimisticTaskIds.has(getTaskId(task)))
  const nextTasks = [...remainingOptimisticTasks, ...snapshotTasks]
  const nextGroups = snapshot.groups.map((group) => {
    const currentGroup = taskGroups.value.find((item) => item.id === group.id)
    const currentGroupOptimisticIds = (currentGroup?.taskIds || []).filter(
      (taskId) => optimisticTaskIds.has(taskId) && !matchedOptimisticTaskIds.has(taskId),
    )
    const snapshotOptimisticIds = remainingOptimisticTasks
      .filter((task) => String(task.twitter_task_group_id || '').trim() === String(group.id || '').trim())
      .map(getTaskId)
      .filter(Boolean)
    const optimisticIds = [...new Set([...currentGroupOptimisticIds, ...snapshotOptimisticIds])]
    if (!optimisticIds.length) {
      const hasMatchedOptimisticTask = (currentGroup?.taskIds || []).some((taskId) =>
        matchedOptimisticTaskIds.has(taskId),
      )
      return hasMatchedOptimisticTask ? { ...group, collapsed: false } : group
    }
    return {
      ...group,
      collapsed: false,
      taskIds: [...optimisticIds, ...group.taskIds.filter((taskId) => !optimisticTaskIds.has(taskId))],
    }
  })
  return {
    ...snapshot,
    tasks: nextTasks,
    groups: nextGroups,
  }
}

const resolveOptimisticTwitterMonitorTask = (tempTaskId, task) => {
  const realTaskId = getTaskId(task)
  if (!tempTaskId || !realTaskId) return
  const tempTask = tasks.value.find((item) => getTaskId(item) === tempTaskId)
  const targetGroupId = String(
    task?.twitter_task_group_id || tempTask?.twitter_task_group_id || getCurrentTwitterMonitorTaskGroupId(),
  ).trim()
  if (!tempTask) {
    const existingRealTask = tasks.value.find((item) => getTaskId(item) === realTaskId)
    if (existingRealTask) {
      tasks.value = tasks.value.map((item) =>
        getTaskId(item) === realTaskId
          ? { ...task, _ui_key: existingRealTask._ui_key || realTaskId }
          : item,
      )
    } else {
      tasks.value = [{ ...task, _ui_key: realTaskId }, ...tasks.value]
    }
  } else {
    const resolvedTask = {
      ...task,
      _ui_key: tempTask._ui_key || tempTaskId,
    }
    tasks.value = tasks.value.reduce((nextTasks, item) => {
      const itemTaskId = getTaskId(item)
      if (itemTaskId === tempTaskId) {
        nextTasks.push(resolvedTask)
      } else if (itemTaskId !== realTaskId) {
        nextTasks.push(item)
      }
      return nextTasks
    }, [])
  }
  taskGroups.value = taskGroups.value.map((group) => {
    const nextTaskIds = []
    group.taskIds.forEach((taskId) => {
      const nextTaskId = taskId === tempTaskId ? realTaskId : taskId
      if (!nextTaskIds.includes(nextTaskId)) nextTaskIds.push(nextTaskId)
    })
    if (String(group.id || '').trim() === targetGroupId && !nextTaskIds.includes(realTaskId)) {
      nextTaskIds.unshift(realTaskId)
    }
    return { ...group, taskIds: nextTaskIds }
  })
  emitTasksChange()
}

const replaceTwitterMonitorTask = (updatedTask) => {
  const taskId = getTaskId(updatedTask)
  if (!taskId) return false
  let replaced = false
  tasks.value = tasks.value.map((task) => {
    if (getTaskId(task) !== taskId) return task
    replaced = true
    return {
      ...updatedTask,
      _ui_key: task._ui_key || taskId,
    }
  })
  if (replaced) emitTasksChange()
  return replaced
}

const removeLocalTwitterMonitorTask = (taskId) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return false
  const hadTask = tasks.value.some((task) => getTaskId(task) === normalizedTaskId)
  const hadGroupTask = taskGroups.value.some((group) => group.taskIds.includes(normalizedTaskId))
  if (!hadTask && !hadGroupTask) return false
  tasks.value = tasks.value.filter((task) => getTaskId(task) !== normalizedTaskId)
  taskGroups.value = taskGroups.value.map((group) => ({
    ...group,
    taskIds: group.taskIds.filter((taskId) => taskId !== normalizedTaskId),
  }))
  if (editingTaskId.value === normalizedTaskId) cancelEditTaskAlias()
  if (settingsTaskId.value === normalizedTaskId) {
    settingsTaskId.value = ''
    settingsBudgetDraft.value = ''
  }
  emitTasksChange()
  return true
}

const isTwitterMonitorTaskToggling = (task) => {
  const taskId = getTaskId(task)
  return Boolean(taskId && togglingTaskIds.value.has(taskId))
}

const setTwitterMonitorTaskToggling = (taskId, toggling) => {
  const nextIds = new Set(togglingTaskIds.value)
  if (toggling) {
    nextIds.add(taskId)
  } else {
    nextIds.delete(taskId)
  }
  togglingTaskIds.value = nextIds
}

const applyTaskSnapshot = (snapshot) => {
  const nextSnapshot = mergeOptimisticTwitterMonitorTasksIntoSnapshot(snapshot)
  if (hasTaskSnapshotField(nextSnapshot, 'remoteStopPending')) {
    remoteStopPending.value = nextSnapshot.remoteStopPending
  }
  let changed = false
  if (hasTaskSnapshotField(nextSnapshot, 'tasks')) {
    tasks.value = Array.isArray(nextSnapshot.tasks) ? nextSnapshot.tasks : []
    changed = true
  }
  if (hasTaskSnapshotField(nextSnapshot, 'groups')) {
    taskGroups.value = Array.isArray(nextSnapshot.groups) ? nextSnapshot.groups : []
    changed = true
  }
  if (hasTaskSnapshotField(nextSnapshot, 'defaultGroupId')) {
    defaultGroupId.value = String(nextSnapshot.defaultGroupId || '').trim()
    changed = true
  }
  if (hasTaskSnapshotField(nextSnapshot, 'globalKeywords')) {
    twitterMonitorGlobalKeywords.value = normalizeTwitterMonitorGlobalKeywords(nextSnapshot.globalKeywords)
  }
  if (changed) emitTasksChange()
}

const refreshTasks = async ({ showLoading = true, requirePollingActive = false } = {}) => {
  if (taskPollingRequestActive) return
  taskPollingRequestActive = true
  if (showLoading) loading.value = true
  try {
    const snapshot = await fetchTwitterMonitorTasks()
    if (requirePollingActive && !taskPollingActive) return
    applyTaskSnapshot(snapshot)
  } finally {
    taskPollingRequestActive = false
    if (showLoading) loading.value = false
  }
}

const runTwitterMonitorTaskPollingTick = () => {
  return refreshTasks({ showLoading: false, requirePollingActive: true }).catch(() => {})
}

const stopTwitterMonitorTaskPolling = () => {
  if (taskPollingTimer) {
    clearInterval(taskPollingTimer)
    taskPollingTimer = null
  }
  taskPollingActive = false
}

const startTwitterMonitorTaskPolling = () => {
  if (taskPollingActive) return
  taskPollingActive = true
  const initialization = runTwitterMonitorTaskPollingTick()
  taskPollingTimer = setInterval(
    runTwitterMonitorTaskPollingTick,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.TWITTER_MONITOR_DATA),
  )
  return initialization
}

const restartTwitterMonitorTaskPolling = () => {
  if (!taskPollingActive) return
  stopTwitterMonitorTaskPolling()
  startTwitterMonitorTaskPolling()
}

const handleTwitterMonitorTaskPollingSettingsUpdated = (event) => {
  const changedKeys = Array.isArray(event?.detail?.changedKeys) ? event.detail.changedKeys : []
  if (changedKeys.length && !changedKeys.includes(FRONTEND_POLLING_KEYS.TWITTER_MONITOR_DATA)) return
  restartTwitterMonitorTaskPolling()
}

const resetTaskForm = () => {
  filteredContentModeSelect.value?.close()
  form.notification = readSocialMonitorNotification('twitter')
  form.activityImageDownload = true
  form.activityPostMediaDownload = false
  activityPostFilter.value = { ...activityPostFilter.value, identity_value: '' }
  activityDeletedPostId.value = ''
  selectAllContentModes()
  form.publisher = readDefaultFilteredPublisher()
  form.recipients = ''
  form.retweetsOf = ''
  form.urls = ''
  form.mentions = ''
  form.keywords = ''
  form.hashtags = ''
  form.cashtags = ''
  selectAllLanguages()
  form.conversationIds = ''
  form.replyToTweetIds = ''
  form.retweetTweetIds = ''
  form.excludes = ''
  form.contentFeatures = []
  form.excludedContentFeatures = []
  selectAllActivityEvents()
  form.activityCardId = readDefaultActivityCardId()
  syncDefaultActivityCardSelection()
  form.activityKeywordEnabled = readDefaultActivityKeywordFilterEnabled()
  activityBlacklistKeywordRows.value = []
  activityWhitelistKeywordRows.value = []
  setTaskBudgetDraft('')
}

const joinTaskRuleDraftValues = (values) =>
  (Array.isArray(values) ? values : [])
    .map((item) => String(item || '').trim())
    .filter(Boolean)
    .join('\n')

const copyTaskToForm = async (task) => {
  filteredContentModeSelect.value?.close()
  const pushEngine = isActivityTask(task) ? PUSH_ENGINE_X_ACTIVITY_API : PUSH_ENGINE_FILTERED_STREAM
  form.pushEngine = pushEngine
  await nextTick()
  form.notification = { ...readSocialMonitorNotification(), ...task.notification }
  if (pushEngine === PUSH_ENGINE_FILTERED_STREAM) form.mediaDownload = Boolean(task?.twitter_enable_media)
  form.taskLimitMode = getTaskLimitMode(task)
  writeTwitterMonitorTaskLimitMode(pushEngine, form.taskLimitMode)
  setTaskBudgetDraft(
    formatTaskLimitInputValue(
      isTaskLimitCountMode(task) ? task?.twitter_task_push_limit_count : task?.twitter_task_budget_amount,
      form.taskLimitMode,
    ),
  )
  const copiedRuleFieldIds = pushEngine === PUSH_ENGINE_FILTERED_STREAM
    ? normalizePinnedRuleFieldIds(task?.twitter_rule_field_ids)
    : []
  const copiedRuleFieldIdSet = new Set(copiedRuleFieldIds)
  if (pushEngine === PUSH_ENGINE_X_ACTIVITY_API) {
    selectAllContentModes()
    form.publisher = ''
    TWITTER_MONITOR_OPERATOR_TEXTAREA_MODELS.forEach((model) => {
      form[model] = ''
    })
    selectAllLanguages()
    form.contentFeatures = []
    form.excludedContentFeatures = []
    const eventTypes = (Array.isArray(task?.twitter_activity_event_types) ? task.twitter_activity_event_types : [])
      .map((item) => String(item || '').trim())
      .filter((eventType) => activityEventLabelKeyMap.has(eventType))
    form.activityEventSelectionMode = 'selected'
    form.activityEventTypes = eventTypes[0] ? [eventTypes[0]] : []
    activityPostFilter.value = normalizeTwitterActivityPostFilter(task.twitter_activity_post_filter)
    form.activityImageDownload = true
    form.activityPostMediaDownload = false
    if (canActivityEventUseMediaDownload.value) {
      form[activityMediaDownloadField.value] = Boolean(task.twitter_enable_media)
    }
    const activityCardIds = Array.isArray(task?.twitter_activity_card_ids) ? task.twitter_activity_card_ids : []
    form.activityCardId = String(activityCardIds[0] || '').trim()
    writeDefaultActivityCardId(form.activityCardId)
    const filters = task?.twitter_activity_local_filters && typeof task.twitter_activity_local_filters === 'object'
      ? task.twitter_activity_local_filters
      : {}
    form.activityKeywordEnabled = String(filters.mode || 'off').trim() === 'on'
    activityDeletedPostId.value = filters.deleted_post_id || ''
    syncActivityKeywordRowsFromFilters(filters)
    copyTaskRuleFieldLayoutToForm(copiedRuleFieldIds)
    return
  }
  selectAllActivityEvents()
  form.activityCardId = readDefaultActivityCardId()
  syncDefaultActivityCardSelection()
  form.activityKeywordEnabled = readDefaultActivityKeywordFilterEnabled()
  activityBlacklistKeywordRows.value = []
  activityWhitelistKeywordRows.value = []
  const contentModes = normalizeContentModes(task?.twitter_content_modes)
  form.contentModeMatchMode = contentModes.length ? 'selected' : 'all'
  form.contentModes = contentModes
  const rules = task?.twitter_visual_rules && typeof task.twitter_visual_rules === 'object'
    ? task.twitter_visual_rules
    : {}
  const publishers = Array.isArray(rules.publishers) ? rules.publishers : []
  form.publisher = publishers.length ? stripPrefix(publishers[0], '@') : ''
  writeDefaultFilteredPublisher(form.publisher)
  TWITTER_MONITOR_OPERATOR_TEXTAREA_MODELS.forEach((model) => {
    form[model] = copiedRuleFieldIdSet.has(model) ? joinTaskRuleDraftValues(rules[model]) : ''
  })
  if (copiedRuleFieldIdSet.has('languages')) {
    const languages = normalizeLanguages(rules.languages)
    form.languageMatchMode = languages.length ? 'selected' : 'all'
    form.languages = languages
  } else {
    selectAllLanguages()
  }
  const contentFeatures = Array.isArray(rules.contentFeatures) ? rules.contentFeatures : []
  const excludedContentFeatures = Array.isArray(rules.excludedContentFeatures) ? rules.excludedContentFeatures : []
  form.contentFeatures = copiedRuleFieldIdSet.has('contentFeatures')
    ? contentFeatureIds.filter((featureId) => contentFeatures.includes(featureId))
    : []
  form.excludedContentFeatures = copiedRuleFieldIdSet.has('excludedContentFeatures')
    ? contentFeatureIds.filter((featureId) => excludedContentFeatures.includes(featureId))
    : []
  copyTaskRuleFieldLayoutToForm(copiedRuleFieldIds)
  await syncTwitterMonitorOperatorTextareaHeight()
}

const buildTwitterMonitorTaskPayload = () => {
  const commonPayload = {
    twitterPushEngine: form.pushEngine,
    twitterAccountId: props.selectedAccountId,
    notification: { ...form.notification },
    twitterEnableMedia: effectiveTaskMediaDownload.value,
    twitterTaskLimitMode: normalizeTwitterMonitorTaskLimitMode(form.taskLimitMode),
  }
  if (commonPayload.twitterTaskLimitMode === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT) {
    commonPayload.twitterTaskPushLimitCount = parseTaskPushLimitCount(form.taskBudget) ?? 0
  } else {
    commonPayload.twitterTaskBudgetAmount = createBudgetLocked.value ? 0 : (parseBudgetAmount(form.taskBudget) ?? 0)
  }
  return form.pushEngine === PUSH_ENGINE_X_ACTIVITY_API
    ? {
        ...commonPayload,
        twitterActivityEventTypes: selectedActivityEventTypes.value,
        twitterActivityCardIds: selectedActivityCards.value.map((card) => card.twitter_card_id),
        twitterActivityUserIds: selectedActivityUserIds.value,
        twitterActivityLocalFilters: activityLocalFilters.value,
        twitterActivityPostFilter: isActivityPostCreate.value
          ? normalizeTwitterActivityPostFilter(activityPostFilter.value)
          : {},
        twitterActivityRulePreview: activityRulePreview.value,
      }
    : {
        ...commonPayload,
        twitterContentModes: form.contentModeMatchMode === 'all' ? [] : selectedContentModes.value,
        twitterVisualRules: visualRules.value,
        twitterRulePreview: rulePreview.value,
        twitterRuleFieldIds: selectedTaskRuleFieldIds.value,
      }
}

const submitTwitterMonitorTaskCreation = async (tempTaskId, payload) => {
  try {
    const createdTask = await createTwitterMonitorTask(payload)
    resolveOptimisticTwitterMonitorTask(tempTaskId, createdTask)
  } catch (error) {
    removeLocalTwitterMonitorTask(tempTaskId)
    showTwitterMonitorTaskError(error)
    refreshTasks().catch(() => {})
  }
}

const handleCreateTask = async () => {
  if (!props.selectedAccountId) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_account_required'))
    return
  }
  if (!isKnownPushEngineSelected.value) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_push_engine_required'))
    return
  }
  if (form.pushEngine === PUSH_ENGINE_FILTERED_STREAM && !hasSelectedFilteredContentMode.value) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_content_mode_required'))
    return
  }
  if (form.pushEngine === PUSH_ENGINE_FILTERED_STREAM && !hasFilteredPublisher.value) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_publisher_required'))
    return
  }
  if (form.pushEngine === PUSH_ENGINE_X_ACTIVITY_API && !selectedActivityEventTypes.value.length) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_activity_event_type_required'))
    return
  }
  if (form.pushEngine === PUSH_ENGINE_X_ACTIVITY_API && !selectedActivityCards.value.length) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_activity_card_required'))
    return
  }
  if (form.pushEngine === PUSH_ENGINE_X_ACTIVITY_API && activityKeywordFilterMissingSubmittedFields.value) {
    window.alert(tGlobal('ui.app.text.telegram_monitor_task_keyword_missing_alert'))
    return
  }
  if (showActivityDeletedPostId.value && !validDeletedPostId(activityDeletedPostId.value)) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_activity_deleted_post_id_invalid'))
    return
  }
  if (isActivityPushEngineSelected.value && isActivityPostCreate.value
    && !isTwitterActivityPostIdentityValid(activityPostFilter.value)) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_activity_post_filter_identity_invalid'))
    return
  }
  if (form.pushEngine !== PUSH_ENGINE_X_ACTIVITY_API && !rulePreview.value) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_rule_required'))
    return
  }
  if (form.pushEngine !== PUSH_ENGINE_X_ACTIVITY_API && !hasStandaloneFilteredRule.value) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_standalone_rule_required'))
    return
  }
  if (form.pushEngine !== PUSH_ENGINE_X_ACTIVITY_API && filteredRuleValidationMessageKey.value) {
    window.alert(tGlobal(filteredRuleValidationMessageKey.value))
    return
  }
  if (form.pushEngine !== PUSH_ENGINE_X_ACTIVITY_API && showFilteredContentModeNoIntersectionAlert()) {
    return
  }
  if (form.pushEngine === PUSH_ENGINE_X_ACTIVITY_API) {
    writeDefaultActivityCardId(form.activityCardId)
  } else {
    writeDefaultFilteredPublisher(form.publisher)
  }
  if (!getCurrentTwitterMonitorTaskGroupId()) return
  saving.value = true
  try {
    const payload = buildTwitterMonitorTaskPayload()
    void requestSocialMonitorNotificationPermission(payload.notification)?.catch(() => {})
    const tempTaskId = `twitter_monitor_task_pending_${Date.now()}_${++optimisticTwitterMonitorTaskSeq}`
    insertOptimisticTwitterMonitorTask(buildOptimisticTwitterMonitorTask(tempTaskId, payload))
    resetTaskForm()
    void submitTwitterMonitorTaskCreation(tempTaskId, payload)
  } catch (error) {
    showTwitterMonitorTaskError(error)
  } finally {
    saving.value = false
  }
}

const handleToggleTask = async (task) => {
  const taskId = String(task?.twitter_monitor_task_id || '').trim()
  if (!taskId || isOptimisticTwitterMonitorTask(task)) return
  if (isTwitterMonitorTaskToggling(task)) return
  if (isTaskStartBlocked(task)) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_limit_must_exceed_current_usage'))
    return
  }
  setTwitterMonitorTaskToggling(taskId, true)
  try {
    const updatedTask = await updateTwitterMonitorTask(taskId, { enabled: task.enabled === false })
    if (!replaceTwitterMonitorTask(updatedTask)) await refreshTasks({ showLoading: false })
  } catch (error) {
    showTwitterMonitorTaskError(error)
  } finally {
    setTwitterMonitorTaskToggling(taskId, false)
  }
}

const submitTwitterMonitorTaskDeletion = async (taskId) => {
  try {
    await deleteTwitterMonitorTask(taskId)
  } catch (error) {
    showTwitterMonitorTaskError(error)
    refreshTasks().catch(() => {})
  }
}

const handleDeleteTask = async (task) => {
  const taskId = String(task?.twitter_monitor_task_id || '').trim()
  if (!taskId || isOptimisticTwitterMonitorTask(task)) return
  if (!window.confirm(tGlobal('ui.app.text.twitter_monitor_task_delete_confirm'))) return
  removeLocalTwitterMonitorTask(taskId)
  void submitTwitterMonitorTaskDeletion(taskId)
}

const handleCreateGroup = async () => {
  applyTaskSnapshot(await createTwitterMonitorTaskGroup())
}

const startEditGroup = (group) => {
  if (!group?.id || group.readonly) return
  editingGroupId.value = group.id
  editingGroupTitle.value = group.title || ''
}

const cancelEditGroup = () => {
  editingGroupId.value = ''
  editingGroupTitle.value = ''
}

const getTaskGroupTitleKey = (title) => {
  const text = String(title || '').trim()
  const match = text.match(/^任务组\s*(\d+)$/)
  return match ? `任务组${Number.parseInt(match[1], 10)}` : text
}

const hasDuplicateTaskGroupTitle = (title, groupId) => {
  const titleKey = getTaskGroupTitleKey(title)
  if (!titleKey) return false
  return taskGroups.value.some((group) =>
    group.id !== groupId && getTaskGroupTitleKey(group.title) === titleKey,
  )
}

const saveGroupTitle = async (group) => {
  if (!group?.id || group.readonly || editingGroupId.value !== group.id) return
  const title = String(editingGroupTitle.value || '').trim()
  if (!title || title === group.title) {
    cancelEditGroup()
    return
  }
  if (hasDuplicateTaskGroupTitle(title, group.id)) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_group_duplicate_name_alert'))
    return
  }
  cancelEditGroup()
  applyTaskSnapshot(await updateTwitterMonitorTaskGroup(group.id, { twitterTaskGroupTitle: title }))
}

const startEditTaskAlias = async (task) => {
  const taskId = getTaskId(task)
  if (!taskId || isOptimisticTwitterMonitorTask(task)) return
  editingTaskId.value = taskId
  editingTaskAlias.value = String(task?.twitter_task_alias || '').trim()
  await nextTick()
  taskAliasInputRefs.get(taskId)?.focus?.()
  taskAliasInputRefs.get(taskId)?.select?.()
}

const cancelEditTaskAlias = () => {
  editingTaskId.value = ''
  editingTaskAlias.value = ''
}

const saveTaskAlias = async (task, aliasValue = editingTaskAlias.value) => {
  const taskId = getTaskId(task)
  if (!taskId || editingTaskId.value !== taskId || isOptimisticTwitterMonitorTask(task)) return
  const alias = String(aliasValue || '').trim()
  cancelEditTaskAlias()
  if (alias === String(task.twitter_task_alias || '').trim()) return
  await updateTwitterMonitorTask(taskId, { twitterTaskAlias: alias })
  await refreshTasks()
}

const openTaskSettings = (task) => {
  const taskId = getTaskId(task)
  if (!taskId || settingsSaving.value || isOptimisticTwitterMonitorTask(task)) return
  settingsTaskId.value = taskId
  settingsMediaDownload.value = settingsActivityMediaDownloadAllowed.value && Boolean(task?.twitter_enable_media)
  settingsBudgetDraft.value = formatTaskLimitInputValue(
    isTaskLimitCountMode(task) ? task?.twitter_task_push_limit_count : task?.twitter_task_budget_amount,
    getTaskLimitMode(task),
  )
  const filters = task?.twitter_activity_local_filters && typeof task.twitter_activity_local_filters === 'object'
    ? task.twitter_activity_local_filters
    : {}
  settingsActivityKeywordEnabled.value = String(filters.mode || 'off').trim() === 'on'
  settingsDeletedPostId.value = filters.deleted_post_id || ''
  settingsActivityKeywordTexts.blacklist = buildActivityKeywordTextFromFields(
    filters.blacklist_text,
    filters.negative_keywords,
  )
  settingsActivityKeywordTexts.whitelist = buildActivityKeywordTextFromFields(
    filters.whitelist_text,
    filters.keywords,
  )
  settingsActivityUseGlobalKeywords.value = Boolean(filters.use_global_keywords ?? true)
  syncSettingsActivityKeywordTextareaHeight()
}

const closeTaskSettings = () => {
  if (settingsSaving.value) return
  settingsTaskId.value = ''
  settingsBudgetDraft.value = ''
}

const saveTaskSettings = async () => {
  const taskId = settingsTaskId.value
  if (!taskId || settingsSaving.value) return
  if (settingsActivityKeywordActive.value && !keywordTextIsValid(settingsActivityKeywordTexts.blacklist, settingsActivityKeywordTexts.whitelist)) return
  const task = getSettingsTask()
  if (showSettingsDeletedPostId.value && !validDeletedPostId(settingsDeletedPostId.value)) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_activity_deleted_post_id_invalid'))
    return
  }
  const limitMode = getTaskLimitMode(task)
  const budgetLocked = isTaskBudgetLocked(task)
  const limitValue = budgetLocked ? 0 : parseTaskLimitDraftValue(settingsBudgetDraft.value, limitMode)
  if (limitMode === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT) {
    const pushedCount = getTaskPushCount(task)
    if ((isTaskLimitReached(task) && limitValue === null) || (limitValue !== null && limitValue <= pushedCount)) {
      window.alert(tGlobal('ui.app.text.twitter_monitor_task_settings_count_min_alert', {
        count: pushedCount,
      }))
      return
    }
  } else if (!budgetLocked) {
    const consumedAmount = getTaskConsumedAmount(task)
    if ((isTaskLimitReached(task) && limitValue === null) || (limitValue !== null && limitValue <= consumedAmount)) {
      window.alert(tGlobal('ui.app.text.twitter_monitor_task_settings_budget_min_alert', {
        amount: formatTaskCurrencyAmount(consumedAmount, 3),
      }))
      return
    }
  }
  settingsSaving.value = true
  try {
    const payload = {
      twitterTaskLimitMode: limitMode,
    }
    if (limitMode === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT) {
      payload.twitterTaskPushLimitCount = limitValue ?? 0
    } else {
      payload.twitterTaskBudgetAmount = limitValue ?? 0
    }
    if (isActivityTask(task)) {
      payload.twitterEnableMedia = settingsActivityMediaDownloadAllowed.value && settingsMediaDownload.value
      const blacklistFields = flattenTelegramMonitorKeywordRows(
        parseTelegramMonitorKeywordText(settingsActivityKeywordTexts.blacklist),
      )
      const whitelistFields = flattenTelegramMonitorKeywordRows(
        parseTelegramMonitorKeywordText(settingsActivityKeywordTexts.whitelist),
      )
      payload.twitterActivityLocalFilters = {
        mode: settingsActivityKeywordActive.value ? 'on' : 'off',
        blacklistText: settingsActivityKeywordActive.value ? settingsActivityKeywordTexts.blacklist : '',
        whitelistText: settingsActivityKeywordActive.value ? settingsActivityKeywordTexts.whitelist : '',
        negativeKeywords: settingsActivityKeywordActive.value ? blacklistFields : [],
        keywords: settingsActivityKeywordActive.value ? whitelistFields : [],
        useGlobalKeywords: settingsActivityUseGlobalKeywords.value,
        ...(showSettingsDeletedPostId.value && settingsDeletedPostId.value
          ? { deleted_post_id: settingsDeletedPostId.value }
          : {}),
      }
    }
    await updateTwitterMonitorTask(taskId, payload)
    settingsTaskId.value = ''
    settingsBudgetDraft.value = ''
    await refreshTasks()
  } catch (error) {
    showTwitterMonitorTaskError(error)
  } finally {
    settingsSaving.value = false
  }
}

const handleSetDefaultGroup = async (group) => {
  if (!group?.id || group.readonly || group.id === defaultGroupId.value) return
  applyTaskSnapshot(await updateTwitterMonitorTaskGroup(group.id, { default: true }))
}

const handleDeleteGroup = async (group) => {
  if (!group?.id || group.readonly) return
  if (group.id === defaultGroupId.value) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_group_default_delete_blocked'))
    return
  }
  if (!window.confirm(tGlobal('ui.app.text.twitter_monitor_task_group_delete_confirm'))) return
  applyTaskSnapshot(await deleteTwitterMonitorTaskGroup(group.id))
}

const toggleGroupCollapsed = async (group) => {
  if (!group?.id || group.readonly) return
  applyTaskSnapshot(await updateTwitterMonitorTaskGroup(group.id, { twitterTaskGroupCollapsed: !isGroupCollapsed(group) }))
  clearGroupExpansion(group.id)
}

const persistCurrentGroupLayout = async () => {
  applyTaskSnapshot(await saveTwitterMonitorTaskGroupLayout({
    groups: taskGroups.value,
    defaultGroupId: defaultGroupId.value,
  }))
}

const saveTaskLayoutOptimistically = async (nextGroups, nextDefaultGroupId = defaultGroupId.value) => {
  const previousGroups = taskGroups.value
  const previousDefaultGroupId = defaultGroupId.value
  taskGroups.value = nextGroups
  defaultGroupId.value = nextDefaultGroupId
  try {
    await persistCurrentGroupLayout()
  } catch (error) {
    taskGroups.value = previousGroups
    defaultGroupId.value = previousDefaultGroupId
    throw error
  }
}

const moveTaskToGroup = async ({ taskId, targetGroupId, targetTaskId = '', placement = 'after' }) => {
  const sourceGroupIndex = taskGroups.value.findIndex((group) => group.taskIds.includes(taskId))
  const targetGroupIndex = taskGroups.value.findIndex((group) => group.id === targetGroupId)
  if (targetGroupIndex < 0) return
  const nextGroups = taskGroups.value.map((group) => ({ ...group, taskIds: [...group.taskIds] }))
  if (sourceGroupIndex >= 0) {
    nextGroups[sourceGroupIndex].taskIds = nextGroups[sourceGroupIndex].taskIds.filter((id) => id !== taskId)
  } else if (!tasks.value.some((task) => task.twitter_monitor_task_id === taskId)) {
    return
  }
  const targetGroup = nextGroups.find((group) => group.id === targetGroupId)
  if (!targetGroup) return
  const targetTaskIndex = targetTaskId ? targetGroup.taskIds.indexOf(targetTaskId) : -1
  const insertIndex = targetTaskIndex < 0
    ? targetGroup.taskIds.length
    : targetTaskIndex + (placement === 'after' ? 1 : 0)
  targetGroup.taskIds.splice(insertIndex, 0, taskId)
  await saveTaskLayoutOptimistically(nextGroups)
}

const {
  groupDropTargetId, groupDropPlacement, draggingTaskId, taskDropTargetId, taskDropPlacement,
  getEmptyTaskDropTargetId, clearGroupDragState, clearTaskDragState,
  handleGroupDragStart, handleGroupDragOver, handleGroupDrop,
  handleTaskDragStart, handleTaskDragOver, handleTaskDrop, handleGroupTaskDragOver, handleGroupTaskDrop,
} = useTwitterMonitorTaskDrag({
  taskGroups,
  persistCurrentGroupLayout,
  moveTaskToGroup,
})

watch(
  () => [props.selectedAccountId, availableActivityCards.value.map((card) => card.twitter_card_id).join('|')],
  () => {
    syncDefaultActivityCardSelection()
  },
  { immediate: true },
)

watch(
  () => TWITTER_MONITOR_OPERATOR_TEXTAREA_MODELS.map((model) => form[model]),
  () => {
    syncTwitterMonitorOperatorTextareaHeight()
  },
)

watch(
  () => form.pushEngine,
  (pushEngine, previousPushEngine) => {
    if (previousPushEngine) {
      writeTwitterMonitorTaskLimitMode(previousPushEngine, form.taskLimitMode)
      writeTwitterMonitorTaskBudgetDraft(previousPushEngine, form.taskLimitMode, form.taskBudget)
    }
    form.taskLimitMode = readTwitterMonitorTaskLimitMode(pushEngine)
    form.taskBudget = readTwitterMonitorTaskBudgetDraft(pushEngine, form.taskLimitMode)
    if (pushEngine === PUSH_ENGINE_FILTERED_STREAM) {
      form.publisher = readDefaultFilteredPublisher()
      syncTwitterMonitorOperatorTextareaHeight()
    }
    if (pushEngine === PUSH_ENGINE_X_ACTIVITY_API) {
      syncDefaultActivityCardSelection()
    }
  },
)

watch(
  () => selectedActivityEventType.value,
  () => {
    if (!canActivityEventUseLocalFilters.value) {
      form.activityKeywordEnabled = false
    }
    syncActivityKeywordTextareaHeight()
  },
)

watch(
  activityBlacklistKeywordDraft,
  (value) => {
    writeTwitterMonitorStringStorage(TWITTER_MONITOR_ACTIVITY_KEYWORD_BLACKLIST_DRAFT_STORAGE_KEY, value)
    syncActivityKeywordTextareaHeight()
  },
)

watch(
  activityWhitelistKeywordDraft,
  (value) => {
    writeTwitterMonitorStringStorage(TWITTER_MONITOR_ACTIVITY_KEYWORD_WHITELIST_DRAFT_STORAGE_KEY, value)
    syncActivityKeywordTextareaHeight()
  },
)

watch(
  () => [
    settingsActivityKeywordEnabled.value,
    settingsActivityKeywordTexts.blacklist,
    settingsActivityKeywordTexts.whitelist,
    activityGlobalKeywordTexts.value.blacklist,
    activityGlobalKeywordTexts.value.whitelist,
    settingsActivityUseGlobalKeywords.value,
  ],
  () => {
    syncSettingsActivityKeywordTextareaHeight()
  },
)

onMounted(() => {
  window.addEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, handleTwitterMonitorTaskPollingSettingsUpdated)
  document.addEventListener('click', handleActivityEventDocumentClick)
  const layoutInitialization = loadTwitterMonitorTaskFormLayout().catch(() => {
    applyConfirmedTaskFormLayout(TWITTER_MONITOR_DEFAULT_PINNED_RULE_FIELD_IDS)
  })
  syncTwitterMonitorOperatorTextareaHeight()
  return Promise.all([layoutInitialization, startTwitterMonitorTaskPolling()])
})

onActivated(startTwitterMonitorTaskPolling)

onDeactivated(() => {
  closeTaskConfigTooltip()
  stopTwitterMonitorTaskPolling()
})

onBeforeUnmount(() => {
  stopTwitterMonitorTaskPolling()
  clearTaskDragState()
  window.removeEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, handleTwitterMonitorTaskPollingSettingsUpdated)
  document.removeEventListener('click', handleActivityEventDocumentClick)
  closeTaskConfigTooltip()
  clearTaskFormLayoutSaveTimer()
})

defineExpose({
  refresh: refreshTasks,
  focusTaskFromHistory,
})
</script>

<template>
  <div
    class="twitter-monitor-task-config"
    @pointerover="showTaskConfigTooltip"
    @pointermove="moveTaskConfigTooltip"
    @pointerleave="hideTaskConfigTooltip"
    @focusin="showTaskConfigTooltip"
    @focusout="hideTaskConfigTooltip"
  >
    <section v-order-entry-title class="twitter-monitor-task-config__form-panel">
      <section class="twitter-monitor-task-config__left" :class="{ 'is-activity': isActivityPushEngineSelected }">
      <div
        class="twitter-monitor-task-config__engine-row"
        :class="{ 'twitter-monitor-task-config__engine-row--standalone': form.pushEngine !== PUSH_ENGINE_FILTERED_STREAM }"
      >
        <div class="twitter-monitor-task-config__label-row">
        <label class="twitter-monitor-task-config__label">{{ $t('ui.app.text.twitter_monitor_push_engine_label') }}</label>
        <InfoIcon
          class="twitter-monitor-task-config__engine-info"
          align="right"
          width="560px"
          tooltip-class="twitter-monitor-task-config__engine-tooltip"
        >
          <div class="twitter-monitor-engine-tooltip">
            <section class="twitter-monitor-engine-tooltip__section">
              <h3>
                <span>{{ $t('ui.app.text.twitter_monitor_engine_tooltip_filtered_title') }}</span>
                <small>{{ $t('ui.app.text.twitter_monitor_engine_tooltip_filtered_subtitle') }}</small>
              </h3>
              <p>
                <span class="twitter-monitor-engine-tooltip__primary-text">
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_filtered_latency_main') }}
                </span>
                <span>{{ $t('ui.app.text.twitter_monitor_engine_tooltip_filtered_latency_note') }}</span>
              </p>
              <p>{{ $t('ui.app.text.twitter_monitor_engine_tooltip_filtered_desc') }}</p>
              <p>{{ $t('ui.app.text.twitter_monitor_engine_tooltip_filtered_example') }}</p>
              <div class="twitter-monitor-engine-tooltip__price-title">
                {{ $t('ui.app.text.twitter_monitor_engine_tooltip_filtered_price_title') }}
              </div>
              <div class="twitter-monitor-engine-tooltip__price-line">
                {{ $t('ui.app.text.twitter_monitor_engine_tooltip_filtered_price_value') }}
              </div>
            </section>
            <div class="twitter-monitor-engine-tooltip__divider"></div>
            <section class="twitter-monitor-engine-tooltip__section">
              <h3>
                <span>{{ $t('ui.app.text.twitter_monitor_engine_tooltip_activity_title') }}</span>
                <small>{{ $t('ui.app.text.twitter_monitor_engine_tooltip_activity_subtitle') }}</small>
              </h3>
              <p>
                <span class="twitter-monitor-engine-tooltip__primary-text">
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_activity_latency_main') }}
                </span>
                <span>{{ $t('ui.app.text.twitter_monitor_engine_tooltip_activity_latency_note') }}</span>
              </p>
              <p>{{ $t('ui.app.text.twitter_monitor_engine_tooltip_activity_desc') }}</p>
              <p>{{ $t('ui.app.text.twitter_monitor_engine_tooltip_activity_example') }}</p>
              <p>{{ $t('ui.app.text.twitter_monitor_engine_tooltip_activity_local_filter') }}</p>
              <div class="twitter-monitor-engine-tooltip__price-title">
                {{ $t('ui.app.text.twitter_monitor_engine_tooltip_activity_price_title') }}
              </div>
              <div class="twitter-monitor-engine-tooltip__price-line">
                <span class="twitter-monitor-engine-tooltip__price-prefix">
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_activity_price_005_prefix') }}
                </span>
                <template
                  v-for="(labelKey, index) in activityPrice005EventLabelKeys"
                  :key="labelKey"
                >
                  <span class="twitter-monitor-engine-tooltip__price-item">{{ $t(labelKey) }}</span>
                  <span
                    v-if="index < activityPrice005EventLabelKeys.length - 1"
                    class="twitter-monitor-engine-tooltip__price-separator"
                  > | </span>
                </template>
              </div>
              <div class="twitter-monitor-engine-tooltip__price-line">
                <span class="twitter-monitor-engine-tooltip__price-prefix">
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_activity_price_free_prefix') }}
                </span>
                <span class="twitter-monitor-engine-tooltip__price-item">
                  {{ $t('ui.app.text.twitter_monitor_activity_event_post_delete') }}
                </span>
              </div>
            </section>
            <div class="twitter-monitor-engine-tooltip__notes">
              <div class="twitter-monitor-engine-tooltip__note-block">
                <p class="twitter-monitor-engine-tooltip__note">
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_note_official_split') }}
                </p>
                <p class="twitter-monitor-engine-tooltip__note">
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_note_powerstream') }}
                </p>
              </div>
              <div class="twitter-monitor-engine-tooltip__note-block">
                <p class="twitter-monitor-engine-tooltip__note">
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_note_identity_before_username') }}
                  <span class="twitter-monitor-engine-tooltip__inline-tag">username</span>
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_note_identity_unique_before_username') }}
                  <span class="twitter-monitor-engine-tooltip__inline-tag">username</span>
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_note_identity_unique_between_usernames') }}
                  <span class="twitter-monitor-engine-tooltip__inline-tag">username</span>
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_note_identity_unique_after_second_username') }}
                  <span class="twitter-monitor-engine-tooltip__inline-tag">username</span>
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_note_identity_before_user_id') }}
                  <span class="twitter-monitor-engine-tooltip__inline-tag">user_id</span>
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_note_identity_after_user_id') }}
                </p>
                <p class="twitter-monitor-engine-tooltip__note">
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_note_identity_check_before_username') }}
                  <span class="twitter-monitor-engine-tooltip__inline-tag">username</span>
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_note_identity_check_after_username') }}
                </p>
              </div>
              <div class="twitter-monitor-engine-tooltip__note-block">
                <p class="twitter-monitor-engine-tooltip__note">
                  {{ $t('ui.app.text.twitter_monitor_engine_tooltip_note_price_date') }}
                </p>
              </div>
            </div>
          </div>
        </InfoIcon>
        </div>
        <CustomSelect
          v-model="form.pushEngine"
          :options="pushEngineSelectOptions"
          :storage-key="TWITTER_MONITOR_PUSH_ENGINE_STORAGE_KEY"
        />
      </div>

      <div
        v-if="form.pushEngine === PUSH_ENGINE_FILTERED_STREAM"
        class="twitter-monitor-task-config__field twitter-monitor-task-config__budget-field"
      >
        <div class="twitter-monitor-task-config__label-row">
          <label class="twitter-monitor-task-config__label">{{ $t(getTaskLimitLabelKeyByMode(form.taskLimitMode)) }}</label>
          <InfoIcon
            class="twitter-monitor-task-config__budget-info"
            align="right"
            width="480px"
            tooltip-class="twitter-monitor-task-config__budget-tooltip"
          >
            <div class="twitter-monitor-budget-tooltip">
              <template v-if="form.taskLimitMode === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT">
                <p>{{ $t('ui.app.text.twitter_monitor_task_count_tooltip_intro') }}</p>
              </template>
              <template v-else>
                <p>{{ $t('ui.app.text.twitter_monitor_task_budget_tooltip_intro') }}</p>
                <div class="twitter-monitor-budget-tooltip__price-list">
                  <div>{{ $t('ui.app.text.twitter_monitor_task_budget_price_post') }}</div>
                  <div>{{ $t('ui.app.text.twitter_monitor_task_budget_price_reply') }}</div>
                  <div>{{ $t('ui.app.text.twitter_monitor_task_budget_price_quote') }}</div>
                  <div>{{ $t('ui.app.text.twitter_monitor_task_budget_price_retweet') }}</div>
                </div>
              </template>
              <TwitterMonitorBudgetNotice
                :shared-delivery-text="$t('ui.app.text.twitter_monitor_task_budget_tooltip_filtered_shared_delivery')"
              />
            </div>
          </InfoIcon>
        </div>
        <div class="twitter-monitor-task-config__budget-input">
          <input
            type="text"
            :inputmode="getTaskLimitInputMode(form.taskLimitMode)"
            autocomplete="off"
            :value="form.taskBudget"
            :placeholder="$t('ui.app.text.twitter_monitor_task_budget_placeholder')"
            @input="handleBudgetInput"
            @blur="handleBudgetBlur"
          />
          <button
            type="button"
            class="twitter-monitor-task-config__budget-unit is-clickable"
            :title="getTaskLimitUnitText(form.taskLimitMode) + ' · ' + $t('ui.app.text.twitter_monitor_task_limit_unit_toggle_tooltip')"
            tabindex="-1"
            @mousedown.prevent
            @click="toggleTaskLimitMode"
          >
            {{ getTaskLimitUnitText(form.taskLimitMode) }}
          </button>
        </div>
      </div>

      <div
        v-if="form.pushEngine === PUSH_ENGINE_FILTERED_STREAM"
        class="twitter-monitor-task-config__form-grid"
      >
        <div class="twitter-monitor-task-config__field twitter-monitor-task-config__publisher-field">
          <div class="twitter-monitor-task-config__label-row">
            <label class="twitter-monitor-task-config__label">{{ $t('ui.app.text.twitter_monitor_rule_publisher') }}</label>
            <InfoIcon
              class="twitter-monitor-task-config__publisher-info"
              align="right"
              width="420px"
              tooltip-class="twitter-monitor-task-config__publisher-tooltip"
            >
              <div class="twitter-monitor-publisher-tooltip">
                <div class="twitter-monitor-tooltip-title-row">
                  <h4>{{ $t('ui.app.text.twitter_monitor_rule_publisher') }}</h4>
                  <span class="twitter-monitor-tooltip-operator">from:</span>
                </div>
                <p>
                  {{ $t('ui.app.text.twitter_monitor_publisher_tooltip_intro_before_x') }}
                  <span class="twitter-monitor-tooltip-token twitter-monitor-tooltip-token--plain">X</span>
                  {{ $t('ui.app.text.twitter_monitor_publisher_tooltip_intro_after_x_before_username') }}
                  <span class="twitter-monitor-tooltip-token">username</span>
                  {{ $t('ui.app.text.twitter_monitor_publisher_tooltip_intro_after_username_before_x') }}
                  <span class="twitter-monitor-tooltip-token twitter-monitor-tooltip-token--plain">X</span>
                  {{ $t('ui.app.text.twitter_monitor_publisher_tooltip_intro_after_second_x') }}
                </p>
                <p>
                  {{ $t('ui.app.text.twitter_monitor_publisher_tooltip_username_line_before_username') }}
                  <span class="twitter-monitor-tooltip-token">username</span>
                  {{ $t('ui.app.text.twitter_monitor_publisher_tooltip_username_line_between_usernames') }}
                  <span class="twitter-monitor-tooltip-token">username</span>
                  {{ $t('ui.app.text.twitter_monitor_publisher_tooltip_username_line_after_username') }}
                </p>
                <img
                  class="twitter-monitor-publisher-tooltip__image"
                  :src="twitterPublisherUsernameExampleImage"
                  alt=""
                />
                <p>
                  {{ $t('ui.app.text.twitter_monitor_publisher_tooltip_example_before_name') }}
                  <span class="twitter-monitor-tooltip-token twitter-monitor-tooltip-token--plain">Elon Musk</span>
                  {{ $t('ui.app.text.twitter_monitor_publisher_tooltip_example_after_name_before_username') }}
                  <span class="twitter-monitor-tooltip-token">elonmusk</span>
                  {{ $t('ui.app.text.twitter_monitor_publisher_tooltip_example_after_username') }}
                  <span class="twitter-monitor-tooltip-token twitter-monitor-tooltip-token--plain">@</span>
                  {{ $t('ui.app.text.twitter_monitor_publisher_tooltip_example_after_at') }}
                </p>
              </div>
            </InfoIcon>
          </div>
          <div class="twitter-monitor-task-config__publisher-input">
            <span class="twitter-monitor-task-config__publisher-prefix">@</span>
            <div class="twitter-monitor-task-config__publisher-control">
              <input
                type="text"
                class="twitter-monitor-task-config__publisher-ghost"
                :value="publisherSuggestion"
                tabindex="-1"
                disabled
              />
              <input
                type="text"
                class="twitter-monitor-task-config__publisher-real"
                autocomplete="off"
                spellcheck="false"
                :value="form.publisher"
                :placeholder="$t('ui.app.text.twitter_monitor_rule_publisher_placeholder')"
                @input="handlePublisherInput"
                @keydown="handlePublisherKeydown"
              />
            </div>
          </div>
        </div>
      </div>

      <div
        v-if="form.pushEngine === PUSH_ENGINE_FILTERED_STREAM"
        class="twitter-monitor-task-config__rule-grid"
      >
        <div
          class="twitter-monitor-task-config__field twitter-monitor-task-config__content-mode-select"
        >
          <div class="twitter-monitor-task-config__label-row">
            <label class="twitter-monitor-task-config__label">{{ $t('ui.app.text.twitter_monitor_task_content_mode_label') }}</label>
            <InfoIcon
              class="twitter-monitor-task-config__content-mode-info"
              align="right"
              width="420px"
              tooltip-class="twitter-monitor-task-config__content-mode-tooltip"
            >
              <div class="twitter-monitor-content-mode-tooltip">
                <div
                  v-for="item in contentModeTooltipItems"
                  :key="item.id"
                  class="twitter-monitor-content-mode-tooltip__item"
                >
                  <div class="twitter-monitor-tooltip-title-row">
                    <strong>{{ item.title }}</strong>
                    <span class="twitter-monitor-tooltip-operator">{{ item.operatorLabel }}</span>
                  </div>
                  <span class="twitter-monitor-content-mode-tooltip__body">
                    <template
                      v-for="(line, lineIndex) in getContentModeTooltipLines(item.bodyKey)"
                      :key="`${item.id}-${lineIndex}`"
                    >
                      <br v-if="lineIndex > 0" />
                      <template v-if="isContentModeTooltipNoteLine(line)">
                        <span class="twitter-monitor-content-mode-tooltip__note-prefix">
                          {{ getContentModeTooltipNotePrefix() }}
                        </span>{{ getContentModeTooltipNoteRest(line) }}
                      </template>
                      <template v-else>{{ line }}</template>
                    </template>
                  </span>
                </div>
              </div>
            </InfoIcon>
          </div>
          <ConditionMultiSelect
            ref="filteredContentModeSelect"
            :options="filteredContentModeOptions"
            :selected-ids="selectedContentModes.length ? selectedContentModes : ['all']"
            selection-separator=", "
            @toggle-item="({ id }) => toggleContentMode(id)"
          />
        </div>
        <template v-for="slot in filteredRuleLayoutSlots" :key="slot.key">
          <div
            v-if="slot.type === 'field'"
            :ref="(element) => {
              if (slot.pinned && slot.field.type !== TWITTER_MONITOR_OPERATOR_FIELD_TYPE) {
                setFilteredControlledSelectRef(slot.field.id, element)
              }
            }"
            class="twitter-monitor-task-config__field twitter-monitor-task-config__controlled-field"
            :class="{
              'twitter-monitor-task-config__operator-field': slot.field.type === TWITTER_MONITOR_OPERATOR_FIELD_TYPE,
              'twitter-monitor-task-config__rule-select': slot.field.type !== TWITTER_MONITOR_OPERATOR_FIELD_TYPE,
              'is-pinned': slot.pinned,
              'is-in-more': !slot.pinned,
            }"
          >
            <div class="twitter-monitor-task-config__label-row-check">
              <button
                type="button"
                class="twitter-monitor-task-config__custom-check-box"
                :class="{ checked: isRuleFieldPinned(slot.field.id) }"
                :aria-pressed="isRuleFieldPinned(slot.field.id) ? 'true' : 'false'"
                @click="togglePinnedRuleField(slot.field.id)"
              ></button>
              <span
                class="twitter-monitor-task-config__check-label"
                :title="$t(slot.field.labelKey)"
                @click="togglePinnedRuleField(slot.field.id)"
              >
                {{ $t(slot.field.labelKey) }}
              </span>
              <span
                v-if="hasTwitterMonitorRuleFieldTooltip(slot.field.id)"
                class="twitter-monitor-task-config__rule-field-info-slot"
              >
                <InfoIcon
                  class="twitter-monitor-task-config__rule-field-info"
                  align="right"
                  width="560px"
                  tooltip-class="twitter-monitor-task-config__rule-field-tooltip"
                >
                  <div class="twitter-monitor-rule-field-tooltip">
                    <div class="twitter-monitor-tooltip-title-row">
                      <h4>{{ $t(slot.field.labelKey) }}</h4>
                      <span
                        v-if="getTwitterMonitorRuleFieldTooltipOperatorLabel(slot.field.id)"
                        class="twitter-monitor-tooltip-operator"
                      >
                        {{ getTwitterMonitorRuleFieldTooltipOperatorLabel(slot.field.id) }}
                      </span>
                    </div>
                    <template
                      v-for="(bodyKey, bodyIndex) in getTwitterMonitorRuleFieldTooltipBodyKeys(slot.field.id)"
                      :key="bodyKey"
                    >
                      <p>
                        <template v-if="shouldTokenizeTwitterMonitorRuleFieldTooltipBody(slot.field.id, bodyKey)">
                          <span
                            v-for="(segment, segmentIndex) in getTwitterMonitorTooltipTokenSegments($t(bodyKey, twitterMonitorRuleFieldTooltipFormulaParams))"
                            :key="`twitter-monitor-rule-field-body-${slot.field.id}-${bodyKey}-${segmentIndex}`"
                            :class="getTwitterMonitorTooltipTokenSegmentClass(segment)"
                          >{{ segment.text }}</span>
                        </template>
                        <template v-else>
                          {{ $t(bodyKey, twitterMonitorRuleFieldTooltipFormulaParams) }}
                        </template>
                      </p>
                      <img
                        v-if="bodyIndex === 0 && getTwitterMonitorRuleFieldTooltipBodyImageSrc(slot.field.id)"
                        class="twitter-monitor-rule-field-tooltip__body-image"
                        :src="getTwitterMonitorRuleFieldTooltipBodyImageSrc(slot.field.id)"
                        alt=""
                      />
                    </template>
                    <div
                      v-if="shouldSeparateTwitterMonitorRuleFieldTooltipSection(slot.field.id, 'inputExample')"
                      class="tooltip-divider"
                    ></div>
                    <div class="twitter-monitor-rule-field-tooltip__example-label">
                      {{ $t(getTwitterMonitorRuleFieldTooltipExampleLabelKey(slot.field.id)) }}
                    </div>
                    <pre class="twitter-monitor-rule-field-tooltip__example">{{ $t(getTwitterMonitorRuleFieldTooltipKey(slot.field.id, 'exampleCodeKey')) }}</pre>
                    <template v-if="getTwitterMonitorRuleFieldTooltipKey(slot.field.id, 'formulaKey')">
                      <div class="twitter-monitor-rule-field-tooltip__example-label">
                        {{ $t('ui.app.text.twitter_monitor_rule_field_tooltip_formula_label') }}
                      </div>
                      <div class="twitter-monitor-rule-field-tooltip__formula">
                        <span
                          v-for="(segment, segmentIndex) in getTwitterMonitorRuleFieldFormulaSegments($t(getTwitterMonitorRuleFieldTooltipKey(slot.field.id, 'formulaKey'), twitterMonitorRuleFieldTooltipFormulaParams))"
                          :key="`twitter-monitor-rule-field-formula-${slot.field.id}-${segmentIndex}`"
                          :class="[
                            'twitter-monitor-rule-field-tooltip__formula-segment',
                            `is-${segment.type}`,
                          ]"
                        >{{ segment.text }}</span>
                      </div>
                    </template>
                    <p
                      v-if="getTwitterMonitorRuleFieldTooltipKey(slot.field.id, 'exampleDescKey')"
                      class="twitter-monitor-rule-field-tooltip__note"
                    >
                      <template v-if="shouldTokenizeTwitterMonitorRuleFieldTooltipExampleDesc(slot.field.id)">
                        <span
                          v-for="(segment, segmentIndex) in getTwitterMonitorTooltipTokenSegments($t(getTwitterMonitorRuleFieldTooltipKey(slot.field.id, 'exampleDescKey')))"
                          :key="`twitter-monitor-rule-field-example-desc-${slot.field.id}-${segmentIndex}`"
                          :class="getTwitterMonitorTooltipTokenSegmentClass(segment)"
                        >{{ segment.text }}</span>
                      </template>
                      <template v-else>
                        {{ $t(getTwitterMonitorRuleFieldTooltipKey(slot.field.id, 'exampleDescKey')) }}
                      </template>
                    </p>
                    <template v-if="getTwitterMonitorRuleFieldTooltipKey(slot.field.id, 'extraExampleCodeKey')">
                      <div
                        v-if="shouldSeparateTwitterMonitorRuleFieldTooltipSection(slot.field.id, 'extraExample')"
                        class="tooltip-divider"
                      ></div>
                      <div class="twitter-monitor-rule-field-tooltip__example-label">
                        {{ $t(getTwitterMonitorRuleFieldTooltipKey(slot.field.id, 'extraExampleLabelKey') || 'ui.app.text.twitter_monitor_rule_field_tooltip_input_example_label') }}
                      </div>
                      <pre class="twitter-monitor-rule-field-tooltip__example">{{ $t(getTwitterMonitorRuleFieldTooltipKey(slot.field.id, 'extraExampleCodeKey')) }}</pre>
                    </template>
                    <template
                      v-for="noteKey in getTwitterMonitorRuleFieldTooltipNoteKeys(slot.field.id)"
                      :key="noteKey"
                    >
                      <div
                        v-if="shouldSeparateTwitterMonitorRuleFieldTooltipNote(slot.field.id, noteKey)"
                        class="tooltip-divider"
                      ></div>
                      <p class="twitter-monitor-rule-field-tooltip__note">
                        <template v-if="shouldTokenizeTwitterMonitorRuleFieldTooltipNote(slot.field.id, noteKey)">
                          <span
                            v-for="(segment, segmentIndex) in getTwitterMonitorTooltipTokenSegments($t(noteKey))"
                            :key="`twitter-monitor-rule-field-note-${slot.field.id}-${noteKey}-${segmentIndex}`"
                            :class="getTwitterMonitorTooltipTokenSegmentClass(segment, getTwitterMonitorRuleFieldTooltipNoteTokenClass(slot.field.id, noteKey))"
                          >{{ segment.text }}</span>
                        </template>
                        <template v-else>
                          {{ $t(noteKey) }}
                        </template>
                      </p>
                    </template>
                  </div>
                </InfoIcon>
              </span>
            </div>
            <button
              v-if="!slot.pinned && isMoreInactiveSelectField(slot.field)"
              type="button"
              class="twitter-monitor-task-config__rule-select-trigger twitter-monitor-task-config__rule-select-trigger--more-inactive"
              disabled
              aria-disabled="true"
              aria-expanded="false"
            >
              <span>{{ getMoreInactiveSelectSummaryText(slot.field) }}</span>
              <svg class="arrow" viewBox="0 0 1024 1024" width="10" height="10">
                <path
                  d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
                  fill="currentColor"
                ></path>
              </svg>
            </button>
            <div
              v-else-if="!slot.pinned"
              class="input-wrapper flex-1 suffix-input twitter-monitor-task-config__more-inactive-input disabled"
            >
              <input
                autocomplete="off"
                type="text"
                value=""
                class="no-border"
                disabled
                placeholder="--"
                style="text-align: center"
              />
            </div>
            <div
              v-else-if="slot.field.type === TWITTER_MONITOR_OPERATOR_FIELD_TYPE"
              class="twitter-monitor-task-config__operator-entry"
            >
              <pre
                :ref="(element) => setTwitterMonitorOperatorHighlightRef(slot.field.model, element)"
                class="twitter-monitor-task-config__operator-textarea twitter-monitor-task-config__operator-textarea-highlight"
                aria-hidden="true"
              ><span
                v-for="(segment, segmentIndex) in getRuleOperatorInputSegments(slot.field.model)"
                :key="`twitter-monitor-task-${slot.field.model}-input-segment-${segmentIndex}`"
                :class="[
                  'twitter-monitor-task-config__operator-textarea-highlight-segment',
                  `is-${segment.type}`,
                ]"
              >{{ segment.text }}</span></pre>
              <textarea
                :ref="(element) => setTwitterMonitorOperatorTextareaRef(slot.field.model, element)"
                v-model="form[slot.field.model]"
                class="twitter-monitor-task-config__operator-textarea twitter-monitor-task-config__operator-textarea-input"
                rows="1"
                spellcheck="false"
                :placeholder="$t(slot.field.placeholderKey)"
                @focus="syncTwitterMonitorOperatorTextareaHeight"
                @click="syncTwitterMonitorOperatorTextareaHeight"
                @keydown="handleTwitterMonitorOperatorTextareaKeydown(slot.field.model, $event)"
                @input="handleTwitterMonitorOperatorTextareaInput(slot.field.model, $event)"
                @scroll="syncTwitterMonitorOperatorTextareaHighlightScroll(slot.field.model)"
              ></textarea>
            </div>
            <template v-else-if="slot.field.type === TWITTER_MONITOR_LANGUAGE_FIELD_TYPE">
              <button
                type="button"
                class="twitter-monitor-task-config__rule-select-trigger"
                :aria-expanded="languageDropdownOpen"
                @click="languageDropdownOpen = !languageDropdownOpen"
              >
                <span>{{ languageSummaryText }}</span>
                <svg class="arrow" viewBox="0 0 1024 1024" width="10" height="10" :class="{ open: languageDropdownOpen }">
                  <path
                    d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
                    fill="currentColor"
                  ></path>
                </svg>
              </button>
              <div
                v-if="languageDropdownOpen"
                class="twitter-monitor-task-config__rule-select-menu"
              >
                <button
                  type="button"
                  class="twitter-monitor-task-config__rule-select-option"
                  v-option-title
                  :class="{ active: form.languageMatchMode === 'all' }"
                  @click="selectAllLanguages"
                >
                  {{ $t('ui.app.text.twitter_monitor_content_mode_all') }}
                </button>
                <div class="dropdown-exclusive-divider" role="separator"></div>
                <button
                  v-for="option in languageOptions"
                  :key="option.id"
                  type="button"
                  class="twitter-monitor-task-config__rule-select-option"
                  v-option-title
                  :class="{ active: form.languageMatchMode === 'selected' && form.languages.includes(option.id) }"
                  @click="toggleLanguage(option.id)"
                >
                  {{ getLanguageLabel(option.id) }}
                </button>
              </div>
            </template>
            <template v-else-if="slot.field.type === TWITTER_MONITOR_CONTENT_FEATURE_FIELD_TYPE">
              <button
                type="button"
                class="twitter-monitor-task-config__rule-select-trigger"
                :aria-expanded="contentFeatureDropdownOpen"
                @click="contentFeatureDropdownOpen = !contentFeatureDropdownOpen"
              >
                <span>{{ contentFeatureSummaryText }}</span>
                <svg class="arrow" viewBox="0 0 1024 1024" width="10" height="10" :class="{ open: contentFeatureDropdownOpen }">
                  <path
                    d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
                    fill="currentColor"
                  ></path>
                </svg>
              </button>
              <div
                v-if="contentFeatureDropdownOpen"
                class="twitter-monitor-task-config__rule-select-menu"
              >
                <button
                  v-for="option in contentFeatureOptions"
                  :key="option.id"
                  type="button"
                  class="twitter-monitor-task-config__rule-select-option"
                  v-option-title
                  :class="{
                    active: form.contentFeatures.includes(option.id),
                    'is-disabled': form.excludedContentFeatures.includes(option.id),
                  }"
                  :disabled="form.excludedContentFeatures.includes(option.id)"
                  @click="toggleContentFeature(option.id)"
                >
                  {{ $t(option.labelKey) }}
                </button>
              </div>
            </template>
            <template v-else-if="slot.field.type === TWITTER_MONITOR_EXCLUDED_CONTENT_FEATURE_FIELD_TYPE">
              <button
                type="button"
                class="twitter-monitor-task-config__rule-select-trigger"
                :aria-expanded="excludedContentFeatureDropdownOpen"
                @click="excludedContentFeatureDropdownOpen = !excludedContentFeatureDropdownOpen"
              >
                <span>{{ excludedContentFeatureSummaryText }}</span>
                <svg class="arrow" viewBox="0 0 1024 1024" width="10" height="10" :class="{ open: excludedContentFeatureDropdownOpen }">
                  <path
                    d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
                    fill="currentColor"
                  ></path>
                </svg>
              </button>
              <div
                v-if="excludedContentFeatureDropdownOpen"
                class="twitter-monitor-task-config__rule-select-menu"
              >
                <button
                  v-for="option in contentFeatureOptions"
                  :key="option.id"
                  type="button"
                  class="twitter-monitor-task-config__rule-select-option"
                  v-option-title
                  :class="{
                    active: form.excludedContentFeatures.includes(option.id),
                    'is-disabled': form.contentFeatures.includes(option.id),
                  }"
                  :disabled="form.contentFeatures.includes(option.id)"
                  @click="toggleExcludedContentFeature(option.id)"
                >
                  {{ $t(option.labelKey) }}
                </button>
              </div>
            </template>
          </div>
          <div v-else class="twitter-monitor-task-config__more-row">
            <button
              type="button"
              class="more-toggle"
              :aria-expanded="filteredMoreExpanded"
              @click="toggleFilteredMore"
            >
              <span>{{ $t('ui.app.text.twitter_monitor_more_button') }}</span>
              <span
                class="more-toggle__chevron"
                :class="{ 'is-expanded': filteredMoreExpanded }"
              ></span>
            </button>
            <InfoIcon
              class="twitter-monitor-task-config__more-info"
              align="right"
              width="560px"
              tooltip-class="twitter-monitor-task-config__more-tooltip"
            >
              <div class="twitter-monitor-more-tooltip">
                {{ $t('ui.app.text.twitter_monitor_more_filter_tooltip') }}
              </div>
            </InfoIcon>
          </div>
        </template>
      </div>

      <template v-else>
        <div class="twitter-monitor-task-config__field twitter-monitor-task-config__publisher-field twitter-monitor-task-config__activity-publisher-field">
          <div>
            <div class="twitter-monitor-task-config__label-row">
              <label class="twitter-monitor-task-config__label">{{ $t('ui.app.text.twitter_monitor_rule_publisher') }}</label>
              <InfoIcon
                class="twitter-monitor-task-config__publisher-info"
                align="right"
                width="520px"
                tooltip-class="twitter-monitor-task-config__publisher-tooltip"
              >
                <div class="twitter-monitor-publisher-tooltip">
                  <p>{{ $t('ui.app.text.twitter_monitor_activity_publisher_user_id_info_intro') }}</p>
                  <p>{{ $t('ui.app.text.twitter_monitor_activity_publisher_user_id_info_note') }}</p>
                </div>
              </InfoIcon>
            </div>
            <TwitterPublisherSelect
              :model-value="form.activityCardId"
              :cards="availableActivityCards"
              :avatar-urls="avatarUrls"
              @update:model-value="selectActivityCard"
            />
          </div>
        </div>

        <div class="twitter-monitor-task-config__activity-grid" :class="{ 'is-post-create': isActivityPostCreate }">
        <div class="twitter-monitor-task-config__field twitter-monitor-task-config__activity-event-field">
          <label class="twitter-monitor-task-config__label">{{ $t('ui.app.text.twitter_monitor_activity_event_types_label') }}</label>
          <CustomSelect
            v-model="selectedActivityEventType"
            :options="activityEventSelectOptions"
            :storage-key="TWITTER_MONITOR_ACTIVITY_EVENT_TYPE_DEFAULT_STORAGE_KEY"
          />
        </div>
        <div class="twitter-monitor-task-config__activity-second-left">
          <div class="twitter-monitor-task-config__field twitter-monitor-task-config__budget-field">
            <div class="twitter-monitor-task-config__label-row">
              <label class="twitter-monitor-task-config__label">{{ $t(getTaskLimitLabelKeyByMode(form.taskLimitMode)) }}</label>
              <InfoIcon
                class="twitter-monitor-task-config__budget-info"
                align="right"
                width="480px"
                tooltip-class="twitter-monitor-task-config__budget-tooltip"
              >
                <div class="twitter-monitor-budget-tooltip">
                  <template v-if="form.taskLimitMode === TWITTER_MONITOR_TASK_LIMIT_MODE_COUNT">
                    <p>{{ $t('ui.app.text.twitter_monitor_task_count_tooltip_intro') }}</p>
                  </template>
                  <template v-else>
                    <p>{{ $t('ui.app.text.twitter_monitor_activity_budget_tooltip_intro') }}</p>
                    <div class="twitter-monitor-budget-tooltip__price-list">
                      <div>{{ $t('ui.app.text.twitter_monitor_activity_budget_price_005') }}</div>
                      <div>{{ $t('ui.app.text.twitter_monitor_activity_budget_price_free') }}</div>
                    </div>
                  </template>
                  <p>{{ $t('ui.app.text.twitter_monitor_activity_budget_tooltip_local_filter') }}</p>
                  <TwitterMonitorBudgetNotice
                    :shared-delivery-text="$t('ui.app.text.twitter_monitor_task_budget_tooltip_activity_shared_delivery')"
                  />
                </div>
              </InfoIcon>
            </div>
            <div class="twitter-monitor-task-config__budget-control">
              <div
                class="twitter-monitor-task-config__budget-input"
                :class="{ 'input-wrapper disabled': createBudgetLocked }"
              >
                <input
                  type="text"
                  :inputmode="getTaskLimitInputMode(form.taskLimitMode)"
                  autocomplete="off"
                  :value="createBudgetLocked ? 0 : form.taskBudget"
                  :disabled="createBudgetLocked"
                  :placeholder="$t('ui.app.text.twitter_monitor_task_budget_placeholder')"
                  @input="handleBudgetInput"
                  @blur="handleBudgetBlur"
                />
              </div>
              <button
                type="button"
                class="twitter-monitor-task-config__budget-unit is-clickable"
                :title="getTaskLimitUnitText(form.taskLimitMode) + ' · ' + $t('ui.app.text.twitter_monitor_task_limit_unit_toggle_tooltip')"
                tabindex="-1"
                @mousedown.prevent
                @click="toggleTaskLimitMode"
              >
                {{ getTaskLimitUnitText(form.taskLimitMode) }}
              </button>
            </div>
          </div>
          <div class="twitter-monitor-task-config__field twitter-monitor-task-config__activity-keyword-field">
            <div class="twitter-monitor-task-config__label-row">
              <label class="twitter-monitor-task-config__label">{{ $t('ui.app.text.twitter_monitor_activity_keyword_filter_title') }}</label>
              <InfoIcon
                class="twitter-monitor-task-config__activity-keyword-info"
                align="right"
                width="540px"
                tooltip-class="twitter-monitor-task-config__activity-keyword-tooltip"
              >
                <div class="twitter-monitor-activity-keyword-tooltip">
                  <p>{{ $t('ui.app.text.twitter_monitor_activity_keyword_filter_tooltip_intro') }}</p>
                  <div class="twitter-monitor-activity-keyword-tooltip__mapping">
                    <p class="twitter-monitor-activity-keyword-tooltip__mapping-title">
                      {{ $t('ui.app.text.twitter_monitor_activity_keyword_filter_mapping_title') }}
                    </p>
                    <p v-for="eventType in activityKeywordTargetKeys.keys()" :key="eventType">
                      <span
                        v-for="(segment, index) in getTwitterMonitorTooltipTokenSegments(activityKeywordTargetText(eventType))"
                        :key="index"
                        :class="getTwitterMonitorTooltipTokenSegmentClass(segment)"
                      >{{ segment.text }}</span>
                    </p>
                  </div>
                  <p>{{ $t('ui.app.text.twitter_monitor_activity_keyword_filter_lock_hint') }}</p>
                </div>
                <TwitterActivityFilterWarning
                  :filter-label="$t('ui.app.text.twitter_monitor_activity_keyword_filter_title')"
                  :free-delete-event="selectedActivityEventType === TWITTER_MONITOR_ACTIVITY_POST_DELETE"
                  highlight-filter
                />
              </InfoIcon>
            </div>
            <div
              class="twitter-monitor-task-config__activity-filter-tabs"
              :class="{ 'disabled-mode': !canActivityEventUseLocalFilters }"
            >
              <button
                type="button"
                class="twitter-monitor-task-config__activity-filter-option is-off"
                :class="{ 'is-active': !effectiveActivityKeywordEnabled }"
                @click="setActivityKeywordFilterEnabled(false)"
              >
                {{ $t('ui.app.text.telegram_monitor_task_keyword_filter_off') }}
              </button>
              <button
                type="button"
                class="twitter-monitor-task-config__activity-filter-option is-on"
                :class="{ 'is-active': effectiveActivityKeywordEnabled }"
                :disabled="!canActivityEventUseLocalFilters"
                @click="toggleActivityKeywordFilter"
              >
                {{ $t('ui.app.text.telegram_monitor_task_keyword_filter_on') }}
              </button>
            </div>
          </div>
        </div>

        <TwitterActivityPostFilterFields
          v-if="isActivityPostCreate"
          v-model="activityPostFilter"
          :keyword-filter-enabled="effectiveActivityKeywordEnabled"
          creation
        />
        <div
          v-if="isActivityPostCreate"
          class="dashed-outline twitter-monitor-task-config__activity-filter-outline"
          :class="{ 'includes-identity': canFilterTwitterActivityIdentity(activityPostFilter.post_type) }"
          aria-hidden="true"
        ></div>
        <div class="social-monitor-order-actions twitter-monitor-task-config__activity-actions">
          <SocialMonitorNotificationFields
            v-model="form.notification"
            class="twitter-monitor-task-config__activity-audio"
            kind="audio"
            storage-scope="twitter"
          />
          <div class="twitter-monitor-task-config__activity-submit-panel">
            <SocialMonitorNotificationFields v-model="form.notification" kind="notify" storage-scope="twitter" />
            <div class="twitter-monitor-task-config__field social-monitor-labeled-control">
              <label>{{ $t('ui.app.text.twitter_monitor_task_media_download') }}</label>
              <button
                type="button"
                :class="canCurrentTaskUseMediaDownload
                  ? ['smart-btn', 'smart-btn-unified', { active: effectiveTaskMediaDownload }]
                  : 'order-entry-locked-toggle'"
                :title="getMediaDownloadTooltip()"
                :aria-pressed="effectiveTaskMediaDownload ? 'true' : 'false'"
                :disabled="!canCurrentTaskUseMediaDownload"
                @click="toggleMediaDownload"
              >
                {{ effectiveTaskMediaDownload ? $t('ui.app.text.telegram_monitor_task_toggle_on') : $t('ui.app.text.telegram_monitor_task_toggle_off') }}
              </button>
            </div>
            <div class="twitter-monitor-task-config__field twitter-monitor-task-config__field--action">
              <button
                type="button"
                class="action-btn btn-purple twitter-monitor-task-config__create-task-btn"
                :class="{ 'is-create-blocked': !canCreateTask }"
                :disabled="saving"
                :aria-disabled="saving || !canCreateTask ? 'true' : 'false'"
                @click="handleCreateTask"
              >
                {{ $t('ui.app.text.twitter_monitor_task_create_button') }}
              </button>
            </div>
          </div>
        </div>
        <TwitterActivityDeletedPostIdField
          v-if="showActivityDeletedPostId"
          v-model="activityDeletedPostId"
          class="twitter-monitor-task-config__deleted-post-id-field"
          :disabled="saving"
        />
        <div
          v-if="effectiveActivityKeywordEnabled"
          class="twitter-monitor-task-config__activity-keyword-entry-grid"
        >
          <div class="twitter-monitor-task-config__activity-keyword-entry-field">
            <div class="twitter-monitor-task-config__label-row">
              <label class="twitter-monitor-task-config__label">{{ $t('ui.app.text.twitter_monitor_activity_local_excludes_label') }}</label>
              <button
                type="button"
                class="twitter-monitor-task-config__entry-btn is-blacklist"
                :title="$t('ui.app.text.telegram_monitor_task_add_field_tooltip')"
                @click="addActivityKeywordField('blacklist')"
              >
                {{ $t('ui.app.text.telegram_monitor_task_add_field_button') }}
              </button>
            </div>
            <div class="twitter-monitor-task-config__activity-keyword-entry">
              <pre
                ref="activityBlacklistKeywordDraftHighlightRef"
                class="twitter-monitor-task-config__activity-keyword-textarea twitter-monitor-task-config__keyword-textarea-highlight"
                aria-hidden="true"
              ><span
                v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(activityBlacklistKeywordDraft)"
                :key="`twitter-monitor-activity-blacklist-keyword-input-segment-${segmentIndex}`"
                :class="[
                  'twitter-monitor-task-config__keyword-textarea-highlight-segment',
                  `is-${segment.type}`,
                ]"
              >{{ segment.text }}</span></pre>
              <textarea
                ref="activityBlacklistKeywordDraftTextareaRef"
                v-model="activityBlacklistKeywordDraft"
                class="twitter-monitor-task-config__input twitter-monitor-task-config__activity-keyword-textarea twitter-monitor-task-config__keyword-textarea-input"
                :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
                rows="1"
                @focus="syncActivityKeywordTextareaHeight"
                @blur="syncActivityKeywordTextareaHeight"
                @click="syncActivityKeywordTextareaHeight"
                @input="syncActivityKeywordTextareaHeight"
                @scroll="syncTwitterMonitorActivityKeywordTextareaHighlightScroll(activityBlacklistKeywordDraftTextareaRef, activityBlacklistKeywordDraftHighlightRef)"
                @keydown.ctrl.enter.prevent="addActivityKeywordField('blacklist')"
              ></textarea>
            </div>
          </div>
          <div class="twitter-monitor-task-config__activity-keyword-entry-field">
            <div class="twitter-monitor-task-config__label-row">
              <label class="twitter-monitor-task-config__label">{{ $t('ui.app.text.twitter_monitor_activity_local_keywords_label') }}</label>
              <button
                type="button"
                class="twitter-monitor-task-config__entry-btn is-whitelist"
                :title="$t('ui.app.text.telegram_monitor_task_add_field_tooltip')"
                @click="addActivityKeywordField('whitelist')"
              >
                {{ $t('ui.app.text.telegram_monitor_task_add_field_button') }}
              </button>
            </div>
            <div class="twitter-monitor-task-config__activity-keyword-entry">
              <pre
                ref="activityWhitelistKeywordDraftHighlightRef"
                class="twitter-monitor-task-config__activity-keyword-textarea twitter-monitor-task-config__keyword-textarea-highlight"
                aria-hidden="true"
              ><span
                v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(activityWhitelistKeywordDraft)"
                :key="`twitter-monitor-activity-whitelist-keyword-input-segment-${segmentIndex}`"
                :class="[
                  'twitter-monitor-task-config__keyword-textarea-highlight-segment',
                  `is-${segment.type}`,
                ]"
              >{{ segment.text }}</span></pre>
              <textarea
                ref="activityWhitelistKeywordDraftTextareaRef"
                v-model="activityWhitelistKeywordDraft"
                class="twitter-monitor-task-config__input twitter-monitor-task-config__activity-keyword-textarea twitter-monitor-task-config__keyword-textarea-input"
                :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
                rows="1"
                @focus="syncActivityKeywordTextareaHeight"
                @blur="syncActivityKeywordTextareaHeight"
                @click="syncActivityKeywordTextareaHeight"
                @input="syncActivityKeywordTextareaHeight"
                @scroll="syncTwitterMonitorActivityKeywordTextareaHighlightScroll(activityWhitelistKeywordDraftTextareaRef, activityWhitelistKeywordDraftHighlightRef)"
                @keydown.ctrl.enter.prevent="addActivityKeywordField('whitelist')"
              ></textarea>
            </div>
          </div>
        </div>
        <template v-if="effectiveActivityKeywordEnabled">
          <div class="twitter-monitor-task-config__activity-keyword-chip-area">
            <div class="twitter-monitor-task-config__chips">
              <div
                v-for="(row, rowIndex) in activityKeywordChipRows"
                :key="rowIndex"
                class="twitter-monitor-task-config__chip-row"
                :class="{ 'is-empty': row.every((chip) => chip.empty) }"
              >
                <template v-for="chip in row" :key="chip.id">
                  <span
                    v-if="chip.empty"
                    class="twitter-monitor-task-config__chip-empty"
                  ></span>
                  <button
                    v-else
                    type="button"
                    class="twitter-monitor-task-config__chip"
                    :class="chip.type === 'blacklist' ? 'is-blacklist' : 'is-whitelist'"
                    @click="removeActivityKeywordField(chip.type, chip.text)"
                  >
                    <span class="twitter-monitor-task-config__chip-text">
                      <template
                        v-for="(segment, segmentIndex) in chip.segments"
                        :key="`${chip.id}-${segmentIndex}`"
                      >
                        <em
                          v-if="segment.type === 'operator'"
                          class="twitter-monitor-task-config__chip-operator"
                        >{{ segment.text }}</em>
                        <span v-else>{{ segment.text }}</span>
                      </template>
                    </span>
                    <strong>×</strong>
                  </button>
                </template>
                <button
                  v-if="row.every((chip) => chip.empty)"
                  type="button"
                  class="twitter-monitor-task-config__chip-row-delete"
                  @click="removeActivityKeywordRow(rowIndex)"
                >
                  <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                    <polyline points="3 6 5 6 21 6"></polyline>
                    <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                  </svg>
                </button>
              </div>
              <MonitorKeywordRulePreview
                :blacklist="[...activityBlacklistKeywordFields, ...twitterMonitorGlobalKeywords.blacklistKeywords]"
                :whitelist="[...activityWhitelistKeywordFields, ...twitterMonitorGlobalKeywords.whitelistKeywords]"
              />
            </div>
          </div>
        </template>
        </div>
      </template>

      <div
        v-if="form.pushEngine === PUSH_ENGINE_FILTERED_STREAM"
        class="twitter-monitor-task-config__preview-row"
      >
        <div class="twitter-monitor-task-config__preview">
          <span>{{ $t(currentPreviewLabelKey) }}</span>
          <code>{{ currentRulePreview || '--' }}</code>
          <span
            v-if="form.pushEngine === PUSH_ENGINE_FILTERED_STREAM && rulePreview && !hasStandaloneFilteredRule"
          >
            {{ $t('ui.app.text.twitter_monitor_task_standalone_rule_hint') }}
          </span>
          <span
            v-else-if="form.pushEngine === PUSH_ENGINE_FILTERED_STREAM && filteredRuleValidationMessageKey"
          >
            {{ $t(filteredRuleValidationMessageKey) }}
          </span>
        </div>
      </div>
      <div
        v-if="form.pushEngine === PUSH_ENGINE_FILTERED_STREAM"
        class="social-monitor-order-actions twitter-monitor-task-config__submit-row"
      >
        <SocialMonitorNotificationFields v-model="form.notification" kind="audio" storage-scope="twitter" />
        <div class="twitter-monitor-task-config__submit-actions">
          <SocialMonitorNotificationFields v-model="form.notification" kind="notify" storage-scope="twitter" />
          <div class="twitter-monitor-task-config__field social-monitor-labeled-control">
            <label>{{ $t('ui.app.text.twitter_monitor_task_media_download') }}</label>
            <button
              type="button"
              class="smart-btn smart-btn-unified"
              :class="{ active: form.mediaDownload }"
              :title="getMediaDownloadTooltip()"
              :aria-pressed="form.mediaDownload ? 'true' : 'false'"
              @click="toggleMediaDownload"
            >
              {{ form.mediaDownload ? $t('ui.app.text.telegram_monitor_task_toggle_on') : $t('ui.app.text.telegram_monitor_task_toggle_off') }}
            </button>
          </div>
          <div class="twitter-monitor-task-config__field twitter-monitor-task-config__field--action">
            <button
              type="button"
              class="action-btn btn-purple twitter-monitor-task-config__create-task-btn"
              :class="{ 'is-create-blocked': !canCreateTask }"
              :disabled="saving"
              :aria-disabled="saving || !canCreateTask || hasFilteredContentModeNoIntersection ? 'true' : 'false'"
              @click="handleCreateTask"
            >
              {{ $t('ui.app.text.twitter_monitor_task_create_button') }}
            </button>
          </div>
        </div>
      </div>
      </section>
    </section>

    <Teleport defer :to="groupsTeleportTarget || 'body'" :disabled="!groupsTeleportTarget">
      <section
        v-order-entry-title
        class="twitter-monitor-task-config twitter-monitor-task-config--detached-groups"
        @pointerover="showTaskConfigTooltip"
        @pointermove="moveTaskConfigTooltip"
        @pointerleave="hideTaskConfigTooltip"
        @focusin="showTaskConfigTooltip"
        @focusout="hideTaskConfigTooltip"
      >
        <section class="twitter-monitor-task-config__right">
      <div class="twitter-monitor-task-config__groups-toolbar">
        <button
          type="button"
          class="twitter-monitor-task-config__add-group-pill"
          :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_add_group_tooltip')"
          @click="handleCreateGroup"
        >
          {{ $t('ui.app.text.telegram_monitor_task_add_group_button') }}
        </button>
        <button
          v-if="form.pushEngine === PUSH_ENGINE_X_ACTIVITY_API"
          type="button"
          class="twitter-monitor-task-config__add-group-pill twitter-monitor-task-config__global-keyword-pill"
          :data-position-stats-tooltip="$t('ui.app.text.twitter_monitor_global_keyword_tooltip')"
          @click="openActivityGlobalKeywordModal"
        >
          {{ $t('ui.app.text.twitter_monitor_global_keyword_button') }}
        </button>
      </div>

      <TwitterRemoteStopNotice :pending="remoteStopPending" />
      <div class="twitter-monitor-task-config__groups" :class="{ 'is-loading': loading }">
        <TwitterMonitorTaskGroup
          v-for="group in groupedTasks"
          :key="group.id"
          :group="group"
          :drop-before="groupDropTargetId === group.id && groupDropPlacement === 'before'"
          :drop-after="groupDropTargetId === group.id && groupDropPlacement === 'after'"
          :collapsed="isGroupCollapsed(group)"
          :is-default="group.id === defaultGroupId"
          :editing="editingGroupId === group.id"
          :title-draft="editingGroupId === group.id ? editingGroupTitle : ''"
          :task-dragging="Boolean(draggingTaskId)"
          :empty-drop-target-active="taskDropTargetId === getEmptyTaskDropTargetId(group.id)"
          @drag-over="handleGroupDragOver(group, $event)"
          @drop="handleGroupDrop(group, $event)"
          @drag-start="handleGroupDragStart(group, $event)"
          @drag-end="clearGroupDragState"
          @toggle-collapsed="toggleGroupCollapsed(group)"
          @set-default="handleSetDefaultGroup(group)"
          @update:title-draft="editingGroupTitle = $event"
          @start-edit="startEditGroup(group)"
          @cancel-edit="cancelEditGroup"
          @save-title="saveGroupTitle(group)"
          @delete="handleDeleteGroup(group)"
          @task-drag-over="handleGroupTaskDragOver(group, $event)"
          @task-drop="handleGroupTaskDrop(group, $event)"
        >
            <TwitterMonitorTaskCard
              v-for="task in group.tasks"
              :key="task._ui_key || task.twitter_monitor_task_id"
              :task="task"
              :activity="isActivityTask(task)"
              :optimistic="isOptimisticTwitterMonitorTask(task)"
              :editing-alias="editingTaskId === task.twitter_monitor_task_id"
              :settings-saving="settingsSaving"
              :limit-reached="isTaskLimitReached(task)"
              :start-blocked="isTaskStartBlocked(task)"
              :toggling="isTwitterMonitorTaskToggling(task)"
              :summary="isTwitterTaskCardCollapsed(task) ? null : getTaskCardSummary(task)"
              :alias="editingTaskId === task.twitter_monitor_task_id ? editingTaskAlias : ''"
              @update:alias="editingTaskAlias = $event"
              @alias-input="setTaskAliasInputRef(task.twitter_monitor_task_id, $event)"
              @edit-alias="startEditTaskAlias(task)"
              @cancel-alias="cancelEditTaskAlias"
              @save-alias="saveTaskAlias(task)"
              @drag-start="handleTaskDragStart(task, $event)"
              @toggle-collapsed="toggleTwitterTaskCardCollapsed(task)"
              @open-settings="openTaskSettings(task)"
              @copy-to-form="copyTaskToForm(task)"
              @copy-id="copyTwitterMonitorTaskId(task)"
              @toggle-enabled="handleToggleTask(task)"
              @delete="handleDeleteTask(task)"
              @updated="replaceTwitterMonitorTask"
              :focused="highlightedTaskId === task.twitter_monitor_task_id"
              :disabled="task.enabled === false"
              :dragging="draggingTaskId === task.twitter_monitor_task_id"
              :collapsed="isTwitterTaskCardCollapsed(task)"
              :drop-before="taskDropTargetId === task.twitter_monitor_task_id && taskDropPlacement === 'before'"
              :drop-after="taskDropTargetId === task.twitter_monitor_task_id && taskDropPlacement === 'after'"
              @drag-over="handleTaskDragOver(group, task, $event)"
              @drop="handleTaskDrop(group, task, $event)"
            >
              <TwitterMonitorTaskSettingsModal
                v-if="settingsTaskId === task.twitter_monitor_task_id"
                :title="$t('ui.app.text.twitter_monitor_task_settings_title')"
                :save-disabled="settingsSaving || (settingsActivityKeywordActive && !keywordTextIsValid(settingsActivityKeywordTexts.blacklist, settingsActivityKeywordTexts.whitelist))"
                :compact-body="!isActivityTask(task) || !settingsActivityKeywordActive"
                @close="closeTaskSettings"
                @save="saveTaskSettings"
              >
                <div class="twitter-monitor-task-card__settings-budget-row">
                  <label class="twitter-monitor-task-card__settings-label">
                    {{ $t(getTaskLimitLabelKeyByMode(getTaskLimitMode(task))) }}
                  </label>
                  <div
                    class="twitter-monitor-task-config__budget-input twitter-monitor-task-config__budget-input--compact"
                    :class="{ 'input-wrapper disabled': isTaskBudgetLocked(task) }"
                  >
                    <input
                      type="text"
                      :inputmode="getTaskLimitInputMode(getTaskLimitMode(task))"
                      autocomplete="off"
                      :value="isTaskBudgetLocked(task) ? 0 : settingsBudgetDraft"
                      :disabled="settingsSaving || isTaskBudgetLocked(task)"
                      :placeholder="getSettingsBudgetPlaceholder(task)"
                      @input="handleSettingsBudgetInput"
                      @blur="handleSettingsBudgetBlur"
                    />
                    <span class="twitter-monitor-task-config__budget-unit">
                      {{ getTaskLimitUnitText(getTaskLimitMode(task)) }}
                    </span>
                  </div>
                </div>
                <div
                  v-if="isActivityTask(task)"
                  class="twitter-monitor-task-card__settings-top-row"
                >
                  <span class="twitter-monitor-task-card__settings-filter-label">
                    {{ $t('ui.app.text.twitter_monitor_activity_keyword_filter_title') }}
                  </span>
                  <div
                    class="radio-options-group twitter-monitor-task-card__settings-mode-group"
                    :class="{ 'disabled-mode': !settingsActivityKeywordAllowed }"
                  >
                    <label
                      v-for="option in settingsActivityKeywordFilterOptions"
                      :key="option.id"
                    >
                      <input
                        type="radio"
                        :name="`twitter-monitor-task-settings-activity-keyword-${task.twitter_monitor_task_id}`"
                        :value="option.id"
                        :checked="(settingsActivityKeywordActive ? 'on' : 'off') === option.id"
                        :disabled="settingsSaving || !settingsActivityKeywordAllowed"
                        @change="setSettingsActivityKeywordMode(option.id)"
                      />
                      {{ option.label }}
                    </label>
                  </div>
                  <div class="twitter-monitor-task-card__settings-toggle-group">
                    <FloatingTooltip
                      placement="top"
                      align="center"
                      tooltip-class="dense-floating-tooltip"
                      trigger-tag="span"
                      trigger-class="twitter-monitor-task-card__settings-toggle-tooltip-trigger"
                    >
                      <button
                        type="button"
                        class="twitter-monitor-task-card__settings-inline-toggle-btn"
                        :class="{ 'is-active': settingsActivityMediaDownloadAllowed && settingsMediaDownload }"
                        :aria-pressed="settingsActivityMediaDownloadAllowed && settingsMediaDownload"
                        :aria-label="$t('ui.app.text.twitter_monitor_task_media_download')"
                        :disabled="settingsSaving || !settingsActivityMediaDownloadAllowed"
                        @click="toggleSettingsMediaDownload"
                      >
                        <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                          <path d="M8.5 10C9.32843 10 10 9.32843 10 8.5C10 7.67157 9.32843 7 8.5 7C7.67157 7 7 7.67157 7 8.5C7 9.32843 7.67157 10 8.5 10Z" fill="currentColor"></path>
                          <path fill-rule="evenodd" clip-rule="evenodd" d="M11.0055 2H12.9945C14.3805 1.99999 15.4828 1.99999 16.3716 2.0738C17.2819 2.14939 18.0575 2.30755 18.7658 2.67552C19.8617 3.24477 20.7552 4.1383 21.3245 5.23415C21.6925 5.94253 21.8506 6.71811 21.9262 7.62839C22 8.5172 22 9.61946 22 11.0054V12.9945C22 13.6854 22 14.306 21.9909 14.8646C22.0049 14.9677 22.0028 15.0726 21.9846 15.175C21.9741 15.6124 21.9563 16.0097 21.9262 16.3716C21.8506 17.2819 21.6925 18.0575 21.3245 18.7658C20.7552 19.8617 19.8617 20.7552 18.7658 21.3245C18.0575 21.6925 17.2819 21.8506 16.3716 21.9262C15.4828 22 14.3805 22 12.9946 22H11.0055C9.61955 22 8.5172 22 7.62839 21.9262C6.71811 21.8506 5.94253 21.6925 5.23415 21.3245C4.43876 20.9113 3.74996 20.3273 3.21437 19.6191C3.20423 19.6062 3.19444 19.5932 3.185 19.5799C2.99455 19.3238 2.82401 19.0517 2.67552 18.7658C2.30755 18.0575 2.14939 17.2819 2.0738 16.3716C1.99999 15.4828 1.99999 14.3805 2 12.9945V11.0055C1.99999 9.61949 1.99999 8.51721 2.0738 7.62839C2.14939 6.71811 2.30755 5.94253 2.67552 5.23415C3.24477 4.1383 4.1383 3.24477 5.23415 2.67552C5.94253 2.30755 6.71811 2.14939 7.62839 2.0738C8.51721 1.99999 9.61949 1.99999 11.0055 2ZM20 11.05V12.5118L18.613 11.065C17.8228 10.2407 16.504 10.2442 15.7182 11.0727L11.0512 15.9929L9.51537 14.1359C8.69326 13.1419 7.15907 13.1746 6.38008 14.2028L4.19042 17.0928C4.13682 16.8463 4.09606 16.5568 4.06694 16.2061C4.0008 15.4097 4 14.3905 4 12.95V11.05C4 9.60949 4.0008 8.59025 4.06694 7.79391C4.13208 7.00955 4.25538 6.53142 4.45035 6.1561C4.82985 5.42553 5.42553 4.82985 6.1561 4.45035C6.53142 4.25538 7.00955 4.13208 7.79391 4.06694C8.59025 4.0008 9.60949 4 11.05 4H12.95C14.3905 4 15.4097 4.0008 16.2061 4.06694C16.9905 4.13208 17.4686 4.25538 17.8439 4.45035C18.5745 4.82985 19.1702 5.42553 19.5497 6.1561C19.7446 6.53142 19.8679 7.00955 19.9331 7.79391C19.9992 8.59025 20 9.60949 20 11.05ZM6.1561 19.5497C5.84198 19.3865 5.55279 19.1833 5.295 18.9467L7.97419 15.4106L9.51005 17.2676C10.2749 18.1924 11.6764 18.24 12.5023 17.3693L17.1693 12.449L19.9782 15.3792C19.9683 15.6812 19.9539 15.9547 19.9331 16.2061C19.8679 16.9905 19.7446 17.4686 19.5497 17.8439C19.1702 18.5745 18.5745 19.1702 17.8439 19.5497C17.4686 19.7446 16.9905 19.8679 16.2061 19.9331C15.4097 19.9992 14.3905 20 12.95 20H11.05C9.60949 20 8.59025 19.9992 7.79391 19.9331C7.00955 19.8679 6.53142 19.7446 6.1561 19.5497Z" fill="currentColor"></path>
                        </svg>
                      </button>
                      <template #content>
                        <div class="tt-desc twitter-monitor-task-card__settings-toggle-tooltip">
                          {{ settingsMediaDownloadTooltip }}
                        </div>
                      </template>
                    </FloatingTooltip>
                  </div>
                  <span
                    v-if="!settingsActivityKeywordAllowed"
                    class="twitter-monitor-task-card__settings-lock-hint"
                  >
                    {{ $t('ui.app.text.twitter_monitor_activity_keyword_filter_locked_short') }}
                  </span>
                </div>
                <TwitterActivityDeletedPostIdField
                  v-if="isActivityTask(task) && showSettingsDeletedPostId"
                  v-model="settingsDeletedPostId"
                  :disabled="settingsSaving"
                />
                <div
                  v-if="isActivityTask(task) && settingsActivityKeywordActive"
                  class="twitter-monitor-task-card__settings-keyword-grid"
                >
                  <div class="twitter-monitor-task-card__settings-keyword-field">
                    <label class="twitter-monitor-task-card__settings-label">
                      {{ $t('ui.app.text.telegram_monitor_task_settings_blacklist_field') }}
                    </label>
                    <div class="twitter-monitor-task-card__settings-keyword-scroll">
                      <div class="twitter-monitor-task-card__settings-textarea-shell">
                        <pre
                          :ref="setSettingsActivityBlacklistKeywordHighlightRef"
                          class="twitter-monitor-task-card__settings-textarea twitter-monitor-task-card__settings-textarea-highlight"
                          aria-hidden="true"
                        ><span
                          v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(settingsActivityKeywordTexts.blacklist)"
                          :key="`twitter-monitor-settings-activity-blacklist-keyword-input-segment-${segmentIndex}`"
                          :class="[
                            'twitter-monitor-task-card__settings-textarea-highlight-segment',
                            `is-${segment.type}`,
                          ]"
                        >{{ segment.text }}</span></pre>
                        <textarea
                          :ref="setSettingsActivityBlacklistKeywordTextareaRef"
                          v-model="settingsActivityKeywordTexts.blacklist"
                          class="twitter-monitor-task-card__settings-textarea twitter-monitor-task-card__settings-textarea-input"
                          rows="1"
                          :disabled="settingsSaving"
                          :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
                          @input="syncSettingsActivityKeywordTextareaHeight"
                        ></textarea>
                      </div>
                      <pre
                        v-if="showSettingsActivityGlobalKeywordText.blacklist"
                        class="twitter-monitor-task-card__settings-global-keyword-text"
                      >{{ activityGlobalKeywordTexts.blacklist }}</pre>
                    </div>
                  </div>
                  <div class="twitter-monitor-task-card__settings-keyword-field">
                    <label class="twitter-monitor-task-card__settings-label is-right">
                      {{ $t('ui.app.text.telegram_monitor_task_settings_whitelist_field') }}
                    </label>
                    <div class="twitter-monitor-task-card__settings-keyword-scroll">
                      <div class="twitter-monitor-task-card__settings-textarea-shell">
                        <pre
                          :ref="setSettingsActivityWhitelistKeywordHighlightRef"
                          class="twitter-monitor-task-card__settings-textarea twitter-monitor-task-card__settings-textarea-highlight"
                          aria-hidden="true"
                        ><span
                          v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(settingsActivityKeywordTexts.whitelist)"
                          :key="`twitter-monitor-settings-activity-whitelist-keyword-input-segment-${segmentIndex}`"
                          :class="[
                            'twitter-monitor-task-card__settings-textarea-highlight-segment',
                            `is-${segment.type}`,
                          ]"
                        >{{ segment.text }}</span></pre>
                        <textarea
                          :ref="setSettingsActivityWhitelistKeywordTextareaRef"
                          v-model="settingsActivityKeywordTexts.whitelist"
                          class="twitter-monitor-task-card__settings-textarea twitter-monitor-task-card__settings-textarea-input"
                          rows="1"
                          :disabled="settingsSaving"
                          :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
                          @input="syncSettingsActivityKeywordTextareaHeight"
                        ></textarea>
                      </div>
                      <pre
                        v-if="showSettingsActivityGlobalKeywordText.whitelist"
                        class="twitter-monitor-task-card__settings-global-keyword-text"
                      >{{ activityGlobalKeywordTexts.whitelist }}</pre>
                    </div>
                  </div>
                </div>
                <MonitorKeywordRulePreview
                  v-if="isActivityTask(task) && settingsActivityKeywordActive"
                  compact-title
                  :blacklist-text="settingsActivityKeywordTexts.blacklist"
                  :whitelist-text="settingsActivityKeywordTexts.whitelist"
                  :blacklist="settingsActivityUseGlobalKeywords ? twitterMonitorGlobalKeywords.blacklistKeywords : []"
                  :whitelist="settingsActivityUseGlobalKeywords ? twitterMonitorGlobalKeywords.whitelistKeywords : []"
                />
                <template #footer-leading>
                  <FloatingTooltip
                    v-if="isActivityTask(task)"
                    placement="top"
                    align="start"
                    width="330px"
                    tooltip-class="dense-floating-tooltip"
                    trigger-tag="span"
                    trigger-class="twitter-monitor-task-card__global-influence-tooltip-trigger"
                  >
                    <button
                      type="button"
                      class="twitter-monitor-task-card__global-influence-btn"
                      :class="{ 'is-muted': !settingsActivityUseGlobalKeywords }"
                      :aria-pressed="!settingsActivityUseGlobalKeywords"
                      :disabled="settingsSaving || !settingsActivityKeywordActive"
                      @click="settingsActivityUseGlobalKeywords = !settingsActivityUseGlobalKeywords"
                    >
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M0 0h24v24H0z" fill="none" />
                        <path d="M12 22C6.477 22 2 17.523 2 12S6.477 2 12 2s10 4.477 10 10-4.477 10-10 10zm-2.29-2.333A17.9 17.9 0 0 1 8.027 13H4.062a8.008 8.008 0 0 0 5.648 6.667zM10.03 13c.151 2.439.848 4.73 1.97 6.752A15.905 15.905 0 0 0 13.97 13h-3.94zm9.908 0h-3.965a17.9 17.9 0 0 1-1.683 6.667A8.008 8.008 0 0 0 19.938 13zM4.062 11h3.965A17.9 17.9 0 0 1 9.71 4.333 8.008 8.008 0 0 0 4.062 11zm5.969 0h3.938A15.905 15.905 0 0 0 12 4.248 15.905 15.905 0 0 0 10.03 11zm4.259-6.667A17.9 17.9 0 0 1 15.973 11h3.965a8.008 8.008 0 0 0-5.648-6.667z" />
                        <line
                          v-if="!settingsActivityUseGlobalKeywords"
                          x1="4.2"
                          y1="4.2"
                          x2="19.8"
                          y2="19.8"
                        />
                      </svg>
                    </button>
                    <template #content>
                      <div class="tt-desc twitter-monitor-task-card__global-influence-tooltip">
                        <p>
                          {{ $t('ui.app.text.telegram_monitor_task_global_keyword_influence_prefix') }}
                          <span
                            class="twitter-monitor-task-card__global-influence-state"
                            :class="{ 'is-muted': !settingsActivityUseGlobalKeywords }"
                          >
                            {{ $t(settingsActivityGlobalKeywordInfluenceStateTextKey) }}
                          </span>
                        </p>
                        <p v-if="settingsActivityUseGlobalKeywords && settingsActivityKeywordActive">
                          {{ $t('ui.app.text.twitter_monitor_task_global_keyword_influence_desc') }}
                        </p>
                      </div>
                    </template>
                  </FloatingTooltip>
                </template>
              </TwitterMonitorTaskSettingsModal>
            </TwitterMonitorTaskCard>
        </TwitterMonitorTaskGroup>
      </div>
        </section>
      </section>
    </Teleport>
    <TelegramMonitorTaskSettingsModal
      v-if="showActivityGlobalKeywordModal"
      :title="$t('ui.app.text.twitter_monitor_global_keyword_title')"
      title-icon="global-keyword"
      :save-disabled="activityGlobalKeywordSaving || !keywordTextIsValid(activityGlobalKeywordDraft.blacklistText, activityGlobalKeywordDraft.whitelistText)"
      @close="closeActivityGlobalKeywordModal"
      @save="saveActivityGlobalKeywordSettings"
    >
      <div class="twitter-monitor-task-config__global-keyword-grid">
        <div class="twitter-monitor-task-config__global-keyword-field">
          <label class="twitter-monitor-task-config__global-keyword-label">
            {{ $t('ui.app.text.twitter_monitor_global_keyword_blacklist_field') }}
          </label>
          <div class="twitter-monitor-task-config__global-keyword-textarea-shell">
            <pre
              ref="activityGlobalKeywordBlacklistHighlightRef"
              class="twitter-monitor-task-config__global-keyword-textarea twitter-monitor-task-config__keyword-textarea-highlight"
              aria-hidden="true"
            ><span
              v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(activityGlobalKeywordDraft.blacklistText)"
              :key="`twitter-monitor-global-blacklist-keyword-input-segment-${segmentIndex}`"
              :class="[
                'twitter-monitor-task-config__keyword-textarea-highlight-segment',
                `is-${segment.type}`,
              ]"
            >{{ segment.text }}</span></pre>
            <textarea
              ref="activityGlobalKeywordBlacklistTextareaRef"
              class="twitter-monitor-task-config__global-keyword-textarea twitter-monitor-task-config__keyword-textarea-input"
              rows="3"
              :disabled="activityGlobalKeywordSaving"
              :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
              :value="activityGlobalKeywordDraft.blacklistText"
              @input="setActivityGlobalKeywordText('blacklist', $event)"
              @scroll="syncTwitterMonitorActivityKeywordTextareaHighlightScroll(activityGlobalKeywordBlacklistTextareaRef, activityGlobalKeywordBlacklistHighlightRef)"
            ></textarea>
          </div>
        </div>
        <div class="twitter-monitor-task-config__global-keyword-field">
          <label class="twitter-monitor-task-config__global-keyword-label is-right">
            {{ $t('ui.app.text.twitter_monitor_global_keyword_whitelist_field') }}
          </label>
          <div class="twitter-monitor-task-config__global-keyword-textarea-shell">
            <pre
              ref="activityGlobalKeywordWhitelistHighlightRef"
              class="twitter-monitor-task-config__global-keyword-textarea twitter-monitor-task-config__keyword-textarea-highlight"
              aria-hidden="true"
            ><span
              v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(activityGlobalKeywordDraft.whitelistText)"
              :key="`twitter-monitor-global-whitelist-keyword-input-segment-${segmentIndex}`"
              :class="[
                'twitter-monitor-task-config__keyword-textarea-highlight-segment',
                `is-${segment.type}`,
              ]"
            >{{ segment.text }}</span></pre>
            <textarea
              ref="activityGlobalKeywordWhitelistTextareaRef"
              class="twitter-monitor-task-config__global-keyword-textarea twitter-monitor-task-config__keyword-textarea-input"
              rows="3"
              :disabled="activityGlobalKeywordSaving"
              :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
              :value="activityGlobalKeywordDraft.whitelistText"
              @input="setActivityGlobalKeywordText('whitelist', $event)"
              @scroll="syncTwitterMonitorActivityKeywordTextareaHighlightScroll(activityGlobalKeywordWhitelistTextareaRef, activityGlobalKeywordWhitelistHighlightRef)"
            ></textarea>
          </div>
        </div>
      </div>
      <MonitorKeywordRulePreview
        compact-title
        :blacklist-text="activityGlobalKeywordDraft.blacklistText"
        :whitelist-text="activityGlobalKeywordDraft.whitelistText"
      />
    </TelegramMonitorTaskSettingsModal>
    <Teleport to="body">
      <div
        v-if="taskConfigTooltip.visible"
        class="twitter-monitor-task-config__floating-tooltip"
        :style="{
          left: `${taskConfigTooltip.left}px`,
          top: `${taskConfigTooltip.top}px`,
        }"
        @pointerenter="handleTaskConfigTooltipEnter"
        @pointerleave="handleTaskConfigTooltipLeave"
      >
        {{ taskConfigTooltip.text }}
      </div>
    </Teleport>
  </div>
</template>

<style scoped src="./twitter-monitor-task-layout.css"></style>
<style scoped src="./twitter-monitor-task-buttons.css"></style>
<style scoped src="./twitter-monitor-task-form.css"></style>
<style scoped src="./twitter-monitor-task-settings.css"></style>
<style scoped src="./twitter-monitor-task-form-details.css"></style>
<style scoped src="@/assets/styles/filter-select.css"></style>
<style scoped src="./twitter-monitor-tooltip-tokens.css"></style>
<style scoped src="@/assets/styles/more-toggle.css"></style>
