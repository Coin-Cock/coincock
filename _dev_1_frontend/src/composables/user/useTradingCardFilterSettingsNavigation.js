import { ref } from 'vue'
import { useSidebarNavigation } from '@/composables/app/useSidebarNavigation'
import {
  SETTINGS_SECTION_ID_PANEL_PREFERENCES,
  SETTINGS_SECTION_SWITCH_EVENT,
  SETTINGS_STORAGE_KEY,
} from '@/constants/user/settingsSections'

export const pendingTradingCardFilterSettings = ref(false)

export function useTradingCardFilterSettingsNavigation() {
  const { selectNav } = useSidebarNavigation()

  const openTradingCardFilterSettings = () => {
    pendingTradingCardFilterSettings.value = true
    localStorage.setItem(SETTINGS_STORAGE_KEY, SETTINGS_SECTION_ID_PANEL_PREFERENCES)
    selectNav('settings')
    window.dispatchEvent(
      new CustomEvent(SETTINGS_SECTION_SWITCH_EVENT, {
        detail: { sectionId: SETTINGS_SECTION_ID_PANEL_PREFERENCES },
      }),
    )
  }

  return { openTradingCardFilterSettings }
}
