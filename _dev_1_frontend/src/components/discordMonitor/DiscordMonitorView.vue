<script setup>
import { useKolHistory } from '@/components/kolHistory/useKolHistory'
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onDeactivated,
  ref,
  watch,
} from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import DiscordMonitorAccountSelector from '@/components/discordMonitor/DiscordMonitorAccountSelector.vue'
import DiscordMonitorChatHistoryView from '@/components/discordMonitor/DiscordMonitorChatHistoryView.vue'
import MonitorArchiveStorageNote from '@/components/socialMedia/MonitorArchiveStorageNote.vue'
import DiscordMonitorObjectCaptureView from '@/components/discordMonitor/DiscordMonitorObjectCaptureView.vue'
import DiscordMonitorTaskConfigView from '@/components/discordMonitor/DiscordMonitorTaskConfigView.vue'
import TelegramMonitorStatusCard from '@/components/telegramMonitor/TelegramMonitorStatusCard.vue'
import { fetchDiscordAccounts } from '@/components/account/socialAccounts/discordAccountService'
import {
  clearDiscordMonitorChatRecords,
  createDiscordMonitorCard,
  deleteDiscordMonitorCard,
  fetchDiscordMonitorCards,
  fetchDiscordMonitorChatRecordSettings,
  fetchDiscordMonitorTasks,
  saveDiscordMonitorChatRecordSettings,
  updateDiscordMonitorCard,
} from '@/components/discordMonitor/discordMonitorTaskService'
import { useSidebarNavigation } from '@/composables/app/useSidebarNavigation'
import { useDiscordMonitorLogSettings } from '@/composables/app/useDiscordMonitorLogSettings'
import { useDiscordMonitorRuntimeSettings } from '@/composables/app/useDiscordMonitorRuntimeSettings'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import {
  ACCOUNT_MANAGEMENT_SECTION_ID_DISCORD_SOCIAL,
  setPendingAccountManagementSection,
} from '@/constants/account/accountManagementSections'

const props = defineProps({ kolCardsOnly: Boolean })
const DISCORD_MONITOR_SELECTED_ACCOUNT_STORAGE_KEY = 'trade_discord_monitor_selected_account'
const DISCORD_MONITOR_ACTIVE_TAB_STORAGE_KEY = 'trade_discord_monitor_active_tab'
const DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX = 10000
const DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX_TEXT = String(DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX)
const DISCORD_MONITOR_TABS = Object.freeze([
  { id: 'capture', labelKey: 'ui.app.text.discord_monitor_tab_capture' },
  { id: 'tasks', labelKey: 'ui.app.text.discord_monitor_tab_tasks' },
  { id: 'history', labelKey: 'ui.app.text.discord_monitor_tab_history' },
])

const { selectNav } = useSidebarNavigation()
const {
  discordMonitorEnabled,
  discordMonitorRunning,
  discordMonitorRuntimeLoading,
  ensureDiscordMonitorRuntimeLoaded,
  setDiscordMonitorEnabled,
} = useDiscordMonitorRuntimeSettings()
const { ensureDiscordMonitorLogSettingsLoaded } = useDiscordMonitorLogSettings()

const discordAccounts = ref([])
const discordAccountRows = ref([])
const discordCards = ref({ guilds: [], channels: [], threads: [], members: [] })
const discordTasks = ref([])
const selectedDiscordAccountId = ref('')
const activeTabId = ref('capture')
const pageLoading = ref(false)
const pageDataLoaded = ref(false)
const serviceStarting = ref(false)
const chatHistoryLoading = ref(false)
const chatRecordSettingsLoading = ref(false)
const chatRecordSettingsSaving = ref(false)
const chatRecordClearing = ref(false)
const chatRecordMaxDraft = ref('')
const savedChatRecordMaxValue = ref(DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX)
const chatRecordStorageUsage = ref({ recordBytes: 0, mediaBytes: 0, totalBytes: 0 })
const captureViewRef = ref(null)
const taskConfigViewRef = ref(null)
const chatHistoryViewRef = ref(null)
let pageDataLoadSeq = 0
let discordAccountSnapshotLoadSeq = 0
let discordAccountPollingTimer = null
let discordAccountPollingActive = false
let discordMonitorViewActive = false

