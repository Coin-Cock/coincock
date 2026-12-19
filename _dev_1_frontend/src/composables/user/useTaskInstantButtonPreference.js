import { ref } from 'vue'

export const TASK_INSTANT_BUTTON_ENABLED_DEFAULT = false
const STORAGE_KEY = 'trade_task_instant_button_enabled'

const readPreference = () => {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'true'
  } catch {
    return TASK_INSTANT_BUTTON_ENABLED_DEFAULT
  }
}

const taskInstantButtonEnabled = ref(readPreference())
const setTaskInstantButtonEnabled = (value) => {
  taskInstantButtonEnabled.value = value === true
  try {
    localStorage.setItem(STORAGE_KEY, String(taskInstantButtonEnabled.value))
  } catch {
    // 本地存储不可用时，当前会话仍可使用偏好。
  }
}

export function useTaskInstantButtonPreference() {
  return { taskInstantButtonEnabled, setTaskInstantButtonEnabled }
}
