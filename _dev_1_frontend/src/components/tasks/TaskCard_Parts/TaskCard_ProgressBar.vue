<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import {
  getBarWidths,
  getTwapBarWidths,
  getTwbpBarWidths,
  normalizeProgressStrategyName,
  shouldShowWickCountdownBar,
} from './TaskCard_ProgressBar.helpers'

const props = defineProps({
  task: { type: Object, required: true },
})

const TASK_TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL'])
const normalizedStrategyName = computed(() => normalizeProgressStrategyName(props.task))

const getTaskBarWidths = (task) => {
  const strategyName = normalizeProgressStrategyName(task)
  if (strategyName === 'twap') return getTwapBarWidths(task)
  if (strategyName === 'twbp') return getTwbpBarWidths(task)
  return getBarWidths(task)
}

const toFiniteNumber = (value) => {
  const n = Number.parseFloat(value)
  return Number.isFinite(n) ? n : 0
}

const toPositiveAmount = (value) => {
  const n = toFiniteNumber(value)
  return n > 0 ? n : 0
}

const clampPercent = (value) => Math.min(100, Math.max(0, toFiniteNumber(value)))

const toBoolean = (value) => {
  if (value === true || value === false) return value
  if (value === 1 || value === 0) return Boolean(value)
  const text = String(value ?? '').trim().toLowerCase()
  return text === 'true' || text === '1'
}

const getProgressTotalAmount = (task) => toPositiveAmount(task?.params?.amount || 0)

const getProgressSegments = (task, statsKey) => {
  const segments = task?.realtime_stats?.[statsKey]
  return Array.isArray(segments) ? segments : []
}

const buildProgressDividerLines = (segmentAmounts, totalAmount, keyPrefix) => {
  const dividerLines = []
  if (totalAmount <= 0 || !Array.isArray(segmentAmounts) || segmentAmounts.length <= 1) {
    return dividerLines
  }

  let cumulativeAmount = 0
  let dividerCount = 0
  let lastLeft = -1
  for (let i = 0; i < segmentAmounts.length; i += 1) {
    const left = totalAmount > 0 ? clampPercent((cumulativeAmount / totalAmount) * 100) : 0
    if (
      i > 0 &&
      left > 0 &&
      left < 100 &&
      Math.abs(left - lastLeft) > 1e-6
    ) {
      dividerLines.push({ key: `${keyPrefix}-${dividerCount}`, left })
      dividerCount += 1
      lastLeft = left
    }
    cumulativeAmount += toPositiveAmount(segmentAmounts[i] || 0)
  }

  return dividerLines
}

const buildSegmentLayers = (segments, totalAmount, keyPrefix, options = {}) => {
  const dividerAmounts = []
  const launchSegments = []
  const filledSegments = []
  let cumulativeAmount = 0

  for (let i = 0; i < segments.length; i += 1) {
    const segment = segments[i] || {}
    const effectiveAmount = toPositiveAmount(segment.effective_amount || 0)
    dividerAmounts.push(effectiveAmount)

    const left = totalAmount > 0 ? clampPercent((cumulativeAmount / totalAmount) * 100) : 0
    const width = totalAmount > 0 ? clampPercent((effectiveAmount / totalAmount) * 100) : 0

    if (width > 0) {
      if (typeof options.pendingWhen === 'function' && options.pendingWhen(segment)) {
        launchSegments.push({ key: `${keyPrefix}-p-${i}`, left, width })
      }
      if (typeof options.filledWhen === 'function' && options.filledWhen(segment)) {
        filledSegments.push({ key: `${keyPrefix}-f-${i}`, left, width })
      }
    }

    cumulativeAmount += effectiveAmount
  }

  return {
    totalAmount: cumulativeAmount,
    dividerLines: buildProgressDividerLines(dividerAmounts, totalAmount, `${keyPrefix}-d`),
    launchSegments,
    filledSegments,
  }
}

const getTwapProgressLayers = (task) => {
  const totalAmount = getProgressTotalAmount(task)
  const segments = getProgressSegments(task, 'twap_progress_segments')
  const layers = buildSegmentLayers(segments, totalAmount, 'twap', {
    pendingWhen: (segment) => !toBoolean(segment?.resolved),
    filledWhen: (segment) => toBoolean(segment?.resolved) && toPositiveAmount(segment?.real_amount) > 0,
  })

  return {
    coverage: totalAmount > 0 ? clampPercent((layers.totalAmount / totalAmount) * 100) : 0,
    dividerLines: layers.dividerLines,
    launchSegments: layers.launchSegments,
    filledSegments: layers.filledSegments,
  }
}

