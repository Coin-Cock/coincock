<script setup>
import DockedPageMenu from '@/components/sidebar/DockedPageMenu.vue'
import { useHotkeyPageTarget } from '@/components/hotkeys/hotkeyPages'
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import TelegramMonitorAccountSelector from '@/components/telegramMonitor/TelegramMonitorAccountSelector.vue'
import TelegramMonitorCardsPanel from '@/components/telegramMonitor/TelegramMonitorCardsPanel.vue'
import TelegramMonitorChatHistoryView from '@/components/telegramMonitor/TelegramMonitorChatHistoryView.vue'
import TelegramMonitorObjectCaptureView from '@/components/telegramMonitor/TelegramMonitorObjectCaptureView.vue'
import TelegramMonitorStatusCard from '@/components/telegramMonitor/TelegramMonitorStatusCard.vue'
import TelegramMonitorTaskConfigView from '@/components/telegramMonitor/TelegramMonitorTaskConfigView.vue'
import DiscordMonitorView from '@/components/discordMonitor/DiscordMonitorView.vue'
import TwitterMonitorView from '@/components/twitterMonitor/TwitterMonitorView.vue'
import UnderConstructionPage from '@/components/shared/UnderConstructionPage.vue'
import {
  TWITTER_PAGES_AVAILABLE,
  DISCORD_PAGES_AVAILABLE,
} from '@/constants/socialMediaFeatureAvailability'
import { fetchTelegramAccounts } from '@/components/account/socialAccounts/telegramAccountService'
import { getMonitorCredentialErrorMessage } from '@/components/account/socialAccounts/monitorCredentialErrors'
import {
  createTelegramMonitorCard,
  deleteTelegramMonitorCardAvatar,
  deleteTelegramMonitorCard,
  downloadTelegramMonitorCardAvatar,
  fetchTelegramMonitorCards,
  getTelegramMonitorCardAvatarObjectUrl,
  pruneTelegramMonitorAvatarObjectUrlCache,
  revokeAllTelegramMonitorAvatarObjectUrls,
  updateTelegramMonitorCard,
  uploadTelegramMonitorCardAvatar,
} from '@/components/telegramMonitor/telegramMonitorCaptureService'
import {
  clearTelegramMonitorChatRecords,
  fetchTelegramMonitorChatRecordSettings,
  fetchTelegramMonitorTasks,
  saveTelegramMonitorChatRecordSettings,
} from '@/components/telegramMonitor/telegramMonitorTaskService'
import { useSidebarNavigation } from '@/composables/app/useSidebarNavigation'
import { useTelegramMonitorLogSettings } from '@/composables/app/useTelegramMonitorLogSettings'
import { useTelegramMonitorRuntimeSettings } from '@/composables/app/useTelegramMonitorRuntimeSettings'
import {
  ACCOUNT_MANAGEMENT_SECTION_ID_SOCIAL_MEDIA,
  setPendingAccountManagementSection,
} from '@/constants/account/accountManagementSections'

const TELEGRAM_MONITOR_SELECTED_ACCOUNT_STORAGE_KEY = 'trade_telegram_monitor_selected_account'
const TELEGRAM_MONITOR_ACTIVE_TAB_STORAGE_KEY = 'trade_telegram_monitor_active_tab'
const SOCIAL_MEDIA_MONITOR_PLATFORM_STORAGE_KEY = 'trade_social_media_monitor_platform'
const SOCIAL_MEDIA_MONITOR_PLATFORM_TELEGRAM = 'telegram'
const SOCIAL_MEDIA_MONITOR_PLATFORM_TWITTER = 'twitter'
const SOCIAL_MEDIA_MONITOR_PLATFORM_DISCORD = 'discord'
const TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX = 10000
const TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX_TEXT = String(TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX)
const TELEGRAM_MONITOR_CHAT_STORAGE_WARNING_BYTES = 128 * 1024 * 1024
const TELEGRAM_MONITOR_TABS = Object.freeze([
  {
    id: 'capture',
    labelKey: 'ui.app.text.telegram_monitor_tab_capture',
  },
  {
    id: 'tasks',
    labelKey: 'ui.app.text.telegram_monitor_tab_tasks',
  },
  {
    id: 'history',
    labelKey: 'ui.app.text.telegram_monitor_tab_history',
  },
])

const SOCIAL_MEDIA_MONITOR_PLATFORM_TABS = Object.freeze([
  {
    id: SOCIAL_MEDIA_MONITOR_PLATFORM_TWITTER,
    labelKey: 'ui.app.text.social_media_monitor_platform_twitter',
  },
  {
    id: SOCIAL_MEDIA_MONITOR_PLATFORM_DISCORD,
    labelKey: 'ui.app.text.discord_monitor_platform_tab',
  },
  {
    id: SOCIAL_MEDIA_MONITOR_PLATFORM_TELEGRAM,
    labelKey: 'ui.app.text.social_media_monitor_platform_telegram',
  },
])

const { selectNav } = useSidebarNavigation()
const {
  telegramMonitorEnabled,
  telegramMonitorRunning,
  telegramMonitorRuntimeLoading,
  ensureTelegramMonitorRuntimeLoaded,
  setTelegramMonitorEnabled,
} = useTelegramMonitorRuntimeSettings()
const { ensureTelegramMonitorLogSettingsLoaded } = useTelegramMonitorLogSettings()

