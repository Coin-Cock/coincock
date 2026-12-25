import { ref } from 'vue'
import { OFFICIAL_NOTICE_PRIORITIES } from './officialNotifications'

const storageKey = 'trade_official_notice_popup_priorities'

export function normalizeNoticePopupPriorities(value) {
  return Array.isArray(value)
    ? OFFICIAL_NOTICE_PRIORITIES.filter((priority) => value.includes(priority))
    : [...OFFICIAL_NOTICE_PRIORITIES]
}

function readPriorities() {
  try {
    return normalizeNoticePopupPriorities(JSON.parse(localStorage.getItem(storageKey)))
  } catch {
    return normalizeNoticePopupPriorities()
  }
}

export const noticePopupPriorities = ref(readPriorities())

export function setNoticePopupPriorities(value) {
  const priorities = normalizeNoticePopupPriorities(value)
  if (priorities.join() === noticePopupPriorities.value.join()) return
  noticePopupPriorities.value = priorities
  try {
    localStorage.setItem(storageKey, JSON.stringify(priorities))
  } catch {
    // 存储不可用时只在当前会话应用选择。
  }
}
