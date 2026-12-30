<script setup>
import { orderEntryTitle as vOrderEntryTitle } from '@/directives/orderEntryTitle'
import SocialMonitorNotificationFields from '@/components/socialMedia/SocialMonitorNotificationFields.vue'
import SocialMonitorTaskHeaderActions from '@/components/socialMedia/SocialMonitorTaskHeaderActions.vue'
import { readSocialMonitorNotification, requestSocialMonitorNotificationPermission } from '@/components/socialMedia/socialMonitorNotificationSettings'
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
import DiscordMonitorGlobalKeywordsPanel from '@/components/discordMonitor/DiscordMonitorGlobalKeywordsPanel.vue'
import DiscordMonitorKeywordFields from '@/components/discordMonitor/DiscordMonitorKeywordFields.vue'
import { keywordRuleFields, keywordTextIsValid } from '@/components/socialMedia/socialMonitorKeywordRules.js'
import MonitorTaskKeywordField from '@/components/socialMedia/MonitorTaskKeywordField.vue'
import DiscordMonitorTaskCard from '@/components/discordMonitor/DiscordMonitorTaskCard.vue'
import DiscordMonitorTaskCardHeader from '@/components/discordMonitor/DiscordMonitorTaskCardHeader.vue'
import DiscordMonitorTaskSettingsModal from '@/components/discordMonitor/DiscordMonitorTaskSettingsModal.vue'
import { DISCORD_ACCOUNT_LOGO_MASK_URL } from '@/components/account/socialAccounts/discordLogoIcon'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import {
  createDiscordMonitorTask,
  createDiscordMonitorTaskGroup,
  deleteDiscordMonitorTask,
  deleteDiscordMonitorTaskGroup,
  fetchDiscordMonitorTasks,
  saveDiscordMonitorTaskGroupLayout,
  updateDiscordMonitorTask,
  updateDiscordMonitorTaskGroup,
} from '@/components/discordMonitor/discordMonitorTaskService'
import {
  createDocumentPointerDragController,
  resolveLooseVerticalDropTarget,
} from '@/composables/shared/useLooseVerticalDragDrop'

const props = defineProps({
  selectedAccountId: { type: String, default: '' },
  accounts: { type: Array, default: () => [] },
  cards: { type: Object, default: () => ({ guilds: [], channels: [], threads: [], members: [] }) },
})

const emit = defineEmits(['tasks-change'])

const DISCORD_MONITOR_TASK_CARD_COLLAPSE_STORAGE_KEY = 'trade_discord_monitor_task_card_collapsed'
const DISCORD_MONITOR_CUSTOM_TOOLTIP_HIDE_DELAY_MS = 180
const discordTaskLogoMaskStyle = Object.freeze({
  '--discord-monitor-task-logo-mask': DISCORD_ACCOUNT_LOGO_MASK_URL,
})

const tasks = ref([])
const taskGroups = ref([])
const defaultGroupId = ref('')
const loading = ref(false)
const saving = ref(false)
const togglingTaskIds = ref(new Set())
const focusedTaskId = ref('')
const editingGroupId = ref('')
const editingGroupTitle = ref('')
const editingTaskId = ref('')
const editingTaskAlias = ref('')
const settingsTaskId = ref('')
const settingsKeywordMode = ref('off')
const settingsBlacklistText = ref('')
const settingsWhitelistText = ref('')
const settingsUseGlobalKeywords = ref(true)
const settingsNotification = ref(readSocialMonitorNotification())
const settingsMediaDownload = ref(false)
const settingsCooldownSeconds = ref('')
const settingsSaving = ref(false)
const draggingGroupId = ref('')
const groupDropTargetId = ref('')
const groupDropPlacement = ref('')
const draggingTaskId = ref('')
const taskDropTargetGroupId = ref('')
const taskDropTargetId = ref('')
const taskDropPlacement = ref('')
const taskAliasInputRefs = new Map()
let optimisticDiscordMonitorTaskSeq = 0
const taskConfigTooltip = ref({
  visible: false,
  text: '',
  left: 0,
  top: 0,
})
let taskPollingTimer = null
let taskPollingActive = false
let taskPollingRequestActive = false
let taskConfigTooltipHideTimer = null
let taskConfigTooltipTargetHovered = false
let taskConfigTooltipHovered = false
const form = reactive({
  alias: '',
  groupId: '',
  targetCardId: '',
  senderCardId: '',
  keywordMode: 'off',
  blacklistText: '',
  whitelistText: '',
  useGlobalKeywords: true,
  notification: readSocialMonitorNotification('discord'),
  mediaDownload: false,
  cooldownSeconds: '',
})

const keywordModeOptions = Object.freeze([
  { id: 'off', labelKey: 'ui.app.text.discord_monitor_task_keyword_mode_off' },
  { id: 'on', labelKey: 'ui.app.text.discord_monitor_task_keyword_mode_on' },
])

const flattenedCards = computed(() => [
  ...(props.cards?.guilds || []),
  ...(props.cards?.channels || []),
  ...(props.cards?.threads || []),
  ...(props.cards?.members || []),
])
const accountMap = computed(
  () => new Map(props.accounts.map((account) => [String(account?.id || ''), account])),
)
const cardMap = computed(
  () => new Map(flattenedCards.value.map((card) => [String(card?.discord_card_id || ''), card])),
)
const currentGroupId = computed(
  () => defaultGroupId.value || taskGroups.value[0]?.id || '',
)
const getCurrentDiscordMonitorTaskGroupId = () => String(currentGroupId.value || '').trim()
const availableCards = computed(() =>
  flattenedCards.value.filter((card) => {
    const cardAccountId = String(card?.discord_account_id || '').trim()
    return cardAccountId === props.selectedAccountId
  }),
)
const targetCards = computed(() =>
  availableCards.value.filter((card) => String(card?.discord_card_type || '').trim() !== 'member'),
)
const senderCards = computed(() =>
  availableCards.value.filter((card) => String(card?.discord_card_type || '').trim() === 'member'),
)
const filteredTasks = computed(() =>
  tasks.value.filter(
    (task) => String(task?.discord_account_id || '').trim() === props.selectedAccountId,
  ),
)
const displayGroups = computed(() => {
  const taskMap = new Map(filteredTasks.value.map((task) => [task.discord_monitor_task_id, task]))
  const used = new Set()
  const groups = taskGroups.value.map((group) => {
    const groupTasks = group.taskIds.map((taskId) => taskMap.get(taskId)).filter(Boolean)
    groupTasks.forEach((task) => used.add(task.discord_monitor_task_id))
    return { ...group, tasks: groupTasks }
  })
  const ungrouped = filteredTasks.value.filter((task) => !used.has(task.discord_monitor_task_id))
  if (ungrouped.length) {
    groups.push({
      id: 'discord-task-group-ungrouped',
      title: '',
      tasks: ungrouped,
      readonly: true,
    })
  }
  return groups
})

const getAccountLabel = (accountId) => {
  const account = accountMap.value.get(String(accountId || '').trim())
  return (
    account?.nickname ||
    account?.botDisplayName ||
    account?.botUsername ||
    accountId ||
    tGlobal('ui.app.text.discord_value_unavailable')
  )
}

const getCardLabel = (cardId) => {
  const card = cardMap.value.get(String(cardId || '').trim())
  return (
    card?.discord_card_nickname ||
    card?.discord_object_name ||
    cardId ||
    tGlobal('ui.app.text.discord_value_unavailable')
  )
}

const getGroupTitle = (group) => {
  const title = String(group?.title || '').trim()
  if (title && title !== 'default') return title
  return tGlobal('ui.app.text.discord_monitor_task_default_group_title')
}

const emptyText = () => '--'

const getKeywordModeLabel = (mode) => {
  return tGlobal(mode === 'off' ? keywordModeOptions[0].labelKey : keywordModeOptions[1].labelKey)
}