const telegramAccounts = ref([])
const telegramAccountRows = ref([])
const telegramCards = ref({ groups: [], channels: [], privateChats: [], bots: [] })
const telegramCardInUseIds = ref([])
const telegramAvatarUrls = ref({})
const selectedTelegramAccountId = ref('')
const activeTabId = ref('capture')
const pageLoading = ref(false)
const telegramMonitorPageDataLoaded = ref(false)
const serviceStarting = ref(false)
const chatHistoryLoading = ref(false)
const chatRecordSettingsLoading = ref(false)
const chatRecordSettingsSaving = ref(false)
const chatRecordClearing = ref(false)
const chatRecordMaxDraft = ref('')
const savedChatRecordMaxValue = ref(TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX)
const chatRecordStorageUsage = ref({ recordBytes: 0, mediaBytes: 0, totalBytes: 0 })
const captureViewRef = ref(null)
const taskConfigViewRef = ref(null)
const chatHistoryViewRef = ref(null)
const cardsPanelRef = ref(null)
const downloadingAvatarCardIds = ref([])
const activeMonitorPlatformId = ref(SOCIAL_MEDIA_MONITOR_PLATFORM_TWITTER)
let pageDataLoadSeq = 0
let avatarUrlLoadSeq = 0
let optimisticTelegramMonitorCardSeq = 0

const authorizedTelegramAccounts = computed(() =>
  telegramAccounts.value.filter((account) => account.authorized),
)

const hasAuthorizedTelegramAccounts = computed(() => authorizedTelegramAccounts.value.length > 0)
const telegramMonitorPageDataReady = computed(
  () =>
    telegramMonitorEnabled.value &&
    telegramMonitorRunning.value &&
    !telegramMonitorRuntimeLoading.value,
)
const canSaveChatRecordMax = computed(() => (
  !chatRecordSettingsLoading.value
  && !chatRecordSettingsSaving.value
  && Number(chatRecordMaxDraft.value || TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX) !== savedChatRecordMaxValue.value
))
const chatRecordStorageBytes = computed(() => Number(chatRecordStorageUsage.value?.totalBytes || 0))
const formattedChatRecordStorageUsage = computed(() => formatStorageSize(chatRecordStorageBytes.value))
const isChatRecordStorageWarning = computed(() => chatRecordStorageBytes.value > TELEGRAM_MONITOR_CHAT_STORAGE_WARNING_BYTES)
const isTelegramMonitorPlatform = computed(
  () => activeMonitorPlatformId.value === SOCIAL_MEDIA_MONITOR_PLATFORM_TELEGRAM,
)
const isTwitterMonitorPlatform = computed(
  () => activeMonitorPlatformId.value === SOCIAL_MEDIA_MONITOR_PLATFORM_TWITTER,
)
const isDiscordMonitorPlatform = computed(
  () => activeMonitorPlatformId.value === SOCIAL_MEDIA_MONITOR_PLATFORM_DISCORD,
)

const flattenTelegramMonitorCards = (cardsSnapshot) => [
  ...(Array.isArray(cardsSnapshot?.groups) ? cardsSnapshot.groups : []),
  ...(Array.isArray(cardsSnapshot?.channels) ? cardsSnapshot.channels : []),
  ...(Array.isArray(cardsSnapshot?.privateChats) ? cardsSnapshot.privateChats : []),
  ...(Array.isArray(cardsSnapshot?.bots) ? cardsSnapshot.bots : []),
]

const getTelegramMonitorCardId = (card) => String(card?.telegram_card_id || '').trim()
const collectTelegramMonitorCardInUseIds = (tasksSnapshot) => {
  const nextIds = new Set()
  const tasks = Array.isArray(tasksSnapshot?.tasks) ? tasksSnapshot.tasks : []
  tasks.forEach((task) => {
    const targetCardId = String(task?.telegram_target_card_id || '').trim()
    const senderCardId = String(task?.telegram_sender_card_id || '').trim()
    if (targetCardId) nextIds.add(targetCardId)
    if (senderCardId) nextIds.add(senderCardId)
  })
  return [...nextIds]
}
const getTelegramMonitorCardSectionKey = (cardType) => {
  const normalizedCardType = String(cardType || '').trim().toLowerCase()
  if (normalizedCardType === 'group' || normalizedCardType === 'groups') return 'groups'
  if (normalizedCardType === 'channel' || normalizedCardType === 'channels') return 'channels'
  return 'privateChats'
}
const getTelegramMonitorCardTypeFromCard = (card) =>
  String(card?.telegram_card_type || card?.telegramCardType || '').trim().toLowerCase()
const getTelegramMonitorSourceOfficialIdField = (cardType) => {
  const normalizedCardType = String(cardType || '').trim().toLowerCase()
  if (normalizedCardType === 'channel') return 'channel_id'
  if (normalizedCardType === 'group') return 'chat_id'
  return 'user_id'
}
const getTelegramMonitorSourceOfficialId = (cardType, source) => {
  const field = getTelegramMonitorSourceOfficialIdField(cardType)
  return source?.[field] ?? source?.telegram_peer_id ?? source?.peer_id ?? ''
}
const getTelegramMonitorSourceName = (source, officialId) =>
  String(source?.name || source?.title || officialId || '').trim()

