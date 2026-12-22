<script setup>
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { getVersion } from '@tauri-apps/api/app'
import { isTauri } from '@tauri-apps/api/core'
import loginLogo from '@/assets/images/coincock-login.webp'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import OutboundArrowIcon from '@/components/shared/OutboundArrowIcon.vue'
import AuthorizationLanguageMenu from './AuthorizationLanguageMenu.vue'
import { addressFromFields, authorizationState, pairConnection, serverAddress } from '@/services/api/connection'
import { verifyConnection } from '@/services/api/authorization'
import { isAppleWebBuild } from '@/services/api/clientPlatform'

const { t } = useI18n()
const emit = defineEmits(['open-home'])
const host = ref(isAppleWebBuild ? window.location.hostname : '')
const port = ref(isAppleWebBuild ? window.location.port || '62443' : '27841')
const code = ref('')
const error = ref('')
const busy = ref(false)
const releaseVersion = ref('')
if (import.meta.env.MODE === 'desktop' && isTauri()) {
  void getVersion()
    .then((version) => { releaseVersion.value = version })
    .catch(() => {})
}
let initialAuthorizationChecked = false
const errors = {
  INVALID_SERVER_ADDRESS: 'address_invalid',
  PAIR_CODE_INVALID: 'code_invalid',
  PAIR_RATE_LIMITED: 'rate_limited',
  BACKEND_CONNECTION_SAVE_FAILED: 'save_failed',
  BACKEND_PREVIOUS_CREDENTIAL_REVOKE_FAILED: 'previous_revoke_failed',
  BACKEND_AUTH_ORIGIN_MISMATCH: 'code_origin_mismatch',
  BACKEND_TLS_VERIFICATION_FAILED: 'tls_verification_failed',
}

watch(serverAddress, (address) => {
  if (!address) return
  const url = new URL(address)
  host.value = url.hostname
  port.value = url.port || (url.protocol === 'https:' ? '443' : '80')
}, { immediate: true })

function retryConnection() {
  return verifyConnection({ load: true })
}

watch(authorizationState, (state, previousState) => {
  if (initialAuthorizationChecked || state === 'checking') return
  initialAuthorizationChecked = true

  if (state === 'authorized' && previousState === undefined) {
    void retryConnection()
  }
}, { immediate: true })

function stripWhitespace(value) {
  return value.replace(/[\s\u200b]/gu, '')
}

function cleanInput(event) {
  const input = event.currentTarget
  const value = stripWhitespace(input.value)
  if (value !== input.value) {
    const cursor = stripWhitespace(input.value.slice(0, input.selectionStart)).length
    input.value = value
    input.setSelectionRange(cursor, cursor)
  }
  return value
}

function cleanPaste(event) {
  const input = event.currentTarget
  const text = event.clipboardData?.getData('text/plain') ?? ''
  const value = stripWhitespace(text)
  if (text === value) return input.value

  event.preventDefault()
  if (!value) return input.value

  const { selectionStart, selectionEnd, maxLength } = input
  const unselectedLength = input.value.length - (selectionEnd - selectionStart)
  const available = maxLength < 0 ? value.length : Math.max(0, maxLength - unselectedLength)
  input.setRangeText(value.slice(0, available), selectionStart, selectionEnd, 'end')
  return input.value
}

