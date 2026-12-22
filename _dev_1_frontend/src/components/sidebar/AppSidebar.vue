<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  SIDEBAR_DISPLAY_POSITION_DEFAULT,
  SIDEBAR_DISPLAY_STYLE_DEFAULT,
  SIDEBAR_DISPLAY_STYLES,
  SIDEBAR_LAYOUT_MODES,
} from '@/constants/app/sidebarNavigation'
import SidebarToggleButton from '@/components/sidebar/SidebarToggleButton.vue'
import {
  createLooseVerticalDragWindowController,
  resolveLooseVerticalDropTarget,
} from '@/composables/shared/useLooseVerticalDragDrop'

const props = defineProps({
  layoutMode: {
    type: String,
    required: true,
  },
  displayPosition: {
    type: String,
    default: SIDEBAR_DISPLAY_POSITION_DEFAULT,
  },
  displayStyle: {
    type: String,
    default: SIDEBAR_DISPLAY_STYLE_DEFAULT,
  },
  topItems: {
    type: Array,
    required: true,
  },
  bottomItems: {
    type: Array,
    required: true,
  },
  activeNavId: {
    type: String,
    required: true,
  },
})

const emit = defineEmits(['select', 'reorder', 'reorder-bottom', 'toggle'])

const { t } = useI18n()

const draggedItemId = ref('')
const dragOverItemId = ref('')
const dragOverPlacement = ref('before')
const draggedSection = ref('')
const topSectionRef = ref(null)
const bottomSectionRef = ref(null)

let dragGhostEl = null
const sidebarDragWindowController = createLooseVerticalDragWindowController({
  isActive: () => Boolean(draggedItemId.value),
  onDragOver: handleWindowDragOver,
  onDrop: handleWindowDrop,
  onDragEnd: () => clearDragState(),
})

const isExpanded = computed(() => props.layoutMode === SIDEBAR_LAYOUT_MODES.EXPANDED)
const isCollapsed = computed(() => props.layoutMode === SIDEBAR_LAYOUT_MODES.COLLAPSED)
const showExpandedLabels = computed(() => isExpanded.value)

const clearDragGhost = () => {
  if (!dragGhostEl) return
  dragGhostEl.remove()
  dragGhostEl = null
}

const clearDragState = () => {
  draggedItemId.value = ''
  draggedSection.value = ''
  dragOverItemId.value = ''
  dragOverPlacement.value = 'before'
  sidebarDragWindowController.stop()
  clearDragGhost()
}

const createDragGhost = (sourceEl) => {
  clearDragGhost()

  const rect = sourceEl.getBoundingClientRect()
  const ghost = sourceEl.cloneNode(true)
  ghost.classList.add('app-sidebar-drag-ghost')
  ghost.style.position = 'fixed'
  ghost.style.top = '-9999px'
  ghost.style.left = '-9999px'
  ghost.style.width = `${Math.round(rect.width)}px`
  ghost.style.height = `${Math.round(rect.height)}px`
  ghost.style.pointerEvents = 'none'
  ghost.style.zIndex = '99999'

  document.body.appendChild(ghost)
  dragGhostEl = ghost

  return { ghost, rect }
}

const handleDragStart = (event, itemId, section) => {
  draggedItemId.value = itemId
  draggedSection.value = section
  sidebarDragWindowController.start()

  const sourceEl = event.currentTarget

  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.dropEffect = 'move'
    event.dataTransfer.setData('text/plain', itemId)

    if (sourceEl instanceof HTMLElement) {
      const { ghost, rect } = createDragGhost(sourceEl)
      event.dataTransfer.setDragImage(ghost, rect.width / 2, rect.height / 2)
    }
  }
}

const handleDragOver = (event, targetId, section) => {
  if (draggedSection.value !== section) {
    dragOverItemId.value = ''
    return
  }

  if (!draggedItemId.value || draggedItemId.value === targetId) {
    dragOverItemId.value = ''
    return
  }

  event.preventDefault()
  if (event.dataTransfer) {
    event.dataTransfer.dropEffect = 'move'
  }

  updateDropTarget(event.clientY, section, targetId)
}

const handleDrop = (event, targetId = dragOverItemId.value) => {
  event.preventDefault()
  if (draggedSection.value !== 'top') {
    clearDragState()
    return
  }

  const draggedId = draggedItemId.value || event.dataTransfer?.getData('text/plain')
  const placement = dragOverPlacement.value || 'before'

  if (draggedId && draggedId !== targetId) {
    emit('reorder', { draggedId, targetId, placement })
  }

  clearDragState()
}

