<script setup>
import { computed, onActivated, onDeactivated, ref } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import ApiAccountDetailPanel from '@/components/account/apiKeys/ApiAccountDetailPanel.vue'
import ApiAccountLayoutPanel from '@/components/account/apiKeys/ApiAccountLayoutPanel.vue'
import ApiAccountModeGuideDialog from '@/components/account/apiKeys/ApiAccountModeGuideDialog.vue'
import ApiAccountSetupPanel from '@/components/account/apiKeys/ApiAccountSetupPanel.vue'
import { useBaseData } from '@/composables/app/useBaseData'
import { useToast } from '@/composables/shared/useToast'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { demoManagedAccounts } from '@/websiteDemo/tradingData'
import {
  createApiAccount,
  deleteApiAccount,
  fetchApiAccounts,
  saveApiAccountLayout,
  updateApiAccount,
} from '@/components/account/apiKeys/apiAccountService'
import {
  API_ACCOUNT_NETWORK,
  collectAccountIdentityCandidates,
  normalizeApiAccountIdInput,
} from '@/components/account/apiKeys/apiAccountDefinitions'
import {
  getApiAccountModeGuideRows,
  recordModeGuideLiveAddition,
} from '@/components/account/apiKeys/apiAccountModeGuide'

const { loadAccounts } = useBaseData()
const { addToast } = useToast()

let layoutRowSeq = 0

const selectedAccountRef = ref('')
const managedAccounts = ref([])
const layoutRows = ref([])
const layoutInitialized = ref(false)
const selectedAccountId = ref('')
const loadingApiAccounts = ref(false)
const accountStorageErrorKey = ref('')
const savingLayout = ref(false)
const modeGuideQueue = ref([])
const tradingAccountsActive = ref(true)
const activeModeGuide = computed(() => tradingAccountsActive.value ? modeGuideQueue.value[0] : null)
let modeGuideSequence = 0

onActivated(() => { tradingAccountsActive.value = true })
onDeactivated(() => { tradingAccountsActive.value = false })

const enqueueModeGuide = (exchangeId, automatic, network) => {
  if (!getApiAccountModeGuideRows(exchangeId)) return
  const requireReading =
    automatic && network === API_ACCOUNT_NETWORK.LIVE && recordModeGuideLiveAddition(exchangeId) === 1
  modeGuideQueue.value.push({ id: ++modeGuideSequence, exchangeId, automatic, requireReading })
}

const openModeGuide = (exchangeId) => enqueueModeGuide(exchangeId, false)
const dismissModeGuide = () => modeGuideQueue.value.shift()

const createLayoutRow = (items = []) => ({
  id: `api-account-row-${Date.now()}-${layoutRowSeq++}`,
  items: [...items],
  align: 'left',
})

const normalizeLayoutRows = (rows) =>
  (Array.isArray(rows) ? rows : []).map((row) => ({
    ...row,
    items: Array.isArray(row?.items) ? [...row.items] : [],
    align: row?.align === 'right' ? 'right' : 'left',
  }))

const allAccounts = computed(() => managedAccounts.value)
const allAccountIds = computed(() => allAccounts.value.map((account) => account.id))
const existingAccountIdentityList = computed(() => {
  const identities = new Set()
  allAccounts.value.forEach((account) => {
    collectAccountIdentityCandidates(account).forEach((identity) => identities.add(identity))
  })
  return [...identities]
})
const selectedAccount = computed(
  () => allAccounts.value.find((account) => account.id === selectedAccountId.value) || null,
)

