<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import AccountPagination from '@/components/account/AccountPagination.vue'
import KolMarkButton from '@/components/kolHistory/KolMarkButton.vue'
import MonitorRecordLink from '@/components/socialMedia/MonitorRecordLink.vue'
import { getTelegramMessageLink } from '@/components/socialMedia/monitorRecordLinks'
import { useKolTarget } from '@/components/kolHistory/useKolHistory'
import { useMonitorArchivePages } from '@/composables/socialMedia/useMonitorArchivePages'
import { telegramRecordPageSize } from '@/composables/user/useSocialMonitorRecordPageSize'
import { tGlobal } from '@/i18n'
import telegramChatWallpaperUrl from '@/assets/images/telegram-monitor/telegram-chat-wallpaper.jpg'
import { buildTelegramMonitorMessageHighlights } from './telegramMonitorMessageHighlights.js'
import {
  deleteTelegramMonitorChatRecord,
  deleteTelegramMonitorChatRecordsByObject,
  fetchTelegramMonitorChatRecords,
  fetchTelegramMonitorChatRecordFileBlob,
  openTelegramMonitorChatRecordFileFolder,
} from '@/components/telegramMonitor/telegramMonitorTaskService'

const TELEGRAM_BUBBLE_GROUP_WINDOW_MS = 5 * 60 * 1000
const TELEGRAM_NAME_COLOR_COUNT = 7
const TELEGRAM_SCROLLBAR_REVEAL_MS = 900
const TELEGRAM_SCROLLBAR_GUTTER_HOVER_WIDTH = 18
const TELEGRAM_BOTTOM_THRESHOLD_PX = 2
const TELEGRAM_UNREAD_VISIBILITY_OFFSET_PX = 1
const TELEGRAM_SCROLL_POSITION_STORAGE_PREFIX = 'telegram-monitor-chat-history-scroll'
const TELEGRAM_SCROLL_POSITION_SAVE_MS = 120
const TELEGRAM_DOWNLOADED_FILE_STORAGE_KEY = 'telegram-monitor-chat-history-downloaded-files'
const TELEGRAM_DOWNLOADED_FILE_STORAGE_LIMIT = 1000
const TELEGRAM_FILE_PROGRESS_CIRCLE_LENGTH = 100.53

const props = defineProps({
  theme: { type: String, required: true },
  selectedAccountId: { type: String, default: '' },
  cards: { type: Object, default: () => ({ groups: [], channels: [], privateChats: [], bots: [] }) },
  avatarUrls: { type: Object, default: () => ({}) },
})

const emit = defineEmits(['loading-change', 'locate-task', 'locate-card', 'storage-usage-change'])

const mediaObjectUrls = ref({})
const fileDownloadStates = ref({})
const downloadedFileRecordIds = ref(new Set())
const hoveredBubbleGroupKey = ref('')
const objectFilterKey = ref('')
const { page, totalPages, records, loading, failed, refresh, selectPage, reload, loadFreshPage } = useMonitorArchivePages({
  accountId: () => props.selectedAccountId,
  pageSize: telegramRecordPageSize.size,
  objectKey: objectFilterKey,
  fetchPage: ({ accountId, page, pageSize, objectKey }) =>
    fetchTelegramMonitorChatRecords({ telegramAccountId: accountId, page, pageSize, objectKey }),
  emit,
})
const scrollViewportRef = ref(null)
const kolHighlight = useKolTarget('telegram', 'history', async (target) => {
  const result = await fetchTelegramMonitorChatRecords({
    telegramAccountId: props.selectedAccountId, page: 1,
    pageSize: telegramRecordPageSize.size.value, locateId: target.record_id,
  })
  if (!result.records.some(record => record.telegram_record_id === target.record_id)) return false
  objectFilterKey.value = ''
  await nextTick()
  await loadFreshPage(result.pagination.page)
  return records.value.some(record => record.telegram_record_id === target.record_id)
}, target => Boolean(props.selectedAccountId) && (!target?.account_id || target.account_id === props.selectedAccountId))
watch(page, () => { kolHighlight.value = '' })
const chatContextMenu = ref({
  visible: false,
  type: 'bubble',
  left: 0,
  top: 0,
  record: null,
})
const isScrollAreaActive = ref(false)
const isScrollbarGutterActive = ref(false)
const isScrollFeedbackActive = ref(false)
const isScrollbarDragging = ref(false)
const scrollTop = ref(0)
const scrollHeight = ref(0)
const viewportHeight = ref(0)
const unreadRecordIds = ref(new Set())
let scrollbarFeedbackTimer = 0
let chatHistoryResizeObserver = null
let scrollbarDragStartY = 0
let scrollbarDragStartScrollTop = 0
let scrollbarDragTrackHeight = 0
let scrollbarDragThumbHeight = 0
let scrollPositionSaveTimer = 0
let pendingScrollRestore = true
const mediaObjectUrlCache = new Map()
const mediaObjectUrlPending = new Map()
const fileDownloadAbortControllers = new Map()

const chatHistoryPanelStyle = computed(() => props.theme === 'light'
  ? { backgroundImage: `url(${telegramChatWallpaperUrl})` }
  : undefined,
)

const maxScrollTop = computed(() => Math.max(0, scrollHeight.value - viewportHeight.value))
const isChatScrollable = computed(() => maxScrollTop.value > TELEGRAM_BOTTOM_THRESHOLD_PX)
const isAtChatBottom = computed(() => (
  !isChatScrollable.value || scrollTop.value >= maxScrollTop.value - TELEGRAM_BOTTOM_THRESHOLD_PX
))
const shouldShowTelegramScrollbar = computed(() => (
  isChatScrollable.value && (isScrollFeedbackActive.value || isScrollbarGutterActive.value || isScrollbarDragging.value)
))
const shouldShowScrollBottomButton = computed(() => isChatScrollable.value && !isAtChatBottom.value)
const unreadBelowCount = computed(() => unreadRecordIds.value.size)
const formattedUnreadBelowCount = computed(() => (
  unreadBelowCount.value > 999 ? '999+' : String(unreadBelowCount.value)
))
const contextMenuRecord = computed(() => chatContextMenu.value.record || null)
const contextMenuObjectName = computed(() => String(contextMenuRecord.value?.senderName || '').trim())
const contextMenuObjectKey = computed(() => String(contextMenuRecord.value?.objectKey || '').trim())
const isContextMenuObjectFiltered = computed(() => (
  Boolean(contextMenuObjectKey.value) && objectFilterKey.value === contextMenuObjectKey.value
))
const contextMenuCanLocateCard = computed(() => Boolean(resolveRecordCardId(contextMenuRecord.value)))
const contextMenuHasFile = computed(() => hasRecordFile(contextMenuRecord.value))
const contextMenuIsImage = computed(() => contextMenuHasFile.value && Boolean(contextMenuRecord.value?.fileIsImage))
const contextMenuIsFile = computed(() => contextMenuHasFile.value && !contextMenuIsImage.value)
const contextMenuIsDownloadedFile = computed(() => isRecordFileDownloaded(contextMenuRecord.value))
const scrollbarThumbStyle = computed(() => {
  if (!isChatScrollable.value) return { height: '0px', transform: 'translateY(0)' }
  const thumbHeight = Math.max(32, (viewportHeight.value / scrollHeight.value) * viewportHeight.value)
  const thumbTop = maxScrollTop.value
    ? (viewportHeight.value - thumbHeight) * (scrollTop.value / maxScrollTop.value)
    : 0
  return {
    height: `${thumbHeight}px`,
    transform: `translateY(${thumbTop}px)`,
  }
})

const allTelegramCards = computed(() => [
  ...(Array.isArray(props.cards?.groups) ? props.cards.groups : []),
  ...(Array.isArray(props.cards?.channels) ? props.cards.channels : []),
  ...(Array.isArray(props.cards?.privateChats) ? props.cards.privateChats : []),
  ...(Array.isArray(props.cards?.private_chats) ? props.cards.private_chats : []),
  ...(Array.isArray(props.cards?.bots) ? props.cards.bots : []),
])

const telegramCardById = computed(() => {
  const nextMap = new Map()
  allTelegramCards.value.forEach((card) => {
    const cardId = getTelegramCardId(card)
    if (cardId) nextMap.set(cardId, card)
  })
  return nextMap
})

const telegramCardByOfficialKey = computed(() => {
  const nextMap = new Map()
  allTelegramCards.value.forEach((card) => {
    getTelegramCardOfficialIds(card).forEach((officialId) => {
      const key = buildTelegramCardOfficialKey(card?.telegram_card_type, officialId)
      if (key && !nextMap.has(key)) nextMap.set(key, card)
    })
  })
  return nextMap
})

