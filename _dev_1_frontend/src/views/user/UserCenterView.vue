<script setup>
import { computed, inject, nextTick, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { systemPowerLocked } from '@/composables/app/systemPowerState'
import { useToast } from '@/composables/shared/useToast'
import { useUserCenterProfile } from '@/composables/user/useUserCenterProfile'
import AvatarRemoveButton from '@/components/shared/AvatarRemoveButton.vue'
import InlineEditActions from '@/components/shared/InlineEditActions.vue'
import NavigationDialogButton from '@/components/shared/NavigationDialogButton.vue'
import VisibilityIcon from '@/components/shared/VisibilityIcon.vue'
import AuthorizationManager from '@/components/user/authorization/AuthorizationManager.vue'
import TwoStepVerificationStatus from '@/components/user/authorization/TwoStepVerificationStatus.vue'
import UserCenterUpdate from '@/components/user/UserCenterUpdate.vue'
import UpdateInstallPreview from '@/components/user/UpdateInstallPreview.vue'
import { softwareUpdateJob } from '@/composables/app/useSoftwareUpdate'
import { authorizationState, serverAddress } from '@/services/api/connection'
import { isWebsiteDemo, websiteDemoLogo } from '@/websiteDemo/mode'

const ADDRESS_VISIBILITY_STORAGE_KEY = 'trade_user_center_address_visible'

function readAddressVisibility() {
  try {
    return localStorage.getItem(ADDRESS_VISIBILITY_STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

const { t } = useI18n()
const { addToast } = useToast()
const openAuthorizationLogin = inject('openAuthorizationLogin')
const displayedConnectionStatus = inject('displayedConnectionStatus')
const { open: riskReviewOpen, show: openRiskDisclosure } = inject('riskDisclosureReview')
const {
  avatarUrl, uploadedAvatarUrl, updateAvatarFromFile, removeAvatar, nickname, updateNickname,
} = useUserCenterProfile()
const avatarInputRef = ref(null)
const nicknameInput = ref(null)
const nicknameDraft = ref('')
const editingNickname = ref(false)
const savingNickname = ref(false)
const savingAvatar = ref(false)
const previewJob = ref(null)
const showAddress = ref(readAddressVisibility())
const parsedAddress = computed(() => serverAddress.value ? new URL(serverAddress.value) : null)
const displayHost = computed(() => parsedAddress.value?.hostname.replace(/^\[|\]$/g, ''))
const displayPort = computed(() => parsedAddress.value?.port || (parsedAddress.value?.protocol === 'http:' ? '80' : '443'))
const authorized = computed(() => authorizationState.value === 'authorized')
const statusLabel = computed(() => ({
  authorized: 'authorized',
  checking: 'checking',
  disconnected: 'verification_unavailable',
  revoked: 'authorization_revoked',
  unauthenticated: 'unauthorized',
}[authorizationState.value]))

watch([serverAddress, authorizationState], () => { previewJob.value = null })
watch(softwareUpdateJob, (job) => {
  if (job?.id !== previewJob.value?.id || job?.status !== 'downloaded') previewJob.value = null
})

function toggleAddressVisibility() {
  showAddress.value = !showAddress.value
  try {
    localStorage.setItem(ADDRESS_VISIBILITY_STORAGE_KEY, showAddress.value ? '1' : '0')
  } catch {
    // 本地存储不可用时，保留本次页面中的选择。
  }
}

async function editNickname() {
  nicknameDraft.value = nickname.value
  editingNickname.value = true
  await nextTick()
  nicknameInput.value?.select()
}

function cancelNickname() {
  if (!savingNickname.value) editingNickname.value = false
}

async function saveNickname() {
  if (savingNickname.value || systemPowerLocked.value) return
  savingNickname.value = true
  try {
    if (await updateNickname(nicknameDraft.value)) editingNickname.value = false
  } catch {
    addToast({
      title: t('ui.app.text.sidebar_user_center'),
      message: t('ui.app.text.user_center_nickname_save_failed'),
      type: 'error',
      size: 'small',
    })
  } finally {
    savingNickname.value = false
  }
}

const handleAvatarChange = async (event) => {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || savingAvatar.value || systemPowerLocked.value) return

  savingAvatar.value = true
  try {
    if (!(await updateAvatarFromFile(file))) return
    addToast({
      title: t('ui.app.text.sidebar_user_center'),
      message: t('ui.app.text.user_center_avatar_upload_success'),
      type: 'success',
      size: 'small',
    })
  } catch {
    addToast({
      title: t('ui.app.text.sidebar_user_center'),
      message: t('ui.app.text.user_center_image_upload_failed'),
      type: 'error',
      size: 'small',
    })
  } finally {
    savingAvatar.value = false
  }
}

async function handleAvatarRemove() {
  if (!uploadedAvatarUrl.value || savingAvatar.value || systemPowerLocked.value) return
  if (!window.confirm(t('ui.app.text.user_center_avatar_remove_confirm'))) return

  savingAvatar.value = true
  try {
    if (!(await removeAvatar())) return
    addToast({
      title: t('ui.app.text.sidebar_user_center'),
      message: t('ui.app.text.user_center_avatar_remove_success'),
      type: 'success',
      size: 'small',
    })
  } catch {
    addToast({
      title: t('ui.app.text.sidebar_user_center'),
      message: t('ui.app.text.user_center_avatar_remove_failed'),
      type: 'error',
      size: 'small',
    })
  } finally {
    savingAvatar.value = false
  }
}
</script>

<template>
  <div class="main-layout user-center" :inert="previewJob !== null">
    <section v-if="isWebsiteDemo" class="user-center__hero">
      <div class="user-center__avatar">
        <img :src="websiteDemoLogo" alt="" />
      </div>
      <div class="user-center__details">
        <span class="user-center__nickname">{{ $t('ui.website_demo.product') }}</span>
      </div>
    </section>
    <section v-else class="user-center__hero">
      <div class="user-center__avatar">
        <button
          class="user-center__avatar-select"
          type="button"
          :disabled="savingAvatar || systemPowerLocked"
          :title="$t('ui.app.text.user_center_avatar_upload_hint')"
          :aria-label="$t('ui.app.text.user_center_avatar_upload_hint')"
          @click="avatarInputRef?.click()"
        >
          <img :src="avatarUrl" alt="" />
        </button>
        <AvatarRemoveButton
          v-if="uploadedAvatarUrl"
          :disabled="savingAvatar || systemPowerLocked"
          :title="$t('ui.app.text.user_center_avatar_remove')"
          :aria-label="$t('ui.app.text.user_center_avatar_remove')"
          @click="handleAvatarRemove"
        />
      </div>
      <input
        ref="avatarInputRef"
        type="file"
        accept="image/*"
        hidden
        @change="handleAvatarChange"
      />
      <div class="user-center__details">
        <div class="user-center__name-row">
          <form v-if="editingNickname" class="user-center__nickname-editor" :aria-busy="savingNickname" @submit.prevent="saveNickname">
            <div class="input-wrapper user-center__nickname-input">
              <input
                ref="nicknameInput"
                v-model="nicknameDraft"
                class="no-border"
                required
                maxlength="32"
                :readonly="savingNickname"
                :aria-label="$t('ui.app.text.user_center_nickname_edit')"
                @keydown.esc="cancelNickname"
              />
            </div>
            <InlineEditActions
              :confirm-label="$t('ui.app.text.user_center_nickname_save')"
              :cancel-label="$t('ui.app.text.user_center_nickname_cancel')"
              @confirm="saveNickname"
              @cancel="cancelNickname"
            />
          </form>
          <button v-else type="button" class="user-center__nickname" :disabled="systemPowerLocked || !nickname" @click="editNickname">
            {{ nickname || $t('ui.authorization.product') }}
          </button>
          <div class="user-center__name-actions">
            <NavigationDialogButton
              trigger-class="user-center__risk-guide"
              :dialog-open="riskReviewOpen"
              :name="$t('ui.risk_disclosure.title')"
              data-power-control
              @click="openRiskDisclosure"
            />
            <button
              v-if="displayedConnectionStatus === 'disconnected'"
              class="compact-gold-action user-center__login"
              type="button"
              data-power-control
              @click="openAuthorizationLogin"
            >{{ $t('ui.authorization.login_button') }}</button>
          </div>
        </div>
        <div class="user-center__address">
          <span>{{ $t('ui.app.text.user_center_address_and_port') }}</span>
          <button
            class="user-center__address-toggle"
            type="button"
            data-power-control
            :disabled="!parsedAddress"
            :aria-label="t('ui.app.text.user_center_show_address_and_port')"
            :aria-pressed="showAddress"
            :title="t(showAddress ? 'ui.app.text.user_center_hide_address_and_port' : 'ui.app.text.user_center_show_address_and_port')"
            @click="toggleAddressVisibility"
          >
            <VisibilityIcon :visible="showAddress" />
          </button>
          <span v-if="!parsedAddress">{{ $t('ui.authorization.unknown') }}</span>
          <template v-else>
            <span class="user-center__address-value">{{ showAddress ? displayHost : t('ui.app.text.user_center_address_mask') }}</span>
            <span class="user-center__address-value">{{ showAddress ? displayPort : t('ui.app.text.user_center_address_mask') }}</span>
          </template>
          <UserCenterUpdate @preview="previewJob = $event" />
        </div>
        <div class="user-center__status">
          <span>{{ $t('ui.authorization.status') }}</span>
          <strong :class="{ 'is-authorized': authorized }">
            {{ $t(`ui.authorization.${statusLabel}`) }}
          </strong>
          <button
            v-if="!authorized && displayedConnectionStatus !== 'disconnected'"
            class="user-center__open-login"
            type="button"
            data-power-control
            @click="openAuthorizationLogin"
          >
            <span class="exclamation-icon" aria-hidden="true">{{ $t('ui.app.text.jump_hint_indicator') }}</span>
            {{ $t('ui.authorization.open_login') }}
          </button>
          <TwoStepVerificationStatus />
        </div>
      </div>
    </section>
    <AuthorizationManager v-if="!isWebsiteDemo && authorized" />
    <UpdateInstallPreview v-if="previewJob" :job="previewJob" @close="previewJob = null" />
  </div>
</template>

<style scoped>
.user-center { display: grid; gap: 16px; }
.user-center[inert] { opacity: 0.4; }
.user-center > * { min-width: 0; }
.user-center__hero {
  --avatar-size: 96px;
  --avatar-ring: 2.4px;
  display: flex;
  align-items: center;
  gap: 18px;
  min-height: 142px;
  padding: 0 18px;
  border: 1px solid var(--border-color);
  border-radius: 14px;
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.05), rgba(255, 255, 255, 0)),
    linear-gradient(135deg, rgba(148, 163, 184, 0.08), rgba(148, 163, 184, 0));
  box-shadow: var(--shadow-card);
}

.user-center__avatar {
  position: relative;
  width: var(--avatar-size);
  height: var(--avatar-size);
  flex: 0 0 var(--avatar-size);
  padding: 0;
  border: var(--avatar-ring) solid #000;
  border-radius: 50%;
  overflow: hidden;
  background: var(--bg-card);
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.12);
}

