<script setup>
import { computed, nextTick, onBeforeUnmount, onDeactivated, reactive, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import TelegramMonitorTaskCardHeader from '@/components/telegramMonitor/TelegramMonitorTaskCardHeader.vue'
import TelegramMonitorTaskSettingsModal from '@/components/telegramMonitor/TelegramMonitorTaskSettingsModal.vue'
import { updateTelegramMonitorTask } from '@/components/telegramMonitor/telegramMonitorTaskService'
import {
  buildTelegramMonitorKeywordInputSegments,
  displayTelegramMonitorKeywordExpression,
  flattenTelegramMonitorKeywordRows,
  parseTelegramMonitorKeywordText,
} from '@/components/telegramMonitor/telegramMonitorKeywordText'

const TELEGRAM_MONITOR_KEYWORD_TEXTAREA_VISIBLE_ROWS = 5
const TELEGRAM_MONITOR_TASK_CARD_COLLAPSE_STORAGE_KEY = 'trade_telegram_monitor_task_card_collapsed'

const props = defineProps({
  task: { type: Object, required: true },
  accountName: { type: String, default: '' },
  targetName: { type: String, default: '' },
  targetAvatarUrl: { type: String, default: '' },
  senderKind: { type: String, default: 'user' },
  senderName: { type: String, default: '' },
  senderAvatarUrl: { type: String, default: '' },
  topicNames: { type: Array, default: () => [] },
  keywordFields: { type: Array, default: () => [] },
  globalKeywords: { type: Object, default: () => ({}) },
  dragging: { type: Boolean, default: false },
  dropPlacement: { type: String, default: '' },
  jumpHighlighted: { type: Boolean, default: false },
})

const emit = defineEmits([
  'delete-task',
  'drag-over',
  'drag-start',
  'drop',
  'copy-task',
  'save-alias',
  'task-updated',
  'toggle-enabled',
])

const taskId = computed(() => String(props.task?.telegram_monitor_task_id || '').trim())
const isEnabled = computed(() => props.task?.enabled !== false)
const isRuntimeReady = computed(() => Boolean(props.task?.telegram_task_runtime_ready))
const isOptimisticTask = computed(() => Boolean(props.task?.is_optimistic || props.task?._is_frontend_optimistic_task))
const taskAlias = computed(() => String(props.task?.telegram_task_alias || '').trim())
const isCollapsed = ref(false)
const showSettingsModal = ref(false)
const settingsKeywordEnabled = ref(false)
const settingsKeywordTexts = reactive({
  blacklist: '',
  whitelist: '',
})
const settingsUseGlobalKeywords = ref(true)
const settingsMessageRecord = ref(false)
const settingsMediaDownload = ref(false)
const settingsSaving = ref(false)
const settingsBlacklistKeywordTextareaRef = ref(null)
const settingsWhitelistKeywordTextareaRef = ref(null)
const settingsBlacklistKeywordHighlightRef = ref(null)
const settingsWhitelistKeywordHighlightRef = ref(null)

const targetKind = computed(() => String(props.task?.telegram_target_kind || 'private_chat').trim() || 'private_chat')
const keywordMode = computed(() => String(props.task?.telegram_keyword_mode || 'off').trim())

const settingsKeywordFilterOptions = computed(() => [
  { id: 'off', label: tGlobal('ui.app.text.telegram_monitor_task_keyword_filter_off') },
  { id: 'on', label: tGlobal('ui.app.text.telegram_monitor_task_keyword_filter_on') },
])

const globalKeywordInfluenceStateTextKey = computed(() =>
  settingsUseGlobalKeywords.value
    ? 'ui.app.text.telegram_monitor_task_global_keyword_influence_on_text'
    : 'ui.app.text.telegram_monitor_task_global_keyword_influence_off_text',
)

const getSettingsToggleStateText = (enabled) =>
  tGlobal(enabled
    ? 'ui.app.text.telegram_monitor_task_toggle_on'
    : 'ui.app.text.telegram_monitor_task_toggle_off')

const settingsMessageRecordTooltip = computed(() =>
  tGlobal('ui.app.text.telegram_monitor_task_toggle_tooltip', {
    label: tGlobal('ui.app.text.telegram_monitor_task_message_record'),
    state: getSettingsToggleStateText(settingsMessageRecord.value),
  }),
)
const settingsMediaDownloadTooltip = computed(() =>
  tGlobal('ui.app.text.telegram_monitor_task_toggle_tooltip', {
    label: tGlobal('ui.app.text.telegram_monitor_task_media_download'),
    state: getSettingsToggleStateText(settingsMediaDownload.value),
  }),
)

const taskUsesGlobalKeywords = computed(() => Boolean(props.task?.telegram_use_global_keywords))
const showKeywordGlobalInfluenceIcon = computed(() => keywordMode.value === 'on')
const keywordGlobalInfluenceActive = computed(() => showKeywordGlobalInfluenceIcon.value && taskUsesGlobalKeywords.value)
const keywordGlobalInfluenceStateTextKey = computed(() =>
  keywordGlobalInfluenceActive.value
    ? 'ui.app.text.telegram_monitor_task_global_keyword_influence_on_text'
    : 'ui.app.text.telegram_monitor_task_global_keyword_influence_off_text',
)
const globalKeywordTexts = computed(() => ({
  blacklist: String(props.globalKeywords?.blacklistText || props.globalKeywords?.blacklist_text || ''),
  whitelist: String(props.globalKeywords?.whitelistText || props.globalKeywords?.whitelist_text || ''),
}))
const globalKeywordFields = computed(() => ({
  blacklist: (Array.isArray(props.globalKeywords?.blacklistKeywords) ? props.globalKeywords.blacklistKeywords : [])
    .map((field) => displayTelegramMonitorKeywordExpression(field))
    .filter(Boolean),
  whitelist: (Array.isArray(props.globalKeywords?.whitelistKeywords) ? props.globalKeywords.whitelistKeywords : [])
    .map((field) => displayTelegramMonitorKeywordExpression(field))
    .filter(Boolean),
}))
const showSettingsGlobalKeywordText = computed(() => ({
  blacklist: settingsKeywordEnabled.value
    && settingsUseGlobalKeywords.value
    && Boolean(globalKeywordTexts.value.blacklist.trim()),
  whitelist: settingsKeywordEnabled.value
    && settingsUseGlobalKeywords.value
    && Boolean(globalKeywordTexts.value.whitelist.trim()),
}))
const keywordFieldsByType = computed(() => {
  const source = props.keywordFields && typeof props.keywordFields === 'object' && !Array.isArray(props.keywordFields)
    ? props.keywordFields
    : {}
  return {
    blacklist: (Array.isArray(source.blacklist) ? source.blacklist : [])
      .map((field) => displayTelegramMonitorKeywordExpression(field))
      .filter(Boolean),
    whitelist: (Array.isArray(source.whitelist) ? source.whitelist : [])
      .map((field) => displayTelegramMonitorKeywordExpression(field))
      .filter(Boolean),
  }
})
const keywordGlobalInfluenceKeywordText = computed(() =>
  tGlobal('ui.app.text.telegram_monitor_task_global_keyword_tooltip_keywords_pair', {
    blacklistLabel: tGlobal('ui.app.text.telegram_monitor_global_keyword_blacklist_field'),
    blacklistKeywords: globalKeywordFields.value.blacklist.join(',')
      || tGlobal('ui.app.text.telegram_monitor_task_global_keyword_empty'),
    whitelistLabel: tGlobal('ui.app.text.telegram_monitor_global_keyword_whitelist_field'),
    whitelistKeywords: globalKeywordFields.value.whitelist.join(',')
      || tGlobal('ui.app.text.telegram_monitor_task_global_keyword_empty'),
  }),
)
const triggerCount = computed(() => {
  const count = Number(props.task?.telegram_trigger_count ?? props.task?.telegramTriggerCount ?? 0)
  return Number.isFinite(count) ? Math.max(0, Math.floor(count)) : 0
})
const triggerCountText = computed(() =>
  tGlobal('ui.app.text.telegram_monitor_task_card_trigger_count_param0', { p0: triggerCount.value }),
)

const senderKindLabelKey = computed(() => {
  if (props.senderKind === 'user') return 'ui.app.text.telegram_monitor_task_card_subject_user'
  if (props.senderKind === 'channel') return 'ui.app.text.telegram_monitor_task_card_subject_channel'
  if (props.senderKind === 'group') return 'ui.app.text.telegram_monitor_task_card_subject_group'
  return ''
})

const targetKindLabelKey = computed(() => `ui.app.text.telegram_monitor_task_path_${targetKind.value}`)

const keywordLabelKey = computed(() => {
  if (keywordMode.value === 'on') return 'ui.app.text.telegram_monitor_task_keyword_filter_label'
  return 'ui.app.text.telegram_monitor_task_card_plain_keywords'
})

const keywordEmptyKey = computed(() => {
  return 'ui.app.text.telegram_monitor_task_keyword_off'
})

const keywordDisplayText = computed(() => {
  if (keywordMode.value !== 'on') return ''
  return tGlobal('ui.app.text.telegram_monitor_task_card_keyword_pair', {
    blacklistLabel: tGlobal('ui.app.text.telegram_monitor_task_blacklist_field'),
    blacklistKeywords: keywordFieldsByType.value.blacklist.join(',')
      || tGlobal('ui.app.text.telegram_monitor_task_keyword_blacklist_empty'),
    whitelistLabel: tGlobal('ui.app.text.telegram_monitor_task_whitelist_field'),
    whitelistKeywords: keywordFieldsByType.value.whitelist.join(',')
      || tGlobal('ui.app.text.telegram_monitor_task_keyword_whitelist_empty'),
  })
})

const topicDisplayText = computed(() =>
  props.topicNames.map((topic) => String(topic || '').trim()).filter(Boolean).join(';'),
)

const senderDisplayName = computed(() =>
  props.senderKind === 'anonymous'
    ? ''
    : String(props.senderName || '').trim(),
)

const avatarInitial = (value) => String(value || '').trim().slice(0, 1).toUpperCase() || '?'

const readTaskCardCollapseMap = () => {
  if (typeof localStorage === 'undefined') return {}
  try {
    const parsed = JSON.parse(localStorage.getItem(TELEGRAM_MONITOR_TASK_CARD_COLLAPSE_STORAGE_KEY) || '{}')
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {}
  } catch {
    return {}
  }
}

const writeTaskCardCollapsed = (nextTaskId, collapsed) => {
  const normalizedTaskId = String(nextTaskId || '').trim()
  if (!normalizedTaskId || typeof localStorage === 'undefined') return
  try {
    const nextMap = readTaskCardCollapseMap()
    if (collapsed) nextMap[normalizedTaskId] = true
    else delete nextMap[normalizedTaskId]
    localStorage.setItem(TELEGRAM_MONITOR_TASK_CARD_COLLAPSE_STORAGE_KEY, JSON.stringify(nextMap))
  } catch {
    // ignore localStorage persistence failures
  }
}

const toggleCollapsed = () => {
  isCollapsed.value = !isCollapsed.value
  writeTaskCardCollapsed(taskId.value, isCollapsed.value)
}

const copyTaskId = async () => {
  if (!taskId.value) return
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(taskId.value)
    return
  }
  const textarea = document.createElement('textarea')
  textarea.value = taskId.value
  textarea.setAttribute('readonly', '')
  textarea.style.position = 'fixed'
  textarea.style.left = '-9999px'
  textarea.style.top = '-9999px'
  document.body.appendChild(textarea)
  textarea.select()
  document.execCommand('copy')
  textarea.remove()
}

