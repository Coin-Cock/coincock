<script setup>
import { computed, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import { updateDiscordAccount } from '@/components/account/socialAccounts/discordAccountService'

const props = defineProps({
  account: { type: Object, required: true },
})

const emit = defineEmits(['account-updated'])

const tokenEditing = ref(false)
const tokenDraft = ref('')
const tokenSaving = ref(false)
const membersIntentDraft = ref(false)
const membersIntentSaving = ref(false)

const accountId = computed(() => String(props.account?.accountId || props.account?.id || '').trim())
const tokenConfigured = computed(() => Boolean(props.account?.tokenConfigured))
const accountEnabled = computed(() => props.account?.enabled !== false)
const enableMembersIntent = computed(() => Boolean(props.account?.enableMembersIntent))
const connectionStatus = computed(() =>
  String(props.account?.status || '')
    .trim()
    .toLowerCase(),
)

const connectionStatusKey = computed(() => {
  if (!accountEnabled.value) return 'ui.app.text.discord_account_connection_status_disabled'
  if (!tokenConfigured.value) return 'ui.app.text.discord_account_connection_status_token_missing'
  if (props.account?.connected) return 'ui.app.text.discord_account_connection_status_connected'
  if (connectionStatus.value === 'connecting' || connectionStatus.value === 'reconnecting') {
    return 'ui.app.text.discord_account_connection_status_connecting'
  }
  if (connectionStatus.value === 'stopped')
    return 'ui.app.text.discord_account_connection_status_service_stopped'
  if (connectionStatus.value === 'failed')
    return 'ui.app.text.discord_account_connection_status_failed'
  return 'ui.app.text.discord_account_connection_status_disconnected'
})

const connectionStatusClass = computed(() => {
  if (props.account?.connected) return 'is-positive'
  if (!accountEnabled.value || !tokenConfigured.value || connectionStatus.value === 'failed')
    return 'is-negative'
  return 'is-warning'
})

const membersIntentStatusKey = computed(() =>
  enableMembersIntent.value
    ? 'ui.app.text.discord_account_enable_members_intent_enabled'
    : 'ui.app.text.discord_account_enable_members_intent_disabled',
)

const startTokenEdit = () => {
  tokenDraft.value = ''
  tokenEditing.value = true
}

const cancelTokenEdit = () => {
  tokenDraft.value = ''
  tokenEditing.value = false
}

const saveToken = async () => {
  const botToken = String(tokenDraft.value || '').trim()
  if (!botToken) {
    window.alert(tGlobal('ui.app.text.discord_account_bot_token_required_alert'))
    return
  }
  tokenSaving.value = true
  try {
    const updatedAccount = await updateDiscordAccount(accountId.value, { botToken })
    emit('account-updated', updatedAccount)
    cancelTokenEdit()
  } catch (error) {
    const detail = String(error?.response?.data?.detail || '').trim()
    const messageKey =
      detail === 'discord_bot_token_required'
        ? 'ui.app.text.discord_account_bot_token_required_alert'
        : 'ui.app.text.discord_account_save_failed'
    window.alert(tGlobal(messageKey))
  } finally {
    tokenSaving.value = false
  }
}

const saveMembersIntent = async () => {
  const nextValue = Boolean(membersIntentDraft.value)
  if (!accountId.value || nextValue === enableMembersIntent.value) return
  membersIntentSaving.value = true
  try {
    const updatedAccount = await updateDiscordAccount(accountId.value, {
      enableMembersIntent: nextValue,
    })
    membersIntentDraft.value = Boolean(updatedAccount?.enableMembersIntent)
    emit('account-updated', updatedAccount)
  } catch {
    membersIntentDraft.value = enableMembersIntent.value
    window.alert(tGlobal('ui.app.text.discord_account_save_failed'))
  } finally {
    membersIntentSaving.value = false
  }
}

watch(
  () => props.account?.enableMembersIntent,
  (value) => {
    membersIntentDraft.value = Boolean(value)
  },
  { immediate: true },
)

watch(accountId, () => {
  cancelTokenEdit()
  membersIntentDraft.value = enableMembersIntent.value
})
</script>

<template>
  <section class="trade-panel discord-account-connection">
    <header class="discord-account-connection__header">
      <h3>{{ $t('ui.app.text.discord_account_connection_title') }}</h3>
      <span class="discord-account-connection__status" :class="connectionStatusClass">
        {{ $t(connectionStatusKey) }}
      </span>
    </header>

    <div class="discord-account-connection__rows">
      <span>{{ $t('ui.app.text.discord_account_token_configuration_label') }}</span>
      <span :class="tokenConfigured ? 'is-positive' : 'is-negative'">
        {{
          tokenConfigured
            ? $t('ui.app.text.discord_account_token_configuration_ready')
            : $t('ui.app.text.discord_account_token_configuration_missing')
        }}
      </span>
      <span>{{ $t('ui.app.text.discord_account_connection_status_label') }}</span>
      <span :class="connectionStatusClass">{{ $t(connectionStatusKey) }}</span>
      <span>{{ $t('ui.app.text.discord_account_enable_members_intent_status_label') }}</span>
      <span :class="{ 'is-positive': enableMembersIntent }">
        {{ $t(membersIntentStatusKey) }}
      </span>
    </div>

    <label class="discord-account-connection__members-intent-toggle">
      <input
        v-model="membersIntentDraft"
        type="checkbox"
        :disabled="membersIntentSaving"
        @change="saveMembersIntent"
      />
      <span>{{ $t('ui.app.text.discord_account_enable_members_intent_label') }}</span>
    </label>
    <p class="discord-account-connection__members-intent-notice">
      {{ $t('ui.app.text.discord_account_enable_members_intent_notice') }}
    </p>

    <div v-if="tokenEditing" class="discord-account-connection__editor">
      <div
        class="input-wrapper settings-inline-input-shell discord-account-connection__input-shell"
      >
        <input
          v-model="tokenDraft"
          class="no-border"
          type="password"
          autocomplete="off"
          spellcheck="false"
          :disabled="tokenSaving"
          :placeholder="$t('ui.app.text.discord_account_bot_token_placeholder')"
          @keydown.enter.prevent="saveToken"
          @keydown.esc.prevent="cancelTokenEdit"
        />
      </div>
      <button type="button" :disabled="tokenSaving" @click="saveToken">
        {{ $t('ui.app.text.discord_account_save_bot_token_button') }}
      </button>
      <button type="button" :disabled="tokenSaving" @click="cancelTokenEdit">
        {{ $t('ui.app.text.discord_account_cancel_bot_token_button') }}
      </button>
    </div>
    <button
      v-else
      type="button"
      class="discord-account-connection__update-button"
      @click="startTokenEdit"
    >
      {{ $t('ui.app.text.discord_account_update_bot_token_button') }}
    </button>
  </section>
</template>

<style scoped>
.discord-account-connection {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px 18px;
}

.discord-account-connection__header,
.discord-account-connection__editor {
  display: flex;
  align-items: center;
  gap: 8px;
}

.discord-account-connection__header {
  justify-content: space-between;
}

.discord-account-connection h3 {
  margin: 0;
  color: var(--text-primary);
  font-size: 14px;
}

.discord-account-connection__status,
.discord-account-connection__rows span {
  font-size: 12px;
}

.discord-account-connection__rows {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 8px 16px;
}

.discord-account-connection__rows span:nth-child(odd) {
  color: var(--text-secondary);
}

.discord-account-connection__rows span:nth-child(even) {
  color: var(--text-primary);
}

.discord-account-connection .is-positive {
  color: var(--accent-green, #4caf50) !important;
}

.discord-account-connection .is-negative {
  color: var(--accent-red) !important;
}

.discord-account-connection .is-warning {
  color: var(--accent-gold) !important;
}

.discord-account-connection__members-intent-toggle {
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  gap: 7px;
  color: var(--text-primary);
  font-size: 12px;
  cursor: pointer;
}

.discord-account-connection__members-intent-toggle input {
  width: 14px;
  height: 14px;
  margin: 0;
  accent-color: #5865f2;
}

.discord-account-connection__members-intent-toggle input:disabled + span {
  cursor: not-allowed;
  opacity: 0.55;
}

.discord-account-connection__members-intent-notice {
  margin: -4px 0 0;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.discord-account-connection__input-shell {
  flex: 1 1 auto;
  min-width: 0;
  min-height: 32px;
  padding: 0 10px;
}

.discord-account-connection__input-shell input {
  height: 100%;
}

.discord-account-connection__editor button,
.discord-account-connection__update-button {
  min-height: 28px;
  padding: 4px 9px;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
  cursor: pointer;
}

.discord-account-connection__update-button {
  align-self: flex-start;
  border-color: #5865f2;
  color: #8f9bff;
}

.discord-account-connection__editor button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

@media (max-width: 620px) {
  .discord-account-connection__editor {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
