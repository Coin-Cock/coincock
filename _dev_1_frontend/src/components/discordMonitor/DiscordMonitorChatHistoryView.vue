<script setup>
import { onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import {
  deleteDiscordMonitorChatRecord,
  fetchDiscordMonitorChatRecordFileBlob,
  fetchDiscordMonitorChatRecords,
} from '@/components/discordMonitor/discordMonitorTaskService'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'

const props = defineProps({
  selectedAccountId: { type: String, default: '' },
})

const emit = defineEmits(['loading-change', 'locate-task', 'storage-usage-change'])

const records = ref([])
const loading = ref(false)
const downloadingAttachmentKeys = ref([])
let chatRecordPollingTimer = null
let chatRecordPollingActive = false
let chatRecordPollingRequestActive = false
let chatRecordPollingLoadSeq = 0

const getRecordId = (record) => String(record?.discord_record_id || '').trim()
const getTaskId = (record) => String(record?.discord_monitor_task_id || '').trim()
const getTaskLabel = (record) =>
  String(
    record?.discord_task_display_label ||
      record?.discord_task_alias ||
      record?.discord_monitor_task_id ||
      '',
  ).trim()
const getSenderName = (record) => String(record?.discord_sender_display_name || '').trim()
const getTargetName = (record) => String(record?.discord_target_display_name || '').trim()
const getText = (record) => String(record?.discord_text || '').trim()
const getTime = (record) => String(record?.received_at || record?.created_at || '').trim()
const getFileName = (record) => String(record?.discord_file_name || '').trim()
const hasFile = (record) => Boolean(record?.discord_file_available)
const getMediaItems = (record) => {
  const mediaItems = Array.isArray(record?.discord_media_items)
    ? record.discord_media_items
    : []
  if (mediaItems.length) {
    return mediaItems.map((item, index) => {
      const attachmentIndex = Number(item?.attachment_index)
      return {
        attachmentIndex:
          Number.isInteger(attachmentIndex) && attachmentIndex >= 0 ? attachmentIndex : index,
        fileName: String(item?.filename || '').trim(),
        fileAvailable: true,
      }
    })
  }
  const fileName = getFileName(record)
  if (!fileName && !hasFile(record)) return []
  return [{ attachmentIndex: 0, fileName, fileAvailable: hasFile(record) }]
}
const getAttachmentKey = (record, mediaItem) =>
  `${getRecordId(record)}:${mediaItem.attachmentIndex}`
const isAttachmentDownloading = (record, mediaItem) =>
  downloadingAttachmentKeys.value.includes(getAttachmentKey(record, mediaItem))

const refresh = async ({ requirePollingActive = false } = {}) => {
  const selectedAccountId = String(props.selectedAccountId || '').trim()
  const loadSeq = chatRecordPollingLoadSeq + 1
  chatRecordPollingLoadSeq = loadSeq
  if (!selectedAccountId) {
    records.value = []
    emit('storage-usage-change', { recordBytes: 0, mediaBytes: 0, totalBytes: 0 })
    return
  }
  if (chatRecordPollingRequestActive) return
  chatRecordPollingRequestActive = true
  loading.value = true
  emit('loading-change', true)
  try {
    const result = await fetchDiscordMonitorChatRecords({
      discordAccountId: selectedAccountId,
    })
    if (
      loadSeq !== chatRecordPollingLoadSeq ||
      selectedAccountId !== String(props.selectedAccountId || '').trim() ||
      (requirePollingActive && !chatRecordPollingActive)
    )
      return
    records.value = result.records
    emit('storage-usage-change', result.storageUsage)
  } finally {
    chatRecordPollingRequestActive = false
    loading.value = false
    emit('loading-change', false)
  }
}

const runDiscordMonitorChatRecordPollingTick = () => {
  return refresh({ requirePollingActive: true }).catch(() => {})
}

const stopDiscordMonitorChatRecordPolling = () => {
  if (chatRecordPollingTimer) {
    clearInterval(chatRecordPollingTimer)
    chatRecordPollingTimer = null
  }
  chatRecordPollingActive = false
}

const startDiscordMonitorChatRecordPolling = () => {
  if (chatRecordPollingActive) return
  chatRecordPollingActive = true
  const initialization = runDiscordMonitorChatRecordPollingTick()
  chatRecordPollingTimer = setInterval(
    runDiscordMonitorChatRecordPollingTick,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.DISCORD_MONITOR_DATA),
  )
  return initialization
}

const restartDiscordMonitorChatRecordPolling = () => {
  if (!chatRecordPollingActive) return
  stopDiscordMonitorChatRecordPolling()
  startDiscordMonitorChatRecordPolling()
}

const handleChatRecordPollingSettingsUpdated = (event) => {
  const changedKeys = Array.isArray(event?.detail?.changedKeys) ? event.detail.changedKeys : []
  if (changedKeys.length && !changedKeys.includes(FRONTEND_POLLING_KEYS.DISCORD_MONITOR_DATA))
    return
  restartDiscordMonitorChatRecordPolling()
}

const handleDeleteRecord = async (record) => {
  const recordId = getRecordId(record)
  if (!recordId || !window.confirm(tGlobal('ui.app.text.discord_monitor_history_delete_confirm')))
    return
  await deleteDiscordMonitorChatRecord(recordId)
  await refresh()
}

