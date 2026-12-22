<!-- src/components/common/AmountSlider.vue -->
<script setup>
import { computed, ref, onUnmounted } from 'vue'

const props = defineProps({
  // 接收百分比 (0-100)
  modelValue: { type: Number, default: 0 },
  // 可选：自定义节点
  snapNodes: { type: Array, default: () => [0, 25, 33, 50, 66, 75, 100] },
})

const emit = defineEmits(['update:modelValue', 'change'])

const sliderRef = ref(null)
const isDragging = ref(false)
const isTooltipVisible = ref(false)
let tooltipTimer = null
let activePointer = null

const sliderTooltipStyle = computed(() => {
  if (!sliderRef.value) return {}
  const rect = sliderRef.value.getBoundingClientRect()
  return {
    left: `${rect.left + rect.width * (props.modelValue / 100)}px`,
    top: `${rect.top - 8}px`,
  }
})

const flashTooltip = () => {
  if (isDragging.value) return
  isTooltipVisible.value = true
  if (tooltipTimer) clearTimeout(tooltipTimer)
  tooltipTimer = setTimeout(() => {
    if (!isDragging.value) isTooltipVisible.value = false
  }, 1500)
}

const updateValue = (pct) => {
  emit('update:modelValue', pct)
  emit('change', pct)
}

const readPointerValue = (clientX) => {
  const rect = sliderRef.value.getBoundingClientRect()
  return rect.width
    ? Math.max(0, Math.min(100, (clientX - rect.left) / rect.width * 100))
    : props.modelValue
}

const selectTrack = (clientX) => {
  const pct = readPointerValue(clientX)
  const closest = props.snapNodes.reduce((prev, curr) => {
    return Math.abs(curr - pct) < Math.abs(prev - pct) ? curr : prev
  }, props.snapNodes[0] ?? pct)
  updateValue(closest)
  flashTooltip()
}

const beginDrag = () => {
  isDragging.value = true
  isTooltipVisible.value = true
  if (tooltipTimer) clearTimeout(tooltipTimer)
}

const handlePointerDown = (event) => {
  if (!event.isPrimary || event.button !== 0 || activePointer) return
  const onThumb = Boolean(event.target.closest('.slider-thumb'))
  const isMobileTouch = event.pointerType !== 'mouse' &&
    document.documentElement.classList.contains('is-app-mobile')
  if (!isMobileTouch && !onThumb) {
    selectTrack(event.clientX)
    return
  }
  if (event.pointerType === 'mouse') event.preventDefault()
  sliderRef.value.setPointerCapture(event.pointerId)
  activePointer = { id: event.pointerId, x: event.clientX, onThumb }
  if (onThumb) beginDrag()
}

const handlePointerMove = (event) => {
  if (activePointer?.id !== event.pointerId) return
  if (!isDragging.value) {
    if (Math.abs(event.clientX - activePointer.x) < 4) return
    beginDrag()
  }
  updateValue(readPointerValue(event.clientX))
}

const finishPointer = (event) => {
  if (activePointer?.id !== event.pointerId) return
  const selectOnRelease = event.type === 'pointerup' && !activePointer.onThumb && !isDragging.value
  activePointer = null
  isDragging.value = false
  isTooltipVisible.value = false
  if (selectOnRelease) selectTrack(event.clientX)
}

onUnmounted(() => {
  if (tooltipTimer) clearTimeout(tooltipTimer)
})
</script>

<template>
  <div class="binance-slider-wrapper">
    <div
      ref="sliderRef"
      class="slider-track-container"
      @pointerdown="handlePointerDown"
      @pointermove="handlePointerMove"
      @pointerup="finishPointer"
      @pointercancel="finishPointer"
      @lostpointercapture="finishPointer"
    >
      <div class="track-bg"></div>
      <div class="track-fill" :style="{ width: modelValue + '%' }"></div>
      <div
        v-for="node in snapNodes"
        :key="node"
        class="slider-node"
        :class="{ active: modelValue >= node }"
        :style="{ left: node + '%' }"
      ></div>
      <div class="slider-thumb" :style="{ left: modelValue + '%' }">
        <div class="thumb-diamond"></div>
      </div>
    </div>
    <Teleport to="body">
      <div v-if="isTooltipVisible" class="slider-tooltip" :style="sliderTooltipStyle">
        {{ modelValue.toFixed(0) }}%
      </div>
    </Teleport>
  </div>
</template>

<!-- 样式已在 main.css 全局定义，这里不需要 scoped -->
<style scoped>
.binance-slider-wrapper {
  width: 100%;
  height: 100%; /* 适应父容器 */
  display: flex;
  align-items: center;
  user-select: none;
  padding: 0 5px;
  box-sizing: border-box;
}
.slider-track-container {
  width: 100%;
  height: 14px;
  position: relative;
  display: flex;
  align-items: center;
  cursor: pointer;
}

/* 其他样式依赖全局 main.css */
</style>
