<script setup>
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onDeactivated,
  reactive,
  ref,
  watch,
} from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import TelegramMonitorTaskCard from '@/components/telegramMonitor/TelegramMonitorTaskCard.vue'
import TelegramMonitorTaskSettingsModal from '@/components/telegramMonitor/TelegramMonitorTaskSettingsModal.vue'
import {
  buildTelegramMonitorKeywordInputSegments,
  buildTelegramMonitorMixedKeywordChipRows,
  buildTelegramMonitorKeywordText,
  flattenTelegramMonitorKeywordRows,
  mergeTelegramMonitorKeywordRows,
  parseTelegramMonitorKeywordText,
  removeTelegramMonitorKeywordField,
} from '@/components/telegramMonitor/telegramMonitorKeywordText'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import {
  createDocumentPointerDragController,
  resolveLooseVerticalDropTarget,
} from '@/composables/shared/useLooseVerticalDragDrop'
import {
  createTelegramMonitorTask,
  createTelegramMonitorTaskGroup,
  deleteTelegramMonitorTask,
  deleteTelegramMonitorTaskGroup,
  fetchTelegramMonitorGlobalKeywords,
  fetchTelegramMonitorTasks,
  normalizeTelegramMonitorGlobalKeywords,
  saveTelegramMonitorGlobalKeywords,
  saveTelegramMonitorTaskGroupLayout,
  updateTelegramMonitorTask,
  updateTelegramMonitorTaskGroup,
} from '@/components/telegramMonitor/telegramMonitorTaskService'

const props = defineProps({
  selectedAccountId: { type: String, default: '' },
  accounts: { type: Array, default: () => [] },
  cards: { type: Object, default: () => ({ groups: [], channels: [], privateChats: [], bots: [] }) },
  avatarUrls: { type: Object, default: () => ({}) },
  groupsTeleportTarget: { type: String, default: '' },
})

const TELEGRAM_MONITOR_BOT_MARKER = '🤖'
const TELEGRAM_MONITOR_ANONYMOUS_ICON_HTML = `
<svg viewBox="0 0 24 24" fill="none" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">
  <path fill-rule="evenodd" clip-rule="evenodd" d="M4.6138 8.54479L4.1875 10.25H2C1.58579 10.25 1.25 10.5858 1.25 11C1.25 11.4142 1.58579 11.75 2 11.75H22C22.4142 11.75 22.75 11.4142 22.75 11C22.75 10.5858 22.4142 10.25 22 10.25H19.8125L19.3862 8.54479C18.8405 6.36211 18.5677 5.27077 17.7539 4.63538C16.9401 4 15.8152 4 13.5653 4H10.4347C8.1848 4 7.05988 4 6.24609 4.63538C5.43231 5.27077 5.15947 6.36211 4.6138 8.54479ZM6.5 21C8.12316 21 9.48826 19.8951 9.88417 18.3963L10.9938 17.8415C11.6272 17.5248 12.3728 17.5248 13.0062 17.8415L14.1158 18.3963C14.5117 19.8951 15.8768 21 17.5 21C19.433 21 21 19.433 21 17.5C21 15.567 19.433 14 17.5 14C15.8399 14 14.4498 15.1558 14.0903 16.7065L13.6771 16.4999C12.6213 15.972 11.3787 15.972 10.3229 16.4999L9.90967 16.7065C9.55023 15.1558 8.16009 14 6.5 14C4.567 14 3 15.567 3 17.5C3 19.433 4.567 21 6.5 21Z" fill="currentColor"/>
</svg>
`

const TELEGRAM_MONITOR_KEYWORD_BLACKLIST_DRAFT_STORAGE_KEY = 'telegram_monitor_keyword_blacklist_field_draft'
const TELEGRAM_MONITOR_KEYWORD_WHITELIST_DRAFT_STORAGE_KEY = 'telegram_monitor_keyword_whitelist_field_draft'
const TELEGRAM_MONITOR_TASK_MESSAGE_RECORD_DEFAULT_STORAGE_KEY = 'telegram_monitor_task_message_record_default'
const TELEGRAM_MONITOR_TASK_MEDIA_DOWNLOAD_DEFAULT_STORAGE_KEY = 'telegram_monitor_task_media_download_default'
const TELEGRAM_MONITOR_TASK_KEYWORD_FILTER_ENABLED_STORAGE_KEY = 'telegram_monitor_task_keyword_filter_enabled'
const TELEGRAM_MONITOR_KEYWORD_TEXTAREA_VISIBLE_ROWS = 5
const TELEGRAM_MONITOR_TASK_JUMP_HIGHLIGHT_MS = 3000
const TELEGRAM_MONITOR_CUSTOM_TOOLTIP_HIDE_DELAY_MS = 180

const readTelegramMonitorBooleanStorage = (key, fallback) => {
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

const writeTelegramMonitorBooleanStorage = (key, value) => {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(key, value ? 'true' : 'false')
  } catch {
    // ignore localStorage persistence failures
  }
}

const readDefaultMessageRecord = () =>
  readTelegramMonitorBooleanStorage(TELEGRAM_MONITOR_TASK_MESSAGE_RECORD_DEFAULT_STORAGE_KEY, true)

const readDefaultMediaDownload = () =>
  readTelegramMonitorBooleanStorage(TELEGRAM_MONITOR_TASK_MEDIA_DOWNLOAD_DEFAULT_STORAGE_KEY, false)

const readDefaultKeywordFilterEnabled = () =>
  readTelegramMonitorBooleanStorage(TELEGRAM_MONITOR_TASK_KEYWORD_FILTER_ENABLED_STORAGE_KEY, false)

const readKeywordDraftStorage = (key) => {
  if (typeof localStorage === 'undefined') return ''
  try {
    return String(localStorage.getItem(key) || '')
  } catch {
    return ''
  }
}

const writeKeywordDraftStorage = (key, value) => {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(key, String(value ?? ''))
  } catch {
    // ignore localStorage persistence failures
  }
}

const buildTelegramMonitorKeywordFormulaSegments = (formula) => {
  const segments = []
  let text = ''
  let term = ''
  let insideTerm = false

  const pushText = () => {
    if (text) {
      segments.push({ type: 'text', text })
      text = ''
    }
  }

  String(formula || '').split('').forEach((char) => {
    if (insideTerm) {
      if (char === ']') {
        segments.push({ type: 'term', text: term })
        term = ''
        insideTerm = false
        return
      }
      term += char
      return
    }

    if (char === '[') {
      pushText()
      insideTerm = true
      return
    }

    text += char
  })

  if (insideTerm) text += `[${term}`
  pushText()
  return segments
}

const blacklistKeywordRows = ref([])
const whitelistKeywordRows = ref([])
const blacklistKeywordDraft = ref(readKeywordDraftStorage(TELEGRAM_MONITOR_KEYWORD_BLACKLIST_DRAFT_STORAGE_KEY))
const whitelistKeywordDraft = ref(readKeywordDraftStorage(TELEGRAM_MONITOR_KEYWORD_WHITELIST_DRAFT_STORAGE_KEY))
const blacklistKeywordDraftTextareaRef = ref(null)
const whitelistKeywordDraftTextareaRef = ref(null)
const blacklistKeywordDraftHighlightRef = ref(null)
const whitelistKeywordDraftHighlightRef = ref(null)
const telegramMonitorGlobalKeywords = ref(normalizeTelegramMonitorGlobalKeywords({}))
const showGlobalKeywordModal = ref(false)
const globalKeywordDraft = reactive({
  blacklistText: '',
  whitelistText: '',
})
const globalKeywordBlacklistTextareaRef = ref(null)
const globalKeywordWhitelistTextareaRef = ref(null)
const globalKeywordBlacklistHighlightRef = ref(null)
const globalKeywordWhitelistHighlightRef = ref(null)
const globalKeywordSaving = ref(false)
const taskGroups = ref([])
const tasks = ref([])
const defaultGroupId = ref('')
const loading = ref(false)
const saving = ref(false)
const editingGroupId = ref('')
const editingGroupTitle = ref('')
const draggingGroupId = ref('')
const groupDropTargetId = ref('')
const groupDropPlacement = ref('after')
const draggingTaskId = ref('')
const taskDropTargetGroupId = ref('')
const taskDropTargetId = ref('')
const taskDropPlacement = ref('after')
const taskJumpHighlightId = ref('')
const topicDropdownOpen = ref(false)
const topicSelectRef = ref(null)
const taskConfigTooltip = ref({
  visible: false,
  text: '',
  left: 0,
  top: 0,
})
let taskPollingTimer = null
let taskPollingActive = false
let taskPollingRequestActive = false
let pendingTaskJumpId = ''
let taskJumpHighlightTimer = null
let optimisticTelegramMonitorTaskSeq = 0
let taskConfigTooltipHideTimer = null
let taskConfigTooltipTargetHovered = false
let taskConfigTooltipHovered = false

const form = reactive({
  senderOption: 'anonymous',
  targetKind: 'group',
  targetCardId: '',
  topicMatchMode: 'all',
  topicIds: [],
  keywordEnabled: readDefaultKeywordFilterEnabled(),
  messageRecord: readDefaultMessageRecord(),
  mediaDownload: readDefaultMediaDownload(),
})

const accountMap = computed(() => {
  const nextMap = new Map()
  props.accounts.forEach((account) => {
    if (account?.id) nextMap.set(String(account.id), account)
  })
  return nextMap
})

const selectedAccountName = computed(() => {
  const account = accountMap.value.get(props.selectedAccountId)
  return account?.nickname || account?.name || account?.accountId || props.selectedAccountId
})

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
  }, TELEGRAM_MONITOR_CUSTOM_TOOLTIP_HIDE_DELAY_MS)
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

function handleTopicDropdownDocumentClick(event) {
  if (!topicDropdownOpen.value) return
  const target = event?.target
  if (topicSelectRef.value?.contains?.(target)) return
  topicDropdownOpen.value = false
}

const filterCards = (items) =>
  (Array.isArray(items) ? items : []).filter(
    (card) => String(card?.telegram_account_id || '').trim() === props.selectedAccountId,
  )

const mergeCards = (...cardGroups) => {
  const seen = new Set()
  return cardGroups.flatMap((items) => (Array.isArray(items) ? items : [])).filter((card) => {
    const cardId = String(card?.telegram_card_id || '').trim()
    if (!cardId || seen.has(cardId)) return false
    seen.add(cardId)
    return true
  })
}

const normalizeTelegramCardKind = (card) => {
  const cardType = String(card?.telegram_card_type || '').trim().toLowerCase()
  if (cardType === 'group' || cardType === 'channel') return cardType
  return 'private_chat'
}

const isBotCard = (card) =>
  Boolean(card?.telegram_is_bot) || String(card?.telegram_card_type || '').trim().toLowerCase() === 'bot'

const groupCards = computed(() => filterCards(props.cards.groups))
const channelCards = computed(() => filterCards(props.cards.channels))
const userCards = computed(() => mergeCards(filterCards(props.cards.privateChats), filterCards(props.cards.bots)))

const allCards = computed(() => [
  ...userCards.value,
  ...channelCards.value,
  ...groupCards.value,
])

const cardMap = computed(() => {
  const nextMap = new Map()
  allCards.value.forEach((card) => {
    const cardId = String(card?.telegram_card_id || '').trim()
    if (cardId) nextMap.set(cardId, card)
  })
  return nextMap
})

const cardOption = (card, metaLabel = '') => {
  const cardId = String(card?.telegram_card_id || '').trim()
  return {
    value: cardId,
    label: String(card?.telegram_card_nickname || card?.telegram_object_name || card?.telegram_official_id || '').trim(),
    avatarUrl: String(props.avatarUrls[cardId] || '').trim(),
    iconText: isBotCard(card) ? TELEGRAM_MONITOR_BOT_MARKER : '',
    metaLabel,
  }
}

const monitorObjectCardOptions = (cards, metaLabelKey, dividerAfterLast) =>
  cards.map((card, index) => ({
    ...cardOption(card, tGlobal(metaLabelKey)),
    dividerAfter: Boolean(dividerAfterLast) && index === cards.length - 1,
  }))

const monitorObjectOptions = computed(() => {
  const userOptions = monitorObjectCardOptions(
    userCards.value,
    'ui.app.text.telegram_monitor_task_object_kind_user',
    channelCards.value.length > 0 || groupCards.value.length > 0,
  )
  const channelOptions = monitorObjectCardOptions(
    channelCards.value,
    'ui.app.text.telegram_monitor_task_object_kind_channel',
    groupCards.value.length > 0,
  )
  const groupOptions = monitorObjectCardOptions(
    groupCards.value,
    'ui.app.text.telegram_monitor_task_object_kind_group',
    false,
  )
  return [
    {
      value: 'anonymous',
      label: tGlobal('ui.app.text.telegram_monitor_task_sender_anonymous'),
      iconHtml: TELEGRAM_MONITOR_ANONYMOUS_ICON_HTML,
      className: 'telegram-monitor-task-config__option--anonymous',
      dividerAfter: true,
    },
    ...userOptions,
    ...channelOptions,
    ...groupOptions,
  ]
})

const targetKindOptions = computed(() => [
  { id: 'group', labelKey: 'ui.app.text.telegram_monitor_task_path_group' },
  { id: 'channel', labelKey: 'ui.app.text.telegram_monitor_task_path_channel' },
  { id: 'private_chat', labelKey: 'ui.app.text.telegram_monitor_task_path_private_chat' },
])

const selectedMonitorObjectCard = computed(() => cardMap.value.get(form.senderOption) || null)

const monitorObjectKind = computed(() => {
  if (form.senderOption === 'anonymous') return 'anonymous'
  return normalizeTelegramCardKind(selectedMonitorObjectCard.value)
})

const lockedTargetKind = computed(() => {
  if (monitorObjectKind.value === 'anonymous') return 'group'
  if (monitorObjectKind.value === 'channel') return 'channel'
  if (monitorObjectKind.value === 'group') return 'group'
  return ''
})

const isTargetKindLocked = computed(() => Boolean(lockedTargetKind.value))
const effectiveTargetKind = computed(() => lockedTargetKind.value || form.targetKind)

const targetOptions = computed(() => {
  if (effectiveTargetKind.value === 'group') return groupCards.value.map((card) => cardOption(card))
  if (effectiveTargetKind.value === 'channel') return channelCards.value.map((card) => cardOption(card))
  return []
})

const showTargetPicker = computed(() => {
  if (effectiveTargetKind.value === 'group') return monitorObjectKind.value !== 'group'
  if (effectiveTargetKind.value === 'channel') return monitorObjectKind.value === 'private_chat'
  return false
})