const normalizedRecords = computed(() => {
  const baseRecords = records.value.map((record) => {
    const senderDisplayCard = getRecordSenderDisplayCard(record)
    const senderDisplayCardId = getTelegramCardId(senderDisplayCard)
    const senderName = buildSenderName(record, senderDisplayCard)
    const objectKey = String(record.telegram_record_object_key || buildRecordObjectKey(record)).trim()
    const id = String(record.telegram_record_id || `${record.telegram_monitor_task_id}-${record.telegram_message_id}`)
    const fileName = String(record.telegram_file_name || '').trim()
    const fileSize = Number(record.telegram_file_size || 0)
    const fileAvailable = Boolean(record.telegram_file_available && fileName)
    const fileObjectKey = fileAvailable ? `${id}:${fileName}:${fileSize}` : ''
    const fileIsImage = fileAvailable && Boolean(record.telegram_file_is_image)
    const fileDownloadState = fileDownloadStates.value[id] || null
    const fileNameParts = buildMiddleFileNameParts(fileName)
    return {
      ...record,
      id,
      sourceTaskId: String(record.telegram_monitor_task_id || '').trim(),
      sourceTaskLabel: getRecordSourceTaskLabel(record),
      sourceTaskExists: record.telegram_task_exists !== false,
      telegram_sender_display_card_id: senderDisplayCardId,
      senderName,
      senderInitial: buildSenderInitial(senderName),
      senderNameColorIndex: getTelegramNameColorIndex(senderName),
      avatarUrl: getRecordAvatarUrl(record),
      objectKey,
      sourceKey: buildRecordSourceKey(record, senderName),
      text: String(record.telegram_text || '').trim(),
      textSegments: messageHighlights.value.get(record),
      fileAvailable,
      fileName,
      fileNameStart: fileNameParts.start,
      fileNameEnd: fileNameParts.end,
      fileNameIsMiddleTruncated: fileNameParts.truncated,
      fileSize,
      fileSizeText: formatFileSize(fileSize),
      fileMimeType: String(record.telegram_file_mime_type || '').trim(),
      fileIsImage,
      fileObjectKey,
      imageObjectUrl: fileIsImage ? String(mediaObjectUrls.value[fileObjectKey] || '') : '',
      fileDownloaded: fileAvailable && downloadedFileRecordIds.value.has(id),
      fileDownloading: Boolean(fileDownloadState?.active),
      fileDownloadProgress: clampFileDownloadProgress(fileDownloadState?.progress),
      fileDownloadProgressText: formatFileDownloadProgressText(fileDownloadState, fileSize),
      fileDownloadRingStyle: buildFileDownloadRingStyle(fileDownloadState?.progress),
      timeText: formatTime(record.received_at),
      receivedAtIso: String(record.received_at || ''),
      receivedAtMs: parseRecordTime(record.received_at),
    }
  })

  let groupIndex = -1
  return baseRecords.map((record, index) => {
    const continuesFromPrev = shouldGroupRecordWithPrevious(baseRecords[index - 1], record)
    const continuesToNext = shouldGroupRecordWithPrevious(record, baseRecords[index + 1])
    if (!continuesFromPrev) groupIndex += 1
    return {
      ...record,
      bubbleVariant: getBubbleVariant(continuesFromPrev, continuesToNext),
      isGroupStart: !continuesFromPrev,
      showAvatar: !continuesToNext,
      bubbleGroupKey: `${record.sourceKey}:${groupIndex}`,
    }
  })
})

const messageHighlights = computed(() => new Map(records.value.map((record) => [
  record,
  buildTelegramMonitorMessageHighlights(
    String(record.telegram_text || '').trim(),
    record.telegram_matched_keywords,
  ),
])))

function normalizeTelegramCardType(cardType) {
  const normalized = String(cardType || '').trim().toLowerCase()
  if (normalized === 'group' || normalized === 'groups') return 'group'
  if (normalized === 'channel' || normalized === 'channels') return 'channel'
  return 'private_chat'
}

function getTelegramCardId(card) {
  return String(card?.telegram_card_id || '').trim()
}

function getTelegramCardDisplayName(card) {
  if (!card) return ''
  return String(
    card.telegram_card_nickname
    || card.telegram_object_name
    || card.telegram_official_id
    || '',
  ).trim()
}

function getTelegramCardOfficialIds(card) {
  if (!card) return []
  return [
    card.telegram_official_id,
    card.telegram_user_id,
    card.telegram_channel_id,
    card.telegram_chat_id,
    card.telegram_peer_id,
  ].map((item) => String(item ?? '').trim()).filter(Boolean)
}

function buildTelegramCardOfficialKey(cardType, officialId) {
  const normalizedOfficialId = String(officialId ?? '').trim()
  return normalizedOfficialId ? `${normalizeTelegramCardType(cardType)}:${normalizedOfficialId}` : ''
}

function findTelegramCardByOfficialId(officialId, preferredTypes = ['private_chat', 'channel', 'group']) {
  const normalizedOfficialId = String(officialId ?? '').trim()
  if (!normalizedOfficialId) return null
  for (const cardType of preferredTypes) {
    const card = telegramCardByOfficialKey.value.get(buildTelegramCardOfficialKey(cardType, normalizedOfficialId))
    if (card) return card
  }
  return null
}

function getRecordSenderDisplayCard(record) {
  if (!record) return null
  const senderCardId = String(record.telegram_sender_card_id || '').trim()
  if (senderCardId) return telegramCardById.value.get(senderCardId) || null
  const senderId = String(record.telegram_sender_id ?? '').trim()
  return findTelegramCardByOfficialId(senderId)
}

function getRecordAvatarUrl(record) {
  const senderCardId = String(record.telegram_sender_card_id || '').trim()
  const targetCardId = String(record.telegram_target_card_id || '').trim()
  return String(props.avatarUrls[senderCardId] || props.avatarUrls[targetCardId] || '').trim()
}

function buildSenderName(record, senderDisplayCard = null) {
  const senderCardName = getTelegramCardDisplayName(senderDisplayCard)
  if (senderCardName) return senderCardName
  const senderDisplayName = String(record.telegram_sender_display_name || '').trim()
  if (senderDisplayName) return senderDisplayName
  const mode = String(record.telegram_sender_match_mode || '').trim()
  if (mode === 'anonymous') return tGlobal('ui.app.text.telegram_monitor_task_sender_anonymous')
  if (mode === 'channel_broadcast') return tGlobal('ui.app.text.telegram_monitor_task_sender_channel_broadcast')
  return String(record.telegram_sender_id || record.telegram_target_display_name || '').trim()
}

function buildSenderInitial(senderName) {
  return String(senderName || '').trim().slice(0, 1).toUpperCase()
}

function getTelegramNameColorIndex(value) {
  const text = String(value || '').trim()
  let hash = 0
  for (const char of text) hash = ((hash * 31) + char.charCodeAt(0)) >>> 0
  return hash % TELEGRAM_NAME_COLOR_COUNT
}

function getRecordSourceTaskLabel(record) {
  const sourceTaskId = String(record.telegram_monitor_task_id || '').trim()
  return String(record.telegram_task_display_label || record.telegram_task_alias || sourceTaskId).trim()
}

function resolveRecordCardId(record) {
  if (!record) return ''
  const senderDisplayCardId = String(record.telegram_sender_display_card_id || '').trim()
  const senderCardId = String(record.telegram_sender_card_id || '').trim()
  const targetCardId = String(record.telegram_target_card_id || '').trim()
  if (senderDisplayCardId) return senderDisplayCardId
  return senderCardId || targetCardId
}

function hasRecordFile(record) {
  return Boolean(record?.fileAvailable && record?.fileName)
}

function isRecordFileDownloaded(record) {
  const recordId = String(record?.id || '').trim()
  return Boolean(recordId && downloadedFileRecordIds.value.has(recordId))
}

function isRecordFileDownloading(record) {
  const recordId = String(record?.id || '').trim()
  return Boolean(recordId && fileDownloadStates.value[recordId]?.active)
}

function buildMiddleFileNameParts(fileName) {
  const text = String(fileName || '').trim()
  const chars = Array.from(text)
  if (chars.length <= 34) {
    return { start: text, end: '', truncated: false }
  }
  const dotIndex = text.lastIndexOf('.')
  const extensionLength = dotIndex > 0 ? Array.from(text.slice(dotIndex)).length : 0
  const endLength = Math.min(chars.length - 8, Math.max(22, extensionLength + 18))
  return {
    start: chars.slice(0, chars.length - endLength).join(''),
    end: chars.slice(chars.length - endLength).join(''),
    truncated: true,
  }
}

function clampFileDownloadProgress(value) {
  const numberValue = Number(value)
  if (!Number.isFinite(numberValue)) return 0
  return Math.max(0, Math.min(1, numberValue))
}

function buildFileDownloadRingStyle(progress) {
  const arcLength = TELEGRAM_FILE_PROGRESS_CIRCLE_LENGTH * clampFileDownloadProgress(progress)
  return {
    strokeDasharray: `${arcLength} ${TELEGRAM_FILE_PROGRESS_CIRCLE_LENGTH}`,
  }
}

function formatFileDownloadProgressText(downloadState, fallbackSize) {
  if (!downloadState?.active) return ''
  const loaded = Number(downloadState.loaded || 0)
  const total = Number(downloadState.total || fallbackSize || 0)
  if (!Number.isFinite(total) || total <= 0) return formatFileSize(loaded)
  return `${formatFileSize(Math.min(loaded, total))} / ${formatFileSize(total)}`
}

function formatFileSize(bytes) {
  const size = Number(bytes || 0)
  if (!Number.isFinite(size) || size <= 0) return '0 B'
  if (size < 1024) return `${Math.round(size)} B`
  const units = ['KB', 'MB', 'GB']
  let value = size / 1024
  let unitIndex = 0
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024
    unitIndex += 1
  }
  const formattedValue = value >= 10 ? value.toFixed(0) : value.toFixed(1)
  return `${formattedValue.replace(/\.0$/, '')} ${units[unitIndex]}`
}

function readDownloadedFileRecordIds() {
  if (typeof window === 'undefined' || !window.localStorage) return new Set()
  try {
    const parsedValue = JSON.parse(window.localStorage.getItem(TELEGRAM_DOWNLOADED_FILE_STORAGE_KEY) || '[]')
    return new Set(Array.isArray(parsedValue) ? parsedValue.map((item) => String(item || '').trim()).filter(Boolean) : [])
  } catch {
    return new Set()
  }
}

function persistDownloadedFileRecordIds() {
  if (typeof window === 'undefined' || !window.localStorage) return
  const nextIds = Array.from(downloadedFileRecordIds.value).slice(-TELEGRAM_DOWNLOADED_FILE_STORAGE_LIMIT)
  try {
    window.localStorage.setItem(TELEGRAM_DOWNLOADED_FILE_STORAGE_KEY, JSON.stringify(nextIds))
  } catch {
    // 浏览器存储不可用时只影响本地下载状态标记。
  }
}

function markRecordFileDownloaded(record) {
  const recordId = String(record?.id || '').trim()
  if (!recordId || downloadedFileRecordIds.value.has(recordId)) return
  downloadedFileRecordIds.value = new Set([...downloadedFileRecordIds.value, recordId])
  persistDownloadedFileRecordIds()
}

