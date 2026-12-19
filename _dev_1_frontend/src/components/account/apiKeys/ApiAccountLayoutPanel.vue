<script setup>
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { tGlobal } from '@/i18n'
import AppContextMenu from '@/components/shared/AppContextMenu.vue'

const props = defineProps({
  rows: { type: Array, default: () => [] },
  accounts: { type: Array, default: () => [] },
  selectedAccountId: { type: String, default: '' },
})

const emit = defineEmits([
  'add-row',
  'delete-row',
  'select-account',
  'move-account',
  'update-trading-panel-visibility',
])

const draggingAccountId = ref('')
const dropPreview = ref({ rowId: '', index: -1, lineStartIndex: -1 })
const rowsRef = ref(null)
const accountContextMenu = ref({
  visible: false,
  x: 0,
  y: 0,
  accountId: '',
})

const accountMap = computed(() => {
  const nextMap = new Map()
  props.accounts.forEach((account) => {
    if (!account?.id) return
    nextMap.set(String(account.id), account)
  })
  return nextMap
})

const getRowAccounts = (row) =>
  (Array.isArray(row?.items) ? row.items : [])
    .map((accountId) => accountMap.value.get(String(accountId)))
    .filter(Boolean)

const resolvePreviewRenderIndex = (row) => {
  if (!draggingAccountId.value || dropPreview.value.rowId !== row?.id) return -1
  const accounts = getRowAccounts(row)
  const targetLogicalIndex = Math.max(0, Number(dropPreview.value.index) || 0)
  let nonDraggingCount = 0

  for (let renderIndex = 0; renderIndex <= accounts.length; renderIndex += 1) {
    if (nonDraggingCount >= targetLogicalIndex) return renderIndex
    const account = accounts[renderIndex]
    if (!account) break
    if (String(account.id) !== draggingAccountId.value) nonDraggingCount += 1
  }

  return accounts.length
}

const isPreviewPosition = (row, index) => resolvePreviewRenderIndex(row) === index

const contextMenuAccount = computed(
  () => props.accounts.find((account) => account?.id === accountContextMenu.value.accountId) || null,
)

const contextMenuAccountVisible = computed(
  () => contextMenuAccount.value?.tradingPanelVisible !== false,
)

const accountContextMenuItems = computed(() => [
  {
    key: 'trading-panel-visible',
    labelKey: 'ui.app.text.api_accounts_trading_panel_visible',
    suffixLabel: contextMenuAccountVisible.value ? '√' : '',
  },
])

const shouldBreakBeforePreview = (row, index) =>
  isPreviewPosition(row, index) &&
  dropPreview.value.rowId === row?.id &&
  dropPreview.value.lineStartIndex > 0 &&
  dropPreview.value.index === dropPreview.value.lineStartIndex

const clearDropPreview = () => {
  dropPreview.value = { rowId: '', index: -1, lineStartIndex: -1 }
}

const handleDragStart = (account, event) => {
  draggingAccountId.value = String(account?.id || '')
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('text/plain', draggingAccountId.value)
  addDocumentDragListeners()
}

const handleDragEnd = () => {
  draggingAccountId.value = ''
  clearDropPreview()
  removeDocumentDragListeners()
}

const closeAccountContextMenu = () => {
  accountContextMenu.value = {
    visible: false,
    x: 0,
    y: 0,
    accountId: '',
  }
}

const resolveContextMenuPosition = (event) => {
  const menuWidth = 188
  const menuHeight = 44
  const maxX = Math.max(8, window.innerWidth - menuWidth - 8)
  const maxY = Math.max(8, window.innerHeight - menuHeight - 8)
  return {
    x: Math.min(event.clientX, maxX),
    y: Math.min(event.clientY, maxY),
  }
}

const handleAccountContextMenu = (account, event) => {
  const accountId = String(account?.id || '')
  if (!accountId) return
  const { x, y } = resolveContextMenuPosition(event)
  accountContextMenu.value = {
    visible: true,
    x,
    y,
    accountId,
  }
}

const handleAccountContextMenuSelect = (item) => {
  if (!item || item.key !== 'trading-panel-visible') return
  const account = contextMenuAccount.value
  if (!account) {
    closeAccountContextMenu()
    return
  }
  emit('update-trading-panel-visibility', {
    accountId: account.accountId,
    tradingPanelVisible: !contextMenuAccountVisible.value,
  })
  closeAccountContextMenu()
}