const showTopicPicker = computed(() => effectiveTargetKind.value === 'group')
const showTargetControls = computed(() => showTargetPicker.value || showTopicPicker.value)
const showSingleTargetControl = computed(() => showTargetPicker.value !== showTopicPicker.value)
const showActionsInTargetRow = computed(() => !showTargetControls.value && Boolean(form.senderOption))

const effectiveTargetCardId = computed(() => {
  if (
    (monitorObjectKind.value === 'private_chat' && effectiveTargetKind.value === 'private_chat')
    || (monitorObjectKind.value === 'channel' && effectiveTargetKind.value === 'channel')
    || (monitorObjectKind.value === 'group' && effectiveTargetKind.value === 'group')
  ) {
    return form.senderOption
  }
  return form.targetCardId
})

const selectedGroupCard = computed(() => {
  if (effectiveTargetKind.value !== 'group') return null
  return cardMap.value.get(effectiveTargetCardId.value) || null
})

const topicOptions = computed(() =>
  (Array.isArray(selectedGroupCard.value?.telegram_topics) ? selectedGroupCard.value.telegram_topics : [])
    .map((topic) => ({
      id: Number(topic.topic_id),
      name: String(topic.name || topic.topic_id),
    }))
    .filter((topic) => Number.isFinite(topic.id)),
)

const filteredTasks = computed(() =>
  tasks.value.filter((task) => {
    return task.telegram_account_id === props.selectedAccountId
  }),
)

const taskMap = computed(() => {
  const nextMap = new Map()
  filteredTasks.value.forEach((task) => nextMap.set(task.telegram_monitor_task_id, task))
  return nextMap
})

const displayGroups = computed(() =>
  taskGroups.value.map((group) => ({
    ...group,
    tasks: group.taskIds.map((taskId) => taskMap.value.get(taskId)).filter(Boolean),
  })),
)

function clearTaskJumpHighlightTimer() {
  if (!taskJumpHighlightTimer) return
  window.clearTimeout(taskJumpHighlightTimer)
  taskJumpHighlightTimer = null
}

function findDisplayGroupByTaskId(taskId) {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return null
  return displayGroups.value.find((group) =>
    group.tasks.some((task) => String(task?.telegram_monitor_task_id || '').trim() === normalizedTaskId),
  ) || null
}

function expandTaskJumpGroupLocally(groupId) {
  const normalizedGroupId = String(groupId || '').trim()
  if (!normalizedGroupId) return
  taskGroups.value = taskGroups.value.map((group) => (
    String(group?.id || '').trim() === normalizedGroupId
      ? { ...group, collapsed: false }
      : group
  ))
}

function findTaskJumpElement(taskId) {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId || typeof document === 'undefined') return null
  return Array.from(document.querySelectorAll('[data-telegram-monitor-task-id]'))
    .find((element) => element?.dataset?.telegramMonitorTaskId === normalizedTaskId) || null
}

async function tryFocusPendingTaskJump() {
  const normalizedTaskId = String(pendingTaskJumpId || '').trim()
  if (!normalizedTaskId) return false
  const group = findDisplayGroupByTaskId(normalizedTaskId)
  if (!group) return false
  if (group.collapsed) {
    expandTaskJumpGroupLocally(group.id)
    await nextTick()
  }
  taskJumpHighlightId.value = normalizedTaskId
  await nextTick()
  const targetElement = findTaskJumpElement(normalizedTaskId)
  if (!(targetElement instanceof HTMLElement)) return false
  targetElement.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' })
  pendingTaskJumpId = ''
  clearTaskJumpHighlightTimer()
  taskJumpHighlightTimer = window.setTimeout(() => {
    taskJumpHighlightId.value = ''
    taskJumpHighlightTimer = null
  }, TELEGRAM_MONITOR_TASK_JUMP_HIGHLIGHT_MS)
  return true
}

async function focusTaskFromHistory(taskId) {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return false
  pendingTaskJumpId = normalizedTaskId
  await nextTick()
  return tryFocusPendingTaskJump()
}

const targetLabelKey = computed(() => {
  if (effectiveTargetKind.value === 'group') return 'ui.app.text.telegram_monitor_task_select_group'
  if (effectiveTargetKind.value === 'channel') return 'ui.app.text.telegram_monitor_task_select_channel'
  return 'ui.app.text.telegram_monitor_task_select_private'
})

const topicSummaryText = computed(() => {
  if (form.topicMatchMode === 'all') return tGlobal('ui.app.text.telegram_monitor_task_topic_all')
  const topicMap = new Map(topicOptions.value.map((topic) => [topic.id, topic.name]))
  const names = form.topicIds.map((topicId) => topicMap.get(Number(topicId))).filter(Boolean)
  return names.length ? names.join(', ') : tGlobal('ui.app.text.telegram_monitor_task_select_topic')
})

const blacklistKeywordFields = computed(() => flattenTelegramMonitorKeywordRows(blacklistKeywordRows.value))
const whitelistKeywordFields = computed(() => flattenTelegramMonitorKeywordRows(whitelistKeywordRows.value))
const keywordChipRows = computed(() =>
  buildTelegramMonitorMixedKeywordChipRows(blacklistKeywordRows.value, whitelistKeywordRows.value),
)
const keywordFilterMode = computed(() => (form.keywordEnabled ? 'on' : 'off'))
const keywordSubmittedFieldCount = computed(() => blacklistKeywordFields.value.length + whitelistKeywordFields.value.length)
const keywordFilterMissingSubmittedFields = computed(() => form.keywordEnabled && keywordSubmittedFieldCount.value === 0)

const canSubmit = computed(() => {
  if (!props.selectedAccountId || !form.senderOption || !effectiveTargetCardId.value) return false
  if (effectiveTargetKind.value === 'group' && form.topicMatchMode === 'selected' && form.topicIds.length === 0) return false
  return true
})

const getTaskId = (task) => String(task?.telegram_monitor_task_id || '').trim()
const isOptimisticTelegramMonitorTask = (task) =>
  Boolean(task?.is_optimistic || task?._is_frontend_optimistic_task)
const normalizeTelegramMonitorTaskSignatureList = (items, numeric = false) =>
  (Array.isArray(items) ? items : [])
    .map((item) => (numeric ? Number(item) : String(item || '').trim()))
    .filter((item) => (numeric ? Number.isFinite(item) : Boolean(item)))
const buildTelegramMonitorTaskSignature = ({
  telegramAccountId = '',
  telegramTaskGroupId = '',
  telegramTargetKind = '',
  telegramTargetCardId = '',
  telegramSenderCardId = '',
  telegramSenderMatchMode = '',
  telegramTopicMatchMode = '',
  telegramTopicIds = [],
  telegramEnableMedia = false,
  telegramEnableMessageRecord = false,
  telegramKeywordMode = 'off',
  telegramKeywordText = '',
  telegramKeywordBlacklistText = '',
  telegramKeywordWhitelistText = '',
  telegramKeywords = [],
  telegramNegativeKeywords = [],
  telegramUseGlobalKeywords = true,
} = {}) =>
  JSON.stringify({
    telegramAccountId: String(telegramAccountId || '').trim(),
    telegramTaskGroupId: String(telegramTaskGroupId || '').trim(),
    telegramTargetKind: String(telegramTargetKind || '').trim(),
    telegramTargetCardId: String(telegramTargetCardId || '').trim(),
    telegramSenderCardId: String(telegramSenderCardId || '').trim(),
    telegramSenderMatchMode: String(telegramSenderMatchMode || '').trim(),
    telegramTopicMatchMode: String(telegramTopicMatchMode || '').trim(),
    telegramTopicIds: normalizeTelegramMonitorTaskSignatureList(telegramTopicIds, true),
    telegramEnableMedia: Boolean(telegramEnableMedia),
    telegramEnableMessageRecord: Boolean(telegramEnableMessageRecord),
    telegramKeywordMode: String(telegramKeywordMode || 'off').trim(),
    telegramKeywordText: String(telegramKeywordText || ''),
    telegramKeywordBlacklistText: String(telegramKeywordBlacklistText || ''),
    telegramKeywordWhitelistText: String(telegramKeywordWhitelistText || ''),
    telegramKeywords: normalizeTelegramMonitorTaskSignatureList(telegramKeywords),
    telegramNegativeKeywords: normalizeTelegramMonitorTaskSignatureList(telegramNegativeKeywords),
    telegramUseGlobalKeywords: Boolean(telegramUseGlobalKeywords),
  })
const buildTelegramMonitorTaskSignatureFromTask = (task) =>
  buildTelegramMonitorTaskSignature({
    telegramAccountId: task?.telegram_account_id,
    telegramTaskGroupId: task?.telegram_task_group_id,
    telegramTargetKind: task?.telegram_target_kind,
    telegramTargetCardId: task?.telegram_target_card_id,
    telegramSenderCardId: task?.telegram_sender_card_id,
    telegramSenderMatchMode: task?.telegram_sender_match_mode,
    telegramTopicMatchMode: task?.telegram_topic_match_mode,
    telegramTopicIds: task?.telegram_topic_ids,
    telegramEnableMedia: task?.telegram_enable_media,
    telegramEnableMessageRecord: task?.telegram_enable_message_record,
    telegramKeywordMode: task?.telegram_keyword_mode,
    telegramKeywordText: task?.telegram_keyword_text,
    telegramKeywordBlacklistText: task?.telegram_keyword_blacklist_text,
    telegramKeywordWhitelistText: task?.telegram_keyword_whitelist_text,
    telegramKeywords: task?.telegram_keywords,
    telegramNegativeKeywords: task?.telegram_negative_keywords,
    telegramUseGlobalKeywords: task?.telegram_use_global_keywords,
  })

const buildTelegramMonitorTaskPayload = () => {
  const isAnonymous = form.senderOption === 'anonymous'
  const isUserObject = monitorObjectKind.value === 'private_chat'
  const senderMatchMode = isAnonymous ? 'anonymous' : isUserObject ? 'sender' : 'any'
  const senderCardId = isUserObject ? form.senderOption : ''
  const telegramTopicMatchMode = effectiveTargetKind.value === 'group' ? form.topicMatchMode : 'all'
  const telegramTopicIds =
    effectiveTargetKind.value === 'group' && form.topicMatchMode === 'selected' ? [...form.topicIds] : []
  const telegramKeywordMode = form.keywordEnabled ? 'on' : 'off'
  const telegramKeywordBlacklistText = form.keywordEnabled ? buildTelegramMonitorKeywordText(blacklistKeywordRows.value) : ''
  const telegramKeywordWhitelistText = form.keywordEnabled ? buildTelegramMonitorKeywordText(whitelistKeywordRows.value) : ''
  return {
    telegramAccountId: props.selectedAccountId,
    telegramTaskGroupId: defaultGroupId.value || taskGroups.value[0]?.id || '',
    telegramTargetKind: effectiveTargetKind.value,
    telegramTargetCardId: effectiveTargetCardId.value,
    telegramSenderCardId: senderCardId,
    telegramSenderMatchMode: senderMatchMode,
    telegramTopicMatchMode,
    telegramTopicIds,
    telegramEnableMedia: form.mediaDownload,
    telegramEnableMessageRecord: form.messageRecord,
    telegramKeywordMode,
    telegramKeywordText: '',
    telegramKeywordBlacklistText,
    telegramKeywordWhitelistText,
    telegramKeywords: form.keywordEnabled ? [...whitelistKeywordFields.value] : [],
    telegramNegativeKeywords: form.keywordEnabled ? [...blacklistKeywordFields.value] : [],
    telegramUseGlobalKeywords: true,
  }
}

const buildOptimisticTelegramMonitorTask = (tempTaskId, payload) => ({
  telegram_monitor_task_id: tempTaskId,
  telegram_task_alias: '',
  telegram_account_id: payload.telegramAccountId,
  telegram_task_group_id: payload.telegramTaskGroupId,
  telegram_target_kind: payload.telegramTargetKind,
  telegram_target_card_id: payload.telegramTargetCardId,
  telegram_sender_card_id: payload.telegramSenderCardId,
  telegram_sender_match_mode: payload.telegramSenderMatchMode,
  telegram_topic_match_mode: payload.telegramTopicMatchMode,
  telegram_topic_ids: [...payload.telegramTopicIds],
  telegram_enable_media: payload.telegramEnableMedia,
  telegram_enable_message_record: payload.telegramEnableMessageRecord,
  telegram_keyword_mode: payload.telegramKeywordMode,
  telegram_keyword_text: payload.telegramKeywordText,
  telegram_keyword_blacklist_text: payload.telegramKeywordBlacklistText,
  telegram_keyword_whitelist_text: payload.telegramKeywordWhitelistText,
  telegram_keywords: [...payload.telegramKeywords],
  telegram_negative_keywords: [...payload.telegramNegativeKeywords],
  telegram_use_global_keywords: payload.telegramUseGlobalKeywords,
  enabled: true,
  status: 'LOADING',
  creation_time: new Date().toISOString(),
  is_optimistic: true,
  _is_frontend_optimistic_task: true,
  _optimistic_signature: buildTelegramMonitorTaskSignature(payload),
  _ui_key: tempTaskId,
})

const insertOptimisticTelegramMonitorTask = (task) => {
  const tempTaskId = getTaskId(task)
  if (!tempTaskId) return
  const targetGroupId = String(task.telegram_task_group_id || defaultGroupId.value || taskGroups.value[0]?.id || '').trim()
  tasks.value = [task, ...tasks.value.filter((item) => getTaskId(item) !== tempTaskId)]
  taskGroups.value = taskGroups.value.map((group) => {
    if (String(group?.id || '').trim() !== targetGroupId) return group
    return {
      ...group,
      collapsed: false,
      taskIds: [tempTaskId, ...group.taskIds.filter((item) => item !== tempTaskId)],
    }
  })
}