function setFileDownloadState(recordId, state) {
  const normalizedRecordId = String(recordId || '').trim()
  if (!normalizedRecordId) return
  if (state) {
    fileDownloadStates.value = {
      ...fileDownloadStates.value,
      [normalizedRecordId]: state,
    }
    return
  }
  const nextStates = { ...fileDownloadStates.value }
  delete nextStates[normalizedRecordId]
  fileDownloadStates.value = nextStates
}

function cancelRecordFileDownload(record) {
  const recordId = String(record?.id || '').trim()
  if (!recordId) return
  const controller = fileDownloadAbortControllers.get(recordId)
  if (controller) controller.abort()
  fileDownloadAbortControllers.delete(recordId)
  setFileDownloadState(recordId, null)
}

function cancelAllFileDownloads() {
  Array.from(fileDownloadAbortControllers.values()).forEach((controller) => controller.abort())
  fileDownloadAbortControllers.clear()
  fileDownloadStates.value = {}
}

function buildRecordObjectKey(record) {
  const senderCardId = String(record.telegram_sender_card_id || '').trim()
  const targetCardId = String(record.telegram_target_card_id || '').trim()
  const senderMatchMode = String(record.telegram_sender_match_mode || '').trim()
  const senderId = String(record.telegram_sender_id || '').trim()
  const chatId = String(record.telegram_chat_id || '').trim()
  if (senderCardId) return `card:${senderCardId}`
  if (['anonymous', 'channel_broadcast'].includes(senderMatchMode) && targetCardId) return `card:${targetCardId}`
  if (senderId) return `sender:${senderId}`
  if (targetCardId) return `card:${targetCardId}`
  return chatId ? `chat:${chatId}` : ''
}

function closeChatContextMenu() {
  chatContextMenu.value = {
    ...chatContextMenu.value,
    visible: false,
    record: null,
  }
}

function openChatContextMenu(event, record, type = 'bubble') {
  event?.preventDefault?.()
  if (!record) return
  const menuWidth = type === 'avatar' ? 224 : 200
  const menuHeight = getChatContextMenuHeight(type, record)
  const padding = 8
  const left = typeof window === 'undefined'
    ? Number(event?.clientX || 0)
    : Math.min(
      Math.max(Number(event?.clientX || 0), padding),
      Math.max(padding, window.innerWidth - menuWidth - padding),
    )
  const top = typeof window === 'undefined'
    ? Number(event?.clientY || 0)
    : Math.min(
      Math.max(Number(event?.clientY || 0), padding),
      Math.max(padding, window.innerHeight - menuHeight - padding),
    )
  chatContextMenu.value = {
    visible: true,
    type,
    left,
    top,
    record,
  }
}

function getChatContextMenuHeight(type, record) {
  if (type === 'avatar') return 98
  if (hasRecordFile(record)) return 128
  return 98
}

