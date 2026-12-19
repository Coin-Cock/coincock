<script setup>
import { computed, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import {
  buildSocialAccountParameterRows,
  getSocialAccountDeleteConfirmKeys,
} from '@/components/account/socialAccounts/socialAccountDefinitions'

const props = defineProps({
  account: { type: Object, required: true },
  showAuthAction: { type: Boolean, default: true },
  showAuthStatus: { type: Boolean, default: true },
})

const emit = defineEmits([
  'rename-account',
  'update-enabled',
  'logout-account',
  'reauthorize-account',
  'delete-account',
])

const titleEditing = ref(false)
const nicknameDraft = ref('')
const deleteConfirmPending = ref(false)

const wait = (milliseconds) =>
  new Promise((resolve) => {
    window.setTimeout(resolve, milliseconds)
  })

const accountId = computed(() => String(props.account?.accountId || props.account?.id || ''))
const accountPlatformId = computed(() => props.account?.platformId || props.account?.platform_id)
const isTwitterAccount = computed(() => String(accountPlatformId.value || '').trim().toLowerCase() === 'twitter')
const isDiscordAccount = computed(() => String(accountPlatformId.value || '').trim().toLowerCase() === 'discord')
const displayNickname = computed(
  () =>
    String(
      props.account?.nickname ||
        props.account?.name ||
        props.account?.accountId ||
        props.account?.id ||
        '',
    ).trim() || '--',
)
const parameterRows = computed(() => buildSocialAccountParameterRows(props.account, tGlobal))
const deleteConfirmKeys = computed(() => getSocialAccountDeleteConfirmKeys(accountPlatformId.value))
const monitorEnabled = computed(() => props.account?.enabled !== false)
const authorized = computed(() => Boolean(props.account?.authorized))
const monitorStatusText = computed(() => {
  if (monitorEnabled.value) return tGlobal('ui.app.text.social_accounts_monitor_status_enabled')
  if (isTwitterAccount.value) {
    return tGlobal('ui.app.text.social_accounts_twitter_monitor_status_disabled')
  }
  if (isDiscordAccount.value) return tGlobal('ui.app.text.discord_account_monitor_status_disabled')
  return tGlobal('ui.app.text.social_accounts_monitor_status_disabled')
})

watch(
  accountId,
  () => {
    titleEditing.value = false
    nicknameDraft.value = displayNickname.value
  },
  { immediate: true },
)

const startTitleEdit = () => {
  nicknameDraft.value = displayNickname.value
  titleEditing.value = true
}

const cancelTitleEdit = () => {
  titleEditing.value = false
  nicknameDraft.value = displayNickname.value
}

const saveTitleEdit = () => {
  const nextNickname = String(nicknameDraft.value || '').trim()
  if (!nextNickname) return
  emit('rename-account', { accountId: accountId.value, nickname: nextNickname })
  titleEditing.value = false
}

const handleDelete = async () => {
  if (deleteConfirmPending.value) return
  const firstConfirmed = window.confirm(
    tGlobal(deleteConfirmKeys.value.first, {
      p0: displayNickname.value,
    }),
  )
  if (!firstConfirmed) return
  deleteConfirmPending.value = true
  try {
    await wait(500)
    const secondConfirmed = window.confirm(
      tGlobal(deleteConfirmKeys.value.second, {
        p0: displayNickname.value,
      }),
    )
    if (!secondConfirmed) return
    emit('delete-account', accountId.value)
  } finally {
    deleteConfirmPending.value = false
  }
}

const handleToggleEnabled = () => {
  emit('update-enabled', {
    accountId: accountId.value,
    enabled: !monitorEnabled.value,
  })
}

const handleLogout = () => {
  emit('logout-account', accountId.value)
}

const handleReauthorize = () => {
  emit('reauthorize-account', accountId.value)
}
</script>

<template>
  <section class="trade-panel social-account-detail">
    <div class="social-account-detail__headline">
      <div class="social-account-detail__title-area">
        <template v-if="titleEditing">
          <div class="social-account-detail__title-edit-row">
            <div class="input-wrapper social-account-detail__title-input-shell">
              <input
                v-model="nicknameDraft"
                class="no-border social-account-detail__title-input"
                type="text"
                maxlength="48"
                @keydown.enter.prevent="saveTitleEdit"
                @keydown.esc.prevent="cancelTitleEdit"
              />
            </div>
            <button type="button" class="social-account-detail__save-btn" @click="saveTitleEdit">
              {{ $t('ui.app.text.api_accounts_save_button') }}
            </button>
            <button
              type="button"
              class="social-account-detail__save-btn social-account-detail__save-btn--danger-hover"
              @click="cancelTitleEdit"
            >
              {{ $t('ui.app.text.api_accounts_cancel_button') }}
            </button>
          </div>
        </template>
        <template v-else>
          <div class="social-account-detail__title-display">
            <h3 class="social-account-detail__title">{{ displayNickname }}</h3>
            <button
              type="button"
              class="social-account-detail__edit-btn"
              :title="$t('ui.app.text.api_accounts_edit_nickname_tooltip')"
              @click="startTitleEdit"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  fill-rule="evenodd"
                  clip-rule="evenodd"
                  d="m3.99 16.854-1.314 3.504a.75.75 0 0 0 .966.965l3.503-1.314a3 3 0 0 0 1.068-.687L18.36 9.175s-.354-1.061-1.414-2.122c-1.06-1.06-2.122-1.414-2.122-1.414L4.677 15.786a3 3 0 0 0-.687 1.068zm12.249-12.63 1.383-1.383c.248-.248.579-.406.925-.348.487.08 1.232.322 1.934 1.025.703.703.945 1.447 1.025 1.934.058.346-.1.677-.348.925L19.774 7.76s-.353-1.06-1.414-2.12c-1.06-1.062-2.121-1.415-2.121-1.415z"
                  fill="currentColor"
                />
              </svg>
            </button>
          </div>
        </template>
      </div>

      <div class="social-account-detail__actions">
        <button
          type="button"
          class="social-account-detail__delete-btn"
          @click="handleToggleEnabled"
        >
          {{
            monitorEnabled
              ? $t('ui.app.text.social_accounts_disable_monitor_button')
              : $t('ui.app.text.social_accounts_enable_monitor_button')
          }}
        </button>
        <button
          v-if="showAuthAction"
          type="button"
          class="social-account-detail__delete-btn"
          @click="authorized ? handleLogout() : handleReauthorize()"
        >
          {{
            authorized
              ? $t('ui.app.text.social_accounts_logout_button')
              : $t('ui.app.text.social_accounts_reauthorize_button')
          }}
        </button>
        <button type="button" class="social-account-detail__delete-btn" @click="handleDelete">
          {{ $t('ui.app.text.api_accounts_delete_button') }}
        </button>
      </div>
    </div>

    <div class="social-account-detail__body">
      <template v-if="showAuthStatus && !isTwitterAccount">
        <span class="social-account-detail__label">{{
          $t('ui.app.text.api_accounts_account_id_label')
        }}</span>
        <span class="social-account-detail__value">{{ account.accountId || account.id }}</span>
      </template>

      <span class="social-account-detail__label">{{
        $t('ui.app.text.social_accounts_monitor_status_label')
      }}</span>
      <span
        class="social-account-detail__value social-account-detail__status-value"
        :class="monitorEnabled ? 'is-positive' : 'is-negative'"
      >
        {{ monitorStatusText }}
      </span>

      <template v-if="!isTwitterAccount">
        <span class="social-account-detail__label">{{
          $t('ui.app.text.social_accounts_auth_status_label')
        }}</span>
        <span
          class="social-account-detail__value social-account-detail__status-value"
          :class="authorized ? 'is-positive' : 'is-negative'"
        >
          {{
            authorized
              ? $t('ui.app.text.social_accounts_auth_status_authorized')
              : $t('ui.app.text.social_accounts_auth_status_unauthorized')
          }}
        </span>
      </template>

      <template v-for="row in parameterRows" :key="row.key">
        <span class="social-account-detail__label">{{ row.label }}</span>
        <span class="social-account-detail__value social-account-detail__value--masked">
          <template v-if="row.valueParts?.length">
            <span
              v-for="part in row.valueParts"
              :key="part.key"
              :class="{ 'social-account-detail__phone-local-number': part.highlight }"
            >
              {{ part.text }}
            </span>
          </template>
          <template v-else>{{ row.value }}</template>
        </span>
      </template>

      <template v-if="isTwitterAccount">
        <span class="social-account-detail__label">{{
          $t('ui.app.text.api_accounts_account_id_label')
        }}</span>
        <span class="social-account-detail__value social-account-detail__value--id-muted">
          {{ account.accountId || account.id }}
        </span>
      </template>
    </div>
  </section>
</template>

<style scoped>
.social-account-detail {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 11px 18px 15px;
}

.social-account-detail__headline {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.social-account-detail__title-area {
  display: flex;
  align-items: center;
  min-width: 0;
  flex: 1 1 auto;
}

.social-account-detail__title-display,
.social-account-detail__title-edit-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.social-account-detail__title {
  margin: 0;
  color: var(--text-primary);
  font-size: 21px;
  line-height: 1.2;
  font-weight: 700;
}

.social-account-detail__edit-btn {
  width: 20px;
  height: 20px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: color 0.2s ease;
}

.social-account-detail__edit-btn:hover {
  color: var(--accent-gold);
}

.social-account-detail__edit-btn svg {
  width: 14px;
  height: 14px;
  display: block;
}

.social-account-detail__title-input-shell {
  width: min(260px, 100%);
  min-width: 0;
  height: auto;
  min-height: 0;
  padding: 3px 12px;
}

.social-account-detail__title-input {
  min-width: 0;
  height: auto;
  font-size: 14px;
  line-height: 1.2;
  font-weight: 700;
}

.social-account-detail__save-btn,
.social-account-detail__delete-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 0;
  padding: 3px 10px;
  border-radius: 6px;
  border: 1px solid var(--border-color);
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  font-family: inherit;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    color 0.2s ease,
    background-color 0.2s ease;
}

.social-account-detail__save-btn {
  width: 44px;
  min-width: 44px;
  padding: 3px 6px;
}

.social-account-detail__save-btn:hover {
  color: var(--accent-gold);
  border-color: var(--accent-gold);
}

.social-account-detail__save-btn--danger-hover:hover,
.social-account-detail__delete-btn:hover {
  color: var(--accent-red);
  border-color: var(--accent-red);
}

.social-account-detail__actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
}

.social-account-detail__body {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  column-gap: 24px;
  row-gap: 8px;
  font-size: 13px;
  line-height: 1.35;
}

.social-account-detail__label {
  color: var(--text-secondary);
  text-align: left;
  white-space: nowrap;
}

.social-account-detail__value {
  min-width: 0;
  color: var(--text-primary);
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.social-account-detail__value--masked {
  letter-spacing: 0;
}

.social-account-detail__value--id-muted {
  color: var(--text-tertiary);
  font-size: 12px;
}

.social-account-detail__phone-local-number {
  color: #3390ec;
}

.social-account-detail__status-value {
  font-weight: 700;
}

.social-account-detail__status-value.is-positive {
  color: #22c55e;
}

.social-account-detail__status-value.is-negative {
  color: #ef4444;
}

@media (max-width: 720px) {
  .social-account-detail__headline,
  .social-account-detail__actions {
    align-items: flex-start;
    justify-content: flex-start;
  }

  .social-account-detail__headline {
    flex-direction: column;
  }
}
</style>