const handleGlobalPointerDown = (event) => {
  const target = event?.target
  if (target instanceof Element && target.closest('.app-context-menu')) return
  closeAccountContextMenu()
}

const getLayoutRowElements = () => {
  if (!(rowsRef.value instanceof HTMLElement)) return []
  return Array.from(rowsRef.value.querySelectorAll('[data-account-layout-row="true"]')).filter(
    (rowEl) => rowEl instanceof HTMLElement,
  )
}

const buildVisualLines = (entries) => {
  const lines = []
  entries.forEach((entry) => {
    const previousLine = lines[lines.length - 1]
    if (!previousLine || entry.rect.top > previousLine.bottom + 1) {
      lines.push({
        entries: [entry],
        top: entry.rect.top,
        bottom: entry.rect.bottom,
        left: entry.rect.left,
        right: entry.rect.right,
      })
      return
    }

    previousLine.entries.push(entry)
    previousLine.top = Math.min(previousLine.top, entry.rect.top)
    previousLine.bottom = Math.max(previousLine.bottom, entry.rect.bottom)
    previousLine.left = Math.min(previousLine.left, entry.rect.left)
    previousLine.right = Math.max(previousLine.right, entry.rect.right)
  })
  return lines
}

const resolveVisualLineIndex = (targetRowEl, event) => {
  const rowRect = targetRowEl.getBoundingClientRect()
  const pointerX = Number(event?.clientX ?? rowRect.left)
  const pointerY = Number(event?.clientY ?? rowRect.top)
  const clampedX = Math.min(Math.max(pointerX, rowRect.left), rowRect.right)
  const chipEntries = Array.from(targetRowEl.querySelectorAll('[data-account-layout-chip="true"]'))
    .filter((chip) => chip instanceof HTMLElement)
    .map((chip, domIndex) => {
      const rect = chip.getBoundingClientRect()
      return {
        chip,
        domIndex,
        rect,
        accountId: chip.dataset.accountId || '',
        isDragging: chip.dataset.accountId === draggingAccountId.value,
        logicalIndex: -1,
      }
    })

  if (!chipEntries.length) return { index: 0, lineStartIndex: 0 }

  let nextLogicalIndex = 0
  chipEntries.forEach((entry) => {
    if (entry.isDragging) return
    entry.logicalIndex = nextLogicalIndex
    nextLogicalIndex += 1
  })

  const visualLines = buildVisualLines(chipEntries)
  let targetLine = visualLines[0]

  if (pointerY <= visualLines[0].top) {
    targetLine = visualLines[0]
  } else if (pointerY >= visualLines[visualLines.length - 1].bottom) {
    targetLine = visualLines[visualLines.length - 1]
  } else {
    let nearestDistance = Number.POSITIVE_INFINITY
    visualLines.forEach((line) => {
      const distance =
        pointerY < line.top
          ? line.top - pointerY
          : pointerY > line.bottom
            ? pointerY - line.bottom
            : 0
      if (distance < nearestDistance) {
        nearestDistance = distance
        targetLine = line
      }
    })
  }

  const lineCandidates = targetLine.entries.filter((entry) => !entry.isDragging)
  if (!lineCandidates.length) {
    const index = chipEntries
      .slice(0, targetLine.entries[0]?.domIndex ?? 0)
      .filter((entry) => !entry.isDragging).length
    return { index, lineStartIndex: index }
  }

  const lineStartIndex = lineCandidates[0].logicalIndex
  const lineLeft = Math.min(...lineCandidates.map((entry) => entry.rect.left))
  const lineRight = Math.max(...lineCandidates.map((entry) => entry.rect.right))
  if (clampedX <= lineLeft) return { index: lineCandidates[0].logicalIndex, lineStartIndex }
  if (clampedX >= lineRight) {
    return {
      index: lineCandidates[lineCandidates.length - 1].logicalIndex + 1,
      lineStartIndex,
    }
  }

  let index = lineCandidates[lineCandidates.length - 1].logicalIndex + 1
  for (let i = 0; i < lineCandidates.length; i += 1) {
    const candidate = lineCandidates[i]
    if (clampedX < candidate.rect.left + candidate.rect.width / 2) {
      index = candidate.logicalIndex
      break
    }
  }
  return { index, lineStartIndex }
}

