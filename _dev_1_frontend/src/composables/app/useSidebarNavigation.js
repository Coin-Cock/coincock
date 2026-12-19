import { computed, ref, watch } from 'vue'
import { confirmDiscardSettings } from '@/composables/settings/settingsUnsavedChanges'
import {
  SIDEBAR_BOTTOM_DISPLAY_IDS,
  SIDEBAR_BOTTOM_DISPLAY_ITEMS,
  SIDEBAR_BOTTOM_ORDER_STORAGE_KEY,
  SIDEBAR_DEFAULT_NAV_ID,
  SIDEBAR_DISPLAY_POSITION_DEFAULT,
  SIDEBAR_DISPLAY_POSITION_OPTIONS,
  SIDEBAR_DISPLAY_POSITION_STORAGE_KEY,
  SIDEBAR_DISPLAY_STYLE_DEFAULT,
  SIDEBAR_DISPLAY_STYLE_OPTIONS,
  SIDEBAR_DISPLAY_STYLE_STORAGE_KEY,
  SIDEBAR_LAYOUT_MODES,
  SIDEBAR_LAYOUT_SEQUENCE,
  SIDEBAR_LAYOUT_STORAGE_KEY,
  SIDEBAR_PAGE_NAV_IDS,
  SIDEBAR_ORDER_STORAGE_KEY,
  SIDEBAR_TOP_NAV_IDS,
  SIDEBAR_TOP_NAV_ITEMS,
} from '@/constants/app/sidebarNavigation'
import { useSidebarStartupSettings } from '@/composables/app/useSidebarStartupSettings'
import { useSidebarVisibilitySettings } from '@/composables/app/useSidebarVisibilitySettings'

const topNavItemMap = new Map(SIDEBAR_TOP_NAV_ITEMS.map((item) => [item.id, item]))
const bottomDisplayItemMap = new Map(SIDEBAR_BOTTOM_DISPLAY_ITEMS.map((item) => [item.id, item]))
export const SIDEBAR_NEXT_ACTIVE_OVERRIDE_SESSION_KEY = 'trade_sidebar_next_active_override'

const sanitizeLayoutMode = (rawMode) => {
  if (SIDEBAR_LAYOUT_SEQUENCE.includes(rawMode)) return rawMode
  return SIDEBAR_LAYOUT_MODES.EXPANDED
}

const sanitizeDisplayPosition = (rawPosition) => {
  const nextPosition = String(rawPosition || '').trim()
  return SIDEBAR_DISPLAY_POSITION_OPTIONS.includes(nextPosition)
    ? nextPosition
    : SIDEBAR_DISPLAY_POSITION_DEFAULT
}

const sanitizeDisplayStyle = (rawStyle) => {
  const nextStyle = String(rawStyle || '').trim()
  return SIDEBAR_DISPLAY_STYLE_OPTIONS.includes(nextStyle)
    ? nextStyle
    : SIDEBAR_DISPLAY_STYLE_DEFAULT
}

const sanitizeTopNavOrder = (rawValue) => {
  const nextOrder = []
  const source = Array.isArray(rawValue) ? rawValue : []

  source.forEach((id) => {
    if (!SIDEBAR_TOP_NAV_IDS.includes(id) || nextOrder.includes(id)) return
    nextOrder.push(id)
  })

  SIDEBAR_TOP_NAV_IDS.forEach((id, defaultIndex) => {
    if (nextOrder.includes(id)) return

    const previousKnownId = SIDEBAR_TOP_NAV_IDS.slice(0, defaultIndex)
      .reverse()
      .find((candidateId) => nextOrder.includes(candidateId))

    if (previousKnownId) {
      const insertAt = nextOrder.indexOf(previousKnownId) + 1
      nextOrder.splice(insertAt, 0, id)
      return
    }

    const nextKnownId = SIDEBAR_TOP_NAV_IDS.slice(defaultIndex + 1).find((candidateId) =>
      nextOrder.includes(candidateId),
    )

    if (nextKnownId) {
      nextOrder.splice(nextOrder.indexOf(nextKnownId), 0, id)
      return
    }

    nextOrder.push(id)
  })

  return nextOrder
}

const sanitizeBottomNavOrder = (rawValue) => {
  const nextOrder = []
  const source = Array.isArray(rawValue) ? rawValue : []

  source.forEach((id) => {
    if (!SIDEBAR_BOTTOM_DISPLAY_IDS.includes(id) || nextOrder.includes(id)) return
    nextOrder.push(id)
  })

  SIDEBAR_BOTTOM_DISPLAY_IDS.forEach((id, defaultIndex) => {
    if (nextOrder.includes(id)) return

    const previousKnownId = SIDEBAR_BOTTOM_DISPLAY_IDS.slice(0, defaultIndex)
      .reverse()
      .find((candidateId) => nextOrder.includes(candidateId))

    if (previousKnownId) {
      const insertAt = nextOrder.indexOf(previousKnownId) + 1
      nextOrder.splice(insertAt, 0, id)
      return
    }

    const nextKnownId = SIDEBAR_BOTTOM_DISPLAY_IDS.slice(defaultIndex + 1).find((candidateId) =>
      nextOrder.includes(candidateId),
    )

    if (nextKnownId) {
      nextOrder.splice(nextOrder.indexOf(nextKnownId), 0, id)
      return
    }

    nextOrder.push(id)
  })

  return nextOrder
}

