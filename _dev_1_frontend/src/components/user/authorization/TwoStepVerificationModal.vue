<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import PlanSettingsBase from '@/components/plans/base/Base_PlanSettings.vue'
import { SlotIconCopy } from '@/components/plans/base/Base_PlanSlot.vue'
import {
  beginTwoStepSetup,
  confirmTwoStepSetup,
  twoStepErrorCode,
  verifyTwoStep,
} from '@/services/api/twoStepVerification'
import { authorizationState, credentialVersion, serverAddress } from '@/services/api/connection'

const props = defineProps({
  mode: { type: String, required: true },
  action: String,
})
const emit = defineEmits(['close', 'verified', 'status'])
const { t } = useI18n()
const text = (key) => t(`ui.two_step_verification.${key}`)
const CODE_LENGTH = 6
const version = credentialVersion
const address = serverAddress.value
const sameConnection = () => version === credentialVersion && address === serverAddress.value &&
  authorizationState.value === 'authorized'
const code = ref('')
const codeInput = ref(null)
const busy = ref(false)
const loading = ref(props.mode === 'setup')
const dialogRef = ref(null)
const setup = ref(null)
const secret = ref('')
const qrCanvas = ref(null)
const feedback = ref('')
let active = true
onBeforeUnmount(() => {
  active = false
  if (dialogRef.value?.open) dialogRef.value.close()
})

onMounted(async () => {
  if (props.mode !== 'setup') {
    codeInput.value?.focus()
    return
  }
  dialogRef.value.showModal()
  try {
    const [data, { drawVerificationQrCode }] = await Promise.all([
      beginTwoStepSetup(),
      import('./drawVerificationQrCode'),
    ])
    if (!active) return
    if (!sameConnection()) return emit('close')
    secret.value = new URL(data.uri).searchParams.get('secret')
    setup.value = data
    loading.value = false
    await nextTick()
    if (active && qrCanvas.value) drawVerificationQrCode(qrCanvas.value, data.uri)
  } catch (error) {
    if (!active) return
    if (sameConnection()) {
      if (twoStepErrorCode(error) === 'TWO_STEP_ALREADY_ENABLED') emit('status', true)
      else window.alert(text('setup_failed'))
    }
    emit('close')
  }
})

function updateCode(event) {
  const digits = event.target.value.replace(/[^0-9]/g, '').slice(0, CODE_LENGTH)
  event.target.value = code.value = digits
}

function preventInvalidCodeInput(event) {
  if (event.inputType === 'insertText' && /[^0-9]/.test(event.data ?? '')) event.preventDefault()
}

function pasteCode(event) {
  if (busy.value) return
  const clipboard = event.clipboardData?.getData('text') ?? ''
  if (!/[^0-9]/.test(clipboard)) return
  event.preventDefault()

  const input = event.target
  const start = input.selectionStart
  const end = input.selectionEnd
  const available = CODE_LENGTH - (input.value.length - (end - start))
  const digits = clipboard.replace(/[^0-9]/g, '').slice(0, available)
  if (!digits) return
  input.setRangeText(digits, start, end, 'end')
  updateCode(event)
}

async function copySecret() {
  try {
    await navigator.clipboard.writeText(secret.value)
    feedback.value = 'copied'
  } catch {
    feedback.value = 'copy_failed'
  }
}

