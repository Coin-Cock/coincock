<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps({
  modelValue: {
    type: Number,
    default: 1,
  },
  totalPages: {
    type: Number,
    default: 1,
  },
  jumpPromptKey: {
    type: String,
    default: 'ui.app.text.account_pagination_jump_prompt_param0',
  },
})

const emit = defineEmits(['update:modelValue'])

const { t } = useI18n()
const BUTTON_GAP = 8
const NUMERIC_BUTTON_BASE_MIN_WIDTH = 33
const WIDE_BUTTON_MIN_WIDTH = 66

const rootRef = ref(null)
const containerWidth = ref(0)

let resizeObserver = null

const normalizedTotalPages = computed(() => {
  const numeric = Number(props.totalPages)
  if (!Number.isFinite(numeric) || numeric <= 0) return 1
  return Math.max(1, Math.trunc(numeric))
})

const currentPage = computed(() => {
  const numeric = Number(props.modelValue)
  if (!Number.isFinite(numeric) || numeric <= 0) return 1
  return Math.min(normalizedTotalPages.value, Math.max(1, Math.trunc(numeric)))
})

const shouldRender = computed(() => normalizedTotalPages.value > 1)

const numericButtonMinWidth = computed(() => {
  const digitCount = String(normalizedTotalPages.value).length
  return Math.max(NUMERIC_BUTTON_BASE_MIN_WIDTH, 18 + digitCount * 7)
})

const estimateFullWidth = computed(() => {
  const totalPages = normalizedTotalPages.value
  if (totalPages <= 1) return 0
  return totalPages * numericButtonMinWidth.value + (totalPages - 1) * BUTTON_GAP
})

const isCollapsed = computed(() => {
  if (!shouldRender.value) return false
  if (!containerWidth.value) return normalizedTotalPages.value > 7
  return estimateFullWidth.value > containerWidth.value
})

const canGoPrev = computed(() => currentPage.value > 1)
const canGoNext = computed(() => currentPage.value < normalizedTotalPages.value)

const range = (start, end) => {
  const items = []
  for (let page = start; page <= end; page += 1) {
    items.push(page)
  }
  return items
}

const buildItemsFromPageSet = (pageSet) => {
  const sortedPages = [...pageSet].sort((left, right) => left - right)
  const items = []

  for (let index = 0; index < sortedPages.length; index += 1) {
    const page = sortedPages[index]
    const previousPage = sortedPages[index - 1]

    if (index === 0) {
      items.push(page)
      continue
    }

    const gap = page - previousPage
    if (gap === 2) {
      items.push(previousPage + 1)
    } else if (gap > 2) {
      items.push({ type: 'ellipsis', key: `ellipsis-${previousPage}-${page}` })
    }

    items.push(page)
  }

  return items
}

const measureCollapsedItemsWidth = (items) => {
  const normalizedItems = Array.isArray(items) ? items : []
  const controlCount = normalizedItems.length + 2
  const gapCount = Math.max(0, controlCount - 1)
  return (
    WIDE_BUTTON_MIN_WIDTH * 2 +
    normalizedItems.length * numericButtonMinWidth.value +
    gapCount * BUTTON_GAP
  )
}

const buildCollapsedItems = (totalPages, activePage, availableWidth) => {
  const pageSet = new Set([1, totalPages, activePage].filter((page) => page >= 1 && page <= totalPages))
  let bestItems = buildItemsFromPageSet(pageSet)
  const candidatePages = []

  for (let offset = 1; offset < totalPages; offset += 1) {
    const leftPage = activePage - offset
    const rightPage = activePage + offset
    if (leftPage > 1) candidatePages.push(leftPage)
    if (rightPage < totalPages) candidatePages.push(rightPage)
    if (leftPage <= 1 && rightPage >= totalPages) break
  }

  for (const candidatePage of candidatePages) {
    if (pageSet.has(candidatePage)) continue
    const nextPageSet = new Set(pageSet)
    nextPageSet.add(candidatePage)
    const nextItems = buildItemsFromPageSet(nextPageSet)
    if (measureCollapsedItemsWidth(nextItems) > availableWidth) continue
    pageSet.add(candidatePage)
    bestItems = nextItems
  }

  return bestItems
}

const pageItems = computed(() => {
  const totalPages = normalizedTotalPages.value
  if (totalPages <= 1) return []
  if (!isCollapsed.value) return range(1, totalPages)
  return buildCollapsedItems(totalPages, currentPage.value, containerWidth.value || estimateFullWidth.value)
})

const updatePage = (page) => {
  const numeric = Number(page)
  if (!Number.isFinite(numeric)) return
  const nextPage = Math.min(normalizedTotalPages.value, Math.max(1, Math.trunc(numeric)))
  if (nextPage === currentPage.value) return
  emit('update:modelValue', nextPage)
}

const goPrev = () => {
  if (!canGoPrev.value) return
  updatePage(currentPage.value - 1)
}

const goNext = () => {
  if (!canGoNext.value) return
  updatePage(currentPage.value + 1)
}

