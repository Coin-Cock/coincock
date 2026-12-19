import { tGlobal } from '@/i18n'

export const DISCARD_SETTINGS_DRAFTS_EVENT = 'discard-settings-drafts'

function hasUnsavedSettings() {
  return Boolean(document.querySelector('.settings-view [data-settings-dirty="true"]'))
}

export function confirmDiscardSettings() {
  if (!hasUnsavedSettings()) return true
  if (!window.confirm(tGlobal('ui.app.text.settings_unsaved_changes_confirm'))) return false
  window.dispatchEvent(new Event(DISCARD_SETTINGS_DRAFTS_EVENT))
  return true
}

export function warnBeforeUnloadingSettings(event) {
  if (!hasUnsavedSettings()) return
  event.preventDefault()
  event.returnValue = true
}
