<script setup>
import { useKolHistory } from '@/components/kolHistory/useKolHistory'
import TwitterRemoteStopNotice from './TwitterRemoteStopNotice.vue'
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { useMonitorPageLoad } from '@/composables/socialMedia/useMonitorPageLoad'
import { tGlobal } from '@/i18n'
import './twitterCapture.css'
import TwitterPastPostsView from './TwitterPastPostsView.vue'
import TwitterPastForm from './TwitterPastForm.vue'
import { pastPath } from './twitterPastPosts'
import TwitterMonitorAccountSelector from '@/components/twitterMonitor/TwitterMonitorAccountSelector.vue'
import TwitterMonitorChatHistoryView from '@/components/twitterMonitor/TwitterMonitorChatHistoryView.vue'
import MonitorArchiveStorageNote from '@/components/socialMedia/MonitorArchiveStorageNote.vue'
import TwitterMonitorObjectCaptureView from '@/components/twitterMonitor/TwitterMonitorObjectCaptureView.vue'
import TwitterMonitorTaskConfigView from '@/components/twitterMonitor/TwitterMonitorTaskConfigView.vue'
import TelegramMonitorStatusCard from '@/components/telegramMonitor/TelegramMonitorStatusCard.vue'
import { fetchTwitterAccounts } from '@/components/account/socialAccounts/twitterAccountService'
import {
  clearTwitterMonitorChatRecords,
  deleteTwitterMonitorCard,
  fetchTwitterMonitorCards,
  fetchTwitterMonitorChatRecordSettings,
  fetchTwitterMonitorTasks,
  generateTwitterMonitorCard,
  getTwitterMonitorCardAvatarObjectUrl,
  pruneTwitterMonitorAvatarObjectUrlCache,
  refreshTwitterMonitorCard,
  revokeAllTwitterMonitorAvatarObjectUrls,
  saveTwitterMonitorChatRecordSettings,
  updateTwitterMonitorCard,
} from '@/components/twitterMonitor/twitterMonitorTaskService'
import { useSidebarNavigation } from '@/composables/app/useSidebarNavigation'
import { useTwitterMonitorLogSettings } from '@/composables/app/useTwitterMonitorLogSettings'
import { useTwitterMonitorRuntimeSettings } from '@/composables/app/useTwitterMonitorRuntimeSettings'
import {
  ACCOUNT_MANAGEMENT_SECTION_ID_TWITTER_SOCIAL,
  setPendingAccountManagementSection,
} from '@/constants/account/accountManagementSections'

const TWITTER_MONITOR_SELECTED_ACCOUNT_STORAGE_KEY = 'trade_twitter_monitor_selected_account'
const TWITTER_MONITOR_ACTIVE_TAB_STORAGE_KEY = 'trade_twitter_monitor_active_tab'
const TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX = 10000
const TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX_TEXT = String(TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX)
const TWITTER_MONITOR_TABS = Object.freeze([
  { id: 'capture', labelKey: 'ui.app.text.telegram_monitor_tab_capture' },
  { id: 'tasks', labelKey: 'ui.app.text.telegram_monitor_tab_tasks' },
  { id: 'history', labelKey: 'ui.app.text.twitter_monitor_tab_activity' },
  { id: 'past', labelKey: 'ui.app.text.twitter_past_tab' },
])

const { selectNav } = useSidebarNavigation()
const {
  twitterMonitorEnabled,
  twitterMonitorRunning,
  twitterMonitorRuntimeLoading,
  twitterMonitorRemoteStopPending,
  ensureTwitterMonitorRuntimeLoaded,
  loadTwitterMonitorRuntime,
  setTwitterMonitorEnabled,
} = useTwitterMonitorRuntimeSettings()
const { ensureTwitterMonitorLogSettingsLoaded } = useTwitterMonitorLogSettings()

