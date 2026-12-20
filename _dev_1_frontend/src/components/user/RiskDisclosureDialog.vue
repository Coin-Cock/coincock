<script setup>
import { ref, useId } from 'vue'
import NavigationDialog from '@/components/shared/NavigationDialog.vue'
import AuthorizationLanguageMenu from '@/components/user/authorization/AuthorizationLanguageMenu.vue'
import { useReadingCountdown } from '@/composables/shared/useReadingCountdown'
import licenseText from '@license?raw'

const props = defineProps({
  requireAcceptance: { type: Boolean, required: true },
})
const emit = defineEmits(['accept', 'close'])
const READING_SECONDS = 10
const countdownId = useId()
const consent = ref(!props.requireAcceptance)
const secondsLeft = useReadingCountdown(props.requireAcceptance ? READING_SECONDS : 0)
const sections = ['license', 'eligibility', 'execution', 'security', 'compliance', 'liability']

function confirm() {
  if (props.requireAcceptance && consent.value && secondsLeft.value === 0) emit('accept')
}
</script>

<template>
  <NavigationDialog
    :model-value="true"
    :title="$t('ui.risk_disclosure.title')"
    :reopen-target="$t('ui.risk_disclosure.reopen_target')"
    :dismissible="!requireAcceptance"
    @update:model-value="!$event && !requireAcceptance && $emit('close')"
  >
    <template #header-actions>
      <AuthorizationLanguageMenu inline />
    </template>

    <article class="risk-disclosure">
      <div class="risk-disclosure__notice">
        <h3>{{ $t('ui.risk_disclosure.notice_title') }}</h3>
        <p>{{ $t('ui.risk_disclosure.notice_body') }}</p>
      </div>

      <p>{{ $t('ui.risk_disclosure.intro') }}</p>

      <div class="risk-disclosure__sections">
        <section v-for="section in sections" :key="section" class="risk-disclosure__section">
          <h3>{{ $t(`ui.risk_disclosure.sections.${section}.title`) }}</h3>
          <p>{{ $t(`ui.risk_disclosure.sections.${section}.body`) }}</p>
        </section>
      </div>

      <details class="risk-disclosure__license">
        <summary>{{ $t('ui.risk_disclosure.full_license') }}</summary>
        <pre>{{ licenseText }}</pre>
      </details>
    </article>

    <template #before-footer>
      <div class="navigation-dialog-confirmation risk-disclosure__controls">
        <label class="risk-disclosure__consent" :class="{ 'is-locked': !requireAcceptance }">
          <input v-model="consent" type="checkbox" :disabled="!requireAcceptance" />
          <span
            class="custom-check-box"
            :class="{ checked: consent, 'disabled-mode': !requireAcceptance }"
            aria-hidden="true"
          ></span>
          <span>{{ $t('ui.risk_disclosure.consent') }}</span>
        </label>
        <template v-if="requireAcceptance">
          <div class="navigation-dialog-confirmation__countdown">
            <span v-if="secondsLeft > 0" :id="countdownId" role="timer">
              <i18n-t keypath="ui.risk_disclosure.countdown" scope="global">
                <template #seconds>
                  <strong class="risk-disclosure__seconds">{{ secondsLeft }}</strong>
                </template>
              </i18n-t>
            </span>
          </div>
          <button
            type="button"
            class="navigation-dialog-confirmation__button"
            :disabled="!consent || secondsLeft > 0"
            :aria-describedby="secondsLeft > 0 ? countdownId : undefined"
            @click="confirm"
          >
            {{ $t('ui.risk_disclosure.confirm') }}
          </button>
        </template>
      </div>
    </template>
  </NavigationDialog>
</template>

<style scoped src="@/assets/styles/navigation-dialog-confirm.css"></style>
<style scoped src="@/assets/styles/order-entry-checkbox.css"></style>
<style scoped>
:global(.navigation-dialog:has(> .risk-disclosure__controls)) {
  --risk-disclosure-width: 980px;
}

:global(.navigation-dialog__body:has(> .risk-disclosure)) {
  scrollbar-gutter: stable both-edges;
}

.risk-disclosure {
  display: grid;
  gap: clamp(14px, 2.3vw, 22px);
  width: min(100%, var(--risk-disclosure-width));
  margin-inline: auto;
  line-height: 1.65;
}

.risk-disclosure h3,
.risk-disclosure p {
  margin: 0;
}

.risk-disclosure p {
  color: var(--text-secondary);
  white-space: pre-line;
}

.risk-disclosure__notice {
  display: grid;
  gap: 6px;
  padding: clamp(14px, 2.5vw, 24px);
  border: 1px solid color-mix(in srgb, var(--accent-gold) 45%, var(--border-color));
  border-inline-start: 3px solid var(--accent-gold);
  border-radius: 10px;
  background: color-mix(in srgb, var(--accent-gold) 8%, var(--bg-card));
}

.risk-disclosure__notice h3 {
  font-size: clamp(16px, 2vw, 20px);
}

.risk-disclosure__license {
  padding: 12px 16px;
  border: 1px solid var(--border-color);
  border-radius: 10px;
}

.risk-disclosure__license summary {
  font-weight: 650;
  cursor: pointer;
}

.risk-disclosure__license pre {
  margin-block: 12px 0;
  color: var(--text-secondary);
  font: inherit;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.risk-disclosure__sections {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.risk-disclosure__section {
  display: grid;
  align-content: start;
  gap: 6px;
  padding: clamp(12px, 2vw, 18px);
  border: 1px solid var(--border-color);
  border-radius: 10px;
  background: color-mix(in srgb, var(--bg-input) 35%, var(--bg-card));
}

.risk-disclosure__section h3 {
  font-size: 1em;
}

.risk-disclosure__seconds {
  color: color-mix(in srgb, var(--accent-gold) 78%, var(--text-primary));
  font-size: 16px;
  font-variant-numeric: tabular-nums;
}

.risk-disclosure__controls {
  flex-shrink: 0;
  padding-block-end: 4px;
  padding-inline: var(--navigation-dialog-padding);
  overflow: hidden;
  scrollbar-gutter: stable both-edges;
}

.risk-disclosure__consent {
  position: relative;
  display: flex;
  align-items: baseline;
  gap: 6px;
  width: min(100%, var(--risk-disclosure-width));
  color: var(--text-primary);
  font-size: 13px;
  line-height: 1.5;
  cursor: pointer;
}

.risk-disclosure__consent input {
  position: absolute;
  width: 14px;
  height: 14px;
  margin: 0;
  opacity: 0;
}

.risk-disclosure__consent input:focus-visible + .custom-check-box {
  outline: 2px solid var(--text-primary);
  outline-offset: 2px;
}

.risk-disclosure__consent.is-locked {
  color: var(--text-tertiary);
  cursor: default;
}

.risk-disclosure__consent.is-locked .custom-check-box {
  background: var(--text-tertiary);
  cursor: default;
}

@media (max-width: 680px) {
  .risk-disclosure__sections {
    grid-template-columns: 1fr;
  }
}
</style>