const buildOptimisticTelegramMonitorCard = ({ cardType, telegramAccountId, source }) => {
  const officialIdField = getTelegramMonitorSourceOfficialIdField(cardType)
  const officialId = getTelegramMonitorSourceOfficialId(cardType, source)
  const objectName = getTelegramMonitorSourceName(source, officialId)
  return {
    telegram_card_id: `telegram_monitor_card_pending_${Date.now()}_${++optimisticTelegramMonitorCardSeq}`,
    telegram_account_id: telegramAccountId,
    telegram_card_type: String(cardType || '').trim().toLowerCase(),
    telegram_card_nickname: objectName,
    telegram_object_name: objectName,
    telegram_official_id_field: officialIdField,
    telegram_official_id: String(officialId || '').trim(),
    telegram_is_bot: Boolean(source?.bot),
    telegram_topics: [],
    _is_frontend_optimistic_card: true,
  }
}

const removeTelegramMonitorCardByIds = (cardsSnapshot, cardIds) => {
  const targetIds = new Set(Array.from(cardIds).map((item) => String(item || '').trim()).filter(Boolean))
  const removeFromSection = (items) =>
    (Array.isArray(items) ? items : []).filter((card) => !targetIds.has(getTelegramMonitorCardId(card)))
  return {
    groups: removeFromSection(cardsSnapshot.groups),
    channels: removeFromSection(cardsSnapshot.channels),
    privateChats: removeFromSection(cardsSnapshot.privateChats),
    bots: removeFromSection(cardsSnapshot.bots),
  }
}

const insertTelegramMonitorCardAtSectionEnd = (card, sectionKey) => {
  const cardId = getTelegramMonitorCardId(card)
  const nextCards = removeTelegramMonitorCardByIds(telegramCards.value, [cardId])
  telegramCards.value = {
    ...nextCards,
    [sectionKey]: [...(nextCards[sectionKey] || []), card],
  }
}

const replaceOptimisticTelegramMonitorCard = ({ tempCardId, card, sectionKey }) => {
  const realCardId = getTelegramMonitorCardId(card)
  if (!realCardId) return
  const realSectionKey = getTelegramMonitorCardSectionKey(getTelegramMonitorCardTypeFromCard(card) || sectionKey)
  const currentSectionCards = Array.isArray(telegramCards.value[sectionKey]) ? telegramCards.value[sectionKey] : []
  const tempIndex = currentSectionCards.findIndex((item) => getTelegramMonitorCardId(item) === tempCardId)
  const nextCards = removeTelegramMonitorCardByIds(telegramCards.value, [tempCardId, realCardId])
  const targetCards = nextCards[realSectionKey] || []
  const insertIndex =
    realSectionKey === sectionKey && tempIndex >= 0 ? Math.min(tempIndex, targetCards.length) : targetCards.length
  telegramCards.value = {
    ...nextCards,
    [realSectionKey]: [
      ...targetCards.slice(0, insertIndex),
      card,
      ...targetCards.slice(insertIndex),
    ],
  }
}

const removeOptimisticTelegramMonitorCard = (tempCardId) => {
  telegramCards.value = removeTelegramMonitorCardByIds(telegramCards.value, [tempCardId])
}

const refreshTelegramAvatarUrls = async () => {
  const loadSeq = avatarUrlLoadSeq + 1
  avatarUrlLoadSeq = loadSeq
  const cards = flattenTelegramMonitorCards(telegramCards.value)
  pruneTelegramMonitorAvatarObjectUrlCache(cards)
  const entries = await Promise.all(
    cards.map(async (card) => {
      const cardId = String(card?.telegram_card_id || '').trim()
      if (!cardId) return null
      const avatarUrl = await getTelegramMonitorCardAvatarObjectUrl(card)
      return avatarUrl ? [cardId, avatarUrl] : null
    }),
  )
  if (loadSeq !== avatarUrlLoadSeq) return
  telegramAvatarUrls.value = Object.fromEntries(entries.filter(Boolean))
}

const readStoredActiveTab = () => {
  try {
    const value = String(localStorage.getItem(TELEGRAM_MONITOR_ACTIVE_TAB_STORAGE_KEY) || '').trim()
    return TELEGRAM_MONITOR_TABS.some((tab) => tab.id === value) ? value : 'capture'
  } catch {
    return 'capture'
  }
}

const readStoredMonitorPlatform = () => {
  try {
    const value = String(localStorage.getItem(SOCIAL_MEDIA_MONITOR_PLATFORM_STORAGE_KEY) || '').trim()
    return SOCIAL_MEDIA_MONITOR_PLATFORM_TABS.some((tab) => tab.id === value)
      ? value
      : SOCIAL_MEDIA_MONITOR_PLATFORM_TWITTER
  } catch {
    return SOCIAL_MEDIA_MONITOR_PLATFORM_TWITTER
  }
}

const persistActiveTab = (tabId) => {
  try {
    localStorage.setItem(TELEGRAM_MONITOR_ACTIVE_TAB_STORAGE_KEY, tabId)
  } catch {
    // ignore localStorage persistence failures
  }
}

const persistMonitorPlatform = (platformId) => {
  try {
    localStorage.setItem(SOCIAL_MEDIA_MONITOR_PLATFORM_STORAGE_KEY, platformId)
  } catch {
    // ignore localStorage persistence failures
  }
}

const readStoredSelectedAccount = () => {
  try {
    return String(localStorage.getItem(TELEGRAM_MONITOR_SELECTED_ACCOUNT_STORAGE_KEY) || '').trim()
  } catch {
    return ''
  }
}