const getTwbpProgressLayers = (task) => {
  const totalAmount = getProgressTotalAmount(task)
  const segments = getProgressSegments(task, 'twbp_progress_segments')
  const layers = buildSegmentLayers(segments, totalAmount, 'twbp', {
    pendingWhen: (segment) => toBoolean(segment?.launched) && !toBoolean(segment?.resolved),
    filledWhen: (segment) => toBoolean(segment?.resolved) && toPositiveAmount(segment?.real_amount) > 0,
  })

  const baseAmount = segments.reduce((sum, segment) => {
    if (!toBoolean(segment?.base_visible)) return sum
    return sum + toPositiveAmount(segment?.effective_amount || 0)
  }, 0)

  return {
    coverage: totalAmount > 0 ? clampPercent((baseAmount / totalAmount) * 100) : 0,
    dividerLines: layers.dividerLines,
    launchSegments: layers.launchSegments,
    filledSegments: layers.filledSegments,
  }
}

const twapProgressLayers = computed(() => getTwapProgressLayers(props.task))
const twbpProgressLayers = computed(() => getTwbpProgressLayers(props.task))

const wickSmoothWidth = ref(0)
let wickRafId = null

const updateWickAnim = () => {
  if (shouldShowWickCountdownBar(props.task)) {
    wickSmoothWidth.value = getBarWidths(props.task).solid
    wickRafId = requestAnimationFrame(updateWickAnim)
  } else {
    wickSmoothWidth.value = 0
  }
}

watch(
  () => [
    props.task.status,
    props.task.strategy_name,
    props.task.realtime_stats?.s1_phase,
    props.task.realtime_stats?.s2_phase,
    props.task.params?.s1_enable,
    props.task.params?.s2_enable,
  ],
  ([st, name]) => {
    if (name === 'wick' && st === 'RUNNING' && shouldShowWickCountdownBar(props.task)) {
      if (!wickRafId) updateWickAnim()
    } else {
      if (wickRafId) {
        cancelAnimationFrame(wickRafId)
        wickRafId = null
      }
      if (name === 'wick') {
        wickSmoothWidth.value = 0
      }
    }
  },
  { immediate: true },
)

onUnmounted(() => {
  if (wickRafId) cancelAnimationFrame(wickRafId)
})

const shouldShowProgressBar = computed(
  () =>
    (normalizedStrategyName.value === 'twap' &&
      (['RUNNING', 'SETTLING'].includes(props.task.status) ||
        TASK_TERMINAL_STATUSES.has(String(props.task.status || '').toUpperCase()))) ||
    (normalizedStrategyName.value === 'twbp' &&
      (['RUNNING', 'SETTLING'].includes(props.task.status) ||
        TASK_TERMINAL_STATUSES.has(String(props.task.status || '').toUpperCase()))) ||
    (normalizedStrategyName.value === 'wick' && shouldShowWickCountdownBar(props.task)) ||
    props.task.status === 'LOADING',
)

const isTwbpTerminal = computed(() =>
  TASK_TERMINAL_STATUSES.has(String(props.task.status || '').toUpperCase()),
)
</script>

