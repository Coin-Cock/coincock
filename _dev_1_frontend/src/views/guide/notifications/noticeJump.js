import { shallowRef } from 'vue'

export const pendingNoticeJump = shallowRef(null)

export function requestNoticeJump(id) {
  pendingNoticeJump.value = { id }
}
