<script setup>
import { computed } from 'vue'

const props = defineProps({
  layerCount: { type: Number, default: 0 },
})
const emit = defineEmits(['stack-click'])

const TASK_ALERT_STASH_LAYER_HEIGHT_PX = 14
const TASK_ALERT_STASH_LAYER_REVEAL_PX = 6
const TASK_ALERT_STASH_PARENT_COVER_PX = 2

const stackStyle = computed(() => {
  const layerCount = Number(props.layerCount) || 0
  if (layerCount <= 0) return {}
  return {
    '--task-alert-stash-stack-depth': `${layerCount * TASK_ALERT_STASH_LAYER_REVEAL_PX}px`,
  }
})

const getLayerShadowOpacity = (layerIndex) => {
  const normalizedLayerCount = Number(props.layerCount) || 0
  const normalizedLayerIndex = Number(layerIndex) || 0
  const distanceFromLast = normalizedLayerCount - normalizedLayerIndex

  if (distanceFromLast <= 0) return '0.18'
  if (distanceFromLast === 1) return '0.13'
  if (distanceFromLast === 2) return '0.09'
  return '0.035'
}

const getLayerStyle = (layerIndex) => ({
  '--task-alert-stash-layer-offset': `${layerIndex * TASK_ALERT_STASH_LAYER_REVEAL_PX - TASK_ALERT_STASH_LAYER_HEIGHT_PX + TASK_ALERT_STASH_PARENT_COVER_PX}px`,
  '--task-alert-stash-layer-z-index': `${(Number(props.layerCount) || 0) - layerIndex}`,
  '--task-alert-stash-layer-shadow-opacity': getLayerShadowOpacity(layerIndex),
})

const handleStackClick = (event) => {
  event?.stopPropagation?.()
  emit('stack-click', event)
}
</script>

<template>
  <div
    class="task-card-entry"
    :class="{ 'has-stash-stack': layerCount > 0 }"
    :style="stackStyle"
  >
    <slot />

    <div
      v-if="layerCount > 0"
      class="task-card-stash-stack"
      @click="handleStackClick"
    >
      <div
        v-for="layerIndex in layerCount"
        :key="`stash-layer-${layerIndex}`"
        class="task-card-stash-shadow"
        :style="getLayerStyle(layerIndex)"
      ></div>
    </div>
  </div>
</template>

<style scoped>
.task-card-entry {
  position: relative;
  isolation: isolate;
  z-index: 0;
}

.task-card-entry:hover,
.task-card-entry:focus-within {
  z-index: 90;
}

.task-card-entry.has-stash-stack {
  padding-bottom: var(--task-alert-stash-stack-depth, 0px);
}

.task-card-entry :deep(.card) {
  z-index: 2;
}

.task-card-stash-stack {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: var(--task-alert-stash-stack-depth, 0px);
  pointer-events: auto;
  cursor: pointer;
  z-index: 0;
}

.task-card-stash-shadow {
  position: absolute;
  left: 0;
  right: 0;
  height: 14px;
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-left-width: 3px;
  border-left-color: #8e44ad;
  border-top: none;
  border-radius: 0 0 8px 8px;
  overflow: hidden;
  top: 0;
  transform: translateY(var(--task-alert-stash-layer-offset, 0px));
  z-index: var(--task-alert-stash-layer-z-index, 0);
}

.task-card-stash-shadow::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 6px;
  background: linear-gradient(
    to bottom,
    rgba(0, 0, 0, 0) 0%,
    rgba(0, 0, 0, var(--task-alert-stash-layer-shadow-opacity, 0.035)) 100%
  );
  pointer-events: none;
}
</style>