const persistSelectedAccount = (accountId) => {
  try {
    localStorage.setItem(TELEGRAM_MONITOR_SELECTED_ACCOUNT_STORAGE_KEY, accountId)
  } catch {
    // ignore localStorage persistence failures
  }
}

const normalizeChatRecordMaxDraft = (value) => {
  const digits = String(value ?? '').replace(/\D/g, '')
  if (!digits) return ''
  const numericValue = Number(digits)
  return String(Number.isFinite(numericValue) ? numericValue : TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX)
}

const formatChatRecordMaxDraft = (value) => {
  const normalizedValue = normalizeChatRecordMaxDraft(value)
  const numericValue = Number(normalizedValue || TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX)
  return numericValue === TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX ? '' : normalizedValue
}

const normalizeChatRecordMaxValue = (value) => Number(
  normalizeChatRecordMaxDraft(value) || TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX,
)

const formatStorageSize = (bytes) => {
  const size = Number(bytes || 0)
  if (!Number.isFinite(size) || size <= 0) return '0 KB'
  if (size < 1024) return '1 KB'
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

const handleChatRecordMaxInput = (event) => {
  const nextValue = normalizeChatRecordMaxDraft(event?.target?.value)
  chatRecordMaxDraft.value = nextValue
  if (event?.target) event.target.value = nextValue
}

const loadChatRecordSettings = async () => {
  chatRecordSettingsLoading.value = true
  try {
    const settings = await fetchTelegramMonitorChatRecordSettings()
    const nextMaxValue = normalizeChatRecordMaxValue(settings.maxRecords)
    savedChatRecordMaxValue.value = nextMaxValue
    chatRecordMaxDraft.value = formatChatRecordMaxDraft(nextMaxValue)
  } finally {
    chatRecordSettingsLoading.value = false
  }
}

const saveChatRecordMax = async () => {
  if (!canSaveChatRecordMax.value) return
  chatRecordSettingsSaving.value = true
  const submittedDraft = chatRecordMaxDraft.value
  try {
    const settings = await saveTelegramMonitorChatRecordSettings({
      maxRecords: Number(chatRecordMaxDraft.value || TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX),
    })
    const nextMaxValue = normalizeChatRecordMaxValue(settings.maxRecords)
    savedChatRecordMaxValue.value = nextMaxValue
    if (chatRecordMaxDraft.value === submittedDraft) {
      chatRecordMaxDraft.value = formatChatRecordMaxDraft(nextMaxValue)
    }
    chatHistoryViewRef.value?.refresh?.()
  } finally {
    chatRecordSettingsSaving.value = false
  }
}

const handleClearChatRecords = async () => {
  if (chatRecordClearing.value) return
  if (!window.confirm(tGlobal('ui.app.text.telegram_monitor_history_clear_confirm'))) return
  chatRecordClearing.value = true
  try {
    await clearTelegramMonitorChatRecords()
    chatHistoryViewRef.value?.refresh?.()
  } finally {
    chatRecordClearing.value = false
  }
}

const handleChatRecordStorageUsageChange = (storageUsage) => {
  chatRecordStorageUsage.value = {
    recordBytes: Number(storageUsage?.recordBytes || 0),
    mediaBytes: Number(storageUsage?.mediaBytes || 0),
    totalBytes: Number(storageUsage?.totalBytes || 0),
  }
}

const syncSelectedAccount = () => {
  const availableIds = new Set(authorizedTelegramAccounts.value.map((account) => account.id))
  const storedAccountId = readStoredSelectedAccount()
  if (selectedTelegramAccountId.value && availableIds.has(selectedTelegramAccountId.value)) return
  selectedTelegramAccountId.value = availableIds.has(storedAccountId)
    ? storedAccountId
    : authorizedTelegramAccounts.value[0]?.id || ''
}

const clearTelegramMonitorPageData = () => {
  pageDataLoadSeq += 1
  avatarUrlLoadSeq += 1
  telegramAccounts.value = []
  telegramAccountRows.value = []
  telegramCards.value = { groups: [], channels: [], privateChats: [], bots: [] }
  telegramCardInUseIds.value = []
  telegramAvatarUrls.value = {}
  selectedTelegramAccountId.value = ''
  pageLoading.value = false
  telegramMonitorPageDataLoaded.value = false
  revokeAllTelegramMonitorAvatarObjectUrls()
}

const loadTelegramMonitorPageData = async () => {
  if (!telegramMonitorPageDataReady.value) return
  const loadSeq = pageDataLoadSeq + 1
  pageDataLoadSeq = loadSeq
  pageLoading.value = true
  try {
    const [accountsSnapshot, cardsSnapshot, tasksSnapshot] = await Promise.all([
      fetchTelegramAccounts(),
      fetchTelegramMonitorCards(),
      fetchTelegramMonitorTasks(),
    ])
    if (loadSeq !== pageDataLoadSeq || !telegramMonitorPageDataReady.value) return
    telegramAccounts.value = accountsSnapshot.accounts
    telegramAccountRows.value = accountsSnapshot.rows
    telegramCards.value = cardsSnapshot
    telegramCardInUseIds.value = collectTelegramMonitorCardInUseIds(tasksSnapshot)
    syncSelectedAccount()
    telegramMonitorPageDataLoaded.value = true
  } catch (error) {
    const message = getMonitorCredentialErrorMessage(error)
    if (!message) throw error
    if (loadSeq === pageDataLoadSeq && telegramMonitorPageDataReady.value) window.alert(message)
  } finally {
    if (loadSeq === pageDataLoadSeq) {
      pageLoading.value = false
    }
  }
}

const handleStartTelegramService = async () => {
  if (serviceStarting.value) return
  serviceStarting.value = true
  try {
    await setTelegramMonitorEnabled(true)
    await ensureTelegramMonitorLogSettingsLoaded()
    await loadTelegramMonitorPageData()
  } catch (error) {
    const message = getMonitorCredentialErrorMessage(error)
    if (!message) throw error
    window.alert(message)
  } finally {
    serviceStarting.value = false
  }
}

const handleGoTelegramAccounts = () => {
  setPendingAccountManagementSection(ACCOUNT_MANAGEMENT_SECTION_ID_SOCIAL_MEDIA)
  selectNav('api-keys')
}

const handleSelectAccount = (accountId) => {
  selectedTelegramAccountId.value = accountId
}

const handleSelectTab = async (tabId) => {
  if (!TELEGRAM_MONITOR_TABS.some((tab) => tab.id === tabId)) return
  activeTabId.value = tabId
  if (tabId === 'capture') {
    if (telegramMonitorPageDataReady.value) {
      await loadTelegramMonitorPageData()
    }
    await nextTick()
    captureViewRef.value?.refreshCurrent?.()
  }
  if (tabId === 'history') {
    loadChatRecordSettings().catch(() => {})
    await nextTick()
    chatHistoryViewRef.value?.refresh?.()
  }
}

const handleSelectMonitorPlatform = (platformId) => {
  if (!SOCIAL_MEDIA_MONITOR_PLATFORM_TABS.some((tab) => tab.id === platformId)) return
  activeMonitorPlatformId.value = platformId
}

const handleRefreshChatHistory = () => {
  chatHistoryViewRef.value?.refresh?.()
}

const handleChatHistoryLoadingChange = (nextLoading) => {
  chatHistoryLoading.value = Boolean(nextLoading)
}

const handleLocateTelegramMonitorTask = async (taskId) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return
  activeTabId.value = 'tasks'
  await nextTick()
  taskConfigViewRef.value?.focusTaskFromHistory?.(normalizedTaskId)
}

