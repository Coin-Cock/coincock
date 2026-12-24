<script setup>
import { computed } from 'vue'
import { tGlobal } from '@/i18n'
import { SlotIconCopy } from '@/components/plans/base/Base_PlanSlot.vue'
import { buildAlertTaskDetailRows } from './TaskCard_Detail_Alert.helpers'
import { useSharedNowTicker } from './useSharedNowTicker'

const props = defineProps({
  task: { type: Object, required: true },
  allTasks: { type: Object, default: () => ({}) },
})

const nowTs = useSharedNowTicker()

const normalizeSegments = (value) => {
  if (Array.isArray(value)) {
    return value.map((segment) => ({
      text: String(segment?.text ?? ''),
      class: segment?.class || '',
    }))
  }
  if (value && typeof value === 'object' && 'amount' in value) {
    return [
      {
        text: String(value.amount ?? '--'),
        class: 'task-detail-alert__pm-cents-amount',
      },
      {
        text: String(value.suffix ?? ''),
        class: 'task-detail-alert__pm-cents-suffix',
      },
    ].filter((segment) => segment.text !== '')
  }
  return [{ text: String(value ?? ''), class: '' }]
}

const isSegmentArray = (value) => Array.isArray(value)

const detailRows = computed(() => buildAlertTaskDetailRows(props.task, props.allTasks, nowTs.value))

const alertCopyLink = async (rawLink) => {
  const normalized = String(rawLink || '').trim()
  if (!normalized || !navigator?.clipboard?.writeText) return
  try {
    await navigator.clipboard.writeText(normalized)
  } catch (error) {
    console.error('[TaskCard_Detail_Alert]', tGlobal('ui.frontend_log.link_copy_failed'), error)
  }
}

const alertGetCopyLink = (rowPart) => String(rowPart?.copyLink || '').trim()
const alertGetCopyTitleKey = (rowPart) =>
  rowPart?.copyTitleKey || (rowPart?.copyKind === 'RAW_ASSET_ID'
    ? 'ui.task_card.tooltip.copy_raw_asset_id'
    : rowPart?.copyKind === 'TOKEN_ID'
    ? 'ui.task_card.tooltip.copy_token_id'
    : 'ui.task_card.tooltip.copy_full_market_link')
</script>

<template>
  <div
    v-for="row in detailRows"
    :key="row.key"
    class="info-row"
    :class="[row.class, { 'task-detail-alert__row--full': row.layout === 'full' }]"
  >
    <div
      v-if="row.layout === 'full'"
      class="info-item info-item--full task-detail-alert__item--full"
    >
      <strong>{{ row.full.label }}</strong>
      <button
        v-if="alertGetCopyLink(row.full)"
        type="button"
        class="task-detail-alert__copy-btn"
        :title="$t(alertGetCopyTitleKey(row.full))"
        @click.stop="alertCopyLink(alertGetCopyLink(row.full))"
      >
        <SlotIconCopy />
      </button>
      <span class="task-detail-alert__value">
        <template
          v-for="(segment, index) in normalizeSegments(row.full.value)"
          :key="`${row.key}-full-value-${index}`"
        >
          <span :class="segment.class">{{ segment.text }}</span>
        </template>
        <span
          v-if="row.full.subtext"
          class="task-subtext"
          style="margin-left: 8px"
        >
          <template v-if="isSegmentArray(row.full.subtext)">
            <template
              v-for="(segment, index) in normalizeSegments(row.full.subtext)"
              :key="`${row.key}-full-subtext-${index}`"
            >
              <span :class="segment.class">{{ segment.text }}</span>
            </template>
          </template>
          <template v-else>{{ row.full.subtext }}</template>
        </span>
      </span>
    </div>
    <template v-else>
      <div class="info-item">
        <strong>{{ row.left.label }}</strong>
        <component v-if="row.left.actions" :is="row.left.actions.component" v-bind="row.left.actions.props" />
        <button
          v-if="alertGetCopyLink(row.left)"
          type="button"
          class="task-detail-alert__copy-btn"
          :title="$t(alertGetCopyTitleKey(row.left))"
          @click.stop="alertCopyLink(alertGetCopyLink(row.left))"
        >
          <SlotIconCopy />
        </button>
        <span class="task-detail-alert__value">
          <template
            v-for="(segment, index) in normalizeSegments(row.left.value)"
            :key="`${row.key}-left-value-${index}`"
          >
            <span :class="segment.class">{{ segment.text }}</span>
          </template>
          <span
            v-if="row.left.subtext"
            class="task-subtext"
            style="margin-left: 8px"
          >
            <template v-if="isSegmentArray(row.left.subtext)">
              <template
                v-for="(segment, index) in normalizeSegments(row.left.subtext)"
                :key="`${row.key}-left-subtext-${index}`"
              >
                <span :class="segment.class">{{ segment.text }}</span>
              </template>
            </template>
            <template v-else>{{ row.left.subtext }}</template>
          </span>
        </span>
      </div>
      <div class="info-item">
        <strong>{{ row.right.label }}</strong>
        <span class="task-detail-alert__value">
          <template
            v-for="(segment, index) in normalizeSegments(row.right.value)"
            :key="`${row.key}-right-value-${index}`"
          >
            <span :class="segment.class">{{ segment.text }}</span>
          </template>
          <span
            v-if="row.right.subtext"
            class="task-subtext"
            style="margin-left: 8px"
          >
            <template v-if="isSegmentArray(row.right.subtext)">
              <template
                v-for="(segment, index) in normalizeSegments(row.right.subtext)"
                :key="`${row.key}-right-subtext-${index}`"
              >
                <span :class="segment.class">{{ segment.text }}</span>
              </template>
            </template>
            <template v-else>{{ row.right.subtext }}</template>
          </span>
        </span>
      </div>
    </template>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped src="./alert/relativeStrength.css"></style>
<style scoped>
.task-detail-alert__row--full {
  justify-content: flex-start;
}

.task-detail-alert__item--full {
  flex-basis: 100%;
  align-items: flex-start;
}

.task-detail-alert__value {
  white-space: normal;
  word-break: break-all;
}

.info-item :deep(.task-detail-alert__copy-btn) {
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

.info-item :deep(.task-detail-alert__copy-btn:hover) {
  color: var(--accent-gold);
}

.info-item :deep(.task-detail-alert__copy-btn:active) {
  transform: translateY(1px);
}

.info-item :deep(.task-detail-alert__copy-btn svg) {
  width: 11px;
  height: 11px;
  flex-shrink: 0;
  pointer-events: none;
}

.task-detail-alert__value > span.task-detail-alert__average-value {
  color: var(--accent-gold);
  font-weight: 600;
  line-height: 1;
}

.task-detail-alert__pm-cents-amount {
  color: var(--accent-gold);
  font-weight: 600;
  line-height: 1;
}

.task-detail-alert__pm-cents-suffix {
  color: var(--text-primary);
  font-weight: 600;
  line-height: 1;
  position: relative;
  top: -0.1em;
  margin-left: 4px;
}

.task-detail-alert__value span.task-detail-alert__formula-segment--active-ref {
  color: var(--accent-gold) !important;
  font-weight: 700 !important;
}

.task-detail-alert__value span.task-detail-alert__formula-segment--result {
  color: var(--accent-gold) !important;
  font-weight: 700 !important;
}

.task-subtext span {
  color: inherit !important;
  font-weight: inherit !important;
  font-family: inherit !important;
  line-height: inherit !important;
}
</style>
