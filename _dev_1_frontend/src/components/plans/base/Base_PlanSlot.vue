<script>
import { ref, watch, onUnmounted, nextTick, defineComponent, h } from 'vue'

// ============================================================
// 通用Slot展开/收起状态
// ============================================================
export const useSlotExpandState = (options = {}) => {
  const normalized = typeof options === 'boolean' ? { defaultExpanded: options } : options
  const defaultExpanded = normalized.defaultExpanded ?? true
  const bucketKey = normalized.bucketKey || 'trade_slot_expand_state'
  const storageKey = normalized.storageKey || null

  const resolveStorageKey = () => {
    if (typeof storageKey === 'function') return storageKey()
    return storageKey
  }

  const readBucket = () => {
    try {
      const raw = localStorage.getItem(bucketKey)
      if (!raw) return {}
      const parsed = JSON.parse(raw)
      return parsed && typeof parsed === 'object' ? parsed : {}
    } catch {
      return {}
    }
  }

  const writeBucket = (data) => {
    try {
      localStorage.setItem(bucketKey, JSON.stringify(data))
    } catch {
      //
    }
  }

  const readExpanded = (key) => {
    if (!key) return null
    const bucket = readBucket()
    if (!(key in bucket)) return null
    return !!bucket[key]
  }

  const persistExpanded = (key, value) => {
    if (!key) return
    const bucket = readBucket()
    bucket[key] = !!value
    writeBucket(bucket)
  }

  const initialKey = resolveStorageKey()
  const initialExpanded = readExpanded(initialKey)
  const isExpanded = ref(initialExpanded ?? defaultExpanded)

  const toggleExpand = () => {
    isExpanded.value = !isExpanded.value
    persistExpanded(resolveStorageKey(), isExpanded.value)
  }

  watch(
    () => resolveStorageKey(),
    (newKey, oldKey) => {
      if (newKey === oldKey) return
      const nextStored = readExpanded(newKey)
      if (nextStored === null && oldKey) {
        persistExpanded(newKey, isExpanded.value)
        return
      }
      isExpanded.value = nextStored ?? defaultExpanded
    },
  )

  return {
    isExpanded,
    toggleExpand,
  }
}

// ============================================================
// 通用任务展开状态
// ============================================================
export const useSlotTaskExpandState = (options = {}) => {
  const normalized =
    typeof options === 'string' ? { storageKey: options } : options || {}
  const bucketKey = normalized.bucketKey || 'trade_slot_task_expand_state'
  const storageKey = normalized.storageKey || null
  const validTaskIds = normalized.validTaskIds || null
  const expandedTaskIds = ref(new Set())

  const resolveStorageKey = () => {
    if (typeof storageKey === 'function') return storageKey()
    return storageKey
  }

  const resolveValidTaskIdSet = () => {
    if (!validTaskIds) return null
    const rawIds = typeof validTaskIds === 'function' ? validTaskIds() : validTaskIds
    const list = rawIds instanceof Set ? Array.from(rawIds) : Array.isArray(rawIds) ? rawIds : null
    if (!list) return null
    return new Set(
      list
        .map((id) => String(id ?? '').trim())
        .filter((id) => id.length > 0),
    )
  }

  const readBucket = () => {
    try {
      const raw = localStorage.getItem(bucketKey)
      if (!raw) return {}
      const parsed = JSON.parse(raw)
      return parsed && typeof parsed === 'object' ? parsed : {}
    } catch {
      return {}
    }
  }

  const writeBucket = (data) => {
    try {
      localStorage.setItem(bucketKey, JSON.stringify(data))
    } catch {
      //
    }
  }

  const normalizeStoredIds = (raw) => {
    if (!Array.isArray(raw)) return null
    return new Set(
      raw
        .map((id) => String(id ?? '').trim())
        .filter((id) => id.length > 0),
    )
  }

  const readExpanded = (key) => {
    if (!key) return null
    const bucket = readBucket()
    if (!(key in bucket)) return null
    return normalizeStoredIds(bucket[key]) || new Set()
  }

  const persistExpanded = (key, idsSet) => {
    if (!key) return
    const bucket = readBucket()
    bucket[key] = Array.from(idsSet)
    writeBucket(bucket)
  }

  const applyExpandedSet = (candidateSet, key = resolveStorageKey(), persist = true) => {
    const validSet = resolveValidTaskIdSet()
    const nextSet = new Set()
    for (const rawId of candidateSet || []) {
      const id = String(rawId ?? '').trim()
      if (!id) continue
      if (validSet && !validSet.has(id)) continue
      nextSet.add(id)
    }
    expandedTaskIds.value = nextSet
    if (persist) persistExpanded(key, nextSet)
  }

  const initialKey = resolveStorageKey()
  const initialExpanded = readExpanded(initialKey)
  if (initialExpanded) applyExpandedSet(initialExpanded, initialKey, true)
  else applyExpandedSet(new Set(), initialKey, false)

  const toggleTaskExpand = (taskId) => {
    const normalizedTaskId = String(taskId ?? '').trim()
    if (!normalizedTaskId) return
    const nextSet = new Set(expandedTaskIds.value)
    if (nextSet.has(normalizedTaskId)) nextSet.delete(normalizedTaskId)
    else nextSet.add(normalizedTaskId)
    applyExpandedSet(nextSet)
  }

  const setTaskExpanded = (taskId, shouldExpand = true) => {
    const normalizedTaskId = String(taskId ?? '').trim()
    if (!normalizedTaskId) return
    const nextSet = new Set(expandedTaskIds.value)
    if (shouldExpand) nextSet.add(normalizedTaskId)
    else nextSet.delete(normalizedTaskId)
    applyExpandedSet(nextSet)
  }

  watch(
    () => resolveStorageKey(),
    (newKey, oldKey) => {
      if (newKey === oldKey) return
      const nextStored = readExpanded(newKey)
      if (nextStored === null) {
        if (oldKey && newKey) persistExpanded(newKey, expandedTaskIds.value)
        if (!newKey) expandedTaskIds.value = new Set()
        return
      }
      applyExpandedSet(nextStored, newKey, true)
    },
  )

  watch(
    () => {
      const validSet = resolveValidTaskIdSet()
      if (!validSet) return null
      return Array.from(validSet).sort().join('|')
    },
    () => {
      applyExpandedSet(new Set(expandedTaskIds.value))
    },
  )

  return {
    expandedTaskIds,
    toggleTaskExpand,
    setTaskExpanded,
  }
}