async function submit() {
  if (loading.value || busy.value || code.value.length !== CODE_LENGTH) return
  if (!sameConnection()) return emit('close')
  busy.value = true
  try {
    if (props.mode === 'setup') await confirmTwoStepSetup(setup.value.setup_id, code.value)
    else await verifyTwoStep(code.value)
    if (!sameConnection()) return emit('close')
    if (props.mode === 'setup') emit('status', true)
    emit('verified')
  } catch (error) {
    if (!sameConnection()) return emit('close')
    window.alert(text('verification_failed'))
    const errorCode = twoStepErrorCode(error)
    if (errorCode === 'TWO_STEP_ALREADY_ENABLED' || errorCode === 'TWO_STEP_NOT_ENABLED') {
      emit('status', errorCode === 'TWO_STEP_ALREADY_ENABLED')
      emit('close')
    } else {
      busy.value = false
      await nextTick()
      codeInput.value?.select()
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <component
      :is="mode === 'setup' ? 'dialog' : 'div'"
      ref="dialogRef"
      :class="{ 'two-step-exclusive': mode === 'setup' }"
      :aria-label="mode === 'setup' ? text('setup_title') : undefined"
      @cancel.prevent="!busy && $emit('close')"
      @keydown.stop
      @keyup.stop
    >
      <PlanSettingsBase
        class="two-step-modal"
        :class="{ 'two-step-modal--setup': mode === 'setup' }"
        :dim-background="mode !== 'setup'"
        :title="text(action === 'disable' ? 'disable_title' : `${mode}_title`)"
        @close="!busy && $emit('close')"
      >
        <template #actions>
          <button class="modal-action-btn cancel" type="button" :disabled="busy" @mousedown.stop @click="$emit('close')">
            {{ $t('plan.base_plan_settings.text.cancel') }}
          </button>
        </template>
        <form class="two-step-form" :aria-busy="busy || loading" @submit.prevent="submit" @keydown.esc.stop="!busy && $emit('close')">
          <p v-if="loading" role="status">{{ text('loading') }}</p>
          <template v-else>
            <template v-if="mode === 'setup'">
              <i18n-t keypath="ui.two_step_verification.install_app" tag="p">
                <a href="https://support.google.com/accounts/answer/1066447?hl=en" target="_blank" rel="noopener noreferrer">{{ text('google_authenticator') }}</a>
              </i18n-t>
              <p>{{ text('scan_qr') }}</p>
              <canvas ref="qrCanvas" class="two-step-qr" role="img" :aria-label="text('qr_label')" />
              <div class="two-step-secret-instructions">
                <p>{{ text('manual_entry') }}</p>
                <p
                  class="two-step-secret__feedback"
                  :class="{ 'is-copied': feedback === 'copied' }"
                  role="status"
                >
                  {{ feedback ? text(feedback) : '' }}
                </p>
              </div>
              <div class="two-step-secret">
                <code>{{ secret }}</code>
                <button
                  class="copy-press-feedback two-step-secret__copy"
                  type="button"
                  :title="text('copy')"
                  :aria-label="text('copy')"
                  @click="copySecret"
                >
                  <SlotIconCopy aria-hidden="true" />
                </button>
              </div>
            </template>
            <p v-else-if="mode === 'approve'">{{ text(`action_${action}`) }}</p>
            <div class="two-step-code-actions" :class="{ 'two-step-code-actions--inline': mode === 'setup' }">
              <label class="two-step-code">
                <span class="two-step-code__label">{{ text('verification_code') }}</span>
                <span class="input-wrapper">
                  <input
                    ref="codeInput"
                    class="no-border"
                    :class="{ 'is-complete': code.length === CODE_LENGTH }"
                    type="text"
                    inputmode="numeric"
                    autocomplete="one-time-code"
                    :maxlength="CODE_LENGTH"
                    :value="code"
                    :readonly="busy"
                    @beforeinput="preventInvalidCodeInput"
                    @input="updateCode"
                    @paste="pasteCode"
                  />
                  <span v-if="!code" class="two-step-code__placeholder" aria-hidden="true">
                    <span v-for="(dot, index) in text('code_placeholder').split(' ')" :key="index">{{ dot }}</span>
                  </span>
                </span>
              </label>
              <div class="modal-footer">
                <button class="modal-action-btn save" type="submit" :disabled="busy || code.length !== CODE_LENGTH">
                  {{ text('submit') }}
                </button>
              </div>
            </div>
          </template>
        </form>
      </PlanSettingsBase>
    </component>
  </Teleport>
</template>

<style scoped>
:global(html:has(.two-step-exclusive:modal)) { overflow: hidden; }
.two-step-exclusive {
  width: 100%;
  height: 100%;
  max-width: none;
  max-height: none;
  margin: 0;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  overflow: hidden;
}
.two-step-exclusive::backdrop { background: rgb(0 0 0 / 62%); }
.two-step-modal { z-index: 10100; }
.two-step-modal :deep(.modal-content) { width: min(510px, calc(100vw - 32px)); max-height: calc(100dvh - 32px); }
.two-step-modal :deep(.modal-body) { overflow: auto; overscroll-behavior: contain; }
.two-step-modal--setup {
  --two-step-action-gap: 24px;
  --two-step-control-height: 40px;
}
.two-step-modal--setup :deep(.modal-body) { padding-bottom: var(--two-step-action-gap); }
.two-step-form { display: grid; gap: 12px; color: var(--text-secondary); font-size: 13px; }
.two-step-form p { margin: 0; line-height: 1.5; }
.two-step-form a { color: var(--accent-gold); }
.two-step-modal--setup .two-step-form { font-size: 15px; }
.two-step-qr {
  display: block;
  width: 168px;
  max-width: 100%;
  height: auto;
  margin: 9px auto;
  background: white;
  image-rendering: pixelated;
}
.two-step-secret-instructions { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.two-step-secret {
  position: relative;
  display: grid;
  place-items: center;
  min-height: var(--two-step-control-height);
  padding: 8px 38px;
  background: var(--bg-input);
  border: 1px solid var(--border-color);
  border-radius: 6px;
}
.two-step-secret code {
  color: var(--text-primary);
  text-align: center;
  user-select: all;
  overflow-wrap: anywhere;
}
.two-step-secret__copy {
  position: absolute;
  inset-inline-end: 7px;
  inset-block-start: 50%;
  translate: 0 -50%;
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--text-secondary);
  cursor: pointer;
}
.two-step-secret__copy:is(:hover, :focus-visible) { color: var(--accent-gold); }
.two-step-secret__copy :deep(svg) { width: 20px; height: 20px; }
.two-step-form .two-step-secret__feedback {
  max-width: 45%;
  text-align: end;
  font-size: 12px;
  line-height: 1.35;
}
.two-step-secret__feedback.is-copied { color: var(--accent-gold); }
.two-step-code-actions { display: grid; gap: 12px; }
.two-step-code-actions--inline {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: calc(var(--two-step-action-gap) - 12px);
}
.two-step-code { display: flex; align-items: center; justify-content: space-between; gap: 10px; min-width: 0; }
.two-step-code-actions--inline .two-step-code { flex: 1; margin: 0; }
.two-step-code-actions--inline .two-step-code__label {
  flex-shrink: 0;
  color: var(--accent-primary, var(--accent-gold));
  font-size: 14px;
}
.two-step-code-actions--inline .modal-footer { padding: 0; }
.two-step-code-actions--inline .modal-action-btn.save { height: var(--two-step-control-height) !important; }
.two-step-code .input-wrapper {
  --two-step-code-inset: 17cqw;
  --two-step-code-font-size: clamp(9px, 14cqw, 14px);
  position: relative;
  container-type: inline-size;
  max-width: 148px;
  padding-inline: 0;
  font-family: ui-monospace, monospace;
}
.two-step-code-actions--inline .input-wrapper { height: var(--two-step-control-height); min-width: 50px; }
.two-step-code .input-wrapper input.no-border,
.two-step-code__placeholder {
  font-family: inherit;
  font-size: var(--two-step-code-font-size);
  font-weight: 500;
}
.two-step-code .input-wrapper input.no-border {
  padding-inline-start: var(--two-step-code-inset);
  letter-spacing: calc((100cqw - 2 * var(--two-step-code-inset) - 6ch) / 5);
  text-align: start;
}
.two-step-code input.is-complete { caret-color: transparent; }
.two-step-code__placeholder {
  position: absolute;
  inset-block: 0;
  inset-inline: var(--two-step-code-inset);
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: var(--text-tertiary);
  pointer-events: none;
}
.two-step-code__placeholder > span { width: 1ch; text-align: center; }
</style>
