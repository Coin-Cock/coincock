<script setup>
import { computed, nextTick, onUnmounted, ref } from 'vue'
import i18n from '@/i18n'
import { tGlobal } from '@/i18n'
import { TELEGRAM_DIAL_CODE_OPTIONS } from '@/components/account/socialAccounts/telegramPhoneDialCodes'

const props = defineProps({
  step: { type: String, default: 'phone' },
  busy: { type: Boolean, default: false },
  initialPhone: { type: String, default: '' },
})

const emit = defineEmits(['close', 'submit-phone', 'submit-code', 'submit-password'])

const dialCodeOptions = TELEGRAM_DIAL_CODE_OPTIONS

const resolveBrowserDialCode = () => {
  if (typeof navigator === 'undefined') return ''
  const candidates = Array.isArray(navigator.languages) ? [...navigator.languages] : []
  if (navigator.language) candidates.push(navigator.language)

  for (const candidate of candidates) {
    const rawLocale = String(candidate || '').trim()
    if (!rawLocale) continue
    let regionCode = ''
    try {
      regionCode = String(new Intl.Locale(rawLocale).region || '').toUpperCase()
    } catch {
      regionCode = String(rawLocale.split('-')[1] || '').toUpperCase()
    }
    if (!regionCode) continue
    const match = dialCodeOptions.find((option) => option.regionCode === regionCode)
    if (match?.code) return match.code
  }
  return ''
}

const splitInitialPhone = (rawValue) => {
  const rawText = String(rawValue || '').trim()
  const digits = rawText.replace(/[^\d]/g, '')
  if (!digits) return { dialCode: '', phoneNumber: '' }
  const matchedOption = [...dialCodeOptions]
    .sort((left, right) => right.code.length - left.code.length)
    .find((option) => digits.startsWith(option.code))
  if (rawText.startsWith('+') && matchedOption) {
    return {
      dialCode: matchedOption.code,
      phoneNumber: digits.slice(matchedOption.code.length),
    }
  }
  return { dialCode: '', phoneNumber: digits }
}

const initialPhoneParts = splitInitialPhone(props.initialPhone)
const dialCode = ref(initialPhoneParts.dialCode || resolveBrowserDialCode())
const phoneNumber = ref(initialPhoneParts.phoneNumber)
const verificationCode = ref('')
const password = ref('')
const dialCodeMenuOpen = ref(false)
const dialMenuRef = ref(null)
const dialOptionRefs = new Map()
const phoneInputRef = ref(null)
const dragOffset = ref({ x: 0, y: 0 })
let isDragging = false
let startMouse = { x: 0, y: 0 }
let startOffset = { x: 0, y: 0 }

const dialCodeDisplayLocale = computed(() => {
  const locale = String(i18n.global.locale.value || 'zh-CN')
  if (locale === 'zh-MY') return 'zh-CN'
  return locale
})

const regionDisplayNames = computed(() => {
  try {
    return new Intl.DisplayNames([dialCodeDisplayLocale.value], { type: 'region' })
  } catch {
    return new Intl.DisplayNames(['en'], { type: 'region' })
  }
})

const getDialCodeLabel = (option) => {
  const localizedName = regionDisplayNames.value.of(option.regionCode)
  return localizedName && localizedName !== option.regionCode ? localizedName : option.sortName
}

const modalTitleKey = computed(() => {
  if (props.step === 'code') return 'ui.app.text.social_accounts_telegram_auth_code_title'
  if (props.step === 'password') return 'ui.app.text.social_accounts_telegram_auth_password_title'
  return 'ui.app.text.social_accounts_telegram_auth_phone_title'
})

const submitButtonKey = computed(() =>
  props.step === 'phone'
    ? 'ui.app.text.social_accounts_telegram_auth_phone_button'
    : 'ui.app.text.social_accounts_telegram_auth_submit_button',
)

const canSubmit = computed(() => {
  if (props.busy) return false
  if (props.step === 'code') return Boolean(verificationCode.value.trim())
  if (props.step === 'password') return Boolean(password.value)
  return Boolean(dialCode.value.trim() && phoneNumber.value.trim())
})

const sanitizeDialCode = (value) =>
  String(value || '')
    .replace(/[^\d]/g, '')
    .slice(0, 5)

const setDialOptionRef = (index, element) => {
  if (element) {
    dialOptionRefs.set(index, element)
    return
  }
  dialOptionRefs.delete(index)
}