const saveTaskAlias = (alias) => {
  emit('save-alias', props.task, alias)
}

const handleHeaderDragStart = (nextTaskId, event) => {
  emit('drag-start', nextTaskId || taskId.value, event)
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

const syncSettingsKeywordTextareaHeight = async () => {
  await nextTick()
  ;[settingsBlacklistKeywordTextareaRef.value, settingsWhitelistKeywordTextareaRef.value].forEach((textarea) => {
    if (!textarea) return
    const scrollBox = textarea.closest('.telegram-monitor-task-card__settings-keyword-scroll')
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
    if (scrollBox) {
      scrollBox.scrollTop = wasAtBottom ? scrollBox.scrollHeight : previousScrollTop
    }
    restoreFocusedTextareaSelection(textarea, selection)
  })
}

const setSettingsKeywordMode = (mode) => {
  settingsKeywordEnabled.value = mode === 'on'
  syncSettingsKeywordTextareaHeight()
}

const confirmMediaDownloadEnable = () => {
  if (typeof window === 'undefined') return true
  return window.confirm(tGlobal('ui.app.text.telegram_monitor_task_media_download_enable_confirm'))
}

const toggleSettingsMediaDownload = () => {
  const nextValue = !settingsMediaDownload.value
  if (nextValue && !settingsMediaDownload.value && !confirmMediaDownloadEnable()) return
  settingsMediaDownload.value = nextValue
}

const openSettings = async () => {
  if (isOptimisticTask.value || settingsSaving.value) return
  setSettingsKeywordMode(String(props.task?.telegram_keyword_mode || 'off').trim() === 'on' ? 'on' : 'off')
  settingsKeywordTexts.blacklist = String(props.task?.telegram_keyword_blacklist_text || '')
  settingsKeywordTexts.whitelist = String(props.task?.telegram_keyword_whitelist_text || '')
  settingsUseGlobalKeywords.value = Boolean(props.task?.telegram_use_global_keywords)
  settingsMessageRecord.value = Boolean(props.task?.telegram_enable_message_record)
  settingsMediaDownload.value = Boolean(props.task?.telegram_enable_media)
  showSettingsModal.value = true
  await syncSettingsKeywordTextareaHeight()
}

const closeSettings = () => {
  showSettingsModal.value = false
}

const saveSettings = async () => {
  if (!taskId.value || settingsSaving.value) return
  settingsSaving.value = true
  closeSettings()
  try {
    const blacklistFields = flattenTelegramMonitorKeywordRows(
      parseTelegramMonitorKeywordText(settingsKeywordTexts.blacklist),
    )
    const whitelistFields = flattenTelegramMonitorKeywordRows(
      parseTelegramMonitorKeywordText(settingsKeywordTexts.whitelist),
    )
    const mode = settingsKeywordEnabled.value ? 'on' : 'off'
    const updatedTask = await updateTelegramMonitorTask(taskId.value, {
      telegramKeywordMode: mode,
      telegramKeywordText: '',
      telegramKeywordBlacklistText: settingsKeywordTexts.blacklist,
      telegramKeywordWhitelistText: settingsKeywordTexts.whitelist,
      telegramKeywords: whitelistFields,
      telegramNegativeKeywords: blacklistFields,
      telegramUseGlobalKeywords: settingsUseGlobalKeywords.value,
      telegramEnableMessageRecord: settingsMessageRecord.value,
      telegramEnableMedia: settingsMediaDownload.value,
    })
    emit('task-updated', updatedTask)
  } catch (error) {
    console.error('[TelegramMonitorTaskCard] save settings failed', error)
  } finally {
    settingsSaving.value = false
  }
}

watch(
  () => [
    settingsKeywordEnabled.value,
    settingsKeywordTexts.blacklist,
    settingsKeywordTexts.whitelist,
    globalKeywordTexts.value.blacklist,
    globalKeywordTexts.value.whitelist,
    settingsUseGlobalKeywords.value,
  ],
  () => {
  syncSettingsKeywordTextareaHeight()
  },
)

onDeactivated(closeSettings)

onBeforeUnmount(closeSettings)

watch(
  taskId,
  (value) => {
    isCollapsed.value = Boolean(readTaskCardCollapseMap()[value])
  },
  { immediate: true },
)
</script>

<template>
  <article
    class="telegram-monitor-task-card"
    :class="{
      'is-disabled': !isEnabled,
      'is-collapsed': isCollapsed,
      'is-dragging': dragging,
      'is-jump-highlighted': jumpHighlighted,
      'has-drop-before': dropPlacement === 'before',
      'has-drop-after': dropPlacement === 'after',
    }"
    @dragover.prevent.stop="emit('drag-over', taskId, $event)"
    @drop.prevent.stop="emit('drop', taskId, $event)"
  >
    <TelegramMonitorTaskCardHeader
      :task-id="taskId"
      :alias="taskAlias"
      :enabled="isEnabled"
      :runtime-ready="isRuntimeReady"
      :collapsed="isCollapsed"
      :loading="isOptimisticTask"
      :settings-pending="settingsSaving"
      @copy-id="copyTaskId"
      @copy-task="emit('copy-task', task)"
      @delete-task="emit('delete-task', task)"
      @drag-start="handleHeaderDragStart"
      @open-settings="openSettings"
      @save-alias="saveTaskAlias"
      @toggle-collapsed="toggleCollapsed"
      @toggle-enabled="emit('toggle-enabled', task)"
    />

    <div v-if="!isCollapsed" class="telegram-monitor-task-card__body">
      <div class="telegram-monitor-task-card__target-line">
        <span class="telegram-monitor-task-card__label">
          {{ $t('ui.app.text.telegram_monitor_task_card_monitor_target') }}:
        </span>
        <span class="telegram-monitor-task-card__entity telegram-monitor-task-card__entity--subject">
          <span v-if="senderKindLabelKey">{{ $t(senderKindLabelKey) }}</span>
          <span
            v-if="senderKind === 'anonymous'"
            class="telegram-monitor-task-card__avatar telegram-monitor-task-card__avatar--anonymous"
            aria-hidden="true"
          >
            <svg viewBox="0 0 24 24" fill="none">
              <path fill-rule="evenodd" clip-rule="evenodd" d="M4.6138 8.54479L4.1875 10.25H2C1.58579 10.25 1.25 10.5858 1.25 11C1.25 11.4142 1.58579 11.75 2 11.75H22C22.4142 11.75 22.75 11.4142 22.75 11C22.75 10.5858 22.4142 10.25 22 10.25H19.8125L19.3862 8.54479C18.8405 6.36211 18.5677 5.27077 17.7539 4.63538C16.9401 4 15.8152 4 13.5653 4H10.4347C8.1848 4 7.05988 4 6.24609 4.63538C5.43231 5.27077 5.15947 6.36211 4.6138 8.54479ZM6.5 21C8.12316 21 9.48826 19.8951 9.88417 18.3963L10.9938 17.8415C11.6272 17.5248 12.3728 17.5248 13.0062 17.8415L14.1158 18.3963C14.5117 19.8951 15.8768 21 17.5 21C19.433 21 21 19.433 21 17.5C21 15.567 19.433 14 17.5 14C15.8399 14 14.4498 15.1558 14.0903 16.7065L13.6771 16.4999C12.6213 15.972 11.3787 15.972 10.3229 16.4999L9.90967 16.7065C9.55023 15.1558 8.16009 14 6.5 14C4.567 14 3 15.567 3 17.5C3 19.433 4.567 21 6.5 21Z" fill="currentColor"></path>
            </svg>
          </span>
          <span
            v-else
            class="telegram-monitor-task-card__avatar"
            aria-hidden="true"
          >
            <img v-if="senderAvatarUrl" :src="senderAvatarUrl" alt="" />
            <span v-else>{{ avatarInitial(senderDisplayName) }}</span>
          </span>
          <span>{{ senderKind === 'anonymous' ? $t('ui.app.text.telegram_monitor_task_card_subject_anonymous') : senderDisplayName }}</span>
        </span>
        <span>{{ $t('ui.app.text.telegram_monitor_task_card_target_in') }}</span>
        <span class="telegram-monitor-task-card__entity telegram-monitor-task-card__entity--place">
          <span>{{ $t(targetKindLabelKey) }}</span>
          <span class="telegram-monitor-task-card__avatar" aria-hidden="true">
            <img v-if="targetAvatarUrl" :src="targetAvatarUrl" alt="" />
            <span v-else>{{ avatarInitial(targetName) }}</span>
          </span>
          <span>{{ targetName }}</span>
        </span>
        <template v-if="targetKind === 'group'">
          <span>{{ $t('ui.app.text.telegram_monitor_task_card_target_inside') }}</span>
          <span class="telegram-monitor-task-card__entity telegram-monitor-task-card__entity--topic">
            <span>{{ $t('ui.app.text.telegram_monitor_task_card_topic') }}</span>
            <span>[{{ topicDisplayText }}]</span>
          </span>
        </template>
        <span>{{ $t('ui.app.text.telegram_monitor_task_card_target_under') }}</span>
      </div>
      <div class="telegram-monitor-task-card__meta-row">
        <div class="telegram-monitor-task-card__meta-item">
          <span class="telegram-monitor-task-card__label">{{ $t('ui.app.text.telegram_monitor_task_card_account') }}:</span>
          <strong>{{ accountName }}</strong>
          <span class="task-subtext telegram-monitor-task-card__trigger-count">{{ triggerCountText }}</span>
        </div>
        <div class="telegram-monitor-task-card__meta-item telegram-monitor-task-card__meta-item--keywords">
          <span class="telegram-monitor-task-card__label">{{ $t(keywordLabelKey) }}:</span>
          <FloatingTooltip
            v-if="showKeywordGlobalInfluenceIcon"
            placement="top"
            align="start"
            width="300px"
            tooltip-class="dense-floating-tooltip"
            trigger-tag="span"
            trigger-class="telegram-monitor-task-card__inline-global-influence-tooltip-trigger"
          >
            <span
              class="telegram-monitor-task-card__inline-global-influence-icon"
              :class="{ 'is-muted': !keywordGlobalInfluenceActive }"
              aria-hidden="true"
            >
              <svg viewBox="0 0 24 24">
                <path d="M0 0h24v24H0z" fill="none" />
                <path d="M12 22C6.477 22 2 17.523 2 12S6.477 2 12 2s10 4.477 10 10-4.477 10-10 10zm-2.29-2.333A17.9 17.9 0 0 1 8.027 13H4.062a8.008 8.008 0 0 0 5.648 6.667zM10.03 13c.151 2.439.848 4.73 1.97 6.752A15.905 15.905 0 0 0 13.97 13h-3.94zm9.908 0h-3.965a17.9 17.9 0 0 1-1.683 6.667A8.008 8.008 0 0 0 19.938 13zM4.062 11h3.965A17.9 17.9 0 0 1 9.71 4.333 8.008 8.008 0 0 0 4.062 11zm5.969 0h3.938A15.905 15.905 0 0 0 12 4.248 15.905 15.905 0 0 0 10.03 11zm4.259-6.667A17.9 17.9 0 0 1 15.973 11h3.965a8.008 8.008 0 0 0-5.648-6.667z" />
                <line
                  v-if="!keywordGlobalInfluenceActive"
                  x1="4.2"
                  y1="4.2"
                  x2="19.8"
                  y2="19.8"
                />
              </svg>
            </span>
            <template #content>
              <div class="tt-desc telegram-monitor-task-card__global-influence-tooltip">
                <p>
                  {{ $t('ui.app.text.telegram_monitor_task_global_keyword_influence_prefix') }}
                  <span
                    class="telegram-monitor-task-card__global-influence-state"
                    :class="{ 'is-muted': !keywordGlobalInfluenceActive }"
                  >
                    {{ $t(keywordGlobalInfluenceStateTextKey) }}
                  </span>
                </p>
                <p v-if="keywordGlobalInfluenceActive">
                  {{ keywordGlobalInfluenceKeywordText }}
                </p>
              </div>
            </template>
          </FloatingTooltip>
          <strong>{{ keywordDisplayText || $t(keywordEmptyKey) }}</strong>
        </div>
      </div>
    </div>
    <TelegramMonitorTaskSettingsModal
      v-if="showSettingsModal"
      :title="$t('ui.app.text.telegram_monitor_task_settings_title')"
      :compact-body="!settingsKeywordEnabled"
      @close="closeSettings"
      @save="saveSettings"
    >
      <div class="telegram-monitor-task-card__settings-top-row">
        <span class="telegram-monitor-task-card__settings-filter-label">
          {{ $t('ui.app.text.telegram_monitor_task_keyword_filter_label') }}
        </span>
        <div class="radio-options-group telegram-monitor-task-card__settings-mode-group">
          <label
            v-for="option in settingsKeywordFilterOptions"
            :key="option.id"
          >
            <input
              type="radio"
              :name="`telegram-monitor-task-settings-keyword-${taskId}`"
              :value="option.id"
              :checked="(settingsKeywordEnabled ? 'on' : 'off') === option.id"
              :disabled="settingsSaving"
              @change="setSettingsKeywordMode(option.id)"
            />
            {{ option.label }}
          </label>
        </div>
        <div class="telegram-monitor-task-card__settings-toggle-group">
          <FloatingTooltip
            placement="top"
            align="center"
            tooltip-class="dense-floating-tooltip"
            trigger-tag="span"
            trigger-class="telegram-monitor-task-card__settings-toggle-tooltip-trigger"
          >
            <button
              type="button"
              class="telegram-monitor-task-card__settings-inline-toggle-btn"
              :class="{ 'is-active': settingsMessageRecord }"
              :aria-pressed="settingsMessageRecord"
              :aria-label="$t('ui.app.text.telegram_monitor_task_message_record')"
              :disabled="settingsSaving"
              @click="settingsMessageRecord = !settingsMessageRecord"
            >
              <svg viewBox="1.2 1.2 21.6 21.6" fill="none" aria-hidden="true">
                <path d="M8 12H8.01M12 12H12.01M16 12H16.01M21.0039 12C21.0039 16.9706 16.9745 21 12.0039 21C9.9675 21 3.00463 21 3.00463 21C3.00463 21 4.56382 17.2561 3.93982 16.0008C3.34076 14.7956 3.00391 13.4372 3.00391 12C3.00391 7.02944 7.03334 3 12.0039 3C16.9745 3 21.0039 7.02944 21.0039 12Z" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"></path>
              </svg>
            </button>
            <template #content>
              <div class="tt-desc telegram-monitor-task-card__settings-toggle-tooltip">
                {{ settingsMessageRecordTooltip }}
              </div>
            </template>
          </FloatingTooltip>
          <FloatingTooltip
            placement="top"
            align="center"
            tooltip-class="dense-floating-tooltip"
            trigger-tag="span"
            trigger-class="telegram-monitor-task-card__settings-toggle-tooltip-trigger"
          >
            <button
              type="button"
              class="telegram-monitor-task-card__settings-inline-toggle-btn"
              :class="{ 'is-active': settingsMediaDownload }"
              :aria-pressed="settingsMediaDownload"
              :aria-label="$t('ui.app.text.telegram_monitor_task_media_download')"
              :disabled="settingsSaving"
              @click="toggleSettingsMediaDownload"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M8.5 10C9.32843 10 10 9.32843 10 8.5C10 7.67157 9.32843 7 8.5 7C7.67157 7 7 7.67157 7 8.5C7 9.32843 7.67157 10 8.5 10Z" fill="currentColor"></path>
                <path fill-rule="evenodd" clip-rule="evenodd" d="M11.0055 2H12.9945C14.3805 1.99999 15.4828 1.99999 16.3716 2.0738C17.2819 2.14939 18.0575 2.30755 18.7658 2.67552C19.8617 3.24477 20.7552 4.1383 21.3245 5.23415C21.6925 5.94253 21.8506 6.71811 21.9262 7.62839C22 8.5172 22 9.61946 22 11.0054V12.9945C22 13.6854 22 14.306 21.9909 14.8646C22.0049 14.9677 22.0028 15.0726 21.9846 15.175C21.9741 15.6124 21.9563 16.0097 21.9262 16.3716C21.8506 17.2819 21.6925 18.0575 21.3245 18.7658C20.7552 19.8617 19.8617 20.7552 18.7658 21.3245C18.0575 21.6925 17.2819 21.8506 16.3716 21.9262C15.4828 22 14.3805 22 12.9946 22H11.0055C9.61955 22 8.5172 22 7.62839 21.9262C6.71811 21.8506 5.94253 21.6925 5.23415 21.3245C4.43876 20.9113 3.74996 20.3273 3.21437 19.6191C3.20423 19.6062 3.19444 19.5932 3.185 19.5799C2.99455 19.3238 2.82401 19.0517 2.67552 18.7658C2.30755 18.0575 2.14939 17.2819 2.0738 16.3716C1.99999 15.4828 1.99999 14.3805 2 12.9945V11.0055C1.99999 9.61949 1.99999 8.51721 2.0738 7.62839C2.14939 6.71811 2.30755 5.94253 2.67552 5.23415C3.24477 4.1383 4.1383 3.24477 5.23415 2.67552C5.94253 2.30755 6.71811 2.14939 7.62839 2.0738C8.51721 1.99999 9.61949 1.99999 11.0055 2ZM20 11.05V12.5118L18.613 11.065C17.8228 10.2407 16.504 10.2442 15.7182 11.0727L11.0512 15.9929L9.51537 14.1359C8.69326 13.1419 7.15907 13.1746 6.38008 14.2028L4.19042 17.0928C4.13682 16.8463 4.09606 16.5568 4.06694 16.2061C4.0008 15.4097 4 14.3905 4 12.95V11.05C4 9.60949 4.0008 8.59025 4.06694 7.79391C4.13208 7.00955 4.25538 6.53142 4.45035 6.1561C4.82985 5.42553 5.42553 4.82985 6.1561 4.45035C6.53142 4.25538 7.00955 4.13208 7.79391 4.06694C8.59025 4.0008 9.60949 4 11.05 4H12.95C14.3905 4 15.4097 4.0008 16.2061 4.06694C16.9905 4.13208 17.4686 4.25538 17.8439 4.45035C18.5745 4.82985 19.1702 5.42553 19.5497 6.1561C19.7446 6.53142 19.8679 7.00955 19.9331 7.79391C19.9992 8.59025 20 9.60949 20 11.05ZM6.1561 19.5497C5.84198 19.3865 5.55279 19.1833 5.295 18.9467L7.97419 15.4106L9.51005 17.2676C10.2749 18.1924 11.6764 18.24 12.5023 17.3693L17.1693 12.449L19.9782 15.3792C19.9683 15.6812 19.9539 15.9547 19.9331 16.2061C19.8679 16.9905 19.7446 17.4686 19.5497 17.8439C19.1702 18.5745 18.5745 19.1702 17.8439 19.5497C17.4686 19.7446 16.9905 19.8679 16.2061 19.9331C15.4097 19.9992 14.3905 20 12.95 20H11.05C9.60949 20 8.59025 19.9992 7.79391 19.9331C7.00955 19.8679 6.53142 19.7446 6.1561 19.5497Z" fill="currentColor"></path>
              </svg>
            </button>
            <template #content>
              <div class="tt-desc telegram-monitor-task-card__settings-toggle-tooltip">
                {{ settingsMediaDownloadTooltip }}
              </div>
            </template>
          </FloatingTooltip>
        </div>
      </div>
      <div
        v-if="settingsKeywordEnabled"
        class="telegram-monitor-task-card__settings-keyword-grid"
      >
        <div class="telegram-monitor-task-card__settings-keyword-field">
          <label class="telegram-monitor-task-card__settings-label">
            {{ $t('ui.app.text.telegram_monitor_task_settings_blacklist_field') }}
          </label>
          <div class="telegram-monitor-task-card__settings-keyword-scroll">
            <div class="telegram-monitor-task-card__settings-textarea-shell">
              <pre
                ref="settingsBlacklistKeywordHighlightRef"
                class="telegram-monitor-task-card__settings-textarea telegram-monitor-task-card__settings-textarea-highlight"
                aria-hidden="true"
              ><span
                v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(settingsKeywordTexts.blacklist)"
                :key="`telegram-monitor-settings-blacklist-keyword-input-segment-${segmentIndex}`"
                :class="[
                  'telegram-monitor-task-card__settings-textarea-highlight-segment',
                  `is-${segment.type}`,
                ]"
              >{{ segment.text }}</span></pre>
              <textarea
                ref="settingsBlacklistKeywordTextareaRef"
                v-model="settingsKeywordTexts.blacklist"
                class="telegram-monitor-task-card__settings-textarea telegram-monitor-task-card__settings-textarea-input"
                rows="1"
                data-keyword-type="blacklist"
                :disabled="settingsSaving"
                :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
                @input="syncSettingsKeywordTextareaHeight"
              ></textarea>
            </div>
            <pre
              v-if="showSettingsGlobalKeywordText.blacklist"
              class="telegram-monitor-task-card__settings-global-keyword-text"
            >{{ globalKeywordTexts.blacklist }}</pre>
          </div>
        </div>
        <div class="telegram-monitor-task-card__settings-keyword-field">
          <label class="telegram-monitor-task-card__settings-label is-right">
            {{ $t('ui.app.text.telegram_monitor_task_settings_whitelist_field') }}
          </label>
          <div class="telegram-monitor-task-card__settings-keyword-scroll">
            <div class="telegram-monitor-task-card__settings-textarea-shell">
              <pre
                ref="settingsWhitelistKeywordHighlightRef"
                class="telegram-monitor-task-card__settings-textarea telegram-monitor-task-card__settings-textarea-highlight"
                aria-hidden="true"
              ><span
                v-for="(segment, segmentIndex) in buildTelegramMonitorKeywordInputSegments(settingsKeywordTexts.whitelist)"
                :key="`telegram-monitor-settings-whitelist-keyword-input-segment-${segmentIndex}`"
                :class="[
                  'telegram-monitor-task-card__settings-textarea-highlight-segment',
                  `is-${segment.type}`,
                ]"
              >{{ segment.text }}</span></pre>
              <textarea
                ref="settingsWhitelistKeywordTextareaRef"
                v-model="settingsKeywordTexts.whitelist"
                class="telegram-monitor-task-card__settings-textarea telegram-monitor-task-card__settings-textarea-input"
                rows="1"
                data-keyword-type="whitelist"
                :disabled="settingsSaving"
                :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
                @input="syncSettingsKeywordTextareaHeight"
              ></textarea>
            </div>
            <pre
              v-if="showSettingsGlobalKeywordText.whitelist"
              class="telegram-monitor-task-card__settings-global-keyword-text"
            >{{ globalKeywordTexts.whitelist }}</pre>
          </div>
        </div>
      </div>
      <template #footer-leading>
        <FloatingTooltip
          placement="top"
          align="start"
          width="330px"
          tooltip-class="dense-floating-tooltip"
          trigger-tag="span"
          trigger-class="telegram-monitor-task-card__global-influence-tooltip-trigger"
        >
          <button
            type="button"
            class="telegram-monitor-task-card__global-influence-btn"
            :class="{ 'is-muted': !settingsUseGlobalKeywords }"
            :aria-pressed="!settingsUseGlobalKeywords"
            :disabled="settingsSaving"
            @click="settingsUseGlobalKeywords = !settingsUseGlobalKeywords"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M0 0h24v24H0z" fill="none" />
              <path d="M12 22C6.477 22 2 17.523 2 12S6.477 2 12 2s10 4.477 10 10-4.477 10-10 10zm-2.29-2.333A17.9 17.9 0 0 1 8.027 13H4.062a8.008 8.008 0 0 0 5.648 6.667zM10.03 13c.151 2.439.848 4.73 1.97 6.752A15.905 15.905 0 0 0 13.97 13h-3.94zm9.908 0h-3.965a17.9 17.9 0 0 1-1.683 6.667A8.008 8.008 0 0 0 19.938 13zM4.062 11h3.965A17.9 17.9 0 0 1 9.71 4.333 8.008 8.008 0 0 0 4.062 11zm5.969 0h3.938A15.905 15.905 0 0 0 12 4.248 15.905 15.905 0 0 0 10.03 11zm4.259-6.667A17.9 17.9 0 0 1 15.973 11h3.965a8.008 8.008 0 0 0-5.648-6.667z" />
              <line
                v-if="!settingsUseGlobalKeywords"
                x1="4.2"
                y1="4.2"
                x2="19.8"
                y2="19.8"
              />
            </svg>
          </button>
          <template #content>
            <div class="tt-desc telegram-monitor-task-card__global-influence-tooltip">
              <p>
                {{ $t('ui.app.text.telegram_monitor_task_global_keyword_influence_prefix') }}
                <span
                  class="telegram-monitor-task-card__global-influence-state"
                  :class="{ 'is-muted': !settingsUseGlobalKeywords }"
                >
                  {{ $t(globalKeywordInfluenceStateTextKey) }}
                </span>
              </p>
              <p v-if="settingsUseGlobalKeywords && settingsKeywordEnabled">
                {{ $t('ui.app.text.telegram_monitor_task_global_keyword_influence_desc') }}
              </p>
            </div>
          </template>
        </FloatingTooltip>
      </template>
    </TelegramMonitorTaskSettingsModal>
  </article>
