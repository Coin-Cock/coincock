<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { getCurrentWebview } from '@tauri-apps/api/webview'
import { getAppScrollViewport } from '@/utils/appScrollViewport'

const ZOOM_LEVELS = [50, 67, 80, 90, 100, 110, 125, 150, 175, 200]
const DEFAULT_ZOOM = 100
const WHEEL_STEP = 80
const HIDE_DELAY = 2500

const webview = getCurrentWebview()
const popup = ref(null)
const popupHost = shallowRef('body')
const zoom = ref(DEFAULT_ZOOM)
let requestedZoom = DEFAULT_ZOOM
let appliedZoom
let applyingZoom = false
let lastWheelTime = 0
let wheelDistance = 0
let hideTimer

async function applyZoom(percent) {
  requestedZoom = percent
  if (applyingZoom) return

  applyingZoom = true
  try {
    while (appliedZoom !== requestedZoom) {
      const nextZoom = requestedZoom
      await webview.setZoom(nextZoom / 100)
      appliedZoom = nextZoom
      document.documentElement.style.setProperty('--desktop-page-zoom', String(nextZoom / 100))
      zoom.value = nextZoom
    }
  } catch (error) {
    requestedZoom = zoom.value
    console.error(error)
  } finally {
    applyingZoom = false
  }
}

function clearHideTimer() {
  window.clearTimeout(hideTimer)
}

function hidePopup() {
  clearHideTimer()
  popup.value?.hidePopover()
}

function scheduleHide() {
  clearHideTimer()
  hideTimer = window.setTimeout(() => {
    if (popup.value?.matches(':hover') || popup.value?.querySelector(':focus-visible')) return
    hidePopup()
  }, HIDE_DELAY)
}

async function showPopup(target) {
  const host = target instanceof Element ? (target.closest('dialog:modal') || 'body') : 'body'
  if (host !== popupHost.value) {
    hidePopup()
    popupHost.value = host
    await nextTick()
  }
  if (popup.value && !popup.value.matches(':popover-open')) popup.value.showPopover()
  scheduleHide()
}

function stepZoom(direction) {
  const nextIndex = ZOOM_LEVELS.indexOf(requestedZoom) + direction
  const index = Math.max(0, Math.min(ZOOM_LEVELS.length - 1, nextIndex))
  applyZoom(ZOOM_LEVELS[index])
  scheduleHide()
}

function resetZoom() {
  applyZoom(DEFAULT_ZOOM)
  scheduleHide()
}

function isInsidePage({ clientX, clientY }) {
  const viewport = getAppScrollViewport()
  if (viewport === window) return false

  const bounds = viewport.getBoundingClientRect()
  const contentRight = bounds.left + viewport.clientWidth
  const overHorizontalScrollbar = clientY >= bounds.top + viewport.clientHeight && clientY < bounds.bottom
  return clientX >= bounds.left && clientX < contentRight
    && clientY >= bounds.top && !overHorizontalScrollbar
}

function handleWheel(event) {
  if (!event.ctrlKey) return
  event.preventDefault()
  if (!event.deltaY || !isInsidePage(event)) {
    wheelDistance = 0
    return
  }

  showPopup(event.target)
  const unit = event.deltaMode === WheelEvent.DOM_DELTA_PIXEL ? 1 : WHEEL_STEP
  const distance = event.deltaY * unit
  if (event.timeStamp - lastWheelTime > 180 || Math.sign(distance) !== Math.sign(wheelDistance)) {
    wheelDistance = 0
  }
  lastWheelTime = event.timeStamp
  wheelDistance += distance
  if (Math.abs(wheelDistance) < WHEEL_STEP) return

  stepZoom(-Math.sign(wheelDistance))
  wheelDistance = 0
}

function handleOutsidePointer(event) {
  if (!event.composedPath().includes(popup.value)) hidePopup()
}