async function login() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const paired = await pairConnection(
      addressFromFields(host.value, port.value),
      code.value,
      () => window.confirm(t('ui.authorization.replace_confirm')),
      {
        title: t('ui.authorization.trust_title'),
        message: t('ui.authorization.trust_message'),
        confirm: t('ui.authorization.trust_confirm'),
        cancel: t('ui.authorization.trust_cancel'),
      },
    )
    if (!paired) return
    code.value = ''
    await verifyConnection()
    if (authorizationState.value === 'unauthenticated') error.value = 'ui.authorization.code_invalid'
  } catch (reason) {
    const key = errors[reason?.message || reason] || 'connection_failed'
    error.value = `ui.authorization.${key}`
    console.warn('[AUTH]', t(error.value))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="authorization-screen">
    <div class="authorization-screen__light" aria-hidden="true"></div>
    <a class="authorization-screen__website" href="https://coincock.app/" target="_blank" rel="noopener noreferrer">
      {{ t('ui.authorization.visit_website') }}
      <OutboundArrowIcon />
    </a>
    <div class="authorization-screen__brand">
      <img class="authorization-screen__logo" :src="loginLogo" :alt="t('ui.authorization.product')" />
      <span v-if="releaseVersion" class="authorization-screen__release-version">
        {{ t('ui.authorization.release_version', { version: releaseVersion }) }}
      </span>
    </div>
    <section class="authorization-screen__glass liquid-glass surface-rim-shadow">
      <AuthorizationLanguageMenu />
      <p v-if="authorizationState === 'checking'" role="status">{{ t('ui.authorization.checking') }}</p>
      <template v-else>
        <p v-if="authorizationState === 'revoked'" class="authorization-screen__notice authorization-screen__notice--revoked" role="alert">
          {{ t('ui.authorization.revoked_elsewhere') }}
        </p>
        <form class="authorization-screen__form" @submit.prevent="login">
          <div class="authorization-screen__endpoint">
            <div class="authorization-screen__field">
              <div class="authorization-screen__label">
                <label for="authorization-host">{{ t('ui.authorization.host') }}</label>
                <InfoIcon :title="t(isAppleWebBuild ? 'ui.authorization.web_host_tip' : 'ui.authorization.host_tip')" />
              </div>
              <input id="authorization-host" :value="host" :readonly="isAppleWebBuild" required spellcheck="false" autocapitalize="off"
                @input="host = cleanInput($event)" @paste="!isAppleWebBuild && (host = cleanPaste($event))" />
            </div>
            <div class="authorization-screen__field">
              <div class="authorization-screen__label">
                <label for="authorization-port">{{ t('ui.authorization.port') }}</label>
                <InfoIcon :title="t(isAppleWebBuild ? 'ui.authorization.web_host_tip' : 'ui.authorization.port_tip')" align="right" />
              </div>
              <input id="authorization-port" :value="port" :readonly="isAppleWebBuild" required inputmode="numeric" maxlength="5"
                @input="port = cleanInput($event)" @paste="!isAppleWebBuild && (port = cleanPaste($event))" />
            </div>
          </div>
          <div class="authorization-screen__field">
            <div class="authorization-screen__label authorization-screen__label--code">
              <label for="authorization-code">{{ t('ui.authorization.code') }}</label>
              <button type="button" class="authorization-screen__text-button authorization-screen__home" :disabled="busy" @click="emit('open-home')">
                <span>{{ t('ui.authorization.open_home') }}</span>
                <OutboundArrowIcon />
              </button>
            </div>
            <input id="authorization-code" :value="code" required maxlength="16384" spellcheck="false" autocomplete="off"
              @input="code = cleanInput($event)" @paste="code = cleanPaste($event)" />
          </div>
          <p v-if="error" class="authorization-screen__error" role="alert">{{ t(error) }}</p>
          <button class="authorization-screen__submit" type="submit" :disabled="busy">
            {{ t(busy ? 'ui.authorization.checking' : 'ui.authorization.sign_in') }}
          </button>
        </form>
        <div v-if="authorizationState === 'disconnected' || authorizationState === 'authorized'" class="authorization-screen__footer">
          <span v-if="authorizationState === 'disconnected'" role="status">{{ t('ui.authorization.disconnected') }}</span>
          <button type="button" class="authorization-screen__text-button authorization-screen__retry" :disabled="busy" @click="retryConnection">
            {{ t('ui.authorization.retry') }}
          </button>
        </div>
      </template>
    </section>
  </main>
</template>

<style scoped>
.authorization-screen {
  --authorization-logo-gap: 80px;
  min-height: calc(100dvh - var(--desktop-titlebar-height, 0px));
  display: grid;
  place-content: center;
  place-items: center;
  grid-template-columns: minmax(0, 505px);
  grid-template-rows: minmax(calc(var(--authorization-logo-gap) + 56px), 1fr) auto minmax(0, 1fr);
  position: relative;
  isolation: isolate;
  overflow: hidden;
  padding: 12px 24px;
  background:
    radial-gradient(ellipse at 19% 20%, #1b4249 0%, transparent 48%),
    radial-gradient(ellipse at 80% 82%, #263552 0%, transparent 52%),
    #11151e;
}

.authorization-screen__light {
  position: absolute;
  width: min(88vw, 960px);
  height: min(55vh, 480px);
  border-radius: 50%;
  transform: rotate(-24deg);
  background: radial-gradient(ellipse, #72cabc24 1%, #398b8912 43%, transparent 72%);
  pointer-events: none;
  z-index: -1;
}

.authorization-screen__brand {
  position: relative;
  align-self: stretch;
  width: 100%;
}

.authorization-screen__logo {
  position: absolute;
  inset-block-end: var(--authorization-logo-gap);
  inset-inline: 0;
  margin-inline: auto;
  max-width: min(46vw, 184px);
  max-height: calc(100% - var(--authorization-logo-gap));
  object-fit: contain;
  filter: drop-shadow(0 3px 4px rgb(0 0 0 / 32%));
}

.authorization-screen__release-version {
  position: absolute;
  inset-block-end: calc(var(--authorization-logo-gap) - 24px);
  inset-inline: 0;
  color: #d9e3ee;
  font-size: 13px;
  text-align: center;
}

.authorization-screen__website {
  position: absolute;
  inset-block-start: clamp(14px, 2.5vw, 24px);
  inset-inline-end: clamp(14px, 2.5vw, 24px);
  z-index: 2;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border: 1px solid color-mix(in srgb, currentColor 24%, transparent);
  border-radius: 999px;
  background: linear-gradient(135deg, rgb(255 255 255 / 12%), rgb(255 255 255 / 3%));
  box-shadow: inset 0 1px 0 rgb(255 255 255 / 14%), 0 5px 16px rgb(0 0 0 / 18%);
  color: #f2f6f8;
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
  transition: border-color 180ms ease, color 180ms ease;
}

.authorization-screen__website:is(:hover, :focus-visible) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.authorization-screen__glass {
  --authorization-footer-gap: clamp(14px, 2.4vw, 20px);
  --authorization-footer-text: #d9e3ee;
  width: 100%;
  padding: clamp(22px, 4vw, 36px);
  color: #f2f6f8;
  border-radius: 26px;
}

.authorization-screen__glass:has(.authorization-screen__footer) {
  padding-block-end: calc(var(--authorization-footer-gap) - 1px);
}

.authorization-screen__glass > :is(p, form, .authorization-screen__footer) {
  position: relative;
  z-index: 1;
}
.authorization-screen__form, .authorization-screen__field { display: grid; gap: 10px; }
.authorization-screen__form { gap: 20px; }
.authorization-screen__endpoint {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(124px, 1fr);
  align-items: end;
  gap: 12px;
}
.authorization-screen__label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 13px;
}
.authorization-screen__label--code { align-items: baseline; }
.authorization-screen__field label { font-weight: 600; }
.authorization-screen__field input {
  min-width: 0;
  height: 42px;
  padding: 0 12px;
  color: inherit;
  border-radius: 10px;
  border: 1px solid #d4e4eb36;
  background: #0b172659;
}
.authorization-screen__field input:focus-visible { outline: 2px solid #90d8ca; outline-offset: 2px; }
.authorization-screen__submit {
  min-height: 44px;
  color: #102a2a;
  background: linear-gradient(105deg, #a6e2d2, #c3e6eb);
  border: 0;
  border-radius: 11px;
  font-weight: 700;
  cursor: pointer;
}
.authorization-screen__submit:hover { filter: brightness(1.08); }
.authorization-screen__submit:disabled { opacity: .6; cursor: wait; }
.authorization-screen__footer {
  display: flex;
  align-items: center;
  gap: 8px 12px;
  margin-block-start: var(--authorization-footer-gap);
  color: var(--authorization-footer-text);
  font-size: 13px;
  line-height: 1.6;
}
.authorization-screen__notice { margin: 0; font-size: 13px; line-height: 1.6; }
.authorization-screen__notice--revoked { margin-block-end: 18px; }
.authorization-screen__notice--revoked, .authorization-screen__error { color: #ff9b94; }
.authorization-screen__error { margin: 0; font-size: 13px; line-height: 1.6; }

:global(.is-mobile-client) .authorization-screen {
  --authorization-logo-gap: 28px;
  min-height: calc(100dvh - env(safe-area-inset-top) - env(safe-area-inset-bottom));
}

:global(.is-mobile-client) .authorization-screen :is(input, textarea) {
  font-size: 16px;
}
.authorization-screen__text-button {
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  font-weight: 700;
  text-decoration: underline;
  text-underline-offset: 2px;
  cursor: pointer;
}
.authorization-screen__home {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-inline-start: auto;
  font-weight: 400;
  text-align: end;
  text-decoration: none;
}
.authorization-screen__label--code > label,
.authorization-screen__home svg { flex: none; }
.authorization-screen__home > span {
  text-decoration: underline;
  text-underline-offset: 2px;
}
.authorization-screen__home:is(:hover, :focus-visible):enabled > span { text-decoration-thickness: 2px; }
.authorization-screen__text-button:disabled { opacity: .6; cursor: wait; }
.authorization-screen__retry {
  flex: none;
  margin-inline-start: auto;
  color: var(--accent-gold);
}

:global([data-theme='light']) .authorization-screen {
  background:
    radial-gradient(ellipse at 19% 20%, #b9e3d9 0%, transparent 50%),
    radial-gradient(ellipse at 80% 82%, #cddcf1 0%, transparent 56%),
    #edf3f7;
}
:global([data-theme='light']) .authorization-screen__logo {
  filter: drop-shadow(0 1px 1px rgb(35 49 66 / 58%)) drop-shadow(0 3px 4px rgb(35 49 66 / 18%));
}
:global([data-theme='light']) .authorization-screen__website {
  color: #334a57;
  background: linear-gradient(135deg, rgb(255 255 255 / 66%), rgb(255 255 255 / 27%));
  box-shadow: inset 0 1px 0 rgb(255 255 255 / 78%), 0 5px 16px rgb(41 68 95 / 12%);
}
:global([data-theme='light']) .authorization-screen__website:is(:hover, :focus-visible) {
  color: #775400;
}
:global([data-theme='light']) .authorization-screen__glass {
  --authorization-footer-text: #394c60;
  color: #1b313b;
}
:global([data-theme='light']) .authorization-screen__field input { border-color: #768c9f60; background: #ffffffa0; }
:global([data-theme='light']) .authorization-screen__notice--revoked,
:global([data-theme='light']) .authorization-screen__error { color: #a32934; }
</style>