const savedGlobalKeywords = ref({})
const draftGlobalBlacklist = computed(() => savedGlobalKeywords.value?.blacklist_keywords || [])
const draftGlobalWhitelist = computed(() => savedGlobalKeywords.value?.whitelist_keywords || [])

const getTaskKeywordRow = (task) => [
  {
    id: 'blacklist',
    kind: 'blacklist',
    fields: task.discord_negative_keywords || [],
    globalFields: task.discord_use_global_keywords && task.discord_keyword_mode !== 'off'
      ? draftGlobalBlacklist.value
      : [],
  },
  {
    id: 'whitelist',
    kind: 'whitelist',
    fields: task.discord_keywords || [],
    globalFields: task.discord_use_global_keywords && task.discord_keyword_mode !== 'off'
      ? draftGlobalWhitelist.value
      : [],
  },
]

const getTaskSenderText = (task) =>
  task?.discord_sender_card_id ? getCardLabel(task.discord_sender_card_id) : tGlobal('ui.app.text.discord_monitor_task_sender_any')

const getTaskCooldownText = (task) => {
  const seconds = Number(task?.discord_trigger_cool_down_seconds || 0) || 0
  return seconds > 0 ? `${seconds}s` : emptyText()
}

const getTaskRecordText = (enabled) =>
  enabled ? tGlobal('ui.app.text.discord_monitor_task_state_on') : tGlobal('ui.app.text.discord_monitor_task_state_off')

const getTaskMetaRows = (task) => [
  [
    {
      id: 'account',
      labelKey: 'ui.app.text.discord_monitor_task_card_account_label',
      value: getAccountLabel(task?.discord_account_id),
    },
    {
      id: 'target',
      labelKey: 'ui.app.text.discord_monitor_task_card_target_label',
      value: getCardLabel(task?.discord_target_card_id),
    },
  ],
  [
    {
      id: 'sender',
      labelKey: 'ui.app.text.discord_monitor_task_card_sender_label',
      value: getTaskSenderText(task),
    },
    {
      id: 'keyword-mode',
      labelKey: 'ui.app.text.discord_monitor_task_keyword_mode_label',
      value: getKeywordModeLabel(task?.discord_keyword_mode),
    },
  ],
  getTaskKeywordRow(task),
  [
    {
      id: 'cooldown',
      labelKey: 'ui.app.text.discord_monitor_task_cooldown_label',
      value: getTaskCooldownText(task),
    },
    {
      id: 'message-record',
      labelKey: 'strategy.strategy_alert.tooltip.system_pop_up_window',
      value: getTaskRecordText(task?.notification?.enableNotify !== false),
    },
  ],
  [
    {
      id: 'media-download',
      labelKey: 'ui.app.text.discord_monitor_task_media_download',
      value: getTaskRecordText(task?.discord_enable_media),
    },
    {
      id: 'trigger-count',
      labelKey: 'ui.app.text.discord_monitor_task_trigger_count_label',
      value: String(task?.discord_trigger_count || 0),
    },
  ],
]

const readDiscordMonitorTaskCardCollapseMap = () => {
  if (typeof localStorage === 'undefined') return {}
  try {
    const parsed = JSON.parse(localStorage.getItem(DISCORD_MONITOR_TASK_CARD_COLLAPSE_STORAGE_KEY) || '{}')
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {}
  } catch {
    return {}
  }
}

const collapsedDiscordTaskIds = ref(new Set(Object.keys(readDiscordMonitorTaskCardCollapseMap())))

const writeDiscordMonitorTaskCardCollapsed = (taskId, collapsed) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId || typeof localStorage === 'undefined') return
  try {
    const nextMap = readDiscordMonitorTaskCardCollapseMap()
    if (collapsed) nextMap[normalizedTaskId] = true
    else delete nextMap[normalizedTaskId]
    localStorage.setItem(DISCORD_MONITOR_TASK_CARD_COLLAPSE_STORAGE_KEY, JSON.stringify(nextMap))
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
  }, DISCORD_MONITOR_CUSTOM_TOOLTIP_HIDE_DELAY_MS)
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

const getTaskId = (task) => String(task?.discord_monitor_task_id || '').trim()

const isOptimisticDiscordMonitorTask = (task) =>
  Boolean(task?.is_optimistic || task?._is_frontend_optimistic_task)

const normalizeDiscordMonitorTaskSignatureList = (items) =>
  (Array.isArray(items) ? items : [])
    .map((item) => String(item || '').trim())
    .filter(Boolean)
    .sort()

