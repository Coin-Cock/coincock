<script setup>
import { computed, getCurrentInstance, nextTick, onBeforeUnmount, onDeactivated, ref, useAttrs } from 'vue'

defineOptions({ inheritAttrs: false })

const props = defineProps({
  width: { type: String, default: '' },
  placement: { type: String, default: 'top' },
  align: { type: String, default: 'center' },
  offset: { type: Number, default: 8 },
  showDelay: { type: Number, default: 0 },
  triggerTag: { type: String, default: 'span' },
  triggerClass: { type: [String, Array, Object], default: '' },
  tooltipClass: { type: [String, Array, Object], default: '' },
  disabled: { type: Boolean, default: false },
  hideDelay: { type: Number, default: 180 },
})

const triggerRef = ref(null)
const tooltipRef = ref(null)
const contentRef = ref(null)
const visible = ref(false)
const isWidthConstrained = ref(false)
const attrs = useAttrs()
const instance = getCurrentInstance()
const positionState = ref({
  left: 0,
  top: 0,
  placement: props.placement,
  arrowX: 0,
  arrowY: 0,
  contentMaxHeight: null,
})

let frameId = 0
let showTimer = null
let hideTimer = null
let triggerHovered = false
let tooltipHovered = false
let triggerFocused = false

const viewportMargin = 8
const minArrowInset = 10

const hasClassValue = (value) => {
  if (!value) return false
  if (Array.isArray(value)) return value.some((item) => hasClassValue(item))
  if (typeof value === 'object') return Object.values(value).some(Boolean)
  return String(value).trim().length > 0
}

const hasCustomTriggerClass = computed(() => hasClassValue(props.triggerClass))
const triggerScopeAttrs = computed(() => {
  const scopeIds = [instance?.vnode?.scopeId, ...(instance?.vnode?.slotScopeIds || [])].filter(
    Boolean,
  )
  return Object.fromEntries(scopeIds.map((scopeId) => [scopeId, '']))
})
const mergedTriggerAttrs = computed(() => ({
  ...attrs,
  ...triggerScopeAttrs.value,
}))

const isHorizontalPlacement = (placement) => placement === 'left' || placement === 'right'

const getOppositePlacement = (placement) => {
  if (placement === 'top') return 'bottom'
  if (placement === 'bottom') return 'top'
  if (placement === 'left') return 'right'
  if (placement === 'right') return 'left'
  return 'top'
}

const clamp = (value, min, max) => Math.min(Math.max(value, min), max)

const resolveTooltipSize = () => {
  const rect = tooltipRef.value?.getBoundingClientRect?.()
  const content = contentRef.value
  const hiddenHeight = Math.max(0, (content?.scrollHeight || 0) - (content?.clientHeight || 0))
  return {
    width: Math.max(0, rect?.width || 0),
    height: Math.max(0, rect?.height || 0) + hiddenHeight,
  }
}

const resolvePreferredPlacement = (triggerRect, tooltipSize) => {
  const preferred = ['top', 'bottom', 'left', 'right'].includes(props.placement)
    ? props.placement
    : 'top'
  const opposite = getOppositePlacement(preferred)
  const viewportWidth = window.innerWidth || document.documentElement.clientWidth || 0
  const viewportHeight = window.innerHeight || document.documentElement.clientHeight || 0

  const hasSpace = (placement) => {
    if (placement === 'top') return triggerRect.top >= tooltipSize.height + props.offset + viewportMargin
    if (placement === 'bottom') {
      return viewportHeight - triggerRect.bottom >= tooltipSize.height + props.offset + viewportMargin
    }
    if (placement === 'left') return triggerRect.left >= tooltipSize.width + props.offset + viewportMargin
    if (placement === 'right') {
      return viewportWidth - triggerRect.right >= tooltipSize.width + props.offset + viewportMargin
    }
    return true
  }

  if (hasSpace(preferred)) return preferred
  if (hasSpace(opposite)) return opposite
  const spaceAbove = triggerRect.top - props.offset - viewportMargin
  const spaceBelow = viewportHeight - triggerRect.bottom - props.offset - viewportMargin
  return spaceAbove > spaceBelow ? 'top' : 'bottom'
}

