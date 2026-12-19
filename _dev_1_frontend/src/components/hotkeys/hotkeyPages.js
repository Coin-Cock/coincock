import { onMounted, ref, watch } from 'vue'
import { SIDEBAR_PAGE_NAV_ITEMS } from '@/constants/app/sidebarNavigation'
import { ASSETS_OVERVIEW_SECTION_ITEMS } from '@/constants/account/assetsOverviewSections'
import { ACCOUNT_MANAGEMENT_SECTION_ITEMS } from '@/constants/account/accountManagementSections'
import { ORDER_CENTER_SECTION_ITEMS } from '@/constants/order/orderCenterSections'
import { UTILITY_TOOL_ITEMS } from '@/constants/tools/utilityTools'
import { SETTINGS_SECTION_ITEMS } from '@/constants/user/settingsSections'
import { USAGE_GUIDE_SECTION_ITEMS } from '@/constants/guide/usageGuideSections'

const sections = {
  'trading-panel': [
    { id: 'STRATEGY', titleKey: 'ui.hotkeys.page_strategy' },
    { id: 'PLAN', titleKey: 'ui.hotkeys.page_plan' },
  ],
  'assets-overview': ASSETS_OVERVIEW_SECTION_ITEMS,
  'api-keys': ACCOUNT_MANAGEMENT_SECTION_ITEMS,
  'order-center': ORDER_CENTER_SECTION_ITEMS,
  'utility-tools': UTILITY_TOOL_ITEMS,
  settings: SETTINGS_SECTION_ITEMS,
  'usage-guide': USAGE_GUIDE_SECTION_ITEMS,
  'social-media-monitor': ['telegram', 'twitter', 'discord'].flatMap((platform) =>
    ['capture', 'tasks', 'history'].map((tab) => ({
      id: `${platform}:${tab}`,
      titleKey: `ui.app.text.telegram_monitor_tab_${tab}`,
      parentKey: `ui.hotkeys.page_${platform}`,
    })),
  ),
}
export const HOTKEY_PAGES = SIDEBAR_PAGE_NAV_ITEMS.flatMap(
  (page) =>
    sections[page.id]?.map((section) => ({
      value: `${page.id}/${section.id}`,
      labelKey: section.titleKey,
      parentKey: section.parentKey || page.labelKey,
    })) || [{ value: page.id, labelKey: page.labelKey }],
)
const target = ref(null)
export const requestHotkeyPage = (value) => {
  if (!HOTKEY_PAGES.some((page) => page.value === value)) throw new Error('unknown_page')
  const [pageId, sectionId] = value.split('/')
  target.value = { pageId, sectionId, token: Symbol() }
  return pageId
}
export const useHotkeyPageTarget = (pageId, select) => {
  const apply = (value) => {
    if (value?.pageId === pageId && value.sectionId) select(value.sectionId)
  }
  watch(target, apply)
  onMounted(() => apply(target.value))
}