const jumpToSpecificPage = () => {
  const rawValue = window.prompt(
    t(props.jumpPromptKey, { p0: normalizedTotalPages.value }),
    String(currentPage.value),
  )
  if (rawValue === null) return
  const nextPage = Number.parseInt(String(rawValue).trim(), 10)
  if (!Number.isFinite(nextPage)) return
  updatePage(nextPage)
}

const measureWidth = () => {
  containerWidth.value = rootRef.value instanceof HTMLElement ? rootRef.value.clientWidth : 0
}

onMounted(() => {
  nextTick(() => {
    measureWidth()
  })
  if (typeof ResizeObserver === 'function') {
    resizeObserver = new ResizeObserver(() => {
      measureWidth()
    })
    if (rootRef.value instanceof HTMLElement) {
      resizeObserver.observe(rootRef.value)
    }
  } else {
    window.addEventListener('resize', measureWidth)
  }
})

onUnmounted(() => {
  if (resizeObserver) {
    resizeObserver.disconnect()
    resizeObserver = null
    return
  }
  window.removeEventListener('resize', measureWidth)
})

watch(
  () => props.totalPages,
  () => {
    if (!shouldRender.value) return
    if (props.modelValue === currentPage.value) return
    emit('update:modelValue', currentPage.value)
  },
)
</script>

<template>
  <nav
    v-if="shouldRender"
    ref="rootRef"
    class="account-pagination"
    aria-label="Pagination"
  >
    <div class="account-pagination__group">
      <button
        v-if="isCollapsed"
        type="button"
        class="account-pagination__btn account-pagination__btn--wide"
        :disabled="!canGoPrev"
        @click="goPrev"
      >
        <svg class="account-pagination__arrow-icon" viewBox="0 0 8 8" aria-hidden="true">
          <path d="M5.75 1.25 2.25 4l3.5 2.75V1.25Z" fill="currentColor" />
        </svg>
        <span>Prev</span>
      </button>

      <button
        v-for="item in pageItems"
        :key="typeof item === 'number' ? `page-${item}` : item.key"
        type="button"
        class="account-pagination__btn"
        :class="{
          'is-active': typeof item === 'number' && item === currentPage,
          'is-ellipsis': typeof item !== 'number',
        }"
        :aria-current="typeof item === 'number' && item === currentPage ? 'page' : undefined"
        @click="typeof item === 'number' ? updatePage(item) : jumpToSpecificPage()"
      >
        {{ typeof item === 'number' ? item : '...' }}
      </button>

      <button
        v-if="isCollapsed"
        type="button"
        class="account-pagination__btn account-pagination__btn--wide"
        :disabled="!canGoNext"
        @click="goNext"
      >
        <span>Next</span>
        <svg class="account-pagination__arrow-icon" viewBox="0 0 8 8" aria-hidden="true">
          <path d="M2.25 1.25 5.75 4l-3.5 2.75V1.25Z" fill="currentColor" />
        </svg>
      </button>
    </div>
  </nav>
</template>

<style scoped>
.account-pagination {
  width: 100%;
  margin-top: 14px;
}

.account-pagination__group {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex-wrap: nowrap;
  min-width: 0;
  overflow-x: auto;
  padding-bottom: 2px;
  scrollbar-width: none;
}

.account-pagination__group::-webkit-scrollbar {
  display: none;
}

.account-pagination__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  min-width: 33px;
  height: 33px;
  padding: 0 9px;
  border: 1px solid color-mix(in srgb, var(--border-color) 72%, rgba(255, 255, 255, 0.12));
  border-radius: 999px;
  background: color-mix(in srgb, var(--bg-elevated) 78%, rgba(255, 255, 255, 0.05));
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 700;
  line-height: 1;
  white-space: nowrap;
  transition:
    transform 0.16s ease,
    background-color 0.16s ease,
    border-color 0.16s ease,
    color 0.16s ease,
    box-shadow 0.16s ease;
}

.account-pagination__btn:hover:not(:disabled) {
  color: var(--text-primary);
  border-color: color-mix(in srgb, var(--accent-gold) 38%, var(--border-color));
  background: color-mix(in srgb, var(--bg-elevated) 82%, rgba(255, 255, 255, 0.12));
}

.account-pagination__btn:disabled {
  opacity: 0.42;
  cursor: default;
}

.account-pagination__btn.is-active {
  color: color-mix(in srgb, var(--accent-gold) 82%, white);
  border-color: color-mix(in srgb, var(--accent-gold) 52%, var(--border-color));
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.08), rgba(255, 255, 255, 0.02)),
    color-mix(in srgb, var(--accent-gold) 12%, var(--bg-elevated));
  box-shadow: 0 10px 24px color-mix(in srgb, var(--accent-gold) 12%, transparent);
}

.account-pagination__btn.is-ellipsis {
  letter-spacing: 0.08em;
}

.account-pagination__btn--wide {
  min-width: 66px;
  gap: 5px;
  padding: 0 12px;
}

.account-pagination__arrow-icon {
  width: 10px;
  height: 10px;
  flex: 0 0 auto;
}

@media (max-width: 720px) {
  .account-pagination__group {
    justify-content: flex-start;
  }

  .account-pagination__btn {
    min-width: 33px;
    height: 33px;
    padding: 0 8px;
  }

  .account-pagination__btn--wide {
    min-width: 66px;
    padding: 0 12px;
  }
}
</style>