const activeDiscordAccounts = computed(() =>
  discordAccounts.value.filter((account) => account.enabled !== false && account.connected),
)
const hasActiveDiscordAccounts = computed(() => activeDiscordAccounts.value.length > 0)
const hasSavedDiscordAccounts = computed(() => discordAccounts.value.length > 0)
const noActiveAccountTitleKey = computed(() =>
  hasSavedDiscordAccounts.value
    ? 'ui.app.text.discord_monitor_no_connected_account_title'
    : 'ui.app.text.discord_monitor_no_account_title',
)
const noActiveAccountBodyKey = computed(() =>
  hasSavedDiscordAccounts.value
    ? 'ui.app.text.discord_monitor_no_connected_account_body'
    : 'ui.app.text.discord_monitor_no_account_body',
)
const pageDataReady = computed(
  () =>
    discordMonitorEnabled.value &&
    discordMonitorRunning.value &&
    !discordMonitorRuntimeLoading.value,
)
const isDiscordRuntimeUnavailable = computed(
  () =>
    discordMonitorEnabled.value &&
    !discordMonitorRunning.value &&
    !discordMonitorRuntimeLoading.value,
)
const discordCardInUseIds = computed(() => {
  const ids = new Set()
  discordTasks.value.forEach((task) => {
    const target = String(task?.discord_target_card_id || '').trim()
    const sender = String(task?.discord_sender_card_id || '').trim()
    if (target) ids.add(target)
    if (sender) ids.add(sender)
  })
  return [...ids]
})
const canSaveChatRecordMax = computed(
  () =>
    !chatRecordSettingsLoading.value &&
    !chatRecordSettingsSaving.value &&
    Number(chatRecordMaxDraft.value || DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX) !==
      savedChatRecordMaxValue.value,
)
const formattedChatRecordStorageUsage = computed(() =>
  formatStorageSize(chatRecordStorageUsage.value.totalBytes),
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
    // ignore local persistence failures
  }
}

const readStoredActiveTab = () => {
  const stored = readStoredValue(DISCORD_MONITOR_ACTIVE_TAB_STORAGE_KEY)
  return DISCORD_MONITOR_TABS.some((tab) => tab.id === stored) ? stored : 'capture'
}

const normalizeChatRecordMaxDraft = (value) => {
  const digits = String(value ?? '').replace(/\D/g, '')
  if (!digits) return ''
  const numericValue = Number(digits)
  return String(
    Number.isFinite(numericValue) ? numericValue : DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX,
  )
}

const formatChatRecordMaxDraft = (value) => {
  const normalized = normalizeChatRecordMaxDraft(value)
  return Number(normalized || DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX) ===
    DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX
    ? ''
    : normalized
}

const formatStorageSize = (bytes) => {
  const size = Number(bytes || 0)
  if (!Number.isFinite(size) || size <= 0)
    return `0 ${tGlobal('ui.app.text.discord_monitor_storage_unit_kb')}`
  if (size < 1024) return `1 ${tGlobal('ui.app.text.discord_monitor_storage_unit_kb')}`
  const units = [
    tGlobal('ui.app.text.discord_monitor_storage_unit_kb'),
    tGlobal('ui.app.text.discord_monitor_storage_unit_mb'),
    tGlobal('ui.app.text.discord_monitor_storage_unit_gb'),
  ]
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
  const availableIds = new Set(activeDiscordAccounts.value.map((account) => account.id))
  const storedAccountId = readStoredValue(DISCORD_MONITOR_SELECTED_ACCOUNT_STORAGE_KEY)
  if (selectedDiscordAccountId.value && availableIds.has(selectedDiscordAccountId.value)) return
  selectedDiscordAccountId.value = availableIds.has(storedAccountId)
    ? storedAccountId
    : activeDiscordAccounts.value[0]?.id || ''
}

