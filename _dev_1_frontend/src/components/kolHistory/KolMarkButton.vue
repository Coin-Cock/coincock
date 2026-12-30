<script setup>
import { computed } from 'vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import KolMarkIcon from './KolMarkIcon.vue'
import { kolText, useKolHistory } from './useKolHistory'

const props = defineProps({
  platform: String, tab: String, cardId: String, recordId: String,
  accountId: String, venue: String, time: String, body: String, compact: Boolean,
})
const kol = useKolHistory()
const record = computed(() => ({
  platform: props.platform, tab: props.tab, card_id: props.cardId, record_id: props.recordId,
  account_id: props.accountId || '', venue: props.venue || '', time: props.time, body: props.body,
}))
const visible = computed(() => props.recordId && props.time && kol?.owner(props.platform, props.cardId))
</script>

<template>
  <FloatingTooltip v-if="visible" width="max-content" tooltip-class="kol-mark-tooltip">
    <button type="button" class="monitor-record-action kol-mark-button"
      :class="{ 'is-compact': compact }"
      :aria-label="$t(kolText + 'mark')" @click.stop="kol.mark(record)">
      <KolMarkIcon />
    </button>
    <template #content>
      <div class="tt-title">{{ $t(kolText + 'mark') }}</div>
      <i18n-t :keypath="kolText + 'mark_hint'" scope="global" tag="div" class="tt-desc">
        <template #details><span class="twitter-monitor-tooltip-token">{{ $t(kolText + 'mark_details_label') }}</span></template>
      </i18n-t>
    </template>
  </FloatingTooltip>
</template>

<style scoped src="../twitterMonitor/twitter-monitor-tooltip-tokens.css"></style>
<style scoped src="../socialMedia/monitorRecordActions.css"></style>
<style scoped>
:global(.floating-tooltip.kol-mark-tooltip[role='tooltip']) {
  max-width: min(380px, calc(100vw - 16px));
}
</style>

<style>
.kol-jump-highlight { outline: var(--jump-highlight-outline, 1px solid var(--accent-gold)); outline-offset: -1px;
  box-shadow: var(--jump-highlight-shadow, 0 0 12px var(--accent-gold)); }
</style>
