<script setup>
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'

defineProps({
  href: String,
  platform: { type: String, required: true },
  compact: Boolean,
})
const text = 'ui.app.text.monitor_record_link_'
</script>

<template>
  <FloatingTooltip v-if="href" width="max-content" tooltip-class="monitor-record-link-tooltip">
    <a class="monitor-record-action" :class="{ 'is-compact': compact }" :href="href" target="_blank"
      rel="noopener noreferrer" :aria-label="$t(text + platform + '_hint')" @click.stop>
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.2"
        stroke-linecap="round" aria-hidden="true">
        <path d="M5.5 3.925 7.462 1.962A4.65 4.65 0 0 1 14.038 8.538L12.075 10.5" />
        <path d="M5.5 3.925 7.462 1.962A4.65 4.65 0 0 1 14.038 8.538L12.075 10.5" transform="rotate(180 8 8)" />
        <path d="m5 11 6-6" />
      </svg>
    </a>
    <template #content>
      <div class="tt-title monitor-record-link-url">{{ $t(text + platform + '_url', { href }) }}</div>
      <div class="tt-desc">{{ $t(text + platform + '_hint') }}</div>
    </template>
  </FloatingTooltip>
</template>

<style scoped src="./monitorRecordActions.css"></style>
<style scoped>
:global(.floating-tooltip.monitor-record-link-tooltip[role='tooltip']) {
  max-width: min(420px, calc(100vw - 16px));
}
.monitor-record-link-url { overflow-wrap: anywhere; }
</style>