const applyDiscordAccountsSnapshot = (snapshot) => {
  discordAccounts.value = snapshot.accounts
  discordAccountRows.value = snapshot.rows
  syncSelectedAccount()
}

const clearPageData = () => {
  pageDataLoadSeq += 1
  discordAccountSnapshotLoadSeq += 1
  discordAccounts.value = []
  discordAccountRows.value = []
  discordCards.value = { guilds: [], channels: [], threads: [], members: [] }
  discordTasks.value = []
  selectedDiscordAccountId.value = ''
  pageLoading.value = false
  pageDataLoaded.value = false
}

const loadPageData = async () => {
  if (!pageDataReady.value) return
  const loadSeq = pageDataLoadSeq + 1
  const accountSnapshotLoadSeq = discordAccountSnapshotLoadSeq + 1
  pageDataLoadSeq = loadSeq
  discordAccountSnapshotLoadSeq = accountSnapshotLoadSeq
  pageLoading.value = true
  try {
    const [accountsSnapshot, cardsSnapshot, tasksSnapshot] = await Promise.all([
      fetchDiscordAccounts(),
      fetchDiscordMonitorCards(),
      fetchDiscordMonitorTasks(),
    ])
    if (loadSeq !== pageDataLoadSeq || !pageDataReady.value) return
    if (accountSnapshotLoadSeq === discordAccountSnapshotLoadSeq) {
      applyDiscordAccountsSnapshot(accountsSnapshot)
    }
    discordCards.value = cardsSnapshot
    discordTasks.value = tasksSnapshot.tasks
    pageDataLoaded.value = true
    startDiscordAccountPolling()
  } finally {
    if (loadSeq === pageDataLoadSeq) pageLoading.value = false
  }
}

const refreshDiscordAccounts = async ({ requirePollingActive = false } = {}) => {
  if (!pageDataReady.value) return
  const loadSeq = discordAccountSnapshotLoadSeq + 1
  discordAccountSnapshotLoadSeq = loadSeq
  const snapshot = await fetchDiscordAccounts()
  if (
    loadSeq !== discordAccountSnapshotLoadSeq ||
    !pageDataReady.value ||
    (requirePollingActive && (!discordAccountPollingActive || !discordMonitorViewActive))
  ) {
    return
  }
  applyDiscordAccountsSnapshot(snapshot)
}

const runDiscordAccountPollingTick = () => {
  refreshDiscordAccounts({ requirePollingActive: true }).catch(() => {})
}

const stopDiscordAccountPolling = () => {
  if (discordAccountPollingTimer) {
    clearInterval(discordAccountPollingTimer)
    discordAccountPollingTimer = null
  }
  discordAccountPollingActive = false
  discordAccountSnapshotLoadSeq += 1
}

const startDiscordAccountPolling = () => {
  if (
    discordAccountPollingActive ||
    !discordMonitorViewActive ||
    !pageDataLoaded.value ||
    !pageDataReady.value
  ) {
    return
  }
  discordAccountPollingActive = true
  runDiscordAccountPollingTick()
  discordAccountPollingTimer = setInterval(
    runDiscordAccountPollingTick,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.DISCORD_MONITOR_DATA),
  )
}

const restartDiscordAccountPolling = () => {
  if (!discordAccountPollingActive) return
  stopDiscordAccountPolling()
  startDiscordAccountPolling()
}

const handleDiscordAccountPollingSettingsUpdated = (event) => {
  const changedKeys = Array.isArray(event?.detail?.changedKeys) ? event.detail.changedKeys : []
  if (changedKeys.length && !changedKeys.includes(FRONTEND_POLLING_KEYS.DISCORD_MONITOR_DATA))
    return
  restartDiscordAccountPolling()
}

const refreshCards = async () => {
  const [cardsSnapshot, tasksSnapshot] = await Promise.all([
    fetchDiscordMonitorCards(),
    fetchDiscordMonitorTasks(),
  ])
  discordCards.value = cardsSnapshot
  discordTasks.value = tasksSnapshot.tasks
}

