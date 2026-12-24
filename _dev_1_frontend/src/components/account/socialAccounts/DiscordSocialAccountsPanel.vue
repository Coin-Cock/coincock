<script setup>
import { computed, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { normalizeApiAccountIdInput } from '@/components/account/apiKeys/apiAccountDefinitions'
import DiscordAccountConnectionPanel from '@/components/account/socialAccounts/DiscordAccountConnectionPanel.vue'
import DiscordAccountSetupPanel from '@/components/account/socialAccounts/DiscordAccountSetupPanel.vue'
import SocialAccountDetailPanel from '@/components/account/socialAccounts/SocialAccountDetailPanel.vue'
import SocialAccountLayoutPanel from '@/components/account/socialAccounts/SocialAccountLayoutPanel.vue'
import { getMonitorCredentialErrorMessage } from './monitorCredentialErrors'
import {
  createDiscordAccount,
  deleteDiscordAccount,
  fetchDiscordAccounts,
  saveDiscordAccountLayout,
  updateDiscordAccount,
} from '@/components/account/socialAccounts/discordAccountService'
import { useDiscordMonitorLogSettings } from '@/composables/app/useDiscordMonitorLogSettings'
import { useDiscordMonitorRuntimeSettings } from '@/composables/app/useDiscordMonitorRuntimeSettings'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'

let layoutRowSeq = 0

const managedAccounts = ref([])
const layoutRows = ref([])
const layoutInitialized = ref(false)
const accountsLoaded = ref(false)
const selectedAccountId = ref('')
const accountsLoading = ref(false)
const layoutSaving = ref(false)
const serviceReadyForAccounts = ref(false)
const serviceStarting = ref(false)
let accountSnapshotRequestSeq = 0
let discordAccountPollingTimer = null
let discordAccountPollingActive = false

const {
  discordMonitorEnabled,
  discordMonitorRunning,
  ensureDiscordMonitorRuntimeLoaded,
  setDiscordMonitorEnabled,
} = useDiscordMonitorRuntimeSettings()
const { ensureDiscordMonitorLogSettingsLoaded } = useDiscordMonitorLogSettings()

const createLayoutRow = (items = []) => ({
  id: `discord-social-account-row-${Date.now()}-${layoutRowSeq++}`,
  items: [...items],
  align: 'left',
})

const normalizeLayoutRows = (rows) =>
  (Array.isArray(rows) ? rows : []).map((row) => ({
    ...row,
    items: Array.isArray(row?.items)
      ? row.items.map((item) => normalizeApiAccountIdInput(item)).filter(Boolean)
      : [],
    align: 'left',
  }))

const allAccounts = computed(() => managedAccounts.value)
const allAccountIds = computed(() => allAccounts.value.map((account) => account.id))
const selectedAccount = computed(
  () => allAccounts.value.find((account) => account.id === selectedAccountId.value) || null,
)
const shouldPollDiscordAccounts = computed(
  () => discordMonitorEnabled.value && discordMonitorRunning.value,
)

const getErrorCode = (error) => {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail.trim()
  if (detail && typeof detail === 'object') return String(detail?.code || '').trim()
  return ''
}

const showError = (error, fallbackKey = 'ui.app.text.discord_account_save_failed') => {
  const errorCode = getErrorCode(error)
  const detailKeyMap = {
    discord_bot_token_required: 'ui.app.text.discord_account_bot_token_required_alert',
  }
  window.alert(getMonitorCredentialErrorMessage(error) || tGlobal(detailKeyMap[errorCode] || fallbackKey))
}

const ensureLayoutRows = () => {
  const ids = allAccountIds.value
  if (!ids.length) {
    layoutRows.value = layoutRows.value.length
      ? normalizeLayoutRows(layoutRows.value)
      : [createLayoutRow()]
    return
  }
  if (!layoutInitialized.value && !layoutRows.value.length) {
    layoutRows.value = [createLayoutRow()]
    layoutInitialized.value = true
  }
  const validIds = new Set(ids)
  const rows = layoutRows.value.map((row) => ({
    ...row,
    align: 'left',
    items: (Array.isArray(row.items) ? row.items : []).filter((item) => validIds.has(item)),
  }))
  const usedIds = new Set(rows.flatMap((row) => row.items))
  const missingIds = ids.filter((id) => !usedIds.has(id))
  if (!rows.length) rows.push(createLayoutRow())
  if (missingIds.length) rows[rows.length - 1].items.push(...missingIds)
  layoutRows.value = rows
}

const syncServiceState = async () => {
  await ensureDiscordMonitorRuntimeLoaded()
  serviceReadyForAccounts.value = Boolean(discordMonitorEnabled.value)
  if (serviceReadyForAccounts.value) {
    await ensureDiscordMonitorLogSettingsLoaded()
  }
}

const invalidateAccountSnapshotRequests = () => {
  accountSnapshotRequestSeq += 1
}

const loadAccountsSnapshot = async ({ requirePollingActive = false } = {}) => {
  const requestSeq = accountSnapshotRequestSeq + 1
  accountSnapshotRequestSeq = requestSeq
  const snapshot = await fetchDiscordAccounts()
  if (
    requestSeq !== accountSnapshotRequestSeq ||
    (requirePollingActive && (!discordAccountPollingActive || !shouldPollDiscordAccounts.value))
  ) {
    return
  }
  managedAccounts.value = snapshot.accounts
  layoutRows.value = normalizeLayoutRows(snapshot.rows)
  layoutInitialized.value = true
  accountsLoaded.value = true
  ensureLayoutRows()
  if (selectedAccountId.value && !allAccountIds.value.includes(selectedAccountId.value)) {
    selectedAccountId.value = allAccountIds.value[0] || ''
  }
}

const refreshAccounts = async ({ fromPolling = false } = {}) => {
  if (fromPolling && !shouldPollDiscordAccounts.value) return
  accountsLoading.value = true
  try {
    if (!fromPolling) await syncServiceState()
    await loadAccountsSnapshot({ requirePollingActive: fromPolling })
  } catch (error) {
    if (!fromPolling) showError(error, 'ui.app.text.discord_account_load_failed')
  } finally {
    accountsLoading.value = false
  }
}

const runDiscordAccountPollingTick = () => {
  refreshAccounts({ fromPolling: true }).catch(() => {})
}

const stopDiscordAccountPolling = () => {
  if (discordAccountPollingTimer) {
    clearInterval(discordAccountPollingTimer)
    discordAccountPollingTimer = null
  }
  discordAccountPollingActive = false
  invalidateAccountSnapshotRequests()
}

const startDiscordAccountPolling = () => {
  if (discordAccountPollingActive || !shouldPollDiscordAccounts.value) return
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

const handleStartService = async () => {
  if (serviceStarting.value) return
  serviceStarting.value = true
  accountsLoading.value = true
  try {
    await setDiscordMonitorEnabled(true)
    await ensureDiscordMonitorLogSettingsLoaded()
    serviceReadyForAccounts.value = true
    await loadAccountsSnapshot()
  } catch (error) {
    serviceReadyForAccounts.value = false
    showError(error)
  } finally {
    accountsLoading.value = false
    serviceStarting.value = false
  }
}

const persistLayoutRows = async (rows) => {
  if (layoutSaving.value) return rows
  const normalizedRows = normalizeLayoutRows(rows)
  layoutSaving.value = true
  try {
    const savedRows = await saveDiscordAccountLayout(normalizedRows)
    layoutRows.value = savedRows.length ? normalizeLayoutRows(savedRows) : normalizedRows
    return layoutRows.value
  } catch (error) {
    showError(error)
    return normalizedRows
  } finally {
    layoutSaving.value = false
  }
}

const replaceManagedAccount = (updatedAccount) => {
  invalidateAccountSnapshotRequests()
  managedAccounts.value = managedAccounts.value.map((account) =>
    account.accountId === updatedAccount.accountId ? updatedAccount : account,
  )
}

const handleAddAccount = async (account) => {
  try {
    const createdAccount = await createDiscordAccount({
      botToken: account?.botToken,
      label: account?.label,
      enabled: true,
      enableMembersIntent: Boolean(account?.enableMembersIntent),
    })
    invalidateAccountSnapshotRequests()
    managedAccounts.value = [...managedAccounts.value, createdAccount]
    selectedAccountId.value = createdAccount.id
    ensureLayoutRows()
    await persistLayoutRows(layoutRows.value)
  } catch (error) {
    showError(error)
  }
}

const handleAddRow = async () => {
  layoutRows.value = [...layoutRows.value, createLayoutRow()]
  await persistLayoutRows(layoutRows.value)
}

const handleDeleteRow = async (rowId) => {
  const rows = layoutRows.value.filter((row) => row.id !== rowId || row.items.length > 0)
  layoutRows.value = rows.length ? rows : [createLayoutRow()]
  await persistLayoutRows(layoutRows.value)
}

const handleMoveAccount = async ({ accountId, rowId, index }) => {
  if (!allAccountIds.value.includes(accountId)) return
  const rows = layoutRows.value.map((row) => ({
    ...row,
    items: row.items.filter((item) => item !== accountId),
  }))
  const targetIndex = rows.findIndex((row) => row.id === rowId)
  if (targetIndex < 0) return
  const target = rows[targetIndex]
  target.items.splice(Math.min(Math.max(Number(index) || 0, 0), target.items.length), 0, accountId)
  layoutRows.value = rows
  await persistLayoutRows(rows)
}

const handleRenameAccount = async ({ accountId, nickname }) => {
  try {
    replaceManagedAccount(await updateDiscordAccount(accountId, { label: nickname }))
  } catch (error) {
    showError(error)
  }
}

const handleUpdateEnabled = async ({ accountId, enabled }) => {
  try {
    replaceManagedAccount(await updateDiscordAccount(accountId, { enabled }))
  } catch (error) {
    showError(error)
  }
}

const handleDeleteAccount = async (accountId) => {
  const currentAccount = selectedAccount.value
  if (!currentAccount) return
  try {
    const result = await deleteDiscordAccount(accountId)
    invalidateAccountSnapshotRequests()
    managedAccounts.value = managedAccounts.value.filter(
      (account) => account.accountId !== accountId,
    )
    layoutRows.value = result.rows.length
      ? normalizeLayoutRows(result.rows)
      : layoutRows.value.map((row) => ({
          ...row,
          items: row.items.filter((item) => item !== accountId),
        }))
    if (selectedAccountId.value === currentAccount.id) selectedAccountId.value = ''
    ensureLayoutRows()
  } catch (error) {
    showError(error)
  }
}

onMounted(() => {
  window.addEventListener(
    FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
    handleDiscordAccountPollingSettingsUpdated,
  )
  startDiscordAccountPolling()
  return refreshAccounts()
})

onActivated(startDiscordAccountPolling)

onDeactivated(stopDiscordAccountPolling)

onBeforeUnmount(() => {
  stopDiscordAccountPolling()
  window.removeEventListener(
    FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
    handleDiscordAccountPollingSettingsUpdated,
  )
})

watch([discordMonitorEnabled, discordMonitorRunning], ([enabled, running]) => {
  if (enabled) {
    if (!serviceReadyForAccounts.value) refreshAccounts()
    if (running) startDiscordAccountPolling()
    else stopDiscordAccountPolling()
    return
  }
  stopDiscordAccountPolling()
  serviceReadyForAccounts.value = false
  if (accountsLoaded.value) refreshAccounts()
})
</script>

<template>
  <div class="discord-social-accounts">
    <section
      v-if="!serviceReadyForAccounts"
      class="trade-panel discord-social-accounts__service-notice"
    >
      <div>
        <h3>{{ $t('ui.app.text.discord_account_service_notice_title') }}</h3>
        <p>{{ $t('ui.app.text.discord_account_service_notice_body') }}</p>
      </div>
      <button type="button" :disabled="serviceStarting" @click="handleStartService">
        {{ $t('ui.app.text.discord_account_service_start_button') }}
      </button>
    </section>

    <DiscordAccountSetupPanel v-if="!isWebsiteDemo && accountsLoaded" @add-account="handleAddAccount" />

    <SocialAccountLayoutPanel
      v-if="accountsLoaded"
      :rows="layoutRows"
      :accounts="allAccounts"
      :selected-account-id="selectedAccountId"
      @add-row="handleAddRow"
      @delete-row="handleDeleteRow"
      @select-account="selectedAccountId = $event"
      @move-account="handleMoveAccount"
    />

    <SocialAccountDetailPanel
      v-if="accountsLoaded && selectedAccount"
      :account="selectedAccount"
      :show-auth-action="false"
      :show-auth-status="false"
      @rename-account="handleRenameAccount"
      @update-enabled="handleUpdateEnabled"
      @delete-account="handleDeleteAccount"
    />
    <DiscordAccountConnectionPanel
      v-if="accountsLoaded && selectedAccount"
      :account="selectedAccount"
      @account-updated="replaceManagedAccount"
    />
  </div>
</template>

<style scoped>
.discord-social-accounts {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.discord-social-accounts__service-notice {
  display: flex;
  flex-direction: column;
  gap: 18px;
  padding: 18px;
}

.discord-social-accounts__service-notice h3,
.discord-social-accounts__service-notice p {
  margin: 0;
}

.discord-social-accounts__service-notice h3 {
  color: var(--text-primary);
  font-size: 15px;
}

.discord-social-accounts__service-notice p {
  margin-top: 8px;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.7;
}

.discord-social-accounts__service-notice button {
  align-self: center;
  min-height: 32px;
  padding: 0 18px;
  border: 1px solid var(--accent-gold);
  border-radius: 999px;
  background: color-mix(in srgb, var(--accent-gold) 12%, var(--bg-card));
  color: var(--accent-gold);
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}

.discord-social-accounts__service-notice button:disabled {
  cursor: not-allowed;
  opacity: 0.58;
}
</style>