</template>

<style scoped>
.telegram-monitor-task-card {
  position: relative;
  display: flex;
  flex-direction: column;
  padding: 0;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--bg-card);
  overflow: visible;
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    opacity 0.16s ease,
    transform 0.16s ease;
  --telegram-monitor-task-card-subject-color: #c4b5fd;
  --telegram-monitor-task-card-place-color: #86efac;
  --telegram-monitor-task-card-topic-color: #fde68a;
}

[data-theme='light'] .telegram-monitor-task-card {
  --telegram-monitor-task-card-subject-color: #6d28d9;
  --telegram-monitor-task-card-place-color: #15803d;
  --telegram-monitor-task-card-topic-color: #a16207;
}

.telegram-monitor-task-card.is-disabled {
  opacity: 0.66;
}

.telegram-monitor-task-card.is-dragging {
  opacity: 0.42;
}

.telegram-monitor-task-card.is-jump-highlighted {
  border-color: color-mix(in srgb, var(--accent-gold) 78%, var(--border-color));
  box-shadow:
    inset 0 0 0 1px color-mix(in srgb, var(--accent-gold) 88%, transparent),
    0 0 0 1px color-mix(in srgb, var(--accent-gold) 34%, transparent),
    0 0 18px color-mix(in srgb, var(--accent-gold) 20%, transparent);
}