const normalizeDiscordMonitorTaskSignatureObject = (value) => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return {}
  return Object.keys(value)
    .sort()
    .reduce((next, key) => {
      const item = value[key]
      if (Array.isArray(item)) {
        next[key] = normalizeDiscordMonitorTaskSignatureList(item)
      } else if (item && typeof item === 'object') {
        next[key] = normalizeDiscordMonitorTaskSignatureObject(item)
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

const buildDiscordMonitorTaskSignature = (payload = {}) =>
  JSON.stringify({
    discordAccountId: String(payload.discordAccountId || '').trim(),
    discordTaskGroupId: String(payload.discordTaskGroupId || '').trim(),
    discordTargetCardId: String(payload.discordTargetCardId || '').trim(),
    discordSenderCardId: String(payload.discordSenderCardId || '').trim(),
    discordKeywordMode: String(payload.discordKeywordMode || 'off').trim() || 'off',
    discordKeywordBlacklistText: String(payload.discordKeywordBlacklistText || '').trim(),
    discordKeywordWhitelistText: String(payload.discordKeywordWhitelistText || '').trim(),
    discordKeywords: normalizeDiscordMonitorTaskSignatureList(payload.discordKeywords),
    discordNegativeKeywords: normalizeDiscordMonitorTaskSignatureList(payload.discordNegativeKeywords),
    discordUseGlobalKeywords: Boolean(payload.discordUseGlobalKeywords),
    discordEnableMedia: Boolean(payload.discordEnableMedia),
    notification: normalizeDiscordMonitorTaskSignatureObject(payload.notification),
    discordTriggerCoolDownSeconds: Number(payload.discordTriggerCoolDownSeconds || 0) || 0,
  })

const buildDiscordMonitorTaskSignatureFromTask = (task) =>
  buildDiscordMonitorTaskSignature({
    discordAccountId: task?.discord_account_id,
    discordTaskGroupId: task?.discord_task_group_id,
    discordTargetCardId: task?.discord_target_card_id,
    discordSenderCardId: task?.discord_sender_card_id,
    discordKeywordMode: task?.discord_keyword_mode,
    discordKeywordBlacklistText: task?.discord_keyword_blacklist_text,
    discordKeywordWhitelistText: task?.discord_keyword_whitelist_text,
    discordKeywords: task?.discord_keywords,
    discordNegativeKeywords: task?.discord_negative_keywords,
    discordUseGlobalKeywords: task?.discord_use_global_keywords,
    discordEnableMedia: task?.discord_enable_media,
    notification: task?.notification,
    discordTriggerCoolDownSeconds: task?.discord_trigger_cool_down_seconds,
  })

const buildOptimisticDiscordMonitorTask = (tempTaskId, payload) => ({
  discord_monitor_task_id: tempTaskId,
  discord_task_alias: String(payload.discordTaskAlias || '').trim(),
  discord_account_id: String(payload.discordAccountId || '').trim(),
  discord_task_group_id: String(payload.discordTaskGroupId || '').trim(),
  discord_target_card_id: String(payload.discordTargetCardId || '').trim(),
  discord_sender_card_id: String(payload.discordSenderCardId || '').trim(),
  discord_keyword_mode: String(payload.discordKeywordMode || 'off').trim() || 'off',
  discord_keyword_blacklist_text: String(payload.discordKeywordBlacklistText || '').trim(),
  discord_keyword_whitelist_text: String(payload.discordKeywordWhitelistText || '').trim(),
  discord_keywords: normalizeDiscordMonitorTaskSignatureList(payload.discordKeywords),
  discord_negative_keywords: normalizeDiscordMonitorTaskSignatureList(payload.discordNegativeKeywords),
  discord_use_global_keywords: Boolean(payload.discordUseGlobalKeywords),
  discord_enable_media: Boolean(payload.discordEnableMedia),
  notification: payload.notification,
  discord_trigger_cool_down_seconds: Number(payload.discordTriggerCoolDownSeconds || 0) || 0,
  discord_trigger_count: 0,
  enabled: true,
  status: 'LOADING',
  creation_time: new Date().toISOString(),
  is_optimistic: true,
  _is_frontend_optimistic_task: true,
  _optimistic_signature: buildDiscordMonitorTaskSignature(payload),
  _ui_key: tempTaskId,
})

const insertOptimisticDiscordMonitorTask = (task) => {
  const tempTaskId = getTaskId(task)
  if (!tempTaskId) return
  const targetGroupId = String(task.discord_task_group_id || getCurrentDiscordMonitorTaskGroupId()).trim()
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
  emit('tasks-change', {
    tasks: tasks.value,
    groups: taskGroups.value,
    defaultGroupId: defaultGroupId.value,
  })
}

const mergeOptimisticDiscordMonitorTasksIntoSnapshot = (snapshot) => {
  const optimisticTasks = tasks.value.filter(isOptimisticDiscordMonitorTask)
  if (!optimisticTasks.length || !Array.isArray(snapshot?.tasks) || !Array.isArray(snapshot?.groups)) return snapshot
  const optimisticTaskIds = new Set(optimisticTasks.map(getTaskId).filter(Boolean))
  const optimisticTasksBySignature = new Map()
  optimisticTasks.forEach((task) => {
    const signature = String(task?._optimistic_signature || buildDiscordMonitorTaskSignatureFromTask(task))
    const queue = optimisticTasksBySignature.get(signature) || []
    queue.push(task)
    optimisticTasksBySignature.set(signature, queue)
  })
  const matchedOptimisticTaskIds = new Set()
  const snapshotTasks = snapshot.tasks.map((task) => {
    const signature = buildDiscordMonitorTaskSignatureFromTask(task)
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
    if (!currentGroupOptimisticIds.length) {
      const hasMatchedOptimisticTask = (currentGroup?.taskIds || []).some((taskId) =>
        matchedOptimisticTaskIds.has(taskId),
      )
      return hasMatchedOptimisticTask ? { ...group, collapsed: false } : group
    }
    return {
      ...group,
      collapsed: false,
      taskIds: [...currentGroupOptimisticIds, ...group.taskIds.filter((taskId) => !optimisticTaskIds.has(taskId))],
    }
  })
  return {
    ...snapshot,
    tasks: nextTasks,
    groups: nextGroups,
  }
}

const resolveOptimisticDiscordMonitorTask = (tempTaskId, task) => {
  const realTaskId = getTaskId(task)
  if (!tempTaskId || !realTaskId) return
  const tempTask = tasks.value.find((item) => getTaskId(item) === tempTaskId)
  const targetGroupId = String(
    task?.discord_task_group_id || tempTask?.discord_task_group_id || getCurrentDiscordMonitorTaskGroupId(),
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
  emit('tasks-change', {
    tasks: tasks.value,
    groups: taskGroups.value,
    defaultGroupId: defaultGroupId.value,
  })
}

const removeLocalDiscordMonitorTask = (taskId) => {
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
    settingsKeywordMode.value = 'off'
    settingsBlacklistText.value = ''
    settingsWhitelistText.value = ''
    settingsUseGlobalKeywords.value = true
    settingsNotification.value = readSocialMonitorNotification()
    settingsMediaDownload.value = false
    settingsCooldownSeconds.value = ''
  }
  if (focusedTaskId.value === normalizedTaskId) focusedTaskId.value = ''
  emit('tasks-change', {
    tasks: tasks.value,
    groups: taskGroups.value,
    defaultGroupId: defaultGroupId.value,
  })
  return true
}

const isDiscordMonitorTaskToggling = (task) => {
  const taskId = getTaskId(task)
  return Boolean(taskId && togglingTaskIds.value.has(taskId))
}

const setDiscordMonitorTaskToggling = (taskId, toggling) => {
  const nextIds = new Set(togglingTaskIds.value)
  if (toggling) {
    nextIds.add(taskId)
  } else {
    nextIds.delete(taskId)
  }
  togglingTaskIds.value = nextIds
}

const hasTaskAlias = (task) => Boolean(String(task?.discord_task_alias || '').trim())

const getTaskIdentityText = (task) => {
  const taskId = getTaskId(task)
  const alias = String(task?.discord_task_alias || '').trim()
  return alias || (taskId ? `ID: ${taskId}` : 'ID: --')
}

const getTaskIdentityTooltip = (task) => {
  const taskId = getTaskId(task)
  return taskId ? `ID: ${taskId}` : ''
}

const getTaskStatusLabelKey = (task) =>
  isOptimisticDiscordMonitorTask(task)
    ? 'ui.formatters.text.loading'
    : task?.enabled === false
      ? 'ui.app.text.discord_monitor_task_state_off'
      : !task?.discord_task_runtime_ready
        ? 'ui.formatters.text.pending'
      : 'ui.app.text.discord_monitor_task_state_on'

const getTaskStatusClass = (task) =>
  isOptimisticDiscordMonitorTask(task)
    ? 'loading'
    : task?.enabled === false
      ? 'paused'
      : !task?.discord_task_runtime_ready
        ? 'pending'
      : 'running'

const isDiscordTaskCardCollapsed = (task) => collapsedDiscordTaskIds.value.has(getTaskId(task))

const toggleDiscordTaskCardCollapsed = (task) => {
  const taskId = getTaskId(task)
  if (!taskId) return
  const nextCollapsed = !collapsedDiscordTaskIds.value.has(taskId)
  const nextSet = new Set(collapsedDiscordTaskIds.value)
  if (nextCollapsed) nextSet.add(taskId)
  else nextSet.delete(taskId)
  collapsedDiscordTaskIds.value = nextSet
  writeDiscordMonitorTaskCardCollapsed(taskId, nextCollapsed)
}

const setTaskAliasInputRef = (taskId, element) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return
  if (element) taskAliasInputRefs.set(normalizedTaskId, element)
  else taskAliasInputRefs.delete(normalizedTaskId)
}

const replaceTask = (updatedTask) => {
  const taskId = getTaskId(updatedTask)
  if (!taskId) return
  tasks.value = tasks.value.map((task) =>
    getTaskId(task) === taskId ? { ...task, ...updatedTask } : task,
  )
}

const copyDiscordMonitorTaskId = async (task) => {
  if (isOptimisticDiscordMonitorTask(task)) return
  const taskId = getTaskId(task)
  if (!taskId) return
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(taskId)
    return
  }
  const textarea = document.createElement('textarea')
  textarea.value = taskId
  textarea.setAttribute('readonly', '')
  textarea.style.position = 'fixed'
  textarea.style.left = '-9999px'
  textarea.style.top = '-9999px'
  document.body.appendChild(textarea)
  textarea.select()
  document.execCommand('copy')
  textarea.remove()
}

const startEditTaskAlias = async (task) => {
  if (isOptimisticDiscordMonitorTask(task)) return
  const taskId = getTaskId(task)
  if (!taskId) return
  editingTaskId.value = taskId
  editingTaskAlias.value = String(task?.discord_task_alias || '').trim()
  await nextTick()
  taskAliasInputRefs.get(taskId)?.focus?.()
  taskAliasInputRefs.get(taskId)?.select?.()
}

const cancelEditTaskAlias = () => {
  editingTaskId.value = ''
  editingTaskAlias.value = ''
}

const saveTaskAlias = async (task) => {
  if (isOptimisticDiscordMonitorTask(task)) return
  const taskId = getTaskId(task)
  if (!taskId) return
  const updatedTask = await updateDiscordMonitorTask(taskId, {
    discordTaskAlias: String(editingTaskAlias.value || '').trim(),
  })
  replaceTask(updatedTask)
  cancelEditTaskAlias()
}

const copyTaskToForm = (task) => {
  if (isOptimisticDiscordMonitorTask(task)) return
  form.alias = ''
  form.targetCardId = String(task?.discord_target_card_id || '').trim()
  form.senderCardId = String(task?.discord_sender_card_id || '').trim()
  form.keywordMode = task.discord_keyword_mode === 'off' ? 'off' : 'on'
  form.blacklistText = String(task.discord_keyword_blacklist_text || '')
  form.whitelistText = String(task.discord_keyword_whitelist_text || '')
  form.useGlobalKeywords = Boolean(task?.discord_use_global_keywords)
  form.notification = { ...readSocialMonitorNotification(), ...task.notification }
  form.mediaDownload = Boolean(task?.discord_enable_media)
  form.cooldownSeconds = String(task?.discord_trigger_cool_down_seconds || '')
}

const openTaskSettings = (task) => {
  if (isOptimisticDiscordMonitorTask(task)) return
  const taskId = getTaskId(task)
  if (!taskId || settingsSaving.value) return
  settingsTaskId.value = taskId
  settingsKeywordMode.value = task.discord_keyword_mode === 'off' ? 'off' : 'on'
  settingsBlacklistText.value = String(task.discord_keyword_blacklist_text || '')
  settingsWhitelistText.value = String(task.discord_keyword_whitelist_text || '')
  settingsUseGlobalKeywords.value = Boolean(task?.discord_use_global_keywords)
  settingsNotification.value = { ...readSocialMonitorNotification(), ...task.notification }
  settingsMediaDownload.value = Boolean(task?.discord_enable_media)
  settingsCooldownSeconds.value = String(task?.discord_trigger_cool_down_seconds || '')
}

const closeTaskSettings = () => {
  settingsTaskId.value = ''
}

const saveTaskSettings = async () => {
  const taskId = String(settingsTaskId.value || '').trim()
  if (!taskId || settingsSaving.value) return
  if (settingsKeywordMode.value === 'on' && !keywordTextIsValid(settingsBlacklistText.value, settingsWhitelistText.value, false)) return
  settingsSaving.value = true
  try {
    const enabled = settingsKeywordMode.value === 'on'
    const updatedTask = await updateDiscordMonitorTask(taskId, {
      discordEnableMedia: Boolean(settingsMediaDownload.value),
      notification: { audioFile: settingsNotification.value.audioFile },
      discordKeywordMode: settingsKeywordMode.value,
      discordKeywordBlacklistText: enabled ? settingsBlacklistText.value.trim() : '',
      discordKeywordWhitelistText: enabled ? settingsWhitelistText.value.trim() : '',
      discordKeywords: enabled ? keywordRuleFields(settingsWhitelistText.value) : [],
      discordNegativeKeywords: enabled ? keywordRuleFields(settingsBlacklistText.value) : [],
      discordUseGlobalKeywords: Boolean(settingsUseGlobalKeywords.value),
      discordTriggerCoolDownSeconds: Number(settingsCooldownSeconds.value || 0) || 0,
    })
    replaceTask(updatedTask)
    closeTaskSettings()
  } finally {
    settingsSaving.value = false
  }
}

const applySnapshot = (snapshot) => {
  const nextSnapshot = mergeOptimisticDiscordMonitorTasksIntoSnapshot(snapshot)
  tasks.value = Array.isArray(nextSnapshot?.tasks) ? nextSnapshot.tasks : []
  taskGroups.value = Array.isArray(nextSnapshot?.groups) ? nextSnapshot.groups : []
  defaultGroupId.value = String(nextSnapshot?.defaultGroupId || '').trim()
  emit('tasks-change', nextSnapshot)
}

const saveLayout = async (groups = taskGroups.value, nextDefaultGroupId = defaultGroupId.value) => {
  const snapshot = await saveDiscordMonitorTaskGroupLayout({ groups, defaultGroupId: nextDefaultGroupId })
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

const normalizeGroupTitleKey = (title) => {
  const text = String(title || '').trim()
  const match = text.match(/^任务组\s*(\d+)$/)
  return match ? `任务组${Number(match[1])}` : text
}

const hasDuplicateGroupTitle = (title, excludeGroupId = '') => {
  const titleKey = normalizeGroupTitleKey(title)
  if (!titleKey) return false
  return taskGroups.value.some((group) => {
    const groupId = String(group?.id || '').trim()
    if (groupId === String(excludeGroupId || '').trim()) return false
    return normalizeGroupTitleKey(getGroupTitle(group)) === titleKey
  })
}

const groupDropMatch = (group, event) => {
  const rect = event.currentTarget?.getBoundingClientRect?.()
  return rect && event.clientY < rect.top + rect.height / 2 ? 'before' : 'after'
}

const clearGroupDragState = () => {
  draggingGroupId.value = ''
  groupDropTargetId.value = ''
  groupDropPlacement.value = ''
}

const handleGroupDragStart = (group, event) => {
  if (group?.readonly) return
  draggingGroupId.value = group.id
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('text/plain', group.id)
}

const handleGroupDragOver = (group, event) => {
  if (!draggingGroupId.value || group?.readonly || draggingGroupId.value === group.id) return
  groupDropTargetId.value = group.id
  groupDropPlacement.value = groupDropMatch(group, event)
}

const handleGroupDrop = async (targetGroup, event) => {
  const sourceGroupId = draggingGroupId.value || event.dataTransfer?.getData('text/plain') || ''
  const targetGroupId = String(targetGroup?.id || '').trim()
  const placement = groupDropPlacement.value
  clearGroupDragState()
  if (!sourceGroupId || !targetGroupId || sourceGroupId === targetGroupId || !placement || targetGroup?.readonly) return
  const sourceIndex = taskGroups.value.findIndex((group) => group.id === sourceGroupId)
  const targetIndex = taskGroups.value.findIndex((group) => group.id === targetGroupId)
  if (sourceIndex < 0 || targetIndex < 0) return
  const nextGroups = [...taskGroups.value]
  const [movingGroup] = nextGroups.splice(sourceIndex, 1)
  const targetIndexAfterRemoval = nextGroups.findIndex((group) => group.id === targetGroupId)
  const insertIndex = targetIndexAfterRemoval + (placement === 'after' ? 1 : 0)
  nextGroups.splice(insertIndex, 0, movingGroup)
  await saveLayout(nextGroups)
}

const addGroup = async () => {
  const snapshot = await createDiscordMonitorTaskGroup({})
  applySnapshot(snapshot)
}

const handleSetDefaultGroup = async (group) => {
  if (group?.readonly || group.id === defaultGroupId.value) return
  const snapshot = await updateDiscordMonitorTaskGroup(group.id, { default: true })
  applySnapshot(snapshot)
}

const toggleGroupCollapsed = async (group) => {
  if (group?.readonly) return
  const snapshot = await updateDiscordMonitorTaskGroup(group.id, {
    discordTaskGroupCollapsed: !group.collapsed,
  })
  applySnapshot(snapshot)
}

const startEditGroup = (group) => {
  if (group?.readonly) return
  editingGroupId.value = group.id
  editingGroupTitle.value = getGroupTitle(group)
}

const cancelEditGroup = () => {
  editingGroupId.value = ''
  editingGroupTitle.value = ''
}

const saveGroupTitle = async (group) => {
  if (group?.readonly) return
  const title = String(editingGroupTitle.value || '').trim()
  if (hasDuplicateGroupTitle(title, group.id)) {
    window.alert(tGlobal('ui.app.text.telegram_monitor_task_group_duplicate_name_alert'))
    return
  }
  const snapshot = await updateDiscordMonitorTaskGroup(group.id, {
    discordTaskGroupTitle: title,
  })
  applySnapshot(snapshot)
  cancelEditGroup()
}

const handleDeleteGroup = async (group) => {
  if (group?.readonly) return
  if (group.id === defaultGroupId.value) {
    window.alert(tGlobal('ui.app.text.telegram_monitor_task_group_default_delete_blocked'))
    return
  }
  if (!window.confirm(tGlobal('ui.app.text.telegram_monitor_task_group_delete_confirm'))) return
  const snapshot = await deleteDiscordMonitorTaskGroup(group.id)
  applySnapshot(snapshot)
}

const getEmptyTaskDropTargetId = (groupId) => `group:${String(groupId || '').trim()}`

const clearTaskDragState = () => {
  draggingTaskId.value = ''
  taskDropTargetGroupId.value = ''
  taskDropTargetId.value = ''
  taskDropPlacement.value = ''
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
  return Array.from(document.querySelectorAll('[data-discord-monitor-task-list="true"]'))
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
  const groupId = String(listElement?.dataset?.discordMonitorTaskGroupId || '').trim()
  if (!groupId) return null
  const taskElements = Array.from(listElement.querySelectorAll('[data-discord-monitor-task-id]'))
    .filter((element) => element instanceof HTMLElement)
  if (!taskElements.length) {
    return { groupId, targetTaskId: '', placement: 'inside' }
  }
  const target = resolveLooseVerticalDropTarget({
    containerEl: listElement,
    itemSelector: '[data-discord-monitor-task-id]',
    sourceId: draggingTaskId.value,
    clientY: event?.clientY,
    getItemId: (element) => element?.dataset?.discordMonitorTaskId,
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
  return true
}

const moveTaskToGroup = async ({ taskId, targetGroupId, targetTaskId = '', placement = 'after' }) => {
  const sourceGroupIndex = taskGroups.value.findIndex((group) => group.taskIds.includes(taskId))
  const targetGroupIndex = taskGroups.value.findIndex((group) => group.id === targetGroupId)
  if (targetGroupIndex < 0) return
  const nextGroups = taskGroups.value.map((group) => ({ ...group, taskIds: [...group.taskIds] }))
  if (sourceGroupIndex >= 0) {
    nextGroups[sourceGroupIndex].taskIds = nextGroups[sourceGroupIndex].taskIds.filter((id) => id !== taskId)
  } else if (!tasks.value.some((task) => getTaskId(task) === taskId)) {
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

const dropTaskOnTarget = async (target) => {
  const taskId = draggingTaskId.value
  clearTaskDragState()
  if (!taskId || !target?.groupId) return
  await moveTaskToGroup({
    taskId,
    targetGroupId: target.groupId,
    targetTaskId: target.targetTaskId,
    placement: target.placement,
  })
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

const handleTaskDragStart = (task, event) => {
  const taskId = getTaskId(task)
  if (!taskId || isOptimisticDiscordMonitorTask(task)) return
  if (!taskPointerDragController.start(event)) return
  draggingTaskId.value = taskId
  updateTaskDropTargetFromEvent(event)
}

const handleTaskDragOver = (group, task, event) => {
  if (!draggingTaskId.value || group?.readonly || draggingTaskId.value === getTaskId(task)) return
  const bounds = event.currentTarget.getBoundingClientRect()
  setTaskDropTarget({
    groupId: group?.id,
    targetTaskId: getTaskId(task),
    placement: event.clientY < bounds.top + bounds.height / 2 ? 'before' : 'after',
  })
}

const handleGroupTaskDragOver = (group) => {
  if (!draggingTaskId.value || group?.readonly || group?.tasks?.length) return
  setTaskDropTarget({ groupId: group.id, targetTaskId: '', placement: 'inside' })
}

const handleTaskDrop = async (group, task) => {
  const targetTaskId = getTaskId(task)
  const placement = taskDropPlacement.value
  if (!targetTaskId || draggingTaskId.value === targetTaskId || !placement || group?.readonly) return
  await dropTaskOnTarget({ groupId: group.id, targetTaskId, placement })
}

const handleGroupTaskDrop = async (group) => {
  if (!draggingTaskId.value || group?.readonly) return
  await dropTaskOnTarget({ groupId: group.id, targetTaskId: '', placement: 'inside' })
}

const refresh = async ({ requirePollingActive = false } = {}) => {
  if (taskPollingRequestActive) return
  taskPollingRequestActive = true
  loading.value = true
  try {
    const snapshot = await fetchDiscordMonitorTasks()
    if (requirePollingActive && !taskPollingActive) return
    applySnapshot(snapshot)
  } finally {
    taskPollingRequestActive = false
    loading.value = false
  }
}

const runDiscordMonitorTaskPollingTick = () => {
  return refresh({ requirePollingActive: true }).catch(() => {})
}

const stopDiscordMonitorTaskPolling = () => {
  if (taskPollingTimer) {
    clearInterval(taskPollingTimer)
    taskPollingTimer = null
  }
  taskPollingActive = false
}

const startDiscordMonitorTaskPolling = () => {
  if (taskPollingActive) return
  taskPollingActive = true
  const initialization = runDiscordMonitorTaskPollingTick()
  taskPollingTimer = setInterval(
    runDiscordMonitorTaskPollingTick,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.DISCORD_MONITOR_DATA),
  )
  return initialization
}

const restartDiscordMonitorTaskPolling = () => {
  if (!taskPollingActive) return
  stopDiscordMonitorTaskPolling()
  startDiscordMonitorTaskPolling()
}

const handleTaskPollingSettingsUpdated = (event) => {
  const changedKeys = Array.isArray(event?.detail?.changedKeys) ? event.detail.changedKeys : []
  if (changedKeys.length && !changedKeys.includes(FRONTEND_POLLING_KEYS.DISCORD_MONITOR_DATA))
    return
  restartDiscordMonitorTaskPolling()
}

const resetForm = () => {
  form.alias = ''
  form.targetCardId = ''
  form.senderCardId = ''
  form.keywordMode = 'off'
  form.blacklistText = ''
  form.whitelistText = ''
  form.useGlobalKeywords = true
  form.notification = readSocialMonitorNotification('discord')
  form.mediaDownload = false
  form.cooldownSeconds = ''
}

const buildDiscordMonitorTaskPayload = () => ({
  discordTaskAlias: String(form.alias || '').trim(),
  discordAccountId: props.selectedAccountId,
  discordTaskGroupId: getCurrentDiscordMonitorTaskGroupId(),
  discordTargetCardId: form.targetCardId,
  discordSenderCardId: form.senderCardId,
  discordEnableMedia: Boolean(form.mediaDownload),
  notification: { ...form.notification },
  discordKeywordMode: form.keywordMode,
  discordKeywordBlacklistText: form.keywordMode === 'on' ? form.blacklistText.trim() : '',
  discordKeywordWhitelistText: form.keywordMode === 'on' ? form.whitelistText.trim() : '',
  discordKeywords: form.keywordMode === 'on' ? keywordRuleFields(form.whitelistText) : [],
  discordNegativeKeywords: form.keywordMode === 'on' ? keywordRuleFields(form.blacklistText) : [],
  discordUseGlobalKeywords: Boolean(form.useGlobalKeywords),
  discordTriggerCoolDownSeconds: Number(form.cooldownSeconds || 0) || 0,
})

const submitDiscordMonitorTaskCreation = async (tempTaskId, payload) => {
  try {
    const createdTask = await createDiscordMonitorTask(payload)
    resolveOptimisticDiscordMonitorTask(tempTaskId, createdTask)
  } catch (error) {
    removeLocalDiscordMonitorTask(tempTaskId)
    window.alert(
      tGlobal('ui.task_list.dialog.operation_failed_param0_2', {
        p0: error?.response?.data?.detail || error?.message || '--',
      }),
    )
    console.error('[DiscordMonitorTaskConfigView] create task failed', error)
    refresh().catch(() => {})
  }
}

const handleCreateTask = async () => {
  if (form.keywordMode === 'on' && !keywordTextIsValid(form.blacklistText, form.whitelistText, false)) return
  if (!props.selectedAccountId) {
    window.alert(tGlobal('ui.app.text.discord_monitor_task_account_required'))
    return
  }
  if (!form.targetCardId) {
    window.alert(tGlobal('ui.app.text.discord_monitor_task_target_required'))
    return
  }
  if (!getCurrentDiscordMonitorTaskGroupId()) return
  saving.value = true
  try {
    const payload = buildDiscordMonitorTaskPayload()
    void requestSocialMonitorNotificationPermission(payload.notification)?.catch(() => {})
    const tempTaskId = `discord_monitor_task_pending_${Date.now()}_${++optimisticDiscordMonitorTaskSeq}`
    insertOptimisticDiscordMonitorTask(buildOptimisticDiscordMonitorTask(tempTaskId, payload))
    resetForm()
    void submitDiscordMonitorTaskCreation(tempTaskId, payload)
  } finally {
    saving.value = false
  }
}

const handleToggleTask = async (task) => {
  const taskId = String(task?.discord_monitor_task_id || '').trim()
  if (!taskId || isOptimisticDiscordMonitorTask(task)) return
  if (isDiscordMonitorTaskToggling(task)) return
  setDiscordMonitorTaskToggling(taskId, true)
  try {
    const updatedTask = await updateDiscordMonitorTask(taskId, { enabled: task.enabled === false })
    replaceTask(updatedTask)
  } finally {
    setDiscordMonitorTaskToggling(taskId, false)
  }
}

const submitDiscordMonitorTaskDeletion = async (taskId) => {
  try {
    await deleteDiscordMonitorTask(taskId)
  } catch (error) {
    window.alert(
      tGlobal('ui.task_list.dialog.operation_failed_param0_2', {
        p0: error?.response?.data?.detail || error?.message || '--',
      }),
    )
    console.error('[DiscordMonitorTaskConfigView] delete task failed', error)
    refresh().catch(() => {})
  }
}

const handleDeleteTask = async (task) => {
  const taskId = String(task?.discord_monitor_task_id || '').trim()
  if (!taskId || isOptimisticDiscordMonitorTask(task) || !window.confirm(tGlobal('ui.app.text.discord_monitor_task_delete_confirm'))) return
  removeLocalDiscordMonitorTask(taskId)
  void submitDiscordMonitorTaskDeletion(taskId)
}

const focusTaskFromHistory = (taskId) => {
  focusedTaskId.value = String(taskId || '').trim()
  window.setTimeout(() => {
    if (focusedTaskId.value === taskId) focusedTaskId.value = ''
  }, 2600)
}

watch(
  () => props.selectedAccountId,
  () => {
    if (!targetCards.value.some((card) => card.discord_card_id === form.targetCardId))
      form.targetCardId = ''
    if (!senderCards.value.some((card) => card.discord_card_id === form.senderCardId))
      form.senderCardId = ''
  },
)

onMounted(() => {
  window.addEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, handleTaskPollingSettingsUpdated)
  return startDiscordMonitorTaskPolling()
})

onActivated(startDiscordMonitorTaskPolling)

onDeactivated(stopDiscordMonitorTaskPolling)

onBeforeUnmount(() => {
  stopDiscordMonitorTaskPolling()
  clearTaskDragState()
  clearGroupDragState()
  closeTaskConfigTooltip()
  closeTaskSettings()
  window.removeEventListener(
    FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
    handleTaskPollingSettingsUpdated,
  )
})

defineExpose({ refresh, focusTaskFromHistory })
</script>

<template>
  <div
    v-order-entry-title
    class="discord-monitor-task-config"
    @pointerover="showTaskConfigTooltip"
    @pointermove="moveTaskConfigTooltip"
    @pointerleave="hideTaskConfigTooltip"
    @focusin="showTaskConfigTooltip"
    @focusout="hideTaskConfigTooltip"
  >
    <div class="discord-monitor-task-config__controls">
      <section class="discord-monitor-task-config__form">
        <div class="discord-monitor-task-config__grid">
          <label>{{ $t('ui.app.text.discord_monitor_task_alias_label') }}</label>
          <input
            v-model="form.alias"
            type="text"
            :placeholder="$t('ui.app.text.discord_monitor_task_alias_placeholder')"
          />

          <label>{{ $t('ui.app.text.discord_monitor_task_target_label') }}</label>
          <select v-option-title v-model="form.targetCardId">
            <option value="">
              {{ $t('ui.app.text.discord_monitor_task_target_placeholder') }}
            </option>
            <option
              v-for="card in targetCards"
              :key="card.discord_card_id"
              :value="card.discord_card_id"
            >
              {{ getCardLabel(card.discord_card_id) }}
            </option>
          </select>

          <label>{{ $t('ui.app.text.discord_monitor_task_sender_label') }}</label>
          <select v-option-title v-model="form.senderCardId">
            <option value="">{{ $t('ui.app.text.discord_monitor_task_sender_any') }}</option>
            <option
              v-for="card in senderCards"
              :key="card.discord_card_id"
              :value="card.discord_card_id"
            >
              {{ getCardLabel(card.discord_card_id) }}
            </option>
          </select>

          <label>{{ $t('ui.app.text.discord_monitor_task_keyword_mode_label') }}</label>
          <select v-option-title v-model="form.keywordMode">
            <option v-for="option in keywordModeOptions" :key="option.id" :value="option.id">
              {{ $t(option.labelKey) }}
            </option>
          </select>
        </div>

        <DiscordMonitorKeywordFields
          v-if="form.keywordMode === 'on'"
          class="discord-monitor-task-config__keywords"
          v-model:blacklist-text="form.blacklistText"
          v-model:whitelist-text="form.whitelistText"
          blacklist-label="ui.app.text.telegram_monitor_task_blacklist_field"
          whitelist-label="ui.app.text.telegram_monitor_task_whitelist_field"
          :global-blacklist="form.useGlobalKeywords ? draftGlobalBlacklist : []"
          :global-whitelist="form.useGlobalKeywords ? draftGlobalWhitelist : []"
        />

        <div class="social-monitor-task-settings-notifications">
          <SocialMonitorNotificationFields v-model="form.notification" kind="audio" storage-scope="discord" />
          <SocialMonitorNotificationFields v-model="form.notification" kind="notify" storage-scope="discord" />
        </div>
        <div class="discord-monitor-task-config__toggles">
          <label
            ><input v-model="form.useGlobalKeywords" type="checkbox" />
            {{ $t('ui.app.text.discord_monitor_task_use_global_keywords') }}</label
          >
          <label>
            <input v-model="form.mediaDownload" type="checkbox" />
            {{ $t('ui.app.text.discord_monitor_task_media_download') }}
          </label>
          <label>
            <span>{{ $t('ui.app.text.discord_monitor_task_cooldown_label') }}</span>
            <input
              v-model="form.cooldownSeconds"
              type="text"
              inputmode="numeric"
              :placeholder="$t('ui.app.text.discord_monitor_task_cooldown_placeholder')"
            />
          </label>
        </div>
        <button
          type="button"
          class="discord-monitor-task-config__create"
          :disabled="saving || (form.keywordMode === 'on' && !keywordTextIsValid(form.blacklistText, form.whitelistText, false))"
          @click="handleCreateTask"
        >
          {{ $t('ui.app.text.discord_monitor_task_create_button') }}
        </button>
      </section>
      <DiscordMonitorGlobalKeywordsPanel @saved-keywords="savedGlobalKeywords = $event" />
    </div>

    <section class="discord-monitor-task-config__tasks">
      <div class="discord-monitor-task-config__groups-toolbar">
        <h3>{{ $t('ui.app.text.discord_monitor_tasks_title') }}</h3>
        <button
          type="button"
          class="discord-monitor-task-config__add-group-pill"
          :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_add_group_tooltip')"
          @click="addGroup"
        >
          {{ $t('ui.app.text.telegram_monitor_task_add_group_button') }}
        </button>
      </div>
      <div class="discord-monitor-task-config__groups" :class="{ 'is-loading': loading }">
        <section
          v-for="group in displayGroups"
          :key="group.id"
          class="discord-monitor-task-config__group"
          :class="{
            'is-default': group.id === defaultGroupId,
            'has-drop-before': groupDropTargetId === group.id && groupDropPlacement === 'before',
            'has-drop-after': groupDropTargetId === group.id && groupDropPlacement === 'after',
          }"
          @dragover.prevent="handleGroupDragOver(group, $event)"
          @drop.prevent="handleGroupDrop(group, $event)"
        >
          <header class="discord-monitor-task-config__group-head">
            <div class="discord-monitor-task-config__group-leading">
              <button
                type="button"
                class="discord-monitor-task-config__group-leading-btn discord-monitor-task-config__handle"
                :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_group_drag_tooltip')"
                :disabled="group.readonly"
                draggable="true"
                @dragstart.stop="handleGroupDragStart(group, $event)"
                @dragend="clearGroupDragState"
              >
                <span></span><span></span><span></span><span></span>
              </button>
              <button
                type="button"
                class="discord-monitor-task-config__group-leading-btn discord-monitor-task-config__fold"
                :class="{ collapsed: group.collapsed }"
                :data-position-stats-tooltip="$t(group.collapsed ? 'ui.app.text.telegram_monitor_task_group_expand_tooltip' : 'ui.app.text.telegram_monitor_task_group_collapse_tooltip')"
                :disabled="group.readonly"
                @click="toggleGroupCollapsed(group)"
              >
                <svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5 5 6.5 8 3.5"></path></svg>
              </button>
            </div>
            <button
              type="button"
              class="discord-monitor-task-config__default"
              :class="{ active: group.id === defaultGroupId }"
              :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_default_group_tooltip')"
              :disabled="group.readonly"
              @click="handleSetDefaultGroup(group)"
            ></button>
            <input
              v-if="editingGroupId === group.id"
              v-model="editingGroupTitle"
              class="discord-monitor-task-config__group-input"
              @keydown.enter.prevent="saveGroupTitle(group)"
              @keydown.esc.prevent="cancelEditGroup"
              @blur="cancelEditGroup"
            />
            <button
              v-else
              type="button"
              class="discord-monitor-task-config__group-title"
              :disabled="group.readonly"
              @dblclick="startEditGroup(group)"
            >
              {{ getGroupTitle(group) }}
            </button>
            <button
              v-if="!group.readonly && editingGroupId !== group.id"
              type="button"
              class="discord-monitor-task-config__mini discord-monitor-task-config__edit-group-btn"
              :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_group_rename_button')"
              @click="startEditGroup(group)"
            >
              ✎
            </button>
            <button
              v-else-if="!group.readonly"
              type="button"
              class="discord-monitor-task-config__mini discord-monitor-task-config__confirm-group-btn"
              :data-position-stats-tooltip="$t('ui.app.text.position_stats_confirm_section_title_tooltip')"
              @mousedown.prevent
              @click="saveGroupTitle(group)"
            >
              <svg viewBox="0 0 18 18" aria-hidden="true"><path d="M3.2 9.3 7.2 13.2 14.8 4.9"></path></svg>
            </button>
            <button
              v-if="!group.readonly"
              type="button"
              class="discord-monitor-task-config__mini discord-monitor-task-config__delete-group-btn"
              :class="{ 'is-disabled': group.id === defaultGroupId }"
              :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_group_delete_button')"
              :disabled="group.id === defaultGroupId"
              @click="handleDeleteGroup(group)"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M6 7V18C6 19.1046 6.89543 20 8 20H16C17.1046 20 18 19.1046 18 18V7M6 7H5M6 7H8M18 7H19M18 7H16M10 11V16M14 11V16M8 7V5C8 3.89543 8.89543 3 10 3H14C15.1046 3 16 3.89543 16 5V7M8 7H16" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
          </header>

          <div
            v-if="!group.collapsed && (group.tasks.length || draggingTaskId)"
            class="discord-monitor-task-config__task-list"
            data-discord-monitor-task-list="true"
            :data-discord-monitor-task-group-id="group.id"
            :class="{
              'is-empty-drop-target': !group.tasks.length && draggingTaskId,
              'is-empty-drop-target-active': taskDropTargetId === getEmptyTaskDropTargetId(group.id),
            }"
            @dragover.stop.prevent="handleGroupTaskDragOver(group)"
            @drop.stop.prevent="handleGroupTaskDrop(group)"
          >
            <DiscordMonitorTaskCard
              v-for="task in group.tasks"
              :key="task._ui_key || task.discord_monitor_task_id"
              :task-id="task.discord_monitor_task_id"
              :focused="focusedTaskId === task.discord_monitor_task_id"
              :disabled="task.enabled === false"
              :dragging="draggingTaskId === task.discord_monitor_task_id"
              :collapsed="isDiscordTaskCardCollapsed(task)"
              :loading="isOptimisticDiscordMonitorTask(task)"
              :drop-before="taskDropTargetId === task.discord_monitor_task_id && taskDropPlacement === 'before'"
              :drop-after="taskDropTargetId === task.discord_monitor_task_id && taskDropPlacement === 'after'"
              @drag-over="handleTaskDragOver(group, task, $event)"
              @drop="handleTaskDrop(group, task)"
            >
              <DiscordMonitorTaskCardHeader
                :collapsed="isDiscordTaskCardCollapsed(task)"
                @toggle-collapsed="toggleDiscordTaskCardCollapsed(task)"
              >
                <div class="discord-monitor-task-card-header__left">
                  <button
                    type="button"
                    class="discord-monitor-task-card-header__drag-zone"
                    :aria-label="$t('ui.app.text.telegram_monitor_task_drag_label')"
                    :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_drag_label')"
                    :disabled="isOptimisticDiscordMonitorTask(task)"
                    @click.stop
                    @pointerdown.stop.prevent="handleTaskDragStart(task, $event)"
                  >
                    <span
                      class="discord-monitor-task-card-header__logo"
                      :style="discordTaskLogoMaskStyle"
                      aria-hidden="true"
                    ></span>
                    <span class="discord-monitor-task-card-header__drag" aria-hidden="true">
                      <span></span><span></span><span></span><span></span>
                    </span>
                  </button>
                  <button
                    type="button"
                    class="discord-monitor-task-card-header__icon-btn discord-monitor-task-card-header__gear"
                    :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_settings_button')"
                    :disabled="settingsSaving || isOptimisticDiscordMonitorTask(task)"
                    @click.stop="openTaskSettings(task)"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <circle cx="12" cy="12" r="3"></circle>
                      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
                    </svg>
                  </button>
                  <span class="discord-monitor-task-card-header__type-tag">WATCH</span>
                  <span
                    class="discord-monitor-task-card-header__status-tag"
                    :class="getTaskStatusClass(task)"
                  >
                    {{
                      $t(getTaskStatusLabelKey(task))
                    }}
                  </span>
                  <div class="discord-monitor-task-card-header__alias-wrap">
                    <button
                      type="button"
                      class="discord-monitor-task-card-header__icon-btn discord-monitor-task-card-header__alias-btn"
                      :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_alias_button')"
                      :disabled="isOptimisticDiscordMonitorTask(task)"
                      @click.stop="startEditTaskAlias(task)"
                    >
                      <svg viewBox="0.09 0.09 23 23" aria-hidden="true">
                        <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"></path>
                        <line x1="7" y1="7" x2="7.01" y2="7"></line>
                      </svg>
                    </button>
                    <div
                      v-if="editingTaskId === task.discord_monitor_task_id"
                      class="discord-monitor-task-card-header__alias-popup"
                      @click.stop
                      @keydown.esc.stop="cancelEditTaskAlias"
                    >
                      <input
                        :ref="(element) => setTaskAliasInputRef(task.discord_monitor_task_id, element)"
                        v-model="editingTaskAlias"
                        class="discord-monitor-task-card-header__alias-input"
                        type="text"
                        :placeholder="$t('ui.app.text.telegram_monitor_task_alias_placeholder')"
                        maxlength="32"
                        @keydown.enter.stop.prevent="saveTaskAlias(task)"
                      />
                      <button
                        type="button"
                        class="discord-monitor-task-card-header__alias-confirm"
                        @click.stop="saveTaskAlias(task)"
                      >
                        OK
                      </button>
                    </div>
                  </div>
                  <button
                    type="button"
                    class="discord-monitor-task-card-header__icon-btn discord-monitor-task-card-header__copy-btn"
                    :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_copy_button')"
                    :disabled="isOptimisticDiscordMonitorTask(task)"
                    @click.stop="copyTaskToForm(task)"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
                      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
                    </svg>
                  </button>
                  <SocialMonitorTaskHeaderActions
                    platform="discord" :task="task" :save="updateDiscordMonitorTask"
                    :disabled="isOptimisticDiscordMonitorTask(task)" @updated="replaceTask"
                  />
                </div>
                <div class="discord-monitor-task-card-header__right">
                  <button
                    type="button"
                    class="discord-monitor-task-card-header__identity"
                    :class="[
                      hasTaskAlias(task) ? 'is-alias' : 'is-id',
                      { 'fake-identity-text': isOptimisticDiscordMonitorTask(task) },
                    ]"
                    :data-position-stats-tooltip="getTaskIdentityTooltip(task)"
                    :disabled="isOptimisticDiscordMonitorTask(task)"
                    @click.stop="copyDiscordMonitorTaskId(task)"
                  >
                    {{ isOptimisticDiscordMonitorTask(task) ? $t('ui.task_card.text.fake') : getTaskIdentityText(task) }}
                  </button>
                  <button
                    type="button"
                    class="discord-monitor-task-card-header__action"
                    :class="[
                      task.enabled !== false ? 'is-pause' : 'is-start',
                      { 'is-pending': isDiscordMonitorTaskToggling(task) },
                    ]"
                    :data-position-stats-tooltip="$t(task.enabled !== false ? 'ui.app.text.discord_monitor_task_disable_button' : 'ui.app.text.discord_monitor_task_enable_button')"
                    :disabled="isOptimisticDiscordMonitorTask(task) || isDiscordMonitorTaskToggling(task)"
                    @click.stop="handleToggleTask(task)"
                  >
                    {{ task.enabled !== false ? $t('ui.app.text.discord_monitor_task_disable_button') : $t('ui.app.text.discord_monitor_task_enable_button') }}
                  </button>
                  <button
                    type="button"
                    class="discord-monitor-task-card-header__action is-delete"
                    :data-position-stats-tooltip="$t('ui.app.text.discord_monitor_task_delete_button')"
                    :disabled="isOptimisticDiscordMonitorTask(task)"
                    @click.stop="handleDeleteTask(task)"
                  >
                    {{ $t('ui.app.text.discord_monitor_task_delete_button') }}
                  </button>
                </div>
              </DiscordMonitorTaskCardHeader>
              <div v-if="!isDiscordTaskCardCollapsed(task)" class="discord-monitor-task-card__body">
                <div
                  v-for="(row, rowIndex) in getTaskMetaRows(task)"
                  :key="`${task.discord_monitor_task_id}-meta-row-${rowIndex}`"
                  class="discord-monitor-task-card__meta-row"
                  :class="{ 'has-keyword-fields': row[0]?.kind }"
                >
                  <template v-for="field in row" :key="field.id">
                    <MonitorTaskKeywordField
                      v-if="field.kind"
                      :kind="field.kind"
                      :fields="field.fields"
                      :global-fields="field.globalFields"
                    />
                    <div v-else class="discord-monitor-task-card__meta-item">
                      <span class="discord-monitor-task-card__label">{{ $t(field.labelKey) }}:</span>
                      <strong>{{ field.value || '--' }}</strong>
                    </div>
                  </template>
                </div>
              </div>
              <DiscordMonitorTaskSettingsModal
                v-if="settingsTaskId === task.discord_monitor_task_id"
                :title="$t('ui.app.text.discord_monitor_task_settings_title')"
                compact-body
                :save-disabled="settingsSaving || (settingsKeywordMode === 'on' && !keywordTextIsValid(settingsBlacklistText, settingsWhitelistText, false))"
                @close="closeTaskSettings"
                @save="saveTaskSettings"
              >
                <div class="discord-monitor-task-card__settings-grid">
                  <label class="discord-monitor-task-card__settings-label">
                    {{ $t('ui.app.text.discord_monitor_task_keyword_mode_label') }}
                  </label>
                  <select v-option-title v-model="settingsKeywordMode" :disabled="settingsSaving">
                    <option v-for="option in keywordModeOptions" :key="option.id" :value="option.id">
                      {{ $t(option.labelKey) }}
                    </option>
                  </select>
                  <label class="discord-monitor-task-card__settings-label">
                    {{ $t('ui.app.text.discord_monitor_task_cooldown_label') }}
                  </label>
                  <input
                    v-model="settingsCooldownSeconds"
                    type="text"
                    inputmode="numeric"
                    :disabled="settingsSaving"
                    :placeholder="$t('ui.app.text.discord_monitor_task_cooldown_placeholder')"
                  />
                  <label class="discord-monitor-task-card__settings-check">
                    <input
                      v-model="settingsUseGlobalKeywords"
                      type="checkbox"
                      :disabled="settingsSaving"
                    />
                    <span>{{ $t('ui.app.text.discord_monitor_task_use_global_keywords') }}</span>
                  </label>
                </div>
                <DiscordMonitorKeywordFields
                  v-if="settingsKeywordMode === 'on'"
                  v-model:blacklist-text="settingsBlacklistText"
                  v-model:whitelist-text="settingsWhitelistText"
                  blacklist-label="ui.app.text.telegram_monitor_task_settings_blacklist_field"
                  whitelist-label="ui.app.text.telegram_monitor_task_settings_whitelist_field"
                  :global-blacklist="settingsUseGlobalKeywords ? draftGlobalBlacklist : []"
                  :global-whitelist="settingsUseGlobalKeywords ? draftGlobalWhitelist : []"
                  :disabled="settingsSaving"
                  compact-title
                />
                <div class="social-monitor-task-settings-notifications">
                  <SocialMonitorNotificationFields v-model="settingsNotification" kind="sound" />
                </div>
                <template #footer-leading>
                  <div class="discord-monitor-task-card__settings-toggle-group">
                    <button
                      type="button"
                      class="discord-monitor-task-card__settings-inline-toggle-btn"
                      :class="{ 'is-active': settingsMediaDownload }"
                      :aria-pressed="settingsMediaDownload"
                      :aria-label="$t('ui.app.text.discord_monitor_task_media_download')"
                      :data-position-stats-tooltip="$t('ui.app.text.discord_monitor_task_media_download')"
                      :disabled="settingsSaving"
                      @click="settingsMediaDownload = !settingsMediaDownload"
                    >
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M12 3v11"></path>
                        <path d="m7 10 5 5 5-5"></path>
                        <path d="M5 20h14"></path>
                      </svg>
                    </button>
                  </div>
                </template>
              </DiscordMonitorTaskSettingsModal>
            </DiscordMonitorTaskCard>
          </div>
        </section>
      </div>
    </section>
    <Teleport to="body">
      <div
        v-if="taskConfigTooltip.visible"
        class="discord-monitor-task-config__floating-tooltip"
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

<style scoped src="./DiscordMonitorTaskConfigView.css"></style>
