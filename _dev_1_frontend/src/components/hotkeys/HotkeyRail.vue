<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import HotkeyConfigModal from './HotkeyConfigModal.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import { useHotkeys } from './useHotkeys'
import { hotkeyInitials, readHotkey } from './hotkeyRules'
import { systemPowerState } from '@/composables/app/systemPowerState'

const props = defineProps({ navigate: { type: Function, required: true } })
const emit = defineEmits(['configure-task'])
const {
  settings,
  items,
  ready,
  busy,
  deletingId,
  togglingIds,
  error,
  modalOpen,
  draft,
  configuringTask,
  recording,
  cooldowns,
  load,
  open,
  remove,
  reorder,
  toggleEnabled,
  execute,
  resetDraft,
} = useHotkeys()
const collapsed = ref(false)
const clock = ref(Date.now())
const context = ref(null)
const contextItem = computed(() => items.value.find((item) => item.id === context.value?.item.id))
const moving = ref(null)
const cursor = ref({ x: 0, y: 0 })
const insertion = ref(0)
const rail = ref(null)
const indicatorY = ref(0)
let timer = null
let pressTimer = null
let pressed = null
let suppressClick = false
const visibleItems = computed(() =>
  items.value.filter((item) => settings.value.functions.includes(item.type)),
)
const movableItems = computed(() =>
  visibleItems.value.filter((item) => item.id !== moving.value?.id),
)
const cooldownStyle = (item) => {
  const value = cooldowns.value[item.id]
  const remaining = Math.max(0, (value?.until || 0) - clock.value)
  return {
    '--cooldown-angle': `${value?.duration ? Math.max(0, 1 - remaining / value.duration) * 360 : 360}deg`,
  }
}
const isCooling = (item) => cooldowns.value[item.id]?.until > clock.value
const trigger = (item, immediate = false) => {
  if (suppressClick || moving.value) {
    suppressClick = false
    return
  }
  void execute(item, { immediate, navigate: props.navigate })
}
const executeContextItem = () => {
  const item = contextItem.value
  context.value = null
  trigger(item, true)
}
const editContextItem = () => {
  const item = contextItem.value
  context.value = null
  open(item)
}
const deleteContextItem = async () => {
  const item = context.value.item
  if (await remove(item)) context.value = null
}
const showContext = (event, item) => {
  event.preventDefault()
  if (moving.value) {
    cancelMove()
    return
  }
  if (busy.value || draft.value) return
  context.value = {
    item,
    x: Math.max(8, Math.min(event.clientX, window.innerWidth - 150)),
    y: Math.max(8, Math.min(event.clientY, window.innerHeight - 205)),
  }
}
const locateInsertion = () => {
  const buttons = [...(rail.value?.querySelectorAll('[data-hotkey-id]') || [])].filter(
    (element) => element.dataset.hotkeyId !== moving.value?.id,
  )
  const rects = buttons.map((element) => element.getBoundingClientRect())
  let index = rects.findIndex((rect) => cursor.value.y < rect.top + rect.height / 2)
  if (index < 0) index = rects.length
  insertion.value = index
  indicatorY.value =
    rects[index]?.top - 5 ||
    (rects.at(-1)?.bottom || rail.value?.getBoundingClientRect().top || 0) + 5
}
const startMove = async (item, mode, event) => {
  if (busy.value || draft.value) return
  cursor.value = { x: event.clientX, y: event.clientY }
  moving.value = { ...item, mode }
  suppressClick = true
  context.value = null
  await nextTick()
  locateInsertion()
}
const cancelMove = () => {
  moving.value = null
  pressed = null
  clearTimeout(pressTimer)
}
const finishMove = async () => {
  const item = moving.value
  if (!item) return
  const list = items.value.filter((row) => row.id !== item.id)
  const before = movableItems.value[insertion.value]
  const after = movableItems.value.at(-1)
  const index = before
    ? list.findIndex((row) => row.id === before.id)
    : after
      ? list.findIndex((row) => row.id === after.id) + 1
      : list.length
  list.splice(
    index,
    0,
    items.value.find((row) => row.id === item.id),
  )
  cancelMove()
  await reorder(list.map((row) => row.id))
}
const pointerDown = (event, item) => {
  if (event.button !== 0 || moving.value) return
  event.preventDefault()
  suppressClick = false
  pressed = { item, x: event.clientX, y: event.clientY }
  pressTimer = setTimeout(() => {
    if (pressed) void startMove(item, 'drag', event)
  }, 220)
}
const pointerMove = (event) => {
  if (!moving.value) return
  cursor.value = { x: event.clientX, y: event.clientY }
  locateInsertion()
}
const pointerUp = (event) => {
  clearTimeout(pressTimer)
  pressed = null
  if (event.button === 0 && moving.value?.mode === 'drag') void finishMove()
}
const globalPointerDown = (event) => {
  if (document.querySelector('dialog:modal')) return
  if (moving.value?.mode === 'attached' && event.button === 0) {
    event.preventDefault()
    event.stopImmediatePropagation()
    suppressClick = true
    void finishMove()
  }
  if (!event.target.closest('.hotkey-context') && !deletingId.value) context.value = null
}
const globalContext = (event) => {
  if (!moving.value || document.querySelector('dialog:modal')) return
  event.preventDefault()
  event.stopImmediatePropagation()
  cancelMove()
}
const keydown = (event) => {
  if (document.querySelector('dialog:modal')) return
  if (event.key === 'Escape') {
    if (!deletingId.value) context.value = null
    cancelMove()
    return
  }
  if (
    recording.value ||
    event.repeat ||
    event.isComposing ||
    document.visibilityState !== 'visible'
  )
    return
  const key = readHotkey(event)
  if (!key) return
  const item = visibleItems.value.find((row) => row.hotkey === key)
  if (!item || !settings.value.enabled || draft.value || configuringTask.value || moving.value)
    return
  event.preventDefault()
  event.stopImmediatePropagation()
  suppressClick = false
  trigger(item)
}
const reset = () => {
  cancelMove()
  context.value = null
  collapsed.value = false
  resetDraft()
}
watch(
  [() => settings.value.enabled, systemPowerState],
  ([enabled, power]) => {
    if (enabled && power === 'on') void load().catch(() => {})
    if (!enabled) reset()
  },
  { immediate: true },
)
onMounted(() => {
  timer = setInterval(() => {
    clock.value = Date.now()
  }, 40)
  window.addEventListener('keydown', keydown, true)
  window.addEventListener('pointermove', pointerMove)
  window.addEventListener('pointerup', pointerUp)
  window.addEventListener('pointercancel', cancelMove)
  window.addEventListener('pointerdown', globalPointerDown, true)
  window.addEventListener('contextmenu', globalContext, true)
  window.addEventListener('blur', cancelMove)
  window.addEventListener('trade-hotkey-reset', reset)
})
onBeforeUnmount(() => {
  clearInterval(timer)
  cancelMove()
  window.removeEventListener('keydown', keydown, true)
  window.removeEventListener('pointermove', pointerMove)
  window.removeEventListener('pointerup', pointerUp)
  window.removeEventListener('pointercancel', cancelMove)
  window.removeEventListener('pointerdown', globalPointerDown, true)
  window.removeEventListener('contextmenu', globalContext, true)
  window.removeEventListener('blur', cancelMove)
  window.removeEventListener('trade-hotkey-reset', reset)
})
</script>