export const usePlanSlotTaskExpandState = (props, options = {}) => {
  const normalized = options || {}
  return useSlotTaskExpandState({
    ...normalized,
    storageKey:
      normalized.storageKey ||
      (() => `slot_task_expand:${props.planId || props.planType}:slot:${props.slotData?.index}`),
    validTaskIds:
      normalized.validTaskIds ||
      (() =>
        (props.slotData?.tasks || [])
          .map((task) => String(task?.task_id ?? '').trim())
          .filter((id) => id.length > 0)),
  })
}

// ============================================================
// 通用任务取消事件透传
// ============================================================
export const useSlotCancelEmitter = (emit, options = {}) => {
  const isLocked = options?.isLocked
  const onLocked = options?.onLocked

  const resolveLocked = () => {
    if (typeof isLocked === 'function') return !!isLocked()
    if (isLocked && typeof isLocked === 'object' && 'value' in isLocked) return !!isLocked.value
    return !!isLocked
  }

  const handleTaskCancel = (taskId) => {
    if (resolveLocked()) {
      if (typeof onLocked === 'function') onLocked()
      return
    }
    emit('cancel-task', taskId)
  }

  return {
    handleTaskCancel,
  }
}

// ============================================================
// 通用 Tray 空槽高亮判定（按 taskIndex/_ti）
// ============================================================
export const getTrayTaskIndex = (task, trayTaskIndexField, fallback = Number.NaN) => {
  if (!trayTaskIndexField) return fallback
  const parsed = Number.parseInt(
    task?.params?.[trayTaskIndexField] ?? task?.[trayTaskIndexField],
    10,
  )
  return Number.isFinite(parsed) ? parsed : fallback
}

export const isEditingPlaceholderByTrayIndex = ({
  activeContext,
  planId,
  slotIndex,
  task,
  trayTaskIndexField,
  trayKindField = '',
  expectedTrayKind = '',
}) => {
  if (!activeContext) return false
  if (String(activeContext.planId) !== String(planId)) return false
  if (Number(activeContext.slotIndex) !== Number(slotIndex)) return false

  if (expectedTrayKind && trayKindField) {
    const activeTrayKind = String(activeContext?.slotData?.[trayKindField] || '').trim()
    if (activeTrayKind && activeTrayKind !== expectedTrayKind) return false
  }

  const activeTaskIndex = Number.parseInt(
    activeContext?.slotData?.[trayTaskIndexField] ?? activeContext?.taskIndex,
    10,
  )
  const placeholderTaskIndex = getTrayTaskIndex(task, trayTaskIndexField, Number.NaN)
  if (!Number.isFinite(activeTaskIndex) || !Number.isFinite(placeholderTaskIndex)) return false
  return activeTaskIndex === placeholderTaskIndex
}

