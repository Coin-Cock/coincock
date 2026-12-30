<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import CopyIcon from '@/components/shared/CopyIcon.vue'
import { tGlobal } from '@/i18n'
import { formatTimeInAppTimeZone } from '@/utils/appDateTime'
import { logIdentity } from './entityLogData'
import { useEntityLogEntries } from './useEntityLogEntries'
import { useToast } from '@/composables/shared/useToast'

const props = defineProps({
  entry: { type: Object, required: true },
  layer: { type: Number, required: true },
  visible: { type: Boolean, required: true },
})
const emit = defineEmits(['activate', 'close'])
const { downloading, showChildren, download, isChild, visibleEntries } = useEntityLogEntries(props.entry, () => props.visible)
const element = ref(null)
const body = ref(null)
const x = ref(0)
const y = ref(0)
const width = ref(560)
const height = ref(510)
const resizeEdges = ['n', 's', 'e', 'w', 'ne', 'nw', 'se', 'sw']
const { addToast } = useToast()
let drag = null
let resize = null
let pinnedToBottom = true

const details = computed(() => props.entry.resolveDetails())
const titleKey = computed(() => details.value.alias
  ? 'ui.entity_log_window.text.title_alias' : 'ui.entity_log_window.text.title')
const title = computed(() => `${details.value.typeLabel} ${tGlobal(titleKey.value, {
  id: props.entry.id, alias: details.value.alias,
})}`)
const formatMessage = (log) => String(log.msg || '').replace(
  /__i18n:([A-Za-z0-9_.-]+?)__/g, (_, key) => tGlobal(key),
)
const formatTime = (log) => formatTimeInAppTimeZone(log.time_iso, {
  includeSeconds: true,
})
const copyId = async () => {
  try {
    await navigator.clipboard.writeText(props.entry.id)
    addToast({ title: tGlobal('ui.entity_log_window.text.id_copied'), type: 'success', size: 'small' })
  } catch {
    addToast({ title: tGlobal('ui.entity_log_window.text.id_copy_failed'), type: 'warning', size: 'small' })
  }
}
const copyLogs = async () => {
  const content = visibleEntries.value
    .map((log) => `${formatTime(log)} [${log.tag}] ${formatMessage(log)}`)
    .join('\n')
  if (!content) return

  try {
    await navigator.clipboard.writeText(content)
    addToast({ title: tGlobal('ui.entity_log_window.text.logs_copied'), type: 'success', size: 'small' })
  } catch {
    addToast({ title: tGlobal('ui.entity_log_window.text.logs_copy_failed'), type: 'warning', size: 'small' })
  }
}
const keepInViewport = () => {
  width.value = Math.min(width.value, window.innerWidth)
  height.value = Math.min(height.value, window.innerHeight)
  x.value = Math.max(0, Math.min(x.value, window.innerWidth - width.value))
  y.value = Math.max(0, Math.min(y.value, window.innerHeight - height.value))
}
const startResize = (event, edge) => {
  if (event.button !== 0) return
  event.preventDefault()
  emit('activate')
  resize = { edge, pointer: event.pointerId, clientX: event.clientX, clientY: event.clientY,
    x: x.value, y: y.value, width: width.value, height: height.value }
  event.currentTarget.setPointerCapture(event.pointerId)
}
const moveResize = (event) => {
  if (!resize || resize.pointer !== event.pointerId) return
  const dx = event.clientX - resize.clientX
  const dy = event.clientY - resize.clientY
  const minWidth = Math.min(320, resize.width)
  const minHeight = Math.min(180, resize.height)
  let left = resize.x
  let right = resize.x + resize.width
  let top = resize.y
  let bottom = resize.y + resize.height
  if (resize.edge.includes('e')) right = Math.max(left + minWidth, Math.min(window.innerWidth, right + dx))
  if (resize.edge.includes('w')) left = Math.max(0, Math.min(right - minWidth, left + dx))
  if (resize.edge.includes('s')) bottom = Math.max(top + minHeight, Math.min(window.innerHeight, bottom + dy))
  if (resize.edge.includes('n')) top = Math.max(0, Math.min(bottom - minHeight, top + dy))
  x.value = left
  y.value = top
  width.value = right - left
  height.value = bottom - top
}
const stopResize = () => { resize = null }
const startDrag = (event) => {
  if (event.button !== 0 || event.target.closest('button')) return
  drag = { pointer: event.pointerId, dx: event.clientX - x.value, dy: event.clientY - y.value }
  event.currentTarget.setPointerCapture(event.pointerId)
}
const moveDrag = (event) => {
  if (!drag || drag.pointer !== event.pointerId) return
  x.value = event.clientX - drag.dx
  y.value = event.clientY - drag.dy
  keepInViewport()
}
const stopDrag = () => { drag = null }
const handleScroll = () => {
  const target = body.value
  pinnedToBottom = target.scrollHeight - target.scrollTop - target.clientHeight < 24
}
watch(visibleEntries, async () => {
  if (!pinnedToBottom) return
  await nextTick()
  if (body.value) body.value.scrollTop = body.value.scrollHeight
}, { flush: 'post' })
onMounted(() => {
  width.value = Math.min(width.value, window.innerWidth)
  height.value = Math.min(height.value, window.innerHeight - 32)
  x.value = (window.innerWidth - (element.value?.offsetWidth || 560)) / 2 + props.layer * 24
  y.value = 100 + props.layer * 24
  keepInViewport()
  if (body.value) body.value.scrollTop = body.value.scrollHeight
  window.addEventListener('resize', keepInViewport)
})
onBeforeUnmount(() => window.removeEventListener('resize', keepInViewport))
</script>