<template>
  <Teleport to="body">
    <div
      v-if="settings.enabled && !configuringTask"
      class="hotkey-rail-host"
      :class="[`mode-${settings.display}`, { 'is-collapsed': collapsed, 'is-moving': moving }]"
    >
      <button
        v-if="settings.display === 'manual'"
        type="button"
        class="hotkey-pin"
        :aria-label="$t('ui.hotkeys.collapse')"
        @click="collapsed = true"
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <g transform="rotate(45 12 12)">
            <path d="M16 3H8v2h1v6l-2 2v2h10v-2l-2-2V5h1V3z" />
            <path d="M12 15v7" />
          </g>
        </svg>
      </button>
      <div ref="rail" class="hotkey-rail">
        <FloatingTooltip
          v-for="item in visibleItems"
          :key="item.id"
          placement="left"
          align="center"
          trigger-class="hotkey-rail-item"
          tooltip-class="app-shell-bottom-floating-tooltip app-shell-restart-floating-tooltip hotkey-button-tooltip"
          :disabled="!!moving || !!context || !!draft"
        >
          <button
            :data-hotkey-id="item.id"
            type="button"
            class="icon-circle-btn hotkey-button"
            :class="{
              'is-disabled': !item.enabled,
              'is-cooling': isCooling(item),
              'is-drag-source': moving?.id === item.id,
            }"
            :style="cooldownStyle(item)"
            :aria-label="item.name"
            @pointerdown="pointerDown($event, item)"
            @click="trigger(item)"
            @contextmenu="showContext($event, item)"
          >
            <span class="hotkey-picture"
              ><img v-if="item.image" :src="item.image" alt="" draggable="false" /><span v-else>{{
                hotkeyInitials(item.name)
              }}</span></span
            >
            <span v-if="isCooling(item)" class="hotkey-picture hotkey-recovery" aria-hidden="true"
              ><img v-if="item.image" :src="item.image" alt="" draggable="false" /><span v-else>{{
                hotkeyInitials(item.name)
              }}</span></span
            >
          </button>
          <template #content>
            <div>{{ $t('ui.hotkeys.tooltip_name', { name: item.name }) }}</div>
            <div>{{ $t('ui.hotkeys.tooltip_id', { id: item.id }) }}</div>
          </template>
        </FloatingTooltip>
      </div>
      <button
        type="button"
        class="icon-circle-btn hotkey-add"
        :disabled="!ready || busy || !settings.functions.length"
        :aria-label="$t('ui.hotkeys.add')"
        @click="open()"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M12 5v14M5 12h14" />
        </svg>
      </button>
      <FloatingTooltip
        v-if="error"
        trigger-tag="button"
        trigger-class="hotkey-retry"
        placement="left"
        tooltip-class="app-shell-bottom-floating-tooltip app-shell-restart-floating-tooltip"
        type="button"
        :aria-label="$t('ui.hotkeys.retry_error')"
        @click="load().catch(() => {})"
      >
        <RefreshBtn inline title="" />
        <template #content>{{ $t('ui.hotkeys.retry_error') }}</template>
      </FloatingTooltip>
      <button
        v-if="settings.display === 'manual'"
        type="button"
        class="hotkey-expand"
        :aria-label="$t('ui.hotkeys.expand')"
        @click="collapsed = false"
      >
        <svg viewBox="0 0 12 20" fill="currentColor"><path d="M9 3 2 10l7 7z" /></svg>
      </button>
    </div>
  </Teleport>
  <Teleport to="body">
    <div
      v-if="context"
      class="app-context-menu hotkey-context"
      :style="{ left: `${context.x}px`, top: `${context.y}px` }"
      role="menu"
    >
      <button
        type="button"
        class="app-context-menu__item"
        role="menuitem"
        :disabled="busy"
        @click="executeContextItem"
      >
        {{ $t('ui.hotkeys.execute_now') }}
      </button>
      <button
        v-if="contextItem"
        type="button"
        class="app-context-menu__item"
        role="menuitem"
        :disabled="togglingIds.includes(contextItem.id)"
        :aria-busy="togglingIds.includes(contextItem.id)"
        @click="toggleEnabled(contextItem)"
      >
        {{ $t(contextItem.enabled ? 'ui.hotkeys.state_on' : 'ui.hotkeys.state_off') }}
      </button>
      <button
        type="button"
        class="app-context-menu__item"
        role="menuitem"
        :disabled="busy"
        @click="editContextItem"
      >
        {{ $t('ui.hotkeys.edit') }}
      </button>
      <button
        type="button"
        class="app-context-menu__item"
        role="menuitem"
        :disabled="busy"
        @click="startMove(context.item, 'attached', $event)"
      >
        {{ $t('ui.hotkeys.move') }}
      </button>
      <button
        type="button"
        class="app-context-menu__item is-danger"
        role="menuitem"
        :disabled="busy"
        :aria-busy="deletingId === context.item.id"
        @click="deleteContextItem"
      >
        {{ $t('ui.hotkeys.delete') }}
      </button>
      <p v-if="error" class="hotkey-context-error" role="alert">{{ error }}</p>
    </div>
    <template v-if="moving">
      <div class="hotkey-insertion" :style="{ top: `${indicatorY}px` }"></div>
      <div
        class="icon-circle-btn hotkey-button hotkey-ghost"
        :style="{ left: `${cursor.x}px`, top: `${cursor.y}px` }"
      >
        <span class="hotkey-picture"
          ><img v-if="moving.image" :src="moving.image" alt="" /><span v-else>{{
            hotkeyInitials(moving.name)
          }}</span></span
        >
      </div>
    </template>
  </Teleport>
  <HotkeyConfigModal v-if="modalOpen" @configure-task="emit('configure-task')" />