const scrollDialMenuToCode = async (rawValue = dialCode.value) => {
  const code = sanitizeDialCode(rawValue)
  if (!dialCodeMenuOpen.value || !code) return
  await nextTick()
  const menu = dialMenuRef.value
  const matchIndex = dialCodeOptions.findIndex((option) => option.code.startsWith(code))
  const optionElement = dialOptionRefs.get(matchIndex)
  if (!menu || !optionElement) return
  menu.scrollTop = optionElement.offsetTop
}

const openDialCodeMenu = () => {
  dialCodeMenuOpen.value = true
  scrollDialMenuToCode()
}

const toggleDialCodeMenu = () => {
  dialCodeMenuOpen.value = !dialCodeMenuOpen.value
  if (dialCodeMenuOpen.value) scrollDialMenuToCode()
}

const focusPhoneInput = async () => {
  dialCodeMenuOpen.value = false
  await nextTick()
  phoneInputRef.value?.focus?.()
}

const handleDialCodeInput = (event) => {
  dialCode.value = sanitizeDialCode(event?.target?.value)
  dialCodeMenuOpen.value = true
  scrollDialMenuToCode(dialCode.value)
}

const handleDialCodeKeydown = (event) => {
  if (event.key !== 'Tab' && event.key !== 'Enter') return
  event.preventDefault()
  focusPhoneInput()
}

const handlePhoneInput = (event) => {
  phoneNumber.value = String(event?.target?.value || '').replace(/[^\d\s-]/g, '')
}

const selectDialCode = (option) => {
  dialCode.value = option.code
  dialCodeMenuOpen.value = false
}

const handleClose = () => {
  if (props.busy) return
  emit('close')
}

const submit = () => {
  if (!canSubmit.value) return
  if (props.step === 'code') {
    emit('submit-code', { code: verificationCode.value.trim() })
    return
  }
  if (props.step === 'password') {
    emit('submit-password', { password: password.value })
    return
  }
  emit('submit-phone', {
    phone: `+${sanitizeDialCode(dialCode.value)}${phoneNumber.value.replace(/[^\d]/g, '')}`,
  })
}

const pasteVerificationCode = async () => {
  if (!navigator?.clipboard?.readText) {
    window.alert(tGlobal('ui.app.text.api_accounts_clipboard_read_failed'))
    return
  }
  try {
    verificationCode.value = String(await navigator.clipboard.readText()).trim()
  } catch {
    window.alert(tGlobal('ui.app.text.api_accounts_clipboard_read_failed'))
  }
}

const handleDragStart = (event) => {
  if (event.button !== 0) return
  isDragging = true
  startMouse = { x: event.clientX, y: event.clientY }
  startOffset = { ...dragOffset.value }
  document.addEventListener('mousemove', handleDragMove)
  document.addEventListener('mouseup', handleDragEnd)
}

const handleDragMove = (event) => {
  if (!isDragging) return
  dragOffset.value = {
    x: startOffset.x + event.clientX - startMouse.x,
    y: startOffset.y + event.clientY - startMouse.y,
  }
}

const handleDragEnd = () => {
  isDragging = false
  document.removeEventListener('mousemove', handleDragMove)
  document.removeEventListener('mouseup', handleDragEnd)
}

onUnmounted(() => {
  document.removeEventListener('mousemove', handleDragMove)
  document.removeEventListener('mouseup', handleDragEnd)
})
</script>