const handleStartService = async () => {
  if (serviceStarting.value) return
  serviceStarting.value = true
  try {
    await setDiscordMonitorEnabled(true)
    await ensureDiscordMonitorLogSettingsLoaded()
    await loadPageData()
  } finally {
    serviceStarting.value = false
  }
}

const handleGoDiscordAccounts = () => {
  setPendingAccountManagementSection(ACCOUNT_MANAGEMENT_SECTION_ID_DISCORD_SOCIAL)
  selectNav('api-keys')
}

const handleSelectTab = async (tabId) => {
  if (!DISCORD_MONITOR_TABS.some((tab) => tab.id === tabId)) return
  activeTabId.value = tabId
  if (tabId === 'capture') {
    await refreshCards()
    await nextTick()
    captureViewRef.value?.refreshCurrent?.()
  }
  if (tabId === 'tasks') {
    await nextTick()
    taskConfigViewRef.value?.refresh?.()
  }
  if (tabId === 'history') {
    await loadChatRecordSettings()
  }
}

const handleLocateDiscordTask = async (taskId) => {
  activeTabId.value = 'tasks'
  await nextTick()
  taskConfigViewRef.value?.focusTaskFromHistory?.(taskId)
}

const handleCreateCard = async ({ cardType, source, nickname }) => {
  await createDiscordMonitorCard({
    cardType,
    source,
    nickname,
    discordAccountId: selectedDiscordAccountId.value,
  })
  await refreshCards()
}

const handleRenameCard = async ({ discordCardId, nickname }) => {
  await updateDiscordMonitorCard(discordCardId, { nickname })
  await refreshCards()
}

const handleDeleteCard = async (discordCardId) => {
  try {
    await deleteDiscordMonitorCard(discordCardId)
    await refreshCards()
  } catch (error) {
    if (String(error?.response?.data?.detail || '').includes('discord_monitor_card_in_use')) {
      window.alert(tGlobal('ui.app.text.discord_monitor_card_delete_in_use'))
      return
    }
    throw error
  }
}

const handleChatRecordMaxInput = (event) => {
  const nextValue = normalizeChatRecordMaxDraft(event?.target?.value)
  chatRecordMaxDraft.value = nextValue
  if (event?.target) event.target.value = nextValue
}

const loadChatRecordSettings = async () => {
  chatRecordSettingsLoading.value = true
  try {
    const settings = await fetchDiscordMonitorChatRecordSettings()
    savedChatRecordMaxValue.value = Number(
      settings.maxRecords || DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX,
    )
    chatRecordMaxDraft.value = formatChatRecordMaxDraft(savedChatRecordMaxValue.value)
  } finally {
    chatRecordSettingsLoading.value = false
  }
}

const saveChatRecordMax = async () => {
  if (!canSaveChatRecordMax.value) return
  chatRecordSettingsSaving.value = true
  try {
    const settings = await saveDiscordMonitorChatRecordSettings({
      maxRecords: Number(chatRecordMaxDraft.value || DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX),
    })
    savedChatRecordMaxValue.value = Number(
      settings.maxRecords || DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX,
    )
    chatRecordMaxDraft.value = formatChatRecordMaxDraft(savedChatRecordMaxValue.value)
    chatHistoryViewRef.value?.refresh?.()
  } finally {
    chatRecordSettingsSaving.value = false
  }
}

const handleClearChatRecords = async () => {
  if (
    chatRecordClearing.value ||
    !window.confirm(tGlobal('ui.app.text.discord_monitor_history_clear_confirm'))
  )
    return
  chatRecordClearing.value = true
  try {
    await clearDiscordMonitorChatRecords()
    chatHistoryViewRef.value?.refresh?.()
  } finally {
    chatRecordClearing.value = false
  }
}