// ============================================================
// 通用任务编辑高亮状态
// ============================================================
export const useSlotEditingState = (props) => {
  const normalizeSlotIndex = (index) => String(index)
  const normalizeTaskIndex = (index) => {
    const n = Number(index)
    if (index === undefined || index === null || Number.isNaN(n) || n === -1)
      return '__EMPTY_SLOT__'
    return n
  }

  const getTaskClasses = (task) => {
    if (!task?.task_id) return {}
    const isEditing = props.activeContext?.slotData?.editing_task_id === task.task_id
    return isEditing ? { 'highlight-glow': true } : {}
  }

  const isEditingTask = (taskIndex, specificStrategy = null) => {
    if (!props.activeContext) return false
    const matchIndex =
      props.activeContext.planId === props.planId &&
      normalizeSlotIndex(props.activeContext.slotIndex) ===
        normalizeSlotIndex(props.slotData.index) &&
      normalizeTaskIndex(props.activeContext.taskIndex) === normalizeTaskIndex(taskIndex)

    if (!matchIndex) return false
    if (specificStrategy) {
      return props.activeContext.slotData?.strategy_name === specificStrategy
    }
    return true
  }

  return {
    getTaskClasses,
    isEditingTask,
  }
}

// ============================================================
// 通用解锁提示气泡
// ============================================================
export const useUnlockHint = (duration = 2000) => {
  const showUnlockHint = ref(false)
  let hintTimer = null

  const triggerUnlockHint = () => {
    showUnlockHint.value = true
    if (hintTimer) clearTimeout(hintTimer)
    hintTimer = setTimeout(() => {
      showUnlockHint.value = false
    }, duration)
  }

  onUnmounted(() => {
    if (hintTimer) clearTimeout(hintTimer)
  })

  return {
    showUnlockHint,
    triggerUnlockHint,
  }
}

// ============================================================
// 通用 Slot Header 按钮图标
// ============================================================
const makeStrokeIconAttrs = (width, height) => ({
  xmlns: 'http://www.w3.org/2000/svg',
  width: String(width),
  height: String(height),
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  'stroke-width': '2',
})

export const SlotIconCopy = defineComponent({
  name: 'SlotIconCopy',
  setup() {
    return () =>
      h('svg', makeStrokeIconAttrs(11, 11), [
        h('rect', { x: '9', y: '9', width: '13', height: '13', rx: '2', ry: '2' }),
        h('path', { d: 'M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1' }),
      ])
  },
})

export const SlotIconLock = defineComponent({
  name: 'SlotIconLock',
  props: {
    locked: { type: Boolean, default: false },
  },
  setup(props) {
    return () =>
      h('svg', { ...makeStrokeIconAttrs(11, 11), class: ['slot-lock-icon', props.locked ? 'locked' : ''] }, [
        h('rect', { x: '3', y: '11', width: '18', height: '11', rx: '2', ry: '2' }),
        h('path', {
          d: props.locked ? 'M7 11V7a5 5 0 0 1 10 0v4' : 'M7 11V7a5 5 0 0 1 9.9-1',
        }),
      ])
  },
})

export const SlotIconAdd = defineComponent({
  name: 'SlotIconAdd',
  setup() {
    return () =>
      h('svg', makeStrokeIconAttrs(12, 12), [
        h('line', { x1: '12', y1: '5', x2: '12', y2: '19' }),
        h('line', { x1: '5', y1: '12', x2: '19', y2: '12' }),
      ])
  },
})

export const SlotIconRemove = defineComponent({
  name: 'SlotIconRemove',
  setup() {
    return () =>
      h('svg', makeStrokeIconAttrs(12, 12), [
        h('polyline', { points: '3 6 5 6 21 6' }),
        h('path', {
          d: 'M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2',
        }),
      ])
  },
})

