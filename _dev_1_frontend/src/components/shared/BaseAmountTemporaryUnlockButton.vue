<script setup>
import { computed } from 'vue'
import { useBaseData } from '@/composables/app/useBaseData'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'

const props = defineProps({
  show: {
    type: Boolean,
    default: true,
  },
})

const { isBaseAmountTempUnlockAllowed, isBaseAmountUnlockedOneTime, unlockBaseAmountOneTime } =
  useBaseData()

const showButton = computed(() => props.show && isBaseAmountTempUnlockAllowed.value)

const handleClick = () => {
  unlockBaseAmountOneTime()
}
</script>

<template>
  <FloatingTooltip
    v-if="showButton"
    placement="left"
    align="center"
    tooltip-class="base-amount-temp-unlock-floating-tooltip"
  >
    <button
      type="button"
      class="base-amount-temp-unlock-btn"
      :class="{ 'is-unlocked': isBaseAmountUnlockedOneTime }"
      @click="handleClick"
    >
      <svg
        v-if="!isBaseAmountUnlockedOneTime"
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
      >
        <rect x="4" y="11" width="16" height="9" rx="2" ry="2"></rect>
        <path d="M8 11V8a4 4 0 0 1 8 0v3"></path>
      </svg>
      <svg
        v-else
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
      >
        <rect x="4" y="11" width="16" height="9" rx="2" ry="2"></rect>
        <path d="M8 11V8a4 4 0 0 1 7.8-1"></path>
      </svg>
    </button>
    <template #content>
      <template v-if="!isBaseAmountUnlockedOneTime">
        {{ $t('ui.app.text.base_amount_temp_unlock_once') }}<br />
        {{ $t('ui.app.text.base_amount_temp_unlock_auto_lock') }}
      </template>
      <template v-else>
        {{ $t('ui.app.text.base_amount_temp_unlock_once_opened') }}<br />
        {{ $t('ui.app.text.base_amount_temp_unlock_click_again_lock') }}
      </template>
    </template>
  </FloatingTooltip>
</template>

<style scoped>
:global(body .floating-tooltip.base-amount-temp-unlock-floating-tooltip) {
  min-width: 80px;
  padding: 8px 12px;
  background-color: var(--bg-segment);
  border-color: var(--border-color);
  color: var(--text-primary);
  font-size: 12px;
  white-space: nowrap;
}

.base-amount-temp-unlock-btn {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border: none;
  border-radius: 0;
  background: transparent;
  color: var(--text-primary);
  cursor: pointer;
  transition:
    color 0.18s ease,
    opacity 0.18s ease;
  animation: base-amount-temp-unlock-breathe 1.8s ease-in-out infinite;
}

.base-amount-temp-unlock-btn:hover {
  color: var(--text-primary);
}

.base-amount-temp-unlock-btn.is-unlocked {
  color: var(--accent-gold);
  animation: none;
}

:global([data-theme='dark']) .base-amount-temp-unlock-btn:not(.is-unlocked),
:global([data-theme='hyperliquid']) .base-amount-temp-unlock-btn:not(.is-unlocked) {
  color: #f5f7fa;
}

.base-amount-temp-unlock-btn svg {
  width: 13px;
  height: 13px;
  display: block;
}

@keyframes base-amount-temp-unlock-breathe {
  0%,
  100% {
    opacity: 0.82;
    filter: drop-shadow(0 0 1px rgba(255, 255, 255, 0.08))
      drop-shadow(0 0 3px rgba(255, 255, 255, 0.12));
  }
  50% {
    opacity: 1;
    filter: drop-shadow(0 0 2px rgba(255, 255, 255, 0.18))
      drop-shadow(0 0 6px rgba(255, 255, 255, 0.2));
  }
}
</style>