const showApiAccountError = (error, fallbackKey = 'ui.app.text.api_accounts_save_failed') => {
  const detail = error?.response?.data?.detail
  switch (detail?.code) {
    case 'api_accounts_storage_corrupt':
    case 'api_accounts_storage_unreadable':
    case 'api_accounts_storage_sync_uncertain':
      accountStorageErrorKey.value = `ui.app.text.${detail.code}`
      return
    case 'api_accounts_storage_write_failed':
      window.alert(tGlobal('ui.app.text.api_accounts_storage_write_failed'))
      return
    default:
      window.alert(typeof detail === 'string' ? detail : tGlobal(fallbackKey))
  }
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
    align: row.align === 'right' ? 'right' : 'left',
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

const refreshManagedAccounts = async () => {
  loadingApiAccounts.value = true
  try {
    const snapshot = isWebsiteDemo ? demoManagedAccounts() : await fetchApiAccounts()
    managedAccounts.value = snapshot.accounts
    layoutRows.value = normalizeLayoutRows(snapshot.rows)
    layoutInitialized.value = true
    ensureLayoutRows()
    accountStorageErrorKey.value = ''
  } catch (error) {
    showApiAccountError(error, 'ui.app.text.api_accounts_load_failed')
  } finally {
    loadingApiAccounts.value = false
  }
}

const refreshVisibleAccounts = async () => {
  await loadAccounts(selectedAccountRef)
  ensureLayoutRows()
  if (selectedAccountId.value && !allAccountIds.value.includes(selectedAccountId.value)) {
    selectedAccountId.value = ''
  }
}

const reloadAccounts = async () => {
  await refreshManagedAccounts()
  if (!accountStorageErrorKey.value) await refreshVisibleAccounts()
}

onMounted(reloadAccounts)

const persistLayoutRows = async (rows) => {
  if (savingLayout.value) return
  const normalizedRows = normalizeLayoutRows(rows)
  savingLayout.value = true
  try {
    const savedRows = await saveApiAccountLayout(normalizedRows)
    layoutRows.value = savedRows.length ? normalizeLayoutRows(savedRows) : normalizedRows
    await refreshVisibleAccounts()
  } catch (error) {
    showApiAccountError(error)
  } finally {
    savingLayout.value = false
  }
}

const handleAddAccount = async (account) => {
  const normalizedId = normalizeApiAccountIdInput(account?.accountId || account?.id)
  if (!normalizedId) return
  try {
    const result = await createApiAccount({
      ...account,
      id: normalizedId,
      accountId: normalizedId,
    })
    enqueueModeGuide(result.account.exchangeId, true, result.account.network)
    managedAccounts.value = [
      ...managedAccounts.value.filter((item) => item.accountId !== result.account.accountId),
      result.account,
    ]
    layoutRows.value = result.rows.length
      ? normalizeLayoutRows(result.rows)
      : normalizeLayoutRows(layoutRows.value)
    selectedAccountId.value = result.account.id
    await refreshVisibleAccounts()
  } catch (error) {
    const code = error?.response?.data?.detail?.code
    if (code === 'API_ACCOUNT_WITHDRAWAL_ENABLED') {
      const message = tGlobal('ui.app.text.api_accounts_withdrawal_enabled')
      addToast({
        preference: 'api_withdrawal',
        title: tGlobal('ui.app.text.api_accounts_withdrawal_warning_title'),
        message,
        type: 'warning',
        size: 'normal',
        duration: 8000,
      })
      window.alert(message)
      return
    }
    if (code === 'API_ACCOUNT_WITHDRAWAL_UNVERIFIED') {
      window.alert(tGlobal('ui.app.text.api_accounts_withdrawal_unverified'))
      return
    }
    showApiAccountError(error)
  }
}

const handleAddRow = async () => {
  await persistLayoutRows([...layoutRows.value, createLayoutRow()])
}

const handleDeleteRow = async (rowId) => {
  const nextRows = layoutRows.value.filter((row) => {
    if (row.id !== rowId) return true
    return Array.isArray(row.items) && row.items.length > 0
  })
  await persistLayoutRows(nextRows.length ? nextRows : [createLayoutRow()])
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
    align: targetRow.align === 'right' ? 'right' : 'left',
    items: nextItems,
  }
  await persistLayoutRows(rowsWithoutAccount)
}