const resolvePosition = () => {
  const triggerRect = triggerRef.value?.getBoundingClientRect?.()
  if (!triggerRect || !tooltipRef.value) return

  const tooltipSize = resolveTooltipSize()
  const viewportWidth = window.innerWidth || document.documentElement.clientWidth || 0
  const viewportHeight = window.innerHeight || document.documentElement.clientHeight || 0
  if (
    triggerRect.bottom <= 0 || triggerRect.top >= viewportHeight ||
    triggerRect.right <= 0 || triggerRect.left >= viewportWidth
  ) {
    hide()
    return
  }
  const content = contentRef.value
  if (!isWidthConstrained.value && content && content.scrollWidth > content.clientWidth + 1) {
    isWidthConstrained.value = true
    nextTick(queuePosition)
    return
  }
  const placement = resolvePreferredPlacement(triggerRect, tooltipSize)
  const availableHeight = Math.max(0, isHorizontalPlacement(placement)
    ? viewportHeight - viewportMargin * 2
    : placement === 'top'
      ? triggerRect.top - props.offset - viewportMargin
      : viewportHeight - triggerRect.bottom - props.offset - viewportMargin)
  const tooltipHeight = Math.min(tooltipSize.height, availableHeight)
  const tooltipCss = window.getComputedStyle(tooltipRef.value)
  const verticalInset = ['paddingTop', 'paddingBottom', 'borderTopWidth', 'borderBottomWidth']
    .reduce((sum, key) => sum + (Number.parseFloat(tooltipCss[key]) || 0), 0)
  const triggerCenterX = triggerRect.left + triggerRect.width / 2
  const triggerCenterY = triggerRect.top + triggerRect.height / 2
  let left = 0
  let top = 0

  if (isHorizontalPlacement(placement)) {
    left = placement === 'left'
      ? triggerRect.left - tooltipSize.width - props.offset
      : triggerRect.right + props.offset
    top = triggerCenterY - tooltipHeight / 2
  } else {
    top = placement === 'top'
      ? triggerRect.top - tooltipHeight - props.offset
      : triggerRect.bottom + props.offset

    if (props.align === 'start') {
      left = triggerRect.left
    } else if (props.align === 'end' || props.align === 'right') {
      left = triggerRect.right - tooltipSize.width
    } else {
      left = triggerCenterX - tooltipSize.width / 2
    }
  }

  left = clamp(left, viewportMargin, Math.max(viewportMargin, viewportWidth - tooltipSize.width - viewportMargin))
  top = clamp(top, viewportMargin, Math.max(viewportMargin, viewportHeight - tooltipHeight - viewportMargin))

  positionState.value = {
    left,
    top,
    placement,
    arrowX: clamp(triggerCenterX - left, minArrowInset, Math.max(minArrowInset, tooltipSize.width - minArrowInset)),
    arrowY: clamp(triggerCenterY - top, minArrowInset, Math.max(minArrowInset, tooltipHeight - minArrowInset)),
    contentMaxHeight: Math.max(0, availableHeight - verticalInset),
  }
}

const queuePosition = () => {
  if (!visible.value) return
  if (frameId) cancelAnimationFrame(frameId)
  frameId = requestAnimationFrame(() => {
    frameId = 0
    resolvePosition()
  })
}

const addListeners = () => {
  window.addEventListener('resize', queuePosition)
  window.addEventListener('scroll', queuePosition, true)
}

const removeListeners = () => {
  window.removeEventListener('resize', queuePosition)
  window.removeEventListener('scroll', queuePosition, true)
}

const showNow = async () => {
  isWidthConstrained.value = false
  positionState.value = { ...positionState.value, contentMaxHeight: null }
  visible.value = true
  await nextTick()
  if (!visible.value) return
  resolvePosition()
  if (visible.value) addListeners()
}

const clearShowTimer = () => {
  if (!showTimer) return
  clearTimeout(showTimer)
  showTimer = null
}