async function copyText(value) {
  const text = String(value ?? '').trim()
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

async function fetchRecordFileBlob(record, options = {}) {
  const recordId = String(record?.id || '').trim()
  if (!recordId || !hasRecordFile(record)) return null
  const blob = await fetchTelegramMonitorChatRecordFileBlob(recordId, options)
  return blob && blob.size ? blob : null
}

async function convertImageBlobToPng(blob) {
  if (String(blob?.type || '').toLowerCase() === 'image/png') return blob
  const bitmap = await createImageBitmap(blob)
  const canvas = document.createElement('canvas')
  canvas.width = bitmap.width
  canvas.height = bitmap.height
  const context = canvas.getContext('2d')
  context.drawImage(bitmap, 0, 0)
  bitmap.close?.()
  return await new Promise((resolve) => {
    canvas.toBlob((pngBlob) => resolve(pngBlob || blob), 'image/png')
  })
}

async function copyImageBlobToClipboard(blob) {
  if (!navigator.clipboard?.write || typeof ClipboardItem === 'undefined') return
  const pngBlob = await convertImageBlobToPng(blob)
  await navigator.clipboard.write([
    new ClipboardItem({ 'image/png': pngBlob }),
  ])
}

function isFileDownloadAbort(error) {
  return (
    error?.name === 'CanceledError'
    || error?.name === 'AbortError'
    || error?.code === 'ERR_CANCELED'
  )
}

function saveBlobAsBrowserDownload(blob, fileName) {
  if (!blob) return false
  const normalizedFileName = String(fileName || 'telegram-file').trim() || 'telegram-file'
  if (typeof URL === 'undefined') return false
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = normalizedFileName
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
  return true
}

async function saveRecordFile(record) {
  const recordId = String(record?.id || '').trim()
  if (!recordId || !hasRecordFile(record) || isRecordFileDownloading(record)) return
  const controller = new AbortController()
  fileDownloadAbortControllers.set(recordId, controller)
  const totalBytes = Number(record?.fileSize || 0)
  setFileDownloadState(recordId, {
    active: true,
    loaded: 0,
    total: totalBytes,
    progress: 0,
  })
  try {
    const blob = await fetchRecordFileBlob(record, {
      purpose: 'download',
      signal: controller.signal,
      onDownloadProgress: (event) => {
        const loaded = Number(event?.loaded || 0)
        const total = Number(event?.total || totalBytes || 0)
        setFileDownloadState(recordId, {
          active: true,
          loaded,
          total,
          progress: total > 0 ? loaded / total : 0,
        })
      },
    })
    if (!blob) return
    const saved = saveBlobAsBrowserDownload(blob, record?.fileName)
    if (!saved) return
    setFileDownloadState(recordId, {
      active: true,
      loaded: totalBytes,
      total: totalBytes,
      progress: 1,
    })
    markRecordFileDownloaded(record)
  } catch (error) {
    if (!isFileDownloadAbort(error)) throw error
  } finally {
    if (fileDownloadAbortControllers.get(recordId) === controller) {
      fileDownloadAbortControllers.delete(recordId)
      setFileDownloadState(recordId, null)
    }
  }
}

async function handleCopyContextRecord() {
  const record = contextMenuRecord.value
  closeChatContextMenu()
  await copyText(record?.text || record?.telegram_text || '')
}

async function handleCopyContextImage() {
  const record = contextMenuRecord.value
  closeChatContextMenu()
  const blob = await fetchRecordFileBlob(record)
  if (!blob) return
  await copyImageBlobToClipboard(blob)
}

async function handleSaveContextImage() {
  const record = contextMenuRecord.value
  closeChatContextMenu()
  await saveRecordFile(record)
}

async function handleCopyContextFileName() {
  const record = contextMenuRecord.value
  closeChatContextMenu()
  await copyText(record?.fileName || '')
}

async function handleSaveContextFile() {
  const record = contextMenuRecord.value
  closeChatContextMenu()
  await saveRecordFile(record)
}

async function handleFileBubbleClick(record) {
  if (!hasRecordFile(record)) return
  if (isRecordFileDownloading(record)) {
    cancelRecordFileDownload(record)
    return
  }
  if (isRecordFileDownloaded(record)) {
    await openTelegramMonitorChatRecordFileFolder(record.id)
    return
  }
  await saveRecordFile(record)
}

async function reloadChatHistory() {
  const filter = objectFilterKey.value
  await reload()
  if (filter && objectFilterKey.value === filter && !records.value.length && !loading.value && !failed.value) {
    objectFilterKey.value = ''
  }
}

async function handleDeleteContextRecord() {
  const recordId = String(contextMenuRecord.value?.id || '').trim()
  closeChatContextMenu()
  if (!recordId) return
  await deleteTelegramMonitorChatRecord(recordId)
  await reloadChatHistory()
}

async function handleDeleteContextObject() {
  const objectKey = contextMenuObjectKey.value
  const objectName = contextMenuObjectName.value
  if (!objectKey) return
  if (!window.confirm(tGlobal('ui.app.text.telegram_monitor_history_delete_object_confirm_param0', { p0: objectName }))) {
    closeChatContextMenu()
    return
  }
  closeChatContextMenu()
  await deleteTelegramMonitorChatRecordsByObject({
    objectKey,
    telegramAccountId: props.selectedAccountId,
  })
  if (objectFilterKey.value === objectKey) objectFilterKey.value = ''
  else await reload()
}

function handleLocateContextCard() {
  const record = contextMenuRecord.value
  closeChatContextMenu()
  if (!resolveRecordCardId(record)) return
  emit('locate-card', record)
}

function handleToggleContextObjectFilter() {
  const objectKey = contextMenuObjectKey.value
  closeChatContextMenu()
  if (!objectKey) return
  objectFilterKey.value = objectFilterKey.value === objectKey ? '' : objectKey
}

function handleChatContextKeydown(event) {
  if (event?.key === 'Escape') closeChatContextMenu()
}

function handleBubbleMouseEnter(groupKey) {
  hoveredBubbleGroupKey.value = String(groupKey || '')
}

function handleBubbleMouseLeave(groupKey) {
  if (hoveredBubbleGroupKey.value === String(groupKey || '')) hoveredBubbleGroupKey.value = ''
}

function handleTaskSourceClick(record) {
  const taskId = String(record?.sourceTaskId || '').trim()
  if (!taskId || record?.sourceTaskExists === false) return
  emit('locate-task', taskId)
}

function clearScrollbarFeedbackTimer() {
  if (!scrollbarFeedbackTimer) return
  window.clearTimeout(scrollbarFeedbackTimer)
  scrollbarFeedbackTimer = 0
}

function clearScrollPositionSaveTimer() {
  if (!scrollPositionSaveTimer) return
  window.clearTimeout(scrollPositionSaveTimer)
  scrollPositionSaveTimer = 0
}

function getChatScrollPositionStorageKey(accountId = props.selectedAccountId) {
  const normalizedAccountId = String(accountId || '').trim()
  return normalizedAccountId ? `${TELEGRAM_SCROLL_POSITION_STORAGE_PREFIX}:${normalizedAccountId}` : ''
}

function readChatScrollPosition(accountId = props.selectedAccountId) {
  const storageKey = getChatScrollPositionStorageKey(accountId)
  if (!storageKey || typeof window === 'undefined' || !window.localStorage) return null
  try {
    const parsedValue = JSON.parse(window.localStorage.getItem(storageKey) || 'null')
    if (
      !parsedValue
      || !Number.isFinite(parsedValue.scrollTop)
      || typeof parsedValue.isAtBottom !== 'boolean'
    ) return null
    return parsedValue
  } catch {
    return null
  }
}

function persistChatScrollPosition(accountId = props.selectedAccountId) {
  const viewport = scrollViewportRef.value
  const storageKey = getChatScrollPositionStorageKey(accountId)
  if (!viewport || !storageKey || typeof window === 'undefined' || !window.localStorage) return
  const maxTop = Math.max(0, viewport.scrollHeight - viewport.clientHeight)
  const distanceFromBottom = maxTop - viewport.scrollTop
  const nextPosition = {
    scrollTop: Math.round(viewport.scrollTop),
    isAtBottom: distanceFromBottom <= TELEGRAM_BOTTOM_THRESHOLD_PX,
  }
  try {
    window.localStorage.setItem(storageKey, JSON.stringify(nextPosition))
  } catch {
    // 浏览器存储不可用时只跳过本地位置记忆，不影响聊天记录浏览。
  }
}

function schedulePersistChatScrollPosition() {
  clearScrollPositionSaveTimer()
  if (page.value !== 1 || objectFilterKey.value) return
  scrollPositionSaveTimer = window.setTimeout(() => {
    scrollPositionSaveTimer = 0
    persistChatScrollPosition()
  }, TELEGRAM_SCROLL_POSITION_SAVE_MS)
}

function restoreChatScrollPosition(savedPosition) {
  const viewport = scrollViewportRef.value
  if (!viewport || !savedPosition) return false
  const maxTop = Math.max(0, viewport.scrollHeight - viewport.clientHeight)
  const nextScrollTop = savedPosition.isAtBottom
    ? maxTop
    : Math.min(maxTop, Math.max(0, savedPosition.scrollTop))
  viewport.scrollTop = nextScrollTop
  updateScrollMetrics()
  return true
}

function revealScrollbarTemporarily() {
  if (!isChatScrollable.value) return
  isScrollFeedbackActive.value = true
  clearScrollbarFeedbackTimer()
  scrollbarFeedbackTimer = window.setTimeout(() => {
    isScrollFeedbackActive.value = false
    scrollbarFeedbackTimer = 0
  }, TELEGRAM_SCROLLBAR_REVEAL_MS)
}

function setUnreadRecordIds(nextIds) {
  unreadRecordIds.value = new Set(nextIds)
}

function clearUnreadRecords() {
  if (!unreadRecordIds.value.size) return
  setUnreadRecordIds([])
}

function addUnreadRecords(recordIds) {
  const nextIds = recordIds.filter(Boolean)
  if (!nextIds.length) return
  setUnreadRecordIds([...unreadRecordIds.value, ...nextIds])
}

function syncUnreadRecordsWithCurrentRecords(nextRecords = normalizedRecords.value) {
  if (!unreadRecordIds.value.size) return
  const currentIds = new Set(nextRecords.map((record) => record.id))
  setUnreadRecordIds([...unreadRecordIds.value].filter((recordId) => currentIds.has(recordId)))
}

function markVisibleUnreadRecordsAsRead() {
  const viewport = scrollViewportRef.value
  if (!viewport || !unreadRecordIds.value.size) return
  const viewportRect = viewport.getBoundingClientRect()
  const nextUnreadIds = new Set(unreadRecordIds.value)
  Array.from(viewport.querySelectorAll('.telegram-monitor-chat-history__item')).forEach((item) => {
    const recordId = String(item.dataset.recordId || '')
    if (!nextUnreadIds.has(recordId)) return
    const itemRect = item.getBoundingClientRect()
    if (itemRect.top < viewportRect.bottom - TELEGRAM_UNREAD_VISIBILITY_OFFSET_PX) {
      nextUnreadIds.delete(recordId)
    }
  })
  if (nextUnreadIds.size !== unreadRecordIds.value.size) setUnreadRecordIds(nextUnreadIds)
}

function updateScrollMetrics() {
  const viewport = scrollViewportRef.value
  if (!viewport) return
  scrollTop.value = viewport.scrollTop
  scrollHeight.value = viewport.scrollHeight
  viewportHeight.value = viewport.clientHeight
  markVisibleUnreadRecordsAsRead()
}

function handleScrollAreaEnter() {
  isScrollAreaActive.value = true
  updateScrollMetrics()
}

function handleScrollAreaLeave() {
  isScrollAreaActive.value = false
  isScrollbarGutterActive.value = false
  isScrollFeedbackActive.value = false
  clearScrollbarFeedbackTimer()
}

function handleScrollAreaMouseMove(event) {
  const rect = event.currentTarget.getBoundingClientRect()
  const distanceFromRight = rect.right - event.clientX
  isScrollbarGutterActive.value = (
    isChatScrollable.value
    && distanceFromRight >= 0
    && distanceFromRight <= TELEGRAM_SCROLLBAR_GUTTER_HOVER_WIDTH
  )
}

function handleChatHistoryWheel() {
  isScrollAreaActive.value = true
  revealScrollbarTemporarily()
}

function handleChatHistoryScroll() {
  closeChatContextMenu()
  updateScrollMetrics()
  schedulePersistChatScrollPosition()
  if (isScrollAreaActive.value) revealScrollbarTemporarily()
}

function handleScrollbarThumbPointerMove(event) {
  const viewport = scrollViewportRef.value
  if (!isScrollbarDragging.value || !viewport) return
  const availableTrackHeight = Math.max(1, scrollbarDragTrackHeight - scrollbarDragThumbHeight)
  const nextScrollTop = scrollbarDragStartScrollTop
    + ((event.clientY - scrollbarDragStartY) / availableTrackHeight) * maxScrollTop.value
  viewport.scrollTop = Math.min(maxScrollTop.value, Math.max(0, nextScrollTop))
  updateScrollMetrics()
}

function handleScrollbarThumbPointerUp() {
  isScrollbarDragging.value = false
  window.removeEventListener('pointermove', handleScrollbarThumbPointerMove)
  window.removeEventListener('pointerup', handleScrollbarThumbPointerUp)
  document.body.style.userSelect = ''
  revealScrollbarTemporarily()
}

function handleScrollbarThumbPointerDown(event) {
  const viewport = scrollViewportRef.value
  const track = event.currentTarget?.parentElement
  if (!viewport || !track || !isChatScrollable.value) return
  isScrollbarDragging.value = true
  isScrollAreaActive.value = true
  isScrollFeedbackActive.value = true
  clearScrollbarFeedbackTimer()
  scrollbarDragStartY = event.clientY
  scrollbarDragStartScrollTop = viewport.scrollTop
  scrollbarDragTrackHeight = track.clientHeight
  scrollbarDragThumbHeight = event.currentTarget.offsetHeight
  document.body.style.userSelect = 'none'
  window.addEventListener('pointermove', handleScrollbarThumbPointerMove)
  window.addEventListener('pointerup', handleScrollbarThumbPointerUp)
}

function scrollChatHistoryToBottom(behavior = 'smooth') {
  const viewport = scrollViewportRef.value
  if (!viewport) return
  clearUnreadRecords()
  viewport.scrollTo({
    top: viewport.scrollHeight,
    behavior,
  })
  if (behavior === 'auto') nextTick(updateScrollMetrics)
}

function revokeMediaObjectUrl(cacheKey) {
  const objectUrl = mediaObjectUrlCache.get(cacheKey)
  if (objectUrl && typeof URL !== 'undefined') URL.revokeObjectURL(objectUrl)
  mediaObjectUrlCache.delete(cacheKey)
  const nextObjectUrls = { ...mediaObjectUrls.value }
  delete nextObjectUrls[cacheKey]
  mediaObjectUrls.value = nextObjectUrls
}

function revokeAllMediaObjectUrls() {
  Array.from(mediaObjectUrlCache.keys()).forEach(revokeMediaObjectUrl)
  mediaObjectUrlPending.clear()
  mediaObjectUrls.value = {}
}

function syncMediaObjectUrls(nextRecords = normalizedRecords.value) {
  const imageRecords = nextRecords.filter((record) => record.fileAvailable && record.fileIsImage && record.fileObjectKey)
  const validKeys = new Set(imageRecords.map((record) => record.fileObjectKey))
  Array.from(mediaObjectUrlCache.keys()).forEach((cacheKey) => {
    if (!validKeys.has(cacheKey)) revokeMediaObjectUrl(cacheKey)
  })
  imageRecords.forEach((record) => {
    if (mediaObjectUrlCache.has(record.fileObjectKey) || mediaObjectUrlPending.has(record.fileObjectKey)) return
    const request = fetchRecordFileBlob(record)
      .then((blob) => {
        if (!blob || typeof URL === 'undefined') return
        const objectUrl = URL.createObjectURL(blob)
        mediaObjectUrlCache.set(record.fileObjectKey, objectUrl)
        mediaObjectUrls.value = {
          ...mediaObjectUrls.value,
          [record.fileObjectKey]: objectUrl,
        }
      })
      .catch(() => {})
      .finally(() => {
        mediaObjectUrlPending.delete(record.fileObjectKey)
      })
    mediaObjectUrlPending.set(record.fileObjectKey, request)
  })
}

function buildRecordSourceKey(record, senderName) {
  const sourceTaskId = String(record.telegram_monitor_task_id || '').trim()
  const senderCardId = String(record.telegram_sender_card_id || '').trim()
  const senderId = String(record.telegram_sender_id || '').trim()
  const targetCardId = String(record.telegram_target_card_id || '').trim()
  const chatId = String(record.telegram_chat_id || '').trim()
  const senderMode = String(record.telegram_sender_match_mode || '').trim()
  const targetIdentity = targetCardId || chatId
  const senderIdentity = senderCardId || senderId || String(senderName || '').trim()
  return [sourceTaskId, senderMode, targetIdentity, senderIdentity].join('::')
}

function parseRecordTime(rawValue) {
  const date = new Date(rawValue)
  return Number.isNaN(date.getTime()) ? null : date.getTime()
}

function shouldGroupRecordWithPrevious(previousRecord, record) {
  if (!previousRecord || !record) return false
  if (previousRecord.sourceKey !== record.sourceKey) return false
  if (previousRecord.receivedAtMs === null || record.receivedAtMs === null) return false
  return Math.abs(record.receivedAtMs - previousRecord.receivedAtMs) <= TELEGRAM_BUBBLE_GROUP_WINDOW_MS
}

function getBubbleVariant(continuesFromPrev, continuesToNext) {
  if (!continuesFromPrev && !continuesToNext) return 'single'
  if (!continuesFromPrev) return 'top'
  return continuesToNext ? 'middle' : 'bottom'
}

function formatTime(rawValue) {
  const date = new Date(rawValue)
  if (Number.isNaN(date.getTime())) return String(rawValue || '')
  return new Intl.DateTimeFormat(undefined, {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

watch(() => props.selectedAccountId, () => {
  objectFilterKey.value = ''
})
watch([() => props.selectedAccountId, page, objectFilterKey, telegramRecordPageSize.size], (values, previous) => {
  clearScrollPositionSaveTimer()
  if (previous[1] === 1 && !previous[2]) persistChatScrollPosition(previous[0])
  pendingScrollRestore = true
  hoveredBubbleGroupKey.value = ''
  closeChatContextMenu()
  clearUnreadRecords()
})
watch(normalizedRecords, async (nextRecords, previousRecords = []) => {
  syncMediaObjectUrls(nextRecords)
  if (!nextRecords.length) {
    clearUnreadRecords()
    return
  }
  const navigation = pendingScrollRestore
  pendingScrollRestore = false
  const savedPosition = navigation && page.value === 1 && !objectFilterKey.value ? readChatScrollPosition() : null
  const shouldStickToBottom = !savedPosition && (isAtChatBottom.value || navigation)
  const previousIds = new Set(previousRecords.map((record) => record.id))
  const nextUnreadIds = nextRecords
    .filter((record) => !previousIds.has(record.id))
    .map((record) => record.id)
  syncUnreadRecordsWithCurrentRecords(nextRecords)
  if (!navigation && !shouldStickToBottom) addUnreadRecords(nextUnreadIds)
  await nextTick()
  if (shouldStickToBottom) {
    scrollChatHistoryToBottom('auto')
    return
  }
  if (restoreChatScrollPosition(savedPosition)) return
  updateScrollMetrics()
}, { flush: 'post' })

onMounted(() => {
  downloadedFileRecordIds.value = readDownloadedFileRecordIds()
  const initialization = refresh()
  nextTick(() => {
    updateScrollMetrics()
    window.addEventListener('resize', updateScrollMetrics)
    window.addEventListener('click', closeChatContextMenu)
    window.addEventListener('keydown', handleChatContextKeydown)
    if (typeof ResizeObserver !== 'undefined' && scrollViewportRef.value) {
      chatHistoryResizeObserver = new ResizeObserver(updateScrollMetrics)
      chatHistoryResizeObserver.observe(scrollViewportRef.value)
    }
  })
  return initialization
})

onBeforeUnmount(() => {
  if (page.value === 1 && !objectFilterKey.value) persistChatScrollPosition()
  clearScrollbarFeedbackTimer()
  clearScrollPositionSaveTimer()
  handleScrollbarThumbPointerUp()
  window.removeEventListener('resize', updateScrollMetrics)
  window.removeEventListener('click', closeChatContextMenu)
  window.removeEventListener('keydown', handleChatContextKeydown)
  if (chatHistoryResizeObserver) {
    chatHistoryResizeObserver.disconnect()
    chatHistoryResizeObserver = null
  }
  cancelAllFileDownloads()
  revokeAllMediaObjectUrls()
})

defineExpose({
  refresh: reloadChatHistory,
})
</script>

<template>
  <section
    class="trade-panel telegram-monitor-chat-history monitor-archive-record-panel"
    :data-theme="theme"
    :style="chatHistoryPanelStyle"
    @mouseenter="handleScrollAreaEnter"
    @mouseleave="handleScrollAreaLeave"
    @mousemove="handleScrollAreaMouseMove"
  >
    <div
      ref="scrollViewportRef"
      class="telegram-monitor-chat-history__viewport"
      @scroll="handleChatHistoryScroll"
      @wheel.passive="handleChatHistoryWheel"
    >
      <div class="telegram-monitor-chat-history__list">
        <article
          v-for="record in normalizedRecords"
          :key="record.id"
          :data-record-id="record.id"
          class="telegram-monitor-chat-history__item"
          :class="{
            'is-group-start': record.isGroupStart,
            'is-continued': !record.isGroupStart,
          }"
        >
          <div
            class="telegram-monitor-chat-history__avatar-slot"
            :class="{ 'has-avatar': record.showAvatar }"
          >
            <template v-if="record.showAvatar">
              <button
                v-if="record.sourceTaskId"
                type="button"
                class="telegram-monitor-chat-history__task-source monitor-history-task-link"
                :class="{
                  'is-active': hoveredBubbleGroupKey === record.bubbleGroupKey,
                  'copy-press-feedback': record.sourceTaskExists,
                }"
                :disabled="!record.sourceTaskExists"
                @click="handleTaskSourceClick(record)"
                @mouseenter="handleBubbleMouseEnter(record.bubbleGroupKey)"
                @mouseleave="handleBubbleMouseLeave(record.bubbleGroupKey)"
              >
                {{ record.sourceTaskLabel }}
              </button>
              <div
                class="telegram-monitor-chat-history__avatar"
                @contextmenu.prevent.stop="openChatContextMenu($event, record, 'avatar')"
              >
                <img v-if="record.avatarUrl" :src="record.avatarUrl" alt="" />
                <span v-else>{{ record.senderInitial }}</span>
              </div>
            </template>
          </div>
          <div class="telegram-monitor-chat-history__message">
            <div
              class="telegram-monitor-chat-history__bubble"
              :class="[
                `telegram-monitor-chat-history__bubble--${record.bubbleVariant}`,
                {
                  'has-image-media': record.fileAvailable && record.fileIsImage,
                  'has-file-media': record.fileAvailable && !record.fileIsImage,
                  'kol-jump-highlight': kolHighlight === record.id,
                },
              ]"
              @mouseenter="handleBubbleMouseEnter(record.bubbleGroupKey)"
              @mouseleave="handleBubbleMouseLeave(record.bubbleGroupKey)"
              @contextmenu.prevent.stop="openChatContextMenu($event, record, 'bubble')"
            >
              <div
                v-if="record.isGroupStart"
                class="telegram-monitor-chat-history__name"
                :class="`telegram-monitor-chat-history__name--color-${record.senderNameColorIndex}`"
              >
                {{ record.senderName }}
              </div>
              <div
                v-if="record.fileAvailable && record.fileIsImage"
                class="telegram-monitor-chat-history__image-frame"
              >
                <img
                  v-if="record.imageObjectUrl"
                  class="telegram-monitor-chat-history__image"
                  :src="record.imageObjectUrl"
                  :alt="record.fileName"
                  @load="updateScrollMetrics"
                />
                <span v-else class="telegram-monitor-chat-history__image-placeholder">
                  {{ record.fileName }}
                </span>
                <time
                  class="telegram-monitor-chat-history__time telegram-monitor-chat-history__time--media"
                  :datetime="record.receivedAtIso"
                >
                  {{ record.timeText }}
                </time>
              </div>
              <button
                v-else-if="record.fileAvailable"
                type="button"
                class="telegram-monitor-chat-history__file-card"
                :class="{
                  'is-downloaded': record.fileDownloaded,
                  'is-downloading': record.fileDownloading,
                }"
                @click.stop="handleFileBubbleClick(record)"
              >
                <span class="telegram-monitor-chat-history__file-icon" aria-hidden="true">
                  <svg
                    v-if="record.fileDownloading"
                    class="telegram-monitor-chat-history__file-progress"
                    viewBox="0 0 36 36"
                  >
                    <circle
                      class="telegram-monitor-chat-history__file-progress-ring"
                      cx="18"
                      cy="18"
                      r="16"
                      :style="record.fileDownloadRingStyle"
                    ></circle>
                  </svg>
                  <svg
                    v-if="record.fileDownloading"
                    class="telegram-monitor-chat-history__file-cancel"
                    viewBox="0 0 24 24"
                  >
                    <path d="M7 7l10 10"></path>
                    <path d="M17 7L7 17"></path>
                  </svg>
                  <svg
                    v-else-if="record.fileDownloaded"
                    class="telegram-monitor-chat-history__file-doc-icon"
                    viewBox="0 0 24 24"
                  >
                    <path
                      class="telegram-monitor-chat-history__file-doc-page"
                      d="M7.1 5.1h7.8c.4 0 .7.1 1 .4l2.6 2.6c.3.3.4.6.4 1v8.2c0 .9-.7 1.6-1.6 1.6H7.1c-.9 0-1.6-.7-1.6-1.6V6.7c0-.9.7-1.6 1.6-1.6z"
                    ></path>
                    <path
                      class="telegram-monitor-chat-history__file-doc-fold"
                      d="M15.1 6.5c.2 0 .4.1.6.2l1.7 1.7c.3.3.1.8-.3.8h-1.7c-.4 0-.7-.3-.7-.7V6.9c0-.2.2-.4.4-.4z"
                    ></path>
                  </svg>
                  <svg v-else viewBox="0 0 24 24">
                    <path d="M12 5.2v13"></path>
                    <path d="M6.4 12.6L12 18.2l5.6-5.6"></path>
                  </svg>
                </span>
                <span class="telegram-monitor-chat-history__file-meta">
                  <span class="telegram-monitor-chat-history__file-name" :title="record.fileName">
                    <template v-if="record.fileNameIsMiddleTruncated">
                      <span class="telegram-monitor-chat-history__file-name-start">{{ record.fileNameStart }}</span>
                      <span class="telegram-monitor-chat-history__file-name-ellipsis">...</span>
                      <span class="telegram-monitor-chat-history__file-name-end">{{ record.fileNameEnd }}</span>
                    </template>
                    <template v-else>
                      <span class="telegram-monitor-chat-history__file-name-full">{{ record.fileName }}</span>
                    </template>
                  </span>
                  <span class="telegram-monitor-chat-history__file-size">
                    {{ record.fileDownloading ? record.fileDownloadProgressText : record.fileSizeText }}
                  </span>
                </span>
                <time class="telegram-monitor-chat-history__file-time" :datetime="record.receivedAtIso">
                  {{ record.timeText }}
                </time>
              </button>
              <div v-else class="telegram-monitor-chat-history__content">
                <span v-if="record.text" class="telegram-monitor-chat-history__text"><span
                  v-for="(segment, index) in record.textSegments"
                  :key="index"
                  :class="{ 'is-whitelist': segment.highlighted }"
                >{{ segment.text }}</span></span>
                <span v-else class="telegram-monitor-chat-history__text telegram-monitor-chat-history__muted">
                  {{ $t('ui.app.text.telegram_monitor_history_empty_message') }}
                </span>
                <time class="telegram-monitor-chat-history__time" :datetime="record.receivedAtIso">
                  {{ record.timeText }}
                </time>
              </div>
            </div>
            <div class="telegram-record-actions">
              <span class="telegram-record-mark">
                <KolMarkButton platform="telegram" tab="history"
                  :card-id="record.telegram_sender_display_card_id" :record-id="record.id"
                  :account-id="selectedAccountId" :time="record.receivedAtIso" :body="record.text" />
              </span>
              <MonitorRecordLink platform="telegram"
                :href="getTelegramMessageLink(record.telegram_chat_id, record.telegram_message_id, record.telegram_topic_id)" />
            </div>
          </div>
        </article>
        <div v-if="!normalizedRecords.length" class="telegram-monitor-chat-history__empty">
          {{ $t(loading ? 'ui.app.text.telegram_monitor_history_loading' : failed ? 'ui.app.text.social_monitor_archive_load_failed' : 'ui.app.text.telegram_monitor_history_empty') }}
        </div>
      </div>
    </div>
    <div
      v-if="isChatScrollable"
      class="telegram-monitor-chat-history__scrollbar"
      :class="{
        'is-visible': shouldShowTelegramScrollbar,
        'is-dragging': isScrollbarDragging,
      }"
    >
      <div class="telegram-monitor-chat-history__scrollbar-track">
        <div
          class="telegram-monitor-chat-history__scrollbar-thumb"
          :style="scrollbarThumbStyle"
          @pointerdown.stop.prevent="handleScrollbarThumbPointerDown"
        ></div>
      </div>
    </div>
    <button
      v-if="shouldShowScrollBottomButton"
      type="button"
      class="telegram-monitor-chat-history__scroll-bottom"
      :aria-label="$t('ui.app.text.telegram_monitor_history_scroll_bottom')"
      :title="$t('ui.app.text.telegram_monitor_history_scroll_bottom')"
      @click="scrollChatHistoryToBottom('smooth')"
    >
      <span
        v-if="unreadBelowCount > 0"
        class="telegram-monitor-chat-history__unread-badge"
      >
        {{ formattedUnreadBelowCount }}
      </span>
      <span class="telegram-monitor-chat-history__scroll-bottom-arrow"></span>
    </button>
  </section>
  <AccountPagination
    class="monitor-archive-pagination"
    :model-value="page"
    :total-pages="totalPages"
    @update:model-value="selectPage"
  />
  <Teleport to="body">
    <div
      v-if="chatContextMenu.visible"
      class="telegram-monitor-chat-context-menu"
      :style="{ left: `${chatContextMenu.left}px`, top: `${chatContextMenu.top}px` }"
      @click.stop
      @contextmenu.prevent.stop
    >
      <template v-if="chatContextMenu.type === 'bubble'">
        <template v-if="contextMenuIsImage">
          <button type="button" class="telegram-monitor-chat-context-menu__item" @click.stop="handleCopyContextImage">
            <span class="telegram-monitor-chat-context-menu__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24">
                <rect x="8" y="7" width="10" height="12" rx="2"></rect>
                <path d="M6 15H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v1"></path>
              </svg>
            </span>
            <span>{{ $t('ui.app.text.telegram_monitor_history_menu_copy_image') }}</span>
          </button>
          <button type="button" class="telegram-monitor-chat-context-menu__item" @click.stop="handleSaveContextImage">
            <span class="telegram-monitor-chat-context-menu__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24">
                <path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"></path>
                <path d="M8 11l4 4 4-4"></path>
                <path d="M12 3v12"></path>
              </svg>
            </span>
            <span>{{ $t('ui.app.text.telegram_monitor_history_menu_save_image') }}</span>
          </button>
        </template>
        <template v-else-if="contextMenuIsFile">
          <button type="button" class="telegram-monitor-chat-context-menu__item" @click.stop="handleCopyContextFileName">
            <span class="telegram-monitor-chat-context-menu__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24">
                <rect x="8" y="7" width="10" height="12" rx="2"></rect>
                <path d="M6 15H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v1"></path>
              </svg>
            </span>
            <span>{{ $t('ui.app.text.telegram_monitor_history_menu_copy_file_name') }}</span>
          </button>
          <button
            type="button"
            class="telegram-monitor-chat-context-menu__item"
            @click.stop="handleSaveContextFile"
          >
            <span class="telegram-monitor-chat-context-menu__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24">
                <path d="M12 4v11"></path>
                <path d="M7 10l5 5 5-5"></path>
                <path d="M5 20h14"></path>
              </svg>
            </span>
            <span>
              {{ $t(contextMenuIsDownloadedFile ? 'ui.app.text.telegram_monitor_history_menu_save_file_again' : 'ui.app.text.telegram_monitor_history_menu_save_file') }}
            </span>
          </button>
        </template>
        <button v-else type="button" class="telegram-monitor-chat-context-menu__item" @click.stop="handleCopyContextRecord">
          <span class="telegram-monitor-chat-context-menu__icon" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <rect x="8" y="7" width="10" height="12" rx="2"></rect>
              <path d="M6 15H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v1"></path>
            </svg>
          </span>
          <span>{{ $t('ui.app.text.telegram_monitor_history_menu_copy_text') }}</span>
        </button>
        <button type="button" class="telegram-monitor-chat-context-menu__item" @click.stop="handleDeleteContextRecord">
          <span class="telegram-monitor-chat-context-menu__icon" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <path d="M3 6h18"></path>
              <path d="M8 6V4h8v2"></path>
              <path d="M6 6l1 15h10l1-15"></path>
              <path d="M10 11v6M14 11v6"></path>
            </svg>
          </span>
          <span>{{ $t('ui.app.text.telegram_monitor_history_menu_delete_message') }}</span>
        </button>
        <button type="button" class="telegram-monitor-chat-context-menu__item" @click.stop="handleDeleteContextObject">
          <span class="telegram-monitor-chat-context-menu__icon" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <path d="M3 6h18"></path>
              <path d="M8 6V4h8v2"></path>
              <path d="M6 6l1 15h10l1-15"></path>
              <path d="M9 10l6 6M15 10l-6 6"></path>
            </svg>
          </span>
          <span>{{ $t('ui.app.text.telegram_monitor_history_menu_delete_object_param0', { p0: contextMenuObjectName }) }}</span>
        </button>
      </template>
      <template v-else>
        <button
          type="button"
          class="telegram-monitor-chat-context-menu__item"
          :disabled="!contextMenuCanLocateCard"
          @click.stop="handleLocateContextCard"
        >
          <span class="telegram-monitor-chat-context-menu__icon" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <circle cx="12" cy="8" r="4"></circle>
              <path d="M4 21a8 8 0 0 1 16 0"></path>
            </svg>
          </span>
          <span>{{ $t('ui.app.text.telegram_monitor_history_menu_view_card_param0', { p0: contextMenuObjectName }) }}</span>
        </button>
        <button type="button" class="telegram-monitor-chat-context-menu__item" @click.stop="handleToggleContextObjectFilter">
          <span class="telegram-monitor-chat-context-menu__icon" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <path d="M4 5h16l-6 7v5l-4 2v-7z"></path>
            </svg>
          </span>
          <span v-if="isContextMenuObjectFiltered">
            {{ $t('ui.app.text.telegram_monitor_history_menu_cancel_only_object_param0', { p0: contextMenuObjectName }) }}
          </span>
          <span v-else>
            {{ $t('ui.app.text.telegram_monitor_history_menu_only_object_param0', { p0: contextMenuObjectName }) }}
          </span>
        </button>
        <button type="button" class="telegram-monitor-chat-context-menu__item" @click.stop="handleDeleteContextObject">
          <span class="telegram-monitor-chat-context-menu__icon" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <path d="M3 6h18"></path>
              <path d="M8 6V4h8v2"></path>
              <path d="M6 6l1 15h10l1-15"></path>
              <path d="M9 10l6 6M15 10l-6 6"></path>
            </svg>
          </span>
          <span>{{ $t('ui.app.text.telegram_monitor_history_menu_delete_object_param0', { p0: contextMenuObjectName }) }}</span>
        </button>
      </template>
    </div>
  </Teleport>