<template>
  <div class="telegram-auth-modal modal-overlay">
    <div
      class="modal-content telegram-auth-modal__content"
      :style="{ transform: `translate(${dragOffset.x}px, ${dragOffset.y}px)` }"
    >
      <div class="modal-header" @mousedown="handleDragStart">
        <h3>{{ $t(modalTitleKey) }}</h3>
        <button type="button" class="modal-action-btn cancel" :disabled="busy" @click="handleClose">
          {{ $t('plan.base_plan_settings.text.cancel') }}
        </button>
      </div>

      <div class="modal-body telegram-auth-modal__body">
        <div v-if="step === 'phone'" class="telegram-auth-modal__phone-row">
          <div class="telegram-auth-modal__dial-field">
            <span class="telegram-auth-modal__plus">+</span>
            <input
              class="telegram-auth-modal__input telegram-auth-modal__dial-input"
              :value="dialCode"
              type="text"
              inputmode="numeric"
              autocomplete="tel-country-code"
              spellcheck="false"
              @input="handleDialCodeInput"
              @focus="openDialCodeMenu"
              @keydown="handleDialCodeKeydown"
            />
            <button
              type="button"
              class="telegram-auth-modal__dial-trigger"
              :aria-label="$t('ui.app.text.social_accounts_telegram_auth_dial_code_menu')"
              @click="toggleDialCodeMenu"
            >
              <svg viewBox="0 0 10 10" :class="{ open: dialCodeMenuOpen }" aria-hidden="true">
                <path d="M2 3.5 5 6.5 8 3.5"></path>
              </svg>
            </button>
            <div v-if="dialCodeMenuOpen" ref="dialMenuRef" class="telegram-auth-modal__dial-menu">
              <button
                v-for="(option, index) in dialCodeOptions"
                :key="`${option.regionCode}-${option.code}-${index}`"
                :ref="(element) => setDialOptionRef(index, element)"
                type="button"
                class="telegram-auth-modal__dial-option"
                v-option-title
                @click="selectDialCode(option)"
              >
                <span>{{ getDialCodeLabel(option) }}</span>
                <strong>+{{ option.code }}</strong>
              </button>
            </div>
          </div>

          <input
            ref="phoneInputRef"
            class="telegram-auth-modal__input telegram-auth-modal__phone-input"
            :value="phoneNumber"
            type="tel"
            inputmode="tel"
            autocomplete="tel-national"
            spellcheck="false"
            :placeholder="$t('ui.app.text.social_accounts_telegram_auth_phone_placeholder')"
            @input="handlePhoneInput"
            @keydown.enter.prevent="submit"
          />
        </div>

        <div v-else-if="step === 'code'" class="telegram-auth-modal__single-field">
          <input
            v-model="verificationCode"
            class="telegram-auth-modal__input telegram-auth-modal__code-input"
            type="text"
            inputmode="numeric"
            autocomplete="one-time-code"
            spellcheck="false"
            :placeholder="$t('ui.app.text.social_accounts_telegram_auth_code_placeholder')"
            @keydown.enter.prevent="submit"
          />
          <button
            type="button"
            class="telegram-auth-modal__paste-btn"
            :aria-label="$t('ui.app.text.social_accounts_telegram_auth_paste_code')"
            :title="$t('ui.app.text.social_accounts_telegram_auth_paste_code')"
            @click="pasteVerificationCode"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path
                d="M9 4.75h6M9 4.75A2.25 2.25 0 0 1 11.25 2.5h1.5A2.25 2.25 0 0 1 15 4.75M9 4.75H7.75A2.75 2.75 0 0 0 5 7.5v11.75A2.75 2.75 0 0 0 7.75 22h8.5A2.75 2.75 0 0 0 19 19.25V7.5a2.75 2.75 0 0 0-2.75-2.75H15M8.5 11.5h7M8.5 16h7"
              ></path>
            </svg>
          </button>
        </div>

        <div v-else class="telegram-auth-modal__single-field">
          <input
            v-model="password"
            class="telegram-auth-modal__input"
            type="password"
            autocomplete="current-password"
            spellcheck="false"
            :placeholder="$t('ui.app.text.social_accounts_telegram_auth_password_placeholder')"
            @keydown.enter.prevent="submit"
          />
        </div>

        <div class="modal-footer">
          <button
            type="button"
            class="modal-action-btn save"
            :disabled="!canSubmit"
            @click="submit"
          >
            {{
              busy ? $t('ui.app.text.social_accounts_telegram_auth_waiting') : $t(submitButtonKey)
            }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.modal-overlay {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: rgba(0, 0, 0, 0.6);
}

.modal-content {
  width: 420px;
  max-width: calc(100vw - 28px);
  background-color: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.4);
  display: flex;
  flex-direction: column;
  will-change: transform;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 5px 8px 5px 12px;
  border-bottom: 1px solid var(--border-color);
  background-color: var(--bg-header);
  cursor: grab;
  user-select: none;
}

.modal-header:active {
  cursor: grabbing;
}

.modal-header h3 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.15;
  color: var(--text-primary);
}

.modal-action-btn {
  height: 26px !important;
  padding: 0 16px;
  border-radius: 4px;
  background-color: transparent;
  font-size: 12px !important;
  font-weight: 600;
  line-height: 1;
  cursor: pointer;
  transition: all 0.2s;
}

.modal-header .modal-action-btn {
  height: 20px !important;
  padding: 0 10px;
  font-size: 11px !important;
}

.modal-action-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  background-color: transparent !important;
  color: var(--text-tertiary) !important;
  border-color: var(--border-color) !important;
}