const clearHideTimer = () => {
  if (!hideTimer) return
  clearTimeout(hideTimer)
  hideTimer = null
}

const show = () => {
  if (props.disabled) return
  clearShowTimer()
  clearHideTimer()
  if (props.showDelay > 0) {
    showTimer = setTimeout(() => {
      showTimer = null
      showNow()
    }, props.showDelay)
    return
  }
  showNow()
}

const hideNow = () => {
  if (frameId) cancelAnimationFrame(frameId)
  frameId = 0
  clearShowTimer()
  clearHideTimer()
  visible.value = false
  removeListeners()
}

const scheduleHide = () => {
  clearShowTimer()
  clearHideTimer()
  hideTimer = setTimeout(() => {
    hideTimer = null
    if (triggerHovered || tooltipHovered || triggerFocused) return
    hideNow()
  }, Math.max(0, props.hideDelay))
}

const hide = () => {
  triggerHovered = false
  tooltipHovered = false
  triggerFocused = false
  hideNow()
}

const handleTriggerEnter = () => {
  triggerHovered = true
  show()
}

const handleTriggerLeave = () => {
  triggerHovered = false
  scheduleHide()
}

const handleTooltipEnter = () => {
  tooltipHovered = true
  clearHideTimer()
}

const handleTooltipLeave = () => {
  tooltipHovered = false
  scheduleHide()
}

const handleTriggerFocusIn = () => {
  triggerFocused = true
  show()
}

const handleTriggerFocusOut = () => {
  triggerFocused = false
  scheduleHide()
}

const tooltipStyle = computed(() => ({
  left: `${positionState.value.left}px`,
  top: `${positionState.value.top}px`,
  width: props.width || undefined,
  '--floating-tooltip-arrow-x': `${positionState.value.arrowX}px`,
  '--floating-tooltip-arrow-y': `${positionState.value.arrowY}px`,
  '--floating-tooltip-content-max-height': positionState.value.contentMaxHeight === null
    ? undefined
    : `${positionState.value.contentMaxHeight}px`,
}))

onDeactivated(hide)
onBeforeUnmount(hide)
</script>

<template>
  <component
    :is="triggerTag"
    v-bind="mergedTriggerAttrs"
    ref="triggerRef"
    class="floating-tooltip-trigger"
    :data-floating-tooltip-disabled="disabled ? '' : undefined"
    :class="[
      { 'floating-tooltip-trigger--default-box': !hasCustomTriggerClass },
      triggerClass,
    ]"
    @mouseenter="handleTriggerEnter"
    @mouseleave="handleTriggerLeave"
    @focusin="handleTriggerFocusIn"
    @focusout="handleTriggerFocusOut"
    @keydown.esc="hide"
  >
    <slot></slot>
  </component>

  <Teleport to="body">
    <div
      v-if="visible"
      ref="tooltipRef"
      class="floating-tooltip simple-scrollbar"
      :class="[tooltipClass, `is-${positionState.placement}`, { 'is-width-constrained': isWidthConstrained }]"
      :style="tooltipStyle"
      role="tooltip"
      @mouseenter="handleTooltipEnter"
      @mouseleave="handleTooltipLeave"
    >
      <div ref="contentRef" class="floating-tooltip__content simple-scrollbar">
        <slot name="content"></slot>
      </div>
      <span class="floating-tooltip__arrow" aria-hidden="true"></span>
    </div>
  </Teleport>
</template>

<style scoped>
.floating-tooltip-trigger--default-box {
  display: inline-flex;
}