const resolveChatRecordCardId = (record) => {
  const senderDisplayCardId = String(record?.telegram_sender_display_card_id || '').trim()
  const senderCardId = String(record?.telegram_sender_card_id || '').trim()
  const targetCardId = String(record?.telegram_target_card_id || '').trim()
  if (senderDisplayCardId) return senderDisplayCardId
  if (senderCardId) return senderCardId
  return targetCardId
}

const findTelegramMonitorCardSection = (telegramCardId) => {
  const normalizedCardId = String(telegramCardId || '').trim()
  if (!normalizedCardId) return ''
  if ((telegramCards.value.groups || []).some((card) => getTelegramMonitorCardId(card) === normalizedCardId)) return 'groups'
  if ((telegramCards.value.channels || []).some((card) => getTelegramMonitorCardId(card) === normalizedCardId)) return 'channels'
  if (
    [...(telegramCards.value.privateChats || []), ...(telegramCards.value.bots || [])]
      .some((card) => getTelegramMonitorCardId(card) === normalizedCardId)
  ) return 'privateChats'
  return ''
}

const handleLocateTelegramMonitorCard = async (record) => {
  const telegramCardId = resolveChatRecordCardId(record)
  const sectionId = findTelegramMonitorCardSection(telegramCardId)
  if (!telegramCardId || !sectionId) return
  activeTabId.value = 'capture'
  await nextTick()
  cardsPanelRef.value?.focusCard?.(telegramCardId, sectionId, true)
}

const refreshCards = async () => {
  const [cardsSnapshot, tasksSnapshot] = await Promise.all([
    fetchTelegramMonitorCards(),
    fetchTelegramMonitorTasks(),
  ])
  telegramCards.value = cardsSnapshot
  telegramCardInUseIds.value = collectTelegramMonitorCardInUseIds(tasksSnapshot)
}

const handleCreateCard = async ({ cardType, source }) => {
  if (!selectedTelegramAccountId.value) return
  const sectionKey = getTelegramMonitorCardSectionKey(cardType)
  const optimisticCard = buildOptimisticTelegramMonitorCard({
    cardType,
    telegramAccountId: selectedTelegramAccountId.value,
    source,
  })
  const tempCardId = getTelegramMonitorCardId(optimisticCard)
  insertTelegramMonitorCardAtSectionEnd(optimisticCard, sectionKey)
  await nextTick()
  cardsPanelRef.value?.focusCard?.(tempCardId, sectionKey)
  try {
    const card = await createTelegramMonitorCard({
      cardType,
      telegramAccountId: selectedTelegramAccountId.value,
      source,
    })
    replaceOptimisticTelegramMonitorCard({ tempCardId, card, sectionKey })
    await nextTick()
    cardsPanelRef.value?.focusCard?.(getTelegramMonitorCardId(card), sectionKey)
  } catch (error) {
    removeOptimisticTelegramMonitorCard(tempCardId)
    throw error
  }
}

const handleFocusTelegramMonitorCard = ({ telegramCardId, sectionId }) => {
  const normalizedCardId = String(telegramCardId || '').trim()
  if (!normalizedCardId) return
  cardsPanelRef.value?.focusCard?.(normalizedCardId, String(sectionId || '').trim(), true)
}