</template>

<style scoped>
.hotkey-rail-host {
  position: fixed;
  right: 0;
  top: 50%;
  transform: translateY(-50%);
  z-index: 2147483644;
}
.hotkey-rail {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  transition: transform 0.25s ease;
  max-height: calc(100dvh - 230px);
  overflow-y: auto;
  scrollbar-width: none;
}
.hotkey-rail button {
  flex-shrink: 0;
}
.hotkey-rail-item {
  display: flex;
  flex-shrink: 0;
}
:global(body .floating-tooltip.hotkey-button-tooltip) {
  max-width: min(320px, calc(100vw - 24px));
  overflow-wrap: anywhere;
}
.hotkey-pin {
  position: absolute;
  top: -23px;
  right: 18.5px;
  display: grid;
  place-items: center;
  width: 15px;
  height: 15px;
  padding: 0;
  margin: 0;
  border: none;
  background: transparent;
  color: var(--text-primary);
  filter: drop-shadow(0 0 2px color-mix(in srgb, var(--text-primary) 40%, transparent));
  cursor: pointer;
  transition:
    transform 0.25s ease,
    opacity 0.25s ease;
}
.hotkey-pin svg {
  width: 13px;
  height: 13px;
  transition: transform 0.2s ease;
}
.hotkey-pin:hover svg {
  transform: scale(1.1);
}
.hotkey-add {
  position: absolute;
  right: 10px;
  top: calc(100% + 2px);
  border-style: dashed;
  border-radius: 50%;
  transition: transform 0.25s ease;
}
.mode-hover:not(:hover):not(:focus-within):not(.is-moving) .hotkey-add {
  transform: translateX(31px);
}
.mode-manual.is-collapsed .hotkey-add {
  transform: translateX(60px);
  pointer-events: none;
}
.mode-manual.is-collapsed .hotkey-pin {
  transform: translateX(60px);
  opacity: 0;
  pointer-events: none;
}
.hotkey-button {
  position: relative;
  padding: 4px;
  overflow: hidden;
  user-select: none;
  touch-action: none;
}
.hotkey-button::after {
  content: '';
  position: absolute;
  inset: 2px;
  border: 3.2px solid var(--accent-gold);
  border-radius: 50%;
  pointer-events: none;
}
.hotkey-picture {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  display: grid;
  place-items: center;
  overflow: hidden;
  font-size: 12px;
  color: var(--text-primary);
}
.hotkey-picture img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.hotkey-button.is-disabled .hotkey-picture {
  filter: grayscale(1);
  opacity: 0.4;
}
.hotkey-button.is-disabled::after {
  border-color: var(--text-tertiary);
}
.hotkey-button.is-cooling .hotkey-picture {
  filter: grayscale(1);
  opacity: 0.4;
}
.hotkey-button.is-cooling::after {
  border-color: var(--text-tertiary);
}
.hotkey-button.is-cooling::before {
  content: '';
  position: absolute;
  inset: 2px;
  border: 3.2px solid var(--accent-gold);
  border-radius: 50%;
  mask-image: conic-gradient(
    #000 0deg var(--cooldown-angle),
    transparent var(--cooldown-angle) 360deg
  );
  z-index: 1;
  pointer-events: none;
}
.hotkey-button.is-cooling .hotkey-recovery {
  filter: none;
  opacity: 1;
  mask-image: conic-gradient(
    #000 0deg var(--cooldown-angle),
    transparent var(--cooldown-angle) 360deg
  );
}
.mode-hover:not(:hover):not(:focus-within):not(.is-moving) .hotkey-rail {
  transform: translateX(calc(100% - 21px));
}
.mode-manual.is-collapsed .hotkey-rail {
  transform: translateX(110%);
  pointer-events: none;
}
.hotkey-expand {
  position: absolute;
  right: 0;
  top: 50%;
  width: 14px;
  height: 54px;
  transform: translate(110%, -50%);
  transition: transform 0.25s ease;
  border: 1px solid var(--border-color);
  border-right: 0;
  border-radius: 7px 0 0 7px;
  background: var(--bg-card);
  color: var(--text-secondary);
  cursor: pointer;
  padding: 2px;
  margin: 0;
}
.mode-manual.is-collapsed .hotkey-expand {
  transform: translate(0, -50%);
}
.hotkey-expand svg {
  width: 10px;
  height: 20px;
}
.hotkey-context {
  z-index: 2147483645;
  min-width: 140px;
}
.hotkey-context-error {
  max-width: 180px;
  padding: 4px 10px;
  font-size: 11px;
  color: var(--accent-red);
}
.hotkey-ghost {
  position: fixed;
  transform: translate(-50%, -50%);
  z-index: 2147483647;
  pointer-events: none;
}
.hotkey-insertion {
  position: fixed;
  right: 5px;
  width: 45px;
  height: 1px;
  background: #fff;
  z-index: 2147483646;
  pointer-events: none;
}
.is-drag-source {
  opacity: 0.25;
}
:global([data-theme='light']) .hotkey-insertion {
  background: #333;
}
.hotkey-retry {
  --hotkey-retry-color: #ff2038;
  position: absolute;
  right: 10px;
  /* 加号底部到刷新图标的间距为 18px，约为最初的三倍。 */
  top: calc(100% + 52px);
  display: grid;
  place-items: center;
  width: 32px;
  height: 14px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--hotkey-retry-color);
  cursor: pointer;
}
.hotkey-retry :deep(.refresh-btn),
.hotkey-retry :deep(.refresh-btn:hover) {
  color: var(--hotkey-retry-color);
}
.hotkey-retry :deep(svg) {
  width: 12px;
  height: 12px;
  filter:
    drop-shadow(0 0 2px color-mix(in srgb, var(--hotkey-retry-color) 80%, transparent))
    drop-shadow(0 0 5px color-mix(in srgb, var(--hotkey-retry-color) 50%, transparent));
}
:global([data-theme='light']) .hotkey-retry {
  --hotkey-retry-color: #e60026;
}
</style>
