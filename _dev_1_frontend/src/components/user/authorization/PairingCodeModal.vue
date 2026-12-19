<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import PlanSettingsBase from '@/components/plans/base/Base_PlanSettings.vue'
import { activePairingCode } from './pairingCodeState'

const feedback = ref('')
const now = ref(Date.now())
const remaining = computed(() => Math.max(0, Math.ceil(((activePairingCode.value?.expires_at ?? 0) * 1000 - now.value) / 1000)))
const longCode = computed(() => (activePairingCode.value?.code.length ?? 0) > 32)
const countdown = computed(() => `${Math.floor(remaining.value / 60)}:${String(remaining.value % 60).padStart(2, '0')}`)
const timer = setInterval(() => { now.value = Date.now() }, 500)
watch(activePairingCode, () => { feedback.value = ''; now.value = Date.now() })
onUnmounted(() => {
  clearInterval(timer)
  activePairingCode.value = null
})

async function copyCode(event) {
  if (!remaining.value) return
  const selection = window.getSelection()
  const button = event.currentTarget
  if (event.detail > 0 && selection && !selection.isCollapsed && selection.containsNode(button, true)) return

  try {
    await navigator.clipboard.writeText(activePairingCode.value.code)
    feedback.value = 'copied'
  } catch {
    const text = button.querySelector('.pairing-code-text')
    if (selection && text) {
      const range = document.createRange()
      range.selectNodeContents(text)
      selection.removeAllRanges()
      selection.addRange(range)
    }
    feedback.value = 'copy_failed'
  }
}
</script>

<template>
  <Teleport to="body">
    <PlanSettingsBase
      v-if="activePairingCode"
      class="pairing-code-modal"
      :class="{ 'has-active-code': remaining }"
      :title="$t('ui.authorization.pairing_code')"
      @close="activePairingCode = null"
    >
      <template #actions>
        <button class="modal-action-btn cancel" type="button" @mousedown.stop @click="activePairingCode = null">
          {{ $t('ui.authorization.close') }}
        </button>
      </template>
      <div class="pairing-code-details">
        <button v-if="remaining" class="pairing-code-value copy-press-feedback"
          :class="{ 'pairing-code-value--long': longCode }" type="button" @click="copyCode">
          <span class="pairing-code-text">{{ activePairingCode.code }}</span>
        </button>
        <p
          class="pairing-code-status"
          :class="{ 'has-feedback': remaining && feedback, 'is-copied': remaining && feedback === 'copied' }"
          role="status"
        >
          <template v-if="!remaining">{{ $t('ui.authorization.expired') }}</template>
          <template v-else-if="feedback">{{ $t(`ui.authorization.${feedback}`) }}</template>
        </p>
        <span v-if="remaining" class="pairing-code-countdown">{{ countdown }}</span>
      </div>
    </PlanSettingsBase>
  </Teleport>
</template>

<style scoped>
.pairing-code-modal {
  --pairing-countdown-gap: 20px;
  --pairing-countdown-line-height: 20px;
  --pairing-bottom-padding: 24px;
  box-sizing: border-box;
  align-items: flex-start;
  padding-block: 16px;
  overflow-y: auto;
  z-index: 10099;
}
.pairing-code-modal :deep(.modal-content) {
  width: min(540px, calc(100% - 32px));
  margin-block: auto;
}
.pairing-code-modal.has-active-code :deep(.modal-body) {
  padding-block: 32.5px var(--pairing-bottom-padding);
}
.pairing-code-details { text-align: center; color: var(--text-secondary); }
.pairing-code-status { margin: 0; line-height: 1.4; }
.pairing-code-status.has-feedback { margin-block: var(--pairing-countdown-gap) 4px; }
.pairing-code-status.is-copied { color: var(--accent-gold); transform: translateY(-6px); }
.pairing-code-value {
  display: block;
  width: 100%;
  border: 1px solid var(--border-color);
  border-radius: 9px;
  padding: 14px 12px;
  background: var(--bg-input);
  color: var(--text-primary);
  font: 600 clamp(12px, 3vw, 15px) / 1.5 ui-monospace, monospace;
  white-space: normal;
  overflow-wrap: anywhere;
  cursor: copy;
}
.pairing-code-value--long {
  font-size: 10px;
  font-weight: 400;
  text-align: start;
}
.pairing-code-text { cursor: text; user-select: text; }
.pairing-code-value:hover { border-color: var(--accent-gold); }
.pairing-code-countdown {
  display: block;
  margin-block-start: var(--pairing-countdown-gap);
  line-height: var(--pairing-countdown-line-height);
  font-variant-numeric: tabular-nums;
}
.pairing-code-status.has-feedback + .pairing-code-countdown { margin-block-start: 0; }
</style>