const kolTarget = useKolHistory()?.target
watch(activeTabId, (tabId) => persistStoredValue(DISCORD_MONITOR_ACTIVE_TAB_STORAGE_KEY, tabId))
watch(selectedDiscordAccountId, (accountId) => {
  if (!props.kolCardsOnly) persistStoredValue(DISCORD_MONITOR_SELECTED_ACCOUNT_STORAGE_KEY, accountId)
})
watch([discordMonitorEnabled, discordMonitorRunning, discordMonitorRuntimeLoading], ([enabled]) => {
  if (props.kolCardsOnly) return
  if (!enabled) {
    stopDiscordAccountPolling()
    clearPageData()
    return
  }
  if (pageDataReady.value) {
    loadPageData()
    startDiscordAccountPolling()
    return
  }
  stopDiscordAccountPolling()
})

onMounted(async () => {
  if (props.kolCardsOnly) {
    const target = kolTarget?.value
    try {
      discordCards.value = await fetchDiscordMonitorCards()
      selectedDiscordAccountId.value = discordCards.value.members.find(card =>
        card.discord_card_id === target?.card_id)?.discord_account_id || ''
    } catch {
      discordCards.value = { guilds: [], channels: [], threads: [], members: [] }
    } finally {
      pageDataLoaded.value = true
    }
    return
  }
  discordMonitorViewActive = true
  window.addEventListener(
    FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
    handleDiscordAccountPollingSettingsUpdated,
  )
  const target = kolTarget?.value
  activeTabId.value = target?.platform === 'discord' ? target.tab : readStoredActiveTab()
  await ensureDiscordMonitorRuntimeLoaded()
  await loadPageData()
  startDiscordAccountPolling()
  if (activeTabId.value === 'history') await loadChatRecordSettings().catch(() => {})
})

onActivated(() => {
  if (props.kolCardsOnly) return
  discordMonitorViewActive = true
  startDiscordAccountPolling()
})

onDeactivated(() => {
  discordMonitorViewActive = false
  stopDiscordAccountPolling()
})

onBeforeUnmount(() => {
  discordMonitorViewActive = false
  pageDataLoadSeq += 1
  stopDiscordAccountPolling()
  window.removeEventListener(
    FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
    handleDiscordAccountPollingSettingsUpdated,
  )
})
watch(pageDataLoaded, loaded => {
  const target = kolTarget?.value
  if (!props.kolCardsOnly && loaded && target?.platform === 'discord' && target.account_id) {
    selectedDiscordAccountId.value = target.account_id
  }
}, { flush: 'sync' })
defineExpose({ selectTab: handleSelectTab })
</script>