const readLayoutMode = () => {
  try {
    return sanitizeLayoutMode(localStorage.getItem(SIDEBAR_LAYOUT_STORAGE_KEY))
  } catch {
    return SIDEBAR_LAYOUT_MODES.EXPANDED
  }
}

const persistLayoutMode = (mode) => {
  localStorage.setItem(SIDEBAR_LAYOUT_STORAGE_KEY, mode)
}

const readDisplayPosition = () => {
  try {
    return sanitizeDisplayPosition(localStorage.getItem(SIDEBAR_DISPLAY_POSITION_STORAGE_KEY))
  } catch {
    return SIDEBAR_DISPLAY_POSITION_DEFAULT
  }
}

const persistDisplayPosition = (position) => {
  localStorage.setItem(SIDEBAR_DISPLAY_POSITION_STORAGE_KEY, position)
}

const readDisplayStyle = () => {
  try {
    return sanitizeDisplayStyle(localStorage.getItem(SIDEBAR_DISPLAY_STYLE_STORAGE_KEY))
  } catch {
    return SIDEBAR_DISPLAY_STYLE_DEFAULT
  }
}

const persistDisplayStyle = (style) => {
  localStorage.setItem(SIDEBAR_DISPLAY_STYLE_STORAGE_KEY, style)
}

const readTopNavOrder = () => {
  try {
    const rawValue = localStorage.getItem(SIDEBAR_ORDER_STORAGE_KEY)
    if (!rawValue) return [...SIDEBAR_TOP_NAV_IDS]
    return sanitizeTopNavOrder(JSON.parse(rawValue))
  } catch {
    return [...SIDEBAR_TOP_NAV_IDS]
  }
}

const persistTopNavOrder = (order) => {
  localStorage.setItem(SIDEBAR_ORDER_STORAGE_KEY, JSON.stringify(order))
}

const readBottomNavOrder = () => {
  try {
    const rawValue = localStorage.getItem(SIDEBAR_BOTTOM_ORDER_STORAGE_KEY)
    if (!rawValue) return [...SIDEBAR_BOTTOM_DISPLAY_IDS]
    return sanitizeBottomNavOrder(JSON.parse(rawValue))
  } catch {
    return [...SIDEBAR_BOTTOM_DISPLAY_IDS]
  }
}

const persistBottomNavOrder = (order) => {
  localStorage.setItem(SIDEBAR_BOTTOM_ORDER_STORAGE_KEY, JSON.stringify(order))
}

const readNextActiveNavOverride = () => {
  if (typeof sessionStorage === 'undefined') return ''
  try {
    const rawValue = String(sessionStorage.getItem(SIDEBAR_NEXT_ACTIVE_OVERRIDE_SESSION_KEY) || '').trim()
    if (!SIDEBAR_PAGE_NAV_IDS.includes(rawValue)) return ''
    sessionStorage.removeItem(SIDEBAR_NEXT_ACTIVE_OVERRIDE_SESSION_KEY)
    return rawValue
  } catch {
    return ''
  }
}

export const setNextActiveNavOverride = (navId) => {
  if (typeof sessionStorage === 'undefined') return
  try {
    if (!SIDEBAR_PAGE_NAV_IDS.includes(navId)) return
    sessionStorage.setItem(SIDEBAR_NEXT_ACTIVE_OVERRIDE_SESSION_KEY, navId)
  } catch {
    // ignore sessionStorage persistence failures
  }
}

const layoutMode = ref(readLayoutMode())
const displayPosition = ref(readDisplayPosition())
const displayStyle = ref(readDisplayStyle())
const activeNavId = ref(SIDEBAR_DEFAULT_NAV_ID)
const topNavOrder = ref(readTopNavOrder())
const bottomNavOrder = ref(readBottomNavOrder())
let sidebarNavigationInitialized = false

export const normalizeSidebarNavigationSettings = (settings) => ({
  layoutMode: sanitizeLayoutMode(settings?.layoutMode),
  displayPosition: sanitizeDisplayPosition(settings?.displayPosition),
  displayStyle: sanitizeDisplayStyle(settings?.displayStyle),
  topNavOrder: sanitizeTopNavOrder(settings?.topNavOrder),
  bottomNavOrder: sanitizeBottomNavOrder(settings?.bottomNavOrder),
})

