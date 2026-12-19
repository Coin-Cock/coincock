<script setup>
import { computed } from 'vue'
import { SlotIconCopy } from '@/components/plans/base/Base_PlanSlot.vue'
import { getPmTaskIdentifierCopyValue } from './TaskCard_Detail_PM.helpers'

const props = defineProps({
  task: { type: Object, required: true },
})

const copyPayload = computed(() => getPmTaskIdentifierCopyValue(props.task))
const copyValue = computed(() => String(copyPayload.value?.value || '').trim())
const copyTitleKey = computed(() =>
  copyPayload.value?.kind === 'RAW_ASSET_ID'
    ? 'ui.task_card.tooltip.copy_raw_asset_id'
    : copyPayload.value?.kind === 'TOKEN_ID'
    ? 'ui.task_card.tooltip.copy_token_id'
    : 'ui.task_card.tooltip.copy_full_market_link',
)

const copyPmIdentifier = async () => {
  if (!copyValue.value || !navigator?.clipboard?.writeText) return
  try {
    await navigator.clipboard.writeText(copyValue.value)
  } catch (error) {
    console.error('[TaskCard_Detail_PMMarketCopyButton] Failed to copy market identifier', error)
  }
}
</script>

<template>
  <button
    v-if="copyValue"
    type="button"
    class="task-detail-pm-market-copy-btn"
    :title="$t(copyTitleKey)"
    @click.stop="copyPmIdentifier"
  >
    <SlotIconCopy />
  </button>
</template>

<style scoped>
.task-detail-pm-market-copy-btn {
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
  font: inherit;
  padding: 0;
  margin: 0 4px 0 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1em;
  height: 1em;
  vertical-align: middle;
  flex-shrink: 0;
}

.task-detail-pm-market-copy-btn:hover {
  color: var(--accent-gold);
}

.task-detail-pm-market-copy-btn:active {
  transform: translateY(1px);
}

.task-detail-pm-market-copy-btn :deep(svg) {
  width: 11px;
  height: 11px;
  flex-shrink: 0;
  pointer-events: none;
}
</style>