.telegram-monitor-task-card::after {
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

.telegram-monitor-task-card.has-drop-before::after {
  top: -6px;
  opacity: 1;
}

.telegram-monitor-task-card.has-drop-after::after {
  bottom: -6px;
  opacity: 1;
}

.telegram-monitor-task-card__body {
  padding: 16px;
  border-bottom-left-radius: 8px;
  border-bottom-right-radius: 8px;
  background: var(--bg-body);
  font-size: 13px;
}

.telegram-monitor-task-card__target-line {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  gap: 4px;
  align-items: center;
  color: var(--text-primary);
  font-size: 13px;
  line-height: 1.7;
}

.telegram-monitor-task-card__label {
  flex: 0 0 auto;
  color: var(--text-secondary);
  font-weight: 500;
}

.telegram-monitor-task-card__entity {
  display: inline-flex;
  max-width: 100%;
  align-items: center;
  gap: 4px;
  font-family: var(--font-binance);
  font-weight: 600;
  overflow-wrap: anywhere;
}

.telegram-monitor-task-card__entity--subject {
  color: var(--telegram-monitor-task-card-subject-color);
}

.telegram-monitor-task-card__entity--place {
  color: var(--telegram-monitor-task-card-place-color);
}

.telegram-monitor-task-card__entity--topic {
  color: var(--telegram-monitor-task-card-topic-color);
}

.telegram-monitor-task-card__avatar {
  display: inline-flex;
  width: 16px;
  height: 16px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  border-radius: 999px;
  background: color-mix(in srgb, currentColor 18%, transparent);
  color: currentColor;
  font-size: 9px;
  font-weight: 700;
  line-height: 1;
  transform: translateY(-0.5px);
}

.telegram-monitor-task-card__avatar img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.telegram-monitor-task-card__avatar svg {
  width: 13px;
  height: 13px;
}

.telegram-monitor-task-card__avatar--anonymous {
  background: color-mix(in srgb, currentColor 14%, transparent);
}

.telegram-monitor-task-card__meta-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 8px 16px;
  margin-top: 8px;
  color: var(--text-primary);
  font-size: 13px;
}