const resolveDropTarget = (event) => {
  const rowElements = getLayoutRowElements()
  if (!rowElements.length) return null

  const pointerY = Number(event?.clientY ?? 0)
  let targetRowEl = rowElements[0]
  let nearestDistance = Number.POSITIVE_INFINITY

  rowElements.forEach((rowEl) => {
    const rowRect = rowEl.getBoundingClientRect()
    const distance =
      pointerY < rowRect.top
        ? rowRect.top - pointerY
        : pointerY > rowRect.bottom
          ? pointerY - rowRect.bottom
          : 0
    if (distance < nearestDistance) {
      nearestDistance = distance
      targetRowEl = rowEl
    }
  })

  const rowId = targetRowEl.dataset.rowId || ''
  if (!rowId) return null

  const visualTarget = resolveVisualLineIndex(targetRowEl, event)
  return { rowId, index: visualTarget.index, lineStartIndex: visualTarget.lineStartIndex }
}

const handlePanelDragOver = (event) => {
  if (!draggingAccountId.value) return
  const target = resolveDropTarget(event)
  if (!target) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  dropPreview.value = target
}

const handlePanelDrop = (event) => {
  event.preventDefault()
  const accountId = draggingAccountId.value || event.dataTransfer?.getData('text/plain')
  if (!accountId) return
  const target = resolveDropTarget(event) || dropPreview.value
  if (!target.rowId) {
    handleDragEnd()
    return
  }
  emit('move-account', {
    accountId,
    rowId: target.rowId,
    index: Math.max(0, target.index),
  })
  handleDragEnd()
}

const handleDocumentDragOver = (event) => {
  handlePanelDragOver(event)
}

const handleDocumentDrop = (event) => {
  handlePanelDrop(event)
}

const addDocumentDragListeners = () => {
  document.addEventListener('dragover', handleDocumentDragOver)
  document.addEventListener('drop', handleDocumentDrop)
}

const removeDocumentDragListeners = () => {
  document.removeEventListener('dragover', handleDocumentDragOver)
  document.removeEventListener('drop', handleDocumentDrop)
}

onMounted(() => {
  window.addEventListener('pointerdown', handleGlobalPointerDown, true)
  window.addEventListener('resize', closeAccountContextMenu)
  window.addEventListener('scroll', closeAccountContextMenu, true)
})

onBeforeUnmount(() => {
  removeDocumentDragListeners()
  window.removeEventListener('pointerdown', handleGlobalPointerDown, true)
  window.removeEventListener('resize', closeAccountContextMenu)
  window.removeEventListener('scroll', closeAccountContextMenu, true)
})

const handleDeleteRow = (row) => {
  if (!row?.id) return
  if (!window.confirm(tGlobal('ui.app.text.api_accounts_empty_row_delete_confirm'))) return
  emit('delete-row', row.id)
}
</script>