.floating-tooltip {
  position: fixed;
  z-index: var(--z-floating-tooltip, 2147483000);
  box-sizing: border-box;
  max-width: calc(100vw - 16px);
  background-color: var(--tooltip-bg, #2b3139);
  border: 1px solid var(--tooltip-border, #474d57);
  border-radius: 4px;
  padding: 12px;
  color: var(--tooltip-text-secondary, #b7bdc6);
  box-shadow: var(--tooltip-shadow, 0 8px 24px rgba(0, 0, 0, 0.32));
  pointer-events: auto;
  user-select: text;
  text-align: left;
  line-height: 1.4;
  white-space: normal;
}

.floating-tooltip__arrow {
  position: absolute;
  width: 10px;
  height: 10px;
  background-color: inherit;
  border: inherit;
  transform: rotate(45deg);
}

.floating-tooltip__content {
  max-height: var(--floating-tooltip-content-max-height, none);
  overflow: auto;
  overflow-wrap: anywhere;
}

.floating-tooltip.is-width-constrained .floating-tooltip__content,
.floating-tooltip.is-width-constrained .floating-tooltip__content :deep(*) {
  min-width: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.floating-tooltip.is-top .floating-tooltip__arrow {
  left: var(--floating-tooltip-arrow-x);
  bottom: -6px;
  margin-left: -5px;
  border-left: 0;
  border-top: 0;
}

.floating-tooltip.is-bottom .floating-tooltip__arrow {
  left: var(--floating-tooltip-arrow-x);
  top: -6px;
  margin-left: -5px;
  border-right: 0;
  border-bottom: 0;
}

.floating-tooltip.is-left .floating-tooltip__arrow {
  top: var(--floating-tooltip-arrow-y);
  right: -6px;
  margin-top: -5px;
  border-left: 0;
  border-bottom: 0;
}

.floating-tooltip.is-right .floating-tooltip__arrow {
  top: var(--floating-tooltip-arrow-y);
  left: -6px;
  margin-top: -5px;
  border-right: 0;
  border-top: 0;
}

.floating-tooltip :deep(.tt-title) {
  font-size: 13px;
  font-weight: 600;
  color: var(--tooltip-text-primary, #eaecef);
  margin-bottom: 6px;
}

.floating-tooltip :deep(.tt-desc) {
  font-size: 12px;
  color: var(--tooltip-text-secondary, #b7bdc6);
}

.floating-tooltip.compact-floating-tooltip {
  padding: 5px 10px;
  background-color: var(--tooltip-compact-bg, #303133);
  border-color: var(--tooltip-compact-border, rgba(255, 255, 255, 0.12));
  color: var(--tooltip-compact-text, #fff);
  font-size: 12px;
  line-height: 1.4;
  white-space: nowrap;
}

.floating-tooltip.compact-floating-tooltip :deep(.tt-desc) {
  color: var(--tooltip-compact-text, #fff);
  font-size: 12px;
}

.floating-tooltip.dense-floating-tooltip {
  padding: 10px 12px;
}

.floating-tooltip.compact-floating-tooltip.small-floating-tooltip {
  padding: 4px 8px;
  font-size: 10px;
}

.floating-tooltip.compact-floating-tooltip.small-floating-tooltip :deep(.tt-desc) {
  font-size: 10px;
}

.floating-tooltip.smart-floating-tooltip {
  padding: 8px;
  background-color: var(--bg-input);
  border-color: var(--border-color);
  color: var(--text-secondary);
  border-radius: 6px;
  font-size: 11px;
  line-height: 1.4;
  text-align: center;
  white-space: nowrap;
  box-shadow: 0 4px 10px rgba(0, 0, 0, 0.1);
}

.floating-tooltip.info-tooltip :deep(.tooltip-divider) {
  height: 1px;
  background-color: var(--tooltip-border);
  margin: 8px 0;
}

.floating-tooltip :deep(.tt-divider-small) {
  height: 1px;
  background-color: var(--tooltip-border, #474d57);
  opacity: 0.5;
  margin: 8px 0;
}

.floating-tooltip :deep(.tt-item) {
  font-size: 12px;
  color: var(--tooltip-text-secondary, #b7bdc6);
  margin-bottom: 4px;
}

.floating-tooltip :deep(.tt-note) {
  font-size: 10px;
  color: var(--tooltip-text-tertiary, var(--text-tertiary));
  line-height: 1.5;
  margin-top: 6px;
}

.floating-tooltip :deep(b) {
  color: var(--tooltip-text-primary, #eaecef);
}
</style>