export const SlotIconStatsToggle = defineComponent({
  name: 'SlotIconStatsToggle',
  setup() {
    return () =>
      h(
        'svg',
        {
          xmlns: 'http://www.w3.org/2000/svg',
          width: '14',
          height: '14',
          viewBox: '0 0 24 24',
          fill: 'none',
          stroke: 'currentColor',
          'stroke-width': '2',
          'stroke-linecap': 'round',
          'stroke-linejoin': 'round',
        },
        [h('path', { d: 'M7 15l5 5 5-5' }), h('path', { d: 'M7 9l5-5 5 5' })],
      )
  },
})

export const SlotIconAliasEdit = defineComponent({
  name: 'SlotIconAliasEdit',
  setup() {
    return () =>
      h(
        'svg',
        {
          xmlns: 'http://www.w3.org/2000/svg',
          viewBox: '0 0 29 29',
          fill: 'none',
          stroke: 'currentColor',
          'stroke-width': '1.8',
          'stroke-linecap': 'round',
          'stroke-linejoin': 'round',
          width: '13',
          height: '13',
        },
        [
          h('path', {
            d: 'M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z',
          }),
          h('line', { x1: '7', y1: '7', x2: '7.01', y2: '7' }),
        ],
      )
  },
})
</script>

<script setup>
import { computed, useSlots } from 'vue'

// ============================================================
// Props
// ============================================================
const props = defineProps({
  isLocked: { type: Boolean, default: false },
  preserveActionsOnLock: { type: Boolean, default: false },
  isExpanded: { type: Boolean, default: true },
  isPlanTerminal: { type: Boolean, default: false },
  statsPanelVisible: { type: Boolean, default: false },
  headerClass: { type: [String, Array, Object], default: '' },
  aliasEnabled: { type: Boolean, default: false },
  aliasTitle: { type: String, default: '' },
  aliasSlotIndex: { type: [Number, String], default: null },
})
const emit = defineEmits(['toggle-expand', 'update-slot-title'])
const slots = useSlots()

const showAliasInput = ref(false)
const aliasInputValue = ref('')
const aliasInputRef = ref(null)

const handleEditAlias = () => {
  aliasInputValue.value = props.aliasTitle || ''
  showAliasInput.value = true
  nextTick(() => {
    if (aliasInputRef.value) aliasInputRef.value.focus()
  })
}

const saveAlias = () => {
  emit('update-slot-title', {
    slotIndex: props.aliasSlotIndex,
    title: aliasInputValue.value.trim(),
  })
  showAliasInput.value = false
}

const closeAliasInput = () => {
  showAliasInput.value = false
}

watch(
  () => props.aliasEnabled,
  (enabled) => {
    if (!enabled) {
      showAliasInput.value = false
    }
  },
)

const hasAliasEditor = computed(() => props.aliasEnabled || Boolean(slots['alias-editor']))
const hasHeaderActions = computed(() =>
  Boolean(
    slots['action-stats-toggle'] ||
      slots['action-auto-close-toggle'] ||
      slots['action-copy'] ||
      slots['action-lock'] ||
      slots['action-add'] ||
      slots['action-remove-slot'],
  ),
)
</script>

<template>
  <!-- ==========================================================
       Common Slot Shell
  =========================================================== -->
  <div
    class="slot-container"
    :class="{
      locked: isLocked,
      'locked-preserve-actions': isLocked && preserveActionsOnLock,
    }"
  >
    <div class="slot-header" :class="headerClass" @click="emit('toggle-expand')">
      <div class="slot-left">
        <slot name="header-left" />
        <div v-if="aliasEnabled" class="slot-alias-editor-wrap">
          <button
            class="slot-action-btn slot-alias-edit-btn"
            @click.stop="handleEditAlias"
            :title="$t('plan.base_plan_slot.tooltip.edit_alias')"
          >
            <SlotIconAliasEdit />
          </button>
          <div
            v-if="showAliasInput"
            class="slot-alias-popup"
            @click.stop
            @keydown.esc.stop="closeAliasInput"
          >
            <input
              ref="aliasInputRef"
              type="text"
              v-model="aliasInputValue"
              :placeholder="$t('plan.base_plan_slot.placeholder.enter_alias')"
              maxlength="32"
              class="slot-alias-input"
              @keydown.enter.stop="saveAlias"
            />
            <button class="slot-alias-confirm-btn" @click="saveAlias">OK</button>
          </div>
        </div>
        <div v-else-if="hasAliasEditor" class="slot-alias-editor-wrap">
          <slot name="alias-editor" />
        </div>
      </div>
      <div class="slot-right">
        <slot name="header-right" />
        <div v-if="hasHeaderActions" class="slot-action-group">
          <slot name="action-stats-toggle" />
          <slot name="action-auto-close-toggle" />
          <slot name="action-copy" />
          <slot name="action-lock" />
          <slot name="action-add" />
          <slot name="action-remove-slot" />
        </div>
      </div>
    </div>

    <div v-if="$slots['stats-panel'] && statsPanelVisible" class="slot-stats-panel">
      <slot name="stats-panel" />
    </div>

    <div class="slot-body" v-show="isExpanded" :class="{ 'plan-terminated': isPlanTerminal }">
      <slot />
    </div>
  </div>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';

