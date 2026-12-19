<script setup>
import { onActivated, onDeactivated, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import { authorizationState, serverAddress } from '@/services/api/connection'
import { disableTwoStep, refreshTwoStepStatus, twoStepEnabled, updateTwoStepStatus } from '@/services/api/twoStepVerification'
import TwoStepVerificationModal from './TwoStepVerificationModal.vue'

const mode = ref(null)
const disabling = ref(false)
const { t } = useI18n()
let timer

async function turnOff() {
  if (disabling.value) return
  disabling.value = true
  try {
    await disableTwoStep()
  } catch {
    window.alert(t('ui.two_step_verification.verification_failed'))
  } finally {
    disabling.value = false
  }
}

function refresh() {
  if (!document.hidden) void refreshTwoStepStatus().catch(() => {})
}

function start() {
  if (timer !== undefined) return
  refresh()
  timer = setInterval(refresh, 10000)
  document.addEventListener('visibilitychange', refresh)
}

function stop() {
  clearInterval(timer)
  timer = undefined
  document.removeEventListener('visibilitychange', refresh)
  mode.value = null
}

watch([authorizationState, serverAddress], () => {
  mode.value = null
  updateTwoStepStatus(null)
  if (timer !== undefined) refresh()
})
onMounted(start)
onActivated(start)
onDeactivated(stop)
onUnmounted(stop)
</script>

<template>
  <div class="two-step-status">
    <span>{{ $t('ui.two_step_verification.label') }}</span>
    <span class="two-step-status__value">
      <strong :class="{ 'is-enabled': twoStepEnabled === true }">
        {{ $t(twoStepEnabled === null ? 'ui.authorization.unknown' :
          twoStepEnabled ? 'ui.two_step_verification.enabled' : 'ui.two_step_verification.disabled') }}
      </strong>
      <template v-if="twoStepEnabled === false && authorizationState === 'authorized'">
        <FloatingTooltip placement="bottom" align="start" width="340px">
          <button class="two-step-status__action" data-power-control type="button" @click="mode = 'setup'">
            {{ $t('ui.two_step_verification.enable_action') }}
          </button>
          <template #content>
            <span class="two-step-status__hint">{{ $t('ui.two_step_verification.enable_hint') }}</span>
          </template>
        </FloatingTooltip>
      </template>
      <template v-else-if="twoStepEnabled && authorizationState === 'authorized'">
        <button class="two-step-status__action" data-power-control type="button" :disabled="disabling" @click="turnOff">
          {{ $t('ui.two_step_verification.disable_action') }}
        </button>
      </template>
    </span>
    <TwoStepVerificationModal
      v-if="mode"
      :mode="mode"
      @status="updateTwoStepStatus"
      @close="mode = null"
      @verified="mode = null"
    />
  </div>
</template>

<style scoped>
.two-step-status {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: flex-end;
  gap: 4px 8px;
  margin-inline-start: auto;
}
.two-step-status__value { display: inline-flex; align-items: baseline; gap: 0.5em; white-space: nowrap; }
.two-step-status strong { color: var(--text-primary); font-weight: 650; }
.two-step-status strong.is-enabled { color: var(--accent-green); }
.two-step-status__action {
  appearance: none;
  padding: 0;
  border: 0;
  background: none;
  color: var(--text-secondary);
  font: inherit;
  text-decoration: underline dashed;
  text-underline-offset: 3px;
  cursor: pointer;
}
.two-step-status__action:hover { color: var(--text-primary); }
.two-step-status__hint { white-space: pre-line; }
</style>
