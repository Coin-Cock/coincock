<!-- src/components/common/InfoIcon.vue -->
<script setup>
import { computed, useAttrs } from 'vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps({
  title: { type: String, default: '' },
  // 控制宽度，默认 240px，可以传 '320px' 等
  width: { type: String, default: '240px' },
  // 对齐方式: 'center' (默认, 居中), 'right' (靠右, 用于右上角图标)
  align: { type: String, default: 'center' },
  tooltipClass: { type: [String, Array, Object], default: '' },
})

const attrs = useAttrs()
const tooltipAlign = computed(() => (props.align === 'right' ? 'end' : props.align))
const resolvedTooltipClass = computed(() => ['info-tooltip', props.tooltipClass])
const triggerAttrs = computed(() => {
  const { class: _class, style: _style, ...rest } = attrs
  return rest
})
</script>

<template>
  <FloatingTooltip
    placement="bottom"
    :align="tooltipAlign"
    :width="width"
    :tooltip-class="resolvedTooltipClass"
  >
    <span v-bind="triggerAttrs" class="info-icon-wrapper" :class="attrs.class" :style="attrs.style">
      <!-- 图标 -->
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
        class="info-icon"
      >
        <circle cx="12" cy="12" r="10"></circle>
        <line x1="12" y1="16" x2="12" y2="12"></line>
        <line x1="12" y1="8" x2="12.01" y2="8"></line>
      </svg>
    </span>

    <template #content>
      <div v-if="title" class="tt-title">{{ title }}</div>
      <slot></slot>
    </template>
  </FloatingTooltip>
</template>

<style scoped>
.info-icon-wrapper {
  position: relative;
  display: flex;
  align-items: center;
  cursor: help;
  /* 确保自身不被压缩 */
  flex-shrink: 0;
}

.info-icon {
  width: 14px;
  height: 14px;
  color: var(--text-tertiary);
  transition: color 0.2s;
}

.info-icon-wrapper:hover .info-icon {
  color: var(--accent-gold);
}
</style>