const handleBottomDrop = (event, targetId = dragOverItemId.value) => {
  event.preventDefault()
  if (draggedSection.value !== 'bottom') {
    clearDragState()
    return
  }

  const draggedId = draggedItemId.value || event.dataTransfer?.getData('text/plain')
  const placement = dragOverPlacement.value || 'before'

  if (draggedId && draggedId !== targetId) {
    emit('reorder-bottom', { draggedId, targetId, placement })
  }

  clearDragState()
}

const sectionItems = (section) => (section === 'bottom' ? props.bottomItems : props.topItems)

const sectionElement = (section) => (section === 'bottom' ? bottomSectionRef.value : topSectionRef.value)

const resolveDropTarget = (clientY, section = draggedSection.value) => {
  const validIds = new Set(sectionItems(section).map((item) => String(item?.id || '').trim()).filter(Boolean))
  return resolveLooseVerticalDropTarget({
    containerEl: sectionElement(section),
    itemSelector: '[data-sidebar-item-id]',
    sourceId: draggedItemId.value,
    clientY,
    getItemId: (element) => element?.dataset?.sidebarItemId,
    allowItem: ({ targetId }) => validIds.has(targetId),
  })
}

const updateDropTarget = (clientY, section = draggedSection.value, fallbackTargetId = '') => {
  if (!draggedItemId.value || draggedSection.value !== section) return false
  const match = resolveDropTarget(clientY, section)
  if (match) {
    dragOverItemId.value = match.targetId
    dragOverPlacement.value = match.placement
    return true
  }
  const fallbackId = String(fallbackTargetId || '').trim()
  if (fallbackId && fallbackId !== draggedItemId.value) {
    dragOverItemId.value = fallbackId
    return true
  }
  return Boolean(dragOverItemId.value)
}

function handleWindowDragOver(event) {
  return updateDropTarget(Number(event?.clientY), draggedSection.value)
}

function handleWindowDrop(event) {
  if (!dragOverItemId.value) updateDropTarget(Number(event?.clientY), draggedSection.value)
  if (!dragOverItemId.value) return false
  if (draggedSection.value === 'bottom') {
    handleBottomDrop(event, dragOverItemId.value)
    return true
  }
  handleDrop(event, dragOverItemId.value)
  return true
}

const handleDragEnd = () => {
  clearDragState()
}

onBeforeUnmount(() => {
  clearDragState()
})

const resolveItemActive = (item) => {
  if (item.actionKey) return false
  return item.id === props.activeNavId
}
</script>