</template>

<style scoped>
.telegram-monitor-chat-history {
  --telegram-chat-bubble-bg: #fff;
  --telegram-chat-bubble-text: #111827;
  --telegram-chat-muted-text: #6b7280;
  --telegram-chat-file-name-color: #050505;
  --telegram-chat-name-color: #1d83d4;
  --telegram-chat-time-color: #a0acb6;
  --telegram-chat-source-color: rgba(75, 85, 99, 0.46);
  --telegram-chat-avatar-size: 30px;
  --telegram-chat-avatar-slot-width: 44px;
  --telegram-chat-scrollbar-width: 6px;
  --telegram-chat-scrollbar-right-gap: 3px;
  /*
     精调版 TG 气泡尾部遮罩：
     - C0.3 18 0.3 17.4 1 17：创造了一个极小、极紧凑的下边缘转折点。
     - C3.2 16.2 6.8 10 7.5 0：控制点 3.2 16.2 强行压低了曲线出射角（仅约 20° 夹角），
       让尖端极具刺穿感，同时中后段（6.8 10）深凹下去，保证了外侧弧线的饱满圆润。
  */
  --telegram-chat-tail-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'%3E%3Cpath d='M18 0V18H1C0.3 18 0.3 17.4 1 17C3.2 16.2 6.8 10 7.5 0H18Z' fill='black'/%3E%3C/svg%3E");
  display: flex;
  flex-direction: column;
  order: 2;
  position: relative;
  height: clamp(420px, calc(100vh - 238px), 680px);
  min-height: 420px;
  padding: 0;
  overflow: hidden;
  background-color: #7fb78f;
  background-position: center;
  background-size: cover;
}