<template>
  <div v-if="shouldShowProgressBar" class="progress-bar">
    <template v-if="normalizedStrategyName === 'twap'">
      <div
        v-for="divider in twapProgressLayers.dividerLines"
        :key="divider.key"
        class="progress-segment-divider"
        :style="{ left: divider.left + '%' }"
      ></div>
      <div class="fill twbp-judge" :style="{ width: twapProgressLayers.coverage + '%' }"></div>
      <div
        v-for="seg in twapProgressLayers.launchSegments"
        :key="seg.key"
        class="fill ghost twbp-segment"
        :style="{ left: seg.left + '%', width: seg.width + '%' }"
      ></div>
      <div
        v-for="seg in twapProgressLayers.filledSegments"
        :key="seg.key"
        class="fill solid twbp-segment"
        :style="{ left: seg.left + '%', width: seg.width + '%' }"
      ></div>
      <div class="fill twbp-judge-shine" :style="{ width: twapProgressLayers.coverage + '%' }">
        <div class="pulse-wave"></div>
      </div>
    </template>
    <template v-else-if="normalizedStrategyName === 'twbp'">
      <div
        v-for="divider in twbpProgressLayers.dividerLines"
        :key="divider.key"
        class="progress-segment-divider"
        :style="{ left: divider.left + '%' }"
      ></div>
      <div class="fill twbp-judge" :style="{ width: twbpProgressLayers.coverage + '%' }"></div>
      <div
        v-for="seg in twbpProgressLayers.launchSegments"
        :key="seg.key"
        class="fill twbp-segment twbp-segment-ghost"
        :style="{ left: seg.left + '%', width: seg.width + '%' }"
      ></div>
      <div
        v-for="seg in twbpProgressLayers.filledSegments"
        :key="seg.key"
        class="fill twbp-segment twbp-segment-solid"
        :style="{ left: seg.left + '%', width: seg.width + '%' }"
      ></div>
      <div
        v-if="!isTwbpTerminal"
        class="fill twbp-judge-shine"
        :style="{ width: twbpProgressLayers.coverage + '%' }"
      >
        <div class="pulse-wave"></div>
      </div>
    </template>
    <template v-else-if="normalizedStrategyName === 'wick'">
      <div
        class="fill solid wick-fill"
        :class="{
          settling: task.status === 'SETTLING',
        }"
        :style="{
          width: wickSmoothWidth + '%',
        }"
      ></div>
    </template>
    <template v-else>
      <div class="fill ghost" :style="{ width: getTaskBarWidths(task).ghost + '%' }">
        <div class="pulse-wave"></div>
      </div>

      <div
        class="fill solid"
        :class="{
          settling: task.status === 'SETTLING',
        }"
        :style="{
          width: getTaskBarWidths(task).solid + '%',
        }"
      ></div>
    </template>
  </div>
</template>

<style scoped>
.progress-bar {
  height: 6px;
  background: var(--bg-segment);
  margin: 12px 0;
  border-radius: 2px;
  overflow: hidden;
  position: relative;
}

.fill {
  height: 100%;
  position: absolute;
  top: 0;
  left: 0;
  transition: width 0.5s;
}

.fill.solid {
  background: var(--accent-green);
  z-index: 2;
}

.fill.solid.settling {
  background: var(--accent-gold);
}

.fill.ghost {
  background: rgba(46, 189, 133, 0.3);
  z-index: 1;
}

.fill.twbp-judge {
  background: rgba(255, 255, 255, 0.26);
  z-index: 0;
}

.fill.twbp-segment {
  transition: left 0.35s, width 0.35s, opacity 0.35s;
}

.fill.twbp-segment-ghost {
  background: rgba(46, 189, 133, 0.34);
  z-index: 1;
}

.fill.twbp-segment-solid {
  background: var(--accent-green);
  z-index: 2;
}

.progress-segment-divider {
  position: absolute;
  top: 1px;
  bottom: 1px;
  width: 1px;
  transform: translateX(-0.5px);
  background: linear-gradient(
    180deg,
    rgba(248, 251, 255, 0.3) 0%,
    rgba(220, 229, 240, 0.18) 52%,
    rgba(255, 255, 255, 0.09) 100%
  );
  box-shadow:
    -1px 0 0 rgba(0, 0, 0, 0.24),
    1px 0 0 rgba(235, 242, 252, 0.12),
    0 0 0 1px rgba(0, 0, 0, 0.02);
  opacity: 0.78;
  z-index: 4;
  pointer-events: none;
}

.fill.twbp-judge-shine {
  background: transparent;
  z-index: 3;
  overflow: hidden;
  pointer-events: none;
}

.pulse-wave {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  background: linear-gradient(
    90deg,
    transparent 0%,
    rgba(255, 255, 255, 0.6) 50%,
    transparent 100%
  );
  transform: translateX(-100%);
  animation: pulse-move 1.5s infinite linear;
}

@keyframes pulse-move {
  0% {
    transform: translateX(-100%);
  }

  100% {
    transform: translateX(100%);
  }
}

.fill.wick-fill {
  background-color: #3b82f6 !important;
  transition: none !important;
}
</style>
