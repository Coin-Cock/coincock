import { setNextActiveNavOverride } from '@/composables/app/useSidebarNavigation'
import {
  SETTINGS_SECTION_ID_GENERAL,
  SETTINGS_STORAGE_KEY,
} from '@/constants/user/settingsSections'

export const reloadToGeneralSettingsPage = () => {
  if (typeof window === 'undefined') return

  try {
    localStorage.setItem(SETTINGS_STORAGE_KEY, SETTINGS_SECTION_ID_GENERAL)
  } catch {
    // ignore localStorage persistence failures
  }

  setNextActiveNavOverride('settings')
  window.location.reload()
}