.telegram-monitor-chat-history:is([data-theme='dark'], [data-theme='hyperliquid']) {
  --telegram-chat-bubble-bg: #2a2f33;
  --telegram-chat-bubble-text: var(--text-primary);
  --telegram-chat-muted-text: #a0acb6;
  --telegram-chat-file-name-color: var(--text-primary);
  --telegram-chat-source-color: #a0acb6;
  background-color: #18191d;
}

.telegram-monitor-chat-history__viewport {
  flex: 1 1 auto;
  min-height: 0;
  padding: 16px 24px 18px 8px;
  overflow-x: hidden;
  overflow-y: auto;
  scrollbar-width: none;
}

.telegram-monitor-chat-history__viewport::-webkit-scrollbar {
  width: 0;
  height: 0;
}

.telegram-monitor-chat-history__list {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  width: 100%;
  min-height: 100%;
}

.telegram-monitor-chat-history__item {
  display: flex;
  align-items: flex-end;
  gap: 6px;
  width: 100%;
  margin-top: 1px;
}

.telegram-monitor-chat-history__item.is-group-start {
  margin-top: 6px;
}

.telegram-monitor-chat-history__item:first-child {
  margin-top: 0;
}

.telegram-monitor-chat-history__item.is-continued {
  margin-top: 1.2px;
}

