<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import { normalizeStoredControlProcessTargets } from '@/components/strategies/controlProcess/controlProcessTargets'
import ControlProcessSlotTargetList from '@/components/strategies/controlProcess/ControlProcessSlotTargetList.vue'

const props = defineProps({
  task: { type: Object, required: true },
})

const params = computed(() => props.task?.params || {})

const controlTypeLabel = computed(() => {
  const controlType = String(
    params.value?.controlType || params.value?.control_type || '',
  )
    .trim()
    .toUpperCase()

  if (controlType === 'GENERAL_STOP') {
    return tGlobal('strategy.strategy_controlprocess.text.type_general_stop')
  }
  if (controlType === 'GENERAL_START_PLAN') {
    return tGlobal('strategy.strategy_controlprocess.text.type_general_start_plan')
  }
  if (controlType === 'GENERAL_DISPATCH_PLAN_SLOTS') {
    return tGlobal('strategy.strategy_controlprocess.text.type_general_dispatch_plan_slots')
  }
  if (controlType === 'GENERAL_SKIP_BUILTIN_ACTIVATION') {
    return tGlobal('strategy.strategy_controlprocess.text.type_general_skip_builtin_activation')
  }
  if (controlType === 'HANDOFF_SKIP_EXTERNAL_ACTIVATION') {
    return tGlobal('strategy.strategy_controlprocess.text.type_handoff_skip_external_activation')
  }
  if (controlType === 'TWAP_FORCE_FILL_REMAINING') {
    return tGlobal('strategy.strategy_controlprocess.text.type_twap_force_fill_remaining')
  }
  if (controlType === 'CFSWING_FULL_CHASE') {
    return tGlobal('strategy.strategy_controlprocess.text.type_cfswing_chase')
  }
  if (controlType === 'CFSWING_FULL_MARKET') {
    return tGlobal('strategy.strategy_controlprocess.text.type_cfswing_market')
  }
  if (controlType === 'CPM_UNCONDITIONAL_TRIGGER') {
    return tGlobal('strategy.strategy_controlprocess.text.type_cpm_unconditional')
  }
  if (controlType === 'GC_FINALIZE') {
    return tGlobal('strategy.strategy_controlprocess.text.type_gc_finalize')
  }
  return '--'
})

const controlTargets = computed(() =>
  normalizeStoredControlProcessTargets(
    params.value?.controlTargets || params.value?.control_targets || [],
  ),
)

const processListRef = ref(null)
const measureRef = ref(null)
const processTargetLines = ref([])
let processListResizeObserver = null

const resolveScopeLabel = (scope) => {
  const normalizedScope = String(scope || '')
    .trim()
    .toUpperCase()
  if (normalizedScope === 'PLAN') return tGlobal('strategy.strategy_controlprocess.text.plan')
  if (normalizedScope === 'SUB_TASK') return tGlobal('strategy.strategy_controlprocess.text.sub_task')
  return tGlobal('strategy.strategy_controlprocess.text.task')
}

const formatTargetText = (target) => {
  const id = String(target?.displayId || target?.id || '').trim()
  const alias = String(target?.alias || '').trim()
  const scopeLabel = resolveScopeLabel(target?.scope)

  if (!id) return scopeLabel
  if (!alias) return `ID: ${id} (${scopeLabel})`
  return `ID: ${id} (${alias}) (${scopeLabel})`
}

const processTargetTexts = computed(() => controlTargets.value.map((target) => formatTargetText(target)))

const measureTextWidth = (text) => {
  if (!measureRef.value) return 0
  measureRef.value.textContent = text
  return Math.ceil(measureRef.value.getBoundingClientRect().width)
}