.telegram-monitor-task-card__meta-item {
  display: flex;
  min-width: 0;
  align-items: baseline;
  gap: 4px;
}

.telegram-monitor-task-card__meta-item strong {
  min-width: 0;
  color: inherit;
  font-family: var(--font-binance);
  font-size: inherit;
  font-weight: 500;
  overflow-wrap: anywhere;
}

.telegram-monitor-task-card__trigger-count {
  flex: 0 0 auto;
  margin-left: 6px;
  white-space: nowrap;
}

.telegram-monitor-task-card__meta-item--keywords {
  align-items: flex-start;
}

.telegram-monitor-task-card__meta-item--keywords strong {
  white-space: normal;
}

.telegram-monitor-task-card__inline-global-influence-tooltip-trigger {
  display: inline-flex;
  height: 13px;
  flex: 0 0 auto;
  align-items: center;
  align-self: baseline;
  transform: translateY(1.5px);
}

.telegram-monitor-task-card__inline-global-influence-icon {
  display: inline-flex;
  width: 13px;
  height: 13px;
  align-items: center;
  justify-content: center;
  color: #3390ec;
}

.telegram-monitor-task-card__inline-global-influence-icon.is-muted {
  color: var(--accent-red);
}

.telegram-monitor-task-card__inline-global-influence-icon svg {
  display: block;
  width: 13px;
  height: 13px;
}