.slot-container :deep(.handoff-layout) {
  display: flex;
  flex-direction: column;
}
.slot-container :deep(.handoff-row) {
  display: flex;
  position: relative;
  width: 100%;
}
.slot-container :deep(.handoff-content) {
  flex: 1;
  min-width: 0;
}
.slot-container :deep(.handoff-content.has-ribbon) {
  padding-left: 14px;
}
.slot-container :deep(.ribbon-strip) {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  writing-mode: vertical-rl;
  text-orientation: mixed;
  font-size: 8px;
  font-weight: bold;
  color: white;
  border-top-left-radius: 4px;
  border-bottom-left-radius: 4px;
  z-index: 5;
}
.slot-container :deep(.ribbon-tp) {
  background-color: var(--accent-green);
  opacity: 0.8;
}
.slot-container :deep(.ribbon-sl) {
  background-color: var(--accent-red);
  opacity: 0.8;
}
.slot-container :deep(.ribbon-custom-a) {
  background-color: #29b6f6;
  opacity: 0.9;
  color: #000;
}
.slot-container :deep(.ribbon-custom-b) {
  background-color: #ab47bc;
  opacity: 0.9;
  color: #fff;
}
.slot-container :deep(.ribbon-gray) {
  background-color: var(--text-tertiary);
  opacity: 1;
  color: #fff;
}
.slot-container :deep(.manual-task-row) {
  position: relative;
  width: 100%;
}
.slot-container :deep(.manual-task-content) {
  width: 100%;
}
/* 复用 Handoff 的缩进逻辑 */
.slot-container :deep(.manual-task-content.has-ribbon) {
  padding-left: 14px;
}
.slot-container :deep(.handoff-arrow-gap) {
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-tertiary);
  font-size: 14px;
  opacity: 0.5;
  position: relative;
  background-color: transparent;
}
.slot-container :deep(.arrow-char) {
  font-family: monospace;
  font-weight: bold;
}
.slot-container :deep(.handoff-connector-gap) {
  height: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-tertiary);
  font-size: 10px;
  font-style: italic;
  opacity: 0.6;
}
.slot-container :deep(.alias-edit-btn),
.slot-container :deep(.slot-alias-edit-btn) {
  margin-left: 4px;
  opacity: 0.5;
  transform: translateY(2px);
}
.slot-container :deep(.alias-edit-btn:hover),
.slot-container :deep(.slot-alias-edit-btn:hover) {
  opacity: 1;
  color: var(--accent-gold);
}
.slot-container :deep(.slot-title-tag) {
  font-size: 11px;
  color: var(--text-primary);
  background: var(--bg-segment);
  border: 1px solid var(--plan-border-color, var(--border-color));
  padding: 1px 6px;
  border-radius: 4px;
  margin-right: 4px;
  font-weight: 500;
}
.slot-container :deep(.slot-header-chip-btn) {
  appearance: none;
  -webkit-appearance: none;
  border: 1px solid var(--plan-border-color, var(--border-color));
  background: transparent;
  color: var(--text-tertiary);
  font-size: 10px;
  font-weight: 500;
  line-height: 1;
  padding: 0 6px;
  height: 18px;
  max-height: 18px;
  border-radius: 4px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
  transition:
    color 0.18s ease,
    border-color 0.18s ease;
}
.slot-container :deep(.slot-header-chip-btn:hover) {
  color: var(--accent-gold);
  border-color: var(--accent-gold);
}
.slot-container :deep(.slot-header-chip-btn.is-active) {
  color: var(--accent-gold);
  border-color: var(--accent-gold);
}
.slot-container :deep(.slot-header-chip-btn.is-hover-sync) {
  color: var(--accent-gold);
  border-color: var(--accent-gold);
}
.slot-container :deep(.slot-header-chip-btn:disabled) {
  opacity: 0.45;
  cursor: not-allowed;
}
/* 复用 PlanCard 的输入框样式 */
.slot-container :deep(.alias-popup),
.slot-container :deep(.slot-alias-popup) {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  background-color: #2b3139;
  border: 1px solid var(--border-color);
  padding: 4px;
  border-radius: 4px;
  display: flex;
  align-items: center;
  gap: 4px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
  z-index: 100;
  min-width: 190px;
}
.slot-container :deep(.alias-popup::after),
.slot-container :deep(.slot-alias-popup::after) {
  content: '';
  position: absolute;
  bottom: 100%;
  left: 16px;
  border-width: 5px;
  border-style: solid;
  border-color: transparent transparent #2b3139 transparent;
}
.slot-container :deep(.alias-input),
.slot-container :deep(.slot-alias-input) {
  background-color: #1e2329;
  border: 1px solid #474d57;
  color: var(--text-primary);
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 2px;
  outline: none;
  width: 150px;
}
.slot-container :deep(.alias-input:focus),
.slot-container :deep(.slot-alias-input:focus) {
  border-color: var(--accent-gold);
}
.slot-container :deep(.alias-confirm-btn),
.slot-container :deep(.slot-alias-confirm-btn) {
  background-color: transparent;
  border: 1px solid var(--border-color);
  color: var(--text-secondary);
  font-size: 10px;
  padding: 2px 4px;
  cursor: pointer;
  border-radius: 2px;
  transition: all 0.2s;
  line-height: 1.2;
  min-width: 24px;
  text-align: center;
}
.slot-container :deep(.alias-confirm-btn:hover),
.slot-container :deep(.slot-alias-confirm-btn:hover) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
  background-color: transparent;
}
.slot-container :deep(.slot-left) {
  position: relative; /* 确保 popup 相对定位 */
}
.slot-container :deep(.slot-alias-editor-wrap) {
  position: relative;
  display: inline-flex;
  align-items: center;
}
.slot-container :deep(.slot-action-group) {
  position: relative;
  z-index: 21;
  overflow: visible;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.slot-container :deep(.chain-info-tag) {
  font-size: 9px;
  background: var(--bg-segment);
  border: 1px solid var(--plan-border-color, var(--border-color));
  padding: 1px 4px;
  border-radius: 3px;
  margin-left: 6px;
  color: var(--text-tertiary);
}
.slot-container {
  position: relative;
  overflow: visible;
  border: 1px solid var(--plan-border-color, var(--border-color));
  border-radius: 4px;
  background-color: var(--bg-card);
  margin-bottom: 0;
  transition: all 0.3s ease;
}
.slot-container.locked {
  background-color: var(--bg-body);
  border-style: dashed;
  opacity: 0.68;
  filter: grayscale(0.45);
}
.slot-container.locked.locked-preserve-actions {
  opacity: 1;
  filter: none;
}
.slot-container.locked.locked-preserve-actions .slot-left,
.slot-container.locked.locked-preserve-actions .slot-body {
  opacity: 0.68;
  filter: grayscale(0.45);
}
.slot-container :deep(.slot-header) {
  position: relative;
  z-index: 20;
  overflow: visible;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 4px 8px;
  background-color: var(--bg-segment);
  cursor: pointer;
  border-radius: 4px;
  min-height: 28px;
  user-select: none;
}
.slot-container :deep(.slot-left),
.slot-container :deep(.slot-right) {
  position: relative;
  overflow: visible;
  display: flex;
  align-items: center;
  gap: 8px;
}
.slot-container :deep(.slot-index) {
  font-weight: bold;
  color: var(--text-secondary);
  font-size: 11px;
}
.slot-container :deep(.slot-price),
.slot-container :deep(.slot-quota) {
  font-size: 10px;
  color: var(--text-secondary);
}
.slot-container :deep(.icon-btn),
.slot-container :deep(.slot-action-btn) {
  background: none;
  border: none;
  color: var(--text-tertiary);
  cursor: pointer;
  padding: 2px;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
}
.slot-container :deep(.icon-btn:hover),
.slot-container :deep(.slot-action-btn:hover) {
  color: var(--accent-gold);
}
.slot-container :deep(.slot-action-btn--lock) {
  position: relative;
}
.slot-container :deep(.slot-lock-icon.locked) {
  color: var(--accent-gold);
}
.slot-container :deep(.slot-action-btn--add) {
  position: relative;
}
.slot-container :deep(.slot-action-btn--add::after) {
  content: '';
  position: absolute;
  top: -4px;
  bottom: -4px;
  left: -4px;
  right: -4px;
}
.slot-container :deep(.unlock-hint-bubble),
.slot-container :deep(.slot-unlock-hint-bubble) {
  position: absolute;
  bottom: 120%;
  right: 0;
  background-color: var(--accent-red);
  color: white;
  font-size: 10px;
  padding: 4px;
  border-radius: 3px;
  white-space: nowrap;
  pointer-events: none;
  z-index: 300;
  animation: pop-in 0.2s cubic-bezier(0.175, 0.885, 0.32, 1.275);
}
@keyframes pop-in {
  from {
    opacity: 0;
    transform: scale(0.8) translateY(5px);
  }
  to {
    opacity: 1;
    transform: scale(1) translateY(0);
  }
}
.slot-container :deep(.slot-body) {
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.slot-container :deep(.manual-tasks-area) {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 2px;
}
.slot-container :deep(.empty-slot-hint) {
  display: flex;
  justify-content: center;
  align-items: center;
  position: relative;
  font-size: 12px;
  color: var(--text-tertiary);
  padding: 10px 0;
  border: 1px dashed var(--plan-border-color, var(--border-color));
  border-radius: 4px;
  cursor: pointer;
  transition:
    color 0.2s,
    background-color 0.2s;
  background-color: var(--bg-body);
}
.slot-container :deep(.empty-slot-hint[data-tray-debug]:not([data-tray-debug=''])::after) {
  content: attr(data-tray-debug);
  position: absolute;
  right: 28px;
  top: 50%;
  transform: translateY(-50%);
  font-size: 10px;
  line-height: 1;
  color: var(--text-tertiary);
  opacity: 0.18;
  pointer-events: none;
  user-select: none;
  letter-spacing: 0.2px;
}
.slot-container :deep(.empty-slot-hint[data-tray-debug]:not([data-tray-debug='']):hover::after) {
  opacity: 0.28;
}
.slot-container :deep(.empty-slot-hint:hover) {
  border-color: var(--accent-gold);
  color: var(--text-secondary);
}
.slot-container :deep(.sub-empty) {
  height: auto;
  min-height: 40px;
  font-size: 11px;
}
.slot-container :deep(.remove-placeholder-btn) {
  position: absolute;
  right: 8px;
  top: 50%;
  transform: translateY(-50%);
  background: none;
  border: none;
  color: var(--text-tertiary);
  opacity: 0;
  cursor: pointer;
  z-index: 10;
}
.slot-container :deep(.remove-placeholder-btn:hover) {
  color: var(--accent-gold);
}
.slot-container :deep(.empty-slot-hint:hover .remove-placeholder-btn) {
  opacity: 1;
}
.slot-container :deep(.editing-glow) {
  border-color: color-mix(in srgb, var(--accent-gold) 88%, #ffffff 12%) !important;
  border-width: 2px;
  border-style: dashed;
  color: var(--accent-gold);
  background-color: color-mix(in srgb, var(--accent-gold) 9%, var(--bg-body));
  box-shadow:
    0 0 16px color-mix(in srgb, var(--accent-gold) 72%, transparent),
    0 0 34px color-mix(in srgb, var(--accent-gold) 42%, transparent),
    inset 0 0 16px color-mix(in srgb, var(--accent-gold) 22%, transparent);
  animation: slot-editing-gold-glow 1.35s infinite ease-in-out;
  z-index: 5;
}
@keyframes slot-editing-gold-glow {
  0%,
  100% {
    box-shadow:
      0 0 14px color-mix(in srgb, var(--accent-gold) 66%, transparent),
      0 0 28px color-mix(in srgb, var(--accent-gold) 36%, transparent),
      inset 0 0 14px color-mix(in srgb, var(--accent-gold) 18%, transparent);
  }
  50% {
    box-shadow:
      0 0 22px color-mix(in srgb, var(--accent-gold) 84%, transparent),
      0 0 46px color-mix(in srgb, var(--accent-gold) 54%, transparent),
      inset 0 0 20px color-mix(in srgb, var(--accent-gold) 28%, transparent);
  }
}
.slot-container :deep(.disabled-btn) {
  opacity: 0.3;
  cursor: not-allowed;
}
.slot-container :deep(.plan-terminated) {
  opacity: 0.7;
}
.slot-container :deep(.plan-terminated button),
.slot-container :deep(.plan-terminated .empty-slot-hint),
.slot-container :deep(.plan-terminated .sub-empty) {
  pointer-events: none !important;
  opacity: 0.6;
  cursor: not-allowed;
  filter: grayscale(1);
}
.slot-container :deep(.cf-subslot-container) {
  border: 1px dashed var(--plan-border-color, var(--border-color));
  border-radius: 6px;
  padding: 6px;
  background-color: rgba(255, 255, 255, 0.02);
}
.slot-container :deep(.subslot-rows) {
  display: flex;
  flex-direction: column;
  gap: 6px;
  width: 100%;
}
.slot-container :deep(.subslot-row) {
  display: flex;
  align-items: stretch;
  gap: 6px;
}
.slot-container :deep(.side-badge) {
  width: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  writing-mode: vertical-rl;
  text-orientation: mixed;
  transform: rotate(180deg);
  font-size: 9px;
  font-weight: bold;
  border-radius: 2px;
  color: #fff;
  flex-shrink: 0;
  user-select: none;
}
.slot-container :deep(.side-badge.entry) {
  background-color: var(--text-tertiary);
  opacity: 0.5;
}
.slot-container :deep(.side-badge.tp) {
  background-color: var(--accent-green);
  opacity: 0.8;
}
.slot-container :deep(.side-badge.be) {
  background-color: #3b82f6;
  opacity: 0.8;
}
.slot-container :deep(.side-badge.wick) {
  background-color: #9c27b0;
  opacity: 0.8;
}
.slot-container :deep(.content-area) {
  flex: 1;
  min-width: 0;
}
.slot-container :deep(.disabled-placeholder) {
  opacity: 0.5;
  cursor: not-allowed;
  background-color: var(--bg-segment);
}
.slot-container :deep(.stats-toggle-btn.active) {
  color: var(--accent-gold);
  transform: rotate(180deg);
}
.slot-container :deep(.auto-close-orders-toggle-btn.active) {
  color: var(--accent-red);
}
.slot-container :deep(.auto-close-orders-toggle-btn:disabled),
.slot-container :deep(.auto-close-orders-toggle-btn:disabled *) {
  cursor: not-allowed;
}
.slot-container :deep(.slot-auto-close-icon) {
  width: 14px;
  height: 14px;
  transform: translateY(1.2px);
}
.slot-container :deep(.slot-auto-close-body) {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.1;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.slot-container :deep(.slot-auto-close-eye) {
  fill: currentColor;
}
.slot-container :deep(.slot-auto-close-slash) {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.5;
  stroke-linecap: round;
}
.slot-container :deep(.slot-stats-panel) {
  background-color: var(--bg-body);
  padding: 8px 12px;
  border-bottom: 1px dashed var(--plan-border-color, var(--border-color));
  font-size: 11px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  animation: slideDown 0.2s ease-out;
}
@keyframes slideDown {
  from {
    opacity: 0;
    transform: translateY(-5px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
.slot-container :deep(.stat-grid-row) {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
  align-items: center;
}
.slot-container :deep(.stat-item) {
  display: flex;
  align-items: center;
  gap: 8px;
  overflow: hidden;
}
.slot-container :deep(.stat-label) {
  color: var(--text-tertiary);
  white-space: nowrap;
  display: flex;
  align-items: center;
  gap: 4px;
}
.slot-container :deep(.stat-value) {
  color: var(--text-secondary);
  font-weight: 500;
  font-family: var(--font-code-example);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.slot-container :deep(.eye-icon) {
  cursor: pointer;
  font-size: 10px;
  opacity: 0.6;
  transition: opacity 0.2s;
}
.slot-container :deep(.eye-icon:hover) {
  opacity: 1;
  color: var(--accent-gold);
}
.slot-container :deep(.text-green) {
  color: var(--accent-green);
}
.slot-container :deep(.text-red) {
  color: var(--accent-red);
}
/* 警报组特殊样式 */
.slot-container :deep(.alert-group-header) {
  background: linear-gradient(
    90deg,
    rgba(142, 68, 173, 0.15) 0%,
    rgba(43, 49, 57, 1) 100%
  ) !important;
  border-left: 3px solid #8e44ad;
  border-top-left-radius: 4px;
  border-bottom-left-radius: 4px;
}
.slot-container :deep(.alert-group-header .slot-index) {
  color: #a569bd !important; /* 紫色文字 */
  font-weight: 800;
  letter-spacing: 0.5px;
}
</style>
