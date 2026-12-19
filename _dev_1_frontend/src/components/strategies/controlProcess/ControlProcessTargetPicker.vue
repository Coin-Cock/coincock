<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { tGlobal } from '@/i18n'
import { resolveControlProcessPlanTypeLabel } from './controlProcessPlanLabels'
import {
  clearControlProcessTargetHighlight,
  dispatchControlProcessTargetHighlight,
} from '@/components/strategies/controlProcess/controlProcessTargets'

const props = defineProps({
  options: { type: Array, default: () => [] },
  selectedIds: { type: Array, default: () => [] },
  placeholder: { type: String, default: '' },
  emptyText: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
  multiple: { type: Boolean, default: true },
  labelOnly: { type: Boolean, default: false },
  showScope: { type: Boolean, default: true },
  highlight: { type: Boolean, default: true },
  selectionSeparator: { type: String, default: ', ' },
  planSlotDispatch: Boolean,
})

const emit = defineEmits(['toggle-item', 'before-open'])

const rootRef = ref(null)
const isOpen = ref(false)
const collapsedGroups = ref(new Set())
const visibleOptions = computed(() => props.options.filter((item) =>
  !item.parentGroupId || !collapsedGroups.value.has(item.parentGroupId),
))

const selectedIdSet = computed(
  () =>
    new Set(
      (Array.isArray(props.selectedIds) ? props.selectedIds : [])
        .map((item) => String(item || '').trim())
        .filter(Boolean),
    ),
)

const triggerText = computed(() => {
  const selectedCount = selectedIdSet.value.size
  if (selectedCount > 0) {
    if (!props.multiple || props.labelOnly) {
      return props.options.filter(item => selectedIdSet.value.has(item.id))
        .map(item => item.label || item.alias || item.displayId || item.id).join(props.selectionSeparator)
    }
    return tGlobal('strategy.strategy_controlprocess.text.selected_count_param0', {
      p0: selectedCount,
    })
  }
  return props.placeholder || ''
})

const selectedTextItems = computed(() => !props.multiple || props.labelOnly
  ? props.options.filter(item => selectedIdSet.value.has(item.id)) : [])

const formatTargetText = (item) => {
  if (item.label) return item.label
  if (props.labelOnly) return item.alias || item.displayId || item.id
  const id = String(item?.displayId || item?.id || '').trim()
  const alias = String(item?.alias || '').trim()
  if (!id) return ''
  if (!alias) {
    return tGlobal('strategy.strategy_controlprocess.text.target_id_param0', { p0: id })
  }
  return tGlobal('strategy.strategy_controlprocess.text.target_id_alias_param0_param1', {
    p0: id,
    p1: alias,
  })
}

const getScopeLabel = (scope) => {
  const normalizedScope = String(scope || '')
    .trim()
    .toUpperCase()
  if (normalizedScope === 'PLAN') return tGlobal('strategy.strategy_controlprocess.text.plan')
  if (normalizedScope === 'SUB_TASK') return tGlobal('strategy.strategy_controlprocess.text.sub_task')
  if (normalizedScope === 'SLOT') return tGlobal('strategy.strategy_controlprocess.text.slot')
  return tGlobal('strategy.strategy_controlprocess.text.task')
}

const closeDropdown = () => {
  isOpen.value = false
  clearControlProcessTargetHighlight()
}

const handleToggle = () => {
  if (props.disabled) return
  const nextOpen = !isOpen.value
  if (nextOpen) emit('before-open')
  isOpen.value = nextOpen
  if (!nextOpen) clearControlProcessTargetHighlight()
}

const handleItemToggle = (item) => {
  if (item.isGroup) {
    const next = new Set(collapsedGroups.value)
    if (next.has(item.id)) next.delete(item.id)
    else next.add(item.id)
    collapsedGroups.value = next
    return
  }
  emit('toggle-item', item)
  if (!props.multiple) closeDropdown()
}

const handleItemEnter = (item) => {
  if (!props.highlight) return
  dispatchControlProcessTargetHighlight(item)
}

const handleItemLeave = () => {
  clearControlProcessTargetHighlight()
}

const handleGlobalPointerDown = (event) => {
  if (!isOpen.value) return
  if (rootRef.value?.contains?.(event.target)) return
  closeDropdown()
}

onMounted(() => {
  if (typeof window !== 'undefined') {
    window.addEventListener('pointerdown', handleGlobalPointerDown)
  }
})

onUnmounted(() => {
  clearControlProcessTargetHighlight()
  if (typeof window !== 'undefined') {
    window.removeEventListener('pointerdown', handleGlobalPointerDown)
  }
})
</script>

