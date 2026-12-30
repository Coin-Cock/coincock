<script setup>
import { computed, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { normalizeApiAccountIdInput } from '@/components/account/apiKeys/apiAccountDefinitions'
import SocialAccountDetailPanel from '@/components/account/socialAccounts/SocialAccountDetailPanel.vue'
import SocialAccountLayoutPanel from '@/components/account/socialAccounts/SocialAccountLayoutPanel.vue'
import TwitterAccountSetupPanel from '@/components/account/socialAccounts/TwitterAccountSetupPanel.vue'
import { getMonitorCredentialErrorMessage } from './monitorCredentialErrors'
import {
  createTwitterAccount,
  deleteTwitterAccount,
  fetchTwitterAccounts,
  saveTwitterAccountLayout,
  updateTwitterAccount,
} from '@/components/account/socialAccounts/twitterAccountService'
import { useTwitterMonitorLogSettings } from '@/composables/app/useTwitterMonitorLogSettings'
import { useTwitterMonitorRuntimeSettings } from '@/composables/app/useTwitterMonitorRuntimeSettings'

let layoutRowSeq = 0

const managedAccounts = ref([])
const layoutRows = ref([])
const layoutInitialized = ref(false)
const selectedAccountId = ref('')
const twitterAccountsLoading = ref(false)
const twitterLayoutSaving = ref(false)
const twitterServiceReadyForAccounts = ref(false)
const twitterServiceStarting = ref(false)

const {
  twitterMonitorEnabled,
  ensureTwitterMonitorRuntimeLoaded,
  setTwitterMonitorEnabled,
} = useTwitterMonitorRuntimeSettings()
const { ensureTwitterMonitorLogSettingsLoaded } = useTwitterMonitorLogSettings()

const createLayoutRow = (items = []) => ({
  id: `twitter-social-account-row-${Date.now()}-${layoutRowSeq++}`,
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

const getTwitterAccountErrorDetail = (error) => {
  const credentialMessage = getMonitorCredentialErrorMessage(error)
  if (credentialMessage) return credentialMessage
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object') return detail?.detail || detail?.code || JSON.stringify(detail)
  return String(error?.message || '')
}

const showTwitterAccountError = (error, fallbackKey = 'ui.app.text.social_accounts_twitter_save_failed') => {
  const detail = getTwitterAccountErrorDetail(error)
  const detailMessageKeyMap = {
    twitter_account_label_required: 'ui.app.text.social_accounts_twitter_label_required_alert',
    twitter_account_bearer_token_required: 'ui.app.text.social_accounts_twitter_bearer_token_required_alert',
    twitter_monitor_remote_stop_account_locked: 'ui.app.text.twitter_monitor_remote_stop_account_locked',
  }
  const messageKey = detailMessageKeyMap[detail]
  window.alert(messageKey ? tGlobal(messageKey) : detail || tGlobal(fallbackKey))
}

const ensureLayoutRows = () => {
  const ids = allAccountIds.value
  if (!ids.length) {
    if (!layoutRows.value.length) layoutRows.value = [createLayoutRow()]
    else layoutRows.value = normalizeLayoutRows(layoutRows.value)
    return
  }

  if (!layoutInitialized.value && !layoutRows.value.length) {
    layoutRows.value = [createLayoutRow()]
    layoutInitialized.value = true
  }

  const validIdSet = new Set(ids)
  const nextRows = layoutRows.value.map((row) => ({
    ...row,
    align: 'left',
    items: (Array.isArray(row.items) ? row.items : []).filter((item) => validIdSet.has(item)),
  }))
  const usedIds = new Set(nextRows.flatMap((row) => row.items))
  const missingIds = ids.filter((id) => !usedIds.has(id))

  if (!nextRows.length) nextRows.push(createLayoutRow())
  if (missingIds.length) {
    nextRows[nextRows.length - 1] = {
      ...nextRows[nextRows.length - 1],
      items: [...nextRows[nextRows.length - 1].items, ...missingIds],
    }
  }
  layoutRows.value = nextRows
}

const ensureTwitterMonitorServiceAvailable = async () => {
  await ensureTwitterMonitorRuntimeLoaded()
  if (twitterMonitorEnabled.value) {
    twitterServiceReadyForAccounts.value = true
    await ensureTwitterMonitorLogSettingsLoaded()
    return true
  }

  twitterServiceReadyForAccounts.value = false
  return false
}

const loadTwitterAccountsSnapshot = async () => {
  const snapshot = await fetchTwitterAccounts()
  managedAccounts.value = snapshot.accounts
  layoutRows.value = normalizeLayoutRows(snapshot.rows)
  layoutInitialized.value = true
  ensureLayoutRows()
  if (selectedAccountId.value && !allAccountIds.value.includes(selectedAccountId.value)) {
    selectedAccountId.value = allAccountIds.value[0] || ''
  }
}

const refreshTwitterAccounts = async () => {
  twitterAccountsLoading.value = true
  try {
    const available = await ensureTwitterMonitorServiceAvailable()
    if (!available) return
    await loadTwitterAccountsSnapshot()
  } catch (error) {
    showTwitterAccountError(error, 'ui.app.text.social_accounts_twitter_load_failed')
  } finally {
    twitterAccountsLoading.value = false
  }
}

const handleStartTwitterMonitorService = async () => {
  if (twitterServiceStarting.value) return
  twitterServiceStarting.value = true
  twitterAccountsLoading.value = true
  try {
    await setTwitterMonitorEnabled(true)
    await ensureTwitterMonitorLogSettingsLoaded()
    twitterServiceReadyForAccounts.value = true
    await loadTwitterAccountsSnapshot()
  } catch (error) {
    twitterServiceReadyForAccounts.value = false
    showTwitterAccountError(error)
  } finally {
    twitterAccountsLoading.value = false
    twitterServiceStarting.value = false
  }
}

const persistLayoutRows = async (rows) => {
  if (twitterLayoutSaving.value) return rows
  const normalizedRows = normalizeLayoutRows(rows)
  twitterLayoutSaving.value = true
  try {
    const savedRows = await saveTwitterAccountLayout(normalizedRows)
    layoutRows.value = savedRows.length ? normalizeLayoutRows(savedRows) : normalizedRows
    return layoutRows.value
  } catch (error) {
    showTwitterAccountError(error)
    return normalizedRows
  } finally {
    twitterLayoutSaving.value = false
  }
}

const replaceManagedAccount = (updatedAccount) => {
  managedAccounts.value = managedAccounts.value.map((account) =>
    account.accountId === updatedAccount.accountId ? updatedAccount : account,
  )
}

const handleAddAccount = async (account) => {
  const available = await ensureTwitterMonitorServiceAvailable()
  if (!available) return
  try {
    const createdAccount = await createTwitterAccount({
      bearerToken: account?.bearerToken,
      label: account?.label,
      enabled: true,
    })
    managedAccounts.value = [...managedAccounts.value, createdAccount]
    selectedAccountId.value = createdAccount.id
    ensureLayoutRows()
    await persistLayoutRows(layoutRows.value)
  } catch (error) {
    showTwitterAccountError(error)
  }
}

const handleAddRow = async () => {
  layoutRows.value = [...layoutRows.value, createLayoutRow()]
  await persistLayoutRows(layoutRows.value)
}

const handleDeleteRow = async (rowId) => {
  const nextRows = layoutRows.value.filter((row) => {
    if (row.id !== rowId) return true
    return Array.isArray(row.items) && row.items.length > 0
  })
  layoutRows.value = nextRows.length ? nextRows : [createLayoutRow()]
  await persistLayoutRows(layoutRows.value)
}

const handleMoveAccount = async ({ accountId, rowId, index }) => {
  if (!allAccountIds.value.includes(accountId)) return

  const rowsWithoutAccount = layoutRows.value.map((row) => ({
    ...row,
    items: (Array.isArray(row.items) ? row.items : []).filter((item) => item !== accountId),
  }))
  const targetRowIndex = rowsWithoutAccount.findIndex((row) => row.id === rowId)
  if (targetRowIndex < 0) return

  const targetRow = rowsWithoutAccount[targetRowIndex]
  const insertionIndex = Math.min(Math.max(Number(index) || 0, 0), targetRow.items.length)
  const nextItems = [...targetRow.items]
  nextItems.splice(insertionIndex, 0, accountId)
  rowsWithoutAccount[targetRowIndex] = {
    ...targetRow,
    align: 'left',
    items: nextItems,
  }
  layoutRows.value = rowsWithoutAccount
  await persistLayoutRows(rowsWithoutAccount)
}

const handleRenameAccount = async ({ accountId, nickname }) => {
  try {
    replaceManagedAccount(await updateTwitterAccount(accountId, { label: nickname }))
  } catch (error) {
    showTwitterAccountError(error)
  }
}

const handleUpdateEnabled = async ({ accountId, enabled }) => {
  try {
    replaceManagedAccount(await updateTwitterAccount(accountId, { enabled }))
  } catch (error) {
    showTwitterAccountError(error)
  }
}

const handleDeleteAccount = async (accountId) => {
  const currentAccount = selectedAccount.value
  if (!currentAccount) return
  try {
    const result = await deleteTwitterAccount(accountId)
    managedAccounts.value = managedAccounts.value.filter((account) => account.accountId !== accountId)
    layoutRows.value = result.rows.length
      ? normalizeLayoutRows(result.rows)
      : normalizeLayoutRows(
          layoutRows.value.map((row) => ({
            ...row,
            items: (Array.isArray(row.items) ? row.items : []).filter((item) => item !== accountId),
          })),
        )
    if (selectedAccountId.value === currentAccount.id) selectedAccountId.value = ''
    ensureLayoutRows()
  } catch (error) {
    if (getTwitterAccountErrorDetail(error) === 'twitter_monitor_remote_stop_account_locked') {
      await refreshTwitterAccounts()
    }
    showTwitterAccountError(error)
  }
}

onMounted(() => {
  return refreshTwitterAccounts()
})

watch(
  twitterMonitorEnabled,
  (enabled) => {
    if (enabled) {
      if (!twitterServiceReadyForAccounts.value) refreshTwitterAccounts()
      return
    }
    twitterServiceReadyForAccounts.value = false
  },
)
</script>

<template>
  <div class="twitter-social-accounts">
    <section
      v-if="!twitterServiceReadyForAccounts"
      class="trade-panel twitter-social-accounts__service-notice"
    >
      <div class="twitter-social-accounts__service-content">
        <h3 class="twitter-social-accounts__service-title">
          {{ $t('ui.app.text.social_accounts_twitter_service_notice_title') }}
        </h3>
        <p class="twitter-social-accounts__service-body">
          {{ $t('ui.app.text.social_accounts_twitter_service_notice_body') }}
        </p>
      </div>
      <button
        type="button"
        class="twitter-social-accounts__service-button"
        :disabled="twitterServiceStarting"
        @click="handleStartTwitterMonitorService"
      >
        {{ $t('ui.app.text.social_accounts_twitter_service_start_button') }}
      </button>
    </section>

    <TwitterAccountSetupPanel
      v-if="!isWebsiteDemo && twitterServiceReadyForAccounts"
      @add-account="handleAddAccount"
    />

    <SocialAccountLayoutPanel
      v-if="twitterServiceReadyForAccounts"
      :rows="layoutRows"
      :accounts="allAccounts"
      :selected-account-id="selectedAccountId"
      @add-row="handleAddRow"
      @delete-row="handleDeleteRow"
      @select-account="selectedAccountId = $event"
      @move-account="handleMoveAccount"
    />

    <SocialAccountDetailPanel
      v-if="twitterServiceReadyForAccounts && selectedAccount"
      :account="selectedAccount"
      :show-auth-action="false"
      @rename-account="handleRenameAccount"
      @update-enabled="handleUpdateEnabled"
      @delete-account="handleDeleteAccount"
    />
  </div>
</template>

<style scoped>
.twitter-social-accounts {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.twitter-social-accounts__service-notice {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 18px;
  padding: 18px;
}

.twitter-social-accounts__service-content {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.twitter-social-accounts__service-title {
  margin: 0;
  color: var(--text-primary);
  font-size: 15px;
  font-weight: 700;
  line-height: 1.35;
}

.twitter-social-accounts__service-body {
  margin: 0;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.7;
}

.twitter-social-accounts__service-button {
  align-self: center;
  min-height: 32px;
  padding: 0 18px;
  border: 1px solid var(--accent-gold);
  border-radius: 999px;
  background: color-mix(in srgb, var(--accent-gold) 12%, var(--bg-card));
  color: var(--accent-gold);
  font-size: 13px;
  font-weight: 700;
  line-height: 1;
  cursor: pointer;
}

.twitter-social-accounts__service-button:disabled {
  cursor: not-allowed;
  opacity: 0.58;
}
</style>