.telegram-monitor-chat-history__avatar-slot {
  position: relative;
  width: var(--telegram-chat-avatar-slot-width);
  min-width: var(--telegram-chat-avatar-slot-width);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  align-self: flex-end;
}

.telegram-monitor-chat-history__avatar-slot.has-avatar {
  min-height: var(--telegram-chat-avatar-size);
}

.telegram-monitor-chat-history__task-source {
  position: absolute;
  inset-inline: 0;
  bottom: calc(var(--telegram-chat-avatar-size) + 3px);
  width: 100%;
  max-width: var(--telegram-chat-avatar-slot-width);
  color: var(--telegram-chat-source-color);
  font-family: inherit;
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0;
  line-height: 1.1;
  text-align: center;
  text-shadow: 0 1px 1px rgba(255, 255, 255, 0.55);
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-word;
  appearance: none;
  padding: 0;
  border: 0;
  background: transparent;
  cursor: pointer;
}

.telegram-monitor-chat-history__avatar {
  width: var(--telegram-chat-avatar-size);
  height: var(--telegram-chat-avatar-size);
  flex: 0 0 var(--telegram-chat-avatar-size);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.66);
  border-radius: 50%;
  background:
    linear-gradient(135deg, rgba(38, 142, 210, 0.96), rgba(44, 183, 134, 0.9));
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.26);
  color: #fff;
  font-size: 11px;
  font-weight: 800;
  line-height: 1;
  cursor: default;
}

.telegram-monitor-chat-history__avatar img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.telegram-monitor-chat-history__message {
  display: flex;
  flex: 1 1 0;
  min-width: 0;
  align-items: center;
  column-gap: 8px;
}

.telegram-record-actions {
  --monitor-record-action-width: 24px;
  --monitor-record-action-height: 24px;
  --monitor-record-icon-size: 17px;
  display: flex;
  align-items: center;
  gap: 9.5px;
  flex: none;
  margin-inline-start: auto;
}

.telegram-record-mark { display: inline-flex; }
.telegram-record-mark:empty { display: none; }

.telegram-monitor-chat-history[data-theme='light'] .telegram-record-actions {
  --monitor-record-ink: #234537;
  --monitor-record-hover-ink: #102e22;
  --monitor-record-hover-bg: transparent;
}

.telegram-monitor-chat-history__bubble {
  position: relative;
  display: inline-flex;
  flex-direction: column;
  width: fit-content;
  min-width: 66px;
  max-width: min(650px, 100%);
  padding: 5px 8px 3px;
  background: var(--telegram-chat-bubble-bg);
  box-shadow:
    0 1px 1px rgba(0, 0, 0, 0.16),
    0 0 0 0.5px rgba(0, 0, 0, 0.035);
  color: var(--telegram-chat-bubble-text);
  isolation: isolate;
}

.telegram-monitor-chat-history__bubble.has-image-media,
.telegram-monitor-chat-history__bubble.has-file-media {
  padding: 0;
}

.telegram-monitor-chat-history__bubble.has-image-media {
  min-width: 148px;
  overflow: visible;
}

.telegram-monitor-chat-history__bubble.has-file-media {
  min-width: min(338px, 100%);
}

.telegram-monitor-chat-history__bubble--single {
  border-radius: 12px 12px 12px 4px;
}

.telegram-monitor-chat-history__bubble--top {
  border-radius: 12px 12px 12px 5px;
}

.telegram-monitor-chat-history__bubble--middle {
  border-radius: 5px 12px 12px 5px;
}

.telegram-monitor-chat-history__bubble--bottom {
  border-radius: 5px 12px 12px 4px;
}

.telegram-monitor-chat-history__bubble--single::before,
.telegram-monitor-chat-history__bubble--bottom::before {
  content: '';
  position: absolute;
  left: -7px;
  bottom: 0;
  z-index: -1;
  width: 18px;
  height: 18px;
  background: var(--telegram-chat-bubble-bg);
  -webkit-mask-image: var(--telegram-chat-tail-mask);
  mask-image: var(--telegram-chat-tail-mask);
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-size: 100% 100%;
  mask-size: 100% 100%;
  filter: drop-shadow(-0.5px 1px 0.5px rgba(0, 0, 0, 0.12));
}

.telegram-monitor-chat-history__item.is-continued .telegram-monitor-chat-history__bubble.has-image-media::before {
  display: none;
}

.telegram-monitor-chat-history__bubble.kol-jump-highlight,
.telegram-monitor-chat-history__message:has(> .telegram-record-actions > .telegram-record-mark:hover) > .telegram-monitor-chat-history__bubble {
  outline: none;
  box-shadow: none;
  /* 按气泡和尖角合成后的形状描边，交接处不会产生接缝。 */
  filter:
    drop-shadow(-2px 0 0 var(--accent-gold))
    drop-shadow(2px 0 0 var(--accent-gold))
    drop-shadow(0 -2px 0 var(--accent-gold))
    drop-shadow(0 2px 0 var(--accent-gold))
    drop-shadow(0 0 6px color-mix(in srgb, var(--accent-gold) 70%, transparent));
}

.telegram-monitor-chat-history__name {
  max-width: 100%;
  margin-bottom: 2px;
  padding-top: 3px;
  overflow: hidden;
  color: var(--telegram-chat-name-color);
  font-size: 11.5px;
  font-weight: 700;
  line-height: 1.22;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.telegram-monitor-chat-history__bubble.has-image-media .telegram-monitor-chat-history__name,
.telegram-monitor-chat-history__bubble.has-file-media .telegram-monitor-chat-history__name {
  padding: 8px 8px 3px;
  margin-bottom: 0;
}

.telegram-monitor-chat-history__name--color-0 {
  color: #2e96d2;
}

.telegram-monitor-chat-history__name--color-1 {
  color: #61b542;
}

.telegram-monitor-chat-history__name--color-2 {
  color: #d37632;
}

.telegram-monitor-chat-history__name--color-3 {
  color: #c65148;
}

.telegram-monitor-chat-history__name--color-4 {
  color: #9157da;
}

.telegram-monitor-chat-history__name--color-5 {
  color: #3fa1b5;
}

.telegram-monitor-chat-history__name--color-6 {
  color: #d25381;
}

.telegram-monitor-chat-history__content {
  display: flow-root;
  color: var(--telegram-chat-bubble-text);
  font-size: 0;
  line-height: 1.3;
  padding-bottom: 1px;
}

.telegram-monitor-chat-history__text {
  color: var(--telegram-chat-bubble-text);
  white-space: pre-wrap;
  word-break: break-word;
  overflow-wrap: anywhere;
  font-size: 11.5px;
  line-height: 1.3;
}

.telegram-monitor-chat-history__text .is-whitelist {
  color: var(--accent-gold);
}

.telegram-monitor-chat-history__muted {
  color: var(--telegram-chat-muted-text);
}

.telegram-monitor-chat-history__time {
  float: right;
  margin-left: 8px;
  margin-top: 8.9px;
  color: var(--telegram-chat-time-color);
  font-size: 10px;
  font-weight: 500;
  line-height: 1.1;
  white-space: nowrap;
}

.telegram-monitor-chat-history__time--media {
  position: absolute;
  right: 6px;
  bottom: 5px;
  float: none;
  padding: 2px 6px;
  margin: 0;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.62);
  color: #fff;
  font-size: 9.5px;
  line-height: 1.1;
  text-shadow: none;
}

