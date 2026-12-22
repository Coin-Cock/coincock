<script setup>
import { computed, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import {
  API_ACCOUNT_EXCHANGE_OPTIONS,
  API_ACCOUNT_NETWORK,
  buildApiAccountParameterRows,
} from '@/components/account/apiKeys/apiAccountDefinitions'

const props = defineProps({
  account: { type: Object, required: true },
})

const emit = defineEmits(['rename-account', 'update-network', 'delete-account'])

const titleEditing = ref(false)
const nicknameDraft = ref('')
const deleteConfirmPending = ref(false)

const wait = (milliseconds) =>
  new Promise((resolve) => {
    window.setTimeout(resolve, milliseconds)
  })

const accountId = computed(() => String(props.account?.accountId || props.account?.id || ''))
const displayNickname = computed(
  () => String(props.account?.nickname || props.account?.name || props.account?.accountId || props.account?.id || '').trim() || '--',
)
const isDemo = computed(() => props.account?.network === API_ACCOUNT_NETWORK.DEMO)
const exchangeName = computed(
  () => API_ACCOUNT_EXCHANGE_OPTIONS.find((option) => option.id === props.account.exchangeId)?.name,
)
const parameterRows = computed(() => buildApiAccountParameterRows(props.account))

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

const updateNetwork = (network) => {
  if (props.account?.network === network) return
  const networkLabelKey =
    network === API_ACCOUNT_NETWORK.DEMO
      ? 'ui.app.text.api_accounts_network_demo'
      : 'ui.app.text.api_accounts_network_live'
  const confirmed = window.confirm(
    tGlobal('ui.app.text.api_accounts_network_change_confirm_param0_param1', {
      p0: displayNickname.value,
      p1: tGlobal(networkLabelKey),
    }),
  )
  if (!confirmed) return
  emit('update-network', { accountId: accountId.value, network })
}

const handleDelete = async () => {
  if (deleteConfirmPending.value) return
  const targetId = accountId.value
  const targetNickname = displayNickname.value
  const firstConfirmed = window.confirm(
    tGlobal('ui.app.text.api_accounts_delete_confirm_first_param0', { p0: targetNickname }),
  )
  if (!firstConfirmed) return
  deleteConfirmPending.value = true
  try {
    await wait(500)
    const secondConfirmed = window.confirm(
      tGlobal('ui.app.text.api_accounts_delete_confirm_second_param0', { p0: targetNickname }),
    )
    if (!secondConfirmed) return
    emit('delete-account', targetId)
  } finally {
    deleteConfirmPending.value = false
  }
}
</script>

<template>
  <section class="trade-panel api-account-detail">
    <div class="api-account-detail__headline">
      <div class="api-account-detail__title-area">
        <template v-if="titleEditing">
          <div class="api-account-detail__title-edit-row">
            <div class="input-wrapper api-account-detail__title-input-shell">
              <input
                v-model="nicknameDraft"
                class="no-border api-account-detail__title-input"
                type="text"
                maxlength="48"
                @keydown.enter.prevent="saveTitleEdit"
                @keydown.esc.prevent="cancelTitleEdit"
              />
            </div>
            <button
              type="button"
              class="api-account-detail__save-btn"
              @click="saveTitleEdit"
            >
              {{ $t('ui.app.text.api_accounts_save_button') }}
            </button>
            <button
              type="button"
              class="api-account-detail__save-btn api-account-detail__save-btn--danger-hover"
              @click="cancelTitleEdit"
            >
              {{ $t('ui.app.text.api_accounts_cancel_button') }}
            </button>
          </div>
        </template>
        <template v-else>
          <div class="api-account-detail__title-display">
            <h3 class="api-account-detail__title">{{ displayNickname }}</h3>
            <button
              type="button"
              class="api-account-detail__edit-btn"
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

      <div class="api-account-detail__actions">
        <div class="api-account-detail__network-toggle">
          <button
            type="button"
            :class="{ 'is-active': !isDemo }"
            @click="updateNetwork(API_ACCOUNT_NETWORK.LIVE)"
          >
            {{ $t('ui.app.text.api_accounts_network_live') }}
          </button>
          <button
            type="button"
            :class="{ 'is-active': isDemo }"
            @click="updateNetwork(API_ACCOUNT_NETWORK.DEMO)"
          >
            {{ $t('ui.app.text.api_accounts_network_demo') }}
          </button>
        </div>

        <button
          type="button"
          class="api-account-detail__delete-btn"
          @click="handleDelete"
        >
          {{ $t('ui.app.text.api_accounts_delete_button') }}
        </button>
      </div>
    </div>

    <div class="api-account-detail__body">
      <span class="api-account-detail__label">{{ $t('ui.app.text.api_accounts_exchange_label') }}</span>
      <span class="api-account-detail__value">{{ exchangeName }}</span>

      <span class="api-account-detail__label">{{ $t('ui.app.text.api_accounts_account_id_label') }}</span>
      <span class="api-account-detail__value">{{ account.accountId || account.id }}</span>

      <template
        v-for="row in parameterRows"
        :key="row.key"
      >
        <span class="api-account-detail__label">{{ $t(row.labelKey) }}</span>
        <span class="api-account-detail__value api-account-detail__value--masked">{{ row.value }}</span>
      </template>
    </div>
  </section>
</template>

<style scoped>
.api-account-detail {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 11px 18px 15px;
}

.api-account-detail__headline {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.api-account-detail__title-area {
  display: flex;
  align-items: center;
  min-width: 0;
  flex: 1 1 auto;
}

.api-account-detail__title-display,
.api-account-detail__title-edit-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.api-account-detail__title {
  margin: 0;
  color: var(--text-primary);
  font-size: 21px;
  line-height: 1.2;
  font-weight: 700;
}

.api-account-detail__edit-btn {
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

.api-account-detail__edit-btn:hover {
  color: var(--accent-gold);
}

.api-account-detail__edit-btn svg {
  width: 14px;
  height: 14px;
  display: block;
}

.api-account-detail__title-input-shell {
  width: min(260px, 100%);
  min-width: 0;
  height: auto;
  min-height: 0;
  padding: 3px 12px;
}

.api-account-detail__title-input {
  min-width: 0;
  height: auto;
  font-size: 14px;
  line-height: 1.2;
  font-weight: 700;
}

.api-account-detail__save-btn,
.api-account-detail__delete-btn {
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

.api-account-detail__save-btn {
  width: 44px;
  min-width: 44px;
  padding: 3px 6px;
}

.api-account-detail__save-btn:hover {
  color: var(--accent-gold);
  border-color: var(--accent-gold);
}

.api-account-detail__save-btn--danger-hover:hover {
  color: var(--accent-red);
  border-color: var(--accent-red);
}

.api-account-detail__delete-btn:hover {
  color: var(--accent-red);
  border-color: var(--accent-red);
}

.api-account-detail__actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
}

.api-account-detail__network-toggle {
  box-sizing: border-box;
  position: relative;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  min-width: 120px;
  min-height: 0;
  border-radius: 6px;
  border: 1px solid var(--border-color);
  background: color-mix(in srgb, var(--bg-input) 80%, transparent);
  padding: 1px;
}

.api-account-detail__network-toggle button {
  box-sizing: border-box;
  flex: 1 1 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  white-space: nowrap;
  min-height: 0;
  min-width: 58px;
  margin: 0;
  padding: 3px 10px;
  border: none;
  border-radius: 5px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 11px;
  font-weight: 500;
  line-height: 1.2;
  cursor: pointer;
  user-select: none;
  transition: all 0.2s ease;
}

.api-account-detail__network-toggle button:hover {
  color: var(--text-primary);
}

.api-account-detail__network-toggle button.is-active {
  color: var(--text-primary);
  font-weight: 600;
  background: color-mix(in srgb, var(--text-primary) 12%, var(--bg-card));
  box-shadow:
    0 1px 3px rgba(0, 0, 0, 0.3),
    0 0 0 1px color-mix(in srgb, var(--border-color) 15%, transparent);
}

.api-account-detail__body {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  column-gap: 24px;
  row-gap: 8px;
  font-size: 13px;
  line-height: 1.35;
}

.api-account-detail__label {
  color: var(--text-secondary);
  text-align: left;
  white-space: nowrap;
}

.api-account-detail__value {
  min-width: 0;
  color: var(--text-primary);
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.api-account-detail__value--masked {
  letter-spacing: 0;
}

@media (max-width: 720px) {
  .api-account-detail__headline,
  .api-account-detail__actions {
    align-items: flex-start;
    justify-content: flex-start;
  }

  .api-account-detail__headline {
    flex-direction: column;
  }

}
</style>