<template>
  <div class="discord-monitor-page__main">
    <section v-if="kolCardsOnly" class="trade-panel discord-monitor-page__workspace">
      <div class="discord-monitor-tabs-bar">
        <span class="discord-monitor-tab active first-tab">{{ $t('ui.app.text.discord_monitor_tab_capture') }}</span>
      </div>
      <div class="discord-monitor-page__tab-content">
        <DiscordMonitorObjectCaptureView v-if="pageDataLoaded" cards-only
          :cards="discordCards" :selected-account-id="selectedDiscordAccountId" />
        <span v-else>{{ $t('ui.app.text.loading') }}</span>
      </div>
    </section>
    <TelegramMonitorStatusCard
      v-else-if="!discordMonitorEnabled"
      title-key="ui.app.text.discord_account_service_notice_title"
      body-key="ui.app.text.discord_account_service_notice_body"
      button-key="ui.app.text.discord_account_service_start_button"
      :busy="serviceStarting"
      @action="handleStartService"
    />
    <TelegramMonitorStatusCard
      v-else-if="isDiscordRuntimeUnavailable"
      title-key="ui.app.text.discord_monitor_runtime_unavailable_title"
      body-key="ui.app.text.discord_monitor_runtime_unavailable_body"
      button-key="ui.app.text.discord_monitor_runtime_retry_button"
      :busy="serviceStarting"
      @action="handleStartService"
    />
    <TelegramMonitorStatusCard
      v-else-if="discordMonitorRunning && pageDataLoaded && !hasActiveDiscordAccounts"
      :title-key="noActiveAccountTitleKey"
      :body-key="noActiveAccountBodyKey"
      button-key="ui.app.text.discord_monitor_go_account_button"
      @action="handleGoDiscordAccounts"
    />
    <template v-else-if="discordMonitorRunning && hasActiveDiscordAccounts">
      <section class="trade-panel discord-monitor-page__workspace" :class="{ 'social-monitor-order-panel': activeTabId === 'tasks' }">
        <DiscordMonitorAccountSelector
          :accounts="activeDiscordAccounts"
          :rows="discordAccountRows"
          :selected-account-id="selectedDiscordAccountId"
          @select="selectedDiscordAccountId = $event"
        />
        <div class="discord-monitor-tabs-bar">
          <button
            v-for="(tab, index) in DISCORD_MONITOR_TABS"
            :key="tab.id"
            type="button"
            class="discord-monitor-tab"
            :class="{ active: activeTabId === tab.id, 'first-tab': index === 0 }"
            @click="handleSelectTab(tab.id)"
          >
            {{ $t(tab.labelKey) }}
          </button>
        </div>
        <div class="discord-monitor-page__tab-content">
          <DiscordMonitorObjectCaptureView
            v-if="activeTabId === 'capture'"
            ref="captureViewRef"
            :selected-account-id="selectedDiscordAccountId"
            :cards="discordCards"
            :in-use-card-ids="discordCardInUseIds"
            @create-card="handleCreateCard"
            @rename-card="handleRenameCard"
            @delete-card="handleDeleteCard"
          />
          <DiscordMonitorTaskConfigView
            v-else-if="activeTabId === 'tasks'"
            ref="taskConfigViewRef"
            :selected-account-id="selectedDiscordAccountId"
            :accounts="activeDiscordAccounts"
            :cards="discordCards"
            @tasks-change="discordTasks = $event.tasks || []"
          />
          <div v-else class="discord-monitor-page__history-toolbar">
            <div class="discord-monitor-page__history-controls">
              <label>{{ $t('ui.app.text.discord_monitor_history_max_records_label') }}</label>
              <input
                :value="chatRecordMaxDraft"
                type="text"
                inputmode="numeric"
                :placeholder="DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX_TEXT"
                :disabled="chatRecordSettingsLoading || chatRecordSettingsSaving"
                @input="handleChatRecordMaxInput"
                @keydown.enter.prevent="saveChatRecordMax"
              />
              <button type="button" :disabled="!canSaveChatRecordMax" @click="saveChatRecordMax">
                {{ $t('ui.app.text.discord_monitor_history_save_button') }}
              </button>
            </div>
            <div class="discord-monitor-page__history-controls">
              <button
                type="button"
                :disabled="chatRecordClearing || chatHistoryLoading"
                @click="handleClearChatRecords"
              >
                {{ $t('ui.app.text.discord_monitor_history_clear_button') }}
              </button>
              <button
                type="button"
                :disabled="chatHistoryLoading"
                @click="chatHistoryViewRef?.refresh?.()"
              >
                {{ $t('ui.app.text.discord_monitor_history_refresh_button') }}
              </button>
            </div>
          </div>
          <MonitorArchiveStorageNote
            v-if="activeTabId === 'history'"
            notice-key="ui.app.text.discord_monitor_history_media_delete_notice"
            :usage="formattedChatRecordStorageUsage"
          />
        </div>
      </section>
      <DiscordMonitorChatHistoryView
        v-if="activeTabId === 'history'"
        ref="chatHistoryViewRef"
        :selected-account-id="selectedDiscordAccountId"
        @loading-change="chatHistoryLoading = Boolean($event)"
        @locate-task="handleLocateDiscordTask"
        @storage-usage-change="chatRecordStorageUsage = $event"
      />
    </template>
    <section v-else class="trade-panel discord-monitor-page__loading">
      {{ $t('ui.app.text.discord_monitor_loading') }}
    </section>
  </div>
</template>

<style scoped src="./DiscordMonitorView.css"></style>
