<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import InstantOrderTooltip from '@/components/shared/InstantOrderTooltip.vue'
import InstantOrderIcon from '@/components/shared/InstantOrderIcon.vue'
import { buildInstantButtonShapes } from './instantOrderShape'

const props = defineProps({
  available: Boolean,
  modelValue: Boolean,
  locked: Boolean,
  disabled: Boolean,
  labelKey: { type: String, default: 'strategy.instant.title' },
  lockClass: { type: Object, default: () => ({}) },
})
defineEmits(['update:modelValue'])

const root = ref(null)
const shapes = ref(null)
const clipId = `instant-shape-${useId()}`
const active = computed(() => props.available && props.modelValue && !props.locked)
const shapeStyle = computed(() => active.value && shapes.value
  ? {
    '--instant-submit-clip': `path('${shapes.value.submit}')`,
    '--instant-border-width': shapes.value.borderWidth,
  }
  : {})
let observer

const measureShapes = () => {
  const flash = root.value?.querySelector('.instant-order-toggle')
  const submit = root.value?.querySelector('.instant-order-submit .action-btn')
  if (!flash || !submit) return
  const flashBox = flash.getBoundingClientRect()
  const submitBox = submit.getBoundingClientRect()
  if (!flashBox.height || !submitBox.width) return
  shapes.value = {
    ...buildInstantButtonShapes(
      submitBox.width, flashBox.height, submitBox.height, submitBox.top - flashBox.top,
      submitBox.left - flashBox.right,
    ),
    borderWidth: getComputedStyle(flash).borderLeftWidth,
  }
}

onMounted(() => {
  observer = new ResizeObserver(measureShapes)
  observer.observe(root.value)
  observer.observe(root.value.querySelector('.instant-order-submit'))
  measureShapes()
})
watch(() => props.available, async () => {
  await nextTick()
  measureShapes()
})
onBeforeUnmount(() => observer.disconnect())
</script>

<template>
  <div ref="root" class="instant-order-action" :class="{ 'instant-shape-active': active && shapes }" :style="shapeStyle">
    <InstantOrderTooltip v-if="available">
      <button type="button" class="instant-order-toggle" :class="[{ active: modelValue && !locked }, lockClass]"
        :disabled="locked || disabled" :aria-pressed="modelValue && !locked"
        :aria-label="$t(labelKey)" @click="$emit('update:modelValue', !modelValue)">
        <svg v-if="active && shapes" class="instant-order-outline" :width="shapes.width" :height="shapes.height" aria-hidden="true">
          <defs><clipPath :id="clipId"><path :d="shapes.flash" /></clipPath></defs>
          <path :d="shapes.flash" :clip-path="`url(#${clipId})`" />
        </svg>
        <slot name="icon"><InstantOrderIcon /></slot>
      </button>
      <template v-if="$slots.tooltip" #content><slot name="tooltip" /></template>
    </InstantOrderTooltip>
    <div class="instant-order-submit"><slot /></div>
  </div>
</template>

<style scoped>
.instant-order-action { display: flex; gap: 6px; width: 100%; min-width: 0; align-items: stretch; }
.instant-order-submit { flex: 1; min-width: 0; }
.instant-order-action :deep(.instant-order-trigger) { display: flex; flex-shrink: 0; }
.instant-order-toggle { position: relative; display: flex; align-items: center; justify-content: center; width: 39px; height: 100%; min-height: 32px; padding: 0; border: 1px solid var(--border-color); border-radius: 4px; background: var(--bg-input); color: var(--text-tertiary); cursor: pointer; }
.instant-order-toggle.active { color: var(--accent-gold); border-color: var(--accent-gold); }
.instant-order-toggle.locked-text:not(.active) { color: var(--text-tertiary) !important; }
.instant-shape-active .instant-order-toggle { border-color: transparent; background: transparent; z-index: 1; }
.instant-order-outline { position: absolute; top: calc(0px - var(--instant-border-width)); left: calc(0px - var(--instant-border-width)); overflow: visible; pointer-events: none; }
.instant-order-outline > path { fill: var(--bg-input); stroke: var(--accent-gold); stroke-width: calc(2 * var(--instant-border-width)); pointer-events: visiblePainted; }
.instant-order-toggle :deep(.instant-order-icon) { position: relative; pointer-events: none; }
.instant-shape-active .instant-order-submit :deep(.action-btn),
.instant-shape-active .instant-order-submit :deep(.guarded-action-button__overlay) { clip-path: var(--instant-submit-clip); }
.instant-order-toggle:disabled { cursor: not-allowed; }
.instant-order-toggle :deep(.instant-order-icon) { width: 24px; height: 24px; }
</style>