const handleDownloadFile = async (record, mediaItem) => {
  const recordId = getRecordId(record)
  const attachmentKey = getAttachmentKey(record, mediaItem)
  if (!recordId || !mediaItem.fileAvailable || downloadingAttachmentKeys.value.includes(attachmentKey))
    return
  downloadingAttachmentKeys.value = [...downloadingAttachmentKeys.value, attachmentKey]
  try {
    const blob = await fetchDiscordMonitorChatRecordFileBlob(recordId, {
      attachmentIndex: mediaItem.attachmentIndex,
    })
    const objectUrl = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = objectUrl
    link.download = mediaItem.fileName || `${recordId}-${mediaItem.attachmentIndex}`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(objectUrl)
  } finally {
    downloadingAttachmentKeys.value = downloadingAttachmentKeys.value.filter(
      (item) => item !== attachmentKey,
    )
  }
}

watch(
  () => props.selectedAccountId,
  () => {
    chatRecordPollingLoadSeq += 1
    records.value = []
    emit('storage-usage-change', { recordBytes: 0, mediaBytes: 0, totalBytes: 0 })
    if (chatRecordPollingActive) runDiscordMonitorChatRecordPollingTick()
  },
)

onMounted(() => {
  window.addEventListener(
    FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
    handleChatRecordPollingSettingsUpdated,
  )
  return startDiscordMonitorChatRecordPolling()
})

onActivated(startDiscordMonitorChatRecordPolling)

onDeactivated(stopDiscordMonitorChatRecordPolling)

onBeforeUnmount(() => {
  stopDiscordMonitorChatRecordPolling()
  window.removeEventListener(
    FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
    handleChatRecordPollingSettingsUpdated,
  )
})

defineExpose({ refresh })
</script>

<template>
  <section class="discord-monitor-history">
    <div v-if="loading" class="discord-monitor-history__state">
      {{ $t('ui.app.text.discord_monitor_history_loading') }}
    </div>
    <div v-else-if="!records.length" class="discord-monitor-history__state">
      {{ $t('ui.app.text.discord_monitor_history_empty') }}
    </div>
    <article
      v-for="record in records"
      :key="getRecordId(record)"
      class="discord-monitor-history__record"
    >
      <header>
        <div class="discord-monitor-history__identity">
          <strong>{{
            getSenderName(record) || $t('ui.app.text.discord_value_unavailable')
          }}</strong>
          <span v-if="getTargetName(record)">{{ getTargetName(record) }}</span>
          <time>{{ getTime(record) }}</time>
        </div>
        <div class="discord-monitor-history__actions">
          <button
            v-if="getTaskId(record)"
            type="button"
            @click="emit('locate-task', getTaskId(record))"
          >
            {{ $t('ui.app.text.discord_monitor_history_task_button') }}
          </button>
          <button type="button" @click="handleDeleteRecord(record)">
            {{ $t('ui.app.text.discord_monitor_history_delete_button') }}
          </button>
        </div>
      </header>
      <p v-if="getText(record)" class="discord-monitor-history__text">{{ getText(record) }}</p>
      <p v-else class="discord-monitor-history__empty-text">
        {{ $t('ui.app.text.discord_monitor_history_empty_message') }}
      </p>
      <div v-if="getMediaItems(record).length" class="discord-monitor-history__files">
        <div
          v-for="mediaItem in getMediaItems(record)"
          :key="getAttachmentKey(record, mediaItem)"
          class="discord-monitor-history__file"
        >
          <span>{{ mediaItem.fileName || $t('ui.app.text.discord_value_unavailable') }}</span>
          <button
            type="button"
            :disabled="!mediaItem.fileAvailable || isAttachmentDownloading(record, mediaItem)"
            @click="handleDownloadFile(record, mediaItem)"
          >
            {{ $t('ui.app.text.discord_monitor_history_download_file_button') }}
          </button>
        </div>
      </div>
    </article>
  </section>
</template>

<style scoped>
.discord-monitor-history {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.discord-monitor-history__state {
  padding: 18px;
  color: var(--text-secondary);
  font-size: 13px;
  text-align: center;
}
.discord-monitor-history__record {
  padding: 12px;
  border: 1px solid var(--border-color);
  border-radius: 7px;
  background: color-mix(in srgb, var(--bg-card) 92%, #5865f2 8%);
}
.discord-monitor-history header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.discord-monitor-history__identity {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 2px;
}
.discord-monitor-history__identity strong {
  color: var(--text-primary);
  font-size: 13px;
}
.discord-monitor-history__identity span,
.discord-monitor-history__identity time {
  overflow: hidden;
  color: var(--text-tertiary);
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.discord-monitor-history__actions {
  display: inline-flex;
  flex: 0 0 auto;
  gap: 6px;
}
.discord-monitor-history button {
  min-height: 25px;
  padding: 3px 8px;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 11px;
  cursor: pointer;
}
.discord-monitor-history button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
.discord-monitor-history__text,
.discord-monitor-history__empty-text {
  margin: 10px 0 0;
  color: var(--text-primary);
  font-size: 13px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
}
.discord-monitor-history__empty-text {
  color: var(--text-tertiary);
}
.discord-monitor-history__files {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--border-color);
}
.discord-monitor-history__file {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--text-secondary);
  font-size: 12px;
}
.discord-monitor-history__file span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
@media (max-width: 560px) {
  .discord-monitor-history header {
    flex-direction: column;
  }
}
</style>
