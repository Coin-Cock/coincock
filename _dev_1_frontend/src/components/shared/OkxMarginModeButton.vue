<script setup>
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import { useOkxMarginMode } from '@/composables/market/useOkxMarginMode'
const state = useOkxMarginMode()
</script>

<template>
  <FloatingTooltip
    v-if="state?.visible.value"
    placement="top"
    align="center"
    width="400px"
    trigger-class="okx-margin-mode-trigger"
    tooltip-class="smart-floating-tooltip"
  >
    <button
      type="button"
      class="input-text-action okx-margin-mode-button"
      :class="{ 'disabled-mode': state.locked.value }"
      :disabled="state.locked.value"
      @click="state.toggle"
    >
      {{ $t(`ui.app.text.okx_margin_mode_${state.mode.value}`) }}
    </button>
    <template #content>
      <div class="okx-margin-mode-hint">{{ $t(state.hintTitleKey.value) }}{{ '\n\n' }}{{ $t('ui.app.text.okx_margin_mode_hint') }}<template v-if="state.extraHintKey.value">{{ '\n\n' }}{{ $t(state.extraHintKey.value) }}</template></div>
    </template>
  </FloatingTooltip>
</template>

<style scoped>
.okx-margin-mode-trigger {
  display: inline-flex;
  flex: 0 0 auto;
}
.okx-margin-mode-hint {
  white-space: pre-line;
  text-align: left;
}
button.okx-margin-mode-button {
  flex: 0 0 auto;
  padding: 0;
  margin-right: 8px;
  margin-left: 0;
  border: 0;
  border-radius: 0;
  box-shadow: none;
  background: transparent;
  font-family: inherit;
  font-size: 14px;
  white-space: nowrap;
  cursor: pointer;
  filter: none;
}
button.okx-margin-mode-button:hover:not(:disabled) {
  color: var(--accent-gold);
}
.okx-margin-mode-button:disabled { cursor: default; }
</style>
