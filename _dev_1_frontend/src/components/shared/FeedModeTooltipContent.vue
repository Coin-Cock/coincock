<script setup>
import { tGlobal } from '@/i18n'

defineProps({
  text: { type: String, required: true },
  wsLastLocked: { type: Boolean, default: false },
})
</script>

<template>
  <span class="feed-mode-tooltip-content">{{ text }}<span
    v-if="wsLastLocked"
    class="feed-mode-tooltip-note"
  >{{ '\n\n' }}{{ tGlobal('ui.app.text.hyperliquid_last_feed_precision_locked') }}</span></span>
</template>

<style scoped>
.feed-mode-tooltip-content {
  white-space: pre-line;
}

.feed-mode-tooltip-note {
  color: var(--tooltip-text-tertiary);
}

:global(body .floating-tooltip.feed-mode-floating-tooltip) {
  min-width: 190px;
  max-width: min(280px, calc(100vw - 16px));
  padding: 10px 12px;
  color: var(--tooltip-text-primary);
  font-size: 12px;
  line-height: 1.45;
  white-space: pre-line;
}
</style>