const handleRenameCard = async ({ telegramCardId, nickname }) => {
  await updateTelegramMonitorCard({ telegramCardId, nickname })
  await refreshCards()
}

const handleDeleteCard = async (telegramCardId) => {
  try {
    await deleteTelegramMonitorCard(telegramCardId)
    await refreshCards()
  } catch (error) {
    const detail = error?.response?.data?.detail
    if (String(detail || '').includes('telegram_monitor_card_in_use')) {
      window.alert(tGlobal('ui.app.text.telegram_monitor_card_delete_in_use'))
      return
    }
    throw error
  }
}

const handleDownloadCardAvatar = async (telegramCardId) => {
  if (!telegramCardId || downloadingAvatarCardIds.value.includes(telegramCardId)) return
  downloadingAvatarCardIds.value = [...downloadingAvatarCardIds.value, telegramCardId]
  try {
    await downloadTelegramMonitorCardAvatar(telegramCardId)
    await refreshCards()
  } finally {
    downloadingAvatarCardIds.value = downloadingAvatarCardIds.value.filter((item) => item !== telegramCardId)
  }
}

const handleUploadCardAvatar = async ({ telegramCardId, file }) => {
  if (!telegramCardId || !file) return
  await uploadTelegramMonitorCardAvatar({ telegramCardId, file })
  await refreshCards()
}

const handleDeleteCardAvatar = async (telegramCardId) => {
  await deleteTelegramMonitorCardAvatar(telegramCardId)
  await refreshCards()
}

watch(activeTabId, persistActiveTab)
watch(activeMonitorPlatformId, persistMonitorPlatform)
watch(selectedTelegramAccountId, persistSelectedAccount)
watch(telegramCards, () => {
  refreshTelegramAvatarUrls().catch(() => {})
}, { deep: true, immediate: true })

watch(
  [telegramMonitorEnabled, telegramMonitorRunning, telegramMonitorRuntimeLoading],
  ([enabled]) => {
    if (!enabled) {
      clearTelegramMonitorPageData()
      return
    }
    if (telegramMonitorPageDataReady.value) {
      loadTelegramMonitorPageData()
    }
  },
)

onMounted(async () => {
  activeMonitorPlatformId.value = readStoredMonitorPlatform()
  activeTabId.value = readStoredActiveTab()
  await ensureTelegramMonitorRuntimeLoaded()
  await loadTelegramMonitorPageData()
  if (activeTabId.value === 'history') await loadChatRecordSettings().catch(() => {})
})

onBeforeUnmount(() => {
  avatarUrlLoadSeq += 1
  revokeAllTelegramMonitorAvatarObjectUrls()
})
useHotkeyPageTarget('social-media-monitor', (id) => {
  const [platform, tab] = id.split(':')
  handleSelectMonitorPlatform(platform)
  if (platform === 'telegram') void handleSelectTab(tab)
})
</script>

