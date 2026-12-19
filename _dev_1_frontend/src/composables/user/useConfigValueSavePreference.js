import { ref } from 'vue'

export const CONFIG_VALUE_SAVE_DEFAULT = 'inherit'
export const CONFIG_VALUE_SAVE_OPTIONS = Object.freeze(['inherit', 'independent'])
const STORAGE_KEY = 'trade_config_value_save_preference'

export const normalizeConfigValueSavePreference = (value) =>
  CONFIG_VALUE_SAVE_OPTIONS.includes(value) ? value : CONFIG_VALUE_SAVE_DEFAULT

const readPreference = () => {
  try {
    return normalizeConfigValueSavePreference(localStorage.getItem(STORAGE_KEY))
  } catch {
    return CONFIG_VALUE_SAVE_DEFAULT
  }
}

const configValueSavePreference = ref(readPreference())

const setConfigValueSavePreference = (value) => {
  configValueSavePreference.value = normalizeConfigValueSavePreference(value)
  try {
    localStorage.setItem(STORAGE_KEY, configValueSavePreference.value)
  } catch {
    // 本地存储不可用时，当前会话仍可使用偏好。
  }
}

export function useConfigValueSavePreference() {
  return { configValueSavePreference, setConfigValueSavePreference }
}
