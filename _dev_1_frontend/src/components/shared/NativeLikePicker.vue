<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { dispatchAlertTaskHighlight } from '@/utils/alertTaskHighlight'

const props = defineProps({
  modelValue: { type: String, default: '' },
  options: { type: Array, default: () => [] },
  placeholder: { type: String, default: '' },
  emptyText: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
  actionOnSelect: { type: Boolean, default: false },
  showActionButton: { type: Boolean, default: false },
  actionTitle: { type: String, default: '' },
  highlightOnHover: { type: Boolean, default: true },
})

const emit = defineEmits(['update:modelValue', 'before-open', 'action', 'hover-item', 'hover-clear'])

const rootRef = ref(null)
const isOpen = ref(false)

const getOptionId = (item) => String(item?.id ?? item?.value ?? '').trim()
const getOptionLabel = (item) => String(item?.label ?? '').trim()

const normalizedModelValue = computed(() => String(props.modelValue || '').trim())
const selectedOption = computed(() =>
  (Array.isArray(props.options) ? props.options : []).find(
    (item) => getOptionId(item) === normalizedModelValue.value,
  ) || null,
)
const triggerText = computed(() => getOptionLabel(selectedOption.value) || props.placeholder || '')

const closeDropdown = () => {
  isOpen.value = false
  dispatchAlertTaskHighlight('')
  emit('hover-clear')
}

const handleToggle = () => {
  if (props.disabled) return
  isOpen.value = !isOpen.value
  if (!isOpen.value) {
    dispatchAlertTaskHighlight('')
    emit('hover-clear')
  }
}

const handleSelect = (item) => {
  emit('update:modelValue', getOptionId(item))
  if (props.actionOnSelect) {
    emit('action', item)
  }
  closeDropdown()
}

const handleItemEnter = (item) => {
  emit('hover-item', item)
  if (!props.highlightOnHover) return
  dispatchAlertTaskHighlight(getOptionId(item))
}

const handleItemLeave = () => {
  emit('hover-clear')
  if (!props.highlightOnHover) return
  dispatchAlertTaskHighlight('')
}

const handleItemAction = (item) => {
  emit('action', item)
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
  dispatchAlertTaskHighlight('')
  emit('hover-clear')
  if (typeof window !== 'undefined') {
    window.removeEventListener('pointerdown', handleGlobalPointerDown)
  }
})
</script>

<template>
  <div
    ref="rootRef"
    class="native-like-picker custom-select-wrapper"
    :class="{ disabled: disabled, 'is-open': isOpen }"
  >
    <button
      type="button"
      class="native-like-picker__trigger custom-select"
      :disabled="disabled"
      @mousedown="emit('before-open')"
      @click="handleToggle"
    >
      <span class="native-like-picker__trigger-text">{{ triggerText }}</span>
    </button>

    <div v-if="isOpen" class="native-like-picker__menu">
      <div v-if="!options.length" class="native-like-picker__empty">
        {{ emptyText || placeholder }}
      </div>
      <div
        v-for="item in options"
        :key="getOptionId(item)"
        class="native-like-picker__item"
        :class="{ 'is-selected': normalizedModelValue === getOptionId(item) }"
        @mouseenter="handleItemEnter(item)"
        @mouseleave="handleItemLeave"
      >
        <button
          type="button"
          class="native-like-picker__item-main"
          v-option-title
          @click="handleSelect(item)"
        >
          {{ getOptionLabel(item) }}
        </button>
        <button
          v-if="showActionButton"
          type="button"
          class="native-like-picker__item-action"
          :title="actionTitle"
          @click.stop="handleItemAction(item)"
        >
          <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path
              fill-rule="evenodd"
              clip-rule="evenodd"
              d="M8.29289 4.29289C8.68342 3.90237 9.31658 3.90237 9.70711 4.29289L16.7071 11.2929C17.0976 11.6834 17.0976 12.3166 16.7071 12.7071L9.70711 19.7071C9.31658 20.0976 8.68342 20.0976 8.29289 19.7071C7.90237 19.3166 7.90237 18.6834 8.29289 18.2929L14.5858 12L8.29289 5.70711C7.90237 5.31658 7.90237 4.68342 8.29289 4.29289Z"
              fill="currentColor"
            />
          </svg>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.native-like-picker {
  position: relative;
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

.native-like-picker.is-open .native-like-picker__trigger {
  border-color: var(--accent-gold);
}

.native-like-picker__menu {
  position: absolute;
  top: calc(100% + 2px);
  left: 0;
  right: 0;
  max-height: 260px;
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
  display: flex;
  align-items: center;
  gap: 0;
}

.native-like-picker__item + .native-like-picker__item {
  border-top: 1px solid rgba(255, 255, 255, 0.04);
}

.native-like-picker__item:hover,
.native-like-picker__item.is-selected {
  background: rgb(118, 118, 118);
}

.native-like-picker__item-main {
  flex: 1;
  min-width: 0;
  border: none;
  background: transparent;
  color: var(--text-primary);
  text-align: left;
  font-size: 13px;
  padding: 4px 12px;
  cursor: pointer;
}

.native-like-picker__item-action {
  flex: 0 0 auto;
  width: 16px;
  height: 16px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  padding: 0 3px 0 0;
  cursor: pointer;
  transition: color 0.2s, transform 0.2s;
}

.native-like-picker__item-action:hover {
  color: var(--accent-gold);
  transform: translateX(1px);
}

.native-like-picker__item-action svg {
  width: 16px;
  height: 16px;
  display: block;
}
</style>