<template>
  <div class="main-layout layout-docked-aside telegram-monitor-page">
    <div class="layout-docked-aside__shell">
      <DockedPageMenu page="social-media-monitor">
        <button
          v-for="platform in SOCIAL_MEDIA_MONITOR_PLATFORM_TABS"
          :key="platform.id"
          type="button"
          class="layout-docked-menu__item"
          :class="{ 'is-active': activeMonitorPlatformId === platform.id }"
          @click="handleSelectMonitorPlatform(platform.id)"
        >
          <div class="layout-docked-menu__item-title">
            {{ $t(platform.labelKey) }}
          </div>
        </button>
      </DockedPageMenu>

      <div
        v-show="isTelegramMonitorPlatform"
        class="layout-docked-aside__main telegram-monitor-page__main"
      >
        <TelegramMonitorStatusCard
          v-if="!telegramMonitorEnabled"
          title-key="ui.app.text.social_accounts_telegram_service_notice_title"
          body-key="ui.app.text.social_accounts_telegram_service_notice_body"
          button-key="ui.app.text.social_accounts_telegram_service_start_button"
          :busy="serviceStarting"
          @action="handleStartTelegramService"
        />

        <TelegramMonitorStatusCard
          v-else-if="
            telegramMonitorRunning &&
            telegramMonitorPageDataLoaded &&
            !hasAuthorizedTelegramAccounts
          "
          title-key="ui.app.text.telegram_monitor_no_account_title"
          body-key="ui.app.text.telegram_monitor_no_account_body"
          button-key="ui.app.text.telegram_monitor_go_account_button"
          @action="handleGoTelegramAccounts"
        />

        <template v-else-if="telegramMonitorRunning && hasAuthorizedTelegramAccounts">
          <div
            id="telegram-monitor-task-groups-anchor"
            class="telegram-monitor-page__task-groups-anchor"
          ></div>
          <section class="trade-panel telegram-monitor-page__workspace">
            <TelegramMonitorAccountSelector
              :accounts="authorizedTelegramAccounts"
              :rows="telegramAccountRows"
              :selected-account-id="selectedTelegramAccountId"
              @select="handleSelectAccount"
            />

            <div class="telegram-monitor-tabs-bar">
              <button
                v-for="(tab, index) in TELEGRAM_MONITOR_TABS"
                :key="tab.id"
                type="button"
                class="telegram-monitor-tab"
                :class="{ active: activeTabId === tab.id, 'first-tab': index === 0 }"
                @click="handleSelectTab(tab.id)"
              >
                <span class="telegram-monitor-tab__label">{{ $t(tab.labelKey) }}</span>
              </button>
            </div>

            <div class="telegram-monitor-page__tab-content">
              <template v-if="activeTabId === 'capture'">
                <TelegramMonitorObjectCaptureView
                  ref="captureViewRef"
                  :selected-account-id="selectedTelegramAccountId"
                  :cards="telegramCards"
                  @create-card="handleCreateCard"
                  @focus-card="handleFocusTelegramMonitorCard"
                />
                <TelegramMonitorCardsPanel
                  ref="cardsPanelRef"
                  :cards="telegramCards"
                  :avatar-urls="telegramAvatarUrls"
                  :avatar-busy-card-ids="downloadingAvatarCardIds"
                  :in-use-card-ids="telegramCardInUseIds"
                  @rename-card="handleRenameCard"
                  @delete-card="handleDeleteCard"
                  @download-avatar="handleDownloadCardAvatar"
                  @upload-avatar="handleUploadCardAvatar"
                  @delete-avatar="handleDeleteCardAvatar"
                />
              </template>
              <TelegramMonitorTaskConfigView
                v-else-if="activeTabId === 'tasks'"
                ref="taskConfigViewRef"
                :selected-account-id="selectedTelegramAccountId"
                :accounts="authorizedTelegramAccounts"
                :cards="telegramCards"
                :avatar-urls="telegramAvatarUrls"
                groups-teleport-target="#telegram-monitor-task-groups-anchor"
              />
              <div v-else-if="activeTabId === 'history'" class="telegram-monitor-page__history-toolbar">
                <div class="telegram-monitor-page__history-tools-left">
                  <span class="telegram-monitor-page__history-max-label">
                    {{ $t('ui.app.text.telegram_monitor_history_max_records_label') }}
                  </span>
                  <div class="input-wrapper suffix-input settings-inline-input-shell telegram-monitor-page__history-max-input">
                    <input
                      :value="chatRecordMaxDraft"
                      type="text"
                      class="no-border"
                      inputmode="numeric"
                      spellcheck="false"
                      :placeholder="TELEGRAM_MONITOR_CHAT_RECORD_DEFAULT_MAX_TEXT"
                      :disabled="chatRecordSettingsLoading || chatRecordSettingsSaving"
                      @input="handleChatRecordMaxInput"
                      @keydown.enter.prevent="saveChatRecordMax"
                    />
                    <span class="suffix settings-inline-input-shell__suffix telegram-monitor-page__history-max-input-suffix">
                      {{ $t('ui.app.text.telegram_monitor_history_max_records_suffix') }}
                    </span>
                  </div>
                  <button
                    type="button"
                    class="telegram-monitor-page__history-refresh-btn telegram-monitor-page__history-save-btn"
                    :disabled="!canSaveChatRecordMax"
                    @click="saveChatRecordMax"
                  >
                    {{ $t('ui.app.text.settings_position_data_save_button') }}
                  </button>
                </div>
                <div class="telegram-monitor-page__history-tools-right">
                  <button
                    type="button"
                    class="telegram-monitor-page__history-refresh-btn telegram-monitor-page__history-clear-btn"
                    :disabled="chatRecordClearing || chatHistoryLoading"
                    @click="handleClearChatRecords"
                  >
                    {{ $t('ui.app.text.telegram_monitor_history_clear_button') }}
                  </button>
                  <button
                    type="button"
                    class="telegram-monitor-page__history-refresh-btn"
                    :disabled="chatHistoryLoading"
                    @click="handleRefreshChatHistory"
                  >
                    {{ $t('ui.app.text.telegram_monitor_capture_refresh_button') }}
                  </button>
                </div>
              </div>
            </div>
          </section>
          <TelegramMonitorChatHistoryView
            v-if="activeTabId === 'history'"
            ref="chatHistoryViewRef"
            :selected-account-id="selectedTelegramAccountId"
            :cards="telegramCards"
            :avatar-urls="telegramAvatarUrls"
            @loading-change="handleChatHistoryLoadingChange"
            @locate-task="handleLocateTelegramMonitorTask"
            @locate-card="handleLocateTelegramMonitorCard"
            @storage-usage-change="handleChatRecordStorageUsageChange"
          />
          <div v-if="activeTabId === 'history'" class="telegram-monitor-page__history-footer">
            <span class="telegram-monitor-page__history-footer-text">
              {{ $t('ui.app.text.telegram_monitor_history_media_delete_notice') }}
            </span>
            <span
              class="telegram-monitor-page__history-footer-text telegram-monitor-page__history-storage-usage"
              :class="{ 'is-warning': isChatRecordStorageWarning }"
            >
              {{ $t('ui.app.text.telegram_monitor_history_storage_usage_param0', { p0: formattedChatRecordStorageUsage }) }}
            </span>
          </div>
        </template>
        <section v-else class="trade-panel telegram-monitor-page__loading">
          {{ $t('ui.app.text.loading') }}
        </section>
      </div>
      <TwitterMonitorView
        v-if="TWITTER_PAGES_AVAILABLE"
        v-show="isTwitterMonitorPlatform"
        class="layout-docked-aside__main"
      />
      <DiscordMonitorView
        v-if="DISCORD_PAGES_AVAILABLE"
        v-show="isDiscordMonitorPlatform"
        class="layout-docked-aside__main"
      />
      <UnderConstructionPage
        v-if="
          (isTwitterMonitorPlatform && !TWITTER_PAGES_AVAILABLE) ||
          (isDiscordMonitorPlatform && !DISCORD_PAGES_AVAILABLE)
        "
        class="layout-docked-aside__main"
      />
    </div>
  </div>