<template>
  <section
    class="trade-panel api-account-layout"
    @dragover.prevent="handlePanelDragOver"
    @drop="handlePanelDrop"
  >
    <div class="api-account-layout__toolbar">
      <span class="api-account-layout__hint">
        {{ $t('ui.app.text.api_accounts_drag_hint') }}
      </span>
      <button
        type="button"
        v-if="!isWebsiteDemo"
        class="api-account-layout__add-row-btn"
        :title="$t('ui.app.text.api_accounts_add_empty_row_tooltip')"
        @click="emit('add-row')"
      >
        <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M12 5v14M5 12h14" />
        </svg>
      </button>
    </div>

    <div ref="rowsRef" class="api-account-layout__rows">
      <div
        v-for="row in rows"
        :key="row.id"
        class="api-account-layout__row account-selector-group"
        data-account-layout-row="true"
        :data-row-id="row.id"
        :class="{
          'is-empty': getRowAccounts(row).length === 0,
          'is-drop-target': dropPreview.rowId === row.id,
        }"
      >
        <template v-for="(account, index) in getRowAccounts(row)" :key="account.id">
          <span
            v-if="shouldBreakBeforePreview(row, index)"
            class="api-account-layout__drop-break"
            aria-hidden="true"
          ></span>
          <span
            v-if="isPreviewPosition(row, index)"
            class="api-account-layout__drop-indicator"
            aria-hidden="true"
          ></span>

          <button
            type="button"
            class="account-radio-label api-account-layout__chip"
            :class="{
              'is-active': selectedAccountId === account.id,
              'is-dragging': draggingAccountId === account.id,
              'is-trading-panel-visible': account.tradingPanelVisible !== false,
            }"
            draggable="true"
            data-account-layout-chip="true"
            :data-account-id="account.id"
            @click="emit('select-account', account.id)"
            @contextmenu.prevent.stop="handleAccountContextMenu(account, $event)"
            @dragstart="handleDragStart(account, $event)"
            @dragend="handleDragEnd"
          >
            {{ account.nickname || account.name || account.accountId || account.id }}
          </button>
        </template>

        <span
          v-if="isPreviewPosition(row, getRowAccounts(row).length)"
          class="api-account-layout__drop-indicator"
          aria-hidden="true"
        ></span>

        <button
          v-if="getRowAccounts(row).length === 0"
          type="button"
          class="api-account-layout__delete-row-btn"
          :title="$t('ui.app.text.api_accounts_delete_empty_row_tooltip')"
          @click="handleDeleteRow(row)"
        >
          <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <polyline points="3 6 5 6 21 6"></polyline>
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
          </svg>
        </button>
      </div>
    </div>

    <AppContextMenu
      :visible="accountContextMenu.visible"
      :x="accountContextMenu.x"
      :y="accountContextMenu.y"
      :items="accountContextMenuItems"
      @select="handleAccountContextMenuSelect"
    />
  </section>
</template>

<style scoped>
.api-account-layout {
  display: flex;
  flex-direction: column;
  gap: 11px;
  padding: 11px 10px 10px;
}

.api-account-layout__toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.api-account-layout__hint {
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.2;
}

.api-account-layout__add-row-btn {
  width: 15px;
  height: 15px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  border-radius: 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: color 0.2s ease, transform 0.2s ease;
}

.api-account-layout__add-row-btn:hover {
  color: var(--accent-gold);
  transform: translateY(-1px);
}

.api-account-layout__add-row-btn svg {
  width: 15px;
  height: 15px;
  stroke: currentColor;
  stroke-width: 2.2;
  stroke-linecap: round;
}

.api-account-layout__rows {
  display: flex;
  flex-direction: column;
  gap: 0;
}

.api-account-layout__row {
  position: relative;
  min-height: 0;
  flex-grow: 0;
  border-radius: 6px;
}

.api-account-layout__row.is-empty {
  min-height: 26px;
  margin-bottom: var(--account-selector-row-gap);
  background: color-mix(in srgb, var(--bg-input) 44%, transparent);
}

.api-account-layout__row.is-drop-target {
  background: color-mix(in srgb, var(--accent-gold) 6%, transparent);
}

.api-account-layout__chip {
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  cursor: pointer;
}

.api-account-layout__chip:active {
  cursor: pointer;
}

.api-account-layout__chip.is-active {
  border-color: var(--accent-gold);
  background-color: color-mix(in srgb, var(--accent-gold) 10%, var(--bg-card));
  font-weight: 600;
}

.api-account-layout__chip.is-trading-panel-visible {
  color: var(--text-primary);
}

.api-account-layout__chip.is-dragging {
  opacity: 0.48;
}

.api-account-layout__drop-indicator {
  width: 2px;
  height: 22px;
  flex: 0 0 2px;
  margin-bottom: var(--account-selector-row-gap);
  border-radius: 999px;
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
}

.api-account-layout__drop-break {
  width: 100%;
  height: 0;
  flex: 0 0 100%;
}

.api-account-layout__delete-row-btn {
  position: absolute;
  right: 3px;
  top: 50%;
  width: 18px;
  height: 18px;
  padding: 0;
  transform: translateY(-50%);
  border: none;
  background: none;
  color: var(--text-tertiary);
  opacity: 0;
  cursor: pointer;
  transition: color 0.2s ease, opacity 0.2s ease;
}

.api-account-layout__row.is-empty:hover .api-account-layout__delete-row-btn,
.api-account-layout__delete-row-btn:focus-visible {
  opacity: 1;
}

.api-account-layout__delete-row-btn:hover {
  color: var(--accent-gold);
}

.api-account-layout__delete-row-btn svg {
  width: 12px;
  height: 12px;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
</style>
