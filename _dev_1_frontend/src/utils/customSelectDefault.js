import { scheduleDeferredStorageWrite } from '@/utils/deferredStorage'

export const CUSTOM_SELECT_DEFAULT_CHANGED = 'trade-custom-select-default-changed'
export const customSelectDefaultFlag = (key) => `${key}__default_enabled`

export function readCustomSelectDefault(key) {
  return localStorage.getItem(customSelectDefaultFlag(key)) === '1'
    ? localStorage.getItem(key)
    : null
}

export function saveCustomSelectDefault(key, value) {
  const flag = customSelectDefaultFlag(key)
  scheduleDeferredStorageWrite(key, value)
  scheduleDeferredStorageWrite(flag, '1')
  localStorage.setItem(key, String(value))
  localStorage.setItem(flag, '1')
}

export function setTradingPanelSelectDefault(key, value) {
  saveCustomSelectDefault(key, value)
  window.dispatchEvent(new CustomEvent(CUSTOM_SELECT_DEFAULT_CHANGED, { detail: { key } }))
}