const twitterAccounts = ref([])
const twitterAccountRows = ref([])
const twitterCards = ref([])
const twitterAvatarUrls = ref({})
const twitterTasks = ref([])
const selectedTwitterAccountId = ref('')
const activeTabId = ref('capture')
const runtimeLoadFailed = ref(false)
const pageDataLoadFailed = ref(false)
const twitterMonitorPageDataLoaded = ref(false)
const serviceStarting = ref(false)
const chatHistoryLoading = ref(false)
const chatRecordSettingsLoading = ref(false)
const chatRecordSettingsSaving = ref(false)
const chatRecordClearing = ref(false)
const chatRecordMaxDraft = ref('')
const savedChatRecordMaxValue = ref(TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX)
const chatRecordStorageUsage = ref({ recordBytes: 0, mediaBytes: 0, totalBytes: 0 })
const taskConfigViewRef = ref(null)
const chatHistoryViewRef = ref(null)
const pastPostsViewRef = ref(null)
const pastFormRef = ref(null)
const pastPublisher = computed(() => pastPostsViewRef.value?.publisher)
let disposed = false
let avatarUrlLoadSeq = 0

const activeTwitterAccounts = computed(() =>
  twitterAccounts.value.filter((account) => account.enabled !== false && account.authorized),
)
const hasActiveTwitterAccounts = computed(() => activeTwitterAccounts.value.length > 0)
const isTwitterRuntimeUnavailable = computed(
  () => twitterMonitorEnabled.value && !twitterMonitorRunning.value,
)
const isTwitterPageDataUnavailable = computed(
  () =>
    twitterMonitorEnabled.value &&
    !pageLoading.value &&
    !twitterMonitorPageDataLoaded.value &&
    pageDataLoadFailed.value,
)
const twitterCardInUseIds = computed(() => {
  const ids = new Set()
  twitterTasks.value.forEach((task) => {
    ;(Array.isArray(task?.twitter_activity_card_ids) ? task.twitter_activity_card_ids : []).forEach((cardId) => {
      const normalizedCardId = String(cardId || '').trim()
      if (normalizedCardId) ids.add(normalizedCardId)
    })
  })
  return [...ids]
})
const canSaveChatRecordMax = computed(
  () =>
    !chatRecordSettingsLoading.value &&
    !chatRecordSettingsSaving.value &&
    Number(chatRecordMaxDraft.value || TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX) !== savedChatRecordMaxValue.value,
)
const formattedChatRecordStorageUsage = computed(() =>
  formatStorageSize(Number(chatRecordStorageUsage.value?.totalBytes || 0)),
)

const readStoredValue = (key) => {
  try {
    return String(localStorage.getItem(key) || '').trim()
  } catch {
    return ''
  }
}

const persistStoredValue = (key, value) => {
  try {
    localStorage.setItem(key, String(value || ''))
  } catch {
    // ignore localStorage persistence failures
  }
}

const readStoredActiveTab = () => {
  const value = readStoredValue(TWITTER_MONITOR_ACTIVE_TAB_STORAGE_KEY)
  return TWITTER_MONITOR_TABS.some((tab) => tab.id === value) ? value : 'capture'
}

const normalizeChatRecordMaxDraft = (value) => {
  const digits = String(value ?? '').replace(/\D/g, '')
  if (!digits) return ''
  const numericValue = Number(digits)
  return String(Number.isFinite(numericValue) ? numericValue : TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX)
}

const formatChatRecordMaxDraft = (value) => {
  const normalizedValue = normalizeChatRecordMaxDraft(value)
  const numericValue = Number(normalizedValue || TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX)
  return numericValue === TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX ? '' : normalizedValue
}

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

const syncSelectedAccount = () => {
  const availableIds = new Set(activeTwitterAccounts.value.map((account) => account.id))
  const storedAccountId = readStoredValue(TWITTER_MONITOR_SELECTED_ACCOUNT_STORAGE_KEY)
  if (selectedTwitterAccountId.value && availableIds.has(selectedTwitterAccountId.value)) return
  selectedTwitterAccountId.value = availableIds.has(storedAccountId)
    ? storedAccountId
    : activeTwitterAccounts.value[0]?.id || ''
}

const clearTwitterMonitorPageData = () => {
  cancelPageLoad()
  avatarUrlLoadSeq += 1
  twitterAccounts.value = []
  twitterAccountRows.value = []
  twitterCards.value = []
  twitterAvatarUrls.value = {}
  twitterTasks.value = []
  selectedTwitterAccountId.value = ''
  pageDataLoadFailed.value = false
  twitterMonitorPageDataLoaded.value = false
  revokeAllTwitterMonitorAvatarObjectUrls()
}