.modal-action-btn.cancel {
  border: 1px solid var(--accent-red);
  color: var(--accent-red);
}

.modal-action-btn.cancel:hover:not(:disabled) {
  background-color: var(--accent-red);
  color: #ffffff;
}

.modal-action-btn.save {
  border: 1px solid var(--accent-gold);
  color: var(--accent-gold);
}

.modal-action-btn.save:hover:not(:disabled) {
  background-color: rgba(252, 213, 53, 0.1);
}

.modal-body {
  padding: 16px 16px 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  padding-top: 24px;
  border-top: none;
}

.telegram-auth-modal__phone-row {
  display: grid;
  grid-template-columns: minmax(94px, 1fr) minmax(0, 4fr);
  gap: 10px;
}

.telegram-auth-modal__dial-field,
.telegram-auth-modal__single-field {
  position: relative;
}

.telegram-auth-modal__input {
  width: 100%;
  height: 38px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background-color: var(--bg-input);
  color: var(--text-primary);
  font-size: 14px;
  font-family: inherit;
  line-height: 1.2;
  outline: none;
}

.telegram-auth-modal__input:focus {
  border-color: var(--accent-gold);
}

.telegram-auth-modal__dial-input {
  padding: 0 30px 0 24px;
  text-align: left;
}

.telegram-auth-modal__phone-input {
  padding: 0 12px;
  text-align: left;
}

.telegram-auth-modal__single-field .telegram-auth-modal__input {
  padding: 0 12px;
}

.telegram-auth-modal__plus {
  position: absolute;
  z-index: 2;
  left: 10px;
  top: 50%;
  color: var(--text-secondary);
  font-size: 14px;
  font-weight: 700;
  transform: translateY(-50%);
  pointer-events: none;
}

.telegram-auth-modal__dial-trigger,
.telegram-auth-modal__paste-btn {
  position: absolute;
  z-index: 3;
  top: 1px;
  right: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 36px;
  border: none;
  border-radius: 0 4px 4px 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.telegram-auth-modal__dial-trigger {
  right: 0;
}

.telegram-auth-modal__paste-btn {
  right: 1px;
  width: 36px;
}

.telegram-auth-modal__dial-trigger:hover,
.telegram-auth-modal__paste-btn:hover {
  color: var(--accent-gold);
}

.telegram-auth-modal__dial-trigger svg {
  width: 10px;
  height: 10px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
  transition: transform 0.16s ease;
}

.telegram-auth-modal__dial-trigger svg.open {
  transform: rotate(180deg);
}

.telegram-auth-modal__dial-menu {
  position: absolute;
  z-index: 20;
  top: calc(100% + 4px);
  left: 0;
  right: auto;
  display: flex;
  flex-direction: column;
  width: max-content;
  min-width: 100%;
  max-height: 220px;
  overflow-y: auto;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-card);
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.24);
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.telegram-auth-modal__dial-menu::-webkit-scrollbar {
  width: 4px;
}

.telegram-auth-modal__dial-menu::-webkit-scrollbar-track {
  background: transparent;
}

.telegram-auth-modal__dial-menu::-webkit-scrollbar-thumb {
  background-color: var(--text-tertiary);
  border-radius: 4px;
}

.telegram-auth-modal__dial-menu::-webkit-scrollbar-thumb:hover {
  background-color: var(--text-secondary);
}

.telegram-auth-modal__dial-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 34px;
  padding: 0 10px;
  border: none;
  border-bottom: 1px solid color-mix(in srgb, var(--border-color) 65%, transparent);
  background: transparent;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 700;
  text-align: left;
  white-space: nowrap;
  cursor: pointer;
}

.telegram-auth-modal__dial-option span {
  white-space: nowrap;
}

.telegram-auth-modal__dial-option:hover {
  color: var(--accent-gold);
  background: color-mix(in srgb, var(--accent-gold) 10%, var(--bg-card));
}

.telegram-auth-modal__dial-option strong {
  color: var(--text-primary);
  font-weight: 800;
}

.telegram-auth-modal__code-input {
  padding: 0 44px;
  text-align: center;
  letter-spacing: 0.34em;
}

.telegram-auth-modal__code-input::placeholder {
  letter-spacing: 0;
}

.telegram-auth-modal__paste-btn svg {
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.7;
  stroke-linecap: round;
  stroke-linejoin: round;
}

@media (max-width: 520px) {
  .telegram-auth-modal__phone-row {
    grid-template-columns: 1fr;
  }
}
</style>