function handleEscape(event) {
  if (event.key !== 'Escape' || !popup.value?.matches(':popover-open')) return
  event.preventDefault()
  event.stopPropagation()
  hidePopup()
}

onMounted(() => {
  applyZoom(DEFAULT_ZOOM)
  window.addEventListener('wheel', handleWheel, { capture: true, passive: false })
  window.addEventListener('pointerdown', handleOutsidePointer, true)
  window.addEventListener('keydown', handleEscape, true)
})

onBeforeUnmount(() => {
  clearHideTimer()
  window.removeEventListener('wheel', handleWheel, true)
  window.removeEventListener('pointerdown', handleOutsidePointer, true)
  window.removeEventListener('keydown', handleEscape, true)
})
</script>

<template>
  <Teleport :to="popupHost">
    <div
      ref="popup"
      class="desktop-page-zoom"
      popover="manual"
      role="group"
      :aria-label="$t('ui.desktop_page_zoom.label')"
      @pointerleave="scheduleHide"
      @focusout="scheduleHide"
    >
      <div class="desktop-page-zoom__panel">
        <output class="desktop-page-zoom__level" aria-live="polite">
          {{ $t('ui.desktop_page_zoom.percentage', { percent: zoom }) }}
        </output>
        <button
          type="button"
          :aria-label="$t('ui.desktop_page_zoom.decrease')"
          :disabled="zoom === ZOOM_LEVELS[0]"
          @click="stepZoom(-1)"
        >
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8h10" /></svg>
        </button>
        <button
          type="button"
          :aria-label="$t('ui.desktop_page_zoom.increase')"
          :disabled="zoom === ZOOM_LEVELS[ZOOM_LEVELS.length - 1]"
          @click="stepZoom(1)"
        >
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8h10M8 3v10" /></svg>
        </button>
        <button
          class="desktop-page-zoom__reset"
          type="button"
          :disabled="zoom === DEFAULT_ZOOM"
          @click="resetZoom"
        >
          {{ $t('ui.desktop_page_zoom.reset') }}
        </button>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.desktop-page-zoom {
  --desktop-zoom-popup-gap: calc(12px * var(--desktop-page-zoom-inverse));
  position: fixed;
  inset: calc(var(--desktop-titlebar-height) + var(--desktop-zoom-popup-gap))
    calc(var(--tauri-global-scrollbar-width) + var(--desktop-zoom-popup-gap)) auto auto;
  margin: 0;
  padding: 0;
  border: 0;
  overflow: visible;
  background: transparent;
  color: var(--text-primary);
}

.desktop-page-zoom__panel {
  zoom: var(--desktop-page-zoom-inverse);
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 8px 6px 12px;
  border: 1px solid var(--border-color);
  border-radius: 9px;
  background: var(--bg-card);
  box-shadow: 0 6px 22px color-mix(in srgb, var(--text-primary) 10%, transparent);
  font-size: 13px;
}

.desktop-page-zoom__level {
  min-width: 5ch;
  margin-right: 6px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.desktop-page-zoom button {
  display: grid;
  place-items: center;
  min-width: 28px;
  height: 28px;
  padding: 0 5px;
  border: 1px solid transparent;
  border-radius: 5px;
  background: transparent;
  color: inherit;
}

.desktop-page-zoom button:not(:disabled):hover {
  background: var(--bg-input);
}

.desktop-page-zoom button:focus-visible {
  outline: 1px solid var(--accent-gold);
  outline-offset: 1px;
}

.desktop-page-zoom button:disabled {
  color: var(--text-tertiary);
  opacity: 0.72;
}

.desktop-page-zoom button.desktop-page-zoom__reset {
  margin-left: 4px;
  padding-inline: 9px;
  border-color: var(--border-color);
  background: var(--bg-segment);
  white-space: nowrap;
}

.desktop-page-zoom svg {
  width: 15px;
  height: 15px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.4;
  stroke-linecap: round;
}
</style>
