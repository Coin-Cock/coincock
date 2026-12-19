import { ref } from 'vue'

export const CLOSE_TRANSCRIPTION_PLAN_DEFAULT = 'GC'
export const CLOSE_TRANSCRIPTION_PLAN_OPTIONS = Object.freeze(['GC', 'CPM'])
const STORAGE_KEY = 'trade_close_transcription_plan_preference'
export const normalizeCloseTranscriptionPlanPreference = (value) =>
  CLOSE_TRANSCRIPTION_PLAN_OPTIONS.includes(value) ? value : CLOSE_TRANSCRIPTION_PLAN_DEFAULT

const readPreference = () => {
  try {
    return normalizeCloseTranscriptionPlanPreference(localStorage.getItem(STORAGE_KEY))
  } catch {
    return CLOSE_TRANSCRIPTION_PLAN_DEFAULT
  }
}
const closeTranscriptionPlanPreference = ref(readPreference())
const setCloseTranscriptionPlanPreference = (value) => {
  closeTranscriptionPlanPreference.value = normalizeCloseTranscriptionPlanPreference(value)
  try {
    localStorage.setItem(STORAGE_KEY, closeTranscriptionPlanPreference.value)
  } catch {
    // 本地存储不可用时，当前会话仍可使用偏好。
  }
}
export function useCloseTranscriptionPlanPreference() {
  return { closeTranscriptionPlanPreference, setCloseTranscriptionPlanPreference }
}
