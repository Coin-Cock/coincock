<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'

const props = defineProps({
  notice: { type: Object, required: true },
  read: Boolean,
  readDisabled: Boolean,
})
const emit = defineEmits(['toggle-read'])
const bodyId = useId()
const fullContent = ref(null)
const fullHeight = ref(0)
const twoLineHeight = ref(0)
const expanded = ref(false)
const lampLabel = computed(() => `ui.notification_center.${props.read ? 'read' : `priority_${props.notice.priority}`}`)
const expandable = computed(() => fullHeight.value > twoLineHeight.value + 1)
const previewHeight = computed(() => fullHeight.value ?
  `${expanded.value ? fullHeight.value : Math.min(fullHeight.value, twoLineHeight.value)}px` : undefined)
let observer

function measure() {
  if (!fullContent.value) return
  twoLineHeight.value = Number.parseFloat(getComputedStyle(fullContent.value).lineHeight) * 2
  fullHeight.value = fullContent.value.getBoundingClientRect().height
  if (!expandable.value) expanded.value = false
}

onMounted(() => {
  observer = new ResizeObserver(measure)
  observer.observe(fullContent.value)
  measure()
})
onBeforeUnmount(() => observer?.disconnect())
watch(() => props.notice.body, () => {
  expanded.value = false
  void nextTick(measure)
})
</script>

<template>
  <article class="notice notification-center-row" :class="{ 'is-read': read }" :data-priority="notice.priority">
    <div class="notice__heading">
      <span
        class="notice__lamp"
        role="img"
        :aria-label="$t(lampLabel)"
        :title="$t(lampLabel)"
      ></span>
      <h2>{{ notice.title }}</h2>
      <div class="notice__heading-actions">
        <time :datetime="notice.publishedAt">{{ formatDateTimeInAppTimeZone(notice.timestamp) }}</time>
        <button class="notification-center__read-button" type="button" :disabled="readDisabled" @click="emit('toggle-read')">
          {{ $t(read ? 'ui.notification_center.mark_unread' : 'ui.notification_center.mark_read') }}
        </button>
      </div>
    </div>
    <div class="notice__details">
      <div :id="bodyId" class="notice__preview" :class="{ 'is-measuring': !fullHeight }" :style="{ height: previewHeight }">
        <p ref="fullContent">{{ notice.body }}</p>
      </div>
      <div v-if="expandable" class="notice__actions">
        <button
          class="notice__toggle"
          type="button"
          :aria-controls="bodyId"
          :aria-expanded="expanded"
          @click="expanded = !expanded"
        >
          {{ $t(expanded ? 'ui.notification_center.collapse' : 'ui.notification_center.expand') }}
          <svg viewBox="0 0 16 12" fill="none" aria-hidden="true">
            <path d="M2 4 8 8 14 4" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </button>
      </div>
    </div>
  </article>
</template>

<style scoped>
.notice {
  --lamp-normal: #579fdb;
  --lamp-important: #19835f;
  --lamp-urgent: #cf3c48;
  --lamp: var(--lamp-normal);
  --notice-detail-size: 0.78rem;
  --notice-line-height: 1.18rem;
  --notice-muted: color-mix(in srgb, var(--text-primary) 57%, var(--bg-card));
  min-width: 0;
  padding: var(--notice-action-inset);
  padding-inline-start: var(--notice-content-inset);
  color: var(--text-primary);
  overflow-wrap: anywhere;
}

.notice[data-priority='important'] { --lamp: var(--lamp-important); }
.notice[data-priority='urgent'] { --lamp: var(--lamp-urgent); }
.notice.is-read { --lamp: var(--text-tertiary); }

:global([data-theme='dark'] .notification-center-row),
:global([data-theme='hyperliquid'] .notification-center-row) {
  --lamp-normal: #86c5ff;
  --lamp-important: #53d5a3;
  --lamp-urgent: #ff7078;
}

.notice__heading {
  --notice-lamp-size: 8px;
  display: grid;
  grid-template-columns: 9px minmax(0, 1fr) auto;
  align-items: start;
  gap: 10px;
  margin-block-end: 4px;
  font-size: 1.125rem;
  line-height: 1.4;
}

.notice__heading h2 {
  margin: 0;
  font-size: inherit;
  font-weight: 720;
  line-height: inherit;
}

.notice__lamp {
  width: var(--notice-lamp-size);
  height: var(--notice-lamp-size);
  margin-block-start: calc((1lh - var(--notice-lamp-size)) / 2);
  border-radius: 50%;
  background: var(--lamp);
}

.notice[data-priority='urgent']:not(.is-read) .notice__lamp {
  animation: notice-lamp 1.7s ease-in-out infinite;
}

.notice__heading-actions {
  display: flex;
  align-items: center;
  justify-content: end;
  gap: 8px;
  min-height: 1lh;
}

.notice__heading-actions time {
  color: var(--text-secondary);
  font-size: var(--notice-detail-size);
  font-variant-numeric: tabular-nums;
}

@media (max-width: 420px) {
  .notice__heading {
    grid-template-columns: 9px minmax(0, 1fr);
    row-gap: 4px;
  }

  .notice__heading-actions { grid-column: 2; }
}

.notice__preview {
  overflow: hidden;
  transition: height 220ms ease;
}

.notice__preview.is-measuring { max-height: calc(var(--notice-line-height) * 2); }

.notice__preview p {
  margin: 0;
  font-size: var(--notice-detail-size);
  line-height: var(--notice-line-height);
  white-space: pre-wrap;
}

.notice__toggle {
  font: inherit;
  font-size: 0.8rem;
  color: var(--text-secondary);
  background: transparent;
  cursor: pointer;
}

.notice__actions { display: flex; justify-content: end; }

.notice__toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 0;
  border: 0;
  line-height: var(--notice-line-height);
}

.notice__toggle svg { width: 12px; transition: transform 220ms ease; }
.notice__toggle[aria-expanded='true'] svg { transform: rotate(180deg); }

.notice.is-read:not(:hover, :focus-within) :is(h2, p, .notification-center__read-button) {
  color: var(--notice-muted);
}
.notice.is-read .notice__toggle {
  color: color-mix(in srgb, var(--text-secondary) 72%, var(--bg-card));
}

@keyframes notice-lamp {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.36; }
}

@media (prefers-reduced-motion: reduce) {
  .notice *, .notice[data-priority='urgent']:not(.is-read) .notice__lamp { animation: none; transition: none; }
}
</style>