.telegram-monitor-task-card__inline-global-influence-icon path:not([fill='none']) {
  fill: currentColor;
}

.telegram-monitor-task-card__inline-global-influence-icon line {
  stroke: currentColor;
  stroke-width: 2.4;
  stroke-linecap: round;
}

.telegram-monitor-task-card__settings-label {
  display: block;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
}

.telegram-monitor-task-card__settings-label.is-right {
  text-align: right;
}

.telegram-monitor-task-card__settings-top-row {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 0 6px;
}

.telegram-monitor-task-card__settings-filter-label {
  flex: 0 0 auto;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
}

.telegram-monitor-task-card__settings-mode-group {
  display: flex;
  flex-direction: row;
  gap: 14px;
  align-items: center;
  min-width: 0;
  padding: 0;
}

.telegram-monitor-task-card__settings-mode-group label {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 0;
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
  user-select: none;
}

.telegram-monitor-task-card__settings-mode-group input[type='radio'] {
  position: relative;
  width: 14px;
  height: 14px;
  flex-shrink: 0;
  border: 1px solid var(--border-color);
  border-radius: 50%;
  appearance: none;
  -webkit-appearance: none;
  background-color: var(--bg-input);
  cursor: pointer;
}

.telegram-monitor-task-card__settings-mode-group input[type='radio']:checked {
  border-color: var(--accent-gold);
  background-color: var(--accent-gold);
}