const mergeOptimisticTelegramMonitorTasksIntoSnapshot = (snapshot) => {
  const optimisticTasks = tasks.value.filter(isOptimisticTelegramMonitorTask)
  if (!optimisticTasks.length) return snapshot
  const optimisticTaskIds = new Set(optimisticTasks.map(getTaskId).filter(Boolean))
  const optimisticTasksBySignature = new Map()
  optimisticTasks.forEach((task) => {
    const signature = String(task?._optimistic_signature || buildTelegramMonitorTaskSignatureFromTask(task))
    const queue = optimisticTasksBySignature.get(signature) || []
    queue.push(task)
    optimisticTasksBySignature.set(signature, queue)
  })
  const matchedOptimisticTaskIds = new Set()
  const snapshotTasks = snapshot.tasks.map((task) => {
    const signature = buildTelegramMonitorTaskSignatureFromTask(task)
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
    const hasMatchedOptimisticTask = (currentGroup?.taskIds || []).some((taskId) =>
      matchedOptimisticTaskIds.has(taskId),
    )
    const optimisticIds = (currentGroup?.taskIds || []).filter(
      (taskId) => optimisticTaskIds.has(taskId) && !matchedOptimisticTaskIds.has(taskId),
    )
    if (!optimisticIds.length) {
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

const resolveOptimisticTelegramMonitorTask = (tempTaskId, task) => {
  const realTaskId = getTaskId(task)
  if (!tempTaskId || !realTaskId) return
  const tempTask = tasks.value.find((item) => getTaskId(item) === tempTaskId)
  if (!tempTask) {
    const existingRealTask = tasks.value.find((item) => getTaskId(item) === realTaskId)
    if (existingRealTask) {
      tasks.value = tasks.value.map((item) =>
        getTaskId(item) === realTaskId
          ? { ...task, _ui_key: existingRealTask._ui_key || realTaskId }
          : item,
      )
      return
    }
    tasks.value = [{ ...task, _ui_key: realTaskId }, ...tasks.value]
    return
  }
  const resolvedTask = {
    ...task,
    _ui_key: tempTask?._ui_key || tempTaskId,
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
  taskGroups.value = taskGroups.value.map((group) => {
    const nextTaskIds = []
    group.taskIds.forEach((taskId) => {
      const nextTaskId = taskId === tempTaskId ? realTaskId : taskId
      if (!nextTaskIds.includes(nextTaskId)) nextTaskIds.push(nextTaskId)
    })
    return { ...group, taskIds: nextTaskIds }
  })
}

const refreshTelegramMonitorTasksSnapshot = async () => {
  if (taskPollingRequestActive) return
  taskPollingRequestActive = true
  loading.value = true
  try {
    const snapshot = mergeOptimisticTelegramMonitorTasksIntoSnapshot(await fetchTelegramMonitorTasks())
    if (!taskPollingActive) return
    tasks.value = snapshot.tasks
    taskGroups.value = snapshot.groups
    telegramMonitorGlobalKeywords.value = snapshot.globalKeywords
    defaultGroupId.value = snapshot.defaultGroupId || snapshot.groups[0]?.id || ''
  } finally {
    taskPollingRequestActive = false
    loading.value = false
  }
}

const runTelegramMonitorTaskPollingTick = () => {
  return refreshTelegramMonitorTasksSnapshot().catch(() => {})
}

const stopTelegramMonitorTaskPolling = () => {
  if (taskPollingTimer) {
    clearInterval(taskPollingTimer)
    taskPollingTimer = null
  }
  taskPollingActive = false
}

const startTelegramMonitorTaskPolling = () => {
  if (taskPollingActive) return
  taskPollingActive = true
  const initialization = runTelegramMonitorTaskPollingTick()
  taskPollingTimer = setInterval(
    runTelegramMonitorTaskPollingTick,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.TELEGRAM_MONITOR_DATA),
  )
  return initialization
}

const restartTelegramMonitorTaskPolling = () => {
  if (!taskPollingActive) return
  stopTelegramMonitorTaskPolling()
  startTelegramMonitorTaskPolling()
}

const handleTaskPollingSettingsUpdated = (event) => {
  const changedKeys = Array.isArray(event?.detail?.changedKeys) ? event.detail.changedKeys : []
  if (changedKeys.length && !changedKeys.includes(FRONTEND_POLLING_KEYS.TELEGRAM_MONITOR_DATA)) return
  restartTelegramMonitorTaskPolling()
}

const getCardName = (cardId) => {
  const card = cardMap.value.get(String(cardId || '').trim())
  return String(card?.telegram_card_nickname || card?.telegram_object_name || card?.telegram_official_id || cardId || '').trim()
}

const getCardAvatarUrl = (cardId) => {
  const normalizedCardId = String(cardId || '').trim()
  return String(props.avatarUrls[normalizedCardId] || '').trim()
}

const getTaskSenderCardId = (task) => {
  if (task.telegram_sender_match_mode === 'anonymous') return ''
  if (task.telegram_sender_match_mode === 'channel_broadcast') return String(task.telegram_target_card_id || '').trim()
  return String(task.telegram_sender_card_id || task.telegram_target_card_id || '').trim()
}

const getTaskSenderKind = (task) => {
  if (task.telegram_sender_match_mode === 'anonymous') return 'anonymous'
  if (task.telegram_sender_match_mode === 'channel_broadcast') return 'channel_broadcast'
  const senderCard = cardMap.value.get(getTaskSenderCardId(task))
  const kind = normalizeTelegramCardKind(senderCard)
  if (kind === 'private_chat') return 'user'
  return kind
}

const getTaskSenderName = (task) => {
  if (task.telegram_sender_match_mode === 'anonymous') return tGlobal('ui.app.text.telegram_monitor_task_sender_anonymous')
  if (task.telegram_sender_match_mode === 'channel_broadcast') return tGlobal('ui.app.text.telegram_monitor_task_sender_channel_broadcast')
  if (!task.telegram_sender_card_id) return getCardName(task.telegram_target_card_id)
  return getCardName(task.telegram_sender_card_id)
}

const getTaskTopicNames = (task) => {
  if (task.telegram_target_kind !== 'group') return []
  if (task.telegram_topic_match_mode === 'all') return [tGlobal('ui.app.text.telegram_monitor_task_topic_all')]
  const groupCard = cardMap.value.get(task.telegram_target_card_id)
  const topicMap = new Map(
    (Array.isArray(groupCard?.telegram_topics) ? groupCard.telegram_topics : [])
      .map((topic) => [Number(topic.topic_id), String(topic.name || topic.topic_id)]),
  )
  return (task.telegram_topic_ids || []).map((topicId) => String(topicMap.get(Number(topicId)) || topicId))
}

const getTaskKeywordFields = (task) => {
  if (task.telegram_keyword_mode !== 'on') {
    return { blacklist: [], whitelist: [] }
  }
  return {
    blacklist: Array.isArray(task.telegram_negative_keywords) ? task.telegram_negative_keywords : [],
    whitelist: Array.isArray(task.telegram_keywords) ? task.telegram_keywords : [],
  }
}

const selectTargetKind = (kind) => {
  if (isTargetKindLocked.value) return
  form.targetKind = kind
  topicDropdownOpen.value = false
  if (kind !== 'group') {
    form.topicMatchMode = 'all'
    form.topicIds = []
  }
}

const selectKeywordFilterMode = (mode) => {
  if (mode === 'off') {
    form.keywordEnabled = false
    writeTelegramMonitorBooleanStorage(TELEGRAM_MONITOR_TASK_KEYWORD_FILTER_ENABLED_STORAGE_KEY, false)
    return
  }
  form.keywordEnabled = true
  writeTelegramMonitorBooleanStorage(TELEGRAM_MONITOR_TASK_KEYWORD_FILTER_ENABLED_STORAGE_KEY, true)
}

const syncTelegramMonitorKeywordTextareaHighlightScroll = (textareaRef, highlightRef) => {
  const textarea = textareaRef?.value
  const highlight = highlightRef?.value
  if (!textarea || !highlight) return
  highlight.scrollTop = textarea.scrollTop
  highlight.scrollLeft = textarea.scrollLeft
}

const syncTelegramMonitorKeywordTextareaHeight = async (textareaRef, highlightRef = null) => {
  await nextTick()
  const textarea = textareaRef?.value
  if (!textarea) return
  const styles = window.getComputedStyle(textarea)
  const lineHeight = Number.parseFloat(styles.lineHeight) || 17
  const paddingTop = Number.parseFloat(styles.paddingTop) || 0
  const paddingBottom = Number.parseFloat(styles.paddingBottom) || 0
  const borderTop = Number.parseFloat(styles.borderTopWidth) || 0
  const borderBottom = Number.parseFloat(styles.borderBottomWidth) || 0
  const maxVisibleHeight = Math.ceil(
    lineHeight * TELEGRAM_MONITOR_KEYWORD_TEXTAREA_VISIBLE_ROWS
      + paddingTop
      + paddingBottom
      + borderTop
      + borderBottom,
  )
  textarea.style.height = 'auto'
  textarea.style.overflowY = 'hidden'
  const naturalHeight = Math.ceil(textarea.scrollHeight + borderTop + borderBottom)
  const shouldScroll = naturalHeight > maxVisibleHeight + 1
  textarea.style.height = `${shouldScroll ? maxVisibleHeight : naturalHeight}px`
  textarea.style.overflowY = shouldScroll ? 'auto' : 'hidden'
  syncTelegramMonitorKeywordTextareaHighlightScroll(textareaRef, highlightRef)
}

const syncKeywordTextareaHeight = () => {
  syncTelegramMonitorKeywordTextareaHeight(blacklistKeywordDraftTextareaRef, blacklistKeywordDraftHighlightRef)
  syncTelegramMonitorKeywordTextareaHeight(whitelistKeywordDraftTextareaRef, whitelistKeywordDraftHighlightRef)
}
const syncGlobalKeywordTextareaHeight = () => {
  syncTelegramMonitorKeywordTextareaHeight(globalKeywordBlacklistTextareaRef, globalKeywordBlacklistHighlightRef)
  syncTelegramMonitorKeywordTextareaHeight(globalKeywordWhitelistTextareaRef, globalKeywordWhitelistHighlightRef)
}

const setGlobalKeywordText = (type, event) => {
  const key = type === 'whitelist' ? 'whitelistText' : 'blacklistText'
  globalKeywordDraft[key] = String(event?.target?.value || '')
  syncGlobalKeywordTextareaHeight()
}

const addKeywordField = (type) => {
  const isWhitelist = type === 'whitelist'
  const draft = isWhitelist ? whitelistKeywordDraft.value : blacklistKeywordDraft.value
  if (!String(draft || '').trim()) return
  if (isWhitelist) {
    whitelistKeywordRows.value = mergeTelegramMonitorKeywordRows(whitelistKeywordRows.value, draft)
    return
  }
  blacklistKeywordRows.value = mergeTelegramMonitorKeywordRows(blacklistKeywordRows.value, draft)
}

const removeKeywordField = (type, field) => {
  if (type === 'whitelist') {
    whitelistKeywordRows.value = removeTelegramMonitorKeywordField(whitelistKeywordRows.value, field)
    return
  }
  blacklistKeywordRows.value = removeTelegramMonitorKeywordField(blacklistKeywordRows.value, field)
}

const removeKeywordRow = (rowIndex) => {
  blacklistKeywordRows.value = blacklistKeywordRows.value.filter((_, index) => index !== rowIndex)
  whitelistKeywordRows.value = whitelistKeywordRows.value.filter((_, index) => index !== rowIndex)
}

const toggleTopic = (topicId) => {
  if (form.topicMatchMode === 'all') form.topicMatchMode = 'selected'
  const normalizedId = Number(topicId)
  form.topicIds = form.topicIds.includes(normalizedId)
    ? form.topicIds.filter((item) => item !== normalizedId)
    : [...form.topicIds, normalizedId]
}

const selectAllTopics = () => {
  form.topicMatchMode = 'all'
  form.topicIds = []
}

const setMessageRecord = (value) => {
  form.messageRecord = Boolean(value)
  writeTelegramMonitorBooleanStorage(TELEGRAM_MONITOR_TASK_MESSAGE_RECORD_DEFAULT_STORAGE_KEY, form.messageRecord)
}

const toggleMessageRecord = () => {
  setMessageRecord(!form.messageRecord)
}

const confirmMediaDownloadEnable = () => {
  if (typeof window === 'undefined') return true
  return window.confirm(tGlobal('ui.app.text.telegram_monitor_task_media_download_enable_confirm'))
}

const setMediaDownload = (value) => {
  const nextValue = Boolean(value)
  if (nextValue && !form.mediaDownload && !confirmMediaDownloadEnable()) return
  form.mediaDownload = nextValue
  writeTelegramMonitorBooleanStorage(TELEGRAM_MONITOR_TASK_MEDIA_DOWNLOAD_DEFAULT_STORAGE_KEY, form.mediaDownload)
}

const toggleMediaDownload = () => {
  setMediaDownload(!form.mediaDownload)
}

const getTaskToggleTooltip = (labelKey, enabled) => {
  const stateKey = enabled
    ? 'ui.app.text.telegram_monitor_task_toggle_on'
    : 'ui.app.text.telegram_monitor_task_toggle_off'
  return tGlobal('ui.app.text.telegram_monitor_task_toggle_tooltip', {
    label: tGlobal(labelKey),
    state: tGlobal(stateKey),
  })
}

const submitTask = async () => {
  if (!canSubmit.value || saving.value) return
  if (keywordFilterMissingSubmittedFields.value) {
    if (typeof window !== 'undefined') {
      window.alert(tGlobal('ui.app.text.telegram_monitor_task_keyword_missing_alert'))
    }
    return
  }
  saving.value = true
  const payload = buildTelegramMonitorTaskPayload()
  const tempTaskId = `telegram_monitor_task_pending_${Date.now()}_${++optimisticTelegramMonitorTaskSeq}`
  insertOptimisticTelegramMonitorTask(buildOptimisticTelegramMonitorTask(tempTaskId, payload))
  try {
    const createdTask = await createTelegramMonitorTask(payload)
    resolveOptimisticTelegramMonitorTask(tempTaskId, createdTask)
  } catch (error) {
    removeLocalTask(tempTaskId)
    throw error
  } finally {
    saving.value = false
  }
}

const syncGlobalKeywordDraft = (settings) => {
  const normalized = normalizeTelegramMonitorGlobalKeywords(settings)
  telegramMonitorGlobalKeywords.value = normalized
  globalKeywordDraft.blacklistText = normalized.blacklistText
  globalKeywordDraft.whitelistText = normalized.whitelistText
}

const openGlobalKeywordModal = async () => {
  showGlobalKeywordModal.value = true
  syncGlobalKeywordDraft(telegramMonitorGlobalKeywords.value)
  try {
    syncGlobalKeywordDraft(await fetchTelegramMonitorGlobalKeywords())
  } catch (error) {
    console.error('[TelegramMonitorTaskConfigView] fetch global keywords failed', error)
  }
  await syncGlobalKeywordTextareaHeight()
}

const closeGlobalKeywordModal = () => {
  if (globalKeywordSaving.value) return
  showGlobalKeywordModal.value = false
}

const saveGlobalKeywordSettings = async () => {
  if (globalKeywordSaving.value) return
  globalKeywordSaving.value = true
  try {
    const blacklistKeywords = flattenTelegramMonitorKeywordRows(
      parseTelegramMonitorKeywordText(globalKeywordDraft.blacklistText),
    )
    const whitelistKeywords = flattenTelegramMonitorKeywordRows(
      parseTelegramMonitorKeywordText(globalKeywordDraft.whitelistText),
    )
    const savedSettings = await saveTelegramMonitorGlobalKeywords({
      blacklistText: globalKeywordDraft.blacklistText,
      blacklistKeywords,
      whitelistText: globalKeywordDraft.whitelistText,
      whitelistKeywords,
    })
    syncGlobalKeywordDraft(savedSettings)
    showGlobalKeywordModal.value = false
  } finally {
    globalKeywordSaving.value = false
  }
}

const applySnapshot = (snapshot) => {
  if (!snapshot.groups?.length && !snapshot.tasks?.length) return
  taskGroups.value = snapshot.groups
  if (snapshot.tasks?.length) tasks.value = snapshot.tasks
  if (snapshot.globalKeywords) telegramMonitorGlobalKeywords.value = snapshot.globalKeywords
  if (snapshot.defaultGroupId) defaultGroupId.value = snapshot.defaultGroupId
}

const replaceTask = (task) => {
  const taskId = String(task?.telegram_monitor_task_id || '').trim()
  if (!taskId) return
  const nextTasks = [...tasks.value]
  const taskIndex = nextTasks.findIndex((item) => item.telegram_monitor_task_id === taskId)
  if (taskIndex >= 0) nextTasks.splice(taskIndex, 1, task)
  else nextTasks.push(task)
  tasks.value = nextTasks
}

const removeLocalTask = (taskId) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return
  tasks.value = tasks.value.filter((task) => task.telegram_monitor_task_id !== normalizedTaskId)
  taskGroups.value = taskGroups.value.map((group) => ({
    ...group,
    taskIds: group.taskIds.filter((item) => item !== normalizedTaskId),
  }))
}

const addGroup = async () => applySnapshot(await createTelegramMonitorTaskGroup())
const setDefaultGroup = async (group) => applySnapshot(await updateTelegramMonitorTaskGroup(group.id, { default: true }))
const toggleGroup = async (group) =>
  applySnapshot(await updateTelegramMonitorTaskGroup(group.id, { telegramTaskGroupCollapsed: !group.collapsed }))

const startEditGroup = (group) => {
  editingGroupId.value = group.id
  editingGroupTitle.value = group.title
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
  const title = String(editingGroupTitle.value || '').trim()
  if (!title || title === group.title) {
    cancelEditGroup()
    return
  }
  if (hasDuplicateTaskGroupTitle(title, group.id)) {
    window.alert(tGlobal('ui.app.text.telegram_monitor_task_group_duplicate_name_alert'))
    return
  }
  cancelEditGroup()
  applySnapshot(await updateTelegramMonitorTaskGroup(group.id, { telegramTaskGroupTitle: title }))
}

const removeGroup = async (group) => {
  if (group.id === defaultGroupId.value) {
    window.alert(tGlobal('ui.app.text.telegram_monitor_task_group_default_delete_blocked'))
    return
  }
  if (!window.confirm(tGlobal('ui.app.text.telegram_monitor_task_group_delete_confirm'))) return
  applySnapshot(await deleteTelegramMonitorTaskGroup(group.id))
}

const saveLayout = async (groups = taskGroups.value, nextDefaultGroupId = defaultGroupId.value) => {
  const snapshot = await saveTelegramMonitorTaskGroupLayout({ groups, defaultGroupId: nextDefaultGroupId })
  applySnapshot(snapshot)
}

const saveTaskLayoutOptimistically = async (nextGroups, nextDefaultGroupId = defaultGroupId.value) => {
  const previousGroups = taskGroups.value
  const previousDefaultGroupId = defaultGroupId.value
  taskGroups.value = nextGroups
  defaultGroupId.value = nextDefaultGroupId
  try {
    await saveLayout(nextGroups, nextDefaultGroupId)
  } catch (error) {
    taskGroups.value = previousGroups
    defaultGroupId.value = previousDefaultGroupId
    throw error
  }
}

const groupDropMatch = (group, event) => {
  const rect = event.currentTarget?.getBoundingClientRect?.()
  return rect && event.clientY < rect.top + rect.height / 2 ? 'before' : 'after'
}

const getEmptyTaskDropTargetId = (groupId) => `group:${String(groupId || '').trim()}`

const clearTaskDragState = () => {
  draggingTaskId.value = ''
  taskDropTargetGroupId.value = ''
  taskDropTargetId.value = ''
  taskDropPlacement.value = 'after'
  taskPointerDragController.stop()
}

const setTaskDropTarget = ({ groupId, targetTaskId = '', placement = 'after' }) => {
  const normalizedGroupId = String(groupId || '').trim()
  if (!normalizedGroupId) return false
  const normalizedTaskId = String(targetTaskId || '').trim()
  taskDropTargetGroupId.value = normalizedGroupId
  taskDropTargetId.value = normalizedTaskId || getEmptyTaskDropTargetId(normalizedGroupId)
  taskDropPlacement.value = normalizedTaskId ? placement : 'inside'
  return true
}

const getTaskListElements = () => {
  if (typeof document === 'undefined') return []
  return Array.from(document.querySelectorAll('[data-telegram-monitor-task-list="true"]'))
    .filter((element) => element instanceof HTMLElement)
}

const getTaskDropTargetDistance = (element, clientY) => {
  const rect = element.getBoundingClientRect()
  const pointerY = Number(clientY)
  if (!Number.isFinite(pointerY)) return 0
  if (pointerY < rect.top) return rect.top - pointerY
  if (pointerY > rect.bottom) return pointerY - rect.bottom
  return 0
}

const resolveTaskDropTargetInList = (listElement, event) => {
  const groupId = String(listElement?.dataset?.telegramMonitorTaskGroupId || '').trim()
  if (!groupId) return null
  const taskElements = Array.from(listElement.querySelectorAll('[data-telegram-monitor-task-id]'))
    .filter((element) => element instanceof HTMLElement)
  if (!taskElements.length) {
    return { groupId, targetTaskId: '', placement: 'inside' }
  }
  const target = resolveLooseVerticalDropTarget({
    containerEl: listElement,
    itemSelector: '[data-telegram-monitor-task-id]',
    sourceId: draggingTaskId.value,
    clientY: event?.clientY,
    getItemId: (element) => element?.dataset?.telegramMonitorTaskId,
  })
  if (!target?.targetId) return null
  return { groupId, targetTaskId: target.targetId, placement: target.placement }
}

const resolveTaskDropTarget = (event) => {
  const listElements = getTaskListElements()
    .map((element) => ({
      element,
      distance: getTaskDropTargetDistance(element, event?.clientY),
    }))
    .sort((left, right) => left.distance - right.distance)

  for (const { element } of listElements) {
    const target = resolveTaskDropTargetInList(element, event)
    if (target) return target
  }
  return null
}

const getActiveTaskDropTarget = () => {
  const groupId = String(taskDropTargetGroupId.value || '').trim()
  if (!groupId) return null
  const targetId = String(taskDropTargetId.value || '').trim()
  const emptyTargetId = getEmptyTaskDropTargetId(groupId)
  return {
    groupId,
    targetTaskId: targetId && targetId !== emptyTargetId ? targetId : '',
    placement: targetId && targetId !== emptyTargetId ? taskDropPlacement.value : 'inside',
  }
}

const updateTaskDropTargetFromEvent = (event) => {
  if (!draggingTaskId.value) return false
  const target = resolveTaskDropTarget(event)
  if (!target) return false
  setTaskDropTarget(target)
  if (event?.dataTransfer) event.dataTransfer.dropEffect = 'move'
  return true
}

const dropTaskOnTarget = async (target) => {
  if (!target?.groupId || !draggingTaskId.value) {
    clearTaskDragState()
    return
  }
  await moveTaskToGroup(target.groupId, target.targetTaskId, target.placement)
}

const handleTaskPointerMove = (event) => updateTaskDropTargetFromEvent(event)

const handleTaskPointerEnd = (event) => {
  if (!draggingTaskId.value) return false
  const target = resolveTaskDropTarget(event) || getActiveTaskDropTarget()
  if (!target?.groupId) {
    clearTaskDragState()
    return true
  }
  dropTaskOnTarget(target).catch(() => clearTaskDragState())
  return true
}

const taskPointerDragController = createDocumentPointerDragController({
  isActive: () => Boolean(draggingTaskId.value),
  onMove: (event) => handleTaskPointerMove(event),
  onEnd: (event) => handleTaskPointerEnd(event),
  onCancel: () => clearTaskDragState(),
  documentDraggingClass: 'social-monitor-task-card-dragging',
})

const handleGroupDragStart = (group, event) => {
  draggingGroupId.value = group.id
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('text/plain', group.id)
}

const handleGroupDragOver = (group, event) => {
  if (!draggingGroupId.value || draggingGroupId.value === group.id) return
  groupDropTargetId.value = group.id
  groupDropPlacement.value = groupDropMatch(group, event)
}

const handleGroupDrop = async (group, event) => {
  if (!draggingGroupId.value || draggingGroupId.value === group.id) return
  const draggedGroup = taskGroups.value.find((item) => item.id === draggingGroupId.value)
  const remaining = taskGroups.value.filter((item) => item.id !== draggingGroupId.value)
  const targetIndex = remaining.findIndex((item) => item.id === group.id)
  const insertIndex = groupDropMatch(group, event) === 'before' ? targetIndex : targetIndex + 1
  const nextGroups = [...remaining.slice(0, insertIndex), draggedGroup, ...remaining.slice(insertIndex)].filter(Boolean)
  draggingGroupId.value = ''
  groupDropTargetId.value = ''
  await saveLayout(nextGroups)
}

const handleTaskDragStart = (taskId, event) => {
  if (!taskPointerDragController.start(event)) return
  draggingTaskId.value = taskId
  updateTaskDropTargetFromEvent(event)
}

const handleTaskDragOver = (taskId, event) => {
  if (!draggingTaskId.value || draggingTaskId.value === taskId) return
  const rect = event.currentTarget?.getBoundingClientRect?.()
  const group = displayGroups.value.find((item) => item.tasks.some((task) => task.telegram_monitor_task_id === taskId))
  setTaskDropTarget({
    groupId: group?.id,
    targetTaskId: taskId,
    placement: rect && event.clientY < rect.top + rect.height / 2 ? 'before' : 'after',
  })
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
}

const handleGroupTaskDragOver = (group, event) => {
  if (!draggingTaskId.value || group?.tasks?.length) return
  setTaskDropTarget({ groupId: group.id, targetTaskId: '', placement: 'inside' })
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
}

const moveTaskToGroup = async (targetGroupId, targetTaskId = '', placement = 'after', sourceTaskId = draggingTaskId.value) => {
  const taskId = String(sourceTaskId || '').trim()
  if (!taskId) return
  const nextGroups = taskGroups.value.map((group) => ({
    ...group,
    taskIds: group.taskIds.filter((item) => item !== taskId),
  }))
  const targetGroup = nextGroups.find((group) => group.id === targetGroupId)
  if (!targetGroup) return
  const targetIndex = targetTaskId ? targetGroup.taskIds.findIndex((item) => item === targetTaskId) : -1
  const insertIndex = targetIndex < 0 ? targetGroup.taskIds.length : placement === 'before' ? targetIndex : targetIndex + 1
  targetGroup.taskIds = [
    ...targetGroup.taskIds.slice(0, insertIndex),
    taskId,
    ...targetGroup.taskIds.slice(insertIndex),
  ]
  clearTaskDragState()
  await saveTaskLayoutOptimistically(nextGroups)
}

const handleTaskDrop = async (group, taskId) => {
  await moveTaskToGroup(group.id, taskId, taskDropPlacement.value)
}

const handleGroupTaskDrop = async (group) => {
  if (!draggingTaskId.value) return
  await moveTaskToGroup(group.id)
}

const toggleTaskEnabled = async (task) => {
  const updatedTask = await updateTelegramMonitorTask(task.telegram_monitor_task_id, { enabled: task.enabled === false })
  replaceTask(updatedTask)
}

const removeTask = async (task) => {
  if (!window.confirm(tGlobal('ui.app.text.telegram_monitor_task_delete_confirm'))) return
  const deletedTask = await deleteTelegramMonitorTask(task.telegram_monitor_task_id)
  removeLocalTask(deletedTask.telegram_monitor_task_id || task.telegram_monitor_task_id)
}

const saveTaskAlias = async (task, alias) => {
  const taskId = String(task?.telegram_monitor_task_id || '').trim()
  if (!taskId) return
  const normalizedAlias = String(alias || '').trim()
  if (normalizedAlias === String(task?.telegram_task_alias || '').trim()) return
  const updatedTask = await updateTelegramMonitorTask(taskId, { telegramTaskAlias: normalizedAlias })
  replaceTask(updatedTask)
}

const updateTaskSnapshot = (task) => {
  replaceTask(task)
}

const copyTaskToForm = async (task) => {
  const targetCardId = String(task?.telegram_target_card_id || '').trim()
  const senderCardId = String(task?.telegram_sender_card_id || '').trim()
  const senderMode = String(task?.telegram_sender_match_mode || '').trim()
  form.senderOption = senderMode === 'anonymous' ? 'anonymous' : senderCardId || targetCardId || 'anonymous'
  form.targetKind = String(task?.telegram_target_kind || 'private_chat').trim() || 'private_chat'
  form.messageRecord = Boolean(task?.telegram_enable_message_record)
  form.mediaDownload = Boolean(task?.telegram_enable_media)
  const keywordMode = String(task?.telegram_keyword_mode || 'off').trim()
  selectKeywordFilterMode(keywordMode === 'on' ? 'on' : 'off')
  blacklistKeywordDraft.value = keywordMode === 'on' ? String(task?.telegram_keyword_blacklist_text || '') : ''
  whitelistKeywordDraft.value = keywordMode === 'on' ? String(task?.telegram_keyword_whitelist_text || '') : ''
  blacklistKeywordRows.value = []
  whitelistKeywordRows.value = []
  await nextTick()
  if (showTargetPicker.value) form.targetCardId = targetCardId
  form.topicMatchMode = String(task?.telegram_topic_match_mode || 'all').trim() || 'all'
  form.topicIds = Array.isArray(task?.telegram_topic_ids)
    ? task.telegram_topic_ids.map((topicId) => Number(topicId)).filter((topicId) => Number.isFinite(topicId))
    : []
  await syncKeywordTextareaHeight()
}

watch(
  () => monitorObjectOptions.value.map((option) => option.value).join('|'),
  () => {
    if (!monitorObjectOptions.value.some((option) => option.value === form.senderOption)) {
      form.senderOption = monitorObjectOptions.value[0]?.value || ''
    }
  },
  { immediate: true },
)

watch(
  () => [form.senderOption, lockedTargetKind.value],
  () => {
    if (lockedTargetKind.value) form.targetKind = lockedTargetKind.value
    if (!lockedTargetKind.value && !targetKindOptions.value.some((item) => item.id === form.targetKind)) {
      form.targetKind = 'private_chat'
    }
    if (effectiveTargetKind.value !== 'group') {
      form.topicMatchMode = 'all'
      form.topicIds = []
      topicDropdownOpen.value = false
    }
  },
  { immediate: true },
)

watch(
  () => [
    effectiveTargetKind.value,
    showTargetPicker.value,
    targetOptions.value.map((option) => option.value).join('|'),
  ],
  () => {
    if (!showTargetPicker.value) {
      form.targetCardId = ''
      return
    }
    if (!targetOptions.value.some((option) => option.value === form.targetCardId)) {
      form.targetCardId = targetOptions.value[0]?.value || ''
    }
  },
  { immediate: true },
)

watch(
  () => props.selectedAccountId,
  () => {
    pendingTaskJumpId = ''
    taskJumpHighlightId.value = ''
    clearTaskJumpHighlightTimer()
    form.senderOption = 'anonymous'
    form.messageRecord = readDefaultMessageRecord()
    form.mediaDownload = readDefaultMediaDownload()
  },
)

watch(
  () => displayGroups.value
    .map((group) => `${group.id}:${group.collapsed}:${group.tasks.map((task) => task.telegram_monitor_task_id).join(',')}`)
    .join('|'),
  () => {
    if (!pendingTaskJumpId) return
    nextTick(() => {
      tryFocusPendingTaskJump()
    })
  },
  { flush: 'post' },
)

watch(
  blacklistKeywordDraft,
  (value) => {
    writeKeywordDraftStorage(TELEGRAM_MONITOR_KEYWORD_BLACKLIST_DRAFT_STORAGE_KEY, value)
    syncKeywordTextareaHeight()
  },
)

watch(
  whitelistKeywordDraft,
  (value) => {
    writeKeywordDraftStorage(TELEGRAM_MONITOR_KEYWORD_WHITELIST_DRAFT_STORAGE_KEY, value)
    syncKeywordTextareaHeight()
  },
)

watch(
  () => [globalKeywordDraft.blacklistText, globalKeywordDraft.whitelistText],
  () => {
    syncGlobalKeywordTextareaHeight()
  },
)

onMounted(() => {
  window.addEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, handleTaskPollingSettingsUpdated)
  document.addEventListener('click', handleTopicDropdownDocumentClick)
  syncKeywordTextareaHeight()
  return startTelegramMonitorTaskPolling()
})

onActivated(startTelegramMonitorTaskPolling)

onDeactivated(() => {
  hideTaskConfigTooltip()
  topicDropdownOpen.value = false
  showGlobalKeywordModal.value = false
  stopTelegramMonitorTaskPolling()
})

onBeforeUnmount(() => {
  clearTaskDragState()
  closeTaskConfigTooltip()
  topicDropdownOpen.value = false
  showGlobalKeywordModal.value = false
  stopTelegramMonitorTaskPolling()
  clearTaskJumpHighlightTimer()
  clearTaskConfigTooltipHideTimer()
  pendingTaskJumpId = ''
  window.removeEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, handleTaskPollingSettingsUpdated)
  document.removeEventListener('click', handleTopicDropdownDocumentClick)
})

defineExpose({ focusTaskFromHistory })
</script>

<template>
  <section
    class="telegram-monitor-task-config"
    @pointerover="showTaskConfigTooltip"
    @pointermove="moveTaskConfigTooltip"
    @pointerleave="hideTaskConfigTooltip"
    @focusin="showTaskConfigTooltip"
    @focusout="hideTaskConfigTooltip"
  >
    <div class="telegram-monitor-task-config__form-panel">
      <div class="telegram-monitor-task-config__form">
      <div class="telegram-monitor-task-config__half">
        <div class="telegram-monitor-task-config__label-row">
          <label class="telegram-monitor-task-config__label">{{ $t('ui.app.text.telegram_monitor_task_sender_label') }}</label>
          <InfoIcon
            class="telegram-monitor-task-config__sender-info"
            width="310px"
            align="right"
          >
            <div class="tt-desc telegram-monitor-task-config__sender-info-text">
              {{ $t('ui.app.text.telegram_monitor_task_sender_tooltip') }}
            </div>
          </InfoIcon>
        </div>
        <CustomSelect v-model="form.senderOption" :options="monitorObjectOptions" />
      </div>
      <div class="telegram-monitor-task-config__half">
        <label class="telegram-monitor-task-config__label">{{ $t('ui.app.text.telegram_monitor_task_path_label') }}</label>
        <div
          class="segmented-control telegram-monitor-task-config__segment"
          :class="{ 'disabled-mode': isTargetKindLocked }"
        >
          <template
            v-for="item in targetKindOptions"
            :key="item.id"
          >
            <input
              :id="`telegram-monitor-task-path-${item.id}`"
              type="radio"
              name="telegram-monitor-task-path"
              :checked="effectiveTargetKind === item.id"
              :disabled="isTargetKindLocked"
              @change="selectTargetKind(item.id)"
            />
            <label :for="`telegram-monitor-task-path-${item.id}`">
              {{ $t(item.labelKey) }}
            </label>
          </template>
        </div>
      </div>

      <div class="telegram-monitor-task-config__half">
        <div class="telegram-monitor-task-config__field">
          <div class="telegram-monitor-task-config__label-row">
            <label class="telegram-monitor-task-config__label">{{ $t('ui.app.text.telegram_monitor_task_keyword_filter_label') }}</label>
            <InfoIcon
              class="telegram-monitor-task-config__keyword-info"
              width="560px"
              align="right"
            >
              <div class="tt-desc telegram-monitor-task-config__keyword-info-text simple-scrollbar">
                <p class="telegram-monitor-task-config__keyword-info-intro">
                  {{ $t('ui.app.text.telegram_monitor_task_keyword_filter_tooltip') }}
                </p>
                <section class="telegram-monitor-task-config__keyword-info-example">
                  <p class="telegram-monitor-task-config__keyword-info-title">
                    {{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_1_title') }}
                  </p>
                  <pre class="telegram-monitor-task-config__keyword-info-code">{{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_1_code') }}</pre>
                  <p class="telegram-monitor-task-config__keyword-info-subtitle">
                    {{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_formula_label') }}
                  </p>
                  <div class="telegram-monitor-task-config__keyword-info-formula">
                    <span
                      v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordFormulaSegments($t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_1_formula'))"
                      :key="`telegram-monitor-keyword-formula-1-${segmentIndex}`"
                      :class="[
                        'telegram-monitor-task-config__keyword-info-formula-segment',
                        `is-${segment.type}`,
                      ]"
                    >{{ segment.text }}</span>
                  </div>
                  <p class="telegram-monitor-task-config__keyword-info-desc">
                    {{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_1_desc') }}
                  </p>
                </section>
                <section class="telegram-monitor-task-config__keyword-info-example">
                  <p class="telegram-monitor-task-config__keyword-info-title">
                    {{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_2_title') }}
                  </p>
                  <pre class="telegram-monitor-task-config__keyword-info-code">{{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_2_code') }}</pre>
                  <p class="telegram-monitor-task-config__keyword-info-subtitle">
                    {{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_formula_label') }}
                  </p>
                  <div class="telegram-monitor-task-config__keyword-info-formula">
                    <span
                      v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordFormulaSegments($t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_2_formula'))"
                      :key="`telegram-monitor-keyword-formula-2-${segmentIndex}`"
                      :class="[
                        'telegram-monitor-task-config__keyword-info-formula-segment',
                        `is-${segment.type}`,
                      ]"
                    >{{ segment.text }}</span>
                  </div>
                  <p class="telegram-monitor-task-config__keyword-info-desc">
                    {{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_2_desc') }}
                  </p>
                </section>
                <section class="telegram-monitor-task-config__keyword-info-example">
                  <p class="telegram-monitor-task-config__keyword-info-title">
                    {{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_3_title') }}
                  </p>
                  <p class="telegram-monitor-task-config__keyword-info-subtitle">
                    {{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_blacklist_label') }}
                  </p>
                  <pre class="telegram-monitor-task-config__keyword-info-code">{{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_3_blacklist_code') }}</pre>
                  <p class="telegram-monitor-task-config__keyword-info-subtitle">
                    {{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_whitelist_label') }}
                  </p>
                  <pre class="telegram-monitor-task-config__keyword-info-code">{{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_3_whitelist_code') }}</pre>
                  <p class="telegram-monitor-task-config__keyword-info-subtitle">
                    {{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_formula_label') }}
                  </p>
                  <div class="telegram-monitor-task-config__keyword-info-formula">
                    <span
                      v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordFormulaSegments($t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_3_formula'))"
                      :key="`telegram-monitor-keyword-formula-3-${segmentIndex}`"
                      :class="[
                        'telegram-monitor-task-config__keyword-info-formula-segment',
                        `is-${segment.type}`,
                      ]"
                    >{{ segment.text }}</span>
                  </div>
                  <p class="telegram-monitor-task-config__keyword-info-desc">
                    {{ $t('ui.app.text.telegram_monitor_task_keyword_field_tooltip_example_3_desc') }}
                  </p>
                </section>
              </div>
            </InfoIcon>
          </div>
          <div class="segmented-control telegram-monitor-task-config__segment telegram-monitor-task-config__segment--keyword-filter">
            <input
              id="telegram-monitor-task-keyword-off"
              type="radio"
              name="telegram-monitor-task-keyword-filter"
              :checked="keywordFilterMode === 'off'"
              @change="selectKeywordFilterMode('off')"
            />
            <label class="telegram-monitor-task-config__keyword-filter-option is-off" for="telegram-monitor-task-keyword-off">{{ $t('ui.app.text.telegram_monitor_task_keyword_filter_off') }}</label>
            <input
              id="telegram-monitor-task-keyword-blacklist"
              type="radio"
              name="telegram-monitor-task-keyword-filter"
              :checked="keywordFilterMode === 'on'"
              @change="selectKeywordFilterMode('on')"
            />
            <label class="telegram-monitor-task-config__keyword-filter-option is-on" for="telegram-monitor-task-keyword-blacklist">{{ $t('ui.app.text.telegram_monitor_task_keyword_filter_on') }}</label>
          </div>
        </div>
      </div>
      <div class="telegram-monitor-task-config__half">
        <div
          v-if="showTargetControls"
          class="telegram-monitor-task-config__inline"
          :class="{ 'is-single': showSingleTargetControl }"
        >
          <div
            v-if="showTargetPicker"
            class="telegram-monitor-task-config__field"
          >
            <label class="telegram-monitor-task-config__label">{{ $t(targetLabelKey) }}</label>
            <CustomSelect v-model="form.targetCardId" :options="targetOptions" />
          </div>
          <div
            v-if="showTopicPicker"
            ref="topicSelectRef"
            class="telegram-monitor-task-config__topic-select"
          >
            <label class="telegram-monitor-task-config__label">{{ $t('ui.app.text.telegram_monitor_task_select_topic') }}</label>
            <button
              type="button"
              class="telegram-monitor-task-config__topic-trigger"
              @click="topicDropdownOpen = !topicDropdownOpen"
            >
              <span>{{ topicSummaryText }}</span>
              <svg class="arrow" viewBox="0 0 1024 1024" width="10" height="10" :class="{ open: topicDropdownOpen }">
                <path
                  d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
                  fill="currentColor"
                ></path>
              </svg>
            </button>
            <div
              v-if="topicDropdownOpen"
              class="telegram-monitor-task-config__topic-menu"
            >
              <button
                type="button"
                class="telegram-monitor-task-config__topic-option telegram-monitor-task-config__topic-option--all"
                v-option-title
                :class="{ active: form.topicMatchMode === 'all' }"
                @click="selectAllTopics"
              >
                {{ $t('ui.app.text.telegram_monitor_task_topic_all') }}
              </button>
              <button
                v-for="topic in topicOptions"
                :key="topic.id"
                type="button"
                class="telegram-monitor-task-config__topic-option"
                v-option-title
                :class="{ active: form.topicMatchMode === 'selected' && form.topicIds.includes(topic.id) }"
                @click="toggleTopic(topic.id)"
              >
                {{ topic.name }}
              </button>
              <div
                v-if="!topicOptions.length"
                class="telegram-monitor-task-config__topic-empty"
              >
                {{ $t('ui.app.text.telegram_monitor_card_topics_empty') }}
              </div>
            </div>
          </div>
        </div>
        <div
          v-else-if="showActionsInTargetRow"
          class="telegram-monitor-task-config__inline telegram-monitor-task-config__inline--with-action telegram-monitor-task-config__inline--actions-row"
        >
          <div class="telegram-monitor-task-config__field">
            <label class="telegram-monitor-task-config__label">{{ $t('ui.app.text.telegram_monitor_task_message_record') }}</label>
            <button
              type="button"
              class="toggle-button telegram-monitor-task-config__state-btn"
              :class="{ 'is-active': form.messageRecord }"
              :title="getTaskToggleTooltip('ui.app.text.telegram_monitor_task_message_record', form.messageRecord)"
              :aria-pressed="form.messageRecord ? 'true' : 'false'"
              @click="toggleMessageRecord"
            >
              {{ form.messageRecord ? $t('ui.app.text.telegram_monitor_task_toggle_on') : $t('ui.app.text.telegram_monitor_task_toggle_off') }}
            </button>
          </div>
          <div class="telegram-monitor-task-config__field">
            <label class="telegram-monitor-task-config__label">{{ $t('ui.app.text.telegram_monitor_task_media_download') }}</label>
            <button
              type="button"
              class="toggle-button telegram-monitor-task-config__state-btn"
              :class="{ 'is-active': form.mediaDownload }"
              :title="getTaskToggleTooltip('ui.app.text.telegram_monitor_task_media_download', form.mediaDownload)"
              :aria-pressed="form.mediaDownload ? 'true' : 'false'"
              @click="toggleMediaDownload"
            >
              {{ form.mediaDownload ? $t('ui.app.text.telegram_monitor_task_toggle_on') : $t('ui.app.text.telegram_monitor_task_toggle_off') }}
            </button>
          </div>
          <div class="telegram-monitor-task-config__field telegram-monitor-task-config__field--action">
            <button
              type="button"
              class="action-btn btn-purple telegram-monitor-task-config__create-task-btn"
              :class="{ 'is-keyword-empty': keywordFilterMissingSubmittedFields }"
              :disabled="!canSubmit || saving"
              @click="submitTask"
            >
              {{ $t('ui.app.text.telegram_monitor_task_create_button') }}
            </button>
          </div>
        </div>
      </div>

      <div class="telegram-monitor-task-config__half">
        <template v-if="form.keywordEnabled">
          <div class="telegram-monitor-task-config__keyword-entry-grid">
            <div class="telegram-monitor-task-config__keyword-entry-field">
              <div class="telegram-monitor-task-config__label-row">
                <label class="telegram-monitor-task-config__label">{{ $t('ui.app.text.telegram_monitor_task_blacklist_field') }}</label>
                <button
                  type="button"
                  class="telegram-monitor-task-config__entry-btn is-blacklist"
                  :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_add_field_tooltip')"
                  @click="addKeywordField('blacklist')"
                >
                  {{ $t('ui.app.text.telegram_monitor_task_add_field_button') }}
                </button>
              </div>
              <div class="telegram-monitor-task-config__entry">
                <pre
                  ref="blacklistKeywordDraftHighlightRef"
                  class="telegram-monitor-task-config__input telegram-monitor-task-config__keyword-textarea telegram-monitor-task-config__keyword-textarea-highlight"
                  aria-hidden="true"
                ><span
                  v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(blacklistKeywordDraft)"
                  :key="`telegram-monitor-task-blacklist-keyword-input-segment-${segmentIndex}`"
                  :class="[
                    'telegram-monitor-task-config__keyword-textarea-highlight-segment',
                    `is-${segment.type}`,
                  ]"
                >{{ segment.text }}</span></pre>
                <textarea
                  ref="blacklistKeywordDraftTextareaRef"
                  v-model="blacklistKeywordDraft"
                  class="telegram-monitor-task-config__input telegram-monitor-task-config__keyword-textarea telegram-monitor-task-config__keyword-textarea-input"
                  :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
                  rows="1"
                  @focus="syncKeywordTextareaHeight"
                  @click="syncKeywordTextareaHeight"
                  @input="syncKeywordTextareaHeight"
                  @scroll="syncTelegramMonitorKeywordTextareaHighlightScroll(blacklistKeywordDraftTextareaRef, blacklistKeywordDraftHighlightRef)"
                  @keydown.ctrl.enter.prevent="addKeywordField('blacklist')"
                ></textarea>
              </div>
            </div>
            <div class="telegram-monitor-task-config__keyword-entry-field">
              <div class="telegram-monitor-task-config__label-row">
                <label class="telegram-monitor-task-config__label">
                  {{ $t('ui.app.text.telegram_monitor_task_whitelist_field') }}
                </label>
                <button
                  type="button"
                  class="telegram-monitor-task-config__entry-btn is-whitelist"
                  :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_add_field_tooltip')"
                  @click="addKeywordField('whitelist')"
                >
                  {{ $t('ui.app.text.telegram_monitor_task_add_field_button') }}
                </button>
              </div>
              <div class="telegram-monitor-task-config__entry">
                <pre
                  ref="whitelistKeywordDraftHighlightRef"
                  class="telegram-monitor-task-config__input telegram-monitor-task-config__keyword-textarea telegram-monitor-task-config__keyword-textarea-highlight"
                  aria-hidden="true"
                ><span
                  v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(whitelistKeywordDraft)"
                  :key="`telegram-monitor-task-whitelist-keyword-input-segment-${segmentIndex}`"
                  :class="[
                    'telegram-monitor-task-config__keyword-textarea-highlight-segment',
                    `is-${segment.type}`,
                  ]"
                >{{ segment.text }}</span></pre>
                <textarea
                  ref="whitelistKeywordDraftTextareaRef"
                  v-model="whitelistKeywordDraft"
                  class="telegram-monitor-task-config__input telegram-monitor-task-config__keyword-textarea telegram-monitor-task-config__keyword-textarea-input"
                  :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
                  rows="1"
                  @focus="syncKeywordTextareaHeight"
                  @click="syncKeywordTextareaHeight"
                  @input="syncKeywordTextareaHeight"
                  @scroll="syncTelegramMonitorKeywordTextareaHighlightScroll(whitelistKeywordDraftTextareaRef, whitelistKeywordDraftHighlightRef)"
                  @keydown.ctrl.enter.prevent="addKeywordField('whitelist')"
                ></textarea>
              </div>
            </div>
          </div>
        </template>
      </div>
      <div class="telegram-monitor-task-config__half">
        <div
          v-if="!showActionsInTargetRow"
          class="telegram-monitor-task-config__inline telegram-monitor-task-config__inline--with-action"
        >
          <div class="telegram-monitor-task-config__field">
            <label class="telegram-monitor-task-config__label">{{ $t('ui.app.text.telegram_monitor_task_message_record') }}</label>
            <button
              type="button"
              class="toggle-button telegram-monitor-task-config__state-btn"
              :class="{ 'is-active': form.messageRecord }"
              :title="getTaskToggleTooltip('ui.app.text.telegram_monitor_task_message_record', form.messageRecord)"
              :aria-pressed="form.messageRecord ? 'true' : 'false'"
              @click="toggleMessageRecord"
            >
              {{ form.messageRecord ? $t('ui.app.text.telegram_monitor_task_toggle_on') : $t('ui.app.text.telegram_monitor_task_toggle_off') }}
            </button>
          </div>
          <div class="telegram-monitor-task-config__field">
            <label class="telegram-monitor-task-config__label">{{ $t('ui.app.text.telegram_monitor_task_media_download') }}</label>
            <button
              type="button"
              class="toggle-button telegram-monitor-task-config__state-btn"
              :class="{ 'is-active': form.mediaDownload }"
              :title="getTaskToggleTooltip('ui.app.text.telegram_monitor_task_media_download', form.mediaDownload)"
              :aria-pressed="form.mediaDownload ? 'true' : 'false'"
              @click="toggleMediaDownload"
            >
              {{ form.mediaDownload ? $t('ui.app.text.telegram_monitor_task_toggle_on') : $t('ui.app.text.telegram_monitor_task_toggle_off') }}
            </button>
          </div>
          <div class="telegram-monitor-task-config__field telegram-monitor-task-config__field--action">
            <button
              type="button"
              class="action-btn btn-purple telegram-monitor-task-config__create-task-btn"
              :class="{ 'is-keyword-empty': keywordFilterMissingSubmittedFields }"
              :disabled="!canSubmit || saving"
              @click="submitTask"
            >
              {{ $t('ui.app.text.telegram_monitor_task_create_button') }}
            </button>
          </div>
        </div>
      </div>

      <template v-if="form.keywordEnabled">
        <div class="telegram-monitor-task-config__keyword-chip-area">
          <div class="telegram-monitor-task-config__chips">
            <div
              v-for="(row, rowIndex) in keywordChipRows"
              :key="rowIndex"
              class="telegram-monitor-task-config__chip-row"
              :class="{ 'is-empty': row.every((chip) => chip.empty) }"
            >
              <template v-for="chip in row" :key="chip.id">
                <span
                  v-if="chip.empty"
                  class="telegram-monitor-task-config__chip-empty"
                ></span>
                <button
                  v-else
                  type="button"
                  class="telegram-monitor-task-config__chip"
                  :class="chip.type === 'blacklist' ? 'is-blacklist' : 'is-whitelist'"
                  @click="removeKeywordField(chip.type, chip.text)"
                >
                  <span class="telegram-monitor-task-config__chip-text">
                    <template
                      v-for="(segment, segmentIndex) in chip.segments"
                      :key="`${chip.id}-${segmentIndex}`"
                    >
                      <em
                        v-if="segment.type === 'operator'"
                        class="telegram-monitor-task-config__chip-operator"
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
                class="telegram-monitor-task-config__chip-row-delete"
                @click="removeKeywordRow(rowIndex)"
              >
                <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <polyline points="3 6 5 6 21 6"></polyline>
                  <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                </svg>
              </button>
            </div>
          </div>
        </div>
      </template>
      </div>
    </div>

    <Teleport :to="groupsTeleportTarget || 'body'" :disabled="!groupsTeleportTarget">
      <section
        class="telegram-monitor-task-config telegram-monitor-task-config--detached-groups"
        @pointerover="showTaskConfigTooltip"
        @pointermove="moveTaskConfigTooltip"
        @pointerleave="hideTaskConfigTooltip"
        @focusin="showTaskConfigTooltip"
        @focusout="hideTaskConfigTooltip"
      >
        <div class="telegram-monitor-task-config__groups-toolbar">
          <button
            type="button"
            class="telegram-monitor-task-config__add-group-pill"
            :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_add_group_tooltip')"
            @click="addGroup"
          >
            {{ $t('ui.app.text.telegram_monitor_task_add_group_button') }}
          </button>
          <button
            type="button"
            class="telegram-monitor-task-config__add-group-pill telegram-monitor-task-config__global-keyword-pill"
            :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_global_keyword_tooltip')"
            @click="openGlobalKeywordModal"
          >
            {{ $t('ui.app.text.telegram_monitor_global_keyword_button') }}
          </button>
        </div>

        <div class="telegram-monitor-task-config__groups" :class="{ 'is-loading': loading }">
          <section
            v-for="group in displayGroups"
            :key="group.id"
            class="telegram-monitor-task-config__group"
            :class="{
              'is-default': group.id === defaultGroupId,
              'has-drop-before': groupDropTargetId === group.id && groupDropPlacement === 'before',
              'has-drop-after': groupDropTargetId === group.id && groupDropPlacement === 'after',
            }"
            @dragover.prevent="handleGroupDragOver(group, $event)"
            @drop.prevent="handleGroupDrop(group, $event)"
          >
            <header class="telegram-monitor-task-config__group-head">
              <div class="telegram-monitor-task-config__group-leading">
                <button
                  type="button"
                  class="telegram-monitor-task-config__group-leading-btn telegram-monitor-task-config__handle"
                  :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_group_drag_tooltip')"
                  draggable="true"
                  @dragstart.stop="handleGroupDragStart(group, $event)"
                  @dragend="draggingGroupId = ''; groupDropTargetId = ''"
                >
                  <span></span><span></span><span></span><span></span>
                </button>
                <button
                  type="button"
                  class="telegram-monitor-task-config__group-leading-btn telegram-monitor-task-config__fold"
                  :class="{ collapsed: group.collapsed }"
                  :data-position-stats-tooltip="$t(group.collapsed ? 'ui.app.text.telegram_monitor_task_group_expand_tooltip' : 'ui.app.text.telegram_monitor_task_group_collapse_tooltip')"
                  @click="toggleGroup(group)"
                >
                  <svg viewBox="0 0 10 10"><path d="M2 3.5 5 6.5 8 3.5"></path></svg>
                </button>
              </div>
              <button
                type="button"
                class="telegram-monitor-task-config__default"
                :class="{ active: group.id === defaultGroupId }"
                :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_default_group_tooltip')"
                @click="setDefaultGroup(group)"
              ></button>
              <input
                v-if="editingGroupId === group.id"
                v-model="editingGroupTitle"
                class="telegram-monitor-task-config__group-input"
                @keydown.enter.prevent="saveGroupTitle(group)"
                @keydown.esc.prevent="cancelEditGroup"
                @blur="cancelEditGroup"
              />
              <button v-else type="button" class="telegram-monitor-task-config__group-title" @dblclick="startEditGroup(group)">
                {{ group.title }}
              </button>
              <button
                v-if="editingGroupId !== group.id"
                type="button"
                class="telegram-monitor-task-config__mini telegram-monitor-task-config__edit-group-btn"
                :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_group_rename_button')"
                @click="startEditGroup(group)"
              >
                ✎
              </button>
              <button
                v-else
                type="button"
                class="telegram-monitor-task-config__mini telegram-monitor-task-config__confirm-group-btn"
                :data-position-stats-tooltip="$t('ui.app.text.position_stats_confirm_section_title_tooltip')"
                @mousedown.prevent
                @click="saveGroupTitle(group)"
              >
                <svg viewBox="0 0 18 18" aria-hidden="true">
                  <path d="M3.2 9.3 7.2 13.2 14.8 4.9"></path>
                </svg>
              </button>
              <button
                type="button"
                class="telegram-monitor-task-config__mini telegram-monitor-task-config__delete-group-btn"
                :class="{ 'is-disabled': group.id === defaultGroupId }"
                :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_group_delete_button')"
                :aria-disabled="group.id === defaultGroupId"
                @click="removeGroup(group)"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M6 7V18C6 19.1046 6.89543 20 8 20H16C17.1046 20 18 19.1046 18 18V7M6 7H5M6 7H8M18 7H19M18 7H16M10 11V16M14 11V16M8 7V5C8 3.89543 8.89543 3 10 3H14C15.1046 3 16 3.89543 16 5V7M8 7H16" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
              </button>
            </header>
            <div
              v-if="!group.collapsed && (group.tasks.length || draggingTaskId)"
              class="telegram-monitor-task-config__task-list"
              data-telegram-monitor-task-list="true"
              :data-telegram-monitor-task-group-id="group.id"
              :class="{
                'is-empty-drop-target': !group.tasks.length && draggingTaskId,
                'is-empty-drop-target-active': taskDropTargetId === getEmptyTaskDropTargetId(group.id),
              }"
              @dragover.prevent="handleGroupTaskDragOver(group, $event)"
              @drop.prevent="handleGroupTaskDrop(group)"
            >
              <TelegramMonitorTaskCard
                v-for="task in group.tasks"
                :key="task._ui_key || task.telegram_monitor_task_id"
                :data-telegram-monitor-task-id="task.telegram_monitor_task_id"
                :task="task"
                :account-name="selectedAccountName"
                :target-name="getCardName(task.telegram_target_card_id)"
                :target-avatar-url="getCardAvatarUrl(task.telegram_target_card_id)"
                :sender-kind="getTaskSenderKind(task)"
                :sender-name="getTaskSenderName(task)"
                :sender-avatar-url="getCardAvatarUrl(getTaskSenderCardId(task))"
                :topic-names="getTaskTopicNames(task)"
                :keyword-fields="getTaskKeywordFields(task)"
                :global-keywords="telegramMonitorGlobalKeywords"
                :dragging="draggingTaskId === task.telegram_monitor_task_id"
                :drop-placement="taskDropTargetId === task.telegram_monitor_task_id ? taskDropPlacement : ''"
                :jump-highlighted="taskJumpHighlightId === task.telegram_monitor_task_id"
                @toggle-enabled="toggleTaskEnabled"
                @delete-task="removeTask"
                @save-alias="saveTaskAlias"
                @task-updated="updateTaskSnapshot"
                @copy-task="copyTaskToForm"
                @drag-start="handleTaskDragStart"
                @drag-over="handleTaskDragOver"
                @drop="(taskId) => handleTaskDrop(group, taskId)"
              />
            </div>
          </section>
        </div>
      </section>
    </Teleport>
    <TelegramMonitorTaskSettingsModal
      v-if="showGlobalKeywordModal"
      :title="$t('ui.app.text.telegram_monitor_global_keyword_title')"
      title-icon="global-keyword"
      @close="closeGlobalKeywordModal"
      @save="saveGlobalKeywordSettings"
    >
      <div class="telegram-monitor-task-config__global-keyword-grid">
        <div class="telegram-monitor-task-config__global-keyword-field">
          <label class="telegram-monitor-task-config__global-keyword-label">
            {{ $t('ui.app.text.telegram_monitor_global_keyword_blacklist_field') }}
          </label>
          <div class="telegram-monitor-task-config__global-keyword-textarea-shell">
            <pre
              ref="globalKeywordBlacklistHighlightRef"
              class="telegram-monitor-task-config__global-keyword-textarea telegram-monitor-task-config__keyword-textarea-highlight"
              aria-hidden="true"
            ><span
              v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(globalKeywordDraft.blacklistText)"
              :key="`telegram-monitor-global-blacklist-keyword-input-segment-${segmentIndex}`"
              :class="[
                'telegram-monitor-task-config__keyword-textarea-highlight-segment',
                `is-${segment.type}`,
              ]"
            >{{ segment.text }}</span></pre>
            <textarea
              ref="globalKeywordBlacklistTextareaRef"
              class="telegram-monitor-task-config__global-keyword-textarea telegram-monitor-task-config__keyword-textarea-input"
              rows="3"
              :disabled="globalKeywordSaving"
              :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
              :value="globalKeywordDraft.blacklistText"
              @input="setGlobalKeywordText('blacklist', $event)"
              @scroll="syncTelegramMonitorKeywordTextareaHighlightScroll(globalKeywordBlacklistTextareaRef, globalKeywordBlacklistHighlightRef)"
            ></textarea>
          </div>
        </div>
        <div class="telegram-monitor-task-config__global-keyword-field">
          <label class="telegram-monitor-task-config__global-keyword-label is-right">
            {{ $t('ui.app.text.telegram_monitor_global_keyword_whitelist_field') }}
          </label>
          <div class="telegram-monitor-task-config__global-keyword-textarea-shell">
            <pre
              ref="globalKeywordWhitelistHighlightRef"
              class="telegram-monitor-task-config__global-keyword-textarea telegram-monitor-task-config__keyword-textarea-highlight"
              aria-hidden="true"
            ><span
              v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(globalKeywordDraft.whitelistText)"
              :key="`telegram-monitor-global-whitelist-keyword-input-segment-${segmentIndex}`"
              :class="[
                'telegram-monitor-task-config__keyword-textarea-highlight-segment',
                `is-${segment.type}`,
              ]"
            >{{ segment.text }}</span></pre>
            <textarea
              ref="globalKeywordWhitelistTextareaRef"
              class="telegram-monitor-task-config__global-keyword-textarea telegram-monitor-task-config__keyword-textarea-input"
              rows="3"
              :disabled="globalKeywordSaving"
              :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
              :value="globalKeywordDraft.whitelistText"
              @input="setGlobalKeywordText('whitelist', $event)"
              @scroll="syncTelegramMonitorKeywordTextareaHighlightScroll(globalKeywordWhitelistTextareaRef, globalKeywordWhitelistHighlightRef)"
            ></textarea>
          </div>
        </div>
      </div>
    </TelegramMonitorTaskSettingsModal>
    <Teleport to="body">
      <div
        v-if="taskConfigTooltip.visible"
        class="telegram-monitor-task-config__floating-tooltip"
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
  </section>
</template>

<style scoped>
.telegram-monitor-task-config {
  display: flex;
  flex-direction: column;
  gap: 12px;
  --telegram-monitor-anonymous-color: #c4b5fd;
}

.telegram-monitor-task-config--detached-groups {
  gap: 10px;
}

[data-theme='light'] .telegram-monitor-task-config {
  --telegram-monitor-anonymous-color: #6d28d9;
}

.telegram-monitor-task-config__form-panel {
  padding: 0;
  overflow: visible;
}

.telegram-monitor-task-config__form {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 11px 14px;
  padding: 0;
}

.telegram-monitor-task-config__half {
  min-width: 0;
}

.telegram-monitor-task-config__label {
  display: block;
  margin-bottom: 5px;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 400;
}

.telegram-monitor-task-config__label-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.telegram-monitor-task-config__label-row .telegram-monitor-task-config__label {
  margin-bottom: 5px;
}

.telegram-monitor-task-config__label--right {
  text-align: right;
}

.telegram-monitor-task-config__sender-info,
.telegram-monitor-task-config__keyword-info {
  transform: translateY(1px);
}

.telegram-monitor-task-config__sender-info-text {
  white-space: pre-line;
}

.telegram-monitor-task-config__keyword-info-text {
  display: flex;
  flex-direction: column;
  max-height: min(68vh, 620px);
  gap: 8px;
  overflow-y: auto;
  padding-right: 2px;
  line-height: 1.55;
  white-space: normal;
}

.telegram-monitor-task-config__keyword-info-intro {
  margin: 0 0 2px;
  white-space: pre-line;
}

.telegram-monitor-task-config__keyword-info-title,
.telegram-monitor-task-config__keyword-info-subtitle,
.telegram-monitor-task-config__keyword-info-desc {
  margin: 0;
}

.telegram-monitor-task-config__keyword-info-example {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.telegram-monitor-task-config__keyword-info-title {
  color: var(--text-primary);
  font-weight: 700;
}

.telegram-monitor-task-config__keyword-info-subtitle {
  color: var(--text-secondary);
  font-weight: 650;
}

.telegram-monitor-task-config__keyword-info-desc {
  white-space: pre-line;
}

.telegram-monitor-task-config__keyword-info-code,
.telegram-monitor-task-config__keyword-info-formula {
  margin: 0;
  padding: 6px 8px;
  border-radius: 6px;
  background: var(--tooltip-muted-bg);
  color: var(--tooltip-text-primary);
  font-family: 'Binance PLEX', Consolas, monospace;
  font-size: 12px;
  line-height: 1.5;
}

.telegram-monitor-task-config__keyword-info-code {
  white-space: pre-wrap;
}

.telegram-monitor-task-config__keyword-info-formula {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 3px;
  word-break: break-word;
}

.telegram-monitor-task-config__keyword-info-formula-segment.is-text {
  color: var(--tooltip-text-secondary);
  white-space: pre-wrap;
}

.telegram-monitor-task-config__keyword-info-formula-segment.is-term {
  display: inline-flex;
  max-width: 100%;
  align-items: center;
  min-height: 20px;
  padding: 1px 6px;
  border: 1px solid var(--tooltip-tag-border);
  border-radius: 5px;
  background: var(--tooltip-tag-bg);
  color: var(--tooltip-tag-text);
  font-weight: 700;
  line-height: 1.35;
}

.telegram-monitor-task-config__inline,
.telegram-monitor-task-config__entry {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 8px;
}

.telegram-monitor-task-config__inline.is-single {
  grid-template-columns: minmax(0, 1fr);
}

.telegram-monitor-task-config__inline--with-action {
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
  align-items: end;
}

.telegram-monitor-task-config__inline--actions-row {
  height: 100%;
}

.telegram-monitor-task-config__field {
  min-width: 0;
}

.telegram-monitor-task-config__keyword-entry-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 8px;
}

.telegram-monitor-task-config__keyword-entry-field {
  min-width: 0;
}

.telegram-monitor-task-config__keyword-entry-field .telegram-monitor-task-config__label-row {
  align-items: center;
  margin-bottom: 5px;
}

.telegram-monitor-task-config__keyword-entry-field .telegram-monitor-task-config__label {
  margin-bottom: 0;
}

.telegram-monitor-task-config__field--action {
  display: flex;
  justify-content: flex-end;
}

.telegram-monitor-task-config__segment {
  width: 100%;
  height: 40px;
}

.telegram-monitor-task-config__segment.disabled-mode {
  border-radius: 4px;
}

.telegram-monitor-task-config__segment input:disabled + label {
  cursor: not-allowed;
}

.telegram-monitor-task-config__segment--keyword-filter input:checked + .telegram-monitor-task-config__keyword-filter-option {
  color: #fff;
  box-shadow: none;
}

.telegram-monitor-task-config__segment--keyword-filter input:checked + .telegram-monitor-task-config__keyword-filter-option.is-off {
  background-color: var(--accent-red);
}

.telegram-monitor-task-config__segment--keyword-filter input:checked + .telegram-monitor-task-config__keyword-filter-option.is-on {
  background-color: var(--accent-green);
}

.telegram-monitor-task-config__input {
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
  min-height: 40px;
  max-height: 108px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: var(--bg-input);
  color: var(--text-primary);
  padding: 10px 62px 10px 10px;
  font-size: 11px;
  line-height: 17px;
}

.telegram-monitor-task-config__entry {
  position: relative;
  display: block;
}

.telegram-monitor-task-config__entry .telegram-monitor-task-config__input {
  padding-right: 10px;
}

.telegram-monitor-task-config__keyword-textarea {
  display: block;
  letter-spacing: 0.55px;
  overflow-y: hidden;
  resize: none;
  white-space: pre-wrap;
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.telegram-monitor-task-config__keyword-textarea::-webkit-scrollbar {
  width: 8px;
}

.telegram-monitor-task-config__keyword-textarea::-webkit-scrollbar-track {
  background: transparent;
}

.telegram-monitor-task-config__keyword-textarea::-webkit-scrollbar-thumb {
  border: 2px solid transparent;
  border-radius: 999px;
  background: var(--text-tertiary);
  background-clip: padding-box;
}

.telegram-monitor-task-config__global-keyword-textarea-shell {
  position: relative;
}

.telegram-monitor-task-config__keyword-textarea-highlight {
  position: absolute;
  inset: 0;
  z-index: 0;
  margin: 0;
  overflow: hidden;
  pointer-events: none;
  white-space: pre-wrap;
}

.telegram-monitor-task-config__keyword-textarea-input {
  position: relative;
  z-index: 1;
  border-color: transparent;
  background: transparent;
  color: transparent;
  caret-color: var(--text-primary);
  -webkit-text-fill-color: transparent;
}

.telegram-monitor-task-config__keyword-textarea-input::placeholder {
  color: var(--text-tertiary);
  -webkit-text-fill-color: var(--text-tertiary);
}

.telegram-monitor-task-config__keyword-textarea-highlight-segment.is-text {
  color: var(--text-primary);
}

.telegram-monitor-task-config__keyword-textarea-highlight-segment.is-operator {
  color: #3390ec;
  font-weight: inherit;
  text-shadow:
    0.22px 0 0 currentColor,
    -0.22px 0 0 currentColor;
}

[data-theme='light'] .telegram-monitor-task-config__keyword-textarea-highlight-segment.is-operator {
  color: #229ed9;
}

.telegram-monitor-task-config__entry-btn {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  min-width: 0;
  padding: 0;
  border: none;
  background: transparent;
  color: #3390ec;
  font-size: 12px;
  font-weight: 800;
  line-height: 1;
  cursor: pointer;
}

.telegram-monitor-task-config__entry-btn:hover {
  color: var(--accent-gold);
}

.telegram-monitor-task-config__entry-btn.is-blacklist {
  color: var(--accent-red);
}

.telegram-monitor-task-config__entry-btn.is-whitelist {
  color: #3390ec;
}

.telegram-monitor-task-config__entry-btn.is-blacklist:hover,
.telegram-monitor-task-config__entry-btn.is-whitelist:hover {
  color: var(--accent-gold);
}

.telegram-monitor-task-config__chips {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.telegram-monitor-task-config__keyword-chip-area {
  grid-column: 1 / -1;
  min-width: 0;
}

.telegram-monitor-task-config__chip-row {
  position: relative;
  display: flex;
  min-height: 28px;
  flex-wrap: wrap;
  gap: 6px 8px;
  align-items: center;
  padding: 3px 8px;
  border: none;
  border-radius: 6px;
  background: color-mix(in srgb, var(--bg-input) 68%, var(--text-tertiary) 32%);
}

[data-theme='light'] .telegram-monitor-task-config__chip-row {
  background: color-mix(in srgb, var(--bg-input) 78%, var(--text-tertiary) 22%);
}

.telegram-monitor-task-config__chip-row.is-empty {
  min-height: 28px;
  padding-right: 28px;
}

.telegram-monitor-task-config__chip-empty {
  display: block;
  width: 1px;
  height: 24px;
}

.telegram-monitor-task-config__chip-row-delete {
  position: absolute;
  right: 5px;
  top: 50%;
  width: 18px;
  height: 18px;
  padding: 0;
  transform: translateY(-50%);
  border: none;
  background: none;
  color: var(--text-tertiary);
  cursor: pointer;
  transition: color 0.2s ease;
}

.telegram-monitor-task-config__chip-row-delete:hover {
  color: var(--accent-gold);
}

.telegram-monitor-task-config__chip-row-delete svg {
  width: 12px;
  height: 12px;
}

.telegram-monitor-task-config__chip-row-delete polyline,
.telegram-monitor-task-config__chip-row-delete path {
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.telegram-monitor-task-config__chip {
  --telegram-chip-color: #3390ec;
  position: relative;
  display: inline-flex;
  min-width: 0;
  max-width: 240px;
  min-height: 24px;
  align-items: center;
  overflow: hidden;
  border: 1px solid var(--telegram-chip-color);
  border-radius: 6px;
  background: var(--telegram-chip-color);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.22),
    inset 0 -2px 0 rgba(0, 0, 0, 0.28),
    0 2px 0 rgba(0, 0, 0, 0.22),
    0 5px 10px rgba(0, 0, 0, 0.22);
  color: #f8fbff;
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  cursor: pointer;
}

.telegram-monitor-task-config__chip::before,
.telegram-monitor-task-config__chip::after {
  content: '';
  position: absolute;
  left: 1px;
  right: 1px;
  pointer-events: none;
}

.telegram-monitor-task-config__chip::before {
  top: 1px;
  height: 44%;
  border-radius: 5px 5px 4px 4px;
  background: linear-gradient(
    to bottom,
    rgba(255, 255, 255, 0.28),
    rgba(255, 255, 255, 0.12) 48%,
    rgba(255, 255, 255, 0)
  );
}

.telegram-monitor-task-config__chip::after {
  bottom: 1px;
  height: 8px;
  border-radius: 0 0 5px 5px;
  background: linear-gradient(to top, rgba(0, 0, 0, 0.22), rgba(0, 0, 0, 0));
}

.telegram-monitor-task-config__chip > .telegram-monitor-task-config__chip-text,
.telegram-monitor-task-config__chip strong {
  position: relative;
  z-index: 1;
}

.telegram-monitor-task-config__chip > .telegram-monitor-task-config__chip-text {
  display: inline-flex;
  min-width: 0;
  align-items: center;
  overflow: hidden;
  padding: 3px 4px 3px 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.telegram-monitor-task-config__chip-text span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.telegram-monitor-task-config__chip-operator {
  display: inline-flex;
  align-items: center;
  align-self: center;
  padding: 0 3px;
  color: #9ca3af;
  font-style: normal;
  font-weight: 800;
  line-height: 1;
}

.telegram-monitor-task-config__chip strong {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 3px 8px 3px 4px;
  color: inherit;
  font-size: 13px;
  font-weight: 600;
  line-height: 1;
}

[data-theme='light'] .telegram-monitor-task-config__chip {
  --telegram-chip-color: #229ed9;
  color: #f8fbff;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.34),
    inset 0 -2px 0 rgba(0, 83, 130, 0.26),
    0 2px 0 rgba(0, 94, 148, 0.18),
    0 5px 10px rgba(0, 94, 148, 0.16);
}

.telegram-monitor-task-config__chip.is-blacklist {
  --telegram-chip-color: #dc2626;
}

[data-theme='light'] .telegram-monitor-task-config__chip.is-blacklist {
  --telegram-chip-color: #b91c1c;
}

.telegram-monitor-task-config__state-btn {
  width: 100%;
  color: var(--text-tertiary);
  font-weight: 700;
}

.telegram-monitor-task-config__state-btn:hover {
  color: var(--text-primary);
}

.telegram-monitor-task-config__create-task-btn {
  width: 112px;
  height: 40px;
  min-height: 40px;
  box-sizing: border-box;
}

.telegram-monitor-task-config__create-task-btn:disabled {
  height: 40px;
  min-height: 40px;
}

.telegram-monitor-task-config__create-task-btn.is-keyword-empty:not(:disabled) {
  background-color: var(--bg-segment) !important;
  color: var(--text-secondary) !important;
  border: none;
  cursor: not-allowed;
  box-shadow: none;
}

.telegram-monitor-task-config__create-task-btn.is-keyword-empty:not(:disabled):hover {
  background-color: var(--bg-segment) !important;
  color: var(--text-secondary) !important;
  filter: none;
}

.telegram-monitor-task-config__state-btn.is-active {
  color: var(--text-primary);
  border-color: var(--text-primary);
  background: var(--bg-input);
}

.telegram-monitor-task-config__state-btn.is-active:hover {
  color: var(--text-primary);
  border-color: var(--text-primary);
  background: var(--bg-input);
}

.telegram-monitor-task-config__topic-select {
  position: relative;
}

.telegram-monitor-task-config__topic-trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  height: 40px;
  min-width: 0;
  padding: 0 12px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: var(--bg-input);
  color: var(--text-primary);
  font-size: 13px;
  cursor: pointer;
}

.telegram-monitor-task-config__topic-trigger span {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.telegram-monitor-task-config__topic-trigger .arrow {
  flex: 0 0 10px;
  width: 10px;
  height: 10px;
  margin-left: 8px;
  color: var(--text-secondary);
  transition: transform 0.2s;
}

.telegram-monitor-task-config__topic-trigger .arrow.open {
  transform: rotate(180deg);
}

.telegram-monitor-task-config__topic-menu {
  position: absolute;
  z-index: 30;
  top: calc(100% + 4px);
  left: 0;
  right: 0;
  display: flex;
  flex-direction: column;
  max-height: 220px;
  overflow-y: auto;
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: var(--bg-card);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
}

.telegram-monitor-task-config__topic-menu::-webkit-scrollbar,
:deep(.custom-dropdown-list)::-webkit-scrollbar {
  width: 4px;
  height: 4px;
}

.telegram-monitor-task-config__topic-menu::-webkit-scrollbar-track,
:deep(.custom-dropdown-list)::-webkit-scrollbar-track {
  background: transparent;
}

.telegram-monitor-task-config__topic-menu::-webkit-scrollbar-thumb,
:deep(.custom-dropdown-list)::-webkit-scrollbar-thumb {
  border-radius: 4px;
  background: var(--text-tertiary);
}

.telegram-monitor-task-config__topic-menu::-webkit-scrollbar-thumb:hover,
:deep(.custom-dropdown-list)::-webkit-scrollbar-thumb:hover {
  background: var(--text-secondary);
}

:deep(.custom-dropdown-list) {
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.telegram-monitor-task-config__topic-option {
  display: block;
  width: 100%;
  height: 34px;
  min-height: 34px;
  min-width: 0;
  padding: 0 12px;
  border: none;
  background: transparent;
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 400;
  line-height: 34px;
  overflow: hidden;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}

.telegram-monitor-task-config__topic-option--all {
  border-bottom: 1px solid color-mix(in srgb, var(--border-color) 72%, transparent);
}

.telegram-monitor-task-config__topic-option:hover {
  background: var(--bg-segment);
}

.telegram-monitor-task-config__topic-option.active {
  color: var(--accent-gold);
  font-weight: 600;
}

.telegram-monitor-task-config__topic-empty {
  padding: 10px;
  color: var(--text-tertiary);
  font-size: 12px;
}

:deep(.telegram-monitor-task-config__option--anonymous) {
  color: var(--telegram-monitor-anonymous-color) !important;
}

:deep(.telegram-monitor-task-config__option--anonymous .custom-select-icon) {
  color: var(--telegram-monitor-anonymous-color) !important;
}

.telegram-monitor-task-config__chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border-color: color-mix(in srgb, var(--telegram-chip-color) 35%, var(--border-color));
}

.telegram-monitor-task-config__chip.is-whitelist strong {
  color: var(--accent-red);
}

.telegram-monitor-task-config__chip.is-blacklist strong {
  color: #fff;
}

.telegram-monitor-task-config__groups {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.telegram-monitor-task-config__groups-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 24px;
}

.telegram-monitor-task-config__add-group-pill {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  min-height: 24px;
  padding: 3px 8px;
  border: 1px dashed var(--border-color);
  border-radius: 6px;
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  font-family: inherit;
  line-height: 1;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    color 0.2s ease,
    background-color 0.2s ease;
}

.telegram-monitor-task-config__add-group-pill:hover {
  color: var(--accent-gold);
  border-color: var(--accent-gold);
}

.telegram-monitor-task-config__global-keyword-pill {
  margin-left: auto;
}

.telegram-monitor-task-config__global-keyword-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
}

.telegram-monitor-task-config__global-keyword-field {
  min-width: 0;
}

.telegram-monitor-task-config__global-keyword-mode-tabs {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  height: 28px;
  gap: 3px;
  padding: 3px;
  border-radius: 6px;
  background: var(--bg-segment);
}

.telegram-monitor-task-config__global-keyword-mode-btn {
  height: 100%;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition:
    background-color 0.16s ease,
    color 0.16s ease;
}

.telegram-monitor-task-config__global-keyword-mode-btn.is-active {
  color: var(--text-primary);
  background: var(--bg-segment-active);
  box-shadow: var(--shadow-segment);
}

.telegram-monitor-task-config__global-keyword-mode-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.telegram-monitor-task-config__global-keyword-label {
  display: block;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
}

.telegram-monitor-task-config__global-keyword-label.is-right {
  text-align: right;
}

.telegram-monitor-task-config__global-keyword-textarea {
  width: 100%;
  box-sizing: border-box;
  min-height: 92px;
  max-height: 106px;
  padding: 9px 10px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: var(--bg-input);
  color: var(--text-primary);
  font-family: inherit;
  font-size: 11px;
  letter-spacing: 0.55px;
  line-height: 17px;
  overflow-y: hidden;
  resize: none;
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.telegram-monitor-task-config__global-keyword-textarea::-webkit-scrollbar {
  width: 8px;
}

.telegram-monitor-task-config__global-keyword-textarea::-webkit-scrollbar-track {
  background: transparent;
}

.telegram-monitor-task-config__global-keyword-textarea::-webkit-scrollbar-thumb {
  border: 2px solid transparent;
  border-radius: 999px;
  background: var(--text-tertiary);
  background-clip: padding-box;
}

.telegram-monitor-task-config__global-keyword-textarea.telegram-monitor-task-config__keyword-textarea-input {
  border-color: transparent;
  background: transparent;
  color: transparent;
  caret-color: var(--text-primary);
  -webkit-text-fill-color: transparent;
}

.telegram-monitor-task-config__floating-tooltip {
  position: fixed;
  z-index: var(--z-floating-tooltip, 2147483000);
  max-width: min(320px, calc(100vw - 20px));
  min-width: 76px;
  padding: 6px 8px;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-segment);
  color: var(--text-primary);
  font-size: 11px;
  line-height: 1.35;
  white-space: pre-line;
  overflow-wrap: anywhere;
  word-break: break-word;
  text-align: left;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.18);
  pointer-events: auto;
  user-select: text;
  transform: translateY(-100%);
}

.telegram-monitor-task-config__group {
  position: relative;
  border: none;
  border-radius: 0;
  background: transparent;
}

.telegram-monitor-task-config__group::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  height: 2px;
  border-radius: 999px;
  opacity: 0;
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
}

.telegram-monitor-task-config__group.has-drop-before::after {
  top: -6px;
  opacity: 1;
}

.telegram-monitor-task-config__group.has-drop-after::after {
  bottom: -6px;
  opacity: 1;
}

.telegram-monitor-task-config__group-head {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 40px;
  padding: 4px 0;
  border-bottom: none;
}

.telegram-monitor-task-config__group-leading {
  display: grid;
  grid-template-rows: 10px 10px;
  gap: 4px;
  flex: 0 0 10px;
  width: 10px;
  height: 24px;
}

.telegram-monitor-task-config__group-leading-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 10px;
  height: 10px;
  padding: 0;
  border: none;
  border-radius: 2px;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.telegram-monitor-task-config__group-leading-btn:hover:not(:disabled) {
  color: var(--accent-gold);
  background: transparent;
}

.telegram-monitor-task-config__default {
  appearance: none;
  width: 22px;
  height: 22px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--bg-input);
  cursor: pointer;
}

.telegram-monitor-task-config__default.active {
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'%3E%3Cpath fill='none' stroke='%2322c55e' stroke-linecap='round' stroke-linejoin='round' stroke-width='2.8' d='M3.2 9.3 7.2 13.2 14.8 4.9'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: center;
  background-size: 14px 14px;
}

.telegram-monitor-task-config__fold {
  flex: 0 0 auto;
}

.telegram-monitor-task-config__fold svg {
  width: 8px;
  height: 8px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
  transition: transform 0.16s ease;
}

.telegram-monitor-task-config__fold.collapsed svg {
  transform: rotate(-90deg);
}

.telegram-monitor-task-config__handle {
  display: grid;
  grid-template-columns: repeat(2, 2px);
  grid-template-rows: repeat(2, 2px);
  place-content: center;
  place-items: center;
  gap: 2px;
  cursor: grab;
  transform: translateY(1px);
}

.telegram-monitor-task-config__handle span {
  display: block;
  width: 2px;
  height: 2px;
  border-radius: 999px;
  background: currentColor;
}

.telegram-monitor-task-config__group-title {
  min-width: 0;
  flex: 1;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-primary);
  font-size: 20px;
  font-weight: 700;
  line-height: 1.2;
  text-align: left;
  cursor: text;
}

.telegram-monitor-task-config__group-input {
  flex: 1;
  height: 28px;
  min-width: 0;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-primary);
  font-size: 20px;
  font-weight: 700;
  line-height: 1.2;
  padding: 0 8px;
}

.telegram-monitor-task-config__mini {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border: none;
  border-radius: 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.telegram-monitor-task-config__mini:disabled,
.telegram-monitor-task-config__mini.is-disabled {
  color: color-mix(in srgb, var(--text-secondary) 45%, transparent);
  cursor: not-allowed;
}

.telegram-monitor-task-config__mini:hover:not(:disabled):not(.is-disabled) {
  color: var(--accent-gold);
}

.telegram-monitor-task-config__confirm-group-btn {
  color: var(--accent-green);
}

.telegram-monitor-task-config__confirm-group-btn:hover:not(:disabled) {
  color: var(--accent-gold);
}

.telegram-monitor-task-config__delete-group-btn:hover:not(:disabled):not(.is-disabled) {
  color: var(--accent-red);
}

.telegram-monitor-task-config__confirm-group-btn svg,
.telegram-monitor-task-config__delete-group-btn svg {
  display: block;
  width: 17px;
  height: 17px;
  fill: none;
}

.telegram-monitor-task-config__confirm-group-btn path {
  fill: none;
  stroke: currentColor;
  stroke-width: 2.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.telegram-monitor-task-config__task-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  padding: 10px 0 0;
}

.telegram-monitor-task-config__task-list.is-empty-drop-target {
  position: relative;
  min-height: 14px;
}

.telegram-monitor-task-config__task-list.is-empty-drop-target::before {
  content: '';
  display: block;
  height: 2px;
  border-radius: 999px;
  background: transparent;
}

.telegram-monitor-task-config__task-list.is-empty-drop-target-active::before {
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
}

@media (max-width: 640px) {
  .telegram-monitor-task-config__form,
  .telegram-monitor-task-config__task-list {
    grid-template-columns: 1fr;
  }

  .telegram-monitor-task-config__inline--with-action {
    grid-template-columns: minmax(0, 1fr);
  }

  .telegram-monitor-task-config__create-task-btn {
    width: 100%;
  }

  .telegram-monitor-task-config__groups-toolbar {
    align-items: flex-start;
    flex-direction: column;
    gap: 6px;
  }

  .telegram-monitor-task-config__global-keyword-pill {
    margin-left: 0;
  }

}
</style>