.user-center__avatar-select {
  display: block;
  width: 100%;
  height: 100%;
  padding: 0;
  border: none;
  background: transparent;
  cursor: pointer;
}

.user-center__avatar-select:focus-visible {
  outline: 2px solid var(--text-primary);
  outline-offset: -3px;
}

.user-center__avatar img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.user-center__details {
  flex: 1;
  display: grid;
  grid-template-rows: auto 1fr auto;
  align-items: center;
  gap: 5px;
  min-height: calc(var(--avatar-size) - 2 * var(--avatar-ring));
  min-width: 0;
  padding-block: 6px;
}

.user-center__name-row {
  --user-center-name-height: 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-width: 0;
}

.user-center__name-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.user-center__login {
  height: var(--user-center-name-height);
}

.user-center__name-row :deep(.user-center__risk-guide) {
  flex: 0 0 26px;
  width: 26px;
  height: 24px;
  padding: 0;
  background: transparent;
  border: 0;
  box-shadow: none;
}

.user-center__name-row :deep(.user-center__risk-guide svg) {
  width: 100%;
  height: 100%;
}

.user-center__name-row :deep(.user-center__risk-guide svg > path) {
  transform-box: view-box;
  transform-origin: center;
  transform: scale(1.45) translateX(0.84%);
}