<template>
  <aside
    class="app-sidebar"
    :class="[
      `is-${layoutMode}`,
      `is-position-${displayPosition}`,
      `is-style-${displayStyle}`,
    ]"
  >
    <SidebarToggleButton
      class="app-sidebar__toggle"
      :mode="layoutMode"
      :show-label="showExpandedLabels"
      label="ui.app.text.sidebar_menu"
      @toggle="emit('toggle')"
    />

    <Transition name="sidebar-surface">
      <div
        v-if="!isCollapsed"
        class="app-sidebar__surface"
        :class="{
          'liquid-glass': displayStyle === SIDEBAR_DISPLAY_STYLES.LIQUID_GLASS,
          'surface-rim-shadow': displayPosition === 'left',
        }"
      >
        <div
          ref="topSectionRef"
          class="app-sidebar__section app-sidebar__section--top"
        >
          <button
            v-for="(item, index) in topItems"
            :key="item.id"
            :data-sidebar-item-id="item.id"
            class="app-sidebar__item"
            :class="{
              'is-active': resolveItemActive(item),
              'is-dragging': draggedItemId === item.id,
              'has-drop-indicator-before':
                dragOverItemId === item.id &&
                dragOverPlacement === 'before' &&
                draggedItemId !== item.id,
              'has-drop-indicator-after':
                dragOverItemId === item.id &&
                dragOverPlacement === 'after' &&
                draggedItemId !== item.id,
            }"
            type="button"
            :title="t(item.labelKey)"
            draggable="true"
            @click="emit('select', item.id)"
            @dragstart="handleDragStart($event, item.id, 'top')"
            @dragover="handleDragOver($event, item.id, 'top')"
            @drop="handleDrop($event, item.id)"
            @dragend="handleDragEnd"
          >
            <component :is="item.icon" class="app-sidebar__icon" />
            <Transition name="sidebar-label">
              <span
                v-if="showExpandedLabels"
                class="app-sidebar__label"
                :style="{ '--sidebar-label-delay': `${40 + index * 18}ms` }"
                >{{ t(item.labelKey) }}</span
              >
            </Transition>
          </button>
        </div>

        <div
          ref="bottomSectionRef"
          class="app-sidebar__section app-sidebar__section--bottom"
        >
          <button
            v-for="(item, index) in bottomItems"
            :key="item.id"
            :data-sidebar-item-id="item.id"
            class="app-sidebar__item"
            :class="{
              'is-active': resolveItemActive(item),
              'is-dragging': draggedItemId === item.id,
              'has-drop-indicator-before':
                dragOverItemId === item.id &&
                dragOverPlacement === 'before' &&
                draggedItemId !== item.id,
              'has-drop-indicator-after':
                dragOverItemId === item.id &&
                dragOverPlacement === 'after' &&
                draggedItemId !== item.id,
            }"
            type="button"
            :title="t(item.labelKey)"
            draggable="true"
            @click="emit('select', item.id)"
            @dragstart="handleDragStart($event, item.id, 'bottom')"
            @dragover="handleDragOver($event, item.id, 'bottom')"
            @drop="handleBottomDrop($event, item.id)"
            @dragend="handleDragEnd"
          >
            <component :is="item.icon" class="app-sidebar__icon" />
            <Transition name="sidebar-label">
              <span
                v-if="showExpandedLabels"
                class="app-sidebar__label"
                :style="{ '--sidebar-label-delay': `${40 + (topItems.length + index) * 18}ms` }"
                >{{ t(item.labelKey) }}</span
              >
            </Transition>
          </button>
        </div>
      </div>
    </Transition>
  </aside>
</template>

<style scoped>
.app-sidebar {
  position: fixed;
  top: 20px;
  left: var(--app-sidebar-left-inset);
  bottom: calc(16px + var(--app-shell-bottom-bar-height, 0px));
  height: auto;
  z-index: 3900;
  overflow: hidden;
  transition:
    width 0.28s ease,
    height 0.3s cubic-bezier(0.22, 1, 0.36, 1),
    transform 0.28s ease,
    opacity 0.2s ease;
}

:is(.is-desktop-client, .is-tablet-desktop-layout) .app-sidebar {
  position: absolute;
}

.app-sidebar.is-position-right {
  left: auto;
  right: 12px;
}

.app-sidebar.is-position-left {
  interpolate-size: allow-keywords;
}

.app-sidebar.is-collapsed {
  width: var(--app-sidebar-compact-width);
  bottom: auto;
  height: 48px;
}

.app-sidebar.is-expanded {
  width: 150px;
}

.app-sidebar.is-expanded.is-position-left {
  width: max-content;
  min-width: var(--app-sidebar-expanded-min-width);
  max-width: calc(
    (100% - var(--layout-main-width)) / 2 + var(--layout-main-side-padding) -
    var(--app-sidebar-left-inset) - var(--layout-main-gap) - var(--app-sidebar-page-menu-space, 0px)
  );
}

.app-sidebar.is-compact {
  width: var(--app-sidebar-compact-width);
}

.app-sidebar__toggle {
  position: absolute;
  top: 0;
  left: 0;
  z-index: 2;
}

.app-sidebar.is-position-right .app-sidebar__toggle {
  left: auto;
  right: 0;
}

.app-sidebar.is-style-liquid-glass,
.app-sidebar.is-position-left:is(.is-expanded, .is-compact) {
  overflow: visible;
}

.app-sidebar__surface {
  position: relative;
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 48px 0 0px;
  gap: 8px;
  border-radius: 8px;
  overflow: hidden;
}

.app-sidebar__surface:not(.liquid-glass) {
  border: 1px solid var(--border-color);
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.02), transparent), var(--bg-card);
}

.app-sidebar__surface:not(.liquid-glass, .surface-rim-shadow) {
  box-shadow: var(--shadow-card);
}

.app-sidebar.is-style-liquid-glass .app-sidebar__section {
  position: relative;
  z-index: 1;
}

.app-sidebar__section {
  display: flex;
  flex-direction: column;
  gap: 0;
}

.app-sidebar__section--top {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding-right: 0;
}