</template>

<style scoped>
.telegram-monitor-page__main {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.telegram-monitor-page__workspace {
  --telegram-monitor-accent: #3390ec;
  display: flex;
  flex-direction: column;
  gap: 0;
  order: 1;
  padding: 10px 4px 0;
  overflow: visible;
}

.telegram-monitor-page__task-groups-anchor {
  order: 2;
  width: 100%;
}

.telegram-monitor-tabs-bar {
  display: flex;
  align-items: flex-end;
  height: 28px;
  padding: 0;
  border-bottom: 1px solid var(--border-color);
  background-color: transparent;
  position: relative;
}

.telegram-monitor-tab {
  display: block;
  position: relative;
  top: -8.5px;
  margin: 0;
  margin-bottom: -4px;
  padding: 4px 12px;
  border: none;
  border-radius: 6px 6px 0 0;
  background: transparent;
  color: var(--text-secondary);
  font-size: 14px;
  font-weight: 500;
  line-height: normal;
  cursor: pointer;
  transition: all 0.2s;
  user-select: none;
}

.telegram-monitor-tab.first-tab {
  margin-left: 4px;
}

.telegram-monitor-tab.active {
  top: -8.5px;
  z-index: 5;
  border: 1px solid var(--border-color);
  border-top: 2px solid var(--telegram-monitor-accent);
  border-bottom: none;
  background-color: var(--bg-card);
  color: var(--text-primary);
  box-shadow: 0 6px 0 0 var(--bg-card);
}

.telegram-monitor-tab.active::before,
.telegram-monitor-tab.active::after {
  content: '';
  position: absolute;
  bottom: -5px;
  width: 6px;
  height: 6px;
  background-color: transparent;
}

.telegram-monitor-tab.active::before {
  left: -6px;
  border-right: 1px solid var(--border-color);
  border-bottom: 1px solid var(--border-color);
  border-bottom-right-radius: 6px;
  box-shadow: 3px 3px 0 3px var(--bg-card);
}

.telegram-monitor-tab.active::after {
  right: -6px;
  border-left: 1px solid var(--border-color);
  border-bottom: 1px solid var(--border-color);
  border-bottom-left-radius: 6px;
  box-shadow: -3px 3px 0 3px var(--bg-card);
}

.telegram-monitor-tab__label {
  display: block;
  max-width: 128px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.telegram-monitor-page__tab-content {
  padding: 10px 14px 14px;
}

.telegram-monitor-page__history-toolbar {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  min-height: 24px;
}

.telegram-monitor-page__history-tools-left {
  flex: 1 1 auto;
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  margin-right: auto;
}

.telegram-monitor-page__history-tools-right {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 8px;
}

.telegram-monitor-page__history-refresh-btn {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  min-height: 24px;
  padding: 3px 8px;
  border: 1px solid var(--border-color);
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

.telegram-monitor-page__history-refresh-btn:hover:not(:disabled) {
  color: var(--accent-gold);
  border-color: var(--accent-gold);
}

.telegram-monitor-page__history-refresh-btn:disabled {
  opacity: 0.55;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

.telegram-monitor-page__history-clear-btn:hover:not(:disabled) {
  color: var(--accent-red);
  border-color: var(--accent-red);
}

.telegram-monitor-page__history-save-btn {
  padding: 3px 12px;
}

.telegram-monitor-page__history-max-label {
  flex: 0 0 auto;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 400;
  line-height: 1.2;
  white-space: nowrap;
}

.telegram-monitor-page__history-max-input {
  flex: 0 0 120px;
  width: 120px;
  min-height: 24px;
  padding: 3px 8px 3px 10px;
}

.telegram-monitor-page__history-max-input :deep(input) {
  height: auto;
  line-height: 1.2;
  font-size: 12px;
  text-align: right;
}

.telegram-monitor-page__history-max-input-suffix {
  display: inline-flex;
  align-items: center;
  height: 100%;
  margin-left: 4px;
  color: var(--text-secondary);
  font-size: 11px;
  flex-shrink: 0;
}

.telegram-monitor-page__history-footer {
  order: 3;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
  margin-top: -6px;
  padding: 0;
  box-sizing: border-box;
  color: var(--text-tertiary);
  font-size: 11px;
  line-height: 1.25;
}

.telegram-monitor-page__history-footer-text {
  min-width: 0;
  color: var(--text-tertiary);
  transition: color 0.16s ease;
}

.telegram-monitor-page__history-footer-text:hover {
  color: var(--text-primary);
}

.telegram-monitor-page__history-storage-usage {
  flex: 0 0 auto;
  text-align: right;
  white-space: nowrap;
}

.telegram-monitor-page__history-storage-usage.is-warning {
  color: var(--danger-color, #ef4444);
}

.telegram-monitor-page__history-storage-usage.is-warning:hover {
  color: var(--text-primary);
}

.telegram-monitor-page__placeholder {
  padding: 40px 16px;
  color: var(--text-tertiary);
  font-size: 13px;
  text-align: center;
}

.telegram-monitor-page__loading {
  padding: 18px;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.5;
  text-align: center;
}
</style>