.user-center__nickname,
.user-center__nickname-editor {
  font-size: 24px;
  font-weight: 650;
  line-height: 1;
}

.user-center__nickname {
  display: block;
  min-height: var(--user-center-name-height);
  align-content: center;
  background: transparent;
  border: 0;
  color: var(--text-primary);
  cursor: pointer;
  justify-self: start;
  padding: 0;
  max-width: 100%;
  overflow: clip;
  overflow-clip-margin: 4px;
  white-space: nowrap;
  text-overflow: ellipsis;
  text-box: trim-both cap alphabetic;
}

.user-center__nickname-editor,
.user-center__address,
.user-center__status {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.user-center__nickname-editor {
  height: 1cap;
}

.user-center__nickname-input {
  width: min(260px, 100%);
  height: 100%;
  min-width: 0;
  padding-inline: 8px;
}

.user-center__nickname-input input.no-border {
  font-size: 13px;
  line-height: 1;
}

.user-center__address,
.user-center__status {
  color: var(--text-secondary);
  font-size: 13px;
  flex-wrap: wrap;
}
.user-center__status { align-items: baseline; padding-block-end: 2px; }
.user-center__status > * { text-box: trim-end text alphabetic; }
.user-center__status strong { color: var(--text-primary); font-weight: 650; }
.user-center__status strong.is-authorized { color: var(--accent-green); }
.user-center__open-login {
  position: relative;
  margin-inline-start: 4px;
  padding: 0 0 0 11px;
  border: 0;
  background: transparent;
  color: var(--text-primary);
  font: inherit;
  text-decoration: underline solid;
  text-underline-offset: 2px;
  cursor: pointer;
}
.user-center__open-login .exclamation-icon { pointer-events: none; }

.user-center__address-toggle {
  display: inline-grid;
  place-items: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}
.user-center__address-toggle:not(:disabled):is(:hover, :focus-visible) { color: var(--accent-gold); }
.user-center__address-toggle:disabled { opacity: 0.55; cursor: default; }
.user-center__address-toggle svg { width: 13px; height: 13px; }

.user-center__address-value {
  padding: 3px 8px;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-card);
  color: var(--text-primary);
  overflow-wrap: anywhere;
}

@media (max-width: 720px) {
  .user-center__hero {
    min-height: 206px;
    padding: 0 16px;
  }
}
</style>
