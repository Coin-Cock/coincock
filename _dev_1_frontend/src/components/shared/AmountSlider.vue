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

const handleTrackClick = (e) => {
  if (isDragging.value) return
  const rect = sliderRef.value.getBoundingClientRect()
  const clickX = e.clientX - rect.left
  let pct = (clickX / rect.width) * 100
  pct = Math.max(0, Math.min(100, pct))

  // 吸附逻辑
  const closest = props.snapNodes.reduce((prev, curr) => {
    return Math.abs(curr - pct) < Math.abs(prev - pct) ? curr : prev
  })
  updateValue(closest)
  flashTooltip()
}

const startDrag = (e) => {
  e.preventDefault()
  isDragging.value = true
  isTooltipVisible.value = true
  if (tooltipTimer) clearTimeout(tooltipTimer)

  const onMouseMove = (moveEvent) => {
    if (!sliderRef.value) return
    const rect = sliderRef.value.getBoundingClientRect()
    const moveX = moveEvent.clientX - rect.left
    let pct = (moveX / rect.width) * 100
    pct = Math.max(0, Math.min(100, pct))
    updateValue(pct)
  }

  const onMouseUp = () => {
    isDragging.value = false
    isTooltipVisible.value = false
    document.removeEventListener('mousemove', onMouseMove)
    document.removeEventListener('mouseup', onMouseUp)
  }

  document.addEventListener('mousemove', onMouseMove)
  document.addEventListener('mouseup', onMouseUp)
}

onUnmounted(() => {
  if (tooltipTimer) clearTimeout(tooltipTimer)
})
</script>

<template>
  <div class="binance-slider-wrapper">
    <div class="slider-track-container" ref="sliderRef" @mousedown="handleTrackClick">
      <div class="track-bg"></div>
      <div class="track-fill" :style="{ width: modelValue + '%' }"></div>
      <div
        v-for="node in snapNodes"
        :key="node"
        class="slider-node"
        :class="{ active: modelValue >= node }"
        :style="{ left: node + '%' }"
      ></div>
      <div class="slider-thumb" :style="{ left: modelValue + '%' }" @mousedown.stop="startDrag">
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