<template>
  <section
    ref="element"
    class="entity-log-window"
    role="dialog"
    :aria-label="title"
    :style="{ left: `${x}px`, top: `${y}px`, width: `${width}px`, height: `${height}px`, zIndex: 1500 + layer }"
    @pointerdown="emit('activate')"
    @focusin="emit('activate')"
  >
    <header class="entity-log-window__header"
      @pointerdown="startDrag" @pointermove="moveDrag"
      @pointerup="stopDrag" @pointercancel="stopDrag" @lostpointercapture="stopDrag">
      <span class="entity-log-window__title" :title="title">
        <span class="entity-log-window__type">{{ details.typeLabel }}</span>
        <i18n-t :keypath="titleKey" tag="span" class="entity-log-window__identity" scope="global">
          <template #alias>{{ details.alias }}</template>
          <template #id><button type="button" class="entity-log-window__id"
            :class="{ 'entity-log-window__id--muted': details.alias }"
            :title="$t('ui.entity_log_window.tooltip.copy_id')"
            :aria-label="$t('ui.entity_log_window.tooltip.copy_id')"
            @click.stop="copyId">{{ entry.id }}</button></template>
        </i18n-t>
      </span>
      <div class="entity-log-window__actions">
        <button type="button" :disabled="!visibleEntries.length"
          :title="$t('ui.entity_log_window.tooltip.copy_logs')"
          :aria-label="$t('ui.entity_log_window.tooltip.copy_logs')"
          @click="copyLogs">
          <CopyIcon />
        </button>
        <button type="button" :disabled="downloading" :aria-busy="downloading"
          :title="$t('ui.entity_log_window.tooltip.download')" :aria-label="$t('ui.entity_log_window.tooltip.download')"
          @click="download">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M3 12.3v7a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
            <polyline points="7.9 12.3 12 16.3 16.1 12.3" />
            <line x1="12" y1="2.7" x2="12" y2="14.2" />
          </svg>
        </button>
        <button v-if="entry.kind === 'plan'" type="button" :class="{ 'is-active': showChildren }"
          :aria-pressed="showChildren"
          :title="$t(showChildren ? 'ui.entity_log_window.tooltip.hide_children' : 'ui.entity_log_window.tooltip.show_children')"
          :aria-label="$t(showChildren ? 'ui.entity_log_window.tooltip.hide_children' : 'ui.entity_log_window.tooltip.show_children')"
          @click="showChildren = !showChildren">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z" />
            <circle cx="12" cy="12" r="3" />
            <path v-if="!showChildren" d="m3 3 18 18" />
          </svg>
        </button>
        <button type="button" :title="$t('ui.entity_log_window.tooltip.close')" :aria-label="$t('ui.entity_log_window.tooltip.close')" @click="emit('close')">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M6 18 18 6M6 6l12 12" />
          </svg>
        </button>
      </div>
    </header>
    <div ref="body" class="entity-log-window__body log-scrollbar" @scroll="handleScroll">
      <div v-for="log in visibleEntries" :key="logIdentity(log)" class="entity-log-window__line"
        :class="{ 'is-child': isChild(log) }">
        <span class="entity-log-window__meta"><span class="entity-log-window__time">{{ formatTime(log) }}</span>[{{ log.tag }}]</span>
        <span>{{ formatMessage(log) }}</span>
      </div>
      <div v-if="!visibleEntries.length" class="entity-log-window__empty">{{ $t('ui.entity_log_window.text.empty') }}</div>
    </div>
    <div v-for="edge in resizeEdges" :key="edge" class="entity-log-window__resize"
      :class="`entity-log-window__resize--${edge}`" aria-hidden="true"
      @pointerdown.stop="startResize($event, edge)" @pointermove="moveResize"
      @pointerup="stopResize" @pointercancel="stopResize" @lostpointercapture="stopResize" />
  </section>
</template>

<style scoped src="./entityLogWindow.css"></style>