const refreshTwitterAvatarUrls = async () => {
  const loadSeq = avatarUrlLoadSeq + 1
  avatarUrlLoadSeq = loadSeq
  const cards = Array.isArray(twitterCards.value) ? twitterCards.value : []
  pruneTwitterMonitorAvatarObjectUrlCache(cards)
  const entries = await Promise.all(
    cards.map(async (card) => {
      const cardId = String(card?.twitter_card_id || '').trim()
      if (!cardId) return null
      const avatarUrl = await getTwitterMonitorCardAvatarObjectUrl(card)
      return avatarUrl ? [cardId, avatarUrl] : null
    }),
  )
  if (loadSeq !== avatarUrlLoadSeq) return
  twitterAvatarUrls.value = Object.fromEntries(entries.filter(Boolean))
}

const { load: loadTwitterMonitorPageData, loading: pageLoading, cancel: cancelPageLoad } = useMonitorPageLoad(async (signal) => {
  if (!twitterMonitorEnabled.value) return
  pageDataLoadFailed.value = false
  try {
    const [accountsSnapshot, cardsSnapshot] = await Promise.all([
      fetchTwitterAccounts(signal),
      fetchTwitterMonitorCards(signal),
    ])
    if (signal.aborted || !twitterMonitorEnabled.value) return
    twitterAccounts.value = accountsSnapshot.accounts
    twitterAccountRows.value = accountsSnapshot.rows
    twitterCards.value = cardsSnapshot
    syncSelectedAccount()
    twitterMonitorPageDataLoaded.value = true
    await fetchTwitterMonitorTasks(signal)
      .then((tasksSnapshot) => {
        if (signal.aborted || !twitterMonitorEnabled.value) return
        twitterTasks.value = tasksSnapshot.tasks
      })
      .catch(() => {})
  } catch {
    if (!signal.aborted) {
      pageDataLoadFailed.value = true
    }
  }
})

const refreshTwitterCards = async () => {
  const [cardsSnapshot, tasksSnapshot] = await Promise.all([
    fetchTwitterMonitorCards(),
    fetchTwitterMonitorTasks(),
  ])
  twitterCards.value = cardsSnapshot
  twitterTasks.value = tasksSnapshot.tasks
}

const handleStartTwitterService = async () => {
  if (serviceStarting.value) return
  serviceStarting.value = true
  try {
    await setTwitterMonitorEnabled(true)
    await ensureTwitterMonitorLogSettingsLoaded().catch(() => {})
    await loadTwitterMonitorPageData()
  } finally {
    serviceStarting.value = false
  }
}

const handleGoTwitterAccounts = () => {
  setPendingAccountManagementSection(ACCOUNT_MANAGEMENT_SECTION_ID_TWITTER_SOCIAL)
  selectNav('api-keys')
}

const handleSelectAccount = (accountId) => {
  selectedTwitterAccountId.value = accountId
}

const handleSelectTab = async (tabId) => {
  if (!TWITTER_MONITOR_TABS.some((tab) => tab.id === tabId)) return
  const alreadySelected = activeTabId.value === tabId
  activeTabId.value = tabId
  if (tabId === 'capture' || tabId === 'past') await refreshTwitterCards()
  if (tabId === 'tasks') {
    await nextTick()
    taskConfigViewRef.value?.refresh?.()
  }
  if (tabId === 'history') {
    await loadChatRecordSettings()
    if (alreadySelected) chatHistoryViewRef.value?.refresh?.()
  }
}

const extractTwitterMonitorErrorDetail = (error) => {
  const visit = (value) => {
    if (!value) return ''
    if (typeof value === 'string') return value
    if (typeof value !== 'object') return ''
    return visit(value.detail) || visit(value.message) || visit(value.error)
  }
  return visit(error?.response?.data) || visit(error)
}