.telegram-monitor-task-card__settings-mode-group input[type='radio']:checked::after {
  content: '';
  position: absolute;
  top: 50%;
  left: 50%;
  width: 6px;
  height: 6px;
  transform: translate(-50%, -50%);
  border-radius: 50%;
  background-color: var(--bg-card);
}

.telegram-monitor-task-card__settings-mode-group input[type='radio']:disabled,
.telegram-monitor-task-card__settings-mode-group input[type='radio']:disabled + span {
  cursor: not-allowed;
}

.telegram-monitor-task-card__settings-toggle-group {
  display: inline-flex;
  height: 18px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: flex-end;
  gap: 9px;
  margin-left: auto;
}

.telegram-monitor-task-card__settings-toggle-tooltip-trigger {
  display: inline-flex;
  width: 18px;
  height: 18px;
  align-items: center;
  justify-content: center;
}

.telegram-monitor-task-card__settings-inline-toggle-btn {
  display: inline-flex;
  width: 18px;
  height: 18px;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  transition:
    color 0.16s ease,
    transform 0.16s ease,
    opacity 0.16s ease;
}

.telegram-monitor-task-card__settings-inline-toggle-btn.is-active {
  color: #3390ec;
}

.telegram-monitor-task-card__settings-inline-toggle-btn:hover:not(:disabled) {
  color: var(--text-secondary);
  transform: translateY(-0.5px);
}

