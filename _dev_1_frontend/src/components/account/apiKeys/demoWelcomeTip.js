import { ref } from 'vue'

const pendingKey = 'api_accounts_demo_welcome_pending'
export const demoTipOpen = ref(false)

function readPendingTip() {
  try {
    return localStorage.getItem(pendingKey) === '1'
  } catch {
    return false
  }
}

export function setDemoTipPending(pending) {
  demoTipOpen.value = pending
  try {
    if (pending) localStorage.setItem(pendingKey, '1')
    else localStorage.removeItem(pendingKey)
  } catch {
    // Keep the current session usable when storage is disabled.
  }
}

demoTipOpen.value = readPendingTip()
window.addEventListener('storage', (event) => {
  if (event.key === pendingKey) demoTipOpen.value = event.newValue === '1'
})