const showTwitterMonitorCardError = (error, fallbackKey) => {
  const detail = extractTwitterMonitorErrorDetail(error)
  const detailKeyMap = {
    twitter_monitor_credit_insufficient: 'ui.app.text.twitter_monitor_card_credit_insufficient',
    twitter_monitor_user_not_found: 'ui.app.text.twitter_monitor_card_user_not_found',
    twitter_monitor_username_required: 'ui.app.text.twitter_monitor_card_username_required',
    twitter_monitor_username_invalid: 'ui.app.text.twitter_monitor_card_username_invalid',
    twitter_monitor_user_lookup_unauthorized: 'ui.app.text.twitter_monitor_card_lookup_unauthorized',
    twitter_monitor_user_lookup_rate_limited: 'ui.app.text.twitter_monitor_card_lookup_rate_limited',
  }
  window.alert(tGlobal(detailKeyMap[detail] || fallbackKey))
}

const handleGenerateCard = async ({ username }) => {
  try {
    const { updatedExisting } = await generateTwitterMonitorCard({
      twitterAccountId: selectedTwitterAccountId.value,
      username,
    })
    if (updatedExisting) window.alert(tGlobal('ui.app.text.twitter_monitor_card_existing_updated'))
    await refreshTwitterCards()
  } catch (error) {
    showTwitterMonitorCardError(error, 'ui.app.text.twitter_monitor_card_generate_failed')
  }
}

const handleRefreshCard = async (twitterCardId) => {
  try {
    await refreshTwitterMonitorCard(twitterCardId, selectedTwitterAccountId.value)
    await refreshTwitterCards()
  } catch (error) {
    showTwitterMonitorCardError(error, 'ui.app.text.twitter_monitor_card_refresh_failed')
  }
}

const handleRenameCard = async ({ twitterCardId, name }) => {
  await updateTwitterMonitorCard(twitterCardId, { name })
  await refreshTwitterCards()
}

const deletingTwitterCards = new Set()
const handleDeleteCard = async (twitterCardId) => {
  if (deletingTwitterCards.has(twitterCardId)) return
  deletingTwitterCards.add(twitterCardId)
  try {
    try {
      await deleteTwitterMonitorCard(twitterCardId)
    } catch (error) {
      if (error?.response?.data?.detail !== 'twitter_past_delete_confirmation_required') throw error
      if (!window.confirm(tGlobal('ui.app.text.twitter_past_delete_card_confirm'))) return
      await deleteTwitterMonitorCard(twitterCardId, true)
    }
    await refreshTwitterCards()
  } catch (error) {
    const detail = error?.response?.data?.detail
    const key = detail === 'twitter_monitor_card_in_use'
      ? 'twitter_monitor_card_delete_in_use'
      : detail === 'twitter_search_busy' ? 'twitter_past_busy' : 'twitter_past_delete_card_failed'
    window.alert(tGlobal('ui.app.text.' + key))
  } finally {
    deletingTwitterCards.delete(twitterCardId)
  }
}

const handleTasksChange = (snapshot) => {
  twitterTasks.value = Array.isArray(snapshot?.tasks) ? snapshot.tasks : []
}

const handleChatRecordMaxInput = (event) => {
  const nextValue = normalizeChatRecordMaxDraft(event?.target?.value)
  chatRecordMaxDraft.value = nextValue
  if (event?.target) event.target.value = nextValue
}