.telegram-monitor-chat-history__image-frame {
  position: relative;
  max-width: min(454px, calc(100vw - 128px));
  width: fit-content;
  overflow: hidden;
  border-radius: inherit;
  background: #111;
}

.telegram-monitor-chat-history__item.is-group-start .telegram-monitor-chat-history__bubble.has-image-media .telegram-monitor-chat-history__image-frame {
  border-top-left-radius: 0;
  border-top-right-radius: 0;
}

.telegram-monitor-chat-history__image {
  width: auto;
  max-width: min(454px, calc(100vw - 128px));
  max-height: 520px;
  display: block;
  object-fit: contain;
}

.telegram-monitor-chat-history__image-placeholder {
  min-width: 180px;
  min-height: 120px;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  color: rgba(255, 255, 255, 0.72);
  font-size: 11px;
  line-height: 1.3;
  text-align: center;
  overflow-wrap: anywhere;
}

.telegram-monitor-chat-history__file-card {
  width: min(338px, calc(100vw - 128px));
  max-width: 100%;
  min-height: 58px;
  display: grid;
  grid-template-columns: 46px minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px;
  padding: 8px 10px 8px 9px;
  border: 0;
  border-radius: inherit;
  background: transparent;
  color: var(--telegram-chat-bubble-text);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
}

.telegram-monitor-chat-history__item.is-group-start .telegram-monitor-chat-history__bubble.has-file-media .telegram-monitor-chat-history__file-card {
  border-top-left-radius: 0;
  border-top-right-radius: 0;
}

.telegram-monitor-chat-history__file-card:hover .telegram-monitor-chat-history__file-icon {
  background: #32a7e2;
}

.telegram-monitor-chat-history__file-icon {
  position: relative;
  width: 44px;
  height: 44px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: #42aee8;
  color: #fff;
  transition: background-color 0.14s ease;
}

.telegram-monitor-chat-history__file-card.is-downloading .telegram-monitor-chat-history__file-icon {
  background: #42aee8;
}

.telegram-monitor-chat-history__file-icon svg {
  width: 27px;
  height: 27px;
  display: block;
  fill: none;
  stroke: currentColor;
  stroke-width: 2.4;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.telegram-monitor-chat-history__file-progress {
  position: absolute;
  inset: 3px;
  width: 38px !important;
  height: 38px !important;
  animation: telegram-monitor-file-progress-spin 0.9s linear infinite;
}

.telegram-monitor-chat-history__file-progress-ring {
  fill: none;
  stroke: #fff;
  stroke-width: 2.6;
  stroke-linecap: round;
  stroke-dashoffset: 0;
  transform: rotate(-90deg);
  transform-origin: center;
}

.telegram-monitor-chat-history__file-cancel {
  position: relative;
  z-index: 1;
  width: 24px !important;
  height: 24px !important;
  stroke-width: 2.5 !important;
}

.telegram-monitor-chat-history__file-doc-icon {
  width: 31px !important;
  height: 31px !important;
  stroke-width: 0 !important;
}

.telegram-monitor-chat-history__file-doc-page {
  fill: #fff;
}

.telegram-monitor-chat-history__file-doc-fold {
  fill: #42aee8;
}

.telegram-monitor-chat-history__file-meta {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
  justify-content: center;
}

.telegram-monitor-chat-history__file-name {
  min-width: 0;
  display: flex;
  align-items: baseline;
  overflow: hidden;
  color: var(--telegram-chat-file-name-color);
  font-size: 13px;
  font-weight: 700;
  line-height: 1.1;
  text-overflow: ellipsis;
  white-space: nowrap;
  transform: translateY(-1px);
}

.telegram-monitor-chat-history__file-name-start,
.telegram-monitor-chat-history__file-name-full {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.telegram-monitor-chat-history__file-name-start {
  flex: 1 1 auto;
}

.telegram-monitor-chat-history__file-name-full {
  display: block;
  max-width: 100%;
}

.telegram-monitor-chat-history__file-name-ellipsis,
.telegram-monitor-chat-history__file-name-end {
  flex: 0 0 auto;
}

.telegram-monitor-chat-history__file-size {
  color: #9ca3af;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.15;
  transform: translateY(1px);
}

.telegram-monitor-chat-history__file-time {
  align-self: end;
  color: var(--telegram-chat-time-color);
  font-size: 10px;
  font-weight: 500;
  line-height: 1.1;
  white-space: nowrap;
}

@keyframes telegram-monitor-file-progress-spin {
  from {
    transform: rotate(0deg);
  }

  to {
    transform: rotate(360deg);
  }
}

.telegram-monitor-chat-history__scrollbar {
  position: absolute;
  top: 6px;
  right: var(--telegram-chat-scrollbar-right-gap);
  bottom: 6px;
  z-index: 4;
  width: var(--telegram-chat-scrollbar-width);
  opacity: 0;
  pointer-events: none;
  cursor: default;
  transition: opacity 0.12s ease;
}

.telegram-monitor-chat-history__scrollbar.is-visible {
  opacity: 1;
  pointer-events: auto;
}

.telegram-monitor-chat-history__scrollbar-track {
  width: 100%;
  height: 100%;
  border-radius: 999px;
  background: rgba(88, 110, 78, 0.16);
  cursor: default;
}

.telegram-monitor-chat-history__scrollbar-thumb {
  width: 100%;
  min-height: 32px;
  border-radius: 999px;
  background: rgba(92, 105, 88, 0.42);
  cursor: default;
}

.telegram-monitor-chat-history__scrollbar.is-dragging .telegram-monitor-chat-history__scrollbar-thumb {
  background: rgba(86, 96, 82, 0.5);
}

.telegram-monitor-chat-history__scroll-bottom {
  position: absolute;
  right: 20px;
  bottom: 18px;
  z-index: 5;
  width: 40px;
  height: 40px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: 50%;
  background: #fff;
  box-shadow:
    0 1px 2px rgba(0, 0, 0, 0.13),
    0 2px 5px rgba(0, 0, 0, 0.08),
    0 0 0 1px rgba(0, 0, 0, 0.035),
    inset 0 1px 0 rgba(255, 255, 255, 0.82);
  cursor: pointer;
  transition:
    background-color 0.16s ease,
    box-shadow 0.16s ease,
    transform 0.16s ease;
}

.telegram-monitor-chat-history__scroll-bottom:hover {
  background: #fff;
  box-shadow:
    0 1px 3px rgba(0, 0, 0, 0.15),
    0 3px 8px rgba(0, 0, 0, 0.1),
    0 0 0 1px rgba(0, 0, 0, 0.04),
    inset 0 1px 0 rgba(255, 255, 255, 0.84);
}

.telegram-monitor-chat-history__scroll-bottom:active {
  transform: scale(0.97);
}

.telegram-monitor-chat-history__scroll-bottom-arrow {
  width: 22px;
  height: 22px;
  display: block;
  background: center / 22px 22px no-repeat url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M3.2 8.2L12 16L20.8 8.2' fill='none' stroke='%239aa3aa' stroke-width='2.3' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  transform: translateY(2px);
}

.telegram-monitor-chat-history__unread-badge {
  position: absolute;
  left: 50%;
  bottom: calc(100% - 7px);
  min-width: 34px;
  max-width: 62px;
  height: 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0 8px;
  overflow: hidden;
  border-radius: 999px;
  background: #40a7e3;
  color: #fff;
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  text-overflow: ellipsis;
  white-space: nowrap;
  transform: translateX(-50%);
}

.telegram-monitor-chat-history__empty {
  align-self: center;
  margin: 72px auto 0;
  padding: 6px 12px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.82);
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.14);
  color: #65717b;
  font-size: 12px;
  font-weight: 600;
  text-align: center;
}

.telegram-monitor-chat-context-menu {
  position: fixed;
  z-index: 3200;
  min-width: 200px;
  padding: 4px 0;
  border: 1px solid #fff;
  border-radius: 8px;
  background: #fff;
  box-shadow:
    0 10px 24px rgba(0, 0, 0, 0.24),
    0 2px 6px rgba(0, 0, 0, 0.16);
  color: #111;
  overflow: hidden;
}

.telegram-monitor-chat-context-menu__item {
  width: 100%;
  min-height: 28px;
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 4px 11px;
  border: 0;
  background: transparent;
  color: #111;
  font-family: inherit;
  font-size: 11.5px;
  font-weight: 500;
  line-height: 1.2;
  text-align: left;
  cursor: pointer;
  transition:
    background-color 0.14s ease,
    box-shadow 0.14s ease,
    color 0.14s ease;
}

.telegram-monitor-chat-context-menu__item:hover:not(:disabled) {
  background: #f1f1f1;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.95),
    inset 0 -1px 0 rgba(0, 0, 0, 0.08);
}

.telegram-monitor-chat-context-menu__item:disabled {
  opacity: 0.48;
  cursor: not-allowed;
}

.telegram-monitor-chat-context-menu__icon {
  width: 14.5px;
  height: 14.5px;
  flex: 0 0 14.5px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #111;
}

.telegram-monitor-chat-context-menu__icon svg {
  width: 14.5px;
  height: 14.5px;
  display: block;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.telegram-monitor-chat-context-menu__item span:last-child {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 720px) {
  .telegram-monitor-chat-history {
    --telegram-chat-avatar-slot-width: 38px;
    --telegram-chat-avatar-size: 28px;
    height: clamp(360px, calc(100vh - 208px), 620px);
  }

  .telegram-monitor-chat-history__viewport {
    padding: 14px 18px 16px 5px;
  }

  .telegram-monitor-chat-history__image-frame,
  .telegram-monitor-chat-history__image {
    max-width: calc(100vw - 86px);
  }

  .telegram-monitor-chat-history__file-card {
    width: calc(100vw - 86px);
    min-width: 0;
  }

  .telegram-monitor-chat-history__scroll-bottom {
    right: 14px;
    bottom: 14px;
    width: 38px;
    height: 38px;
  }
}
</style>