.telegram-monitor-task-card__settings-inline-toggle-btn.is-active:hover:not(:disabled) {
  color: #3390ec;
}

.telegram-monitor-task-card__settings-inline-toggle-btn:disabled {
  opacity: 0.58;
  cursor: not-allowed;
  transform: none;
}

.telegram-monitor-task-card__settings-inline-toggle-btn svg {
  display: block;
  width: 18px;
  height: 18px;
}

.telegram-monitor-task-card__settings-toggle-tooltip {
  white-space: nowrap;
}

.telegram-monitor-task-card__settings-keyword-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
}

.telegram-monitor-task-card__settings-keyword-field {
  min-width: 0;
}

.telegram-monitor-task-card__settings-keyword-scroll {
  width: 100%;
  box-sizing: border-box;
  max-height: 106px;
  padding: 9px 10px;
  overflow-y: auto;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: var(--bg-input);
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.telegram-monitor-task-card__settings-textarea {
  width: 100%;
  box-sizing: border-box;
  min-height: 0;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-primary);
  caret-color: var(--text-primary);
  font-family: inherit;
  font-size: 11px;
  letter-spacing: 0.55px;
  line-height: 17px;
  overflow-y: hidden;
  outline: none;
  resize: none;
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.telegram-monitor-task-card__settings-textarea-shell {
  position: relative;
}

.telegram-monitor-task-card__settings-textarea-highlight {
  position: absolute;
  inset: 0;
  z-index: 0;
  margin: 0;
  overflow: hidden;
  pointer-events: none;
  white-space: pre-wrap;
}

.telegram-monitor-task-card__settings-textarea-input {
  position: relative;
  z-index: 1;
  color: transparent;
  caret-color: var(--text-primary);
  -webkit-text-fill-color: transparent;
}

.telegram-monitor-task-card__settings-textarea-input::placeholder {
  color: var(--text-tertiary);
  -webkit-text-fill-color: var(--text-tertiary);
}

.telegram-monitor-task-card__settings-textarea-highlight-segment.is-text {
  color: var(--text-primary);
}

.telegram-monitor-task-card__settings-textarea-highlight-segment.is-operator {
  color: #3390ec;
  font-weight: inherit;
  text-shadow:
    0.22px 0 0 currentColor,
    -0.22px 0 0 currentColor;
}

[data-theme='light'] .telegram-monitor-task-card__settings-textarea-highlight-segment.is-operator {
  color: #229ed9;
}

.telegram-monitor-task-card__settings-keyword-scroll::-webkit-scrollbar,
.telegram-monitor-task-card__settings-textarea::-webkit-scrollbar {
  width: 8px;
}

.telegram-monitor-task-card__settings-keyword-scroll::-webkit-scrollbar-track,
.telegram-monitor-task-card__settings-textarea::-webkit-scrollbar-track {
  background: transparent;
}

.telegram-monitor-task-card__settings-keyword-scroll::-webkit-scrollbar-thumb,
.telegram-monitor-task-card__settings-textarea::-webkit-scrollbar-thumb {
  border: 2px solid transparent;
  border-radius: 999px;
  background: var(--text-tertiary);
  background-clip: padding-box;
}

.telegram-monitor-task-card__settings-global-keyword-text {
  margin: 2px 0 0;
  padding: 0;
  border-top: none;
  color: color-mix(in srgb, var(--text-secondary) 68%, var(--text-tertiary));
  font-family: inherit;
  font-size: 11px;
  line-height: 17px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

[data-theme='light'] .telegram-monitor-task-card__settings-global-keyword-text {
  color: color-mix(in srgb, var(--text-secondary) 76%, var(--text-tertiary));
}

.telegram-monitor-task-card__global-influence-tooltip-trigger {
  display: inline-flex;
}

.telegram-monitor-task-card__global-influence-btn {
  position: relative;
  display: inline-flex;
  width: 26px;
  height: 26px;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  background: transparent;
  color: #3390ec;
  cursor: pointer;
}

.telegram-monitor-task-card__global-influence-btn:disabled {
  opacity: 0.58;
  cursor: not-allowed;
}

.telegram-monitor-task-card__global-influence-btn.is-muted {
  color: var(--accent-red);
}

.telegram-monitor-task-card__global-influence-btn svg {
  display: block;
  width: 26px;
  height: 26px;
}

.telegram-monitor-task-card__global-influence-btn path:not([fill='none']) {
  fill: currentColor;
}

.telegram-monitor-task-card__global-influence-btn line {
  stroke: currentColor;
  stroke-width: 2.2;
  stroke-linecap: round;
}

.telegram-monitor-task-card__global-influence-tooltip {
  display: grid;
  gap: 8px;
  white-space: pre-line;
}

.telegram-monitor-task-card__global-influence-tooltip p {
  margin: 0;
}

.telegram-monitor-task-card__global-influence-state {
  color: var(--accent-green);
}

.telegram-monitor-task-card__global-influence-state.is-muted {
  color: var(--accent-red);
}

@media (max-width: 640px) {
  .telegram-monitor-task-card__meta-row {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
