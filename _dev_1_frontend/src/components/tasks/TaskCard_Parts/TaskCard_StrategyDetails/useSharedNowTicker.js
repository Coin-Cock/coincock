import { onMounted, onUnmounted, ref } from 'vue'

const subscribers = new Set()
let sharedNowTimer = null

const startSharedNowTimer = () => {
  if (sharedNowTimer) return
  sharedNowTimer = setInterval(() => {
    const now = Date.now()
    subscribers.forEach((targetRef) => {
      targetRef.value = now
    })
  }, 1000)
}

const stopSharedNowTimer = () => {
  if (sharedNowTimer && subscribers.size === 0) {
    clearInterval(sharedNowTimer)
    sharedNowTimer = null
  }
}

export const useSharedNowTicker = () => {
  const nowTs = ref(Date.now())

  onMounted(() => {
    subscribers.add(nowTs)
    startSharedNowTimer()
  })

  onUnmounted(() => {
    subscribers.delete(nowTs)
    stopSharedNowTimer()
  })

  return nowTs
}
