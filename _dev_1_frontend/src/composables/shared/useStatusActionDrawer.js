import { onUnmounted, ref, watch } from 'vue'

const HOVER_CLOSE_DELAY_MS = 1000
const FOCUS_CLEANUP_DELAY_MS = 140

export function useStatusActionDrawer(closeAlias) {
  const statusActionGroupRef = ref(null)
  const isStatusDrawerHoverOpen = ref(false)
  let closeTimer = null

  const clearCloseTimer = () => {
    clearTimeout(closeTimer)
    closeTimer = null
  }

  const scheduleClose = (delay) => {
    clearCloseTimer()
    closeTimer = setTimeout(() => {
      closeTimer = null
      isStatusDrawerHoverOpen.value = false
      if (!statusActionGroupRef.value?.matches(':hover, :has(:focus-visible, .alias-popup:focus-within)')) {
        closeAlias()
      }
    }, delay)
  }

  const handleStatusActionGroupEnter = () => {
    clearCloseTimer()
    isStatusDrawerHoverOpen.value = true
  }

  const handleStatusActionGroupLeave = () => {
    isStatusDrawerHoverOpen.value = true
    scheduleClose(HOVER_CLOSE_DELAY_MS)
  }

  const handleStatusActionGroupFocusOut = ({ currentTarget, relatedTarget }) => {
    if (isStatusDrawerHoverOpen.value || currentTarget.contains(relatedTarget)) return
    scheduleClose(FOCUS_CLEANUP_DELAY_MS)
  }

  watch(statusActionGroupRef, (_group, previousGroup) => {
    if (!previousGroup) return
    clearCloseTimer()
    isStatusDrawerHoverOpen.value = false
    closeAlias()
  })
  onUnmounted(clearCloseTimer)

  return {
    statusActionGroupRef,
    isStatusDrawerHoverOpen,
    handleStatusActionGroupEnter,
    handleStatusActionGroupLeave,
    handleStatusActionGroupFocusOut,
  }
}
