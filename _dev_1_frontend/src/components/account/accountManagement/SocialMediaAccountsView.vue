<script setup>
import { computed, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { normalizeApiAccountIdInput } from '@/components/account/apiKeys/apiAccountDefinitions'
import SocialAccountDetailPanel from '@/components/account/socialAccounts/SocialAccountDetailPanel.vue'
import SocialAccountLayoutPanel from '@/components/account/socialAccounts/SocialAccountLayoutPanel.vue'
import SocialAccountSetupPanel from '@/components/account/socialAccounts/SocialAccountSetupPanel.vue'
import TelegramAccountAuthModal from '@/components/account/socialAccounts/TelegramAccountAuthModal.vue'
import { getMonitorCredentialErrorMessage } from '@/components/account/socialAccounts/monitorCredentialErrors'
import {
  createTelegramAccount,
  deleteTelegramAccount,
  fetchTelegramAccounts,
  logoutTelegramAccount,
  normalizeTelegramAccountResponse,
  saveTelegramAccountLayout,
  startTelegramAuth,
  submitTelegramAuthCode,
  submitTelegramAuthPassword,
  updateTelegramAccount,
} from '@/components/account/socialAccounts/telegramAccountService'
import { useTelegramMonitorLogSettings } from '@/composables/app/useTelegramMonitorLogSettings'
import { useTelegramMonitorRuntimeSettings } from '@/composables/app/useTelegramMonitorRuntimeSettings'

let layoutRowSeq = 0

const managedAccounts = ref([])
const layoutRows = ref([])
const layoutInitialized = ref(false)
const selectedAccountId = ref('')
const telegramAccountsLoading = ref(false)
const telegramLayoutSaving = ref(false)
const telegramServiceReadyForAccounts = ref(false)
const telegramServiceStarting = ref(false)
const telegramAuthModalOpen = ref(false)
const telegramAuthStep = ref('phone')
const telegramAuthBusy = ref(false)
const telegramAuthPendingAccount = ref(null)
const telegramAuthTemporaryAccountId = ref('')
const telegramAuthCleanupTemporaryOnClose = ref(false)

const {
  telegramMonitorEnabled,
  ensureTelegramMonitorRuntimeLoaded,
  setTelegramMonitorEnabled,
} = useTelegramMonitorRuntimeSettings()
const { ensureTelegramMonitorLogSettingsLoaded } = useTelegramMonitorLogSettings()

const createLayoutRow = (items = []) => ({
  id: `social-account-row-${Date.now()}-${layoutRowSeq++}`,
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

const getTelegramAccountErrorDetail = (error) => {
  const credentialMessage = getMonitorCredentialErrorMessage(error)
  if (credentialMessage) return credentialMessage
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object') return detail?.detail || detail?.code || JSON.stringify(detail)
  return String(error?.message || '')
}

const showTelegramAccountError = (error, fallbackKey = 'ui.app.text.social_accounts_save_failed') => {
  window.alert(getTelegramAccountErrorDetail(error) || tGlobal(fallbackKey))
}

const isTelegramAuthCancelled = (error) => String(error?.message || '') === 'telegram_auth_cancelled'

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

const ensureTelegramMonitorServiceAvailable = async () => {
  await ensureTelegramMonitorRuntimeLoaded()
  if (telegramMonitorEnabled.value) {
    telegramServiceReadyForAccounts.value = true
    await ensureTelegramMonitorLogSettingsLoaded()
    return true
  }

  telegramServiceReadyForAccounts.value = false
  return false
}

const loadTelegramAccountsSnapshot = async () => {
  const snapshot = await fetchTelegramAccounts()
  managedAccounts.value = snapshot.accounts
  layoutRows.value = normalizeLayoutRows(snapshot.rows)
  layoutInitialized.value = true
  ensureLayoutRows()
  if (selectedAccountId.value && !allAccountIds.value.includes(selectedAccountId.value)) {
    selectedAccountId.value = allAccountIds.value[0] || ''
  }
}

const refreshTelegramAccounts = async () => {
  telegramAccountsLoading.value = true
  try {
    const available = await ensureTelegramMonitorServiceAvailable()
    if (!available) return
    await loadTelegramAccountsSnapshot()
  } catch (error) {
    showTelegramAccountError(error, 'ui.app.text.social_accounts_load_failed')
  } finally {
    telegramAccountsLoading.value = false
  }
}

const handleStartTelegramMonitorService = async () => {
  if (telegramServiceStarting.value) return
  telegramServiceStarting.value = true
  telegramAccountsLoading.value = true
  try {
    await setTelegramMonitorEnabled(true)
    await ensureTelegramMonitorLogSettingsLoaded()
    telegramServiceReadyForAccounts.value = true
    await loadTelegramAccountsSnapshot()
  } catch (error) {
    telegramServiceReadyForAccounts.value = false
    showTelegramAccountError(error)
  } finally {
    telegramAccountsLoading.value = false
    telegramServiceStarting.value = false
  }
}

onMounted(() => {
  return refreshTelegramAccounts()
})

watch(
  telegramMonitorEnabled,
  (enabled) => {
    if (enabled) {
      if (telegramServiceStarting.value) return
      if (!telegramServiceReadyForAccounts.value) {
        refreshTelegramAccounts()
      }
      return
    }
    telegramServiceReadyForAccounts.value = false
  },
)

const persistLayoutRows = async (rows) => {
  if (telegramLayoutSaving.value) return rows
  const normalizedRows = normalizeLayoutRows(rows)
  telegramLayoutSaving.value = true
  try {
    const savedRows = await saveTelegramAccountLayout(normalizedRows)
    layoutRows.value = savedRows.length ? normalizeLayoutRows(savedRows) : normalizedRows
    return layoutRows.value
  } catch (error) {
    showTelegramAccountError(error)
    return normalizedRows
  } finally {
    telegramLayoutSaving.value = false
  }
}

const cleanupTemporaryTelegramAccount = async (telegramAccountId) => {
  if (!telegramAccountId) return
  try {
    await deleteTelegramAccount(telegramAccountId)
  } catch {
    // 清理失败时保持静默，避免覆盖真正的授权失败原因。
  }
}

const replaceManagedAccount = (updatedAccount) => {
  managedAccounts.value = managedAccounts.value.map((account) =>
    account.accountId === updatedAccount.accountId ? updatedAccount : account,
  )
}

const resetTelegramAuthModal = () => {
  telegramAuthModalOpen.value = false
  telegramAuthStep.value = 'phone'
  telegramAuthBusy.value = false
  telegramAuthPendingAccount.value = null
  telegramAuthTemporaryAccountId.value = ''
  telegramAuthCleanupTemporaryOnClose.value = false
}

const applyAuthorizedTelegramAccount = async (authorizedAccount) => {
  const previousAccountId = telegramAuthTemporaryAccountId.value
  if (previousAccountId && previousAccountId !== authorizedAccount.accountId) {
    layoutRows.value = normalizeLayoutRows(
      layoutRows.value.map((row) => ({
        ...row,
        items: (Array.isArray(row.items) ? row.items : []).map((item) =>
          item === previousAccountId ? authorizedAccount.accountId : item,
        ),
      })),
    )
  }
  managedAccounts.value = [
    ...managedAccounts.value.filter(
      (item) => item.accountId !== authorizedAccount.accountId && item.accountId !== previousAccountId,
    ),
    authorizedAccount,
  ]
  selectedAccountId.value = authorizedAccount.id
  ensureLayoutRows()
  await persistLayoutRows(layoutRows.value)
  resetTelegramAuthModal()
}

const handleTelegramAuthResult = async (result) => {
  if (result?.status === 'authorized') {
    await applyAuthorizedTelegramAccount(normalizeTelegramAccountResponse(result.account || {}))
    return
  }
  if (result?.status === 'code_sent') {
    telegramAuthStep.value = 'code'
    return
  }
  if (result?.status === 'password_required') {
    telegramAuthStep.value = 'password'
    return
  }
  throw new Error('telegram_auth_status_invalid')
}

const confirmTelegramAuthFailure = (error, mode = 'code') => {
  const detail = getTelegramAccountErrorDetail(error) || tGlobal('ui.app.text.social_accounts_save_failed')
  const messageKey =
    mode === 'password'
      ? 'ui.app.text.social_accounts_telegram_auth_password_failed_confirm_param0'
      : 'ui.app.text.social_accounts_telegram_auth_code_failed_confirm_param0'
  const stayCurrentStep = window.confirm(tGlobal(messageKey, { p0: detail }))
  if (stayCurrentStep) {
    telegramAuthStep.value = mode === 'password' ? 'password' : 'code'
    return
  }
  telegramAuthStep.value = 'phone'
}

const ensureTelegramAuthTemporaryAccount = async () => {
  if (telegramAuthTemporaryAccountId.value) return telegramAuthTemporaryAccountId.value
  const account = telegramAuthPendingAccount.value
  const createdAccount = await createTelegramAccount({
    apiId: account?.params?.apiId,
    apiHash: account?.params?.apiHash,
    enabled: true,
  })
  telegramAuthTemporaryAccountId.value = createdAccount.accountId
  telegramAuthCleanupTemporaryOnClose.value = true
  return telegramAuthTemporaryAccountId.value
}

const closeTelegramAuthModal = async () => {
  if (telegramAuthBusy.value) return
  const temporaryAccountId = telegramAuthTemporaryAccountId.value
  const shouldCleanupTemporary = telegramAuthCleanupTemporaryOnClose.value
  resetTelegramAuthModal()
  if (shouldCleanupTemporary) {
    await cleanupTemporaryTelegramAccount(temporaryAccountId)
  }
}

const handleAddAccount = async (account) => {
  const available = await ensureTelegramMonitorServiceAvailable()
  if (!available) return
  telegramAuthPendingAccount.value = account
  telegramAuthTemporaryAccountId.value = ''
  telegramAuthCleanupTemporaryOnClose.value = false
  telegramAuthStep.value = 'phone'
  telegramAuthModalOpen.value = true
}

const handleReauthorizeAccount = async (accountId) => {
  const available = await ensureTelegramMonitorServiceAvailable()
  if (!available) return
  const account = allAccounts.value.find((item) => item.accountId === accountId || item.id === accountId)
  if (!account) return
  telegramAuthPendingAccount.value = account
  telegramAuthTemporaryAccountId.value = account.accountId || account.id
  telegramAuthCleanupTemporaryOnClose.value = false
  telegramAuthStep.value = 'phone'
  telegramAuthModalOpen.value = true
}

const handleSubmitTelegramPhone = async ({ phone }) => {
  if (telegramAuthBusy.value) return
  telegramAuthBusy.value = true
  try {
    const telegramAccountId = await ensureTelegramAuthTemporaryAccount()
    await handleTelegramAuthResult(await startTelegramAuth(telegramAccountId, { phone }))
  } catch (error) {
    if (!isTelegramAuthCancelled(error)) {
      showTelegramAccountError(error)
      telegramAuthStep.value = 'phone'
    }
  } finally {
    telegramAuthBusy.value = false
  }
}

const handleSubmitTelegramCode = async ({ code }) => {
  if (telegramAuthBusy.value || !telegramAuthTemporaryAccountId.value) return
  telegramAuthBusy.value = true
  try {
    await handleTelegramAuthResult(await submitTelegramAuthCode(telegramAuthTemporaryAccountId.value, code))
  } catch (error) {
    confirmTelegramAuthFailure(error, 'code')
  } finally {
    telegramAuthBusy.value = false
  }
}

const handleSubmitTelegramPassword = async ({ password }) => {
  if (telegramAuthBusy.value || !telegramAuthTemporaryAccountId.value) return
  telegramAuthBusy.value = true
  try {
    await handleTelegramAuthResult(await submitTelegramAuthPassword(telegramAuthTemporaryAccountId.value, password))
  } catch (error) {
    confirmTelegramAuthFailure(error, 'password')
  } finally {
    telegramAuthBusy.value = false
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
    replaceManagedAccount(await updateTelegramAccount(accountId, { label: nickname }))
  } catch (error) {
    showTelegramAccountError(error)
  }
}

const handleUpdateEnabled = async ({ accountId, enabled }) => {
  try {
    replaceManagedAccount(await updateTelegramAccount(accountId, { enabled }))
  } catch (error) {
    showTelegramAccountError(error)
  }
}

const handleLogoutAccount = async (accountId) => {
  if (!window.confirm(tGlobal('ui.app.text.social_accounts_telegram_logout_confirm'))) return
  try {
    replaceManagedAccount(await logoutTelegramAccount(accountId))
  } catch (error) {
    showTelegramAccountError(error)
  }
}

const handleDeleteAccount = async (accountId) => {
  const currentAccount = selectedAccount.value
  if (!currentAccount) return
  try {
    const result = await deleteTelegramAccount(accountId)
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
    showTelegramAccountError(error)
  }
}
</script>

<template>
  <div class="account-management-social-media">
    <section
      v-if="!telegramServiceReadyForAccounts"
      class="trade-panel social-account-telegram-service-notice"
    >
      <div class="social-account-telegram-service-notice__content">
        <h3 class="social-account-telegram-service-notice__title">
          {{ $t('ui.app.text.social_accounts_telegram_service_notice_title') }}
        </h3>
        <p class="social-account-telegram-service-notice__body">
          {{ $t('ui.app.text.social_accounts_telegram_service_notice_body') }}
        </p>
      </div>
      <button
        type="button"
        class="social-account-telegram-service-notice__button"
        :disabled="telegramServiceStarting"
        @click="handleStartTelegramMonitorService"
      >
        {{ $t('ui.app.text.social_accounts_telegram_service_start_button') }}
      </button>
    </section>

    <SocialAccountSetupPanel
      v-if="!isWebsiteDemo && telegramServiceReadyForAccounts"
      @add-account="handleAddAccount"
    />

    <TelegramAccountAuthModal
      v-if="!isWebsiteDemo && telegramAuthModalOpen"
      :step="telegramAuthStep"
      :busy="telegramAuthBusy"
      :initial-phone="telegramAuthPendingAccount?.phone || ''"
      @close="closeTelegramAuthModal"
      @submit-phone="handleSubmitTelegramPhone"
      @submit-code="handleSubmitTelegramCode"
      @submit-password="handleSubmitTelegramPassword"
    />

    <SocialAccountLayoutPanel
      v-if="telegramServiceReadyForAccounts"
      :rows="layoutRows"
      :accounts="allAccounts"
      :selected-account-id="selectedAccountId"
      @add-row="handleAddRow"
      @delete-row="handleDeleteRow"
      @select-account="selectedAccountId = $event"
      @move-account="handleMoveAccount"
    />

    <SocialAccountDetailPanel
      v-if="telegramServiceReadyForAccounts && selectedAccount"
      :account="selectedAccount"
      @rename-account="handleRenameAccount"
      @update-enabled="handleUpdateEnabled"
      @logout-account="handleLogoutAccount"
      @reauthorize-account="handleReauthorizeAccount"
      @delete-account="handleDeleteAccount"
    />
  </div>
</template>

<style scoped>
.account-management-social-media {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.social-account-telegram-service-notice {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 18px;
  padding: 18px;
}

.social-account-telegram-service-notice__content {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.social-account-telegram-service-notice__title {
  margin: 0;
  color: var(--text-primary);
  font-size: 15px;
  font-weight: 700;
  line-height: 1.35;
}

.social-account-telegram-service-notice__body {
  margin: 0;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.7;
}

.social-account-telegram-service-notice__button {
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
  transition: transform 0.2s ease, opacity 0.2s ease, background-color 0.2s ease;
}

.social-account-telegram-service-notice__button:hover:not(:disabled) {
  transform: translateY(-1px);
  background: color-mix(in srgb, var(--accent-gold) 18%, var(--bg-card));
}

.social-account-telegram-service-notice__button:disabled {
  cursor: not-allowed;
  opacity: 0.58;
}
</style>