<template>
  <div
    ref="rootRef"
    class="native-like-picker controlprocess-picker custom-select-wrapper"
    :class="{ disabled: disabled, 'is-open': isOpen, 'is-plan-slot-dispatch': planSlotDispatch }"
  >
    <button
      type="button"
      class="native-like-picker__trigger custom-select"
      :disabled="disabled"
      @click="handleToggle"
    >
      <span class="native-like-picker__trigger-text">
        <template v-if="selectedTextItems.length">
          <template v-for="(item, index) in selectedTextItems" :key="item.id">
            <span v-if="index">{{ selectionSeparator }}</span><span :style="item.textColor ? { color: item.textColor } : undefined">{{ item.label || item.alias || item.displayId || item.id }}</span>
          </template>
        </template>
        <template v-else>{{ triggerText }}</template>
      </span>
    </button>

    <div v-if="isOpen" class="native-like-picker__menu">
      <div v-if="!options.length" class="native-like-picker__empty">
        {{ emptyText || placeholder }}
      </div>
      <button
        v-for="item in visibleOptions"
        :key="item.id"
        type="button"
        class="native-like-picker__item"
        v-option-title
        :class="{ 'is-selected': !item.isGroup && selectedIdSet.has(item.id), 'is-slot': item.parentGroupId, 'is-group': item.isGroup }"
        :aria-expanded="item.isGroup ? !collapsedGroups.has(item.id) : undefined"
        :aria-pressed="item.isGroup ? undefined : selectedIdSet.has(item.id)"
        @mouseenter="handleItemEnter(item)"
        @mouseleave="handleItemLeave"
        @click="handleItemToggle(item)"
      >
        <span class="native-like-picker__item-main">
          <template v-if="planSlotDispatch">
            <svg v-if="item.isGroup" class="group-chevron" :class="{ collapsed: collapsedGroups.has(item.id) }"
              viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.2"
              stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <polyline points="2 4 6 8 10 4" />
            </svg>
            <span class="native-like-picker__item-title" :title="item.alias || item.displayId">
              {{ item.alias || item.displayId }}
            </span>
            <span v-if="!item.isGroup && item.alias" class="native-like-picker__slot-index">{{ item.displayId }}</span>
          </template>
          <span v-else class="native-like-picker__item-title">{{ formatTargetText(item) }}</span>
        </span>
        <span v-if="showScope" class="native-like-picker__item-scope">
          <span v-if="planSlotDispatch && item.isGroup && item.alias" class="native-like-picker__plan-id">{{ item.displayId }}</span>
          <span>{{ planSlotDispatch && item.isGroup ? resolveControlProcessPlanTypeLabel(item.strategyName) : getScopeLabel(item.scope) }}</span>
        </span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.controlprocess-picker {
  position: relative;
  --control-target-scope-color: rgba(255, 255, 255, 0.78);
}

.native-like-picker__trigger {
  text-align: left;
}

.native-like-picker__trigger-text {
  display: block;
  width: 100%;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.controlprocess-picker.is-open .native-like-picker__trigger {
  border-color: var(--accent-gold);
}

.native-like-picker__menu {
  position: absolute;
  top: calc(100% + 2px);
  left: 0;
  right: 0;
  max-height: 280px;
  overflow-y: auto;
  z-index: 30;
  padding: 0;
  border-radius: 0;
  border: 1px solid rgb(255, 255, 255);
  background: var(--bg-input);
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.28);
}

.native-like-picker__empty {
  padding: 9px 12px;
  color: var(--text-tertiary);
  font-size: 14px;
}

.native-like-picker__item {
  width: 100%;
  border: none;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 56px;
  align-items: center;
  gap: 6px;
  padding: 7px 10px 7px 8px;
  background: transparent;
  color: var(--text-primary);
  cursor: pointer;
  text-align: left;
}

.native-like-picker__item + .native-like-picker__item {
  border-top: 1px solid rgba(255, 255, 255, 0.04);
}

.native-like-picker__item:hover,
.native-like-picker__item.is-selected {
  background: rgb(118, 118, 118);
}

.native-like-picker__item.is-selected {
  box-shadow: inset 2px 0 0 var(--accent-gold);
}

.native-like-picker__item-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.native-like-picker__item.is-slot { padding-left: 28px; }
.native-like-picker__item.is-group { color: var(--text-secondary); }
.native-like-picker__plan-id { color: var(--text-secondary); }
.group-chevron {
  width: 12px;
  height: 12px;
  flex-shrink: 0;
  color: var(--control-target-scope-color);
}
.group-chevron.collapsed { transform: rotate(-90deg); }

.is-plan-slot-dispatch .native-like-picker__item { grid-template-columns: minmax(0, 1fr) auto; }
.is-plan-slot-dispatch .native-like-picker__item-main { flex-direction: row; align-items: center; gap: 6px; }
.is-plan-slot-dispatch .native-like-picker__item-title { min-width: 0; }
.native-like-picker__slot-index { flex-shrink: 0; font-size: 13px; color: var(--text-secondary); }
.is-plan-slot-dispatch .native-like-picker__item + .native-like-picker__item { border-top: 0; }
.is-plan-slot-dispatch .native-like-picker__item.is-group ~ .native-like-picker__item.is-group {
  border-top: 1px solid var(--border-color);
}

.native-like-picker__item-title {
  font-size: 13px;
  line-height: 1.25;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.native-like-picker__item-scope {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  justify-self: end;
  gap: 0.5em;
  color: var(--control-target-scope-color);
  font-size: 11px;
  white-space: nowrap;
}

:global([data-theme='light']) .native-like-picker__menu {
  border-color: var(--text-tertiary);
}

:global([data-theme='light']) .controlprocess-picker {
  --control-target-scope-color: var(--text-secondary);
}

:global([data-theme='light']) .native-like-picker__item:hover,
:global([data-theme='light']) .native-like-picker__item.is-selected {
  background: var(--bg-segment);
}
</style>
