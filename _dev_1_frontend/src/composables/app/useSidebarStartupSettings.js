import { computed, ref } from 'vue'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import {
  SIDEBAR_DEFAULT_NAV_ID,
  SIDEBAR_LAST_ACTIVE_STORAGE_KEY,
  SIDEBAR_PAGE_NAV_IDS,
  SIDEBAR_PAGE_NAV_ITEMS,
  SIDEBAR_STARTUP_TARGET_LAST_ACTIVE,
  SIDEBAR_STARTUP_TARGET_STORAGE_KEY,
} from '@/constants/app/sidebarNavigation'

const sanitizeSidebarNavId = (rawValue) => {
  if (SIDEBAR_PAGE_NAV_IDS.includes(rawValue)) return rawValue
  return SIDEBAR_DEFAULT_NAV_ID
}

export const normalizeSidebarStartupTarget = (value) => {
  const target = String(value ?? '').trim()
  if (target === SIDEBAR_STARTUP_TARGET_LAST_ACTIVE) return target
  return sanitizeSidebarNavId(target)
}

const readSidebarStartupTarget = () => {
  if (typeof localStorage === 'undefined') {
    return SIDEBAR_STARTUP_TARGET_LAST_ACTIVE
  }

  try {
    const saved = localStorage.getItem(SIDEBAR_STARTUP_TARGET_STORAGE_KEY)
    return saved === null ? SIDEBAR_STARTUP_TARGET_LAST_ACTIVE : normalizeSidebarStartupTarget(saved)
  } catch {
    return SIDEBAR_STARTUP_TARGET_LAST_ACTIVE
  }
}

const persistSidebarStartupTarget = (target) => {
  if (typeof localStorage === 'undefined') return
  localStorage.setItem(SIDEBAR_STARTUP_TARGET_STORAGE_KEY, target)
}

const readLastActiveSidebarNavId = () => {
  if (typeof localStorage === 'undefined') {
    return SIDEBAR_DEFAULT_NAV_ID
  }

  try {
    const lastActive = localStorage.getItem(SIDEBAR_LAST_ACTIVE_STORAGE_KEY)
    if (lastActive === null && !isWebsiteDemo) return 'api-keys'
    return sanitizeSidebarNavId(lastActive)
  } catch {
    return SIDEBAR_DEFAULT_NAV_ID
  }
}

const persistLastActiveSidebarNavId = (navId) => {
  if (typeof localStorage === 'undefined') return
  localStorage.setItem(SIDEBAR_LAST_ACTIVE_STORAGE_KEY, sanitizeSidebarNavId(navId))
}

const sidebarStartupTarget = ref(readSidebarStartupTarget())

export function useSidebarStartupSettings() {
  const sidebarStartupItems = computed(() => [
    {
      id: SIDEBAR_STARTUP_TARGET_LAST_ACTIVE,
      labelKey: 'ui.app.text.settings_general_startup_page_last_active',
    },
    ...SIDEBAR_PAGE_NAV_ITEMS.map((item) => ({
      id: item.id,
      labelKey: item.labelKey,
    })),
  ])

  const setSidebarStartupTarget = (target) => {
    const nextTarget = normalizeSidebarStartupTarget(target)
    sidebarStartupTarget.value = nextTarget
    persistSidebarStartupTarget(nextTarget)
  }

  const resolveSidebarStartupNavId = () => {
    if (sidebarStartupTarget.value === SIDEBAR_STARTUP_TARGET_LAST_ACTIVE) {
      return readLastActiveSidebarNavId()
    }
    return sanitizeSidebarNavId(sidebarStartupTarget.value)
  }

  return {
    sidebarStartupTarget,
    sidebarStartupItems,
    setSidebarStartupTarget,
    resolveSidebarStartupNavId,
    persistLastActiveSidebarNavId,
  }
}
