import { computed, ref } from 'vue'
import {
  SIDEBAR_DISPLAY_IDS,
  SIDEBAR_DISPLAY_ITEMS,
  SIDEBAR_VISIBILITY_STORAGE_KEY,
} from '@/constants/app/sidebarNavigation'

const lockedNavIds = new Set(
  SIDEBAR_DISPLAY_ITEMS.filter((item) => item.visibilityLocked).map((item) => item.id),
)

export const normalizeSidebarNavVisibility = (rawValue) => {
  const source = rawValue && typeof rawValue === 'object' ? rawValue : {}
  const nextVisibility = {}

  SIDEBAR_DISPLAY_IDS.forEach((navId) => {
    if (lockedNavIds.has(navId)) {
      nextVisibility[navId] = true
      return
    }
    nextVisibility[navId] = source[navId] !== false
  })

  return nextVisibility
}

const readSidebarNavVisibility = () => {
  if (typeof localStorage === 'undefined') {
    return normalizeSidebarNavVisibility()
  }

  try {
    const rawValue = localStorage.getItem(SIDEBAR_VISIBILITY_STORAGE_KEY)
    if (!rawValue) return normalizeSidebarNavVisibility()
    return normalizeSidebarNavVisibility(JSON.parse(rawValue))
  } catch {
    return normalizeSidebarNavVisibility()
  }
}

const persistSidebarNavVisibility = (visibility) => {
  if (typeof localStorage === 'undefined') return
  localStorage.setItem(SIDEBAR_VISIBILITY_STORAGE_KEY, JSON.stringify(visibility))
}

const sidebarNavVisibility = ref(readSidebarNavVisibility())

export function useSidebarVisibilitySettings() {
  const sidebarVisibilityItems = computed(() =>
    SIDEBAR_DISPLAY_ITEMS.map((item) => ({
      ...item,
      visible: sidebarNavVisibility.value[item.id] !== false,
      visibilityLocked: Boolean(item.visibilityLocked),
    })),
  )

  const isSidebarNavVisible = (navId) => sidebarNavVisibility.value[navId] !== false

  const setSidebarNavVisible = (navId, isVisible) => {
    if (!SIDEBAR_DISPLAY_IDS.includes(navId) || lockedNavIds.has(navId)) return

    const nextVisibility = normalizeSidebarNavVisibility({
      ...sidebarNavVisibility.value,
      [navId]: Boolean(isVisible),
    })

    sidebarNavVisibility.value = nextVisibility
    persistSidebarNavVisibility(nextVisibility)
  }

  const replaceSidebarNavVisibility = (visibility) => {
    const nextVisibility = normalizeSidebarNavVisibility(visibility)
    sidebarNavVisibility.value = nextVisibility
    persistSidebarNavVisibility(nextVisibility)
    return { ...nextVisibility }
  }

  return {
    sidebarNavVisibility,
    sidebarVisibilityItems,
    isSidebarNavVisible,
    setSidebarNavVisible,
    replaceSidebarNavVisibility,
  }
}
