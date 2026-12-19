import { ref } from 'vue'

export const INSTANT_BUTTON_STATE_DEFAULT = 'deactivate'
export const INSTANT_BUTTON_STATE_OPTIONS = Object.freeze(['deactivate', 'retain'])
const STORAGE_KEY = 'trade_instant_button_state_preference'

export const normalizeInstantButtonStatePreference = (value) =>
  INSTANT_BUTTON_STATE_OPTIONS.includes(value) ? value : INSTANT_BUTTON_STATE_DEFAULT

const readPreference = () => {
  try {
    return normalizeInstantButtonStatePreference(localStorage.getItem(STORAGE_KEY))
  } catch {
    return INSTANT_BUTTON_STATE_DEFAULT
  }
}

const instantButtonStatePreference = ref(readPreference())
const setInstantButtonStatePreference = (value) => {
  instantButtonStatePreference.value = normalizeInstantButtonStatePreference(value)
  try {
    localStorage.setItem(STORAGE_KEY, instantButtonStatePreference.value)
  } catch {
    // 本地存储不可用时，当前会话仍可使用偏好。
  }
}

export function useInstantButtonStatePreference() {
  return { instantButtonStatePreference, setInstantButtonStatePreference }
}