const relayoutProcessTargetLines = () => {
  const targetTexts = processTargetTexts.value
  if (!targetTexts.length) {
    processTargetLines.value = []
    return
  }

  const contentEl = processListRef.value
  if (!contentEl || !measureRef.value) {
    processTargetLines.value = [targetTexts]
    return
  }

  const availableWidth = Math.floor(contentEl.clientWidth)
  if (availableWidth <= 0) {
    processTargetLines.value = [targetTexts]
    return
  }

  const separator = ' | '
  const separatorWidth = measureTextWidth(separator)
  const nextLines = []
  let currentLine = []
  let currentWidth = 0

  for (const text of targetTexts) {
    const textWidth = measureTextWidth(text)
    if (!currentLine.length) {
      currentLine = [text]
      currentWidth = textWidth
      continue
    }

    if (currentWidth + separatorWidth + textWidth <= availableWidth) {
      currentLine.push(text)
      currentWidth += separatorWidth + textWidth
      continue
    }

    nextLines.push(currentLine)
    currentLine = [text]
    currentWidth = textWidth
  }

  if (currentLine.length) {
    nextLines.push(currentLine)
  }

  processTargetLines.value = nextLines
}

const scheduleRelayoutProcessTargetLines = () => {
  void nextTick(() => {
    relayoutProcessTargetLines()
  })
}

watch(processTargetTexts, scheduleRelayoutProcessTargetLines, { immediate: true })

watch(processListRef, (nextEl, prevEl) => {
  if (!processListResizeObserver) return
  if (prevEl) processListResizeObserver.unobserve(prevEl)
  if (nextEl) processListResizeObserver.observe(nextEl)
  scheduleRelayoutProcessTargetLines()
})

onMounted(() => {
  if (typeof ResizeObserver !== 'undefined') {
    processListResizeObserver = new ResizeObserver(() => {
      scheduleRelayoutProcessTargetLines()
    })
    if (processListRef.value) {
      processListResizeObserver.observe(processListRef.value)
    }
  }

  if (typeof window !== 'undefined') {
    window.addEventListener('resize', scheduleRelayoutProcessTargetLines)
  }

  scheduleRelayoutProcessTargetLines()
})

onUnmounted(() => {
  if (processListResizeObserver) {
    processListResizeObserver.disconnect()
    processListResizeObserver = null
  }

  if (typeof window !== 'undefined') {
    window.removeEventListener('resize', scheduleRelayoutProcessTargetLines)
  }
})
</script>

<template>
  <div class="info-row">
    <div class="info-item controlprocess-detail__item">
      <strong>{{ $t('strategy.strategy_controlprocess.text.control_type') }}:</strong>
      <span>{{ controlTypeLabel }}</span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item controlprocess-detail__item controlprocess-detail__item--list">
      <strong>{{ $t('strategy.strategy_controlprocess.text.controlled_process_list') }}:</strong>
      <div ref="processListRef" class="controlprocess-detail__list">
        <ControlProcessSlotTargetList
          v-if="params.controlType === 'GENERAL_DISPATCH_PLAN_SLOTS' && controlTargets.length"
          :targets="controlTargets"
        />
        <template v-else-if="processTargetLines.length">
          <div
            v-for="(line, index) in processTargetLines"
            :key="`controlprocess-line-${index}`"
            class="controlprocess-detail__line"
          >
            {{ line.join(' | ') }}
          </div>
        </template>
        <span v-else>{{ $t('strategy.strategy_controlprocess.text.no_control_targets_selected') }}</span>
      </div>
      <span ref="measureRef" class="controlprocess-detail__measure" aria-hidden="true"></span>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped>
.controlprocess-detail__item {
  flex-basis: 100%;
  max-width: 100%;
  align-items: flex-start;
}

.controlprocess-detail__item--list {
  align-items: flex-start;
}

.controlprocess-detail__item span {
  white-space: normal;
  word-break: break-all;
}

.controlprocess-detail__list {
  min-width: 0;
  flex: 1;
  white-space: normal;
  word-break: normal;
}

.controlprocess-detail__line + .controlprocess-detail__line {
  margin-top: 2px;
}

.controlprocess-detail__line {
  white-space: nowrap;
}

.controlprocess-detail__measure {
  position: absolute;
  visibility: hidden;
  pointer-events: none;
  white-space: nowrap;
  left: -9999px;
  top: -9999px;
  font-size: 13px;
  font-weight: 500;
  font-family: var(--font-binance);
}
</style>
