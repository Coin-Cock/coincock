<!-- src/components/common/CustomSelect.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed, inject, onMounted, onUnmounted, watch } from 'vue'
import { PAGE_CONFIG_INHERIT_RESTORING_KEY } from '@/composables/user/usePageConfigRestoreContext'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import {
  CUSTOM_SELECT_DEFAULT_CHANGED,
  customSelectDefaultFlag,
  readCustomSelectDefault,
  saveCustomSelectDefault,
} from '@/utils/customSelectDefault'
import {
  flushAllDeferredStorageWrites,
  scheduleDeferredStorageRemoval,
  scheduleDeferredStorageWrite,
} from '@/utils/deferredStorage'

const props = defineProps({
  modelValue: { type: [String, Number], required: true },
  options: { type: Array, required: true }, // [{ value, label }]
  storageKey: { type: String, default: '' }, // 用于保存默认值的 key
  disabled: { type: Boolean, default: false }, // [新增] 支持禁用状态
  allowDefaultWhenDisabled: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue', 'select'])

const isOpen = ref(false)
const containerRef = ref(null)
const defaultValue = ref('')
const inheritingPageConfig = inject(PAGE_CONFIG_INHERIT_RESTORING_KEY, ref(false))
const LAST_SELECTION_STORAGE_SUFFIX = '__last_selection'

const valuesMatch = (left, right) => String(left ?? '') === String(right ?? '')
const findOption = (value) =>
  props.options.find((option) => valuesMatch(option.value, value)) || null
const defaultEnabledStorageKey = computed(() =>
  props.storageKey ? customSelectDefaultFlag(props.storageKey) : '',
)
const lastSelectionStorageKey = computed(() =>
  props.storageKey ? `${props.storageKey}${LAST_SELECTION_STORAGE_SUFFIX}` : '',
)
const currentOption = computed(() => findOption(props.modelValue))
const currentOptionClass = computed(
  () => currentOption.value?.triggerClassName || currentOption.value?.className || '',
)

const currentLabel = computed(() => {
  return currentOption.value ? currentOption.value.label : props.modelValue
})

const toggleDropdown = () => {
  // [新增] 禁用时阻止展开
  if (props.disabled && !props.allowDefaultWhenDisabled) return
  isOpen.value = !isOpen.value
}

const openDropdown = () => {
  if (props.disabled && !props.allowDefaultWhenDisabled) return
  isOpen.value = true
}

const writeStorageValue = (key, value) => {
  if (!key) return
  scheduleDeferredStorageWrite(key, value)
  if (typeof localStorage !== 'undefined') {
    localStorage.setItem(key, String(value))
  }
}

const removeStorageValue = (key) => {
  if (!key) return
  scheduleDeferredStorageRemoval(key)
  if (typeof localStorage !== 'undefined') {
    localStorage.removeItem(key)
  }
}

const readStoredOptionValue = (key) => {
  if (typeof localStorage === 'undefined' || !key) return null
  return findOption(localStorage.getItem(key))?.value ?? null
}

const isDefaultOption = (value) =>
  defaultValue.value !== '' && valuesMatch(defaultValue.value, value)

const selectOption = (val) => {
  if (props.disabled) return
  if (props.storageKey) {
    writeStorageValue(lastSelectionStorageKey.value, val)
    if (defaultValue.value === '') {
      writeStorageValue(props.storageKey, val)
    }
  }
  emit('update:modelValue', val)
  emit('select', val)
  isOpen.value = false
}

const toggleDefault = (val, e) => {
  e.stopPropagation()
  if ((props.disabled && !props.allowDefaultWhenDisabled) || !props.storageKey) return

  if (isDefaultOption(val)) {
    defaultValue.value = ''
    removeStorageValue(defaultEnabledStorageKey.value)

    const lastSelection = readStoredOptionValue(lastSelectionStorageKey.value)
    if (lastSelection !== null) {
      writeStorageValue(props.storageKey, lastSelection)
    } else {
      removeStorageValue(props.storageKey)
    }
    return
  }

  defaultValue.value = val
  saveCustomSelectDefault(props.storageKey, val)
  if (!props.disabled) {
    emit('select', val)
    emit('update:modelValue', val)
  }
}

const handleClickOutside = (e) => {
  if (containerRef.value && !containerRef.value.contains(e.target)) {
    isOpen.value = false
  }
}

const loadDefault = () => {
  if (!props.storageKey || typeof localStorage === 'undefined') return
  defaultValue.value = readCustomSelectDefault(props.storageKey) ?? ''
}

function syncDefault(event) {
  if (event.detail.key !== props.storageKey) return
  loadDefault()
  const option = findOption(defaultValue.value)
  if (!props.disabled && option && !valuesMatch(props.modelValue, option.value)) {
    emit('select', option.value)
    emit('update:modelValue', option.value)
  }
}

watch(
  () => props.storageKey,
  () => {
    loadDefault()
  },
  { immediate: true },
)

watch(
  inheritingPageConfig,
  (restoring) => {
    if (restoring) loadDefault()
  },
)

// 仅在解除禁用或星标选项重新可用时恢复一次，不监听普通改选。
watch(
  [() => props.disabled, () => defaultValue.value !== '' && !!findOption(defaultValue.value)],
  ([disabled, defaultAvailable], [wasDisabled, wasDefaultAvailable]) => {
    if (disabled) {
      isOpen.value = false
      return
    }
    if (!defaultAvailable || (!wasDisabled && wasDefaultAvailable)) return
    const starredOption = findOption(defaultValue.value)
    if (!valuesMatch(props.modelValue, starredOption.value)) {
      emit('update:modelValue', starredOption.value)
    }
  },
)

watch(
  [inheritingPageConfig, () => props.modelValue, defaultValue, () => props.options],
  () => {
    if (!inheritingPageConfig.value || props.disabled || defaultValue.value === '') return
    const starredOption = findOption(defaultValue.value)
    if (starredOption && !valuesMatch(props.modelValue, starredOption.value)) {
      emit('update:modelValue', starredOption.value)
    }
  },
)

onMounted(() => {
  document.addEventListener('click', handleClickOutside)
  window.addEventListener(CUSTOM_SELECT_DEFAULT_CHANGED, syncDefault)
  const normalizedModelValue = String(props.modelValue ?? '').trim()
  if (props.storageKey && !props.disabled && !normalizedModelValue) {
    const lastSelection = readStoredOptionValue(lastSelectionStorageKey.value)
    const initialValue =
      defaultValue.value !== '' && findOption(defaultValue.value)
        ? findOption(defaultValue.value).value
        : lastSelection !== null
          ? lastSelection
          : props.options[0]?.value
    if (initialValue !== undefined) {
      emit('update:modelValue', initialValue)
    }
  }
})

onUnmounted(() => {
  flushAllDeferredStorageWrites()
  document.removeEventListener('click', handleClickOutside)
  window.removeEventListener(CUSTOM_SELECT_DEFAULT_CHANGED, syncDefault)
})

defineExpose({
  open: openDropdown,
})
</script>

<template>
  <div
    class="custom-dropdown-container"
    ref="containerRef"
    :class="{ 'is-disabled': disabled, 'is-open': isOpen, 'has-option-default': storageKey }"
    :title="disabled && !allowDefaultWhenDisabled ? currentLabel : undefined"
  >
    <div
      class="custom-select-trigger"
      :title="currentLabel"
      :class="[{ open: isOpen, disabled: disabled, 'default-editable': disabled && allowDefaultWhenDisabled }, currentOptionClass]"
      @click="toggleDropdown"
    >
      <span class="trigger-content">
        <span
          v-if="currentOption?.iconHtml"
          class="custom-select-icon"
          v-html="currentOption.iconHtml"
        ></span>
        <span
          v-else-if="currentOption?.iconText"
          class="custom-select-icon custom-select-icon--text"
        >
          {{ currentOption.iconText }}
        </span>
        <span v-if="currentOption?.avatarUrl" class="custom-select-avatar">
          <img :src="currentOption.avatarUrl" alt="" />
        </span>
        <span
          v-if="currentOption?.labelHtml"
          class="trigger-text"
          v-html="currentOption.labelHtml"
        ></span>
        <span v-else class="trigger-text">{{ currentLabel }}</span>
      </span>
      <svg class="arrow" viewBox="0 0 1024 1024" width="10" height="10">
        <path
          d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
          fill="currentColor"
        ></path>
      </svg>
    </div>

    <div class="custom-dropdown-list" v-if="isOpen">
      <template v-for="opt in options" :key="opt.value">
        <div
          class="dropdown-item"
          v-option-title="opt.label"
          :class="[{ selected: valuesMatch(modelValue, opt.value) }, opt.className || '']"
          @click="selectOption(opt.value)"
        >
          <span class="item-main">
            <span v-if="opt.iconHtml" class="custom-select-icon" v-html="opt.iconHtml"></span>
            <span v-else-if="opt.iconText" class="custom-select-icon custom-select-icon--text">
              {{ opt.iconText }}
            </span>
            <span v-if="opt.avatarUrl" class="custom-select-avatar">
              <img :src="opt.avatarUrl" alt="" />
            </span>
            <span v-if="opt.labelHtml" class="item-label" v-html="opt.labelHtml"></span>
            <span v-else class="item-label">{{ opt.label }}</span>
          </span>
          <span v-if="opt.metaLabel" class="item-meta">{{ opt.metaLabel }}</span>

          <FloatingTooltip
            v-if="storageKey"
            title=""
            placement="left"
            align="center"
            trigger-class="custom-select-star-trigger"
            tooltip-class="compact-floating-tooltip small-floating-tooltip custom-select-default-tooltip"
          >
            <div
              class="set-default-btn"
              title=""
              :class="{ active: isDefaultOption(opt.value) }"
              @click="(e) => toggleDefault(opt.value, e)"
            >
              <svg v-if="isDefaultOption(opt.value)" viewBox="0 0 1024 1024" width="14" height="14">
                <path
                  d="M908.1 353.1l-253.9-36.9L540.7 86.1c-13.1-26.6-50.7-26.6-63.8 0L363.3 316.2 109.4 353.1c-29.5 4.3-41.3 40.4-19.9 61.2l183.7 179.1-43.4 252.9c-5 29.4 25.9 51.8 52.3 37.9l227.1-119.4 227.1 119.4c26.4 13.9 57.3-8.5 52.3-37.9l-43.4-252.9 183.7-179.1c21.4-20.8 9.6-56.9-19.8-61.2z"
                  fill="currentColor"
                ></path>
              </svg>
              <svg v-else viewBox="0 0 1024 1024" width="14" height="14">
                <path
                  d="M908.1 353.1l-253.9-36.9L540.7 86.1c-13.1-26.6-50.7-26.6-63.8 0L363.3 316.2 109.4 353.1c-29.5 4.3-41.3 40.4-19.9 61.2l183.7 179.1-43.4 252.9c-5 29.4 25.9 51.8 52.3 37.9l227.1-119.4 227.1 119.4c26.4 13.9 57.3-8.5 52.3-37.9l-43.4-252.9 183.7-179.1c21.4-20.8 9.6-56.9-19.8-61.2zM513 718.3l-157.9 83 30.2-175.8-127.7-124.5 176.5-25.6 78.9-159.9 78.9 159.9 176.5 25.6-127.7 124.5 30.2 175.8L513 718.3z"
                  fill="currentColor"
                ></path>
              </svg>
            </div>
            <template #content>
              <span class="tt-desc">
                {{
                  $t(
                    isDefaultOption(opt.value)
                      ? 'ui.custom_select.text.cancel_default'
                      : 'ui.custom_select.text.set_as_default',
                  )
                }}
              </span>
            </template>
          </FloatingTooltip>
        </div>
        <div v-if="opt.dividerAfter" class="dropdown-item-divider"></div>
      </template>
    </div>
  </div>
</template>

<style scoped>
:global(body .floating-tooltip.compact-floating-tooltip.custom-select-default-tooltip) {
  background-color: var(--text-primary);
  border-color: var(--text-primary);
  color: var(--bg-card);
}

:global(body .floating-tooltip.compact-floating-tooltip.custom-select-default-tooltip .tt-desc) {
  color: var(--bg-card);
}

.custom-dropdown-container {
  position: relative;
  height: 40px;
  width: 100%;
}
/* [新增] 禁用样式 */
.custom-dropdown-container.is-disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.custom-select-trigger {
  width: 100%;
  height: 100%;
  background-color: var(--bg-input);
  border: 1px solid var(--border-color);
  border-radius: 4px;
  padding: 0 12px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  cursor: pointer;
  font-size: 13px;
  color: var(--text-primary);
  user-select: none;
  transition: all 0.2s;
}
/* [新增] 禁用触发器样式 */
.custom-select-trigger.disabled {
  background-color: var(--bg-segment);
  color: var(--text-tertiary);
  pointer-events: none;
  border-color: var(--border-color); /* 保持边框但变淡 */
}

.custom-select-trigger:not(.disabled):hover {
  border-color: var(--text-tertiary);
}
.custom-select-trigger.disabled.default-editable {
  pointer-events: auto;
}
.custom-select-trigger.open {
  border-color: var(--accent-gold);
}
.trigger-text {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.trigger-content,
.item-main {
  min-width: 0;
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.trigger-content {
  flex: 1 1 auto;
}

.item-main {
  flex: 1 1 auto;
}

.custom-select-avatar {
  width: 20px;
  height: 20px;
  flex: 0 0 20px;
  display: inline-flex;
  overflow: hidden;
  border-radius: 50%;
  background: color-mix(in srgb, var(--bg-input) 78%, transparent);
}

.custom-select-icon {
  width: 20px;
  height: 20px;
  flex: 0 0 20px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: currentColor;
}

.custom-select-icon :deep(svg),
.custom-select-icon svg {
  width: 20px;
  height: 20px;
  display: block;
}

.custom-select-icon--text {
  font-size: 14px;
  line-height: 1;
}

.custom-select-avatar img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.custom-select-trigger .arrow {
  color: var(--text-secondary);
  transition: transform 0.2s;
  flex-shrink: 0;
  margin-left: 8px;
}
.custom-select-trigger.open .arrow {
  transform: rotate(180deg);
}

.custom-dropdown-list {
  position: absolute;
  top: 100%;
  left: 0;
  width: 100%;
  margin-top: 4px;
  background-color: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: 4px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3); /* 加深阴影 */
  z-index: 100;
  max-height: 240px;
  overflow-y: auto;
}
/* 滚动条美化 */
.custom-dropdown-list::-webkit-scrollbar {
  width: 4px;
}
.custom-dropdown-list::-webkit-scrollbar-track {
  background: transparent;
}
.custom-dropdown-list::-webkit-scrollbar-thumb {
  background-color: var(--text-tertiary);
  border-radius: 4px;
}
.custom-dropdown-list::-webkit-scrollbar-thumb:hover {
  background-color: var(--text-secondary);
}

.dropdown-item {
  padding: 0 8px 0 12px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  cursor: pointer;
  font-size: 13px;
  color: var(--text-primary);
  transition: background 0.1s;
}

.item-label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.item-meta {
  flex: 0 0 auto;
  margin-left: 12px;
  color: var(--text-tertiary);
  font-size: 11px;
  font-weight: 500;
  line-height: 1;
  white-space: nowrap;
}

.dropdown-item.selected .item-meta {
  color: var(--text-tertiary);
  font-weight: 500;
}

.dropdown-item:hover {
  background-color: var(--bg-segment);
}
.dropdown-item.selected {
  color: var(--accent-gold);
  font-weight: 600;
}

.dropdown-item-divider {
  height: 1px;
  margin: 2px 8px;
  background: color-mix(in srgb, var(--border-color) 72%, transparent);
}

.set-default-btn {
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  color: var(--text-tertiary);
  transition: all 0.2s;
  position: relative;
}
.set-default-btn:hover {
  background-color: var(--bg-input);
  color: var(--accent-gold);
}
.set-default-btn.active {
  color: var(--accent-gold);
}
</style>