export const readSidebarNavigationSettings = () => normalizeSidebarNavigationSettings({
  layoutMode: layoutMode.value,
  displayPosition: displayPosition.value,
  displayStyle: displayStyle.value,
  topNavOrder: topNavOrder.value,
  bottomNavOrder: bottomNavOrder.value,
})

export const applySidebarNavigationSettings = (settings) => {
  const next = normalizeSidebarNavigationSettings(settings)
  layoutMode.value = next.layoutMode
  displayPosition.value = next.displayPosition
  displayStyle.value = next.displayStyle
  topNavOrder.value = next.topNavOrder
  bottomNavOrder.value = next.bottomNavOrder
  persistLayoutMode(next.layoutMode)
  persistDisplayPosition(next.displayPosition)
  persistDisplayStyle(next.displayStyle)
  persistTopNavOrder(next.topNavOrder)
  persistBottomNavOrder(next.bottomNavOrder)
  return readSidebarNavigationSettings()
}

export function useSidebarNavigation() {
  const { isSidebarNavVisible } = useSidebarVisibilitySettings()
  const { resolveSidebarStartupNavId, persistLastActiveSidebarNavId } = useSidebarStartupSettings()
  if (!sidebarNavigationInitialized) {
    activeNavId.value = readNextActiveNavOverride() || resolveSidebarStartupNavId()
    sidebarNavigationInitialized = true
  }

  const topItems = computed(() =>
    topNavOrder.value
      .map((id) => topNavItemMap.get(id))
      .filter((item) => item && isSidebarNavVisible(item.id)),
  )

  const bottomItems = computed(() =>
    bottomNavOrder.value
      .map((id) => bottomDisplayItemMap.get(id))
      .filter((item) => item && isSidebarNavVisible(item.id)),
  )

  const cycleLayoutMode = () => {
    const currentIndex = SIDEBAR_LAYOUT_SEQUENCE.indexOf(layoutMode.value)
    const nextMode = SIDEBAR_LAYOUT_SEQUENCE[(currentIndex + 1) % SIDEBAR_LAYOUT_SEQUENCE.length]
    layoutMode.value = nextMode
    persistLayoutMode(nextMode)
  }

  const setSidebarDisplayPosition = (position) => {
    const nextPosition = sanitizeDisplayPosition(position)
    displayPosition.value = nextPosition
    persistDisplayPosition(nextPosition)
  }

  const setSidebarDisplayStyle = (style) => {
    const nextStyle = sanitizeDisplayStyle(style)
    displayStyle.value = nextStyle
    persistDisplayStyle(nextStyle)
  }

  const selectNav = (navId) => {
    const nextId = navId && SIDEBAR_PAGE_NAV_IDS.includes(navId) ? navId : SIDEBAR_DEFAULT_NAV_ID
    if (activeNavId.value === 'settings' && nextId !== 'settings' && !confirmDiscardSettings()) {
      return false
    }
    activeNavId.value = nextId
    return true
  }

  const reorderItems = (currentOrderRef, sanitizeOrder, persistOrder, allowedIds, { draggedId, targetId, placement = 'before' }) => {
    if (!draggedId || !targetId || draggedId === targetId) return

    const currentOrder = [...currentOrderRef.value]
    const draggedIndex = currentOrder.indexOf(draggedId)
    const targetIndex = currentOrder.indexOf(targetId)

    if (draggedIndex === -1 || targetIndex === -1) return
    if (!allowedIds.includes(draggedId) || !allowedIds.includes(targetId)) return

    currentOrder.splice(draggedIndex, 1)

    const normalizedTargetIndex = currentOrder.indexOf(targetId)
    if (normalizedTargetIndex === -1) return

    const insertIndex = placement === 'after' ? normalizedTargetIndex + 1 : normalizedTargetIndex
    currentOrder.splice(insertIndex, 0, draggedId)

    const nextOrder = sanitizeOrder(currentOrder)
    currentOrderRef.value = nextOrder
    persistOrder(nextOrder)
  }

  const reorderTopItems = (payload) => {
    reorderItems(topNavOrder, sanitizeTopNavOrder, persistTopNavOrder, SIDEBAR_TOP_NAV_IDS, payload)
  }

  const reorderBottomItems = (payload) => {
    reorderItems(
      bottomNavOrder,
      sanitizeBottomNavOrder,
      persistBottomNavOrder,
      SIDEBAR_BOTTOM_DISPLAY_IDS,
      payload,
    )
  }

  watch(activeNavId, (navId) => {
    persistLastActiveSidebarNavId(navId)
  }, { immediate: true })

  return {
    layoutMode,
    displayPosition,
    displayStyle,
    activeNavId,
    topItems,
    bottomItems,
    cycleLayoutMode,
    setSidebarDisplayPosition,
    setSidebarDisplayStyle,
    selectNav,
    reorderTopItems,
    reorderBottomItems,
  }
}