.app-sidebar__section--bottom {
  padding-top: 0;
  padding-bottom: 2px;
  border-top: none;
}

.app-sidebar__item {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 12px;
  width: 100%;
  min-height: 48px;
  padding: 0 12px;
  border: none;
  border-radius: 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  overflow: hidden;
  transition:
    color 0.2s ease,
    transform 0.2s ease;
}

.is-expanded.is-position-left .app-sidebar__item {
  width: auto;
}

.app-sidebar__item::before {
  content: '';
  position: absolute;
  top: 50%;
  left: 0;
  width: 1px;
  height: 40px;
  border-radius: 999px;
  background: transparent;
  opacity: 0;
  transform: translateY(-50%);
  transition:
    opacity 0.2s ease,
    background-color 0.2s ease;
}

.app-sidebar__item::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  height: 2px;
  border-radius: 0;
  background: transparent;
  opacity: 0;
}

.is-compact .app-sidebar__item {
  justify-content: flex-start;
  padding: 0 12px;
}

.app-sidebar__item:hover {
  color: var(--text-primary);
}

.app-sidebar__item.is-active {
  color: var(--text-primary);
}

.app-sidebar__item.is-active::before {
  background: var(--accent-gold);
  opacity: 1;
}

.app-sidebar.is-position-right .app-sidebar__item::before {
  left: auto;
  right: 0;
}

.app-sidebar__item.is-dragging {
  opacity: 0.28;
}

.app-sidebar__item.has-drop-indicator-before::after,
.app-sidebar__item.has-drop-indicator-after::after {
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
  opacity: 1;
}

.app-sidebar__item.has-drop-indicator-before::after {
  top: -1px;
}

.app-sidebar__item.has-drop-indicator-after::after {
  bottom: -1px;
}

.app-sidebar__icon {
  flex: 0 0 auto;
  width: 24px;
  height: 24px;
}

.app-sidebar__label {
  font-size: 12px;
  font-weight: 600;
  line-height: 1.2;
  text-align: left;
  display: block;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: clip;
}

.is-expanded.is-position-left .app-sidebar__label {
  text-overflow: ellipsis;
}

.sidebar-label-enter-active {
  transition:
    opacity 0.22s ease,
    transform 0.28s cubic-bezier(0.22, 1, 0.36, 1),
    filter 0.28s ease;
  transition-delay: var(--sidebar-label-delay, 0ms);
}

.sidebar-label-leave-active {
  transition:
    opacity 0.12s ease,
    transform 0.12s ease,
    filter 0.12s ease;
}

.sidebar-label-enter-from,
.sidebar-label-leave-to {
  opacity: 0;
  transform: translateX(-7px);
  filter: blur(6px);
}

.sidebar-label-enter-to,
.sidebar-label-leave-from {
  opacity: 1;
  transform: translateX(0);
  filter: blur(0);
}

.sidebar-surface-enter-active,
.sidebar-surface-leave-active {
  transition:
    opacity 0.22s ease,
    transform 0.32s cubic-bezier(0.22, 1, 0.36, 1),
    filter 0.32s ease;
  transform-origin: top;
}

.sidebar-surface-enter-active .app-sidebar__section--top,
.sidebar-surface-leave-active .app-sidebar__section--top {
  overflow-y: hidden;
}

.sidebar-surface-enter-from,
.sidebar-surface-leave-to {
  opacity: 0;
  transform: scaleY(0.92);
  filter: blur(10px);
}

.sidebar-surface-enter-to,
.sidebar-surface-leave-from {
  opacity: 1;
  transform: scaleY(1);
  filter: blur(0);
}

:global(.app-sidebar-drag-ghost) {
  border: 1px solid var(--border-color);
  border-radius: 12px;
  background: var(--bg-card);
  color: var(--text-primary);
  box-shadow: 0 16px 28px rgba(0, 0, 0, 0.32);
  opacity: 0.96;
}

:global(.app-sidebar-drag-ghost::before),
:global(.app-sidebar-drag-ghost::after) {
  display: none;
}

@media (max-width: 900px) {
  .app-sidebar {
    top: 20px;
    bottom: calc(12px + var(--app-shell-bottom-bar-height, 0px));
  }

  .app-sidebar.is-expanded.is-position-right {
    width: min(172px, calc(100vw - 24px));
  }
}

@media (max-width: 720px) {
  .app-sidebar {
    display: none;
  }
}
</style>
