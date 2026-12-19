import { onBeforeUnmount, onMounted, ref } from 'vue'

export function useReadingCountdown(duration) {
  const secondsLeft = ref(duration)
  let timerId

  onMounted(() => {
    if (!duration) return
    const deadline = performance.now() + duration * 1000
    const updateCountdown = () => {
      const millisecondsLeft = Math.max(0, deadline - performance.now())
      secondsLeft.value = Math.ceil(millisecondsLeft / 1000)
      if (millisecondsLeft > 0) {
        const nextTick = millisecondsLeft - (secondsLeft.value - 1) * 1000
        timerId = window.setTimeout(updateCountdown, nextTick)
      }
    }
    updateCountdown()
  })

  onBeforeUnmount(() => window.clearTimeout(timerId))
  return secondsLeft
}