const loadChatRecordSettings = async () => {
  chatRecordSettingsLoading.value = true
  try {
    const settings = await fetchTwitterMonitorChatRecordSettings()
    const nextMaxValue = Number(settings.maxRecords || TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX)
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
    const settings = await saveTwitterMonitorChatRecordSettings({
      maxRecords: Number(chatRecordMaxDraft.value || TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX),
    })
    const nextMaxValue = Number(settings.maxRecords || TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX)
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
  if (!window.confirm(tGlobal('ui.app.text.twitter_monitor_history_clear_confirm'))) return
  chatRecordClearing.value = true
  try {
    await clearTwitterMonitorChatRecords()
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

const handleLocateTwitterMonitorTask = async (taskId) => {
  const task = twitterTasks.value.find(item => item.twitter_monitor_task_id === taskId)
  const account = activeTwitterAccounts.value.find(item => item.id === task?.twitter_account_id)
  if (!account) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_account_required'))
    return
  }
  selectedTwitterAccountId.value = account.id
  activeTabId.value = 'tasks'
  await nextTick()
  taskConfigViewRef.value?.focusTaskFromHistory?.(taskId)
}

const handleGenerateCardFromHistory = async ({ username }) => {
  activeTabId.value = 'capture'
  await nextTick()
  await handleGenerateCard({ username })
}

const kolTarget = useKolHistory()?.target
watch(activeTabId, (tabId) => persistStoredValue(TWITTER_MONITOR_ACTIVE_TAB_STORAGE_KEY, tabId))
watch(selectedTwitterAccountId, (accountId) =>
  persistStoredValue(TWITTER_MONITOR_SELECTED_ACCOUNT_STORAGE_KEY, accountId),
)
watch(twitterCards, () => {
  refreshTwitterAvatarUrls().catch(() => {})
}, { deep: true, immediate: true })

watch(
  [twitterMonitorEnabled, twitterMonitorRunning, twitterMonitorRuntimeLoading],
  ([enabled, , checking]) => {
    if (!enabled) {
      clearTwitterMonitorPageData()
      return
    }
    // 保留状态检查后的数据同步，检查期间仍接受上一轮读取的结果。
    if (!checking && !serviceStarting.value && !runtimeLoadFailed.value) void loadTwitterMonitorPageData()
  },
)

const openTwitterMonitor = async (retry = false) => {
  runtimeLoadFailed.value = false
  try {
    if (retry) await loadTwitterMonitorRuntime()
    else await ensureTwitterMonitorRuntimeLoaded()
  } catch {
    runtimeLoadFailed.value = true
    return
  }
  await loadTwitterMonitorPageData()
  if (!disposed && activeTabId.value === 'history') await loadChatRecordSettings().catch(() => {})
}

onMounted(() => {
  activeTabId.value = kolTarget?.value?.platform === 'twitter' ? kolTarget.value.tab : readStoredActiveTab()
  return openTwitterMonitor()
})

watch([twitterMonitorEnabled, twitterMonitorRemoteStopPending], ([enabled, pending], _, onCleanup) => {
  if (enabled || !pending) return
  const timer = window.setInterval(() => loadTwitterMonitorRuntime().catch(() => {}), 3000)
  onCleanup(() => window.clearInterval(timer))
})

onBeforeUnmount(() => {
  disposed = true
  avatarUrlLoadSeq += 1
  revokeAllTwitterMonitorAvatarObjectUrls()
})
defineExpose({ selectTab: handleSelectTab })
</script>

<template>
  <div class="twitter-monitor-page__main">
    <TelegramMonitorStatusCard
      v-if="runtimeLoadFailed"
      title-key="ui.app.text.twitter_monitor_data_load_failed_title"
      body-key="ui.app.text.twitter_monitor_data_load_failed_body"
      button-key="ui.app.text.twitter_monitor_data_load_retry_button"
      @action="openTwitterMonitor(true)"
    />
    <section v-else-if="twitterMonitorRuntimeLoading && !twitterMonitorEnabled" class="trade-panel twitter-monitor-page__loading">
      {{ $t('ui.app.text.loading') }}
    </section>
    <TelegramMonitorStatusCard
      v-else-if="!twitterMonitorEnabled"
      title-key="ui.app.text.social_accounts_twitter_service_notice_title"
      body-key="ui.app.text.social_accounts_twitter_service_notice_body"
      button-key="ui.app.text.social_accounts_twitter_service_start_button"
      :busy="serviceStarting"
      @action="handleStartTwitterService"
    />

    <TelegramMonitorStatusCard
      v-else-if="isTwitterPageDataUnavailable"
      title-key="ui.app.text.twitter_monitor_data_load_failed_title"
      body-key="ui.app.text.twitter_monitor_data_load_failed_body"
      button-key="ui.app.text.twitter_monitor_data_load_retry_button"
      :busy="pageLoading"
      @action="loadTwitterMonitorPageData"
    />

    <template v-else-if="twitterMonitorPageDataLoaded">
      <div
        id="twitter-monitor-task-groups-anchor"
        class="twitter-monitor-page__task-groups-anchor"
      ></div>
      <section class="trade-panel twitter-monitor-page__workspace" :class="{ 'social-monitor-order-panel': activeTabId === 'tasks' }">
        <TwitterMonitorAccountSelector
          v-if="hasActiveTwitterAccounts"
          :accounts="activeTwitterAccounts"
          :rows="twitterAccountRows"
          :selected-account-id="selectedTwitterAccountId"
          @select="handleSelectAccount"
        />

        <div class="twitter-monitor-tabs-bar">
          <button
            v-for="(tab, index) in TWITTER_MONITOR_TABS"
            :key="tab.id"
            type="button"
            class="twitter-monitor-tab"
            :class="{ active: activeTabId === tab.id, 'first-tab': index === 0 }"
            @click="handleSelectTab(tab.id)"
          >
            <span class="twitter-monitor-tab__label">{{ $t(tab.labelKey) }}</span>
          </button>
        </div>

        <div class="twitter-monitor-page__tab-content">
          <TwitterMonitorObjectCaptureView
            v-if="activeTabId === 'capture'"
            :selected-account-id="selectedTwitterAccountId"
            :cards="twitterCards"
            :avatar-urls="twitterAvatarUrls"
            :in-use-card-ids="twitterCardInUseIds"
            @generate-card="handleGenerateCard"
            @rename-card="handleRenameCard"
            @refresh-card="handleRefreshCard"
            @delete-card="handleDeleteCard"
            @refresh="refreshTwitterCards"
          />
          <TelegramMonitorStatusCard
            v-else-if="activeTabId === 'tasks' && !hasActiveTwitterAccounts"
            title-key="ui.app.text.twitter_monitor_no_account_title"
            body-key="ui.app.text.twitter_monitor_no_account_body"
            button-key="ui.app.text.twitter_monitor_go_account_button"
            @action="handleGoTwitterAccounts"
          />
          <TelegramMonitorStatusCard
            v-else-if="activeTabId === 'tasks' && isTwitterRuntimeUnavailable"
            title-key="ui.app.text.twitter_monitor_runtime_unavailable_title"
            body-key="ui.app.text.twitter_monitor_runtime_unavailable_body"
            button-key="ui.app.text.twitter_monitor_runtime_retry_button"
            :busy="serviceStarting"
            @action="handleStartTwitterService"
          />
          <TwitterMonitorTaskConfigView
            v-else-if="activeTabId === 'tasks'"
            ref="taskConfigViewRef"
            :selected-account-id="selectedTwitterAccountId"
            :accounts="twitterAccounts"
            :cards="twitterCards"
            :avatar-urls="twitterAvatarUrls"
            groups-teleport-target="#twitter-monitor-task-groups-anchor"
            @tasks-change="handleTasksChange"
          />
          <TwitterPastPostsView
            v-else-if="activeTabId === 'past'"
            ref="pastPostsViewRef"
            :fetching="pastFormRef?.busy"
            :selected-account-id="selectedTwitterAccountId"
            :cards="twitterCards"
            :avatar-urls="twitterAvatarUrls"
          />
          <div v-else-if="activeTabId === 'history'" class="twitter-monitor-page__history-toolbar">
            <div class="twitter-monitor-page__history-tools-left">
              <span class="twitter-monitor-page__history-max-label">
                {{ $t('ui.app.text.telegram_monitor_history_max_records_label') }}
              </span>
              <div class="input-wrapper suffix-input settings-inline-input-shell twitter-monitor-page__history-max-input">
                <input
                  :value="chatRecordMaxDraft"
                  type="text"
                  class="no-border"
                  inputmode="numeric"
                  spellcheck="false"
                  :placeholder="TWITTER_MONITOR_CHAT_RECORD_DEFAULT_MAX_TEXT"
                  :disabled="chatRecordSettingsLoading || chatRecordSettingsSaving"
                  @input="handleChatRecordMaxInput"
                  @keydown.enter.prevent="saveChatRecordMax"
                />
                <span class="suffix settings-inline-input-shell__suffix twitter-monitor-page__history-max-input-suffix">
                  {{ $t('ui.app.text.telegram_monitor_history_max_records_suffix') }}
                </span>
              </div>
              <button
                type="button"
                class="twitter-monitor-page__history-btn"
                :disabled="!canSaveChatRecordMax"
                @click="saveChatRecordMax"
              >
                {{ $t('ui.app.text.settings_position_data_save_button') }}
              </button>
            </div>
            <div class="twitter-monitor-page__history-tools-right">
              <button
                type="button"
                class="twitter-monitor-page__history-btn twitter-monitor-page__history-btn--danger"
                :disabled="chatRecordClearing || chatHistoryLoading"
                @click="handleClearChatRecords"
              >
                {{ $t('ui.app.text.twitter_monitor_history_clear_button') }}
              </button>
              <button
                type="button"
                class="twitter-monitor-page__history-btn"
                :disabled="chatHistoryLoading"
                @click="chatHistoryViewRef?.refresh?.()"
              >
                {{ $t('ui.app.text.telegram_monitor_capture_refresh_button') }}
              </button>
            </div>
          </div>
          <MonitorArchiveStorageNote
            v-if="activeTabId === 'history'"
            notice-key="ui.app.text.twitter_monitor_history_footer_notice"
            :usage="formattedChatRecordStorageUsage"
          />
        </div>
      </section>

      <TwitterPastForm
        v-if="activeTabId === 'past' && pastPublisher"
        ref="pastFormRef"
        :key="pastPublisher.twitter_card_id"
        :path="pastPath(pastPublisher.twitter_card_id)"
        :selected-account-id="selectedTwitterAccountId"
        :publisher="pastPublisher"
        :balance="pastPostsViewRef.balance"
      />

      <TwitterMonitorChatHistoryView
        v-if="activeTabId === 'history'"
        ref="chatHistoryViewRef"
        :selected-account-id="selectedTwitterAccountId"
        :cards="twitterCards"
        :avatar-urls="twitterAvatarUrls"
        @generate-card-from-history="handleGenerateCardFromHistory"
        @loading-change="chatHistoryLoading = Boolean($event)"
        @locate-task="handleLocateTwitterMonitorTask"
        @storage-usage-change="handleChatRecordStorageUsageChange"
      />
    </template>
    <section v-else class="trade-panel twitter-monitor-page__loading">
      {{ $t('ui.app.text.loading') }}
    </section>
    <TwitterRemoteStopNotice v-if="!twitterMonitorEnabled" :pending="twitterMonitorRemoteStopPending" />
  </div>
</template>

<style scoped src="../socialMedia/twitterMonitorTabs.css"></style>
<style scoped>
.twitter-monitor-page__main {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.twitter-monitor-page__workspace {
  --twitter-monitor-accent: var(--text-primary);
  display: flex;
  flex-direction: column;
  gap: 0;
  order: 1;
  padding: 10px 4px 0;
  overflow: visible;
}

.twitter-monitor-page__task-groups-anchor {
  order: 2;
  width: 100%;
}

.twitter-monitor-page__tab-content {
  padding: 10px 14px 14px;
}

.social-monitor-order-panel > .twitter-monitor-page__tab-content {
  padding-inline: var(--order-entry-content-inset);
}

.twitter-monitor-page__history-toolbar {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  min-height: 24px;
}

.twitter-monitor-page__history-tools-left,
.twitter-monitor-page__history-tools-right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.twitter-monitor-page__history-tools-left {
  flex: 1 1 auto;
  margin-right: auto;
}

.twitter-monitor-page__history-max-label {
  color: var(--text-secondary);
  font-size: 12px;
  white-space: nowrap;
}

.twitter-monitor-page__history-max-input {
  flex: 0 0 120px;
  width: 120px;
  min-height: 24px;
  padding: 3px 8px 3px 10px;
}

.twitter-monitor-page__history-max-input :deep(input) {
  height: auto;
  font-size: 12px;
  line-height: 1.2;
  text-align: right;
}

.twitter-monitor-page__history-max-input-suffix {
  display: inline-flex;
  align-items: center;
  height: 100%;
  margin-left: 4px;
  color: var(--text-secondary);
  font-size: 11px;
  flex-shrink: 0;
}

.twitter-monitor-page__history-btn {
  min-height: 24px;
  padding: 3px 8px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.twitter-monitor-page__history-btn:hover:not(:disabled) {
  color: var(--accent-gold);
  border-color: var(--accent-gold);
}

.twitter-monitor-page__history-btn--danger:hover:not(:disabled) {
  color: var(--accent-red);
  border-color: var(--accent-red);
}

.twitter-monitor-page__history-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.twitter-monitor-page__loading {
  padding: 18px;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.5;
  text-align: center;
}

@media (max-width: 780px) {
  .twitter-monitor-page__history-toolbar,
  .twitter-monitor-page__history-tools-left,
  .twitter-monitor-page__history-tools-right {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