const replaceManagedAccount = (updatedAccount) => {
  managedAccounts.value = managedAccounts.value.map((account) =>
    account.accountId === updatedAccount.accountId ? updatedAccount : account,
  )
}

const handleRenameAccount = async ({ accountId, nickname }) => {
  const currentAccount = selectedAccount.value
  if (!currentAccount) return
  try {
    replaceManagedAccount(await updateApiAccount(accountId, { nickname }))
    await refreshVisibleAccounts()
  } catch (error) {
    showApiAccountError(error)
  }
}

const handleUpdateNetwork = async ({ accountId, network }) => {
  const currentAccount = selectedAccount.value
  if (!currentAccount) return
  try {
    const updated = await updateApiAccount(accountId, { isDemo: network === API_ACCOUNT_NETWORK.DEMO })
    if (!updated) return
    replaceManagedAccount(updated)
    await refreshVisibleAccounts()
  } catch (error) {
    showApiAccountError(error)
  }
}

const handleUpdateTradingPanelVisibility = async ({ accountId, tradingPanelVisible }) => {
  if (!accountId) return
  try {
    replaceManagedAccount(await updateApiAccount(accountId, { tradingPanelVisible }))
    await refreshVisibleAccounts()
  } catch (error) {
    showApiAccountError(error)
  }
}

const handleDeleteAccount = async (accountId) => {
  const currentAccount = managedAccounts.value.find((account) => account.accountId === accountId)
  if (!currentAccount) return
  try {
    const result = await deleteApiAccount(accountId, currentAccount.network === API_ACCOUNT_NETWORK.DEMO)
    if (!result) return
    managedAccounts.value = managedAccounts.value.filter((account) => account.accountId !== accountId)
    layoutRows.value = result.rows.length
      ? normalizeLayoutRows(result.rows)
      : normalizeLayoutRows(
          layoutRows.value.map((row) => ({
            ...row,
            items: (Array.isArray(row.items) ? row.items : []).filter((item) => item !== currentAccount.id),
          })),
        )
    if (selectedAccountId.value === currentAccount.id) selectedAccountId.value = ''
    await refreshVisibleAccounts()
  } catch (error) {
    showApiAccountError(error)
  }
}
</script>

<template>
  <div class="account-management-trading-platform">
    <div v-if="accountStorageErrorKey">
      <p role="alert">{{ tGlobal(accountStorageErrorKey) }}</p>
      <button class="action-btn" type="button" :disabled="loadingApiAccounts" @click="reloadAccounts">
        {{ tGlobal('ui.app.text.api_accounts_retry_load') }}
      </button>
    </div>
    <template v-else>
      <ApiAccountSetupPanel
        v-if="!isWebsiteDemo"
        :existing-account-ids="existingAccountIdentityList"
        :mode-guide-open="Boolean(activeModeGuide)"
        @add-account="handleAddAccount"
        @open-mode-guide="openModeGuide"
      />

      <ApiAccountModeGuideDialog
        v-if="!isWebsiteDemo && activeModeGuide"
        :key="activeModeGuide.id"
        :exchange-id="activeModeGuide.exchangeId"
        :automatic="activeModeGuide.automatic"
        :require-reading="activeModeGuide.requireReading"
        @dismiss="dismissModeGuide"
      />

      <ApiAccountLayoutPanel
        :rows="layoutRows"
        :accounts="allAccounts"
        :selected-account-id="selectedAccountId"
        @add-row="handleAddRow"
        @delete-row="handleDeleteRow"
        @select-account="selectedAccountId = $event"
        @move-account="handleMoveAccount"
        @update-trading-panel-visibility="handleUpdateTradingPanelVisibility"
      />

      <ApiAccountDetailPanel
        v-if="selectedAccount"
        :account="selectedAccount"
        @rename-account="handleRenameAccount"
        @update-network="handleUpdateNetwork"
        @delete-account="handleDeleteAccount"
      />
    </template>
  </div>
</template>

<style scoped>
.account-management-trading-platform {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
</style>
